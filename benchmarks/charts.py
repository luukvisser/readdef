#!/usr/bin/env python3
"""Draw the diagrams and charts of the documentation in docs/assets: `python3 benchmarks/charts.py`.

The benchmark chart and the two traces are drawn from bench3.json and bench3-traces.json of the newest results folder.
The results are not published: without them those pictures are left as they are.

Also holds the list prices with which tasks.py prices the runs it measured.
"""

import json
import pathlib
import sys
from xml.sax.saxutils import escape

ASSETS = pathlib.Path(__file__).resolve().parent.parent / "docs" / "assets"
RESULTS = pathlib.Path(__file__).resolve().parent / "results"
RATE = 1.0677  # USD per euro, ECB reference rate of 28-12-2026
# List price in USD per million tokens by model family; a run's tokens at these prices add up to the cost the CLI logs.
PRICES = {"haiku": {"input": 0.10, "cache_write_5m": 0.125, "cache_write_1h": 0.20, "cache_read": 0.01, "output": 0.50}}
KINDS = (  # the kinds of tokens that priced() tells apart, with their names
    ("Input tokens, not cached", ("input",)),
    ("Input tokens written to the cache", ("cache_write_1h", "cache_write_5m")),
    ("Input tokens read from the cache", ("cache_read",)),
    ("Output tokens", ("output",)),
)
DARK, BROWN, ORANGE = "#3b2a1a", "#7a6248", "#ff8205"  # titles and arrows; other text; box outlines and steps
TAN = "#c9b08a"  # in a trace, a built-in tool; readdef is orange
FONT = "system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"


def words(x, y, content, *, size=13, colour=BROWN, weight=400, anchor="start", font=None):
    """A line of a diagram's text; the diagrams set their look on each element."""
    look = f'font-size="{size}" font-weight="{weight}" fill="{colour}" text-anchor="{anchor}"'
    look += f' font-family="{font}"' if font else ""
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
    parts.append(box((480, 322, 400, 86), "READDEF_STAY_ALIVE=0", ["a fresh readdef process", "per call"]))
    parts += [arrow("M240 410V444"), arrow("M680 410V444")]
    parts.append(panel(40, 446, 840, 70))
    parts.append(words(460, 471, "the code files", size=15, colour=DARK, weight=700, anchor="middle"))
    parts.append(words(460, 492, "read in both modes", anchor="middle"))
    parts.append(panel(20, 552, 860, 84))
    head = "Calls made at the same time run side by side; none waits for another"
    parts.append(words(34, 577, head, size=15, colour=DARK, weight=700))
    windows = "In both modes on POSIX; on Windows calls run one at a time, each in a readdef process (no os.fork)."
    parts.append(words(34, 598, windows))
    parts.append(words(34, 617, "The two sessions are separate processes: no server or worker is shared between them."))
    title = "Two agent sessions, each with its own readdef-mcp server"
    description = (
        "Two agent sessions each have their own readdef-mcp server process over stdio. In session 1 a main agent and "
        "two subagents share it, in Claude Code (documented); other harnesses differ. Nothing is shared between the "
        "sessions. Each server runs every call in one of two modes: default, a fresh worker forked per call from the "
        "preloaded server, or READDEF_STAY_ALIVE=0, a fresh readdef process per call. Both modes read the code "
        "files. Calls made at the same time run side by side; none waits for another."
    )
    return card(900, 656, title, description, parts)


def benchmark_picture(summary):
    """Cost, model turns and tool calls with readdef relative to without it, per group of tasks, as bars on an axis
    from 0 with their 95 % intervals. A result whose interval reaches 1.0 is hollow, with a note below it.
    """
    title = "With readdef, relative to Claude Code's own tools"
    parts = [words(34, 36, title, size=18, colour=DARK, weight=700)]
    parts.append(words(34, 57, "Below 1.0 (dashed) is less than without readdef. The thin lines are 95 % intervals."))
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
        parts.append(rule(left + unit, top - 6, left + unit, bottom, colour=BROWN, thick=1.4, dashes="5 4"))
        for tick in (0, 0.5, 1):
            parts.append(words(left + unit * tick, bottom + 16, f"{tick:.1f}", size=12, anchor="middle"))
    return card(900, bottom + 32, title, " ".join(described), parts)


def trace_picture(trace, runs, peak):
    """The calls of one run without readdef and one with it, side by side: a row per model turn and a box per tool
    call, with the text the call returned as a bar. `runs` is {side: its run in bench3.json}, `peak` the number of
    characters of the longest bar.
    """
    kind = "research question" if trace["kind"] == "research" else "code change"
    title = f"One {kind} on {trace['tree']}, with and without readdef"
    parts = [words(34, 36, title, size=18, colour=DARK, weight=700)]
    parts.append(
        words(34, 57, "Top to bottom: the model's turns. A box is one tool call, its bar the text it returned.")
    )
    sides = (("without", "Without readdef", 20), ("mcp", "With readdef", 455))
    cost = runs["mcp"]["usd"] / runs["without"]["usd"]
    turns = max(run["turns"] for run in runs.values())
    replies = {side: [[] for _ in range(turns)] for side, _, _ in sides}
    for side, _, _ in sides:
        for call in trace["runs"][side]["steps"]:
            replies[side][call["reply"] - 1].append(call)
    described = []
    previous = {}  # per side, where the line to its next turn starts
    for side, heading, left in sides:
        run = runs[side]
        count = "1 tool call" if run["tool_calls"] == 1 else f"{run['tool_calls']} tool calls"
        counts = f"{run['turns']} model turns · {count} · cost {1 if side == 'without' else cost:.2f}×"
        parts.append(words(left + 14, 90, heading, size=15, colour=DARK, weight=700))
        parts.append(words(left + 14, 109, counts))
        calls = [f"{call['tool']} {' '.join(call['arguments'])}" for call in trace["runs"][side]["steps"]]
        described.append(f"{heading}, {counts}: {'; '.join(calls)}; then the answer.")
    y = 124
    for turn in range(turns):
        height = 0
        for side, _, left in sides:
            if turn >= runs[side]["turns"]:
                continue
            middle = y + 16
            if turn:
                parts.append(rule(left + 24, previous[side], left + 24, middle - 13, colour=TAN, thick=2))
            parts.append(circle(left + 24, middle, turn + 1))
            previous[side] = middle + 13
            down = y
            if turn == runs[side]["turns"] - 1:
                parts.append(panel(left + 46, y, 379, 32, fill="none", stroke=TAN, thick=1.5, radius=8))
                parts.append(words(left + 58, y + 21, "answer", colour=DARK))
                down += 32
            for call in replies[side][turn]:
                ours = call["tool"] == "readdef"
                tall = 32 + 17 * len(call["arguments"])
                parts.append(panel(left + 46, down, 379, tall, stroke=ORANGE if ours else TAN, radius=8))
                parts.append(words(left + 58, down + 20, call["tool"], colour=DARK, weight=700))
                long = max(2, 200 * call["chars"] / peak)
                parts.append(panel(left + 126, down + 10, long, 11, fill=ORANGE if ours else TAN, thick=0, radius=2))
                parts.append(words(left + 132 + long, down + 20, f"{call['chars']:,} chars", size=12))
                for row, content in enumerate(call["arguments"]):
                    parts.append(words(left + 58, down + 39 + 17 * row, content, size=12, colour=DARK, font=MONO))
                down += tall + 6
            height = max(height, down - y)
        y += height + 12
    return card(900, y + 6, title, " ".join(described), parts)


def latest():
    """The newest results folder with a bench3.json, or None: the results are not published, so a clone has none."""
    found = sorted(RESULTS.glob("*/bench3.json"))
    return found[-1].parent if found else None


def benchmark_pictures(folder):
    """{name: SVG} of the pictures drawn from a results folder."""
    bench = json.loads((folder / "bench3.json").read_text(encoding="utf-8"))
    pictures = {"benchmark": benchmark_picture(bench["summary"])}
    if not (folder / "bench3-traces.json").is_file():
        return pictures
    traces = json.loads((folder / "bench3-traces.json").read_text(encoding="utf-8"))["traces"]
    peak = max(call["chars"] for trace in traces for run in trace["runs"].values() for call in run["steps"])
    ran = {(run["task"], run["arm"], run["round"]): run for run in bench["runs"]}
    for trace in traces:
        runs = {side: ran[trace["task"], side, shown["round"]] for side, shown in trace["runs"].items()}
        pictures[f"trace-{trace['kind']}"] = trace_picture(trace, runs, peak)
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
    if folder := latest():
        pictures |= benchmark_pictures(folder)
    drawn_from_results = {"benchmark", "trace-research", "trace-edit"}
    if missing := sorted(drawn_from_results - set(pictures)):
        print(f"no data under {RESULTS}: left as they are: {', '.join(missing)}", file=sys.stderr)
    ASSETS.mkdir(parents=True, exist_ok=True)
    for name, picture in pictures.items():
        (ASSETS / f"{name}.svg").write_text(picture, encoding="utf-8")


if __name__ == "__main__":
    main()
