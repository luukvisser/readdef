"""FILE:NAME: a name that is looked up in one file alone."""

import json
import os
import subprocess

import pytest
from helpers import PAIR, answer, readdef

FILES = {
    "src/a.py": "def apply():\n    return 'a'\n\n\ndef render():\n    return 'a'\n\n\nclass Box:\n    def load(self):\n"
    "        return 1\n",
    "other/b.py": "def apply():\n    return 'b'\n\n\ndef render():\n    return 'b'\n",
    "src/x.rs": "struct Foo;\nimpl Foo {\n    fn bar(&self) {}\n}\nfn bar() {}\n",
}


def put(folder):
    for name, source in FILES.items():
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_text(source)


def printed(out):
    return sorted(line.removeprefix("== ") for line in out.splitlines() if line.startswith("== "))


def test_each_name_is_looked_up_in_its_file_alone(tmp_path):
    put(tmp_path)
    code, out = answer("src/a.py:apply", "other/b.py:render", cwd=tmp_path)
    assert code == 0 and printed(out) == ["other/b.py:5-6", "src/a.py:1-2"]


def test_names_after_a_comma_are_of_the_same_file(tmp_path):
    put(tmp_path)
    code, out = answer("src/a.py:apply,render", cwd=tmp_path)
    assert code == 0 and printed(out) == ["src/a.py:1-2", "src/a.py:5-6"]


def test_a_plain_name_of_the_same_call_is_looked_up_in_the_paths(tmp_path):
    put(tmp_path)
    code, out = answer("src/a.py:apply", "render", cwd=tmp_path)
    assert code == 0 and printed(out) == ["other/b.py:5-6", "src/a.py:1-2", "src/a.py:5-6"]
    assert printed(answer("src/a.py:apply", "render", "other", cwd=tmp_path)[1]) == ["other/b.py:5-6", "src/a.py:1-2"]


def test_a_folder_of_a_call_without_plain_names_is_not_printed(tmp_path):
    put(tmp_path)
    assert printed(answer("src/a.py:apply", "other", cwd=tmp_path)[1]) == ["src/a.py:1-2"]


def test_the_name_can_have_a_class(tmp_path):
    put(tmp_path)
    code, out = answer("src/a.py:Box.load", "src/x.rs:Foo::bar", cwd=tmp_path)
    assert code == 0 and printed(out) == ["src/a.py:10-11", "src/x.rs:3-3"]


def test_the_name_and_a_range_of_it_print_one_block(tmp_path):
    put(tmp_path)
    assert printed(answer("./src/a.py:apply", "src/a.py:1-2", cwd=tmp_path)[1]) == ["./src/a.py:1-2"]


def test_a_missing_name_is_said_with_its_file(tmp_path):
    put(tmp_path)
    code, out = answer("src/a.py:nothing", cwd=tmp_path)
    assert code == 1 and out.startswith("readdef: not found: src/a.py:nothing")


def test_a_missing_file_is_said_and_the_rest_is_answered(tmp_path):
    put(tmp_path)
    assert answer("src/none.py:apply", cwd=tmp_path) == (2, "readdef: no such file or directory: src/none.py\n")
    code, out = answer("src/a.py:apply", "src/none.py:apply", cwd=tmp_path)
    assert code == 0 and "no such file or directory: src/none.py" in out and printed(out) == ["src/a.py:1-2"]


def test_a_folder_is_no_file_of_a_name(tmp_path):
    put(tmp_path)
    assert answer("src:apply", cwd=tmp_path) == (2, "readdef: not searched: src (not a file)\n")


def test_a_line_and_a_range_stay_what_they_are(tmp_path):
    put(tmp_path)
    assert printed(answer("src/a.py:2", cwd=tmp_path)[1]) == ["src/a.py:1-2"]
    assert printed(answer("src/a.py:5-6", cwd=tmp_path)[1]) == ["src/a.py:5-6"]


def commit(folder):
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    identity = ["-c", "user.name=test", "-c", "user.email=test@example.com"]
    for command in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "x"]):
        subprocess.run(["git", *identity, *command], cwd=folder, env=env, check=True, capture_output=True)


def test_a_revision_and_a_path_stays_one(tmp_path):
    (tmp_path / "m.py").write_text(PAIR)
    commit(tmp_path)
    done = readdef("HEAD:m.py", cwd=tmp_path)
    assert done.returncode == 0 and "1:def one():" in done.stdout and "5:def two():" in done.stdout


INCLUDES = {
    "src/a.c": '#include "x.h"\n#include <sys/types.h>\nint main(void) {\n    return 0;\n}\n',
    "x.h": "int only_in_x_h;\n",
    "sys/types.h": "int only_in_types_h;\n",
    "src/app.py": "import pkg.util\n\n\ndef main():\n    pass\n",
    "pkg/util.py": "ONLY_IN_UTIL = 1\n",
}


def put_includes(folder, git):
    for name, source in INCLUDES.items():
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_text(source)
    if git:
        commit(folder)


@pytest.mark.parametrize("git", [False, True], ids=["no git", "git"])
@pytest.mark.parametrize(
    "case",
    [
        ("src/a.c", "x.h", r"x\.h", '1:#include "x.h"'),
        ("src/a.c", "sys/types.h", r"sys/types\.h", "2:#include <sys/types.h>"),
        ("src/app.py", "pkg/util.py", r"pkg/util\.py", None),
    ],
    ids=lambda case: case[1],
)
def test_a_file_after_the_colon_is_not_read_and_the_search_for_it_is_named(tmp_path, git, case):
    put_includes(tmp_path, git)
    file, other, pattern, hit = case
    code, out = answer(f"{file}:{other}", cwd=tmp_path)
    assert code == 2 and out.count("\n") == 1, out
    assert out.startswith(f"readdef: {file}:{other}: {other} is a file, not a name")
    assert f"readdef -e '{pattern}' {file} " in out and f'(MCP: "pattern": {json.dumps(pattern)}, ' in out
    if hit:  # the command that the line names
        assert hit in answer("-e", pattern, file, cwd=tmp_path)[1].splitlines()


@pytest.mark.parametrize("git", [False, True], ids=["no git", "git"])
def test_a_file_beside_the_one_before_the_colon_is_a_file_too(tmp_path, git):
    put_includes(tmp_path, git)
    (tmp_path / "src" / "near.h").write_text("int only_in_near_h;\n")
    code, out = answer("src/a.c:near.h", cwd=tmp_path)
    assert code == 2 and "near.h is a file, not a name" in out and "only_in_near_h" not in out


@pytest.mark.parametrize("git", [False, True], ids=["no git", "git"])
def test_a_dotted_import_is_a_name_of_that_file_and_reads_no_other(tmp_path, git):
    put_includes(tmp_path, git)
    code, out = answer("src/app.py:pkg.util", cwd=tmp_path)
    assert code == 1 and out == "readdef: not found: src/app.py:pkg.util; the word is at src/app.py:1\n"


def test_a_path_of_a_revision_stays_one_when_it_is_a_file_here(tmp_path):
    put_includes(tmp_path, git=True)
    done = readdef("HEAD:x.h", cwd=tmp_path)
    assert done.returncode == 0 and "1:int only_in_x_h;" in done.stdout


def test_callers_takes_a_file_and_name_before_it(tmp_path):
    put(tmp_path)
    (tmp_path / "src" / "c.py").write_text("def main():\n    render()\n")
    code, out = answer("src/a.py:apply", "--callers", "render", "src/c.py", cwd=tmp_path)
    assert code == 0 and printed(out) == ["src/a.py:1-2", "src/c.py:1-2"] and "no such file" not in out
