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
[`src/readdef_core.py`](../src/readdef_core.py).

What is not found is in [limits.md](limits.md); what is printed for each form is in
[reference.md](reference.md#what-it-finds).
