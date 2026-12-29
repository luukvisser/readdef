"""What ast-grep prints for readdef's rules grows with the number of matches, not with that times the file's size."""

import importlib.util
import json
import shutil
import subprocess

import pytest
from helpers import CORE, answer

spec = importlib.util.spec_from_file_location("readdef_core_rules", CORE)
assert spec and spec.loader
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)
AST_GREP = shutil.which("ast-grep") or "ast-grep"

MANY = 400
TEXT = "v" * 60


def lines(template, count=MANY):
    return "".join(template % n for n in range(count))


# file -> a source with MANY constants or members, each on a line of its own
CONSTANTS = {
    "a.py": lines(f"X%d = '{TEXT}'\n"),
    "a.js": lines(f"const x%d = '{TEXT}';\n"),
    "a.ts": "namespace Space {\n" + lines(f"  export const x%d = '{TEXT}';\n") + "}\n",
    "a.go": "package p\n\nconst (\n"
    + lines(f'\tA%d = "{TEXT}"\n')
    + "\tBare\n)\n\nvar (\n"
    + lines(f'\tb%d = "{TEXT}"\n')
    + ")\n\n"
    + lines(f'const C%d = "{TEXT}"\n'),
    "a.c": "#ifndef GUARD\n#define GUARD\n" + lines(f'static const char *x%d = "{TEXT}";\n') + "#endif\n",
    "a.cpp": "namespace space {\n" + lines(f'const char *x%d = "{TEXT}";\n') + "}\n",
    "A.java": "class A {\n" + lines(f'    static final String X%d = "{TEXT}";\n') + "}\n",
    "a.kt": "object Holder {\n" + lines(f'    val x%d = "{TEXT}"\n') + "}\n",
    "a.rs": lines(f'const X%d: &str = "{TEXT}";\n'),
    "a.sh": lines(f"X%d='{TEXT}'\n"),
}

# file -> a source with MANY top-level statements, or members of a namespace or guard
STATEMENTS = {
    "a.py": lines(f"f(%d, '{TEXT}')\n"),
    "a.js": lines(f"function f%d() {{ return '{TEXT}'; }}\n"),
    "a.ts": "namespace Space {\n" + lines(f"  export function f%d() {{ return '{TEXT}'; }}\n") + "}\n",
    "a.cpp": "namespace space {\n" + lines(f'int f%d() {{ return sizeof "{TEXT}"; }}\n') + "}\n",
    "a.rs": "mod inner {\n" + lines(f'    fn f%d() -> &str {{ "{TEXT}" }}\n') + "}\n",
    "a.go": "package p\n\n" + lines(f'func F%d() string {{ return "{TEXT}" }}\n'),
}


def printed(folder, file, source, rules):
    """The JSON of `rules(languages)` on `source`, which is written to `file` in `folder`."""
    path = folder / file
    path.write_text(source)
    command = [AST_GREP, "scan", "--inline-rules", rules(core.languages_of([str(path)]))]
    return subprocess.run([*command, "--json=compact", str(path)], capture_output=True, check=True).stdout


@pytest.mark.parametrize("file", CONSTANTS)
def test_many_constants_give_output_in_proportion_to_their_number(tmp_path, file):
    out = printed(tmp_path, file, CONSTANTS[file], lambda found: core.rules([core.IDENT.pattern], languages=found))
    assert len(json.loads(out)) >= MANY
    # A match that held the file, about 30,000 bytes, would pass this many times over.
    assert len(out) < 4000 * len(json.loads(out)), len(out)


@pytest.mark.parametrize("file", STATEMENTS)
def test_many_statements_give_output_in_proportion_to_their_number(tmp_path, file):
    out = printed(tmp_path, file, STATEMENTS[file], core.statement_rules)
    assert len(json.loads(out)) >= MANY
    assert len(out) < 4000 * len(json.loads(out)), len(out)


def test_a_go_constant_without_a_value_still_names_its_group(tmp_path):
    (tmp_path / "a.go").write_text("package p\n\nconst (\n\tA = iota\n\tB\n\tC\n)\n\nconst D = 1\n")
    assert answer("B", "a.go", cwd=tmp_path) == (0, "== a.go:5-5\n5:\tB\nin group a.go:3-7\n")
    assert answer("D", "a.go", cwd=tmp_path) == (0, "== a.go:9-9\n9:const D = 1\n")
