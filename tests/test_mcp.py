"""readdef-mcp: the installed command, driven over stdio."""

import json
import os
import shutil
import subprocess
import sys
import tomllib

import pytest
from helpers import READDEF, ROOT, Client, block, git, install, needs_scripts, readdef, write

pytestmark = [needs_scripts, pytest.mark.process]


SAMPLE_PY = '''"""Sample module."""

CONSTANT = 42


def greet(name):
    """Greet someone."""
    return f"hello {name}"


class Greeter:
    def greet(self, name):
        return greet(name)
'''

NOTES_MD = """# Title

Intro text.

## Setup

Setup body line one.
Setup body line two.

## Usage

Usage body.
"""

BIG_PY = "\n\n".join(f"def f{i:03d}():\n    return {i}" for i in range(50)) + "\n"


@pytest.fixture
def command(tmp_path):
    return install(tmp_path / "bin") / "readdef-mcp"


@pytest.fixture
def tree(tmp_path):
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "sample.py").write_text(SAMPLE_PY)
    (folder / "notes.md").write_text(NOTES_MD)
    (folder / "big.py").write_text(BIG_PY)
    return folder


@pytest.fixture(params=[{}, {"READDEF_STAY_ALIVE": "0"}], ids=["fork", "per-call"])
def client(command, tree, request):
    """One server per way of running a call; without os.fork both start a Python per call."""
    instance = Client(command, tree, request.param)
    yield instance
    instance.close()


def test_initialize(client):
    reply = client.request(
        "initialize",
        {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "pytest", "version": "1"}},
    )
    result = reply["result"]
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert result["serverInfo"] == {"name": "readdef", "version": project["version"]}
    assert result["protocolVersion"] == "2025-06-18"
    assert "tools" in result["capabilities"]
    # Every session pays for it, also one that never uses the tool.
    said = result["instructions"]
    assert len(said) <= 250 and said.startswith("Reading code") and "search for the `read` tool" in said


def test_tools_list(client):
    reply = client.request("tools/list")
    tools = reply["result"]["tools"]
    assert [tool["name"] for tool in tools] == ["read"]
    tool = tools[0]
    assert set(tool["inputSchema"]["properties"]) == {
        "names",
        "locations",
        "pattern",
        "calls",
        "paths",
        "outline",
        "style",
    }
    assert tool["inputSchema"]["additionalProperties"] is False
    assert tool["annotations"]["readOnlyHint"] is True
    assert tool["title"] == tool["annotations"]["title"] == "readdef"
    # The answer is sent in every session: it must stay small.
    assert len(json.dumps(reply)) < 2400


def test_protocol_errors(client):
    assert client.request("no/such-method")["error"]["code"] == -32601
    assert client.request("tools/call", {"name": "nope", "arguments": {}})["error"]["code"] == -32602
    assert client.proc.stdin and client.proc.stdout
    client.proc.stdin.write("not json\n")
    client.proc.stdin.flush()
    assert json.loads(client.proc.stdout.readline())["error"]["code"] == -32700


def test_names(client):
    text, failed = client.call({"names": ["greet"], "paths": ["."]})
    assert not failed
    assert "== sample.py:6-8" in text
    assert "def greet(name):" in text
    assert "== sample.py:12-13" in text  # the method of the same name, too


def test_names_default_folder(client):
    # Without paths, readdef searches the server's own current directory.
    text, failed = client.call({"names": ["Greeter"]})
    assert not failed
    assert "class Greeter:" in text


def test_a_single_string_is_read_as_a_list_of_one(client):
    # Each of the five list arguments takes one string as a list of that one string.
    for argument, value in (
        ("names", "greet"),
        ("locations", "sample.py:6"),
        ("calls", "greet"),
        ("outline", "sample.py"),
    ):
        as_string = client.call({argument: value})
        assert as_string == client.call({argument: [value]}), argument
        assert not as_string[1], argument
    as_string = client.call({"names": ["greet"], "paths": "."})
    assert as_string == client.call({"names": ["greet"], "paths": ["."]})
    assert not as_string[1]
    # The string is not split beyond what a list element gets: a comma means the same either way.
    assert client.call({"names": "greet,Greeter"}) == client.call({"names": ["greet,Greeter"]})


@pytest.mark.parametrize(
    "value",
    [True, False, 0, 1, 1.5, {}, {"a": 1}, [], [""], ["a", 1], ["a", None], "", None],
)
def test_a_wrong_type_stays_refused(client, value):
    for argument in ("names", "locations", "calls", "outline", "paths"):
        text, failed = client.call({argument: value})
        assert failed, (argument, value)
        assert text


def test_the_string_form_keeps_the_value_checks(client):
    text, failed = client.call({"names": "a\x00b"})
    assert failed and "NUL" in text
    text, failed = client.call({"names": "-x"})
    assert failed and "starts with '-'" in text
    text, failed = client.call({"calls": "-x", "pattern": "x"})
    assert failed and "starts with '-'" in text


def test_heading(client):
    text, failed = client.call({"names": ["# Setup"], "paths": ["notes.md"]})
    assert not failed
    assert "## Setup" in text
    assert "Setup body line one." in text


def test_a_release_by_version(client, tree):
    (tree / "CHANGELOG.md").write_text(
        "## [Unreleased]\n\n## [1.2.3] - 2024-05-01\n\n### Added\n\n- Feature A\n\n## [1.2.2] - 2024-04-01\n\n- Old\n"
    )
    text, failed = client.call({"names": ["1.2.3"], "paths": ["CHANGELOG.md"]})
    assert not failed
    assert "== CHANGELOG.md:3-7" in text
    assert "### Added" in text and "- Feature A" in text
    assert "1.2.2" not in text  # the whole release, not up to its first subsection


def test_paths_restrict_the_search(client):
    text, failed = client.call({"names": ["f007"], "paths": ["big.py"]})
    assert not failed
    assert "def f007():" in text
    assert "sample.py" not in text


def test_locations(client):
    text, failed = client.call({"locations": ["sample.py:13"]})
    assert not failed
    assert "def greet(self, name):" in text  # the innermost definition around the line
    text, failed = client.call({"locations": ["sample.py:1-3"]})
    assert not failed
    assert "CONSTANT = 42" in text
    text, failed = client.call({"locations": ["notes.md"]})
    assert not failed
    assert "# Title" in text
    assert "Usage body." in text  # a FILE alone is printed whole


def test_pattern(client):
    text, failed = client.call({"pattern": "hello", "paths": ["."]})
    assert not failed
    assert "def greet(name):" in text  # the function around the hit


def test_an_ignore_comment_and_a_projects_sgconfig_change_nothing(client, tree):
    (tree / "sgconfig.yml").write_text("ruleDirs: [nope\n")
    (tree / "hid.py").write_text("# ast-grep-ignore\n\ndef hidden():\n    pass\n")
    (tree / "t.c").write_text("static int table[] = {\n    1,\n    2,\n};\n")
    text, failed = client.call({"names": ["hidden"], "locations": ["t.c:3"]})
    assert not failed
    assert "3:def hidden():\n" in text and "== t.c:1-4\n" in text
    text, failed = client.call({"outline": ["hid.py"]})
    assert (text, failed) == ("== hid.py\n3-4 def hidden():\n", False)


def test_calls(client):
    text, failed = client.call({"calls": ["greet"], "paths": ["."]})
    assert not failed
    # One line per call, named by the method around it, and no code around it.
    assert text == "sample.py:13: greet:         return greet(name)\n"


def test_outline(client):
    text, failed = client.call({"outline": ["sample.py", "notes.md"]})
    assert not failed
    assert text == (
        "== sample.py\n"
        "3 CONSTANT = 42\n"
        "6-8 def greet(name):\n"
        "11-13 class Greeter:\n"
        "12-13   def greet(self, name):\n"
        "== notes.md\n"
        "1-3 # Title\n"
        "5-8   ## Setup\n"
        "10-12   ## Usage\n"
    )


def test_an_outline_value_that_is_no_file_is_refused(client):
    for arguments in ({"outline": [""]}, {"outline": ["-h"]}):
        text, failed = client.call(arguments)
        assert failed, arguments
        assert text


def test_outline_with_one_line_says_what_reads_the_definition_around_it(client):
    text, failed = client.call({"outline": ["sample.py:6"]})
    assert failed
    assert text == (
        "readdef: --outline takes a file or FILE:A-B; for the definition around a line use readdef sample.py:6"
        ' (MCP: give it in "locations")\n'
    )


def test_outline_with_a_line_range_lists_the_definitions_in_it(client):
    text, failed = client.call({"outline": ["sample.py:12-13"]})
    assert (failed, text) == (False, "== sample.py\n11-13 class Greeter:\n12-13   def greet(self, name):\n")


def test_outline_with_names_and_locations_is_one_call(client):
    text, failed = client.call({"outline": ["sample.py"], "names": ["greet"], "locations": ["notes.md:5-8"]})
    assert not failed, text
    bodies, outline = text.split("--- outline ---\n")
    assert "== sample.py:6-8\n" in bodies and "## Setup" in bodies, text
    assert (
        outline
        == "== sample.py\n3 CONSTANT = 42\n6-8 def greet(name):\n11-13 class Greeter:\n12-13   def greet(self, name):\n"
    )
    # The next call does not repeat the outline.
    text, failed = client.call({"names": ["greet"]})
    assert not failed and "outline" not in text, text


def test_outline_with_names_keeps_the_style(client):
    text, failed = client.call({"outline": ["sample.py"], "names": ["greet"], "style": "names"})
    assert not failed and text.endswith(
        "--- outline ---\n== sample.py\n3 CONSTANT\n6-8 greet\n11-13 Greeter\n12-13   greet\n"
    ), text


def test_outline_with_a_name_that_is_not_found_is_still_an_answer(client):
    text, failed = client.call({"outline": ["sample.py"], "names": ["no_such_name"]})
    assert not failed and "readdef: not found" in text and "3 CONSTANT = 42\n" in text, text


def test_outline_and_names_that_give_nothing_are_an_error(client):
    text, failed = client.call({"outline": ["nope.py"], "names": ["no_such_name"]})
    assert failed and "no such file" in text, text


def test_outline_takes_paths_that_only_repeat_its_files(client):
    text, failed = client.call({"outline": ["sample.py"], "paths": ["sample.py"]})
    assert (failed, text[:13]) == (False, "== sample.py\n"), text
    text, failed = client.call({"outline": ["sample.py"], "paths": ["notes.md"]})
    assert failed and "give names with it" in text, text


def test_lines_of_a_printed_class_are_not_named_to_read_next(command, tree):
    attributes = "".join(f"    a{n} = '{'x' * 40}'\n" for n in range(12))
    source = "class C:\n" + attributes + "\n    def m(self):\n        pass\n"
    (tree / "c.py").write_text(source)
    whole = block("c.py", source, 1, 16)
    client = Client(command, tree, {"READDEF_MAX_CHARS": str(len(whole) + 10)})
    try:
        for arguments in (
            {"names": ["C", "m"], "paths": ["c.py"]},
            {"names": ["C"], "paths": ["c.py"], "locations": ["c.py:15-16"]},
        ):
            assert client.call(arguments) == (whole, False), arguments
    finally:
        client.close()


def test_paths_beside_locations_with_nothing_to_look_up_is_not_printed(client):
    plain = client.call({"locations": ["sample.py:6"]})[0]
    note = "readdef: paths ignored: with no name to look up there; give a file to print in locations\n"
    assert client.call({"locations": ["sample.py:6"], "paths": ["other.py"]}) == (note + plain, False)
    # Paths that only say where the file of the location is need no line.
    for paths in (["sample.py"], ["."]):
        assert client.call({"locations": ["sample.py:6"], "paths": paths}) == (plain, False), paths


def test_paths_is_not_printed_when_every_name_has_its_own_file(client, tree):
    (tree / "other.py").write_text("def unrelated():\n    pass\n")
    note = "readdef: paths ignored: with no name to look up there; give a file to print in locations\n"
    for names in (["sample.py:greet"], ["sample.py:6"], ["sample.py:Greeter::greet"]):
        plain = client.call({"names": names})[0]
        assert "unrelated" not in plain, plain
        assert client.call({"names": names, "paths": ["other.py"]}) == (note + plain, False), names
    # A bare name beside it is looked up there, and a container before `::` is no file.
    for names in (["sample.py:greet", "unrelated"], ["Greeter::unrelated"]):
        text = client.call({"names": names, "paths": ["other.py"]})[0]
        assert "unrelated" in text and "paths ignored" not in text, (names, text)


def test_a_path_in_calls_with_nothing_to_look_up_is_said(client):
    note = "readdef: paths ignored: with no name to look up there; give a file to print in locations\n"
    plain = client.call({"locations": ["sample.py:6"]})[0]
    assert client.call({"locations": ["sample.py:6"], "calls": ["./sample.py"]}) == (note + plain, False)


def test_the_note_about_paths_is_within_the_output_limit(command, tree):
    (tree / "big.py").write_text("def big():\n" + "    x = 1\n" * 200)
    client = Client(command, tree, {"READDEF_MAX_CHARS": "1500"})
    try:
        text, failed = client.call({"locations": ["big.py"], "paths": ["other.py"]})
    finally:
        client.close()
    assert not failed and text.startswith("readdef: paths ignored") and len(text) <= 1500, (len(text), text)


def test_calls_of_a_bare_folder_name_say_how_to_give_the_folder(client, tree):
    (tree / "nodir").mkdir()
    text = client.call({"calls": ["nodir"]})[0]
    assert "nodir is also a folder: to search in it write ./nodir" in text, text


def test_calls_that_are_all_files_name_the_mcp_argument(client):
    text, failed = client.call({"calls": ["gone.py"]})
    assert failed and '(MCP: "calls": ["target"])' in text, text


def test_outline_takes_and_ignores_paths_that_are_folders_holding_its_files(client, tree):
    (tree / "sub" / "deep").mkdir(parents=True)
    (tree / "sub" / "deep" / "more.py").write_text("def more():\n    return 2\n")
    for outline, paths in (
        (["sample.py"], ["."]),
        (["sample.py"], [str(tree)]),
        ([str(tree / "sample.py")], ["./"]),
        (["sample.py:6-13"], ["."]),
        (["sub/deep/more.py"], ["sub"]),
        (["sub/deep/more.py"], ["sub/deep/", str(tree / "sub")]),
        (["sample.py", "sub/deep/more.py"], ["sub", "sample.py"]),
    ):
        plain, failed = client.call({"outline": outline})
        assert not failed and "== " in plain, plain
        assert client.call({"outline": outline, "paths": paths}) == (plain, False), (outline, paths)
    # A location beside it is read from its own file, and the folder is not printed whole.
    arguments = {"outline": ["sample.py"], "locations": ["notes.md:5-8"]}
    assert client.call({**arguments, "paths": ["."]}) == client.call(arguments)


def test_outline_takes_paths_that_hold_its_files_through_symlinks_or_as_written(client, tree):
    (tree.parent / "out").mkdir()
    (tree.parent / "out" / "o.py").write_text("def o():\n    return 1\n")
    (tree / "src").mkdir()
    (tree / "src" / "lo.py").symlink_to("../../out/o.py")
    (tree / "linked").symlink_to("../out")
    (tree.parent / "project_link").symlink_to(tree)
    for outline, paths in (
        (["src/lo.py"], ["src"]),
        (["src/lo.py"], ["."]),
        (["linked/o.py"], ["."]),
        (["linked/o.py"], ["linked"]),
        (["src/lo.py:1-2"], ["src"]),
        (["sample.py"], [str(tree.parent / "project_link")]),  # the same folder only once symlinks are followed
    ):
        plain, failed = client.call({"outline": outline})
        assert not failed and "== " in plain, plain
        assert client.call({"outline": outline, "paths": paths}) == (plain, False), (outline, paths)


def test_a_deleted_working_folder_refuses_relative_paths_and_keeps_the_server(command, tmp_path, tree):
    (tmp_path / "gone").mkdir()
    client = Client(command, tmp_path / "gone")
    try:
        assert client.request("ping")["result"] == {}
        (tmp_path / "gone").rmdir()
        for outline, paths in (([str(tree / "sample.py")], ["."]), (["sample.py"], [str(tree)])):
            text, failed = client.call({"outline": outline, "paths": paths})
            assert failed and "give names with it" in text and "Traceback" not in text, text
        assert client.request("ping")["result"] == {}
    finally:
        client.close()


def test_outline_refuses_paths_that_do_not_hold_its_files(client, tree):
    (tree / "sub").mkdir()
    (tree / "sub" / "extra.py").write_text("def extra():\n    return 1\n")
    (tree / "sam").mkdir()
    for outline, paths in (
        (["sample.py"], ["sub"]),
        (["sample.py"], [".", "sub"]),
        (["sample.py"], [".", "notes.md"]),
        (["sample.py"], ["sam"]),  # a folder whose name starts the file's
        (["sample.py"], ["no_such_folder"]),
        (["no_such.py"], ["."]),
        (["sub/extra.py"], ["sample.py"]),
    ):
        text, failed = client.call({"outline": outline, "paths": paths})
        assert failed and "give names with it" in text, (outline, paths, text)


def test_a_folder_in_paths_beside_outline_still_limits_where_names_are_looked_up(client, tree):
    (tree / "sub").mkdir()
    (tree / "sub" / "extra.py").write_text("def greet():\n    return 1\n")
    text, failed = client.call({"outline": ["sample.py"], "names": ["greet"], "paths": ["sub"]})
    assert not failed
    assert "== sub/extra.py:1-2\n" in text and "== sample.py:6-8\n" not in text, text


def test_the_only_definition_of_a_name_is_an_answer_of_the_tool(client):
    text, failed = client.call({"names": ["sample.Greeter"]})
    assert not failed
    assert text.startswith(
        "readdef: not found: sample.Greeter; found: Greeter sample.py:11\n"
        "== sample.py:11-13 (not found: sample.Greeter; showing Greeter)\n"
        "11:class Greeter:\n"
    ), text


def test_the_location_the_outline_error_names_prints_the_lines(client):
    text, failed = client.call({"locations": ["sample.py:6-8"]})
    assert not failed
    assert text == ('== sample.py:6-8\n6:def greet(name):\n7:    """Greet someone."""\n8:    return f"hello {name}"\n')


def test_outline_with_a_folder_outlines_its_files_with_names(client, tree):
    (tree / "sub" / "deep").mkdir(parents=True)
    (tree / "sub" / "extra.py").write_text("def extra():\n    return 1\n")
    (tree / "sub" / "deep" / "more.py").write_text("def more():\n    return 2\n")
    text, failed = client.call({"outline": ["sub"]})
    assert not failed
    assert text == "== sub/deep/more.py\n1-2 more\n== sub/extra.py\n1-2 extra\n"
    # A glob that matches a folder under it outlines that folder the same way.
    text, failed = client.call({"outline": ["sub/*/"]})
    assert not failed
    assert text == "== sub/deep/more.py\n1-2 more\n"


def test_outline_style_forces_names_and_signatures_on_a_file_and_a_folder(client, tree):
    (tree / "sub").mkdir()
    (tree / "sub" / "extra.py").write_text("def extra():\n    return 1\n")
    signatures = (
        "== sample.py\n3 CONSTANT = 42\n6-8 def greet(name):\n11-13 class Greeter:\n12-13   def greet(self, name):\n"
    )
    names = "== sample.py\n3 CONSTANT\n6-8 greet\n11-13 Greeter\n12-13   greet\n"
    text, failed = client.call({"outline": ["sample.py"], "style": "names"})
    assert (failed, text) == (False, names)
    text, failed = client.call({"outline": ["sample.py"], "style": "signatures"})
    assert (failed, text) == (False, signatures)
    text, failed = client.call({"outline": ["sub"], "style": "signatures"})
    assert (failed, text) == (False, "== sub/extra.py\n1-2 def extra():\n")
    text, failed = client.call({"outline": ["sub"], "style": "names"})
    assert (failed, text) == (False, "== sub/extra.py\n1-2 extra\n")


def test_a_style_without_outline_or_pattern_changes_nothing(client):
    for arguments, line in (
        ({"names": ["greet"]}, "6:def greet(name):\n"),
        ({"locations": ["sample.py:6-8"]}, "6:def greet(name):\n"),
        ({"calls": ["greet"]}, "sample.py:13: greet:         return greet(name)\n"),
        ({"calls": ["greet"], "locations": ["sample.py:6-8"]}, "6:def greet(name):\n"),
    ):
        plain, failed = client.call(arguments)
        assert not failed and line in plain, plain
        for style in ("names", "signatures"):
            if style == "signatures" and "names" in arguments:
                continue  # it prints the definitions of names as signatures
            assert client.call({**arguments, "style": style}) == (plain, False), (arguments, style)


def test_a_style_alone_or_of_an_unknown_value_is_refused(client):
    for arguments in (
        {"style": "names"},
        {"style": "names", "paths": ["sub"]},
        {"outline": ["sample.py"], "style": "wide"},
        {"outline": ["sample.py"], "style": ["names"]},
        {"outline": ["sample.py"], "style": None},  # null is refused, as a null list is
    ):
        text, failed = client.call(arguments)
        assert failed, arguments
        assert text
        if arguments.get("style") == "names" and "outline" not in arguments:
            assert "give at least one of names, locations, calls, outline or pattern" in text, arguments


def test_outline_with_a_name_says_give_it_in_names_and_the_name_works(client):
    text, failed = client.call({"outline": ["greet"]})
    assert failed
    assert text == (
        "readdef: --outline takes files, not the name greet; for its definition use readdef greet"
        ' (MCP: give it in "names")\n'
    )
    text, failed = client.call({"names": ["greet"]})
    assert not failed
    assert "== sample.py:6-8\n" in text and "6:def greet(name):\n" in text
    assert "== sample.py:12-13\n" in text and "12:    def greet(self, name):\n" in text


def test_an_empty_outline_is_refused_with_one_line(client):
    text, failed = client.call({"outline": []})
    assert failed
    assert "give at least one of names, locations, calls, outline or pattern" in text


def test_calls_suggests_the_near_defined_name_for_a_misspelling(client):
    text, failed = client.call({"calls": ["gret"], "paths": ["."]})
    assert not failed
    assert "no call found: gret; near: greet sample.py:6" in text


def test_pattern_miss_suggests_the_near_defined_name(client):
    text, failed = client.call({"pattern": "gret", "paths": ["."]})
    assert not failed
    assert "no hit: gret" in text
    assert "not found: gret; near: greet sample.py:6" in text


def test_a_call_that_readdef_refuses_is_an_error(client):
    for arguments in (
        {"locations": ["sample.py:9-5"]},
        {"locations": ["sample.py:0-5"]},
        {"names": ["greet"], "locations": ["sample.py:9-5"]},
    ):
        text, failed = client.call(arguments)
        assert failed, arguments
        assert text.startswith("usage: readdef "), text


@pytest.mark.skipif(os.name != "posix", reason="a script as a program")
def test_a_failing_ast_grep_is_an_error(command, tree):
    program = command.parent / "ast-grep"  # the one beside the command comes first
    program.write_text(f"#!{sys.executable}\nimport sys\nsys.stderr.write('boom\\n')\nsys.exit(3)\n")
    program.chmod(0o755)
    (tree / "app.js").write_text("function greet() {\n  return 1;\n}\n")
    broken = Client(command, tree)
    try:
        text, failed = broken.call({"names": ["greet"], "paths": ["app.js"]})
    finally:
        broken.close()
    assert (text, failed) == ("boom\n", True)


def test_one_name_found_and_one_missed_is_a_normal_result(client):
    text, failed = client.call({"names": ["greet", "no_such_name_xyz"], "paths": ["sample.py"]})
    assert not failed
    assert "def greet(name):" in text
    assert "not found: no_such_name_xyz" in text


def test_miss_is_a_normal_result(client):
    text, failed = client.call({"names": ["no_such_name_xyz"], "paths": ["."]})
    assert not failed
    assert "not found" in text
    text, failed = client.call({"pattern": "zzz_no_hit", "paths": ["."]})
    assert not failed
    assert "no hit" in text


def test_bad_input(client):
    for arguments in (
        {},
        {"paths": ["."]},
        {"names": ["greet"], "bogus": 1},
        {"names": [""]},
        {"bogus": 1},
        {"calls": [""]},
    ):
        text, failed = client.call(arguments)
        assert failed, arguments
        assert text


def test_calls_errors_show_one_valid_example(client):
    for value in (
        "sample.py:1",
        "/q/repo/sample.py:6-8",
        "no/such.py",
        "/q/repo/sample.py:8:",
        'sample.py:8:    return f"hello {name}"',
        "/q/repo/x.py:534:await loader.load(hass)",
        "/q/repo/x.py:load: await loader.load(hass)",
    ):
        text, failed = client.call({"calls": [value]})
        assert failed, value
        assert "calls takes names" in text and 'e.g. "calls": ["async_load"]' in text


def test_a_glob_in_paths_and_in_locations(client):
    text, failed = client.call({"names": ["greet"], "paths": ["sam*.py"]})
    assert not failed and "== sample.py:6-8" in text
    text, failed = client.call({"names": ["greet"], "paths": ["nope*.py"]})
    assert failed and "no file matches: nope*.py" in text
    text, failed = client.call({"locations": ["sam*.py:6"]})
    assert not failed and "== sample.py:6-8" in text


def test_a_folder_in_locations_prints_its_files(client, tree):
    (tree / "sub").mkdir()
    (tree / "sub" / "other.py").write_text("def other():\n    return 1\n")
    text, failed = client.call({"locations": ["sub"]})
    assert not failed
    assert text == (
        "readdef: sub is a folder, not a definition: its files are printed whole\n"
        "== sub/other.py:1-2\n1:def other():\n2:    return 1\n"
    )
    text, failed = client.call({"locations": ["sub:1"]})
    assert failed and "is a folder" in text


def test_bad_call_is_a_tool_error(client):
    # readdef exits 2: a path that does not exist, a bad pattern.
    text, failed = client.call({"names": ["greet"], "paths": ["../nope/"]})
    assert failed
    assert "no such file or directory" in text
    text, failed = client.call({"pattern": "([", "paths": ["."]})
    assert failed
    assert "bad pattern" in text


def test_a_missing_path_names_the_files_with_its_base_name(client, tree):
    (tree / "sub").mkdir()
    (tree / "sub" / "other.py").write_text("def other():\n    return 1\n")
    text, failed = client.call({"names": ["other"], "paths": ["nope/other.py"]})
    assert not failed
    said = "readdef: no such file or directory: nope/other.py; same name: sub/other.py; searched . instead\n"
    assert text == said + block("sub/other.py", "def other():\n    return 1\n", 1, 2)
    text, failed = client.call({"outline": ["nope/other.py"]})
    assert failed
    assert text == "readdef: no such file or directory: nope/other.py; same name: sub/other.py\n"


def test_leading_dash(client, tree):
    # The server refuses values that readdef would read as its own options, without running readdef.
    for arguments in (
        {"names": ["-h"]},
        {"names": ["--near"]},
        {"names": ["-e"]},
        {"locations": ["-x:3"]},
        {"paths": ["--near"]},
        {"calls": ["--callers"]},
    ):
        text, failed = client.call(arguments)
        assert failed, arguments
        assert "option" in text
    # A pattern stands directly after "-e" and is taken as its argument, so a leading dash is safe there:
    # it is searched as a regex, not read as the --near option.
    text, failed = client.call({"pattern": "--near", "paths": ["."]})
    assert not failed
    assert "no hit: --near" in text


def test_max_chars(command, tree):
    # readdef caps its own output at READDEF_MAX_CHARS; the server keeps that limit and passes it through.
    capped = Client(command, tree, env={"READDEF_MAX_CHARS": "300"})
    try:
        text, failed = capped.call({"locations": ["big.py"]})
    finally:
        capped.close()
    assert not failed
    assert len(text) <= 400
    assert "over 300 characters" in text
    assert "read next" in text
    broken = Client(command, tree, env={"READDEF_MAX_CHARS": "abc"})
    try:
        text, failed = broken.call({"names": ["greet"]})
    finally:
        broken.close()
    assert failed
    assert "READDEF_MAX_CHARS" in text


def stub(path, script):
    path.write_text("#!/bin/sh\n%s\n" % script)
    path.chmod(0o755)
    return path


@pytest.mark.parametrize("stay_alive", ["0", "1"])
def test_timeout(command, tree, stay_alive):
    slow = tree.parent / "slow"
    slow.mkdir()
    stub(slow / "rg", "exec sleep 30")
    env = {"PATH": str(slow) + os.pathsep + os.environ["PATH"], "READDEF_TIMEOUT_S": "1"}
    client = Client(command, tree, env={**env, "READDEF_STAY_ALIVE": stay_alive})
    try:
        text, failed = client.call({"names": ["greet"]})
    finally:
        client.close()
    assert failed
    assert "longer than 1 s" in text


@pytest.mark.parametrize("stay_alive", ["0", "1"])
def test_the_core_beside_the_command_runs_not_a_readdef_on_path(command, tree, stay_alive):
    other = tree.parent / "other"
    other.mkdir()
    (other / "rg").symlink_to(shutil.which("rg"))
    stub(other / "readdef", "echo the readdef on PATH")
    client = Client(command, tree, env={"PATH": str(other), "READDEF_STAY_ALIVE": stay_alive})
    try:
        text, failed = client.call({"names": ["greet"], "paths": ["sample.py"]})
    finally:
        client.close()
    assert not failed, text
    assert "def greet(name):" in text


def call_with_pythonpath(command, tree, stay_alive):
    """The result of one call to a server whose environment has the searched folder in PYTHONPATH."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("READDEF_")}
    env["PYTHONPATH"] = "."
    env["READDEF_STAY_ALIVE"] = stay_alive
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call"}
    call["params"] = {"name": "read", "arguments": {"names": ["greet"], "paths": ["sample.py"]}}
    done = subprocess.run(
        [str(command)],
        input=json.dumps(call) + "\n",
        cwd=tree,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert (done.returncode, done.stderr) == (0, "")
    return json.loads(done.stdout)["result"]


@pytest.mark.parametrize("stay_alive", ["0", "1"])
def test_a_module_of_the_searched_folder_does_not_stand_for_one_of_python(command, tree, stay_alive):
    # Modules that the server or readdef import and that a start of Python does not.
    for name in ("json", "subprocess", "selectors", "bisect", "readdef_mcp", "readdef_core"):
        (tree / (name + ".py")).write_text("raise SystemExit('a module of the project was imported')\n")
    result = call_with_pythonpath(command, tree, stay_alive)
    assert (result["isError"], "def greet(name):" in result["content"][0]["text"]) == (False, True), result


@pytest.mark.parametrize("stay_alive", ["0", "1"])
def test_the_started_readdef_does_not_get_pythonpath(command, tree, stay_alive):
    # A start of Python runs sitecustomize before any line of readdef: the server's own start does, its readdef's not.
    (tree / "sitecustomize.py").write_text("with open('starts', 'a') as log:\n    print('start', file=log)\n")
    assert not call_with_pythonpath(command, tree, stay_alive)["isError"]
    assert (tree / "starts").read_text() == "start\n"


def test_agents_prints_the_text_that_the_docs_show(command, tree):
    done = subprocess.run([str(command), "--agents"], cwd=tree, capture_output=True, text=True, check=False, timeout=60)
    assert (done.returncode, done.stderr) == (0, "")
    assert "```markdown\n%s```\n" % done.stdout in (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
    # A file that is about to be edited is read like any other: Read is named for what readdef cannot print well.
    assert "image or PDF" in done.stdout
    assert "edit" not in done.stdout
    assert (
        done.stdout
        != subprocess.run(
            [sys.executable, "-I", str(READDEF), "--agents"], capture_output=True, text=True, check=True, timeout=60
        ).stdout
    )


def test_version_prints_the_text_of_readdef_without_rg_or_a_server(command, tree, tmp_path):
    done = subprocess.run(
        [str(command), "--version"],
        input='{"jsonrpc": "2.0", "id": 1, "method": "ping"}\n',  # a server would answer it
        cwd=tree,
        env={**os.environ, "PATH": str(tmp_path / "nowhere")},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    said = readdef("--version", cwd=tree).stdout
    assert (done.returncode, done.stdout, done.stderr) == (0, said, "")


@pytest.mark.parametrize(
    ("args", "code"), [(["-h"], 0), (["--agents", "a"], 2), (["--version", "a"], 2), (["sample.py"], 2)]
)
def test_other_arguments_print_the_usage(command, tree, args, code):
    done = subprocess.run([str(command), *args], cwd=tree, capture_output=True, text=True, check=False, timeout=60)
    assert (done.returncode, done.stdout.startswith("usage: readdef-mcp"), done.stderr) == (code, True, "")


def serve(command, tree, text, **env):
    """The server given `text` on stdin and then its end: the finished process."""
    environment = {key: value for key, value in os.environ.items() if not key.startswith("READDEF_")}
    return subprocess.run(
        [str(command)],
        input=text,
        cwd=tree,
        env={**environment, **env},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def read_call(ident):
    message = {"jsonrpc": "2.0", "id": ident, "method": "tools/call"}
    message["params"] = {"name": "read", "arguments": {"names": ["greet"], "paths": ["sample.py"]}}
    return message


@pytest.mark.parametrize("ident", [[1], {"a": 1}])
def test_a_cancel_of_no_possible_id_is_ignored(client, ident):
    assert client.proc.stdin
    notification = {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": ident}}
    client.proc.stdin.write(json.dumps(notification) + "\n")
    assert client.request("ping")["result"] == {}


@pytest.mark.parametrize("value", ["inf", "1e12", "nan", "-1"])
def test_an_unusable_timeout_gives_the_default(command, tree, value):
    done = serve(command, tree, json.dumps(read_call(1)) + "\n", READDEF_TIMEOUT_S=value)
    assert (done.returncode, done.stderr) == (0, "")
    assert "def greet(name):" in json.loads(done.stdout)["result"]["content"][0]["text"]


def test_stdin_that_is_no_pipe(command, tree):
    (tree / "requests").write_text(json.dumps(read_call(1)) + "\n")
    for source, replies in ((os.devnull, 0), (str(tree / "requests"), 1)):
        with open(source) as stdin:
            done = subprocess.run(
                [str(command)], stdin=stdin, cwd=tree, capture_output=True, text=True, check=False, timeout=60
            )
        assert (done.returncode, done.stderr, len(done.stdout.splitlines())) == (0, "", replies)


def test_a_last_request_without_a_newline_is_answered(command, tree):
    done = serve(command, tree, json.dumps(read_call(1)))
    assert (done.returncode, done.stderr) == (0, "")
    assert json.loads(done.stdout)["id"] == 1


def test_each_request_of_a_batch_gets_its_own_reply(command, tree):
    notification = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    batch = [{"jsonrpc": "2.0", "id": "a", "method": "ping"}, notification, read_call("b")]
    done = serve(command, tree, json.dumps(batch) + "\n[]\n")
    assert (done.returncode, done.stderr) == (0, "")
    replies = [json.loads(line) for line in done.stdout.splitlines()]
    assert sorted(str(reply["id"]) for reply in replies) == ["None", "a", "b"]
    assert [reply["error"]["code"] for reply in replies if reply["id"] is None] == [-32600]  # the empty batch
    assert all("result" in reply for reply in replies if reply["id"] is not None)


def test_a_request_without_a_method_is_answered_with_its_id(client):
    assert client.proc.stdin and client.proc.stdout
    client.proc.stdin.write('{"jsonrpc": "2.0", "id": 9}\n')
    client.proc.stdin.flush()
    reply = json.loads(client.proc.stdout.readline())
    assert (reply["id"], reply["error"]["code"]) == (9, -32600)


def test_pattern_with_style_names_prints_one_line_per_hit(client):
    text, failed = client.call({"pattern": "hello|CONSTANT", "style": "names", "paths": ["."]})
    assert not failed
    assert "sample.py:3:CONSTANT = 42\n" in text  # a hit in no definition keeps the bare line
    assert 'sample.py:8: greet:     return f"hello {name}"\n' in text  # the function around the hit named


def test_pattern_with_style_signatures_prints_one_line_per_hit_and_no_code(client):
    arguments = {"pattern": "hello", "paths": ["sample.py"]}
    assert client.call({**arguments, "style": "signatures"}) == (
        'sample.py:8: greet:     return f"hello {name}"\n',
        False,
    )
    assert client.call({**arguments, "style": "names"}) == ('sample.py:8: greet:     return f"hello {name}"\n', False)


def test_calls_with_names_in_one_call(client):
    text, failed = client.call({"names": ["greet"], "calls": ["greet"], "paths": ["."]})
    assert not failed
    assert "== sample.py:6-8\n" in text  # the definition of the name
    assert "sample.py:13: greet:         return greet(name)\n" in text  # the call


@pytest.mark.parametrize(
    "arguments",
    [
        {"names": ["my-func"], "paths": ["."]},
        {"names": ["my-func"], "paths": ["lib.sh"]},
        {"names": ["my-func"]},
    ],
    ids=str,
)
def test_names_takes_a_bash_name(client, tree, arguments):
    (tree / "lib.sh").write_text("my-func() {\n    :\n}\n")
    assert client.call(arguments) == ("== lib.sh:1-3\n1:my-func() {\n2:    :\n3:}\n", False)


@pytest.mark.parametrize("value", ["my-func", "lib.sh:2: my-func: x", "lib.sh:1: my-func"])
def test_calls_takes_a_bash_name(client, tree, value):
    (tree / "lib.sh").write_text("run() {\n    my-func\n}\n")
    assert client.call({"calls": [value]}) == ("lib.sh:2: run:     my-func\n", False)


def test_calls_takes_a_dotted_name(client):
    text, failed = client.call({"calls": ["Greeter.greet"], "paths": ["."]})
    assert not failed
    assert text == "sample.py:13: greet:         return greet(name)\n"


CALLERS_PY = """def build():
    return 1


def load():
    return build()


def main():
    load()
"""


def test_calls_with_locations_answers_both(client, tree):
    (tree / "app.py").write_text(CALLERS_PY)
    text, failed = client.call({"locations": ["app.py:1-2", "sample.py:6"], "calls": ["load"]})
    assert not failed, text
    assert "== app.py:1-2\n" in text and "== sample.py:6-8\n" in text
    assert text.index("== sample.py:6-8") < text.index("app.py:10: main:     load()\n")
    # A file alone in `locations` is printed whole; it does not say where the calls are looked for.
    text, failed = client.call({"locations": ["notes.md"], "calls": ["load"]})
    assert not failed, text
    assert "Usage body." in text and "app.py:10: main:     load()\n" in text
    # With names too, all three are answered.
    text, failed = client.call({"names": ["build"], "locations": ["sample.py:6"], "calls": ["load"]})
    assert not failed, text
    assert "return 1" in text and "== sample.py:6-8\n" in text and "app.py:10: main:     load()\n" in text
    # A name that nothing calls is said, beside what is printed.
    text, failed = client.call({"locations": ["sample.py:6"], "calls": ["main"]})
    assert not failed, text
    assert "== sample.py:6-8\n" in text and "readdef: no call found: main" in text


def test_calls_with_locations_looks_for_calls_in_paths(client, tree):
    (tree / "app.py").write_text(CALLERS_PY)
    (tree / "other.py").write_text("def again():\n    load()\n")
    text, failed = client.call({"locations": ["sample.py:6"], "calls": ["load"], "paths": ["other.py"]})
    assert not failed, text
    assert "== sample.py:6-8\n" in text and "other.py:2: again:     load()\n" in text
    assert "app.py:10" not in text
    assert "def again():" not in text  # the path is searched, not printed


def test_calls_with_locations_has_one_output_limit(command, tree):
    (tree / "app.py").write_text(CALLERS_PY)
    (tree / "many.py").write_text("def many():\n" + "    load()\n" * 200)
    capped = Client(command, tree, env={"READDEF_MAX_CHARS": "600"})
    try:
        text, failed = capped.call({"locations": ["big.py:1-60"], "calls": ["load"]})
    finally:
        capped.close()
    assert not failed, text
    assert "def f000():" in text and len(text) < 1200, text


def test_calls_takes_the_name_of_a_result_line(client, tree):
    (tree / "app.py").write_text(CALLERS_PY)
    listed, failed = client.call({"calls": ["build"]})
    assert not failed and listed == "app.py:6: load:     return build()\n"
    # The line given back asks for the calls of the function it names, around the call: one level up.
    up = client.call({"calls": [listed.rstrip("\n")]})
    assert up == ("app.py:10: main:     load()\n", False)
    assert client.call({"calls": ["HEAD:src/app.py:6: load: ..."]}) == up
    with_location = client.call({"calls": [listed.rstrip("\n")], "locations": ["app.py:1-2"]})
    assert not with_location[1] and up[0] in with_location[0] and "== app.py:1-2\n" in with_location[0]


@pytest.mark.parametrize(
    "value",
    [
        "/q/repo/app.py:1: build",
        "/q/repo/app.py:1:build",
        "/q/repo/app.py:load: build",
        "/q/repo/app.py:1-200: build",
        "HEAD:src/app.py:6: Loader.build",
    ],
)
def test_calls_takes_the_name_after_its_place(client, tree, value):
    (tree / "app.py").write_text(CALLERS_PY)
    # The path of the value does not narrow the search: it is of no file here, and the calls are found.
    assert client.call({"calls": [value]}) == ("app.py:6: load:     return build()\n", False)


def test_calls_with_pattern_runs_both(client, tree):
    (tree / "app.py").write_text(CALLERS_PY)
    plain, failed = client.call({"pattern": "def main"})
    calls, also_failed = client.call({"calls": ["build"]})
    assert not failed and not also_failed
    both, failed = client.call({"pattern": "def main", "calls": ["build"]})
    assert not failed and plain.strip() in both and calls in both
    assert both.index(plain.strip()) < both.index(calls)
    assert client.call({"pattern": "def main", "calls": []}) == (plain, False)


@pytest.mark.parametrize("asked", [{"names": ["build"]}, {"locations": ["app.py:1-2"]}, {"pattern": "return 1"}])
def test_calls_does_not_print_a_candidate_again(client, tree, asked):
    (tree / "app.py").write_text(CALLERS_PY)
    text, failed = client.call({**asked, "calls": ["buil"], "paths": ["app.py"]})
    assert not failed and "near: build " in text and text.count("return 1") == 1, text


def test_a_path_in_calls_is_taken_as_one_of_paths(client, tree):
    (tree / "app.py").write_text(CALLERS_PY)
    (tree / "other").mkdir()
    (tree / "other" / "more.py").write_text("def again():\n    return build()\n")
    narrowed = client.call({"calls": ["build"], "paths": ["other"]})
    assert not narrowed[1] and narrowed[0].startswith("other/more.py:2: again:     return build()\n")
    assert "such as app.py (not printed)" in narrowed[0]
    assert client.call({"calls": ["build", "./other"]}) == narrowed
    assert client.call({"calls": ["build", "other/more.py"]}) == narrowed
    said, failed = client.call({"calls": ["other/more.py"]})
    assert failed and "calls takes names" in said


SWITCH_PY = (
    "def finish():\n    pass\n\n\ndef run():\n    pass\n\n\ndef cancel():\n    pass\n\n\n"
    "def go():\n    finish()\n    run()\n    cancel()\n"
)


@pytest.fixture
def switch(tmp_path):
    """A file outside the folder of the server."""
    return str(write(tmp_path / "elsewhere", {"switch.py": SWITCH_PY}) / "switch.py")


def in_the_way(folder, kind, name):
    """A file or a folder named `name` in `folder`, holding what no answer about another folder may show."""
    if kind == "file":
        (folder / name).write_text("echo decoy\n")
    else:
        write(folder / name, {"inside.py": "def decoy():\n    pass\n"})


@pytest.mark.parametrize("kind", ["file", "folder"])
def test_a_bare_name_stays_a_name_whatever_the_server_folder_holds(client, tree, switch, kind):
    every = ["finish", "run", "cancel"]
    asked = [
        {"names": ["run"]},
        {"names": every},
        {"names": ["run", "finish"]},
        {"names": every, "style": "signatures"},
        {"calls": ["run"]},
        {"calls": every},
        {"calls": every, "locations": [f"{switch}:1-2"]},
        {"calls": every, "pattern": "pass"},
        {"names": every, "calls": every},
    ]
    asked = [{**arguments, "paths": [switch]} for arguments in asked]
    before = [client.call(arguments) for arguments in asked]
    assert all("run" in text and not failed for text, failed in before), before
    in_the_way(tree, kind, "run")
    for arguments, plain in zip(asked, before, strict=True):
        assert client.call(arguments) == plain, arguments


@pytest.mark.parametrize("kind", ["file", "folder"])
def test_a_bare_name_that_is_not_found_gets_the_not_found_line(client, tree, switch, kind):
    in_the_way(tree, kind, "gone")
    for names in (["gone"], ["finish", "gone"]):
        arguments = {"names": names, "paths": [switch]}
        text = client.call(arguments)[0]
        assert "readdef: not found: gone" in text and "decoy" not in text, (arguments, text)
    text = client.call({"calls": ["finish", "gone"], "paths": [switch]})[0]
    assert "readdef: no call found: gone" in text and "no such file" not in text and "decoy" not in text, text


def told(name):
    return f"readdef: {name} is read as a name here; for the file or folder, give ./{name} in a call of its own\n"


@pytest.mark.parametrize("name", ["Makefile", "data.csv", "src"])
def test_an_unparsed_file_or_folder_that_is_the_whole_call_is_printed(client, tree, name):
    source = "one,two\n"
    if name == "src":
        write(tree / name, {"a.txt": source})
    else:
        (tree / name).write_text(source)
    for arguments in ({"names": [name]}, {"names": name, "style": "signatures"}):
        text, failed = client.call(arguments)
        assert "1:one,two\n" in text and not failed, (arguments, text)


@pytest.mark.parametrize("name", ["Makefile", "data.csv", "src"])
def test_beside_other_values_a_word_is_only_a_name(client, tree, switch, name):
    source = "one,two\n"
    if name == "src":
        write(tree / name, {"a.txt": source})
    else:
        (tree / name).write_text(source)
    for arguments in (
        {"names": ["main", name]},
        {"names": [name], "paths": [switch]},
        {"names": [name], "locations": ["sample.py:1"]},
        {"names": [name], "pattern": "return"},
    ):
        text = client.call(arguments)[0]
        assert f"readdef: not found: {name}" in text and told(name) in text and "one,two" not in text, (arguments, text)


@pytest.mark.parametrize(
    ("name", "heading"),
    [("1.0", "## 1.0"), ("my folder", "# My folder setup"), ("solo", "# Solo mode")],
    ids=["release", "start of a heading", "start of a heading by one word"],
)
def test_a_value_that_is_found_gets_no_line_about_the_folder_called_so(client, tree, name, heading):
    (tree / "log.md").write_text(f"{heading}\n\nfixed\n")
    (tree / name).mkdir()
    text, failed = client.call({"names": [name], "paths": ["log.md"]})
    assert not failed and "fixed" in text and "is read as a name here" not in text, text


def test_a_pattern_spelled_as_a_style_flag_goes_with_style_code(client, tree):
    (tree / "flags.py").write_text('def flags():\n    return "--names"\n')
    text, failed = client.call({"pattern": "--names", "style": "code", "paths": ["flags.py"]})
    assert not failed and 'return "--names"' in text, text


def test_a_file_beside_names_that_cannot_be_looked_up_in_is_said(client, tree):
    (tree / "Makefile").write_text("all:\n")
    for arguments in ({"names": ["main"], "locations": ["Makefile"]}, {"names": ["main", "./Makefile"]}):
        text = client.call(arguments)[0]
        assert "Makefile (file type not covered)\n" in text and "all:" not in text, (arguments, text)


def test_digits_after_a_file_in_names_are_no_line_range(client, tree, switch):
    (tree / "Makefile").write_text("all:\n\techo make\n")
    assert "echo make" not in client.call({"names": ["Makefile", "1", "2"], "paths": [switch]})[0]


def test_a_dashed_or_dotted_name_stays_a_name(client, tree, tmp_path):
    other = write(
        tmp_path / "elsewhere",
        {
            "tools.sh": "my-func() {\n  :\n}\n\nmain() {\n  my-func\n}\n",
            "more.py": "class Greeter:\n    def greet(self):\n        self.greet()\n",
        },
    )
    asked = [
        {"names": ["my-func"]},
        {"names": ["main", "my-func"]},
        {"names": ["Greeter.greet"]},
        {"names": ["main", "Greeter.greet"]},
        {"calls": ["my-func"]},
        {"calls": ["main", "my-func"]},
        {"calls": ["main", "Greeter.greet"]},
    ]
    asked = [{**arguments, "paths": [str(other)]} for arguments in asked]
    before = [client.call(arguments) for arguments in asked]
    assert all("== " in text or "tools.sh:6: main:" in text or "more.py:3: greet:" in text for text, _ in before), (
        before
    )
    (tree / "my-func").mkdir()
    (tree / "Greeter.greet").write_text("echo decoy\n")
    for arguments, plain in zip(asked, before, strict=True):
        assert client.call(arguments) == plain, arguments


def test_a_pattern_and_a_release_are_not_files_of_the_server_folder(client, tree, tmp_path):
    other = write(
        tmp_path / "elsewhere",
        {"tools.sh": "run-all() {\n  :\n}\n", "CHANGELOG.md": "# Changes\n\n## [Unreleased]\n\n- new\n"},
    )
    asked = [
        {"names": ["run-*"]},
        {"names": ["run-all", "[Unreleased]"]},
        {"names": ["1.2.3"]},
    ]
    asked = [{**arguments, "paths": [str(other)]} for arguments in asked]
    before = [client.call(arguments) for arguments in asked]
    for name in ("run-1", "U"):
        (tree / name).write_text("echo decoy\n")
    for arguments, plain in zip(asked, before, strict=True):
        assert client.call(arguments) == plain, arguments


def test_a_value_spelled_as_a_path_is_still_one(client, tree, switch):
    write(tree / "run", {"inside.py": "def finish():\n    return 1\n"})
    inside = block("run/inside.py", "def finish():\n    return 1\n", 1, 2)
    assert client.call({"names": ["finish", "./run"]}) == (inside, False)
    assert client.call({"calls": ["finish", "./run"]})[0].startswith("readdef: no call found: finish")
    for place in ("sample.py:3", "sample.py:CONSTANT"):
        text, failed = client.call({"names": ["finish", place], "paths": [switch]})
        assert not failed and "== sample.py:3-3" in text and "switch.py:1-2" in text, (place, text)
    assert client.call({"names": ["notes.md"]}) == (block("notes.md", NOTES_MD, 1, 12), False)


def test_the_tool_description_and_agents_text_name_patterns(client, command, tree):
    reply = client.request("tools/list")
    names = reply["result"]["tools"][0]["inputSchema"]["properties"]["names"]["description"]
    assert "*Backchannel" in names and "test_*" in names
    done = subprocess.run([str(command), "--agents"], cwd=tree, capture_output=True, text=True, check=False, timeout=60)
    assert "*Backchannel" in done.stdout and "test_*" in done.stdout


def test_a_file_at_a_revision_in_every_argument(client, tree):
    for command in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "x"]):
        identity = ["-c", "user.name=test", "-c", "user.email=test@example.com"]
        subprocess.run(["git", *identity, *command], cwd=tree, check=True, capture_output=True)
    at = "HEAD:sample.py"
    for arguments in (
        {"names": ["greet"], "outline": [at]},
        {"locations": [f"{at}:7"], "outline": [at]},
        {"names": ["greet"], "paths": [at]},
        {"outline": [at]},
    ):
        text, failed = client.call(arguments)
        assert not failed, (arguments, text)
        assert f"== {at}" in text, (arguments, text)
        assert "no such file" not in text and "readdef-rev-" not in text, (arguments, text)


def test_a_name_with_a_file_is_looked_up_in_that_file(client, tree):
    (tree / "other.py").write_text("def greet(who):\n    return who\n")
    text, failed = client.call({"names": ["sample.py:greet"]})
    assert not failed and "== sample.py:" in text and "other.py" not in text


def test_style_code_leaves_comment_lines_out_of_the_source(client, tree):
    (tree / "c.py").write_text("def g():\n    # why\n    f(1)\n")
    for arguments in ({"names": ["g"]}, {"locations": ["c.py:3"]}, {"pattern": "why", "paths": ["c.py"]}):
        text, failed = client.call({**arguments, "style": "code"})
        assert not failed and "3:    f(1)" in text and "# why" not in text, text
    text, failed = client.call({"names": ["g"], "outline": ["c.py"], "style": "code"})
    assert not failed and "# why" not in text and "--- outline ---\n== c.py\n1-3 def g():" in text, text
    text, failed = client.call({"outline": ["c.py"], "style": "code"})
    assert failed and "outline prints none" in text


IGNORED = "readdef: paths ignored: with no name to look up there; give a file to print in locations\n"


@pytest.mark.parametrize(
    "name",
    [
        "my dir/gone.py:greet",
        "my dir/*.py:greet",
        "my dir/gone.py:12",
        "my dir/gone:1-3",
        "my dir/gone.py:Greeter::greet",
        # The file is there and has no suffix readdef knows.
        "my dir/script:greet",
        # No space: a file, whether or not it is there.
        "gone:greet",
        # Spaces after the colon, but none in the FILE.
        "gone.py:greet, other",
        # Read as a path: nothing is looked up.
        "my dir/gone.py: greet",
        "my dir/*.py: greet",
        "my dir/Makefile:greet",
        "my dir/A.PY:greet",
    ],
)
def test_a_name_with_its_own_file_is_not_looked_up_in_paths(client, tree, name):
    (tree / "other.py").write_text("def unrelated():\n    pass\n")
    (tree / "my dir").mkdir()
    (tree / "my dir" / "script").write_text("text\n")
    text = client.call({"names": [name], "paths": ["other.py"]})[0]
    # A FILE that is not there has its own message: no note about `paths` comes before it.
    assert text.startswith(IGNORED) == ("script" in name) and "unrelated" not in text, text


@pytest.mark.parametrize(
    "name",
    [
        "Step 1: Install",
        "Part two: the rest.py",
        # A space only after the colon: a heading, also behind what ends as a file does.
        "config.py: options",
        "package.json: scripts",
        "README.md: layout",
        "docs/a.py: greet",
        # A space in the FILE and after the colon.
        "Read config.py: options",
        "Use a.py:greet, other",
        # Read as FILE:LINE or FILE:NAME of a file that is not there: the Markdown file is printed whole.
        "Chapter 3:16",
        "At 10:30",
        "Use a.py:greet",
    ],
)
def test_a_text_with_a_colon_and_spaces_is_looked_up_in_paths(client, tree, name):
    (tree / "doc.md").write_text(f"# {name}\n\nbody of it\n")
    text, failed = client.call({"names": [f"# {name}"], "paths": ["doc.md"]})
    assert not failed and "body of it" in text and "paths ignored" not in text, text
    text, failed = client.call({"names": [name], "paths": ["doc.md"]})
    assert not failed and "body of it" in text and "paths ignored" not in text, text


@pytest.mark.parametrize("name", ["Chapter 3:16", "At 10:30", "gone file.py:2", "gone file.py:greet", "Use a.py:greet"])
@pytest.mark.parametrize("path", ["docs", "other.py"])
def test_paths_without_markdown_are_left_out_beside_a_text_with_a_colon(client, tree, name, path):
    (tree / "other.py").write_text("def unrelated():\n    pass\n")
    (tree / "docs").mkdir()
    (tree / "docs" / "a.py").write_text("def unrelated():\n    pass\n")
    text = client.call({"names": [name], "paths": [path]})[0]
    assert text.startswith(IGNORED) and "unrelated" not in text, text


def test_paths_left_out_beside_an_outline_are_said(client, tree):
    (tree / "other.py").write_text("def unrelated():\n    pass\n")
    arguments = {"names": ["sample.py:greet"], "outline": ["sample.py"]}
    plain = client.call(arguments)[0]
    assert client.call({**arguments, "paths": ["other.py"]}) == (IGNORED + plain, False)
    for paths in (["sample.py"], ["."]):
        assert client.call({**arguments, "paths": paths}) == (plain, False), paths


@pytest.mark.parametrize(
    "variable", ["READDEF_NOTE", "READDEF_OUTLINE", "READDEF_CALLS", "READDEF_PLACED", "READDEF_NAMED"]
)
@pytest.mark.parametrize("stay_alive", ["0", "1"])
def test_variables_of_the_server_are_not_passed_on_to_readdef(command, tree, variable, stay_alive):
    client = Client(command, tree, {variable: '["sample.py"]', "READDEF_STAY_ALIVE": stay_alive})
    try:
        text, failed = client.call({"names": ["CONSTANT"]})
    finally:
        client.close()
    assert not failed and text == block("sample.py", SAMPLE_PY, 3, 3), text


def test_a_style_in_quotes_is_that_style(client):
    plain = client.call({"outline": ["sample.py"], "style": "names"})
    assert client.call({"outline": ["sample.py"], "style": '"names"'}) == plain
    text, failed = client.call({"outline": ["sample.py"], "style": "'wide'"})
    assert failed and "style must be" in text


@pytest.mark.parametrize("field", ["head_limit", "limit", "max_results"])
def test_a_limit_of_another_tool_is_ignored_and_said(client, field):
    plain = client.call({"names": ["greet"]})[0]
    assert client.call({"names": ["greet"], field: 1}) == (
        f"readdef: ignored unknown argument: {field}\n" + plain,
        False,
    )
    assert client.call({field: 1}) == (f"unknown argument: {field}", True)
    assert client.call({"paths": ["."], field: 1})[1]


def test_a_misspelled_paths_is_refused(client):
    assert client.call({"names": ["greet"], "path": ["sub"]}) == ("unknown argument: path", True)


def test_names_with_pattern_gives_both_answers(client):
    names = client.call({"names": ["greet"], "paths": ["sample.py"]})[0]
    hits = client.call({"pattern": "CONSTANT", "style": "names", "paths": ["sample.py"]})[0]
    both = client.call({"names": ["greet"], "pattern": "CONSTANT", "style": "names", "paths": ["sample.py"]})
    assert both == (names + "--- pattern ---\n" + hits, False)


def test_names_with_pattern_stays_within_the_output_limit(command, tree):
    (tree / "big.py").write_text("def big():\n" + "    x = 1\n" * 200)
    client = Client(command, tree, {"READDEF_MAX_CHARS": "1500"})
    try:
        text, failed = client.call({"names": ["big"], "pattern": "x = 1", "style": "names", "paths": ["big.py"]})
    finally:
        client.close()
    assert not failed and len(text) <= 1500 and "over 1500 characters" in text, (len(text), text)


def test_outline_goes_with_pattern_and_with_calls(client):
    outline = client.call({"outline": ["sample.py"]})[0]
    for other in ({"pattern": "hello"}, {"calls": ["greet"]}):
        alone = client.call({**other, "paths": ["sample.py"]})[0]
        both = client.call({**other, "outline": ["sample.py"], "paths": ["sample.py"]})
        assert both[1] is False and both[0].startswith(alone + "--- outline ---\n"), both
    # A pattern with no place of its own is searched in the outlined files.
    text = client.call({"outline": ["sample.py"], "pattern": "Setup|hello"})[0]
    assert "## Setup" not in text and text.endswith("--- outline ---\n" + outline), text


def test_lines_from_one_to_zero_are_the_whole_file(client):
    assert client.call({"locations": ["sample.py:1-0"]}) == client.call({"locations": ["sample.py"]})


def test_a_lone_regex_location_is_that_pattern_in_that_file(client):
    searched = client.call({"pattern": "hello", "paths": ["sample.py"]})
    assert client.call({"locations": ["sample.py:/hello/"]}) == searched
    text, failed = client.call({"locations": ["sample.py:/hello/"], "paths": ["notes.md"]})
    assert failed and "def greet" not in text, text


def test_a_release_written_after_its_changelog_is_that_release(client, tree):
    (tree / "CHANGELOG.md").write_text("# Changelog\n\n## 0.65.0\n\n- thing\n\n## 0.64.0\n\n- old\n")
    release = client.call({"names": ["0.65.0"], "paths": ["CHANGELOG.md"]})
    assert "- thing" in release[0] and "- old" not in release[0]
    assert client.call({"names": ["CHANGELOG.md:0.65.0"]}) == release


def test_a_bare_file_name_is_the_file_of_that_name_in_paths(client, tree):
    (tree / "deep").mkdir()
    (tree / "deep" / "low.py").write_text("def low():\n    pass\n")
    plain = client.call({"names": ["deep/low.py:low"]})
    assert client.call({"names": ["low.py:low"], "paths": ["deep/low.py"]}) == plain
    assert client.call({"locations": ["low.py:1-2"], "paths": ["deep/low.py"]})[0].startswith("== deep/low.py:1-2\n")


def test_signatures_of_names_list_a_class_and_its_methods_with_their_lines(client):
    text = client.call({"names": ["Greeter"], "style": "signatures"})
    assert text == ("== sample.py\n11-13 class Greeter:\n12-13   def greet(self, name):\n", False)
    assert client.call({"names": ["Greeter.greet"], "style": '"signatures"'}) == (
        "== sample.py\n12-13 def greet(self, name):\n",
        False,
    )
    assert client.call({"names": ["sample.py:Greeter"], "style": "signatures"}) == text


def test_signatures_print_what_has_none_and_what_locations_ask_as_without_the_style(client):
    for arguments in ({"names": ["CONSTANT", "Setup"]}, {"locations": ["sample.py:6-8"]}):
        plain = client.call(arguments)
        assert not plain[1] and client.call({**arguments, "style": "signatures"}) == plain, arguments
    text = client.call({"names": ["Greeter"], "locations": ["sample.py:6"], "style": "signatures"})[0]
    assert '8:    return f"hello {name}"\n' in text and "13:" not in text, text


@pytest.mark.parametrize(
    "case",
    [
        ("a.ts", "/** A. */\nexport class Shape {\n  area(n: number): number {\n    return n;\n  }\n}\n", "Shape",
         "2-6 export class Shape {\n3-5   area(n: number): number {\n"),
        ("a.rs", "/// A.\n#[derive(Debug)]\npub struct Point {\n    x: i32,\n}\n", "Point",
         "2-5 pub struct Point {\n"),
    ],
)  # fmt: skip
def test_signatures_of_names_in_other_languages(client, tree, case):
    file, source, name, listing = case
    (tree / file).write_text(source)
    assert client.call({"names": [name], "paths": [file], "style": "signatures"}) == (f"== {file}\n{listing}", False)


def test_a_constant_that_ends_in_a_function_keeps_its_source(client, tree):
    (tree / "a.js").write_text("const handlers = [\n  function first() {\n    return 1;\n  }];\n")
    text = client.call({"names": ["handlers"], "paths": ["a.js"], "style": "signatures"})[0]
    assert "1:const handlers = [\n" in text, text


def test_signatures_of_a_class_too_long_to_list_are_cut_and_say_where_to_read_on(command, tree):
    methods = "".join(f"    def method_{n}(self, value):\n        return value\n" for n in range(100))
    (tree / "huge.py").write_text("class Huge:\n" + methods)
    client = Client(command, tree, {"READDEF_MAX_CHARS": "1000"})
    try:
        text, failed = client.call({"names": ["Huge"], "style": "signatures", "paths": ["huge.py"]})
    finally:
        client.close()
    assert not failed and len(text) <= 1000, (len(text), text)
    last = int(text.splitlines()[-2].split("-")[0])
    assert f"the list of definitions is cut; not printed, read next: huge.py:{last + 2}-201\n" in text, text


def test_names_with_pattern_does_not_print_a_definition_twice(client):
    text, failed = client.call({"names": ["greet"], "pattern": "hello", "style": "names", "paths": ["sample.py"]})
    assert not failed and text.count("6:def greet(name):\n") == 1, text
    assert text.endswith('--- pattern ---\nsample.py:8: greet:     return f"hello {name}"\n'), text


@pytest.mark.parametrize("typed", ["load(a)", "load(str, int)", "load(a", "Loader.save(self, to)"])
def test_a_name_with_its_parameters_is_that_name_in_paths(client, tree, typed):
    (tree / "one.py").write_text(
        "def load(a, b):\n    pass\n\n\nclass Loader:\n    def save(self, to):\n        pass\n"
    )
    name = typed.partition("(")[0]
    plain = client.call({"names": [name], "paths": ["one.py"]})
    assert plain[0].startswith("== one.py:"), plain
    assert client.call({"names": [typed], "paths": ["one.py"]}) == plain


def test_parameters_of_a_name_with_several_definitions_are_said_to_be_dropped(client, tree):
    (tree / "two.py").write_text("def load(a):\n    pass\n\n\ndef load(a, b):\n    pass\n")
    plain = client.call({"names": ["load"], "paths": ["two.py"]})[0]
    for typed in ("load(a)", "load(a, b)"):
        said = f"readdef: {typed}: read as the name load, which has 2 definitions\n"
        assert client.call({"names": [typed], "paths": ["two.py"]}) == (said + plain, False)
        assert client.call({"names": ["load", typed], "paths": ["two.py"]}) == (said + plain, False)


def test_a_heading_spelled_with_parentheses_stays_that_heading(client, tree):
    (tree / "api.md").write_text("# API\n\n## load(a, b)\n\nLoads.\n\n## load(a)\n\nLess.\n")
    (tree / "two.py").write_text("def load(a, b):\n    pass\n")
    text = client.call({"names": ["load(a, b)"], "paths": ["."]})[0]
    assert "Loads." in text and "def load" not in text, text


def test_a_line_or_range_in_names_is_read_as_a_location(client):
    for place in ("sample.py:7", "sample.py:6-8"):
        assert client.call({"names": [place]}) == client.call({"locations": [place]})
        assert client.call({"names": [place], "paths": ["sample.py"]}) == client.call({"locations": [place]})


def test_a_server_without_a_core_beside_it_says_so(tree, tmp_path):
    lone = tmp_path / "lone"
    lone.mkdir()
    for name in ("readdef_mcp.py", "readdef_start.py", "readdef_text.py"):
        shutil.copy(ROOT / "src" / name, lone)
    (lone / "readdef_core.py").write_text("raise ImportError('no core here')\n")
    command = lone / "readdef-mcp"
    command.write_text(
        "#!%s\nimport sys\nsys.path.insert(0, %r)\nfrom readdef_start import mcp\nsys.exit(mcp())\n"
        % (sys.executable, str(lone))
    )
    command.chmod(0o755)
    done = subprocess.run([str(command), "--version"], capture_output=True, text=True, check=False, timeout=60)
    said = "readdef-mcp: cannot read the version (no core here)\n"
    assert (done.returncode, done.stdout, done.stderr) == (2, "", said)
    client = Client(command, tree)
    try:
        assert client.request("initialize", {})["result"]["serverInfo"]["version"] == "unknown"
        text, failed = client.call({"names": ["greet"], "paths": ["sample.py"]})
        assert failed and "no core here" in text, text
    finally:
        client.close()


@pytest.mark.parametrize(
    "arguments",
    [{"names": ["P49"], "paths": ["plan.md"]}, {"names": ["plan.md:P49"]}],
    ids=["paths", "of-file"],
)
def test_a_name_is_taken_as_the_start_of_a_heading(client, tree, arguments):
    (tree / "plan.md").write_text("### P49 — First thing\ntext\n", encoding="utf-8")
    text, is_error = client.call(arguments)
    assert not is_error
    assert text.startswith(
        "== plan.md:1-2 (P49: taken as the start of ### P49 — First thing)\n1:### P49 — First thing\n"
    )


def test_a_pattern_with_locations_and_paths_reads_and_searches_in_one_call(client):
    read = client.call({"locations": ["sample.py:6"]})[0]
    text, is_error = client.call({"pattern": "body line", "locations": ["sample.py:6"], "paths": ["notes.md"]})
    assert not is_error
    assert text.startswith(read + "--- pattern ---\n== notes.md:5-8\n5:## Setup\n")
    # Without paths the locations are where the pattern looks, and are not printed.
    text = client.call({"pattern": "body line", "locations": ["notes.md", "sample.py:6"]})[0]
    assert "return f" not in text and "== notes.md:5-8\n" in text


@pytest.mark.parametrize("asked", [{"locations": ["sample.py:6"]}, {"names": ["greet"]}], ids=["locations", "names"])
def test_a_block_that_is_printed_above_is_not_printed_again_for_a_pattern_hit(client, asked):
    text = client.call(asked | {"pattern": "hello", "paths": ["sample.py"]})[0]
    assert text.count("def greet(name):") == 1
    assert 'sample.py:8:    return f"hello {name}"\n' in text.partition("--- pattern ---\n")[2]


@pytest.mark.parametrize(
    ("extra", "has", "lacks"),
    [
        ({"calls": ["greet"]}, "sample.py:13: greet:         return greet(name)", "--- outline ---"),
        ({"outline": ["big.py"]}, "--- outline ---\n== big.py\n", "return 1\n"),
        ({"style": "names"}, "--- pattern ---\nnotes.md:7:Setup body line one.\n", "== notes.md:5-8"),
        ({"style": "code"}, "--- pattern ---\n== notes.md:5-8\n", "Greet someone."),
    ],
    ids=["calls", "outline", "names", "code"],
)
def test_reading_and_searching_goes_with_calls_outline_and_style(client, extra, has, lacks):
    arguments = {"pattern": "body line one", "locations": ["sample.py:6"], "paths": ["notes.md", "sample.py"]}
    text, is_error = client.call(arguments | extra)
    assert not is_error
    assert text.startswith("== sample.py:6-8\n6:def greet(name):\n")
    assert has in text and lacks not in text


def test_the_lines_around_a_line_stand_before_the_outline(client, tree):
    (tree / "long.py").write_text("def long():\n" + "    pass\n" * 399)
    text, failed = client.call({"locations": ["long.py:200"], "outline": ["sample.py"]})
    assert not failed
    assert 0 <= text.find("200:    pass") < text.find("--- outline ---"), text


@pytest.mark.parametrize(
    "arguments",
    [
        {"names": ["check"], "locations": ["src/app.py:5-6"]},
        {"names": ["check", "src/app.py:other"]},
        {"names": ["check", "lint"]},
        {"names": ["check", "lint"], "pattern": "return"},
        {"names": ["check"], "paths": ["src", "check"]},
        {"names": ["check"], "paths": [".", "Makefile"]},
    ],
    ids=["location", "file-name", "two", "pattern", "path", "tree"],
)
def test_a_definition_wins_from_a_file_of_the_same_name(client, tree, arguments):
    write(tree, {"src/app.py": "def check():\n    return 1\n\n\ndef lint():\n    return 2\n"})
    write(tree, {"check": "check file\n", "lint": "lint file\n", "Makefile": "make file\n"})
    text, is_error = client.call(arguments)
    assert not is_error and "def check()" in text, text
    assert "check file" not in text and "lint file" not in text and "make file" not in text, text


def test_a_release_shaped_word_that_is_not_found_says_how_to_get_the_folder(client, tree, switch):
    in_the_way(tree, "folder", "2.0")
    text = client.call({"names": ["finish", "2.0"], "paths": [switch]})[0]
    assert "readdef: not found: 2.0\n" in text and told("2.0") in text and "decoy" not in text, text


def test_a_name_found_as_a_heading_gets_no_line_about_the_folder(client, tree):
    write(tree / "docs", {"guide.md": "# docs\n\nhow to\n"})
    text = client.call({"names": ["docs"], "paths": ["docs/guide.md"]})[0]
    assert "how to" in text and "read as a name" not in text, text


def test_a_name_that_is_defined_elsewhere_says_how_to_get_the_folder(client, tree, switch, tmp_path):
    other = write(tmp_path / "elsewhere", {"more/defs.py": "def greet():\n    pass\n"})
    git(other, "init", "-q")
    in_the_way(tree, "folder", "greet")
    text = client.call({"names": ["greet", "finish"], "paths": [switch]})[0]
    assert "readdef: not found: greet; " in text and told("greet") in text and "decoy" not in text, text


def test_style_code_with_several_names_keeps_the_line_about_the_folder(client, tree, switch):
    in_the_way(tree, "folder", "docs")
    text = client.call({"names": ["finish", "docs"], "paths": [switch], "style": "code"})[0]
    assert "def finish" in text and "readdef: not found: docs" in text and told("docs") in text, text
    assert "decoy" not in text, text


@pytest.mark.parametrize("pattern", ["--call-lines", "--callers"])
def test_a_pattern_spelled_as_a_flag_leaves_the_paths_as_they_are(client, tree, pattern):
    write(tree, {"app_main.py": f"def main():\n    return '{pattern}'\n\n\nmain()\n"})
    text, failed = client.call({"pattern": pattern, "calls": ["main"], "paths": ["app*"]})
    assert not failed and "no file matches" not in text and "app_main.py:5" in text, text


@pytest.mark.parametrize("name", ["docs (old)", "a; b"])
def test_a_name_with_punctuation_that_is_not_found_says_how_to_get_the_folder(client, tree, switch, name):
    in_the_way(tree, "folder", name)
    text = client.call({"names": ["finish", name], "paths": [switch]})[0]
    assert f"readdef: not found: {name}\n" in text and told(name) in text and "decoy" not in text, text


def test_a_name_that_is_found_gets_no_line_for_a_longer_one_that_is_not(client, tree, switch):
    in_the_way(tree, "folder", "run")
    text = client.call({"names": ["run", "run (deprecated)"], "paths": [switch]})[0]
    assert "def run" in text and "readdef: not found: run (deprecated)\n" in text, text
    assert "read as a name" not in text, text


@pytest.mark.parametrize(("value", "name"), [("one,v1", "v1"), ("one build", "build")])
def test_each_name_of_a_list_in_one_value_says_how_to_get_the_folder(client, tree, switch, value, name):
    in_the_way(tree, "folder", name)
    text = client.call({"names": [value, "finish"], "paths": [switch]})[0]
    assert f"readdef: not found: {name}\n" in text and told(name) in text, text


def test_a_heading_with_a_space_says_how_to_get_the_folder(client, tree):
    in_the_way(tree, "folder", "my folder")
    write(tree, {"CHANGELOG.md": "# Changes\n\n## 1.0\n\n- first\n"})
    text = client.call({"names": ["my folder", "1.0"], "paths": ["CHANGELOG.md"]})[0]
    assert told("my folder") in text and "decoy" not in text, text


def test_the_pattern_e_keeps_style_code(client, tree):
    write(tree, {"flags.py": 'def flag():\n    # gone with code\n    return "-e"\n'})
    text, failed = client.call({"pattern": "-e", "style": "code", "paths": ["flags.py"]})
    assert not failed and 'return "-e"' in text and "gone with code" not in text, text


def test_a_name_missing_in_its_class_says_how_to_get_the_folder(client, tree, switch):
    in_the_way(tree, "folder", "Nope.finish")
    text = client.call({"names": ["Nope.finish", "run"], "paths": [switch]})[0]
    assert "readdef: not found: Nope.finish" in text and told("Nope.finish") in text, text


def test_a_dotted_heading_that_is_found_gets_no_line_about_the_folder(client, tree, switch):
    in_the_way(tree, "folder", "Nope.finish")
    write(tree, {"dotted.md": "## Nope.finish\n\nhow\n"})
    text = client.call({"names": ["Nope.finish", "run"], "paths": [switch, "dotted.md"]})[0]
    assert "how" in text and "read as a name" not in text, text


def test_a_name_that_starts_several_headings_says_how_to_get_the_folder(client, tree):
    in_the_way(tree, "folder", "setup")
    write(tree, {"starts.md": "## setup one\n\na\n\n## setup two\n\nb\n"})
    text = client.call({"names": ["setup", "other"], "paths": ["starts.md"]})[0]
    assert "2 headings start so" in text and told("setup") in text, text
