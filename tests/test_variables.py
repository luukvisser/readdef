"""readdef: constants, variables and enums."""

import pytest
from helpers import block, readdef

# file name -> (source, {name: (first line, last line)}) of constants, variables and enums
VARIABLES = {
    "v.py": (
        'PLAIN = 1\nTABLE = {\n    "a": 1,\n}\ntyped: int = 2\ndeclared: str\nleft, (inner, last) = 1, (2, 3)\n'
        "if PLAIN:\n    guarded = 1\nclass Klass:\n    member = 1\n",
        {
            "PLAIN": (1, 1),
            "TABLE": (2, 4),
            "typed": (5, 5),
            "declared": (6, 6),
            "left": (7, 7),
            "last": (7, 7),
            "guarded": (9, 9),
            "member": (11, 11),
        },
    ),
    "v.js": (
        "const first = 1, second = 2;\nexport const table = {\n  a: 1,\n};\nlet later;\nvar old = [];\n",
        {"first": (1, 1), "second": (1, 1), "table": (2, 4), "later": (5, 5), "old": (6, 6)},
    ),
    "v.ts": (
        "export const list = [\n  1,\n] as const;\nenum Kind {\n  A,\n}\nexport const enum Flag { B }\n"
        "declare enum Outer {}\nnamespace Space {\n  export const inside = 1;\n}\n"
        "declare const ambient: number;\ndeclare global {\n  var shared: number;\n}\n",
        {
            "list": (1, 3),
            "Kind": (4, 6),
            "Flag": (7, 7),
            "Outer": (8, 8),
            "inside": (10, 10),
            "ambient": (12, 12),
            "shared": (14, 14),
        },
    ),
    "v.tsx": ("export const Style = {\n  a: 1,\n};\nenum Tab { A }\n", {"Style": (1, 3), "Tab": (4, 4)}),
    "v.go": (
        'package p\n\nconst Alone = 1\nconst one, two = 1, 2\nvar Table = map[string]int{\n\t"a": 1,\n}\n'
        'const (\n\tFirst = "f"\n\tSecond = "s"\n)\nvar (\n\tx, y int\n)\n',
        {
            "Alone": (3, 3),
            "one": (4, 4),
            "two": (4, 4),
            "Table": (5, 7),
            "First": (9, 9),
            "Second": (10, 10),
            "x": (13, 13),
            "y": (13, 13),
        },
    ),
    "v.rs": (
        "const LIMIT: u32 = 1;\n#[cfg(unix)]\npub static TABLE: [u8; 2] = [\n    1, 2,\n];\n"
        "impl S {\n    const MEMBER: u32 = 3;\n}\nenum Kind {\n    A,\n}\n",
        {"LIMIT": (1, 1), "TABLE": (2, 5), "MEMBER": (7, 7), "Kind": (9, 11)},
    ),
    "v.kt": (
        "const val LIMIT = 1\nval table = mapOf(\n    1 to 2,\n)\nvar computed: Int\n    get() = 1\n"
        '    set(value) {}\nobject Keys {\n    const val KEY = "k"\n}\nclass Host {\n    companion object {\n'
        "        @JvmField\n        val shared = 1\n    }\n}\nenum class Kind { A }\n",
        {"LIMIT": (1, 1), "table": (2, 4), "computed": (5, 7), "KEY": (9, 9), "shared": (13, 14), "Kind": (17, 17)},
    ),
    "V.java": (
        "class V {\n    @Deprecated\n    private static final int[] TABLE = {\n        1,\n    };\n"
        "    int first, second = 2;\n}\ninterface I {\n    int FIXED = 3;\n}\nenum Kind { A }\n",
        {"TABLE": (2, 5), "first": (6, 6), "second": (6, 6), "FIXED": (9, 9), "Kind": (11, 11)},
    ),
    "v.c": (
        'int plain = 1, second;\nstatic const char *names[] = {\n    "a",\n};\nint (*handler)(int) = 0;\n'
        "#ifdef X\nstruct frame current;\n#endif\nenum kind { A };\n",
        {"plain": (1, 1), "second": (1, 1), "names": (2, 4), "handler": (5, 5), "current": (7, 7), "kind": (9, 9)},
    ),
    "v.cpp": (
        'namespace n {\nconstexpr int limit = 1;\n}\nextern "C" {\nint shared;\n}\nint Klass::count{0};\n'
        "template <class T>\nconstexpr bool small = true;\nextern int set = 1;\n",
        {"limit": (2, 2), "shared": (5, 5), "count": (7, 7), "small": (8, 9), "set": (10, 10)},
    ),
    "v.sh": (
        "PLAIN=1\nexport SHARED=2\nreadonly FIXED=3\ndeclare -A TABLE=(\n    [a]=1\n)\nif true; then\n"
        "    guarded=1\nfi\n",
        {"PLAIN": (1, 1), "SHARED": (2, 2), "FIXED": (3, 3), "TABLE": (4, 6), "guarded": (8, 8)},
    ),
}


@pytest.mark.parametrize(("file", "name"), [(file, name) for file, (_, names) in VARIABLES.items() for name in names])
def test_a_constant_variable_or_enum_is_printed_whole(tmp_path, file, name):
    source, names = VARIABLES[file]
    (tmp_path / file).write_text(source)
    done = readdef(name, file, cwd=tmp_path)
    printed = block(file, source, *names[name])
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == printed


@pytest.mark.parametrize("file", VARIABLES)
def test_all_variables_of_a_file_are_found_in_one_search(tmp_path, file):
    source, names = VARIABLES[file]
    (tmp_path / file).write_text(source)
    done = readdef(",".join(names), file, cwd=tmp_path)
    spans = sorted(set(names.values()))
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == "".join(block(file, source, *span) for span in spans)


@pytest.mark.parametrize(
    ("file", "source"),
    [
        ("a.py", "def f():\n    wanted = 1\n    wanted, b = 1, 2\n    class K:\n        wanted = 2\n"),
        ("a.py", "x.wanted = 1\nx[wanted] = 1\nf(wanted=1)\nfor wanted in x:\n    pass\n"),
        ("a.js", "function f() {\n  const wanted = 1;\n}\nif (x) {\n  let wanted = 2;\n}\n"),
        ("a.js", "for (let wanted = 0; wanted < 1; wanted++) {}\nexport default function () {\n  var wanted;\n}\n"),
        ("a.js", 'const wanted = require("wanted");\nvar wanted = require("x").y;\nconst { wanted: b } = c;\n'),
        ("a.ts", 'const wanted = await import("x");\nfunction f() {\n  const wanted = 1;\n}\n'),
        ("a.go", "package p\n\nfunc f() {\n\tconst wanted = 1\n\tvar wanted int\n\twanted := 2\n}\n"),
        ("a.rs", "fn f() {\n    let wanted = 1;\n    #[cfg(unix)]\n    const wanted: u8 = 1;\n}\n"),
        ("a.kt", "fun f() {\n    val wanted = 1\n}\nclass K {\n    val wanted = 2\n}\n"),
        ("A.java", "class K {\n    void f() {\n        int wanted = 1;\n    }\n}\n"),
        ("a.c", "void f(void) {\n    int wanted = 1;\n#ifdef X\n    int wanted = 2;\n#endif\n}\n"),
        ("a.c", "extern int wanted;\nint f(int wanted);\nwanted value;\nstruct wanted other;\n"),
        ("a.cpp", "void f() {\n  auto g = [] { int wanted = 1; };\n}\n"),
        ("a.sh", "f() {\n  local wanted=1\n  wanted=2\n}\nwanted=3 command\n(wanted=4)\nx=$(wanted=5; echo)\n"),
    ],
)
def test_a_local_variable_is_not_printed(tmp_path, file, source):
    (tmp_path / file).write_text(source)
    done = readdef("wanted", file, cwd=tmp_path)
    assert (done.returncode, done.stderr) == (1, "")
    assert done.stdout.startswith("readdef: not found: wanted") and "==" not in done.stdout


@pytest.mark.parametrize(("file", "comment"), [("a.py", "#"), ("a.sh", "#")])
def test_of_several_assignments_the_first_is_printed_and_the_others_are_listed(tmp_path, file, comment):
    source = f"list=1\n{comment} between\nlist=2\nother=0\nlist=3\n"
    (tmp_path / file).write_text(source)
    done = readdef("list", file, cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == block(file, source, 1, 1) + f"list also assigned: {file}:3, {file}:5\n"


def test_many_assignments_in_one_file_do_not_count_as_many_definitions(tmp_path):
    (tmp_path / "a.sh").write_text("out=1\n" * 60)
    done = readdef("out", cwd=tmp_path)
    listed = ", ".join(f"a.sh:{n}" for n in range(2, 52))
    assert done.stdout == f"== a.sh:1-1\n1:out=1\nout also assigned: {listed} and 9 more\n"


def test_a_function_and_a_variable_with_one_name_are_both_printed(tmp_path):
    source = "def wanted():\n    pass\n\n\nwanted = 1\n"
    (tmp_path / "a.py").write_text(source)
    done = readdef("wanted", "a.py", cwd=tmp_path)
    assert done.stdout == block("a.py", source, 1, 2) + block("a.py", source, 5, 5)


@pytest.mark.parametrize("entry", ["B", "C"])
def test_a_go_constant_without_a_value_says_where_its_group_is(tmp_path, entry):
    source = "package p\n\nconst (\n\tA = iota\n\tB\n\tC\n)\n"
    (tmp_path / "a.go").write_text(source)
    line = {"B": 5, "C": 6}[entry]
    done = readdef(entry, "a.go", cwd=tmp_path)
    assert done.stdout == block("a.go", source, line, line) + "in group a.go:3-7\n"


def test_a_variable_behind_a_macro_is_found_in_c(tmp_path):
    source = "static API_EXPORT const int wanted = 1;\n"
    (tmp_path / "a.c").write_text(source)
    done = readdef("wanted", "a.c", cwd=tmp_path)
    assert done.stdout == block("a.c", source, 1, 1)


def test_a_variable_of_a_namespace_that_the_grammar_cannot_read_as_a_whole_is_found(tmp_path):
    source = "namespace a {\nnamespace {\nint wanted = 1;\n"
    (tmp_path / "a.cc").write_text(source)
    done = readdef("wanted", "a.cc", cwd=tmp_path)
    assert done.stdout == block("a.cc", source, 3, 3)


def test_an_indented_variable_that_a_lost_brace_lifts_out_of_its_function_is_not_printed(tmp_path):
    source = (
        "API_BEGIN\n * a (b) c\n */\ntemplate <typename T> class view {\n  view() : data_(0) {}\n"
        "      : data_(s), size_(count) {}\n#if A(x) || B\n      size_ = f(s);\n    size_t wanted = 0;\n"
    )
    (tmp_path / "a.h").write_text(source)
    done = readdef("wanted", "a.h", cwd=tmp_path)
    # The nodes that do not parse end at line 6, too far from the word to be given as the reason.
    assert (done.returncode, done.stdout) == (1, "readdef: not found: wanted; the word is at a.h:9\n")
