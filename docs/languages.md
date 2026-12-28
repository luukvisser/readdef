# What readdef finds in each language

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
| GDScript, [set up by you](#gdscript) | yes, `signal` | yes, `_init` | `class`, `class_name` | outside functions, setters and getters | yes |

Markdown: a section by its heading. Local variables of functions are never results.

A file without a known suffix is read as its `#!` line says. Suffixes per language: `EXTENSIONS` in
[`src/readdef_core.py`](../src/readdef_core.py).

## Known gaps

| Language | Not found |
|---|---|
| Every language | constants inside an enum (a Go `const` is an entry of its own) |
| JavaScript, TypeScript | a function in an object key or set to `a["name"]`, `#private`, a quoted method name, `namespace A.B`, `declare module M`, a destructured name, a `var` in a top-level `if` or loop |
| Java | the methods of an `@interface` |
| Kotlin | properties of a class outside its companion object; some annotated top-level functions with a modifier |
| C, C++ | namespaces, data members, some definitions that macros hide; prototypes are not printed |
| bash | `X=1 make`, an array element `m[key]=1` |
| GDScript | a class without a `class_name` by the name of its file; "defined at" for a name outside the searched paths |

The complete list, with what is printed for each form: [Reference](reference.md#limits).

## GDScript

ast-grep has no grammar for GDScript, so readdef reads `.gd` files only when `READDEF_GDSCRIPT` is the absolute path of
a compiled [tree-sitter-gdscript](https://github.com/PrestonKnopp/tree-sitter-gdscript). With a C compiler, on Linux:

```sh
git clone https://github.com/PrestonKnopp/tree-sitter-gdscript
cd tree-sitter-gdscript
git checkout 872e2e96905892c954da4101c74b884d0155f4d8
mkdir -p ~/.local/lib
cc -shared -fPIC -O2 -I src -o ~/.local/lib/tree-sitter-gdscript.so src/parser.c src/scanner.c
export READDEF_GDSCRIPT="$HOME/.local/lib/tree-sitter-gdscript.so"
```

The tests run with this commit. Do not take the release v6.1.0: there a comment in the first column can end the
function it stands in when a lambda on one line follows, without a warning.

Set the variable where your agent, or `readdef-mcp`, is started. The library is native code that runs with your
permissions: build it from a source you trust. The wheels of `tree-sitter-gdscript` on PyPI cannot be used: they do not
export the function that ast-grep looks up.

Without the variable, `.gd` files are named as files of a type readdef does not read.

The grammar does not know an `if`, `for` or `while` after a `;` on one line (`var a = []; for b in c: a.append(b)`).
Such a function is printed with the warning that its code does not parse.
