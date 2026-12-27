"""readdef: the start module of the installed command."""

import json
import os
import shutil
import subprocess
import sys

import pytest
from helpers import ROOT

# Windows needs admin rights for a symlink; a copy of rg beside the interpreter is what the test means to check.
no_symlink = pytest.mark.skipif(sys.platform == "win32", reason="needs symlink rights")

# What an installer's command does, without `-I`: the arguments are the program's.
START = (
    "import sys; sys.path.insert(0, sys.argv.pop(1)); import readdef_start; "
    "sys.argv[0] = 'readdef'; readdef_start.main()"
)


def installed(*args, cwd, **env):
    return subprocess.run(
        [sys.executable, "-c", START, str(ROOT / "src"), *args],
        cwd=cwd,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def test_a_module_of_the_searched_folder_does_not_stand_for_one_of_python(tmp_path):
    (tmp_path / "project").mkdir()
    (tmp_path / "project" / "a.py").write_text("def plain():\n    pass\n")
    # A module that readdef_core imports and that a start of Python does not.
    (tmp_path / "project" / "bisect.py").write_text("raise SystemExit('a module of the project was imported')\n")
    done = installed("plain", "a.py", cwd=tmp_path / "project", PYTHONPATH=".")
    assert (done.returncode, done.stdout, done.stderr) == (0, "== a.py:1-2\n1:def plain():\n2:    pass\n", "")


@no_symlink
def test_the_ast_grep_beside_the_interpreter_is_found_without_it_on_path(tmp_path):
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "rg").symlink_to(shutil.which("rg"))
    done = installed("plain", "a.py", cwd=tmp_path, PATH=str(tmp_path / "bin"))
    assert (done.returncode, done.stdout.startswith("== a.py:1-2\n")) == (0, True), done.stdout


# The same for readdef-mcp.
SERVE = "import sys; sys.path.insert(0, sys.argv.pop(1)); import readdef_start; sys.exit(readdef_start.mcp())"


@no_symlink
def test_the_stay_alive_server_finds_the_ast_grep_beside_the_interpreter(tmp_path):
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "rg").symlink_to(shutil.which("rg"))
    environment = {key: value for key, value in os.environ.items() if not key.startswith("READDEF_")}
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call"}
    call["params"] = {"name": "read", "arguments": {"names": ["plain"], "paths": ["a.py"]}}
    done = subprocess.run(
        [sys.executable, "-c", SERVE, str(ROOT / "src")],
        input=json.dumps(call) + "\n",
        cwd=tmp_path,
        env={**environment, "PATH": str(tmp_path / "bin"), "READDEF_STAY_ALIVE": "1"},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    result = json.loads(done.stdout)["result"]
    assert (result["isError"], "def plain():" in result["content"][0]["text"]) == (False, True), result
