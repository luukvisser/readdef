"""GDScript, by the plug-in in examples/gdscript. Its grammar is compiled by the user: READDEF_TEST_GDSCRIPT names the
built library, so that the other tests run as they do for a user without one. The cases are those of pull request 3."""

import os
import pathlib
import shutil
import subprocess

import pytest
from helpers import ROOT, answer, block, core

GRAMMAR = os.environ.get("READDEF_TEST_GDSCRIPT", "")
SOURCE = """\
class_name Player
extends Node

signal hit(amount: int)
enum Mode { IDLE, RUN }
enum Long {
\tONE,
}
const LIMIT := 3
@export var speed: float = 1.0
@export_range(0, 1)
var ratio := 0.5
var health: int:
\tset(value):
\t\tvar clamped := value
\t\thealth = clamped
\tget:
\t\treturn health


## Starts with a mode.
func _init(mode := Mode.IDLE) -> void:
\tvar local := 1
\tprint(local, mode)


# Moves.
@rpc("any_peer")
func jump(
\theight: Dictionary = {"k": ":"},  # why
\tname := "#x",
) -> void:
\tsuper.jump(height)
\tInner.new().jump()
\tvar later := func inner(x): return x


static func make() -> Player:
\treturn Player.new()


class Inner extends RefCounted:
\tvar health := 1

\tfunc jump(): pass
"""
# name -> the first and last lines of its blocks
FOUND = {
    "Player": [(1, 1)],
    "hit": [(4, 4)],
    "Mode": [(5, 5)],
    "Long": [(6, 8)],
    "LIMIT": [(9, 9)],
    "speed": [(10, 10)],
    "ratio": [(11, 12)],
    "health": [(13, 18), (43, 43)],
    "_init": [(21, 24)],
    "jump": [(27, 35), (45, 45)],
    "make": [(38, 39)],
    "Inner": [(42, 45)],
    "Player.jump": [(27, 35)],
    "Inner.jump": [(45, 45)],
    "Player.Inner.health": [(43, 43)],
}
OUTLINE = """\
== a.gd
1 class_name Player
4 signal hit(amount: int)
5 enum Mode
6-8 enum Long
9 const LIMIT := 3
10 @export var speed: float = 1.0
11-12 var ratio := 0.5
13-18 var health: int:
22-24 func _init(mode := Mode.IDLE) -> void:
28-35 func jump(height: Dictionary = {"k": ":"}, name := "#x") -> void:
38-39 static func make() -> Player:
42-45 class Inner extends RefCounted:
43   var health := 1
45   func jump():
"""


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A folder with SOURCE as a.gd, and beside it a copy of the example plug-in with the built grammar."""
    if not GRAMMAR:
        pytest.skip("READDEF_TEST_GDSCRIPT names no compiled grammar")
    plugin = tmp_path / "plugin"
    plugin.mkdir()
    shutil.copy(ROOT / "examples" / "gdscript" / "gdscript.toml", plugin)
    shutil.copy(GRAMMAR, plugin / "gdscript.so")
    monkeypatch.setenv("READDEF_LANGUAGES", str(plugin / "gdscript.toml"))
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "a.gd").write_text(SOURCE)
    return folder


def plugin_file(project: pathlib.Path) -> pathlib.Path:
    return project.parent / "plugin" / "gdscript.toml"


@pytest.mark.parametrize("name", FOUND)
def test_a_definition_is_printed_whole(project, name):
    expected = "".join(block("a.gd", SOURCE, first, last) for first, last in FOUND[name])
    assert answer(name, "a.gd", cwd=project) == (0, expected)


def test_a_folder_is_searched(project):
    (project / "b.py").write_text("def make():\n    pass\n")
    code, out = answer("make", ".", cwd=project)
    assert (code, out) == (0, block("a.gd", SOURCE, 38, 39) + "== b.py:1-2\n1:def make():\n2:    pass\n")


@pytest.mark.parametrize("name", ["local", "clamped", "later"])
def test_a_local_of_a_function_or_setter_is_no_result(project, name):
    code, out = answer(name, "a.gd", cwd=project)
    assert code == 1 and out.startswith(f"readdef: not found: {name}; the word is at a.gd:")


def test_an_outline_has_each_signature_without_the_body(project):
    assert answer("--outline", "a.gd", cwd=project) == (0, OUTLINE)


def test_a_line_and_a_text_print_the_function_around_them(project):
    around = block("a.gd", SOURCE, 21, 24)
    assert answer("a.gd:23", cwd=project) == (0, around)
    assert answer("-e", "print", "a.gd", cwd=project) == (0, around)


def test_calls_of_a_name_also_at_the_end_of_a_chain(project):
    expected = "a.gd:33: jump: \tsuper.jump(height)\na.gd:34: jump: \tInner.new().jump()\n"
    assert answer("--call-lines", "jump", "a.gd", cwd=project) == (0, expected)


def test_a_comment_in_the_first_column_does_not_end_a_function(project):
    source = "func whole(a):\n# aside\n\ta.map(func(x): return x)\n\treturn a\n"  # v6.1.0 cuts it
    (project / "c.gd").write_text(source)
    assert answer("whole", "c.gd", cwd=project) == (0, block("c.gd", source, 1, 4))


@pytest.mark.parametrize("group", ['@export_group("G")', '@export_subgroup("G", "p_")', '@export_category("G")'])
@pytest.mark.parametrize(
    ("between", "definition"),
    [
        ("", "@export var a := 1"),
        ("\n# aside\n\n", "@export var a := 1"),
        ("", "var a := 1"),
        ("", "@export_range(0, 1)\nvar a := 1"),
        ("\n", "@onready\nvar a := 1"),
        ("", '@warning_ignore("x")\nfunc a():\n\tpass'),
    ],
)
def test_an_annotation_that_heads_a_group_is_no_part_of_a_definition(project, group, between, definition):
    source = f"{group}\n{between}{definition}\n"
    (project / "g.gd").write_text(source)
    last = source.count("\n")
    first = last - definition.count("\n")
    # A comment above the definition is its own, as in every language.
    first -= 2 if "#" in between else 0
    assert answer("a", "g.gd", cwd=project) == (0, block("g.gd", source, first, last))
    assert answer("--outline", "g.gd", cwd=project)[1].splitlines()[1].startswith(f"{last - definition.count(chr(10))}")


def test_code_the_grammar_cannot_read_is_warned_of(project):
    (project / "c.gd").write_text("func broken(a):\n\tvar b = (a\n\treturn b\n")
    code, out = answer("broken", "c.gd", cwd=project)
    assert code == 0 and "readdef: the code of this block does not parse near line " in out


def test_a_library_that_does_not_load_is_said_and_exits_2(project):
    (project.parent / "plugin" / "gdscript.so").write_text("no library")
    code, out = answer("make", "a.gd", cwd=project)
    assert code == 2 and "readdef: plug-in gdscript cannot run: " in out


def aborting(project, tmp_path):
    """Put in the plug-in's place a library whose scanner aborts at a backtick: built here over the real one."""
    source = next(pathlib.Path(GRAMMAR).parent.rglob("parser.h"), None)
    compiler = shutil.which("cc")
    if not source or not compiler:
        pytest.skip("no compiler or parser.h beside the grammar")
    shim = tmp_path / "shim.c"
    shim.write_text(
        '#include "parser.h"\n#include <dlfcn.h>\n#include <stdlib.h>\nstatic TSLanguage copy;\n'
        "static bool (*scan)(void *, TSLexer *, const bool *);\n"
        "static void (*advance)(TSLexer *, bool);\n"
        "static void spy(TSLexer *l, bool skip) { advance(l, skip); if (l->lookahead == '`') abort(); }\n"
        "static bool bad(void *p, TSLexer *l, const bool *v) {\n"
        "    if (l->lookahead == '`') abort();\n    advance = l->advance;\n    l->advance = spy;\n"
        "    bool found = scan(p, l, v);\n    l->advance = advance;\n    return found;\n}\n"
        "const TSLanguage *tree_sitter_gdscript(void) {\n"
        f'    void *h = dlopen("{GRAMMAR}", RTLD_NOW | RTLD_LOCAL);\n'
        '    copy = *((const TSLanguage *(*)(void))dlsym(h, "tree_sitter_gdscript"))();\n'
        "    scan = copy.external_scanner.scan;\n    copy.external_scanner.scan = bad;\n    return &copy;\n}\n"
    )
    library = project.parent / "plugin" / "gdscript.so"
    subprocess.run([compiler, "-shared", "-fPIC", f"-I{source.parent}", "-o", library, shim, "-ldl"], check=True)
    (project / "a.gd").unlink()
    (project / "good.gd").write_text("func make():\n\tpass\n")
    (project / "bad.gd").write_text("func make():\n\tpass\n`\n")
    (project / "b.py").write_text("def make():\n    pass\n")


GOOD = "== b.py:1-2\n1:def make():\n2:    pass\n"


def test_a_file_that_crashes_the_grammar_is_left_out_alone(project, tmp_path):
    aborting(project, tmp_path)
    code, out = answer("make", ".", cwd=project)
    assert code == 0 and GOOD in out and "== good.gd:1-2\n" in out, out
    assert "readdef: not searched: ./bad.gd (ast-grep crashed or ran out of memory)\n" in out, out
    assert "cannot run" not in out and "not covered" not in out, out


def test_a_grammar_whose_crash_takes_other_files_along_is_left_out(project, tmp_path):
    """After CRASHES runs scan_batches() no longer splits what crashes."""
    aborting(project, tmp_path)
    module = core()
    module.CRASHES = 0
    _code, out = answer("make", "good.gd", "bad.gd", "b.py", cwd=project, module=module)
    assert GOOD in out and "plug-in gdscript cannot run: ast-grep crashed" in out, out
    assert "not covered" not in out and "good.gd" in out and "bad.gd" in out, out


@pytest.mark.parametrize(("symbol", "code"), [("tree_sitter_gdscript", 0), ("tree_sitter_other", 2)])
def test_the_symbol_names_the_function_of_the_library(project, symbol, code):
    text = plugin_file(project).read_text().replace("[grammar]\n", f'[grammar]\nsymbol = "{symbol}"\n')
    plugin_file(project).write_text(text)
    assert answer("make", "a.gd", cwd=project)[0] == code


def test_without_the_plug_in_nothing_of_it_is_known(project, monkeypatch):
    monkeypatch.delenv("READDEF_LANGUAGES")
    code, out = answer("nothing_such", ".", cwd=project)
    assert code == 1 and out.startswith("readdef: not found: nothing_such")


@pytest.mark.parametrize("annotation", ['@warning_ignore_start("unused")', '@warning_ignore_restore("unused")'])
@pytest.mark.parametrize("declared", ["func go():\n\tpass", "var go := 1"])
def test_ignored_warnings_do_not_start_a_definition(project, annotation, declared):
    source = f"extends Node\n{annotation}\n{declared}\n"
    (project / "w.gd").write_text(source)
    assert answer("go", "w.gd", cwd=project) == (0, block("w.gd", source, 3, source.count("\n")))


def test_an_ignored_warning_of_one_definition_starts_it(project):
    source = 'extends Node\n@warning_ignore("unused")\nfunc go():\n\tpass\n'
    (project / "w.gd").write_text(source)
    assert answer("go", "w.gd", cwd=project) == (0, block("w.gd", source, 2, 4))
