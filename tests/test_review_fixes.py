"""FILE:NAME lists and globs, --code on prefixed strings, the order of named files and other edge cases."""

import os
import sys
import time

import pytest
from helpers import UNSEARCHABLE, answer, block, core, printed, write

SOURCES = {
    "a.py": "def load():\n    return 1\n\n\ndef other():\n    return 2\n",
    "lib/a.c": "int go(void) {\n    return 0;\n}\n",
    "n.cpp": "int run2(void) {\n    return 0;\n}\n",
    "a b.py": "def sp():\n    pass\n",
}


@pytest.mark.parametrize("name", ["x.def", "chart.config"])
@pytest.mark.parametrize("folder", ["", "lib"])
def test_a_file_of_an_unknown_suffix_after_the_colon_is_a_file(tmp_path, name, folder):
    write(tmp_path, SOURCES)
    (tmp_path / folder / name).write_text("only_in_it\n")
    code, out = answer("lib/a.c:" + name, cwd=tmp_path)
    assert code == 2 and f"{name} is a file, not a name" in out and "only_in_it" not in out, out


def test_a_name_without_a_suffix_stays_a_name_beside_a_file_of_it(tmp_path):
    write(tmp_path, SOURCES)
    (tmp_path / "load").write_text("binary\n")
    assert printed(answer("a.py:load", cwd=tmp_path)[1]) == ["a.py:1-2"]


@pytest.mark.parametrize("args", [("a.py:load", "a.py"), ("a.py", "a.py:load"), ("a.py:load", "./a.py")])
def test_a_path_that_repeats_the_file_does_not_print_it_whole(tmp_path, args):
    write(tmp_path, SOURCES)
    code, out = answer(*args, cwd=tmp_path)
    assert code == 0 and printed(out) == ["a.py:1-2"], out


def test_another_file_beside_a_file_name_is_printed_whole(tmp_path):
    write(tmp_path, SOURCES)
    assert sorted(printed(answer("a.py:load", "n.cpp", cwd=tmp_path)[1])) == ["a.py:1-2", "n.cpp:1-3"]


def test_a_test_file_named_through_file_name_is_not_put_last(tmp_path):
    write(tmp_path, {"tests/a.py": "def foo():\n    pass\n", "zz/z.py": "def bar():\n    pass\n"})
    assert printed(answer("tests/a.py:foo", "zz/z.py:bar", cwd=tmp_path)[1]) == ["tests/a.py:1-2", "zz/z.py:1-2"]


@pytest.mark.parametrize(
    "literal", ['f"{launch()}"', 'f"""{launch()}"""', 'rb"""x"""', 'b"""x"""', '"a" f"{launch()}"']
)
def test_code_keeps_a_first_string_that_runs_code_or_is_bytes(tmp_path, literal):
    source = f"def f():\n    {literal}\n    return 1\n"
    write(tmp_path, {"f.py": source})
    assert answer("--code", "f", "f.py", cwd=tmp_path) == (0, block("f.py", source, 1, 3))


@pytest.mark.parametrize("literal", ['r"""doc"""', 'u"doc"', '"a" "b"'])
def test_code_leaves_out_a_plain_docstring(tmp_path, literal):
    write(tmp_path, {"f.py": f"def f():\n    {literal}\n    return 1\n"})
    assert answer("--code", "f", "f.py", cwd=tmp_path)[1] == "== f.py:1-3\n1:def f():\n3:    return 1\n"


def test_set_apart_stays_fast_with_thousands_of_named_files(tmp_path, monkeypatch):
    module = core()
    monkeypatch.chdir(tmp_path)
    files = [f"pkg/f{i}.py" for i in range(5000)]
    module.name_paths(files)
    start = time.perf_counter()
    assert module.source_first(files) == sorted(files)
    assert time.perf_counter() - start < 2  # a pass over the named files for each file takes far longer
    module.name_paths([])


def test_a_name_too_long_for_one_search_says_so(tmp_path):
    name = "a" * 10001
    write(tmp_path, {"m.py": f'def f():\n    "{name}"\n'})
    code, out = answer("*" + name, ".", cwd=tmp_path)
    if sys.platform == "linux":  # the only one that limits one argument, as the rules are, to 128 KiB
        assert (code, out) == (2, "readdef: too many or too long names for one search; give fewer or shorter ones\n")
    elif os.name != "nt":
        assert code == 1 and out.startswith(f"readdef: not found: *{name}"), out


def test_a_rules_file_that_cannot_be_written_is_removed(monkeypatch):
    module = core()
    command = ["ast-grep", "--inline-rules", "x" * (module.LONG_RULES + 1)]
    written = []

    def failing(path, *args, **kwargs):
        written.append(path)
        with open(path, "w", encoding="utf-8"):
            pass
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(module, "open", failing, raising=False)
    monkeypatch.setattr(module.os, "name", "nt")
    assert module.rules_in_a_file(command) == command
    monkeypatch.undo()
    assert written and not os.path.exists(written[0]) and not module.CALL.rule_files


@pytest.mark.parametrize(
    ("file", "source"),
    [
        ("k.py", "class A:  # note\n" + "".join(f"    def m{i}(self):\n        pass\n" for i in range(80))),
        ("s.cpp", "struct A { // note\n" + "  int m() {\n    return 1;\n  }\n" * 80 + "};\n"),
    ],
)
def test_a_class_header_that_ends_in_a_comment_stops_there(tmp_path, file, source):
    write(tmp_path, {file: source})
    out = answer(f"{file}:1", cwd=tmp_path)[1]
    assert out.startswith(block(file, source, 1, 1) + "readdef: A runs to line"), out[:300]


def test_a_glob_before_a_name_is_said(tmp_path):
    write(tmp_path, SOURCES)
    code, out = answer("*.py:load", cwd=tmp_path)
    assert code == 2 and out.startswith("readdef: a glob cannot stand before :NAME: *.py:load"), out
    assert "readdef load '*.py'" in out and "no file matches" not in out


def test_file_name_with_e_is_said(tmp_path):
    write(tmp_path, SOURCES)
    code, out = answer("-e", "load", "a.py:load", cwd=tmp_path)
    assert (code, out) == (2, "readdef: FILE:NAME does not go with -e: a.py:load; give the file alone\n")


@pytest.mark.parametrize("statement", ['"doc", launch()', '"a" "b", launch()', '"""doc""", \\\n    launch()', '"doc",'])
@pytest.mark.parametrize("head", ["def f():\n", "class f:\n", ""])
def test_code_keeps_a_statement_that_starts_with_a_string(tmp_path, head, statement):
    indent = "    " if head else ""
    source = head + "".join(f"{indent}{line.strip()}\n" for line in [*statement.split("\n"), "f = 1"])
    write(tmp_path, {"f.py": source})
    last = source.count("\n")
    assert answer("--code", f"f.py:1-{last}", cwd=tmp_path) == (0, block("f.py", source, 1, last))


@pytest.mark.parametrize("asked", ["a.py:load,x.def", "a.py:x.def,load", "a.py:load x.def", "a.py:load,x.h"])
def test_a_file_among_the_names_is_said_and_the_names_are_printed(tmp_path, asked):
    write(tmp_path, {**SOURCES, "x.def": "only_in_it\n", "x.h": "int only_in_it;\n"})
    _, out = answer(asked, cwd=tmp_path)
    assert printed(out) == ["a.py:1-2"] and "is a file, not a name" in out and "only_in_it" not in out, out


@pytest.mark.parametrize("asked", ["notes.def:foo", "a.py:nope", "a.py:load,nope"])
def test_a_repeated_path_is_printed_whole_when_a_name_is_not_found(tmp_path, asked):
    write(tmp_path, {**SOURCES, "notes.def": "whole notes\n"})
    file = asked.split(":")[0]
    out = answer(asked, file, cwd=tmp_path)[1]
    assert f"== {file}:1-" in out and ("whole notes" if file == "notes.def" else "def other") in out, out


def test_a_glob_prints_the_file_of_a_file_name_whole(tmp_path):
    write(tmp_path, SOURCES)
    out = answer("a.py:load", "*.py", cwd=tmp_path)[1]
    assert "def other" in out


def test_a_line_of_the_file_of_a_file_name_is_printed(tmp_path):
    write(tmp_path, SOURCES)
    assert printed(answer("a.py:load", "a.py:5", cwd=tmp_path)[1]) == ["a.py:1-2", "a.py:5-6"]


@pytest.mark.parametrize("asked", ["no such.py:foo", "no such.py:foo,bar"])
def test_a_missing_file_with_a_space_is_said(tmp_path, asked):
    assert answer(asked, cwd=tmp_path) == (2, "readdef: no such file or directory: no such.py\n")


@pytest.mark.parametrize("file", ["a b.py", "C:\\a.c"])
@pytest.mark.parametrize("other", ["x.h", "x.def"])
def test_a_file_after_a_file_with_a_space_or_drive_is_a_file(tmp_path, file, other):
    if os.name == "nt" and ":" in file:
        pytest.skip("no such file name on Windows")
    write(tmp_path, {file: "x\n", other: "only_in_it\n"})
    code, out = answer(f"{file}:{other}", cwd=tmp_path)
    assert code == 2 and f"{other} is a file, not a name" in out and "only_in_it" not in out, out


@pytest.mark.parametrize("glob", ["lib/*", "*.{c,py}", "lib/?.c"])
def test_each_glob_before_a_name_is_said(tmp_path, glob):
    write(tmp_path, SOURCES)
    code, out = answer(f"{glob}:load", cwd=tmp_path)
    assert code == 2 and out.startswith(f"readdef: a glob cannot stand before :NAME: {glob}:load"), out


def test_a_missing_file_before_the_colon_is_no_file_for_the_name_beside_it(tmp_path):
    # file_and_name() asks for a file beside FILE only of a FILE that is there.
    write(tmp_path, {"x.def": "x\n"})
    assert answer("none.py:x.def", cwd=tmp_path) == (2, "readdef: no such file or directory: none.py\n")


@pytest.mark.parametrize("prefix", ["t", "T", "rt", "f"])
def test_code_keeps_a_string_that_runs_code_where_a_docstring_stands(tmp_path, prefix):
    source = f'def f():\n    {prefix}"{{launch()}}"\n    return 1\n'
    write(tmp_path, {"f.py": source})
    assert answer("--code", "f.py:1-3", cwd=tmp_path) == (0, block("f.py", source, 1, 3))


def test_a_path_that_exists_is_searched_by_e(tmp_path):
    if os.name == "nt":
        pytest.skip("no such file name on Windows")
    write(tmp_path, {"a.py:load": "load\n"})
    assert answer("-e", "load", "a.py:load", cwd=tmp_path)[0] == 0


def test_a_file_named_like_a_glob_takes_a_name(tmp_path):
    if os.name == "nt":
        pytest.skip("no such file name on Windows")
    write(tmp_path, {"*.py": "def load():\n    pass\n"})
    assert printed(answer("*.py:load", cwd=tmp_path)[1]) == ["*.py:1-2"]


@pytest.mark.parametrize(
    "asked", ["a.py:load lib/a.c:go", "a.py:load,lib/a.c:go", "a.py:load,c e.py:go", "a b.py:sp,c d.py:go"]
)
def test_several_file_names_in_one_argument_are_refused(tmp_path, asked):
    write(tmp_path, {**SOURCES, "d.py": "def go():\n    pass\n", "e.py": "def go():\n    pass\n"})
    line = f"readdef: {asked}: give each FILE:NAME as its own argument\n"
    assert answer(asked, cwd=tmp_path) == (2, line)
    out = answer(asked, "a.py:other", cwd=tmp_path)[1]
    assert line in out and printed(out) == ["a.py:5-6"], out
    out = answer("load", asked, cwd=tmp_path)[1]
    assert line in out and "a.py:1-2" in printed(out), out


@pytest.mark.parametrize("file", ["a.py", "my dir/a.py", "C:\\my dir\\a.py"])
def test_two_names_of_a_file_with_a_space_or_drive(tmp_path, file):
    if os.name == "nt" and ":" in file:
        pytest.skip("no such file name on Windows")
    write(tmp_path, {file: SOURCES["a.py"]})
    for asked in (f"{file}:load,other", f"{file}:load, other"):
        code, out = answer(asked, cwd=tmp_path)
        assert code == 0 and printed(out) == [f"{file}:1-2", f"{file}:5-6"], out


@pytest.mark.parametrize(
    ("bad", "said"),
    [
        ("a b.py:x.def", "x.def is a file, not a name"),
        ("nosuch.py", "no such file or directory: nosuch.py"),
        ("nomatch*.zz", "nomatch*.zz"),
        ("HEAD:nope.py", "HEAD:nope.py"),
        ("a.py:x.def,x.h", "x.h is a file, not a name"),
    ],
)
def test_what_is_wrong_beside_a_file_name_is_said(tmp_path, bad, said):
    write(tmp_path, {**SOURCES, "x.def": "only_in_it\n", "x.h": "int only_in_it;\n"})
    out = answer("a.py:load", bad, cwd=tmp_path)[1]
    assert said in out and "a.py:1-2" in printed(out) and "only_in_it" not in out, out


def test_two_files_after_the_colon_are_both_said(tmp_path):
    write(tmp_path, {**SOURCES, "x.def": "only_in_it\n", "x.h": "int only_in_it;\n"})
    code, out = answer("a.py:x.def,x.h", cwd=tmp_path)
    assert code == 2 and "x.def is a file" in out and "x.h is a file" in out and "only_in_it" not in out, out


@pytest.mark.parametrize("word", ["none.py", "(x)", "lib/none"])
def test_a_word_that_is_no_name_is_said_beside_the_names(tmp_path, word):
    write(tmp_path, SOURCES)
    out = answer(f"a.py:load,{word}", cwd=tmp_path)[1]
    assert f"readdef: a.py:{word}: {word} is not a name, and no such file" in out and printed(out) == ["a.py:1-2"], out


@pytest.mark.parametrize("asked", ["*args, **kwargs:x", "what?:x", "[1]:x"])
def test_text_with_glob_characters_is_no_glob_before_a_name(tmp_path, asked):
    write(tmp_path, SOURCES)
    assert "a glob cannot" not in answer(asked, cwd=tmp_path)[1]


def test_a_line_beside_a_path_that_repeats_the_file_is_printed(tmp_path):
    write(tmp_path, SOURCES)
    assert printed(answer("a.py:load", "a.py", "a.py:5", cwd=tmp_path)[1]) == ["a.py:1-2", "a.py:5-6"]


@pytest.mark.parametrize("other", ["x.def", "x.h"])
@pytest.mark.parametrize("file", ["none.py", "lib"])
def test_a_file_after_the_colon_needs_a_file_before_it(tmp_path, file, other):
    write(tmp_path, {**SOURCES, "x.def": "x\n", "x.h": "x\n"})
    assert "is a file, not a name" not in answer(f"{file}:{other}", cwd=tmp_path)[1]


def test_a_file_whose_name_reads_as_two_file_names_is_one(tmp_path):
    if os.name == "nt":
        pytest.skip("no such file name on Windows")
    write(tmp_path, {"p.py:x q.py": "def load():\n    pass\n"})
    out = answer("p.py:x q.py:load", cwd=tmp_path)[1]
    assert "as its own argument" not in out, out


def test_a_call_leaves_nothing_behind_for_the_next_one(tmp_path, monkeypatch):
    write(tmp_path, {"f.py": "def f():\n    # note\n    return 1\n"})
    module = core()

    def shared(*args):
        return answer(*args, cwd=tmp_path, module=module)

    def as_alone(*args):
        assert shared(*args) == answer(*args, cwd=tmp_path), args

    assert shared("--code", "nosuch", "f.py")[0] == 1
    as_alone("f", "f.py")

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(module, "print_blocks", interrupt)
        with pytest.raises(KeyboardInterrupt):
            shared("--code", "f", "f.py")
    as_alone("f", "f.py")

    as_alone("-e", "return", "f.py", "--names")
    write(tmp_path, {"f.py": "def g():\n    # note\n    return 2\n"})  # what was read of the file is not kept either
    as_alone("-e", "return", "f.py", "--names")


def test_each_search_of_a_call_says_that_a_file_is_not_utf_8(tmp_path, monkeypatch):
    write(tmp_path, {"f3.py": UNSEARCHABLE["latin.py"][0]})
    monkeypatch.setenv("READDEF_PATTERN", '["-e", "def", "f3.py"]')  # how readdef-mcp asks for a second search
    said = "readdef: not searched for definitions: f3.py (invalidUtf8)\n"
    expected = said + "f3.py:2:    pass\n--- pattern ---\n" + said + "f3.py:1:def plain():\n"
    assert answer("-e", "pass", "f3.py", cwd=tmp_path) == (0, expected)
