<p align="center"><img src="https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/logo.svg" width="120" alt=""></p>

<h1 align="center">readdef</h1>

<p align="center"><strong>Don't read lines. Read definitions.</strong><br>
  <strong>No index:</strong> nothing to build or update.</p>

<p align="center"><a href="https://github.com/luukvisser/readdef/actions/workflows/ci.yml"><img src="https://github.com/luukvisser/readdef/actions/workflows/ci.yml/badge.svg" alt="CI"></a> <a href="https://github.com/luukvisser/readdef/blob/main/LICENSE"><img src="https://img.shields.io/badge/licence-BSD--3--Clause-blue" alt="Licence: BSD-3-Clause"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11 or newer"></p>

`readdef` prints whole functions, classes and Markdown sections by name, line or regex, so an agent does not have to
guess line ranges. CI tests it on Linux with Python 3.11 to 3.14; its macOS and Windows runs (3.11 and 3.14) report
without blocking.

## Benchmarks

<p align="center"><a href="https://github.com/luukvisser/readdef/blob/main/benchmarks/README.md"><img src="https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/benchmark.svg" width="900" alt="On 56 whole tasks, with readdef relative to Claude Code's own tools: cost 0.91×, model turns 0.79×, tool calls 0.71×; no cost saving shown on the research tasks (0.96×)."></a><br><sub>Claude Haiku 5.5, 2026-12-30 · <a href="https://github.com/luukvisser/readdef/blob/main/benchmarks/README.md">Method and numbers</a></sub></p>
<p align="center">
  <a href="https://github.com/luukvisser/readdef/blob/main/docs/examples.md#a-research-question"><img src="https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/trace-research.svg" width="32%" align="top" alt="Example, a research question: 2 tool calls without readdef, 1 with it."></a>
  <a href="https://github.com/luukvisser/readdef/blob/main/docs/examples.md#a-code-change"><img src="https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/trace-edit.svg" width="32%" align="top" alt="Example, a code change: 5 tool calls without readdef, 4 with it."></a>
  <a href="https://github.com/luukvisser/readdef/blob/main/docs/examples.md#one-definition"><img src="https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/trace-one.svg" width="32%" align="top" alt="Example, one definition: 6 tool calls without readdef, 5 with it."></a>
  <br>
  <a href="https://github.com/luukvisser/readdef/blob/main/docs/examples.md#several-at-once"><img src="https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/trace-several.svg" width="32%" align="top" alt="Example, several definitions at once: 5 tool calls without readdef, 4 with it."></a>
  <a href="https://github.com/luukvisser/readdef/blob/main/docs/examples.md#by-a-message"><img src="https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/trace-message.svg" width="32%" align="top" alt="Example, a search for a message: 5 tool calls without readdef, 4 with it."></a>
  <a href="https://github.com/luukvisser/readdef/blob/main/docs/examples.md#a-rare-large-saving"><img src="https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/trace-large.svg" width="32%" align="top" alt="Example picked by hand, a rare large saving and not typical: 10 tool calls without readdef, 4 with it, most of the difference in trying the change."></a>
  <br><sub>Six recorded runs, without and with readdef: click one for the full picture. The last is picked by hand and not typical.</sub></p>
<p align="center"><img src="https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/completeness.svg" width="900" alt="Getting one whole function by name: readdef prints every line of 99.9 % and the comment above of 98.8 %; the other tools run 76 to 97 % and 0 to 66 %. rg then a read, simulated, gets 100 % of the lines at 1.70 to 4.64 times the text; in recorded agent sessions without readdef all comment lines above a function were read for 43 % of the functions a search or read showed, and for 86 % of those shown whole. cona reads 0.97 times the text readdef does, and sem, whose answers carry callers and dependencies, 5.00 times."></p>
<p align="center"><img src="https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/speed.svg" width="900" alt="Time of one lookup in a whole project: pitlane 3 ms, cona 6 ms, rg 19 ms and rg, then a read 22 ms (two tool calls, without the model turn between them) are far faster than readdef (120 ms through its MCP server, 163 ms as a command), and octocode 114 ms is slightly faster; probe 127 ms is between the two, and tilth, Serena and ast-outline are slower. In a named file Serena is faster too. sem is not measured yet."></p>
<p align="center"><img src="https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/speed-total.svg" width="900" alt="Total time of all lookups in a project, with edits in between: rg, then a read, worked out rather than run with edits and counted without the model turn between its two calls, takes less than readdef at every number of lookups; against readdef through its MCP server cona takes less from 10 lookups and pitlane from 18. Serena takes the most. sem is not measured yet."></p>
<p align="center"><img src="https://raw.githubusercontent.com/luukvisser/readdef/main/docs/assets/cost.svg" width="900" alt="Cost of 1,000 lookups of one function in a whole project, with the tool definitions and instructions of the 50 sessions that make them: readdef $15.57, cona $17.75, Serena $18.64, probe $20.32, ast-outline $21.25, tilth $23.26, sem $25.95, rg, then a read (simulated) $33.78 to $64.99, pitlane $41.21, octocode $50.31. Serena finds more on the first call (89 % against 85 %), and in a named file another tool costs slightly less than readdef in some languages."><br><sub>Completeness, speed and cost: readdef 0.1.0 development builds, 27 December 2026 to 1 January 2027, with ast-outline 1.9.0, probe 0.6.0-rc356, tilth 0.17.0, Serena 2.1.0, octocode 20.4.0, pitlane 0.18.0, cona 0.1.19 and sem 0.30.1; sem's times are not measured yet · <a href="https://github.com/luukvisser/readdef/blob/main/benchmarks/README.md">Method and numbers</a></sub></p>

## Example

```console
$ readdef beside src/readdef_start.py
== src/readdef_start.py:17-24
17:def beside(name: str) -> str | None:
18:    """The program `name` that is beside the command or the interpreter, or None."""
19:    if os.name == "nt":
20:        name += ".exe"
21:    for folder in (os.path.dirname(os.path.realpath(sys.argv[0])), os.path.dirname(sys.executable)):
22:        if os.path.isfile(os.path.join(folder, name)):
23:            return os.path.join(folder, name)
24:    return None
```

## Why

An agent usually searches for a word and then reads some lines from a line number. That range is a guess: too short,
and part of the function is missing; too long, and the model reads lines it does not need. A parser knows where every
definition starts and ends, so `readdef` takes a name and prints the whole definition, with the comment above it and
line numbers to edit by.

## Install

It needs Python 3.11 or newer and [ripgrep](https://github.com/BurntSushi/ripgrep) (`rg`) on `PATH`; a ripgrep older
than 12 does not read `.gitignore` files outside a git repository. With [uv](https://docs.astral.sh/uv/), which brings
[ast-grep](https://github.com/ast-grep/ast-grep) along:

```sh
uv tool install git+https://github.com/luukvisser/readdef
```

Without an installer, have `ast-grep` installed and copy two files to a folder on your `PATH` (`env` must know `-S`):
`cp src/readdef src/readdef_core.py ~/.local/bin/ && python3 -I -m compileall -q ~/.local/bin/readdef_core.py`.

## Set up your agent

The MCP server is recommended. In Claude Code:

```sh
claude mcp add --scope user readdef -- readdef-mcp   # --scope user: for all your projects
readdef-mcp --agents >> AGENTS.md                     # or CLAUDE.md
```

The alternative is the command in the agent's shell: give the agent the lines of `readdef --agents` instead, not both.
Other agents and subagents: [Agents](https://github.com/luukvisser/readdef/blob/main/docs/agents.md).

## Use

| To read | Call |
|---|---|
| A function or class | `readdef parse_args` |
| A method, and several at once | `readdef parse_args Config.load src/` |
| The functions around a text | `readdef -e TODO src/` |
| What stands around a line | `readdef app.py:42` |
| A Markdown section | `readdef "## Setup" README.md` |
| The calls of a name (experimental) | `readdef --callers parse_args src/` |

Every form and exit code: [Reference](https://github.com/luukvisser/readdef/blob/main/docs/reference.md).
Languages: [Python, TypeScript, JavaScript, Go, Rust, Java, Kotlin, C, C++, bash and Markdown](https://github.com/luukvisser/readdef/blob/main/docs/languages.md).

## When not to use it

- To follow a function that is also passed on or renamed, use `rg`: `--callers` finds calls by name only.
- To rename across a project, use a language server.
- For a long file you need whole, an image or a PDF, use your agent's file reader.

## Similar tools

- [ast-grep](https://github.com/ast-grep/ast-grep): finds code by its structure; `readdef` is built on it.
- [ast-outline](https://github.com/ast-outline/ast-outline): outlines files and searches usages.
- [probe](https://github.com/probelabs/probe): ranked search with boolean queries.
- [tilth](https://github.com/jahala/tilth): reads code, and lists callers and dependencies.
- [Serena](https://github.com/oraios/serena): finds, edits and refactors symbols through language servers.
- [symbex](https://github.com/simonw/symbex): Python symbols, with wildcards and filters.
- [octocode](https://github.com/bgauryy/octocode): code research in local files, GitHub and npm, as a CLI or MCP server.
- [pitlane](https://github.com/eresende/pitlane-mcp): indexes a project once, then serves single symbols over MCP.
- [cona](https://github.com/ph1p/cona): indexes a project into a symbol tree, to read or edit one function or class.
- [sem](https://github.com/Ataraxy-Labs/sem): entity-level diff, blame and impact on a dependency graph, and context
  with callers, over MCP.

## More

[Reference](https://github.com/luukvisser/readdef/blob/main/docs/reference.md) · [Agents](https://github.com/luukvisser/readdef/blob/main/docs/agents.md) · [MCP server](https://github.com/luukvisser/readdef/blob/main/docs/mcp.md) · [Limits](https://github.com/luukvisser/readdef/blob/main/docs/limits.md) ·
[Benchmarks](https://github.com/luukvisser/readdef/blob/main/benchmarks/README.md) · [Security](https://github.com/luukvisser/readdef/blob/main/SECURITY.md) · [Contributing](https://github.com/luukvisser/readdef/blob/main/CONTRIBUTING.md) · [Changelog](https://github.com/luukvisser/readdef/blob/main/CHANGELOG.md)
