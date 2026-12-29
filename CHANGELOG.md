# Changelog

## 0.1.0 (2026-12-28)

### Added

- `readdef NAME`: whole functions, methods, classes, types, constants, variables and Rust modules with line
  numbers, in Python, JavaScript, TypeScript, TSX, Go, Rust, Java, Kotlin, C, C++ and bash; Markdown sections by heading.
- `readdef 1.2.3 CHANGELOG.md`: a release of a Markdown changelog by its version (`1.2.3`, `v1.2.3`, `[1.2.3]`,
  `Unreleased`, `[Unreleased]`, with or without a date or link after it), its whole section with its `### Added`-style
  subsections inside it; `--outline` lists a release heading with its whole section's range.
- `readdef FILE:LINE` and `FILE:A-B`: the definition around a line, or a range of lines. A line outside every
  definition prints the top-level statement around it — a multi-line import, a constant, a config table, `__all__`
  and so on — in Python, JavaScript, TypeScript, TSX, Go, Rust, Java, Kotlin, C, C++ and bash.
- `readdef -e PATTERN`: the functions around the hits. A hit outside every definition prints the top-level
  statement around it, as `FILE:LINE` does; several hits in one statement print it once.
- `readdef --outline FILE...` (experimental), and `outline` in the MCP tool: the definitions of each file with
  their line ranges, one line each, without the bodies, in one of two styles — signatures (the header: the name
  with its parameters, a header over several lines joined, without the body, docstring, comments or decorators
  but for the Python ones that change the call (`@property`, `@staticmethod`, `@classmethod`); a string default
  keeps its `#` or `//`) or names (the name alone); in a Markdown file, the headings with their sections, the
  same in both styles. A FILE may be a folder, named or matched by a glob, and outlines the files a folder
  search of it reads, in sorted order, skipping silently the types readdef does not cover and the files without
  definitions; a file named as such keeps its own place and style wherever it is given.
  Without a style flag readdef picks: signatures for a named file, names for a folder's files, and names
  throughout when the signatures would not fit the size limit, with one line saying so and how to get
  signatures. `--names` and `--signatures` force a style, in the command and as `style` in the MCP tool, and a
  forced style is never switched. Each file has one `== path` line, its definitions below it; a `FILE:A-B` lists
  the definitions that start or end in that range and those around it. Of named files, what does not fit the size
  limit is left out in whole blocks, with one line naming them and the command that prints them in the style
  shown. A folder or glob outline that does not fit names its files instead, one line per folder, without
  definitions, and counts by folder what still does not fit. In the MCP tool `outline` goes with `names` and
  `locations` in one call.
- `readdef --call-lines NAME...` (experimental), and `calls` in the MCP tool: one line per call of NAME, not the
  code around each, as `path:line: name: text` with the name of the innermost function or method around the call
  (a call in no function keeps the bare `path:line:text`); a NAME with no call, and a `-e` pattern with no hit,
  get the near defined names a name lookup suggests for it.
- `readdef --agents`: the lines that tell an agent when to use it.
- `readdef-mcp`, optional and registered nowhere by itself: an MCP server with one tool, `read`, that runs
  readdef. `readdef-mcp --agents` prints the lines for an agent that has the tool.
- The MCP tool reads one non-empty string given for `names`, `locations`, `calls`, `outline` or `paths` as a
  list of that one string (`{"calls": "cleverMerge"}`), not split on commas or spaces beyond what a list
  element gets; booleans, numbers, objects, empty strings and lists holding non-strings stay refused.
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
  order, hidden files too and gitignored ones not, as in a folder search of the folder the pattern starts in; for
  `--outline`, a folder it matches is outlined as a folder. An existing file whose name holds glob characters wins
  over the glob, and a glob that matches no file gets one line `readdef: no file matches: GLOB`.
- A folder given where a file is expected is handled usefully instead of an error or an unrelated not-found line:
  without a name its files are printed whole (sorted, hidden ones too and gitignored ones not, held to the output
  cap like any output), with a name it is searched as before, as `FILE:LINE` it gets one line that says what to give
  instead, and a bare name that is not found and names an existing folder prints the folder's files when no path was
  given to scope the search. A folder that holds no files gets one line that says so.
- A path that does not exist gets, when files with exactly its base name exist where readdef would search anyway
  (the working folder or the git repository it is in, never a home or root folder or one that holds the home
  folder, hidden files too and gitignored ones not, never out of that area through a link), one extra clause
  naming up to 3 of them and how many more there are: `readdef: no such file or directory: X; same name: Y
  (N more)`. Every form that reports a missing path gets it, and the MCP tool.
- The errors for `calls` — the MCP tool's `calls` with `names`, `locations` or `pattern`, a `calls` value that is no
  bare name, and `readdef --callers`/`--call-lines` given a path instead of a NAME — show one valid example.
- The `--agents` texts, of the command and of the MCP server, ask for a name rather than a whole file or folder, in
  one sentence.
- Quiet spellings, not in the usage text: `--grep`, `--around`, `--containing` for `-e`; `--list` for `--outline`;
  `--signatures` for `--outline` with signatures forced; `--calls` for `--callers`; `--head N`, `--tail N`,
  `--last N`, `--from N` for `FILE:1-N`,
  `FILE:-N`, `FILE:N-`. The word right after `-e`, or after an alias of it, is always the text searched for.
- `REF:path`, `REF:path:LINE`, `REF:path:A-B`: a file as it is at a git revision, where a file argument works
  today — as a `PATH`, the `FILE` of a `FILE:LINE` or range, in `--outline`, and in the MCP tool's `locations`,
  `paths` and `outline`. `REF:path` is relative to the repository root, `REF:./path` to the current folder, as in
  `git show`. An argument naming an existing file or folder keeps its current meaning. The blob is read with
  `git cat-file` (no textconv, filters or external programs; a partial clone does not fetch, replace objects are
  ignored), and a ref or path starting with `-` is refused. The output headers keep the `REF:path` form; the
  language comes from the suffix, and the same size limit and skipped-file-type rules apply as for a file on
  disk. One-line errors: unknown revision, path not in that revision, not a git repository, git not found.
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

- `--outline` lists module-level constants and variables too, one line each — in the signatures style their
  statement joined to one line, in the names style the name alone — within the size limit.
- A tip in an MCP reply names the tool's arguments, not a command line: `tip: read with {"locations": ["a.py:6"]}`.
- `readdef -e PATTERN --names` (MCP: `pattern` with `style` `"names"`) prints one line per hit — `path:line: name:
  text`, with the name of the definition around the hit — instead of the code around each hit, under the same size
  limit, whose last line says what was left out.
- The size limit is 24,000 characters; the block that crosses it is finished when the total stays within
  29,000, so a small overflow costs no second call. Outlines of a folder or glob stay within 24,000, and an
  env-set `READDEF_MAX_CHARS` is not passed from about 1,000 up; below that, the lines that say what is left out
  can pass it.
- A `FILE:LINE` far down a definition too large for the limit prints its head and the lines around the one asked.
- Go closures (`name := func ...`) and blocks that a Rust macro declares, such as `rgtest!(name, ...)`, are found
  by name and outlined.
- `Class.method` that `Class` does not define is printed from its parent class, with a line that says so
  (Python, JavaScript, TypeScript, Java, Kotlin, C++).
- The command exits 0 when it printed something useful, also when a name or file was not found.
- `--callers` and `--call-lines` say why a NAME has no call: where it is referenced without one, or defined.
- A name not found in the given paths says where it is defined outside them, also in a working folder that is no
  git repository.
- `-e` prints the hits in source files before those in docs and tests.
- `--callers`/`--call-lines` (MCP: `calls`) take a qualified name such as `Class.method`, matched by its last
  name, and names given before the flag are looked up as definitions in the same call (MCP: `names` with `calls`);
  a scoped search says when a called name has calls outside the given paths.
- The MCP tool description and the agents texts say that names take `*` and `?` patterns, as in `*Backchannel`
  or `test_*`.

### Fixed

- Source files are read, and the output is written, as UTF-8 with LF line ends, whatever the locale or the Windows
  code page: a character that the code page lacks, as in an error message of ast-grep, no longer ends the call in a
  traceback, and `é` in a UTF-8 file is no longer read as two characters.
- On Windows, ast-grep and ripgrep are no longer given `NUL`, which they cannot read; that broke a search of named
  files and every `-e` search.
- The MCP server with `READDEF_STAY_ALIVE=1` preloads `pwd` too, so that no forked call imports it.
- Every bad use of `--outline` — no FILE, a name, `-e`, `--near`, a `FILE:LINE`, both style flags, `--names`
  without `--outline` — gets one line instead of the whole usage, saying what to give instead and naming the MCP
  argument (in the command and in the MCP tool's `outline`): no FILE gets `readdef: --outline needs a file, e.g. readdef
  --outline a.py (MCP: "outline": ["a.py"])`; a name gets `readdef: --outline takes files, not the name NAME; for
  its definition use readdef NAME (MCP: give it in "names")`; `-e` gets `readdef: --outline does not go with -e;
  drop --outline: readdef -e PATTERN FILE (MCP: give it in "pattern")`; `--near` gets
  `readdef: --near does not go with --outline`; a `FILE:LINE` gets `readdef: --outline
  takes a file or FILE:A-B; for the definition around a line use readdef FILE:LINE (MCP: give it in
  "locations")`; both style flags get
  `readdef: choose one of --names and --signatures, not both (MCP: "style")`; `--names` without `--outline` gets
  `readdef: --names goes with --outline, e.g. readdef --outline --names a.py (MCP: "outline" with "style":
  "names")`.
- A folder outline skips silently the files readdef does not cover and the files without definitions, so they
  neither fail the call nor push the definitions of the other files out; a file whose name starts with `#` or
  `-` no longer crashes an outline or a whole-folder print, and is spelled `./name` so the output pastes back.
- In C and C++, a member with `= default` is found, also in a class whose declaration a macro breaks, and a pattern
  over names finds an operator whose captured name holds its whole declarator, and a conversion operator such as
  `operator bool()`, whose `operator_cast` declarator holds no name node.
- A word that is no identifier, matched across punctuation by the not-found hints or gathered from a pattern's
  captured names, no longer makes an invalid regex in the rules and fails the whole query with it.
- A folder named first no longer narrows the search silently: it is looked up as a name too, a real definition of
  its name wins, and when none is found it stays the path and one line says what was taken as a folder; a bare
  name that is a folder and is not found prints the folder's files whole, with one line saying so.
- Rust: `Class.method` is found in an `impl` with a lifetime, a where clause, `'_` or a const generic, and a `;`
  inside the `<>` of a const generic no longer cuts the header short; a C++ character literal no longer blanks a
  Rust lifetime.
- A pattern's `(?...)` groups and `[...]` classes no longer yield bogus not-found names from their flags or
  contents.
- A folder outline reports an unreadable subfolder (`readdef: not searched: PATH`, exit 2) instead of leaving it
  out silently; a folder a glob matched that holds no covered files is skipped silently.
- Wrong-path suggestions survive an unreadable folder, a file name that is not UTF-8, a deleted working folder
  and `HOME` unset or pointing elsewhere.
- Suggested commands and hints shell-quote their arguments, so a path with spaces or a leading `-` or `#` pastes
  back as it is.
- A `**` glob no longer hangs on a folder with symbolic links that point back into it.
- A path with control characters or bytes that are not UTF-8 is escaped as `$'...'` in messages, so it cannot put
  lines of its own into the output.
- The unknown-option suggestion keeps the forced style, and is a plain line when only mode flags are left; a
  held-back next command after `--signatures` keeps `--signatures`, not `--names`.
- With `-e`, a missing `FILE:A-B` is reported by its `FILE` part.
- A file that is not there, such as `missing.py`, `nope/x`, `src/a.py:name` or `name:1-5`, no longer prints the
  whole folder named beside it, nor outlines it, also when the folder is named first.
- The search outside the given paths, for where a name is defined or called, skips files over 800,000 bytes and
  is given up after 2 seconds, so a large file or tree beside the searched folder cannot hold up the answer.
- A statement and a comment after it on its last line are printed together, not that line alone.
- A Rust `mod` is found beside a folder of its name when other paths are given; a Rust raw identifier is found with
  and without `r#`; a `//!` or `/*!` comment is not printed as the comment of the item below it.
- A bracket in a Kotlin string no longer cuts a class short.
- Printing many files whole takes time in proportion to their number.
- Before `--callers`, a path that does not exist no longer prints the other files whole, and a folder spelled like a
  name is said to be taken as a folder.
- An argument such as `std:a/b`, whose path is not there, is reported as a missing file, not as an unknown revision.
- An outline no longer repeats a line, as for two closures of one Go statement.
- The MCP server marks a reply as an error when the command calls it bad use (also one that prints the usage text)
  or prints nothing useful. A reply with useful output beside a miss is not marked as one, since a client can cut
  the middle out of a reply marked as an error.
- A Kotlin class prints whole over its KDoc, annotations and constructor, not two header lines.
- `--names -h` and `--help --names` print the help, not a bad-use line; the `-e` bad-use message names the flag
  that was typed; no signatures are computed under `--names`; a repeated `--outline` is taken once.
