"""Printing blocks, signatures and outline lines; it does not decide which definitions are meant."""

import contextlib
import io
import os
import sys
from bisect import bisect_left, bisect_right
from collections.abc import Iterable

from readdef_astgrep import C_SUFFIXES
from readdef_defs import EXPORT, leave_out_comments, outline
from readdef_files import CUT, code_rank, folder_counts, per_folder, set_apart
from readdef_find import continued, left_out, unbalanced
from readdef_limit import next_call, seen_line
from readdef_markdown import md_headings, md_lines, md_section, plain_title, release_key
from readdef_source import CLASS_LINES, blanked, has_definitions, header_of, literal_of, long_class, masked
from readdef_state import CALL, Def, Source, rev_display
from readdef_text import (
    as_argument,
    cannot_read,
    on_one_line,
    one_line_name,
    quoted,
    read_lines,
    said_path,
    same_build,
)

# The one candidate of a misspelled name that is not found is printed too (only_candidates()): at most ONLY_EACH
# characters of source for one, and ONLY_TOTAL over the call; a larger one is only named. Small, so that a candidate
# that is not wanted costs little next to the call it saves when it is. The one definition of a name asked for in the
# wrong place has neither limit: it is spelled as asked.
ONLY_EACH = 2_000
ONLY_TOTAL = 4_000


# The most characters that further requests add to the header of a block shown for several of them.
LABEL_CHARS = 200


# -e prints a block in part (its first lines or its heading, and CONTEXT lines on each side of each hit) when
# that leaves out at least SAVED lines.
CONTEXT = 3
SAVED = 25


def outline_lines(
    path: str, defs: list[Def], *, names_only: bool = False, marks: dict[Def, str] | None = None
) -> list[str]:
    """`== FILE`, then one line per definition of `defs` in `path`, in their order: its line range and header, a
    definition wholly inside another indented under it, so that a method stands under its class. A range is read as
    FILE:A-B. With `names_only` — a folder's files — the name alone, no signature. When the file cannot be read,
    the name alone.
    """
    if names_only:
        show = code = []
    else:
        try:
            show, code = blanked(path)
        except OSError:
            show = code = []
    # the path spelled as an argument, so a leading - or # gets ./ and FILE:A-B pastes back
    out = [f"== {as_argument(rev_display(defs[0].path))}"]
    # The spans that may hold the next one, each with how many definitions have it: on a line with thousands of
    # definitions there is still one span.
    holding: dict[tuple[int, int], int] = {}
    for d in defs:
        for over in [span for span in holding if span[1] < d.first]:
            del holding[over]
        own = d.first, d.last
        # `defs` is sorted by first line, so a holder starts no later; one span holds another only when it is larger.
        depth = sum(count for span, count in holding.items() if span[1] >= d.last and span != own)
        span = f"{d.first}" if d.first == d.last else f"{d.first}-{d.last}"
        header = header_of(path, show, code, d) if show else d.name
        line = f"{span} {'  ' * depth}{header}{marks.get(d, '') if marks else ''}"
        if line == out[-1]:  # as of two names of one statement, whose header is the same
            continue
        out.append(line)
        holding[own] = holding.get(own, 0) + 1
    return out


def md_outline_lines(path: str, asked: list[tuple[int, int]] | None = None) -> list[str] | None:
    """`== FILE`, then one line per heading of the Markdown file `path`: its section's range and the heading,
    indented by its level; with `asked`, of the sections that reach into those first and last lines. A heading that
    is a release by its version gets its whole section, subsections inside it. Nothing without such a heading. None,
    with the reason printed, when the file cannot be read.
    """
    try:
        lines = md_lines(path)
    except OSError as e:
        print(on_one_line(f"readdef: not searched: {said_path(rev_display(path))} ({e.strerror})"))
        return None
    headings = md_headings(lines)
    out = []
    for i, (n, level, text) in enumerate(headings):
        # A release heading gets its whole section, as `readdef VERSION FILE` prints it.
        (_, first, last), _ = md_section(path, lines, headings, i, whole=release_key(plain_title(text)) is not None)
        if asked is not None and not any(first <= b and a <= last for a, b in asked):
            continue
        span = f"{first}" if first == last else f"{first}-{last}"
        out.append(f"{span} {'  ' * (level - 1)}{lines[n].strip()}")
    return [f"== {as_argument(rev_display(path))}", *out] if out else []


def left_out_line(cap: int, left: list[tuple[str, str]], names: bool) -> str:
    """The line for the blocks the size limit left out: what they are and the command that outlines them, keeping
    the style they were shown in — --signatures when signatures were shown, since the automatic pick may switch
    to names — with the MCP form. `left` holds each one's path and, for a FILE:A-B, what follows the path; the path
    is spelled as an argument, so a leading - or # gets ./ and the MCP tool, which refuses a value that starts with
    -, accepts it. A list too long for its share of the limit becomes the folders with their counts, or when the
    files are all in one folder, as many of them as fit and the number of the others.
    """
    flag = "--names" if names else "--signatures"
    args = [quoted(as_argument(rev_display(path)) + spot) for path, spot in left]
    room = max(cap // 8, 200)
    start = f"readdef: over {cap} characters; not printed"
    end = f' (MCP: give them in "outline" with "style": "{flag[2:]}")\n'
    if len(" ".join(args)) <= room:
        return f"{start}, read next: --outline {flag} {' '.join(args)}{end}"
    if folders := folder_counts(per_folder([as_argument(rev_display(path)) for path, _ in left]), room):
        return f"{start}, {len(left)} files in: {folders}; read next: --outline {flag} with one of these folders{end}"
    shown = []
    for arg in args:
        if len(" ".join([*shown, arg])) > room and shown:
            break
        shown.append(arg)
    more = f" ({len(args) - len(shown)} more)" if len(args) > len(shown) else ""
    return f"{start}, read next: --outline {flag} {' '.join(shown)}{more}{end}"


def switched_note(cap: int) -> str:
    """The line printed when an automatic outline showed names instead of signatures for the size limit."""
    return (
        f"readdef: over {cap} characters with signatures; showing names instead;"
        ' for signatures add --signatures (MCP: "style": "signatures")\n'
    )


def block_chars(span: tuple[str, int, int], label: str) -> int | None:
    """The characters of the block of `span` as printed, its header with `label` and its numbered lines, None when
    its file cannot be read.
    """
    path, a, b = span
    try:
        lines = read_lines(path)[a - 1 : b]
    except (OSError, MemoryError):
        return None
    header = len(f"== {as_argument(rev_display(path))}:{a}-{b} ({label})\n")
    return header + sum(len(f"{i}:{line.removesuffix(chr(13))}\n") for i, line in enumerate(lines, a))


def shared_label(labels: tuple[str, ...], room: int) -> str:
    """The first of `labels`, as many of the others as add at most `room` characters, and how many are left out when
    there is room to say so.
    """
    first, *others = labels
    # No label is under 20 characters.
    for count in range(min(len(others), max(room, 0) // 20), -1, -1):
        added = "".join(f"; {label}" for label in others[:count])
        if left := len(others) - count:
            added += f"; and {left} more"
        if len(added) <= room:
            return first + added
    return first


def header_label(span: tuple[str, int, int], labels: tuple[str, ...]) -> str:
    """The text on the header of the block of `span`, shown for the requests of `labels`, one each: within
    LABEL_CHARS and, for a candidate, within ONLY_EACH and ONLY_TOTAL. Their not-found lines name them all.
    """
    room = LABEL_CHARS
    if span in CALL.chosen:
        room = min(room, ONLY_EACH - CALL.chosen[span], ONLY_TOTAL - sum(CALL.chosen.values()))
    text = shared_label(labels, room)
    if span in CALL.chosen:
        CALL.chosen[span] += len(text) - len(labels[0])
    return text


def class_outline(span: tuple[str, int, int], limit: int) -> tuple[str, int, int] | None:
    """For the block `span` of a class that has more than `limit` characters to print: the block of its header, with
    the list of its members noted in CALL.members, as FILE:LINE prints a long class. None for any other block.
    """
    path, a, b = span
    if b - a < CLASS_LINES or not has_definitions(path):
        return None
    if CALL.code_only:
        leave_out_comments([path])
    try:
        lines = read_lines(path)
    except (OSError, MemoryError):
        return None  # print_blocks() says so
    dropped = CALL.left_out.get(path, set())
    kept = (n for n in range(a, min(b, len(lines)) + 1) if n not in dropped)
    if sum(len(f"{n}:{lines[n - 1].removesuffix(chr(13))}\n") for n in kept) <= limit:
        return None
    with contextlib.redirect_stdout(io.StringIO()):  # the file has been searched: what is said of it is said
        outlined = outline([path])
    if outlined is None:
        return None
    defs = outlined[0].get(path, [])
    own = next((d for d in defs if d.last == b and d.first >= a), None)  # sorted: what holds another comes first
    if own is None or not (long := long_class(own, defs, lines)):
        return None
    end, members = long
    said = on_one_line(
        f"readdef: {own.name} runs to line {b}, too long to print whole; read a member as the FILE:LINE before its"
        f" name, other lines as {as_argument(rev_display(path))}:A-B:"
    )
    CALL.members[os.path.realpath(path), a, end] = [said, *members]
    return path, a, end


def trim_line_blocks(blocks: dict[tuple[str, int, int], list[str]], ranged: Iterable[tuple[str, int, int]]) -> None:
    """Take from each of `blocks`, those of FILE:LINE, the lines that a block of `ranged` has too at its start or end;
    one with none left goes. A list of members stays as it is, and so does a block with a range in its middle.
    What is left is noted in CALL.trimmed with the lines of the whole block.
    """
    for path, first, last in ranged:
        real = os.path.realpath(path)
        for key in [k for k in blocks if os.path.realpath(k[0]) == real and k != (path, first, last)]:
            _, a, b = key
            if (real, a, b) in CALL.members or b < first or a > last or (a < first and b > last):
                continue
            said = blocks.pop(key)
            whole = CALL.trimmed.pop((real, a, b), (a, b))
            a, b = (last + 1, b) if a >= first else (a, first - 1)
            if a <= b:
                blocks[key[0], a, b] = said
                CALL.trimmed[real, a, b] = whole


SUBHEADINGS = 10  # of a longer list, these many are said for a section that the cap cuts or leaves out


def alone(path: str, ref: str, tail: list[str]) -> list[str]:
    """The lines of `tail` as they are said without their block `ref` of the file `path`."""
    headings = [line for line in tail if line.startswith(f"{path}:")]  # of a Markdown section, its subheadings
    notes = [f"{ref} {line}" if line.startswith("in group ") else line for line in tail if line not in headings]
    if len(headings) > SUBHEADINGS:
        more = on_one_line(f"readdef: {len(headings) - SUBHEADINGS} more subheadings under {ref}")
        # shortcut: that pattern finds no underlined heading; say their lines if one is missed.
        headings[SUBHEADINGS:] = [f"{more}: rg -n '^ {{0,3}}#' -- {quoted(path)}"]
    return notes + headings


def signature_lines(spans: list[tuple[str, int, int]]) -> dict[tuple[str, int, int], list[str]]:
    """For each of the blocks `spans` that is a definition with a header, from its comment on: the lines that stand
    for its source, as --outline lists the definition and those inside it. A block without one, as a constant or a
    Markdown section, is not in the result.
    """
    spans = [span for span in spans if has_definitions(span[0])]
    if not spans:
        return {}
    with contextlib.redirect_stdout(io.StringIO()):  # the files have been searched: what is said of them is said
        outlined = outline(list(dict.fromkeys(path for path, _, _ in spans)))
    if outlined is None:
        return {}
    out = {}
    for path, a, b in spans:
        inside = [d for d in outlined[0].get(path, []) if a <= d.first and d.last <= b]
        own = next((d for d in inside if d.last == b), None)  # sorted: what holds another comes first
        if own is None:
            continue
        try:
            code = blanked(path)[1]
        except (OSError, MemoryError):
            continue  # print_blocks() says so
        # Code before the definition makes the block more than it: a constant that ends in a function, say.
        if not any(line.strip() and not EXPORT.match(line) for line in code[a - 1 : own.first - 1]):
            out[path, a, b] = outline_lines(path, inside)[1:]
    return out


def print_blocks(
    blocks: dict[tuple[str, int, int], bool],
    tails: dict[tuple[str, int, int], list[str]],
    doubt: set,
    ranges: set | frozenset = frozenset(),
    given: tuple[str, ...] = (),
    *,
    excerpts: dict[tuple[str, int, int], list[tuple[int, int]]] | None = None,
    labels: dict[tuple[str, int, int], tuple[tuple[str, ...], bool]] | None = None,
    code_first: bool = False,
    signatures: set | frozenset = frozenset(),
) -> bool:
    """Print the blocks, those of `blocks` that are True with their source; True when a file could not be read.

    A block in `ranges` gets no warning about its braces.
    A block in `doubt` gets the warning about its braces already when one of the two counts does not match.
    A block in `excerpts` is printed in part: only those runs of its lines, with `...` where lines are left out.
    A block in `signatures` that signature_lines() has is printed as those lines, under `== FILE`.
    With `given`, the real paths of all blocks, their files come in that order instead of by name. Without it,
    those of files that are set_apart() come last, and with `code_first` they come by code_rank() first.
    A block in `labels` has those texts on its header, as header_label() joins them; when True goes with them, the
    block was not asked for and comes after the others, so that a small cap leaves it out first.
    """
    failed = False
    braces: dict[str, tuple[list[str], set[int]]] = {}  # C and C++ file -> its code, the lines left out

    labels = labels or {}

    def place(block: tuple) -> tuple:
        return (
            labels.get(block[0], ("", False))[1],
            code_rank(block[0][0]) if code_first else 0,
            not given and set_apart(block[0][0]),
            given.index(os.path.realpath(block[0][0])) if given else 0,
            block[0],
        )

    if CALL.code_only:
        leave_out_comments(path for (path, _, _), source in blocks.items() if source)
    listings = signature_lines([span for span, source in blocks.items() if source and span in signatures])
    for (path, a, b), source in sorted(blocks.items(), key=place):
        label = f" ({header_label((path, a, b), labels[path, a, b][0])})" if (path, a, b) in labels else ""
        if not source:
            CALL.hits[sys.stdout.tell()] = rev_display(path), a, b, 0
            said = f" ({CALL.qualified[path, a, b]})" if (path, a, b) in CALL.qualified else ""
            print(f"== {as_argument(rev_display(path))}:{a}-{b}{said}{label}")
            continue
        try:
            # Split on "\n" only, as ast-grep counts lines: splitlines() also splits on a form feed.
            # surrogateescape keeps a byte that is not UTF-8 apart from a U+FFFD of the file.
            with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
                text = f.read()
        except (OSError, MemoryError) as e:
            print(f"readdef: cannot read {one_line_name(rev_display(path))}: {cannot_read(e)}")
            failed = True
            continue
        if printed_already((path, a, b), guess=labels.get((path, a, b), ("", False))[1]):
            continue
        start = sys.stdout.tell()
        runs_shown = (excerpts or {}).get((path, a, b))
        shown_path = rev_display(path)
        whole = f" excerpt, whole: {next_call([(shown_path, f'{a}-{b}')])}" if runs_shown else ""
        listing = listings.get((path, a, b))
        lines_of = "" if listing else f":{a}-{b}"  # each line of a listing has its own
        print(f"== {as_argument(shown_path)}{lines_of}{whole}{label}")
        above = []
        if not (CALL.code_only or listing) and (note := CALL.not_printed.get((path, a))):
            print(note)
            above.append(note)
        listed = CALL.members.get((os.path.realpath(path), a, b), [])
        tail = tails.get((path, a, b), [])
        suffix = os.path.splitext(path)[1][1:]
        real = os.path.realpath(path), a, b
        # Of a block that a range took lines from, the whole one is checked: a part of it need not be balanced.
        low, high = CALL.trimmed.get(real, (a, b))
        # A header that stands for a long class is cut on purpose.
        if not (listed or tail) and (path, a, b) not in ranges and suffix in C_SUFFIXES:
            if path not in braces:
                literal = literal_of(path)
                code = masked(text, literal)[1]
                braces[path] = code, set(left_out(code, continued(text, literal)))
            if unbalanced(*braces[path], low, high, any if (path, low, high) in doubt else all):
                why = "do not match: it may be cut short or run too long"
                print(f"readdef: the braces of this block {why}")
                above.append(f"readdef: the braces of {one_line_name(shown_path)}:{a}-{b} {why}")
        # A block that holds a node the grammar could not parse may be cut wrong. Not in C and C++: valid code there
        # has such nodes often, from macros and the like. A zero-width token of a missing bracket sits where the
        # grammar put it, which may be far from the mistake, so the line is named as near.
        if (path, a, b) not in ranges and suffix not in C_SUFFIXES:
            spans = CALL.syntax.get(os.path.realpath(path), [])
            if near := next((first for first, last in spans if first <= high and low <= last), None):
                why = f"does not parse near line {near}: it may be cut wrong"
                print(f"readdef: the code of this block {why}")
                above.append(f"readdef: the code of {one_line_name(shown_path)}:{a}-{b} {why}")
        body = sys.stdout.tell()
        lines = text.split("\n")
        shown_to = a - 1
        out_of_code, dropped = CALL.left_out.get(path, set()), 0
        for row in listing or []:
            print(row)
        upto = 0 if listing else CALL.asked_end.get(real, 0)
        core = 0
        for first, last in [] if listing else runs_shown or [(a, b)]:
            if a <= shown_to < first - 1:  # not before the first one, which has its number
                print("...")
            for i, t in enumerate(lines[first - 1 : last], first):
                if upto and not core and i > upto:
                    core = sys.stdout.tell()
                if i in out_of_code:
                    dropped += 1
                    continue
                t = t.removesuffix(chr(13))
                if len(t) > CUT and (path, a, b) in CALL.cut_blocks:
                    t = f"{t[:CUT]} [cut]"
                seen_line(shown_path, i, t)
                print(f"{i}:{t}")
            shown_to = last
        if runs_shown and shown_to < b:
            print("...")
        after = sys.stdout.tell()
        # Not asked for: a guess, and what a range left of the definition around a line, which gets the lines around it
        # when this is left out.
        guess = labels.get((path, a, b), ("", False))[1] or (real in CALL.trimmed and real not in CALL.asked_by)
        if guess:
            rank = (2,)
        elif real in CALL.numbered:
            rank = (0,)
        elif names := CALL.asked_by.get(real):
            rank = 1, CALL.places.get(names[0], len(CALL.places))
        else:
            rank = (1, len(CALL.places) + 1)
        for t in listed:
            print(t)
        members = sys.stdout.tell() if listed else 0  # FILE:LINE prints that list again
        for t in tail:
            print(t)
        if (path, a, b) in CALL.chosen and labels.get((path, a, b), ("", False))[1]:
            CALL.unasked.append((start, sys.stdout.tell()))
        below = alone(shown_path, f"{shown_path}:{a}-{b}", tail)
        CALL.sources.append(
            Source(
                start,
                body,
                sys.stdout.tell(),
                shown_path,
                a,
                b,
                members,
                above,
                below,
                bool(runs_shown or listing),
                "\0" in text,
                guess,
                dropped,
                bool(listing),
                rank,
                core,
                after,
                upto if core else 0,
                CALL.asked_by.get(real, ()),
                real in CALL.asked_whole,
            )
        )
    return failed


def printed_whole(span: tuple[str, int, int]) -> bool:
    """Whether a block that is printed whole holds all the lines of `span`."""
    path, a, b = span
    real = os.path.realpath(rev_display(path))
    return any(
        not s.excerpt and s.first <= a and b <= s.last and os.path.realpath(s.path) == real for s in CALL.sources
    )


def printed_already(span: tuple[str, int, int], *, guess: bool) -> bool:
    """Whether the block of `span`, a candidate or a block asked for that was also one, is printed already: a
    candidate (`guess`) when a source holds all its lines, a block asked for when it was printed as the candidate,
    which then counts as asked for.
    """
    if span not in CALL.chosen:
        return False
    path, a, b = span
    real = os.path.realpath(rev_display(path))
    for i, source in enumerate(CALL.sources):
        if source.excerpt or os.path.realpath(source.path) != real:
            continue
        if guess and source.first <= a and b <= source.last:
            return True
        if not guess and source.guess and (source.first, source.last) == (a, b):
            CALL.sources[i] = source._replace(guess=False)
            if (source.start, source.end) in CALL.unasked:
                CALL.unasked.remove((source.start, source.end))
            return True
    return False


def excerpts_of(
    hits: list[tuple[str, int, str]],
    blocks: set[tuple[str, int, int]],
    heads: dict[tuple[str, int, int], tuple[int, int]],
    more: dict[tuple[str, int, int], list[tuple[int, int]]] | None = None,
) -> dict[tuple[str, int, int], list[tuple[int, int]]]:
    """For each of `blocks` that is long compared with what `hits` need of it: the runs of its lines to print. Every
    hit in the block is in one, and so are the first lines or the heading of it and of each block of `heads` inside it,
    and the lines that `more` has for it.
    """
    numbers: dict[str, list[int]] = {}
    for path, number, _ in hits:  # sorted
        numbers.setdefault(path, []).append(number)
    found = {}
    for path, a, b in blocks:
        inside = [head for span, head in heads.items() if span[0] == path and a <= span[1] and span[2] <= b]
        if not inside:  # not read
            continue
        in_file = numbers[path]
        near = in_file[bisect_left(in_file, a) : bisect_right(in_file, b)]
        wanted = [
            *inside,
            *((max(n - CONTEXT, a), min(n + CONTEXT, b)) for n in near),
            *(more or {}).get((path, a, b), []),
        ]
        runs_shown: list[tuple[int, int]] = []
        for first, last in sorted(wanted):
            if runs_shown and first <= runs_shown[-1][1] + 2:  # `...` would take the room of the one line between
                runs_shown[-1] = runs_shown[-1][0], max(runs_shown[-1][1], last)
            else:
                runs_shown.append((first, last))
        if b - a + 1 - sum(last - first + 1 for first, last in runs_shown) >= SAVED:
            found[path, a, b] = runs_shown
    return found


same_build("4d157cd6681ee167")
