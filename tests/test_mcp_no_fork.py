"""readdef-mcp where it forks no worker, a Python per call, as on Windows: calls run side by side, a cancel or a
timeout ends all that a call does, and a client that does not read its replies holds up no request.

Only Python makes a call slow here, so that these run on Windows too.
"""

import contextlib
import os
import shutil
import subprocess
import sys
import time
from typing import cast

import pytest
from helpers import ROOT, SERVE, Client

pytestmark = pytest.mark.process

# Added to a copy of the core. A call for the name `slow` starts a process, as readdef starts rg and ast-grep, which
# shares its output pipes. Both add to a file of their own for as long as they run, until the file `release` is there
# and for 30 seconds at most.
SLOW_CORE = """
import os
import subprocess
import sys
import time


def _beat(beats, release):
    for _ in range(600):
        if os.path.exists(release):
            return
        with open(beats, "a") as f:
            f.write(".")
        time.sleep(0.05)


_answer = answer


def answer(request):
    if "slow" in request.argv:
        code = "import os, sys, time\\n" + inspect.getsource(_beat) + "_beat(*sys.argv[1:])"
        with subprocess.Popen([sys.executable, "-I", "-c", code, "beats-started", "release"]):
            _beat("beats-call", "release")
    return _answer(request)


import inspect
"""

SAMPLE = 'def greet(name):\n    return "héllo ✓"\n\n\ndef slow():\n    pass\n'
SLOW = {"names": ["slow"], "paths": ["sample.py"]}
FAST = {"names": ["greet"], "paths": ["sample.py"]}
CANCEL = {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}}


@pytest.fixture
def tree(tmp_path):
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "sample.py").write_text(SAMPLE, encoding="utf-8")
    # Far over what a pipe holds.
    (folder / "wide.py").write_text("def wide():\n" + "    x = '%s'\n" % ("y" * 100) * 4000)
    return folder


@pytest.fixture
def serve(tmp_path, tree):
    """A function that starts the server without fork, on a core whose calls for `slow` take long."""
    source = tmp_path / "src"
    shutil.copytree(ROOT / "src", source, ignore=shutil.ignore_patterns("__pycache__"))
    with open(source / "readdef_core.py", "a", encoding="utf-8") as f:
        f.write(SLOW_CORE)
    clients = []

    def start(**env):
        command = [sys.executable, "-c", SERVE, str(source)]
        clients.append(Client(command, tree, env={"READDEF_STAY_ALIVE": "0", **env}))
        return clients[-1]

    yield start
    (tree / "release").touch()
    for client in clients:
        client.proc.kill()
        with contextlib.suppress(OSError):
            client.close()


def running(tree):
    """The slow call and the process it started, once both have begun."""
    beats = [tree / "beats-call", tree / "beats-started"]
    deadline = time.monotonic() + 10
    while not all(path.exists() for path in beats):
        assert time.monotonic() < deadline, "the server did not start the call"
        time.sleep(0.02)
    return beats


def assert_stopped(beats):
    deadline = time.monotonic() + 5
    while True:
        sizes = [os.path.getsize(path) for path in beats]
        time.sleep(0.5)
        if sizes == [os.path.getsize(path) for path in beats]:
            return
        assert time.monotonic() < deadline, "the call or what it started still runs"


def test_a_call_does_not_wait_for_a_slow_one(serve, tree):
    client = serve()
    client.send(SLOW)
    running(tree)
    client.send(FAST)
    first = client.read_message()
    assert first["id"] == 2, first
    assert 'return "héllo ✓"' in first["result"]["content"][0]["text"]
    (tree / "release").touch()
    second = client.read_message()
    assert second["id"] == 1 and "def slow():" in second["result"]["content"][0]["text"], second


def test_a_cancel_stops_the_call_and_what_it_started(serve, tree):
    client = serve()
    client.send(SLOW)
    beats = running(tree)
    client.send_message(CANCEL)
    assert_stopped(beats)
    assert client.request("ping")["id"] == 2  # no reply for the cancelled call, before or after this one
    client.close_stdin()
    assert client.proc.stdout is not None
    assert client.proc.stdout.read() == ""
    assert client.proc.wait(timeout=10) == 0


def test_a_client_that_does_not_read_holds_up_no_request(serve, tree):
    client = serve(READDEF_MAX_CHARS="2000000")
    client.send({"locations": ["wide.py"]})  # id 1: its reply fills the pipe, and nobody reads yet
    time.sleep(2)
    client.send(SLOW)  # id 2: read and started all the same
    beats = running(tree)
    client.send_message({**CANCEL, "params": {"requestId": 2}})  # and so is its cancel
    assert_stopped(beats)
    reply = client.read_message()
    assert reply["id"] == 1 and len(reply["result"]["content"][0]["text"]) > 400_000


def test_a_client_that_closed_stdout_ends_the_server_quietly(tree):
    # The path of Windows, which this runs on every system: os.name is set after the imports.
    code = "import os, sys; sys.path.insert(0, sys.argv.pop(1)); import readdef_mcp; os.name = 'nt'; "
    code += "sys.exit(readdef_mcp.main())"
    pipe = subprocess.PIPE
    command = [sys.executable, "-c", code, str(ROOT / "src")]
    with subprocess.Popen(command, cwd=tree, stdin=pipe, stdout=pipe, stderr=pipe) as proc:
        assert proc.stdin and proc.stdout and proc.stderr
        proc.stdout.close()
        proc.stdin.write(b'{"jsonrpc": "2.0", "id": 1, "method": "ping"}\n')
        proc.stdin.close()
        assert (proc.wait(timeout=30), proc.stderr.read()) == (0, b"")


def test_a_kill_that_windows_refuses_does_not_end_the_server(tmp_path, monkeypatch):
    class Ending:
        """A process that taskkill ended and that still counts as running: kill() then raises on Windows."""

        pid = 1

        def poll(self):
            return None

        def kill(self):
            raise PermissionError(13, "Access is denied")

    monkeypatch.setenv("SYSTEMROOT", str(tmp_path))  # no taskkill there: none is run
    monkeypatch.syspath_prepend(str(ROOT / "src"))
    import readdef_mcp  # noqa: PLC0415 - here: from the folder added above

    assert readdef_mcp._kill_trees([cast(subprocess.Popen, Ending())]) == []


def test_ending_a_call_whose_process_outlives_the_kill_does_not_wait_for_it(monkeypatch):
    waits = []

    class Lasting:
        """A process that no kill ends."""

        pid = 1
        returncode = None

        def poll(self):
            return None

        def wait(self, timeout=None):
            assert timeout is not None, "a wait without a limit"
            waits.append(timeout)
            raise subprocess.TimeoutExpired("readdef", timeout)

    monkeypatch.syspath_prepend(str(ROOT / "src"))
    import readdef_mcp  # noqa: PLC0415 - here: from the folder added above

    # Nothing is signalled: the process is made up.
    monkeypatch.setattr(readdef_mcp, "_signal_group", lambda *args, **kwargs: None)
    monkeypatch.setattr(readdef_mcp, "_kill_trees", lambda procs: [])
    server = readdef_mcp._Spawning()
    call = readdef_mcp._Call(1, {}, 60)
    call.proc = cast(subprocess.Popen, Lasting())
    server.calls.append(call)
    server.end([call])
    assert server.calls == []
    assert waits and max(waits) <= readdef_mcp.GRACE_S


def test_hanging_taskkills_share_one_limit(monkeypatch):
    started, waits = [], []

    class Hanging:
        """A taskkill, or a call's process, that runs until it is killed."""

        pid = 1
        returncode = None

        def __init__(self, *args, **kwargs):
            self.killed = False
            started.append(self)

        def poll(self):
            return None

        def kill(self):
            self.killed = True

        def wait(self, timeout=None):
            assert timeout is not None, "a wait without a limit"
            if not self.killed:
                waits.append(timeout)
                time.sleep(timeout)
                raise subprocess.TimeoutExpired("taskkill", timeout)

    monkeypatch.syspath_prepend(str(ROOT / "src"))
    import readdef_mcp  # noqa: PLC0415 - here: from the folder added above

    server = readdef_mcp._Spawning()
    calls = [readdef_mcp._Call(ident, {}, 60) for ident in range(3)]
    for call in calls:
        call.proc = cast(subprocess.Popen, Hanging())
    server.calls.extend(calls)
    started.clear()
    monkeypatch.setattr(readdef_mcp, "TASKKILL_S", 0.2)
    monkeypatch.setattr(readdef_mcp.subprocess, "Popen", Hanging)
    monkeypatch.setattr(readdef_mcp.os, "name", "nt")
    try:
        server.end(calls)
    finally:
        monkeypatch.undo()  # before anything else reads os.name
    assert len(started) == 3 and all(killer.killed for killer in started)
    assert all(cast(Hanging, call.proc).killed for call in calls)
    assert sum(waits) < 0.4, waits  # 0.2 s for all, not for each


def test_a_leftover_readdef_bin_is_said_at_start(serve):
    client = serve(READDEF_BIN="/nonexistent/readdef")
    assert client.request("ping")["id"] == 1
    client.close_stdin()
    assert client.proc.stderr is not None
    assert client.proc.stderr.read() == "readdef-mcp: READDEF_BIN is not used\n"


def test_a_timeout_stops_the_call_and_what_it_started(serve, tree):
    client = serve(READDEF_TIMEOUT_S="3")
    client.send(SLOW)
    beats = running(tree)
    text, failed = client.read_reply()
    assert failed and "longer than 3 s" in text, text
    assert_stopped(beats)
