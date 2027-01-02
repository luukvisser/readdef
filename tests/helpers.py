"""What the tests of readdef share. They run it with the real ast-grep, a dependency; stand-in `ast-grep` scripts are
only for what the real one cannot be made to do on demand.
"""

import contextlib
import importlib
import io
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
import types
from unittest import mock

import pytest
from stamp import modules

ROOT = pathlib.Path(__file__).resolve().parents[1]


READDEF = ROOT / "src" / "readdef"


CORE = ROOT / "src" / "readdef_core.py"  # what the start file loads
# The module files of the core, the start file's first.
MODULE_FILES = (CORE, *(path for path in modules() if path != CORE))
# Compiled once: each core() runs it anew, which takes a few milliseconds.
CORE_CODE = compile(CORE.read_bytes(), str(CORE), "exec")


class Core:
    """A copy of all modules of the core, as one: a name is read from the module that has it, and set or deleted in all
    that have it; a name that none has is not set. Its modules are those in sys.modules while it is used, so that an
    import during a call gets them.
    """

    __slots__ = ("modules",)
    used = None

    def __init__(self, modules):
        object.__setattr__(self, "modules", modules)
        Core.used = self

    @property
    def __dict__(self):
        """The names of all modules, as vars() gives them: monkeypatch puts back what it finds here, and deletes what
        it does not find.
        """
        self.use()
        return {name: value for module in reversed(self.modules.values()) for name, value in vars(module).items()}

    def use(self):
        if Core.used is not self:
            sys.modules.update(self.modules)
            Core.used = self

    def having(self, name):
        self.use()
        found = [module for module in self.modules.values() if name in vars(module)]
        if not found:
            raise AttributeError(name)
        return found

    def __getattr__(self, name):
        return vars(self.having(name)[0])[name]

    def __setattr__(self, name, value):
        self.use()
        for module in self.having(name):
            setattr(module, name, value)

    def __delattr__(self, name):
        for module in self.having(name):
            delattr(module, name)


def core():
    """A new copy of the core: nothing that one call leaves behind is there for the next."""
    for path in MODULE_FILES:
        sys.modules.pop(path.stem, None)
    module = types.ModuleType("readdef_core")
    module.__file__ = str(CORE)
    sys.modules["readdef_core"] = module
    exec(CORE_CODE, module.__dict__)  # noqa: S102
    return Core({path.stem: importlib.import_module(path.stem) for path in MODULE_FILES})


USAGE = (
    'usage: readdef NAME... [PATH...] [FILE:LINE|FILE:A-B...]   (NAME, Class.method or "# Heading"; spaces or commas)\n'
    "without a NAME or heading, each file is printed whole, and a folder's files too\n"
    'example: readdef parse_args Config.load "## Setup" src/ app.py:42\n'
    "FILE:NAME (or FILE:a,b) looks NAME up in that file alone; one FILE per argument\n"
    "--code leaves out the comments and Python docstrings that have their lines to themselves\n"
    "a NAME with * or ? is a pattern, as in 'test_*'; a PATH with *, ? or [...] is a glob of files\n"
    "FILE A B means FILE:A-B; a folder may come first\n"
    "FILE may be REF:path at a git revision; REF:./path is relative to the current folder\n"
    "FILE:A- prints line A to the end of the file, FILE:-N the last N lines\n"
    "a release by version (1.2.3, v1.2.3, [1.2.3], Unreleased) prints its whole section in a Markdown file\n"
    "an existing file readdef does not parse is printed whole when named and no name is found\n"
    "or: readdef -e PATTERN [PATH...] [FILE:A-B...]"
    "   (the function, or Markdown section, around each line the regex finds; long ones in part)\n"
    "--near (experimental): for a name that is not found, also print the first one suggested for it (not with -e)\n"
    "or: readdef --outline (experimental) FILE...   (each file's or folder's definitions: line range and\n"
    "   signature or name only, no bodies; --names/--signatures force the style, else readdef picks)\n"
    "or: readdef --callers (experimental) NAME[,NAME...] [PATH...]\n"
    "   (the function around each call of NAME, matched by the callee's last name only)\n"
    "or: readdef --agents   (the instruction text for AGENTS.md or CLAUDE.md)\n"
    "or: readdef --version   (the version, copyright and license)\n"
)


# file in fixtures/ -> {name: (first line, last line)}
NAMES = {
    "python/a.py": {"plain": (1, 2), "Klass": (5, 7), "method": (6, 7)},
    "javascript/a.js": {
        "declared": (1, 1),
        "generated": (2, 2),
        "arrow": (3, 3),
        "expressed": (4, 4),
        "Klass": (5, 7),
        "method": (6, 6),
        "a$x": (9, 9),
        "$lead": (10, 10),
    },
    "javascript/a.jsx": {"Widget": (1, 3)},
    "typescript/a.ts": {"Shape": (1, 3), "Alias": (4, 4), "Base": (5, 7), "arrow": (8, 8)},
    "typescript/a.tsx": {"Props": (1, 3), "Alias": (4, 4), "Widget": (5, 7), "Base": (8, 8), "Arrow": (9, 9)},
    "go/a.go": {"Plain": (3, 3), "Frame": (4, 4), "Method": (5, 5), "Reader": (6, 8), "Read": (7, 7), "Alias": (9, 9)},
    "kotlin/a.kt": {
        "plain": (1, 1),
        "Klass": (2, 4),
        "method": (3, 3),
        "Single": (5, 5),
        "Shape": (6, 6),
        "extended": (7, 7),
    },
    "rust/a.rs": {"plain": (1, 1), "Frame": (2, 2), "Kind": (3, 3), "Shape": (4, 6), "area": (5, 5), "Alias": (7, 7)},
    "java/A.java": {"method": (3, 3), "Shape": (5, 5), "Kind": (6, 6), "Point": (7, 7)},
    "javascript/forms.js": {
        "handleClick": (2, 2),
        "make": (3, 3),
        "Memo": (5, 5),
        "cb": (6, 6),
        "Ref": (7, 7),
        "wrapped": (8, 8),
    },
    "typescript/forms.ts": {
        "handleClick": (2, 2),
        "make": (3, 3),
        "cast": (5, 5),
        "checked": (6, 6),
        "declared": (7, 7),
        "area": (9, 9),
        "Space": (11, 11),
        "size": (13, 13),
        "RefCast": (15, 15),
        "MemoCast": (16, 16),
        "CbCast": (17, 17),
        "castField": (19, 19),
    },
    "typescript/forms.tsx": {"onClick": (2, 2), "Ref": (4, 4)},
    "python/forms.py": {"Alias": (1, 1), "Pair": (2, 2)},
    "kotlin/forms.kt": {"Name": (1, 1), "Named": (3, 4)},
    "java/Marker.java": {"Marker": (1, 1)},
    "rust/forms.rs": {"Bits": (1, 1)},
    "bash/a.sh": {"plain": (1, 3), "other": (4, 6)},
    "c/forms.c": {
        "LIMIT": (1, 1),
        "TWICE": (2, 3),
        "frame": (4, 6),
        "bits": (7, 7),
        "kind": (8, 8),
        "name_t": (9, 9),
        "foo": (10, 12),
        "foo_t": (10, 12),
        "callback_t": (13, 13),
        "ul_t": (14, 14),
        "row_t": (15, 15),
        "pointer": (16, 19),
        "nested": (20, 22),
        "old_style": (23, 28),
        "attributed": (29, 29),
        "parenthesised": (30, 30),
        "exported": (31, 31),
    },
    "cpp/forms.cpp": {
        "pure": (3, 3),
        "pure_pointer": (4, 4),
        "reference": (6, 6),
        "trailing": (7, 7),
        "member": (8, 9),
        "befriended": (10, 10),
        "out_of_line": (12, 14),
        "qualified": (15, 15),
        "Alias": (16, 16),
        "Small": (17, 18),
        "Color": (19, 19),
        "Spec": (20, 21),
        "generic": (22, 23),
        "Visible": (24, 26),
        "Derived": (27, 29),
        "broken_up": (30, 31),
    },
    # A .h file is read as C++, which reads C too.
    "cpp/cpp.h": {"GUARD_H": (2, 2), "Klass": (4, 8), "method": (7, 7)},
    "c/c.h": {"name_t": (1, 3), "inlined": (4, 4)},
}
# file name -> (source, {name: (first line, last line)})
SOURCES = {
    path.split("/")[1]: ((ROOT / "tests" / "fixtures" / path).read_bytes().decode(), names)
    for path, names in NAMES.items()
}


def readdef(*args, cwd, path=None, text=True):
    env = {**os.environ, "PATH": str(path)} if path else None
    return subprocess.run(
        [sys.executable, "-I", str(READDEF), *map(str, args)],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=text,
        check=False,
        timeout=60,
    )


def write(folder, files):
    """`folder`, with `files` in it: each a path below it -> its text or bytes."""
    for name, content in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content)
    return folder


def git(folder, *args):
    """Git in `folder`, with a name for its commits; the test repositories are local and need no network."""
    command = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "protocol.file.allow=always"]
    return subprocess.run([*command, *args], cwd=folder, capture_output=True, text=True, check=True)


def printed(out):
    """What the headers of the blocks in `out` name."""
    return [line.removeprefix("== ") for line in out.splitlines() if line.startswith("== ")]


def block(path, source, first, last):
    lines = source.split("\n")
    return "== %s:%d-%d\n" % (path, first, last) + "".join(
        "%d:%s\n" % (n, lines[n - 1]) for n in range(first, last + 1)
    )


def real_rg(folder):
    """The folder to have as PATH for a run with the `rg` on PATH and little else: `folder`, with an `rg` in it that
    runs that one, or on Windows, where a script cannot be that, the folder the real one is in.
    """
    if os.name != "posix":
        return pathlib.Path(str(shutil.which("rg"))).parent
    # Not a link: a test that writes its own rg here would write through it.
    if not (folder / "rg").exists():
        (folder / "rg").write_text('#!/bin/sh\nexec %s "$@"\n' % shlex.quote(str(shutil.which("rg"))))
        (folder / "rg").chmod(0o755)
    return folder


def stand_in(folder, script):
    tool = folder / "ast-grep"
    tool.write_text("#!%s\n%s" % (sys.executable, script))
    tool.chmod(0o755)
    real_rg(folder)
    return folder


def walking_rg(folder):
    """An `rg` in `folder` that cannot choose the files of a folder, so that ast-grep walks it."""
    real = shutil.which("rg")
    (folder / "rg").write_text(
        "#!%s\nimport os, sys\nif '--files-with-matches' in sys.argv:\n    sys.exit(2)\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (sys.executable, real, real)
    )
    (folder / "rg").chmod(0o755)
    return folder


DEFINITION = b"def plain():\n    pass\n"


# file name -> (content, the reason readdef gives)
UNSEARCHABLE = {
    "big.py": (DEFINITION + b"a = 1234567890\n" * 210_000, "fileTooLarge"),
    "latin.py": (DEFINITION + b"# \xe9\n", "invalidUtf8"),
    "script": (DEFINITION, "file type not covered"),
    "a.lua": (b"function plain() end\n", "file type not covered"),
    "locked.py": (DEFINITION, "permissionDenied"),
}


TWO = "def one():\n    pass\n\n\n@dec(\n    1,\n)\ndef two():\n    pass\n"


SAME = "def same():\n    pass\n"


LONG = "def same():\n" + "    pass\n" * 29  # 30 lines: nine of them are over the limit of 250


HUGE = "def same():\n" + "    pass\n" * 250  # 251 lines: over the limit by itself


def put_same(folder, count, source=SAME):
    files = ["many/f%03d.py" % n for n in range(count)]
    write(folder, dict.fromkeys(files, source))
    return files


def listing(files, last=251):
    return "".join("== %s:1-%d\n" % (file, last) for file in files)


def too_many(count, lines=None, listed=""):
    message = "readdef: same: %d definitions, %d lines, source not printed%s; name a file to see it\n"
    return message % (count, lines or 251 * count, listed)


def body(lines):
    return "def same():\n" + "    pass\n" * (lines - 1)


def heads(done):
    return printed(done.stdout)


DEFINES = (
    "#define A(x)          \\\n    do {              \\\n        /* first */   \\\n        g(x);         \\\n"
    "    } while (0)\n#define B(x)          \\\n    do { /* two */    \\\n        g(x);         \\\n"
    "    } while (0)\n#define C(x) x /* a\n   b */ + 1\n#define D 1 /* trailing\n text */\n"
)


# case -> (file name, source, name, the blocks' first and last lines, whether the first block has the warning)
CHOSEN = {
    # The second search ends the block where the first does not, and one of the two counts does not match.
    "an end that the searches disagree on": (
        "a.c",
        "int f(int a) {\n  if (a) {\n#ifndef NEW\n    g();\n#else\n    h();\n  }\n#endif\n}\n  return 0;\n}\n",
        "f",
        [(1, 9)],
        True,
    ),
    # Only the first search has this block, the second leaves its branch out.
    "an end that the second search does not have": (
        "a.c",
        "#ifdef A\nint x;\n#else\nint f(int a) {\n  if (a) {\n#ifndef NEW\n    g();\n#else\n    h();\n  }\n#endif\n}\n"
        "  return 0;\n}\n#endif\n",
        "f",
        [(4, 14)],
        True,
    ),
    # One of the counts does not match, as it should be with a header in each branch.
    "an end that the searches agree on": (
        "a.h",
        "#if OLD\nstatic void t(int a, int b) {\n    (void)b;\n#else\nstatic void t(int a) {\n#endif\n    g(a);\n}\n",
        "t",
        [(2, 8)],
        False,
    ),
    "a branch that ends the body before lines that are read": (
        "a.c",
        "int f(void) {\n#ifdef TAIL\n  return 1;\n}\n#else\n  return 2;\n}\n#endif\n"
        "int g(void) {\n#ifdef TAIL\n  return 1;\n}\n#else\n  return 2;\n}\n#endif\n",
        "f",
        [(1, 4)],
        False,
    ),
    "a definition after one of the same name that only the first search sees": (
        "a.cc",
        "#ifdef A\nint x;\n#else\nvoid f(int a) {\n}\n#endif\nAPI(int) f(char x) LOCKS(mu_) {\n  return 0;\n}\n",
        "f",
        [(4, 5), (7, 9)],
        False,
    ),
}


NO_FOLDER = (
    "readdef: no writable temporary folder: .h files are read as C, "
    "and a definition in C or C++ may be missing or cut short\n"
)


def without_a_temporary_folder(*args, cwd):
    return patched("import tempfile; tempfile.tempdir = %r" % str(cwd / "missing"), *args, cwd=cwd)


needs_scripts = pytest.mark.skipif(sys.platform == "win32", reason="needs a program that is a script")


def patched(patch, *args, cwd, text=True):
    """readdef, run by a Python that has run `patch` first."""
    code = patch + "\nimport runpy, sys; runpy.run_path(sys.argv.pop(1), run_name='__main__')"
    return subprocess.run(
        [sys.executable, "-I", "-c", code, str(READDEF), *args],
        cwd=cwd,
        capture_output=True,
        text=text,
        check=False,
        timeout=60,
    )


LOST = "readdef: second search failed, a definition in C or C++ may be missing or cut short: "


CRASHED = "ast-grep crashed or ran out of memory"


KILLED = "os.kill(os.getpid(), signal.SIGKILL)"


def crashing(folder, log, die=KILLED, only=".*"):
    """An `ast-grep` in `folder` that adds a line to `log` for each run and does `die` on a target with `crash_marker`.

    `only` is a pattern the target's name must match too.
    """
    folder.mkdir()
    real = shutil.which("ast-grep")
    return stand_in(
        folder,
        "import os, pathlib, re, signal, sys\n"
        "targets = sys.argv[sys.argv.index('--') + 1:]\n"
        "with open(%r, 'a') as log:\n"
        "    print(*targets, file=log)\n"
        "for target in map(pathlib.Path, targets):\n"
        "    files = target.rglob('*') if target.is_dir() else [target]\n"
        "    marked = any(f.is_file() and b'crash_marker' in f.read_bytes() for f in files)\n"
        "    if re.fullmatch(%r, target.name) and marked:\n"
        "        %s\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (str(log), only, die, real, real),
    )


def answer(*args, cwd, process=False, module=None, **words):
    """(exit code, stdout) of a run that must leave stderr empty.

    It runs in this process, with a new core() and with what it changes put back, or with `process` in one of its own,
    for what needs that: the start file, signals, a crash, a limit or the encoding of the output. `module`, a core() of
    the caller, takes the place of the new one, for calls that follow one another in it. `words` are those of Request
    beside the arguments, as readdef-mcp passes them.
    """
    if process:
        assert not words
        done = readdef(*args, cwd=cwd)
        assert done.stderr == ""
        return done.returncode, done.stdout
    module = module or core()
    written, said = io.BytesIO(), io.StringIO()
    # As cli() sets up stdout; read back below as a pipe is read with text=True.
    out = io.TextIOWrapper(written, encoding="utf-8", errors="backslashreplace", newline="\n")
    # tempfile reads TMPDIR once in a process.
    with contextlib.chdir(cwd), mock.patch.dict(os.environ), mock.patch.object(tempfile, "tempdir", None):
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(said):
            argv = [str(arg) for arg in args]
            code = module.answer(module.Request(argv, **words)) if words else module.dispatch(argv)
        out.flush()
    assert said.getvalue() == ""
    return code, io.TextIOWrapper(io.BytesIO(written.getvalue()), encoding="utf-8").read()


PAIR = "def one():\n    pass\n\n\ndef two():\n    pass\n"


def repository(tmp_path, monkeypatch, files):
    """A git repository in `tmp_path`/repo with a few files that define `plain`, a home of its own, and `files`."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))  # the home folder on Windows
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    write(tmp_path, dict.fromkeys(("repo/sub/a.py", "repo/sub/d/x.py", "repo/other/o.py"), DEFINITION))
    git(tmp_path / "repo", "init", "-q")
    write(tmp_path, files)


def function(name, hits, length, step=1):
    """A Python function of `length` lines that holds KEY on line 2 and each `step` lines on, `hits` times."""
    keys = {2 + step * n for n in range(hits)}
    return "def %s():\n" % name + "".join("    KEY\n" if n in keys else "    pass\n" for n in range(2, length + 1))


def dense(name, length):
    """A function with KEY so often that all of it is printed, not only the lines around the hits."""
    return function(name, (length + 5) // 8, length, step=8)


def capped(*args, cwd, cap=None, monkeypatch):
    """(exit code, stdout) of a run with READDEF_MAX_CHARS, which holds it unless it is very small."""
    if cap is not None:
        monkeypatch.setenv("READDEF_MAX_CHARS", str(cap))
    code, out = answer(*args, cwd=cwd)
    assert cap is None or cap < 1000 or len(out) <= cap, len(out)
    return code, out


def of_lines(name, lines, text="x" * 40):
    return "def %s():\n" % name + '    a = "%s"\n' % text * (lines - 1)


def repository_of(folder, files):
    git(folder, "init", "-q")
    write(folder, files)


WANTED = "def wanted():\n    pass\n"


# What an installer's command does, without `-I`: the arguments are the program's.
START = (
    "import sys; sys.path.insert(0, sys.argv.pop(1)); import readdef_start; "
    "sys.argv[0] = 'readdef'; readdef_start.main()"
)
SERVE = "import sys; sys.path.insert(0, sys.argv.pop(1)); import readdef_start; sys.exit(readdef_start.mcp())"


SERVER = [sys.executable, "-c", SERVE, str(ROOT / "src")]


def install(folder, source=ROOT / "src"):
    """The commands that pyproject.toml declares, in `folder`, written as an installer writes them."""
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["scripts"]
    folder.mkdir()
    for command, entry in scripts.items():
        module, function = entry.split(":")
        (folder / command).write_text(
            "#!%s\nimport sys\nsys.path.insert(0, %r)\nfrom %s import %s\nsys.exit(%s())\n"
            % (sys.executable, str(source), module, function, function)
        )
        (folder / command).chmod(0o755)
    return folder


class Client:
    """The server as a subprocess, driven over stdio with newline-delimited JSON. `command` is its program, or a whole
    command line as a list. A None in `env` removes an inherited variable.
    """

    def __init__(self, command, cwd, env=None):
        environment = {key: value for key, value in os.environ.items() if not key.startswith("READDEF_")}
        for key, value in (env or {}).items():
            if value is None:
                environment.pop(key, None)
            else:
                environment[key] = value
        self.proc = subprocess.Popen(
            command if isinstance(command, list) else [str(command)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=cwd,
            env=environment,
        )
        self.ident = 0

    def send_message(self, message):
        """Write one raw JSON-RPC message (a request or a notification), without waiting for a reply."""
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()

    def post(self, method, params=None):
        """Write one request, without waiting for the reply."""
        self.ident += 1
        message = {"jsonrpc": "2.0", "id": self.ident, "method": method}
        if params is not None:
            message["params"] = params
        self.send_message(message)

    def send(self, arguments):
        """Write one tools/call of the read tool, without waiting for the reply."""
        self.post("tools/call", {"name": "read", "arguments": arguments})

    def read_message(self):
        """The next reply line, parsed whole: id, result and all."""
        assert self.proc.stdout and self.proc.stderr
        line = self.proc.stdout.readline()
        assert line, f"the server closed its stdout; stderr: {self.proc.stderr.read()}"
        return json.loads(line)

    def request(self, method, params=None):
        self.post(method, params)
        return self.read_message()

    def read_reply(self):
        """The (text, isError) of the oldest unanswered call."""
        reply = self.read_message()
        assert "result" in reply, reply
        result = reply["result"]
        return result["content"][0]["text"], result["isError"]

    def call(self, arguments):
        """One tools/call of the read tool: the result text and whether it is an error."""
        self.send(arguments)
        return self.read_reply()

    def close_stdin(self):
        assert self.proc.stdin
        self.proc.stdin.close()

    def close(self):
        with contextlib.suppress(OSError):
            self.close_stdin()
        self.proc.wait(timeout=10)


def printed_numbers(out, name):
    """The line numbers that the blocks of the file `name` print in `out`."""
    numbers, of = [], None
    for line in out.splitlines():
        if line.startswith("== "):
            of = line[3:].split(":")[0].split(" ")[0]
        elif of == name and (number := line.partition(":")[0]).isdigit():
            numbers.append(int(number))
    return numbers


def assert_next_is_new(out):
    """What `out` names to read next is not printed in it, and no line is named twice."""
    for calls in re.findall(r"read next: (.*)$", out, re.MULTILINE):
        for name, spans in re.findall(r"(\S+?):([\d,-]+)", calls):
            named = [
                n for span in spans.split(",") for n in range(int(span.split("-")[0]), int(span.split("-")[-1]) + 1)
            ]
            assert len(named) == len(set(named)), out
            assert not set(named) & set(printed_numbers(out, name)), out
