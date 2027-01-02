"""readdef: -e PATTERN."""

import os
import re
import shutil
import subprocess
import sys
import time

import pytest
from helpers import DEFINITION, USAGE, answer, block, capped, dense, function, needs_scripts, readdef, real_rg, stand_in


def lines_of(path, source, *numbers):
    """Lines of `source` as -e prints those that are in no function."""
    lines = source.split("\n")
    return "".join("%s:%d:%s\n" % (path, n, lines[n - 1]) for n in numbers)


# case -> (file, source, the lines with KEY that are in no function and no top-level statement, spans of the
# functions and top-level statements printed)
HIT_CASES = {
    "python": (
        "a.py",
        'X = "KEY"\nclass A:\n    y = "KEY"\n\n    def m(self):\n        KEY\n\n'
        "        def inner():\n            KEY\n\n        return 1\n",
        [3],
        [(1, 1), (5, 11)],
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
    "script": ("run", "#!/usr/bin/env bash\nf() {\n  echo KEY\n}\nKEY=1\n", [], [(2, 4), (5, 5)]),
    "typescript": (
        "a.ts",
        "type T = {\n  KEY: number;\n};\nnamespace N {\n  const KEY = 1;\n}\n"
        "const X = class {\n  y = KEY;\n};\nclass Q {\n  m<T>(a: T) {\n    KEY;\n  }\n}\n",
        [2, 5],
        [(7, 9), (11, 13)],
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
    expected = ""
    for file in ("a.py", "b.py"):
        expected += block(file, source, 1, 3) + block(file, source, 6, 6)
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
        "readdef: no hit: NONE\nreaddef: not found: NONE; near: one a.py:1\n"
        + block("a.py", KEYS, 1, 2).replace("\n", " (not found: NONE; showing one)\n", 1),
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
    done = readdef("-e", "KEY", "a.yml", cwd=tmp_path, path=real_rg(bare))
    assert (done.returncode, done.stdout, done.stderr) == (0, "a.yml:1:key: KEY\n", "")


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
        (
            ("-e", "a", "plain"),
            "readdef: no such file or directory: plain; names do not go with -e: give only files and folders after"
            " PATTERN, or ask for a name without -e\n",
        ),
        (("-e", "a", "no.py:1"), "readdef: no such file or directory: no.py\n"),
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


@pytest.mark.parametrize("name", ["load", "Store.load", "Store::load", "load,save"])
def test_a_name_beside_the_files_of_e_is_refused_and_nothing_is_printed(tmp_path, name):
    (tmp_path / "a.py").write_bytes(DEFINITION)
    said = (
        "readdef: no such file or directory: %s; names do not go with -e: give only files and folders after PATTERN,"
        " or ask for a name without -e\n"
    )
    assert answer("-e", "def", name, "a.py", cwd=tmp_path) == (2, said % name)
    assert answer("--names", "-e", "def", "a.py", name, cwd=tmp_path) == (2, said % name)


@pytest.mark.parametrize(
    ("asked", "said"),
    [
        ("no/load", "no/load"),
        ("load.py", "load.py"),
        ("no load", "no load"),
        ("load:1", "load"),
        ("load*", None),
        ("Dockerfile", "Dockerfile; same name: sub/Dockerfile"),
    ],
    ids=["slash", "suffix", "space", "location", "glob", "a-file-elsewhere"],
)
def test_a_mistyped_path_beside_the_files_of_e_leaves_them_searched(tmp_path, asked, said):
    (tmp_path / "a.txt").write_text("KEY\n")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "Dockerfile").write_text("FROM x\n")
    line = "readdef: no such file or directory: %s\n" % said if said else "readdef: no file matches: %s\n" % asked
    assert answer("-e", "KEY", asked, "a.txt", cwd=tmp_path) == (0, line + "a.txt:1:KEY\n")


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
    # A file ast-grep cannot search (a name that is not UTF-8, or -) keeps the hit line; the others print the
    # one-line top-level statement around it.
    parsed = said == "" and file != "-"
    expected = f"== {shown}:1-1\n1:KEY = 1\n" if parsed else f"{shown}:1:KEY = 1\n"
    assert answer("-e", "KEY", cwd=tmp_path) == (0, said + expected)


@pytest.mark.skipif(sys.platform == "win32", reason="needs a file that cannot be read")
@pytest.mark.parametrize("named", [False, True], ids=["folder", "file"])
def test_e_says_what_it_could_not_search(tmp_path, named):
    (tmp_path / "a.txt").write_text("KEY\n")
    (tmp_path / "locked").write_text("KEY\n")
    (tmp_path / "locked").chmod(0)
    if os.access(tmp_path / "locked", os.R_OK):
        pytest.skip("this user reads every file")
    done = readdef("-e", "KEY", *(["a.txt", "locked"] if named else []), cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert re.fullmatch(r"readdef: not searched: (\./)?locked: .*\na\.txt:1:KEY\n", done.stdout)


def key_lines(length):
    return range(2, 2 + 8 * ((length + 5) // 8), 8)


def test_250_lines_together_are_printed_and_more_are_listed(tmp_path):
    source = dense("f", 249) + "KEY\n"
    (tmp_path / "a.py").write_text(source)
    assert answer("-e", "KEY", cwd=tmp_path) == (0, block("a.py", source, 1, 249) + block("a.py", source, 250, 250))
    source = dense("f", 250) + "KEY\n"
    (tmp_path / "a.py").write_text(source)
    expected = (
        left_out(1, 2)
        + "== a.py:1-250 f\n"
        + "".join("%d:    KEY\n" % n for n in key_lines(250))
        + block("a.py", source, 251, 251)
    )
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
    shown = block("a.py", source, 1, length) if printed else left_out(1, 1) + listed
    assert answer("-e", "KEY", cwd=tmp_path) == (0, shown + "b.txt:1:KEY\n")  # documentation after the source


def test_a_hit_beyond_50_in_a_printed_function_is_not_counted(tmp_path):
    source = function("f", 60, 80)
    (tmp_path / "a.py").write_text(source)
    (tmp_path / "b.py").write_text(function("g", 200, 300))
    expected = block("a.py", source, 1, 80)
    expected += "readdef: hits left out: 200, in 1 files\nb.py (200)\n"
    assert answer("-e", "KEY", cwd=tmp_path) == (0, expected)


def test_one_file_with_all_the_hits_lists_the_first_50_and_counts_the_others(tmp_path):
    (tmp_path / "a.py").write_text(function("f", 300, 302) + "KEY\n")
    expected = left_out(1, 1) + "== a.py:1-302 f\n" + "".join("%d:    KEY\n" % n for n in range(2, 52))
    expected += "readdef: hits left out: 251, in 1 files\na.py (251)\n"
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
    expected += "".join("b%02d.txt (5)\n" % n for n in range(50))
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
    expected += "readdef: hits left out: 318, in 105 files\nz.txt (7)\nf100.txt (4)\n"
    others = [n for n in range(17, 120) if n != 100]
    expected += "".join("f%03d.txt (3)\n" % n for n in others[:48])
    expected += "readdef: more hits: 163, in 55 files\n"
    assert answer("-e", "KEY", cwd=tmp_path) == (0, expected)


def test_no_hit_for_a_plain_name_suggests_the_near_defined_names(tmp_path):
    (tmp_path / "a.py").write_text("def run_server():\n    pass\n")
    assert answer("-e", "run_sevrer", "a.py", cwd=tmp_path) == (
        1,
        "readdef: no hit: run_sevrer\nreaddef: not found: run_sevrer; near: run_server a.py:1\n"
        + "== a.py:1-2 (not found: run_sevrer; showing run_server)\n1:def run_server():\n2:    pass\n",
    )


def test_no_hit_suggests_for_each_plain_name_the_pattern_holds(tmp_path):
    (tmp_path / "a.py").write_text("def run_server():\n    pass\n")
    # An escaped character separates the names; it is not part of one.
    assert answer("-e", r"run_sevrer\(", "a.py", cwd=tmp_path) == (
        1,
        "readdef: no hit: run_sevrer\\(\nreaddef: not found: run_sevrer; near: run_server a.py:1\n"
        + "== a.py:1-2 (not found: run_sevrer; showing run_server)\n1:def run_server():\n2:    pass\n",
    )
    # Of two names, each with nothing to say gets no line.
    assert answer("-e", "run_sevrer|other", "a.py", cwd=tmp_path) == (
        1,
        "readdef: no hit: run_sevrer|other\nreaddef: not found: run_sevrer; near: run_server a.py:1\n"
        + "== a.py:1-2 (not found: run_sevrer; showing run_server)\n1:def run_server():\n2:    pass\n",
    )


@pytest.mark.parametrize("pattern", ["run sevrer", "def run_sevrer\\(", "run_sevrer.*", "run_sevrer|a b"])
def test_no_hit_for_other_than_names_gets_no_line_per_word(tmp_path, pattern):
    (tmp_path / "a.py").write_text("def run_server():\n    pass\n")
    assert answer("-e", pattern, "a.py", cwd=tmp_path) == (1, f"readdef: no hit: {pattern}\n")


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


def test_a_hit_in_a_top_level_statement_prints_the_whole_statement(tmp_path):
    source = "from .helper import (\n    ONE,\n    TWO,\n    THREE,\n)\n\nX = 1\n"
    (tmp_path / "a.py").write_text(source)
    # A hit on the first line of a multi-line import prints the whole import.
    assert answer("-e", "from \\.helper", "a.py", cwd=tmp_path) == (0, block("a.py", source, 1, 5))
    # A hit on a line inside the import prints the same whole import.
    assert answer("-e", "TWO", "a.py", cwd=tmp_path) == (0, block("a.py", source, 1, 5))


def test_several_hits_in_one_statement_print_it_once(tmp_path):
    source = "from .helper import (\n    ONE,\n    TWO,\n)\n"
    (tmp_path / "a.py").write_text(source)
    assert answer("-e", "ONE|TWO|helper", "a.py", cwd=tmp_path) == (0, block("a.py", source, 1, 4))


def test_a_hit_in_a_one_line_statement_prints_it_as_a_block(tmp_path):
    source = "X = 1\nY = 2\n"
    (tmp_path / "a.py").write_text(source)
    assert answer("-e", "X = 1", "a.py", cwd=tmp_path) == (0, block("a.py", source, 1, 1))


def test_a_hit_inside_a_class_but_no_method_keeps_its_line(tmp_path):
    source = "class A:\n    KEY = 1\n\n    def m(self):\n        pass\n"
    (tmp_path / "a.py").write_text(source)
    assert answer("-e", "KEY", "a.py", cwd=tmp_path) == (0, "a.py:2:    KEY = 1\n")


def test_a_hit_in_a_long_statement_prints_an_excerpt_as_a_long_function_does(tmp_path):
    source = "X = [\n" + "".join("    %d,\n" % n for n in range(200)) + "]\n"
    (tmp_path / "a.py").write_text(source)
    code, out = answer("-e", "X = ", "a.py", cwd=tmp_path)
    assert code == 0
    # The 202-line statement is printed as an excerpt: its first lines and the hit, then "...".
    assert out.startswith("== a.py:1-202 excerpt, whole: a.py:1-202\n1:X = [\n")
    assert out.endswith("...\n")
    assert len(out) < len(source)


def test_a_hit_inside_a_c_include_guard_prints_the_declaration_not_the_guard(tmp_path):
    source = "#ifndef GUARD_H\n#define GUARD_H\n\nextern int v1;\nextern int v2;\n\n#endif\n"
    (tmp_path / "g.h").write_text(source)
    # A hit on a declaration inside the guard prints that declaration, not the whole guard.
    assert answer("-e", "extern int v2", "g.h", cwd=tmp_path) == (0, block("g.h", source, 5, 5))
    # A hit on the guard's own opening line keeps the old behaviour.
    code, out = answer("-e", "ifndef", "g.h", cwd=tmp_path)
    assert (code, out) == (0, "g.h:1:#ifndef GUARD_H\n")


def test_a_hit_inside_a_cpp_namespace_prints_the_member_not_the_namespace(tmp_path):
    source = "namespace n {\nint x = 1;\nvoid foo() {}\nnamespace inner {\nint z = 3;\n}\n}\n"
    (tmp_path / "n.cpp").write_text(source)
    # A hit on a member prints the member, not the whole namespace.
    assert answer("-e", "int x", "n.cpp", cwd=tmp_path) == (0, block("n.cpp", source, 2, 2))
    # Also when nested: a hit in the inner namespace prints the inner member.
    assert answer("-e", "int z", "n.cpp", cwd=tmp_path) == (0, block("n.cpp", source, 5, 5))
    # A hit on the namespace's own opening line keeps the old behaviour.
    code, out = answer("-e", "namespace n", "n.cpp", cwd=tmp_path)
    assert (code, out) == (0, "n.cpp:1:namespace n {\n")


def test_a_hit_inside_a_rust_mod_prints_the_item_not_the_mod(tmp_path):
    source = "mod mymod {\n    pub fn foo() {}\n    pub const X: i32 = 1;\n}\n"
    (tmp_path / "m.rs").write_text(source)
    assert answer("-e", "pub fn foo", "m.rs", cwd=tmp_path) == (0, block("m.rs", source, 2, 2))
    assert answer("-e", "pub const X", "m.rs", cwd=tmp_path) == (0, block("m.rs", source, 3, 3))


def test_only_the_listed_hits_get_a_statement_when_hits_exceed_the_limit(tmp_path):
    # More hits than LINES: only the first LISTED are read for definitions, and only they may get a
    # statement; a later hit keeps its bare line even when it is outside every definition.
    files = {}
    for n in range(200):
        source = "import os\nX%d = 1\nY%d = 2\nZ%d = 3\n" % (n, n, n)
        name = "f%03d.py" % n
        (tmp_path / name).write_text(source)
        files[name] = source
    code, out = answer("-e", "[XYZ][0-9]+ = ", cwd=tmp_path)
    assert code == 0
    # The output is a listing, not 600 statement blocks: it says how many are left out.
    assert "hits left out" in out or "functions with only their hit lines" in out


# case -> (file, source, the first and last line of the statement that holds line 3); the lines before it are
# another statement or a comment, which must not be taken with it.
STATEMENT_KINDS = {
    "python raise": ("a.py", 'x = 1\nraise ValueError(\n    "x",\n)\n', 2, 4),
    "js with": ("a.js", "// c\nwith (a) {\n  b();\n}\n", 2, 4),
    "js using": ("a.js", "// c\nusing held = open(\n  1,\n);\n", 2, 4),
    "ts call": ("a.ts", "// c\nfoo(\n  1,\n);\n", 2, 4),
    "tsx throw": ("a.tsx", "// c\nthrow new Error(\n  'x',\n);\n", 2, 4),
    "ts labeled": ("a.ts", "// c\nouter: for (;;) {\n  break outer;\n}\n", 2, 4),
    "ts block": ("a.ts", "// c\n{\n  a();\n}\n", 2, 4),
    "rust inner attribute": ("a.rs", "// c\n#![allow(\n    dead_code,\n)]\n", 2, 4),
    "rust macro after a doc comment": ("a.rs", "//! doc\nrules!(\n    a,\n);\n", 2, 4),
    "rust block comment": ("a.rs", "use a;\n/*\n words\n*/\n", 2, 4),
    "java module": ("module-info.java", "// c\nmodule a.b {\n    requires c;\n}\n", 2, 4),
    "java compact field": ("A.java", "// c\nint total = sum(\n    1);\n", 2, 3),
    "kotlin script call": ("a.gradle.kts", '// c\nplugins {\n    id("a")\n}\n', 2, 4),
    "kotlin script assignment": ("a.kts", "// c\nandroid.sdk = max(\n    1,\n)\n", 2, 4),
    "c macro call after a define": ("a.c", "#define A 1\nEXPORT_SYMBOL(\n    first);\n", 2, 3),
    "cpp static assert": ("a.cpp", '// c\nstatic_assert(\n    sizeof(int) == 4,\n    "x");\n', 2, 4),
    "bash for": ("a.sh", "# c\nfor ((i = 0; i < 3; i++)); do\n  :\ndone\n", 2, 4),
    "bash declare": ("a.sh", "# c\ndeclare -A m=(\n  [a]=1\n)\n", 2, 4),
    "bash test": ("a.sh", "# c\n[[ -f a &&\n  -f b ]]\n", 2, 3),
    "bash group": ("a.sh", "# c\n{\n  a\n}\n", 2, 4),
}


@pytest.mark.parametrize(("path", "source", "first", "last"), STATEMENT_KINDS.values(), ids=STATEMENT_KINDS)
def test_a_line_of_a_statement_of_any_kind_prints_the_whole_statement(tmp_path, path, source, first, last):
    (tmp_path / path).write_text(source)
    assert answer(f"{path}:3", cwd=tmp_path) == (0, block(path, source, first, last))


def test_a_hit_on_the_line_of_a_dotted_namespace_stays_the_line(tmp_path):
    source = "namespace A.B {\n  foo(\n    1);\n}\n"
    (tmp_path / "a.ts").write_text(source)
    assert answer("-e", "namespace", "a.ts", cwd=tmp_path) == (0, "a.ts:1:namespace A.B {\n")
    assert answer("a.ts:3", cwd=tmp_path) == (0, block("a.ts", source, 2, 3))


def without_pcre2(folder, monkeypatch):
    """Put an rg first on PATH that refuses -P, as one built without PCRE2 does."""
    if os.name != "posix":
        pytest.skip("the stand-in for rg is a script")
    real = shutil.which("rg")
    folder.mkdir()
    (folder / "rg").write_text(
        "#!%s\nimport os, sys\nif '-P' in sys.argv:\n"
        "    sys.stderr.write('rg: PCRE2 is not available in this build of ripgrep\\n')\n    sys.exit(2)\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (sys.executable, real, real)
    )
    (folder / "rg").chmod(0o755)
    monkeypatch.setenv("PATH", "%s%s%s" % (folder, os.pathsep, os.environ["PATH"]))


PCRE2 = pytest.mark.skipif(
    not shutil.which("rg")
    or subprocess.run(["rg", "--pcre2-version"], capture_output=True, check=False).returncode != 0,
    reason="this rg has no PCRE2",
)


@PCRE2
@pytest.mark.parametrize(
    "pattern",
    [r"^(?!.*(stdout|stderr)\.write).*\.(write|writelines)\(", r"(?<=out)\.write\(", r"(out)put\.write\(\1\)$"],
    ids=["look-ahead", "look-behind", "backreference"],
)
def test_a_pattern_that_needs_pcre2_is_searched_with_it(tmp_path, pattern):
    source = "def save(output, stdout):\n    stdout.write(1)\n    output.write(out)\n"
    (tmp_path / "a.py").write_bytes(source.replace("\n", "\r\n").encode())
    code, out = answer("-e", pattern, cwd=tmp_path)
    assert code == 0 and "3:    output.write(out)" in out, out


@PCRE2
def test_a_pattern_that_pcre2_refuses_says_why(tmp_path):
    (tmp_path / "a.txt").write_text("ab\n")
    code, out = answer("-e", "(?<=a+)b", cwd=tmp_path)
    assert code == 2 and out.startswith("readdef: bad pattern: ") and "lookbehind" in out, out


@PCRE2
def test_a_pattern_over_the_match_limit_of_pcre2_names_the_file_not_searched(tmp_path):
    (tmp_path / "a.txt").write_text("a" * 5000 + "!\n")
    code, out = answer("-e", r"(?=)(a+)+$", cwd=tmp_path)
    assert "not searched" in out and "match limit" in out, (code, out)


@pytest.mark.parametrize("pattern", ["^(?=.*a)(?=.*b)", "^(?!.*test)", r"^\s*(?!#)", "(?<=x)"])
def test_look_around_advice_names_no_pattern_that_matches_everything(tmp_path, pattern, monkeypatch):
    without_pcre2(tmp_path / "bin", monkeypatch)
    (tmp_path / "a.txt").write_text("ab\n")
    code, out = answer("-e", pattern, cwd=tmp_path)
    assert code == 2
    assert out.startswith("readdef: bad pattern: ") and "without it" not in out, out
    assert "search for the text itself" in out


def test_look_around_advice_names_the_pattern_without_it(tmp_path, monkeypatch):
    without_pcre2(tmp_path / "bin", monkeypatch)
    (tmp_path / "a.txt").write_text("foobar\n")
    code, out = answer("-e", "foo(?=bar)", cwd=tmp_path)
    assert code == 2
    assert "; the pattern foo, without it, finds those lines and more\n" in out, out


DOCS_AND_CODE = {
    "docs/a.md": "# KEY heading\n",
    "notes.txt": "KEY in notes\n",
    "src/z.py": 'def one():\n    return "KEY"\n\n\nX = [\n    "KEY",\n]\nclass C:\n    y = "KEY"\n',
    "tests/test_a.py": 'def test_one():\n    return "KEY"\n',
}


@pytest.mark.parametrize("more", [0, 300], ids=["whole", "listed"])
def test_hit_lines_of_docs_and_tests_outside_a_definition_come_after_the_source(tmp_path, more):
    for name, source in DOCS_AND_CODE.items():
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(source)
    (tmp_path / "tests" / "zzz.txt").write_text("KEY\n" * more)
    code, out = answer("-e", "KEY", cwd=tmp_path)
    assert code == 0
    source = [out.index("== src/z.py"), out.index("src/z.py:9:"), out.index("== tests/test_a.py")]
    documentation = [out.index("docs/a.md:1:# KEY heading"), out.index("notes.txt:1:KEY in notes")]
    assert max(source) < min(documentation), out


@needs_scripts
def test_a_file_ast_grep_crashed_on_is_not_given_to_it_again_for_its_statements(tmp_path):
    log, real = tmp_path / "log", shutil.which("ast-grep")
    (tmp_path / "bin").mkdir()
    stand_in(
        tmp_path / "bin",
        "import os, signal, sys\nif any(a.endswith('big.js') for a in sys.argv):\n"
        "    open(%r, 'a').write('run\\n')\n    os.kill(os.getpid(), signal.SIGKILL)\n"
        "os.execv(%r, sys.argv)" % (str(log), real),
    )
    (tmp_path / "big.js").write_text("var x = 'KEY';\n")
    path = "%s%s%s" % (tmp_path / "bin", os.pathsep, os.environ["PATH"])
    done = readdef("-e", "KEY", "big.js", cwd=tmp_path, path=path)
    said = "readdef: not searched for definitions: big.js (ast-grep crashed or ran out of memory)\n"
    assert (done.returncode, done.stdout) == (0, said + "big.js:1:var x = 'KEY';\n")
    assert log.read_text() == "run\n"


def test_a_hit_far_along_a_long_line_is_in_the_piece_that_is_printed(tmp_path):
    lines = [
        "é" * 300 + "KEY" + "y" * 300,
        "x" * 300 + "KEY",
        "x" * 150 + "K" * 300,  # a match longer than the cut
    ]
    # The bytes before this match are not UTF-8; the cut takes them, so nothing is said of them.
    (tmp_path / "a.txt").write_bytes("\n".join(lines).encode() + b"\n\xff" + "é".encode() * 300 + b"KEY\n")
    said = [
        "[cut] " + "é" * 100 + "KEY" + "y" * 97 + " [cut]",
        "[cut] " + "x" * 100 + "KEY",
        "[cut] " + "x" * 100 + "K" * 100 + " [cut]",
        "[cut] " + "é" * 100 + "KEY",
    ]
    expected = "".join(f"a.txt:{number}:{text}\n" for number, text in enumerate(said, 1))
    assert answer("-e", "KEY|K{50,}", "a.txt", cwd=tmp_path) == (0, expected)


def hit_line(path, number, text="x = 'KEY'"):
    return f"{path}:{number}: f{(number - 1) // 11}:     {text} # {'z' * 80}\n"


def functions_with_hits(path, functions):
    """A file of `functions` functions, named f0 on, with 10 hit lines each, as hit_line() prints them. The long
    comment on each def line keeps the code longer than the hit lines, which --names then prints.
    """
    path.parent.mkdir(exist_ok=True)
    body = f"    x = 'KEY' # {'z' * 80}\n" * 10
    path.write_text("".join(f"def f{n}():  # {'p' * 8000}\n{body}" for n in range(functions)))
    return [11 * n + i for n in range(functions) for i in range(2, 12)]  # the numbers of the hit lines


def test_a_broad_hit_list_counts_the_hits_of_docs_and_tests_per_file(tmp_path):
    source = functions_with_hits(tmp_path / "src" / "a.py", 2)
    tests = functions_with_hits(tmp_path / "tests" / "test_a.py", 12)
    (tmp_path / "CHANGELOG.md").write_text("KEY\n" * 7)
    code, out = answer("-e", "KEY", "--names", cwd=tmp_path)
    assert (code, out) == (
        0,
        "".join(hit_line("src/a.py", n) for n in source) + "readdef: hits left out: 127, in: CHANGELOG.md (7), "
        "tests/test_a.py (120)\n",
    )
    # The next call: a file given by name is never cut.
    code, out = answer("-e", "KEY", "--names", "tests/test_a.py", cwd=tmp_path)
    assert (code, out) == (0, "".join(hit_line("tests/test_a.py", n) for n in tests))


def test_a_hit_list_that_is_not_broad_prints_every_hit(tmp_path):
    functions_with_hits(tmp_path / "src" / "a.py", 2)
    functions_with_hits(tmp_path / "tests" / "test_a.py", 6)
    code, out = answer("-e", "KEY", "--names", cwd=tmp_path)
    assert code == 0 and out.count("\n") == 80 and "readdef:" not in out, out


def broad_counts(out):
    """path -> the number of hits that the line of a broad search says it left out."""
    said = re.search(r"(?m)^readdef: hits left out: (\d+), in: (.*)$", out)
    assert said, out
    counts = {path: int(n) for path, n in re.findall(r"(\S+) \((\d+)\)", said[2])}
    assert sum(counts.values()) == int(said[1])
    return counts


def test_a_broad_hit_list_shows_each_file_and_definition_before_further_hits(tmp_path):
    big = functions_with_hits(tmp_path / "a.py", 30)
    small = functions_with_hits(tmp_path / "z.py", 1)
    code, out = answer("-e", "KEY", "--names", cwd=tmp_path)
    assert code == 0 and len(out) < 9000, out
    printed = {path: [int(n) for n in re.findall(rf"(?m)^{path}:(\d+):", out)] for path in ("a.py", "z.py")}
    assert {(n - 1) // 11 for n in printed["a.py"]} == set(range(30))  # a hit of every function
    assert printed["z.py"] == small  # the files in turn: the small one is not crowded out
    assert broad_counts(out) == {"a.py": len(big) - len(printed["a.py"])}


@pytest.mark.parametrize("given", [["a.py", "."], ["a.py:1-165", "."]], ids=["file", "range"])
def test_a_broad_search_prints_every_hit_of_what_is_given_by_name(tmp_path, given):
    named = functions_with_hits(tmp_path / "a.py", 15)
    functions_with_hits(tmp_path / "b.py", 30)
    code, out = answer("-e", "KEY", "--names", *given, cwd=tmp_path)
    assert code == 0 and [int(n) for n in re.findall(r"(?m)^(?:\./)?a\.py:(\d+):", out)] == named, out
    assert [path.removeprefix("./") for path in broad_counts(out)] == ["b.py"]


def test_a_broad_search_of_a_folder_of_tests_shares_the_room_among_its_hits(tmp_path):
    functions_with_hits(tmp_path / "tests" / "test_a.py", 15)
    functions_with_hits(tmp_path / "tests" / "test_b.py", 15)
    for folder in ([], ["tests"]):
        code, out = answer("-e", "KEY", "--names", *folder, cwd=tmp_path)
        counts = broad_counts(out)
        assert code == 0 and len(out) < 9000 and sorted(counts) == ["tests/test_a.py", "tests/test_b.py"], out
        assert abs(counts["tests/test_a.py"] - counts["tests/test_b.py"]) <= 1


def test_a_broad_hit_list_keeps_the_definition_of_the_searched_name_in_a_test(tmp_path):
    functions_with_hits(tmp_path / "src" / "a.py", 2)
    functions_with_hits(tmp_path / "tests" / "test_a.py", 12)
    (tmp_path / "tests" / "test_b.py").write_text("def KEY():\n    pass\n")
    code, out = answer("-e", "KEY", "--names", cwd=tmp_path)
    assert code == 0 and out.startswith("tests/test_b.py:1: KEY: def KEY():\nsrc/a.py:2:"), out


def test_a_higher_output_limit_gives_a_broad_hit_list_more_room(tmp_path, monkeypatch):
    hits = functions_with_hits(tmp_path / "a.py", 30)
    code, out = capped("-e", "KEY", "--names", cwd=tmp_path, cap=200_000, monkeypatch=monkeypatch)
    assert code == 0 and out.count("\n") == len(hits) and "readdef:" not in out


@pytest.mark.parametrize("cap", [None, 300, 3000, 12_000])
@pytest.mark.parametrize(("functions", "body"), [(1, 3), (4, 30), (60, 12), (3, 400)])
def test_names_prints_no_more_than_the_whole_code_unless_the_list_is_short(tmp_path, monkeypatch, functions, body, cap):
    lines = "    KEY\n" * body
    (tmp_path / "a_file_with_a_long_name.py").write_text("".join(f"def f{n}():\n{lines}\n\n" for n in range(functions)))
    _code, names = capped("-e", "KEY", "--names", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)
    _code, code = capped("-e", "KEY", cwd=tmp_path, cap=cap, monkeypatch=monkeypatch)
    if "left out" not in code and "readdef: over" not in code:
        assert len(names) <= max(len(code), 2000), (names, code)
    # Nothing is cut in silence: every hit is printed, or its place or number is said.
    assert names.count("KEY") >= functions * body or "readdef:" in names, names


def hit_functions(path, functions, body):
    path.write_text("".join("def f%d():\n%s\n\n" % (n, "    KEY\n" * body) for n in range(functions)))


def test_a_hit_list_is_not_cut_to_the_length_of_code_that_is_cut_itself(tmp_path, monkeypatch):
    hit_functions(tmp_path / "a.py", 90, 6)
    code, out = capped("-e", "KEY", "--names", "a.py", cwd=tmp_path, cap=3000, monkeypatch=monkeypatch)
    assert code == 0 and len(out) > 2500 and len(re.findall(r"(?m)^a\.py:\d+: ", out)) > 40, out
    # The lines left out are named, so one more call prints them.
    assert "read next: a.py:" in out, out


def test_left_out_counts_name_files_rather_than_the_folder_that_was_searched(tmp_path, monkeypatch):
    for n in range(80):
        hit_functions(tmp_path / ("m%d.py" % n), 20, 3)
    (tmp_path / "sub").mkdir()
    hit_functions(tmp_path / "sub" / "s.py", 20, 3)
    code, out = capped("-e", "KEY", "--names", cwd=tmp_path, cap=1500, monkeypatch=monkeypatch)
    left = out.split("hits left out: ")[1].splitlines()[0]
    assert code == 0 and re.match(r"\d+, in: m\d+\.py \(\d+\), ", left) and left.endswith(" more files"), out


def hits(out):
    """The path and line number of each hit that --names prints."""
    return [line.rsplit(": ", 1)[0] for line in out.splitlines() if not line.startswith("readdef")]


@PCRE2
@pytest.mark.parametrize(
    ("pattern", "lf", "crlf"),
    [
        (r"return(?!\s)", [1], [1]),
        (r"return(?=\W)", [2], [2]),
        (r"foo\s(?!z)", [4], [4]),
        (r"foo$(?!z)", [3], [3]),
        (r"foo(?!.)", [3], [3]),
    ],
)
def test_pcre2_reads_the_end_of_a_line_alike_for_lf_and_crlf(tmp_path, pattern, lf, crlf):
    source = "return\nreturn x\nfoo\nfoo bar\n"
    (tmp_path / "lf.txt").write_bytes(source.encode())
    (tmp_path / "crlf.txt").write_bytes(source.replace("\n", "\r\n").encode())
    (tmp_path / "mixed.txt").write_bytes(b"x\r\n" + source.encode())
    _, out = answer("-e", pattern, "--names", cwd=tmp_path)
    found = {}
    for hit in hits(out):
        path, number = hit.split(":")[:2]
        found.setdefault(path, []).append(int(number))
    assert found == {"lf.txt": lf, "crlf.txt": crlf, "mixed.txt": [n + 1 for n in lf]}, out


@PCRE2
def test_a_pcre2_search_that_runs_too_long_ends_with_one_line_and_keeps_the_rest(tmp_path, monkeypatch):
    monkeypatch.setenv("READDEF_TIMEOUT_S", "8")  # the search gets a quarter of it
    (tmp_path / "slow.txt").write_text(("a" * 22 + "!\n") * 400)
    for n in range(5):
        (tmp_path / f"over{n}.txt").write_text("a" * 5000 + "!\n")
    (tmp_path / "b.py").write_text("def keep():\n    return 1\n")
    started = time.monotonic()
    _code, out = answer("keep", cwd=tmp_path, pattern=["-e", r"(?=)(a+)+$"])
    assert time.monotonic() - started < 8
    said = [line for line in out.splitlines() if "not searched" in line]
    # A line of rg for each file PCRE2 gave up on, and one for all that the time ran out for.
    assert "1:def keep():" in out and len(said) == 6, out
    assert all("match limit" in line for line in said[:5]), said
    assert said[5].startswith("readdef: not searched: ") and "the 2 s for the PCRE2 searches" in said[5], said


@PCRE2
@pytest.mark.parametrize(
    "pattern",
    [
        r"foo\nnext(?!x)",
        "foo\nnext(?!x)",
        r"(?=x)\ny",
        r"\<foo\>(?!_)",
        r"\b{start}foo(?!_)",
        r"[\w&&[^f]]oo(?!x)",
        r"[a-z--f]oo(?!x)",
    ],
)
def test_a_pattern_that_pcre2_reads_another_way_is_refused(tmp_path, pattern):
    (tmp_path / "a.txt").write_text("foo\nnext x\ny\n")
    code, out = answer("-e", pattern, cwd=tmp_path)
    assert code == 2 and out.startswith("readdef: bad pattern: ") and "PCRE2" in out, (code, out)


@PCRE2
@pytest.mark.parametrize("pattern", [r"(?<=f)[[:alpha:]](?!\n)[^\n]", r"(?<!\n)foo", r"(?<=f)[\[&]?oo"])
def test_a_pattern_that_both_read_alike_is_searched(tmp_path, pattern):
    (tmp_path / "a.txt").write_text("foo\n")
    assert answer("-e", pattern, "--names", cwd=tmp_path)[1].startswith("a.txt:1:")


@PCRE2
@pytest.mark.parametrize(
    "pattern",
    [r"(?P<q>o)(?P=q)", r"(?P<q>o)\k<q>", r"(?P<q>o)\k{q}", r"(o)\g1", r"(o)\g{-1}", r"(?<=f)(?P<q>o)(?P=q)"],
)
def test_a_backreference_of_any_spelling_is_searched_with_pcre2(tmp_path, pattern):
    (tmp_path / "a.txt").write_text("fo\nfoo\n")
    code, out = answer("-e", pattern, "--names", cwd=tmp_path)
    assert code == 0 and out.startswith("a.txt:2:"), (code, out)


@PCRE2
def test_a_slow_file_does_not_take_the_hits_of_the_others(tmp_path, monkeypatch):
    monkeypatch.setenv("READDEF_TIMEOUT_S", "12")  # the search gets a quarter of it
    (tmp_path / "slow.txt").write_text(("a" * 22 + "!\n") * 400)
    (tmp_path / "good.py").write_text("x = aaa\n")
    _, out = answer("-e", r"(?=)(a+)+$", "--names", cwd=tmp_path)
    assert "good.py:1:" in out and "not searched: slow.txt" in out and "no hit" not in out, out


@PCRE2
def test_a_slow_file_keeps_the_hits_before_where_it_stopped(tmp_path, monkeypatch):
    monkeypatch.setenv("READDEF_TIMEOUT_S", "8")  # the search gets a quarter of it
    (tmp_path / "slow.txt").write_text("aaa\n" + ("a" * 22 + "!\n") * 400)
    _, out = answer("-e", r"(?=)(a+)+$", "--names", cwd=tmp_path)
    assert "slow.txt:1:aaa" in out and "not searched: slow.txt" in out, out


@PCRE2
def test_no_hit_says_when_not_every_file_was_searched(tmp_path):
    (tmp_path / "a.txt").write_text("a" * 5000 + "!\n")
    (tmp_path / "b.txt").write_text("b\n")
    code, out = answer("-e", r"(?=)(a+)+$", cwd=tmp_path)
    assert code == 2 and "readdef: no hit in the files searched: " in out, (code, out)


@PCRE2
@pytest.mark.parametrize(
    "line_break",
    [
        r"\x0A",
        r"\x0a",
        r"\xA",
        r"\x{a}",
        r"\x{000A}",
        r"\012",
        r"\o{12}",
        r"\cJ",
        r"\R",
        r"[\n]",
        r"[\x0a]",
        "[\n]",
        r"\12",
        r"[\12]",
        r"\x{ A }",
        r"\o{ 12 }",
        r"\v",
        "\\\n",
    ],
)
def test_every_spelling_of_a_line_break_is_refused_with_look_around(tmp_path, line_break):
    (tmp_path / "a.txt").write_text("foo\nnext\n")
    code, out = answer("-e", f"(?=f)foo{line_break}next", cwd=tmp_path)
    assert code == 2 and "a line break matches nothing" in out, (code, out)


@PCRE2
@pytest.mark.parametrize(
    "pattern",
    [r"o\s(?!z)", r"o[\n ](?!z)", r"o[^x](?!z)", r"o[\t\n](?!z)", r"(?!(?:a\n))o", r"(?<!a)o(?!\n)[[:space:]]"],
)
def test_what_matches_more_than_a_line_break_or_stands_in_a_negative_look_around_is_searched(tmp_path, pattern):
    (tmp_path / "a.txt").write_text("fo o\to\n")
    code, out = answer("-e", pattern, "--names", cwd=tmp_path)
    assert code == 0 and out.startswith("a.txt:1:"), (code, out)


@PCRE2
def test_a_line_break_after_a_negative_look_around_is_refused(tmp_path):
    (tmp_path / "a.txt").write_text("b\nc\n")
    code, out = answer("-e", r"(?<!a)b\nc", cwd=tmp_path)
    assert code == 2 and "a line break matches nothing" in out, (code, out)


@PCRE2
@pytest.mark.parametrize("pattern", [r"\h(?=b)", r"(?>a )(?=b)", r"\h(o)\1", r"(?=b)\h*b"])
def test_look_around_or_a_backreference_is_searched_wherever_it_stands(tmp_path, pattern):
    (tmp_path / "a.txt").write_text("a b oo\n")
    code, out = answer("-e", pattern, "--names", cwd=tmp_path)
    assert code == 0 and out.startswith("a.txt:1:"), (code, out)


@PCRE2
def test_pcre2_leaves_out_the_files_with_a_nul_byte_that_the_normal_search_leaves_out(tmp_path):
    filler = "x\n" * 100_000
    (tmp_path / "early.txt").write_text("hit early\n" + filler + "\0\nhit late\n")
    (tmp_path / "late.txt").write_text(filler + "\0\nhit late\n")
    (tmp_path / "small.txt").write_text("hit\n\0\n")
    _, normal = answer("-e", "hit", "--names", cwd=tmp_path)
    _, pcre2 = answer("-e", "hit(?!z)", "--names", cwd=tmp_path)
    assert "late.txt" not in normal and "early.txt" in normal, normal
    assert pcre2 == normal
    assert answer("-e", "hit(?!z)", "late.txt", "--names", cwd=tmp_path)[1].endswith(":100002:hit late\n")


@PCRE2
def test_an_open_class_in_a_long_pattern_is_read_in_one_pass(tmp_path):
    (tmp_path / "a.txt").write_text("x\n")
    started = time.monotonic()
    code, out = answer("-e", "(?=x)" + "[*" * 8000, cwd=tmp_path)
    assert code == 2 and out.startswith("readdef: bad pattern: ") and time.monotonic() - started < 3, out[:200]


@PCRE2
def test_a_name_in_a_look_around_alone_gets_no_near_name(tmp_path):
    (tmp_path / "a.py").write_text("def helper():\n    pass\n")
    assert answer("-e", r"(?<=helpr)\(zzqq", "a.py", cwd=tmp_path)[1].count("helpr") == 1


@PCRE2
@pytest.mark.parametrize(
    "pattern",
    [
        r"[^\t\x20-\x7e](?!z)",
        r"[^\t -~](?!z)",
        r"(?<!q)[^\x09\x20-\x7E]",
        r"[^[:print:]\t](?!z)",
        r"[\x0a-\x1f](?!z)",
        r"[\x01-\x08\x0a-\x1f](?!z)",
        r"[\x{3000}\n](?!z)",
        r"foo[\r\n]bar(?!z)",
        r"form[\f\n]feed(?!z)",
        r"foo[\r\n]+bar(?!z)",
        r"foo(?=[\r\n]|$)",
        r"foo[^\S\t ]?(?!z)",
    ],
)
def test_a_class_that_can_match_more_than_a_line_break_is_searched_as_rg_does(tmp_path, pattern):
    data = "foo\rbar\nform\x0cfeed\nfoo\n\x01\x1f \u3000\u00e9\n"
    (tmp_path / "a.txt").write_bytes(data.encode())
    expected = subprocess.run(
        ["rg", "-P", "-n", "-e", pattern, "a.txt"], cwd=tmp_path, capture_output=True, check=False
    )
    want = [line.split(b":")[0].decode() for line in expected.stdout.split(b"\n") if line]
    code, out = answer("-e", pattern, "--names", cwd=tmp_path)
    got = [line.split(":")[1] for line in out.split("\n") if line.startswith("a.txt:")]
    assert want and code == 0 and got == want, (code, out, want)


@PCRE2
@pytest.mark.parametrize(
    "pattern",
    [
        r"foo[\r\n]+(?!z)",
        r"[\r\n]+(?!z)",
        r"foo(?=[\r\n])",
        r"foo\r(?!z)",
        r"foo\x0d(?!z)",
        "foo\r(?!z)",
        r"foo[\x0d]$(?!z)|bar$(?!z)",
    ],
)
@pytest.mark.parametrize("data", [b"foo\r\nbar\r\nx\r\nfoo\r\n", b"foo\r\nfoo\nbar\nfoo\rx\nbar\r\n"])
def test_a_part_of_cr_and_lf_alone_finds_what_rg_finds_at_crlf_line_ends(tmp_path, pattern, data):
    (tmp_path / "a.txt").write_bytes(data)
    found = []
    for flags in [], ["--crlf"]:
        command = ["rg", "-P", "-n", *flags, "-e", pattern, "a.txt"]
        expected = subprocess.run(command, cwd=tmp_path, capture_output=True, check=False)
        found.append([int(line.split(b":")[0]) for line in expected.stdout.split(b"\n") if line])
    # Of rg --crlf, which `$` needs, the CRLF lines count too.
    want = found[0] + [n for n in found[1] if data.split(b"\n")[n - 1].endswith(b"\r")]
    code, out = answer("-e", pattern, "--names", cwd=tmp_path)
    got = [int(line.split(":")[1]) for line in out.split("\n") if line.startswith("a.txt:")]
    assert want and code == 0 and got == sorted(set(want)), (code, out, want)


@PCRE2
@pytest.mark.parametrize("name", ["lf.txt", "crlf.txt"])
def test_a_file_that_runs_out_of_time_keeps_its_earlier_hit_with_either_line_end(tmp_path, monkeypatch, name):
    monkeypatch.setenv("READDEF_TIMEOUT_S", "12")  # the search gets a quarter of it
    body = "aaa\n" + ("a" * 22 + "!\n") * 400
    (tmp_path / name).write_bytes(body.replace("\n", "\r\n" if name == "crlf.txt" else "\n").encode())
    _, out = answer("-e", r"(?=)(a+)+$", name, "--names", cwd=tmp_path)
    assert f"{name}:1:aaa" in out and f"not searched: {name}" in out, out
