"""readdef: scripts without a suffix, headings and the copied program."""

import os
import shutil
import subprocess
import sys

import pytest
from helpers import (
    CORE,
    DEFINITION,
    NO_FOLDER,
    READDEF,
    answer,
    block,
    needs_scripts,
    patched,
    readdef,
    walking_rg,
    without_a_temporary_folder,
)

# `#!` line -> (source behind it, lines of `wanted`)
SCRIPTS = {
    "#!/usr/bin/env python3": ("def wanted():\n    pass\n", (2, 3)),
    "#!/usr/bin/python3.13 -I": ("def wanted():\n    pass\n", (2, 3)),
    "#!/usr/bin/env -S LANG=C bash -e": ("wanted() {\n  :\n}\n", (2, 4)),
    "#! /bin/sh": ("wanted() {\n  :\n}\n", (2, 4)),
    "#!/usr/bin/env node": ("function wanted() {\n}\n", (2, 3)),
    "#!/usr/bin/env -S deno run": ("function wanted(): void {\n}\n", (2, 3)),
}


@pytest.mark.parametrize("first", SCRIPTS)
def test_a_file_without_a_suffix_is_read_as_its_first_line_says(tmp_path, first):
    rest, span = SCRIPTS[first]
    source = f"{first}\n{rest}"
    (tmp_path / "tool").write_text(source)
    assert answer("wanted", "tool", cwd=tmp_path) == (0, block("tool", source, *span))
    assert answer("wanted", cwd=tmp_path) == (0, block("tool", source, *span))
    assert answer("tool:%d" % span[0], cwd=tmp_path) == (0, block("tool", source, *span))


TOOL = "#!/usr/bin/env python3\nclass A:\n    def wanted(self):\n        pass\n"


@pytest.mark.parametrize("walked", [False, pytest.param(True, marks=needs_scripts)], ids=["narrowed", "walked"])
def test_a_script_in_a_searched_folder_is_found(tmp_path, monkeypatch, walked):
    if walked:
        (tmp_path / "stub").mkdir()
        monkeypatch.setenv("PATH", "%s%s%s" % (walking_rg(tmp_path / "stub"), os.pathsep, os.environ["PATH"]))
    (tmp_path / "bin" / ".hidden").mkdir(parents=True)
    (tmp_path / "bin" / "tool").write_text(TOOL)
    (tmp_path / "bin" / ".hidden" / "tool").write_text(TOOL)
    (tmp_path / "bin" / "notes").write_text("def wanted():\n    pass\n")
    expected = block("bin/.hidden/tool", TOOL, 3, 4) + block("bin/tool", TOOL, 3, 4)
    assert answer("A.wanted", "bin", cwd=tmp_path) == (0, expected)
    code, out = answer("wantde", "bin", cwd=tmp_path)  # the rg of `walked` fails the search outside the paths too
    said = "readdef: not found: wantde; near: wanted bin/.hidden/tool:3\n"
    outside = "readdef: not searched outside the paths: the search failed\n" if walked else "tip: readdef wanted bin\n"
    assert (code, out) == (1, said + outside)


@pytest.mark.parametrize("first", ["#!/usr/bin/perl", "#!", "# python3"])
def test_a_file_without_a_suffix_of_another_language_is_not_searched(tmp_path, first):
    (tmp_path / "tool").write_text(f"{first}\ndef wanted():\n    pass\n")
    said = "readdef: not searched: tool (file type not covered)\nreaddef: not found: wanted; the word is at tool:2\n"
    lines = "tool:2:def wanted():\n" if first.startswith("#!") else ""  # else not known to hold code
    assert answer("wanted", "tool", cwd=tmp_path) == (0 if lines else 2, said + lines)


def test_a_name_finds_a_heading_of_a_folder_only_in_the_same_case(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("# Hello\ntext\n")
    done = readdef("Hello", cwd=tmp_path)
    assert (done.returncode, done.stdout) == (0, "== docs/a.md:1-2\n1:# Hello\n2:text\n")
    done = readdef("hellO", cwd=tmp_path)
    said = "readdef: not found: hellO; near: Hello docs/a.md:1\n"
    said += "== docs/a.md:1-2 (not found: hellO; showing Hello)\n1:# Hello\n2:text\n"
    assert (done.returncode, done.stdout) == (1, said)


def test_a_heading_in_another_case_stands_before_a_near_name_of_the_code(tmp_path):
    (tmp_path / "a.md").write_text("# Parsed\n")
    (tmp_path / "a.py").write_text("def parse_d():\n    pass\n")
    done = readdef("parsed", cwd=tmp_path)
    assert (done.returncode, done.stdout) == (1, "readdef: not found: parsed; near: Parsed a.md:1, parse_d a.py:1\n")


@pytest.mark.parametrize("args", [("hellO", "a.md"), ("#hellO",), ("## big HELLO",)])
def test_a_heading_in_another_case_is_printed_for_a_named_file_and_for_a_heading(tmp_path, args):
    (tmp_path / "a.md").write_text("# hello\n## Big Hello\n")
    done = readdef(*args, cwd=tmp_path)
    assert done.returncode == 0 and done.stdout.startswith("== a.md:")


def test_a_line_of_a_header_is_read_with_and_without_a_temporary_folder(tmp_path):
    source = "int plain(void) {\n  return 0;\n}\n"
    (tmp_path / "a.h").write_text(source)
    assert answer("a.h:2", cwd=tmp_path) == (0, block("a.h", source, 1, 3))
    if sys.platform != "win32":  # Windows has no configuration ast-grep can read without a temporary folder
        done = without_a_temporary_folder("a.h:2", cwd=tmp_path)
        assert (done.returncode, done.stdout, done.stderr) == (0, NO_FOLDER + block("a.h", source, 1, 3), "")


def test_a_member_is_found_in_a_file_without_a_suffix_and_in_two_languages(tmp_path):
    script = "#!/usr/bin/env python3\nclass A:\n    def run(self):\n        pass\n"
    (tmp_path / "tool").write_text(script)
    source = "class A {\n  run() {}\n}\n"
    (tmp_path / "a.js").write_text(source)
    expected = block("a.js", source, 2, 2) + block("tool", script, 3, 4)
    assert answer("A.run", cwd=tmp_path) == (0, expected)


def test_a_class_holding_a_method_of_its_own_name_is_still_found_in_its_container(tmp_path):
    source = "class Box:\n    class run:\n        def run(self):\n            pass\n"
    (tmp_path / "a.py").write_text(source)
    assert answer("Box.run", "a.py", cwd=tmp_path) == (0, block("a.py", source, 2, 4))


def install(folder, how):
    folder.mkdir()
    if how == "link":
        (folder / "readdef").symlink_to(READDEF)
    else:
        shutil.copy(READDEF, folder)
        shutil.copy(CORE, folder)
    return folder / "readdef"


def installed_answer(program, cwd):
    (cwd / "a.py").write_bytes(DEFINITION)
    done = subprocess.run(
        # -S: a readdef_core that is installed for this Python would stand in for the one beside the program.
        [sys.executable, "-I", "-S", str(program), "plain", "a.py"],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert (done.returncode, done.stdout, done.stderr) == (0, block("a.py", DEFINITION.decode(), 1, 2), "")


@pytest.mark.skipif(sys.platform == "win32", reason="needs a symbolic link")
@pytest.mark.parametrize("how", ["link", "copy"])
def test_it_runs_from_a_link_or_a_copy_and_keeps_the_bytecode_of_its_module(tmp_path, how):
    program = install(tmp_path / "bin", how)
    installed_answer(program, tmp_path)
    if how == "copy":
        assert list((tmp_path / "bin" / "__pycache__").glob("readdef_core.*.pyc"))


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs a folder that cannot be written")
def test_it_runs_where_no_bytecode_can_be_kept(tmp_path):
    program = install(tmp_path / "bin", "copy")
    (tmp_path / "bin").chmod(0o555)
    try:
        installed_answer(program, tmp_path)
        assert not (tmp_path / "bin" / "__pycache__").exists()
    finally:
        (tmp_path / "bin").chmod(0o755)


def test_the_start_file_without_its_module_says_so(tmp_path):
    folder = tmp_path / "\u2716"  # a name that cp1252 lacks
    folder.mkdir()
    shutil.copy(READDEF, folder)
    code = (
        "import io, runpy, sys; sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='cp1252'); "
        "runpy.run_path(sys.argv.pop(1), run_name='__main__')"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-S", "-c", code, str(folder / "readdef"), "plain"],
        capture_output=True,
        check=False,
        timeout=60,
    )
    assert done.returncode == 2 and b"readdef_core.py is missing beside" in done.stdout, done.stderr


# The defaults of a Windows pipe: cp1252 and CRLF for what is written, cp1252 for a file opened without an encoding.
CODE_PAGE = (
    "import builtins, io, sys\n"
    "sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='cp1252', newline='\\r\\n')\n"
    "real = builtins.open\n"
    "def open(file, mode='r', buffering=-1, encoding=None, *args, **kwargs):\n"
    "    if encoding is None and 'b' not in mode:\n"
    "        encoding = 'cp1252'\n"
    "    return real(file, mode, buffering, encoding, *args, **kwargs)\n"
    "builtins.open = open"
)
NOT_ASCII = "def wanted():\n    return '\u00e9 \u2716'\n"


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (
            ("a.txt:1-2",),
            "== a.txt:1-2\n1:\u00e9 \u2716\n2:\ufffd\nreaddef: not UTF-8: a.txt, replaced characters in lines 2\n",
        ),
        (("-e", "\u2716", "a.txt"), "a.txt:1:\u00e9 \u2716\n"),
        (("wanted", "a.py"), block("a.py", NOT_ASCII, 1, 2)),
    ],
    ids=["range", "pattern", "name"],
)
def test_files_are_read_and_the_output_written_as_utf_8_whatever_the_code_page(tmp_path, args, expected):
    (tmp_path / "a.txt").write_bytes("\u00e9 \u2716\n".encode() + b"\xe9\n")
    (tmp_path / "a.py").write_bytes(NOT_ASCII.encode())
    done = patched(CODE_PAGE, *args, cwd=tmp_path, text=False)
    assert (done.returncode, done.stdout, done.stderr) == (0, expected.encode(), b"")
