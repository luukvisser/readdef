"""readdef: an `ast-grep-ignore` comment in the code being read hides nothing."""

import os
import subprocess
import sys

import pytest
from helpers import answer, block, readdef

PYTHON = "# ast-grep-ignore\n\ndef g():\n    pass\n\ndef h():\n    pass\n"
# file name, source, name, (its first and last line)
COMMENTS = [
    ("a.js", "// ast-grep-ignore\nfunction f() {}\n", "f", (2, 2)),
    ("a.js", "function f() {} // ast-grep-ignore\n", "f", (1, 1)),
    ("a.js", "/*\n * ast-grep-ignore\n */\nfunction f() {}\n", "f", (4, 4)),
    ("a.js", "<!-- ast-grep-ignore\nfunction f() {}\n", "f", (2, 2)),
    ("a.ts", "// ast-grep-ignore: typescript, javascript\nfunction f() {}\n", "f", (2, 2)),
    ("a.py", "x = 1\n#ast-grep-ignore\ndef f():\n    pass\n", "f", (3, 4)),
    ("a.go", "package a\n\n// ast-grep-ignore\nfunc f() {}\n", "f", (4, 4)),
    ("a.rs", "/// ast-grep-ignore\nfn f() {}\n", "f", (2, 2)),
    ("A.java", "class A {\n  /* ast-grep-ignore */\n  void f() {}\n}\n", "f", (3, 3)),
    ("a.kt", "// ast-grep-ignore\nfun f() {}\n", "f", (2, 2)),
    ("a.sh", "# ast-grep-ignore\nf() {\n  :\n}\n", "f", (2, 4)),
]


@pytest.mark.parametrize(("file", "source", "name", "span"), COMMENTS)
def test_a_definition_under_an_ignore_comment_is_found(tmp_path, file, source, name, span):
    first, last = span
    (tmp_path / file).write_bytes(source.encode())
    # The comment line above the definition is printed with it, as any.
    done = readdef(name, file, cwd=tmp_path)
    printed = done.stdout.split("\n")
    assert (done.returncode, done.stderr) == (0, "")
    assert printed[0].startswith(f"== {file}:") and printed[0].endswith(f"-{last}")
    lines = source.split("\n")
    assert [f"{n}:{lines[n - 1]}" for n in range(first, last + 1)] == printed[-(last - first + 2) : -1]


@pytest.mark.parametrize("file", ["t.c", "t.h"])
def test_a_c_statement_under_an_ignore_comment_is_printed(tmp_path, file):
    source = "int y = 1;\n\n// ast-grep-ignore\nstatic const int table[] = {\n    1,\n    2,\n};\n"
    (tmp_path / file).write_text(source)
    assert answer(f"{file}:5", cwd=tmp_path) == (0, block(file, source, 4, 7))


def test_a_file_that_one_comment_hides_whole_is_read(tmp_path):
    (tmp_path / "b.py").write_text(PYTHON)
    assert answer("g", "h", "b.py", cwd=tmp_path) == (0, block("b.py", PYTHON, 1, 4) + block("b.py", PYTHON, 6, 7))
    assert answer("--outline", "b.py", cwd=tmp_path) == (0, "== b.py\n3-4 def g():\n6-7 def h():\n")
    code, out = answer("-e", "pass", "b.py", "--names", cwd=tmp_path)
    assert code == 0 and out.startswith("b.py:4: g:     pass\nb.py:7: h:     pass\n")


def test_a_folder_a_script_and_calls_are_searched_and_no_file_is_written(tmp_path, monkeypatch):
    project, temporary = tmp_path / "project", tmp_path / "temporary"
    project.mkdir()
    temporary.mkdir()
    for variable in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(variable, str(temporary))
    files = {
        "a.js": "// ast-grep-ignore\nfunction f() {}\n// ast-grep-ignore\nfunction g() { f(); }\n",
        "plain.js": "function h() { f(); }\n",
        "tool": "#!/usr/bin/env bash\n# ast-grep-ignore\n\nsh_f() {\n  :\n}\n",
    }
    for name, source in files.items():
        (project / name).write_bytes(source.encode())
    code, out = answer("f", "g", "h", "sh_f", ".", cwd=project)
    assert code == 0
    assert [line for line in out.split("\n") if line.startswith("== ")] == [
        "== a.js:1-2",
        "== a.js:3-4",
        "== plain.js:1-1",
        "== tool:2-6",
    ]
    code, out = answer("--call-lines", "f", ".", cwd=project)
    assert (code, out) == (0, "a.js:4: g: function g() { f(); }\nplain.js:1: h: function h() { f(); }\n")
    assert {path.name: path.read_bytes().decode() for path in project.iterdir()} == files
    assert list(temporary.iterdir()) == []


def test_a_name_with_the_word_outside_a_comment_stays(tmp_path):
    source = "ast-grep-ignore() {\n  :\n}\n"
    (tmp_path / "a.sh").write_text(source)
    assert answer("ast-grep-ignore", "a.sh", cwd=tmp_path) == (0, block("a.sh", source, 1, 3))


def test_a_block_that_does_not_parse_is_still_noted(tmp_path):
    (tmp_path / "a.py").write_text("# ast-grep-ignore\n\ndef f(:\n    pass\n")
    code, out = answer("f", "a.py", cwd=tmp_path)
    assert code == 0
    assert "readdef: the code of this block does not parse near line 3: it may be cut wrong\n" in out


def test_a_file_at_a_revision_is_read(tmp_path):
    (tmp_path / "b.py").write_text(PYTHON)
    for arguments in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "one"]):
        command = ["git", "-c", "user.email=test@example.com", "-c", "user.name=test", *arguments]
        subprocess.run(command, cwd=tmp_path, check=True, capture_output=True)
    (tmp_path / "b.py").write_text("")
    assert answer("g", "HEAD:b.py", cwd=tmp_path) == (0, block("HEAD:b.py", PYTHON, 1, 4))


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs a folder that cannot be listed")
def test_a_folder_that_ast_grep_walks_itself_is_searched(tmp_path):
    """ripgrep fails on the closed folder, so ast-grep gets the repository whole."""
    (tmp_path / ".git").mkdir()
    (tmp_path / "b.py").write_text(PYTHON)
    (tmp_path / "plain.py").write_text("def k():\n    pass\n")
    (tmp_path / "closed").mkdir()
    (tmp_path / "closed").chmod(0)
    try:
        done = readdef("g", "k", ".", cwd=tmp_path)
    finally:
        (tmp_path / "closed").chmod(0o755)
    out = done.stdout.replace("== ./", "== ")
    assert block("b.py", PYTHON, 1, 4) in out and block("plain.py", "def k():\n    pass\n", 1, 2) in out
    assert out.count("== b.py:") == 1
