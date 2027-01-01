"""readdef: functions printed in part, and unparsed files."""

import re
import shlex

import pytest
from helpers import answer, assert_next_is_new, block, capped, dense, repository


def excerpt(path, source, first, last, *runs):
    """The block of lines `first` to `last` as -e prints it in part: `runs` of lines, `...` between and after them."""
    lines = source.split("\n")
    shown = ["...\n".join("".join("%d:%s\n" % (n, lines[n - 1]) for n in range(a, b + 1)) for a, b in runs)]
    end = "...\n" if runs[-1][1] < last else ""
    return "== %s:%d-%d excerpt, whole: %s:%d-%d\n" % (path, first, last, path, first, last) + shown[0] + end


def hit_at(length, *keys, head="def f():\n"):
    """A function of `length` lines with KEY on the lines `keys`."""
    start = head.count("\n") + 1
    return head + "".join("    KEY\n" if n in keys else "    x%d\n" % n for n in range(start, length + 1))


@pytest.mark.parametrize(("length", "whole"), [(37, True), (38, False)])
def test_e_prints_a_block_in_part_when_that_leaves_out_25_lines(tmp_path, length, whole):
    source = hit_at(length, 10)
    (tmp_path / "a.py").write_text(source)
    printed = block("a.py", source, 1, length) if whole else excerpt("a.py", source, 1, length, (1, 13))
    assert answer("-e", "KEY", "a.py", cwd=tmp_path) == (0, printed)


def test_e_joins_the_lines_around_near_hits_and_keeps_each_hit(tmp_path):
    source = hit_at(100, 10, 18, 19, 40, 100)
    (tmp_path / "a.py").write_text(source)
    printed = excerpt("a.py", source, 1, 100, (1, 22), (37, 43), (97, 100))
    assert answer("-e", "KEY", "a.py", cwd=tmp_path) == (0, printed)


def test_e_starts_an_excerpt_with_the_name_line_not_with_what_is_above_it(tmp_path):
    head = "# about\n@wraps(f)\ndef f(\n    a,\n):\n"
    source = hit_at(80, 40, head=head)
    (tmp_path / "a.py").write_text(source)
    lines = source.split("\n")
    assert answer("-e", "KEY", "a.py", cwd=tmp_path) == (
        0,
        "== a.py:1-80 excerpt, whole: a.py:1-80\n"
        + "".join("%d:%s\n" % (n, lines[n - 1]) for n in range(3, 13))
        + "...\n"
        + "".join("%d:%s\n" % (n, lines[n - 1]) for n in range(37, 44))
        + "...\n",
    )


def test_e_prints_a_long_section_in_part(tmp_path):
    source = "# Title\n" + "text\n" * 30 + "KEY\n" + "text\n" * 30
    (tmp_path / "a.md").write_text(source)
    printed = excerpt("a.md", source, 1, 62, (1, 1), (29, 35))
    assert answer("-e", "KEY", "a.md", cwd=tmp_path) == (0, printed)


def test_what_e_names_as_whole_prints_the_block_whole(tmp_path):
    source = hit_at(400, 200)
    (tmp_path / "a b.py").write_text(source)
    first = answer("-e", "KEY", "a b.py", cwd=tmp_path)[1].split("\n")[0]
    named = shlex.split(first.split("whole: ")[1])
    assert answer(*named, cwd=tmp_path) == (0, block("a b.py", source, 1, 400))


def test_e_counts_the_printed_lines_of_excerpts_in_the_250(tmp_path):
    source = hit_at(300, 10) + hit_at(300, 10, head="def g():\n")
    (tmp_path / "a.py").write_text(source)
    printed = excerpt("a.py", source, 1, 300, (1, 13)) + excerpt("a.py", source, 301, 600, (301, 313))
    assert answer("-e", "KEY", "a.py", cwd=tmp_path) == (0, printed)


def test_an_excerpt_that_the_cap_cuts_names_the_rest_of_the_block(tmp_path, monkeypatch):
    source = hit_at(300, *range(20, 300, 30))
    (tmp_path / "a.py").write_text(source)
    code, out = capped("-e", "KEY", "a.py", cwd=tmp_path, cap=600, monkeypatch=monkeypatch)
    last = max(int(n) for n in re.findall(r"(?m)^(\d+):", out))
    said = "readdef: over 600 characters; cut after line %d; not printed, read next: a.py:" % last
    assert code == 0 and out.splitlines()[-1].startswith(said) and len(out) <= 600, out
    assert_next_is_new(out)


def test_a_miss_prints_the_first_5_lines_of_a_file_that_is_not_parsed(tmp_path):
    (tmp_path / "a.lua").write_text("-- wanted %s\n" % ("x" * 300) + "wanted()\n" * 9)
    out = answer("wanted", "a.lua", cwd=tmp_path)[1]
    lines = [line for line in out.split("\n") if line.startswith("a.lua:")]
    assert lines == [("a.lua:1:-- wanted " + "x" * 300)[:208] + " [cut]"] + [
        "a.lua:%d:wanted()" % n for n in range(2, 6)
    ]


def test_a_miss_prints_lines_of_unread_code_and_of_no_other_file_in_a_folder(tmp_path):
    (tmp_path / "a.rb").write_text("x\nwanted = 1\n")
    (tmp_path / "b.yml").write_text("wanted: 1\n")
    (tmp_path / "c.rb").write_bytes(b"wanted\0\n")
    out = answer("wanted", cwd=tmp_path)[1]
    assert "\na.rb:2:wanted = 1\n" in out
    assert not re.search(r"(?m)^(b\.yml|c\.rb):\d", out)


@pytest.mark.parametrize(("line", "first", "last"), [(10, 5, 15), (1, 1, 6), (21, 16, 21)])
def test_a_line_of_a_file_that_is_not_parsed_prints_the_lines_around_it(tmp_path, line, first, last):
    source = "".join("-- %d\n" % n for n in range(1, 22))
    (tmp_path / "a.lua").write_text(source)
    said = "readdef: not searched: a.lua (file type not covered)\n"
    note = "readdef: a.lua:%d is not parsed: these are the lines around it\n" % line
    assert answer("a.lua:%d" % line, cwd=tmp_path) == (0, said + block("a.lua", source, first, last) + note)


def test_a_line_of_a_binary_file_that_is_not_parsed_prints_no_lines(tmp_path):
    (tmp_path / "a.bin").write_bytes(b"one\0\ntwo\n")
    code, out = answer("a.bin:1", cwd=tmp_path)
    assert code == 2 and "==" not in out and "not searched: a.bin (binary file)" in out


def test_an_excerpt_prints_10_lines_from_the_line_with_the_name(tmp_path):
    source = "class A {\n  @Test\n  public void f() {\n" + "    x();\n" * 40 + "    KEY();\n" + "    x();\n" * 40
    source += "  }\n}\n"
    (tmp_path / "A.java").write_text(source)
    printed = excerpt("A.java", source, 2, 85, (3, 12), (41, 47))
    assert answer("-e", "KEY", "A.java", cwd=tmp_path) == (0, printed)


def test_an_excerpt_prints_no_line_past_the_end_of_a_nested_function(tmp_path):
    source = "def f():\n    KEY\n" + "    x()\n" * 29 + "    def g():\n        KEY\n        x()\n" + "    x()\n" * 30
    (tmp_path / "a.py").write_text(source)
    printed = excerpt("a.py", source, 1, 64, (1, 10), (30, 36))
    assert answer("-e", "KEY", "a.py", cwd=tmp_path) == (0, printed)


def test_e_prints_10_lines_of_a_longer_signature(tmp_path):
    head = "def f(\n" + "".join("    a%d,\n" % n for n in range(2, 16)) + "):\n"
    source = hit_at(100, 60, head=head)
    (tmp_path / "a.py").write_text(source)
    printed = excerpt("a.py", source, 1, 100, (1, 10), (57, 63))
    assert answer("-e", "KEY", "a.py", cwd=tmp_path) == (0, printed)


def test_e_prints_the_signature_of_a_nested_function_with_a_hit(tmp_path):
    source = "def f():\n    KEY\n" + "    x()\n" * 30 + "    def g():\n" + "        x()\n" * 30 + "        KEY\n"
    source += "        x()\n" * 30
    (tmp_path / "a.py").write_text(source)
    printed = excerpt("a.py", source, 1, 94, (1, 10), (33, 42), (61, 67))
    assert answer("-e", "KEY", "a.py", cwd=tmp_path) == (0, printed)


def test_e_prints_the_underline_of_a_heading_in_an_excerpt(tmp_path):
    source = "Title\n=====\n" + "text\n" * 30 + "KEY\n" + "text\n" * 30
    (tmp_path / "a.md").write_text(source)
    printed = excerpt("a.md", source, 1, 63, (1, 2), (30, 36))
    assert answer("-e", "KEY", "a.md", cwd=tmp_path) == (0, printed)


def test_e_chooses_blocks_by_their_printed_lines(tmp_path):
    # f is longer than g and prints in part, so it is chosen first. g then has no room left.
    (tmp_path / "a.py").write_text(hit_at(600, 10) + dense("g", 245))
    out = answer("-e", "KEY", "a.py", cwd=tmp_path)[1]
    assert "== a.py:1-600 excerpt" in out and "== a.py:601-845 g\n" in out


@pytest.mark.parametrize("cap", [1, 300, 700, 2000])
def test_the_calls_named_for_blocks_and_excerpts_of_several_files_end_and_reach_every_line(tmp_path, monkeypatch, cap):
    sources = {
        "a.py": hit_at(60, 5, 30, 35),
        "b b.py": hit_at(200, 100, head="def g():\n"),
        "c.py": hit_at(90, 80, head="def h():\n"),
    }
    for name, source in sources.items():  # wide lines: no excerpt fits in a cap of 700
        sources[name] = source.replace("\n", "  # %s\n" % ("y" * 120))
        (tmp_path / name).write_text(sources[name])
    args, seen = ("-e", "KEY", *sources), set()
    for _ in range(600):
        out = capped(*args, cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)[1]
        path = None
        for line in out.splitlines():
            if m := re.match(r"== (.*?):\d+-\d+", line):
                path = m[1]
            elif m := re.match(r"(\d+):", line):
                seen.add((path, int(m[1])))
        if not (said := re.search(r"read next: (.*)\n\Z", out)):
            break
        args = tuple(shlex.split(said[1]))
        assert args[0] != "-e"
    else:
        pytest.fail("no end")
    every = {(name, n) for name, source in sources.items() for n in range(1, source.count("\n") + 1)}
    hits = {("a.py", 5), ("a.py", 30), ("a.py", 35), ("b b.py", 100), ("c.py", 80)}
    assert hits <= seen and (cap > 700 or seen == every), sorted(every - seen)[:10]


def nul_file(path, length=100):
    path.write_bytes((hit_at(length, 50) + "# \0\n").encode())


@pytest.mark.parametrize("cap", [1, 300])
def test_no_call_that_cannot_work_is_named_for_a_file_with_a_nul_byte_that_is_cut(tmp_path, monkeypatch, cap):
    nul_file(tmp_path / "a.py")
    nul_file(tmp_path / "b.py")
    (tmp_path / "c.py").write_text(hit_at(100, 50))
    out = capped("-e", "KEY", "a.py", "b.py", "c.py", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)[1]
    assert re.search(r"read next: \S*c\.py:1-100\n\Z", out)
    assert re.search(r"the file has a NUL byte: read them with sed -n '\d+,100p' \S*a\.py", out)
    assert re.search(r"sed -n '1,100p' \S*b\.py", out)


def test_no_call_that_cannot_work_is_named_for_a_file_with_a_nul_byte_that_is_left_out(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(hit_at(10, 5))
    nul_file(tmp_path / "b.py")
    out = capped("-e", "KEY", "a.py", "b.py", cwd=tmp_path, cap=400, monkeypatch=monkeypatch)[1]
    assert "== a.py:1-10\n" in out and "read next:" not in out
    assert "the file has a NUL byte: read them with sed -n '1,100p' b.py\n" in out


def test_e_prints_a_block_of_a_file_with_a_nul_byte_whole(tmp_path):
    source = hit_at(100, 50) + "# \0\n"
    (tmp_path / "a.py").write_bytes(source.encode())
    assert answer("-e", "KEY", "a.py", cwd=tmp_path) == (0, block("a.py", source, 1, 100))


@pytest.mark.parametrize("file", [".env", "a.yml", "a.md", "a.txt"])
def test_a_miss_prints_no_line_of_a_named_file_without_code(tmp_path, file):
    (tmp_path / file).write_text("wanted=hidden\n")
    assert "hidden" not in answer("wanted", file, cwd=tmp_path)[1]


def test_a_miss_prints_no_line_of_a_file_whose_ignore_state_is_not_checked(tmp_path, monkeypatch):
    repository(
        tmp_path, monkeypatch, {"home/.config/git/ignore": "/sub/d/s.lua\n", "repo/sub/d/s.lua": "plain_x = 1\n"}
    )
    assert "s.lua:1:" not in answer("plain_x", ".", cwd=tmp_path / "repo" / "sub")[1]


def test_a_miss_prints_its_lines_once_for_two_requests(tmp_path):
    (tmp_path / "a.lua").write_text("wanted()\n")
    assert answer("X.wanted", "Y.wanted", "a.lua", cwd=tmp_path)[1].count("a.lua:1:wanted()") == 1


def test_a_miss_cuts_a_long_line_around_the_word_and_says_what_is_not_utf8(tmp_path):
    (tmp_path / "a.lua").write_bytes(b"x" * 300 + b" wanted \xff" + b"y" * 300 + b"\n")
    out = answer("wanted", "a.lua", cwd=tmp_path)[1]
    line = next(line for line in out.split("\n") if line.startswith("a.lua:1:"))
    assert line.startswith("a.lua:1:[cut] ") and " wanted " in line and line.endswith(" [cut]")
    assert "readdef: not UTF-8: a.lua, replaced characters in lines 1\n" in out


def test_a_miss_prints_lines_of_a_file_that_ast_grep_does_not_search(tmp_path):
    (tmp_path / "a.py").write_bytes(b"x = wanted\xff\n")
    assert "a.py:1:x = wanted" in answer("wanted", "a.py", cwd=tmp_path)[1]


def test_a_miss_prints_no_line_of_a_named_file_with_a_nul_byte(tmp_path):
    # ripgrep sees the NUL byte only after the line
    (tmp_path / "a.lua").write_bytes(b"wanted = 1\n-- " + b"x" * 200_000 + b"\n\0\n")
    assert "a.lua:1:" not in answer("wanted", "a.lua", cwd=tmp_path)[1]


@pytest.mark.parametrize(
    ("file", "data", "count"), [("a.txt", b"", 0), ("a.py", b"x\xff\ny\n", 2), ("a.bin", b"\0\n", 1)]
)
def test_a_line_past_the_end_of_a_file_that_is_not_searched_is_said(tmp_path, file, data, count):
    (tmp_path / file).write_bytes(data)
    assert "readdef: %s has %d lines, no line 9\n" % (file, count) in answer("%s:9" % file, cwd=tmp_path)[1]


def test_a_line_past_the_end_of_a_file_that_is_not_parsed_says_how_long_it_is(tmp_path):
    (tmp_path / "a.lua").write_text("x\n" * 3)
    assert "readdef: a.lua has 3 lines, no line 9\n" in answer("a.lua:9", cwd=tmp_path)[1]
