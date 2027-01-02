"""Which definition became which, from two lists and the changed lines; it uses no git and keeps no state."""

import contextlib
import itertools
from bisect import bisect_left, bisect_right
from collections import Counter, deque, namedtuple

from readdef_blocks import outline_lines
from readdef_source import blanked, header_of, language_of
from readdef_state import Def
from readdef_text import line_ranges, same_build

# Of the definitions of one name that a changed line range overlaps, how many on each side are compared.
PAIR_NEAR = 8
OVERLOADING = frozenset(("cpp", "java", "kotlin"))


def qualified_defs(defs: list[Def], apart: str) -> list[tuple[str, Def]]:
    """Each of `defs`, sorted as outline() gives them, with the names of those around it before its own."""
    around: list[tuple[str, Def]] = []
    out = []
    for d in defs:
        while around and around[-1][1].last < d.last:
            around.pop()
        # One of the same lines takes its place: the stack stays as deep as the nesting, also in a one-line file.
        if around and (around[-1][1].first, around[-1][1].last) == (d.first, d.last):
            around.pop()
        name = f"{around[-1][0]}{apart}{d.name}" if around else d.name
        out.append((name, d))
        around.append((name, d))
    return out


def line_image(n: int, hunks: list[tuple[int, int, int, int]], ends: list[int]) -> tuple[int, int]:
    """The new lines that stand for the old line `n`, as (first, last); first is above last when `n` was removed and
    nothing came for it. `ends` holds the last old line of each of `hunks`, or the line that one adds after.
    """
    i = bisect_left(ends, n)
    if i < len(hunks):
        a, b, c, d = hunks[i]
        if b and a <= n < a + b:
            return (c, c + d - 1) if d else (c + 1, c)
    shift = 0
    if i:
        a, b, c, d = hunks[i - 1]
        shift = (c + d - 1 if d else c) - (a + b - 1 if b else a)
    return n + shift, n + shift


def reach_of(spans: list[tuple[int, int]]) -> tuple[list[int], list[int]]:
    """Of the (first, last) `spans`, sorted by first: the firsts, and the furthest last up to each, for bisect."""
    return [first for first, _ in spans], list(itertools.accumulate((last for _, last in spans), max))


def paired_defs(
    old: list[tuple[str, Def]],
    new: list[tuple[str, Def]],
    headers: tuple[list[str], list[str]],
    hunks: list[tuple[int, int, int, int]],
    *,
    by_name: bool = True,
) -> dict[int, int]:
    """Which of `old` each of `new` is, by place in the lists: of one name, first those with the same header at the
    same lines, then with the same header elsewhere, as when moved, then at the same lines with another header. With
    `by_name`, a name that occurs once on each side is the same one too, as when moved and given another header.
    """
    named: dict[str, list[int]] = {}
    alike: dict[tuple[str, str], deque[int]] = {}
    for j, (name, _) in enumerate(new):
        named.setdefault(name, []).append(j)
        alike.setdefault((name, headers[1][j]), deque()).append(j)
    reach = {name: reach_of([(new[j][1].first, new[j][1].last) for j in js]) for name, js in named.items()}
    ends = [a + b - 1 if b else a for a, b, _, _ in hunks]
    same_lines: list[tuple[bool, int, int, int, int]] = []
    ranks: Counter = Counter()  # of each old one among those of its name
    for i, (name, d) in enumerate(old):
        rank = ranks[name]
        ranks[name] += 1
        if name not in named:
            continue
        first, last = line_image(d.first, hunks, ends)[0], line_image(d.last, hunks, ends)[1]
        firsts, lasts = reach[name]
        low, high = bisect_left(lasts, first), bisect_right(firsts, last)
        # Where a rewrite makes many of one name overlap, only those around the same rank are compared: line numbers
        # shift with what is added above.
        if high - low > 2 * PAIR_NEAR:
            middle = high if rank > high else low if rank < low else rank
            low, high = max(low, middle - PAIR_NEAR), min(high, middle + PAIR_NEAR)
        for j in named[name][low:high]:
            overlap = min(last, new[j][1].last) - max(first, new[j][1].first) + 1
            if overlap > 0:
                other = headers[0][i] != headers[1][j]
                same_lines.append((other, -overlap, abs(new[j][1].first - first), i, j))
    same_lines.sort()
    paired: dict[int, int] = {}
    taken: set[int] = set()

    def pair(i: int, j: int) -> None:
        if i not in taken and j not in paired:
            paired[j] = i
            taken.add(i)

    for other, _, _, i, j in same_lines:
        if not other:
            pair(i, j)
    for i, (name, _) in enumerate(old):
        queue = alike.get((name, headers[0][i]))
        while queue and queue[0] in paired:
            queue.popleft()
        if queue and i not in taken:
            pair(i, queue.popleft())
    for other, _, _, i, j in same_lines:
        if other:
            pair(i, j)
    for i, (name, _) in enumerate(old):
        if by_name and ranks[name] == 1 and len(named.get(name, ())) == 1:
            pair(i, named[name][0])
    return paired


def def_headers(path: str, defs: list[tuple[str, Def]], shown_as: dict[Def, str] | None) -> list[str]:
    """The header of each of `defs` of the file `path`, its name where that is all there is."""
    show = code = []
    if defs and shown_as is None:
        with contextlib.suppress(OSError):
            show, code = blanked(path)
    return [header_of(path, show, code, d) if show else d.name for _, d in defs]


# A changed file as printed: its header, the lines of its definitions, and then lists as (label, items, what to read
# for the items that the size limit leaves out).
Block = namedtuple("Block", "header lines notes spec")


def diff_block(
    header: str,
    *,
    files: tuple[str, str],
    hunks: list[tuple[int, int, int, int]],
    sides: tuple[list[bytes], list[bytes]],
    defs: tuple[list[Def], list[Def]],
    shown_as: tuple[dict[Def, str], dict[Def, str]] | None,
    specs: tuple[str, str],
    added_file: bool,
    names_only: tuple[bool, bool],
    comparable: bool,
    unread: list[str],
) -> tuple[Block, Block]:
    """The Blocks of one changed file, one for each of `names_only`: the definitions of the new side that hold a changed
    line, those removed by name, and the changed lines that are in none. `hunks` holds (old first, count, new first,
    count); `files`, `sides`, `defs` and `specs` hold the old and the new side's file with its definitions, its lines
    and how it is read. Unless `comparable`, a side was not read for definitions: none is said to be added or removed.
    `unread` are the lines that say why a side was not searched.
    """
    old_lines, new_lines = sides
    old_defs, new_defs = defs
    if not comparable:
        old_defs = []
    apart = " > " if shown_as is not None else "."
    old_named, new_named = qualified_defs(old_defs, apart), qualified_defs(new_defs, apart)
    removed_spans = [(a, a + count - 1) for a, count, _, _ in hunks if count]
    new_spans = [(c, c + count - 1) for _, _, c, count in hunks if count]

    def touched(d: Def, spans: list[tuple[int, int]]) -> bool:
        i = bisect_left(spans, d.first, key=lambda span: span[1])
        return i < len(spans) and spans[i][0] <= d.last

    # Only the names that a hunk touches on a side are paired, so that no other header is built.
    hit = {name for name, d in old_named if touched(d, removed_spans)}
    hit |= {name for name, d in new_named if touched(d, new_spans)}
    old_named = [pair for pair in old_named if pair[0] in hit]
    new_named = [pair for pair in new_named if pair[0] in hit]
    headers = (
        def_headers(files[0], old_named, None if shown_as is None else shown_as[0]),
        def_headers(files[1], new_named, None if shown_as is None else shown_as[1]),
    )
    # Where a name can be overloaded, another header elsewhere is another definition.
    by_name = language_of(files[1]) not in OVERLOADING and not files[1].endswith(".h")  # .h is read as C++
    paired = paired_defs(old_named, new_named, headers, hunks, by_name=by_name)
    old_touched = {i for i, (_, d) in enumerate(old_named) if touched(d, removed_spans)}
    changed, marks = [], {}
    for j, (_, d) in enumerate(new_named):
        if touched(d, new_spans) or paired.get(j) in old_touched:
            changed.append(d)
            if j not in paired and not added_file and comparable:
                marks[d] = "  (added)"
    kept = set(paired.values())
    gone = [old_named[i][0] for i in sorted(old_touched - kept)]
    listed: dict[bool, list[str]] = {}
    for alone in names_only:
        if alone in listed:
            continue
        listed[alone] = []
        if changed and files[1]:
            if shown_as is not None:
                listed[alone] = [shown_as[1][d] + marks.get(d, "") for d in changed]
            else:
                listed[alone] = outline_lines(files[1], changed, names_only=alone, marks=marks)[1:]
    notes: list[tuple[str, list[str], str]] = [(line, [], "") for line in unread]
    if gone:
        notes.append(("removed", gone, specs[0]))

    old_reach = reach_of(sorted((d.first, d.last) for d in old_defs))
    new_reach = reach_of(sorted((d.first, d.last) for d in new_defs))

    def outside(n: int, text: list[bytes], reach: tuple[list[int], list[int]]) -> bool:
        i = bisect_right(reach[0], n)
        return n <= len(text) and bool(text[n - 1].strip()) and not (i and reach[1][i - 1] >= n)

    loose = [n for a, b in new_spans for n in range(a, b + 1) if outside(n, new_lines, new_reach)]
    cut = [
        c - 1 if new_count else c
        for a, count, c, new_count in hunks
        if any(outside(n, old_lines, old_reach) for n in range(a, a + count))
        and not any(outside(n, new_lines, new_reach) for n in range(c, c + new_count))
    ]
    if loose:
        label = "outside definitions" if new_defs or old_defs else "changed lines"
        notes.append((label, line_ranges(loose).split(", "), specs[1]))
    if cut:
        notes.append(("lines removed after", [str(n) for n in cut], specs[0]))
    if not any(listed.values()) and not notes:
        notes.append(("only blank lines changed", [], ""))
    first, second = (Block(header, listed[alone], notes, specs[1]) for alone in names_only)
    return first, second


same_build("4d157cd6681ee167")
