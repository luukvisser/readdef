"""Behaviour tests for the second job: the -e hit list, the outline fallback, the size margin, calls."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pytest
from helpers import answer, capped

PY = "def plain():\n    pass\n"


def test_a_pattern_with_names_prints_one_line_per_hit_with_the_definition_around_it(tmp_path):
    (tmp_path / "a.py").write_text(
        "class C:\n    x = 1\n\n    def m(self):\n        return 2\n\n\ndef f():\n    return 3\n"
    )
    # A hit in a method names it; a hit at class level names the class; a hit in no definition keeps the bare line.
    assert answer("-e", "return|x = 1", "--names", "a.py", cwd=tmp_path) == (
        0,
        "a.py:2: C:     x = 1\na.py:5: m:         return 2\na.py:9: f:     return 3\n"
        # Three short definitions hold all of them, so their code follows, m within that of C.
        "== a.py:1-5\n1:class C:\n2:    x = 1\n3:\n4:    def m(self):\n5:        return 2\n"
        "== a.py:8-9\n8:def f():\n9:    return 3\n",
    )


def test_a_pattern_with_names_keeps_its_size_limit_and_says_what_it_left_out(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("".join(f"def f{i}():\n    pass\n\n\n" for i in range(60)))
    code, out = capped("-e", "def", "--names", "a.py", cwd=tmp_path, cap=300, monkeypatch=monkeypatch)
    assert code == 0
    assert "a.py:1: f0: def f0():\n" in out
    assert "readdef: over 300 characters; hit lines not printed" in out


def test_names_without_outline_or_a_pattern_is_still_bad_use(tmp_path):
    (tmp_path / "a.py").write_text(PY)
    code, out = answer("--names", "a.py", cwd=tmp_path)
    assert code == 2
    assert out == (
        "readdef: --names goes with --outline or -e, e.g. readdef --outline --names a.py or"
        ' readdef -e PATTERN --names (MCP: "style": "names" with "outline" or "pattern")\n'
    )


SIX = [f"a_file_with_a_long_name_{i}.py" for i in range(6)]


def _six_files(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for i, name in enumerate(SIX):
        (folder / name).write_text("\n\n".join(f"def alpha_{i}_{n}():\n    pass" for n in "abcdefgh") + "\n")


NAMED_ONLY = "files named without their definitions, for those give a file or a subfolder to --outline"


@pytest.mark.parametrize("asked", [".", "*.py"])
def test_a_folder_or_glob_outline_that_does_not_fit_names_every_file(tmp_path, monkeypatch, asked):
    _six_files(tmp_path)
    code, out = capped("--outline", asked, cwd=tmp_path, cap=600, monkeypatch=monkeypatch)
    assert code == 0
    assert NAMED_ONLY in out
    assert out.endswith(f"/: {' '.join(SIX)}\n")
    assert "alpha" not in out


def test_the_files_whose_names_do_not_fit_are_counted_by_folder_and_tests_come_last(tmp_path, monkeypatch):
    for part in ("aaa", "tests", "zzz"):
        _six_files(tmp_path / part)
    code, out = capped("--outline", ".", cwd=tmp_path, cap=600, monkeypatch=monkeypatch)
    assert code == 0
    assert f"aaa/: {' '.join(SIX)}\n" in out
    assert "more files, not named, in: " in out and "tests (6)" in out


def test_a_named_file_keeps_its_outline_beside_a_folder_that_only_names_fit(tmp_path, monkeypatch):
    (tmp_path / "named.py").write_text(PY)
    _six_files(tmp_path / "sub")
    code, out = capped("--outline", "--names", "named.py", "sub", cwd=tmp_path, cap=600, monkeypatch=monkeypatch)
    assert code == 0
    assert "== named.py\n1-2 plain\n" in out
    assert out.endswith(f"sub/: {' '.join(SIX)}\n")


def _lines(n):
    return "".join(f"x{i:04d} = {i}" + " " * 30 + "\n" for i in range(1, n + 1))


def test_a_file_a_little_over_the_limit_is_printed_whole(tmp_path):
    # 560 such lines print as 25,561 characters with their line numbers: over the 24,000 cap, and within the 29,000
    # that the block crossing it may reach, so the whole file prints and no second call is needed.
    (tmp_path / "big.py").write_text(_lines(560))
    code, out = answer("big.py", cwd=tmp_path)
    assert code == 0
    assert len(out) > 24_000
    assert "over 24000" not in out
    assert out.endswith("560:x0560 = 560" + " " * 30 + "\n")


def test_a_file_far_over_the_limit_is_still_cut(tmp_path):
    (tmp_path / "big.py").write_text(_lines(700))
    code, out = answer("big.py", cwd=tmp_path)
    assert code == 0
    assert "readdef: over 24000 characters" in out


def test_an_env_set_limit_is_respected_exactly_without_the_margin(tmp_path, monkeypatch):
    (tmp_path / "big.py").write_text(_lines(560))
    monkeypatch.setenv("READDEF_MAX_CHARS", "24000")
    code, out = answer("big.py", cwd=tmp_path)
    assert code == 0
    assert "readdef: over 24000 characters" in out


def test_calls_takes_a_dotted_name_as_its_last_name(tmp_path):
    (tmp_path / "a.py").write_text(
        "class Thing:\n    def method(self):\n        pass\n\n\ndef user():\n    Thing().method()\n"
    )
    assert answer("--call-lines", "Thing.method", "a.py", cwd=tmp_path) == (
        0,
        "a.py:7: user:     Thing().method()\n",
    )


def test_calls_and_names_in_one_command(tmp_path):
    (tmp_path / "a.py").write_text("def helper():\n    pass\n\n\ndef user():\n    helper()\n")
    assert answer("user", "--call-lines", "helper", "a.py", cwd=tmp_path) == (
        0,
        "== a.py:5-6\n5:def user():\n6:    helper()\na.py:6: user:     helper()\n",
    )


def test_a_scoped_call_search_says_when_calls_are_outside_the_given_paths(tmp_path):
    (tmp_path / "a.py").write_text("def helper():\n    pass\n\n\ndef user():\n    helper()\n")
    (tmp_path / "b.py").write_text("def other():\n    helper()\n")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "c.py").write_text("def more():\n    helper()\n")
    # Scoped to sub: the calls in a.py and b.py are outside, and one line says so.
    assert answer("--call-lines", "helper", "sub", cwd=tmp_path) == (
        0,
        "sub/c.py:2: more:     helper()\n"
        "readdef: helper has calls outside the given paths, in 2 files, such as a.py (not printed)\n",
    )
    # Unscoped, there is nothing outside, and no line.
    assert answer("--call-lines", "helper", cwd=tmp_path) == (
        0,
        "a.py:6: user:     helper()\nb.py:2: other:     helper()\nsub/c.py:2: more:     helper()\n",
    )


def test_no_code_follows_the_hit_lines_when_a_hit_is_in_no_definition(tmp_path):
    (tmp_path / "a.py").write_text("def f():\n    return 3\n\n\nprint(3)\n")
    assert answer("-e", "3", "--names", "a.py", cwd=tmp_path) == (0, "a.py:2: f:     return 3\na.py:5:print(3)\n")


@pytest.mark.parametrize(("functions", "lines", "shown"), [(3, 2, True), (4, 2, False), (2, 20, True), (2, 21, False)])
def test_code_follows_the_hit_lines_of_at_most_3_definitions_of_40_lines(tmp_path, functions, lines, shown):
    body = "    x = 1\n" * (lines - 2) + "    return 7\n"
    (tmp_path / "a.py").write_text("\n\n".join(f"def f{n}():\n{body}" for n in range(functions)))
    code, out = answer("-e", "return 7", "--names", "a.py", cwd=tmp_path)
    assert code == 0 and out.count("return 7") == functions * (2 if shown else 1), out
    assert ("\n== " in out) is shown


def test_code_after_hit_lines_never_takes_room_from_the_output_limit(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("def f():\n" + "    y = 2\n" * 30 + "    return 7\n")
    code, out = capped("-e", "return 7", "--names", "a.py", cwd=tmp_path, cap=300, monkeypatch=monkeypatch)
    assert (code, out) == (0, "a.py:32: f:     return 7\n")


DEFINED = "def uses():\n    return wanted()\n\n\ndef wanted():\n    return 1\n"


@pytest.mark.parametrize("pattern", ["wanted", "wanted|absent_name"])
def test_the_definition_of_a_searched_name_comes_first(tmp_path, pattern):
    (tmp_path / "a.py").write_text(DEFINED)
    code, out = answer("-e", pattern, "--names", "a.py", cwd=tmp_path)
    assert code == 0 and out.startswith("a.py:5: wanted: def wanted():\na.py:2: uses:     return wanted()\n"), out
    assert out.count("a.py:5: wanted: def wanted():") == 1
    code, out = answer("-e", pattern, "a.py", cwd=tmp_path)
    assert code == 0 and out.index("def wanted():") < out.index("def uses():"), out
    assert out.count("def wanted():") == 1


def test_the_definition_line_of_a_searched_class_comes_before_the_blocks_around_its_uses(tmp_path):
    (tmp_path / "a.py").write_text("def make():\n    return Shape()\n")
    (tmp_path / "z.py").write_text("class Shape:\n    pass\n")
    code, out = answer("-e", "Shape", cwd=tmp_path)
    assert code == 0 and out.startswith("z.py:1:class Shape:\n== a.py:1-2\n"), out


def test_a_pattern_that_is_no_name_keeps_the_order_of_files_and_lines(tmp_path):
    (tmp_path / "a.py").write_text(DEFINED)
    _code, out = answer("-e", "wanted\\(", "--names", "a.py", cwd=tmp_path)
    assert out.startswith("a.py:2: uses:"), out


def test_a_call_with_its_parameters_is_read_as_the_name(tmp_path):
    (tmp_path / "a.py").write_text(DEFINED)
    plain = answer("wanted", "a.py", cwd=tmp_path)
    for typed in ("wanted()", "wanted(int)", "wanted(a, b)"):
        assert answer(typed, "a.py", cwd=tmp_path) == plain
    assert answer("absent_name(a, b)", "a.py", cwd=tmp_path)[1].startswith("readdef: not found: absent_name")


def test_the_tip_for_a_misspelled_name_with_parameters_names_the_corrected_name(tmp_path):
    (tmp_path / "a.py").write_text(DEFINED + "\n\ndef parse_args():\n    pass\n")
    out = answer("parse_argz(x)", "wanted", "a.py", cwd=tmp_path)[1]
    assert "tip: readdef parse_args wanted a.py\n" in out or "showing parse_args" in out, out


@pytest.mark.parametrize("typed", ["F::operator()", "F::operator()(int)", "F::operator()(int a)"])
def test_the_parentheses_of_an_operator_are_part_of_its_name(tmp_path, typed):
    (tmp_path / "op.cpp").write_text("struct F {\n  int operator()(int a) const { return a; }\n};\n")
    code, out = answer(typed, "op.cpp", cwd=tmp_path)
    assert code == 0 and "int operator()(int a) const" in out, out


def test_two_calls_in_one_argument_are_not_read_as_the_first(tmp_path):
    (tmp_path / "a.py").write_text("def load(a):\n    pass\n\n\ndef save(b):\n    pass\n")
    _code, out = answer("load(a), save(b)", "a.py", cwd=tmp_path)
    assert "def load" not in out, out
