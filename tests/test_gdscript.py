"""GDScript, whose grammar the user compiles: READDEF_GDSCRIPT names it. CI builds one and gives it to these tests as
READDEF_TEST_GDSCRIPT, so that the other tests run as they do for a user without one."""

import os

import pytest
from helpers import answer, block, readdef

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
a.gd:1 class_name Player
a.gd:4 signal hit(amount: int)
a.gd:5 enum Mode
a.gd:6-8 enum Long
a.gd:22-24 func _init(mode := Mode.IDLE) -> void:
a.gd:28-35 func jump(height: Dictionary = {"k": ":"}, name := "#x") -> void:
a.gd:38-39 static func make() -> Player:
a.gd:42-45 class Inner extends RefCounted:
a.gd:45   func jump():
"""


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A folder with SOURCE as a.gd, and the grammar set."""
    if not GRAMMAR:
        pytest.skip("READDEF_TEST_GDSCRIPT names no compiled grammar")
    monkeypatch.setenv("READDEF_GDSCRIPT", GRAMMAR)
    (tmp_path / "a.gd").write_text(SOURCE)
    return tmp_path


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


def test_code_the_grammar_cannot_read_is_warned_of(project):
    source = "func broken(a):\n\tvar b = (a\n\treturn b\n"
    (project / "c.gd").write_text(source)
    code, out = answer("broken", "c.gd", cwd=project)
    assert code == 0 and "readdef: the code of this block does not parse near line " in out


def test_a_library_that_does_not_load_exits_2(project, monkeypatch):
    (project / "bad.so").write_text("no library")
    monkeypatch.setenv("READDEF_GDSCRIPT", str(project / "bad.so"))
    done = readdef("make", "a.gd", cwd=project)
    assert done.returncode == 2 and "Cannot load custom language library" in done.stdout


# These need no grammar.


@pytest.mark.parametrize("value", ["gdscript.so", "./gdscript.so", "/no/such/gdscript.so"])
def test_a_grammar_that_is_no_absolute_path_of_a_file_exits_2(tmp_path, monkeypatch, value):
    (tmp_path / "gdscript.so").write_text("")  # there, but a project must not be able to name it
    monkeypatch.setenv("READDEF_GDSCRIPT", value)
    said = f"readdef: READDEF_GDSCRIPT is not the absolute path of a file: {value!r}\n"
    assert answer("make", cwd=tmp_path) == (2, said)


def test_without_a_grammar_a_folder_names_the_files_that_are_not_read(tmp_path, monkeypatch):
    monkeypatch.delenv("READDEF_GDSCRIPT", raising=False)
    (tmp_path / "a.gd").write_text(SOURCE)
    code, out = answer("make", ".", cwd=tmp_path)
    said = "readdef: not found: make; in files of a type readdef does not read: a.gd\n"
    assert (code, out) == (1, said + "a.gd:38:static func make() -> Player:\n")
