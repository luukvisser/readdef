"""readdef: how the arguments are read."""

import os
import sys

import pytest
from helpers import PAIR, USAGE, answer, block, readdef


@pytest.mark.parametrize("args", [("one", "two"), ("one,two",), ("one, two",), ("one two",), (",one", "two,")])
def test_names_are_split_by_spaces_or_commas(tmp_path, args):
    (tmp_path / "a.py").write_text(PAIR)
    assert answer(*args, "a.py", cwd=tmp_path) == (0, block("a.py", PAIR, 1, 2) + block("a.py", PAIR, 5, 6))


def test_the_command_line_takes_a_later_word_that_is_there_as_a_path(tmp_path):
    folder, beside = "def finish():\n    pass\n", "def finish():\n    return 2\n\n\ndef run():\n    pass\n"
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "a.py").write_text(folder)
    (tmp_path / "b.py").write_text(beside)
    assert answer("finish", "run", cwd=tmp_path) == (0, block("run/a.py", folder, 1, 2))


def test_a_first_argument_that_is_also_a_folder_is_a_name(tmp_path):
    source = "def lib():\n    pass\n"
    (tmp_path / "a.py").write_text(source)
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "b.py").write_text(source)
    both = block("a.py", source, 1, 2) + block("lib/b.py", source, 1, 2)
    assert answer("lib", cwd=tmp_path) == (0, both)
    # Given again as a PATH, it limits the search as any PATH does.
    assert answer("lib", "lib", cwd=tmp_path) == (0, block("lib/b.py", source, 1, 2))
    (tmp_path / "lib" / "b.py").write_text(PAIR)
    assert answer("lib", "lib", cwd=tmp_path)[1].startswith("readdef: not found: lib")
    (tmp_path / "lib" / "b.py").write_text(source)
    # Spelled as a path, the folder's files are printed whole, with no name to look up.
    assert answer("./lib", cwd=tmp_path) == (0, block("lib/b.py", source, 1, 2))


@pytest.mark.parametrize("missing", ["src/", "b.py", "sub/b", "notes.md"])
def test_an_argument_that_looks_like_a_path_and_is_not_there_is_an_error(tmp_path, missing):
    (tmp_path / "a.py").write_text(PAIR)
    said = "readdef: no such file or directory: %s\n" % missing
    assert answer("one", missing, "a.py", cwd=tmp_path) == (0, said + block("a.py", PAIR, 1, 2))


LINES_OF = "def one():\n    pass\n\n\ndef two():\n    pass\n\n\ndef three():\n    pass\n"


@pytest.mark.parametrize(
    ("spots", "spans"),
    [
        ("1-2,9-10", [(1, 2), (9, 10)]),
        ("2,6", [(1, 2), (5, 6)]),
        ("2,9-10", [(1, 2), (9, 10)]),
        ("10,1-2:", [(1, 2), (9, 10)]),
        ("2:5,6", [(1, 2), (5, 6)]),
    ],
)
def test_several_lines_and_ranges_of_one_file_are_each_answered(tmp_path, spots, spans):
    (tmp_path / "a.py").write_text(LINES_OF)
    expected = "".join(block("a.py", LINES_OF, *span) for span in spans)
    assert answer("a.py:" + spots, cwd=tmp_path) == (0, expected)


@pytest.mark.parametrize("spots", ["2,6-5", "0-1,2"])
def test_a_bad_range_in_a_list_is_bad_use(tmp_path, spots):
    (tmp_path / "a.py").write_text(LINES_OF)
    assert answer("a.py:" + spots, cwd=tmp_path) == (2, USAGE)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows file names cannot hold ':'")
def test_a_file_named_like_a_list_of_lines_is_a_path(tmp_path):
    (tmp_path / "a.py:1,2").write_text("def one():\n    pass\n")
    (tmp_path / "a.py").write_text(LINES_OF)
    done = readdef("one", "a.py:1,2", cwd=tmp_path)
    assert done.stdout.startswith("readdef: not searched: a.py:1,2 (file type not covered)\n"), done.stdout


def test_a_list_of_lines_of_a_file_that_is_not_there_is_reported_once(tmp_path):
    assert answer("b.py:1,2-3", cwd=tmp_path) == (2, "readdef: no such file or directory: b.py\n")


ONE = "def one():\n    pass\n"


def gone(*paths):
    return "".join("readdef: no such file or directory: %s\n" % path for path in paths)


@pytest.mark.parametrize(
    ("args", "missing"),
    [
        (("one", "no/x", "a.py"), ["no/x"]),
        (("one", "a.py", "b.py", "sub/"), ["b.py", "sub/"]),
        (("one", "a.py", "no-such.py"), ["no-such.py"]),
        (("one", "a.py", "a.py:1x"), ["a.py:1x"]),
        (("one", "a.py", "b.py:3"), ["b.py"]),
        (("a.py:1", "b.py:1"), ["b.py"]),
        (("a.py:1", "no/x"), ["no/x"]),
    ],
)
def test_a_path_that_is_not_there_is_named_and_the_others_are_searched(tmp_path, args, missing):
    (tmp_path / "a.py").write_text(ONE)
    assert answer(*args, cwd=tmp_path) == (0, gone(*missing) + block("a.py", ONE, 1, 2))


# Where every PATH is wrong and outside the current folder, a name is not looked up in that folder instead, and
# neither a FILE:LINE nor a PATH alone is searched for.
@pytest.mark.parametrize(
    ("args", "missing"),
    [
        (("one", "../no/x", "../b.py"), "../no/x"),
        (("one", "../no/x", "a.py:1"), "../no/x"),
        (("one", "b.py:1"), "b.py"),
        (("no.py:1", "b.py:1"), "no.py"),
        (("no/one",), "no/one"),
    ],
)
def test_when_every_path_is_not_there_one_line_and_nothing_is_searched(tmp_path, args, missing):
    (tmp_path / "a.py").write_text(ONE)
    assert answer(*args, cwd=tmp_path) == (2, gone(missing))


def test_a_name_that_is_not_found_beside_a_missing_path_exits_2(tmp_path):
    (tmp_path / "a.py").write_text(ONE)
    expected = gone("b.py") + "readdef: not found: two\n"
    assert answer("two", "a.py", "b.py", cwd=tmp_path) == (2, expected)


def test_e_searches_the_paths_that_are_there(tmp_path):
    (tmp_path / "a.py").write_text(ONE)
    found = block("a.py", ONE, 1, 2)
    assert answer("-e", "pass", "no/x", "a.py", cwd=tmp_path) == (0, gone("no/x") + found)
    # No hit for a plain name: the near defined name a name lookup suggests for it follows.
    assert answer("-e", "none", "a.py", "no/x", cwd=tmp_path) == (
        2,
        gone("no/x")
        + "readdef: no hit: none\nreaddef: not found: none; near: one a.py:1\n"
        + block("a.py", ONE, 1, 2).replace("\n", " (not found: none; showing one)\n", 1),
    )
    assert answer("-e", "pass", "../no/x", "../b.py", cwd=tmp_path) == (2, gone("../no/x"))


def test_an_existing_file_readdef_does_not_parse_is_printed_whole_when_named(tmp_path):
    (tmp_path / "a.log").write_text("one\ntwo\n")
    (tmp_path / "notes").write_text("three\nfour\n")
    assert answer("a.log", cwd=tmp_path) == (0, block("a.log", "one\ntwo\n", 1, 2))
    assert answer("notes", cwd=tmp_path) == (0, block("notes", "three\nfour\n", 1, 2))


def test_a_definition_wins_over_the_file_it_is_named_like(tmp_path):
    (tmp_path / "a.log").write_text("one\ntwo\n")
    source = "class a:\n    def log(self):\n        pass\n"
    (tmp_path / "b.py").write_text(source)
    # The definition wins.
    assert answer("a.log", cwd=tmp_path) == (0, block("b.py", source, 2, 3))
    (tmp_path / "notes").write_text("three\n")
    (tmp_path / "c.py").write_text("def notes():\n    pass\n")
    assert answer("notes", cwd=tmp_path) == (
        0,
        block("c.py", "def notes():\n    pass\n", 1, 2),
    )


def test_a_file_readdef_does_not_parse_named_as_no_name_can_be_is_a_path(tmp_path):
    (tmp_path / "my-log.log").write_text("one\ntwo\n")
    assert answer("my-log.log", cwd=tmp_path) == (0, block("my-log.log", "one\ntwo\n", 1, 2))
    # With a name it is a place to search, as a later argument is.
    (tmp_path / "a.py").write_text(ONE)
    said = "readdef: not searched: my-log.log (file type not covered)\n" + block("a.py", ONE, 1, 2)
    assert answer("one", "my-log.log", "a.py", cwd=tmp_path) == (0, said)


def test_a_file_readdef_parses_is_still_a_name_as_the_first_argument(tmp_path):
    script = "#!/usr/bin/env python3\ndef wanted():\n    pass\n"
    (tmp_path / "tool").write_text(script)
    assert answer("tool", cwd=tmp_path) == (1, "readdef: not found: tool\n")


def test_a_folder_and_a_missing_file_keep_their_meaning(tmp_path):
    (tmp_path / "sub").mkdir()
    # A bare folder name that is no definition prints the folder's files; one that holds none is said.
    assert answer("sub", cwd=tmp_path) == (1, "readdef: sub is a folder with no files to print\n")
    (tmp_path / "sub" / "b.py").write_text("def one():\n    pass\n")
    assert answer("sub", cwd=tmp_path) == (
        0,
        "readdef: sub is a folder, not a definition: its files are printed whole\n"
        + block("sub/b.py", "def one():\n    pass\n", 1, 2),
    )
    assert answer("missing.log", cwd=tmp_path) == (1, "readdef: not found: missing.log\n")


@pytest.mark.skipif(sys.platform == "win32", reason="needs a file that cannot be read")
def test_a_binary_file_named_is_said_to_be_binary(tmp_path):
    (tmp_path / "a.log").write_bytes(b"one\n\0two\n")
    assert answer("a.log", cwd=tmp_path) == (2, "readdef: not searched: a.log (binary file)\n")


# Windows takes at most 32,767 characters in a variable.
DEEP = "[" * (32_000 if os.name == "nt" else 100_000)
# No list of words, which is what a readdef-mcp writes.
MALFORMED = ["not json", "5", "null", "{}", '"text"', "[1]", DEEP]
# In these a readdef-mcp from before an upgrade, which starts this command per call, sends a part of its request.
OLD_SERVER = [
    "READDEF_OUTLINE",
    "READDEF_PATTERN",
    "READDEF_NOTE",
    "READDEF_NAMED",
    "READDEF_SIGNATURES",
    "READDEF_CALLS",
    "READDEF_PLACED",
]


@pytest.mark.parametrize("variable", OLD_SERVER)
@pytest.mark.parametrize("value", MALFORMED, ids=[value[:12] for value in MALFORMED])
def test_a_variable_of_the_mcp_server_that_it_did_not_write_is_ignored(tmp_path, monkeypatch, variable, value):
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    plain = [answer(name, "a.py", cwd=tmp_path) for name in ("plain", "gone")]
    monkeypatch.setenv(variable, value)
    assert [answer(name, "a.py", cwd=tmp_path) for name in ("plain", "gone")] == plain


@pytest.mark.parametrize("variable", OLD_SERVER)
@pytest.mark.parametrize("value", ["[]", '["a.py"]'], ids=["empty", "words"])
def test_a_server_from_before_an_upgrade_is_told_to_restart(tmp_path, monkeypatch, variable, value):
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    monkeypatch.setenv(variable, value)
    said = "readdef: upgraded since this MCP server started: restart the readdef MCP server\n"
    assert answer("plain", "a.py", cwd=tmp_path) == (2, said)


@pytest.mark.parametrize("name", ["plain", "gone"])
def test_a_note_does_not_change_the_exit_code(tmp_path, name):
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    code, out = answer(name, "a.py", cwd=tmp_path)
    assert answer(name, "a.py", cwd=tmp_path, note=["hello"]) == (code, "hello\n" + out)


FLAGS = 'def flag():\n    return "-e"\n'


@pytest.mark.parametrize(
    ("args", "code", "line"),
    [
        (["--code", "--names"], 2, "readdef: --code leaves comments out of source"),
        (["--names"], 0, "flags.py:2: flag: "),
        (["--outline"], 2, "readdef: --outline does not go with -e"),
        (["--outline", "--names"], 2, "drop --outline: readdef -e -e flags.py ("),
        (["--callers"], 2, "readdef: --callers needs a NAME"),
        (["-h"], 0, "usage:"),
    ],
    ids=["code", "names", "outline", "outline-names", "callers", "help"],
)
def test_a_flag_after_the_pattern_e_is_a_flag(tmp_path, args, code, line):
    (tmp_path / "flags.py").write_text(FLAGS)
    said = answer("-e", "-e", *args, "flags.py", cwd=tmp_path, process=True)
    assert said[0] == code and line in said[1], said


def test_an_alias_of_e_takes_e_as_the_pattern(tmp_path):
    (tmp_path / "flags.py").write_text(FLAGS)
    code, out = answer("--grep", "-e", "-h", "flags.py", cwd=tmp_path, process=True)
    assert code == 0 and out.startswith("usage:"), out


@pytest.mark.parametrize(
    "args",
    [["--code"], ["-h"], ["--outline"], ["--callers"], ["--names", "--code"]],
    ids=["code", "help", "outline", "callers", "names-code"],
)
def test_a_pattern_spelled_as_a_flag_is_searched_for(tmp_path, args):
    (tmp_path / "flags.py").write_text(f'def flag():\n    return "{args[0]}"\n')
    code, out = answer("-e", *args, "flags.py", cwd=tmp_path, process=True)
    assert code == 0 and f'2:    return "{args[0]}"' in out, out


def test_the_pattern_names_stays_in_the_command_offered_without_outline(tmp_path):
    (tmp_path / "flags.py").write_text(FLAGS)
    code, out = answer("--outline", "-e", "--names", "flags.py", cwd=tmp_path, process=True)
    assert code == 2 and "readdef -e --names flags.py (" in out, out
