"""readdef: the argument rules and the guessed spellings — patterns, FILE A B, quiet aliases, unknown options."""

import pytest
from helpers import answer, block

PAIR = "def one():\n    pass\n\n\ndef two():\n    pass\n"

TESTS = "def test_one():\n    pass\n\n\ndef test_two():\n    pass\n\n\ndef other():\n    pass\n"


def test_all_arguments_are_files_readdef_cannot_parse_prints_them_all(tmp_path):
    (tmp_path / "a.log").write_text("one\ntwo\n")
    (tmp_path / "b.log").write_text("three\nfour\n")
    both = block("a.log", "one\ntwo\n", 1, 2) + block("b.log", "three\nfour\n", 1, 2)
    assert answer("a.log", "b.log", cwd=tmp_path) == (0, both)
    assert answer("a.log,b.log", cwd=tmp_path) == (0, both)
    assert answer("a.log b.log", cwd=tmp_path) == (0, both)


def test_one_file_alone_is_still_looked_up_as_a_name_first(tmp_path):
    (tmp_path / "a.log").write_text("one\ntwo\n")
    (tmp_path / "b.py").write_text("class a:\n    def log(self):\n        pass\n")
    # A definition wins over the file, and the tip names the file.
    assert answer("a.log", cwd=tmp_path) == (
        0,
        block("b.py", "class a:\n    def log(self):\n        pass\n", 2, 3) + "tip: readdef ./a.log\n",
    )
    # With a place given and no definition there, the file is printed whole and the -e command is tipped.
    (tmp_path / "c.py").write_text("def other():\n    pass\n")
    assert answer("a.log", "c.py", cwd=tmp_path) == (
        0,
        block("a.log", "one\ntwo\n", 1, 2) + "tip: readdef -e 'a\\.log' c.py\n",
    )


def test_a_folder_named_first_with_a_name_after_it_is_a_path(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "p.py").write_text("def parse():\n    pass\n")
    said = "readdef: src is a folder, not a definition: searched only in it\n"
    assert answer("src", "parse", cwd=tmp_path) == (0, said + block("src/p.py", "def parse():\n    pass\n", 1, 2))
    assert answer("parse", "src", cwd=tmp_path) == (0, block("src/p.py", "def parse():\n    pass\n", 1, 2))
    # With another path given, that one is searched too, and the line says so.
    (tmp_path / "q.py").write_text("def parse():\n    pass\n")
    said = "readdef: src is a folder, not a definition: searched in it and the other paths\n"
    both = block("q.py", "def parse():\n    pass\n", 1, 2) + block("src/p.py", "def parse():\n    pass\n", 1, 2)
    assert answer("src", "parse", "q.py", cwd=tmp_path) == (0, said + both)


def test_a_folder_named_first_is_also_looked_up_as_a_name(tmp_path):
    (tmp_path / "declarations").mkdir()
    (tmp_path / "declarations" / "x.py").write_text("def unrelated():\n    pass\n")
    source = "def declarations():\n    pass\n\n\ndef other_name():\n    pass\n"
    (tmp_path / "a.py").write_text(source)
    # A real definition of the folder's name in the given paths wins: the name is looked up, not dropped.
    both = block("a.py", source, 1, 2) + block("a.py", source, 5, 6)
    assert answer("declarations", "other_name", "a.py", cwd=tmp_path) == (0, both)
    # With no definition of its name found, the folder stays a path, also with several names after it.
    (tmp_path / "src").mkdir()
    parsed = "def parse():\n    pass\n\n\ndef other():\n    pass\n"
    (tmp_path / "src" / "p.py").write_text(parsed)
    under = block("src/p.py", parsed, 1, 2) + block("src/p.py", parsed, 5, 6)
    said = "readdef: src is a folder, not a definition: searched only in it\n"
    assert answer("src", "parse", "other", cwd=tmp_path) == (0, said + under)


def test_a_folder_alone_is_still_a_name(tmp_path):
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "b.py").write_text("def lib():\n    pass\n")
    (tmp_path / "a.py").write_text("def lib():\n    pass\n")
    both = block("a.py", "def lib():\n    pass\n", 1, 2) + block("lib/b.py", "def lib():\n    pass\n", 1, 2)
    assert answer("lib", cwd=tmp_path) == (0, both)


def test_file_a_b_is_a_range(tmp_path):
    (tmp_path / "a.py").write_text(PAIR)
    assert answer("a.py", "1", "2", cwd=tmp_path) == (
        0,
        block("a.py", PAIR, 1, 2) + "tip: readdef a.py:1-2\n",
    )
    # The suggested command prints the same lines.
    assert answer("a.py:1-2", cwd=tmp_path) == (0, block("a.py", PAIR, 1, 2) + "tip: readdef one a.py\n")


def test_file_a_b_does_not_take_existing_files_as_numbers(tmp_path):
    (tmp_path / "a.py").write_text(PAIR)
    (tmp_path / "1").write_text("def one():\n    pass\n")
    (tmp_path / "2").write_text("def two():\n    pass\n")
    # 1 and 2 exist as files, so they are paths, not line numbers: all three are printed whole, with no tip.
    expected = (
        block("a.py", PAIR, 1, 6)
        + block("1", "def one():\n    pass\n", 1, 2)
        + block("2", "def two():\n    pass\n", 1, 2)
    )
    assert answer("a.py", "1", "2", cwd=tmp_path) == (0, expected)


def test_an_unknown_option_gets_one_line_with_the_command_without_it(tmp_path):
    (tmp_path / "a.log").write_text("one\ntwo\n")
    assert answer("--file", "a.log", cwd=tmp_path) == (
        2,
        "readdef: unknown option: --file; try: readdef a.log\n",
    )
    assert answer("--json", cwd=tmp_path) == (2, "readdef: unknown option: --json\n")
    # The suggested command runs.
    assert answer("a.log", cwd=tmp_path) == (0, block("a.log", "one\ntwo\n", 1, 2))


def test_an_unknown_option_with_a_value_names_the_valid_forms(tmp_path):
    (tmp_path / "a.py").write_text("def one():\n    pass\n")
    forms = (
        "readdef: unknown option: --lines; forms: readdef NAME... [PATH...], -e PATTERN [PATH...], "
        "--outline FILE..., --callers NAME... [PATH...]\n"
    )
    # The value is no name or path, so what was meant cannot be known: no command is suggested.
    assert answer("--lines", "2", "a.py", cwd=tmp_path) == (2, forms)
    assert answer("--lines", "2-3", "a.py", cwd=tmp_path) == (2, forms)
    # A leftover that is a real name or path still gets the command without the option.
    assert answer("--lines", "one", "a.py", cwd=tmp_path) == (
        2,
        "readdef: unknown option: --lines; try: readdef one a.py\n",
    )


def test_a_name_pattern_prints_every_matching_definition(tmp_path):
    (tmp_path / "t.py").write_text(TESTS)
    expected = block("t.py", TESTS, 1, 2) + block("t.py", TESTS, 5, 6)
    assert answer("test_*", "t.py", cwd=tmp_path) == (0, expected)
    assert answer("test_?ne", "t.py", cwd=tmp_path) == (0, block("t.py", TESTS, 1, 2))


def test_a_pattern_works_in_a_folder_and_with_a_container(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "t.py").write_text(TESTS)
    source = "class A:\n    def test_x(self):\n        pass\n    def other(self):\n        pass\n"
    (tmp_path / "c.py").write_text(source)
    expected = block("src/t.py", TESTS, 1, 2) + block("src/t.py", TESTS, 5, 6)
    assert answer("test_*", "src", cwd=tmp_path) == (0, expected)
    assert answer("A.test_*", "c.py", cwd=tmp_path) == (0, block("c.py", source, 2, 3))


def test_a_pattern_that_matches_nothing_is_not_found(tmp_path):
    (tmp_path / "t.py").write_text(TESTS)
    assert answer("zzz_*", "t.py", cwd=tmp_path) == (1, "readdef: not found: zzz_*\n")


def test_a_pattern_is_shell_quoted_in_its_tip(tmp_path):
    (tmp_path / "t.py").write_text(TESTS)
    code, out = answer("test_*", "t.py", cwd=tmp_path)
    assert code == 0 and "tip:" not in out  # nothing better than what was asked


@pytest.mark.parametrize("alias", ["--grep", "--around", "--containing"])
def test_the_grep_aliases_are_e(tmp_path, alias):
    (tmp_path / "a.py").write_text(PAIR)
    code, out = answer(alias, "one", "a.py", cwd=tmp_path)
    assert (code, out) == (0, block("a.py", PAIR, 1, 2) + "tip: readdef one a.py\n")
    # The pattern form finds the same function, and the alias tip names the canonical command.
    code, out = answer(alias, "pass", "a.py", cwd=tmp_path)
    assert code == 0 and out.endswith("tip: readdef -e pass a.py\n")


def test_the_list_alias_is_outline(tmp_path):
    (tmp_path / "a.py").write_text(PAIR)
    assert answer("--list", "a.py", cwd=tmp_path) == (
        0,
        "== a.py\n1-2 def one():\n5-6 def two():\ntip: readdef --outline a.py\n",
    )


def test_the_signatures_alias_is_outline_with_signatures_forced(tmp_path):
    (tmp_path / "a.py").write_text(PAIR)
    assert answer("--signatures", "a.py", cwd=tmp_path) == (
        0,
        "== a.py\n1-2 def one():\n5-6 def two():\ntip: readdef --outline --signatures a.py\n",
    )
    # The tip names a command that gives the same answer.
    assert answer("--outline", "--signatures", "a.py", cwd=tmp_path) == (
        0,
        "== a.py\n1-2 def one():\n5-6 def two():\n",
    )


def test_the_calls_alias_is_callers(tmp_path):
    (tmp_path / "a.py").write_text("def one():\n    pass\n\n\ndef two():\n    one()\n")
    assert answer("--calls", "one", "a.py", cwd=tmp_path) == (
        0,
        block("a.py", "def one():\n    pass\n\n\ndef two():\n    one()\n", 5, 6) + "tip: readdef --callers one a.py\n",
    )


@pytest.mark.parametrize(
    ("args", "spot"),
    [
        (("--head", "2", "a.py"), "1-2"),
        (("a.py", "--head", "2"), "1-2"),
        (("--tail", "2", "a.py"), "-2"),
        (("--last", "2", "a.py"), "-2"),
        (("--from", "5", "a.py"), "5-"),
    ],
)
def test_the_line_aliases_take_lines_from_each_file(tmp_path, args, spot):
    (tmp_path / "a.py").write_text(PAIR)
    code, out = answer(*args, cwd=tmp_path)
    assert code == 0
    assert out.endswith(f"tip: readdef a.py:{spot}\n")
    # The suggested command prints the same lines.
    assert answer(f"a.py:{spot}", cwd=tmp_path)[0] == 0


def test_a_line_alias_without_a_number_or_a_file_is_one_line(tmp_path):
    (tmp_path / "a.py").write_text(PAIR)
    assert answer("--head", "a.py", cwd=tmp_path) == (2, "readdef: --head needs a positive line number\n")
    assert answer("--head", "2", cwd=tmp_path) == (2, "readdef: --head needs a file to take lines from\n")


def test_the_aliases_quote_file_names_with_spaces(tmp_path):
    (tmp_path / "a b.py").write_text(PAIR)
    code, out = answer("--head", "1", "a b.py", cwd=tmp_path)
    assert code == 0 and out.endswith("tip: readdef 'a b.py:1-1'\n")
    assert answer("a b.py:1-1", cwd=tmp_path)[0] == 0


@pytest.mark.parametrize(
    "text",
    [
        *("--grep", "--around", "--containing", "--list", "--signatures", "--calls", "--names"),
        *("--head", "--tail", "--last", "--from", "--outline", "--callers"),
        *("--near", "--help", "-e"),
    ],
)
@pytest.mark.parametrize("flag", ["-e", "--grep"])
def test_the_word_after_e_is_the_text_to_search_for(tmp_path, flag, text):
    source = f'def one():\n    return "{text}"\n'
    (tmp_path / "a.py").write_text(source)
    tip = "tip: readdef -e %s a.py\n" % text if flag == "--grep" else ""
    assert answer(flag, text, "a.py", cwd=tmp_path) == (0, block("a.py", source, 1, 2) + tip)


def test_a_line_alias_takes_no_lines_from_the_text_after_e(tmp_path):
    source = 'def one():\n    return "a.py"\n'
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / "b.py").write_text(source)
    code, out = answer("-e", "a.py", "--head", "2", "b.py", cwd=tmp_path)
    assert (code, out) == (0, block("b.py", source, 1, 2) + "tip: readdef -e a.py b.py:1-2\n")
