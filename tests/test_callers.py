"""readdef --callers NAME... [PATH...]: the function around each call of a name, matched by its last name."""

import pytest
from helpers import USAGE, answer, block, capped

PYTHON = """\
import os


def target(a, b):
    return a + b


class Thing:
    def method(self):
        return 1


def caller():
    x = target(1, 2)
    y = os.path.join("a", "b")
    z = Thing().method()
    w = target(
        1,
        2)
    # target(9, 9) in a comment
    s = "target(8, 8) in a string"
    return x + y + z + w + s


top = target(3, 4)
"""

CALLER = """\
== a.py:13-22
13:def caller():
14:    x = target(1, 2)
15:    y = os.path.join("a", "b")
16:    z = Thing().method()
17:    w = target(
18:        1,
19:        2)
20:    # target(9, 9) in a comment
21:    s = "target(8, 8) in a string"
22:    return x + y + z + w + s
"""


def test_calls_of_a_name_print_the_function_around_each_and_a_call_in_no_function_as_a_line(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    # The multi-line call counts on its first line; the comment and the string are not calls.
    assert answer("--callers", "target", "a.py", cwd=tmp_path) == (0, "a.py:25:top = target(3, 4)\n" + CALLER)


def test_a_method_is_matched_by_its_last_name_and_a_nested_call_counts_too(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    # `Thing().method()` holds two calls, of Thing and of method, both on line 16; one line gives one hit.
    assert answer("--callers", "method", "a.py", cwd=tmp_path) == (0, CALLER)
    assert answer("--callers", "Thing", "a.py", cwd=tmp_path) == (0, CALLER)


def test_a_name_without_a_call_gets_a_line_and_exit_1(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--callers", "nosuch", "a.py", cwd=tmp_path) == (1, "readdef: no call found: nosuch\n")
    # Of two names, the one without a call is named; the call of the other is printed, so the exit code is 0.
    assert answer("--callers", "target,nosuch", "a.py", cwd=tmp_path) == (
        0,
        "readdef: no call found: nosuch\na.py:25:top = target(3, 4)\n" + CALLER,
    )


def test_a_folder_is_searched_and_a_file_range_counts_only_its_lines(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.py").write_text("def other():\n    return target(5, 6)\n")
    assert answer("--callers", "target", ".", cwd=tmp_path) == (
        0,
        "a.py:25:top = target(3, 4)\n"
        + CALLER
        + """\
== sub/b.py:1-2
1:def other():
2:    return target(5, 6)
""",
    )
    # Only the call in lines 17-19 is in the range; the one on line 14 is not. The call in sub/b.py is outside
    # the given paths, and the output says so.
    assert answer("--callers", "target", "a.py:17-19", cwd=tmp_path) == (
        0,
        CALLER + "readdef: target has calls outside the given paths, in 1 file, such as sub/b.py (not printed)\n",
    )


def test_bad_use(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--callers", cwd=tmp_path) == (2, USAGE)
    # A path where a NAME belongs gets one line with an example, not the whole usage.
    assert answer("--callers", "a.py", cwd=tmp_path) == (
        2,
        'readdef: --callers needs a NAME, e.g. readdef --callers target a.py (MCP: "calls": ["target"])\n',
    )
    # A qualified name is taken as its last name: the match is by last name only.
    assert answer("--callers", "Thing.method", "a.py", cwd=tmp_path) == (0, CALLER)
    assert answer("--callers", "-e", "target", "a.py", cwd=tmp_path) == (2, USAGE)
    # Right after -e, --callers is the pattern, as any other word; the plain name it holds gets a suggestion.
    assert answer("-e", "--callers", "a.py", cwd=tmp_path) == (
        1,
        "readdef: no hit: --callers\nreaddef: not found: callers; near: caller a.py:13\n"
        + block("a.py", PYTHON, 13, 22).replace("\n", " (not found: callers; showing caller)\n", 1),
    )


LONG = """\
def target():
    pass


def caller():
    x = target()
"""
LONG += "".join(f"    y{n} = {n}\n" for n in range(40))
LONG += """    z = target()
    return x + z
"""


def test_a_long_function_is_printed_in_part(tmp_path):
    (tmp_path / "a.py").write_text(LONG)
    assert answer("--callers", "target", "a.py", cwd=tmp_path) == (
        0,
        """\
== a.py:5-48 excerpt, whole: a.py:5-48
5:def caller():
6:    x = target()
7:    y0 = 0
8:    y1 = 1
9:    y2 = 2
10:    y3 = 3
11:    y4 = 4
12:    y5 = 5
13:    y6 = 6
14:    y7 = 7
...
44:    y37 = 37
45:    y38 = 38
46:    y39 = 39
47:    z = target()
48:    return x + z
""",
    )


def test_the_size_limit_holds(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(LONG)
    code, out = capped("--callers", "target", "a.py", cwd=tmp_path, cap=300, monkeypatch=monkeypatch)
    assert code == 0
    assert len(out) <= 300


# One sample per language: a call of `target` in a function, and the word in a comment and a string outside any
# function, which are not calls. The comment prints nothing; a plain string of JavaScript, TypeScript, Kotlin and bash
# is read as code, so its line is listed apart from the calls. The whole output is compared.
SAMPLES = {
    "a.js": (
        """\
// target(9) in a comment
const s = "target(8) in a string";
function target(a) { return a; }
function caller() {
  return target(1) + obj.target(2);
}
""",
        """\
== a.js:4-6
4:function caller() {
5:  return target(1) + obj.target(2);
6:}
readdef: 1 line with target not listed as calls, imports included:
a.js:2:const s = "target(8) in a string";
""",
    ),
    "a.ts": (
        """\
// target(9) in a comment
const s = "target(8) in a string";
function target(a: number): number { return a; }
function caller(): number {
  const t = new Thing();
  return target(1) + t.method();
}
class Thing { method(): number { return 1; } }
""",
        """\
== a.ts:4-7
4:function caller(): number {
5:  const t = new Thing();
6:  return target(1) + t.method();
7:}
readdef: 1 line with target not listed as calls, imports included:
a.ts:2:const s = "target(8) in a string";
""",
    ),
    "a.tsx": (
        """\
// target(9) in a comment
const s = "target(8) in a string";
function target(a: number): number { return a; }
export function Widget() {
  return <div>{target(1)}</div>;
}
""",
        """\
== a.tsx:4-6
4:export function Widget() {
5:  return <div>{target(1)}</div>;
6:}
readdef: 1 line with target not listed as calls, imports included:
a.tsx:2:const s = "target(8) in a string";
""",
    ),
    "a.go": (
        """\
package p

// target(9) in a comment
const s = "target(8) in a string"
func target(a int) int { return a }
func caller() int {
	return target(1) + t.target(2)
}
""",
        """\
== a.go:6-8
6:func caller() int {
7:	return target(1) + t.target(2)
8:}
""",
    ),
    "a.rs": (
        """\
// target(9) in a comment
const S: &str = "target(8) in a string";
fn target(a: i32) -> i32 { a }
fn caller() -> i32 {
    target(1) + t.target(2)
}
""",
        """\
== a.rs:4-6
4:fn caller() -> i32 {
5:    target(1) + t.target(2)
6:}
""",
    ),
    "A.java": (
        """\
class A {
    // target(9) in a comment
    String s = "target(8) in a string";
    static int target(int a) { return a; }
    int caller() {
        return target(1) + this.target(2);
    }
}
""",
        """\
== A.java:5-7
5:    int caller() {
6:        return target(1) + this.target(2);
7:    }
""",
    ),
    "a.c": (
        """\
/* target(9) in a comment */
const char *s = "target(8) in a string";
static int target(int a) { return a; }
int caller(void) {
    return target(1);
}
""",
        """\
== a.c:4-6
4:int caller(void) {
5:    return target(1);
6:}
""",
    ),
    "a.cpp": (
        """\
// target(9) in a comment
const char *s = "target(8) in a string";
namespace ns { int target(int a) { return a; } }
template <typename T> int target(T a) { return a; }
int caller() {
    return ns::target(1) + target<int>(2);
}
""",
        """\
== a.cpp:5-7
5:int caller() {
6:    return ns::target(1) + target<int>(2);
7:}
""",
    ),
    "a.kt": (
        """\
// target(9) in a comment
const val s = "target(8) in a string"
fun target(a: Int): Int = a
fun caller(): Int {
    return target(1) + t.target(2)
}
""",
        """\
== a.kt:4-6
4:fun caller(): Int {
5:    return target(1) + t.target(2)
6:}
readdef: 1 line with target not listed as calls, imports included:
a.kt:2:const val s = "target(8) in a string"
""",
    ),
    "a.sh": (
        """\
#!/bin/bash
# target 9 in a comment
s="target 8 in a string"
target() { echo "$1"; }
caller() {
  target 1
}
""",
        """\
== a.sh:5-7
5:caller() {
6:  target 1
7:}
readdef: 1 line with target not listed as calls, imports included:
a.sh:3:s="target 8 in a string"
""",
    ),
}


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_one_language(name, tmp_path):
    source, expected = SAMPLES[name]
    (tmp_path / name).write_text(source)
    assert answer("--callers", "target", name, cwd=tmp_path) == (0, expected)


def test_a_constructor_counts_as_a_call(tmp_path):
    (tmp_path / "A.java").write_text(
        "class A {\n"
        "    Object z = new Thing();\n"
        "    A() {\n"
        "        Object w = new Outer.Thing();\n"
        "    }\n"
        "}\n"
        "class Thing {}\n"
    )
    # A field initializer is in no function: it prints as path:line:text. A qualified type matches by its last name.
    assert answer("--callers", "Thing", "A.java", cwd=tmp_path) == (
        0,
        """\
A.java:2:    Object z = new Thing();
== A.java:3-5
3:    A() {
4:        Object w = new Outer.Thing();
5:    }
""",
    )


def test_a_define_in_c_is_no_call(tmp_path):
    (tmp_path / "a.c").write_text("#define target 1\nint caller(void) {\n    return 0;\n}\n")
    said = "readdef: no call found: target; defined at a.c:1, not called or referenced in the searched files\n"
    assert answer("--callers", "target", "a.c", cwd=tmp_path) == (1, said)


def test_a_call_through_a_macro_in_rust_is_not_seen(tmp_path):
    (tmp_path / "a.rs").write_text(
        "macro_rules! t { () => { target(1) } }\n"
        "fn caller() -> i32 {\n"
        "    t!();\n"
        "    target(2)\n"
        "}\n"
        "fn target(a: i32) -> i32 { a }\n"
    )
    # `t!()` is a macro invocation, not a call expression; the call inside the macro is not read either, and its
    # line is listed apart from the calls.
    assert answer("--callers", "target", "a.rs", cwd=tmp_path) == (
        0,
        """\
== a.rs:2-5
2:fn caller() -> i32 {
3:    t!();
4:    target(2)
5:}
readdef: 1 line with target not listed as calls, imports included:
a.rs:1:macro_rules! t { () => { target(1) } }
""",
    )


def test_a_folder_with_a_plain_name_after_the_names_is_a_path(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "a.py").write_text("def target():\n    pass\n\n\ntarget()\n")
    assert answer("--callers", "target", "sub", cwd=tmp_path) == (0, "sub/a.py:5:target()\n")


def test_call_lines_prints_one_line_per_call_and_nothing_around_them(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    # The multi-line call counts on its first line; the comment and the string are not calls. The calls in
    # `caller` are named by it; the one at module level keeps the bare path:line:text.
    assert answer("--call-lines", "target", "a.py", cwd=tmp_path) == (
        0,
        "a.py:14: caller:     x = target(1, 2)\na.py:17: caller:     w = target(\na.py:25:top = target(3, 4)\n",
    )


def test_call_lines_matches_a_method_by_its_last_name_and_one_line_gives_one_hit(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    # `Thing().method()` holds two calls on one line; one line gives one hit, named by the function around it.
    assert answer("--call-lines", "method", "a.py", cwd=tmp_path) == (0, "a.py:16: caller:     z = Thing().method()\n")
    assert answer("--call-lines", "Thing", "a.py", cwd=tmp_path) == (0, "a.py:16: caller:     z = Thing().method()\n")


def test_call_lines_skips_rust_macro_bodies_and_go_generic_calls(tmp_path):
    (tmp_path / "a.rs").write_text(
        'fn target() {}\nfn caller() {\n    target();\n    let v = vec![target()];\n    println!("{}", target());\n}\n'
    )
    # A call inside a macro invocation's token tree is not a call expression.
    assert answer("--call-lines", "target", "a.rs", cwd=tmp_path) == (
        0,
        "a.rs:3: caller:     target();\n"
        "readdef: 2 lines with target not listed as calls, imports included:\n"
        "a.rs:4: caller:     let v = vec![target()];\n"
        'a.rs:5: caller:     println!("{}", target());\n',
    )
    (tmp_path / "b.go").write_text(
        "package main\n\n"
        "func target[T any](x T) T { return x }\n\n"
        "func caller() {\n    target(1)\n    target[int](2)\n}\n"
    )
    # A generic call f[int](x) wraps the name in an index expression, which the call rule does not match.
    # The calls in a.rs are outside the given path, and the output says so.
    assert answer("--call-lines", "target", "b.go", cwd=tmp_path) == (
        0,
        "b.go:6: caller:     target(1)\n"
        "readdef: 1 line with target not listed as calls, imports included:\n"
        "b.go:7: caller:     target[int](2)\n"
        "readdef: target has calls outside the given paths, in 1 file, such as a.rs (not printed)\n",
    )


def test_call_lines_suggests_the_near_defined_names_for_a_name_without_a_call(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    # A name that is not defined gets what a name lookup suggests for it.
    assert answer("--call-lines", "targett", "a.py", cwd=tmp_path) == (
        1,
        "readdef: no call found: targett; near: target a.py:4\n"
        + block("a.py", PYTHON, 4, 5).replace("\n", " (not found: targett; showing target)\n", 1),
    )
    # A name that is defined but never called gets the plain line, as --callers prints it.
    said = "readdef: no call found: caller; defined at a.py:13, not called or referenced in the searched files\n"
    assert answer("--call-lines", "caller", "a.py", cwd=tmp_path) == (1, said)


def test_call_lines_of_several_names_names_each_without_a_call(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--call-lines", "target,nosuch", "a.py", cwd=tmp_path) == (
        0,
        "readdef: no call found: nosuch\n"
        "a.py:14: caller:     x = target(1, 2)\n"
        "a.py:17: caller:     w = target(\n"
        "a.py:25:top = target(3, 4)\n",
    )


def test_call_lines_searches_a_folder_and_counts_only_the_lines_of_a_range(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.py").write_text("def other():\n    return target(5, 6)\n")
    assert answer("--call-lines", "target", ".", cwd=tmp_path) == (
        0,
        "a.py:14: caller:     x = target(1, 2)\n"
        "a.py:17: caller:     w = target(\n"
        "a.py:25:top = target(3, 4)\n"
        "sub/b.py:2: other:     return target(5, 6)\n",
    )
    # Only the call in lines 17-19 is in the range; the ones on lines 14 and 25 are not. The call in sub/b.py is
    # outside the given paths, and the output says so.
    assert answer("--call-lines", "target", "a.py:17-19", cwd=tmp_path) == (
        0,
        "a.py:17: caller:     w = target(\n"
        "readdef: target has calls outside the given paths, in 1 file, such as sub/b.py (not printed)\n",
    )


def test_call_lines_bad_use(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--call-lines", cwd=tmp_path) == (2, USAGE)
    assert answer("--call-lines", "a.py", cwd=tmp_path) == (
        2,
        'readdef: --call-lines needs a NAME, e.g. readdef --call-lines target a.py (MCP: "calls": ["target"])\n',
    )
    # A qualified name is taken as its last name: the match is by last name only.
    assert answer("--call-lines", "Thing.method", "a.py", cwd=tmp_path) == (
        0,
        "a.py:16: caller:     z = Thing().method()\n",
    )
    assert answer("--call-lines", "-e", "target", "a.py", cwd=tmp_path) == (2, USAGE)
    # Right after -e, --call-lines is the pattern, as any other word.
    assert answer("-e", "--call-lines", "a.py", cwd=tmp_path) == (1, "readdef: no hit: --call-lines\n")


def test_call_lines_keeps_the_size_limit(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("def target():\n    pass\n\n\n" + "".join(f"x{n} = target()\n" for n in range(50)))
    code, out = capped("--call-lines", "target", "a.py", cwd=tmp_path, cap=600, monkeypatch=monkeypatch)
    assert code == 0
    assert len(out) <= 600
    assert "readdef: over 600 characters; hit lines not printed" in out


def test_call_lines_names_the_innermost_function_and_leaves_a_call_in_none_bare(tmp_path):
    (tmp_path / "a.py").write_text(
        "def target():\n"
        "    pass\n"
        "\n"
        "class Thing:\n"
        "    level = target()\n"
        "\n"
        "def outer():\n"
        "    a = target()\n"
        "    def inner():\n"
        "        return target()\n"
        "    return a + inner()\n"
        "\n"
        "lam = lambda: target()\n"
        "top = target()\n"
    )
    # The call in `inner` is named by the innermost function, not by `outer`, which --callers prints it in; a
    # call at class level, in a lambda and at module level is in no function and keeps the bare path:line:text.
    assert answer("--call-lines", "target", "a.py", cwd=tmp_path) == (
        0,
        "a.py:5:    level = target()\n"
        "a.py:8: outer:     a = target()\n"
        "a.py:10: inner:         return target()\n"
        "a.py:13:lam = lambda: target()\n"
        "a.py:14:top = target()\n",
    )


def test_call_lines_leaves_a_field_initializer_bare_and_names_a_constructor(tmp_path):
    (tmp_path / "A.java").write_text(
        "class A {\n"
        "    Object z = new Thing();\n"
        "    A() {\n"
        "        Object w = new Outer.Thing();\n"
        "    }\n"
        "}\n"
        "class Thing {}\n"
    )
    # As --callers prints them: the field initializer is in no function, the call in the constructor is named
    # by it, after the class, as its name node is.
    assert answer("--call-lines", "Thing", "A.java", cwd=tmp_path) == (
        0,
        "A.java:2:    Object z = new Thing();\nA.java:4: A:         Object w = new Outer.Thing();\n",
    )


def test_call_lines_prints_a_name_a_lookup_finds_again_in_every_language(tmp_path):
    sources = {
        "a.py": "def target():\n    pass\n\n\ndef caller():\n    return target()\n",
        "a.js": "function target() {}\nfunction caller() {\n    return target();\n}\n",
        "a.ts": "function target(): number {\n    return 1;\n}\nfunction caller(): number {\n    return target();\n}\n",
        "a.tsx": "function target() {}\nexport function caller() {\n    return target();\n}\n",
        "a.go": "package p\n\nfunc target() {}\n\nfunc caller() {\n\ttarget()\n}\n",
        "a.rs": "fn target() {}\nfn caller() {\n    target();\n}\n",
        "A.java": "class A {\n    void target() {}\n    void caller() {\n        target();\n    }\n}\n",
        "a.kt": "fun target() {}\nfun caller() {\n    target()\n}\n",
        "a.c": "void target(void) {}\nvoid caller(void) {\n    target();\n}\n",
        "a.cpp": "void target() {}\nvoid caller() {\n    target();\n}\n",
        "a.sh": "target() {\n    :\n}\n\ncaller() {\n    target\n}\n",
    }
    for name, source in sources.items():
        (tmp_path / name).write_text(source)
        code, out = answer("--call-lines", "target", name, cwd=tmp_path)
        assert code == 0, name
        # One hit, in `caller`: path:line: caller: text. The name between the colons looks up again.
        hit = out.strip()
        rest = hit.split(":", 2)[2]
        shown = rest.split(": ", 1)[0]
        assert shown.strip() == "caller", name
        assert answer(shown.strip(), name, cwd=tmp_path)[0] == 0, name


# A callee qualified at any depth or with template arguments nests its last name inside qualified_identifier,
# template_function and template_method nodes; the call rules recurse through them down to the bare name.
SHAPES_CPP = """\
// target(9) in a comment
namespace ns { template <typename T> int target(T a) { return a; } }
namespace a { namespace b { template <typename T> int target(T a) { return a; } } }
struct S { template <typename T> int target(T a) { return a; } };
const char *s = "target(8) in a string";
int caller(S& r, S* p) {
    auto w = target(1);
    auto x = ns::target(2);
    auto y = a::b::target(3);
    auto z = ns::target<int>(4);
    auto u = a::b::target<int>(5);
    auto v = r.target<int>(6);
    auto t = p->target<int>(7);
    return w + x + y + z + u + v + t;
}
"""

# A header in the style of fmt: macros the grammar reads poorly around a template definition, and calls whose
# callee is qualified and templated.
MACRO_HEADER_H = """\
#define FMT_INLINE inline
#define FMT_CONSTEXPR constexpr

namespace fmt {
template <typename T>
FMT_CONSTEXPR auto format_to(T out, int v) -> T {
  return out;
}
}  // namespace fmt

// fmt::format_to(out, 1) in a comment
int caller() {
  auto a = fmt::format_to(0, 1);
  auto b = fmt::format_to<int>(0, 2);
  return a + b;
}
"""

# Rust wraps a turbofished callee in a generic_function node.
TURBO_RS = """\
// target(9) in a comment
mod ns { pub fn target<T>(a: T) -> T { a } }
struct S;
impl S { fn target<T>(&self, a: T) -> T { a } }
fn caller(s: &S) -> i32 {
    let a = target(1);
    let b = ns::target(2);
    let c = target::<i32>(3);
    let d = ns::target::<i32>(4);
    let e = s.target::<i32>(5);
    a + b + c + d + e
}
fn target<T>(a: T) -> T { a }
"""


def test_call_lines_of_qualified_and_templated_callees(tmp_path):
    (tmp_path / "a.cpp").write_text(SHAPES_CPP)
    # Every callee shape is a call: plain, qualified at any depth, templated, and a templated member.
    # The comment, the string and the definitions are not calls and print nothing. Every call is in `caller`.
    assert answer("--call-lines", "target", "a.cpp", cwd=tmp_path) == (
        0,
        """\
a.cpp:7: caller:     auto w = target(1);
a.cpp:8: caller:     auto x = ns::target(2);
a.cpp:9: caller:     auto y = a::b::target(3);
a.cpp:10: caller:     auto z = ns::target<int>(4);
a.cpp:11: caller:     auto u = a::b::target<int>(5);
a.cpp:12: caller:     auto v = r.target<int>(6);
a.cpp:13: caller:     auto t = p->target<int>(7);
""",
    )


def test_call_lines_of_a_templated_callee_in_a_macro_heavy_header(tmp_path):
    (tmp_path / "a.h").write_text(MACRO_HEADER_H)
    assert answer("--call-lines", "format_to", "a.h", cwd=tmp_path) == (
        0,
        "a.h:13: caller:   auto a = fmt::format_to(0, 1);\na.h:14: caller:   auto b = fmt::format_to<int>(0, 2);\n",
    )
    # --callers shares the rules: the function around the calls prints whole.
    assert answer("--callers", "format_to", "a.h", cwd=tmp_path) == (
        0,
        """\
== a.h:11-16
11:// fmt::format_to(out, 1) in a comment
12:int caller() {
13:  auto a = fmt::format_to(0, 1);
14:  auto b = fmt::format_to<int>(0, 2);
15:  return a + b;
16:}
""",
    )


def test_call_lines_of_turbofished_callees(tmp_path):
    (tmp_path / "a.rs").write_text(TURBO_RS)
    # Plain, qualified and member callees, each also with a turbofish; the comment and definitions print nothing.
    # Every call is in `caller`.
    assert answer("--call-lines", "target", "a.rs", cwd=tmp_path) == (
        0,
        """\
a.rs:6: caller:     let a = target(1);
a.rs:7: caller:     let b = ns::target(2);
a.rs:8: caller:     let c = target::<i32>(3);
a.rs:9: caller:     let d = ns::target::<i32>(4);
a.rs:10: caller:     let e = s.target::<i32>(5);
""",
    )


@pytest.mark.parametrize("path", ["src", "src/", "src/*.py", "src/a.py"])
def test_a_path_before_the_flag_limits_the_calls_and_is_not_printed(tmp_path, path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("def helper():\n    pass\n\n\ndef user():\n    helper()\n")
    (tmp_path / "other.py").write_text("def more():\n    helper()\n")
    for flag in ("--callers", "--call-lines"):
        code, out = after = answer(flag, "helper", path, cwd=tmp_path)
        if path == "src":  # spelled as a name could be: it is said how it was taken
            after = code, f"readdef: src is a folder, not looked up as a name: calls are searched in it\n{out}"
        assert answer(path, flag, "helper", cwd=tmp_path) == after
        assert "pass" not in after[1] and "def more" not in after[1], after
    code, out = answer("user", path, "--call-lines", "helper", cwd=tmp_path)
    assert code == 0
    assert "5:def user():" in out and "src/a.py:6: user:     helper()\n" in out and "def more" not in out, out


def test_call_lines_cuts_a_long_line_around_the_first_call_on_it(tmp_path):
    one = 'x = "%s"; target(1); target("%s")' % ("é" * 300, "b" * 300)
    split = 'y = ["%s", thing' % ("c" * 300)  # the name of this call is on the next line
    (tmp_path / "a.py").write_text(f"{one}\n{split}\n    .target()]\n", encoding="utf-8")
    first, second = one.index("target") - 100, split.index("thing") - 100
    expected = f"a.py:1:[cut] {one[first : first + 200]} [cut]\na.py:2:[cut] {split[second:]}\n"
    assert answer("--call-lines", "target", "a.py", cwd=tmp_path) == (0, expected)


def test_a_reference_far_along_a_long_line_is_shown_for_each_name_without_a_call(tmp_path):
    imported = "from elsewhere import %starget, other" % ("a, " * 100)  # still seen as an import
    passed = 'register(other, "%s", target)' % ("b" * 300)
    (tmp_path / "a.py").write_text(f"{imported}\n{passed}\n")
    out = answer("--call-lines", "target,other", "a.py", cwd=tmp_path)[1]
    said = "referenced without a call:\na.py:2:"
    assert f"target; {said}[cut] {passed[passed.index('target') - 100 :]}\n" in out
    assert f"other; {said}{passed[:200]} [cut]\n" in out


@pytest.mark.parametrize("mode", ["--call-lines", "--callers"])
def test_a_name_that_is_never_called_lists_the_lines_that_refer_to_it(tmp_path, mode):
    passed = "".join(f"    register(on_pong)  # {n}\n" for n in range(11))
    (tmp_path / "a.py").write_text(f"from b import on_pong\n\n\ndef setup():\n{passed}\n\nsetup()\n")
    (tmp_path / "test_a.py").write_text("register(on_pong)\n")
    code, out = answer(mode, "on_pong", ".", cwd=tmp_path)
    assert code == 0
    listed = [f"a.py:{5 + n}: setup:     register(on_pong)  # {n}" for n in range(10)]
    # Source files come before tests, and lines that only import the name last.
    said = ["readdef: no call found: on_pong; referenced without a call:", *listed]
    assert out == "\n".join([*said, "readdef: 3 more references to on_pong not printed"]) + "\n"


def test_the_references_of_a_name_come_after_the_calls_of_another(tmp_path):
    (tmp_path / "a.py").write_text("LIMIT = 3\n\n\ndef run():\n    return LIMIT\n\n\nrun()\n")
    expected = (
        "a.py:8:run()\nreaddef: no call found: LIMIT; referenced without a call:\na.py:5: run:     return LIMIT\n"
    )
    assert answer("--call-lines", "LIMIT,run", "a.py", cwd=tmp_path) == (0, expected)


# The TypeScript grammar reads type arguments after an operator as a call of the whole: `await send<T>(1)` calls
# `await send`. Each line is one statement, and all but the last three call `send`.
WRAPPED = """\
await send<T>(1);
await client.send<T>(2);
!send<T>(3);
!!send<T>(4);
typeof send<T>(5);
void send<T>(6);
delete send<T>(7);
-send<T>(8);
!await send<T>(9);
a + send<T>(10);
a ?? await send<T>(11);
x = y && !await a.b.send<T>(12);
++send<T>(13);
send!(14);
send!!(15);
send!<T>(16);
await send!<T>(17);
a.send!(18);
a + send!<T>(19);
(send as any)(20);
(a.send as any)(21);
(send satisfies F)(22);
((send as unknown) as F)(23);
(send)(24);
(send!)(25);
(await send)<T>(26);
new (send as any)(27);
await send(other!, await other<T>(28));
other(send)(29);
send(x)!(30);
"""


@pytest.mark.parametrize("suffix", ["ts", "tsx"])
def test_a_typescript_call_is_listed_with_what_the_grammar_puts_around_its_name(tmp_path, suffix):
    (tmp_path / f"a.{suffix}").write_text(WRAPPED)
    lines = WRAPPED.splitlines()
    listed = [n for n in range(1, len(lines) + 1) if n != 29]  # line 29 passes send, and calls what other() gives
    expected = "".join(f"a.{suffix}:{n}:{lines[n - 1]}\n" for n in listed)
    expected += f"readdef: 1 line with send not listed as calls, imports included:\na.{suffix}:29:{lines[28]}\n"
    assert answer("--call-lines", "send", f"a.{suffix}", cwd=tmp_path) == (0, expected)


def test_a_javascript_call_of_a_name_in_parentheses_is_listed(tmp_path):
    (tmp_path / "a.js").write_text("(send)(1);\n(client.send)(2);\nother(send)(3);\n")
    assert answer("--call-lines", "send", "a.js", cwd=tmp_path) == (
        0,
        "a.js:1:(send)(1);\na.js:2:(client.send)(2);\n"
        "readdef: 1 line with send not listed as calls, imports included:\na.js:3:other(send)(3);\n",
    )


def test_a_java_constructor_with_type_arguments_is_a_call(tmp_path):
    made = [
        "new Thing<>();",
        "new Thing<String>();",
        "new Outer.Thing<>();",
        "new a.b.Thing<Map<K, V>>() {};",
        "new Box<Thing>();",  # a Box, not a Thing
        "new Thing<String>.Part();",  # a Part
        "outer.new Thing<>();",
    ]
    (tmp_path / "A.java").write_text("class A {\n  void f() {\n    " + "\n    ".join(made) + "\n  }\n}\n")
    expected = "".join(f"A.java:{n}: f:     {made[n - 3]}\n" for n in (3, 4, 5, 6, 9))
    expected += "readdef: 2 lines with Thing not listed as calls, imports included:\n"
    expected += "".join(f"A.java:{n}: f:     {made[n - 3]}\n" for n in (7, 8))
    assert answer("--call-lines", "Thing", "A.java", cwd=tmp_path) == (0, expected)


def test_a_cpp_new_expression_is_a_call(tmp_path):
    made = [
        "new Thing();",
        "new Thing;",
        "new Thing<int>();",
        "new ns::Thing();",
        "new a::b::Thing<int>{1};",
        "new ::Thing();",
        "new (buffer) Thing(1);",
        "new Thing[3];",
        "new Box<Thing>();",  # a Box, not a Thing
        "new Thing::Part();",  # a Part
    ]
    (tmp_path / "a.cc").write_text("void f() {\n  " + "\n  ".join(made) + "\n}\n")
    expected = "".join(f"a.cc:{n}: f:   {made[n - 2]}\n" for n in range(2, 10))
    expected += "readdef: 2 lines with Thing not listed as calls, imports included:\n"
    expected += "".join(f"a.cc:{n}: f:   {made[n - 2]}\n" for n in (10, 11))
    assert answer("--call-lines", "Thing", "a.cc", cwd=tmp_path) == (0, expected)


PASSED = """\
from mod import send


def send(x):
    return x


def f(queue):
    send(1)
    queue.put(send)
    # send in a comment
    return "send in a string"


HANDLERS = [send]
"""


def test_the_lines_that_have_a_called_name_otherwise_are_listed_after_its_calls(tmp_path):
    (tmp_path / "a.py").write_text(PASSED)
    # Not the call, the definition, the comment or the string; the import last.
    also = (
        "readdef: 3 lines with send not listed as calls, imports included:\n"
        "a.py:10: f:     queue.put(send)\n"
        "a.py:15:HANDLERS = [send]\n"
        "a.py:1:from mod import send\n"
    )
    assert answer("--call-lines", "send", "a.py", cwd=tmp_path) == (0, "a.py:9: f:     send(1)\n" + also)
    assert answer("--callers", "send", "a.py", cwd=tmp_path) == (0, block("a.py", PASSED, 8, 12) + also)


@pytest.mark.parametrize("others", [10, 11])
def test_more_than_ten_other_lines_of_a_called_name_are_counted_with_one_of_them(tmp_path, others):
    lines = ["send(0)", *[f"queue{n}.put(send)" for n in range(others)]]
    (tmp_path / "a.py").write_text("\n".join(lines) + "\n")
    if others == 10:
        also = "readdef: 10 lines with send not listed as calls, imports included:\n"
        also += "".join(f"a.py:{n}:{lines[n - 1]}\n" for n in range(2, 12))
    else:
        also = "readdef: 11 lines with send not listed as calls, imports included, such as a.py:2\n"
    assert answer("--call-lines", "send", "a.py", cwd=tmp_path) == (0, "a.py:1:send(0)\n" + also)


def test_the_name_of_a_call_of_several_lines_is_no_other_line(tmp_path):
    # The call starts on line 2 and is listed there; its name is on line 3, after characters of two and four bytes.
    (tmp_path / "a.py").write_text('def f(client):\n    return (client\n            ["\u00e9\U0001f600"].send(1))\n')
    assert answer("--call-lines", "send", "a.py", cwd=tmp_path) == (0, "a.py:2: f:     return (client\n")


def test_each_name_of_one_search_has_its_own_other_lines(tmp_path):
    (tmp_path / "a.py").write_text("send(1)\nqueue.put(send)\nqueue.put(stop)\n")
    assert answer("--call-lines", "send,stop", "a.py", cwd=tmp_path) == (
        0,
        "a.py:1:send(1)\n"
        "readdef: no call found: stop; referenced without a call:\n"
        "a.py:3:queue.put(stop)\n"
        "readdef: 1 line with send not listed as calls, imports included:\n"
        "a.py:2:queue.put(send)\n",
    )


def test_no_other_lines_are_listed_after_a_call_list_that_is_cut(tmp_path, monkeypatch):
    calls = "".join(f"send({n})\n" for n in range(300))
    (tmp_path / "a.py").write_text(calls + "queue.put(send)\n")
    # Cut by size.
    _, out = capped("--call-lines", "send", "a.py", cwd=tmp_path, cap=300, monkeypatch=monkeypatch)
    assert "not listed as calls" not in out
    monkeypatch.delenv("READDEF_MAX_CHARS")
    # Cut by --callers, which over 250 lines counts the hits past the first 50 instead of printing them.
    code, out = answer("--callers", "send", "a.py", cwd=tmp_path)
    assert "hits left out: 250" in out
    assert "not listed as calls" not in out
    # Whole with --call-lines: there the other line follows.
    code, out = answer("--call-lines", "send", "a.py", cwd=tmp_path)
    assert (code, out.splitlines()[-2:]) == (
        0,
        ["readdef: 1 line with send not listed as calls, imports included:", "a.py:301:queue.put(send)"],
    )


def test_the_other_lines_take_only_the_room_that_the_calls_leave_under_the_limit(tmp_path, monkeypatch):
    body = "".join(f"    v{n} = {n}  # {'x' * 100}\n" for n in range(12))
    others = "".join(f"keep{n} = [send]  # {'y' * 100}\n" for n in range(10))
    (tmp_path / "a.py").write_text(f"def g():\n{body}    send()\n\n\n{others}")
    # No room for the ten lines beside the block of the call: one line stands for them.
    code, out = capped("--callers", "send", "a.py", cwd=tmp_path, cap=3000, monkeypatch=monkeypatch)
    assert code == 0 and "    send()\n" in out and "over 3000" not in out, out
    assert out.endswith("\nreaddef: 10 lines with send not listed as calls, imports included, such as a.py:17\n"), out
    # No room for that line either.
    code, out = capped("--callers", "send", "a.py", cwd=tmp_path, cap=2000, monkeypatch=monkeypatch)
    assert code == 0 and "    send()\n" in out and "over 2000" not in out, out
    assert "not listed as calls" not in out, out


def test_the_other_lines_follow_a_list_of_more_than_50_calls_that_is_whole(tmp_path):
    (tmp_path / "a.py").write_text("".join(f"send({n})\n" for n in range(60)) + "queue.put(send)\n")
    code, out = answer("--callers", "send", "a.py", cwd=tmp_path)
    assert (code, out.splitlines()[-3:]) == (
        0,
        [
            "a.py:60:send(59)",
            "readdef: 1 line with send not listed as calls, imports included:",
            "a.py:61:queue.put(send)",
        ],
    )


def test_a_cpp_new_of_an_elaborated_type_is_a_call(tmp_path):
    (tmp_path / "a.cc").write_text("void f() {\n  new struct Thing();\n  new class Thing;\n}\n")
    assert answer("--call-lines", "Thing", "a.cc", cwd=tmp_path) == (
        0,
        "a.cc:2: f:   new struct Thing();\na.cc:3: f:   new class Thing;\n",
    )


def test_the_other_lines_leave_room_for_every_name_with_calls_outside_the_paths(tmp_path, monkeypatch):
    names = [f"send{n:02}" for n in range(12)]
    calls = "".join(f"{name}()\n" for name in names)
    others = "".join(f"keep{n} = [{name}]  # {'y' * 60}\n" for n, name in enumerate(names))
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "a.py").write_text(calls + others)
    (tmp_path / "outer.py").write_text(calls)
    code, out = capped("--call-lines", ",".join(names), "sub", cwd=tmp_path, cap=2200, monkeypatch=monkeypatch)
    assert code == 0 and "over 2200" not in out, out
    assert out.count("has calls outside the given paths") == 12, out
    lines = out.splitlines()
    for at, line in enumerate(lines):
        if line.endswith("imports included:"):
            assert lines[at + 1].startswith("sub/a.py:"), out
