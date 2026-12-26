"""readdef: bad use and failing programs."""

import json
import shutil
import sys

import pytest
from helpers import DEFINITION, SOURCES, USAGE, block, patched, readdef, stand_in, walking_rg


@pytest.mark.parametrize(
    ("name", "hint"),
    [("missing", ""), ("plai", "; near: plain"), ("lain", "; near: plain"), ("PLAIN", "; near: plain")],
)
def test_a_name_that_is_not_there_exits_1_with_one_line(tmp_path, name, hint):
    (tmp_path / "a.py").write_text(SOURCES["a.py"][0])
    done = readdef(name, "a.py", cwd=tmp_path)
    line = "readdef: not found: %s%s%s\n" % (name, hint, " a.py:1" if hint else "")
    if hint:  # a misspelled name gets the full command with the suggestion in its place
        line += "tip: readdef plain a.py\n"
    assert (done.returncode, done.stdout, done.stderr) == (1, line, "")


def test_a_dollar_is_not_a_regular_expression(tmp_path):
    (tmp_path / "a.js").write_text("const a = () => 1;\n")
    assert readdef("a$", cwd=tmp_path).returncode == 1


BAD_USE = [(), ("a.*",), ("1abc",), ("x'}}",), ("",), ("--json",), ("a", "--json")]


BAD_LISTS = [(",",), ("a,b.*",), ("a.",), (".a",), ("a..b",), ("a:::b",)]


@pytest.mark.parametrize("args", BAD_USE + BAD_LISTS)
def test_bad_use_prints_the_usage_and_exits_2(tmp_path, args):
    done = readdef(*args, cwd=tmp_path)
    if args and args[-1].startswith("-"):
        # An unknown option gets one line with the command without it, not the whole usage.
        rest = [a for a in args if not a.startswith("-")]
        line = "readdef: unknown option: %s%s\n" % (
            args[-1],
            "; try: readdef " + " ".join(rest) if rest else "",
        )
        assert (done.returncode, done.stdout, done.stderr) == (2, line, "")
    else:
        assert (done.returncode, done.stdout, done.stderr) == (2, USAGE, "")


def test_a_path_that_does_not_exist_exits_2(tmp_path):
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    done = readdef("plain", "no-such", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (2, "readdef: no such file or directory: no-such\n", "")


def test_without_ast_grep_one_line_and_exit_2(tmp_path):
    done = readdef("plain", cwd=tmp_path, path=walking_rg(tmp_path))
    assert (done.returncode, done.stderr) == (2, "")
    assert done.stdout.startswith("readdef: cannot run ast-grep (is it installed and on PATH?): ")
    assert done.stdout.count("\n") == 1


@pytest.mark.skipif(shutil.which("true") is None, reason="needs a POSIX system")
def test_a_file_that_vanished_after_the_search_gives_one_line(tmp_path):
    name = {"text": "plain", "range": {"start": {"line": 1, "column": 4}}}
    where = {"start": {"line": 0}, "end": {"line": 1, "column": 1}}
    match = [{"ruleId": "python", "file": "gone.py", "range": where, "metaVariables": {"single": {"N": name}}}]
    stand_in(tmp_path, "print(%r)\n" % json.dumps(match))
    (tmp_path / "empty").mkdir()  # not the folder of the stand-ins: they are `#!` scripts with the word
    done = readdef("plain", cwd=tmp_path / "empty", path=walking_rg(tmp_path))
    message = "readdef: cannot read gone.py: No such file or directory\n"
    assert (done.returncode, done.stdout, done.stderr) == (2, message, "")


@pytest.mark.skipif(sys.platform != "linux", reason="needs RLIMIT_AS bounding the read, verified on Linux")
def test_a_file_too_large_for_memory_gives_one_line_and_the_other_files_answer(tmp_path):
    """A read that runs out of memory is a cannot-read line and exit 2, never a traceback."""
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    with open(tmp_path / "big.log", "wb") as f:
        f.truncate(3 << 30)  # sparse: instant to make, 3 GiB to read
    oom = (
        "import resource\n"
        "soft, hard = resource.getrlimit(resource.RLIMIT_AS)\n"
        "resource.setrlimit(resource.RLIMIT_AS, (2 << 30, hard))"
    )
    said = "readdef: cannot read big.log: Cannot allocate memory\n"
    done = patched(oom, "a.py", "big.log", cwd=tmp_path)
    expected = said + block("a.py", "def plain():\n    pass\n", 1, 2)
    assert (done.returncode, done.stdout, done.stderr) == (2, expected, "")
    done = patched(oom, "big.log", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (2, said, "")


@pytest.mark.parametrize(
    ("script", "message"),
    [
        ("import sys\nprint('[]')\nsys.stderr.write('boom\\n')\nsys.exit(3)\n", "boom\n"),
        ("import sys\nsys.stderr.write('silent crash\\n')\n", "silent crash\n"),
        ("import sys\nsys.stderr.write('sg: summary|file: 1\\nboom\\n')\n", "boom\n"),
        ("import sys\nsys.exit(7)\n", "readdef: ast-grep exited 7\n"),
        ("", "readdef: ast-grep exited 0\n"),
    ],
)
def test_a_failing_ast_grep_exits_2_with_its_message(tmp_path, script, message):
    stand_in(tmp_path, script)
    done = readdef("plain", cwd=tmp_path, path=walking_rg(tmp_path))
    assert (done.returncode, done.stdout, done.stderr) == (2, message, "")


@pytest.mark.parametrize("cut", range(5))
def test_an_error_line_inside_a_status_line_is_still_reported(tmp_path, cut):
    # ast-grep writes the status line in these pieces; its other threads print errors between them.
    pieces = ["sg: entity", "|file|big.py: ", "skipped=largeFile", "\n"]
    pieces.insert(cut, "ERROR: ./closed: Permission denied (os error 13)\n")
    stand_in(tmp_path, "import sys\nprint('[]')\nsys.stderr.write(%r)\n" % "".join(pieces))
    done = readdef("plain", cwd=tmp_path, path=walking_rg(tmp_path))
    assert (done.returncode, done.stderr) == (1, "")
    assert done.stdout == (
        "readdef: not searched: big.py (largeFile)\nreaddef: not searched: ./closed: Permission denied (os error 13)\n"
        "readdef: not found: plain\n"
    )


def test_a_nul_byte_before_a_definition_does_not_hide_it(tmp_path):
    (tmp_path / "a.py").write_bytes(b"# \0\n" + DEFINITION)
    done = readdef("plain", cwd=tmp_path)
    assert (done.returncode, done.stdout.splitlines()[:1], done.stderr) == (0, ["== a.py:1-3"], "")
