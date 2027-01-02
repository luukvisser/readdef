"""What the words of a command line mean; it answers no call."""

import functools
import os
import re
from collections.abc import Iterator

from readdef_defs import SEPARATOR
from readdef_files import expand_glob, glob_of_paths, not_listed, say_rg_errors
from readdef_find import IDENT
from readdef_git import repository
from readdef_markdown import plain_title, release_key
from readdef_revs import (
    LOCATION,
    blob_anywhere,
    blob_file,
    in_working_tree,
    is_file_of,
    not_a_name,
    only_files,
    split_rev_path,
)
from readdef_source import MARKDOWN, PATH_SUFFIXES, language_of, looks_like_path
from readdef_state import CALL, BadUse
from readdef_text import (
    NAME,
    SHELL_NAME,
    has_glob,
    is_pattern,
    lazy,
    name_part,
    normalized,
    not_stdin,
    on_one_line,
    quoted,
    read_lines,
    same_build,
    shown,
    slashed,
)

USAGE = (
    'usage: readdef NAME... [PATH...] [FILE:LINE|FILE:A-B...]   (NAME, Class.method or "# Heading"; spaces or commas)\n'
    "without a NAME or heading, each file is printed whole, and a folder's files too\n"
    'example: readdef parse_args Config.load "## Setup" src/ app.py:42\n'
    "FILE:NAME (or FILE:a,b) looks NAME up in that file alone; one FILE per argument\n"
    "--code leaves out the comments and Python docstrings that have their lines to themselves\n"
    "a NAME with * or ? is a pattern, as in 'test_*'; a PATH with *, ? or [...] is a glob of files\n"
    "FILE A B means FILE:A-B; a folder may come first\n"
    "FILE may be REF:path at a git revision; REF:./path is relative to the current folder\n"
    "FILE:A- prints line A to the end of the file, FILE:-N the last N lines\n"
    "a release by version (1.2.3, v1.2.3, [1.2.3], Unreleased) prints its whole section in a Markdown file\n"
    "an existing file readdef does not parse is printed whole when named and no name is found\n"
    "or: readdef -e PATTERN [PATH...] [FILE:A-B...]"
    "   (the function, or Markdown section, around each line the regex finds; long ones in part)\n"
    "--near (experimental): for a name that is not found, also print the first one suggested for it (not with -e)\n"
    "or: readdef --outline (experimental) FILE...   (each file's or folder's definitions: line range and\n"
    "   signature or name only, no bodies; --names/--signatures force the style, else readdef picks)\n"
    "or: readdef --callers (experimental) NAME[,NAME...] [PATH...]\n"
    "   (the function around each call of NAME, matched by the callee's last name only)\n"
    "or: readdef --agents   (the instruction text for AGENTS.md or CLAUDE.md)\n"
    "or: readdef --version   (the version, copyright and license)"
)


# What a name or name pattern of bash alone holds.
SHELL_CHARS = lazy(r"[-+@!^~]")
# The words of a list of names; backticks keep their spaces.
NAME_WORDS = lazy(r"(?:`[^`\n]*`|[^,\s`])+|`")
# FILE:LINE, FILE:LINE:COL, FILE:A-B, FILE:A- (to the end), FILE:-N (the last N lines) and several of them as
# FILE:A-B,C, also with the `:` that grep leaves behind. A spot is a line, optionally with a column or a last line;
# a last line of "" is the end of the file, and a negative line with no last line is the last -line lines.
SPOT = lazy(r"(-?\d+)(?::\d+|-(\d*))?")


# A name, or C++'s `operator()`, followed by its parameters or by the start of them: the group is the name. The
# parameters may hold parentheses one level deep and end the argument, so `f(a), g(b)` is no call. See called_name().
CALLED = lazy(
    r"((?:[A-Za-z_$][A-Za-z0-9_$]*(?:\.|::))*(?:operator\(\)|[A-Za-z_$][A-Za-z0-9_$]*))"
    r"\((?:(?:[^()]|\([^()]*\))*\)|[^()]*)"
)


# A TOML table as its header spells it, `[features]` or `[[bin]]`.
TOML_TABLE = re.compile(r"\[\[?([A-Za-z_][\w.-]*)\]\]?")


def resolve_rev_args(
    argv: list[str], failed: list[str], within: list[str] | None = None, *, outlining: bool = False
) -> list[str]:
    """`argv` with each REF:path[:LINE] argument replaced by the temporary file holding the blob at that revision.

    An argument that exists on disk keeps its meaning, and so does one whose FILE part of a FILE:LINE exists. Of the
    rest, one whose ref resolves as a git revision is read at that revision; any other stays as it is, for the usual
    handling, and CALL.rev_errors keeps the reason for one spelled like a path, or that can be nothing else. The word
    after -e, or an alias of -e, is the pattern searched for, never a path. REF:FILE:NAME, where no file is called
    FILE:NAME at REF, is the FILE:NAME of the blob of FILE. What a ref that resolves does not give gets its line in
    `failed`, and the call ends with those lines. Raises BadUse when the blob cannot be written.

    With `outlining`, `argv` are the values of --outline: beside a range none is read at a revision, as they narrow the
    diff or say where to go on from.

    The repositories of the other arguments that exist, and of `within`, the `paths` of readdef-mcp, are read too: see
    blob_anywhere().
    """
    if outlining and any(map(diff_range, argv)):
        return list(argv)
    given = [*(within or []), *(arg for arg in argv if not arg.startswith("-"))]
    repos = functools.cache(
        lambda: list(
            dict.fromkeys(
                top
                for word in given
                for file in [word if os.path.exists(word) else file_part(word)]
                for path in ([file] if os.path.exists(file) else glob_of_paths(file))
                if (top := repository(path))
            )
        )
    )
    out: list[str] = []
    skip = False  # the word after -e is the pattern
    for arg in argv:
        if skip:
            skip = False
            out.append(arg)
            continue
        if arg == "-e" or ALIASES.get(arg) == "-e":
            skip = True
            out.append(arg)
            continue
        if arg.startswith("-") or os.path.exists(arg):
            out.append(arg)
            continue
        if several_file_names(arg) or ((found := scoped_in(arg)) and os.path.exists(found[0])):
            out.append(arg)
            continue
        m = LOCATION.fullmatch(arg)
        if m and os.path.exists(m[1]):
            out.append(arg)
            continue
        split = split_rev_path(arg)
        if split is None:
            # FILE:OTHER whose FILE no revision can be: one with a space, or a Windows path with its drive.
            file, _, other = arg.rpartition(":")
            if lines := only_files(file, other):
                CALL.rev_errors[arg] = lines
            out.append(arg)
            continue
        ref, path, spots = split
        forms = [(path, spots)]  # the (path, line spec) that the argument can be read as
        # A FILE such as bin/tool is no file by its spelling: its form counts only when the revision has it.
        scoped, named = scoped_in(arg), FILE_NAMES.fullmatch(arg)
        head = scoped[0] if scoped else named[1] if named else ""
        if (file := split_rev_path(head)) and file[0] == ref and not file[2] and not os.path.isabs(file[1]):
            forms.append((file[1], arg[len(head) + 1 :]))
        # Only a ref that resolves makes this a git reference for certain: without one the argument is kept, and the
        # rest of the call is answered.
        unread = ("unknown revision", "not a git repository", "git is not found", "git cannot open", "git may fetch")
        unread = tuple(f"readdef: {reason}" for reason in (*unread, "the working folder is gone"))
        read, spots = forms[0]
        blob, error, top, inside = blob_anywhere(ref, read, repos())
        if blob is None and len(forms) > 1 and not error.startswith(unread):
            (read, spots) = forms[1]
            blob, error, top, inside = blob_anywhere(ref, read, repos())
        if blob is None and outlining and ref == FROM[:-1] and error.startswith("readdef: unknown revision"):
            failed.append(
                f"readdef: {quoted(arg)} goes on with a diff and needs its range: readdef --outline A..B from:FILE;"
                " no revision is called from"
            )
            out.append(arg)
            continue
        if blob is None:
            if error.startswith(unread):
                if lines := only_files(ref, path):
                    CALL.rev_errors[arg] = CALL.rev_errors[f"{ref}:{path}"] = lines
                # A URL or a name such as std:a/b is spelled like a ref and a path: the ref or the repository is
                # what is wrong only when the path is one that is here. Without git or a repository, HEAD:Makefile
                # is nothing else either: not a FILE:NAME, as no file stands before the colon, and not a FILE:LINE
                # or a text such as a heading.
                elif (
                    looks_like_path(path)
                    and (error.startswith(("readdef: git ", "readdef: the working")) or in_working_tree(path))
                ) or (
                    not looks_like_path(path)
                    and not error.startswith("readdef: unknown revision")
                    and not os.path.isfile(ref)
                    and not scoped_in(arg)
                    and not re.search(r"\s", arg)
                    and not re.fullmatch(r"[\d:-]+", path)
                ):
                    # bin/tool:main may as well be a mistyped FILE:NAME: say both.
                    if looks_like_path(ref) and not os.path.exists(ref) and "unknown revision" not in error:
                        why = error.removeprefix("readdef: ")
                        error = on_one_line(
                            f"readdef: no such file or directory: {shown(ref)}; not read as REF:path: {why}"
                        )
                    CALL.rev_errors[arg] = CALL.rev_errors[f"{ref}:{path}"] = error
                # REF:path:NAME, whose FILE is the REF:path: the line is for that FILE.
                elif (
                    (found := scoped_in(arg))
                    and found[0].startswith(f"{ref}:")
                    and in_working_tree(found[0].removeprefix(f"{ref}:"))
                ):
                    CALL.rev_errors[found[0]] = error
                out.append(arg)
                continue
            if not path[:1].isspace():  # with a space after the colon it may well be a heading
                failed.append(error)
            out.append(arg)
            continue
        spelled = read if os.path.isabs(read) else inside
        target = blob_file(blob, os.path.splitext(read)[1], f"{ref}:{spelled}")
        # The base is the one that git_blob() reads the path from.
        base = top or (os.getcwd() if read.startswith(("./", "../")) else repository(os.getcwd()) or "")
        CALL.rev_working.append(os.path.realpath(os.path.join(base, inside)))
        # A relative spelling does not say which repository it was read in.
        if top and not os.path.isabs(read) and top != repository(os.getcwd()):
            CALL.rev_elsewhere[f"{ref}:{spelled}"] = top
        out.append(f"{target}:{spots}" if spots else target)
    return out


# The options that switch the whole call, kept in the trial command of unknown_option().
MODES = frozenset({"-e", "--outline", "--callers", "--call-lines", "--near", "--names", "--signatures"})

# The valid forms, named in one line when an unknown option leaves nothing to suggest a command from.
FORMS = "readdef NAME... [PATH...], -e PATTERN [PATH...], --outline FILE..., --callers NAME... [PATH...]"


def real_argument(a: str) -> bool:
    """Whether `a` can be part of a command that does what was meant: a kept option, a name or list of names, an
    existing path, a FILE:LINE, a heading, or a release by its version."""
    if a in MODES or os.path.lexists(a) or LOCATION.fullmatch(a):
        return True
    if a[:1] == "#" and plain_title(a):
        return True
    if release_key(plain_title(a)):
        return True
    names = NAME_WORDS.findall(a)
    return bool(names) and all(valid_name(name) for name in names)


def unknown_option(arg: str, argv: list[str]) -> str:
    """The one line for an option readdef does not know: with the command without the unknown options when every
    argument left is a real name or path, so that the suggestion does what was meant; when that cannot be known —
    an option with a value, a leftover that is no name or path, or nothing but mode flags, which would be a bad use
    itself — the valid forms in one short line instead."""
    rest = [a for a in argv if not a.startswith("-") or a in MODES]
    if not rest or all(a in MODES for a in rest):
        return on_one_line(f"readdef: unknown option: {arg}")
    if all(real_argument(a) for a in rest):
        return on_one_line(f"readdef: unknown option: {arg}; try: readdef {' '.join(quoted(a) for a in rest)}")
    return on_one_line(f"readdef: unknown option: {arg}; forms: {FORMS}")


def spots_of(numbers: str) -> Iterator[tuple[int, int | None]]:
    """The line and last line of each LINE, A-B, A- or -N in `numbers`, what follows FILE: in LOCATION. None is a
    single line (FILE:LINE), -1 a range to the end of the file (FILE:A-, or FILE:-N with a negative line, the last
    -line lines), any other number the last line of FILE:A-B.
    """
    for spot in SPOT.finditer(numbers):
        if any(len(number) > 18 for number in spot.groups("")):  # int() refuses thousands of digits
            raise BadUse("readdef: a line number has more than 18 digits")
        first, last = spot[1], spot[2]
        line = int(first)
        if last is None:
            if first.startswith("-"):
                if not line:
                    raise BadUse(USAGE)
                yield line, -1  # the last -line lines
            else:
                yield line, None
        elif not last:
            if line < 1:
                raise BadUse(USAGE)
            yield line, -1  # from line to the end
        else:
            end = int(last)
            if not 1 <= line <= end:
                raise BadUse(USAGE)
            yield line, end


# The prefix of a Rust raw identifier, which names the same thing with or without it.
RAW_PREFIX = lazy(r"(?<![\w$])r#(?=[A-Za-z_])")


def valid_name(name: str, *, on_disk: bool = True) -> bool:
    """Whether `name` is a name or a `Class.method`, its last part possibly a pattern with `*` and `?`. One that only
    bash spells so is none when it is a file or folder, or a glob that matches some; without `on_disk`, the spelling
    alone decides.
    """
    *outer, last = SEPARATOR.split(name)
    if not (all(map(name_part, outer)) and (name_part(last) or is_pattern(last))):
        return False
    if all(NAME.fullmatch(part) for part in outer) and (
        NAME.fullmatch(last) or (is_pattern(last) and not SHELL_CHARS.search(last))
    ):
        return True
    return not (on_disk and (os.path.lexists(name) or (has_glob(name) and expand_glob(name))))


# FILE:NAME and FILE:a,b: the names are looked up in that file alone. The last single colon splits, so a Windows drive
# letter and a FILE with a colon stay part of FILE.
_WORD = r"(?:`[^`\n]*`|[^\s:,`])+"
_NAME = rf"{_WORD}(?:::{_WORD})*"
FILE_NAMES = lazy(rf"(.*[^:]):({_NAME}(?:[,\s]+{_NAME})*)[,\s]*")


def file_like(file: str) -> bool:
    """Whether the text before the colon of a FILE:NAME reads as a file: it is there, ends like a source file, or is a
    glob, which main() refuses. A glob has a `/` or starts with `*` and holds no space: other text with `*`, `?` or
    `[` is not taken for one.
    """
    if os.path.exists(file) or os.path.splitext(file)[1][1:] in PATH_SUFFIXES:
        return True
    return has_glob(file) and ("/" in file or os.sep in file or file.startswith("*")) and not re.search(r"\s", file)


def several_file_names(arg: str) -> bool:
    """Whether `arg` holds more than one FILE:NAME or FILE:LINE, which is refused: each is its own argument."""
    if ":" not in arg or arg.startswith(("-", "#")) or os.path.exists(arg):
        return False
    if (m := FILE_NAMES.fullmatch(arg)) and os.path.isfile(m[1]):
        return False  # a FILE with a space or colon in it
    parts = [word.rpartition(":") for word in re.split(r"[,\s]+", arg)]
    found = [f for f, _, n in parts if f and n[:1] not in ("", "/", "\\") and not f.endswith(":") and file_like(f)]
    return len(found) > 1


def scoped_in(arg: str) -> tuple[str, list[str], list[str]] | None:
    """FILE, its names and the lines for what stands among them and is no name, of a FILE:NAME[,NAME...] argument;
    else None, also when it holds no name at all: a FILE:LINE, a REF:path, or files alone, see only_files(). The NAME
    of a Markdown file may be one heading, written with its `#`s.
    """
    if arg.startswith(("-", "#")) or os.path.exists(arg):
        return None
    # Before FILE:LINE and several FILE:NAMEs: a heading such as `## Chapter 3:16` reads as both.
    heading = re.fullmatch(r"(.+?):\s*(#.*)", arg)
    if (
        heading
        and heading[1].lower().endswith(MARKDOWN)
        and plain_title(heading[2])
        # One that is not there is said to be missing; a text with a space may be a heading itself.
        and (os.path.isfile(heading[1]) or not re.search(r"\s", heading[1]))
    ):
        return heading[1], [heading[2]], []
    m = FILE_NAMES.fullmatch(arg)
    if not m or LOCATION.fullmatch(arg) or several_file_names(arg):
        return None
    file, tail = m[1], m[2]
    # A FILE that is not there and has a space, with words after the colon, is a text such as a heading.
    if not file_like(file) or (not os.path.exists(file) and re.search(r"\s", file) and re.search(r"\s", tail)):
        return None
    names: list[str] = []
    lines: list[str] = []
    for word in NAME_WORDS.findall(tail):
        if (table := TOML_TABLE.fullmatch(word)) and not os.path.lexists(word):
            word = table[1]
        # A file beside FILE, not spelled as a path: a suffix readdef does not know, as in `x.def`. A name without
        # a suffix, as `main` beside a binary, stays one.
        if (os.path.splitext(word)[1] or looks_like_path(word)) and is_file_of(word, file):
            lines.append(not_a_name(file, word))
        elif not word.strip("#"):
            continue  # the #s of a heading, which only a Markdown FILE takes
        elif (valid_name(word) or (language_of(file) == "bash" and SHELL_NAME.fullmatch(word))) and not looks_like_path(
            word
        ):
            names.append(word)
        else:
            lines.append(
                on_one_line(f"readdef: {shown(file)}:{shown(word)}: {shown(word)} is not a name, and no such file")
            )
    return (file, list(dict.fromkeys(names)), lines) if names else None


def name_list(arg: str) -> tuple[list[str], bool]:
    """The words of `arg` as names, and whether it is a list of names."""
    names = [RAW_PREFIX.sub("", part) for part in NAME_WORDS.findall(arg)]
    valid = bool(names) and all(valid_name(name, on_disk=not isinstance(arg, Named)) for name in names)
    # Words with spaces between them, as `read-only mode`, are names only when each is an identifier.
    if valid and len(names) > 1 and len(arg.split()) > 1:
        parts = [part for name in names for part in SEPARATOR.split(name) if part[:1] != "`"]
        valid = all(IDENT.fullmatch(part) for part in parts)
    return names, valid


def called_name(arg: str) -> str:
    """NAME when `arg` is NAME followed by parameters, as `fromJson(JsonReader, Type)`, and neither a name as it
    stands, as `operator()`, nor a file; else "".
    """
    m = CALLED.fullmatch(arg)
    return m[1] if m and not valid_name(arg) and (isinstance(arg, Named) or not os.path.lexists(arg)) else ""


class Named(str):
    """A value of `names` or `calls` of readdef-mcp that is spelled as a name: it is looked up as one, and is no path
    whatever the current folder holds.
    """


def bare_name(arg: str) -> bool:
    """Whether `arg` is spelled as a name, a heading or a release, and not as a path, FILE:NAME, FILE:LINE or REF:path,
    whatever is on disk.
    """
    if arg.startswith("#"):
        return True
    if looks_like_path(arg) or LOCATION.fullmatch(arg) or split_rev_path(arg):
        return False
    if several_file_names(arg) or scoped_in(arg):
        return False
    if CALLED.fullmatch(arg) or release_key(plain_title(arg)) or len(arg.split()) > 1:
        return True
    words = [RAW_PREFIX.sub("", word) for word in NAME_WORDS.findall(arg)]
    return bool(words) and all(valid_name(word, on_disk=False) for word in words)


def marked(words: list[str], start: int, count: int) -> list[str]:
    """`words` with those of the `count` from `start` that are spelled as names marked as Named."""
    end = start + count
    return [*words[:start], *(Named(w) if bare_name(w) else w for w in words[start:end]), *words[end:]]


def looked_up(arg: str, *, markdown: bool) -> bool:
    """Whether arguments() looks `arg` up in the paths, as a name or a heading: the MCP tool leaves out paths that
    nothing is looked up in. `markdown`: a Markdown file is among the arguments.
    """
    if bare_name(arg):
        return True
    m = FILE_NAMES.fullmatch(arg) or LOCATION.fullmatch(arg)
    if m and re.search(r"\s", m[1]) and not (os.path.exists(m[1]) or "/" in m[1] or os.sep in m[1]):
        # A heading such as `Chapter 3:16` reads as a FILE:LINE. Only beside a Markdown file is it one to look up:
        # with other paths kept, the files among them are printed whole.
        return markdown
    if several_file_names(arg) or scoped_in(arg) or LOCATION.fullmatch(arg):
        return False
    if called_name(arg):
        return True
    # What is spelled as a path is one, but for words that a Markdown file makes a heading.
    if looks_like_path(arg):
        return markdown and len(arg.split()) > 1 and not os.path.exists(arg)
    # A name, a heading or a release; anything else is taken for a path.
    return len(arg.split()) > 1 or name_list(arg)[1] or bool(release_key(plain_title(arg)))


def file_ranges(argv: list[str]) -> list[str]:
    """`FILE A B` as `FILE:A-B`: two line numbers after an existing file are its range, unless files so named exist."""
    out: list[str] = []
    i = 0
    while i < len(argv):
        if (
            i + 2 < len(argv)
            and not isinstance(argv[i], Named)
            and os.path.isfile(argv[i])
            and all(re.fullmatch(r"\d+", argv[i + k]) and not os.path.lexists(argv[i + k]) for k in (1, 2))
        ):
            out.append(f"{argv[i]}:{argv[i + 1]}-{argv[i + 2]}")
            i += 3
        else:
            out.append(argv[i])
            i += 1
    return out


def arguments(
    argv: list[str],
    scoped: dict[str, list[str]],
    others: list[str] | None = None,
    called: dict[str, str] | None = None,
) -> tuple[list[str], list[str], list[str], list[tuple[str, int, int | None]], dict[str, str], dict[str, str]]:
    """The names asked for, the headings, the paths, the file, line and last line of each FILE:LINE (None but for a
    range, 0 for the whole file, -1 for one that runs to the end or starts from it), for each name that is also an
    existing file readdef does not parse, that file, and for each name that is also an existing folder, that folder —
    the folder named first with a name after it stays a path, a bare one prints its files when the name is not
    found. Without a name or heading, a PATH that is a file is among the locations, as lines 1 to 0 (its last), and
    not among the paths. A path may not exist: see missing_path(). Globs are expanded before this reads them.
    The names of each FILE:NAME are put in `scoped`, by file, and the lines for what is wrong in one in `others`.
    A NAME followed by parameters is a request for NAME, and `called` gets the argument as typed, by NAME.
    """
    requests: list[str] = []
    headings: list[str] = []
    paths: list[str] = []
    locations: list[tuple[str, int, int | None]] = []
    files: dict[str, str] = {}
    folders: dict[str, str] = {}
    others = [] if others is None else others
    if argv[:1] in (["-h"], ["--help"]):
        raise BadUse(USAGE)
    argv = file_ranges(argv)
    argv = expand_glob_args(argv)
    # When the arguments are all existing files readdef does not parse, all of them are printed whole, however they
    # are spelled and whether they are separated by spaces or commas. One argument alone keeps the rule below: it is
    # looked up as a name first, and a definition that is found wins.
    parts = [part for arg in argv for part in re.split(r"[,\s]+", arg) if part]
    if (
        len(parts) > 1
        and not any(isinstance(arg, Named) for arg in argv)
        and all(os.path.isfile(part) and not language_of(part) and not part.startswith(("-", "#")) for part in parts)
    ):
        return [], [], [], [(not_stdin(part), 1, 0) for part in dict.fromkeys(parts)], {}, {}
    # A folder named first, with a name after it, is a path and is looked up as a name too: a real definition wins,
    # and when none is found it stays the path, so `src parse` looks up parse under src.
    folder_first = (
        len(argv) > 1
        and not isinstance(argv[0], Named)
        and os.path.isdir(argv[0])
        and not (
            argv[0] in (".", "..")
            or "/" in argv[0]
            or os.sep in argv[0]
            or os.path.splitext(argv[0])[1][1:] in PATH_SUFFIXES
        )
        and any(
            (valid_name(a) or release_key(plain_title(a)))
            and not os.path.lexists(a)
            and not a.startswith("-")
            and not LOCATION.fullmatch(a)
            and not (a in (".", "..") or "/" in a or os.sep in a or os.path.splitext(a)[1][1:] in PATH_SUFFIXES)
            for a in argv[1:]
        )
    )
    markdown = any(arg.lower().endswith(MARKDOWN) and os.path.isfile(arg) for arg in argv)
    for i, arg in enumerate(argv):
        pathlike = looks_like_path(arg) or (i == 0 and folder_first)
        on_disk = not isinstance(arg, Named)  # a Named value is no file or folder, also when one is called so
        if several_file_names(arg):
            others.append(on_one_line(f"readdef: {shown(arg)}: give each FILE:NAME as its own argument"))
        elif found := scoped_in(arg):
            file, names, lines = found
            scoped[not_stdin(file)] = list(dict.fromkeys([*scoped.get(not_stdin(file), []), *names]))
            others += lines
        elif on_disk and os.path.exists(arg) and (i or pathlike):
            paths.append(not_stdin(arg))
            if os.path.isfile(arg):
                locations.append((paths[-1], 1, 0))  # here, to keep its place among the FILE:LINE
            elif i == 0 and folder_first and valid_name(arg):
                # Looked up as a name as well: a definition that is found wins, and when none is, the folder stays
                # the path it is and lookup() prints no not-found line for the name.
                requests.append(arg)
                folders[arg] = not_stdin(arg)
        elif arg.startswith("#") and plain_title(arg):
            headings.append(arg)
        elif (m := re.fullmatch(r"(.+?):\s*#+\s*", arg)) and m[1].lower().endswith(MARKDOWN):
            example = quoted(f"{m[1]}:## Setup")
            others.append(on_one_line(f"readdef: {shown(arg)}: give the heading's words after the #, as in {example}"))
        # With a newline before the last character of its file, an argument is a location only of a file that is there.
        elif (m := LOCATION.fullmatch(arg)) and ("\n" not in m[1][:-1] or os.path.isfile(m[1])):
            locations += [(not_stdin(m[1]), *spot) for spot in spots_of(m[2])]
        elif arg in CALL.rev_errors:
            paths.append(arg)  # resolve_rev_args() says why it is not read
        elif len(arg.split()) == 1 and (name := called_name(arg)):
            # With a space it is a heading first: main() takes it for a name when no file has that heading.
            requests.append(name)
            if called is not None:
                called[name] = arg
        else:
            names, valid = name_list(arg)
            # A quoted argument with a space: names, unless a Markdown file is named or it is no list of names.
            if arg[:1] != "-" and len(arg.split()) > 1 and (markdown or not (valid or pathlike)):
                headings.append(arg)
            elif valid and not pathlike:
                requests += names
                # A name that is also an existing file readdef does not parse prints that file when it is not found.
                if on_disk and len(names) == 1 and os.path.isfile(arg) and not language_of(arg):
                    files[names[0]] = not_stdin(arg)
                # A name that is also an existing folder prints the folder's files when it is not found.
                if on_disk and len(names) == 1 and os.path.isdir(arg):
                    folders[names[0]] = not_stdin(arg)
            elif on_disk and arg[:1] != "-" and os.path.isfile(arg) and not language_of(arg):
                # An existing file readdef does not parse, named as no name can be: a file, as a later one is.
                paths.append(not_stdin(arg))
                locations.append((paths[-1], 1, 0))
            elif not pathlike and arg[:1] != "-" and release_key(plain_title(arg)):
                # A release by its version, as a heading query: `1.2.3`, `v1.2.3`, `[1.2.3]`, `[Unreleased]`.
                headings.append(arg)
            elif pathlike or (i and arg[:1] != "-" and not (names and valid)):
                paths.append(arg)  # it does not exist
            elif table := TOML_TABLE.fullmatch(arg):
                # TOML is not parsed: looked up as the name in the brackets, so it is found or said to be missing.
                requests.append(table[1])
            elif arg in ("--agents", "--version"):
                raise BadUse(USAGE)  # known alone; with other arguments it is bad use
            else:
                raise BadUse(unknown_option(arg, argv) if arg[:1] == "-" else USAGE)
    # The folder of the first name, given again as a PATH, is one: it limits the search as any other does.
    if not folder_first and argv and normalized(argv[0]) in {normalized(path) for path in paths}:
        folders.pop(argv[0], None)
    if requests or headings:  # a file is then only a place to search
        locations = [location for location in locations if location[2] != 0]
    elif scoped or others:  # a folder is where plain names are looked up, and there are none
        paths = [path for path in paths if not os.path.isdir(path)]
    else:
        paths = [path for path in paths if not os.path.isfile(path)]
        if not paths and not locations:
            raise BadUse(USAGE)
    return list(dict.fromkeys(requests)), list(dict.fromkeys(headings)), paths, locations, files, folders


def expand_glob_args(argv: list[str], *, keep_names: bool = True, with_folders: bool = False) -> list[str]:
    """`argv` with each glob argument replaced by the files it matches, a FILE:LINE keeping its lines. Stays as it
    is: an argument that exists as written (a file whose name holds glob characters wins), an option, a heading, a
    FILE:LINE of an existing file, and with `keep_names` a bare name or name pattern, which is looked up as names.
    A glob that matches nothing stays, for missing_path() to say that no file matches. With `with_folders` the
    folders a glob matches are kept too, for the caller that outlines them."""
    out: list[str] = []
    for arg in argv:
        m = LOCATION.fullmatch(arg)
        head, spots = (m[1], m[2]) if m else (arg, None)
        if (
            isinstance(arg, Named)
            or os.path.lexists(arg)
            or arg[:1] in ("-", "#")
            or (keep_names and TOML_TABLE.fullmatch(arg))  # not a set of characters
            or (m and os.path.isfile(m[1]))
            or (keep_names and spots is None and valid_name(arg) and not looks_like_path(arg))
            or not has_glob(head)
        ):
            out.append(arg)
            continue
        errors: list[str] = []
        matches = expand_glob(head, with_folders=with_folders, errors=errors)
        if matches is None:  # missing_path() says this, not that no file matches
            CALL.rev_errors[head] = not_listed([os.path.dirname(re.split(r"[*?[]", slashed(head))[0]) or "."], errors)
        else:
            say_rg_errors(errors)
        out += [f"{match}:{spots}" if spots else match for match in matches or []] or [arg]
    return out


# One side of A..B: a name without what a ref cannot hold, then ~N, ^N, ^{...} or @{...}.
REVISION = lazy(r"[^\s*?\[\]\\:~^./][^\s*?\[\]\\:~^]*?(?:[~^]\d*|\^\{[^{}]*\}|@\{[^{}]*\})*")


# A PATH of a diff that starts with this says which changed file to go on from.
FROM = "from:"


# A longer value is not read as a range: REVISION takes seconds to refuse some of many thousands of characters.
RANGE_CHARS = 1000


def diff_range(value: str) -> tuple[str, str] | None:
    """(A, B) of a value of --outline that asks for a diff: A..B, or A.. with B "" for the working tree; None for any
    other: a path that exists, a FILE:A-B, a glob, or a path that is not there.
    """
    if ".." not in value or value.startswith("-") or os.path.exists(value):
        return None
    if len(value) > RANGE_CHARS:
        return value, ""  # diff_outline() refuses it
    old, _, new = value.partition("..")
    after = new.removeprefix(".")  # A...B is a range too, which diff_outline() refuses by name
    if not old or os.path.splitext(after)[1][1:] in PATH_SUFFIXES:
        return None
    for side in filter(None, (old, after)):
        if ".." in side or "/." in side or side.endswith("/") or not REVISION.fullmatch(side):
            return None
    return old, new


def plain_names(pattern: str) -> list[str]:
    """The plain names a pattern holds: its runs of name characters, with the character a backslash escapes read
    as a separator, and what is regex syntax rather than text — a `(?...)` group's flags, name or comment, a
    `[...]` class — left out, each name once, in order."""
    text = re.sub(r"\\.", " ", pattern)  # an escaped character separates, and is no name
    text = re.sub(r"\(\?P<[^>]*>|\(\?P=[^)]*\)|\(\?#[^)]*\)|\(\?<[=!]|\(\?[:=!]|\(\?[aiLmsux-]+", " ", text)
    text = re.sub(r"\[[^\]]*\]", " ", text)
    return list(dict.fromkeys(IDENT.findall(text)))


def file_part(arg: str) -> str:
    """The file of an argument FILE, FILE:A-B or FILE:NAME[,NAME...]."""
    if m := LOCATION.fullmatch(arg):
        return m[1]
    return scoped[0] if (scoped := scoped_in(arg)) else arg


def names_of_pattern(pattern: str) -> frozenset[str]:
    """The names of a pattern that is a name, or names joined by `|`; none for any other."""
    parts = pattern.split("|")
    return frozenset(parts) if all(IDENT.fullmatch(part) for part in parts) else frozenset()


def asked_lines(args: list[str]) -> tuple[list[str], dict[str, tuple[str, list[str], list[tuple[int, int]]]]]:
    """The paths among `args`, and for each file of a FILE:A-B among them, by its real path: the file, the arguments
    that name it and their first and last lines, a range that runs to the end or starts from it resolved by the
    file's count of lines. An argument that exists as it is written is a path. Globs are expanded first; here every
    argument is a path or a FILE:A-B, never a name.
    """
    paths: list[str] = []
    files: dict[str, tuple[str, list[str], list[tuple[int, int]]]] = {}
    for arg in expand_glob_args(args, keep_names=False):
        m = None if os.path.exists(arg) else LOCATION.fullmatch(arg)
        if m and not os.path.lexists(m[1]):
            # The file of a FILE:A-B is not there: report the file itself, so that the missing-path line can
            # name the files with its base name, as the plain form does.
            paths.append(not_stdin(m[1]))
            continue
        if not (m and os.path.isfile(m[1])):
            paths.append(not_stdin(arg))
            continue
        path = not_stdin(m[1])
        _, given, spans = files.setdefault(os.path.realpath(path), (path, [], []))
        given.append(arg)
        spans.extend(lines_asked(path, m[2]))
    return paths, files


def lines_asked(path: str, numbers: str) -> list[tuple[int, int]]:
    """The first and last line of each LINE or range in `numbers`, what follows FILE: of the file `path`; a range
    that runs to the end or starts from it is resolved by the file's count of lines.
    """
    spans: list[tuple[int, int]] = []
    count: int | None = None
    for line, last in spots_of(numbers):
        if last == -1:  # to the end of the file, or the last -line lines
            if count is None:
                try:
                    count = len(read_lines(path))
                except OSError:
                    count = 0  # whoever reads the file says why; nothing falls in the range then
            spans.append((line if line > 0 else max(count + line + 1, 1), count))
        else:
            spans.append((line, last or line))
    return spans


def call_args(argv: list[str], mode: str) -> tuple[list[str], list[str]]:
    """The call names and the paths of `argv`, as callers() reads them; BadUse on a bad argument. A dotted name
    such as Class.method is taken as its last name: the call rules match the callee's last name, so it finds the
    calls of method and cannot tell them apart from other.method's or self.method's.
    """
    names: list[str] = []
    rest: list[str] = []
    for arg in argv:
        if arg[:1] == "-":
            # A known option used here is bad use; an unknown one gets the one line with the command without it.
            raise BadUse(
                USAGE if arg in MODES or arg in ("--agents", "--version") else unknown_option(arg, [mode, *argv])
            )
        parts = [RAW_PREFIX.sub("", part) for part in NAME_WORDS.findall(arg)]
        on_disk = not isinstance(arg, Named)  # a Named value is no file or folder, also when one is called so
        pathlike = arg in (".", "..") or "/" in arg or os.sep in arg or os.path.splitext(arg)[1][1:] in PATH_SUFFIXES
        # After the first name, a word that exists is a path: `--callers parse src`.
        pathlike = pathlike or (on_disk and bool(names) and os.path.lexists(arg))
        # A name that only bash spells so is none when it is a file or folder.
        plain = all(
            NAME.fullmatch(part) or (SHELL_NAME.fullmatch(part) and valid_name(part, on_disk=on_disk)) for part in parts
        )
        if not rest and parts and not pathlike and plain:
            names += parts
        elif (
            not rest
            and not pathlike
            and not (on_disk and os.path.lexists(arg))
            and all(map(name_part, SEPARATOR.split(RAW_PREFIX.sub("", arg))))
        ):
            names.append(SEPARATOR.split(RAW_PREFIX.sub("", arg))[-1])
        else:
            rest.append(arg)
    if not names:
        # No name was given, or every argument was a path: one line with an example, not the whole usage.
        need = f'readdef: {mode} needs a NAME, e.g. readdef {mode} target a.py (MCP: "calls": ["target"])'
        raise BadUse(USAGE if not argv else need)
    return list(dict.fromkeys(names)), rest


def asked_places(argv: list[str]) -> dict[str, int]:
    """Each argument, and each name in it, -> its position among `argv`, as it stands first."""
    places: dict[str, int] = {}
    for at, arg in enumerate(argv):
        for word in (arg, *re.split(r"[,\s]+|(?<!:):(?!:)", arg)):
            places.setdefault(word, at)
            if name := called_name(word):
                places.setdefault(name, at)
    return places


ALIASES = {
    "--grep": "-e",
    "--around": "-e",
    "--containing": "-e",
    "--list": "--outline",
    "--calls": "--callers",
}


def pattern_words(argv: list[str]) -> set[int]:
    """The places in `argv` of the texts searched for: the word after -e, or an alias of it, whatever it is spelled as,
    also -e.
    """
    places: set[int] = set()
    for i, arg in enumerate(argv):
        if i not in places and ALIASES.get(arg, arg) == "-e":
            places.add(i + 1)
    return places


def aliases(argv: list[str]) -> tuple[list[str], str]:
    """`argv` with the quiet spellings replaced by the command they mean, and a line to print for a bad one ("" when
    all are good): --grep/--around/--containing for -e, --list for --outline, --signatures for --outline with the
    signature style forced, --calls for --callers, and --head N, --tail N, --last N, --from N as FILE:1-N, FILE:-N
    and FILE:N- of each file named. The word right after -e, or an alias of it, is the text searched for and stays
    as it is."""
    out: list[str] = []
    texts: set[int] = set()  # where in `out` such a text is
    ranges: list[tuple[str, str]] = []  # the option and the spot it makes of a file
    forced = False  # --signatures was read as the style flag, not as the text after -e
    i = 0
    while i < len(argv):
        arg = argv[i]
        if ALIASES.get(arg, arg) == "-e":
            out.append("-e")
            if i + 1 < len(argv):
                i += 1
                texts.add(len(out))
                out.append(argv[i])
        elif arg == "--signatures":
            # --signatures is --outline with signatures forced; outlined() reads the flag that stays in the arguments
            forced = True
            if "--outline" not in out:
                out.append("--outline")
            out.append(arg)
        elif arg == "--outline" and forced:
            pass  # --outline came already with --signatures; one is enough
        elif arg in ALIASES:
            alias = ALIASES[arg]
            if alias == "--outline" and "--outline" in out:
                pass  # one --outline is enough, also when --list follows --signatures
            else:
                out.append(alias)
        elif arg in ("--head", "--tail", "--last", "--from"):
            n = argv[i + 1] if i + 1 < len(argv) else ""
            if not (n.isascii() and n.isdigit() and len(n) <= 18 and int(n)):
                return argv, on_one_line(f"readdef: {arg} needs a positive line number")
            spot = {"--head": f"1-{n}", "--tail": f"-{n}", "--last": f"-{n}", "--from": f"{n}-"}[arg]
            ranges.append((arg, spot))
            i += 1
        else:
            out.append(arg)
        i += 1
    if ranges:
        files = [j for j, a in enumerate(out) if j not in texts and os.path.isfile(a) and not LOCATION.fullmatch(a)]
        if not files:
            return argv, f"readdef: {ranges[0][0]} needs a file to take lines from"
        for j in files:
            out[j] = f"{out[j]}:{','.join(spot for _, spot in ranges)}"
    return out, ""


same_build("4d157cd6681ee167")
