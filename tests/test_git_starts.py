"""Git is started by readdef_git.py alone, which sets what it may run."""

import ast

from helpers import ROOT

# The functions that find a program or start one.
STARTING = {"find_program", "program", "which", "run", "Popen", "check_output", "check_call", "call", "execv", "execvp"}


def gives_git(node):
    """Whether the call `node` has "git" as an argument, or as the first word of one."""
    if not isinstance(node, ast.Call):
        return False
    if getattr(node.func, "attr", getattr(node.func, "id", "")) not in STARTING:
        return False
    words = [arg.elts[0] if isinstance(arg, ast.List | ast.Tuple) and arg.elts else arg for arg in node.args]
    return any(isinstance(word, ast.Constant) and word.value == "git" for word in words)


def test_only_the_git_module_finds_or_starts_git():
    files = [ROOT / "src" / "readdef", *(ROOT / "src").glob("*.py")]
    found = {path.name for path in files if any(map(gives_git, ast.walk(ast.parse(path.read_bytes()))))}
    assert found == {"readdef_git.py"}
