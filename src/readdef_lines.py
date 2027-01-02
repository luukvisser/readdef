"""FILE:LINE and ranges; it looks up no name."""

import contextlib
import io
import os
from collections.abc import Iterable

from readdef_args import USAGE
from readdef_blocks import trim_line_blocks
from readdef_defs import LINES, around, functions_in, outline, statement_at, statements_in
from readdef_limit import want_lines
from readdef_markdown import section_at
from readdef_rules import TOP_LEVEL
from readdef_source import MARKDOWN, language_of
from readdef_state import CALL, Def, rev_display
from readdef_text import (
    cannot_read,
    normalized,
    on_one_line,
    one_line_name,
    quoted,
    read_lines,
    same_build,
)

# Around a line of a file that is not parsed, this many lines on each side.
NEAR = 5


def runs(functions: list[Def], a: int, last: int) -> list[str]:
    """A line for the innermost of `functions` that the lines `a` to `last` begin inside, past the line of its name,
    and one for the innermost that they end inside.
    """
    cut = ([d for d in functions if d.line < a <= d.last], [d for d in functions if d.first <= last < d.last])
    inner = [min(held, key=lambda d: (d.last - d.first, -d.first, -d.line, -d.column)) for held in cut if held]
    return [on_one_line(f"readdef: {d.name} runs {d.first}-{d.last}") for d in inner]


def range_blocks(
    asked: list[tuple[str, int, int]], extra: Iterable[tuple[str, int, int]] = ()
) -> tuple[dict[tuple[str, int, int], list[str]], list[str], bool, list[tuple[str, int, int]]] | None:
    """The blocks of the FILE:A-B in `asked`, B 0 for the last line and -1 for a range that runs to the end of the
    file or, with a negative A, starts -A lines before it, with what to say after each, ranges of one file that
    overlap as one; a line for each that starts past the end, whether a file could not be read, and `asked` with
    those ranges resolved to line numbers. `extra` are ranges not asked for, around a FILE:LINE in a file that is
    not parsed. None when ast-grep fails.
    """
    ranges: dict[str, list[tuple]] = {}
    for path, a, b in [*asked, *extra]:
        ranges.setdefault(os.path.realpath(path), []).append((path, a, b))
    lines: dict[str, list[str]] = {}
    counts: dict[str, int] = {}
    failed = False
    for of_file in ranges.values():
        path = of_file[0][0]
        try:
            text = read_lines(path)
        except (OSError, MemoryError) as e:
            print(f"readdef: cannot read {one_line_name(path)}: {cannot_read(e)}")
            failed = True
            continue
        if any("\0" in line for line in text):
            print(f"readdef: not searched: {one_line_name(path)} (binary file)")
            failed = True
            continue
        lines[path] = text
        counts[os.path.realpath(path)] = len(text)
    resolved = []
    for path, a, b in asked:
        if b == -1 and os.path.realpath(path) in counts:
            count = counts[os.path.realpath(path)]
            resolved.append((path, a if a > 0 else max(count + a + 1, 1), 0))
        else:
            resolved.append((path, a, b))  # unreadable or binary: said above, no block comes of it
    ranges = {}
    # Of each: whether its lines are given by number, as those of an open range.
    for (path, a, b), (_, _, was) in zip(resolved, asked, strict=True):
        ranges.setdefault(os.path.realpath(path), []).append((path, a, b, b != 0 or was == -1))
    for path, a, b in extra:
        ranges.setdefault(os.path.realpath(path), []).append((path, a, b, True))
    found = functions_in(list(lines))
    if found is None:
        return None
    functions, _, cut, _, _ = found
    blocks: dict[tuple[str, int, int], list[str]] = {}
    missing: list[str] = []
    for of_file in ranges.values():
        path = of_file[0][0]
        if path not in lines:
            continue
        count = len(lines[path])
        # first, last, notes, the last line asked for by number, 0 without one, and the last line of a file or range
        # that was asked for otherwise, 0 without one
        merged: list[tuple[int, int, list[str], int, int]] = []
        for _, a, b, numbered in sorted(of_file, key=lambda asked: asked[1:]):
            if a > count:
                missing.append(f"readdef: {one_line_name(path)} has {count} lines, no line {a}")
                continue
            notes = [f"readdef: {one_line_name(path)} has {count} lines"] if b > count else []
            last = min(b or count, count)
            asked_last, other_last = (last, 0) if numbered else (0, last)
            unfinished = [d for d in functions.get(path, []) if a <= d.line and d.first <= last < d.last]
            if unfinished:
                d = max(unfinished, key=lambda d: d.last)
                if d.last - a < LINES:
                    last = d.last
            merged.append((a, last, notes, asked_last, other_last))
        merged.sort(key=lambda block: block[:2])
        at = 0
        while at < len(merged):
            a, last, notes, asked_last, other_last = merged[at]
            at += 1
            while at < len(merged) and merged[at][0] <= last:
                last, notes = max(last, merged[at][1]), notes + merged[at][2]
                asked_last, other_last = max(asked_last, merged[at][3]), max(other_last, merged[at][4])
                at += 1
            if other_last:
                CALL.asked_whole.add((os.path.realpath(path), a, last))
            if asked_last:
                span = os.path.realpath(path), a, last
                CALL.numbered.add(span)
                if asked_last < last and other_last <= asked_last:
                    CALL.asked_end[span] = asked_last
            blocks[path, a, last] = list(dict.fromkeys(notes + runs(functions.get(path, []), a, last)))
    return blocks, missing, failed or cut, resolved


def locate(
    locations: list[tuple[str, int, int | None]],
) -> tuple[dict[tuple[str, int, int], list[str]], list[str], bool, set, set] | None:
    """The blocks of the lines and ranges asked for with what to say after each, a line for each without one, whether
    a file could not be searched, definitions()'s doubtful ends, and the blocks that are ranges. None when ast-grep
    fails.
    """
    blocks: dict[tuple[str, int, int], list[str]] = {}
    missing: list[str] = []
    failed = False
    doubt: set[tuple[str, int, int]] = set()
    # path -> definitions, lines, None when it cannot be read, not searched
    files: dict[str, tuple[list[Def], list[str] | None, bool]] = {}
    unparsed: list[tuple[str, int, int, int]] = []  # path, line, and the lines printed around it
    binary: dict[str, bool] = {}  # path -> whether it has a NUL byte
    outside: list[tuple[str, int, str]] = []  # path, line, what around() said: tried for a statement below
    # path, line, the first and last line that may be printed around it, what to say then
    wanted: list[tuple[str, int, int, int, str]] = []
    for path, line, last in locations:
        if last is not None:
            continue
        if path.lower().endswith(MARKDOWN):
            try:
                count, section = len(read_lines(path)), section_at(path, line)
            except (OSError, MemoryError) as e:
                print(f"readdef: cannot read {one_line_name(path)}: {cannot_read(e)}")
                failed = True
                continue
            if not 1 <= line <= count:
                missing.append(f"readdef: {one_line_name(path)} has {count} lines, no line {line}")
            elif section is None:
                missing.append(f"readdef: {one_line_name(path)}:{line} is in no section")
            else:
                blocks[section[0]] = section[1]
                CALL.numbered.add((os.path.realpath(path), *section[0][1:]))
                wanted.append((path, line, *section[0][1:], ""))
            continue
        if path not in files:
            outlined = outline([path])
            if outlined is None:
                return None
            by_path, cut, skipped, _, unsure = outlined
            doubt |= unsure
            try:
                files[path] = by_path[path], read_lines(path), cut or bool(skipped)
            except (OSError, MemoryError) as e:
                print(f"readdef: cannot read {one_line_name(path)}: {cannot_read(e)}")
                files[path] = [], None, True
        defs, lines, unsearched = files[path]
        failed |= unsearched
        if lines is None:
            continue
        if not 1 <= line <= len(lines):
            missing.append(f"readdef: {one_line_name(path)} has {len(lines)} lines, no line {line}")
            continue
        if unsearched and not defs:
            # range_blocks() says so for a binary file.
            if not language_of(path):
                unparsed.append((path, line, max(line - NEAR, 1), min(line + NEAR, len(lines))))
                wanted.append((path, line, *unparsed[-1][2:], ""))
            continue
        found = around(line, defs, lines)
        if isinstance(found, str):
            outside.append((path, line, found))
            continue
        block, members, span, told = found
        if block is None:
            if path not in binary:
                binary[path] = any("\0" in text for text in lines)
            if binary[path]:
                block = span  # no lines are printed around a line of a binary file
        # A line of the header of a long class is what its block with the list of members answers.
        if not (members and block and line <= block[1]):
            wanted.append((path, line, *span, told))
        if block:
            blocks[(path, *block)] = []
            CALL.numbered.add((os.path.realpath(path), *block))
            if members:
                CALL.members[os.path.realpath(path), *block] = members
    # A line outside any definition prints the top-level statement around it, where the parser gives one
    # (TOP_LEVEL); a language not in TOP_LEVEL keeps the line around() gave.
    if outside:
        by_file = sorted({path for path, _, _ in outside if language_of(path) in TOP_LEVEL})
        stmts = statements_in(by_file) if by_file else {}
        for path, line, said in outside:
            span = statement_at(stmts.get(path, []), line) if stmts else None
            if span is None:
                missing.append(f"readdef: {one_line_name(path)}:{line} {said}")
            elif span[1] - span[0] >= LINES:
                told = f"readdef: the statement at line {line} runs {span[0]}-{span[1]}"
                wanted.append((path, line, *span, told))
            else:
                blocks[(path, span[0], span[1])] = []
                CALL.numbered.add((os.path.realpath(path), span[0], span[1]))
                wanted.append((path, line, *span, ""))
    want_lines(wanted)
    asked = [(path, line, last) for path, line, last in locations if last is not None]
    extra = [(path, a, b) for path, _, a, b in unparsed]
    ranged = range_blocks(asked, extra)
    if ranged is None:
        return None
    noted: set[tuple[str, int, int]] = set()
    cut = dict.fromkeys(ranged[0])  # the blocks that no FILE:A-B asked for: their long lines are cut
    cut_in: dict[str, list[tuple[str, int, int]]] = {}  # real path -> its blocks, so that each is resolved once
    for span in cut:
        cut_in.setdefault(os.path.realpath(span[0]), []).append(span)
    for path, a, b in ranged[3]:  # asked, with the ranges that run to or from the end resolved
        for span in cut_in.get(os.path.realpath(path), []):
            if span[1] <= (b or span[2]) and a <= span[2]:
                cut.pop(span, None)
    for path, line, _, _ in unparsed:
        for span, said in ranged[0].items():  # none for a binary file
            inside = os.path.realpath(span[0]) == os.path.realpath(path) and span[1] <= line <= span[2]
            if inside and span not in noted:
                said.append(f"readdef: {one_line_name(path)}:{line} is not parsed: these are the lines around it")
                noted.add(span)
    CALL.cut_blocks.update(span for span in cut if span in noted)
    CALL.asked_ranges = {(normalized(rev_display(path)), a, b) for path, a, b in ranged[0].keys() - cut.keys()}
    trim_line_blocks(blocks, ranged[0])
    for span, said in ranged[0].items():  # both what the line and what the range say
        blocks[span] = list(dict.fromkeys(blocks.get(span, []) + said))
    return blocks, missing + ranged[1], failed or ranged[2], doubt, set(ranged[0])


def refused_range(locations: list[tuple[str, int, int | None]]) -> str:
    """The one line printed when ranges are refused (READDEF_RANGES=0, a test-only switch): the better command for
    the first range — the definition around its first line, by name, or the whole file when it has no definitions.
    Nothing else is printed and the exit code is 2."""
    for path, a, b in locations:
        if b in (None, 0):
            continue
        try:
            count = len(read_lines(path))
        except OSError:
            count = 0
        first = a if a > 0 else max(count + a + 1, 1)
        name = ""
        if language_of(path):
            with contextlib.redirect_stdout(io.StringIO()):  # a hint must not add lines of its own
                outlined = outline([path])
            if outlined is not None:
                holding = [d for d in outlined[0].get(path, []) if d.first <= first <= d.last]
                if holding:
                    name = min(holding, key=lambda d: (d.last - d.first, -d.first)).name
        command = [name, path] if name else [path]
        return "readdef: ranges are refused (READDEF_RANGES=0); use: readdef " + " ".join(quoted(c) for c in command)
    return USAGE


same_build("4d157cd6681ee167")
