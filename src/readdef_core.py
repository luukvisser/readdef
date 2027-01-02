"""readdef NAME... [PATH...]: print the functions, methods, classes, types, constants and
variables named NAME, whole and with line numbers, from the comment above them, or their first decorator,
attribute or `template`, on, found with ast-grep's syntax tree. Local variables of functions are not results.
In C and C++ also macros, and ast-grep reads them a second time,
from a temporary copy without the preprocessor lines and macros that hide or cut a definition.

Arguments, in any order except that the first is a name even when a file or folder is called so, and a folder named
first, with a name after it, is looked up as a name too:
- NAME, or several split by spaces or commas. `Class.method`, `ns::Class::f` and `Class#method` print only what is in
  that container: an enclosing definition, a Go receiver, a Rust `impl` or `mod`, a C++ namespace or `Class::`.
  A NAME with `*` or `?` is a pattern and prints every matching definition, as in 'test_*'. A name that is no
  identifier is asked for as written: a Kotlin name in backticks, `Class.#name` or `FILE:#name` for a JavaScript
  private one, a C++ operator of punctuation, a bash name such as `my-func`. A bash name that a file, a folder or a
  glob of files also goes by is that path: ask for it as `FILE:my-func`.
- A Markdown heading: its section is printed up to the next heading, with its subheadings listed. An argument is a
  heading when it starts with `#`, or has a space and a Markdown file is named or it is no list of names. In a
  folder, headings are searched only for a heading and for a NAME without a definition in code, and for a NAME only in
  the same case: one that differs in case is named as near. A heading that nothing matches as a whole is also taken as
  the start of one, up to the end of a word, at the level of its `#`s; a NAME is too when every PATH is a Markdown
  file and no definition of it is found. The only such heading is printed, several are listed.
- A release of a Markdown changelog, by its version: `1.2.3`, `v1.2.3`, `[1.2.3]`, `Unreleased` or `[Unreleased]`,
  with or without a date or link after it. Its whole section is printed, up to the next heading of the same or a
  higher level, so subsections like `### Added` are inside it, and `--outline` gives the heading that range. Only the
  version is compared, without brackets, a leading `v` or case, as Keep a Changelog, release-please,
  conventional-changelog, towncrier's Markdown mode and GitHub's release notes write them.
- PATH: a later argument that exists, and a first one that also has a `/` or a known file suffix, so `./x` is always
  a path. A first argument that is an existing folder is a path too when a name follows it, and is looked up as a
  name as well: a real definition wins, and when none is found it stays the path, so `src parse` looks up parse
  under src, and one line says what was taken as a folder. One with a `/` or such a suffix that does not exist is
  an error: it is reported, and the other paths are searched; when no PATH exists, nothing is. A method called
  like a suffix is `Class::go`, not `Class.go`, and
  `res.json` of JavaScript is `res::json`. Without a NAME or heading, each PATH that is a file is printed whole, as
  FILE:1-<last line>. An existing file of a type readdef does not parse (no known suffix and no `#!` line that names
  a language) is a path too, even as a first argument without a `/`: one that is no valid name is a path at once,
  and one that is a valid name or `Class.method` is looked up as that first and printed whole when no definition or
  heading is found, so a real definition still wins. When all the arguments are such files, all are printed whole.
- FILE:LINE (also FILE:LINE:COL): the innermost function or class around that line, in a
  Markdown file the section. A class of more than 150 lines is printed as its header and a list of its members;
  a name of such a class gets that too, when the class does not fit the call.
  A line outside every definition prints the top-level statement around it — a multi-line import, a constant,
  a config table, __all__ and so on — where the parser gives one; a long statement is cut as a long function is.
- FILE:NAME (also FILE:Class.name, FILE:Class::name and FILE:a,b): the names are looked up in FILE alone, while
  other names are looked up in the PATHs. One FILE per argument. NAME is not spelled as a path, so REF:path at a git
  revision stays one.
- FILE:A-B: lines A to B of any text file, also written FILE A B. A function or method that starts there and ends
  after B is printed to its end when that makes at most 250 lines, else one line says where it ends. FILE:A- prints
  from line A to the end of the file, FILE:-N the last N lines (the whole file when it has fewer than N).
- FILE:A-B,C-D or FILE:A,B: several of these lines and ranges in one file, also with FILE:A- and FILE:-N.

`readdef -e PATTERN [PATH...] [FILE:A-B...]` takes no NAME: it prints the innermost function or
method around each line that ripgrep's regex PATTERN finds, case-sensitive, and any
other hit outside every definition as the top-level statement around it, where the parser gives one
(a hit inside a class but no function keeps its path:line:text). When no hit is in a function or method, a hit in
a Markdown file prints the section around it. Binary files in folders are passed over, as rg does.
A function or section is printed whole, or in part when that leaves out 25 lines or more: its heading or the
10 lines from its name, those of the innermost function around each hit, the headers that decide whether a hit runs
(the conditions, loops, cases and `catch` around it, of an if chain only its branch, for an `else` also the `if`), and
3 lines on each side of each hit, `...` for what is between, and the FILE:A-B that prints it whole.
Above 250 printed lines together, of the functions or sections that hold the first 50 hit lines,
those with the fewest lines to print are printed while they fit and the others are listed with their hit
lines, then the left-out hits per file.
FILE:A-B (also FILE:LINE, FILE:A-, FILE:-N, FILE:A-B,C) instead of a PATH counts only the hits in those lines, unless
FILE is also given whole. With `--names` it prints one line per hit instead of the code around it: path:line: name:
text, with the name of the innermost definition that holds the hit. With no hit at all and a PATTERN that is a
name, also with `\\b` around it or `\\(` after it, or names joined by `|`, each name gets the line a name lookup
prints for it: the defined names close to it in spelling or words.

`readdef --callers NAME[,NAME...] [PATH...]` (experimental) takes names and paths as above, and finds real call
expressions whose callee's last name is one of the names, with ast-grep, in every language below: for `a.b.c(1)`
the name is `c`, and a qualified name such as `Class.method` is taken as its last name. Names given before the
flag are looked up as definitions in the same call. It prints them as -e prints hits: the innermost function or
method around each call, whole or in
part (without the headers that decide whether it runs), and a call in no function as path:line:text, under the same
limits. It matches by name only: an alias, a call
through a variable, a dynamic call and a macro are not seen, and in bash a command name is the callee. A NAME with
no call gets one line `readdef: no call found: NAME`, with why where that can be said: the first line that refers
to it without calling it, or where it is defined.

`readdef --call-lines NAME[,NAME...] [PATH...]` (experimental) finds the same calls and prints one line per call,
and nothing around them: every call gets its line, within the size limit of one call alone. It is for listing where
a name is called, not for reading the code around each call. A call in a function or method prints as
path:line: name: text, with the name of the innermost function or method that holds it, which a name lookup finds
again; a call in no function, at module or class level or in a field initializer, keeps the bare path:line:text.
Its limit is --callers' own: it matches by the callee's last name only, so an alias or a call through a variable is
missed. A NAME with no call gets the same line as with --callers.

Languages, by file extension, or without one by the `#!` line: Python, JavaScript, TypeScript, TSX, Go, Kotlin,
Rust, Java, C, C++ (also in .h) and bash. The repository's docs/languages.md
lists the forms found and the limits.
PATH defaults to the current directory; hidden files are searched and
gitignored ones are not, unless named. A file ast-grep does not search is
reported. It needs ripgrep (rg): in a folder ast-grep gets only the files that hold a NAME as a word, so another
file there that cannot be searched is not reported, and .rgignore counts. In a folder of a git repository ripgrep
searches from the repository's root.
A definition wholly inside another of the same NAME, as a constructor in its class, is printed and counted with
that one only.
A NAME with several definitions in files found in folders that together have more than 250 lines has the smallest
printed while they fit, its variables chosen last, and at most 50 of the others listed by line numbers, without their
source. When only one would be listed, it is printed too if together they have at most 500 lines.
A Class.name whose name has one definition, not in Class, gets the line that names it, and that definition under a
header that says so.
A NAME that is not found gets one line: defined
names close to it in spelling or words and where the word occurs; also files with the word whose
language is not read, such as .rb or .php, and where its repository defines it. Up to 5 lines with the word in code
that is not parsed follow as path:line:text. Not when the NAME is an existing file of a type readdef does not
parse: that file is printed whole instead, as FILE:1-<last line>, and so are the files of an existing folder whose
name is not found and that no PATH scopes, with one line saying so.
FILE:LINE in a file type that is not covered prints the 5 lines on each side of that line and says that
the file is not parsed, or past its end how many lines it has.
Everything is printed on stdout, at most 24,000 characters of it: a harness may drop a longer result. Sources are
printed whole while they fit, the one that crosses that limit too when the output then stays within 29,000, and the
last line names the others as arguments for the next call; when none fits, the first is cut at the end of a line.
READDEF_MAX_CHARS sets another limit. Below about 3,000 the lines that say what is left out can pass it, with many
arguments by some hundreds of characters.
The quiet spellings: --grep, --around and --containing for -e,
--list and --signatures for --outline, --calls for --callers, and --head N, --tail N, --last N, --from N for
FILE:1-N, FILE:-N and FILE:N-. An option readdef does not know gets one line: the command without it when every
argument left is a real name or path, else the valid forms, not the usage. READDEF_RANGES=0 (experimental, for tests)
refuses a range: it is not printed, and one line gives the better command instead, with exit 2.
Exit 0 when the call printed something useful, a line that is no readdef: message, also when some name or
file was not found. With nothing useful printed: 1 when not found or with -e no hit, 2 on a PATH that does not
exist or is no file or folder, a named file that could not be searched or folder that could not be listed, a folder
that ast-grep got whole and crashed on, a match that cannot be read, a failed second read of C or C++, no usable
ast-grep or output that cannot be written. Bad use is 2 whatever is printed.
"""

import contextlib
import errno
import functools
import io
import json
import os
import re
import signal
import sys

from readdef_args import (
    FROM,  # noqa: F401 - for the MCP server
    USAGE,
    Named,
    aliases,
    arguments,
    asked_places,
    bare_name,  # noqa: F401 - for the MCP server
    call_args,
    called_name,
    diff_range,  # noqa: F401 - for the MCP server
    file_part,  # noqa: F401 - for the MCP server
    looked_up,  # noqa: F401 - for the MCP server
    marked,
    name_list,
    pattern_words,
    resolve_rev_args,
    scoped_in,
    valid_name,
)
from readdef_astgrep import (
    C_SUFFIXES,
    confine,  # noqa: F401 - for the MCP server
)
from readdef_blocks import class_outline, print_blocks
from readdef_defs import SEPARATOR
from readdef_files import (
    expand_glob,
    folder_lists,
    name_paths,
    not_listed,
    passed_over,
    say_rg_errors,
    source_first,
)
from readdef_find import IDENT, error_spans
from readdef_limit import MAX_CHARS, Printed, capped, max_chars, over_chars
from readdef_lines import locate, refused_range
from readdef_lookup import look_in_files, lookup
from readdef_markdown import (
    has_heading,
    plain_title,  # noqa: F401 - for the MCP server
    release_key,  # noqa: F401 - for the MCP server
)
from readdef_missing import missing_path, search_nearby, short_paths
from readdef_revs import (
    LOCATION,
    clear_temporary,
    revisions_asked,
    split_rev_path,  # noqa: F401 - for the MCP server
)
from readdef_rules import PLUGIN_ERRORS, PLUGINS
from readdef_source import MARKDOWN, WALKED, looks_like_path
from readdef_state import CALL, BadUse, Call, Request, renewed, rev_display, revs_spelled
from readdef_text import (
    BUILD,
    SHELL_NAME,
    Lazy,  # noqa: F401 - for the MCP server
    check_whole,
    find_program,
    has_glob,
    normalized,
    on_one_line,
    one_line_name,
    quoted,
    said_path,
    same_build,
    shown,
)

VERSION = "0.1.0"  # the same as in pyproject.toml
# What --version of readdef and of readdef-mcp prints.
VERSION_TEXT = (
    f"readdef {VERSION}\nCopyright (c) 2026 Luuk Visser\nBSD 3-Clause License, https://github.com/luukvisser/readdef"
)


# What --agents prints; docs/agents.md shows the same text.
AGENTS = """\
- **Read code with `readdef`, not with `sed -n` or line ranges.** It prints numbered definitions. \
Ask for all at once.
  - A call fits what the harness keeps: make big ones separate tool calls in one step, \
not chained with `;`.
  - Known name: `readdef NAME[,NAME...] [PATH...]`, no `rg` or other search first. A name may hold `*` and \
`?` patterns, as in `*Backchannel` or `test_*`.
  - Known text in it: `readdef -e PATTERN [PATH...]` prints the functions or Markdown sections around the hits, \
long ones in part.
  - Known line, range or file: `readdef FILE:LINE`, `readdef FILE:A-B,C-D` or `readdef FILE`.
  - A file at a git revision: readdef REF:path reads it at that revision (REF:./path from the current folder).
  - Only when you do not know the names: `readdef --outline FILE` lists each definition's signature \
with its line range, without the body; a folder lists names only, and `--names`/`--signatures` force a style. \
Outline the folders \
you need, not the root.
  - Prefer a name over a whole file or folder: those print everything in them, which costs context.
  - Only where or which, or readdef finds nothing: `rg -n`. Do not print code too."""


# The signals that end readdef and leave no temporary folder behind: all there are, without those that end no process
# by default, cannot be caught or are the system's own (getsignal: None), those that stand for a fault of a program,
# where a handler could be run again and again, and SIGPIPE, which Python ignores and cli() ends on.
STOPPED = {number for number in signal.valid_signals() if signal.getsignal(number) is not None} - {
    getattr(signal, f"SIG{name}", None)
    for name in "KILL STOP TSTP TTIN TTOU CONT CHLD URG WINCH INFO SEGV BUS FPE ILL TRAP PIPE".split()  # noqa: SIM905
}


def stop(number: int, frame: object) -> None:
    """End with an exception, so that the temporary folder is removed; a further signal does not cut that short."""
    if hasattr(signal, "pthread_sigmask"):  # at once: signals in quick succession nest this function
        signal.pthread_sigmask(signal.SIG_BLOCK, STOPPED)
    for other in STOPPED:
        signal.signal(other, signal.SIG_IGN)
    sys.exit(128 + number)


def would_search(argv: list[str], suffixes: frozenset[str] | None) -> bool:
    """Whether the call `argv` would have searched a file of a plug-in that is not used, which has `suffixes`: it
    searches a folder, the current one when it names no file, or it names such a file. With unknown suffixes, any
    file of a type readdef does not read counts.
    """
    if suffixes is not None and not (suffixes := suffixes - WALKED):
        return False
    if not argv or argv[0] in ("-h", "--help", "--version", "--agents"):
        return False
    texts, named = pattern_words(argv), False
    for i, arg in enumerate(argv):
        if i in texts or arg.startswith("-"):
            continue
        path = arg if os.path.exists(arg) else arg.rsplit(":", 1)[0]  # FILE:LINE or FILE:NAME
        globbed = not os.path.exists(path) and has_glob(path)
        for found in (expand_glob(path, with_folders=True) or []) if globbed else [path]:
            if os.path.isdir(found):
                return True
            if not os.path.isfile(found):
                continue
            named = True
            suffix = os.path.splitext(found)[1][1:]
            if suffixes is not None:
                if suffix in suffixes:
                    return True
            elif suffix and suffix not in WALKED and f".{suffix.lower()}" not in MARKDOWN:
                return True
    return not named


def plugin_lines(request: list[list[str]], *, calls: bool, code: int, printed: str, room: int) -> str:
    """What this call has to say about plug-ins, in about `room` characters: each that could not run, and each that
    is not used and would have been searched. A call that did not find all it was asked for names every one that is
    not used. `request` are the lists of arguments of the call; `calls`, whether it lists calls, which also looks for
    them outside the paths given.
    """
    failed = code or re.search(r"^readdef: not found", printed, re.M)
    lines = [*CALL.broken.values(), *CALL.bad_comments.values()]
    asked = [*request, ["."]] if calls else request
    lines += [line for line, suffixes in PLUGIN_ERRORS if failed or any(would_search(argv, suffixes) for argv in asked)]
    out = "".join(f"{line}\n" for line in lines)
    if len(out) > room:
        # A long reason is cut, after the file and its start, before a whole line is left out.
        most = max(min(room - 61, 300), 40)
        lines = [line if len(line) <= most else f"{line[: most - 6]} [cut]" for line in lines]
        out = "".join(f"{line}\n" for line in lines)
    if len(out) > room:
        kept, size = 0, 60  # the line that says how many are left out
        while size + len(lines[kept]) + 1 <= room:
            size += len(lines[kept]) + 1
            kept += 1
        left = len(lines) - kept
        out = "".join(f"{line}\n" for line in lines[:kept])
        out += f"readdef: and {left} more {'lines' if left > 1 else 'line'} about plug-ins\n"
    return shown(out)


# The server checks nothing itself, so that one of an earlier version, without BUILD, is refused too.
if (_server := sys.modules.get("readdef_mcp")) and getattr(_server, "BUILD", None) != BUILD:
    raise ImportError(f"{_server.__file__} is of another version of readdef than {__file__}", name="readdef_mcp")

if os.environ.get("READDEF_LANGUAGES"):
    from readdef_plugins import load_plugins  # here: only with a plug-in

    load_plugins(os.environ["READDEF_LANGUAGES"])


def main(argv: list[str]) -> int:
    near = "--near" in argv
    argv = [arg for arg in argv if arg != "--near"]  # before the rest is read, which depends on an argument's place
    of_file: dict[str, list[str]] = {}  # file -> the names of its FILE:NAMEs
    others: list[str] = []  # the lines for files among the names of a FILE:NAME
    called: dict[str, str] = {}  # a name asked for with its parameters -> as typed
    try:
        requests, headings, paths, locations, files, folders = arguments(argv, of_file, others, called)
        if os.environ.get("READDEF_RANGES") == "0" and any(b not in (None, 0) for _, _, b in locations):
            raise BadUse(refused_range(locations))  # test-only switch: a range is not printed
    except BadUse as e:
        print(e)
        return 0 if argv[:1] in (["-h"], ["--help"]) else 2
    gone = missing_path(paths)
    if not requests and not headings:
        # Without a name, a folder's files are printed whole, as a named file is, hidden ones too and gitignored
        # ones not; a folder that holds no files is said, as a path that is not there is.
        here = [path for path in paths if os.path.isdir(path)]
        # Beside an argument that is not there, a folder is where that file was looked for: it is not printed whole.
        if here and (gone or not all(os.path.isfile(file) for file, _, _ in locations)):
            if any(os.path.isfile(file) for file, _, _ in locations):  # else the error is all there is to say
                print(
                    "readdef: not printed whole beside an argument that is not there: "
                    f"{' '.join(map(one_line_name, here))}"
                )
            paths = [path for path in paths if path not in here]
            here = []
        lists = folder_lists(here)
        for path in here:
            name_paths([path])
            listed, errors = lists[path]
            if listed is not None:
                say_rg_errors(errors)  # what was left out of the list, as a folder that cannot be read
            if listed:
                locations += [(file, 1, 0) for file in source_first(listed) if not passed_over(file)]
            elif listed is None:
                gone[path] = not_listed([path], errors)
            else:
                gone[path] = f"readdef: {one_line_name(path)} is a folder with no files to print"
        paths = [path for path in paths if path not in here]
    unread = missing_path([location[0] for location in locations], file=True)
    for location in locations:
        if os.path.isdir(location[0]):
            unread[location[0]] = (
                f"readdef: {one_line_name(location[0])} is a folder: give a NAME to search it,"
                " or FILE:LINE of a file in it"
            )
    unread |= missing_path(list(of_file), file=True)
    for file, names in of_file.items():
        if has_glob(file) and not os.path.exists(file):
            both = f'"names": {json.dumps(names)}, "paths": [{json.dumps(file)}]'
            command = " ".join(quoted(word) for word in (*names, file))
            unread[file] = on_one_line(
                f"readdef: a glob cannot stand before :NAME: {file}:{','.join(names)}; give one file, or the glob"
                f" apart: readdef {command} (MCP: {both})"
            )
    had_of_file = bool(of_file)
    of_file = {file: names for file, names in of_file.items() if file not in unread}
    left = [path for path in paths if path not in gone]
    nearby: list[str] = []
    if (requests or headings) and paths and not left:
        left = nearby = search_nearby(paths, gone)
    said = [*others, *gone.values(), *unread.values()]
    locations = [location for location in locations if location[0] not in unread]
    # A named file that is not printed whole, see passed_over().
    long = {file for file, _, last in locations if last == 0 and os.path.isfile(file) and passed_over(file)}
    locations = [location for location in locations if location[2] != 0 or location[0] not in long]
    # Nothing is left to do, or every PATH for the names is wrong: they are not looked up in the current folder instead.
    nothing = said and not left and not of_file and (not locations or (paths and (requests or headings)))
    # A refused or missing FILE:NAME is no PATH: the plain names beside it are still looked up.
    if nothing and not (not paths and (requests or headings) and (others or had_of_file)):
        print("\n".join(said if others or had_of_file else said[:1]))
        return 2
    for line in said:
        print(line)
    paths = left or ["."]
    name_paths(paths)
    CALL.places = asked_places(argv)
    blocks: dict[tuple[str, int, int], bool] = {}
    tails: dict[tuple[str, int, int], list[str]] = {}
    missing: list[str] = []
    failed = False
    doubt: set[tuple[str, int, int]] = set()
    labels: dict[tuple[str, int, int], tuple[tuple[str, ...], bool]] = {}
    if requests or headings:
        # A heading spelled as NAME with parameters that no file has is asked for by that NAME. It is found out
        # before the lookup, which says each path it cannot search for a heading.
        signed = {
            heading: name
            for heading in headings
            if (name := called_name(heading)) and not has_heading(heading, left or ["."])
        }
        headings = [heading for heading in headings if heading not in signed]
        CALL.names_alone &= not locations
        requests = list(dict.fromkeys([*requests, *signed.values()]))
        called |= {name: heading for heading, name in signed.items()}
        # A folder named first with a name after it is looked up as a name too: a real definition wins, and only
        # when none is found does the folder stay the path that is searched, so `src parse` looks up parse under
        # src. The search therefore first runs without that folder, and again under it when its name is not found
        # there, which the output then says.
        # A folder that is searched only in place of a path that is not there was not given as one.
        given_folders = {} if nearby else folders
        scoped = {
            request: given_folders[request]
            for request in requests
            if request in given_folders and given_folders[request] in left
        }
        wide = [path for path in left if path not in set(scoped.values())]
        counted: dict[str, int] = {}
        lost: set[str] = set()
        look = functools.partial(
            lookup, near=near, file_of=files, folder_of=folders, definitions_of=counted, not_found=lost
        )
        looked_up = look(requests, headings, wide or ["."], wide)
        # `without` is lookup()'s last result: the requests with no definition found. When a folder named first is
        # among them, it stays the path that is searched, and the search runs again under it.
        narrowed = looked_up is not None and any(request in looked_up[7] for request in scoped)
        if narrowed:
            looked_up = look(requests, headings, paths, left)
        if looked_up is None:
            return 2
        blocks, tails, missing, failed, doubt, labels, fallen, without = looked_up
        for name, typed in called.items():
            if counted.get(name, 0) > 1:
                print(
                    on_one_line(
                        f"readdef: {shown(typed)}: read as the name {name}, which has {counted[name]} definitions"
                    )
                )
        if narrowed:
            where = "searched only in it" if len(set(left)) == 1 else "searched in it and the other paths"
            for request in scoped:
                if request in without:
                    print(on_one_line(f"readdef: {said_path(request)} is a folder, not a definition: {where}"))
        # A name not found prints the file or folder it names whole, when readdef does not parse the file's type.
        # A Named value is a name only: say how to get the file or folder that is called so.
        named = {name for arg in argv if isinstance(arg, Named) for name in (arg, *name_list(arg)[0])}
        for name in [n for n in dict.fromkeys([*requests, *headings]) if n in named & lost and os.path.lexists(n)]:
            missing.append(
                on_one_line(
                    f"readdef: {shown(name)} is read as a name here; for the file or folder, give "
                    f"{shown('./' + name)} in a call of its own"
                )
            )
        lists = folder_lists([folders[request] for request in fallen if request in folders and not said])
        for request in fallen:
            if request in files:
                if passed_over(files[request]):
                    failed = True
                else:
                    locations.append((files[request], 1, 0))
            elif request in folders:
                if said:  # as without a name: beside an argument that is not there a folder is not printed whole
                    print(
                        "readdef: not printed whole beside an argument that is not there: "
                        f"{one_line_name(folders[request])}"
                    )
                    continue
                listed, errors = lists[folders[request]]
                if listed is not None:
                    say_rg_errors(errors)
                if listed:
                    print(f"readdef: {said_path(request)} is a folder, not a definition: its files are printed whole")
                    locations += [(file, 1, 0) for file in source_first(listed) if not passed_over(file)]
                elif listed is None:
                    missing.append(not_listed([folders[request]], errors))
                    failed = True
                else:
                    missing.append(f"readdef: {one_line_name(folders[request])} is a folder with no files to print")
    # One block once, also when two lookups, or a line and a name, reach its file under two spellings.
    spelled = {(os.path.realpath(path), a, b): (path, a, b) for path, a, b in blocks}
    unfound: set[str] = set()
    in_files = look_in_files(
        of_file,
        near=near,
        blocks=blocks,
        tails=tails,
        missing=missing,
        spelled=spelled,
        doubt=doubt,
        labels=labels,
        unfound=unfound,
    )
    if of_file and any(last == 0 for _, _, last in locations):
        # A path that only repeats the FILE of a FILE:NAME does not print that file whole, once all its names are
        # found. A file that a glob matches is printed as the glob asks.
        repeated = {os.path.realpath(file) for file in of_file} - unfound
        repeated -= {
            os.path.realpath(match)
            for arg in argv
            if has_glob(arg) and not isinstance(arg, Named) and not os.path.exists(arg)
            for match in expand_glob(arg) or []
        }
        locations = [spot for spot in locations if spot[2] != 0 or os.path.realpath(spot[0]) not in repeated]
    name_paths([*(file for file, _, _ in locations), *of_file], anew=False)
    located = locate(locations)
    if located is None or in_files is None:
        return 2
    failed |= in_files
    for (path, a, b), tail in located[0].items():
        key = spelled.setdefault((os.path.realpath(path), a, b), (path, a, b))
        if blocks.get(key):  # a name asks for it too
            CALL.named_too.add((normalized(rev_display(key[0])), a, b))
        blocks[key] = True
        tails[key] = list(dict.fromkeys(tails.get(key, []) + tail))  # both what the name and what the range say
        if key in labels:
            labels[key] = labels[key][0], False
    # Before the blocks: the end of a long output is what a caller cuts off.
    for line in missing + located[1]:
        print(line)
    # The files printed whole come in the order given, unless a name or heading is asked too: then the blocks come
    # in their own order and `given` stays empty, or a block of a file not in it would fail given.index().
    whole = any(last == 0 for _, _, last in locations) and not (requests or headings or of_file)
    given = tuple(os.path.realpath(path) for path, _, _ in locations) if whole else ()
    # The warning about code that does not parse, for the blocks printed here alone: one extra run over their files.
    error_spans(
        sorted(
            {
                path
                for (path, a, b), source in blocks.items()
                if source and (path, a, b) not in located[4] and os.path.splitext(path)[1][1:] not in C_SUFFIXES
            }
        )
    )
    # What a FILE:LINE or a range asks for is printed as those do, also when a name asks for it too.
    wanted = {spelled[os.path.realpath(path), a, b] for path, a, b in located[0]}
    # What a name asks for, as signatures; what is asked by its lines is printed as lines.
    signatures = {span for span in blocks if CALL.signatures and span not in wanted | located[4]}
    # A class that a name asks for and that no call can print whole: its header and members, not its first lines.
    for key in [span for span, source in blocks.items() if source]:
        if key in wanted or key in located[4] or key in signatures:
            continue
        if header := class_outline(key, over_chars(max_chars() or MAX_CHARS)):
            blocks[header] = blocks.pop(key)
            CALL.moved(key, header)
            if key in tails:
                tails[header] = tails.pop(key)
            if key in labels:
                labels[header] = labels.pop(key)
    # A definition that was not asked for is printed in the room the size limit leaves, see with_unasked(): one for a
    # Class.method always, and beside an outline, hits or lines every one, as the room of those is counted as they are
    # printed and capped() does not see them.
    for key in [span for span, source in blocks.items() if source]:
        guessed = key in CALL.instead or (not CALL.names_alone and key in CALL.chosen)
        if guessed and labels.get(key, ((), False))[1]:
            del blocks[key]
            CALL.later.append((key, tails.get(key, []), key in doubt, labels[key], key in signatures))
    failed |= bool(said) | located[2] | bool(long)
    failed |= print_blocks(
        blocks,
        tails,
        doubt | located[3],
        located[4],
        given,
        labels=labels,
        signatures=signatures,
    )
    if failed:
        return 2
    return 1 if missing or located[1] else 0


def answer(request: Request) -> int:
    """pattern_search() or main() for `request`, with what it prints held to READDEF_MAX_CHARS characters."""
    cap = max_chars()
    if cap is None:
        value = os.environ.get("READDEF_MAX_CHARS", str(MAX_CHARS))
        print(f"readdef: READDEF_MAX_CHARS is not a positive integer: {value!r}")
        return 2
    if request.argv[:1] not in (["-h"], ["--help"]) and not find_program("rg"):
        print("readdef: needs ripgrep (rg), which is not found on PATH")
        return 2
    renewed(Call())  # so that nothing of a call reaches the next
    try:
        return held(request, cap)
    finally:
        try:  # also after a signal or an error while a revision is read
            clear_temporary()
        except BaseException:
            clear_temporary()  # again: a first signal cut that short, and no further one can
            raise


def calls(before: list[str], after: list[str], rest: list[str], *, lines: bool) -> int:
    """--callers with arguments `before` the flag: the names among them are looked up as definitions, the files and
    folders limit the calls too. `after` follows the flag, and `rest` is its paths.
    """
    given = [
        a
        for a in before
        if not isinstance(a, Named) and (os.path.exists(a) or (has_glob(a) and looks_like_path(a) and not scoped_in(a)))
    ]
    # A path that is not there is not looked up as a name.
    lost = missing_path(
        [a for a in before if a not in given and looks_like_path(a) and not (LOCATION.fullmatch(a) or scoped_in(a))]
    )
    nearby = search_nearby(list(lost), lost) if lost and not given and not rest else []
    for line in lost.values():
        print(line)
    if lost and not given and not rest and not nearby:  # every path is wrong, and no folder stands in for one
        return 2
    for folder in given:
        if valid_name(folder) and "/" not in folder and folder not in (".", "..") and os.path.isdir(folder):
            print(on_one_line(f"readdef: {folder} is a folder, not looked up as a name: calls are searched in it"))
    code = 2 if lost else 0
    asked = [a for a in before if a not in given and a not in lost]
    if asked:
        # FILE:LINE, FILE:A-B and FILE:NAME alone go without the paths, which would be printed whole beside them.
        only_lines = all(LOCATION.fullmatch(a) or scoped_in(a) for a in asked)
        code = max(code, main(asked if only_lines else [*(a for a in before if a not in lost), *nearby, *rest]))
    from readdef_callers import callers  # noqa: PLC0415 - here: only some calls need callers

    check_whole()

    return max(code, callers([*after, *given, *nearby], lines=lines))


def with_unasked(text: str, cap: int) -> str:
    """`text`, the cut output of a call that asks for names alone, with each definition of CALL.later after it that
    shares no line with what is printed and fits whole in the room left of `cap`. Its not-found line names the others.
    """
    printed = CALL.sources
    unasked = list(CALL.unasked)  # print_blocks() below adds places in a buffer of its own
    for span, tail, doubtful, label, signature in CALL.later:
        path, a, b = span
        real = os.path.realpath(rev_display(path))
        if any(s.first <= b and a <= s.last and os.path.realpath(s.path) == real for s in printed):
            continue
        CALL.sources = []
        with contextlib.redirect_stdout(Printed()) as out:
            print_blocks(
                {span: True},
                {span: tail},
                {span} if doubtful else set(),
                labels={span: label},
                signatures={span} if signature else set(),
            )
        block = out.getvalue()  # no characters are replaced: ast-grep reads no file that is not UTF-8
        if len(text) + len(block) <= cap:
            text += block
            printed += CALL.sources
    CALL.unasked[:] = unasked
    return text


def held(request: Request, cap: int) -> int:
    """answer() for a `cap` that holds; the temporary files of revisions are removed by the caller."""
    argv, pattern_too, calls_too, outline_too = request.argv, request.pattern, request.calls, request.outline
    # How many values of `names` and of `calls` readdef-mcp put in the arguments: see marked(). The names come first,
    # after --code, and the calls after --call-lines or in `calls`.
    if request.named:
        names, called = request.named
        argv = marked(argv, int(argv[:1] == ["--code"]), names)
        # The word after -e is the text to search for, also when it is spelled as the flag.
        texts = pattern_words(argv)
        flags = [i for i, word in enumerate(argv) if word == "--call-lines" and i not in texts]
        if flags:
            argv = marked(argv, flags[0] + 1, called)
        calls_too = None if calls_too is None else marked(calls_too, 0, called)
    # readdef-mcp takes more for a name than --call-lines does. No calls are listed then: the first must be a name, or
    # it would be read as a path, and none may be read as an option.
    if calls_too is not None:
        first = calls_too[0]
        if (
            not all(IDENT.fullmatch(part) or SHELL_NAME.fullmatch(part) for part in SEPARATOR.split(first))
            or (not (isinstance(first, Named) or IDENT.fullmatch(first)) and os.path.lexists(first))
            or any(word[:1] in ("", "-") for word in calls_too)
        ):
            calls_too = None
    if request.placed:
        back = revisions_asked(request.placed)
        argv = [back.get(word, word) for word in argv]
        pattern_too = None if pattern_too is None else [back.get(word, word) for word in pattern_too]
    try:
        failed: list[str] = []  # the revision files that are not there, all said before the call ends
        argv = resolve_rev_args(argv, failed, request.within, outlining="--outline" in argv)
        outline_also = (
            None if outline_too is None else resolve_rev_args(outline_too, failed, request.within, outlining=True)
        )
        pattern_also = None if pattern_too is None else resolve_rev_args(pattern_too, failed, request.within)
        calls_also = None if calls_too is None else resolve_rev_args(calls_too, failed, request.within)
        if failed:
            raise BadUse("\n".join(dict.fromkeys(failed)))
    except BadUse as e:
        print(e)
        return 2
    # Before aliases(), which takes the lines of --head and the like from files that are there.
    argv, (pattern_also, calls_also, outline_also), used = short_paths(
        argv, pattern_also, calls_also, outline_also, within=request.within
    )
    typed = [a for a in argv if a in ("--outline", "--names", "--signatures")]  # before aliases() adds any
    argv, line = aliases(argv)
    if line:
        print(line)
        return 2
    CALL.signatures = request.signatures
    # Taken out here, for every form of call; right after -e it is the text to search for.
    texts = pattern_words(argv)
    kept = [arg for i, arg in enumerate(argv) if arg != "--code" or i in texts]
    if len(kept) < len(argv):
        argv = kept
        CALL.code_only = True
    over = over_chars(cap)
    out = Printed()
    code = 2
    noted = 0  # the characters of the note, which is no result
    using = (0, 0)  # where the lines of short_paths() are
    try:
        with contextlib.redirect_stdout(out):
            if request.note:
                print(*request.note, sep="\n")
                noted = out.tell()
            # Right after -e it is the text to search for. With -e elsewhere, outlined() reports the bad use.
            # A style flag without --outline is a bad use too; --signatures always brings --outline with it.
            texts = pattern_words(argv)
            asked = [arg for i, arg in enumerate(argv) if i not in texts]
            if CALL.code_only and {"--outline", "--names", "--signatures"}.intersection(asked):
                print(
                    "readdef: --code leaves comments out of source; it does not go with --outline, --names or"
                    ' --signatures, which print none (MCP: "style" takes one value)'
                )
                return 2
            if "--names" in asked and "--outline" not in asked and "-e" not in argv:
                print(
                    "readdef: --names goes with --outline or -e, e.g. readdef --outline --names a.py or"
                    ' readdef -e PATTERN --names (MCP: "style": "names" with "outline" or "pattern")'
                )
                return 2
            using = out.tell(), out.tell()
            for asked_as, path in used.items():
                print(f"readdef: no file {said_path(asked_as)}: using {said_path(path)}")
            for said in CALL.rev_unread:
                print(said)
            for spelled, top in CALL.rev_elsewhere.items():
                print(f"readdef: {said_path(spelled)} is read in the repository {said_path(top)}")
            using = using[0], out.tell()
            calling = [i for i, arg in enumerate(argv) if arg in ("--callers", "--call-lines") and i not in texts]
            parts = (pattern_also, calls_also, outline_also)
            others = calling or "--outline" in asked or "-e" in argv or any(part is not None for part in parts)
            CALL.names_alone = not others
            if "--outline" in asked:
                from readdef_outline import outlined  # noqa: PLC0415 - here: only some calls need outline

                check_whole()

                code = outlined([arg for arg in argv if arg != "--outline"], typed)
            elif calling:
                # Names before the flag are looked up as definitions, in the same paths as the calls after it.
                # A file or folder before it limits both and is not printed. A repeated flag is taken once.
                at = calling[0]
                flag = argv[at]
                before, after = argv[:at], [arg for arg in argv[at + 1 :] if arg != flag]
                try:
                    _, rest = call_args(after, flag)
                except BadUse as e:
                    print(e)
                    code = 2
                else:
                    code = calls(before, after, rest, lines=flag == "--call-lines")
            else:
                search = main
                if "-e" in argv and argv[0] not in ("-h", "--help"):
                    from readdef_pattern import pattern_search  # noqa: PLC0415 - here: only some calls need pattern

                    check_whole()

                    search = pattern_search
                code = search(argv)
            if pattern_also is not None:
                print("--- pattern ---")
                from readdef_pattern import pattern_search  # noqa: PLC0415 - here: only some calls need pattern

                check_whole()

                began = sys.stdout.tell()
                code = max(code, pattern_search(pattern_also))
                CALL.pattern_span = began, sys.stdout.tell()
            if calls_also is not None:
                from readdef_callers import callers  # noqa: PLC0415 - here: only some calls need callers

                check_whole()

                code = max(code, callers(calls_also, lines=True))
            if outline_also is not None:
                print("--- outline ---")
                from readdef_outline import outlined  # noqa: PLC0415 - here: only some calls need outline

                check_whole()

                code = max(code, outlined(outline_also))
            # A bad use of a call with one part reads nothing: no line says which file it would have read, unless the
            # message about it names that file. With another part, as of --callers, the file may have been searched.
            rest = out.getvalue()[using[1] :]
            named = any(said_path(path) in rest for path in used.values())
            alone = not calling and all(part is None for part in parts)
            if CALL.bad_use and alone and not named:
                out.seek(using[0])
                out.truncate()
                out.write(rest)
    finally:  # also what was printed before a signal or an error
        if sys.stdout is not None:  # a caller may have closed it
            # Here alone: a file name, an argument or a source line that is not UTF-8 cannot be printed as it is.
            limit = cap if CALL.outline_limit is None else CALL.outline_limit
            # The lines about plug-ins follow the output and count toward the limit.
            plugins = ""
            if PLUGINS or PLUGIN_ERRORS:
                texts = pattern_words(argv)
                listing = calls_also is not None or any(
                    arg in ("--callers", "--call-lines") for i, arg in enumerate(argv) if i not in texts
                )
                asked = [each for each in (argv, pattern_also, outline_also) if each]
                share = max(limit // 4, min(limit // 2, 500))
                plugins = plugin_lines(asked, calls=listing, code=code, printed=out.getvalue(), room=share)
            # They leave the output 500 characters, or a smaller limit whole: a cut to nothing says nothing.
            room, most = (max(n - len(plugins), min(n, 500)) for n in (limit, over))
            CALL.limit = limit
            text = capped(out.getvalue(), CALL.sources, room, most, asked=True)
            text = with_unasked(text, room)
            # A note that was kept from before it was written still has the temporary path.
            sys.stdout.write(shown(revs_spelled(text)) + plugins)
    # A call that printed something useful succeeded for its caller, also when a name or file was not found, which
    # its line says. The same notion as the MCP server's: a line that is no message of readdef.
    printed = out.getvalue()
    for start, end in sorted(CALL.unasked, reverse=True):
        printed = printed[:start] + printed[end:]
    printed = printed[noted:]
    for said in CALL.scan_errors:
        if said not in CALL.said_once:
            printed = printed.replace(said, "")
    # Those of say_once() are one line each and may be many: a replace() for each reads all the output again.
    printed = "\n".join(line for line in printed.split("\n") if f"{line}\n" not in CALL.said_once)
    # A line break in an argument splits its message into lines that would pass for results.
    broken = any("\n" in arg for arg in argv)
    # A line asked for is printed, in its block or in the lines around it.
    if code and not CALL.bad_use and not broken and (CALL.wanted or useful(printed)):
        return 0
    return 2 if code == 1 and CALL.broken else code  # what a plug-in would read was not searched


SEPARATORS = ("--- outline ---", "--- pattern ---")


def useful(text: str) -> bool:
    """Whether `text`, the output of a call, holds a line that is no message of readdef, nor a line that
    stands before the outline or the pattern hits that a call of readdef-mcp has beside its definitions.
    """
    return any(line and line not in SEPARATORS and not line.startswith("readdef: ") for line in text.splitlines())


# The variables in which a readdef-mcp that started this command per call said what no argument says.
OLD_SERVER = (
    "READDEF_OUTLINE",
    "READDEF_PATTERN",
    "READDEF_NOTE",
    "READDEF_NAMED",
    "READDEF_SIGNATURES",
    "READDEF_CALLS",
    "READDEF_PLACED",
)


def older_server() -> bool:
    """Whether a readdef-mcp that still runs from before an upgrade started this command and asks for more than the
    arguments say: answering them alone would leave that out unsaid. A value that is no JSON list of strings, as one set
    by hand may be, does not count.
    """
    for variable in OLD_SERVER:
        try:
            words = json.loads(os.environ.get(variable, ""))
        except (ValueError, RecursionError):
            continue
        if isinstance(words, list) and all(isinstance(word, str) for word in words):
            return True
    return False


def dispatch(argv: list[str]) -> int:
    """The exit code of a call with the arguments `argv`, whose lines it prints."""
    if argv == ["--agents"]:
        print(AGENTS)
        return 0
    if argv == ["--version"]:
        print(VERSION_TEXT)
        return 0
    texts = pattern_words(argv)
    if any(arg in ("-h", "--help") and i not in texts for i, arg in enumerate(argv)):
        # Help wins over the bad-use lines: --names -h and --help --names show the usage. The word right after
        # -e or one of its aliases is the pattern, never help.
        print(USAGE)
        return 0
    if older_server():
        print("readdef: upgraded since this MCP server started: restart the readdef MCP server")
        return 2
    return answer(Request(argv))


def cli(request: Request | None = None) -> None:
    """One call, then the end of the process: what the start file readdef calls, for dispatch() of the command line,
    and what readdef-mcp calls with its `request`.
    """
    for number in STOPPED:  # what the caller has set to be ignored, as nohup does, stays ignored
        if signal.getsignal(number) != signal.SIG_IGN:
            signal.signal(number, stop)
    try:
        # UTF-8 with LF line ends, not the locale's encoding or the Windows code page, which may lack a character
        # of a source line or of ast-grep's message, and not CRLF, which would double the CR of a CRLF file.
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n")
        code = dispatch(sys.argv[1:]) if request is None else answer(request)
        if sys.stdout is None:  # a caller has closed it
            raise OSError(errno.EBADF, os.strerror(errno.EBADF))
        sys.stdout.flush()
    except OSError as e:  # a full disk or a closed pipe; 1 would read as not found
        # `readdef X | head` ends by the signal, without a traceback. Only here, after the temporary folder is gone.
        if isinstance(e, BrokenPipeError) and hasattr(signal, "SIGPIPE"):  # absent on Windows
            signal.signal(signal.SIGPIPE, signal.SIG_DFL)
            os.kill(os.getpid(), signal.SIGPIPE)
        code = 2
        with contextlib.suppress(OSError):
            print(f"readdef: the output is not complete: {e.strerror or e}", file=sys.stderr, flush=True)
    # Without Python's shutdown, which takes longer than some searches: nothing is left that it would have to do.
    os._exit(code)


same_build("4d157cd6681ee167")
# The last statement: a copy of this file that is cut off, as during an upgrade, does not have it.
LOADED = True
