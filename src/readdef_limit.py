"""Fitting the output limit and saying what is left out; it finds nothing."""

import contextlib
import io
import itertools
import os
import re
import sys
from bisect import bisect_left, bisect_right
from collections import Counter, namedtuple
from collections.abc import Callable, Iterable, Sequence

from readdef_defs import AROUND, leave_out_comments, near_by
from readdef_files import (
    CUT,
    counted_files,
    reads_as_support,
    set_apart,
)
from readdef_state import CALL, Source, Wanted, noted, renewed, rev_display, revs_spelled
from readdef_text import (
    add_span,
    as_argument,
    in_spans,
    lazy,
    line_spans,
    normalized,
    one_line_name,
    quoted,
    same_build,
    shown,
    slashed,
    without,
)

# A harness may replace a longer result by its start and a file path: Claude Code does that above 30,000 characters.
# The default leaves room for another command in the same step.
MAX_CHARS = 24_000
# The block that crosses the limit is still finished when the output stays within this many characters, and nothing
# follows it, so that the last lines of a definition or file cost no second call. It is below the 30,000 at which
# Claude Code replaces a Bash result. An env-set READDEF_MAX_CHARS is not gone past for it, and hit lines, messages and
# the outline of a folder or glob stay within the normal limit.
OVER_CHARS = 29_000


def want_lines(wanted: list[tuple[str, int, int, int, str]]) -> None:
    """Keep the lines asked for in CALL.wanted, so that capped() can print those that no block prints."""
    if CALL.code_only:
        leave_out_comments(path for path, *_ in wanted)
    files: dict[str, list[str] | None] = {}  # None for a binary file
    for path, line, first, last, told in wanted:
        if path not in files:
            try:
                with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
                    text = f.read()
            except (OSError, MemoryError):
                continue  # said where the file was read for its blocks
            files[path] = None if "\0" in text else text.split("\n")
        out = CALL.left_out.get(path, set())
        if line in out:  # a comment with --code: the nearest line of code, which its block or window holds
            near = (*range(line + 1, last + 1), *range(line - 1, first - 1, -1))
            line = next((n for n in near if n not in out), 0)
        if line and files[path] is not None:
            CALL.wanted.append(Wanted(rev_display(path), line, first, last, told, files[path], out))


SPANS = 10  # of the lines with replaced characters, at most these many runs are named


def seen_line(path: str, number: int, text: str) -> None:
    """Note in CALL.replaced that line `number` of `path`, printed next as `text`, has bytes that are not UTF-8."""
    if shown(text) != text:
        CALL.replaced[sys.stdout.tell()] = path, number


def note_of(path: str, spans: list[tuple[int, int]], count: int | None = None) -> str:
    """The line that says that characters are replaced in the lines `spans` of `path`. With `count`, the number of
    those lines, `spans` needs to hold only the first SPANS runs.
    """
    lines = ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in spans[:SPANS])
    if count is None:
        count = sum(b - a + 1 for a, b in spans)
    if more := count - sum(b - a + 1 for a, b in spans[:SPANS]):
        lines += f" and {more} more"
    return f"readdef: not UTF-8: {one_line_name(path)}, replaced characters in lines {lines}\n"


def replaced_note() -> str:
    """For each file in CALL.replaced, a line that says in which of its lines characters are replaced."""
    files: dict[str, list[int]] = {}
    for path, number in CALL.replaced.values():
        files.setdefault(path, []).append(number)
    return "".join(note_of(path, line_spans(numbers)) for path, numbers in files.items())


def note_growth(noted: dict[str, tuple[list, int]], starts: Iterable[int]) -> tuple[int, dict[str, set[int]]]:
    """How many characters the note of replaced characters grows when the lines that start at `starts` of the output
    are printed too, and the numbers of those of them with replaced characters by file, for note_added(). `noted`
    has, by file, the runs of the lines that are printed and how many lines these are.
    """
    added: dict[str, set[int]] = {}
    for path, number in (CALL.replaced[at] for at in starts if at in CALL.replaced):
        added.setdefault(path, set()).add(number)
    grown = 0
    # Not all runs are gone through: that would take quadratic time for a block with many such lines.
    for path, numbers in added.items():
        spans, count = noted.get(path, ([], 0))
        # The first SPANS runs then are made of these: each new line joins at most two runs into one.
        head = line_spans(numbers, spans[: SPANS + len(numbers)])
        total = count + sum(not in_spans(spans, n) for n in numbers)
        grown += len(note_of(path, head, total)) - (len(note_of(path, spans, count)) if count else 0)
    return grown, added


def note_added(noted: dict[str, tuple[list, int]], added: dict[str, set[int]]) -> None:
    """Put into `noted` the lines `added`, as note_growth() gives them."""
    for path, numbers in added.items():
        spans, count = noted.get(path, ([], 0))
        for n in numbers:
            if in_spans(spans, n):
                continue
            i = bisect_right(spans, (n, sys.maxsize))
            low = i - 1 if i and spans[i - 1][1] == n - 1 else i  # the run that `n` goes on
            high = i + 1 if i < len(spans) and spans[i][0] == n + 1 else i  # past the run that goes on from `n`
            spans[low:high] = [(spans[low][0] if low < i else n, spans[i][1] if high > i else n)]
            count += 1
        noted[path] = spans, count


def unprinted(start: int, end: int) -> None:
    """Take from CALL.replaced the lines from `start` up to `end` of the output, which are not printed."""
    for at in [at for at in CALL.replaced if start <= at < end]:
        del CALL.replaced[at]


# What a way to print something gave, see tried(): CALL as it then was, what it added to the output, the exit code,
# the characters of the whole output with it within the limit, and whether the limit and print_listed() left nothing
# of it out.
Tried = namedtuple("Tried", "call text code length whole")


def tried(print_it: Callable[[], int]) -> Tried:
    """print_it() after what the call has printed so far, on a copy of CALL and of the output: adopted() takes it
    over, and without that nothing of it stays.
    """
    real = noted()
    assert isinstance(sys.stdout, io.StringIO)  # answer() buffers the output
    before = sys.stdout.getvalue()
    out = Printed()
    io.StringIO.write(out, before)
    renewed(real.copied())
    try:
        with contextlib.redirect_stdout(out):
            code = print_it()
        call, text = noted(), out.getvalue()
        renewed(call.copied())  # capped() takes the lines that it cuts out of CALL.replaced
        cap = max_chars() or MAX_CHARS
        note = replaced_note()
        shown_text = capped(text, CALL.sources, cap, over_chars(cap))
        whole = not call.hits_left and shown_text == text + note
    finally:
        renewed(real)
    return Tried(call, text[len(before) :], code, len(shown_text), whole)


def adopted(way: Tried) -> int:
    renewed(way.call)
    sys.stdout.write(way.text)
    return way.code


def next_call(refs: list[tuple[str, str]]) -> str:
    """The arguments of a call that prints `refs`, each a file and its line or lines, the file spelled as an
    argument so a leading - or # gets ./."""
    files: dict[str, list[str]] = {}
    for path, lines in refs:
        files.setdefault(path, []).append(lines)
    return " ".join(quoted(f"{as_argument(rev_display(path))}:{','.join(lines)}") for path, lines in files.items())


def naming_room(cap: int) -> int:
    """What a list of what is not printed may take of the limit."""
    return max(cap // 4, 200)


def some_of_next_call(refs: list[tuple[str, str]], room: int) -> str:
    """next_call(refs) in about `room` characters: as many of `refs` as fit, at least one, and how many more there
    are, in how many files.
    """
    taken = 0
    size = 0
    files: set[str] = set()
    for path, lines in refs:
        size += len(lines) + 1 if path in files else len(next_call([(path, lines)])) + 1
        if size > room and taken:
            break
        files.add(path)
        taken += 1
    said = next_call(refs[:taken])
    if taken == len(refs):
        return said
    others = len({path for path, _ in refs[taken:]})
    return f"{said} (and {len(refs) - taken} more in {others} file{'s' if others > 1 else ''})"


def binary_lines(path: str, first: int, last: int) -> str:
    """What is said of lines that are not printed of a file with a NUL byte, which FILE:A-B takes as binary."""
    path = rev_display(path)
    file = quoted(f"./{path}" if path.startswith("-") else path)  # sed reads a leading "-" as an option
    return f"not printed, and the file has a NUL byte: read them with sed -n '{first},{last}p' {file}"


def said_once(notes: Iterable[str]) -> str:
    return "".join(f"{note}\n" for note in dict.fromkeys(notes))


def notes_of(sources: list[Source]) -> list[str]:
    return [note for s in sources for note in (*s.above, *s.below)]


def lines_of(source: Source, block: str) -> list[tuple[int, int]]:
    """The runs of the lines of the file that `block`, what is printed of `source`, has."""
    if source.listing or not block:
        return []
    if source.excerpt:
        return line_spans(int(n) for n in re.findall(r"^(\d+):", block, re.MULTILINE))
    for line in reversed(block.split("\n")):  # cut, it ends before `last`
        if (number := line.partition(":")[0]).isdigit():
            return [(source.first, int(number))]
    return []


def refs_of(sources: list[Source], done: dict[str, list[tuple[int, int]]]) -> list[tuple[str, str]]:
    """What to read next of `sources`, each a file and its line or lines: none of the lines of `done`, the runs printed
    of each file, and none twice.
    """
    named = {path: list(spans) for path, spans in done.items()}
    refs = []
    for s in sources:
        spans = named.setdefault(normalized(s.path), [])
        if s.binary:
            continue
        # A long class with its members is what FILE:LINE prints, not FILE:A-B.
        if s.members:
            # Asked for by a line, the list is not what another block with that line answers.
            if s.rank == (0,) or without(s.first, s.first, spans):
                refs.append((s.path, f"{s.first}"))
                add_span(spans, s.first, s.first)
            continue
        for a, b in without(s.first, s.last, spans):
            refs.append((s.path, f"{a}-{b}"))
        add_span(spans, s.first, s.last)
    return refs


class Said(str):
    """Lines on what is not printed, which end in the next call, `calls`, "" without one."""

    calls = ""


def said_of(text: str, calls: str) -> Said:
    said = Said(text)
    said.calls = calls
    return said


def not_printed(
    cap: int, sources: list[Source], done: dict, lines: Sequence[Wanted] = (), room: int = sys.maxsize
) -> str:
    """What is said of the sources that are not printed, then the line that names them, or "". The lines of `done`
    are not named. Of `lines`, those that no source has are named on that line too, before the sources. That line
    takes about `room` characters at most.
    """
    has: dict[str, list[tuple[int, int]]] = {path: list(spans) for path, spans in done.items()}
    for s in sources:
        if not s.members:
            add_span(has.setdefault(normalized(s.path), []), s.first, s.last)
    alone = []
    for w in lines:
        spans = has.setdefault(normalized(w.shown), [])
        if not in_spans(spans, w.line):
            alone.append((w.shown, f"{w.line}"))
            add_span(spans, w.line, w.line)
    if not sources and not alone:
        return ""
    said = [
        f"{over_limit(cap)}; {binary_lines(s.path, s.first, s.last)}"
        for s in sources
        if s.binary and without(s.first, s.last, done.get(normalized(s.path), []))
    ]
    calls = ""
    if refs := alone + refs_of(sources, done):
        calls = some_of_next_call(refs, min(naming_room(cap), room))
        said.append(f"{over_limit(cap)}; not printed, read next: {calls}")
    return said_of(some_notes(notes_of(sources), cap) + "".join(f"{line}\n" for line in said), calls)


def over_limit(cap: int) -> str:
    """The start of a line about the size limit. `cap` is the room for the output, which is less than the limit of
    the call where lines about plug-ins follow it.
    """
    return f"readdef: over {CALL.limit or cap} characters"


def absent(missed: list[Source], printed: Iterable[Source], done: dict[str, list[tuple[int, int]]]) -> list[str]:
    """The NAMEs of `missed` that have no definition in `printed`, nor one with a line in `done`."""
    there = {name for s in printed for name in s.names}
    for s in missed:
        if without(s.first, s.last, done.get(normalized(s.path), [])) != [(s.first, s.last)]:
            there.update(s.names)
    return list(dict.fromkeys(name for s in missed for name in s.names if name not in there))


def add_asked_names(said: str, missed: list[str], room: int) -> str:
    """`said` with the `missed` NAMEs, of which nothing is printed, before its last call to read next, as many as
    `room` holds. The call stays last, so that it can be taken as it is.
    """
    # Where the call starts is not looked for in `said`: a file name can hold the words before it.
    calls = getattr(said, "calls", "")
    tail = f"not printed, read next: {calls}\n"
    found = bool(calls) and said.endswith(tail)
    before = said[: -len(tail)] if found else ""
    names = dict.fromkeys(map(shown, missed))
    room -= len(" and 999 more")
    taken: list[str] = []
    for name in names:
        room -= len(name) + 2
        if room < 0:
            break
        taken.append(name)
    if not (found and taken):
        return said
    more = f" and {len(names) - len(taken)} more" if len(taken) < len(names) else ""
    return f"{before}not printed: {', '.join(taken)}{more}; read next: {calls}\n"


def some_notes(notes: list[str], cap: int) -> str:
    """said_once(notes) while it fits in naming_room(cap), and the number of the notes left out."""
    lines = said_once(notes).splitlines(keepends=True)
    # More than for the names of places: what is said of one block, such as its subheadings, is kept whole.
    room = max(cap // 2, 1000)
    taken = 0
    while taken < len(lines) and len(lines[taken]) <= room:
        room -= len(lines[taken])
        taken += 1
    left = len(lines) - taken
    return "".join(lines[:taken]) + (f"{over_limit(cap)}; lines of messages left out: {left}\n" if left else "")


# The most characters that hits_left() takes for lines to read next: further line numbers are not worth their room.
NAMED_LINES = 1000


def hits_left(hits: list[tuple[str, int, int, int]], room: int, cap: int) -> str:
    """The line that names the places of CALL.hits in `hits`, which are not printed: their first lines as arguments for
    the next call, as far as `room` and NAMED_LINES allow, and per file the number of those whose lines do not fit or
    are not known. Of very many such files, their folders are named instead, or in one folder the files that fit and how
    many more there are.
    """
    lines: dict[str, list[int]] = {}
    firsts: dict[str, list[int]] = {}  # path -> the first line of each of `hits` that its `lines` are of
    counts: Counter = Counter()
    for path, first, last, count in hits:
        counts[path] += 0 if first else count
        if first:
            lines.setdefault(path, []).extend(range(first, last + 1))
            firsts.setdefault(path, []).append(first)
    # One call has hit lines (-e) or definitions listed without their source (a NAME), never both.
    listed = any(first and not count for _, first, _, count in hits)
    what, number = ("definitions", "definitions") if listed else ("hit lines", "hits")
    said = [f"{over_limit(cap)}; {what} not printed"]
    room -= len(said[0]) + len("; read next: ")  # the fixed words of the line
    runs = {path: line_spans(numbers) for path, numbers in lines.items()}
    every = {path: [f"{a}-{b}" for a, b in spans] for path, spans in runs.items()}
    named = NAMED_LINES
    kept = 0  # for the files that are counted, when some will be
    length = sum(len(next_call([(path, ",".join(spans))])) + 1 for path, spans in every.items())
    if any(counts.values()) or length > min(room, named):
        kept = max(min(naming_room(cap), room // 2), 0)
    places: list[str] = []
    for path, spans in every.items():
        taken = 0
        size = len(next_call([(path, spans[0])]))
        while taken < len(spans) and size < min(room - kept, named):
            taken += 1
            size += len(spans[taken]) + 1 if taken < len(spans) else 0
        if taken:
            place = next_call([(path, ",".join(spans[:taken]))])
            places.append(place)
            room -= len(place) + 1
            named -= len(place) + 1
        if taken < len(spans):
            after = runs[path][taken - 1][1] if taken else 0
            counts[path] += sum(first > after for first in firsts[path])
    if places:
        said.append(f"read next: {' '.join(places)}")
    if rest := {path: count for path, count in counts.items() if count}:
        said.append(f"number of {number} in: {counted_files(rest, max(room - 50, 150))}")
    return "; ".join(said) + "\n"


def shortened(
    messages: list[str], starts: list[int], room: int, cap: int, *, noted: dict, asked_size: int
) -> tuple[list[str], str, Callable[[dict], str]]:
    """`messages`, which start at `starts` in the output, in at most `room` characters, in whole lines, those of
    readdef before any other such as hit lines; then the lines that name the hits and count the other lines that are
    left out. `room` also holds the note of the lines kept with replaced characters; `noted` gets their runs.
    With blocks of `asked_size` characters asked for by a line or a NAME, the hit lines that nothing asked for, those
    of CALL.pattern_span, take only what these and the other messages leave of `cap`.
    The third value makes those last lines again without the hits in lines that are printed elsewhere.
    """
    lines = [
        (i, m[0], CALL.hits.get(start + m.start()), start + m.start())
        for i, (start, message) in enumerate(zip(starts, messages, strict=True))
        for m in re.finditer(r"[^\n]*\n|[^\n]+", message)
    ]
    cost, added = note_growth(noted, [at for _, _, _, at in lines])
    start, end = CALL.pattern_span
    unasked = {at for _, _, hit, at in lines if hit and asked_size and start <= at < end}
    extra = sum(len(line) for _, line, _, at in lines if at in unasked)
    spare = cap - asked_size - (sum(map(len, messages)) - extra)
    if sum(map(len, messages)) + cost <= room and (not extra or extra <= spare):
        note_added(noted, added)
        return messages, "", lambda done: ""
    room -= 100  # the line that counts
    hits = [hit for _, _, hit, _ in lines if hit]
    # For the line that names the places, at most half.
    named_in = min(room, spare - 100) if unasked else room
    named = min(len(hits_left(hits, sys.maxsize, cap)), max(named_in // 2, 0)) if hits else 0
    room -= named
    spare -= named + 100
    kept = set()
    full = False  # then no later hit line goes in: none stands under the heading of another block
    for n in sorted(range(len(lines)), key=lambda n: (not lines[n][1].startswith("readdef: "), n)):
        _, line, hit, at = lines[n]
        cost, added = note_growth(noted, (at,))
        if len(line) + cost <= room and not (hit and full) and (at not in unasked or len(line) + cost <= spare):
            kept.add(n)
            room -= len(line) + cost
            spare -= len(line) + cost if at in unasked else 0
            note_added(noted, added)
        elif hit:
            full = True
    said = [
        "".join(line for n, (i, line, _, _) in enumerate(lines) if i == at and n in kept) for at in range(len(messages))
    ]
    left = [hit for n, (_, _, hit, _) in enumerate(lines) if n not in kept]
    for n, (_, _, _, at) in enumerate(lines):
        if n not in kept:
            CALL.replaced.pop(at, None)
    gone = [hit for hit in left if hit and (hit[1] or hit[3])]
    others = left.count(None)
    counted = f"{over_limit(cap)}; lines of messages left out: {others}\n" if others else ""

    def last(done: dict) -> str:
        hits = [h for h in gone if not h[1] or without(h[1], h[2], done.get(normalized(h[0]), []))]
        # It names the next call, so nothing of these lines follows it.
        return counted + (hits_left(hits, named, cap) if hits else "")

    return said, last({}), last


def line_of(printed: list[str]) -> int:
    """The number of the last line of a file among `printed`, lines of an excerpt; 0 without one."""
    return next((int(line.partition(":")[0]) for line in reversed(printed) if line != "..."), 0)


def headed(block: str, source: Source, last: int) -> str:
    """`block`, the output of `source` printed up to line `last` alone, with that range in its header."""
    header = f"== {as_argument(source.path)}:{source.first}-"
    return block.replace(f"{header}{source.last}", f"{header}{last}", 1)


def cut_source(
    text: str, source: Source, others: list[Source], cap: int, room: int, *, noted: dict, done: dict
) -> tuple[str, str]:
    """The start of `source`, as many of its lines as fit in `room` with their note of replaced characters, and at
    least one, so that each next call gets further; and the line that says what is not printed. `noted` as in
    shortened(); `done` are the runs of lines of each file that are printed elsewhere:
    the source is cut before them.
    """
    head = text[source.start : source.body]
    count = source.last - source.first + 1 - source.dropped  # the lines of the file; a list of members may follow
    lines = text[source.body : source.members or source.end].split("\n")[:-1]
    if source.excerpt:  # lines of the file and `...`; nothing follows them
        count = len(lines)
    if not source.members:
        del lines[count:]  # what follows them is said as `below`
    notes = some_notes([*source.below, *notes_of(others)], cap)
    room -= len(head) + len(notes)
    everything = [source, *others]
    # Beside a block asked for, of the blocks that nothing asked for only the places that the lines leave room for are
    # named. In a call that asked by pattern alone, every block counts the same.
    asked = [source, *(s for s in others if was_asked(s) or not was_asked(source))]
    reserved = len(some_of_next_call(refs_of(asked, {}), naming_room(cap)))
    room -= reserved + 120  # and the line's words
    room -= sum(len(binary_lines(s.path, s.first, s.last)) for s in everything if s.binary)
    if source.members:
        room -= len(source.path) + 60  # the words that name the whole class
    n, at = 0, source.body
    elsewhere = done.get(normalized(source.path), [])
    # The number of the file's line in the printed line `i`, and of the last one before it.
    numbered = source.excerpt or source.dropped  # their numbers are not one after the other
    number = (lambda i: line_of(lines[: i + 1])) if numbered else (lambda i: source.first + i)
    while n < len(lines):
        cost, added = note_growth(noted, (at,))
        if len(lines[n]) + cost >= room or (n and elsewhere and not source.listing and in_spans(elsewhere, number(n))):
            break
        room -= len(lines[n]) + 1 + cost
        note_added(noted, added)
        at += len(lines[n]) + 1
        n += 1
    what, calls = [], ""
    if not n and lines:  # none of a range that is all comments, with --code
        room -= note_growth(noted, (at,))[0]  # the first line is printed all the same, with its note
        limit = max(room, cap // 2, 80)  # so that a very small cap leaves its number and short lines
        if len(lines[0]) >= limit:
            what.append(f"line {number(0)} is cut")
            lines[0] = f"{lines[0][: max(limit - 7, 0)]} [cut]"
        n = 1
    unprinted(source.body + sum(len(line) + 1 for line in lines[:n]), source.end)  # only a cut first line is longer
    if lines and shown(lines[0]) == lines[0]:  # the cut can take the replaced characters
        CALL.replaced.pop(source.body, None)
    # What is in this block is above, or in the lines of it that are named to read next.
    seen = {path: list(spans) for path, spans in done.items()}
    mine = seen.setdefault(normalized(source.path), [])
    if not source.listing:
        for a, b in lines_of(source._replace(excerpt=True), "".join(f"{line}\n" for line in lines[:n])):
            add_span(mine, a, b)
    unread = [binary_lines(s.path, s.first, s.last) for s in others if s.binary]
    rest: list[tuple[str, str]] = []  # of this source
    if n < count and source.listing:
        # A line of the list starts with the lines of its definition: the next call reads from the first left out.
        at_line = re.match(r"\d+", lines[n])
        what.append("the list of definitions is cut")
        rest = [(source.path, f"{at_line[0] if at_line else source.first}-{source.last}")]
        add_span(mine, int(at_line[0]) if at_line else source.first, source.last)
    elif n < count:
        head = headed(head, source, number(n - 1))
        what.append(f"cut after line {number(n - 1)}")
        # A plain range prints every line, so it starts at the first one that is not printed here.
        shown_lines = [line.partition(":")[0] for line in lines[:n]]
        missed = next((i for i, at in enumerate(shown_lines) if at != str(source.first + i)), n)
        if source.dropped and not source.excerpt:  # a comment left out is not a line to read next
            missed = number(n - 1) + 1 - source.first
        if source.binary:
            unread.insert(0, binary_lines(source.path, source.first + missed, source.last))
        else:
            left = without(source.first + missed, source.last, mine)
            rest = [(source.path, f"{a}-{b}") for a, b in left]
            add_span(mine, source.first + missed, source.last)
    what += unread
    after = max(n, count + 1)  # past the lines of the file and the line that heads a list of members
    if len(lines) > after:  # only such a list goes on there
        end = lines[count].partition(" runs to line ")[2].partition(",")[0]  # the class's last line, see around()
        whole = next_call([(source.path, f"{source.first}-{end}")])
        what.append(f"lines of the list of members left out: {len(lines) - after}, of the class {whole}")
    if refs := rest + refs_of(others, seen):
        most = naming_room(cap)
        if len(asked) < len(everything):  # as few as one of those places, when there is no room
            named = rest + refs_of(asked[1:], seen)
            most = min(most, max(len(next_call(named)) + 1 if named else 0, reserved + room))
        calls = some_of_next_call(refs, most)
        what.append(f"not printed, read next: {calls}")
    said = "; ".join([over_limit(cap), *what]) + "\n" if what else ""
    return head + "".join(f"{line}\n" for line in lines[:n]), said_of(notes + said, calls)


def first_kept(sources: list[Source], i: int, room: int) -> tuple:
    """The rank of sources[i]: that of a block which holds lines given by number when it holds some and fits in `room`
    with all the other such lines, so that the one block answers both.
    """
    source = sources[i]
    if source.rank == (0,) or source.excerpt:
        return source.rank
    numbered = [s for s in sources if s.rank == (0,)]
    inside = [s for s in numbered if s.path == source.path and source.first <= s.first and s.last <= source.last]
    others = sum(s.end - s.start for s in numbered if s not in inside)
    return (0,) if inside and source.end - source.start + others <= room else source.rank


# A block of at most 1/SMALL_SHARE of the limit is small: 2,400 characters of 24,000, about 50 lines of code. Small
# blocks take their room before large ones, as a large one would else push out several that cost far less.
SMALL_SHARE = 10


def ranks_as_test(path: str, typed: set[str]) -> bool:
    """set_apart(), or a test file that a glob gave: it is not one of the `typed` arguments."""
    if set_apart(path):
        return True
    path = normalized(path)
    if path in typed or path not in CALL.named_files:
        return False
    if os.path.isabs(path):  # outside the current folder, only its own name says what it is
        below = path.removeprefix(slashed(os.getcwd()).rstrip("/") + "/")
        path = os.path.basename(path) if below == path else below
    return reads_as_support(path)


def small_first(sources: list[Source], kept_as: list[tuple], ranked: list[int], cap: int) -> list[int]:
    """The order in which `sources` take room: `ranked`, their order by `kept_as`, but for this. Lines given by number
    come first, then the blocks asked for by name, then the other blocks, then the guesses. Of the named ones, the
    first definition of each name comes before the further ones. Then source comes before tests, and then the small
    blocks before the large ones. Of the lines given by number, those asked for first stay first; after all of these,
    so does the first-ranked of the other blocks.
    """
    if not ranked:
        return ranked

    def asked_at(i: int) -> int:  # of lines given by number, whose rank does not say which were asked first
        s = sources[i]
        words = f"{s.path}:{s.first}-{s.upto or s.last}", f"{s.path}:{s.first}"
        return min(CALL.places.get(word, len(CALL.places)) for word in words)

    typed = {normalized(word) for word in CALL.places}
    apart = [kept_as[i][0] == 1 and ranks_as_test(s.path, typed) for i, s in enumerate(sources)]
    leading: dict[str, int] = {}  # name -> its first definition, one in source if it has such
    for i in sorted(ranked, key=lambda i: (kept_as[i], apart[i])):
        if kept_as[i][0] == 1:
            for name in sources[i].names:
                leading.setdefault(name, i)
    firsts = set(leading.values())
    numbered = [i for i in ranked if kept_as[i] == (0,)]
    head = {min(numbered, key=asked_at)} if numbered else set()
    if others := [i for i in ranked if kept_as[i] != (0,)]:
        head.add(min(others, key=lambda i: (kept_as[i], apart[i])))

    def turn(i: int) -> tuple:
        s = sources[i]
        named = kept_as[i][0] == 1 and bool(s.names)
        large = (s.core if s.upto else s.end) - s.start > cap // SMALL_SHARE
        return kept_as[i][0], not named, named and i not in firsts, apart[i], large

    return sorted(ranked, key=lambda i: (kept_as[i] != (0,), i not in head, *turn(i)))


def was_asked(source: Source) -> bool:
    """Whether a line number, a NAME or a file asked for the block, not only a pattern or a caller search."""
    return source.whole or source.rank == (0,) or (source.rank[0] == 1 and bool(source.names))


def capped(text: str, sources: list[Source], cap: int, over: int = 0, *, asked: bool = False) -> str:
    """`text`, the output of a call, in at most `cap` characters: its messages, and each of its `sources` that fits
    whole in the room they leave, in their order. The first source that crosses `cap` is still printed whole when the
    output then has at most `over` characters, and no source follows it. What is said of the others follows, and a
    last line names them. When none fits, the first is cut. replaced_note() is of the lines that are printed.
    With `asked`, the lines of CALL.wanted that no source prints are printed after the sources. These take no room from
    a source that fits whole: they get what the others leave of `over`, at most seven eighths of `cap`, and those
    that do not fit are named to read next. A source that is cut leaves them their room.
    """
    starts = sorted(CALL.replaced)

    def replaced_in(a: int, b: int) -> list[int]:
        return starts[bisect_left(starts, a) : bisect_left(starts, b)]

    def windows(done: dict, most: int, first: bool) -> tuple[str, dict[str, list[tuple[int, int]]]]:
        if not asked:
            return "", {}
        missing = [w for w in CALL.wanted if not in_spans(done.get(normalized(w.shown), []), w.line)]
        return asked_windows(missing, done, cap, notes_of(sources), most, first=first) if missing else ("", {})

    keys = [(normalized(s.path), s.first, s.last) for s in sources]
    paths = {s.start: key[0] for s, key in zip(sources, keys, strict=True)}
    # The lines of each block, and of each part of one, are read once: this is asked for each block again.
    read: dict[tuple[int, int], list[tuple[int, int]]] = {}

    def runs_of(source: Source, block: str) -> list[tuple[int, int]]:
        if (source.start, len(block)) not in read:
            read[source.start, len(block)] = lines_of(source, block)
        return read[source.start, len(block)]

    def add_lines(done: dict, source: Source, block: str) -> None:
        spans = done.setdefault(paths[source.start], [])
        for a, b in runs_of(source, block):
            add_span(spans, a, b)

    def done_by(blocks: Iterable[tuple[Source, str]], also: dict) -> dict[str, list[tuple[int, int]]]:
        done: dict[str, list[tuple[int, int]]] = {}
        for path, spans in also.items():
            for a, b in spans:
                add_span(done.setdefault(path, []), a, b)
        for source, block in blocks:
            add_lines(done, source, block)
        return done

    def spared_to(s: Source) -> int:
        """The last line that other blocks must print, from its first on, so that `s` is left out: 0 for one that is
        never left out for that. A long class asked for by name goes with its header; asked for by a line, only with
        the whole class, as the list of its members says more than the header. A block asked for by number goes with
        its lines.
        """
        if not s.members:
            return s.last if s.rank == (0,) else 0
        if s.rank != (0,):
            return s.last
        end = re.search(r"^readdef: .* runs to line (\d+),", text[s.body : s.members], re.MULTILINE)
        return int(end[1]) if end else s.last

    def shown_elsewhere(printed: list[str]) -> set[int]:
        """The long classes whose header, and the blocks asked for by number whose lines, other blocks print."""
        runs_in: dict[str, list[tuple[int, int, int]]] = {}  # path -> first line, last line and source of each run
        for j, (o, block) in enumerate(zip(sources, printed, strict=True)):
            if block and not o.members:
                runs_in.setdefault(keys[j][0], []).extend((a, b, j) for a, b in runs_of(o, block))
        reached: dict[str, list[int]] = {}  # path -> the last line that the runs up to each one come to
        for path, of in runs_in.items():
            of.sort()
            reached[path] = list(itertools.accumulate((b for _, b, _ in of), max))
        found: set[int] = set()
        for i, s in enumerate(sources):
            if not (last := spared_to(s)):
                continue
            path = keys[i][0]
            of = runs_in.get(path, [])
            line = s.first  # the first one not found in another block
            for n in range(bisect_left(reached.get(path, []), s.first), len(of)):
                a, b, j = of[n]
                if a > line or line > last:
                    break
                if j != i and j not in found:
                    line = max(line, b + 1)
            if line > last:
                found.add(i)
        return found

    everything = [text[s.start : s.end] for s in sources]
    spared = shown_elsewhere(everything)
    shown_whole = [(s, "" if i in spared else b) for i, (s, b) in enumerate(zip(sources, everything, strict=True))]
    most = cap - cap // 8  # the most the lines around take
    extra_text = windows(done_by(shown_whole, {}), most, True)[0]
    if len(text) + len(extra_text) - sum(len(everything[i]) for i in spared) + len(replaced_note()) <= cap:
        for i in sorted(spared, reverse=True):
            for at in replaced_in(sources[i].start, sources[i].end):
                del CALL.replaced[at]
            text = text[: sources[i].start] + text[sources[i].end :]
        at = OTHER_HEADING.search(text)
        at = at.start() if at and extra_text else len(text)
        return text[:at] + extra_text + text[at:] + replaced_note()
    extra = max(over - cap, 0)
    # path -> the runs of its printed lines with replaced characters, and how many lines these are
    noted: dict[str, tuple[list, int]] = {}
    ends = [0, *(s.end for s in sources)]
    messages = [text[a:b] for a, b in zip(ends, [*(s.start for s in sources), len(text)], strict=True)]
    # The sources get at least half, and a very small cap still shows the first messages.
    least = max(cap // 2, 500)
    asked_size = sum(
        (s.core if s.upto else s.end) - s.start for i, s in enumerate(sources) if i not in spared and was_asked(s)
    )
    # The lines around lines asked for keep their room too, before any hit lines, where `over` leaves them none past
    # `cap`: where it does, they use that, and take no hit line.
    of_blocks = sum(s.end - s.start for s in sources) + (0 if extra else len(extra_text))
    messages, rest, rest_without = shortened(
        messages, ends, max(cap - of_blocks, least), cap, noted=noted, asked_size=asked_size
    )
    room = cap - sum(map(len, messages)) - len(rest) - sum(len(note_of(path, *of)) for path, of in noted.items())
    # The blocks asked for by a line alone, each with its lines: one that is cut before them is not printed, the lines
    # around them say more.
    only_line: dict[tuple, list[int]] = {}
    if asked:
        for w in CALL.wanted:
            only_line.setdefault((normalized(w.shown), w.first, w.last), []).append(w.line)
        for key in [*CALL.asked_ranges, *CALL.named_too]:
            only_line.pop(key, None)
    printed = [""] * len(sources)
    left: list[Source] = []
    whole: list[tuple[Source, str]] = []  # those printed, each with what is printed of it
    # Their lines, and those of the ones that are no list of members.
    whole_done: dict[str, list[tuple[int, int]]] = {}
    code_done: dict[str, list[tuple[int, int]]] = {}

    def with_block(source: Source, block: str) -> dict[str, list[tuple[int, int]]]:
        """`whole_done` with the lines of `block` too."""
        path = paths[source.start]
        seen = {**whole_done, path: list(whole_done.get(path, []))}
        add_lines(seen, source, block)
        return seen

    def keep(source: Source, block: str) -> None:
        whole.append((source, block))
        add_lines(whole_done, source, block)
        if not source.members:
            add_lines(code_done, source, block)

    short = False  # a block that was asked for is left out: then no guess takes its room
    missed_asked = False  # one that a line or a NAME asked for is left out: it is cut into the room
    # A block or hit line which nothing asked for is left out for one that was.
    held_back = bool(rest and asked_size and CALL.pattern_span[1])
    crossed = False  # a source was printed past `cap`: nothing follows it
    # The size and the length of the name of a block that did not fit since one was last printed: one as large with a
    # name no longer does not fit either, so not_printed(), which goes through all that is left, is not built for it.
    refused: tuple[int, int] | None = None
    # What was asked first takes the room first, see print_blocks(); of a range that goes on to the end of a
    # definition, only the lines asked for. The output keeps the order of `sources`.
    kept_as = [first_kept(sources, i, room) for i in range(len(sources))]
    ranked = sorted(range(len(sources)), key=lambda i: (kept_as[i], bool(sources[i].members)))
    order = small_first(sources, kept_as, ranked, cap)
    firsts = [s._replace(last=s.upto) if s.upto else s for s in sources]
    past: dict[int, Source] = {}  # index -> the lines of such a source past those asked, while not printed
    for at, i in enumerate(order):
        source = sources[i]
        to = spared_to(source)
        if to and not without(source.first, to, code_done.get(keys[i][0], [])):
            continue
        lines_end = source.core if source.upto else source.end
        ats = replaced_in(source.body, lines_end)
        if source.upto:
            ats += replaced_in(source.after, source.end)
        cost, added = note_growth(noted, ats)
        size = source.end - source.start - (source.after - source.core if source.upto else 0) + cost
        named = len(source.path) + len(str(source.last))
        may_fit = not (crossed or (short and source.guess) or size > room + extra)
        if may_fit and missed_asked and room >= cap // 8 and not was_asked(source):
            may_fit, held_back = False, True
        if may_fit and refused and size >= refused[0] and named <= refused[1]:
            may_fit = bool(source.binary or source.above or source.below)  # said in other words than the refused one
        fits = over_cap = False
        if may_fit:
            later = [*left, *past.values(), *(sources[j] for j in order[at + 1 :])]
            if source.upto:
                later.append(source._replace(first=source.upto + 1, upto=0))
            seen = with_block(firsts[i], text[source.start : source.end])
            said_later = not_printed(cap, later, seen)
            # For a block that was asked for, the places of the others take only what room is left: as few as one.
            if was_asked(source) and (others := [s for s in later if not was_asked(s)]):
                named_ones = [s for s in later if was_asked(s)]
                least_room = len(next_call(refs_of(named_ones, seen))) + 1
                short_said = not_printed(cap, [*named_ones, *others], seen, room=least_room)
                said_later = min(said_later, short_said, key=len)
            needed = size + len(said_later)
            # There must also be room for the shortest line that names the lines asked for.
            if asked and CALL.wanted:
                needed = max(needed, size + len(not_printed(cap, later, seen, CALL.wanted, 1)))
            over_cap = needed > room
            fits = not over_cap or (room > 0 and needed <= room + extra and not source.guess)
        if fits:
            if source.upto:
                part = text[source.start : source.core] + text[source.after : source.end]
                printed[i] = headed(part, source, source.upto)
                past[i] = source._replace(first=source.upto + 1, upto=0)
                keep(firsts[i], printed[i])
            else:
                printed[i] = text[source.start : source.end]
                keep(source, printed[i])
            room -= size
            note_added(noted, added)
            crossed = over_cap
            refused = None
        else:
            left.append(source)
            short = short or not source.guess
            missed_asked = missed_asked or was_asked(source)
            if may_fit and not source.guess:
                refused = (size, named)
    # Then the ends of the definitions, as far as there is room.
    for i in [i for i in ranked if i in past]:
        source = sources[i]
        cost, added = note_growth(noted, replaced_in(source.core, source.after))
        size = source.after - source.core + cost
        others = [*left, *(rest for j, rest in past.items() if j != i)]
        mine = text[source.start : source.end]
        seen = with_block(source, mine)  # it has the lines of the part that is printed
        needed = size + len(not_printed(cap, others, seen))
        if needed <= room or (not crossed and room > 0 and needed <= room + extra):
            crossed = crossed or needed > room
            printed[i] = text[source.start : source.end]
            whole[next(n for n, w in enumerate(whole) if w[0] is firsts[i])] = source, mine
            add_lines(whole_done, source, mine)
            del past[i]
            room -= size
            note_added(noted, added)
    left += past.values()
    # What is read next is named in the order asked.
    at_rank = {sources[i].start: n for n, i in enumerate(ranked)}
    left.sort(key=lambda s: at_rank[s.start])
    shown_there = shown_elsewhere(printed)
    for i in shown_there:  # one that was printed before the block that prints its lines
        if printed[i]:
            whole.remove((sources[i], printed[i]))
            printed[i] = ""
    left = [s for s in left if s not in [sources[i] for i in shown_there]]
    # A block too long for the room is printed in part when the others leave the output nearly empty, seven eighths of
    # the limit unused: the first one in `order`.
    unprinted_ones = [
        i for i in order if not printed[i] and i not in shown_there and (not sources[i].guess or not any(printed))
    ]
    first = None
    if unprinted_ones and (not any(printed) or room >= cap - cap // 8 or (held_back and room >= cap // 8)):
        first = unprinted_ones[0]
    extra_text, covered, taken = "", {}, 0  # `taken`: what the cut block leaves for the lines around
    for i, (source, block) in enumerate(zip(sources, printed, strict=True)):
        if not block and i != first:  # not unprinted(), which goes through all of CALL.replaced, here for each source
            for at in replaced_in(source.start, source.end):
                del CALL.replaced[at]
        elif i in past:
            for at in replaced_in(source.core, source.after):
                del CALL.replaced[at]
    if first is not None:
        unshown = [past.get(i, sources[i]) for i in ranked if i != first and (not printed[i] or i in past)]
        # The lines around get the room that the blocks printed leave, less an eighth of the limit for the cut block.
        left_for_lines = min(most, max(room - cap // 8, 0))
        all_replaced = dict(CALL.replaced)
        short_by, shortest = 0, sys.maxsize  # the room taken from the cut block, and its shortest cut yet
        while True:
            CALL.replaced = dict(all_replaced)
            taken = 0
            for turn in range(4):
                if turn == 3:
                    taken = left_for_lines
                # A first cut tells which lines the block has, so that no window repeats them.
                replaced = dict(CALL.replaced)
                counted = {path: (list(spans), n) for path, (spans, n) in noted.items()}
                done = done_by(whole, {})
                tentative = cut_source(
                    text, sources[first], unshown, cap, room - taken - short_by, noted=counted, done=done
                )[0]
                CALL.replaced = replaced
                cut_to = lines_of(sources[first], tentative)
                if not all(in_spans(cut_to, line) for line in only_line.get(keys[first], [])):
                    unprinted(sources[first].start, sources[first].end)  # the loop above spared it
                    first = None
                    break
                extra_text, covered = windows(done_by([*whole, (sources[first], tentative)], {}), left_for_lines, False)
                if len(extra_text) <= taken:
                    break
                taken = len(extra_text)
            if first is None:
                break
            counted = {path: (list(spans), n) for path, (spans, n) in noted.items()}
            done = done_by(whole, covered)
            printed[first], said = cut_source(
                text, sources[first], unshown, cap, room - taken - short_by, noted=counted, done=done
            )
            size = sum(map(len, [*messages, *printed, rest, extra_text, said, replaced_note()]))
            # The lines to read next are split around the lines printed, and can be longer than the room kept for them:
            # then the cut block gets less, and once it is no shorter for that, the lines around.
            excess = size - max(over, cap)
            if excess > 0 and len(printed[first]) < shortest:
                shortest = len(printed[first])
                short_by += excess
            elif excess > 0 and left_for_lines:
                left_for_lines = max(min(left_for_lines, len(extra_text)) - excess, 0)
            else:
                break
            printed[first] = ""
        # Cut as short as it gets and still over: beside other blocks it is left out.
        if first is not None and excess > 0 and sum(map(bool, printed)) > 1:
            unprinted(sources[first].start, sources[first].end)
            printed[first], first = "", None
    if first is None:
        used = cap - room + len(not_printed(cap, left, done_by(whole, {})))
        around_most = min(most, over - used)
        before = sum(map(len, messages)) + sum(map(len, printed)) + len(replaced_note()) + len(rest)
        while True:
            extra_text, covered = windows(done_by(whole, {}), around_most, not any(printed))
            said = not_printed(cap, left, done_by(whole, covered))
            # The lines to read next grow when lines around are taken out of their ranges: then these get less.
            excess = before + len(extra_text) + len(said) - max(over, cap)
            if excess <= 0 or around_most <= 0:
                break
            around_most = max(around_most - excess, 0)
        # Else there may be no room under 29,000 for a line about the lines asked for and one about the ranges.
        if excess > 0 and any(printed):
            extra_text, covered = "", {}
            wanted = CALL.wanted if asked else ()
            # `naming` bounds the places alone: the words around them are taken off it until the whole fits.
            fits_in = naming = max(over, cap) - before
            said = not_printed(cap, left, done_by(whole, {}), wanted, naming)
            while len(said) > fits_in and naming > 0:
                naming -= len(said) - fits_in
                said = not_printed(cap, left, done_by(whole, {}), wanted, naming)
        elif excess > 0:  # the ranges in one piece are shorter than around many lines that are named beside them
            said = min(said, not_printed(cap, left, done_by(whole, {})), key=len)
    output = "".join(a + b for a, b in zip(messages, [*printed, ""], strict=True))
    # The note first: the next call stays the last line.
    at = OTHER_HEADING.search(output)  # the lines around stand with the definitions, not under another heading
    at = at.start() if at and extra_text else len(output)
    output = output[:at] + extra_text + output[at:] + replaced_note()
    # The names take only room that the blocks leave, so that they never cost one.
    size = len(output) + len(rest) + len(said)
    shown_blocks = [(s, block) for s, block in zip(sources, printed, strict=True) if block]
    done = done_by(shown_blocks, covered)
    missed = absent(left if first is None else unshown, [s for s, _ in shown_blocks], done)
    said = add_asked_names(said, missed, min(naming_room(cap), (cap if size <= cap else max(over, cap)) - size))
    return output + (rest_without(done) if rest else "") + said


def asked_windows(
    missing: list[Wanted], done: dict, cap: int, said: list[str], most: int, *, first: bool
) -> tuple[str, dict[str, list[tuple[int, int]]]]:
    """The lines around each of `missing` that no run of `done` has, and the runs of each file that this prints or
    names. At most AROUND lines on each side, fewer when all of them do not fit in `most` characters, and those that
    still do not fit are named to read next; with `first`, nothing else is printed, so the first is printed whatever
    its size. What `said` has is not said again.
    """
    spans = []
    for w in missing:
        real = normalized(w.shown)
        a, b = max(w.line - AROUND, w.first), min(w.line + AROUND, w.last, len(w.lines))
        spans += [(real, w, x, y) for x, y in without(a, b, done.get(real, [])) if x <= w.line <= y]

    def row(w: Wanted, n: int, most: int) -> str:
        t = w.lines[n - 1].removesuffix(chr(13))
        return f"{n}:{t[:most]} [cut]\n" if len(t) > most else f"{n}:{t}\n"

    def blocks(spans: list, most: int = sys.maxsize) -> list[tuple[str, list[Wanted], int, int, str]]:
        """Each window of `spans`, joined where they touch: real path, its lines asked for, first, last, text."""
        merged: list[list] = []
        for real, w, a, b in sorted(spans, key=lambda s: (s[0], s[2])):
            if merged and merged[-1][0] == real and a <= merged[-1][3] + 1:
                merged[-1][1].append(w)
                merged[-1][3] = max(merged[-1][3], b)
            else:
                merged.append([real, [w], a, b])
        made, told = [], set()
        for real, of, a, b in merged:
            w = of[0]
            rows = [n for n in range(a, b + 1) if n not in w.left_out]
            asked = {x.line for x in of}
            block = f"== {as_argument(w.shown)}:{a}-{b}\n" + "".join(
                row(w, n, most if n in asked else CUT) for n in rows
            )
            for x in of:
                if (
                    x.told
                    and x.told not in said
                    and (a > x.first or b < x.last)
                    and (real, x.first, x.last) not in told
                ):
                    told.add((real, x.first, x.last))
                    block += f"{x.told}\n"
            if replaced := [n for n in rows if shown(w.lines[n - 1]) != w.lines[n - 1]]:
                block += note_of(w.shown, line_spans(replaced))
            made.append((real, of, a, b, block))
        return made

    made = blocks(spans)
    width = sys.maxsize  # the most of a line asked for that is printed
    # Long lines: then each side of each window gets a share of the limit, the line itself none.
    if sum(len(block) for *_, block in made) > most:
        # Lines near one another share a window.
        groups = sum(
            len(line_spans(w.line for real, w, _, _ in spans if real == path)) for path in {s[0] for s in spans}
        )
        room = most * 3 // 7 // groups
        spans = [(real, w, *near_by(w.lines, w.line, a, b, room)) for real, w, a, b in spans]
        made = blocks(spans)
        # Last, the lines asked for.
        if sum(len(block) for *_, block in made) > most:
            width = max(room, CUT)
            made = blocks(spans, width)
    out, covered, left = "", {}, []
    if sum(len(block) for *_, block in made) > most:  # the line that names the others takes room too
        refs = [(of[0].shown, f"{x.line}") for _, of, *_ in made for x in of]
        most -= len(some_of_next_call(refs, naming_room(cap))) + 60
    around = {id(w): (real, w, a, b) for real, w, a, b in spans}
    for real, of, a, b, block in made:
        parts = [(real, of, a, b, block)]
        room = most - len(out)
        if len(block) > room and (room > len(row(of[0], of[0].line, CUT)) or (first and not out)):
            for near in (AROUND // 2, AROUND // 8, 2, 0):  # fewer lines around, before the lines are only named
                parts = blocks(
                    [
                        (r, w, max(x, w.line - near), min(y, w.line + near))
                        for r, w, x, y in (around[id(w)] for w in of)
                    ],
                    width,
                )
                if sum(len(part[-1]) for part in parts) <= room:
                    break
        if sum(len(part[-1]) for part in parts) > room and (out or not first):
            left += [(of[0].shown, f"{x.line}") for x in of]
            for x in of:
                add_span(covered.setdefault(real, []), x.line, x.line)  # the others are not said here
        else:
            for *_, x, y, part in parts:
                add_span(covered.setdefault(real, []), x, y)
                out += part
    if left:
        calls = some_of_next_call(left, naming_room(cap))
        out += f"{over_limit(cap)}; not printed, read next: {calls}\n"
    return out, covered


def over_chars(cap: int) -> int:
    """What the block that crosses `cap` may make the output; see OVER_CHARS."""
    return cap if "READDEF_MAX_CHARS" in os.environ else max(cap, OVER_CHARS)


def max_chars() -> int | None:
    """The most one call may print, from READDEF_MAX_CHARS; None when it is not a positive integer."""
    value = os.environ.get("READDEF_MAX_CHARS", str(MAX_CHARS))
    # int() refuses thousands of digits, and no output has that many characters.
    if value.isascii() and value.isdigit() and len(value) <= 18 and int(value):
        return int(value)
    return None


class Printed(io.StringIO):
    """What a call prints, with the temporary file of a blob spelled as the REF:path asked for as it is written, so
    that the size limit and the places in it count what is shown.
    """

    def write(self, text: str) -> int:
        return super().write(revs_spelled(text))


OTHER_HEADING = lazy(r"(?m)^--- (?:outline|pattern) ---$")


same_build("4d157cd6681ee167")
