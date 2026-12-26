"""readdef: the warning about a file that does not parse where a definition is printed or a name is not found."""

from helpers import answer, block

# A missing `)` swallows the rest of the file into an ERROR node; the indentation error adds another.
BROKEN_PY = (
    "def first():\n    return 1\n\n\ndef broken(a, b:\n    return a\n\n\ndef indent():\n    x = 1\n"
    "      y = 2\n  return x\n\n\ndef last():\n    return 4\n"
)
# A missing `}`: the grammar inserts it as a zero-width token at the end of the file.
BROKEN_GO = (
    "package m\n\nfunc One() int { return 1 }\n\nfunc Two() int {\n\treturn 2\n\nfunc Three() int { return 3 }\n"
)
BROKEN_JS = (
    "function one() { return 1; }\n\nfunction two() {\n  if (true) {\n    return 2;\n}\n\n"
    "function three() { return 3; }\n"
)
CALL_JS = "function helper() { return 1; }\n\nfunction two() {\n  if (true) {\n    return helper();\n}\n"
# Macros that the C grammar cannot read: an ERROR node inside `f`, which stays valid enough to print.
MACRO_C = (
    "#define OPEN {\n#define TYPEOF(x) __typeof__(x)\n\nint f() {\n    OPEN\n    TYPEOF(1) x = 2;\n"
    "    return x;\n}\n\nint g() {\n    return 3;\n}\n"
)


def test_a_printed_definition_that_holds_an_error_node_warns_python(tmp_path):
    (tmp_path / "a.py").write_text(BROKEN_PY)
    warned = "readdef: the code of this block does not parse near line 6: it may be cut wrong\n"
    expected = (
        "== a.py:5-16\n"
        + warned
        + "".join("%d:%s\n" % (n, line) for n, line in enumerate(BROKEN_PY.split("\n")[4:16], 5))
    )
    assert answer("broken", "a.py", cwd=tmp_path) == (0, expected)


def test_an_error_elsewhere_in_the_file_is_silent(tmp_path):
    (tmp_path / "a.py").write_text(BROKEN_PY)
    assert answer("first", "a.py", cwd=tmp_path) == (0, block("a.py", BROKEN_PY, 1, 2))
    assert answer("a.py:2", cwd=tmp_path) == (0, block("a.py", BROKEN_PY, 1, 2))


def test_a_name_hidden_by_an_error_node_warns_python(tmp_path):
    (tmp_path / "a.py").write_text(BROKEN_PY)
    assert answer("indent", "a.py", cwd=tmp_path) == (
        1,
        "readdef: not found: indent; the word is at a.py:9; may be hidden by a syntax error in a.py near line 6\n",
    )


def test_a_printed_definition_that_holds_a_missing_bracket_warns_go(tmp_path):
    (tmp_path / "a.go").write_text(BROKEN_GO)
    warned = "readdef: the code of this block does not parse near line 8: it may be cut wrong\n"
    expected = (
        "== a.go:5-8\n"
        + warned
        + "".join("%d:%s\n" % (n, line) for n, line in enumerate(BROKEN_GO.split("\n")[4:8], 5))
    )
    assert answer("Two", "a.go", cwd=tmp_path) == (0, expected)
    assert answer("One", "a.go", cwd=tmp_path) == (0, block("a.go", BROKEN_GO, 3, 3))


def test_a_name_hidden_by_a_missing_bracket_warns_go(tmp_path):
    (tmp_path / "a.go").write_text(BROKEN_GO)
    assert answer("Three", "a.go", cwd=tmp_path) == (
        1,
        "readdef: not found: Three; the word is at a.go:8; may be hidden by a syntax error in a.go near line 8\n",
    )


def test_a_missing_bracket_warns_javascript(tmp_path):
    # The zero-width token of the missing `}` is found by the pattern rule of rules(); an ast-grep upgrade that
    # stops inserting it, or inserts it where no rule reads it, fails this test.
    (tmp_path / "a.js").write_text(BROKEN_JS)
    warned = "readdef: the code of this block does not parse near line 8: it may be cut wrong\n"
    expected = (
        "== a.js:3-8\n"
        + warned
        + "".join("%d:%s\n" % (n, line) for n, line in enumerate(BROKEN_JS.split("\n")[2:8], 3))
    )
    assert answer("two", "a.js", cwd=tmp_path) == (0, expected)
    assert answer("one", "a.js", cwd=tmp_path) == (0, block("a.js", BROKEN_JS, 1, 1))


def test_the_warning_comes_along_callers_and_pattern_search(tmp_path):
    (tmp_path / "a.js").write_text(CALL_JS)
    warned = "readdef: the code of this block does not parse near line 6: it may be cut wrong\n"
    lines = "".join("%d:%s\n" % (n, line) for n, line in enumerate(CALL_JS.split("\n")[2:6], 3))
    assert answer("--callers", "helper", "a.js", cwd=tmp_path) == (0, "== a.js:3-6\n" + warned + lines)
    assert answer("-e", "helper", "a.js", cwd=tmp_path) == (
        0,
        block("a.js", CALL_JS, 1, 1) + "== a.js:3-6\n" + warned + lines,
    )


def test_c_and_cpp_warn_only_for_a_name_that_is_not_found(tmp_path):
    (tmp_path / "a.c").write_text(MACRO_C)
    # The ERROR node inside `f` gives no warning on the printed definition: valid C has such nodes often.
    assert answer("f", "a.c", cwd=tmp_path) == (0, block("a.c", MACRO_C, 4, 8))
    # But a name that is not found does get it, C included; this also shows the ERROR node is there.
    assert answer("x", "a.c", cwd=tmp_path) == (
        1,
        "readdef: not found: x; the word is at a.c:2, a.c:6, a.c:7;"
        " may be hidden by a syntax error in a.c near line 6\n",
    )


def test_a_valid_file_gives_no_warning(tmp_path):
    source = "def plain():\n    pass\n\n\ndef other():\n    return 1\n"
    (tmp_path / "a.py").write_text(source)
    assert answer("plain", "a.py", cwd=tmp_path) == (0, block("a.py", source, 1, 2))
    assert answer("nosuch", "a.py", cwd=tmp_path) == (1, "readdef: not found: nosuch\n")
