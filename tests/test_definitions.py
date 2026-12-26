"""readdef: what counts as a definition and how it is printed."""

import json
import shutil

import pytest
from helpers import SOURCES, answer, block, readdef, stand_in


@pytest.mark.parametrize(("file", "name"), [(file, name) for file, (_, names) in SOURCES.items() for name in names])
def test_a_definition_is_printed_whole_with_line_numbers(tmp_path, file, name):
    source, names = SOURCES[file]
    (tmp_path / file).write_text(source)
    done = readdef(name, file, cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, block(file, source, *names[name]), "")


CLASS = (
    "template <class T>\n"
    "class Klass {\n"
    "  Klass() = default;\n"
    "  ~Klass() {}\n"
    "  Klass& operator=(int) { return *this; }\n"
    "};\n"
    "template <class T>\n"
    "Klass<T>::Klass(T v) {}\n"
)


def test_constructors_and_destructors_are_found_by_the_class_name(tmp_path):
    (tmp_path / "a.cpp").write_text(CLASS)
    done = readdef("Klass,Klass::Klass", "a.cpp", cwd=tmp_path)
    spans = ((1, 6), (3, 3), (4, 4), (7, 8))
    assert (done.returncode, done.stdout) == (0, "".join(block("a.cpp", CLASS, *span) for span in spans))


def test_an_operator_is_not_found_by_name(tmp_path):
    (tmp_path / "a.cpp").write_text(CLASS)
    assert readdef("operator", "a.cpp", cwd=tmp_path).returncode == 1


@pytest.mark.parametrize("ext", ["c", "h", "cc", "c++", "cpp", "cu", "cxx", "hh", "hpp", "ino"])
def test_every_c_and_cpp_extension_is_searched_in_a_folder(tmp_path, ext):
    source = "int plain(void) { return 0; }\n"
    (tmp_path / ("a." + ext)).write_text(source)
    (tmp_path / ("latin." + ext)).write_bytes(source.encode() + b"// \xe9\n")
    done = readdef("plain", cwd=tmp_path)
    message = "readdef: not searched: latin.%s (invalidUtf8)\n" % ext
    assert done.stdout.replace("== ./", "== ") == message + block("a." + ext, source, 1, 1)


@pytest.mark.parametrize(
    "config",
    ["ruleDirs: [nope\n", "languageGlobs: {c: ['*.h']}\n"],
    ids=["broken", "h-as-c"],
)
def test_the_sgconfig_of_a_project_is_not_read(tmp_path, config):
    source = "class Klass {\n  void method() {}\n};\n"
    (tmp_path / "sgconfig.yml").write_text(config)
    (tmp_path / "a.h").write_text(source)
    done = readdef("method", "a.h", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, block("a.h", source, 2, 2), "")


def test_a_deeply_nested_misread_file_does_not_overflow_the_stack(tmp_path):
    # Declarators without ";" nest one in the next: what a C grammar makes of some macro-heavy headers.
    source = "".join("API int (*f%d)(int a)\n" % n for n in range(1000)) + "{\n}\nint plain(void) { return 0; }\n"
    (tmp_path / "a.c").write_text(source)
    done = readdef("plain", "a.c", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, block("a.c", source, 1003, 1003), "")


def test_the_second_name_of_a_typedef_is_found(tmp_path):
    source = "typedef unsigned long ul_t, *pul_t;\n"
    (tmp_path / "a.c").write_text(source)
    done = readdef("pul_t", "a.c", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, block("a.c", source, 1, 1), "")


def test_a_java_class_and_its_constructor_share_a_name(tmp_path):
    source = SOURCES["A.java"][0]
    (tmp_path / "A.java").write_text(source)
    assert answer("Klass", "A.java", cwd=tmp_path) == (0, block("A.java", source, 1, 4))
    assert answer("Klass.Klass", "A.java", cwd=tmp_path) == (0, block("A.java", source, 2, 2))


def test_without_a_path_the_current_folder_is_searched_in_a_stable_order(tmp_path):
    (tmp_path / "sub").mkdir()
    for file in ("b.py", "sub/c.py", "a.py"):
        (tmp_path / file).write_text("def same():\n    pass\n")
    done = readdef("same", cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    heads = [line.removeprefix("== ").removeprefix("./") for line in done.stdout.splitlines() if line[:2] == "=="]
    assert heads == ["a.py:1-2", "b.py:1-2", "sub/c.py:1-2"]


@pytest.mark.parametrize("name", ["a$x", "$lead"])
def test_a_name_with_a_dollar_is_found_in_a_folder(tmp_path, name):
    source, names = SOURCES["a.js"]
    (tmp_path / "a.js").write_text(source)
    done = readdef(name, cwd=tmp_path)
    assert (done.returncode, done.stdout) == (0, block("a.js", source, *names[name]))


def test_a_file_type_without_rules_is_reported_only_when_named(tmp_path):
    (tmp_path / "data.json").write_bytes(b'"plain \xe9"\n')
    done = readdef("plain", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (1, "readdef: not found: plain\n", "")
    done = readdef("plain", ".", "data.json", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (2, "")
    assert done.stdout.startswith("readdef: not searched: data.json (invalidUtf8)\n")


# file name -> (source, {name: (first line, last line)}): definitions with a decorator, attribute or annotation
DECORATED = {
    "d.py": (
        "import x\n\n\n"
        "@route(\n    '/',\n    methods=['GET'],\n)\n"
        "def several_lines():\n    pass\n\n\n"
        "@first\n# why\n@second(1)\nasync def stacked():\n    pass\n\n\n"
        "@dataclass\nclass Data:\n    @property\n    def value(self):\n        return 1\n",
        {"several_lines": (4, 9), "stacked": (12, 16), "Data": (19, 23), "value": (21, 23)},
    ),
    "d.rs": (
        "use x;\n"
        "/// about\n"
        "#[derive(Debug)]\n"
        "// why\n"
        "#[cfg(any(\n    unix,\n    windows,\n))]\n"
        "/* more */\n"
        "pub struct Frame;\n"
        "impl Frame {\n    #[inline]\n    fn method(&self) {}\n}\n"
        "#[must_use]\nenum Kind { A }\n"
        "#[repr(C)]\nunion Bits { a: u32 }\n"
        "#[cfg(x)]\ntrait Shape {\n    #[must_use]\n    fn area(&self) -> u32;\n}\n"
        "#[cfg(x)]\ntype Alias = u32;\n"
        "#[cfg(x)]\nstruct Other;\n"
        "fn bare() {}\n",
        {
            "Frame": (2, 10),
            "method": (12, 13),
            "Kind": (15, 16),
            "Bits": (17, 18),
            "Shape": (19, 23),
            "area": (21, 22),
            "Alias": (24, 25),
            "bare": (28, 28),
        },
    ),
    "d.js": (
        "const x = 1;\n"
        "@a(\n  1,\n)\nclass Plain {}\n"
        "@a\n@b\nexport class Exported {}\n"
        "@a\nexport default class Default {}\n"
        "class Host {\n"
        "  @a(1)\n  // why\n  @b\n  method() {}\n"
        "  @a\n  field = () => 1;\n"
        "}\n",
        {"Plain": (2, 5), "Exported": (6, 8), "Default": (9, 10), "method": (12, 15), "field": (16, 17)},
    ),
    "D.java": (
        'class Klass {\n  @Deprecated\n  @SuppressWarnings({\n    "x"\n  })\n  void method() {}\n}\n',
        {"method": (2, 6)},
    ),
    "d.kt": (
        '@Deprecated(\n  "x"\n)\n@Test\nfun top() {}\n@Single\nobject Only\n',
        {"top": (1, 5), "Only": (6, 7)},
    ),
}
DECORATED["d.ts"] = (
    DECORATED["d.js"][0] + "@a\nexport abstract class Abstract {}\n",
    {**DECORATED["d.js"][1], "Abstract": (19, 20)},
)
DECORATED["d.tsx"] = DECORATED["d.ts"]


@pytest.mark.parametrize(("file", "name"), [(file, name) for file, (_, names) in DECORATED.items() for name in names])
def test_a_definition_starts_at_its_first_decorator_or_attribute(tmp_path, file, name):
    source, names = DECORATED[file]
    (tmp_path / file).write_text(source)
    done = readdef(name, file, cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, block(file, source, *names[name]), "")


@pytest.mark.parametrize(
    ("file", "source"),
    [
        ("a.rs", "#[a]\nstruct Other;\nfn wanted() {}\n"),
        ("a.rs", "#[a]\nfn other() {}\n\nfn wanted() {}\n"),
        ("a.ts", "class K {\n  @a\n  other() {}\n  wanted() {}\n}\n"),
        ("a.py", "@a\ndef other():\n    pass\ndef wanted():\n    pass\n"),
    ],
)
def test_the_decorator_of_another_definition_is_not_taken(tmp_path, file, source):
    (tmp_path / file).write_text(source)
    done = readdef("wanted", file, cwd=tmp_path)
    heads = [line for line in done.stdout.splitlines() if line[:2] == "=="]
    line = source[: source.index("wanted")].count("\n") + 1
    assert heads == ["== %s:%d-%d" % (file, line, line + (file == "a.py"))]


@pytest.mark.parametrize(
    ("file", "source"),
    [
        ("a.js", "export default\nfunction wanted() {}\n"),
        ("a.ts", "export default\nclass wanted {}\n"),
    ],
)
def test_an_export_without_a_decorator_is_no_part_of_the_definition(tmp_path, file, source):
    (tmp_path / file).write_text(source)
    assert readdef("wanted", file, cwd=tmp_path).stdout == block(file, source, 2, 2)


@pytest.mark.skipif(shutil.which("true") is None, reason="needs a POSIX system")
def test_the_matches_of_one_definition_give_one_block_in_any_order(tmp_path):
    def match(first, last):
        name = {"text": "plain", "range": {"start": {"line": 1, "column": 4}}}
        where = {"start": {"line": first}, "end": {"line": last, "column": 1}}
        return {"ruleId": "python", "file": "a.py", "range": where, "metaVariables": {"single": {"N": name}}}

    (tmp_path / "a.py").write_text("@a\ndef plain():\n    pass\n")
    stand_in(tmp_path, "print(%r)\n" % json.dumps([match(1, 2), match(0, 0)]))
    done = readdef("plain", "a.py", cwd=tmp_path, path=tmp_path)
    assert done.stdout.splitlines()[0] == "== a.py:1-3"
