"""A copy of readdef in which a file is cut off or missing, as during an upgrade, says so in one line, with exit 2."""

import os
import shutil
import subprocess
import sys

import pytest
from helpers import ROOT, Client
from stamp import modules

SOURCE = "def one():\n    return {}\n\n\ndef two():\n    return 2\n"
# The modules that only some calls import, and a call that does.
LAZY = {
    "readdef_callers": ["--callers", "one", "a.py"],
    "readdef_compare": ["--outline", "HEAD.."],
    "readdef_conditions": ["-e", "return", "a.py"],
    "readdef_diff": ["--outline", "HEAD.."],
    "readdef_outline": ["--outline", "a.py"],
    "readdef_pattern": ["-e", "return", "a.py"],
    "readdef_plugins": ["two"],
}
EVERY = sorted(path.stem for path in modules() if path.stem != "readdef_mcp")


@pytest.fixture
def repo(tmp_path):
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "a.py").write_text(SOURCE.format(1))
    for words in (["init", "-q"], ["add", "-A"], ["-c", "user.name=x", "-c", "user.email=x@invalid", "commit", "-qmx"]):
        subprocess.run(["git", *words], cwd=folder, check=True, timeout=60)
    (folder / "a.py").write_text(SOURCE.format(2))
    (folder / "plugins.toml").write_text("")
    return folder


@pytest.fixture
def copy(tmp_path):
    folder = tmp_path / "copy"
    shutil.copytree(ROOT / "src", folder, ignore=shutil.ignore_patterns("__pycache__"))
    return folder


def run(copy, repo, call):
    env = dict(os.environ)
    if call == LAZY["readdef_plugins"]:
        env["READDEF_LANGUAGES"] = str(repo / "plugins.toml")
    command = [sys.executable, "-I", str(copy / "readdef"), *call]
    return subprocess.run(command, cwd=repo, env=env, capture_output=True, text=True, check=False, timeout=60)


def without_end(path):
    """Cut `path` before its last statement, which leaves all that it defines."""
    text = path.read_text(encoding="utf-8")
    end = "\nsame_build("
    assert text.count(end) == 1, path.name
    path.write_text(text.split(end)[0] + "\n", encoding="utf-8")


def refused(done, said):
    assert (done.returncode, done.stderr) == (2, ""), done
    assert done.stdout.startswith("readdef: ") and done.stdout.endswith("; install all files\n"), done.stdout
    assert done.stdout.count("\n") == 1 and said in done.stdout, done.stdout


@pytest.mark.parametrize("module", EVERY)
def test_a_module_without_its_end_is_refused(copy, repo, module):
    without_end(copy / f"{module}.py")
    done = run(copy, repo, LAZY.get(module, ["one"]))
    refused(done, f"{module}.py is cut off")


@pytest.mark.parametrize(
    "name, before, call",
    [
        ("readdef_core.py", "\ndef held(", ["one"]),  # no cli() at all
        ("readdef_core.py", "\n    # Without Python's shutdown", ["one"]),  # a cli() that would end without a word
        ("readdef_limit.py", "\nOTHER_HEADING = ", ["one"]),
        ("readdef_diff.py", "\n# One changed file: its place", LAZY["readdef_diff"]),
        ("readdef_text.py", "\ndef same_build(", ["one"]),
        ("readdef_text.py", "\ndef check_whole(", ["one"]),
        ("readdef_text.py", "\nclass Lazy", ["one"]),
    ],
)
def test_a_module_cut_at_a_statement_is_refused(copy, repo, name, before, call):
    text = (copy / name).read_text(encoding="utf-8")
    assert text.count(before) == 1
    (copy / name).write_text(text.split(before)[0] + "\n", encoding="utf-8")
    refused(run(copy, repo, call), name[:-3])


@pytest.mark.parametrize("name", ["readdef_core.py", "readdef_diff.py", "readdef_text.py"])
def test_a_module_cut_inside_a_statement_is_refused(copy, repo, name):
    with open(copy / name, "a", encoding="utf-8") as f:
        f.write("\ndef half(\n")
    refused(run(copy, repo, LAZY["readdef_diff"]), name)


@pytest.mark.parametrize(
    "name, line, cut",
    [
        ("readdef_core.py", "\nsame_build(", "\nsame_buil"),
        ("readdef_core.py", "\nLOADED = True", "\nLOADED = Tru"),
        ("readdef_diff.py", "\nsame_build(", "\nsame_buil"),
        ("readdef_text.py", "\nclass Lazy", "\nclas"),
        ("readdef_diff.py", "\nsame_build(", "\n" + "\0" * 40),
        ("readdef_text.py", "\nclass Lazy", "\n" + "\0" * 40),
        ("readdef_core.py", None, "\0" * 4000),
        ("readdef_text.py", "\nimport errno", "\nimport err"),
        ("readdef_diff.py", "\nfrom readdef_defs import", "\nfrom readdef_defs import outlin"),
    ],
)
def test_a_module_cut_in_a_line_or_filled_with_zeros_is_refused(copy, repo, name, line, cut):
    text = (copy / name).read_text(encoding="utf-8")
    assert line is None or text.count(line) == 1
    (copy / name).write_text((text.split(line)[0] if line else "") + cut, encoding="utf-8")
    refused(run(copy, repo, LAZY["readdef_diff"]), name)


def test_a_plugin_module_cut_while_the_core_loads_it_is_named_by_the_server(copy, repo):
    text = (copy / "readdef_plugins.py").read_text(encoding="utf-8")
    (copy / "readdef_plugins.py").write_text(text.split("\ndef declared_suffixes(")[0] + "\n", encoding="utf-8")
    (repo / "bad.toml").write_text("suffixes = 1\n")
    env = {"READDEF_LANGUAGES": str(repo / "bad.toml")}
    says(serve(copy, repo, {"names": ["one"]}, env), "readdef_plugins.py is cut off")


# A request of the server with a second part, which alone imports that module.
@pytest.mark.parametrize(
    "module, words",
    [
        ("readdef_pattern", {"names": ["one"], "pattern": "return"}),
        ("readdef_callers", {"locations": ["a.py:1"], "calls": ["one"]}),
        ("readdef_outline", {"names": ["one"], "outline": ["a.py"]}),
    ],
)
def test_a_module_of_a_second_part_without_its_end_is_refused(copy, repo, module, words):
    without_end(copy / f"{module}.py")
    says(serve(copy, repo, words), f"{module}.py is cut off")


def test_the_installed_command_refuses_a_core_that_would_end_without_a_word(copy, repo):
    without_end(copy / "readdef_core.py")
    refused(installed(copy, repo, ["one"]), "readdef_core.py is cut off")


def installed(copy, repo, call):
    """The installed command, which starts in readdef_start."""
    main = "import sys; sys.path.insert(0, sys.argv.pop(1)); import readdef_start; readdef_start.main()"
    command = [sys.executable, "-I", "-c", main, str(copy), *call]
    return subprocess.run(command, cwd=repo, capture_output=True, text=True, check=False, timeout=60)


def test_the_installed_command_refuses_a_text_module_cut_in_a_line(copy, repo):
    text = (copy / "readdef_text.py").read_text(encoding="utf-8")
    (copy / "readdef_text.py").write_text(text.split("\nclass Lazy")[0] + "\nclas", encoding="utf-8")
    refused(installed(copy, repo, ["one"]), "(NameError: ")


# What is no damage of a file keeps its traceback.
@pytest.mark.parametrize("start", [run, installed])
@pytest.mark.parametrize(
    "broken",
    [
        ("readdef_core.py", "raise OSError('boom')", "OSError: boom"),
        ("readdef_core.py", "raise MemoryError('boom')", "MemoryError: boom"),
        ("readdef_core.py", "raise RecursionError('boom')", "RecursionError: boom"),
        ("readdef_core.py", "def cli():\n    raise ValueError('boom')", "ValueError: boom"),
        ("readdef_text.py", "raise OSError('boom')", "OSError: boom"),
    ],
)
def test_another_error_is_not_called_damage(copy, repo, start, broken):
    name, added, said = broken
    text = (copy / name).read_text(encoding="utf-8")
    end = "\nsame_build("
    assert text.count(end) == 1 or name == "readdef_text.py"
    text = text.replace(end, f"\n{added}\n{end}") if end in text else f"{text}\n{added}\n"
    (copy / name).write_text(text, encoding="utf-8")
    done = start(copy, repo, ["one"])
    assert done.returncode == 1 and said in done.stderr and "install all files" not in done.stdout, done


def serve(copy, repo, words, env=None):
    """The reply of a server of the copy to one call, and whether it failed."""
    start = "import sys; sys.path.insert(0, sys.argv.pop(1)); import readdef_mcp; sys.exit(readdef_mcp.main())"
    client = Client([sys.executable, "-c", start, str(copy)], repo, env)
    try:
        return client.call(words)
    finally:
        client.close()


def says(reply, said):
    text, failed = reply
    assert failed and said in text and "install all files" in text and "Traceback" not in text, text


@pytest.mark.parametrize(
    "name, change, said",
    [
        ("readdef_diff.py", None, "readdef_diff.py is missing beside"),
        ("readdef_diff.py", without_end, "readdef_diff.py is cut off"),
        ("readdef_limit.py", None, "readdef_limit.py is missing beside"),
        ("readdef_mcp.py", "old", "readdef_mcp.py is of another version"),
        ("readdef_text.py", None, "readdef_text.py is missing beside"),
        ("readdef_text.py", "empty", "readdef_text.py is cut off or damaged"),
        ("readdef_text.py", "in a line", "(NameError: "),
        ("readdef_mcp.py", "released", "readdef_mcp.py is of another version"),
    ],
)
def test_the_server_says_what_the_command_says(copy, repo, name, change, said):
    path = copy / name
    if change is None:
        path.unlink()
    elif change == "empty":
        path.write_text("")
    elif change == "in a line":
        path.write_text(path.read_text(encoding="utf-8").split("\nclass Lazy")[0] + "\nclas", encoding="utf-8")
    elif change == "released":  # a server of an earlier version has no BUILD
        path.write_text(path.read_text(encoding="utf-8").replace('\nBUILD = "', '\nWAS = "'), encoding="utf-8")
    elif change == "old":
        text = path.read_text(encoding="utf-8")
        start = text.index('\nBUILD = "')
        path.write_text(text[:start] + '\nBUILD = "0"' + text[text.index("\n", start + 1) :], encoding="utf-8")
    else:
        change(path)
    says(serve(copy, repo, {"outline": ["HEAD.."]}), said)
