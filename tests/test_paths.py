"""readdef: which files and folders are searched."""

import os
import subprocess
import sys

import pytest
from helpers import DEFINITION, UNSEARCHABLE, answer, block, readdef


def test_several_paths_are_all_searched_and_a_match_is_printed_once(tmp_path):
    for file in ("a.py", "b.py"):
        (tmp_path / file).write_text("def same():\n    pass\n")
    done = readdef("same", "a.py", "b.py", "a.py", cwd=tmp_path)
    assert [line for line in done.stdout.splitlines() if line[:2] == "=="] == ["== a.py:1-2", "== b.py:1-2"]


@pytest.mark.parametrize(
    ("file", "source", "name"),
    [
        ("a.js", "function f() {\n  const ids = items.map((i) => i.id);\n}\n", "ids"),
        ("a.js", "class Klass {\n  count = 0;\n}\n", "count"),
        ("a.ts", "function f() {\n  const value = load(() => 1) as number;\n}\n", "value"),
        ("a.py", "type Pair[T] = tuple[T, T]\n", "T"),
        ("a.c", "int f(int wanted) { return wanted; }\n", "wanted"),
        ("a.c", "int f(int (*wanted)(void)) { return wanted(); }\n", "wanted"),
        ("a.c", "int wanted(int);\nstatic char *wanted(void);\n", "wanted"),
        ("a.c", "void f(void) { wanted(1); }\n", "wanted"),
        ("a.c", "struct wanted;\nstruct wanted value;\nextern int wanted;\n", "wanted"),
        ("a.c", "typedef int row_t[wanted];\n", "wanted"),
        ("a.c", "struct S { int wanted; };\nenum E { wanted };\n", "wanted"),
        ("a.cpp", "class wanted;\ntemplate <class T> struct wanted;\n", "wanted"),
        ("a.cpp", "struct K { void wanted(); int wanted_too = 0; };\n", "wanted"),
        ("a.cpp", "struct K { int wanted = 0; };\n", "wanted"),
        ("a.cpp", "template <class wanted> void f(wanted v) {}\n", "wanted"),
        ("a.cpp", "class K : public wanted {};\n", "wanted"),
        ("a.cpp", "class EXPORT K : public wanted {\n  int n;\n};\n", "wanted"),
        ("a.cpp", "using ns::wanted;\nnamespace wanted {\n}\n", "wanted"),
        ("a.h", "int Klass::f(int wanted);\nvoid g(void) { struct wanted v; wanted::run(); }\n", "wanted"),
    ],
)
def test_a_value_that_is_no_definition_is_not_printed(tmp_path, file, source, name):
    (tmp_path / file).write_text(source)
    assert readdef(name, file, cwd=tmp_path).returncode == 1


def test_overloads_are_printed_with_the_implementation(tmp_path):
    source = "function over(a: string): void;\nfunction over(a: number): void;\nfunction over(a: any) {}\n"
    (tmp_path / "a.ts").write_text(source)
    done = readdef("over", "a.ts", cwd=tmp_path)
    assert done.stdout == "".join(block("a.ts", source, n, n) for n in (1, 2, 3))


def test_hidden_folders_are_searched_and_gitignored_ones_are_not(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text(".cache/\n")
    for folder in (".claude/hooks", ".cache"):
        (tmp_path / folder).mkdir(parents=True)
        (tmp_path / folder / "a.py").write_text("def same():\n    pass\n")
    done = readdef("same", cwd=tmp_path)
    heads = [line.removeprefix("== ").removeprefix("./") for line in done.stdout.splitlines() if line[:2] == "=="]
    assert heads == [".claude/hooks/a.py:1-2"]


def needs_file_rights():
    if not hasattr(os, "geteuid") or os.geteuid() == 0:
        pytest.skip("needs a user whom file rights bind")


def put_unsearchable(folder, name):
    content, why = UNSEARCHABLE[name]
    (folder / name).write_bytes(content)
    if why == "permissionDenied":
        needs_file_rights()
        (folder / name).chmod(0)
    return why


@pytest.mark.parametrize("file", UNSEARCHABLE)
def test_a_named_file_that_is_not_searched_says_why_and_exits_2_when_no_line_is_printed(tmp_path, file):
    why = put_unsearchable(tmp_path, file)
    done = readdef("plain", "./" + file, cwd=tmp_path)
    hint = "" if file == "locked.py" else "; the word is at ./%s:1" % file
    said = "readdef: not searched: ./%s (%s)\nreaddef: not found: plain%s\n" % (file, why, hint)
    if file == "locked.py":  # which the search outside the given file meets too
        said += "readdef: not searched outside the paths: some files could not be read\n"
    if file.endswith((".py", ".lua")) and file != "locked.py":  # code that is not searched
        said += "./%s:1:%s\n" % (file, UNSEARCHABLE[file][0].decode(errors="replace").split("\n", maxsplit=1)[0])
    assert (done.returncode, done.stdout, done.stderr) == (0 if "\n./" in said else 2, said, "")


def test_a_match_beside_a_named_file_that_is_not_searched_is_printed_and_exits_0(tmp_path):
    put_unsearchable(tmp_path, "latin.py")
    (tmp_path / "a.py").write_bytes(DEFINITION)
    done = readdef("plain", "latin.py", "a.py", cwd=tmp_path)
    assert done.returncode == 0
    assert done.stdout == "readdef: not searched: latin.py (invalidUtf8)\n" + block("a.py", DEFINITION.decode(), 1, 2)


@pytest.mark.parametrize("file", ["big.py", "latin.py", "locked.py"])
def test_a_file_in_a_folder_that_is_not_searched_is_named(tmp_path, file):
    why = put_unsearchable(tmp_path, file)
    (tmp_path / "empty.py").touch()  # nothing to search, so nothing to say
    done = readdef("plain", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (1 if file == "locked.py" else 0, "")  # else lines with the word
    assert done.stdout.startswith("readdef: not searched: %s (%s)\nreaddef: not found: plain" % (file, why)), (
        done.stdout
    )


def test_a_folder_that_cannot_be_listed_is_named(tmp_path):
    needs_file_rights()
    closed = tmp_path / "closed"
    closed.mkdir(mode=0)
    try:
        done = readdef("plain", cwd=tmp_path)
    finally:
        closed.chmod(0o700)
    assert (done.returncode, done.stderr) == (1, "")
    assert done.stdout.startswith("readdef: not searched: ./closed: "), done.stdout


def test_a_named_folder_that_cannot_be_listed_is_said_beside_a_match_and_exits_0(tmp_path):
    needs_file_rights()
    closed = tmp_path / "closed"
    closed.mkdir(mode=0)
    (tmp_path / "a.py").write_bytes(DEFINITION)
    try:
        done = readdef("plain", "closed", "a.py", cwd=tmp_path)
    finally:
        closed.chmod(0o700)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.startswith("readdef: not searched: closed: "), done.stdout
    assert done.stdout.endswith(block("a.py", DEFINITION.decode(), 1, 2))


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs a FIFO")
def test_a_named_path_that_is_no_file_or_folder_exits_2(tmp_path):
    os.mkfifo(tmp_path / "pipe.py")
    done = readdef("plain", "pipe.py", cwd=tmp_path)
    message = "readdef: not searched: pipe.py (not a file or folder)\n"
    assert (done.returncode, done.stdout, done.stderr) == (2, message, "")


@pytest.mark.parametrize("path", ["a.py", "./a.py", "sub//a.py", "sub/../a.py"])
def test_a_named_file_without_the_name_gives_one_line_however_the_path_is_written(tmp_path, path):
    (tmp_path / "sub").mkdir()
    for file in ("a.py", "sub/a.py"):
        (tmp_path / file).write_bytes(DEFINITION)
    done = readdef("missing", path, cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (1, "readdef: not found: missing\n", "")


@pytest.mark.skipif(sys.platform != "linux", reason="needs a file name that is not UTF-8")
def test_a_match_that_cannot_be_read_does_not_stop_the_others(tmp_path):
    for name in (b"a\xff.py", b"z.py"):  # the unreadable one sorts first
        with open(os.path.join(os.fsencode(tmp_path), name), "wb") as f:
            f.write(DEFINITION)
    done = readdef("plain", cwd=tmp_path)
    assert done.returncode == 0
    assert done.stdout.startswith("readdef: not searched: a\ufffd.py (file name is not UTF-8)\n"), done.stdout
    assert "\n== z.py:1-2\n" in done.stdout.replace("== ./", "== "), done.stdout


def test_a_gitignored_file_is_skipped_unless_named(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text("skipped.py\n")
    (tmp_path / "skipped.py").write_text("def hidden():\n    pass\n")
    assert readdef("hidden", cwd=tmp_path).returncode == 1
    assert readdef("hidden", "skipped.py", cwd=tmp_path).returncode == 0


@pytest.mark.parametrize("ignored", ["/sub/deep/*.py", "sub/x.py", "*\n!*/\n!/sub/deep/x.py"])
@pytest.mark.parametrize("exclude", [".gitignore", ".git/info/exclude"])
def test_an_ignore_file_above_the_searched_folder_counts_as_git_reads_it(tmp_path, ignored, exclude):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "sub" / "deep").mkdir(parents=True)
    for file in ("sub/x.py", "sub/deep/x.py"):
        (tmp_path / file).write_bytes(DEFINITION)
    (tmp_path / ".git" / "info").mkdir(exist_ok=True)
    (tmp_path / exclude).write_text(ignored + "\n")
    listed = ["git", "ls-files", "-o", "--exclude-standard", "--", "sub"]
    kept = subprocess.run(listed, cwd=tmp_path, capture_output=True, text=True, check=True).stdout.split()
    assert len(kept) == 1
    for path, cwd, prefix in (
        ("sub", tmp_path, ""),
        (tmp_path / "sub", tmp_path, "%s/" % tmp_path.as_posix()),
        (".", tmp_path / "sub", "sub/"),
    ):
        heads = [line[3:] for line in readdef("plain", path, cwd=cwd).stdout.splitlines() if line[:2] == "=="]
        want = kept[0].removeprefix("sub/") if path == "." else prefix + kept[0]
        assert heads == [want + ":1-2"]


@pytest.mark.skipif(sys.platform == "win32", reason="needs a symbolic link")
def test_an_ignore_file_above_the_target_of_a_linked_folder_counts(tmp_path):
    (tmp_path / "repo" / "sub" / "deep").mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path / "repo", check=True)
    (tmp_path / "repo" / ".gitignore").write_text("/sub/deep/*.py\n")
    (tmp_path / "repo" / "sub" / "deep" / "x.py").write_bytes(DEFINITION)
    (tmp_path / "repo" / "sub" / "kept.py").write_text("")  # else all of the named folder is ignored, and searched
    (tmp_path / "link").symlink_to(tmp_path / "repo" / "sub")
    assert readdef("plain", "link", cwd=tmp_path).returncode == 1


def test_a_path_that_starts_with_a_dash_is_a_path(tmp_path):
    (tmp_path / "-q").mkdir()  # to ripgrep and ast-grep, -q would be an option
    for file in ("-x.py", "-q/y.py"):
        (tmp_path / file).write_text("def dashed():\n    pass\n")
    for path in ("-x.py", "-q"):
        done = readdef("dashed", path, cwd=tmp_path)
        assert (done.returncode, done.stderr) == (0, "")


@pytest.mark.parametrize("ending", [b"\n", b"\r\n"])
def test_line_numbers_hold_after_a_form_feed_and_with_crlf(tmp_path, ending):
    source = b"x = 1\n\x0c\ny = 2\n\ndef ff():\n    return 1\n"
    (tmp_path / "f.py").write_bytes(source.replace(b"\n", ending))
    done = readdef("ff", "f.py", cwd=tmp_path, text=False)
    assert done.stdout == b"== f.py:5-6\n5:def ff():\n6:    return 1\n"


def test_a_lone_carriage_return_does_not_start_a_new_line(tmp_path):
    (tmp_path / "a.js").write_bytes(b"// one\rtwo\nfunction ff() {}\n")
    done = readdef("ff", "a.js", cwd=tmp_path, text=False)
    assert done.stdout == b"== a.js:1-2\n1:// one\rtwo\n2:function ff() {}\n"


def test_more_files_than_one_run_of_ast_grep_takes_are_all_searched(tmp_path, monkeypatch):
    monkeypatch.setenv("READDEF_MAX_CHARS", "1000000")  # all 800 blocks are counted
    (tmp_path / "many").mkdir()
    # Their paths together are longer than one batch.
    files = ["many/%s%04d.py" % ("x" * 140, n) for n in range(800)]
    # Ten files to a name: more definitions of one name would be listed without their source.
    names = ["p%02d" % n for n in range(80)]
    for n, file in enumerate(files):
        (tmp_path / file).write_text("def %s():\n    pass\n" % names[n % 80])
    put_unsearchable(tmp_path, "latin.py")  # named, so in the first batch
    done = readdef(",".join(names), "latin.py", "many", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.startswith("readdef: not searched: latin.py (invalidUtf8)\n")
    assert [line for line in done.stdout.splitlines() if line[:2] == "=="] == ["== %s:1-2" % file for file in files]


def test_a_ripgrep_config_file_does_not_narrow_the_search(tmp_path, monkeypatch):
    (tmp_path / "ripgreprc").write_text("--glob=!*.py\n")
    monkeypatch.setenv("RIPGREP_CONFIG_PATH", str(tmp_path / "ripgreprc"))
    (tmp_path / "a.py").write_bytes(DEFINITION)
    assert readdef("plain", cwd=tmp_path).returncode == 0


def test_a_glob_in_a_path_searches_the_files_it_matches(tmp_path):
    source = "def one():\n    pass\n"
    for file in ("a.py", "b.py", "sub/c.py"):
        (tmp_path / file).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / file).write_text(source)
    a, b, c = (block(file, source, 1, 2) for file in ("a.py", "b.py", "sub/c.py"))
    assert answer("one", "*.py", cwd=tmp_path) == (0, a + b)
    assert answer("one", "?.py", cwd=tmp_path) == (0, a + b)
    assert answer("one", "[ab].py", cwd=tmp_path) == (0, a + b)
    assert answer("one", "sub/*.py", cwd=tmp_path) == (0, c)
    assert answer("one", "**/*.py", cwd=tmp_path) == (0, a + b + c)
    # The same glob as the FILE of a FILE:LINE reads each matched file at that line.
    assert answer("sub/*.py:1", cwd=tmp_path) == (0, c)
    assert answer("**/*.py:1", cwd=tmp_path) == (0, a + b + c)


def test_a_glob_that_matches_no_file_says_so(tmp_path):
    (tmp_path / "a.py").write_bytes(DEFINITION)
    assert answer("plain", "nope*.py", cwd=tmp_path) == (2, "readdef: no file matches: nope*.py\n")
    assert answer("nope*.py:1", cwd=tmp_path) == (2, "readdef: no file matches: nope*.py\n")
    # A path that is no glob keeps the old message.
    assert answer("nope.py", cwd=tmp_path) == (2, "readdef: no such file or directory: nope.py\n")


@pytest.mark.parametrize(
    "name",
    [
        "we[i]rd.py",
        pytest.param(
            "we*ird.py",
            marks=pytest.mark.skipif(sys.platform == "win32", reason="Windows file names cannot hold *"),
        ),
    ],
)
def test_an_existing_file_whose_name_holds_glob_characters_wins(tmp_path, name):
    source = "def weird():\n    pass\n"
    (tmp_path / name).write_text(source)
    (tmp_path / "weird.py").write_text("def weird():\n    return 1\n")
    # Named as it is written, the file is read literally, not expanded as a glob.
    assert answer("weird", name, cwd=tmp_path) == (0, block(name, source, 1, 2))
    # A glob that matches it reads it too.
    assert answer("weird", "we*rd.py", cwd=tmp_path) == (
        0,
        block(name, source, 1, 2) + block("weird.py", "def weird():\n    return 1\n", 1, 2),
    )


def test_a_glob_searches_hidden_files_and_not_gitignored_ones(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text("ignored/\n")
    (tmp_path / ".hidden").mkdir()
    (tmp_path / ".hidden" / "h.py").write_text("def hidden():\n    pass\n")
    (tmp_path / "ignored").mkdir()
    (tmp_path / "ignored" / "i.py").write_text("def ignored():\n    pass\n")
    (tmp_path / "a.py").write_bytes(DEFINITION)
    done = readdef("hidden", "**/*.py", cwd=tmp_path)
    assert (done.returncode, done.stdout) == (0, block(".hidden/h.py", "def hidden():\n    pass\n", 1, 2))
    done = readdef("ignored", "**/*.py", cwd=tmp_path)
    assert done.returncode == 1
    assert "== ignored/i.py" not in done.stdout  # no block from the gitignored file
