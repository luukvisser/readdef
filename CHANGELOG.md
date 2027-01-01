# Changelog

## Unreleased

### Added

- `readdef NAME`: whole functions, classes, types, constants and variables, with line numbers, in ten languages.
- Markdown sections by heading, or by how a heading starts.
- A release of a Markdown changelog by its version, as `readdef 1.2.3 CHANGELOG.md` or `Unreleased`.
- `Class.method`, printed from the nearest parent class when `Class` does not define it.
- A `NAME` with `*` or `?` is a pattern over definition names, as `'test_*'`.
- Names that are no identifiers: Kotlin backtick names, JavaScript `#private` names, C++ operators, bash `my-func`.
- A name followed by its parameters, as `'fromJson(JsonReader, Type)'`, is read as the name.
- Go closures, Rust modules and blocks that a Rust macro declares are found by name.
- `FILE:LINE`: the definition around a line, or the top-level statement around it.
- `FILE:A-B`, `FILE:A-`, `FILE:-N`, `FILE:A-B,C-D` and `FILE A B`: lines of a file.
- `FILE:NAME`: a name looked up in that file alone.
- Whole files and folders when no name is given.
- Globs (`*`, `?`, `[...]`, `**`) in paths.
- `REF:path`: a file as it is at a git revision. Git runs nothing that the repository's config names and fetches
  nothing. A partial clone is read only with git 2.45 or later, or a security release since 2.39.4 (2.39.4, 2.40.2,
  2.41.1, 2.42.2, 2.43.4, 2.44.1 and later in their series).
- `-e PATTERN`: the functions around the hits of a regex, long ones in part.
- `-e PATTERN --names`: one line per hit, with the name of the definition around it.
- `--outline` (experimental): definitions with line ranges, without bodies, as signatures or names.
- `--callers` (experimental): the function around each call of a name, matched by the last name only.
- `--call-lines` (experimental): one line per call, and the other lines that have the name.
- `--code`: source without comment lines and Python docstrings.
- `--near` (experimental): also print the first near name of a name that is not found.
- `--agents`: the lines that tell an agent when to use readdef.
- `--version`, of `readdef` and `readdef-mcp`: the version, copyright and license. The MCP server reports that version
  to its client.
- An `ast-grep-ignore` comment in the code being read hides nothing, and a project's `sgconfig.yml` plays no part.
- Source files come before tests, examples and vendored code.
- A name with more than 20 definitions gets counts by folder instead of source.
- A size limit of 24,000 characters per call, set by `READDEF_MAX_CHARS`; the last line says what to read next.
- A name that is not found gets near names, where the word occurs and where it is defined outside the given paths.
- A likely definition is printed for a name that is not found, such as a misspelled one.
- A missing path gets files of the same name, and the nearest folder above it is searched.
- A folder given where a file is expected gets its files, or a line that says what to give.
- A warning when a printed definition may be cut wrong, and a hint when a syntax error may hide a name.
- At most one `tip:` line with a better command; `READDEF_HINTS=0` turns it off.
- Spellings outside the usage text, such as `--grep`, `--list`, `--calls` and `--head N`.
- Exit codes: 0 when something useful was printed, 1 when not, 2 for bad use and failures.
- One line for an unknown option, an unreadable file or a file too large to read, never a traceback.
- `READDEF_RANGES=0` (experimental, for tests) refuses ranges.
- `readdef-mcp`: an MCP server with one tool, `read`, that runs readdef; `--agents` prints the lines for it.
- MCP tool arguments `names`, `locations`, `pattern`, `calls`, `outline`, `style` and `paths`, combined in one call.
- MCP `pattern` with `locations` and `paths`: one call reads and searches.
- MCP `style` `"signatures"` with `names`: each definition as its signature and those inside it.
- MCP calls with small slips are put right, such as `FILE:1-0` or a single string where a list is meant.
- The MCP server runs calls side by side and ends them on a cancel notification or a timeout.
- The MCP server stays alive and forks a worker per call; `READDEF_STAY_ALIVE=0` starts the command per call instead.
