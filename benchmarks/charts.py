#!/usr/bin/env python3
"""Draw the diagrams and charts of the documentation in docs/assets: `python3 benchmarks/charts.py`.

The benchmark chart and the traces are drawn from bench3.json and bench3-traces.json of the newest
results folder, the comparisons with other tools from the newest size.json with above.json (completeness), speed.json
with read.json (speed), those two with edit.json (speed-total) and headline.json (cost). The results are not published:
without them those pictures are left as they are.

Also holds the list prices with which tasks.py prices the runs it measured.
"""

import json
import math
import pathlib
import re
import statistics
import sys
import textwrap
from xml.sax.saxutils import escape

import headline_report

ASSETS = pathlib.Path(__file__).resolve().parent.parent / "docs" / "assets"
RESULTS = pathlib.Path(__file__).resolve().parent / "results"
RATE = 1.0677  # USD per euro, ECB reference rate of 28-12-2026
# List price in USD per million tokens by model family; a run's tokens at these prices add up to the cost the CLI logs.
PRICES = {"haiku": {"input": 0.10, "cache_write_5m": 0.125, "cache_write_1h": 0.20, "cache_read": 0.01, "output": 0.50}}
KINDS = (  # the kinds of tokens that priced() tells apart, the rows of a trace's token table
    ("Input tokens, not cached", ("input",)),
    ("Input tokens written to the cache", ("cache_write_1h", "cache_write_5m")),
    ("Input tokens read from the cache", ("cache_read",)),
    ("Output tokens", ("output",)),
)
DARK, BROWN, ORANGE = "#3b2a1a", "#7a6248", "#ff8205"  # titles and arrows; other text; box outlines and steps
TAN = "#c9b08a"  # in a comparison, another tool, and in a trace, the line from turn to turn and the answer
BASE = "#1673d6"  # the agent's built-in tools, the baseline, in every chart; readdef is orange
EDITED, FAILED, MISSED = "#1b8a6a", "#c62f2f", "#9a6200"  # in a trace: changed lines, a wrong result, a name not found
EDGE, SHADE = "#e3c48f", "#fdf1dc"  # lines that part a card, and the areas on it
BUILT_IN = ("rg", "rg-read", "no tool: Grep, Read a window")  # their keys in the results, and rg-read of with_read()
# A tool's name in the comparisons, by its key in the results.
NAMES = {
    "readdef": "readdef, command line",
    "readdef-mcp-stay": "readdef MCP",
    "rg": "rg only",
    "rg-read": "rg, then a read",
    "ast-outline": "ast-outline",
    "probe": "probe",
    "tilth": "tilth",
    "serena": "Serena",
    "octocode": "octocode",
    "pitlane": "pitlane",
    "cona": "cona",
    "sem": "sem",
    "no tool: Grep, Read a window": "rg, then a read *",
}
LANGUAGES = {"bash": "bash", "c": "C", "cpp": "C++", "go": "Go", "java": "Java", "javascript": "JavaScript"}
LANGUAGES |= {"kotlin": "Kotlin", "python": "Python", "rust": "Rust", "typescript": "TypeScript"}
# The lines of speed-total: (key, name, colour, dashes, key of the first lookup). `cona` in edit.json is
# `cona show --all`, which alone started without an index; `cona-show` is `cona show`. `rg-read` is from speed.json
# and read.json.
LINES = (
    ("readdef-mcp-stay", "readdef MCP", ORANGE, None, "readdef-mcp-stay"),
    ("readdef", "readdef, command line", ORANGE, "7 4", "readdef"),
    ("serena", "Serena", "#4a3aa7", None, "serena"),
    ("pitlane", "pitlane", "#1b8a6a", None, "pitlane"),
    ("cona-show", "cona show", "#8e1b4e", None, "cona"),
    ("sem", "sem", "#5b6472", None, "sem"),
    ("rg-read", "rg, then a read", BASE, "2 4", "rg-read"),
)
AFTER_EDIT = 0.05  # assumed share of lookups that follow a code edit
# The traces docs/examples.md shows besides the research and the code change one, by their `use` in bench3-traces.json:
# three ways of asking readdef, and a task picked by hand for its large saving.
USES = {
    "one": "One definition",
    "several": "Several at once",
    "message": "By a message",
    "large": "A rare large saving",
}
FONT = "system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"


def colour_of(tool):
    """The colour of a tool's bars."""
    if tool.startswith("readdef"):
        return ORANGE
    return BASE if tool in BUILT_IN else TAN


def words(x, y, content, *, size=13, colour=BROWN, weight=400, anchor="start", font=None):
    """A line of a diagram's text; the diagrams set their look on each element."""
    look = f'font-size="{size}" font-weight="{weight}" fill="{colour}" text-anchor="{anchor}"'
    look += f' font-family="{font}"' if font else ""
    return f'<text x="{x:g}" y="{y:g}" {look}>{escape(content)}</text>'


def panel(x, y, width, height, *, fill="#fff", stroke=ORANGE, thick=2, radius=10, dashes=None):
    look = f'rx="{radius}" fill="{fill}" stroke="{stroke}" stroke-width="{thick}"'
    look += f' stroke-dasharray="{dashes}"' if dashes else ""
    return f'<rect x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}" {look}/>'


def area(x, y, width, height, label, *, fill="#fdf1dc", stroke="#e3c48f"):
    """A tinted area that groups boxes, with its label."""
    tinted = panel(x, y, width, height, fill=fill, stroke=stroke, thick=2.5, radius=16)
    return tinted + words(x + 16, y + 26, label, size=15, weight=700)


def box(place, head, lines=(), *, number=None):
    """A white box at `place`, (x, y, width, height), with a bold title and short lines below it; with `number`, its
    place in the order of steps.
    """
    x, y, width, height = place
    left = x + (48 if number else 14)
    parts = [panel(x, y, width, height), words(left, y + 25, head, size=15, colour=DARK, weight=700)]
    parts += [words(left, y + 46 + 19 * row, content) for row, content in enumerate(lines)]
    if number:
        parts.append(circle(x + 24, y + height / 2, number))
    return "".join(parts)


def circle(x, y, number, colour=ORANGE):
    """The numbered circle of one step."""
    mark = f'<circle cx="{x:g}" cy="{y:g}" r="13" fill="{colour}"/>'
    return mark + words(x, y + 5, str(number), size=14, colour="#fff", weight=700, anchor="middle")


def arrow(path, *, both=False):
    """A dark arrow along the SVG path `path`; with `both`, with a head at each end."""
    start = ' marker-start="url(#k)"' if both else ""
    look = f'fill="none" stroke="{DARK}" stroke-width="2.2" marker-end="url(#k)"{start}'
    return f'<path d="{path}" {look}/>'


def rule(x1, y1, x2, y2, *, colour=DARK, thick=1.6, dashes=None):
    """A straight line, dashed with `dashes`."""
    look = f'stroke="{colour}" stroke-width="{thick}"' + (f' stroke-dasharray="{dashes}"' if dashes else "")
    return f'<path d="M{x1:g} {y1:g}L{x2:g} {y2:g}" {look}/>'


def card(width, height, title, description, parts):
    """A diagram: a cream card with a rounded frame, with a title and a description for screen readers."""
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img" aria-labelledby="t d" font-family="{FONT}">'
        f'<title id="t">{escape(title)}</title><desc id="d">{escape(description)}</desc>'
        '<defs><marker id="k" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{DARK}"/></marker></defs>'
    )
    back = panel(1, 1, width - 2, height - 2, fill="#fffaf2", stroke="#f0d9b5", radius=18)
    return head + back + "".join(parts) + "</svg>\n"


def architecture_picture():
    """How an agent reaches the code, and what readdef does with a call."""
    parts = [area(20, 20, 860, 394, "Your machine")]
    told = ["told when to call readdef", "by the text that", "readdef --agents prints"]
    parts.append(box((40, 66, 240, 116), "Coding agent", told))
    served = ["MCP server with one tool,", "read: it runs readdef for", "each call, returns its text"]
    parts.append(box((40, 270, 240, 116), "readdef-mcp (recommended)", served))
    parts.append(area(480, 62, 380, 336, "readdef", fill="#ffe9bf", stroke=ORANGE))
    parts.append(box((500, 104, 340, 70), "Picks the files", ["ripgrep: those that hold the name"], number=2))
    parts.append(box((500, 208, 340, 70), "Parses them", ["ast-grep; Markdown is read by heading"], number=3))
    parts.append(box((500, 312, 340, 70), "Prints whole definitions", ["with line numbers"], number=4))
    parts += [arrow("M670 176V206"), arrow("M670 280V310")]
    parts += [arrow("M282 112H478", both=True), circle(380, 90, 1)]
    for row, content in enumerate(["its shell runs", "readdef NAME PATH", "and reads the output"]):
        parts.append(words(380, 134 + 19 * row, content, colour=DARK, weight=700 if row == 1 else 400, anchor="middle"))
    parts.append(arrow("M160 184V268", both=True))
    parts.append(words(174, 222, "or calls the tool", colour=DARK))
    parts.append(words(174, 241, "read", colour=DARK, weight=700))
    parts.append(arrow("M282 328H478", both=True))
    parts.append(words(380, 350, "runs readdef", colour=DARK, anchor="middle"))
    parts.append(panel(20, 430, 860, 84))
    parts.append(words(34, 455, "A miss or a long answer says what to do next", size=15, colour=DARK, weight=700))
    parts.append(
        words(34, 476, "A name that is not found gets one line: names close to it, and where the word occurs.")
    )
    parts.append(
        words(34, 495, "At most 24,000 characters are printed; the last line then names what to ask for next.")
    )
    title = "How an agent reads code with readdef"
    description = (
        "A coding agent calls the tool of the MCP server (recommended), which runs readdef, or runs the command in "
        "its shell. readdef picks files with ripgrep, parses them with ast-grep and prints whole definitions with line "
        "numbers."
    )
    return card(900, 534, title, description, parts)


def agents_picture():
    """Two agent sessions with their own readdef-mcp servers, and what a server does with a call."""
    parts = [area(20, 20, 530, 216, "Session 1"), area(570, 20, 310, 216, "Session 2")]
    parts.append(box((40, 62, 280, 70), "main agent + 2 subagents", ["share one server process"]))
    parts.append(words(40, 156, "in Claude Code (documented); other harnesses differ.", size=12))
    parts.append(box((360, 62, 170, 86), "readdef-mcp", ["one per session", "over stdio"]))
    parts.append(arrow("M322 97H358"))
    parts.append(box((590, 62, 270, 46), "agent"))
    parts.append(box((590, 136, 270, 86), "readdef-mcp", ["its own process", "over stdio"]))
    parts.append(arrow("M725 110V134"))
    parts += [arrow("M285 238V274"), arrow("M725 238V274")]
    parts.append(area(20, 276, 860, 260, "Each server runs every call in one of two modes"))
    stayed = ["a fresh worker forked per call", "from the preloaded server"]
    parts.append(box((40, 322, 400, 86), "default", stayed))
    parts.append(box((480, 322, 400, 86), "READDEF_STAY_ALIVE=0", ["a fresh Python process", "per call"]))
    parts += [arrow("M240 410V444"), arrow("M680 410V444")]
    parts.append(panel(40, 446, 840, 70))
    parts.append(words(460, 471, "the code files", size=15, colour=DARK, weight=700, anchor="middle"))
    parts.append(words(460, 492, "read in both modes", anchor="middle"))
    parts.append(panel(20, 552, 860, 84))
    head = "Calls made at the same time run side by side; none waits for another"
    parts.append(words(34, 577, head, size=15, colour=DARK, weight=700))
    windows = "Windows has no os.fork: calls there run as with READDEF_STAY_ALIVE=0."
    parts.append(words(34, 598, windows))
    parts.append(words(34, 617, "The two sessions are separate processes: no server or worker is shared between them."))
    title = "Two agent sessions, each with its own readdef-mcp server"
    description = (
        "Two agent sessions each have their own readdef-mcp server process over stdio. In session 1 a main agent and "
        "two subagents share it, in Claude Code (documented); other harnesses differ. Nothing is shared between the "
        "sessions. Each server runs every call in one of two modes: default, a fresh worker forked per call from the "
        "preloaded server, or READDEF_STAY_ALIVE=0, as always on Windows, a fresh Python process per call. Both modes "
        "read the code files. In both, calls made at the same time run side by side."
    )
    return card(900, 656, title, description, parts)


def benchmark_picture(summary):
    """Cost, model turns and tool calls with readdef relative to without it, per group of tasks, as bars on an axis
    from 0 with their 95 % intervals. A result whose interval reaches 1.0 is hollow, with a note below it.
    """
    title = "With readdef, relative to Claude Code's own tools"
    parts = [words(34, 36, title, size=18, colour=DARK, weight=700)]
    said = "The blue dashed line at 1.0 is Claude Code's own tools, without readdef. The thin lines are 95 % intervals."
    parts.append(words(34, 57, said))
    parts.append(words(34, 90, "Tasks", size=15, colour=DARK, weight=700))
    groups = (("all", "All"), ("held-out", "Held-out"), ("research", "Research"), ("edit", "Edit"))
    rows = [(f"{name} {summary[key]['tasks']}", summary[key]["ratios"]) for key, name in groups]
    top, step, unit = 102, 40, 200  # of the first bar; from bar to bar; pixels for 1.0
    bottom = top + step * len(rows)
    parts += [words(34, top + 16 + step * row, label, colour=DARK) for row, (label, _) in enumerate(rows)]
    described = []
    for panel_number, (metric, heading) in enumerate(
        (("cost", "Cost"), ("turns", "Model turns"), ("tool_calls", "Tool calls"))
    ):
        left = 140 + 250 * panel_number
        parts.append(words(left, 90, heading, size=15, colour=DARK, weight=700))
        said = []
        for row, (label, ratios) in enumerate(rows):
            mean, (low, high) = ratios[metric]["mean"], ratios[metric]["interval"]
            y, middle = top + step * row, top + step * row + 11
            shown = f"{mean:.2f}×"
            if high < 1:
                parts.append(panel(left, y, unit * mean, 22, fill=ORANGE, thick=0, radius=0))
            else:
                parts.append(panel(left + 1, y + 1, unit * mean - 2, 20, radius=0))
                parts.append(words(left + 7, y + 35, "no saving shown", size=12, colour=DARK))
            parts.append(words(left + 7, y + 16, shown, colour=DARK, weight=700))
            parts.append(rule(left + unit * low, middle, left + unit * high, middle))
            parts += [rule(left + unit * end, middle - 6, left + unit * end, middle + 6) for end in (low, high)]
            note = "" if high < 1 else ", no saving shown"
            said.append(f"{label}: {shown} (95 % interval {low:.2f} to {high:.2f}{note})")
        described.append(f"{heading}: {', '.join(said)}.")
        parts.append(rule(left, top - 4, left, bottom, colour=BROWN, thick=1))
        parts.append(rule(left + unit, top - 6, left + unit, bottom, colour=BASE, thick=2.2, dashes="5 4"))
        for tick in (0, 0.5, 1):
            colour = BASE if tick == 1 else BROWN
            parts.append(words(left + unit * tick, bottom + 16, f"{tick:.1f}", size=12, colour=colour, anchor="middle"))
    return card(900, bottom + 32, title, " ".join(described), parts)


def wrapped(parts, x, y, content, chars, *, step=17, **look):
    """`content` from y down in lines of at most `chars` characters; returns the y of the next line."""
    for row in textwrap.wrap(content, chars):
        parts.append(words(x, y, row, **look))
        y += step
    return y


def spanned(first, last):
    return str(first) if first == last else f"{first}-{last}"


def counted(number, what):
    return f"{number:,} {what}{'' if number == 1 else 's'}"


def printed_in(found):
    """{file: ranges} as a count of lines and the first ranges of the first files."""
    total = sum(last - first + 1 for ranges in found.values() for first, last in ranges)
    files = []
    for path, ranges in list(found.items())[:3]:
        more = f" +{len(ranges) - 4} more" if len(ranges) > 4 else ""
        files.append(f"{path} {', '.join(spanned(*one) for one in ranges[:4])}{more}")
    more = f"; +{len(found) - 3} more files" if len(found) > 3 else ""
    return f"{counted(total, 'line')} in {counted(len(found), 'file')}: {'; '.join(files)}{more}"


def ranges_of(reads, hits):
    """(the printed ranges by file, the single lines of a search as ranges by file) of one call."""
    printed, single = {}, {}
    for path, first, last in reads:
        printed.setdefault(path, []).append((first, last))
    for path, numbers in hits.items():
        for number in numbers:
            ranges = single.setdefault(path, [])
            if ranges and number == ranges[-1][1] + 1:
                ranges[-1] = (ranges[-1][0], number)
            else:
                ranges.append((number, number))
    return printed, single


def listed(value):
    """A readdef argument as a list: a model also sends a single item as a bare string."""
    return [value] if isinstance(value, str) else value or []


def readdef_said(step):
    """The head and detail lines of a readdef call."""
    asked, reads = step["asked"], step["reads"]
    names, locations = listed(asked.get("names")), listed(asked.get("locations"))
    calls, outline, pattern = listed(asked.get("calls")), listed(asked.get("outline")), asked.get("pattern")
    paths = listed(asked.get("paths"))
    details = []
    if names or calls or pattern:
        narrowed = paths not in ([], ["."])
        details.append(f"searched only: {', '.join(paths)}" if narrowed else "searched the whole folder")
    if calls:
        head = "find calls"
        details += [f"calls of {name}" for name in calls]
    elif outline:
        head = f"list what is in {counted(len(outline), 'file')}"
    elif names:
        head = f"print {counted(len(names), 'definition')} by name"
    elif locations:
        head = f"print the code at {'these places' if len(locations) > 1 else 'this place'}"
    else:
        head = f"search for {pattern}"
    used = []
    for name in names:
        ranges = step.get("found", {}).get(name, [])
        used += ranges
        where = "; ".join(f"{path} lines {spanned(a, b)}" for path, a, b in ranges)
        details.append(f"{name} → {where or 'not printed'}")
    rest = [(path, a, b) for path, a, b in reads if not any(p == path and x <= a and b <= y for p, x, y in used)]
    if names and rest:
        details.append("also printed: " + printed_in(ranges_of(rest, {})[0]))
    for item in locations:
        place = re.fullmatch(r"(.+?):(\d+)(?:-(\d+))?", item)
        if not place:
            continue
        first, last = int(place[2]), int(place[3] or place[2])
        got = [(a, b) for path, a, b in reads if path == place[1] and a <= last and b >= first]
        exact = "got exactly those lines" if got == [(first, last)] else ", ".join(spanned(*one) for one in got)
        details.append(f"{item} → {exact or 'nothing printed'}")
    printed, single = ranges_of(reads, step["hits"])
    if pattern and printed:
        details.append("printed " + printed_in(printed))
    if single:
        details.append("got " + printed_in(single))
    if asked.get("style") == "code" and printed:
        details.append("comment and blank lines left out (style: code)")
    return head, details


def call_said(step, lengths):
    """What one call of a trace asked and got: its head, detail lines and tags (colour, text). `lengths` is
    {file: its number of lines}.
    """
    tool, asked = step["tool"], step["asked"]
    head, details, tags = "", [], []
    printed, single = ranges_of(step["reads"], step["hits"])
    if tool == "Read":
        file, offset, limit = asked["file_path"], asked.get("offset"), asked.get("limit")
        head = f"{file}:{spanned(offset or 1, (offset or 1) + limit - 1)}" if limit else file
        if step["reads"]:
            _, first, last = step["reads"][0]
            if not limit:
                whole = ", the whole file" if first == 1 and last >= lengths[file] else ""
                details.append(f"no range asked: got lines {spanned(first, last)}{whole}")
            elif (first, last) != (offset or 1, (offset or 1) + limit - 1):
                details.append(f"got lines {spanned(first, last)}")
    elif tool in ("Grep", "Glob"):
        head = asked["pattern"]
        where = [f"in {asked['path']}" if asked.get("path") not in (None, ".") else "in all files"]
        where += [f"files {asked['glob']}"] if asked.get("glob") else []
        where += [flag for flag in ("-i",) if asked.get(flag)]
        where += [f"{flag} {asked[flag]}" for flag in ("-A", "-B", "-C") if asked.get(flag)]
        details.append(" · ".join(where))
        if found := single or printed:
            details.append("got " + printed_in(found))
        else:
            tags.append((FAILED, "found nothing"))
    elif tool == "Edit":
        file, first, old, new = step["edited"]
        head = file
        if not old:
            details.append(f"{counted(new, 'line')} added after line {first - 1}")
        else:
            replaced = f"line{'s' if old > 1 else ''} {spanned(first, first + old - 1)}"
            details.append(f"{replaced} became {counted(new, 'line')}")
    elif tool == "Bash":
        head = asked["command"]
        if printed:
            details.append("printed " + printed_in(printed))
        if single:
            details.append("got " + printed_in(single))
    else:
        head, details = readdef_said(step)
    if step.get("failed"):
        tags.append((FAILED, "the call failed"))
    tags += [(MISSED, said) for said in step.get("trouble", [])]
    for note in step.get("notes", []):
        if re.match(r"no call found|not found|no match|over \d+", note):
            tags.append((MISSED, note))
        else:
            details.append(f"readdef added: {note}")
    return head, details, tags


def headline(parts, y, sides):
    """Cost, model turns and tool calls side by side: the change in large type over one bar per side."""
    metrics = (
        ("Cost, work only", lambda side: side["price"]["euro"], lambda value: f"€{value:.4f}", "less"),
        ("Model turns", lambda side: side["run"]["turns"], str, "fewer"),
        ("Tool calls", lambda side: side["run"]["tool_calls"], str, "fewer"),
    )
    for number, (label, value, shown, smaller) in enumerate(metrics):
        x = 34 + 284 * number
        before, after = (value(side) for side in sides)
        parts.append(panel(x, y, 264, 122, fill=SHADE, stroke=EDGE, thick=1.5))
        parts.append(words(x + 14, y + 24, label, size=15, colour=DARK, weight=700))
        figure = "same"
        if before != after:
            figure = f"{abs(after / before - 1):.0%} {'more' if after > before else smaller}" if before else "more"
        parts.append(words(x + 14, y + 55, figure, size=26, colour=FAILED if after > before else DARK, weight=700))
        for row, (side, name, fill) in enumerate(((before, "without", BASE), (after, "readdef MCP", ORANGE))):
            top = y + 68 + 18 * row
            long = max(2, 100 * side / max(before, after, 1e-12))
            parts.append(words(x + 14, top + 10, name, size=12))
            parts.append(panel(x + 92, top + 1, long, 11, fill=fill, thick=0, radius=2))
            parts.append(words(x + 98 + long, top + 10, shown(side), size=12, colour=DARK, weight=700))
        if not number:
            logged = " → ".join(f"€{side['price']['logged']:.4f}" for side in sides)
            parts.append(words(x + 14, y + 114, f"as logged: {logged}", size=12))
    return y + 122


def token_table(parts, y, sides):
    """Turns, calls, tokens and cost of the two runs, per kind of token."""
    counts = (("Requests to the model", "turns"), ("Tool calls", "tool_calls"))
    counts += (("Characters returned by tools", "chars"),)
    rows = [(label, [(side["run"][key], None) for side in sides], True) for label, key in counts]
    rows += [(label, [side["price"]["kinds"][n] for side in sides], True) for n, (label, _) in enumerate(KINDS)]
    totals = [(sum(tokens for tokens, _ in side["price"]["kinds"]), side["price"]["euro"]) for side in sides]
    rows.append(("Cost, work only", totals, False))
    rows.append(("Cost as logged", [(None, side["price"]["logged"]) for side in sides], False))
    parts.append(panel(34, y, 832, 62 + 20 * (len(rows) + 1), fill=SHADE, stroke=EDGE, thick=1.5))
    columns = ((430, 528, "Without readdef", BASE), (652, 750, "With readdef (MCP)", ORANGE))
    for tokens_x, euro_x, heading, fill in columns:
        parts.append(words(euro_x, y + 24, heading, colour=DARK, weight=700, anchor="end"))
        parts.append(panel(tokens_x - 88, y + 30, euro_x - tokens_x + 88, 4, fill=fill, thick=0, radius=2))
        parts.append(words(tokens_x, y + 49, "tokens or count", size=12, anchor="end"))
        parts.append(words(euro_x, y + 49, "euro cents", size=12, anchor="end"))
    parts.append(words(852, y + 24, "difference", colour=DARK, weight=700, anchor="end"))
    y += 72
    for label, cells, by_count in rows:
        look = {"colour": DARK, "weight": 700 if label == "Cost, work only" else 400}
        parts.append(words(48, y, label, **look))
        for (tokens, euro), (tokens_x, euro_x, *_) in zip(cells, columns, strict=True):
            if tokens is not None:
                parts.append(words(tokens_x, y, f"{tokens:,.0f}", anchor="end", **look))
            if euro is not None:
                parts.append(words(euro_x, y, f"{euro * 100:.3f}", anchor="end", **look))
        before, after = (cell[0 if by_count else 1] for cell in cells)
        difference = f"{100 * (after / before - 1):+.0f}%" if before else "-"
        parts.append(words(852, y, difference, anchor="end", **look))
        y += 20
    parts.append(words(48, y, "Result, checked by script", colour=DARK))
    for side, (_, euro_x, *_) in zip(sides, columns, strict=True):
        right = side["run"]["correct"]
        said = "right" if right else "wrong"
        parts.append(words(euro_x, y, said, colour=DARK if right else FAILED, anchor="end"))
    return y + 18


def file_map(parts, y, sides, lengths):
    """Per file and side one bar from the file's first line to its last: printed ranges as blocks under the numbers of
    their steps; below the bar the changed lines, and the single lines that a search or a list returned as ticks.
    """
    seen = []
    for side in sides:
        reads, hits, edits = {}, {}, {}
        for step in side["run"]["steps"]:
            for path, first, last in step["reads"]:
                fill = ORANGE if step["tool"] == "readdef" else BASE
                reads.setdefault(path, []).append((first, last, step["turn"], fill))
            for path, numbers in step["hits"].items():
                for number in numbers:
                    hits.setdefault(path, {}).setdefault(number, set()).add(step["turn"])
            if "edited" in step:
                path, first, old, _ = step["edited"]
                edits.setdefault(path, []).append((first, old, step["turn"]))
        seen.append((reads, hits, edits))
    files = sorted({path for reads, _, edits in seen for path in (*reads, *edits)})
    files = files or sorted({path for _, hits, _ in seen for path in hits})  # searches only: show where they hit
    for path in files:
        total, bottom = lengths[path], y + 44
        for x, (reads, hits, edits) in zip((34, 466), seen, strict=True):
            row = y + 16
            # A path breaks after a "/" or a "." where it can.
            for part in textwrap.wrap(path.replace("/", "/ ").replace(".", ". "), 22):
                part = part.replace("/ ", "/").replace(". ", ".")
                parts.append(words(x, row, part, size=11.5, colour=DARK, font=MONO))
                row += 14
            looked = path in reads or path in hits or path in edits
            said = [(f"{total:,} lines" + ("" if looked else " · not looked at"), BROWN)]
            if steps := sorted({one for found in hits.get(path, {}).values() for one in found}):
                said.append((f"ticks: step {', '.join(map(str, steps))}", BROWN))
            if steps := sorted({one for _, _, one in edits.get(path, [])}):
                said.append((f"green: edit, step {', '.join(map(str, steps))}", EDITED))
            for content, colour in said:
                parts.append(words(x, row, content, size=11.5, colour=colour))
                row += 14
            bottom = max(bottom, row)
            left, wide = x + 160, 240

            def at(number, left=left, wide=wide, total=total):
                return left + wide * min(number, total) / total

            parts.append(panel(left, y + 16, wide, 12, fill="#f0e4cf", thick=0, radius=0))
            labels = []
            for first, last, step, fill in sorted(reads.get(path, [])):
                start, long = at(first - 1), max(3, at(last) - at(first - 1))
                parts.append(panel(start, y + 16, long, 12, fill=fill, stroke=DARK, thick=0.6, radius=1))
                label = [start + long / 2, {step}]
                # Labels that would touch become one, with all their steps.
                while labels:
                    halves = sum(len(", ".join(map(str, one))) * 3.4 for one in (label[1], labels[-1][1]))
                    if label[0] - labels[-1][0] > halves + 6:
                        break
                    last_label = labels.pop()
                    label = [(last_label[0] + label[0]) / 2, last_label[1] | label[1]]
                labels.append(label)
            for centre, which in labels:
                content = ", ".join(map(str, sorted(which)))
                half = len(content) * 3.4
                middle = min(max(centre, left + half), left + wide - half)
                parts.append(words(middle, y + 12, content, size=11, colour=DARK, weight=700, anchor="middle"))
            for first, old, _ in edits.get(path, []):
                start = at(first - 1)
                long = max(3, at(first - 1 + old) - start)
                parts.append(panel(start, y + 30, long, 7, fill=EDITED, thick=0, radius=0))
            ticks = y + (39 if path in edits else 30)
            for number in hits.get(path, {}):
                parts.append(panel(at(number - 0.5) - 0.6, ticks, 1.3, 7, fill=DARK, thick=0, radius=0))
        y = bottom + 6
    end = y
    for x, (_, hits, _) in zip((34, 466), seen, strict=True):
        if rest := sorted(set(hits) - set(files)):
            more = f", +{len(rest) - 6} more" if len(rest) > 6 else ""
            note = f"Search hits only, nothing read around them, in {counted(len(rest), 'other file')}: "
            end = max(end, wrapped(parts, x, y + 14, note + ", ".join(rest[:6]) + more, 60, step=15, size=12))
    return end


def call_column(parts, x, y, side, *, lengths, peak):
    """The calls of one run, step by step: a numbered circle per reply of the model, a box per tool call with the text
    it returned as a bar, and the answer.
    """
    run, fill = side["run"], side["fill"]
    steps = run["steps"]
    replies = len({step["turn"] for step in steps})
    used = "1 reply that used tools" if replies == 1 else f"{replies} replies that used tools"
    summary = f"{used} · {counted(len(steps), 'call')} · {run['chars']:,} characters returned"
    parts.append(words(x, y, summary, size=12))
    y += 14
    below = None  # where the line to the next circle starts
    for turn in range(1, run["turns"] + 1):
        middle = y + 16
        if below:
            parts.append(rule(x + 13, below, x + 13, middle - 13, colour=TAN, thick=2))
        parts.append(circle(x + 13, middle, turn, fill))
        below = middle + 13
        if turn in run["thinking"]:
            parts.append(panel(x + 34, y + 4, 366, 24, fill="none", stroke=TAN, thick=1.2, radius=8, dashes="3 3"))
            parts.append(words(x + 46, y + 20, "thinking (its text is not recorded)", size=12))
            y += 32
        for step in (step for step in steps if step["turn"] == turn):
            head, details, tags = call_said(step, lengths)
            rows = textwrap.wrap(head, 47)
            if len(rows) > 3:
                rows = [*rows[:2], rows[2][:45] + " …"]
            body, down = [], y + 20
            body.append(words(x + 46, down, step["tool"], colour=DARK, weight=700))
            long = max(2, 190 * step["chars"] / peak)
            colour = ORANGE if step["tool"] == "readdef" else BASE
            body.append(panel(x + 110, down - 10, long, 11, fill=colour, thick=0, radius=2))
            body.append(words(x + 116 + long, down, f"{step['chars']:,} chars", size=12))
            down += 19
            for content in rows:
                body.append(words(x + 46, down, content, size=11.5, colour=DARK, font=MONO))
                down += 15
            for content in details:
                down = wrapped(body, x + 46, down + 1, content, 52, step=15, size=12) - 1
            for tagged, content in tags:
                for row in textwrap.wrap(content, 46):
                    body.append(panel(x + 44, down - 10, 7.2 * len(row) + 12, 15, fill=tagged, thick=0, radius=3))
                    body.append(words(x + 50, down + 1, row, size=11.5, colour="#fff", weight=700))
                    down += 17
            parts.append(panel(x + 34, y, 366, down - y - 4, stroke=colour, thick=1.6, radius=8))
            parts += body
            y = down + 2
        if turn == run["turns"]:
            parts.append(panel(x + 34, y, 366, 32, fill="none", stroke=TAN, thick=1.5, radius=8))
            parts.append(words(x + 46, y + 21, f"answer ({run['answer_chars']:,} chars)", colour=DARK))
            y += 38
        y += 10
    return y


def trace_picture(data, trace, peak):
    """One run without readdef and one with it, side by side: cost, tokens, the lines each read and changed, and every
    call. `data` is bench3-traces.json, `trace` one of its traces, `peak` the number of characters of the longest bar.
    """
    model_id = data["versions"]["model_id"][0]
    family = next((name for name in PRICES if name in model_id), None)
    if not family:
        sys.exit(f"no price for the model {model_id}: add it to PRICES in benchmarks/charts.py")
    model = re.sub(r"(\d)-(\d)", r"\1.\2", model_id).replace("-", " ").title()
    sides: list[dict] = []
    for side, fill in (("without", BASE), ("mcp", ORANGE)):
        run = trace["runs"][side]
        price = priced(run, trace["start"], PRICES[family])
        if not price:
            sys.exit(f"no token counts for a run of the task {trace['task']}: bench3-traces.json cannot be drawn")
        sides.append({"run": run, "fill": fill, "price": price})
    lengths, edits = trace["files"], trace["kind"] == "edit"
    before, after = (side["price"]["euro"] for side in sides)
    verdict = f"cost {abs(after / before - 1):.0%} {'higher' if after > before else 'lower'} with readdef"
    kind = "a code change" if edits else "a research question"
    use = trace.get("use")
    subject = f"{USES[use]}, {kind}" if use else kind[0].upper() + kind[1:]
    title = f"{subject} on {trace['tree']}: {verdict}"
    parts = [words(34, 36, title, size=18, colour=DARK, weight=700)]
    repo = trace["repo"]
    language = LANGUAGES[repo["language"]]
    where = f"{repo['url'].removeprefix('https://')} at commit {repo['commit'][:7]} ({repo['tag']})"
    parts.append(words(34, 58, f"Repository searched: {trace['tree']} ({language}), {where}."))
    size = f"The run had {repo['files']:,} files to search, of them {repo['code_files']:,} {language} files with "
    parts.append(words(34, 76, size + f"{repo['code_lines']:,} lines, comments and blank lines included."))
    y = headline(parts, 90, sides) + 12
    y = token_table(parts, y, sides) + 24
    rounds, right = trace["rounds"], trace["right"]
    one = (
        f"One run per side, the middle one by cost of {rounds}; right in {right['without']} of {rounds} runs without "
        f"readdef and {right['mcp']} of {rounds} with it."
    )
    y = wrapped(parts, 34, y, one, 120, colour=DARK, weight=700)
    if "rank" in trace:
        picked = (
            "Not typical, and not picked by the median rule of the other traces: chosen by hand for its large saving "
            f"and long run. Its mean cost with readdef is {trace['cost_ratio']:.2f}× that without, number "
            f"{trace['rank']} of {trace['tasks']} tasks by saving."
        )
        checks = []
        for side in sides:
            steps = side["run"]["steps"]
            edited = max((number for number, step in enumerate(steps) if "edited" in step), default=len(steps) - 1)
            checks.append(len(steps) - edited - 1)
        picked += (
            f" Calls after the edit: {checks[0]} without readdef and {checks[1]} with it, mostly to try the change; "
            "readdef reads code and runs nothing."
        )
    elif trace["group_size"] > 1:
        picked = (
            f"Its group has {trace['group_size']} tasks. The one drawn is, of those whose run without readdef made the "
            "usual number of tool calls, the one whose cost ratio is nearest the group's median."
        )
    else:
        picked = "The task is the only one of its group."
    y = wrapped(parts, 34, y, picked, 136, step=16, size=12)
    startup = (
        f"Startup of a new agent, {trace['start']:,} tokens (the median of the {rounds} runs without readdef), is "
        "counted as read from the cache. The difference is with against without; in the cost rows, that of the cost."
    )
    y = wrapped(parts, 34, y, startup, 136, step=16, size=12)
    y += 14
    parts.append(words(34, y, "The prompt", size=15, colour=DARK, weight=700))
    y += 22
    for paragraph in trace["prompt"].split("\n"):
        y = wrapped(parts, 34, y, paragraph.replace("`", ""), 120, colour=DARK) if paragraph else y + 6
    tools = "Read, Grep, Glob and Bash" + (", and Edit and Write" if edits else "")
    how = (
        f"How to read: left, Claude Code's own tools only ({tools}); right, the same plus readdef's MCP server and a "
        f"CLAUDE.md of {data['instructions_lines']} lines that says to use it. A numbered step is one reply of the "
        "model; the calls of one step were sent at once. The bar beside a call is the text it put into the model's "
        "context, in characters, on one scale in all six traces. Blue = built-in tools, orange = readdef. Dashed box: "
        "the reply held a thinking block; the transcript records neither its text nor its size."
    )
    y = wrapped(parts, 34, y + 6, how, 136, step=16, size=12)

    def section(y, heading, note=None):
        parts.append(rule(34, y, 866, y, colour=EDGE, thick=1.5))
        parts.append(words(34, y + 26, heading, size=15, colour=DARK, weight=700))
        y += 46
        if note:
            y = wrapped(parts, 34, y, note, 136, step=16, size=12)
        for x, name, side in zip((34, 466), ("Without readdef", "With readdef (MCP)"), sides, strict=True):
            parts.append(panel(x, y + 2, 12, 12, fill=side["fill"], thick=0, radius=3))
            parts.append(words(x + 18, y + 13, name, colour=DARK, weight=700))
        return y + 26

    looked = (
        "Each bar is one whole file as the run got it, first line to last; a file has the same scale left and right, "
        "different files do not. Blocks are lines printed (also the lines a search printed around its hits), under the "
        "numbers of the steps that printed them. Below a bar, ticks are single lines that a search or a list returned"
        + (", green marks the lines an edit changed." if edits else ".")
    )
    top = y + 4
    y = section(top, "Where the model looked", looked)
    head = y - 24
    y = file_map(parts, y, sides, lengths)
    parts.append(rule(450, head, 450, y, colour=EDGE, thick=1))
    top = y + 8
    y = section(top, "What it called, step by step")
    head = y - 24
    ends = [
        call_column(parts, x, y + 8, side, lengths=lengths, peak=peak) for x, side in zip((34, 466), sides, strict=True)
    ]
    y = max(ends)
    parts.append(rule(450, head, 450, y - 8, colour=EDGE, thick=1))
    parts.append(rule(34, y, 866, y, colour=EDGE, thick=1.5))
    checked = "a hidden check of the task passed on the changed files" if edits else "it matched the expected answer"
    notes = (
        f"Cost: Anthropic list price of {model}, at {RATE} USD per euro (ECB, 28-12-2026). Work only: what a new agent "
        "sends before it does anything (its system prompt, built-in tools and prompt) is priced as already cached; the "
        "tokens readdef adds are counted. As logged: with what this run found in the cache. A subscription is not "
        f"billed per run. Right: {checked}. Runs of {data['date']}, Claude Code {data['versions']['claude']}, a "
        f"development build of readdef {data['versions']['readdef']}. Each run's prompt began with a run id, left out "
        "here; commands are shown without their folders."
    )
    y = wrapped(parts, 34, y + 22, notes, 136, step=16, size=12)
    described = [f"{title}. {one}"]
    for side, name in zip(sides, ("Without readdef", "With readdef"), strict=True):
        run = side["run"]
        called = "; ".join(f"{step['tool']} {call_said(step, lengths)[0]}" for step in run["steps"])
        described.append(
            f"{name}: {run['turns']} model turns, {counted(run['tool_calls'], 'tool call')}, "
            f"€{side['price']['euro']:.4f}: {called}; then the answer."
        )
    return card(900, round(y + 4), title, " ".join(described), parts)


def named(tool, languages, of):
    """A tool's name, with the number of its languages when that is not all `of` them."""
    return NAMES[tool] if languages == of else f"{NAMES[tool]} ({languages} languages)"


def completeness_picture(size, sessions):
    """Per tool, of size.py's sampled functions: the share printed with every line, the share of those with comment or
    decorator lines above that got these too, and the text read for one function relative to readdef's.
    `size` is {language: summary}. A simulated read has no share of its own for the lines above: `sessions`, what
    agents without readdef got of them in recorded runs, gives the range for `rg`. Its text read is a range too, up to
    the same search with `sed -n` blocks of 160 lines.
    """
    rows = []
    for tool in (tool for tool in NAMES if any(tool in data["tools"] for data in size.values())):
        found = [data for data in size.values() if tool in data["tools"]]
        cells = [data["tools"][tool] for data in found]
        whole = 100 * sum(cell["whole"] for cell in cells) / sum(data["functions"] for data in found)
        if all(cell["printed_above"] is not None for cell in cells):
            above = 100 * sum(cell["printed_above"] for cell in cells) / sum(data["with_text_above"] for data in found)
            above = (above, above)
        else:  # simulated: of the functions whose first line a session showed, and of those it was shown whole
            seen = (sessions["first_line_seen"], sessions["body_read"])
            above = tuple(100 * kind["functions_with_all"] / kind["functions"] for kind in seen)
        read = tuple(
            statistics.geometric_mean(
                [data["tools"][key]["bytes"] / data["tools"]["readdef"]["bytes"] for data in found]
            )
            for key in (tool, "sed160" if tool == "rg" else tool)
        )
        # readdef was measured as the command; its text is the same through the MCP server.
        own = {"readdef": "readdef", "rg": "rg, then a read *"}
        name = own.get(tool) or named(tool, len(found), len(size))
        rows.append((tool, name, whole, above, read))
    rows.sort(key=lambda row: -row[2])
    functions = sum(data["functions"] for data in size.values())
    with_above = sum(data["with_text_above"] for data in size.values())
    title = "Getting one whole function by name"
    parts = [words(34, 36, title, size=18, colour=DARK, weight=700)]
    said = f"{functions:,} functions in {len(size)} languages, each asked for by name and file. readdef is orange, "
    said += "rg with a read blue."
    parts.append(words(34, 57, said))
    columns = (
        (240, "Every line printed", "higher is better"),
        (460, "Comment above too", "higher is better"),
        (680, "Text read", "readdef = 1, lower is better"),
    )
    for left, heading, note in columns:
        parts.append(words(left, 90, heading, size=15, colour=DARK, weight=700))
        parts.append(words(left, 107, note, size=12))
    most = max(row[4][1] for row in rows)
    described = []
    for number, (tool, name, whole, above, (least, greatest)) in enumerate(rows):
        y = 118 + 26 * number
        fill = colour_of(tool)
        parts.append(words(34, y + 14, name, colour=DARK, weight=700 if tool == "readdef" else 400))
        low, high = above
        second = f"{low:.1f} %" if low == high else f"{low:.0f}-{high:.0f} % ‡"
        third = f"{least:.2f}×" if least == greatest else f"{least:.2f}-{greatest:.2f}×"
        bars = (  # of each column: left edge, the bar's length, where its figure starts, the figure
            (240, 1.4 * whole, 1.4 * whole, f"{whole:.1f} %"),
            (460, 1.4 * low, 1.4 * high, second),
            (680, 130 * least / most, 130 * greatest / most, third),
        )
        for left, long, end, shown in bars:
            if long < end:  # the outline reaches to the higher figure
                parts.append(panel(left + 1, y + 1, end - 2, 16, fill="none", stroke=fill, radius=2))
            parts.append(panel(left, y, max(long, 1), 18, fill=fill, thick=0, radius=2))
            parts.append(words(left + end + 7, y + 14, shown, size=12, colour=DARK))
        described.append(f"{name}: {whole:.1f} %, {second}, {third}.")
    y = 118 + 26 * len(rows)
    shown_first, shown_whole = sessions["first_line_seen"], sessions["body_read"]
    notes = (
        "Every line: of every definition of that name in the file. Comment above: the share of the "
        f"{with_above} functions with comment or",
        "decorator lines above them that got those lines too. Text read: a miss includes the search and read after it.",
        "* Simulated, not run: rg, then reads until the function's end is in sight. Text read, solid: rg -A 20 and",
        "reads of 50 lines, then twice as many; outline: rg and sed -n blocks of 160 lines.",
        f"‡ Not this sample: {sessions['runs_without_readdef']} recorded Claude Haiku sessions without readdef, in "
        f"{len(sessions['by_tree'])} public repositories. All those lines were read for",
        f"{shown_first['functions_with_all']} of {shown_first['functions']} functions whose first line "
        f"a search or read showed (solid), and for {shown_whole['functions_with_all']} of "
        f"{shown_whole['functions']} shown whole (outline).",
    )
    parts += [words(34, y + 20 + 18 * row, note, size=12) for row, note in enumerate(notes)]
    description = "Per tool: functions printed with every line, then with the comment above, then the text read. "
    return card(900, y + 20 + 18 * len(notes), title, description + " ".join(described), parts)


def with_read(speed, read):
    """`speed`, speed.py's figures per language, with `rg-read` where `read` timed the second call of "rg, then a
    read": rg's median search plus the median read of the function's lines, both timed on the same sample.
    """
    found = {}
    for language, data in speed.items():
        found[language] = dict(data)
        for place in ("file", "folder"):
            if language in read["languages"] and "rg" in data[place]:
                seconds = data[place]["rg"]["median"] + read["languages"][language]["read"]
                found[language][place] = data[place] | {"rg-read": {"median": seconds}}
    return found


def speed_picture(speed, read):
    """Per tool the time of one lookup, in a named file and in a whole project, as the geometric mean over its
    languages of speed.py's medians. `speed` is {language: figures}, `read` the figures of read.json.
    """
    speed = with_read(speed, read)
    rows = []
    for tool in NAMES:
        places = [
            [data[place][tool]["median"] for data in speed.values() if tool in data[place]]
            for place in ("file", "folder")
        ]
        if all(places):
            times = [1000 * statistics.geometric_mean(found) for found in places]
            rows.append((tool, named(tool, len(places[1]), len(speed)), *times))
    rows.sort(key=lambda row: row[3])
    timed = {row[0] for row in rows}
    awaited = [tool for tool in headline_report.UNTIMED if tool not in timed]  # no bar, below the ranking
    title = "Time of one lookup, in milliseconds (lower is better)"
    parts = [words(34, 36, title, size=18, colour=DARK, weight=700)]
    said = (
        f"The median lookup: geometric mean over {len(speed)} languages, or those a tool handles. readdef is orange, "
    )
    said += "rg blue."
    parts.append(words(34, 57, said))
    parts.append(words(250, 90, "In a named file", size=15, colour=DARK, weight=700))
    parts.append(words(560, 90, "In a whole project", size=15, colour=DARK, weight=700))
    unit = 250 / max(time for row in rows for time in row[2:])
    described = []
    for number, (tool, name, file, folder) in enumerate(rows):
        y = 102 + 26 * number
        ours = tool.startswith("readdef")
        parts.append(words(34, y + 14, name, colour=DARK, weight=700 if ours else 400))
        for left, time in ((250, file), (560, folder)):
            parts.append(panel(left, y, max(unit * time, 1), 18, fill=colour_of(tool), thick=0, radius=2))
            parts.append(words(left + unit * time + 7, y + 14, f"{time:.0f} ms", size=12, colour=DARK))
        described.append(f"{name}: {file:.0f} ms in a file, {folder:.0f} ms in a project.")
    for number, tool in enumerate(awaited, len(rows)):
        y = 102 + 26 * number
        parts.append(words(34, y + 14, NAMES[tool], colour=DARK))
        parts += [words(left, y + 14, headline_report.NOT_TIMED, size=12) for left in (250, 560)]
        described.append(f"{NAMES[tool]}: {headline_report.NOT_TIMED}.")
    y = 102 + 26 * (len(rows) + len(awaited))
    notes = []
    builds = []
    for tool, name in NAMES.items():
        found = [data["index"][tool] for data in speed.values() if tool in data.get("index", {})]
        if found:
            builds.append(f"{name} {statistics.geometric_mean(found):.1f} s")
        elif tool in awaited:
            builds.append(f"{name} {headline_report.NOT_TIMED}")
    if builds:
        notes.append(f"readdef and rg need no index. Not in the bars, once per project: an index, {', '.join(builds)}.")
    if any(row[0] == "rg-read" for row in rows):
        notes.append("rg, then a read: rg's search and sed -n of the function's lines, each timed by itself, added.")
        notes.append("It takes two tool calls, so a model turn between them, which the time does not include.")
    once = [data["serena_once"] for data in speed.values() if "serena_once" in data]
    if once:
        start, first = (statistics.geometric_mean([data[key] for data in once]) for key in ("start", "first_project"))
        floor = "at least " if any(data["first_timed_out"] for data in once) else ""
        notes.append(
            f"Not in Serena's bars, once per session: its start, {start:.1f} s, and its first lookup in a project, "
            f"{floor}{first:.0f} s."
        )
    notes.append("One CPU of an Intel N150. No time for the model is counted.")
    parts += [words(34, y + 20 + 18 * row, note, size=12) for row, note in enumerate(notes)]
    return card(900, y + 20 + 18 * len(notes), title, " ".join(described + notes), parts)


def total_picture(edit, speed, read):
    """Per tool the time that N lookups in one project take together when some follow an edit, over N, both axes
    logarithmic. `edit` is {language: {tool: figures}}: the first lookup (`build`), one with no edit since the last
    (`steady`) and one right after an edit (`changed`), in seconds. rg keeps no index and runs no server, so each
    lookup of "rg, then a read", after an edit too, takes its search and read in with_read(speed, read).
    """
    timed = with_read(speed, read)
    edit = {name: dict(found) for name, found in edit.items()}
    for name in edit.keys() & timed.keys():
        if found := timed[name]["folder"].get("rg-read"):
            edit[name]["rg-read"] = dict.fromkeys(("build", "steady", "changed"), found["median"])
    languages = {tool: [name for name, found in edit.items() if tool in found] for tool, *_ in LINES}
    lines = {key: line for key, *line in LINES if languages[key]}

    def total(tool, count, over):
        first, values = lines[tool][3], []
        for language in over:
            later = edit[language][tool]
            each = (1 - AFTER_EDIT) * later["steady"] + AFTER_EDIT * later["changed"]
            values.append(edit[language][first]["build"] + (count - 1) * each)
        return statistics.geometric_mean(values)

    def ahead(tool, over):
        """The first number of lookups at which `tool`, over its languages, takes less than readdef MCP over `over`,
        or None.
        """
        ours = "readdef-mcp-stay"
        counted = range(1, 1001)
        return next((n for n in counted if total(tool, n, languages[tool]) < total(ours, n, over)), None)

    def duration(seconds):
        if seconds >= 60:
            return f"{seconds / 60:.1f} min"
        return f"{seconds:.0f} s" if seconds >= 10 else f"{seconds:.1f} s"

    counts = sorted({round(10 ** (step / 20)) for step in range(61)})  # evenly spaced on the logarithmic axis
    values = {tool: [total(tool, n, languages[tool]) for n in counts] for tool in lines}
    low = 10 ** math.floor(math.log10(min(map(min, values.values()))))
    high = max(map(max, values.values())) * 1.2
    left, right, top, bottom = 90, 640, 80, 440

    def across(count):
        return left + (right - left) * math.log10(count) / 3

    def up(seconds):
        return bottom - (bottom - top) * math.log(seconds / low) / math.log(high / low)

    title = "All lookups in a project together, with edits in between (lower is better)"
    parts = [words(34, 36, title, size=18, colour=DARK, weight=700)]
    parts.append(words(34, 57, "Includes building an index and starting a server. Both scales are logarithmic."))
    ticks = ((0.01, "0.01 s"), (0.1, "0.1 s"), (1, "1 s"), (10, "10 s"), (60, "1 min"), (600, "10 min"))
    for seconds, label in ticks:
        if low <= seconds <= high:
            parts.append(rule(left, up(seconds), right, up(seconds), colour="#f0d9b5", thick=1))
            parts.append(words(left - 8, up(seconds) + 4, label, size=12, anchor="end"))
    for count in (1, 10, 100, 1000):
        parts.append(words(across(count), bottom + 18, f"{count:,}", size=12, anchor="middle"))
    parts.append(words((left + right) / 2, bottom + 36, "lookups in the project", size=12, anchor="middle"))
    described = []
    last = -math.inf
    for tool in sorted(lines, key=lambda tool: -values[tool][-1]):
        name, colour, dashes, _ = lines[tool]
        points = "L".join(f"{across(n):.1f} {up(value):.1f}" for n, value in zip(counts, values[tool], strict=True))
        dashed = f' stroke-dasharray="{dashes}"' if dashes else ""
        parts.append(f'<path d="M{points}" fill="none" stroke="{colour}" stroke-width="2.8"{dashed}/>')
        # Each name stands at the end of its line, pushed down where two ends are closer than the words are high.
        at = up(values[tool][-1])
        last = max(at, last + 36)
        parts.append(rule(right, at, right + 14, last, colour=colour, thick=1.4))
        parts.append(words(right + 20, last, name, size=14, colour=colour, weight=700))
        detail = f"{duration(values[tool][-1])} at 1,000 · {len(languages[tool])} languages"
        parts.append(words(right + 20, last + 15, detail, size=12))
        described.append(f"{name}: {detail}.")
    for key, name, *_ in LINES:  # named below the lines' names, without a line
        if key in headline_report.UNTIMED and key not in lines:
            last += 36
            parts.append(words(right + 20, last, name, size=14, weight=700))
            parts.append(words(right + 20, last + 15, headline_report.NOT_TIMED, size=12))
            described.append(f"{name}: {headline_report.NOT_TIMED}.")
    others = [tool for tool in lines if not tool.startswith("readdef") and tool not in BUILT_IN]
    ours = "readdef-mcp-stay"
    crossed = {tool: ahead(tool, languages[ours]) for tool in others} if ours in lines else {}
    crossed = {tool: count for tool, count in crossed.items() if count is not None}
    for row, (tool, count) in enumerate(sorted(crossed.items(), key=lambda found: found[1])):
        x, y = across(count), up(total(tool, count, languages[tool]))
        parts.append(panel(x - 5, y - 5, 10, 10, fill="#fffaf2", stroke=lines[tool][1], thick=2.5, radius=5))
        label = f"{lines[tool][0]} ahead of readdef MCP from {count} lookups"
        parts.append(words(left + 12, top + 14 + 18 * row, label, size=12, colour=lines[tool][1], weight=700))
        described.append(f"{label}.")
    notes = [
        "Each further lookup: 95 % of its time with no edit since the last one, 5 % of it after an edit (assumed).",
        "Each line is a geometric mean over the languages that tool was timed in.",
    ]
    if crossed:
        same = [f"{lines[tool][0]} {ahead(tool, languages[tool])}" for tool in crossed]
        notes.append(f"Compared with readdef MCP on the same languages only, ahead from: {', '.join(same)} lookups.")
    twins = [edit[name]["cona-show"] for name in languages["cona-show"] if "twin_new" in edit[name]["cona-show"]]
    if lost := sum(not found["twin_new"] for found in twins):
        notes.append(
            f"In {lost} of {len(twins)} languages cona did not show a new function that had the name of an older one."
        )
    notes.append("Not timed after an edit: probe, octocode, ast-outline, tilth.")
    if "rg-read" in lines:
        notes.append("rg, then a read is worked out, not run with edits: N times its median search and read.")
        notes.append("It takes two tool calls a lookup, so a model turn between them, which the time does not include.")
        counted, theirs = range(1, 1001), languages["rg-read"]
        if ours in lines and all(total("rg-read", n, theirs) < total(ours, n, languages[ours]) for n in counted):
            notes.append("rg, then a read takes less time than readdef MCP at every number of lookups shown.")
    parts += [words(34, bottom + 60 + 18 * row, note, size=12) for row, note in enumerate(notes)]
    return card(900, bottom + 60 + 18 * len(notes), title, " ".join(described + notes), parts)


def cost_picture(headline):
    """Per tool the price of 1,000 lookups of one function, with what the sessions that make them pay once for its
    definitions and instructions. `headline` is {"context": context.py's figures, "languages": {language: headline.py's
    figures}}; the rules, the prices and the assumptions are those of headline_report.py. "rg, then a read" is a range:
    from reading windows of the file to reading the whole file.
    """
    context, languages = headline["context"], headline["languages"]
    measured = {tool for found in languages.values() for tool in found["summary"]["tools"]}
    tools = [tool for tool in NAMES if tool in measured]
    shared = [name for name, found in languages.items() if set(tools) <= set(found["summary"]["tools"])]
    rows = [row["tools"] for name in shared for row in languages[name]["rows"]]
    size, later = headline_report.SETTINGS[1]
    sessions = 1000 / headline_report.SESSION_CALLS

    def lookups(tool, place, found=rows):
        cells = [row[tool][place] for row in found]
        prices = [headline_report.cost(cell["code"], cell["call_bytes"], size, later) for cell in cells]
        return 1000 * statistics.mean(prices)

    def first(tool):
        return 100 * sum(row[tool]["folder"]["first"]["code"] for row in rows) / len(rows)

    def once(tool):
        return sessions * headline_report.session_cost(headline_report.session_tokens(context, tool), later)

    totals = sorted(tools, key=lambda tool: lookups(tool, "folder") + once(tool))
    upper = {"no tool: Grep, Read a window": "no tool: Grep, Read the file"}  # where a range ends
    title = "Cost of 1,000 lookups of one function (lower is better)"
    parts = [words(34, 36, title, size=18, colour=DARK, weight=700)]
    said = "Code only, at Claude Sonnet 5.6 prices. readdef is orange, rg with a read blue. The dark end of a bar is "
    said += "paid once a session."
    parts.append(words(34, 57, said))
    columns = (  # heading, the line below it, x, anchor
        ("First call", "found, in a project", 262, "end"),
        ("In a whole project", "lookups + once per session", 280, "start"),
        ("Named file", "same total", 730, "end"),
        ("Once a session", "tokens", 866, "end"),
    )
    for heading, note, x, anchor in columns:
        parts.append(words(x, 90, heading, size=15, colour=DARK, weight=700, anchor=anchor))
        parts.append(words(x, 107, note, size=12, anchor=anchor))
    unit = 230 / max(lookups(upper.get(tool, tool), "folder") + once(tool) for tool in tools)
    described = []
    for number, tool in enumerate(totals):
        y = 118 + 26 * number
        ours = tool == "readdef"
        paid, extra = lookups(tool, "folder"), once(tool)
        total, file = paid + extra, lookups(tool, "file") + extra
        tokens = headline_report.session_tokens(context, tool)
        parts.append(words(34, y + 14, NAMES[tool], colour=DARK, weight=700 if ours else 400))
        simulated = tool.startswith("no tool")
        found = "—" if simulated else f"{first(tool):.0f} %"
        parts.append(words(262, y + 14, found, size=12, colour=DARK, anchor="end"))
        end, shown, in_project = total, f"${total:.2f} = {paid:.2f} + {extra:.2f}", f"${total:.2f}"
        in_file = f"${file:.2f}"
        if other := upper.get(tool):
            end = lookups(other, "folder") + extra
            shown = in_project = f"${total:.2f}-{end:.2f}"
            in_file += f"-{lookups(other, 'file') + extra:.2f}"
            parts.append(panel(281, y + 1, unit * end - 2, 16, fill="none", stroke=colour_of(tool), radius=2))
        parts.append(panel(280, y, unit * paid, 18, fill=colour_of(tool), thick=0, radius=0))
        if extra:  # at least one unit wide, or the smallest share is not seen
            parts.append(panel(280 + unit * paid, y, max(unit * extra, 1.5), 18, fill=DARK, thick=0, radius=0))
        parts.append(words(280 + unit * end + 7, y + 14, shown, size=12, colour=DARK))
        parts.append(words(730, y + 14, in_file, size=12, colour=DARK, anchor="end"))
        parts.append(words(866, y + 14, f"{tokens:,.0f}", size=12, colour=DARK, anchor="end"))
        described.append(
            f"{NAMES[tool]}: {in_project} in a whole project, of which ${extra:.2f} once per session "
            f"({tokens:,.0f} tokens), {in_file} in a named file"
            + ("." if simulated else f", {found} found on the first call.")
        )
    notes = [
        f"Totals: 1,000 lookups, and the tool definitions and instructions of {sessions:.0f} sessions of "
        f"{headline_report.SESSION_CALLS} lookups.",
        f"Assumed: 4 bytes a token, {size:,} tokens of context and {later} later turns; per million tokens "
        "$2.50 cache write, $0.10 read, $10 output.",
        f"{len(rows)} functions in {', '.join(LANGUAGES[name] for name in shared)}, the languages in which every tool "
        "was measured. readdef as a command.",
    ]
    if "readdef-mcp" in context["tools"]:
        tokens = headline_report.session_tokens(context, "readdef-mcp")
        notes.append(
            f"readdef as an MCP server takes {tokens:,.0f} tokens a session, ${once('readdef-mcp'):.2f} of a total "
            f"instead of ${once('readdef'):.2f}."
        )
    others = [tool for tool in tools if tool != "readdef" and not tool.startswith("no tool")]
    cheaper = {}  # language: by how much another tool is below readdef in a named file
    for name, found in languages.items():
        sample = [row["tools"] for row in found["rows"]]
        least = min(lookups(tool, "file", sample) for tool in others if tool in found["summary"]["tools"])
        if (less := lookups("readdef", "file", sample) - least) > 0:
            cheaper[name] = less
    if "readdef" in tools and any(first(tool) > first("readdef") for tool in others):
        finds = [NAMES[tool] for tool in others if first(tool) > first("readdef")]
        notes.append(f"Found on the first call more often than by readdef: {', '.join(finds)}.")
    if cheaper:
        notes.append(
            f"In a named file another tool's lookups cost less than readdef's in "
            f"{', '.join(LANGUAGES[name] for name in cheaper)}, by up to ${max(cheaper.values()):.2f} per 1,000."
        )
    notes.append("* Simulated, not run: Claude Code's Grep for the definition, then Read. Solid: 80 lines at a time")
    notes.append(
        "from each hit until the end is in sight. Outline: the whole file, and 80 lines at a time past its limit."
    )
    notes.append("—: it always takes a second call.")
    y = 118 + 26 * len(totals)
    parts += [words(34, y + 20 + 18 * row, note, size=12) for row, note in enumerate(notes)]
    return card(900, y + 20 + 18 * len(notes), title, " ".join(described + notes), parts)


def latest(name):
    """The newest results folder with a file `name`, or None: the results are not published, so a clone has none."""
    found = sorted(RESULTS.glob(f"*/{name}"))
    return found[-1].parent if found else None


def benchmark_pictures(folder):
    """{name: SVG} of the pictures drawn from a results folder."""
    bench = json.loads((folder / "bench3.json").read_text(encoding="utf-8"))
    pictures = {"benchmark": benchmark_picture(bench["summary"])}
    if not (folder / "bench3-traces.json").is_file():
        return pictures
    data = json.loads((folder / "bench3-traces.json").read_text(encoding="utf-8"))
    calls = [step for trace in data["traces"] for run in trace["runs"].values() for step in run["steps"]]
    peak = max((step["chars"] for step in calls), default=0) or 1  # one scale for the bars of every trace
    for trace in data["traces"]:
        pictures[f"trace-{trace.get('use', trace['kind'])}"] = trace_picture(data, trace, peak)
    return pictures


def priced(run, start, price):
    """A traced run as if the agent was already running: its first `start` tokens are read from the cache, everything
    else it sent for the first time is written. Per kind (tokens, euro), the total in euro, and the total as logged.
    None for a run without its token counts.
    """
    if not run["tokens"] or not run["first"] or run["usd"] is None:
        return None
    moved = run["first"]["cache_read"] - start
    tokens = dict(run["tokens"])
    tokens["cache_write_1h"] += moved
    tokens["cache_read"] -= moved
    kinds = [
        (sum(tokens[key] for key in keys), sum(tokens[key] * price[key] for key in keys) / 1e6 / RATE)
        for _, keys in KINDS
    ]
    return {"kinds": kinds, "euro": sum(euro for _, euro in kinds), "logged": run["usd"] / RATE}


def main():
    pictures = {"architecture": architecture_picture(), "agents": agents_picture()}
    if folder := latest("bench3.json"):
        pictures |= benchmark_pictures(folder)
    comparisons = (  # a picture, the results files it is drawn from, and what draws it
        ("completeness", ("size.json", "above.json"), completeness_picture),
        ("speed", ("speed.json", "read.json"), speed_picture),
        ("speed-total", ("edit.json", "speed.json", "read.json"), total_picture),
        ("cost", ("headline.json",), cost_picture),
    )
    for name, files, draw in comparisons:
        found = [(latest(file), file) for file in files]
        if all(folder for folder, _ in found):
            pictures[name] = draw(*(json.loads((folder / file).read_text(encoding="utf-8")) for folder, file in found))
    drawn_from_results = {"benchmark", "trace-research", "trace-edit", *(name for name, _, _ in comparisons)}
    drawn_from_results |= {f"trace-{use}" for use in USES}
    if missing := sorted(drawn_from_results - set(pictures)):
        print(f"no data under {RESULTS}: left as they are: {', '.join(missing)}", file=sys.stderr)
    ASSETS.mkdir(parents=True, exist_ok=True)
    for name, picture in pictures.items():
        (ASSETS / f"{name}.svg").write_text(picture, encoding="utf-8")


if __name__ == "__main__":
    main()
