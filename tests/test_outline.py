"""readdef --outline: the definitions of each file, with their line ranges and headers, without their bodies."""

import sys

import pytest
from helpers import USAGE, answer, capped

PYTHON = """\
import os

CONSTANT = 1


def parse_args(argv):
    return argv


class Config:
    def __init__(self):
        pass

    def load(self):
        def inner():
            pass
        return inner
"""

PYTHON_OUTLINE = """\
a.py:6-7 def parse_args(argv):
a.py:10-17 class Config:
a.py:11-12   def __init__(self):
a.py:14-17   def load(self):
a.py:15-16     def inner():
"""


def test_a_python_class_with_its_methods_and_a_nested_function(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    # CONSTANT is a variable, not a definition; a method stands under its class, a nested function under its method.
    assert answer("--outline", "a.py", cwd=tmp_path) == (0, PYTHON_OUTLINE)


TYPESCRIPT = """\
interface Shape {
  area(): number;
}
type Alias = number;
export class Base {
  area(): number {
    return 1;
  }
}
const arrow = () => 1;
"""

GO = """\
package p

func Plain() {}
type Frame struct{}
func (f Frame) Method() {}
type Reader interface {
	Read() error
}
"""

RUST = """\
fn plain() {}
struct Frame;
trait Shape {
    fn area(&self) -> u32;
}
"""

C = """\
#define LIMIT 1
struct frame {
    int n;
};
static char *
pointer(void) {
    return 0;
}
"""

SHELL = """\
plain() {
    echo hi
}
function other {
    :
}
"""


@pytest.mark.parametrize(
    ("file", "source", "outline"),
    [
        (
            "a.ts",
            TYPESCRIPT,
            """\
a.ts:1-3 interface Shape {
a.ts:2   area(): number;
a.ts:4 type Alias = number;
a.ts:5-9 export class Base {
a.ts:6-8   area(): number {
a.ts:10 const arrow = () => 1;
""",
        ),
        (
            "a.go",
            GO,
            """\
a.go:3 func Plain() {}
a.go:4 type Frame struct{}
a.go:5 func (f Frame) Method() {}
a.go:6-8 type Reader interface {
a.go:7   Read() error
""",
        ),
        (
            "a.rs",
            RUST,
            """\
a.rs:1 fn plain() {}
a.rs:2 struct Frame;
a.rs:3-5 trait Shape {
a.rs:4   fn area(&self) -> u32;
""",
        ),
        (
            "a.c",
            C,
            """\
a.c:1 #define LIMIT 1
a.c:2-4 struct frame {
a.c:5-8 static char * pointer(void) {
""",
        ),
        (
            "a.sh",
            SHELL,
            """\
a.sh:1-3 plain() {
a.sh:4-6 function other {
""",
        ),
    ],
)
def test_the_definitions_of_one_file_per_language(tmp_path, file, source, outline):
    (tmp_path / file).write_text(source)
    assert answer("--outline", file, cwd=tmp_path) == (0, outline)


DECORATED = """\
import functools


@functools.cache
def cached(x: int) -> int:
    return x


class C:
    @property
    def name(self):
        return "x"

    @final
    @property
    @override
    def state(self) -> str:
        return "s"

    @staticmethod
    def make(a, b: str = "y"):
        return a

    @classmethod
    def from_thing(cls, thing):
        return cls()

    @dec(
        1,
    )
    def decorated(self, q):
        return q
"""


def test_only_the_decorators_that_change_the_call_are_kept(tmp_path):
    (tmp_path / "a.py").write_text(DECORATED)
    # @property, @staticmethod and @classmethod change how the definition is called and stay; @functools.cache,
    # @final, @override and a decorator with arguments do not and go, also over several lines.
    assert answer("--outline", "a.py", cwd=tmp_path) == (
        0,
        """\
a.py:4-6 def cached(x: int) -> int:
a.py:9-32 class C:
a.py:10-12   @property def name(self):
a.py:14-18   @property def state(self) -> str:
a.py:20-22   @staticmethod def make(a, b: str = "y"):
a.py:24-26   @classmethod def from_thing(cls, thing):
a.py:28-32   def decorated(self, q):
""",
    )


MULTILINE = """\
def multi(
    self,
    a: int,
    b: str = "x",
) -> bool:
    return True


async def afunc(x):
    return x


def oneliner(): return 1


type Alias = list[int]


class WithBases(Base, metaclass=M):
    pass
"""


def test_a_header_over_several_lines_is_joined_to_one_without_the_body(tmp_path):
    (tmp_path / "a.py").write_text(MULTILINE)
    # The trailing comma of the parameter list goes; a one-liner keeps only its header; a type alias has no `:`.
    assert answer("--outline", "a.py", cwd=tmp_path) == (
        0,
        """\
a.py:1-6 def multi(self, a: int, b: str = "x") -> bool:
a.py:9-10 async def afunc(x):
a.py:13 def oneliner():
a.py:16 type Alias = list[int]
a.py:19-20 class WithBases(Base, metaclass=M):
""",
    )


ANNOTATED_JAVA = """\
public class Shape {
    @Override
    public String toString() {
        return "s";
    }

    @Deprecated
    public int area(
            int w,
            int h) {
        return w * h;
    }
}
"""

ATTRIBUTED_RUST = """\
#[derive(Debug)]
pub struct Frame {
    n: u32,
}

#[inline]
pub fn area(&self, w: u32) -> u32 {
    w
}
"""

MACRO_C = """\
#define A(x)          \\
    do {              \\
        g(x);         \\
    } while (0)
"""


@pytest.mark.parametrize(
    ("file", "source", "outline"),
    [
        (
            "a.java",
            ANNOTATED_JAVA,
            """\
a.java:1-13 public class Shape {
a.java:2-5   public String toString() {
a.java:7-12   public int area(int w, int h) {
""",
        ),
        (
            "a.rs",
            ATTRIBUTED_RUST,
            """\
a.rs:1-4 pub struct Frame {
a.rs:6-9 pub fn area(&self, w: u32) -> u32 {
""",
        ),
        (
            "a.c",
            MACRO_C,
            """\
a.c:1-4 #define A(x)
""",
        ),
    ],
)
def test_attributes_and_annotations_are_left_out_and_a_macro_gives_its_first_line(tmp_path, file, source, outline):
    (tmp_path / file).write_text(source)
    assert answer("--outline", file, cwd=tmp_path) == (0, outline)


COMMENTED_PY = """\
def f(
    a: int,  # the first
    # about b
    b: str = "x",
) -> None:  # tail
"""

COMMENTED_JS = """\
function g(
  a, // first
  b /* second */,
) {
"""


def test_a_header_holds_no_comment(tmp_path):
    """A comment inside a joined header read as if the later parameters were commented out."""
    (tmp_path / "a.py").write_text(COMMENTED_PY)
    (tmp_path / "a.js").write_text(COMMENTED_JS)
    assert answer("--outline", "a.py", cwd=tmp_path) == (
        0,
        """\
a.py:1-5 def f(a: int, b: str = "x") -> None:
""",
    )
    assert answer("--outline", "a.js", cwd=tmp_path) == (
        0,
        """\
a.js:1-4 function g(a, b) {
""",
    )


COMMENTED_OTHER = [
    (
        "a.go",
        """\
package p

func f(
	a int, // first
	b string /* second */,
) {
}
""",
        """\
a.go:3-7 func f(a int, b string) {
""",
    ),
    (
        "a.rs",
        """\
fn f(
    a: i32, // first
    b: &str, /* second */
) {
}
""",
        """\
a.rs:1-5 fn f(a: i32, b: &str) {
""",
    ),
    (
        "a.java",
        """\
public class S {
    @Override
    public String toString() { // tail
        return "s";
    }
}
""",
        """\
a.java:1-6 public class S {
a.java:2-5   public String toString() {
""",
    ),
    (
        "a.sh",
        """\
plain() {  # tail
    echo hi
}
""",
        """\
a.sh:1-3 plain() {
""",
    ),
    (
        "a.kt",
        """\
class K {
    fun m(
        a: Int, // first
        b: String /* second */
    ): Boolean {
        return true
    }
}
""",
        """\
a.kt:1-8 class K {
a.kt:2-7   fun m(a: Int, b: String): Boolean {
""",
    ),
]


@pytest.mark.parametrize(("file", "source", "outline"), COMMENTED_OTHER)
def test_a_header_holds_no_comment_in_other_languages(tmp_path, file, source, outline):
    (tmp_path / file).write_text(source)
    assert answer("--outline", file, cwd=tmp_path) == (0, outline)


def test_a_string_default_keeps_its_comment_marks(tmp_path):
    """A `#` or `//` inside a string is not a comment: the default stays whole, the real comment goes."""
    (tmp_path / "a.py").write_text("""\
def h(
    a="x # y",  # the default
    b='p // q',
) -> None:
""")
    (tmp_path / "a.js").write_text("""\
function k(
  a = "x // y", // the default
  b = 'p /* q */',
) {
""")
    (tmp_path / "a.c").write_text("""\
#define S "a // b" /* gone */
""")
    assert answer("--outline", "a.py", cwd=tmp_path) == (
        0,
        """\
a.py:1-4 def h(a="x # y", b='p // q') -> None:
""",
    )
    assert answer("--outline", "a.js", cwd=tmp_path) == (
        0,
        """\
a.js:1-4 function k(a = "x // y", b = 'p /* q */') {
""",
    )
    assert answer("--outline", "a.c", cwd=tmp_path) == (
        0,
        """\
a.c:1 #define S "a // b"
""",
    )


def test_a_bracket_and_comment_mark_inside_a_string_do_not_cut_the_header(tmp_path):
    (tmp_path / "a.py").write_text("""\
def f(a=") # (", b: int = 1) -> None:
    return b
""")
    assert answer("--outline", "a.py", cwd=tmp_path) == (
        0,
        """\
a.py:1-2 def f(a=") # (", b: int = 1) -> None:
""",
    )


MARKDOWN = """\
# Title

Intro.

## Setup

Text.

### Sub

More.

Underlined
----------

```sh
# not a heading
```
"""


def test_a_markdown_file_lists_its_headings_with_their_sections(tmp_path):
    (tmp_path / "a.md").write_text(MARKDOWN)
    # A heading's section runs to the next heading, as `readdef "# Title"` prints it; a # in a fence is no heading.
    assert answer("--outline", "a.md", cwd=tmp_path) == (
        0,
        """\
a.md:1-3 # Title
a.md:5-7   ## Setup
a.md:9-11     ### Sub
a.md:13-18   Underlined
""",
    )


def test_several_files_in_the_order_given(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    (tmp_path / "a.md").write_text(MARKDOWN)
    code, out = answer("--outline", "a.md", "a.py", cwd=tmp_path)
    assert code == 0
    assert out.startswith("a.md:1-3 # Title\n")
    assert "\na.py:6-7 def parse_args(argv):\n" in out


@pytest.mark.parametrize(
    "args",
    [
        (),
        ("sub",),
        ("parse_args", "a.py"),
        ("-e", "x", "a.py"),
        ("a.py:6",),
        ("a.py:6-7",),
    ],
)
def test_bad_use(tmp_path, args):
    (tmp_path / "a.py").write_text(PYTHON)
    (tmp_path / "sub").mkdir()
    assert answer("--outline", *args, cwd=tmp_path) == (2, USAGE)


def test_a_file_that_is_not_there_is_reported_and_the_others_are_outlined(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--outline", "missing.py", "a.py", cwd=tmp_path) == (
        2,
        "readdef: no such file or directory: missing.py\n" + PYTHON_OUTLINE,
    )


def test_a_glob_outlines_the_files_it_matches_and_one_matching_none_is_said(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.py").write_text(PYTHON)
    assert answer("--outline", "*.py", cwd=tmp_path) == (0, PYTHON_OUTLINE)
    assert answer("--outline", "sub/*.py", cwd=tmp_path) == (0, PYTHON_OUTLINE.replace("a.py", "sub/b.py"))
    assert answer("--outline", "nope*.py", "a.py", cwd=tmp_path) == (
        2,
        "readdef: no file matches: nope*.py\n" + PYTHON_OUTLINE,
    )
    assert answer("--outline", "nope*.py", cwd=tmp_path) == (2, "readdef: no file matches: nope*.py\n")
    # An existing file whose name holds glob characters wins over the glob; Windows has no such name.
    if sys.platform != "win32":
        (tmp_path / "we*ird.py").write_text(PYTHON)
        assert answer("--outline", "we*ird.py", cwd=tmp_path) == (0, PYTHON_OUTLINE.replace("a.py", "we*ird.py"))


def test_a_file_without_definitions_is_not_an_error_but_counts_as_not_found(tmp_path):
    (tmp_path / "a.py").write_text("CONSTANT = 1\n")
    (tmp_path / "empty.py").write_text("")
    assert answer("--outline", "a.py", cwd=tmp_path) == (1, "readdef: no definitions found in a.py\n")
    assert answer("--outline", "empty.py", cwd=tmp_path) == (1, "readdef: no definitions found in empty.py\n")


def test_a_file_of_a_type_without_a_rule_is_not_searched(tmp_path):
    (tmp_path / "a.txt").write_text("text\n")
    assert answer("--outline", "a.txt", cwd=tmp_path) == (
        2,
        "readdef: not searched: a.txt (file type not covered)\n",
    )


def test_the_size_limit_holds(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(PYTHON * 40)
    code, out = capped("--outline", "a.py", cwd=tmp_path, cap=1000, monkeypatch=monkeypatch)
    assert code == 0
    assert "readdef: over 1000 characters" in out


def test_the_same_file_twice_is_outlined_once(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    code, out = answer("--outline", "a.py", "./a.py", cwd=tmp_path)
    assert code == 0
    assert out.count("parse_args") == 1


def test_after_e_it_is_the_text_to_search_for(tmp_path):
    (tmp_path / "a.py").write_text('def flags():\n    return "--outline"\n')
    code, out = answer("-e", "--outline", "a.py", cwd=tmp_path)
    assert (code, "def flags" in out) == (0, True)
