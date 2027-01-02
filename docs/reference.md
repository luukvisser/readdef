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
found in [limits.md](limits.md), and how readdef works inside in [internals.md](internals.md). `READDEF_LANGUAGES`
adds [languages from plug-in files](languages.md#plug-ins); what a call says of one it
[cannot use](languages.md#when-a-plug-in-cannot-be-used) is there too.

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
| `readdef --outline A..B` | [the definitions that a git diff touches](#what-a-diff-touches) |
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
outside `Class` is [named](#names-that-are-not-found). When it is the only one, a call that
[asks for names alone](#names-that-are-not-found) prints it too, whether or not `Class` exists: its header names the
container it is in.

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
- A file that is not there, but is the end, in whole components, of exactly one file below the current folder, is that
  file, and one line says so: `forms/fields.py` reads `django/forms/fields.py`. This holds for `FILE`, `FILE:LINE`,
  `FILE:A-B` and `FILE:NAME`, not for `FILE:/PATTERN/` or a comma list of files, among the files that a search of the
  current folder reads: not ignored ones or links. All of this must hold:
  - the path names a folder: `fields.py` and `./fields.py` are only named, as below;
  - no component of it, or of the file, starts with a dot, such as `.github` or `.env`;
  - it is no glob or `REF:path`, has no `..`, no final `/` or `/.`, and does not start with `~` or `$`;
  - every folder below the current one can be listed, and the current folder is no root and holds no home folder.
- With `FILE:NAME` the `FILE` takes part only with a known suffix: `bin/tool:2` and `bin/tool:1-9` do, and
  `bin/tool:main` reads as `REF:path`.
- With `paths` of the [MCP server](mcp.md), a relative file that none of the above finds, as `core/types.py`, is also
  looked for beside and above the folders of `paths`: in each and in its parents, up to the root of its git repository,
  and no further than the folder itself outside a repository or when that root is a filesystem root or holds a home
  folder. The same files are left out. A file above or beside the folders of `paths` is also left out when it is hidden
  or below a hidden folder of the repository, also one that `paths` is in. One line says which file is read; of several
  files, one line names them. When the file lies only above or further beside, the files below the folders of `paths`
  that end with it count too.
- A `PATH` that is not there gets one line, which names up to three files of the same name, only those that end with the
  path when any does, and the others are searched. Below a folder that may not be entered, the line says that the path
  was not searched.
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

- Of one with more than 250 lines it prints only lines around the line, and one line says where it runs from and to.
  The same holds for a top-level statement.
- A line asked for that no printed block has, because its definition or section has more than 250 lines, did not fit
  the size limit or is cut before it, is printed with up to 40 lines on each side, after the blocks and before an outline
  or pattern hits of the same MCP call. The line itself is whole unless the limit requires a cut. Long lines around it,
  or little room, give fewer, and lines that still do not fit are named to read next. These lines take no room from a block that fits
  whole without them: beside such blocks they get what is left, and beside a block that is cut, what is left less an
  eighth of the limit for that one. See [the size of one call](#size-of-one-call).
- A definition too long for the call that only a line asks for is not cut before that line: the lines around it are
  printed instead of its start.
- With `--code`, a comment line stands for the nearest line of code in its definition.
- A class of more than 150 lines that has members gives its header and a list of its members. So does a name of a
  class that does not fit the call. A line of such a class that is in none of its members also gets the lines around
  it.
- A line outside every definition gives the top-level statement around it, such as an import or a config table.
- A line in no statement (a blank line, a file with a syntax error) gets one line that names the definition before and
  after it.
- In a Markdown file it gives the section around the line. In a file type that is not covered, it gives 5 lines on each
  side, each cut at 200 characters.

`FILE:A-B` prints lines `A` to `B` of any text file. `FILE A B` means the same.

- A function or method that starts in the range and ends after `B` is printed to its end when that makes at most 250
  lines. Where the lines printed still begin or end inside a function, one line names it and its range.
- `FILE:A-` runs to the end of the file, `FILE:-N` gives the last `N` lines. Under the size limit these rank as lines
  given by number, up to that end.
- `FILE:A-B,C-D` or `FILE:A,B` gives several ranges and lines of one file. Overlapping lines print once.

## A file at a git revision

`REF:path`, `REF:path:LINE` and `REF:path:A-B` read the file as it is at a git revision, wherever a file argument works:
as a `PATH`, in a `FILE:LINE` or range, in `--outline`, and in the [MCP tool](mcp.md). `REF:path` is relative to the
repository root and `REF:./path` to the current folder, as in `git show`. `REF:FILE:NAME` looks `NAME` up in that file
alone.

- `REF:/absolute/path` is read in the repository that holds the file.
- A relative path is read in the repository of the current folder, and also looked for in that of the file that is there
  and in those of the other files and folders of the call (the `paths` of the MCP server). When only another one gives
  it, one line says which. When two of them give different contents, one line names them and nothing is read. A
  repository that cannot be read where another gives the file is named as not compared.
- A `./` or `../` path is read in the repository of the current folder alone.

- An argument that names an existing file or folder keeps that meaning.
- An unknown revision gets one line that says why, and the rest of the call is answered. A file or folder that a
  revision does not give, as one that is not in it, ends the call with such a line for each.
- The blob is read with `git cat-file`, so no textconv, filters or external programs run. A partial clone does not
  fetch, and replace objects are ignored. With a git that does not honour `GIT_NO_LAZY_FETCH` (before 2.39.4, or 2.40.0,
  2.40.1, 2.41.0, 2.42.0, 2.42.1, 2.43.0 to 2.43.3 or 2.44.0, or a version string of another form), a partial clone is
  not read.
- In a repository, variables such as `GIT_DIR` and `GIT_OBJECT_DIRECTORY` do not count. Settings passed to git in the
  environment (`GIT_CONFIG_PARAMETERS`, `GIT_CONFIG_COUNT`), as a `safe.directory`, do.
- The output keeps the `REF:path` form, so a follow-up call can reuse it.
- Folders at a revision are not supported, nor is `A..B` as a `REF`; [`--outline A..B`](#what-a-diff-touches) compares
  two revisions.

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
A pattern with look-around or a backreference is searched with ripgrep's PCRE2 engine (`rg -P`), where `rg` has it.
It reads some things otherwise, so that with look-around or a backreference these are refused: a line break (`\n` in
any spelling, also a class that holds nothing else), `\v` and `\R` (outside a negative look-around; a negated class
is never taken as one), `\<`, `\>`, `\b{...}`, and a class with a class in it, `&&`, `--` or `~~`.
The CR of a CRLF line end belongs to the line end: what matches it along with other characters does not match it,
such as `.`, `\s`, `\W`, `\D`, `\p{Cc}` or a negated class. `\r`, and a class of line breaks such as `[\r\n]`, do.
With a part that names the CR, a CRLF line is searched both with and without it, so that `a(?!\r)` also finds the
lines that end in `a` and CR LF.
A POSIX class such as `[[:alpha:]]` holds ASCII characters only, as without look-around. A possessive quantifier, such
as `a++`, is refused there.
PCRE2 also differs where readdef does not refuse: `\w`, `\W` and `\b` for some Unicode characters, such as combining
marks and superscripts; a space inside a class under `(?x)`; and `$` and `^` at a CR that no LF follows.
The PCRE2 searches of a call get 10 seconds together, or a quarter of `READDEF_TIMEOUT_S` when that is less. One line
counts the files not searched when the time ran out. When PCRE2 gives up on a file, ripgrep's line on it is quoted, and
the hits found in it before that are printed. With no hit, the line then says
`readdef: no hit in the files searched: PATTERN`, as it does for other files that could not be searched.

- `FILE:A-B` (also `FILE:LINE`) counts only the hits in those lines, unless `FILE` is also given whole. When all hits of
  a file lie outside them, one line says how many there are.
- With no hit at all and a `PATTERN` that is a name, also with `\b` around it or `\(` after it, or such names joined
  by `|`, each name without a definition gets the not-found line of a name lookup, with near names. Any other pattern gets the no-hit line alone.
- Binary files in folders are passed over.
- Source files print first, then documentation files (`.md`, `.rst`, `.txt`, `.adoc`), then tests and the others that
  are [put last](#source-files-first); within each, by file and line.
- When `PATTERN` is a name, or names joined by `|`, the hit that defines one of them comes first.
- A hit in no function prints the top-level statement around it. A hit at class level, or in a file without
  definitions, stays a bare `path:line:text`: a class is never printed for a hit in its body.
- When no hit is in a function or method, a hit in a Markdown file prints its section.
- A hit line longer than 200 characters is cut around its first match.

With `--names`, one line per hit is printed instead: `path:line: name: text`, with the innermost function or method that
holds the hit, or else the class or statement. When the hit lines are longer than 2,000 characters and longer than the
code, and all of the code fits the size limit, the code is printed instead. So `--names` is at most about 2,000
characters longer than the same search without it, unless that search was itself cut. Style `"signatures"` of the MCP
server never prints the code: it prints as many hit lines as take the room of the code, and counts the others.

**Broad searches.** When these hit lines have more than 12,000 characters together, not all of them are printed:

- Never left out: the hit that defines a searched name, and the hits in a file given by name (`FILE`, `FILE:A-B`). The
  size limit still applies.
- Hits in documentation and in files that are [put last](#source-files-first) are left out when some hit is in source.
- When what remains is still over 12,000 characters, about 8,000 of it are printed: a hit of each definition before
  further ones, the files in turn.

The last line counts the rest per file, `readdef: hits left out: N, in: ...`, or per folder when the files do not fit;
a search of one of these files or of a `FILE:A-B` shows more.
A `READDEF_MAX_CHARS` above 24,000 raises both figures in proportion.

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

### What a diff touches

`readdef --outline A..B [PATH...]` compares two git revisions, `A..` compares `A` with the working tree. `PATH`s
narrow it; one that names no file of either side is reported, with the submodule that holds it, if one does. A header
of the output, `A:path` or `B:path`, is taken as `path`. A value is a range only when it is no file, folder,
`FILE:A-B` or glob, its second side has no file suffix, and both sides read as revisions. One of more than 1000
characters is refused. Beside a range, a `PATH` that is not there but that a side of the range has a file of keeps its
meaning and is not taken for the end of a longer path.

```text
== HEAD:src/a.py
4-5 def two(x):
8-9 def three():  (added)
12-17 class K:
16-17   def b(self):
removed: one
outside definitions: 1
deleted: old.py
```

- Per changed file: the definitions that hold a changed line, or in Markdown the sections, with the line numbers of
  `B`, and `== B:path` to read them by. With `A..` it is `== path`.
- `removed:` names what only `A` has. `outside definitions:` lists changed lines that are in none, blank ones aside;
  `lines removed after:` is where lines went that were in none and got no such line in their place.
- A definition that moved and got another header is the same one when its name occurs once on each side; in C++
  (with `.h`), Java and Kotlin, where names are overloaded, it is one removed and one added.
- Nothing is said to be added or removed in a file of which a side was not searched for definitions; a line says why,
  where readdef tried.
- A mode change is named. A file that git reports although its bytes are the same, as for line endings, gets one
  line; so does a file with another `working-tree-encoding` than UTF-8 in `A..`, which is not compared.
- With `A..`, a file with a conflict is marked `(unmerged)`, and one line names the files that git does not compare
  because the index marks them assume-unchanged or skip-worktree.
- A file with a side of more than 4,000,000 bytes is named and not compared. With `A..`, so is a tracked file that
  cannot be read or is no regular file, as a FIFO. Where nothing else changed, the line says that no change is in the
  files that were compared.
- A repository whose own config sets `core.worktree` to a folder that does not lead back to it is not compared,
  unless `GIT_DIR` or `GIT_WORK_TREE` names it from outside any repository.
- The changed files go by path. Over the size limit, those up to one of them are printed, the blocks before the
  one-line entries, and one line counts the rest, per kind and folder, with the call that goes on: the same one with
  `from:FILE` among the paths. Following these calls names each changed file once. Inside one block that is too long,
  what is left out is counted, with what to read for it. Definitions are looked up only until the limit is passed, and
  for about 20 seconds: after that the line says so, and the same call goes on with the rest.
- `from:FILE` takes one file, relative to the current folder or absolute, and only beside a range. Where `FILE` is not
  among the changed files, a line says so and the list goes on from the next one. Where `FILE` is too long for the
  limit, or is not UTF-8, the line gives `from:#N`, which starts at the Nth changed file; a file of that name is `from:./#N`.
- A deleted, binary, renamed but unchanged, symlink or submodule file gets one line, and a deleted file that is
  only gone from the index says so. The untracked files of `A..` share one line.
- What is not committed inside a submodule is not compared: with `A..` one line names the submodules.
- Git runs no external diff, textconv, fsmonitor or filter that the repository's config names, no hook of the hooks
  folder, fetches nothing and does not write the index. Without its filter, a file that one stores differently, as with
  Git LFS, shows as changed in `A..`.
- Exit 0 when something changed, 1 when nothing did. `A...B` is not supported.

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

- The block that crosses 24,000 is finished, and lines around lines asked for are added after whole blocks, when the
  output then stays within 29,000. The outline of a folder or a glob stays within 24,000.
- `READDEF_MAX_CHARS` sets another limit, a positive integer in characters, not bytes. Anything else is bad use. Below
  about 3,000 the lines that name and describe what is left out can pass it, with many arguments by some hundreds of
  characters.
- Longer output keeps whole blocks while they fit, and the last line names the others as arguments for the next call:
  `readdef: over 24000 characters; not printed, read next: src/a.c:10-90 src/b.c:5-300`. Where there is room, it also
  gives the names asked for of which nothing is printed: `not printed: load, save; read next: ...`.
- When no block fits, or less than an eighth of the limit would be used, the highest-ranked block that does not fit is
  cut at the end of a line: its header gives the lines printed, and the last line names the rest as `FILE:A-B`.
- A block that no line number, name or file asked for, such as one around a hit of `pattern` beside names, takes no
  room from one that was asked for, also not to name its place: the last line then names those places only as far as
  there is room, at least one when it names nothing else, and counts the others. The hit lines of `pattern` beside names
  get only what the blocks asked for leave, and are counted per file when that is nothing. When a block that was asked
  for does not fit, no other one is printed while at least an eighth of the limit is left, and the one asked for is cut
  into that room.
- Messages and hit lines are kept before blocks. Among blocks, lines given by number are kept first, then names, then
  the other blocks; the lines that finish a function begun in a range come after all of these. Of the names, each gets
  its first definition, in a source file where it has one, before any gets a further one. Then source comes before
  tests, also tests that a glob names, and then blocks of at most a tenth of the limit take their room before larger
  ones, otherwise in the order asked. Of what is left after lines given by number, the first block of the first
  argument keeps its place; of a comma list, that is the first one in the output, in source where there is one. The
  output keeps its order.
  What a range leaves of the definition around a line asked for is not a line given by number: it is printed after the
  others, and the line gets the lines around it when that is left out.
- The limit changes no exit code.

## Names that are not found

Each gets one line, `readdef: not found: NAME`, with what applies of these:

- **Near names**, three at most (another case or underscores, a typo, or shared words), and up to three places where
  the word occurs.
- **Outside the given paths**: where it is defined, searched in the git repository of a `PATH`, else the working folder.
  A search that is skipped or stopped says why.
- **A syntax error** that may hide the definition, with the file and line.
- **Files in a language that is not read**, such as Ruby or PHP, that hold the word, and up to 5 of their lines.

A file of a type readdef does not parse, named as a `NAME`, is printed whole instead.

A TOML table as its header spells it, `[features]` or `[[bin]]`, is looked up as the name in the brackets: TOML is not
parsed.

Some definitions are printed after the line, under a header that says why, such as
`== a.py:1-9 (not found: get_valuez; showing get_value)`:

- A name defined outside the given `PATH`s but in the working folder, when there are at most 3 such definitions within
  8,000 characters.
- Else, when exactly one place is left to go: one near definition or one outside. Such a block is at most 2,000
  characters, and at most 4,000 characters of such blocks are printed per call.
- A `Class.method` that is defined only once, outside `Class`, when the call has no pattern, outline, calls, callers or
  `FILE:LINE` of a file that is there. Only the size limit of the call holds for it.

A block comes after what was asked for and takes no room from it, and the exit code of the last two cases is that of
the line alone. The block of a `Class.method`, and beside a pattern, outline or lines every such block, is the last of
the call, and only the line names it when the block does not fit whole in the room left, or shares lines with what is
printed.

`--near` (experimental) also prints the first of the `near:` names. It is a guess: nothing checks that it is the name
meant. It does not go with `-e`.

## Other spellings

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
- A text search takes a line whole into memory. A file with a line over 32 MB is therefore not searched or printed
  whole: one `readdef: not searched: PATH: a line over 32 MB` says so. `FILE:LINE` and `FILE:A-B` still read it.
- Memory can still run out on a shorter line with millions of matches, on a huge ignore file of one line, and on
  `FILE:LINE` in a file with a line over 32 MB.
- A path that starts with `-` or `#` is spelled `./PATH`, and suggested commands are shell-quoted, so that output pastes
  back as arguments. In messages, control characters in a path are escaped as `$'...'`. A line that quotes ripgrep has them escaped as
  `\t` or `\x1b`; a name with a line break gives several such lines, each with its own `readdef:` prefix, and at most 50
  lines of a run of ripgrep are quoted, then one counts the rest. Source lines are
  [printed as they are](limits.md#every-language).
- `READDEF_RANGES=0` (experimental, for tests) refuses a range: one line gives the command to use instead, and the exit
  code is 2.

A call that printed something useful (a line that is no `readdef:` message) exits 0, also when some name or file was
not found, which its line says.

| Exit | Meaning |
|---|---|
| 0 | something useful printed; everything asked for found; `-h` and `--help` |
| 1 | nothing useful printed, and: a name not found, no definition around a line, no hit, with `--outline` a file without definitions, or with `--callers` or `--call-lines` a NAME without a call |
| 2 | bad use; or nothing useful printed, and: a `PATH` that does not exist or is neither a file nor a folder, a named file that was not searched, a named folder that cannot be listed or searched, a match that cannot be read, a failed second read of C or C++, no usable `ast-grep`, output that cannot be written, or with `-e` a pattern that ripgrep refuses or no `rg` |
