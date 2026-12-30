"""Arguments that are not there beside a folder, the bounds of the search outside the given paths, statements that
share a line, and smaller cases of names, calls, comments and outlines.
"""

import os
import shutil
import sys

import pytest
from helpers import answer, block, capped, readdef, repository_of

ONE = "def one():\n    pass\n"
WANTED = "def wanted():\n    pass\n"


@pytest.mark.parametrize("missing", ["nope:3", "nope.py:3", "*.zz:3", "x:-5", "HEAD~9:src/a.py:2"])
def test_a_folder_named_first_is_not_printed_beside_an_argument_that_is_not_there(tmp_path, missing):
    repository_of(tmp_path, {"src/a.py": ONE, "src/other.py": "def other():\n    pass\n"})
    code, out = answer("src", "src/a.py:1-2", missing, cwd=tmp_path)
    assert code == 0
    assert "readdef: not printed whole beside an argument that is not there: src\n" in out
    assert out.endswith(block("src/a.py", ONE, 1, 2))
    assert "other" not in out


def defined_outside(tmp_path, *, git):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "a.py").write_text("wanted()\n")
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "b.py").write_text(WANTED)
    if git:
        repository_of(tmp_path, {})


@pytest.mark.skipif(os.name != "posix", reason="the stand-in rg is a script")
@pytest.mark.parametrize("git", [False, True])
def test_a_slow_search_outside_the_paths_is_given_up(tmp_path, git):
    defined_outside(tmp_path, git=git)
    (tmp_path / "bin").mkdir()
    real = shutil.which("rg")
    script = tmp_path / "bin" / "rg"
    script.write_text(
        "#!%s\nimport os, sys, time\nif '--max-filesize' in sys.argv:\n    time.sleep(120)\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (sys.executable, real, real)
    )
    script.chmod(0o755)
    path = str(tmp_path / "bin") + os.pathsep + os.environ["PATH"]
    done = readdef("wanted", "sub", cwd=tmp_path, path=path)
    assert (done.returncode, done.stdout, done.stderr) == (
        1,
        "readdef: not found: wanted; the word is at sub/a.py:1\n"
        "readdef: not searched outside the paths: the search took too long\n",
        "",
    )


@pytest.mark.parametrize("git", [False, True])
def test_a_large_file_outside_the_paths_is_not_read(tmp_path, git):
    defined_outside(tmp_path, git=git)
    (tmp_path / "other" / "big.txt").write_text("wanted\n" * 200_000)
    said = "readdef: not found: wanted; defined at other/b.py:1 (outside the given paths)\n"
    said += block("other/b.py", WANTED, 1, 2).replace(
        "\n", " (not found: wanted; showing wanted, outside the given paths)\n", 1
    )
    assert answer("wanted", "sub", cwd=tmp_path) == (1, said)


@pytest.mark.parametrize(
    ("file", "source", "asked", "last"),
    [
        ("a.rs", "use a::{\n    b,\n}; // needle\n\nfn f() {}\n", ["-e", "needle", "a.rs"], 3),
        ("a.rs", "use a::{\n    b,\n}; // needle\n\nfn f() {}\n", ["a.rs:3"], 3),
        ("p.py", "x = 1; needle = [\n    2,\n]\n\ndef f():\n    pass\n", ["p.py:1"], 3),
        ("c.c", "int table[] = {\n    1,\n}; // needle\n\nint f(void) { return 0; }\n", ["c.c:3"], 3),
    ],
)
def test_statements_that_share_a_line_are_printed_together(tmp_path, file, source, asked, last):
    (tmp_path / file).write_text(source)
    code, out = answer(*asked, cwd=tmp_path)
    assert code == 0
    assert out.endswith(block(file, source, 1, last))
    assert "braces" not in out


def test_a_rust_module_is_found_beside_a_folder_of_its_name(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "lib.rs").write_text("mod tests;\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "t.rs").write_text("fn in_the_folder() {}\n")
    assert answer("tests", "src", cwd=tmp_path) == (0, block("src/lib.rs", "mod tests;\n", 1, 1))
    code, out = answer("tests", cwd=tmp_path)  # without a path the folder is what is meant
    assert code == 0
    assert "fn in_the_folder" in out


KOTLIN = (
    'class Repo\n/** doc */\n@Named("a)") internal constructor(val a: Int) {\n    fun f() {}\n}\n\n'
    'class Three\n/** d */\nconstructor(val s: String = ":)") {\n    val o = "{"\n    val c = \'{\'\n'
    '    val r = """\n    { ( """\n}\n\nfun after() {}\n'
)


@pytest.mark.parametrize(("name", "first", "last"), [("Repo", 1, 5), ("Three", 7, 14)])
def test_a_bracket_in_a_kotlin_string_does_not_cut_the_class(tmp_path, name, first, last):
    (tmp_path / "k.kt").write_text(KOTLIN)
    code, out = answer(name, "k.kt", cwd=tmp_path)
    assert code == 0
    assert out.startswith("== k.kt:%d-%d\n" % (first, last))
    assert out.endswith("%d:}\n" % last)


def test_thousands_of_files_are_printed_within_the_time_limit(tmp_path):
    for n in range(3000):
        (tmp_path / ("f%d.py" % n)).write_text("def f():\n    pass\n")
    code, out = answer(".", cwd=tmp_path)  # answer() gives a call 60 seconds
    assert code == 0
    assert len(out) <= 29_000
    assert out.splitlines()[-1].startswith("readdef: over 24000 characters; not printed, read next: ")


CALLS = "def calls():\n    helper()\n\n\ndef unrelated():\n    pass\n"


def test_a_missing_path_before_callers_does_not_print_the_other_file_whole(tmp_path):
    (tmp_path / "calls.py").write_text(CALLS)
    code, out = answer("calls.py", "nope.py", "--callers", "helper", cwd=tmp_path)
    assert code == 0
    assert out.startswith("readdef: no such file or directory: nope.py\n")
    assert "helper()" in out
    assert "unrelated" not in out


def test_only_missing_paths_before_callers_search_the_folder_above_them(tmp_path):
    (tmp_path / "calls.py").write_text(CALLS)
    said = "readdef: no such file or directory: nope.py; searched . instead\n"
    assert answer("nope.py", "--callers", "helper", cwd=tmp_path) == (0, said + block("calls.py", CALLS, 1, 2))
    said = "readdef: no such file or directory: ../nope.py\n"
    assert answer("../nope.py", "--callers", "helper", cwd=tmp_path) == (2, said)


def test_a_line_before_callers_does_not_print_the_paths_after_them_whole(tmp_path):
    (tmp_path / "calls.py").write_text(CALLS)
    (tmp_path / "more").mkdir()
    (tmp_path / "more" / "m.py").write_text(CALLS)
    code, out = answer("calls.py:1", "--callers", "helper", "more", cwd=tmp_path)
    assert code == 0
    assert block("calls.py", CALLS, 1, 2) in out
    assert block("more/m.py", CALLS, 1, 2) in out
    assert "unrelated" not in out


def test_a_bare_folder_before_callers_is_said_to_be_taken_as_a_folder(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "calls.py").write_text(CALLS)
    said = "readdef: src is a folder, not looked up as a name: calls are searched in it\n"
    code, out = answer("src", "--callers", "helper", cwd=tmp_path)
    assert (code, out) == (0, said + block("src/calls.py", CALLS, 1, 2))
    code, out = answer("src/", "--callers", "helper", cwd=tmp_path)
    assert (code, out) == (0, block("src/calls.py", CALLS, 1, 2))


@pytest.mark.parametrize("args", [["."], ["-e", "needle", "."], ["--outline", "."], ["needle", "."]])
def test_a_limit_of_1000_characters_is_not_passed(tmp_path, monkeypatch, args):
    for n in range(100):
        folder = tmp_path / ("directory_with_a_long_name_%03d" % n) / "another_long_directory_name"
        folder.mkdir(parents=True)
        (folder / ("module_with_a_long_name_%03d.py" % n)).write_text("def target_%d():\n    needle()\n" % n)
    (tmp_path / "big.py").write_text("def needle():\n    pass\n\n\n" * 200)
    capped(*args, cwd=tmp_path, cap=1000, monkeypatch=monkeypatch)


RAW = "mod r#type {\n    pub fn r#match() {}\n}\n\nfn user() {\n    r#type::r#match();\n}\n"


@pytest.mark.parametrize(("name", "first", "last"), [("type", 1, 3), ("r#type", 1, 3), ("r#match", 2, 2)])
def test_a_rust_raw_identifier_is_found_with_and_without_its_prefix(tmp_path, name, first, last):
    (tmp_path / "a.rs").write_text(RAW)
    assert answer(name, "a.rs", cwd=tmp_path) == (0, block("a.rs", RAW, first, last))


@pytest.mark.parametrize("name", ["match", "r#match"])
def test_the_calls_of_a_rust_raw_identifier_are_found(tmp_path, name):
    (tmp_path / "a.rs").write_text(RAW)
    assert answer("--callers", name, "a.rs", cwd=tmp_path) == (0, block("a.rs", RAW, 5, 7))


@pytest.mark.parametrize(
    ("source", "first", "last"),
    [
        ("//! crate docs\n\nfn first() {}\n", 3, 3),
        ("//! crate docs\n/// own\nfn first() {}\n", 2, 3),
        ("/*! crate\n docs */\n// own\nfn first() {}\n", 3, 4),
    ],
)
def test_the_docs_of_a_rust_crate_are_not_the_comment_of_its_first_item(tmp_path, source, first, last):
    (tmp_path / "a.rs").write_text(source)
    assert answer("first", "a.rs", cwd=tmp_path) == (0, block("a.rs", source, first, last))


def test_two_closures_on_one_line_are_outlined_once(tmp_path):
    (tmp_path / "g.go").write_text("package a\n\nvar a, b = func() {}, func() {}\n")
    code, out = answer("--outline", "g.go", cwd=tmp_path)
    assert code == 0
    assert out.count("var a, b") == 1
