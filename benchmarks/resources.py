#!/usr/bin/env python3
"""resources.py LANGUAGE ITEMS OUT [--repos FOLDER] [--readdef FOLDER] [--time] [--names N]: memory, index size and,
with --time, one-off and after-edit times of the tools of headline.py. ITEMS is that language's headline.json.

Run on the host, after run.py has built the image. Each measurement is its own container without network, and its peak
is the cgroup's `memory.peak`: all processes the tool starts together, their kernel memory and the page cache they are
the first to touch (files the host already has cached are not charged). The harness in the container is measured alone
as "baseline". /tmp is one folder per tool, kept between containers, so that a lookup meets the index built before.

    build   the index of cona, pitlane, sem and serena: peak memory, the size /tmp grows by, seconds
    call    one lookup for a function, in a named file and in the whole project: peak memory
    idle    the servers, 5 s after one lookup: memory held (`memory.current`) and its anonymous part
    edit    the first lookup after a comment line was added to the file, on a writable copy (only with --time)

Seconds mean something only on a machine that does nothing else, so they are recorded with --time alone. Serena's
language servers also write under /opt/serena-home, which is not kept and not counted in the size.
"""

import argparse
import json
import os
import pathlib
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import tomllib

import headline
import speed
from tools import adapters

BENCH = pathlib.Path(__file__).resolve().parent
TOOLS = ("readdef", "ast-outline", "probe", "tilth", "serena", "octocode", "pitlane", "cona", "sem")
INDEXED = ("serena", "pitlane", "cona", "sem")
MCP_READDEF = ("readdef-mcp", "readdef-mcp-stay")  # a subprocess per call, or workers that stay
SERVERS = (*MCP_READDEF, "tilth", "serena", "octocode", "pitlane", "cona", "sem")
CGROUP = pathlib.Path("/sys/fs/cgroup")
IDLE_SECONDS = 5
TIMEOUT = 1800  # per container


def memory():
    peak = int((CGROUP / "memory.peak").read_text())
    current = int((CGROUP / "memory.current").read_text())
    stat = dict(line.split() for line in (CGROUP / "memory.stat").read_text().splitlines())
    return {"peak": peak, "current": current, "anon": int(stat["anon"])}


def used(folder):
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file() and not p.is_symlink())


def started(tools, tool, file):
    """Make `tools` use the index that the build phase left, without building it again."""
    if tool == "pitlane" and tool in tools.rivals:
        rival = tools.rivals[tool]
        project = rival.split(file)[0]
        rival.indexed.add(project)
        rival.server = adapters.Client(["pitlane-mcp"])
        rival.server.call("ensure_project_ready", {"project": str(project)})
    elif tool == "cona" and tool in tools.rivals:
        tools.rivals[tool].indexed.add(tools.rivals[tool].split(file)[0])


def inside(arguments):
    """One measurement, in the container; prints its figures as one line of JSON."""
    language, tool, place, phase, file, name = arguments
    before = used(pathlib.Path("/tmp"))
    if phase == "edit":
        copy = pathlib.Path("/tmp/edit") / pathlib.Path.cwd().name
        shutil.copytree(".", copy, symlinks=True, ignore=shutil.ignore_patterns(".git"), dirs_exist_ok=True)
        os.chdir(copy)
    if tool in MCP_READDEF:
        shutil.copytree("/readdef", "/tmp/readdef", ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)
    start = time.perf_counter()
    tools = headline.Tools(language, [tool] if tool in TOOLS and phase != "baseline" else [])
    found = {}
    where = file if place == "file" else speed.searched(language, file)
    if phase == "build":
        if tool == "serena":  # its index is what the first lookup in the project leaves behind
            tools.ask(tool, speed.searched(language, file), name)
        else:
            tools.rivals[tool].index(file)
    elif phase == "call":
        started(tools, tool, file)
        start = time.perf_counter()
        tools.ask(tool, where, name)
    elif phase == "idle":
        if tool in MCP_READDEF:
            server = speed.Mcp(tool == "readdef-mcp-stay")
            server.read(name, file)
        else:
            started(tools, tool, file)
            tools.ask(tool, where, name)
        time.sleep(IDLE_SECONDS)
    elif phase == "edit":
        tools.ask(tool, where, name)
        with open(file, "ab") as source:
            source.write(b"\n# edited\n" if language in ("bash", "python") else b"\n// edited\n")
        start = time.perf_counter()
        tools.ask(tool, where, name)
    found["seconds"] = time.perf_counter() - start
    found |= memory()
    found["grown"] = used(pathlib.Path("/tmp")) - before
    print("RESOURCES " + json.dumps(found), flush=True)
    os._exit(0)  # a server that is still running ends with the container


def measure(options, data, tool, place, *, phase, file="", name=""):
    repo = "" if options.language in ("c", "cpp") else options.repo
    log = data.parent / "log"  # where Serena's log goes
    log.mkdir(exist_ok=True)
    mounts = {options.repos: "/src:ro", options.readdef: "/readdef:ro", BENCH: "/bench:ro", data: "/tmp", log: "/out"}
    volumes = [part for host, there in mounts.items() for part in ("-v", f"{host}:{there}")]
    container = f"readdef-resources-{os.getpid()}"
    command = ["docker", "run", "--rm", "--name", container, "--network", "none", "--cpus", "1"]
    command += ["--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp", *volumes, "-w", f"/src/{repo}"]
    command += ["readdef-bench", "nice", "-n", "19", "python3", "-B", "/bench/resources.py", "--inside"]
    command += [options.language, tool, place, phase, file, name]
    try:
        done = subprocess.run(command, capture_output=True, text=True, check=False, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "stop", container], check=False, capture_output=True)
        return {"error": f"over {TIMEOUT} s"}
    for line in done.stdout.splitlines():
        if line.startswith("RESOURCES "):
            found = json.loads(line.removeprefix("RESOURCES "))
            if not options.time:
                del found["seconds"]
            return found
    return {"error": (done.stderr or done.stdout)[-600:]}


def middle(cells, key):
    values = [cell[key] for cell in cells if key in cell]
    return {"median": statistics.median(values), "max": max(values)} if values else None


def main():
    if sys.argv[1:2] == ["--inside"]:
        return inside(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("language")
    parser.add_argument("items", type=pathlib.Path)
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--repos", type=pathlib.Path, default=BENCH / "work" / "repos")
    parser.add_argument("--readdef", type=pathlib.Path, default=BENCH.parent / "src")
    parser.add_argument("--time", action="store_true", help="also record seconds; only on a quiet machine")
    parser.add_argument("--names", type=int, default=8)
    options = parser.parse_args()
    options.repos, options.readdef = options.repos.resolve(), options.readdef.resolve()
    sample = json.loads(options.items.read_text())
    rows = random.Random(7).sample(sample["rows"], min(options.names, len(sample["rows"])))
    tools = sample["summary"]["tools"]
    options.repo = tomllib.loads((BENCH / "repos.toml").read_text())["samples"][options.language]["repos"][0]
    found = {"baseline": None, "build": {}, "call": {}, "idle": {}, "edit": {}}
    with tempfile.TemporaryDirectory(dir=options.out.parent) as work:
        data = {tool: pathlib.Path(work) / tool for tool in (*TOOLS, *MCP_READDEF, "baseline")}
        for folder in data.values():
            folder.mkdir()
        found["baseline"] = measure(options, data["baseline"], "readdef", "file", phase="baseline")
        file, name = rows[0]["item"]
        for tool in tools:
            if tool in INDEXED:
                found["build"][tool] = measure(options, data[tool], tool, "folder", phase="build", file=file, name=name)
        for tool in tools:
            found["call"][tool] = {}
            for place in ("file", "folder"):
                cells = [
                    measure(options, data[tool], tool, place, phase="call", file=row["item"][0], name=row["item"][1])
                    for row in rows
                ]
                found["call"][tool][place] = {
                    "peak": middle(cells, "peak"),
                    "seconds": middle(cells, "seconds"),
                    "errors": [cell["error"] for cell in cells if "error" in cell][:1],
                }
                print(f"{options.language}: {tool} {place}", flush=True)
        for tool in SERVERS:
            if tool in tools or tool in MCP_READDEF:
                found["idle"][tool] = measure(options, data[tool], tool, "file", phase="idle", file=file, name=name)
        if options.time:
            for tool in tools:
                found["edit"][tool] = measure(options, data[tool], tool, "folder", phase="edit", file=file, name=name)
    options.out.write_text(json.dumps(found, indent=1) + "\n")


if __name__ == "__main__":
    sys.exit(main())
