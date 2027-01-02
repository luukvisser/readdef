"""readdef: temporary folder, signals and the processes started."""

import contextlib
import os
import shlex
import shutil
import signal
import subprocess
import sys
import time

import pytest
from helpers import (
    CORE,
    CRASHED,
    DEFINES,
    DEFINITION,
    KILLED,
    LOST,
    NO_FOLDER,
    READDEF,
    Client,
    answer,
    block,
    crashing,
    install,
    needs_scripts,
    patched,
    readdef,
    stand_in,
    walking_rg,
    without_a_temporary_folder,
)

pytestmark = pytest.mark.process

needs_a_null_device = pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows has no empty configuration that ast-grep can read without a temporary folder",
)


@pytest.mark.parametrize(
    ("file", "source"),
    [("a.c", b""), ("a.cc", b"void plain() LOCKS_EXCLUDED(mu_) {} // \xe9\n")],
    ids=["empty", "not-utf-8"],
)
def test_a_c_file_with_nothing_to_read_again_is_reported_as_before(tmp_path, file, source):
    (tmp_path / file).write_bytes(source)
    done = readdef("plain", file, cwd=tmp_path)
    said = "readdef: not searched: a.cc (invalidUtf8)\nreaddef: not found: plain; the word is at a.cc:1\n"
    said += "a.cc:1:void plain() LOCKS_EXCLUDED(mu_) {} // \ufffd\n"
    said += "readdef: not UTF-8: a.cc, replaced characters in lines 1\n"
    expected = (0, said) if source else (1, "readdef: not found: plain\n")
    assert (done.returncode, done.stdout, done.stderr) == (*expected, "")


@pytest.mark.skipif(sys.platform == "win32", reason="needs a program that is a script")
def test_a_failing_second_search_keeps_the_first_and_shows_no_temporary_path(tmp_path, monkeypatch):
    real = shutil.which("ast-grep")
    stand_in(
        tmp_path,
        "import os, sys\nif sys.argv[-1].endswith('0.cc'):\n    sys.exit('cannot read ' + os.getcwd())\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (real, real),
    )
    (tmp_path / "tmp").mkdir()
    monkeypatch.setenv("TMPDIR", str(tmp_path / "tmp"))
    source = "int plain(void) { return 0; }\n"
    (tmp_path / "a.cc").write_text(source)
    done = readdef("plain", "a.cc", cwd=tmp_path, path=tmp_path)
    why = "a definition in C or C++ may be missing or cut short: ast-grep exited 1"
    message = "readdef: second search failed, %s\n" % why
    assert (done.returncode, done.stdout, done.stderr) == (0, message + block("a.cc", source, 1, 1), "")


@needs_a_null_device
def test_without_a_temporary_folder_another_language_is_searched_as_usual(tmp_path):
    (tmp_path / "a.py").write_bytes(DEFINITION)
    done = without_a_temporary_folder("plain", ".", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, block("a.py", DEFINITION.decode(), 1, 2), "")


@needs_a_null_device
def test_without_a_temporary_folder_c_is_searched_once_and_says_what_is_lost(tmp_path):
    source = "int plain(void) { return 0; }\n" + DEFINES
    (tmp_path / "a.c").write_text(source)
    done = without_a_temporary_folder("plain,A", "a.c", cwd=tmp_path)
    expected = block("a.c", source, 1, 1) + block("a.c", source, 2, 6)
    assert (done.returncode, done.stdout, done.stderr) == (0, NO_FOLDER + expected, "")


def running(pid):
    """Whether the process still runs; one that has ended but is not reaped does not."""
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rpartition(")")[2].split()[0] != "Z"
    except (FileNotFoundError, ProcessLookupError):  # the latter when it ends while its file is read
        return False


def wait_until(condition):
    deadline = time.monotonic() + 30
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.02)
    return condition()


@contextlib.contextmanager
def stuck(folder, dispositions, runner=("-I",)):
    """A readdef whose ast-grep does not end, with these signal dispositions; also its ast-grep's pid and TMPDIR."""
    started, temporary = folder / "started", folder / "tmp"
    temporary.mkdir()
    stand_in(
        folder,
        "import os, pathlib, time\npathlib.Path(%r).write_text(str(os.getpid()))\ntime.sleep(60)\n" % str(started),
    )
    (folder / "a.c").write_bytes(DEFINITION)  # a C file gets a temporary folder
    proc = subprocess.Popen(
        [sys.executable, *runner, str(READDEF), "plain", "a.c"],
        cwd=folder,
        env={**os.environ, "PATH": str(folder), "TMPDIR": str(temporary)},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        # Not what pytest itself inherited: a shell ignores SIGINT for a background job, nohup SIGHUP.
        preexec_fn=lambda: [signal.signal(number, how) for number, how in dispositions.items()],  # noqa: PLW1509 - one thread
    )
    pid = 0
    try:
        assert wait_until(lambda: started.exists() and started.read_text())
        pid = int(started.read_text())
        assert running(pid) and list(temporary.iterdir())
        yield proc, pid, temporary
    finally:
        proc.kill()
        proc.wait()
        if pid and running(pid):
            os.kill(pid, signal.SIGKILL)


needs_proc = pytest.mark.skipif(sys.platform != "linux", reason="needs Linux's parent death signal and /proc")


# Of those that end a process by default and can be caught, the ones that are sent to stop it.
ENDING = "HUP INT QUIT TERM ABRT ALRM USR1 USR2 XCPU VTALRM PROF IO PWR RTMIN RTMAX".split()  # noqa: SIM905


@needs_proc
@pytest.mark.parametrize("name", [*("SIG" + name for name in ENDING), "SIGKILL"])
def test_a_killed_readdef_leaves_no_ast_grep_and_after_a_catchable_signal_no_temporary_folder(tmp_path, name):
    sent = getattr(signal, name)
    with stuck(tmp_path, {} if name == "SIGKILL" else {sent: signal.SIG_DFL}) as (proc, pid, temporary):
        proc.send_signal(sent)
        proc.wait(timeout=30)
        assert wait_until(lambda: not running(pid))
        if name != "SIGKILL":
            assert (proc.returncode, list(temporary.iterdir())) == (128 + sent, [])


@needs_proc
def test_a_signal_that_was_inherited_as_ignored_stays_ignored(tmp_path):
    dispositions = {signal.SIGHUP: signal.SIG_IGN, signal.SIGTERM: signal.SIG_DFL}
    with stuck(tmp_path, dispositions) as (proc, _, temporary):
        proc.send_signal(signal.SIGHUP)
        with pytest.raises(subprocess.TimeoutExpired):
            proc.wait(timeout=1)
        proc.terminate()
        assert (proc.wait(timeout=30), list(temporary.iterdir())) == (128 + signal.SIGTERM, [])


@needs_proc
@pytest.mark.parametrize("name", ["SIGPIPE", "SIGWINCH"])  # WINCH: a terminal that is resized
def test_a_signal_that_should_not_end_it_does_not(tmp_path, name):
    sent = getattr(signal, name)
    with stuck(tmp_path, {sent: signal.SIG_DFL, signal.SIGTERM: signal.SIG_DFL}) as (proc, _, temporary):
        proc.send_signal(sent)
        with pytest.raises(subprocess.TimeoutExpired):
            proc.wait(timeout=1)
        proc.terminate()
        assert (proc.wait(timeout=30), list(temporary.iterdir())) == (128 + signal.SIGTERM, [])


@pytest.mark.skipif(sys.platform == "win32", reason="no SIGPIPE")
@pytest.mark.parametrize("fails", ["first", "second"])
def test_with_the_reader_of_stderr_gone_a_failed_search_ends_it_and_leaves_no_folder(tmp_path, monkeypatch, fails):
    temporary = tmp_path / "tmp"
    temporary.mkdir()
    monkeypatch.setenv("TMPDIR", str(temporary))
    only, die = (r"a\.cc", "sys.exit(8)") if fails == "first" else (r"\d+\.cc", KILLED)
    bin_folder = crashing(tmp_path / "bin", tmp_path / "log", die, only)
    (tmp_path / "a.cc").write_text("void plain() LOCKS(mu) {\n  crash_marker();\n}\n")
    read, write = os.pipe()
    os.close(read)
    try:
        done = subprocess.run(
            [sys.executable, "-I", str(READDEF), "plain", "a.cc"],
            cwd=tmp_path,
            env={**os.environ, "PATH": str(bin_folder)},
            stdout=write,  # as `2>&1 | head` does
            stderr=write,
            check=False,
            timeout=60,
        )
    finally:
        os.close(write)
    assert (done.returncode, list(temporary.iterdir())) == (-signal.SIGPIPE, [])
    assert "a.cc" in (tmp_path / "log").read_text()  # the search ran


@needs_scripts
def test_only_the_user_can_open_the_temporary_folder(tmp_path, monkeypatch):
    real = shutil.which("ast-grep")
    stand_in(
        tmp_path,
        "import os, sys\nwith open(%r, 'w') as log:\n"
        "    log.write(oct(os.stat(os.path.dirname(sys.argv[sys.argv.index('--config') + 1])).st_mode & 0o777))\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (str(tmp_path / "mode"), real, real),
    )
    monkeypatch.setenv("PATH", str(tmp_path))
    (tmp_path / "a.cc").write_text("void plain() LOCKS(mu) {\n}\n")
    done = patched("import os; os.umask(0)", "plain", "a.cc", cwd=tmp_path)
    assert (done.returncode, done.stderr, (tmp_path / "mode").read_text()) == (0, "", "0o700")


@needs_proc
@pytest.mark.parametrize("name", ["SIGSEGV", "SIGBUS", "SIGFPE", "SIGILL", "SIGTRAP"])
def test_a_signal_that_stands_for_a_crash_gets_no_handler(tmp_path, name):
    sent = getattr(signal, name)
    with stuck(tmp_path, {sent: signal.SIG_DFL}) as (proc, _, _):
        proc.send_signal(sent)
        assert proc.wait(timeout=30) == -sent  # ended by the signal, not by an exit of readdef's own


@needs_proc
def test_a_signal_that_the_system_keeps_for_itself_is_left_alone(tmp_path):
    (tmp_path / "a.cc").write_text("void plain() {\n}\n")
    # glibc's own 32 and 33: Python lists them on systems with another C library, and cannot set a handler for them.
    listed = "import signal\nlisted = signal.valid_signals() | {32, 33}\nsignal.valid_signals = lambda: listed"
    done = patched(listed, "plain", "a.cc", cwd=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")


@needs_proc
def test_a_second_signal_does_not_cut_the_removal_of_the_temporary_folder_short(tmp_path):
    removing = tmp_path / "removing"
    slowly = (
        "import pathlib, runpy, shutil, sys, time\nremove = shutil.rmtree\n"
        "def rmtree(*args, **kwargs):\n    pathlib.Path(%r).touch()\n    time.sleep(1)\n"
        "    remove(*args, **kwargs)\n"
        "shutil.rmtree = rmtree\nrunpy.run_path(sys.argv.pop(1), run_name='__main__')\n" % str(removing)
    )
    dispositions = {signal.SIGHUP: signal.SIG_DFL, signal.SIGTERM: signal.SIG_DFL}
    with stuck(tmp_path, dispositions, ("-I", "-c", slowly)) as (proc, _, temporary):
        proc.terminate()
        assert wait_until(removing.exists)
        proc.send_signal(signal.SIGHUP)
        proc.terminate()
        assert (proc.wait(timeout=30), list(temporary.iterdir())) == (128 + signal.SIGTERM, [])


# A SIGTERM to itself right after the temporary folder is made, or after the first file of it is removed.
SIGNALLED = {
    "made": "real = os.mkdir\ndef mkdir(path, *args):\n    real(path, *args)\n"
    "    if os.path.basename(path).startswith('readdef-'):\n        os.kill(os.getpid(), signal.SIGTERM)\n"
    "os.mkdir = mkdir",
    # With dir_fd: rmtree's, not the one with which tempfile finds the temporary folder.
    "removed": "real = os.unlink\ndef unlink(path, **kwargs):\n    real(path, **kwargs)\n"
    "    if kwargs.get('dir_fd') is not None:\n        os.unlink = real\n        os.kill(os.getpid(), signal.SIGTERM)\n"
    "os.unlink = unlink",
}
# Another signal while the first one's handler has yet to ignore it.
SIGNALLED["stopping"] = SIGNALLED["made"] + (
    "\nset_one = signal.signal\ndef set_handler(number, how):\n    if how == signal.SIG_IGN:\n"
    "        signal.signal = set_one\n        os.kill(os.getpid(), signal.SIGHUP)\n"
    "    return set_one(number, how)\nsignal.signal = set_handler"
)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows ends a process that is sent SIGTERM")
@pytest.mark.parametrize("when", SIGNALLED)
def test_a_signal_while_the_temporary_folder_is_made_or_removed_leaves_nothing(tmp_path, monkeypatch, when):
    temporary = tmp_path / "tmp"
    temporary.mkdir()
    monkeypatch.setenv("TMPDIR", str(temporary))
    (tmp_path / "a.cc").write_text("void plain() LOCKS(mu) {\n}\n")
    # shutil first: it takes its way to remove a folder from the functions that os has when it is imported.
    done = patched("import os, shutil, signal\n" + SIGNALLED[when], "plain", "a.cc", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (128 + signal.SIGTERM, "", "")
    assert list(temporary.iterdir()) == []


@pytest.mark.skipif(sys.platform == "win32", reason="needs a line break in a file name")
@pytest.mark.parametrize("ast_grep_gets", ["files", "folder"])
def test_a_file_name_cannot_make_it_read_a_file_that_is_not_searched(tmp_path, monkeypatch, ast_grep_gets):
    if ast_grep_gets == "folder":
        (tmp_path / "stub").mkdir()
        monkeypatch.setenv("PATH", "%s%s%s" % (walking_rg(tmp_path / "stub"), os.pathsep, os.environ["PATH"]))
    (tmp_path / "outside.h").write_text("#define KEY hunter2\n")
    project = tmp_path / "project"  # the outside search does not reach above the working folder
    searched = project / "searched"
    searched.mkdir(parents=True)
    (searched / "link.h").symlink_to(tmp_path / "outside.h")
    os.mkfifo(searched / "pipe.h")  # opening it would not return
    (searched / "notes.txt").write_text("#define KEY hunter2\n")  # not C, though it is in the folder
    # Each name holds what reads as a further status line of ast-grep, about the path in it.
    for target in (tmp_path / "outside.h", searched / "link.h", searched / "pipe.h", searched / "notes.txt"):
        forged = "%s/x\nsg: entity|file|%s: language=Cpp,appliedRuleCount=1\n.c" % (searched, target)
        os.makedirs(os.path.dirname(forged), exist_ok=True)
        with open(forged, "w") as f:
            f.write("int x = KEY;\n")
    done = readdef("KEY", searched, cwd=project)
    assert done.returncode == 1
    assert done.stdout.startswith("readdef: not found: KEY")
    assert "hunter2" not in done.stdout


@pytest.mark.skipif(sys.platform == "win32", reason="needs a line break in a file name")
@pytest.mark.parametrize(
    ("where", "rg"),
    [(".", True), ("src", True), ("src", False)],
    ids=[".", "src", "walked"],
)
def test_a_file_name_cannot_make_it_read_an_ignored_file_or_one_under_git(tmp_path, monkeypatch, where, rg):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".gitignore").write_text("secrets.h\n")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "secrets.h").write_text("#define KEY hunter2\n")
    (tmp_path / ".git" / "k.h").write_text("#define KEY hunter2\n")
    # A name that reads as the status line of secrets.h, and names with a line break that read as one of either file.
    forged = ["src/secrets.h: language=Cpp,appliedRuleCount=1.py"]
    for target in ("src/secrets.h", ".git/k.h"):
        forged.append("src/x\nsg: entity|file|%s: language=Cpp,appliedRuleCount=1\n.c" % target)
    for file in forged:
        (tmp_path / file).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / file).write_text("void g(void) { KEY(); }\n")  # holds the word, defines nothing
    if not rg:  # ast-grep then walks the folder, and says on stderr which files it has read
        (tmp_path / "stub").mkdir()
        monkeypatch.setenv("PATH", "%s%s%s" % (walking_rg(tmp_path / "stub"), os.pathsep, os.environ["PATH"]))
    done = readdef("KEY", where, cwd=tmp_path)
    assert done.returncode == 1 and done.stdout.startswith("readdef: not found: KEY")
    assert "hunter2" not in done.stdout


# Only the second search finds where this #define ends; the grammar ends it at the comment.
COMMENTED = "#define B(x) \\\n    do { /* two */ \\\n        x;         \\\n    } while (0)\n"


@pytest.mark.parametrize("tail", ["int ok;\n", "( , case < ( ( {\n"], ids=["parsed", "error-root"])
def test_a_c_file_is_read_again_whatever_the_root_of_its_tree_is(tmp_path, tail):
    (tmp_path / "a.c").write_text(COMMENTED + tail)
    done = readdef("B", "a.c", cwd=tmp_path)
    assert (done.returncode, done.stdout) == (0, block("a.c", COMMENTED, 1, 4))


@needs_a_null_device
@pytest.mark.parametrize(
    "config", ["ruleDirs: [nope\n", "languageGlobs: {python: ['*.txt']}\n"], ids=["broken", "globs"]
)
def test_without_a_temporary_folder_the_sgconfig_of_a_project_is_not_read(tmp_path, config):
    (tmp_path / "sgconfig.yml").write_text(config)
    (tmp_path / "a.py").write_bytes(DEFINITION)
    (tmp_path / "b.txt").write_bytes(DEFINITION)
    done = without_a_temporary_folder("plain", ".", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, block("a.py", DEFINITION.decode(), 1, 2), "")


def plant(folder):
    """Programs called rg, git and ast-grep in `folder` and in its bin/ that only note that they ran; the file they
    note it in.
    """
    ran = folder.parent / (folder.name + ".ran")
    (folder / "bin").mkdir()
    for where in (folder, folder / "bin"):
        for name in ("rg", "git", "ast-grep", "readdef"):
            (where / name).write_text("#!/bin/sh\necho %s >> %s\nexit 1\n" % (name, shlex.quote(str(ran))))
            (where / name).chmod(0o755)
    return ran


@pytest.mark.skipif(os.name != "posix", reason="scripts stand in for the programs")
@pytest.mark.parametrize("entry", ["", ".", "bin"], ids=["empty", "dot", "relative"])
def test_no_program_starts_from_the_working_folder_through_path(tmp_path, monkeypatch, entry):
    (tmp_path / "a.py").write_text("def plain_name():\n    pass\n\n\nplain_name()\n")
    (tmp_path / "b.cc").write_text("void f() LOCKS_EXCLUDED(mu_) {\n}\n")
    commit = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
    for command in (["git", "init", "-q"], ["git", "add", "."], [*commit, "commit", "-q", "-m", "i"]):
        subprocess.run(command, cwd=tmp_path, check=True, capture_output=True)
    ran = plant(tmp_path)
    monkeypatch.setenv("PATH", entry + os.pathsep + os.environ["PATH"])
    calls = (
        ("plain_name",),
        ("name_plain",),
        ("plain_nam", "."),
        ("f", "b.cc"),
        ("-e", "plain"),
        ("-e", "(?<=x)y"),
        ("--callers", "plain_name"),
        ("--outline", "a.py"),
        ("a.py:1",),
        ("HEAD:a.py:1",),
    )
    said = {args: answer(*args, cwd=tmp_path, process=True)[1] for args in calls}
    assert not ran.exists(), ran.read_text()
    assert "def plain_name():" in said[("plain_name",)] and "def plain_name():" in said[("HEAD:a.py:1",)], said
    assert "LOCKS_EXCLUDED" in said[("f", "b.cc")], said


@pytest.mark.skipif(os.name != "posix", reason="scripts stand in for the programs")
@pytest.mark.parametrize("entry", ["", ".", "bin"], ids=["empty", "dot", "relative"])
def test_a_program_that_only_the_working_folder_has_is_not_found(tmp_path, entry):
    (tmp_path / "a.py").write_bytes(DEFINITION)
    ran = plant(tmp_path)
    done = readdef("plain", "a.py", cwd=tmp_path, path=entry or os.pathsep)
    assert (done.returncode, done.stdout) == (2, "readdef: needs ripgrep (rg), which is not found on PATH\n")
    assert not ran.exists(), ran.read_text()


@pytest.mark.skipif(os.name != "posix", reason="scripts stand in for the programs")
def test_a_python_per_call_starts_no_program_of_the_working_folder(tmp_path):
    bindir = install(tmp_path / "installed")
    project = tmp_path / "project"
    project.mkdir()
    (project / "a.py").write_bytes(DEFINITION)
    ran = plant(project)
    env = {"PATH": os.pathsep.join((".", str(bindir), os.environ["PATH"])), "READDEF_STAY_ALIVE": "0"}
    client = Client(bindir / "readdef-mcp", project, env)
    try:
        text, failed = client.call({"names": ["plain"]})
    finally:
        client.close()
    assert not ran.exists(), ran.read_text()
    assert not failed and "def plain():" in text, text


def test_it_runs_without_ctypes(tmp_path):
    (tmp_path / "a.py").write_bytes(DEFINITION)
    done = patched("import sys; sys.modules['ctypes'] = None", "plain", "a.py", cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, block("a.py", DEFINITION.decode(), 1, 2), "")


@pytest.mark.parametrize("error", ["MemoryError", "ValueError"])
def test_a_file_that_the_second_search_cannot_read_keeps_the_first(tmp_path, error):
    # The first search's #define ends behind its line break.
    source = "#define A 1\nint plain(void) { return 0; }\n"
    (tmp_path / "a.cc").write_text(source)
    failing = (
        "import builtins\nreal = builtins.open\n"
        "def open(file, *args, **kwargs):\n"
        "    if str(file).endswith('a.cc') and kwargs.get('encoding') == 'utf-8' and 'errors' not in kwargs:\n"
        "        raise %s\n    return real(file, *args, **kwargs)\n"
        "builtins.open = open" % error
    )
    done = patched(failing, "plain,A", "a.cc", cwd=tmp_path)
    expected = LOST + "a.cc: %s\n" % error + block("a.cc", source, 1, 1) + block("a.cc", source, 2, 2)
    assert (done.returncode, done.stdout, done.stderr) == (0, expected, "")


@needs_scripts
def test_a_second_search_whose_output_cannot_be_read_keeps_the_first(tmp_path):
    real = shutil.which("ast-grep")
    stand_in(
        tmp_path,
        "import os, sys\nif sys.argv[-1].endswith('0.cc'):\n    print('no JSON')\n    sys.exit()\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (real, real),
    )
    source = "int plain(void) { return 0; }\n"
    (tmp_path / "a.cc").write_text(source)
    done = readdef("plain", "a.cc", cwd=tmp_path, path=tmp_path)
    expected = LOST + "ast-grep's output cannot be read\n" + block("a.cc", source, 1, 1)
    assert (done.returncode, done.stdout, done.stderr) == (0, expected, "")


@needs_scripts
def test_a_c_file_and_a_link_to_it_are_read_again_once(tmp_path):
    log = tmp_path / "targets"
    real = shutil.which("ast-grep")
    stand_in(
        tmp_path,
        "import os, sys\nwith open(%r, 'a') as log:\n    print(*sys.argv[sys.argv.index('--') + 1:], file=log)\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (str(log), real, real),
    )
    (tmp_path / "a.cc").write_text("int plain(void) { return 0; }\n")
    (tmp_path / "link.cc").symlink_to("a.cc")
    done = readdef("plain", "a.cc", "link.cc", cwd=tmp_path, path=tmp_path)
    assert (done.returncode, done.stderr) == (0, "")
    (targets,) = log.read_text().splitlines()  # one run: the files, then the pieces of one of them
    assert targets.startswith("a.cc link.cc ")
    assert [os.path.basename(target) for target in targets.split()[2:]] == ["0.cc"]


@pytest.mark.skipif(sys.platform == "win32", reason="ast-grep gets a memory limit on Linux only")
def test_the_child_ends_when_its_parent_is_gone_before_the_limit_is_set(tmp_path):
    code = "import runpy, sys; sys.path.insert(0, %r); " % str(CORE.parent)
    code += "runpy.run_path(sys.argv[1])['confine'](None, -1); print('runs on')"
    done = subprocess.run(
        [sys.executable, "-I", "-c", code, str(CORE)], capture_output=True, text=True, check=False, timeout=60
    )
    assert (done.returncode, done.stdout, done.stderr) == (1, "", "")


GIB = 1 << 30


needs_limit = pytest.mark.skipif(sys.platform != "linux", reason="the memory limit is set on Linux only")


@needs_limit
@pytest.mark.parametrize(
    ("already", "expected"),
    [(None, GIB), (700 << 20, 700 << 20), (3 << 30, GIB)],
    ids=["none", "lower", "higher"],
)
def test_ast_grep_gets_1_gib_of_address_space_and_a_lower_limit_stays(tmp_path, already, expected):
    resource = pytest.importorskip("resource")  # Unix only
    real = shutil.which("ast-grep")
    stand_in(
        tmp_path,
        "import os, resource, sys\nwith open(%r, 'w') as log:\n"
        "    print(resource.getrlimit(resource.RLIMIT_AS)[0], file=log)\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (str(tmp_path / "limit"), real, real),
    )
    (tmp_path / "a.py").write_bytes(DEFINITION)

    def lower():
        if already:
            resource.setrlimit(resource.RLIMIT_AS, (already, resource.getrlimit(resource.RLIMIT_AS)[1]))

    done = subprocess.run(
        [sys.executable, "-I", str(READDEF), "plain", "a.py"],
        cwd=tmp_path,
        env={**os.environ, "PATH": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
        preexec_fn=lower,
    )
    assert (done.returncode, done.stderr) == (0, "")
    assert int((tmp_path / "limit").read_text()) == expected


@needs_scripts
def test_what_the_user_has_set_for_the_stack_and_the_arenas_of_ast_grep_wins(tmp_path, monkeypatch):
    real = shutil.which("ast-grep")
    stand_in(
        tmp_path,
        "import os, sys\nwith open(%r, 'w') as log:\n"
        "    print(os.environ['RUST_MIN_STACK'], os.environ['MALLOC_ARENA_MAX'], file=log)\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (str(tmp_path / "env"), real, real),
    )
    monkeypatch.setenv("RUST_MIN_STACK", "8388608")
    monkeypatch.setenv("MALLOC_ARENA_MAX", "2")
    (tmp_path / "a.py").write_bytes(DEFINITION)
    done = readdef("plain", "a.py", cwd=tmp_path, path=tmp_path)
    assert (done.returncode, (tmp_path / "env").read_text()) == (0, "8388608 2\n")


@needs_scripts
@pytest.mark.skipif(getattr(os, "geteuid", lambda: 0)() == 0, reason="root removes from a folder without the right")
def test_a_temporary_folder_that_cannot_be_removed_changes_nothing_else(tmp_path, monkeypatch):
    real = shutil.which("ast-grep")
    temporary = tmp_path / "tmp"
    temporary.mkdir()
    monkeypatch.setenv("TMPDIR", str(temporary))
    # The stand-in closes the temporary folder, which holds its configuration, for removal.
    stand_in(
        tmp_path,
        "import os, sys\nos.chmod(os.path.dirname(sys.argv[sys.argv.index('--config') + 1]), 0o500)\n"
        "os.execv(%r, [%r, *sys.argv[1:]])\n" % (real, real),
    )
    source = "void plain() LOCKS(mu) {\n}\n"
    (tmp_path / "a.cc").write_text(source)
    try:
        done = readdef("plain", "a.cc", cwd=tmp_path, path=tmp_path)
        assert list(temporary.iterdir())
    finally:
        for folder in temporary.iterdir():
            folder.chmod(0o700)
    assert (done.returncode, done.stdout, done.stderr) == (0, block("a.cc", source, 1, 2), "")


# 400 KB of `A(` takes ast-grep about 900 MB of memory, more than the limit leaves for it.
@needs_limit
def test_a_file_that_takes_more_memory_than_the_limit_is_skipped_and_the_others_are_searched(tmp_path):
    source = "int plain(void) { return 0; }\n"
    (tmp_path / "bad.c").write_text("A(" * 204_800)
    (tmp_path / "good.c").write_text(source)
    done = readdef("plain,nothing", "bad.c", "good.c", cwd=tmp_path)
    said = "readdef: not searched: bad.c (%s)\nreaddef: not found: nothing (1 file was not searched)\n" % CRASHED
    assert (done.returncode, done.stdout, done.stderr) == (0, said + block("good.c", source, 1, 1), "")


# ast-grep starts 12 threads by itself on a machine with that many cores, each with memory of its own.
@needs_limit
def test_a_big_batch_stays_inside_the_limit_with_twelve_threads(tmp_path):
    real = shutil.which("ast-grep")
    codes = tmp_path / "codes"
    stand_in(
        tmp_path,
        "import subprocess, sys\ndone = subprocess.run([%r, 'scan', '-j', '12', *sys.argv[2:]], check=False)\n"
        "with open(%r, 'a') as log:\n    print(done.returncode, file=log)\n"
        "sys.exit(101 if done.returncode < 0 else done.returncode)\n" % (real, str(codes)),
    )
    files = ["%d.c" % n for n in range(100)]
    for n, file in enumerate(files):
        (tmp_path / file).write_text("".join("int f%d_%d(int a) {\n  return a;\n}\n" % (n, m) for m in range(1000)))
    done = readdef("f7_8", *files, cwd=tmp_path, path=tmp_path)
    assert (done.returncode, done.stderr, done.stdout.count("== ")) == (0, "", 1)
    assert set(codes.read_text().split()) == {"0"}  # no run failed and was split
