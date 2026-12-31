"""readdef: what a search leaves out is said, and it answers as well outside a repository, with other programs than
the expected ones, and with names that are not UTF-8.
"""

import os
import shutil
import subprocess
import sys

import pytest
from helpers import DEFINITION, ROOT, needs_scripts, patched, readdef, walking_rg
from test_mcp_stay_alive import Client, install

sys.path.insert(0, str(ROOT / "src"))
import readdef_core

TARGET = DEFINITION.decode().replace("plain", "target")

needs_rights = pytest.mark.skipif(
    not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a user whom file rights bind"
)
needs_bytes = pytest.mark.skipif(sys.platform != "linux", reason="needs names that are not UTF-8")


def write(folder, files):
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)


def git_init(folder):
    subprocess.run(["git", "init", "-q"], cwd=folder, check=True)


def stand_in_rg(folder, code):
    """A PATH with an `rg` in `folder` that runs the Python `code` and then the real rg; `argv` is its arguments."""
    real = shutil.which("rg")
    folder.mkdir()
    (folder / "rg").write_text(
        "#!%s\nimport os, signal, sys\nargv = sys.argv[1:]\n%s\nos.execv(%r, [%r, *argv])\n"
        % (sys.executable, code, real, real)
    )
    (folder / "rg").chmod(0o755)
    return "%s%s%s" % (folder, os.pathsep, os.environ["PATH"])


@pytest.fixture(autouse=True)
def home(tmp_path_factory, monkeypatch):
    """A home folder of its own, so that the user's git settings and ignore files do not count."""
    folder = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("USERPROFILE", str(folder))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)


@needs_rights
@pytest.mark.parametrize("repo", [False, True], ids=["no-repository", "repository"])
@pytest.mark.parametrize("args", [["nothere"], ["target"], ["--callers", "target"]])
def test_a_file_that_cannot_be_read_is_said(tmp_path, repo, args):
    write(tmp_path, {".gitignore": "hid/\n", "a.py": TARGET, "hid/b.py": TARGET, "locked.py": TARGET})
    if repo:
        git_init(tmp_path)
    (tmp_path / "locked.py").chmod(0)
    done = readdef(*args, cwd=tmp_path)
    assert "readdef: not searched: locked.py (" in done.stdout.replace("./", ""), done.stdout
    assert "hid" not in done.stdout


@needs_rights
@needs_scripts
def test_a_script_that_cannot_be_read_is_said_when_ast_grep_walks(tmp_path):
    write(tmp_path, {"w/tool": "#!/usr/bin/env python3\n" + TARGET})
    (tmp_path / "w" / "tool").chmod(0)
    (tmp_path / "bin").mkdir()
    path = "%s%s%s" % (walking_rg(tmp_path / "bin"), os.pathsep, os.environ["PATH"])
    done = readdef("target", "w", cwd=tmp_path, path=path)
    assert "readdef: not searched: w/tool (permissionDenied)\n" in done.stdout, done.stdout


@needs_rights
@pytest.mark.parametrize("repo", [False, True], ids=["no-repository", "repository"])
@pytest.mark.parametrize(
    "args",
    [
        ["app/**/*.py"],
        ["app/closed/*.py"],
        ["--outline", "app/**/*.py"],
        ["# Hidden heading", "app"],
        ["target", "# Hidden heading", "app"],
    ],
    ids=["glob", "glob-inside", "outline-glob", "heading", "name-and-heading"],
)
def test_a_folder_that_cannot_be_listed_is_said(tmp_path, repo, args):
    write(tmp_path, {"app/a.py": TARGET, "app/closed/c.py": TARGET, "app/closed/n.md": "# Hidden heading\n"})
    if repo:
        git_init(tmp_path)
    (tmp_path / "app" / "closed").chmod(0)
    try:
        done = readdef(*args, cwd=tmp_path)
    finally:
        (tmp_path / "app" / "closed").chmod(0o755)
    lines = [line for line in done.stdout.splitlines() if line.startswith("readdef: not searched:")]
    assert len([line for line in lines if "closed" in line]) == 1, done.stdout


@needs_bytes
@pytest.mark.parametrize("beside", [3, 700], ids=["few", "many"])
@pytest.mark.parametrize("args", [["target"], ["-e", "pass"], ["--callers", "called"], ["--outline"]])
def test_a_folder_on_the_way_whose_name_is_not_utf_8(tmp_path, beside, args):
    source = TARGET + "\n\ndef caller():\n    called()\n"
    odd = tmp_path / os.fsdecode(b"x\xff")
    write(tmp_path, {".gitignore": "ign/\n"})
    write(odd, {"sub/kept.py": source, "sub/ign/left.py": source})
    for number in range(beside):
        (odd / ("folder_beside_the_way_%04d" % number)).mkdir()
    git_init(tmp_path)
    above = readdef(*args, os.fsdecode(b"x\xff/sub"), cwd=tmp_path)
    inside = readdef(*args, ".", cwd=odd / "sub")
    for done in (above, inside):
        assert done.stderr == ""
        assert "kept.py" in done.stdout and "left.py" not in done.stdout, done.stdout
    # From above, ast-grep takes no path of these files, which is said; from inside, they are read.
    assert inside.returncode == 0, inside.stdout


@needs_bytes
def test_the_names_that_are_not_utf_8_are_counted_past_the_first_few(tmp_path):
    write(tmp_path, {"a.py": TARGET})
    for number in range(30):
        (tmp_path / os.fsdecode(b"x\xff%02d.py" % number)).write_text(TARGET)
    git_init(tmp_path)
    done = readdef("target", cwd=tmp_path)
    said = [line for line in done.stdout.splitlines() if "not UTF-8" in line]
    assert len(said) == 4, done.stdout
    assert said[-1] == "readdef: not searched: 27 more files (file name is not UTF-8)"


@pytest.mark.parametrize(
    "args", [["target"], ["-e", "def target"], ["--callers", "called"], ["--outline", "."], ["**/*.py"]]
)
def test_a_repository_in_a_plain_folder_is_searched_with_its_own_rules(tmp_path, args):
    """The .gitignore of the plain folder says nothing about the files of the repository."""
    source = TARGET + "\n\ndef caller():\n    called()\n"
    write(
        tmp_path,
        {
            ".gitignore": "build/\nplain_hidden.py\n",
            "plain_hidden.py": source,
            "r/build/shown.py": source,
            "r/own/left.py": source,
            "r/.gitignore": "own/\n",
            "c/.gitignore": "",
            "c/deep/r2/build/deeper.py": source,
        },
    )
    git_init(tmp_path / "r")
    git_init(tmp_path / "c" / "deep" / "r2")
    done = readdef(*args, cwd=tmp_path)
    assert done.stderr == ""
    for name in ("shown.py", "deeper.py"):
        assert done.stdout.count(name + ":" if args[0] != "--outline" else name) >= 1, done.stdout
    assert "left.py" not in done.stdout and "plain_hidden" not in done.stdout, done.stdout
    if args == ["target"]:
        assert done.stdout.count("== ") == 2, done.stdout


def test_a_repository_that_the_plain_folder_ignores_stays_ignored(tmp_path):
    write(tmp_path, {".gitignore": "r/\n", "a.py": "x = 1\n", "r/shown.py": TARGET})
    git_init(tmp_path / "r")
    done = readdef("target", cwd=tmp_path)
    assert "readdef: not found: target" in done.stdout, done.stdout


@needs_scripts
@pytest.mark.parametrize("repo", [False, True], ids=["no-repository", "repository"])
def test_many_folders_are_outlined_with_few_runs_of_rg(tmp_path, repo):
    folders = ["d%02d" % number for number in range(40)]
    write(tmp_path, {"%s/a.py" % folder: TARGET for folder in folders})
    write(tmp_path, {"d00/inner/b.py": TARGET, "d01/note.txt": ""})
    if repo:
        git_init(tmp_path)
    log = tmp_path.parent / (tmp_path.name + ".log")
    path = stand_in_rg(tmp_path.parent / (tmp_path.name + "-bin"), "open(%r, 'a').write('run\\n')" % str(log))
    done = readdef("--outline", "d00/inner", *folders, cwd=tmp_path, path=path)
    assert done.returncode == 0, done.stdout
    heads = [line.removeprefix("== ") for line in done.stdout.splitlines() if line.startswith("== ")]
    assert heads == ["d00/inner/b.py", *("%s/a.py" % folder for folder in folders)]
    assert len(log.read_text().splitlines()) < 6


@needs_scripts
def test_a_check_listing_that_fails_searches_the_folder_again(tmp_path):
    write(tmp_path, {".gitignore": "hid/\n", "hid/a.py": TARGET})
    git_init(tmp_path)
    # The listing that says whether the rules above leave a named folder out is killed.
    die = "if '--files' in argv and argv[-1] == '.' and '--no-ignore-parent' not in argv:\n    os.kill(os.getpid(), 9)"
    path = stand_in_rg(tmp_path.parent / (tmp_path.name + "-bin"), die)
    for args in (["target"], ["-e", "def target"], ["--callers", "target"]):
        done = readdef(*args, "hid", cwd=tmp_path, path=path)
        assert "not found" not in done.stdout and "no hit" not in done.stdout, done.stdout
        if args[0] != "--callers":
            assert "hid/a.py" in done.stdout, done.stdout


# An rg before 12.0, as far as readdef can tell: it refuses the flags that came with 12.0.
OLD_RG = """
if argv == ['--version']:
    print('ripgrep 11.0.2')
    raise SystemExit(0)
end = argv.index('--') if '--' in argv else len(argv)
for at, arg in enumerate(argv[:end]):
    if arg in ('--no-require-git', '--no-unicode') and argv[at - 1] != '-e':
        print("error: Found argument '%s' which wasn't expected\\n\\nFor more information try --help" % arg,
              file=sys.stderr)
        raise SystemExit(2)
"""


@needs_scripts
@pytest.mark.parametrize(
    ("args", "found"),
    [
        (["target"], "sub/a.py:1-2"),
        (["target", "sub"], "sub/a.py:1-2"),
        (["sub"], "sub/a.py:1-2"),
        (["**/*.py"], "sub/a.py:1-2"),
        (["-e", "pass"], "sub/a.py:1-2"),
        (["--outline", "sub"], "1-2 target"),
        (["targit"], "target"),
        (["# Titel"], "Titel"),
    ],
)
def test_an_rg_before_12_searches_outside_a_repository(tmp_path, args, found):
    write(tmp_path, {"sub/a.py": TARGET, "n.md": "# Titel here\n"})
    path = stand_in_rg(tmp_path.parent / (tmp_path.name + "-bin"), OLD_RG)
    done = readdef(*args, cwd=tmp_path, path=path)
    assert done.stderr == ""
    assert found in done.stdout and "error:" not in done.stdout, done.stdout


@needs_scripts
@pytest.mark.parametrize("args", [["**/*.py"], ["sub"], ["--outline", "sub"], ["target"]])
def test_an_rg_that_refuses_its_arguments_is_not_an_empty_folder(tmp_path, args):
    write(tmp_path, {"sub/a.py": TARGET})
    refuse = "print('rg: unrecognized flag --hidden\\nfor more, see --help', file=sys.stderr)\nraise SystemExit(2)"
    path = stand_in_rg(tmp_path.parent / (tmp_path.name + "-bin"), refuse)
    done = readdef(*args, cwd=tmp_path, path=path)
    assert "unrecognized flag --hidden" in done.stdout, done.stdout
    assert "no file matches" not in done.stdout and "with no files" not in done.stdout, done.stdout


@needs_scripts
@pytest.mark.parametrize("args", [["-e", "pass"], ["--callers", "called"]])
def test_an_rg_that_is_killed_while_it_writes_gives_no_traceback(tmp_path, args):
    write(tmp_path, {"a.py": TARGET + "\n\ndef caller():\n    called()\n"})
    cut = (
        "if '--json' in argv:\n"
        "    import subprocess\n"
        "    out = subprocess.run([%r, *argv], capture_output=True).stdout\n"
        "    os.write(1, out[:len(out) // 2])\n"
        "    os.kill(os.getpid(), signal.SIGKILL)" % shutil.which("rg")
    )
    path = stand_in_rg(tmp_path.parent / (tmp_path.name + "-bin"), cut)
    done = readdef(*args, cwd=tmp_path, path=path)
    assert done.stderr == ""
    assert "rg ended with status -9" in done.stdout, done.stdout


def test_an_rg_that_cannot_be_started_with_the_files_is_said(tmp_path):
    write(tmp_path, {"a.py": TARGET})
    patch = (
        "import subprocess\nstart = subprocess.run\n"
        "def run(command, *args, **kwargs):\n"
        "    if '--json' in command:\n"
        "        raise OSError(7, 'Argument list too long')\n"
        "    return start(command, *args, **kwargs)\n"
        "subprocess.run = run"
    )
    done = patched(patch, "-e", "pass", cwd=tmp_path)
    assert done.stderr == ""
    assert "cannot run rg: Argument list too long" in done.stdout, done.stdout


@needs_scripts
def test_a_git_that_fails_with_a_message_of_its_own_is_quoted(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "git").write_text("#!/bin/sh\necho 'xcrun: error: invalid developer path' >&2\nexit 1\n")
    (tmp_path / "bin" / "git").chmod(0o755)
    path = "%s%s%s" % (tmp_path / "bin", os.pathsep, os.environ["PATH"])
    done = readdef("HEAD:a.py", cwd=tmp_path, path=path)
    assert "xcrun: error: invalid developer path" in done.stdout, done.stdout
    assert "unknown revision" not in done.stdout, done.stdout


def test_a_broken_ignore_rule_is_not_said_to_be_a_file_not_searched(tmp_path):
    write(tmp_path, {".ignore": "{a\n", "sub/a.py": TARGET})
    done = readdef("--outline", "sub", cwd=tmp_path)
    assert done.returncode == 0
    assert "readdef: ignore rule skipped: " in done.stdout and "not searched" not in done.stdout, done.stdout


@needs_scripts
def test_a_folder_typed_in_another_case_keeps_the_rules_above_it(tmp_path):
    """A disk that does not tell the cases apart, as macOS has: a link stands for the other spelling, which the
    folder lists and realpath() leave as typed.
    """
    write(tmp_path, {".ignore": "left.py\n", "sub/kept.py": TARGET, "sub/left.py": TARGET})
    git_init(tmp_path)
    if not (tmp_path / "SUB").exists():  # there, "SUB" already reaches "sub"
        (tmp_path / "SUB").symlink_to("sub")
    patch = (
        "import os\nlisting, real = os.listdir, os.path.realpath\n"
        "os.listdir = lambda path='.': [name for name in listing(path) if name != 'SUB']\n"
        "def realpath(path, **kwargs):\n"
        "    head, name = os.path.split(os.path.abspath(path))\n"
        "    return os.path.join(real(head), name) if name == 'SUB' else real(path, **kwargs)\n"
        "os.path.realpath = realpath"
    )
    done = patched(patch, "target", "SUB", cwd=tmp_path)
    assert done.stderr == ""
    assert "kept.py" in done.stdout and "left.py" not in done.stdout, done.stdout


@needs_scripts
def test_windows_finds_a_program_whose_name_has_a_dot(tmp_path, monkeypatch):
    (tmp_path / "readdef-1.2.exe").write_text("")
    (tmp_path / "readdef-1.2.exe").chmod(0o755)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("PATH", str(tmp_path))
    assert readdef_core.find_program("readdef-1.2") == str(tmp_path / "readdef-1.2.exe")
    assert readdef_core.find_program("readdef-1.2.exe") == str(tmp_path / "readdef-1.2.exe")


# The core up to a statement in its middle, as a file that is cut off there.
CUT_CORE = (ROOT / "src" / "readdef_core.py").read_text(encoding="utf-8").split("\nRELEASE = ")[0]


@needs_scripts
@pytest.mark.parametrize(
    "broken",
    ["def cut(\n", "raise RuntimeError('half replaced')\n", "", CUT_CORE],
    ids=["syntax-error", "raises", "empty", "cut-between-statements"],
)
@pytest.mark.parametrize("env", [{}, {"READDEF_STAY_ALIVE": "0"}], ids=["forked", "per-call"])
def test_the_server_outlives_a_core_that_cannot_be_imported(tmp_path, broken, env):
    source = tmp_path / "src"
    source.mkdir()
    for file in ("readdef", "readdef_mcp.py", "readdef_start.py"):
        shutil.copy(ROOT / "src" / file, source)
    (source / "readdef_core.py").write_text(broken)
    command = install(tmp_path / "bin", source) / "readdef-mcp"
    client = Client(command, tmp_path, env)
    try:
        for _ in range(2):
            # With `paths`, the server itself asks the core what a name is.
            text, failed = client.call({"names": ["target"], "paths": ["."]})
            assert failed, text
        assert client.proc.poll() is None
    finally:
        client.close()


@needs_scripts
def test_a_relative_file_that_is_not_here_is_the_one_in_a_folder_of_paths(tmp_path):
    write(tmp_path, {"proj/src/core.py": TARGET, "proj/serve": "#!/usr/bin/env python3\n" + TARGET})
    write(tmp_path, {"proj/NOTES.txt": "noted\n", "cwd/here.py": "def own():\n    pass\n", "proj/here.py": TARGET})
    write(tmp_path, {"proj/docs/guide.md": "# Guide\n\n## flow of it\n\nbody here\n"})
    client = Client(install(tmp_path / "bin") / "readdef-mcp", tmp_path / "cwd")
    paths = [str(tmp_path / "proj")]
    try:
        for asked, part in (
            ({"names": ["src/core.py:target"]}, "def target():"),
            ({"names": ["serve:target"]}, "def target():"),
            ({"locations": ["src/core.py:1-2"]}, "def target():"),
            ({"locations": ["NOTES.txt"]}, "noted"),
            ({"names": ["docs/guide.md:## flow of it"]}, "body here"),
        ):
            text, failed = client.call({**asked, "paths": paths})
            assert not failed and part in text, text
            assert "no such file" not in text and "paths ignored" not in text, text
        # A file that is here counts, whatever a folder of `paths` has.
        text, failed = client.call({"locations": ["here.py:1-2"], "paths": paths})
        assert "def own():" in text and "def target():" not in text, text
    finally:
        client.close()


@needs_scripts
def test_a_relative_file_that_two_folders_of_paths_have_is_not_guessed(tmp_path):
    write(tmp_path, {"one/src/core.py": TARGET, "two/src/core.py": TARGET, "cwd/here.py": ""})
    client = Client(install(tmp_path / "bin") / "readdef-mcp", tmp_path / "cwd")
    try:
        paths = [str(tmp_path / "one"), str(tmp_path / "two")]
        text, failed = client.call({"locations": ["src/core.py:1-2"], "paths": paths})
        assert failed and "no such file or directory: src/core.py" in text, text
    finally:
        client.close()


@pytest.mark.parametrize("heading", ["## flow of it", "# Usage: the flags", "## Chapter 3:16", "## search"])
def test_a_heading_after_a_markdown_file_and_a_colon_is_of_that_file(tmp_path, heading):
    title = heading.lstrip("# ")
    write(tmp_path, {"guide.md": f"# Guide\n\n## {title}\n\nbody here\n", "other.md": f"## {title}\n\nelsewhere\n"})
    done = readdef(f"guide.md:{heading}", cwd=tmp_path)
    assert done.returncode == 0 and "body here" in done.stdout, done.stdout
    assert "elsewhere" not in done.stdout and "readdef:" not in done.stdout, done.stdout


def test_a_heading_that_a_markdown_file_lacks_is_said_to_be_missing_there(tmp_path):
    write(tmp_path, {"guide.md": "# Guide\n", "a.py": TARGET})
    done = readdef("guide.md:## nothing here", "target", "a.py", cwd=tmp_path)
    assert "readdef: not found: guide.md:## nothing here" in done.stdout, done.stdout
    assert "def target():" in done.stdout, done.stdout


@pytest.mark.parametrize("arg", ["Unreleased", "# Unreleased", "[Unreleased]"])
@pytest.mark.parametrize("title", ["1.2.0 (unreleased)", "[1.2.0] - Unreleased"])
def test_unreleased_is_the_release_that_says_so(tmp_path, arg, title):
    write(tmp_path, {"CHANGELOG.md": f"# Changelog\n\n## {title}\n\n- new\n\n## 1.1.0 (2020-01-01)\n\n- old\n"})
    done = readdef(arg, "CHANGELOG.md", cwd=tmp_path)
    assert done.returncode == 0 and "- new" in done.stdout and "- old" not in done.stdout, done.stdout


@needs_scripts
def test_a_file_with_two_dots_is_not_looked_for_in_the_folders_of_paths(tmp_path):
    write(tmp_path, {"other/x.py": TARGET, "proj/src/here.py": "", "a/b/c/here.py": ""})
    client = Client(install(tmp_path / "bin") / "readdef-mcp", tmp_path / "a" / "b" / "c")
    try:
        asked = {"locations": ["../../other/x.py:1-2"], "paths": [str(tmp_path / "proj" / "src")]}
        text, failed = client.call(asked)
        assert failed and "no such file or directory" in text and "def target" not in text, text
    finally:
        client.close()


@needs_scripts
def test_a_file_that_folders_of_paths_spell_two_ways_is_one_file(tmp_path):
    write(tmp_path, {"proj/src/core.py": TARGET, "cwd/here.py": ""})
    client = Client(install(tmp_path / "bin") / "readdef-mcp", tmp_path / "cwd")
    try:
        paths = [str(tmp_path / "proj"), f"{tmp_path}/proj/../proj"]
        text, failed = client.call({"locations": ["src/core.py:1-2"], "paths": paths})
        assert not failed and "def target():" in text, text
    finally:
        client.close()


@needs_scripts
def test_a_revision_is_not_taken_for_a_file_of_paths_with_its_name(tmp_path):
    repo = tmp_path / "repo"
    write(repo, {"a.py": TARGET, "Makefile": "made:\n\ttrue\n"})
    git_init(repo)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    for args in (["add", "."], ["commit", "-qm", "one"], ["branch", "-f", "main"]):
        subprocess.run([*git, *args], cwd=repo, check=True, capture_output=True)
    write(tmp_path, {"bin/main": "#!/usr/bin/env python3\n", "bin/tool": "#!/usr/bin/env python3\n" + TARGET})
    client = Client(install(tmp_path / "commands") / "readdef-mcp", repo)
    paths = [str(tmp_path / "bin")]
    try:
        for asked, part in (
            ({"names": ["main:a.py"]}, "def target():"),
            ({"locations": ["main:a.py:1-2"]}, "def target():"),
            ({"locations": ["main:Makefile"]}, "made:"),
            # No revision is called tool: the file of that name in `paths`.
            ({"names": ["tool:target"]}, "def target():"),
        ):
            text, failed = client.call({**asked, "paths": paths})
            assert not failed and part in text, text
    finally:
        client.close()


@needs_scripts
@pytest.mark.parametrize("env", [{}, {"READDEF_STAY_ALIVE": "0"}], ids=["forked", "per-call"])
def test_a_slow_git_for_a_file_of_paths_delays_no_other_call(tmp_path, env):
    write(tmp_path, {"proj/src/core.py": TARGET, "cwd/here.py": "def own():\n    pass\n"})
    go, stand_in = tmp_path / "go", tmp_path / "git-bin" / "git"
    # A git that does nothing until `go` is there, for 20 s at most.
    script = 'n=0\nwhile [ ! -e "%s" ] && [ $n -lt 200 ]; do sleep 0.1; n=$((n+1)); done\n' % go
    write(tmp_path, {"git-bin/git": "#!/bin/sh\n" + script + "exit 128\n"})
    stand_in.chmod(0o755)
    path = "%s%s%s" % (stand_in.parent, os.pathsep, os.environ["PATH"])
    client = Client(install(tmp_path / "commands") / "readdef-mcp", tmp_path / "cwd", {**env, "PATH": path})
    try:
        client.send({"names": ["src/core.py:target"], "paths": [str(tmp_path / "proj")]})
        client.send({"locations": ["here.py:1-2"]})
        first = client.read_message()
        go.touch()
        second = client.read_message()
    finally:
        go.touch()
        client.close()
    assert (first["id"], second["id"]) == (2, 1), first
    assert "def target():" in second["result"]["content"][0]["text"], second


@needs_scripts
@pytest.mark.parametrize("env", [{}, {"READDEF_STAY_ALIVE": "0"}], ids=["forked", "per-call"])
def test_a_file_of_paths_is_found_when_git_cannot_open_the_repository_here(tmp_path, env):
    write(tmp_path, {"proj/src/core.py": TARGET, "cwd/here.py": ""})
    git_init(tmp_path / "cwd")
    # git's own switch for a repository of another owner: it refuses it, unless a safe.directory allows it.
    env = {**env, "GIT_TEST_ASSUME_DIFFERENT_OWNER": "1", "GIT_CONFIG_NOSYSTEM": "1"}
    refused = subprocess.run(
        ["git", "rev-parse", "--git-dir"],
        cwd=tmp_path / "cwd",
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
    )
    assert "dubious ownership" in refused.stderr, refused.stderr
    client = Client(install(tmp_path / "commands") / "readdef-mcp", tmp_path / "cwd", env)
    try:
        for asked in ({"names": ["src/core.py:target"]}, {"locations": ["src/core.py:1-2"]}):
            text, failed = client.call({**asked, "paths": [str(tmp_path / "proj")]})
            assert not failed and "def target():" in text and "no such file" not in text, text
    finally:
        client.close()


@needs_rights
@pytest.mark.parametrize("repo", [False, True], ids=["no-repository", "repository"])
@pytest.mark.parametrize("folder", ["./w", "w"], ids=["path", "name"])
def test_a_folder_printed_whole_says_what_it_leaves_out(tmp_path, repo, folder):
    write(tmp_path, {"w/a.py": TARGET, "w/closed/c.py": TARGET, "w/sub/.ignore": "{a\n", "w/sub/s.py": TARGET})
    if repo:
        git_init(tmp_path)
    (tmp_path / "w" / "closed").chmod(0)
    try:
        done = readdef(folder, cwd=tmp_path)
    finally:
        (tmp_path / "w" / "closed").chmod(0o755)
    assert done.returncode == 0 and "a.py" in done.stdout, done.stdout
    said = [line for line in done.stdout.splitlines() if line.startswith("readdef: ")]
    assert len([line for line in said if "not searched: " in line and "closed" in line]) == 1, done.stdout
    assert len([line for line in said if "ignore rule skipped: " in line]) == 1, done.stdout


SECTIONS = "# T\n\n## 1.1 Install\n\nfirst\n\n## 1.1 Remove\n\nsecond\n\n## Unreleased work in API\n\nthird\n"


@pytest.mark.parametrize(
    ("heading", "printed"),
    [
        ("## 1.1 Remove", ["second"]),
        ("## 1.1", ["first", "second"]),
        ("## 1.1 Nothing", []),
        ("# Unreleased", []),
    ],
)
def test_a_heading_with_words_after_a_version_is_that_heading_alone(tmp_path, heading, printed):
    write(tmp_path, {"g.md": SECTIONS})
    done = readdef(f"g.md:{heading}", cwd=tmp_path)
    assert [text for text in ("first", "second", "third") if text in done.stdout] == printed, done.stdout
    assert done.returncode == (0 if printed else 1), done.stdout


@pytest.mark.parametrize("arg", ["Unreleased", "[Unreleased]"])
@pytest.mark.parametrize("title", ["Unreleased changes", "[Unreleased] Changes"])
def test_unreleased_changes_is_the_unreleased_release(tmp_path, arg, title):
    write(tmp_path, {"CHANGELOG.md": f"# Changelog\n\n## {title}\n\n### Added\n\n- new\n\n## 1.1.0\n\n- old\n"})
    done = readdef(arg, "CHANGELOG.md", cwd=tmp_path)
    assert done.returncode == 0 and "- new" in done.stdout and "- old" not in done.stdout, done.stdout


@pytest.mark.parametrize("name", ["g.txt", "a.py"])
def test_the_hashes_of_a_heading_after_a_file_that_is_not_markdown_are_no_name(tmp_path, name):
    write(tmp_path, {name: "## Setup\n" if name == "g.txt" else "def Setup():\n    pass\n"})
    done = readdef(f"{name}:## Setup", cwd=tmp_path)
    assert "Setup" in done.stdout and "is not a name" not in done.stdout, done.stdout


@needs_scripts
@pytest.mark.parametrize("searched", [".", "out"], ids=["from-above", "from-the-folder-with-the-rules"])
def test_a_repository_whose_git_folder_is_a_link_is_searched_with_its_own_rules(tmp_path, searched):
    write(tmp_path, {"out/.gitignore": "*.py\n", "out/sl/t.py": TARGET, "out/sl/n.txt": "", "store/n.txt": ""})
    git_init(tmp_path / "out" / "sl")
    (tmp_path / "out" / "sl" / ".git").rename(tmp_path / "store" / "sl.git")
    (tmp_path / "out" / "sl" / ".git").symlink_to(tmp_path / "store" / "sl.git")
    done = readdef("target", cwd=tmp_path / searched)
    assert done.returncode == 0 and "def target():" in done.stdout, done.stdout


@needs_scripts
@pytest.mark.parametrize("args", [["target"], ["-e", "def target"], ["--outline", "."]])
def test_a_walk_for_repositories_that_is_killed_is_said(tmp_path, args):
    write(tmp_path, {".gitignore": "*.py\n", "kept.txt": "", "r/a.py": TARGET})
    git_init(tmp_path / "r")
    die = "if '**/.git/HEAD' in argv:\n    os.kill(os.getpid(), signal.SIGKILL)"
    path = stand_in_rg(tmp_path.parent / (tmp_path.name + "-bin"), die)
    done = readdef(*args, cwd=tmp_path, path=path)
    assert done.stderr == ""
    said = "readdef: not searched: repositories below . with a .gitignore above (no walk: rg ended with status -9)\n"
    assert done.stdout.count(said) == 1, done.stdout


@needs_scripts
def test_e_searches_a_repository_apart_also_when_the_listing_fails(tmp_path):
    write(tmp_path, {".gitignore": "*.py\n", "r/a.py": TARGET})
    git_init(tmp_path / "r")
    die = (
        "if '--files-with-matches' in argv and '--no-ignore-parent' in argv:\n    os.kill(os.getpid(), signal.SIGKILL)"
    )
    path = stand_in_rg(tmp_path.parent / (tmp_path.name + "-bin"), die)
    done = readdef("-e", "def target", cwd=tmp_path, path=path)
    assert done.stderr == ""
    assert done.returncode == 0 and "1:def target():" in done.stdout, done.stdout


@needs_rights
@pytest.mark.parametrize("args", [["-e", "nothere"], ["--callers", "target"]])
def test_many_scripts_that_cannot_be_read_are_counted_past_the_first_few(tmp_path, args):
    write(tmp_path, {"a.py": TARGET, **{f"f{number}": "#!/usr/bin/env python3\n" for number in range(8)}})
    for number in range(8):
        (tmp_path / f"f{number}").chmod(0)
    done = readdef(*args, cwd=tmp_path)
    said = [line for line in done.stdout.splitlines() if "permissionDenied" in line or "cannot be read" in line]
    assert said == [
        *(f"readdef: not searched: f{number} (permissionDenied)" for number in range(3)),
        "readdef: not searched: 5 more files (cannot be read)",
    ], done.stdout


@pytest.mark.parametrize(
    ("arg", "line"),
    [
        ("missing.md:## Setup", "readdef: no such file or directory: missing.md"),
        ("g.md:#", "readdef: g.md:#: give the heading's words after the #, as in 'g.md:## Setup'"),
        ("HEAD:g.md:## Setup", "readdef: not a git repository"),
        ("HEAD:a.py:target", "readdef: not a git repository"),
    ],
)
def test_a_file_and_a_colon_that_cannot_be_read_get_one_line_that_says_why(tmp_path, arg, line):
    write(tmp_path, {"g.md": "## Setup\n", "a.py": TARGET})
    done = readdef(arg, cwd=tmp_path)
    assert done.returncode == 2 and done.stdout == line + "\n", done.stdout


@needs_bytes
def test_an_outline_says_that_a_name_is_not_utf_8(tmp_path):
    write(tmp_path, {"a.py": TARGET})
    (tmp_path / os.fsdecode(b"bad\xff.py")).write_text(TARGET)
    done = readdef("--outline", ".", cwd=tmp_path)
    assert "== a.py\n1-2 target" in done.stdout, done.stdout
    assert "(file name is not UTF-8)" in done.stdout and "crashed" not in done.stdout, done.stdout


def test_the_start_file_runs_the_core_beside_it_before_an_installed_one(tmp_path):
    write(tmp_path, {"site-packages/readdef_core.py": "def cli():\n    print('another')\n", "a.py": TARGET})
    # As an installed readdef: another readdef_core among the installed packages.
    start = "import runpy, sys\nsys.path.append(sys.argv.pop(1))\ndel sys.argv[0]\n"
    start += "runpy.run_path(sys.argv[0], run_name='__main__')"
    done = subprocess.run(
        [sys.executable, "-I", "-c", start, str(tmp_path / "site-packages"), str(ROOT / "src" / "readdef"), "target"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert done.stderr == "" and "another" not in done.stdout, done.stdout + done.stderr
