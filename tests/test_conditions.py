"""A block that -e prints in part has the headers that decide whether a hit runs."""

import re

import pytest
from helpers import answer


def filler(text, indent="    "):
    return "".join(indent + text.format(n) + "\n" for n in range(30))


PY = filler("x{} = 1")
DEEP = filler("x{} = 1", " " * 8)
DEEPER = filler("x{} = 1", " " * 12)
C = filler("x{} = 1;")
# file name -> (source, the lines of it that must be printed, those that must not). "<" marks the first kind, ">"
# the second.
CASES = {
    "a.py": (
        "def f(a):\n" + PY + "<    for i in a:\n" + DEEP + "<        if (i and\n<                a):\n" + DEEPER
        + ">        elif i > 1:\n" + DEEPER + "<        else:\n" + DEEPER + "            HIT()\n" + PY
    ),
    "elif.py": (
        "def f(a):\n" + PY + ">    if a:\n" + DEEP + "<    elif a > 1:\n" + DEEP + "        HIT()\n" + DEEP
        + "    else:\n" + DEEP
    ),
    "try.py": (
        "def f(a):\n" + PY + "<    try:\n" + DEEP + ">    except KeyError:\n" + DEEP + "<    else:\n" + DEEP
        + "        HIT()\n" + PY
    ),
    "match.py": (
        "def f(a):\n" + PY + "<    match a:\n        case 0:\n" + DEEPER + "<        case 1:\n" + DEEPER
        + "            HIT()\n" + PY
    ),
    "a.js": (
        "function f(a) {\n" + C + "<  switch (a) {\n  case 0:\n" + C + "<  case 1:\n<  case 2:\n" + C
        + "    HIT();\n  }\n" + C + ">  if (a)\n" + C + "  {}\n<  if (a)\n  {\n" + C + ">  } else if (a > 1) {\n"
        + C + "  }\n<  else {\n" + C + "    HIT();\n  }\n" + C + "}\n"
    ),
    "a.ts": (
        "function f(a: number) {\n" + C + "<  for (const b of a) {\n" + C + "<    try {} catch (e) {\n" + C
        + "      HIT();\n    }\n  }\n" + C + "}\n"
    ),
    "a.go": (
        "package a\n\nfunc f(a int) {\n" + C + "<\tfor a > 0 {\n" + C + ">\t\tif a == 1 {\n" + C
        + "<\t\t} else if a == 2 {\n" + C + "\t\t\tHIT()\n\t\t}\n<\t\tswitch a {\n\t\tcase 0:\n" + C
        + "<\t\tcase 3:\n" + C + "\t\t\tHIT()\n\t\t}\n\t}\n" + C + "}\n"
    ),
    "a.kt": (
        "fun f(a: Int) {\n" + filler("val x{} = 1") + "<    when (a) {\n        0 -> {}\n<        1 -> {\n"
        + filler("val y{} = 1") + "            HIT()\n        }\n    }\n<    if (a > 0) {\n" + filler("val z{} = 1")
        + "<    } else {\n" + filler("val w{} = 1") + "        HIT()\n    }\n" + filler("val v{} = 1") + "}\n"
    ),
    "a.rs": (
        "fn f(a: i32) {\n" + filler("let x{} = 1;") + "<    match a {\n        0 => {}\n<        1 if a > 0 => {\n"
        + filler("let y{} = 1;") + "            HIT();\n        }\n        _ => {}\n    }\n"
        + "<    let Some(b) = a else {\n"
        + filler("let z{} = 1;") + "        HIT();\n    };\n" + filler("let w{} = 1;") + "}\n"
    ),
    "A.java": (
        "class A {\n  void f(int a) {\n" + C + "<    switch (a) {\n      case 0:\n" + C + "<      case 1:\n" + C
        + "        HIT();\n    }\n    try {\n" + C + "<    } catch (Exception e) {\n" + C + "        HIT();\n    }\n"
        + C + "  }\n}\n"
    ),
    "a.c": (
        "void f(int a) {\n" + C + "<    while (a) {\n" + C + "<        do {\n" + C + "            HIT();\n"
        + C + "        } while (a);\n    }\n" + C + "}\n"
    ),
    "a.cpp": (
        "void f(int a) {\n" + C + "<    for (auto b : a) {\n" + C + "<        if constexpr (sizeof(b) > 1) {\n" + C
        + "            HIT();\n        }\n    }\n" + C + "}\n"
    ),
    "a.sh": (
        "f() {\n" + filler("x{}=1") + "<    if [ $a ]\n<    then\n" + filler("y{}=1") + "<    else\n"
        + filler("z{}=1") + "        HIT\n    fi\n<    case $a in\n    w) ;;\n<    x)\n" + filler("w{}=1")
        + "        HIT\n        ;;\n    esac\n" + filler("v{}=1") + "}\n"
    ),
}  # fmt: skip


def marked(source):
    """The source without its marks, and the numbers of the lines marked "<" and ">"."""
    lines = source.split("\n")
    wanted = {n for n, line in enumerate(lines, 1) if line.startswith("<")}
    unwanted = {n for n, line in enumerate(lines, 1) if line.startswith(">")}
    return "\n".join(re.sub(r"^[<>]", "", line) for line in lines), wanted, unwanted


def numbers(out):
    return {int(n) for n in re.findall(r"^(\d+):", out, re.M)}


@pytest.mark.parametrize("name", CASES)
def test_the_headers_that_decide_a_hit_are_in_the_excerpt(tmp_path, name):
    source, wanted, unwanted = marked(CASES[name])
    (tmp_path / name).write_text(source)
    code, out = answer("-e", "HIT", name, cwd=tmp_path)
    shown = numbers(out)
    assert code == 0 and "excerpt" in out, out
    assert not wanted - shown and not unwanted & shown, (sorted(wanted - shown), sorted(unwanted & shown), out)


@pytest.mark.parametrize(
    ("name", "head", "tail"),
    [
        ("a.py", "def f(a, b):\n" + PY, "<    if (a\n<        * b):\n" + DEEP + "        HIT()\n" + PY),
        ("a.py", "def f(a, b):\n" + PY, "<    if (a\n<        // b):\n" + DEEP + "        HIT()\n" + PY),
        (
            "a.c",
            "void f(int a, int *b) {\n" + C,
            "<    if (a\n<        *b)\n    {\n" + C + "        HIT();\n    }\n}\n",
        ),
        # A `/*` in a string or in a `//` comment opens no comment.
        (
            "a.rs",
            "fn f(p: &str, b: bool) {\n" + filler("let x{} = 1;"),
            '<    if p.starts_with("src/*")\n<        && b\n<        && p.len() > 3\n    {\n'
            + filler("let y{} = 1;", "        ")
            + "        HIT();\n    }\n}\n",
        ),
        (
            "a.c",
            "void f(char *p, int b) {\n" + C,
            '<    if (match(p, "*/*")\n<        && b\n<        && *p)\n    {\n' + C + "        HIT();\n    }\n}\n",
        ),
        (
            "a.js",
            "function f(p, b) {\n" + C,
            '<    if (p === "*/*"\n<        && b\n<        && p)\n    {\n' + C + "        HIT();\n    }\n}\n",
        ),
        (
            "a.c",
            "void f(int p, int b) {\n" + C,
            "<    if (p // see src/*\n<        && b\n<        && p)\n    {\n" + C + "        HIT();\n    }\n}\n",
        ),
        # Code that starts like a comment.
        (
            "a.js",
            "class A {\n  #q;\n  f(b) {\n" + C,
            "<    if (b &&\n<        #q in b)\n    {\n" + C + "        HIT();\n    }\n  }\n}\n",
        ),
        (
            "a.js",
            "function f(a, b) {\n" + C,
            "<    if (a\n<        /* why */ && b)\n    {\n" + C + "        HIT();\n    }\n}\n",
        ),
        (
            "a.sh",
            "f() {\n" + filler("x{}=1"),
            "<    if [ $a ] &&  # and then\n<        [ $b ]\n<    then\n"
            + filler("y{}=1", "        ")
            + "        HIT\n    fi\n}\n",
        ),
        (
            "a.sh",
            "f() {\n" + filler("x{}=1"),
            '<    if grep -q "and then" f &&\n<        [ $b ]\n<    then\n'
            + filler("y{}=1", "        ")
            + "        HIT\n    fi\n}\n",
        ),
    ],
)
def test_a_condition_line_that_starts_like_a_comment_is_kept(tmp_path, name, head, tail):
    source, wanted, _ = marked(head + tail)
    (tmp_path / name).write_text(source)
    out = answer("-e", "HIT", name, cwd=tmp_path)[1]
    assert "excerpt" in out and wanted <= numbers(out), (sorted(wanted - numbers(out)), out)


@pytest.mark.parametrize(
    ("header", "end"),
    [
        ("if [ $a = 'then' ] &&\nb\nthen", "fi"),
        ("if [ $a = $'it\\'s then' ] &&\nb\nthen", "fi"),
        ('if [ "$(echo "then")" ] &&\nb\nthen', "fi"),
        ('if grep -q "one\nthen two" f &&\nb\nthen', "fi"),
        ('if [ $a = \\" ] && grep "then" f &&\nb\nthen', "fi"),
        ("if ./then.sh a.then --then ${a#then} &&\nb\nthen", "fi"),
        ("if then=1 make-then &&\nb\nthen", "fi"),
        ("if a; then :; elif grep then f &&\nb\nthen", "fi"),
        ("while ! ./do.sh make-do --do &&\nb\ndo", "done"),
        ("until [ $a = do ] &&\nb\ndo", "done"),
        ("for a in do \\\nb\ndo", "done"),
        ("case in\nin", "esac"),
    ],
)
def test_a_word_of_a_bash_condition_does_not_end_its_header(tmp_path, header, end):
    body = filler("y{}=1", "        ") + "        HIT\n"
    if end == "esac":
        body = "    a)\n" + body + "        ;;\n"
    marks = "".join(f"<    {line}\n" for line in header.split("\n"))
    source, wanted, _ = marked("f() {\n" + filler("x{}=1") + marks + body + f"    {end}\n}}\n")
    (tmp_path / "a.sh").write_text(source)
    out = answer("-e", "HIT", "a.sh", cwd=tmp_path)[1]
    assert "excerpt" in out and wanted <= numbers(out), (sorted(wanted - numbers(out)), out)


def test_a_block_comment_before_a_body_is_not_part_of_its_header(tmp_path):
    comment = ">    /* one\n>     * two\n>       three\n>     */\n"
    source, _, unwanted = marked(
        "void f(int a) {\n" + C + "    if (a)\n" + comment + "    {\n" + C + "        HIT();\n    }\n}\n"
    )
    (tmp_path / "a.c").write_text(source)
    out = answer("-e", "HIT", "a.c", cwd=tmp_path)[1]
    assert "excerpt" in out and not unwanted & numbers(out), out


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.py", "def f(a):\n" + PY + "<    if a:\n>        # one\n>        # two\n" + DEEP + "        HIT()\n" + PY),
        (
            "a.js",
            "function f(a) {\n" + C + "<    if (a)\n>    // one\n>    // two\n    {\n" + C + "    HIT();\n  }\n}\n",
        ),
        # The `else` of the header is not the one a comment names.
        (
            "a.js",
            "function f(a) {\n" + C + "<  if (a) {\n" + C + ">  } // or else\n<  else {\n" + C + "    HIT();\n  }\n}\n",
        ),
    ],
)
def test_comment_lines_are_not_part_of_a_header(tmp_path, name, source):
    source, wanted, unwanted = marked(source)
    (tmp_path / name).write_text(source)
    out = answer("-e", "HIT", name, cwd=tmp_path)[1]
    assert "excerpt" in out and wanted <= numbers(out) and not unwanted & numbers(out), out


def test_a_long_header_is_cut_at_the_header_limit(tmp_path):
    condition = "    if (a\n" + "".join(f"        and a{n}\n" for n in range(20)) + "    ):\n"
    (tmp_path / "a.py").write_text("def f(a):\n" + PY + condition + filler("y{} = 1", "        ") + "        HIT()\n")
    shown = numbers(answer("-e", "HIT", "a.py", cwd=tmp_path)[1])
    assert set(range(32, 42)) <= shown and 45 not in shown, sorted(shown)


def test_callers_prints_its_excerpt_without_them(tmp_path):
    source = "def f(a):\n" + PY + "    if a:\n" + filler("y{} = 1", "        ") + "        HIT()\n"
    (tmp_path / "a.py").write_text(source)
    out = answer("--callers", "HIT", "a.py", cwd=tmp_path)[1]
    assert "excerpt" in out and 32 not in numbers(out), out
