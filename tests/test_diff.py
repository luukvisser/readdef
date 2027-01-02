"""readdef --outline A..B: the definitions that a git diff touches."""

import contextlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import types

import pytest
from helpers import SERVER, Client, answer, core, git, needs_scripts, write

OLD = "import os\n\n\ndef one():\n    return 1\n\n\ndef two(x):\n    return x\n\n\n"
OLD += "class K:\n    def a(self):\n        pass\n\n    def b(self):\n        pass\n"
NEW = "import sys\n\n\ndef two(x):\n    return x + 1\n\n\ndef three():\n    return 3\n\n\n"
NEW += "class K:\n    def a(self):\n        pass\n\n    def b(self):\n        return 2\n"
MOVED = "def f():\n    return 1\n\n\ndef g():\n    return 2\n\n\ndef h():\n    return 3\n"
CHANGED = "== {}a.py\n4-5 def two(x):\n8-9 def three():  (added)\n12-17 class K:\n16-17   def b(self):\n"
CHANGED += "removed: one\noutside definitions: 1\n"


@pytest.fixture
def repo(tmp_path):
    """HEAD~1 holds the old files and HEAD the new ones."""
    folder = tmp_path / "repo"
    write(folder, {"src/a.py": OLD, "src/mv.py": MOVED, "old.py": "x = 1\n", "c.toml": "k = 1\n"})
    write(folder, {"d.md": "# T\n\n## S1\ntext\n\n## S2\nmore\n", "bin.dat": b"\0\1"})
    git(folder, "init", "-q")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "1")
    write(folder, {"src/a.py": NEW, "c.toml": "k = 2\n", "d.md": "# T\n\n## S1\ntext\n\n## S2\nless\n"})
    write(folder, {"bin.dat": b"\0\2", "new.py": "def n():\n    pass\n"})
    git(folder, "mv", "src/mv.py", "src/moved.py")
    (folder / "src" / "moved.py").write_text(MOVED.replace("return 2", "return 22"))
    git(folder, "rm", "-q", "old.py")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "2")
    return folder


def test_two_revisions(repo):
    code, out = answer("--outline", "HEAD~1..HEAD", cwd=repo)
    assert code == 0
    assert CHANGED.format("HEAD:src/") in out
    assert "== HEAD:c.toml\nchanged lines: 1\n" in out
    assert "== HEAD:d.md\n6-7   ## S2\n" in out
    assert "== HEAD:new.py (new file)\n1-2 def n():\n" in out
    assert "== HEAD:src/moved.py (renamed from src/mv.py)\n5-6 def g():\n" in out
    assert out.endswith("binary: bin.dat\ndeleted: old.py\n"), out
    assert "readdef-rev-" not in out


def test_the_header_and_a_line_range_are_read_as_one_argument(repo):
    code, out = answer("HEAD:src/a.py:4-5", cwd=repo)
    assert (code, "4:def two(x):\n" in out) == (0, True)


def test_the_working_tree_from_a_folder(repo):
    (repo / "src" / "a.py").write_text(NEW.replace("return 3", "return 33"))
    (repo / "src" / "loose.py").write_text("y = 1\n")
    code, out = answer("--outline", "HEAD..", cwd=repo / "src")
    assert (code, out) == (0, "== a.py\n8-9 def three():\nuntracked, not in the diff: loose.py\n")


@pytest.mark.parametrize("narrow", ["src/a.py", "src/a*.py"])
def test_other_values_narrow_the_diff(repo, narrow):
    assert answer("--outline", "HEAD~1..HEAD", narrow, cwd=repo) == (0, CHANGED.format("HEAD:src/"))


def test_names_style(repo):
    code, out = answer("--outline", "--names", "HEAD~1..HEAD", "src/a.py", cwd=repo)
    assert code == 0
    assert out.startswith("== HEAD:src/a.py\n4-5 two\n8-9 three  (added)\n12-17 K\n16-17   b\n"), out


def test_a_pure_deletion(repo):
    (repo / "src" / "a.py").write_text(
        NEW.replace("import sys\n", "").replace("    def a(self):\n        pass\n\n", "")
    )
    code, out = answer("--outline", "HEAD..", cwd=repo)
    assert (code, out) == (0, "== src/a.py\n11-13 class K:\nremoved: K.a\nlines removed after: 0\n")


def test_a_pure_rename(repo):
    git(repo, "mv", "src/a.py", "src/b.py")
    assert answer("--outline", "HEAD..", cwd=repo) == (0, "renamed: src/b.py (renamed from src/a.py)\n")


@pytest.mark.parametrize(
    ("arguments", "code", "said"),
    [
        (["HEAD.."], 1, "readdef: no changes in HEAD..\n"),
        (["HEAD~1..HEAD", "nosuch"], 2, "readdef: no file of either side matches: nosuch\n"),
        (["HEAD..", "c.toml"], 1, "readdef: no changes in HEAD.. under c.toml\n"),
        (["HEAD~1..HEAD", "HEAD.."], 2, "readdef: give one range, not 'HEAD~1..HEAD' and HEAD..\n"),
        (["nosuch.."], 2, "readdef: unknown revision: nosuch\n"),
        (["HEAD..nosuch"], 2, "readdef: unknown revision: nosuch\n"),
        (["HEAD~1...HEAD"], 2, "readdef: HEAD~1...HEAD: three dots are not supported; give two revisions as A..B\n"),
    ],
)
def test_ranges_that_show_nothing(repo, arguments, code, said):
    assert answer("--outline", *arguments, cwd=repo) == (code, said)


@pytest.mark.parametrize(
    "arguments",
    [["--output=x..HEAD"], ["HEAD..--output=x"], ["HEAD..", "--output=x"]],
    ids=["first", "second", "beside"],
)
def test_nothing_that_starts_with_a_dash_reaches_git(repo, arguments):
    code, out = answer("--outline", *arguments, cwd=repo)
    assert code == 2 and out.startswith("readdef: "), out
    assert not list(repo.glob("x*"))


def test_an_existing_path_wins(repo):
    write(repo, {"HEAD../x.py": "def here():\n    pass\n", "src/x.py": "def up():\n    pass\n"})
    assert answer("--outline", "HEAD..", cwd=repo) == (0, "== HEAD../x.py\n1-2 here\n")
    code, out = answer("--outline", "../src/x.py", cwd=repo / "src")
    assert (code, out) == (0, "== ../src/x.py\n1-2 def up():\n")


def test_outside_a_repository(tmp_path):
    assert answer("--outline", "HEAD..", cwd=tmp_path) == (2, "readdef: not a git repository\n")


def test_the_size_limit_names_what_is_left(repo, monkeypatch):
    monkeypatch.setenv("READDEF_MAX_CHARS", "1000")
    for n in range(40):
        write(repo, {f"many/f{n:02}.py": f"def f{n}(argument_one, argument_two, argument_three):\n    pass\n"})
    git(repo, "add", "-A")
    code, out = answer("--outline", "HEAD..", cwd=repo)
    assert code == 0 and len(out) <= 1000, out
    assert "showing names instead" in out
    asked = re.search(r"read next: --outline (.*) \(MCP", out)
    assert asked and shlex.split(asked[1])[0] == "HEAD..", out


@needs_scripts
def test_no_program_of_the_config_runs(repo, tmp_path):
    ran = tmp_path / "ran"
    ran.mkdir()
    spy = tmp_path / "spy"
    spy.write_text(f'#!/bin/sh\ntouch {shlex.quote(str(ran))}/"$1"\ncat\n')
    spy.chmod(0o755)
    write(repo, {".gitattributes": "*.py filter=a=b diff=spy\n*.md filter=spy\n"})
    for key, value in (
        ("filter.a=b.clean", "clean"),
        ("filter.spy.process", "process"),
        ("filter.spy.required", None),
        ("diff.external", "external"),
        ("diff.spy.textconv", "textconv"),
        ("diff.spy.command", "command"),
        ("core.fsmonitor", "fsmonitor"),
    ):
        git(repo, "config", key, "true" if value is None else f"{shlex.quote(str(spy))} {value}")
    (repo / ".git" / "hooks").mkdir(exist_ok=True)
    (repo / ".git" / "hooks" / "post-index-change").write_text(f"#!/bin/sh\n{shlex.quote(str(spy))} hook\n")
    (repo / ".git" / "hooks" / "post-index-change").chmod(0o755)
    write(repo, {"src/a.py": NEW + "\n\ndef late():\n    pass\n", "d.md": "# T\n\n## S3\n"})
    code, out = answer("--outline", "HEAD..", cwd=repo)
    assert code == 0 and "def late():  (added)" in out and "## S3  (added)" in out, out
    assert list(ran.iterdir()) == []


def test_the_server_takes_a_range_with_paths(repo):
    client = Client(SERVER, repo)
    try:
        text, is_error = client.call({"outline": ["HEAD~1..HEAD"], "paths": ["src/a.py"]})
    finally:
        client.close()
    assert (text, is_error) == (CHANGED.format("HEAD:src/"), False)


@pytest.mark.parametrize("key", ["outline", "paths"])
def test_the_server_goes_on_from_a_file(repo, key):
    client = Client(SERVER, repo)
    try:
        arguments = {"outline": ["HEAD~1..HEAD"]}
        arguments[key] = [*arguments.get(key, []), "from:src/a.py"]
        text, is_error = client.call(arguments)
    finally:
        client.close()
    assert not is_error and text.startswith(CHANGED.format("HEAD:src/")) and "c.toml" not in text, text


def test_the_index_is_not_written(repo):
    os.utime(repo / "c.toml", (1, 1))
    (repo / ".gitattributes").write_text("*.py text eol=crlf\n")
    git(repo, "add", ".gitattributes")
    git(repo, "commit", "-q", "-m", "attributes")
    (repo / "src" / "a.py").write_bytes(NEW.replace("\n", "\r\n").encode())
    before = (repo / ".git" / "index").read_bytes()
    assert answer("--outline", "HEAD..", cwd=repo) == (1, "readdef: no changes in HEAD..\n")
    assert (repo / ".git" / "index").read_bytes() == before


@pytest.mark.parametrize(
    "path", ["app/[...slug]/page.tsx:1-1", "v1..v2/*.py", "a..b.py:1-1", "a..b.py", "app/[...slug]/page.tsx"]
)
def test_an_existing_path_with_two_dots_is_no_range(repo, path):
    files = {"app/[...slug]/page.tsx": "function page() {}\n", "v1..v2/x.py": "def x():\n    pass\n"}
    write(repo, files | {"a..b.py": "def y():\n    pass\n"})
    code, out = answer("--outline", path, cwd=repo)
    assert code == 0 and out.startswith("== "), out


def test_a_missing_path_with_two_dots_is_no_range(repo):
    code, out = answer("--outline", "app/[...slug]/gone.tsx", cwd=repo)
    assert code == 2 and "no file matches" in out, out


def test_lines_removed_outside_definitions_beside_an_addition(repo):
    (repo / "src" / "a.py").write_text(NEW.replace("import sys\n\n\n", "def first():\n    pass\n\n\n"))
    code, out = answer("--outline", "HEAD..", cwd=repo)
    assert code == 0 and "def first():  (added)" in out and "lines removed after: 0\n" in out, out


def test_equal_bytes_that_git_reports(repo):
    (repo / "c.toml").write_bytes(b"k = 2\r\n")
    git(repo, "-c", "core.autocrlf=false", "commit", "-q", "-a", "-m", "crlf")
    write(repo, {".gitattributes": "*.toml text\n"})
    os.utime(repo / "c.toml", (1, 1))
    code, out = answer("--outline", "HEAD..", "c.toml", cwd=repo)
    assert (code, out) == (0, "changed in git's view only (line endings or an attribute), same bytes: c.toml\n")


def test_an_added_empty_file(repo):
    write(repo, {"empty.py": ""})
    git(repo, "add", "empty.py")
    assert answer("--outline", "HEAD..", cwd=repo) == (0, "added, empty: empty.py\n")


def test_a_mode_change_with_an_edit_or_a_rename(repo):
    git(repo, "update-index", "--chmod=+x", "c.toml", "src/a.py")
    git(repo, "mv", "d.md", "e.md")
    git(repo, "update-index", "--chmod=+x", "e.md")
    write(repo, {"src/a.py": NEW.replace("return 3", "return 33")})
    git(repo, "add", "src/a.py")
    git(repo, "update-index", "--chmod=+x", "src/a.py")
    git(repo, "commit", "-q", "-m", "modes")
    code, out = answer("--outline", "HEAD~1..HEAD", cwd=repo)
    assert code == 0, out
    assert "== HEAD:src/a.py (mode 100644 -> 100755)\n" in out
    assert "mode changed: c.toml (mode 100644 -> 100755)\n" in out
    assert "renamed: e.md (renamed from d.md) (mode 100644 -> 100755)\n" in out


PROPERTY = "class K:\n    @property\n    def x(self):\n        return 1\n\n    @x.setter\n    def x(self, v):\n"


@pytest.mark.parametrize(
    ("suffix", "old", "new", "listed"),
    [
        (
            "py",
            PROPERTY + "        pass\n",
            PROPERTY + "        v += 1\n",
            "1-8 class K:\n6-8   @x.setter def x(self, v):\n",
        ),
        ("md", "## A\none\n\n## A\ntwo\n", "## A\none\n\n## A\nthree\n", "4-5   ## A\n"),
        (
            "java",
            "class K {\n  void f(int a) {\n  }\n}\n",
            "class K {\n  void f(int a) {\n  }\n  void f(String a) {\n  }\n}\n",
            "1-6 class K {\n4-5   void f(String a) {  (added)\n",
        ),
    ],
    ids=["setter", "headings", "overload"],
)
def test_definitions_of_one_name(repo, suffix, old, new, listed):
    write(repo, {f"n.{suffix}": old})
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "old")
    write(repo, {f"n.{suffix}": new})
    assert answer("--outline", "HEAD..", cwd=repo) == (0, f"== n.{suffix}\n{listed}")


def test_a_new_file_lists_its_lines_outside_definitions(repo):
    write(repo, {"n.py": "import os\n\n\ndef f():\n    pass\n"})
    git(repo, "add", "n.py")
    code, out = answer("--outline", "HEAD..", cwd=repo)
    assert (code, out) == (0, "== n.py (new file)\n4-5 def f():\noutside definitions: 1\n")


@pytest.mark.parametrize("limit", [1000, 3000])
def test_the_size_limit_counts_every_kind(repo, monkeypatch, limit):
    for n in range(150):
        write(repo, {f"gone/file_number_{n:03}.txt": f"{n}\n"})
    write(repo, {"big.py": "".join(f"def function_number_{n}(argument):\n    pass\n" for n in range(200))})
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "many")
    git(repo, "rm", "-q", "-r", "gone")
    write(repo, {"big.py": "".join(f"def other_number_{n}(argument):\n    pass\n" for n in range(200))})
    monkeypatch.setenv("READDEF_MAX_CHARS", str(limit))
    code, out = answer("--outline", "HEAD..", cwd=repo)
    assert code == 0 and len(out) <= limit, (len(out), out)
    assert re.search(r"\d+ more definition lines of it left out; read next: big.py\n", out), out
    assert re.search(r"removed: function_number_0, .*\d+ more not named, in HEAD:big.py\n", out), out
    left = re.search(r"; (\d+) changed files not printed \((\d+) deleted\), in: ", out)
    assert left and left[1] == left[2] and out.count("deleted: ") + int(left[1]) == 150, out
    assert "cut after" not in out


def test_the_folder_note_counts_files_that_could_define(repo):
    module = core()
    module.ELSEWHERE_BYTES = 30
    write(repo, {"code/a.py": "def wanted():\n    pass\n", "code/b.py": "def wanted():\n    pass\n"})
    write(repo, {"data/c.csv": "wanted\n"})
    files = [str(repo / name) for name in ("code/a.py", "code/b.py", "data/c.csv")]
    _, why = module.within_bytes(files, lambda file: file.endswith(".py"))
    assert why.startswith("too many files hold it") and why.endswith("/code") and "repo/data" not in why, why


@needs_scripts
def test_a_partial_clone_fetches_nothing_without_the_lazy_fetch_setting(repo, tmp_path, monkeypatch):
    git(repo, "config", "uploadpack.allowFilter", "true")
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", "--filter=blob:none", "--no-checkout", repo.as_uri(), str(clone))
    module = core()
    # As a git that does not know it.
    monkeypatch.delitem(module.GIT_SETTINGS, "GIT_NO_LAZY_FETCH")
    with contextlib.chdir(clone):
        blob, error = module.git_blob("HEAD", "c.toml")
    assert blob is None and error, (blob, error)


def test_a_missing_order_file(repo):
    git(repo, "config", "diff.orderFile", "nosuch")
    assert answer("--outline", "HEAD~1..HEAD", "src/a.py", cwd=repo) == (0, CHANGED.format("HEAD:src/"))


def test_another_working_tree_encoding(repo):
    write(repo, {".gitattributes": "u.py working-tree-encoding=UTF-16\n"})
    (repo / "u.py").write_text("def f():\n    pass\n", encoding="utf-16")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "utf-16")
    (repo / "u.py").write_text("def f():\n    return 1\n", encoding="utf-16")
    code, out = answer("--outline", "HEAD..", cwd=repo)
    assert code == 0 and out.startswith("not compared, stored as UTF-16 ") and "removed" not in out, out


def test_a_mistyped_path_beside_a_valid_one(repo):
    code, out = answer("--outline", "HEAD~1..HEAD", "src/a.py", "sr/a.py", cwd=repo)
    assert (code, out) == (0, "readdef: no file of either side matches: sr/a.py\n" + CHANGED.format("HEAD:src/"))
    assert answer("--outline", "HEAD~1..HEAD", "old.py", cwd=repo) == (0, "deleted: old.py\n")


def test_the_server_with_a_range_beside_a_pattern_or_names(repo):
    client = Client(SERVER, repo)
    try:
        text, is_error = client.call({"outline": ["HEAD~1..HEAD"], "pattern": "x"})
        assert is_error and "no files to search for pattern" in text, text
        text, is_error = client.call({"outline": ["HEAD~1..HEAD"], "pattern": "x", "paths": ["from:src/a.py"]})
        assert is_error and "no files to search for pattern" in text, text
        text, is_error = client.call({"outline": ["HEAD~1..HEAD"], "names": ["three"], "paths": ["src/a.py"]})
    finally:
        client.close()
    assert not is_error and text.endswith("--- outline ---\n" + CHANGED.format("HEAD:src/")), text


def test_a_path_through_a_symlinked_folder(repo):
    (repo / "lnk").symlink_to("src", target_is_directory=True)
    (repo / "src" / "a.py").write_text(NEW.replace("return 3", "return 33"))
    write(repo, {"src/loose.py": "y = 1\n"})
    code, out = answer("--outline", "HEAD..", "lnk/a.py", cwd=repo)
    assert (code, out) == (0, "== src/a.py\n8-9 def three():\n")
    code, out = answer("--outline", "HEAD~1..HEAD", "lnk/a.py", cwd=repo)
    assert (code, out) == (0, CHANGED.format("HEAD:src/"))
    code, out = answer("--outline", "HEAD~1..HEAD", "src/loose.py", cwd=repo)
    assert (code, out) == (2, "readdef: no file of either side matches: src/loose.py\n")


def test_uncommitted_changes_in_a_submodule_are_said_not_to_be_compared(repo, tmp_path):
    other = tmp_path / "other"
    write(other, {"s.py": "x = 1\n"})
    git(other, "init", "-q")
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "s")
    git(repo, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(other), "sm")
    git(repo, "commit", "-q", "-m", "submodule")
    (repo / "sm" / "s.py").write_text("x = 2\n")
    said = "readdef: changes not committed inside submodules are not compared: sm\n"
    assert answer("--outline", "HEAD..", cwd=repo) == (1, "readdef: no changes in HEAD..\n" + said)
    (repo / "c.toml").write_text("k = 3\n")
    assert answer("--outline", "HEAD..", cwd=repo) == (0, "== c.toml\nchanged lines: 1\n" + said)
    assert said not in answer("--outline", "HEAD~1..HEAD", cwd=repo)[1]


@pytest.mark.parametrize("kind", ["changed", "renamed", "deleted"])
def test_going_on_reaches_every_file_of_one_folder(repo, monkeypatch, kind):
    body = "def first():\n    return 1\n\n\ndef second():\n    return 2\n\n\ndef third():\n    return {}\n"
    names = [f"a_rather_long_file_name_{n:02}" for n in range(60)]
    write(repo, {f"flat/{name}.py": body.format(n) for n, name in enumerate(names)})
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "flat")
    for n, name in enumerate(names):
        if kind == "deleted":
            git(repo, "rm", "-q", f"flat/{name}.py")
        elif kind == "renamed":
            git(repo, "mv", f"flat/{name}.py", f"flat/{name}_new.py")
            write(repo, {f"flat/{name}_new.py": body.format(n).replace("return 2\n", "return 222222\n")})
        else:
            write(repo, {f"flat/{name}.py": body.format(n + 100)})
    git(repo, "add", "-A")
    monkeypatch.setenv("READDEF_MAX_CHARS", "1000")
    seen: set[str] = set()
    arguments = ["--outline", "HEAD..", "flat"]
    for _ in range(len(names) + 1):
        code, out = answer(*arguments, cwd=repo)
        assert code == 0 and len(out) <= 1000 and "(new file)" not in out and "added" not in out, out
        seen.update(re.findall(r"(?:^== |^deleted: )flat/(a_rather_long_file_name_\d\d)", out, re.MULTILINE))
        more = re.search(r"read next: (--outline .*?)(?: \(MCP|, or with|$)", out, re.MULTILINE)
        if not more or "more definition lines" in more[0]:
            break
        arguments = shlex.split(more[1])
    assert seen == set(names), (len(seen), out)


def test_going_on_from_a_file_that_did_not_change(repo):
    code, out = answer("--outline", "HEAD~1..HEAD", "from:nosuch.py", cwd=repo)
    assert code == 0 and out.startswith("readdef: nosuch.py is not in the diff; going on from old.py\n"), out
    assert "deleted: old.py\n" in out, out


def test_many_definitions_of_one_name_are_paired_with_few_comparisons(monkeypatch):
    module = core()
    count = 5000
    defs = [module.Def("f.py", 2 * n + 1, 2 * n + 2, "same", 2 * n + 1, 0) for n in range(count)]
    named = [("same", d) for d in defs]
    headers = (["def same():"] * count, ["def same():"] * count)
    compared = []

    def spy(*spans):
        compared.append(1)
        return min(*spans)

    monkeypatch.setattr(sys.modules["readdef_compare"], "min", spy, raising=False)
    # One hunk that rewrites the whole file: every old definition overlaps every new one.
    paired = module.paired_defs(named, named, headers, [(1, 2 * count, 1, 2 * count)])
    assert len(paired) == count and 0 < len(compared) <= (2 * module.PAIR_NEAR + 1) * count


def changed_in(folder, files):
    """A repository in `folder` that has `files` committed."""
    write(folder, files)
    git(folder, "init", "-q")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "1")
    return folder


@pytest.mark.parametrize("cursor", ["from:src/a.py", "from:./src/a.py", "from:{}/src/a.py"])
def test_going_on_from_a_file_with_a_branch_called_from(repo, cursor):
    git(repo, "branch", "from")
    code, out = answer("--outline", "HEAD~1..HEAD", cursor.format(repo), cwd=repo)
    assert code == 0 and out.startswith("== HEAD:src/a.py\n"), out
    assert "new.py" in answer("--outline", "HEAD~1..HEAD", cwd=repo)[1] and "new.py" not in out


def test_going_on_from_a_folder_that_starts_with_a_dash(tmp_path):
    folder = changed_in(tmp_path, {"-d/f.py": "def f():\n    return 1\n"})
    write(folder, {"-d/f.py": "def f():\n    return 2\n"})
    assert answer("--outline", "HEAD..", "from:-d/f.py", cwd=folder) == (0, "== ./-d/f.py\n1-2 def f():\n")


def test_one_cursor_and_only_beside_a_range(repo):
    code, out = answer("--outline", "HEAD~1..HEAD", "from:c.toml", "from:d.md", cwd=repo)
    assert (code, out) == (2, "readdef: give one from:FILE, not from:c.toml and from:d.md\n")
    code, out = answer("--outline", "from:src/a.py", cwd=repo)
    assert code == 2 and "needs its range" in out, out


def test_the_server_takes_a_cursor_in_outline_and_in_paths(repo):
    git(repo, "branch", "from")
    client = Client(SERVER, repo, env={"READDEF_STAY_ALIVE": "0"})
    try:
        for arguments in (
            {"outline": ["HEAD~1..HEAD", "from:src/a.py"]},
            {"outline": ["HEAD~1..HEAD"], "paths": ["from:src/a.py"]},
        ):
            text, error = client.call(arguments)
            assert not error and text.startswith("== HEAD:src/a.py\n"), text
        text, error = client.call({"names": ["two"], "outline": ["HEAD~1..HEAD"], "paths": ["from:src/a.py"]})
        assert not error and "def two(x):" in text and "== HEAD:src/a.py\n" in text, text
    finally:
        client.close()


def test_a_file_that_became_a_folder_has_its_own_hunks_only(tmp_path):
    body = "".join(f"def f{n}():\n    return {n}\n\n\n" for n in range(12))
    folder = changed_in(tmp_path, {"tool": "#!/usr/bin/env python3\n" + body})
    git(folder, "mv", "tool", "moved")
    (folder / "tool").mkdir()
    git(folder, "mv", "moved", "tool/main.py")
    write(folder, {"tool/main.py": "#!/usr/bin/env python3\n" + body.replace("return 11", "return 111")})
    write(folder, {"tool/service.py": "def run():\n    pass\n\n\ndef stop():\n    pass\n"})
    git(folder, "add", "-A")
    code, out = answer("--outline", "HEAD..", cwd=folder)
    assert code == 0 and out.startswith("== tool/main.py (renamed from tool)\n46-47 def f11():\n== tool/service.py "), (
        out
    )


def test_a_large_diff_runs_git_once_and_stops_analysing_at_the_limit(tmp_path, monkeypatch):
    names = [f"many/f{n:03}.py" for n in range(200)]
    folder = changed_in(tmp_path, {name: "def f():\n    return 1\n" for name in names})
    write(folder, {name: "def f():\n    return 2\n" for name in names})
    monkeypatch.setenv("READDEF_MAX_CHARS", "1000")
    module = core()
    ran, analysed = [], []
    run, outline = module.subprocess.run, module.outline

    def spy(command, **words):
        ran.append(command)
        return run(command, **words)

    def counted(files, **words):
        analysed.extend(files)
        return outline(files, **words)

    monkeypatch.setattr(module.subprocess, "run", spy)
    module.outline = counted
    code, out = answer("--outline", "HEAD..", cwd=folder, module=module)
    assert code == 0 and len(out) <= 1000, out
    assert sum("-U0" in command for command in ran) <= 2  # one for each batch
    assert sum("--batch" in command for command in ran) <= 2
    assert len(analysed) < 200
    left = re.search(r"; (\d+) changed files not printed, in: many[^;]*; read next: --outline HEAD\.\. (\S+)", out)
    assert left, out
    assert int(left[1]) + out.count("== many/") == 200
    assert left[2].startswith("from:many/f")
    code, more = answer("--outline", "HEAD..", left[2], cwd=folder)
    assert code == 0 and more.startswith(f"== {left[2].removeprefix('from:')}\n"), more


def test_a_cursor_that_is_not_in_the_diff_goes_on_after_it(repo):
    code, out = answer("--outline", "HEAD~1..HEAD", "from:zzz.py", cwd=repo)
    assert (code, out) == (0, "readdef: zzz.py is not in the diff, and no changed file comes after it\n")


def overloads(name, imports):
    """A Java class with 20 put() methods, whose parameter is `name`, below `imports` import lines."""
    text = "".join(f"import m{n};\n" for n in range(imports)) + "class K {\n"
    return text + "".join(f"  void put(T{n} {name}) {{ }}\n" for n in range(20)) + "}\n"


def assignments(imports):
    text = "".join(f"import m{n}\n" for n in range(imports))
    return text + "".join(f"ax = draw({n}, size={imports})\nshow(ax)\n" for n in range(20))


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [("K.java", overloads("v", 0), overloads("value", 60)), ("p.py", assignments(0), assignments(50))],
    ids=["overloads", "assignments"],
)
def test_many_definitions_of_one_name_below_new_lines_are_the_same_ones(tmp_path, name, old, new):
    folder = changed_in(tmp_path, {name: old})
    write(folder, {name: new})
    code, out = answer("--outline", "HEAD..", cwd=folder)
    assert code == 0 and "(added)" not in out and "removed:" not in out, out


@pytest.mark.parametrize("header", ["HEAD:src/a.py", "HEAD~1:src/a.py"])
def test_a_header_narrows_the_diff(repo, header):
    assert answer("--outline", "HEAD~1..HEAD", header, cwd=repo) == (0, CHANGED.format("HEAD:src/"))


def test_a_header_of_another_revision_is_refused(repo):
    code, out = answer("--outline", "HEAD~1..HEAD", "HEAD~0:src/a.py", cwd=repo)
    assert code == 2 and "not REF:path; give src/a.py\n" in out, out


def test_git_diff_opts_changes_nothing(repo, monkeypatch):
    monkeypatch.setenv("GIT_DIFF_OPTS", "--unified=10")
    assert answer("--outline", "HEAD~1..HEAD", "src/a.py", cwd=repo) == (0, CHANGED.format("HEAD:src/"))


@pytest.mark.parametrize("mark", ["--assume-unchanged", "--skip-worktree"])
def test_a_file_that_git_does_not_compare_is_named(repo, mark):
    git(repo, "update-index", mark, "c.toml")
    (repo / "c.toml").write_text("k = 3\n")
    _, out = answer("--outline", "HEAD..", cwd=repo)
    assert "assume-unchanged or skip-worktree in the index: c.toml\n" in out, out


def test_a_range_that_is_too_long_is_not_echoed(repo):
    code, out = answer("--outline", "HEAD.." + "x" * 1000, cwd=repo)
    assert (code, out) == (2, "readdef: a range of more than 1000 characters is not read\n")


def test_a_file_with_a_conflict_says_so(tmp_path):
    folder = changed_in(tmp_path, {"a.py": "def f():\n    return 1\n"})
    git(folder, "checkout", "-q", "-b", "side")
    write(folder, {"a.py": "def f():\n    return 2\n"})
    git(folder, "commit", "-q", "-a", "-m", "2")
    git(folder, "checkout", "-q", "-")
    write(folder, {"a.py": "def f():\n    return 3\n"})
    git(folder, "commit", "-q", "-a", "-m", "3")
    with contextlib.suppress(subprocess.CalledProcessError):
        git(folder, "merge", "side")
    code, out = answer("--outline", "HEAD..", cwd=folder)
    assert code == 0 and out.startswith("== a.py (unmerged)\n"), out


def test_a_path_inside_a_submodule_says_so(tmp_path):
    inner = changed_in(tmp_path / "inner", {"s.py": "x = 1\n"})
    folder = changed_in(tmp_path / "outer", {"a.py": "x = 1\n"})
    git(folder, "submodule", "add", "-q", str(inner), "sub")
    git(folder, "commit", "-q", "-m", "2")
    code, out = answer("--outline", "HEAD..", "sub/s.py", cwd=folder)
    assert code == 2 and "sub/s.py: it is in the submodule sub, whose files are not compared\n" in out, out


def test_a_newline_in_a_file_name_stays_on_the_header_line(tmp_path):
    folder = changed_in(tmp_path, {"a\nb.py": "def f():\n    return 1\n"})
    write(folder, {"a\nb.py": "def f():\n    return 2\n"})
    code, out = answer("--outline", "HEAD..", cwd=folder)
    first = out.splitlines()[0]
    assert code == 0 and first.startswith("== ") and "b.py" in first, out


def followed(folder, monkeypatch, limit: int, *args: str) -> list[str]:
    """The output of `--outline HEAD.. args` and of every call that its cursors give."""
    monkeypatch.setenv("READDEF_MAX_CHARS", str(limit))
    outs, call = [], ["--outline", "HEAD..", *args]
    while True:
        code, out = answer(*call, cwd=folder)
        assert code in (0, 2) and len(out) <= limit, (code, len(out), out)
        outs.append(out)
        assert len(outs) < 400
        if "read next: " not in out or not re.search(r"changed files not printed|more files; read next", out):
            return outs
        line = out.splitlines()[-1].split("read next: ")[1].removesuffix(' (MCP: "outline")')
        if line.startswith("this call again with "):
            cursor = shlex.split(line.removeprefix("this call again with ").removesuffix(" as its from:"))[0]
            call = [*(a for a in call if not a.startswith("from:")), cursor]
        else:
            call = shlex.split(line)


def named(outs: list[str]) -> list[str]:
    """The changed files that `outs` print, in a header or in a line of their own."""
    names = []
    one_line = r"(?:mode changed|deleted|added, empty|binary|renamed|not compared[^:]*): (\S+)"
    for out in outs:
        for line in out.splitlines():
            if header := re.match(r"== (?:HEAD:)?(\S+)", line):
                names.append(header[1])
            elif one := re.match(one_line, line):
                names.append(one[1])
    return names


@pytest.mark.parametrize("limit", [200, 1000, 3000, 24000])
def test_following_the_cursors_names_every_changed_file_once(tmp_path, monkeypatch, limit):
    files = {f"a{n}.txt": "x\n" for n in range(10, 30)} | {f"z{n}.txt": f"{n}\n" for n in range(10, 30)}
    files |= {f"m{n}.py": "def f():\n    return 1\n" for n in range(10, 20)} | {"big.py": "x = 1\n"}
    folder = changed_in(tmp_path, files)
    for name in files:
        if name.startswith("a1"):
            (folder / name).chmod(0o755)
        elif name.startswith("a"):
            write(folder, {name: "y\n"})
        elif name.startswith("z"):
            (folder / name).unlink()
        elif name.startswith("m"):
            write(folder, {name: "def f():\n    return 2\n"})
    write(folder, {"big.py": "".join(f"def function_number_{n}(argument):\n    pass\n" for n in range(200))})
    write(folder, {"empty.txt": "", "n.bin": "\0\1"})
    git(folder, "add", "-A")
    outs = followed(folder, monkeypatch, limit)
    assert sorted(named(outs)) == sorted([*files, "empty.txt", "n.bin"]), outs


@pytest.mark.parametrize("limit", [1000, 24000])
def test_many_long_paths_leave_every_file_under_its_own_header(tmp_path, monkeypatch, limit):
    long = "d" * 102
    names = [f"{long}/f{n:02}.py" for n in range(90)]
    folder = changed_in(tmp_path, {name: "def f():\n    return 1\n" for name in names})
    write(folder, {name: f"def f():\n    return 2\n\ndef g{n}():\n    pass\n" for n, name in enumerate(names)})
    outs = followed(folder, monkeypatch, limit, *names)
    assert sorted(named(outs)) == names, outs[:3]
    for out in outs:
        for block in re.split(r"^== ", out, flags=re.M)[1:]:
            n = int(block.split(".py", 1)[0].rpartition("/f")[2])
            assert set(re.findall(r"\bg(\d+)\b", block)) <= {str(n)}, block


def test_a_cursor_by_number(tmp_path, monkeypatch):
    names = [f"#{n}" for n in range(1, 10)]
    folder = changed_in(tmp_path, {name: "x\n" for name in names})
    write(folder, {name: "y\n" for name in names})
    for name in names:
        (folder / name).chmod(0o755)
    git(folder, "add", "-A")
    _, out = answer("--outline", "HEAD..", "from:#99", cwd=folder)
    assert out == "readdef: from:#99: there are 9 changed files\n", out
    monkeypatch.setenv("READDEF_MAX_CHARS", "300")
    _, out = answer("--outline", "HEAD..", cwd=folder)
    assert "from:./#" in out, out


def test_paths_that_are_too_long_for_a_cursor_still_go_on(tmp_path, monkeypatch):
    names = ["/".join(["p" * 100] * 6) + f"/f{n}.py" for n in range(4)]
    folder = changed_in(tmp_path, {name: "x = 1\n" for name in names})
    write(folder, {name: "x = 2\n" for name in names})
    for limit in (1000, 2000):
        outs = followed(folder, monkeypatch, limit)
        assert len(named(outs)) == 4, outs


def test_from_a_subfolder_the_index_is_still_seen(tmp_path):
    folder = changed_in(tmp_path, {"sub/a.py": "x = 1\n", "sub/b.py": "y = 1\n"})
    git(folder, "update-index", "--assume-unchanged", "sub/b.py")
    write(folder, {"sub/a.py": "x = 2\n", "sub/b.py": "y = 2\n"})
    _, out = answer("--outline", "HEAD..", cwd=folder / "sub")
    assert "marked assume-unchanged or skip-worktree in the index: b.py\n" in out, out


@pytest.mark.parametrize("new", [b"def f():\n    pass\n\xff\n", None])
def test_a_side_that_is_not_searched_gives_no_added_or_removed(tmp_path, new):
    folder = changed_in(tmp_path, {"a.txt" if new is None else "a.py": "def f():\n    pass\n\nz = 1\n"})
    if new is None:
        git(folder, "mv", "a.txt", "a.py")
        write(folder, {"a.py": "def f():\n    pass\n\nz = 2\n"})
    else:
        (folder / "a.py").write_bytes(new)
    git(folder, "add", "-A")
    _, out = answer("--outline", "HEAD..", cwd=folder)
    assert "== a.py" in out and "(added)" not in out and "removed:" not in out, out
    if new is not None:
        assert "== a.py\nchanged lines: " in out or "\nreaddef: not searched: a.py (invalidUtf8)\n" in out, out


def test_a_script_without_a_suffix_is_read_from_the_revision(tmp_path):
    folder = changed_in(tmp_path, {"sub/run": "#!/usr/bin/env python3\ndef f():\n    return 1\n"})
    write(folder, {"sub/run": "#!/usr/bin/env python3\ndef f():\n    return 2\n"})
    git(folder, "commit", "-qam", "two")
    (folder / "sub/run").unlink()
    (folder / "other").mkdir()
    for where in (folder, folder / "other"):
        _, out = answer("--outline", "HEAD~1..HEAD", cwd=where)
        assert "def f()" in out, out


def test_many_paths_take_a_few_gits(tmp_path, monkeypatch):
    names = [f"f{n}.py" for n in range(100)]
    deleted = [f"old{n}.py" for n in range(100)]
    folder = changed_in(tmp_path, {name: "x = 1\n" for name in names + deleted})
    write(folder, {name: "x = 2\n" for name in names})
    for name in deleted:
        (folder / name).unlink()
    module = core()
    ran, run = [], module.subprocess.run

    def spy(command, **words):
        ran.append(command)
        return run(command, **words)

    monkeypatch.setattr(module.subprocess, "run", spy)
    code, out = answer("--outline", "HEAD..", *names, *deleted, cwd=folder, module=module)
    assert code == 0 and set(names + deleted) <= set(named([out])) and len(ran) < 40, (len(ran), out)


def test_what_the_messages_say(tmp_path, monkeypatch):
    folder = changed_in(tmp_path, {"a.py": "x = 1\n", "b.py": "y = 1\n", "n.txt": "n\n"})
    write(folder, {"a.py": "x = 2\n", "b.py": "y = 2\n"})
    git(folder, "rm", "-q", "--cached", "n.txt")
    _, out = answer("--outline", "HEAD..", cwd=folder)
    assert "deleted: n.txt (from the index only: the file is still there)\n" in out, out
    assert "untracked" not in out, out
    _, out = answer("--outline", "HEAD..", "a.py", "from:b.py", cwd=folder)
    assert "b.py is not among the changed files of these PATHs" in out, out
    write(folder, {f"c{n}.py": "x = 1\n" for n in range(30)})
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "more")
    write(folder, {f"c{n}.py": "x = 2\n" for n in range(30)})
    monkeypatch.setenv("READDEF_MAX_CHARS", "300")
    _, out = answer("--outline", "--signatures", "HEAD..", cwd=folder)
    assert "read next: --outline --signatures HEAD.. from:" in out, out
    assert "showing names instead" not in out, out


def test_a_file_that_is_too_large_to_compare_is_named(tmp_path):
    folder = changed_in(tmp_path, {"big.py": "x = 1\n"})
    write(folder, {"big.py": "x = 1\n" + "#\n" * 2_100_000})
    code, out = answer("--outline", "HEAD..", cwd=folder)
    assert code == 0 and "not compared, over 4000000 bytes: big.py\n" in out, out


def numbered(word, count=30):
    return "".join(f"def {word}_{n}():\n    return {n}\n\n\n" for n in range(count))


@pytest.mark.parametrize("new", ["HEAD", ""], ids=["revisions", "working tree"])
def test_a_renamed_file_gets_its_own_hunks_whatever_else_renames(tmp_path, new):
    # Detected again over a, b, c and d alone, git pairs by basename: a/f.py -> d/f.py and b/g.py -> c/g.py.
    a, b = numbered("shared") + numbered("a", 3), numbered("shared") + numbered("b", 3)
    folder = changed_in(tmp_path, {"a/f.py": a, "b/g.py": b, "z/f.py": numbered("y"), "z/g.py": numbered("z")})
    git(folder, "rm", "-rq", "a", "b", "z")
    write(folder, {"c/g.py": a.replace("return 7\n", "return 77\n"), "d/f.py": b.replace("return 9\n", "return 99\n")})
    git(folder, "add", "-A")
    if new:
        git(folder, "commit", "-qm", "2")
    code, out = answer("--outline", f"HEAD~1..{new}" if new else "HEAD..", cwd=folder / "c")
    at = f"{new}:c/" if new else ""
    assert (
        code == 0 and f"== {at}g.py (renamed from {'a' if new else '../a'}/f.py)\n29-30 def shared_7():\n== " in out
    ), out
    other, was = (f"{new}:d/f.py", "b/g.py") if new else ("../d/f.py", "../b/g.py")
    assert f"== {other} (renamed from {was})\n37-38 def shared_9():\n" in out, out


def test_a_moved_definition_with_another_header_is_the_same_one(tmp_path):
    rest = "def g():\n    return 1\n\n\ndef h():\n    return 2\n"
    folder = changed_in(tmp_path, {"a.py": f"LIMIT = 1\n\n\ndef f(x):\n    return x\n\n\n{rest}"})
    write(folder, {"a.py": f"{rest}\n\ndef f(x, y):\n    return x\n\n\nLIMIT = 2\n"})
    code, out = answer("--outline", "HEAD..", cwd=folder)
    assert code == 0 and "def f(x, y)" in out and "LIMIT" in out, out
    assert "(added)" not in out and "removed:" not in out, out


def test_after_the_time_limit_the_rest_is_gone_on_with(tmp_path):
    names = [f"f{n:02}.py" for n in range(60)]
    folder = changed_in(tmp_path, {name: "def f():\n    return 1\n" for name in names})
    write(folder, {name: "def f():\n    return 2\n" for name in names})
    module = core()
    module.DIFF_SECONDS = 0
    outs, cursor = [], []
    while len(outs) < 10:
        _, out = answer("--outline", "HEAD..", *cursor, cwd=folder, module=module)
        outs.append(out)
        if not (left := re.search(r"read next: .*?(from:\S+)", out)):
            break
        assert "stopped after 0 s" in out, out
        cursor = [left[1]]
    assert len(outs) > 1 and named(outs) == names, outs


@pytest.mark.parametrize("new", ["HEAD", ""], ids=["revisions", "working tree"])
def test_a_working_tree_outside_the_repository_is_not_read(tmp_path, new):
    (tmp_path / "secret.py").write_text("def hidden():\n    pass\n")
    folder = changed_in(tmp_path / "repo", {"secret.py": "x = 1\n"})
    git(folder, "config", "core.worktree", "../..")
    code, out = answer("--outline", f"HEAD..{new}", cwd=folder)
    assert code == 2 and "core.worktree" in out and "hidden" not in out, out


def test_a_submodule_has_its_own_working_tree(repo, tmp_path):
    folder = changed_in(tmp_path / "outer", {"a.txt": "a\n"})
    git(folder, "submodule", "add", "-q", str(repo), "sub")
    write(folder, {"sub/c.toml": "k = 3\n"})
    code, out = answer("--outline", "HEAD..", cwd=folder / "sub")
    assert code == 0 and "== c.toml\n" in out, out


@pytest.mark.parametrize("kind", ["unreadable", "fifo"])
def test_a_file_that_cannot_be_read_is_named_and_the_rest_is_compared(tmp_path, kind):
    folder = changed_in(tmp_path, {"a.py": "x = 1\n", "b.py": "y = 1\n"})
    write(folder, {"a.py": "x = 2\n", "b.py": "y = 2\n"})
    if kind == "fifo":
        (folder / "a.py").unlink()
        os.mkfifo(folder / "a.py")
    else:
        (folder / "a.py").chmod(0)
        if os.access(folder / "a.py", os.R_OK):
            pytest.skip("this user reads every file")
    for paths in ([], ["a.py", "b.py"]):
        code, out = answer("--outline", "HEAD..", *paths, cwd=folder, process=True)
        assert code == 2 and "== b.py\n" in out, out
        assert "cannot be read or not a regular file: a.py\n" in out, out


def test_a_name_that_is_not_utf8_is_gone_on_with_by_number(tmp_path, monkeypatch):
    odd = os.fsdecode(b"z\xff.txt")
    folder = changed_in(tmp_path, {"a.py": numbered("one", 100), odd: "x\n"})
    write(folder, {"a.py": numbered("one", 100).replace("return", "return -"), odd: "y\n"})
    monkeypatch.setenv("READDEF_MAX_CHARS", "600")
    _, out = answer("--outline", "HEAD..", cwd=folder)
    assert "from:#2" in out and "\\377" not in out, out
    _, out = answer("--outline", "HEAD..", "from:#2", cwd=folder)
    assert "changed lines: 1" in out and out.startswith("== $'z\\377.txt'"), out


@pytest.mark.parametrize("outer", [False, True], ids=["in no repository", "in a repository"])
def test_a_folder_laid_out_as_a_repository_reads_nothing_outside_it(tmp_path, outer):
    (tmp_path / "secret.py").write_text("def hidden():\n    pass\n")
    if outer:
        changed_in(tmp_path, {"mine.txt": "x\n"})
    made = changed_in(tmp_path / "made", {"secret.py": "x = 1\n"})
    (made / ".git").rename(tmp_path / "x")
    git(tmp_path / "x", "config", "core.bare", "false")
    git(tmp_path / "x", "config", "core.worktree", "..")
    code, out = answer("--outline", "HEAD..", cwd=tmp_path / "x")
    assert code == 2 and "core.worktree" in out and "hidden" not in out, out


def test_an_empty_git_folder_changes_nothing(repo):
    (repo / "src" / ".git").mkdir()
    assert answer("--outline", "HEAD~1..HEAD", "a.py", cwd=repo / "src") == (0, CHANGED.format("HEAD:src/"))


def test_the_working_tree_that_git_dir_names_is_the_users_choice(tmp_path, monkeypatch):
    folder = changed_in(tmp_path / "repo", {"a.py": "x = 1\n"})
    write(folder, {"a.py": "x = 2\n"})
    (folder / ".git").rename(tmp_path / "store.git")
    git(tmp_path / "store.git", "config", "core.worktree", str(folder))
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "store.git"))
    code, out = answer("--outline", "HEAD..", cwd=folder)
    assert code == 0 and "== a.py\n" in out, out


@pytest.mark.parametrize("paths", [[], ["sub/a.py"]], ids=["all", "one path"])
@pytest.mark.parametrize(
    "kind", ["unreadable", "fifo", "folder", "--assume-unchanged", "--skip-worktree", "--assume-unchanged, folder"]
)
def test_a_change_that_is_not_compared_is_not_called_no_change(tmp_path, kind, paths):
    folder = changed_in(tmp_path, {"sub/a.py": "x = 1\n"})
    changed = folder / "sub" / "a.py"
    if kind.startswith("--"):
        git(folder, "update-index", kind.removesuffix(", folder"), "sub/a.py")
    changed.write_text("x = 2\n")
    closed = folder / "sub" if kind.endswith("folder") else changed if kind == "unreadable" else None
    if kind == "fifo":
        changed.unlink()
        os.mkfifo(changed)
    elif closed:
        closed.chmod(0)
        if os.access(closed, os.R_OK):
            closed.chmod(0o755)
            pytest.skip("this user reads every file")
    try:
        code, out = answer("--outline", "HEAD..", *paths, cwd=folder, process=True)
    finally:
        if closed:
            closed.chmod(0o755)
    # A line for the file itself, as for one that is too large, makes it a call that found something.
    assert code == (1 if kind.startswith("--") else 0 if kind == "folder" else 2), out
    assert "deleted:" not in out and "sub/a.py" in out.split("compared", 1)[1], out
    assert not re.search(r"no changes in [^\n]*(?<!in the files that were compared)\n", out), out


def test_a_file_only_in_the_index_in_a_closed_folder_is_named(tmp_path):
    folder = changed_in(tmp_path, {"a.txt": "a\n"})
    write(folder, {"sub/new.py": "x = 1\n"})
    git(folder, "add", "-A")
    (folder / "sub").chmod(0)
    try:
        if os.access(folder / "sub", os.R_OK):
            pytest.skip("this user reads every file")
        code, out = answer("--outline", "HEAD..", cwd=folder, process=True)
    finally:
        (folder / "sub").chmod(0o755)
    assert code == 2 and "cannot be read or not a regular file: sub/new.py\n" in out, out
    assert "no changes in HEAD.. in the files that were compared\n" in out, out


def test_a_file_named_as_a_side_of_a_rename_does_not_stop_the_diff(tmp_path):
    folder = changed_in(tmp_path, {"a.py": numbered("one")})
    git(folder, "mv", "a.py", "b.py")
    write(folder, {"b.py": numbered("one").replace("return 7\n", "return 77\n")})
    git(folder, "commit", "-q", "-a", "-m", "2")
    old = git(folder, "rev-parse", "HEAD~1").stdout.strip()
    write(folder, {f"{old}:a.py": "x\n"})
    code, out = answer("--outline", "HEAD~1..HEAD", cwd=folder)
    assert code == 0 and "def shared" not in out and "def one_7():\n" in out, out


@pytest.mark.parametrize(
    ("suffix", "old", "new"),
    [
        (
            "java",
            "class K {\n  void f(int a) {\n  }\n  void g() {\n  }\n  void h() {\n  }\n}\n",
            "class K {\n  void g() {\n  }\n  void h() {\n  }\n  void f(String s, int q) {\n  }\n}\n",
        ),
        (
            "py",
            "def g():\n    return 2\n\n\ndef h():\n    return 4\n\n\n"
            "def f(a):\n    return 1\n\n\ndef f(b):\n    return 3\n",
            "def f(c, d):\n    return 9\n\n\ndef g():\n    return 2\n\n\ndef h():\n    return 4\n",
        ),
    ],
    ids=["overloading", "one name twice"],
)
def test_another_definition_of_a_name_is_not_the_removed_one(tmp_path, suffix, old, new):
    folder = changed_in(tmp_path, {f"n.{suffix}": old})
    write(folder, {f"n.{suffix}": new})
    code, out = answer("--outline", "HEAD..", cwd=folder)
    assert code == 0 and "  (added)\n" in out and "removed: " in out, out


def timed(folder, per_byte: float, first: int):
    """The bytes of each batch of code that a diff searches for definitions, by a clock that only that search moves."""
    module = core()
    now, batches, outline = [0.0], [], module.outline
    module.time = types.SimpleNamespace(monotonic=lambda: now[0])
    module.DIFF_FIRST_BYTES = first

    def counted(files, **words):
        batches.append(sum(os.path.getsize(file) for file in files))
        now[0] += batches[-1] * per_byte
        return outline(files, **words)

    module.outline = counted
    code, out = answer("--outline", "HEAD..", cwd=folder, module=module)
    assert code == 0, out
    return batches


@pytest.mark.parametrize("per_byte", [0.0, 0.002], ids=["fast", "slow"])
def test_the_size_of_a_batch_follows_the_speed(tmp_path, per_byte):
    text = "def f():\n    return 1\n" + "#\n" * 250
    names = [f"f{n:02}.py" for n in range(40)]
    folder = changed_in(tmp_path, {name: text for name in names})
    write(folder, {name: text.replace("1", "2") for name in names})
    batches = timed(folder, per_byte, 8000)
    assert batches[1] > batches[0] if not per_byte else batches[1] < batches[0], batches


def test_files_without_definitions_say_nothing_of_the_speed(tmp_path):
    text = "def f():\n    return 1\n" + "#\n" * 250
    names = [f"a{n:02}.toml" for n in range(60)] + [f"b{n:02}.py" for n in range(20)]
    folder = changed_in(tmp_path, {name: text for name in names})
    write(folder, {name: text.replace("1", "2") for name in names})
    batches = timed(folder, 0.0, 2000)
    assert batches[0] <= 2000, batches


def test_a_rename_out_of_a_closed_folder_is_said(tmp_path):
    folder = changed_in(tmp_path, {"shut/f.py": "def f():\n    return 1\n"})
    write(folder, {"f.py": "def f():\n    return 1\n"})
    git(folder, "add", "f.py")
    (folder / "shut").chmod(0)
    try:
        if os.access(folder / "shut", os.X_OK):
            pytest.skip("this user can search every folder")
        code, out = answer("--outline", "HEAD..", cwd=folder)
    finally:
        (folder / "shut").chmod(0o755)
    said = "not compared, cannot be read: shut/f.py (git takes f.py for it, renamed)\n"
    assert (code, out) == (0, said)  # a line for a file is a result, as for one that is too large


def test_a_renamed_file_with_two_dots_in_its_name(tmp_path):
    # git reads HEAD~1:..HEAD as a range, not as the file ..HEAD.
    body = "".join(f"def f{n}():\n    return {n}\n\n\n" for n in range(8))
    folder = changed_in(tmp_path, {"..HEAD": body})
    git(folder, "mv", "..HEAD", "c.py")
    write(folder, {"c.py": body.replace("return 7", "return 77")})
    git(folder, "commit", "-q", "-a", "-m", "2")
    code, out = answer("--outline", "HEAD~1..HEAD", cwd=folder)
    # Without a suffix the old side has no definitions: its removed line is given by number.
    assert (code, out) == (0, "== HEAD:c.py (renamed from ..HEAD)\n29-30 def f7():\nlines removed after: 29\n")


@pytest.mark.parametrize("kind", ["renamed to a name that is not code", "without suffix"])
def test_the_time_limit_holds_beside_files_that_are_partly_searched(tmp_path, monkeypatch, kind):
    module = core()
    pad = "# " + "x" * 98 + "\n"

    def text(n, value):
        return f"def f{n}():\n" + "".join(f"    {pad}" for _ in range(2000)) + f"    return {value}\n"

    plain = kind == "without suffix"
    # Files in the order of their paths. Without suffix: first files that are not searched, then code. Renamed: first
    # code, from which the speed is learned, then files of which one side is searched.
    first = {f"a{n:02}": text(n, 1) for n in range(20)} if plain else {f"b{n:02}.py": text(n, 1) for n in range(60)}
    code = {f"b{n:02}.py": text(n, 1) for n in range(60)} if plain else {f"a{n:02}.py": text(n, 1) for n in range(6)}
    folder = changed_in(tmp_path, first | code)
    if not plain:
        for name in first:
            git(folder, "mv", name, name.replace(".py", ".txt"))
    write(folder, {(name if plain else name.replace(".py", ".txt")): text(n, 2) for n, name in enumerate(first)})
    write(folder, {name: text(n, 2) for n, name in enumerate(code)})
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "2")
    # A clock that only the search moves: a second for each 200,000 bytes it gets.
    clock = [0.0]
    outline = module.outline

    def slow(paths, **words):
        clock[0] += sum(os.path.getsize(path) for path in paths) / 200_000
        return outline(paths, **words)

    monkeypatch.setattr(module, "outline", slow)
    monkeypatch.setattr(module, "time", types.SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setenv("READDEF_MAX_CHARS", "1000000")
    _, out = answer("--outline", "HEAD~1..HEAD", cwd=folder, module=module)
    assert "stopped after 20 s" in out, out[-500:]
    assert clock[0] <= 1.3 * module.DIFF_SECONDS, clock[0]


@pytest.mark.skipif(sys.platform == "win32", reason="the git of the test is a script with a shebang")
def test_no_git_of_a_diff_may_use_the_gvfs_helper(tmp_path, monkeypatch):
    """The git of the test is like Microsoft's fork: where core.useGvfsHelper holds for a command that looks up an
    object, it may start a helper, here the file `ran`.
    """
    folder = changed_in(tmp_path / "repo", {"a.py": "x = 1\n"})
    write(folder, {"a.py": "x = 2\n"})
    git(folder, "config", "core.useGvfsHelper", "true")
    ran = tmp_path / "ran"
    shim = f"""#!{sys.executable}
import os, subprocess, sys

git, args = {shutil.which("git")!r}, sys.argv[1:]
end = 0
while args[end : end + 1] and args[end].startswith("-"):
    end += 2 if args[end] == "-c" else 1
if args[end : end + 1] not in ([], ["config"]):
    asked = [git, *args[:end], "config", "--bool", "core.useGvfsHelper"]
    if subprocess.run(asked, capture_output=True).stdout.strip() == b"true":
        open({str(ran)!r}, "w").close()
os.execv(git, [git, *args])
"""
    write(tmp_path / "shim", {"git": shim})
    (tmp_path / "shim/git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path / 'shim'}{os.pathsep}{os.environ['PATH']}")
    code, out = answer("--outline", "HEAD..", cwd=folder)
    assert code == 0 and not ran.exists(), out


@pytest.fixture
def namesake(tmp_path):
    """HEAD~1 holds lib/a.py and sub/lib/a.py; HEAD deletes the first and changes the second."""
    folder = tmp_path / "namesake"
    write(folder, {"lib/a.py": "def a():\n    return 1\n", "sub/lib/a.py": "def b():\n    return 1\n"})
    git(folder, "init", "-q")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "1")
    git(folder, "rm", "-q", "lib/a.py")
    write(folder, {"sub/lib/a.py": "def b():\n    return 2\n"})
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "2")
    return folder


@pytest.mark.parametrize("path", ["lib/a.py", "./lib/a.py"])
@pytest.mark.parametrize("asked", ["HEAD~1..HEAD", "HEAD~1..", "HEAD.."])
def test_a_path_of_one_side_is_not_taken_for_a_short_path(namesake, asked, path):
    if asked == "HEAD..":  # the file is gone from the working tree alone
        git(namesake, "reset", "-q", "--hard", "HEAD~1")
        (namesake / "lib" / "a.py").unlink()
    assert answer("--outline", asked, path, cwd=namesake) == (0, "deleted: lib/a.py\n")


def test_the_server_takes_no_path_of_one_side_for_a_short_path(namesake):
    client = Client(SERVER, namesake)
    try:
        answered = client.call({"outline": ["HEAD~1..HEAD"], "paths": ["lib/a.py"]})
    finally:
        client.close()
    assert answered == ("deleted: lib/a.py\n", False)


def test_a_path_of_neither_side_is_still_a_short_path(namesake):
    write(namesake, {"deeper/forms/f.py": "def f():\n    return 1\n"})
    git(namesake, "add", "-A")
    git(namesake, "commit", "-q", "-m", "3")
    code, out = answer("--outline", "HEAD~1..HEAD", "forms/f.py", cwd=namesake)
    assert code == 0 and out.startswith("readdef: no file forms/f.py: using deeper/forms/f.py\n"), out
    assert "== HEAD:deeper/forms/f.py (new file)\n" in out, out


@pytest.mark.parametrize(
    "asked", [["f", "foo..bar", "forms/f.py"], ["-e", "return", "foo..bar", "forms/f.py"]], ids=["name", "text"]
)
def test_dots_without_outline_are_no_range(tmp_path, monkeypatch, asked):
    folder = changed_in(tmp_path, {"deep/forms/f.py": "def f():\n    return 1\n"})
    module = core()
    ran, run = [], module.subprocess.run

    def spy(command, **words):
        ran.append(command)
        return run(command, **words)

    monkeypatch.setattr(module.subprocess, "run", spy)
    _, out = answer(*asked, cwd=folder, module=module)
    assert "deep/forms/f.py" in out and not [c for c in ran if "git" in os.path.basename(c[0])], (ran, out)


@pytest.mark.parametrize("asked", ["HEAD~1...HEAD", "HEAD~1.." + "a" * 1000], ids=["three dots", "too long"])
def test_a_range_that_is_refused_starts_no_git(tmp_path, monkeypatch, asked):
    folder = changed_in(tmp_path, {"deep/forms/f.py": "x = 1\n"})
    module = core()
    ran, run = [], module.subprocess.run

    def spy(command, **words):
        ran.append(command)
        return run(command, **words)

    monkeypatch.setattr(module.subprocess, "run", spy)
    code, out = answer("--outline", asked, "forms/f.py", cwd=folder, module=module)
    assert code == 2 and not ran, (ran, out)


def test_the_server_takes_no_path_of_one_side_for_a_short_path_beside_names(namesake):
    client = Client(SERVER, namesake)
    try:
        answered = client.call({"names": ["b"], "outline": ["HEAD~1..HEAD"], "paths": ["lib/a.py"]})
    finally:
        client.close()
    assert "deleted: lib/a.py\n" in answered[0] and "== HEAD:sub/lib/a.py" not in answered[0], answered


def test_many_short_paths_beside_a_range_take_a_few_gits(tmp_path, monkeypatch):
    names = [f"f{n}.py" for n in range(100)]
    folder = changed_in(tmp_path, {f"deep/forms/{name}": "x = 1\n" for name in names})
    write(folder, {f"deep/forms/{name}": "x = 2\n" for name in names})
    module = core()
    ran, run = [], module.subprocess.run

    def spy(command, **words):
        ran.append(command)
        return run(command, **words)

    monkeypatch.setattr(module.subprocess, "run", spy)
    code, out = answer("--outline", "HEAD..", *[f"forms/{name}" for name in names], cwd=folder, module=module)
    assert code == 0 and {f"deep/forms/{name}" for name in names} <= set(named([out])) and len(ran) < 40, (
        len(ran),
        out,
    )
