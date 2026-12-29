"""A folder lookup gives ast-grep only the Python files that can define the name, and prints what it did before."""

import importlib

import pytest
from helpers import CORE, answer

FORMS = {
    "next_line": "def\\\n    wanted():\n    pass\n",
    "class_next_line": "class \\\n  wanted:\n    pass\n",
    "decorated": "@dec\nasync def wanted():\n    pass\n",
    "alias": "type wanted[T] = list[T]\n",
    "plain": "wanted = 1\n",
    "annotated": "wanted: int\n",
    "chained": "other = wanted = 1\n",
    "first_target": "wanted, other = f()\n",
    "bracketed": "(wanted, other) = f()\n",
    "nested": "(other, (more, wanted)) = f()\n",
    "lines": "(\n    other,  # one\n    wanted,  # two\n) = f()\n",
    "comment_before_comma": "(\n    wanted  # one\n    , other\n) = f()\n",
    "subscript": "wanted, d['k=#'] = f()\n",
    "continued": "other, wanted \\\n    = 1, 2\n",
    "after_colon": "if x: wanted = 1\n",
    "marked": "\ufeffwanted = 1\n",
}
USES = (
    "from here import wanted\nfrom there import (\n    other,\n    wanted,\n)\n\n\n"
    "def f(a: wanted) -> wanted:\n    return wanted(a, b)\n\n\nx = 1\n"
)


@pytest.fixture
def core(monkeypatch):
    monkeypatch.syspath_prepend(str(CORE.parent))
    return importlib.import_module("readdef_core")


@pytest.mark.parametrize("source", FORMS.values(), ids=FORMS)
def test_a_folder_lookup_finds_every_form_of_a_definition(tmp_path, source):
    (tmp_path / "a.py").write_text(source, encoding="utf-8")
    (tmp_path / "uses.py").write_text(USES)
    code, out = answer("wanted", ".", cwd=tmp_path)
    assert code == 0 and "== ./a.py:" in out.replace("== a.py", "== ./a.py") and "uses.py" not in out, out


def test_a_file_that_only_uses_the_name_is_not_parsed(tmp_path, core):
    (tmp_path / "uses.py").write_text(USES)
    assert not core.may_define(str(tmp_path / "uses.py"), ["wanted"])


def test_a_file_that_cannot_be_searched_is_still_named(tmp_path):
    (tmp_path / "a.py").write_text("def wanted():\n    pass\n")
    (tmp_path / "latin.py").write_bytes(b"print(wanted)  # \xe9\n")
    code, out = answer("wanted", ".", cwd=tmp_path)
    assert code == 0 and "not searched" in out and "latin.py" in out, out


@pytest.mark.parametrize("names", [("nosuch",), ("wanted", "nosuch")])
def test_a_name_that_is_not_found_is_reported_as_from_a_search_of_every_file(tmp_path, names):
    (tmp_path / "a.py").write_text("def wanted():\n    pass\n")
    (tmp_path / "uses.py").write_text("print(nosuch)\n")
    _, out = answer(*names, ".", cwd=tmp_path)
    assert "not found: nosuch" in out and "uses.py" in out, out
