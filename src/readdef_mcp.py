"""MCP server "readdef" over stdio, for coding agents: one tool, read, that runs the readdef command.

It is the installed command readdef-mcp, started by mcp() in readdef_start.py. The tool lets an agent read code with
readdef instead of Read with line ranges or sed -n.

Environment:
  READDEF_TIMEOUT_S  seconds one call may take (default 60; also for a value that is not above 0 and at most
                     2000000)
  READDEF_MAX_CHARS  not read here: passed through to readdef, which caps its own output at that many
                     characters (default 24000)
  READDEF_STAY_ALIVE 0: fork no workers, run each call in a Python of its own.

By default the server stays alive: it keeps readdef_core imported, its lazy regexes compiled and its lazy imports
preloaded, and runs each call in a worker forked from it, so no call starts a Python. Calls then run side by side. The
server is one thread running one selector loop over stdin and every call's pipes: a request forks its worker at once
and no call waits for another. Forking happens only in this thread, never while another thread holds the import or
stdout lock, which is what can hang a forked child. Each reply is written as one whole line with its own request id,
so replies never interleave and may arrive in any order; a call's timeout, crash or output cap fails only that call. A
cancel notification ends that call's processes without a reply; a signal ends every call in flight; at the end of
stdin the calls in flight finish and answer before the server exits. Nothing is left running in any of these cases. A
call is ended with SIGTERM, on which readdef removes its temporary folder, and what still runs GRACE_S later is
killed. Replies are written as stdout takes them, so a client that does not read stalls no call.

Without os.fork (Windows), with READDEF_STAY_ALIVE=0 or when readdef_core cannot be imported, each call runs in a
Python of its own, and all of the above holds, with threads in place of the selector: they only wait on stdin, stdout
and the calls' pipes, and the main thread does everything else. Windows has no process groups and no SIGTERM: there a
call is ended with taskkill, together with all it started, and it leaves its temporary files.

The requests of a batch are answered one by one, each with its own reply line. From the time readdef_core.py is
replaced on disk, as by an upgrade, every call is answered with the request to restart the server.

readdef runs in the server's own current directory, with the server's environment, as an argument list (no shell).
Exit 0 (all found) and 1 (not found) are normal results; exit 2 and a crash or timeout are tool errors.
Stdout carries protocol messages only. Python stdlib only.
"""

import contextlib
import errno
import importlib
import io
import json
import math
import os
import queue
import re
import select
import selectors
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Generator
from types import ModuleType

# The digest of readdef_text.BUILD, written by tests/stamp.py: readdef_core refuses a server of another one.
BUILD = "4d157cd6681ee167"
VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
TIMEOUT_S = 60.0
LONGEST_S = 2_000_000.0  # poll() takes its timeout in milliseconds as a C int
GRACE_S = 0.5  # what a call has to end on SIGTERM before it is killed
TASKKILL_S = 2.0  # for all the taskkills of calls that end together, on Windows
DRAIN_ROUNDS = 64  # reads of each pipe before calls expire, so that one that keeps producing cannot hold that up
ARGUMENTS = ("names", "locations", "pattern", "calls", "paths", "outline", "style")
STYLES = ("names", "signatures", "code")
# Fields of other search tools that only cap how much is printed: ignored, with a line that says so. Every other unknown
# one is refused: it can be a misspelled `paths`, and without it the call would read more than was meant.
IGNORED = ("head_limit", "limit", "max_results")
SIGNALS = [signal.SIGTERM, signal.SIGINT] + ([signal.SIGHUP] if hasattr(signal, "SIGHUP") else [])
FOLDER = os.path.dirname(os.path.realpath(__file__))  # of this file and readdef_core.py
RESTART = "readdef: upgraded since this MCP server started: restart the readdef MCP server"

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
    "title": "readdef",  # what a client shows for a call, instead of the name: Read is another tool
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
                    " for files, names for folders. A..B, A.. (working tree): what a git diff changes."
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
    "annotations": {"title": "readdef", "readOnlyHint": True, "openWorldHint": False},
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
    if "\0" in value or not os.path.exists(value):
        return False
    core = core_if_there()
    if core is None:
        return not CALL_PART.fullmatch(value)
    return not (len(value.split()) == 1 and core.bare_name(value))


def call_name(value: str) -> str:
    """A value of `calls`, or the name in it when it is a result line or a name after its place."""
    m = RESULT_LINE.match(value) or PLACED_NAME.fullmatch(value)
    return m[1] if m else value


# The modules of the core that it imports only for the calls that need them.
WHEN_NEEDED: tuple[str, ...] = (
    "readdef_callers",
    "readdef_compare",
    "readdef_conditions",
    "readdef_diff",
    "readdef_outline",
    "readdef_pattern",
    "readdef_plugins",
)
NOT_OF_THE_CORE = ("readdef_mcp", "readdef_start")


def _loaded() -> list[str]:
    """The modules of the core that are imported."""
    return [name for name in sys.modules if name.startswith("readdef_") and name not in NOT_OF_THE_CORE]


@contextlib.contextmanager
def _whole_modules() -> Generator[None]:
    """Around imports of modules of the core: an ImportError when one of them is cut off, and after a failure none of
    them stays imported, so that the next call reads all of them again.
    """

    def whole() -> None:
        built = getattr(sys.modules.get("readdef_text"), "BUILT", ())
        for name in _loaded():
            if name not in built:
                raise ImportError(f"{sys.modules[name].__file__} is cut off", name=name)

    try:
        try:
            yield
        except Exception:
            whole()  # a cut module can fail another's import in any way: it is named while it is still there
            raise
        whole()
    except BaseException:
        for name in _loaded():
            del sys.modules[name]
        raise


def core_module() -> ModuleType:
    """readdef_core of the file beside this one."""
    if FOLDER not in sys.path:
        # As in the start file readdef: before the installed packages, after the modules of Python's.
        sys.path.insert(next((i for i, p in enumerate(sys.path) if p.endswith("-packages")), len(sys.path)), FOLDER)
    with _whole_modules():
        import readdef_core  # noqa: PLC0415 - here: only when a call or the stay-alive backend needs it

        if not getattr(readdef_core, "LOADED", False):
            raise ImportError(f"{readdef_core.__file__} is cut off", name="readdef_core")
    return readdef_core


def server_version() -> str:
    """The version of the readdef_core beside this file; "unknown" when it cannot be imported."""
    try:
        return core_module().VERSION
    except Exception:
        return "unknown"


def core_if_there() -> ModuleType | None:
    """core_module(), or None where there is none to import: the call then fails in its worker or Python, which says
    why.
    """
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
        return [
            name
            for name in names
            if "\0" not in name and (CALL_PART.fullmatch(name) or not os.path.exists(file_part(name)))
        ]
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
    """`args` with the slips whose meaning is plain put right, the lines that say so, and the pairs for `placed` of
    readdef_core.Request: a value whose FILE was taken from `paths`, then that value as asked, where it is spelled as a
    REF:path too and is read so when git resolves its REF. git can be slow, so it is the call that asks it. Whatever
    else is wrong stays for check(). A `style` in quotes loses them; a field of IGNORED is left out when something is
    left to read;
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
    if not (values["names"] or values["calls"]) and diffs(values["outline"]):
        return ""  # they narrow the diff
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
    # A FILE that is not there is looked for from `paths`, so they are not ignored; a text with spaces and no `/`
    # reads as a heading.
    core = core_if_there()
    for value in [*values["names"], *values["locations"]]:
        file = core.file_part(value) if core and "\0" not in value else file_part(value)
        if ("/" in file or not re.search(r"\s", file)) and not os.path.exists(value) and not os.path.exists(file):
            return ""
    return "readdef: paths ignored: with no name to look up there; give a file to print in locations"


def diffs(outline: list[str]) -> bool:
    """Whether a value of `outline` is a range of revisions, A..B or A.., whose diff `paths` then narrows."""
    core = core_if_there()
    return core is not None and any(".." in value and core.diff_range(value) for value in outline)


def check(args: object) -> dict[str, object]:
    """The words of readdef_core.Request for the tool's arguments, or ValueError saying what is wrong.

    No name, location or path may start with "-": readdef reads a leading dash as its own option ("-e" switches
    the whole call to pattern search, "--near" is stripped, "-h" prints its usage and exits 0), never as a name.
    A file whose name starts with "-" is named "./name". A pattern is safe: it stands directly after "-e",
    which takes it as its argument. A `calls` value must be a name or a path, not a FILE:LINE; of a result line
    of `calls`, or of a name after its place, the name is taken, and a path in `calls` goes to `paths`. An `outline`
    value is a file, a FILE:A-B or a folder; `style` forces the outline style, and "names" or "signatures" gives the
    hits of `pattern` one line each. "signatures" also prints the definitions of `names` as signatures, for which
    `signatures` is then set, as it is with `pattern`, whose hit lines then never give way to code; `locations` print
    their lines whatever the style.

    All of these go together, each answered as if asked alone, but that a pattern without `locations` or `paths` is
    searched in the files of `outline`, and one without `paths` in `locations`, which are then not printed unless
    there are `names`. `argv` holds the arguments for the definitions and locations, or for the pattern or the calls
    when there is nothing before them; `pattern` those of -e, when they are not in `argv`; `calls` the names and paths
    for --call-lines, when there are `locations` or `pattern`; `outline` those of --outline, when there is something
    before it.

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
    within = list(paths)  # the paths as given, before those of `calls` and also when nothing is looked up in them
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
    narrow: list[str] = []  # the paths that narrow the diff of a range in `outline`
    if outline and diffs(outline):
        narrow = paths
        # from:FILE goes on with the diff alone: it is no place to look names or a pattern up in.
        paths = [path for path in paths if not path.startswith(core_module().FROM) or os.path.exists(path)]
        if pattern is not None and not (locations or paths):
            raise ValueError(
                "a range in outline gives no files to search for pattern: give them in paths or locations, or ask for"
                " the pattern in another call"
            )
    if outline and narrow and not (names or calls or pattern is not None):
        outline, paths = [*outline, *narrow], []
        narrow = []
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
    then: dict[str, object] = {"within": within} if within else {}  # the words beside `argv`
    if pattern is not None:
        found = ["-e", pattern, *(["--names"] if one_line else [])]
        where = [*locations, *paths] or outline
        if names or (locations and paths):  # locations are printed; without names, `paths` alone is then searched
            first = [*code, *names, *locations, *(paths if looked else [])]
            then["pattern"] = [*found, *(where if names else paths)]
        else:
            first = [*found, *code, *where]
        if calls:
            then["calls"] = [*calls, *paths]
    elif calls:
        if locations:
            # Not as `--call-lines` on the command line, which takes a file before it as a limit and does not print it.
            first = [*code, *names, *locations, *(paths if looked else [])]
            then["calls"] = [*calls, *paths]
        else:
            first = [*code, *names, "--call-lines", *calls, *paths]
    elif names or locations:
        first = [*code, *names, *locations, *paths]
    if outline:
        files = [*([f"--{style}"] if one_line else []), *outline, *narrow]
        if not first:
            return {"argv": ["--outline", *files], **then}
        then["outline"] = files
    # A value that is the whole call keeps what it means on the command line.
    if (names or calls) and sum(map(len, lists.values())) + (pattern is not None) > 1:
        then["named"] = (len(names), len(calls))
    if style == "signatures" and (names or pattern is not None):
        then["signatures"] = True
    return {"argv": first, **then}


# The modules a forked worker would otherwise import lazily during a call: every module that a module of the core
# imports inside a function — re-derive with: grep -hE '^[[:space:]]+(import|from)[[:space:]]'
# $(ls src/readdef_*.py | grep -vE '_(mcp|start)\.py') | grep -v readdef_
# (resource sits in a module-level platform if, so the core import itself loads it) — plus this file's own on the
# worker's paths (ctypes in _death_signal, traceback in _work's crash path). Their own imports come along: glob with
# pathlib, struct with ctypes, heapq with difflib, random and weakref with tempfile. math already sits at this file's
# top; it is listed to keep the list identical to the core's. _preload imports them in the parent, once, before the
# core, so a worker never pays an import during a call; test_a_forked_call_imports_no_new_module fails when a call of
# any kind still imports one.
LAZY_IMPORTS = (
    "pathlib",
    "ctypes",
    "warnings",
    "tokenize",
    "tempfile",
    "difflib",
    "hashlib",
    "math",
    "shlex",
    "traceback",
    "pwd",
)


def _core_stamp() -> tuple[object, ...] | None:
    """What tells whether a file of the core was replaced; None when the core is gone."""
    try:
        names = os.listdir(FOLDER)
        if "readdef_core.py" not in names:
            return None
        ours = [name for name in sorted(names) if name.startswith("readdef_") and name.endswith(".py")]
        found = [(name, os.stat(os.path.join(FOLDER, name))) for name in ours if name[:-3] not in NOT_OF_THE_CORE]
    except OSError:
        return None
    return tuple((name, s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns) for name, s in found)


STARTED_STAMP = _core_stamp()  # taken before the core is imported, so that no replacement is missed


def select_backend() -> ModuleType | None:
    """The core to fork a worker per call from, or None for a Python per call: with
    READDEF_STAY_ALIVE=0, without os.fork, and when the core cannot be imported, which warns and never fails a call.
    """
    if os.environ.get("READDEF_STAY_ALIVE") == "0" or not hasattr(os, "fork"):
        return None
    try:
        return _preload()
    except Exception as e:
        print(f"readdef-mcp: cannot stay alive ({e}); starting a Python per call", file=sys.stderr)
        return None


def _preload() -> ModuleType:
    """Import the core beside this file, also the modules that only some calls need, and compile its lazy regexes,
    once, in the parent.

    A worker is forked from this state: it starts each call with the imports and the compiled patterns already
    there, and what a call changes in its own copy of the module's globals dies with the worker. LAZY_IMPORTS goes
    in first, so a worker never pays an import during a call.
    """
    for name in LAZY_IMPORTS:
        # A module this Python cannot import stays lazy: the worker imports it then, as the command does.
        with contextlib.suppress(Exception):
            importlib.import_module(name)
    readdef_core = core_module()
    with _whole_modules():
        for name in WHEN_NEEDED:
            importlib.import_module(name)
    for module in _loaded():
        for value in list(vars(sys.modules[module]).values()):
            if type(value) is readdef_core.Lazy:
                value.pattern  # noqa: B018 - the access compiles the pattern, which re's cache and the instance keep
    return readdef_core


def _death_signal(parent: int) -> None:
    """Ask Linux to SIGKILL this process of a call when the server ends, so that a dead server leaves none behind.

    Best effort: without it one still ends once its output pipe to the dead server breaks.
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


def _work(core: ModuleType, words: dict[str, object], parent: int, pipes: tuple[int, int, int, int]) -> None:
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
        try:
            core.cli(core.Request(**words))  # ends in os._exit(code); a signal's SystemExit comes out here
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


def error(ident: object, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}


def sayable(ident: object) -> bool:
    """Whether an answer can repeat this id: 1e999 reads as infinity, which JSON cannot write."""
    return isinstance(ident, str | int | None) or (isinstance(ident, float) and math.isfinite(ident))


def _result(ident: object, text: str, failed: bool) -> dict:
    """The tool result reply for one call."""
    return {"jsonrpc": "2.0", "id": ident, "result": {"content": [{"type": "text", "text": text}], "isError": failed}}


def _map(stdout: bytes, stderr: bytes, code: int) -> tuple[str, bool]:
    """readdef's stdout plus its stderr lines, and whether the call is an error.

    The command's exit code says it, by the command's one rule: it exits 0 when it printed something useful, also
    when another name or file was not found. So exit 0 and 1 (not found) are normal results, and exit 2 (bad use,
    or nothing useful) and a crash are tool errors. A Python crash exits 1 with a traceback on stderr: that is
    not a "not found". A call ended otherwise, by a signal, is an error unless it had printed something useful,
    which a reply marked as an error may lose: a harness may cut its middle.
    """
    text = stdout.decode(errors="replace")
    err = stderr.decode(errors="replace").strip()
    useful = any(
        line and line not in ("--- outline ---", "--- pattern ---") and not line.startswith("readdef: ")
        for line in text.splitlines()
    )
    if err:
        text += ("\n" if text and not text.endswith("\n") else "") + err + "\n"
    failed = "Traceback" in err or code == 2 or (code not in (0, 1) and not useful)
    return text or (f"readdef exited with code {code}" if failed else ""), failed


def _line(reply: dict) -> str:
    """One reply as a single whole line."""
    return json.dumps(reply) + "\n"


class _Start:
    """A read call to run: its request id and its validated words of readdef_core.Request."""

    def __init__(self, ident: object, words: dict[str, object]) -> None:
        self.ident = ident
        self.words = words


class _Call:
    """One call in flight: its request id, request, deadline, worker and pipes."""

    def __init__(self, ident: object, words: dict[str, object], limit: float) -> None:
        self.ident = ident
        self.words = words
        self.limit = limit
        self.deadline = time.monotonic() + limit
        self.pid: int | None = None
        self.proc: subprocess.Popen | None = None  # of a call that is not forked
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
    if _core_stamp() != STARTED_STAMP:
        # The server's own code and its preloaded core are those from before: they would answer for the new readdef.
        return _result(ident, RESTART, True)
    args, notes, revisions = params.get("arguments", {}), [], []
    if isinstance(args, dict):  # else check() refuses them
        args, notes, revisions = forgiven(args)
    try:
        words = check(args)
    except ValueError as e:
        return _result(ident, str(e), True)
    if notes := [*notes, *filter(None, [paths_note(args)])]:
        words["note"] = notes
    if revisions:
        words["placed"] = revisions
    return _Start(ident, words)


def handle(message: object) -> dict | _Start | None:
    """The answer to one parsed message, None where none is due, or a _Start for a call to run."""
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
    A worker or the Python of a call inherits the mask and unblocks them itself; one sent to it before then waits for
    that.
    """
    if not hasattr(signal, "pthread_sigmask"):
        yield
        return
    signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_UNBLOCK, SIGNALS)


def _signal_group(pid: int, signum: int, *, reaped: bool) -> None:
    """Signal the process group that a call's process leads: it and every child it started."""
    try:
        os.killpg(pid, signum)
    except OSError:
        if not reaped:  # the pid is still this call's
            with contextlib.suppress(OSError):
                os.kill(pid, signum)


def _reaped(pid: int) -> bool:
    """Reap the child `pid` if it has ended, without waiting; whether none of that pid is left to reap."""
    try:
        return os.waitpid(pid, os.WNOHANG)[0] == pid
    except ChildProcessError:
        return True


class _Loop:
    """The single-threaded event loop: stdin, stdout and every call's pipes in one selector, calls side by side."""

    def __init__(self, core: ModuleType) -> None:
        self.core = core
        # poll(), not the default epoll, which refuses a file or /dev/null as stdin or stdout.
        self.selector = selectors.PollSelector()
        self.calls: list[_Call] = []  # in flight; two can have the same request id
        self.by_fd: dict[int, _Call] = {}  # pipe fd -> call
        self.buf = b""  # of stdin, after the last whole line
        self.unsent = bytearray()  # of the replies, not yet taken by stdout
        self.unreaped: list[int] = []  # pids of ended calls whose processes outlived end()
        self.eof = False
        self.cancelled: list[_Call] = []  # to end together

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
        left = None
        if self.calls:
            left = max(0.0, min(call.deadline for call in self.calls) - time.monotonic())
        if self.unreaped:  # no event says that one has ended
            return GRACE_S if left is None else min(left, GRACE_S)
        return left

    def read_stdin(self) -> None:
        """Read available stdin into the line buffer and dispatch complete lines; at EOF, drain the calls."""
        try:
            chunk = os.read(0, 65536)
        except BlockingIOError:
            return
        if not chunk:
            with contextlib.suppress(Exception):
                self.selector.unregister(0)
        self.feed(chunk)
        self.end_cancelled()

    def feed(self, chunk: bytes) -> None:
        """Take what was read of stdin, b"" at its end, and dispatch the complete lines."""
        if not chunk:
            # End of stdin: no new requests, but the calls in flight finish and answer before the server exits,
            # so that closing stdin never orphans a worker or a grandchild.
            self.eof = True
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
        """Start one call at once in a worker forked for it, registered before the fork."""
        call = _Call(start.ident, start.words, timeout_s())
        self.calls.append(call)
        try:
            with _blocked_signals():
                self.start_forked(call)
        except (ValueError, OSError, RecursionError) as e:
            self.drop(call)
            self.send(_result(call.ident, str(e), True))

    def start_forked(self, call: _Call) -> None:
        parent = os.getpid()
        out_r, out_w, err_r, err_w = _pipes()
        try:
            pid = os.fork()
        except OSError:
            for fd in (out_r, out_w, err_r, err_w):
                os.close(fd)
            raise
        if pid == 0:
            _work(self.core, call.words, parent, (out_r, out_w, err_r, err_w))  # never returns
            os._exit(127)  # unreachable: _work ends in os._exit
        call.pid = pid
        os.close(out_w)
        os.close(err_w)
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
        """The call's exit code if its worker has ended, else None; remembers it."""
        if call.code is None and call.pid is not None:
            try:
                done, status = os.waitpid(call.pid, os.WNOHANG)
            except ChildProcessError:
                return None
            if done == call.pid:
                call.code = os.waitstatus_to_exitcode(status)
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
        self.unreaped = [pid for pid in self.unreaped if not _reaped(pid)]
        for call in [call for call in self.calls if not call.fds]:
            code = self.poll(call)
            if code is not None:
                self.finish(call, code)

    def finish(self, call: _Call, code: int) -> None:
        text, failed = _map(b"".join(call.out), b"".join(call.err), code)
        assert call.pid is not None
        if os.name != "nt":
            _signal_group(call.pid, signal.SIGKILL, reaped=True)  # what a killed or crashed readdef has left running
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

        SIGTERM first, on which readdef removes its temporary folder; what still runs after GRACE_S is killed and
        waited for, GRACE_S for all together. One whose kill was refused can run on: reap_pending() reaps it later. A
        signal to the server waits until this returns: these calls have left self.calls, so cleanup() would not find
        them.
        """
        with _blocked_signals():
            started = [call for call in calls if call.pid is not None]
            for call in started:
                assert call.pid is not None
                _signal_group(call.pid, signal.SIGTERM, reaped=call.code is not None)
            for call in calls:
                self.drop(call)  # with the pipes closed, none of them waits for this server to read
            deadline = time.monotonic() + GRACE_S
            while any(self.poll(call) is None for call in started) and time.monotonic() < deadline:
                time.sleep(0.002)
            for call in started:
                assert call.pid is not None
                _signal_group(call.pid, signal.SIGKILL, reaped=call.code is not None)
            left = [call.pid for call in started if call.code is None and call.pid is not None]
            deadline = time.monotonic() + GRACE_S
            while (left := [pid for pid in left if not _reaped(pid)]) and time.monotonic() < deadline:
                time.sleep(0.002)
            self.unreaped += left

    def expire(self) -> None:
        """End the calls past their limit and answer each with its timeout error; other calls are untouched."""
        now = time.monotonic()
        if any(call.code is None and now >= call.deadline for call in self.calls):
            self.drain()
        late = [call for call in self.calls if call.code is None and now >= call.deadline]
        self.end(late)
        for call in late:
            self.send(_result(call.ident, f"readdef took longer than {call.limit:g} s", True))

    def drain(self) -> None:
        """Take what the pipes hold by now: after a wait in end(), a call that finished in time is not yet read to the
        end of its pipes.
        """
        for _ in range(DRAIN_ROUNDS):
            ready = [key.fd for key, _ in self.selector.select(0) if key.fd > 1]
            if not ready:
                break
            for fd in ready:
                self.read_pipe(fd)
        self.reap_pending()

    def cancel(self, params: object) -> None:
        """Mark the in-flight call the client cancelled for end_cancelled(); no reply is sent for it."""
        if not isinstance(params, dict):
            return
        ident = params.get("requestId")
        # By comparison, as the id can be anything JSON holds; the types too, as True == 1.
        self.cancelled += [
            call
            for call in self.calls
            if type(call.ident) is type(ident) and call.ident == ident and call not in self.cancelled
        ]

    def end_cancelled(self) -> None:
        """End the calls cancelled since the last time, all in one end(), so that they share its waits."""
        calls, self.cancelled = self.cancelled, []
        self.end(calls)

    def cleanup(self) -> None:
        """End every call in flight and reap them: no worker or grandchild is left running."""
        self.end(list(self.calls))


# What a server that does not fork starts for each call: child() of the readdef_mcp in its folder, which the Python
# finds as core_module() finds the core.
CHILD = (
    "import sys; folder = sys.argv[1]; "
    "sys.path.insert(next((i for i, p in enumerate(sys.path) if p.endswith('-packages')), len(sys.path)), folder); "
    "import readdef_mcp; readdef_mcp.child(int(sys.argv[2]))"
)


def child(server: int) -> None:
    """The Python of one call: run the request on stdin, the words of readdef_core.Request, as the command does."""
    if hasattr(signal, "pthread_sigmask"):
        signal.pthread_sigmask(signal.SIG_UNBLOCK, SIGNALS)  # blocked by the server for the start
    _death_signal(server)
    words = json.load(sys.stdin)
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)  # not the pipe: rg would search what it reads there in place of the files
    os.close(null)
    # As cli() sets stdout: UTF-8 with LF line ends, as the server reads it.
    if isinstance(sys.stderr, io.TextIOWrapper):
        sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n")

    try:
        from readdef_text import refusing  # noqa: PLC0415 - found by CHILD's sys.path
    except Exception as e:
        from readdef_start import incomplete_text  # noqa: PLC0415 - only on this path

        incomplete_text(e)

    def call() -> None:
        core = core_module()
        core.cli(core.Request(**words))

    refusing(call, os.path.realpath(__file__))


def _kill_trees(procs: list[subprocess.Popen]) -> list[subprocess.Popen]:
    """Windows, which has no process groups: end the process of each call and all that it started. The taskkills run
    side by side, TASKKILL_S for all together. Returns them, to reap.
    """
    live = [proc for proc in procs if proc.poll() is None]
    root = os.environ.get("SYSTEMROOT", r"C:\Windows")
    taskkill = os.path.join(root, "System32", "taskkill.exe")
    killers: list[subprocess.Popen] = []
    for proc in live:
        with contextlib.suppress(OSError):
            command = [taskkill, "/F", "/T", "/PID", str(proc.pid)]
            null = subprocess.DEVNULL
            killers.append(subprocess.Popen(command, stdin=null, stdout=null, stderr=null))
    deadline = time.monotonic() + TASKKILL_S
    for killer in killers:
        with contextlib.suppress(subprocess.TimeoutExpired):
            killer.wait(max(0.0, deadline - time.monotonic()))
    for proc in [*killers, *live]:  # a taskkill that hangs, and a call where taskkill failed
        with contextlib.suppress(OSError):  # PermissionError: it still counts as running while it ends
            proc.kill()
    return killers


def _reap(procs: list[subprocess.Popen]) -> None:
    """Wait for killed processes, GRACE_S for all together. One whose kill was refused can run on: the server does not
    wait for it, and the thread of its call reaps it when it ends.
    """
    deadline = time.monotonic() + GRACE_S
    for proc in procs:
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(max(0.0, deadline - time.monotonic()))


def _thread(target: Callable[..., None], *args: object) -> threading.Thread:
    """Start a thread that does not keep the server from exiting. Start it with the signals blocked: it inherits the
    mask, so that they reach the main thread, which waits for them.
    """
    thread = threading.Thread(target=target, args=args, daemon=True)
    thread.start()
    return thread


class _Spawning(_Loop):
    """_Loop for a server that does not fork: a Python per call. A selector on Windows takes no pipes, so a thread
    reads stdin, one writes stdout and one per call reads its pipes. What they get goes into one queue, which the main
    thread takes from; they touch nothing else.
    """

    def __init__(self) -> None:  # without the selector and the core of _Loop
        self.calls = []
        self.buf = b""
        self.eof = False
        self.cancelled = []
        self.events: queue.Queue[tuple] = queue.Queue()  # (method for the main thread, its arguments...)
        self.replies: queue.Queue[bytes | None] = queue.Queue()  # to write; None after the last
        self.failed: OSError | None = None  # of stdout

    def run(self) -> int:
        with _blocked_signals():
            _thread(self.read_stdin)
            writer = _thread(self.write_stdout)
        while self.calls or not self.eof:
            with contextlib.suppress(queue.Empty):
                method, *args = self.events.get(timeout=self.next_timeout())
                method(*args)
                for _ in range(self.events.qsize()):  # all that is here, so that no call that ended counts as late
                    method, *args = self.events.get()
                    method(*args)
                self.end_cancelled()
            self.expire()
        self.replies.put(None)
        writer.join()
        if self.failed:
            self.fail(self.failed)
        return 0

    def next_timeout(self) -> float | None:
        left = None
        if self.calls:
            left = max(0.0, min(call.deadline for call in self.calls) - time.monotonic())
        if os.name == "nt":  # a wait there does not end on Ctrl+C
            return 0.5 if left is None else min(left, 0.5)
        return left

    def read_stdin(self) -> None:
        """The thread of stdin."""
        try:
            while True:
                try:
                    chunk = os.read(0, 65536)
                except BlockingIOError:  # a caller can have set it so
                    time.sleep(0.01)
                    continue
                self.events.put((self.feed, chunk))
                if not chunk:
                    return
        except OSError as e:
            self.events.put((self.fail, e))

    def write_stdout(self) -> None:
        """The thread of stdout: it alone waits for a client that does not read."""
        try:
            while (line := self.replies.get()) is not None:
                rest = memoryview(line)
                while rest:
                    try:
                        rest = rest[os.write(1, rest) :]
                    except BlockingIOError:
                        time.sleep(0.01)
        except OSError as e:
            self.failed = e
            self.events.put((self.fail, e))

    def fail(self, e: OSError) -> None:
        raise e

    def drain(self) -> None:
        """Nothing: the threads read the pipes, and run() takes all they have queued before calls expire."""

    def send(self, reply: dict) -> None:
        self.replies.put(_line(reply).encode())

    def start_call(self, start: _Start) -> None:
        call = _Call(start.ident, start.words, timeout_s())
        self.calls.append(call)
        try:
            with _blocked_signals():
                call.proc = subprocess.Popen(
                    [sys.executable, "-I", "-c", CHILD, FOLDER, str(os.getpid())],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    start_new_session=True,  # its own process group, so a kill reaches its rg and ast-grep too
                )
                call.pid = call.proc.pid
                _thread(self.wait_for, call, json.dumps(call.words).encode())
        except (OSError, RuntimeError) as e:  # RuntimeError: no thread can be started
            self.end([call])
            why = getattr(e, "strerror", None) or e
            self.send(_result(call.ident, f"cannot run {sys.executable}: {why}", True))

    def wait_for(self, call: _Call, words: bytes) -> None:
        """The thread of one call."""
        assert call.proc is not None
        out, err = call.proc.communicate(words)
        self.events.put((self.ended, call, out, err))

    def ended(self, call: _Call, out: bytes, err: bytes) -> None:
        if call not in self.calls or call in self.cancelled:  # cancelled or timed out: it gets no other reply
            return
        assert call.proc is not None
        call.out, call.err = [out], [err]
        self.finish(call, call.proc.returncode)

    def end(self, calls: list[_Call]) -> None:
        """As _Loop.end(); the thread of a call reads on until its pipes close, so that none waits for this server,
        and reaps a process that outlives the kill. On Windows it waits TASKKILL_S + GRACE_S at most.
        """
        with _blocked_signals():
            procs = [call.proc for call in calls if call.proc]
            for call in calls:
                self.drop(call)
            if os.name == "nt":
                _reap(procs + _kill_trees(procs))
                return
            for proc in procs:
                if proc.poll() is None:
                    _signal_group(proc.pid, signal.SIGTERM, reaped=False)
            deadline = time.monotonic() + GRACE_S
            for proc in procs:
                with contextlib.suppress(subprocess.TimeoutExpired):
                    proc.wait(max(0.0, deadline - time.monotonic()))
            for proc in procs:
                _signal_group(proc.pid, signal.SIGKILL, reaped=proc.returncode is not None)
            _reap(procs)


def _serve(core: ModuleType | None) -> int:
    """Serve stdin to its end: with a worker forked from `core` per call, or with a Python per call without one."""
    loop = _Spawning() if core is None else _Loop(core)
    try:
        return loop.run()
    finally:
        loop.cleanup()  # also on an error: a failed write to stdout, say


def version() -> int:
    """What --version prints."""
    try:
        print(core_module().VERSION_TEXT)
    except Exception as e:  # as in select_backend(): a broken core can raise anything
        print(f"readdef-mcp: cannot read the version ({e})", file=sys.stderr)
        return 2
    return 0


def main() -> int:
    argv = sys.argv[1:]
    if argv == ["--agents"]:
        print(AGENTS)
        return 0
    if argv:
        if argv == ["--version"]:
            return version()
        print(USAGE)
        return 0 if argv in (["-h"], ["--help"]) else 2
    if os.environ.get("READDEF_BIN"):
        print("readdef-mcp: READDEF_BIN is not used", file=sys.stderr)
    core = None
    if os.name != "nt":  # Windows forks no worker and has no signals to handle
        core = select_backend()  # to stay alive, this imports readdef_core here, in the parent
        for signum in SIGNALS:
            signal.signal(signum, _raise_signal)
    try:
        return _serve(core)
    except _Signal as s:
        signal.signal(s.signum, signal.SIG_DFL)
        os.kill(os.getpid(), s.signum)  # die by the signal itself, after the cleanup
        return 128 + s.signum  # unreachable
    except OSError as e:  # a client that closed stdout; Windows can say EINVAL for that
        if not (isinstance(e, BrokenPipeError) or (os.name == "nt" and e.errno == errno.EINVAL)):
            raise
        null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, 1)  # what sys.stdout still holds goes nowhere: no second error at shutdown
        return 0
