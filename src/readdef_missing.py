"""What to say and where to look when a path or a name is not there; it prints no definition."""

import contextlib
import functools
import io
import os
import re
import subprocess
import time
from collections.abc import Callable, Container

from readdef_args import NAME_WORDS, RAW_PREFIX, diff_range, file_part, pattern_words, valid_name
from readdef_astgrep import (
    OS_ERROR,
    ScanError,
    no_config,
    one_spelling,
    report_unsearched,
    room_for,
    scan,
    status_lines,
)
from readdef_defs import definitions
from readdef_files import (
    ELSEWHERE_BYTES,
    PATHS_ROOM,
    below_folders,
    bounded,
    by_end,
    cut_around,
    expand_glob,
    file_list,
    holding_folders,
    since_12,
    with_names,
)
from readdef_find import IDENT, may_define, search
from readdef_git import repository
from readdef_limit import note_of
from readdef_revs import split_rev_path
from readdef_rules import rules
from readdef_source import (
    WALKED,
    has_definitions,
    holds_unread_code,
    language_of,
    languages_of,
    looks_like_path,
    script_suffix,
)
from readdef_state import CALL
from readdef_text import (
    as_argument,
    bare,
    batches,
    cannot_reach,
    has_glob,
    hidden,
    is_gone,
    lazy,
    line_spans,
    normalized,
    not_stdin,
    on_one_line,
    one_line_name,
    program,
    quoted,
    said_path,
    same_build,
    shown,
    slashed,
)

# The words of a name: setTypeAdd and set_type_add both hold set, type and add.
WORDS = lazy(r"[A-Z]+(?![a-z])|[A-Z][a-z0-9]*|[a-z0-9]+")
# A defined name that only shares words with the one asked for is suggested when they weigh this much: see
# ranked_by_words().
MIN_SCORE = 2.0


# The most that is read to say something about a name that is not found.
HINT_BYTES = 40_000_000
# The longest name, without `_`, that near_pattern() writes the close forms of: they grow with the square of the
# length, and past this they are more than Linux takes in one argument of a program.
NEAR_KEY = 200


# The searches outside the given paths are only hints, and read the whole working folder or repository: a file above
# ELSEWHERE_BYTES is not parsed, and ripgrep is stopped after this many seconds. Either leaves a line that says so.
OUTSIDE_SECONDS = 2


# Of a name that is not found, at most this many lines that hold it in files that are not parsed.
MATCHES = 5


# Of more distinct words than this that share a word with a name, none is suggested.
# shortcut: in such a tree only names close in spelling are found.
WORD_POOL = 200_000


def words_of(name: str) -> set[str]:
    return {word.lower() for word in WORDS.findall(name)}


def near_pattern(name: str) -> str:
    """A ripgrep pattern, for whole words, for `name` and those that difflib may find close to it; in any case."""
    key = bare(name)
    # The forms below grow with the square of the length: for a longer name, only the name itself.
    if len(key) > NEAR_KEY:
        return re.escape(name)
    chars = [re.escape(c) for c in key]
    # Two neighbours swapped: difflib keeps them close, and the forms below miss some of these.
    swapped = ["_?".join([*chars[:i], chars[i + 1], chars[i], *chars[i + 2 :]]) for i in range(len(chars) - 1)]
    if len(key) < 6:  # parts of it would match half the code: one character more, less or different, at most
        forms = [chars]
        if len(key) > 2:
            forms += [[*chars[:i], r"\w?", *chars[i + 1 :]] for i in range(len(chars))]
            forms += [[*chars[:i], r"\w", *chars[i:]] for i in range(len(chars) + 1)]
        return "|".join([re.escape(name), *("_?".join(form) for form in forms if form), *swapped])
    # A word with few typos still has one of these parts, at about the same place: difflib's candidates differ in length
    # by a quarter at most, and `_` needs room on top. Without the lengths, a part such as `nam` passes HINT_BYTES.
    count = 3 if len(key) > 8 else 2
    spread, room = len(key) // 4, len(key) // 4 + 2
    forms = [re.escape(name), *swapped]
    for i in range(count):
        first, last = len(key) * i // count, len(key) * (i + 1) // count
        before, after = (rf"[\w$]{{{max(0, n - spread)},{n + spread + room}}}" for n in (first, len(key) - last))
        forms.append(before + "_?".join(chars[first:last]) + after)
    return "|".join(forms)


def rg_words(names: list[str], paths: list[str]) -> dict[str, set[tuple[str, int]]]:
    """word -> (file, line) of what a hint or a heading may need under `paths`: `names` and the words close to one."""
    command = ["--no-config", "--only-matching", "--line-number", "--with-filename", "--no-heading", "--null"]
    command += ["--ignore-case", "--word-regexp", "--hidden", "-g", "!.git"]
    command += since_12("--no-unicode")  # names are ASCII, and ripgrep takes a third of the time
    command += [arg for name in names for arg in ("-e", near_pattern(name))]
    named = {normalized(path): path for path in paths if os.path.isfile(path)}
    seen: dict[str, set[tuple[str, int]]] = {}

    def run(cwd: str | None, last: list[str], there: Callable[..., str | None]) -> tuple[bool, list[str]]:
        try:
            out = b"".join(
                subprocess.run(
                    [program("rg"), *one], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, check=False
                ).stdout
                for one in bounded([*command, *last], cwd)
            )
        except (OSError, MemoryError):
            return True, []
        spelling: dict[bytes, str | None] = {}
        # shortcut: what is behind HINT_BYTES of output is left out, in no fixed order; narrow the pattern if that
        # happens.
        for found in out[:HINT_BYTES].split(b"\n")[:-1]:
            raw, _, rest = found.partition(b"\0")
            line, _, word = rest.partition(b":")
            if not line.isdigit():  # a note about a binary file
                continue
            if raw not in spelling:
                path = there(slashed(os.fsdecode(raw)))
                file = None if path is None else normalized(path)
                spelling[raw] = None if file is None else named.get(file, file)
            if file := spelling[raw]:
                seen.setdefault(word.decode(errors="replace"), set()).add((file, int(line)))
        return False, []

    for batch in batches([path for path in paths if not os.path.isdir(path)], PATHS_ROOM):
        run(None, ["--", *batch], str)
    below_folders([path for path in paths if os.path.isdir(path)], run)
    return seen


def search_words(names: list[str], paths: list[str]) -> dict[str, set[str]] | None:
    """word -> files, of the words in the code under `paths` that hold a word of at least 4 characters of one of
    `names` that has two words or more. None when ripgrep's output passes HINT_BYTES: what was left out is unknown.
    """
    parts = sorted({word for name in names if len(words := words_of(name)) > 1 for word in words if len(word) > 3})
    # ripgrep searches a named file whatever its type. shortcut: a script without a suffix is not searched here.
    paths = [path for path in paths if os.path.isdir(path) or os.path.splitext(path)[1][1:] in WALKED]
    if not parts or not paths:
        return {}
    command = ["--no-config", "--only-matching", "--no-line-number", "--with-filename", "--no-heading", "--null"]
    command += ["--ignore-case", "--word-regexp", *since_12("--no-unicode"), "--hidden", "-g", "!.git"]
    command += ["--type-add", f"code:*.{{{','.join(sorted(WALKED))}}}", "--type", "code"]
    command += ["-e", rf"[\w$]*(?:{'|'.join(parts)})[\w$]*"]
    named = {normalized(path): path for path in paths}
    seen: dict[str, set[str]] = {}
    size = 0
    cut = False

    def run(cwd: str | None, last: list[str], there: Callable[..., str | None]) -> tuple[bool, list[str]]:
        nonlocal size, cut
        try:
            for one in bounded([*command, *last], cwd):
                if cut:
                    break
                with subprocess.Popen(
                    [program("rg"), *one],
                    cwd=cwd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                ) as rg:
                    try:
                        for found in rg.stdout or []:
                            size += len(found)
                            if size > HINT_BYTES or len(seen) > WORD_POOL:
                                rg.kill()
                                cut = True
                                break
                            raw, null, word = found.rstrip(b"\n").partition(b"\0")
                            # no note on a binary file
                            if null and (path := there(slashed(os.fsdecode(raw)))) is not None:
                                file = normalized(path)
                                seen.setdefault(word.decode(errors="replace"), set()).add(named.get(file, file))
                    except BaseException:  # leaving would wait for its end
                        rg.kill()
                        raise
        except (OSError, MemoryError):
            cut = True
        return cut, []

    for batch in batches([path for path in paths if not os.path.isdir(path)], PATHS_ROOM):
        run(None, ["--", *batch], str)
    below_folders([path for path in paths if os.path.isdir(path)], run)
    return None if cut else seen


def ranked_by_words(names: list[str], pool: list[str]) -> dict[str, list[str]]:
    """For each of `names`, at most 8 words of `pool` that share words with it: those with the rarest shared words
    first (idf over the pool), then the closest spelling.
    """
    import difflib  # noqa: PLC0415 - here: only a hint needs it
    import math  # noqa: PLC0415

    holds: dict[str, list[str]] = {}  # part of a word -> the words of `pool` that have it
    for word in pool:
        for part in words_of(word):
            holds.setdefault(part, []).append(word)
    ranked = {}
    for name in names:
        wanted, key = words_of(name), bare(name)
        scores: dict[str, float] = {}
        for part in sorted(wanted & holds.keys()):
            weight = math.log1p(len(pool) / len(holds[part]))
            for word in holds[part]:
                if word != name:
                    scores[word] = scores.get(word, 0) + weight
        best = sorted((word for word in scores if scores[word] >= MIN_SCORE), key=lambda word: (-scores[word], word))
        ratio = {word: difflib.SequenceMatcher(None, key, bare(word)).ratio() for word in best[:64]}  # slow: few
        ranked[name] = sorted(ratio, key=lambda word: (-scores[word], -ratio[word], word))[:8]
    return ranked


def unread_files(names: list[str], seen: dict[str, set[tuple[str, int]]], paths: list[str]) -> dict[str, str]:
    """What to say about each of `names` that is a word in files under folders of `paths` whose code is not read.

    `seen` is rg_words()'s.
    """
    said = {}
    for name in names:
        # A named file is reported as not searched already.
        files = {file for file, _ in seen.get(name, ())}
        files = sorted(file for file in files - set(paths) if holds_unread_code(file))
        if files:
            more = f" and {len(files) - 3} more" if len(files) > 3 else ""
            said[name] = f"in files of a type readdef does not read: {', '.join(map(not_stdin, files[:3]))}{more}"
    return said


def unparsed_lines(
    names: list[str],
    seen: dict[str, set[tuple[str, int]]],
    paths: list[str],
    *,
    checked: bool,
    refused: set[str],
) -> dict[str, list[str]]:
    """For each of `names`, as path:line:text, the first MATCHES lines that hold it as a word in code that is not
    parsed: files of a language that is not read, and those of `refused`, which ast-grep did not search. `seen` as
    in unread_files(). Without `checked`, whether git ignores a file in a folder is not known, so only
    files in `paths` count.
    """
    said = {}
    given = set(paths)

    @functools.cache
    def quotable(file: str) -> bool:
        """Whether lines of `file` may be printed."""
        unread = normalized(file) in refused and language_of(file)
        if not (unread or holds_unread_code(file)):
            return False
        try:
            with open(file, encoding="utf-8", errors="surrogateescape") as f:
                return not any("\0" in part for part in iter(lambda: f.read(1 << 20), ""))
        except (OSError, MemoryError):
            return False

    picked: dict[str, list[tuple[str, int]]] = {}
    for name in names:
        of_name = picked[name] = []
        for file, number in sorted(seen.get(name, ()), key=lambda at: (at[0] not in given, at)):
            if len(of_name) == MATCHES:
                break
            if file not in given and not checked:
                continue
            if quotable(file):
                of_name.append((file, number))
    wanted: dict[str, set[int]] = {}
    for file, number in (at for of_name in picked.values() for at in of_name):
        wanted.setdefault(file, set()).add(number)
    texts: dict[tuple[str, int], str] = {}
    for file, numbers in wanted.items():
        last = max(numbers)
        try:  # split on "\n" only, as ripgrep counts lines, and read no further than needed
            with open(file, encoding="utf-8", errors="surrogateescape", newline="\n") as f:
                for number, line in enumerate(f, 1):
                    if number in numbers:
                        texts[file, number] = line.removesuffix("\n")
                    if number >= last:
                        break
        except (OSError, MemoryError):
            continue
    for name in names:
        found: list[str] = []
        replaced: dict[str, list[int]] = {}
        word = re.compile(rf"(?<![\w$]){re.escape(name)}(?![\w$])")
        for file, number in picked[name]:
            if (file, number) in texts:
                text = texts[file, number].rstrip("\r")
                if shown(text) != text:
                    replaced.setdefault(not_stdin(file), []).append(number)
                m = word.search(text)
                text = cut_around(text, *(m.span() if m else (0, 0)))
                found.append(f"{not_stdin(file)}:{number}:{shown(text)}")
        if found:
            notes = [note_of(path, line_spans(numbers)).rstrip() for path, numbers in replaced.items()]
            said[name] = found + notes
    return said


def hints(
    names: list[str],
    paths: list[str],
    stderr: str,
    candidates: list[str] | None,
    seen: dict[str, set[tuple[str, int]]],
    *,
    broke: set[str],
    titles: dict[str, list[tuple]],
    firsts: dict[str, str | tuple],
    reads: list[list[dict]],
    known: Container[str] = (),
    counts: dict[str, int] | None = None,
) -> dict[str, str] | None:
    """What to say about each of `names`, which have no definition. `stderr` and `candidates` are find()'s, `seen` is
    rg_words()'s, `broke` the files that ast-grep crashed on, `titles` the headings that differ from a name in case.

    Puts the first suggestion for each name into `firsts`, a word or one of `titles`, and into `reads` the matches
    and cleaned matches that hold the definitions of the words. `counts` gets how many definitions and headings are
    suggested for each.

    Where the word occurs is left out for the names in `known`, whose definition the caller says.

    None when ast-grep fails.
    """
    named = dict.fromkeys(path for path in paths if os.path.isfile(path))  # in order, and quick to search
    # ast-grep walked the folders, and has a status line for every file that it read.
    status = re.findall(r"^sg: entity\|file\|(.*): language=", OS_ERROR.sub("", stderr), re.M)
    walked = {normalized(file) for file in status} if candidates is None else None

    @functools.cache
    def searched(file: str) -> bool:
        if file in named:
            return True
        known = os.path.splitext(file)[1][1:] in WALKED if walked is None else file in walked
        return known or bool(script_suffix(file))

    unread = unread_files(names, seen, paths)
    more = search_words(names, paths)
    held = {word: sorted((f not in named, f, n) for f, n in at if searched(f)) for word, at in seen.items()}
    held = {word: at for word, at in held.items() if at}
    said: dict[str, str] = {}
    places = {
        name: list(dict.fromkeys(quoted(f"{as_argument(file)}:{line}") for _, file, line in held.get(name, [])))[:3]
        for name in names
    }
    spelled: dict[str, list[str]] = {}  # without `_` and case -> words
    for word in sorted(held):
        spelled.setdefault(bare(word), []).append(word)
    ranked: dict[str, list[str]] = {}
    if more is not None:
        for word, files in more.items():
            if word not in held and (at := sorted((f not in named, f, 0) for f in files if searched(f))):
                held[word] = at
        ranked = ranked_by_words(names, sorted(held))
    close: dict[str, list[str]] = {}
    spelt: dict[str, None] = {}  # those close in spelling, which are searched apart from the others
    for name in names:
        key = bare(name)
        near = [word for word in spelled.get(key, []) if word != name]
        if not places[name]:  # a word that is in the code is no typo
            spread = max(1, len(key) // 4)
            alike = [other for other in spelled if abs(len(other) - len(key)) <= spread]
            import difflib  # noqa: PLC0415 - here: only a hint needs it

            near += [word for other in difflib.get_close_matches(key, alike, 8, 0.8) for word in spelled[other]]
        # The words that only share words with the name come after those close in spelling.
        near = list(dict.fromkeys(near))[:8]
        spelt.update(dict.fromkeys(near))
        close[name] = list(dict.fromkeys([*near, *ranked.get(name, [])]))[:8]
    # Only identifiers are searched as names: a word ripgrep matched across punctuation (a part of a longer
    # name, say) would make an invalid regex in rules() and fail the whole search.
    asked = [word for word in spelt if IDENT.fullmatch(word)]
    added = [
        word
        for word in dict.fromkeys(word for near in close.values() for word in near if word not in spelt)
        if IDENT.fullmatch(word)
    ]
    found: dict[str, set[tuple[str, int, int]]] = {}

    # What ast-grep has crashed on is reported already.
    def holding(words: list[str]) -> list[str]:
        return sorted({file for word in words for _, file, _ in held[word] if normalized(file) not in broke})

    if files := holding(asked):
        result = search(files, rules(asked), asked)
        if result is None:
            return None
        matches, _, lost, cleaned, _ = result
        report_unsearched("", [], set(), [], lost)  # only the crashes
        one_spelling(matches + cleaned, paths)
        found = definitions(matches, cleaned)[0]
        reads += [matches, cleaned]
    if files := holding(added):
        # What fails here is not said: a suggestion must not change the rest of the output or the exit code.
        with contextlib.redirect_stdout(io.StringIO()):
            result = search(files, rules(added), added)
        if result is not None:
            matches, _, _, cleaned, _ = result
            one_spelling(matches + cleaned, paths)
            found |= definitions(matches, cleaned)[0]
            reads[:] = [[*reads[0], *matches], [*reads[1], *cleaned]] if reads else [matches, cleaned]
    for name, near in close.items():
        words = [word for word in near if word in found]
        headed = titles.get(name, [])
        if counts is not None:
            counts[name] = len(headed) + sum(len(found[word]) for word in words)
        if headed or words:
            firsts[name] = (headed or words)[0]
        defined = [f"{quoted(title)} {quoted(as_argument(path) + ':' + str(line))}" for title, path, line in headed]
        for word in words:
            path, first, _ = min(found[word])
            defined.append(f"{quoted(word)} {quoted(as_argument(path) + ':' + str(first))}")
        found_as = []
        if defined := defined[:3]:
            found_as.append(f"near: {', '.join(defined)}")
        if places[name] and name not in known:
            found_as.append(f"the word is at {', '.join(places[name])}")
        if found_as:
            said[name] = "; ".join(found_as)
    for name, note in unread.items():
        said[name] = f"{said[name]}; {note}" if name in said else note
    states = status_lines(OS_ERROR.sub("", stderr), paths)
    refused = {normalized(path) for path, why, _ in states if why not in ("", "emptyFile")} | broke
    checked = candidates is not None
    for name, lines in unparsed_lines(names, seen, paths, checked=checked, refused=refused).items():
        said[name] = "\n".join([said.get(name, ""), *lines])
    return said


def defined_elsewhere(
    names: list[str],
    paths: list[str],
    spans_of: dict[str, set[tuple[str, int, int]]] | None = None,
    reads: list[dict] | None = None,
) -> tuple[dict[str, str], str]:
    """Where the projects of `paths` (search_area()) define each of `names`, which are not defined under `paths`,
    outside them: at most three places. With it, why that search was skipped or stopped (within_bytes()), else "".
    `spans_of` gets every definition found, when the search left nothing out, and `reads` the matches that hold them.

    Names that are no valid name (a pattern's captured names can hold parentheses) are left out: in rules() they
    would make an invalid regex and fail the search.
    """
    names = [name for name in names if valid_name(name)]
    areas = sorted({slashed(os.path.relpath(area)) for path in paths if (area := search_area(path))})
    if not names or not areas:
        return {}, ""
    files, unlisted, unread = files_outside(names, areas, paths)
    files, left = within_bytes(files, lambda file: has_definitions(file) and may_define(file, names))
    why = "; ".join(filter(None, (unlisted or left, unread)))
    if not files:
        return {}, why
    # One run of ast-grep, without the second read of C and C++, which takes longer: a .h file is read as C here.
    rule_text = rules(names, languages=languages_of(files))
    command = ["ast-grep", "scan", "--inline-rules", rule_text, "--json=compact"]
    try:
        config = no_config()
        room = room_for(config, rule_text)
        matches = scan([*command, "--no-ignore", "hidden", "--config", config, "--"], files, room)[0]
    except (ScanError, ValueError):
        return {}, "; ".join(filter(None, ("the search failed", unread)))
    one_spelling(matches, [])
    found, variables, _ = definitions(matches, [])
    if spans_of is not None and not why:  # what was skipped may hold another
        spans_of.update(found)
        if reads is not None:
            reads.extend(matches)
    said = {}
    for name, spans in found.items():
        first = sorted(spans, key=lambda span: ((name, *span) in variables, span))[:3]
        said[name] = (
            f"defined at {', '.join(f'{one_line_name(path)}:{line}' for path, line, _ in first)}"
            " (outside the given paths)"
        )
    return said, why


def say_unsearched(why: str, names: list[str], away: dict[str, str]) -> None:
    """The line for a search for definitions outside the given paths that left one of `names` without a place."""
    if why and any(name not in away for name in names):
        print(on_one_line(f"readdef: not searched outside the paths: {why}"))


def hidden_by_syntax(name: str, seen: dict[str, set[tuple[str, int]]]) -> str:
    """That a searched file that holds `name` as a word does not parse there, which may hide its definition: each file
    with an unparsed node that holds a line with the word, or is one line beside it, with the node's first line; at
    most three files. An error farther from every such line cannot have taken the definition. `seen` is
    rg_words()'s; CALL.syntax holds only the files error_spans() read for this name, so a file that was not searched
    says nothing."""
    lines_of: dict[str, set[int]] = {}
    for word, at in seen.items():
        if word.casefold() == name.casefold():
            for file, line in at:
                lines_of.setdefault(file, set()).add(line)
    hidden = []
    for file, lines in sorted(lines_of.items()):
        spans = CALL.syntax.get(os.path.realpath(file), ())
        near = next((a for line in sorted(lines) for a, b in spans if a - 1 <= line <= b + 1), None)
        if near is not None:
            hidden.append(f"{not_stdin(file)} near line {near}")
    return f"may be hidden by a syntax error in {', '.join(hidden[:3])}" if hidden else ""


def walkable(folder: str) -> bool:
    """Whether the real path `folder` may be searched as a whole for what was not asked for: it is no root folder
    and holds no home folder, whether the password entry or $HOME names it.
    """
    homes = {os.path.realpath(os.path.expanduser("~"))}
    if home := os.environ.get("HOME"):  # which expanduser() does not read on Windows
        homes.add(os.path.realpath(home))
    try:
        import pwd  # noqa: PLC0415 - POSIX only, and only here

        homes.add(os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir))
    except (ImportError, KeyError, OSError):
        pass
    return os.path.dirname(folder) != folder and not any(
        folder == home or home.startswith(folder + os.sep) for home in homes
    )


def under(path: str, bases: list[str]) -> bool:
    """Whether `path` is one of the real paths `bases` or lies in one."""
    real = os.path.realpath(path)
    return any(real == base or real.startswith(os.path.join(base, "")) for base in bases)


def search_area(path: str) -> str | None:
    """The folder that stands for the project of `path`: the git repository that holds it, else the working folder
    when the path is in it, each only when it is walkable(). None when neither is.
    """
    area = repository(path)
    if area and walkable(area):
        return area
    try:
        here = os.path.realpath(os.getcwd())
    except OSError:  # a working folder that was deleted
        return None
    return here if under(path, [here]) and walkable(here) else None


def files_outside(names: list[str], areas: list[str], paths: list[str]) -> tuple[list[str], str, str]:
    """The files under `areas`, and not under `paths`, that hold one of `names` as a word; why they could not be
    listed, else ""; and that some files could not be read, else "". None when `paths` are folders that
    search_nearby() gave: an area can lie above the current folder.
    """
    bases = [os.path.realpath(path) for path in paths]
    if CALL.nearby or all(under(area, bases) for area in areas):
        return [], "", ""
    until = time.monotonic() + OUTSIDE_SECONDS
    refused: set[tuple[str | None, bytes]] = set()
    found = with_names(names, areas, until, refused)
    if found is None:
        return [], "the search took too long" if time.monotonic() >= until else "the search failed", ""
    # Not counted: which of them are under `paths` is not certain, so any refusal is said.
    unread = "some files could not be read" if refused else ""
    return [file for file in found if not under(file, bases)], "", unread


def within_bytes(files: list[str], counts: Callable[[str], bool]) -> tuple[list[str], str]:
    """Those of the `files` of a search outside the given paths to parse, and why that is not all that `counts`,
    else "": a file above ELSEWHERE_BYTES is left out, and every file when the others are above it together.
    """
    read: list[str] = []
    total, why = 0, ""
    for file in files:
        try:
            size = os.path.getsize(file)
        except OSError:
            return [], "the search failed"
        if not counts(file):
            continue
        if size > ELSEWHERE_BYTES:
            why = "a file holding it is too large"
            continue
        total += size
        if total > ELSEWHERE_BYTES:
            folders = holding_folders([file for file in files if counts(file)])
            return [], f"too many files hold it; give one of these folders as a path: {folders}"
        read.append(file)
    return read, why


def same_names(bases: list[str]) -> dict[str, tuple[str, ...]]:
    """For each base name, the files with exactly that name under search_area() of the working folder — the git
    repository it is in, or the folder itself — as a folder search there lists them (hidden ones too, gitignored ones
    not, no link followed out of the area), relative to the working folder, sorted. Never a walk of a root folder
    or of one that holds the home folder, whether the password entry or $HOME names it. One walk of the area for
    all the base names, memoized per area and base name; the names are filtered in Python, because a positive
    --glob would override the ignore rules. A working folder that was deleted, or a walk that fails, gives no
    suggestions; what rg listed before it failed still suggests."""
    try:
        here = os.getcwd()
    except OSError:  # a working folder that was deleted
        return {base: () for base in bases}
    area = search_area(here)
    if area is None:
        return {base: () for base in bases}
    todo = [base for base in dict.fromkeys(bases) if base and (area, base) not in CALL.same_name]
    if todo:
        found: dict[str, list[str]] = {base: [] for base in todo}
        # What rg listed before it failed still suggests: an unreadable folder or one name that is not UTF-8 must
        # not switch off all the suggestions.
        for full in file_list([area]) or []:
            base = os.path.basename(full)
            if base in found:
                found[base].append(slashed(os.path.relpath(full, here)))
        for base in todo:
            CALL.same_name[(area, base)] = tuple(sorted(found[base]))
    return {base: CALL.same_name.get((area, base), ()) for base in bases}


def may_be_short(file: str) -> bool:
    """Whether the file `file`, as typed, may stand for a longer path: it is spelled as a path with a folder, none of
    it hidden, is no glob or REF:path, nothing a shell would expand, and has no `..` and no final `/` or `/.`.
    """
    if file.startswith(("~", "$")) or has_glob(file) or split_rev_path(file):
        return False
    parts = slashed(file).split("/")
    end = normalized(file)
    return parts[-1] not in ("", ".") and ".." not in parts and "/" in end


def files_by_name() -> dict[str, list[str]]:
    """Base name -> the files that a search of the current folder reads. Empty when not all of them can be listed, as
    the one file that ends with a path is not known then, and when the current folder is a root or holds a home folder.
    """
    try:
        here = os.path.realpath(os.getcwd())
    except OSError:  # a working folder that was deleted
        return {}
    errors: list[str] = []
    files = file_list(["."], errors) if walkable(here) else None
    if files is None or any("(os error " in line or line.startswith("rg ended") for line in errors):
        return {}
    named: dict[str, list[str]] = {}
    for file in files:
        named.setdefault(os.path.basename(file), []).append(file)
    return named


def above_paths(file: str, bases: list[str]) -> list[str]:
    """The files `file` in a folder of the real paths `bases` (for a file: in its folder) or in a folder above it, up
    to the root of the git repository that holds it; in no repository, or one that is a root folder or holds a home
    folder, in that folder alone. Only files that a search of the repository or folder reads: no ignored ones, and no
    link on the way; outside the folders of `bases`, none that is hidden below that root. When none of those is `file`
    in a folder of `bases` itself, the files further down in them that end with `file` count too. Each is spelled from
    the current folder when it is below it.
    """
    end = normalized(file)
    found: dict[str, None] = {}
    listed: dict[str, set[str]] = {}
    for base in bases:
        folder = base if os.path.isdir(base) else os.path.dirname(base)
        top = repository(folder)
        if top is None or not walkable(top):
            top = folder
            if not walkable(top):
                continue
        while True:
            path = os.path.join(folder, end)
            if os.path.isfile(path) and slashed(os.path.realpath(path)) == slashed(path):
                if top not in listed:
                    listed[top] = set(file_list([top]) or [])
                if slashed(path) in listed[top] and (folder == base or not hidden(slashed(os.path.relpath(path, top)))):
                    found[path] = None
            if folder == top:
                break
            folder = os.path.dirname(folder)
    if found and not any(os.path.join(base, end) in found for base in bases):
        for base in filter(os.path.isdir, bases):
            for path in (file_list([base]) or []) if walkable(base) else []:
                inside = slashed(os.path.relpath(path, base))
                if f"/{inside}".endswith(f"/{end}") and not hidden(inside):
                    found[path] = None
    try:
        here = os.path.realpath(os.getcwd())
    except OSError:
        return list(found)
    return [slashed(os.path.relpath(path, here)) if under(path, [here]) else slashed(path) for path in found]


def may_be_above(file: str, arg: str) -> bool:
    """Whether the file `file` of the argument `arg` may be one beside or above the `paths` of readdef-mcp: one that
    its spelling makes a file, not a name, that is not hidden, is no glob or REF:path, nothing a shell would expand,
    and has no `..` and no final `/` or `/.`.
    """
    if file.startswith(("~", "$")) or os.path.isabs(file) or has_glob(file) or split_rev_path(file):
        return False
    parts = slashed(file).split("/")
    if parts[-1] in ("", ".") or ".." in parts or hidden(normalized(file)):
        return False
    return file != arg or looks_like_path(file)


def short_paths(
    argv: list[str], *also: list[str] | None, within: list[str] | None = None
) -> tuple[list[str], list[list[str] | None], dict[str, str]]:
    """`argv` and the further argument lists `also`, with each file that is not there, but is the end of exactly one
    path that a search of the current folder reads, spelled as that path; and each such file -> that path. See
    may_be_short() for what is taken for such a file; never a text after -e, an option or a heading, and never a hidden
    file. `within` are the `paths` of readdef-mcp: then only a file in them, or one that stands for one of them, is
    taken, and else the one that above_paths() finds. With several of those, CALL.rev_errors has the line that names
    them.
    """
    index = functools.cache(files_by_name)  # listed once, and only for a path that is not there
    ends = functools.cache(lambda base: by_end(index().get(base, ())))

    @functools.cache
    def longer(file: str) -> str | None:
        if not (may_be_short(file) and is_gone(file)):
            return None
        end = normalized(file)
        found = ends(os.path.basename(end)).get(end, ())
        return found[0] if len(found) == 1 and not hidden(found[0]) else None

    @functools.cache
    def allowed() -> list[str]:
        reals: list[str] = []
        for path in within or []:
            if has_glob(path) and is_gone(path):
                reals += map(os.path.realpath, expand_glob(path) or [])
            elif found := path if os.path.exists(path) else longer(file_part(path)):
                reals.append(os.path.realpath(found))
        return reals

    used: dict[str, str] = {}  # the file as typed -> the one read
    argv = list(argv)
    also_out = [None if words is None else list(words) for words in also]
    for words in [argv, *(words for words in also_out if words is not None)]:
        texts = pattern_words(words)
        # Only for a diff is git started. aliases(), which runs later, makes --outline of the other two.
        flags = {word for i, word in enumerate(words) if i not in texts}
        outlines = words is (also_out[2] if len(also_out) > 2 else None)
        outlines = outlines or not flags.isdisjoint(("--outline", "--list", "--signatures"))
        ranges = [word for i, word in enumerate(words) if outlines and i not in texts and diff_range(word)]
        held: set[str] = set()  # the PATHs that a side of the range has
        if ranges:
            paths = [w for i, w in enumerate(words) if i not in texts and not w.startswith(("-", "#")) and is_gone(w)]
            if paths := [path for path in dict.fromkeys(paths) if path not in ranges]:
                from readdef_diff import diff_holds  # noqa: PLC0415 - here: only some calls need diff

                held = diff_holds(ranges[0], paths)
        for i, arg in enumerate(words):
            if i in texts or arg.startswith(("-", "#")):
                continue
            file = file_part(arg)
            # An argument that is there keeps its meaning, as a file called `a.py:2`.
            if not is_gone(arg):
                continue
            # Beside a range, a PATH that a side of it has keeps its meaning too.
            if arg in held:
                continue
            found = longer(file)
            if within and arg not in within:
                if found is not None and not under(found, allowed()):
                    found = None
                # FILE:NAME whose FILE has no known suffix is no FILE:NAME while the file is not there.
                if file == arg and (named := re.match(r"([^:]{2,}):(?!:)[^/\\]+$", arg)):
                    file = named[1]
                if found is None and may_be_above(file, arg) and is_gone(file):
                    several = above_paths(file, allowed())
                    if len(several) == 1:
                        found = several[0]
                    elif several:
                        said = ", ".join(said_path(path) for path in several)
                        line = on_one_line(f"readdef: several files {said_path(file)}: {said}; give one by its path")
                        CALL.rev_errors[file] = CALL.rev_errors[arg] = line
            if found is None:
                continue
            used[file] = found
            words[i] = as_argument(found) + arg[len(file) :]
    return argv, also_out, used


def missing_path(paths: list[str], *, file: bool = False) -> dict[str, str]:
    """For each of `paths` that is no file or folder, with `file` no file, the line that says so. A glob that
    matches no file says so, not that there is no such file or directory. A path that is not there also names the
    files with its base name, when any exist where readdef would search: only those that end with the path, when any
    does. A path below a folder that may not be entered is not said to be missing."""
    # ast-grep exits 0 for a path that does not exist or is a pipe or device, which would read as "not found".
    said = {}
    missing: list[str] = []
    for path in paths:
        if os.path.isfile(path) or (not file and os.path.isdir(path)):
            continue
        why = f"not searched: {said_path(path)} (not a {'file' if file else 'file or folder'})"
        if path in CALL.rev_errors:
            said[path] = CALL.rev_errors[path]
        elif os.path.exists(path):
            said[path] = on_one_line(f"readdef: {why}")
        elif has_glob(path):
            said[path] = f"readdef: no file matches: {said_path(path)}"
        elif reason := cannot_reach(path):
            said[path] = on_one_line(f"readdef: not searched: {said_path(path)} ({reason})")
        else:
            said[path] = f"readdef: no such file or directory: {said_path(path)}"
            missing.append(path)
    if missing:
        found = same_names([os.path.basename(path) for path in missing])
        ends = functools.cache(lambda base: by_end(found.get(base, ())))
        for path in missing:
            base = os.path.basename(path)
            matches = ends(base).get(normalized(path)) or found.get(base, ())
            if matches:
                more = f" ({len(matches) - 3} more)" if len(matches) > 3 else ""
                said[path] += f"; same name: {', '.join(said_path(match) for match in matches[:3])}{more}"
    return said


def search_nearby(paths: list[str], gone: dict[str, str]) -> list[str]:
    """The folders to search in place of `paths`, none of which is there: for each the nearest folder above it that
    exists, which its line in `gone`, as of missing_path(), then says. Only the current folder, or one below it that
    a search of the current folder reads files in: a path that points out of it, through a link or not, gets none,
    nor does one into a folder that is ignored, nor any path when the current folder is a root or holds a home folder.
    """
    try:
        here = os.path.realpath(os.getcwd())
    except OSError:  # a working folder that was deleted
        return []
    if not walkable(here):
        return []
    folders: dict[str, None] = {}
    files: list[str] | None = None  # the files that a search of the current folder reads
    for path in paths:
        # A glob, a REF:path, a mistyped option, and what a shell would expand to a place elsewhere are no mistyped
        # path in here.
        if not gone[path].startswith("readdef: no such file or directory: "):
            continue
        if path.startswith(("-", "~", "$")) or split_rev_path(path) or not under(path, [here]):
            continue
        folder = os.path.dirname(path.rstrip("/"))
        while not os.path.isdir(folder or "."):
            folder = os.path.dirname(folder)
        real = os.path.realpath(folder or ".")
        if real == here:
            folder = "."
        else:
            if not under(real, [here]):
                continue
            # A folder that is named is searched even when it is ignored: it has to be one that is not.
            if files is None:
                files = file_list(["."]) or []
            below = slashed(os.path.relpath(real, here)) + "/"
            if not any(file.startswith(below) for file in files):
                continue
        gone[path] += f"; searched {said_path(folder)} instead"
        folders[folder] = None
    if folders:
        CALL.nearby = True
    return list(folders)


def stray_name(arg: str) -> bool:
    """Whether `arg`, which is no file or folder, is a name given to a form that takes paths alone, and no mistyped
    path: it is spelled as names are and not as a path or a glob, and no file has it as its base name. A mistyped
    path spelled that way, as a folder without a `/`, cannot be told apart from a name.
    """
    if os.path.lexists(arg) or looks_like_path(arg) or has_glob(arg) or arg.split() != [arg] or arg in CALL.rev_errors:
        return False
    parts = [RAW_PREFIX.sub("", part) for part in NAME_WORDS.findall(arg)]
    return bool(parts) and all(valid_name(part) for part in parts) and not same_names([arg])[arg]


same_build("4d157cd6681ee167")
