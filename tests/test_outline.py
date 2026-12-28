"""readdef --outline: the definitions of each file, with their line ranges, without their bodies."""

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


def test_a_python_class_with_its_methods_and_a_nested_function(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    # CONSTANT is a variable, not a definition; a method stands under its class, a nested function under its method.
    assert answer("--outline", "a.py", cwd=tmp_path) == (
        0,
        """\
a.py:6-7 parse_args
a.py:10-17 Config
a.py:11-12   __init__
a.py:14-17   load
a.py:15-16     inner
""",
    )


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
a.ts:1-3 Shape
a.ts:2   area
a.ts:4 Alias
a.ts:5-9 Base
a.ts:6-8   area
a.ts:10 arrow
""",
        ),
        (
            "a.go",
            GO,
            """\
a.go:3 Plain
a.go:4 Frame
a.go:5 Method
a.go:6-8 Reader
a.go:7   Read
""",
        ),
        (
            "a.rs",
            RUST,
            """\
a.rs:1 plain
a.rs:2 Frame
a.rs:3-5 Shape
a.rs:4   area
""",
        ),
        (
            "a.c",
            C,
            """\
a.c:1 LIMIT
a.c:2-4 frame
a.c:5-8 pointer
""",
        ),
        (
            "a.sh",
            SHELL,
            """\
a.sh:1-3 plain
a.sh:4-6 other
""",
        ),
    ],
)
def test_the_definitions_of_one_file_per_language(tmp_path, file, source, outline):
    (tmp_path / file).write_text(source)
    assert answer("--outline", file, cwd=tmp_path) == (0, outline)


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
    assert "\na.py:6-7 parse_args\n" in out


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
        "readdef: no such file or directory: missing.py\n"
        + """\
a.py:6-7 parse_args
a.py:10-17 Config
a.py:11-12   __init__
a.py:14-17   load
a.py:15-16     inner
""",
    )


def test_a_glob_outlines_the_files_it_matches_and_one_matching_none_is_said(tmp_path):
    (tmp_path / "a.py").write_text(PYTHON)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.py").write_text(PYTHON)
    outlined = """\
a.py:6-7 parse_args
a.py:10-17 Config
a.py:11-12   __init__
a.py:14-17   load
a.py:15-16     inner
"""
    assert answer("--outline", "*.py", cwd=tmp_path) == (0, outlined)
    assert answer("--outline", "sub/*.py", cwd=tmp_path) == (0, outlined.replace("a.py", "sub/b.py"))
    assert answer("--outline", "nope*.py", "a.py", cwd=tmp_path) == (
        2,
        "readdef: no file matches: nope*.py\n" + outlined,
    )
    assert answer("--outline", "nope*.py", cwd=tmp_path) == (2, "readdef: no file matches: nope*.py\n")
    # An existing file whose name holds glob characters wins over the glob.
    (tmp_path / "we*ird.py").write_text(PYTHON)
    assert answer("--outline", "we*ird.py", cwd=tmp_path) == (0, outlined.replace("a.py", "we*ird.py"))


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
