"""context.py LANGUAGE OUT: the bytes each tool puts in an agent's context before any call.

Run by run.py inside the tools container, in the folder of a sampled project. Per MCP server, as it registers by
default: its tool definitions (tools/list, as compact JSON) and its instructions. Then the instruction blocks: what
`cona agents install claude` writes and what its session-start hook adds for this project, and the blocks that readdef,
ast-outline and pitlane ask the user to add. octocode installs none, and probe's command prints none.
"""

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

import speed
from tools import adapters, serena_mcp

READDEF = ["python3", "-I", "/tmp/readdef/readdef"]
PITLANE_GUIDE = pathlib.Path("/opt/pitlane-agent-guidance.md")  # docs/agent-guidance.md of the pinned release


def served(server):
    """The bytes a server's tool definitions and instructions take."""
    listed = server.request("tools/list", {})
    server.close()
    if listed.get("nextCursor"):
        raise RuntimeError(f"{server.name}: tools/list has more pages")
    tools = json.dumps(listed["tools"], separators=(",", ":"), ensure_ascii=False)
    return {
        "tools": len(listed["tools"]),
        "tool_bytes": len(tools.encode()),
        "instruction_bytes": len(server.hello.get("instructions", "").encode()),
    }


def output(command, **kwargs):
    return subprocess.run(command, capture_output=True, check=True, stdin=subprocess.DEVNULL, **kwargs).stdout


def serena_served():
    serena = serena_mcp.Serena("python")
    serena.new(".")
    return served(serena_mcp.Server(serena.split(".")[0], "/tmp/serena.log"))


def cona_blocks():
    """What `cona agents install claude` puts in context, installed in an empty repository with its own home."""
    fresh, home = pathlib.Path("/tmp/cona-install"), pathlib.Path("/tmp/cona-home")
    for folder in (fresh / ".git" / "objects", fresh / ".git" / "refs", home):
        folder.mkdir(parents=True)
    (fresh / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    env = {**os.environ, "HOME": str(home), "CONA_DATA_DIR": str(home / "data")}
    output(["cona", "agents", "install", "claude"], cwd=fresh, env=env)
    if "cona" not in json.loads((fresh / ".mcp.json").read_text())["mcpServers"]:
        raise RuntimeError("cona installed no MCP server: the MCP figures do not belong to this set-up")
    skill = (fresh / ".claude" / "skills" / "cona" / "SKILL.md").read_bytes()
    # The session-start hook, in the named project: its text holds a map of that project's symbols.
    hook = json.loads(output(["cona", "index", "--quiet", "--session-start"]))
    return {
        "CLAUDE.md": (fresh / "CLAUDE.md").stat().st_size,
        "skill name and description": len(skill.split(b"---", 2)[1]),
        "session-start hook": len(hook["hookSpecificOutput"]["additionalContext"].encode()),
    }


def main():
    _, out = sys.argv[1:]
    os.environ.update(adapters.ENV)
    shutil.copytree("/readdef", "/tmp/readdef", ignore=shutil.ignore_patterns("__pycache__"))
    local = {**os.environ, "OCTOCODE_ENABLE_LOCAL": "true"}
    guide = re.search(r"```markdown\n(.*?)```", PITLANE_GUIDE.read_text(), re.S)
    assert guide, "no block in pitlane's agent guidance"
    entries = {
        # Two set-ups of readdef: the command with its block in AGENTS.md, or the MCP server with its own.
        "readdef": lambda: {"blocks": {"readdef --agents": len(output([*READDEF, "--agents"]))}},
        "readdef-mcp": lambda: {
            "mcp": served(speed.Mcp(False)),
            "blocks": {"readdef-mcp --agents": len(output(["/tmp/readdef-mcp", "--agents"]))},
        },
        # By default octocode's server has only its GitHub and package tools; local code needs the variable.
        "octocode": lambda: {"mcp": served(adapters.Client(["octocode-mcp", "mcp"]))},
        "ast-outline": lambda: {"blocks": {"ast-outline prompt": len(output(["ast-outline", "prompt"]))}},
        "probe": lambda: {"blocks": {}},
        "tilth": lambda: {"mcp": served(adapters.Client(["tilth-bin", "--mcp"]))},
        "serena": lambda: {"mcp": serena_served()},
        "octocode, local tools on": lambda: {"mcp": served(adapters.Client(["octocode-mcp", "mcp"], local))},
        "pitlane": lambda: {
            "mcp": served(adapters.Client(["pitlane-mcp"])),
            "blocks": {"docs/agent-guidance.md, suggested": len(guide[1].encode())},
        },
        "cona": lambda: {"mcp": served(adapters.Client(["cona", "mcp"])), "blocks": cona_blocks()},
        "sem": lambda: {"mcp": served(adapters.Client(["sem", "mcp"]))},
    }
    tools = {name: entry() for name, entry in entries.items() if adapters.selected(name)}
    result = {"project": pathlib.Path.cwd().name, "tools": tools}
    pathlib.Path(out).write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
