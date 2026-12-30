"""Names that are no identifiers: -e, --outline, a lookup and --callers find their definitions."""

import pytest
from helpers import answer, block, readdef

KOTLIN = """class T {
    fun `given a thing`() {
        error("boom")
    }

    fun caller() {
        `given a thing`()
    }
}
"""
SCRIPT = """class A {
  #priv(x) {
    boom()
  }
  "a b"() {
    boom()
  }
  [Symbol.iterator]() {
    boom()
  }
  123() {
    boom()
  }
  go() { this.#priv(1) }
}
const [first, second] = list
"""
SHELL = """my-func() {
    echo boom
}
main() {
    my-func
}
"""
CPP = """struct S {
    bool operator==(const S& o) const {
        return boom(o);
    }
};
"""
ACCENT = "def café():\n    raise E('boom')\n"
# file, source, the pattern of -e, then the lines of each definition it prints
FOUND = [
    ("a.kt", KOTLIN, "boom", [(2, 4)]),
    ("a.js", SCRIPT, "boom", [(2, 4), (5, 7), (8, 10), (11, 13)]),
    ("a.ts", SCRIPT, "boom", [(2, 4), (5, 7), (8, 10), (11, 13)]),
    ("a.sh", SHELL, "boom", [(1, 3)]),
    ("a.cpp", CPP, "boom", [(2, 4)]),
]


@pytest.mark.parametrize(("file", "source", "pattern", "spans"), FOUND, ids=[f[0] for f in FOUND])
def test_a_hit_prints_the_function_around_it(tmp_path, file, source, pattern, spans):
    (tmp_path / file).write_text(source, encoding="utf-8")
    said = "".join(block(file, source, *span) for span in spans)
    assert answer("-e", pattern, file, cwd=tmp_path) == (0, said)


# file, source, what --outline lists
LISTED = [
    ("a.kt", KOTLIN, ["class T {", "fun `given a thing`() {", "fun caller() {"]),
    ("a.js", SCRIPT, ["class A {", "#priv(x) {", '"a b"() {', "[Symbol.iterator]() {", "123() {", "go()"]),
    ("a.sh", SHELL, ["my-func() {", "main() {"]),
    ("a.cpp", CPP, ["struct S {", "bool operator==(const S& o) const {"]),
    ("a.py", ACCENT, ["def café():"]),
]


@pytest.mark.parametrize(("file", "source", "listed"), LISTED, ids=[f[0] for f in LISTED])
def test_the_outline_lists_each_name(tmp_path, file, source, listed):
    (tmp_path / file).write_text(source, encoding="utf-8")
    code, out = answer("--outline", file, cwd=tmp_path)
    assert code == 0
    for line in listed:
        assert line in out
    assert "first, second" not in out  # targets that are unpacked have no name of their own


# file, source, the argument, then the lines it prints
ASKED = [
    ("a.kt", KOTLIN, ["`given a thing`", "a.kt"], (2, 4)),
    ("a.kt", KOTLIN, ["T.`given a thing`", "a.kt"], (2, 4)),
    ("a.kt", KOTLIN, ["a.kt:`given a thing`"], (2, 4)),
    ("a.js", SCRIPT, ["A.#priv", "a.js"], (2, 4)),
    ("a.js", SCRIPT, ["a.js:#priv"], (2, 4)),
    ("a.sh", SHELL, ["a.sh:my-func"], (1, 3)),
    ("a.cpp", CPP, ["operator==", "a.cpp"], (2, 4)),
    ("a.py", ACCENT, ["café", "a.py"], (1, 2)),
]


@pytest.mark.parametrize(("file", "source", "args", "span"), ASKED, ids=[" ".join(a[2]) for a in ASKED])
def test_a_lookup_prints_the_definition(tmp_path, file, source, args, span):
    (tmp_path / file).write_text(source, encoding="utf-8")
    assert answer(*args, cwd=tmp_path) == (0, block(file, source, *span))


CALLED = [
    ("a.kt", KOTLIN, "`given a thing`", "7:        `given a thing`()"),
    ("a.js", SCRIPT, "#priv", "14:  go() { this.#priv(1) }"),
    ("a.sh", SHELL, "my-func", "5:    my-func"),
]


@pytest.mark.parametrize(("file", "source", "name", "line"), CALLED, ids=[c[0] for c in CALLED])
def test_the_callers_are_found(tmp_path, file, source, name, line):
    (tmp_path / file).write_text(source, encoding="utf-8")
    code, out = answer("--callers", name, file, cwd=tmp_path)
    assert code == 0
    assert line in out.splitlines()


def test_a_quoted_text_with_a_dash_stays_a_heading(tmp_path):
    (tmp_path / "a.md").write_text("# read-only mode\n\ntext\n")
    done = readdef("read-only mode", cwd=tmp_path)
    assert (done.returncode, done.stdout.splitlines()[0]) == (0, "== a.md:1-3")


# Bash names that no other language spells.
BASH_NAMES = ["my-func", "_a-b-", "foo-", "x+y", "+plus", "bang!", "c^d", "t~u", "@setup"]


def shell(name):
    return f"{name}() {{\n    echo\n}}\nrun() {{\n    {name}\n}}\n"


@pytest.mark.parametrize("name", BASH_NAMES)
def test_a_bare_bash_name_is_looked_up(tmp_path, name):
    source = shell(name)
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "a.sh").write_text(source)
    found = block("lib/a.sh", source, 1, 3)
    for args in ([name], [name, "lib"], [name, "lib/a.sh"], [f"lib/a.sh:{name}"]):
        assert answer(*args, cwd=tmp_path) == (0, found), args
    code, out = answer("--callers", name, "lib", cwd=tmp_path)
    assert (code, out) == (0, block("lib/a.sh", source, 4, 6))


@pytest.mark.parametrize(
    "args",
    [["my-func,other-func"], ["my-func", "other-func"], ["run_it", "my-func", "other-func"], ["my-*", "other-*"]],
    ids=" ".join,
)
def test_lists_and_patterns_of_bash_names(tmp_path, args):
    (tmp_path / "a.sh").write_text("my-func() {\n    :\n}\nother-func() {\n    :\n}\nrun_it() {\n    :\n}\n")
    code, out = answer(*args, cwd=tmp_path)
    assert code == 0
    assert "1:my-func() {" in out and "4:other-func() {" in out


def test_calls_of_bash_names_in_a_list(tmp_path):
    (tmp_path / "a.sh").write_text("run_it() {\n    my-func\n}\n")
    for names in ("run_it,my-func", "my-func,run_it"):
        code, out = answer("--call-lines", names, cwd=tmp_path)
        assert code == 0
        assert "a.sh:2: run_it:     my-func" in out


def test_a_bash_name_that_is_not_defined_is_not_found(tmp_path):
    (tmp_path / "a.sh").write_text(shell("my-func"))
    assert answer("no-such", cwd=tmp_path) == (1, "readdef: not found: no-such\n")
    assert answer("my-func", "no-such", "a.sh", cwd=tmp_path) == (
        0,
        "readdef: not found: no-such\n" + block("a.sh", shell("my-func"), 1, 3),
    )


def test_a_file_or_folder_of_a_bash_name_stays_a_path(tmp_path):
    source = shell("my-func")
    (tmp_path / "a.sh").write_text(source)
    (tmp_path / "my-func").write_text("plain text\n")
    # The file is printed, not the function of its name; FILE:NAME still asks for the function.
    assert answer("my-func", cwd=tmp_path) == (0, "== my-func:1-1\n1:plain text\n")
    assert answer("a.sh:my-func", cwd=tmp_path) == (0, block("a.sh", source, 1, 3))
    (tmp_path / "my-func").unlink()
    (tmp_path / "my-func").mkdir()
    (tmp_path / "my-func" / "b.sh").write_text(shell("other"))
    assert answer("other", "my-func", cwd=tmp_path) == (0, block("my-func/b.sh", shell("other"), 1, 3))
    assert answer("my-func", "other", cwd=tmp_path) == (0, block("my-func/b.sh", shell("other"), 1, 3))


def test_a_glob_that_matches_files_is_no_name_pattern(tmp_path):
    (tmp_path / "a.sh").write_text(shell("my-func"))
    (tmp_path / "my-notes").write_text("plain text\n")
    assert answer("my-*", cwd=tmp_path) == (0, "== my-notes:1-1\n1:plain text\n")


@pytest.mark.parametrize("word", ["a.sh:1x", "9p", "-x", "~x"])
def test_what_is_no_bash_name(tmp_path, word):
    (tmp_path / "a.sh").write_text(shell("my-func"))
    code, out = answer("my-func", "a.sh", word, cwd=tmp_path)
    assert out.startswith(("readdef: no such file or directory", "readdef: unknown option")), (code, out)
