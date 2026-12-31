"""In results over folders, source files come before test, example, benchmark, vendored and minified files."""

import pytest
from helpers import HUGE, answer, heads, readdef, write

SUPPORT = (
    "benchmarks/a.py",
    "deps/a.py",
    "examples/a.py",
    "fixtures/a.py",
    "lib/test_a.py",
    "tests/a.py",
    "vendor/a.py",
)
SOURCE = ("lib/b.py", "zz/a.py")


def order(done):
    return [head.partition(":")[0] for head in heads(done)]


def test_listed_definitions_of_source_files_come_first(tmp_path):
    write(tmp_path, dict.fromkeys([*SUPPORT, *SOURCE], HUGE))
    assert order(readdef("same", cwd=tmp_path)) == [*SOURCE, *SUPPORT]


def test_minified_files_come_last(tmp_path):
    write(tmp_path, dict.fromkeys(["a.min.js", "b.js"], "function same() {\n" + "  x;\n" * 250 + "}\n"))
    assert order(readdef("same", cwd=tmp_path)) == ["b.js", "a.min.js"]


@pytest.mark.parametrize(
    "paths, expected",
    [
        ((), ["zz/a.py", "tests/a.py"]),
        (("zz", "tests"), ["tests/a.py", "zz/a.py"]),
        (("tests/a.py", "zz"), ["tests/a.py", "zz/a.py"]),
    ],
)
def test_a_path_that_was_named_is_not_put_last(tmp_path, paths, expected):
    write(tmp_path, dict.fromkeys(["tests/a.py", "zz/a.py"], HUGE))
    assert order(readdef("same", *paths, cwd=tmp_path)) == expected


def test_what_is_below_a_named_folder_of_tests_keeps_its_order(tmp_path):
    write(tmp_path, dict.fromkeys(["test/examples/a.py", "test/unit/a.py"], HUGE))
    assert order(readdef("same", "test", cwd=tmp_path)) == ["test/examples/a.py", "test/unit/a.py"]


@pytest.mark.parametrize("args", [("-e", "def same"), ("--outline", "."), ("--callers", "g")])
def test_hits_outlines_and_callers_of_source_files_come_first(tmp_path, args):
    write(tmp_path, dict.fromkeys(["benchmarks/a.py", "zz/a.py"], "def same():\n    g()\n"))
    code, out = answer(*args, cwd=tmp_path)
    assert code == 0 and -1 < out.find("zz/a.py") < out.find("benchmarks/a.py")
