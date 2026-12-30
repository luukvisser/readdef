#!/usr/bin/env python3
"""The steps Claude Haiku takes to answer one question, without and with readdef: `python3 benchmarks/traces.py`.

Needs what queries.py needs and runs in its sandbox, with its sides "without" (Read, Grep, Glob and reading commands)
and "mcp" (the same and readdef's MCP server). The three questions are about the C sources of redis at the commit of
repos.toml, from one function in one file to an error message followed to its cause. Each right answer is written in
CASES and checked against the source with braces.py before any run. Every run is kept in --raw, so a stopped call goes
on where it was. With all runs there, it writes traces.json and versions.json to
benchmarks/results/<date>-<version>/ and draws docs/assets/trace-*.svg from them (charts.py).
"""

import argparse
import json
import re
import sys
import tomllib
import typing
from collections.abc import Callable

import braces
import charts
import queries
import run

REPO = "redis"
MODULE = "redis/src/"  # every run gets the .c and .h files of this folder, not of its subfolders
ARMS = ("without", "mcp")
ROUNDS = 5
END = " Do not change or run the code. End your answer with one line `ANSWER: <names, separated by commas>`."


def named(sources, pattern, functions):
    """The matches of `pattern` in the bodies of the functions named `functions`, without comments and strings."""
    found = set()
    for text in sources.values():
        code = braces.blank(text).split("\n")
        for name, _, first, last in braces.functions(text):
            if name in functions:
                found |= set(re.findall(pattern, "\n".join(code[first - 1 : last])))
    return found


def holding(sources, pattern):
    """The names of the .c files' functions whose bodies match `pattern`."""
    found = set()
    for name, text in sources.items():
        if name.endswith(".c") and re.search(pattern, text):
            code = braces.blank(text).split("\n")
            for function, _, first, last in braces.functions(text):
                if re.search(pattern, "\n".join(code[first - 1 : last])):
                    found.add(function)
    return found


class Case(typing.NamedTuple):
    question: str
    expected: list[str]
    from_source: Callable  # what the source says "expected" is, from {file name: text}


# From simple to complex; the ids name the charts, whose titles are in charts.TRACES.
CASES = {
    "one-function": Case(
        question="In the file `evict.c` in the current folder: which `MAXMEMORY_...` constants does the body of the "
        "function `performEvictions` name? Comments do not count.",
        expected=[
            "MAXMEMORY_ALLKEYS_RANDOM",
            "MAXMEMORY_FLAG_ALLKEYS",
            "MAXMEMORY_FLAG_LFU",
            "MAXMEMORY_FLAG_LRM",
            "MAXMEMORY_FLAG_LRU",
            "MAXMEMORY_NO_EVICTION",
            "MAXMEMORY_VOLATILE_RANDOM",
            "MAXMEMORY_VOLATILE_TTL",
        ],
        from_source=lambda sources: named({"evict.c": sources["evict.c"]}, r"\bMAXMEMORY_\w+", {"performEvictions"}),
    ),
    "several-definitions": Case(
        question="In the C sources in the current folder: which `OBJ_ENCODING_...` constants do the bodies of the "
        "functions `hashTypeLength`, `zsetLength` and `listTypeLength` name, taken together?",
        expected=[
            "OBJ_ENCODING_BTREE",
            "OBJ_ENCODING_HT",
            "OBJ_ENCODING_LISTPACK",
            "OBJ_ENCODING_LISTPACK_EX",
            "OBJ_ENCODING_QUICKLIST",
            "OBJ_ENCODING_SKIPLIST",
            "OBJ_ENCODING_TMPL_ARRAY",
            "OBJ_ENCODING_TMPL_LP",
        ],
        from_source=lambda sources: named(
            sources, r"\bOBJ_ENCODING_\w+", {"hashTypeLength", "zsetLength", "listTypeLength"}
        ),
    ),
    "error-message": Case(
        question="A user of this Redis server reports that every write command fails with the error `MISCONF Redis "
        "is configured to save RDB snapshots, but it's currently unable to persist to disk.` Find the cause in the C "
        "sources in the current folder: the error appears because a status field of the server records that a snapshot "
        "failed. Which functions set that field to the failed state?",
        expected=["backgroundSaveDoneHandlerDisk", "rdbSaveBackground"],
        from_source=lambda sources: holding(sources, r"server\.lastbgsave_status\s*=\s*C_ERR"),
    ),
}


def checked_cases(config):
    """The files a run gets, and the questions as queries.one() takes them, their answers checked against the files."""
    if not (run.WORK / "repos" / REPO / "src" / "server.c").is_file():
        run.fetch(REPO, config["repos"][REPO])
    listed = run.listing({"repos": [REPO], "glob": "src/*.c src/*.h"})
    paths = [run.WORK / "repos" / file for file in listed if file.rsplit("/", 1)[0] + "/" == MODULE]
    paths = [path for path in paths if not path.is_symlink()]
    sources = {path.name: path.read_text(errors="replace") for path in paths}
    asked = []
    for name, case in CASES.items():
        found = sorted(case.from_source(sources))
        if found != sorted(case.expected):
            sys.exit(f"{name}: the source says {found}, not what CASES expects; is {REPO} at the commit of repos.toml?")
        asked.append(
            {
                "id": name,
                "module": MODULE,
                "compare": "names",
                "expected": case.expected,
                "question": case.question,
                "prompt": case.question + END,
            }
        )
    return paths, asked


def searched(pin, paths):
    """What traces.json holds of the repository: its pin and the size of what every run was given."""
    lines = sum(len(path.read_text(errors="replace").removesuffix("\n").split("\n")) for path in paths)
    return {
        "name": REPO,
        "language": "C",
        "url": pin["url"],
        "commit": pin["commit"],
        "counted": f"*.c and *.h files directly in {MODULE.removeprefix(REPO + '/')}",
        "files": len(paths),
        "lines": lines,
    }


def shown(value):
    """An argument of a call without the folders of the run."""
    if isinstance(value, str):
        return value.replace("/q/repo/", "").replace("/q/repo", ".").replace("/q/home", "~")
    return [shown(item) for item in value] if isinstance(value, list) else value


def trace(stream):
    """What one run's `--output-format stream-json` says: the model turns; the tool calls in their order, each with its
    turn, tool, arguments and the text that came back; the turns that held a thinking block, whose text the stream
    leaves empty; the tokens its first request held; the cost the CLI logged and the length of the answer.
    """
    turns, calls, thinking, first, usd, answer = [], {}, set(), None, None, 0
    for line in stream.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "assistant":
            message = event["message"]
            if message["id"] not in turns:  # one message may come in several events
                turns.append(message["id"])
            if usage := message.get("usage"):
                read = usage.get("cache_read_input_tokens") or 0
                sent = (usage.get("input_tokens") or 0) + (usage.get("cache_creation_input_tokens") or 0) + read
                first = first or {"tokens": sent, "cache_read": read}
            for block in message.get("content", []):
                if block.get("type") in ("thinking", "redacted_thinking"):
                    thinking.add(turns.index(message["id"]) + 1)
                elif block.get("type") == "tool_use":
                    calls[block["id"]] = {
                        "turn": turns.index(message["id"]) + 1,
                        "tool": "readdef" if block["name"] == queries.TOOL else block["name"],
                        "arguments": block.get("input") or {},
                        "text": "",
                    }
        elif event.get("type") == "user" and isinstance(event["message"].get("content"), list):
            for block in event["message"]["content"]:
                if block.get("type") == "tool_result" and block.get("tool_use_id") in calls:
                    content = block.get("content") or ""
                    if isinstance(content, list):
                        content = "".join(part.get("text") or "" for part in content)
                    calls[block["tool_use_id"]] |= {"text": content, "error": bool(block.get("is_error"))}
        elif event.get("type") == "result":
            usd, answer = event.get("total_cost_usd"), len(event.get("result") or "")
            for denial in event.get("permission_denials") or []:
                if denial.get("tool_use_id") in calls:
                    calls[denial["tool_use_id"]]["denied"] = True
    return {
        "turns": len(turns),
        "calls": list(calls.values()),
        "thinking": sorted(thinking),
        "first": first,
        "usd": usd,
        "answer_chars": answer,
    }


def spans(numbers):
    """Line numbers as [first, last] ranges."""
    ranges = []
    for number in sorted(set(numbers)):
        if ranges and number == ranges[-1][1] + 1:
            ranges[-1][1] = number
        else:
            ranges.append([number, number])
    return ranges


def returned(call, files):
    """The lines of the files that one result holds: ranges of printed code, single lines that a search or a list
    named, and readdef's own lines about them. `files` is {name as a run sees it: (path in the repository, lines)}.
    """

    def known(name):
        name = name.removeprefix("/q/repo/").removeprefix("./")
        return name if name in files else None

    tool, asked, text = call["tool"], call["arguments"], call["text"]
    printed, single_lines, notes = [], {}, []  # printed: (file, line numbers) of one block of code

    def hit(name, number):
        if known(name):
            single_lines.setdefault(files[known(name)][0], set()).add(int(number))

    if call.get("error"):
        pass
    elif tool == "Read":
        if name := known(asked.get("file_path", "")):
            numbers = [int(found[1]) for line in text.split("\n") if (found := re.match(r"\s*(\d+)\t", line))]
            # Read numbers one empty line past a file's final newline.
            printed.append((name, [number for number in numbers if number <= len(files[name][1])]))
    elif tool == "Grep":
        single = known(asked.get("path") or "")
        pattern = r"()(\d+)[:-]" if single else r"(.+?):(\d+):|(.+?)-(\d+)-"
        for line in text.split("\n"):
            if found := re.match(pattern, line):
                groups = [group for group in found.groups() if group is not None]
                hit(single or groups[0], groups[-1])
        if any(asked.get(flag) for flag in ("-A", "-B", "-C")):  # the lines around the hits are printed code too
            names = {path: name for name, (path, _) in files.items()}
            printed += [(names[path], numbers) for path, numbers in single_lines.items()]
            single_lines = {}
    elif tool == "Bash":
        # shortcut: of the reading commands only `sed -n A,Bp FILE` gives ranges; add cat and head when runs use them.
        sed = r"sed -n ['\"]?(\d+),(\d+)p['\"]? +([\w./-]+)"
        for first, last, file in re.findall(sed, asked.get("command", "")):
            name = known(file)
            block = files[name][1][int(first) - 1 : int(last)] if name else []
            if block and "\n".join(block).strip() in text:
                printed.append((name, range(int(first), int(first) + len(block))))
        for line in text.split("\n"):
            if found := re.match(r"(.+?):(\d+):", line):
                hit(found[1], found[2])
    elif tool == "readdef":
        current = None  # the file of the block that is being read
        for line in text.split("\n"):
            if found := re.match(r"== (.+?)(?::\d+(?:-\d+)?(?: excerpt, whole: .*)?)?\s*$", line):
                current = known(found[1])
                printed.append((current, []))
            elif line.startswith("readdef: "):
                notes.append(shown(line.removeprefix("readdef: ")))
            elif current and (found := re.match(r"(\d+):", line)):
                printed[-1][1].append(int(found[1]))
            elif current and (found := re.match(r"\s*(\d+)(?:-\d+)? ", line)):  # a list of definitions of one file
                hit(current, found[1])
            elif found := re.match(r"(\S+?):(\d+)", line):  # a list of definitions or calls
                hit(found[1], found[2])
    reads = [[files[name][0], first, last] for name, numbers in printed if name for first, last in spans(numbers)]
    return reads, {path: sorted(numbers) for path, numbers in single_lines.items()}, notes


def defined(names, reads, files):
    """For each asked name the printed ranges in which a C function of that name starts."""
    sources = {path: "\n".join(lines) for path, lines in files.values()}
    found = {}
    for path, first, last in reads:
        for function, _, line, _ in braces.functions(sources[path]):
            if function in names and first <= line <= last:
                found.setdefault(function, []).append([path, first, last])
    return found


def step(call, files):
    """What traces.json holds of one tool call."""
    reads, hits, notes = returned(call, files)
    out = {
        "turn": call["turn"],
        "tool": call["tool"],
        "chars": len(call["text"]),
        "asked": {key: shown(value) for key, value in call["arguments"].items()},
        "reads": reads,
        "hits": hits,
    }
    if call["tool"] == "readdef" and (names := call["arguments"].get("names")):
        out["found"] = defined([names] if isinstance(names, str) else names, reads, files)
    if notes:
        out["notes"] = notes
    return out | {key: True for key in ("error", "denied") if call.get(key)}


def traced(setup, record, files):
    """What traces.json holds of one run."""
    transcript = setup["raw"] / f"{record['question']}-{record['arm']}-{record['round']}.jsonl"
    seen = trace(transcript.read_text(errors="replace"))
    steps = [step(call, files) for call in seen["calls"]]
    return {
        "case": record["question"],
        "arm": record["arm"],
        "round": record["round"],
        "cost": (record["tokens"] or {}).get("weighted"),
        "tokens": record["tokens"],
        "usd": seen["usd"],
        "first": seen["first"],
        "turns": seen["turns"],
        "thinking": seen["thinking"],
        "tool_calls": record["tool_calls"],
        "chars": sum(one["chars"] for one in steps),
        "answer_chars": seen["answer_chars"],
        "correct": record["correct"],
        "timeout": record["timeout"],
        "failed": bool(record["error"]),
        "seconds": record["seconds"],
        "steps": steps,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    pins = tomllib.loads((queries.BENCH / "versions.toml").read_text())["queries"]
    parser.add_argument("--model", default=pins["model"])
    parser.add_argument("--claude", default="claude", help="the claude program")
    parser.add_argument("--readdef", default=queries.ROOT / "src", help="the folder with readdef and readdef_core.py")
    parser.add_argument("--ast-grep", default="ast-grep", help="the ast-grep program readdef gets")
    parser.add_argument("--rounds", type=int, default=ROUNDS)
    parser.add_argument("--raw", default=queries.BENCH / "work" / "traces", help="keeps every run and its transcript")
    parser.add_argument("--tmp", help="for the folders of the running runs; default: in --raw")
    parser.add_argument("--only", action="append", choices=CASES, help="a case; repeat for several; writes no result")
    parser.add_argument("--list", action="store_true", help="print the questions and their answers, run nothing")
    parser.set_defaults(arm=["mcp"])  # what queries.base_setup() reads the server's instructions for
    options = parser.parse_args()
    config = tomllib.loads((queries.BENCH / "repos.toml").read_text())
    paths, asked = checked_cases(config)
    if options.list:
        for q in asked:
            print(f"{q['id']} ({q['module']}, {len(paths)} files)\n  {q['prompt']}\n  -> {', '.join(q['expected'])}")
        return
    setup = queries.base_setup(options)
    setup["files"] = {MODULE: paths}
    setup["versions"]["cases_sha256"] = queries.digest(json.dumps(asked, sort_keys=True).encode())
    wanted = [q for q in asked if not options.only or q["id"] in options.only]
    runs = queries.measured(setup, wanted, list(ARMS), options.rounds)
    if options.only or options.rounds != ROUNDS:
        return
    checkout = run.WORK / "repos" / REPO
    files = {}  # {name as a run sees it: (path in the repository, lines)}
    for path in paths:
        lines = path.read_text(errors="replace").removesuffix("\n").split("\n")
        files[path.name] = (path.relative_to(checkout).as_posix(), lines)
    done = [traced(setup, record, files) for record in runs]
    used = {path for one in done for call in one["steps"] for path in [*call["hits"], *(r[0] for r in call["reads"])]}
    result = {
        "versions": setup["versions"],
        "rounds": options.rounds,
        "repo": searched(config["repos"][REPO], paths),
        "cases": [{key: q[key] for key in ("id", "module", "question", "prompt", "expected")} for q in asked],
        "files": {path: len(lines) for path, lines in sorted(files.values()) if path in used},
        "runs": done,
    }
    results = run.results_folder(setup["versions"])
    (results / "traces.json").write_text(json.dumps(result, indent=1) + "\n")
    charts.trace_charts(result)
    print(f"results: {results.relative_to(queries.ROOT)}")


if __name__ == "__main__":
    sys.exit(main())
