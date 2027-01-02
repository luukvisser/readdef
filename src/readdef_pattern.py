"""-e, and printing hits; it looks up no name."""

import functools
import os
import re
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable

from readdef_args import USAGE, asked_lines, names_of_pattern, plain_names, scoped_in
from readdef_astgrep import C_SUFFIXES
from readdef_blocks import excerpts_of, print_blocks, printed_whole
from readdef_conditions import HEADER, deciding_lines
from readdef_defs import (
    LINES,
    LISTED,
    functions_around,
    holds,
    innermost_defs,
    statement_at,
    statements_in,
    without_modules,
)
from readdef_files import (
    COMMENT,
    NOTHING,
    PART,
    QUANTIFIER,
    code_rank,
    counted_files,
    line_break_only,
    may_spell_break,
    name_paths,
    pcre2_seconds,
    rg_lines,
    set_apart,
    unsearched_line,
)
from readdef_find import error_spans
from readdef_limit import (
    MAX_CHARS,
    adopted,
    binary_lines,
    max_chars,
    naming_room,
    next_call,
    over_chars,
    seen_line,
    tried,
)
from readdef_lookup import not_found_hints
from readdef_markdown import SETEXT, md_lines, sections_around
from readdef_missing import missing_path, search_nearby, stray_name
from readdef_rules import TOP_LEVEL
from readdef_source import MARKDOWN, language_of
from readdef_state import CALL, BadUse, Def
from readdef_text import (
    covering,
    normalized,
    on_one_line,
    one_line_name,
    program,
    quoted,
    read_lines,
    said_path,
    same_build,
    total_lines,
)

# A hit list (-e --names) is broad when it is over a BROAD_SHARE-th of the size limit and half as much again:
# left_out_hits() cuts it to about that share, as a search of one file costs less than the lines of all the others.
BROAD_SHARE = 3
# A hit list of at most this many characters is not compared with the code of the same search: the code could save
# little of it, and writing it out takes as long as the search.
SHORT_LIST = 2000
# A hit list that is cut to the length of the code names the lines of the hits left out of up to this many files.
FEW_FILES = 3


def print_only(found: tuple) -> None:
    """Print the one candidate not_found_hints() found for a name, under its not-found line."""
    blocks, notes, doubt, labels = found
    print_blocks(blocks, notes, doubt, labels=labels)


def print_hit(path: str, number: int, text: str, before: str = "", name: str = "") -> None:
    """One hit line: `before`, the number and the text; with `name`, the enclosing function's name after the
    number, as --call-lines prints a call that is in one."""
    CALL.hits[sys.stdout.tell()] = path, number, number, 1
    seen_line(path, number, text)
    print(f"{before}{number}: {name}: {text}" if name else f"{before}{number}:{text}")


def around_blocks(
    hits: list[tuple[str, int, str]], code_first: bool
) -> tuple[list[tuple[str, int, str]], list[tuple[str, int, str]]]:
    """The hit lines of `hits` to print before the blocks and after them: with `code_first`, those of documentation
    and tests come after the source.
    """
    later = [hit for hit in hits if code_first and code_rank(hit[0])]
    return [hit for hit in hits if not (code_first and code_rank(hit[0]))], later


def printed_lines(
    span: tuple[str, int, int], excerpts: dict[tuple[str, int, int], list[tuple[int, int]]]
) -> list[tuple[str, int, int]]:
    return [(span[0], a, b) for a, b in excerpts.get(span, [span[1:]])]


def defining_hits(
    hits: list[tuple[str, int, str]], all_defs: dict[str, list[Def]], names: frozenset[str]
) -> set[tuple[str, int]]:
    """The path and line of each of `hits` that has the name of a definition of one of `names`."""
    return {
        (path, number)
        for path, number, _ in hits
        if any(d.line == number and d.name in names for d in all_defs.get(path, ()))
    }


def heads_of(names: dict[tuple[str, int, int], str], lines_of_names: dict) -> dict:
    """For each block of `names`, the first and last line of its heading, which starts on the section's first line, or
    of the HEADER lines from the one that `lines_of_names` has for a function.
    """
    files: dict[str, list[str]] = {}
    heads = {}
    for span, name in names.items():
        path, a, b = span
        section = path.lower().endswith(MARKDOWN)
        try:
            if path not in files:
                lines = md_lines(path) if section else read_lines(path)
                # FILE:A-B does not print a binary file, so its blocks are printed whole here: without lines.
                files[path] = [] if any("\0" in line for line in lines) else lines
        except OSError:
            continue  # print_blocks() says so
        if not (lines := files[path]):
            continue
        if section:
            underlined = bool(name) and a < b and SETEXT.match(lines[a].rstrip())
            heads[span] = a, a + 1 if underlined else a
        else:
            line = lines_of_names[span]
            heads[span] = line, min(line + HEADER - 1, b)
    return heads


def has_nul(path: str) -> bool:
    """Whether the file has a NUL byte; False when it cannot be read."""
    try:
        with open(path, "rb") as f:
            return any(b"\0" in part for part in iter(lambda: f.read(1 << 20), b""))
    except (OSError, MemoryError):
        return False


def print_listed(
    hits: list[tuple[str, int, str]],
    inner: dict[tuple[str, int], tuple[str, int, int]],
    names: dict[tuple[str, int, int], str],
    doubt: set,
    what: str,
    *,
    excerpts: dict[tuple[str, int, int], list[tuple[int, int]]],
    code_first: bool = False,
    defining: set | frozenset = frozenset(),
) -> bool:
    """The first LISTED of `hits` by their function, method or section, which `what` names: whole or in `excerpts`,
    the smallest chosen first, while they fit in LINES, else its hit lines. Then the others counted per file. True when
    a file could not be read. The hit lines of `defining`, and their blocks, come first.
    """
    listed = hits[:LISTED]
    rank = functools.cache(code_rank if code_first else set_apart)
    spans = sorted({inner[hit[:2]] for hit in listed if hit[:2] in inner}, key=lambda s: (rank(s[0]), s))
    lines = [(path, number, number) for path, number, _ in listed]
    size = {span: total_lines(printed_lines(span, excerpts)) for span in spans}
    whole: set = set()
    for span in sorted(spans, key=lambda s: (size[s], s)):
        with_it = [*lines, *printed_lines(span, excerpts)]
        if total_lines(with_it) <= LINES:
            lines = with_it
            whole.add(span)
    if without := len(set(spans) - whole):
        binary = functools.cache(has_nul)
        unread = [span for span in spans if span not in whole and binary(span[0])]  # FILE:A-B refuses these
        how = "; read one as FILE:A-B" if len(unread) < without else ""
        print(f"readdef: {what} with only their hit lines: {without} of {len(spans)}{how}")
        for span in unread:
            print(f"readdef: {one_line_name(span[0])}:{span[1]}-{span[2]} {binary_lines(*span)}")
    loose = [hit for hit in listed if hit[:2] not in inner]
    sooner, later = around_blocks([hit for hit in loose if hit[:2] not in defining], code_first)
    failed = False
    # The warning about code that does not parse, for the blocks printed whole here alone.
    error_spans(sorted({span[0] for span in whole if os.path.splitext(span[0])[1][1:] not in C_SUFFIXES}))

    def show(these: list) -> None:
        nonlocal failed
        for span in these:
            if span in whole:
                failed |= print_blocks({span: True}, {}, doubt, excerpts=excerpts)
                continue
            CALL.hits[sys.stdout.tell()] = span[0], 0, 0, 0
            print(f"== {span[0]}:{span[1]}-{span[2]} {names[span]}".rstrip())
            for path, number, text in listed:
                if inner.get((path, number)) == span:
                    print_hit(path, number, text)

    top = {inner[key] for key in defining if key in inner}
    for path, number, text in [hit for hit in loose if hit[:2] in defining]:
        print_hit(path, number, text, f"{path}:")
    show([span for span in spans if span in top])
    for path, number, text in sooner:  # before the other blocks, as in main()
        print_hit(path, number, text, f"{path}:")
    show([span for span in spans if span not in top])
    for path, number, text in later:
        print_hit(path, number, text, f"{path}:")
    rest = [hit for hit in hits[LISTED:] if not any(hit[0] == p and a <= hit[1] <= b for p, a, b in whole)]
    if not rest:
        return failed
    CALL.hits_left += len(rest)
    counts = sorted(Counter(path for path, _, _ in rest).items(), key=lambda item: (rank(item[0]), -item[1], item[0]))
    print(f"readdef: hits left out: {len(rest)}, in {len(counts)} files")
    for path, count in counts[:LISTED]:
        CALL.hits[sys.stdout.tell()] = path, 0, 0, count
        print(f"{one_line_name(path)} ({count})")
    if more := counts[LISTED:]:
        print(f"readdef: more hits: {sum(count for _, count in more)}, in {len(more)} files")
    return failed


def rg_refusal(pattern: str, *flags: str) -> str:
    """Why rg with `flags` cannot search for `pattern`, or ""."""
    command = ["--no-config", "--crlf", *flags, "-e", pattern, "--", "-"]
    try:  # an empty input, not os.devnull: ripgrep on Windows cannot search NUL
        r = subprocess.run([program("rg"), *command], input=b"", capture_output=True, check=False)
    except (OSError, MemoryError):
        return ""  # cannot tell: no refusal line; the search itself says what fails
    if r.returncode != 2:
        return ""
    said = r.stderr.decode(errors="replace").split("\n")
    why = next((line for line in said if line.startswith("error: ")), said[0])
    return why.removeprefix("error: ").removeprefix("rg: ")


def without_look_arounds(pattern: str, gap: str = "") -> str:
    """`pattern` with `gap` in place of each look-around, with what is nested in it; one that is not closed goes to
    the end.
    """
    kept, groups, start, outer = [], 0, 0, 0  # outer: the groups open with the look-around that is left out, else 0
    for part in PART.finditer(pattern):
        if part.lastgroup in ("open", "not", "look") or part[0] == "(?P=":
            groups += 1
            if not outer and part.lastgroup in ("not", "look"):
                kept += pattern[start : part.start()], gap
                outer = groups
        elif part.lastgroup == "close" and groups:
            if groups == outer:
                start, outer = part.end(), 0
            groups -= 1
    return "".join(kept) + ("" if outer else pattern[start:])


def pcre2_reading(pattern: str) -> tuple[bool, str]:
    """Whether `pattern` has look-around or a backreference, and what PCRE2 reads otherwise than ripgrep's regex in
    it, "" for nothing: searched as it is, such a part would miss lines and not say so.
    """
    refers, why = False, ""
    negated: list[bool] = []  # of each group that is open, whether it is a negative look-around
    breaks: dict[str, bool] = {}  # line_break_only() of each part asked, which runs rg
    until = time.monotonic() + pcre2_seconds()
    for part in PART.finditer(pattern):
        kind, word = part.lastgroup, part[0]
        if kind in ("back", "not", "look") or (kind == "code" and word[1:2] in tuple("123456789")):
            refers = True
        if kind == "bound":
            why = why or f"{word} is no word boundary; use \\b"
            continue
        if kind == "possessive":
            why = why or f"{word} takes all it can and gives none back; leave out its last +"
        spelled = kind == "code" or (kind == "set" and may_spell_break(word))
        # Under an even number of negations, what matches nothing loses hits.
        if spelled and not (why or sum(negated) % 2):
            if word not in breaks:
                if time.monotonic() >= until:
                    why = "too many parts may name a line break to check in the time a PCRE2 search gets"
                    continue
                breaks[word] = line_break_only(word)
            if breaks[word]:
                why = "the lines are searched one by one, so that a line break matches nothing"
        if kind == "set" and re.search(r"\[|&&|--|~~", re.sub(r"\\.|\[:\^?[a-z]+:\]", "x", word[1:])):
            why = why or "a class with a class in it, &&, -- or ~~ is read another way; write its characters out"
        if kind in ("not", "look", "open") or (kind == "back" and word == "(?P="):
            negated.append(kind == "not")
        elif kind == "close" and negated:
            negated.pop()
    # Under (?x), spaces and # comments may stand before that + too.
    if not why and "x" in pattern:
        # Looked for with each escape, class and quoted text as one x. After a line break, which may end a # comment
        # that holds a [ or a \Q, only escapes are: else what follows could be taken for a class or quoted text.
        plain = COMMENT + r"|\\Q\\E|\\E|\\."
        if not re.search(r"[\r\n]", pattern):
            plain = COMMENT + r"|\\Q\\E|\\E|\\Q.*?(?:\\E|\Z)|\\.|\[(?:\\.|[^\\\]])*\]"
        kept = re.compile(NOTHING)
        bare = re.sub(plain, lambda m: m[0] if kept.fullmatch(m[0]) else "x", pattern, flags=re.DOTALL)
        gap = r"(?:\s|[\u200e\u200f]|#[^\r\n]*[\r\n]|" + NOTHING + r")+\+"
        if re.search(r"\(\?[a-zA-Z^]*x", bare) and re.search(QUANTIFIER + gap, bare):
            why = "a quantifier with a + after it takes all it can and gives none back; leave out that +"
    return refers, why


def pattern_engine(pattern: str) -> tuple[tuple[str, ...], str]:
    """The rg flags that search for `pattern`, and why it cannot be searched for, as a line to print, or "". A pattern
    with look-around or a backreference is searched with PCRE2, where this rg has it.
    """
    why = rg_refusal(pattern)
    if not why:
        return (), ""
    started = time.monotonic()
    refers, otherwise = pcre2_reading(pattern)
    CALL.pcre2_spent = time.monotonic() - started
    if refers or "look-around" in why or "backreference" in why:
        pcre2 = rg_refusal(pattern, "-P")
        if "PCRE2 is not available" not in pcre2:
            if otherwise:
                why = f"with look-around or a backreference the search is PCRE2's, where {otherwise}"
            elif pcre2:
                why = pcre2
            else:
                return ("-P",), ""
        elif "look-around" in why:
            # Without the look-around the pattern finds no less, unless that leaves an empty one or an empty branch.
            # One with no name left, such as `^`, finds too much to be of use.
            rest = without_look_arounds(pattern)
            useless = re.search(r"(^|[|(])($|[|)])", rest) or not plain_names(rest)
            if rest != pattern and not useless and not rg_refusal(rest):
                why += f"; the pattern {quoted(rest)}, without it, finds those lines and more"
            else:
                why += "; search for the text itself and pick the lines from the hits"
    return (), on_one_line(f"readdef: bad pattern: {why}")


def hits_in_lines(
    hits: list[tuple[str, int, str]], files: dict[str, tuple[str, list[str], list[tuple[int, int]]]]
) -> tuple[list[tuple[str, int, str]], list[str]]:
    """Those of `hits` that are in the lines asked for of their file, or in a file of which no lines are asked; then
    a line for each file of asked_lines() that has hits, but none in its lines.
    """
    real = {path: os.path.realpath(path) for path in {hit[0] for hit in hits}}
    kept = [
        hit for hit in hits if real[hit[0]] not in files or any(a <= hit[1] <= b for a, b in files[real[hit[0]]][2])
    ]
    total, found = Counter(real[hit[0]] for hit in hits), {real[hit[0]] for hit in kept}
    said = [
        on_one_line(f"readdef: no hit in {', '.join(given)}; hits elsewhere in the file: {total[file]}")
        for file, (_, given, _) in files.items()
        if total[file] and file not in found
    ]
    return kept, said


def present(
    hits: list[tuple[str, int, str]],
    failed: bool,
    *,
    sections: bool = True,
    statements: bool = True,
    code_first: bool = False,
    conditions: bool = False,
    defined: frozenset[str] = frozenset(),
    unrepeated: bool = False,
) -> int:
    """Print the innermost function or method around each of `hits`, whole or in part, and each hit in none as
    path:line:text; with `sections`, a hit in no function prints the Markdown section around it instead. With
    `statements`, a hit outside every definition prints the top-level statement around it, where the parser gives
    one. `failed` says whether something went wrong before. The exit code: 2 when something failed, else 0. With
    `code_first`, the blocks come by code_rank() of their file, then by name. With `conditions`, a block printed in
    part also has the headers that decide whether a hit runs. Where a hit is the definition of a name of `defined`,
    that hit line or its block comes first. With `unrepeated`, a block that this call printed whole before is not
    printed again: its hits are printed as lines."""
    # More hit lines than LINES cannot fit with their source: then only the files of those listed are read.
    read = hits[:LISTED] if len(hits) > LINES else hits
    found = functions_around(read)
    if found is None:
        return 2
    inner, names, at, doubt, more, all_defs = found
    failed |= more
    what = "functions"
    if sections and not inner:  # code goes before a heading, as for a NAME
        (inner, names), what = sections_around(read), "sections"
    blocks = set(inner.values())
    others = [hit for hit in hits if hit[:2] not in inner]
    # A hit outside any function prints the top-level statement around it, where the parser gives one (TOP_LEVEL);
    # Markdown keeps the section behaviour above, a language not in TOP_LEVEL the hit line, and a hit inside a
    # class or another definition but no function keeps the hit line too, as before. Only a hit in `read` may get
    # a statement: `functions_around` read only those, so for a later hit there is no all_defs entry to tell a hit
    # inside a class from one outside every definition, and reading more files than the listed hits needs is slow.
    if others and statements:
        read_keys = {hit[:2] for hit in read}
        classified: list[tuple[tuple[str, int, str], bool]] = []
        by_file: dict[str, list[int]] = {}
        in_definitions = without_modules(all_defs)
        for hit in others:
            path, number, _ = hit
            candidate = (
                (path, number) in read_keys
                and path in all_defs  # not a file ast-grep failed on: it would only fail on it again
                and not path.lower().endswith(MARKDOWN)
                and language_of(path) in TOP_LEVEL
                and not any(holds(d, number) for d in in_definitions.get(path, []))
            )
            classified.append((hit, candidate))
            if candidate:
                by_file.setdefault(path, []).append(number)
        stmts = statements_in(list(by_file)) if by_file else {}
        kept = []
        for hit, candidate in classified:
            if not candidate:
                kept.append(hit)
                continue
            path, number, _ = hit
            span = statement_at(stmts.get(path, []), number) if stmts else None
            if span is None:
                kept.append(hit)
                continue
            block = (path, span[0], span[1])
            inner[(path, number)] = block
            blocks.add(block)
            names.setdefault(block, "")
            at.setdefault(block, block[1])
        others = kept
    if unrepeated:
        inner = {key: span for key, span in inner.items() if not printed_whole(span)}
        blocks = set(inner.values())
        others = [hit for hit in hits if hit[:2] not in inner]
    heads = heads_of(names, at)
    excerpts = excerpts_of(hits, blocks, heads)
    if conditions and excerpts:
        excerpts = excerpts_of(hits, blocks, heads, deciding_lines(hits, excerpts))
    # shortcut: with more than LINES hits only a definition among the first LISTED is put first; a NAME lookup finds
    # any other.
    defining = defining_hits(read, all_defs, defined)
    printed = [run for span in blocks for run in printed_lines(span, excerpts)]
    if total_lines([*printed, *((path, n, n) for path, n, _ in others)]) <= LINES:
        sooner, later = around_blocks([hit for hit in others if hit[:2] not in defining], code_first)
        top = {inner[key] for key in defining if key in inner}
        for path, number, text in [hit for hit in others if hit[:2] in defining]:
            print_hit(path, number, text, f"{path}:")
        error_spans(sorted({path for path, _, _ in blocks if os.path.splitext(path)[1][1:] not in C_SUFFIXES}))
        if top:
            failed |= print_blocks(dict.fromkeys(top, True), {}, doubt, excerpts=excerpts, code_first=code_first)
        for path, number, text in sooner:  # before the other blocks, as in main()
            print_hit(path, number, text, f"{path}:")
        rest = dict.fromkeys(blocks - top, True)
        failed |= print_blocks(rest, {}, doubt, excerpts=excerpts, code_first=code_first)
        for path, number, text in later:
            print_hit(path, number, text, f"{path}:")
    else:
        failed |= print_listed(
            hits, inner, names, doubt, what, excerpts=excerpts, code_first=code_first, defining=defining
        )
    return 2 if failed else 0


def pattern_search(argv: list[str]) -> int:
    """`readdef -e PATTERN [PATH...] [FILE:A-B...]`: print the function or method around each line that PATTERN
    finds, or when no line is in one, the section around each line in a Markdown file. With `--names`, one line
    per hit instead: path:line: name: text, with the name of the innermost definition that holds the hit.
    """
    at = argv.index("-e")
    args = argv[:at] + argv[at + 2 :]
    lines = "--names" in args  # the hit list; the word after -e is the pattern, never this flag
    args = [arg for arg in args if arg != "--names"]
    try:
        if "--near" in args:
            raise BadUse("readdef: --near does not go with -e")
        if at + 1 == len(argv) or "-e" in args:
            raise BadUse(USAGE)
        if scoped := next((a for a in args if not os.path.exists(a) and scoped_in(a)), None):
            raise BadUse(on_one_line(f"readdef: FILE:NAME does not go with -e: {scoped}; give the file alone"))
        paths, files = asked_lines(args or ["."])
        gone = missing_path(paths)
        # A name beside the paths makes the call bad use: nothing is searched. Only an argument as typed can be one,
        # not the FILE of a FILE:A-B.
        if strays := [path for path in gone if path in args and stray_name(path)]:
            raise BadUse(
                on_one_line(
                    f"readdef: no such file or directory: {', '.join(said_path(name) for name in strays)};"
                    " names do not go"
                    " with -e: give only files and folders after PATTERN, or ask for a name without -e"
                )
            )
    except BadUse as e:
        print(e)
        return 2
    pattern = argv[at + 1]
    paths = [path for path in paths if path not in gone]
    name_paths(paths)
    whole = {os.path.realpath(path) for path in paths if os.path.isfile(path)}
    files = {file: asked for file, asked in files.items() if file not in whole}
    paths += [path for path, _, _ in files.values()]
    if not paths:  # not for the FILE of a FILE:A-B, which asks for lines of that file alone
        paths = search_nearby([path for path in gone if path in args], gone)
        name_paths(paths)
    for line in list(gone.values())[: None if paths else 1]:
        print(line)
    if not paths:
        return 2
    engine, why = pattern_engine(pattern)
    if why:
        print(why)
        return 2
    try:
        hits, errors = rg_lines(pattern, paths, engine=engine)
    except MemoryError:
        print("readdef: ran out of memory reading the search's output")
        return 2
    for error in errors:
        print(unsearched_line(error.removeprefix("rg: ")))
    failed = bool(errors) or any(CALL.long_lines.values())  # passed_over() has said its files
    hits, elsewhere = hits_in_lines(hits, files) if files else (hits, [])
    for line in elsewhere:
        print(line)
    if not hits:
        if not elsewhere:
            print(on_one_line(f"readdef: no hit{' in the files searched' if failed else ''}: {pattern}"))
            # A name may be misspelled: say what a name lookup suggests for it. Only for a pattern that is a name,
            # also with `\b` around it or `\(` after it, or those joined by `|`: the words of any other text are no
            # names that were asked for.
            only: dict[str, tuple] = {}
            parts = [re.sub(r"^\\b|\\[b(]$", "", part) for part in pattern.split("|")]
            names = list(dict.fromkeys(parts)) if names_of_pattern("|".join(parts)) else []
            for name, hint in not_found_hints(names, paths, only).items():
                print(on_one_line(f"readdef: not found: {name}; {hint}"))
                if name in only:
                    print_only(only[name])
        return 2 if failed or gone else 1
    ranks = {path: code_rank(path) for path in {hit[0] for hit in hits}}
    hits.sort(key=lambda hit: ranks[hit[0]])  # stable: by file and line within a rank
    defined = names_of_pattern(pattern)
    # `unrepeated`: readdef-mcp can have this search follow the blocks of names and locations in one call.
    as_code = functools.partial(
        present,
        hits,
        failed or bool(gone),
        code_first=True,
        conditions=True,
        defined=defined,
        unrepeated=True,
    )
    if lines:
        asked = {normalized(path) for path, _, _ in files.values()}
        code = hit_list(hits, failed or bool(gone), defined, asked, as_code)
    else:
        code = as_code()
    return code


def left_out_hits(
    rows: list[tuple[str, int, str, Def | None]], defining: set[tuple[str, int]], asked: set[str]
) -> set[int]:
    """The indices of the `rows` of a hit list that are not printed, none unless the list is broad. Each row is a hit
    and the definition that holds it, or None. Never left out: a hit of `defining`, and one in a file given by name or
    in `asked`. Of the others, those in documentation and set_apart() files are left out when some hit is in source.
    The rest share the room: a hit of each definition before further ones, the files in turn.
    """
    room = max(max_chars() or 0, MAX_CHARS) // BROAD_SHARE
    broad = room * 3 // 2
    sizes = [len(f"{path}:{number}: {d.name if d else ''}: {text}\n") for path, number, text, d in rows]
    if sum(sizes) <= broad:
        return set()
    named = CALL.named_files | asked
    given = {i for i, row in enumerate(rows) if normalized(row[0]) in named}
    defines = {i for i, row in enumerate(rows) if row[:2] in defining}
    others = [i for i in range(len(rows)) if i not in given | defines]
    pool = others
    if any(not code_rank(row[0]) for row in rows):
        pool = [i for i in others if not code_rank(rows[i][0])]
    room -= sum(sizes[i] for i in defines - given)  # what was given by name takes nothing from the others
    if sum(sizes[i] for i in pool) > broad:
        turns: Counter = Counter()
        seen: set = set()
        order = []
        for i in pool:
            path, number, _, d = rows[i]
            key = (path, d.first, d.last) if d else (path, number)
            further = key in seen
            seen.add(key)
            order.append((further, turns[further, path], i))
            turns[further, path] += 1
        pool = []
        for _, _, i in sorted(order):
            if sizes[i] > room:
                break
            room -= sizes[i]
            pool.append(i)
    return set(others).difference(pool)


def hit_list(
    hits: list[tuple[str, int, str]], failed: bool, defined: frozenset[str], asked: set[str], as_code: Callable[[], int]
) -> int:
    """The hits of `-e PATTERN --names`: one line per hit, or what `as_code` prints for the same search without
    --names, when the hit lines have more than SHORT_LIST characters and that leaves nothing out and is shorter. With
    CALL.signatures, which asks for no bodies, then only as many hit lines as are no longer are printed, and the lines
    of the others are named.
    """
    enclosing = innermost_defs(hits)
    if hits and enclosing is None:  # as present() answers when the search for functions fails
        return 2
    inner, _, more, all_defs = enclosing or ({}, set(), False, {})
    defining = defining_hits(hits, all_defs, defined)
    rows = []
    for path, number, text in sorted(hits, key=lambda hit: hit[:2] not in defining):  # stable
        d = inner.get((path, number))
        if d is None:
            holding = [d for d in all_defs.get(path, ()) if holds(d, number)]
            d = min(holding, key=lambda d: (d.last - d.first, -d.first, -d.line, -d.column)) if holding else None
        rows.append((path, number, text, d))
    left = left_out_hits(rows, defining, asked)
    code = 2 if failed or more else 0
    names = tried(functools.partial(hit_lines, rows, left, code))
    # Without the comparison, which takes as long as the search: a short list, which the code could not shorten by
    # much, and one whose hit lines alone are too long to be printed whole without --names.
    over = over_chars(max_chars() or MAX_CHARS)
    if len(names.text) <= SHORT_LIST or sum(len(text) + len(str(number)) + 2 for _, number, text in hits) > over:
        return adopted(names)
    full = tried(as_code)
    if full.whole and names.length > full.length:
        if not CALL.signatures:
            return adopted(full)
        named = CALL.named_files | asked
        # The largest number of hit lines that fits: hits that define a searched name first, then a hit of each
        # definition before further ones, the files in turn.
        turns: Counter = Counter()
        seen: set = set()
        keys = {}
        for i, (path, number, _, d) in enumerate(rows):
            if i not in left:
                key = (path, d.first, d.last) if d else (path, number)
                keys[i] = (rows[i][:2] not in defining, code_rank(path), key in seen, turns[path, key in seen], i)
                turns[path, key in seen] += 1
                seen.add(key)
        order = sorted(keys, key=keys.__getitem__)
        room = max(full.length // 4, 100)
        low, high = 0, len(order) - 1
        cut = functools.partial(hit_lines, code=code, room=room, named=named)
        names = tried(functools.partial(cut, rows, left.union(order)))
        while low < high:
            middle = (low + high + 1) // 2
            way = tried(functools.partial(cut, rows, left.union(order[middle:])))
            if way.length <= full.length:
                low, names = middle, way
            else:
                high = middle - 1
    return adopted(names)


def hit_lines(
    rows: list[tuple[str, int, str, Def | None]],
    left: set[int],
    code: int,
    room: int = MAX_CHARS,
    *,
    named: set[str] | None = None,
) -> int:
    """One line per hit, as `readdef -e PATTERN --names` prints them: path:line: name: text, with the name of
    the innermost definition that holds the hit — the function or method, or where no function holds the line,
    the class or statement around it; a hit in no definition keeps the bare path:line:text. The size limit and
    the line that says what it left out come from answer()'s cap, which counts hit lines. The `rows` of `left` are
    counted per file, in about `room` characters at most. With `named`, the files given by name, where the same search
    would leave them out again: of these, or of the files when they are few, the lines are named, as FILE:A-B that the
    next call takes. Returns `code`.
    """
    for i, (path, number, text, d) in enumerate(rows):
        if i not in left:
            print_hit(path, number, text, f"{path}:", d.name if d else "")
    if left:
        counts = Counter(rows[i][0] for i in sorted(left))
        ordered = dict(sorted(counts.items(), key=lambda item: (code_rank(item[0]), -item[1], item[0])))
        room = min(room, naming_room(min(max_chars() or MAX_CHARS, MAX_CHARS // BROAD_SHARE)))
        places = []
        if named is not None:
            spelled = [path for path in ordered if len(ordered) <= FEW_FILES or normalized(path) in named]
            for path in spelled[:FEW_FILES]:
                numbers = sorted(rows[i][1] for i in left if rows[i][0] == path)
                spans = covering(numbers, max(room // len(spelled[:FEW_FILES]) // 12, 1))
                lines = ",".join(f"{a}" if a == b else f"{a}-{b}" for a, b in spans)
                places.append(f"{next_call([(path, lines)])} ({ordered.pop(path)})")
        if ordered:
            places.append(counted_files(ordered, room))
        print(on_one_line(f"readdef: hits left out: {len(left)}, in: {', '.join(places)}"))
    return code


same_build("4d157cd6681ee167")
