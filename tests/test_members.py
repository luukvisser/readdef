"""readdef: JavaScript functions set to a member."""

import pytest
from helpers import answer, block, readdef

# Functions and classes set to a member, and expressions with a name of their own; what is asked -> (first, last line)
ASSIGNED = (
    "var res = exports;\n"
    "/** JSON. */\n"
    "res.json = function json(obj) {\n"
    "  function helper() {}\n"
    "};\n"
    "res.contentType =\n"
    "res.type = function contentType(type) {};\n"
    "res.send = function sendIt(body) {\n"
    "  function inner() {}\n"
    "};\n"
    "exports.compile = function (val) {};\n"
    "module.exports.arrow = () => 1;\n"
    "Foo.prototype.bar = async function () {};\n"
    "function Foo() {\n"
    "  this.baz = function () {};\n"
    "}\n"
    "class Box {\n"
    "  constructor() {\n"
    "    this.qux = () => {};\n"
    "  }\n"
    "}\n"
    "defineGetter(req, 'subdomains', function subdomains() {\n"
    "  function deep() {}\n"
    "});\n"
    "a.gen = function* () {};\n"
    "a.memo = React.memo(() => 1);\n"
    "a.Klass = class {\n"
    "  member() {}\n"
    "};\n"
    "var kept = exports.both = function () {\n"
    "};\n"
    "a.first = function () {}, a.second = function () {\n"
    "};\n"
    "$.fn.plugin = function () {};\n"
    "const named = function other() {\n"
    "  function within() {}\n"
    "};\n"
    "a.outer =\n"
    "a.alias = function () {};\n"
)


BY_MEMBER = {
    "json": (2, 5),
    "res::json": (2, 5),  # .json is a file suffix
    "json.helper": (4, 4),
    "contentType": (6, 7),
    "type": (6, 7),
    "res.type": (6, 7),
    "send": (8, 10),
    "sendIt": (8, 10),
    "res.send": (8, 10),
    "send.inner": (9, 9),
    "exports.compile": (11, 11),
    "exports.arrow": (12, 12),
    "module.exports.arrow": (12, 12),
    "Foo.bar": (13, 13),
    "Foo.prototype.bar": (13, 13),
    "Foo.baz": (15, 15),
    "this.baz": (15, 15),
    "Box.qux": (19, 19),
    "Box.constructor.qux": (19, 19),
    "subdomains": (22, 24),
    "subdomains.deep": (23, 23),
    "gen": (25, 25),
    "memo": (26, 26),
    "Klass": (27, 29),
    "Klass.member": (28, 28),
    "both": (30, 31),
    "first": (32, 32),
    "second": (32, 33),
    "$.fn.plugin": (34, 34),
    "named.within": (36, 36),
    "outer": (38, 39),
    "alias": (38, 39),
}


@pytest.mark.parametrize("file", ["a.js", "a.ts", "a.tsx"])
def test_a_function_set_to_a_member_is_found_by_its_names_from_the_statement_on(tmp_path, file):
    (tmp_path / file).write_text(ASSIGNED)
    for asked, span in BY_MEMBER.items():
        assert answer(asked, file, cwd=tmp_path) == (0, block(file, ASSIGNED, *span)), asked


@pytest.mark.parametrize(
    ("line", "span"),
    [
        (3, (2, 5)),
        (4, (4, 4)),
        (5, (2, 5)),
        (6, (6, 7)),
        (9, (9, 9)),
        (10, (8, 10)),
        (19, (19, 19)),
        (23, (23, 23)),
        (24, (22, 24)),
    ],
)
def test_a_line_in_a_function_set_to_a_member_gives_the_innermost_one(tmp_path, line, span):
    (tmp_path / "a.js").write_text(ASSIGNED)
    assert answer("a.js:%d" % line, cwd=tmp_path) == (0, block("a.js", ASSIGNED, *span))


def test_e_prints_a_function_set_to_a_member_and_not_a_class(tmp_path):
    source = "res.json = function (obj) {\n  return one;\n};\na.Klass = class {\n  static two = 2;\n};\n"
    (tmp_path / "a.js").write_text(source)
    assert answer("-e", "one|two", "a.js", cwd=tmp_path) == (
        0,
        "a.js:5:  static two = 2;\n" + block("a.js", source, 1, 3),
    )


def test_a_long_class_set_to_a_member_is_printed_as_its_header_and_members(tmp_path):
    source = "a.Big = class {\n" + "  m() {\n  }\n" * 75 + "  static p = 1;\n};\n"
    (tmp_path / "a.js").write_text(source)
    done = readdef("a.js:152", cwd=tmp_path)
    assert done.stdout.startswith(block("a.js", source, 1, 1) + "readdef: Big runs to line 153"), done.stdout


def test_the_names_of_one_chain_asked_together_are_all_found(tmp_path):
    (tmp_path / "a.js").write_text(ASSIGNED)
    both = block("a.js", ASSIGNED, 6, 7) + block("a.js", ASSIGNED, 32, 32) + block("a.js", ASSIGNED, 32, 33)
    assert answer("contentType,type,first,second", "a.js", cwd=tmp_path) == (0, both)


# Look-alikes: nothing here is a definition of `no`.
NOT_ASSIGNED = [
    "a.no = 5;",
    "a.no = require('x');",
    "a.no = other;",
    "a.no = called(function () {});",
    "a.no = { key: () => 1 };",
    "a['no'] = function () {};",
    "a[no] = function () {};",
    "a.no += function () {};",
    "if (a.no === function () {}) {}",
    "a.no.deeper = function () {};",
    "a.x = b.no || function () {};",
    "this.#no = function () {};",
    "no = function () {};",
    "call(a.no, function () {});",
]


@pytest.mark.parametrize("file", ["a.js", "a.ts"])
def test_what_only_looks_like_a_function_set_to_a_member_is_not_found(tmp_path, file):
    (tmp_path / file).write_text("class A {\n  #no;\n  run() {\n    %s\n  }\n}\n" % "\n    ".join(NOT_ASSIGNED))
    done = readdef("no", file, cwd=tmp_path)
    assert (done.returncode, done.stdout.startswith("readdef: not found: no")) == (1, True), done.stdout
