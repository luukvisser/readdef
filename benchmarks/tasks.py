#!/usr/bin/env python3
"""Whole tasks over public repositories, without and with readdef's MCP server: `python3 benchmarks/tasks.py`.

Needs what queries.py needs and runs in its box, with its sides "without" (Read, Grep, Glob and reading commands) and
"mcp" (the same and readdef's MCP server, with the server's --agents as CLAUDE.md). The tasks are in tasks.json, or in
the file given with --tasks (tasks-harder.json: 12 harder ones), each with the public repository and commit it is about
and the patterns a right final answer matches and does not match. The repositories are fetched into benchmarks/work/; a
run gets a copy of the tracked files, without instruction files. Every run is kept in --raw with its final answer, so a
stopped call goes on where it was, also after a usage limit. A call with all tasks and rounds writes a file named after
the task file, and versions.json, to benchmarks/results/<date>-<version>/.

The cost of a run is that of the work: what the agent sends and gets back, with the session's own start read from the
cache, as in the trace charts.
"""

import argparse
import concurrent.futures
import functools
import json
import math
import os
import pathlib
import re
import secrets
import shutil
import statistics
import subprocess
import sys
import time
import tomllib

import charts
import queries
import run
import traces

TASKS = queries.BENCH / "tasks.json"
ARMS = ("without", "mcp")
HAIKU = tomllib.loads((queries.BENCH / "versions.toml").read_text())["queries"]["model"]
SONNET, OPUS = "claude-sonnet-5-6", "claude-opus-5-6"
ROUNDS = {HAIKU: 3, SONNET: 2, OPUS: 1}  # runs per task and side
DEFAULT_MODELS = (HAIKU, SONNET)
# List prices in USD per million tokens (platform.claude.com/docs/en/about-claude/pricing, 29-12-2026). Sonnet and Opus
# read from the cache at 0.05 of the input price and Haiku at 0.1, so one set of weights does not fit all three.
# shortcut: Haiku's prices are those of requests up to 100,000 tokens, and a run's totals do not say which requests were
# longer; summarize() counts the runs whose logged cost differs. Price each request when Haiku runs get that long.
PRICES = {
    HAIKU: charts.PRICES["haiku"],
    SONNET: {"input": 2.0, "cache_write_5m": 2.5, "cache_write_1h": 4.0, "cache_read": 0.10, "output": 10.0},
    OPUS: {"input": 4.0, "cache_write_5m": 5.0, "cache_write_1h": 8.0, "cache_read": 0.20, "output": 20.0},
}
TIMEOUT = 900  # seconds per run
INSTRUCTIONS = ("AGENTS.md", "CLAUDE.md", "CLAUDE.local.md", ".claude")  # in no tree, for either side
RATIOS = ("cost", "turns", "tool_calls")
LIMIT = re.compile(r"(?i)usage limit|hit your [\w ]*limit|limit reached|credit balance")
# The login file is in the box, and readdef's server reads any path it is given: this hook keeps its arguments in the
# tree. A search pattern is not a path.
GUARD = """#!/usr/bin/python3 -I
import json
import sys


def outside(value):
    if isinstance(value, list):
        return any(outside(item) for item in value)
    if not isinstance(value, str):
        return False
    up = any(part.split(":")[0] == ".." for part in value.split("/"))
    return up or value.startswith("~") or (value.startswith("/") and not (value + "/").startswith("/q/repo/"))


try:
    asked = json.load(sys.stdin)["tool_input"]
    refused = any(outside(value) for key, value in asked.items() if key != "pattern")
except Exception:
    refused = True
if refused:
    print("Only the files of the current folder may be read.", file=sys.stderr)
    sys.exit(2)
"""


# A run's Bash commands, on both sides: each runs in a second sandbox inside the box, so that any reading command can be
# allowed. It holds the programs of /usr and the tree, read-only, with no network and no home folder, so no login. The
# folder a command ends in is kept for the next one.
INNER = (
    "bwrap --unshare-all --die-with-parent --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/sbin /sbin "
    "--symlink usr/lib /lib --symlink usr/lib64 /lib64 --ro-bind-try /etc/alternatives /etc/alternatives "
    "--ro-bind-try /etc/ld.so.cache /etc/ld.so.cache --proc /proc --dev /dev --tmpfs /tmp --ro-bind /q/repo /q/repo "
    "--remount-ro / --clearenv --setenv PATH /usr/bin:/bin --setenv HOME /tmp --setenv LANG C.UTF-8"
)
WRAP = f"""#!/usr/bin/python3 -I
import json
import shlex
import sys

try:
    asked = json.load(sys.stdin)["tool_input"]
    script = "trap 'pwd -P >/tmp/cwd' EXIT\\n" + asked["command"]
    asked["command"] = (
        'f=$(mktemp); {INNER} --bind "$f" /tmp/cwd --chdir "$PWD" -- bash -c '
        + shlex.quote(script)
        + '; s=$?; d=$(cat "$f"); rm -f "$f"; case $d in /q/repo|/q/repo/*) cd "$d";; esac; (exit $s)'
    )
except Exception:
    print("This command could not be run.", file=sys.stderr)
    sys.exit(2)
answer = {{"hookEventName": "PreToolUse", "permissionDecision": "allow", "updatedInput": asked}}
print(json.dumps({{"hookSpecificOutput": answer}}))
"""


# The trees.


def kept_as(path, spec):
    """Where the repository's file `path` is in a run's folder, or None when the runs do not get it."""
    if folder := spec.get("folder"):
        if not path.startswith(f"{folder}/"):
            return None
        path = path.removeprefix(f"{folder}/")
    skipped = any(path == skip or (skip.endswith("/") and path.startswith(skip)) for skip in spec.get("skip", ()))
    return None if skipped or set(INSTRUCTIONS) & set(path.split("/")) else path


def copy_tracked(checkout, made, spec):
    """Copies the checkout's tracked regular files, so no link leads out of the tree, to the folder `made`. Then
    adds the tree's own `files`, as {name: text}, and applies its `patch`, a planted change.
    """
    listed = queries.output("git", "-C", checkout, "ls-files", "-s", "-z")
    part = made.with_name(f"{made.name}.part")
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir(parents=True)
    for entry in filter(None, listed.split("\0")):
        about, path = entry.split("\t", 1)
        if about.startswith("100") and (name := kept_as(path, spec)):
            (part / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(checkout / path, part / name)
    for name, text in spec.get("files", {}).items():
        (part / name).write_text(text)
    if change := spec.get("patch"):
        command = ["patch", "-p1", "--fuzz=0", "--no-backup-if-mismatch", "-d", part]
        subprocess.run(command, input=change, text=True, check=True, stdout=subprocess.DEVNULL)
    part.rename(made)


def prepared_tree(name, spec):
    """The folder that the runs about the tree `name` see, made once per pin and rules."""
    key = queries.digest(json.dumps([spec, INSTRUCTIONS], sort_keys=True).encode())
    made = run.WORK / "tasks" / "trees" / f"{name}-{key}"
    if not made.is_dir():
        repo = f"tasks/{name}-{spec['commit'][:12]}"
        run.fetch(repo, spec)
        copy_tracked(run.WORK / "repos" / repo, made, spec)
    return made


# The runs.


def stopped(stream, timed_out):
    """Whether the API did not let the run happen, so that it is not kept and the next call repeats it."""
    result, refused = None, False
    for line in stream.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "rate_limit_event":
            refused = refused or event["rate_limit_info"].get("status") == "rejected"
        elif event.get("type") == "system" and event.get("subtype") == "api_retry":
            refused = refused or event.get("error_status") == 429
        elif event.get("type") == "result":
            result = event
    if result is None:
        return refused or not timed_out
    if not result.get("is_error"):
        return False
    status = result.get("api_error_status") or 0
    return refused or status in (401, 403, 429) or status >= 500 or bool(LIMIT.search(result.get("result") or ""))


def right(task, record):
    """Whether the run's final answer matches all the task's patterns that it must, and none that it must not."""
    expect, final = task["expect"], record["final"]
    return (
        not record["error"]
        and all(re.search(pattern, final) for pattern in expect["all"])
        and not any(re.search(pattern, final) for pattern in expect["none"])
    )


def seen(task, record, transcript):
    """`record` with what its transcript says, and its score by the patterns as they are now."""
    stream = transcript.read_text(errors="replace")
    trace = traces.trace(stream)
    record = record | {key: trace[key] for key in ("turns", "first", "usd")}
    return record | {"steps": queries.steps(stream), "correct": right(task, record)}


def one(setup, task, arm, model, rnd):
    """One run, kept in the raw folder; None when the API did not let it happen."""
    kept = setup["raw"] / f"{task['id']}-{arm}-{model}-{rnd}.json"
    transcript = kept.with_suffix(".jsonl")
    if kept.exists():
        return seen(task, json.loads(kept.read_text()), transcript)
    folder = setup["tmp"] / secrets.token_hex(4)
    (folder / "repo").mkdir(parents=True)
    (folder / "home" / ".claude").mkdir(parents=True)
    env = queries.environment(arm)
    # The tree goes over the box's empty folder of the module.
    mounts = [*queries.mounts_of(setup, arm, folder), "--ro-bind", str(setup["trees"][task["tree"]]), "/q/repo"]
    token = {key: os.environ[key] for key in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN") if os.environ.get(key)}
    env |= token
    # shortcut: the login is inside the box, where Claude Code's permission rules and GUARD keep the model from it; give
    # the box no login (a proxy that adds it) before running tasks about code that is not trusted.
    if not token:  # writable, never read here: the CLI renews the login in this file
        mounts += ["--bind", str(queries.login_file()), "/q/home/.claude/.credentials.json"]
    mounts += ["--ro-bind", str(setup["claude"]), "/opt/cli/claude"]
    # A first message that no earlier run sent: each run pays for writing it to the API's cache, as a new session does.
    command = ["/opt/cli/claude", "-p", f"(Run {secrets.token_hex(4)}.) {task['prompt']}", "--model", model]
    command += ["--output-format", "stream-json", "--verbose", "--strict-mcp-config", "--permission-mode", "dontAsk"]
    command += ["--tools", "Read,Grep,Glob,Bash", "--disallowedTools", "Bash(*credentials*)", "Bash(*.claude*)"]
    mounts += queries.script(folder, "wrap.py", WRAP)
    hooks = [("Bash", "wrap.py")]
    if arm == "mcp":
        (folder / "home" / ".claude" / "CLAUDE.md").write_text(setup["agents_mcp"])
        mounts += queries.script(folder, "guard.py", GUARD)
        hooks.append((queries.TOOL, "guard.py"))
        command += ["--allowedTools", queries.TOOL, "--mcp-config", queries.server_config()]
    before = [
        {"matcher": tool, "hooks": [{"type": "command", "command": f"/usr/bin/python3 -I /opt/{name}"}]}
        for tool, name in hooks
    ]
    command += ["--settings", json.dumps({"hooks": {"PreToolUse": before}})]
    started, timed_out = time.monotonic(), False
    with open(transcript, "w") as stream:
        try:
            subprocess.run(
                queries.box(folder, command, mounts),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                timeout=TIMEOUT,
                check=False,
            )
        except subprocess.TimeoutExpired:
            timed_out = True
    seconds = round(time.monotonic() - started, 1)
    stranded = [p for p in (folder / "home" / ".claude").glob(".credentials.json?*") if p.stat().st_size]
    if stranded:
        sys.exit(f"claude could not write its renewed login back: move {stranded[0]} over {queries.login_file()}")
    shutil.rmtree(folder)
    text = transcript.read_text(errors="replace")
    record = queries.parsed(text)
    if stopped(text, timed_out) or (record["tokens"] is None and not timed_out):
        return None
    tools = queries.offered(text)
    if tools and (queries.TOOL in tools) != (arm == "mcp"):
        sys.exit(f"a run of the side {arm} had the wrong tools: {tools}; see {transcript}")
    if record["tokens"]:
        del record["tokens"]["weighted"]  # queries.py's weights, which are not the prices of all these models
    record |= {
        "task": task["id"],
        "arm": arm,
        "model_asked": model,
        "round": rnd,
        "seconds": seconds,
        "timeout": timed_out,
    }
    kept.write_text(json.dumps(record, indent=1) + "\n")
    return seen(task, record, transcript)


def measured(setup, wanted, models, rounds):
    """The records of the runs of each task of `wanted` on each side with each model; `rounds` is {model: runs}."""
    setup["raw"].mkdir(parents=True, exist_ok=True)
    stamp = setup["raw"] / "versions.json"
    recorded = json.loads(stamp.read_text()) if stamp.exists() else {}
    if any(setup["versions"].get(key, value) != value for key, value in recorded.items()):
        sys.exit(f"the runs in {setup['raw']} were made with other versions or tasks: give another --raw")
    stamp.write_text(json.dumps(recorded | setup["versions"], indent=1) + "\n")
    queries.checked(setup, list(ARMS))
    runs = []
    with concurrent.futures.ThreadPoolExecutor(len(ARMS)) as pool:
        for rnd in range(1, max(rounds[model] for model in models) + 1):
            for number, task in enumerate(wanted):
                for model in (model for model in models if rnd <= rounds[model]):
                    # Two at the same moment; which side starts first alternates.
                    order = ARMS[:: 1 if (number + rnd) % 2 else -1]
                    done = list(pool.map(functools.partial(one, setup, task, model=model, rnd=rnd), order))
                    for arm, record in zip(order, done, strict=True):
                        if record is None:
                            sys.exit(
                                f"{task['id']} {arm} {model} {rnd}: the API did not let the run happen (a usage limit, "
                                f"the login or the network); run the same command later to go on. See {setup['raw']}"
                            )
                        print(
                            f"{task['id']} {arm} {model} {rnd}: {record['turns']} turns, {record['tool_calls']} calls, "
                            f"{round(record['usd'] or 0, 4)} USD, {'right' if record['correct'] else 'wrong'}, "
                            f"{record['seconds']} s",
                            flush=True,
                        )
                    runs += done
    return runs


# The summary.


def figures(tasks, runs):
    """Over the tasks `tasks` and the runs of one model: per ratio the geometric mean of mcp over without, task by task,
    with the interval of queries.py; per side the right answers, the failures and the runs that used readdef.
    """
    by = {(arm, task["id"]): [] for arm in ARMS for task in tasks}
    for record in runs:
        if (record["arm"], record["task"]) in by:
            by[record["arm"], record["task"]].append(record)
    means = {(arm, key): {} for arm in ARMS for key in RATIOS}
    for task in tasks:
        firsts = [r["first"]["tokens"] for r in by["without", task["id"]] if r["first"]]
        start = round(statistics.median(firsts)) if firsts else None
        for arm in ARMS:
            found = by[arm, task["id"]]
            prices = [charts.priced(r, start, PRICES[r["model_asked"]]) for r in found if start is not None]
            values = {
                "cost": [price["euro"] * charts.RATE for price in prices if price],
                "turns": [r["turns"] for r in found if r["tokens"]],
                "tool_calls": [r["tool_calls"] for r in found if r["tokens"]],
            }
            for key, numbers in values.items():
                if numbers:
                    means[arm, key][task["id"]] = sum(numbers) / len(numbers)
    out = {"tasks": len(tasks), "ratios": {}, "mean": {}, "correct": {}, "timeouts": {}, "errors": {}}
    for key in RATIOS:
        without, mcp = means["without", key], means["mcp", key]
        logs = [math.log(mcp[task] / without[task]) for task in without if without[task] and mcp.get(task)]
        if logs:
            mean = math.exp(sum(logs) / len(logs))
            out["ratios"][key] = {"mean": mean, "interval": queries.interval(logs), "tasks": len(logs)}
    for arm in ARMS:
        found = [r for task in tasks for r in by[arm, task["id"]]]
        out["correct"][arm] = [sum(r["correct"] for r in found), len(found)]
        out["mean"][arm] = {
            key: sum(means[arm, key].values()) / len(means[arm, key]) for key in RATIOS if means[arm, key]
        }
        out["timeouts"][arm] = sum(r["timeout"] for r in found)
        out["errors"][arm] = sum(bool(r["error"]) and not r["timeout"] for r in found)
    out["used_readdef"] = sum(queries.ran_readdef(r) for task in tasks for r in by["mcp", task["id"]])
    return out


def mispriced(runs):
    """The runs whose tokens at PRICES are more than 2 % off the cost the CLI logged."""
    found = []
    for record in runs:
        if record["tokens"] and record["usd"]:
            price = PRICES[record["model_asked"]]
            usd = sum(record["tokens"][key] * price[key] for key in price) / 1e6
            if abs(usd - record["usd"]) > 0.02 * record["usd"]:
                found.append(record)
    return found


def summarize(tasks, runs):
    """{model: {"old" | "fresh" | "all": figures()}}."""
    out = {}
    for model in dict.fromkeys(r["model_asked"] for r in runs):
        own = [r for r in runs if r["model_asked"] == model]
        groups = {name: [t for t in tasks if name in (t["group"], "all")] for name in ("old", "fresh", "all")}
        out[model] = {name: figures(group, own) for name, group in groups.items() if group}
    return out


def shown(summary):
    """The summary as lines of text."""
    lines = []
    for model, groups in summary.items():
        for name, found in groups.items():
            lines.append(f"{model}, {name} tasks ({found['tasks']}), mcp over without:")
            for key, ratio in found["ratios"].items():
                low, high = ratio["interval"]
                lines.append(f"  {key}: {ratio['mean']:.3f} ({low:.3f} to {high:.3f}), {ratio['tasks']} tasks")
            for arm in ARMS:
                good, total = found["correct"][arm]
                mean = ", ".join(f"{key} {value:.4g}" for key, value in found["mean"][arm].items())
                lines.append(
                    f"  {arm}: {good}/{total} right, {found['timeouts'][arm]} timeouts, {found['errors'][arm]} errors; "
                    f"mean {mean}"
                )
            lines.append(f"  runs of mcp that used readdef: {found['used_readdef']}/{found['correct']['mcp'][1]}")
    return "\n".join(lines)


# Putting it together.


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--model",
        action="append",
        choices=list(ROUNDS),
        help=f"repeat for several; default: {' and '.join(DEFAULT_MODELS)}",
    )
    parser.add_argument("--claude", default="claude", help="the claude program")
    parser.add_argument("--readdef", default=queries.ROOT / "src", help="the folder with readdef and readdef_core.py")
    parser.add_argument("--ast-grep", default="ast-grep", help="the ast-grep program readdef gets")
    parser.add_argument("--rounds", type=int, help="runs per task and side, for every model; writes no result")
    parser.add_argument("--tasks", type=pathlib.Path, default=TASKS, help="the task file; default: tasks.json")
    parser.add_argument("--raw", type=pathlib.Path, help="keeps every run; default: one folder per task file")
    parser.add_argument("--tmp", help="for the folders of the running runs; default: in --raw")
    parser.add_argument("--only", action="append", help="a task id; repeat for several; writes no result")
    parser.add_argument("--list", action="store_true", help="print the tasks and their patterns, run nothing")
    parser.set_defaults(arm=["mcp"])  # what queries.base_setup() reads the server's instructions for
    options = parser.parse_args()
    name = "raw" if options.tasks.stem == TASKS.stem else f"raw-{options.tasks.stem}"
    options.raw = options.raw or queries.BENCH / "work" / "tasks" / name
    if options.rounds is not None and options.rounds < 1:
        parser.error("--rounds must be at least 1")
    stored = json.loads(options.tasks.read_text())
    tasks = stored["tasks"]
    if unknown := set(options.only or ()) - {task["id"] for task in tasks}:
        parser.error(f"no such task: {', '.join(sorted(unknown))}")
    wanted = [task for task in tasks if not options.only or task["id"] in options.only]
    if options.list:
        for task in wanted:
            pin = stored["trees"][task["tree"]]
            print(f"{task['id']} ({task['group']}, {pin['url']} at {pin['commit'][:12]})\n  {task['prompt']}")
            print(f"  all: {task['expect']['all']}\n  none: {task['expect']['none']}")
        return
    models = list(dict.fromkeys(options.model or DEFAULT_MODELS))
    rounds = {model: options.rounds or ROUNDS[model] for model in models}
    setup = queries.base_setup(options)
    del setup["versions"]["model"]  # one raw folder holds the runs of all models
    server = ("readdef_mcp.py", "readdef_start.py")
    setup["versions"]["readdef_mcp_sha256"] = queries.digest(
        *((setup["readdef"] / name).read_bytes() for name in server)
    )
    asked = [[task["id"], task["tree"], task["prompt"], stored["trees"][task["tree"]]] for task in tasks]
    setup["versions"]["tasks_sha256"] = queries.digest(json.dumps(asked, sort_keys=True).encode())
    setup["tmp"] /= str(os.getpid())  # calls for different models can share a raw folder
    setup["trees"] = {name: prepared_tree(name, stored["trees"][name]) for name in {task["tree"] for task in wanted}}
    runs = measured(setup, wanted, models, rounds)
    shutil.rmtree(setup["tmp"], ignore_errors=True)
    summary = summarize(wanted, runs)
    print(shown(summary))
    if off := mispriced(runs):
        print(f"note: {len(off)} runs cost more than 2 % other than their tokens at PRICES: check PRICES")
    if options.only or options.rounds:
        return
    versions = setup["versions"] | {"model_id": sorted({model for r in runs for model in r["model"]})}
    result = {
        "versions": versions,
        "rounds": rounds,
        "prices_usd_per_million_tokens": {model: PRICES[model] for model in models},
        "tasks": [{key: task[key] for key in ("id", "group", "tree")} for task in wanted],
        "summary": summary,
        # The final answer of a wrong run stays, to check the score by reading it.
        "runs": [{k: v for k, v in r.items() if k != "model" and (k != "final" or not r["correct"])} for r in runs],
    }
    results = run.results_folder(versions)
    (results / options.tasks.name).write_text(json.dumps(result, indent=1) + "\n")
    print(f"results: {results.relative_to(queries.ROOT)}")


if __name__ == "__main__":
    sys.exit(main())
