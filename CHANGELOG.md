# Changelog

## Unreleased

### Added

- GDScript, when `READDEF_GDSCRIPT` is the absolute path of a compiled tree-sitter grammar for it, which ast-grep does
  not bring: functions, `_init`, classes, `class_name`, enums, signals, constants and variables, in every form of call.
  A value that is no such path is bad use, with exit code 2.

### Changed

- Without that variable, a name that is not found in a folder is said to be in the `.gd` files that hold it, as for
  other languages that are not read.

## 0.1.0 (2026-12-28)

### Added

- `readdef NAME`: whole functions, methods, classes, types, constants and variables with line numbers, in Python,
  JavaScript, TypeScript, TSX, Go, Rust, Java, Kotlin, C, C++ and bash; Markdown sections by heading.
- `readdef 1.2.3 CHANGELOG.md`: a release of a Markdown changelog by its version (`1.2.3`, `v1.2.3`, `[1.2.3]`,
  `Unreleased`, `[Unreleased]`, with or without a date or link after it), its whole section with its `### Added`-style
  subsections inside it; `--outline` lists a release heading with its whole section's range.
- `readdef FILE:LINE` and `FILE:A-B`: the definition around a line, or a range of lines.
- `readdef -e PATTERN`: the functions around the hits.
- `readdef --outline FILE...` (experimental), and `outline` in the MCP tool: the definitions of each file with
  their line ranges and each signature on one line — the name with its parameters, a header over several lines
  joined, without the body, docstring, comments or decorators but for the Python ones that change the call
  (`@property`, `@staticmethod`, `@classmethod`); a string default keeps its `#` or `//`; in a Markdown file, the
  headings with their sections.
- `readdef --call-lines NAME...` (experimental), and `calls` in the MCP tool: one line per call of NAME, not the
  code around each, as `path:line: name: text` with the name of the innermost function or method around the call
  (a call in no function keeps the bare `path:line:text`); a NAME with no call, and a `-e` pattern with no hit,
  get the near defined names a name lookup suggests for it.
- `readdef --agents`: the lines that tell an agent when to use it.
- `readdef-mcp`, optional and registered nowhere by itself: an MCP server with one tool, `read`, that runs
  readdef. `readdef-mcp --agents` prints the lines for an agent that has the tool.
- `readdef-mcp` runs calls side by side: the server keeps reading requests while calls run, each call gets its own
  worker or subprocess, and each reply is one whole line with its own request id, so a slow call never delays
  another and a call's timeout, crash or output cap fails only that call. A cancel notification or a signal ends
  the calls in flight; at the end of stdin they finish and answer first — nothing is left running.
- `READDEF_STAY_ALIVE=1` on `readdef-mcp`: each call runs in a worker forked from the server, which keeps
  readdef_core imported, its lazy regexes compiled and its lazy imports preloaded, instead of starting the
  readdef command per call. Every server with it keeps its own warm parent.
  The worker behaves as the command does — same limit, environment and cleanup — and is ended with its children
  on a timeout; a crash ends only that call. Off by default; needs `os.fork` and no `READDEF_BIN`.
- A warning when a printed definition holds code the grammar could not parse (not in C or C++), and a hint that a
  name not found may be hidden by a syntax error in a file that holds it. The check rides along in searches of at
  most 2 MB and otherwise runs once over the files whose blocks are printed.
- In Python, that warning is not given for a node whose file the running Python compiles, or whose one logical
  line compiles alone: valid newer syntax the bundled grammar cannot read yet, such as 3.13 type-parameter
  defaults. An older running Python keeps the warning rather than hide a real error.
- A `NAME` with `*` or `?` is a pattern over definition names, as in `'test_*'`.
- `FILE A B` (two line numbers after an existing file) means `FILE:A-B`; a folder may come first (`src parse`); when
  all arguments are existing files readdef does not parse, all are printed whole.
- A `PATH` or the `FILE` of a `FILE:LINE` or of `--outline` may be a glob — `*`, `?`, `[...]`, `**` — in the
  command and in the MCP tool's `paths` and `locations`: the files it matches are read as if named, in sorted
  order, hidden files too and gitignored ones not, as in a folder search of the folder the pattern starts in. An
  existing file whose name holds glob characters wins over the glob, and a glob that matches no file gets one line
  `readdef: no file matches: GLOB`.
- A folder given where a file is expected is handled usefully instead of an error or an unrelated not-found line:
  without a name its files are printed whole (sorted, hidden ones too and gitignored ones not, held to the output
  cap like any output), with a name it is searched as before, as `FILE:LINE` it gets one line that says what to give
  instead, and a bare name that is not found and names an existing folder prints the folder's files when no path was
  given to scope the search. A folder that holds no files gets one line that says so.
- The errors for `calls` — the MCP tool's `calls` with `names`, `locations` or `pattern`, a `calls` value that is no
  bare name, and `readdef --callers`/`--call-lines` given a path instead of a NAME — show one valid example.
- The `--agents` texts, of the command and of the MCP server, ask for a name rather than a whole file or folder, in
  one sentence.
- Quiet spellings, not in the usage text: `--grep`, `--around`, `--containing` for `-e`; `--list`, `--signatures`
  for `--outline`; `--calls` for `--callers`; `--head N`, `--tail N`, `--last N`, `--from N` for `FILE:1-N`,
  `FILE:-N`, `FILE:N-`. The word right after `-e`, or after an alias of it, is always the text searched for.
- An option readdef does not know gets one line: the command without it when every argument left is a real name or
  path, else the valid forms, not the whole usage.
- At most one `tip: <command>` line after the answer, shell-quoted, when a better command exists: a misspelled
  name, a name that is also a file (when it can be read whole), a file printed whole while other places were
  given, `-e` with a bare defined name (the name over the files the blocks came from), a range cutting a
  definition or equal to one (the command that prints it alone: by name, with its container where needed, or its
  first line), a large code file printed whole that holds definitions, a quiet spelling used in a call that
  exits 0.
  `READDEF_HINTS=0` turns the tips off; no tip follows a bad-use line or a failed call, and none suggests a
  command that fails: a tip carries only paths the suggested command can search, and only the `-e` command for
  the text of a file's name may find no hit.
- `READDEF_RANGES=0` (experimental, for tests) refuses a range: it is not printed, and one line gives the better
  command, with exit code 2.
- A read that runs out of memory gets one line `readdef: cannot read FILE: Cannot allocate memory` and exit code
  2, never a traceback; the other files asked are still answered.

### Fixed

- In C and C++, a member with `= default` is found, also in a class whose declaration a macro breaks, and a pattern
  over names finds an operator whose captured name holds its whole declarator, and a conversion operator such as
  `operator bool()`, whose `operator_cast` declarator holds no name node.
- A word that is no identifier, matched across punctuation by the not-found hints or gathered from a pattern's
  captured names, no longer makes an invalid regex in the rules and fails the whole query with it.
