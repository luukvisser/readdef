"""readdef-mcp's stay-alive backend, a forked worker per call, the default, and the calls side by side in both."""

import contextlib
import json
import os
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
import tomllib

import pytest
from helpers import ROOT, needs_scripts

pytestmark = [
    needs_scripts,
    pytest.mark.skipif(not hasattr(os, "fork"), reason="the stay-alive backend needs os.fork"),
]

SUBPROCESS = {"READDEF_STAY_ALIVE": "0"}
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
    """The server as a subprocess, driven over stdio with newline-delimited JSON."""

    def __init__(self, command, cwd, env=None):
        environment = {key: value for key, value in os.environ.items() if not key.startswith("READDEF_")}
        if env:
            for key, value in env.items():
                if value is None:  # None removes an inherited variable
                    environment.pop(key, None)
                else:
                    environment[key] = value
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

    def send(self, arguments):
        """Write one tools/call of the read tool, without waiting for the reply."""
        self.ident += 1
        message = {"jsonrpc": "2.0", "id": self.ident, "method": "tools/call"}
        message["params"] = {"name": "read", "arguments": arguments}
        self.send_message(message)

    def send_message(self, message):
        """Write one raw JSON-RPC message (a request or a notification), without waiting for a reply."""
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()

    def read_message(self):
        """The next reply line, parsed whole — id, result and all."""
        assert self.proc.stdout is not None
        line = self.proc.stdout.readline()
        assert line, "the server closed its stdout"
        return json.loads(line)

    def read_reply(self):
        """The (text, isError) of the oldest unanswered call."""
        result = self.read_message()["result"]
        return result["content"][0]["text"], result["isError"]

    def call(self, arguments):
        self.send(arguments)
        return self.read_reply()

    def close_stdin(self):
        assert self.proc.stdin is not None
        self.proc.stdin.close()

    def close(self):
        with contextlib.suppress(BrokenPipeError, OSError):
            self.close_stdin()
        self.proc.wait(timeout=10)


@pytest.fixture
def command(tmp_path):
    return install(tmp_path / "bin") / "readdef-mcp"


@pytest.fixture
def tree(tmp_path):
    folder = tmp_path / "project"
    (folder / "big").mkdir(parents=True)
    (folder / "sample.py").write_text(SAMPLE_PY)
    (folder / "notes.md").write_text(NOTES_MD)
    # Printed whole, this is over the default READDEF_MAX_CHARS of 24000 characters.
    (folder / "big" / "big.py").write_text("\n\n".join(f"def f{i:04d}():\n    return {i}" for i in range(1000)) + "\n")
    return folder


def make_slow_tool(tmp_path, name, tool="rg", seconds=2):
    """A folder whose `tool` sleeps `seconds` while the hold file exists, then runs the real one.

    Returns (folder, hold file, pid file); the pid file holds the pid of a run that slept.
    """
    folder = tmp_path / name
    folder.mkdir()
    hold = tmp_path / f"{name}-hold"
    pidfile = tmp_path / f"{name}.pid"
    real = shutil.which(tool)
    assert real
    (folder / tool).write_text(
        "#!/bin/sh\n"
        f"if [ -e {shlex.quote(str(hold))} ]; then\n"
        # Renamed into place, so that a test that sees the pid file reads a whole pid.
        f"  echo $$ > {shlex.quote(str(pidfile))}.$$ && mv {shlex.quote(str(pidfile))}.$$ {shlex.quote(str(pidfile))}\n"
        f"  sleep {seconds}\n"
        "fi\n"
        f'exec {shlex.quote(real)} "$@"\n'
    )
    (folder / tool).chmod(0o755)
    return folder, hold, pidfile


def with_tool(folder, **extra):
    """The server environment: the stub folder first on PATH, plus `extra`."""
    env = {"PATH": str(folder) + os.pathsep + os.environ["PATH"]}
    env.update(extra)
    return env


SEQUENCE = [
    {"names": ["greet"], "paths": ["sample.py"]},  # a hit
    {"names": ["greet", "Greeter", "# Setup"], "paths": ["sample.py", "notes.md"]},  # several names
    {"names": ["no_such_name_xyz"], "paths": ["sample.py"]},  # not found
    {"pattern": "hello", "paths": ["sample.py"]},  # -e
    {"locations": ["sample.py:13"]},  # FILE:LINE
    {"names": ["greet"], "bogus": 1},  # bad use, refused by the server
    {"names": ["greet"], "paths": ["../nope/"]},  # bad use, exit 2
    {"locations": ["sample.py:6-8"]},  # a range that is one definition: prints a tip
    {"names": ["greet"], "paths": ["sample.py"]},  # must not print that tip
    {"locations": ["big/big.py"]},  # over the READDEF_MAX_CHARS cap
    {"names": ["greet"], "paths": ["sample.py"]},  # clean after the over-cap call
    {"locations": ["big/big.py"]},  # the same over-cap call again, identical
]


def run_session(command, cwd, env):
    """The (text, isError) of each call of SEQUENCE in one server session, and the server's stderr."""
    client = Client(command, cwd, env=env)
    try:
        results = [client.call(arguments) for arguments in SEQUENCE]
    finally:
        client.close()
    assert client.proc.stderr is not None
    return results, client.proc.stderr.read()


def test_the_same_sequence_in_both_backends(command, tree):
    plain, err_plain = run_session(command, tree, SUBPROCESS)
    alive, err_alive = run_session(command, tree, None)
    # No fallback warning on stderr: the stay-alive session really ran the forked-worker backend.
    assert err_plain == err_alive == ""
    assert alive == plain
    # The sequence means what it says, in the stay-alive session too:
    assert not alive[0][1] and "def greet(name):" in alive[0][0]
    assert not alive[2][1] and "not found" in alive[2][0]
    assert alive[5][1] and alive[6][1]  # both bad uses are tool errors
    assert 'tip: read with {"locations": ["sample.py:6"]}' in alive[7][0]  # a call that prints a tip
    assert "tip:" not in alive[8][0]  # and the next call does not inherit it
    assert "over 24000 characters" in alive[9][0]
    assert "tip:" not in alive[10][0] and "def greet(name):" in alive[10][0]
    assert alive[11] == alive[9]  # the over-cap call left nothing behind either


def test_readdef_bin_keeps_the_subprocess_backend(command, tree):
    # READDEF_BIN set means subprocess, also with READDEF_STAY_ALIVE=1: the named command runs, not a worker.
    named = tree / "named-readdef"
    named.write_text("#!/bin/sh\necho the named readdef\n")
    named.chmod(0o755)
    client = Client(command, tree, env={"READDEF_STAY_ALIVE": "1", "READDEF_BIN": str(named)})
    try:
        text, failed = client.call({"names": ["greet"]})
    finally:
        client.close()
    assert not failed
    assert "the named readdef" in text


def _child_of(pid):
    """The pid of a process whose parent is `pid`, or None; Linux's /proc, which the tests here that use it skip."""
    children = _children_of(pid)
    return children[0] if children else None


def _children_of(pid):
    """The pids of all of the process's children, from Linux's /proc."""
    try:
        with open(f"/proc/{pid}/task/{pid}/children") as f:
            return [int(p) for p in f.read().split()]
    except OSError:
        return []


def _wait_child(pid, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        child = _child_of(pid)
        if child is not None:
            return child
        time.sleep(0.002)
    return None


def _wait_children(pid, count, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        children = _children_of(pid)
        if len(children) >= count:
            return children
        time.sleep(0.002)
    return _children_of(pid)


def _wait_no_children(pid, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _children_of(pid):
            return True
        time.sleep(0.01)
    return not _children_of(pid)


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _all_dead(pids, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not any(_alive(pid) for pid in pids):
            return True
        time.sleep(0.01)
    return not any(_alive(pid) for pid in pids)


def _script_of(pid):
    """The script a process runs — the second word of its cmdline — as bytes; b"" when it is gone."""
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            parts = f.read().split(b"\0")
    except OSError:
        return b""
    return parts[1] if len(parts) > 1 else b""


def _mode_of(server, child, timeout=1.0):
    """The backend that produced `child`: "fork" or "subprocess".

    A forked worker never execs, so its cmdline stays the server's own. A child of Popen shows the server's
    cmdline only in the fork-to-exec window and then the readdef command's, so a single snapshot cannot tell
    the two apart; watching for the exec can. Used only for fork workers, which never exec.
    """
    own = _script_of(server.proc.pid)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        script = _script_of(child)
        if not script:
            return "gone"
        if own and script != own:
            return "subprocess"
        time.sleep(0.005)
    return "fork"


needs_proc = pytest.mark.skipif(not os.path.isdir("/proc"), reason="needs Linux's /proc")


@needs_proc
def test_timeout_kills_the_worker_and_leaves_no_child(command, tree, tmp_path):
    stub, hold, pidfile = make_slow_tool(tmp_path, "stub")
    hold.touch()
    client = Client(command, tree, env=with_tool(stub, READDEF_TIMEOUT_S="1"))
    try:
        client.send({"names": ["greet"], "paths": ["."]})  # the stub rg sleeps past the limit
        worker = _wait_child(client.proc.pid, timeout=0.9)
        text, failed = client.read_reply()
        assert failed
        assert "longer than 1 s" in text
        assert worker is not None  # the call really ran in a worker
        rg = int(pidfile.read_text())  # the child the worker started
        assert _all_dead([worker, rg])  # the timeout killed the worker and its child
        assert _child_of(client.proc.pid) is None  # and no child of the server is left
        hold.unlink()
        text, failed = client.call({"names": ["greet"], "paths": ["sample.py"]})
        assert not failed and "def greet(name):" in text  # the server still serves
    finally:
        hold.unlink(missing_ok=True)
        client.close()


@needs_proc
def test_a_killed_worker_does_not_take_down_the_server(command, tree, tmp_path):
    stub, hold, _pidfile = make_slow_tool(tmp_path, "stub")
    hold.touch()
    client = Client(command, tree, env=with_tool(stub))
    try:
        client.send({"names": ["greet"], "paths": ["."]})  # sleeps in the stub rg, past any timeout
        worker = _wait_child(client.proc.pid)
        assert worker is not None
        try:
            os.killpg(worker, signal.SIGKILL)  # the worker's own group: it and the rg it started
        except ProcessLookupError:  # it had not made its own group yet
            os.kill(worker, signal.SIGKILL)
        text, failed = client.read_reply()
        assert failed
        assert "exited with code -9" in text  # a signal is a tool error, not a "not found"
        assert _all_dead([worker])
        hold.unlink()
        text, failed = client.call({"names": ["greet"], "paths": ["sample.py"]})
        assert not failed and "def greet(name):" in text  # the server survived its worker
    finally:
        hold.unlink(missing_ok=True)
        client.close()


@needs_proc
@pytest.mark.skipif(sys.platform != "linux", reason="PR_SET_PDEATHSIG is Linux's")
def test_a_dead_server_leaves_no_worker(command, tree, tmp_path):
    stub, hold, _pidfile = make_slow_tool(tmp_path, "stub")
    hold.touch()
    client = Client(command, tree, env=with_tool(stub))
    try:
        client.send({"names": ["greet"], "paths": ["."]})  # sleeps in the stub rg
        worker = _wait_child(client.proc.pid)
        assert worker is not None
        client.proc.kill()  # SIGKILL the server
        client.proc.wait(timeout=10)
        assert _all_dead([worker])  # the worker dies with its server, not seconds later with the stub
    finally:
        hold.unlink(missing_ok=True)
        with contextlib.suppress(ProcessLookupError):
            os.killpg(worker, signal.SIGKILL)  # the stub rg the worker started, if it outlives it


@needs_proc
def test_every_server_stays_alive(command, tree, tmp_path):
    """Every server forks its own workers, also while another one runs a call."""
    stub, hold, _pidfile = make_slow_tool(tmp_path, "stub")
    hold.touch()  # the folder search sleeps in the stub rg, so each worker stays up long enough to watch
    call = {"names": ["f0500"], "paths": ["big"]}
    env = with_tool(stub)
    clients = [Client(command, tree, env=env) for _ in range(2)]
    try:
        for client in clients:
            client.send(call)
        children = [_wait_child(client.proc.pid) for client in clients]
        assert all(children)
        for client, child in zip(clients, children, strict=True):
            assert _mode_of(client, child) == "fork"  # both servers forked a worker, side by side
        hold.unlink()
        answers = [client.read_reply() for client in clients]
        assert answers[0] == answers[1]  # identical answers
        assert not answers[0][1] and "def f0500():" in answers[0][0]
    finally:
        hold.unlink(missing_ok=True)
        for client in clients:
            client.close()


# The observation driver for test_a_forked_call_imports_no_new_module, run as its own process with the src
# folder, the tree and a log folder as arguments. It forks a child that runs the real server main() over two
# pipes, so the calls go through the whole loop side by side, with two hooks that only record: an at-fork
# handler that snapshots sys.modules in each child (a worker's starting point: the server at fork, after the
# preload), and an os._exit patch that dumps the child's delta against that snapshot (core.cli() ends in
# os._exit, so the patch runs in every worker). A control child that imports a module on purpose proves the
# recording is not vacuous.
DRIVER = r"""
import json
import os
import select
import sys
import time

src, tree, logdir = sys.argv[1:4]
os.environ["READDEF_STAY_ALIVE"] = "1"
os.environ.pop("READDEF_BIN", None)
os.chdir(tree)
sys.path.insert(0, src)

state = {}
real_exit = os._exit


def patched_exit(code):
    if "dumped" not in state:
        state["dumped"] = True
        delta = sorted(set(sys.modules) - state.get("base", set()))
        with open(os.path.join(logdir, "delta-%d" % os.getpid()), "w") as f:
            f.write("\n".join(delta))
    real_exit(code)


os._exit = patched_exit


def after_in_child():
    state["base"] = set(sys.modules)
    state.pop("dumped", None)


os.register_at_fork(after_in_child=after_in_child)

CALLS = [
    (1, "name", {"names": ["greet"], "paths": ["sample.py"]}, "def greet(name):"),
    (2, "line", {"locations": ["sample.py:6"]}, "def greet(name):"),
    (3, "pattern", {"pattern": "hello", "paths": ["sample.py"]}, "def greet(name):"),
    (4, "not found", {"names": ["no_such_name_xyz"], "paths": ["broken"]}, "not found"),
    (5, "syntax error", {"names": ["fine"], "paths": ["broken/mixed2.py"]}, "def fine():"),
    (6, "over cap", {"locations": ["big/big.py"]}, "over 24000 characters"),
]

req_r, req_w = os.pipe()
rep_r, rep_w = os.pipe()
pid = os.fork()
if pid == 0:
    # The server child: the real entry point, with stdin and stdout as the two pipes.
    os.close(req_w)
    os.close(rep_r)
    os.dup2(req_r, 0)
    os.dup2(rep_w, 1)
    if req_r > 2:
        os.close(req_r)
    if rep_w > 2:
        os.close(rep_w)
    sys.argv = ["readdef-mcp"]  # not the driver's arguments: main() would print its usage and exit
    from readdef_start import mcp

    sys.exit(mcp())

os.close(req_r)
os.close(rep_w)
os.set_blocking(rep_r, False)

problems = []
replies = {}
buf = b""
deadline = time.monotonic() + 60
os.write(
    req_w,
    b"".join(
        json.dumps(
            {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": "read", "arguments": args}}
        ).encode()
        + b"\n"
        for i, _label, args, _expect in CALLS
    ),
)
while len(replies) < len(CALLS) and time.monotonic() < deadline:
    ready, _, _ = select.select([rep_r], [], [], 1.0)
    if not ready:
        if os.waitpid(pid, os.WNOHANG)[0] == pid:
            break
        continue
    try:
        chunk = os.read(rep_r, 65536)
    except BlockingIOError:
        continue
    if not chunk:
        break
    buf += chunk
    while b"\n" in buf:
        line, buf = buf.split(b"\n", 1)
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            problems.append("unparsable reply line: %r" % line[:80])
            continue
        replies[message.get("id")] = message

os.close(req_w)
os.waitpid(pid, 0)

for i, label, _args, expect in CALLS:
    message = replies.get(i)
    if message is None:
        problems.append("%s: no reply" % label)
        continue
    result = message.get("result", {})
    text = result.get("content", [{}])[0].get("text", "")
    if expect not in text:
        problems.append("%s: expected %r in the answer, got %r" % (label, expect, text[:80]))
    if result.get("isError"):
        problems.append("%s: isError" % label)
    if "DeprecationWarning" in text:
        problems.append("%s: a DeprecationWarning reached the answer" % label)

absent = next(m for m in ("csv", "plistlib", "xml", "this") if m not in sys.modules)
control = os.fork()
if control == 0:
    __import__(absent)
    os._exit(0)
os.waitpid(control, 0)

deltas = {}
for name in sorted(os.listdir(logdir)):
    if name.startswith("delta-"):
        with open(os.path.join(logdir, name)) as f:
            deltas[name] = f.read().splitlines()
control_delta = deltas.pop("delta-%d" % control, [])
if absent not in control_delta:
    problems.append("control: importing %r was not recorded" % absent)
for key, delta in deltas.items():
    if delta:
        problems.append("%s imported new modules: %s" % (key, ", ".join(delta)))
if len(deltas) != len(CALLS):
    problems.append("expected %d worker deltas, found %d" % (len(CALLS), len(deltas)))

print(json.dumps({"problems": problems, "deltas": deltas, "control": control_delta}, indent=1))
sys.exit(1 if problems else 0)
"""


def test_a_forked_call_imports_no_new_module(tmp_path):
    """After the preload, a forked call of each kind imports no new module; a new lazy import fails this test.

    The kinds: a name, a FILE:LINE, a pattern, a name not found in a folder, a block printed from a file that
    also holds a real syntax error (which reaches error_spans -> real_syntax_error -> compiles/logical_line),
    and an output over the READDEF_MAX_CHARS cap — all six sent at once, so they run side by side through the
    real loop. The driver checks each answer and that every worker's sys.modules delta against its state at
    fork is empty; the control child proves the recording works.
    """
    tree = tmp_path / "tree"
    (tree / "big").mkdir(parents=True)
    (tree / "broken").mkdir()
    (tree / "sample.py").write_text(SAMPLE_PY)
    (tree / "big" / "big.py").write_text("\n\n".join(f"def f{i:04d}():\n    return {i}" for i in range(1000)) + "\n")
    (tree / "broken" / "mixed2.py").write_text("def fine():\n    return 1\n\n\nx = = 1\n")
    driver = tmp_path / "driver.py"
    driver.write_text(DRIVER)
    logdir = tmp_path / "deltas"
    logdir.mkdir()
    env = {key: value for key, value in os.environ.items() if not key.startswith("READDEF_")}
    env["PYTHONWARNINGS"] = "always::DeprecationWarning"
    run = subprocess.run(
        [sys.executable, str(driver), str(ROOT / "src"), str(tree), str(logdir)],
        check=False,
        cwd=tree,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    assert "DeprecationWarning" not in run.stderr, run.stderr
    report = json.loads(run.stdout)
    assert report["problems"] == [], json.dumps(report, indent=1)


@needs_proc
def test_the_server_forks_from_one_thread_without_a_warning(command, tree, tmp_path):
    """The server forks only from its single main thread: no fork DeprecationWarning, one thread in /proc.

    Python 3.12+ warns when os.fork() runs in a multi-threaded process, because a thread holding the import or
    stdout lock at the fork can hang the child. The server starts no thread, so while a worker runs /proc must
    show exactly one thread and stderr must stay free of the warning.
    """
    stub, hold, _pidfile = make_slow_tool(tmp_path, "stub")
    hold.touch()
    env = with_tool(stub, PYTHONWARNINGS="always::DeprecationWarning")
    client = Client(command, tree, env=env)
    samples = []
    try:
        client.send({"names": ["f0500"], "paths": ["big"]})  # a folder search: the stub rg sleeps in the worker
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            with open(f"/proc/{client.proc.pid}/status") as f:
                samples.extend(int(line.split()[1]) for line in f if line.startswith("Threads:"))
            time.sleep(0.05)
        hold.unlink()
        text, failed = client.read_reply()
        assert not failed and "def f0500():" in text
    finally:
        hold.unlink(missing_ok=True)
        client.close()
    assert samples and set(samples) == {1}, samples
    assert client.proc.stderr is not None
    err = client.proc.stderr.read()
    assert "DeprecationWarning" not in err, err


def test_a_fast_call_answers_first_while_a_slow_call_runs(command, tree, tmp_path):
    """A slow call never delays a fast one: the fast call's reply arrives first, in both modes."""
    for label, extra in (("subprocess", SUBPROCESS), ("fork", {})):
        stub, hold, _pidfile = make_slow_tool(tmp_path, "fast-" + label)
        hold.touch()
        env = {"PATH": str(stub) + os.pathsep + os.environ["PATH"], **extra}
        client = Client(command, tree, env=env)
        try:
            client.send({"names": ["f0500"], "paths": ["big"]})  # id 1: a folder search, the stub rg sleeps
            time.sleep(0.2)
            client.send({"names": ["greet"], "paths": ["sample.py"]})  # id 2: a named file, no rg
            first = client.read_message()
            second = client.read_message()
            assert first["id"] == 2, (label, first)  # the fast call answered first
            assert second["id"] == 1, (label, second)
            assert not first["result"]["isError"] and "def greet(name):" in first["result"]["content"][0]["text"]
            assert not second["result"]["isError"] and "def f0500():" in second["result"]["content"][0]["text"]
        finally:
            hold.unlink(missing_ok=True)
            client.close()


def test_concurrent_replies_are_whole_and_carry_their_ids(command, tree):
    """Replies written while calls run side by side are whole lines, each with its own request id."""
    for label, extra in (("subprocess", SUBPROCESS), ("fork", {})):
        client = Client(command, tree, env=extra)
        try:
            calls = [
                ({"names": ["greet"], "paths": ["sample.py"]}, "def greet(name):"),
                ({"names": ["Greeter"], "paths": ["sample.py"]}, "class Greeter:"),
                ({"names": ["CONSTANT"], "paths": ["sample.py"]}, "CONSTANT = 42"),
                ({"locations": ["sample.py:6"]}, "def greet(name):"),
            ]
            for arguments, _expect in calls:
                client.send(arguments)
            messages = [client.read_message() for _ in calls]
            assert sorted(m["id"] for m in messages) == [1, 2, 3, 4], label
            by_id = {m["id"]: m for m in messages}
            for i, (_arguments, expect) in enumerate(calls, start=1):
                result = by_id[i]["result"]
                assert not result["isError"], (label, i)
                assert expect in result["content"][0]["text"], (label, i)
        finally:
            client.close()


def test_one_calls_timeout_does_not_affect_another(command, tree, tmp_path):
    """One call's timeout fails only that call; the call running beside it answers normally, in both modes."""
    for label, extra in (("subprocess", SUBPROCESS), ("fork", {})):
        stub, hold, _pidfile = make_slow_tool(tmp_path, "tmo-" + label)
        hold.touch()
        env = {"PATH": str(stub) + os.pathsep + os.environ["PATH"], "READDEF_TIMEOUT_S": "1", **extra}
        client = Client(command, tree, env=env)
        try:
            client.send({"names": ["f0500"], "paths": ["big"]})  # id 1: the stub rg sleeps past the 1 s limit
            time.sleep(0.2)
            client.send({"names": ["greet"], "paths": ["sample.py"]})  # id 2: fast, running beside it
            first = client.read_message()
            second = client.read_message()
            assert first["id"] == 2 and not first["result"]["isError"], (label, first)
            assert "def greet(name):" in first["result"]["content"][0]["text"]
            assert second["id"] == 1 and second["result"]["isError"], (label, second)
            assert "longer than 1 s" in second["result"]["content"][0]["text"]
            hold.unlink()
            text, failed = client.call({"names": ["greet"], "paths": ["sample.py"]})
            assert not failed and "def greet(name):" in text  # the server still serves
        finally:
            hold.unlink(missing_ok=True)
            client.close()


@needs_proc
def test_one_calls_crash_does_not_affect_another(command, tree, tmp_path):
    """One call's crash fails only that call; the call running beside it still answers, in both modes."""
    for label, extra in (("subprocess", SUBPROCESS), ("fork", {})):
        stub, hold, _pidfile = make_slow_tool(tmp_path, "crash-" + label)
        hold.touch()
        env = {"PATH": str(stub) + os.pathsep + os.environ["PATH"], **extra}
        client = Client(command, tree, env=env)
        try:
            client.send({"names": ["f0100"], "paths": ["big"]})  # id 1: slow, the stub rg sleeps
            client.send({"names": ["f0500"], "paths": ["big"]})  # id 2: slow too, side by side
            children = _wait_children(client.proc.pid, 2)
            assert len(children) == 2, (label, children)
            try:
                os.killpg(children[0], signal.SIGKILL)  # one call's whole process group dies
            except ProcessLookupError:  # it had not made its own group yet
                os.kill(children[0], signal.SIGKILL)
            hold.unlink()  # the survivor's rg proceeds
            messages = [client.read_message(), client.read_message()]
            assert sorted(m["id"] for m in messages) == [1, 2], (label, messages)
            errors = [m for m in messages if m["result"]["isError"]]
            oks = [m for m in messages if not m["result"]["isError"]]
            assert len(errors) == 1 and len(oks) == 1, (label, messages)
            assert "exited with code -9" in errors[0]["result"]["content"][0]["text"]
            assert "def f" in oks[0]["result"]["content"][0]["text"]
        finally:
            hold.unlink(missing_ok=True)
            client.close()


@needs_proc
def test_a_call_has_its_own_session(command, tree, tmp_path):
    """A call's process leads its own session, so that nothing it starts can prompt on the server's terminal."""
    for label, extra in (("subprocess", SUBPROCESS), ("fork", {})):
        stub, hold, pidfile = make_slow_tool(tmp_path, "session-" + label)
        hold.touch()
        client = Client(command, tree, env={"PATH": str(stub) + os.pathsep + os.environ["PATH"], **extra})
        try:
            client.send({"names": ["f0100"], "paths": ["big"]})
            deadline = time.monotonic() + 10
            while not (pidfile.exists() and pidfile.read_text().strip()) and time.monotonic() < deadline:
                time.sleep(0.01)  # until the call's rg runs
            (child,) = _wait_children(client.proc.pid, 1)
            assert os.getsid(int(pidfile.read_text())) == child, label
            hold.unlink()
            assert not client.read_message()["result"]["isError"], label
        finally:
            hold.unlink(missing_ok=True)
            client.close()


@needs_proc
def test_a_cancelled_call_gets_no_reply_and_leaves_no_orphans(command, tree, tmp_path):
    """A cancel notification kills that call's processes, gets no reply, and leaves nothing running."""
    for label, extra in (("subprocess", SUBPROCESS), ("fork", {})):
        stub, hold, pidfile = make_slow_tool(tmp_path, "cancel-" + label)
        hold.touch()
        env = {"PATH": str(stub) + os.pathsep + os.environ["PATH"], **extra}
        client = Client(command, tree, env=env)
        try:
            client.send({"names": ["f0500"], "paths": ["big"]})  # id 1: slow
            children = _wait_children(client.proc.pid, 1)
            assert children, label
            client.send_message({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}})
            client.send({"names": ["greet"], "paths": ["sample.py"]})  # id 2: fast, after the cancel
            hold.unlink()
            first = client.read_message()
            assert first["id"] == 2, (label, first)  # no reply for the cancelled call
            assert not first["result"]["isError"]
            text, failed = client.call({"names": ["greet"], "paths": ["sample.py"]})
            assert not failed and "def greet(name):" in text  # still serves; a late id-1 reply would surface here
            pids = list(children)
            if pidfile.exists():
                pids.append(int(pidfile.read_text()))
            assert _all_dead(pids), (label, pids)  # the cancelled call left nothing running
            assert _wait_no_children(client.proc.pid), label
        finally:
            hold.unlink(missing_ok=True)
            client.close()


@needs_proc
def test_closing_stdin_or_a_signal_leaves_no_orphans(command, tree, tmp_path):
    """End of stdin lets the calls in flight finish; a signal kills them: neither leaves anything running."""
    for label, extra in (("subprocess", SUBPROCESS), ("fork", {})):
        for how in ("eof", "sigterm"):
            stub, hold, pidfile = make_slow_tool(tmp_path, f"bye-{label}-{how}")
            hold.touch()
            env = {"PATH": str(stub) + os.pathsep + os.environ["PATH"], **extra}
            client = Client(command, tree, env=env)
            try:
                client.send({"names": ["f0500"], "paths": ["big"]})  # id 1: slow, in flight
                children = _wait_children(client.proc.pid, 1)
                assert children, (label, how)
                deadline = time.monotonic() + 2
                while not pidfile.exists() and time.monotonic() < deadline:
                    time.sleep(0.01)
                assert pidfile.exists(), (label, how)  # the call's rg really started
                grandchildren = [int(pidfile.read_text())]
                if how == "eof":
                    client.close_stdin()  # the call in flight finishes and answers, then the server exits
                    hold.unlink()
                    message = client.read_message()
                    assert message["id"] == 1 and not message["result"]["isError"], (label, how, message)
                else:
                    client.proc.send_signal(signal.SIGTERM)  # the call in flight is killed at once
                client.proc.wait(timeout=10)
                assert _all_dead(children + grandchildren), (label, how)
                assert _wait_no_children(client.proc.pid), (label, how)
                if how == "eof":
                    assert client.proc.returncode == 0, (label, how, client.proc.returncode)
                else:
                    assert client.proc.returncode == -signal.SIGTERM, (label, how, client.proc.returncode)
            finally:
                hold.unlink(missing_ok=True)
                if client.proc.poll() is None:
                    client.proc.kill()
                client.close()


MODES = [pytest.param(SUBPROCESS, id="subprocess"), pytest.param({}, id="fork")]
SLOW = {"names": ["f0500"], "paths": ["big"]}  # a folder search: it runs rg
FAST = {"names": ["greet"], "paths": ["sample.py"]}  # a named file: no rg


def stubbed(stub, mode, **extra):
    """The server environment: the stub folder first on PATH, the mode, and `extra`."""
    return {"PATH": str(stub) + os.pathsep + os.environ["PATH"], **mode, **extra}


def request(ident, arguments):
    message = {"jsonrpc": "2.0", "id": ident, "method": "tools/call"}
    message["params"] = {"name": "read", "arguments": arguments}
    return message


def _wait_file(path, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists() and path.read_text().strip():
            return True
        time.sleep(0.01)
    return False


def discard(client):
    """End a server that a failed test may have left stuck."""
    if client.proc.poll() is None:
        client.proc.kill()
    with contextlib.suppress(BrokenPipeError, OSError):
        client.close_stdin()
    client.proc.wait(timeout=10)


@needs_proc
@pytest.mark.skipif(not os.path.exists("/dev/full"), reason="needs /dev/full")
@pytest.mark.parametrize("mode", MODES)
def test_a_stdout_that_cannot_be_written_leaves_no_orphans(command, tree, tmp_path, mode):
    stub, hold, pidfile = make_slow_tool(tmp_path, "stub", seconds=30)
    hold.touch()
    environment = {key: value for key, value in os.environ.items() if not key.startswith("READDEF_")}
    with open("/dev/full", "w") as full:
        server = subprocess.Popen(
            [str(command)],
            stdin=subprocess.PIPE,
            stdout=full,
            stderr=subprocess.DEVNULL,
            text=True,
            cwd=tree,
            env={**environment, **stubbed(stub, mode)},
        )
    assert server.stdin is not None
    try:
        server.stdin.write(json.dumps(request(1, SLOW)) + "\n")
        server.stdin.flush()
        assert _wait_file(pidfile)
        server.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}) + "\n")  # its reply fails
        server.stdin.flush()
        server.wait(timeout=10)
        assert _all_dead([int(pidfile.read_text())], timeout=2)
    finally:
        hold.unlink(missing_ok=True)
        server.kill()
        with contextlib.suppress(BrokenPipeError, OSError):
            server.stdin.close()
        server.wait(timeout=10)


@needs_proc
@pytest.mark.parametrize("mode", MODES)
def test_a_killed_call_process_takes_its_children_with_it(command, tree, tmp_path, mode):
    stub, hold, pidfile = make_slow_tool(tmp_path, "stub", seconds=30)
    hold.touch()
    client = Client(command, tree, env=stubbed(stub, mode))
    try:
        client.send(SLOW)
        assert _wait_file(pidfile)
        child = _wait_child(client.proc.pid)
        os.kill(child, signal.SIGKILL)  # the worker or readdef alone, not its group
        text, failed = client.read_reply()
        assert failed and "exited with code -9" in text
        assert _all_dead([int(pidfile.read_text())], timeout=2)
    finally:
        hold.unlink(missing_ok=True)
        discard(client)


@needs_proc
@pytest.mark.parametrize("mode", MODES)
def test_a_client_that_does_not_read_stalls_no_call(command, tree, tmp_path, mode):
    stub, hold, pidfile = make_slow_tool(tmp_path, "stub", seconds=30)
    hold.touch()
    (tree / "wide.py").write_text("def wide():\n" + "    x = '%s'\n" % ("y" * 100) * 4000)  # far over a pipe's buffer
    client = Client(command, tree, env=stubbed(stub, mode, READDEF_TIMEOUT_S="5", READDEF_MAX_CHARS="2000000"))
    try:
        client.send({"locations": ["wide.py"]})  # id 1: its reply fills the pipe, and nobody reads yet
        time.sleep(1)
        client.send(SLOW)  # id 2: starts, and times out, all the same
        assert _wait_file(pidfile), "the server did not start the second call"
        assert _all_dead([int(pidfile.read_text())], timeout=8), "the second call did not time out"
        replies = {m["id"]: m["result"] for m in (client.read_message(), client.read_message())}
        assert not replies[1]["isError"] and len(replies[1]["content"][0]["text"]) > 400_000
        assert replies[2]["isError"] and "longer than 5 s" in replies[2]["content"][0]["text"]
    finally:
        hold.unlink(missing_ok=True)
        discard(client)


@pytest.mark.parametrize("mode", MODES)
def test_stdin_and_stdout_on_one_socket(command, tree, mode):
    (tree / "wide.py").write_text("def wide():\n" + "    x = '%s'\n" % ("y" * 100) * 12000)
    environment = {key: value for key, value in os.environ.items() if not key.startswith("READDEF_")}
    ours, theirs = socket.socketpair()
    with ours, theirs:
        server = subprocess.Popen(
            [str(command)],
            stdin=theirs.fileno(),
            stdout=theirs.fileno(),
            stderr=subprocess.PIPE,
            cwd=tree,
            env={**environment, **mode, "READDEF_MAX_CHARS": "3000000"},
        )
        try:
            ours.settimeout(30)
            ours.sendall((json.dumps(request(1, {"locations": ["wide.py"]})) + "\n").encode())
            time.sleep(1)  # the reply is more than the socket holds: the server has to wait for this end
            data = bytearray()
            while not data.endswith(b"\n"):
                chunk = ours.recv(65536)
                if not chunk:
                    break
                data += chunk
            assert os.get_blocking(theirs.fileno()), "the server changed the flags of the shared socket"
            ours.shutdown(socket.SHUT_WR)
            _, err = server.communicate(timeout=10)
            assert (server.returncode, err) == (0, b"")
            assert len(json.loads(data)["result"]["content"][0]["text"]) > 1_000_000
        finally:
            server.kill()
            server.communicate(timeout=10)


@needs_proc
@pytest.mark.parametrize("mode", MODES)
def test_calls_that_share_an_id_each_get_a_reply(command, tree, tmp_path, mode):
    stub, hold, _pidfile = make_slow_tool(tmp_path, "stub", seconds=1)
    hold.touch()
    client = Client(command, tree, env=stubbed(stub, mode))
    try:
        client.send_message(request(1, SLOW))
        client.send_message(request(1, FAST))
        client.close_stdin()
        texts = [client.read_message(), client.read_message()]
        assert [m["id"] for m in texts] == [1, 1]
        assert "def greet(name):" in texts[0]["result"]["content"][0]["text"]
        assert "def f0500():" in texts[1]["result"]["content"][0]["text"]
        assert client.proc.wait(timeout=10) == 0
    finally:
        hold.unlink(missing_ok=True)
        discard(client)


@needs_proc
@pytest.mark.parametrize("mode", MODES)
def test_a_call_process_receives_a_signal_sent_to_it(command, tree, tmp_path, mode):
    stub, hold, pidfile = make_slow_tool(tmp_path, "stub", seconds=30)
    hold.touch()
    client = Client(command, tree, env=stubbed(stub, mode, READDEF_TIMEOUT_S="10"))
    try:
        client.send(SLOW)
        assert _wait_file(pidfile)
        os.kill(_wait_child(client.proc.pid), signal.SIGTERM)
        text, failed = client.read_reply()
        assert failed and "exited with code 143" in text, text  # readdef's own end on SIGTERM
        assert _all_dead([int(pidfile.read_text())], timeout=2)
    finally:
        hold.unlink(missing_ok=True)
        discard(client)


@needs_proc
@pytest.mark.parametrize("how", ["cancel", "timeout", "sigterm"])
@pytest.mark.parametrize("mode", MODES)
def test_an_ended_call_leaves_no_temporary_folder(command, tree, tmp_path, mode, how):
    # ast-grep runs while the folder exists. The one beside the command comes before any other on PATH.
    stub, hold, pidfile = make_slow_tool(tmp_path, "stub", tool="ast-grep", seconds=30)
    (command.parent / "ast-grep").symlink_to(stub / "ast-grep")
    hold.touch()
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    (tree / "sample.c").write_text("int run(void) {\n  return 0;\n}\n")  # a C file is read with a temporary folder
    extra = {"TMPDIR": str(temporary)}
    if how == "timeout":
        extra["READDEF_TIMEOUT_S"] = "2"
    client = Client(command, tree, env=stubbed(stub, mode, **extra))
    try:
        client.send({"names": ["run"], "paths": ["sample.c"]})
        assert _wait_file(pidfile)
        assert list(temporary.glob("readdef-*")), "the call has no temporary folder to leave behind"
        if how == "cancel":
            client.send_message({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}})
            hold.unlink()  # the next call does not wait; the cancelled ast-grep is already asleep
            client.send(FAST)
            assert client.read_message()["id"] == 2
        elif how == "timeout":
            assert "longer than 2 s" in client.read_reply()[0]
        else:
            client.proc.send_signal(signal.SIGTERM)
            assert client.proc.wait(timeout=10) == -signal.SIGTERM
        assert list(temporary.glob("readdef-*")) == []
        assert _all_dead([int(pidfile.read_text())], timeout=2)
    finally:
        hold.unlink(missing_ok=True)
        discard(client)


@needs_proc
@pytest.mark.skipif(sys.platform != "linux", reason="prlimit is Linux's")
@pytest.mark.parametrize("mode", MODES)
def test_a_call_that_cannot_open_its_pipes_keeps_no_file_open(command, tree, mode):
    import resource  # noqa: PLC0415 - not on Windows

    client = Client(command, tree, env=mode)
    try:
        # One call before the baseline, so that the backend's one-time setup is done: on Python 3.14, importing
        # ctypes (for the death signal — at the preload in the fork backend, at the first call in the subprocess
        # one) keeps the interpreter binary open, as readlink /proc/<pid>/fd/3 shows. No call's pipes stay open,
        # so the repeated failing calls below must leave the descriptor set exactly as the baseline has it.
        client.call(FAST)
        used = {int(fd) for fd in os.listdir(f"/proc/{client.proc.pid}/fd")}
        free = [fd for fd in range(64) if fd not in used]
        # Room for three more descriptors: the first of a call's two pipes, not the second.
        _soft, hard = resource.prlimit(client.proc.pid, resource.RLIMIT_NOFILE)
        resource.prlimit(client.proc.pid, resource.RLIMIT_NOFILE, (free[2] + 1, hard))
        for _ in range(3):
            text, failed = client.call(FAST)
            assert failed and "Too many open files" in text, text
        assert {int(fd) for fd in os.listdir(f"/proc/{client.proc.pid}/fd")} == used
    finally:
        discard(client)


@needs_proc
def test_a_value_that_no_program_can_take_is_refused_alike_and_keeps_no_file_open(command, tree):
    bad = [
        {"names": ["a\0b"], "paths": ["sample.py"]},
        {"names": ["a\udcff"], "paths": ["sample.py"]},
        {"names": ["greet"], "paths": ["a\0b"]},
        {"locations": ["a\ud800:1"]},
        {"pattern": "a\0b"},
    ]
    answers = []
    for mode in (SUBPROCESS, {}):
        client = Client(command, tree, env=mode)
        try:
            client.call(FAST)
            before = len(os.listdir(f"/proc/{client.proc.pid}/fd"))
            answers.append([client.call(arguments) for arguments in bad])
            assert len(os.listdir(f"/proc/{client.proc.pid}/fd")) == before, mode
        finally:
            discard(client)
    assert answers[0] == answers[1]
    assert all(failed and "NUL or a lone surrogate" in text for text, failed in answers[0]), answers[0]


@needs_proc
@pytest.mark.parametrize("mode", MODES)
def test_a_cancel_right_behind_its_call_ends_it(command, tree, tmp_path, mode):
    stub, hold, _pidfile = make_slow_tool(tmp_path, "stub", seconds=30)
    hold.touch()
    client = Client(command, tree, env=stubbed(stub, mode))
    cancel = {"jsonrpc": "2.0", "method": "notifications/cancelled"}
    try:
        for ident in range(20):  # one write per pair, so that the cancel meets a process that has only just started
            pair = [request(ident, SLOW), {**cancel, "params": {"requestId": ident}}]
            assert client.proc.stdin is not None
            client.proc.stdin.write("".join(json.dumps(message) + "\n" for message in pair))
            client.proc.stdin.flush()
        started = time.monotonic()
        client.send_message({"jsonrpc": "2.0", "id": "after", "method": "ping"})
        assert client.read_message()["id"] == "after"
        assert time.monotonic() - started < 5  # no cancel waited out the whole grace time
        assert _wait_no_children(client.proc.pid)
    finally:
        hold.unlink(missing_ok=True)
        discard(client)


@needs_proc
def test_a_signal_while_a_call_is_being_ended_leaves_no_process(command, tree, tmp_path):
    # A READDEF_BIN program that ignores SIGTERM holds the server in the grace period before the kill. Its child does
    # not die with the server: only the kill of the whole group ends it.
    program, pidfile = tmp_path / "program", tmp_path / "program.pid"
    program.write_text(f"#!/bin/sh\ntrap '' TERM\nsleep 30 &\necho $! > {shlex.quote(str(pidfile))}\nwait\n")
    program.chmod(0o755)
    client = Client(command, tree, env={"READDEF_BIN": str(program)})
    try:
        client.send({"names": ["run"]})
        assert _wait_file(pidfile)
        client.send_message({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}})
        time.sleep(0.1)
        client.proc.send_signal(signal.SIGTERM)
        client.proc.wait(timeout=10)
        assert _all_dead([int(pidfile.read_text())])
    finally:
        discard(client)
        if pidfile.exists() and pidfile.read_text().strip():
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(pidfile.read_text()), signal.SIGKILL)


@needs_proc
@pytest.mark.parametrize("value", [None, "1", "", "0"])
def test_only_zero_turns_stay_alive_off(command, tree, tmp_path, value):
    stub, hold, pidfile = make_slow_tool(tmp_path, "stub", seconds=30)
    hold.touch()
    env = {"PATH": str(stub) + os.pathsep + os.environ["PATH"]}
    if value is not None:
        env["READDEF_STAY_ALIVE"] = value
    client = Client(command, tree, env=env)
    try:
        client.send(SLOW)
        assert _wait_file(pidfile, timeout=30)  # the call's rg runs, so its process is past any exec
        child = _wait_child(client.proc.pid)
        assert child is not None
        assert (_script_of(child) == _script_of(client.proc.pid)) == (value != "0")
    finally:
        hold.unlink(missing_ok=True)
        discard(client)


@pytest.mark.parametrize("mode", MODES)
def test_an_upgrade_on_disk_takes_effect_in_a_running_server(tmp_path, tree, mode):
    source = tmp_path / "src"
    shutil.copytree(ROOT / "src", source, ignore=shutil.ignore_patterns("__pycache__"))
    client = Client(install(tmp_path / "bin", source) / "readdef-mcp", tree, env=mode)
    try:
        assert "def greet(name):" in client.call(FAST)[0]
        core = source / "readdef_core.py"
        upgraded = tmp_path / "upgraded.py"
        upgraded.write_text(core.read_text(encoding="utf-8") + '\ndef cli():\n    print("upgraded")\n    sys.exit()\n')
        os.replace(upgraded, core)  # as an installer does: a new file in its place
        assert [client.call(FAST) for _ in range(2)] == [("upgraded\n", False)] * 2
    finally:
        client.close()


def test_a_core_that_cannot_be_imported_leaves_the_subprocess_backend(tmp_path, tree):
    source = tmp_path / "src"
    shutil.copytree(ROOT / "src", source, ignore=shutil.ignore_patterns("__pycache__"))
    (source / "readdef_core.py").write_text("raise ImportError('broken')\n")
    client = Client(install(tmp_path / "bin", source) / "readdef-mcp", tree)
    try:
        text, failed = client.call({"names": ["greet"]})
        assert failed and "ImportError: broken" in text  # of the command, which the server started
    finally:
        client.close()
    assert client.proc.stderr is not None
    assert "cannot stay alive (broken); running readdef per call" in client.proc.stderr.read()
