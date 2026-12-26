"""readdef: Markdown sections."""

import runpy

import pytest
from helpers import CORE, PAIR, answer, block, readdef

GUIDE = (
    "---\ntitle: x\n# Install steps\n---\n"  # 1-4: front matter
    "# Guide\n\nIntro.\n\n"  # 5-8
    "## Install *steps* ##\n\nRun it.\n```sh\n# Usage\n```\n~~~~\n~~~\n## Usage\n~~~~\n\n"  # 9-19
    "### The `readdef` [tool](https://example.com)\nText.\n\n"  # 20-22
    "#### Deeper\n\n"  # 23-24
    "Usage\n-----\nSee above.\n\n"  # 25-28
    "- item\n---\n\n"  # 29-31: a rule below a list, no heading
    "| a |\n|---|\n"  # 32-33
)


def guide(folder, name="README.md"):
    (folder / name).write_text(GUIDE)
    return name


@pytest.mark.parametrize("query", ["Install steps", "install STEPS", "## Install steps ##", "Install `steps`"])
def test_a_section_is_printed_by_its_heading_with_its_subheadings(tmp_path, query):
    guide(tmp_path)
    done = readdef(query, "README.md", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == block("README.md", GUIDE, 9, 18) + (
        "README.md:20 ### The `readdef` [tool](https://example.com)\nREADME.md:23 #### Deeper\n"
    )


@pytest.mark.parametrize(
    ("query", "first", "last"),
    [("Usage", 25, 33), ("The readdef tool", 20, 21), ("Deeper", 23, 23)],
)
def test_inline_marks_links_and_underlined_headings_match(tmp_path, query, first, last):
    guide(tmp_path, "a.markdown")
    done = readdef(query, "a.markdown", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.startswith(block("a.markdown", GUIDE, first, last))


@pytest.mark.parametrize("query", ["item", "title: x", "Install", "steps Install"])
def test_what_is_no_heading_or_only_a_part_of_one_is_not_found(tmp_path, query):
    guide(tmp_path)
    done = readdef(query, "README.md", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (1, "")
    assert done.stdout.startswith("readdef: not found: ") and "==" not in done.stdout


def test_a_name_is_looked_up_in_headings_of_a_folder_only_without_a_definition(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("# plain\ntext\n# only_here\nmore\n")
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    done = readdef("plain", cwd=tmp_path)
    assert done.stdout == "== a.py:1-2\n1:def plain():\n2:    pass\n"
    done = readdef("plain,only_here", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == "== a.py:1-2\n1:def plain():\n2:    pass\n== docs/a.md:3-4\n3:# only_here\n4:more\n"


def test_a_name_is_looked_up_in_a_named_markdown_file_beside_code(tmp_path):
    (tmp_path / "a.md").write_text("# plain\n")
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    done = readdef("plain", "a.md", "a.py", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == "== a.md:1-1\n1:# plain\n== a.py:1-2\n1:def plain():\n2:    pass\n"


def test_a_heading_of_a_folder_skips_gitignored_files_and_counts_a_named_one_once(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".gitignore").write_text("out.md\n")
    for name in ("in.md", "out.md"):
        (tmp_path / name).write_text("# Two words\n")
    done = readdef("Two words", ".", "./in.md", cwd=tmp_path)
    assert (done.returncode, done.stdout) == (0, "== ./in.md:1-1\n1:# Two words\n")


def test_sections_of_over_250_lines_in_a_folder_are_listed(tmp_path):
    for n in range(2):
        (tmp_path / f"{n}.md").write_text("# Two words\n" + "text\n" * 250)
    done = readdef("## Two words", cwd=tmp_path)
    message = "readdef: ## Two words: 2 definitions, 502 lines, source not printed; name a file to see it\n"
    assert (done.returncode, done.stdout) == (0, message + "== 0.md:1-251\n== 1.md:1-251\n")


def test_a_heading_with_a_code_file_says_that_it_is_not_searched(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    done = readdef("## a b", "a.py", cwd=tmp_path)
    said = "readdef: not searched: a.py (file type not covered)\nreaddef: not found: ## a b\n"
    assert (done.returncode, done.stdout, done.stderr) == (2, said, "")


@pytest.mark.parametrize(
    "args",
    [("## Setup",), ("#Setup",), ("Set up", "a.md"), ("one two", "a.md"), ("Step 1: set up",), ("What's new",)],
)
def test_a_quoted_argument_that_is_no_list_of_names_is_a_heading(tmp_path, args):
    source = "# Setup\n# Set up\n# one two\n# Step 1: set up\n# What's new\n"
    (tmp_path / "a.md").write_text(source)
    line = {"Setup": 1, "Set up": 2, "one two": 3, "Step 1: set up": 4, "What's new": 5}[args[0].lstrip("# ")]
    done = readdef(*args, cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == block("a.md", source, line, line)


def test_a_quoted_list_of_names_is_split_where_no_markdown_file_is_named(tmp_path):
    (tmp_path / "a.py").write_text(PAIR)
    (tmp_path / "a.md").write_text("# one two\n")
    both = block("a.py", PAIR, 1, 2) + block("a.py", PAIR, 5, 6)
    assert answer("one two", cwd=tmp_path) == (0, both)
    assert answer("one two", "a.py", cwd=tmp_path) == (0, both)
    assert answer("one two", "a.md", cwd=tmp_path) == (0, block("a.md", "# one two\n", 1, 1))


def test_names_beside_a_named_markdown_file_stay_names(tmp_path):
    (tmp_path / "a.py").write_text(PAIR)
    (tmp_path / "a.md").write_text("# two\n")
    both = block("a.md", "# two\n", 1, 1) + block("a.py", PAIR, 1, 2) + block("a.py", PAIR, 5, 6)
    assert answer("one", "two", "a.md", "a.py", cwd=tmp_path) == (0, both)


def test_a_line_of_a_markdown_file_gives_its_section(tmp_path):
    guide(tmp_path)
    below = "README.md:20 ### The `readdef` [tool](https://example.com)\nREADME.md:23 #### Deeper\n"
    assert answer("README.md:13", cwd=tmp_path) == (0, block("README.md", GUIDE, 9, 18) + below)
    # once, also when the heading asks for it too
    done = readdef("Install steps", "README.md:10", "README.md", cwd=tmp_path)
    assert done.stdout == block("README.md", GUIDE, 9, 18) + below


@pytest.mark.parametrize(
    ("line", "said"),
    [
        (2, "readdef: README.md:2 is in no section\n"),
        (99, "readdef: README.md has 33 lines, no line 99\n"),
        (0, "readdef: README.md has 33 lines, no line 0\n"),
    ],
)
def test_a_line_of_a_markdown_file_without_a_section_exits_1(tmp_path, line, said):
    guide(tmp_path)
    assert answer(f"README.md:{line}", cwd=tmp_path) == (1, said)


@pytest.mark.parametrize(
    ("line", "first", "last", "below"),
    [(5, 5, 7, 4), (10, 9, 18, 2), (13, 9, 18, 2), (21, 20, 21, 1), (26, 25, 33, 0)],
)
def test_the_section_around_a_line(tmp_path, line, first, last, below):
    guide(tmp_path)
    span, subheadings = runpy.run_path(str(CORE))["section_at"](str(tmp_path / "README.md"), line)
    assert span == (str(tmp_path / "README.md"), first, last)
    assert len(subheadings) == below


@pytest.mark.parametrize("line", [1, 4, 99])
def test_there_is_no_section_above_the_first_heading_or_behind_the_end(tmp_path, line):
    guide(tmp_path)
    assert runpy.run_path(str(CORE))["section_at"](str(tmp_path / "README.md"), line) is None
