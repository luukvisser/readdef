"""readdef --outline: the definitions of each file, with their line ranges and headers, without their bodies."""

import pytest
from helpers import answer, block, capped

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
== a.py
3 CONSTANT = 1
6-7 def parse_args(argv):
10-17 class Config:
11-12   def __init__(self):
14-17   def load(self):
15-16     def inner():
"""

PYTHON_NAMES = """\
== a.py
3 CONSTANT
6-7 parse_args
10-17 Config
11-12   __init__
14-17   load
15-16     inner
"""

# Enough definitions that the signatures pass a size limit the names still fit under.
MANY = "".join(f"def function_{i:02d}(alpha, beta):\n    return {i}\n\n\n" for i in range(30))


def test_a_python_class_with_its_methods_and_a_nested_function(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    # CONSTANT is a module variable, listed too; a method stands under its class, a nested function under its method.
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
== a.ts
1-3 interface Shape {
2   area(): number;
4 type Alias = number;
5-9 export class Base {
6-8   area(): number {
10 const arrow = () => 1;
""",
        ),
        (
            "a.go",
            GO,
            """\
== a.go
3 func Plain() {}
4 type Frame struct{}
5 func (f Frame) Method() {}
6-8 type Reader interface {
7   Read() error
""",
        ),
        (
            "a.rs",
            RUST,
            """\
== a.rs
1 fn plain() {}
2 struct Frame;
3-5 trait Shape {
4   fn area(&self) -> u32;
""",
        ),
        (
            "a.c",
            C,
            """\
== a.c
1 #define LIMIT 1
2-4 struct frame {
5-8 static char * pointer(void) {
""",
        ),
        (
            "a.sh",
            SHELL,
            """\
== a.sh
1-3 plain() {
4-6 function other {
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
== a.py
4-6 def cached(x: int) -> int:
9-32 class C:
10-12   @property def name(self):
14-18   @property def state(self) -> str:
20-22   @staticmethod def make(a, b: str = "y"):
24-26   @classmethod def from_thing(cls, thing):
28-32   def decorated(self, q):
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
== a.py
1-6 def multi(self, a: int, b: str = "x") -> bool:
9-10 async def afunc(x):
13 def oneliner():
16 type Alias = list[int]
19-20 class WithBases(Base, metaclass=M):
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
== a.java
1-13 public class Shape {
2-5   public String toString() {
7-12   public int area(int w, int h) {
""",
        ),
        (
            "a.rs",
            ATTRIBUTED_RUST,
            """\
== a.rs
1-4 pub struct Frame {
6-9 pub fn area(&self, w: u32) -> u32 {
""",
        ),
        (
            "a.c",
            MACRO_C,
            """\
== a.c
1-4 #define A(x)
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
== a.py
1-5 def f(a: int, b: str = "x") -> None:
""",
    )
    assert answer("--outline", "a.js", cwd=tmp_path) == (
        0,
        """\
== a.js
1-4 function g(a, b) {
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
== a.go
3-7 func f(a int, b string) {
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
== a.rs
1-5 fn f(a: i32, b: &str) {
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
== a.java
1-6 public class S {
2-5   public String toString() {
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
== a.sh
1-3 plain() {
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
== a.kt
1-8 class K {
2-7   fun m(a: Int, b: String): Boolean {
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
== a.py
1-4 def h(a="x # y", b='p // q') -> None:
""",
    )
    assert answer("--outline", "a.js", cwd=tmp_path) == (
        0,
        """\
== a.js
1-4 function k(a = "x // y", b = 'p /* q */') {
""",
    )
    assert answer("--outline", "a.c", cwd=tmp_path) == (
        0,
        """\
== a.c
1 #define S "a // b"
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
== a.py
1-2 def f(a=") # (", b: int = 1) -> None:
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
== a.md
1-3 # Title
5-7   ## Setup
9-11     ### Sub
13-18   Underlined
""",
    )


def test_several_files_in_the_order_given(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    (tmp_path / "a.md").write_text(MARKDOWN)
    code, out = answer("--outline", "a.md", "a.py", cwd=tmp_path)
    assert code == 0
    assert out.startswith("== a.md\n1-3 # Title\n")
    assert "\n== a.py\n3 CONSTANT = 1\n6-7 def parse_args(argv):\n" in out


def test_no_file_gets_one_line_and_the_suggested_command_works(tmp_path):
    assert answer("--outline", cwd=tmp_path) == (
        2,
        'readdef: --outline needs a file, e.g. readdef --outline a.py (MCP: "outline": ["a.py"])\n',
    )
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--outline", "a.py", cwd=tmp_path) == (0, PYTHON_OUTLINE)


def test_a_folder_outlines_its_files_with_names_only(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    (tmp_path / "sub" / "deep").mkdir(parents=True)
    (tmp_path / "sub" / "b.py").write_text(PYTHON)
    (tmp_path / "sub" / "deep" / "c.py").write_text(PYTHON)
    names_b = PYTHON_NAMES.replace("a.py", "sub/b.py")
    names_c = PYTHON_NAMES.replace("a.py", "sub/deep/c.py")
    assert answer("--outline", "sub", cwd=tmp_path) == (0, names_b + names_c)
    # A named file keeps its signatures, also given with a folder, wherever it stands.
    assert answer("--outline", "a.py", "sub", cwd=tmp_path) == (0, PYTHON_OUTLINE + names_b + names_c)
    assert answer("--outline", "sub", "a.py", cwd=tmp_path) == (0, names_b + names_c + PYTHON_OUTLINE)
    # A glob that matches files and a folder gives the files their signatures and the folder names only for
    # what is left.
    assert answer("--outline", "sub/*", cwd=tmp_path) == (
        0,
        PYTHON_OUTLINE.replace("a.py", "sub/b.py") + names_c,
    )


def test_a_folder_with_no_files_to_outline_gets_one_line(tmp_path):
    (tmp_path / "empty").mkdir()
    assert answer("--outline", "empty", cwd=tmp_path) == (
        2,
        "readdef: empty is a folder with no files to outline\n",
    )


def test_a_name_gets_one_line_and_the_suggested_command_works(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--outline", "parse_args", cwd=tmp_path) == (
        2,
        "readdef: --outline takes files, not the name parse_args; for its definition use readdef parse_args"
        ' (MCP: give it in "names")\n',
    )
    assert answer("parse_args", cwd=tmp_path) == (0, block("a.py", PYTHON, 6, 7))


def test_a_word_that_is_no_name_gets_one_line(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--outline", "foo=bar", cwd=tmp_path) == (
        2,
        "readdef: --outline takes files, not foo=bar; give a file, e.g. readdef --outline a.py"
        ' (MCP: "outline": ["a.py"])\n',
    )


def test_e_with_outline_gets_one_line_and_the_suggested_command_works(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--outline", "-e", "argv", "a.py", cwd=tmp_path) == (
        2,
        'readdef: --outline does not go with -e; drop --outline: readdef -e argv a.py (MCP: give it in "pattern")\n',
    )
    assert answer("-e", "argv", "a.py", cwd=tmp_path) == (0, block("a.py", PYTHON, 6, 7))
    assert answer("--outline", "-e", cwd=tmp_path) == (
        2,
        "readdef: --outline does not go with -e; give files to outline, or search with readdef -e PATTERN FILE"
        ' (MCP: "pattern")\n',
    )


def test_e_with_outline_and_a_style_flag_suggests_a_command_without_the_flag(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--outline", "--names", "-e", "argv", "a.py", cwd=tmp_path) == (
        2,
        'readdef: --outline does not go with -e; drop --outline: readdef -e argv a.py (MCP: give it in "pattern")\n',
    )
    assert answer("-e", "argv", "a.py", cwd=tmp_path) == (0, block("a.py", PYTHON, 6, 7))


def test_a_style_flag_without_outline_and_both_at_once_get_one_line(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    said = (
        "readdef: --names goes with --outline or -e, e.g. readdef --outline --names a.py or"
        ' readdef -e PATTERN --names (MCP: "style": "names" with "outline" or "pattern")\n'
    )
    assert answer("--names", "a.py", cwd=tmp_path) == (2, said)
    assert answer("--names", cwd=tmp_path) == (2, said)
    assert answer("--outline", "--names", "--signatures", "a.py", cwd=tmp_path) == (
        2,
        'readdef: choose one of --names and --signatures, not both (MCP: "style")\n',
    )
    # The suggested commands work.
    assert answer("--outline", "--names", "a.py", cwd=tmp_path) == (0, PYTHON_NAMES)


def test_the_aliases_keep_working_and_signatures_forces_the_style(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.py").write_text(PYTHON)
    names = PYTHON_NAMES.replace("a.py", "sub/b.py")
    signatures = PYTHON_OUTLINE.replace("a.py", "sub/b.py")
    # --list is --outline as it picks the style, with the tip that names the command it means.
    assert answer("--list", "a.py", cwd=tmp_path) == (0, PYTHON_OUTLINE + "tip: readdef --outline a.py\n")
    assert answer("--list", "sub", cwd=tmp_path) == (0, names + "tip: readdef --outline sub\n")
    # --signatures is --outline with signatures forced, on a file and on a folder alike.
    assert answer("--signatures", "a.py", cwd=tmp_path) == (
        0,
        PYTHON_OUTLINE + "tip: readdef --outline --signatures a.py\n",
    )
    assert answer("--signatures", "sub", cwd=tmp_path) == (
        0,
        signatures + "tip: readdef --outline --signatures sub\n",
    )
    assert answer("--list", "parse_args", cwd=tmp_path) == answer("--outline", "parse_args", cwd=tmp_path)
    assert answer("--list", cwd=tmp_path) == answer("--outline", cwd=tmp_path)


def test_a_glob_matching_only_a_folder_outlines_it(tmp_path):
    (tmp_path / "sub" / "deep").mkdir(parents=True)
    (tmp_path / "sub" / "deep" / "c.py").write_text(PYTHON)
    assert answer("--outline", "sub/*/", cwd=tmp_path) == (0, PYTHON_NAMES.replace("a.py", "sub/deep/c.py"))


def test_the_styles_are_forced_on_a_file_and_a_folder(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.py").write_text(PYTHON)
    names = PYTHON_NAMES.replace("a.py", "sub/b.py")
    signatures = PYTHON_OUTLINE.replace("a.py", "sub/b.py")
    # Names forced on a named file, signatures forced on a folder, and each the other way too.
    assert answer("--outline", "--names", "a.py", cwd=tmp_path) == (0, PYTHON_NAMES)
    assert answer("--outline", "--signatures", "a.py", cwd=tmp_path) == (0, PYTHON_OUTLINE)
    assert answer("--outline", "--names", "sub", cwd=tmp_path) == (0, names)
    assert answer("--outline", "--signatures", "sub", cwd=tmp_path) == (0, signatures)
    # A mix: the flag holds for the files and the folders given together.
    assert answer("--outline", "--names", "a.py", "sub", cwd=tmp_path) == (0, PYTHON_NAMES + names)
    assert answer("--outline", "--signatures", "a.py", "sub", cwd=tmp_path) == (0, PYTHON_OUTLINE + signatures)


def test_the_automatic_style_switches_at_the_size_limit(tmp_path, monkeypatch):
    (tmp_path / "many.py").write_text(MANY)
    signatures = answer("--outline", "many.py", cwd=tmp_path)[1]
    names = answer("--outline", "--names", "many.py", cwd=tmp_path)[1]
    assert len(signatures) > 1000 > len(names)  # a cap this size is held exactly, not leniently
    # At the limit the signatures print; one character under it the call switches to names and says so.
    assert capped("--outline", "many.py", cwd=tmp_path, cap=len(signatures), monkeypatch=monkeypatch) == (
        0,
        signatures,
    )
    cap = len(signatures) - 1
    note = (
        f"readdef: over {cap} characters with signatures; showing names instead;"
        ' for signatures add --signatures (MCP: "style": "signatures")\n'
    )
    assert capped("--outline", "many.py", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch) == (0, names + note)
    # The suggested way to get the signatures works.
    assert capped("--outline", "--signatures", "many.py", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)[0] == 0


def test_a_forced_style_is_never_switched(tmp_path, monkeypatch):
    (tmp_path / "many.py").write_text(MANY)
    names = answer("--outline", "--names", "many.py", cwd=tmp_path)[1]
    # Forced signatures over the limit are capped as usual, not switched to names.
    code, out = capped("--outline", "--signatures", "many.py", cwd=tmp_path, cap=1000, monkeypatch=monkeypatch)
    assert code == 0
    assert "== many.py\n1-2 def function_00(alpha, beta):\n" in out
    assert "readdef: over 1000 characters" in out
    assert "showing names instead" not in out
    # Forced names under the limit print whole, with no note.
    assert capped("--outline", "--names", "many.py", cwd=tmp_path, cap=1000, monkeypatch=monkeypatch) == (0, names)


@pytest.mark.parametrize("arg", ["a.py:6", "a.py:6,12"])
def test_single_lines_are_not_outlined_and_say_what_reads_them(tmp_path, arg):
    (tmp_path / "a.py").write_text(PYTHON)
    # An outline takes files and ranges; the one line names the form that prints the definition around a line.
    assert answer("--outline", arg, cwd=tmp_path) == (
        2,
        f"readdef: --outline takes a file or FILE:A-B; for the definition around a line use readdef {arg}"
        ' (MCP: give it in "locations")\n',
    )


@pytest.mark.parametrize(
    ("arg", "outline"),
    [
        # A definition that starts in the range is listed with its full lines, with what encloses it.
        ("a.py:11-12", "10-17 class Config:\n11-12   def __init__(self):\n"),
        # One that only ends in it is listed too.
        ("a.py:7-8", "6-7 def parse_args(argv):\n"),
        ("a.py:16-16", "10-17 class Config:\n14-17   def load(self):\n15-16     def inner():\n"),
        ("a.py:3-3,6-6", "3 CONSTANT = 1\n6-7 def parse_args(argv):\n"),
    ],
)
def test_a_line_range_lists_the_definitions_in_and_around_it(tmp_path, arg, outline):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--outline", arg, cwd=tmp_path) == (0, "== a.py\n" + outline)


def test_a_line_range_without_definitions_says_so_and_a_missing_file_is_named(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--outline", "a.py:1-2", cwd=tmp_path) == (1, "readdef: no definitions found in a.py:1-2\n")
    assert answer("--outline", "missing.py:1-2", cwd=tmp_path) == (
        2,
        "readdef: no such file or directory: missing.py\n",
    )
    (tmp_path / "sub").mkdir()
    code, out = answer("--outline", "sub:1-2", cwd=tmp_path)
    assert code == 2 and "takes a line range of a file, not of the folder" in out, out


def test_a_line_range_of_a_markdown_file_lists_its_headings(tmp_path):
    (tmp_path / "a.md").write_text("# T\n\ntext\n\n## One\n\ntext\n\n## Two\n\ntext\n")
    code, out = answer("--outline", "a.md:6-7", cwd=tmp_path)
    assert code == 0 and "## One" in out and "## Two" not in out, out


def test_a_file_that_is_not_there_is_reported_and_the_others_are_outlined(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--outline", "missing.py", "a.py", cwd=tmp_path) == (
        0,
        "readdef: no such file or directory: missing.py\n" + PYTHON_OUTLINE,
    )


def test_a_glob_outlines_the_files_it_matches_and_one_matching_none_is_said(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.py").write_text(PYTHON)
    assert answer("--outline", "*.py", cwd=tmp_path) == (0, PYTHON_OUTLINE)
    assert answer("--outline", "sub/*.py", cwd=tmp_path) == (0, PYTHON_OUTLINE.replace("a.py", "sub/b.py"))
    assert answer("--outline", "nope*.py", "a.py", cwd=tmp_path) == (
        0,
        "readdef: no file matches: nope*.py\n" + PYTHON_OUTLINE,
    )
    assert answer("--outline", "nope*.py", cwd=tmp_path) == (2, "readdef: no file matches: nope*.py\n")
    # An existing file whose name holds glob characters wins over the glob.
    (tmp_path / "we[i]rd.py").write_text(PYTHON)  # not *, which Windows has not in a file name
    assert answer("--outline", "we[i]rd.py", cwd=tmp_path) == (0, PYTHON_OUTLINE.replace("a.py", "we[i]rd.py"))


def test_a_file_without_definitions_is_not_an_error_but_counts_as_not_found(tmp_path):
    (tmp_path / "a.py").write_text("import os\n")  # no definition and no module variable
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


def test_a_folder_holding_a_file_named_with_a_hash_is_outlined(tmp_path):
    (tmp_path / "#tmp.py").write_text(PYTHON)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.py").write_text(PYTHON)
    assert answer("--outline", ".", cwd=tmp_path) == (
        0,
        PYTHON_NAMES.replace("a.py", "./#tmp.py") + PYTHON_NAMES.replace("a.py", "sub/b.py"),
    )


def test_a_whole_folder_print_with_a_hash_file_does_not_crash(tmp_path):
    (tmp_path / "#tmp.py").write_text(PYTHON)
    code, out = answer(".", cwd=tmp_path)
    assert code == 0
    assert "def parse_args" in out and "class Config" in out


def test_a_folder_outline_skips_types_not_covered_and_files_without_definitions(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.py").write_text(PYTHON)
    (tmp_path / "sub" / "data.json").write_text("{}\n")  # a type readdef does not cover
    (tmp_path / "sub" / "empty.py").write_text("import os\n")  # covered, but no definitions or variables
    # Neither gets a line of its own, and neither fails the call or pushes the definitions out.
    assert answer("--outline", "sub", cwd=tmp_path) == (0, PYTHON_NAMES.replace("a.py", "sub/b.py"))


def test_a_folder_outline_with_nothing_to_outline_says_one_line(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "empty.py").write_text("import os\n")  # no definitions or variables
    assert answer("--outline", "sub", cwd=tmp_path) == (1, "readdef: no definitions found\n")


def test_a_glob_matching_a_file_named_like_a_style_flag_outlines_that_file(tmp_path):
    (tmp_path / "--names").write_text(PYTHON)  # no suffix: a type readdef does not cover
    (tmp_path / "s.py").write_text(PYTHON)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.py").write_text(PYTHON)
    # The glob gives the file, not the style: s.py keeps its signatures, and --names is outlined as a file.
    assert answer("--outline", "*", cwd=tmp_path) == (
        0,
        "readdef: not searched: --names (file type not covered)\n"
        + PYTHON_OUTLINE.replace("a.py", "s.py")
        + PYTHON_NAMES.replace("a.py", "sub/b.py"),
    )


def test_the_read_next_command_keeps_the_forced_style(tmp_path, monkeypatch):
    (tmp_path / "many.py").write_text(MANY)
    (tmp_path / "small.py").write_text("def small():\n    return 1\n")

    def run(*args):
        return capped(*args, cwd=tmp_path, cap=200, monkeypatch=monkeypatch)

    mcp = ' (MCP: give them in "outline" with "style": "%s")\n'
    assert run("--outline", "--signatures", "small.py", "many.py") == (
        0,
        "== small.py\n1-2 def small():\n"
        + "readdef: over 200 characters; not printed, read next: --outline --signatures many.py"
        + mcp % "signatures",
    )
    assert run("--outline", "--names", "small.py", "many.py") == (
        0,
        "== small.py\n1-2 small\n"
        + "readdef: over 200 characters; not printed, read next: --outline --names many.py"
        + mcp % "names",
    )
    # The suggested command prints signatures, which the automatic pick switches away from at this cap.
    _, out = run("--outline", "--signatures", "many.py")
    assert "def function_00(alpha, beta):" in out
    _, out = run("--outline", "many.py")
    assert "def function_00(alpha, beta):" not in out


def test_the_tip_counts_against_the_size_limit(tmp_path, monkeypatch):
    (tmp_path / "many.py").write_text(MANY)
    (tmp_path / "small.py").write_text("def small():\n    return 1\n")
    # At this cap the names and the switch note fit, but not with the tip --list adds: many.py is held whole and
    # named in the read-next line, instead of being cut off mid-file by the limit in answer().
    code, out = capped("--list", "small.py", "many.py", cwd=tmp_path, cap=700, monkeypatch=monkeypatch)
    assert code == 0
    assert "readdef: over 700 characters; not printed, read next: --outline --names many.py" in out
    assert "function_29" not in out
    assert "tip: readdef --outline small.py many.py\n" in out
    assert len(out) <= 700


def test_a_glob_matching_a_linked_folder_does_not_outline_it(tmp_path):
    (tmp_path / "real").mkdir()
    (tmp_path / "real" / "b.py").write_text(PYTHON)
    (tmp_path / "link").symlink_to(tmp_path / "real", target_is_directory=True)
    # The glob matches the link itself, which a folder search would not read through; a trailing slash must not
    # hide that it is a link.
    assert answer("--outline", "link/**/", cwd=tmp_path) == (2, "readdef: no file matches: link/**/\n")


def test_a_glob_matching_no_file_is_not_called_a_name(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--outline", "nope*", cwd=tmp_path) == (2, "readdef: no file matches: nope*\n")


def test_a_style_flag_as_the_text_after_e_with_outline_is_bad_use(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("-e", "--signatures", "--outline", "a.py", cwd=tmp_path) == (
        2,
        "readdef: --outline does not go with -e; drop --outline: readdef -e --signatures a.py"
        ' (MCP: give it in "pattern")\n',
    )
    # The suggested command runs: it searches a.py for the text --signatures.
    assert answer("-e", "--signatures", "a.py", cwd=tmp_path) == (1, "readdef: no hit: --signatures\n")


def test_e_last_with_outline_gets_the_lone_message(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--outline", "a.py", "-e", cwd=tmp_path) == (
        2,
        "readdef: --outline does not go with -e; give files to outline, or search with readdef -e PATTERN FILE"
        ' (MCP: "pattern")\n',
    )


def test_e_with_a_style_flag_after_it_keeps_the_pattern(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--outline", "-e", "--names", "a.py", cwd=tmp_path) == (
        2,
        'readdef: --outline does not go with -e; drop --outline: readdef -e --names a.py (MCP: give it in "pattern")\n',
    )
    assert answer("-e", "--names", "a.py", cwd=tmp_path) == (1, "readdef: no hit: --names\n")


def test_near_with_outline_gets_one_line(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    assert answer("--outline", "--near", "s", cwd=tmp_path) == (2, "readdef: --near does not go with --outline\n")


def test_the_read_next_line_spells_a_dash_file_as_an_argument(tmp_path, monkeypatch):
    (tmp_path / "-x.py").write_text(MANY)
    (tmp_path / "small.py").write_text("def small():\n    return 1\n")
    # The command that prints it spells it ./-x.py, which the MCP tool accepts.
    assert capped("--outline", "--names", "./-x.py", "small.py", cwd=tmp_path, cap=200, monkeypatch=monkeypatch) == (
        0,
        "== small.py\n1-2 small\n"
        "readdef: over 200 characters; not printed, read next: --outline --names ./-x.py"
        ' (MCP: give them in "outline" with "style": "names")\n',
    )


def test_an_outline_of_a_one_line_file_names_every_definition(tmp_path):
    # Strings with quotes and backslashes stand in the one line that each match of ast-grep repeats.
    count = 300
    parts = ["function f%d(){return '\"lines\":\"\\\\\\'é'}" % n for n in range(count)]
    (tmp_path / "a.js").write_text("".join(parts) + "\n", encoding="utf-8")
    code, out = answer("--outline", "--names", "a.js", cwd=tmp_path)
    assert code == 0 and out == "== a.js\n" + "".join("1 f%d\n" % n for n in range(count))
