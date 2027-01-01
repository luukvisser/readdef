# Reference

`readdef` prints the functions, methods, classes, types, constants and variables named `NAME`, or a Markdown section by
its heading, whole and with line numbers. For code it asks [ast-grep](https://ast-grep.github.io/) for the syntax tree,
so a call or a comment with the same word is not a match.

```sh
readdef NAME... [PATH...] [FILE:LINE|FILE:A-B...]
readdef -e PATTERN [--names] [PATH...] [FILE:A-B...]
readdef --outline [--names|--signatures] FILE...
readdef --callers NAME... [PATH...]
readdef --call-lines NAME... [PATH...]
readdef --agents
readdef --version
```

`--code` goes with the calls that print source, `--near` with a name lookup. `--outline`, `--callers`, `--call-lines`
and `--near` are experimental.

Set-up is in [agents.md](agents.md) and [mcp.md](mcp.md), the languages in [languages.md](languages.md), what is not
found in [limits.md](limits.md), and how readdef works inside in [internals.md](internals.md).

## Call forms

| Call | Prints |
|---|---|
| `readdef NAME...` | [every definition of each name](#names) |
| `readdef Class.method` | [the method of that class or other container](#classmethod) |
| `readdef "# Heading"` | [a Markdown section](#markdown-sections) |
| `readdef FILE`, `readdef ./FOLDER` | [the file, or each file of the folder, whole](#paths) |
| `readdef FILE:LINE` | [the definition around the line](#lines-and-ranges) |
| `readdef FILE:A-B` | [those lines](#lines-and-ranges) |
| `readdef FILE:NAME` | [the name, looked up in that file alone](#filename) |
| `readdef REF:path` | [the file at a git revision](#a-file-at-a-git-revision) |
| `readdef -e PATTERN` | [the function around each hit](#the-function-around-a-hit) |
| `readdef --outline FILE` | [the definitions without their bodies](#outline) |
| `readdef --callers NAME` | [the function around each call](#callers) |
| `readdef --call-lines NAME` | [one line per call](#callers) |

## Names

- `NAME`: one or several, split by spaces or commas. A name given twice counts once.
- A name with `*` or `?` among name characters is a pattern, as in `'test_*'`: every definition whose name matches it.
  It matches definition names only, not headings or words in the code.
- An argument with a space is a [heading](#markdown-sections) when it starts with `#`, a Markdown file is named, or it
  is no list of names.
- A `NAME` followed by its parameters or the start of them, as `'fromJson(JsonReader, Type)'` or `'f(a'`, is read as
  the `NAME`: every definition of it is printed, and a line says so when there are several. With a space in it, a
  Markdown heading that is searched and spelled so wins.
- A release of a Markdown changelog is asked for by its version, as `1.2.3` or `Unreleased`.

### Class.method

`Class.method`, `ns::Class::f` or `Class#method` gives only the definitions in that container: an enclosing definition,
a Go receiver, a Rust `impl` or `mod`, or a C++ namespace or `Class::`. Outer containers may be left out.

When `Class` has no `method` of its own, the one of its nearest parent is printed, with a line that says so. This reads
the parents that a Python, JavaScript, TypeScript, Java, Kotlin or C++ class header writes as plain or dotted names,
five generations up, among the files searched. It does not follow a Go embedded struct, a Rust trait or a parent
imported under another name. With several parents it prints every nearest one that has the name. A method found only
outside `Class` is [named](#names-that-are-not-found), and printed too when it is the only one.

### FILE:NAME

`FILE:NAME` (also `FILE:Class.name`, `FILE:Class::name` and `FILE:a,b`) looks the name up in that file alone: in
`readdef src/a.js:apply src/b.js:render` neither file is searched for the other's name.

- One argument holds one `FILE`. Plain names of the same call are looked up in the `PATH`s as usual. A folder given
  beside `FILE:NAME`s alone is not searched and not printed.
- A `PATH` that only repeats such a `FILE` does not print it whole when all its names are found there. A file that a
  glob matches is printed whole all the same.
- `FILE` is a file that exists or ends like a source file, and `NAME` is not spelled as a path, so `FILE:12`,
  `FILE:A-B`, `REF:path` and an existing file with a `:` in its name stay what they are.
- A file is never read for standing after the colon: for `src/a.c:x.h`, with `x.h` a file, one line gives the `-e`
  call that prints the lines of `src/a.c` that mention it.
- For a Markdown file, `FILE:## Heading` prints that section: all after the colon is the heading.
- It does not go with `-e` or `--outline`, and a glob with a `/`, or one that starts with `*`, cannot be the `FILE`.

## Paths

- `PATH` defaults to the current folder.
- A later argument that exists is a `PATH`. The first argument is a name even when a file or folder is called so, unless
  it has a `/` or a known file suffix, so `./x` is always a path. An argument with a `/` or such a suffix that does not
  exist is a missing path, so write a method called like a suffix as `Class::go`, not `Class.go`.
- A folder named first, with a name after it, is looked up as a name too, in a search that leaves that folder out. A
  real definition wins; else the folder stays the path, so `readdef src parse` looks up `parse` under `src`, and one
  line says what was taken as a folder.
- A first argument that is not found and names a folder, with no `PATH` given, prints the folder's files whole, with
  one line that says so.
- Without a name or heading, each `PATH` that is a file is printed whole, and so are the files of a folder, in sorted
  order. Beside an argument that is not there, a folder is where that file was looked for: it is not printed or
  outlined, and when something else is printed one line says so.
- A file of a type readdef does not parse (no known suffix and no `#!` line that names a language) is a path, even as
  the first argument. When it could also be a name, it is looked up first, and printed whole only when nothing is
  found. Two or more such files and nothing else are all printed whole, with no lookup.
- A `PATH`, or the `FILE` of a `FILE:LINE` or of `--outline`, with `*`, `?` or `[...]` is a glob (`**` crosses
  folders): each file it matches is read as if named, in sorted order, and for `--outline` a folder it matches is
  outlined as a folder. Hidden files match and gitignored ones do not. An existing file whose name holds glob
  characters wins over the glob.
- A `PATH` that is not there gets one line, and the others are searched.
- When something is to be searched for and no `PATH` exists, the nearest folder above each that does exist is searched
  instead, and its line says so. This happens only in the current folder or below it: not through a link that points
  out of it, into an ignored folder, for a glob, a `REF:path`, the `FILE` of a `FILE:A-B` or a word that starts with
  `-`, `~` or `$`, or when the current folder is a root or holds a home folder. Such a search stays in that folder.

### Which files are searched

- In a folder, hidden files are searched and ignored ones are not: those that `.gitignore`, `.ignore` and `.rgignore`
  files and git's other excludes leave out, as ripgrep reads them, in a git repository or without one.
- In a repository, a `.gitignore` above it does not count. Outside one, every `.gitignore` above the folder counts, but
  not inside a repository that lies below the folder.
- A file you name is searched even when ignored, and so is a folder you name when the ignore files above it would leave
  nothing of it.
- Symbolic links inside a searched folder are not followed.
- The searches that go beyond the paths you give never start at a root folder or one that holds a home folder.

## Lines and ranges

`FILE:LINE` (also `FILE:LINE:COL`) prints the innermost function, method or class around that line, whole.

- When it is too long for one call and the line stands further down than what would fit, it is printed in part: its
  first 10 lines, up to 40 lines on each side of the line, and the `FILE:A-B` that prints it whole.
- A class of more than 150 lines gives its header and a list of its members. So does a name of a class that does not
  fit the call.
- A line outside every definition gives the top-level statement around it, such as an import or a config table.
- A line in no statement (a blank line, a file with a syntax error) gets one line that names the definition before and
  after it.
- In a Markdown file it gives the section around the line. In a file type that is not covered, it gives 5 lines on each
  side, each cut at 200 characters.

`FILE:A-B` prints lines `A` to `B` of any text file. `FILE A B` means the same.

- A function or method that starts in the range and ends after `B` is printed to its end when that makes at most 250
  lines. Where the lines printed still begin or end inside a function, one line names it and its range.
- `FILE:A-` runs to the end of the file, `FILE:-N` gives the last `N` lines.
- `FILE:A-B,C-D` or `FILE:A,B` gives several ranges and lines of one file. Overlapping lines print once.

## A file at a git revision

`REF:path`, `REF:path:LINE` and `REF:path:A-B` read the file as it is at a git revision, wherever a file argument works:
as a `PATH`, in a `FILE:LINE` or range, in `--outline`, and in the [MCP tool](mcp.md). `REF:path` is relative to the
repository root and `REF:./path` to the current folder, as in `git show`.

- An argument that names an existing file or folder keeps that meaning.
- An unknown revision or path gets one line that says why.
- The blob is read with `git cat-file`, so no textconv, filters or external programs run. A partial clone does not
  fetch, and replace objects are ignored. With a git that does not honour `GIT_NO_LAZY_FETCH` (before 2.39.4, or 2.40.0,
  2.40.1, 2.41.0, 2.42.0, 2.42.1, 2.43.0 to 2.43.3 or 2.44.0, or a version string of another form), a partial clone is
  not read.
- In a repository, variables such as `GIT_DIR` and `GIT_OBJECT_DIRECTORY` do not count. Settings passed to git in the
  environment (`GIT_CONFIG_PARAMETERS`, `GIT_CONFIG_COUNT`), as a `safe.directory`, do.
- The output keeps the `REF:path` form, so a follow-up call can reuse it.
- Folders at a revision, diffs and `A..B` are not supported.

## Without comments

`--code` (MCP: `style` `"code"`) prints source without the comments that have their lines to themselves, above a
definition or inside it, and without Python docstrings. Line numbers are those of the file, so a gap shows where lines
were left out.

The parser says what a comment is, so a string or `*p = 0` stays, as do a comment on a line with code, empty lines,
indentation and a `#!` line. Comments that steer a tool or compiler, as `//go:build` or `# type:`, go too. Comments stay
in a language that is not covered and where ast-grep cannot read the file. `--code` does not go with `--outline`,
`--names` or `--signatures`.

## The function around a hit

`readdef -e PATTERN [PATH...] [FILE:A-B...]` prints the innermost function or method around each line that `PATTERN`
finds: ripgrep's regex, case-sensitive, taken as it is also when it starts with `-`. Names do not go with `-e`.

- `FILE:A-B` (also `FILE:LINE`) counts only the hits in those lines, unless `FILE` is also given whole. When all hits of
  a file lie outside them, one line says how many there are.
- With no hit at all, each plain name in the pattern that has no definition gets the not-found line of a name lookup,
  with near names.
- Binary files in folders are passed over.
- Source files print first, then documentation files (`.md`, `.rst`, `.txt`, `.adoc`), then tests and the others that
  are [put last](#source-files-first); within each, by file and line.
- When `PATTERN` is a name, or names joined by `|`, the hit that defines one of them comes first.
- A hit in no function prints the top-level statement around it. A hit at class level, or in a file without
  definitions, stays a bare `path:line:text`: a class is never printed for a hit in its body.
- When no hit is in a function or method, a hit in a Markdown file prints its section.
- A hit line longer than 200 characters is cut around its first match.

With `--names`, one line per hit is printed instead: `path:line: name: text`, with the innermost function or method that
holds the hit, or else the class or statement. When all hits lie in 1 to 3 definitions of at most 40 lines together,
their code follows.

**Excerpts.** A function or section is printed in part when that leaves out 25 lines or more. An excerpt holds the
header of the function, the headers of the functions around each hit, the `if`, loop, `switch`, `match`, `when`, `case`
and `catch` headers that decide whether a hit runs, and 3 lines on each side of each hit. Its first line names what
prints it whole, as `== app.py:10-90 excerpt, whole: app.py:10-90`. An excerpt leaves out branches: a `return` or a
later assignment away from the hits needs that next call.

When the functions and lines to print have more than 250 lines together, the first 50 hit lines count. Their functions
are printed, the smallest first, while they fit. The other functions are listed as `== path:start-end name` with their
hits, and further hits are counted per file.

## What it finds

The [languages](languages.md) are told by file extension. A file without one is read as its `#!` line says (`sh`,
`bash`, `zsh`, `python`, `uv`, `node`, `deno`, `bun` and a few more, also behind `env`). What each language gives is in
that table; these are the finer points.

- A JavaScript or TypeScript function or class set to a member, as `res.json = function () {}`, is found by the last
  name, also as `res::json`. `X.name` finds `X.prototype.name`, and `this.name` set in `X` or its constructor.
- A function or class expression with a name of its own is found by that name too.
- A block that a Rust macro declares outside every function, with a name as the first argument and `{ ... }` as the end
  of the last one, is a definition. Calls inside it are not seen.
- Of several names in one Go closure statement, the first three are found.
- A Rust module is found by its name and outlined; a line or a hit inside one gives what is there, as in a C++
  namespace.
- Constants, variables and enums are printed as the whole statement. A local of a function is not a result.
- Of several assignments to one name in a Python or bash file, the first is printed, followed by
  `NAME also assigned: path:N` (at most 50 places).

A definition starts at its first decorator, attribute or `template <...>` line; Java and Kotlin annotations are part of
it. The comment above a definition is printed with it and counts as its lines: whole comment blocks up to 30 lines, the
rest named as `[comment: FILE:A-B, N lines]`. A licence comment at the top of a file and a Rust `//!` or `/*!` comment
are never included.

Names that are no identifiers are asked for as written:

- A Rust raw identifier is found with and without its prefix: `r#type` and `type`.
- A Kotlin name in backticks, as `` '`given a thing`' ``.
- A JavaScript private member as `Class.#name` or `FILE:#name`. A bare `#name` is a heading.
- A C++ operator of punctuation, as `operator==`. `operator new` and `operator delete` are not asked for by name.
- A bash name with `-`, `+`, `!`, `^`, `~` or a leading `@`, as `my-func` or the pattern `my-*`. When a file or folder
  goes by that name, the argument is that path; `FILE:my-func` asks for the function. A bash name with `.`, `:`, a
  leading digit or a later `@` is not asked for by name.
- JavaScript's string, computed and numeric method names are in `--outline`, `-e` and `FILE:LINE` results only.

In C and C++, prototypes and forward declarations are not printed; pure virtual methods and methods with `= default` or
`= delete` are. `ns::Foo<T>::bar` is found as `bar`, and constructors and destructors under the class name. C and C++
are read [without the preprocessor](internals.md#c-and-c), and a `.h` file is read as C++.

When a printed block may be cut wrong, a line under its `==` line says so: in C and C++ when the braces do not match,
elsewhere when the code does not parse near a line.

## Markdown sections

`readdef "What it finds" docs/reference.md` prints from that heading to the next heading of any level, then its
subheadings, one per line, as `path:line heading`. `readdef docs/reference.md:60` prints the section around line 60.
Files are `.md` and `.markdown`.

- A heading matches as a whole, ignoring case, leading and trailing `#`, backticks, `*`, `_` and link targets.
- A heading that nothing matches so is found by how it starts, up to the end of a word: `'### P49'` finds
  `### P49 — First thing`, `P4` does not. `#`s give the level. The only such heading is printed and named in its header
  line; several are listed. A name without `#`, as `P49`, is taken so only when every `PATH` is a named Markdown file in
  the working tree and no definition has that name.
- A name is also looked up in the headings of a named Markdown file. In a folder, only when no code has a definition
  with it, and then only in the same case; a heading that differs in case is named as near.
- A heading that is a list of names, such as `"## Install steps"`, needs a `#` where no Markdown file is named. So does
  a heading of one word that is no identifier: `"#Sign-in"`.
- A `#` line in front matter or a code fence is no heading; one in an HTML comment is. An underlined heading (`===` or
  `---`) is one only when its text is a single line.

**Releases.** `readdef 1.2.3 CHANGELOG.md` prints that release's whole section, its subsections inside it. The version
may be typed as `1.2.3`, `v1.2.3`, `[1.2.3]`, `Unreleased` or `[Unreleased]`, and matches a heading that starts with it,
with or without a date or link, as Keep a Changelog, release-please, conventional-changelog, towncrier's Markdown mode
and GitHub's release notes write them. Case does not count, also in a folder. A heading asked for with words after the
version, as `'## 1.1 Remove'`, is matched as any heading. Changelogs that are not Markdown files with a `.md` or
`.markdown` suffix are not covered.

## Outline

`readdef --outline FILE...` (experimental) prints, for each file, `== FILE` and one line per definition without the
body: `first-last header` (signatures) or `first-last name` (names). `FILE:first-last` then reads one.

- A folder, named or matched by a glob, is outlined as a folder search reads it. A file named beside it keeps its own
  place and style.
- Without a flag, a named file gives signatures and a folder's files give names; names are used throughout, with a line
  that says so, when the signatures would not fit. `--names` and `--signatures` force a style.
- A header is the name with its parameters, and for a class its bases, joined to one line. A definition inside another
  is indented under it. Module-level constants and variables are listed too.
- Decorators and annotations are left out, except Python's `@property` (also `.setter` and `.deleter`), `@staticmethod`
  and `@classmethod`.
- `FILE:A-B`, `FILE:A-` or `FILE:-N` lists the definitions that start or end in those lines, and those around them.
- In a Markdown file the headings are listed with their section's range, indented by level; a release heading gets its
  whole section.
- A folder outline that does not fit the size limit gives names per folder instead of definitions, tests last.

## Callers

`readdef --callers NAME... [PATH...]` (experimental) prints the function around each call of `NAME`: every call
expression whose callee's last name is one of the names, in every language readdef reads. A comment or string with the
word is not a match, and a call spread over lines is found. `Thing()` and `new Thing()` are calls of `Thing`.

The match is **by name only**, as written at the call site:

- `Class.method` is taken as `method`: it cannot tell it apart from `other.method`.
- It cannot see an alias (`import { target as t }` is a call of `t`), a call through a variable or a function value,
  dynamic dispatch, or a macro.
- A function passed as a value, as `exec(f)`, is not a call of `f`. In bash, `command target` is a call of `command`.

The calls print as `-e` prints hits, without the condition headers in excerpts. `PATH` and `FILE:A-B` work as with `-e`.

- A name without a call gets one line that says why where it can: the lines that refer to it without calling it, or
  where it is defined.
- Other lines with a called name, such as an import or a callback, follow the calls when there are at most 10; else one
  line counts them.
- When `PATH`s are given, one line says that a name has calls outside them, found by searching the rest of the working
  folder's repository (or the working folder itself).

`readdef --call-lines NAME... [PATH...]` (experimental) finds the same calls and prints one line per call,
`path:line: name: text`, with no 250-line or 50-hit limit, only the size limit. It is for listing where a name
is called.

Names given before either flag are looked up as definitions in the same paths:
`readdef user --call-lines helper src` prints `user` and then the calls of `helper`.

## Several names and long results

`readdef a b` searches for both at once. Blocks are ordered by file and line, source files first in a result over
folders, and a block that two names share is printed once. A class and one of its methods print the method twice. A
definition inside another one of the same name, such as a constructor, is not counted again; `Class.Class` asks for it.

Each name has a limit of 250 lines for its definitions found in folders:

- One definition is printed however long it is; only a class that does not fit the call gives its header and members.
- Of two or more, the smallest are printed while they fit, constants and variables last. Up to 50 of the others are
  listed as `== path:start-end`.
- When exactly one would be listed, it is printed too if all then have at most 500 lines.
- Definitions in a file you name are printed in full.

### Source files first

In a result over folders, these come after the other files: files in a `test`, `tests`, `testing`, `example`,
`examples`, `fixture`, `fixtures`, `__fixtures__`, `__mocks__`, `testdata`, `benchmark`, `benchmarks`, `deps` or
`vendor` folder, files with `test` or `tests` as a part of their name, and `*.min.js`. Only what is below a searched
folder is judged: a file you name, or a folder you name that is one of these, is not put last.

### A name with many definitions

A name with more than 20 definitions in folders, too many lines to print, gets no source: a count by folder, how to read
some of them, and as many places as keep the answer under 4,000 characters. When most definitions sit in folders side by
side, as in every plugin of a project, the answer asks for the folder you mean.

## Size of one call

One call prints at most 24,000 characters, so that the harness keeps the result: Claude Code replaces a Bash result of
more than 30,000 by its first 2 KB and a file path. So give several big calls as separate tool calls, not chained with
`;`.

- The block that crosses 24,000 is finished when the output then stays within 29,000. The outline of a folder or a glob
  stays within 24,000.
- `READDEF_MAX_CHARS` sets another limit, a positive integer in characters, not bytes. Anything else is bad use. A
  limit that you set is not passed from about 1,000 up.
- Longer output keeps whole blocks while they fit, and the last line names the others as arguments for the next call:
  `readdef: over 24000 characters; not printed, read next: src/a.c:10-90 src/b.c:5-300`.
- Only when no block fits is the first one cut, at the end of a line, and the last line names the rest as `FILE:A-B`.
- Messages and hit lines are kept before blocks. The limit changes no exit code.

## Names that are not found

Each gets one line, `readdef: not found: NAME`, with what applies of these:

- **Near names**, three at most (another case or underscores, a typo, or shared words), and up to three places where
  the word occurs.
- **Outside the given paths**: where it is defined, searched in the git repository of a `PATH`, else the working folder.
  A search that is skipped or stopped says why.
- **A syntax error** that may hide the definition, with the file and line.
- **Files in a language that is not read**, such as Ruby or PHP, that hold the word, and up to 5 of their lines.

A file of a type readdef does not parse, named as a `NAME`, is printed whole instead.

Some definitions are printed after the line, under a header that says why, such as
`== a.py:1-9 (not found: get_valuez; showing get_value)`:

- A name defined outside the given `PATH`s but in the working folder, when there are at most 3 such definitions within
  8,000 characters.
- Else, when exactly one place is left to go: one near definition or one outside.
- A `Class.method` that is defined only once, outside `Class`.

In the last two cases the block is at most 2,000 characters, and at most 4,000 characters of such blocks are printed
per call. The exit code is that of the line alone.

`--near` (experimental) also prints the first of the `near:` names. It is a guess: nothing checks that it is the name
meant. It does not go with `-e`.

## Tips and other spellings

After the answer, at most one line `tip: COMMAND` names a clearly better command for the call, such as the right
spelling of a misspelled name or `--outline` for a large file printed whole. `READDEF_HINTS=0` turns the tips off.

Some spellings work but are not in the usage text: `--grep`, `--around` and `--containing` mean `-e`, `--list` means
`--outline`, `--signatures` alone means `--outline --signatures`, `--calls` means `--callers`, and `--head N`,
`--tail N`, `--last N` and `--from N`, with a file named, mean `FILE:1-N`, `FILE:-N` and `FILE:N-`.

## Messages and exit codes

- Everything is printed on stdout. When that cannot be written, one line goes to stderr and the exit code is 2; a closed
  pipe ends readdef by `SIGPIPE`.
- Files are read as UTF-8 and the output is UTF-8 with LF line ends and `/` in paths, on every platform. Bytes that are
  not UTF-8 print as U+FFFD, and a line says where.
- A file or folder that was not looked into gets `readdef: not searched: PATH` with the reason: not valid UTF-8, no
  permission, too large (over 3,000,000 bytes and 200,000 lines or more), a type that is not covered, or a crash of
  ast-grep. A line of an ignore file that ripgrep cannot read is skipped, with a line that says so.
- A path that starts with `-` or `#` is spelled `./PATH`, and suggested commands are shell-quoted, so that output pastes
  back as arguments. In messages, control characters in a path are escaped as `$'...'`. Source lines are
  [printed as they are](limits.md#every-language).
- `READDEF_RANGES=0` (experimental, for tests) refuses a range: one line gives the command to use instead, and the exit
  code is 2.

A call that printed something useful (a line that is no `readdef:` message and no tip) exits 0, also when some name or
file was not found, which its line says.

| Exit | Meaning |
|---|---|
| 0 | something useful printed; everything asked for found; `-h` and `--help` |
| 1 | nothing useful printed, and: a name not found, no definition around a line, no hit, with `--outline` a file without definitions, or with `--callers` or `--call-lines` a NAME without a call |
| 2 | bad use; or nothing useful printed, and: a `PATH` that does not exist or is neither a file nor a folder, a named file that was not searched, a named folder that cannot be listed or searched, a match that cannot be read, a failed second read of C or C++, no usable `ast-grep`, output that cannot be written, or with `-e` a pattern that ripgrep refuses or no `rg` |
