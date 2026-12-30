"""readdef: names with many or long definitions."""

import sys

import pytest
from helpers import HUGE, LONG, SAME, answer, block, body, heads, listing, put_same, readdef, too_many


def test_many_short_definitions_in_a_folder_are_printed(tmp_path):
    files = put_same(tmp_path, 60)
    done = readdef("same", "many", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == "".join(block(file, SAME, 1, 2) for file in files)


# the lines of the definition in each file -> the files that are listed, not printed
FITTED = {
    "250-together": ((125, 125), ()),
    "251-one-left": ((125, 126), ()),
    "500-one-left": ((200, 300), ()),
    "501-one-left": ((200, 301), (1,)),
    "480-two-left": ((150, 160, 170), (1, 2)),
    "the-smallest-first": ((240, 40, 300), (0, 2)),
}


@pytest.mark.parametrize("case", FITTED)
def test_definitions_are_printed_while_they_fit_and_one_left_alone_up_to_500_lines(tmp_path, case):
    lengths, left = FITTED[case]
    files = ["%d.py" % n for n in range(len(lengths))]
    for file, lines in zip(files, lengths, strict=True):
        (tmp_path / file).write_text(body(lines))
    expected = ""
    if left:
        count = "%d of %d definitions" % (len(left), len(files))
        lines = sum(lengths[n] for n in left)
        expected = "readdef: same: %s, %d lines, source not printed; name a file to see it\n" % (count, lines)
    for n, (file, lines) in enumerate(zip(files, lengths, strict=True)):
        expected += "== %s:1-%d\n" % (file, lines) if n in left else block(file, body(lines), 1, lines)
    assert answer("same", cwd=tmp_path) == (0, expected)


def test_one_definition_of_over_250_lines_is_printed(tmp_path):
    (tmp_path / "a.py").write_text(body(300))
    done = readdef("same", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, block("a.py", body(300), 1, 300), "")


def test_a_line_of_two_definitions_counts_once(tmp_path):
    source = "function same() {\n" + "  x;\n" * 124 + "} function same() {\n" + "  x;\n" * 123 + "}\n"
    (tmp_path / "a.js").write_text(source)
    done = readdef("same", cwd=tmp_path)
    assert done.stdout == block("a.js", source, 1, 126) + block("a.js", source, 126, 250)


# file -> (source of a definition that has one of its name inside, the last line of the outer one)
HELD = {
    "A.java": ("class same {\n    same() {}\n" + "    int a;\n" * 300 + "    same(int n) {}\n}\n", 304),
    "a.py": ("def same():\n" + "    pass\n" * 300 + "    def same():\n        pass\n", 303),
    "a.cpp": ("class same {\n  same() {}\n" + "  int a;\n" * 300 + "};\n", 303),
    "a.js": ("class same {\n  same() {}\n" + "  x = 1;\n" * 300 + "}\n", 303),
    "b.js": ("function same() { function same() {}\n" + "  x;\n" * 300 + "}\n", 302),  # both start on line 1
}


@pytest.mark.parametrize("file", HELD)
def test_a_definition_inside_one_of_the_same_name_is_no_second_one(tmp_path, file):
    source, last = HELD[file]
    (tmp_path / file).write_text(source)
    assert answer("same", cwd=tmp_path) == (0, block(file, source, 1, last))
    assert answer("same", file, cwd=tmp_path) == (0, block(file, source, 1, last))


def test_the_list_of_definitions_has_only_the_outer_ones(tmp_path):
    source, last = HELD["A.java"]
    for file in ("A.java", "B.java"):
        (tmp_path / file).write_text(source)
    listed = "".join("== %s:1-%d\n" % (file, last) for file in ("A.java", "B.java"))
    message = "readdef: same: 2 definitions, %d lines, source not printed; name a file to see it\n" % (2 * last)
    assert answer("same", cwd=tmp_path) == (0, message + listed)


def test_the_same_lines_of_another_file_are_a_second_definition(tmp_path):
    (tmp_path / "a.py").write_text("class same:\n    pass\n    pass\n")
    (tmp_path / "b.py").write_text("\ndef same():\n    pass\n")
    done = readdef("same", cwd=tmp_path)
    assert heads(done) == ["a.py:1-3", "b.py:2-3"]


def test_each_name_has_a_limit_of_its_own(tmp_path):
    for n, lines in enumerate((125, 125, 300, 201)):
        (tmp_path / f"{n}.py").write_text(body(lines).replace("same", "one" if n < 2 else "two"))
    done = readdef("one", "two", cwd=tmp_path)
    assert done.stdout.startswith("readdef: two: 1 of 2 definitions, 300 lines, source not printed")
    assert done.stdout.count("1:def one():") == 2
    assert done.stdout.count("1:def two():") == 1


@pytest.mark.parametrize("count", [9, 20])
def test_definitions_of_over_250_lines_in_a_folder_are_listed_without_source(tmp_path, count):
    files = put_same(tmp_path, count, HUGE)
    done = readdef("same", "many", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, too_many(count) + listing(files), "")


def test_places_are_listed_while_the_answer_stays_under_4000_characters(tmp_path):
    files = put_same(tmp_path, 250, HUGE)
    done = readdef("same", "many", cwd=tmp_path)
    count = done.stdout.count("== ")
    message = (
        f"readdef: same: 250 definitions, 62750 lines, source not printed (first {count} listed); all in many/; "
        'read those of one file with readdef same many/f000.py (MCP: "names": ["same"], "paths": ["many/f000.py"])\n'
    )
    assert (done.returncode, done.stdout, done.stderr) == (0, message + listing(files[:count]), "")
    assert len(done.stdout) <= 4000 < len(done.stdout) + len(listing(files[count : count + 1]))


TABLE = "same = [\n" + "    0,\n" * 248 + "]\n"  # 250 lines


def test_at_most_fifty_of_the_others_are_listed(tmp_path):
    table = "same = [\n" + "    0,\n" * 298 + "]\n"  # too long to print beside any other
    files = put_same(tmp_path, 60, table)
    done = readdef("same", "many", cwd=tmp_path)
    assert done.stdout.startswith("readdef: same: 60 variables, 18000 lines, source not printed (first 50 listed);")
    assert done.stdout.endswith(listing(files[:50], last=300))


def test_a_variable_beside_functions_is_printed_when_all_fit(tmp_path):
    (tmp_path / "a.py").write_text(body(200))
    (tmp_path / "b.py").write_text("same = [\n" + "    0,\n" * 48 + "]\n")
    done = readdef("same", cwd=tmp_path)
    assert done.stdout.count("== ") == 2
    assert "source not printed" not in done.stdout and "50:]" in done.stdout


@pytest.mark.parametrize("lines", [200, 251])
def test_variables_do_not_push_a_function_off_the_page(tmp_path, lines):
    (tmp_path / "a.py").write_text(body(lines))
    (tmp_path / "b.py").write_text(TABLE)
    done = readdef("same", cwd=tmp_path)
    message = "readdef: same: 1 variables, 250 lines, source not printed; name a file to see it\n"
    printed = block("a.py", body(lines), 1, lines)
    if lines == 200:  # 450 lines: the one that would be left out comes along
        assert done.stdout == printed + block("b.py", TABLE, 1, 250)
    else:
        assert done.stdout == message + printed + "== b.py:1-250\n"


def test_a_variable_that_fits_is_printed_beside_functions_that_do_not(tmp_path):
    files = put_same(tmp_path, 9, HUGE)
    (tmp_path / "z.py").write_text("same = 1\n")
    done = readdef("same", cwd=tmp_path)
    message = "readdef: same: 9 of 10 definitions, 2259 lines, source not printed; name a file to see it\n"
    assert done.stdout == message + listing(files) + block("z.py", "same = 1\n", 1, 1)


def test_functions_are_chosen_before_shorter_variables(tmp_path):
    for n, source in enumerate((body(200), "same = [\n" + "    0,\n" * 98 + "]\n", body(350))):
        (tmp_path / f"{n}.py").write_text(source)
    done = readdef("same", cwd=tmp_path)
    assert done.stdout.startswith("readdef: same: 2 of 3 definitions, 450 lines, source not printed")
    assert "1:def same():" in done.stdout and "1:same = [" not in done.stdout


@pytest.mark.parametrize("above", ["", "# about\n"])
def test_variables_alone_follow_the_same_limit(tmp_path, above):
    (tmp_path / "a.py").write_text(TABLE)
    assert readdef("same", cwd=tmp_path).stdout == block("a.py", TABLE, 1, 250)
    (tmp_path / "b.py").write_text(above + "same = [\n" + "    0,\n" * 249 + "]\n")
    done = readdef("same", cwd=tmp_path)
    lines = 251 + bool(above)
    message = "readdef: same: 1 of 2 variables, %d lines, source not printed; name a file to see it\n" % lines
    assert done.stdout == message + block("a.py", TABLE, 1, 250) + "== b.py:1-%d\n" % lines


@pytest.mark.parametrize("spelled", ["", "./", "many/../", "absolute"])
def test_a_named_file_is_printed_in_full_beside_a_listed_folder(tmp_path, spelled):
    put_same(tmp_path, 11, HUGE)
    (tmp_path / "own.py").write_text(SAME)
    named = str(tmp_path / "own.py") if spelled == "absolute" else spelled + "own.py"
    done = readdef("same", named, "many", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.startswith(too_many(11))
    assert done.stdout.count("1:def same():") == 1
    assert done.stdout.count("== ") == 12


def test_a_named_file_in_the_searched_folder_is_printed_and_not_counted(tmp_path):
    files = put_same(tmp_path, 9, LONG)
    done = readdef("same", files[5], ".", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.count("1:def same():") == 9
    files = put_same(tmp_path, 10, HUGE)
    done = readdef("same", files[5], ".", cwd=tmp_path)
    assert done.stdout.startswith(too_many(9))
    assert done.stdout.count("== ") == 10
    assert done.stdout.count("1:def same():") == 1


def test_a_named_file_does_not_count_under_the_spelling_the_folder_search_gives_it(tmp_path):
    files = put_same(tmp_path, 9, LONG)
    done = readdef("same", tmp_path / files[5], ".", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.count("1:def same():") == 9
    assert block((tmp_path / files[5]).as_posix(), LONG, 1, 30) in done.stdout


@pytest.mark.parametrize("second", ["absolute", "many/../few"])
def test_a_folder_reached_under_two_spellings_is_searched_as_one(tmp_path, second):
    (tmp_path / "many").mkdir()
    (tmp_path / "few").mkdir()
    files = ["few/f%d.py" % n for n in range(6)]
    for file in files:
        (tmp_path / file).write_text(LONG)
    done = readdef("same", "few", tmp_path / "few" if second == "absolute" else second, cwd=tmp_path)
    # Six definitions of 180 lines, not twelve of 360: each is printed, once and under the shortest spelling.
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == "".join(block(file, LONG, 1, 30) for file in files)


@pytest.mark.skipif(sys.platform == "win32", reason="needs a symbolic link")
@pytest.mark.parametrize("paths", [("ten", "link"), ("link", "ten")])
def test_a_folder_and_a_link_to_it_are_searched_as_one(tmp_path, paths):
    (tmp_path / "ten").mkdir()
    (tmp_path / "link").symlink_to("ten")
    for n in range(8):
        (tmp_path / "ten" / ("f%d.py" % n)).write_text(LONG)
    done = readdef("same", *paths, cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert heads(done) == ["ten/f%d.py:1-30" % n for n in range(8)]
    assert "source not printed" not in done.stdout


@pytest.mark.skipif(sys.platform == "win32", reason="needs a symbolic link")
def test_a_file_named_through_a_linked_folder_is_printed_under_that_name_and_not_counted(tmp_path):
    put_same(tmp_path, 11, LONG)
    (tmp_path / "link").symlink_to("many")
    done = readdef("same", "link/f005.py", "many", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    want = ["many/f%03d.py:1-30" % n for n in range(11) if n != 5]
    assert heads(done) == ["link/f005.py:1-30", *want]


@pytest.mark.parametrize("paths", [("./a.py",), (".", "./a.py"), ("./a.py", "absolute")])
def test_a_named_file_is_printed_as_it_was_named(tmp_path, paths):
    (tmp_path / "a.py").write_text(SAME)
    done = readdef("same", *[tmp_path / "a.py" if path == "absolute" else path for path in paths], cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, block("./a.py", SAME, 1, 2), "")
