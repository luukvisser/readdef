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
    SERVER,
    Client,
    answer,
    block,
    capped,
    git,
    patched,
    readdef,
    real_rg,
    write,
)

from readdef_core import knows_no_lazy_fetch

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
    assert (code, out) == (0, expected + "tip: readdef one HEAD:src/a.py\n")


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
    assert knows_no_lazy_fetch(f"git version {version}\n".encode()) is knows
