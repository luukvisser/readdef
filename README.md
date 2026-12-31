<p align="center">
  <img src="https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/logo.svg" width="120" alt="">
</p>

<h1 align="center">readdef</h1>

<p align="center">
  <strong>Don't read lines. Read definitions.</strong><br>
  Print whole functions, classes and Markdown sections by name. Built for coding agents.<br>
  <strong>No index:</strong> nothing to build, store or keep up to date. It reads your files as they are on each call.
</p>

`readdef` is a command-line tool and MCP server that lets coding agents (Claude Code, Codex and others) read a whole function, class or Markdown section by name instead of guessing line ranges. It uses the syntax tree (ast-grep) for Python, TypeScript, JavaScript, Go, Rust, Java, Kotlin, C, C++, bash and Markdown. On lookup questions about one function it takes fewer tokens and tool calls; on whole tasks no saving in cost is shown ([Benchmarks](#benchmarks)).

<p align="center">
  <a href="https://github.com/luukvisser/readdef/actions/workflows/ci.yml"><img src="https://github.com/luukvisser/readdef/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/astral-sh/ruff"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json" alt="Ruff"></a>
  <a href="https://github.com/astral-sh/ty"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ty/main/assets/badge/v0.json" alt="ty"></a>
  <a href="https://pre-commit.com/"><img src="https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit" alt="pre-commit enabled"></a>
  <a href="https://github.com/luukvisser/readdef/blob/main/LICENSE"><img src="https://img.shields.io/badge/licence-BSD--3--Clause-blue" alt="Licence: BSD-3-Clause"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11 or newer">
  <img src="https://img.shields.io/badge/platforms-Linux-blue" alt="Tested on Linux">
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#mcp-server">MCP server</a> ·
  <a href="#tell-your-agent">Tell your agent</a> ·
  <a href="https://github.com/luukvisser/readdef/blob/main/docs/languages.md">Languages</a> ·
  <a href="#benchmarks">Benchmarks</a>
</p>

```console
$ readdef mean_ratio benchmarks/charts.py
== benchmarks/charts.py:331-334
331:def mean_ratio(sizes, tool, key):
332:    """The geometric mean over the languages of the tool's bytes divided by readdef's."""
333:    ratios = [data["tools"][tool][key] / data["tools"]["readdef"][key] for data in sizes.values()]
334:    return math.exp(sum(map(math.log, ratios)) / len(ratios))
```

## Why

Code has structure: functions, classes, sections, each with a clear start and end. The way an LLM usually looks for the part it needs ignores that. It searches for a word, then reads 20 or 50 lines from some line number.

That range is a guess. Too short, and part of the function is missing. Too long, and the model pays for lines it didn't need. Either way it has to read through them, and a wrong guess means another call. Every call is another model turn, which costs time, energy and money.

Yet we have very capable parsers that know exactly where every definition starts and ends. `readdef` puts that knowledge into the read itself: ask for a name, and get the whole definition, with its docstring or the comment above it and line numbers to edit by. It does this across ten programming languages and Markdown, for the searches and reads an agent typically makes.

## Benchmarks

Every figure below comes from the author's runs on an Intel N150 (4 cores, 15 GiB); the raw data is not published. The full tables, method and per-language breakdowns are in [benchmarks/README.md](https://github.com/luukvisser/readdef/blob/main/benchmarks/README.md), which also says how to redo the runs.

![The tool calls of Claude Haiku's median run without and with readdef for a question that needs three definitions in three files of redis](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/trace-several-definitions.svg)

One question that needs three functions of [redis](https://github.com/redis/redis), traced step by step without and with readdef's MCP server; each side shows its median run by cost, not its best. Of the [three traced questions](https://github.com/luukvisser/readdef/blob/main/benchmarks/README.md#trace-view), this one gains most; one about an error message cost 17 % more with readdef.

### One function: the text an agent reads

![Text an agent reads to get one whole function, per tool, relative to readdef](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/size.svg)

925 functions over ten languages; bytes relative to readdef, geometric mean over the languages:

| Tool | Bytes relative to readdef | Definitions printed whole |
|---|--:|--:|
| cona | 0.97× | 92.5 % |
| readdef | 1.00× | 99.9 % |
| Serena | 1.14× | 83.6 % |
| ast-outline | 1.23× | 76.2 % |
| octocode (7 languages) | 1.28× | 97.3 % |
| probe | 1.59× | 90.1 % |
| `rg` and a file read | 1.70× | simulated |
| tilth | 2.22× | 90.8 % |
| pitlane (8 languages) | 3.57× | 84.4 % |
| `rg`, then `sed -n` blocks of 160 lines | 4.64× | simulated |
| The whole file | 41.12× | simulated |

Caveat: cona prints less than `readdef` and leaves more definitions incomplete. `readdef` is not the smallest in every language either — ast-outline and probe print less for JavaScript, ast-outline slightly less for Go and Python, and Serena less for JavaScript, bash, C and Java.

### One function by name: found on the first call

500 functions in C, Java, JavaScript, Rust and TypeScript, the languages all eight tools handle, asked for the code only. A lookup's cost is per 1,000 lookups at Claude Sonnet 5.6 prices, with 100k of context and 20 later turns. A session's tool definitions and instructions are not in it: the last column gives them, per 1,000 sessions of 20 turns. Measured with an earlier build of readdef ([how](https://github.com/luukvisser/readdef/blob/main/benchmarks/README.md#comparison-table)).

| Tool | Named file: first call · calls · cost | Folder | Whole project | Once per session: tokens · cost |
|---|--:|--:|--:|--:|
| readdef | 100 % · 1.02 · $11.78 | 93 % · 1.11 · $14.03 | 85 % · 1.22 · $15.51 | 285 · $1.30 |
| Serena | 99 % · 1.02 · $11.87 | 95 % · 1.14 · $15.49 | 89 % · 1.26 · $17.21 | 6,330 · $28.50 |
| cona | 97 % · 1.05 · $12.02 | 91 % · 1.20 · $15.11 | 83 % · 1.35 · $16.91 | 3,742 · $16.80 |
| probe | 94 % · 1.14 · $13.23 | 85 % · 1.33 · $17.52 | 73 % · 1.56 · $20.32 | 0 · $0 |
| tilth | 87 % · 1.22 · $16.05 | 72 % · 1.47 · $20.86 | 68 % · 1.54 · $22.60 | 2,912 · $13.10 |
| ast-outline | 76 % · 1.33 · $15.06 | 42 % · 1.68 · $19.37 | 36 % · 1.77 · $20.90 | 1,588 · $7.10 |
| pitlane | 87 % · 2.43 · $29.89 | 72 % · 3.04 · $38.28 | 68 % · 3.18 · $40.07 | 5,078 · $22.90 |
| octocode | 97 % · 2.05 · $23.33 | 94 % · 2.85 · $36.44 | 52 % · 3.58 · $48.76 | 6,906 · $31.10 |
| Grep, then Read a window (no tool) | 1 % · 2.58 · $31.55 | 1 % · 2.58 · $32.55 | 1 % · 2.60 · $33.78 | 0 · $0 |

readdef is counted here as a command with its instructions in `AGENTS.md`; its MCP server, as published now, takes about 660 tokens a session. probe is counted with no instructions.

### Several names in one request

![Text returned and tool calls for 2 to 10 functions in one request, per tool relative to readdef](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/multi.svg)

Bytes with those of the calls, relative to readdef; readdef asks for all names in one call:

| Request | readdef | cona | ast-outline | probe | octocode | Serena | tilth | pitlane | `rg` + read |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| 2 in one file | 1.00× | 0.98× | 1.22× | 1.44× | 1.28× | 1.29× | 2.85× | 3.75× | 1.46× |
| 10 in one file | 1.00× | 1.04× | 1.14× | 1.26× | 1.13× | 1.28× | 2.69× | 3.79× | 1.21× |
| 10 in 10 files | 1.00× | 1.00× | 1.44× | 1.37× | 1.37× | 1.40× | 2.72× | 3.91× | 3.17× |

Caveat: these are means over the languages; for some languages another tool returns less than `readdef`, also for 10 names in 10 files. So does `rg` + read, but only for some requests within one file.

### Speed

![Time of one lookup per tool, in a named file and in a whole project](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/speed.svg)

Median of one lookup, geometric mean over the ten languages (Serena: nine, pitlane: eight, octocode: seven), on an Intel N150, measured on an earlier build of 0.1.0. cona, pitlane and octocode were timed in a later run on the same machine, in which readdef took 66 ms and 195 ms. In this table and the next, `(MCP, stay-alive)` is the MCP server as it runs by default, and `(MCP)` the one with `READDEF_STAY_ALIVE=0`, a process per call:

| Tool | In a named file | In a whole project |
|---|--:|--:|
| `rg` (matching lines only, no definition) | 2 ms | 19 ms |
| pitlane | 3 ms | 3 ms |
| cona | 6 ms | 6 ms |
| readdef (MCP, stay-alive) | 24 ms | 120 ms |
| probe | 50 ms | 127 ms |
| readdef | 59 ms | 163 ms |
| readdef (MCP) | 62 ms | 165 ms |
| octocode | 83 ms | 114 ms |
| tilth | 158 ms | 308 ms |
| Serena, running | 10 ms | 498 ms |
| ast-outline | 124 ms | 633 ms |

Caveat: cona and pitlane are far faster: they answer from an index, built once per project in about 3 s and 5 s. `rg` is faster too — it prints lines, not definitions — and so are probe and a running Serena in a named file, and octocode in a whole project; a step of an agent's model takes seconds, so these differences hardly show in a task.

Serena keeps state: a running language server with its index of your project, which it updates as files change. It is timed here already running; once per session it also takes 8.4 s to start and at least 24.9 s for its first lookup in a whole project. readdef needs no index and reads the files on each call.

![Total time of all lookups in a project per tool, with edits in between](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/speed-total.svg)

### Memory

Peak memory of one lookup above the measuring harness, in MiB, median over the languages:

| Tool | In a named file | In a whole project | Idle server | Building the index |
|---|--:|--:|--:|--:|
| cona | 2 | 2 | 0 | 25 |
| probe | 12 | 13 | - | - |
| ast-outline | 14 | 26 | - | - |
| tilth | 19 | 22 | 16 | - |
| readdef | 36 | 41 | 9 (MCP), 40 (stay-alive) | - |
| octocode | 47 | 78 | 27 | - |
| pitlane | 112 | 95 | 66 | 224 |
| Serena | 402 | 472 | 369 | 1,222 |

cona uses the least memory. pitlane covers eight languages here, Serena nine and octocode seven.

### Whole tasks

![Change on whole tasks with readdef's MCP server, in cost, model turns and tool calls, per task set and model](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/tasks.svg)

**No saving in cost is shown on whole tasks.** Questions about code in public repositories, each run without and with readdef's MCP server (which keeps the usual read, search and shell tools). With divided by without, 95 % interval:

| Tasks, model, runs per task and side | Cost | Model turns | Tool calls | Right, without → with |
|---|--:|--:|--:|--:|
| 54 tasks, Haiku 5.5, 3 | 1.03× [0.95, 1.12] | 0.95× [0.89, 1.01] | 0.82× [0.73, 0.92] | 157 → 157 of 162 |
| 54 tasks, Sonnet 5.6, 1 of 2 planned | 1.10× [0.96, 1.28] | 0.92× [0.85, 1.00] | 0.72× [0.63, 0.82] | 54 → 54 of 54 |
| 12 harder tasks, Haiku 5.5, 3 | 1.04× [0.81, 1.30] | 1.08× [0.88, 1.31] | 1.12× [0.87, 1.41] | 31 → 34 of 36 |
| 12 harder tasks, Sonnet 5.6, 2 | 0.89× [0.78, 1.02] | 0.91× [0.82, 1.02] | 0.85× [0.66, 1.12] | 24 → 24 of 24 |

Caveat: the 54 differ among themselves — on 30 of them cost was 0.95× [0.85, 1.05] with Haiku and 0.93× [0.81, 1.05] with Sonnet, on the 24 about aiohttp, caddy, hono, axum, jsoup and libuv 1.15× [1.03, 1.27] and 1.36× [1.06, 1.81], so higher with readdef. Sonnet's run of the 54 was stopped after the first of its 2 planned rounds, and its tool-call ratio there rests on 52 tasks: in the other two it made no call without readdef. The maintainers chose the tasks and revised their checks after the runs.

### Lookup questions to a small model

![Change in cost and tool calls of Claude Haiku's lookup questions with readdef](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/queries.svg)

Questions that look one thing up in 3 Python modules and their folders, not whole tasks: 24 about one function each, and 6 that ask for every call of a function. Claude Haiku 5.5, 3 runs per question and side; divided by the runs without readdef:

| Runs | Cost | Tool calls | Right answers, with / without |
|---|--:|--:|--:|
| The command, 24 questions | 0.76× [0.61, 0.91] | 0.68× [0.59, 0.80] | 72 of 72 / 71 of 72 |
| The MCP server, 24 | 0.67× [0.54, 0.79] | 0.59× [0.50, 0.71] | 69 of 72 / 71 of 72 |
| Only the MCP tool, 24 | 0.57× [0.46, 0.67] | 0.62× [0.52, 0.73] | 72 of 72 / 71 of 72 |
| The command, 6 call-site questions | 1.01× [0.84, 1.19] | 0.78× [0.60, 1.00] | 15 of 18 / 16 of 18 |
| The MCP server, 6 call-site questions | 1.01× [0.80, 1.31] | 0.73× [0.46, 1.19] | 18 of 18 / 16 of 18 |

Caveat: the 24 are small, single-file questions chosen so that one definition holds the answer; on lists of calls readdef was not cheaper. Earlier runs, with earlier builds, gave a cost on the 24 of 0.65× to 0.92× for the command, 0.51× to 0.75× for the MCP server and 0.39× to 0.74× with only its tool.

### How it was measured

- **Repos:** public repositories at pinned commits ([repos.toml](https://github.com/luukvisser/readdef/blob/main/benchmarks/repos.toml), [tasks.json](https://github.com/luukvisser/readdef/blob/main/benchmarks/tasks.json), [tasks-harder.json](https://github.com/luukvisser/readdef/blob/main/benchmarks/tasks-harder.json)); the lookup questions use Home Assistant.
- **Functions:** up to 100 per language drawn with a fixed seed — 925 for size, 8 per language for speed; 10 requests per language and group size for several names.
- **Models:** Claude Haiku 5.5 and Claude Sonnet 5.6 in Claude Code headless; the shell commands of a whole task run, in all but the earliest runs, in a sandbox without network or login.
- **Builds:** all cost figures were measured before the MCP tool's description was shortened, the server got its instructions and the answer for a name that is not found changed; since then the first request was measured about 410 tokens smaller, apart from these results. The speed figures are from an earlier build.
- **Machine:** Intel N150, 4 cores, 15 GiB.
- **Raw data:** not published; the figures are from the author's runs. [How to redo them](https://github.com/luukvisser/readdef/blob/main/benchmarks/README.md#repeat-it): a run writes its own results folder and charts.

## How it works

![An agent calls readdef from its shell or through the optional MCP server; readdef prints whole definitions](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/architecture.svg)

## Install

It needs Python 3.11 or newer and [ripgrep](https://github.com/BurntSushi/ripgrep) (`rg`) on `PATH`, and is tested on Linux.
With a ripgrep older than 12, `.gitignore` files outside a git repository are not read.
With [uv](https://docs.astral.sh/uv/):

```sh
uv tool install git+https://github.com/luukvisser/readdef
```

This brings [ast-grep](https://github.com/ast-grep/ast-grep) along. Without an installer, copy the two files to a
folder on your `PATH`, with `ast-grep` installed; `env` must know `-S`:

```sh
cp src/readdef src/readdef_core.py ~/.local/bin/ && python3 -I -m compileall -q ~/.local/bin/readdef_core.py
```

## MCP server

The default way to use readdef is its MCP tool. `readdef-mcp`, installed with readdef, is an MCP server with one tool,
`read`, that runs readdef. In Claude Code, register it under the name `readdef`, so that the tool is
`mcp__readdef__read`, and give the agent the lines that say how to use it:

```sh
claude mcp add --scope user readdef -- readdef-mcp
readdef-mcp --agents >> AGENTS.md   # or CLAUDE.md
```

`--scope user` is for all your projects; without it, the server is added for the current project only. On Claude
Haiku's lookup questions it cost less than the command (33 % against 24 % cheaper than reading without readdef; on
whole tasks no saving is shown), and it answers faster (24 ms against 59 ms in a named file, on an earlier build).
Set-up for other agents:
[docs/agents.md](https://github.com/luukvisser/readdef/blob/main/docs/agents.md#optional-an-mcp-tool-instead-of-the-command).

## Tell your agent

Without the MCP server, the agent calls the command in its shell. Give it these lines instead, not both:

```sh
readdef --agents >> AGENTS.md   # or CLAUDE.md
```

They say when to use which form. Other agents and subagents:
[docs/agents.md](https://github.com/luukvisser/readdef/blob/main/docs/agents.md).

![Two agent sessions, each with its own readdef-mcp server; calls run side by side in two modes](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/agents.svg)

## Use

| To read | Call |
|---|---|
| A function or class | `readdef parse_args` |
| A method | `readdef Config.load` |
| Several at once | `readdef parse_args Config.load src/` |
| The functions around a text | `readdef -e TODO src/` |
| What stands around a line | `readdef app.py:42` |
| A Markdown section | `readdef "## Setup" README.md` |
| The calls of a name (experimental) | `readdef --callers parse_args src/` |

Every form, limit and exit code: [Reference](https://github.com/luukvisser/readdef/blob/main/docs/reference.md).

## Languages

Python, TypeScript, JavaScript, Go, Rust, Java, Kotlin, C, C++, bash and Markdown.
What is found in each: [docs/languages.md](https://github.com/luukvisser/readdef/blob/main/docs/languages.md).

## When not to use it

- To follow a function that is also passed on or renamed: use `rg`. `--callers` finds calls by name only; it lists
  the other lines that have the name when there are 10 or fewer, and else counts them.
- To rename across a project: use a language server.
- For a long file you need whole, an image or a PDF: use Read.

## Similar tools

[ast-grep](https://github.com/ast-grep/ast-grep) finds code by its structure; `readdef` is built on it.

- [ast-outline](https://github.com/ast-outline/ast-outline): also outlines files and searches usages, in more languages.
- [probe](https://github.com/probelabs/probe): ranked search with boolean queries over a whole code base.
- [tilth](https://github.com/jahala/tilth): also lists callers and dependencies, and runs as an MCP server.
- [Serena](https://github.com/oraios/serena): an MCP server that finds, edits and refactors symbols through language
  servers.
- [symbex](https://github.com/simonw/symbex): Python only, with wildcards and filters such as undocumented functions.

## Development

[Contributing](https://github.com/luukvisser/readdef/blob/main/CONTRIBUTING.md) ·
[Security](https://github.com/luukvisser/readdef/blob/main/SECURITY.md) ·
[Changelog](https://github.com/luukvisser/readdef/blob/main/CHANGELOG.md)
