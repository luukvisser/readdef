"""Plug-ins, the languages that the files of READDEF_LANGUAGES describe. These need no compiled grammar: they use Lua,
which ast-grep has and readdef does not read. tests/test_gdscript.py covers a grammar library."""

import os
import re
import stat

import pytest
from helpers import ROOT, Client, answer, block, core, install, needs_scripts, walking_rg

LUA = """\
format = 1
name = "lua"
suffixes = ["lua"]
function_word = "function"

[definitions]
by_name = ["function_declaration"]

[calls]
[[calls.extra]]
kind = "function_call"
has = { field = "name", matches = "nm" }

[header]
words = '\\b(?:local\\s+)?function\\b'
cut_at = { ")" = true }

[comments]
line_comment = "--"
indent_rule = true
"""
SOURCE = """\
-- Goes.
local function go(a)
  return a
end

function stay()
  go(1)
end
"""


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A folder with SOURCE as a.lua, and beside it the plug-in that reads it."""
    (tmp_path / "plugins").mkdir()
    (tmp_path / "plugins" / "lua.toml").write_text(LUA)
    (tmp_path / "project").mkdir()
    (tmp_path / "project" / "a.lua").write_text(SOURCE)
    monkeypatch.setenv("READDEF_LANGUAGES", str(tmp_path / "plugins" / "lua.toml"))
    return tmp_path / "project"


def test_without_the_variable_the_language_is_not_read(project, monkeypatch):
    monkeypatch.delenv("READDEF_LANGUAGES")
    assert "readdef: not searched: a.lua (file type not covered)" in answer("go", "a.lua", cwd=project)[1]


def test_a_definition_is_printed_with_its_comment(project):
    assert answer("go", "a.lua", cwd=project) == (0, block("a.lua", SOURCE, 1, 4))


def test_a_folder_of_plug_ins_and_a_searched_folder(project, monkeypatch):
    monkeypatch.setenv("READDEF_LANGUAGES", str(project.parent / "plugins"))
    (project / "b.py").write_text("def stay():\n    pass\n")
    expected = block("a.lua", SOURCE, 6, 8) + "== b.py:1-2\n1:def stay():\n2:    pass\n"
    assert answer("stay", ".", cwd=project) == (0, expected)


def test_an_outline_and_the_calls(project):
    outline = "== a.lua\n2-4 local function go(a)\n6-8 function stay()\n"
    assert answer("--outline", "a.lua", cwd=project) == (0, outline)
    assert answer("--call-lines", "go", "a.lua", cwd=project) == (0, "a.lua:7: stay:   go(1)\n")


def test_a_header_ends_at_a_closing_bracket_of_cut_at(project):
    (project / "c.lua").write_text("function one(a) return a end\n")
    assert answer("--outline", "c.lua", cwd=project) == (0, "== c.lua\n1 function one(a)\n")


def test_the_mcp_server_takes_a_file_of_a_plug_in(project, tmp_path):
    """The server checks the arguments itself before a call, so it reads the plug-ins too."""
    variable = {"READDEF_LANGUAGES": str(project.parent / "plugins")}
    client = Client(install(tmp_path / "bin") / "readdef-mcp", project, variable)
    try:
        client.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
        expected = (block("a.lua", SOURCE, 1, 4), False)
        assert client.call({"names": ["a.lua:go"]}) == expected
        assert client.call({"names": ["go"], "paths": ["a.lua"]}) == expected
    finally:
        client.close()


def test_code_leaves_out_the_comments(project):
    assert "-- Goes." not in answer("--code", "go", "a.lua", cwd=project)[1]


def test_the_suffix_makes_an_argument_a_path(project):
    assert core().looks_like_path("a.lua")


def test_a_searched_projects_sgconfig_is_not_read(project):
    (project / "sgconfig.yml").write_text("customLanguages: {x: {libraryPath: /no/such.so, extensions: [x]}}\n")
    assert answer("go", "a.lua", cwd=project) == (0, block("a.lua", SOURCE, 1, 4))


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("format = [", "Invalid value"),
        ("format = 2", "format: 1 is read, not 2"),
        (LUA.replace('name = "lua"', 'name = "python"'), "name: not a new language name: 'python'"),
        (LUA.replace('["lua"]', '["py"]'), "suffixes: .py is read already"),
        (LUA.replace('["lua"]', '["md"]'), "suffixes: .md is read already"),
        (LUA.replace('name = "lua"', 'name = "moon"'), "grammar: needed, as ast-grep has no language moon"),
        (LUA + "extra = 1\n", "comments.'extra': unknown field"),
        (LUA.replace('matches = "nm"', 'matches = "other"'), 'matches takes "nm"'),
        (LUA.replace('matches = "nm"', 'rule = "x"'), "unknown fragment key: 'rule'"),
        (LUA.replace('"function_declaration"', '"a}, {b"'), "definitions.by_name: not a list of node kinds"),
        (LUA.replace('name = "lua"', 'name = "moon"') + '[grammar]\nlibrary = "no.so"\n', "no such file"),
    ],
)
def test_a_file_that_cannot_be_used_is_said_and_left_out(project, text, said):
    (project.parent / "plugins" / "lua.toml").write_text(text)
    out = answer("go", "a.lua", cwd=project)[1]
    assert "readdef: plug-in " in out and said in out


def test_a_bad_file_leaves_the_others_and_says_nothing_to_a_call_that_finds_all(project, monkeypatch):
    (project.parent / "plugins" / "bad.toml").write_text("format = 2\n")
    monkeypatch.setenv("READDEF_LANGUAGES", str(project.parent / "plugins"))
    assert answer("go", "a.lua", cwd=project) == (0, block("a.lua", SOURCE, 1, 4))
    code, out = answer("nothing", "a.lua", cwd=project)
    assert code == 1 and "bad.toml: format: 1 is read, not 2" in out


@pytest.mark.parametrize("value", ["lua.toml", "./lua.toml", "/no/such/lua.toml"])
def test_the_variable_takes_an_absolute_existing_path(project, monkeypatch, value):
    (project / "lua.toml").write_text(LUA)  # there, but a project must not be able to name it
    monkeypatch.setenv("READDEF_LANGUAGES", value)
    out = answer("go", "a.lua", cwd=project, process=True)[1]  # a process of its own loads in the project's folder
    assert "-- Goes." not in out and f"readdef: READDEF_LANGUAGES is not an absolute, existing path: {value!r}\n" in out


def test_a_plug_in_that_cannot_run_is_said_and_the_rest_is_searched(project):
    (project.parent / "plugins" / "lua.toml").write_text(LUA.replace('"function_declaration"', '"no_such_kind"'))
    (project / "b.py").write_text("def stay():\n    pass\n")
    code, out = answer("stay", ".", cwd=project)
    assert code == 0 and "def stay():" in out and "readdef: plug-in lua cannot run: " in out
    code, out = answer("go", "a.lua", cwd=project)
    assert code == 2 and "readdef: plug-in lua cannot run: " in out
    assert answer("stay", "b.py", cwd=project) == (0, "== b.py:1-2\n1:def stay():\n2:    pass\n")


NM = 'has = { field = "name", matches = "nm" }'


def before_a_definition(more):
    """LUA where a definition starts at a call before it; `more` is a further key of preceded_by."""
    spec = f'preceded_by = {{ kind = "function_call", between = ["function_call"], {more} }}'
    return LUA.replace("[calls]\n", spec + "\n[calls]\n", 1)


@pytest.mark.parametrize(
    ("table", "fragment"),
    [
        ("definitions.extra", 'kind = "function_declaration"'),
        ("definitions.extra", 'kind = "function_declaration"\nnot = { matches = "nm" }'),
        ("definitions.extra", f'any = [ {{ {NM} }}, {{ kind = "x" }} ]'),
        ("variables.extra", 'kind = "variable_declaration"'),
        ("calls.extra", 'kind = "function_call"'),
    ],
)
def test_a_fragment_without_the_name_is_refused(project, table, fragment):
    text = LUA.split("[calls]", maxsplit=1)[0] + f"[[{table}]]\n{fragment}\n"
    (project.parent / "plugins" / "lua.toml").write_text(text)
    (project / "b.py").write_text("def stay():\n    pass\n")
    for asked in (("stay", "."), ("--outline", "."), ("-e", "stay", "."), ("--callers", "stay", ".")):
        code, out = answer(*asked, cwd=project)
        assert code in (0, 1) and "Traceback" not in out and "b.py" in out, out
    assert f'{table}: a fragment needs matches = "nm"' in answer("go", "a.lua", cwd=project)[1]


@pytest.mark.parametrize(
    ("text", "said"),
    [
        (LUA.replace(r"\b(?:local\s+)?function\b", "a{99999999999999999999}"), "header.words: not a regular"),
        (LUA + "[[definitions.extra]]\n" + "not." * 600 + 'kind = "x"\n', "nested deeper than 32"),
        (LUA.replace("[definitions]\n", "grammar = 3\n[definitions]\n"), "grammar: not a table"),
        (LUA + '"a\\nb" = 1\n', "comments.'a\\nb': unknown field"),
        (LUA.replace('name = "lua"', 'name = "js"') + '[grammar]\nlibrary = "x.so"\n', "has a language js already"),
        (LUA.replace('name = "lua"', 'name = "yml"'), "name: without a grammar, one of "),
        (before_a_definition("except = 1"), "definitions.preceded_by.except: not a string"),
        (before_a_definition('unless = "x"'), "definitions.preceded_by: a table of kind, between and"),
    ],
)
def test_what_else_cannot_be_used(project, text, said):
    (project.parent / "plugins" / "lua.toml").write_text(text)
    (project / "b.py").write_text("def stay():\n    pass\n")
    assert answer("stay", "b.py", cwd=project)[0] == 0
    code, out = answer("nothing", "b.py", cwd=project)
    assert code == 1 and said in out, out


def test_a_regex_that_python_warns_of_is_silent(project):
    (project.parent / "plugins" / "lua.toml").write_text(LUA.replace(r"\b(?:local\s+)?function\b", "[[a]"))
    assert "Warning" not in answer("go", "a.lua", cwd=project)[1]


@pytest.mark.parametrize(
    ("source", "first"),
    [
        ('group("G")\nfunction go() end\n', 2),
        ('group("G")\n\n-- c\n\nfunction go() end\n', 3),
        ('tag("t")\nfunction go() end\n', 1),
        ('group("G")\ntag("t")\nfunction go() end\n', 2),
        ('tag("t")\ngroup("G")\nfunction go() end\n', 1),
    ],
)
def test_a_node_that_except_matches_does_not_start_a_definition(project, source, first):
    (project.parent / "plugins" / "lua.toml").write_text(before_a_definition('except = "^group"'))
    (project / "c.lua").write_text(source)
    last = source.count("\n")
    assert answer("go", "c.lua", cwd=project) == (0, block("c.lua", source, first, last))


def test_an_except_that_ast_grep_cannot_read_is_said(project):
    (project.parent / "plugins" / "lua.toml").write_text(before_a_definition('except = "("'))
    code, out = answer("go", "a.lua", cwd=project)
    assert code == 2 and "readdef: plug-in lua cannot run: " in out, out


def test_c_files_do_not_hide_those_of_a_plug_in(project):
    (project.parent / "plugins" / "lua.toml").write_text(LUA.replace('["lua"]', '["nse"]'))
    (project / "a.nse").write_text(SOURCE)
    (project / "a.c").write_text("#if X\nint go(int a) {\n#else\nint go(long a) {\n#endif\n  return a;\n}\n")
    code, out = answer("go", "a.c", "a.nse", cwd=project)
    assert code == 0 and "== a.nse:1-4\n" in out and "== a.c" in out, out


def test_only_the_plug_ins_suffixes_count_in_a_folder(project):
    (project.parent / "plugins" / "lua.toml").write_text(LUA.replace('["lua"]', '["nse"]'))
    (project / "b.nse").write_text("function other() end\n")
    out = answer("go", ".", cwd=project)[1]
    assert out.startswith("readdef: not found: go") and "== a.lua" not in out, out


@pytest.mark.parametrize("comment", ["/* Doc\n * more */", "/// Doc"])
def test_a_block_comment_stays_with_an_alias_and_a_line_comment(project, comment):
    (project.parent / "plugins" / "lua.toml").write_text(
        'format = 1\nname = "csharp"\nsuffixes = ["cs"]\n[definitions]\nby_name = ["method_declaration"]\n'
        '[comments]\nalias = "java"\nline_comment = "//"\n'
    )
    source = f"class A {{\n{comment}\nint F() {{ return 1; }}\n}}\n"
    (project / "a.cs").write_text(source)
    last = source.count("\n") - 1
    assert answer("F", "a.cs", cwd=project) == (0, block("a.cs", source, 2, last))


def test_a_block_comment_without_an_alias_is_the_grammars(project):
    source = "--[[ Doc\n  of go ]]\nfunction go() end\n"
    (project / "c.lua").write_text(source)
    assert answer("go", "c.lua", cwd=project) == (0, block("c.lua", source, 1, 3))


def test_a_plug_in_without_a_line_comment(project):
    (project.parent / "plugins" / "lua.toml").write_text(LUA.replace('line_comment = "--"\n', ""))
    assert answer("go", "a.lua", cwd=project) == (0, block("a.lua", SOURCE, 1, 4))
    assert answer("--outline", "a.lua", cwd=project)[0] == 0


@pytest.mark.parametrize("suffix", ["lua", "LUA"])
def test_an_ignore_comment_hides_nothing_of_a_plug_in_language(project, suffix):
    (project.parent / "plugins" / "lua.toml").write_text(LUA.replace('["lua"]', f'["{suffix}"]'))
    source = "-- ast-grep-ignore\nfunction go() end\n"
    (project / f"c.{suffix}").write_text(source)
    assert answer("go", f"c.{suffix}", cwd=project) == (0, block(f"c.{suffix}", source, 1, 2))


def test_a_result_beside_a_broken_plug_in_succeeds(project):
    (project.parent / "plugins" / "lua.toml").write_text(LUA.replace('"function_declaration"', '"no_such_kind"'))
    (project / "b.py").write_text("def stay():\n    pass\n")
    code, out = answer("stay,nothing", ".", cwd=project)
    assert code == 0 and "def stay():" in out and "cannot run" in out, out


def test_calls_that_are_not_read_are_not_called_a_mere_reference(project):
    (project.parent / "plugins" / "lua.toml").write_text(LUA.split("[calls]", maxsplit=1)[0])
    (project / "c.lua").write_text('function go() end\nlocal t = go\ngo "x"\n')
    out = answer("--callers", "go", "c.lua", cwd=project)[1]
    assert "written only where calls are not read" in out, out


def test_the_documented_example_finds_dotted_names(project):
    text = (ROOT / "docs" / "languages.md").read_text()
    example = text.split("```toml\n")[1].split("```")[0]
    (project.parent / "plugins" / "lua.toml").write_text(example)
    source = "function M.dot()\n  M.dot()\n  M:meth()\nend\nfunction M:meth() end\n"
    (project / "c.lua").write_text(source)
    assert answer("dot", "c.lua", cwd=project) == (0, block("c.lua", source, 1, 4))
    assert answer("meth", "c.lua", cwd=project) == (0, block("c.lua", source, 5, 5))
    expected = "c.lua:2: dot:   M.dot()\nc.lua:3: dot:   M:meth()\n"
    assert answer("--call-lines", "dot,meth", "c.lua", cwd=project) == (0, expected)


def test_a_name_outside_what_the_rule_matches_is_part_of_the_definition(project):
    """With `inside` the name can be on a line above the match."""
    rule = (
        '[[definitions.extra]]\nkind = "function_definition"\n'
        'inside = { kind = "assignment_statement", stopBy = "end",'
        ' has = { kind = "variable_list", has = { field = "name", matches = "nm" } } }\n'
    )
    (project.parent / "plugins" / "lua.toml").write_text(LUA.replace("[calls]\n", rule + "[calls]\n", 1))
    source = "local go =\n\n  function(a)\n    return a\n  end\n"
    (project / "a.lua").write_text(source)
    python = "def go():\n    return 1\n"
    (project / "b.py").write_text(python)
    assert answer("go", ".", cwd=project) == (0, block("a.lua", source, 1, 5) + block("b.py", python, 1, 2))
    for asked in (("--outline", "."), ("--callers", "a", "."), ("a.lua:4",), ("-e", "return", ".")):
        code, out = answer(*asked, cwd=project)
        assert code in (0, 1) and "a.lua" in out and "Traceback" not in out, out


def test_a_name_outside_its_definition_does_not_raise():
    assert core().define({}, "go", ("a.lua", 2, 4))[:4] == ("a.lua", 2, 4, "go")


@pytest.mark.parametrize("variable", ["$S", "$$$F", "$N", "$$N"])
def test_a_pattern_with_a_variable_of_readdefs_own_is_refused(project, variable):
    rule = f'[[definitions.extra]]\nkind = "function_declaration"\n{NM}\npattern = "return {variable}"\n'
    (project.parent / "plugins" / "lua.toml").write_text(LUA.replace("[calls]\n", rule + "[calls]\n", 1))
    (project / "b.py").write_text("def go():\n    pass\n")
    out = answer("go", ".", cwd=project)[1]
    assert "is a variable of readdef's own" in out and "def go():" in out, out


def test_the_expando_character_spells_those_variables_too():
    module = core()
    with pytest.raises(module.PluginError):
        module.check_fragment({"pattern": "return _S", "matches": "nm"}, "f", "_")
    assert module.check_fragment({"pattern": "return $BODY", "matches": "nm"}, "f", "_")


def test_every_listing_has_a_name_that_a_built_in_language_cannot(project):
    (project.parent / "plugins" / "lua.toml").write_text(
        'format = 1\nname = "ruby"\nsuffixes = ["rb"]\nfunction_word = "def"\n[definitions]\nby_name = ["method"]\n'
        '[[calls.extra]]\nkind = "call"\nhas = { field = "method", matches = "nm" }\n'
    )
    source = "def valid?(a)\n  hit(a)\nend\n"
    (project / "a.rb").write_text(source)
    assert answer("--outline", "a.rb", cwd=project) == (0, "== a.rb\n1-3 def valid?(a)\n")
    assert answer("a.rb:2", cwd=project) == (0, block("a.rb", source, 1, 3))
    assert answer("--call-lines", "hit", "a.rb", cwd=project) == (0, "a.rb:2: valid?:   hit(a)\n")
    assert "valid?" in answer("-e", "hit", "--names", "a.rb", cwd=project)[1]


def refused(project):
    (project.parent / "plugins" / "lua.toml").write_text(LUA + "extra = 1\n")
    (project / "b.py").write_text("def go():\n    pass\n")


@pytest.mark.parametrize(
    "asked", [("go", "."), ("go",), ("go", "a.lua", "b.py"), ("-e", "go", "."), ("--outline", ".")]
)
def test_a_refused_plug_in_that_would_have_mattered_is_said(project, asked):
    refused(project)
    code, out = answer(*asked, cwd=project)
    assert code == 0 and out.count("readdef: plug-in ") == 1, out


def test_a_refused_plug_in_that_would_not_have_mattered_is_not_said(project):
    refused(project)
    for asked in (("go", "b.py"), ("--outline", "b.py"), ("--version",)):
        assert "plug-in " not in answer(*asked, cwd=project)[1], asked


def test_the_lines_about_plug_ins_count_toward_the_limit(project, monkeypatch):
    refused(project)
    (project / "b.py").write_text("def go():\n" + "    x = 1\n" * 300)
    monkeypatch.setenv("READDEF_MAX_CHARS", "1500")
    out = answer("go", ".", cwd=project)[1]
    assert "readdef: plug-in " in out and len(out) <= 1500, len(out)


@pytest.mark.parametrize("name", ["null", "true", "false"])
def test_a_name_that_yaml_reads_as_no_string_is_refused(project, name):
    (project.parent / "plugins" / "lua.toml").write_text(LUA.replace('name = "lua"', f'name = "{name}"'))
    assert f"name: not a new language name: '{name}'" in answer("go", "a.lua", cwd=project)[1]


@pytest.mark.parametrize(
    "asked", [("--callers", "go", "b.py"), ("--call-lines", "go", "b.py"), ("go", "b.py", "sub"), ("go", "su*")]
)
def test_a_refused_plug_in_is_said_when_more_than_the_named_files_is_searched(project, asked):
    refused(project)
    (project / "b.py").write_text("def go():\n    go()\n")  # found, so a failed call says nothing by itself
    (project / "sub").mkdir()
    (project / "sub" / "c.py").write_text("def go():\n    go()\n")
    code, out = answer(*asked, cwd=project)
    assert code == 0 and out.count("readdef: plug-in ") == 1, out


@pytest.mark.parametrize(
    "arguments",
    [
        {"names": ["go"], "paths": ["b.py"], "outline": ["sub"]},
        {"locations": ["b.py:1"], "paths": ["sub"], "pattern": "go"},
        {"locations": ["b.py:1"], "calls": ["go"]},
    ],
)
def test_the_server_says_it_for_each_list_of_a_call(project, tmp_path, arguments):
    refused(project)
    (project / "sub").mkdir()
    (project / "sub" / "c.py").write_text("def go():\n    pass\n")
    variable = {"READDEF_LANGUAGES": str(project.parent / "plugins" / "lua.toml")}
    client = Client(install(tmp_path / "bin") / "readdef-mcp", project, variable)
    try:
        client.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
        out = client.call(arguments)[0]
        assert out.count("readdef: plug-in ") == 1, out
        assert "plug-in " not in client.call({"names": ["go"], "paths": ["b.py"]})[0]
    finally:
        client.close()


def test_a_glob_of_other_files_says_nothing(project):
    refused(project)
    (project / "sub").mkdir()
    (project / "sub" / "c.py").write_text("def go():\n    pass\n")
    assert "plug-in " not in answer("go", "sub/*.py", cwd=project)[1]


def test_suffixes_that_are_read_anyway_are_nothing_to_say(project):
    (project.parent / "plugins" / "lua.toml").write_text(LUA.replace('["lua"]', '["py"]'))
    (project / "b.py").write_text("def go():\n    pass\n")
    assert "plug-in " not in answer("go", ".", cwd=project)[1]


@pytest.mark.parametrize("count", [50, 300])
@pytest.mark.parametrize("cap", [1500, None])
def test_many_refused_plug_ins_stay_within_the_limit(project, monkeypatch, count, cap):
    for n in range(count):
        (project.parent / "plugins" / f"p{n:03}.toml").write_text("format = 2\n")
    monkeypatch.setenv("READDEF_LANGUAGES", str(project.parent / "plugins"))
    if cap:
        monkeypatch.setenv("READDEF_MAX_CHARS", str(cap))
    out = answer("nothing", "a.lua", cwd=project)[1]
    assert len(out) <= (cap or core().MAX_CHARS) and out.startswith("readdef: not found: nothing"), len(out)
    said = out.count("readdef: plug-in ")
    assert said and (said == count or f"readdef: and {count - said} more lines about plug-ins\n" in out), out


@pytest.mark.parametrize(("name", "expando"), [("nix", "_"), ("ruby", "µ")])
def test_the_expando_character_of_a_language_without_a_grammar(project, name, expando):
    rule = f'[[definitions.extra]]\nkind = "x"\n{NM}\npattern = "return {expando}S"\n'
    text = f'format = 1\nname = "{name}"\nsuffixes = ["zz"]\n{rule}'
    (project.parent / "plugins" / "lua.toml").write_text(text)
    assert f"'{expando}S' is a variable of readdef's own" in answer("go", "a.lua", cwd=project)[1]


def test_a_name_in_stop_by_alone_does_not_count(project):
    rule = '[[definitions.extra]]\nkind = "function_declaration"\nhas = { kind = "x", stopBy = { matches = "nm" } }\n'
    (project.parent / "plugins" / "lua.toml").write_text(LUA.replace("[calls]\n", rule + "[calls]\n", 1))
    assert 'a fragment needs matches = "nm"' in answer("go", "a.lua", cwd=project)[1]


def test_a_name_after_what_the_rule_matches_ends_its_lines(project):
    rule = (
        '[[definitions.extra]]\nkind = "function_definition"\n'
        'precedes = { kind = "identifier", matches = "nm", stopBy = "end" }\n'
    )
    (project.parent / "plugins" / "lua.toml").write_text(LUA.replace("[calls]\n", rule + "[calls]\n", 1))
    source = "register(function()\n  return 1\nend,\n  go)\n"
    (project / "a.lua").write_text(source)
    assert answer("go", "a.lua", cwd=project) == (0, block("a.lua", source, 1, 4))


@needs_scripts
def test_a_walked_folder_gives_only_the_plug_ins_suffixes(project, tmp_path, monkeypatch):
    """ast-grep reads more suffixes of Ruby than the plug-in names, as .gemspec."""
    (project.parent / "plugins" / "lua.toml").write_text(
        'format = 1\nname = "ruby"\nsuffixes = ["rb"]\n[definitions]\nby_name = ["method"]\n'
    )
    (project / "a.rb").write_text("def go\nend\n")
    (project / "x.gemspec").write_text("def go\nend\n")
    (tmp_path / "rg").mkdir()
    monkeypatch.setenv("PATH", f"{walking_rg(tmp_path / 'rg')}{os.pathsep}{os.environ['PATH']}")
    out = answer("go", ".", cwd=project)[1]
    assert "== a.rb:1-2\n" in out and "gemspec:1" not in out, out


def test_a_plug_in_that_cannot_run_makes_not_found_exit_2(project):
    (project.parent / "plugins" / "lua.toml").write_text(LUA.replace('"function_declaration"', '"no_such_kind"'))
    (project / "b.py").write_text("def stay():\n    pass  # nothing\n")
    (project / "a.lua").write_text(SOURCE + "-- nothing\n")
    code, out = answer("nothing", ".", cwd=project)
    assert code == 2 and "cannot run" in out, out


def test_the_configuration_is_for_its_owner_alone_and_removed(project, tmp_path, monkeypatch):
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    monkeypatch.setenv("TMPDIR", str(temporary))
    module = core()
    scan, modes = module.scan_batches, []

    def watching(command, *args):
        config = command[command.index("--config") + 1]
        if config.startswith(str(temporary)):
            modes.append(stat.S_IMODE(os.stat(config).st_mode))
        return scan(command, *args)

    module.scan_batches = watching
    before = os.umask(0)
    try:
        assert answer("go", "a.lua", cwd=project, module=module)[0] == 0
    finally:
        os.umask(before)
    assert modes and set(modes) == ({0o600} if os.name == "posix" else set(modes))
    assert list(temporary.iterdir()) == []


@pytest.mark.parametrize(
    "case",
    [
        ("ruby", "rb", "method", "def go\nend\n", "a.rb", "x.gemspec"),
        ("php", "php5", "function_definition", "<?php function go() {}\n", "a.php5", "b.php"),
        ("lua", "LUA", "function_declaration", "function go() end\n", "a.LUA", "b.lua"),
    ],
)
def test_a_named_file_without_the_plug_ins_suffix_is_said(project, tmp_path, case):
    """ast-grep reads more suffixes of these languages than the plug-in names."""
    name, suffix, kind, source, named, other = case
    plugin = project.parent / "plugins" / "lua.toml"
    plugin.write_text(f'format = 1\nname = "{name}"\nsuffixes = ["{suffix}"]\n[definitions]\nby_name = ["{kind}"]\n')
    (project / named).write_text(source)
    (project / other).write_text(source)
    said = f"{other} (file type not covered)"
    for asked in (("go", named, other), ("--outline", named, other), ("--callers", "go", named, other)):
        out = answer(*asked, cwd=project)[1]
        assert said in out and f"no definitions found in {other}" not in out and f"== {other}" not in out, out
    variable = {"READDEF_LANGUAGES": str(plugin)}
    client = Client(install(tmp_path / "bin") / "readdef-mcp", project, variable)
    try:
        client.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
        for arguments in ({"names": ["go"], "paths": [named, other]}, {"outline": [named, other]}):
            out = client.call(arguments)[0]
            assert said in out and f"== {other}" not in out, out
    finally:
        client.close()


def test_the_comments_of_several_files_are_read_in_one_run(project):
    for n in range(5):
        (project / f"f{n}.lua").write_text(f"-- Doc {n}\nfunction many() end\n")
    module = core()
    run, comment_runs = module.run, []

    def watching(command, cwd):
        if "lua-comment" in " ".join(command):
            comment_runs.append(command)
        return run(command, cwd)

    module.run = watching
    out = answer("many", ".", cwd=project, module=module)[1]
    assert all(f"1:-- Doc {n}\n" in out for n in range(5)) and len(comment_runs) == 1, out


BLOCK = "--[[ Doc\n  of go ]]\nfunction go() end\n"


def watched(module, change):
    """`module.run`, with change(command, result) for each run that has the comment rules of Lua alone."""
    run, runs = module.run, []

    def watching(command, cwd):
        result = run(command, cwd)
        if command[command.index("--inline-rules") + 1].startswith("{id: lua-comment,"):
            runs.append(command)
            return change(command, result)
        return result

    module.run = watching
    return runs


@pytest.mark.parametrize("left", ["function go() end\n", ""])
def test_a_file_shortened_after_the_comments_of_all_were_read(project, left):
    files = [project / "a.lua", project / "b.lua"]
    for file in files:
        file.write_text("-- Doc\n" * 50 + "function go() end\n")
    module = core()

    def shorten(_, result):
        for file in files:  # the lines of the one read first are in hand already, those of the other are not
            file.write_text(left)
        return result

    watched(module, shorten)
    code, out = answer("go", ".", cwd=project, module=module)
    assert code == 0 and "== a.lua" in out and "== b.lua" in out, out


def test_a_file_shortened_after_its_comments_were_left_out(project):
    (project / "b.lua").write_text("-- b\n" * 50 + "function go() end\n")
    module = core()
    scan_files = module.scan_files

    def shortening(files, rules, found):
        def shorten(*args):
            if "-comment," in rules:
                (project / "b.lua").write_text("function go() end\n")
            found(*args)

        scan_files(files, rules, shorten)

    module.scan_files = shortening
    code, out = answer("--code", "go", "b.lua", cwd=project, module=module)
    assert code == 0 and out.startswith("== b.lua"), out


def test_wrong_comment_kinds_keep_no_other_comments_in_code_only(project):
    (project.parent / "plugins" / "lua.toml").write_text(LUA + 'kinds = ["nope"]\n')
    (project / "b.py").write_text("# Of go.\ndef go():\n    # inside\n    pass\n")
    for asked in (("go", "."), ("a.lua:1-4", "b.py:1-4")):  # the comment kinds are found wrong before, or by, --code
        code, out = answer("--code", *asked, cwd=project)
        assert code == 0 and "def go():" in out and "# " not in out, out
        assert "-- Goes." in out and out.count("comments.kinds is wrong: ") == 1, out


def test_a_failed_run_for_the_comments_of_all_is_made_for_each_file(project):
    for n in range(3):
        (project / f"f{n}.lua").write_text(BLOCK)
    module = core()

    def fail_for_many(command, result):
        if sum(argument.endswith(".lua") for argument in command) > 1:
            result.returncode, result.stdout = 2, ""
        return result

    watched(module, fail_for_many)
    out = answer("go", "f0.lua", "f1.lua", "f2.lua", cwd=project, module=module)[1]
    assert out.count("1:--[[ Doc\n") == 3, out


def test_a_file_that_crashes_the_comment_run_keeps_its_line_comments(project):
    (project / "bad.lua").write_text("-- Of go.\nfunction go() end\n")
    (project / "c.lua").write_text(BLOCK)
    module = core()
    module.crashed = lambda code: code == 99

    def crash_on_bad(command, result):
        if any(argument.endswith("bad.lua") for argument in command):
            result.returncode = 99
        return result

    watched(module, crash_on_bad)
    out = answer("go", "bad.lua", "c.lua", cwd=project, module=module)[1]
    assert "1:-- Of go.\n" in out and "1:--[[ Doc\n" in out, out


def test_the_comments_of_one_plug_in_are_not_read_with_those_of_another(project, monkeypatch):
    (project.parent / "plugins" / "ruby.toml").write_text(
        'format = 1\nname = "ruby"\nsuffixes = ["rb"]\n[definitions]\nby_name = ["method"]\n'
    )
    monkeypatch.setenv("READDEF_LANGUAGES", str(project.parent / "plugins"))
    source = "=begin\nOf go.\n=end\ndef go\nend\n"
    (project / "b.rb").write_text(source)
    out = answer("go", "a.lua", "b.rb", cwd=project)[1]  # whichever is read first, both keep theirs
    assert "1:-- Goes.\n" in out and "1:=begin\n" in out, out


@pytest.mark.parametrize("kinds", ["comment", "nope"])
def test_a_plug_in_with_comment_kinds_and_wrong_definitions_cannot_run(project, kinds):
    text = LUA.replace('"function_declaration"', '"no_such_kind"') + f'kinds = ["{kinds}"]\n'
    (project.parent / "plugins" / "lua.toml").write_text(text)
    (project / "b.py").write_text("def stay():\n    pass\n")
    code, out = answer("stay", ".", cwd=project)
    assert code == 0 and "def stay():" in out and "readdef: plug-in lua cannot run: " in out, out
    assert "comments.kinds is wrong" not in out, out


def test_a_plug_in_that_fails_without_its_comment_kinds_too_cannot_run(project):
    (project.parent / "plugins" / "lua.toml").write_text(LUA + 'kinds = ["comment"]\n')
    module = core()
    run = module.run

    def failing(command, cwd):
        result = run(command, cwd)
        rules = command[command.index("--inline-rules") + 1].split("\n---\n")
        if all(rule.startswith(("{id: lua-comment,", "{id: lua-error,")) for rule in rules):
            result.returncode, result.stdout, result.stderr = 2, "", "no library\n"
        return result

    module.run = failing
    out = answer("--code", "go", "a.lua", cwd=project, module=module)[1]
    assert "readdef: plug-in lua cannot run: no library" in out and "comments.kinds is wrong" not in out, out


def test_wrong_comment_kinds_are_said_and_the_definitions_work(project):
    (project.parent / "plugins" / "lua.toml").write_text(LUA + 'kinds = ["nope"]\n')
    (project / "b.lua").write_text("-- Of stay.\nfunction stay() end\n")
    code, out = answer("go,stay", ".", cwd=project)
    assert code == 0 and "-- Goes.\n" in out and "-- Of stay.\n" in out, out
    assert out.count("readdef: plug-in lua: comments.kinds is wrong: ") == 1 and "cannot run" not in out, out


def test_a_long_reason_for_a_refusal_is_cut(project):
    (project.parent / "plugins" / "lua.toml").write_text(LUA + f'"{"x" * 30_000}" = 1\n')
    out = answer("go", "a.lua", cwd=project)[1]
    assert "lua.toml: comments.'xxx" in out and "x [cut]\n" in out and "more line" not in out, out[-500:]
    assert max(len(line) for line in out.splitlines() if line.startswith("readdef: plug-in ")) == 300, out[-500:]


def test_the_limit_that_is_said_is_the_one_set(project, monkeypatch):
    refused(project)
    (project / "b.py").write_text("def go():\n" + "    x = 1\n" * 300)
    monkeypatch.setenv("READDEF_MAX_CHARS", "1500")
    out = answer("go", "b.py", "a.lua", cwd=project)[1]
    assert "readdef: plug-in " in out and set(re.findall(r"over (\d+) characters", out)) == {"1500"}, out


def test_the_cause_of_an_except_that_is_no_regex_is_said(project):
    (project.parent / "plugins" / "lua.toml").write_text(before_a_definition('except = "("'))
    out = answer("go", "a.lua", cwd=project)[1]
    assert "regex parse error: unclosed group" in out, out


def test_an_empty_except_is_refused(project):
    (project.parent / "plugins" / "lua.toml").write_text(before_a_definition('except = ""'))
    out = answer("nothing", "a.lua", cwd=project)[1]
    assert "definitions.preceded_by.except: empty" in out, out


UNUSED = "readdef: not searched: a.lua (its plug-in is not used, see the plug-in line below)\n"


@pytest.mark.parametrize(
    "text",
    [LUA.replace("format = 1", "format = 2"), LUA.replace('"function_declaration"', '"no_such_kind"')],
    ids=["refused", "cannot run"],
)
def test_the_line_about_a_file_says_that_its_plug_in_is_not_used(project, text):
    (project.parent / "plugins" / "lua.toml").write_text(text)
    out = answer("go", "a.lua", cwd=project)[1]
    assert out.startswith(UNUSED) and "file type not covered" not in out, out
