"""The search outside the given paths after a name that is not found says when it was skipped or stopped."""

import os
import shutil
import sys

import pytest
from helpers import READDEF, WANTED, Client, answer, install, needs_scripts, patched, repository_of
from test_narrow import FORMS, USES

MISS = "readdef: not found: wanted\n"
LINE = "readdef: not searched outside the paths: %s\n"
LARGE = LINE % "a file holding it is too large"
MANY = LINE % "too many files hold it; give one of these folders as a path: ./other"
PADDING = "#" * 500_000 + "\n"
TOO_LARGE = WANTED + PADDING + PADDING


@pytest.mark.parametrize(
    ("files", "why"),
    [
        ({"other/b.py": TOO_LARGE}, LARGE),
        ({"other/b.py": WANTED + PADDING, "other/c.py": WANTED + PADDING}, MANY),
        ({"other/b.js": "wanted()\n" + PADDING, "other/c.js": "wanted()\n" + PADDING}, MANY),
        ({"other/b.py": USES + "#" * 900_000}, ""),  # large, but it cannot define the name
        ({"other/data.csv": "wanted\n" + PADDING + PADDING}, ""),  # no code
        ({"other/b.py": "wanted()\n"}, ""),  # the search completed
    ],
)
def test_a_miss_says_why_the_rest_was_not_searched(tmp_path, files, why):
    repository_of(tmp_path, {"sub/a.py": "", **files})
    assert answer("wanted", "sub", cwd=tmp_path) == (1, MISS + why)


def test_files_that_cannot_define_the_name_do_not_count(tmp_path):
    uses = USES + PADDING
    repository_of(tmp_path, {"sub/a.py": "", "other/b.py": WANTED, "other/c.py": uses, "other/d.py": uses})
    said = "readdef: not found: wanted; defined at other/b.py:1 (outside the given paths)\n"
    said += "== other/b.py:1-2 (not found: wanted; showing wanted, outside the given paths)\n"
    said += "1:def wanted():\n2:    pass\n"
    assert answer("wanted", "sub", cwd=tmp_path) == (1, said)


@pytest.mark.parametrize("source", FORMS.values(), ids=FORMS)
def test_every_form_of_a_definition_is_found_outside(tmp_path, source):
    repository_of(tmp_path, {"sub/a.py": "", "other/uses.py": USES})
    (tmp_path / "other" / "b.py").write_text(source, encoding="utf-8")
    code, out = answer("wanted", "sub", cwd=tmp_path)
    assert code == 1 and "defined at other/b.py:" in out, out


def test_a_place_found_beside_a_large_file_leaves_no_line(tmp_path):
    repository_of(tmp_path, {"sub/a.py": "", "other/b.py": WANTED, "other/c.py": TOO_LARGE})
    said = "readdef: not found: wanted; defined at other/b.py:1 (outside the given paths)\n"
    assert answer("wanted", "sub", cwd=tmp_path) == (1, said)


def test_paths_that_hold_the_whole_repository_leave_no_line(tmp_path):
    repository_of(tmp_path, {"sub/a.py": "wanted()\n" + TOO_LARGE.replace("def wanted", "def other")})
    code, out = answer("nosuch", ".", cwd=tmp_path)
    assert code == 1 and "outside the paths" not in out, out


@needs_scripts
def test_a_search_that_runs_out_of_time_says_so(tmp_path):
    repository_of(tmp_path, {"sub/a.py": "", "other/b.py": WANTED})
    patch = (
        "import subprocess\nrun = subprocess.run\n"
        "def slow(command, **kw):\n"
        "    if '--max-filesize' in command:\n"
        "        time.sleep(0.01)\n"
        "        raise subprocess.TimeoutExpired(command, 0)\n"
        "    return run(command, **kw)\n"
        "subprocess.run = slow\n"
        "import time\nclock = time.monotonic\ntime.monotonic = lambda: clock() * 1000"
    )
    done = patched(patch, "wanted", "sub", cwd=tmp_path)
    assert (done.returncode, done.stdout) == (1, MISS + LINE % "the search took too long")


@pytest.mark.parametrize("args", [("-e", r"wanted\b", "sub"), ("--callers", "wanted", "sub")])
def test_the_other_searches_for_a_definition_say_it_too(tmp_path, args):
    repository_of(tmp_path, {"sub/a.py": "x = 1\n", "other/b.py": TOO_LARGE})
    code, out = answer(*args, cwd=tmp_path)
    assert code == 1 and LARGE in out, out


def test_callers_say_when_calls_outside_were_not_searched(tmp_path):
    big = "wanted()\n" + PADDING + PADDING
    repository_of(tmp_path, {"sub/a.py": "def f():\n    wanted()\n", "other/b.py": big})
    code, out = answer("--callers", "wanted", "sub", cwd=tmp_path)
    assert code == 0 and "readdef: calls outside the paths not searched: a file holding it is too large\n" in out, out


@pytest.mark.skipif(sys.platform == "win32", reason="needs the installed script")
def test_the_mcp_reply_holds_the_line(tmp_path):
    assert READDEF.exists() and shutil.which("rg")
    folder = tmp_path / "project"
    folder.mkdir()
    repository_of(folder, {"sub/a.py": "", "other/b.py": TOO_LARGE})
    client = Client(install(tmp_path / "bin") / "readdef-mcp", folder)
    try:
        text, _ = client.call({"names": ["wanted"], "paths": ["sub"]})
    finally:
        client.close()
    assert LARGE in text, text


def locked(tmp_path, *names):
    if not hasattr(os, "geteuid") or os.geteuid() == 0:
        pytest.skip("needs a user whom file rights bind")
    for name in names:
        (tmp_path / name).chmod(0)


FOUND = "readdef: not found: wanted; defined at other/b.py:1 (outside the given paths)\n"


UNREAD = "some files could not be read"


@pytest.mark.parametrize("shut", [["other/c.py"], ["other/c.py", "other/d.py"], ["more"]])
def test_what_cannot_be_read_is_said_and_the_rest_searched(tmp_path, shut):
    files = {"sub/a.py": "", "other/c.py": WANTED, "other/d.py": WANTED, "more/e.py": WANTED}
    repository_of(tmp_path, files)
    locked(tmp_path, *shut)
    try:
        assert answer("nosuch", "sub", cwd=tmp_path) == (1, f"readdef: not found: nosuch\n{LINE % UNREAD}")
    finally:
        (tmp_path / "more").chmod(0o755)


@pytest.mark.parametrize("nested", [False, True])
def test_a_place_in_a_readable_file_leaves_no_line(tmp_path, nested):
    if nested:  # ripgrep then searches from the repository's root
        (tmp_path / ".gitignore").write_text("")
        tmp_path = tmp_path / "project"
        tmp_path.mkdir()
    repository_of(tmp_path, {"sub/a.py": "", "other/b.py": WANTED, "other/c.py": WANTED})
    locked(tmp_path, "other/c.py")
    assert answer("wanted", "sub", cwd=tmp_path) == (1, FOUND)
    line = LINE % UNREAD
    assert answer("nosuch", "sub", cwd=tmp_path) == (1, "readdef: not found: nosuch\n" + line)


def test_a_size_limit_and_an_unreadable_file_are_both_said(tmp_path):
    repository_of(tmp_path, {"sub/a.py": "", "other/b.py": TOO_LARGE, "other/c.py": WANTED})
    locked(tmp_path, "other/c.py")
    why = f"a file holding it is too large; {UNREAD}"
    assert answer("wanted", "sub", cwd=tmp_path) == (1, MISS + LINE % why)


def test_callers_search_the_readable_files_outside(tmp_path):
    files = {"sub/a.py": "def f():\n    wanted()\n    other()\n", "lib/b.py": "def g():\n    wanted()\n"}
    repository_of(tmp_path, {**files, "lib/c.py": "wanted()\n"})
    locked(tmp_path, "lib/c.py")
    said = "readdef: wanted has calls outside the given paths, in 1 file, such as lib/b.py (not printed)\n"
    _, out = answer("--callers", "wanted", "sub", cwd=tmp_path)
    assert said in out and "could not be read" not in out, out
    _, out = answer("--callers", "other", "sub", cwd=tmp_path)
    assert "readdef: calls outside the paths not searched: some files could not be read\n" in out, out


@pytest.mark.parametrize("given", [["sub"], ["sub/a.py", "sub"]])
def test_an_unreadable_file_outside_is_said_beside_more_inside(tmp_path, given):
    files = {"sub/a.py": "", "sub/b.py": "", "sub/c.py": "", "other/d.py": WANTED, ".gitignore": "sub/\n"}
    repository_of(tmp_path, files)
    locked(tmp_path, "sub/b.py", "sub/c.py", "other/d.py")
    _, out = answer("nosuch", *given, cwd=tmp_path)
    assert LINE % UNREAD in out, out


@needs_scripts
def test_an_error_beside_a_refused_file_is_a_failed_search(tmp_path):
    repository_of(tmp_path, {"sub/a.py": "", "other/b.py": WANTED})
    patch = (
        "import subprocess\nrun = subprocess.run\n"
        "def broken(command, **kw):\n"
        "    done = run(command, **kw)\n"
        "    if '--max-filesize' in command:\n"
        "        done.returncode = 2\n"
        "        done.stderr = b'rg: a: Permission denied (os error 13)\\nrg: b: Input/output error (os error 5)\\n'\n"
        "    return done\n"
        "subprocess.run = broken"
    )
    done = patched(patch, "wanted", "sub", cwd=tmp_path)
    assert (done.returncode, done.stdout) == (1, MISS + LINE % "the search failed")


def shown(path, lines, request):
    return f"== {path}:{lines} (not found: {request}; showing {request}, outside the given paths)\n"


def function(name, body):
    return f"def {name}():\n    return {body}\n"


def test_every_definition_outside_the_paths_is_printed_up_to_three(tmp_path):
    files = {f"other/{n}.py": function("three", n) for n in range(3)}
    files |= {f"other/m{n}.py": function("four", n) for n in range(4)}
    repository_of(tmp_path, {"sub/a.py": "", **files})
    code, out = answer("three", "sub", cwd=tmp_path)
    assert code == 1 and all(shown(f"other/{n}.py", "1-2", "three") in out for n in range(3)), out
    code, out = answer("four", "sub", cwd=tmp_path)
    assert code == 1 and "outside the given paths" in out and "\n== " not in out, out


def test_a_definition_outside_the_paths_that_is_large_is_only_named(tmp_path):
    large = "def wanted():\n" + "    x = 1\n" * 900
    repository_of(tmp_path, {"sub/a.py": "", "other/b.py": large})
    said = "readdef: not found: wanted; defined at other/b.py:1 (outside the given paths)\n"
    assert answer("wanted", "sub", cwd=tmp_path) == (1, said)


def test_a_method_outside_the_paths_is_printed_only_when_its_class_holds_it(tmp_path):
    source = "class Conn:\n    def open(self):\n        pass\n"
    repository_of(tmp_path, {"sub/a.py": "", "other/b.py": source})
    code, out = answer("Conn.open", "sub", cwd=tmp_path)
    assert code == 1 and shown("other/b.py", "2-3", "Conn.open") + "2:    def open(self):\n" in out, out
    code, out = answer("Pool.open", "sub", cwd=tmp_path)
    assert code == 1 and "defined at other/b.py:2" in out and "\n== " not in out, out


def test_from_outside_the_working_folder_nothing_more_is_printed(tmp_path):
    # The search names places in the repository of a PATH; only those of the working folder are read in full here.
    repository_of(tmp_path, {"sub/a.py": "", "one/c.py": function("wanted", 1), "two/d.py": function("wanted", 2)})
    code, out = answer("wanted", ".", cwd=tmp_path / "sub")
    assert code == 1 and "../one/c.py:1" in out and "../two/d.py:1" in out and "\n== " not in out, out


def test_a_gitignored_definition_is_not_printed(tmp_path):
    repository_of(tmp_path, {"sub/a.py": "", ".gitignore": "other/\n", "other/b.py": function("wanted", "'secret'")})
    code, out = answer("wanted", "sub", cwd=tmp_path)
    assert code == 1 and "secret" not in out and "other/b.py" not in out, out
