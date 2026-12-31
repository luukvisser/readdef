# MCP server

`readdef-mcp` serves readdef to an agent over stdin and stdout, as one tool, `read`. It is the recommended way to use
readdef with an agent; the shell command is the alternative. It is installed with readdef, and nothing registers it:
[agents.md](agents.md#mcp-server-recommended) says how to, and which lines to give the agent. The server runs readdef
without a shell, in the server's current folder. `readdef-mcp --version` prints the version, copyright and license.

Its `initialize` result has `instructions` of at most 250 characters, which say when to search for the tool: a client
that defers tools may show them at session start.

![Two agent sessions, each with its own readdef-mcp server; a main agent and two subagents share one; calls run side by side in two modes](assets/agents.svg)

Whether subagents share the session's server depends on the harness: Claude Code documents that a subagent without
its own `tools` list inherits the main agent's tools, MCP tools included; other harnesses differ.

## Arguments

| Argument | Value | What it does |
|---|---|---|
| `names` | names | the definitions, as `readdef NAME...`; a name may be a pattern (`*Backchannel`, `test_*`) or a `FILE:NAME` |
| `locations` | `FILE:LINE`, `FILE:A-B,C-D` or `FILE` | the definition around a line, lines, or whole files |
| `pattern` | a regex | the function around each hit, as `-e` |
| `calls` (experimental) | names | one line per call, as `--call-lines` |
| `outline` (experimental) | files, `FILE:A-B` ranges or folders | definitions without bodies, as `--outline` |
| `style` | `"names"`, `"signatures"` or `"code"` | see below |
| `paths` | files and folders | where to look |

Several arguments in one call give one result within one size limit.

- **`names` with `pattern`:** both are answered, the hits after a `--- pattern ---` line, searched in `locations` and
  `paths`.
- **`pattern` with `locations` and `paths`:** one call reads and searches: the `locations` are printed, then the hits in
  `paths` after that line. Without `paths`, and without `names`, the `locations` are searched, not printed. A block that
  was printed whole above is not repeated: its hits are lines.
- **`calls`:** the calls follow the definitions of `names` and `locations`, and the hits of `pattern`. A bare word is a
  name, also when a folder is called so (write it `./name`), and a path is taken as one of `paths`. A dotted name is
  taken as its last name. A pasted result line, `path:line: name: text`, gives its name, without narrowing the search.
  With `locations`, every location is printed, so only `paths` says where the calls are looked for.
- **`outline`:** with other arguments, their results come first and the outline follows a `--- outline ---` line. A
  `pattern` without `locations` or `paths` is searched in the outlined files. With `outline` alone, `paths` may only
  repeat its files or name folders that hold them.
- **`paths`:** ignored when there is nothing to look up there, as with `locations` alone.
- **`style`:** `"names"` or `"signatures"` forces the style of `outline`, which is then never switched, and makes
  `pattern` print one line per hit; with `"signatures"` no code follows them. `"signatures"` also prints each definition
  that `names` ask for as its signature, with those of the definitions inside it, under `== FILE`. What has no
  signature, and what `locations` ask for, prints as without it. `"code"` leaves out comment lines, as `--code`.

A name, location or path that starts with `-` is refused, as is a value that holds a NUL or a lone surrogate.

Some slips are put right where their meaning is plain:

- quotes around the value of `style`;
- `head_limit`, `limit` and `max_results` are ignored, and the result says so when something is left to read (any other
  unknown argument is refused, since it may be a misspelled `paths`);
- `FILE:1-0` for the whole `FILE`;
- a `locations` of one `FILE:/PATTERN/` alone is taken as `pattern` in `FILE`, and a `names` of one
  `CHANGELOG.md:1.2.3` alone as that release of that file;
- a relative `FILE` that is not there is found when it names one file below a folder of `paths`, or `paths` holds one
  file of that name. Not for a `FILE` with `..` in it, or one that reads as `REF:path`.

## Results

The result is what readdef prints, under the same [size limit](reference.md#size-of-one-call). Exit codes 0 and 1 are
results; exit 2 is a tool error, and so are a crash and a timeout. A tip names the tool's arguments, not a command:
`tip: read with {"locations": ["a.py:6"]}`.

## Running calls

The server stays alive: each call runs in a worker forked from it, which has readdef already loaded, so a call costs
what the search costs, without starting Python. [internals.md](internals.md#the-mcp-server) says when it starts the
`readdef` command for each call instead.

- Calls run side by side, and replies may arrive in any order. A call's timeout or crash fails only that call. A batch
  of requests is answered one by one, each with its own reply line.
- A cancel notification ends that call's processes without a reply. A signal ends every call in flight. At the end of
  stdin, the calls in flight finish and answer before the server exits.
- On Windows there is no `os.fork`, and calls run one at a time.

## Environment variables

Set these for the server or for the command; `READDEF_TIMEOUT_S`, `READDEF_STAY_ALIVE` and `READDEF_BIN` are read by
the server only.

| Variable | Value | What it does |
|---|---|---|
| `READDEF_MAX_CHARS` | a positive integer | the [size limit of one call](reference.md#size-of-one-call), 24,000 by default |
| `READDEF_HINTS` | `0` | turns the [tips](reference.md#tips-and-other-spellings) off |
| `READDEF_RANGES` | `0` | experimental, for tests: [refuses ranges](reference.md#messages-and-exit-codes) |
| `READDEF_TIMEOUT_S` | seconds, above 0 and at most 2,000,000 | the time one call may take, 60 by default |
| `READDEF_STAY_ALIVE` | `0` | starts the `readdef` command for each call instead of forking a worker |
| `READDEF_BIN` | a path | the `readdef` to run for each call |
