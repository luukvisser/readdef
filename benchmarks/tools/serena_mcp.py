"""Serena for size.py and speed.py: a long-running server that is asked over MCP on stdio.

    serena_mcp.py    at the image build: let Serena download every language server by using it once

One server per project, with only the language server of the language measured. For Java, Serena gets a copy of the
sources without their pom.xml files: without network jdtls cannot import a Maven project and then finds nothing, and
it wants to write into the project it opens.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys

# Serena's language server per language. None for Kotlin: Serena's is JetBrains' kotlin-lsp, partly closed source.
SERVERS = {
    "typescript": "typescript",
    "javascript": "typescript",
    "java": "java",
    "rust": "rust",
    "go": "go",
    "bash": "bash",
    "c": "cpp",
    "cpp": "cpp",
    "python": "python",
}
# The flags `serena setup claude-code` registers, plus the interface that offers find_symbol as an MCP tool.
FLAGS = ("--context", "claude-code", "--agent-interface", "tools")


def create(project, language):
    """Write the project's configuration, with the one language server."""
    # Where the Dockerfile has Serena keep it; there after an earlier container with the same /tmp (resources.py).
    if pathlib.Path(f"/tmp/serena-projects/{pathlib.Path(project).name}/.serena/project.yml").is_file():
        return
    command = ["serena", "project", "create", str(project), "--language", SERVERS[language]]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    if done.returncode:
        raise RuntimeError(done.stdout + done.stderr)


def bodies(answer):
    """The "body" texts of a find_symbol answer, which is JSON; none when it is a message."""
    try:
        todo = [json.loads(answer)]
    except json.JSONDecodeError:
        return []
    found = []
    while todo:
        value = todo.pop(0)
        if isinstance(value, dict):
            found += [value["body"]] if isinstance(value.get("body"), str) else []
            todo += value.values()
        elif isinstance(value, list):
            todo += value
    return found


class Server:
    """`serena start-mcp-server` on one project."""

    def __init__(self, project, log):
        with open(log, "ab") as errors:
            self.process = subprocess.Popen(
                ["serena", "start-mcp-server", "--project", str(project), *FLAGS],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=errors,
                text=True,
                encoding="utf-8",
            )
        assert self.process.stdin and self.process.stdout
        self.stdin, self.stdout = self.process.stdin, self.process.stdout
        self.last = 0
        client = {"name": "bench", "version": "1"}
        hello = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": client}
        self.name = "serena"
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
                    raise RuntimeError(f"serena {method}: {answer['error']}")
                return answer["result"]
        raise RuntimeError(f"serena ended during {method}; see its log")

    def find(self, name, inside):
        """The text an agent gets for one function, and whether it is an error."""
        arguments = {"name_path_pattern": name, "relative_path": inside, "include_body": True}
        result = self.request("tools/call", {"name": "find_symbol", "arguments": arguments})
        return "".join(part.get("text", "") for part in result["content"]), bool(result.get("isError"))

    def close(self):
        self.stdin.close()
        try:
            self.process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.process.kill()


class Serena:
    """The servers for one language's sample, used from the folder that holds the sampled files."""

    def __init__(self, language):
        # No network in the containers that measure: uvx takes Pyright from its cache, however old that is.
        os.environ["UV_OFFLINE"] = "1"
        self.language = language
        self.servers = {}
        self.created = set()
        self.root = pathlib.Path.cwd()
        if language == "java":
            self.root = pathlib.Path("/tmp/java") / self.root.name
            shutil.copytree(
                ".", self.root, symlinks=True, ignore=shutil.ignore_patterns(".git", "pom.xml"), dirs_exist_ok=True
            )

    def split(self, path):
        """A file or folder as the other tools get it, as (project, path inside the project)."""
        if self.language in ("c", "cpp"):  # several repositories side by side, each its own project
            project, _, inside = path.partition("/")
            return self.root / project, inside
        return self.root, "" if path == "." else path

    def new(self, path):
        """Whether no server runs yet for the project of `path`; writes that project's configuration."""
        project = self.split(path)[0]
        if project not in self.created:
            create(project, self.language)
            self.created.add(project)
        return project not in self.servers

    def find(self, name, path):
        project, inside = self.split(path)
        if self.new(path):
            self.servers[project] = Server(project, f"/out/{self.language}.serena.log")
        answer, error = self.servers[project].find(name, inside)
        # Without its language server every lookup would count as a miss.
        if error and "language server manager is not initialized" in answer:
            raise RuntimeError(f"no language server, see serena's log: {answer[:600]}")
        return answer, error

    def close(self):
        for server in self.servers.values():
            server.close()


# One function that returns 42 per language, for the warm-up.
SAMPLES = {
    "typescript": {"tsconfig.json": "{}", "a.ts": "export function answer(): number {\n  return 42;\n}\n"},
    "javascript": {"a.js": "function answer() {\n  return 42;\n}\n"},
    "java": {"A.java": "public class A {\n    int answer() {\n        return 42;\n    }\n}\n"},
    "rust": {
        "Cargo.toml": '[package]\nname = "warm"\nversion = "0.1.0"\nedition = "2021"\n',
        "src/lib.rs": "pub fn answer() -> u32 {\n    42\n}\n",
    },
    "go": {"go.mod": "module warm\n\ngo 1.22\n", "a.go": "package warm\n\nfunc answer() int {\n\treturn 42\n}\n"},
    "bash": {"a.sh": "answer() {\n  echo 42\n}\n"},
    "c": {"a.c": "int answer(void)\n{\n    return 42;\n}\n"},
    "cpp": {"a.cc": "int answer()\n{\n    return 42;\n}\n"},
    "python": {"a.py": "def answer():\n    return 42\n"},
}


def warm():
    failed = []
    for language, files in SAMPLES.items():
        project = pathlib.Path(f"/tmp/warm/warm-{language}")
        for name, text in files.items():
            (project / name).parent.mkdir(parents=True, exist_ok=True)
            (project / name).write_text(text)
        create(project, language)
        log = project.with_suffix(".log")
        server = Server(project, log)
        answer, error = server.find("answer", list(files)[-1])
        server.close()
        ok = not error and any("42" in body for body in bodies(answer))
        print(language, "ok" if ok else f"FAILED {answer[:400]}\n{log.read_text()[-4000:]}", flush=True)
        if not ok:
            failed.append(language)
    if failed:
        sys.exit(f"warm-up failed: {failed}")


if __name__ == "__main__":
    warm()
