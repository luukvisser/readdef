"""The carried figures, memory cells and comment lines of the benchmarks."""

import subprocess

import carry
import headline
import headline_report
import pytest


def test_context_figures_of_another_project_are_not_carried():
    old = {"project": "a", "tools": {"tilth": {"mcp": 1}}}
    with pytest.raises(carry.Refused):
        carry.context({"project": "b", "tools": {}}, old, {"readdef"})
    new, taken = carry.context({"project": "a", "tools": {}}, old, {"readdef"})
    assert taken == ["tilth"]
    assert new["tools"] == old["tools"]


def test_carried_headline_figures_keep_the_lines_with_no_special_tool():
    plain = headline.PLAIN[0]
    row = {"item": ["a.py", "f"], "spans": [[1, 2]]}
    old = {"rows": [row | {"tools": {"tilth": 1}}]}
    new = {"rows": [row | {"tools": {"readdef": 2, plain: 3}}], "summary": {"tools": ["readdef", plain]}}
    found, _ = carry.headline(new, old, {"readdef"}, "python")
    assert found["summary"]["tools"] == ["readdef", "tilth", plain]


def test_a_memory_cell_without_a_baseline_is_a_dash():
    assert headline_report.mib({"peak": 3 * 2**20}, {"error": "over 1 s"}) == "-"
    assert headline_report.mib({"peak": 3 * 2**20}, {"peak": 2**20}) == "2"


def test_a_failed_ast_grep_run_is_not_a_file_without_comments(tmp_path, monkeypatch):
    file = tmp_path / "a.py"
    file.write_text("# x\n")
    failed = subprocess.CompletedProcess([], 8, stdout=b"", stderr=b"")

    def run(command, check, **kwargs):
        if check:
            failed.check_returncode()
        return failed

    monkeypatch.setattr(headline.subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError):
        headline.Source("python", str(file))
