"""readdef: names that are not found."""

import os
import runpy
import subprocess
import sys

import pytest
from helpers import CORE, DEFINITION, WANTED, answer, block, capped, readdef, repository_of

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


@pytest.mark.parametrize(
    ("asked", "near"),
    [("runSevrer", "run_server"), ("RunServer", "run_server"), ("run_servers", "run_server"), ("hidden", "_hidden")],
)
def test_a_missing_name_gets_the_nearest_defined_names(tmp_path, asked, near):
    (tmp_path / "a.py").write_text("def run_server():\n    pass\n\n\ndef _hidden():\n    pass\n")
    line = 5 if near == "_hidden" else 1
    assert answer(asked, "a.py", cwd=tmp_path) == (
        1,
        "readdef: not found: %s; near: %s a.py:%d\ntip: readdef %s a.py\n" % (asked, near, line, near),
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
    expected = f"readdef: not found: {asked}; near: {near} a.py:{line}\ntip: readdef {near} a.py\n"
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
    said = (
        "readdef: not found: setTypeConvertFromHT; near: htConvertFrom a.py:1, setTypeConvertToEncoding a.py:3\n"
        "tip: readdef htConvertFrom a.py\n"
    )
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
    core = runpy.run_path(str(CORE))
    args = ["writ_text", "load_user_config", "zeta_omega", "."]
    core["answer"](args)
    assert "load_user_config; near: read_config_of a.py:3\n" in capsys.readouterr().out
    core["answer"].__globals__["HINT_BYTES"] = 500
    core["answer"](args)
    out = capsys.readouterr().out
    assert "writ_text; near: write_text a.py:1\n" in out and "not found: load_user_config\n" in out


def guess(expected, asked, shown):
    head, _, body = expected.partition("\n")
    return f"{head} (not found: {asked}; showing {shown})\n{body}"


NEAR = "def get_value():\n    return 1\n\n\ndef other():\n    return 2\n"


@pytest.mark.parametrize("args", [("--near", "get_valuez", "a.py"), ("get_valuez", "a.py", "--near")])
def test_near_prints_the_first_suggestion_labelled_wherever_it_stands(tmp_path, args):
    (tmp_path / "a.py").write_text(NEAR)
    code, plain = answer("get_valuez", "a.py", cwd=tmp_path)
    # Without --near the misspelled name gets a tip with the full command; with it the suggestion is printed.
    tip_line = "tip: readdef get_value a.py\n"
    assert plain.endswith(tip_line)
    body = plain[: -len(tip_line)]
    assert code == 1  # without --near nothing useful is printed; with it the suggested definition is
    assert answer(*args, cwd=tmp_path) == (0, body + guess(block("a.py", NEAR, 1, 2), "get_valuez", "get_value"))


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
    assert "== a.py:3-33\n" in out and "1:def get_value" not in out and out.endswith(",1-2\n")


def test_near_is_refused_with_a_pattern_and_can_be_one(tmp_path):
    (tmp_path / "a.py").write_text(NEAR)
    assert answer("-e", "return", "a.py", "--near", cwd=tmp_path) == (2, "readdef: --near does not go with -e\n")
    assert "--near" in answer("-e", "--near", "a.py", cwd=tmp_path)[1]


def test_a_failing_search_for_word_sharing_names_changes_nothing(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.py").write_text(functions("write_text", "read_config_of", *FILLER))
    monkeypatch.chdir(tmp_path)
    core = runpy.run_path(str(CORE))
    real = core["search"]

    def search(targets, rule_text, names):
        if "read_config_of" in names:
            print("readdef: not searched: a.py (ast-grep crashed)")
            return None
        return real(targets, rule_text, names)

    core["answer"].__globals__["search"] = search
    assert core["answer"](["writ_text", "load_user_config", "zeta_omega", "."]) == 1
    out = capsys.readouterr().out
    assert "writ_text; near: write_text a.py:1\n" in out and "crashed" not in out


def test_too_many_distinct_words_suggest_none_by_words(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.py").write_text(functions("read_config_of", *FILLER) + "my_user = 1\nold_user = 2\n")
    monkeypatch.chdir(tmp_path)
    core = runpy.run_path(str(CORE))
    core["answer"].__globals__["WORD_POOL"] = 1
    core["answer"](["load_user_config", "zeta_omega", "."])
    assert "not found: load_user_config\n" in capsys.readouterr().out


def test_ripgrep_is_killed_when_reading_its_words_is_interrupted(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("x = 1\n")
    core = runpy.run_path(str(CORE))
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
        core["search_words"](["load_config"], [str(tmp_path)])
    assert killed


def test_the_sed_call_for_a_binary_file_takes_no_name_as_an_option():
    core = runpy.run_path(str(CORE))
    assert core["binary_lines"]("-x.py", 1, 2).endswith("sed -n '1,2p' ./-x.py")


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
    assert answer("wanted", "src/core.py", cwd=tmp_path) == (1, said)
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
    assert answer("parse_confg," + long, "a.py", cwd=tmp_path) == (1, said)
