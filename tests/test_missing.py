"""A path that is not there: the nearest folder above it is searched in its place, within the current folder."""

import subprocess

import pytest
from helpers import answer, block, needs_scripts

SOURCE = "def target():\n    return 1\n\n\ndef use():\n    return target()\n"


@pytest.fixture
def tree(tmp_path):
    area = tmp_path / "area"
    (area / "src" / "pkg").mkdir(parents=True)
    (area / "src" / "pkg" / "a.py").write_text(SOURCE)
    (area / "b.py").write_text("def target():\n    return 2\n")
    return area


def gone(path, folder=None):
    said = f"readdef: no such file or directory: {path}"
    return said + (f"; searched {folder} instead\n" if folder else "\n")


@pytest.mark.parametrize("path", ["src/pkg/old.py", "src/pkg/old/deep.py", "src/pkg/old/"])
def test_a_name_is_looked_up_in_the_nearest_folder_above_a_missing_path(tree, path):
    expected = gone(path, "src/pkg") + block("src/pkg/a.py", SOURCE, 1, 2)
    assert answer("target", path, cwd=tree) == (0, expected)


@pytest.mark.parametrize(
    ("args", "found"),
    [
        (("-e", "return target", "src/old"), block("src/pkg/a.py", SOURCE, 5, 6)),
        (("--call-lines", "target", "src/old"), "src/pkg/a.py:6: use:     return target()\n"),
        (("--callers", "target", "src/old"), block("src/pkg/a.py", SOURCE, 5, 6)),
    ],
)
def test_a_pattern_and_calls_are_searched_there_too(tree, args, found):
    assert answer(*args, cwd=tree) == (0, gone("src/old", "src") + found)


def test_a_search_that_finds_nothing_there_says_so(tree):
    expected = gone("src/old", "src") + "readdef: not found: absent\n"
    assert answer("absent", "src/old", cwd=tree) == (2, expected)


@pytest.mark.parametrize(
    ("args", "code", "found"),
    [
        (("lonely",), 2, "readdef: not found: lonely\n"),
        (("--call-lines", "lonely"), 1, "readdef: no call found: lonely\n"),
        (("--callers", "lonely"), 1, "readdef: no call found: lonely\n"),
        (("--call-lines", "target"), 0, "pkg/a.py:6: use:     return target()\n"),
        (("-e", "lonely"), 2, "readdef: no hit: lonely\n"),
    ],
)
def test_nothing_above_the_current_folder_is_printed_for_a_missing_path(tree, args, code, found):
    subprocess.run(["git", "init", "-q"], cwd=tree, check=True)
    (tree / "other.py").write_text("def lonely():\n    return target()\n\n\nlonely()\n")
    assert answer(*args, "old.py", cwd=tree / "src") == (code, gone("old.py", ".") + found)


def test_a_path_that_is_there_is_searched_alone(tree):
    expected = gone("src/old") + block("b.py", "def target():\n    return 2\n", 1, 2)
    assert answer("target", "src/old", "b.py", cwd=tree) == (0, expected)


@pytest.mark.parametrize("path", ["../old.py", "src/../../old.py", "~/old.py", "$HOME/old.py"])
def test_a_path_that_points_outside_searches_nothing(tree, path):
    assert answer("target", path, cwd=tree) == (2, gone(path))
    assert answer("-e", "return", path, cwd=tree) == (2, gone(path))


def test_an_absolute_path_outside_searches_nothing(tree):
    path = (tree.parent / "old.py").as_posix()
    assert answer("target", path, cwd=tree) == (2, gone(path))


@needs_scripts  # and Windows needs a privilege to make a link
def test_a_link_that_leads_out_searches_nothing(tree):
    (tree.parent / "outside").mkdir()
    (tree.parent / "outside" / "c.py").write_text(SOURCE)
    (tree / "link").symlink_to(tree.parent / "outside", target_is_directory=True)
    assert answer("target", "link/old.py", cwd=tree) == (2, gone("link/old.py"))


def test_an_ignored_folder_is_not_searched_for_a_path_in_it(tree):
    subprocess.run(["git", "init", "-q"], cwd=tree, check=True)
    (tree / ".gitignore").write_text("build/\nout/*\nsecret.py\n")
    for folder in ("build", "out/deep"):
        (tree / folder).mkdir(parents=True)
        (tree / folder / "c.py").write_text(SOURCE)
    (tree / "src" / "secret.py").write_text(SOURCE)
    for path in ("build/old.py", "out/deep/old.py"):
        assert answer("target", path, cwd=tree) == (2, gone(path))
    # An ignored file in a folder that is searched stays left out.
    expected = gone("src/old.py", "src") + block("src/pkg/a.py", SOURCE, 1, 2)
    assert answer("target", "src/old.py", cwd=tree) == (0, expected)


def test_a_folder_that_holds_the_home_folder_is_not_searched(tree, monkeypatch):
    monkeypatch.setenv("HOME", str(tree))
    assert answer("target", "src/old.py", cwd=tree) == (2, gone("src/old.py"))
