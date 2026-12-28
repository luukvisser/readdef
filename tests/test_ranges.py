"""readdef: FILE:A-B and whole files."""

import os
import runpy
import shutil
import sys

import pytest
from helpers import (
    CORE,
    LOST,
    USAGE,
    answer,
    block,
    capped,
    function,
    needs_scripts,
    of_lines,
    patched,
    readdef,
    stand_in,
    tool_path,
)

RANGED = "x = 1\n\n\n@dec\ndef one():\n    a\n    b\n\n\ndef two():\n    c\n    d\n"


@pytest.mark.parametrize(
    ("asked", "printed", "note"),
    [
        ("1-5", (1, 7), ""),  # one() starts in the range
        ("3-4", (3, 7), ""),  # its decorator does
        ("5-5", (5, 7), ""),
        ("6-7", (6, 7), "readdef: one runs from 4 to 7\ntip: readdef one a.py\n"),  # the range begins inside one()
        ("6-6", (6, 6), "readdef: one runs from 4 to 7\ntip: readdef one a.py\n"),  # and ends inside it: said once
        ("8-9", (8, 9), ""),
        ("9-11:", (9, 12), ""),
        ("1-10", (1, 12), ""),
    ],
)
def test_a_range_is_printed_and_its_last_function_finished(tmp_path, asked, printed, note):
    (tmp_path / "a.py").write_text(RANGED)
    assert answer("a.py:" + asked, cwd=tmp_path) == (0, block("a.py", RANGED, *printed) + note)


def test_a_range_does_not_finish_a_class_but_a_function_in_it_and_the_outermost_of_two(tmp_path):
    source = "class A:\n    x = 1\n\n    def m(self):\n        def inner():\n            y\n\n        return inner\n"
    source += "\n    z = 2\n"
    (tmp_path / "a.py").write_text(source)
    assert answer("a.py:1-2", cwd=tmp_path) == (0, block("a.py", source, 1, 2))
    assert answer("a.py:1-5", cwd=tmp_path) == (0, block("a.py", source, 1, 8))


@pytest.mark.parametrize(
    ("file", "source"),
    [
        ("a.c", "int f(void) {\n  a;\n}\n"),
        ("a.go", "func f() {\n  a()\n}\n"),
        ("a.js", "function f() {\n  a;\n}\n"),
        ("a.rs", "fn f() {\n  a;\n}\n"),
        ("run", "#!/bin/sh\nf() {\n  a\n}\n"),
    ],
)
def test_a_range_finishes_a_function_in_other_languages(tmp_path, file, source):
    (tmp_path / file).write_text(source)
    count = source.count("\n")
    assert answer("%s:1-%d" % (file, count - 2), cwd=tmp_path) == (0, block(file, source, 1, count))


def test_a_range_of_a_c_file_gets_no_warning_about_braces(tmp_path):
    source = "int f(void) {\n  if (a) {\n    b;\n  }\n}\n"
    (tmp_path / "a.c").write_text(source)
    said = "readdef: f runs from 1 to 5\ntip: readdef f a.c\n"
    assert answer("a.c:2-3", cwd=tmp_path) == (0, block("a.c", source, 2, 3) + said)


@pytest.mark.parametrize("length", [249, 250])
def test_a_range_finishes_a_function_up_to_250_lines(tmp_path, length):
    source = "x = 1\n" + function("f", 0, length)
    (tmp_path / "a.py").write_text(source)
    if length == 249:
        expected = block("a.py", source, 1, 250)
    else:
        expected = block("a.py", source, 1, 2) + "readdef: f runs from 2 to 251\ntip: readdef f a.py\n"
    assert answer("a.py:1-2", cwd=tmp_path) == (0, expected)


def test_a_range_of_more_than_250_lines_is_printed_as_asked(tmp_path):
    source = function("f", 0, 300)
    (tmp_path / "a.py").write_text(source)
    said = "readdef: f runs from 1 to 300\ntip: readdef f a.py\n"
    assert answer("a.py:1-260", cwd=tmp_path) == (0, block("a.py", source, 1, 260) + said)


def test_a_range_past_the_end_says_how_long_the_file_is(tmp_path):
    (tmp_path / "a.py").write_text(RANGED)
    expected = (
        block("a.py", RANGED, 11, 12)
        + "readdef: a.py has 12 lines\nreaddef: two runs from 10 to 12\ntip: readdef two a.py\n"
    )
    assert answer("a.py:11-99", cwd=tmp_path) == (0, expected)
    assert answer("a.py:13-14", cwd=tmp_path) == (1, "readdef: a.py has 12 lines, no line 13\n")


@pytest.mark.parametrize("asked", ["0-2", "3-2"])
def test_a_range_that_is_none_is_bad_use(tmp_path, asked):
    (tmp_path / "a.py").write_text(RANGED)
    done = readdef("a.py:" + asked, cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (2, USAGE, "")


def test_ranges_of_one_file_that_overlap_print_each_line_once(tmp_path):
    (tmp_path / "a.py").write_text(RANGED)
    expected = (
        block("a.py", RANGED, 1, 7)
        + block("a.py", RANGED, 11, 11)
        + "readdef: two runs from 10 to 12\ntip: readdef two a.py\n"
    )
    assert answer("a.py:1-2", "a.py:2-6", "./a.py:11-11", "a.py:3-3", cwd=tmp_path) == (0, expected)
    # One that ends inside what another was finished to, and two that only touch.
    assert answer("a.py:1-5", "a.py:7-9", cwd=tmp_path) == (0, block("a.py", RANGED, 1, 9))
    expected = block("a.py", RANGED, 1, 2) + block("a.py", RANGED, 3, 3)
    assert answer("a.py:1-2", "a.py:3-3", cwd=tmp_path) == (0, expected)


def test_a_range_that_holds_the_end_of_a_long_function_says_nothing_of_it(tmp_path):
    source = function("f", 0, 300)
    (tmp_path / "a.py").write_text(source)
    assert answer("a.py:1-2", "a.py:2-300", cwd=tmp_path) == (0, block("a.py", source, 1, 300))


@needs_scripts
def test_the_files_of_ranges_are_read_by_one_ast_grep_run(tmp_path):
    log = tmp_path / "log"
    real = shutil.which("ast-grep")
    stand_in(tmp_path, "import os, sys\nopen(%r, 'a').write('run\\n')\nos.execv(%r, sys.argv)" % (str(log), real))
    for n in range(5):
        (tmp_path / ("f%d.py" % n)).write_text("def f():\n    pass\n")
    done = readdef(*["f%d.py:1-1" % n for n in range(5)], cwd=tmp_path, path=tmp_path)
    assert (done.returncode, done.stdout.count("2:    pass\n")) == (0, 5)
    assert log.read_text() == "run\n"


@pytest.mark.parametrize("file", ["a.yml", "a.md", "a.txt"])
def test_a_range_of_a_file_without_definitions_needs_no_ast_grep(tmp_path, file):
    source = "# one\ndef f():\n  two: 1\n"
    (tmp_path / file).write_text(source)
    (tmp_path / "bin").mkdir()
    done = readdef(file + ":1-2", cwd=tmp_path, path=tool_path(tmp_path / "bin", "rg"))
    assert (done.returncode, done.stdout, done.stderr) == (0, block(file, source, 1, 2), "")


def test_a_range_splits_lines_at_line_feeds_only(tmp_path):
    (tmp_path / "a.txt").write_bytes(b"a\fb\r\nc\rd\n")
    assert readdef("a.txt:1-2", cwd=tmp_path, text=False).stdout == b"== a.txt:1-2\n1:a\x0cb\n2:c\rd\n"


def test_a_range_of_a_binary_file_is_not_printed(tmp_path):
    (tmp_path / "a.bin").write_bytes(b"a\n\0b\n")
    assert answer("a.bin:1-2", cwd=tmp_path) == (2, "readdef: not searched: a.bin (binary file)\n")


def test_without_a_name_each_file_is_printed_whole_in_the_order_given(tmp_path):
    for file in ("a.py", "b.py", "c.txt"):
        (tmp_path / file).write_text(RANGED)
    assert answer("a.py", cwd=tmp_path) == (0, block("a.py", RANGED, 1, 12))
    expected = block("c.txt", RANGED, 1, 12) + block("b.py", RANGED, 1, 2) + block("a.py", RANGED, 1, 12)
    assert answer("c.txt", "b.py:1-2", "a.py", cwd=tmp_path) == (0, expected)
    expected = block("b.py", RANGED, 10, 12) + block("a.py", RANGED, 1, 12)
    assert answer("b.py:11", "a.py", cwd=tmp_path) == (0, expected)
    # With a name, a file is only where it is looked up.
    assert answer("two", "a.py", cwd=tmp_path) == (0, block("a.py", RANGED, 10, 12))


def test_a_whole_file_given_twice_or_with_a_range_of_it_is_one_block(tmp_path):
    (tmp_path / "a.py").write_text(RANGED)
    assert answer("a.py", "a.py:2-3", "./a.py", cwd=tmp_path) == (0, block("a.py", RANGED, 1, 12))


def test_without_a_name_a_folder_prints_its_files_and_the_rest_is_printed(tmp_path):
    (tmp_path / "a.py").write_text(RANGED)
    (tmp_path / "sub").mkdir()
    said = "readdef: sub is a folder with no files to print\n"
    whole = block("a.py", RANGED, 1, 12)
    assert answer("a.py", "sub", cwd=tmp_path) == (2, said + whole)
    assert answer("a.py:1-1", "sub", cwd=tmp_path) == (2, said + block("a.py", RANGED, 1, 1))
    assert answer(".", cwd=tmp_path) == (0, whole)
    # A folder that holds files prints them whole, after the files named before it.
    (tmp_path / "sub" / "b.py").write_text("def one():\n    pass\n")
    b = block("sub/b.py", "def one():\n    pass\n", 1, 2)
    assert answer("a.py", "sub", cwd=tmp_path) == (0, whole + b)
    assert answer(".", cwd=tmp_path) == (0, whole + b)
    assert answer("sub", cwd=tmp_path) == (0, b)


def test_without_a_name_a_missing_path_is_said_and_the_rest_is_printed(tmp_path):
    (tmp_path / "a.py").write_text(RANGED)
    said = "readdef: no such file or directory: gone.py\n"
    assert answer("gone.py", cwd=tmp_path) == (2, said)
    assert answer("gone.py", "a.py", cwd=tmp_path) == (2, said + block("a.py", RANGED, 1, 12))


def test_without_a_name_an_empty_or_binary_file_is_said(tmp_path):
    (tmp_path / "e.py").write_text("")
    (tmp_path / "a.bin").write_bytes(b"a\n\0b\n")
    empty = "readdef: e.py has 0 lines, no line 1\n"
    assert answer("e.py", cwd=tmp_path) == (1, empty)
    binary = "readdef: not searched: ./a.bin (binary file)\n"
    assert answer("./a.bin", "e.py", cwd=tmp_path) == (2, binary + empty)


def test_whole_files_are_held_to_the_limit_in_the_order_given(tmp_path, monkeypatch):
    for file in ("a.py", "b.py"):
        (tmp_path / file).write_text(of_lines("f", 30))
    code, out = capped("b.py", "a.py", cwd=tmp_path, cap=2000, monkeypatch=monkeypatch)
    said = "readdef: over 2000 characters; not printed, read next: a.py:1-30\n"
    assert (code, out) == (0, block("b.py", of_lines("f", 30), 1, 30) + said)


@pytest.mark.skipif(sys.platform != "linux", reason="needs a file name that is not UTF-8")
def test_a_range_of_a_file_whose_name_is_not_utf8(tmp_path):
    (tmp_path / os.fsdecode(b"a\xff.py")).write_text(RANGED)
    name = "a\ufffd.py"
    done = readdef(os.fsdecode(b"a\xff.py") + ":5-5", cwd=tmp_path)
    said = f"readdef: not searched for definitions: {name} (file name is not UTF-8)\n"
    assert (done.returncode, done.stdout, done.stderr) == (0, said + block(name, RANGED, 5, 5), "")


@pytest.mark.skipif(sys.platform == "win32", reason="needs a file that cannot be read")
def test_a_range_of_a_file_that_cannot_be_read_exits_2(tmp_path):
    (tmp_path / "a.txt").write_text("a\n")
    (tmp_path / "locked").write_text("b\n")
    (tmp_path / "locked").chmod(0)
    if os.access(tmp_path / "locked", os.R_OK):
        pytest.skip("this user reads every file")
    expected = "readdef: cannot read locked: Permission denied\n" + block("a.txt", "a\n", 1, 1)
    assert answer("a.txt:1-1", "locked:1-1", cwd=tmp_path) == (2, expected)


def test_a_range_whose_second_search_failed_exits_2(tmp_path):
    source = "int plain(void) {\n  return 0;\n}\n"
    (tmp_path / "a.cc").write_text(source)
    failing = (
        "import builtins\nreal = builtins.open\n"
        "def open(file, *args, **kwargs):\n"
        "    if str(file).endswith('a.cc') and kwargs.get('encoding') == 'utf-8' and 'errors' not in kwargs:\n"
        "        raise MemoryError\n    return real(file, *args, **kwargs)\n"
        "builtins.open = open"
    )
    done = patched(failing, "a.cc:1-1", cwd=tmp_path)
    expected = LOST + "a.cc: MemoryError\n" + block("a.cc", source, 1, 3)
    assert (done.returncode, done.stdout, done.stderr) == (2, expected, "")


@pytest.mark.parametrize(
    ("asked", "printed", "note"),
    [
        ("8-", (8, 12), ""),
        ("5-", (5, 12), ""),
        ("12-", (12, 12), "readdef: two runs from 10 to 12\ntip: readdef two a.py\n"),
        ("13-", None, "readdef: a.py has 12 lines, no line 13\n"),
    ],
)
def test_a_range_to_the_end_of_the_file(tmp_path, asked, printed, note):
    (tmp_path / "a.py").write_text(RANGED)
    expected = note if printed is None else block("a.py", RANGED, *printed) + note
    assert answer("a.py:" + asked, cwd=tmp_path) == (0 if printed else 1, expected)


@pytest.mark.parametrize(
    ("asked", "printed", "note"),
    [
        ("-3", (10, 12), ""),
        ("-12", (1, 12), ""),
        ("-99", (1, 12), ""),  # more lines than the file has: the whole file
        ("-1", (12, 12), "readdef: two runs from 10 to 12\ntip: readdef two a.py\n"),
    ],
)
def test_a_range_of_the_last_lines_of_the_file(tmp_path, asked, printed, note):
    (tmp_path / "a.py").write_text(RANGED)
    assert answer("a.py:" + asked, cwd=tmp_path) == (0, block("a.py", RANGED, *printed) + note)


def test_ranges_to_and_from_the_end_merge_with_the_others(tmp_path):
    (tmp_path / "a.py").write_text(RANGED)
    expected = block("a.py", RANGED, 1, 2) + block("a.py", RANGED, 5, 12)
    assert answer("a.py:1-2", "a.py:5-", "a.py:-8", cwd=tmp_path) == (0, expected)
    assert answer("a.py:5-,-3", cwd=tmp_path) == (0, block("a.py", RANGED, 5, 12))


@pytest.mark.parametrize("asked", ["0-", "-0"])
def test_a_range_to_or_from_the_end_that_is_none_is_bad_use(tmp_path, asked):
    (tmp_path / "a.py").write_text(RANGED)
    done = readdef("a.py:" + asked, cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (2, USAGE, "")


def test_a_range_to_the_end_of_a_file_that_is_not_parsed(tmp_path):
    (tmp_path / "a.log").write_text("one\ntwo\nthree\n")
    assert answer("a.log:2-", cwd=tmp_path) == (0, block("a.log", "one\ntwo\nthree\n", 2, 3))
    assert answer("a.log:-2", cwd=tmp_path) == (0, block("a.log", "one\ntwo\nthree\n", 2, 3))


def test_a_whole_file_location_spelled_with_a_hash_is_read_under_its_printed_spelling(tmp_path, monkeypatch):
    # Any spelling of an existing file must do: one_spelling() rewrites the files of the matches through
    # not_stdin(), which prefixes a leading #, while outline() keys its definitions by the spelling it is given.
    (tmp_path / "#x.py").write_text("def f():\n    pass\n")
    monkeypatch.chdir(tmp_path)
    locate = runpy.run_path(str(CORE))["locate"]
    blocks, missing, failed, _, _ = locate([("#x.py", 1, 0)])
    assert (missing, failed) == ([], False)
    assert sorted(blocks) == [("./#x.py", 1, 2)]
