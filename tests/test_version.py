"""readdef: --version."""

import tomllib

import pytest
from helpers import ROOT, USAGE, readdef


def test_version_prints_the_version_of_the_project_and_the_copyright_without_rg(tmp_path):
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    done = readdef("--version", cwd=tmp_path, path=tmp_path / "nowhere")
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == (
        f"readdef {version}\n"
        "Copyright (c) 2026 Luuk Visser\n"
        "BSD 3-Clause License, https://github.com/luukvisser/readdef\n"
    )


@pytest.mark.parametrize("args", [("--version", "a"), ("a", "--version"), ("--callers", "a", "--version")])
def test_version_takes_no_other_arguments(tmp_path, args):
    done = readdef(*args, cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (2, USAGE, "")
