# Limits

What readdef does not find or does not do. What it does find is in [languages.md](languages.md) and
[reference.md](reference.md#what-it-finds).

## Every language

- Constants inside an enum are not found (a Go `const` is an entry of its own).
- `FILE:LINE` does not take a constant or variable for a definition: in a class it gives the class around the line.
- The warnings about code that does not parse miss breakage that gives the parser no node to report, such as some
  indentation errors in Python, or a missing bracket in TypeScript, Kotlin, C or C++. They can also fire on valid code
  with syntax the parser does not know yet, such as zsh read as bash.
- A file without a known extension or `#!` line inside a folder is passed over without a message.
- Symbolic links inside a searched folder are not followed, and nothing says so.
- An `ast-grep-ignore` comment hides the definition under it. In C and C++ the second read finds it all the same, except
  in a folder that ast-grep walks itself, where some such comments on a first line also skip that read.
- A ripgrep older than 12 reads neither `.gitignore` files nor git's global excludes outside a repository; there only
  `.ignore` and `.rgignore` leave files out.
- In a folder that ast-grep walks itself, which happens when ripgrep cannot choose its files, files under `.git` are
  searched too.
- On Linux each ast-grep run gets 1 GiB of address space, or less where a lower limit is set already, so a file that
  needs more is not searched. Other systems get no limit. Under a limit far below that, such as 200 MiB, ast-grep can
  hang.
- On Linux ast-grep ends when readdef is killed. Elsewhere it can run on after `SIGKILL`, or on Windows after readdef is
  ended.
- File names and source lines are printed as they are, terminal escape sequences included, as `cat` does.

## Python

- With a Python older than the file's syntax, a false "does not parse" warning can show, as for 3.13 type-parameter
  defaults.

## JavaScript and TypeScript

- Not found: a function stored in an object key or set to `a["name"]`, a method with a quoted name, `namespace A.B`,
  `declare module M`, a name bound by destructuring, a `var` in a top-level `if` or loop, and a decorated TypeScript
  abstract method signature (`@logged abstract jog(): void;`).
- A bare `#name` is read as a Markdown heading: ask for a private member as `Class.#name` or `FILE:#name`.
- An object literal is no container for `Class.method`.
- Inside a function or class, a value counts only when it is an arrow or function, also in `memo`, `forwardRef` or
  `useCallback`. Not one in any other call (`debounce(...)`), behind two casts, `class`, `function*`, a wrapper given a
  name (`memo(Comp)`), or written `(memo(...))`, `<Foo>(...)` or `(...)!`.
- A comment above a definition can be left out when, further up, a statement that starts with a regular expression
  follows a TypeScript object type without a `;`.

## Rust

- An `impl` is not a definition: on a line outside its methods, `FILE:LINE` gives the whole `impl` as a statement.

## Java

- The methods of an `@interface`, such as `int v() default 1;`, are not found.

## Kotlin

- Properties of a class outside its companion object are not found.
- A `private set` on a line of its own can hide the declarations after it.
- The parser misses some top-level functions that have an annotation and a modifier.

## C and C++

- Not found: namespaces, data members and `= delete` on a free function. Prototypes and forward declarations are not
  printed.
- Of the names that one `typedef` declares, one search finds only one, so ask for each alone.
- Variables in an indented namespace or `#if` block are not found. A macro inside a value can cut the statement short,
  and in a file the parser cannot read as a whole, those of a later `#if` branch are missed.
- Some definitions are not found, mostly where macros stand in or before the header, and nothing says so when others of
  that name are found. A lowercase macro can hide one too, as in `class dll K : public B, private C`.
- Also not found: a pure virtual method that returns a function pointer, has its name in parentheses or a macro before
  `= 0`; a K&R function in a `.h`; a `main() {}` without a type in a `.c`; `export template`.
- In redis, leveldb and fmt, every function is found with its whole body, except under the other limits here
  and in three cases: an `if` with a macro instead of a parenthesized condition, as in `if FMT_CONSTEXPR20 (x) {`, cuts
  the function at the `if`'s close (with a warning about its braces) and can hide a later member of the same class; a
  macro before the return type inside an `#if` branch that the second read leaves out is printed cut at the header,
  without a warning; and a pattern query gets no second read, so what only that read can parse is not found by a
  pattern.
- The places that are only listed have no line about braces. A `#define` with a line break between it and its name can
  be cut at a comment.
- A macro call with a body, such as `TEST(a, b) {`, is printed as a definition of `TEST` (not in a `.c`). A search for a
  macro that follows parameters, such as `LOCKS_EXCLUDED`, can print the functions it follows. An unusual macro can make
  a block show up under the macro or a keyword too. Macro lines right before a definition are printed with it.
- When each branch of an `#if` has its own body for one signature, only the first is printed.
- A file that the parser cannot read at all, such as a large and deeply nested generated one, can take ast-grep about
  2 GB of memory for each MB, and the second read doubles the time.
- `.hxx`, `.h++`, `.inl`, `.ipp`, `.tpp`, `.cppm`, `.ixx`, `.inc`, `.C` and `.H` files are not searched.

## bash

- Not found: an assignment in front of a command (`X=1 make`) and an array element (`m[key]=1`).
- A comment above a definition is not printed, or lines of code are printed as one, when further up a `case` pattern
  stands in a `$(` inside a shell string, or a here-document has a quote and is the second to start on its line, or has
  a delimiter quoted only in part (`EN'D'`).

## Callers

- [`--callers`](reference.md#callers) matches by name only, so an alias or a call through a variable is missed.
- Calls inside a Rust macro body and a Go generic call such as `f[int](x)` are not listed.
- A C++ object that is made without `new`, as `Thing x(1);` or `Thing{1}`, is no call.
