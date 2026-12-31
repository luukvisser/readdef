# Reference: what readdef does with each call

    readdef NAME... [PATH...] [FILE:LINE|FILE:A-B...]
    readdef -e PATTERN [PATH...] [FILE:A-B...]
    readdef --outline [--names|--signatures] FILE...
    readdef --callers NAME... [PATH...]
    readdef --call-lines NAME... [PATH...]

Prints the functions, methods, classes, types, constants and variables named
`NAME`, or a Markdown section by its heading, whole and with line numbers. An
agent then reads the definition and not the whole file. For code it asks
[ast-grep](https://ast-grep.github.io/) for the syntax tree, so a call or a
comment with the same word is not a match. The forms it knows are listed below.

Installing: [README](../README.md#install). This page: [calls](#what-to-ask),
[hits](#the-function-around-a-hit), [forms found](#what-it-finds),
[Markdown](#markdown-sections), [outline](#an-outline-of-a-file),
[callers](#callers-of-a-name),
[long results](#several-names-and-long-results),
[size](#size-of-one-call), [not found](#names-that-are-not-found),
[spellings and tips](#quiet-spellings-and-tips),
[exit codes](#messages-and-exit-codes), [MCP server](#mcp-server),
[limits](#limits).

## What to ask

- `NAME`: one or several, split by spaces or commas. A name with `*` or `?`
  among name characters is a pattern, as in `'test_*'`: every definition
  whose name matches it. A pattern matches definition names only, not
  headings.
- A Markdown heading, in quotes: see [Markdown sections](#markdown-sections).
  An argument with a space is a heading when it starts with `#`, a Markdown file
  is named, or it is no list of names.
- A `NAME` followed by its parameters or the start of them, as
  `'fromJson(JsonReader, Type)'` or `'f(a'`, is read as the `NAME`: every
  definition of it is printed, and a line says so when there are several. With a
  space in it, a Markdown heading that is searched and spelled so wins.
- A release of a Markdown changelog, by its version: `1.2.3`, `v1.2.3`,
  `[1.2.3]`, `Unreleased` or `[Unreleased]`, with or without a date or link
  after it; `Unreleased` also after a version, as in `1.2.0 (unreleased)`. See
  [Markdown sections](#markdown-sections).
- `Class.method`, `ns::Class::f` or `Class#method`: only the definitions in that
  container. A container is an enclosing definition, a Go receiver, a Rust
  `impl` or `mod`, or a C++ namespace or `Class::`. The outer ones may be left
  out (`f`, `Class::f` and `ns::Class::f` all find it). When `Class` has no
  `method` of its own, the one of its nearest parent is printed, with a line
  under it that says so. This reads the parents that a Python, JavaScript,
  TypeScript, Java, Kotlin or C++ class header writes as plain or dotted names,
  five generations up, among the files searched; it does not follow a Go
  embedded struct, a Rust trait or a parent imported under another name, and
  with several parents it prints every nearest one that has the name. If the
  name is only elsewhere, one line says where, and the only definition of it is
  printed too (see [Names that are not found](#names-that-are-not-found)).
- `PATH`: a later argument that exists. The first argument is a name even when a
  file or folder is called so, unless it has a `/` or a known file suffix, so
  `./x` is always a path. A folder named first, with a name after it, is looked
  up as a name too, in a first search that leaves that folder out: a real
  definition of its name wins, and when none is found the folder stays the path
  and the search runs again over the paths given, the folder among them, so
  `src parse` looks up `parse` under `src`, with one line saying what was taken
  as a folder:
  `readdef: src is a folder, not a definition: searched only in it`, or
  `searched in it and the other paths` when more `PATH`s were given. An argument
  with a `/` or such a suffix that does not exist is a missing path. So write a method
  called like a suffix as `Class::go`, not `Class.go`. When a name given as the
  first argument is not found and names an existing folder, and no `PATH` was
  given to scope the search, the folder's files are printed whole instead of the
  not-found line, as a file of a type readdef does not parse is, with one line
  saying so:
  `readdef: src is a folder, not a definition: its files are printed whole`.
  Beside an argument that is not there it is not printed, as described for a
  folder without a name below.
- A `PATH`, the `FILE` of a `FILE:LINE` or of `--outline` with `*`, `?` or
  `[...]` (`**` crosses folders) is a glob: each file it matches is read as
  if named, in sorted order; for `--outline`, a folder it matches is outlined
  as a folder, below.
  Hidden files match too and gitignored ones do not, as in a folder search of
  the folder the pattern starts in. An existing file whose name holds glob
  characters wins over the glob, and a glob that matches no file gets one line,
  `readdef: no file matches: GLOB`, where a path that is no glob gets
  `no such file or directory`.
- An existing file of a type readdef does not parse — no known suffix and no
  `#!` line that names a language, such as `a.log` or a file without a suffix —
  is a path too, even as a first argument without a `/`. One that is no valid
  name or `Class.method` is a path at once. One that is, is looked up as that
  name first: a definition or heading that is found wins, and when none is,
  the file is printed whole instead of the not-found line. A file of a type
  readdef does parse keeps the rule above: the first argument is a name.
  When all arguments are such files, two or more, all are printed whole,
  split by spaces or commas, with no lookup first.
- Without a name or heading, each `PATH` that is a file is printed whole, as
  `FILE:1-<last line>` would be, and so are the files of a folder, in sorted
  order, hidden ones too and gitignored ones not; a folder that holds no files
  gets one line, `readdef: FOLDER is a folder with no files to print`. Beside an
  argument that is not there — a path, a glob that matches nothing, or the
  `FILE` of a `FILE:A-B` or `FILE:LINE` — a folder is where that file was looked
  for: it is not printed, nor outlined with `--outline`, and when something else
  is printed one line says which folder was left out.
- A `PATH` or the `FILE` of a `FILE:LINE` that is not there gets one line, the
  others are searched. When a name, heading, `-e` pattern or call is to be
  searched for and no `PATH` exists, the nearest folder above each that does is
  searched instead, and its line says so:
  `readdef: no such file or directory: src/old.py; searched src instead`.
  Only the current folder or one below it that a search of it reads files in:
  none for a path that points out of it, through a link or not, or into an
  ignored folder, for a glob, a `REF:path`, the `FILE` of a `FILE:A-B` or a word
  that starts with `-`, `~` or `$`, or when the current folder is a root or
  holds a home folder. With no such folder, or nothing left to read, only the
  first such line is printed and nothing is searched. A search in such a folder
  stays in it: a name not found there is not looked for in the rest of the
  repository, nor are calls outside counted.
- `FILE:LINE` (also `FILE:LINE:COL`): the innermost function, method or class
  around that line, whole. When it is too long for one call and the line stands
  further down than what would fit, it is printed in part instead, as `-e`
  prints an excerpt: its first 10 lines, up to 40 lines on each side of the line
  asked for, `...` for what is left out, and the `FILE:A-B` that prints it
  whole. For a class of more than 150 lines, its header and a list of its
  members. A name of such a class prints the same when the class does not fit
  the call, with one line that says how to read a member or other lines. On a
  line outside every definition, the top-level statement around it — a
  multi-line import, a constant, a config table, `__all__` and so on — where
  the parser gives one (Python, JavaScript, TypeScript, TSX, Go, Rust, Java,
  Kotlin, C, C++ and bash); a long statement is cut as a long function is, and
  statements that share a line, as one and the comment after it, are printed
  together. On a line in no statement either (a blank line, a file with a
  syntax error, a language not covered), one line names the definition before
  and the one after it. In a Markdown file: the section around that line,
  whole. In a file type that is not covered: the 5 lines on each side of that
  line, each cut at 200 characters, with one line that says the file is not
  parsed, or past the end how many lines it has. A line number of more than 18
  digits is bad use. The `FILE` may be a glob (above). A folder given as
  `FILE:LINE` gets one line: `readdef: FOLDER is a folder: give a NAME to
  search it, or FILE:LINE of a file in it`.
- `FILE:A-B`: lines `A` to `B` of any text file. `FILE A B`, the two line
  numbers as separate arguments after an existing file, means the same,
  unless files so named exist. A function or method that
  starts in the range and ends after `B` is printed to its end when that makes
  at most 250 lines. Where the lines printed still begin or end inside a
  function, one line names the innermost one there:
  `readdef: NAME runs from A to B`. Past the end of the file, one line says how
  many lines it has. Ranges of one file that overlap print each line once. Of a
  file that ast-grep cannot read, the lines are printed all the same, and one
  line says why its definitions were not searched.
- `FILE:A-`: from line `A` to the end of the file. `FILE:-N`: the last `N`
  lines, the whole file when it has fewer than `N` lines. Both work as `FILE:A-B`
  does, also in the list below and with `-e`.
- `FILE:A-B,C-D` or `FILE:A,B`: several of these lines and ranges in one file,
  the same as one argument for each.
- `FILE:NAME` (also `FILE:Class.name` and `FILE:Class::name`): `NAME` is looked
  up in that file alone, as with `FILE` as the only `PATH`, so in
  `readdef src/a.js:apply src/b.js:render` neither file is searched for the
  other's name. `FILE:a,b` is both names of that file. One argument holds one
  `FILE`: with more, one line says to give each as its own argument. Plain names of the same
  call are looked up in the `PATH`s as usual; a folder given beside `FILE:NAME`s
  alone is not searched and not printed. A `PATH` that only repeats a `FILE` of
  them does not print it whole when all its names are found there; a file that a
  glob matches is printed whole all the same. `FILE` is a file that exists or ends
  like a source file, and `NAME` is a name that is not spelled as a path, so
  `FILE:12`, `FILE:A-B`, `REF:path` and an existing file with a `:` in its name
  stay what they are. A `FILE` that is not there gets the line any missing path
  gets, and a name that is not in it `readdef: not found: FILE:NAME`. Not with
  `-e` or `--outline`. For a Markdown `FILE`, `FILE:## Heading` prints that
  section of that file alone: all after the colon is the one heading, written
  with its `#`s. A file is never read for standing after
  the colon: for `src/a.c:x.h`, where `src/a.c` is a file and `x.h` one too (from
  here, from the root of the repository or beside `a.c`), one line says that
  `x.h` is a file and not a name, with the call that prints the lines of
  `src/a.c` that mention it, `readdef -e 'x\.h' src/a.c`. The same holds for a
  `NAME` with any other suffix that is a file from here or beside `FILE`, as
  `x.def`. A glob with a `/`, or one that starts with `*`, cannot be the `FILE`:
  one line says so.
- `REF:path`, `REF:path:LINE`, `REF:path:A-B`: the file as it is at a git
  revision, where a file argument works today — as a `PATH`, the `FILE` of a
  `FILE:LINE` or range, in `--outline`, and in the MCP tool's `locations`,
  `paths` and `outline`. `REF:path` is relative to the repository root,
  `REF:./path` to the current folder, as in `git show`. An argument naming an
  existing file or folder keeps its current meaning; of the rest, one whose
  ref resolves as a git revision is read at that revision, and one whose path
  looks like a path (`/`, a known suffix, a leading `./`) gets a one-line
  error when it does not — unknown revision, path not in that revision, not a
  git repository, git not found. Without git or a repository, an argument such
  as `HEAD:Makefile` gets that line too, when no file stands before the colon;
  one as `bin/tool:main`, whose first part looks like a path and is none, is
  said to be no file, with git's reason.
  Git finds the repository from the current folder, a bare one too, and in a
  folder of a repository the variables that `git rev-parse --local-env-vars`
  lists, such as `GIT_DIR` and `GIT_OBJECT_DIRECTORY`, do not count, but for
  `GIT_CONFIG_PARAMETERS` and `GIT_CONFIG_COUNT`: settings passed to git in the
  environment, as a `safe.directory`, hold as they do for git. When git
  cannot open the repository or read the file, as in one of another owner or
  with a corrupt object, the line gives git's first reason; a revision that git
  cannot resolve in a repository it can open, as `HEAD@{99}`, is an unknown one.
  The blob is read with `git cat-file`, so no
  textconv, filters or external programs run; a partial clone does not fetch,
  and replace objects are ignored. The output headers keep the `REF:path`
  form, so a follow-up call can reuse them; the language comes from the
  suffix, and the same size limit and skipped-file-type rules apply as for a
  file on disk. Folders at a revision, diffs and `A..B` are not supported.
- `--code` (MCP: `style` `"code"`): the source a call prints, of a name, a
  line, a range, a file, an `-e` hit or a caller, without the comments that
  have their lines to themselves, above a definition or inside it, and without
  Python docstrings. The parser says what a comment is, so a string or `*p = 0`
  stays; so do a comment on a line with code, empty lines outside comments,
  indentation and a `#!` line. Line numbers are those of the file, so a gap
  shows where lines were left out. A hit of `-e` on a line that is left out is
  not shown in the block around it. Comments that steer a tool or compiler, as
  `//go:build`, a cgo preamble or `# type:`, are comments and go too;
  `{/* ... */}` in JSX stays, its braces being code. A block that is comment only keeps
  its `==` line alone, and a hit listed as `path:line:text`, being in no
  function, is listed also when it is a comment. Comments stay in a file of a
  language not covered, and where ast-grep cannot read the file. What is too
  long to print whole is decided by the lines of the file. Not with
  `--outline`, `--names` or `--signatures`, which print no source.

## The function around a hit

`readdef -e PATTERN [PATH...] [FILE:A-B...]` prints the innermost function or
method around each line that `PATTERN` finds: ripgrep's regex, case-sensitive,
taken as it is also when it starts with `-`. The other arguments are paths or
lines of a file, `.` when there is none; names do not go with `-e`: an argument
that is no file or folder and is spelled as a name — no `/`, space, glob or
known file suffix, and no file has it as its name — gets
`readdef: no such file or directory: NAME; names do not go with -e: give only
files and folders after PATTERN, or ask for a name without -e`, exit 2, and
nothing is searched. `FILE:A-B`
(also `FILE:LINE`, `FILE:LINE:COL`, `FILE:A-`, `FILE:-N`, `FILE:A-B,C`) counts
only the hits in those lines, unless `FILE` is also given whole. For a file with
hits only outside them, one line says
`no hit in ...; hits elsewhere in the file: N`. With no hit at all, each plain
name the pattern holds — its runs of name characters, an escaped character
counting as a separator — gets the line a name lookup prints for it when it has
no definition: `readdef: not found: NAME; near: ...`, with the defined names
close to it in spelling or words. A pattern with look-around, which ripgrep's
regex does not have, gets one line that names a pattern without it that finds
those lines and more.

The hits of source files print first, then those of documentation files (`.md`,
`.rst`, `.txt`, `.adoc`) and then those of test files and the others that are
[put last](#source-files-first), so that the room under the size limit goes to
code; within each, the order is by file and line.

With `--names`, `-e` prints one line per hit instead of the code around it:
`path:line: name: text`, with the name of the innermost definition that holds
the hit — the function or method, or where no function holds the line, the class
or statement around it; a hit in no definition keeps the bare `path:line:text`.
The size limit holds as usual, and its last line says what was left out.
When all hits are printed, they lie in 1 to 3 definitions and those are at most
40 lines together, their code follows the hit lines, if it fits the size limit.

When `PATTERN` is a name, or names joined by `|`, the hit that defines one of
them, or its block, comes first, with and without `--names`.

- The files are those a `NAME` is looked up in: hidden ones too, gitignored ones
  only when named. Binary files in folders are passed over.
- A function inside another printed one is not printed again.
- A function or section is printed whole, or in part when that leaves out 25
  lines or more: its heading, or the 10 lines from the one with its name, which
  hold its signature or the start of it (a comment or decorator above is not
  among them), the same of the innermost function around each hit in it, the
  headers that decide whether a hit runs, and 3 lines on each side of each hit.
  Those headers are of the `if`, loop, `switch`, `match`, `when`, `case` and
  `catch` around the hit: of an `if` with `else if` or `elif` only the branch
  that holds it, for an `else` also the line that opens the `if`, loop or `try`,
  and for a `case` also its `switch` or `match`. Each is printed whole up to 10
  lines. A nested function past the first 50 hit lines
  may lack its first lines. Every counted hit in it is printed (with `FILE:A-B`,
  those in the range), with line numbers and `...` where lines are left out, and
  the first line names what prints it whole:
  `== app.py:10-90 excerpt, whole: app.py:10-90`. So an excerpt does not show
  the rest of the function: a branch, a return or a later assignment away from
  the hits needs that next call. A file with a NUL byte, which `FILE:A-B` takes
  as binary, is not printed in part.
- Where the size limit leaves out or cuts an excerpt, the next call it names is
  a plain `FILE:A-B`, which prints every line. For a file with a NUL byte, which
  `FILE:A-B` does not print, it names a `sed` call.
- A hit in no function prints the top-level statement around it, where the
  parser gives one (Python, JavaScript, TypeScript, TSX, Go, Rust, Java,
  Kotlin, C, C++ and bash): a multi-line import, a constant, a config table,
  `__all__` and so on, whole or in part as a function is, several hits in one
  statement printing it once. A hit inside a class or another definition but no
  function keeps its bare `path:line:text`, before the blocks (of documentation
  and test files: after them): at class level,
  or in a file type without definitions or a file that ast-grep cannot read,
  for which one line says why:
  `readdef: not searched for definitions: PATH (reason)`. A class is never
  printed for a hit in its body. A hit in a file with a syntax error keeps its
  bare line too: the parser gives no statement there.
- When no hit is in a function or method, each hit in a Markdown file prints its
  section instead, from the heading above it to the next heading of any level
  (without one above, the text before the first heading), under the same limit.
- When the functions and lines to print have more than 250 lines together, the
  first 50 hit lines count. Their functions are printed, whole or in part, those
  with the fewest lines to print first, while they fit in 250 lines together
  with the hit lines, also when only one does not. Each other one is `==
  path:start-end name` with its hits as `line:text`, and a first line says how
  many these are. Blocks are in file order, between the hits in no function of
  source files and those of documentation and test files. The
  hits past the 50th that are in no printed function are counted per file as
  `path: N hits`, most hits first, 50 files at most, and one line counts what is
  beyond them. The first 50 hit lines are taken from source files first.
- A hit line longer than 200 characters is cut to 200 around its first match, with
  `[cut]` on each side that is cut.

## What it finds

Languages, by file extension. A file without one is read as its `#!` line says
(`sh`, `bash`, `zsh`, `python`, `uv`, `node`, `deno`, `bun` and a few more, also
behind `env`):

- Python: functions, classes, `type NAME =`.
- JavaScript, TypeScript and TSX: functions, methods, classes. Also `const NAME
  =` and class fields that hold an arrow or function, also in parentheses or in
  `memo`, `forwardRef` or `useCallback` (with or without `React.`).
- JavaScript, TypeScript and TSX also: a function or class set to a member,
  `res.json = function () {}`, `exports.name = () => 1`, `this.name = ...` or
  `X.prototype.name = ...`, in the same forms and as `function*` or `class`. It
  is found by the last name, also as `res::json`, and printed from the start of
  its statement, a whole chain `a.x = a.y = ...` as one block. `X.name` finds
  `X.prototype.name`, and `this.name` in `X` or in its constructor. A function
  or class expression with a name of its own, such as an argument
  `f(function g() {})`, is found by that name too. Where the two names differ,
  as in `res.send = function sendIt`, both give the same block, and what is
  inside is in the member: `send.inner`, not `sendIt.inner`.
- TypeScript and TSX also: interfaces and their methods, type aliases,
  namespaces, `declare function`, overload signatures, abstract methods, and
  such a value behind `as` or `satisfies`.
- Rust also: a block that a macro declares outside every function, with a name
  as the first argument and `{ ... }` as the end of the last one, as
  `rgtest!(name, |dir, cmd| { ... });`. Calls inside it are not seen.
- Go: funcs, methods, types, and a closure that `:=` or `var` names,
  `walk := func ...`, as the whole statement; of several names in one statement
  the first three are found. Kotlin: funs, classes, objects, interfaces,
  `typealias`. Rust: fns, structs, enums, unions, traits, type aliases,
  `macro_rules!` and modules (`mod x;`, `mod x { }`). A module is found by its
  name and outlined; a line or a hit inside one gives what is there, as in a
  C++ namespace, and a folder of the same name given as an argument stays the
  folder. Java: classes, interfaces, `@interface`, enums, records,
  methods. Bash: functions.
- C and C++: functions and methods, classes, structs, unions and enums with a
  body, typedefs, `using NAME =`, concepts and `#define`. A `.h` file is read as
  C++, which reads C headers too.

Constants, variables and enums are printed too, the whole statement. A local of
a function is not a result.

- Python: assignments at module or class level, also annotated ones and those
  in a top-level `if` or `try`.
- JavaScript and TypeScript: top-level `const`, `let` and `var`, exported or
  not, except what `require()` or `import()` gives. TypeScript also: enums, and
  the variables of namespaces and `declare` blocks.
- Go: top-level `const` and `var`. Of a group, only the entry is printed; for a
  constant without a value of its own, `in group path:start-end` follows.
- Rust: `const` and `static` outside blocks. Java: fields and interface
  constants. Kotlin: `val` and `var` of a file, an object or a companion object.
- C and C++: variables of a file or namespace that begin in the first column.
- Bash: assignments outside functions and subshells.

Of several assignments to one name in a Python or bash file, the first is
printed, followed by `NAME also assigned: path:N, path:M` (at most 50 places).
A function and a variable with one name are both printed.

A definition starts at its first decorator (Python, JavaScript, TypeScript,
TSX), attribute (Rust) or `template <...>` line (C++). Java and Kotlin
annotations are part of it. Lines are printed whole.

The comment above a definition, back to the code before it, is printed with it
and counts as its lines: whole comment blocks up to 30 lines, the rest named as
`[comment: FILE:A-B, N lines]`, and never a licence comment at the top of a file,
nor a Rust `//!` or `/*!` comment, which says what is around it.

A Rust raw identifier is found with and without its prefix: `r#type` and `type`
name the same thing.

Names that are no identifiers are asked for as written: a Kotlin name in
backticks (`` '`given a thing`' ``), a JavaScript private one as `Class.#name`
or `FILE:#name` (a bare `#name` is a heading), a C++ operator of punctuation
(`operator==`), a bash name with `-`, `+`, `!`, `^`, `~` or a leading `@`
(`my-func`, or the pattern `my-*`). A bash name that a file, a folder or a glob
of files also goes by is that path; `FILE:my-func` asks for the function.
JavaScript's string, computed and numeric method names are in `--outline` and
printed by `-e` and `FILE:LINE`, but are not asked for by name; nor are a bash
name with `.`, `:`, a leading digit or an `@` after its first character, and C++
`operator new` and `operator delete`.

In C and C++, prototypes and forward declarations are not printed; pure virtual
methods and methods with `= default` or `= delete` are. `ns::Foo<T>::bar` is
found as `bar`. Constructors and destructors are found under the class name,
operators under no name.

C and C++ are read without the preprocessor, and the grammar does not know
macros. So readdef reads a C or C++ file that holds a `NAME` a second time, from a
temporary copy with blanks for comments, preprocessor lines, macros in all
capitals (three characters or more) and each branch of an `#if` but the first
that is not `#if 0`. It finds a `#define` by itself: a comment in it does not end
it, but a comment of several lines behind its last code is not part of it, so the
block can stop inside that comment. What is printed is always your file. readdef
counts the braces of a printed C or C++ block twice, with and without the lines
that the second read leaves out. When neither count matches, a line under its
`==` line says so, on stdout: the block may be cut short or run too long. Where
the two reads differ about where a block ends, one count that does not match is
enough for that line.

A printed block that holds a node the grammar could not parse gets a line under
its `==` line as well: `readdef: the code of this block does not parse near
line N: it may be cut wrong`. This is not said in C or C++ (also not in `.h`):
valid code there holds such nodes often, from macros and the like. The node may
be a bracket the grammar inserted as a zero-width token where one is missing; it
sits where the grammar put it, which can be far from the mistake, so the line is
named only as near. In Python the line is not given when the running Python
compiles the file, or the one logical line the node sits in, with a dummy body
when that line is a header: a compiling file has no syntax error, so its
unparsed nodes are valid syntax the bundled grammar cannot read yet, such as
Python 3.13 type-parameter defaults. The running Python must be at least as new
as the file's syntax; an older one keeps the false warning rather than hide a
real error.

readdef gives ast-grep a configuration of its own, so a project's `sgconfig.yml`
plays no part: in a temporary folder that also holds the copy, or an empty one
when you only name files that are not C or C++ and have a suffix. The empty one
is `/dev/null`; on Windows, where ast-grep cannot read `NUL`, it is an empty file
in the temporary folder. When no temporary folder can be written, other languages
are searched as usual, but `.h` files are read as C and there is no second read;
readdef says so for C and C++ files that hold a `NAME`. On Windows ast-grep then
has no configuration it can read, and the search fails with its message.

The temporary folder is removed when readdef ends, also on a signal that would
end it, such as `SIGINT`, `SIGQUIT` or `SIGTERM`, unless the signal was ignored
when readdef started. `SIGKILL` and a crash of Python itself leave it behind, with
the copy in it; so do `SIGSEGV`, `SIGBUS`, `SIGFPE`, `SIGILL` and `SIGTRAP`,
which stand for such a crash, also when they are sent.

`PATH` defaults to the current directory. In a folder, hidden files are searched
and ignored ones are not: those that `.gitignore`, `.ignore` and `.rgignore`
files and git's other excludes leave out, as ripgrep reads them, in a git
repository or without one. In a repository, a `.gitignore` above it does not
count. Without one, every `.gitignore` above the folder counts, but not inside a
repository that lies below the folder: readdef finds these repositories with one
more walk of the folder and searches each as a repository. One that such a
`.gitignore` leaves out as a whole stays out. One whose `.git` is a symlink is
found by the files that the ignore files leave, so it stays out when they leave
none. When the walk fails, `readdef: not searched: repositories below FOLDER
with a .gitignore above (no walk: WHY)` says so. A ripgrep older than 12 reads
neither `.gitignore` files nor git's global excludes outside a repository; there
only `.ignore` and `.rgignore` leave files out. A file you name is searched even
when ignored, and so is a folder you name when the ignore files above it would
leave nothing of it. ripgrep 14 reads some patterns of an ignore file wrong when it
searches below the folder of that file. So `rg` searches from the root of the git
repository, or from a folder above with an ignore file that counts, only on the
way to the named folder and in it; a pattern with a `/` in git's global excludes
file counts from the repository's root; in a repository that lies below the
searched folder it may not count, which shows more than git would. ast-grep gets
only the files in a folder
that hold a `NAME` as a word. When `rg` cannot choose them, ast-grep walks the
folder and reads the ignore files its own way, so that `.rgignore` does not count
then; in a folder of no repository where that would read more than the ignore
files leave, readdef reads the files that `rg` lists instead. A name or call
lookup and `--outline` do not search a file whose path is not UTF-8: where it is
code or a script, one line says
`readdef: not searched: PATH (file name is not UTF-8)`; of more than 4 such files,
the first 3 and how many more. When `rg` cannot list
the files of a folder, `readdef: not searched: FOLDER (cannot list the files:
WHY)` says so.

`rg`, `git` and `ast-grep` run only from a folder that `PATH` gives as an
absolute path. So a program of that name in the working folder or in a searched
one does not run, unless `PATH` names that folder so; an empty or relative entry
of `PATH` is passed over.

## Markdown sections

`readdef "What it finds" docs/reference.md` prints from that heading to the
next heading of any level, then its subheadings, one per line, as
`path:line heading`. `readdef docs/reference.md:60` prints the section that
line 60 is in. Files are `.md` and `.markdown`.

A heading matches as a whole, ignoring case, leading and trailing `#`, backticks,
`*`, `_` and link targets. A name is also looked up in the headings of a named
Markdown file, and in those of a folder only when no code has a definition with
it, and there only in the same case: a heading that differs in case is named as
near (`readdef: not found: hellO; near: Hello README.md:1`). A heading that is a
list of names, such as `"## Install steps"`, needs a `#` where no Markdown file
is named: without one, its words are two names. So does a heading of one word
that is no identifier: `"#Sign-in"`.

A `#` line in front matter or in a code fence is no heading; one in an HTML
comment is. An underlined heading (`===` or `---`) is one only when its text is a
single line.

A release is asked for by its version, as the common changelog formats write
it: `readdef 1.2.3 CHANGELOG.md` prints that release's whole section, from its
heading to the next heading of the same or a higher level, so its
`### Added`-style subsections are inside it, not listed below it. The version
may be typed as `1.2.3`, `v1.2.3`, `[1.2.3]`, `Unreleased` or `[Unreleased]`,
with or without the date or link the heading carries, and it matches a heading
that starts with the version — `[1.2.3] - 2024-05-01`,
`[1.2.3](https://.../compare/...) (2024-05-01)`, `v1.2.3`, an underlined
`1.2.3 - 2024-05-01` — as Keep a Changelog (keepachangelog.com),
release-please, conventional-changelog, towncrier's Markdown mode and GitHub's
release notes write them. Only the version is compared: without brackets, a
leading `v` or case, and nothing after it. A release is matched without regard
to case, also in a folder, where a name is matched only in the same case. A
heading asked for with words after the version, as `'## 1.1 Remove'`, is matched
as a whole, as any heading, and `Unreleased` with a word after it other than
`changes`, as `Unreleased work`, is no release.
`--outline` gives a release heading its whole section's range. Not covered:
reStructuredText news files (`.rst` is not parsed), GNU-style `NEWS` and
`debian/changelog` (no Markdown headings), and changelog files without a `.md`
suffix (readdef tells Markdown by its suffix).

## An outline of a file

`readdef --outline FILE [FILE...]` (experimental) prints, for each file, a line
`== FILE` and then one line per definition, in file order and without the
bodies, in one of two styles: signatures, `first-last header`, or names,
`first-last name` (the name alone), each `line ...` for a definition of one
line. The FILE of the `==` line above with `first-last` is read as
`FILE:first-last`. A FILE may
be a folder, named or matched by a glob: it outlines the files a folder search
of it reads, in sorted order, and a file named as such keeps its own place and
style wherever it is given, also inside a folder given with it. Without a style
flag readdef picks: signatures for a named file, names for a folder's files,
and names throughout when the signatures would not fit the size limit, with one
line saying so and how to get signatures. `--names` and `--signatures` force a
style for files and folders alike; a forced style is never switched, and one
that does not fit is capped as usual. The header is the definition's signature
— its name with its parameters, and for a class its bases — joined to one line
when it spans several, without the
body or docstring; a trailing comma of a parameter list over several lines
goes. A definition wholly inside another is indented under it, so a method
stands under its class and a nested function under its method. Module-level
constants and variables are listed too, one line each: in the signatures style
their statement, joined to one line as a header is, in the names style the name
alone. A Go method with a receiver and a Rust function in an
`impl` stand at the top level: a receiver or an `impl` is not a definition with
lines of its own.

Decorators and annotations are left out, except the Python ones that change how
the definition is called — `@property` (also `.setter` and `.deleter`),
`@staticmethod` and `@classmethod` — which stay in front of the signature. A C
or C++ macro gives its first line, without the `\` that continues it; a
`template` line stays, as part of the signature. A declaration without a body,
as an interface method, gives its own lines. A header holds no comment: its
text is read from the file with comments blanked, so a string default keeps
its `#` or `//`. The cut is found on the same file with comments and literals
blanked, so a bracket inside one does not count; in JavaScript, TypeScript,
TSX, Kotlin and bash only comments and templates are blanked there, so a
bracket inside a plain string can still miscut it.

`FILE:A-B` (also `FILE:A-`, `FILE:-N` and `FILE:A-B,C-D`) instead of a FILE
lists the definitions of those lines: each that starts or ends in them, with its
full range, also past the lines given, and those around them; of a Markdown
file, the sections that reach into them. When there are none, one line says
`readdef: no definitions found in FILE:A-B`. A FILE also given whole is
outlined whole.

In a Markdown file the headings are listed with their section's range, indented
by their level, the same in both styles; a section runs to the next heading, as
`readdef "# Heading"` prints it. A heading that is a release by its version gets
its whole section's
range, subsections inside it, as `readdef 1.2.3 CHANGELOG.md` prints it, so the
outline of a changelog lists the versions with the lines of each release.

Bad use with `--outline` gets one line instead of the whole usage, saying what
to give instead and naming the MCP argument where a command would not help an
MCP client. No FILE:
`readdef: --outline needs a file, e.g. readdef --outline a.py (MCP: "outline": ["a.py"])`.
Both style flags at once:
`readdef: choose one of --names and --signatures, not both (MCP: "style")`. A
name:
`readdef: --outline takes files, not the name NAME; for its definition use readdef NAME (MCP: give it in "names")`,
and a word that is no name gets
`readdef: --outline takes files, not WORD; give a file, e.g. readdef --outline a.py (MCP: "outline": ["a.py"])`.
`-e`:
`readdef: --outline does not go with -e; drop --outline: readdef -e PATTERN FILE (MCP: give it in "pattern")`,
the call as given without `--outline`. A single `FILE:LINE`:
`readdef: --outline takes a file or FILE:A-B; for the definition around a line use readdef FILE:LINE (MCP: give it in "locations")`
(the location as given), and a folder with lines:
`readdef: --outline takes a line range of a file, not of the folder FOLDER`. A
`FILE` may be a glob, as above: each file and folder it matches is outlined, and
a glob that matches nothing gets `readdef: no file matches: GLOB`. A file that
is not there or not searched is reported. A named file searched without
definitions gets one line `readdef: no definitions found in FILE`; a folder's
files without definitions, and its files of types readdef does not cover, are
skipped silently, and when nothing at all is outlined one line
`readdef: no definitions found` stands instead. A folder named as such with no
files to outline gets `readdef: FOLDER is a folder with no files to outline`;
one matched by a glob is skipped silently. `--names` without `--outline` or `-e`
gets
`readdef: --names goes with --outline or -e, e.g. readdef --outline --names a.py or readdef -e PATTERN --names (MCP: "style": "names" with "outline" or "pattern")`,
and `--near` gets `readdef: --near does not go with --outline`. The size limit
holds as for the other calls, the tip included: what does not fit is left out in
whole blocks, with one line naming them and the command that prints them in the
style shown
(`readdef: over N characters; not printed, read next: --outline --names FILE (MCP: give them in "outline" with "style": "names")`).
The room goes to named files in the order given. A folder or glob outline that
does not fit gives no definitions for its files but their names, one line per
folder, `folder/: name name`, folders of tests and the others that are
[put last](#source-files-first) at the end, after a line that says to
outline a file or a subfolder for definitions; when the names do not all fit
either, one line counts the rest by folder. A file named in the same call keeps
its outline where that leaves room for the names. When not one block of named
files fits, several blocks print the first one's lines while they fit and the
line names every file not printed whole; one file alone prints all, and the
limit cuts it as the other calls cut it.

## Callers of a name

`readdef --callers NAME [NAME...] [PATH...]` (experimental) prints the calls
of `NAME`: every real call expression whose callee's last name is one of the
names, for `a.b.c(1)` that is `c`, found with ast-grep in every language
readdef reads. A comment or a string with the word is not a match, and a call
spread over lines is found. A constructor counts: `Thing()` and `new Thing()`
are calls of `Thing`, also `new Outer.Thing<>()` in Java and
`new ns::Thing<int>` in C++; a C++ object that is made without `new`, as
`Thing x(1);` or `Thing{1}`, is no call. In JavaScript and TypeScript
parentheses, `!` and `as` around the name do not hide a call, as in
`send!(1)` and `(send as any)(1)`. The names are split by
spaces or commas; a qualified name such as `Class.method` is taken as its last
name, since the match is by the callee's last name only — it cannot tell
`Class.method` apart from `other.method` or `self.method` in another class.
`PATH` and `FILE:A-B` work as with `-e`, and `.` is searched when there is no path.

The calls print as `-e` prints hits: the innermost function or method around
each, whole or in part, and a call in no function, at module or class level or
in a field initializer, as `path:line:text`, before the blocks, under the same
limits as `-e`, but a function printed in part has no headers for its conditions.
Two calls on one line, as in `Thing().method()`, give one hit, as one line of
ripgrep output would.

It matches by name only, as written at the call site. It cannot see an alias:
`import { target as t }` is found as a call of `t`, not of `target`, and
`from os.path import join as target` is found as a call of `target`. Nor a
call through a variable or a function value, dynamic dispatch, or a macro: a
Rust `m!()` is a macro invocation, not a call expression, a call inside a
macro definition is not read, and a C `#define` is no call. In bash a command
name is the callee, so `command target` is a call of `command`, not of
`target`. A function reference passed as a value, as `exec(f)` with `f`, is
not a call of `f`.

A NAME with no call gets one line `readdef: no call found: NAME`; of several
names, each without a call is named. Where it can be said, the line goes on with
why. `referenced without a call:`, as for a function passed as a callback or a
constant, or `written only where calls are not read:` when the first line writes
`NAME(`, as in the body of a Rust macro, is followed, after the calls of the
other names, by the lines that refer to NAME, one each as `--call-lines` prints
a call: at most 10, the lines that only import it last, then a count of the
rest. Else the line says
`defined at path:line, not called or referenced in the searched files`; a NAME
with neither gets the near names of a name lookup. A file that is not searched
is reported as elsewhere.

A NAME with calls can have other lines too: one that passes it as a callback,
an import, a call in the body of a Rust macro. When there are at most 10, they
follow the calls under `readdef: N lines with NAME not listed as calls, imports
included:`, each as above; with more, one line gives their number and one of
them, `..., imports included, such as path:line`. They are the lines that have
the word in code and no listed call, and not the definition's own name: some can
be calls that are not read, and in JavaScript, TypeScript, Kotlin and bash a
plain string with the word counts too. They are not searched when the list of
calls is cut, by the size limit or with hits left out: narrow the paths then.
They take only the room that the calls leave under the limit, less 500
characters, or less what the lines on calls outside the paths take where that is
more: where the lines do not fit, the one line stands for them, and where that
does not fit either, nothing is said.

`readdef --call-lines NAME [NAME...] [PATH...]` (experimental) finds the same
calls and prints one line per call and nothing around them: every call gets its
line, since the 250-line and 50-hit limits of the blocks do not apply, only the
size limit of one call does. It is for listing where a name is called, not for
reading the code around each call. A call in a function or method prints as
`path:line: name: text`, with the name of the innermost function or method that
holds it, chosen as `--callers` chooses it, so that `readdef name` looks the
definition up again; a call in no function, at module or class level or in a
field initializer, keeps the bare `path:line:text`. Its limit is `--callers`'
own: it matches by the callee's last name only, so an alias or a call through a
variable is missed. Calls inside a Rust macro body and a Go generic call like
`f[int](x)` are not listed as calls either. A NAME with no call gets the same
line as with `--callers`, and the other lines of a called NAME follow as there.

Names given before `--callers` or `--call-lines` are looked up as definitions in
the same call, in the same paths: `readdef user --call-lines helper src` prints
the definition of `user` and then the calls of `helper`. A file or folder before
the flag limits the search as one after it does, and is not printed. A path there
that does not exist gets one line and is not looked up as a name, and a folder
spelled as a name could be, such as `src`, gets
`readdef: src is a folder, not looked up as a name: calls are searched in it`. When paths
are given, a called name that has calls outside them gets one line saying so —
`readdef: NAME has calls outside the given paths, in N files, such as FILE (not printed)`
— found by searching the rest of the working folder's repository, or of the
folder itself when that is in none or the repository is a root folder or holds the
home folder, for the
name as a word and running the call rules on those files, under the same bounds
as a name lookup's elsewhere search. When a bound skips or stops it, one line says
`readdef: calls outside the paths not searched: WHY`, when a name has no call
found there.

## Several names and long results

`readdef a b` searches for both at once, and a name given twice counts once.
Blocks are ordered by file and line (in a call that prints a whole file, by the
order of the arguments and line), with [source files first](#source-files-first)
in a result over folders, and a block that two names share is printed once. Asking for a class and one of its methods prints the method twice: inside
the class and by itself. A definition that lies wholly inside another one of the
same name, such as a constructor in its class, is not a second one: only the
outer one is counted, printed and listed. `Class.Class` asks for the
constructor. A definition reached through several `PATH`s counts and is printed
once, under a path you named its file with, or else its shortest one.

Each name has a limit of 250 lines for its definitions in files found in
folders, a line that two of them hold counted once. One definition is printed
however long it is; only a class that does not fit the call is printed as its
header and a list of its members, as around a
[`FILE:LINE`](#what-to-ask). Of two or more, the smallest are printed while they fit;
at most 50 of the others are listed as `== path:start-end` lines, after a line
that says how many these are and how many lines. Constants and variables come
second: the others are chosen first. When exactly one definition of a `NAME`
would be listed, it is printed too if all of them then have at most 500 lines.
Definitions in a file you name are printed in full and do not count. A name with
more than 20 definitions in folders gets
[a short answer](#a-name-with-many-definitions) instead.

### Source files first

In a result over folders, what stands beside the code comes after it: files in a
`test`, `tests` or `testing` folder, files with `test` or `tests` as a part of
their name (`test_a.py`, `a.test.js`), files in an `example`, `examples`,
`fixture`, `fixtures`, `__fixtures__`, `__mocks__`, `testdata`, `benchmark`,
`benchmarks`, `deps` or `vendor` folder, and `*.min.js` files. This is the order
of blocks, of listed places, of what the size limit names as not printed, of an
outline of folders and of the calls of `--callers`; within each of the two groups
the order is as otherwise. Only what is below a searched folder is judged: a file
you name, also as `FILE:NAME`, is not put last, nor is anything under a folder you name that is itself
one of these.

### A name with many definitions

A name with more than 20 definitions in folders, too many lines to print, gets no
source. One line counts them by folder and says how to read some, and as many of
their places follow as keep the answer under 4,000 characters, one of each folder
in turn, source files first:

    readdef: constructor: 1316 definitions, 20350 lines, source not printed (first 41 listed); by folder: . (182), lib (747), tooling (5), examples (7), test (375); read those in AbstractLibraryPlugin with readdef AbstractLibraryPlugin.constructor ., or those of one file with readdef constructor lib/asset/AssetBytesGenerator.js (MCP: ...)

The folders are the deepest ones whose counts fit; where those would be one
folder, the ones with the most are named and the others counted together. Both
commands print source. The `Class.name` one is given where a class of the first
places has few enough definitions of the name to print them all, and not for a
name asked as `Class.name`, for a C or C++ macro such as `TEST_F`, or where no
class holds the definitions, as in C. Definitions in one file that no class tells
apart are printed and listed as fewer ones are. The other names of the call print
as ever, and so does a block of this name that another one asks for, as with
`same,Box.same`. Markdown headings, and the suggestions of `--near`, are printed
as fewer definitions are.

Some names are repeated by every component or plugin. Where more than half of
the definitions are in 10 or more folders with the same parent, and more than
half of those in folders whose definitions can all be printed, the folder is what
tells them apart. The line then asks for the folder you mean, with one such
folder as the example, and 5 places follow:

    readdef: __init__: 7639 definitions, 103689 lines, source not printed (first 5 listed); 6848 of them in 1325 folders side by side in homeassistant/components/; pass the folder you mean, for example with readdef __init__ homeassistant/components/abode (MCP: ...)

A listed place that a class or another container holds has that in brackets,
here and where fewer places are listed, as `== lib/a.js:4-9 (Excluder.create)`:
the request that asks for it. A place that none holds has its lines alone.

## Size of one call

One call prints at most 24,000 characters, so that the harness keeps the result:
Claude Code replaces a Bash result of more than 30,000 by its first 2 KB and a
file path. So several big calls go as separate tool calls in one step, not
chained with `;`. `READDEF_MAX_CHARS` sets another limit, a positive integer;
anything else, or more than 18 digits, is bad use. It counts characters, not
bytes, and Mistral Vibe captures 16,000 bytes by default: set it below that
there. The block that crosses 24,000 characters is finished when the output
then stays within 29,000, still below the 30,000, and nothing follows it, so
that a function or the end of a file that barely does not fit costs no second
call. That holds for names, `FILE:A-B`, `FILE:LINE`, whole files, `-e`, the
calls of `--callers` and `--call-lines`, `REF:path` and the outline of named
files; the outline of a folder or a glob stays within 24,000. A
`READDEF_MAX_CHARS` set in the environment is not passed from about 1,000 up;
below that, the lines that say what is left out can pass it.

Longer output keeps whole blocks, in the usual order, while they fit; a smaller
later block may still fit. The last line names the others as arguments for the
next call, from the same folder:

    readdef: over 24000 characters; not printed, read next: src/a.c:10-90 src/b.c:5-300

A range named there is read as any other, so it can run on to the end of a
function that starts in it. What is said of a block that is cut or left out, such
as `NAME also assigned` or a comment that is not printed, is said all the same;
of more than 10 subheadings, the first 10 and a command that lists them all.

Only when no block fits is the first one cut, at the end of a line: the last line
then says after which line and names the rest as `FILE:A-B`; where a class's list
of members is cut, it names the whole class that way. A single line that is too
long ends in `[cut]`. Messages such as "not found", the hit lines of `-e` and the
places of definitions listed without source are kept before blocks, messages
first. Such hit lines and places that do not fit are named as `FILE:A-B,C-D` for
the next call, the first of them in about 1,000 characters at most; the others
are counted by file. A list of files too long for its share of the limit is cut
short: by folder with their counts, or the first ones and how many more there are
(`and 80 more in 80 files`). Of a very long list of other messages, a line counts
those left out. The limit changes no exit code. Only a limit of a few hundred characters or less can
be exceeded, so that each call still gets further.

In these next calls, a name that is not UTF-8 is written as `$'b\351.py:2-4'`,
which bash and zsh read back as the file's bytes. A path that starts with `#` is
printed everywhere as `./#...`: without it, readdef would take it for a heading.

## Names that are not found

Each gets one line, `readdef: not found: NAME`, with what applies of these,
unless NAME is an existing file of a type readdef does not parse: that file is
printed whole instead, as `FILE:1-<last line>` would be (see
[What to ask](#what-to-ask)).

- Defined names close to it, as `near:`, three at most, and
  where the word occurs, three places at most. Close is, in this order: another
  case or underscores; when the word does not occur in the searched code, a typo;
  sharing words with it (`setTypeConvertFromHT` shares `convert` with
  `htConvertFrom`), rarer words weighing more. For that last one `rg` looks in
  code files alone for words that hold a word of at least 4 characters of a name
  of two words or more; scripts without a suffix are left out, and it names
  nothing when that output passes 40 million bytes or holds more than 200,000
  such words. For a name of more than 200 characters without `_`, a typo is
  not looked for: `rg` looks for the name itself only, in any case.
- Where it is defined outside the `PATH`s you named, three places at most:
  `readdef: not found: NAME; defined at a.c:5 (outside the given paths)`. Searched
  is the git repository of a `PATH`, else the working folder, when the `PATH` is
  in it; never a root folder or one that holds the home folder. So a `PATH`
  outside the working folder that is in no such repository has no search outside
  it. The line replaces `the word is at`; a `near:` list stays before it. This needs `rg`,
  leaves out ignored files. When this search is skipped or stopped and a name is
  left without a place, one line says `readdef: not searched outside the paths:
  WHY`: a code file over 800,000 bytes that may define it is not parsed, the
  others that may are together over that, `rg` has not ended after 2 seconds, the
  search failed, or `N files could not be read` for lack of permission, a folder
  counting as one; the rest is searched. Two reasons are joined with `; `. A file
  over 8,000,000 bytes is not read at all, and that is not said.
- A searched file that does not parse where it holds the word, so the definition
  may be hidden by a syntax error: `...; may be hidden by a syntax error in a.py
  near line 6`, three files at most. Only an unparsed node that holds a line with
  the word, or is one line beside it, counts, and the line number is that node's
  first; a name that is defined outside the paths gets no such reason. This is
  said in every language, C and C++ included.

The line also names at most three files in searched folders that hold
the word and code in a language that is not read, such as Ruby, PHP, Lua, C# or
Swift, so the name may be defined there. Text and data files, such as Markdown,
JSON, YAML and lock files, do not count.

Up to 5 lines that hold the word in code that is not parsed follow that line as
`path:line:text`: of files in such a language, named or in a searched folder, and
of files ast-grep did not search. Data and text files, such as Markdown,
give none, and neither does a file in a folder when `rg` cannot tell
whether git ignores it. A long line is cut to 200 characters around the word.

For this line ripgrep reads the searched files again, so a miss takes longer
than a hit.

A name defined outside the given `PATH`s but in the working folder gets its
definitions there printed after what was asked for, under
`== lib/b.py:4-8 (not found: helper; showing helper, outside the given paths)`:
all of them, when they are at most 3 and, header and line numbers counted,
within 8,000 characters over the call; else only the line is there. So a call
with `PATH`s prints from no file that the same call without them would not read.
For a `Class.method` these are the definitions that `Class` holds.

When a name otherwise leaves exactly one place to go, one near definition or one
outside the given paths and the working folder, and no other, that definition is
printed the same way: `== a.py:1-9 (not found: get_valuez; showing get_value)`.
It is printed only when its block is at most 2,000 characters, and at most 4,000
characters of blocks that were not asked for are printed per call; otherwise
only the line is there. A block is printed once, also when several names lead to
it. A header that answers several requests names the first and as many more as
add at most 200 characters, within the two limits of the block,
and counts the rest: `; and 196 more`; when the count does not fit either, as in a block near 2,000 characters, the
header names the first alone. A definition that the names of a call already got is not printed again for its
`--callers`, `--call-lines` or `calls`, and its header does not name those: their own lines do. Of near definitions,
two or more are listed, never chosen from. The exit code is that of the line alone, and the size limit leaves these
definitions out first. A
`FILE:NAME`, a `-e` pattern without a hit and a NAME without a call get the
definition the same way, the last two only where one place is left. A near
definition of a `Class.method` is printed only when it is a spelling correction
of the name.

A `Class.method` whose `method` is defined only outside `Class` gets
`readdef: not found: NAME; found: ...`, with those definitions. When there is
exactly one, it is printed too, within the same 2,000 and 4,000 characters,
under a header that says so:
`== a.py:6-9 (not found: BoundField.read; showing Upload.read)`. It may belong to
an unrelated class or to none. Unless something else of the call asks for it too,
it comes after what was asked for, so the size limit leaves it out first; the
exit code is that of the line alone. With several definitions, and for a name with `*` or `?`, only
the line is printed.

`--near` is experimental and may change or go. With it, a name that is not found
and has a `near:` list also gets the definitions, or the section, of the first
one in that list. Each such block says
so on its header: `== a.py:1-9 (not found: get_valuez; showing get_value)`. It is
a guess: nothing checks that it is the name meant. The line above stays as it is,
and so does the exit code. The listing rules and the size limit hold for these
blocks too; those that were not asked for come last, so the limit leaves them out
first. `--near` does not go with `-e`.

## Quiet spellings and tips

Some spellings work but stay out of the usage text, to keep it short:
`--grep`, `--around` and `--containing` mean `-e`, `--list` means `--outline`
and `--signatures` means `--outline` with signatures forced, `--calls` means
`--callers`, and `--head N`,
`--tail N`, `--last N` and `--from N`, with a file named, mean `FILE:1-N`,
`FILE:-N` and `FILE:N-` of each file named. The word right after `-e`, or
after an alias of it, is the text searched for, also when it looks like an
option.

After the answer, at most one line `tip: COMMAND` names a better command for
the call, shell-quoted so it can be pasted as it is, and only when one of
these is clearly better: a misspelled name (the whole command with the
suggestion in its place, when that finds all that was asked), a name that is
also a file (`./NAME` reads the file, when it can be read whole and is not
empty), a file printed whole while other places
were given (the `-e` command for that text over those places), `-e` with a
bare defined name and no other hit (the name over the files the blocks came
from), a range that cuts a definition of at most 60 lines (the definition by
name, with its container where the bare name would print more, or its first
line when no name form prints it alone; a longer definition gets no tip), a
large code file printed whole that was
found to hold definitions (`--outline FILE`), a quiet spelling or `FILE A B`
used in a call that exits 0 (the command it means), and a single range that is exactly one
definition (the command that prints it alone, as for a range that cuts one).
No tip follows a bad-use line, which itself says what to do, or a call that
fails with exit 2, and no tip suggests a command that fails: a tip carries
only paths the command it suggests can search. The `-e` command for the text
of a file's name may find no hit (exit 1).
`READDEF_HINTS=0` turns the tips off. They change no exit code and no other
line.

## Messages and exit codes

Everything is printed on stdout. When that cannot be written, as on a full disk
or when it is closed, one line on stderr says so and the exit code is 2; a closed
pipe ends readdef by `SIGPIPE` without a message.

Files are read as UTF-8 and the output is UTF-8, whatever the locale or the
Windows code page. Each line of the output ends in LF, also a line of a CRLF
file: the CR of its CRLF is not printed, and any other CR in a line is. Paths are
printed with `/` between their parts on every platform.

Bytes that are not UTF-8, in a source line or a file name, are printed as U+FFFD.
For source lines, `readdef: not UTF-8: PATH, replaced characters in lines 3, 7-9`
says which of the printed lines have one; of more than 10 runs of lines, the first
10 and how many more lines.

A line `readdef: not searched: PATH` with a reason says that a file or
folder was not looked into. The reason: not valid UTF-8, no permission, or too
large (`fileTooLarge`: over 3,000,000 bytes and 200,000 lines or more). For a
path you name, the reason can also be that it is neither a file nor a folder. Or
it is a file type without a rule here, such as a script whose `#!` line names
another language.
A file in a folder that does not hold a `NAME` as a word is not
reported. Of more than 4 files that readdef cannot read when it looks for the
files that hold a `NAME`, the first 3 are named and how many more; the lines
that `rg` says itself are not limited.

`readdef: ignore rule skipped: FILE: line N: WHY` says that `rg` cannot read a
line of an ignore file: the search goes on without that line, and leaves no file
out for it.

A path that does not exist gets `readdef: no such file or directory: PATH` — of
a `FILE:A-B`, the `FILE` part — and a glob that matches no file `readdef: no
file matches: GLOB`. A folder given as
`FILE:LINE` gets `readdef: FOLDER is a folder: give a NAME to search it, or
FILE:LINE of a file in it`; without a name its files are printed whole, and one
that holds none gets `readdef: FOLDER is a folder with no files to print`.

A path that starts with `-` or `#` is spelled `./PATH` in messages, headers,
outline lines and suggested commands, so the output pastes back as arguments,
and suggestions are shell-quoted. In a message, control characters and bytes
that are not UTF-8 in a path are escaped as `$'...'`, so a path cannot put
lines of its own into the output.

The reason can also be `ast-grep crashed or ran out of memory`. readdef then
searches what that run was given again in halves, until the one that does it is
alone, and prints what it finds in the others. After 50 such runs it halves no
more, and one line can name several files, as `N files, such as PATH`. When
ast-grep also crashes on an empty file, the search fails.

A folder that ast-grep gets whole (where that step is skipped)
is not split into its files: after a crash in it, the line names the whole folder
and says to name a file or a smaller folder, and readdef exits with 2.

After a crash, each `readdef: not found` line also says how much was not
searched, such as `readdef: not found: b (1 file was not searched)`. For a hint,
ast-grep reads further files; a crash there is reported the same way and only
makes the hint say less.

`readdef: second search failed` or `readdef: no writable temporary folder` says
that a definition, with `--callers` a call, in C or C++ may be missing or cut
short. After a crash in the second read, the line names the file, and the
result of the first read stands for it.

An option readdef does not know gets one line instead of the whole usage:
`readdef: unknown option: --file; try: readdef a.log`, with the command
without the unknown options when every argument left is a real name or path.
When what was meant cannot be known — an option with a value, or a leftover
that is no name or path — the line names the valid forms instead:
`readdef: unknown option: --lines; forms: readdef NAME... [PATH...], -e PATTERN [PATH...], --outline FILE...,
--callers NAME... [PATH...]`.

`READDEF_RANGES=0` (experimental, for tests) refuses a range: it is not
printed, and one line gives the better command instead,
`readdef: ranges are refused (READDEF_RANGES=0); use: readdef NAME FILE`,
with exit code 2 and nothing else printed. A file without definitions gets
`use: readdef FILE`. A `FILE:LINE` and a whole file are still printed.

A call that printed something useful — a line that is no `readdef: ` message and
no `tip: ` — exits 0, also when some name or file was not found or could not be
searched, which its line says. The same notion decides whether the MCP server
marks a result as an error. A call with nothing useful exits 1 or 2, and bad use
exits 2 whatever else is printed.

| Exit | Meaning |
|---|---|
| 0 | something useful printed; everything asked for found; `-h` and `--help` |
| 1 | nothing useful printed, and: a name not found, no definition around a line, no hit, with `--outline` a file without definitions, or with `--callers` or `--call-lines` a NAME without a call |
| 2 | bad use; or nothing useful printed, and: a `PATH` that does not exist or is neither a file nor a folder, a named file that was not searched, a named folder that cannot be listed or that ast-grep crashed on and readdef cannot split, a match that cannot be read, a second read of C or C++ that failed or could not be made, no usable `ast-grep`, output that cannot be written, or with `-e` a pattern that ripgrep refuses or no `rg` |

## MCP server

`readdef-mcp` is optional: nothing registers it, and
[agents.md](agents.md#optional-an-mcp-tool-instead-of-the-command) says how to.
Its `initialize` result has `instructions` of at most 250 characters, which say
when to search for the tool: a client that defers tools may show them at session
start. Over stdin and stdout it serves one tool, `read`, which runs readdef without a
shell in the server's current folder. Its arguments are `names` (a name may hold
`*` and `?` patterns, as in `*Backchannel` or `test_*`, or be a `FILE:NAME`, looked up in that file alone), `locations`
(`FILE:LINE`, `FILE:A-B,C-D` or `FILE`), `pattern` (as `-e`; with `style`
`"names"` or `"signatures"` it prints one line per hit, and with `"signatures"`
never the code after them; with `names`, both are
answered, the hits after a `--- pattern ---` line, searched in `locations` and
`paths`), `calls` (names to list the
calls of, as `--call-lines`, with `names` and `locations` in the same call,
with `pattern` too, after the hits; a path given in `calls` is taken as one of
`paths`, but a bare word is a name, also when a folder is called so: write it as
`./name`; a dotted name is taken as its last
name, of a result line, `path:line: name: text`, its name is taken, and of
`path:line: name`, `path:A-B: name` or `path:name: name` the last name, the path
not narrowing the search; with `locations` it is one call that
prints the definitions and then the calls, within one size limit, and every
location is printed, a file too, so only `paths` says where the calls are looked
for), `outline` (files,
`FILE:A-B` ranges or folders to outline, as `--outline`; with other arguments it
is one call that prints their results and then, after a `--- outline ---` line,
the outline, within one size limit, and a `pattern` without `locations` or
`paths` is searched in the outlined files; without `names`, `calls` or
`pattern`, `paths` may only repeat files of `outline` or name folders that hold
them, and is ignored; where there is nothing to look up in `paths`, as with
`locations` alone or when every name is a `FILE:NAME`, it is ignored too, which
the result says, unless it only says where those files are), `style`
(`"names"` or `"signatures"` forces the style of `outline`, which is never
switched, and of the hits of `pattern`; `"signatures"` also prints each
definition that `names` ask for as its signature and those of the definitions
inside it, with their line ranges, under `== FILE`; what has no signature, as a
constant or a Markdown section, and what `locations` ask for are printed as
without it; `"code"`, as `--code`: source without comment
lines, of every call that prints source) and `paths`. A name, location or path
that starts with `-` is refused, and so is a value that holds a NUL or a lone
surrogate.

Some slips are put right where their meaning is plain: quotes around the value
of `style`; a `head_limit`, `limit` or `max_results`, which is ignored, and the
result says so, when something is left to read (any other unknown argument is
refused: it may be a misspelled `paths`); `FILE:1-0` for the whole `FILE`; a
`locations` of one `FILE:/PATTERN/` alone, taken as `pattern` in `FILE`; a
`names` of one `CHANGELOG.md:1.2.3` alone, taken as that release of that file;
and a relative `FILE` that is not there, in `FILE:NAME`, `FILE:A-B` or
`locations`, when it names one file below a folder of `paths`, or `paths` holds
one file of that bare name, but not a `FILE` with `..` in it, nor what reads as
`REF:path` of a revision of the repository.

The result is what readdef prints, under the same size limit. Exit codes 0 and 1
are results; exit 2 (bad use, or a failure with nothing useful printed) is a tool
error, and so are a crash and a timeout.
A tip names the tool's arguments, not a command:
`tip: read with {"locations": ["a.py:6"]}`. `READDEF_TIMEOUT_S` sets the seconds
one call may take (default 60, also used for a value that is not above 0 and at
most 2000000).

The server stays alive: each call runs in a worker forked from it, and it keeps readdef_core imported, its lazy
regexes compiled and its lazy imports preloaded between calls. A call then costs what the search itself costs,
without starting a Python and readdef. Every server keeps its own warm parent. The worker runs the same core with the
same limit, environment and temporary-folder cleanup as the command, and the server ends it with its children when
the limit passes; a crash ends only that call.

`READDEF_STAY_ALIVE=0` on the server process starts the readdef command per call instead: the one installed beside
the server, or else the one on `PATH`, in a folder it gives as an absolute path. The server does the same

- with `READDEF_BIN`, which names the readdef to run; the server needs no readdef_core beside it then;
- without `os.fork` (Windows);
- when readdef_core cannot be imported, with a warning on stderr;
- from the first call that finds readdef_core.py replaced on disk, as by an upgrade, with a line on stderr, so that
  the new readdef runs without a restart of the server.

Calls run side by side in both modes: the server keeps reading requests while calls run, and each call gets its
own forked worker or its own readdef subprocess, so a slow call never delays another. Each reply is one whole
line with its own request id — replies never interleave and may arrive in any order — and a call's timeout,
crash or output cap fails only that call. A client that does not read its replies stalls no call. The requests of a
batch are answered one by one, each with its own reply line, not with an array.

A cancel notification ends that call's processes without a reply; a signal ends every call in flight; at the end of
stdin the calls in flight finish and answer before the server exits, so nothing is left running. A call is ended with
`SIGTERM`, on which readdef removes its temporary folder; what still runs half a second later is killed. A server
killed with `SIGKILL` cannot do this: on Linux its readdef processes or workers and their `ast-grep` die with it, but
an `rg` or `git` that one of them had started runs until it ends by itself, and a temporary folder stays behind.

The server is a single thread and forks only from it. On Windows, where selectors cannot watch pipes and `os.fork`
is absent, calls run one at a time.

## Limits

- Not found: the constants inside an enum (a Go `const` is an entry of its
  own). In JavaScript and TypeScript, a function stored in an object
  key or set to `a["name"]`, a private `#name`, a method with a quoted name,
  `namespace A.B`, `declare module M`, a name bound by destructuring, a `var` in
  a top-level `if` or loop, and a decorated TypeScript abstract method signature
  (`@logged abstract jog(): void;`).
- `FILE:LINE` gives no constant or variable. A line of a Rust `impl` outside its
  methods is in no definition. A JavaScript object literal is no container for
  `Class.method`.
- Inside a function or class, a JavaScript or TypeScript value counts only when
  it is an arrow or function, also in the wrappers named above. Not one in any
  other call (`debounce(...)`), behind two casts, `class`, `function*`, a wrapper
  given a name (`memo(Comp)`), or written `(memo(...))`, `<Foo>(...)` or
  `(...)!`.
- Kotlin: properties of a class outside its companion object are not found. A
  `private set` on a line of its own can hide the declarations after it. The
  grammar misses some top-level functions that have an annotation and a
  modifier.
- Java: the methods of an `@interface`, such as `int v() default 1;`, are not
  found.
- Also not found: in C and C++, namespaces, data members and `= delete` on a
  free function. Of the names that one `typedef` declares, one search finds only
  one, so ask for each alone.
- C and C++ variables: not found in an indented namespace or `#if` block. A
  macro inside a value can cut the statement short, and in a file the grammar
  cannot read as a whole, those of a later `#if` branch are missed.
- Bash: not found are an assignment in front of a command (`X=1 make`) and an
  array element (`m[key]=1`).
- Also not found: a pure virtual method that returns a function pointer, has its
  name in parentheses or a macro before `= 0`; a K&R function in a `.h`; a
  `main() {}` without a type in a `.c`; `export template`.
- In redis, leveldb and fmt, every function is found with its whole body,
  except under the other limits in this section and in three more cases: an
  `if` with a macro instead of a parenthesized condition, as in
  `if FMT_CONSTEXPR20 (x) {`, cuts the function at the `if`'s close, with a
  warning about its braces, and can hide a later member of the same class
  without one; a macro before the return type inside an `#if` branch the
  second read leaves out, as in redis's xxhash.h, is printed cut at the
  header, without a warning; and a pattern query gets no second read, so a
  definition only that read can parse, such as an operator with a macro before
  it in fmt's core-test.cc, is not found by a pattern.
- Some definitions in C and C++ are not found, mostly where macros stand in or
  before the header, and nothing says so when others of that name are found. A
  lowercase macro can hide one too, as in `class dll K : public B, private C`.
- The places that are only listed have no line about braces. A `#define` with a
  line break between it and its name can be cut at a comment.
- The warnings about code that does not parse miss breakage that gives the
  grammar no node to report: a missing bracket in TypeScript, Kotlin, C or C++
  (the pattern rule that reads the zero-width token the grammar inserts for it
  fired on valid code in those languages, so readdef does not use it there), and
  broken code the grammar recovers from without any unparsed node, such as some
  indentation errors in Python. They can also fire on valid code that uses
  syntax the grammar does not know yet, such as zsh read as bash, or Python
  syntax newer than the running Python, such as 3.13 type-parameter defaults
  under an older one.
- In C and C++, a macro call with a body, such as `TEST(a, b) {`, is printed as
  a definition of `TEST` (not in a `.c`). A search for a macro that follows
  parameters, such as `LOCKS_EXCLUDED`, can print the functions it follows. An
  unusual macro can make a block show up under the macro or a keyword too. Macro
  lines right before a definition are printed with it.
- When each branch of an `#if` has its own body for one signature, only the
  first is printed.
- A C or C++ file that the grammar cannot read at all, such as a large and deeply
  nested generated one, can take ast-grep about 2 GB of memory for each MB, and
  the second read doubles the time.
- On Linux each ast-grep run gets 1 GiB of address space, or less where a lower
  limit is set already, so a file that needs more is not searched. Other systems
  get no limit. Under a limit far below that, such as 200 MiB, ast-grep can hang.
- On Linux ast-grep ends when readdef is killed. Elsewhere it can run on after
  `SIGKILL`, or on Windows after readdef is ended.
- `.hxx`, `.h++`, `.inl`, `.ipp`, `.tpp`, `.cppm`, `.ixx`, `.inc`, `.C` and `.H`
  files are not searched.
- Symbolic links inside a searched folder are not followed, and nothing says so.
- In a folder that ast-grep gets whole, files under `.git` are searched too.
- An `ast-grep-ignore` comment hides the definition under it from ast-grep. In C
  and C++ the second read finds it all the same, except in a folder that ast-grep
  gets whole: there such a comment on the first line of a file, followed by a
  blank line, or behind code on a first line that is not blank, skips the second
  read of the file.
- A file without a known extension or `#!` line inside a folder is passed over
  without a message.
- A comment above a definition is not printed, or lines of code are printed as
  one, when further up: a `case` pattern stands in a `$(` inside a shell string;
  a here-document has a quote and is the second to start on its line, or has a
  delimiter quoted only in part (`EN'D'`); or a TypeScript statement that starts
  with a regular expression follows an object type without a `;`.
- Each `NAME` is a name as [What to ask](#what-to-ask) has it or a pattern with `*` and `?` (see
  [What to ask](#what-to-ask)); a pattern matches definition names only, not
  headings or words in the code.
- File names and source lines are printed as they are, escape sequences
  included, as `cat` does.
