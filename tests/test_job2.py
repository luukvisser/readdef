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
        "a.py:2: C:     x = 1\na.py:5: m:         return 2\na.py:9: f:     return 3\n",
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
