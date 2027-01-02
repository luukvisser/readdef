# Changelog

## Unreleased

### Added

- `readdef NAME`: whole functions, classes, types, constants and variables, with line numbers, in ten languages.
- Plug-ins (experimental): a TOML file named by `READDEF_LANGUAGES` adds a language, with its own grammar or one that
  ast-grep has built in. `examples/gdscript` is one for GDScript, after the rules of Karmak0ma.
  A call says which plug-in it could not use, when that leaves its answer incomplete.
- Markdown sections by heading, or by how a heading starts.
- A release of a Markdown changelog by its version, as `readdef 1.2.3 CHANGELOG.md` or `Unreleased`.
- `Class.method`, printed from the nearest parent class when `Class` does not define it.
- A `NAME` with `*` or `?` is a pattern over definition names, as `'test_*'`.
- Names that are no identifiers: Kotlin backtick names, JavaScript `#private` names, C++ operators, bash `my-func`.
- A name followed by its parameters, as `'fromJson(JsonReader, Type)'`, is read as the name.
- Go closures, Rust modules and blocks that a Rust macro declares are found by name.
- `FILE:LINE`: the definition around a line, or the top-level statement around it; of one over 250 lines, the lines
  around the line.
- `FILE:A-B`, `FILE:A-`, `FILE:-N`, `FILE:A-B,C-D` and `FILE A B`: lines of a file.
- `FILE:NAME`: a name looked up in that file alone.
- Whole files and folders when no name is given.
- Globs (`*`, `?`, `[...]`, `**`) in paths.
- `REF:path`: a file as it is at a git revision, and `REF:FILE:NAME`. Git runs nothing that the repository's config
  names and fetches nothing. A partial clone is read only with git 2.45 or later, or a security release since 2.39.4
  (2.39.4, 2.40.2, 2.41.1, 2.42.2, 2.43.4, 2.44.1 and later in their series).
- `-e PATTERN`: the functions around the hits of a regex, long ones in part. Look-around and backreferences work
  where `rg` has PCRE2, for at most 10 seconds a call.
- With no hit, a `-e` pattern that is a name, `\bname\b`, `name\(` or those joined by `|` gets the not-found line of each name.
- `-e PATTERN --names`: one line per hit, with the name of the definition around it.
- `--names` prints the code instead when that is shorter and whole, and the hit lines are over 2,000 characters.
- Of a broad `--names` search, part of the hit lines are printed and the others are counted per file, source first.
- `--outline` (experimental): definitions with line ranges, without bodies, as signatures or names.
- `--outline A..B` and `--outline A..`: the definitions that a git diff touches (experimental).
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
- A size limit of 24,000 characters per call, set by `READDEF_MAX_CHARS`; the last line says what to read next. Lines
  asked for by number are kept first, then one definition of each name, source before tests, small blocks before large
  ones, and such a line is printed also when its block is not. Blocks that only a pattern or a caller search found
  take no room from those asked for, by number, name or file.
- A name that is not found gets near names, where the word occurs and where it is defined outside the given paths.
- A likely definition is printed for a name that is not found, such as a misspelled one. A call that asks for names
  alone also prints the only definition of `method` for a `Class.method` that is not there.
- A missing path with a folder, as `forms/fields.py`, that is the end of exactly one file is read as that file. With
  MCP `paths` it may also lie beside or above them in their repository.
- `REF:path` of another repository: an absolute path, or one of the repository of the files or `paths` of the call.
- A missing path gets files of the same name, and the nearest folder above it is searched.
- A folder given where a file is expected gets its files, or a line that says what to give.
- A warning when a printed definition may be cut wrong, and a hint when a syntax error may hide a name.
- Spellings outside the usage text, such as `--grep`, `--list`, `--calls` and `--head N`.
- Exit codes: 0 when something useful was printed, 1 when not, 2 for bad use and failures.
- One line for an unknown option, an unreadable file or a file too large to read, never a traceback.
- `READDEF_RANGES=0` (experimental, for tests) refuses ranges.
- `readdef-mcp`: an MCP server with one tool, `read`, that runs readdef; `--agents` prints the lines for it.
- The tool's title is `readdef`, so a client does not show its calls as `Read`.
- MCP tool arguments `names`, `locations`, `pattern`, `calls`, `outline`, `style` and `paths`, combined in one call.
- MCP `pattern` with `locations` and `paths`: one call reads and searches.
- MCP `names` and `calls`: beside other values, a value spelled as a name is looked up as one, whatever the server's folder holds.
- MCP `calls`: a second value that names a folder, as `["build", "other"]`, is a name; write `./other` to search it.
- MCP `style` `"signatures"` with `names`: each definition as its signature and those inside it.
- MCP calls with small slips are put right, such as `FILE:1-0` or a single string where a list is meant.
- The MCP server runs calls side by side and ends them on a cancel notification or a timeout.
- The MCP server stays alive and forks a worker per call. With `READDEF_STAY_ALIVE=0` and on Windows it starts a Python
  per call instead.
- `readdef-mcp` runs the readdef installed with it; it says at start that a set `READDEF_BIN` is not used.
- A running MCP server whose readdef was upgraded answers every call with the request to restart it.
