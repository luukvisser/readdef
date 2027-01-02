"""readdef: names that are not found."""

import os
import re
import subprocess
import sys

import pytest
from helpers import (
    DEFINITION,
    KILLED,
    SERVER,
    WANTED,
    Client,
    answer,
    block,
    capped,
    core,
    crashing,
    needs_scripts,
    of_lines,
    readdef,
    repository_of,
    write,
)

# file -> (source, {what is asked: (first line, last line)})
MEMBERS = {
    "a.py": (
        "class A:\n    def run(self):\n        pass\n\n    class Inner:\n        def run(self):\n            pass\n"
        "\n\ndef run():\n    pass\n",
        {"A.run": [(2, 3)], "A.Inner.run": [(6, 7)], "A#run": [(2, 3)], "Inner::run": [(6, 7)]},
    ),
    "a.go": (
        "package p\n\ntype T struct{}\ntype U struct{}\n\nfunc (t *T) Get() {}\n\nfunc (u U) Get() {}\n",
        {"T.Get": [(6, 6)], "U.Get": [(8, 8)]},
    ),
    "a.rs": (
        "struct T;\n\nimpl Display for T {\n    fn fmt(&self) {}\n}\n\nimpl Other {\n    fn fmt(&self) {}\n}\n",
        {"T.fmt": [(4, 4)], "Other::fmt": [(8, 8)]},
    ),
    "a.cpp": (
        "namespace ns {\nclass K {\n  void f() {}\n  void g();\n};\nvoid K::g() {}\n}\n"
        "template <class T>\nvoid Other<T>::h() {}\n",
        {"ns::K::f": [(3, 3)], "K#g": [(6, 6)], "Other::h": [(8, 9)]},
    ),
    "a.ts": (
        "class Store {\n  load() {}\n}\nclass Cache {\n  load() {}\n}\n",
        {"Store.load": [(2, 2)], "Cache.load": [(5, 5)]},
    ),
}


ASKED = [(file, asked) for file, (_, wanted) in MEMBERS.items() for asked in wanted]


@pytest.mark.parametrize(("file", "asked"), ASKED)
def test_a_qualified_name_gives_only_the_definitions_in_that_container(tmp_path, file, asked):
    source, wanted = MEMBERS[file]
    (tmp_path / file).write_text(source)
    expected = "".join(block(file, source, *lines) for lines in wanted[asked])
    assert answer(asked, file, cwd=tmp_path) == (0, expected)


def test_a_name_that_is_only_in_other_containers_is_located_on_one_line(tmp_path):
    (tmp_path / "a.py").write_text(MEMBERS["a.py"][0])
    where = "readdef: not found: B.run; found: A.run a.py:2, A.Inner.run a.py:6, run a.py:10\n"
    assert answer("B.run", "a.py", cwd=tmp_path) == (1, where)
    assert answer("A.walk", "a.py", cwd=tmp_path) == (1, "readdef: not found: A.walk\n")


ONE_DEFINITION = (
    "class Upload:\n    def read(self):\n        pass\n\n\ndef protect():\n    pass\n\n\n"
    "class Box:\n    def get_a(self):\n        pass\n"
)


def shown(source, first, last, asked, instead):
    """The block of the one definition of a name, under the header that says what was asked."""
    note = f" (not found: {asked}; showing {instead})\n"
    return block("a.py", source, first, last).replace("\n", note, 1)


@pytest.mark.parametrize(
    ("asked", "instead", "first", "last"),
    [
        ("BoundField.read", "Upload.read", 2, 3),
        ("utils.protect", "protect", 6, 7),
        ("a.Upload.read", "Upload.read", 2, 3),
    ],
)
def test_the_only_definition_of_a_name_that_is_not_where_asked_is_printed(tmp_path, asked, instead, first, last):
    (tmp_path / "a.py").write_text(ONE_DEFINITION)
    line = f"readdef: not found: {asked}; found: {instead} a.py:{first}\n"
    expected = line + shown(ONE_DEFINITION, first, last, asked, instead)
    assert answer(asked, "a.py", cwd=tmp_path) == (1, expected)
    in_file = line.replace(f"not found: {asked}", f"not found: a.py:{asked}")
    assert answer(f"a.py:{asked}", cwd=tmp_path) == (1, in_file + expected[len(line) :])


def test_the_only_definition_of_a_name_is_printed_once_when_asked_for_as_well(tmp_path):
    (tmp_path / "a.py").write_text(ONE_DEFINITION)
    code, out = answer("x.protect", "protect", "a.py", cwd=tmp_path)
    assert code == 0
    assert out == "readdef: not found: x.protect; found: protect a.py:6\n" + shown(
        ONE_DEFINITION, 6, 7, "x.protect", "protect"
    )


def test_a_header_names_each_name_the_definition_is_shown_for(tmp_path):
    (tmp_path / "a.py").write_text(ONE_DEFINITION)
    code, out = answer("x.protect", "y.protect", "a.py", cwd=tmp_path)
    note = " (not found: x.protect; showing protect; not found: y.protect; showing protect)\n"
    assert code == 1 and out.endswith(block("a.py", ONE_DEFINITION, 6, 7).replace("\n", note, 1)), out


# Bar.other comes first in the file, so it is printed after `wanted` only when it ranks below it.
TWO_PLACES = "class Bar:\n    def other(self):\n        pass\n\n\ndef wanted():\n    pass\n"
OTHER, AFTER = "== a.py:2-3 (", "== a.py:6-7\n"


@pytest.mark.parametrize(
    ("args", "other_first"),
    [
        (("Foo.other", "wanted", "a.py"), False),
        (("wanted", "a.py:Foo.other", "a.py"), False),
        (("Foo.other", "wanted", "a.py", "a.py:other"), True),  # asked for in its file too
        (("other", "wanted", "a.py:Foo.other", "a.py"), True),  # asked for by name too
    ],
)
def test_the_only_definition_of_a_name_comes_after_what_was_asked_for(tmp_path, args, other_first):
    (tmp_path / "a.py").write_text(TWO_PLACES)
    _, out = answer(*args, cwd=tmp_path)
    assert OTHER in out and AFTER in out, out
    assert (out.index(OTHER) < out.index(AFTER)) is other_first, out


def test_the_size_limit_leaves_out_the_only_definition_of_a_name_first(tmp_path, monkeypatch):
    method = "".join(f"    {line}\n" for line in of_lines("other", 10).splitlines())
    source = "class Bar:\n" + method + "\n\n" + of_lines("wanted", 10)
    (tmp_path / "a.py").write_text(source)
    code, out = capped("Foo.other", "wanted", "a.py", cwd=tmp_path, cap=900, monkeypatch=monkeypatch)
    assert code == 0 and block("a.py", source, 14, 23) in out and "def other(self):" not in out, out
    assert "found: Bar.other a.py:2" in out and "read next" not in out, out


def test_a_near_suggestion_and_the_only_definition_of_a_name_share_a_header(tmp_path):
    (tmp_path / "a.py").write_text(TWO_PLACES)
    code, out = answer("--near", "Foo.other", "othr", "wanted", "a.py", cwd=tmp_path)
    header = "== a.py:2-3 (not found: Foo.other; showing Bar.other; not found: othr; showing other)\n"
    assert code == 0 and header in out and out.index(header) > out.index(AFTER), out


def test_a_heading_with_the_name_asked_for_is_printed_instead_of_the_only_definition(tmp_path):
    (tmp_path / "a.py").write_text(ONE_DEFINITION)
    (tmp_path / "b.md").write_text("# x.protect\n\ntext\n")
    assert answer("x.protect", "a.py", "b.md", cwd=tmp_path) == (0, "== b.md:1-3\n1:# x.protect\n2:\n3:text\n")


def test_a_file_with_the_name_asked_for_is_printed_instead_of_the_only_definition(tmp_path):
    (tmp_path / "a.py").write_text(ONE_DEFINITION)
    (tmp_path / "x.protect").write_text("text\n")
    code, out = answer("x.protect", "a.py", cwd=tmp_path)
    assert code == 0 and "== x.protect:1-1\n1:text\n" in out and "def protect" not in out, out


def test_a_folder_with_the_name_asked_for_is_printed_instead_only_without_a_path(tmp_path):
    (tmp_path / "a.py").write_text(ONE_DEFINITION)
    (tmp_path / "x.protect").mkdir()
    (tmp_path / "x.protect" / "f.txt").write_text("text\n")
    code, out = answer("x.protect", cwd=tmp_path)
    assert code == 0 and "1:text\n" in out and "def protect" not in out, out
    line = "readdef: not found: x.protect; found: protect a.py:6\n"
    assert answer("x.protect", "a.py", cwd=tmp_path) == (1, line + shown(ONE_DEFINITION, 6, 7, "x.protect", "protect"))


@needs_scripts
def test_a_definition_that_could_not_be_read_counts_as_a_second_one(tmp_path):
    # ast-grep finds both definitions by name and crashes on b.py when it outlines it, so where that one is is unknown.
    (tmp_path / "a.py").write_text("class A:\n    def zzrun(self):\n        pass\n")
    (tmp_path / "b.py").write_text("class B:\n    def zzrun(self):\n        pass  # crash_marker\n")
    die = "if not any('zzrun' in arg for arg in sys.argv[1:-len(targets)]): " + KILLED
    crashing(tmp_path / "bin", tmp_path / "log", die)
    done = readdef("x.zzrun", "a.py", "b.py", cwd=tmp_path, path=tmp_path / "bin")
    assert "readdef: not found: x.zzrun (1 file was not searched); found: A.zzrun a.py:2\n" in done.stdout, done.stdout
    assert "showing" not in done.stdout and "== " not in done.stdout, done.stdout


def test_two_definitions_of_a_name_are_only_located(tmp_path):
    (tmp_path / "a.py").write_text("class A:\n    def run(self):\n        pass\n")
    (tmp_path / "b.py").write_text("def run():\n    pass\n")
    assert answer("x.run", ".", cwd=tmp_path) == (1, "readdef: not found: x.run; found: A.run a.py:2, run b.py:1\n")


def test_a_name_pattern_that_is_not_in_its_class_prints_no_definition(tmp_path):
    (tmp_path / "a.py").write_text(ONE_DEFINITION)
    assert answer("Upload.get_*", "a.py", cwd=tmp_path) == (
        1,
        "readdef: not found: Upload.get_a; found: Box.get_a a.py:11\n",
    )


def test_a_misspelled_member_of_the_wrong_class_prints_no_definition(tmp_path):
    (tmp_path / "a.py").write_text(ONE_DEFINITION)
    code, out = answer("Box.protekt", "a.py", cwd=tmp_path)
    assert (code, "pass" in out) == (1, False), out


def test_the_only_definition_of_a_name_is_printed_however_long_it_is(tmp_path):
    names = ("get_value", "load_config", "parse_args")
    (tmp_path / "a.py").write_text("".join(sized(name, 3_000) for name in names))
    code, out = answer("x.get_value", "x.load_config", "x.parse_args", "a.py", cwd=tmp_path)
    assert code == 1 and out.count("\n== ") == 3, out


def test_a_long_only_definition_of_a_name_leaves_the_candidates_their_characters(tmp_path):
    (tmp_path / "a.py").write_text(sized("protect", 5_000) + sized("get_value", 1_500))
    code, out = answer("x.protect", "get_valuez", "a.py", cwd=tmp_path)
    assert code == 1 and "showing protect" in out and "showing get_value" in out, out


def test_a_definition_longer_than_the_size_limit_is_only_named(tmp_path, monkeypatch):
    long = "class Upload:\n    def read(self):\n" + "".join(f"        x{i} = {i}\n" for i in range(60))
    (tmp_path / "a.py").write_text(long)
    code, out = capped("Field.read", "a.py", cwd=tmp_path, cap=300, monkeypatch=monkeypatch)
    assert code == 1 and out == "readdef: not found: Field.read; found: Upload.read a.py:2\n", out


@pytest.mark.parametrize(
    ("asked", "near"),
    [("runSevrer", "run_server"), ("RunServer", "run_server"), ("run_servers", "run_server"), ("hidden", "_hidden")],
)
def test_a_missing_name_gets_the_nearest_defined_names(tmp_path, asked, near):
    (tmp_path / "a.py").write_text("def run_server():\n    pass\n\n\ndef _hidden():\n    pass\n")
    line = 5 if near == "_hidden" else 1
    source = (tmp_path / "a.py").read_text()
    assert answer(asked, "a.py", cwd=tmp_path) == (
        1,
        "readdef: not found: %s; near: %s a.py:%d\n" % (asked, near, line)
        + guess(block("a.py", source, line, line + 1), asked, near),
    )


@pytest.mark.parametrize(
    ("asked", "near"),
    [
        ("mrege", "merge"),  # two letters of a short name swapped
        ("pus", "push"),
        ("sevrer", "server"),  # swapped across the halves that are searched for
        ("lXad_cache_now", "load_cache_now"),  # one typo in each third of a long name
        ("load_cXche_now", "load_cache_now"),
        ("load_cache_nXw", "load_cache_now"),
        ("load_ccahe_now", "load_cache_now"),
    ],
)
def test_a_name_with_one_typo_gets_the_name_it_means(tmp_path, asked, near):
    names = ["merge", "push", "server", "load_cache_now"]
    (tmp_path / "a.py").write_text("".join(f"def {name}():\n    pass\n" for name in names))
    line = 2 * names.index(near) + 1
    expected = f"readdef: not found: {asked}; near: {near} a.py:{line}\n"
    expected += guess(block("a.py", (tmp_path / "a.py").read_text(), line, line + 1), asked, near)
    assert answer(asked, "a.py", cwd=tmp_path) == (1, expected)


def test_a_name_that_is_used_but_not_defined_gets_three_places_at_most(tmp_path):
    (tmp_path / "a.py").write_text("from os import getcwd\n\ngetcwd()\ngetcwd()\ngetcwd()\n")
    where = "readdef: not found: getcwd; the word is at a.py:1, a.py:3, a.py:4\n"
    assert answer("getcwd", "a.py", cwd=tmp_path) == (1, where)


def functions(*names):
    return "".join(f"def {name}():\n    pass\n" for name in names)


# Words are weighed against all that was found: these make the others rare enough to count.
FILLER = [f"zeta_{letter}" for letter in "abcdefghijklmnopqrstuvwx"]


def test_a_missing_name_gets_the_defined_names_sharing_its_words_the_rarer_first(tmp_path):
    names = ["htConvertFrom", "setTypeConvertToEncoding", "maybeConvertToIntset", "set_other", "set_more"]
    (tmp_path / "a.py").write_text(functions(*names))
    said = "readdef: not found: setTypeConvertFromHT; near: htConvertFrom a.py:1, setTypeConvertToEncoding a.py:3\n"
    assert answer("setTypeConvertFromHT", "a.py", cwd=tmp_path) == (1, said)


def test_names_equal_but_for_case_come_first_however_their_words_split(tmp_path):
    (tmp_path / "a.py").write_text(functions("runserver", "run_fast_server", *FILLER) + "runServer()\n")
    out = answer("runServer", "zeta_omega", "a.py", cwd=tmp_path)[1]
    assert out.startswith("readdef: not found: runServer; near: runserver a.py:1, run_fast_server a.py:3; ")


def test_a_typo_comes_before_the_names_that_only_share_words(tmp_path):
    (tmp_path / "a.py").write_text(functions("load_config_file", "file_of_config", *FILLER))
    out = answer("load_confg_file", "zeta_omega", "a.py", cwd=tmp_path)[1]
    assert out.startswith("readdef: not found: load_confg_file; near: load_config_file a.py:1, file_of_config a.py:3")


def test_words_are_shared_by_code_alone(tmp_path):
    (tmp_path / "a.py").write_text(functions("read_config_of", *FILLER))
    (tmp_path / "b.json").write_text('{"load_config_cache": 1}\n' * 3)
    said = "readdef: not found: load_user_config; near: read_config_of a.py:1\n"
    assert answer("load_user_config", "zeta_omega", ".", cwd=tmp_path)[1].startswith(said)
    assert said.strip() in answer("load_user_config", "zeta_omega", "a.py", "b.json", cwd=tmp_path)[1]


def test_a_cut_word_search_drops_its_names_and_no_other(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.py").write_text(functions("write_text", "read_config_of", *FILLER))
    (tmp_path / "b.py").write_text("x = my_user\n" * 100)
    monkeypatch.chdir(tmp_path)
    module = core()
    args = ["writ_text", "load_user_config", "zeta_omega", "."]
    module.answer(module.Request(args))
    assert "load_user_config; near: read_config_of a.py:3\n" in capsys.readouterr().out
    module.HINT_BYTES = 500
    module.answer(module.Request(args))
    out = capsys.readouterr().out
    assert "writ_text; near: write_text a.py:1\n" in out and "not found: load_user_config\n" in out


def guess(expected, asked, shown):
    head, _, body = expected.partition("\n")
    return f"{head} (not found: {asked}; showing {shown})\n{body}"


def outside(path, source, first, last, name):
    return guess(block(path, source, first, last), name, f"{name}, outside the given paths")


NEAR = "def get_value():\n    return 1\n\n\ndef other():\n    return 2\n"


@pytest.mark.parametrize("args", [("--near", "get_valuez", "a.py"), ("get_valuez", "a.py", "--near")])
def test_near_prints_the_first_suggestion_labelled_wherever_it_stands(tmp_path, args):
    (tmp_path / "a.py").write_text(NEAR)
    said = "readdef: not found: get_valuez; near: get_value a.py:1\n"
    said += guess(block("a.py", NEAR, 1, 2), "get_valuez", "get_value")
    # The one near name is printed with and without --near; only with it does the block count for the exit code.
    assert answer("get_valuez", "a.py", cwd=tmp_path) == (1, said)
    assert answer(*args, cwd=tmp_path) == (0, said)


def test_near_adds_nothing_without_a_suggestion(tmp_path):
    (tmp_path / "a.py").write_text(NEAR)
    args = ("qqqqqq", "other", "a.py")
    assert answer(*args, "--near", cwd=tmp_path) == answer(*args, cwd=tmp_path)


def test_near_prints_a_block_asked_for_once_and_before_the_guesses(tmp_path):
    (tmp_path / "a.py").write_text(NEAR)
    out = answer("get_valuez", "other", "get_vallue", "a.py", "--near", cwd=tmp_path)[1]
    label = "not found: get_valuez; showing get_value; not found: get_vallue; showing get_value"
    assert out.endswith(block("a.py", NEAR, 5, 6) + f"== a.py:1-2 ({label})\n1:def get_value():\n2:    return 1\n")
    out = answer("get_valuez", "get_value", "a.py", "--near", cwd=tmp_path)[1]
    assert out.count("== a.py:1-2") == 1 and out.endswith(guess(block("a.py", NEAR, 1, 2), "get_valuez", "get_value"))


def test_near_prints_the_section_of_a_heading_in_another_case(tmp_path):
    source = "# Setup\n\nbody\n"
    (tmp_path / "a.md").write_text(source)
    out = answer("setup", ".", "--near", cwd=tmp_path)[1]
    assert out.endswith(guess(block("a.md", source, 1, 3), "setup", "Setup"))


def test_near_lists_many_definitions_and_labels_each(tmp_path):
    body = "def many_thing():\n" + "    a = 1\n" * 20
    (tmp_path / "a.py").write_text(body * 15)
    out = answer("many_thingz", ".", "--near", cwd=tmp_path)[1]
    assert "source not printed" in out
    listed = [line for line in out.splitlines() if line.startswith("== ")]
    assert len(listed) == 15
    assert all(line.endswith("(not found: many_thingz; showing many_thing)") for line in listed)


def test_near_leaves_out_a_guess_before_a_block_asked_for(tmp_path, monkeypatch):
    source = functions("get_value") + "def other():\n" + "    x = 1\n" * 30
    (tmp_path / "a.py").write_text(source)
    code, out = capped("get_valuez", "other", "a.py", "--near", cwd=tmp_path, cap=450, monkeypatch=monkeypatch)
    assert code == 0
    assert "== a.py:3-21\n" in out and "1:def get_value" not in out and out.endswith(",1-2\n")


def test_near_is_refused_with_a_pattern_and_can_be_one(tmp_path):
    (tmp_path / "a.py").write_text(NEAR)
    assert answer("-e", "return", "a.py", "--near", cwd=tmp_path) == (2, "readdef: --near does not go with -e\n")
    assert "--near" in answer("-e", "--near", "a.py", cwd=tmp_path)[1]


def test_a_failing_search_for_word_sharing_names_changes_nothing(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.py").write_text(functions("write_text", "read_config_of", *FILLER))
    monkeypatch.chdir(tmp_path)
    module = core()
    real = module.search

    def search(targets, rule_text, names):
        if "read_config_of" in names:
            print("readdef: not searched: a.py (ast-grep crashed)")
            return None
        return real(targets, rule_text, names)

    module.search = search
    assert module.answer(module.Request(["writ_text", "load_user_config", "zeta_omega", "."])) == 1
    out = capsys.readouterr().out
    assert "writ_text; near: write_text a.py:1\n" in out and "crashed" not in out


def test_too_many_distinct_words_suggest_none_by_words(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.py").write_text(functions("read_config_of", *FILLER) + "my_user = 1\nold_user = 2\n")
    monkeypatch.chdir(tmp_path)
    module = core()
    module.WORD_POOL = 1
    module.answer(module.Request(["load_user_config", "zeta_omega", "."]))
    assert "not found: load_user_config\n" in capsys.readouterr().out


def test_ripgrep_is_killed_when_reading_its_words_is_interrupted(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("x = 1\n")
    module = core()
    # The runs of rg that come first, made before the stand-in takes the place of Popen; both are remembered.
    module.CALL.once(module.rg_before_12)()
    module.nested_repositories([str(tmp_path)], None)
    monkeypatch.setattr(module, "bounded", lambda args, *_: [args])  # the same: its walk is made before
    killed = []

    class Rg:
        def __init__(self, *args, **kwargs):
            self.stdout = self.lines()

        def lines(self):
            raise KeyboardInterrupt
            yield

        def kill(self):
            killed.append(True)

        def __enter__(self):
            return self

        def __exit__(self, *error):
            return False

    monkeypatch.setattr(subprocess, "Popen", Rg)
    with pytest.raises(KeyboardInterrupt):
        module.search_words(["load_config"], [str(tmp_path)])
    assert killed


def test_the_sed_call_for_a_binary_file_takes_no_name_as_an_option():
    module = core()
    assert module.binary_lines("-x.py", 1, 2).endswith("sed -n '1,2p' ./-x.py")


def test_a_listed_function_of_a_binary_file_names_a_call_that_prints_it(tmp_path):
    body = "def long_one():\n" + "    wanted = 1\n" * 300
    (tmp_path / "a.py").write_bytes(body.encode() + b"    y = '\0'\n")
    out = answer("-e", "wanted", "a.py", cwd=tmp_path)[1]
    assert "FILE:A-B" not in out and "read them with sed -n '1,302p' a.py\n" in out


def test_a_line_of_an_unparsed_file_is_printed_cut_and_noted_once(tmp_path):
    (tmp_path / "a.lua").write_text("x" * 5000 + "\ny\n")
    out = answer("a.lua:2,1", cwd=tmp_path)[1]
    assert "1:" + "x" * 200 + " [cut]\n" in out and out.count("is not parsed") == 1
    assert "x" * 5000 in answer("a.lua:1-2", cwd=tmp_path)[1]


@pytest.mark.parametrize("comment", ["// a \\\n   b\n", "/* a\n*/\n", "/* a */ // b\n\n"])
def test_a_comment_whose_last_line_does_not_look_like_one_is_still_printed(tmp_path, comment):
    (tmp_path / "a.c").write_text(f"int x;\n{comment}int wanted(void) {{ return 0; }}\n")
    assert "2:" in answer("wanted", "a.c", cwd=tmp_path)[1]


def test_a_name_that_a_macro_pastes_together_gets_the_places_of_the_word(tmp_path):
    (tmp_path / "a.c").write_text(
        "#define MAKE_GETTER(f) int get_##f(void) { return 0; }\nMAKE_GETTER(width)\nint x = get_width;\n"
    )
    out = answer("get_width", "a.c", cwd=tmp_path)[1]
    assert "made by" not in out and "the word is at a.c:3" in out


UNREAD_HINT = "; in files of a type readdef does not read: "


def test_a_miss_names_the_files_with_the_word_in_a_language_that_is_not_read(tmp_path):
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "a.rb").write_text("def bar\nend\n")
    (tmp_path / "p" / "b.PHP").write_text("<?php function bar() {}\n")
    (tmp_path / "p" / "c.lua").write_text("function bar() end\n")
    expected = "readdef: not found: bar" + UNREAD_HINT + "p/a.rb, p/b.PHP, p/c.lua\n"
    lines = "p/a.rb:1:def bar\np/b.PHP:1:<?php function bar() {}\np/c.lua:1:function bar() end\n"
    assert answer("bar", "p", cwd=tmp_path) == (0, expected + lines)
    (tmp_path / "p" / "d").write_text("#!/usr/bin/env ruby\ndef bar; end\n")
    (tmp_path / "p" / "e.swift").write_text("func bar() {}\n")
    lines += "p/d:2:def bar; end\np/e.swift:1:func bar() {}\n"
    assert answer("bar", "p", cwd=tmp_path) == (0, expected.replace("\n", " and 2 more\n") + lines)


def test_a_miss_says_both_where_the_word_is_and_which_files_are_not_read(tmp_path):
    (tmp_path / "a.py").write_text("bar()\n")
    (tmp_path / "d").write_text("#!/usr/bin/env ruby\ndef bar; end\n")
    (tmp_path / "s").write_text("#!/usr/bin/env python3\nbar()\n")
    expected = "readdef: not found: bar; the word is at a.py:1, s:2" + UNREAD_HINT + "d\n"
    assert answer("bar", cwd=tmp_path) == (0, expected + "d:2:def bar; end\n")


def test_a_miss_names_no_text_or_data_file_and_no_ignored_one(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".gitignore").write_text("ig.rb\n")
    for file in (
        "a.json",
        "b.yaml",
        "c.yml",
        "d.lock",
        "e.txt",
        "f.md",
        "g.toml",
        "h.csv",
        "i.log",
        "LICENSE",
        "ig.rb",
    ):
        (tmp_path / file).write_text("bar\n")
    (tmp_path / "l.rb").write_text("Bar barn\n")  # not the word
    assert answer("bar", cwd=tmp_path) == (1, "readdef: not found: bar\n")


def test_a_name_that_is_found_names_no_other_file(tmp_path):
    (tmp_path / "a.py").write_bytes(DEFINITION)
    (tmp_path / "a.rb").write_text("def plain\nend\n")
    assert answer("plain", cwd=tmp_path) == (0, block("a.py", DEFINITION.decode(), 1, 2))


def test_a_named_file_of_a_type_that_is_not_read_is_reported_once(tmp_path):
    (tmp_path / "a.rb").write_text("def bar\nend\n")
    expected = "readdef: not searched: a.rb (file type not covered)\nreaddef: not found: bar; the word is at a.rb:1\n"
    assert answer("bar", "a.rb", cwd=tmp_path) == (0, expected + "a.rb:1:def bar\n")
    dotted = expected.replace(" a.rb", " ./a.rb") + "./a.rb:1:def bar\n"
    assert answer("bar", "./a.rb", cwd=tmp_path) == (0, dotted)


@pytest.mark.parametrize(
    ("cwd", "args", "place"),
    [
        (".", ("wanted", "sub"), "other/b.py:1"),
        (".", ("wanted", "sub/a.py"), "other/b.py:1"),
        ("sub", ("wanted", "."), "../other/b.py:1"),
        ("sub", ("wanted", "a.py"), "../other/b.py:1"),
    ],
)
def test_a_name_that_is_defined_outside_the_paths_is_named_with_its_place(tmp_path, cwd, args, place):
    repository_of(tmp_path, {"sub/a.py": "wanted()\n", "other/b.py": WANTED})
    said = "readdef: not found: wanted; defined at %s (outside the given paths)\n" % place
    said += outside(place.partition(":")[0], WANTED, 1, 2, "wanted")
    assert answer(*args, cwd=tmp_path / cwd) == (1, said)


def test_three_places_are_named_functions_before_variables(tmp_path):
    files = {"sub/a.py": "", "other/a.py": "wanted = 1\n", ".gitignore": "ignored.py\n", "ignored.py": WANTED}
    files |= {"other/%s.py" % n: WANTED for n in "bcde"}
    repository_of(tmp_path, files)
    places = "other/b.py:1, other/c.py:1, other/d.py:1"
    said = f"readdef: not found: wanted; defined at {places} (outside the given paths)\n"
    assert answer("wanted", "sub", cwd=tmp_path) == (1, said)


def test_the_place_of_a_method_that_is_not_found_names_it_without_the_container(tmp_path):
    repository_of(tmp_path, {"sub/a.py": "", "other/b.py": WANTED})
    said = "readdef: not found: C.wanted; wanted defined at other/b.py:1 (outside the given paths)\n"
    assert answer("C.wanted", "sub", cwd=tmp_path) == (1, said)


@pytest.mark.parametrize(
    "files",
    [
        {"other/b.py": "wanted()\n"},  # only the word
        {".gitignore": "other/\n", "other/b.py": WANTED},
    ],
)
def test_a_miss_names_no_place_when_the_repository_has_none_to_show(tmp_path, files):
    repository_of(tmp_path, {"sub/a.py": "", **files})
    assert answer("wanted", "sub", cwd=tmp_path) == (1, "readdef: not found: wanted\n")


def test_a_miss_searches_nothing_more_without_a_path(tmp_path):
    repository_of(tmp_path, {"sub/a.py": "", "other/b.py": WANTED})
    assert answer("wanted", cwd=tmp_path / "sub") == (1, "readdef: not found: wanted\n")


def plain_folder(folder, files):
    for name, source in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(source)


def test_outside_a_repository_a_miss_names_the_place_in_the_working_folder(tmp_path):
    plain_folder(tmp_path, {"src/core.py": "wanted()\nother()\n", "src/options.py": "\n" + WANTED})
    plain_folder(tmp_path, {"lib/b.py": "def other():\n    pass\n"})
    said = "readdef: not found: wanted; defined at src/options.py:2 (outside the given paths)\n"
    shown = outside("src/options.py", "\n" + WANTED, 2, 3, "wanted")
    assert answer("wanted", "src/core.py", cwd=tmp_path) == (1, said + shown)
    # also when the file that defines it is named for a range only
    _, out = answer("wanted", "other", "src/options.py:1-1", "src/core.py", cwd=tmp_path)
    assert said in out
    assert "readdef: not found: other; defined at lib/b.py:1 (outside the given paths)\n" in out


@pytest.mark.parametrize("cwd", [".", "work"])
def test_outside_a_repository_a_miss_searches_no_home_folder_nor_one_that_holds_it(tmp_path, monkeypatch, cwd):
    plain_folder(tmp_path, {"work/a.py": "", "work/b.py": WANTED})
    monkeypatch.setenv("HOME", str(tmp_path / "work"))
    assert answer("wanted", "a.py" if cwd == "work" else "work/a.py", cwd=tmp_path / cwd) == (
        1,
        "readdef: not found: wanted\n",
    )


def test_a_miss_searches_no_folder_that_holds_a_path_outside_the_working_folder(tmp_path):
    plain_folder(tmp_path, {"there/a.py": "", "there/b.py": WANTED, "here/c.py": ""})
    assert answer("wanted", "../there/a.py", cwd=tmp_path / "here") == (1, "readdef: not found: wanted\n")


# A file whose name is not UTF-8: the call ends as any other, with what the other file gives.
@pytest.mark.skipif(sys.platform != "linux", reason="needs a file name that is not UTF-8")
@pytest.mark.parametrize(
    "asked",
    [("plain", b"b\xe9.py"), ("plain", b"b\xe9.py:1"), ("plain", b"b\xe9.md:1"), ("plain", b"b\xe9.md:99")],
)
def test_no_message_about_a_name_that_is_not_utf8_ends_in_a_traceback(tmp_path, asked):
    (tmp_path / os.fsdecode(b"b\xe9.py")).write_bytes(DEFINITION)
    (tmp_path / os.fsdecode(b"b\xe9.md")).write_text("text\nmore\n")
    (tmp_path / "mid.py").write_bytes(DEFINITION)
    done = readdef(*map(os.fsdecode, asked), "mid.py", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, ""), done.stdout
    assert "b\ufffd." in done.stdout and block("mid.py", DEFINITION.decode(), 1, 2) in done.stdout


def test_a_very_long_name_leaves_the_suggestions_for_the_others(tmp_path):
    long = "load_" * 600
    (tmp_path / "a.py").write_text("def parse_config():\n    pass\n\n\n# " + long + "\n")
    said = "readdef: not found: parse_confg; near: parse_config a.py:1\n"
    said += f"readdef: not found: {long}; the word is at a.py:5\n"
    said += guess(block("a.py", (tmp_path / "a.py").read_text(), 1, 2), "parse_confg", "parse_config")
    assert answer("parse_confg," + long, "a.py", cwd=tmp_path) == (1, said)


def test_two_near_names_are_only_listed_and_two_definitions_outside_are_printed(tmp_path):
    source = "def get_value():\n    return 1\n"
    repository_of(tmp_path, {"sub/a.py": source, "sub/b.py": source, "one/c.py": WANTED, "two/d.py": WANTED})
    code, out = answer("get_valuez", "sub", cwd=tmp_path)
    assert code == 1 and "near: get_value " in out and "\n== " not in out, out
    code, out = answer("wanted", "sub", cwd=tmp_path)
    assert code == 1 and "one/c.py:1" in out and "two/d.py:1" in out, out
    for file in ("one/c.py", "two/d.py"):
        assert f"== {file}:1-2 (not found: wanted; showing wanted, outside the given paths)\n1:def wanted():\n" in out


def sized(name, chars):
    """A function `name` whose source is `chars` characters, line ends counted."""
    head = f"def {name}():\n    # "
    tail = "\n    pass\n"
    return head + "x" * (chars - len(head) - len(tail)) + tail


def printed_as(name, asked, first, chars):
    """sized() whose block as printed, header and line numbers counted, is `chars` characters, for `asked`."""
    header = f"== a.py:{first}-{first + 2} (not found: {asked}; showing {name})\n"
    numbers = sum(len(f"{i}:") for i in range(first, first + 3))
    return sized(name, chars - len(header) - numbers)


def test_a_sole_candidate_of_a_crlf_file_is_counted_as_it_is_printed(tmp_path):
    source = printed_as("get_value", "get_valuez", 1, 2_000)
    (tmp_path / "a.py").write_bytes(source.replace("\n", "\r\n").encode())
    code, out = answer("get_valuez", "a.py", cwd=tmp_path)
    assert code == 1 and "(not found: get_valuez; showing get_value)" in out, out


def test_a_sole_candidate_is_printed_up_to_2000_characters(tmp_path):
    source = printed_as("get_value", "get_valuez", 1, 2_000) + printed_as("load_config", "load_confg", 4, 2_001)
    (tmp_path / "a.py").write_text(source)
    code, out = answer("get_valuez", "a.py", cwd=tmp_path)
    assert code == 1 and "(not found: get_valuez; showing get_value)" in out, out
    code, out = answer("load_confg", "a.py", cwd=tmp_path)
    assert code == 1 and "\n== " not in out, out
    assert "load_config a.py:" in out  # what was not printed is still named


def test_sole_candidates_are_printed_up_to_4000_characters_of_one_call(tmp_path):
    names = ("get_value", "load_config", "parse_args")
    (tmp_path / "a.py").write_text("".join(sized(name, 1_500) for name in names))
    code, out = answer("get_valuez", "load_confg", "parse_argz", "a.py", cwd=tmp_path)
    assert code == 1 and out.count("\n== ") == 2, out
    assert "showing parse_args" not in out and "near: parse_args" in out


def test_a_file_and_name_that_misses_gets_the_sole_candidate_of_that_file(tmp_path):
    (tmp_path / "a.py").write_text(NEAR)
    code, out = answer("a.py:get_valuez", cwd=tmp_path)
    assert code == 1 and guess(block("a.py", NEAR, 1, 2), "get_valuez", "get_value") in out, out


def test_a_member_asked_of_a_class_gets_no_definition_from_outside_the_paths(tmp_path):
    repository_of(tmp_path, {"sub/a.py": "class Foo:\n    pass\n", "other/b.py": WANTED})
    code, out = answer("Foo.wanted", "sub", cwd=tmp_path)
    assert code == 1 and "\n== " not in out, out


def test_a_sole_candidate_beside_a_found_name_keeps_the_exit_code_and_comes_after_it(tmp_path):
    (tmp_path / "a.py").write_text(NEAR)
    code, out = answer("get_valuez", "other", "a.py", cwd=tmp_path)
    assert code == 0, out
    assert out.index("== a.py:5-6\n") < out.index("== a.py:1-2 (not found: get_valuez")


def shared_header(out):
    """The header of a block shown for several requests, and how many of them it names or counts."""
    (header,) = [line for line in out.splitlines() if line.startswith("== ")]
    left_out = re.search(r"; and (\d+) more\)", header)
    return header, header.count("not found: ") + (int(left_out[1]) if left_out else 0)


def test_the_header_of_a_definition_shared_by_many_requests_is_bounded(tmp_path):
    (tmp_path / "a.py").write_text("class Upload:\n    def read(self):\n        pass\n")
    code, out = answer(*(f"Container{n}.read" for n in range(200)), "a.py", cwd=tmp_path)
    header, requests = shared_header(out)
    assert code == 1 and requests == 200 and len(header) <= 300, (len(header), header)


@pytest.mark.parametrize("chars", [1_850, 1_960, 2_000])
def test_a_shared_header_stays_within_the_2000_characters_of_a_block(tmp_path, chars):
    (tmp_path / "a.py").write_text(printed_as("get_value", "get_valuez", 1, chars))
    out = answer("get_valuez", *(f"get_value{letter}" for letter in "abcdefgh"), "a.py", cwd=tmp_path)[1]
    assert "(not found: get_valuez; showing get_value" in out, out
    assert len(out[out.index("== ") :]) <= 2_000, out


def test_a_shared_header_names_a_request_that_just_fits(tmp_path):
    added = "; not found: get_valuey; showing get_value"
    (tmp_path / "a.py").write_text(printed_as("get_value", "get_valuez", 1, 2_000 - len(added)))
    out = answer("get_valuez", "get_valuey", "a.py", cwd=tmp_path)[1]
    assert f"(not found: get_valuez; showing get_value{added})" in out, out


@pytest.mark.parametrize(
    ("names", "chars"),
    [(("get_value", "load_config"), 1_850), (("get_value", "load_config", "parse_table"), 1_220)],
    ids=["two-blocks", "three-blocks"],
)
def test_shared_headers_stay_within_the_4000_characters_of_one_call(tmp_path, names, chars):
    (tmp_path / "a.py").write_text("".join(sized(name, chars) for name in names))
    asked = [f"{name}{letter}" for name in names for letter in "abcdef"]
    out = answer(*asked, "a.py", cwd=tmp_path)[1]
    assert out.count("\n== ") == len(names), out
    assert len(out[out.index("== ") :]) <= 4_000, len(out)


@pytest.mark.parametrize(
    "args",
    [
        ("-e", "get_valuez|get_vallue"),
        ("--callers", "get_valuez", "get_vallue"),
        ("--call-lines", "get_valuez,get_vallue"),
        ("a.py:get_valuez", "get_vallue"),  # two lookups reach the definition
    ],
)
def test_the_only_candidate_of_several_names_is_printed_once_and_names_them(tmp_path, args):
    (tmp_path / "a.py").write_text(NEAR)
    out = answer(*args, "a.py", cwd=tmp_path)[1]
    assert "get_vallue; near: get_value" in out, out
    assert out.count("\n== a.py:1-2") == 1, out
    (header,) = [line for line in out.splitlines() if line.startswith("== ")]
    assert all(f"not found: {name}; showing get_value" in header for name in ("get_valuez", "get_vallue")), header


CALLS_HELPER = "def get_value(x):\n    return helper(x)\n\n\ndef helper(x):\n    return x\n"


@pytest.mark.parametrize(
    "args",
    [
        ("get_value", "--callers", "get_valuez"),  # printed for its name
        ("a.py:1-6", "get_valuez"),  # within lines asked for
        ("get_valuez", "--callers", "helper"),  # the candidate comes first and is also the block with the call
        ("--callers", "get_valuez,helper"),
    ],
)
def test_a_definition_already_printed_is_not_printed_again_as_a_candidate(tmp_path, args):
    (tmp_path / "a.py").write_text(CALLS_HELPER)
    code, out = answer(*args, "a.py", cwd=tmp_path)
    # The definition was asked for in each, so the call succeeded.
    assert code == 0 and out.count("return helper(x)") == 1, out


def test_a_large_definition_asked_for_keeps_the_name_of_a_request_that_shares_it(tmp_path):
    (tmp_path / "a.py").write_text(of_lines("protect", 60))
    code, out = answer("protect", "x.protect", "a.py", cwd=tmp_path)
    assert code == 0 and "== a.py:1-60 (not found: x.protect; showing protect)\n" in out, out[:600]


ASKED = (
    "def first():\n    return helper()\n\n\ndef helper():\n    return 1\n\n\n"
    "class Other:\n    def protect(self):\n        pass\n"
)
NAMED = "readdef: not found: x.protect; found: Other.protect a.py:10\n"


def test_a_call_for_names_alone_prints_the_only_definition_last(tmp_path):
    (tmp_path / "a.py").write_text(ASKED)
    code, out = answer("x.protect", "first", "a.py", cwd=tmp_path)
    assert code == 0 and NAMED in out, out
    assert out.index("== a.py:1-2") < out.index("== a.py:10-11 (not found: x.protect; showing Other.protect)"), out


@pytest.mark.parametrize(
    ("args", "words"),
    [
        (("first", "a.py:5"), {}),
        (("first", "a.py:5-6"), {}),
        (("first", "a.py", "5", "6"), {}),
        (("first", "--head", "2", "a.py"), {}),
        (("first", "a.py", "--callers", "helper"), {}),
        (("first", "a.py"), {"pattern": ["-e", "return", "a.py"]}),
        (("first", "a.py"), {"outline": ["a.py"]}),
        (("first", "a.py"), {"calls": ["helper", "a.py"]}),
    ],
)
def test_a_call_for_more_than_names_only_names_that_definition(tmp_path, args, words):
    (tmp_path / "a.py").write_text(ASKED)
    code, out = answer("x.protect", *args, cwd=tmp_path, **words)
    expected, without = answer(*args, cwd=tmp_path, **words)
    assert NAMED in out and "showing" not in out, out
    assert (code, out.replace(NAMED, "")) == (expected, without), out


def test_that_definition_takes_only_the_room_the_asked_ones_leave(tmp_path, monkeypatch):
    """A method that never fits stands for the output without it: the small one only adds to that."""
    asked = "".join(f"def {name}():\n" + "    pass\n" * 30 + "\n\n" for name in ("first", "last"))
    for folder, rows in (("small", 10), ("huge", 5_000)):
        write(tmp_path / folder, {"a.py": asked + "class Other:\n    def protect(self):\n" + "        pass\n" * rows})
    added = 0
    for cap in range(150, 1_500, 25):
        monkeypatch.setenv("READDEF_MAX_CHARS", str(cap))
        args = ("x.protect", "first", "last", "a.py")
        out = answer(*args, cwd=tmp_path / "small")[1]
        without = answer(*args, cwd=tmp_path / "huge")[1]
        assert "showing" not in without and out.startswith(without), (cap, out, without)
        assert len(out) <= cap or out == without, (cap, out)
        added += out != without
    assert added


def test_that_definition_repeats_no_line_that_is_printed(tmp_path):
    source = "class Other:\n    def protect(self):\n        def inner():\n            pass\n"
    (tmp_path / "a.py").write_text(source)
    code, out = answer("x.protect", "inner", "a.py", cwd=tmp_path)
    assert code == 0 and "found: Other.protect a.py:2" in out and out.count("def inner") == 1, out


@pytest.mark.parametrize(
    ("beside", "kept"),
    [
        ({"outline": ["big.py"], "style": "signatures"}, r"^\d+-\d+ def f\d+"),
        ({"pattern": "needle", "style": "names", "paths": ["big.py", "a.py"]}, r"^big\.py:\d+:"),
    ],
)
def test_the_block_of_a_guess_takes_no_room_from_an_outline_or_hits(tmp_path, beside, kept):
    big = "".join(f"def f{i}(first_argument, second_argument):\n    return needle\n\n\n" for i in range(1500))
    write(tmp_path, {"big.py": big, "a.py": NEAR})
    client = Client(SERVER, tmp_path)
    try:
        plain = client.call(beside)[0]
        text = client.call({**beside, "names": ["get_valuez"]})[0]
    finally:
        client.close()
    assert "near: get_value" in text, text
    # Only the not-found line takes room of its own: the guess is printed in what is left over.
    lost = len(re.findall(kept, plain, re.M)) - len(re.findall(kept, text, re.M))
    assert lost <= 2, (lost, text[:300])


def test_a_guess_beside_an_outline_comes_last(tmp_path):
    write(tmp_path, {"a.py": NEAR})
    client = Client(SERVER, tmp_path)
    try:
        text, failed = client.call({"names": ["get_valuez"], "outline": ["a.py"]})
    finally:
        client.close()
    assert not failed and text.index("--- outline ---") < text.index("showing get_value"), text


def test_a_guess_printed_last_leaves_the_exit_code_of_the_rest(tmp_path):
    """The outline makes the call succeed, also when the block after it is much longer than it."""
    write(tmp_path, {"a.py": "def protect(self):\n" + "    pass\n" * 60, "b.py": "def first():\n    pass\n"})
    code, out = answer("protct", "a.py", cwd=tmp_path, outline=["b.py"])
    assert code == 0 and "showing protect" in out and out.index("first") < out.index("showing protect"), out
