"""readdef: REF:path reads a file as it is at a git revision."""

import os
import shutil
import signal
import subprocess
import sys
import textwrap

import pytest
from helpers import (
    DEFINITION,
    PAIR,
    READDEF,
    ROOT,
    SERVER,
    Client,
    answer,
    block,
    capped,
    core,
    git,
    patched,
    readdef,
    real_rg,
    write,
)

CHANGED = "def one():\n    return 1\n\n\ndef two():\n    return 2\n"


@pytest.fixture
def repo(tmp_path):
    """A git repository with src/a.py holding PAIR, committed, then changed to CHANGED and committed again."""
    folder = tmp_path / "repo"
    folder.mkdir()
    git(folder, "init", "-q")
    git(folder, "config", "user.email", "test@example.com")
    git(folder, "config", "user.name", "test")
    (folder / "src").mkdir()
    (folder / "src" / "a.py").write_text(PAIR)
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "initial")
    (folder / "src" / "a.py").write_text(CHANGED)
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "change")
    return folder


def test_ref_path_prints_the_file_at_the_revision(repo):
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert (code, out) == (0, block("HEAD:src/a.py", CHANGED, 1, 6))


def test_ref_path_at_an_older_revision(repo):
    code, out = answer("HEAD~1:src/a.py", cwd=repo)
    assert (code, out) == (0, block("HEAD~1:src/a.py", PAIR, 1, 6))


def test_ref_path_line_prints_the_definition_around_the_line(repo):
    code, out = answer("HEAD:src/a.py:5", cwd=repo)
    assert (code, out) == (0, block("HEAD:src/a.py", CHANGED, 5, 6))


def test_ref_path_range_prints_the_lines(repo):
    code, out = answer("HEAD:src/a.py:1-2", cwd=repo)
    assert code == 0
    assert out.startswith("== HEAD:src/a.py:1-2\n1:def one():\n2:    return 1\n")


def test_name_lookup_in_a_file_at_a_revision(repo):
    code, out = answer("two", "HEAD:src/a.py", cwd=repo)
    assert (code, out) == (0, block("HEAD:src/a.py", CHANGED, 5, 6))


def test_outline_of_a_file_at_a_revision(repo):
    code, out = answer("--outline", "HEAD:src/a.py", cwd=repo)
    assert code == 0
    assert out.startswith("== HEAD:src/a.py\n1-2 def one():\n5-6 def two():\n"), out
    assert "readdef-rev-" not in out  # no temporary path leaks into the output


def test_ref_dot_path_is_relative_to_the_current_folder(repo):
    code, out = answer("HEAD:./a.py", cwd=repo / "src")
    assert (code, out) == (0, block("HEAD:./a.py", CHANGED, 1, 6))


def test_ref_path_from_the_repository_root(repo):
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code == 0
    assert out.startswith("== HEAD:src/a.py:")


def test_unknown_revision_with_a_path_spelling_exits_2(repo):
    code, out = answer("NOSUCH:src/a.py", cwd=repo)
    assert (code, out) == (2, "readdef: unknown revision: NOSUCH\n")


def test_path_not_in_the_revision_exits_2(repo):
    code, out = answer("HEAD:nonexistent.py", cwd=repo)
    assert (code, out) == (2, "readdef: nonexistent.py is not in HEAD\n")


def test_not_a_git_repository_exits_2(tmp_path):
    (tmp_path / "a.py").write_text(DEFINITION.decode())
    code, out = answer("HEAD:a.py", cwd=tmp_path)
    assert (code, out) == (2, "readdef: not a git repository\n")


def test_git_missing_exits_2(repo, tmp_path, monkeypatch):
    # A PATH with rg but without git
    bindir = tmp_path / "bin"
    bindir.mkdir()
    bindir = real_rg(bindir)
    monkeypatch.setenv("PATH", str(bindir))
    done = readdef("HEAD:src/a.py", cwd=repo, path=bindir)
    assert (done.returncode, done.stdout) == (2, "readdef: git is not found on PATH\n")


def test_a_ref_starting_with_a_dash_is_an_option_not_a_ref(repo):
    # An argument starting with - is read as an option, never as a REF:path
    done = readdef("-foo:src/a.py", cwd=repo)
    said = "readdef: no such file or directory: -foo:src/a.py; same name: src/a.py\n"
    assert (done.returncode, done.stdout) == (2, said)


def test_a_path_starting_with_a_dash_is_refused(repo):
    code, out = answer("HEAD:-foo.py", cwd=repo)
    assert code == 2
    assert "may not start with '-'" in out


def test_an_existing_file_with_a_colon_keeps_its_meaning(repo):
    (repo / "HEAD:a.py").write_text(DEFINITION.decode())
    code, out = answer("HEAD:a.py", cwd=repo)
    assert (code, out) == (0, block("HEAD:a.py", DEFINITION.decode(), 1, 2))


def test_a_windows_drive_letter_is_not_a_ref(repo):
    code, out = answer("C:\\foo.py", cwd=repo)
    assert code == 2
    assert "unknown revision" not in out
    assert "not a git repository" not in out


def test_a_double_colon_name_is_not_a_ref(repo):
    code, out = answer("Class::method", cwd=repo)
    assert code == 1  # not found, not a git error
    assert "unknown revision" not in out


def test_a_bare_word_after_the_colon_without_a_path_spelling_falls_through(repo):
    # foo:bar: 'bar' has no /, no known suffix, no leading ./ — not clearly a git reference
    code, out = answer("foo:bar", cwd=repo)
    assert code == 2
    assert "unknown revision" not in out


def test_the_pattern_after_dash_e_is_not_a_ref(repo):
    code, out = answer("-e", "one", "HEAD:src/a.py", cwd=repo)
    assert code == 0
    assert out.startswith("== HEAD:src/a.py:")


def test_several_ref_arguments(repo):
    code, out = answer("HEAD:src/a.py", "HEAD~1:src/a.py", cwd=repo)
    assert code == 0
    assert "== HEAD:src/a.py:" in out
    assert "== HEAD~1:src/a.py:" in out


def test_ref_path_with_a_name_and_a_range(repo):
    code, out = answer("one", "HEAD:src/a.py:1-2", cwd=repo)
    expected = block("HEAD:src/a.py", CHANGED, 1, 2) + block("src/a.py", CHANGED, 1, 2)
    assert (code, out) == (0, expected)


def test_no_temporary_path_in_the_output(repo):
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code == 0
    assert "readdef-rev-" not in out
    assert "blob0." not in out


def test_the_temp_folder_is_removed_after_the_call(repo, tmp_path, monkeypatch):
    own = tmp_path / "temp"  # a folder of its own: tests that run side by side make theirs in the shared one
    own.mkdir()
    monkeypatch.setenv("TMPDIR", str(own))
    code, _ = answer("HEAD:src/a.py", cwd=repo)
    assert code == 0 and not list(own.glob("readdef-rev-*"))  # no folder left behind


def test_ref_path_at_a_revision_with_a_markdown_file(repo):
    (repo / "README.md").write_text("# Title\n\nSome text.\n\n## Section\n\nMore text.\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "add readme")
    code, out = answer("HEAD:README.md", cwd=repo)
    assert code == 0
    assert out.startswith("== HEAD:README.md:")


def test_ref_path_line_in_a_markdown_file_at_a_revision(repo):
    (repo / "README.md").write_text("# Title\n\nSome text.\n\n## Section\n\nMore text.\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "add readme")
    code, out = answer("HEAD:README.md:4", cwd=repo)
    assert code == 0
    assert "HEAD:README.md" in out


@pytest.mark.parametrize("heading", ["## Setup: a/b", "# Note: see x.py"])
def test_a_heading_with_a_colon_is_not_a_ref(repo, heading):
    (repo / "README.md").write_text(f"{heading}\n\ntext\n")
    code, out = answer(heading, "README.md", cwd=repo)
    assert (code, out) == (0, block("README.md", f"{heading}\n\ntext\n", 1, 3))


@pytest.mark.parametrize(
    ("argument", "said"),
    [
        ("std:a/b", "readdef: no such file or directory: std:a/b"),
        ("node:fs/promises", "readdef: no such file or directory: node:fs/promises"),
        ("http://x.y/z.py", "readdef: no such file or directory: http://x.y/z.py"),
    ],
)
def test_a_colon_argument_that_is_no_revision_does_not_stop_the_call(repo, argument, said):
    code, out = answer(argument, "src/a.py", cwd=repo)
    assert (code, out) == (0, f"{said}\n" + block("src/a.py", CHANGED, 1, 6))


@pytest.mark.parametrize("flags", [[], ["--outline"], ["--callers", "one"], ["-e", "x"], ["one"]])
def test_an_unknown_revision_is_said_in_every_mode(repo, flags):
    code, out = answer(*flags, "NOSUCH:src/a.py", cwd=repo)
    assert (code, out) == (2, "readdef: unknown revision: NOSUCH\n")


@pytest.mark.parametrize("alias", ["-e", "--grep", "--around", "--containing"])
def test_the_text_after_an_alias_of_dash_e_is_not_a_ref(repo, alias):
    (repo / "notes.md").write_text("# T\n\nsee HEAD:src/a.py here\n")
    code, out = answer(alias, "HEAD:src/a.py", "notes.md", cwd=repo)
    assert code == 0
    assert "3:see HEAD:src/a.py here\n" in out, out


@pytest.mark.parametrize(
    ("argument", "said"),
    [
        ("HEAD:src", "readdef: src is a folder in HEAD: a REF:path takes one file\n"),
        ("HEAD:src/*.py", "readdef: src/*.py is not in HEAD (a REF:path takes one file, not a glob)\n"),
    ],
)
def test_a_ref_path_that_is_not_one_file_says_so(repo, argument, said):
    assert answer(argument, cwd=repo) == (2, said)


def test_the_working_file_of_a_ref_path_is_not_outside_the_given_paths(repo):
    calls = "def helper():\n    pass\n\n\ndef user():\n    helper()\n"
    (repo / "src" / "a.py").write_text(calls)
    git(repo, "commit", "-q", "-am", "calls")
    code, out = answer("--callers", "helper", "HEAD:src/a.py", cwd=repo)
    assert (code, out) == (0, block("HEAD:src/a.py", calls, 5, 6))
    (repo / "other.py").write_text(calls)
    _, out = answer("--callers", "helper", "HEAD:src/a.py", cwd=repo)
    assert "in 1 file, such as other.py (not printed)" in out


@pytest.mark.skipif(os.name != "posix", reason="the working folder is removed")
def test_a_ref_path_from_a_deleted_working_folder_names_the_path(repo):
    gone = repo / "gone"
    gone.mkdir()
    program = "import os, sys; os.rmdir(os.getcwd()); os.execv(sys.executable, [sys.executable, *sys.argv[1:]])"
    done = subprocess.run(
        [sys.executable, "-c", program, str(READDEF), "HEAD:src/a.py"],
        cwd=gone,
        capture_output=True,
        text=True,
        check=False,
    )
    said = "readdef: the working folder is gone, so HEAD:src/a.py cannot be read\n"
    assert (done.returncode, done.stdout) == (2, said)


@pytest.mark.skipif(os.name != "posix", reason="TMPDIR decides where a temporary folder is made")
def test_a_temporary_folder_that_cannot_be_made_is_said(repo, tmp_path, monkeypatch):
    refuse = "import os, sys\n"
    refuse += "real = os.mkdir\ndef mkdir(path, *args):\n    if os.path.basename(path).startswith('readdef-rev-'):\n"
    refuse += "        raise PermissionError(13, 'Permission denied')\n    real(path, *args)\n"
    refuse += "os.mkdir = mkdir"
    done = patched(refuse, "HEAD:src/a.py", cwd=repo)
    assert (done.returncode, done.stdout) == (2, "readdef: cannot write the blob of HEAD:src/a.py: Permission denied\n")


@pytest.mark.parametrize("cap", [1500, 5000])
@pytest.mark.parametrize("args", [("-e", "return"), ("-e", "return", "--names"), ("f*",), ()], ids=str)
def test_the_limit_counts_the_ref_path_that_is_printed(repo, args, cap, monkeypatch):
    # The spelling REF:path is far longer than the name of the temporary file that holds the blob.
    folder = repo / "src" / ("some_folder_with_a_long_name_" * 3) / ("another_folder_with_a_long_name_" * 3)
    folder.mkdir(parents=True)
    (folder / "b.py").write_text("".join("def f%d():\n    return %d\n\n\n" % (n, n) for n in range(150)))
    git(repo, "config", "core.longpaths", "true")  # git on Windows stops at 260 characters without it
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "long path")
    spec = "HEAD:" + (folder / "b.py").relative_to(repo).as_posix()
    code, out = capped(*args, spec, cwd=repo, cap=cap, monkeypatch=monkeypatch)
    assert code == 0 and len(out) <= cap and spec in out, (len(out), out)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows ends a process that is sent SIGTERM")
def test_a_signal_as_the_folder_for_a_revision_is_made_leaves_nothing(repo, tmp_path, monkeypatch):
    temporary = tmp_path / "tmp"
    temporary.mkdir()
    monkeypatch.setenv("TMPDIR", str(temporary))
    signalled = "import os, signal, sys\nreal = os.mkdir\ndef mkdir(path, *args):\n    real(path, *args)\n"
    signalled += (
        "    if os.path.basename(path).startswith('readdef-rev-'):\n        os.kill(os.getpid(), signal.SIGTERM)\n"
    )
    signalled += "os.mkdir = mkdir"
    done = patched(signalled, "HEAD:src/a.py", cwd=repo)
    assert (done.returncode, done.stdout, done.stderr) == (128 + signal.SIGTERM, "", "")
    assert list(temporary.iterdir()) == []


@pytest.mark.skipif(sys.platform == "win32", reason="Windows ends a process that is sent SIGTERM")
def test_a_signal_as_the_folder_for_a_revision_is_removed_leaves_nothing(repo, tmp_path, monkeypatch):
    temporary = tmp_path / "tmp"
    temporary.mkdir()
    monkeypatch.setenv("TMPDIR", str(temporary))
    signalled = "import os, shutil, signal\nreal = shutil.rmtree\ndef rmtree(path, *args, **kwargs):\n"
    signalled += (
        "    if os.path.basename(path).startswith('readdef-rev-'):\n        os.kill(os.getpid(), signal.SIGTERM)\n"
    )
    signalled += "    real(path, *args, **kwargs)\nshutil.rmtree = rmtree"
    done = patched(signalled, "HEAD:src/a.py", cwd=repo)
    assert (done.returncode, done.stderr) == (128 + signal.SIGTERM, "")
    assert list(temporary.iterdir()) == []


# A call that has noted both kinds of temporary file that Windows needs, and gets SIGTERM as the first is removed.
REMOVING = """
import os, signal, sys
sys.path.insert(0, sys.argv[1])
import readdef_core as core

def held(request, cap):
    for name in ("config", "rules"):
        open(name, "w").close()
    core.CALL.no_config.append("config")
    core.CALL.rule_files["text"] = "rules"
    return 0

def remove(path):
    os.remove = real
    os.kill(os.getpid(), signal.SIGTERM)
    real(path)

real, os.remove, core.held = os.remove, remove, held
signal.signal(signal.SIGTERM, core.stop)
core.answer(core.Request(["x"]))
"""


@pytest.mark.skipif(sys.platform == "win32", reason="Windows ends a process that is sent SIGTERM")
def test_a_signal_as_a_temporary_file_is_removed_leaves_nothing(tmp_path):
    command = [sys.executable, "-I", "-c", REMOVING, str(ROOT / "src")]
    done = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True, check=False, timeout=60)
    assert (done.returncode, done.stderr) == (128 + signal.SIGTERM, "")
    assert list(tmp_path.iterdir()) == []


def test_a_call_removes_its_temporary_files_once(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    module = core()
    real, runs = module.clear_temporary, []
    monkeypatch.setattr(module, "clear_temporary", lambda: runs.append(real()))
    assert answer("plain", "a.py", cwd=tmp_path, module=module)[0] == 0
    assert len(runs) == 1


def loose_object(repo, spec):
    """The file of the object that `spec` names, made writable."""
    name = git(repo, "rev-parse", spec).stdout.strip()
    file = repo / ".git" / "objects" / name[:2] / name[2:]
    file.chmod(0o644)
    return file


def cannot_open(why):
    return "readdef: git cannot open the repository for HEAD:src/a.py: %s\n" % why


def test_a_repository_of_another_owner_says_so(repo, monkeypatch):
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    # No safe.directory of the user's or the machine's: CI runners set `*`, in the one or the other.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code == 2 and out.startswith(cannot_open("detected dubious ownership in repository at ").rstrip("\n")), out


@pytest.mark.parametrize(
    "settings",
    [
        {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory", "GIT_CONFIG_VALUE_0": "*"},
        {"GIT_CONFIG_PARAMETERS": "'safe.directory'='*'"},
    ],
    ids=["count", "parameters"],
)
def test_a_safe_directory_set_in_the_environment_counts(repo, monkeypatch, settings):
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code == 0 and out.startswith("== HEAD:src/a.py"), out


# git 2.56 names the .git file that leads nowhere, the versions before it the folder that the file names.
LOST = ("not a git repository: /nonexistent/x", "gitfile does not point to a valid repository: ")


@pytest.mark.parametrize(
    ("text", "reasons"),
    [("gitdir: /nonexistent/x\n", LOST), ("nonsense\n", ("invalid gitfile format: ",))],
    ids=["lost", "garbage"],
)
def test_a_broken_git_file_says_why(tmp_path, text, reasons):
    (tmp_path / ".git").write_text(text)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text(PAIR)
    code, out = answer("HEAD:src/a.py", cwd=tmp_path)
    assert code == 2 and out.startswith(tuple(cannot_open(why).rstrip("\n") for why in reasons)), out


@pytest.mark.parametrize(
    ("spec", "start"),
    [
        ("HEAD", "readdef: git cannot open the repository for HEAD:src/a.py: "),
        ("HEAD:src/a.py", "readdef: cannot read HEAD:src/a.py: "),
    ],
    ids=["commit", "blob"],
)
def test_a_corrupt_object_is_not_called_an_unknown_revision(repo, spec, start):
    loose_object(repo, spec).write_bytes(b"nonsense")
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code == 2 and out.startswith(start) and out.count("\n") == 1, out


def test_a_bare_repository_is_read(repo, tmp_path):
    git(tmp_path, "clone", "-q", "--bare", str(repo), "bare.git")
    assert answer("HEAD:src/a.py", cwd=tmp_path / "bare.git") == (0, block("HEAD:src/a.py", CHANGED, 1, 6))
    said = "readdef: cannot read HEAD:./a.py: relative path syntax can't be used outside working tree\n"
    assert answer("HEAD:./a.py", cwd=tmp_path / "bare.git") == (2, said)


def test_a_path_above_the_repository_is_outside_it(repo):
    assert answer("HEAD:../a.py", cwd=repo) == (2, "readdef: ../a.py is outside the repository\n")


def test_git_dir_and_work_tree_name_the_repository_of_a_folder_that_is_in_none(repo, tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_DIR", str(repo / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(repo))
    (tmp_path / "elsewhere").mkdir()
    assert answer("HEAD:src/a.py", cwd=tmp_path / "elsewhere") == (0, block("HEAD:src/a.py", CHANGED, 1, 6))


def test_git_dir_does_not_count_in_a_folder_of_a_repository(repo, tmp_path, monkeypatch):
    other = tmp_path / "other"
    other.mkdir()
    git(other, "init", "-q")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    assert answer("HEAD:src/a.py", cwd=repo) == (0, block("HEAD:src/a.py", CHANGED, 1, 6))


@pytest.mark.parametrize("argument", ["HEAD:Makefile", "main:Makefile:3"])
@pytest.mark.parametrize("without", ["repository", "git"])
def test_a_ref_and_a_name_without_a_suffix_says_why_it_is_not_read(repo, tmp_path, monkeypatch, without, argument):
    folder, said = repo, "readdef: git is not found on PATH\n"
    if without == "repository":
        folder, said = tmp_path / "plain", "readdef: not a git repository\n"
        folder.mkdir()
    else:
        (tmp_path / "bin").mkdir()
        monkeypatch.setenv("PATH", str(real_rg(tmp_path / "bin")))
    done = readdef(argument, cwd=folder, path=os.environ["PATH"])
    assert (done.returncode, done.stdout) == (2, said)


def test_the_server_says_why_a_ref_is_not_read(tmp_path):
    client = Client(SERVER, tmp_path)
    try:
        assert client.call({"names": ["HEAD:Makefile"]}) == ("readdef: not a git repository\n", True)
    finally:
        client.close()


def test_a_bare_name_takes_no_start_of_a_heading_at_a_revision_whose_definitions_are_not_searched(repo):
    (repo / "s.md").write_text("## two load\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "notes")
    code, out = answer("two", "HEAD:s.md", cwd=repo)
    assert code == 1 and out.startswith("readdef: not found: two") and "==" not in out
    assert answer("## two", "HEAD:s.md", cwd=repo)[1].startswith("== HEAD:s.md:1-1 (## two: taken as")


THREE = "def one():\n    return 3\n\n\ndef two():\n    return 4\n"  # the functions of `here`, unlike those of `repo`


@pytest.fixture
def here(tmp_path, repo):
    """A working folder in a repository of its own, beside `repo`, with its src/a.py and a src/own.py."""
    folder = write(tmp_path / "here", {"src/a.py": THREE, "src/own.py": PAIR})
    git(folder, "init", "-q")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "initial")
    return folder


@pytest.mark.parametrize("server", ["plain", "repo"])
def test_the_server_reads_a_heading_that_is_spelled_as_a_ref_path(repo, tmp_path, server):
    notes = "# R\n\n## main: setup\n\nhow\n\n## v1.2: Fixes\n\n- f\n"
    write(repo, {"README.md": notes})
    git(repo, "checkout", "-q", "-B", "main")
    git(repo, "tag", "v1.2")
    (tmp_path / "plain").mkdir()
    cwd = repo if server == "repo" else tmp_path / "plain"
    readme = f"{repo.as_posix()}/README.md"
    calls = [{"names": [name], "paths": [readme]} for name in ("main: setup", "v1.2: Fixes")]
    for (text, is_error), heading in zip(served(cwd, *calls), ("## main: setup", "## v1.2: Fixes"), strict=True):
        assert not is_error and heading in text, text


@pytest.mark.parametrize("server", ["plain", "repo"])
def test_the_server_reads_no_relative_revision_in_the_repository_of_paths(repo, tmp_path, server):
    write(tmp_path / "plain", {"a.py": PAIR})
    cwd = repo if server == "repo" else tmp_path / "plain"
    git(repo, "mv", "src/a.py", "src/b.py")
    git(repo, "commit", "-q", "-m", "moved")
    text, is_error = served(cwd, {"names": ["one"], "paths": ["HEAD:src", repo.as_posix() + "/src"]})[0]
    if server == "repo":
        assert (text, is_error) == ("readdef: src is a folder in HEAD: a REF:path takes one file\n", True)
    else:
        assert "readdef: not a git repository\n" in text, text


def test_a_file_at_a_revision_with_a_name_after_it(here):
    for spec in ("HEAD:src/a.py:two", "HEAD:./src/a.py:two"):
        assert answer(spec, cwd=here) == (0, block(spec.removesuffix(":two"), THREE, 5, 6))
    code, out = answer("HEAD:src/a.py:one,two", cwd=here)
    assert (code, out) == (0, block("HEAD:src/a.py", THREE, 1, 2) + block("HEAD:src/a.py", THREE, 5, 6))
    code, out = answer("HEAD:src/a.py:nothing", cwd=here)
    assert (code, out) == (1, "readdef: not found: HEAD:src/a.py:nothing\n")


def served(cwd, *calls):
    """The (text, isError) of each of `calls`, in one server that runs in `cwd`."""
    client = Client(SERVER, cwd)
    try:
        return [client.call(arguments) for arguments in calls]
    finally:
        client.close()


@pytest.mark.parametrize("arguments", [["HEAD:my file"], ["-e", "x", "HEAD:my file"]], ids=["plain", "pattern"])
def test_a_missing_file_with_a_space_in_its_name_is_said_so(repo, arguments):
    assert answer(*arguments, cwd=repo) == (2, "readdef: my file is not in HEAD\n")


@pytest.mark.parametrize(
    ("asked", "line"),
    [
        ("HEAD:src", "src is a folder in HEAD: a REF:path takes one file"),
        ("main:app", "app is not in main"),
        ("HEAD:../x.py", "../x.py is outside the repository"),
    ],
    ids=["folder", "like-a-name", "outside"],
)
def test_what_a_revision_lacks_ends_the_call(repo, asked, line):
    git(repo, "branch", "-q", "-f", "main")
    for arguments in ([asked, "one"], ["HEAD:src/a.py:1-2", asked], ["--outline", "HEAD:src/a.py", asked]):
        assert answer(*arguments, cwd=repo) == (2, f"readdef: {line}\n"), arguments


def test_each_file_that_a_revision_lacks_has_its_line(repo):
    lines = "readdef: no1.py is not in HEAD\nreaddef: no2.py is not in HEAD\n"
    assert answer("HEAD:no1.py", "HEAD:no2.py", cwd=repo) == (2, lines)
    assert answer("--outline", "HEAD:no1.py", "HEAD:no2.py", cwd=repo) == (2, lines)
    for arguments in (
        {"locations": ["HEAD:no1.py"], "outline": ["HEAD:no2.py"]},
        {"outline": ["HEAD:no1.py", "HEAD:no2.py"]},
    ):
        assert served(repo, arguments)[0] == (lines, True), arguments


def test_a_markdown_file_is_not_printed_beside_a_missing_path_that_may_be_a_heading(repo):
    write(repo, {"README.md": "# R\n\ntext\n"})
    git(repo, "branch", "-q", "-f", "main")
    assert answer("main:setup", "README.md", cwd=repo) == (2, "readdef: setup is not in main\n")


@pytest.mark.parametrize(
    "arguments",
    [
        {"pattern": "return", "paths": ["HEAD:no1.py", "HEAD:no2.py"]},
        {"names": ["one"], "pattern": "return", "paths": ["HEAD:no1.py", "HEAD:no2.py"]},
    ],
    ids=["alone", "beside-names"],
)
def test_the_server_says_each_file_that_a_revision_lacks_in_a_pattern_call_once(repo, arguments):
    lines = "readdef: no1.py is not in HEAD\nreaddef: no2.py is not in HEAD\n"
    assert served(repo, arguments)[0] == (lines, True)


def test_a_file_without_a_suffix_at_a_revision_with_a_name_after_it(repo):
    script = "#!/usr/bin/env python3\ndef main():\n    pass\n"
    write(repo, {"bin/tool": script})
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "tool")
    (repo / "bin" / "tool").unlink()
    for spec in ("HEAD:bin/tool", "HEAD:./bin/tool"):
        assert answer(f"{spec}:main", cwd=repo) == (0, block(spec, script, 2, 3)), spec
    assert answer("HEAD:bin/tool:nothing", cwd=repo) == (1, "readdef: not found: HEAD:bin/tool:nothing\n")
    absent = (2, "readdef: bin/none is not in HEAD\n")
    assert answer("HEAD:bin/none:main", cwd=repo) == absent
    assert answer("HEAD:bin/none:main", "HEAD:bin/none:helper", "HEAD:bin/none", cwd=repo) == absent
    # a line number before the name is no part of FILE:NAME: bin/tool is not read for main
    code, out = answer("HEAD:bin/tool:3:main", cwd=repo)
    assert code == 2 and "def main" not in out, out


def test_a_missing_file_with_a_suffix_at_a_revision_with_a_name_after_it(repo):
    assert answer("HEAD:none.py:main", cwd=repo) == (2, "readdef: none.py is not in HEAD\n")


def test_a_name_is_not_split_from_an_absolute_path_at_a_revision(repo):
    spec = f"HEAD:{repo.as_posix()}/src/a.py:one"
    code, out = answer(spec, cwd=repo)
    assert code == 2 and "a.py:one" in out and "return" not in out, out


@pytest.fixture
def elsewhere(tmp_path):
    """A second repository, with `lib/only.py` committed, and the repository the calls run in."""
    for name, files in (("here", {"h.py": PAIR}), ("other", {"lib/only.py": PAIR})):
        folder = tmp_path / name
        write(folder, files)
        git(folder, "init", "-q")
        git(folder, "add", "-A")
        git(folder, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "one")
    return tmp_path


@pytest.mark.parametrize("spelled", ["HEAD:lib/only.py", "HEAD:{other}/lib/only.py"])
def test_a_rev_path_of_another_repository_is_read_there(elsewhere, spelled):
    other = elsewhere / "other"
    spelled = spelled.format(other=other)
    code, out = answer(spelled, str(other / "lib"), cwd=elsewhere / "here")
    assert code == 0 and f"== {spelled}" in out and "def one" in out, out


def test_an_absolute_rev_path_needs_no_paths(elsewhere):
    spelled = f"HEAD:{elsewhere / 'other/lib/only.py'}"
    code, out = answer(spelled, cwd=elsewhere / "here")
    assert code == 0 and "def one" in out and "not in HEAD" not in out, out


def test_a_rev_path_that_two_other_repositories_have_differently_is_not_guessed(elsewhere):
    second = elsewhere / "second"
    write(second, {"lib/only.py": CHANGED})
    git(second, "init", "-q")
    git(second, "add", "-A")
    git(second, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "one")
    paths = [str(elsewhere / "other/lib"), str(second / "lib")]
    code, out = answer("HEAD:lib/only.py", *paths, cwd=elsewhere / "here")
    assert code != 0 and "differs between the repositories" in out and "== HEAD:" not in out, out


def old_git(folder, monkeypatch, version="2.39.3"):
    """A git first on PATH that knows no GIT_NO_LAZY_FETCH and says it is `version`; with None, it says what the real
    git says.
    """
    says = f'case "$*" in *--version) echo "git version {version}"; exit;; esac\n' if version else ""
    write(folder, {"git": f'#!/bin/sh\n{says}unset GIT_NO_LAZY_FETCH\nexec "{shutil.which("git")}" "$@"\n'})
    (folder / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")


def with_a_blob_to_fetch(repo, path, ran):
    """`repo` made a partial clone that lacks the blob of `path`, with a config that has git run `touch ran` if it
    fetches it: by a remote, and by a bundle with a hook on the refs that it brings.
    """
    bundle = repo.parent / "all.bundle"
    git(repo, "bundle", "create", str(bundle), "HEAD", "--all")
    hook = repo / ".git/hooks/reference-transaction"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f"#!/bin/sh\ntouch '{ran}'\n")
    hook.chmod(0o755)
    for key in ("core.fsmonitor", "diff.x.textconv", "filter.x.smudge", "filter.x.clean", "core.sshCommand"):
        git(repo, "config", key, f"touch '{ran}'; false")
    (repo / ".gitattributes").write_text("*.py diff=x filter=x\n")
    git(repo, "config", "protocol.ext.allow", "always")
    git(repo, "config", "remote.origin.url", f"ext::touch {ran}")
    git(repo, "config", "remote.origin.promisor", "true")
    git(repo, "config", "extensions.partialClone", "origin")
    git(repo, "config", "fetch.bundleURI", str(bundle))
    blob = git(repo, "rev-parse", f"HEAD:{path}").stdout.strip()
    stored = repo / ".git/objects" / blob[:2] / blob[2:]
    stored.chmod(0o644)  # read-only, which Windows does not remove
    stored.unlink()


@pytest.mark.skipif(sys.platform == "win32", reason="the programs are shell commands")
@pytest.mark.parametrize("old", [False, True])
def test_a_rev_path_of_a_partial_clone_runs_nothing_from_its_config(repo, tmp_path, monkeypatch, old):
    ran = tmp_path / "ran"
    with_a_blob_to_fetch(repo, "src/a.py", ran)
    if old:
        old_git(tmp_path / "shim", monkeypatch)
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code != 0 and not ran.exists(), out
    assert not list(repo.glob(".git/refs/bundles/*")), out


@pytest.mark.skipif(sys.platform == "win32", reason="the programs are shell commands")
@pytest.mark.parametrize("old", [False, True])
def test_reading_another_repository_runs_nothing_from_its_config(elsewhere, monkeypatch, old):
    other, ran = elsewhere / "other", elsewhere / "ran"
    with_a_blob_to_fetch(other, "lib/only.py", ran)
    if old:
        old_git(elsewhere / "shim", monkeypatch)
    code, out = answer(f"HEAD:{other / 'lib/only.py'}", cwd=elsewhere / "here")
    assert code != 0 and not ran.exists(), out
    assert not list(other.glob(".git/refs/bundles/*")), out


def committed(folder, files):
    write(folder, files)
    git(folder, "init", "-q")
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "one")
    return folder


@pytest.mark.parametrize("asked", ["paths", "within", "glob", "line", "relative", "name", "glob line"])
def test_a_rev_path_that_a_repository_of_paths_has_differently_is_not_read(tmp_path, asked):
    here = committed(tmp_path / "here", {"lib/only.py": PAIR})
    other = committed(tmp_path / "other", {"lib/only.py": CHANGED})
    args = {
        "paths": [str(other / "lib")],
        "within": [],
        "glob": [f"{other}/lib/*.py"],
        "line": [f"{other}/lib/only.py:1"],
        "relative": ["../other/lib/only.py:1-2"],
        "name": [f"{other}/lib/only.py:one"],
        "glob line": [f"{other}/lib/*.py:1"],
    }[asked]
    words = {"within": [str(other / "lib")]} if asked == "within" else {}
    code, out = answer("HEAD:lib/only.py:1", *args, cwd=here, **words)
    assert code == 2 and "differs between the repositories" in out and "def one" not in out, out


def test_a_rev_path_that_both_repositories_have_the_same_is_read_here(tmp_path):
    here = committed(tmp_path / "here", {"lib/only.py": PAIR})
    other = committed(tmp_path / "other", {"lib/only.py": PAIR})
    code, out = answer("HEAD:lib/only.py", str(other / "lib"), cwd=here)
    assert code == 0 and "== HEAD:lib/only.py" in out and "in the repository" not in out, out


@pytest.mark.parametrize("ref_path", ["HEAD:./lib/only.py", "HEAD:../lib/only.py"])
def test_a_rev_path_from_the_current_folder_is_not_looked_for_elsewhere(tmp_path, ref_path):
    here = committed(tmp_path / "here", {"sub/h.py": PAIR})
    other = committed(tmp_path / "other", {"lib/only.py": PAIR})
    code, out = answer(ref_path, str(other / "lib"), cwd=here / "sub")
    assert code != 0 and "def one" not in out, out


@pytest.mark.parametrize("broken", ["empty", "head"])
def test_a_git_folder_that_is_none_does_not_give_the_repository_around_it(tmp_path, broken):
    here = committed(tmp_path / "here", {"h.py": PAIR})
    around = committed(tmp_path / "around", {"only.py": PAIR})
    (around / "sub/.git").mkdir(parents=True)
    if broken == "head":
        (around / "sub/.git/HEAD").write_text("nothing\n")
    code, out = answer(f"HEAD:{around / 'sub/only.py'}", cwd=here)
    assert code != 0 and "git cannot open" in out and "def one" not in out, out


def forget(repo, name):
    """Remove the loose object that `name` names."""
    sha = git(repo, "rev-parse", name).stdout.strip()
    stored = repo / ".git/objects" / sha[:2] / sha[2:]
    stored.chmod(0o644)  # read-only, which Windows does not remove
    stored.unlink()


# What makes git run `git remote-`, a remote helper with an empty name, which an alias of the config can be.
HELPERS = {
    "url": [("remote.origin.url", "::x")],
    "vcs": [("remote.origin.url", "x"), ("remote.origin.vcs", "")],
    "insteadof": [("remote.origin.url", "zz:x"), ("url.::x.insteadOf", "zz:")],
}


@pytest.mark.skipif(sys.platform == "win32", reason="the programs are shell commands")
@pytest.mark.parametrize("version", ["2.39.3", None])
@pytest.mark.parametrize("missing", ["HEAD:src/a.py", "HEAD"])
@pytest.mark.parametrize("route", HELPERS)
def test_a_missing_object_starts_no_remote_helper_and_changes_no_config(
    repo, tmp_path, monkeypatch, *, route, missing, version
):
    """`version` None is the second layer: a git that ignores GIT_NO_LAZY_FETCH and that readdef takes for one that
    does not.
    """
    ran = tmp_path / "ran"
    for key, value in [*HELPERS[route], ("remote.origin.promisor", "true"), ("extensions.partialClone", "origin")]:
        git(repo, "config", key, value)
    git(repo, "config", "alias.remote-", f"!touch '{ran}'")
    forget(repo, missing)
    before = (repo / ".git/config").read_bytes()
    old_git(tmp_path / "shim", monkeypatch, version)
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code != 0 and not ran.exists(), out
    if version:
        assert (repo / ".git/config").read_bytes() == before, out
        assert "git may fetch in this partial clone" in out


@pytest.mark.skipif(sys.platform == "win32", reason="the git of the test is a shell script")
@pytest.mark.parametrize("where", ["promisor", "filter", "extension", "include", "worktree", "GIT_CONFIG"])
def test_a_git_that_may_fetch_reads_no_rev_path_of_a_partial_clone(repo, tmp_path, monkeypatch, where):
    if where == "promisor":
        git(repo, "config", "remote.Ori.gin.promisor", "true")
    elif where == "filter":
        git(repo, "config", "remote.origin.partialCloneFilter", "blob:none")
    elif where == "worktree":
        git(repo, "config", "extensions.worktreeConfig", "true")
        git(repo, "config", "--worktree", "remote.origin.promisor", "true")
    elif where == "include":
        write(tmp_path, {"more": '[remote "origin"]\n\tpromisor = true\n'})
        git(repo, "config", "include.path", str(tmp_path / "more"))
    else:
        git(repo, "config", "extensions.partialClone", "origin")
        if where == "GIT_CONFIG":  # names the one file of `git config`, which no other command of git reads
            monkeypatch.setenv("GIT_CONFIG", str(tmp_path / "none"))
    assert answer("HEAD:src/a.py", cwd=repo)[0] == 0  # with all objects here, a newer git reads it
    old_git(tmp_path / "shim", monkeypatch)
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code != 0 and "readdef: git may fetch in this partial clone, so HEAD:src/a.py is not read" in out, out


def git_that_on_a_lookup(folder, monkeypatch, does):
    """A git first on PATH that runs the Python lines `does` before a command that looks up an object, then is the real
    git. In them, run(...) runs the real git with the `-c` settings of that command.
    """
    shim = f"""#!{sys.executable}
import os, subprocess, sys

git, args = {shutil.which("git")!r}, sys.argv[1:]
end = 0
while args[end : end + 1] == ["-c"]:
    end += 2

def run(*command):
    return subprocess.run([git, *args[:end], *command], capture_output=True, text=True)

if args[end : end + 1] in (["cat-file"], ["rev-parse"]) and "--local-env-vars" not in args:
{textwrap.indent(does, "    ")}
os.execv(git, [git, *args])
"""
    write(folder, {"git": shim})
    (folder / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")


shebang_git = pytest.mark.skipif(sys.platform == "win32", reason="the git of the test is a script with a shebang")


@shebang_git
def test_a_missing_object_starts_no_gvfs_helper(repo, tmp_path, monkeypatch):
    """The git of the test is like Microsoft's fork: where core.useGvfsHelper holds for a command that looks up an
    object, it starts a helper, here the file `ran`.
    """
    ran = tmp_path / "ran"
    does = f"""if run("config", "--bool", "core.useGvfsHelper").stdout.strip() == "true":
    open({str(ran)!r}, "w").close()"""
    git(repo, "config", "core.useGvfsHelper", "true")
    forget(repo, "HEAD:src/a.py")
    git_that_on_a_lookup(tmp_path / "shim", monkeypatch, does)
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code != 0 and not ran.exists(), out


@shebang_git
def test_a_lookup_makes_no_gvfs_shared_cache(repo, tmp_path, monkeypatch):
    """The git of the test is like Microsoft's fork: for a command that looks up an object, it makes the folder that
    gvfs.sharedCache names. Of its values, an empty one is skipped, and one that goes above the root unsets it.
    """
    cache = tmp_path / "cache"
    does = """cache = ""
for value in run("config", "--get-all", "gvfs.sharedCache").stdout.splitlines():
    if value:
        cache, depth = value, 0
        for part in value.split("/"):
            depth += -1 if part == ".." else part not in ("", ".")
            if depth < 0:
                cache = ""
                break
if cache:
    os.makedirs(os.path.join(cache, "pack"), exist_ok=True)"""
    git(repo, "config", "gvfs.sharedCache", str(cache))
    git_that_on_a_lookup(tmp_path / "shim", monkeypatch, does)
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code == 0 and not cache.exists(), out


@shebang_git
def test_a_lookup_runs_no_hook_file(repo, tmp_path, monkeypatch):
    """The git of the test runs a hook of the repository for a command that looks up an object."""
    ran = tmp_path / "ran"
    write(repo / ".git/hooks", {"post-checkout": f"#!/bin/sh\ntouch '{ran}'\n"})
    (repo / ".git/hooks/post-checkout").chmod(0o755)
    git_that_on_a_lookup(tmp_path / "shim", monkeypatch, 'run("hook", "run", "post-checkout")')
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code == 0 and not ran.exists(), out
    git(repo, "rev-parse", "HEAD")  # the same lookup without readdef's settings
    assert ran.exists()


@shebang_git
def test_a_fetch_downloads_no_bundle(repo, tmp_path, monkeypatch):
    """The git of the test fetches for a command that looks up an object."""
    bundle = tmp_path / "all.bundle"
    git(repo, "bundle", "create", str(bundle), "HEAD", "--all")
    git(repo, "config", "fetch.bundleURI", str(bundle))
    git(repo, "config", "remote.origin.url", str(tmp_path / "none"))
    git_that_on_a_lookup(tmp_path / "shim", monkeypatch, 'run("fetch", "origin")')
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code == 0 and not list(repo.glob(".git/refs/bundles/*")), out


@pytest.mark.skipif(sys.platform == "win32", reason="the git of the test is a shell script")
def test_a_git_that_may_fetch_reads_a_rev_path_of_a_whole_clone(repo, tmp_path, monkeypatch):
    old_git(tmp_path / "shim", monkeypatch)
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code == 0, out


@pytest.mark.parametrize(
    ("version", "knows"),
    [
        ("2.39.3", False),
        ("2.39.4", True),
        ("2.40.1", False),
        ("2.40.2", True),
        ("2.41.0", False),
        ("2.41.1", True),
        ("2.42.1", False),
        ("2.42.2", True),
        ("2.43.0", False),
        ("2.43.4", True),
        ("2.44.0", False),
        ("2.44.1", True),
        ("2.45.0", True),
        ("3.0.0", True),
        ("2.38.9", False),
        ("1.99.9", False),
        ("2.39.5 (Apple Git-154)", True),
        ("2.39.3 (Apple Git-146)", False),
        ("2.47.1.windows.1", True),
        ("2.45.0.rc0", False),
        ("2.47.3-custom", False),
        ("", False),
    ],
)
def test_which_git_knows_no_lazy_fetch(version, knows):
    assert core().knows_no_lazy_fetch(f"git version {version}\n".encode()) is knows


@pytest.mark.parametrize("below", ["", "deeper"])
def test_a_rev_path_below_an_empty_git_folder_is_not_read_in_the_repository_around_it(tmp_path, below):
    parent = committed(tmp_path / "par", {"m.py": PAIR})
    other = committed(tmp_path / "other", {"m.py": CHANGED})
    (parent / "sub/.git").mkdir(parents=True)
    (parent / "sub" / below).mkdir(exist_ok=True)
    code, out = answer("HEAD:m.py", cwd=parent / "sub" / below)
    assert code != 0 and "its .git folder is not a repository" in out and "def one" not in out, out
    code, out = answer("HEAD:m.py", str(other / "m.py"), cwd=parent / "sub" / below)
    assert "def two" in out, out
    assert f"is not compared with the repository {parent / 'sub'}: " in out, out


def test_a_rev_path_of_a_bare_repository_in_a_working_tree_is_read(tmp_path):
    inner = committed(tmp_path / "inner", {"m.py": PAIR})
    outer = committed(tmp_path / "outer", {"x.py": CHANGED})
    git(outer, "clone", "-q", "--bare", str(inner), "bare.git")
    code, out = answer("HEAD:m.py", cwd=outer / "bare.git")
    assert code == 0 and "def one" in out, out


@pytest.mark.skipif(sys.platform == "win32", reason="the git of the test is a shell script")
@pytest.mark.parametrize("why", ["partial clone", "lost object", "empty .git"])
@pytest.mark.parametrize("broken", ["other", "here"])
def test_a_repository_that_cannot_be_read_is_named_as_not_compared(tmp_path, monkeypatch, why, broken):
    folders = {name: committed(tmp_path / name, {"lib/only.py": PAIR}) for name in ("here", "other")}
    unread = folders[broken]
    if why == "partial clone":
        git(unread, "config", "remote.origin.promisor", "true")
        old_git(tmp_path / "shim", monkeypatch)
    elif why == "lost object":
        forget(unread, "HEAD:lib/only.py")
    else:
        (unread / ".git").rename(tmp_path / "gone")
        (unread / ".git").mkdir()
    code, out = answer("HEAD:lib/only.py", str(folders["other"] / "lib"), cwd=folders["here"])
    line = f"readdef: HEAD:lib/only.py is not compared with the repository {unread}: "
    assert code == 0 and out.startswith(line) and "def one" in out, out


def test_a_repository_without_the_file_is_not_named_as_not_compared(tmp_path):
    here = committed(tmp_path / "here", {"lib/only.py": PAIR})
    other = committed(tmp_path / "other", {"lib/else.py": PAIR})
    code, out = answer("HEAD:lib/only.py", str(other / "lib"), cwd=here)
    assert code == 0 and "not compared" not in out, out


@pytest.mark.skipif(sys.platform == "win32", reason="the git of the test is a shell script")
def test_a_git_that_prints_an_unknown_option_back_reads_a_rev_path(repo, tmp_path, monkeypatch):
    shim = f'''#!/bin/sh
case "$*" in *--absolute-git-dir) echo --absolute-git-dir; exit;; esac
exec "{shutil.which("git")}" "$@"
'''
    write(tmp_path / "shim", {"git": shim})
    (tmp_path / "shim/git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path / 'shim'}{os.pathsep}{os.environ['PATH']}")
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code == 0 and "def one" in out, out


@pytest.mark.skipif(sys.platform == "win32", reason="the git of the test is a script with a shebang")
@pytest.mark.parametrize("asked", [["HEAD:a.py"], ["--outline", "HEAD.."]], ids=["rev path", "diff"])
@pytest.mark.parametrize("key", ["gvfs.sharedCache", "core.hooksPath", "fetch.bundleURI", "core.virtualFilesystem"])
def test_no_git_takes_a_setting_of_the_repository_that_makes_it_write_or_run(tmp_path, monkeypatch, asked, key):
    """The git of the test makes the file `ran` for a command that the planted value still holds for, as Microsoft's
    fork passes by an empty gvfs.sharedCache.
    """
    folder = committed(tmp_path / "repo", {"a.py": "def one():\n    return 1\n"})
    write(folder, {"a.py": "def one():\n    return 2\n"})
    planted, ran = str(tmp_path / "planted"), tmp_path / "ran"
    git(folder, "config", key, planted)
    shim = f"""#!{sys.executable}
import os, subprocess, sys

git, args = {shutil.which("git")!r}, sys.argv[1:]
end = 0
while args[end : end + 1] and args[end].startswith("-") and args[end] != "--version":
    end += 2 if args[end] in ("-c", "-C") else 1
if args[end : end + 1] not in ([], ["--version"], ["config"]):
    asked = [git, *args[:end], "config", "--get-all", {key!r}]
    values = subprocess.run(asked, capture_output=True, text=True).stdout.splitlines()
    if {key!r} == "gvfs.sharedCache":
        values = [value for value in values if value]
    if values and values[-1] == {planted!r}:
        open({str(ran)!r}, "w").close()
os.execv(git, [git, *args])
"""
    write(tmp_path / "shim", {"git": shim})
    (tmp_path / "shim/git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path / 'shim'}{os.pathsep}{os.environ['PATH']}")
    code, out = answer(*asked, cwd=folder)
    assert code == 0 and "def one" in out and not ran.exists(), out


@pytest.mark.parametrize("partial", [True, False])
@pytest.mark.parametrize("asked", [["HEAD:src/a.py"], ["--outline", "HEAD~1..HEAD"]], ids=["rev path", "diff"])
def test_a_missing_object_of_a_partial_clone_is_said_to_be_one(repo, asked, partial):
    write(repo, {"src/a.py": THREE})
    git(repo, "commit", "-qam", "changed")
    if partial:
        git(repo, "config", "remote.origin.promisor", "true")
        git(repo, "config", "extensions.partialClone", "origin")
    forget(repo, "HEAD:src/a.py")
    code, out = answer(*asked, cwd=repo)
    assert code == 2 and ("a partial clone may not hold it, and nothing is fetched" in out) == partial, out


@pytest.mark.parametrize("gone", ["HEAD:src", "HEAD^{tree}"], ids=["folder", "root"])
def test_a_missing_tree_of_a_partial_clone_is_said_to_be_one(repo, gone):
    git(repo, "config", "remote.origin.promisor", "true")
    git(repo, "config", "extensions.partialClone", "origin")
    forget(repo, gone)
    code, out = answer("HEAD:src/a.py", cwd=repo)
    assert code == 2 and "a partial clone may not hold it, and nothing is fetched" in out, out


@pytest.mark.parametrize("path", ["bad file/x.py", "src/nothing.py", "nothing/a.py"])
def test_a_path_that_a_partial_clone_does_not_have_is_not_said_to_be_missing_from_it(repo, path):
    git(repo, "config", "remote.origin.promisor", "true")
    git(repo, "config", "extensions.partialClone", "origin")
    code, out = answer(f"HEAD:{path}", cwd=repo)
    assert code == 2 and f"{path} is not in HEAD" in out and "partial clone" not in out, out


def test_an_old_git_looks_up_nothing_for_a_path_beside_a_range(repo, tmp_path, monkeypatch):
    git(repo, "config", "remote.origin.promisor", "true")
    old_git(tmp_path / "shim", monkeypatch)
    module = core()
    ran, run = [], module.subprocess.run

    def spy(command, **words):
        ran.append(command)
        return run(command, **words)

    monkeypatch.setattr(module.subprocess, "run", spy)
    code, out = answer("--outline", "HEAD~1..HEAD", "nothing/a.py", cwd=repo, module=module)
    looking = {"cat-file", "diff", "hash-object", "ls-files", "ls-tree"}
    assert code == 2 and "git may fetch in this partial clone" in out, out
    assert not [command for command in ran if looking & set(command)], ran


def test_a_path_outside_a_partial_clone_is_not_said_to_be_missing_from_it(repo):
    git(repo, "config", "remote.origin.promisor", "true")
    git(repo, "config", "extensions.partialClone", "origin")
    code, out = answer("HEAD:../x.py", cwd=repo)
    assert code == 2 and "is outside the repository" in out and "partial clone" not in out, out
