"""speed.py LANGUAGE SIZE_JSON OUT [--readdef-only]: seconds per lookup, in a named file and in the whole folder.

Run by run.py inside the tools container, after size.py. For 8 of its functions every tool runs 3 times, in turns
in a random order; a first round warms the file cache and is not counted. A function's time is its fastest run.

octocode, pitlane and cona (tools/adapters.py) take the same turns. The indexes of pitlane and cona are built
before, with the files in the cache, and the seconds that takes are reported on their own.

Serena is a server: it is timed after the others, so that its indexing does not slow them, in the same way. What it
costs once, its start up to the first answer and its first lookup in a whole project, is reported on its own.

readdef is also timed through its MCP server (src/readdef_mcp.py), once per call and once with READDEF_STAY_ALIVE=1.
The server is up and warm before the timing starts: what starting it costs is not counted. A lookup is one tools/call
round trip. --readdef-only times only readdef's own entries (the command and the two MCP modes), for a rerun that
keeps the other tools' figures.
"""

import json
import os
import pathlib
import random
import shutil
import statistics
import subprocess
import sys
import time

from tools import adapters, serena_mcp

READDEF = ["python3", "-I", "/tmp/readdef/readdef"]
TOOLS = ("readdef", "readdef-mcp", "readdef-mcp-stay", "ast-outline", "probe", "tilth", "rg", *adapters.TOOLS)
READDEF_TOOLS = ("readdef", "readdef-mcp", "readdef-mcp-stay")
NAMES, ROUNDS = 8, 3
PROBE_FOLDER = 'rg -l -w -F -e "$1" "$2" | sed "s|\\$|#$1|" | xargs -r probe extract --allow-tests -o plain'
# The installed readdef-mcp command, written as an installer writes it, beside the copied source.
MCP_STARTER = """#!/usr/bin/env -S python3 -I
import sys
sys.path.insert(0, "/tmp/readdef")
from readdef_start import mcp
sys.exit(mcp())
"""


def command(tool, place, file, name, folder):
    where = file if place == "file" else folder
    if tool == "readdef":
        return [*READDEF, name, where]
    if tool == "ast-outline":
        return ["ast-outline", "show", where, name]
    if tool == "probe":
        if place == "folder":
            return ["sh", "-c", PROBE_FOLDER, "sh", name, where]
        return ["probe", "extract", "--allow-tests", "-o", "plain", f"{file}#{name}"]
    if tool == "tilth":
        return ["tilth-bin", name, "--scope", where, "--expand=1"]
    return ["rg", "-n", "-w", *(["-A", "20"] if place == "file" else []), "-e", name, where]


class Mcp(adapters.Client):
    """The readdef MCP server over stdio, up and warm: one tools/call round trip per lookup, startup not counted."""

    def __init__(self, stay_alive):
        env = {key: value for key, value in os.environ.items() if not key.startswith("READDEF_")}
        if stay_alive:
            env["READDEF_STAY_ALIVE"] = "1"  # workers forked from the server, readdef_core already imported
        else:
            env["READDEF_BIN"] = "/tmp/readdef/readdef"  # the default backend: a subprocess per call
        starter = pathlib.Path("/tmp/readdef-mcp")
        starter.write_text(MCP_STARTER)
        starter.chmod(0o755)
        super().__init__([str(starter)], env)

    def read(self, name, where):
        """One tools/call of the read tool for one lookup, as an agent would make it."""
        self.call("read", {"names": [name], "paths": [where]})


def searched(language, file):
    """The folder of a whole-project lookup: the project or the part of it that was sampled."""
    return file.split("/")[0] if language in ("c", "cpp", "javascript") else "."


def index(rivals, items):
    """Build the indexes of the sampled projects; per tool with an index, the median seconds one took."""
    taken = {}
    for tool, rival in rivals.items():
        for file, _ in items:
            project = rival.split(file)[0]
            if project in rival.indexed:
                continue
            for path in project.rglob("*"):  # the files in the cache, as for the lookups
                if path.is_file() and not path.is_symlink():
                    path.read_bytes()
            if (seconds := rival.index(file)) is not None:
                taken.setdefault(tool, []).append(seconds)
    return {tool: round(statistics.median(seconds), 3) for tool, seconds in taken.items()}


def time_serena(language, items, seconds):
    """Time Serena's lookups into `seconds`; return what it costs once, and how many timed answers were errors."""
    serena = serena_mcp.Serena(language)
    starts, firsts, indexed, errors, cut_off = [], [], set(), 0, 0
    for file, name in items:  # one server per project: time each from its start to its first answer
        if serena.new(file):
            start = time.perf_counter()
            serena.find(name, file)
            starts.append(time.perf_counter() - start)
    for place in ("file", "folder"):
        for file, name in items:
            where = file if place == "file" else searched(language, file)
            for round_ in range(ROUNDS + 1):
                start = time.perf_counter()
                answer, error = serena.find(name, where)
                taken = time.perf_counter() - start
                project = serena.split(where)[0]
                if place == "folder" and project not in indexed:
                    indexed.add(project)
                    firsts.append(taken)
                    # Serena gives up after its tool_timeout: the time is then a floor.
                    cut_off += error and "Tool execution timed out" in answer
                if round_:
                    errors += error
                    seconds.setdefault((place, "serena"), {}).setdefault((file, name), []).append(taken)
    serena.close()
    return {
        "start": round(statistics.median(starts), 2),
        "first_project": round(statistics.median(firsts), 2),
        "errors": errors,
        "first_timed_out": cut_off,
    }


def main():
    language, sizes, out = sys.argv[1:4]
    tools = READDEF_TOOLS if "--readdef-only" in sys.argv[4:] else TOOLS
    rows = json.loads(pathlib.Path(sizes).read_text())["rows"]
    items = random.Random(11).sample([row["item"] for row in rows], min(NAMES, len(rows)))
    # A copy Python can write its bytecode beside, as beside an installed one; /readdef is read-only.
    shutil.copytree("/readdef", "/tmp/readdef", ignore=shutil.ignore_patterns("__pycache__"))
    # The MCP servers start before the timing and stay up; round 0 warms them, uncounted, like the file cache.
    measuring = [tool for tool in tools if tool == "rg" or adapters.selected(tool)]
    servers = {tool: Mcp(tool.endswith("stay")) for tool in measuring if tool.startswith("readdef-mcp")}
    rivals = adapters.load(language) if tools is TOOLS else {}
    turns = [tool for tool in measuring if tool not in adapters.TOOLS or tool in rivals]
    indexed = index(rivals, items)
    seconds = {}
    for place in ("file", "folder"):
        for file, name in items:
            folder = searched(language, file)
            where = file if place == "file" else folder
            for round_ in range(ROUNDS + 1):
                for tool in random.Random(round_).sample(turns, len(turns)):
                    if tool in rivals:
                        taken = rivals[tool].find([(where, [name])]).seconds
                    else:
                        start = time.perf_counter()
                        if tool in servers:
                            servers[tool].read(name, where)
                        else:
                            subprocess.run(command(tool, place, file, name, folder), capture_output=True, check=False)
                        taken = time.perf_counter() - start
                    if round_:
                        seconds.setdefault((place, tool), {}).setdefault((file, name), []).append(taken)
    for server in (*servers.values(), *rivals.values()):
        server.close()
    serves = tools is TOOLS and language in serena_mcp.SERVERS and adapters.selected("serena")
    once = time_serena(language, items, seconds) if serves else None
    result = {"serena_once": once} if once else {}
    if indexed:
        result["index"] = indexed
    for (place, tool), per_item in seconds.items():
        fastest = [min(times) for times in per_item.values()]
        result.setdefault(place, {})[tool] = {
            "median": round(statistics.median(fastest), 4),
            "max": round(max(fastest), 4),
        }
    pathlib.Path(out).write_text(json.dumps(result))


if __name__ == "__main__":
    main()
