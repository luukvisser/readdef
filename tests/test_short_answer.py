"""A name with more than 20 definitions in searched folders, too many to print: their places and how to read some."""

import json
import re
import shlex

from helpers import HUGE, answer, heads, put_same, readdef

# A class with a method of 16 lines, so that 16 of them are over the limit of 250.
METHOD = "    def same(self):\n" + "        pass\n" * 15


def put_classes(folder, count, name="C{:03}"):
    (folder / "many").mkdir()
    for n in range(count):
        (folder / "many" / f"f{n:03}.py").write_text(f"class {name.format(n)}:\n{METHOD}")


def follow(said, cwd):
    """What each command that the first line of `said` hints at prints."""
    hints = re.findall(r"with readdef (.*?)(?=, or | \(MCP: )", said.splitlines()[0])
    return [answer(*shlex.split(hint), cwd=cwd) for hint in hints]


def source_lines(out):
    return [line for line in out.splitlines() if re.match(r"\d+:", line)]


def test_20_definitions_get_source_and_21_get_places_and_no_source(tmp_path):
    put_classes(tmp_path, 20)
    code, out = answer("same", "many", cwd=tmp_path)
    assert code == 0 and source_lines(out) and "readdef: same: 5 of 20 definitions" in out
    (tmp_path / "many" / "g.py").write_text("class G:\n" + METHOD)
    code, out = answer("same", "many", cwd=tmp_path)
    assert code == 0 and source_lines(out) == [] and out.count("\n== ") == 21
    assert out.startswith("readdef: same: 21 definitions, 336 lines, source not printed; all in many/; ")


def test_both_hinted_commands_print_source(tmp_path):
    put_classes(tmp_path, 25)
    code, out = answer("same", "many", cwd=tmp_path)
    assert code == 0
    assert "read those in C000 with readdef C000.same many, or those of one file with readdef same many/f000.py" in out
    for hinted_code, hinted in follow(out, tmp_path):
        assert hinted_code == 0 and "2:    def same(self):" in hinted and "not printed" not in hinted


def test_the_mcp_forms_of_the_hints_are_the_arguments_of_the_commands(tmp_path):
    put_classes(tmp_path, 25)
    said = answer("same", "many", cwd=tmp_path)[1].splitlines()[0]
    forms = said.partition(" (MCP: ")[2].removesuffix(")").split("; or ")
    assert [json.loads("{" + form + "}") for form in forms] == [
        {"names": ["C000.same"], "paths": ["many"]},
        {"names": ["same"], "paths": ["many/f000.py"]},
    ]


def test_a_class_with_too_many_definitions_of_the_name_is_not_hinted(tmp_path):
    put_classes(tmp_path, 25, name="Same")
    code, out = answer("same", "many", cwd=tmp_path)
    assert code == 0 and "Same.same" not in out.splitlines()[0]
    assert "read those of one file with readdef same many/f000.py" in out


def test_a_qualified_name_is_narrowed_by_file_alone(tmp_path):
    put_classes(tmp_path, 25, name="Same")
    code, out = answer("Same.same", "many", cwd=tmp_path)
    assert code == 0
    assert "readdef: Same.same: 25 definitions" in out and "those in " not in out
    ((hinted_code, hinted),) = follow(out, tmp_path)
    assert hinted_code == 0 and source_lines(hinted)


def test_a_language_without_class_and_name_is_narrowed_by_file_alone(tmp_path):
    (tmp_path / "many").mkdir()
    for n in range(25):
        (tmp_path / "many" / f"f{n:02}.c").write_text("int same(void)\n{\n" + "    g();\n" * 13 + "}\n")
    code, out = answer("same", "many", cwd=tmp_path)
    assert code == 0 and "those in " not in out
    ((_, hinted),) = follow(out, tmp_path)
    assert "1:int same(void)" in hinted


def test_a_macro_that_makes_definitions_is_not_asked_of_a_class(tmp_path):
    (tmp_path / "many").mkdir()
    for n in range(25):
        source = f"namespace Suite{n} {{\nTEST_F(Fixture, Case{n})\n{{\n" + "    g();\n" * 13 + "}\n}\n"
        (tmp_path / "many" / f"f{n:02}.cc").write_text(source)
    code, out = answer("TEST_F", "many", cwd=tmp_path)
    assert code == 0 and "25 definitions" in out and ".TEST_F" not in out
    ((_, hinted),) = follow(out, tmp_path)
    assert source_lines(hinted)


def test_the_file_hinted_is_one_whose_definitions_all_fit(tmp_path):
    put_classes(tmp_path, 25)
    many = "".join(f"class A{n}:\n{METHOD}" for n in range(20))  # 320 lines
    (tmp_path / "many" / "a.py").write_text(many)
    code, out = answer("same", "many", cwd=tmp_path)
    assert code == 0 and "with readdef same many/f000.py" in out


def test_another_name_of_the_call_is_printed_as_ever(tmp_path):
    put_classes(tmp_path, 25)
    (tmp_path / "many" / "o.py").write_text("def other():\n    return 1\n")
    code, out = answer("same,other", "many", cwd=tmp_path)
    assert code == 0 and source_lines(out) == ["1:def other():", "2:    return 1"]


def test_a_block_that_another_name_of_the_call_prints_stays_printed(tmp_path):
    put_classes(tmp_path, 25)
    code, out = answer("same,C007.same", "many", cwd=tmp_path)
    assert code == 0 and len(source_lines(out)) == 16
    assert "== many/f007.py:2-17\n2:    def same(self):" in out


def test_the_suggestion_of_near_is_printed_with_source(tmp_path):
    (tmp_path / "many").mkdir()
    for n in range(25):
        (tmp_path / "many" / f"f{n:02}.py").write_text(f"class C{n}:\n" + METHOD.replace("def same", "def same_thing"))
    done = readdef("same_thin", "many", "--near", cwd=tmp_path)
    assert "not found: same_thin; showing same_thing" in done.stdout
    assert source_lines(done.stdout) and "read those" not in done.stdout


def test_a_markdown_heading_in_many_files_is_printed(tmp_path):
    (tmp_path / "many").mkdir()
    for n in range(25):
        (tmp_path / "many" / f"f{n:02}.md").write_text("## Setup\n" + "text\n" * 15)
    code, out = answer("## Setup", "many", cwd=tmp_path)
    assert code == 0 and "1:## Setup" in out and "read those" not in out


def test_places_come_from_each_folder_in_turn(tmp_path):
    for folder in ("aa", "bb"):
        (tmp_path / folder).mkdir()
        for n in range(150):
            (tmp_path / folder / f"f{n:03}.py").write_text(HUGE)
    code, out = answer("same", cwd=tmp_path)
    assert code == 0 and len(out) <= 4000
    places = heads(readdef("same", cwd=tmp_path))
    of_aa = sum(place.startswith("aa/") for place in places)
    assert abs(of_aa - (len(places) - of_aa)) <= 1 < of_aa


def test_places_of_source_files_come_before_those_of_benchmarks(tmp_path):
    for folder, count in (("benchmarks", 150), ("lib", 250)):  # lib alone fills the answer
        (tmp_path / folder).mkdir()
        for n in range(count):
            (tmp_path / folder / f"f{n:03}.py").write_text(HUGE)
    places = heads(readdef("same", cwd=tmp_path))
    assert places and all(place.startswith("lib/") for place in places)


def test_folders_under_one_top_folder_are_counted_below_it(tmp_path):
    for n in range(60):
        folder = tmp_path / "src" / f"a_folder_with_a_rather_long_name_{n:02}"
        folder.mkdir(parents=True)
        (folder / "a.py").write_text(HUGE * (3 if n == 59 else 2))
    code, out = answer("same", cwd=tmp_path)
    assert code == 0 and len(out) <= 4000
    assert "by folder: src/a_folder_with_a_rather_long_name_59 (3), " in out
    assert re.search(r", \d+ in \d+ other folders; ", out)


def test_many_definitions_of_few_lines_are_printed(tmp_path):
    put_same(tmp_path, 25)
    code, out = answer("same", "many", cwd=tmp_path)
    assert code == 0 and out.count("1:def same():") == 25


def places(out):
    """(path, lines, request or "") of each place that `out` lists without source."""
    return re.findall(r"^== (.+?):(\d+-\d+)(?: \(([^ ()]+)\))?\n(?!\d+:)", out, re.M)


def test_each_listed_place_is_named_by_what_holds_it(tmp_path):
    put_classes(tmp_path, 25)
    code, out = answer("same", "many", cwd=tmp_path)
    assert code == 0
    assert places(out) == [(f"many/f{n:03}.py", "2-17", f"C{n:03}.same") for n in range(25)]
    assert answer("C009.same", "many/f009.py", cwd=tmp_path)[1].startswith(
        "== many/f009.py:2-17\n2:    def same(self):"
    )


def test_places_listed_beside_printed_blocks_are_named_too(tmp_path):
    put_classes(tmp_path, 18)
    code, out = answer("same", "many", cwd=tmp_path)
    assert code == 0 and "source not printed; name a file to see it" in out
    listed = places(out)
    assert listed and all(request == f"C{path[-6:-3]}.same" for path, _, request in listed)


def test_a_place_that_no_class_holds_has_its_lines_alone(tmp_path):
    put_same(tmp_path, 25, HUGE)
    code, out = answer("same", "many", cwd=tmp_path)
    assert code == 0 and {request for _, _, request in places(out)} == {""}


def test_a_place_in_a_rust_impl_block_is_named_by_its_type(tmp_path):
    (tmp_path / "many").mkdir()
    for n in range(25):
        source = f"struct T{n};\n\nimpl T{n} {{\n    fn same(&self) {{\n" + "        g();\n" * 13 + "    }\n}\n"
        (tmp_path / "many" / f"f{n:02}.rs").write_text(source)
    code, out = answer("same", "many", cwd=tmp_path)
    assert code == 0 and places(out)[3] == ("many/f03.rs", "4-18", "T3.same")
    assert "4:    fn same(&self) {" in answer("T3.same", "many/f03.rs", cwd=tmp_path)[1]


def test_a_class_named_in_many_files_is_hinted_though_one_of_them_declares_it(tmp_path):
    (tmp_path / "many").mkdir()
    (tmp_path / "many" / "entry.py").write_text("class Entry:\n" + METHOD)
    for n in range(25):
        source = "class Other:\n    pass\n\n\ndef same(entry: Entry):\n" + "    pass\n" * 15
        (tmp_path / "many" / f"f{n:02}.py").write_text(source)
    code, out = answer("same", "many", cwd=tmp_path)
    assert code == 0 and "those in Entry with readdef Entry.same many" in out
    hinted_code, hinted = follow(out, tmp_path)[0]
    assert hinted_code == 0 and "2:    def same(self):" in hinted


def put_components(folder, count, lines=16, under="components"):
    """A folder for each of `count` components, each with a class of its own that has a method `same` of `lines`."""
    for n in range(count):
        component = folder / under / f"c{n:02}"
        component.mkdir(parents=True)
        (component / "a.py").write_text(f"class C{n:02}:\n    def same(self):\n" + "        pass\n" * (lines - 1))


def test_a_name_that_every_component_repeats_is_narrowed_by_its_folder(tmp_path):
    put_components(tmp_path, 25)
    code, out = answer("same", cwd=tmp_path)
    said = out.splitlines()[0]
    assert code == 0 and source_lines(out) == [] and "those in " not in said and "those of one file" not in said
    assert "25 of them in 25 folders side by side in components/; pass the folder you mean, for example with " in said
    assert "with readdef same components/c00 (MCP: " in said
    assert json.loads("{" + said.partition(" (MCP: ")[2].removesuffix(")") + "}") == {
        "names": ["same"],
        "paths": ["components/c00"],
    }
    assert [place[0] for place in places(out)] == [f"components/c{n:02}/a.py" for n in range(5)]
    ((hinted_code, hinted),) = follow(out, tmp_path)
    assert hinted_code == 0 and "2:    def same(self):" in hinted and "not printed" not in hinted


def test_the_folder_of_the_example_is_one_whose_definitions_all_fit(tmp_path):
    put_components(tmp_path, 25)
    (tmp_path / "components" / "c00" / "b.py").write_text(HUGE)
    code, out = answer("same", cwd=tmp_path)
    assert code == 0 and "with readdef same components/c01 (" in out


def test_with_fewer_than_10_folders_side_by_side_a_class_or_file_is_hinted(tmp_path):
    put_components(tmp_path, 9, lines=40)
    for n in range(12):
        (tmp_path / "components" / "c00" / f"m{n:02}.py").write_text(f"class M{n}:\n{METHOD}")
    code, out = answer("same", cwd=tmp_path)
    assert code == 0 and "those in " in out and "side by side" not in out


def test_folders_that_mostly_hold_too_much_to_print_are_not_asked_for(tmp_path):
    put_components(tmp_path, 25, lines=130)
    for n in range(25):
        (tmp_path / "components" / f"c{n:02}" / "b.py").write_text(f"class B{n}:\n{METHOD * 9}")
    code, out = answer("same", cwd=tmp_path)
    assert code == 0 and "those in " in out and "side by side" not in out


def test_folders_side_by_side_that_hold_under_half_are_not_asked_for(tmp_path):
    put_components(tmp_path, 12)
    (tmp_path / "rest").mkdir()
    for n in range(20):
        (tmp_path / "rest" / f"f{n:02}.py").write_text(f"class R{n}:\n{METHOD}")
    code, out = answer("same", cwd=tmp_path)
    assert code == 0 and "those in " in out and "side by side" not in out
