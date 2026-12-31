"""readdef: a release of a Markdown changelog, read by its version."""

import pytest
from helpers import answer, block, readdef

CHANGELOG = """# Changelog

All notable changes to this project are documented here.

## [Unreleased]

### Added

- New unreleased thing

## [1.2.3] - 2024-05-01

### Added

- Feature A
- Feature B

### Fixed

- Bug C

## [1.2.2] - 2024-04-01

### Changed

- Thing D

## 1.2.1 - 2024-03-01

- Plain bullet entry

## v1.2.0

### Added

- Something
"""


def changelog(folder, name="CHANGELOG.md", text=CHANGELOG):
    (folder / name).write_text(text)
    return name


@pytest.mark.parametrize(
    "query",
    ["1.2.3", "v1.2.3", "V1.2.3", "[1.2.3]", "## [1.2.3]", "## [1.2.3] - 2024-05-01", "1.2.3 - 2024-05-01"],
)
def test_a_release_is_printed_whole_by_its_version(tmp_path, query):
    name = changelog(tmp_path)
    done = readdef(query, name, cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == block(name, CHANGELOG, 11, 20)


@pytest.mark.parametrize("query", ["Unreleased", "unreleased", "[Unreleased]", "## [Unreleased]"])
def test_unreleased_is_printed_whole(tmp_path, query):
    name = changelog(tmp_path)
    assert answer(query, name, cwd=tmp_path) == (0, block(name, CHANGELOG, 5, 9))


@pytest.mark.parametrize(
    ("query", "first", "last"),
    [("1.2.2", 22, 26), ("1.2.1", 28, 30), ("1.2.0", 32, 36), ("v1.2.0", 32, 36)],
)
def test_a_heading_with_or_without_a_date_and_a_v(tmp_path, query, first, last):
    name = changelog(tmp_path)
    assert answer(query, name, cwd=tmp_path) == (0, block(name, CHANGELOG, first, last))


def test_a_version_that_is_not_there_is_not_found_not_bad_use(tmp_path):
    name = changelog(tmp_path)
    assert answer("9.9.9", name, cwd=tmp_path) == (1, "readdef: not found: 9.9.9\n")


def test_a_prerelease_is_a_version_of_its_own(tmp_path):
    text = "## [2.0.0-rc.1] - 2024-06-01\n\n- Candidate\n\n## [2.0.0] - 2024-07-01\n\n- Final\n"
    name = changelog(tmp_path, text=text)
    assert answer("2.0.0-rc.1", name, cwd=tmp_path) == (0, block(name, text, 1, 3))
    assert answer("2.0.0", name, cwd=tmp_path) == (0, block(name, text, 5, 7))


def test_a_release_with_a_compare_link_and_a_date_in_parentheses(tmp_path):
    text = (
        "# Changelog\n\n"
        "## [2.0.0](https://github.com/x/y/compare/v1.0.0...v2.0.0) (2024-06-01)\n\n"
        "### Features\n\n"
        "* add thing ([abc1234](https://github.com/x/y/commit/abc1234))\n\n"
        "## [1.0.0](https://github.com/x/y/compare/v0.9.0...v1.0.0) (2024-01-01)\n\n"
        "### Features\n\n"
        "* first\n"
    )
    name = changelog(tmp_path, text=text)
    assert answer("2.0.0", name, cwd=tmp_path) == (0, block(name, text, 3, 7))


def test_an_underlined_release_heading(tmp_path):
    text = (
        "Changelog\n=========\n\n"
        "1.2.3 - 2024-05-01\n------------------\n\n"
        "### Added\n\n- Feature A\n\n"
        "1.2.2 - 2024-04-01\n------------------\n\n- Old\n"
    )
    name = changelog(tmp_path, name="CHANGES.md", text=text)
    assert answer("1.2.3", name, cwd=tmp_path) == (0, block(name, text, 4, 9))


def test_a_folder_is_searched_and_the_case_of_a_release_does_not_matter(tmp_path):
    changelog(tmp_path)
    assert answer("1.2.3", cwd=tmp_path) == (0, block("CHANGELOG.md", CHANGELOG, 11, 20))
    assert answer("unreleased", ".", cwd=tmp_path) == (0, block("CHANGELOG.md", CHANGELOG, 5, 9))


def test_the_outline_lists_the_versions_with_their_whole_sections(tmp_path):
    name = changelog(tmp_path)
    assert answer("--outline", name, cwd=tmp_path) == (
        0,
        f"== {name}\n"
        "1-3 # Changelog\n"
        "5-9   ## [Unreleased]\n"
        "7-9     ### Added\n"
        "11-20   ## [1.2.3] - 2024-05-01\n"
        "13-16     ### Added\n"
        "18-20     ### Fixed\n"
        "22-26   ## [1.2.2] - 2024-04-01\n"
        "24-26     ### Changed\n"
        "28-30   ## 1.2.1 - 2024-03-01\n"
        "32-36   ## v1.2.0\n"
        "34-36     ### Added\n",
    )


def test_a_release_and_a_name_together(tmp_path):
    name = changelog(tmp_path)
    (tmp_path / "a.py").write_text("def plain():\n    pass\n")
    assert answer("plain", "1.2.3", name, "a.py", cwd=tmp_path) == (
        0,
        block(name, CHANGELOG, 11, 20) + block("a.py", "def plain():\n    pass\n", 1, 2),
    )


def test_an_existing_file_named_like_a_version_is_still_printed_whole(tmp_path):
    (tmp_path / "1.2.3").write_text("just a file\n")
    changelog(tmp_path)
    assert answer("1.2.3", cwd=tmp_path) == (0, "== 1.2.3:1-1\n1:just a file\n")


def test_other_headings_and_names_are_not_matched_by_a_version(tmp_path):
    text = "# Guide\n\n## Install steps\n\nRun it.\n\n### Sub\n\nMore.\n\n## Version notes\n\nText.\n"
    name = changelog(tmp_path, name="guide.md", text=text)
    # A heading that is no release keeps the old behaviour: up to the next heading, subheadings listed below.
    assert answer("Install steps", name, cwd=tmp_path) == (
        0,
        block(name, text, 3, 5) + f"{name}:7 ### Sub\n",
    )
    assert answer("1.2.3", name, cwd=tmp_path) == (1, "readdef: not found: 1.2.3\n")
    # `Version` is a plain name, no release: it is the start of `## Version notes`, as of any heading.
    taken = f"== {name}:11-13 (Version: taken as the start of ## Version notes)\n11:## Version notes\n12:\n13:Text.\n"
    assert answer("Version", name, cwd=tmp_path) == (0, taken)
