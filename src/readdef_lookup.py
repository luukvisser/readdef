"""Names: which definitions are meant, and which are printed when there are many; it does not read the arguments."""

import contextlib
import io
import json
import os
import re

from readdef_astgrep import C_SUFFIXES, OS_ERROR, not_read, one_spelling, report_unsearched
from readdef_blocks import ONLY_EACH, ONLY_TOTAL, block_chars
from readdef_defs import (
    LINES,
    LISTED,
    SEPARATOR,
    chains,
    chains_of,
    define,
    definitions,
    fitting,
    innermost,
    notes_for,
    outline,
    places,
    too_long,
    with_comment,
)
from readdef_files import folder_counts, per_folder, set_apart
from readdef_find import IDENT, MACRO, error_spans, find
from readdef_markdown import headings_by_start, markdown_files, markdown_sections, sections_by_heading, several_headings
from readdef_missing import defined_elsewhere, hidden_by_syntax, hints, rg_words, say_unsearched, under
from readdef_source import (
    MARKDOWN,
    PATH_SUFFIXES,
    WALKED,
    blanked,
    has_definitions,
    is_module,
    language_of,
    parents_of,
    script_suffix,
)
from readdef_state import CALL, rev_display
from readdef_text import (
    as_argument,
    is_in,
    is_pattern,
    name_rx,
    normalized,
    on_one_line,
    outermost,
    quoted,
    read_lines,
    said_path,
    same_build,
    total_lines,
)

# A name with too many definitions that can be told apart is answered without source: a line on how to narrow down
# and the places, in about this many characters.
SHORT_CHARS = 4000
# A name with no more definitions than this gets the smallest of them printed, not the short answer.
SHORT_ABOVE = 20
# How many classes of the first places are tried for the `Class.name` that a short answer gives.
OWNERS_TRIED = 3
# For what listed places are in, the files of this many are outlined at a time.
PLACE_BATCH = 60
# Where most definitions of a name are in at least this many folders side by side, as one per component or plugin, the
# folder tells them apart: the short answer asks for one, and lists this many places.
SIBLINGS = 10
SIBLING_PLACES = 5


# A name defined outside the given paths was asked for by name, so its definitions there are printed up to more: at
# most OUTSIDE_SHOWN of them, as many places as its not-found line names, within OUTSIDE_TOTAL characters over the
# call (outside_definitions()).
OUTSIDE_SHOWN = 3
OUTSIDE_TOTAL = 8_000


def choose(
    requests: list[str],
    wanted: dict[str, set[tuple[str, int, int]]],
    variables: set[tuple[str, str, int, int]],
    named: set[str],
    asked: tuple[dict, dict, list[str] | None],
) -> dict[tuple[str, int, int], bool]:
    """The blocks to print, each with whether its source is printed; says which definitions are only listed. `asked`
    is definitions()'s first result, places() and the PATHs of the call. With PATHs, none of them included, a name
    with more than SHORT_ABOVE definitions, too many to print, can get short_answer(). With None for them, as for the
    suggestions of --near, and for a Markdown heading, the smallest are printed.
    """
    blocks: dict[tuple[str, int, int], bool] = {}
    for request in requests:
        name = SEPARATOR.split(request)[-1]
        spans = outermost(wanted.get(request, set()))
        source = set(spans)
        walked = [span for span in spans if span[0] not in named]  # found by a folder search
        held = [span for span in walked if (name, *span) in variables]
        others = [span for span in walked if (name, *span) not in variables]
        listed = []
        if too_long(walked):
            taken = [] if too_long(others) else others  # one definition is printed however long
            # Variables come second: they never push a function, method, class, type or macro off the page.
            rest = sorted(
                set(walked) - set(taken),
                key=lambda s: (set_apart(s[0]), (name, *s) in variables, s[2] - s[1], s),
            )
            whole = fitting(rest, taken)
            listed = sorted((span for span in others + held if span not in whole), key=lambda s: set_apart(s[0]))
            # A name asked for is wanted: a next call for the only one left out costs more than printing it.
            if len(listed) == 1 and total_lines(walked) <= 2 * LINES:
                listed = []
        if listed:
            alike, what = (held, "variables") if set(listed) <= set(held) else (walked, "definitions")
            short = None
            found, at, given = asked
            if given is not None and what == "definitions" and len(walked) > SHORT_ABOVE:
                short = short_answer(request, walked, variables, (found, at, given))
            if short:
                # No source of this name; a block that something else of the call prints stays printed.
                source -= set(walked)
                line, listed = short
            else:
                source -= set(listed)
                of = f" of {len(alike)}" if len(listed) < len(alike) else ""
                first = f" (first {LISTED} listed)" if len(listed) > LISTED else ""
                why = f"{len(listed)}{of} {what}, {total_lines(listed)} lines, source not printed{first}"
                line, listed = on_one_line(f"readdef: {request}: {why}; name a file to see it"), listed[:LISTED]
                qualify(name, listed, found, at)
            for span in listed:
                blocks.setdefault(span, False)
            print(line)
        blocks.update(dict.fromkeys(source, True))
        for path, a, b in source:
            key = os.path.realpath(path), a, b
            if request not in (names := CALL.asked_by.get(key, ())):
                CALL.asked_by[key] = (*names, request)
    return blocks


def as_request(owner: str, name: str) -> str:
    """The request for the `name` that `owner` holds, as an argument."""
    request = f"{owner}.{name}"
    # As an argument, `a.sh` or an existing `a.b` is read as a path.
    if os.path.exists(request) or os.path.splitext(request)[1][1:] in PATH_SUFFIXES:
        return f"{owner}#{name}"
    return request


def set_qualified(
    name: str,
    held: dict[tuple[str, int, int], tuple[list[str], ...]],
    cooked: dict[tuple[str, int, int], tuple[str, int, int]],
) -> None:
    """Note in CALL.qualified what each definition of `name` in `held`, of chains_of(), is in. `cooked` has for each the
    span that is printed.
    """
    for span, (_, _, short) in held.items():
        # `constructor.name` is what a constructor's own locals would give: no class. A C macro that makes definitions,
        # as TEST_F, is in a namespace at most, which tells them not apart.
        macro = MACRO.fullmatch(name) and os.path.splitext(span[0])[1][1:] in C_SUFFIXES
        if short and short[-1] != "constructor" and not macro and IDENT.fullmatch(short[-1]) and IDENT.fullmatch(name):
            CALL.qualified[cooked[span]] = as_request(short[-1], name)


def qualify(
    name: str,
    listed: list[tuple[str, int, int]],
    found: dict[str, set[tuple[str, int, int]]],
    at: dict[tuple[str, str], list[tuple[int, int]]],
) -> None:
    """set_qualified() for the places `listed`, which are printed spans of definitions of `name`, if it has code."""
    files = {path for path, _, _ in listed}
    cooked = {span: with_comment(span) for span in found.get(name, ()) if span[0] in files}
    places_listed = set(listed)
    set_qualified(name, chains_of(name, {span for span in cooked if cooked[span] in places_listed}, at), cooked)


def in_turns(
    name: str, walked: list[tuple[str, int, int]], variables: set[tuple[str, str, int, int]]
) -> list[tuple[str, int, int]]:
    """`walked` with one definition of each folder in turn, so that the first of them are not all of one folder:
    those of source files first, and of those, variables last.
    """
    ranked: dict[tuple[tuple[bool, bool], str], list[tuple[str, int, int]]] = {}
    for span in sorted(walked):
        rank = set_apart(span[0]), (name, *span) in variables
        ranked.setdefault((rank, os.path.dirname(span[0])), []).append(span)
    turns = [(rank, turn, folder, span) for (rank, folder), held in ranked.items() for turn, span in enumerate(held)]
    return [span for *_, span in sorted(turns)]


def side_by_side(spans: list[tuple[str, int, int]], shown: dict[str, str]) -> tuple[str, int, int, str] | None:
    """Where more than half of `spans` are in SIBLINGS or more folders with the same parent, and more than half of
    those in folders whose definitions can all be printed: that parent, the number of those folders, how many of
    `spans` they hold, and the first of the folders, by `spans`, that can be printed. `shown` has each file's path as
    it is written.
    """
    held: dict[str, list[tuple[str, int, int]]] = {}  # folder -> those in it or below
    for span in spans:
        folder = os.path.dirname(shown[span[0]])
        while folder and folder != os.path.dirname(folder):
            held.setdefault(folder, []).append(span)
            folder = os.path.dirname(folder)
    beside: dict[str, list[str]] = {}
    for folder in held:
        beside.setdefault(os.path.dirname(folder), []).append(folder)
    for parent, folders in sorted(beside.items(), key=lambda item: -len(item[1])):
        count = sum(len(held[folder]) for folder in folders)
        if len(folders) >= SIBLINGS and 2 * count > len(spans):
            fit = [folder for folder in folders if not too_long(held[folder])]
            if 2 * sum(len(held[folder]) for folder in fit) > count:
                return parent or ".", len(folders), count, fit[0]
    return None


def may_hold(path: str, owner: str) -> bool:
    """Whether the file `path` can have something in a container named `owner`. In Python such a container is a class
    or a def, so the file has that line. shortcut: in other languages a container has too many forms, so the word is
    enough and a name in thousands of files costs an outline of each; narrow a language when that is measured slow.
    """
    word = owner.encode("utf-8", "surrogateescape")
    try:
        with open(path, "rb") as f:
            text = f.read()
    except (OSError, MemoryError):
        return False
    if word not in text:
        return False
    if language_of(path) != "python":
        return True
    return re.search(rb"\b(?:class|def)[ \t]+" + re.escape(word) + rb"\b", text) is not None


def class_request(
    name: str,
    sample: list[tuple[str, int, int]],
    held: dict[tuple[str, int, int], tuple[list[str], ...]],
    *,
    found: set[tuple[str, int, int]],
    cooked: dict[tuple[str, int, int], tuple[str, int, int]],
    at: dict[tuple[str, str], list[tuple[int, int]]],
) -> str:
    """`Class.name` for a Class of the definitions `sample` that has few enough definitions of `name` to have them all
    printed, else "". `held` is chains_of() `sample` or more, `found` are the definitions of `name` and `cooked` has
    for each the span that is printed.
    """
    owners = dict.fromkeys(owner for span in sample if span in held for owner in sorted(innermost(held[span])))
    fit = [
        owner
        for owner in owners
        if owner not in ("prototype", "this", "constructor") and IDENT.fullmatch(owner) and IDENT.fullmatch(name)
    ]
    files = {path for path, _, _ in found}
    for owner in fit[:OWNERS_TRIED]:
        # Only the files that can hold it need an outline.
        holding = {path for path in files if may_hold(path, owner)}
        of_file = chains_of(name, {span for span in found if span[0] in holding}, at)
        its = outermost({cooked[span] for span, ways in of_file.items() if owner in innermost(ways)})
        if its and not too_long(its):
            return as_request(owner, name)
    return ""


def short_answer(
    request: str,
    walked: list[tuple[str, int, int]],
    variables: set[tuple[str, str, int, int]],
    asked: tuple[dict, dict, list[str]],
) -> tuple[str, list[tuple[str, int, int]]] | None:
    """For a name with more definitions in searched folders than are printed: the line that counts them by folder and
    says how to get one, and as many of their places as SHORT_CHARS holds, or SIBLING_PLACES where the line asks for
    a folder. None when nothing tells them apart, so that none can be asked for alone. `walked` are the definitions,
    `asked` is as in choose().
    """
    found, at, given = asked
    parts = SEPARATOR.split(request)
    name = parts[-1]
    if not found.get(name):  # a heading
        return None
    files = {path for path, _, _ in walked}
    cooked = {span: with_comment(span) for span in found[name]}
    # A request that already names a container can only be narrowed by folder or file. So can a C macro that makes
    # definitions, as TEST_F: what it is in is not what tells them apart.
    macro = MACRO.fullmatch(name) and all(os.path.splitext(path)[1][1:] in C_SUFFIXES for path in files)
    classed = len(parts) == 1 and not macro
    if len(files) == 1:
        searched = set(walked)
        inside = [span for span in cooked if cooked[span] in searched]
        ways = chains_of(name, set(inside), at) if classed else {}
        if len({frozenset(innermost(ways[span])) if span in ways else frozenset() for span in inside}) < 2:
            return None
    spans = in_turns(name, walked, variables)
    by_printed = {printed: span for span, printed in cooked.items()}
    shown = {path: as_argument(rev_display(path)) for path in files}

    def count_line(listed: int) -> str:
        cut = f" (first {listed} listed)" if listed < len(spans) else ""
        return on_one_line(
            f"readdef: {request}: {len(spans)} definitions, {total_lines(spans)} lines, source not printed{cut}"
        )

    if apart := side_by_side(spans, shown):
        parent, folders, count, example = apart
        listed = spans[:SIBLING_PLACES]
        set_qualified(name, chains_of(name, {by_printed[span] for span in listed}, at), cooked)
        where = f"{count} of them in {folders} folders side by side in {quoted(parent + '/')}"
        how = f"readdef {quoted(request)} {quoted(example)}"
        form = f'"names": {json.dumps([request])}, "paths": {json.dumps([example])}'
        line = f"{count_line(len(listed))}; {where}; pass the folder you mean, for example with {how} (MCP: {form})"
        return line, listed
    first_ones = [by_printed[span] for span in spans[:PLACE_BATCH]]
    held = chains_of(name, set(first_ones), at)
    set_qualified(name, held, cooked)
    first = spans[0]
    if len(files) == 1:
        where = f"all in {quoted(shown[first[0]])}"
    else:
        folders = per_folder(list(shown[path] for path, _, _ in walked))
        counted = folder_counts(folders, SHORT_CHARS // 4, apart=True)
        where = f"by folder: {counted}" if counted else f"all in {quoted(next(iter(folders)) + '/')}"
    hints, forms = [], []
    paths = [as_argument(rev_display(path)) for path in given]
    # With very many paths the command would not be worth its length.
    if (
        classed
        and len(" ".join(paths)) <= SHORT_CHARS // 8
        and (one := class_request(name, first_ones[:SHORT_ABOVE], held, found=found[name], cooked=cooked, at=at))
    ):
        owner = SEPARATOR.split(one)[0]
        hints.append(f"those in {owner} with readdef " + " ".join(map(quoted, [one, *paths])))
        forms.append(f'"names": {json.dumps([one])}' + (f', "paths": {json.dumps(paths)}' if paths else ""))
    if len(files) > 1:
        of_file: dict[str, list[tuple[str, int, int]]] = {}
        for span in walked:
            of_file.setdefault(span[0], []).append(span)
        # A file whose definitions all fit is printed whole, without a cut at the size limit.
        file = shown[next((span[0] for span in spans if total_lines(of_file[span[0]]) <= LINES), first[0])]
        hints.append(f"those of one file with readdef {quoted(request)} {quoted(file)}")
        forms.append(f'"names": {json.dumps([request])}, "paths": {json.dumps([file])}')
    elif not hints:
        location = f"{shown[first[0]]}:{first[1]}-{first[2]}"
        hints.append(f"one definition with readdef {quoted(location)}")
        forms.append(f'"locations": {json.dumps([location])}')

    def line(listed: int) -> str:
        return f"{count_line(listed)}; {where}; read {', or '.join(hints)} (MCP: {'; or '.join(forms)})"

    room = SHORT_CHARS - len(line(len(spans) - 1)) - 1
    listed: list[tuple[str, int, int]] = []
    for place, (path, a, b) in enumerate(spans):
        if place and not place % PLACE_BATCH:
            batch = {by_printed[span] for span in spans[place : place + PLACE_BATCH]}
            set_qualified(name, chains_of(name, batch, at), cooked)
        said = f" ({CALL.qualified[path, a, b]})" if (path, a, b) in CALL.qualified else ""
        room -= len(f"== {shown[path]}:{a}-{b}{said}\n")
        if room < 0 and listed:
            break
        listed.append((path, a, b))
    return line(len(listed)), listed


def in_containers(
    requests: list[str], found: dict[str, set[tuple[str, int, int]]], at: dict[tuple[str, str], list[tuple[int, int]]]
) -> tuple[dict[str, set[tuple[str, int, int]]], dict[str, str], bool, set[str], dict[str, tuple[set, str]]] | None:
    """The definitions of each request; for each request with none, though its name is defined, what to say of that;
    whether the second search of C and C++ failed; the files that ast-grep crashed on; and for each request whose
    name has one definition, which is not in the containers asked for: that definition, and its name with the
    containers it is in. `found` and `at` are from definitions() and places().

    None when ast-grep fails.
    """
    wanted: dict[str, set[tuple[str, int, int]]] = {}
    elsewhere: dict[str, str] = {}
    only: dict[str, tuple[set, str]] = {}
    parts = [SEPARATOR.split(request) for request in requests]
    held = sorted({span[0] for *outer, name in parts if outer for span in found.get(name, ())})
    outlined = outline(held) if held else ({}, False, set(), set(), set())
    if outlined is None:
        return None
    by_path, cut, _, unread, _ = outlined
    files: dict[str, tuple[list[str], list[str]]] = {}  # path -> lines, masked lines
    for request in requests:
        # A pattern expands to the captured names, which can hold separators or
        # parentheses (an operator's whole declarator); such a request is a
        # definition name itself, not a container and a name.
        if direct := found.get(request):
            wanted[request] = direct
            continue
        *outer, name = SEPARATOR.split(request)
        spans = found.get(name, set())
        if not outer or not spans:
            wanted[request] = spans
            continue
        wanted[request] = set()
        others = []
        for path, first, last in sorted(spans, key=lambda span: (set_apart(span[0]), span)):
            if normalized(path) in unread:  # what it is in is not known
                continue
            if path not in files:
                try:
                    files[path] = blanked(path)
                except (OSError, MemoryError):
                    continue  # like a file outline() marked unread: this span is left out
            lines, code = files[path]
            chain, bare, short = chains(define(at, name, (path, first, last)), by_path[path], lines, code)
            if is_in(outer, chain) or is_in(outer, bare) or is_in(outer, short):
                wanted[request].add((path, first, last))
            else:
                joint = SEPARATOR.search(request)
                assert joint is not None
                others.append((joint[0].join([*bare, name]), f"{path}:{first}"))
        if not wanted[request]:
            listed = ", ".join(f"{said} {place}" for said, place in others[:5])
            more = f", +{len(others) - 5} more" if len(others) > 5 else ""
            elsewhere[request] = f"; found: {listed}{more}" if others else ""
            # One definition in all: a second one that could not be read, and so is not listed, counts too.
            if others and len(spans) == 1:
                only[request] = set(spans), others[0][0]
    return wanted, elsewhere, cut, unread, only


# How many generations of parents are searched for a method.
PARENT_HOPS = 5


def from_parents(
    requests: list[str],
    found: dict[str, set[tuple[str, int, int]]],
    at: dict[tuple[str, str], list[tuple[int, int]]],
    paths: list[str],
) -> dict[str, tuple[set[tuple[str, int, int]], str]] | None:
    """For each `Class.name` or `Outer.Class.name` of `requests` whose Class has no `name`: the definitions of `name`
    in the nearest parents of Class that have one, with the line to say under them. The classes are searched in
    `paths`; `found` and `at` are of the names asked for. None when ast-grep fails.
    """
    out: dict[str, tuple[set[tuple[str, int, int]], str]] = {}
    known: dict[str, list[str]] = {}  # class -> its parents, so that one class is searched once
    for request in requests:
        parts = SEPARATOR.split(request)
        if len(parts) < 2 or not found.get(parts[-1]):
            continue
        *_, child, name = parts
        level, seen = [".".join(parts[:-1])], {child}  # an Outer.Class is the Class that is in Outer
        for _ in range(PARENT_HOPS):
            if unread := [cls for cls in level if cls not in known]:
                result = find([SEPARATOR.split(cls)[-1] for cls in unread], paths)
                if result is None:
                    return None
                matches, _, _, cleaned, _, _ = result
                where = places(matches + cleaned)
                classes = in_containers(unread, definitions(matches, cleaned)[0], where)
                if classes is None:
                    return None
                for cls in unread:
                    known[cls] = []
                    for span in sorted(classes[0].get(cls, ())):
                        with contextlib.suppress(OSError, MemoryError):
                            known[cls] += parents_of(define(where, SEPARATOR.split(cls)[-1], span))
            parents: list[str] = []
            for cls in level:
                parents += [parent for parent in known[cls] if parent not in seen]
                seen.update(known[cls])
            if not parents:
                break
            asked = {parent: f"{parent}.{name}" for parent in parents}
            inside = in_containers(list(asked.values()), found, at)
            if inside is None:
                return None
            if hits := {parent: inside[0][one] for parent, one in asked.items() if inside[0][one]}:
                said = f"{child} has no {name} of its own; this is from its parent {', '.join(hits)}"
                out[request] = (set().union(*hits.values()), said)
                break
            level = parents
    return out


def not_found_hints(names: list[str], paths: list[str], only: dict[str, tuple] | None = None) -> dict[str, str]:
    """For each of `names` that has no definition under `paths`, what a not-found line of a name lookup says after
    the name: the defined names close to it in spelling or words and where the word occurs, and where its
    repository defines it. Nothing for a name that is defined or has nothing to say, and nothing when ast-grep
    fails. `only` gets, for each name with one candidate, what print_only() prints of it."""
    code = [path for path in paths if not (path.lower().endswith(MARKDOWN) and os.path.isfile(path))]
    result = find(names, code) if names else None
    if result is None:
        return {}
    matches, stderr, lost, cleaned, _, candidates = result
    found = definitions(matches, cleaned)[0]
    missed = [name for name in names if name not in found]
    if not missed:
        return {}
    seen = rg_words(missed, paths)
    firsts: dict[str, str | tuple] = {}
    reads: list[list[dict]] = []
    outside: dict[str, set[tuple[str, int, int]]] = {}
    counts: dict[str, int] = {}
    away, why = defined_elsewhere(missed, paths, outside)
    say_unsearched(why, missed, away)
    broke = not_read(lost)
    said = hints(
        missed, paths, stderr, candidates, seen,
        broke=broke, titles={}, firsts=firsts, reads=reads, known=away, counts=counts,
    )  # fmt: skip
    if said is None:
        return {}
    if only is not None and not broke:
        headers: dict[tuple[str, int, int], dict] = {}  # the labels each block is printed under
        for name in missed:
            before = set(CALL.chosen)
            blocks, notes, labels, doubt = only_candidates(
                {name: name}, counts, outside, firsts, reads, requests=missed
            )
            for span, label in labels.items():
                if span not in before:  # printed once, also for a candidate of several names
                    headers[span] = {span: (label, True)}
                    only[name] = blocks, notes, doubt, headers[span]
                elif span in headers:  # whose header names this one too
                    headers[span][span] = (*headers[span][span][0], *label), True
    out = {}
    for name in missed:
        hint, _, _ = said.get(name, "").partition("\n")
        if defined := away.get(name):
            hint = f"{hint}; {defined}" if hint else defined
        if hint:
            out[name] = hint
    return out


def first_suggestions(
    asked: dict[str, str], firsts: dict[str, str | tuple], reads: list[list[dict]], named: set[str], requests: list[str]
) -> tuple[dict[tuple[str, int, int], bool], dict, dict[tuple[str, int, int], tuple[str, ...]], set]:
    """For --near: the blocks of the first suggestion for each request in `asked`, whose value is its name, with the
    lines under them, the labels of each, one per request, and definitions()'s doubtful ends. `firsts` and `reads`
    are of hints().
    """
    matches, cleaned = reads or ([], [])
    found, variables, doubt = definitions(matches, cleaned)
    wanted: dict[str, set] = {}
    notes: dict = {}
    askers: dict[str, list[str]] = {}
    for request, name in asked.items():
        if not (first := firsts.get(name)):
            continue
        if isinstance(first, str):
            word = first
            wanted[word] = found[word]
        else:
            word, path, _ = first
            sections = sections_by_heading(path, word)
            wanted[word] = set(sections)
            notes.update(sections)
        askers.setdefault(word, []).append(request)
    notes = {**notes_for(matches, wanted), **notes}
    wanted = {word: {with_comment(span) for span in spans} for word, spans in wanted.items()}
    variables = {(name, *with_comment((path, a, b))) for name, path, a, b in variables}
    labels = {}
    for word, spans in wanted.items():
        label = tuple(f"not found: {request}; showing {word}" for request in askers[word])
        labels.update(dict.fromkeys(spans, label))
    # A word that was asked for itself has its blocks, and what is said of them, already.
    words = [word for word in wanted if word not in requests]
    blocks = choose(words, wanted, variables, named, (found, places(matches + cleaned), None))
    notes = {with_comment(span): tail for span, tail in notes.items()}
    return blocks, notes, labels, {with_comment(span) for span in doubt}


def take_candidate(span: tuple[str, int, int], label: str) -> bool:
    """Whether the block of `span`, a candidate that was not asked for, is printed: it fits ONLY_EACH and what is left
    of ONLY_TOTAL. One that fits is added to CALL.chosen and counted once.
    """
    if span in CALL.chosen:
        return True
    size = block_chars(span, label)
    if size is None or size > ONLY_EACH or sum(CALL.chosen.values()) + size > ONLY_TOTAL:
        return False
    CALL.chosen[span] = size
    return True


def outside_definitions(
    asked: dict[str, str], outside: dict[str, set[tuple[str, int, int]]], reads: list[dict]
) -> tuple[dict[tuple[str, int, int], bool], dict[tuple[str, int, int], tuple[str, ...]], set[str]]:
    """For each request in `asked`, whose value is its name, that is defined outside the given paths (`outside` and
    `reads`, of defined_elsewhere()): the blocks of its definitions there and their labels, as only_candidates()
    gives them; and the requests that got theirs.

    Printed are definitions in the working folder alone, so of no file that a call without PATHs would not read, and
    of a Class.method those that Class holds. All of a request's or none: at most OUTSIDE_SHOWN, within OUTSIDE_TOTAL.
    """
    blocks: dict[tuple[str, int, int], bool] = {}
    labels: dict[tuple[str, int, int], tuple[str, ...]] = {}
    printed: set[str] = set()
    try:
        here = [os.path.realpath(".")]
    except OSError:  # a working folder that was deleted
        return blocks, labels, printed
    for request, name in asked.items():
        spans = {span for span in outside.get(name, ()) if under(span[0], here)}
        if spans and name != request:
            with contextlib.redirect_stdout(io.StringIO()):  # what cannot be read is left out, without a line
                inside = in_containers([request], {name: spans}, places(reads))
            spans = inside[0][request] if inside else set()
        shown = [with_comment(span) for span in outermost(spans)]
        label = f"not found: {request}; showing {request}, outside the given paths"
        if not shown or len(shown) > OUTSIDE_SHOWN:
            continue
        new = {span: block_chars(span, label) for span in shown if span not in CALL.chosen}
        sizes = [size for size in new.values() if size is not None]
        if len(sizes) < len(new) or sum(CALL.chosen.values()) + sum(sizes) > OUTSIDE_TOTAL:
            continue
        CALL.chosen.update(zip(new, sizes, strict=True))
        for span in shown:
            blocks[span] = True
            labels[span] = (*labels.get(span, ()), label)
        printed.add(request)
    return blocks, labels, printed


def only_candidates(
    asked: dict[str, str],
    counts: dict[str, int],
    outside: dict[str, set[tuple[str, int, int]]],
    firsts: dict[str, str | tuple],
    reads: list[list[dict]],
    *,
    requests: list[str],
) -> tuple[dict[tuple[str, int, int], bool], dict, dict[tuple[str, int, int], tuple[str, ...]], set]:
    """For each request in `asked`, whose value is its name, that has exactly one candidate, a suggestion of
    hints() (`counts`, `firsts`, `reads`) or a definition outside the given paths (`outside`): its block, as
    first_suggestions() gives them, when take_candidate() takes it.
    """
    blocks: dict[tuple[str, int, int], bool] = {}
    notes: dict = {}
    labels: dict[tuple[str, int, int], tuple[str, ...]] = {}
    doubt: set = set()
    for request, name in asked.items():
        away = outside.get(name, set())
        if counts.get(name, 0) + len(away) != 1:
            continue
        # A container asked for has to hold the candidate: of one outside the paths that is not known.
        if name != request and (away or not correction(request, str(firsts.get(name, "")), reads)):
            continue
        if away:
            path, first, last = next(iter(away))
            span = with_comment((path, first, last))
            more, more_notes, more_doubt = {span: True}, {}, set()
            said = {span: (f"not found: {request}; showing {name}, outside the given paths",)}
        else:
            more, more_notes, said, more_doubt = first_suggestions({request: name}, firsts, reads, set(), requests)
        if len(more) != 1:  # a heading with several sections
            continue
        span, source = next(iter(more.items()))
        if not source or not take_candidate(span, said[span][0]):
            continue
        blocks[span] = True
        notes.update(more_notes)
        labels[span] = labels.get(span, ()) + said[span]
        doubt |= more_doubt
    return blocks, notes, labels, doubt


def expanded(requests: list[str], found: dict[str, set[tuple[str, int, int]]]) -> list[str]:
    """Each request whose last part is a pattern, as one request per name in `found` that it matches; a pattern that
    matches nothing stays as it is, and is reported as not found."""
    out: list[str] = []
    for request in requests:
        parts = re.split(f"({SEPARATOR.pattern})", request)
        if is_pattern(parts[-1]):
            matched = sorted(name for name in found if re.fullmatch(name_rx(parts[-1]), name))
            out += ["".join([*parts[:-1], name]) for name in matched] or [request]
        else:
            out.append(request)
    return out


def lookup(
    requests: list[str],
    headings: list[str],
    paths: list[str],
    given: list[str],
    *,
    near: bool,
    file_of: dict[str, str] | None = None,
    folder_of: dict[str, str] | None = None,
    definitions_of: dict[str, int] | None = None,
    not_found: set[str] | None = None,
) -> (
    tuple[
        dict[tuple[str, int, int], bool],
        dict[tuple[str, int, int], list[str]],
        list[str],
        bool,
        set,
        dict,
        list[str],
        list[str],
    ]
    | None
):
    """The blocks to print for the names and headings asked for, the lines to say under them, a line for each one
    missing, whether a search failed, definitions()'s doubtful ends, with `near` the label of each block of a
    suggestion, the asked names that are not found but name an existing file readdef does not parse, which is
    printed whole instead, and for each misspelled request the one with the suggestion in its place, and the
    requests with no definition found. None when ast-grep fails. `not_found` gets the requests and headings that a
    "not found" line is for. `given` are the PATHs of the call, none when it
    has none. `definitions_of` gets the number of definitions found for each request. `file_of` names, for each name
    that is also such a file, the file it is. `folder_of` names, for each name that is also an existing folder, the
    folder: the one named first with a name after it stays the path that is searched when its name is not found, and a
    bare one prints its files whole instead of the not-found line.
    """
    markdown = [path for path in paths if path.lower().endswith(MARKDOWN) and os.path.isfile(path)]
    code = [path for path in paths if path not in markdown]
    names = list(dict.fromkeys(SEPARATOR.split(request)[-1] for request in requests))
    result = find(names, code) if names else ([], "", [], [], False, [])
    if result is None:
        return None
    matches, stderr, lost, cleaned, failed, candidates = result
    files = {m["file"] for m in matches}  # spelled as in ast-grep's status lines
    named = one_spelling(matches + cleaned, paths)
    found, variables, doubt = definitions(matches, cleaned)
    # A name that is also a folder stays the folder when only Rust modules have it: `tests` and `mod tests`.
    # With other paths given and not that folder, the name is searched like any other.
    for name in [name for name in found if folder_of and name in folder_of and (folder_of[name] in paths or not given)]:
        with contextlib.suppress(OSError):
            at = places(matches + cleaned)
            if all(is_module(define(at, name, span), read_lines(span[0])) for span in found[name]):
                del found[name]
    typed = set(requests)
    requests = expanded(requests, found)  # a pattern becomes one request per name it matches
    unwalked = [
        path for path in candidates or [] if os.path.splitext(path)[1][1:] not in WALKED and not script_suffix(path)
    ]
    failed |= bool(report_unsearched(stderr, code, files, unwalked, lost))
    inside = in_containers(requests, found, places(matches + cleaned))
    if inside is None:
        return None
    wanted, elsewhere, cut, crashed_inside, only = inside
    inherited = from_parents(list(elsewhere), found, places(matches + cleaned), code)
    if inherited is None:
        return None
    # A named file that ast-grep crashed on counts also when only the second of the two reads of it did.
    failed |= cut or bool(crashed_inside & {normalized(path) for path in code if os.path.isfile(path)})
    broke = not_read(lost) | crashed_inside  # what ast-grep crashed on
    note = ""
    unread_paths = {os.path.realpath(path) for path in broke}
    unread_paths |= {real for real, long in CALL.long_lines.items() if long}
    if unread_paths:
        what = "1 file was" if len(unread_paths) == 1 else f"{len(unread_paths)} files were"
        closed = sum(os.path.isdir(path) for path in unread_paths)
        if closed:
            what = "a folder was" if closed == 1 else f"{closed} folders were"
        note = f" ({what} not searched)"
    without = [r for r in requests if r not in found and SEPARATOR.split(r)[-1] not in found]
    queries = list(dict.fromkeys(requests + headings))
    folders = [path for path in code if os.path.isdir(path)]
    missed = list(dict.fromkeys(SEPARATOR.split(r)[-1] for r in without))
    seen = rg_words(missed, paths) if missed else {}  # read once, for the headings and for the hints
    others: list[str] = []  # the Markdown files of `folders` that may have a heading asked for
    if folders:
        if not missed:
            others = markdown_files(folders, headings) if headings else []
        else:
            cased = {name.casefold() for name in missed}  # a heading is compared without case
            hits = [at for word, at in seen.items() if word.casefold() in cased]
            others = sorted({file for at in hits for file, _ in at if file.lower().endswith(MARKDOWN)})
            others += markdown_files(folders, headings) if headings else []
    sections, other_case, unread = markdown_sections(queries, markdown, others, without + headings, set(requests))
    failed |= unread
    # Only what nothing matches as a whole is taken for the start of a heading.
    started = {
        heading: headings_by_start(heading, [*markdown, *others]) for heading in headings if heading not in sections
    }
    for request, (spans, _) in inherited.items():
        wanted[request] = spans
        del elsewhere[request]
    # A name asked for in a container it is not in, with one definition elsewhere: that one is printed too, and the
    # not-found line stays. Not for a name a pattern gave, which was not asked for, nor where the request is a
    # heading, or a file or folder that is printed instead: a folder is not when other PATHs are given.
    instead = {
        request: only[request]
        for request in elsewhere
        if CALL.names_alone
        and request in only
        and request in typed
        and request not in sections
        and request not in (file_of or {})
        and not (folder_of and request in folder_of and (folder_of[request] in paths or not given))
    }
    wanted |= {request: spans for request, (spans, _) in instead.items()}
    notes = notes_for(matches, wanted)
    for spans, said in inherited.values():
        for span in spans:
            notes.setdefault(span, []).append(said)
    for query, hits in sections.items():
        wanted[query] = wanted.get(query, set()) | hits.keys()
        notes.update(hits)
    wanted = {query: {with_comment(span) for span in spans} for query, spans in wanted.items()}
    if definitions_of is not None:
        definitions_of.update({query: len(outermost(spans)) for query, spans in wanted.items()})
    # A name that is not found prints the file it names whole, when readdef does not parse that file's type.
    fallen = [request for request in requests if file_of and request in file_of and not wanted.get(request)]
    # The folder named first is looked up as a name too: a real definition wins, and when none is found it stays
    # the path that is searched, so no not-found line is printed for it. A folder named as a bare name, not a path
    # of the call, prints its files whole instead, as a file of a type not parsed does — but only when no path was
    # given to scope the search, which a folder outside it must not widen.
    rooted = [
        request
        for request in requests
        if folder_of and request in folder_of and not wanted.get(request) and folder_of[request] in paths
    ]
    fallen += [
        request
        for request in requests
        if folder_of
        and request in folder_of
        and not wanted.get(request)
        and folder_of[request] not in paths
        and not given
    ]
    if fallen or rooted:
        elsewhere = {
            request: said for request, said in elsewhere.items() if request not in fallen and request not in rooted
        }
    variables = {(name, *with_comment((path, first, last))) for name, path, first, last in variables}
    notes = {with_comment(span): tail for span, tail in notes.items()}
    doubt = {with_comment(span) for span in doubt}
    missing = [f"readdef: not found: {r}{note}{said}" for r, said in elsewhere.items() if r not in sections]
    nowhere = [r for r in without if r not in sections and r not in fallen and r not in rooted]
    firsts: dict[str, str | tuple] = {}
    reads: list[list[dict]] = []
    counts: dict[str, int] = {}
    outside: dict[str, set[tuple[str, int, int]]] = {}
    away_reads: list[dict] = []
    if nowhere:
        missed = list(dict.fromkeys(SEPARATOR.split(r)[-1] for r in nowhere))
        # With `broke`, the place can be in what was not searched under the paths.
        away, why = ({}, "") if broke else defined_elsewhere(missed, given, outside, away_reads)
        # A bare name is taken for the start of a heading only where that cannot stand for code: every PATH is a
        # Markdown file given by name, and no definition of the name is found in their project. A REF:path has no
        # project that is searched.
        if not (code or broke or why) and all(rev_display(path) == path for path in markdown):
            bare = [r for r in nowhere if r == SEPARATOR.split(r)[-1] and r not in away and not is_pattern(r)]
            started |= {r: headings_by_start(r, markdown) for r in bare}
            nowhere = [r for r in nowhere if not started.get(r)]
    if nowhere:
        missed = list(dict.fromkeys(SEPARATOR.split(r)[-1] for r in nowhere))
        titles = {SEPARATOR.split(r)[-1]: other_case[r] for r in nowhere if r in other_case}
        said = hints(
            missed, paths, stderr, candidates, seen,
            broke=broke, titles=titles, firsts=firsts, reads=reads, known=away, counts=counts,
        )  # fmt: skip
        if said is None:
            return None
        # A name not found may be hidden by a syntax error in a searched file that holds it as a word; their error
        # nodes are collected here alone, in one run over those files, not by the searches above.
        status = re.findall(r"^sg: entity\|file\|(.*): language=", OS_ERROR.sub("", stderr), re.M)
        walked = {normalized(file) for file in status} if candidates is None else None
        chosen = {normalized(file) for file in candidates or []} | {
            normalized(path) for path in paths if os.path.isfile(path)
        }
        holding = {
            file
            for name in missed
            if name not in away  # where it is defined is known
            for word, at in seen.items()
            if word.casefold() == name.casefold()
            for file, _ in at
            if has_definitions(file)
            and normalized(file) not in broke
            and (normalized(file) in chosen or (walked is not None and normalized(file) in walked))
        }
        if holding:
            error_spans(sorted(holding))
        lines_said: set[str] = set()  # names, whose lines are printed once
        for request in nowhere:
            name = SEPARATOR.split(request)[-1]
            hint, _, lines = said.get(name, "").partition("\n")  # lines of files that are not parsed
            lines = "" if name in lines_said else lines
            lines_said.add(name)
            if defined := away.get(name):
                if name != request:
                    defined = f"{name} {defined}"  # the container asked for may not be the one there
                # What the given paths have is what was asked about, so it stays.
                hint = f"{hint}; {defined}" if hint else defined
            if not defined and (hidden := hidden_by_syntax(name, seen)):
                hint = f"{hint}; {hidden}" if hint else hidden
            said_of = f"readdef: not found: {request}{on_one_line(note)}" + (f"; {hint}" if hint else "")
            missing.append(f"{said_of}\n{lines}" if lines else said_of)
        if why and any(name not in away for name in missed):
            missing.append(on_one_line(f"readdef: not searched outside the paths: {why}"))
    missing += [f"readdef: not found: {h}" for h in headings if h not in sections and not started.get(h)]
    missing += [several_headings(query, found_by) for query, found_by in started.items() if len(found_by) > 1]
    labels: dict[tuple[str, int, int], tuple[tuple[str, ...], bool]] = {}
    for query, found_by in started.items():
        if len(found_by) == 1:
            ((span, (below, _, heading)),) = found_by.items()
            wanted[query], notes[span] = {span}, below
            label = f"{query}: taken as the start of {heading}"
            labels[span] = (*labels.get(span, ((), False))[0], label), False
    asked_for = {span for request, spans in wanted.items() if request not in instead for span in spans}
    for request, (_, shown_as) in instead.items():
        label = f"not found: {request}; showing {shown_as}"
        # True: not asked for, main() keeps it for the end of the call.
        for span in wanted[request]:
            if span not in asked_for:
                CALL.instead.add(span)
            labels[span] = (*labels.get(span, ((), False))[0], label), span not in asked_for
    blocks = choose(queries, wanted, variables, named, (found, places(matches + cleaned), given))
    more, more_notes, said_for, more_doubt = {}, {}, {}, set()
    asked = {r: SEPARATOR.split(r)[-1] for r in nowhere}
    theirs, their_labels, shown = outside_definitions(asked, outside, away_reads)
    asked = {request: name for request, name in asked.items() if request not in shown}
    if near:
        more, more_notes, said_for, more_doubt = first_suggestions(asked, firsts, reads, named, requests)
    elif asked and not broke:  # with `broke`, there may be another candidate in what was not searched
        more, more_notes, said_for, more_doubt = only_candidates(
            asked, counts, outside, firsts, reads, requests=requests
        )
    more = theirs | more
    said_for = {span: their_labels.get(span, ()) + said_for.get(span, ()) for span in their_labels | said_for}
    if more or said_for:
        for span, label in said_for.items():
            said, guess = labels.get(span, ((), span not in blocks))
            labels[span] = said + label, guess
        for span, source in more.items():
            blocks[span] = blocks.get(span, False) or source
        for span, tail in more_notes.items():
            notes[span] = list(dict.fromkeys(notes.get(span, []) + tail))
        doubt |= more_doubt
    if not_found is not None:
        not_found.update(elsewhere.keys() - sections.keys(), nowhere)
        not_found.update(h for h in headings if h not in sections and not started.get(h))
        not_found.update(query for query, found_by in started.items() if len(found_by) > 1)
    return blocks, notes, missing, failed, doubt, labels, fallen, without


def correction(request: str, word: str, reads: list[list[dict]]) -> str:
    """`request` with `word` as its last part, when a lookup of that finds a definition, else "". `reads` is of
    hints().
    """
    parts = re.split(f"({SEPARATOR.pattern})", request)
    corrected = "".join([*parts[:-1], word])
    # As an argument it would be read as a path.
    if os.path.exists(corrected) or os.path.splitext(corrected)[1][1:] in PATH_SUFFIXES:
        return ""
    if len(parts) > 1:  # the suggested name may be defined in other containers only
        matches, cleaned = reads
        with contextlib.redirect_stdout(io.StringIO()):  # the trial adds no line
            inside = in_containers([corrected], definitions(matches, cleaned)[0], places(matches + cleaned))
        if inside is None or not inside[0][corrected]:
            return ""
    return corrected


def look_in_files(
    scoped: dict[str, list[str]],
    *,
    near: bool,
    blocks: dict[tuple[str, int, int], bool],
    tails: dict[tuple[str, int, int], list[str]],
    missing: list[str],
    spelled: dict[tuple[str, int, int], tuple[str, int, int]],
    doubt: set[tuple[str, int, int]],
    labels: dict[tuple[str, int, int], tuple[tuple[str, ...], bool]],
    unfound: set[str],
) -> bool | None:
    """lookup() of the names of each FILE:NAME in its file alone, added to what the other arguments gave; `spelled`
    has the block that stands for a real file's lines, and `unfound` gets the real path of each file in which a name
    was not found. Whether a search failed, None when ast-grep does.
    """
    failed = False
    for file, names in scoped.items():
        # In another file a `#` starts a name, as of a JavaScript private method.
        headings = [name for name in names if name.startswith("#") and file.lower().endswith(MARKDOWN)]
        looked_up = lookup([name for name in names if name not in headings], headings, [file], [file], near=near)
        if looked_up is None:
            return None
        more, more_tails, more_missing, more_failed, more_doubt, more_labels, *_ = looked_up
        for (path, a, b), source in more.items():
            key = spelled.setdefault((os.path.realpath(path), a, b), (path, a, b))
            asked = key in blocks and not labels.get(key, ("", False))[1]
            blocks[key] = blocks.get(key, False) or source
            if tail := more_tails.get((path, a, b)):
                tails[key] = list(dict.fromkeys(tails.get(key, []) + tail))
            label, guess = more_labels.get((path, a, b), ((), False))
            if label:
                earlier = labels.get(key, ((), False))[0]
                labels[key] = (*earlier, *(one for one in label if one not in earlier)), guess and not asked
            elif key in labels:  # asked for here
                labels[key] = labels[key][0], False
        missing += [line.replace("not found: ", f"not found: {said_path(file)}:", 1) for line in more_missing]
        failed |= more_failed
        if more_missing or not more:
            unfound.add(os.path.realpath(file))
        doubt |= more_doubt
    return failed


same_build("4d157cd6681ee167")
