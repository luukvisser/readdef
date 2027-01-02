"""--callers, the lines that use a name; it prints no whole definition."""

import contextlib
import functools
import io
import os
import re
import sys

from readdef_args import USAGE, asked_lines, call_args
from readdef_astgrep import one_spelling, report_unsearched
from readdef_defs import innermost_defs, places
from readdef_files import (
    CUT,
    OwnLine,
    cut_around,
    name_paths,
    rg_lines,
    set_apart,
    unsearched_line,
)
from readdef_find import chosen_files, find, scripts_under, search
from readdef_limit import MAX_CHARS, max_chars
from readdef_lookup import not_found_hints
from readdef_missing import files_outside, missing_path, search_area, search_nearby, within_bytes
from readdef_pattern import hits_in_lines, present, print_hit, print_only
from readdef_rules import PLUGINS, call_rules
from readdef_source import WALKED, blanked, has_definitions, language_of, languages_of, script_suffix
from readdef_state import CALL, BadUse, rev_display, say_once
from readdef_text import (
    lazy,
    normalized,
    not_stdin,
    on_one_line,
    one_line_name,
    read_lines,
    same_build,
    slashed,
)


def call_hits(matches: list[dict]) -> tuple[list[tuple[str, int, str]], set[str]]:
    """The (path, line, text) of each call in `matches`, sorted, one per line of a file, a long line cut around the
    name of its first call, and the names that were called. A call of several lines counts on its first line; two calls
    on one line give one hit, as one line of ripgrep output would.
    """
    spots: dict[tuple[str, int], tuple[int, int]] = {}  # (path, line) -> columns of what a long line is cut around
    called: set[str] = set()
    for m in matches:
        # $N is the callee's name node; a Java constructor's type is one node, also qualified, so its last part counts.
        if node := m.get("metaVariables", {}).get("single", {}).get("N"):
            called.add(node["text"].rsplit(".", 1)[-1].removeprefix("r#"))
        path, number = m["file"], m["range"]["start"]["line"] + 1
        # The name, or where it is on a later line of the call, the call from its start.
        at = node["range"] if node and node["range"]["start"]["line"] == number - 1 else m["range"]
        start = at["start"]["column"]
        spot = start, at["end"]["column"] if at["end"]["line"] == number - 1 else start + CUT
        spots[path, number] = min(spot, spots.get((path, number), spot))
    lines: dict[str, list[str] | None] = {}
    hits: list[tuple[str, int, str]] = []
    for (path, number), spot in sorted(spots.items()):
        if path not in lines:
            try:
                lines[path] = read_lines(path)
            except OSError:
                lines[path] = None
        source = lines[path]
        text = source[number - 1].removesuffix("\r") if source and number <= len(source) else ""
        hits.append((path, number, "[binary line]" if "\0" in text else cut_around(text, *spot)))
    return hits, called


# The start of a line that only imports or re-exports names: a reference is shown by another line when there is one.
# shortcut: a later line of an import over several lines is not told apart; follow the brackets if that is met.
IMPORT = lazy(r"\s*(?:from\s[^=]*\bimport\b|import\b|export\s*(?:type\s*)?[{*]|(?:pub\s+)?use\s|#\s*include\b)")


# The most lines that are listed for a name that is referred to but never called.
REFERENCES = 10


def word_spot(match: dict) -> tuple[str, int, int]:
    """The file as it is on disk, the line and the column where the last word of a match's name node stands: past a
    qualifier and past the `r#` of a Rust raw identifier.
    """
    node = match["metaVariables"]["single"]["N"]
    start = node["range"]["start"]  # the matches of a #define give no end of the name
    word = node["text"].rsplit(".", 1)[-1].removeprefix("r#")
    return os.path.realpath(match["file"]), start["line"] + 1, start["column"] + len(node["text"]) - len(word)


def references(
    names: list[str],
    paths: list[str],
    files: dict,
    called_at: set[tuple[str, int, int]] | frozenset = frozenset(),
    listed: set[tuple[str, int]] | frozenset = frozenset(),
) -> tuple[dict[str, list[tuple[str, int, str]]], dict[str, str]]:
    """For each of `names`, the lines under `paths` (in the lines of `files`, as of asked_lines()) that have it as a
    word in code, other than as a definition's own name or at a place of `called_at` (real path, line, column), and
    not the lines of `listed` (real path, line); the lines that only import it last. Then name -> where its first
    definition is, in a file that has such a line.
    """
    # Whole lines: each name's note cuts them around its own reference.
    hits, errors = rg_lines(rf"(?:^|[^\w$])(?:{'|'.join(map(re.escape, names))})(?:[^\w$]|$)", paths, whole=True)
    for error in errors:  # what cannot be read has its line from the search; this is an rg that did not finish
        if isinstance(error, OwnLine):
            say_once(unsearched_line(error))
    words = {name: re.compile(rf"(?<![\w$]){re.escape(name)}(?![\w$])") for name in names}
    real = functools.cache(os.path.realpath)
    scanned: dict[str, list[str]] = {}  # file -> its lines without comments and literals, see blanked()

    def code_of(path: str) -> list[str]:
        if path not in scanned:
            try:
                scanned[path] = blanked(path)[1] if language_of(path) else []
            except (OSError, MemoryError):
                scanned[path] = []
        return scanned[path]

    candidates: list[tuple[str, tuple[str, int, str], list[re.Match]]] = []  # name, its line, where it stands there
    for path, number, text in hits:
        if (real(path), number) in listed or number > len(code := code_of(path)):
            continue
        for name, word in words.items():
            spots = [m for m in word.finditer(code[number - 1]) if (real(path), number, m.start()) not in called_at]
            if spots:
                candidates.append((name, (path, number, text), spots))
    # Only the files with a candidate line are parsed for definitions: no file is no file to search.
    found = find(names, list(dict.fromkeys(line[0] for _, line, _ in candidates))) if candidates else None
    matches = found[0] + found[3] if found else []
    matches = [m for m in matches if "N" in m.get("metaVariables", {}).get("single", {})]
    name_at = {word_spot(m) for m in matches}  # where a definition's own name stands
    defined: dict[str, str] = {}  # name -> where its first definition is
    for (path, name), spots in sorted(places(matches).items()):
        defined.setdefault(name, f"{rev_display(not_stdin(normalized(path)))}:{spots[0][0]}")
    asked = set(hits_in_lines([line for _, line, _ in candidates], files)[0]) if files else None
    entries: dict[str, list] = {}  # name -> (whether the line only imports, whether its file is set apart, the line)
    for name, (path, number, text), spots in candidates:
        ref = next((m for m in spots if (real(path), number, m.start()) not in name_at), None)
        if ref is None or (asked is not None and (path, number, text) not in asked):
            continue
        line = path, number, cut_around(text, *ref.span())
        entries.setdefault(name, []).append((IMPORT.match(text) is not None, set_apart(path), line))
    refs = {}
    for name in names:
        if name in entries:
            entries[name].sort(key=lambda entry: entry[:2])  # stable: by file and line within each
            refs[name] = [line for _, _, line in entries[name]]
    return refs, defined


def why_no_call(
    names: list[str],
    paths: list[str],
    files: dict,
    only: dict[str, tuple],
    refs: dict[str, list[tuple[str, int, str]]],
) -> dict[str, str]:
    """For each of `names` without a call under `paths` (in the lines of `files`, as of asked_lines()), why, where
    that can be said: that lines refer to it without calling it, as one that passes a callback does, and `refs` gets
    them, as references() gives them; or else where it is defined. A name with neither gets the near names of a name
    lookup, when there are any, and `only` what not_found_hints() gives it.
    """
    referred, defined = references(names, paths, files)
    refs.update(referred)
    said = {}
    for name in names:
        if name in refs:
            # A call that the rules do not read, as in the body of a Rust macro, is still a call to the eye.
            written = re.search(rf"(?<![\w$]){re.escape(name)}\s*\(", refs[name][0][2]) is not None
            # A plug-in without [calls]: none of its calls is read.
            unread = any((p := PLUGINS.get(language_of(ref[0]))) and not p.calls for ref in refs[name])
            said[name] = "written only where calls are not read" if written or unread else "referenced without a call"
        elif name in defined:
            said[name] = f"defined at {defined[name]}, not called or referenced in the searched files"
    other = [name for name in names if name not in said]
    return {**(not_found_hints(other, paths, only) if other else {}), **said}


def callers(argv: list[str], *, lines: bool = False) -> int:
    """`readdef --callers NAME[,NAME...] [PATH...]` (experimental): print the function or method around each
    call whose callee's last name is one of NAME, whole or in part, and a call in no function as path:line:text.
    With `lines`, `readdef --call-lines NAME[,NAME...] [PATH...]` prints one line per call instead, and nothing
    around them: path:line: name: text, with the name of the innermost function or method that holds the call, or
    the bare path:line:text when no function holds it. Exit 0 when every NAME has a call, 1 when one has none, 2
    on bad use or a search that failed.
    """
    if argv[:1] in (["-h"], ["--help"]):
        print(USAGE)
        return 0
    mode = "--call-lines" if lines else "--callers"
    try:
        names, rest = call_args(argv, mode)
        paths, files = asked_lines(rest or ["."])
    except BadUse as e:
        print(e)
        return 2
    gone = missing_path(paths)
    paths = [path for path in paths if path not in gone]
    whole = {os.path.realpath(path) for path in paths if os.path.isfile(path)}
    files = {file: asked for file, asked in files.items() if file not in whole}
    paths += [path for path, _, _ in files.values()]
    if not paths:  # not for the FILE of a FILE:A-B, which asks for lines of that file alone
        paths = search_nearby([path for path in gone if path in rest], gone)
    name_paths(paths)
    for line in list(gone.values())[: None if paths else 1]:
        print(line)
    if not paths:
        return 2
    folders = [path for path in paths if os.path.isdir(path)]
    candidates, said = chosen_files(names, folders)
    if candidates is None:
        targets = paths + scripts_under(folders, names)
    else:
        targets = [path for path in paths if os.path.isfile(path)] + candidates
    languages = None if folders else languages_of(targets)
    searched = search(targets, call_rules(names, languages=languages), names, noun="call")
    if searched is None:
        return 2
    matches, stderr, lost, cleaned, cut = searched
    # Only the matches of the call rules count: a #define that the second read of C and C++ reports is no call.
    matches = [m for m in matches + cleaned if m.get("ruleId", "").endswith("-call")]
    found = {m["file"] for m in matches}  # spelled as in ast-grep's status lines
    one_spelling(matches, paths)
    unwalked = [
        path for path in candidates or [] if os.path.splitext(path)[1][1:] not in WALKED and not script_suffix(path)
    ]
    failed = cut or said or bool(report_unsearched(stderr, paths, found, unwalked, lost))
    hits, called = call_hits(matches)
    hits.sort(key=lambda hit: set_apart(hit[0]))  # stable: by file and line within each
    hits, elsewhere = hits_in_lines(hits, files) if files else (hits, [])
    for line in elsewhere:
        print(line)
    missing = [name for name in names if name not in called]
    only: dict[str, tuple] = {}
    refs: dict[str, list[tuple[str, int, str]]] = {}
    said = why_no_call(missing, paths, files, only, refs) if missing else {}

    def no_call(name: str) -> None:
        folder = f"; {name} is also a folder: to search in it write ./{name}" if os.path.isdir(name) else ""
        why = f"; {said[name]}" if name in said else ""
        print(on_one_line(f"readdef: no call found: {name}{folder}{why}") + (":" if name in refs else ""))

    for name in missing:
        if name not in refs:
            no_call(name)
            if name in only:
                print_only(only[name])
    if lines:
        # One line per call, with the name of the innermost function or method that holds it, as --callers chooses
        # it; a call in no function, at module or class level or in a field initializer, keeps the bare
        # path:line:text.
        enclosing = innermost_defs(hits) if hits else None
        if hits and enclosing is None:  # as present() answers when the search for functions fails
            return 2
        defs, _, more, _ = enclosing or ({}, set(), False, {})
        failed |= more
        for path, number, text in hits:
            d = defs.get((path, number))
            print_hit(path, number, text, f"{path}:", d.name if d else "")
    elif hits:
        CALL.hits_left = 0  # the names before --callers may have left hits out of their own list
        failed |= present(hits, failed, sections=False, statements=False) == 2
    # The other lines that have a called NAME. They are not searched when the call list is cut, by the size limit or
    # with hits left out: the caller has to narrow the search then.
    cut_list = sys.stdout.tell() >= (max_chars() or MAX_CHARS) or (not lines and bool(CALL.hits_left))
    if called and not cut_list:
        refs |= other_lines([n for n in names if n in called], paths, files, matches, hits)
    outside = io.StringIO()  # printed last, but its size is needed before the other lines take the room that is left
    if rest:
        with contextlib.redirect_stdout(outside):
            outside_calls(names, paths)
    if refs:  # after the calls, so that no call line reads as one of these
        shown = [
            hit
            for name, listed in refs.items()
            if name in missing or len(listed) <= REFERENCES
            for hit in listed[:REFERENCES]
        ]
        enclosing = innermost_defs(shown) if shown else ({}, set(), False, {})  # no file is no file to search
        defs, _, more, _ = enclosing or ({}, set(), True, {})
        failed |= more
        for name, listed in refs.items():
            if name in missing:
                no_call(name)
            else:
                count = f"{len(listed)} line{'s' if len(listed) != 1 else ''}"
                said_of = on_one_line(f"readdef: {count} with {name} not listed as calls, imports included")
                # These lines were not asked for, so they take only room that is left: over the limit, calls would be
                # cut to keep them. 500 characters stay free, or what the lines of outside_calls() take where more.
                left = (max_chars() or MAX_CHARS) - sys.stdout.tell() - max(500, len(outside.getvalue()))
                size = len(said_of) + sum(
                    len(path) + len(text) + len(d.name if (d := defs.get((path, number))) else "") + 16
                    for path, number, text in listed[:REFERENCES]
                )
                if len(listed) > REFERENCES or size > left:
                    summary = f"{said_of}, such as {one_line_name(listed[0][0])}:{listed[0][1]}"
                    if len(summary) < left:
                        print(summary)
                    continue
                print(f"{said_of}:")
            for path, number, text in listed[:REFERENCES]:
                d = defs.get((path, number))
                print_hit(path, number, text, f"{path}:", d.name if d else "")
            if len(listed) > REFERENCES:
                print(on_one_line(f"readdef: {len(listed) - REFERENCES} more references to {name} not printed"))
    sys.stdout.write(outside.getvalue())
    # Without a hit every NAME is missing, so the exit code is 1 then, as for a name that is not found.
    return 2 if failed else 1 if missing else 0


def other_lines(
    names: list[str], paths: list[str], files: dict, matches: list[dict], hits: list[tuple[str, int, str]]
) -> dict[str, list[tuple[str, int, str]]]:
    """For each of `names`, the lines that references() gives and that are not among the call `hits`. A call of
    several lines is listed by its first one, so the callee name of each of the call `matches` is no reference.
    """
    called_at = {word_spot(m) for m in matches if "N" in m.get("metaVariables", {}).get("single", {})}
    listed = {(os.path.realpath(path), number) for path, number, _ in hits}
    return references(names, paths, files, called_at, listed)[0]


def outside_calls(names: list[str], paths: list[str]) -> None:
    """Say when a called name has calls outside the given paths: the search was scoped to them, and a scoped list
    is not all the calls there are. The rest of the working folder or its repository is searched for the names as
    words, and the call rules run on those files only, under the same byte bound as a name lookup's elsewhere
    search; what is found is counted, not printed, and its warnings are not this call's output.
    """
    try:
        here = os.getcwd()
    except OSError:
        return
    area = search_area(here)
    if area is None:
        return
    outside, unlisted, unread = files_outside(names, [area], [*paths, *CALL.rev_working])
    outside, left = within_bytes(outside, has_definitions)
    why = unlisted or left
    found = None
    per_name: dict[str, set[str]] = {}
    if outside:
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            found = search(outside, call_rules(names), names, noun="call")
        if found is None:
            sys.stdout.write(said.getvalue())  # what ast-grep said
            why = "the search failed"
    matches, _, _, cleaned, _ = found or ([], "", set(), [], False)
    for m in matches + cleaned:
        if not m.get("ruleId", "").endswith("-call"):
            continue
        node = m.get("metaVariables", {}).get("single", {}).get("N")
        if node:
            per_name.setdefault(node["text"].rsplit(".", 1)[-1].removeprefix("r#"), set()).add(m["file"])
    for name in names:
        files = per_name.get(name)
        if files:
            print(
                on_one_line(
                    f"readdef: {name} has calls outside the given paths, in {len(files)}"
                    f" file{'s' if len(files) != 1 else ''}, such as"
                    f" {one_line_name(slashed(os.path.relpath(sorted(files)[0], here)))} (not printed)"
                )
            )
    why = "; ".join(filter(None, (why, unread)))
    if why and any(name not in per_name for name in names):
        print(on_one_line(f"readdef: calls outside the paths not searched: {why}"))


same_build("4d157cd6681ee167")
