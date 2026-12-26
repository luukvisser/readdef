"""readdef: an ast-grep that crashes."""

import os
import re

import pytest
from helpers import CRASHED, DEFINITION, KILLED, LOST, block, crashing, needs_scripts, readdef, stand_in


@needs_scripts
@pytest.mark.parametrize("die", [KILLED, "sys.exit(101)"], ids=["signal", "panic"])
def test_only_the_file_that_crashes_ast_grep_is_not_searched(tmp_path, die):
    crashing(tmp_path / "bin", tmp_path / "log", die)
    files = ["%d.py" % n for n in range(5)]
    for file in files:
        (tmp_path / file).write_bytes(DEFINITION)
    (tmp_path / "2.py").write_bytes(DEFINITION + b"# crash_marker\n")
    done = readdef("plain,nothing", *files, cwd=tmp_path, path=tmp_path / "bin")
    expected = "".join(block(file, DEFINITION.decode(), 1, 2) for file in files if file != "2.py")
    said = "readdef: not searched: 2.py (%s)\nreaddef: not found: nothing (1 file was not searched)\n" % CRASHED
    assert (done.returncode, done.stdout, done.stderr) == (2, said + expected, "")


@needs_scripts
def test_a_named_file_that_crashes_ast_grep_is_reported_once_as_it_is_named(tmp_path):
    crashing(tmp_path / "bin", tmp_path / "log")
    (tmp_path / "bad.py").write_bytes(b"# crash_marker\n")
    done = readdef("plain", "./bad.py", cwd=tmp_path, path=tmp_path / "bin")
    expected = "readdef: not searched: ./bad.py (%s)\nreaddef: not found: plain (1 file was not searched)\n" % CRASHED
    assert (done.returncode, done.stdout, done.stderr) == (2, expected, "")


@needs_scripts
def test_a_file_in_a_folder_that_crashes_ast_grep_is_named_and_leaves_the_exit_code(tmp_path):
    path = "%s%s%s" % (crashing(tmp_path / "bin", tmp_path / "log"), os.pathsep, os.environ["PATH"])
    (tmp_path / "src").mkdir()
    for n in range(5):
        (tmp_path / "src" / ("%d.py" % n)).write_bytes(DEFINITION + (b"# crash_marker gone\n" if n in (1, 3) else b""))
    skipped = "".join("readdef: not searched: src/%d.py (%s)\n" % (n, CRASHED) for n in (1, 3))
    done = readdef("plain", "src", cwd=tmp_path, path=path)
    expected = "".join(block("src/%d.py" % n, DEFINITION.decode(), 1, 2) for n in (0, 2, 4))
    assert (done.returncode, done.stdout, done.stderr) == (0, skipped + expected, "")
    done = readdef("gone", "src", cwd=tmp_path, path=path)
    words = "; the word is at src/1.py:3, src/3.py:3\n"
    expected = skipped + "readdef: not found: gone (2 files were not searched)" + words
    expected += "".join("src/%d.py:3:# crash_marker gone\n" % n for n in (1, 3))
    assert (done.returncode, done.stdout, done.stderr) == (1, expected, "")


@needs_scripts
def test_another_failure_of_ast_grep_is_not_searched_again(tmp_path):
    crashing(tmp_path / "bin", tmp_path / "log", "sys.exit(8)")
    (tmp_path / "a.py").write_bytes(DEFINITION + b"# crash_marker\n")
    (tmp_path / "b.py").write_bytes(DEFINITION)
    done = readdef("plain", "a.py", "b.py", cwd=tmp_path, path=tmp_path / "bin")
    assert (done.returncode, done.stdout, done.stderr) == (2, "readdef: ast-grep exited 8\n", "")
    assert (tmp_path / "log").read_text() == "a.py b.py\n"


@needs_scripts
def test_an_ast_grep_that_always_crashes_is_run_twice(tmp_path):
    log = tmp_path / "log"
    stand_in(tmp_path, "import os, signal\nwith open(%r, 'a') as log:\n    print(file=log)\n%s\n" % (str(log), KILLED))
    files = ["%d.py" % n for n in range(300)]
    for file in files:
        (tmp_path / file).write_bytes(DEFINITION)
    done = readdef("plain", *files, cwd=tmp_path, path=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (2, "readdef: ast-grep exited -9\n", "")
    assert log.read_text() == "\n\n"  # the files, then an empty one


@needs_scripts
def test_when_every_file_crashes_ast_grep_the_runs_are_bounded_and_no_file_is_left_out(tmp_path):
    log = tmp_path / "log"
    path = "%s%s%s" % (crashing(tmp_path / "bin", log), os.pathsep, os.environ["PATH"])
    (tmp_path / "src").mkdir()
    for n in range(300):
        (tmp_path / "src" / ("%d.py" % n)).write_bytes(DEFINITION + b"# crash_marker\n")
    done = readdef("plain", "src", cwd=tmp_path, path=path)
    *skipped, last = done.stdout.splitlines()
    skipped, last, lines = skipped[:-5], skipped[-5], [*skipped[-4:], last]
    assert all(re.fullmatch(r"src/\d+\.py:1:def plain\(\):", line) for line in lines), lines
    assert last.startswith("readdef: not found: plain (300 files were not searched); the word is at src/")
    assert (done.returncode, done.stderr) == (1, "")
    counts = re.findall(r"(?m)^readdef: not searched: (?:(\d+) files, such as )?src/\d+\.py \(", done.stdout)
    assert (len(counts), sum(int(n or 1) for n in counts)) == (len(skipped), 300)
    # 50 runs are split in halves, the 7 halves then left are each run once, and one run is of an empty file.
    assert len(log.read_text().splitlines()) == 58


@needs_scripts
def test_a_file_that_crashes_the_second_search_keeps_the_result_of_the_first(tmp_path):
    crashing(tmp_path / "bin", tmp_path / "log", only=r"\d+\.cc?")  # the pieces of the second search
    other = "void other() LOCKS_EXCLUDED(mu_) {\n  g();\n}\n"
    (tmp_path / "a.cc").write_text("void plain() LOCKS_EXCLUDED(mu_) {\n  crash_marker();\n}\n")
    (tmp_path / "b.cc").write_text(other)
    done = readdef("plain,other", "a.cc", "b.cc", cwd=tmp_path, path=tmp_path / "bin")
    said = (
        LOST + "a.cc: %s\nreaddef: not found: plain; the word is at a.cc:1;"
        " may be hidden by a syntax error in a.cc near line 1\n" % CRASHED
    )
    assert (done.returncode, done.stdout, done.stderr) == (2, said + block("b.cc", other, 1, 3), "")


# The search for what a name is in, and for the definitions around a line, has a rule for every name.
CRASH_ON_ALL_NAMES = "'0-9_' in ' '.join(sys.argv) and " + KILLED


@needs_scripts
@pytest.mark.parametrize("named", [True, False], ids=["named", "in-a-folder"])
def test_a_crash_while_looking_for_the_class_around_a_method_is_no_miss(tmp_path, named):
    path = "%s%s%s" % (crashing(tmp_path / "bin", tmp_path / "log", CRASH_ON_ALL_NAMES), os.pathsep, os.environ["PATH"])
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("class A:\n    def wanted(self):\n        crash_marker\n")
    done = readdef("A.wanted", "src/a.py" if named else "src", cwd=tmp_path, path=path)
    said = "readdef: not searched: src/a.py (%s)\nreaddef: not found: A.wanted (1 file was not searched)\n" % CRASHED
    assert (done.returncode, done.stdout, done.stderr) == (2 if named else 1, said, "")


@needs_scripts
def test_a_second_search_that_fails_while_looking_for_the_class_is_reported(tmp_path):
    crashing(tmp_path / "bin", tmp_path / "log", CRASH_ON_ALL_NAMES, only=r"\d+\.cc?")
    (tmp_path / "a.cc").write_text("struct A {\n  void wanted() LOCKS_EXCLUDED(mu_) {\n    crash_marker();\n  }\n};\n")
    done = readdef("A.wanted", "a.cc", cwd=tmp_path, path=tmp_path / "bin")
    assert done.returncode == 2
    assert done.stdout.startswith(LOST + "a.cc: %s\n" % CRASHED)


@needs_scripts
def test_a_crash_around_a_line_is_not_a_line_in_no_definition(tmp_path):
    crashing(tmp_path / "bin", tmp_path / "log", CRASH_ON_ALL_NAMES)
    (tmp_path / "a.py").write_bytes(DEFINITION + b"# crash_marker\n")
    done = readdef("a.py:1", cwd=tmp_path, path=tmp_path / "bin")
    said = "readdef: not searched: a.py (%s)\n" % CRASHED
    assert (done.returncode, done.stdout, done.stderr) == (2, said, "")


@needs_scripts
def test_a_crash_while_looking_for_a_near_name_is_reported(tmp_path):
    path = "%s%s%s" % (crashing(tmp_path / "bin", tmp_path / "log"), os.pathsep, os.environ["PATH"])
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("def longer_name():\n    crash_marker\n")
    done = readdef("longer_nmae", "src", cwd=tmp_path, path=path)
    said = "readdef: not searched: src/a.py (%s)\nreaddef: not found: longer_nmae\n" % CRASHED
    assert (done.returncode, done.stdout, done.stderr) == (1, said, "")


@needs_scripts
def test_a_script_that_crashes_ast_grep_is_named_by_its_path(tmp_path):
    crashing(tmp_path / "bin", tmp_path / "log", only=r"script\d+\.py")
    (tmp_path / "tool").write_text("#!/usr/bin/env python3\ndef wanted():\n    crash_marker\n")
    done = readdef("wanted", "tool", cwd=tmp_path, path=tmp_path / "bin")
    said = "readdef: not searched: tool (%s)\nreaddef: not found: wanted (1 file was not searched)" % CRASHED
    said += "; the word is at tool:2\ntool:2:def wanted():\n"
    assert (done.returncode, done.stdout, done.stderr) == (2, said, "")
