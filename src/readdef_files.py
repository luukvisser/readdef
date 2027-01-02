"""Which files there are, which lines ripgrep finds in them and which come first; it parses no source."""

import codecs
import contextlib
import functools
import io
import itertools
import json
import os
import re
import stat
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Container, Iterable, Iterator

from readdef_git import repository
from readdef_rules import PLUGIN_ERRORS, PLUGINS
from readdef_source import MARKDOWN
from readdef_state import CALL, rev_display, say_once
from readdef_text import (
    LISTED,
    as_argument,
    batches,
    has_glob,
    is_pattern,
    json_bytes,
    lazy,
    name_rx,
    normalized,
    not_stdin,
    on_one_line,
    one_line_name,
    program,
    quoted,
    said_path,
    same_build,
    several,
    shown,
    slashed,
)

# What has a meaning of its own in one of ripgrep's globs.
GLOB_SPECIAL = lazy(r"[*?\[\]{}\\]")


# Path characters for one ast-grep run. Windows allows 32,767 for the whole command line: there the rules, which
# grow with the names, the configuration's path, 300 for the program's path and 200 for the other arguments come off
# that. Rules longer than LONG_RULES go to ast-grep in a file, as do the patterns for ripgrep, on every platform: see
# leaving_out(). Elsewhere, larger batches start ast-grep less often.
BATCH = 100_000
WINDOWS_LINE = 32_767 - 300 - 200
LONG_RULES = 16_000
# Path characters for one rg run.
PATHS_ROOM = WINDOWS_LINE - LONG_RULES if os.name == "nt" else BATCH


# A name that is not found is looked for in the whole repository only when the files that hold it have at most this
# many bytes together: that keeps a miss within about 100 ms of what it costs otherwise.
# shortcut: a common name gets no place then; search it in parts if that is missed.
ELSEWHERE_BYTES = 800_000


# shortcut: ripgrep reads no file above this in those searches and says nothing of it, so that a large data file does
# not use up OUTSIDE_SECONDS; list such files if code that large turns up.
UNREAD_BYTES = 10 * ELSEWHERE_BYTES
# rg loads each line whole, so that a file with a longer one than this is not searched, and one line says so.
LONG_LINE = 32 << 20


# How much of a line that PATTERN finds is printed.
CUT = 200


def rg_before_12() -> bool:
    """Whether rg says that it is older than 12.0."""
    command = [program("rg"), "--version"]
    try:
        r = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=10)
    except (OSError, MemoryError, subprocess.TimeoutExpired):
        return False  # the search itself says what fails
    version = re.match(rb"ripgrep (\d+)\.", r.stdout)
    return version is not None and int(version[1]) < 12


def since_12(flag: str) -> tuple[str, ...]:
    """`flag`, which ripgrep takes from 12.0 on, as arguments; none for an older rg, which then reads no .gitignore
    outside a repository (--no-require-git) and searches words more slowly (--no-unicode).
    """
    return () if CALL.once(rg_before_12)() else (flag,)


def searched_parts(f: io.BufferedReader, size: int) -> Iterator[bytes]:
    """The bytes that rg searches of the file `f`, read `size` at a time: UTF-16 with a byte order mark as the UTF-8
    that rg makes of it.
    """
    part = f.read(size)
    utf_16 = part.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))
    decoder = codecs.getincrementaldecoder("utf-16")("replace") if utf_16 else None
    while part:
        yield decoder.decode(part).encode() if decoder else part
        part = f.read(size)


def long_line(path: str) -> bool:
    """Whether the file has a line over LONG_LINE bytes; False when it cannot be read."""
    try:
        status = os.stat(path)
        if not stat.S_ISREG(status.st_mode) or status.st_size <= LONG_LINE:
            return False
        length = 0  # of the line that goes on
        with open(path, "rb") as f:
            # Each part is shorter than LONG_LINE, also decoded, so that a line within one is short enough.
            for part in searched_parts(f, 1 << 19):
                first = part.find(b"\n")
                if length + (len(part) if first < 0 else first) > LONG_LINE:
                    return True
                length = length + len(part) if first < 0 else len(part) - part.rfind(b"\n") - 1
    except (OSError, MemoryError):
        pass
    return False


def passed_over(path: str, cwd: str | None = None) -> bool:
    """long_line() of `path` below `cwd`; says once in a call that such a file is not searched."""
    path = os.path.join(cwd or "", path)
    # As the other lines spell it: from the current folder, when it is below it.
    if cwd and not (below := os.path.relpath(path)).startswith(".."):
        path = below
    real = os.path.realpath(path)
    if real not in CALL.long_lines:
        CALL.long_lines[real] = long_line(path)
        if CALL.long_lines[real]:
            say_once(unsearched_line(f"{said_path(normalized(path))}: a line over {LONG_LINE >> 20} MB"))
    return CALL.long_lines[real]


def rg_options(args: list[str]) -> tuple[int, set[str]]:
    """Where `--` stands in the arguments `args` of rg, and the words before it but the patterns, which may be spelled
    as any of them.
    """
    at, words = 0, set()
    while at < len(args) and args[at] != "--":
        words.add(args[at])
        at += 2 if args[at] == "-e" else 1
    return at, words


def bounded(args: list[str], cwd: str | None = None, until: float | None = None) -> list[list[str]]:
    """The argument lists of the runs of rg that search what `rg ARGS` searches, but the files with a line over
    LONG_LINE: ARGS alone when there is none. `args` end in `--` and the paths. With `until`, as ripgrep().
    """
    at, words = rg_options(args)
    options, paths = args[:at], args[at + 1 :]
    folders = [path for path in paths if os.path.isdir(os.path.join(cwd or "", path))]
    named = [path for path in paths if path not in folders]
    kept = [path for path in named if not passed_over(path, cwd)]

    big: list[str] = []
    if folders and "--max-filesize" not in words:  # with it, no larger file of a folder is read
        # shortcut: one more walk of the folders for each search; keep its list for the call if that is slow.
        timeout = None if until is None else max(until - time.monotonic(), 0.001)
        command = [program("rg"), *options, "--files", "--null", "--", *folders]
        r = subprocess.run(
            command, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=timeout
        )
        for file in map(os.fsdecode, r.stdout.split(b"\0")):
            with contextlib.suppress(OSError):
                if file and os.stat(os.path.join(cwd or "", file)).st_size > LONG_LINE:
                    big.append(file)
    searched = [file for file in big if not passed_over(file, cwd)]
    if len(kept) == len(named) and len(searched) == len(big):
        return [args]
    runs = []
    if folders:  # rg searches a named file whatever its size
        runs.append([*options, "--max-filesize", str(LONG_LINE), "--", *folders, *kept])
        # A large file of a folder is walked to as before, from its own folder: rg reads a file that is named
        # another way, past a NUL byte.
        # shortcut: on Windows, and with a name that no glob can spell, it is named; revisit if such files turn up.
        walked = [file for file in searched if os.name != "nt" and os.path.basename(file).isprintable()]
        for file in walked:
            folder, name = os.path.split(file)
            glob = re.sub(r"[^\w]", r"\\\g<0>", name)
            runs.append([*options, "--max-depth", "1", "-g", glob, "--", folder or "."])
        searched = [file for file in searched if file not in walked]
    else:
        searched = kept
    return runs + [[*options, "--", *batch] for batch in batches(searched, PATHS_ROOM)]


def rg_said(err: bytes) -> list[str]:
    """The lines of `err`, what rg wrote to stderr, without `rg: `: LISTED of them, those on what was not searched
    first, and one that counts the rest. A file name can hold line breaks, so a line is text to print: nothing about
    files or hits is read from it.
    """
    split = (line.rstrip("\r").removeprefix("rg: ") for line in err.decode(errors="replace").split("\n"))
    lines = [line for line in split if line.strip()]
    if len(lines) <= LISTED:
        return lines
    lines.sort(key=rule_skipped)  # stable
    rest = lines[LISTED:]
    return [*lines[:LISTED], f"{len(rest)} more lines of rg{' on ignore rules' if rule_skipped(rest[0]) else ''}"]


class OwnLine(str):
    """A line that readdef makes itself, told from rg's lines by its type: a file name can spell any text."""


def ripgrep(
    args: list[str],
    cwd: str | None = None,
    until: float | None = None,
    unreadable: set[tuple[str | None, bytes]] | None = None,
    errors: list[str] | None = None,
) -> list[str] | None:
    """The files that `rg --hidden ARGS` lists, without what is in .git; None when it cannot tell, or has not ended
    at the time.monotonic() `until`. A name that is not UTF-8 is listed as Python spells such a name. With
    `unreadable`, a run whose only errors are refused permissions is complete without what it was refused, and rg's
    lines on that are added to the set, each with `cwd`, to be counted. With `errors`, for a listing that is printed,
    what rg listed is given however
    it ended, and its lines on what it could not list are added to `errors`, for --files its warnings too; the last
    one says why when it could not run or ended with nothing listed.
    """
    command = ["--no-config", "--null", "--hidden", "-g", "!.git", *args]
    timeout = None if until is None else max(until - time.monotonic(), 0.001)
    try:
        runs = [command] if "--files" in rg_options(args)[1] else bounded(command, cwd, until)
        # stdin: rg reads it for a folder called "-".
        done = [
            subprocess.run(
                [program("rg"), *one],
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                check=False,
                timeout=timeout if until is None else max(until - time.monotonic(), 0.001),
            )
            for one in runs
        ]
    except (OSError, MemoryError, subprocess.TimeoutExpired) as e:
        if errors is not None:
            errors.append(OwnLine(f"cannot run rg: {getattr(e, 'strerror', None) or type(e).__name__}"))
        return None
    # As one run: a crash, else an error, else whether one of them found something.
    codes = [r.returncode for r in done]
    code = next((c for c in codes if c not in (0, 1, 2)), 2 if 2 in codes else 0 if 0 in codes else 1)
    out, err = b"".join(r.stdout for r in done), b"".join(r.stderr for r in done)
    r = subprocess.CompletedProcess(command, code, out, err)
    if errors is not None:
        if r.returncode == 2 or args[:1] == ["--files"]:  # else there are only warnings, about ignore files
            said = rg_said(r.stderr)
            # An error that is not about a file or folder, with nothing listed: rg did not search, as when it
            # refuses an argument. Its first line says why, and the last line given here is the one for that.
            if r.returncode == 2 and not r.stdout and said and not any("(os error " in line for line in said):
                errors += [*said[1:], said[0]]
                return None
            errors += said
        if r.returncode not in (0, 1, 2):  # a signal or a crash
            errors.append(OwnLine(f"rg ended with status {r.returncode}"))
            if not r.stdout:
                return None
    elif r.returncode == 2 and unreadable is not None:
        # EPERM and EACCES; on Windows ERROR_ACCESS_DENIED.
        ends = (b"(os error 5)",) if os.name == "nt" else (b"(os error 1)", b"(os error 13)")
        lines = [line.rstrip(b"\r") for line in r.stderr.split(b"\n") if line.strip()]
        if not lines or not all(line.endswith(ends) for line in lines):
            return None
        unreadable.update((cwd, line) for line in lines)
    elif r.returncode not in (0, 1):
        return None
    return [slashed(os.fsdecode(file)) for file in r.stdout.split(b"\0") if file]


def has_any(folder: os.PathLike, files: tuple[str, ...]) -> bool:
    return any(os.path.lexists(os.path.join(folder, file)) for file in files)


def glob_of_paths(word: str) -> list[str]:
    """The files that the argument `word` matches, when it is a glob with a folder."""
    return (expand_glob(word) or []) if has_glob(word) and "/" in slashed(word) else []


def rg_ways(folder: str) -> list[tuple[str | None, tuple[str, ...], str | None]]:
    """The ways for ripgrep to search `folder`, the best one first: the folder to run it in, its flags for the ignore
    files, and the root of the repository that a second run reads its rules from, or None; with no folder to run in,
    it is given `folder` as it is.

    ripgrep 14 reads some patterns of an ignore file wrong when it searches below the folder of that file. So it runs
    in the highest of the root of the repository of `folder` and the folders above it with an ignore file, only on the
    way to `folder` and in it. The ignore files are .ignore and .rgignore, and in no repository also .gitignore: a
    .gitignore above a repository does not count in it. git reads a pattern with a `/` of its global excludes from the
    root of the repository, and ripgrep from the folder it runs in: so where that is above the repository, a run from
    the repository's root says what the global excludes leave. The other ways are for a folder of which the rules
    above leave nothing.
    """
    import pathlib  # noqa: PLC0415 - here: most runs need none, and loading it takes 5 ms

    real = pathlib.Path(os.path.realpath(folder))
    repo = repository(folder)
    marks = (".ignore", ".rgignore")
    always: tuple[str, ...] = ()
    if repo is None:
        marks, always = (".gitignore", *marks), since_12("--no-require-git")
    marked = [str(path) for path in real.parents if has_any(path, marks)]
    top = min(filter(None, [repo, *marked[-1:]]), key=len, default=None)
    if top is None or not os.path.isdir(folder):
        return [(None, always, None)]
    if repo in (None, top):
        ways = [(top, always, None)]
    else:
        ways = [(top, ("--no-ignore-global",), repo), (repo, ("--no-ignore-parent",), None)]
    return [*ways, (None, ("--no-ignore-parent", *since_12("--no-require-git")), None)]


def starts_above(start: str) -> list[str]:
    """The starts of the paths of the folders above the one whose paths start with `start`: of "./a/b/", "./" and
    "./a/"."""
    return [start[: i + 1] for i, c in enumerate(start[:-1]) if c == "/"]


def start_of(path: str, starts: Container[str]) -> str:
    """The start in `starts` that `path` has, else ""."""
    at = path.find("/")
    while at >= 0:
        if path[: at + 1] in starts:
            return path[: at + 1]
        at = path.find("/", at + 1)
    return ""


def leaving_out(cwd: str, starts: Iterable[str], listed: dict[str, list[str]]) -> list[str] | None:
    """The arguments for ripgrep, run in `cwd`, that leave out what is beside the ways to the folders whose paths
    start with `starts`; `listed` keeps what each folder on a way holds. None when they are too long for a command
    line and no file can hold them. OSError when a folder on a way cannot be listed.
    """
    on_way = dict.fromkeys(at for start in starts for at in (*starts_above(start), start))
    patterns = []
    for at in dict.fromkeys(at for start in starts for at in starts_above(start)):
        path = os.path.normpath(os.path.join(cwd, at))
        if path not in listed:
            listed[path] = os.listdir(path)
        for name in listed[path]:
            # A path that is not UTF-8 or holds a line break, or a name that ends in a space, is no pattern that
            # ripgrep takes, or it stands for another name: it is searched, and what it holds is not on a way.
            beside = at + name
            if f"{beside}/" not in on_way and shown(beside) == beside == beside.rstrip() and "\n" not in beside:
                patterns.append("/" + GLOB_SPECIAL.sub(r"\\\g<0>", beside[2:]))
    # Every argument has a length the system limits: a folder of many entries goes to ripgrep in a file.
    if sum(map(len, patterns)) + 8 * len(patterns) <= LONG_RULES:
        return [arg for pattern in patterns for arg in ("-g", f"!{pattern}")]
    file = temporary_file("".join(f"{pattern}\n" for pattern in patterns), ".ignore")
    return None if file is None else ["--ignore-file", file]


def listed_from(
    repo: str, cwd: str, starts: Iterable[str], listed: dict[str, list[str]], until: float | None = None
) -> set[str] | None:
    """The files that rg, run in the repository `repo` below `cwd`, lists in the folders whose paths from `cwd` start
    with `starts`, spelled as from `cwd`; None when it cannot tell.
    """
    prefix = "./" + slashed(os.path.join(os.path.relpath(repo, cwd), ""))
    left_out = leaving_out(repo, ["./" + start[len(prefix) :] for start in starts], listed)
    if left_out is None:
        return None
    found = ripgrep(["--files", "--no-ignore-parent", *left_out, "--", "."], repo, until, errors=[])
    return None if found is None else {prefix + path.removeprefix("./") for path in found}


def spelled_below(
    cwd: str,
    folders: dict[str, str],
    allowed: set[str] | None,
    hit: set[str],
    path: str,
    *,
    said: bool = False,
) -> str | None:
    """`path`, as rg run in `cwd` lists it, as a path below its folder of `folders`, keyed by how the paths below
    each start; None when it is below none or not in `allowed`, and `hit` gets the start otherwise. With `said`,
    `path` is a line of rg that starts with a path: it is spelled the same way, or else with `cwd`.
    """
    if said:
        name, colon, rest = path.partition(": ")
        name = slashed(name)
        if start := start_of(f"{name}/", folders):
            below = name[len(start) :]
            name = slashed(os.path.join(folders[start], below)) if below else folders[start]
        elif name.startswith("./"):
            name = slashed(os.path.join(cwd, name[2:]))
        else:
            return path
        return name + colon + rest
    start = start_of(path, folders)
    if not start or (allowed is not None and path not in allowed):
        return None
    hit.add(start)
    return slashed(os.path.join(folders[start], path[len(start) :]))


def disk_case(cwd: str, parts: tuple[str, ...], listed: dict[str, list[str]]) -> list[str]:
    """`parts`, a path below `cwd`, spelled as the folders list them: a disk that does not tell the cases apart, as
    macOS has, keeps the typed case in a real path. `listed` is leaving_out()'s.
    """
    spelled: list[str] = []
    for part in parts:
        folder = os.path.normpath(os.path.join(cwd, *spelled))
        try:
            if folder not in listed:
                listed[folder] = os.listdir(folder)
            if part not in listed[folder]:
                path = os.path.join(folder, part)
                same = (
                    name
                    for name in listed[folder]
                    if name.casefold() == part.casefold() and os.path.samefile(os.path.join(folder, name), path)
                )
                part = next(same, part)
        except OSError:
            pass
        spelled.append(part)
    return spelled


def gitignore_above(path: str) -> bool:
    """Whether a folder above `path` has a .gitignore."""
    real = os.path.realpath(path)
    while (above := os.path.dirname(real)) != real:
        if os.path.lexists(os.path.join(above, ".gitignore")):
            return True
        real = above
    return False


def nested_repositories(folders: list[str], until: float | None) -> list[str]:
    """The repositories in those of `folders` that are in no repository, where a .gitignore above one may hide files
    of it: git reads none above a repository, but with --no-require-git ripgrep does, so each is searched apart. One
    that such a file leaves out as a whole is not found, and stays left out; so is one whose .git is a symlink when its
    files are all left out. Says when they cannot be looked for.
    """
    if (key := tuple(folders)) in CALL.nested:
        return CALL.nested[key]
    outside = [folder for folder in folders if repository(folder) is None]
    roots: set[str] = set()
    seen: set[str] = set()  # the folders of listed files that are looked at
    why: list[str] = []  # for the walks that did not end well

    def files(args: list[str], cwd: str | None) -> list[str]:
        errors: list[str] = []
        found = ripgrep(["--files", *args], cwd, until, errors=errors)
        if found is None or any(isinstance(error, OwnLine) for error in errors):
            why.append(errors[-1])
        return found or []

    def walk(cwd: str | None, last: list[str], there: Callable[..., str | None]) -> tuple[bool, list[str]]:
        # Of a .git folder, HEAD alone is read; a .git file stands in a worktree and a submodule.
        marks = ["-g", "**/.git/HEAD", "-g", "**/.git", "-g", "!**/.git/*/", "-g", "**/.gitignore"]
        ignoring = False
        for file in files([*marks, *last], cwd):
            if (path := there(file)) is not None:
                folder, name = os.path.split(path)
                ignoring = ignoring or name == ".gitignore"
                if name == ".git":
                    roots.add(os.path.normpath(folder or "."))
                elif name == "HEAD" and os.path.basename(folder) == ".git":
                    roots.add(os.path.normpath(os.path.dirname(folder) or "."))
        # rg lists no symlink: a repository whose .git is one is found by its other files.
        if ignoring or any(map(gitignore_above, outside)):
            for file in files(last, cwd):
                folder = os.path.dirname(there(file) or "")
                while folder not in seen:
                    seen.add(folder)
                    mark = os.path.join(folder, ".git")
                    if os.path.islink(mark) and os.path.exists(mark):
                        roots.add(os.path.normpath(folder or "."))
                    folder = os.path.dirname(folder)
        return bool(why), []

    if outside and since_12("--no-require-git"):
        below_folders(outside, walk, until, apart=False)
    given = {os.path.realpath(folder) for folder in folders}
    apart: list[str] = []
    for root in sorted(roots):
        # A repository inside one that is searched apart is read with it.
        if any(root.startswith(os.path.join(outer, "")) for outer in apart) or os.path.realpath(root) in given:
            continue
        if gitignore_above(root):
            apart.append(root)
    if not why:
        CALL.nested[key] = apart
    elif until is None or time.monotonic() < until:  # past `until`, the search itself says that it took too long
        names = ", ".join(map(said_path, outside))
        say_once(
            on_one_line(
                f"readdef: not searched: repositories below {names} with a .gitignore above (no walk: {why[0]})"
            )
        )
    return apart


def below_folders(
    folders: list[str],
    search: Callable[[str | None, list[str], Callable[..., str | None]], tuple[bool, list[str]]],
    until: float | None = None,
    *,
    apart: bool = True,
) -> list[str]:
    """`search(cwd, last, there)` for the runs of ripgrep that read the ignore files above `folders` right: in `cwd`
    (None: the current folder), with `last` as its last arguments, it lists paths that `there` spells as below their
    folder of `folders`, None for one that is not there. With `said`, `there` spells a line of rg.

    The folders that one run can take share it. `search` returns whether it could not run, and its lines on what it
    could not search. Where a run lists no file below a folder, the rules above hide a folder that is named, and it
    is searched again the next of the ways of rg_ways(). Returns the lines, without those of a run that was done
    again for all its folders. With `apart`, the repositories of nested_repositories() are searched too.
    """
    import pathlib  # noqa: PLC0415 - here: most runs need none, and loading it takes 5 ms

    ways = [(folder, rg_ways(folder)) for folder in folders]
    alone: list[tuple[str | None, tuple[str, ...], str | None]] = [(None, ("--no-ignore-parent",), None)]
    for root in nested_repositories(folders, until) if apart else []:
        way = rg_ways(root)
        # With no .ignore above, one run takes all such repositories.
        ways.append((root, alone if way[0][0] is None or os.path.samefile(way[0][0], root) else way))
    listed: dict[str, list[str]] = {}  # a folder on a way -> what it holds
    lines: list[str] = []
    while ways:
        direct: dict[tuple[str, ...], list[str]] = {}  # flags -> the folders that rg is given as they are
        # What a run shares -> for each such run, the start of each folder's paths -> the folder and its ways, and
        # the starts of all folders on the way to one. No folder of a run is inside another: leaving out what is
        # beside the way to the inner one would leave out files of the outer one.
        shared: dict[tuple[str, tuple[str, ...], str | None], list[tuple[dict[str, tuple], set[str]]]] = {}
        for folder, left in ways:
            cwd, flags, repo = left[0]
            if cwd is None:
                direct.setdefault(flags, []).append(folder)
                continue
            parts = pathlib.Path(os.path.realpath(folder)).relative_to(cwd).parts
            start = "/".join((".", *disk_case(cwd, parts, listed), ""))
            above = starts_above(start)
            runs = shared.setdefault((cwd, flags, repo), [])
            for members, on_ways in runs:
                if start not in on_ways and members.keys().isdisjoint(above):
                    break
            else:
                members, on_ways = {}, set()
                runs.append((members, on_ways))
            members[start] = (folder, left)
            on_ways.update(above, (start,))
        ways = []
        for (cwd, flags, repo), runs in shared.items():
            for members, _ in runs:
                try:
                    left_out = leaving_out(cwd, members, listed)
                except OSError:
                    left_out = None
                if left_out is None:  # rg is given the folders themselves
                    for folder, _ in members.values():
                        always = () if repository(folder) else since_12("--no-require-git")
                        direct.setdefault(always, []).append(folder)
                    continue
                last = [*flags, *left_out, "--", "."]
                # Without it, what the global excludes leave out in the repository is searched too.
                allowed = listed_from(repo, cwd, members, listed, until) if repo else None
                below = {start: folder for start, (folder, _) in members.items()}
                hit: set[str] = set()
                there = functools.partial(spelled_below, cwd, below, allowed, hit)
                failed, said = search(cwd, last, there)
                again: list[str] = []
                # Nothing above hides the root that ripgrep runs in.
                missed = [start for start in members if start != "./" and start not in hit]
                if missed and not failed:
                    held = ripgrep(["--files", *last], cwd, until, errors=[])
                    if held is None:  # it cannot tell: the next way lists a folder again rather than not at all
                        again = missed
                    else:
                        kept = {start_of(path, below) for path in held if allowed is None or path in allowed}
                        again = [start for start in missed if start not in kept]
                ways += [(members[start][0], members[start][1][1:]) for start in again]
                if len(again) < len(members):
                    lines += [line for said_line in said if (line := there(said_line, said=True)) is not None]
        for flags, paths in direct.items():
            for batch in batches(paths, PATHS_ROOM):
                lines += search(None, [*flags, "--", *batch], lambda path, *, said=False: path)[1]
    return list(dict.fromkeys(lines))


def with_names(
    names: list[str],
    folders: list[str],
    until: float | None = None,
    unreadable: set[tuple[str | None, bytes]] | None = None,
) -> list[str] | None:
    """The files under `folders` that hold one of `names` as a word, found with ripgrep; None when it cannot tell.
    With `until`, a time.monotonic() at which to give up, files above UNREAD_BYTES are not read.
    """
    patterns = any(is_pattern(name) for name in names)
    search = ["--files-with-matches", "--text", "--case-sensitive", "--word-regexp"]
    if not patterns:
        search.append("--fixed-strings")
    if until is not None:
        search += ["--max-filesize", str(UNREAD_BYTES)]
    search += [arg for name in names for arg in ("-e", name_rx(name) if patterns else name)]
    return matching(search, folders, until, unreadable)


def matching(
    search: list[str],
    folders: list[str],
    until: float | None = None,
    unreadable: set[tuple[str | None, bytes]] | None = None,
    errors: list[str] | None = None,
) -> list[str] | None:
    """The files under `folders` that `rg SEARCH` lists, with the ignore files above them read as git reads them;
    None when it cannot tell. The other arguments are ripgrep()'s.
    """
    found: list[str] = []
    failed = False

    def run(cwd: str | None, last: list[str], there: Callable[..., str | None]) -> tuple[bool, list[str]]:
        nonlocal failed
        lines: list[str] = []
        if not failed:
            files = ripgrep([*search, *last], cwd, until, unreadable, None if errors is None else lines)
            failed = files is None
            found.extend(path for file in files or [] if (path := there(file)) is not None)
        return failed, lines

    said = below_folders(folders, run, until)
    if errors is not None:
        errors += said
    if nested_repositories(folders, until):  # a file of one may be listed twice, spelled two ways
        found = list({os.path.normpath(file): file for file in found}.values())
    return None if failed else found


def of_unused_plugin(path: str) -> bool:
    """Whether the suffix of `path` is one of a plug-in that was refused or cannot run."""
    suffix = os.path.splitext(path)[1][1:]
    refused = any(suffix in suffixes for _, suffixes in PLUGIN_ERRORS if suffixes)
    return refused or any(suffix in PLUGINS[name].suffixes for name in CALL.broken if name in PLUGINS)


def temporary_file(text: str, suffix: str) -> str | None:
    """A file that holds `text`, in the temporary folder until answer() removes it; None when it cannot be written."""
    if text not in CALL.rule_files:
        import tempfile  # noqa: PLC0415 - here: only a long command line needs a file

        try:
            # Its name is known before it exists, so that a signal at any moment leaves a file to remove.
            CALL.rule_files[text] = os.path.join(tempfile.gettempdir(), f"readdef-{os.urandom(8).hex()}{suffix}")
            with open(CALL.rule_files[text], "x", encoding="utf-8") as f:
                f.write(text)
        except (OSError, UnicodeError):
            if file := CALL.rule_files.pop(text, None):  # not written whole: a later run does not read it
                with contextlib.suppress(OSError):
                    os.remove(file)
            return None
    return CALL.rule_files[text]


def file_list(folders: list[str], errors: list[str] | None = None) -> list[str] | None:
    """The files under `folders` that ripgrep lists, hidden ones too, as matching() does; with `errors`, the lines
    ripgrep gave for what it could not list, without its `rg: ` prefix. None when they cannot be listed: the last of
    those lines then says why.
    """
    found = matching(["--files"], folders, errors=[] if errors is None else errors)
    return None if found is None else [normalized(file) for file in found]  # as ast-grep


def folder_lists(folders: list[str]) -> dict[str, tuple[list[str] | None, list[str]]]:
    """file_list() of each of `folders` with its lines on what it could not list, from one listing of them all, so
    that many folders take few runs of rg; each is listed by itself when that one cannot list them.
    """
    errors: list[str] = []
    found = file_list(folders, errors) if len(folders) > 1 else None
    if found is None:
        lists = {}
        for folder in folders:
            errors = []
            lists[folder] = (file_list([folder], errors), errors)
        return lists
    below: dict[str, dict[str, None]] = {normalized(folder): {} for folder in folders}
    for file in found:
        at = file
        while at != os.path.dirname(at):
            at = os.path.dirname(at)
            if (at or ".") in below:
                below[at or "."][file] = None
    return {folder: (list(below[normalized(folder)]), errors) for folder in folders}


def not_listed(folders: list[str], errors: list[str]) -> str:
    """The line that says why file_list() could not list the files under `folders`."""
    why = on_one_line(errors[-1]) if errors else "rg failed"
    names = ", ".join(said_path(folder) for folder in folders)
    return on_one_line(f"readdef: not searched: {names} (cannot list the files: {why})")


def say_not_listed(folders: list[str], errors: list[str]) -> None:
    """Print not_listed()'s line, once in a call."""
    say_once(not_listed(folders, errors))


def rule_skipped(error: str) -> bool:
    """Whether rg's line `error` is about a line of an ignore file that it cannot read: no file is left out."""
    if re.fullmatch(r"\d+ more lines of rg on ignore rules", error):  # of rg_said()
        return True
    # A file named like `a: line 3: b` that PCRE2 gives up on is not a rule.
    if "(os error " in error or re.search(r": PCRE2: error matching: [^:]*\Z", error):
        return False
    return re.search(r": line \d+: ", error) is not None


def unsearched_line(error: str) -> str:
    """The line for rg's line `error` on what it could not search or read."""
    return f"readdef: {'ignore rule skipped' if rule_skipped(error) else 'not searched'}: {on_one_line(error)}"


def say_rg_errors(errors: list[str]) -> None:
    """Print a line for each of `errors`, lines of rg, once in a call."""
    # The search for definitions, which says such a line itself, may have printed it already.
    printed = getattr(sys.stdout, "getvalue", str)()
    for error in errors:
        # A search from "." names a path with ./ before it, one of a folder below it without.
        if all(unsearched_line(spelled) + "\n" not in printed for spelled in (error, f"./{error}")):
            say_once(unsearched_line(error))


def glob_rx(pattern: str) -> re.Pattern[str]:
    """The regex that matches the paths the glob `pattern` matches: `**` any number of folders, also none, `*` and
    `?` within one path part, and `[...]` a class of characters. Matched against the paths ripgrep lists, so no
    folder is walked to expand a pattern — a link that points back at its own folder cannot hang the expansion."""
    out, i = "", 0
    while i < len(pattern):
        c = pattern[i]
        if c == "*":
            if pattern[i : i + 2] == "**":
                i += 2
                if i < len(pattern) and pattern[i] == "/":
                    out += "(?:.*/)?"  # `**/` also matches no folder at all
                    i += 1
                elif i == len(pattern) and out.endswith("/"):
                    out = out[:-1] + "(?:/.*)?"  # a trailing `/**` also matches the folder itself
                else:
                    out += ".*"
            else:
                out += "[^/]*"
                i += 1
        elif c == "?":
            out += "[^/]"
            i += 1
        elif c == "[":
            j = i + 1
            if j < len(pattern) and pattern[j] in "!^":
                j += 1
            if j < len(pattern) and pattern[j] == "]":
                j += 1
            while j < len(pattern) and pattern[j] != "]":
                j += 1
            if j < len(pattern):
                negated = pattern[i + 1] in "!^"
                # Escaped: what `re` would read as the end of the class or warn about as a set operation, and a
                # first `-`, which would make a range with the `/` before it.
                body = re.sub(r"[\[\]\\&~|]|^-", r"\\\g<0>", pattern[i + 1 + negated : j])
                out += f"[^/{body}]" if negated else f"[{body}]"  # no class of a negation matches a `/`
                i = j + 1
            else:
                out += re.escape(c)
                i += 1
        else:
            out += re.escape(c)
            i += 1
    return re.compile(out, re.S)


def expand_glob(pattern: str, *, with_folders: bool = False, errors: list[str] | None = None) -> list[str] | None:
    """The existing files the glob `pattern` matches — *, ?, [...] and ** — as a folder search would find them:
    hidden files too, gitignored ones not, and no folders unless `with_folders`, which also gives the folders a
    folder search would read, never a link. The files are those ripgrep lists under the folder the pattern starts
    in, so its ignore rules are a folder search's, and the pattern is matched against them in Python, without
    walking the folders itself. A file whose name holds glob characters is matched like any other; the caller does
    not expand a pattern that exists as written, so it wins. None when the files cannot be listed, with file_list()'s
    lines in `errors`."""
    folders_only = pattern.endswith("/")  # a trailing slash matches folders, never files
    if folders_only:
        pattern = pattern.rstrip("/")
    pattern = slashed(pattern)
    head = re.split(r"[*?[]", pattern, maxsplit=1)[0]
    root = os.path.dirname(head) if "/" in head else ""
    try:
        os.stat(root or ".")
    except (FileNotFoundError, NotADirectoryError):
        return []  # nothing to list: missing_path() says that no file matches, not what rg says of the folder
    except OSError:
        pass  # rg says why
    found = file_list([root or "."], errors)
    if found is None:
        return None
    listed = set(found)
    folders: set[str] = set()
    if with_folders:
        for file in listed:  # the folders a folder search would read, from the files it lists
            folder = os.path.dirname(file)
            while folder and folder not in folders:
                folders.add(folder)
                folder = os.path.dirname(folder)
    try:
        rx = glob_rx(normalized(pattern))
    except re.error:
        return []
    out = [] if folders_only else sorted(file for file in listed if rx.fullmatch(file))
    # Files first: a file a glob matches keeps its signature outline, and a folder it matches outlines only what
    # is left. A folder that is a link is never outlined: a folder search does not read through it.
    return out + sorted(folder for folder in folders if rx.fullmatch(folder) and not os.path.islink(folder))


def per_folder(paths: list[str]) -> Counter:
    """How many of `paths` each of their folders holds."""
    return Counter(os.path.dirname(path) or "." for path in paths)


def folder_counts(counts: Counter, room: int, *, apart: bool = False) -> str:
    """The folders of `counts` with their number each, the deepest folders counted in their parents until that takes
    at most `room` characters or one folder is left; "" when `counts` holds one folder to begin with. With `apart`,
    where the parents would be one folder, which says nothing, the folders with the most that fit are named and the
    others counted together.
    """
    if len(counts) < 2:
        return ""

    def depth(folder: str) -> int:
        return 0 if folder == "." else normalized(folder).count("/") + 1

    while True:
        order = sorted(counts.items(), key=lambda item: (set_apart(os.path.join(item[0], "_")), item[0]))
        said = ", ".join(f"{quoted(folder)} ({count})" for folder, count in order)
        if len(said) <= room or len(counts) == 1:
            return said
        deepest = max(map(depth, counts))
        merged: Counter = Counter()
        for folder, count in counts.items():
            merged[os.path.dirname(folder) or "." if depth(folder) == deepest else folder] += count
        if merged == counts:
            return said
        if apart and len(merged) == 1:
            return most_counted(counts, room)
        counts = merged


def most_counted(counts: Counter, room: int) -> str:
    """The folders of `counts` with the most, source folders first, within `room` characters, and in one figure what
    the others hold.
    """
    order = sorted(counts, key=lambda folder: (set_apart(os.path.join(folder, "_")), -counts[folder], folder))
    said: list[str] = []
    for folder in order:
        part = f"{quoted(folder)} ({counts[folder]})"
        if said and len(", ".join([*said, part])) > room:
            break
        said.append(part)
    if others := order[len(said) :]:
        said.append(f"{sum(counts[folder] for folder in others)} in {len(others)} other folders")
    return ", ".join(said)


def names_by_folder(paths: list[str], room: int) -> str:
    """One line per folder with the names of the files of `paths` in it, `folder/: name name`, folders of tests last,
    within `room` characters; the files that do not fit are counted by folder in one more line.
    """
    groups: dict[str, list[str]] = {}
    for path in paths:
        folder, name = os.path.split(as_argument(rev_display(path)))
        groups.setdefault(folder or ".", []).append(name)
    order = sorted(groups, key=lambda folder: (set_apart(os.path.join(folder, "_")), folder))
    lines = {folder: f"{quoted(folder)}/: {' '.join(map(quoted, groups[folder]))}\n" for folder in order}
    if sum(map(len, lines.values())) <= room:
        return "".join(lines.values())
    kept = min(max(room // 8, 200), 1100)  # for the line that counts what is not named
    room -= kept
    out = ""
    left: list[str] = []
    for folder in order:
        names = [quoted(name) for name in groups[folder]]
        line = f"{quoted(folder)}/:"
        taken = 0
        while taken < len(names) and len(out) + len(line) + len(names[taken]) + 2 <= room:
            line += " " + names[taken]
            taken += 1
        if taken:
            out += line + "\n"
        left += [slashed(os.path.join(folder, name)) for name in groups[folder][taken:]]
    counted = folder_counts(per_folder(left), kept)
    if not counted:  # all in one folder
        counted = f"{quoted(os.path.dirname(left[0]))} ({len(left)})"
    return f"{out}readdef: {len(left)} more files, not named, in: {counted}\n"


# A path that reads as a test file: a `test`, `tests` or `testing` folder, or a name part that is `test` or
# `tests`, as in test_a.py, a_test.py, a.test.js or Test.java — not the `test` inside `contest` or `latest`.
TEST_FILE = lazy(r"(?i)(?:^|[/\\])(?:tests?|testing)(?:[/\\]|$)|(?:^|[._-])tests?(?=[._-]|$)")


def is_test_file(path: str) -> bool:
    """Whether `path` reads as a test file."""
    return bool(TEST_FILE.search(path))


# Folders of examples, of test data, of benchmarks and of code from elsewhere. Their files, test files and minified
# files come after the others, see set_apart().
SUPPORT_FOLDERS = frozenset(
    "example examples fixture fixtures __fixtures__ __mocks__ testdata benchmark benchmarks deps vendor".split()  # noqa: SIM905
)


def name_paths(paths: Iterable[str], *, anew: bool = True) -> None:
    """Note `paths` as the files and folders given by name, `anew` instead of those noted before."""
    if anew:
        CALL.named_files.clear()
        CALL.named_folders.clear()
    CALL.set_apart.clear()
    cwd = slashed(os.getcwd()).rstrip("/") + "/"
    for named in map(normalized, paths):
        if not os.path.isdir(named):
            CALL.named_files.add(named)
            continue
        # Of an absolute folder outside the current one, only its own name says what it holds.
        if named.startswith(cwd):
            root = named.removeprefix(cwd)
        else:
            root = os.path.basename(named) if os.path.isabs(named) else named
        prefix = "" if named == "." else named.rstrip("/") + "/"
        CALL.named_folders[named] = prefix, reads_as_support(root + "/")


def reads_as_support(path: str) -> bool:
    """Whether `path`, a file or a folder with a final slash, reads as a test or minified file or as in one of
    SUPPORT_FOLDERS.
    """
    *folders, name = path.lower().split("/")
    # The file name by itself too: TEST_FILE sees the start of a name only at the start of the text.
    test = is_test_file(path) or is_test_file(name)
    return test or name.endswith(".min.js") or not SUPPORT_FOLDERS.isdisjoint(folders)


def set_apart(path: str) -> bool:
    """Whether the file `path` comes after the others in a result over folders: below a searched folder, it
    reads_as_support(). Never a file given by its name, nor one below a given folder that reads so itself.
    """
    if (answer := CALL.set_apart.get(path)) is None:
        answer = CALL.set_apart[path] = below_named(normalized(path))
    return answer


def below_named(path: str) -> bool:
    """set_apart() of the normalized() `path`, not yet cached."""
    if path in CALL.named_files or path in CALL.named_folders:
        return False
    below = path
    for prefix, support in CALL.named_folders.values():
        if path.startswith(prefix):
            if support:
                return False
            below = path.removeprefix(prefix)
    return reads_as_support(below)


def source_first(files: Iterable[str]) -> list[str]:
    """`files` in order, those that are set_apart() after the others."""
    return sorted(files, key=lambda file: (set_apart(file), file))


# The suffixes of a file of documentation.
DOCS = (*MARKDOWN, ".rst", ".txt", ".adoc")


def code_rank(path: str) -> int:
    """0 for a source file, 1 for documentation, 2 for one that is set_apart(): the order in which -e prints its
    hits, so that the room under the size limit goes to code.
    """
    return 2 if set_apart(path) else 1 if rev_display(path).lower().endswith(DOCS) else 0


def holding_folders(files: list[str]) -> str:
    """The folders of `files`, with how many of them each holds, as many as fit one line."""
    counts = per_folder([as_argument(file) for file in files])
    return folder_counts(counts, 100, apart=True) or quoted(next(iter(counts)))


def by_end(files: Iterable[str]) -> dict[str, list[str]]:
    """Each run of whole last components of each of `files` -> the files that end with it, in their order."""
    ends: dict[str, list[str]] = {}
    for file in files:
        parts = file.split("/")
        for i in range(len(parts)):
            ends.setdefault("/".join(parts[i:]), []).append(file)
    return ends


def cut_around(text: str, start: int, end: int) -> str:
    """`text`, or when it is longer than CUT, CUT characters of it around its match from `start` to `end`, with
    `[cut]` on each side that is cut: the first ones when the match ends among them, else those from CUT // 2 before
    the match.
    """
    if len(text) <= CUT:
        return text
    first = max(start - CUT // 2, 0) if end > CUT else 0
    last = first + CUT
    return f"{'[cut] ' if first else ''}{text[first:last]}{' [cut]' if last < len(text) else ''}"


def rg_lines(
    pattern: str, paths: list[str], *, whole: bool = False, engine: tuple[str, ...] = ()
) -> tuple[list[tuple[str, int, str]], list[str]]:
    """The path, number and text of each line under `paths` that ripgrep's regex `pattern` finds, in order, and what rg
    says it could not search. `engine` is the flags of pattern_engine(). The files are those that a NAME is looked up
    in, without the binary ones in folders; each real file once, a named one as it is named. A long line is cut around
    its first match, unless `whole`.
    """
    search = ["--crlf", "--case-sensitive", "-e", pattern]
    # For PCRE2 every text file is listed, and searched by pcre2_records() under its deadline.
    listing = ["--files-with-matches", "--crlf", "-e", ""] if engine else ["--files-with-matches", *search]
    folders = [path for path in paths if os.path.isdir(path)]
    errors: list[str] = []
    listed = matching(listing, folders, errors=errors) if folders else []

    def run(command: list[str]) -> bytes:
        try:
            r = subprocess.run([program("rg"), *command], stdin=subprocess.DEVNULL, capture_output=True, check=False)
        except (OSError, MemoryError) as e:
            errors.append(OwnLine(f"cannot run rg: {getattr(e, 'strerror', None) or type(e).__name__}"))
            return b""
        if r.returncode == 2:  # else there are only warnings, about ignore files
            errors.extend(rg_said(r.stderr))
        elif r.returncode not in (0, 1):  # a signal or a crash
            errors.append(OwnLine(f"rg ended with status {r.returncode}"))
        return r.stdout

    if listed is None:
        # shortcut: rg failed where it ran from above the folders; here its own reading of the ignore files above a
        # folder counts, see rg_ways(). Search each folder from above on its own if that hides or shows too much.
        errors.clear()  # they are of the runs that these replace, which say their own
        listed = []
        apart = nested_repositories(folders, None)  # their own rules, which a run from above does not read
        for outside in False, True:  # in no repository a .gitignore counts too
            group = [folder for folder in (*folders, *apart) if (repository(folder) is None) == outside]
            flags = since_12("--no-require-git") if outside else ()
            for batch in batches(group, PATHS_ROOM):
                command = ["--no-config", "--null", "--hidden", "-g", "!.git", *flags, *listing, "--", *batch]
                try:
                    runs = bounded(command)
                except (OSError, MemoryError) as e:
                    errors.append(OwnLine(f"cannot run rg: {getattr(e, 'strerror', None) or type(e).__name__}"))
                    continue
                for one in runs:
                    listed += [os.fsdecode(file) for file in run(one).split(b"\0") if file]
    files: dict[str, str] = {}  # real path -> as it is shown
    for file in [path for path in paths if os.path.isfile(path)] + sorted(map(os.path.normpath, listed)):
        files.setdefault(os.path.realpath(file), not_stdin(file))
    files = {real: file for real, file in files.items() if not passed_over(file)}  # a named one too
    room = WINDOWS_LINE - len(pattern) if os.name == "nt" else BATCH
    if engine:
        until = time.monotonic() + pcre2_seconds() - CALL.pcre2_spent
        records = pcre2_records(pattern, list(files.values()), room, errors, until, whole=whole)
        named = {not_stdin(path) for path in paths if os.path.isfile(path)}
        found: list = not_binary(records, named, until)
        del records
        for i, record in enumerate(found):  # in place: a second list would double the memory
            found[i] = record[:3]
    else:
        found = []
        for batch in batches(list(files.values()), room):
            out = run(["--no-config", "--json", "--text", *search, "--", *batch])
            found.extend(record[:3] for record in match_records(out, whole))
    found.sort()
    return found, errors


# A hit: path, line number, text, where its line starts in the file, and whether that ends in CRLF.
Match = tuple[str, int, str, int, bool]
# The bytes that rg reads of a file at a time.
RG_BUFFER = 65_536


def not_binary(records: list[Match], named: set[str], until: float) -> list[Match]:
    """`records` of `rg --json` without those of a file with a NUL byte that the normal search passes over: one that
    is not `named` and has no hit before the read in which rg meets the NUL. At the time.monotonic() `until` the
    files not read yet are kept.
    """
    # shortcut: rg's reads shift a little from 64 KiB steps, so a file with its first hit and its NUL near the end of
    # one can differ from the normal search; take the list of files from that search if this shows up.
    firsts: dict[str, int] = {}  # file -> where its first hit is
    for path, _, _, offset, _ in records:
        firsts[path] = min(offset, firsts.get(path, offset))

    def has_early_nul(path: str, left: int) -> bool:
        with contextlib.suppress(OSError, MemoryError), open(path, "rb") as f:
            for part in searched_parts(f, RG_BUFFER):
                if b"\0" in part:
                    return True
                left -= len(part)
                if left <= 0 or time.monotonic() >= until:
                    break
        return False

    binary = {
        path
        for path, first in firsts.items()
        if path not in named and has_early_nul(path, (first // RG_BUFFER + 1) * RG_BUFFER)
    }
    return [record for record in records if record[0] not in binary]


def match_records(out: bytes, whole: bool) -> Iterator[Match]:
    """Each match in the output of `rg --json`, one at a time, so that no record of it is kept; a long line is cut
    around its first match, unless `whole`.
    """
    paths: dict[bytes, str] = {}  # one str for all hits of a file
    for line in io.BytesIO(out):
        try:
            record = json.loads(line)
        except ValueError:  # the last line of an rg that was killed, which its caller says
            continue
        if record["type"] != "match":
            continue
        data = record["data"]
        raw = json_bytes(data["lines"])
        name = json_bytes(data["path"])
        path = paths.get(name) or paths.setdefault(name, os.fsdecode(name))
        text = raw.decode(errors="surrogateescape").rstrip("\r\n")
        if "\0" in text:
            text = "[binary line]"
        elif not whole and len(text) > CUT:
            match = (data["submatches"] or [{"start": 0, "end": 0}])[0]  # its offsets count bytes
            begin, end = (len(raw[: match[at]].decode(errors="surrogateescape")) for at in ("start", "end"))
            text = cut_around(text, begin, end)
        yield path, data["line_number"], text, data["absolute_offset"], raw.endswith(b"\r\n")


# The seconds that all the PCRE2 searches of a call may take. Its match limit holds for each place in a line that a
# match is tried at, so that a pattern which backtracks a lot can take minutes without ever reaching it.
PCRE2_S = 10.0


def pcre2_seconds() -> float:
    """PCRE2_S, or a quarter of the time readdef-mcp gives a call when that is less."""
    try:
        call = float(os.environ.get("READDEF_TIMEOUT_S", ""))
    except ValueError:
        return PCRE2_S
    return min(PCRE2_S, call / 4) if call > 0 else PCRE2_S


# *, +, ? or {1}, also with spaces in the braces and without a first number, which PCRE2 takes.
QUANTIFIER = r"(?:[*+?]|\{[ \t]*(?:\d+[ \t]*(?:,[ \t]*\d*[ \t]*)?|,[ \t]*\d+[ \t]*)\})"
# What PCRE2 reads as nothing, so that it may stand between a quantifier and the + after it.
COMMENT = r"\(\?#[^)]*\)"
NOTHING = COMMENT + r"|\\Q\\E|\\E"
# A class, with what stands in it, and the other parts of a pattern that pcre2_reading() tells apart. A class that is
# not closed goes to the end, so that it is read once. A `code` is an escape with its braces or digits, or a literal
# line break: with a class, what may name a line break.
PART = lazy(
    r"(?P<verbatim>\\Q.*?(?:\\E|\Z))|(?P<set>\[\^?\]?(?:\\.|\[:\^?[a-z]+:\]|[^\\\]])*(?:\]|\\?\Z))"
    r"|(?P<bound>\\[<>]|\\[bB]\{)|(?P<possessive>"
    + QUANTIFIER
    + r"(?:"
    + NOTHING
    + r")*\+)|(?P<comment>"
    + COMMENT
    + r")"
    r"|(?P<back>\\k[<{']|\\g[-+{<'0-9]|\(\?P=)"
    r"|(?P<code>\\(?:[xoN]\{[^}]*\}|x[0-9A-Fa-f]{0,2}|c.|0[0-7]{0,2}|[1-9][0-9]*|[a-zA-Z])|\\?\n)|\\."
    r"|(?P<not>\(\?<?!|\(\*(?:nl[ab]|negative_look(?:ahead|behind)):)"
    r"|(?P<look>\(\?<?[=*]|\(\*(?:n?a?pl[ab]|(?:non_atomic_)?positive_look(?:ahead|behind)):)"
    r"|(?P<open>\()|(?P<close>\))",
    re.DOTALL,
)
# The characters of each POSIX class for rg's own engine, as first and last code of each run.
POSIX = {
    "alnum": ((48, 57), (65, 90), (97, 122)),
    "alpha": ((65, 90), (97, 122)),
    "ascii": ((0, 127),),
    "blank": ((9, 9), (32, 32)),
    "cntrl": ((0, 31), (127, 127)),
    "digit": ((48, 57),),
    "graph": ((33, 126),),
    "lower": ((97, 122),),
    "print": ((32, 126),),
    "punct": ((33, 47), (58, 64), (91, 96), (123, 126)),
    "space": ((9, 13), (32, 32)),
    "upper": ((65, 90),),
    "word": ((48, 57), (65, 90), (95, 95), (97, 122)),
    "xdigit": ((48, 57), (65, 70), (97, 102)),
}


def ascii_classes(pattern: str) -> str:
    """`pattern` with each [:name:] in a class written as its ranges: PCRE2 puts characters outside ASCII in some."""

    def ranges(m: re.Match) -> str:
        if not m[2] or m[2] not in POSIX:  # an escape, or a name that PCRE2 refuses
            return m[0]
        runs = POSIX[m[2]]
        if m[1]:
            ends = [-1, *(code for run in runs for code in run), 0x110000]
            runs = [(a + 1, b - 1) for a, b in zip(ends[::2], ends[1::2], strict=True) if a + 1 < b]
        return "".join(f"\\x{{{a:x}}}-\\x{{{b:x}}}" for a, b in runs)

    def in_class(part: re.Match) -> str:
        return re.sub(r"\\.|\[:(\^?)([a-z]+):\]", ranges, part[0]) if part.lastgroup == "set" else part[0]

    return PART.sub(in_class, pattern)


def may_spell_break(part: str) -> bool:
    """Whether the class `part` can hold only line breaks: one without an escape, a [:name:] or a line break in it
    holds none, and a negated one names none.
    """
    return not part.startswith("[^") and re.search(r"\\|\n|\[:", part) is not None


def line_break_only(part: str, end: str = "\n") -> bool:
    r"""Whether PCRE2 reads `part`, an escape or a class, as matching `end` and no other character but a line break.
    With `end` "\n", in a line searched on its own such a part matches nothing; `\v` and `\R` are refused too: they
    name line breaks.
    """
    if part in ("\\v", "\\R"):
        return True
    part = part.replace("\\\n", "\\n").replace("\n", "\\n")  # rg would take a literal one as two patterns

    def matches(text: bytes, pattern: str, *flags: str) -> bool:
        command = [program("rg"), "--no-config", "--text", "--encoding", "none", "-P", "--quiet", *flags]
        try:
            done = subprocess.run([*command, "-e", pattern, "--", "-"], input=text, capture_output=True, check=False)
        except (OSError, MemoryError):
            return False
        return done.returncode == 0

    if not matches(end.encode(), rf"\A(?:{part})\z", "--multiline"):
        return False
    # Every other character, with no line break between them: first the few that most parts match, as all take longer.
    first = [code for code in range(127) if code not in (10, ord(end))]
    for codes in (first, itertools.chain(range(127, 0xD800), range(0xE000, 0x110000))):
        if matches("".join(map(chr, codes)).encode(), part, "--multiline"):
            return False
    return True


def pcre2_records(
    pattern: str, files: list[str], room: int, errors: list[str], until: float, *, whole: bool = False
) -> list[Match]:
    """match_records() of `rg -P` over `files`, in batches of `room` characters. `errors` gets what rg says, and one
    line on the files that were not searched: PCRE2 gave up on them, or the time ran out.

    With --crlf a line that ends in LF keeps it, without --crlf one that ends in CRLF keeps its CR, and both change
    what a look-ahead sees. So the files with CRLF lines are searched both ways, and each line is taken from the search
    that fits its end. With a part that matches only CR or LF, a CRLF line is also taken from the search without
    --crlf, as its CR is all that such a part can match.
    """
    pattern = ascii_classes(pattern)
    ends_crlf: set[str] = set()
    for batch in batches(files, room):  # what cannot be read is said by the search below
        command = [program("rg"), "--no-config", "--text", "--files-with-matches", "--null", "-e", r"\r$", "--", *batch]
        try:
            left = max(until - time.monotonic(), 0.001)
            out = subprocess.run(
                command, stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=left
            ).stdout
        except subprocess.TimeoutExpired as e:  # the searches below say that the time ran out
            out = e.stdout or b""
        except (OSError, MemoryError):
            continue
        ends_crlf.update(map(os.fsdecode, out.split(b"\0")))
    of_cr = "\r" in pattern
    if ends_crlf and not of_cr:
        parts = dict.fromkeys(  # each once: every one is asked of rg
            part[0]
            for part in PART.finditer(pattern)
            if part.lastgroup == "code" or (part.lastgroup == "set" and may_spell_break(part[0]))
        )
        # Without time for all of them there is none for the searches either, which say so.
        of_cr = any(time.monotonic() < until and line_break_only(part, "\r") for part in parts)
    late = f"the {pcre2_seconds():g} s for the PCRE2 searches of a call ran out"
    unsearched: dict[str, str] = {}  # file -> why, of the pass that runs
    missed: dict[str, str] = {}  # the same, of the passes that ran
    said: dict[str, None] = {}  # rg's other errors, each once
    own: dict[OwnLine, None] = {}  # the same of readdef's own, which a line of rg must not stand for
    records: list[Match] = []
    taken: dict[str, set[int]] = {}  # the numbers of the lines of each file in `records`

    def run(command: list[str], share: float = 1.0) -> tuple[bytes, int | None]:
        """The output of rg, which gets `share` of the time left, and its status, None when that time ran out."""
        left = (until - time.monotonic()) * share
        if left <= 0:
            return b"", None
        try:
            r = subprocess.run(
                [program("rg"), *command], stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=left
            )
        except subprocess.TimeoutExpired as e:
            out, err, status = e.stdout or b"", e.stderr or b"", None
        except (OSError, MemoryError) as e:
            own[OwnLine(f"cannot run rg: {getattr(e, 'strerror', None) or type(e).__name__}")] = None
            return b"", 0
        else:
            out, err, status = r.stdout, r.stderr, r.returncode
        if status in (None, 2):  # else there are only warnings, about ignore files
            said.update(dict.fromkeys(rg_said(err)))
        if status not in (None, 0, 1, 2):  # a signal or a crash
            own[OwnLine(f"rg ended with status {status}")] = None
        return out, status

    for crlf in False, True:
        # --line-buffered: what a stopped rg has found is written.
        flags = ["--no-config", "--text", "--case-sensitive", "--line-buffered", "-P", *(["--crlf"] if crlf else [])]
        # First a count of each file, zero too, which says which files were searched when the time runs out. It gets
        # half of the time left, so that the hits of the files counted are still read.
        # shortcut: rg before 12 lists no zeros, so that then the count of files not searched is too high.
        count = [*flags, "--count", "--with-filename", "--null", *since_12("--include-zero"), "-e", pattern, "--"]
        wanted = [file for file in files if not crlf or file in ends_crlf]
        for batch in batches(wanted, room):
            out, status = run([*count, *batch], 0.5)
            counts = {os.fsdecode(m[1]): int(m[2]) for m in re.finditer(rb"([^\0]*)\0(\d+)\r?\n", out)}
            if status is None:
                for file in batch:
                    if file not in counts:
                        unsearched.setdefault(file, late)
            hit = [file for file in batch if counts.get(file)]
            # A file without a count may have hits before where its search stopped: the time ran out, PCRE2 gave up on
            # it, or it cannot be read. One thread writes each hit as it is found.
            uncounted = [file for file in batch if file not in counts] if status in (None, 2) else []
            for searched, options, share in ((hit, [], 1.0), (uncounted, ["--threads", "1"], 0.5)):
                if not searched:
                    continue
                out, status = run([*flags, *options, "--json", "-e", pattern, "--", *searched], share)
                for record in match_records(out, whole):
                    path, number, _, _, ends = record
                    if (ends == crlf or (of_cr and not crlf)) and number not in taken.setdefault(path, set()):
                        taken[path].add(number)
                        records.append(record)
                if status is None:
                    for file in searched:
                        unsearched.setdefault(file, late)
        # A file that ran out of time in the LF pass still gets the CRLF one: its hits differ.
        for file, why in unsearched.items():
            missed.setdefault(file, why)
        unsearched.clear()
    errors += own
    errors += said
    if missed:
        named = several([said_path(file) for file in sorted(missed)])
        errors.append(f"{named} ({'; '.join(dict.fromkeys(missed.values()))})")
    return records


def counted_files(counts: dict[str, int], room: int) -> str:
    """`path (count)` for each of `counts`, in `room` characters: else its folders with their counts, or when the
    files are all in one folder, as many as fit and the number of the others.
    """
    listed = [f"{one_line_name(rev_display(path))} ({count})" for path, count in counts.items()]
    if len(said := ", ".join(listed)) <= room:
        return said
    folders: Counter = Counter()
    for path, count in counts.items():
        folders[one_line_name(os.path.dirname(rev_display(path)) or ".")] += count
    # A summary that is mostly the searched folder itself gives the next call nothing: then files are named.
    searched = {".", *(prefix.rstrip("/") for prefix, _ in CALL.named_folders.values())}
    most = max(folders, key=folders.__getitem__)
    if not (most in searched and folders[most] * 2 > sum(folders.values())):
        said = folder_counts(folders, room, apart=True)
        if said:
            return said
    taken = 1
    size = len(listed[0])
    while taken < len(listed) and size + len(listed[taken]) + 2 <= room:
        size += len(listed[taken]) + 2
        taken += 1
    return f"{', '.join(listed[:taken])} and {len(listed) - taken} more files"


same_build("4d157cd6681ee167")
