"""Headings, sections and releases of Markdown; it reads no source code."""

import errno
import os
import re

from readdef_defs import LISTED
from readdef_files import matching, say_not_listed, say_rg_errors
from readdef_source import MARKDOWN
from readdef_state import Def, rev_display
from readdef_text import (
    as_argument,
    lazy,
    normalized,
    not_stdin,
    on_one_line,
    one_line_name,
    said_path,
    same_build,
)

ATX = lazy(r" {0,3}(#{1,6})(?:\s|$)")
SETEXT = lazy(r" {0,3}(=+|-+)\s*$")
FENCE = lazy(r"\s*(`{3,}|~{3,})")
# A line that starts a quote, table, list item or indented code, so an underline below it makes no setext heading.
BLOCK_START = lazy(r" {4}|\t| {0,3}(?:[>|]|[-*+](?:\s|$)|\d+[.)]\s)")
# A release by its version, as the common changelog formats write the heading: `1.2.3`, `v1.2.3`, `[1.2.3]`,
# `Unreleased`, `[Unreleased]`, with or without a date or link after it (Keep a Changelog, release-please,
# conventional-changelog, towncrier's Markdown mode, GitHub's release notes). release_key() compares the version
# alone: without the brackets and a leading `v`, casefolded, and nothing after it.
RELEASE = lazy(
    r"\[?\s*(?:v)?(\d+(?:\.\d+)+(?:[-+.]?[0-9A-Za-z][0-9A-Za-z.-]*)?"
    # No `Unreleased work in API`, which names no release; `Unreleased changes` is one.
    r"|unreleased(?![0-9A-Za-z]|\s*\]?\s*(?!changes\b)[^\W\d_]))\s*\]?",
    re.I,
)


def plain_title(text: str) -> str:
    """A heading as it is compared, but for case: without #s, inline marks and link targets."""
    text = re.sub(r"\s+#+\s*$", "", text.strip().lstrip("#"))
    text = re.sub(r"\[([^\]]*)\](?:\([^)]*\)|\[[^\]]*\])", r"\1", text)
    return " ".join(re.sub(r"[`*_]", "", text).split())


def release_key(text: str) -> str | None:
    """The release `text` names, as it is compared: its version without brackets, a leading `v` and case, and
    nothing after it — a date or link is not part of it. None when `text` starts with no version or `Unreleased`.
    """
    m = RELEASE.match(text.strip().lstrip("#").strip())
    return m[1].casefold() if m else None


def md_headings(lines: list[str]) -> list[tuple[int, int, str]]:
    """The line (from 0), level and text of each heading; none in front matter or in a code fence."""
    headings: list[tuple[int, int, str]] = []
    start = 0
    if lines and lines[0].rstrip() == "---":
        start = next((n + 1 for n in range(1, len(lines)) if lines[n].rstrip() in ("---", "...")), 0)
    fence = ""
    text_line = -1  # the line that an underline would make a heading: a paragraph's first and only one
    after_break = True  # the line before is blank, a heading or the end of a fence
    for n in range(start, len(lines)):
        line = lines[n].rstrip()
        mark = FENCE.match(line)
        if fence:
            if mark and mark[1].startswith(fence) and not line[mark.end() :].strip():
                fence = ""
                after_break = True
            continue
        # Backticks after the first ones make it inline code.
        if mark and not (mark[1][0] == "`" and "`" in line[mark.end() :]):
            fence, text_line = mark[1], -1
            continue
        atx = ATX.match(line)
        underline = SETEXT.match(line) if text_line >= 0 else None
        if atx:
            headings.append((n, len(atx[1]), line[atx.end() :]))
        elif underline:
            headings.append((text_line, 1 if underline[1][0] == "=" else 2, lines[text_line]))
        text_line = n if after_break and line and not (atx or underline or BLOCK_START.match(line)) else -1
        after_break = bool(atx or underline) or not line
    return headings


def md_lines(path: str) -> list[str]:
    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            return f.read().removeprefix("\ufeff").split("\n")
    except MemoryError:
        raise OSError(errno.ENOMEM, os.strerror(errno.ENOMEM)) from None  # as read_lines() does


def md_section(
    path: str, lines: list[str], headings: list[tuple[int, int, str]], i: int, *, whole: bool = False
) -> tuple[tuple[str, int, int], list[str]]:
    """Heading `i`'s text up to the next heading as (path, first line, last line), and its subheadings.
    With `whole`, a release's whole section: up to the next heading of its own level or higher, so that its
    subsections are printed inside it and none is listed below it.
    """
    first, level, _ = headings[i]
    if whole:
        last = next((n for n, depth, _ in headings[i + 1 :] if depth <= level), len(lines))
    else:
        last = headings[i + 1][0] if i + 1 < len(headings) else len(lines)
    while last > first + 1 and not lines[last - 1].strip():
        last -= 1
    below = []
    if not whole:
        for n, depth, _ in headings[i + 1 :]:
            if depth <= level:
                break
            below.append(f"{one_line_name(path)}:{n + 1} {lines[n].strip()}")
    return (path, first + 1, last), below


def version_alone(wanted: str) -> str | None:
    """release_key() of `wanted`, a plain_title(), when no word follows the version; None otherwise: with words after
    it, as `1.1 Remove`, it is a heading like any other.
    """
    m = RELEASE.match(wanted)  # plain_title() has taken its #s off
    return m[1].casefold() if m and not re.search(r"[^\W\d_]", wanted[m.end() :]) else None


def sections_by_heading(
    path: str, heading: str, lines: list[str] | None = None, other_case: list[tuple] | None = None
) -> dict[tuple[str, int, int], list[str]]:
    """The sections of a Markdown file under `heading`, each with its subheadings.

    Case is ignored; with a list `other_case` it is not, and a heading that differs only in case goes there, as
    (title, path, line). A `heading` that is a release by its version, without words after it, is compared by the
    version alone, without case or the same-case rule; with words, as `1.1 Remove`, as any heading. A heading that
    is a release gets its whole section, subsections inside it. `Unreleased` is also a release whose heading says so
    after its version, as in `1.2.0 (unreleased)` or `[1.2.0] - Unreleased`.
    """
    if lines is None:
        try:
            lines = md_lines(path)
        except OSError:
            return {}  # a hint says less when the file cannot be read
    headings, wanted = md_headings(lines), plain_title(heading)
    key = version_alone(wanted)
    hits = []
    for i, (n, _, text) in enumerate(headings):
        title = plain_title(text)
        if key is not None:
            found = release_key(title)
            said = (
                key == "unreleased" and found and re.search(r"[-(\[\u2013\u2014]\s*unreleased\s*[\])]?$", title, re.I)
            )
            if found == key or said:
                hits.append(i)
            continue
        if title.casefold() != wanted.casefold():
            continue
        if other_case is None or title == wanted:
            hits.append(i)
        else:
            other_case.append((title, path, n + 1))
    return dict(
        md_section(path, lines, headings, i, whole=release_key(plain_title(headings[i][2])) is not None) for i in hits
    )


def headings_by_start(query: str, files: list[str]) -> dict[tuple[str, int, int], tuple[list[str], str, str]]:
    """The sections of the Markdown `files` whose heading starts with `query` and goes on after the end of a word, each
    with its subheadings, `path:line` and heading line: what stands for a query that nothing matches as a whole. Case is
    ignored. `#`s with a space after them give the level; `#Setup` is any level. Nothing for a release by its version,
    which is compared by that alone.
    """
    wanted = plain_title(query)
    if not wanted or version_alone(wanted):
        return {}
    marks = re.match(r"\s*(#+)\s", query)
    # No word goes on after the start, and `4` is no start of `4.9`.
    start = re.compile(re.escape(wanted) + r"(?!\w|(?<=\d)[.,]\d)", re.I)
    found: dict[tuple[str, int, int], tuple[list[str], str, str]] = {}
    seen: set[str] = set()
    for path in files:
        real = os.path.realpath(path)
        if real in seen or not os.path.isfile(path):
            continue
        seen.add(real)
        try:
            lines = md_lines(path)
        except OSError:
            continue  # markdown_sections() has said so
        headings = md_headings(lines)
        for i, (n, level, text) in enumerate(headings):
            title = plain_title(text)
            if (marks and level != len(marks[1])) or not start.match(title):
                continue
            span, below = md_section(path, lines, headings, i, whole=release_key(title) is not None)
            found[span] = below, f"{as_argument(rev_display(path))}:{n + 1}", lines[n].strip()
    return found


def several_headings(query: str, found: dict[tuple[str, int, int], tuple[list[str], str, str]]) -> str:
    """The not-found line for a `query` that starts several headings, those of headings_by_start(), and each of them."""
    places = [f"{place}: {heading}" for _, place, heading in found.values()]
    first = f" (first {LISTED} listed)" if len(places) > LISTED else ""
    said = on_one_line(f"readdef: not found: {query}; {len(places)} headings start so{first}; name one in full")
    return "\n".join([said, *places[:LISTED]])


def section_at(path: str, line: int) -> tuple[tuple[str, int, int], list[str]] | None:
    """The section of a Markdown file that line `line` is in, with its subheadings; None above the first heading."""
    lines = md_lines(path)
    headings = md_headings(lines)
    above = [i for i, (n, _, _) in enumerate(headings) if n < line]
    return md_section(path, lines, headings, above[-1]) if above and line <= len(lines) else None


def markdown_files(folders: list[str], queries: list[str]) -> list[str]:
    """The Markdown files under `folders` that may have a heading in `queries`.

    Only those that hold a word of one and are not gitignored.
    """
    search = ["--files-with-matches", "--type-add", "doc:*.{[mM][dD],[mM][aA][rR][kK][dD][oO][wW][nN]}"]
    search += ["--type", "doc", "--ignore-case", "--fixed-strings"]
    for query in queries:  # the longest word of each: marks and links stand between words
        # A release is searched by its version's digits, not by a `v` or brackets the heading may not have.
        word = release_key(plain_title(query)) or query
        search += ["-e", max(re.findall(r"[^\W_]+", word), key=len, default="")]
    errors: list[str] = []
    files = matching(search, folders, errors=errors)
    if files is None:
        say_not_listed(folders, errors)
    else:
        say_rg_errors(errors)
    return sorted(not_stdin(normalized(file)) for file in files or [])


def markdown_sections(
    names: list[str], files: list[str], others: list[str], walked: list[str], cased: set[str]
) -> tuple[dict[str, dict[tuple[str, int, int], list[str]]], dict[str, list[tuple]], bool]:
    """The sections under a heading of `names` in the Markdown `files`, and under one of `walked` in `others`.

    In `others`, a heading of `cased` counts only in the same case; the second value has those that differ in case.
    True when a file of `files` could not be read.
    """
    wanted = dict.fromkeys(files, names)
    if walked:
        seen = {os.path.realpath(file) for file in files}
        for file in others:
            real = os.path.realpath(file)
            if real not in seen and os.path.isfile(file):
                seen.add(real)
                wanted[file] = walked
    found: dict[str, dict[tuple[str, int, int], list[str]]] = {}
    other_case: dict[str, list[tuple]] = {}
    failed = False
    for file, queries in wanted.items():
        try:
            lines = md_lines(file)
        except OSError as e:
            print(f"readdef: not searched: {said_path(file)} ({e.strerror})")
            failed |= file in files
            continue
        for name in queries:
            near = other_case.setdefault(name, []) if name in cased and file not in files else None
            for span, below in sections_by_heading(file, name, lines, near).items():
                found.setdefault(name, {})[span] = below
    return found, other_case, failed


def has_heading(heading: str, paths: list[str]) -> bool:
    """Whether a Markdown file among `paths`, or under a folder of them, has `heading`."""
    files = [path for path in paths if path.lower().endswith(MARKDOWN) and os.path.isfile(path)]
    folders = [path for path in paths if os.path.isdir(path)]
    others = markdown_files(folders, [heading]) if folders else []
    return bool(markdown_sections([heading], files, others, [heading], set())[0])


def md_defs(path: str) -> tuple[list[Def], dict[Def, str]]:
    """The sections of the Markdown file `path` as definitions, and for each its line in an outline."""
    lines = md_lines(path)
    headings = md_headings(lines)
    defs, shown_as = [], {}
    for i, (n, level, text) in enumerate(headings):
        (_, first, last), _ = md_section(path, lines, headings, i, whole=release_key(plain_title(text)) is not None)
        d = Def(path, first, last, lines[n].strip(), n + 1, 0)
        span = f"{first}" if first == last else f"{first}-{last}"
        defs.append(d)
        shown_as[d] = f"{span} {'  ' * (level - 1)}{d.name}"
    return defs, shown_as


def sections_around(
    hits: list[tuple[str, int, str]],
) -> tuple[dict[tuple[str, int], tuple[str, int, int]], dict[tuple[str, int, int], str]]:
    """For each of `hits` in a Markdown file, by its path and line, the section to print: from the heading above it to
    the next one, or the text above the first heading. Then the heading line of each section, "" for that text.
    """
    numbers: dict[str, list[int]] = {}
    for path, number, _ in hits:
        if path.lower().endswith(MARKDOWN):
            numbers.setdefault(path, []).append(number)
    inner: dict[tuple[str, int], tuple[str, int, int]] = {}
    names: dict[tuple[str, int, int], str] = {}
    for path, in_file in numbers.items():
        try:
            lines = md_lines(path)
        except OSError:
            continue
        headings = [(0, 0, ""), *md_headings(lines)]  # the first one stands for the text above the headings
        for number in in_file:
            i = max(i for i, (n, _, _) in enumerate(headings) if n < number)
            span = md_section(path, lines, headings, i)[0]
            if number <= span[2]:  # not a blank line at its end
                inner[path, number] = span
                names[span] = lines[span[1] - 1].strip() if i else ""
    return inner, names


same_build("4d157cd6681ee167")
