"""readdef: -e PATTERN."""

import os
import re
import shutil
import sys

import pytest
from helpers import DEFINITION, USAGE, answer, block, dense, function, needs_scripts, readdef, stand_in, tool_path


def lines_of(path, source, *numbers):
    """Lines of `source` as -e prints those that are in no function."""
    lines = source.split("\n")
    return "".join("%s:%d:%s\n" % (path, n, lines[n - 1]) for n in numbers)


# case -> (file, source, the lines with KEY that are in no function, spans of the functions printed)
HIT_CASES = {
    "python": (
        "a.py",
        'X = "KEY"\nclass A:\n    y = "KEY"\n\n    def m(self):\n        KEY\n\n'
        "        def inner():\n            KEY\n\n        return 1\n",
        [1, 3],
        [(5, 11)],
    ),
    "c": (
        "a.c",
        "#define F(x) \\\n  KEY\nstruct s {\n  int KEY;\n};\nstatic struct s *\nmake(void)\n{\n  KEY;\n}\n",
        [2, 4],
        [(6, 10)],
    ),
    "cpp": (
        "a.cc",
        "class Q : public B {\n  int KEY;\n  void m() {\n    KEY;\n  }\n};\nenum color pick(void) {\n  KEY;\n}\n",
        [2],
        [(3, 5), (7, 9)],
    ),
    "go": ("a.go", "package p\ntype T struct {\n  KEY int\n}\nfunc (t T) M() {\n  KEY()\n}\n", [3], [(5, 7)]),
    "java": (
        "J.java",
        "record R(int a) {\n  static int KEY;\n  R {\n  }\n  <T> T pick(T a) {\n    KEY = 2;\n  }\n}\n",
        [2],
        [(5, 7)],
    ),
    "kotlin": (
        "a.kt",
        "class K {\n  fun <T> String.ext(a: T) {\n    KEY()\n  }\n  val KEY = 1\n}\n",
        [5],
        [(2, 4)],
    ),
    "rust": (
        "a.rs",
        "struct R { KEY: i32 }\nimpl R {\n  pub fn go(&self) {\n    KEY;\n  }\n}\nmacro_rules! m { () => { KEY }; }\n",
        [1, 7],
        [(3, 5)],
    ),
    "script": ("run", "#!/usr/bin/env bash\nf() {\n  echo KEY\n}\nKEY=1\n", [5], [(2, 4)]),
    "typescript": (
        "a.ts",
        "type T = {\n  KEY: number;\n};\nnamespace N {\n  const KEY = 1;\n}\n"
        "const X = class {\n  y = KEY;\n};\nclass Q {\n  m<T>(a: T) {\n    KEY;\n  }\n}\n",
        [2, 5, 8],
        [(11, 13)],
    ),
    "yaml": ("a.yml", "a: 1\nkey: KEY\n", [2], []),
    "markdown": ("a.md", "# KEY\ntext\n", [], [(1, 2)]),
    "not-utf8": ("a.py", "def f():\n    KEY  # \udce9\n", [2], []),
}


@pytest.mark.parametrize("case", HIT_CASES)
@pytest.mark.parametrize("named", [False, True], ids=["folder", "file"])
def test_a_hit_prints_the_function_around_it_and_any_other_hit_its_line(tmp_path, case, named):
    file, source, texts, spans = HIT_CASES[case]
    (tmp_path / file).write_bytes(source.encode(errors="surrogateescape"))
    source = source.replace("\udce9", "\ufffd")
    expected = lines_of(file, source, *texts) + "".join(block(file, source, *span) for span in spans)
    if case == "not-utf8":
        said = "readdef: not searched for definitions: a.py (invalidUtf8)\n"
        expected = said + expected + "readdef: not UTF-8: a.py, replaced characters in lines 2\n"
    assert answer("-e", "KEY", *([file] if named else []), cwd=tmp_path) == (0, expected)


def test_the_hits_of_several_files_are_printed_each_function_once(tmp_path):
    source = "def one():\n    KEY\n    KEY\n\n\nKEY\n"
    (tmp_path / "a.py").write_text(source)
    (tmp_path / "b.py").write_text(source)
    expected = lines_of("a.py", source, 6) + lines_of("b.py", source, 6)
    expected += block("a.py", source, 1, 3) + block("b.py", source, 1, 3)
    assert answer("-e", "KEY", cwd=tmp_path) == (0, expected)
    # A PATH before -e, one named twice and a file that the folder holds too.
    assert answer(".", "-e", "KEY", "a.py", ".", cwd=tmp_path) == (0, expected)


def test_a_hit_in_a_function_inside_another_prints_only_the_inner_one(tmp_path):
    source = "def outer():\n\n    def inner():\n        KEY\n\n    return inner\n"
    (tmp_path / "a.py").write_text(source)
    assert answer("-e", "KEY", cwd=tmp_path) == (0, block("a.py", source, 3, 4))


KEYS = "def one():\n    KEY = 1\n\n\ndef two():\n    KEY = 2\n\n\ndef three():\n    KEY = 3\n"


@pytest.mark.parametrize(
    ("args", "spans"),
    [
        (("a.py:6",), [(5, 6)]),
        (("a.py:6:5",), [(5, 6)]),
        (("a.py:5-7",), [(5, 6)]),
        (("a.py:1-2,9-10",), [(1, 2), (9, 10)]),
        (("a.py:2,6",), [(1, 2), (5, 6)]),
        (("a.py:2", "./a.py:6-7"), [(1, 2), (5, 6)]),
        (("a.py:2", "a.py"), [(1, 2), (5, 6), (9, 10)]),  # given whole too: all of the file counts
        (("a.py:6-",), [(5, 6), (9, 10)]),
        (("a.py:-4",), [(9, 10)]),
        (("a.py:2,-2",), [(1, 2), (9, 10)]),
    ],
)
def test_e_in_lines_of_a_file_prints_the_functions_around_the_hits_there(tmp_path, args, spans):
    (tmp_path / "a.py").write_text(KEYS)
    assert answer("-e", "KEY", *args, cwd=tmp_path) == (0, "".join(block("a.py", KEYS, *span) for span in spans))


def test_e_says_when_only_other_lines_of_a_file_have_hits(tmp_path):
    (tmp_path / "a.py").write_text(KEYS)
    (tmp_path / "b.txt").write_text("KEY\n")
    said = "readdef: no hit in a.py:3-4, a.py:8; hits elsewhere in the file: 3\n"
    assert answer("-e", "KEY", "a.py:3-4", "a.py:8", cwd=tmp_path) == (1, said)
    assert answer("-e", "KEY", "a.py:3-4", "a.py:8", "b.txt", cwd=tmp_path) == (0, said + "b.txt:1:KEY\n")
    # No hit for a plain name: the near defined name a name lookup suggests for it follows.
    assert answer("-e", "NONE", "a.py:3-4", cwd=tmp_path) == (
        1,
        "readdef: no hit: NONE\nreaddef: not found: NONE; near: one a.py:1\n",
    )


@pytest.mark.skipif(sys.platform == "win32", reason="needs a file name with a colon")
def test_e_takes_a_path_that_exists_as_written_as_a_path(tmp_path):
    (tmp_path / "x").write_text("KEY in x\n")
    (tmp_path / "x:1-2").write_text("KEY\n" * 3)
    assert answer("-e", "KEY", "x:1-2", cwd=tmp_path) == (0, "".join("x:1-2:%d:KEY\n" % n for n in (1, 2, 3)))


@needs_scripts
def test_the_files_with_hits_are_read_by_one_ast_grep_run(tmp_path):
    log = tmp_path / "log"
    real = shutil.which("ast-grep")
    stand_in(tmp_path, "import os, sys\nopen(%r, 'a').write('run\\n')\nos.execv(%r, sys.argv)" % (str(log), real))
    for n in range(20):
        (tmp_path / ("f%02d.py" % n)).write_text("def f():\n    KEY\n")
    if sys.platform == "linux":  # ast-grep would crash on this name, and be run again
        (tmp_path / os.fsdecode(b"a\xff.py")).write_text("KEY = 1\n")
    done = readdef("-e", "KEY", cwd=tmp_path, path="%s%s%s" % (tmp_path, os.pathsep, os.environ["PATH"]))
    assert (done.returncode, done.stdout.count("== ")) == (0, 20)
    assert log.read_text() == "run\n"


def test_a_hit_in_a_file_without_definitions_needs_no_ast_grep(tmp_path):
    (tmp_path / "a.yml").write_text("key: KEY\n")
    bare = tmp_path / "bin"
    bare.mkdir()
    done = readdef("-e", "KEY", "a.yml", cwd=tmp_path, path=tool_path(bare, "rg"))
    assert (done.returncode, done.stdout, done.stderr) == (0, "a.yml:1:key: KEY\n", "")


@needs_scripts
def test_a_search_whose_rg_output_is_no_json_says_so_instead_of_crashing(tmp_path):
    (tmp_path / "a.yml").write_text("key: KEY\n")
    bare = tmp_path / "bin"
    bare.mkdir()
    (bare / "rg").write_text("#!%s\nprint('no JSON')\n" % sys.executable)
    (bare / "rg").chmod(0o755)
    done = readdef("-e", "^^", "a.yml", cwd=tmp_path, path=bare)
    assert (done.returncode, done.stdout, done.stderr) == (
        2,
        "readdef: not searched: its output is not JSON: 'no JSON'\nreaddef: no hit: ^^\n",
        "",
    )


@pytest.mark.parametrize("below", ["", "sub"])
def test_e_searches_hidden_files_and_named_ones_but_no_ignored_ones(tmp_path, below):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".gitignore").write_text("ig/\n")
    folder = tmp_path / below
    for file in (".hidden/a.txt", "ig/b.txt", "c.txt"):
        (folder / file).parent.mkdir(parents=True, exist_ok=True)
        (folder / file).write_text("KEY\n")
    (tmp_path / ".git" / "d.txt").write_text("KEY\n")
    at = below and below + "/"
    found = "%s.hidden/a.txt:1:KEY\n%sc.txt:1:KEY\n" % (at, at)
    assert answer("-e", "KEY", *([below] if below else []), cwd=tmp_path) == (0, found)
    named = at + "ig/b.txt"
    assert answer("-e", "KEY", named, cwd=tmp_path) == (0, named + ":1:KEY\n")


def test_a_pattern_is_a_case_sensitive_regex_taken_as_it_is(tmp_path):
    (tmp_path / "a.txt").write_text("key\nKEY\r\n-x\nk.y\fKEY9\n")
    assert answer("-e", "KEY$", cwd=tmp_path) == (0, "a.txt:2:KEY\n")
    assert answer("-e", "-x", cwd=tmp_path) == (0, "a.txt:3:-x\n")
    assert answer("-e", "KEY[0-9]", cwd=tmp_path) == (0, "a.txt:4:k.y\fKEY9\n")
    assert answer("-e", "nowhere", cwd=tmp_path) == (1, "readdef: no hit: nowhere\n")


@pytest.mark.parametrize(
    ("args", "output"),
    [
        (("-e", "("), "readdef: bad pattern: unclosed group\n"),
        (("-e", "a\nb"), 'readdef: bad pattern: the literal "\\n" is not allowed in a regex\n'),
        (("-e",), None),
        (("-e", "a", "-e", "b"), None),
        (("-e", "a", "plain"), "readdef: no such file or directory: plain\n"),
        (("-e", "a", "no.py:1"), "readdef: no such file or directory: no.py:1\n"),
        (("-e", "a", "a.py:2-1"), None),
        (("-e", "a", "a.py:" + "1" * 19), "readdef: a line number has more than 18 digits\n"),
    ],
    ids=["regex", "line-break", "no-value", "twice", "a-name", "file-line", "no-range", "long-number"],
)
def test_a_bad_e_call_exits_2(tmp_path, args, output):
    (tmp_path / "a.py").write_bytes(DEFINITION)
    done = readdef(*args, cwd=tmp_path)
    assert (done.returncode, done.stderr) == (2, "")
    assert done.stdout == output if output else done.stdout.startswith(USAGE)


@pytest.mark.parametrize("args", [("plain",), ("-e", "plain"), ("a.py:1",), ()])
def test_without_ripgrep_one_line_says_so(tmp_path, args):
    (tmp_path / "a.py").write_bytes(DEFINITION)
    done = readdef(*args, cwd=tmp_path, path=tmp_path)
    expected = "readdef: needs ripgrep (rg), which is not found on PATH\n"
    assert (done.returncode, done.stdout, done.stderr) == (2, expected, "")


@pytest.mark.parametrize("args", [("--help",), ("--agents",)])
def test_help_and_the_agent_text_need_no_ripgrep(tmp_path, args):
    done = readdef(*args, cwd=tmp_path, path=tmp_path)
    assert done.returncode == 0 and done.stdout


def test_a_long_hit_line_is_cut_and_a_binary_one_not_printed(tmp_path):
    (tmp_path / "a.txt").write_text("K" * 200 + "\n" + "K" * 201 + "\n")
    (tmp_path / "b.bin").write_bytes(b"KKK\0\x01\n")
    cut = "a.txt:1:%s\na.txt:2:%s [cut]\n" % ("K" * 200, "K" * 200)
    assert answer("-e", "KKK", cwd=tmp_path) == (0, cut)  # a binary file in a folder is passed over
    assert answer("-e", "KKK", "b.bin", cwd=tmp_path) == (0, "b.bin:1:[binary line]\n")


@pytest.mark.skipif(sys.platform != "linux", reason="needs a file name that is not UTF-8")
@pytest.mark.parametrize("name", [b"a b.py", b"a:1:x.py", b"a\nb.py", b"a\xff.py", b"-"])
def test_a_file_name_of_any_bytes_is_printed_with_its_hits(tmp_path, name):
    file = os.fsdecode(name)
    (tmp_path / file).write_text("KEY = 1\n")
    shown = "./-" if file == "-" else name.decode(errors="replace")
    said = ""
    if file != name.decode(errors="replace"):
        said = f"readdef: not searched for definitions: {shown} (file name is not UTF-8)\n"
    assert answer("-e", "KEY", cwd=tmp_path) == (0, said + shown + ":1:KEY = 1\n")


@pytest.mark.skipif(sys.platform == "win32", reason="needs a file that cannot be read")
@pytest.mark.parametrize("named", [False, True], ids=["folder", "file"])
def test_e_says_what_it_could_not_search(tmp_path, named):
    (tmp_path / "a.txt").write_text("KEY\n")
    (tmp_path / "locked").write_text("KEY\n")
    (tmp_path / "locked").chmod(0)
    if os.access(tmp_path / "locked", os.R_OK):
        pytest.skip("this user reads every file")
    done = readdef("-e", "KEY", *(["a.txt", "locked"] if named else []), cwd=tmp_path)
    assert (done.returncode, done.stderr) == (2, "")
    assert re.fullmatch(r"readdef: not searched: (\./)?locked: .*\na\.txt:1:KEY\n", done.stdout)


def key_lines(length):
    return range(2, 2 + 8 * ((length + 5) // 8), 8)


def test_250_lines_together_are_printed_and_more_are_listed(tmp_path):
    source = dense("f", 249) + "KEY\n"
    (tmp_path / "a.py").write_text(source)
    assert answer("-e", "KEY", cwd=tmp_path) == (0, lines_of("a.py", source, 250) + block("a.py", source, 1, 249))
    source = dense("f", 250) + "KEY\n"
    (tmp_path / "a.py").write_text(source)
    expected = left_out(1, 1) + "a.py:251:KEY\n== a.py:1-250 f\n" + "".join("%d:    KEY\n" % n for n in key_lines(250))
    assert answer("-e", "KEY", cwd=tmp_path) == (0, expected)


def left_out(without, of):
    return "readdef: functions with only their hit lines: %d of %d; read one as FILE:A-B\n" % (without, of)


def test_e_prints_the_smallest_functions_that_fit_and_lists_the_others_in_file_order(tmp_path):
    large, small, medium = dense("one", 170), dense("two", 100), dense("three", 110)
    for file, source in (("a.py", large), ("b.py", small), ("c.py", medium)):
        (tmp_path / file).write_text(source)
    expected = left_out(1, 3) + "== a.py:1-170 one\n" + "".join("%d:    KEY\n" % n for n in key_lines(170))
    expected += block("b.py", small, 1, 100) + block("c.py", medium, 1, 110)
    assert answer("-e", "KEY", cwd=tmp_path) == (0, expected)


def test_e_lists_the_only_function_left_out(tmp_path):
    small, large = dense("one", 100), dense("two", 160)
    (tmp_path / "a.py").write_text(small)
    (tmp_path / "b.py").write_text(large)
    expected = left_out(1, 2) + block("a.py", small, 1, 100) + "== b.py:1-160 two\n"
    expected += "".join("%d:    KEY\n" % n for n in key_lines(160))
    assert answer("-e", "KEY", cwd=tmp_path) == (0, expected)


@pytest.mark.parametrize(("length", "printed"), [(249, True), (250, False)])
def test_e_counts_the_hit_lines_of_no_function_in_the_250(tmp_path, length, printed):
    source = dense("f", length)
    (tmp_path / "a.py").write_text(source)
    (tmp_path / "b.txt").write_text("KEY\n")
    listed = "== a.py:1-250 f\n" + "".join("%d:    KEY\n" % n for n in key_lines(250))
    shown = block("a.py", source, 1, length) if printed else left_out(1, 1) + "b.txt:1:KEY\n" + listed
    assert answer("-e", "KEY", cwd=tmp_path) == (0, "b.txt:1:KEY\n" + shown if printed else shown)


def test_a_hit_beyond_50_in_a_printed_function_is_not_counted(tmp_path):
    source = function("f", 60, 80)
    (tmp_path / "a.py").write_text(source)
    (tmp_path / "b.py").write_text(function("g", 200, 300))
    expected = block("a.py", source, 1, 80)
    expected += "readdef: hits left out: 200, in 1 files\nb.py: 200 hits\n"
    assert answer("-e", "KEY", cwd=tmp_path) == (0, expected)


def test_one_file_with_all_the_hits_lists_the_first_50_and_counts_the_others(tmp_path):
    (tmp_path / "a.py").write_text(function("f", 300, 302) + "KEY\n")
    expected = left_out(1, 1) + "== a.py:1-302 f\n" + "".join("%d:    KEY\n" % n for n in range(2, 52))
    expected += "readdef: hits left out: 251, in 1 files\na.py: 251 hits\n"
    assert answer("-e", "KEY", cwd=tmp_path) == (0, expected)


def test_exactly_50_hits_are_all_listed(tmp_path):
    (tmp_path / "a.py").write_text(function("f", 50, 300, step=6))
    expected = left_out(1, 1) + "== a.py:1-300 f\n" + "".join("%d:    KEY\n" % n for n in range(2, 297, 6))
    assert answer("-e", "KEY", cwd=tmp_path) == (0, expected)


@pytest.mark.parametrize("files", [50, 51])
def test_the_hits_left_out_are_counted_for_50_files(tmp_path, files):
    (tmp_path / "a.txt").write_text("KEY\n" * 50)
    for n in range(files):
        (tmp_path / ("b%02d.txt" % n)).write_text("KEY\n" * 5)
    expected = "".join("a.txt:%d:KEY\n" % n for n in range(1, 51))
    expected += "readdef: hits left out: %d, in %d files\n" % (5 * files, files)
    expected += "".join("b%02d.txt: 5 hits\n" % n for n in range(50))
    expected += "readdef: more hits: 5, in 1 files\n" if files == 51 else ""
    assert answer("-e", "KEY", cwd=tmp_path) == (0, expected)


def test_of_many_files_those_with_the_most_hits_left_out_come_first(tmp_path):
    for n in range(120):
        (tmp_path / ("f%03d.txt" % n)).write_text("KEY\n" * 3)
    (tmp_path / "z.txt").write_text("KEY\n" * 7)
    (tmp_path / "f100.txt").write_text("KEY\n" * 4)
    # 50 lines shown: all of f000 to f015 and two of f016, which is in the count with its third.
    listed = [("f%03d.txt" % (n // 3), n % 3 + 1) for n in range(50)]
    expected = "".join("%s:%d:KEY\n" % hit for hit in listed)
    expected += "readdef: hits left out: 318, in 105 files\nz.txt: 7 hits\nf100.txt: 4 hits\n"
    others = [n for n in range(17, 120) if n != 100]
    expected += "".join("f%03d.txt: 3 hits\n" % n for n in others[:48])
    expected += "readdef: more hits: 163, in 55 files\n"
    assert answer("-e", "KEY", cwd=tmp_path) == (0, expected)


def test_no_hit_for_a_plain_name_suggests_the_near_defined_names(tmp_path):
    (tmp_path / "a.py").write_text("def run_server():\n    pass\n")
    assert answer("-e", "run_sevrer", "a.py", cwd=tmp_path) == (
        1,
        "readdef: no hit: run_sevrer\nreaddef: not found: run_sevrer; near: run_server a.py:1\n",
    )


def test_no_hit_suggests_for_each_plain_name_the_pattern_holds(tmp_path):
    (tmp_path / "a.py").write_text("def run_server():\n    pass\n")
    # An escaped character separates the names; it is not part of one.
    assert answer("-e", r"run_sevrer\(", "a.py", cwd=tmp_path) == (
        1,
        "readdef: no hit: run_sevrer\\(\nreaddef: not found: run_sevrer; near: run_server a.py:1\n",
    )
    # Of two names, each with nothing to say gets no line.
    assert answer("-e", "run_sevrer|other", "a.py", cwd=tmp_path) == (
        1,
        "readdef: no hit: run_sevrer|other\nreaddef: not found: run_sevrer; near: run_server a.py:1\n",
    )


def test_no_hit_says_where_the_word_is_when_the_name_is_not_defined(tmp_path):
    (tmp_path / "a.py").write_text("from os import getcwd\n\nx = getcwd\n")
    assert answer("-e", r"getcwd\(", "a.py", cwd=tmp_path) == (
        1,
        "readdef: no hit: getcwd\\(\nreaddef: not found: getcwd; the word is at a.py:1, a.py:3\n",
    )


def test_no_hit_suggests_nothing_without_a_plain_name_or_for_a_defined_one(tmp_path):
    (tmp_path / "a.py").write_text("def run_server():\n    pass\n")
    assert answer("-e", r"\d+", "a.py", cwd=tmp_path) == (1, "readdef: no hit: \\d+\n")
    # The plain name is defined, so a name lookup has no not-found line for it.
    assert answer("-e", r"run_server\(x", "a.py", cwd=tmp_path) == (1, "readdef: no hit: run_server\\(x\n")
