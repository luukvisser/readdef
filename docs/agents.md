# What to tell an agent so that it uses readdef

Add these lines to the instructions the agent reads. `readdef --agents` prints them:

```markdown
- **Read code with `readdef`, not with `sed -n` or line ranges.** It prints numbered definitions. Ask for all at once.
  - A call fits what the harness keeps: make big ones separate tool calls in one step, not chained with `;`.
  - Known name: `readdef NAME[,NAME...] [PATH...]`, no `rg` or other search first. A name may hold `*` and `?` patterns, as in `*Backchannel` or `test_*`.
  - Known text in it: `readdef -e PATTERN [PATH...]` prints the functions or Markdown sections around the hits, long ones in part.
  - Known line, range or file: `readdef FILE:LINE`, `readdef FILE:A-B,C-D` or `readdef FILE`.
  - A file at a git revision: readdef REF:path reads it at that revision (REF:./path from the current folder).
  - A file's shape first: `readdef --outline FILE` lists each definition's signature with its line range, without the body; a folder lists names only, and `--names`/`--signatures` force a style. Outline the folders you need, not the root.
  - Prefer a name over a whole file or folder: those print everything in them, which costs context.
  - Only where or which, or readdef finds nothing: `rg -n`. Do not print code too.
```

| Agent | Where the lines go |
|---|---|
| Agents that read `AGENTS.md`, such as Codex | `AGENTS.md` in the project, or `~/.codex/AGENTS.md` for every project of Codex |
| Claude Code | `CLAUDE.md` in the project, or `~/.claude/CLAUDE.md`; a `CLAUDE.md` with the line `@AGENTS.md` shares one file |
| Mistral Vibe | `AGENTS.md` in the project, or `~/.vibe/AGENTS.md` |
| pi | `AGENTS.md` in the project or a parent folder, or `~/.pi/agent/AGENTS.md` for every project |
| OpenCode | `AGENTS.md` in the project (read up to the project root), or `~/.config/opencode/AGENTS.md` for every project |
| Google Antigravity | `AGENTS.md` in the workspace root or a parent up to the repository root, or `~/.gemini/AGENTS.md` for every project |

```sh
readdef --agents >> AGENTS.md
```

A subagent that does not read these files needs the lines in its own profile or in its brief.

Mistral Vibe captures 16,000 bytes of a command's output by default, less than one call of readdef may print: set
`READDEF_MAX_CHARS` below that there.

## Per agent: the command, a permission rule, and MCP

What lets `readdef` run and how `readdef-mcp` is registered over stdio; where the lines go is in the table
above. Sources read 2026-12-27. Allowing `readdef` without a prompt lets the agent read any file the user can read.

### pi

Docs: [configuration.md](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/configuration.md), [security.md](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/security.md), [mcp.md](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/mcp.md), read 2026-12-27; untested.
No built-in allowlist or sandbox: tools run with the user's permissions and pi does not ask before every tool call.
MCP is built in: `pi mcp add readdef -- readdef-mcp`, or `~/.pi/agent/mcp.json`:

```json
{"mcpServers": {"readdef": {"command": "readdef-mcp"}}}
```

Tool: `mcp__readdef__read`, so the `readdef-mcp --agents` lines fit unchanged.

### OpenCode

Docs: [instructions](https://opencode.ai/docs/instructions), [permissions](https://opencode.ai/docs/permissions), [mcp-servers](https://opencode.ai/docs/mcp-servers), read 2026-12-27; untested. V2 config names. The default
policy allows shell commands; to keep a general ask, put the specific rule last (last match wins):

```jsonc
{"permissions": [{"action": "shell", "resource": "*", "effect": "ask"}, {"action": "shell", "resource": "readdef *", "effect": "allow"}]}
```

MCP: `opencode mcp add readdef -- readdef-mcp`, or in `opencode.jsonc`:

```jsonc
{"mcp": {"servers": {"readdef": {"type": "local", "command": ["readdef-mcp"], "codemode": false}}}}
```

Tool: `readdef_read` — change the name in the `readdef-mcp --agents` lines (`codemode: false` exposes it directly).

### Mistral Vibe

Docs: [mcp-servers](https://docs.mistral.ai/vibe/code/cli/mcp-servers), read 2026-12-27. In `~/.vibe/config.toml`:

```toml
[tools.bash]
allowlist_extra = ["readdef"]

[[mcp_servers]]
name = "readdef"
transport = "stdio"
command = "readdef-mcp"
```

Or register MCP with `vibe mcp add readdef --transport stdio --command readdef-mcp`.

Vibe offers no direct MCP tool: `search_tool_functions` finds it as
`mcp_readdef.read`, and a `run_typescript` program calls it as `await tools.mcp_readdef.read({...})`.
`readdef_read` is its config and permission name, not a callable tool; allow it without asking with
`[tools.readdef_read] permission = "always"`.

The `readdef-mcp --agents` lines below name Claude Code's tool, so a Vibe model gets these lines instead:

```markdown
When reading code, use readdef's MCP tool. It is not in your direct tool list: call it from a run_typescript
program as `await tools.mcp_readdef.read({...})` (`search_tool_functions` finds it as `mcp_readdef.read`).
Give all names you need in one call, e.g. `{"names": ["parse_args", "Config.load"]}`; ask for a name rather
than a whole file or folder, which print everything in them.
To list where a name is called, give `calls`: one `path:line: name: text` line per call, naming the function
around it, not the code around each.
For a definition whose name you know, use `names`, not `rg`.
To see a file's or folder's definitions before printing one, give `outline`: a `== path` line per file, then one
line per definition with its line range (read it as FILE:A-B), without bodies; signatures for named files, names
for folders, and `style` forces either. Outline the folders you need, not the root.
Find where a word occurs with `rg` through bash. Give lines you already know as FILE:A-B in `locations`, in the
same call as the names; read a file only when you need it whole.
Keep each call to a few definitions: its output counts against your context.
```

### Google Antigravity

Docs: [rules](https://antigravity.google/docs/rules/), [mcp](https://antigravity.google/docs/mcp), [permissions](https://antigravity.google/docs/permissions/), read 2026-12-27; untested. Allow `command(readdef)`
(App: Settings > Permissions > Terminal commands, paste `readdef`; CLI: `/permissions`);
MCP calls ask by default, so allow `mcp(readdef/read)`. MCP over stdio: `agy mcp add readdef readdef-mcp`, or
`~/.gemini/config/mcp_config.json`:

```json
{"mcpServers": {"readdef": {"command": "readdef-mcp"}}}
```

Tool: lazy by default, called through the built-in `call_mcp_tool` (server `readdef`, tool `read`);
`"tools": {"read": {"eager": true}}` registers `mcp_readdef_read`. A server logs to stderr, never stdout.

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
When reading code, use the `mcp__readdef__read` tool to print a whole function or class by name instead of Read with line ranges; give all names you need in one call. For a definition whose name you know, use `names`, not Grep. A name may hold `*` and `?` patterns, as in `*Backchannel` or `test_*`. Ask for a name rather than a whole file or folder, which print everything in them.
To list where a name is called, give `calls`: one `path:line: name: text` line per call, naming the function around it, not the code around each.
To see a file's or folder's definitions before printing one, give `outline`: a `== path` line per file, then one line per definition with its line range (read it as FILE:A-B), without bodies; signatures for named files, names for folders, and `style` forces either. Outline the folders you need, not the root. Give `names` and `locations` you already know in the same call.
A file at a git revision is REF:path in `locations`, `paths` or `outline`, as in HEAD:src/a.py.
Use Grep to find where a word occurs. Give lines you already know as FILE:A-B in `locations`, in the same call as the names. Use Read for a file you are about to edit, an image or PDF, or a long file you need whole. Keep each call to a few definitions: its output counts against your context.
```

![Two agent sessions, each with its own readdef-mcp server; a main agent and two subagents share one; calls run side by side in two modes](assets/agents.svg)

Whether subagents share the session's server depends on the harness: Claude Code documents that a subagent without
its own `tools` list inherits the main agent's tools, MCP tools included; other harnesses differ.
