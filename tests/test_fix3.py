"""Behaviour tests for the fix3 brief: A1-A3, M1-M6, S1-S7, the nits, C1-C5."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from helpers import READDEF, answer, capped, needs_scripts, readdef

import readdef_mcp

PY = "def plain():\n    pass\n"


def test_a1_a_folder_named_first_does_not_narrow_the_search_for_the_other_names(tmp_path):
    (tmp_path / "onboarding").mkdir()
    (tmp_path / "onboarding" / "in.py").write_text("def onboarding():\n    pass\n")
    (tmp_path / "outside.py").write_text("def onboarding():\n    pass\n\n\ndef other_name():\n    pass\n")
    # onboarding is a folder and a definition: the definition wins, and other_name is found outside the folder.
    code, out = answer("onboarding", "other_name", cwd=tmp_path)
    assert code == 0
    assert out.count("def onboarding") == 2  # in and out of the folder
    assert "def other_name" in out
    assert "not found" not in out


def test_a1_a_folder_named_first_whose_name_is_no_definition_stays_the_path_and_says_so(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "p.py").write_text("def parse():\n    pass\n")
    (tmp_path / "elsewhere.py").write_text("def parse():\n    pass\n")
    # `src parse` still looks up parse under src only, and says that src was taken as a folder.
    assert answer("src", "parse", cwd=tmp_path) == (
        0,
        "readdef: src is a folder, not a definition: searched only in it\n"
        "== src/p.py:1-2\n1:def parse():\n2:    pass\n",
    )


def test_a1_a_bare_name_that_is_a_folder_says_its_files_are_printed_whole(tmp_path):
    (tmp_path / "websocket").mkdir()
    (tmp_path / "websocket" / "w.py").write_text(PY)
    assert answer("websocket", cwd=tmp_path) == (
        0,
        "readdef: websocket is a folder, not a definition: its files are printed whole\n"
        "== websocket/w.py:1-2\n1:def plain():\n2:    pass\n",
    )


RUST = """struct Worker<'s> {
    name: &'s str,
}

impl<'s> Worker<'s> {
    fn run_one(&self) -> i32 {
        1
    }
}

impl<'_> Worker<'_> {
    fn run_two(&self) -> i32 {
        2
    }
}

struct B<T> {
    t: T,
}

impl<T> B<T>
where
    T: Copy,
{
    fn generic(&self) {}
}

impl<const N: usize> B<[u8; N]> {
    fn const_generic(&self) {}
}

trait Foo {}
impl Foo for Worker<'_> {
}
"""


@pytest.mark.parametrize(
    ("asked", "name"),
    [
        ("Worker.run_one", "run_one"),
        ("Worker.run_two", "run_two"),  # the anonymous lifetime '_
        ("B.generic", "generic"),  # a where clause
        ("B.const_generic", "const_generic"),  # a const generic
    ],
)
@pytest.mark.parametrize("end", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_a2_a_rust_impl_with_a_lifetime_finds_its_methods(tmp_path, asked, name, end):
    (tmp_path / "w.rs").write_bytes(RUST.replace("\n", end).encode())
    code, out = answer(asked, cwd=tmp_path)
    assert code == 0
    assert f"fn {name}" in out
    assert "not found" not in out


def test_a3_a_pattern_with_regex_constructs_gives_no_bogus_name(tmp_path):
    (tmp_path / "a.py").write_text(PY)
    # (?i) is a flag group and \b an escape: neither is a name to suggest.
    assert answer("-e", "(?i)\\bzzqqx\\b", cwd=tmp_path) == (1, "readdef: no hit: (?i)\\bzzqqx\\b\n")
    # a character class holds no name either
    assert answer("-e", "zz[qa]qx", cwd=tmp_path) == (1, "readdef: no hit: zz[qa]qx\n")


def _many(path, count=900):
    path.write_text("".join(f"def function_{i:02d}(alpha, beta):\n    return alpha + beta\n\n\n" for i in range(count)))


def test_m1_an_outline_that_fits_no_block_names_every_file(tmp_path, monkeypatch):
    _many(tmp_path / "f1.py")
    _many(tmp_path / "f2.py")
    code, out = capped("--outline", "f1.py", "f2.py", cwd=tmp_path, cap=24000, monkeypatch=monkeypatch)
    assert code == 0
    assert len(out) <= 24000
    assert "f1.py" in out and "f2.py" in out  # neither file is dropped without being named
    assert "read next:" in out


@pytest.mark.skipif(sys.platform == "win32", reason="Windows permission bits cannot make a folder unreadable")
def test_m3_a_folder_outline_reports_an_unreadable_subfolder(tmp_path):
    (tmp_path / "a.py").write_text(PY)
    (tmp_path / "locked").mkdir()
    (tmp_path / "locked" / "c.py").write_text(PY)
    (tmp_path / "locked").chmod(0o000)
    try:
        done = readdef("--outline", ".", cwd=tmp_path)
    finally:
        (tmp_path / "locked").chmod(0o755)
    assert done.returncode == 0  # something useful was printed
    assert "readdef: not searched:" in done.stdout and "locked" in done.stdout
    assert "== a.py\n1-2 " in done.stdout  # the readable files are still outlined


def test_m4_an_unreadable_folder_does_not_switch_off_the_suggestions(tmp_path):
    (tmp_path / "a.py").write_text(PY)
    (tmp_path / "locked").mkdir()
    (tmp_path / "locked").chmod(0o000)
    try:
        done = readdef("nope/a.py", cwd=tmp_path)
    finally:
        (tmp_path / "locked").chmod(0o755)
    assert done.stdout == "readdef: no such file or directory: nope/a.py; same name: a.py\n"


def test_m4_a_name_that_is_not_utf_8_does_not_switch_off_the_suggestions(tmp_path):
    (tmp_path / "a.py").write_text(PY)
    with open(os.path.join(tmp_path, "bad\xff.py"), "wb") as f:
        f.write(PY.encode())
    done = readdef("nope/a.py", cwd=tmp_path)
    assert done.stdout == "readdef: no such file or directory: nope/a.py; same name: a.py\n"


def test_m5_a_dash_file_is_spelled_with_dot_slash_in_an_outline(tmp_path):
    (tmp_path / "-x.py").write_text(PY)
    code, out = answer("--outline", "--names", ".", cwd=tmp_path)
    assert code == 0
    assert "== ./-x.py\n1-2 plain\n" in out


def test_m5_a_dash_file_is_spelled_with_dot_slash_in_a_whole_folder_print(tmp_path):
    (tmp_path / "-x.py").write_text(PY)
    code, out = answer(".", cwd=tmp_path)
    assert code == 0
    assert "== ./-x.py:1-2\n" in out


def test_m6_a_recursive_glob_over_a_symlink_loop_terminates(tmp_path):
    (tmp_path / "real.py").write_text(PY)
    (tmp_path / "a").symlink_to(tmp_path, target_is_directory=True)
    (tmp_path / "b").symlink_to(tmp_path, target_is_directory=True)
    done = readdef("--outline", "**/*.py", cwd=tmp_path)  # helpers' timeout fails the test on a hang
    assert done.returncode == 0
    assert "== real.py\n1-2 " in done.stdout


def test_s2_a_path_with_control_characters_cannot_inject_lines(tmp_path):
    weird = "ev\nil\x1b[31mred"
    if sys.platform != "win32":  # its file names cannot hold control characters; the argument still can
        (tmp_path / weird).mkdir()
    done = readdef("plain", weird + "/nope.py", cwd=tmp_path)
    assert done.returncode == 2
    assert done.stdout.count("\n") == 1  # one line only: the name is escaped, not printed raw
    assert "ev" in done.stdout and "nope.py" in done.stdout


def test_s3_an_unknown_option_with_only_mode_flags_left_suggests_no_command(tmp_path):
    assert answer("--outline", "--bogus", cwd=tmp_path) == (2, "readdef: unknown option: --bogus\n")


def test_s3_an_unknown_option_keeps_the_forced_style_in_the_suggestion(tmp_path):
    (tmp_path / "a.py").write_text(PY)
    assert answer("--outline", "--signatures", "--bogus", "a.py", cwd=tmp_path) == (
        2,
        "readdef: unknown option: --bogus; try: readdef --outline --signatures a.py\n",
    )


def test_s4_a_held_back_markdown_file_keeps_the_forced_signatures_style(tmp_path, monkeypatch):
    (tmp_path / "small.py").write_text(PY)
    (tmp_path / "big.md").write_text("# T\n\n" + "".join(f"## S{i}\n\ntext\n\n" for i in range(100)))
    code, out = capped(
        "--outline", "--signatures", "small.py", "big.md", cwd=tmp_path, cap=200, monkeypatch=monkeypatch
    )
    assert code == 0
    assert "read next: --outline --signatures big.md" in out
    assert "--names big.md" not in out


def test_s5_a_missing_file_of_a_range_in_a_pattern_search_gets_the_suggestion(tmp_path):
    (tmp_path / "local.py").write_text(PY)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "local.py").write_text(PY)
    assert answer("-e", "x", "nope/local.py:1-2", cwd=tmp_path) == (
        2,
        "readdef: no such file or directory: nope/local.py; same name: local.py, sub/local.py\n",
    )


@pytest.mark.skipif(sys.platform == "win32", reason="Windows cannot delete the working folder")
def test_s6_a_deleted_working_folder_names_the_path(tmp_path):
    # Run readdef with a cwd that is deleted before the call: the missing path is still named, not a crash line.
    gone = tmp_path / "gone"
    gone.mkdir()
    code = "import os, runpy, sys\nos.chdir(%r)\nos.rmdir(%r)\n" % (
        str(gone),
        str(gone),
    ) + "sys.argv = ['readdef', 'plain', 'nope/x.py']\nrunpy.run_path(%r, run_name='__main__')\n" % str(READDEF)
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 2
    assert done.stdout == "readdef: no such file or directory: nope/x.py\n"
    assert "Traceback" not in done.stderr


@needs_scripts  # and Windows has no password entry to name the home
def test_s7_an_empty_home_still_guards_the_password_home(tmp_path, monkeypatch):
    # HOME="" must not switch the home guard off: with cwd in the password home, no walk happens. The `rg` on PATH
    # refuses and logs any listing from the home, so a broken guard cannot walk it in this test.
    pwd = pytest.importorskip("pwd")
    home = Path(pwd.getpwuid(os.getuid()).pw_dir)  # the run's HOME may be another folder
    log = tmp_path / "walked"
    real = shutil.which("rg")
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "rg").write_text(
        "#!%s\nimport os, sys\nif '--files' in sys.argv and os.getcwd() == %r:\n"
        "    open(%r, 'a').write('walked home\\n')\n    sys.exit(2)\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (sys.executable, str(home), str(log), real, real)
    )
    (tools / "rg").chmod(0o755)
    monkeypatch.setenv("HOME", "")
    done = readdef("plain", "nope/x.py", cwd=home, path=tools)
    assert done.returncode == 2
    assert done.stdout == "readdef: no such file or directory: nope/x.py\n"
    assert not log.exists()


def test_nit_help_wins_over_the_names_bad_use(tmp_path):
    done = readdef("--names", "-h", cwd=tmp_path)
    assert done.returncode == 0
    assert done.stdout.startswith("usage: readdef")
    done = readdef("--help", "--names", cwd=tmp_path)
    assert done.returncode == 0
    assert done.stdout.startswith("usage: readdef")


def test_nit_signatures_with_e_says_drop_signatures(tmp_path):
    (tmp_path / "a.py").write_text(PY)
    assert answer("--signatures", "-e", "f", "a.py", cwd=tmp_path) == (
        2,
        'readdef: --outline does not go with -e; drop --signatures: readdef -e f a.py (MCP: give it in "pattern")\n',
    )


def test_nit_the_list_alias_after_signatures_gives_one_outline_in_the_tip(tmp_path):
    (tmp_path / "a.py").write_text(PY)
    code, out = answer("--signatures", "--list", "a.py", cwd=tmp_path)
    assert code == 0
    assert out.count("--outline") == 1  # in the tip command


def test_c2_an_outline_lists_module_constants_and_variables(tmp_path):
    (tmp_path / "c.py").write_text('CONST = 1\nother = "x"\n\n\ndef f():\n    pass\n')
    assert answer("--outline", "c.py", cwd=tmp_path) == (
        0,
        '== c.py\n1 CONST = 1\n2 other = "x"\n5-6 def f():\n',
    )


def test_c3_a_folder_outline_that_does_not_fit_names_tests_and_documents_too(tmp_path, monkeypatch):
    _many(tmp_path / "code.py", 400)
    _many(tmp_path / "test_code.py", 400)
    (tmp_path / "notes.md").write_text("# T\n\n" + "".join(f"## S{i}\n\ntext\n\n" for i in range(200)))
    code, out = capped("--outline", "--names", ".", cwd=tmp_path, cap=8000, monkeypatch=monkeypatch)
    assert code == 0
    assert len(out) <= 8000
    assert out.endswith("./: code.py notes.md test_code.py\n")  # no definitions, and every file is named


def test_c5_a_kotlin_class_with_a_kdoc_and_an_annotated_constructor_prints_whole(tmp_path):
    (tmp_path / "a.kt").write_text(
        "@Serializable\n"
        "internal data class FrontendRoute\n"
        "/**\n * KDoc between the name and the constructor.\n */\n"
        "@VisibleForTesting constructor(\n"
        "    private val rawPath: String? = null,\n"
        ") : HAStartDestinationRoute {\n"
        "\n"
        "    constructor(target: String) : this(target)\n"
        "\n"
        "    val target: String get() = rawPath\n"
        "}\n"
        "\n"
        "fun after() {}\n"
    )
    code, out = answer("FrontendRoute", cwd=tmp_path)
    assert code == 0
    assert out.startswith("== a.kt:1-13\n")  # the whole class, not only its two header lines
    assert "val target: String get()" in out
    assert "fun after" not in out


KOTLIN_COMPLETE = """class A {
    val x = 1
}

@Deprecated("no")
fun old() = 1

data class P(val a: Int)

@Serializable
class Q

class Outer {
    class Inner {
        fun f() = 1
    }

    init {
        println("x")
    }
}

class NoBody
@Deprecated("x")
fun after() = 2
"""


@pytest.mark.parametrize(("name", "lines"), [("A", "1-3"), ("P", "8-8"), ("Inner", "14-16"), ("NoBody", "23-23")])
def test_a_kotlin_class_that_is_not_cut_ends_where_it_ends(tmp_path, name, lines):
    (tmp_path / "a.kt").write_text(KOTLIN_COMPLETE)
    code, out = answer(name, cwd=tmp_path)
    assert code == 0
    assert out.startswith(f"== a.kt:{lines}\n")


@pytest.mark.parametrize(
    ("source", "lines"),
    [
        ("class Cut\n    /** d */\n    constructor(\n        val a: Int,\n    ) : Base(a),\n        Other\n", "1-6"),
        ("class Cut\n    /** d */\n    private constructor(val a: Int) {\n    fun g() = 1\n}\n", "1-5"),
        ('class Cut\n@A @B("x")\n// c\nconstructor(val a: Int) :\n    Base()\n\nfun z() = 1\n', "1-5"),
    ],
)
def test_a_cut_kotlin_header_runs_to_the_end_of_its_constructor_supertypes_and_body(tmp_path, source, lines):
    (tmp_path / "a.kt").write_text(source)
    code, out = answer("Cut", cwd=tmp_path)
    assert code == 0
    assert out.startswith(f"== a.kt:{lines}\n")


def test_c1_the_mcp_reply_is_an_error_only_when_nothing_useful_was_printed(tmp_path):
    # The command exits 0 when it printed something useful, so exit 2 is an error whatever it printed, such as
    # the usage text; a call ended by a signal keeps what it printed readable.
    text, failed = readdef_mcp._map(b"usage: readdef NAME\n", b"", 2)
    assert failed and "usage" in text
    text, failed = readdef_mcp._map(b"== a.py:1-2\n1:def plain():\n", b"", 143)
    assert not failed and "== a.py:1-2" in text
    text, failed = readdef_mcp._map(b"readdef: no such file or directory: x\n", b"", 2)
    assert failed
    text, failed = readdef_mcp._map(b"", b"", 0)
    assert not failed


def test_c4_a_tip_in_an_mcp_reply_names_mcp_arguments(tmp_path):
    text, _ = readdef_mcp._map(b"tip: readdef --outline --names many.py\n", b"", 0)
    assert "tip: read with " in text
    assert '"outline": ["many.py"]' in text and '"style": "names"' in text
    assert "readdef --outline" not in text
    text, _ = readdef_mcp._map(b"tip: readdef -e pat src/\n", b"", 0)
    assert '"pattern": "pat"' in text and '"paths": ["src/"]' in text


def test_nit_an_outline_dedups_files_reached_through_nested_folders(tmp_path):
    (tmp_path / "sub" / "deep").mkdir(parents=True)
    (tmp_path / "sub" / "deep" / "g.py").write_text(PY)
    (tmp_path / "sub" / "top.py").write_text("def h():\n    pass\n")
    # sub/deep is inside sub: each file is outlined once, not once per folder that reaches it.
    assert answer("--outline", "sub", "sub/deep", cwd=tmp_path) == (
        0,
        "== sub/deep/g.py\n1-2 plain\n== sub/top.py\n1-2 h\n",
    )


def test_nit_a_repeated_outline_flag_is_taken_once(tmp_path):
    (tmp_path / "a.py").write_text(PY)
    assert answer("--outline", "--outline", "a.py", cwd=tmp_path) == (0, "== a.py\n1-2 def plain():\n")


def test_a_glob_class_takes_a_bracket_and_a_negated_one_stays_in_one_folder(tmp_path):
    (tmp_path / "x").mkdir()
    for name in ("x[1].py", "xac.py", "x-c.py", "x/c.py"):
        (tmp_path / name).write_text("def plain():\n    pass\n")
    done = readdef("--outline", "x[[]1].py", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.startswith("== x[1].py\n"), done.stdout
    for pattern, matched in (("x[!z]c.py", ["x-c.py", "xac.py"]), ("x[^-]c.py", ["xac.py"]), ("x[-]c.py", ["x-c.py"])):
        done = readdef("--outline", "--names", pattern, cwd=tmp_path)
        assert [line[3:] for line in done.stdout.splitlines() if line.startswith("== ")] == matched, pattern
