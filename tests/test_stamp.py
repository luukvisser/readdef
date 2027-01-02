"""The module files are of one version, and say which one is not."""

import shutil
import subprocess
import sys
import tomllib

from helpers import ROOT
from stamp import LINE, modules, stamped


def test_the_digest_of_the_module_files_is_not_stale():
    for path, text in stamped().items():
        assert path.read_bytes() == text, f"{path.name}: run python3 tests/stamp.py"
        start = b"BUILD = " if path.name == "readdef_mcp.py" else b"same_build("  # the server only holds it
        last = [line for line in text.splitlines() if line.startswith(start)]
        assert len(last) == 1 and LINE.match(last[0]), path.name


def test_the_wheel_takes_every_module():
    build = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["hatch"]["build"]
    files = sorted(f"src/{path.name}" for path in (ROOT / "src").glob("readdef_*.py"))
    assert sorted(build["targets"]["wheel"]["only-include"]) == files


def test_a_module_of_another_version_is_named(tmp_path):
    for path in [ROOT / "src" / "readdef", *modules()]:
        shutil.copy(path, tmp_path)
    other = tmp_path / "readdef_core.py"
    other.write_bytes(LINE.sub(lambda m: m[1] + b'"0"' + m[2], other.read_bytes()))
    command = [sys.executable, "-I", "-S", str(tmp_path / "readdef"), "--version"]
    done = subprocess.run(command, capture_output=True, text=True, check=False, timeout=60)
    text = tmp_path / "readdef_text.py"
    said = f"readdef: {other} is of another version of readdef than {text}; install all files\n"
    assert (done.returncode, done.stdout, done.stderr) == (2, said, "")
