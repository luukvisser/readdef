"""readdef: bad use and failing programs."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import (
    DEFINITION,
    SOURCES,
    USAGE,
    answer,
    block,
    needs_scripts,
    patched,
    readdef,
    repository,
    stand_in,
    walking_rg,
)


@pytest.mark.parametrize(
    ("name", "hint"),
    [("missing", ""), ("plai", "; near: plain"), ("lain", "; near: plain"), ("PLAIN", "; near: plain")],
)
def test_a_name_that_is_not_there_exits_1_with_one_line(tmp_path, name, hint):
    (tmp_path / "a.py").write_text(SOURCES["a.py"][0])
    done = readdef(name, "a.py", cwd=tmp_path)
    line = "readdef: not found: %s%s%s\n" % (name, hint, " a.py:1" if hint else "")
    if hint:  # the only definition near the name is printed with the miss
        line += block("a.py", SOURCES["a.py"][0], 1, 2).replace("\n", f" (not found: {name}; showing plain)\n", 1)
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
    done = readdef("plain", "no-such/", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (2, "readdef: no such file or directory: no-such/\n", "")


def test_a_missing_path_names_the_files_with_its_base_name(tmp_path):
    source = "def plain():\n    return 1\n"
    (tmp_path / "sub").mkdir()
    for file in ("a.py", "sub/a.py"):
        (tmp_path / file).write_text(source)
    said = "readdef: no such file or directory: nope/a.py; same name: a.py, sub/a.py\n"
    # Every form that reports a missing path gets it, from the one place.
    assert answer("plain", "nope/a.py", "a.py", cwd=tmp_path) == (0, said + block("a.py", source, 1, 2))
    assert answer("nope/a.py:1", cwd=tmp_path) == (2, said)
    assert answer("-e", "plain", "nope/a.py", cwd=tmp_path) == (2, said)
    assert answer("--outline", "nope/a.py", cwd=tmp_path) == (2, said)
    assert answer("--callers", "plain", "nope/a.py", cwd=tmp_path) == (2, said)
    # A path whose base name no file has gets the plain line.
    assert answer("plain", "nope/zz.py", "a.py", cwd=tmp_path) == (
        0,
        "readdef: no such file or directory: nope/zz.py\n" + block("a.py", source, 1, 2),
    )


def test_a_missing_path_names_at_most_three_files_and_counts_the_rest(tmp_path):
    for folder in ("", "d1", "d2", "d3", "d4"):
        (tmp_path / folder).mkdir(exist_ok=True)
        (tmp_path / folder / "b.py").write_text("def plain():\n    return 1\n")
    assert answer("plain", "nope/b.py", cwd=tmp_path) == (
        2,
        "readdef: no such file or directory: nope/b.py; same name: b.py, d1/b.py, d2/b.py (2 more)\n",
    )


def test_a_missing_path_searches_the_repository_but_never_the_home_folder(tmp_path, monkeypatch):
    repository(tmp_path, monkeypatch, {"home/sub/a.py": DEFINITION.decode()})
    # In the repository, a file outside the working folder but inside the repository is named.
    assert answer("plain", "nope/o.py", cwd=tmp_path / "repo" / "sub") == (
        2,
        "readdef: no such file or directory: nope/o.py; same name: ../other/o.py\n",
    )
    # In the home folder no search runs at all, so there is no suggestion.
    assert answer("plain", "nope/a.py", cwd=tmp_path / "home") == (
        2,
        "readdef: no such file or directory: nope/a.py\n",
    )


def test_a_missing_path_never_searches_an_area_that_holds_the_home_folder(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "sub").mkdir(parents=True)
    (home / "sub" / "a.py").write_bytes(DEFINITION)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    # The working folder holds the home folder: no walk runs, so a.py under it is not suggested.
    assert answer("plain", "nope/a.py", cwd=tmp_path) == (2, "readdef: no such file or directory: nope/a.py\n")
    # With a repository root above the home folder that root is the area; it still holds home, so still no walk.
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (home / "proj").mkdir()
    assert answer("plain", "nope/a.py", cwd=home / "proj") == (2, "readdef: no such file or directory: nope/a.py\n")


def test_a_missing_path_suggestion_keeps_the_ignore_rules(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text("/local.py\n")
    (tmp_path / "local.py").write_bytes(DEFINITION)  # gitignored
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "local.py").write_bytes(DEFINITION)
    # The gitignored file is not named; a positive --glob or --no-ignore would override the ignore rules.
    assert answer("plain", "nope/local.py", cwd=tmp_path) == (
        2,
        "readdef: no such file or directory: nope/local.py; same name: sub/local.py\n",
    )


def test_a_missing_path_suggestion_never_follows_a_link_out_of_the_area(tmp_path):
    (tmp_path / "area").mkdir()
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "hidden.py").write_bytes(DEFINITION)
    (tmp_path / "area" / "link").symlink_to(tmp_path / "outside", target_is_directory=True)
    # --follow would read through the link and name link/hidden.py; a folder search does not follow it.
    assert answer("plain", "nope/hidden.py", cwd=tmp_path / "area") == (
        2,
        "readdef: no such file or directory: nope/hidden.py\n",
    )


@needs_scripts
def test_a_missing_path_never_walks_from_the_filesystem_root(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    (tmp_path / "rootmark.py").write_bytes(DEFINITION)
    # cwd is the root: the guard refuses before any walk. Without it the walk would find rootmark.py and suggest it.
    # The `rg` on PATH refuses to list files from the root and logs the attempt, so that even a broken guard cannot
    # walk all of / in this test: the log must stay empty.
    log = tmp_path / "walked"
    real = shutil.which("rg")
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "rg").write_text(
        "#!%s\nimport os, sys\nif '--files' in sys.argv and os.getcwd() == '/':\n"
        "    open(%r, 'a').write('walked root\\n')\n    sys.exit(2)\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (sys.executable, str(log), real, real)
    )
    (tools / "rg").chmod(0o755)
    done = readdef("plain", "nope/rootmark.py", cwd=Path("/"), path=tools)
    assert (done.returncode, done.stdout) == (2, "readdef: no such file or directory: nope/rootmark.py\n")
    assert not log.exists()  # the guard refused before rg was asked to list the root


@pytest.mark.skipif(sys.platform == "win32", reason="Windows starts the ast-grep beside python.exe whatever PATH says")
def test_without_ast_grep_one_line_and_exit_2(tmp_path):
    done = readdef("plain", cwd=tmp_path, path=walking_rg(tmp_path))
    assert (done.returncode, done.stderr) == (2, "")
    assert done.stdout.startswith("readdef: cannot run ast-grep (is it installed and on PATH?): ")
    assert done.stdout.count("\n") == 1


@needs_scripts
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
    assert (done.returncode, done.stdout, done.stderr) == (0, expected, "")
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
@needs_scripts
def test_a_failing_ast_grep_exits_2_with_its_message(tmp_path, script, message):
    stand_in(tmp_path, script)
    done = readdef("plain", cwd=tmp_path, path=walking_rg(tmp_path))
    assert (done.returncode, done.stdout, done.stderr) == (2, message, "")


@needs_scripts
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
