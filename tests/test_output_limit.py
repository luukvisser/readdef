"""readdef: READDEF_MAX_CHARS."""

import os
import random
import re
import shlex
import shutil
import subprocess
import sys

import pytest
from helpers import (
    CHOSEN,
    DEFINITION,
    READDEF,
    UNSEARCHABLE,
    WANTED,
    answer,
    assert_next_is_new,
    block,
    capped,
    core,
    of_lines,
    readdef,
    real_rg,
    repository_of,
)


def followed(*args, cwd, cap, monkeypatch):
    """The numbered lines that a call prints, then those of each call that its last line names."""
    printed = []
    for _ in range(100):
        out = capped(*args, cwd=cwd, cap=cap, monkeypatch=monkeypatch)[1]
        path = None
        for line in out.splitlines():
            if m := re.match(r"== (.*):\d+-\d+$", line):
                path = m[1]
            elif m := re.match(r"(\d+):(.*)", line):
                printed.append((path, int(m[1]), m[2]))
        said = re.match(r"readdef: over \d+ characters; .*read next: (.*)", out.splitlines()[-1])
        if not said:
            return printed
        args = shlex.split(said[1])
    raise AssertionError("no end")


def numbered(path, source, first=1, last=None):
    lines = source.split("\n")[:-1]
    return [(path, n, lines[n - 1]) for n in range(first, (last or len(lines)) + 1)]


THREE = of_lines("one", 10) + of_lines("two", 40) + of_lines("three", 5)


@pytest.mark.parametrize(
    "args",
    [("one,two,three", "a.py"), ("a.py:1-10,11-50,51-55",), ("-e", "def |a = ")],
)
def test_a_block_that_does_not_fit_is_named_and_a_smaller_one_after_it_is_printed(tmp_path, args, monkeypatch):
    (tmp_path / "a.py").write_text(THREE)
    names = "not printed: two; " if args[0] == "one,two,three" else "not printed, "
    note = f"readdef: over 1000 characters; {names}read next: a.py:11-50\n"
    code, out = capped(*args, cwd=tmp_path, cap=1000, monkeypatch=monkeypatch)
    assert (code, out) == (0, block("a.py", THREE, 1, 10) + block("a.py", THREE, 51, 55) + note)


def test_the_line_asked_for_of_a_block_that_does_not_fit_is_printed(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(THREE)
    code, out = capped("a.py:1", "a.py:11", "a.py:51", cwd=tmp_path, cap=1000, monkeypatch=monkeypatch)
    assert code == 0 and {"1", "11", "51"} <= {line.partition(":")[0] for line in out.splitlines()}, out
    assert_next_is_new(out)


def test_the_line_that_names_the_rest_counts_in_the_cap(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(THREE)
    note = "readdef: over %d characters; not printed, read next: a.py:11-50\n"
    both = block("a.py", THREE, 1, 10) + block("a.py", THREE, 51, 55)
    cap = len(both) + len(note % 999)
    assert capped("one,two,three", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch) == (0, both + note % cap)
    _, out = capped("one,two,three", cwd=tmp_path, cap=cap - 1, monkeypatch=monkeypatch)
    assert len(out) < cap and block("a.py", THREE, 51, 55) not in out


# The class is lines 1-16, its method lines 15-16.
WITH_METHOD = (
    "class C:\n" + "".join(f"    a{n} = '{'x' * 40}'\n" for n in range(12)) + "\n    def m(self):\n        pass\n"
)


@pytest.mark.parametrize("args", [("C,m", "a.py"), ("C", "a.py", "a.py:15-16")], ids=["names", "location"])
def test_lines_of_a_printed_block_are_not_named_to_read_next(tmp_path, args, monkeypatch):
    (tmp_path / "a.py").write_text(WITH_METHOD)
    whole = block("a.py", WITH_METHOD, 1, 16)
    assert capped(*args, cwd=tmp_path, cap=len(whole) + 10, monkeypatch=monkeypatch) == (0, whole)


def test_the_list_to_read_next_keeps_the_files_with_lines_not_printed(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(WITH_METHOD)
    (tmp_path / "b.py").write_text(of_lines("other", 10))
    whole = block("a.py", WITH_METHOD, 1, 16)
    note = "readdef: over %d characters; not printed, read next: b.py:1-10\n"
    cap = len(whole) + len(note % 999)
    assert capped("C,m,other", ".", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch) == (0, whole + note % cap)


def test_the_rest_of_a_cut_block_names_the_lines_inside_it_once(tmp_path, monkeypatch):
    # The method, lines 2-22, is nearly all of the class: neither fits, so the class is cut.
    method = "".join(f"        a{n} = '{'x' * 40}'\n" for n in range(20))
    (tmp_path / "a.py").write_text("class C:\n    def m(self):\n" + method)
    _, out = capped("C,m", "a.py", cwd=tmp_path, cap=500, monkeypatch=monkeypatch)
    assert re.search(r"; cut after line \d+; not printed, read next: a\.py:\d+-22\n\Z", out), out


def test_a_class_printed_past_the_limit_names_none_of_its_lines(tmp_path, monkeypatch):
    monkeypatch.delenv("READDEF_MAX_CHARS", raising=False)  # only the own limit is crossed by a last block
    attributes = "".join(f"    a{n} = '{'x' * 50}'\n" for n in range(380))
    source = "class Big:\n" + attributes + "\n    class Nested:\n        def inner(self):\n            pass\n"
    (tmp_path / "a.py").write_text(source)
    whole = block("a.py", source, 1, 385)
    assert 24_000 < len(whole) < 29_000
    assert answer("inner,Nested,Big", "a.py", cwd=tmp_path) == (0, whole)


def test_a_block_over_the_cap_leaves_half_of_it_to_the_messages(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(of_lines("one", 100))
    names = ",".join("gone%03d" % n for n in range(200))
    _, out = capped("one," + names, "a.py", cwd=tmp_path, cap=2000, monkeypatch=monkeypatch)
    assert 800 < sum(len(line) + 1 for line in out.splitlines() if "not found" in line) <= 1000
    assert "\n2:    a = " in out


def test_output_of_exactly_the_cap_is_printed_as_it_is(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(THREE)
    whole = block("a.py", THREE, 1, 10) + block("a.py", THREE, 11, 50)
    assert capped("one,two", cwd=tmp_path, cap=len(whole), monkeypatch=monkeypatch) == (0, whole)
    _, out = capped("one,two", cwd=tmp_path, cap=len(whole) - 1, monkeypatch=monkeypatch)
    assert out.startswith(block("a.py", THREE, 1, 10) + "readdef: over ")


def test_the_cap_counts_characters_not_bytes(tmp_path, monkeypatch):
    source = of_lines("wide", 30, "é€" * 20)
    (tmp_path / "a.py").write_text(source, encoding="utf-8")
    whole = block("a.py", source, 1, 30)
    assert len(whole.encode()) > len(whole) + 1000
    assert capped("wide", cwd=tmp_path, cap=len(whole), monkeypatch=monkeypatch) == (0, whole)


def test_one_definition_over_the_cap_is_cut_and_the_next_calls_give_every_line_once(tmp_path, monkeypatch):
    source = of_lines("long", 200)
    (tmp_path / "a.py").write_text(source)
    code, out = capped("long", cwd=tmp_path, cap=2000, monkeypatch=monkeypatch)
    said = re.search(r"\nreaddef: over 2000 characters; cut after line (\d+); not printed, read next: (.*)\n$", out)
    assert code == 0 and said and out.startswith("== a.py:1-%s\n1:def long():\n" % said[1])
    assert said[2] == "a.py:%d-200" % (int(said[1]) + 1)
    assert followed("long", cwd=tmp_path, cap=2000, monkeypatch=monkeypatch) == numbered("a.py", source)


def test_a_range_inside_a_function_is_not_widened_to_the_function(tmp_path):
    source = of_lines("long", 100)
    (tmp_path / "a.py").write_text(source)
    said = "readdef: long runs 1-100\n"
    assert answer("a.py:40-100", cwd=tmp_path) == (0, block("a.py", source, 40, 100) + said)


def test_blocks_of_several_files_over_the_cap_are_all_reached(tmp_path, monkeypatch):
    sources = {"a b.py": of_lines("one", 90), "c.py": of_lines("two", 25) + of_lines("three", 70)}
    for file, source in sources.items():
        (tmp_path / file).write_text(source)
    got = followed("one,two,three", cwd=tmp_path, cap=1500, monkeypatch=monkeypatch)
    assert sorted(got) == numbered("a b.py", sources["a b.py"]) + numbered("c.py", sources["c.py"])


@pytest.mark.parametrize("cap", [1, 60, 1000])
def test_a_line_longer_than_the_cap_is_cut_and_the_calls_end(tmp_path, cap, monkeypatch):
    source = "def f():\n    a = '%s'\n    return a\n" % ("x" * 5000)
    (tmp_path / "a.py").write_text(source)
    got = followed("f", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)
    assert [line[:2] for line in got] == [("a.py", 1), ("a.py", 2), ("a.py", 3)]
    assert got[1][2].endswith(" [cut]") and len(got[1][2]) < max(cap, 100)
    outputs = capped("a.py:2-3", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)[1]
    assert "; line 2 is cut; " in outputs


def test_the_default_cap_is_24000_characters(tmp_path):
    source = of_lines("long", 600)
    (tmp_path / "a.py").write_text(source)
    _, out = answer("long", cwd=tmp_path)
    assert 23_000 < len(out) <= 24_000 and out.splitlines()[-1].startswith("readdef: over 24000 characters; cut ")


@pytest.mark.parametrize("value", ["", "0", "-1", "1.5", "1_000", "many", " 5"])
def test_a_cap_that_is_no_positive_integer_exits_2(tmp_path, value, monkeypatch):
    if not value and sys.platform == "win32":
        pytest.skip("Windows does not pass an empty environment variable to a program")
    (tmp_path / "a.py").write_bytes(DEFINITION)
    monkeypatch.setenv("READDEF_MAX_CHARS", value)
    said = "readdef: READDEF_MAX_CHARS is not a positive integer: %r\n" % value
    assert answer("plain", cwd=tmp_path) == (2, said)


def test_messages_are_printed_before_blocks_over_the_cap_and_the_exit_code_stays(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(of_lines("one", 30))
    code, out = capped("one,absent", "a.py", cwd=tmp_path, cap=1000, monkeypatch=monkeypatch)
    assert code == 0 and out.startswith("readdef: not found: absent\n== a.py:1-16\n")


def test_many_messages_are_bounded_and_leave_half_to_the_blocks(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(of_lines("one", 10))
    names = ",".join("gone%03d" % n for n in range(200))
    code, out = capped("one," + names, "a.py", cwd=tmp_path, cap=2000, monkeypatch=monkeypatch)
    assert code == 0 and block("a.py", of_lines("one", 10), 1, 10) in out
    assert re.search(r"\nreaddef: over 2000 characters; lines of messages left out: \d+\n", out)
    assert out.startswith("readdef: not found: gone000\n")


def test_e_bounds_its_hit_lines_and_keeps_what_it_could_not_search(tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_text("KEY\n" * 300)
    code, out = capped("-e", "KEY", "a.txt", "no/x", cwd=tmp_path, cap=600, monkeypatch=monkeypatch)
    assert code == 0 and len(out) <= 600 and out.startswith("readdef: no such file or directory: no/x\n")
    assert "readdef: hits left out: 250, in 1 files\n" in out
    named = re.search(r"; hit lines not printed; read next: a\.txt:(\d+)-50; number of hits in: a\.txt \(250\)\n$", out)
    assert named and re.findall(r"(?m)^a\.txt:(\d+):KEY$", out) == [str(n) for n in range(1, int(named[1]))]


def test_a_long_class_that_does_not_fit_is_named_by_one_line(tmp_path, monkeypatch):
    members = "".join("    def m%d(self):\n        pass\n" % n for n in range(80))
    (tmp_path / "a.py").write_text(of_lines("one", 45) + "class C:\n" + members)
    _, out = capped("a.py:1", "a.py:46", cwd=tmp_path, cap=2500, monkeypatch=monkeypatch)
    assert out.endswith("read next: a.py:46\n")
    assert "its members:" in capped("a.py:46", cwd=tmp_path, cap=2500, monkeypatch=monkeypatch)[1]


def test_e_names_the_hit_lines_that_the_cap_leaves_out_as_places_to_read(tmp_path, monkeypatch):
    # Every third line has no hit, so the places are several ranges. Each hit is its own one-line statement.
    lines = ["C%03d = '%s %s'" % (n, "gap" if n % 3 == 2 else "KEY", "x" * 150) for n in range(60)]
    (tmp_path / "m.py").write_text("".join(line + "\n" for line in lines))
    code, out = capped("-e", "KEY", cwd=tmp_path, cap=3000, monkeypatch=monkeypatch)
    said = re.search(r"\nreaddef: over 3000 characters; not printed, read next: (m\.py:[\d,-]+)\n$", out)
    assert code == 0 and said and "lines of messages left out" not in out
    printed = [int(n) for n in re.findall(r"(?m)^== m\.py:(\d+)-\d+\n", out)]
    monkeypatch.delenv("READDEF_MAX_CHARS")
    named = re.findall(r"(?m)^(\d+):", answer(said[1], cwd=tmp_path)[1])
    assert printed + [int(n) for n in named] == [n for n in range(1, 61) if n % 3]


def named_or_counted(out, files):
    """How many of `files` `out` names, and how many more it says there are, in places or in files to read next."""
    return sum(file in out for file in files) + sum(int(n) for n in re.findall(r"and (\d+) more (?:files|in)", out))


def test_e_counts_the_hits_of_the_files_that_cannot_be_named_as_places(tmp_path, monkeypatch):
    files = ["a_file_with_a_long_name_%02d.txt" % n for n in range(30)]
    for file in files:
        (tmp_path / file).write_text("KEY %s\n" % ("x" * 60))
    code, out = capped("-e", "KEY", cwd=tmp_path, cap=800, monkeypatch=monkeypatch)
    said = out.split("\n")[-2]
    assert code == 0 and said.startswith("readdef: over 800 characters; hit lines not printed; read next: a_file")
    assert "; number of hits in: a_file" in said and "lines of messages left out" not in out
    assert named_or_counted(out, files) == len(files) and len(out) <= 800, out


GROUP = "package a\nconst (\n\tFirst = iota\n\t// %s\n\tSecond\n)\n" % ("x" * 2000)


LONG_COMMENT = "# about\n" * 35 + "def noted():\n" + "    pass\n" * 200


SECTION = "# Top\n" + ("x" * 100 + "\n") * 30 + "".join("## S%02d\ntext\n" % n for n in range(14))


AGAIN = "foo = [\n" + "    %r,\n" % ("x" * 40) * 30 + "]\nfoo = 2\n"


# file, source, what is asked before it, and a note of the block that the cap leaves out
@pytest.mark.parametrize(
    "case",
    [
        ("a.py", AGAIN, "foo", "foo also assigned: a.py:33\n"),
        ("a.py", LONG_COMMENT, "noted", "[comment: a.py:1-35, 35 lines]\n"),
        ("a.go", GROUP, "Second", "a.go:4-5 in group a.go:2-6\n"),
        ("a.md", SECTION, "# Top", "readdef: 4 more subheadings under a.md:1-31: rg -n '^ {0,3}#' -- a.md\n"),
    ],
    ids=["also-assigned", "comment", "group", "subheadings"],
)
@pytest.mark.parametrize("cut", [False, True], ids=["left-out", "cut"])
def test_what_is_said_of_a_block_is_said_when_the_cap_takes_the_block(tmp_path, monkeypatch, case, cut):
    file, source, name, note = case
    (tmp_path / file).write_text(source)
    (tmp_path / "0.py").write_text(of_lines("big", 30))
    args = (name, file) if cut else ("big", name, "0.py", file)
    cap = 1000 if cut else len(block("0.py", of_lines("big", 30), 1, 30)) + 150
    code, out = capped(*args, cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)
    assert code == 0 and "read next: " in out and out.count(note) == 1, out


def test_the_warning_about_braces_is_said_when_the_cap_takes_its_block(tmp_path, monkeypatch):
    file, source, name, _, _ = CHOSEN["an end that the searches disagree on"]
    (tmp_path / file).write_text(source)
    (tmp_path / "0.py").write_text(of_lines("big", 30))
    cap = len(block("0.py", of_lines("big", 30), 1, 30)) + 150
    code, out = capped("big", name, "0.py", file, cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)
    said = rf"\nreaddef: the braces of {file}:\d+-\d+ do not match: .*\nreaddef: over {cap} characters; not printed"
    assert code == 0 and re.search(said, out), out


# A range that begins or ends inside functions: the innermost one at each end is named, no class and no other function.
NESTED = (
    "class Box:\n"
    "    def outer(self):\n"
    "        a = 1\n"
    "        def inner():\n"
    "            b = 2\n"
    "            return b\n"
    "        return inner\n"
    "\n"
    "    def small(self):\n"
    "        pass\n"
    "\n"
    "    def last(self):\n"
    "        c = 3\n"
    "        return c\n"
)


@pytest.mark.parametrize(
    ("asked", "named"),
    [
        ("5-13", ["inner runs 4-6"]),  # it ends inside last() too, which is finished
        ("5-6", ["inner runs 4-6", "outer runs 2-7"]),
        ("7-10", ["outer runs 2-7"]),
        ("9-10", []),
        ("1-8", []),
    ],
)
def test_a_range_names_the_innermost_function_at_each_of_its_ends(tmp_path, asked, named):
    (tmp_path / "a.py").write_text(NESTED)
    code, out = answer("a.py:" + asked, cwd=tmp_path)
    assert code == 0 and re.findall(r"(?m)^readdef: (.* runs .*)$", out) == named


def test_a_range_says_nothing_of_a_section_or_of_a_file_without_lines(tmp_path):
    (tmp_path / "a.md").write_text("# Top\none\ntwo\nthree\n")
    (tmp_path / "a.py").write_text(NESTED)
    assert answer("a.md:2-3", cwd=tmp_path) == (0, "== a.md:2-3\n2:one\n3:two\n")
    assert answer("a.py", cwd=tmp_path) == (0, block("a.py", NESTED, 1, 14))


# Ranges and -e print the lines of a file that ast-grep cannot read, and say why its definitions were not searched.
@pytest.mark.parametrize("file", ["big.py", "latin.py"])
def test_a_range_of_a_file_that_ast_grep_cannot_read_says_so(tmp_path, file):
    content, why = UNSEARCHABLE[file]
    (tmp_path / file).write_bytes(content)
    code, out = answer(file + ":1-2", cwd=tmp_path)
    said = f"readdef: not searched for definitions: {file} ({why})\n"
    assert code == 0 and out.startswith(said) and f"\n== {file}:1-2\n1:def plain():\n2:    pass\n" in out


def test_e_in_a_file_that_ast_grep_cannot_read_says_so(tmp_path):
    content, why = UNSEARCHABLE["big.py"]
    (tmp_path / "big.py").write_bytes(content)
    said = f"readdef: not searched for definitions: big.py ({why})\n"
    assert answer("-e", "def plain", cwd=tmp_path) == (0, said + "big.py:1:def plain():\n")


def test_a_range_of_text_or_markdown_says_nothing_of_definitions(tmp_path):
    (tmp_path / "a.txt").write_bytes(b"one\ntwo\n")
    (tmp_path / "a.md").write_bytes(b"one\ntwo\n")
    expected = "== a.md:1-2\n1:one\n2:two\n== a.txt:1-2\n1:one\n2:two\n"
    assert answer("a.md:1-2", "a.txt:1-2", cwd=tmp_path) == (0, expected)


def test_replaced_characters_are_said_once_per_file(tmp_path):
    (tmp_path / "a.txt").write_bytes(b"one \xe9\ntwo \xe9\nreal \xef\xbf\xbd\nfour \xe9\n")
    out = answer("a.txt:1-4", cwd=tmp_path)[1]
    assert out.endswith("\nreaddef: not UTF-8: a.txt, replaced characters in lines 1-2, 4\n")
    assert answer("a.txt:3-3", cwd=tmp_path) == (0, "== a.txt:3-3\n3:real \ufffd\n")


def test_a_comment_after_a_byte_order_mark_is_printed_with_its_function(tmp_path):
    source = "# about\ndef plain():\n    pass\n"
    (tmp_path / "a.py").write_bytes(b"\xef\xbb\xbf" + source.encode())
    assert answer("plain", cwd=tmp_path) == (0, block("a.py", "\ufeff" + source, 1, 3))


def test_a_quote_after_a_backslash_in_an_ansi_c_string_of_bash_stays_in_it(tmp_path):
    source = "x=$'it\\'s'\n\n# about\nplain() {\n  :\n}\n"
    (tmp_path / "a.sh").write_text(source)
    assert answer("plain", cwd=tmp_path) == (0, block("a.sh", source, 3, 6))


@pytest.mark.parametrize("how", [("plain", "-"), pytest.param(("-e", "plain", "-"))])
def test_a_folder_called_minus_is_a_folder_and_not_the_input(tmp_path, how):
    (tmp_path / "-").mkdir()
    (tmp_path / "-" / "a.py").write_bytes(DEFINITION)
    # ./- so the leading dash of the block's file is not read as an option.
    assert answer(*how, cwd=tmp_path) == (0, block("./-/a.py", DEFINITION.decode(), 1, 2))
    assert answer("-/a.py:1", cwd=tmp_path) == (0, block("./-/a.py", DEFINITION.decode(), 1, 2))


def test_the_next_call_for_a_name_that_starts_with_a_hash_reads_it_as_a_file(tmp_path, monkeypatch):
    source = of_lines("long", 200)
    (tmp_path / "#a.py").write_text(source)
    printed = followed("long", cwd=tmp_path, cap=2000, monkeypatch=monkeypatch)
    assert [(n, text) for _, n, text in printed] == [(n, text) for _, n, text in numbered("#a.py", source)]


@pytest.mark.skipif(sys.platform == "win32", reason="needs to close an open file of a child")
def test_a_closed_stdout_exits_2(tmp_path):
    (tmp_path / "a.py").write_bytes(DEFINITION)
    command = [sys.executable, "-I", str(READDEF), "plain"]
    done = subprocess.run(command, cwd=tmp_path, preexec_fn=lambda: os.close(1), stderr=subprocess.PIPE, check=False)
    assert done.returncode == 2 and b"Traceback" not in done.stderr, done.stderr


@pytest.mark.parametrize("value", ["9" * 5000, "1" * 19], ids=["5000 digits", "19 digits"])
def test_a_limit_with_too_many_digits_is_refused_as_any_bad_value(tmp_path, monkeypatch, value):
    monkeypatch.setenv("READDEF_MAX_CHARS", value)
    done = readdef("plain", cwd=tmp_path)
    expected = f"readdef: READDEF_MAX_CHARS is not a positive integer: {value!r}\n"
    assert (done.returncode, done.stdout, done.stderr) == (2, expected, "")


# A comment left out above a function is said of its block, also when a range asks for exactly that block.
def test_the_note_of_a_comment_left_out_stays_when_a_range_asks_for_the_same_lines(tmp_path):
    source = "# about\n" * 35 + "def plain():\n    pass\n"
    (tmp_path / "a.py").write_text(source)
    out = answer("plain", "a.py", cwd=tmp_path)[1]
    assert "[comment: a.py:1-35, 35 lines]\n" in out
    assert answer("plain", "a.py", "a.py:36-37", cwd=tmp_path) == (0, out)


def test_a_warning_of_ripgrep_about_an_ignore_file_is_not_a_failed_search(tmp_path):
    # Without git, ripgrep's second search runs: it exits 1 for no hit and warns about the glob.
    (tmp_path / ".git").mkdir()
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "a.py").write_bytes(DEFINITION)
    (tmp_path / "sub" / ".ignore").write_text("{a\n")
    (tmp_path / "bin").mkdir()
    path = real_rg(tmp_path / "bin")
    if os.name == "posix":
        (tmp_path / "bin" / "ast-grep").symlink_to(shutil.which("ast-grep"))
    else:  # a virtual environment's ast-grep is not beside the python.exe that runs
        path = f"{path}{os.pathsep}{os.path.dirname(shutil.which('ast-grep'))}"
    done = readdef("-e", "NOMATCH", "sub", cwd=tmp_path, path=path)
    assert (done.returncode, done.stdout, done.stderr) == (1, "readdef: no hit: NOMATCH\n", "")


def bad_lines(out):
    """The line numbers that the output prints with a replaced character, and the notes about them."""
    printed = [int(n) for n in re.findall(r"(?m)^(?:a\.txt:)?(\d+):.*\ufffd", out)]
    return printed, re.findall(r"(?m)^readdef: not UTF-8: (.*), replaced characters in lines (.*)$", out)


@pytest.mark.parametrize("how", [("a.txt",), pytest.param(("-e", "plain", "a.txt"))])
def test_the_note_of_replaced_characters_is_short_and_of_printed_lines_only(tmp_path, monkeypatch, how):
    pair = b"plain \xe9 %03d " + b"x" * 90 + b"\nplain %03d\n"
    (tmp_path / "a.txt").write_bytes(b"".join(pair % (n, n) for n in range(200)))
    code, out = capped(*how, cwd=tmp_path, cap=2000, monkeypatch=monkeypatch)
    printed, notes = bad_lines(out)
    first = ", ".join(map(str, printed[:10]))
    assert code == 0 and notes == [("a.txt", f"{first} and {len(printed) - 10} more")], out
    assert len(out) > 1500  # the note takes little room from the lines


def test_the_note_of_replaced_characters_says_nothing_of_a_block_that_is_left_out(tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_bytes((b"one " * 12 + b"\xe9\n") * 3)
    (tmp_path / "b.txt").write_bytes((b"x" * 100 + b" \xe9\n") * 40)
    code, out = capped("a.txt", "b.txt", cwd=tmp_path, cap=1000, monkeypatch=monkeypatch)
    assert code == 0 and bad_lines(out)[1] == [("a.txt", "1-3")] and "read next: b.txt:1-40\n" in out, out


def test_the_note_of_replaced_characters_is_not_of_what_the_cap_cuts_off_a_line(tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_bytes(b"x" * 3000 + b" \xe9\n")
    code, out = capped("a.txt", cwd=tmp_path, cap=1000, monkeypatch=monkeypatch)
    assert code == 0 and "[cut]" in out and "not UTF-8" not in out, out


@pytest.mark.parametrize("files", [30, 60, 100])
def test_the_note_of_replaced_characters_takes_room_only_for_the_files_that_are_printed(tmp_path, files):
    source = b"".join(b"a = %02d \xe9 %s\nb = %02d %s\n" % (n, b"x" * 30, n, b"y" * 30) for n in range(20))
    names = ["file_%03d.txt" % n for n in range(files)]
    for name in names:
        (tmp_path / name).write_bytes(source)
    code, out = answer(*names, cwd=tmp_path)
    # Full but for less than one more file of about 2,000 characters; the file that crosses the limit is finished.
    assert code == 0 and 22_000 < len(out) <= 29_000, len(out)
    printed = re.findall(r"(?m)^== (.*):1-40$", out)
    assert printed == re.findall(r"(?m)^readdef: not UTF-8: (.*), replaced", out)


def test_the_note_of_replaced_characters_takes_room_only_for_the_hit_lines_that_are_printed(tmp_path, monkeypatch):
    for n in range(120):
        (tmp_path / ("file_%03d.txt" % n)).write_bytes(b"KEY \xe9\n")
    code, out = capped("-e", "KEY", cwd=tmp_path, cap=6000, monkeypatch=monkeypatch)
    printed = re.findall(r"(?m)^(file_\d+\.txt):1:KEY", out)
    assert code == 0 and printed == re.findall(r"(?m)^readdef: not UTF-8: (.*), replaced", out), out
    assert len(printed) > 30, out
    # The line that names the next call stays the last one, after the note.
    assert out.splitlines()[-1].startswith("readdef: over 6000 characters; hit lines not printed; read next: "), out


@pytest.mark.parametrize("cap", range(1000, 1200, 7))
def test_a_cut_block_with_replaced_characters_stays_in_the_cap(tmp_path, monkeypatch, cap):
    (tmp_path / "a.txt").write_bytes(b"z \xe9\n" * 1000)
    out = capped("a.txt", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)[1]
    printed = re.findall(r"(?m)^(\d+):z", out)
    assert len(printed) > 50 and f"replaced characters in lines 1-{printed[-1]}\n" in out, out


@pytest.mark.parametrize("cap", [1200, 800])
def test_definitions_listed_without_source_that_the_cap_leaves_out_are_named(tmp_path, monkeypatch, cap):
    files = ["a_file_with_a_long_name_%02d.py" % n for n in range(40)]
    for file in files:
        (tmp_path / file).write_text(of_lines("same", 20))
    code, out = capped("same", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)
    assert code == 0 and "lines of messages left out" not in out and "hit" not in out, out
    assert f"readdef: over {cap} characters; definitions not printed; " in out
    if cap == 1200:  # some are named as places, some are too long for that and are counted
        assert "; definitions not printed; read next: a_file" in out, out
    assert "number of definitions in: a_file_with_a_long_name_" in out, out
    assert named_or_counted(out, files) == len(files) and len(out) <= cap, out  # none is left unsaid


# What the given paths have of a name stays named beside the place of its definition outside them.
@pytest.mark.parametrize(
    ("files", "said", "lines"),
    [
        ({"sub/a.py": "Wanted = 1\ny = wanted\n"}, "near: Wanted sub/a.py:1; ", ""),
        ({"sub/x.rb": "wanted\n"}, "in files of a type readdef does not read: sub/x.rb; ", "sub/x.rb:1:wanted\n"),
        ({"sub/a.py": "Wanted = 1\n"}, "near: Wanted sub/a.py:1; ", ""),
    ],
)
def test_what_the_paths_have_of_a_name_stays_beside_where_it_is_defined(tmp_path, files, said, lines):
    repository_of(tmp_path, {**files, "other/b.py": WANTED})
    expected = f"readdef: not found: wanted; {said}defined at other/b.py:1 (outside the given paths)\n{lines}"
    header = " (not found: wanted; showing wanted, outside the given paths)\n"
    expected += block("other/b.py", WANTED, 1, 2).replace("\n", header, 1)
    assert answer("wanted", "sub", cwd=tmp_path) == (0 if lines else 1, expected)


@pytest.mark.parametrize(
    "asked", ["1" * 19, "9" * 5000, "1-" + "9" * 5000, "9" * 19 + "-" + "9" * 19, "1,1-2," + "1" * 19]
)
def test_a_line_number_with_too_many_digits_is_bad_use(tmp_path, asked):
    (tmp_path / "a.py").write_bytes(DEFINITION)
    assert answer("a.py:" + asked, cwd=tmp_path) == (2, "readdef: a line number has more than 18 digits\n")


def test_a_line_number_of_18_digits_is_read(tmp_path):
    (tmp_path / "a.py").write_bytes(DEFINITION)
    number = "9" * 18
    assert answer("a.py:" + number, cwd=tmp_path) == (1, f"readdef: a.py has 2 lines, no line {number}\n")


@pytest.mark.skipif(sys.platform != "linux" or not shutil.which("bash"), reason="needs bash and a name not UTF-8")
def test_the_next_call_for_a_name_that_is_not_utf8_runs_in_bash(tmp_path):
    name = os.fsdecode(b"b\xe9'.py")
    (tmp_path / name).write_text(of_lines("long", 200))
    env = {**os.environ, "READDEF_MAX_CHARS": "2000"}
    command = [sys.executable, "-I", str(READDEF), name]
    out = subprocess.run(command, cwd=tmp_path, env=env, capture_output=True, text=True, check=False).stdout
    refs = out.splitlines()[-1].partition("read next: ")[2]
    assert refs.startswith("$'b\\351\\047.py:"), out
    script = f"{shlex.quote(sys.executable)} -I {shlex.quote(str(READDEF))} {refs}"
    done = subprocess.run(["bash", "-c", script], cwd=tmp_path, capture_output=True, text=True, check=False)
    assert done.returncode == 0 and "\n200:    a = " in done.stdout, done.stdout


def test_the_next_call_quotes_a_leading_equals_sign_which_zsh_would_expand(tmp_path, monkeypatch):
    (tmp_path / "=z.py").write_text(of_lines("long", 200))
    out = capped("=z.py:1-200", cwd=tmp_path, cap=2000, monkeypatch=monkeypatch)[1]
    refs = out.splitlines()[-1].partition("read next: ")[2]
    assert refs.startswith("'=z.py:") and shlex.split(refs)[0].endswith("-200"), out
    out = capped("./=z.py:1-200", cwd=tmp_path, cap=2000, monkeypatch=monkeypatch)[1]
    assert "read next: ./=z.py:" in out, out  # there the `=` does not start the word


@pytest.mark.skipif(sys.platform == "win32", reason="needs a file name with a newline")
def test_a_line_of_a_file_whose_name_has_a_newline_can_be_asked(tmp_path):
    (tmp_path / "a\nb.py").write_bytes(DEFINITION)
    said = block("a\nb.py", DEFINITION.decode(), 1, 2)
    assert answer("a\nb.py:1", cwd=tmp_path) == (0, said)
    assert answer("a\nb.py:1-2", cwd=tmp_path) == (0, said)
    # Without such a file, an argument of several lines that ends in a number is what it was: here a heading.
    assert answer("foo\nbar:3", cwd=tmp_path) == (1, "readdef: not found: foo\nbar:3\n")
    # With the newline right before the `:`, it names a file also when there is none.
    code, out = answer("foo\n:3", cwd=tmp_path)
    assert code == 2 and "no such file or directory" in out, out


def test_the_command_for_more_subheadings_takes_a_name_that_starts_with_minus(tmp_path, monkeypatch):
    (tmp_path / "-a.md").write_text(SECTION)
    out = capped("# Top", "./-a.md", "-a.md", cwd=tmp_path, cap=1000, monkeypatch=monkeypatch)[1]
    command = shlex.split(out.partition("more subheadings under ./-a.md:1-31: ")[2].partition("\n")[0])
    assert command[:1] == ["rg"], out
    done = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True, check=False)
    assert done.returncode == 0 and len(done.stdout.splitlines()) == 15, done.stderr


def test_every_reference_to_a_file_that_starts_with_a_hash_can_be_given_back(tmp_path):
    (tmp_path / "#q").mkdir()
    (tmp_path / "#q" / "a.py").write_text("def hh():\n    return other\n")
    expected = block("./#q/a.py", "def hh():\n    return other\n", 1, 2)
    assert answer("hh", cwd=tmp_path) == (0, expected)
    assert answer("./#q/a.py:1-2", cwd=tmp_path) == (0, expected)
    code, out = answer("other", cwd=tmp_path)
    assert (code, out) == (1, "readdef: not found: other; the word is at './#q/a.py:2'\n")
    ref = shlex.split(out.partition("the word is at ")[2].strip())  # the quoted reference pastes back
    assert answer(*ref, cwd=tmp_path)[0] == 0


@pytest.mark.parametrize("cap", [1000, 60])
def test_a_list_of_members_that_is_cut_names_the_whole_class(tmp_path, monkeypatch, cap):
    source = "class C:\n" + "".join("    def m%d(self):\n        pass\n" % n for n in range(120))
    (tmp_path / "a.py").write_text(source)
    out = capped("a.py:1", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)[1]
    said = re.search(r"lines of the list of members left out: (\d+), of the class (a\.py:1-241)", out)
    assert said, out
    # The number is that of the members that are missing, also when none is printed.
    assert int(said[1]) == 120 - len(re.findall(r"(?m)^a\.py:\d+ m\d+$", out)), out
    monkeypatch.delenv("READDEF_MAX_CHARS")
    assert answer(said[2], cwd=tmp_path) == (0, block("a.py", source, 1, 241))


@pytest.mark.parametrize("cap", range(1000, 1400, 23))
def test_the_words_that_name_the_whole_class_count_in_the_cap(tmp_path, monkeypatch, cap):
    # The header, with its comment, is cut too: then the file is named for the rest of it and for the whole class.
    name = "a_long_name_%s.py" % ("x" * 180)
    members = "".join("    def m%d(self):\n        pass\n" % n for n in range(120))
    (tmp_path / name).write_text(("# %s\n" % ("y" * 70)) * 18 + "class C:\n" + members)
    out = capped(name + ":19", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)[1]
    assert "cut after line " in out and f"of the class {name}:1-259" in out, out


def test_the_room_for_the_note_of_replaced_characters_is_what_the_note_grows_by():
    module = core()
    note_of, line_spans = module.note_of, module.line_spans
    chance = random.Random(1)  # noqa: S311 - the same cases on every run
    for _ in range(100):
        noted, printed = {}, set()
        for _ in range(30):  # single lines and blocks, in any order: the note can also get shorter
            numbers = [chance.randint(1, 60) for _ in range(chance.choice((1, 1, 1, 4, 25)))]
            module.CALL.replaced.clear()
            module.CALL.replaced.update({at: ("a", number) for at, number in enumerate(numbers)})
            cost, added = module.note_growth(noted, range(len(numbers)))
            before = len(note_of("a", line_spans(printed))) if printed else 0
            printed.update(numbers)
            assert cost == len(note_of("a", line_spans(printed))) - before, (sorted(printed), numbers)
            module.note_added(noted, added)
            assert noted == {"a": (line_spans(printed), len(printed))}


def test_the_runs_of_replaced_lines_are_not_gone_through_for_each_line_of_a_cut_block(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.txt").write_bytes(b"z \xe9\nk\n" * 3000)
    module = core()
    line_spans, handled = module.line_spans, []

    def counted(numbers, spans=()):
        numbers, spans = list(numbers), list(spans)
        handled.append(len(numbers) + len(spans))
        return line_spans(numbers, spans)

    module.line_spans = counted
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("READDEF_MAX_CHARS", "24000")
    assert module.answer(module.Request(["a.txt"])) == 0
    printed = len(re.findall(r"(?m)^\d+:", capsys.readouterr().out))
    assert printed > 2000 and sum(handled) < 30 * 6000, (printed, sum(handled))


# A class of 120 methods in a function: a line of the class gives its list of members, a range there also says where
# the function around it runs.
METHODS = (
    "def outer():\n    class C:\n"
    + "".join("        def m%d(self):\n            pass\n" % n for n in range(120))
    + "    return C\n"
)


RUNS = "readdef: outer runs 1-243\n"


@pytest.mark.parametrize("cap", [700, 1200])
def test_what_a_range_says_is_no_member_of_a_list_that_is_cut(tmp_path, monkeypatch, cap):
    (tmp_path / "n.py").write_text(METHODS)
    out = answer("n.py:2", "n.py:2-2", cwd=tmp_path)[1]
    assert out.endswith("n.py:241 m119\n" + RUNS)  # outer is over 60 lines
    out = capped("n.py:2", "n.py:2-2", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)[1]
    said = re.search(r"lines of the list of members left out: (\d+), of the class n\.py:2-242", out)
    assert said and int(said[1]) == 120 - len(re.findall(r"(?m)^n\.py:\d+ m\d+$", out)), out
    assert out.count(RUNS) == 1, out


def test_what_a_range_says_is_said_when_the_cap_takes_the_list_of_members(tmp_path, monkeypatch):
    (tmp_path / "n.py").write_text(METHODS)
    (tmp_path / "a.txt").write_text(("one " * 12 + "\n") * 3)
    out = capped("a.txt:1-3", "n.py:2", "n.py:2-2", cwd=tmp_path, cap=900, monkeypatch=monkeypatch)[1]
    assert RUNS in out and "read next: n.py:2\n" in out and " m0\n" not in out, out


def test_a_line_and_a_range_of_a_section_keep_its_subheadings(tmp_path):
    (tmp_path / "a.md").write_text("# Top\none\n## Sub\ntwo\n")
    expected = "== a.md:1-2\n1:# Top\n2:one\na.md:3 ## Sub\n"
    assert answer("a.md:1", "a.md:1-2", cwd=tmp_path) == (0, expected)


def test_the_count_of_messages_left_out_stands_before_the_line_that_names_the_next_call(tmp_path, monkeypatch):
    for n in range(15):  # too long to be printed: listed without their source
        (tmp_path / ("a_file_with_a_long_name_%02d.py" % n)).write_text(of_lines("same", 260))
    names = ",".join(["same", *("gone%03d" % n for n in range(80))])
    out = capped(names, cwd=tmp_path, cap=2000, monkeypatch=monkeypatch)[1]
    counted, named = out.splitlines()[-2:]
    assert "lines of messages left out: " in counted and "definitions not printed; read next: " in named, out


def test_the_words_of_the_line_that_names_the_hit_lines_are_taken_from_its_room():
    hits_left = core().hits_left
    hits = [("file_%02d.py" % n, 1, 1, 1) for n in range(30)]
    whole = hits_left(hits, sys.maxsize, 1000)
    assert hits_left(hits, len(whole), 1000) == whole
    for room in range(100, len(whole)):
        line = hits_left(hits, room, 1000)
        named = line.partition("; number of hits in: ")[0]
        assert "; read next: file_00.py:1-1" in named and len(named) < room, (room, line)


# The hit lines of files without definitions are messages: their note takes room from the block, both when they are
# cut to fit (the first limit) and when all of them fit (the second).
@pytest.mark.parametrize("cap", [2600, 3800])
def test_the_note_of_the_hit_lines_takes_room_from_the_blocks(tmp_path, monkeypatch, cap):
    for n in range(20):
        (tmp_path / ("file_%02d.txt" % n)).write_bytes(b"KEY \xe9\n")
    (tmp_path / "a.py").write_text("def f():\n    KEY = 1\n" + "    a = '%s'\n" % ("y" * 90) * 24)
    out = capped("-e", "KEY", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)[1]
    assert "\n1:def f():\n" in out and "replaced characters" in out, out


def test_the_note_of_a_cut_first_line_takes_room_from_it(tmp_path, monkeypatch):
    name = "n" * 200 + ".txt"
    (tmp_path / name).write_bytes(b"\xe9 " + b"x" * 5000 + b"\nshort\n")
    out = capped(name, cwd=tmp_path, cap=2000, monkeypatch=monkeypatch)[1]
    assert " [cut]\n" in out and "replaced characters in lines 1\n" in out, out


def test_the_note_of_a_file_is_counted_once_for_its_blocks(tmp_path, monkeypatch):
    name = "n" * 200 + ".txt"
    (tmp_path / name).write_bytes(b"\xe9 one\n" * 10)
    (tmp_path / "big.txt").write_text(("x" * 100 + "\n") * 100)
    blocks = "".join(
        "== %s:%d-%d\n" % (name, a, a + 1) + "".join("%d:\ufffd one\n" % n for n in (a, a + 1)) for a in (1, 4)
    )
    note = "readdef: not UTF-8: %s, replaced characters in lines 1-2, 4-5\n" % name
    rest = "readdef: over %d characters; not printed, read next: big.txt:1-100\n"
    cap = len(blocks + note + rest % 1000)  # exactly what both blocks of the first file take
    args = (name + ":1-2,4-5", "big.txt")
    assert capped(*args, cwd=tmp_path, cap=cap, monkeypatch=monkeypatch) == (0, blocks + note + rest % cap)


def test_a_line_and_a_range_that_give_one_block_keep_the_list_of_members(tmp_path):
    (tmp_path / "a.py").write_text("class C:\n" + "".join("    def m%d(self):\n        pass\n" % n for n in range(120)))
    alone = answer("a.py:1", cwd=tmp_path)
    assert "a.py:240 m119\n" in alone[1]
    assert answer("a.py:1", "a.py:1-1", cwd=tmp_path) == alone


def test_what_a_range_says_stays_when_a_heading_gives_the_same_lines(tmp_path):
    (tmp_path / "a.md").write_text("# Top\none\n## Sub\ntwo\n")
    expected = "== a.md:3-4\n3:## Sub\n4:two\nreaddef: a.md has 4 lines\n"
    assert answer("# Sub", "a.md", "a.md:3-99", cwd=tmp_path) == (0, expected)


def test_e_never_puts_a_hit_line_under_the_heading_of_another_block(tmp_path, monkeypatch):
    def long(name, hit):
        return "def %s():\n" % name + "    %s\n" % hit * 6 + "    pass\n" * 300

    (tmp_path / "a.py").write_text(long("a", "KEY = '%s'" % ("x" * 150)))
    (tmp_path / ("b" * 200 + ".py")).write_text(long("b", "KEY"))
    for cap in range(600, 1800, 40):  # one of these leaves room for a short line, not for a long one or a heading
        out = capped("-e", "KEY", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)[1]
        heading = ""
        for line in out.splitlines():
            if line.startswith("== "):
                heading = line
            elif m := re.match(r"\d+:\s*KEY(.*)", line):
                assert heading.startswith("== a.py:" if m[1] else "== " + "b" * 200), (cap, out)


def test_two_dollars_before_a_quote_of_bash_start_no_ansi_c_string(tmp_path):
    source = "x=$$'a\\'\n\n# about\nplain() {\n  :\n}\n"
    (tmp_path / "a.sh").write_text(source)
    assert answer("plain", cwd=tmp_path) == (0, block("a.sh", source, 3, 6))


# At most 250 lines, too long for one call.
WIDE = "def huge():\n" + "".join("    value_%d = %d  # %s\n" % (n, n, "x" * 150) for n in range(2, 251))


@pytest.mark.parametrize("asked", [200, 250])
def test_a_line_past_where_a_huge_function_is_cut_gets_the_lines_around_it_alone(tmp_path, asked):
    (tmp_path / "a.py").write_text(WIDE)
    code, out = answer("a.py:%d" % asked, cwd=tmp_path)
    # Not also the start of the function, which was not asked for.
    assert code == 0 and out.startswith(f"== a.py:{asked - 40}-{min(asked + 40, 250)}\n"), out[:200]
    assert f"\n{asked}:    value_{asked} = {asked}  #" in out and "read next: a.py:1-" in out, out[-200:]


def test_a_name_asked_with_a_line_past_the_cut_still_prints_its_start(tmp_path):
    (tmp_path / "a.py").write_text(WIDE)
    code, out = answer("huge", "a.py:200", cwd=tmp_path)
    assert code == 0 and "\n1:def huge():\n" in out and "\n200:" in out, out[:200]


def test_a_line_near_the_top_of_a_huge_function_prints_it_from_the_top_as_far_as_fits(tmp_path):
    (tmp_path / "a.py").write_text(WIDE)
    code, out = answer("a.py:20", cwd=tmp_path)
    assert code == 0 and "excerpt" not in out and "\n100:" in out and "cut after line" in out, out[-200:]


@pytest.mark.parametrize("cap", [1500, 4000])
def test_a_small_limit_still_shows_the_line_asked_for(tmp_path, monkeypatch, cap):
    source = "def huge():\n" + "".join("    value_%d = %d\n" % (n, n) for n in range(2, 301))
    (tmp_path / "a.py").write_text(source)
    code, out = capped("a.py:250", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)
    assert code == 0 and "\n250:    value_250 = 250\n" in out and len(out) <= cap, out


FOLDERS = 300


@pytest.mark.parametrize(
    "args",
    [
        ("-e", "KEY"),
        ("-e", "KEY", "--names"),
        ("--call-lines", "target"),
        ("--callers", "target"),
        ("target",),
        ("f*",),
        (),
        ("--outline",),
    ],
    ids=str,
)
def test_many_files_in_many_folders_stay_in_the_limit_and_are_counted(tmp_path, args, monkeypatch):
    for n in range(FOLDERS):
        folder = tmp_path / "pk" / ("some-package-name-%04d" % n)
        folder.mkdir(parents=True)
        (folder / "index.py").write_text(
            'def f%d():\n    return "KEY"\n\n\ndef target():\n    pass\n\n\ndef use():\n    target()\n' % n
        )
    code, out = capped(*args, "pk", cwd=tmp_path, cap=2000, monkeypatch=monkeypatch)
    assert code == 0 and len(out) <= 2000, out
    # A count said of a folder is at least the files of it that are not named, and never more than it has.
    for folder, count in re.findall(r"(pk[\w./-]*) \((\d+)\)", out):
        holds = len(list((tmp_path / folder).rglob("*.py"))) if (tmp_path / folder).is_dir() else 1
        assert int(count) <= holds, out


def test_the_lines_to_read_next_are_a_short_list_and_the_hits_beyond_it_are_counted(tmp_path):
    (tmp_path / "a.py").write_text("send()\n\n" * 3000)
    (tmp_path / "b.py").write_text("send()\n" * 100)
    code, out = answer("--call-lines", "send", "a.py", "b.py", cwd=tmp_path)
    last = out.splitlines()[-1]
    named = re.search(r"; read next: a\.py:([\d,-]+); number of hits in: a\.py \((\d+)\), b\.py \(100\)$", last)
    assert code == 0 and named, last
    assert len(named[1]) < 1000
    # The list goes on where the printed lines end, and every hit is printed, listed or counted.
    printed = len(re.findall(r"^a\.py:\d+:send", out, re.MULTILINE))
    spots = named[1].split(",")
    assert spots[0] == f"{2 * printed + 1}-{2 * printed + 1}"
    assert printed + len(spots) + int(named[2]) == 3000


def test_lines_given_by_number_take_the_room_before_names(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(of_lines("aaa", 30) + of_lines("zzz", 30))
    code, out = capped("aaa", "a.py:31-60", cwd=tmp_path, cap=2500, monkeypatch=monkeypatch)
    assert code == 0 and "== a.py:31-60\n" in out and "def aaa" not in out, out
    assert "read next: a.py:1-30" in out, out


def test_names_take_the_room_in_the_order_asked(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(of_lines("aaa", 30) + of_lines("zzz", 30))
    code, out = capped("zzz", "aaa", "a.py", cwd=tmp_path, cap=2500, monkeypatch=monkeypatch)
    assert code == 0 and "== a.py:31-60\n" in out and "def aaa" not in out, out


def test_the_lines_asked_take_the_room_before_the_end_of_their_definition(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(of_lines("aaa", 30) + of_lines("zzz", 60))
    code, out = capped("aaa", "a.py:31-45", cwd=tmp_path, cap=2600, monkeypatch=monkeypatch)
    assert code == 0 and "== a.py:31-45\n" in out and "45:" in out and "46:" not in out, out
    assert "def aaa" in out and "read next: a.py:46-90" in out, out
    code, out = capped("a.py:31-45", cwd=tmp_path, cap=8000, monkeypatch=monkeypatch)
    assert code == 0 and "90:" in out and "read next" not in out, out


@pytest.mark.parametrize(("asked", "cap"), [(("t.py:1-10", "t.py:5-"), 4000), (("aaa", "t.py:61-", "t.py"), 4000)])
def test_an_open_range_is_asked_up_to_its_end(tmp_path, monkeypatch, asked, cap):
    (tmp_path / "t.py").write_text(of_lines("aaa", 40) + of_lines("zzz", 60))
    code, out = capped(*asked, cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)
    assert code == 0 and re.search(r"(?m)^61:", out), out[-300:]


def test_a_long_class_asked_first_keeps_its_place(tmp_path, monkeypatch):
    methods = "".join("    def m%d(self):\n        pass\n" % n for n in range(100))
    (tmp_path / "a.py").write_text("class Long:\n" + methods + of_lines("other", 40))
    code, out = capped("Long", "other", "a.py", cwd=tmp_path, cap=2500, monkeypatch=monkeypatch)
    assert code == 0 and "readdef: Long runs to line 201" in out and "def other" not in out, out


def test_a_block_that_does_not_fit_is_printed_in_part_when_the_output_is_nearly_empty(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(of_lines("one", 700))
    (tmp_path / "b.py").write_text(of_lines("two", 3))
    code, out = capped("a.py:1-700", "b.py:1-3", cwd=tmp_path, monkeypatch=monkeypatch)
    assert code == 0 and len(out) > 20_000 and "read next: a.py:" in out, out[-300:]


def test_a_small_block_keeps_its_room_before_a_large_one_asked_before_it(tmp_path, monkeypatch):
    source = of_lines("first", 10) + of_lines("big", 170) + of_lines("small", 10)
    (tmp_path / "a.py").write_text(source)
    _, out = capped("first,big,small", "a.py", cwd=tmp_path, cap=10_000, monkeypatch=monkeypatch)
    # The large one takes what is left, so it is the one that is cut.
    assert out.startswith(block("a.py", source, 1, 10)) and block("a.py", source, 181, 190) in out, out[:600]
    assert out.endswith("; cut after line 172; not printed, read next: a.py:173-180\n"), out[-200:]


def test_the_block_asked_first_keeps_its_place_before_a_small_one(tmp_path, monkeypatch):
    source = of_lines("big", 175) + of_lines("small", 10)
    (tmp_path / "a.py").write_text(source)
    _, out = capped("big,small", "a.py", cwd=tmp_path, cap=10_000, monkeypatch=monkeypatch)
    assert out.startswith(block("a.py", source, 1, 175)), out[:200]
    assert out.endswith("; not printed: small; read next: a.py:176-185\n"), out[-200:]


def written(folder, files):
    """Write `files`, each a path with the names and lengths of its functions; the source of each."""
    sources = {}
    for path, functions in files.items():
        (folder / path).parent.mkdir(exist_ok=True)
        sources[path] = "".join(of_lines(name, lines) for name, lines in functions)
        (folder / path).write_text(sources[path])
    return sources


def headers(out):
    return [line.removeprefix("== ") for line in out.splitlines() if line.startswith("== ")]


def test_a_block_asked_by_name_keeps_its_room_before_a_small_hit(tmp_path, monkeypatch):
    written(tmp_path, {"a.py": [("first", 5), ("big", 170)]})
    (tmp_path / "b.py").write_text("def hit():\n    send()\n" + f"    b = '{'x' * 40}'\n" * 14)
    monkeypatch.setenv("READDEF_MAX_CHARS", "10000")
    _, out = answer("first", "big", "a.py", cwd=tmp_path, pattern=["-e", "send", "b.py"])
    assert "a.py:6-175" in headers(out), out[-300:]
    assert "not printed, read next: " in out, out[-300:]  # the hit has no name to give


def test_small_source_and_large_source_come_before_small_tests(tmp_path, monkeypatch):
    written(tmp_path, {"src/a.py": [("load", 5)], "src/b.py": [("load", 170)], "tests/test_a.py": [("load", 15)]})
    _, out = capped("load", "src/*.py", "tests/*.py", cwd=tmp_path, cap=10_000, monkeypatch=monkeypatch)
    assert headers(out) == ["src/a.py:1-5", "src/b.py:1-170"], out[-300:]


def test_each_name_gets_a_definition_before_one_gets_its_others(tmp_path, monkeypatch):
    written(tmp_path, {"a.py": [("load", 5)], "b.py": [("load", 40)], "c.py": [("save", 170)]})
    _, out = capped("load", "save", "a.py", "b.py", "c.py", cwd=tmp_path, cap=10_000, monkeypatch=monkeypatch)
    assert headers(out)[:2] == ["a.py:1-5", "c.py:1-170"], out[-300:]


@pytest.mark.parametrize(("lines", "passes"), [(17, True), (22, False)])
def test_a_block_of_a_tenth_of_the_limit_is_small(tmp_path, monkeypatch, lines, passes):
    written(tmp_path, {"a.py": [("first", 5), ("big", 172), ("last", lines)]})
    _, out = capped("first,big,last", "a.py", cwd=tmp_path, cap=10_000, monkeypatch=monkeypatch)
    assert (f"a.py:178-{177 + lines}" in headers(out)) is passes, out[-300:]


def test_a_range_that_runs_on_is_as_small_as_the_lines_asked(tmp_path, monkeypatch):
    written(tmp_path, {"a.py": [("first", 5)], "b.py": [("big", 170)], "c.py": [("long", 200)]})
    _, out = capped("a.py:1-5", "b.py:1-170", "c.py:1-15", cwd=tmp_path, cap=10_000, monkeypatch=monkeypatch)
    assert "c.py:1-15" in headers(out), out[-300:]


def test_a_name_with_a_printed_definition_is_not_said_to_be_missed(tmp_path, monkeypatch):
    written(tmp_path, {"a.py": [("load", 5)], "b.py": [("load", 300)], "c.py": [("fill", 100)]})
    _, out = capped("load", "fill", "a.py", "b.py", "c.py", cwd=tmp_path, cap=10_000, monkeypatch=monkeypatch)
    assert "read next: b.py:" in out and "not printed: load" not in out, out[-300:]


def test_a_name_whose_lines_another_block_holds_is_not_said_to_be_missed(tmp_path, monkeypatch):
    body = "".join(f"        v{n} = '{'x' * 40}'\n" for n in range(101))
    save = "    def save(self):\n" + "".join(f"        s{n} = '{'x' * 40}'\n" for n in range(22))
    (tmp_path / "a.py").write_text("class C:\n    def load(self):\n" + body + save + of_lines("tail", 201))
    _, out = capped("C", "load", "tail", "a.py", cwd=tmp_path, cap=8000, monkeypatch=monkeypatch)
    assert "not printed: tail;" in out, out[-300:]


def test_blocks_that_no_name_asked_for_add_no_name_to_the_missed(tmp_path, monkeypatch):
    written(tmp_path, {"a.py": [("one", 5)], "b.py": [("two", 300)], "c.py": [("three", 300)]})
    _, out = capped("a.py:1-5", "c.py:1-300", "two", "b.py", cwd=tmp_path, cap=8000, monkeypatch=monkeypatch)
    assert "not printed: two;" in out, out[-300:]


def hits_in(folder, count, lines=5):
    """`count` files in `folder`/lib, each a function of `lines` lines that calls send()."""
    (folder / "lib").mkdir()
    for n in range(count):
        (folder / f"lib/f{n:02}.py").write_text(
            f"def hit{n}():\n    send()\n" + f"    b = '{'x' * 40}'\n" * (lines - 2)
        )


def test_many_unasked_hits_take_no_room_from_the_names_asked(tmp_path):
    source = written(tmp_path, {"a.py": [("n0", 200), ("n1", 300)]})["a.py"]
    hits_in(tmp_path, 40)
    _, out = answer("n0", "n1", "a.py", cwd=tmp_path, pattern=["-e", "send", "lib"])
    assert block("a.py", source, 1, 200) in out and block("a.py", source, 201, 500) in out, out[-900:]
    assert "not printed: n" not in out and "lib/f00.py:1-5" in out and len(out) <= 29_000, (len(out), out[-900:])


def test_a_name_that_does_not_fit_is_cut_into_the_room_before_unasked_hits_fill_it(tmp_path):
    written(tmp_path, {"a.py": [("huge", 600)]})
    hits_in(tmp_path, 24, 10)
    _, out = answer("huge", "a.py", cwd=tmp_path, pattern=["-e", "send", "lib"])
    assert headers(out)[0].startswith("a.py:1-") and len(headers(out)) == 1, headers(out)
    assert "read next: a.py:" in out and 20_000 < len(out) <= 29_000, (len(out), out[-600:])


def test_a_name_is_cut_into_what_a_printed_one_leaves_not_filled_with_hits(tmp_path, monkeypatch):
    written(tmp_path, {"a.py": [("first", 80), ("huge", 600)]})
    hits_in(tmp_path, 24, 10)
    monkeypatch.setenv("READDEF_MAX_CHARS", "10000")
    _, out = answer("first", "huge", "a.py", cwd=tmp_path, pattern=["-e", "send", "lib"])
    assert [h.startswith("a.py:") for h in headers(out)] == [True, True], headers(out)
    assert len(out) <= 10_000 and "read next: a.py:" in out, (len(out), out[-600:])


def test_a_name_with_a_line_printed_beside_another_one_is_not_said_to_be_missed(tmp_path, monkeypatch):
    written(tmp_path, {"b.py": [("mid", 10), ("big", 100)]})
    _, out = capped("mid", "big", "b.py:20", "b.py", cwd=tmp_path, cap=3000, monkeypatch=monkeypatch)
    assert "20:" in out and "read next: " in out and "not printed: big" not in out, out[-600:]


def test_a_test_file_given_by_its_name_ranks_as_source(tmp_path, monkeypatch):
    written(tmp_path, {"src/a.py": [("load", 5)], "src/b.py": [("load", 175)], "tests/test_a.py": [("load", 15)]})
    _, out = capped("load", "src/*.py", "tests/test_a.py", cwd=tmp_path, cap=10_000, monkeypatch=monkeypatch)
    assert "tests/test_a.py:1-15" in headers(out), out[-300:]


def test_of_two_ranges_the_one_asked_first_keeps_its_place(tmp_path, monkeypatch):
    written(tmp_path, {"a.py": [("one", 170)], "b.py": [("two", 170)]})
    _, out = capped("b.py:1-170", "a.py:1-170", cwd=tmp_path, cap=10_000, monkeypatch=monkeypatch)
    assert "b.py:1-170" in headers(out), headers(out)


def test_what_is_read_next_is_named_in_the_order_asked(tmp_path, monkeypatch):
    written(tmp_path, {"a.py": [("first", 175), ("big", 100), ("small", 17)]})
    _, out = capped("first,big,small", "a.py", cwd=tmp_path, cap=10_000, monkeypatch=monkeypatch)
    assert out.endswith("; not printed: big, small; read next: a.py:176-275,276-292\n"), out[-200:]


def calls_send(folder, count, deep="lib"):
    """`count` files in `folder`/`deep`, each a short function that calls send()."""
    (folder / deep).mkdir(parents=True)
    for n in range(count):
        (folder / deep / f"handler_{n:03}.py").write_text(f"def hit{n}():\n    send()\n    b = 1\n")


@pytest.mark.parametrize("cap", [5000, 10_000])
def test_places_of_unasked_hits_take_no_room_from_a_block_that_is_cut(tmp_path, monkeypatch, cap):
    deep = "packages/service/handlers/notifications"
    source = written(tmp_path, {"a.py": [("first", cap // 70), ("huge", 600)]})["a.py"]
    calls_send(tmp_path, cap // 250, deep)
    monkeypatch.setenv("READDEF_MAX_CHARS", str(cap))
    _, out = answer("first", "huge", "a.py", cwd=tmp_path, pattern=["-e", "send", "packages"])
    assert len(out) <= cap and block("a.py", source, 1, cap // 70) in out, (len(out), out[-600:])
    # The block that is cut has all but the little that the last line takes.
    assert len(out) > cap - 200 and "handler_" not in out and "(and " in out, (len(out), out[-600:])


@pytest.mark.parametrize("files", [1, 150])
def test_unasked_hit_lines_take_no_room_from_a_block_that_is_cut(tmp_path, files):
    written(tmp_path, {"a.py": [("small", 5), ("huge", 600)]})
    (tmp_path / "lib").mkdir()
    for n in range(files):
        (tmp_path / f"lib/f{n:03}.py").write_text("send()\n" * (160 if files == 1 else 2))
    _, out = answer("small", "huge", "a.py", cwd=tmp_path, pattern=["-e", "send", "lib", "--names"])
    assert 23_500 < len(out) <= 24_000 and headers(out) == ["a.py:1-5", headers(out)[1]], (len(out), out[-600:])
    assert "read next: a.py:" in out and "hit lines not printed" in out, out[-600:]


def test_unasked_hit_lines_get_the_room_that_the_blocks_asked_leave(tmp_path):
    source = written(tmp_path, {"a.py": [("big", 430)]})["a.py"]
    (tmp_path / "x.py").write_text("send()\n" * 400)
    _, out = answer("big", "a.py", cwd=tmp_path, pattern=["-e", "send", "x.py", "--names"])
    assert block("a.py", source, 1, 430) in out and "x.py:1:send()" in out and len(out) <= 24_000, (
        len(out),
        out[-600:],
    )


def test_the_places_of_unasked_hits_give_way_to_a_block_asked_that_fits_without_them(tmp_path, monkeypatch):
    # Without that, `small` takes the room of `big`, which was asked first.
    deep = "packages/service/handlers/notifications"
    source = written(tmp_path, {"a.py": [("big", 158), ("small", 10)]})["a.py"]
    calls_send(tmp_path, 24, deep)
    monkeypatch.setenv("READDEF_MAX_CHARS", "9000")
    _, out = answer("big", "small", "a.py", cwd=tmp_path, pattern=["-e", "send", "packages"])
    assert block("a.py", source, 1, 158) in out and len(out) <= 9000, (len(out), out[-900:])


def test_a_name_that_two_requests_found_is_not_said_to_be_missed(tmp_path):
    (tmp_path / "a.py").write_text("class C:\n    def load(self):\n" + "        a = 1\n" * 9)
    written(tmp_path, {"b.py": [("load", 900)], "c.py": [("mid", 100)]})
    _, out = answer("C.load", "load", "mid", "a.py", "b.py", "c.py", cwd=tmp_path)
    assert "read next: b.py:" in out and "not printed: load" not in out, out[-300:]


def test_the_block_that_is_cut_is_the_next_one_to_take_room(tmp_path, monkeypatch):
    written(tmp_path, {"a.py": [("first", 5)], "tests/test_a.py": [("slow", 300)], "src/b.py": [("load", 300)]})
    args = "first", "slow", "load", "a.py", "tests/*.py", "src/*.py"
    _, out = capped(*args, cwd=tmp_path, cap=10_000, monkeypatch=monkeypatch)
    assert headers(out)[1].startswith("src/b.py:1-") and "not printed: slow;" in out, out[-600:]


@pytest.mark.parametrize("hit", ["send()\n", "def hit():\n    send()\n"], ids=["hit line", "block"])
@pytest.mark.parametrize(
    ("cap", "small"),
    [(None, 5), (None, 60), (None, 150), (None, 250), (None, 300), (5000, 5), (5000, 150), (12000, 60), (12000, 250)],
)
def test_the_lines_around_get_only_the_room_left_beside_a_cut_block(tmp_path, monkeypatch, cap, small, hit):
    line = "    v = '%s'\n" % ("x" * 60)
    (tmp_path / "a.py").write_text("def small():\n" + line * (small - 1) + "def fa():\n" + line * 499)
    names = []
    for n in range(5):
        (tmp_path / f"f{n}.py").write_text(f"def long{n}():\n" + line * 999)
        names.append(f"f{n}.py:500")
    (tmp_path / "x.py").write_text(hit)
    if cap:
        monkeypatch.setenv("READDEF_MAX_CHARS", str(cap))
    _, out = answer("small", "fa", "a.py", *names, cwd=tmp_path, pattern=["-e", "send", "x.py"])
    assert len(out) <= (cap or 29_000), len(out)
    if cut := re.search(r"== a\.py:%d-(\d+)\n" % (small + 1), out):
        assert int(cut[1]) - small >= 10, out[:200]


def test_a_limit_that_is_set_holds_beside_lines_asked_of_many_files(tmp_path, monkeypatch):
    line = "    v = '%s'\n" % ("x" * 20)
    (tmp_path / "a.py").write_text("def small():\n" + line * 67 + "def fa():\n" + line * 101)
    names = []
    for n in range(40):
        (tmp_path / f"f{n}.py").write_text(f"def long{n}():\n" + line * 999)
        names.append(f"f{n}.py:500")
    for cap in (2000, 8000):
        monkeypatch.setenv("READDEF_MAX_CHARS", str(cap))
        _, out = answer("small", "a.py", *names, cwd=tmp_path)
        assert len(out) <= cap, (cap, len(out))


@pytest.mark.parametrize("whole", ["one.py", "one.py:1-", "one.py:1-400"])
def test_a_file_asked_for_keeps_its_lines_before_unasked_hits(tmp_path, whole):
    source = "def one():\n" + "".join(f"    a{n} = '{'x' * 30}'\n" for n in range(399))
    (tmp_path / "one.py").write_text(source)
    (tmp_path / "x.py").write_text("send()\n" * 2000)
    _, out = answer(whole, cwd=tmp_path, pattern=["-e", "send", "x.py", "--names"])
    assert block("one.py", source, 1, 400) in out, (len(out), out[-600:])


def test_a_block_that_replaces_another_keeps_the_names_of_both():
    call = core().Call()
    old, new = ("a.py", 1, 9), ("a.py", 1, 3)
    call.asked_by = {(os.path.realpath("a.py"), 1, 9): ("load",), (os.path.realpath("a.py"), 1, 3): ("save",)}
    call.moved(old, new)
    assert call.asked_by == {(os.path.realpath("a.py"), 1, 3): ("save", "load")}


@pytest.mark.parametrize(
    ("body", "count", "more"),
    [
        (199, 7, ["f6.py:35-112"]),
        (199, 36, ["f6.py:35-112"]),
        (199, 20, ["f0.py:20-40", "f1.py:20-40"]),
        (999, 36, ["f6.py:35-112"]),
    ],
)
def test_a_limit_that_is_set_holds_when_the_lines_to_read_next_are_split(tmp_path, monkeypatch, body, count, more):
    line = "    v = '%s'\n" % ("x" * 20)
    for n in range(count):
        (tmp_path / f"f{n}.py").write_text(f"def long{n}():\n" + line * body)
    names = [f"f{n}.py:{min(500, body // 2)}" for n in range(count)]
    for cap in (1000, 1100, 1200, 1300, 1500, 2000, 2200, 2400, 3000, 5000):
        monkeypatch.setenv("READDEF_MAX_CHARS", str(cap))
        _, out = answer(*names, *more, cwd=tmp_path)
        assert len(out) <= cap, (cap, len(out))


def test_a_limit_that_is_set_holds_beside_hit_lines_and_many_lines_asked_of_long_functions(tmp_path, monkeypatch):
    names = []
    for n in range(97):
        (tmp_path / f"f{n}.py").write_text(f"def long{n}():\n" + "    v = 'x'\n" * 999)
        names.append(f"f{n}.py:99")
    (tmp_path / "hits.py").write_text("".join(f"def h{n}():\n    send()\n" for n in range(200)))
    for cap in (1000, 2000, 3500, 6000):
        monkeypatch.setenv("READDEF_MAX_CHARS", str(cap))
        _, out = answer(*names, cwd=tmp_path, pattern=["-e", "send", "hits.py", "--names"])
        assert len(out) <= cap, (cap, len(out))


def test_two_whole_blocks_leave_room_for_the_line_about_lines_asked_of_many_files(tmp_path):
    line = "    v = '%s'\n" % ("x" * 60)
    (tmp_path / "a.py").write_text("def small():\n" + line * 67 + "def fa():\n" + line * 307)
    names = []
    for n in range(12):
        (tmp_path / f"f{n}.py").write_text(f"def long{n}():\n" + line * 999)
        names.append(f"f{n}.py:500")
    _, out = answer("small", "fa", "nothing_here", "a.py", *names, cwd=tmp_path)
    assert len(out) <= 29_000


def test_the_note_of_replaced_characters_says_nothing_of_a_block_cut_before_its_line(tmp_path, monkeypatch):
    lines = [b"# Title", *(b"text %d " % n + b"x" * 20 for n in range(2, 202))]
    for n in (6, 7, 8, 193):
        lines[n - 1] = b"bad \xe9 " + b"y" * 20
    (tmp_path / "a.md").write_bytes(b"\n".join(lines) + b"\n")
    _, out = capped("a.md:100", cwd=tmp_path, cap=1200, monkeypatch=monkeypatch)
    assert "\n100:" in out, out
    assert "not UTF-8" not in out, out


def test_lines_asked_of_long_functions_take_no_hit_line_while_there_is_room_past_the_limit(tmp_path):
    for n in range(3):
        (tmp_path / f"f{n}.py").write_text(f"def long{n}():\n" + f"    v = '{'x' * 60}'\n" * 999)
    (tmp_path / "hits.py").write_text("".join(f"def hh{n}():\n    send(1234)\n" for n in range(350)))
    asked = [f"f{n}.py:500" for n in range(3)]
    _, out = answer(*asked, cwd=tmp_path, pattern=["-e", "send", "hits.py", "--names"])
    assert out.count("send(1234)\n") == 350, out[-900:]
    assert out.count("\n500:") == 3
    assert len(out) <= 29_000


def numbered_files(folder, *numbers):
    """f<n>.py for each n: a function of 3 to 400 lines and a short one that calls send(), and hits.py of many."""
    for n in numbers:
        body = [3, 12, 40, 90, 199, 400][n % 6]
        line = f"    v = '{'x' * [8, 30, 70][n % 3]}'\n"
        (folder / f"f{n}.py").write_text(
            "# c\n" * (n % 4) + f"def fn{n}():\n" + line * body + f"def g{n}():\n    send()\n"
        )
    (folder / "hits.py").write_text("".join(f"def h{n}():\n    send()\n" for n in range(100)))


@pytest.mark.parametrize(
    ("args", "cap", "pattern"),
    [
        # A block cut to one line beside whole ones.
        (["f19.py:1", "f1.py:12-15", "f20.py:41-61"], 1100, ["-e", "send", "hits.py", "--names"]),
        # The words around the places that the last line names.
        (["f31.py:3", "f32.py:25", "f13.py:4"], 5000, ["-e", "send", "hits.py"]),
        (["f1.py:8", "f32.py:6-9"], 1200, ["-e", "send", "hits.py"]),
    ],
)
def test_a_limit_that_is_set_holds_for_ranges_beside_a_pattern(tmp_path, monkeypatch, args, cap, pattern):
    numbered_files(tmp_path, 1, 13, 19, 20, 31, 32)
    monkeypatch.setenv("READDEF_MAX_CHARS", str(cap))
    _, out = answer(*args, cwd=tmp_path, pattern=pattern)
    assert len(out) <= cap, (len(out), out[-900:])
