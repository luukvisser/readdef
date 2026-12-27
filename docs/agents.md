# What to tell an agent so that it uses readdef

Add these lines to the instructions the agent reads. `readdef --agents` prints them:

```markdown
- **Read code with `readdef`, not with `sed -n` or line ranges.** It prints numbered definitions. Ask for all at once.
  - A call fits what the harness keeps: make big ones separate tool calls in one step, not chained with `;`.
  - Known name: `readdef NAME[,NAME...] [PATH...]`, no search first.
  - Known text in it: `readdef -e PATTERN [PATH...]` prints the functions or Markdown sections around the hits, long ones in part.
  - Known line, range or file: `readdef FILE:LINE`, `readdef FILE:A-B,C-D` or `readdef FILE`.
  - Only where or which, or readdef finds nothing: `rg -n`. Do not print code too.
```

| Agent | Where the lines go |
|---|---|
| Agents that read `AGENTS.md`, such as Codex | `AGENTS.md` in the project, or `~/.codex/AGENTS.md` for every project of Codex |
| Claude Code | `CLAUDE.md` in the project, or `~/.claude/CLAUDE.md`; a `CLAUDE.md` with the line `@AGENTS.md` shares one file |
| Mistral Vibe | `AGENTS.md` in the project, or `~/.vibe/AGENTS.md` |

```sh
readdef --agents >> AGENTS.md
```

A subagent that does not read these files needs the lines in its own profile or in its brief.

Mistral Vibe captures 16,000 bytes of a command's output by default, less than one call of readdef may print: set
`READDEF_MAX_CHARS` below that there.

## Optional: an MCP tool instead of the command

`readdef-mcp`, installed with readdef, is an MCP server with one tool, `read`, that runs readdef. Installing
registers nothing. With Claude Haiku it cost less than the command (49 % against 35 % cheaper than
reading without readdef, 3 runs per question), and with `READDEF_STAY_ALIVE=1` it answers faster (24 ms against
59 ms in a named file).

In Claude Code, register it under the name `readdef`, so that the tool is `mcp__readdef__read`:

```sh
claude mcp add --scope user readdef -- readdef-mcp
```

`--scope user` is for all your projects; without it, the server is added for the current project only.

Then give the agent these lines instead of the ones above, not both. `readdef-mcp --agents` prints them:

```markdown
When reading code, use the `mcp__readdef__read` tool to print a whole function or class by name instead of Read with line ranges; give all names you need in one call.
To list where a name is called, give `calls`: one `path:line: name: text` line per call, naming the function around it, not the code around each.
Use Grep to find where a word occurs, and Read only for whole files or ranges you already know. Keep each call to a few definitions: its output counts against your context.
```

![Two agent sessions, each with its own readdef-mcp server; a main agent and two subagents share one; calls run side by side in two modes](assets/agents.svg)

Whether subagents share the session's server depends on the harness: Claude Code documents that a subagent without
its own `tools` list inherits the main agent's tools, MCP tools included; other harnesses differ.
