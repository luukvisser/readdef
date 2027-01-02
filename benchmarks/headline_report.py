#!/usr/bin/env python3
"""headline_report.py OUT_FOLDER CONTEXT_JSON > headline.md: the comparison tables from headline.py's
<language>.headline.json files.

All rules are those of headline.py; this script only adds them up and prices them.

Cost of one request, in US dollars, at the prices of Claude Sonnet 5.6 (RATES below):

    result  tokens of the bytes the agent receives, written to the cache once and read in each later turn
    calls   tokens of the call text as output, and per call one turn that reads the context again from the cache

The context size and the number of later turns are assumptions, so each table has them at three settings. A token is
taken as 4 bytes, which is an estimate. The tool definitions and instruction blocks of a session are priced apart,
since they do not grow with the number of requests.
"""

import json
import pathlib
import statistics
import sys

# https://platform.claude.com/docs/en/about-claude/pricing, 2026-12-29: USD per million tokens.
RATES = {"write": 2.50, "read": 0.10, "output": 10.0}
BYTES_PER_TOKEN = 4
SESSION_CALLS = 20  # calls in the session total
SETTINGS = ((20_000, 5), (100_000, 20), (200_000, 20))  # (context tokens, later turns)
PLACES = {"file": "in a named file", "area": "in a named folder", "folder": "in the whole project"}
TIMED = ("file", "folder")  # speed.py and resources.py ask these two
# Compared tools that have no times yet: a table or picture of times names them while no run has timed them.
UNTIMED = ("sem",)
NOT_TIMED = "not measured yet"
VARIANTS = {"code": "code only", "full": "with the comments above and inside"}
INTERFACE = {
    "readdef": "command",
    "ast-outline": "command",
    "probe": "command",
    "tilth": "MCP",
    "serena": "MCP",
    "octocode": "MCP",
    "pitlane": "MCP",
    "cona": "command",
    "sem": "MCP",
    "no tool: Grep, Read a window": "built in",
    "no tool: Grep, Read the file": "built in",
}
CONTEXT_NAMES = {"octocode": "octocode, local tools on"}
# Left empty: octocode 20.4.0 answers a whole-project lookup on these with `outputContractViolation`.
NOT_MEASURED = {("octocode", "folder"): ("java", "rust")}


def cost(cell, call_bytes, context, later):
    """USD of one request."""
    result = cell["bytes"] / BYTES_PER_TOKEN
    calls = call_bytes / BYTES_PER_TOKEN
    return (
        result * (RATES["write"] + later * RATES["read"])
        + cell["calls"] * context * RATES["read"]
        + calls * RATES["output"]
    ) / 1e6


def session_cost(tokens, turns):
    return tokens * (RATES["write"] + turns * RATES["read"]) / 1e6


def session_tokens(context, tool):
    entry = context["tools"].get(CONTEXT_NAMES.get(tool, tool), {})
    served = entry.get("mcp", {})
    size = served.get("tool_bytes", 0) + served.get("instruction_bytes", 0) + sum(entry.get("blocks", {}).values())
    return size / BYTES_PER_TOKEN


def table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    lines += ["| " + " | ".join(str(value) for value in row) + " |" for row in rows]
    return "\n".join(lines) + "\n"


def summary(rows, tools, place, variant):
    """Table rows over `rows`, each a dict of one request's cells per tool."""
    live = [tool for tool in tools if all(row[tool][place] for row in rows)]
    sizes = {tool: [row[tool][place][variant]["bytes"] for row in rows] for tool in live}
    wins = {tool: 0 for tool in live}
    for i in range(len(rows)):
        least = min(sizes[tool][i] for tool in live)
        for tool in live:
            wins[tool] += sizes[tool][i] == least
    found = []
    for tool in tools:
        if tool not in live:
            found.append([tool, *["-"] * (len(HEAD) - 1)])
            continue
        cells = [row[tool][place] for row in rows]
        first = sum(cell["first"][variant] for cell in cells)
        costs = [
            1000 * statistics.mean(cost(c[variant], c["call_bytes"], context, later) for c in cells)
            for context, later in SETTINGS
        ]
        found.append(
            [
                tool,
                f"{100 * first / len(rows):.0f} %",
                f"{statistics.mean(cell[variant]['calls'] for cell in cells):.2f}",
                *(f"{value:.2f}" for value in costs),
                sum(sizes[tool]),
                sum(cell[variant]["filtered"] for cell in cells),
                sum(cell[variant]["own"] for cell in cells) if all("own" in cell[variant] for cell in cells) else "-",
                round(statistics.median(sizes[tool])),
                wins[tool],
                max(sizes[tool]),
            ]
        )
    return found


HEAD = [
    "tool",
    "first call",
    "calls",
    *(f"$ / 1000 at {context // 1000}k, {later} turns" for context, later in SETTINGS),
    "bytes",
    "bytes, common filter",
    "bytes, own option",
    "median",
    "wins",
    "worst",
]


def beside(rows, tools):
    """Per tool the first-call share, calls and cost at the middle setting of the three places next to each other."""
    context, later = SETTINGS[1]
    for variant, what in VARIANTS.items():
        found = []
        for tool in tools:
            row = [tool]
            for place in PLACES:
                cells = [line[tool][place] for line in rows]
                if not all(cells):
                    row += ["-"] * 3
                    continue
                price = 1000 * statistics.mean(cost(c[variant], c["call_bytes"], context, later) for c in cells)
                row += [
                    f"{100 * sum(c['first'][variant] for c in cells) / len(cells):.0f} %",
                    f"{statistics.mean(c[variant]['calls'] for c in cells):.2f}",
                    f"{price:.2f}",
                ]
            found.append(row)
        kinds = ("first call", "calls", f"$ / 1000 at {context // 1000}k, {later} turns")
        print(f"### {what[0].upper()}{what[1:]}\n")
        print(table(["tool", *(f"{where}: {kind}" for where in PLACES.values() for kind in kinds)], found))


def folders(data):
    """The rule of the named folder per language, and what it gave over the sampled functions."""
    print("## The named folder: one rule per repository\n")
    rows = []
    for language, found in data.items():
        given = [row["area"] for row in found["rows"]]
        rows.append(
            [
                language,
                found["summary"]["area_rule"],
                len(given),
                round(statistics.median(a["files"] for a in given)),
                sum(a["own_single"] for a in given),
                sum(a["whole"] for a in given),
            ]
        )
    head = ["language", "folder", "functions", "median source files in it", "only the file itself", "the whole project"]
    print(table(head, rows))


def mib(cell, base, key="peak"):
    """Bytes of `cell` above the harness alone, in MiB."""
    return f"{(cell[key] - base[key]) / 2**20:.0f}" if cell and key in cell and key in base else "-"


def memory_tables(folder):
    """Memory and index size from resources.py's <language>.resources.json files, per language."""
    for file in sorted(folder.glob("*.resources.json")):
        found, language = json.loads(file.read_text()), file.name.split(".")[0]
        base = found["baseline"]
        print(f"## {language}: memory in MiB above the harness, peak of all processes (median and worst)\n")
        rows = []
        for tool, places in found["call"].items():
            row = [tool]
            for place in TIMED:
                peak = places[place]["peak"]
                row += [mib({"peak": peak[k]}, base) if peak else "-" for k in ("median", "max")]
            rows.append(row)
        print(table(["tool", *(f"{place}, {k}" for place in TIMED for k in ("median", "worst"))], rows))
        rows = [
            [tool, mib(cell, base), f"{cell['grown'] / 2**20:.1f}" if "grown" in cell else "-"]
            for tool, cell in found["build"].items()
        ]
        print(table(["index", "peak while building", "size on disk, MiB"], rows))
        rows = [[tool, mib(cell, base, "current"), mib(cell, base, "anon")] for tool, cell in found["idle"].items()]
        print(table(["running server, idle", "held", "anonymous part"], rows))


def speed_tables(folder, tools):
    """Time per call from speed.json, with the session total; the time after an edit from <language>.resources.json. An
    UNTIMED tool of `tools` gets a row without figures.
    """
    stored = folder / "speed.json"
    speeds = json.loads(stored.read_text()) if stored.is_file() else {}
    timed = {tool for found in speeds.values() for tool in found.get("file", {})}
    awaited = [tool for tool in UNTIMED if tool in tools and tool not in timed]
    for language, found in speeds.items():
        measured = folder / f"{language}.resources.json"
        edited = json.loads(measured.read_text())["edit"] if measured.is_file() else {}
        once = dict(found.get("index", {}))
        if "serena_once" in found:
            once["serena"] = found["serena_once"]["start"] + found["serena_once"]["first_project"]
        print(f"## {language}: time in seconds\n")
        rows = []
        for tool in found.get("file", {}):
            places = [found[place].get(tool) for place in TIMED]
            times = [f"{of[key]:.3f}" if of else "-" for of in places for key in ("median", "max")]
            total = [f"{once.get(tool, 0) + SESSION_CALLS * of['median']:.2f}" if of else "-" for of in places]
            after = edited.get(tool, {}).get("seconds")
            rows.append(
                [
                    tool,
                    *times,
                    f"{once[tool]:.2f}" if tool in once else "-",
                    "-" if after is None else f"{after:.3f}",
                    *total,
                ]
            )
        rows += [[tool, *[NOT_TIMED] * 8] for tool in awaited]
        head = ["tool", *(f"{place}, {kind}" for place in TIMED for kind in ("median", "worst"))]
        head += ["once, before the first answer", "first call after an edit"]
        print(table([*head, *(f"session of {SESSION_CALLS}, {place}" for place in TIMED)], rows))


def main():
    folder, context = pathlib.Path(sys.argv[1]), json.loads(pathlib.Path(sys.argv[2]).read_text())
    data = {file.name.split(".")[0]: json.loads(file.read_text()) for file in sorted(folder.glob("*.headline.json"))}
    if not data:
        sys.exit(f"no *.headline.json in {folder}")
    for (tool, place), languages in NOT_MEASURED.items():
        for language in set(languages) & set(data):
            for row in data[language]["rows"]:
                if tool in row["tools"]:
                    row["tools"][tool][place] = None
    tools = list(dict.fromkeys(tool for found in data.values() for tool in found["summary"]["tools"]))
    every = [tool for tool in tools if all(tool in found["summary"]["tools"] for found in data.values())]
    common = [row["tools"] for found in data.values() for row in found["rows"]]
    print("# Comparison\n")
    print(f"Languages: {', '.join(data)}; {len(common)} functions. Bytes are what the agent receives.\n")
    missing = [tool for tool in tools if tool not in every]
    if missing:
        print(f"Not in the tables over all languages, as they do not support each: {', '.join(missing)}.\n")
    folders(data)
    print("## The three places side by side\n")
    beside(common, every)
    most = [name for name, found in data.items() if set(found["summary"]["tools"]) == set(tools)]
    if missing and most:  # every tool, over the languages all of them support
        rows = [row["tools"] for name in most for row in data[name]["rows"]]
        print(f"## The three places side by side, every tool: {', '.join(most)} ({len(rows)} functions)\n")
        beside(rows, tools)
    for language, found in data.items():
        print(f"## {language}: the three places side by side\n")
        beside([row["tools"] for row in found["rows"]], found["summary"]["tools"])
    for place, where in PLACES.items():
        for variant, what in VARIANTS.items():
            print(f"## A function by name {where}, {what}\n")
            print(table(HEAD, summary(common, every, place, variant)))
    supported = [found for found in data.values() if set(found["summary"]["tools"]) == set(tools)]
    if missing and supported:  # every tool, over fewer languages
        names = [language for language, found in data.items() if found in supported]
        rows = [row["tools"] for found in supported for row in found["rows"]]
        for place, where in PLACES.items():
            for variant, what in VARIANTS.items():
                print(f"## Every tool, {', '.join(names)} ({len(rows)} functions): {where}, {what}\n")
                print(table(HEAD, summary(rows, tools, place, variant)))
    print("## Per session: tool definitions and instructions\n")
    rows = []
    for tool in tools:
        tokens = session_tokens(context, tool)
        prices = [f"{session_cost(tokens, turns):.4f}" for turns in (5, 20, 60)]
        rows.append([tool, INTERFACE[tool], round(tokens), *prices])
    print(table(["tool", "interface", "tokens", "$, 5 turns", "$, 20 turns", "$, 60 turns"], rows))
    speed_tables(folder, tools)
    memory_tables(folder)
    print("## Appendix: uncut bytes\n")
    rows = [
        [
            tool,
            *(
                sum(row[tool][p][v]["uncut"] for row in common) if all(row[tool][p] for row in common) else "-"
                for p in PLACES
                for v in VARIANTS
            ),
        ]
        for tool in every
    ]
    print(table(["tool", *(f"{p}, {v}" for p in PLACES for v in VARIANTS)], rows))
    for language, found in data.items():
        rows = [row["tools"] for row in found["rows"]]
        for place, where in PLACES.items():
            for variant, what in VARIANTS.items():
                print(f"## {language}: {where}, {what}\n")
                print(table(HEAD, summary(rows, found["summary"]["tools"], place, variant)))


if __name__ == "__main__":
    main()
