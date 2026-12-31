"""readdef: what counts as a definition and how it is printed."""

import json
import os
import re
import shutil

import pytest
from helpers import SOURCES, answer, block, needs_scripts, readdef, stand_in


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


TABLE = "#define TABLE_SIZE 3\nstatic int table[TABLE_SIZE] = {\n    1,\n    2,\n};\n"


@pytest.mark.parametrize(
    "config",
    ["ruleDirs: [nope\n", "languageGlobs: {python: ['*.c', '*.h']}\n", "utilDirs: [no-such-folder]\n"],
    ids=["broken", "c-as-python", "missing-utils"],
)
@pytest.mark.parametrize("name", ["t.c", "t.h"])
def test_the_sgconfig_above_the_current_folder_does_not_change_a_statement(tmp_path, config, name):
    """A C or C++ line outside every definition prints its statement, found by a search of its own."""
    (tmp_path / "sgconfig.yml").write_text(config)
    (tmp_path / "w").mkdir()
    (tmp_path / "w" / name).write_text(TABLE)
    printed = block(name, TABLE, 2, 5)
    for arguments in ([f"{name}:4"], ["-e", "2,", name]):
        done = readdef(*arguments, cwd=tmp_path / "w")
        assert (done.returncode, done.stdout, done.stderr) == (0, printed, ""), arguments


# Each run adds its arguments to a log.
ARGUMENTS = (
    "import json, os, sys\nwith open(%r, 'a') as log:\n    print(json.dumps(sys.argv[1:]), file=log)\n"
    "os.execv(%r, [%r, *sys.argv[1:]])\n"
)
# /dev/null, or a file of readdef's own in the temporary folder.
OWN_CONFIG = re.compile(re.escape(os.devnull) + r"|.*/readdef-[0-9a-f]{16}/sgconfig\.yml")


@needs_scripts
def test_every_ast_grep_run_gets_a_configuration_of_readdef(tmp_path):
    """Without one, ast-grep reads the sgconfig.yml above the current folder, and in a project that is trusted it loads
    the native library named there.
    """
    (tmp_path / "bin").mkdir()
    log = tmp_path / "bin" / "log"
    real = shutil.which("ast-grep")
    stand_in(tmp_path / "bin", ARGUMENTS % (str(log), real, real))
    path = "%s%s%s" % (tmp_path / "bin", os.pathsep, os.environ["PATH"])
    (tmp_path / "sgconfig.yml").write_text("ruleDirs: [nope\n")
    work = tmp_path / "w"
    (work / "other").mkdir(parents=True)
    (work / "other" / "far.py").write_text("def far():\n    pass\n")
    (work / "a.h").write_text("void f() {}\n")
    (work / "t.c").write_text(TABLE)
    (work / "a.py").write_text("def f():\n    pass\n")
    (work / "tool").write_text("#!/usr/bin/env python3\ndef f():\n    pass\n")
    # The text `/* here</p>` reads as a comment that leaves a tag open: ast-grep is asked what the comments are.
    (work / "j.jsx").write_text("function j() {\n  return <p>src/* here</p>;\n}\n/* end */\n")
    for arguments, code in (
        (["f", "a.h", "a.py", "tool"], 0),
        (["t.c:4"], 0),
        (["-e", "2,", "."], 0),
        (["far", "a.py"], 1),
        (["--code", "j", "j.jsx"], 0),
        (["--code", "f", "tool"], 0),
    ):
        done = readdef(*arguments, cwd=work, path=path)
        assert (done.returncode, done.stderr) == (code, ""), arguments
        runs = [json.loads(line) for line in log.read_text().splitlines()]
        log.unlink()
        assert runs, arguments
        for run in runs:
            assert "--config" in run, arguments
            assert OWN_CONFIG.fullmatch(run[run.index("--config") + 1]), arguments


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


@needs_scripts
def test_the_matches_of_one_definition_give_one_block_in_any_order(tmp_path):
    def match(first, last):
        name = {"text": "plain", "range": {"start": {"line": 1, "column": 4}}}
        where = {"start": {"line": first}, "end": {"line": last, "column": 1}}
        return {"ruleId": "python", "file": "a.py", "range": where, "metaVariables": {"single": {"N": name}}}

    (tmp_path / "a.py").write_text("@a\ndef plain():\n    pass\n")
    stand_in(tmp_path, "print(%r)\n" % json.dumps([match(1, 2), match(0, 0)]))
    done = readdef("plain", "a.py", cwd=tmp_path, path=tmp_path)
    assert done.stdout.splitlines()[0] == "== a.py:1-3"


def test_a_go_closure_is_found_by_the_name_given_to_it(tmp_path):
    source = (
        "package p\n\nfunc outer() int {\n\twalk := func(n int) int {\n\t\treturn n\n\t}\n"
        '\tcount := len("")\n\treturn walk(count)\n}\n'
    )
    (tmp_path / "a.go").write_text(source)
    assert readdef("walk", "a.go", cwd=tmp_path).stdout == block("a.go", source, 4, 6)
    assert "4-6   walk := func(n int) int {" in readdef("--outline", "a.go", cwd=tmp_path).stdout
    # A local that holds no closure stays no result.
    assert readdef("count", "a.go", cwd=tmp_path).stdout.startswith("readdef: not found: count")


def test_a_block_declared_by_a_rust_macro_is_found_by_its_name(tmp_path):
    source = (
        "#[cfg(unix)]\nrgtest!(one, |dir: Dir| {\n    target(dir);\n});\n\n"
        "mod m {\n    rgtest!(two, |dir| {});\n}\n\nfn f() {\n    check!(three, {\n        4\n    });\n}\n"
    )
    (tmp_path / "a.rs").write_text(source)
    assert readdef("one", "a.rs", cwd=tmp_path).stdout == block("a.rs", source, 1, 4)
    outline = readdef("--outline", "a.rs", cwd=tmp_path).stdout
    assert (
        outline
        == "== a.rs\n1-4 rgtest!(one, |dir: Dir| {\n" + "6-8 mod m {\n7   rgtest!(two, |dir| {});\n10-14 fn f() {\n"
    )
    # A macro call inside a function declares nothing.
    assert readdef("three", "a.rs", cwd=tmp_path).stdout.startswith("readdef: not found: three")
    called = readdef("--callers", "target", "a.rs", cwd=tmp_path).stdout
    said = "readdef: no call found: target; written only where calls are not read:\n"
    assert called.startswith(said + "a.rs:3: one:     target(dir);\n")


def test_a_rust_module_is_found_by_its_name(tmp_path):
    source = "mod needle_mod;\n\n#[cfg(test)]\nmod tests {\n    use super::*;\n\n    const X: u8 = 1;\n}\n"
    (tmp_path / "a.rs").write_text(source)
    assert readdef("needle_mod", "a.rs", cwd=tmp_path).stdout == block("a.rs", source, 1, 1)
    assert readdef("tests", "a.rs", cwd=tmp_path).stdout == block("a.rs", source, 3, 8)
    outline = readdef("--outline", "a.rs", cwd=tmp_path).stdout
    assert outline == "== a.rs\n1 mod needle_mod;\n3-8 mod tests {\n7   const X: u8 = 1;\n"
    # A line inside it prints what is there, not the module.
    assert readdef("a.rs:5", cwd=tmp_path).stdout == block("a.rs", source, 5, 5)
    assert readdef("a.rs:1", cwd=tmp_path).stdout == block("a.rs", source, 1, 1)


def test_a_name_in_a_rust_module_is_said_with_the_module_once(tmp_path):
    (tmp_path / "a.rs").write_text("mod outer {\n    pub fn run() {}\n}\n")
    out = readdef("other::run", "a.rs", cwd=tmp_path).stdout
    assert "found: outer::run a.rs:2" in out


def test_a_large_inline_rust_module_asked_by_name_stays_within_the_limit(tmp_path):
    body = "".join(f'    const C{n}: &str = "{"x" * 60}";\n' for n in range(600))
    (tmp_path / "a.rs").write_text(f"mod huge {{\n{body}}}\n")
    done = readdef("huge", "a.rs", cwd=tmp_path)
    assert done.returncode == 0
    assert len(done.stdout) <= 29_000
    assert "a.rs:1" in done.stdout


def test_a_folder_named_first_stays_the_folder_beside_a_module_of_its_name(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "t.rs").write_text("fn wanted() {}\n")
    (tmp_path / "a.rs").write_text("mod tests {\n    fn other() {}\n}\n\nfn wanted() {}\n")
    out = readdef("tests", "wanted", cwd=tmp_path).stdout
    assert "tests/t.rs" in out
    assert "mod tests" not in out
    assert "== a.rs" not in out


@pytest.mark.parametrize(
    ("statement", "names"),
    [
        ("var c = func() {\n\t}", ["c"]),
        ("a, b := func() {}, func() {\n\t}", ["a", "b"]),
        ("var d, e = func() {}, func() {}", ["d", "e"]),
        ("var (\n\t\tg = func() {}\n\t)", ["g"]),
    ],
)
def test_every_name_a_go_statement_gives_a_closure_is_found(tmp_path, statement, names):
    source = f"package p\n\nfunc outer() {{\n\t{statement}\n}}\n"
    (tmp_path / "a.go").write_text(source)
    for name in names:
        done = readdef(name, "a.go", cwd=tmp_path)
        assert done.returncode == 0 and f"{name}" in done.stdout.split("\n", 1)[1], done.stdout
        assert done.stdout.startswith("== a.go:"), done.stdout
