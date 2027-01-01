"""readdef: what a bad or failed call says, READDEF_RANGES, and that no call suggests another command."""

import os
import shlex
import subprocess
import sys

import pytest
from helpers import READDEF, answer, block, of_lines

PAIR = "def one():\n    pass\n\n\ndef two():\n    pass\n"


def with_env(*args, cwd, **env):
    """readdef run with extra environment variables: (exit code, stdout)."""
    done = subprocess.run(
        [sys.executable, "-I", str(READDEF), *args],
        cwd=cwd,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert done.stderr == ""
    return done.returncode, done.stdout


def test_a_name_that_is_also_a_file_prints_the_definition(tmp_path):
    (tmp_path / "notes").write_text("three\nfour\n")
    (tmp_path / "a.py").write_text("def notes():\n    pass\n")
    assert answer("notes", cwd=tmp_path) == (0, block("a.py", "def notes():\n    pass\n", 1, 2))


@pytest.mark.parametrize(
    ("asked", "command"),
    [
        ("a.py:5-6", "readdef two a.py"),
        ("a.py:5-", "readdef two a.py"),
        ("a.py:-2", "readdef two a.py"),
    ],
)
def test_ranges_refused_print_only_the_better_command(tmp_path, asked, command):
    (tmp_path / "a.py").write_text(PAIR)
    assert with_env(asked, cwd=tmp_path, READDEF_RANGES="0") == (
        2,
        f"readdef: ranges are refused (READDEF_RANGES=0); use: {command}\n",
    )
    # The better command runs and prints the definition.
    assert answer(*shlex.split(command)[1:], cwd=tmp_path) == (0, block("a.py", PAIR, 5, 6))


def test_ranges_refused_lets_lines_and_whole_files_through(tmp_path):
    (tmp_path / "a.py").write_text(PAIR)
    assert with_env("a.py:5", cwd=tmp_path, READDEF_RANGES="0") == (0, block("a.py", PAIR, 5, 6))
    assert with_env("a.py", cwd=tmp_path, READDEF_RANGES="0") == (0, block("a.py", PAIR, 1, 6))


def test_ranges_refused_a_file_without_definitions_says_read_the_file(tmp_path):
    (tmp_path / "a.log").write_text("one\ntwo\n")
    assert with_env("a.log:1-2", cwd=tmp_path, READDEF_RANGES="0") == (
        2,
        "readdef: ranges are refused (READDEF_RANGES=0); use: readdef a.log\n",
    )


def test_ranges_refused_after_file_a_b_gives_one_line(tmp_path):
    (tmp_path / "a.py").write_text(PAIR)
    assert with_env("a.py", "5", "6", cwd=tmp_path, READDEF_RANGES="0") == (
        2,
        "readdef: ranges are refused (READDEF_RANGES=0); use: readdef two a.py\n",
    )


def test_a_bad_use_line_stands_alone(tmp_path):
    (tmp_path / "a.py").write_text(PAIR)
    assert answer("a.py", "1", "2", "--bogus", cwd=tmp_path) == (
        2,
        "readdef: unknown option: --bogus; try: readdef a.py:1-2\n",
    )
    assert answer("--list", "--bogus", "a.py", cwd=tmp_path) == (
        2,
        "readdef: unknown option: --bogus; try: readdef --outline a.py\n",
    )
    code, out = answer("--list", "-e", "x", cwd=tmp_path)
    assert code == 2 and out.count("\n") == 1, out


@pytest.mark.parametrize(
    ("args", "said"),
    [
        (("--grep", "one", "--bogus"), "readdef: no such file or directory: --bogus\n"),
        (("--grep", "one", "../missing.py"), "readdef: no such file or directory: ../missing.py\n"),
        (
            ("--grep", "one", "a.py", "--bogus"),
            "readdef: no such file or directory: --bogus\n" + block("a.py", PAIR, 1, 2),
        ),
        (
            ("--grep", "one", "a.py", "missing.py"),
            "readdef: no such file or directory: missing.py\n" + block("a.py", PAIR, 1, 2),
        ),
        (("-e", "one", "../missing.py"), "readdef: no such file or directory: ../missing.py\n"),
        (("--list", "missing.py"), "readdef: no such file or directory: missing.py\n"),
        (
            ("--list", "a.py", "missing.py"),
            "readdef: no such file or directory: missing.py\n== a.py\n1-2 def one():\n5-6 def two():\n",
        ),
        (("--calls", "one", "../missing.py"), "readdef: no such file or directory: ../missing.py\n"),
        (
            ("a.py", "1", "2", "missing.py"),
            "readdef: no such file or directory: missing.py\n" + block("a.py", PAIR, 1, 2),
        ),
    ],
)
def test_the_exit_code_of_a_call_with_an_error(tmp_path, args, said):
    """The exit status is 0 when something useful was printed beside the error."""
    (tmp_path / "a.py").write_text(PAIR)
    assert answer(*args, cwd=tmp_path) == (0 if "def " in said else 2, said)


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs a file that cannot be read")
def test_a_named_file_that_cannot_be_read_is_said(tmp_path):
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    (tmp_path / "locked.py").write_text("def other():\n    pass\n")
    (tmp_path / "locked.py").chmod(0)
    code, out = answer("-e", "plain", "a.py", "locked.py", cwd=tmp_path)
    assert code == 0
    assert out.startswith("readdef: not searched: locked.py:")
    assert block("a.py", "def plain():\n    pass\n", 1, 2) in out


@pytest.mark.parametrize(
    "args",
    [
        pytest.param(("parse_argz", "a.py"), id="misspelled-name"),
        pytest.param(("a.log", "c.py"), id="file-beside-places"),
        pytest.param(("-e", "parse_args", "a.py"), id="bare-defined-name"),
        pytest.param(("a.py:2-3",), id="range-cutting-a-definition"),
        pytest.param(("a.py:1-2",), id="range-equal-to-a-definition"),
        pytest.param(("long.py",), id="large-file"),
        pytest.param(("a.py", "1", "2"), id="file-a-b"),
        pytest.param(("--list", "a.py"), id="alias"),
    ],
)
def test_no_line_suggests_another_command(tmp_path, args):
    (tmp_path / "a.py").write_text("def parse_args():\n    pass\n\n\ndef two():\n    pass\n")
    (tmp_path / "a.log").write_text("one\n")
    (tmp_path / "c.py").write_text("x = 1\n")
    (tmp_path / "long.py").write_text(of_lines("long", 400))
    out = answer(*args, cwd=tmp_path)[1]
    assert not [line for line in out.splitlines() if line.startswith("tip:")], out
