"""octocode, pitlane, cona and sem for size.py, speed.py and multi.py: how each is asked for functions by name.

Each is pinned in versions.toml and called as its own documentation says:

    octocode  its CLI: `structureSearch` for the lines of a declaration by name, then `localFetch` with those lines.
              docs/OCTOCODE_TOOLS.md: 'For a declaration by name, pass "operation":"symbols",
              "symbolFilter":{"terms":["outer"]}. A result like 4-8:function outer gives both ends for localFetch'.
    pitlane   its MCP server: `ensure_project_ready` once per project, then per name `locate_code` (intent "symbol")
              and `read_code_unit`. README.md, "Default Workflow": "Use `locate_code` when you need discovery without
              full source. Use `read_code_unit` once you know the target."
    cona      its CLI: `cona index` once per project, then `cona show`. README.md: "`show <Sym> --all` prints every
              definition of an ambiguous name", "A symbol can be written as `Name`, `Parent.Name` or `file.rs:Name`",
              and "`--path <dir>` scopes [...] `show` to a subtree".
    sem       its MCP server, as README.md sets an agent up (`claude mcp add sem -- sem mcp`): `sem_find` with mode
              "context", `in` the file or folder. skills/sem/SKILL.md: 'one `sem_find` call with mode `context`
              replaces a grep followed by a file read [...] Ambiguous names return a short candidate list; pass `in`
              only then'; without that mode it prints only `path:line`. A name with several definitions in one
              file gets their ids instead of code; a second call asks for those ids. Budget and hops are the
              defaults. It is called as `sem_context` with `fresh`, which `sem_find` hands the request to: a server
              answers a second request for the same body with one line, and every request here stands for a new agent.

A request is [(file or folder, [names])], all of one project; only the first page of an answer is read.
"""

import json
import os
import pathlib
import re
import shlex
import subprocess
import time

TOOLS = ("octocode", "pitlane", "cona", "sem")
# The languages a tool cannot be measured on. Octocode's outline, its lookup by name, has no grammar for them in the
# published build. pitlane matches the lines of a repository's .gitignore against absolute paths, so the "fzf" line of
# fzf, the Go sample, leaves its index empty; its index of home-assistant-core, the Python sample, was not done after
# 105 minutes on an Intel N150 with one CPU.
# shortcut: listed by hand, not detected; check again when a sample or a pinned version changes.
UNSUPPORTED = {"octocode": ("kotlin", "cpp", "bash"), "pitlane": ("go", "python")}
# Their data outside the read-only projects; cona keeps no usage statistics and fetches no helper program.
ENV = {
    "OCTOCODE_HOME": "/tmp/octocode",
    "CONA_DATA_DIR": "/tmp/cona",
    "CONA_NO_STATS": "1",
    "CONA_NO_FETCH_HELPER": "1",
}
QUERIES = 5  # the most queries of one octocode call
PITLANE_LIMITS = (3, 8)  # the default and the largest `limit` of locate_code

AMBIGUOUS_IN_FILE = r"(?m)is ambiguous in '[^']+'; use a qualified name or exact ID: (.+)$"
LISTED_ID = r"(?:^|, )(.+?) \(line \d+\)"


class Client:
    """An MCP server over stdio."""

    def __init__(self, command, env=None, cwd=None):
        self.name = pathlib.Path(command[0]).name
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            env=env,
            cwd=cwd,
        )
        assert self.process.stdin and self.process.stdout
        self.stdin, self.stdout = self.process.stdin, self.process.stdout
        self.last = 0
        client = {"name": "bench", "version": "1"}
        hello = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": client}
        self.hello = self.request("initialize", hello)
        self.send({"method": "notifications/initialized"})

    def send(self, message):
        self.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        self.stdin.flush()

    def request(self, method, params):
        self.last += 1
        self.send({"id": self.last, "method": method, "params": params})
        for line in self.stdout:
            answer = json.loads(line)
            if answer.get("id") == self.last and "method" not in answer:
                if "error" in answer:
                    raise RuntimeError(f"{self.name} {method}: {answer['error']}")
                return answer["result"]
        raise RuntimeError(f"{self.name} ended during {method}")

    def call(self, tool, arguments):
        """The text of one tool call, and whether it is an error."""
        result = self.request("tools/call", {"name": tool, "arguments": arguments})
        return "".join(part.get("text", "") for part in result["content"]), bool(result.get("isError"))

    def close(self):
        self.stdin.close()
        try:
            self.process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.process.kill()


class Answer:
    """What one request cost: the bytes an agent reads, the code in them, the calls as (tool, arguments) and the
    seconds they took."""

    def __init__(self):
        self.returned, self.seconds = 0, 0.0
        self.calls, self.parts, self.outputs = [], [], []

    @property
    def output(self):
        """Everything the calls of the request gave the agent, as one text."""
        return b"\n".join(self.outputs).decode(errors="replace")

    @property
    def printed(self):
        return b"\n\0\n".join(self.parts)

    def run(self, command, cwd=None):
        start = time.perf_counter()
        done = subprocess.run(command, capture_output=True, check=False, cwd=cwd)
        self.seconds += time.perf_counter() - start
        seen = done.stdout + (done.stderr if done.returncode else b"")
        self.returned += len(seen)
        self.outputs.append(seen)
        self.calls.append(("Bash", {"command": shlex.join(command)}))
        return done


def timed_index(command, cwd):
    """Run an index build; the seconds it took and what it printed."""
    start = time.perf_counter()
    done = subprocess.run(command, capture_output=True, text=True, check=False, cwd=cwd)
    taken = time.perf_counter() - start
    if done.returncode:  # without its index every lookup would count as a miss
        raise RuntimeError(f"{shlex.join(command)}: {done.stdout}{done.stderr}")
    return taken, done.stdout


class Tool:
    """One tool on one language's sample, used from the folder that holds the sampled files."""

    def __init__(self, language):
        self.language = language
        self.root = pathlib.Path.cwd()
        self.indexed = set()

    def split(self, path):
        """A file or folder as the other tools get it, as (project, path inside the project)."""
        if self.language in ("c", "cpp"):  # several repositories side by side, each its own project
            project, _, inside = path.partition("/")
            return self.root / project, inside
        return self.root, "" if path == "." else path

    def index(self, path):
        """Build the index of the project of `path` unless that is done; the seconds it took, or None."""
        project = self.split(path)[0]
        if project in self.indexed:
            return None
        self.indexed.add(project)
        return self.build(project)

    def build(self, project):
        return None  # no index

    def close(self):
        pass


def declared(rows, names):
    """The line ranges of the functions of `names` in an outline of octocode, from rows such as
    "6-8:method toString (doc 2, start 5, parent A)"; `start` is where the decorators begin. A name that has no row
    of a function counts with its other rows."""
    found = {}
    for row in rows:
        head, _, about = row.partition(" (")
        match = re.fullmatch(r"(\d+)(?:-(\d+))?: *(.+) (\S+)", head)
        if match and match[4] in names:
            start = re.search(r"\bstart (\d+)", about)
            first = min(int(match[1]), int(start[1]) if start else int(match[1]))
            function = match[3].split()[-1] in ("function", "method", "constructor")
            found.setdefault(match[4], []).append(
                (function, {"startLine": first, "endLine": int(match[2] or match[1])})
            )
    return [
        span for spans in found.values() for function, span in spans if function or not any(other for other, _ in spans)
    ]


class Octocode(Tool):
    def find(self, wanted, definitions=1):
        answer = Answer()
        queries = [
            {"path": where, "operation": "symbols", "symbolFilter": {"terms": list(names)}} for where, names in wanted
        ]
        spans = {}
        for i in range(0, len(queries), QUERIES):
            chunk = queries[i : i + QUERIES]
            command = ["octocode-mcp", "structureSearch", json.dumps({"queries": chunk})]
            answer.run(command)
            # The same answer as data, neither timed nor counted: an agent reads the lines from the text.
            again = [command[0], "--json", *command[1:]]
            data = subprocess.run(again, capture_output=True, check=False).stdout
            for result in json.loads(data)["results"]:
                query, found = chunk[result["index"]], result["data"]
                listed = found.get("files") or [{"path": query["path"], "symbols": found.get("symbols", [])}]
                for file in listed:
                    if ranges := declared(file.get("symbols", []), query["symbolFilter"]["terms"]):
                        spans.setdefault(file["path"], []).extend(ranges)
        files = [{"path": path, "ranges": ranges} for path, ranges in spans.items()]
        for i in range(0, len(files), QUERIES):
            command = ["octocode-mcp", "localFetch", json.dumps({"queries": files[i : i + QUERIES]})]
            answer.parts.append(answer.run(command).stdout)
        return answer


class Pitlane(Tool):
    server = None

    def build(self, project):
        seconds, report = timed_index(["pitlane", "index", str(project)], project)
        if not json.loads(report)["file_count"]:  # an empty index would count every lookup as a miss
            raise RuntimeError(f"pitlane indexed no file of {project}: {report}")
        self.server = self.server or Client(["pitlane-mcp"])
        text, error = self.server.call("ensure_project_ready", {"project": str(project)})
        if error:
            raise RuntimeError(f"pitlane ensure_project_ready: {text[:600]}")
        return seconds

    def call(self, answer, tool, arguments):
        """One tool call, counted in `answer`; its JSON, empty when it is an error or a message."""
        assert self.server
        start = time.perf_counter()
        text, error = self.server.call(tool, arguments)
        answer.seconds += time.perf_counter() - start
        answer.returned += len(text.encode())
        answer.outputs.append(text.encode())
        answer.calls.append((f"mcp__pitlane__{tool}", arguments))
        try:
            return {} if error else json.loads(text)
        except json.JSONDecodeError:
            return {}

    def find(self, wanted, definitions=1):
        answer = Answer()
        self.index(wanted[0][0])
        project = self.split(wanted[0][0])[0]
        for where, names in wanted:
            inside = self.split(where)[1]
            named = pathlib.Path(where).is_file()
            for name in names:
                arguments = {"project": str(project), "query": name, "intent": "symbol"}
                if inside:
                    arguments["scope"] = inside if named else f"{inside}/**"
                if definitions > PITLANE_LIMITS[0]:
                    arguments["limit"] = min(definitions, PITLANE_LIMITS[1])
                for result in self.call(answer, "locate_code", arguments).get("results", []):
                    if result["name"] == name and (not named or result["file"] == str(project / inside)):
                        unit = {"project": str(project), "symbol_id": result["id"]}
                        source = self.call(answer, "read_code_unit", unit).get("source", "")
                        answer.parts.append(source.encode())
        return answer

    def close(self):
        if self.server:
            self.server.close()


class Cona(Tool):
    def build(self, project):
        return timed_index(["cona", "index"], project)[0]

    def find(self, wanted, definitions=1):
        answer = Answer()
        self.index(wanted[0][0])
        arguments = []
        for where, names in wanted:
            inside = self.split(where)[1]
            if pathlib.Path(where).is_file():
                arguments += [f"{inside}:{name}" for name in names]
            else:
                arguments += [*(["--path", inside] if inside else []), *names]
        done = answer.run(["cona", "show", "--all", *arguments], self.split(wanted[0][0])[0])
        # Its lines are " 12 code": without the padded number, they are the file's.
        answer.parts.append(re.sub(rb"(?m)^ *\d+(?: |$)", b"", done.stdout))
        return answer


class Sem(Tool):
    def __init__(self, language):
        super().__init__(language)
        self.servers = {}  # project: its server

    def build(self, project):
        """The server of `project`, and the graph it builds at the first request: that of a name nothing has."""
        start = time.perf_counter()
        server = self.servers[project] = Client(["sem", "mcp"], cwd=project)
        text, _ = server.call("sem_context", {"entity_name": "no_such_name_in_any_sample"})
        if "not found in this repo" not in text:  # anything else would count every lookup as a miss
            raise RuntimeError(f"sem built no graph of {project}: {text[:600]}")
        return time.perf_counter() - start

    def find(self, wanted, definitions=1):
        answer = Answer()
        self.index(wanted[0][0])
        server = self.servers[self.split(wanted[0][0])[0]]
        for where, names in wanted:
            inside = self.split(where)[1]
            one = len(names) == 1
            arguments = {"entity_name": names[0]} if one else {"entities": list(names)}
            written = {"query": names[0], "mode": "context"} if one else {"queries": list(names), "mode": "context"}
            if inside:
                arguments["file_path"] = written["in"] = inside
            text = self.call(server, answer, arguments, written)
            if ids := [i for listed in re.findall(AMBIGUOUS_IN_FILE, text) for i in re.findall(LISTED_ID, listed)]:
                self.call(server, answer, {"entities": ids}, {"queries": ids, "mode": "context"})
        return answer

    def call(self, server, answer, arguments, written):
        """One call to sem, added to `answer`; `written` is it as the agent writes it to `sem_find`."""
        start = time.perf_counter()
        text, _ = server.call("sem_context", {**arguments, "fresh": True})
        answer.seconds += time.perf_counter() - start
        answer.returned += len(text.encode())
        answer.outputs.append(text.encode())
        answer.parts.append(text.encode())
        answer.calls.append(("mcp__sem__sem_find", written))
        return text

    def close(self):
        for server in self.servers.values():
            server.close()


def selected(name):
    """Whether this run measures the tool of `name`: all of them, unless run.py --tool named some."""
    wanted = os.environ.get("BENCH_TOOLS")
    name = name.split(",", maxsplit=1)[0]
    return not wanted or any(name == tool or name.startswith(f"{tool}-") for tool in wanted.split(","))


def load(language):
    """{tool: Tool} of the tools that support `language` and that this run measures."""
    os.environ.update(ENV)
    classes = {"octocode": Octocode, "pitlane": Pitlane, "cona": Cona, "sem": Sem}
    return {
        tool: classes[tool](language) for tool in TOOLS if selected(tool) and language not in UNSUPPORTED.get(tool, ())
    }
