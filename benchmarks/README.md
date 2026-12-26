# Benchmarks: what readdef saves, and where it does not

All figures here are from the author's runs on an Intel N150 (4 cores, 15 GiB). The raw data — the
`benchmarks/results/` folders — is not published; [Repeat it](#repeat-it) below says how to redo the runs, and a
run writes its own results folder and charts.

The 16-task comparison was measured with an earlier build of 0.1.0.

## Tasks with and without readdef

![Change per task with readdef in total time, cost and tool calls: over all 16 tasks, cost is 9 % lower and there are 20 % fewer tool calls; time shows no difference](../docs/assets/tasks.svg)

| | Without | With | Difference, with 95 % interval |
|---|--:|--:|---|
| Total time per task | 95.7 s | 94.7 s | 2.5 % less [7.0 % less to 1.8 % more]: no difference shown |
| Cost per task | 261,000 tokens | 241,000 tokens | **9 % less** [16 % to 2 % less] |
| Tool calls per task | 19.8 | 15.6 | **20 % less** [30 % to 9 % less] |
| Right facts and faults found | 94.5 % | 94.7 % | no difference shown |

readdef makes an agent cheaper, not faster and not more accurate. For one function, a search and a read cost 1.7
times the text readdef prints ([below](#text-read-for-one-function)), but a task is more than reading functions:
it was 9 % cheaper.

With readdef divided by without, below 1 is in its favour:

| Task | Time | Cost | Tool calls | Facts found, with and without |
|---|--:|--:|--:|--:|
| Expired set members stay (redis) | 1.06 | 0.84 | 0.93 | 100 %, 100 % |
| Wrong line numbers (ripgrep) | 0.93 | 0.77 | 0.65 | 98 %, 100 % |
| Callers of a condition function (webpack) | 0.77 | 0.75 | 0.41 | 100 %, 100 % |
| Effect of another start value (gson) | 1.04 | 0.86 | 0.69 | 100 %, 100 % |
| Users of the earliest expiry (redis) | 0.87 | 0.68 | 0.52 | 100 %, 100 % |
| Effect of an async method (advanced-camera-card) | 0.88 | 0.80 | 0.73 | 97 %, 100 % |
| Where a module leaves its chunk (webpack) | 1.03 | 1.04 | 1.09 | 100 %, 100 % |
| Slot migration fails (redis) | 1.03 | 0.90 | 0.98 | 100 %, 100 % |
| Planted faults (redis) | 1.03 | 1.02 | 0.83 | 75 %, 64 % |
| Planted faults (fzf) | 1.06 | 1.10 | 1.20 | 86 %, 92 % |
| Planted faults (gson) | 1.04 | 1.10 | 0.91 | 89 %, 86 % |
| Planted faults (webpack) | 1.02 | 0.95 | 0.72 | 75 %, 81 % |
| Guide against the code (ripgrep) | 0.91 | 0.85 | 0.80 | 100 %, 100 % |
| Help from the guides (advanced-camera-card) | 0.97 | 0.83 | 0.79 | 100 %, 97 % |
| Upgrade over many versions (fzf) | 0.91 | 0.93 | 0.81 | 100 %, 100 % |
| Work by agent instructions (agent scripts) | 1.11 | 1.24 | 1.15 | 94 %, 93 % |

### Method

- Claude Code, headless, with Claude Sonnet 5.6 at high effort. The side without readdef had the shell and the normal
  read and search tools; the side with it had the same and `readdef`, `ast-grep` and the lines of `readdef --agents`.
- 16 tasks: 8 questions about code, 4 searches for planted faults and 4 tasks on Markdown files, in redis, ripgrep,
  webpack, gson, fzf, advanced-camera-card and a repository of agent scripts.
- Each task ran 4 times with and 4 times without, both sides at the same moment: 128 runs.
- The key facts and faults of each task were fixed before the runs. Another agent scored the answers without knowing
  the side.
- The difference is the geometric mean of the ratios per task, the interval a bootstrap over the tasks. Cost is
  tokens weighed by price: input 1, cache write 1.25 or 2, cache read 0.1, output 5.

### Where it loses

- Cost was higher with readdef in three of the four searches for planted faults (2 to 10 %), in one code question
  (4 %) and in a task that needed whole documents (24 %), where there is nothing to skip.
- The answers with readdef held 2 wrong statements, those without none.
- A small check with Mistral 5 Flash in Mistral Vibe (4 of the tasks, once per side): every task took longer with
  readdef and none took fewer steps.

### Limits of this measurement

- One model at one effort.
- Most tasks were answered almost completely without readdef, so only the planted faults and the last task could
  show a gain in correctness.
- The tasks were chosen by the maintainers, in repositories that readdef was also measured on for size.
- In two runs of the fzf upgrade task, one on each side, the agent fetched a source file from the web.

The tasks and the scoring are not part of this repository: one task holds private text, the planted faults quote the
code of other projects and the answers were scored by hand. So these runs cannot be repeated from it.

## Simple questions to Claude Haiku

![Change in cost and tool calls of Claude Haiku's questions with readdef: on the 24 questions cost 35 % lower and tool calls 19 % fewer, with 71 of 72 right against 72 of 72 without; on lists of calls the command was not cheaper, the MCP server 12 % cheaper and only its tool 3 % cheaper](../docs/assets/queries.svg)

24 questions about one function each, in a task where readdef has something to do, and 6 that ask for
[every call of a function](#every-call-of-a-function). The 24 first. Divided by the runs without readdef, below 1 is in
its favour, with a 95 % interval:

| Runs | Cost | Tool calls | Right answers, with readdef | without |
|---|--:|--:|--:|--:|
| The command, all 24 questions | 0.65 [0.54, 0.76] | 0.81 [0.69, 0.95] | 71 of 72 | 72 of 72 |
| The command, name with a typo (12) | 0.64 [0.47, 0.84] | 1.04 [0.85, 1.28] | 36 of 36 | 36 of 36 |
| The command, exact name (12) | 0.65 [0.55, 0.77] | 0.63 [0.56, 0.71] | 35 of 36 | 36 of 36 |
| The MCP server, all 24 | 0.51 [0.42, 0.61] | 0.78 [0.64, 0.95] | 72 of 72 | 72 of 72 |
| The MCP server, typo | 0.55 [0.41, 0.71] | 1.06 [0.88, 1.26] | 36 of 36 | 36 of 36 |
| The MCP server, exact | 0.48 [0.38, 0.60] | 0.58 [0.45, 0.75] | 36 of 36 | 36 of 36 |
| The command with `--near` (experimental), typo | 0.61 [0.46, 0.80] | 0.79 [0.59, 1.02] | 36 of 36 | 36 of 36 |
| Only the MCP server's tool, all 24 | 0.39 [0.30, 0.48] | 0.63 [0.53, 0.77] | 72 of 72 | 72 of 72 |
| Only the MCP server's tool, typo | 0.45 [0.31, 0.63] | 0.94 [0.81, 1.10] | 36 of 36 | 36 of 36 |
| Only the MCP server's tool, exact | 0.33 [0.24, 0.43] | 0.43 [0.38, 0.48] | 36 of 36 | 36 of 36 |

- Output tokens: about the same with the command (1.07), more for the names with a typo (1.25), fewer with the MCP
  server (0.77) and with only its tool (0.68).
- "Only the MCP server's tool" is an agent with no `Read`, `Grep`, `Glob` or shell at all.
- No run timed out or failed. Denied calls: 4 with the command, all of them `readdef` calls, and 1 with the MCP
  server; none without readdef.
- `--near` prints the first near definition after a name that is not found. It is experimental.

### Only the runs that used readdef

A model that has readdef does not have to call it. These rows count, of the 24 questions, only the runs in which it did, against the runs
without readdef of the same questions. The subset is picked by the model's own choice, so it shows the potential and is
not a fair A/B.

| Runs | Used readdef | Cost | Tool calls | Right answers, with readdef | without |
|---|--:|--:|--:|--:|--:|
| The command | 68 of 72 (typo 35 of 36) | 0.60 [0.48, 0.73] | 0.76 [0.64, 0.91] | 67 of 68 | 72 of 72 |
| `--near`, typo | 36 of 36 | 0.61 [0.46, 0.80] | 0.79 [0.59, 1.02] | 36 of 36 | 36 of 36 |
| The MCP server | 72 of 72 | 0.51 [0.42, 0.61] | 0.78 [0.64, 0.95] | 72 of 72 | 72 of 72 |

The four runs that had the command and did not use it had their `readdef` call denied and finished with `Grep` or
`Read`; all four were right and cost 0.98 times their runs without readdef [0.65, 1.36].

Many runs called readdef and also searched. By whether readdef was the only tool called:

| Runs | Only readdef | Cost, calls | With other calls too | Cost, calls | Most common calls before the first readdef |
|---|--:|--:|--:|--:|---|
| The command | 43 | 0.54, 0.63 | 25 | 0.76, 0.98 | `rg` (16 times), `Glob` (5), `Grep` (3) |
| `--near`, typo | 21 | 0.58, 0.63 | 15 | 0.73, 1.05 | `rg` (12), `Glob` (2) |
| The MCP server | 42 | 0.48, 0.60 | 30 | 0.53, 1.10 | `Grep` (30), `Glob` (4) |

### Every call of a function

These 6 questions ask to list every call of a function in the `.py` files of a folder, one line per call: the file, the
line, the number of positional arguments and the names of the keyword arguments. An answer is right when its list holds
every call, nothing else, and each with the right arguments. **With the command, readdef did not make the model
cheaper here**; with the MCP server it did, and with nothing but its tool it cost 3 % less. Divided by the runs
without readdef:

| Runs | Cost | Tool calls | Right answers, with readdef | without | Calls found | Listed that are none | Wrong arguments |
|---|--:|--:|--:|--:|--:|--:|--:|
| The command | 1.04 [0.92, 1.17] | 0.88 [0.75, 0.99] | 17 of 18 | 17 of 18 | 141 of 141 | 0 | 3 |
| The MCP server | 0.88 [0.78, 0.99] | 0.79 [0.67, 0.92] | 17 of 18 | 17 of 18 | 141 of 141 | 0 | 3 |
| Only the MCP server's tool | 0.97 [0.76, 1.22] | 0.51 [0.37, 0.70] | 16 of 18 | 17 of 18 | 141 of 141 | 0 | 2 |
| The command, `--callers` named (experimental) | 1.09 [0.96, 1.26] | 0.90 [0.68, 1.10] | 15 of 18 | 17 of 18 | 140 of 141 | 0 | 4 |
| The command with `--near`, typo (3 questions) | 1.35 [1.07, 1.73] | 1.46 [0.90, 3.14] | 9 of 9 | 9 of 9 | 66 of 66 | 0 | 0 |

- Without readdef the runs found 141 of 141 calls, listed none that is none and got the arguments of 1 wrong.
- Every wrong run is on one of the two questions with the most calls (15 and 13).
- Only its tool: the cost was higher than without readdef on three of the six questions and lower on three.
- Only the 18 runs behind the "Only the MCP server's tool" row are from a newer build of readdef; every other row
  here comes from the older build.
- Denied calls happened on both sides: 2 with the command and 2 without.
- `--callers` named: the model called `readdef --callers` in 2 of the 18 runs (and `readdef` at all in 7), so this row
  says little about `--callers` itself.

### Questions and method

One question of each kind about each of 3 modules of Home Assistant (296, 639 and 1,945 lines; the Python sample of
[repos.toml](repos.toml)). Half of them name the function with one typo, and every question says it may be misspelled.
The right answers come from Python's `ast`, not from any tool.

The call-site questions are about the folders of these modules. A function asked for is defined once in the folder, has
3 to 15 calls in two files or more there, and neither its name nor the object of a call comes from an import from outside
the folder. Two of the folders have one such function each, the third gives four. Half have a typo.

| Kind | Example, shortened |
|---|---|
| Variables | How many distinct local variables does `async_setup_entry` assign? |
| First constant | What is the first constant in the body of `_paarse_event`? |
| Defaults | Which parameters of `async_delete_event` have a default value? |
| Returns | How many `return` statements does `_get_sattus` contain? |
| Calls | What does the body of `async_create_event` call? |
| Decorators | Which decorators does `async_updatee_event` have? |
| First raise | Which exception class does the first `raise` in `async_delete_event` raise? |
| Awaits | How many `await` expressions does `asyync_setup_entry` contain? |
| Call sites | List every call of something named `disconenct` in the `.py` files of the folder. |

- Claude Haiku 5.5 (`claude-haiku-5-5`) in Claude Code 2.1.358, headless, 3 runs per question and side. The sides
  without and with the command ran at the same moment; the others ran later the same day.
- Every side but the one with only the tool had the tools Read, Grep, Glob and Bash, with reading commands only. The
  side with the command also had `readdef` and `ast-grep` on `PATH` and the text of `readdef --agents` as its
  `CLAUDE.md`.
- `--near`: the same, and a script before `readdef` on `PATH` that adds `--near` to every call (not with `-e`, which
  rejects it).
- The MCP server: the tool `mcp__readdef__read` and the text of `readdef-mcp --agents`, and no `readdef` on the `PATH`
  of its shell.
- Only the tool: `mcp__readdef__read` and no other, which the first event of each run confirms. Its `CLAUDE.md` was
  the server's text without what points at `Read` and `Grep`:

  ```text
  When reading code, use the `mcp__readdef__read` tool to print a whole function or class by name; give all names you need in one call.
  Keep each call to a few definitions: its output counts against your context.
  ```

  The tool's own description, which names `Read`, `sed -n` and `rg`, was not changed.
- `--callers` named: the call-site questions only, with the readdef that has `--callers` (the other sides ran the one
  before it) and one line more than `readdef --agents` in its `CLAUDE.md`:

  ```text
    - To list the calls of a function: `readdef --callers NAME PATH`.
  ```

- Cost is tokens weighed by price: input 1, cache write 1.25 (5 minutes) or 2 (1 hour), cache read 0.1, output 5. The
  ratio is the geometric mean over the questions, the interval a bootstrap over them.
- Each run was in a bubblewrap sandbox: the system folders read-only, a private `/tmp` and process space, an empty
  home with only the side's `CLAUDE.md` and the login (which only Claude Code's permission rules keep the model
  from), and a read-only folder with the module alone (for call sites:
  with the `.py` files of its folder). No
  settings, hooks, memory or MCP server of the user reaches a run; the network is on, for the API. `queries.py` stops
  on a machine with managed settings (`/etc/claude-code`).
- Each run starts with its own first line, so it pays for writing its prompt to the API's cache, as a new session
  does. One uncounted run before them puts the system prompt into that cache.

The 24 are small, single-file questions, chosen so that one definition holds the answer: they show what readdef does
where it fits, not what it saves on a task.

## Text read for one function

![Text an agent reads to get one whole function, per tool, relative to readdef](../docs/assets/size.svg)

| Tool | Bytes relative to readdef | Complete | Bytes with the text above, relative | Printed with the text above |
|---|--:|--:|--:|--:|
| readdef | 1.00× | 99.9 % | 1.00× | 98.8 % |
| [Serena](#serena) | 1.14× | 83.6 % | 1.21× | 39.0 % |
| ast-outline | 1.23× | 76.2 % | 1.26× | 65.7 % |
| probe | 1.59× | 90.1 % | 1.71× | 6.4 % |
| `rg` and a file read | 1.70× | simulated | 1.79× | simulated |
| tilth | 2.22× | 90.8 % | 2.29× | 24.4 % |
| `rg`, then `sed -n` blocks of 45 lines | 2.04× | simulated | 2.12× | simulated |
| `rg`, then `sed -n` blocks of 160 lines | 4.64× | simulated | 4.70× | simulated |
| The whole file | 41.12× | simulated | 40.70× | simulated |

925 functions. The relative figures are geometric means over the languages, the percentages are over all functions.
Per language, bytes relative to readdef (function alone / with the text above):

| Language | Functions | ast-outline | probe | tilth | serena | rg + read |
|---|--:|--:|--:|--:|--:|--:|
| TypeScript | 100 | 1.20 / 1.20 | 1.40 / 1.46 | 2.76 / 2.82 | 1.13 / 1.20 | 1.78 / 1.84 |
| JavaScript | 100 | 0.73 / 0.74 | 0.71 / 0.81 | 1.41 / 1.50 | 0.73 / 0.83 | 1.08 / 1.18 |
| Kotlin | 99 | 1.40 / 1.42 | 18.76 / 18.76 | 2.28 / 2.39 | 1.53 / 1.67 | 1.53 / 1.67 |
| Java | 100 | 1.22 / 1.23 | 1.18 / 1.26 | 1.73 / 1.81 | 0.97 / 0.97 | 1.35 / 1.46 |
| Rust | 100 | 1.08 / 1.10 | 1.30 / 1.38 | 3.57 / 3.43 | 1.44 / 1.40 | 3.39 / 3.27 |
| Go | 100 | 0.95 / 0.95 | 1.13 / 1.19 | 2.28 / 2.33 | 1.10 / 1.15 | 1.74 / 1.79 |
| bash | 27 | 1.88 / 2.05 | 1.11 / 1.28 | 2.54 / 2.71 | 0.91 / 1.08 | 1.81 / 1.98 |
| C | 100 | 1.77 / 1.90 | 1.24 / 1.38 | 1.85 / 1.98 | 0.96 / 1.09 | 1.73 / 1.86 |
| C++ | 99 | 1.53 / 1.61 | 2.14 / 2.22 | 2.56 / 2.63 | 1.84 / 1.92 | 1.71 / 1.79 |
| Python | 100 | 0.99 / 0.99 | 1.10 / 1.16 | 1.92 / 1.92 | 1.19 / 1.19 | 1.57 / 1.63 |

- ast-outline does not support bash or C: there its figure is the cost of the miss and the read after it. Without
  those two languages it is at 1.11×.
- ast-outline and probe print less than readdef for JavaScript, and ast-outline slightly less for Go and Python. For
  JavaScript both find fewer functions whole (90 and 96 of 100, readdef 99).

"Complete" means every line of every definition of that name in the file is printed. The comments, decorators and annotations that touch a function
count too: they are reported as a second number, with the bytes it takes to have read them.
That second number suits readdef, which is built to print this text (up to 30 comment lines, a limit chosen on
these samples).

`rg -A 20` and a file read against readdef by the length of the function, the lines of the definitions looked up.
The functions of all languages count together:

| Function length, lines | Functions | `rg -A 20` bytes relative to readdef |
|---|--:|--:|
| 1-5 | 301 | 2.42× |
| 6-10 | 185 | 1.88× |
| 11-17 | 156 | 1.00× |
| 18-22 | 64 | 1.75× |
| 23-40 | 130 | 1.86× |
| 41-80 | 65 | 1.38× |
| >80 | 24 | 2.03× |

## Several names in one request

![Text returned and tool calls for 2 to 10 functions in one request, per tool relative to readdef](../docs/assets/multi.svg)

Requests for 2, 3, 5 and 10 functions at once, all in one file or each in another file of a project. In one file
readdef returned the least text. Spread over more files the others come closer, and with 10 files Serena returned a
little less (0.95): readdef looks for every name in every file it is given, so a name that several of them define, such
as `constructor`, is printed for each. readdef is not the smallest in every language: in JavaScript, probe and Serena
returned under half as much for 10 names in 10 files,
though that figure rests on 2 requests.

Each tool is asked in the best form its command line has:

| Tool | Form |
|---|---|
| readdef | one call with all names and all files |
| ast-outline | `ast-outline show FILE NAME...`, one call per file |
| probe | one call, `probe extract FILE#NAME...` |
| tilth | `tilth A,B --scope FILE --expand=N`, one call per file and at most 5 names, with the smallest N that prints all that any N does: its best case, as an agent cannot know N beforehand |
| tilth, 1/call | the same, one call per name |
| Serena | `find_symbol`, one call per name |
| `rg` and a file read | one `rg -A 20` with a pattern per name, then reads until each end is in sight (simulated, as [below](#method-of-size-and-speed)) |

A name whose definitions a tool did not print whole is then searched and read as in the last row, and those calls count.
The chart shows the text returned; here with the text of the calls added, as an agent writes them:

**Bytes with those of the calls, relative to readdef**

| Tool | 2 in one file | 3 in one file | 5 in one file | 10 in one file | 2 in 2 files | 3 in 3 files | 5 in 5 files | 10 in 10 files |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| readdef | 1.00× | 1.00× | 1.00× | 1.00× | 1.00× | 1.00× | 1.00× | 1.00× |
| ast-outline | 1.22× | 1.27× | 1.13× | 1.15× | 1.33× | 1.26× | 1.10× | 1.06× |
| probe | 1.44× | 1.50× | 1.24× | 1.26× | 1.33× | 1.25× | 1.18× | 1.01× |
| tilth | 2.85× | 3.16× | 2.92× | 2.70× | 2.18× | 2.13× | 1.93× | 2.01× |
| tilth, 1/call | 2.65× | 2.55× | 2.10× | 2.06× | 2.18× | 2.13× | 1.93× | 2.01× |
| serena | 1.29× | 1.36× | 1.18× | 1.29× | 1.29× | 1.23× | 1.19× | 1.04× |
| rg + read | 1.47× | 1.33× | 1.15× | 1.22× | 2.36× | 2.30× | 2.09× | 2.34× |

**Names printed whole without a further read**

| Tool | 2 in one file | 3 in one file | 5 in one file | 10 in one file | 2 in 2 files | 3 in 3 files | 5 in 5 files | 10 in 10 files |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| readdef | 99.5 % | 99.3 % | 99.6 % | 99.3 % | 99.5 % | 99.0 % | 98.2 % | 97.7 % |
| ast-outline | 72.5 % | 73.3 % | 73.4 % | 80.1 % | 73.5 % | 72.3 % | 72.8 % | 71.2 % |
| probe | 93.0 % | 96.0 % | 92.8 % | 93.9 % | 93.0 % | 91.7 % | 93.0 % | 92.6 % |
| tilth | 95.5 % | 96.0 % | 95.0 % | 93.8 % | 94.5 % | 92.0 % | 87.4 % | 88.7 % |
| tilth, 1/call | 95.0 % | 95.3 % | 95.0 % | 93.3 % | 94.5 % | 92.0 % | 87.4 % | 88.7 % |
| serena | 86.5 % | 84.7 % | 83.8 % | 84.7 % | 85.0 % | 85.0 % | 84.4 % | 83.7 % |
| rg + read | - | - | - | - | - | - | - | - |

**Time of one request, ms**

| Tool | 2 in one file | 3 in one file | 5 in one file | 10 in one file | 2 in 2 files | 3 in 3 files | 5 in 5 files | 10 in 10 files |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| readdef | 58 | 49 | 50 | 61 | 52 | 55 | 64 | 85 |
| ast-outline | 128 | 133 | 116 | 162 | 235 | 340 | 579 | 1176 |
| probe | 53 | 48 | 53 | 99 | 46 | 48 | 56 | 71 |
| tilth | 168 | 165 | 199 | 574 | 275 | 445 | 732 | 1527 |
| tilth, 1/call | 337 | 454 | 735 | 1754 | 274 | 443 | 730 | 1533 |
| serena | 11 | 16 | 29 | 65 | 11 | 17 | 29 | 62 |
| rg + read | - | - | - | - | - | - | - | - |

- A request is one group of names: 10 per language, size and place where the files hold so many, drawn with a fixed seed
  from the functions of the size benchmark. The time is that of the first 3, the fastest of 3 runs after a warm-up run.
- Figures are means over the languages, bytes and times geometric ones. Calls per request include the reads after a miss.
- What a call costs a model besides its text (the reasoning before it, the wrapping of the result) was not measured
  and is not counted.

## Speed

![Time of one lookup per tool, in a named file and in a whole project](../docs/assets/speed.svg)

| Tool | In a named file, median | In a whole project, median |
|---|--:|--:|
| readdef | 59 ms | 163 ms |
| readdef (MCP) | 62 ms | 165 ms |
| readdef (MCP, stay-alive) | 24 ms | 120 ms |
| ast-outline | 124 ms | 633 ms |
| probe | 50 ms | 127 ms |
| tilth | 158 ms | 308 ms |
| [Serena](#serena), running | 10 ms | 498 ms |
| `rg` (search only) | 2 ms | 19 ms |

Geometric means over the ten languages (Serena: over the nine it supports), on an Intel N150. No time for reading or
for the model is included. probe is faster than readdef, and in a named file so is a running Serena. A step of an agent's model takes seconds, so these
differences hardly show in a task.

`readdef (MCP)` and `readdef (MCP, stay-alive)` are timed through the MCP server, already up and warm: what starting
it costs is not counted. The default mode starts a process per call; stay-alive forks a worker from the warm server.

Serena's figures are those of a server that is already running. Once per session it also takes 8.4 s to start and
answer for the first time, and at least 24.9 s for its first lookup in a whole project (geometric means; 1.7 to 121 s
and 0.5 to more than 240 s by language). A timed lookup that Serena answers with an error stays in: its time counts
like any other. 3 of them were errors.

## Method of size and speed

- Up to 100 functions per language, drawn with a fixed seed from public repositories at pinned commits
  ([repos.toml](repos.toml)): TypeScript, JavaScript, Kotlin, Java, Rust, Go, bash, C, C++ and Python.
- Each tool gets the name and the file. A miss costs what it printed, plus the search and read of the `rg` row.
- That search and read are simulated: `rg -n -A 20` on the definition, then reads of 50, 100, 200 and, doubling, more
  lines from the first one not yet seen, until the end of the function is in sight. The simulation knows where the
  function ends, so it stops there; an agent has to judge that from what it has read.
- The other rows for [how agents read](#how-agents-read) are simulated on the same functions, the end known too.
- The functions of C and C++ are found by a brace matcher ([braces.py](braces.py)), the others by ast-grep, which
  readdef and ast-grep-based tools share: a definition that ast-grep misses is not sampled.
- Speed: 8 of the functions per language, 3 runs each after one warm-up run, the tools in turns, one CPU. `rg` prints
  lines, not definitions.
- readdef is also timed through its MCP server ([src/readdef_mcp.py](../src/readdef_mcp.py)), as `readdef (MCP)` (the
  default: a subprocess per call) and `readdef (MCP, stay-alive)` (`READDEF_STAY_ALIVE=1`: a worker forked from the
  warm server). The server is up and warm before the timing starts; what starting it costs is not counted. A lookup
  is one `tools/call` round trip for the same name and file or folder as the command's.
- The tools: [tools/Dockerfile](tools/Dockerfile). Their versions: [versions.toml](versions.toml), and in the
  `versions.json` of each results folder.

### How agents read

Agents were measured to read code files in other ways than `rg -A 20`. The counts are in
[habits.json](habits.json): the tool calls on code files in one machine's Claude Code session logs, 3,282 log files
with 135,634 tool calls. [habits.py](habits.py) counts the same in your own logs.

- `sed -n` blocks: `rg -n` on the definition, then blocks of 45 or of 160 lines from the line found, until the end
  of the function is in sight. 45 lines is the median of the counted blocks, 160 about their 90 % point.
- The whole file: one call, the file in full, although a harness cuts or pages a long one.
- `sed -n` and the whole file are counted as `sed` and `cat` print them, without line numbers. A read tool adds
  numbers, so these rows are on the low side.
- Counted: 16,881 `sed -n` calls and 729 blocks of a read tool, 7,262 reads of a whole file, 4,473 searches that
  print lines after a hit (their median is 15 lines), 19,945 searches that print only the matching lines, and 759
  `head` or `tail` calls.
- These are reading calls, not lookups of one function: how often a whole file was read to get one function is not
  known. The sessions counted include some where readdef was available, and earlier benchmark runs.

### Serena

[Serena](https://github.com/oraios/serena) 2.1.0 is a different kind of tool: not a command that reads code, but a
server that an agent keeps running and asks over MCP, with a language server for each language. It also finds
references and edits code, which nothing here measures.

- It is asked by `find_symbol`, the body included, for the same name and file, set up as by `serena setup claude-code`
  but with `find_symbol` offered as a tool of its own. Size counts the JSON it answers with. "Complete" is judged on
  the code inside, where a `,` or `;` behind a definition may be missing. Its tool descriptions and instructions,
  which an agent reads once per session, are not counted.
- Speed: one server per project, timed after the other tools, so that its indexing does not slow them. A lookup is
  timed once the server has answered it in the warm-up run. Its start up to the first answer and its first lookup in a
  whole project are not in that figure: they are reported on their own. Serena gives up a lookup after 240 s, its
  default; a first lookup that is cut off there counts as 240 s, and the chart then says "at least".
- No Kotlin: Serena's language server for it is JetBrains' kotlin-lsp, which is partly closed source. A Kotlin
  function costs the search and the read, as any other miss.
- Java: Serena gets a copy of the project without its `pom.xml` files: without network its language server cannot
  import the Maven project and then finds nothing.
- C and C++: the repositories are used as cloned, without a `compile_commands.json`, so clangd does not resolve all
  includes. Misses in C++ include methods defined outside their class (clangd leaves them out, or names them
  `Class::name`, which a lookup of the bare name, as every tool gets it, does not match) and definitions that come
  back without the macro in front of them.
- Its language servers: typescript-language-server 5.1.3 with TypeScript 5.9.3 (also JavaScript), Pyright 1.1.403,
  clangd 19.1.2 (C and C++), rust-analyzer and Rust 1.101.0, gopls 0.25.0 with Go 1.27.5, Eclipse JDT LS from
  vscode-java 1.54.0, and bash-language-server 5.6.0 with ShellCheck 0.10.0.
- Its usage reporting is off (`SERENA_USAGE_REPORTING=false` in the image). Its dashboard stays on its default,
  which is on. The containers that measure have no network.

## Repeat it

![Benchmarks: run.py and queries.py measure pinned code, charts.py draws the results folder](../docs/assets/benchmark-setup.svg)

| Figures | Command | Rough duration and cost | Needs |
|---|---|---|---|
| Size and speed: `size.svg`, `speed.svg`, their tables and the table by function length | `python3 benchmarks/run.py` | 2 to 3 h on an Intel N150, the several names not counted; no cost | A |
| Speed of readdef only (command and MCP), the other tools kept | `python3 benchmarks/run.py --speed-readdef results/<date>-<version>` (an earlier results folder of your own) | minutes; no cost | A |
| Several names: `multi.svg` and its tables | `python3 benchmarks/run.py --multi-only` (a full run includes it) | about 2 h 40 min on an Intel N150; no cost | A |
| Claude Haiku: `queries.svg` and its tables | `python3 benchmarks/queries.py --arm near --arm mcp --arm forced --arm callers` | about 30 minutes; about 0.6 USD by the CLI's own estimate | B |
| How agents read: `habits.json` | `python3 benchmarks/habits.py` | counts your own session logs, so it gives your figures | Python 3.11, `zstdcat` for compressed logs |
| The charts, from the results | `python3 benchmarks/charts.py [FOLDER]` | seconds | Python 3.11 |
| The 16 tasks: `tasks.svg` | none: see [above](#tasks-with-and-without-readdef) | | |

- A: Linux on x86-64, Python 3.11, git, Docker, network and a few GB of disk.
- B: Linux, Python 3.11, git, bubblewrap, `rg`, `ast-grep`, Claude Code signed in (or `ANTHROPIC_API_KEY`) and network.
  It spends tokens of your account.

The versions of the tools, of Claude Code and the model are set in [versions.toml](versions.toml). To try others, give
`run.py --set NAME=VERSION` (a downloaded archive also needs `--set NAME_sha256=...`) or
`queries.py --model ... --claude PROGRAM --ast-grep PROGRAM`, and `--readdef FOLDER` to either for another readdef.
A results folder records its versions. A run with other versions gets a folder of its own (another date, or `-2`, `-3`
and so on behind the name) and leaves the earlier one. `charts.py FOLDER` draws from the folder you name.
