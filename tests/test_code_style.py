"""--code (MCP: style "code"): source without the comments and docstrings that have their lines to themselves."""

import pytest
from helpers import answer

# One file per grammar; the lines that are left out are marked with GONE.
SOURCES = {
    "a.py": '# GONE head\n"""GONE module."""\n\n\n# GONE above\ndef f(x):\n    # GONE first\n    """GONE doc.\n\n'
    '    GONE more.\n    GONE """\n    s = "# kept"  # kept\n    """kept, not first"""\n    return s\n\n\nclass C:\n'
    '    """GONE class."""\n\n    def g(self): """kept inline"""\n',
    "a.c": "/* GONE doc. */\nint f(int *p) {\n    /* GONE one\n       GONE two */\n    *p = 0; /* kept\n"
    "                 kept */\n    /* kept */ *p = 1;\n    return 0; // kept\n}\n",
    "a.cpp": "// GONE\nint f() {\n    // GONE\n    return 0;\n}\n",
    "a.rs": '/// GONE doc.\n/// GONE more.\nfn f() {\n    //! GONE inner\n    let s = "// kept";\n    /* GONE */\n}\n',
    "a.go": "// GONE doc.\nfunc f() {\n\t// GONE\n\ts := `\n// kept\n`\n}\n",
    "A.java": '/** GONE doc. */\nclass f {\n  // GONE café €\n  String s = "é"; /* kept */\n    /* GONE € */\n}\n',
    "a.kt": "/** GONE doc. */\nfun f() {\n    // GONE\n    /* GONE\n     GONE */\n}\n",
    "a.js": "// GONE\nfunction f() {\n  // GONE\n  return '// kept';\n}\n",
    "a.ts": "/* GONE */\nfunction f(): void {\n  // GONE\n}\n",
    "a.jsx": "// GONE\nconst f = () => (\n  <div>\n    {/* kept */}\n    // kept text\n  </div>\n);\n",
    "a.sh": "# GONE\nf() {\n    # GONE\n    cat <<E\n# kept\nE\n}\n",
    "crlf.go": "// GONE\r\nfunc f() {\r\n\t// GONE\r\n\tg() // kept\r\n}\r\n",
    "bom.java": "\ufeff/** GONE */\nclass f {\n}\n",
}


def numbered(source):
    """The lines of `source` as a whole-file print numbers them."""
    return [f"{n}:{line.removesuffix(chr(13))}" for n, line in enumerate(source.removesuffix("\n").split("\n"), 1)]


@pytest.mark.parametrize("name", SOURCES)
def test_only_the_comments_on_their_own_lines_are_left_out(tmp_path, name):
    source = SOURCES[name]
    (tmp_path / name).write_text(source, encoding="utf-8", newline="")
    code, out = answer("--code", name, cwd=tmp_path)
    # The empty line inside the Python docstring is part of it.
    kept = [line for line in numbered(source.removeprefix("\ufeff")) if "GONE" not in line]
    kept = [line for line in kept if (name, line) != ("a.py", "9:")]
    assert code == 0 and out.split("\n")[1:-1] == kept, out


def test_without_the_flag_every_line_is_printed(tmp_path):
    (tmp_path / "a.py").write_text(SOURCES["a.py"])
    assert answer("a.py", cwd=tmp_path)[1].splitlines()[1:] == numbered(SOURCES["a.py"])


def test_a_script_is_read_by_its_first_line_which_stays(tmp_path):
    (tmp_path / "run").write_text("#!/usr/bin/env bash\n# GONE\nf() {\n    :\n}\n")
    out = answer("--code", "./run", cwd=tmp_path)[1]
    assert out.split("\n")[1:-1] == ["1:#!/usr/bin/env bash", "3:f() {", "4:    :", "5:}"]


@pytest.mark.parametrize(
    "asked",
    [("f", "a.py"), ("a.py:8",), ("a.py:5-14",), ("-e", "return s", "a.py"), ("--callers", "len", "a.py")],
    ids=" ".join,
)
def test_every_form_that_prints_source_takes_it(tmp_path, asked):
    (tmp_path / "a.py").write_text(SOURCES["a.py"].replace("return s\n", "return s if len(s) else s\n"))
    code, out = answer("--code", *asked, cwd=tmp_path)
    assert code == 0 and "def f(x):" in out and "GONE" not in out, out


def test_what_a_cap_leaves_out_is_named_by_its_next_line(tmp_path, monkeypatch):
    body = "".join(f"    # GONE {i}\n    value_{i} = {i}\n" for i in range(300))
    (tmp_path / "big.py").write_text("def big():\n" + body)
    monkeypatch.setenv("READDEF_MAX_CHARS", "600")
    out = answer("--code", "big.py", cwd=tmp_path)[1]
    last = [line for line in out.splitlines() if line[:1].isdigit()][-1]
    n = int(last.partition(":")[0])
    assert "GONE" not in out and f"cut after line {n}; not printed, read next: big.py:{n + 1}-601" in out, out


def test_a_range_of_comments_alone_under_a_small_cap(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("# GONE\n" * 40)
    monkeypatch.setenv("READDEF_MAX_CHARS", "10")
    code, out = answer("--code", "a.py:1-40", cwd=tmp_path)
    assert code == 0 and out.startswith("== a.py:1-40\n") and "GONE" not in out, out


def test_after_e_it_is_the_text_searched_for(tmp_path):
    (tmp_path / "a.py").write_text('def f():\n    return "--code"\n')
    assert '2:    return "--code"' in answer("-e", "--code", "a.py", cwd=tmp_path)[1]


def test_a_pattern_spelled_as_a_style_flag_is_searched(tmp_path):
    (tmp_path / "flags.py").write_text('def flags():\n    return "--names"\n')
    code, out = answer("--code", "-e", "--names", "flags.py", cwd=tmp_path)
    assert code == 0 and 'return "--names"' in out, out


@pytest.mark.parametrize("flag", ["--outline", "--signatures"])
def test_it_does_not_go_with_an_outline(tmp_path, flag):
    (tmp_path / "a.py").write_text(SOURCES["a.py"])
    code, out = answer("--code", flag, "a.py", cwd=tmp_path)
    assert code == 2 and out.startswith("readdef: --code leaves comments out of source"), out
