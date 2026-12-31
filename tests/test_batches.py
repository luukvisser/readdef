"""readdef: how the search programs are run."""

import json
import os
import shutil
import subprocess
import sys

import pytest
from helpers import (
    DEFINITION,
    HUGE,
    LONG,
    READDEF,
    TWO,
    block,
    listing,
    needs_scripts,
    put_same,
    readdef,
    stand_in,
    too_many,
    walking_rg,
)


@pytest.mark.skipif(sys.platform != "linux", reason="needs Linux's limit for one argument")
def test_more_names_than_one_argument_holds_says_so(tmp_path):
    # The file holds a wanted name, so that ripgrep leaves ast-grep something to search.
    (tmp_path / "a.py").write_text("def name0000():\n    pass\n")
    done = readdef(",".join("name%04d" % n for n in range(2000)), ".", cwd=tmp_path)
    message = "readdef: too many or too long names for one search; give fewer or shorter ones\n"
    assert (done.returncode, done.stdout, done.stderr) == (2, message, "")


@pytest.mark.skipif(sys.platform == "win32", reason="needs programs that are scripts")
def test_several_names_start_each_search_program_once(tmp_path):
    (tmp_path / "bin").mkdir()
    log = tmp_path / "started"
    for name in ("rg", "ast-grep"):
        real = shutil.which(name)
        wrapper = tmp_path / "bin" / name
        wrapper.write_text(
            "#!%s\nimport os, sys\nif '--version' not in sys.argv:\n    with open(%r, 'a') as log:\n"
            "        log.write(%r)\n"
            "os.execv(%r, [%r, *sys.argv[1:]])\n" % (sys.executable, str(log), name + "\n", real, real)
        )
        wrapper.chmod(0o755)
    (tmp_path / "a.py").write_text(TWO)
    (tmp_path / "b.py").write_text("def three():\n    pass\n")
    done = readdef("one,two,three", cwd=tmp_path, path=tmp_path / "bin")
    assert (done.returncode, done.stderr) == (0, "")
    # The first rg run finds the repositories below a folder that is in none.
    assert log.read_text() == "rg\nrg\nast-grep\n"


@pytest.mark.skipif(sys.platform == "win32", reason="runs the Windows batch size where no real limit applies")
def test_on_windows_each_command_line_of_ast_grep_fits(tmp_path):
    log = tmp_path / "lengths"
    real = shutil.which("ast-grep")
    stand_in(
        tmp_path,
        "import os, subprocess, sys\nwith open(%r, 'a') as log:\n"
        "    print(len(subprocess.list2cmdline(['ast-grep', *sys.argv[1:]])), file=log)\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (str(log), real, real),
    )
    # Named files only: pathlib, which the folder search uses, cannot run as Windows here.
    files = ["%s%03d.py" % ("x" * 140, n) for n in range(300)]
    for file in files:
        (tmp_path / file).write_bytes(DEFINITION)
    # ctypes and tempfile: they cannot be imported after os.name has changed.
    as_windows = (
        "import ctypes, os, runpy, sys, tempfile; os.name = 'nt'; runpy.run_path(sys.argv.pop(1), run_name='__main__')"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", as_windows, str(READDEF), "plain", *files],
        cwd=tmp_path,
        env={**os.environ, "PATH": str(tmp_path), "READDEF_MAX_CHARS": "1000000"},  # all 300 blocks are counted
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert (done.returncode, done.stderr, done.stdout.count("== ")) == (0, "", 300)
    lengths = [int(line) for line in log.read_text().split()]
    assert len(lengths) > 1 and max(lengths) <= 32_767, lengths


def test_a_named_file_with_definitions_of_over_250_lines_is_printed_in_full(tmp_path):
    source = LONG * 9
    (tmp_path / "a.py").write_text(source)
    done = readdef("same", "a.py", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == "".join(block("a.py", source, n, n + 29) for n in range(1, 270, 30))


def test_another_name_is_printed_beside_a_listed_one(tmp_path):
    files = put_same(tmp_path, 11, HUGE)
    (tmp_path / "many" / "other.py").write_text("def other():\n    pass\n")
    done = readdef("same,other", "many", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == too_many(11) + listing(files) + block("many/other.py", "def other():\n    pass\n", 1, 2)


@pytest.mark.parametrize("names", ["outer,same", "same,outer"])
def test_a_block_that_is_listed_for_one_name_and_printed_for_another_is_printed(tmp_path, names):
    put_same(tmp_path, 10, HUGE)
    source = "function outer() { function same() {\n" + "  x;\n" * 249 + "}}\n"
    (tmp_path / "many" / "z.js").write_text(source)
    done = readdef(names, "many", cwd=tmp_path)
    assert done.stdout.startswith(too_many(11))
    assert done.stdout.count("== ") == 11
    assert done.stdout.endswith(block("many/z.js", source, 1, 251))


@needs_scripts
def test_the_listing_does_not_read_the_files(tmp_path):
    def match(n):
        name = {"text": "plain", "range": {"start": {"line": 1, "column": 4}}}
        where = {"start": {"line": 0}, "end": {"line": 250, "column": 1}}
        return {"ruleId": "python", "file": "gone%02d.py" % n, "range": where, "metaVariables": {"single": {"N": name}}}

    stand_in(tmp_path, "print(%r)\n" % json.dumps([match(n) for n in range(11)]))
    (tmp_path / "empty").mkdir()  # not the folder of the stand-ins: they are `#!` scripts with the word
    done = readdef("plain", cwd=tmp_path / "empty", path=walking_rg(tmp_path))
    listed = "".join("== gone%02d.py:1-251\n" % n for n in range(11))
    assert (done.returncode, done.stdout) == (0, too_many(11).replace("same:", "plain:") + listed)


@pytest.mark.skipif(sys.platform == "win32", reason="no SIGPIPE")
def test_a_closed_pipe_ends_it_without_a_traceback(tmp_path):
    (tmp_path / "big.py").write_text("def big():\n" + "    x = 1234567890\n" * 9000)
    proc = subprocess.Popen(
        [sys.executable, "-I", str(READDEF), "big", "big.py"],
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert proc.stdout is not None and proc.stderr is not None
    try:
        assert proc.stdout.readline() == b"== big.py:1-9001\n"
        proc.stdout.close()
        assert proc.stderr.read() == b""
        proc.wait(timeout=60)
    finally:
        proc.kill()
        proc.wait()
        proc.stderr.close()
