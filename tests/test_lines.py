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
        ("11", "readdef: a.py:11 is in no definition; before: A a.py:4, after: last a.py:13\n"),
    ],
)
def test_a_line_in_no_definition_says_what_is_before_and_after(tmp_path, where, said):
    (tmp_path / "a.py").write_text(AROUND)
    assert answer("a.py:" + where, cwd=tmp_path) == (1, said)


def test_a_line_in_a_top_level_statement_prints_the_statement(tmp_path):
    (tmp_path / "a.py").write_text(AROUND)
    assert answer("a.py:1", cwd=tmp_path) == (0, block("a.py", AROUND, 1, 1))


def test_a_line_of_a_long_class_gives_its_header_and_members(tmp_path):
    source = "@dec\nclass Big(Base):\n" + "    x = 1\n" * 150 + "    def one(self):\n        pass\n"
    (tmp_path / "a.py").write_text(source)
    members = "readdef: Big runs to line 154, too long to print around a line; its members:\na.py:153 one\n"
    assert answer("a.py:5", cwd=tmp_path) == (0, block("a.py", source, 1, 2) + members)
    assert answer("a.py:154", cwd=tmp_path) == (0, block("a.py", source, 153, 154))


@pytest.mark.parametrize("asked", [("Big", "a.py"), ("a.py:Big",)], ids=" ".join)
def test_a_long_class_by_name_that_does_not_fit_gives_its_header_and_members(tmp_path, monkeypatch, asked):
    source = "@dec\nclass Big(Base):\n" + "    x = 1\n" * 150 + "    def one(self):\n        pass\n"
    (tmp_path / "a.py").write_text(source)
    assert answer(*asked, cwd=tmp_path) == (0, block("a.py", source, 1, 154))  # it fits: whole
    monkeypatch.setenv("READDEF_MAX_CHARS", "1000")
    said = (
        "readdef: Big runs to line 154, too long to print whole; read a member as the FILE:LINE before its name,"
        " other lines as a.py:A-B:\n"
    )
    assert answer(*asked, cwd=tmp_path) == (0, block("a.py", source, 1, 2) + said + "a.py:153 one\n")
    assert answer("a.py:153", cwd=tmp_path) == (0, block("a.py", source, 153, 154))
    # A range asks for the lines themselves.
    assert "5:    x = 1\n" in answer("a.py:1-154", cwd=tmp_path)[1]


def test_a_long_class_that_fits_without_its_comments_is_printed_with_code(tmp_path, monkeypatch):
    source = "class Big:\n" + "    # why it is so\n" * 150 + "    def one(self):\n        pass\n"
    (tmp_path / "a.py").write_text(source)
    monkeypatch.setenv("READDEF_MAX_CHARS", "1000")
    assert "too long to print whole" in answer("Big", "a.py", cwd=tmp_path)[1]
    assert answer("--code", "Big", "a.py", cwd=tmp_path) == (
        0,
        "== a.py:1-153\n1:class Big:\n152:    def one(self):\n153:        pass\n",
    )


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


def test_a_line_in_a_multi_line_statement_prints_the_whole_statement(tmp_path):
    source = "from .helper import (\n    ONE,\n    TWO,\n    THREE,\n)\n\ndef f():\n    pass\n"
    (tmp_path / "a.py").write_text(source)
    # The first line, a line inside, and the last line of the import all print the whole import.
    for line in (1, 3, 5):
        assert answer(f"a.py:{line}", cwd=tmp_path) == (0, block("a.py", source, 1, 5))


def test_a_line_in_a_constant_prints_the_whole_constant(tmp_path):
    source = "CONFIG = {\n    'a': 1,\n    'b': 2,\n}\n\nX = 1\n"
    (tmp_path / "a.py").write_text(source)
    assert answer("a.py:2", cwd=tmp_path) == (0, block("a.py", source, 1, 4))


def test_a_blank_line_between_statements_is_in_no_definition(tmp_path):
    source = "X = 1\n\nY = 2\n"
    (tmp_path / "a.py").write_text(source)
    assert answer("a.py:2", cwd=tmp_path) == (1, "readdef: a.py:2 is in no definition\n")


def test_a_line_inside_a_c_include_guard_prints_the_declaration_not_the_guard(tmp_path):
    source = "#ifndef GUARD_H\n#define GUARD_H\n\nextern int v1;\nextern int v2;\n\n#endif\n"
    (tmp_path / "g.h").write_text(source)
    assert answer("g.h:5", cwd=tmp_path) == (0, block("g.h", source, 5, 5))
    # The guard's own opening line is in no member: the old behaviour.
    code, out = answer("g.h:1", cwd=tmp_path)
    assert code == 1
    assert "is in no definition" in out


def test_a_line_inside_a_cpp_namespace_prints_the_member_not_the_namespace(tmp_path):
    source = "namespace n {\nint x = 1;\nvoid foo() {}\nnamespace inner {\nint z = 3;\n}\n}\n"
    (tmp_path / "n.cpp").write_text(source)
    assert answer("n.cpp:2", cwd=tmp_path) == (0, block("n.cpp", source, 2, 2))
    # Also when nested.
    assert answer("n.cpp:5", cwd=tmp_path) == (0, block("n.cpp", source, 5, 5))


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_help_is_one_line_of_use_and_one_example(tmp_path, flag):
    assert answer(flag, cwd=tmp_path) == (0, USAGE)


# A CRLF line is printed without its CR: it counts and is cut as the LF line it is printed as.
@pytest.mark.parametrize(
    ("source", "asked"),
    [
        ("class Big:\n" + "    x = 1\n" * 150 + "    def one(self):\n        pass\n", ("Big", "a.py")),
        ("def f():\n" + "    x = 1\n" * 150, ("a.py:151",)),
    ],
    ids=["a long class", "a line of a long function"],
)
def test_a_crlf_block_of_exactly_the_cap_is_printed_whole(tmp_path, monkeypatch, source, asked):
    (tmp_path / "a.py").write_bytes(source.replace("\n", "\r\n").encode())
    whole = block("a.py", source, 1, source.count("\n"))
    monkeypatch.setenv("READDEF_MAX_CHARS", str(len(whole)))
    assert answer(*asked, cwd=tmp_path) == (0, whole)


def test_a_crlf_line_of_200_characters_of_an_unparsed_file_is_not_cut(tmp_path):
    source = ("-" * 200 + "\n") * 3
    (tmp_path / "a.lua").write_bytes(source.replace("\n", "\r\n").encode())
    assert block("a.lua", source, 1, 3) in answer("a.lua:2", cwd=tmp_path)[1]
