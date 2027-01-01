"""readdef: a file that is not there, but is the end of one path, is read."""

import os
import shutil

import pytest
from helpers import Client, answer, block, install, needs_scripts, write

FIELDS = "class Field:\n    def clean(self):\n        pass\n"
UTIL = "def helper():\n    return 1\n"
FOUND = "django/forms/fields.py"
USED = f"readdef: no file forms/fields.py: using {FOUND}\n"


@pytest.fixture
def tree(tmp_path):
    (tmp_path / ".git").mkdir()
    write(tmp_path, {FOUND: FIELDS, "django/db/util.py": UTIL, "other/db/util.py": UTIL})
    write(tmp_path, {".gitignore": "ign/\n", "ign/hidden/only.py": UTIL})
    return tmp_path


@pytest.mark.parametrize(
    ("args", "first", "last"),
    [
        (("forms/fields.py",), 1, 3),
        (("forms/fields.py:2",), 2, 3),
        (("forms/fields.py:2-3",), 2, 3),
        (("forms/fields.py", "2", "3"), 2, 3),
        (("forms/fields.py:Field.clean",), 2, 3),
        (("clean", "forms/fields.py"), 2, 3),
        (("-e", "pass", "forms/fields.py"), 2, 3),
        (("--head", "1", "forms/fields.py"), 1, 1),
    ],
)
def test_the_one_file_that_ends_with_a_missing_path_is_read(tree, args, first, last):
    code, out = answer(*args, cwd=tree)
    assert code == 0 and out.startswith(USED) and block(FOUND, FIELDS, first, last) in out, out


def test_a_dot_before_a_short_path_does_not_count(tree):
    code, out = answer("./forms/fields.py", cwd=tree)
    assert code == 0 and f"using {FOUND}\n" in out, out


def test_an_outline_of_a_short_path(tree):
    code, out = answer("--outline", "forms/fields.py", cwd=tree)
    assert code == 0 and out.startswith(USED) and "def clean" in out, out


def test_calls_are_searched_in_a_short_path(tree):
    write(tree, {"django/forms/use.py": "def go():\n    return helper()\n"})
    code, out = answer("--callers", "helper", "forms/use.py", cwd=tree)
    assert code == 0 and "no file forms/use.py: using django/forms/use.py" in out, out


@pytest.mark.parametrize(
    "path",
    [
        "orms/fields.py",  # not a whole component
        "../forms/fields.py",
        "django/nothing/../forms/fields.py",
        "forms/fields.py/",
        "/forms/fields.py",
        "hidden/only.py",  # only in an ignored folder
        "*/forms/fields.py/x",
    ],
)
def test_a_path_that_is_not_the_end_of_a_file_is_not_replaced(tree, path):
    code, out = answer(path, cwd=tree)
    assert code != 0 and "using" not in out and "== " not in out, out


def test_a_text_to_search_for_is_not_taken_for_a_file(tree):
    assert "using" not in answer("-e", "forms/fields.py", "django", cwd=tree)[1]


def test_a_link_is_not_followed_to_find_a_file(tree, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    write(outside, {"deep/secret.py": UTIL})
    (tree / "link").symlink_to(outside, target_is_directory=True)
    code, out = answer("deep/secret.py", cwd=tree)
    assert code != 0 and "return 1" not in out, out


def test_nothing_is_picked_from_a_home_folder(tree, monkeypatch):
    monkeypatch.setenv("HOME", str(tree))
    code, out = answer("forms/fields.py", cwd=tree)
    assert code != 0 and "using" not in out, out


def test_of_two_files_that_end_with_a_missing_path_only_those_are_listed(tree):
    write(tree, {"a/util.py": UTIL})
    code, out = answer("db/util.py", cwd=tree)
    assert (code, out) == (
        2,
        "readdef: no such file or directory: db/util.py; same name: django/db/util.py, other/db/util.py\n",
    )


@needs_scripts
def test_the_server_reads_a_short_path(tree, tmp_path_factory):
    client = Client(install(tmp_path_factory.mktemp("bin") / "bin") / "readdef-mcp", tree)
    try:
        for asked in ({"names": ["forms/fields.py:Field"]}, {"locations": ["forms/fields.py:1-3"]}):
            text, failed = client.call(asked)
            assert not failed and USED in text and "def clean" in text, text
    finally:
        client.close()


@pytest.mark.parametrize(
    ("typed", "file"),
    [
        ("# a/b.md", "sub/# a/b.md"),  # a heading
        ("-x/y.py", "sub/-x/y.py"),  # an option
        ("~/a.py", "sub/~/a.py"),
        ("$X/a.py", "sub/$X/a.py"),
        ("[k]/a.py", "sub/[k]/a.py"),  # a glob
        ("HEAD:x/a.py", "sub/HEAD:x/a.py"),  # REF:path
        ("forms/fields.py/.", FOUND),
    ],
)
def test_what_is_not_spelled_as_a_path_of_a_file_is_not_replaced(tree, typed, file):
    write(tree, {file: UTIL})
    assert "using" not in answer(typed, cwd=tree)[1]


@pytest.mark.parametrize("folder", ["-d", "#d"])
def test_a_found_file_that_starts_like_an_option_or_a_heading_is_read(tree, folder):
    write(tree, {f"{folder}/deep/one.py": UTIL})
    for args in (("deep/one.py",), ("deep/one.py:helper",), ("deep/one.py", "1", "2")):
        code, out = answer(*args, cwd=tree)
        assert code == 0 and "def helper" in out, out


@pytest.mark.parametrize("arg", ["forms/colon.py:2", "forms/colon.py:Field"])
def test_a_file_named_like_an_argument_with_a_suffix_keeps_its_meaning(tree, arg):
    write(tree, {"django/forms/colon.py": FIELDS, arg: "own text\n"})
    out = answer(arg, cwd=tree)[1]
    assert "using" not in out and "own text" in out, out


def test_a_broken_link_is_not_replaced(tree):
    (tree / "forms").mkdir()
    (tree / "forms" / "fields.py").symlink_to(tree / "nothing")
    assert "using" not in answer("forms/fields.py", cwd=tree)[1]


@pytest.mark.parametrize(
    ("typed", "file"),
    [
        ("only.py", "deep/only.py"),
        ("./only.py", "deep/only.py"),
        (".github/ci.py", "a/.github/ci.py"),
        ("deep/.env.py", "a/deep/.env.py"),
        ("deep/token.py", ".secret/deep/token.py"),
    ],
)
def test_a_bare_name_or_a_hidden_file_is_only_named(tree, typed, file):
    write(tree, {file: UTIL})
    code, out = answer(typed, cwd=tree)
    assert code == 2 and "return 1" not in out and f"same name: {file}" in out, out


def test_a_hidden_file_that_ends_the_same_makes_a_short_path_ambiguous(tree):
    write(tree, {".old/forms/fields.py": FIELDS})
    assert "using" not in answer("forms/fields.py", cwd=tree)[1]


def test_of_the_files_of_one_name_the_only_one_that_ends_with_the_path_is_listed(tree):
    write(tree, {".x/cfg/a.py": UTIL, "z/a.py": UTIL})
    assert answer("cfg/a.py", cwd=tree) == (2, "readdef: no such file or directory: cfg/a.py; same name: .x/cfg/a.py\n")


@pytest.fixture
def locked(tree):
    write(tree, {"shut/forms/other.py": UTIL})
    (tree / "shut").chmod(0)
    if os.access(tree / "shut", os.R_OK):
        pytest.skip("this user reads every folder")
    yield tree
    (tree / "shut").chmod(0o700)


def test_no_file_is_picked_when_a_folder_cannot_be_listed(locked):
    code, out = answer("forms/fields.py", cwd=locked)
    assert code != 0 and "using" not in out and f"same name: {FOUND}" in out, out


def test_a_file_below_a_folder_that_may_not_be_entered_is_not_said_to_be_missing(locked):
    code, out = answer("shut/forms/other.py", cwd=locked)
    assert code != 0 and "not searched: shut/forms/other.py (" in out and "no such file" not in out, out


def test_a_bad_use_that_names_no_file_says_none_is_used(tree):
    code, out = answer("--outline", "helper", "forms/fields.py", cwd=tree)
    assert code == 2 and "using" not in out, out


@pytest.mark.parametrize("args", [("--outline", "--callers", "helper"), ("-e", "pass", "helper")])
def test_a_bad_use_that_names_the_found_file_says_it_is_used(tree, args):
    last = "forms/fields.py:helper" if args[0] == "-e" else "forms/fields.py"
    code, out = answer(*args[: 2 if args[0] == "-e" else 3], last, cwd=tree)
    assert code == 2 and out.startswith(USED) and FOUND in out.removeprefix(USED), out


def test_a_bad_use_beside_an_outline_keeps_the_line(tree):
    out = answer("-e", "pass", "forms/fields.py:Field", cwd=tree, outline=["forms/fields.py"])[1]
    assert out.startswith(USED) and f"== {FOUND}\n" in out, out


def test_a_bad_use_beside_hit_lines_keeps_the_line_and_the_next_call(tree, monkeypatch):
    write(tree, {"many.py": "".join(f"def caller_of_helper_{i}():\n    return helper()\n" for i in range(200))})
    monkeypatch.setenv("READDEF_MAX_CHARS", "2000")
    out = answer("-e", "pass", "forms/fields.py:Field", cwd=tree, calls=["helper", "many.py"])[1]
    assert out.startswith(USED) and "read next: many.py:" in out.splitlines()[-1], out


def test_a_path_below_a_file_is_not_there(tree):
    (tree / "forms").write_text("a file where a folder is typed\n")
    code, out = answer("forms/fields.py", cwd=tree)
    assert code == 0 and out.startswith(USED), out


def test_no_file_is_picked_when_the_search_for_it_ends_early(tree, tmp_path_factory, monkeypatch):
    stub = tmp_path_factory.mktemp("stub")
    rg = shutil.which("rg")
    (stub / "rg").write_text(f'#!/bin/sh\n{rg} "$@"\nkill -TERM $$\n')
    (stub / "rg").chmod(0o755)
    monkeypatch.setenv("PATH", f"{stub}{os.pathsep}{os.environ['PATH']}")
    assert "using" not in answer("forms/fields.py", cwd=tree)[1]


@needs_scripts
def test_the_server_takes_a_glob_of_paths_for_a_short_path(tree, tmp_path_factory):
    client = Client(install(tmp_path_factory.mktemp("bin") / "bin") / "readdef-mcp", tree)
    try:
        asked = {"names": ["forms/fields.py:Field"]}
        assert USED in client.call({**asked, "paths": ["django/forms/*.py"]})[0]
        assert "using" not in client.call({**asked, "paths": ["oth*"]})[0]
        text = client.call({"calls": ["helper", "forms/fields.py"], "paths": ["other"]})[0]
        assert "using" not in text, text
    finally:
        client.close()


@needs_scripts
def test_the_server_reads_no_file_outside_its_paths_through_a_short_path(tree, tmp_path_factory):
    write(tree, {"django/forms/use.py": UTIL})
    client = Client(install(tmp_path_factory.mktemp("bin") / "bin") / "readdef-mcp", tree)
    try:
        for asked in ({"locations": ["forms/fields.py"]}, {"names": ["forms/fields.py:Field"]}):
            assert USED in client.call({**asked, "paths": ["django/forms"]})[0], asked
            text = client.call({**asked, "paths": ["other"]})[0]
            assert "using" not in text and "def clean" not in text, text
        assert "using django/forms/use.py" in client.call({"names": ["helper"], "paths": ["forms/use.py"]})[0]
    finally:
        client.close()


@pytest.mark.parametrize(
    "args", [("-e", "zzz"), ("--call-lines", "nope"), ("-e", "pass")], ids=["no hit", "no call", "hit"]
)
def test_a_file_searched_by_a_short_path_is_said_when_another_part_is_a_bad_use(tree, args):
    code, out = answer(*args, "forms/fields.py", cwd=tree, outline=["helper"])
    assert code == 2 and out.startswith(USED), out


def test_a_file_searched_for_calls_after_a_bad_use_is_said(tree):
    # The names before --callers are a bad use; the calls are still searched in the file, and no hit names it.
    code, out = answer("forms/fields.py", "--version", "--callers", "nope", cwd=tree)
    assert code == 2 and out.startswith(USED), out
    assert "no call found: nope" in out, out


@pytest.fixture
def workspace(tmp_path):
    """A repository with `core/types.py` beside and above the folder `src/pkg`, and another one to run from."""
    project = tmp_path / "project"
    write(
        project, {"core/types.py": "class Type:\n    pass\n", "actions/serve": "#!/bin/sh\nread_secret() {\n  :\n}\n"}
    )
    write(project, {"src/pkg/mod.py": UTIL})
    (project / ".git").mkdir()
    (tmp_path / "cwd" / ".git").mkdir(parents=True)
    write(tmp_path, {"above/core/types.py": UTIL})
    return tmp_path


def called(workspace, arguments):
    client = Client(install(workspace / "bin") / "readdef-mcp", workspace / "cwd")
    try:
        return client.call(arguments)
    finally:
        client.close()


@needs_scripts
@pytest.mark.parametrize(
    "arguments",
    [
        {"locations": ["core/types.py"]},
        {"locations": ["core/types.py:1"]},
        {"locations": ["core/types.py:Type"]},
        {"names": ["actions/serve:read_secret"]},
    ],
)
def test_a_file_above_the_folders_of_paths_is_read_and_announced(workspace, arguments):
    project = workspace / "project"
    text, failed = called(workspace, {**arguments, "paths": [str(project / "src/pkg")]})
    name = "actions/serve" if "names" in arguments else "core/types.py"
    assert not failed and f"using {project / name}\n" in text and "paths ignored" not in text, text


@needs_scripts
def test_a_file_above_the_repository_of_paths_is_not_read(workspace):
    write(workspace, {"outside/x.py": UTIL})
    text, failed = called(workspace, {"locations": ["outside/x.py"], "paths": [str(workspace / "project/src")]})
    assert failed and "def helper" not in text, text


def answer_within(asked, paths, cwd):
    cwd.mkdir(exist_ok=True)
    return answer(asked, cwd=cwd, within=[str(path) for path in paths])


@pytest.mark.parametrize("folder", [".hid", ".claude"])
def test_a_file_of_a_hidden_folder_above_paths_is_not_read(tmp_path, folder):
    write(tmp_path, {"proj/.git/HEAD": "", f"proj/{folder}/y.py": UTIL, f"proj/{folder}/x/z.py": UTIL})
    code, out = answer_within("y.py:1-2", [tmp_path / f"proj/{folder}/x"], tmp_path / "cwd")
    assert code != 0 and "def helper" not in out, out


def test_a_file_in_a_hidden_folder_that_paths_names_is_read(tmp_path):
    write(tmp_path, {"proj/.git/HEAD": "", "proj/.hid/x/z.py": UTIL})
    code, out = answer_within("z.py:1-2", [tmp_path / "proj/.hid/x"], tmp_path / "cwd")
    assert code == 0 and "def helper" in out, out


def test_a_file_above_paths_is_not_read_when_more_end_with_it_inside(tmp_path):
    names = ("core/types.py", "pkg/a/core/types.py", "pkg/b/core/types.py")
    write(tmp_path, {"proj/.git/HEAD": "", **{f"proj/{name}": UTIL for name in names}})
    code, out = answer_within("core/types.py:1-2", [tmp_path / "proj/pkg"], tmp_path / "cwd")
    assert code != 0 and "several files core/types.py" in out and "def helper" not in out, out
    assert all(str(tmp_path / "proj" / name) in out for name in names), out
