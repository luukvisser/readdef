"""readdef: --agents."""

import re

import pytest
from helpers import ROOT, USAGE, answer, block, readdef


def test_agents_prints_the_text_that_the_readme_shows_without_rg_or_ast_grep(tmp_path):
    done = readdef("--agents", cwd=tmp_path, path=tmp_path / "nowhere")
    assert (done.returncode, done.stderr) == (0, "")
    assert "```markdown\n%s```\n" % done.stdout in (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("args", [("--agents", "a"), ("a", "--agents"), ("--agents", "--agents")])
def test_agents_takes_no_other_arguments(tmp_path, args):
    done = readdef(*args, cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (2, USAGE, "")


def test_each_form_in_the_text_for_agents_works(tmp_path):
    source = "def one():\n    KEY\n\n\ndef two():\n    pass\n"
    (tmp_path / "a.py").write_text(source)
    one, two = block("a.py", source, 1, 2), block("a.py", source, 5, 6)
    used = {
        "NAME[,NAME...]": "one,two",
        "[PATH...]": ".",
        "PATTERN": "KEY",
        "FILE:LINE": "a.py:2",
        "FILE:A-B,C-D": "a.py:1-2,5-6",
        "FILE": "a.py",
    }
    forms = re.findall(r"`readdef ([^`]+)`", readdef("--agents", cwd=tmp_path).stdout)
    printed = []
    for form in forms:
        for placeholder, value in used.items():
            form = form.replace(placeholder, value)
        printed.append(answer(*form.split(), cwd=tmp_path))
    whole = block("a.py", source, 1, 6)
    outlined = "== a.py\n1-2 def one():\n5-6 def two():\n"
    assert printed == [(0, one + two), (0, one), (0, one), (0, one + two), (0, whole), (0, outlined)]


def test_the_vibe_block_names_no_tool_vibe_does_not_have():
    """The Vibe block in docs/agents.md: the run_typescript call form, and no Claude Code tool name."""
    text = (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
    vibe = text.split("### Mistral Vibe")[1].split("### Google Antigravity")[0]
    found = re.search(r"```markdown\n(.*?)```", vibe, re.S)
    assert found is not None
    shown = found.group(1)
    assert "await tools.mcp_readdef.read({" in shown
    assert not re.search(r"\b(?:Grep|Read|mcp__readdef__read)\b", shown)


def test_the_cli_agents_text_names_patterns(tmp_path):
    done = readdef("--agents", cwd=tmp_path, path=tmp_path / "nowhere")
    assert (done.returncode, done.stderr) == (0, "")
    assert "*Backchannel" in done.stdout and "test_*" in done.stdout
