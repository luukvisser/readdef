"""readdef answers the same without a repository, without git and with any layout of ignore files."""

import functools
import os
import shutil
import subprocess
import sys

import pytest
from helpers import READDEF, answer, readdef, real_rg, walking_rg
from test_mcp import Client, install

import readdef_core

FILES = {
    "app/a.py": "def plain():\n    pass\n\n\ndef caller():\n    plain()\n",
    "app/deep/b.py": "def helper():\n    plain()\n",
    "app/notes.md": "# Notes\n\n## plain\n\nabout it\n",
    "app/c.c": "int plain_c(void) {\n    return 0;\n}\n",
    "app/script.lua": "local_word = 1\n",
    "other/o.py": "def far_away():\n    plain()\n",
    "skip/s.py": "def plain():\n    pass\n\n\ndef far_away():\n    plain()\n",
}
# With the folder to run in, below the project.
QUERIES = [
    ((), "plain", "app"),
    ((), "plain"),
    ((), "far_away", "app"),
    ((), "p*n", "app"),
    ((), "nowhere_at_all", "app"),
    ((), "nowhere_at_all"),
    ((), "local_word", "app"),
    ((), "-e", "plain", "app"),
    ((), "--callers", "plain", "app"),
    ((), "--outline", "app"),
    ((), "app"),
    ((), "app/**/*.py"),
    ((), "app/missing/o.py"),
    (("app",), "plain", "."),
    (("app",), "far_away", "."),
    (("app", "deep"), "--callers", "plain", "."),
    (("app", "deep"), "plain_c", ".."),
]
# The queries whose answer names what stands outside the subfolder they run in.
NEEDS_A_ROOT = ((("app",), "far_away", "."), (("app", "deep"), "--callers", "plain", "."))
REPOSITORIES = ("repo", "nested", "submodule", "worktree", "broken", "empty")
KINDS = (*REPOSITORIES, "none")
IGNORED = (
    None,
    ("above", ".gitignore"),
    ("above", ".ignore"),
    ("above", ".rgignore"),
    ("inside", ".gitignore"),
    ("inside", ".ignore"),
    ("inside", ".rgignore"),
)


def git(folder, *args):
    command = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "protocol.file.allow=always"]
    subprocess.run([*command, *args], cwd=folder, check=True, capture_output=True)


def write(folder, files):
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)


def project(base, kind, ignored):
    """The folder `base`/outer/project holding FILES, as `kind` of repository or none, with the ignore file."""
    outer = base / "outer"
    folder = outer / "project"
    outer.mkdir(parents=True)
    if kind in ("nested", "submodule"):
        git(outer, "init", "-q")
    if kind in ("submodule", "worktree"):
        source = base / "source"
        source.mkdir()
        git(source, "init", "-q")
        git(source, "commit", "-q", "--allow-empty", "-m", "i")
        if kind == "submodule":
            git(outer, "submodule", "add", "-q", str(source), "project")
        else:
            git(source, "worktree", "add", "-q", "--detach", str(folder))
    folder.mkdir(exist_ok=True)
    if kind in ("repo", "nested"):
        git(folder, "init", "-q")
    elif kind == "broken":
        (folder / ".git").write_text("nonsense\n")
    elif kind == "empty":
        (folder / ".git").mkdir()
    write(folder, FILES)
    if ignored:
        where, name = ignored
        # Above, a pattern that hits nothing here; inside, one that hides skip/.
        write(folder if where == "inside" else outer, {name: "skip/\n" if where == "inside" else "unrelated/\n"})
    return folder


def said(folder):
    """What each of QUERIES gives in `folder`."""
    return [(*query, *answer(*query[1:], cwd=folder.joinpath(*query[0]))) for query in QUERIES]


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    """A home folder of its own, so that the user's git settings and ignore files do not count."""
    folder = tmp_path_factory.mktemp("home")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("HOME", str(folder))
        patch.setenv("USERPROFILE", str(folder))
        patch.delenv("XDG_CONFIG_HOME", raising=False)
        yield folder


@pytest.fixture(scope="module")
def reference(home, tmp_path_factory):
    """What a plain repository gives, with the ignore file inside it or with none."""

    @functools.cache
    def of(inside):
        return said(project(tmp_path_factory.mktemp("plain"), "repo", ("inside", inside) if inside else None))

    return of


@pytest.mark.parametrize("ignored", IGNORED, ids=lambda ignored: "-".join(ignored) if ignored else "no-ignore-file")
@pytest.mark.parametrize("kind", KINDS)
def test_every_layout_answers_as_a_plain_repository(tmp_path, reference, kind, ignored):
    inside = ignored[1] if ignored and ignored[0] == "inside" else None
    given, plain = said(project(tmp_path, kind, ignored)), reference(inside)
    if kind == "none":  # the project is then the folder readdef runs in: nothing above a subfolder is searched
        given, plain = ([each for each in answers if each[:-2] not in NEEDS_A_ROOT] for answers in (given, plain))
    assert given == plain


def test_the_plain_repository_answers(reference):
    """What the layouts are compared with is right itself."""
    given = {query[1:-2]: query[-2:] for query in reference(".gitignore")}
    assert given[("nowhere_at_all",)] == (1, "readdef: not found: nowhere_at_all\n")
    assert given[("nowhere_at_all", "app")] == (1, "readdef: not found: nowhere_at_all\n")
    assert "defined at other/o.py:1 (outside the given paths)" in given[("far_away", "app")][1]
    assert "in files of a type readdef does not read: app/script.lua" in given[("local_word", "app")][1]
    assert "calls outside the given paths, in 1 file, such as other/o.py" in given[("--callers", "plain", "app")][1]
    assert not any("skip/" in out for _, out in given.values())


@pytest.mark.parametrize("kind", ["none", "nested"])
def test_the_server_answers_as_the_command_line(tmp_path, home, kind):
    command = install(tmp_path / "bin") / "readdef-mcp"
    answers = []
    for each, ignored in (("repo", None), (kind, ("above", ".rgignore"))):
        client = Client(command, project(tmp_path / each, each, ignored), {"HOME": str(home)})
        try:
            answers.append(
                [
                    client.call({"names": ["far_away", "nowhere_at_all"], "paths": ["app"]}),
                    client.call({"pattern": "plain", "paths": ["app"]}),
                    client.call({"calls": ["plain"], "paths": ["app"]}),
                    client.call({"outline": ["app"]}),
                ]
            )
        finally:
            client.close()
    assert answers[0] == answers[1]


@pytest.mark.parametrize(
    "ignored_by",
    [(".gitignore", True), (".gitignore", False), (".ignore", False), (".rgignore", False)],
    ids=[".gitignore", ".gitignore-without-repository", ".ignore", ".rgignore"],
)
@pytest.mark.parametrize(("pattern", "hidden"), [("/pkg/x/y/", "pkg/x/y/a.py"), ("/pkg/build/", None)])
def test_an_anchored_pattern_above_the_folder_hides_what_it_names(tmp_path, home, ignored_by, pattern, hidden):
    name, repository = ignored_by
    # ripgrep 14 misreads such a pattern when it searches below the folder of its file.
    files = {
        "pkg/x/y/a.py": "def wanted():\n    pass\n",
        "pkg/x/build/b.py": "def wanted():\n    pass\n",
        "pkg/x/build/b.lua": "other_word = 1\n",
        "pkg/x/build/b.md": "# A heading\n\ntext\n",
    }
    write(tmp_path, {**files, name: pattern + "\n"})
    if repository:
        git(tmp_path, "init", "-q")
    listed = [file for file in ("pkg/x/build/b.py", "pkg/x/y/a.py") if file != hidden]
    for folder, args in ((tmp_path, ("pkg",)), (tmp_path / "pkg", (".",))):
        prefix = "pkg/" if folder == tmp_path else ""
        for flags in (("wanted",), (), ("--outline",), ("-e", "def wanted"), ("--callers", "wanted")):
            _, out = answer(*flags, *args, cwd=folder)
            if flags[:1] == ("--callers",):
                assert "no call found" in out, out
                continue
            shown = [file for file in ("pkg/x/build/b.py", "pkg/x/y/a.py") if file.removeprefix("pkg/") in out]
            assert shown == listed, (flags, out)
        assert prefix + "x/build/b.lua" in answer("other_word", *args, cwd=folder)[1]
        assert prefix + "x/build/b.md" in answer("# A heading", *args, cwd=folder)[1]
    _, out = answer("pkg/**/*.py", cwd=tmp_path)
    assert [file for file in ("pkg/x/build/b.py", "pkg/x/y/a.py") if file in out] == listed, out


@pytest.mark.parametrize("kind", ["repository", "below-a-repository", "none"])
def test_a_gitignore_counts_inside_a_repository_and_without_one(tmp_path, home, kind):
    files = {"sub/gen.py": "def made():\n    pass\n", "sub/kept.py": "def kept():\n    pass\n"}
    project = tmp_path / "project"
    write(project, files)
    # Above the project, a .gitignore counts only where the project is no repository.
    write(tmp_path, {".gitignore": "gen.py\n"})
    if kind == "repository":
        git(project, "init", "-q")
    elif kind == "below-a-repository":
        git(tmp_path, "init", "-q")
    hidden = kind != "repository"
    for folder, args in ((project, ("sub",)), (project / "sub", (".",)), (project, ())):
        for flags in (("made",), ("-e", "def made"), ("--outline",), ()):
            if not args and flags in ((), ("--outline",)):  # these need a path
                continue
            _, out = answer(*flags, *args, cwd=folder)
            assert ("gen.py" not in out) == hidden, (folder.name, flags, args, out)


@pytest.mark.parametrize("name", ["made", "-e", "--outline"])
def test_a_project_without_git_leaves_out_what_its_gitignore_names(tmp_path, home, name):
    write(tmp_path, {".gitignore": "out/\n", "out/gen.py": "def made():\n    pass\n", "a.py": "made()\n"})
    write(home, {".config/git/ignore": "*.tmp.py\n"})
    write(tmp_path, {"b.tmp.py": "def made():\n    pass\n"})
    try:
        _, out = answer(*((name, "made") if name == "-e" else (name,)), ".", cwd=tmp_path)
    finally:
        (home / ".config/git/ignore").unlink()
    assert "out/gen.py" not in out and "b.tmp.py" not in out, out


@pytest.mark.parametrize(
    ("ignore", "own", "home_is_repository"),
    [
        (".gitignore", False, True),
        (".gitignore", True, True),
        (".gitignore", False, False),
        (".gitignore", True, False),
        (".ignore", False, False),
        (".ignore", True, False),
    ],
)
def test_a_home_that_ignores_everything_hides_nothing_of_a_project(
    tmp_path, monkeypatch, ignore, own, home_is_repository
):
    home = tmp_path / "home"
    folder = home / "project"
    write(folder, FILES)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    if home_is_repository:
        git(home, "init", "-q")
    if own:
        git(folder, "init", "-q")
    plain = said(folder)
    write(home, {ignore: "*\n"})
    assert said(folder) == plain
    assert "defined at other/o.py:1" in answer("far_away", "app", cwd=folder)[1]


def test_a_project_without_git_in_a_home_that_is_a_repository_is_searched_outside_the_paths(tmp_path, monkeypatch):
    home = tmp_path / "home"
    folder = home / "project"
    write(folder, FILES)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    git(home, "init", "-q")
    assert "; defined at other/o.py:1" in answer("far_away", "app", cwd=folder)[1]
    assert "such as other/o.py" in answer("--callers", "plain", "app", cwd=folder)[1]
    assert "same name: other/o.py" in answer("missing/o.py", cwd=folder)[1]


@pytest.mark.parametrize("repository", [True, False], ids=["repository", "no-repository"])
@pytest.mark.parametrize("pattern", ["/build/", "build/*", "*"])
def test_a_folder_that_is_named_is_searched_though_it_is_ignored(tmp_path, home, repository, pattern):
    write(tmp_path, {"build/gen.py": "def made():\n    pass\n", "a.py": "def plain():\n    pass\n"})
    write(tmp_path, {".gitignore" if repository else ".ignore": pattern + "\n"})
    if repository:
        git(tmp_path, "init", "-q")
    block = "== build/gen.py:1-2\n1:def made():\n2:    pass\n"
    assert answer("made", "build", cwd=tmp_path) == (0, block)
    code, out = answer("build", cwd=tmp_path)
    assert code == 0 and out.endswith(block), out
    assert "build/gen.py" in answer("-e", "def made", "build", cwd=tmp_path)[1]
    assert "made" in answer("--outline", "build", cwd=tmp_path)[1]
    assert "build/gen.py" not in answer("made", cwd=tmp_path)[1].split("outside")[0] or pattern == "*"


@pytest.mark.parametrize("name", ["pl*c", "*ain_c"])
def test_a_name_pattern_is_read_where_ast_grep_walks_c_files(tmp_path, monkeypatch, name):
    write(tmp_path, {"d/c.c": "int plain_c(void) {\n    return 0;\n}\n"})
    bindir = tmp_path / "bin"
    bindir.mkdir()
    real_rg(bindir)
    # An rg that cannot choose the files of a folder, so that ast-grep walks it.
    (bindir / "rg").write_text(
        "#!%s\nimport os, sys\nif '--files-with-matches' in sys.argv:\n    sys.exit(2)\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (sys.executable, shutil.which("rg"), shutil.which("rg"))
    )
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    done = readdef(name, "d", cwd=tmp_path)
    assert done.returncode == 0 and "int plain_c(void)" in done.stdout, done.stdout + done.stderr


@pytest.mark.skipif(os.name != "posix", reason="a script stands in for ast-grep")
def test_a_miss_in_a_folder_of_a_repository_walks_no_folder(tmp_path, monkeypatch):
    write(tmp_path, {"sub/a.py": "def plain():\n    pass\n", "sub/b.lua": "local_word = 1\n"})
    git(tmp_path, "init", "-q")
    log = tmp_path.parent / (tmp_path.name + ".log")
    bindir = tmp_path.parent / (tmp_path.name + ".bin")
    bindir.mkdir()
    real = shutil.which("ast-grep")
    (bindir / "ast-grep").write_text(
        "#!%s\nimport os, sys\nif any(os.path.isdir(a) for a in sys.argv[1:]):\n    open(%r, 'w').close()\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (sys.executable, str(log), real, real)
    )
    (bindir / "ast-grep").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    code, out = answer("local_word", "sub", cwd=tmp_path)
    assert code == 0 and "sub/b.lua:1:local_word = 1" in out, out
    assert not log.exists()


@pytest.mark.skipif(os.name != "posix", reason="a script stands in for ast-grep")
def test_what_ast_grep_says_of_a_failed_search_outside_the_paths_is_printed(tmp_path, monkeypatch):
    write(tmp_path, {"sub/a.py": "def plain():\n    pass\n\n\nplain()\n", "outer.py": "def f():\n    plain()\n"})
    bindir = tmp_path.parent / (tmp_path.name + ".bin")
    bindir.mkdir()
    real = shutil.which("ast-grep")
    (bindir / "ast-grep").write_text(
        "#!%s\nimport os, sys\nif any(each.endswith('outer.py') for each in sys.argv):\n    sys.exit('boom')\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (sys.executable, real, real)
    )
    (bindir / "ast-grep").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    done = subprocess.run(
        [sys.executable, "-I", str(READDEF), "--callers", "plain", "sub"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0 and "boom\n" in done.stdout, done.stdout
    assert "calls outside the paths not searched: the search failed" in done.stdout, done.stdout


def rg_after(folder, monkeypatch, before):
    """Put first on PATH, in `folder`, an `rg` that runs the Python lines `before` and then the real one."""
    folder.mkdir()
    real = shutil.which("rg")
    (folder / "rg").write_text(
        "#!%s\nimport os, sys\n%s\nos.execv(%r, [%r, *sys.argv[1:]])\n" % (sys.executable, before, real, real)
    )
    (folder / "rg").chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")


POSIX = pytest.mark.skipif(os.name != "posix", reason="a script stands in for rg")


@pytest.mark.skipif(sys.platform != "linux", reason="Linux takes a shorter command line with a smaller stack")
def test_many_folders_beside_the_way_to_the_searched_one_change_no_answer(tmp_path, home):
    import resource  # noqa: PLC0415 - not on Windows

    def small_stack():
        resource.setrlimit(resource.RLIMIT_STACK, (1 << 20, resource.getrlimit(resource.RLIMIT_STACK)[1]))

    def of(query):
        command = [sys.executable, "-I", str(READDEF), *query]
        done = subprocess.run(command, cwd=folder, capture_output=True, text=True, check=False, preexec_fn=small_stack)
        return done.returncode, done.stdout, done.stderr

    folder = tmp_path / "project"
    write(folder, {"app/a.py": FILES["app/a.py"], "app/notes.md": FILES["app/notes.md"]})
    git(folder, "init", "-q")
    queries = [
        ("--outline", "app"),
        ("app",),
        ("app/*.py",),
        ("# Notes", "app"),
        ("plain", "app"),
        ("-e", "plain", "app"),
    ]
    alone = [of(query) for query in queries]
    # As arguments, their names are more than the 256 KiB that a stack of 1 MiB leaves room for.
    for n in range(2000):
        (folder / f"{'x' * 200}{n}").mkdir()
    assert [of(query) for query in queries] == alone


@POSIX
@pytest.mark.parametrize("query", [("--outline", "app"), ("app",), ("app/*.py",), ("# Notes", "app")])
def test_a_listing_that_fails_is_not_said_to_find_no_files(tmp_path, home, monkeypatch, query):
    write(tmp_path, {"app/a.py": FILES["app/a.py"], "app/notes.md": FILES["app/notes.md"]})
    # A heading is looked for in the files that hold one of its words, the others list all files.
    rg_after(
        tmp_path / "bin",
        monkeypatch,
        "if {'--files', '--files-with-matches'} & set(sys.argv):\n    os.kill(os.getpid(), 9)",
    )
    code, out = answer(*query, cwd=tmp_path)
    assert "(cannot list the files: rg ended with status -9)" in out, out
    assert code == 2 or query[0].startswith("#"), (code, out)
    assert "no files" not in out and "no file matches" not in out, out


@POSIX
@pytest.mark.parametrize("flags", [("plain",), ("-e", "def plain"), ("--callers", "plain")])
def test_folders_of_one_repository_share_their_runs_of_rg(tmp_path, home, monkeypatch, flags):
    folders = [f"d{n}" for n in range(30)]
    write(tmp_path, {f"{folder}/a.py": "def plain():\n    pass\n\n\nplain()\n" for folder in folders})
    write(tmp_path, {".gitignore": "skip/\n"})
    git(tmp_path, "init", "-q")
    log = tmp_path.parent / (tmp_path.name + ".log")
    rg_after(tmp_path.parent / (tmp_path.name + ".bin"), monkeypatch, "open(%r, 'a').write('run\\n')" % str(log))
    code, out = answer(*flags, *folders, cwd=tmp_path)
    assert code == 0 and "d29/a.py" in out, out
    assert len(log.read_text().splitlines()) < 10


@POSIX
def test_without_a_repository_a_gitignore_counts_where_ast_grep_would_walk(tmp_path, home, monkeypatch):
    made = "def made():\n    pass\n"
    write(tmp_path, {".gitignore": "gen.py\n", "sub/gen.py": made, "sub/kept.py": made})
    bindir = tmp_path / "bin"
    bindir.mkdir()
    walking_rg(bindir)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    code, out = answer("made", "sub", cwd=tmp_path)
    assert code == 0 and "sub/kept.py" in out and "gen.py" not in out, out


@POSIX
def test_without_a_repository_a_gitignore_counts_where_rg_cannot_run_from_above(tmp_path, home, monkeypatch):
    write(tmp_path, {".gitignore": "gen.py\n", "sub/gen.py": "made()\n", "sub/kept.py": "made()\n"})
    # The runs from above, which search ".", end by a signal: each folder is then searched as it is.
    before = "if '--files-with-matches' in sys.argv and sys.argv[-1] == '.':\n    os.kill(os.getpid(), 9)"
    rg_after(tmp_path / "bin", monkeypatch, before)
    _, out = answer("-e", "made", "sub", cwd=tmp_path)
    assert "sub/kept.py" in out and "gen.py" not in out and "not searched" not in out, out


@pytest.mark.skipif(sys.platform != "linux", reason="a file name that is not UTF-8")
def test_a_name_that_is_not_utf8_keeps_the_ignore_files(tmp_path, home):
    made = "def made():\n    pass\n"
    write(tmp_path, {".rgignore": "gen.py\n", "gen.py": made, "kept.py": made, os.fsdecode(b"x\xff.py"): made})
    git(tmp_path, "init", "-q")
    _, out = answer("made", ".", cwd=tmp_path)
    assert "kept.py" in out and "gen.py" not in out, out
    assert "readdef: not searched: x\ufffd.py (file name is not UTF-8)" in out, out
    assert "cannot read" not in out and "crashed" not in out, out


def test_an_anchored_global_exclude_is_read_from_the_repository_root(tmp_path, monkeypatch):
    home = tmp_path / "home"
    write(home, {".gitconfig": "[core]\n\texcludesFile = %s\n" % (home / "excluded").as_posix()})
    write(home, {"excluded": "/build/\n"})
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    project = tmp_path / "outer" / "project"
    made = "def made():\n    pass\n"
    write(project, {"build/gen.py": made, "a.py": made})
    write(tmp_path / "outer", {".ignore": "unrelated/\n"})
    git(project, "init", "-q")
    code, out = answer("made", cwd=project)
    assert code == 0 and "a.py" in out and "build/gen.py" not in out, out


def test_a_revision_past_the_end_of_the_log_is_unknown(tmp_path, home):
    write(tmp_path, {"a.py": "def made():\n    pass\n"})
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "a.py")
    git(tmp_path, "commit", "-q", "-m", "i")
    code, out = answer("HEAD@{99}:a.py", cwd=tmp_path)
    assert (code, out) == (2, "readdef: unknown revision: HEAD@{99}\n")


@pytest.mark.parametrize("arg", ["bin/tool:main", "src/a:Thing"])
def test_without_a_repository_a_mistyped_file_and_name_is_said_to_be_no_file(tmp_path, home, arg):
    code, out = answer(arg, cwd=tmp_path)
    assert code == 2, out
    assert f"no such file or directory: {arg.partition(':')[0]}; not read as REF:path: not a git repository" in out


def test_variables_of_git_that_name_a_part_of_a_repository_do_not_count(tmp_path, home, monkeypatch):
    project = tmp_path / "project"
    write(project, {"a.py": "def made():\n    pass\n"})
    git(project, "init", "-q")
    git(project, "add", "a.py")
    git(project, "commit", "-q", "-m", "i")
    monkeypatch.setenv("GIT_OBJECT_DIRECTORY", str(tmp_path / "elsewhere"))
    code, out = answer("HEAD:a.py", cwd=project)
    assert code == 0 and "def made():" in out, out


def test_a_warning_of_an_ignore_file_above_the_folder_names_that_file(tmp_path, home):
    write(tmp_path, {"app/.ignore": "{a\n", "app/deep/er/c.py": "def made():\n    pass\n"})
    git(tmp_path, "init", "-q")
    done = readdef("--outline", "deep/er", cwd=tmp_path / "app")
    path = done.stdout.split("not searched: ", 1)[1].split(": line 1", 1)[0]
    assert os.path.samefile(tmp_path / "app" / path, tmp_path / "app" / ".ignore"), done.stdout


def test_a_pattern_spelled_as_a_flag_of_rg_adds_no_warning(tmp_path, home):
    write(tmp_path, {".ignore": "{a\n", "a.py": "def made():\n    pass\n"})
    assert answer("-e", "--files", ".", cwd=tmp_path) == (1, "readdef: no hit: --files\n")


def test_a_quoted_entry_of_path_is_searched_on_windows(tmp_path, monkeypatch):
    (tmp_path / "rg.exe").write_text("")
    (tmp_path / "rg.exe").chmod(0o755)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("PATH", f'"{tmp_path}"')
    assert readdef_core.find_program("rg") == os.path.join(str(tmp_path), "rg.exe")
