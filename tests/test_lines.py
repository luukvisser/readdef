"""readdef: FILE:LINE."""

import re
import time

import pytest
from helpers import PAIR, USAGE, answer, assert_next_is_new, block, capped, printed_numbers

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
    # Line 5 is in no method: the lines around it follow the header.
    assert answer("a.py:5", cwd=tmp_path) == (0, block("a.py", source, 1, 2) + members + block("a.py", source, 3, 45))
    assert answer("a.py:2", cwd=tmp_path) == (0, block("a.py", source, 1, 2) + members)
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


def test_a_line_of_a_very_long_function_prints_the_lines_around_it_and_says_where_it_runs(tmp_path):
    (tmp_path / "a.py").write_text("def huge():\n" + "".join(f"    x{n} = {n}\n" for n in range(2, 302)))
    code, out = answer("a.py:150", cwd=tmp_path)
    assert code == 0
    assert [int(line.split(":")[0]) for line in out.splitlines() if line[:1].isdigit()] == list(range(110, 191))
    assert out.endswith("readdef: huge runs 1-301\n")


def test_a_line_of_a_very_long_statement_prints_the_lines_around_it_and_says_where_it_runs(tmp_path):
    (tmp_path / "a.py").write_text("x = [\n" + "".join(f"    {n},\n" for n in range(2, 301)) + "]\n")
    code, out = answer("a.py:150", cwd=tmp_path)
    assert code == 0
    assert "110:    110,\n" in out and "190:    190,\n" in out
    assert "109:" not in out and "191:" not in out
    assert out.endswith("readdef: the statement at line 150 runs 1-301\n")


def test_two_lines_near_each_other_in_a_very_long_function_print_their_lines_once(tmp_path):
    (tmp_path / "a.py").write_text("def huge():\n" + "".join(f"    x{n} = {n}\n" for n in range(2, 302)))
    out = answer("a.py:150", "a.py:160", cwd=tmp_path)[1]
    assert out.count("155:    x155 = 155\n") == 1
    assert out.count("readdef: huge runs 1-301\n") == 1


@pytest.mark.parametrize(
    ("args", "said"),
    [
        (("[features]",), "readdef: not found: features\n"),
        (("[features]", "Cargo.toml"), "readdef: not found: features; the word is at Cargo.toml:1\n"),
        (("[dev-dependencies]",), "readdef: not found: dev-dependencies\n"),
        (("[[bin]]",), "readdef: not found: bin\n"),
    ],
)
def test_a_toml_table_asked_for_as_a_name_is_not_found_without_the_usage_text(tmp_path, args, said):
    (tmp_path / "Cargo.toml").write_text("[features]\n")
    out = answer(*args, cwd=tmp_path)[1]
    assert "usage:" not in out and "\n1:" not in out
    assert out.endswith(said)


def long_function(name, lines, at=None, text="x = 1"):
    """A function of `lines` lines; line number n in it (the def is 1) says n."""
    body = ["def %s():" % name] + ["    %s  # %d" % (text, n) for n in range(2, lines + 1)]
    for n, other in (at or {}).items():
        body[n - 1] = other
    return "\n".join(body) + "\n"


def printed_lines(out):
    return [int(n) for n in re.findall(r"(?m)^(\d+):", out)]


def test_a_name_and_lines_in_the_same_long_function_print_no_line_twice(tmp_path):
    (tmp_path / "a.py").write_text(long_function("af0", 400))
    out = answer("af0", "a.py:150", "a.py:250", cwd=tmp_path)[1]
    numbers = printed_lines(out)
    assert len(numbers) == len(set(numbers)) and {1, 150, 250} <= set(numbers), out


def test_the_window_of_a_long_line_keeps_the_line_asked_for(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(long_function("wide", 400, text="x = '%s'" % ("y" * 700)))
    code, out = capped("a.py:200", cwd=tmp_path, monkeypatch=monkeypatch)
    assert code == 0 and 200 in printed_lines(out), out[-300:]


def test_a_window_is_not_extended_to_the_end_of_a_function_that_starts_in_it(tmp_path):
    inner = {230: "    def inner():", **{n: "        x = 1" for n in range(231, 300)}}
    (tmp_path / "a.py").write_text(long_function("outer", 400, at=inner))
    out = answer("a.py:200", cwd=tmp_path)[1]
    assert max(printed_lines(out)) == 240, out[-300:]


def test_a_window_stays_when_the_block_that_holds_its_line_is_not_printed(tmp_path):
    text = "x = '%s'" % ("y" * 30)
    (tmp_path / "mid.py").write_text(long_function("mid", 430, text=text))
    (tmp_path / "af.py").write_text(long_function("af0", 400, text=text))
    out = answer("mid", "mid.py:200", "af.py:100-250", cwd=tmp_path)[1]
    assert "== mid.py:160-240\n" in out and "\n200:" in out.partition("== mid.py:160-240\n")[2], out[-300:]


def test_a_block_of_signatures_does_not_stand_for_the_lines_around_a_line(tmp_path):
    (tmp_path / "a.py").write_text(long_function("huge", 400))
    out = answer("huge", "a.py:200", cwd=tmp_path, signatures=True)[1]
    assert printed_lines(out) == list(range(160, 241)), out[-300:]
    assert "== a.py\n" in out


def test_read_next_names_no_line_of_a_range_printed_before_the_block_that_is_cut(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(long_function("long_end", 100, text="x = '%s'" % ("y" * 80)))
    (tmp_path / "b.py").write_text(long_function("huge", 100, text="x = '%s'" % ("y" * 80)))
    out = capped("a.py:1-3", "huge", cwd=tmp_path, cap=4000, monkeypatch=monkeypatch)[1]
    said = out.splitlines()[-1]
    assert "cut after line" in said and "a.py:4-100" in said and "a.py:1-100" not in said, said


def test_several_lines_get_their_whole_windows_while_these_fit_together(tmp_path):
    for n in range(4):
        (tmp_path / f"a{n}.py").write_text(long_function(f"f{n}", 300, text="x = '%s'" % ("y" * 40)))
    out = answer(*(f"a{n}.py:150" for n in range(4)), cwd=tmp_path)[1]
    assert printed_lines(out) == list(range(110, 191)) * 4, out[-300:]


def test_a_line_of_a_short_function_with_very_long_lines_is_printed(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(long_function("f", 20, text="x = '%s'" % ("y" * 2000)))
    code, out = capped("a.py:15", cwd=tmp_path, monkeypatch=monkeypatch)
    assert code == 0 and 15 in printed_lines(out), out[-300:]


def test_the_header_of_a_long_class_is_not_printed_beside_its_excerpt(tmp_path):
    method = "    def %s():\n" + "        x = '%s'\n" % ("y" * 60) * 399
    (tmp_path / "a.py").write_text("class Huge:\n" + method % "m" + method % "k")
    out = answer("Huge", "a.py:200", "a.py:600", "a.py:1", cwd=tmp_path)[1]
    assert printed_lines(out).count(1) == 1 and {200, 600} <= set(printed_lines(out)), out[-300:]


def test_an_excerpt_has_40_lines_around_each_line_while_these_fit_together(tmp_path):
    (tmp_path / "a.py").write_text(long_function("huge", 900, text="x = '%s'" % ("y" * 70)))
    asked = (650, 651, 652, 653)
    out = answer("huge", *(f"a.py:{n}" for n in asked), cwd=tmp_path)[1]
    assert {n + d for n in asked for d in (-40, 40)} <= set(printed_lines(out)), out[-300:]


def test_a_name_and_a_line_near_the_start_of_a_long_function_print_one_block_with_both(tmp_path):
    (tmp_path / "a.py").write_text(long_function("huge", 900, text="x = '%s'" % ("y" * 70)))
    numbers = printed_lines(answer("huge", "a.py:150", cwd=tmp_path)[1])
    assert {1, 110, 150, 190} <= set(numbers) and len(numbers) == len(set(numbers))


# Lines asked for that no block prints: they are printed after the blocks, as far as the limit allows.


def numbers_of(out, name):
    return set(printed_numbers(out, name))


@pytest.mark.parametrize("flags", [["--callers"], []], ids=["callers", "mcp"])
def test_lines_asked_beside_a_search_of_the_same_long_function_are_printed(tmp_path, flags):
    source = long_function("huge", 600, {400: "    needle()  # 400", 500: "    needle()  # 500"})
    (tmp_path / "a.py").write_text(source)
    (tmp_path / "b.py").write_text("def needle():\n    pass\n")
    args, words = ["a.py:200", "a.py:300"], {}
    if flags:
        args += [*flags, "needle"]
    else:  # as readdef-mcp passes a "pattern" beside "locations"
        words = {"pattern": ["-e", "needle", "a.py"]}
    out = answer(*args, cwd=tmp_path, **words)[1]
    assert {200, 300} <= numbers_of(out, "a.py"), out[-300:]


def test_a_function_within_the_allowance_is_printed_whole_beside_a_line_of_it(tmp_path):
    source = long_function("fa", 400, text="x = '%s'" % ("y" * 45))
    (tmp_path / "a.py").write_text(source)
    whole = answer("fa", "a.py", cwd=tmp_path)[1]
    assert 24000 < len(whole) <= 30000, len(whole)
    assert answer("fa", "a.py:200", cwd=tmp_path)[1] == whole


@pytest.mark.parametrize(
    "asked",
    [
        ["a.py:50", "b.py:50", "c.py:200", "c.py:600", "e.py:200"],
        ["f", "a.py:157", "b.py:762", "a.py:419"],
        ["a.py:75", "b.py:75"],
        ["e.py:150", "a.py:300", "a.py:600"],
    ],
    ids=["five", "with a name", "wide", "two files"],
)
def test_every_line_asked_for_is_printed(tmp_path, asked):
    for name, lines, width in (("a", 800, 60), ("b", 800, 200), ("c", 700, 90), ("e", 250, 120)):
        (tmp_path / f"{name}.py").write_text(long_function(name, lines, text="x = '%s'" % ("y" * width)))
    out = answer(*asked, cwd=tmp_path)[1]
    for spec in asked:
        name, _, number = spec.partition(":")
        assert not number or int(number) in numbers_of(out, name), (spec, out[-500:])
    assert len(out) <= 30000
    assert_next_is_new(out)


@pytest.mark.parametrize("line", [35, 762])
def test_a_line_of_a_long_class_outside_its_methods_is_printed_and_its_header_once(tmp_path, line):
    body = ["class Big:"] + ["    a%d = %d" % (n, n) for n in range(2, 101)]
    body += ["    def one(self):"] + ["        pass"] * 600 + ["    b = 1"] * 99
    (tmp_path / "n.py").write_text("\n".join(body) + "\n")
    out = answer("Big", f"n.py:{line}", cwd=tmp_path)[1]
    assert line in numbers_of(out, "n.py"), out[-500:]
    assert out.count("\n1:class Big:\n") == 1, out[:300]


@pytest.mark.parametrize("asked", [("huge", "a.py:150"), ("fq", "a.py:80")])
def test_a_name_and_an_early_line_use_the_room_there_is(tmp_path, asked):
    (tmp_path / "a.py").write_text(long_function(asked[0], 900, text="x = '%s'" % ("y" * 70)))
    out = answer(*asked, cwd=tmp_path)[1]
    assert 20000 < len(out) <= 24000, len(out)
    assert printed_lines(out) == list(range(1, max(printed_lines(out)) + 1)), out[-300:]


def test_a_very_long_line_before_the_line_asked_for_does_not_hide_it(tmp_path):
    (tmp_path / "a.py").write_text(long_function("huge", 400, {199: "    y = '%s'" % ("z" * 40000)}))
    out = answer("a.py:200", cwd=tmp_path)[1]
    assert 200 in numbers_of(out, "a.py") and len(out) <= 24000, out[-300:]


def test_ranges_and_lines_that_overlap_print_each_line_and_note_once(tmp_path):
    (tmp_path / "a.py").write_text(long_function("huge", 900, text="x = '%s'" % ("y" * 40)))
    for asked in (["a.py:100-600", "a.py:590", "a.py:620"], ["huge", "a.py:400", "a.py:420", "a.py:800"]):
        out = answer(*asked, cwd=tmp_path)[1]
        numbers = printed_numbers(out, "a.py")
        assert len(numbers) == len(set(numbers)), (asked, out[-500:])
        assert out.count("readdef: huge runs 1-900\n") <= 1, out[-500:]
        assert {int(spec.partition(":")[2]) for spec in asked if spec[-2:] in ("20", "00") and "-" not in spec} <= set(
            numbers
        )
        assert_next_is_new(out)


def test_the_lines_around_a_line_leave_a_range_that_fits_without_them(tmp_path):
    text = "x = '%s'" % ("y" * 85)
    (tmp_path / "r.py").write_text(long_function("rng", 600, text=text))
    (tmp_path / "big.py").write_text(long_function("big", 400, text=text))
    out = answer("r.py:100-325", "big.py:200", cwd=tmp_path)[1]
    assert set(range(100, 326)) <= set(printed_lines(out)) and "\n    x = " not in out, out[-300:]
    assert "\n200:" in out.partition("== big.py:")[2], out[-300:]


@pytest.mark.parametrize(
    "files",
    [
        {"a.py": 'def f():\n    """Doc.\n' + "    text\n" * 20 + '    """\n' + "    x = 1\n" * 300},
        {"a.py": "CONF = {\n" + "    # note\n    'k': 1,\n" * 200 + "}\n"},
    ],
)
def test_a_comment_line_asked_for_with_code_prints_the_code_near_it(tmp_path, files):
    for name, source in files.items():
        (tmp_path / name).write_text(source)
    (tmp_path / "b.py").write_text(PAIR)
    code, out = answer("a.py:10", "--code", cwd=tmp_path)
    assert code == 0 and printed_lines(out), out
    assert "== a.py:" in answer("a.py:10", "b.py:1", "--code", cwd=tmp_path)[1]


def test_a_long_line_asked_for_is_whole_while_there_is_room(tmp_path):
    wanted = "    z = '%s'" % ("q" * 400)
    (tmp_path / "a.py").write_text(long_function("wide", 400, at={250: wanted}))
    out = answer("a.py:250", cwd=tmp_path)[1]
    assert f"\n250:{wanted}\n" in out, out[-600:]


@pytest.mark.parametrize("more", ["nosuch", "missing.py:3"])
def test_the_lines_around_a_line_make_the_call_succeed(tmp_path, more):
    (tmp_path / "a.py").write_text(long_function("big", 400))
    assert answer("a.py:200", more, cwd=tmp_path)[0] == 0


def once(out):
    """The numbers of the printed lines of the one file of `out`, none of them twice."""
    numbers = printed_lines(out)
    assert len(numbers) == len(set(numbers)), out[-600:]
    return set(numbers)


@pytest.mark.parametrize("asked", ["big", "b.py:2"])
def test_the_lines_around_a_line_take_no_room_from_a_block_that_fits_without_them(tmp_path, asked):
    (tmp_path / "a.py").write_text(long_function("huge", 400, text="x = '%s'" % ("y" * 90)))
    (tmp_path / "b.py").write_text(long_function("big", 220, text="x = '%s'" % ("y" * 90)))
    out = answer("a.py:200", asked, cwd=tmp_path)[1]
    assert "== b.py:1-220\n" in out and "\n220:" in out and "\n200:" in out, out[-600:]
    assert len(out) <= 29000


def test_the_lines_around_are_named_when_the_blocks_leave_no_room_under_29000(tmp_path):
    (tmp_path / "a.py").write_text(long_function("huge", 400, text="x = '%s'" % ("y" * 190)))
    (tmp_path / "b.txt").write_text(("z" * 99 + "\n") * 280)
    out = answer("b.txt:1-277", "a.py:200", "a.py:350", cwd=tmp_path)[1]
    assert "\n277:" in out and len(out) <= 29000, len(out)
    assert out.endswith("not printed, read next: a.py:200,350\n"), out[-600:]


def test_the_lines_around_leave_room_for_the_block_that_is_cut(tmp_path):
    for name, file in (("huge", "a.py"), ("other", "b.py")):
        (tmp_path / file).write_text(long_function(name, 900, text="x = '%s'" % ("y" * 28)))
    out = answer("other", *(f"a.py:{n}" for n in range(100, 800, 100)), cwd=tmp_path)[1]
    # The seven windows would take the whole limit; held to seven eighths of it, the cut block keeps over 100 lines.
    assert "cut after line" in out and out.partition("== b.py:1-")[2].partition("==")[0].count("\n") > 100
    assert len(out) <= 24000


@pytest.mark.parametrize(
    ("asked", "printed"),
    [
        # The range runs on to the end of the function of the line.
        (("a.py:1-30", "a.py:100", "a.py:500-520"), {*range(1, 211), *range(500, 521)}),
        # A range into a function too long for the range to run on, and one before it.
        (("a.py:200-320", "a.py:400", "a.py:280-290"), set(range(200, 441))),
        (("a.py:400", "a.py:420-480"), set(range(301, 481))),
        # A range inside the function of the line.
        (("a.py:100", "a.py:90-110"), set(range(21, 211))),
    ],
)
def test_a_range_and_a_line_in_the_same_function_print_each_line_once(tmp_path, asked, printed):
    source = "".join(
        [
            long_function("first", 20),
            long_function("second", 190),
            "x = 1\n" * 90,
            long_function("third", 140),
            "x = 1\n" * 100,
        ]
    )
    (tmp_path / "a.py").write_text(source)
    assert once(answer(*asked, cwd=tmp_path)[1]) >= printed


def test_a_markdown_section_too_long_for_a_call_is_not_cut_before_the_line_asked_for(tmp_path):
    (tmp_path / "a.md").write_text("# Title\n" + ("word " * 60 + "\n") * 300)
    out = answer("a.md:290", cwd=tmp_path)[1]
    assert once(out) == set(range(250, 302)) and "read next: a.md:1-249" in out, out[-600:]


@pytest.mark.parametrize(("length", "first"), [(250, 1), (251, 160)])
def test_a_definition_of_more_than_250_lines_gives_only_the_lines_around(tmp_path, length, first):
    (tmp_path / "a.py").write_text(long_function("f", length))
    assert min(once(answer("a.py:200", cwd=tmp_path)[1])) == first


def test_a_range_left_out_keeps_the_lines_of_a_window_that_is_not_printed(tmp_path):
    (tmp_path / "a.py").write_text(long_function("huge", 400, text="x = '%s'" % ("y" * 190)))
    (tmp_path / "b.txt").write_text(("z" * 100 + "\n") * 280)
    out = answer("b.txt:1-275", "a.py:100-380", "a.py:200", cwd=tmp_path)[1]
    assert "read next: a.py:200\n" in out and out.endswith("read next: a.py:100-199,201-380\n"), out[-600:]


def c_file(functions, length):
    body = []
    for f in range(functions):
        body += (
            ["int f%d(int a)" % f, "{"] + ["    a += %d;" % n for n in range(length - 4)] + ["    return a;", "}", ""]
        )
    return "\n".join(body) + "\n"


def test_a_function_that_a_range_took_its_end_from_gets_no_warning_about_braces(tmp_path):
    (tmp_path / "a.c").write_text(c_file(1, 60))
    out = answer("a.c:30", "a.c:50-60", cwd=tmp_path)[1]
    assert "== a.c:1-49\n" in out and "braces" not in out, out


def test_a_function_that_a_range_took_its_end_from_keeps_the_warning_when_the_whole_of_it_has_it(tmp_path):
    (tmp_path / "a.c").write_text(c_file(1, 60).replace("    return a;\n}", "    return a;\n"))
    whole = answer("a.c:30", cwd=tmp_path)[1]
    out = answer("a.c:30", "a.c:50-59", cwd=tmp_path)[1]
    assert ("braces" in out) == ("braces" in whole), out


@pytest.mark.parametrize("length", [24000, 24200, 24600])
def test_the_lines_around_many_lines_keep_the_output_under_29000(tmp_path, length):
    (tmp_path / "b.txt").write_text(("z" * 99 + "\n") * (length // 100))
    (tmp_path / "a.py").write_text(long_function("huge", 3000, text="x = '%s'" % ("y" * 20)))
    for count in (15, 60, 400):
        asked = [f"a.py:{7 * n + 3}" for n in range(count)]
        out = answer(f"b.txt:1-{length // 100}", "a.py:2-2999", *asked, cwd=tmp_path)[1]
        assert len(out) <= 29000, (count, len(out))


def test_many_ranges_and_lines_take_seconds(tmp_path):
    (tmp_path / "m.py").write_text("".join(long_function("f%d" % n, 10) + "\n" for n in range(600)))
    asked = [f"m.py:{11 * n + 2}-{11 * n + 5}" for n in range(600)] + [f"m.py:{11 * n + 8}" for n in range(600)]
    started = time.monotonic()
    out = answer(*asked, cwd=tmp_path)[1]
    assert time.monotonic() - started < 30 and len(out) <= 29000, len(out)


def test_a_line_at_the_start_of_a_long_class_keeps_the_list_of_members_beside_a_range(tmp_path):
    body = ["class Big:"] + ["    def m%d(self):\n        pass" % n for n in range(200)]
    (tmp_path / "n.py").write_text("\n".join(body) + "\n")
    for asked in (("n.py:1", "n.py:1-40"), ("n.py:1-40", "n.py:1")):
        out = answer(*asked, cwd=tmp_path)[1]
        assert "n.py:2 m0\n" in out and "n.py:400 m199\n" in out, out[:600]


def test_a_small_limit_prints_an_asked_line_with_fewer_lines_around_it(tmp_path, monkeypatch):
    (tmp_path / "w.py").write_text(long_function("huge", 200, text="x = '%s'" % ("w" * 150)))
    monkeypatch.setenv("READDEF_MAX_CHARS", "1000")
    out = answer("w.py:1-1", "w.py:13", cwd=tmp_path)[1]
    assert "\n13:" in out, out


def test_asked_lines_come_before_what_a_range_left_of_a_definition(tmp_path):
    (tmp_path / "a.py").write_text(
        long_function("early", 200, text="x = '%s'" % ("e" * 30))
        + long_function("late", 600, text="x = '%s'" % ("y" * 40))
    )
    # early() is 1-200, and the range takes its lines from 101 on: what is left stands before the range.
    out = answer("a.py:50", "a.py:101-800", cwd=tmp_path)[1]
    assert "== a.py:101-" in out and "== a.py:1-100" not in out and "\n50:" in out, out[:300] + out[-600:]


def test_a_range_that_starts_before_a_function_takes_only_its_own_lines_from_it(tmp_path):
    (tmp_path / "a.py").write_text("A = 1\n" * 99 + long_function("f", 200))
    out = answer("a.py:150", "a.py:1-120", cwd=tmp_path)[1]
    # The function is 100-299, too long to finish the range with: what is left of it starts after the range.
    assert numbers_of(out, "a.py") == set(range(1, 300)), out[-600:]


def test_a_range_from_the_start_of_a_statement_takes_only_its_own_lines_from_it(tmp_path):
    (tmp_path / "t.py").write_text("T = [\n" + "".join("    %d,\n" % n for n in range(2, 100)) + "]\n")
    out = answer("t.py:50", "t.py:1-20", cwd=tmp_path)[1]
    assert numbers_of(out, "t.py") == set(range(1, 101)), out[-600:]


def test_lines_and_ranges_that_are_not_printed_share_one_line_when_two_would_pass_29000(tmp_path):
    (tmp_path / "t.txt").write_text(("y" * 60 + "\n") * 6000)
    alone = [f"t.txt:{1000 + i * 20}" for i in range(0, 100, 3)]
    ranges = [f"t.txt:{1010 + i * 20}-{1012 + i * 20}" for i in range(100)]
    out = answer("t.txt:1-390", *alone, *ranges, cwd=tmp_path)[1]
    assert len(out) <= 29000, len(out)
    assert out.splitlines()[-1].startswith("readdef: over 24000 characters; not printed, read next: t.txt:995-1005,")
