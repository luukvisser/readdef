#!/usr/bin/env python3
"""Draw docs/assets/{tasks,size,speed,multi,queries,trace-*}.svg from results: `python3 benchmarks/charts.py [FOLDER]`.

tasks.svg comes from the newest tasks.json and tasks-harder.json, each other chart from the newest
results/<date>-<version>/ folder that has its
result. With FOLDER, only the charts whose result is in that folder are drawn, from it. Without results, a chart says
that it is not measured yet. Each SVG has its own warm background, so it reads the same on a light and a dark page. Also
prints the tables of benchmarks/README.md by function length and by number of names.
Without FOLDER it also draws the three diagrams, architecture.svg, benchmark-setup.svg and agents.svg.
The trace-*.svg charts are drawn only from a traces.json; without one they stay as they are.
"""

import argparse
import json
import math
import pathlib
import re
import statistics
import sys
import textwrap
from xml.sax.saxutils import escape

BENCH = pathlib.Path(__file__).resolve().parent
RESULTS = BENCH / "results"
ASSETS = BENCH.parent / "docs" / "assets"
LANGUAGES = {
    "typescript": "TypeScript",
    "javascript": "JavaScript",
    "kotlin": "Kotlin",
    "java": "Java",
    "rust": "Rust",
    "go": "Go",
    "bash": "bash",
    "c": "C",
    "cpp": "C++",
    "python": "Python",
}
TOOLS = {
    "readdef": "readdef",
    "readdef-mcp": "readdef (MCP)",
    "readdef-mcp-stay": "readdef (MCP, stay-alive)",
    "ast-outline": "ast-outline",
    "probe": "probe",
    "tilth": "tilth",
    "tilth-each": "tilth, 1/call",
    "serena": "serena",
    "octocode": "octocode",
    "pitlane": "pitlane",
    "cona": "cona",
    "rg": "rg + read",
    "sed45": "rg + sed 45",
    "sed160": "rg + sed 160",
    "file": "whole file",
}
HABITS = ("sed45", "sed160", "file")  # simulated like rg + read; not in the per-language cells
TRACES = {  # the cases of traces.py, from simple to complex
    "one-function": "one function in one file",
    "several-definitions": "three definitions in three files",
    "error-message": "an error message traced to its cause",
}
TRACE_ARMS = ("without", "mcp")  # left and right in a trace
WITH = "With readdef (MCP)"  # the right side's name
RATE = 1.0677  # USD per euro, ECB reference rate of 28-12-2026
# List price in USD per million tokens by model family; a run's tokens at these prices add up to the cost the CLI logs.
PRICES = {"haiku": {"input": 0.10, "cache_write_5m": 0.125, "cache_write_1h": 0.20, "cache_read": 0.01, "output": 0.50}}
KINDS = (  # the rows of a trace's token table
    ("Input tokens, not cached", ("input",)),
    ("Input tokens written to the cache", ("cache_write_1h", "cache_write_5m")),
    ("Input tokens read from the cache", ("cache_read",)),
    ("Output tokens", ("output",)),
)
LONGEST = 5  # the ratio at which a bar of the size chart ends
PLACES = {"one": "in one file", "spread": "in {} files"}  # where the names of a request of multi.py are
HOTTEST = 4  # the ratio from which a cell of a heat table is fully red
HEAT = ((166, 217, 170), (245, 224, 138), (244, 162, 154))  # green, yellow, red: all light enough for dark text
DARK, BROWN, ORANGE = "#3b2a1a", "#7a6248", "#ff8205"  # titles and arrows; other text; box outlines and steps
FONT = "system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif"
STYLE = f"""
svg{{font:13px {FONT}}}
text{{fill:{DARK}}}.muted{{fill:{BROWN};font-size:12px}}.head{{font-weight:700}}
.back{{fill:#fffaf2;stroke:#f0d9b5;stroke-width:2}}.main,.less{{fill:{ORANGE}}}.other{{fill:#c8b08c}}.more{{fill:#e10500}}
.axis{{stroke:{BROWN}}}.rule{{stroke:#e3c48f}}.range{{stroke:{DARK};stroke-width:2}}.dot{{fill:{DARK}}}.cell{{fill:{DARK}}}
"""


def text(x, y, content, cls="", anchor="start"):
    return f'<text x="{x:g}" y="{y:g}" class="{cls}" text-anchor="{anchor}">{escape(str(content))}</text>'


def bar(x, y, width, height, cls, *, opacity=1):
    size = f'width="{max(width, 1):.1f}" height="{height:g}"'
    return f'<rect x="{x:g}" y="{y:g}" {size} rx="3" class="{cls}" opacity="{opacity:.2f}"/>'


def line(x1, y1, x2, y2, cls):
    return f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" class="{cls}"/>'


def svg(width, height, title, parts):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img"><title>{escape(title)}</title><style>{STYLE}</style>'
        f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" class="back"/>{"".join(parts)}</svg>\n'
    )


def placeholder(title):
    parts = [text(20, 30, title, "head"), text(20, 62, "<MEASURE> Not measured yet.", "muted")]
    return svg(760, 90, f"{title}: not measured yet", parts)


TASKS_TITLE = "Whole tasks with readdef's MCP server: change in % (below zero is better)"


def tasks_chart(sets):
    """`sets` is the stored results of tasks.py: tasks.json and, when measured, tasks-harder.json."""
    title = TASKS_TITLE
    columns = (("cost", "Cost", 270), ("turns", "Model turns", 430), ("tool_calls", "Tool calls", 590))
    scale = 1.4  # pixels per percent
    parts = [text(20, 28, title, "head")]
    for _, label, zero in columns:
        parts.append(text(zero, 54, label, "head", "middle"))
    parts.append(text(860, 54, "Right, without → with", "head", "end"))
    y = 66
    short = []
    for data in sets:
        for model, groups in data["summary"].items():
            found = groups["all"]
            parts.append(line(20, y + 2, 860, y + 2, "rule"))
            name = "Claude " + model.removeprefix("claude-").split("-")[0].capitalize()
            kind = "harder tasks" if "hard" in {task["group"] for task in data["tasks"]} else "tasks"
            label = f"{found['tasks']} {kind}, {name}"
            if planned := data.get("planned_rounds", {}).get(model):
                label += " *"
                of = f"{data['rounds'][model]} of {planned}"
                short.append(
                    f"* {of} planned rounds: the run of {name} on the {found['tasks']} {kind} was stopped early."
                )
            parts.append(text(20, y + 24, label))
            for key, _, zero in columns:
                ratio = found["ratios"][key]
                value = 100 * (ratio["mean"] - 1)
                low, high = (100 * (end - 1) * scale for end in ratio["interval"])
                width = abs(value) * scale
                left = zero - width if value < 0 else zero
                parts.append(bar(left, y + 13, width, 13, "less" if value < 0 else "more"))
                parts.append(line(zero + low, y + 19.5, zero + high, y + 19.5, "range"))
                parts.append(
                    text(zero, y + 42, f"{value:+.0f} [{low / scale:+.0f}, {high / scale:+.0f}]", "muted", "middle")
                )
            right = " → ".join("{}/{}".format(*found["correct"][side]) for side in ("without", "mcp"))
            parts.append(text(860, y + 24, right, "muted", "end"))
            y += 52
    parts += [line(zero, 62, zero, y - 4, "axis") for *_, zero in columns]
    notes = [
        "Each row is against the same tasks without readdef; a line is a 95 % interval.",
        "Public repositories; the tasks and their checks are the maintainers', the checks revised after the runs.",
        *short,
    ]
    parts += [text(20, y + 18 + 18 * number, note, "muted") for number, note in enumerate(notes)]
    return svg(880, y + 18 * len(notes) + 16, title, parts)


def queries_chart(data):
    title = "Simple questions to Claude Haiku: change with readdef, in % (below zero is better)"
    if not data:
        return placeholder(title)
    summary = data["summary"]
    arms = summary.get("arms", {})
    sides = (("With the command", "with"), ("MCP server", "mcp"), ("Only its tool", "forced"))
    rows = [(label, arms[arm]["overall"] if arm in arms else summary["overall"], arm) for label, arm in sides]
    rows = [row for row in rows if row[2] == "with" or row[2] in arms]
    groups = [("Questions about one function", rows, True)]
    if sites := summary.get("call sites"):
        rows = [
            (label, sites["arms"][arm]["overall"] if arm != "with" else sites["overall"], arm)
            for label, arm in sides
            if arm == "with" or arm in sites["arms"]
        ]
        groups.append(("Call sites: list every call of a function in a folder (right: the whole list)", rows, True))
    columns = (("weighted", "Cost", 270), ("tool_calls", "Tool calls", 470))

    def change(ratio):
        return 100 * (ratio - 1)

    every = [(found, spread) for _, rows, spread in groups for _, found, _ in rows]
    ends = [change(found["ratios"][key]["mean"]) for found, _ in every for key, *_ in columns]
    ends += [
        change(end)
        for found, spread in every
        if spread
        for key, *_ in columns
        for end in found["ratios"][key]["interval"]
    ]
    scale = 75 / max(1, *map(abs, ends))  # pixels per percent: the widest end stays inside its column
    parts = [text(20, 28, title, "head")]
    for _, label, zero in columns:
        parts.append(text(zero, 54, label, "head", "middle"))
    parts.append(text(740, 54, "Right, without → with", "head", "end"))
    y = 66
    for heading, rows, spread in groups:
        if heading:
            parts.append(line(20, y + 2, 740, y + 2, "rule"))
            parts.append(text(20, y + 22, heading, "muted"))
            y += 32
        for label, found, arm in rows:
            parts.append(text(20, y + 11, label))
            for key, _, zero in columns:
                ratio = found["ratios"][key]
                value = change(ratio["mean"])
                width = abs(value) * scale
                left = zero - width if value < 0 else zero
                parts.append(bar(left, y, width, 13, "less" if value < 0 else "more"))
                low, high = (change(end) * scale for end in ratio["interval"]) if spread else (value * scale,) * 2
                if spread:
                    parts.append(line(zero + low, y + 6.5, zero + high, y + 6.5, "range"))
                anchor = "end" if value < 0 else "start"
                x = zero + min(low, -width) - 5 if value < 0 else zero + max(high, width) + 5
                parts.append(text(x, y + 11, f"{value:+.0f}", "muted", anchor))
            right = " → ".join("{}/{}".format(*found["correct"][side]) for side in ("without", arm))
            parts.append(text(740, y + 11, right, "muted", "end"))
            y += 22
    parts += [line(zero, 62, zero, y - 4, "axis") for *_, zero in columns]
    simple = [question for question in data["questions"] if question.get("type") != "call sites"]
    modules = len({question["module"] for question in simple})
    others = len(data["questions"]) - len(simple)
    asked = f"{len(simple)} questions about {modules} Python modules"
    asked += f" and {others} about calls in their folders" if others else ""
    notes = [
        f"{asked}, {data['rounds']} runs on each side, model {', '.join(data['versions']['model_id'])}.",
        "Cost: tokens weighted by their price. A line is a 95 % interval. Each row is against runs without readdef.",
        "One small model and Python only, with questions picked so that readdef has something to do.",
    ]
    parts += [text(20, y + 18 + 18 * number, note, "muted") for number, note in enumerate(notes)]
    return svg(760, y + 18 * len(notes) + 16, title, parts)


def words(x, y, content, *, size=13, colour=BROWN, weight=400, anchor="start"):
    """A line of a diagram's text; the diagrams set their look on each element."""
    look = f'font-size="{size}" font-weight="{weight}" fill="{colour}" text-anchor="{anchor}"'
    return f'<text x="{x:g}" y="{y:g}" {look}>{escape(content)}</text>'


def panel(x, y, width, height, *, fill="#fff", stroke=ORANGE, thick=2, radius=10):
    look = f'rx="{radius}" fill="{fill}" stroke="{stroke}" stroke-width="{thick}"'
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


def circle(x, y, number):
    """The numbered circle of one step."""
    mark = f'<circle cx="{x:g}" cy="{y:g}" r="13" fill="{ORANGE}"/>'
    return mark + words(x, y + 5, str(number), size=14, colour="#fff", weight=700, anchor="middle")


def arrow(path, *, both=False):
    """A dark arrow along the SVG path `path`; with `both`, with a head at each end."""
    start = ' marker-start="url(#k)"' if both else ""
    look = f'fill="none" stroke="{DARK}" stroke-width="2.2" marker-end="url(#k)"{start}'
    return f'<path d="{path}" {look}/>'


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
    parts.append(box((40, 270, 240, 116), "readdef-mcp (optional)", served))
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
        "A coding agent runs the readdef command in its shell, or calls the tool of the optional MCP server, which "
        "runs it. readdef picks files with ripgrep, parses them with ast-grep and prints whole definitions with line "
        "numbers."
    )
    return card(900, 534, title, description, parts)


def setup_picture():
    """What the benchmarks run and where their figures go."""
    parts = [area(20, 20, 860, 454, "The benchmarks in benchmarks/")]
    pinned = ["repos.toml; tool versions in versions.toml"]
    parts.append(box((230, 62, 440, 64), "Public repositories at pinned commits", pinned))
    parts.append(
        box((60, 170, 360, 84), "run.py", ["what each tool prints and how long it", "takes, in Docker without network"])
    )
    parts.append(box((480, 170, 360, 84), "queries.py", ["Claude Haiku answers questions", "in a bubblewrap sandbox"]))
    parts.append(box((230, 298, 440, 64), "results/<date>-<version>/", ["numbers and versions"]))
    parts.append(box((230, 392, 440, 64), "charts.py", ["draws the charts in docs/assets"]))
    parts += [arrow("M340 126V168"), arrow("M560 126V168"), circle(450, 148, 1)]
    parts += [arrow("M340 254V296"), arrow("M560 254V296"), circle(450, 276, 2)]
    parts += [arrow("M450 362V390"), circle(478, 377, 3)]
    parts.append(panel(20, 490, 860, 84))
    parts.append(words(34, 515, "Each run records what it ran with", size=15, colour=DARK, weight=700))
    parts.append(words(34, 536, "Versions go into versions.json; a run with other versions gets a folder of its own."))
    parts.append(words(34, 555, "tasks.py and traces.py, which run Claude too, write to the same kind of folder."))
    title = "How readdef's benchmarks are run"
    description = (
        "run.py and queries.py measure repositories at pinned commits and write numbers and versions to a results "
        "folder, from which charts.py draws the charts."
    )
    return card(900, 594, title, description, parts)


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
    parts.append(box((40, 322, 400, 86), "default", ["a fresh readdef process", "per call"]))
    stayed = ["a fresh worker forked per call", "from the preloaded server"]
    parts.append(box((480, 322, 400, 86), "READDEF_STAY_ALIVE=1", stayed))
    parts += [arrow("M240 410V444"), arrow("M680 410V444")]
    parts.append(panel(40, 446, 840, 70))
    parts.append(words(460, 471, "the code files", size=15, colour=DARK, weight=700, anchor="middle"))
    parts.append(words(460, 492, "read in both modes", anchor="middle"))
    parts.append(panel(20, 552, 860, 84))
    head = "Calls made at the same time run side by side; none waits for another"
    parts.append(words(34, 577, head, size=15, colour=DARK, weight=700))
    windows = "In both modes on POSIX; on Windows, calls run one at a time and stay-alive cannot work (no os.fork)."
    parts.append(words(34, 598, windows))
    parts.append(words(34, 617, "The two sessions are separate processes: no server or worker is shared between them."))
    title = "Two agent sessions, each with its own readdef-mcp server"
    description = (
        "Two agent sessions each have their own readdef-mcp server process over stdio. In session 1 a main agent and "
        "two subagents share it, in Claude Code (documented); other harnesses differ. Nothing is shared between the "
        "sessions. Each server runs every call in one of two modes: default, a fresh readdef process per call, or "
        "READDEF_STAY_ALIVE=1, a fresh worker forked per call from the preloaded server. Both modes read the code "
        "files. Calls made at the same time run side by side; none waits for another."
    )
    return card(900, 656, title, description, parts)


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


def median_run(runs, cost):
    """The run in the middle by cost(run), the cheaper of the two middle ones; a run without a cost counts as the
    dearest.
    """
    ordered = sorted(runs, key=lambda run: (cost(run) is None, cost(run) or 0))
    return ordered[(len(ordered) - 1) // 2]


def flow(parts, x, y, content, cls, *, chars, step=15):
    """`content` in lines of at most `chars` characters from y down; returns the y of the next line."""
    for row in textwrap.wrap(str(content), chars):
        parts.append(text(x, y, row, cls))
        y += step
    return y


def block(x, y, width, height, fill, *, stroke="none", thick=1, radius=4):
    look = f'rx="{radius}" fill="{fill}" stroke="{stroke}" stroke-width="{thick}"'
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:g}" {look}/>'


def change(before, after):
    return f"{100 * (after / before - 1):+.0f}%" if before else "-"


def size_of(chars):
    return f"{chars} chars" if chars < 100 else f"{chars / 1000:.1f}k"


def span(first, last):
    return str(first) if first == last else f"{first}-{last}"


def listed(value):
    """A readdef argument as a list: a model also sends a single item as a bare string."""
    return [value] if isinstance(value, str) else value or []


def lines_in(found):
    """{file: ranges} as a count of lines and the first ranges of the first files."""
    total = sum(last - first + 1 for ranges in found.values() for first, last in ranges)
    files = []
    for path, ranges in list(found.items())[:4]:
        more = f" +{len(ranges) - 5} more" if len(ranges) > 5 else ""
        files.append(f"{path} {', '.join(span(*one) for one in ranges[:5])}{more}")
    more = f"; +{len(found) - 4} more files" if len(found) > 4 else ""
    plural = "" if total == 1 else "s"
    return f"{total} line{plural} in {len(found)} file{'' if len(found) == 1 else 's'}: {'; '.join(files)}{more}"


def grouped(reads):
    found = {}
    for path, first, last in reads:
        found.setdefault(path, []).append((first, last))
    return found


def described_readdef(step):
    """The head and detail lines of a readdef call."""
    asked, reads = step["asked"], step["reads"]
    names, locations = listed(asked.get("names")), listed(asked.get("locations"))
    outline, calls, pattern = listed(asked.get("outline")), listed(asked.get("calls")), asked.get("pattern")
    paths = listed(asked.get("paths"))
    details = []
    if names or calls or pattern:
        inside = f"searched only: {', '.join(paths)}" if paths not in ([], ["."]) else "searched the whole folder"
        details.append(("m", inside))
    if calls:
        head = "readdef (MCP): find calls"
        details += [("c", f"calls of {name}") for name in calls]
    elif outline:
        head = f"readdef (MCP): list what is in {len(outline)} file{'s' if len(outline) > 1 else ''}"
    elif names:
        head = f"readdef (MCP): print {len(names)} definition{'s' if len(names) > 1 else ''} by name"
    elif locations:
        head = f"readdef (MCP): print the code at {'these places' if len(locations) > 1 else 'this place'}"
    else:
        head = f"readdef (MCP): search for {pattern}" if pattern else "readdef (MCP)"
    used = []
    for name in names:
        ranges = step.get("found", {}).get(name, [])
        used += ranges
        where = "; ".join(f"{path} lines {span(a, b)} ({b - a + 1} lines)" for path, a, b in ranges)
        details.append(("c", f"{name} → {where or 'no block of its own told apart'}"))
    rest = [one for one in reads if one not in used]
    if names and rest:
        details.append(("m", "also printed: " + ", ".join(f"{path}:{span(a, b)}" for path, a, b in rest)))
    for item in locations:
        place = re.fullmatch(r"(.+?):(\d+)(?:-(\d+))?", item)
        if not place:
            continue
        file, first, last = place[1], int(place[2]), int(place[3] or place[2])
        got = [(a, b) for path, a, b in reads if path.endswith("/" + file) and a <= last and b >= first]
        ranges = ", ".join(span(*one) for one in got)
        if not got:
            details.append(("c", f"{item}: nothing printed"))
        elif got == [(first, last)]:
            details.append(("c", f"{item} → got exactly those lines"))
        else:
            details.append(("c", f"{item}: got {ranges}"))
    if pattern and reads:
        details.append(("m", "printed " + lines_in(grouped(reads))))
    if outline and step["hits"]:
        details.append(("m", f"{sum(map(len, step['hits'].values()))} definitions listed, without their code"))
    return head, details


def described(step, lengths):
    """What one call asked and what came back: its head, detail lines (class, text) and tags (colour, text).
    `lengths` is {file: its number of lines}.
    """
    tool, asked, reads = step["tool"], step["asked"], step["reads"]
    head, details, tags = tool, [], []
    hits = {path: [] for path in step["hits"]}
    for path, numbers in step["hits"].items():
        for number in numbers:
            if hits[path] and number == hits[path][-1][1] + 1:
                hits[path][-1][1] = number
            else:
                hits[path].append([number, number])
    failed = step.get("error") or step.get("denied")
    if tool == "Read":
        file, offset, limit = asked.get("file_path", ""), asked.get("offset"), asked.get("limit")
        first = offset or 1
        wanted = (first, first + limit - 1) if limit else None
        if wanted:
            head = f"Read {file}:{span(*wanted)}"
        else:
            head = f"Read {file} from line {offset}" if offset else f"Read {file} (no range asked)"
        if reads:
            path, a, b = reads[0]
            if wanted and wanted != (a, b):
                details.append(("m", f"asked {span(*wanted)}, got {span(a, b)}"))
            elif not wanted:
                whole = " (the whole file)" if a == 1 and b >= lengths[path] else f" of {lengths[path]}"
                details.append(("m", f"got lines {span(a, b)}{whole}"))
    elif tool in ("Grep", "Glob"):
        head = f"{tool} {asked.get('pattern', '')}"
        where = [f"in {asked['path']}" if asked.get("path") not in (None, ".") else "in all files"]
        where += [f"files {asked['glob']}"] if asked.get("glob") else []
        where += [f"{flag} {asked[flag]}" for flag in ("-A", "-B", "-C") if asked.get(flag)]
        details.append(("m", " · ".join(where)))
        found = hits or grouped(reads)
        if found:
            details.append(("m", "got " + lines_in(found)))
        elif tool == "Glob" or asked.get("output_mode") != "content":
            details.append(("m", "got file names or counts, no line of a file"))
        elif not failed:
            tags.append(("#c62f2f", "found nothing"))
    elif tool == "Bash":
        head = f"Bash {asked.get('command', '')}"
        if reads:
            details.append(("m", "printed " + lines_in(grouped(reads))))
        if hits:
            details.append(("m", "got " + lines_in(hits)))
        if not reads and not hits and not failed:
            details.append(("m", "lines read: not derived from the log"))
    elif tool == "readdef":
        head, details = described_readdef(step)
    if step.get("denied"):
        tags.append(("#c62f2f", "denied: not run"))
    elif failed:
        tags.append(("#c62f2f", "failed"))
    for note in step.get("notes", []):
        if re.match(r"no call found|not found|no match|over \d+", note):
            tags.append(("#9a6200", note))
        else:
            details.append(("m", f"readdef added: {note}"))
    return head, details, tags


def headline(parts, y, sides):
    """Cost, model turns and tool calls side by side: the change in large type over one bar per side."""
    metrics = (
        ("Cost (work only)", lambda side: side["price"]["euro"], lambda v: f"€{v:.4f}", "less"),
        ("Model turns", lambda side: side["run"]["turns"], str, "fewer"),
        ("Tool calls", lambda side: side["run"]["tool_calls"], str, "fewer"),
    )
    for number, (label, value, shown, smaller) in enumerate(metrics):
        x = 20 + 264 * number
        before, after = (value(side) for side in sides)
        parts.append(block(x, y, 252, 112, "#fdf1dc", radius=8))
        parts.append(text(x + 12, y + 20, label, "h"))
        if before == after:
            parts.append(text(x + 12, y + 50, "same", "delta"))
        else:
            word = "more" if after > before else smaller
            figure = f"{change(before, after)[1:]} {word}" if before else word
            parts.append(text(x + 12, y + 50, figure, "delta more" if after > before else "delta"))
        for row, (side, name, cls) in enumerate(((before, "without", "other"), (after, "readdef MCP", "main"))):
            top = y + 62 + 17 * row
            width = 100 * side / max(before, after, 1e-12)
            parts.append(text(x + 12, top + 10, name, "m"))
            parts.append(bar(x + 86, top + 1, width, 11, cls))
            parts.append(text(x + 92 + max(width, 1), top + 10, shown(side), "b"))
        if number == 0:
            logged = " → ".join(f"€{side['price']['logged']:.4f}" for side in sides)
            parts.append(text(x + 12, y + 105, f"as logged: {logged}", "m"))
    return y + 112


def token_table(parts, y, sides):
    """Requests, calls, tokens and cost of the two runs, per kind of token."""
    counts = (
        ("Requests to the model", lambda run: run["turns"]),
        ("Tool calls", lambda run: run["tool_calls"]),
        ("Characters returned by tools", lambda run: run["chars"]),
    )
    rows = [(label, [(value(side["run"]), None) for side in sides], "", "") for label, value in counts]
    for number, (label, _) in enumerate(KINDS):
        cells = [side["price"]["kinds"][number] for side in sides]
        rows.append((label, cells, change(cells[0][0], cells[1][0]), ""))
    totals = [(sum(tokens for tokens, _ in side["price"]["kinds"]), side["price"]["euro"]) for side in sides]
    rows.append(("Cost, work only", totals, change(totals[0][1], totals[1][1]), "h"))
    logged = [(None, side["price"]["logged"]) for side in sides]
    rows.append(("Cost as logged", logged, change(logged[0][1], logged[1][1]), "m"))
    for row in range(len(counts)):
        label, cells, _, cls = rows[row]
        rows[row] = (label, cells, change(cells[0][0], cells[1][0]), cls)
    parts.append(block(20, y, 780, 46 + 19 * (len(rows) + 1), "#fdf1dc", radius=8))
    tokens_at, euro_at = (390, 610), (480, 700)
    parts.append(text(euro_at[0], y + 20, "Without readdef", "h", "end"))
    parts.append(text(euro_at[1], y + 20, WITH, "h", "end"))
    parts.append(text(788, y + 20, "difference", "h", "end"))
    for tokens_x, euro_x in zip(tokens_at, euro_at, strict=True):
        parts.append(text(tokens_x, y + 36, "tokens or count", "m", "end"))
        parts.append(text(euro_x, y + 36, "euro cents", "m", "end"))
    y += 56
    for label, cells, difference, cls in rows:
        parts.append(text(32, y, label, cls))
        for (tokens, euro), tokens_x, euro_x in zip(cells, tokens_at, euro_at, strict=True):
            if tokens is not None:
                parts.append(text(tokens_x, y, f"{tokens:,.0f}", cls, "end"))
            if euro is not None:
                parts.append(text(euro_x, y, f"{euro * 100:.3f}", cls, "end"))
        parts.append(text(788, y, difference, cls, "end"))
        y += 19
    parts.append(text(32, y, "This answer, checked against the source"))
    for side, euro_x in zip(sides, euro_at, strict=True):
        parts.append(text(euro_x, y, "right" if side["run"]["correct"] else "wrong", "", "end"))
    return y + 9


def file_map(parts, y, sides, lengths):
    """Per file and side one bar from the file's first line to its last: printed ranges as blocks with the steps above,
    lines a search or a list returned as ticks below.
    """
    seen = []
    for side in sides:
        reads, hits = {}, {}
        for number, group in enumerate(side["groups"], 1):
            for step in group:
                for path, first, last in step["reads"]:
                    cls = "main" if step["tool"] == "readdef" else "other"
                    reads.setdefault(path, []).append((first, last, number, cls))
                for path, numbers in step["hits"].items():
                    for line_number in numbers:
                        hits.setdefault(path, {}).setdefault(line_number, set()).add(number)
        seen.append((reads, hits))
    files = sorted(set(seen[0][0]) | set(seen[1][0]))
    for path in files:
        total, bottom = lengths[path], y + 38
        for x, (reads, hits) in zip((20, 416), seen, strict=True):
            row = flow(parts, x, y + 16, path, "c", chars=22, step=13)
            steps = sorted({one for found in hits.get(path, {}).values() for one in found})
            unseen = path not in reads and path not in hits
            row = flow(parts, x, row, f"{total} lines{' · not looked at' if unseen else ''}", "m", chars=26, step=13)
            if steps:
                row = flow(parts, x, row, f"ticks: step {', '.join(map(str, steps))}", "m", chars=26, step=13)
            bottom = max(bottom, row)
            left, wide = x + 156, 228

            def at(number, left=left, wide=wide, total=total):
                return left + wide * min(number, total) / total

            parts.append(block(left, y + 14, wide, 11, "#f0e4cf", radius=0))
            labels = []
            for first, last, step, cls in sorted(reads.get(path, [])):
                start, width = at(first - 1), max(3, at(last) - at(first - 1))
                look = f'class="{cls}" stroke="{DARK}" stroke-width="0.6"'
                parts.append(f'<rect x="{start:.1f}" y="{y + 14:g}" width="{width:.1f}" height="11" {look}/>')
                label = [start + width / 2, {step}]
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
                parts.append(text(min(max(centre, left + half), left + wide - half), y + 10, content, "b", "middle"))
            for number in hits.get(path, {}):
                parts.append(block(at(number - 0.5) - 0.6, y + 27, 1.3, 7, DARK, radius=0))
        y = bottom + 4
    end = y
    for x, (_, hits) in zip((20, 416), seen, strict=True):
        rest = sorted(set(hits) - set(files))
        if rest:
            plural = "" if len(rest) == 1 else "s"
            more = f", +{len(rest) - 8} more" if len(rest) > 8 else ""
            note = f"Search hits only, nothing read around them, in {len(rest)} other file{plural}: "
            end = max(end, flow(parts, x, y + 14, note + ", ".join(rest[:8]) + more, "m", chars=62))
    return end


def thought(parts, x, y):
    """The entry for the thinking block of a reply; returns the y of the next line."""
    look = 'rx="4" fill="none" stroke="#a3906f" stroke-dasharray="3 3"'
    parts.append(f'<rect x="{x + 8}" y="{y - 12:g}" width="368" height="17" {look}/>')
    parts.append(text(x + 14, y, "thinking (its text is not recorded)", "m"))
    return y + 21


def call_column(parts, x, y, side, *, lengths, peak):
    """The calls of one run, those of one reply of the model in one frame."""
    run, groups = side["run"], side["groups"]
    calls = sum(map(len, groups))
    replies = "1 reply that used tools" if len(groups) == 1 else f"{len(groups)} replies that used tools"
    summary = f"{replies} · {calls} call{'' if calls == 1 else 's'} · {size_of(run['chars'])} characters returned"
    y = flow(parts, x, y, summary, "m", chars=66)
    price = side["price"]
    cost = f"€{price['euro']:.4f} list price, work only (€{price['logged']:.4f} as logged)"
    y = flow(parts, x, y, f"{cost} · answer {'right' if run['correct'] else 'wrong'}", "m", chars=66) - 6
    for number, group in enumerate(groups, 1):
        top, body = y, []
        title = f"step {number}: {f'{len(group)} calls at once' if len(group) > 1 else '1 call'}"
        body.append(text(x + 8, top + 16, title, "b"))
        y = top + 33
        if group[0]["turn"] in run["thinking"]:
            y = thought(body, x, y)
        for position, step in enumerate(group):
            if position:
                look = 'stroke="#a3906f" stroke-dasharray="3 3"'
                body.append(f'<line x1="{x + 8}" x2="{x + 376}" y1="{y - 9:g}" y2="{y - 9:g}" {look}/>')
                y += 5
            head, details, tags = described(step, lengths)
            width = max(2, 64 * step["chars"] / peak)
            body.append(bar(x + 266, y - 9, width, 11, "main" if step["tool"] == "readdef" else "other"))
            body.append(text(x + 271 + width, y, size_of(step["chars"]), "m"))
            rows = textwrap.wrap(head, 37)
            if len(rows) > 3:
                rows = [*rows[:2], rows[2][:35] + " …"]
            for row, content in enumerate(rows):
                body.append(text(x + (22 if row else 8), y, content, "c"))
                y += 14
            for cls, content in details:
                y = flow(body, x + 22, y, content, cls, chars=52 if cls == "c" else 56, step=14)
            for colour, content in tags:
                for row in textwrap.wrap(content, 50):
                    body.append(block(x + 20, y - 11, 7 * len(row) + 10, 15, colour, radius=3))
                    body.append(text(x + 25, y, row, "tag"))
                    y += 17
            y += 6
        many = len(group) > 1
        fill, stroke, thick = ("#fdf1dc", BROWN, 2) if many else ("none", "#e3c48f", 1)
        parts.append(block(x, top, 384, y - top - 8, fill, stroke=stroke, thick=thick, radius=6))
        parts += body
    answer = f"answer ({run['answer_chars']:,} chars)"
    if groups and groups[-1][0]["turn"] == run["turns"]:  # the run ended on a call: no reply of its own to frame
        parts.append(text(x + 8, y + 10, answer, "b"))
        return y + 18
    top, body = y, [text(x + 8, y + 16, f"step {len(groups) + 1}: the answer", "b")]
    y = top + 33
    if run["turns"] in run["thinking"]:
        y = thought(body, x, y)
    body.append(text(x + 8, y, answer, "c"))
    parts.append(block(x, top, 384, y - top + 8, "none", stroke="#e3c48f", radius=6))
    parts += body
    return y + 16


def shown_sides(data, case):
    """What a trace of `case` shows: the start cost in tokens, the runs of each side and, per side, its median run by
    cost with that cost and its calls by the model's reply. None when a median run lacks its token counts.
    """
    model = ", ".join(data["versions"]["model_id"])
    family = next((name for name in PRICES if name in model), None)
    if not family:
        sys.exit(f"no price for the model {model}: add it to PRICES in benchmarks/charts.py")
    runs = {arm: [run for run in data["runs"] if run["case"] == case and run["arm"] == arm] for arm in TRACE_ARMS}
    firsts = [run["first"]["tokens"] for run in runs["without"] if run["first"]]
    start = round(statistics.median(firsts)) if firsts else 0

    def cost(run):
        price = priced(run, start, PRICES[family])
        return price and price["euro"]

    sides = []
    for arm in TRACE_ARMS:
        run = median_run(runs[arm], cost)
        groups = {}
        for step in run["steps"]:
            groups.setdefault(step["turn"], []).append(step)
        sides.append({"run": run, "price": priced(run, start, PRICES[family]), "groups": list(groups.values())})
    return (model, family, start, runs, sides) if all(side["price"] for side in sides) else None


def trace_chart(data, case, peak=None):
    """The median run of each side of one case of traces.py side by side: cost, tokens, the lines each read and every
    call. `peak` is the number of characters of the longest size bar.
    """
    about = next((found for found in data["cases"] if found["id"] == case), None) if data else None
    if not about or not (shown := shown_sides(data, case)):
        return placeholder(f"Trace of one question: {TRACES[case]}")
    model, family, start, runs, sides = shown
    peak = peak or max([step["chars"] for side in sides for step in side["run"]["steps"]] + [1])
    lengths = data["files"]
    before, after = (side["price"]["euro"] for side in sides)
    percent = change(before, after)[1:]
    verdict = f"cost {percent} {'higher' if after > before else 'lower'}" if percent != "0%" else "same cost"
    title = f"{family.title()}: {TRACES[case]} · {verdict} with readdef"
    style = (
        ".title{font-size:18px;font-weight:700}.h{font-size:14px;font-weight:700}.delta{font-size:26px;font-weight:700}"
        f".m{{font-size:11px;fill:{BROWN}}}.b{{font-size:11px;font-weight:700}}.tag{{font-size:11px;font-weight:700;"
        "fill:#fff}.c{font-size:11px;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}"
    )
    parts = [f"<style>{style}</style>"]
    parts.append(text(20, 30, title, "title"))
    repo = data["repo"]
    where = f"{repo['url'].removeprefix('https://')} at commit {repo['commit'][:7]}"
    parts.append(text(20, 52, f"Repository searched: {repo['name']} ({repo['language']}), {where}", "muted"))
    size = (
        f"{repo['files']:,} files, {repo['lines']:,} lines: the {repo['counted']}, comments and blank lines included."
    )
    y = flow(parts, 20, 69, size, "muted", chars=116, step=17)
    y = headline(parts, y - 6, sides) + 12
    y = token_table(parts, y, sides) + 12
    right = ", ".join(
        f"{sum(run['correct'] for run in runs[arm])} of {len(runs[arm])} right {side}"
        for arm, side in zip(TRACE_ARMS, ("without readdef", "with it"), strict=True)
    )
    counts = " and ".join(str(count) for count in sorted({len(found) for found in runs.values()}))
    y = flow(parts, 20, y, f"One run per side, the median of {counts} by cost; {right}.", "b", chars=110)
    startup = (
        f"Startup of a new agent, {start:,} tokens, is counted as read from the cache. The difference is with against "
        "without; in the cost rows it is that of the cost."
    )
    y = flow(parts, 20, y, startup, "m", chars=124)
    parts.append(text(20, y + 16, "The prompt", "h"))
    y = flow(parts, 20, y + 36, about["prompt"].replace("`", ""), "", chars=108, step=17)
    how = (
        "How to read: left, the model with its built-in tools only; right, the same plus readdef's MCP server. "
        "Each frame "
        "is one reply of the model (a step): the calls inside one frame were sent at once, frames follow one after "
        "another. "
        "The bar beside a call is the text it put into the model's context, in characters (k = thousand), on one scale "
        "in all three traces. Orange = readdef. Tan = built-in tools: Read (print a file or lines of it), Grep (search "
        "text), Bash (a reading command)."
    )
    y = flow(parts, 20, y + 4, how, "m", chars=124)
    mark = "Dashed box: the reply held a thinking block; the transcript records neither its text nor its size."
    y = flow(parts, 20, y, mark, "m", chars=124)

    def section(y, heading, note=None):
        parts.append(line(20, y, 800, y, "rule"))
        parts.append(text(20, y + 22, heading, "h"))
        y += 40
        if note:
            y = flow(parts, 20, y, note, "m", chars=124)
        parts.append(text(20, y + 8, "Without readdef", "h"))
        parts.append(text(416, y + 8, WITH, "h"))
        return y + 18

    looked = (
        "Each bar is one whole file, first line to last; a file has the same scale left and right, different files do "
        "not. Blocks are lines printed (also the lines a search printed around its hits), numbered by the step that "
        "printed them; ticks below a bar are single lines a search returned."
    )
    top = y + 2
    y = file_map(parts, section(top, "Where the model looked", looked), sides, lengths)
    parts.append(line(408, top + 82, 408, y, "rule"))
    top = y + 8
    y = section(top, "What it called, step by step")
    ends = [
        call_column(parts, x, y + 8, side, lengths=lengths, peak=peak) for x, side in zip((20, 416), sides, strict=True)
    ]
    y = max(ends) + 4
    parts.append(line(408, top + 44, 408, y, "rule"))
    parts.append(line(20, y + 4, 800, y + 4, "rule"))
    footnote = (
        f"Cost: Anthropic list price, at {RATE} USD per euro (ECB, 28-12-2026). Work only: what a new agent sends "
        "before it does anything (its system prompt and built-in tools) is priced as already cached; the tokens "
        "readdef's tool adds are counted. As logged: with what this run found in the cache. A subscription is not "
        f"billed per run. Model {model}, readdef {data['versions']['readdef']}."
    )
    y = flow(parts, 20, y + 22, footnote, "m", chars=124)
    return svg(820, y + 6, title, parts)


def trace_charts(data):
    """docs/assets/trace-<case>.svg from the content of a traces.json, or saying that it is not measured yet. The size
    bars of the three have one scale.
    """
    measured = [found["id"] for found in data["cases"]] if data else []
    shown = [found for case in TRACES if case in measured and (found := shown_sides(data, case))]
    peak = max((step["chars"] for *_, sides in shown for side in sides for step in side["run"]["steps"]), default=0)
    ASSETS.mkdir(parents=True, exist_ok=True)
    for case in TRACES:
        (ASSETS / f"trace-{case}.svg").write_text(trace_chart(data, case, peak), encoding="utf-8")


def newest(name, folder=None):
    found = sorted(folder.glob(name) if folder else RESULTS.glob(f"*/{name}"))
    return json.loads(found[-1].read_text()) if found else None


def mean_ratio(sizes, tool, key):
    """The geometric mean over the languages of the tool's bytes divided by readdef's."""
    ratios = [data["tools"][tool][key] / data["tools"]["readdef"][key] for data in sizes.values()]
    return math.exp(sum(map(math.log, ratios)) / len(ratios))


def share(sizes, tool, key, of):
    count = sum(data[of] for data in sizes.values())
    return 100 * sum(data["tools"][tool][key] for data in sizes.values()) / count


def geometric_mean(values):
    return math.exp(sum(map(math.log, values)) / len(values))


def heat(ratio):
    """The color of a ratio: green up to 1, over yellow to red at HOTTEST, on the ratio's logarithm."""
    at = 2 * min(max(math.log(ratio) / math.log(HOTTEST), 0), 1)
    low = min(int(at), 1)
    mixed = (round(a + (b - a) * (at - low)) for a, b in zip(HEAT[low], HEAT[low + 1], strict=True))
    return "#" + "".join(f"{value:02x}" for value in mixed)


def cell(x, y, width, ratio, label):
    """One cell of a heat table: the color says what `label` says, so the color is never the only cue."""
    box = f'<rect x="{x:g}" y="{y:g}" width="{width:g}" height="24" rx="3" fill="{heat(ratio)}"/>'
    return box + text(x + width / 2, y + 16, label, "cell", "middle")


def heat_table(y, heads, rows, *, wide=105, form="{:.2f}×"):
    """A grid of ratios from `y`, one column of `wide` pixels per head, and its legend. Returns (parts, the y below)."""
    parts = [text(120 + wide * (column + 0.5), y, head, "muted", "middle") for column, head in enumerate(heads)]
    y += 8
    for label, ratios in rows:
        parts.append(text(20, y + 16, label))
        parts += [
            text(120 + wide * (column + 0.5), y + 16, "-", "muted", "middle")  # not supported
            if ratio is None
            else cell(120 + wide * column, y, wide - 5, ratio, form.format(ratio))
            for column, ratio in enumerate(ratios)
        ]
        y += 28
    parts.append(text(20, y + 18, "Color, log scale:", "muted"))
    steps = [HOTTEST ** (step / 4) for step in range(5)]
    for step, ratio in enumerate(steps):
        label = f"{'≤ ' if ratio == 1 else '≥ ' if ratio == HOTTEST else ''}{ratio:.2g}×"
        parts.append(cell(130 + 62 * step, y + 2, 58, ratio, label))
    return parts, y + 30


def columns(count, widest):
    """The width of a heat table's columns, `widest` at most, and of the chart that holds `count` of them."""
    wide = min(widest, max(72, 630 // count))
    return wide, max(760, 130 + wide * count)


def size_chart(sizes):
    title = "Text an agent reads to get one whole function, relative to readdef (lower is better)"
    if not sizes:
        return placeholder(title)
    # Per tool the languages it supports: its figures are over those.
    of_tool = {tool: {language: data for language, data in sizes.items() if tool in data["tools"]} for tool in TOOLS}
    tools = [tool for tool in TOOLS if of_tool[tool]]
    order = sorted(tools, key=lambda tool: mean_ratio(of_tool[tool], tool, "bytes"))
    largest = max(mean_ratio(of_tool[tool], tool, key) for tool in tools for key in ("bytes", "bytes_above"))
    widest = min(largest, LONGEST)
    parts = [text(20, 28, title, "head")]
    y = 50
    for heading, key, found, of in (
        ("The function alone", "bytes", "whole", "functions"),
        ("With the comments, decorators and annotations above it", "bytes_above", "printed_above", "with_text_above"),
    ):
        parts.append(text(20, y + 8, heading, "head"))
        parts.append(text(740, y + 8, "complete", "muted", "end"))
        y += 20
        for tool in order:
            ratio = mean_ratio(of_tool[tool], tool, key)
            width = 420 * min(ratio, widest) / widest
            parts.append(text(20, y + 11, TOOLS[tool]))
            parts.append(bar(130, y, width, 14, "main" if tool == "readdef" else "other"))
            parts.append(text(136 + width, y + 11, f"{ratio:.2f}×"))
            simulated = tool == "rg" or tool in HABITS
            done = "simulated" if simulated else f"{share(of_tool[tool], tool, found, of):.1f} %"
            if len(of_tool[tool]) < len(sizes):
                done += f" ({len(of_tool[tool])} lang.)"
            parts.append(text(740, y + 11, done, "muted", "end"))
            y += 24
        y += 16
    # One cell per language and tool: the same ratio, for the function alone.
    parts.append(text(20, y + 8, "Per language, the function alone", "head"))
    y += 26
    shown = [tool for tool in tools if tool not in HABITS]
    rows = [
        (
            LANGUAGES[language],
            [
                data["tools"][tool]["bytes"] / data["tools"]["readdef"]["bytes"] if tool in data["tools"] else None
                for tool in shown
            ],
        )
        for language, data in sizes.items()
    ]
    rows.append(("All", [mean_ratio(of_tool[tool], tool, "bytes") for tool in shown]))
    wide, width = columns(len(shown), 105)
    grid, y = heat_table(y, [TOOLS[tool] for tool in shown], rows, wide=wide)
    parts += grid
    count = sum(data["functions"] for data in sizes.values())
    parts.append(
        text(
            20, y + 16, f"{count} functions in {len(sizes)} languages. A miss includes the read that follows.", "muted"
        )
    )
    if largest > LONGEST:
        y += 18
        parts.append(text(20, y + 16, f"A bar ends at {LONGEST}×; the number beside it is the whole ratio.", "muted"))
    return svg(width, y + 32, title, parts)


def speed_chart(speeds):
    title = "Time of one lookup, in milliseconds (lower is better)"
    if not speeds:
        return placeholder(title)
    parts = [text(20, 28, title, "head")]
    y = 50
    for place, heading in (("file", "In a named file"), ("folder", "In a whole project")):
        # A tool has no time for a language it does not support.
        found = {
            tool: [data[place][tool]["median"] for data in speeds.values() if tool in data[place]] for tool in TOOLS
        }
        medians = {tool: geometric_mean(values) for tool, values in found.items() if values}
        parts.append(text(20, y + 8, heading, "head"))
        y += 20
        for tool in sorted(medians, key=medians.__getitem__):
            width = 460 * medians[tool] / max(medians.values())
            parts.append(text(20, y + 11, "rg (search only)" if tool == "rg" else TOOLS[tool]))
            parts.append(bar(200, y, width, 14, "main" if tool.startswith("readdef") else "other"))
            parts.append(text(206 + width, y + 11, f"{1000 * medians[tool]:.0f} ms"))
            y += 24
        y += 16
    notes = [
        f"Geometric mean over {len(speeds)} languages of the median lookup. rg prints lines, not definitions.",
        "No time for reading or for the model is included.",
    ]
    if any("readdef-mcp" in data.get("file", {}) for data in speeds.values()):
        notes.append("readdef (MCP): the server is already up and warm; what starting it costs is not counted.")
    builds = {
        tool: [data["index"][tool] for data in speeds.values() if tool in data.get("index", {})] for tool in TOOLS
    }
    if built := [f"{TOOLS[tool]} {geometric_mean(seconds):.2f} s" for tool, seconds in builds.items() if seconds]:
        notes.append(f"Building the index, once per project and not in the bars: {', '.join(built)}.")
    once = [data["serena_once"] for data in speeds.values() if "serena_once" in data]
    if once:
        start, first = (geometric_mean([data[key] for data in once]) for key in ("start", "first_project"))
        notes.append(f"serena is a running server, timed in {len(once)} languages. Not in its bars, once per session:")
        floor = "at least " if any(data["first_timed_out"] for data in once) else ""
        notes.append(f"its start, {start:.1f} s, and its first lookup in a whole project, {floor}{first:.1f} s.")
        errors = sum(data["errors"] for data in once)
        notes.append(f"Timed lookups that serena answered with an error, timed like any other: {errors}.")
    parts += [text(20, y + 18 * number, note, "muted") for number, note in enumerate(notes)]
    return svg(760, y + 18 * len(notes) + 2, title, parts)


def several(multi):
    """multi.py's results by request: (place, names, the languages' figures), for each that any language has."""
    for place in PLACES:
        for count in ("2", "3", "5", "10"):
            if found := [data[place][count] for data in multi.values() if count in data.get(place, {})]:
                yield place, count, found


def figure(found, tool, key):
    """One figure of a request over the languages `found`: bytes, with or without those of the calls, relative to
    readdef's; calls per request; the share of names printed whole, in %; milliseconds.
    """
    tools = [data["tools"] for data in found if tool in data["tools"]]
    if not tools or (key == "seconds" and not any("seconds" in of[tool] for of in tools)):
        return None  # not supported in these languages, or not timed
    if key in ("bytes", "all_bytes"):
        keys = ("bytes",) if key == "bytes" else ("bytes", "call_bytes")
        return geometric_mean([sum(of[tool][k] for k in keys) / sum(of["readdef"][k] for k in keys) for of in tools])
    if key == "calls":
        return sum(data["tools"][tool]["calls"] / data["groups"] for data in found if tool in data["tools"]) / len(
            tools
        )
    if key == "seconds":
        return 1000 * geometric_mean([of[tool]["seconds"] for of in tools if "seconds" in of[tool]])
    return sum(of[tool]["whole"] for of in tools)


def multi_chart(multi):
    title = "Several whole functions in one request: every tool against readdef (lower is better)"
    if not multi:
        return placeholder(title)
    tools = [tool for tool in TOOLS if any(tool in found[0]["tools"] for _, _, found in several(multi))]
    heads = [TOOLS[tool] for tool in tools]
    wide, width = columns(len(tools), 90)
    parts = [text(20, 28, title, "head")]
    y = 54
    for heading, key, form in (
        ("Text returned, relative to readdef", "bytes", "{:.2f}×"),
        ("Tool calls per request", "calls", "{:.1f}"),
    ):
        parts.append(text(20, y, heading, "head"))
        rows = [
            (f"{count} {PLACES[place].format(count)}", [figure(found, tool, key) for tool in tools])
            for place, count, found in several(multi)
        ]
        grid, y = heat_table(y + 22, heads, rows, wide=wide, form=form)
        parts += grid
        y += 28
    notes = [
        f"Mean over {len(multi)} languages, those whose files hold so many names. A name that a tool did not",
        "print whole is then searched and read. tilth: with the --expand that serves it best, which no agent knows.",
        "A tool's figures are over the languages it supports.",
    ]
    parts += [text(20, y + 18 * number, note, "muted") for number, note in enumerate(notes)]
    return svg(width, y + 18 * len(notes), title, parts)


def multi_table(multi):
    """The figures of multi.py that its chart does not show, one table each."""
    requests = list(several(multi))
    tools = [tool for tool in TOOLS if any(tool in found[0]["tools"] for _, _, found in requests)]
    out = []
    for heading, key, form in (
        ("Bytes with those of the calls, relative to readdef", "all_bytes", "{:.2f}×"),
        ("Names printed whole without a further read", "whole", "{:.1f} %"),
        ("Time of one request, ms", "seconds", "{:.0f}"),
    ):
        heads = [f"{count} {PLACES[place].format(count)}" for place, count, _ in requests]
        out += [f"**{heading}**", "", "| Tool | " + " | ".join(heads) + " |", "|---|" + "--:|" * len(heads)]
        for tool in tools:
            cells = []
            for _, count, found in requests:
                if tool == "rg" and key != "all_bytes":  # its reads are simulated: whole by construction, not timed
                    value = None
                elif key == "whole" and (names := figure(found, tool, key)) is not None:
                    asked = sum(int(count) * data["groups"] for data in found if tool in data["tools"])
                    value = 100 * names / asked
                else:
                    value = figure(found, tool, key)
                cells.append("-" if value is None else form.format(value))
            out.append(f"| {TOOLS[tool]} | " + " | ".join(cells) + " |")
        out.append("")
    return "\n".join(out)


def length_table(sizes):
    """`rg -A 20` bytes relative to readdef by function length, over the functions of all languages together."""
    rows = ["| Function length, lines | Functions | `rg -A 20` bytes relative to readdef |", "|---|--:|--:|"]
    for length in next(iter(sizes.values()))["by_length"]:
        found = [data["by_length"][length] for data in sizes.values()]
        functions, readdef, rg = (sum(part[key] for part in found) for key in ("functions", "readdef", "rg"))
        rows.append(f"| {length} | {functions} | {f'{rg / readdef:.2f}×' if readdef else '-'} |")
    return "\n".join(rows)


def main(folder=None):
    ASSETS.mkdir(parents=True, exist_ok=True)
    if not folder:
        (ASSETS / "architecture.svg").write_text(architecture_picture(), encoding="utf-8")
        (ASSETS / "benchmark-setup.svg").write_text(setup_picture(), encoding="utf-8")
        (ASSETS / "agents.svg").write_text(agents_picture(), encoding="utf-8")
    sets = [data for name in ("tasks.json", "tasks-harder.json") if (data := newest(name, folder))]
    if sets or not folder:
        (ASSETS / "tasks.svg").write_text(tasks_chart(sets) if sets else placeholder(TASKS_TITLE), encoding="utf-8")
    charts = (("size", size_chart), ("speed", speed_chart), ("multi", multi_chart), ("queries", queries_chart))
    for name, chart in charts:
        data = newest(f"{name}.json", folder)
        if data or not folder:
            (ASSETS / f"{name}.svg").write_text(chart(data), encoding="utf-8")
        if name == "size" and data and all("by_length" in found for found in data.values()):
            print(length_table(data))
        if name == "multi" and data:
            print(multi_table(data))
    if traces := newest("traces.json", folder):
        trace_charts(traces)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", nargs="?", type=pathlib.Path, help="a results folder; default: the newest per chart")
    main(parser.parse_args().folder)
