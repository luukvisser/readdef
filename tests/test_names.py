"""readdef: several names in one call."""

import pytest
from helpers import SOURCES, TWO, block, readdef


def test_a_decorator_in_the_middle_of_a_line_prints_the_whole_line(tmp_path):
    source = "class K { @a m() {} }\nstruct_ = 1; @b\nclass L {}\n"
    (tmp_path / "a.ts").write_text(source)
    assert readdef("m", "a.ts", cwd=tmp_path).stdout == block("a.ts", source, 1, 1)
    assert readdef("L", "a.ts", cwd=tmp_path).stdout == block("a.ts", source, 2, 3)


@pytest.mark.parametrize("where", [(), ("a.py",)])
def test_several_names_are_printed_in_file_order_and_a_duplicate_counts_once(tmp_path, where):
    (tmp_path / "a.py").write_text(TWO)
    (tmp_path / "b.py").write_text("def one():\n    pass\n")
    done = readdef("two,one,two", *(where or (".",)), cwd=tmp_path)
    expected = block("a.py", TWO, 1, 2) + block("a.py", TWO, 5, 9)
    if not where:
        expected += block("b.py", "def one():\n    pass\n", 1, 2)
    assert (done.returncode, done.stdout.replace("== ./", "== "), done.stderr) == (0, expected, "")


@pytest.mark.parametrize(("names", "missing"), [("one,b,c", "bc"), ("b,one", "b"), ("b,c", "bc"), ("one,b,b", "b")])
def test_a_missing_name_among_several_is_named_and_exits_1_only_when_none_is_found(tmp_path, names, missing):
    (tmp_path / "a.py").write_text(TWO)
    done = readdef(names, "a.py", cwd=tmp_path)
    expected = block("a.py", TWO, 1, 2) if "one" in names else ""
    lines = "".join("readdef: not found: %s\n" % name for name in missing)
    assert (done.returncode, done.stdout, done.stderr) == (0 if expected else 1, lines + expected, "")


def test_each_of_several_names_is_matched_whole(tmp_path):
    (tmp_path / "a.py").write_text("def one_more():\n    pass\ndef another_two():\n    pass\n")
    done = readdef("one,two", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (1, "readdef: not found: one\nreaddef: not found: two\n", "")


def test_definitions_of_two_names_on_the_same_line_are_printed_once(tmp_path):
    source = "function a() {} function b$() {}\n"
    (tmp_path / "a.js").write_text(source)
    done = readdef("a,b$", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, block("a.js", source, 1, 1), "")


@pytest.mark.parametrize("file", SOURCES)
def test_all_names_of_a_file_are_found_in_one_search(tmp_path, file):
    source, names = SOURCES[file]
    (tmp_path / file).write_text(source)
    done = readdef(",".join(names), cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    heads = {line.removeprefix("== ").removeprefix("./") for line in done.stdout.splitlines() if line[:2] == "=="}
    assert heads >= {"%s:%d-%d" % (file, *span) for span in names.values()}
