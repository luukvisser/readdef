<p align="center">
  <img src="https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/logo.svg" width="120" alt="">
</p>

<h1 align="center">readdef</h1>

<p align="center">
  <strong>Don't read lines. Read definitions.</strong><br>
  Print whole functions, classes and Markdown sections by name. Built for coding agents.<br>
  <strong>No index:</strong> nothing to build, store or keep up to date. It reads your files as they are on each call.
</p>

`readdef` is a command-line tool and MCP server that lets coding agents (Claude Code, Codex and others) read a whole function, class or Markdown section by name instead of guessing line ranges. It uses the syntax tree (ast-grep) for Python, TypeScript, JavaScript, Go, Rust, Java, Kotlin, C, C++, bash and Markdown, and saves tokens and model turns.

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
  <a href="#tell-your-agent">Tell your agent</a> ·
  <a href="#mcp-server">MCP server</a> ·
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

### One function: the text an agent reads

![Text an agent reads to get one whole function, per tool, relative to readdef](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/size.svg)

925 functions over ten languages; bytes relative to readdef, geometric mean over the languages:

| Tool | Bytes relative to readdef | Definitions printed whole |
|---|--:|--:|
| readdef | 1.00× | 99.9 % |
| Serena | 1.14× | 83.6 % |
| ast-outline | 1.23× | 76.2 % |
| probe | 1.59× | 90.1 % |
| `rg` and a file read | 1.70× | simulated |
| tilth | 2.22× | 90.8 % |
| `rg`, then `sed -n` blocks of 160 lines | 4.64× | simulated |
| The whole file | 41.12× | simulated |

Caveat: `readdef` is not the smallest in every language — ast-outline and probe print less for JavaScript, and ast-outline slightly less for Go and Python.

### Several names in one request

![Text returned and tool calls for 2 to 10 functions in one request, per tool relative to readdef](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/multi.svg)

Bytes with those of the calls, relative to readdef; readdef asks for all names in one call:

| Request | readdef | ast-outline | probe | Serena | tilth | `rg` + read |
|---|--:|--:|--:|--:|--:|--:|
| 2 in one file | 1.00× | 1.22× | 1.44× | 1.29× | 2.85× | 1.47× |
| 10 in one file | 1.00× | 1.15× | 1.26× | 1.29× | 2.70× | 1.22× |
| 10 in 10 files | 1.00× | 1.06× | 1.01× | 1.04× | 2.01× | 2.34× |

Caveat: spread over 10 files the gap to ast-outline, probe and Serena closes — readdef looks for every name in every file it is given, so a name several of them define is printed for each; with 10 files Serena returned a little less (0.95×, bytes without the calls).

### Speed

![Time of one lookup per tool, in a named file and in a whole project](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/speed.svg)

Median of one lookup, geometric mean over the ten languages, on an Intel N150:

| Tool | In a named file | In a whole project |
|---|--:|--:|
| `rg` (matching lines only, no definition) | 2 ms | 19 ms |
| readdef (MCP, stay-alive) | 24 ms | 120 ms |
| probe | 50 ms | 127 ms |
| readdef | 59 ms | 163 ms |
| readdef (MCP) | 62 ms | 165 ms |
| tilth | 158 ms | 308 ms |
| Serena, running | 10 ms | 498 ms |
| ast-outline | 124 ms | 633 ms |

Caveat: `rg` is faster — it prints lines, not definitions — and so are probe and a running Serena in a named file; a step of an agent's model takes seconds, so these differences hardly show in a task.

Serena keeps state: a running language server with its index of your project, which it updates as files change. It is timed here already running; once per session it also takes 8.4 s to start and at least 24.9 s for its first lookup in a whole project. readdef needs no index and reads the files on each call.

### Agent tasks, with and without readdef

![Change per task with readdef in total time, cost and tool calls: over all 16 tasks, cost is 9 % lower and there are 20 % fewer tool calls; time shows no difference](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/tasks.svg)

16 tasks, each run 4 times with and 4 times without (128 runs), Claude Sonnet 5.6 at high effort:

| | Without | With | Difference, with 95 % interval |
|---|--:|--:|--:|
| Total time per task | 95.7 s | 94.7 s | no difference shown |
| Cost per task | 261,000 tokens | 241,000 tokens | **9 % less** [16 % to 2 % less] |
| Tool calls per task | 19.8 | 15.6 | **20 % less** [30 % to 9 % less] |
| Right facts and faults found | 94.5 % | 94.7 % | no difference shown |

Caveat: measured with an earlier build of 0.1.0; cost was higher with readdef in three of the four planted-fault searches (2 to 10 %), in one code question (4 %) and in a task that needed whole documents (24 %), and the answers with readdef held 2 wrong statements, those without none.

### A small model on small questions

![Change in cost and tool calls of Claude Haiku's questions with readdef](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/queries.svg)

24 questions about one function each, Claude Haiku 5.5, 3 runs per question and side; divided by the runs without readdef:

| Runs | Cost | Tool calls | Right answers, with / without |
|---|--:|--:|--:|
| The command, all 24 | 0.65× [0.54, 0.76] | 0.81× [0.69, 0.95] | 71 of 72 / 72 of 72 |
| The MCP server, all 24 | 0.51× [0.42, 0.61] | 0.78× [0.64, 0.95] | 72 of 72 / 72 of 72 |
| Only the MCP tool, all 24 | 0.39× [0.30, 0.48] | 0.63× [0.53, 0.77] | 72 of 72 / 72 of 72 |
| The command, 6 call-site questions | 1.04× [0.92, 1.17] | 0.88× [0.75, 0.99] | 17 of 18 / 17 of 18 |

Caveat: on the 6 questions that ask for every call of a function the command was not cheaper (1.04×) and with only the MCP tool it cost 3 % less (0.97×); only those 18 runs are from a newer build of readdef than the other figures; the 24 are small, single-file questions chosen so that one definition holds the answer.

### How it was measured

- **Repos:** public repositories at pinned commits ([repos.toml](https://github.com/luukvisser/readdef/blob/main/benchmarks/repos.toml)); the Haiku questions use 3 modules of Home Assistant.
- **Functions:** up to 100 per language drawn with a fixed seed — 925 for size, 8 per language for speed; 10 requests per language and group size for several names.
- **Runs:** 128 for the 16 tasks (4 per side per task); 3 per question and side for the Haiku questions; speed is the fastest of 3 runs after a warm-up.
- **Models:** Claude Sonnet 5.6 at high effort (tasks), Claude Haiku 5.5 (questions), both in Claude Code headless.
- **Machine:** Intel N150, 4 cores, 15 GiB.
- **Raw data:** not published; the figures are from the author's runs. [How to redo them](https://github.com/luukvisser/readdef/blob/main/benchmarks/README.md#repeat-it): a run writes its own results folder and charts.

## How it works

![An agent calls readdef from its shell or through the optional MCP server; readdef prints whole definitions](https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/architecture.svg)

## Install

It needs Python 3.11 or newer and [ripgrep](https://github.com/BurntSushi/ripgrep) (`rg`) on `PATH`, and is tested on Linux.
With [uv](https://docs.astral.sh/uv/):

```sh
uv tool install git+https://github.com/luukvisser/readdef
```

This brings [ast-grep](https://github.com/ast-grep/ast-grep) along. Without an installer, copy the two files to a
folder on your `PATH`, with `ast-grep` installed; `env` must know `-S`:

```sh
cp src/readdef src/readdef_core.py ~/.local/bin/ && python3 -I -m compileall -q ~/.local/bin/readdef_core.py
```

## Tell your agent

```sh
readdef --agents >> AGENTS.md   # or CLAUDE.md
```

This adds a few lines that say when to use which form. Other agents and subagents:
[docs/agents.md](https://github.com/luukvisser/readdef/blob/main/docs/agents.md).

## MCP server

`readdef-mcp`, installed with readdef, is an MCP server with one tool, `read`, that runs readdef. In Claude Code,
register it under the name `readdef`, so that the tool is `mcp__readdef__read`:

```sh
claude mcp add --scope user readdef -- readdef-mcp
```

`--scope user` is for all your projects; without it, the server is added for the current project only. Then give the
agent the lines of `readdef-mcp --agents` instead of the ones above, not both. With Claude Haiku it cost less than the command (49 % against 35 % cheaper than
reading without readdef, 3 runs per question), and with `READDEF_STAY_ALIVE=1` it answers faster (24 ms against
59 ms in a named file). Set-up for other agents:
[docs/agents.md](https://github.com/luukvisser/readdef/blob/main/docs/agents.md#optional-an-mcp-tool-instead-of-the-command).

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

Python, TypeScript, JavaScript, Go, Rust, Java, Kotlin, C, C++, bash and Markdown. GDScript with a grammar that you
[compile yourself](https://github.com/luukvisser/readdef/blob/main/docs/languages.md#gdscript).
What is found in each: [docs/languages.md](https://github.com/luukvisser/readdef/blob/main/docs/languages.md).

## When not to use it

- To find every use of a function, also where it is passed on or renamed: use `rg`. `--callers` finds calls by name
  only.
- To rename across a project: use a language server.
- For a file of a few dozen lines: read the file.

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
