"""readdef: how folders are searched."""

import os
import re
import runpy
import shutil
import subprocess
import sys

import pytest
from helpers import (
    CORE,
    CRASHED,
    DEFINITION,
    READDEF,
    block,
    crashing,
    needs_scripts,
    readdef,
    repository,
    stand_in,
    walking_rg,
)


def tree(folder, files):
    for name, data in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)


NOT_LISTED = "readdef: not searched: %%s (%s; name a file or a smaller folder)\n" % CRASHED


@pytest.mark.skipif(not os.path.exists("/dev/full"), reason="needs /dev/full")
@pytest.mark.parametrize("lines", [2, 9000], ids=["at the end", "while printing"])
def test_output_that_cannot_be_written_is_an_error(tmp_path, lines):
    (tmp_path / "big.py").write_text("def big():\n" + "    x = 1234567890\n" * lines)
    with open("/dev/full", "w") as full:
        done = subprocess.run(
            [sys.executable, "-I", str(READDEF), "big", "big.py"],
            cwd=tmp_path,
            stdout=full,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
            timeout=60,
        )
    assert (done.returncode, done.stderr) == (2, "readdef: the output is not complete: No space left on device\n")


@pytest.mark.parametrize(
    ("file", "target", "folders"),
    [
        ("a.py", "a.py", 0),
        ("a.h", "a.h", 1),
        ("a.c", "a.c", 1),
        ("tool", "tool", 1),
        pytest.param("w/a.py", "w", 1, marks=needs_scripts),
    ],
    ids=["named", "header", "c", "script", "walked"],
)
def test_a_temporary_folder_is_made_only_for_what_needs_one(tmp_path, file, target, folders):
    (tmp_path / file).parent.mkdir(exist_ok=True)
    (tmp_path / file).write_text("#!/usr/bin/env python3\n" if file == "tool" else "")
    path = os.environ["PATH"]
    if "/" in file:  # the folder, which ast-grep walks here
        (tmp_path / "bin").mkdir()
        path = "%s%s%s" % (walking_rg(tmp_path / "bin"), os.pathsep, path)
    before = sorted(tmp_path.rglob("*"))
    code = (
        "import runpy, sys; "
        "import os; sys.addaudithook(lambda event, args: event == 'os.mkdir' and "
        "os.path.basename(args[0]).startswith('readdef-') and print('folder', file=sys.stderr)); "
        "runpy.run_path(sys.argv.pop(1), run_name='__main__')"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", code, str(READDEF), "plain", target],
        cwd=tmp_path,
        env={**os.environ, "TMPDIR": str(tmp_path), "PATH": path},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert (done.returncode, done.stderr) == (1, "folder\n" * folders)
    assert sorted(tmp_path.rglob("*")) == before  # and it is gone


@pytest.mark.skipif(sys.platform == "win32", reason="needs a program without .exe")
@pytest.mark.parametrize(("file", "languages"), [("a.py", {"python"}), ("a.h", {"c", "cpp"})])
def test_a_named_file_gets_the_rules_of_its_language_only(tmp_path, file, languages):
    (tmp_path / file).write_bytes(DEFINITION)
    record = tmp_path / "rules"
    stand_in(
        tmp_path,
        "import pathlib, sys\nrecord = pathlib.Path(%r)\n" % str(record)
        + "if not record.exists():\n    record.write_text(sys.argv[sys.argv.index('--inline-rules') + 1])\n"
        + "print('[]')\nsys.exit(1)\n",
    )
    readdef("plain", file, cwd=tmp_path, path=tmp_path)
    assert set(re.findall(r"language: (\w+)", record.read_text())) == languages


def chosen_by_ripgrep(monkeypatch, cwd, folders):
    """with_names()'s answer for `plain`, sorted."""
    monkeypatch.chdir(cwd)
    files = runpy.run_path(str(CORE))["with_names"](["plain"], folders)
    return None if files is None else sorted(files)


def same_as_a_walk(tmp_path, cwd, *args):
    """The output of readdef, which must be the same when ast-grep walks the folder."""
    (tmp_path / "bin").mkdir(exist_ok=True)
    walking_rg(tmp_path / "bin")
    walked = readdef(*args, cwd=cwd, path="%s%s%s" % (tmp_path / "bin", os.pathsep, os.environ["PATH"]))
    done = readdef(*args, cwd=cwd)
    assert (done.returncode, done.stdout) == (walked.returncode, walked.stdout)
    return done.stdout


@pytest.mark.parametrize(
    ("cwd", "folders", "files"),
    [
        ("repo", ["sub"], ["sub/a.py", "sub/d/x.py"]),
        ("repo/sub", ["."], ["./a.py", "./d/x.py"]),
        (".", ["repo/sub/d", "repo/other"], ["repo/other/o.py", "repo/sub/d/x.py"]),
    ],
    ids=["from the root", "in the folder", "two folders"],
)
def test_ripgrep_chooses_the_files_of_a_folder_of_a_repository(tmp_path, monkeypatch, cwd, folders, files):
    repository(tmp_path, monkeypatch, {"repo/other/b.py": "", "repo/sub/d/empty.py": ""})
    assert chosen_by_ripgrep(monkeypatch, tmp_path / cwd, folders) == files


def test_names_beside_the_folder_that_read_as_globs_leave_it_in(tmp_path, monkeypatch):
    beside = ["s*", "s?b", "[s]ub", "{sub}", "s\\ub", "!sub", "#sub"]
    if sys.platform == "win32":  # its file names cannot hold these
        beside = [name for name in beside if not set(name) & set("*?\\")]
    repository(tmp_path, monkeypatch, {"repo/%s/b.py" % name: "plain = 1\n" for name in beside})
    assert chosen_by_ripgrep(monkeypatch, tmp_path / "repo", ["sub"]) == ["sub/a.py", "sub/d/x.py"]


@pytest.mark.parametrize(
    ("cwd", "folder", "files"),
    [
        # ripgrep 14 keeps what these leave out when it searches the folder itself.
        ("repo", "sub", {"repo/.gitignore": "sub/d/x.py\n"}),
        ("repo", "sub", {"repo/.gitignore": "*.py\n!sub/a.py\n"}),
        ("repo", "sub", {"repo/.git/info/exclude": "/sub/d/x.py\n"}),
        # A folder that is left out is searched all the same when it is asked for.
        ("repo", "sub", {"repo/.gitignore": "sub/\n"}),
        ("repo", "sub/d", {"repo/.gitignore": "sub/\n"}),
        ("repo", "sub", {".ignore": "repo/sub/d/x.py\n"}),
        ("repo", "sub", {".gitignore": "repo/sub/d/x.py\n"}),
    ],
    ids=[
        "anchored",
        "negated",
        "exclude",
        "folder-ignored",
        "above-ignored",
        "ignore-above-the-repository",
        "gitignore-above-the-repository",
    ],
)
def test_a_folder_of_a_repository_reads_as_a_walk_does(tmp_path, monkeypatch, cwd, folder, files):
    repository(tmp_path, monkeypatch, files)
    same_as_a_walk(tmp_path, tmp_path / cwd, "plain", folder)


@pytest.mark.parametrize("file", [".rgignore", "sub/.rgignore", "sub/d/.rgignore"])
def test_an_rgignore_file_counts_for_a_name_as_for_a_pattern(tmp_path, monkeypatch, file):
    repository(tmp_path, monkeypatch, {"repo/" + file: "x.py\n"})
    for args in (("plain",), ("-e", "def plain")):
        out = readdef(*args, "sub", cwd=tmp_path / "repo").stdout
        assert "sub/a.py" in out and "x.py" not in out, out


@pytest.mark.parametrize(
    "files",
    [
        {"home/.config/git/ignore": "/sub/d/x.py\n"},
        {"home/.config/git/ignore": "/d/x.py\n"},
        {"home/.config/git/ignore": "**/sub/d/x.py\n"},
        {"home/.config/git/ignore": "**/s?b/d/x.py\n"},
        {"home/.config/git/ignore": "x.log\nbuild/\n"},
        {"home/.gitconfig": "[core]\n\texcludesFile = ~/no\n", "home/no": "d/x.py\n"},
    ],
    ids=["anchored", "of-no-file", "anywhere", "wildcard", "not-anchored", "configured"],
)
def test_a_global_ignore_file_is_read_as_git_reads_it_from_any_folder(tmp_path, monkeypatch, files):
    repository(tmp_path, monkeypatch, files)
    command = ["git", "ls-files", "--others", "--exclude-standard", "--", "sub"]
    kept = subprocess.run(command, cwd=tmp_path / "repo", capture_output=True, text=True, check=True).stdout.split()
    for cwd, folder in (("repo", "sub"), ("repo/sub", ".")):
        read = chosen_by_ripgrep(monkeypatch, tmp_path / cwd, [folder])
        assert [os.path.relpath(tmp_path / cwd / file, tmp_path / "repo").replace(os.sep, "/") for file in read] == kept


def test_a_hint_in_a_folder_of_a_repository_names_no_ignored_file(tmp_path, monkeypatch):
    files = {"repo/.gitignore": "sub/d/x.py\nsub/d/x.rb\n", "repo/sub/a.py": "# plane\n"}
    files["repo/sub/d/x.py"] = "def planes():\n    pass\n# plane\n"
    files["repo/sub/d/x.rb"] = "# plane\n"
    repository(tmp_path, monkeypatch, files)
    out = readdef("plane", "sub", cwd=tmp_path / "repo").stdout
    assert out == "readdef: not found: plane; the word is at sub/a.py:1\n"


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs a folder that cannot be listed")
def test_ripgrep_does_not_look_beside_the_folder_it_chooses_from(tmp_path, monkeypatch):
    repository(tmp_path, monkeypatch, {})
    (tmp_path / "repo" / "other").chmod(0)  # ripgrep would fail here
    try:
        assert chosen_by_ripgrep(monkeypatch, tmp_path / "repo", ["sub"]) == ["sub/a.py", "sub/d/x.py"]
    finally:
        (tmp_path / "repo" / "other").chmod(0o755)


# Each run adds its targets to a log. AFTER may then change the status lines, in `err`.
LOGGED = (
    "import os, subprocess, sys\nargs = sys.argv[sys.argv.index('--') + 1:]\n"
    "with open(%r, 'a') as log:\n    print(*args, file=log)\n"
    "r = subprocess.run([%r, *sys.argv[1:]], capture_output=True, text=True, check=False)\n"
    "err = r.stderr\n%s\nsys.stderr.write(err)\nsys.stdout.write(r.stdout)\nsys.exit(r.returncode)\n"
)


MACRO_HIDES = "void %s() LOCKS_EXCLUDED(mu_) {\n}\n"


def logged(tmp_path, after=""):
    """An `ast-grep` that logs each run, then the real one: the folder it is in, and a reader of the runs."""
    (tmp_path / "bin").mkdir()
    log = tmp_path / "bin" / "log"
    stand_in(tmp_path / "bin", LOGGED % (str(log), shutil.which("ast-grep"), after))

    def runs():
        lines = log.read_text().splitlines()
        log.unlink()
        return [[os.path.basename(target) for target in line.split()] for line in lines]

    return "%s%s%s" % (tmp_path / "bin", os.pathsep, os.environ["PATH"]), runs


@needs_scripts
def test_c_files_that_are_known_and_their_pieces_are_read_in_one_run(tmp_path):
    path, runs = logged(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.c").write_text(MACRO_HIDES % "f")
    (tmp_path / "src" / "b.h").write_text(MACRO_HIDES % "f")
    expected = "".join(block("src/" + name, MACRO_HIDES % "f", 1, 2) for name in ("a.c", "b.h"))
    done = readdef("f", "src/a.c", "src/b.h", cwd=tmp_path, path=path)
    assert (done.returncode, done.stdout, done.stderr) == (0, expected, "")
    # A piece has its file's language: C, and C++ for a header.
    assert runs() == [["a.c", "b.h", "0.c", "1.cc"]]


@needs_scripts
def test_a_folder_is_read_in_one_run_unless_ast_grep_walks_it(tmp_path):
    path, runs = logged(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.cc").write_text(MACRO_HIDES % "f")
    expected = block("src/a.cc", MACRO_HIDES % "f", 1, 2)
    done = readdef("f", "src", cwd=tmp_path, path=path)
    assert (done.returncode, done.stdout, done.stderr) == (0, expected, "")
    assert runs() == [["a.cc", "0.cc"]]
    # Spelled as ast-grep spells it, also when only the cleaned piece has the whole block.
    done = readdef("f", ".", cwd=tmp_path, path=path)
    assert (done.returncode, done.stdout, done.stderr) == (0, expected, "")
    assert runs() == [["a.cc", "0.cc"]]


@needs_scripts
def test_a_walked_folder_has_its_pieces_read_in_a_second_run(tmp_path):
    _, runs = logged(tmp_path)
    (tmp_path / "bin" / "rg").write_text("#!%s\nimport sys\nsys.exit(2)\n" % sys.executable)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.cc").write_text(MACRO_HIDES % "f")
    (tmp_path / "b.cc").write_text(MACRO_HIDES % "f")
    done = readdef("f", "src", "b.cc", cwd=tmp_path, path=tmp_path / "bin")
    expected = "".join(block(name, MACRO_HIDES % "f", 1, 2) for name in ("b.cc", "src/a.cc"))
    assert (done.returncode, done.stdout, done.stderr) == (0, expected, "")
    # Also a named file waits: the list of the folder's files is not known before the first run.
    first, second = runs()
    assert (sorted(first), sorted(second)) == (["b.cc", "src"], ["0.cc", "1.cc"])


@needs_scripts
def test_a_large_c_file_is_cleaned_after_ast_grep_has_read_it(tmp_path):
    path, runs = logged(tmp_path)
    source = MACRO_HIDES % "f" + ("// " + "x" * 996 + "\n") * 3_100  # over 3 MB, few enough lines to be read
    (tmp_path / "a.cc").write_text(source)
    done = readdef("f", "a.cc", cwd=tmp_path, path=path)
    assert (done.returncode, done.stdout, done.stderr) == (0, block("a.cc", source, 1, 2), "")
    assert runs() == [["a.cc"], ["0.cc"]]


@needs_scripts
def test_a_file_without_a_status_line_of_its_own_gives_nothing_from_its_cleaned_read(tmp_path):
    # Any appliedRuleCount: the -error rules ride along in a small search and count too.
    after = (
        "import re\n"
        "err = re.sub(r'\\|file\\|a\\.cc: language=Cpp,appliedRuleCount=\\d+',"
        " '|file|a.cc: skipped=fileTooLarge', err)"
    )
    path, runs = logged(tmp_path, after)
    for name in ("a.cc", "b.cc"):
        (tmp_path / name).write_text(MACRO_HIDES % "f")
    done = readdef("f", "a.cc", "b.cc", cwd=tmp_path, path=path)
    said = "readdef: not searched: a.cc (fileTooLarge)\n"
    assert (done.returncode, done.stdout, done.stderr) == (0, said + block("b.cc", MACRO_HIDES % "f", 1, 2), "")
    assert runs()[0] == ["a.cc", "b.cc", "0.cc", "1.cc"]


@needs_scripts
def test_the_status_lines_of_the_pieces_are_not_shown(tmp_path):
    # As ast-grep writes them when another thread prints an error in the middle of one.
    after = (
        "cut = 'ERROR: walled: Permission denied (os error 13)\\n'\n"
        "for n, piece in enumerate(a for a in args if a.endswith('0.cc')):\n"
        "    err += 'sg: entity|file|' + piece[:-2] + cut + 'cc: skipped=fileTooLarge\\n'"
    )
    path, runs = logged(tmp_path, after)
    (tmp_path / "a.cc").write_text(MACRO_HIDES % "f")
    done = readdef("f", "a.cc", cwd=tmp_path, path=path)
    said = "readdef: not searched: walled: Permission denied (os error 13)\n"
    assert (done.returncode, done.stdout, done.stderr) == (0, said + block("a.cc", MACRO_HIDES % "f", 1, 2), "")
    assert len(runs()) == 1


@needs_scripts
def test_a_file_that_crashes_the_one_run_does_not_lose_the_pieces_of_the_others(tmp_path):
    crashing(tmp_path / "bin", tmp_path / "log")
    # A comment is spaces in a piece: only the file itself crashes ast-grep.
    (tmp_path / "a.cc").write_text("// crash_marker\n" + MACRO_HIDES % "f")
    (tmp_path / "b.cc").write_text(MACRO_HIDES % "g")
    done = readdef("f,g", "a.cc", "b.cc", cwd=tmp_path, path=tmp_path / "bin")
    said = "readdef: not searched: a.cc (%s)\n" % CRASHED
    said += "readdef: not found: f (1 file was not searched); the word is at a.cc:2\n"
    said += "a.cc:2:%s\n" % MACRO_HIDES.split("\n", maxsplit=1)[0] % "f"
    assert (done.returncode, done.stdout, done.stderr) == (0, said + block("b.cc", MACRO_HIDES % "g", 1, 2), "")


@needs_scripts
def test_a_folder_that_ast_grep_gets_whole_and_crashes_on_is_not_searched_and_no_git_is_run(tmp_path):
    log, ran = tmp_path / "log", tmp_path / "ran"
    path = str(crashing(tmp_path / "bin", log))
    git = tmp_path / "bin" / "git"
    git.write_text("#!%s\nopen(%r, 'w')\n" % (sys.executable, str(ran)))
    git.chmod(0o755)
    tree(tmp_path, {"src/a.py": DEFINITION, "src/bad.py": b"# crash_marker\n"})
    (tmp_path / ".git").mkdir()
    walking_rg(tmp_path / "bin")
    path += os.pathsep + os.environ["PATH"]
    done = readdef("plain", "src", cwd=tmp_path, path=path)
    expected = NOT_LISTED % "src" + "readdef: not found: plain (a folder was not searched)\n"
    assert (done.returncode, done.stdout, done.stderr) == (2, expected, "")
    assert set(log.read_text().split()) == {"src", os.devnull}
    assert not ran.exists()


@needs_scripts
def test_when_every_folder_crashes_ast_grep_none_is_left_out(tmp_path):
    path = walking_rg(crashing(tmp_path / "bin", tmp_path / "log"))
    folders = [str(n) for n in range(120)]
    tree(tmp_path, {folder + "/a.py": b"# crash_marker\n" for folder in folders})
    done = readdef("plain", *folders, cwd=tmp_path, path=path)
    # A folder that is alone after the splits is reported by itself, the others in groups.
    counts = re.findall(r"(?m)^readdef: not searched: (?:(\d+) files, such as )?\d+", done.stdout)
    assert (done.returncode, sum(int(n or 1) for n in counts)) == (2, 120)


@needs_scripts
def test_of_several_folders_only_those_that_crash_ast_grep_are_not_searched(tmp_path):
    path = walking_rg(crashing(tmp_path / "bin", tmp_path / "log"))
    for folder in ("one", "two"):
        tree(tmp_path, {folder + "/a.py": b"# crash_marker\n"})
    tree(tmp_path, {"three/a.py": DEFINITION})
    done = readdef("plain,nothing", "one", "two", "three", cwd=tmp_path, path=path)
    said = NOT_LISTED % "one" + NOT_LISTED % "two"
    said += "readdef: not found: nothing (2 folders were not searched)\n"
    assert (done.returncode, done.stdout, done.stderr) == (0, said + block("three/a.py", DEFINITION.decode(), 1, 2), "")


@needs_scripts
def test_only_the_files_that_hold_a_name_as_a_word_are_read_again(tmp_path):
    log = tmp_path / "roots"
    real = shutil.which("ast-grep")
    stand_in(
        tmp_path,
        "import json, os, subprocess, sys\ndone = subprocess.run([%r, *sys.argv[1:]], capture_output=True)\n"
        "with open(%r, 'a') as log:\n    for m in json.loads(done.stdout):\n"
        "        if m['ruleId'].endswith('-file'):\n            print(os.path.basename(m['file']), file=log)\n"
        "sys.stdout.buffer.write(done.stdout)\nsys.stderr.buffer.write(done.stderr)\nsys.exit(done.returncode)\n"
        % (real, str(log)),
    )
    words = {"start": "Foo x;", "end": "int x = Foo", "destructor": "A::~Foo() {}\n", "scope": "int Foo::n = 1;\n"}
    words |= {"only": "Foo", "call": "int n = (Foo);\n"}
    parts = {"longer": "int FooBar;\n", "tail": "int xFoo;\n", "digit": "int Foo1;\n"}
    parts |= {"underscore": "int _Foo, Foo_;\n", "dollar": "int $Foo, Foo$;\n"}
    tree(tmp_path, {"src/%s.cc" % name: text.encode() for name, text in {**words, **parts}.items()})
    done = readdef("Foo", "src", cwd=tmp_path, path=walking_rg(tmp_path))
    assert done.returncode in (0, 1)
    assert sorted(log.read_text().split()) == sorted(name + ".cc" for name in words)


@pytest.mark.skipif(sys.platform == "win32", reason="needs a line break in a file name")
@pytest.mark.parametrize(
    "case",
    [
        ("a\nb.cc", b"void plain() LOCKS(mu) {\n}\n", 0, ""),
        ("a\n(b).cc", b"int other;\n", 1, ""),
        ("a\nb.py", b"other = 1\n", 1, ""),
        ("a\nb.py", b"", 1, ""),
        ("a\nb.py", b"# \xe9\n", 2, "readdef: not searched: a\nb.py (invalidUtf8)\n"),
        ("a\nb.txt", b"plain", 2, "readdef: not searched: a\nb.txt (file type not covered)\n"),
    ],
    ids=["found", "cpp-without", "python-without", "empty", "not-utf8", "no-rule"],
)
@pytest.mark.parametrize("way", ["", "./", ".//./", "sub/../", "./sub/..//", "ABSOLUTE/sub/../"])
def test_a_named_file_with_a_line_break_in_its_name_is_reported_as_any_other(tmp_path, case, way):
    file, data, code, why = case
    (tmp_path / "sub").mkdir()
    (tmp_path / file).write_bytes(data)
    path = way.replace("ABSOLUTE", str(tmp_path)) + file
    done = readdef("plain", path, cwd=tmp_path)
    assert (done.returncode, done.stderr) == (code, "")  # a line break in the path makes no line a result
    if code == 0:
        assert done.stdout.endswith(f"{file}:1-2\n1:void plain() LOCKS(mu) {{\n2:}}\n")
    else:
        assert done.stdout == why.replace(file, path) + "readdef: not found: plain\n"
