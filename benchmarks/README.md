# Benchmarks

The figures of the front page, and the scripts that measure them and more.

## Whole tasks, with and without readdef

Claude Haiku 5.5 did 56 tasks, 6 times without readdef and 6 times with it. A ratio is with divided by without:
`0.79×` means 21 % less. The brackets hold its 95 % interval.

| Tasks | Right, without → with | Turns | Tool calls | Cost |
|---|---|---|---|---|
| All 56 | 326 → 333 of 336 | 0.79× (0.76–0.83) | 0.71× (0.66–0.77) | 0.91× (0.85–0.98) |
| Held-out 28 | 168 → 168 of 168 | 0.79× (0.74–0.83) | 0.70× (0.63–0.77) | 0.88× (0.80–0.97) |
| Research 30 | 179 → 180 of 180 | 0.80× (0.76–0.85) | 0.68× (0.60–0.76) | 0.96× (0.86–1.06), no saving shown |
| Edit 26 | 147 → 153 of 156 | 0.78× (0.73–0.84) | 0.76× (0.70–0.82) | 0.86× (0.79–0.94) |

- **Run:** 2026-12-30, readdef at commit `648ef47`, Claude Haiku 5.5 (`claude-haiku-5-5`) in Claude Code 2.1.358,
  headless, with ast-grep 0.51.4.
- **Tasks:** 30 questions about code and 26 changes to it, 42 in Python and 14 in other languages, in copies of 14
  public repositories: arrow, black, bottle, cjson, click, cobra, commander, django, jinja, loguru, peewee, pytest,
  rich and tornado.
- **The two sides:** both have Read, Grep, Glob and a read-only shell, and for a change also Edit and Write. The side
  with readdef adds its MCP server and a `CLAUDE.md` of 5 lines written for this run.
- **Limits of a run:** 30 turns, 300 s and 0.10 USD, in a bubblewrap sandbox.
- **Right:** a question's final answer matches its regular expressions; after a change, the task's check passes.
- **Figures:** cost is what Claude Code logged, in USD. A ratio is the geometric mean over the tasks of each task's mean
  with divided by its mean without, the interval a bootstrap over the tasks. One run without readdef made no tool call
  and is left out of the tool-call ratio.

What this does not show:

- It is one model and small tasks. Another model, or a long session, may differ.
- The `CLAUDE.md` is not the text that `readdef-mcp --agents` prints.
- Half of the tasks were used while readdef was tuned. The held-out half was not. On the tuned half alone no saving in
  cost is shown (0.94×, 0.85–1.04).
- The tasks and their checks are the maintainer's own.
- The harness and these tasks are not in this repository, so no script here repeats this table.

The data behind the table is in `results/2026-12-30-0.1.0-bench3/`, which, like every results folder, is not published.
`python3 benchmarks/charts.py` draws the front page's chart from it, and the six traces of the
[examples](../docs/examples.md), which the front page shows small. Each trace is one run a side of one task: of the six
runs a side, the one in the middle by cost (the cheaper of the two middle ones). For five the task is, of the tasks of
its group whose run without readdef made the usual number of tool calls, the one whose cost ratio is nearest the group's
median. The sixth task is picked by hand for a large saving and is not typical.

## Compared with other tools

`python3 benchmarks/charts.py` draws the front page's other four pictures from the newest `size.json` with
`above.json`, `speed.json` with `read.json`, `edit.json` and `headline.json`. All were measured on development builds of
readdef 0.1.0, older than the code here. sem is in completeness and cost; its times
are not measured yet, and the two pictures of time say so.

| Picture | Measured | Results |
|---|---|---|
| Whole function by name | 2026-12-27: ast-outline, probe, tilth, Serena; 2026-12-29: readdef, cona, pitlane, octocode; 2027-01-01: sem | `results/2027-01-01-0.1.0-charts/size.json` |
| Time of one lookup | 2026-12-27: readdef, rg, ast-outline, probe, tilth, Serena; 2026-12-29: cona, pitlane, octocode | `results/2026-12-29-0.1.0-compare/speed.json` |
| The read of "rg, then a read" | 2026-12-31 | `results/2026-12-31-0.1.0-read/read.json` |
| Comment lines that agents read | 2026-12-30, the sessions without readdef | `results/2026-12-30-0.1.0-bench3/above.json` |
| All lookups, with edits | 2026-12-30; `rg`, then a read: worked out from the times of the two rows on one lookup | `results/2026-12-30-0.1.0-edit/edit.json`, `speed.json` and `read.json` as above |
| Cost of 1,000 lookups | 2026-12-29; 2027-01-01: sem | `results/2027-01-01-0.1.0-charts/headline.json` |

Versions: ast-outline 1.9.0, probe 0.6.0-rc356, tilth 0.17.0, Serena 2.1.0, octocode 20.4.0, pitlane 0.18.0, cona 0.1.19,
sem 0.30.1 and ast-grep 0.51.4. The run with edits recorded none; its container image was built from the pins in
[versions.toml](versions.toml). How function completeness and the time of one lookup are measured is under
[Text and time per lookup](#text-and-time-per-lookup), the cost under
[Comparison table and memory](#comparison-table-and-memory).

- "rg, then a read" in the two pictures of time: `speed.json` has the search only. The read is `sed -n` of the lines of
  each function, timed by `time_read.py`, beside the result, on the same files and sample as the search, on the host
  and not in the benchmark container, and added to the median search per language. The machine was not idle: rg's
  search timed in that run was 1.4 to 1.6 times as slow as in `speed.json`, so the read is likely too high. It is two
  tool calls, and the model turn between them is not counted.
- Comment lines that agents read: in the runs without readdef of the whole tasks above, `above_sessions.py`, beside the
  result, takes every function with comment or decorator lines above it whose first line a `Grep`, `Read` or `Bash`
  result showed, and counts which of those lines any result of that run showed. It is taken per run, so a function
  met in several runs counts in each. "Shown whole" is every line from the first to the last of the definition.
- Cost: the picture has the code only, 100,000 tokens of context, 20 later turns and 20 lookups a session. With the
  comments above and inside, readdef's lookups cost $15.74 per 1,000 in a whole project and the next tool's $20.69.
  octocode answers with an error in a whole project on the Java and Rust repositories, which counts as a miss.
- In the run of 29 December `rg` was 13 % (named file) and 23 % (whole project) slower than in that of 27 December.
  With every tool's time from the later run, each is on the same side of readdef, faster or slower, as in the picture.
- With edits: no script here takes these times. A tool's first lookup asks for a name that does not exist, and starting
  the readdef MCP server is not timed. `cona show` is the plain form; its index was built by `cona show --all`. pitlane
  was not timed in Go, Python and JavaScript, Serena not in Kotlin and JavaScript, and one Python lookup of Serena was
  cut off after 240 s. `rg`, then a read, was not run with edits: its line is N times its median search in a whole
  project and read.

## What the scripts measure

A script writes JSON to a folder of its own under `results/`, with the versions it ran in `versions.json`.

| Script | Measures | Task file |
|---|---|---|
| [run.py](run.py) | text returned and time of a lookup, per tool | [repos.toml](repos.toml) |
| [queries.py](queries.py) | Claude Haiku on lookup questions and on lists of calls | [queries.py](queries.py) |
| [traces.py](traces.py) | every tool call of runs on three questions about redis | [traces.py](traces.py) |
| [tasks.py](tasks.py) | whole tasks | [tasks.json](tasks.json), [tasks-harder.json](tasks-harder.json) |

### Text and time per lookup

- Up to 100 functions per language, drawn with a fixed seed from public repositories at pinned commits
  ([repos.toml](repos.toml)): TypeScript, JavaScript, Kotlin, Java, Rust, Go, bash, C, C++ and Python.
- Each tool gets the name and the file, and each name is also looked up in the whole project, by every tool but Serena.
  A definition is "complete" when every one of its lines is printed, for every definition of that name in the file. The
  comments, decorators and annotations that touch it are counted apart.
- A miss costs what it printed, plus a search and reads: `rg -n -A 20` on the definition, then blocks of 50, 100, 200
  and, doubling, more lines until the end of the function is in sight. This is simulated, and the simulation knows where
  the function ends; an agent has to judge that. [follow.py](follow.py) also counts a miss the better way an agent can
  take: the same tool again where its output leads.
- For comparison, `rg` with a file read, `sed -n` blocks of 45 or 160 lines and the whole file are simulated too.
- The pictures show `rg`, then a read, as a range. Text read: from `rg -A 20` and reads of 50, 100 and more lines to
  `rg` and `sed -n` blocks of 160 lines. Cost: from `Grep` and a `Read` of 80 lines at a time to `Grep` and a `Read`
  of the whole file. The times have one figure: the read timed is `sed -n` of exactly the function's lines, and no
  longer or repeated read was timed.
- Several names at once: 2, 3, 5 and 10 functions in one request, in one file or each in another, every tool in the best
  form it has ([multi.py](multi.py)).
- The functions of C and C++ are found by a brace matcher ([braces.py](braces.py)), the others by ast-grep, which
  readdef and other tools use: a definition that ast-grep misses is not sampled.
- Speed: 8 functions per language, 3 runs each after one warm-up run, the tools in turns, one CPU. readdef is also timed
  through its MCP server, up and warm, with a process per call (`READDEF_STAY_ALIVE=0`) and staying alive. What starting
  a server costs is not counted.
- The other tools are ast-outline, probe, tilth, Serena, octocode, pitlane, cona and sem, with their versions in
  [versions.toml](versions.toml) and their calls in [tools/adapters.py](tools/adapters.py).

Not every tool can be measured everywhere. A language that a tool cannot be measured on is left out of its figures, not
counted as a miss:

- Serena is a server with a language server per language, asked by `find_symbol`. It has no Kotlin here, gets Java
  projects without their `pom.xml` files, and C and C++ projects without a `compile_commands.json`. Its start and its
  first lookup are reported apart; a lookup is cut off after 240 s.
- octocode has no lookup by name for Kotlin, C++ and bash.
- pitlane is left out of Go, where a line of `.gitignore` leaves its index empty, and of Python, where its index of the
  sample project did not finish.
- cona skips files over 512 KB, and names a C++ method defined outside its class `Class::name`, which a lookup of the
  bare name does not match.
- sem is asked through its MCP server with mode `context`, which prints the code with callers and dependencies, at
  the default budget; it has no mode for the code alone. It does not find some C++ methods defined outside their
  class and some Go methods by bare name, and leaves out a macro on the line above a C function. Its installer of a
  skill (`npx @ataraxy-labs/sem-skill`) is optional and not counted in the cost of a session.

### Comparison table and memory

`run.py --headline` also writes `headline.md` ([headline.py](headline.py), [headline_report.py](headline_report.py)):
what one request for a function costs, with the same rules for every tool. It asks for the name in its file, its folder
and the project, counts the tool definitions and instructions that a session pays for once, cuts results where Claude
Code cuts them, and prices the bytes at Anthropic's list price. A token is taken as 4 bytes, and the context sizes and
turn counts are assumptions.

[resources.py](resources.py) measures the peak memory of a lookup, of an idle server and of building an index, and the
size of the index:

```sh
python3 benchmarks/resources.py LANGUAGE results/<folder>/LANGUAGE.headline.json results/<folder>/LANGUAGE.resources.json
```

Add `--time` for seconds, only on a machine that does nothing else. Then run `headline_report.py` again.

### Runs with a model

`queries.py`, `traces.py` and `tasks.py` run Claude Code headless in a bubblewrap sandbox: the system folders read-only,
an empty home with only the side's `CLAUDE.md` and the login, and a copy of the code. No settings, hooks, memory or MCP
server of the user reaches a run. The network is on, for the API. `queries.py` stops on a machine with managed settings
(`/etc/claude-code`).

The right answers of the lookup and call-site questions come from Python's `ast`, not from any tool. A task of
`tasks.py` is right when the final answer matches its regular expressions. The maintainers chose the questions and wrote
the checks.

## Repeat it

| Figures | Command | Rough duration and cost (estimates) | Needs |
|---|---|---|---|
| Text and time per lookup | `python3 benchmarks/run.py` | about 5 h on an Intel N150; no cost | A |
| Speed of readdef only | `python3 benchmarks/run.py --speed-readdef results/<folder>` | minutes; no cost | A |
| Only some tools | `python3 benchmarks/run.py --tool readdef --tool cona` | by the tools named; no cost | A |
| Several names only | `python3 benchmarks/run.py --multi-only` | about 3 h on an Intel N150; no cost | A |
| Lookup questions | `python3 benchmarks/queries.py --arm near --arm mcp --arm forced --arm callers` | about 30 minutes; about 0.6 USD | B |
| Traces | `python3 benchmarks/traces.py` | about 5 minutes; about 0.07 USD | B |
| Whole tasks, 54 | `python3 benchmarks/tasks.py` | about 50 minutes; about 13 USD | B |
| Whole tasks, 12 harder | `python3 benchmarks/tasks.py --tasks benchmarks/tasks-harder.json` | about 20 minutes; about 4.5 USD | B |

- A: Linux on x86-64, Python 3.11, git, Docker, network and a few GB of disk.
- B: Linux, Python 3.11, git, bubblewrap, `rg`, `ast-grep`, Claude Code signed in (or `ANTHROPIC_API_KEY`) and network.
  It spends tokens of your account.

`--speed-readdef` keeps the other tools' speed figures of an earlier folder of your own. `--tool` takes the other tools'
figures from the latest results folder that has them, or from `--carry FOLDER`, and refuses when the sample differs.
Speed figures are only carried between runs on the same machine and set-up.

The versions of the tools, of Claude Code and the model are set in [versions.toml](versions.toml). To try others, give
`run.py --set NAME=VERSION` (a downloaded archive also needs `--set NAME_sha256=...`) or
`queries.py --model ... --claude PROGRAM --ast-grep PROGRAM`, and `--readdef FOLDER` to either for another readdef. A
run with other versions gets a folder of its own and leaves the earlier one.
