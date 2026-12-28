"""readdef-mcp: the installed command, driven over stdio."""

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tomllib

import pytest
from helpers import READDEF, ROOT, needs_scripts

pytestmark = needs_scripts


def install(folder):
    """The commands that pyproject.toml declares, in `folder`, written as an installer writes them."""
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["scripts"]
    folder.mkdir()
    for command, entry in scripts.items():
        module, function = entry.split(":")
        (folder / command).write_text(
            "#!%s\nimport sys\nsys.path.insert(0, %r)\nfrom %s import %s\nsys.exit(%s())\n"
            % (sys.executable, str(ROOT / "src"), module, function, function)
        )
        (folder / command).chmod(0o755)
    return folder


SAMPLE_PY = '''"""Sample module."""

CONSTANT = 42


def greet(name):
    """Greet someone."""
    return f"hello {name}"


class Greeter:
    def greet(self, name):
        return greet(name)
'''

NOTES_MD = """# Title

Intro text.

## Setup

Setup body line one.
Setup body line two.

## Usage

Usage body.
"""

BIG_PY = "\n\n".join(f"def f{i:03d}():\n    return {i}" for i in range(50)) + "\n"


class Client:
    """The server as a subprocess, driven over stdio with newline-delimited JSON."""

    def __init__(self, command, cwd, env=None):
        environment = {key: value for key, value in os.environ.items() if not key.startswith("READDEF_")}
        if env:
            environment.update(env)
        self.proc = subprocess.Popen(
            [str(command)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=cwd,
            env=environment,
        )
        self.ident = 0

    def request(self, method, params=None):
        assert self.proc.stdin and self.proc.stdout and self.proc.stderr
        self.ident += 1
        message = {"jsonrpc": "2.0", "id": self.ident, "method": method}
        if params is not None:
            message["params"] = params
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        assert line, f"the server closed its stdout; stderr: {self.proc.stderr.read()}"
        return json.loads(line)

    def call(self, arguments):
        """One tools/call of the read tool: the result text and whether it is an error."""
        reply = self.request("tools/call", {"name": "read", "arguments": arguments})
        assert "result" in reply, reply
        result = reply["result"]
        return result["content"][0]["text"], result["isError"]

    def close(self):
        assert self.proc.stdin
        with contextlib.suppress(BrokenPipeError):
            self.proc.stdin.close()
        self.proc.wait(timeout=10)


@pytest.fixture
def command(tmp_path):
    return install(tmp_path / "bin") / "readdef-mcp"


@pytest.fixture
def tree(tmp_path):
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "sample.py").write_text(SAMPLE_PY)
    (folder / "notes.md").write_text(NOTES_MD)
    (folder / "big.py").write_text(BIG_PY)
    return folder


@pytest.fixture
def client(command, tree):
    instance = Client(command, tree)
    yield instance
    instance.close()


def test_initialize(client):
    reply = client.request(
        "initialize",
        {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "pytest", "version": "1"}},
    )
    result = reply["result"]
    assert result["serverInfo"] == {"name": "readdef", "version": "1"}
    assert result["protocolVersion"] == "2025-06-18"
    assert "tools" in result["capabilities"]


def test_tools_list(client):
    reply = client.request("tools/list")
    tools = reply["result"]["tools"]
    assert [tool["name"] for tool in tools] == ["read"]
    tool = tools[0]
    assert set(tool["inputSchema"]["properties"]) == {"names", "locations", "pattern", "calls", "paths", "outline"}
    assert tool["inputSchema"]["additionalProperties"] is False
    assert tool["annotations"]["readOnlyHint"] is True
    # The answer is sent in every session: it must stay small.
    assert len(json.dumps(reply)) < 2000


def test_protocol_errors(client):
    assert client.request("no/such-method")["error"]["code"] == -32601
    assert client.request("tools/call", {"name": "nope", "arguments": {}})["error"]["code"] == -32602
    assert client.proc.stdin and client.proc.stdout
    client.proc.stdin.write("not json\n")
    client.proc.stdin.flush()
    assert json.loads(client.proc.stdout.readline())["error"]["code"] == -32700


def test_names(client):
    text, failed = client.call({"names": ["greet"], "paths": ["."]})
    assert not failed
    assert "== sample.py:6-8" in text
    assert "def greet(name):" in text
    assert "== sample.py:12-13" in text  # the method of the same name, too


def test_names_default_folder(client):
    # Without paths, readdef searches the server's own current directory.
    text, failed = client.call({"names": ["Greeter"]})
    assert not failed
    assert "class Greeter:" in text


def test_heading(client):
    text, failed = client.call({"names": ["# Setup"], "paths": ["notes.md"]})
    assert not failed
    assert "## Setup" in text
    assert "Setup body line one." in text


def test_a_release_by_version(client, tree):
    (tree / "CHANGELOG.md").write_text(
        "## [Unreleased]\n\n## [1.2.3] - 2024-05-01\n\n### Added\n\n- Feature A\n\n## [1.2.2] - 2024-04-01\n\n- Old\n"
    )
    text, failed = client.call({"names": ["1.2.3"], "paths": ["CHANGELOG.md"]})
    assert not failed
    assert "== CHANGELOG.md:3-7" in text
    assert "### Added" in text and "- Feature A" in text
    assert "1.2.2" not in text  # the whole release, not up to its first subsection


def test_paths_restrict_the_search(client):
    text, failed = client.call({"names": ["f007"], "paths": ["big.py"]})
    assert not failed
    assert "def f007():" in text
    assert "sample.py" not in text


def test_locations(client):
    text, failed = client.call({"locations": ["sample.py:13"]})
    assert not failed
    assert "def greet(self, name):" in text  # the innermost definition around the line
    text, failed = client.call({"locations": ["sample.py:1-3"]})
    assert not failed
    assert "CONSTANT = 42" in text
    text, failed = client.call({"locations": ["notes.md"]})
    assert not failed
    assert "# Title" in text
    assert "Usage body." in text  # a FILE alone is printed whole


def test_pattern(client):
    text, failed = client.call({"pattern": "hello", "paths": ["."]})
    assert not failed
    assert "def greet(name):" in text  # the function around the hit


def test_calls(client):
    text, failed = client.call({"calls": ["greet"], "paths": ["."]})
    assert not failed
    # One line per call, named by the method around it, and no code around it.
    assert text == "sample.py:13: greet:         return greet(name)\n"


def test_outline(client):
    text, failed = client.call({"outline": ["sample.py", "notes.md"]})
    assert not failed
    assert text == (
        "sample.py:6-8 def greet(name):\n"
        "sample.py:11-13 class Greeter:\n"
        "sample.py:12-13   def greet(self, name):\n"
        "notes.md:1-3 # Title\n"
        "notes.md:5-8   ## Setup\n"
        "notes.md:10-12   ## Usage\n"
    )


def test_outline_goes_alone(client):
    for arguments in (
        {"outline": ["sample.py"], "names": ["greet"]},
        {"outline": ["sample.py"], "locations": ["sample.py:6"]},
        {"outline": ["sample.py"], "calls": ["greet"]},
        {"outline": ["sample.py"], "pattern": "x"},
        {"outline": ["sample.py"], "paths": ["."]},
        {"outline": "sample.py"},
        {"outline": [""]},
        {"outline": ["-h"]},
    ):
        text, failed = client.call(arguments)
        assert failed, arguments
        assert text


def test_calls_suggests_the_near_defined_name_for_a_misspelling(client):
    text, failed = client.call({"calls": ["gret"], "paths": ["."]})
    assert not failed
    assert "no call found: gret; near: greet sample.py:6" in text


def test_pattern_miss_suggests_the_near_defined_name(client):
    text, failed = client.call({"pattern": "gret", "paths": ["."]})
    assert not failed
    assert "no hit: gret" in text
    assert "not found: gret; near: greet sample.py:6" in text


def test_miss_is_a_normal_result(client):
    text, failed = client.call({"names": ["no_such_name_xyz"], "paths": ["."]})
    assert not failed
    assert "not found" in text
    text, failed = client.call({"pattern": "zzz_no_hit", "paths": ["."]})
    assert not failed
    assert "no hit" in text


def test_bad_input(client):
    for arguments in (
        {},
        {"paths": ["."]},
        {"names": ["greet"], "pattern": "x"},
        {"names": "greet"},
        {"names": [""]},
        {"bogus": 1},
        {"calls": ["greet"], "pattern": "x"},
        {"calls": ["greet"], "names": ["greet"]},
        {"calls": ["greet"], "locations": ["sample.py:1"]},
        {"calls": "greet"},
        {"calls": [""]},
    ):
        text, failed = client.call(arguments)
        assert failed, arguments
        assert text


def test_calls_errors_show_one_valid_example(client):
    text, failed = client.call({"calls": ["greet"], "names": ["greet"]})
    assert failed and 'e.g. {"calls": ["async_load"]}' in text
    text, failed = client.call({"calls": ["greet"], "pattern": "x"})
    assert failed and 'e.g. {"calls": ["async_load"]}' in text
    for value in ("sample.py:1", "no/such.py", "Greeter.greet"):
        text, failed = client.call({"calls": [value]})
        assert failed, value
        assert "bare names" in text and 'e.g. "calls": ["async_load"]' in text


def test_a_glob_in_paths_and_in_locations(client):
    text, failed = client.call({"names": ["greet"], "paths": ["sam*.py"]})
    assert not failed and "== sample.py:6-8" in text
    text, failed = client.call({"names": ["greet"], "paths": ["nope*.py"]})
    assert failed and "no file matches: nope*.py" in text
    text, failed = client.call({"locations": ["sam*.py:6"]})
    assert not failed and "== sample.py:6-8" in text


def test_a_folder_in_locations_prints_its_files(client, tree):
    (tree / "sub").mkdir()
    (tree / "sub" / "other.py").write_text("def other():\n    return 1\n")
    text, failed = client.call({"locations": ["sub"]})
    assert not failed
    assert text == "== sub/other.py:1-2\n1:def other():\n2:    return 1\n"
    text, failed = client.call({"locations": ["sub:1"]})
    assert failed and "is a folder" in text


def test_bad_call_is_a_tool_error(client):
    # readdef exits 2: a path that does not exist, a bad pattern.
    text, failed = client.call({"names": ["greet"], "paths": ["nope/"]})
    assert failed
    assert "no such file or directory" in text
    text, failed = client.call({"pattern": "([", "paths": ["."]})
    assert failed
    assert "bad pattern" in text


def test_leading_dash(client, tree):
    # The server refuses values that readdef would read as its own options, without running readdef.
    for arguments in (
        {"names": ["-h"]},
        {"names": ["--near"]},
        {"names": ["-e"]},
        {"locations": ["-x:3"]},
        {"paths": ["--near"]},
        {"calls": ["--callers"]},
    ):
        text, failed = client.call(arguments)
        assert failed, arguments
        assert "option" in text
    # A pattern stands directly after "-e" and is taken as its argument, so a leading dash is safe there:
    # it is searched as a regex, not read as the --near option.
    text, failed = client.call({"pattern": "--near", "paths": ["."]})
    assert not failed
    assert "no hit: --near" in text


def test_max_chars(command, tree):
    # readdef caps its own output at READDEF_MAX_CHARS; the server keeps that limit and passes it through.
    capped = Client(command, tree, env={"READDEF_MAX_CHARS": "300"})
    try:
        text, failed = capped.call({"locations": ["big.py"]})
    finally:
        capped.close()
    assert not failed
    assert len(text) <= 400
    assert "over 300 characters" in text
    assert "read next" in text
    broken = Client(command, tree, env={"READDEF_MAX_CHARS": "abc"})
    try:
        text, failed = broken.call({"names": ["greet"]})
    finally:
        broken.close()
    assert failed
    assert "READDEF_MAX_CHARS" in text


def stub(path, script):
    path.write_text("#!/bin/sh\n%s\n" % script)
    path.chmod(0o755)
    return path


def test_timeout(command, tree):
    slow = stub(tree / "slow-readdef", "exec sleep 30")
    client = Client(command, tree, env={"READDEF_BIN": str(slow), "READDEF_TIMEOUT_S": "1"})
    try:
        text, failed = client.call({"names": ["greet"]})
    finally:
        client.close()
    assert failed
    assert "longer than 1 s" in text


def test_the_readdef_beside_the_command_runs_unless_another_is_named(command, tree):
    # PATH has rg and another readdef: the one installed with the command still runs.
    other = tree.parent / "other"
    other.mkdir()
    (other / "rg").symlink_to(shutil.which("rg"))
    stub(other / "readdef", "echo the readdef on PATH")
    named = stub(other / "named", "echo the named readdef")
    for env, expected in (({}, "def greet(name):"), ({"READDEF_BIN": str(named)}, "the named readdef")):
        client = Client(command, tree, env={"PATH": str(other), **env})
        try:
            text, failed = client.call({"names": ["greet"], "paths": ["sample.py"]})
        finally:
            client.close()
        assert not failed, text
        assert expected in text


def call_with_pythonpath(command, tree):
    """The result of one call to a server whose environment has the searched folder in PYTHONPATH."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("READDEF_")}
    env["PYTHONPATH"] = "."
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call"}
    call["params"] = {"name": "read", "arguments": {"names": ["greet"], "paths": ["sample.py"]}}
    done = subprocess.run(
        [str(command)],
        input=json.dumps(call) + "\n",
        cwd=tree,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert (done.returncode, done.stderr) == (0, "")
    return json.loads(done.stdout)["result"]


def test_a_module_of_the_searched_folder_does_not_stand_for_one_of_python(command, tree):
    # Modules that the server or readdef import and that a start of Python does not.
    for name in ("json", "subprocess", "selectors", "bisect", "readdef_mcp", "readdef_core"):
        (tree / (name + ".py")).write_text("raise SystemExit('a module of the project was imported')\n")
    result = call_with_pythonpath(command, tree)
    assert (result["isError"], "def greet(name):" in result["content"][0]["text"]) == (False, True), result


def test_the_started_readdef_does_not_get_pythonpath(command, tree):
    # A start of Python runs sitecustomize before any line of readdef: the server's own start does, its readdef's not.
    (tree / "sitecustomize.py").write_text("with open('starts', 'a') as log:\n    print('start', file=log)\n")
    assert not call_with_pythonpath(command, tree)["isError"]
    assert (tree / "starts").read_text() == "start\n"


def test_agents_prints_the_text_that_the_docs_show(command, tree):
    done = subprocess.run([str(command), "--agents"], cwd=tree, capture_output=True, text=True, check=False, timeout=60)
    assert (done.returncode, done.stderr) == (0, "")
    assert "```markdown\n%s```\n" % done.stdout in (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
    assert (
        done.stdout
        != subprocess.run(
            [sys.executable, "-I", str(READDEF), "--agents"], capture_output=True, text=True, check=True, timeout=60
        ).stdout
    )


@pytest.mark.parametrize(("args", "code"), [(["-h"], 0), (["--agents", "a"], 2), (["sample.py"], 2)])
def test_other_arguments_print_the_usage(command, tree, args, code):
    done = subprocess.run([str(command), *args], cwd=tree, capture_output=True, text=True, check=False, timeout=60)
    assert (done.returncode, done.stdout.startswith("usage: readdef-mcp"), done.stderr) == (code, True, "")


def serve(command, tree, text, **env):
    """The server given `text` on stdin and then its end: the finished process."""
    environment = {key: value for key, value in os.environ.items() if not key.startswith("READDEF_")}
    return subprocess.run(
        [str(command)],
        input=text,
        cwd=tree,
        env={**environment, **env},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def read_call(ident):
    message = {"jsonrpc": "2.0", "id": ident, "method": "tools/call"}
    message["params"] = {"name": "read", "arguments": {"names": ["greet"], "paths": ["sample.py"]}}
    return message


@pytest.mark.parametrize("ident", [[1], {"a": 1}])
def test_a_cancel_of_no_possible_id_is_ignored(client, ident):
    assert client.proc.stdin
    notification = {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": ident}}
    client.proc.stdin.write(json.dumps(notification) + "\n")
    assert client.request("ping")["result"] == {}


@pytest.mark.parametrize("value", ["inf", "1e12", "nan", "-1"])
def test_an_unusable_timeout_gives_the_default(command, tree, value):
    done = serve(command, tree, json.dumps(read_call(1)) + "\n", READDEF_TIMEOUT_S=value)
    assert (done.returncode, done.stderr) == (0, "")
    assert "def greet(name):" in json.loads(done.stdout)["result"]["content"][0]["text"]


def test_stdin_that_is_no_pipe(command, tree):
    (tree / "requests").write_text(json.dumps(read_call(1)) + "\n")
    for source, replies in ((os.devnull, 0), (str(tree / "requests"), 1)):
        with open(source) as stdin:
            done = subprocess.run(
                [str(command)], stdin=stdin, cwd=tree, capture_output=True, text=True, check=False, timeout=60
            )
        assert (done.returncode, done.stderr, len(done.stdout.splitlines())) == (0, "", replies)


def test_a_last_request_without_a_newline_is_answered(command, tree):
    done = serve(command, tree, json.dumps(read_call(1)))
    assert (done.returncode, done.stderr) == (0, "")
    assert json.loads(done.stdout)["id"] == 1


def test_each_request_of_a_batch_gets_its_own_reply(command, tree):
    notification = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    batch = [{"jsonrpc": "2.0", "id": "a", "method": "ping"}, notification, read_call("b")]
    done = serve(command, tree, json.dumps(batch) + "\n[]\n")
    assert (done.returncode, done.stderr) == (0, "")
    replies = [json.loads(line) for line in done.stdout.splitlines()]
    assert sorted(str(reply["id"]) for reply in replies) == ["None", "a", "b"]
    assert [reply["error"]["code"] for reply in replies if reply["id"] is None] == [-32600]  # the empty batch
    assert all("result" in reply for reply in replies if reply["id"] is not None)


def test_a_request_without_a_method_is_answered_with_its_id(client):
    assert client.proc.stdin and client.proc.stdout
    client.proc.stdin.write('{"jsonrpc": "2.0", "id": 9}\n')
    client.proc.stdin.flush()
    reply = json.loads(client.proc.stdout.readline())
    assert (reply["id"], reply["error"]["code"]) == (9, -32600)
