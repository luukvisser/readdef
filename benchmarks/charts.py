#!/usr/bin/env python3
"""Draw docs/assets/{tasks,size,speed,multi,queries}.svg from the result files: `python3 benchmarks/charts.py [FOLDER]`.

tasks.svg comes from results/tasks.json, each other chart from the newest results/<date>-<version>/ folder that has its
result. With FOLDER, only the charts whose result is in that folder are drawn, from it. Without results, a chart says
that it is not measured yet. Each SVG has its own warm background, so it reads the same on a light and a dark page. Also
prints the tables of benchmarks/README.md by function length and by number of names.
Without FOLDER it also draws the three diagrams, architecture.svg, benchmark-setup.svg and agents.svg.
"""

import argparse
import json
import math
import pathlib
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


TASKS_TITLE = "Change in an agent's task with readdef, in % per task (below zero is better)"


def tasks_chart(data):
    title = TASKS_TITLE
    columns = (("time", "Total time", 420), ("cost", "Cost", 600), ("calls", "Tool calls", 780))
    scale = 1.4  # pixels per percent
    parts = [text(20, 28, title, "head")]
    top, step = 100, 22
    height = top + step * len(data["tasks"]) + 16
    for key, label, zero in columns:
        total = data["overall"][key]
        low, high = total["interval"]
        parts.append(text(zero, 52, label, "head", "middle"))
        parts.append(text(zero, 68, f"{total['change']:+g} % [{low:+g}, {high:+g}]", "muted", "middle"))
        parts.append(line(zero, 76, zero, height - 12, "axis"))
        parts.append(line(zero + low * scale, 82, zero + high * scale, 82, "range"))
        parts.append(f'<circle cx="{zero + total["change"] * scale:g}" cy="82" r="4" class="dot"/>')
    parts.append(text(20, 86, f"All {len(data['tasks'])} tasks, 95 % interval", "head"))
    parts.append(line(20, 92, 850, 92, "rule"))
    for row, task in enumerate(data["tasks"]):
        y = top + step * row
        parts.append(text(20, y + 11, task["task"]))
        for key, _, zero in columns:
            change = round((task[key] - 1) * 100)
            width = abs(change) * scale
            left = zero - width if change < 0 else zero
            parts.append(bar(left, y, width, 13, "less" if change < 0 else "more"))
            anchor, x = ("end", left - 4) if change < 0 else ("start", zero + width + 4)
            parts.append(text(x, y + 11, f"{change:+d}", "muted", anchor))
    return svg(870, height, title, parts)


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
    parts.append(
        words(
            34, 555, "The figures of the 16 editing tasks are in results/tasks.json; these scripts do not repeat them."
        )
    )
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
        # The tasks data is not published; without it the chart says it is not measured yet, as the others do.
        stored = RESULTS / "tasks.json"
        tasks = json.loads(stored.read_text()) if stored.is_file() else None
        (ASSETS / "tasks.svg").write_text(tasks_chart(tasks) if tasks else placeholder(TASKS_TITLE), encoding="utf-8")
        (ASSETS / "architecture.svg").write_text(architecture_picture(), encoding="utf-8")
        (ASSETS / "benchmark-setup.svg").write_text(setup_picture(), encoding="utf-8")
        (ASSETS / "agents.svg").write_text(agents_picture(), encoding="utf-8")
    charts = (("size", size_chart), ("speed", speed_chart), ("multi", multi_chart), ("queries", queries_chart))
    for name, chart in charts:
        data = newest(f"{name}.json", folder)
        if data or not folder:
            (ASSETS / f"{name}.svg").write_text(chart(data), encoding="utf-8")
        if name == "size" and data and all("by_length" in found for found in data.values()):
            print(length_table(data))
        if name == "multi" and data:
            print(multi_table(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", nargs="?", type=pathlib.Path, help="a results folder; default: the newest per chart")
    main(parser.parse_args().folder)
