"""readdef: FILE:LINE."""

import pytest
from helpers import PAIR, USAGE, answer, block

AROUND = (
    "import os\n\n\nclass A:\n    size = 1\n\n    def run(self):\n        def inner():\n            pass\n"
    "        return inner\n\n\ndef last():\n    pass\n"
)


@pytest.mark.parametrize(
    ("where", "lines"),
    [("9", (8, 9)), ("10", (7, 10)), ("10:3", (7, 10)), ("5", (4, 10)), ("13:", (13, 14))],
)
def test_a_line_gives_the_innermost_definition_around_it(tmp_path, where, lines):
    (tmp_path / "a.py").write_text(AROUND)
    assert answer("a.py:" + where, cwd=tmp_path) == (0, block("a.py", AROUND, *lines))


def test_lines_and_names_go_in_one_call_and_a_definition_is_printed_once(tmp_path):
    (tmp_path / "a.py").write_text(AROUND)
    (tmp_path / "b.py").write_text(PAIR)
    expected = block("a.py", AROUND, 13, 14) + block("b.py", PAIR, 1, 2)
    assert answer("one", "b.py", "a.py:14", "a.py:13", cwd=tmp_path) == (0, expected)


@pytest.mark.parametrize(
    ("where", "said"),
    [
        ("1", "readdef: a.py:1 is in no definition; after: A a.py:4\n"),
        ("11", "readdef: a.py:11 is in no definition; before: A a.py:4, after: last a.py:13\n"),
    ],
)
def test_a_line_in_no_definition_says_what_is_before_and_after(tmp_path, where, said):
    (tmp_path / "a.py").write_text(AROUND)
    assert answer("a.py:" + where, cwd=tmp_path) == (1, said)


def test_a_line_of_a_long_class_gives_its_header_and_members(tmp_path):
    source = "@dec\nclass Big(Base):\n" + "    x = 1\n" * 150 + "    def one(self):\n        pass\n"
    (tmp_path / "a.py").write_text(source)
    members = "readdef: Big runs to line 154, too long to print around a line; its members:\na.py:153 one\n"
    assert answer("a.py:5", cwd=tmp_path) == (0, block("a.py", source, 1, 2) + members)
    assert answer("a.py:154", cwd=tmp_path) == (0, block("a.py", source, 153, 154))


def test_a_long_function_around_a_line_is_printed_whole(tmp_path):
    source = "def long():\n" + "    x = 1\n" * 200
    (tmp_path / "a.py").write_text(source)
    assert answer("a.py:100", cwd=tmp_path) == (0, block("a.py", source, 1, 201))


@pytest.mark.parametrize(
    ("where", "said"),
    [
        ("b.py:1", "readdef: no such file or directory: b.py\n"),
        ("sub:1", "readdef: sub is a folder: give a NAME to search it, or FILE:LINE of a file in it\n"),
    ],
)
def test_a_location_that_cannot_be_answered_exits_2(tmp_path, where, said):
    (tmp_path / "a.py").write_text(PAIR)
    (tmp_path / "notes.md").write_text("# a\ntext\n")
    (tmp_path / "sub").mkdir()
    assert answer(where, cwd=tmp_path) == (2, said)


@pytest.mark.parametrize("line", [0, 99])
def test_a_line_that_the_file_does_not_have_exits_1(tmp_path, line):
    (tmp_path / "a.py").write_text(PAIR)
    assert answer("a.py:%d" % line, cwd=tmp_path) == (1, "readdef: a.py has 6 lines, no line %d\n" % line)


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_help_is_one_line_of_use_and_one_example(tmp_path, flag):
    assert answer(flag, cwd=tmp_path) == (0, USAGE)
