"""readdef: the comment above a definition."""

import os
import subprocess
import sys

import pytest
from helpers import CORE, answer, block, readdef

# (file, source, name, first and last line printed): the comment above a definition is part of it.
ABOVE = [
    ("a.py", "x = 1\n# one\n# two\ndef wanted():\n    pass\n", "wanted", (2, 5)),
    ("a.py", "x = 1\n# about\nLIMIT = 3\n", "LIMIT", (2, 3)),
    ("a.py", "x = 1\n# about\n@dec\ndef wanted():\n    pass\n", "wanted", (2, 5)),
    ("a.sh", "#!/bin/sh\n# about\nwanted() {\n  :\n}\n", "wanted", (2, 5)),
    ("a.go", "package a\n\n// wanted does.\nfunc wanted() {}\n", "wanted", (3, 4)),
    ("A.java", "class A {\n  /**\n   * Javadoc.\n   */\n  void wanted() {}\n}\n", "wanted", (2, 5)),
    ("a.kt", "val x = 1\n/** KDoc. */\nfun wanted() {}\n", "wanted", (2, 3)),
    ("a.rs", "use x;\n/// one\n/// two\nfn wanted() {}\n", "wanted", (2, 4)),
    ("a.rs", "use x;\n// about\n#[test]\nfn wanted() {}\n", "wanted", (2, 4)),
    ("a.c", "int y;\n/* one\n * two\n */\nint wanted(void) {\n  return 0;\n}\n", "wanted", (2, 7)),
    ("a.c", "int y;\n// one \\\nmore\nint wanted(void) {}\n", "wanted", (2, 4)),
    ("a.cc", "int y;\n// one\ntemplate <class T>\nT wanted(T a) {\n  return a;\n}\n", "wanted", (2, 6)),
    ("a.js", "x();\n/** JSDoc. */\nfunction wanted() {}\n", "wanted", (2, 3)),
    ("a.js", "x();\n// about\n\nfunction wanted() {}\n", "wanted", (2, 4)),
    ("a.js", "x();\n// ==== part ====\n\n/** Doc. */\nfunction wanted() {}\n", "wanted", (2, 5)),
    ("a.js", "function other() {\n}\n/** Doc. */\nfunction wanted() {}\n", "wanted", (3, 4)),
    ("a.js", "/** Class. */\nclass K {\n  /** Method. */\n  wanted() {}\n}\n", "wanted", (3, 4)),
    ("a.js", "/** Class. */\nclass K {\n  /** Method. */\n  wanted() {}\n}\n", "K", (1, 5)),
    ("a.ts", "x();\n// one\nexport default\nfunction wanted() {}\n", "wanted", (2, 4)),
    ("a.ts", "x();\n// about\ninterface Wanted {}\n", "Wanted", (2, 3)),
    ("a.tsx", "/* one */\nexport const wanted = () => 1;\n", "wanted", (1, 2)),
    ("a.c", "int y;\n/* a\n */ int q;\nint wanted(void) {}\n", "wanted", (4, 4)),
    # Behind code, a comment belongs to that code.
    ("a.c", "int z; // note\nint wanted(void) {}\n", "wanted", (2, 2)),
    ("a.c", "int z; /* a\n   b */\nint wanted(void) {}\n", "wanted", (3, 3)),
    ("a.c", "int z; /* a */ /* b\n   c */\nint wanted(void) {}\n", "wanted", (3, 3)),
    # Lines that look like comments and are code.
    ("a.c", "// c\n#define A 1\nint wanted(void) {}\n", "wanted", (3, 3)),
    ("a.c", "int a = b\n*c;\nint wanted(void) {}\n", "wanted", (3, 3)),
    ("a.py", 'TEXT = """\n# no """\ndef wanted():\n    pass\n', "wanted", (3, 4)),
    ("a.py", "TEXT = '''\n# no '''\ndef wanted():\n    pass\n", "wanted", (3, 4)),
    ("a.go", "var s = `\n// no `\nfunc wanted() {}\n", "wanted", (3, 3)),
    ("A.java", 'class A {\n  String s = """\n  /*\n  """;\n  void wanted() {}\n}\n', "wanted", (5, 5)),
    ("a.kt", 'val s = """\n// no """\nfun wanted() {}\n', "wanted", (3, 3)),
    ("a.rs", 'const S: &str = r#"a " b\n// no "#;\nfn wanted() {}\n', "wanted", (3, 3)),
    ("a.js", "const t = `\n// no `;\nfunction wanted() {}\n", "wanted", (3, 3)),
    ("a.js", "const r = /`/;\n// yes\nfunction wanted() {}\n", "wanted", (2, 3)),
    ("a.sh", "x='\n# no '\nwanted() {\n  :\n}\n", "wanted", (3, 5)),
    # A Python comment indented further is in the body above; one that is not belongs to the next definition.
    ("a.py", "def one():\n    pass\n    # tail\n\ndef wanted():\n    pass\n", "wanted", (5, 6)),
    (
        "a.py",
        "class K:\n    def one(self):\n        pass\n    # about\n    def wanted(self):\n        pass\n",
        "wanted",
        (4, 6),
    ),
]


@pytest.mark.parametrize(("file", "source", "name", "span"), ABOVE)
def test_the_comment_above_a_definition_is_printed_with_it(tmp_path, file, source, name, span):
    (tmp_path / file).write_text(source)
    assert answer(name, file, cwd=tmp_path) == (0, block(file, source, *span))


# (file, code that a pass for comments can lose its place in), followed by a comment and a definition.
HARD_LITERALS = {
    "a regular expression on a line of its own": ("a.js", "x(a) ||\n\t/[(`/*]/.test(a);\n"),
    "a regular expression after an operator": ("a.js", "x = y - /`/.source.length;\n"),
    "a regular expression after a keyword": ("a.ts", "x = typeof /`/;\n"),
    "a regular expression after a block": ("a.js", "if (a) {\n}\n/`/.test(a);\n"),
    "a regular expression after a comment": ("a.js", "x = [ // one\n  /* two */ /`/,\n];\n"),
    "a quote in a template's substitution": ("a.js", 'x = `${"`"}\n`;\n'),
    "templates in templates": ("a.ts", "x = `a${y ? `b${{ c: '}' }.c}` : `/*`}d`;\n"),
    "a closing tag": ("a.tsx", "x = <p>{y}</p>; z = `\n/`;\n"),
    "divisions": ("a.js", "x = (a) / 2 + b[0] / c++ / d.return / 2; y = '/'; z = `/`;\n"),
    "a comment in a Rust comment": ("a.rs", 'x!(); /* a /* b */ " */\n'),
    "a comment in a Kotlin comment": ("a.kt", 'x() /* a /* b */ """ */\n'),
    "a Kotlin name in backticks": ("a.kt", "fun `reads src/*`() {}\n"),
    "a quote in a command in a shell string": ("a.sh", 'a="$(grep \'"\' f)"\n'),
    "a here-document in a command in a shell string": ("a.sh", 'a="$(cat <<END\nsay "\nEND\n)"\n'),
    "brackets in a command in a shell string": ("a.sh", 'a="$( (b) && echo "$((1 + 2)) )" ) \'"\n'),
    "a regular expression after a `<`": ("a.js", "x = a </`/.source.length;\n"),
    "a bracket in a string in a condition": ("a.js", 'if (")") /`/.test(x);\n'),
    "a bracket in a comment in a condition": ("a.js", "if (a /* ) */) /`/.test(x);\n"),
    "a comment before a condition": ("a.js", "if /* c */ (a) /`/.test(x);\n"),
    "a long condition": ("a.js", "if (a" + " && a" * 400 + ") /`/.test(x);\n"),
    "a division of an object": ("a.js", "x = {} / `/`;\n"),
    "a default export of a regular expression": ("a.js", "export default /`/.source;\n"),
    "a class that extends a regular expression": ("a.js", "class A extends /`/.constructor {}\n"),
    "a regular expression after a block of a case": ("a.js", "switch (a) {\n  case 1: {\n  }\n  /`/.test(a);\n}\n"),
    "a regular expression after a generic class": ("a.ts", "class A extends B<C> {}\n/`/.test(a);\n"),
    "a string in a Kotlin substitution": ("a.kt", 'val s = "${ "/*" }"\n'),
    "a string in a substitution of a Kotlin raw string": ("a.kt", 'val s = """${ "/*" } x"""\n'),
    "a `#` in the delimiter of a here-document": ("a.sh", "cat <<'#END'\n# body\n#END\n"),
    "a hyphen in the delimiter of a here-document": ("a.sh", 'cat <<END-OF-FILE\nEND\n"\nEND-OF-FILE\n'),
    "a space in the delimiter of a here-document": ("a.sh", "cat <<'END MARK'\n'\nEND MARK\n"),
    "a here-document with a tab before its end": ("a.sh", "cat <<-END\n'\n\tEND\n"),
    "a `/*` in the text of an element": ("a.tsx", "x = <div>\n/* text\n</div>;\n"),
    "a `/*` in the text of a fragment": ("a.jsx", "x = <>é /*</>;\n/* é */\nx();\n"),
    "a backtick in the text of an element": ("a.tsx", "x = <p>a ` b</p>;\n"),
}
DEFINED = {
    ".jsx": "function wanted() {}\n",
    ".js": "function wanted() {}\n",
    ".ts": "function wanted() {}\n",
    ".tsx": "function wanted() {}\n",
    ".rs": "fn wanted() {}\n",
    ".kt": "fun wanted() {}\n",
    ".sh": "wanted() { :; }\n",
}


@pytest.mark.parametrize("end", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize(("file", "code"), HARD_LITERALS.values(), ids=HARD_LITERALS)
def test_a_comment_below_a_literal_is_printed(tmp_path, file, code, end):
    mark = "#" if file.endswith(".sh") else "//"
    source = f"{code}\n{mark} about\n{mark} more\n{DEFINED[os.path.splitext(file)[1]]}"
    (tmp_path / file).write_bytes(source.replace("\n", end).encode())
    last = source.count("\n")
    assert answer("wanted", file, cwd=tmp_path) == (0, block(file, source, last - 2, last))


@pytest.mark.parametrize(
    ("suffix", "code"),
    [("js", "/[" * 500_000), ("sh", "<<END\n" * 166_666), ("js", ")/*" * 100_000 + "*/"), ("js", ")//" * 100_000)],
    ids=["slashes", "here-documents", "brackets-and-comments", "brackets-and-line-comments"],
)
def test_the_comment_above_is_found_quickly_in_any_text(tmp_path, suffix, code):
    """In a process of its own: through readdef, ast-grep would take far longer on these than the pass for comments."""
    path = tmp_path / f"a.{suffix}"
    mark = "#" if suffix == "sh" else "//"
    path.write_text(f"{code}\n\n{mark} about\nx\n")
    line = code.count("\n") + 4
    script = f"import runpy, sys; sys.path.insert(0, {str(CORE.parent)!r}); "
    script += f"print(runpy.run_path({str(CORE.with_name('readdef_defs.py'))!r})"
    script += f"['comment_above']({str(path)!r}, {line})[:2])"
    ran = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=30, check=True)
    assert ran.stdout == f"({line - 1}, {line - 1})\n"


@pytest.mark.parametrize("file", ["a.rs", "a.kt"])
def test_a_nested_comment_is_printed_whole(tmp_path, file):
    source = "x!();\n/* a\n   /* b */\n\n   c */\n" + DEFINED[os.path.splitext(file)[1]]
    (tmp_path / file).write_text(source)
    assert answer("wanted", file, cwd=tmp_path) == (0, block(file, source, 2, 6))


def test_a_comment_above_neighbouring_definitions_is_printed_once(tmp_path):
    source = "# a\ndef one():\n    pass\n    # tail\n\n# b\ndef two():\n    pass\n"
    (tmp_path / "a.py").write_text(source)
    assert answer("one,two", "a.py", cwd=tmp_path) == (0, block("a.py", source, 1, 4) + block("a.py", source, 6, 8))


LONG_COMMENTS = [
    # (lines before the definition, printed from this line, the lines that are only named)
    (["x = 1"] + ["# c"] * 30, 2, None),
    (["x = 1"] + ["# c"] * 31, 33, (2, 32)),
    (["x = 1"] + ["# c"] * 15 + [""] + ["# d"] * 15, 2, None),  # blank lines are not counted
    (["x = 1"] + ["# c"] * 16 + [""] + ["# d"] * 15, 19, (2, 17)),
    (["x = 1", "# e", ""] + ["# c"] * 16 + [""] + ["# d"] * 15, 21, (2, 19)),
    (["x = 1", "# e", ""] + ["# c"] * 31, 35, (2, 34)),
    (["# c"] * 29, 1, None),  # the description of a file
    (["# c"] * 31, 32, (1, 31)),
]


# A `/* */` comment is a block by itself, also with other comments directly above and below it.
BLOCKS = "x();\n/*\n" + " * a\n" * 13 + " */\n" + "// b\n" * 20 + "function wanted() {}\n"


@pytest.mark.parametrize(("above", "printed", "named"), LONG_COMMENTS)
def test_a_long_comment_is_named_in_whole_blocks(tmp_path, above, printed, named):
    source = "".join(line + "\n" for line in above) + "def wanted():\n    pass\n"
    (tmp_path / "a.py").write_text(source)
    expected = block("a.py", source, printed, len(above) + 2)
    if named:
        head, _, body = expected.partition("\n")
        expected = "%s\n[comment: a.py:%d-%d, %d lines]\n%s" % (head, *named, named[1] - named[0] + 1, body)
    assert answer("wanted", "a.py", cwd=tmp_path) == (0, expected)
    assert answer("a.py:2", cwd=tmp_path) == (0, expected)  # a line in the comment, printed or not


def test_a_block_comment_and_the_line_comments_below_it_are_two_blocks(tmp_path):
    (tmp_path / "a.js").write_text(BLOCKS)
    head, body = block("a.js", BLOCKS, 17, 37).split("\n", 1)
    assert answer("wanted", "a.js", cwd=tmp_path) == (0, head + "\n[comment: a.js:2-16, 15 lines]\n" + body)


@pytest.mark.parametrize(
    ("file", "source", "name", "tail"),
    [
        ("a.py", "# about\nX = 1\nX = 2\n", "X", "X also assigned: a.py:3\n"),
        ("a.go", "package a\nconst (\n\tFirst = iota\n\t// about\n\tSecond\n)\n", "Second", "in group a.go:2-6\n"),
    ],
)
def test_a_note_about_a_definition_stays_with_its_comment(tmp_path, file, source, name, tail):
    (tmp_path / file).write_text(source)
    first = source[: source.index("# about" if file == "a.py" else "// about")].count("\n") + 1
    assert answer(name, file, cwd=tmp_path) == (0, block(file, source, first, first + 1) + tail)


@pytest.mark.parametrize(
    ("above", "printed"),
    [
        ("// Copyright 2000 X\n\n/** Doc. */\n", 3),
        ("#!/usr/bin/env node\n// SPDX-License-Identifier: MIT\n\n// Doc.\n", 4),
        ("/*\n" + " * The LICENCE.\n" * 30 + " */\n\n/** Doc. */\n", 34),
        ("// Reads the thing.\n\n", 1),
        ("x();\n// Checks the license.\n", 2),
    ],
)
def test_a_licence_at_the_top_of_a_file_is_not_the_comment_of_a_definition(tmp_path, above, printed):
    source = above + "function wanted() {}\n"
    (tmp_path / "a.js").write_text(source)
    assert answer("wanted", "a.js", cwd=tmp_path) == (0, block("a.js", source, printed, source.count("\n")))


@pytest.mark.parametrize(
    ("asked", "first", "last"),
    [("b.py:2", 2, 5), ("b.py:3", 2, 5), ("b.py:1-2", 1, 2), ("b.py:2-4", 2, 5)],
)
def test_a_line_in_the_comment_gives_the_definition_and_a_range_goes_by_the_name_line(tmp_path, asked, first, last):
    source = "x = 1\n# about\n\ndef wanted():\n    pass\n"
    (tmp_path / "b.py").write_text(source)
    assert answer(asked, cwd=tmp_path) == (0, block("b.py", source, first, last))


def test_e_prints_the_definition_below_the_comment_it_hits(tmp_path):
    source = "x = 1\n# about\n\ndef wanted():\n    pass\n"
    (tmp_path / "b.py").write_text(source)
    assert answer("-e", "about", "b.py", cwd=tmp_path) == (0, block("b.py", source, 2, 5))


def test_a_comment_counts_towards_the_line_limit(tmp_path):
    function = "def %s():\n" + ("    x = 1\n" * 7 + "    x = 'hit'\n") * 15
    plain = function % "one" + function % "two"
    (tmp_path / "a.py").write_text(plain)
    assert "with only their hit lines" not in readdef("-e", "hit", "a.py", cwd=tmp_path).stdout
    (tmp_path / "a.py").write_text("# c\n" * 6 + function % "one" + "# c\n" * 6 + function % "two")
    assert "with only their hit lines: 1 of 2" in readdef("-e", "hit", "a.py", cwd=tmp_path).stdout


SECTIONS = "intro KEY\n\n# One\nKEY\nKEY\n\n## Sub\n```\n# KEY in a fence\n```\n## Other\ntext\n### Low KEY\n"


def test_e_prints_the_section_around_each_hit_in_markdown(tmp_path):
    (tmp_path / "a.md").write_text(SECTIONS)
    (tmp_path / "a.py").write_text("x = 'KEY'\n")  # a hit in code, in no function: its top-level statement
    spans = [(1, 1), (3, 5), (7, 10), (13, 13)]
    expected = block("a.py", "x = 'KEY'\n", 1, 1) + "".join(block("a.md", SECTIONS, *span) for span in spans)
    assert answer("-e", "KEY", cwd=tmp_path) == (0, expected)


def test_e_prints_markdown_hits_as_lines_when_a_hit_is_in_a_function(tmp_path):
    (tmp_path / "a.md").write_text("# One\nKEY\n")
    source = "def f():\n    KEY\n"
    (tmp_path / "a.py").write_text(source)
    assert answer("-e", "KEY", cwd=tmp_path) == (0, block("a.py", source, 1, 2) + "a.md:2:KEY\n")


@pytest.mark.parametrize(
    ("source", "pattern", "printed"),
    [
        ("KEY\ny\n", "KEY", "== a.md:1-2\n1:KEY\n2:y\n"),  # no heading
        ("Title\n===\nKEY\n", "KEY", "== a.md:1-3\n1:Title\n2:===\n3:KEY\n"),
        ("# A\ntext\n\n# B\n", "^$", "a.md:3:\n"),  # a blank line at the end of a section is not in it
    ],
)
def test_e_and_the_shapes_of_a_markdown_file(tmp_path, source, pattern, printed):
    (tmp_path / "a.md").write_text(source)
    assert answer("-e", pattern, "a.md", cwd=tmp_path) == (0, printed)


@pytest.mark.parametrize(("head", "title"), [("# Long KEY", " # Long KEY"), ("KEY", "")])
def test_e_lists_a_section_that_does_not_fit_with_its_hit_lines(tmp_path, head, title):
    source = head + "\n" + ("text\n" * 7 + "KEY\n") * 32 + "text\n" * 4 + "KEY\n## Short\nKEY\n"
    (tmp_path / "a.md").write_text(source)
    expected = (
        (
            "readdef: sections with only their hit lines: 1 of 2; read one as FILE:A-B\n"
            "== a.md:1-262%s\n" % title + "1:%s\n" % head
        )
        + "".join("%d:KEY\n" % n for n in [*range(9, 258, 8), 262])
        + block("a.md", source, 263, 264)
    )
    assert answer("-e", "KEY", "a.md", cwd=tmp_path) == (0, expected)


MACRO = "fn a() {}\n\n/// Says it.\n#[macro_export]\nmacro_rules! err_message {\n    ($($tt:tt)*) => {};\n}\n"


@pytest.mark.parametrize("asked", [("err_message", "a.rs"), ("err_message",), ("a.rs:6",)])
def test_a_rust_macro_is_found_by_name_and_by_line(tmp_path, asked):
    (tmp_path / "a.rs").write_text(MACRO)
    assert answer(*asked, cwd=tmp_path) == (0, block("a.rs", MACRO, 3, 7))


def test_e_prints_a_hit_in_a_rust_macro_as_its_line(tmp_path):
    (tmp_path / "a.rs").write_text(MACRO)
    assert answer("-e", "tt:tt", "a.rs", cwd=tmp_path) == (0, "a.rs:6:    ($($tt:tt)*) => {};\n")
