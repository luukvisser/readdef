# Languages

What readdef finds in each language.

| Language | Function | Method | Class and type | Constant and variable | Enum |
|---|---|---|---|---|---|
| Python | yes | yes | class, `type X =` | module and class level | as a class |
| JavaScript | yes | yes | class | top level | – |
| TypeScript, TSX | yes | yes | class, interface, type alias, namespace | top level, namespaces, `declare` | yes |
| Go | yes | yes | type | top-level `const` and `var` | – |
| Rust | `fn`, `macro_rules!` | yes | struct, union, trait, type alias | `const` and `static` outside blocks | yes |
| Java | – | yes | class, interface, `@interface`, record | fields, interface constants | yes |
| Kotlin | yes | yes | class, object, interface, `typealias` | file, object, companion object | as a class |
| C | yes, `#define` | – | struct, union, `typedef` | file level, from the first column | yes |
| C++ | yes, `#define` | yes | class, struct, union, `using`, concept | file or namespace, from the first column | yes |
| bash | yes | – | – | outside functions and subshells | – |

Markdown: a section by its heading. Local variables of functions are never results.

Also found, by name:

- Go: a closure that `:=` or `var` names, `walk := func ...`, the first three names of one statement.
- Rust: a module (`mod x;`, `mod x { }`), and a block that a macro declares outside every function, such as
  `rgtest!(name, ...)`.
- Python, JavaScript, TypeScript, Java, Kotlin, C++: `Class.method` that `Class` does not define is printed from
  its nearest parent class.

A file without a known suffix is read as its `#!` line says. Suffixes per language: `EXTENSIONS` in
[`src/readdef_source.py`](../src/readdef_source.py).

What is not found is in [limits.md](limits.md); what is printed for each form is in
[reference.md](reference.md#what-it-finds).

## Plug-ins

A plug-in is a TOML file that describes one more language. `READDEF_LANGUAGES` names it, and nothing else does:

```sh
export READDEF_LANGUAGES=/absolute/path/to/lua.toml    # a file, or a folder: its *.toml files, in name order
```

A grammar is native code that `ast-grep` loads and runs with your rights, on every file of its suffixes that readdef
reads. Name only plug-ins and libraries that you trust. Nothing in a searched repository is read as a plug-in.

For the MCP server, set the variable in its environment. It reads the plug-ins when it starts: restart it after a
change. [`examples/gdscript`](../examples/gdscript/README.md) is a plug-in with a grammar of its own. A language that
`ast-grep` has built in needs no grammar:

```toml
format = 1
name = "lua"
suffixes = ["lua"]

[definitions]
by_name = ["function_declaration"]
# by_name takes a name that is one word: `function M.dot()` and `function M:method()` need fragments.
extra = [
  { kind = "function_declaration", has = { field = "name", has = { field = "field", matches = "nm" } } },
  { kind = "function_declaration", has = { field = "name", has = { field = "method", matches = "nm" } } },
]

[calls]
extra = [
  { kind = "function_call", has = { field = "name", matches = "nm" } },
  { kind = "function_call", has = { field = "name", has = { field = "field", matches = "nm" } } },
  { kind = "function_call", has = { field = "name", has = { field = "method", matches = "nm" } } },
]

[comments]
line_comment = "--"
```

### Format 1

| Field | Meaning |
|---|---|
| `format` | `1` |
| `name` | the language's name, lower case, not `null`, `true` or `false`. Without `[grammar]`, ast-grep's own name for it: csharp, dart, elixir, haskell, hcl, lua, nix, php, ruby, scala, solidity, swift or zig. With `[grammar]`, no name or alias of ast-grep's, as `js` or `yml` |
| `suffixes` | file suffixes without the dot, that readdef does not read already |
| `description` | free text |
| `function_word` | the word that a function's header has before the name, as `func`; tells `-e`, `--callers` and `--call-lines` which definitions are functions. Without it, one whose name a `(` follows |
| `[grammar] library` | the shared library, absolute or relative to the plug-in file's folder |
| `[grammar] symbol` | its entry function, when not ast-grep's default |
| `[grammar] expando_char` | the character ast-grep reads `$` as, when `$` means something in the language |
| `[grammar] capture` | `"$N"`, or `"$$N"` to also capture an unnamed node |
| `[definitions] by_name` | node kinds whose `name` field is the name |
| `[definitions] extra` | rule fragments, for every other definition |
| `[definitions] preceded_by` | `{ kind, between, except }`: a definition starts at a node of `kind` before it, with only `between` kinds in between, as an annotation on its own line. `except`, optional, is a regex: a node whose text it matches is not that start, as an annotation that heads a group of definitions |
| `[variables] extra`, `preceded_by` | the same for constants and variables |
| `[calls] extra` | rule fragments that match a call, for `--callers` and `--call-lines` |
| `[header] words` | a regex of the words a header starts with, as `\bfunc\b`, for `--outline --signatures` |
| `[header] cut_at` | characters that end a header: `true` keeps the character, `false` leaves it out. Default `{ ":" = true }` |
| `[header] style` | `"colon"`, the one style |
| `[comments] alias` | the comments and strings of a language that readdef has: `go`, `java`, `python`, `rust` |
| `[comments] line_comment` | what starts a line comment, for a language without `alias` |
| `[comments] kinds` | node kinds of comments, when not `comment` |
| `[comments] indent_rule` | a comment indented further than a definition is not the comment above it |
| `[containers] file_pattern` | a regex for the text before a name that names the whole file, for `Class.method` |

`name`, `suffixes` and `by_name` or `extra` are needed. An unknown field is refused.

A rule fragment is an [ast-grep rule](https://ast-grep.github.io/reference/rule.html) with only `kind`, `field`,
`pattern`, `regex`, `matches`, `any`, `all`, `has`, `inside`, `precedes`, `follows`, `not` and `stopBy`. The name to
find is `matches = "nm"`: each fragment needs it on the node that holds the name, outside `not`; each rule of an
`any` needs it. The node can be outside what the fragment matches, as under `inside`: the definition's lines then
reach it. A `pattern` cannot use the variables `$N`, `$S` or `$F`, which are readdef's own. Fragments nest at most
32 deep.

A listing has each name that the fragments give, also one as `valid?`, `go!`, `foo'` or `foo-bar`, but none with
whitespace, `.`, `:`, a bracket, a comma, `;`, `"` or a backtick, or that starts with `'`.

### When a plug-in cannot be used

A file that cannot be read is left out, and a line says why when the call would have searched a file of its
`suffixes` (a folder, or such a file by name; without readable `suffixes`, any file of a type readdef does not read),
and when a call fails or a name is not found. A grammar that `ast-grep` cannot load is said on every call that would use
it; the other languages are searched as usual. A file that a grammar crashes on is said not searched; where `ast-grep`'s
crash cannot be traced to one file, the plug-in is left out instead, and its other files in that group are also said
not searched. These lines follow the output and count toward `READDEF_MAX_CHARS`; where not all fit, the last says how
many are left out. A search of a folder loads the library of every plug-in, also when no file there has its suffixes.

### Limits

Without `[calls]`, no call in the language's files is read. Without `comments.alias`, a block comment is known above a
definition and to `--code`, not in `--outline --signatures` headers or the reference lines of `--callers`. A name is
asked for as one of a built-in language is, whatever the plug-in's language allows. `go!` and `foo-bar` work by name.
`?` is a pattern for one character, on the command line and over MCP: `valid?` also prints `valids`, and `--callers`
(MCP `calls`) refuses it. A name that ends in `=` or `'` prints the usage text. `--outline` and `FILE:LINE` print such a
definition, and `-e 'def valid\?'` finds it by its text. A plug-in has no inherited methods, no `#!` line, and no
statements outside definitions for `-e` and `FILE:LINE`.
