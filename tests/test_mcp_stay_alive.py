"""readdef-mcp's forked worker per call, the default, with the calls side by side, and its other way of running a call,
a Python per call.
"""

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

import pytest
from helpers import ROOT, Client, install, needs_scripts

pytestmark = [
    pytest.mark.process,
    needs_scripts,
    pytest.mark.skipif(not hasattr(os, "fork"), reason="the stay-alive backend needs os.fork"),
]

PER_CALL = {"READDEF_STAY_ALIVE": "0"}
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
    {"locations": ["sample.py:6-8"]},  # a range that is one definition
    {"names": ["greet"], "paths": ["sample.py"]},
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


def test_the_same_sequence_with_and_without_fork(command, tree):
    plain, err_plain = run_session(command, tree, PER_CALL)
    alive, err_alive = run_session(command, tree, None)
    # No fallback warning on stderr: the stay-alive session really forked its workers.
    assert err_plain == err_alive == ""
    assert alive == plain
    # The sequence means what it says, in the stay-alive session too:
    assert not alive[0][1] and "def greet(name):" in alive[0][0]
    assert not alive[2][1] and "not found" in alive[2][0]
    assert alive[5][1] and alive[6][1]  # both bad uses are tool errors
    assert "over 24000 characters" in alive[9][0]
    assert "def greet(name):" in alive[10][0]
    assert alive[11] == alive[9]  # the over-cap call left nothing behind either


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
    """How `child` was started: "fork" or "exec".

    A forked worker never execs, so its cmdline stays the server's own. A child of Popen shows the server's
    cmdline only in the fork-to-exec window and then its own, so a single snapshot cannot tell the two apart;
    watching for the exec can.
    """
    own = _script_of(server.proc.pid)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        script = _script_of(child)
        if not script:
            return "gone"
        if own and script != own:
            return "exec"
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
    """A slow call never delays a fast one: the fast call's reply arrives first."""
    stub, hold, _pidfile = make_slow_tool(tmp_path, "fast")
    hold.touch()
    env = {"PATH": str(stub) + os.pathsep + os.environ["PATH"]}
    client = Client(command, tree, env=env)
    try:
        client.send({"names": ["f0500"], "paths": ["big"]})  # id 1: a folder search, the stub rg sleeps
        time.sleep(0.2)
        client.send({"names": ["greet"], "paths": ["sample.py"]})  # id 2: a named file, no rg
        first = client.read_message()
        second = client.read_message()
        assert first["id"] == 2, first  # the fast call answered first
        assert second["id"] == 1, second
        assert not first["result"]["isError"] and "def greet(name):" in first["result"]["content"][0]["text"]
        assert not second["result"]["isError"] and "def f0500():" in second["result"]["content"][0]["text"]
    finally:
        hold.unlink(missing_ok=True)
        client.close()


def test_concurrent_replies_are_whole_and_carry_their_ids(command, tree):
    """Replies to calls sent at once are whole lines, each with its own request id."""
    for label, extra in (("per-call", PER_CALL), ("fork", {})):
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
    """One call's timeout fails only that call; the call sent behind it answers normally, in both modes."""
    for label, extra in (("per-call", PER_CALL), ("fork", {})):
        stub, hold, _pidfile = make_slow_tool(tmp_path, "tmo-" + label)
        hold.touch()
        env = {"PATH": str(stub) + os.pathsep + os.environ["PATH"], "READDEF_TIMEOUT_S": "1", **extra}
        client = Client(command, tree, env=env)
        try:
            client.send({"names": ["f0500"], "paths": ["big"]})  # id 1: the stub rg sleeps past the 1 s limit
            time.sleep(0.2)
            client.send({"names": ["greet"], "paths": ["sample.py"]})  # id 2: fast
            results = {m["id"]: m["result"] for m in (client.read_message(), client.read_message())}
            assert not results[2]["isError"] and "def greet(name):" in results[2]["content"][0]["text"], label
            assert results[1]["isError"] and "longer than 1 s" in results[1]["content"][0]["text"], label
            hold.unlink()
            text, failed = client.call({"names": ["greet"], "paths": ["sample.py"]})
            assert not failed and "def greet(name):" in text  # the server still serves
        finally:
            hold.unlink(missing_ok=True)
            client.close()


@needs_proc
def test_one_calls_crash_does_not_affect_another(command, tree, tmp_path):
    """One call's crash fails only that call; the other call, beside it, still answers, in both modes."""
    for label, extra in (("per-call", PER_CALL), ("fork", {})):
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
    for label, extra in (("per-call", PER_CALL), ("fork", {})):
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
    stub, hold, pidfile = make_slow_tool(tmp_path, "cancel")
    hold.touch()
    env = {"PATH": str(stub) + os.pathsep + os.environ["PATH"]}
    client = Client(command, tree, env=env)
    try:
        client.send({"names": ["f0500"], "paths": ["big"]})  # id 1: slow
        children = _wait_children(client.proc.pid, 1)
        assert children
        client.send_message({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}})
        client.send({"names": ["greet"], "paths": ["sample.py"]})  # id 2: fast, after the cancel
        hold.unlink()
        first = client.read_message()
        assert first["id"] == 2, first  # no reply for the cancelled call
        assert not first["result"]["isError"]
        text, failed = client.call({"names": ["greet"], "paths": ["sample.py"]})
        assert not failed and "def greet(name):" in text  # still serves; a late id-1 reply would surface here
        pids = list(children)
        if pidfile.exists():
            pids.append(int(pidfile.read_text()))
        assert _all_dead(pids), pids  # the cancelled call left nothing running
        assert _wait_no_children(client.proc.pid)
    finally:
        hold.unlink(missing_ok=True)
        client.close()


@needs_proc
def test_closing_stdin_or_a_signal_leaves_no_orphans(command, tree, tmp_path):
    """End of stdin lets the calls in flight finish; a signal kills them: neither leaves anything running."""
    for label, extra in (("per-call", PER_CALL), ("fork", {})):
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


MODES = [pytest.param(PER_CALL, id="per-call"), pytest.param({}, id="fork")]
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
        fast, slow = texts  # the fast one first: the calls run side by side
        assert "def greet(name):" in fast["result"]["content"][0]["text"]
        assert "def f0500():" in slow["result"]["content"][0]["text"]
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
        # ctypes, which the preload for forked workers does for the death signal, keeps the interpreter binary open,
        # as readlink /proc/<pid>/fd/3 shows. No call's pipes stay open, so the repeated failing calls below must
        # leave the descriptor set exactly as the baseline has it.
        client.call(FAST)
        used = {int(fd) for fd in os.listdir(f"/proc/{client.proc.pid}/fd")}
        free = [fd for fd in range(64) if fd not in used]
        # Room for three more descriptors: the first of a call's pipes, not the second.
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
    for mode in (PER_CALL, {}):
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
@pytest.mark.parametrize("mode", MODES)
def test_a_signal_while_a_call_is_being_ended_leaves_no_process(command, tree, tmp_path, mode):
    # A stopped worker takes no SIGTERM, which holds the server in the grace period before the kill. The sleep of the
    # call's rg ignores SIGTERM and does not die with the server: only the kill of the whole group ends it.
    stub, pidfile = tmp_path / "stub", tmp_path / "sleep.pid"
    stub.mkdir()
    (stub / "rg").write_text(f"#!/bin/sh\ntrap '' TERM\nsleep 30 &\necho $! > {shlex.quote(str(pidfile))}\nwait\n")
    (stub / "rg").chmod(0o755)
    client = Client(command, tree, env=stubbed(stub, mode))
    try:
        client.send(SLOW)
        assert _wait_file(pidfile)
        os.kill(_wait_child(client.proc.pid), signal.SIGSTOP)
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
@pytest.mark.parametrize("how", ["cancel", "timeout"])
@pytest.mark.parametrize("mode", MODES)
def test_an_ended_call_kills_what_ignores_sigterm(command, tree, tmp_path, mode, how):
    stub, pidfile = tmp_path / "stub", tmp_path / "sleep.pid"
    stub.mkdir()
    # An rg that ignores SIGTERM, as does its sleep.
    script = "#!/bin/sh\ntrap '' TERM\nsleep 30 &\necho $! > %s\nwait\n" % shlex.quote(str(pidfile))
    (stub / "rg").write_text(script)
    (stub / "rg").chmod(0o755)
    extra = {"READDEF_TIMEOUT_S": "2"} if how == "timeout" else {}
    client = Client(command, tree, env=stubbed(stub, mode, **extra))
    try:
        client.send(SLOW)
        assert _wait_file(pidfile)
        if how == "cancel":
            client.send_message({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}})
        else:
            assert "longer than 2 s" in client.read_reply()[0]
        assert _all_dead([int(pidfile.read_text())])
    finally:
        discard(client)
        if pidfile.exists() and pidfile.read_text().strip():
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(pidfile.read_text()), signal.SIGKILL)


# The server in argv[1] with every signal to another process refused, as a security module can.
REFUSING = """
import os, sys
sys.path.insert(0, sys.argv.pop(1))
import readdef_start

kill = os.kill


def refuse(pid, signum):
    if pid != os.getpid():
        raise PermissionError(1, "Operation not permitted")
    kill(pid, signum)


os.kill = os.killpg = refuse
sys.exit(readdef_start.mcp())
"""


@needs_proc
def test_a_refused_kill_holds_up_no_request_and_leaves_no_zombie(tree, tmp_path):
    stub, hold, pidfile = make_slow_tool(tmp_path, "stub", seconds=8)
    hold.touch()
    env = stubbed(stub, {}, READDEF_TIMEOUT_S="1")
    client = Client([sys.executable, "-c", REFUSING, str(ROOT / "src")], tree, env=env)
    try:
        started = time.monotonic()
        client.send(SLOW)
        assert _wait_file(pidfile)
        assert "longer than 1 s" in client.read_reply()[0]
        assert client.request("ping")["result"] == {}
        assert time.monotonic() - started < 5  # the limit and two grace times, not the 8 s of the call
        assert _wait_child(client.proc.pid) is not None  # the worker runs on
        hold.unlink()  # its later runs of rg do not sleep
        assert _wait_no_children(client.proc.pid, timeout=20)  # and is reaped once it ends
    finally:
        hold.unlink(missing_ok=True)
        discard(client)


@needs_proc
@pytest.mark.parametrize("how", ["lines", "batch"])
@pytest.mark.parametrize("mode", MODES)
def test_cancels_that_arrive_together_share_one_wait(tree, tmp_path, mode, how):
    stub, pids = tmp_path / "stub", tmp_path / "pids"
    stub.mkdir()
    (stub / "rg").write_text(f"#!/bin/sh\necho $$ >> {shlex.quote(str(pids))}\nexec sleep 8\n")
    (stub / "rg").chmod(0o755)
    client = Client([sys.executable, "-c", REFUSING, str(ROOT / "src")], tree, env=stubbed(stub, mode))
    try:
        assert client.proc.stdin
        for ident in (101, 102, 103):
            params = {"name": "read", "arguments": SLOW}
            client.send_message({"jsonrpc": "2.0", "id": ident, "method": "tools/call", "params": params})
        deadline = time.monotonic() + 20
        while not pids.exists() or len(pids.read_text().split()) < 3:
            assert time.monotonic() < deadline, "the three calls did not start"
            time.sleep(0.02)
        cancels = [
            {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": ident}}
            for ident in (101, 102, 103)
        ]
        text = json.dumps(cancels) + "\n" if how == "batch" else "".join(json.dumps(c) + "\n" for c in cancels)
        started = time.monotonic()
        client.proc.stdin.write(text)  # one write: the server reads them together
        assert client.request("ping")["result"] == {}
        assert time.monotonic() - started < 2.2  # two grace times once, not once for each of the three
    finally:
        discard(client)
        for pid in pids.read_text().split() if pids.exists() else []:
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(pid), signal.SIGKILL)


@pytest.mark.skipif(not hasattr(os, "waitid"), reason="needs os.waitid")
@pytest.mark.parametrize(("command_line", "late"), [(["echo", "done"], False), (["yes"], True)])
def test_a_call_past_its_limit_is_read_to_its_end_before_it_counts_as_late(monkeypatch, command_line, late):
    # As after a wait in end(): the limit has passed, and what the call wrote still sits in its pipes. One that keeps
    # writing is late all the same.
    monkeypatch.syspath_prepend(str(ROOT / "src"))
    import readdef_mcp  # noqa: PLC0415 - here: from the folder added above

    loop = readdef_mcp._Loop(None)  # ty: ignore[invalid-argument-type]  # no call is started, no core is used
    call = readdef_mcp._Call(1, {}, 0)
    with subprocess.Popen(command_line, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        assert proc.stdout and proc.stderr
        call.pid = proc.pid
        loop.calls.append(call)
        loop.watch(call, os.dup(proc.stdout.fileno()), "out")
        loop.watch(call, os.dup(proc.stderr.fileno()), "err")
        if not late:
            os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOWAIT)  # ended, and left for the loop to reap
        try:
            loop.expire()
        finally:
            loop.drop(call)
            loop.selector.close()
            proc.kill()
    reply = json.loads(loop.unsent)["result"]
    assert reply["isError"] == late
    assert ("longer than" if late else "done") in reply["content"][0]["text"]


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
def test_an_upgrade_on_disk_asks_to_restart_a_running_server(tmp_path, tree, mode):
    source = tmp_path / "src"
    shutil.copytree(ROOT / "src", source, ignore=shutil.ignore_patterns("__pycache__"))
    client = Client(install(tmp_path / "bin", source) / "readdef-mcp", tree, env=mode)
    try:
        assert "def greet(name):" in client.call(FAST)[0]
        core = source / "readdef_core.py"
        upgraded = tmp_path / "upgraded.py"
        upgraded.write_text(core.read_text(encoding="utf-8"), encoding="utf-8")
        os.replace(upgraded, core)  # as an installer does: a new file in its place
        said = "readdef: upgraded since this MCP server started: restart the readdef MCP server"
        assert [client.call(FAST) for _ in range(2)] == [(said, True)] * 2
        assert client.request("ping")["result"] == {}
    finally:
        client.close()


def test_a_core_that_cannot_be_imported_leaves_a_python_per_call(tmp_path, tree):
    source = tmp_path / "src"
    shutil.copytree(ROOT / "src", source, ignore=shutil.ignore_patterns("__pycache__"))
    (source / "readdef_core.py").write_text("raise ImportError('broken')\n")
    client = Client(install(tmp_path / "bin", source) / "readdef-mcp", tree)
    try:
        text, failed = client.call({"names": ["greet"]})
        assert failed and "ImportError: broken" in text  # of the Python that the server started for the call
    finally:
        client.close()
    assert client.proc.stderr is not None
    assert "cannot stay alive (broken); starting a Python per call" in client.proc.stderr.read()
