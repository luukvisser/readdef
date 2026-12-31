"""readdef: an ERROR node in Python that this Python compiles is a grammar limitation — valid newer
syntax the bundled grammar cannot read yet, such as PEP 696 type parameter defaults — not a syntax
error, so it gives no warning. A real syntax error still warns, also inside a type parameter list
or a subscript that the grammar reads as a type_parameter node."""

import sys

import pytest
from helpers import answer, block

# Valid Python 3.13 (PEP 696): tree-sitter-python 0.25.0, bundled with ast-grep 0.51.4, puts an
# ERROR node in the header of each of these.
PEP696_CLASS = "class A[T = int]:\n    pass\n"
PEP696_PARAMSPEC = "class C[**P = [int, str]]:\n    pass\n"
# A PEP 696 header in a file with a real syntax error elsewhere (a missing `)`).
PEP696_AND_BROKEN = "class A[T = int]:\n    pass\n\n\ndef broken(a, b:\n    return a\n"
# A real syntax error inside a subscript, which the grammar reads as a type_parameter node too:
# `list[T = int]` is no valid subscript, and its ERROR node must keep the warning.
SUBSCRIPT = "def f(x: list[T = int]):\n    pass\n"
# A PEP 696 header whose class body holds a real syntax error.
BROKEN_BODY = "class A[T = int]:\n    x = \n"
# A real syntax error inside the type parameter list itself: the default is missing.
MISSING_DEFAULT = "class A[T =]:\n    pass\n"

needs_313 = pytest.mark.skipif(sys.version_info < (3, 13), reason="PEP 696 needs Python 3.13")


@needs_313
def test_a_valid_pep696_default_gives_no_warning(tmp_path):
    (tmp_path / "a.py").write_text(PEP696_CLASS)
    assert answer("A", "a.py", cwd=tmp_path) == (0, block("a.py", PEP696_CLASS, 1, 2))


@needs_313
def test_a_valid_pep696_paramspec_default_gives_no_warning(tmp_path):
    (tmp_path / "a.py").write_text(PEP696_PARAMSPEC)
    assert answer("C", "a.py", cwd=tmp_path) == (0, block("a.py", PEP696_PARAMSPEC, 1, 2))


@needs_313
def test_a_pep696_header_in_a_broken_file_gives_no_warning_for_itself(tmp_path):
    (tmp_path / "a.py").write_text(PEP696_AND_BROKEN)
    assert answer("A", "a.py", cwd=tmp_path) == (0, block("a.py", PEP696_AND_BROKEN, 1, 2))


@needs_313
def test_a_real_error_elsewhere_still_warns_and_may_hide_a_name(tmp_path):
    (tmp_path / "a.py").write_text(PEP696_AND_BROKEN)
    assert answer("broken", "a.py", cwd=tmp_path) == (
        1,
        "readdef: not found: broken; the word is at a.py:5; may be hidden by a syntax error in a.py near line 5\n",
    )


def test_a_real_error_in_a_subscript_still_warns(tmp_path):
    (tmp_path / "a.py").write_text(SUBSCRIPT)
    warned = "readdef: the code of this block does not parse near line 1: it may be cut wrong\n"
    assert answer("f", "a.py", cwd=tmp_path) == (
        0,
        "== a.py:1-2\n" + warned + "1:def f(x: list[T = int]):\n2:    pass\n",
    )


@needs_313
def test_a_real_error_in_the_body_still_warns(tmp_path):
    (tmp_path / "a.py").write_text(BROKEN_BODY)
    # The header's ERROR node is excused; the warning names the body's real error, not the header.
    warned = "readdef: the code of this block does not parse near line 2: it may be cut wrong\n"
    assert answer("A", "a.py", cwd=tmp_path) == (
        0,
        "== a.py:1-2\n" + warned + "1:class A[T = int]:\n2:    x = \n",
    )


def test_a_real_error_in_the_type_parameter_list_still_warns(tmp_path):
    (tmp_path / "a.py").write_text(MISSING_DEFAULT)
    warned = "readdef: the code of this block does not parse near line 1: it may be cut wrong\n"
    assert answer("A", "a.py", cwd=tmp_path) == (
        0,
        "== a.py:1-2\n" + warned + "1:class A[T =]:\n2:    pass\n",
    )


# The check compiles searched files, so what compile() and the tokenizer meet in a file can neither crash
# readdef nor add output. answer() fails a test when anything is printed to stderr.


@needs_313
@pytest.mark.process
def test_a_compile_time_syntax_warning_is_not_printed(tmp_path):
    # compile() warns about `is` with a literal; that SyntaxWarning is the file's, not readdef's output.
    source = PEP696_CLASS + "x = 1\ny = x is 1\n"
    (tmp_path / "a.py").write_text(source)
    # In a process of its own: pytest takes the warnings of this one before they reach stderr.
    assert answer("A", "a.py", cwd=tmp_path, process=True) == (0, block("a.py", source, 1, 2))
    assert answer("nosuch", "a.py", cwd=tmp_path, process=True) == (1, "readdef: not found: nosuch\n")


@needs_313
def test_a_null_byte_in_the_file_cannot_crash_the_check(tmp_path):
    # The C tokenizer raised SystemError on the null byte, which crashed the whole call before the check
    # caught it. The header's own line compiles alone, so its node is excused; the null byte's node is kept.
    source = "class A[T = int]:\n    pass\nx = 1\x00\n"
    (tmp_path / "a.py").write_bytes(source.encode())
    assert answer("A", "a.py", cwd=tmp_path) == (0, block("a.py", source, 1, 2))


@needs_313
def test_a_null_byte_on_the_error_line_keeps_the_warning(tmp_path):
    # Tokenizing cannot tell here, so the warning stays: the safe direction.
    (tmp_path / "a.py").write_bytes(b"\x00class A[T = int]:\n    pass\n")
    warned = "readdef: the code of this block does not parse near line 1: it may be cut wrong\n"
    assert answer("A", "a.py", cwd=tmp_path) == (
        0,
        "== a.py:1-2\n" + warned + "1:\x00class A[T = int]:\n2:    pass\n",
    )


@needs_313
def test_too_deep_nesting_keeps_the_warning(tmp_path):
    # compile() refuses 200 nested brackets, on the whole file and on the line alone: cannot tell, warning stays.
    header = "class A[T = " + "(" * 200 + "1" + ")" * 200 + "]:"
    (tmp_path / "a.py").write_text(header + "\n    pass\n")
    warned = "readdef: the code of this block does not parse near line 1: it may be cut wrong\n"
    assert answer("A", "a.py", cwd=tmp_path) == (
        0,
        "== a.py:1-2\n" + warned + "1:" + header + "\n2:    pass\n",
    )


@needs_313
@pytest.mark.skipif(
    sys.version_info >= (3, 14), reason="3.14 compiles a 10k-term chain; the compiler's depth limit varies"
)
def test_an_expression_too_deep_for_the_compiler_keeps_the_warning(tmp_path):
    # compile() raises RecursionError on this chain under 3.13 (measured: 10k terms; 8k still compiles).
    header = "class A[T = " + "+".join(["1"] * 10_000) + "]:"
    (tmp_path / "a.py").write_text(header + "\n    pass\n")
    warned = "readdef: the code of this block does not parse near line 1: it may be cut wrong\n"
    assert answer("A", "a.py", cwd=tmp_path) == (
        0,
        "== a.py:1-2\n" + warned + "1:" + header + "\n2:    pass\n",
    )


@needs_313
def test_an_unknown_encoding_cookie_cannot_crash_the_check(tmp_path):
    # compile() raises SyntaxError on the unknown encoding; the header's line compiles alone, so it is excused.
    source = "# coding: no-such-codec\nclass A[T = int]:\n    pass\n"
    (tmp_path / "a.py").write_bytes(source.encode())
    assert answer("A", "a.py", cwd=tmp_path) == (0, block("a.py", source, 1, 3))
