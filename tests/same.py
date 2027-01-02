"""Compare what two readdef source trees print, call by call: python tests/same.py OLD [NEW]

OLD and NEW are each a folder with the sources (a checkout or its src/) or else a git revision of this repository; NEW
is the working tree unless given. Each call below runs with both on the same input files: tests/fixtures and FILES.
Compared are stdout, stderr, the exit status (MCP: the reply's text and isError, and the server's), how often rg and
ast-grep were started, and each start of git with its arguments, folder and GIT_ variables. A call whose result differs
between two runs of OLD is named and not compared. NEW also makes the calls of the command line in one process, one
after the other, where each must say what it says alone. Exit 1 when a call differs, 2 when the comparison cannot run.
Needs rg and ast-grep on PATH; `uv run` gives the locked ast-grep. Where a shell script is no program (Windows), the MCP
calls and the start counts are left out.
"""

import argparse
import collections
import concurrent.futures
import difflib
import json
import os
import pathlib
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from typing import NamedTuple

ROOT = pathlib.Path(__file__).resolve().parents[1]
NEEDED = ("readdef", "readdef_core.py", "readdef_mcp.py", "readdef_start.py")
SHOWN = 20  # the lines of a difference that are printed


def lines(count, line="    pass\n"):
    return line * count


# path below the input folder -> content; fixtures/ beside them is a copy of tests/fixtures
FILES: dict[str, str | bytes] = {
    "proj/app.py": '"""The app."""\n\nimport os\n\nfrom base import Base\n\nLIMIT = 10\n\n\n# Reads the config.\n'
    "@cached\ndef load_config(path):\n    return parse_args(path)\n\n\ndef parse_args(argv):\n"
    '    """Parse them."""\n    # nothing to do\n    return argv\n\n\nclass Config(Base):\n'
    '    def load(self):\n        return load_config("x")\n\n\nasync def main():\n    Config().load()\n'
    "    parse_args([])\n    run(load_config)\n",
    "proj/base.py": "class Base:\n    def save(self):\n        return self.load()\n\n\n"
    "def get_value(key):\n    return key\n",
    "proj/util.py": "def helper():\n    value = get_value(1)\n    return value\n\n\ndef get_values():\n    return []\n"
    "\n\ndef helper_two():\n    return helper(), helper()\n",
    "proj/tests/test_app.py": "def test_load():\n    assert load_config('a')\n\n\ndef parse_args():\n    pass\n",
    "proj/.gitignore": "ignored.py\n",
    "proj/ignored.py": "def load_config():\n    pass\n\n\ndef only_ignored():\n    pass\n",
    "proj/.hidden.py": "def only_hidden():\n    pass\n",
    "proj/web.js": "const res = {};\nres.json = function () {\n  return render(1);\n};\n\nclass View {\n"
    "  render(x) {\n    return x;\n  }\n}\n\nexport const render = (x) => new View().render(x);\n",
    "proj/main.go": "package main\n\ntype Server struct{}\n\n// Start starts.\nfunc (s *Server) Start() {\n"
    "\trender()\n}\n",
    "proj/lib.rs": "pub struct Frame;\n\nimpl Frame {\n    pub fn r#type(&self) -> u8 {\n        0\n    }\n}\n",
    "proj/c/dev.c": '#include "dev.h"\n\n#define TWICE(x) \\\n    ((x) * 2)\n\nint dev_open(int a)\n{\n'
    "#ifdef OLD\n  if (a) {\n#else\n  if (!a) {\n#endif\n    return TWICE(a);\n  }\n  return 0;\n}\n",
    "proj/c/dev.h": "#ifndef DEV_H\n#define DEV_H\nint dev_open(int a);\nstruct dev { int fd; };\n#endif\n",
    "proj/twice.py": "MODE = 1\nprint(MODE)\nMODE = 2\n",
    "proj/notes.py": "# about\n" * 40 + "def commented():\n    pass\n",
    # the braces of the two preprocessor branches do not match
    "proj/c/branch.c": "int branched(int a) {\n  if (a) {\n#ifndef NEW\n    g();\n#else\n    h();\n  }\n"
    "#endif\n}\n  return 0;\n}\n",
    "proj/run": "#!/usr/bin/env bash\nstart-all() {\n    echo start\n}\nstart-all\n",
    "proj/settings.toml": '[tool]\nname = "x"\n',
    "proj/crlf.py": "def carriage():\r\n    return 1\r\n",
    "proj/bom.py": "\ufeffdef marked():\n    return 1\n",
    "my dir/a file.py": "def spaced():\n    pass\n",
    "long/long.py": "def long_one(items):\n    total = 0\n"
    + "".join(
        "    total += %d\n" % n if n % 40 else "    if items:\n        total += KEY  # %d\n" % n for n in range(1, 130)
    )
    + "    return total\n",
    "long/wide.py": "class Wide:\n"
    + "".join("    def m%02d(self, a):\n        return a + %d\n\n" % (n, n) for n in range(60)),
    "long/huge.py": "def huge():\n" + lines(300),
    **{"many/m%02d.py" % n: "def handler():\n" + lines(12) for n in range(30)},
    **{"sizes/%s.py" % name: "def setup():\n" + lines(size) for name, size in (("a", 40), ("b", 120), ("c", 200))},
    **{"big/f%d.py" % n: "def big_%d():\n" % n + lines(220, "    KEY = 'aaaaaaaaaaaaaaaaaaaa'\n") for n in range(5)},
    "docs/guide.md": "# Guide\n\nIntro with `load_config`.\n\n## Set up\n\nRun it.\n\n### Details\n\n```sh\n"
    "# not a heading\n```\n\n## Usage: the `load` call\n\nKEY here.\n\nSetext\n------\n\nText.\n",
    "docs/CHANGELOG.md": "# Changelog\n\n## [Unreleased]\n\n- new\n\n## [1.2.3] - 2024-01-01\n\n### Fixed\n\n- old\n\n"
    "## v1.0.0\n\n- first\n",
    "odd/latin.py": b"def in_latin():\n    pass\n# \xe9\n",
    "odd/large.py": "def in_large():\n    pass\n" + lines(210_000, "a = 1234567890\n"),
    "odd/tool.lua": "function in_lua() end\n",
    "odd/old.rb": "def legacy_thing\n  1\nend\n",
    "odd/broken.py": "def fine():\n    pass\n\n\ndef broken(:\n    x = (\n\n\ndef after_broken():\n    pass\n",
    "odd/empty.py": "",
    "quiet/quiet.py": "# ast-grep-ignore\ndef hushed():\n    pass\n\n\ndef loud():  # ast-grep-ignore\n    hushed()\n",
    "quiet/quiet.c": "// ast-grep-ignore\nstatic const int muted[] = {\n    1,\n    2,\n};\n",
    "quiet/sgconfig.yml": "ruleDirs: [nowhere]\n",
    "docs/plan.md": "# Plan\n\n## Phase one\n\n### P49 \u2014 First thing\n\ntext\n\n## Phase two\n\n"
    "### P4.9 done\n\ntext\n",
    "repo/sub/a.py": "def versioned():\n    return 1\n\n\ndef removed():\n    return versioned()\n",
}
# what the working tree of repo/ holds in the place of the commit
CHANGED = {"repo/sub/a.py": "def versioned():\n    return 2\n"}

# The repository beside the input folder, for diffs: path -> content in its first commit, in its second, and in its
# working tree. None: no such file. mod/ is a repository in it, which the commits hold as a submodule.
HISTORY: dict[str, tuple] = {
    "a.py": (
        "def one():\n    return 1\n\n\ndef two():\n    return 2\n",
        "def one():\n    return 11\n\n\ndef two():\n    return 2\n",
        "def one():\n    return 11\n\n\ndef two():\n    return 22\n",
    ),
    "src/old_name.py": ("def kept():\n" + "    pass\n" * 20, None, None),
    "src/moved.py": (
        None,
        "def kept():\n" + "    pass\n" * 19 + "    return 0\n",
        "def kept():\n" + "    pass\n" * 19 + "    return 5\n",
    ),
    "src/gone.py": ("def gone():\n    pass\n", None, None),
    "docs/notes.md": (
        "# Notes\n\n## One\n\ntext\n",
        "# Notes\n\n## One\n\nmore text\n",
        "# Notes\n\n## One\n\nmore text\n",
    ),
    "bin.dat": (b"\0\1", b"\0\2", b"\0\2"),
    "locked.py": ("def locked():\n    return 1\n", "def locked():\n    return 1\n", "def locked():\n    return 2\n"),
    "w.py": ("def encoded():\n    return 1\n", "def encoded():\n    return 1\n", "def encoded():\n    return 3\n"),
    "f.txt": ("filtered\n", "filtered twice\n", "filtered thrice\n"),
    "unindexed.py": ("def dropped():\n    pass\n", "def dropped():\n    pass\n", "def dropped():\n    pass\n"),
    "assumed.py": ("def assumed():\n    pass\n", "def assumed():\n    pass\n", "def assumed():\n    return 1\n"),
    ".gitattributes": ("*.txt filter=shout\nw.py working-tree-encoding=latin1\n",) * 3,
    "new.py": (None, None, "def untracked():\n    pass\n"),
}
# one call of readdef per line, made in hist/
DIFFS = """
--outline HEAD~1..HEAD
--outline HEAD~1..
--outline HEAD..
--outline HEAD..HEAD
--outline --names HEAD~1..HEAD
--outline --signatures HEAD~1..
--outline HEAD~1..HEAD a.py
--outline HEAD~1.. a.py src/gone.py docs
--outline HEAD~1.. 'src/*.py'
--outline HEAD~1..HEAD src/moved.py
--outline HEAD~1..HEAD src/old_name.py
--outline HEAD~1..HEAD HEAD:a.py
--outline HEAD~1..HEAD HEAD~1:src/gone.py
--outline HEAD~1..HEAD HEAD~1:./a.py
--outline HEAD~2..HEAD HEAD~1:a.py
--outline HEAD~1..HEAD nosuchrev:a.py
--outline HEAD~1..HEAD nosuch.py
--outline HEAD~1..HEAD ../tree
--outline HEAD~1..HEAD -x
--outline HEAD~1..HEAD from:src/moved.py
--outline HEAD~1.. 'from:#2'
--outline HEAD~1.. 'from:#99'
--outline HEAD~1.. from:c.py
--outline HEAD~1.. from:zz.py
--outline HEAD~1.. from:../x
--outline HEAD~1.. from:a.py from:w.py
--outline HEAD~1.. mod
--outline HEAD~1.. mod/inner.py
--outline HEAD~1..HEAD mod/inner.py
--outline HEAD.. locked.py
--outline nosuchrev..HEAD
--outline HEAD..nosuchrev
--outline HEAD@{99}..
--outline HEAD...HEAD~1
--outline -x..HEAD
--outline HEAD~1:a.py..HEAD
HEAD~1:a.py
HEAD:src
HEAD:nosuch.py
HEAD~1:mod/inner.py
HEAD@{99}:a.py
one HEAD~1:a.py
"""
# calls made in hist/ that are repeated under each of LIMITS
LIMITED_DIFFS = ("--outline HEAD~1..", "--outline HEAD~1..HEAD src a.py")
DIFFS_MCP = """
{"outline": ["HEAD~1..HEAD"]}
{"outline": ["HEAD~1.."], "paths": ["src", "docs", "a.py"]}
{"outline": ["HEAD~1..HEAD"], "paths": ["src", "../tree/proj"]}
{"outline": ["HEAD~1.."], "paths": ["locked.py", "mod"]}
{"names": ["one"], "outline": ["HEAD~1..HEAD"], "paths": ["a.py", "src"]}
{"locations": ["HEAD~1:a.py:1-2"]}
{"names": ["kept"], "paths": ["HEAD:src/moved.py"]}
"""

# One call per line, as a shell splits it. Before it, `cd DIR && ` runs it in that folder, which is how REF:path finds
# the repository of repo/, and READDEF_NAME=value sets that variable.
CLI = r"""
--help
-h
-e --help proj
--agents
--agents proj
--wrong load_config proj
--wrong
--near
"" proj
plain fixtures
plain,Klass method fixtures
method Klass fixtures
Klass.method fixtures
load_config
load_config proj
load_config proj parse_args
load_config,parse_args proj
proj parse_args
proj load_config odd
load_config proj/app.py proj/base.py
'load_config(path)' proj
'load_config(' proj
Config proj
Config.load proj
Config.save proj
Config::save proj
Base#save proj
Nope.get_value proj
LIMIT proj
'load*' proj
'*er' proj
'*er' fixtures
r#type proj
type proj/lib.rs
Server.Start proj
res.json proj
res::json proj
MODE proj
commented proj
branched proj/c
start-all proj
TWICE proj
dev_open proj
dev proj/c
carriage marked proj
spaced 'my dir'
spaced "my dir/a file.py"
handler many
setup sizes
huge long
Wide long
'Wide.m0*' long
only_ignored proj
only_hidden proj
get_valu proj
getValue proj
value proj
nosuch proj
nosuch nothing_else proj
load_config long
versioned proj
legacy_thing odd
in_latin odd
in_large odd
in_lua odd
after_broken odd
--near get_valu proj
--near nosuch proj
'# Guide' docs
'## Set up' docs
'Set up' docs/guide.md
'#Setext' docs
'## Usage: the `load` call' docs
'## Nothing here' docs
Details docs
'Set up(now)' docs
1.2.3 docs/CHANGELOG.md
v1.2.3 docs
Unreleased docs
'[1.0.0]' docs
9.9.9 docs
docs/CHANGELOG.md:1.2.3
docs/guide.md
docs/guide.md:6
docs/guide.md:## Set up
proj/app.py
proj/app.py:13
proj/app.py:13:5
proj/app.py:7
proj/app.py:2
proj/app.py:999
proj/app.py:10-14
proj/app.py:20-24
proj/app.py:24-
proj/app.py:-3
proj/app.py:12,24
proj/app.py:1-3,12-14
proj/app.py:12 proj/app.py:13
proj/app.py:14-10
proj/app.py 10 14
proj 10 14
load_config proj/app.py:24
load_config,nosuch proj/app.py:24
proj/settings.toml
proj/settings.toml:2
settings.toml proj
settings proj/settings.toml
proj/settings.toml proj/run
proj/run
proj/run:3
proj/c/dev.c:13
proj/c/dev.h
proj/crlf.py
proj/bom.py:1
long/long.py:60
long/long.py:1-10
long/wide.py:70
long/huge.py:200
long/long.py:125-130
odd/latin.py
odd/large.py
odd/large.py:1-2
odd/large.py:1
odd/broken.py:6
odd/empty.py
odd/tool.lua:1
./proj
./docs ./odd
./odd
./nothing
./proj/ap.py
proj/nothing/app.py
load_config proj/nothing
load_config proj/nothing proj
load_config ../x
nothing.py:3
proj:3
'proj/*.py'
load_config 'proj/**/*.py'
load_config 'proj/*.zz'
'proj/c/dev.?:1-4'
proj/app.py:load_config
proj/app.py:Config.load,main
proj/app.py:nosuch
proj/app.py:save proj/base.py:save
parse_args proj/app.py:main proj/tests
proj/app.py:load_config proj/app.py
'proj/*.py:main'
'*.py:main'
proj/settings.toml:name
'proj/app.py:load_config proj/base.py:save'
repo
versioned repo
cd repo && HEAD:sub/a.py
cd repo && HEAD:./sub/a.py:1
cd repo && HEAD:sub/a.py:5-6
cd repo && versioned HEAD:sub/a.py
cd repo && removed HEAD:sub/a.py
cd repo && HEAD:sub/a.py:removed
cd repo && -e versioned HEAD:sub/a.py
cd repo && -e HEAD:sub/a.py sub
cd repo && HEAD:sub/nothing.py
cd repo && HEAD:sub
cd repo && nosuchrev:sub/a.py
HEAD:repo/sub/a.py
--code load_config proj
--code parse_args proj/app.py:10-24
--code -e argv proj
--code --outline proj/app.py
--code --names -e argv proj
-e load_config
-e load_config proj
-e load_config proj docs
-e KEY long
-e KEY big
-e KEY docs
-e return proj
-e 'def |class ' proj
-e 'load_config|parse_args' proj
-e get_value proj/util.py:1-3
-e get_value proj/util.py:6-8
-e TWICE proj/c
-e '\bpass\b' many
-e nosuch proj
-e get_vale proj
-e '(' proj
-e -x proj
-e
-e pass nothing
-e pass load_config proj
-e pass proj/app.py:main
-e --near proj
--near -e pass proj
-e load_config proj --names
-e KEY long --names
-e versioned repo --names
-e render proj --names
--names -e nosuch proj
--names load_config
--grep load_config proj
--around KEY long
--containing render proj
--outline
--outline proj/app.py
--outline proj/app.py proj/web.js proj/lib.rs proj/main.go proj/c/dev.c docs/guide.md
--outline proj
--outline --names proj/app.py
--outline --signatures proj
--outline long/wide.py:60-80
--outline long/wide.py:-10
--outline fixtures
--outline HEAD..
cd repo && --outline HEAD..
cd repo/sub && --outline HEAD.. a.py
--outline many
--outline docs/CHANGELOG.md
--outline odd
--outline proj/settings.toml
--outline nothing.py
--outline 'proj/*'
cd repo && --outline HEAD:sub/a.py
--list proj/app.py
--signatures proj/base.py
--callers load_config
--callers load_config proj
--callers load_config,parse_args proj
--callers Config.load proj
--callers render proj
--callers render proj/web.js:1-5
--callers helper proj/base.py
--callers main proj
--callers LIMIT proj
--callers nosuch proj
--callers
--callers proj
--calls render proj
--call-lines helper proj
--call-lines render
--call-lines Server proj
parse_args --callers load_config proj
proj/app.py --callers parse_args
--head 3 proj/app.py
--tail 3 proj/app.py
--last 3 proj/app.py
--from 25 proj/app.py
--head 3
long/huge.py
READDEF_RANGES=0 proj/app.py:1-3
READDEF_MAX_CHARS=abc load_config proj
READDEF_MAX_CHARS=0 load_config proj
hushed loud quiet
muted quiet
quiet/quiet.c:3
quiet/quiet.py:7
-e hushed quiet
-e '2,' quiet/quiet.c
--outline quiet
--callers hushed quiet
'### P49' docs
P49 docs/plan.md
P49 docs
P4 docs/plan.md
'## Phase' docs
'# P49' docs
'## Set' docs/guide.md
"""

# calls that are repeated under each of LIMITS, where blocks, hits and lists are cut
LIMITED = (
    "load_config parse_args nosuch proj",
    "Wide long",
    "setup sizes",
    "handler many",
    "long/long.py proj/app.py",
    "-e KEY big long docs",
    "-e return proj --names",
    "--outline proj long",
    "--callers load_config,render proj",
    "--call-lines helper,render proj",
    "-e versioned repo",
    "'# Guide' docs",
)
LIMITS = (100, 600, 2000, 8000)

# one tools/call of the read tool per line, as its arguments; else the name of a method
MCP = r"""
initialize
tools/list
{"names": ["load_config"]}
{"names": ["load_config", "Config.save"], "paths": ["proj"]}
{"names": "load_config", "paths": "proj"}
{"names": ["load_config(path)"], "paths": ["proj"]}
{"names": ["nosuch"], "paths": ["proj"]}
{"names": ["get_valu"], "paths": ["proj"]}
{"names": ["## Set up"], "paths": ["docs"]}
{"names": ["docs/CHANGELOG.md:1.2.3"]}
{"names": ["app.py:main"], "paths": ["proj"]}
{"names": ["proj/app.py:main"]}
{"names": ["handler"], "paths": ["many"]}
{"names": ["Wide"], "paths": ["long"], "style": "signatures"}
{"names": ["load_config"], "paths": ["proj"], "style": "code"}
{"names": ["load_config"], "paths": ["proj"], "style": "\"code\""}
{"locations": ["proj/app.py:13"]}
{"locations": ["proj/app.py:1-3,12-14", "docs/guide.md:6"]}
{"locations": ["app.py:1-0"], "paths": ["proj"]}
{"locations": ["proj/app.py:/load_config/"]}
{"locations": ["long/huge.py"]}
{"locations": ["long/long.py"]}
cd repo && {"locations": ["HEAD:sub/a.py:1"]}
cd repo && {"outline": ["HEAD:sub/a.py"]}
cd repo && {"names": ["removed"], "paths": ["HEAD:sub/a.py"]}
{"names": ["getValue"], "paths": ["proj"]}
{"locations": ["proj/app.py:24-"]}
{"pattern": "versioned", "paths": ["repo"]}
{"locations": ["proj/app.py:10-14"], "paths": ["proj"]}
{"locations": ["proj/*.py"]}
{"pattern": "load_config"}
{"pattern": "return", "paths": ["proj"]}
{"pattern": "return", "paths": ["proj"], "style": "names"}
{"pattern": "KEY", "paths": ["long"], "style": "signatures"}
{"pattern": "argv", "paths": ["proj"], "style": "code"}
{"pattern": "nosuch", "paths": ["proj"]}
{"pattern": "(", "paths": ["proj"]}
{"pattern": "-x", "paths": ["proj"]}
{"calls": ["load_config"]}
{"calls": ["Config.load", "render"], "paths": ["proj"]}
{"calls": ["proj/app.py:24: load: load_config", "proj"]}
{"calls": ["nosuch"], "paths": ["proj"]}
{"outline": ["proj/app.py"]}
{"outline": ["proj"]}
{"outline": ["proj"], "style": "signatures"}
{"outline": ["proj/app.py"], "style": "names", "paths": ["proj/app.py"]}
{"outline": ["long/wide.py:60-80", "docs/guide.md"]}
{"names": ["helper"], "paths": ["proj"], "pattern": "render"}
{"names": ["helper"], "paths": ["proj"], "calls": ["render"]}
{"locations": ["proj/base.py:1-3"], "calls": ["helper"], "paths": ["proj"]}
{"pattern": "helper", "calls": ["render"], "paths": ["proj"]}
{"names": ["nosuch"], "locations": ["proj/base.py:6"], "paths": ["proj"], "outline": ["proj/base.py"]}
{"names": ["helper"], "pattern": "KEY", "calls": ["load_config"], "outline": ["docs"], "paths": ["proj"]}
{"names": ["helper"], "pattern": "KEY", "outline": ["docs"], "style": "signatures"}
{"names": ["load_config"], "paths": ["nothing"]}
{"names": ["load_config"], "extra": 1}
{"names": ["load_config"], "paths": ["proj"], "context": 3}
{"locations": ["proj/app.py:13"], "paths": ["docs"]}
{}
{"names": []}
{"names": [1]}
{"names": ["-e"]}
{"names": ["x"], "style": "wide"}
{"calls": ["a b"]}
{"calls": ["proj/"]}
{"outline": ["proj"], "style": "code"}
{"outline": ["proj/app.py"], "paths": ["docs"]}
{"nosuch": 1}
{"locations": ["proj/app.py:13"], "paths": ["proj"], "pattern": "load_config"}
{"locations": ["proj/app.py:13"], "pattern": "load_config"}
{"names": ["helper"], "locations": ["proj/app.py:13"], "paths": ["proj"], "pattern": "load_config"}
{"locations": ["quiet/quiet.py:7"], "paths": ["quiet"], "pattern": "hushed"}
{"names": ["P49"], "paths": ["docs/plan.md"]}
READDEF_MAX_CHARS=600 {"names": ["setup", "Wide"], "pattern": "KEY", "outline": ["proj"]}
READDEF_MAX_CHARS=3000 {"pattern": "return", "paths": ["proj"], "calls": ["render", "helper"]}
READDEF_STAY_ALIVE=0 {"names": ["load_config", "nosuch"], "paths": ["proj"]}
READDEF_STAY_ALIVE=0 {"locations": ["proj/app.py:13"], "calls": ["helper"], "outline": ["proj/base.py"]}
READDEF_STAY_ALIVE=0 {"pattern": "load_config", "paths": ["proj"], "style": "names"}
"""

PREFIX = re.compile(r"cd (?P<folder>\S+) && |(?P<name>READDEF_\w+)=(?P<value>\S*) ")
# The server of the sources in argv[1], with argv[2] as its sys.argv[0].
SERVE = (
    "import sys; sys.path.insert(0, sys.argv[1]); sys.argv = [sys.argv[2]]; "
    "import readdef_mcp; sys.exit(readdef_mcp.main())"
)
# The calls of the command line in one process and one module of the core of the sources in argv[1], so that what a call
# leaves behind reaches the later ones. Stdin holds a JSON list of (arguments, folder, settings), stdout one of
# (stdout, stderr, status), or null when the core has no dispatch() to call in this way.
ONE_PROCESS = r"""
import contextlib, io, json, os, sys, tempfile, traceback
sys.path.insert(0, sys.argv[1])
import readdef_core
if not hasattr(readdef_core, "dispatch"):
    sys.exit(print("null"))
sys.argv = [os.path.join(sys.argv[1], "readdef")]
base, results = dict(os.environ), []
for argv, folder, settings in json.load(sys.stdin):
    os.chdir(folder)
    os.environ.clear()
    os.environ.update(base | settings)
    tempfile.tempdir = None  # read once in a process
    written, said = io.BytesIO(), io.BytesIO()
    out, err = (io.TextIOWrapper(b, encoding="utf-8", errors="backslashreplace", newline="\n") for b in (written, said))
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            status = f"exit {readdef_core.dispatch(argv)}"
        except BaseException as e:
            traceback.print_exc()
            status = f"raised {type(e).__name__}"
    out.flush()
    err.flush()
    results.append([*(b.getvalue().decode(errors="backslashreplace") for b in (written, said)), status])
print(json.dumps(results))
"""


class Result(NamedTuple):
    stdout: str
    stderr: str
    status: str
    starts: str  # how often rg and ast-grep, then a line for each git


class Call(NamedTuple):
    mcp: bool
    line: str

    def __str__(self) -> str:
        return ("MCP " if self.mcp else "readdef ") + self.line


def all_calls(mcp: bool) -> list[Call]:
    cli: list[str] = [line for line in CLI.splitlines() if line]
    cli += ["READDEF_MAX_CHARS=%d %s" % (limit, line) for limit in LIMITS for line in LIMITED]
    served = [line for line in MCP.splitlines() if line] if mcp else []
    there = "cd ../hist && "
    cli += [there + line for line in DIFFS.splitlines() if line]
    cli += [there + "READDEF_MAX_CHARS=%d %s" % (limit, line) for limit in LIMITS for line in LIMITED_DIFFS]
    served += [there + line for line in DIFFS_MCP.splitlines() if line] if mcp else []
    return [Call(False, line) for line in ["", *cli]] + [Call(True, line) for line in served]


def script(path: pathlib.Path, *commands: str) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text("#!/bin/sh\n" + "".join(command + "\n" for command in commands))
    path.chmod(0o755)


def git(*args: str, cwd: pathlib.Path, env: dict[str, str] | None = None) -> bytes:
    return subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, check=True, timeout=60).stdout


def side(spec: str, folder: pathlib.Path) -> pathlib.Path:
    """`folder`, with a copy of the sources of `spec` in src/, and in bin/ a readdef that runs that copy."""
    target = folder / "src"
    if os.path.isdir(spec):
        source = pathlib.Path(spec)
        if (source / "src" / "readdef_core.py").is_file():
            source /= "src"
        if all((source / name).is_file() for name in NEEDED):
            shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
    else:
        commit = git("rev-parse", "--verify", "--end-of-options", spec + "^{commit}", cwd=ROOT).decode().strip()
        target.mkdir(parents=True)
        for name in git("ls-tree", "-r", "--name-only", commit, "src", cwd=ROOT).decode().splitlines():
            (target / name.removeprefix("src/")).write_bytes(git("cat-file", "blob", f"{commit}:{name}", cwd=ROOT))
    if not all((target / name).is_file() for name in NEEDED):
        raise ValueError(f"{spec} does not hold {', '.join(NEEDED)}")
    run = shlex.join([sys.executable, "-I", str(target / "readdef")])
    script(folder / "bin" / "readdef", f'exec {run} "$@"')
    return folder


def commit(repo: pathlib.Path, env: dict[str, str]) -> None:
    git("add", "-A", cwd=repo, env=env)
    git("-c", "user.name=same", "-c", "user.email=same@invalid", "commit", "-qm", "input", cwd=repo, env=env)


def history(hist: pathlib.Path, env: dict[str, str]) -> None:
    """The repository HISTORY: two commits, and a working tree with changes, an untracked file, one that cannot be
    read, one the index has dropped, one it takes as unchanged, and a filter that the repository's config names.
    """
    mod = hist / "mod"
    mod.mkdir(parents=True)
    git("init", "-q", cwd=hist, env=env)
    git("init", "-q", cwd=mod, env=env)
    for stage in range(3):
        if stage < 2:
            (mod / "inner.py").write_text("def inner():\n    return %d\n" % stage)
            commit(mod, env)
        for name, contents in HISTORY.items():
            path, content = hist / name, contents[stage]
            if content is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(content.encode() if isinstance(content, str) else content)
        if stage < 2:
            commit(hist, env)
    git("rm", "-q", "--cached", "unindexed.py", cwd=hist, env=env)
    git("update-index", "--assume-unchanged", "assumed.py", cwd=hist, env=env)
    git("config", "filter.shout.clean", "tr a-z A-Z", cwd=hist, env=env)
    git("config", "filter.shout.required", "true", cwd=hist, env=env)
    (hist / "locked.py").chmod(0)


def input_files(tree: pathlib.Path, env: dict[str, str]) -> None:
    shutil.copytree(ROOT / "tests" / "fixtures", tree / "fixtures")
    for name, content in FILES.items():
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        (tree / name).write_bytes(content.encode() if isinstance(content, str) else content)
    if shutil.which("git"):
        repo = tree / "repo"
        git("init", "-q", cwd=repo, env=env)
        commit(repo, env)
        history(tree.parent / "hist", env)
    else:
        (tree.parent / "hist").mkdir()
        print("same.py: no git: the REF:path and diff calls compare only what is said without it")
    for name, content in CHANGED.items():
        (tree / name).write_bytes(content.encode())


class Runner:
    def __init__(self, box: pathlib.Path, counted: bool) -> None:
        self.box = box
        for name in ("home", "tmp", "logs", "tree"):
            (box / name).mkdir()
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("READDEF_", "GIT_", "XDG_")) and key != "RIPGREP_CONFIG_PATH"
        }
        home, tmp = str(box / "home"), str(box / "tmp")
        self.env |= {"HOME": home, "USERPROFILE": home, "TMPDIR": tmp, "TEMP": tmp, "TMP": tmp}
        self.env |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        self.env |= {"GIT_AUTHOR_DATE": "@0 +0000", "GIT_COMMITTER_DATE": "@0 +0000"}
        input_files(box / "tree", self.env)
        if counted:
            for tool in ("rg", "ast-grep"):
                real = shlex.quote(str(shutil.which(tool)))
                script(box / "shims" / tool, f'echo {tool} >> "$SAME_STARTS"', f'exec {real} "$@"')
            if found := shutil.which("git"):
                said = "printf git; printf ' [%s]' \"$@\"; printf ' in %s with' \"$(pwd -P)\""
                variables = (
                    "env | grep -E '^(GIT_|LC_ALL=|READDEF_EMPTY=|READDEF_FALSE=)' | LC_ALL=C sort | tr '\\n' ' '"
                )
                record = '{ %s; %s; echo; } >> "$SAME_GIT"' % (said, variables)
                script(box / "shims" / "git", record, f'exec {shlex.quote(found)} "$@"')
            self.env["PATH"] = str(box / "shims") + os.pathsep + self.env.get("PATH", os.defpath)

    def asked(self, call: Call) -> tuple[str, pathlib.Path, dict[str, str]]:
        """What `call` asks, the folder it is made in and the variables it sets."""
        line, settings, folder = call.line, {}, self.box / "tree"
        while m := PREFIX.match(line):
            if m["folder"]:
                folder /= m["folder"]
            else:
                settings[m["name"]] = m["value"]
            line = line[m.end() :]
        return line, folder, settings

    def shared(self, calls: list[Call], of: pathlib.Path) -> list[Result] | None:
        """The results of `calls` of the command line, made one after the other in one process, see ONE_PROCESS."""
        asked = [self.asked(call) for call in calls]
        done = subprocess.run(
            [sys.executable, "-I", "-c", ONE_PROCESS, str(of / "src")],
            env=self.env | {"SAME_STARTS": os.devnull, "SAME_GIT": os.devnull},
            input=json.dumps([(shlex.split(line), str(folder), settings) for line, folder, settings in asked]).encode(),
            capture_output=True,
            timeout=900,
            check=True,
        )
        results = json.loads(done.stdout)
        if results is None:
            return None
        return [Result(self.normalised(out, of), self.normalised(err, of), status, "") for out, err, status in results]

    def run(self, call: Call, of: pathlib.Path) -> Result:
        line, folder, settings = self.asked(call)
        handle, log = tempfile.mkstemp(dir=self.box / "logs")
        os.close(handle)
        git_log = pathlib.Path(log + ".git")
        git_log.touch()
        stdin = None
        if call.mcp:
            command = [sys.executable, "-I", "-c", SERVE, str(of / "src"), str(of / "bin" / "readdef")]
            message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call"}
            if line.startswith("{"):
                message["params"] = {"name": "read", "arguments": json.loads(line)}
            else:
                message["method"] = line
            stdin = (json.dumps(message) + "\n").encode()
        else:
            command = [sys.executable, "-I", str(of / "src" / "readdef"), *shlex.split(line)]
        try:
            done = subprocess.run(
                command,
                cwd=folder,
                env=self.env | settings | {"SAME_STARTS": log, "SAME_GIT": str(git_log)},
                input=stdin if stdin is not None else b"",
                capture_output=True,
                timeout=120,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return Result("", "", "no end within 120 s", "")
        out, status = done.stdout.decode(errors="backslashreplace"), f"exit {done.returncode}"
        if call.mcp and out:
            reply = json.loads(out)
            result = reply.get("result", {})
            if "content" in result:
                out, status = result["content"][0]["text"], f"isError {result['isError']}, server {status}"
            else:
                out = json.dumps(reply, indent=1, ensure_ascii=False)
        starts = collections.Counter(pathlib.Path(log).read_text().split())
        counted = ", ".join(f"{tool} {starts[tool]}" for tool in sorted(starts))
        err = done.stderr.decode(errors="backslashreplace")
        # the name of the transport that git is allowed is random
        gits = re.sub(r"none-[0-9a-f]{16}", "none-<random>", git_log.read_text(errors="backslashreplace"))
        counted = "\n".join(filter(None, (counted, self.normalised(gits, of))))
        return Result(self.normalised(out, of), self.normalised(err, of), status, counted)

    def normalised(self, text: str, of: pathlib.Path) -> str:
        """`text` with the paths that differ between runs or sides replaced."""
        text = re.sub(re.escape(str(self.box / "tmp")) + r"[/\\][\w.-]+", "<tmp>", text)
        for path, name in ((of, "<side>"), (self.box / "tree", "<tree>"), (self.box / "hist", "<hist>")):
            text = text.replace(str(path), name).replace(path.as_posix(), name)
        return text


def difference(old: Result, new: Result) -> str:
    said = []
    for field, before, after in zip(Result._fields, old, new, strict=True):
        if before != after:
            found = list(difflib.unified_diff(before.split("\n"), after.split("\n"), "old", "new", n=1, lineterm=""))
            said.append(f"  {field}:")
            said += ["    " + line for line in found[2 : 2 + SHOWN]]
            if len(found) > 2 + SHOWN:
                said.append(f"    [{len(found) - 2 - SHOWN} more lines]")
    return "\n".join(said)


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare the output of two readdef source trees, call by call.")
    parser.add_argument("old", help="a source folder or a git revision")
    parser.add_argument("new", nargs="?", default=str(ROOT / "src"), help="the same; default: the working tree")
    args = parser.parse_args()
    if missing := [tool for tool in ("rg", "ast-grep") if not shutil.which(tool)]:
        parser.error(f"not on PATH: {', '.join(missing)}")
    scripts = os.name == "posix"
    if not scripts:
        print("same.py: MCP calls and rg and ast-grep start counts are left out: they need shell scripts")
    with tempfile.TemporaryDirectory(prefix="same-") as name:
        box = pathlib.Path(os.path.realpath(name))
        try:
            old, new = side(args.old, box / "old"), side(args.new, box / "new")
        except (ValueError, subprocess.CalledProcessError) as e:
            said = e.stderr.decode(errors="replace").strip() if isinstance(e, subprocess.CalledProcessError) else e
            parser.error(f"cannot read the sources: {said}")
        runner = Runner(box, counted=scripts)
        calls = all_calls(mcp=scripts)
        # Two, so that the other work of the machine keeps its share.
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            first, again, after = (list(pool.map(runner.run, calls, [of] * len(calls))) for of in (old, old, new))
        # In an order that has nothing to do with the list, and the same in each run.
        order = [i for i, call in enumerate(calls) if not call.mcp]
        random.Random(0).shuffle(order)  # noqa: S311 - an order, not a secret
        together = runner.shared([calls[i] for i in order], new)
    varies, differs, leaks = [], [], []
    for i, result in zip(order, together or (), strict=False):
        alone = after[i]._replace(starts="")
        if first[i] == again[i] and result != alone:
            leaks.append(f"differs in one process, of new: {calls[i]}\n{difference(alone, result)}")
    if together is None:
        print("same.py: new has no dispatch(): the calls in one process are left out")
    for call, a, b, c in zip(calls, first, again, after, strict=True):
        if a != b:
            varies.append(f"varies between two runs of old, not compared: {call}\n{difference(a, b)}")
        elif a != c:
            differs.append(f"differs: {call}\n{difference(a, c)}")
    for said in (*varies, *differs, *leaks):
        print(said)
    served = sum(call.mcp for call in calls)
    print(
        f"{len(calls)} calls ({len(calls) - served} CLI, {served} MCP): "
        f"{len(differs)} differ, {len(varies)} vary between runs, {len(leaks)} differ in one process"
    )
    return 1 if differs or leaks else 0


if __name__ == "__main__":
    sys.exit(main())
