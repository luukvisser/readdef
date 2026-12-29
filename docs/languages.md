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

Markdown: a section by its heading. Local variables of functions are never results.

Also found, by name:

- Go: a closure that `:=` or `var` names, `walk := func ...`, the first three names of one statement.
- Rust: a module (`mod x;`, `mod x { }`), and a block that a macro declares outside every function, such as
  `rgtest!(name, ...)`.
- Python, JavaScript, TypeScript, Java, Kotlin, C++: `Class.method` that `Class` does not define is printed from
  its nearest parent class.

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

The complete list, with what is printed for each form: [Reference](reference.md#limits).
