"""MCP server "readdef" over stdio, for coding agents: one tool, read, that runs the readdef command.

It is the installed command readdef-mcp, started by mcp() in readdef_start.py. The tool lets an agent read code with
readdef instead of Read with line ranges or sed -n.

Environment:
  READDEF_BIN        the readdef to run per call (default: the one installed beside readdef-mcp, else readdef on
                     PATH); set, it turns the stay-alive backend off
  READDEF_TIMEOUT_S  seconds one call may take (default 60; also for a value that is not above 0 and at most
                     2000000)
  READDEF_MAX_CHARS  not read here: passed through to readdef, which caps its own output at that many
                     characters (default 24000)
  READDEF_STAY_ALIVE 0: turn the stay-alive backend off and start the readdef command per call.

The stay-alive backend, the default, runs each call in a worker forked from this server, which keeps readdef_core
imported, its lazy regexes compiled and its lazy imports preloaded, so no call starts a Python and readdef. The
subprocess backend starts the command per call: with READDEF_STAY_ALIVE=0 or READDEF_BIN, without os.fork
(Windows), when readdef_core cannot be imported, and from the call on that finds readdef_core.py replaced on disk,
so that an upgrade takes effect in a running server.

Calls run side by side in both modes. The server is one thread running one selector loop over stdin and every
call's pipes: a request starts its call at once — its own forked worker or its own readdef subprocess — and no
call waits for another. Forking happens only in this thread, never while another thread holds the import or
stdout lock, which is what can hang a forked child. Each reply is written as one whole line with its own request
id, so replies never interleave and may arrive in any order; a call's timeout, crash or output cap fails only
that call. A cancel notification ends that call's processes without a reply; a signal ends every call in
flight; at the end of stdin the calls in flight finish and answer before the server exits. Nothing is left
running in any of these cases. A call is ended with SIGTERM, on which readdef removes its temporary folder, and
what still runs GRACE_S later is killed. Replies are written as stdout takes them, so a client that does not read
stalls no call. The requests of a batch are answered one by one, each with its own reply line. On Windows, where
selectors cannot watch pipes and os.fork is absent, calls run one at a time.

readdef runs in the server's own current directory, with the server's environment, as an argument list (no shell).
Exit 0 (all found) and 1 (not found) are normal results; exit 2 and a crash or timeout are tool errors.
Stdout carries protocol messages only. Python stdlib only.
"""

import contextlib
import errno
import importlib
import json
import math
import os
import re
import select
import selectors
import shlex
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Generator
from types import ModuleType

VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
TIMEOUT_S = 60.0
LONGEST_S = 2_000_000.0  # poll() takes its timeout in milliseconds as a C int
GRACE_S = 0.5  # what a call has to end on SIGTERM before it is killed
ARGUMENTS = ("names", "locations", "pattern", "calls", "paths", "outline", "style")
STYLES = ("names", "signatures", "code")
# Fields of other search tools that only cap how much is printed: ignored, with a line that says so. Every other unknown
# one is refused: it can be a misspelled `paths`, and without it the call would read more than was meant.
IGNORED = ("head_limit", "limit", "max_results")
SIGNALS = [signal.SIGTERM, signal.SIGINT] + ([signal.SIGHUP] if hasattr(signal, "SIGHUP") else [])

USAGE = (
    "usage: readdef-mcp   (the MCP server, over stdin and stdout)\n"
    "or: readdef-mcp --agents   (the instruction text for an agent that has its tool)\n"
    "or: readdef-mcp --version   (the version, copyright and license)"
)

# What --agents prints; docs/agents.md shows the same text.
AGENTS = (
    "When the task quotes an error message or text from the code, your first call is `mcp__readdef__read` with "
    "`pattern` set to its fixed words (for `unknown mode 'x'` search `unknown mode`), not Grep.\n"
    "To read code, use that tool instead of Read with line ranges, and give all you need in one call: `names` for "
    "definitions you know, not Grep (`*Backchannel` or `test_*` match a family), `locations` for lines you know, "
    "`calls` for where a name is called, `outline` only when you do not know the names.\n"
    "Use Read for an image or PDF, or a long file you need whole. "
    "Ask for names rather than whole files or folders: output counts against your context."
)

# The initialize result's instructions: a harness that defers tools still shows these, so they say when to search for
# the tool. Every session pays for them.
INSTRUCTIONS = (
    "Reading code or Markdown: definitions, sections, text hits or line ranges. "
    "Before sed, cat, grep or Read for that, search for the `read` tool."
)

TOOL = {
    "name": "read",
    "description": (
        "Print whole definitions and Markdown sections, with line numbers, by name, line or regex. "
        "Replaces Read with line ranges and sed -n."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "names": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Definitions, Class.method, '# Heading' or a changelog release ('1.2.3', 'Unreleased'). "
                    "FILE:NAME looks in that file only. `*`/`?` match a family, as in '*Backchannel' or 'test_*'."
                ),
            },
            "locations": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "FILE:LINE (the definition around it), FILE:A-B,C-D (those lines; a function starting in them is"
                    " finished, to 250 lines) or FILE (whole). FILE may be a glob, a folder or REF:path at a git"
                    " revision (HEAD:src/a.py; also in paths and outline)."
                ),
            },
            "pattern": {
                "type": "string",
                "description": "Regex: the function or section around each hit. With `paths`, `locations` print too.",
            },
            "calls": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Bare names, no file (narrow with paths): one path:line: caller: text line per call."
                    " Class.method matches the last name."
                ),
            },
            "outline": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Files, FILE:A-B or folders (not the root): definitions with line ranges, no bodies; signatures"
                    " for files, names for folders."
                ),
            },
            "style": {
                "type": "string",
                "enum": ["names", "signatures", "code"],
                "description": (
                    'Outline style. "signatures" with names: no bodies. "names" with pattern: one line per hit.'
                    ' "code" drops comment lines.'
                ),
            },
            "paths": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Files, folders or globs where names, calls and pattern are looked up; default: the current"
                    " folder, gitignored files skipped. For a name every component or plugin repeats, give its folder."
                ),
            },
        },
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
}
# What no program takes as an argument: a NUL ends it, and a lone surrogate, which JSON can write, has no UTF-8.
UNSENDABLE = re.compile(r"[\x00\ud800-\udfff]")
# A definition name as `calls` takes it: no path, no line; a container (Class.method) is taken as its last name,
# which is what the command matches.
IDENT = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
# One part of a name of `calls`: an IDENT, or a bash name such as `my-func`, as SHELL_NAME of readdef_core.
CALL_PART = re.compile(r"(?![-~0-9])(?=[0-9+@!^~-]*[A-Za-z_$])[A-Za-z0-9_$+@!^~-]+")
SEPARATOR = re.compile(r"::|\.|#")  # between a container's name and a name, as in readdef_core
DOTTED = rf"{CALL_PART.pattern}(?:(?:{SEPARATOR.pattern}){CALL_PART.pattern})*"
# The start of a result line of `calls`, "path:line: name: text", given back as a value of `calls`: the name in it, of
# the function around that call, is the one asked. A path holds one colon at most, as REF:path does.
RESULT_LINE = re.compile(rf"(?:[^:]+:)?[^:]+:\d+: ({DOTTED}): ")
# A name after its place, "path:line: name", "path:A-B: name" or "path:name: name": the last name is the one asked. The
# path does not narrow the search: it says where the name is, and its calls can be in any file.
PLACED_NAME = re.compile(rf"(?:[^:]+:)?[^:]+:(?:\d+(?:-\d+)?: ?|{DOTTED}: )({DOTTED})")
# Between the arguments for definitions and those of what follows them, the pattern search, the calls or the outline:
# no value holds a NUL.
OUTLINE = "\0outline"
PATTERN = "\0pattern"
SIGNATURES = "\0signatures"
CALLS = "\0calls"
# Before a line that readdef prints first, so that it is within the output limit.
NOTE = "\0note"
# Before the pairs that forgiven() gives for readdef to see which of them are a REF:path.
PLACED = "\0placed"
# The variable that gives readdef the arguments after each marker; those of PLACED and NOTE come last, so they are
# taken off first.
# The markers stand in check()'s arguments in the reverse of this order: each takes all that is left after it.
FOLLOWING = {
    PLACED: "READDEF_PLACED",
    NOTE: "READDEF_NOTE",
    SIGNATURES: "READDEF_SIGNATURES",  # nothing follows it: no bodies, of the names' definitions or after hit lines
    OUTLINE: "READDEF_OUTLINE",
    CALLS: "READDEF_CALLS",
    PATTERN: "READDEF_PATTERN",
}
OUTLINE_LINES = re.compile(r":-?\d[-\d,:]*$")  # the lines of a FILE:A-B


def timeout_s() -> float:
    """The seconds one readdef run may take, from READDEF_TIMEOUT_S; TIMEOUT_S when unset or unusable."""
    try:
        value = float(os.environ.get("READDEF_TIMEOUT_S", ""))
    except ValueError:
        return TIMEOUT_S
    return value if 0 < value <= LONGEST_S else TIMEOUT_S  # no nan: it compares false


def says_where(path: str, outline: list[str]) -> bool:
    """Whether `path` is one of the files of `outline`, or a folder that holds one, by the paths as written or with
    their symlinks followed. Relative ones are of the current folder, which is readdef's too; False when that folder
    is gone and one cannot be resolved.
    """
    outlined = [OUTLINE_LINES.sub("", value) for value in outline]
    for resolve in (os.path.abspath, os.path.realpath):
        try:
            target = resolve(path)
            files = [resolve(value) for value in outlined]
        except OSError:  # getcwd() of a relative path
            return False
        inside = os.path.join(target, "")
        if target in files or any(file.startswith(inside) and os.path.exists(file) for file in files):
            return True
    return False


def is_path(value: str) -> bool:
    """Whether a value of `calls` is a path and no name: it has a `/` and no line, or names a file or folder and is
    not spelled as a bare name, which a folder can share.
    """
    if "/" in value:
        return not OUTLINE_LINES.search(value)
    return not IDENT.fullmatch(value) and "\0" not in value and os.path.exists(value)


def call_name(value: str) -> str:
    """A value of `calls`, or the name in it when it is a result line or a name after its place."""
    m = RESULT_LINE.match(value) or PLACED_NAME.fullmatch(value)
    return m[1] if m else value


def core_module() -> ModuleType:
    """readdef_core of the file beside this one."""
    folder = os.path.dirname(os.path.realpath(__file__))
    if folder not in sys.path:
        # As in the start file readdef: before the installed packages, after the modules of Python's.
        sys.path.insert(next((i for i, p in enumerate(sys.path) if p.endswith("-packages")), len(sys.path)), folder)
    import readdef_core  # noqa: PLC0415 - here: only when a call or the stay-alive backend needs it

    if not getattr(readdef_core, "LOADED", False):
        del sys.modules["readdef_core"]  # read again by the next call
        raise ImportError(f"{readdef_core.__file__} is cut off")
    return readdef_core


def server_version() -> str:
    """The version of the readdef_core beside this file; "unknown" when it cannot be imported."""
    try:
        return core_module().VERSION
    except Exception:
        return "unknown"


def core_if_there() -> ModuleType | None:
    """core_module(), or None where there is none to import: the calls then go to a READDEF_BIN that has its own."""
    try:
        return core_module()
    except Exception:  # also a file that is cut off, as during an upgrade: the calls then say what is wrong
        return None


def file_part(value: str) -> str:
    """What stands before the first colon of `value` that is not the one of a Windows drive: without a core to read a
    FILE:NAME or FILE:LINE, its FILE.
    """
    return re.split(r"(?<!\A[A-Za-z]):", value, maxsplit=1)[0]


def looked_names(names: list[str], others: list[str]) -> list[str]:
    """Those of `names` that readdef looks up in `paths`, as its core reads each: not a FILE:NAME, a FILE:LINE or a
    path, which say where themselves. `others` are the other values that are arguments of the same run.
    """
    core = core_if_there()
    if core is None:  # what is a file, or says one, is no name
        return [name for name in names if "\0" not in name and not os.path.exists(file_part(name))]
    markdown = any(value.lower().endswith(core.MARKDOWN) and os.path.isfile(value) for value in [*names, *others])
    return [name for name in names if "\0" not in name and core.looked_up(name, markdown=markdown)]


def named_file(value: str) -> str:
    """The FILE of a FILE:NAME, else `value` as it is."""
    if "\0" in value:
        return value
    core = core_if_there()
    if core is None:
        return file if os.path.isfile(file := file_part(value)) else value
    scoped = core.scoped_in(value)
    return scoped[0] if scoped else value


def placed(value: str, paths: list[str], *, file: bool = False) -> str:
    """`value`, a FILE:NAME or FILE:A-B, or with `file` also a FILE alone, whose relative FILE is not there, with the
    one file of `paths` that it names in its place: below a folder of them, or one of them by its bare name; else
    `value` as it is. A FILE with `..` stays: it can name a file outside `paths`.
    """
    m = re.match(r"([^:]+):(?!:)", value)  # not `std::fs`, a name in two parts
    name = m[1] if m else value if file else ""
    if not name or UNSENDABLE.search(value) or os.path.isabs(value) or os.path.exists(value) or os.path.exists(name):
        return value
    if ".." in re.split(r"[/\\]", name):
        return value
    files = [path for path in paths if os.path.basename(path) == name and os.path.isfile(path)]
    files += [below for path in paths if os.path.isfile(below := os.path.join(path, name))]
    if len({os.path.realpath(found) for found in files}) != 1 or (m and core_if_there() is None):
        return value
    return files[0] + value[len(name) :]


def may_be_revision(value: str) -> bool:
    """Whether `value` is spelled as a REF:path, so that git has to say whether its REF is a revision. A heading is
    none. False without a core, which placed() then does not need it for.
    """
    core = core_if_there()
    split = None if core is None else core.split_rev_path(value)
    return split is not None and not split[1].startswith("#")


def forgiven(args: dict) -> tuple[dict, list[str], list[str]]:
    """`args` with the slips whose meaning is plain put right, the lines that say so, and pairs for PLACED: a value
    whose FILE was taken from `paths`, then that value as asked, where it is spelled as a REF:path too and is read so
    when git resolves its REF. git can be slow, so it is the call that asks it. Whatever else is wrong stays
    for check(). A `style` in quotes loses them; a field of IGNORED is left out when something is left to read;
    FILE:1-0 is the whole FILE; a lone FILE:/REGEX/ is the pattern REGEX in FILE; a lone CHANGELOG.md:1.2.3 is that
    release in that file; and a relative FILE that is not there, in FILE:NAME, FILE:A-B or `locations`, is the one
    file of `paths` that it names.
    """
    args = dict(args)
    notes = []
    revisions: list[str] = []
    asked = ("names", "locations", "calls", "outline", "pattern")
    if (extra := sorted(set(args) & set(IGNORED))) and any(args.get(key) for key in asked):
        for key in extra:
            del args[key]
        notes.append(f"readdef: ignored unknown argument: {', '.join(extra)}")
    if isinstance(style := args.get("style"), str) and style.strip("\"'") in STYLES:
        args["style"] = style.strip("\"'")
    lists = {}
    for key in ("names", "locations", "paths"):
        value = args.get(key, [])
        value = [value] if isinstance(value, str) and value else value
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            return args, notes, []  # check() says what is wrong with it
        lists[key] = value
    names, locations, paths = lists["names"], lists["locations"], lists["paths"]
    for key in ("names", "locations"):
        values = []
        for asked_value in lists[key]:
            found = value = placed(asked_value, paths, file=key == "locations")
            if (
                key == "locations"
                and (m := re.fullmatch(r"(.+):1-0", value))
                and not os.path.exists(value)
                and os.path.isfile(m[1])
            ):
                value = f"{m[1]}:1-"
            if found != asked_value and may_be_revision(asked_value):
                revisions += [value, asked_value]
            values.append(value)
        if values != lists[key]:
            args[key] = values
    others = [key for key in ("calls", "outline", "pattern") if args.get(key)]
    if (
        not (others or names)
        and len(locations) == 1
        and (m := re.fullmatch(r"(.+):/(.+)/", locations[0]))
        and not os.path.exists(locations[0])
        and os.path.isfile(m[1])
        and all(says_where(path, [m[1]]) for path in paths)  # a search in other paths would be of more than FILE
    ):
        args["locations"], args["pattern"] = [m[1]], m[2]
        args.pop("paths", None)
    if (
        not (others or locations or paths)
        and len(names) == 1
        and (m := re.fullmatch(r"(.+):([^:]+)", names[0]))
        and not os.path.exists(names[0])
        and os.path.isfile(m[1])
        and (core := core_if_there())
        and m[1].lower().endswith(core.MARKDOWN)
        and core.release_key(core.plain_title(m[2]))
        and not core.scoped_in(names[0])
    ):
        args["names"], args["paths"] = [m[2]], [m[1]]
    return args, notes, revisions


def paths_note(args: dict) -> str:
    """The line for a path of `paths`, or one in `calls`, that check() leaves out because nothing is looked up there;
    none for paths that only say where the files of `outline`, `locations` or a FILE:NAME are.
    """
    values = {key: args.get(key) or [] for key in ("names", "locations", "calls", "paths", "outline")}
    values = {key: [value] if isinstance(value, str) else value for key, value in values.items()}
    calls = [call_name(value) for value in values["calls"]]
    if (
        not (values["paths"] or any(map(is_path, calls)))
        or args.get("pattern") is not None
        or not all(map(is_path, calls))
        or looked_names(values["names"], [*values["locations"], *values["paths"]])
    ):
        return ""
    files = [*values["outline"], *map(named_file, [*values["names"], *values["locations"]])]
    if values["paths"] and all(says_where(path, files) for path in values["paths"]):
        return ""
    return "readdef: paths ignored: with no name to look up there; give a file to print in locations"


def check(args: object) -> list[str]:
    """The readdef arguments for the tool's arguments, or ValueError saying what is wrong.

    No name, location or path may start with "-": readdef reads a leading dash as its own option ("-e" switches
    the whole call to pattern search, "--near" is stripped, "-h" prints its usage and exits 0), never as a name.
    A file whose name starts with "-" is named "./name". A pattern is safe: it stands directly after "-e",
    which takes it as its argument. A `calls` value must be a name or a path, not a FILE:LINE; of a result line
    of `calls`, or of a name after its place, the name is taken, and a path in `calls` goes to `paths`. An `outline`
    value is a file, a FILE:A-B or a folder; `style` forces the outline style, and "names" or "signatures" gives the
    hits of `pattern` one line each. "signatures" also prints the definitions of `names` as signatures, after the
    arguments of which SIGNATURES then stands last, as it does with `pattern`, whose hit lines then get no code after
    them; `locations` print their lines whatever the style.

    All of these go together, each answered as if asked alone, but that a pattern without `locations` or `paths` is
    searched in the files of `outline`, and one without `paths` in `locations`, which are then not printed unless
    there are `names`. The first arguments are for the definitions and locations, or for the pattern or the calls
    when there is nothing before them; then PATTERN and the arguments of -e, when they are not first; CALLS and the
    names and paths for --call-lines, when there are `locations` or `pattern`; OUTLINE and the arguments of
    --outline, when there is something before it.

    `paths` says where names are looked up; without names, calls or pattern it may only repeat files of `outline` or
    name folders that hold them, which is then left out. With nothing to look up there (no calls or pattern, and no
    name without its own file) it is ignored, as paths_note() says.
    One non-empty string given for `names`, `locations`, `paths`, `calls` or `outline` is read as a list of
    that one string, not split; every check below applies to it as to a list element.
    """
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    if unknown := sorted(set(args) - set(ARGUMENTS)):
        raise ValueError(f"unknown argument: {', '.join(unknown)}")
    if "style" in args:
        style = args["style"]
        if style not in STYLES:  # null, a list, a number: refused, as a null list is
            raise ValueError(f'style must be "names", "signatures" or "code", not {style!r}')
    else:
        style = None
    lists = {}
    for key in ("names", "locations", "paths", "calls", "outline"):
        value = args.get(key, [])
        if isinstance(value, str) and value:
            value = [value]  # one string is a list of that one string
        if not isinstance(value, list) or any(not isinstance(v, str) or not v for v in value):
            raise ValueError(f"{key} must be a non-empty string or an array of non-empty strings")
        for v in value:
            if v.startswith("-"):
                raise ValueError(
                    f"{key} value {v!r} starts with '-': readdef would read it as an option; name a file ./-name"
                )
        lists[key] = value
    pattern = args.get("pattern")
    if pattern is not None and (not isinstance(pattern, str) or not pattern):
        raise ValueError("pattern must be a non-empty string")
    names, locations, paths, calls, outline = (
        lists["names"],
        lists["locations"],
        lists["paths"],
        lists["calls"],
        lists["outline"],
    )
    if style == "code" and not (names or locations or calls or pattern is not None):
        raise ValueError(
            'style "code" leaves comments out of source, and outline prints none; give names, locations or pattern'
        )
    if not names and not locations and not calls and not outline and pattern is None:
        raise ValueError("give at least one of names, locations, calls, outline or pattern")
    calls = [call_name(value) for value in calls]
    if where := [value for value in calls if is_path(value)]:
        calls = [value for value in calls if value not in where]
        paths = list(dict.fromkeys([*paths, *where]))
        if not (calls or names or locations or pattern is not None):
            raise ValueError(f'calls takes names; give the name with {where[0]!r}, e.g. "calls": ["async_load"]')
    for value in calls:
        if not all(CALL_PART.fullmatch(part) for part in SEPARATOR.split(value)):
            raise ValueError(f'calls takes names, not {value!r}; e.g. "calls": ["async_load"]')
    if any(UNSENDABLE.search(v) for v in [*names, *locations, *paths, *calls, *outline, pattern or ""]):
        raise ValueError("a name, location, pattern, path or outline file holds a NUL or a lone surrogate")
    if outline and paths and not (names or calls or pattern is not None):
        if not all(says_where(path, outline) for path in paths):
            raise ValueError(
                "paths says where names are looked up, so give names with it, or give the path in outline, e.g."
                ' {"outline": ["src/a.py"]}'
            )
        paths = []  # they only say where the outlined files are, and as a path alone would be printed whole
    looked = looked_names(names, [*locations, *paths]) if paths else []
    if not looked and not calls and pattern is None:
        paths = []  # nothing is looked up in them, and beside locations readdef would print them whole
    code = ["--code"] if style == "code" else []  # for what prints source; an outline keeps its own style
    one_line = style in ("names", "signatures")
    first: list[str] = []
    then: list[str] = []
    if pattern is not None:
        found = ["-e", pattern, *(["--names"] if one_line else [])]
        where = [*locations, *paths] or outline
        if names or (locations and paths):  # locations are printed; without names, `paths` alone is then searched
            first = [*code, *names, *locations, *(paths if looked else [])]
            then = [PATTERN, *found, *(where if names else paths)]
        else:
            first = [*found, *code, *where]
        if calls:
            then += [CALLS, *calls, *paths]
    elif calls:
        if locations:
            # Not as `--call-lines` on the command line, which takes a file before it as a limit and does not print it.
            first = [*code, *names, *locations, *(paths if looked else [])]
            then = [CALLS, *calls, *paths]
        else:
            first = [*code, *names, "--call-lines", *calls, *paths]
    elif names or locations:
        first = [*code, *names, *locations, *paths]
    if outline:
        files = [*([f"--{style}"] if one_line else []), *outline]
        if not first:
            return ["--outline", *files]
        then += [OUTLINE, *files]
    if style == "signatures" and (names or pattern is not None):
        then.append(SIGNATURES)
    return [*first, *then]


def command_line(argv: list[str]) -> tuple[list[str], dict[str, str]]:
    """The arguments and environment of the readdef run for check()'s `argv`: what follows OUTLINE is outlined, and
    what follows CALLS has its calls listed, after the definitions in the same run. readdef takes it from the
    variable of FOLLOWING.
    """
    env = {key: value for key, value in os.environ.items() if key not in FOLLOWING.values()}
    for marker, variable in FOLLOWING.items():
        if marker in argv:
            at = argv.index(marker)
            argv, env[variable] = argv[:at], json.dumps(argv[at + 1 :])
    return argv, env


# The modules a forked worker would otherwise import lazily during a call: every module readdef_core imports
# inside a function — re-derive with: grep -nE '^[[:space:]]+(import|from)[[:space:]]' src/readdef_core.py |
# grep -vE '^[0-9]+:(import|from)[[:space:]]' (resource sits in a module-level platform if, so the core import
# itself loads it) — plus this file's own on the worker's paths (ctypes in _death_signal, traceback
# in _work's crash path; readdef_start in _command is parent-only). Their own imports come along: glob with
# pathlib, struct with ctypes, heapq with difflib, random and weakref with tempfile. math already sits at this
# file's top; it is listed to keep the list identical to readdef_core's. _preload imports them in the parent,
# once, before readdef_core, so a worker never pays an import during a call;
# test_a_forked_call_imports_no_new_module fails when a call of any kind still imports one.
LAZY_IMPORTS = ("pathlib", "ctypes", "warnings", "tokenize", "tempfile", "difflib", "math", "shlex", "traceback", "pwd")


class _State:
    """The backend choice, the preloaded core and the subprocess death-signal hook, set once."""

    backend: str | None = None  # "fork" or "subprocess"
    core: ModuleType | None = None  # readdef_core, imported when the fork backend starts
    stamp: tuple[int, ...] | None = None  # _core_stamp() of the preloaded core
    preexec_tried: bool = False  # whether the subprocess death-signal hook was already built
    preexec: Callable[[], None] | None = None  # PR_SET_PDEATHSIG for subprocess children, Linux only


_state = _State()


def _stay_alive_requested() -> bool:
    """Whether to stay alive: unless READDEF_STAY_ALIVE is 0, a READDEF_BIN is named or os.fork is absent."""
    return os.environ.get("READDEF_STAY_ALIVE") != "0" and not os.environ.get("READDEF_BIN") and hasattr(os, "fork")


def _core_stamp() -> tuple[int, ...] | None:
    """What tells whether the file of the preloaded core was replaced since; None when it is gone."""
    assert _state.core is not None
    try:
        found = os.stat(str(_state.core.__file__))
    except OSError:
        return None
    return found.st_dev, found.st_ino, found.st_size, found.st_mtime_ns


def select_backend() -> str:
    """The backend: "fork", the stay-alive one, unless _stay_alive_requested() or the preload says "subprocess"; a
    failed preload warns and never fails a call.
    """
    if _state.backend is not None:
        return _state.backend
    if not _stay_alive_requested():
        _state.backend = "subprocess"
        return _state.backend
    try:
        _state.core = _preload()
    except Exception as e:  # no core to run in a worker: the command still runs per call
        print(f"readdef-mcp: cannot stay alive ({e}); running readdef per call", file=sys.stderr)
        _state.backend = "subprocess"
        return _state.backend
    _state.stamp = _core_stamp()
    _state.backend = "fork"
    return _state.backend


def _preload() -> ModuleType:
    """Import readdef_core beside this file and compile its lazy regexes, once, in the parent.

    A worker is forked from this state: it starts each call with the imports and the compiled patterns already
    there, and what a call changes in its own copy of the module's globals dies with the worker. LAZY_IMPORTS goes
    in first, so a worker never pays an import during a call.
    """
    for name in LAZY_IMPORTS:
        # A module this Python cannot import stays lazy: the worker imports it then, as the command does.
        with contextlib.suppress(Exception):
            importlib.import_module(name)
    readdef_core = core_module()
    for value in vars(readdef_core).values():
        if type(value) is readdef_core.Lazy:
            value.pattern  # noqa: B018 - the access compiles the pattern, which re's cache and the instance keep
    return readdef_core


def _death_signal(parent: int) -> None:
    """Ask Linux to SIGKILL this worker when the server ends, so that a dead server leaves no worker behind.

    Best effort: without it a worker still ends once its output pipe to the dead server breaks.
    """
    if sys.platform != "linux":
        return
    try:
        import ctypes  # noqa: PLC0415 - not every Python is built with it

        ctypes.CDLL(None).prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG, as readdef_core.confine() does for ast-grep
    except Exception:
        return
    if os.getppid() != parent:  # the server ended before the line above
        os._exit(1)


def _work(core: ModuleType, argv: list[str], parent: int, pipes: tuple[int, int, int, int]) -> None:
    """The forked worker: run one call like the readdef command does, then os._exit. Never returns.

    `pipes` are (out_r, out_w, err_r, err_w). fd 0 becomes /dev/null (the server's stdin is the protocol pipe),
    fds 1 and 2 become the pipes to the parent (nothing but protocol goes to the server's stdout), and the worker
    starts its own session: the parent can end it and its children at once by their process group, and none of them
    has a terminal to prompt on. cli() installs the command's own signal handlers, so a signal that ends the worker
    still removes its temporary folder.
    """
    out_r, out_w, err_r, err_w = pipes
    code = 127
    try:
        for signum in SIGNALS:
            signal.signal(signum, signal.SIG_DFL)  # as a new process has them, not the server's handlers
        signal.pthread_sigmask(signal.SIG_UNBLOCK, SIGNALS)  # blocked by the server for the fork
        os.close(out_r)
        os.close(err_r)
        os.setsid()  # its own session and process group, without the server's terminal
        _death_signal(parent)
        with contextlib.suppress(OSError):
            sys.stdout.flush()  # what the server buffered goes to its own stdout, not to the call's pipe
            sys.stderr.flush()
        null = os.open(os.devnull, os.O_RDONLY)
        os.dup2(null, 0)
        os.dup2(out_w, 1)
        os.dup2(err_w, 2)
        for fd in (null, out_w, err_w):
            if fd > 2:
                os.close(fd)
        # A new writer for the pipe: the server's may hold that fd 1 can seek, as a file does, and cli() would then
        # fail to change its encoding.
        sys.stdout = open(1, "w", closefd=False)  # noqa: SIM115 - for as long as the worker lives
        argv, env = command_line(argv)
        for variable in FOLLOWING.values():
            os.environ.pop(variable, None)
        os.environ.update(env)
        sys.argv = ["readdef", *argv]
        try:
            core.cli()  # ends in os._exit(code); a signal's SystemExit comes out here
        except SystemExit as e:  # stop(), on a signal: the temporary folder is already removed
            code = e.code if isinstance(e.code, int) else 1
    except BaseException:
        # A crash of the call, not of the server: the traceback goes to the error pipe and only this worker ends.
        # Exit 1 with a traceback, as the command does, so that the call is a tool error and not a "not found".
        code = 1
        with contextlib.suppress(OSError):
            import traceback  # noqa: PLC0415 - only on this path

            traceback.print_exc()
    finally:
        os._exit(code)


def _pipes() -> tuple[int, int, int, int]:
    """(out_r, out_w, err_r, err_w) for one call; nothing stays open when the second pipe cannot be made."""
    out_r, out_w = os.pipe()
    try:
        err_r, err_w = os.pipe()
    except OSError:
        os.close(out_r)
        os.close(out_w)
        raise
    return out_r, out_w, err_r, err_w


def _command() -> str:
    """The readdef to run per call: READDEF_BIN, else the one beside this command, else readdef on PATH.

    The one beside the command starts the same readdef_core.py a forked worker runs, so a server on the
    subprocess backend answers exactly like a warm one.
    """
    binary = os.environ.get("READDEF_BIN")
    if binary:
        return binary
    try:
        from readdef_start import beside  # noqa: PLC0415 - already imported when mcp() started this server
    except ImportError:
        return "readdef"
    return beside("readdef") or "readdef"


def _located(binary: str) -> str:
    """`binary` as it is started: a bare name is looked up on PATH as the core looks up rg, never in the working folder.
    FileNotFoundError when it is not there.
    """
    if os.path.dirname(binary):
        return binary
    if core := core_if_there():
        return core.program(binary)
    exe = sys.platform == "win32" and os.path.splitext(binary)[1].lower() not in (".exe", ".com", ".bat", ".cmd")
    name = binary + ".exe" if exe else binary
    for folder in os.environ.get("PATH", os.defpath).split(os.pathsep):
        folder = folder.strip('"') if sys.platform == "win32" else folder
        path = os.path.join(folder, name)
        if os.path.isabs(folder) and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), binary)


def _pdeathsig() -> Callable[[], None] | None:
    """The preexec_fn that SIGKILLs a subprocess child when this server dies (Linux's PR_SET_PDEATHSIG).

    Without it, a SIGKILLed server would leave a subprocess-backend call running until it finished on its own;
    forked workers already have the same protection via _death_signal. ctypes is loaded here in the parent and
    only the prctl call runs in the child, as readdef_core's confine() does for ast-grep — safe because the
    server is one thread. Any failure means no hook, never a failed call.
    """
    if not _state.preexec_tried:
        _state.preexec_tried = True
        if sys.platform == "linux":
            try:
                import ctypes  # noqa: PLC0415 - here: only when a subprocess call starts

                libc = ctypes.CDLL(None)
                parent = os.getpid()

                def preexec() -> None:
                    with contextlib.suppress(Exception):
                        libc.prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG
                    if os.getppid() != parent:  # the server ended before the line above
                        os._exit(1)

                _state.preexec = preexec
            except Exception:
                _state.preexec = None
    return _state.preexec


def error(ident: object, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}


def sayable(ident: object) -> bool:
    """Whether an answer can repeat this id: 1e999 reads as infinity, which JSON cannot write."""
    return isinstance(ident, str | int | None) or (isinstance(ident, float) and math.isfinite(ident))


def _result(ident: object, text: str, failed: bool) -> dict:
    """The tool result reply for one call."""
    return {"jsonrpc": "2.0", "id": ident, "result": {"content": [{"type": "text", "text": text}], "isError": failed}}


LOCATION = re.compile(r".+:-?\d+(?::\d+|-\d*)?(?:,-?\d+(?::\d+|-\d*)?)*:?")


FILE_NAME = re.compile(r"(.*[^:]):[^\s:,/\\]+(?:::[^\s:,/\\]+)*")  # as in readdef_core


def _tip_arguments(command: str) -> str:
    """The MCP arguments for a tip's readdef command line, as one JSON object, so that a hint in a reply tells the
    tool's caller what to give the tool, not a command line it cannot run. The command as a `names` list when it
    cannot be read."""
    try:
        argv = shlex.split(command)
    except ValueError:
        return json.dumps({"names": [command]})
    names: list[str] = []
    locations: list[str] = []
    paths: list[str] = []
    calls: list[str] = []
    outline: list[str] = []
    pattern: str | None = None
    style: str | None = None
    mode = "names"
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "-e" and i + 1 < len(argv):
            pattern, mode = argv[i + 1], "pattern"
            i += 2
            continue
        if a == "--outline":
            mode = "outline"
        elif a in ("--names", "--signatures", "--code"):
            style = a[2:]
        elif a in ("--callers", "--call-lines"):
            mode = "calls"
        elif a.startswith("-"):
            pass  # no MCP argument for it (--near, say); the rest still says what to give
        elif mode == "outline":
            outline.append(a)
        elif mode == "calls":
            name = all(CALL_PART.fullmatch(p) for p in SEPARATOR.split(a)) and not is_path(a)
            (calls if name else paths).append(a)
        elif mode == "pattern":
            (locations if LOCATION.fullmatch(a) or os.path.isfile(a) else paths).append(a)
        elif LOCATION.fullmatch(a) or os.path.isfile(a):
            locations.append(a)
        elif (scoped := FILE_NAME.fullmatch(a)) and os.path.isfile(scoped[1]):
            names.append(a)
        elif os.path.lexists(a) or "/" in a:
            paths.append(a)
        else:
            names.append(a)
        i += 1
    args: dict[str, object] = {}
    if names:
        args["names"] = names
    if locations:
        args["locations"] = locations
    if paths:
        args["paths"] = paths
    if calls:
        args["calls"] = calls
    if outline:
        args["outline"] = outline
    if pattern is not None:
        args["pattern"] = pattern
    if style is not None:
        args["style"] = style
    return json.dumps(args)


def _mcp_tips(text: str) -> str:
    """`text` with each tip line's command as MCP arguments instead of CLI syntax."""
    return "".join(
        f"tip: read with {_tip_arguments(line[len('tip: readdef ') :].rstrip())}\n"
        if line.startswith("tip: readdef ")
        else line
        for line in text.splitlines(keepends=True)
    )


def _map(stdout: bytes, stderr: bytes, code: int) -> tuple[str, bool]:
    """readdef's stdout plus its stderr lines, and whether the call is an error — shared by both backends.

    The command's exit code says it, by the command's one rule: it exits 0 when it printed something useful, also
    when another name or file was not found. So exit 0 and 1 (not found) are normal results, and exit 2 (bad use,
    or nothing useful) and a crash are tool errors. A Python crash exits 1 with a traceback on stderr: that is
    not a "not found". A call ended otherwise, by a signal, is an error unless it had printed something useful,
    which a reply marked as an error may lose: a harness may cut its middle. Tips name MCP arguments, not CLI
    syntax.
    """
    text = stdout.decode(errors="replace")
    err = stderr.decode(errors="replace").strip()
    useful = any(
        line and line not in ("--- outline ---", "--- pattern ---") and not line.startswith(("readdef: ", "tip: "))
        for line in text.splitlines()
    )
    if err:
        text += ("\n" if text and not text.endswith("\n") else "") + err + "\n"
    failed = "Traceback" in err or code == 2 or (code not in (0, 1) and not useful)
    return _mcp_tips(text) or (f"readdef exited with code {code}" if failed else ""), failed


def _line(reply: dict) -> str:
    """One reply as a single whole line."""
    return json.dumps(reply) + "\n"


def _send(reply: dict) -> None:
    """Write one reply at once and whole, for the Windows loop."""
    sys.stdout.write(_line(reply))
    sys.stdout.flush()


class _Start:
    """A read call to run side by side: its request id and its validated readdef arguments."""

    def __init__(self, ident: object, argv: list[str]) -> None:
        self.ident = ident
        self.argv = argv


class _Call:
    """One call in flight: its request id, arguments, deadline, process and pipes."""

    def __init__(self, ident: object, argv: list[str], limit: float, backend: str) -> None:
        self.ident = ident
        self.argv = argv
        self.limit = limit
        self.deadline = time.monotonic() + limit
        self.backend = backend
        self.pid: int | None = None
        self.proc: subprocess.Popen | None = None
        self.code: int | None = None
        self.fds: dict[int, str] = {}  # fd -> "out" or "err"
        self.out: list[bytes] = []
        self.err: list[bytes] = []


class _Signal(BaseException):
    """A catchable signal arrived: the loop unwinds, ends the calls in flight, and the signal is re-raised.

    Not an Exception: no handler on the way may take it for a failure and go on.
    """

    def __init__(self, signum: int) -> None:
        self.signum = signum


def _raise_signal(signum: int, frame: object) -> None:
    for other in SIGNALS:
        signal.signal(other, signal.SIG_IGN)  # a second signal does not cut the cleanup short
    raise _Signal(signum)


def _tool_call(ident: object, params: dict) -> dict | _Start:
    """The read call to run, its argument error as a tool result, or the unknown-tool error."""
    if params.get("name") != TOOL["name"]:
        return error(ident, -32602, "unknown tool")
    args, notes, revisions = params.get("arguments", {}), [], []
    if isinstance(args, dict):  # else check() refuses them
        args, notes, revisions = forgiven(args)
    try:
        argv = check(args)
    except ValueError as e:
        return _result(ident, str(e), True)
    if notes := [*notes, *filter(None, [paths_note(args)])]:
        argv = [*argv, NOTE, *notes]
    if revisions:
        argv = [*argv, PLACED, *revisions]
    return _Start(ident, argv)


def handle(message: object) -> dict | _Start | None:
    """The answer to one parsed message, None where none is due, or a _Start for a call to run side by side."""
    if not isinstance(message, dict) or not isinstance(message.get("method"), str) or not sayable(message.get("id")):
        if isinstance(message, dict) and ("result" in message or "error" in message):
            return None
        ident = message.get("id") if isinstance(message, dict) else None
        return error(ident if sayable(ident) else None, -32600, "invalid request")
    if "id" not in message:
        return None
    ident, method, params = message["id"], message["method"], message.get("params")
    params = params if isinstance(params, dict) else {}
    if method == "initialize":
        version = params.get("protocolVersion")
        result = {
            "protocolVersion": version if version in VERSIONS else VERSIONS[-1],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "readdef", "version": server_version()},
            "instructions": INSTRUCTIONS,
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": [TOOL]}
    elif method == "tools/call":
        return _tool_call(ident, params)
    else:
        return error(ident, -32601, "method not found")
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def _messages(line: bytes) -> list[object]:
    """The messages of one line, a batch's one by one; ValueError or RecursionError when it is not JSON."""
    message = json.loads(line)
    return message if isinstance(message, list) and message else [message]


@contextlib.contextmanager
def _blocked_signals() -> Generator[None, None, None]:
    """Block the cleanup signals while a call starts or ends, so a signal cannot orphan a half-registered call.

    A signal that arrives in this window stays pending and is delivered on unblock, when the window is over.
    A worker or subprocess inherits the mask and unblocks them itself; one sent to it before then waits for that.
    """
    if not hasattr(signal, "pthread_sigmask"):
        yield
        return
    signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_UNBLOCK, SIGNALS)


def _signal_call(call: _Call, signum: int) -> None:
    """Signal the process group of the call: its worker or subprocess and every child that one started."""
    assert call.pid is not None
    try:
        os.killpg(call.pid, signum)
    except OSError:
        if call.code is None:  # not reaped: the pid is still this call's
            with contextlib.suppress(OSError):
                os.kill(call.pid, signum)


class _Loop:
    """The single-threaded event loop: stdin, stdout and every call's pipes in one selector, calls side by side."""

    def __init__(self, backend: str) -> None:
        self.backend = backend
        # poll(), not the default epoll, which refuses a file or /dev/null as stdin or stdout.
        self.selector = selectors.PollSelector()
        self.calls: list[_Call] = []  # in flight; two can have the same request id
        self.by_fd: dict[int, _Call] = {}  # pipe fd -> call
        self.buf = b""  # of stdin, after the last whole line
        self.unsent = bytearray()  # of the replies, not yet taken by stdout
        self.eof = False

    def run(self) -> int:
        """Read requests and run calls side by side until stdin ends and every call in flight has been answered."""
        try:
            # stdin and stdout stay blocking: they can be one socket or terminal, whose flags others share. A read
            # after select() returns what is there, and write_stdout() writes no more than a writable pipe takes.
            self.selector.register(0, selectors.EVENT_READ)
            while True:
                for key, _ in self.selector.select(self.next_timeout()):
                    if key.fd == 0:
                        self.read_stdin()
                    elif key.fd == 1:
                        self.write_stdout()
                    else:
                        self.read_pipe(key.fd)
                self.reap_pending()
                self.expire()
                if self.eof and not self.calls and not self.unsent:
                    return 0
        finally:
            self.selector.close()

    def next_timeout(self) -> float | None:
        if any(not call.fds for call in self.calls):  # its pipes are at EOF, its process not yet reaped
            return 0.01
        if not self.calls:
            return None
        return max(0.0, min(call.deadline for call in self.calls) - time.monotonic())

    def read_stdin(self) -> None:
        """Read available stdin into the line buffer and dispatch complete lines; at EOF, drain the calls."""
        try:
            chunk = os.read(0, 65536)
        except BlockingIOError:
            return
        if not chunk:
            # End of stdin: no new requests, but the calls in flight finish and answer before the server exits,
            # so that closing stdin never orphans a worker or a grandchild.
            self.eof = True
            with contextlib.suppress(Exception):
                self.selector.unregister(0)
            chunk = b"\n"  # ends a last line that has no newline
        self.buf += chunk
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            if line.strip():
                self.dispatch(line)

    def dispatch(self, line: bytes) -> None:
        try:
            messages = _messages(line)
        except (ValueError, RecursionError):
            self.send(error(None, -32700, "parse error"))
            return
        for message in messages:
            if isinstance(message, dict) and "id" not in message and message.get("method") == "notifications/cancelled":
                self.cancel(message.get("params"))
                continue
            outcome = handle(message)
            if isinstance(outcome, _Start):
                self.start_call(outcome)
            elif outcome is not None:
                self.send(outcome)

    def send(self, reply: dict) -> None:
        """Queue one reply; it is written as stdout takes it, so a client that does not read stalls no call."""
        if not self.unsent:
            self.selector.register(1, selectors.EVENT_WRITE)
        self.unsent += _line(reply).encode()

    def write_stdout(self) -> None:
        # shortcut: a terminal as stdout can still block on this much; no MCP client is a terminal.
        try:
            sent = os.write(1, self.unsent[: select.PIPE_BUF])
        except BlockingIOError:
            return
        del self.unsent[:sent]
        if not self.unsent:
            self.selector.unregister(1)

    def start_call(self, start: _Start) -> None:
        """Start one call at once: its own forked worker or subprocess, registered before the fork."""
        if self.backend == "fork" and _core_stamp() != _state.stamp:
            # The preloaded core is the one from before an upgrade; the command runs what is installed now.
            print("readdef-mcp: readdef changed on disk; running readdef per call", file=sys.stderr)
            self.backend = "subprocess"
        call = _Call(start.ident, start.argv, timeout_s(), self.backend)
        self.calls.append(call)
        try:
            with _blocked_signals():
                if self.backend == "fork":
                    self.start_forked(call)
                else:
                    self.start_subprocess(call)
        except (ValueError, OSError, RecursionError, subprocess.SubprocessError) as e:
            self.drop(call)
            self.send(_result(call.ident, str(e), True))

    def start_forked(self, call: _Call) -> None:
        core = _state.core
        assert core is not None  # select_backend() preloaded it
        parent = os.getpid()
        out_r, out_w, err_r, err_w = _pipes()
        try:
            pid = os.fork()
        except OSError:
            for fd in (out_r, out_w, err_r, err_w):
                os.close(fd)
            raise
        if pid == 0:
            _work(core, call.argv, parent, (out_r, out_w, err_r, err_w))  # never returns
            os._exit(127)  # unreachable: _work ends in os._exit
        call.pid = pid
        os.close(out_w)
        os.close(err_w)
        self.watch(call, out_r, "out")
        self.watch(call, err_r, "err")

    def start_subprocess(self, call: _Call) -> None:
        binary = _command()
        death_signal = _pdeathsig()

        def preexec() -> None:
            signal.pthread_sigmask(signal.SIG_UNBLOCK, SIGNALS)  # blocked by the server for the start
            if death_signal:
                death_signal()

        argv, env = command_line(call.argv)
        out_r, out_w, err_r, err_w = _pipes()
        try:
            proc = subprocess.Popen(
                [_located(binary), *argv],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out_w,
                stderr=err_w,
                start_new_session=True,  # its own process group, so a kill reaches its rg and ast-grep too
                preexec_fn=preexec,  # noqa: PLW1509 - one thread, so Popen's fork meets no held lock
            )
        except (OSError, subprocess.SubprocessError) as e:
            for fd in (out_r, out_w, err_r, err_w):
                os.close(fd)
            raise ValueError(f"cannot run {binary}: {getattr(e, 'strerror', None) or e}") from None
        os.close(out_w)
        os.close(err_w)
        call.proc = proc
        call.pid = proc.pid
        self.watch(call, out_r, "out")
        self.watch(call, err_r, "err")

    def watch(self, call: _Call, fd: int, kind: str) -> None:
        os.set_blocking(fd, False)
        call.fds[fd] = kind
        self.by_fd[fd] = call
        self.selector.register(fd, selectors.EVENT_READ)

    def read_pipe(self, fd: int) -> None:
        call = self.by_fd.get(fd)
        if call is None:
            return
        try:
            chunk = os.read(fd, 65536)
        except BlockingIOError:
            return
        except OSError:
            chunk = b""
        if chunk:
            (call.out if call.fds[fd] == "out" else call.err).append(chunk)
            return
        with contextlib.suppress(Exception):
            self.selector.unregister(fd)
        with contextlib.suppress(OSError):
            os.close(fd)
        self.by_fd.pop(fd, None)
        del call.fds[fd]
        if not call.fds:
            self.try_finish(call)

    def poll(self, call: _Call) -> int | None:
        """The call's exit code if its process has ended, else None; remembers it."""
        if call.code is not None:
            return call.code
        if call.backend == "fork":
            if call.pid is None:
                return None
            try:
                done, status = os.waitpid(call.pid, os.WNOHANG)
            except ChildProcessError:
                return None
            if done != call.pid:
                return None
            call.code = os.waitstatus_to_exitcode(status)
        elif call.proc is not None:
            call.code = call.proc.poll()
        return call.code

    def try_finish(self, call: _Call) -> None:
        """Both pipes are at EOF: reap the process now, or defer to the next loop iterations."""
        delay = 0.0005
        deadline = time.monotonic() + 0.03
        while True:
            code = self.poll(call)
            if code is not None:
                self.finish(call, code)
                return
            if time.monotonic() >= deadline:
                return  # reap_pending() takes it from here
            time.sleep(delay)
            delay = min(delay * 2, 0.004)

    def reap_pending(self) -> None:
        for call in [call for call in self.calls if not call.fds]:
            code = self.poll(call)
            if code is not None:
                self.finish(call, code)

    def finish(self, call: _Call, code: int) -> None:
        text, failed = _map(b"".join(call.out), b"".join(call.err), code)
        _signal_call(call, signal.SIGKILL)  # what a killed or crashed readdef has left running
        self.drop(call)
        self.send(_result(call.ident, text, failed))

    def drop(self, call: _Call) -> None:
        for fd in list(call.fds):
            with contextlib.suppress(Exception):
                self.selector.unregister(fd)
            with contextlib.suppress(OSError):
                os.close(fd)
            self.by_fd.pop(fd, None)
        call.fds.clear()
        if call in self.calls:
            self.calls.remove(call)

    def end(self, calls: list[_Call]) -> None:
        """End these calls' process groups and reap them, so that nothing is left running; no reply is sent.

        SIGTERM first, on which readdef removes its temporary folder; what still runs after GRACE_S is killed. A
        signal to the server waits until then: these calls have left self.calls, so cleanup() would not find them.
        """
        with _blocked_signals():
            started = [call for call in calls if call.pid is not None]
            for call in started:
                _signal_call(call, signal.SIGTERM)
            for call in calls:
                self.drop(call)  # with the pipes closed, none of them waits for this server to read
            deadline = time.monotonic() + GRACE_S
            while any(self.poll(call) is None for call in started) and time.monotonic() < deadline:
                time.sleep(0.002)
            for call in started:
                assert call.pid is not None
                _signal_call(call, signal.SIGKILL)
                if call.code is not None:
                    continue
                if call.backend == "fork":
                    with contextlib.suppress(ChildProcessError):
                        _done, status = os.waitpid(call.pid, 0)  # SIGKILL cannot be put off; this reaps it
                        call.code = os.waitstatus_to_exitcode(status)
                elif call.proc is not None:
                    call.code = call.proc.wait()

    def expire(self) -> None:
        """End the calls past their limit and answer each with its timeout error; other calls are untouched."""
        now = time.monotonic()
        late = [call for call in self.calls if call.code is None and now >= call.deadline]
        self.end(late)
        for call in late:
            self.send(_result(call.ident, f"readdef took longer than {call.limit:g} s", True))

    def cancel(self, params: object) -> None:
        """End the in-flight call the client cancelled; no reply is sent for it."""
        if not isinstance(params, dict):
            return
        ident = params.get("requestId")
        # By comparison, as the id can be anything JSON holds; the types too, as True == 1.
        self.end([call for call in self.calls if type(call.ident) is type(ident) and call.ident == ident])

    def cleanup(self) -> None:
        """End every call in flight and reap them: no worker or grandchild is left running."""
        self.end(list(self.calls))


def _run_sync(argv: list[str], limit: float) -> tuple[str, bool]:
    """One call start to finish, for the Windows loop; the POSIX loop runs calls side by side instead."""
    binary = _command()
    argv, env = command_line(argv)
    try:
        run = subprocess.run(
            [_located(binary), *argv],
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=limit,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return f"readdef took longer than {limit:g} s", True
    except OSError as e:
        return f"cannot run {binary}: {e.strerror or e}", True
    return _map(run.stdout, run.stderr, run.returncode)


def _one_at_a_time() -> int:
    """Windows: selectors cannot watch pipes and os.fork is absent, so calls run one at a time."""
    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        try:
            messages = _messages(line)
        except (ValueError, RecursionError):
            _send(error(None, -32700, "parse error"))
            continue
        for message in messages:
            outcome = handle(message)
            if isinstance(outcome, _Start):
                text, failed = _run_sync(outcome.argv, timeout_s())
                _send(_result(outcome.ident, text, failed))
            elif outcome is not None:
                _send(outcome)
    return 0


def main() -> int:
    argv = sys.argv[1:]
    if argv == ["--agents"]:
        print(AGENTS)
        return 0
    if argv:
        code = 0 if argv in (["-h"], ["--help"]) else 2
        if argv != ["--version"]:
            print(USAGE)
        else:
            try:
                print(core_module().VERSION_TEXT)
                code = 0
            except Exception as e:  # as in select_backend(): a broken core can raise anything
                print(f"readdef-mcp: cannot read the version ({e})", file=sys.stderr)
        return code
    if os.name == "nt":
        return _one_at_a_time()
    backend = select_backend()  # to stay alive, this imports readdef_core here, in the parent
    for signum in SIGNALS:
        signal.signal(signum, _raise_signal)
    loop = _Loop(backend)
    try:
        try:
            return loop.run()
        finally:
            loop.cleanup()  # also on an error: a failed write to stdout, say
    except _Signal as s:
        signal.signal(s.signum, signal.SIG_DFL)
        os.kill(os.getpid(), s.signum)  # die by the signal itself, after the cleanup
        return 128 + s.signum  # unreachable
    except BrokenPipeError:
        return 0
