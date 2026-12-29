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


def test_words_with_a_dash_stay_a_path_or_a_heading(tmp_path):
    (tmp_path / "a.md").write_text("# read-only mode\n\ntext\n")
    done = readdef("read-only mode", cwd=tmp_path)
    assert (done.returncode, done.stdout.splitlines()[0]) == (0, "== a.md:1-3")
    (tmp_path / "a.py").write_text("x = 1\n")
    assert answer("x", "no-such", "a.py", cwd=tmp_path)[1].startswith("readdef: no such file or directory: no-such\n")
