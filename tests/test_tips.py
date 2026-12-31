"""readdef: the tips — one line with a better command — and the READDEF_HINTS and READDEF_RANGES switches."""

import os
import shlex
import shutil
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


def run_tip(out, cwd):
    """The suggested command of the one tip in `out`, run: its exit code and output."""
    lines = [line for line in out.splitlines() if line.startswith("tip: ")]
    assert len(lines) == 1, out
    argv = shlex.split(lines[0][len("tip: ") :])
    assert argv[0] == "readdef"
    return answer(*argv[1:], cwd=cwd)


# A definition over 2,000 characters is not printed beside the miss, so the tip is what takes the caller there.
LONG = "    # " + "x" * 2_000 + "\n"
BIG = f"def parse_args():\n{LONG}    pass\n"


def test_a_misspelled_name_gets_the_full_command_and_it_runs(tmp_path):
    (tmp_path / "a.py").write_text(BIG)
    code, out = answer("parse_argz", "a.py", cwd=tmp_path)
    assert code == 1
    assert out == "readdef: not found: parse_argz; near: parse_args a.py:1\ntip: readdef parse_args a.py\n"
    assert run_tip(out, tmp_path) == (0, block("a.py", BIG, 1, 3))


def test_a_name_that_is_also_a_file_gets_the_file_command_and_it_runs(tmp_path):
    (tmp_path / "notes").write_text("three\nfour\n")
    (tmp_path / "a.py").write_text("def notes():\n    pass\n")
    code, out = answer("notes", cwd=tmp_path)
    assert (code, out) == (0, block("a.py", "def notes():\n    pass\n", 1, 2) + "tip: readdef ./notes\n")
    assert run_tip(out, tmp_path) == (0, block("./notes", "three\nfour\n", 1, 2))


def test_a_file_printed_while_places_were_given_gets_the_e_command_and_it_runs(tmp_path):
    (tmp_path / "a.log").write_text("one\ntwo\n")
    (tmp_path / "b.py").write_text("def other():\n    pass\n")
    code, out = answer("a.log", "b.py", cwd=tmp_path)
    assert (code, out) == (0, block("a.log", "one\ntwo\n", 1, 2) + "tip: readdef -e 'a\\.log' b.py\n")
    assert run_tip(out, tmp_path)[0] == 1  # the text a.log occurs nowhere in b.py: no hit, exit 1


def test_e_with_a_bare_defined_name_gets_the_name_command_and_it_runs(tmp_path):
    (tmp_path / "a.py").write_text("def helper():\n    return 1\n")
    code, out = answer("-e", "helper", "a.py", cwd=tmp_path)
    assert (code, out) == (0, block("a.py", "def helper():\n    return 1\n", 1, 2) + "tip: readdef helper a.py\n")
    assert run_tip(out, tmp_path) == (0, block("a.py", "def helper():\n    return 1\n", 1, 2))


def test_e_with_a_name_that_is_also_called_gets_no_tip(tmp_path):
    (tmp_path / "a.py").write_text("def helper():\n    return 1\n\n\ndef two():\n    return helper()\n")
    code, out = answer("-e", "helper", "a.py", cwd=tmp_path)
    assert code == 0 and "tip:" not in out  # the call site would be left out: not clearly better


def test_a_range_cutting_a_definition_gets_its_command_and_it_runs(tmp_path):
    source = "def one():\n    a\n    b\n    c\n"
    (tmp_path / "a.py").write_text(source)
    code, out = answer("a.py:2-3", cwd=tmp_path)
    assert (code, out) == (
        0,
        block("a.py", source, 2, 3) + "readdef: one runs from 1 to 4\ntip: readdef one a.py\n",
    )
    assert run_tip(out, tmp_path) == (0, block("a.py", source, 1, 4))


def test_a_range_cutting_a_method_gets_the_qualified_name_and_it_runs(tmp_path):
    source = (
        "class Foo:\n    def load(self):\n        x\n        y\n\n"
        "class Bar:\n    def load(self):\n        p\n        q\n"
    )
    (tmp_path / "a.py").write_text(source)
    code, out = answer("a.py:3-4", cwd=tmp_path)
    assert (code, out) == (
        0,
        block("a.py", source, 3, 4) + "readdef: load runs from 2 to 4\ntip: readdef Foo.load a.py\n",
    )
    # The suggested command prints exactly that method, not the other class's.
    assert run_tip(out, tmp_path) == (0, block("a.py", source, 2, 4))


def test_a_range_cutting_one_of_two_same_named_definitions_falls_back_to_the_line(tmp_path):
    source = "def load():\n    a\n    b\n\ndef load():\n    c\n    d\n\nx = 1\n"
    (tmp_path / "a.py").write_text(source)
    code, out = answer("a.py:2-3", cwd=tmp_path)
    assert (code, out) == (
        0,
        block("a.py", source, 2, 3) + "readdef: load runs from 1 to 3\ntip: readdef a.py:1\n",
    )
    # No name form prints it alone (both are called load, at the top level), so the line is offered.
    assert run_tip(out, tmp_path) == (0, block("a.py", source, 1, 3))


def test_a_large_code_file_printed_whole_gets_the_outline_command_and_it_runs(tmp_path):
    source = "def f():\n" + "    pass\n" * 300
    (tmp_path / "a.py").write_text(source)
    code, out = answer("a.py", cwd=tmp_path)
    assert code == 0 and out.endswith("tip: readdef --outline a.py\n")
    assert run_tip(out, tmp_path) == (0, "== a.py\n1-301 def f():\n")


def test_a_range_equal_to_one_definition_gets_the_name_command_and_it_runs(tmp_path):
    source = PAIR + "\n\ndef three():\n    pass\n"
    (tmp_path / "a.py").write_text(source)
    code, out = answer("a.py:5-6", cwd=tmp_path)
    assert (code, out) == (0, block("a.py", source, 5, 6) + "tip: readdef two a.py\n")
    assert run_tip(out, tmp_path) == (0, block("a.py", source, 5, 6))


def test_file_a_b_gets_the_canonical_command_and_it_runs(tmp_path):
    (tmp_path / "a.py").write_text(PAIR)
    code, out = answer("a.py", "1", "2", cwd=tmp_path)
    assert (code, out) == (0, block("a.py", PAIR, 1, 2) + "tip: readdef a.py:1-2\n")
    assert run_tip(out, tmp_path)[0] == 0


def test_an_alias_gets_the_canonical_command_and_it_runs(tmp_path):
    (tmp_path / "a.py").write_text(PAIR)
    code, out = answer("--list", "a.py", cwd=tmp_path)
    assert (code, out) == (0, "== a.py\n1-2 def one():\n5-6 def two():\ntip: readdef --outline a.py\n")
    assert run_tip(out, tmp_path) == (0, "== a.py\n1-2 def one():\n5-6 def two():\n")


def test_readdef_hints_0_turns_the_tips_off(tmp_path):
    (tmp_path / "a.py").write_text(BIG)
    assert with_env("parse_argz", "a.py", cwd=tmp_path, READDEF_HINTS="0") == (
        1,
        "readdef: not found: parse_argz; near: parse_args a.py:1\n",
    )


def test_at_most_one_tip_and_the_exit_code_is_unchanged(tmp_path):
    (tmp_path / "b.py").write_text("def notes():\n    pass\n")
    # Several triggers at once: a quiet spelling (7) and a bare defined name (4); the better one wins.
    code, out = answer("--grep", "notes", "b.py", cwd=tmp_path)
    assert code == 0
    assert out.count("tip: ") == 1
    # The same call with the tips off exits the same and prints everything but the tip.
    code_off, out_off = with_env("--grep", "notes", "b.py", cwd=tmp_path, READDEF_HINTS="0")
    tip_line = next(line for line in out.splitlines(keepends=True) if line.startswith("tip: "))
    assert (code_off, out_off) == (code, out.replace(tip_line, ""))


def test_the_tip_command_is_shell_quoted(tmp_path):
    windows = sys.platform == "win32"
    name = "a b';$HOME;x.py" if windows else "a b';$HOME;x\n.py"  # no newline in a file name there
    (tmp_path / name).write_text(PAIR)
    code, out = answer("--list", name, cwd=tmp_path)
    assert code == 0 and out.count("tip: ") == 1
    line = next(line for line in out.splitlines() if line.startswith("tip: "))
    expected = f"== {name}\n1-2 def one():\n5-6 def two():\n"
    if windows:  # bash may be the WSL launcher there, and the shim below is a script: split the words as a shell does
        assert answer(*shlex.split(line[len("tip: ") :])[1:], cwd=tmp_path) == (0, expected)
        return
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("needs bash to run the suggested command")
    # Run the suggested command through a real shell: it must be one safe command whatever the file name holds.
    shim = tmp_path / "bin"
    shim.mkdir()
    tool = shim / "readdef"
    tool.write_text('#!/bin/sh\nexec %s -I %s "$@"\n' % (sys.executable, shlex.quote(str(READDEF))))
    tool.chmod(0o755)
    done = subprocess.run(
        [bash, "-c", line[len("tip: ") :]],
        cwd=tmp_path,
        env={**os.environ, "PATH": "%s%s%s" % (shim, os.pathsep, os.environ["PATH"])},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout == expected


def test_a_tip_command_with_a_leading_dash_file_name(tmp_path):
    (tmp_path / "-x.py").write_text(PAIR)
    code, out = answer("--list", "./-x.py", cwd=tmp_path)
    assert code == 0
    line = next(line for line in out.splitlines() if line.startswith("tip: "))
    argv = shlex.split(line[len("tip: ") :])
    assert answer(*argv[1:], cwd=tmp_path)[0] == 0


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


def test_ranges_refused_after_file_a_b_prints_no_tip(tmp_path):
    (tmp_path / "a.py").write_text(PAIR)
    # FILE A B fires a tip of its own; the refusal line must stand alone, with no second command.
    assert with_env("a.py", "5", "6", cwd=tmp_path, READDEF_RANGES="0") == (
        2,
        "readdef: ranges are refused (READDEF_RANGES=0); use: readdef two a.py\n",
    )


def test_no_tip_follows_a_bad_use_line(tmp_path):
    (tmp_path / "a.py").write_text(PAIR)
    # A quiet spelling or FILE A B fires a tip before the bad use is seen; the error line must stand alone.
    assert answer("a.py", "1", "2", "--bogus", cwd=tmp_path) == (
        2,
        "readdef: unknown option: --bogus; try: readdef a.py:1-2\n",
    )
    assert answer("--list", "--bogus", "a.py", cwd=tmp_path) == (
        2,
        "readdef: unknown option: --bogus; try: readdef --outline a.py\n",
    )
    code, out = answer("--list", "-e", "x", cwd=tmp_path)
    assert code == 2 and "tip:" not in out


@pytest.mark.parametrize(
    ("args", "said"),
    [
        # The reported bug: an alias tip echoed the unknown option, and the call failed on it.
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
        # A FILE A B tip, noted before the missing path was seen.
        (
            ("a.py", "1", "2", "missing.py"),
            "readdef: no such file or directory: missing.py\n" + block("a.py", PAIR, 1, 2),
        ),
    ],
)
def test_no_tip_follows_a_failed_call(tmp_path, args, said):
    """A tip is noted before the call ends, so a call with an error prints none, in every mode: next to a line
    that says what went wrong, a second command would only confuse. The exit status is 0 when something useful
    was printed beside the error."""
    (tmp_path / "a.py").write_text(PAIR)
    assert answer(*args, cwd=tmp_path) == (0 if "def " in said else 2, said)


def test_no_tip_names_a_file_that_cannot_be_read_whole(tmp_path):
    """A name that is also a file gets the ./NAME tip only when reading that file whole would succeed,
    or the tip suggests a command that fails."""
    (tmp_path / "b.py").write_text("def binfile():\n    pass\n")
    (tmp_path / "binfile").write_bytes(b"one\x00two\n")
    assert answer("binfile", cwd=tmp_path) == (0, block("b.py", "def binfile():\n    pass\n", 1, 2))


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs a file that cannot be read")
def test_no_tip_names_a_file_that_cannot_be_read(tmp_path):
    (tmp_path / "c.py").write_text("def secret():\n    pass\n")
    (tmp_path / "secret").write_text("three\n")
    (tmp_path / "secret").chmod(0)
    # It may be a script with a `#!` line, so it is said not to be searched.
    said = "readdef: not searched: secret (permissionDenied)\n"
    assert answer("secret", cwd=tmp_path) == (0, said + block("c.py", "def secret():\n    pass\n", 1, 2))


def test_a_range_equal_to_one_of_two_same_named_definitions_gets_the_line(tmp_path):
    """The tip of a range that is exactly one definition must print that one definition, not every
    definition of its name."""
    source = "def load():\n    a\n    b\n\ndef load():\n    c\n    d\n\nx = 1\n"
    (tmp_path / "dup.py").write_text(source)
    code, out = answer("dup.py:5-7", cwd=tmp_path)
    assert (code, out) == (0, block("dup.py", source, 5, 7) + "tip: readdef dup.py:5\n")
    # No name form prints the second load alone (both are called load, at the top level), so the line is offered.
    assert run_tip(out, tmp_path) == (0, block("dup.py", source, 5, 7))


def test_a_range_equal_to_one_of_two_same_named_methods_gets_the_qualified_name(tmp_path):
    source = "class Foo:\n    def load(self):\n        x\n\nclass Bar:\n    def load(self):\n        y\n"
    (tmp_path / "m.py").write_text(source)
    code, out = answer("m.py:2-3", cwd=tmp_path)
    assert (code, out) == (0, block("m.py", source, 2, 3) + "tip: readdef Foo.load m.py\n")
    # The suggested command prints exactly that method, not the other class's.
    assert run_tip(out, tmp_path) == (0, block("m.py", source, 2, 3))


def test_e_with_a_bare_name_printed_twice_gets_a_name_command_that_prints_both(tmp_path):
    """Checked for the same cause as the range tips: tip 4 fires only when every hit is in a block of that
    name, so the name command prints what -e printed, also with two same-named methods."""
    source = "class Foo:\n    def load(self):\n        x\n\nclass Bar:\n    def load(self):\n        y\n"
    (tmp_path / "m.py").write_text(source)
    both = block("m.py", source, 2, 3) + block("m.py", source, 6, 7)
    code, out = answer("-e", "load", "m.py", cwd=tmp_path)
    assert (code, out) == (0, both + "tip: readdef load m.py\n")
    assert run_tip(out, tmp_path) == (0, both)


def test_a_misspelled_name_gets_the_corrected_command_even_when_the_name_is_ambiguous(tmp_path):
    """Checked for the same cause: tip 1 offers the command with the right spelling, and that it prints
    every definition of the name is what a name lookup does — the command the user meant to type."""
    source = "def load():\n    a\n\ndef load():\n    b\n"
    (tmp_path / "dup.py").write_text(source)
    code, out = answer("loadd", "dup.py", cwd=tmp_path)
    assert (code, out) == (1, "readdef: not found: loadd; near: load dup.py:1\ntip: readdef load dup.py\n")
    assert run_tip(out, tmp_path) == (0, block("dup.py", source, 1, 2) + block("dup.py", source, 4, 5))


@pytest.mark.parametrize(
    ("name", "data"),
    [
        pytest.param("small.log", b"zero\n", id="unsupported-type"),
        pytest.param("huge.py", b"def other():\n" + b"a = 1234567890\n" * 210_000, id="too-large"),
        pytest.param("latin.py", b"def other():\n    pass\ns = '\xe9'\n", id="invalid-utf-8"),
    ],
)
def test_e_with_a_bare_name_and_a_file_a_name_lookup_cannot_search_gets_a_command_that_runs(tmp_path, name, data):
    """The reported bug: `-e plain a.py small.log` tipped `readdef plain a.py small.log`, and a name lookup
    exits 2 on a file it cannot search. The tip now names only the files the blocks came from, which this
    call just searched, so the suggested command runs. The kind files never hold the word `plain`: a hit in
    a file ast-grep did not search is no block, and no tip fires at all."""
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    (tmp_path / name).write_bytes(data)
    code, out = answer("-e", "plain", "a.py", name, cwd=tmp_path)
    assert (code, out) == (0, block("a.py", "def plain():\n    pass\n", 1, 2) + "tip: readdef plain a.py\n")
    assert run_tip(out, tmp_path) == (0, block("a.py", "def plain():\n    pass\n", 1, 2))


def test_e_with_a_bare_name_in_a_folder_mix_gets_a_command_that_runs(tmp_path):
    """A folder may hold files a name lookup cannot search; the tip names the files the blocks came from."""
    (tmp_path / "dir").mkdir()
    (tmp_path / "dir" / "a.py").write_text("def plain():\n    pass\n")
    (tmp_path / "dir" / "small.log").write_text("zero\n")
    (tmp_path / "dir" / "bin.py").write_bytes(b"def other():\n    pass\n\x00\n")
    (tmp_path / "dir" / "latin.py").write_bytes(b"def other():\n    pass\ns = '\xe9'\n")
    code, out = answer("-e", "plain", "dir", cwd=tmp_path)
    assert (code, out) == (
        0,
        block("dir/a.py", "def plain():\n    pass\n", 1, 2) + "tip: readdef plain dir/a.py\n",
    )
    assert run_tip(out, tmp_path) == (0, block("dir/a.py", "def plain():\n    pass\n", 1, 2))


def test_e_with_a_bare_name_and_binary_files_gets_a_command_that_runs(tmp_path):
    """A named binary file is searched all the same and ast-grep reads it by name too, so a block in it
    stays in the tip's command; a binary file without a hit is left out."""
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    (tmp_path / "binplain.py").write_bytes(b"def plain():\n    pass\n\x00\n")
    (tmp_path / "bin.py").write_bytes(b"def other():\n    pass\n\x00\n")
    both = block("a.py", "def plain():\n    pass\n", 1, 2) + block("binplain.py", "def plain():\n    pass\n", 1, 2)
    code, out = answer("-e", "plain", "a.py", "binplain.py", "bin.py", cwd=tmp_path)
    assert (code, out) == (0, both + "tip: readdef plain a.py binplain.py\n")
    assert run_tip(out, tmp_path) == (0, both)


def test_the_grep_alias_with_a_bare_name_and_an_unsearchable_file_gets_a_command_that_runs(tmp_path):
    """The alias carries the paths over the same way: the tip must not name a file a name lookup cannot
    search."""
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    (tmp_path / "small.log").write_text("zero\n")
    code, out = answer("--grep", "plain", "a.py", "small.log", cwd=tmp_path)
    assert (code, out) == (0, block("a.py", "def plain():\n    pass\n", 1, 2) + "tip: readdef plain a.py\n")
    assert run_tip(out, tmp_path) == (0, block("a.py", "def plain():\n    pass\n", 1, 2))


@pytest.mark.parametrize(
    ("name", "data", "why"),
    [
        pytest.param("huge.py", b"def other():\n" + b"a = 1234567890\n" * 210_000, "fileTooLarge", id="too-large"),
        pytest.param(
            "latin.py", b"def other():\n" + b"    pass\n" * 300 + b"s = '\xe9'\n", "invalidUtf8", id="invalid-utf-8"
        ),
    ],
)
def test_no_outline_tip_for_a_large_file_the_definition_search_did_not_read(tmp_path, name, data, why):
    """A large file printed whole gets the `--outline` tip only when ast-grep searched it: `--outline` fails
    (exit 2) on a file it did not, so no tip may suggest that command."""
    (tmp_path / name).write_bytes(data)
    code, out = answer(name, cwd=tmp_path)
    assert code == 0
    assert out.startswith(f"readdef: not searched for definitions: {name} ({why})\n")
    assert "tip:" not in out


@pytest.mark.skipif(sys.platform != "linux", reason="needs a file name that is not UTF-8")
def test_no_outline_tip_for_a_file_whose_name_is_not_utf8(tmp_path):
    """ast-grep panics on a name that is not UTF-8, so `--outline` fails on the file: no tip may suggest
    it."""
    name = os.fsdecode(b"bad\xff.py")
    (tmp_path / name).write_text("def other():\n" + "    pass\n" * 300)
    code, out = answer(name, cwd=tmp_path)
    assert code == 0
    assert out.startswith("readdef: not searched for definitions: bad\ufffd.py (file name is not UTF-8)\n")
    assert "tip:" not in out


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs a file that cannot be read")
def test_no_tip_when_the_call_cannot_read_a_named_file(tmp_path):
    """An unreadable named file is an error of the call, so no tip follows it, in every mode."""
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    (tmp_path / "locked.py").write_text("def other():\n    pass\n")
    (tmp_path / "locked.py").chmod(0)
    code, out = answer("-e", "plain", "a.py", "locked.py", cwd=tmp_path)
    assert code == 0
    assert "tip:" not in out
    assert out.startswith("readdef: not searched: locked.py:")
    assert block("a.py", "def plain():\n    pass\n", 1, 2) in out


@pytest.mark.parametrize(
    "args",
    [
        pytest.param(("a.py", "900", "950"), id="file-a-b"),
        pytest.param(("--grep", "nosuchthing", "a.py"), id="grep"),
        pytest.param(("--around", "7", "a.py"), id="around"),
        pytest.param(("--calls", "nosuchthing", "a.py"), id="calls"),
        pytest.param(("--list", "data.py"), id="list"),
        pytest.param(("--head", "2", "empty.py"), id="head"),
    ],
)
def test_a_quiet_spelling_that_finds_nothing_gets_no_tip(tmp_path, args):
    """The command it means would miss the same way."""
    (tmp_path / "a.py").write_text(PAIR)
    (tmp_path / "data.py").write_text("for y in [1]:\n    print(y)\n")  # no definition and no module variable
    (tmp_path / "empty.py").write_text("")
    code, out = answer(*args, cwd=tmp_path)
    assert code == 1, out
    assert "tip:" not in out


def test_no_outline_tip_for_a_large_file_without_definitions(tmp_path):
    (tmp_path / "data.py").write_text("print(1)\n" * 302)
    code, out = answer("data.py", cwd=tmp_path)
    assert code == 0 and "tip:" not in out


def test_no_tip_names_an_empty_file(tmp_path):
    (tmp_path / "a.py").write_text("def notes():\n    pass\n")
    (tmp_path / "notes").write_text("")
    assert answer("notes", cwd=tmp_path) == (0, block("a.py", "def notes():\n    pass\n", 1, 2))


NAMED = f"{BIG}\n\ndef load_config():\n{LONG}    pass\n"


@pytest.mark.parametrize(
    ("args", "command"),
    [
        pytest.param(("parse_argz", "a.py:2"), "readdef parse_args a.py:2", id="line"),
        pytest.param(("parse_argz", "# Setup", "."), "readdef parse_args '# Setup' .", id="heading"),
        pytest.param(("parse_argz", "load_confg", "a.py"), "readdef parse_args load_config a.py", id="two-names"),
        pytest.param(("parse_argz,load_config", "a.py"), "readdef parse_args,load_config a.py", id="list"),
        pytest.param(("parse_argz", "a.py", "1", "2"), "readdef parse_args a.py 1 2", id="file-a-b"),
    ],
)
def test_the_misspelled_name_tip_keeps_the_whole_command(tmp_path, args, command):
    (tmp_path / "a.py").write_text(NAMED)
    (tmp_path / "r.md").write_text("# Setup\n\ntext\n")
    code, out = answer(*args, cwd=tmp_path)
    assert code == (0 if "\n== " in out else 1), out  # 0 when a definition was printed beside the miss
    assert f"tip: {command}\n" in out
    assert run_tip(out, tmp_path)[0] == 0


@pytest.mark.parametrize(
    "args",
    [
        pytest.param(("parse_argz", "zzqqx", "a.py"), id="another-name-missing"),
        pytest.param(("parse_argz", "a.py:900"), id="line-past-the-end"),
        pytest.param(("parse_argz", "# Nope", "."), id="heading-missing"),
        pytest.param(("Foo.parse_argx", "m.py"), id="suggestion-in-another-class"),
    ],
)
def test_no_misspelled_name_tip_when_the_corrected_command_would_miss(tmp_path, args):
    (tmp_path / "a.py").write_text(NAMED)
    (tmp_path / "r.md").write_text("# Setup\n\ntext\n")
    (tmp_path / "m.py").write_text(
        "class Foo:\n    def other(self):\n        pass\n\nclass Bar:\n    def parse_argz(self):\n        pass\n"
    )
    code, out = answer(*args, cwd=tmp_path)
    # A definition from outside the given paths was not asked for, so it does not make the call a success.
    asked = [line for line in out.splitlines() if line.startswith("== ") and "outside the given paths" not in line]
    assert code == (0 if asked else 1), out
    assert "tip:" not in out


def test_a_misspelled_method_gets_the_corrected_command_of_its_class(tmp_path):
    source = f"class Foo:\n    def parse_args(self):\n    {LONG}        pass\n"
    (tmp_path / "m.py").write_text(source)
    code, out = answer("Foo.parse_argz", "m.py", cwd=tmp_path)
    assert code == 1
    assert "tip: readdef Foo.parse_args m.py\n" in out
    assert run_tip(out, tmp_path) == (0, block("m.py", source, 2, 4))


def test_a_range_cutting_a_definition_of_60_lines_still_gets_its_command(tmp_path):
    source = of_lines("one", 60)
    (tmp_path / "a.py").write_text(source)
    code, out = answer("a.py:2-3", cwd=tmp_path)
    assert (code, out) == (
        0,
        block("a.py", source, 2, 3) + "readdef: one runs from 1 to 60\ntip: readdef one a.py\n",
    )


def test_a_range_cutting_a_definition_of_61_lines_gets_no_command(tmp_path):
    source = of_lines("one", 61)
    (tmp_path / "a.py").write_text(source)
    code, out = answer("a.py:2-3", cwd=tmp_path)
    assert (code, out) == (0, block("a.py", source, 2, 3) + "readdef: one runs from 1 to 61\n")
