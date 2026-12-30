"""The trees, scoring, refusals and summary of benchmarks/tasks.py, and its task file."""

import itertools
import json
import re
import shutil
import subprocess
import sys

import pytest
import queries
import tasks

STORED = json.loads(tasks.TASKS.read_text())


def test_every_task_names_a_pinned_public_tree_and_has_patterns():
    ids = [task["id"] for task in STORED["tasks"]]
    assert len(ids) == len(set(ids))
    for task in STORED["tasks"]:
        pin = STORED["trees"][task["tree"]]
        assert pin["url"].startswith("https://github.com/")
        assert re.fullmatch(r"[0-9a-f]{40}", pin["commit"])
        assert task["group"] in ("old", "fresh")
        assert task["expect"]["all"]
        for pattern in [*task["expect"]["all"], *task["expect"]["none"]]:
            re.compile(pattern)


@pytest.mark.parametrize("task", [t for t in STORED["tasks"] if t["group"] == "fresh"], ids=lambda t: t["id"])
def test_the_reference_answer_of_a_fresh_task_is_right(task):
    assert tasks.right(task, {"final": task["answer"], "error": None})


def test_a_run_is_right_only_with_every_pattern_no_forbidden_one_and_no_error():
    task = {"expect": {"all": ["alpha", "beta"], "none": ["gamma"]}}
    assert tasks.right(task, {"final": "alpha beta", "error": None})
    assert not tasks.right(task, {"final": "alpha", "error": None})
    assert not tasks.right(task, {"final": "alpha beta gamma", "error": None})
    assert not tasks.right(task, {"final": "alpha beta", "error": "failed"})


LINE_PATTERN = next(p for t in STORED["tasks"] if t["id"] == "aiohttp-value-keepalive" for p in t["expect"]["all"][1:])


@pytest.mark.parametrize(
    "answer",
    [
        "connector.py:327",
        "`aiohttp/connector.py`: 327",
        "connector.py at line 327",
        "connector.py L327",
        "connector.py (327)",
        "connector.py#L327",
        "line 327 of aiohttp/connector.py",
        "connector.py:327 - line that waits",
        "connector.py:327 - 3 args",
        "connector.py:327 \u2013 3 args",
        "connector.py:L327",
        "connector.py:line 327",
        "connector.py \u2014 line 327",
        "connector.py: at line 327",
        "| connector.py | 327 |",
        "connector.py:327, 9 callers",
        "connector.py:327,330",
        "connector.py line 327,340",
        "connector.py:327 times out",
        "connector.py:327 callers",
        "connector.py:327 bytes read",
        "connector.py:327 - 900 requests",
        "connector.py, 327",
        "connector.py at 327",
    ],
)
def test_a_spelling_of_the_right_file_and_line_is_accepted(answer):
    assert re.search(LINE_PATTERN, answer)


@pytest.mark.parametrize(
    "answer",
    [
        "connector.py:3270",
        "connector.py line 327.5",
        "connector.py: 327 lines long",
        "connector.py, a 327-line file",
        "connector.py:327-900",
        "connector.py:327 - 900",
        "connector.py:327 \u2013 900",
        "connector.py 327 to 900",
        "connector.py (327-line file)",
        "connector.py: 327-lines",
        "connector.py 327 line file",
        "connector.py (327 LOC)",
        "connector.py (327 bytes)",
        "connector.py:327,000",
        "xxconnector.py:327",
        "xx__connector.py:327",
        "connector.py 327 functions",
    ],
)
def test_another_file_line_or_a_length_is_not_accepted(answer):
    assert not re.search(LINE_PATTERN, answer)


@pytest.mark.parametrize(
    ("task", "claim"),
    [
        ("py-callers", "llm.py:5 (in async_get_events)"),
        ("py-constant", "helper.py:26 = dt.timedelta(seconds=1)"),
        ("go-constant", "constants.go:20 = 1000"),
        ("rs-symptom", "lowargs.rs:532 ->"),
        ("c-constant", "server.h:200 PROTO_IOBUF_LEN"),
        ("conf-range", "redis.conf:1000 maxmemory <bytes>"),
    ],
)
def test_a_forbidden_claim_is_of_the_named_file_alone(task, claim):
    patterns = next(t for t in STORED["tasks"] if t["id"] == task)["expect"]["none"]
    assert any(re.search(pattern, claim) for pattern in patterns)
    assert not any(re.search(pattern, f"x{claim}") for pattern in patterns)


def test_a_tree_holds_the_tracked_files_without_links_instruction_files_and_skipped_paths(tmp_path):
    checkout = tmp_path / "checkout"
    for name in ("pkg/a.py", "pkg/sub/b.py", "pkg/tests/t.py", "pkg/AGENTS.md", "pkg/.claude/s.md", "other.py"):
        (checkout / name).parent.mkdir(parents=True, exist_ok=True)
        (checkout / name).write_text(name)
    (checkout / "pkg" / "out").symlink_to("../other.py")
    for command in (["init", "-q"], ["add", "-A"]):
        subprocess.run(["git", "-C", checkout, *command], check=True)
    (checkout / "pkg" / "untracked.py").write_text("x")
    made = tmp_path / "made"
    tasks.copy_tracked(checkout, made, {"folder": "pkg", "skip": ["tests/"]})
    assert sorted(p.relative_to(made).as_posix() for p in made.rglob("*") if not p.is_dir()) == ["a.py", "sub/b.py"]


def stream(*events):
    return "".join(json.dumps(event) + "\n" for event in events)


def result(error, status=None, text=""):
    return {"type": "result", "is_error": error, "api_error_status": status, "result": text}


REJECTED = {"type": "rate_limit_event", "rate_limit_info": {"status": "rejected"}}


@pytest.mark.parametrize(
    ("events", "timed_out", "expected"),
    [
        ([result(False, text="the usage limit is set in limits.py")], False, False),
        ([result(True, 429, "You've hit your usage limit")], False, True),
        ([result(True, 529, "Overloaded")], False, True),
        ([result(True, None, "Claude AI usage limit reached")], False, True),
        ([REJECTED, result(True, None, "stopped")], False, True),
        ([result(True, 400, "prompt is too long")], False, False),
        ([], False, True),  # claude ended without saying anything
        ([], True, False),  # a slow run
        ([{"type": "system", "subtype": "api_retry", "error_status": 429}], True, True),
    ],
)
def test_a_run_the_api_refused_is_told_from_one_that_failed(events, timed_out, expected):
    assert tasks.stopped(stream(*events), timed_out) is expected


@pytest.mark.parametrize(
    ("arguments", "refused"),
    [
        ({"names": ["a_function"], "paths": ["src/x.py", "/q/repo/src", "/q/repo"]}, False),
        ({"pattern": "^/home/../~", "paths": ["."]}, False),
        ({"paths": ["/q/home/.claude"], "pattern": "x"}, True),
        ({"paths": ["/q/repository"]}, True),
        ({"locations": ["../home/.claude/.credentials.json:1"]}, True),
        ({"outline": "~/.claude"}, True),
        ({"names": ["..:1"]}, True),
    ],
)
def test_the_guard_keeps_the_server_in_the_tree(tmp_path, arguments, refused):
    guard = tmp_path / "guard.py"
    guard.write_text(tasks.GUARD)
    done = subprocess.run(
        [sys.executable, "-I", guard],
        input=json.dumps({"tool_input": arguments}),
        text=True,
        capture_output=True,
        check=False,
    )
    assert done.returncode == (2 if refused else 0)


def test_the_guard_refuses_what_it_cannot_read(tmp_path):
    guard = tmp_path / "guard.py"
    guard.write_text(tasks.GUARD)
    done = subprocess.run([sys.executable, "-I", guard], input="not json", text=True, capture_output=True, check=False)
    assert done.returncode == 2


def record(task, arm, output, correct, **more):
    """A run of Haiku that sent nothing but `output` tokens."""
    tokens = {"input": 0, "cache_write_5m": 0, "cache_write_1h": 0, "cache_read": 0, "output": output}
    base = {"task": task, "arm": arm, "model_asked": tasks.HAIKU, "tokens": tokens, "usd": 0.0, "turns": 2}
    base |= {"first": {"tokens": 0, "cache_read": 0}, "tool_calls": 4, "correct": correct, "timeout": False}
    return base | {"error": None, "steps": []} | more


def test_the_summary_holds_mcp_against_without_task_by_task_and_by_group():
    wanted = [{"id": "a", "group": "old"}, {"id": "b", "group": "fresh"}]
    runs = [
        record("a", "without", 100, True),
        record("a", "mcp", 50, True, tool_calls=2, steps=["readdef"]),
        record("b", "without", 100, False),
        record("b", "mcp", 200, True),
    ]
    found = tasks.summarize(wanted, runs)[tasks.HAIKU]
    assert found["old"]["ratios"]["cost"]["mean"] == pytest.approx(0.5)
    assert found["fresh"]["ratios"]["cost"]["mean"] == pytest.approx(2.0)
    assert found["all"]["ratios"]["cost"]["mean"] == pytest.approx(1.0)
    assert found["all"]["ratios"]["tool_calls"]["mean"] == pytest.approx(0.5**0.5)
    assert found["all"]["correct"] == {"without": [1, 2], "mcp": [2, 2]}
    assert found["all"]["used_readdef"] == 1


def test_the_session_start_is_priced_as_read_from_the_cache_on_both_sides():
    start = {"first": {"tokens": 1000, "cache_read": 0}}
    tokens = {"input": 0, "cache_write_5m": 0, "cache_write_1h": 1000, "cache_read": 0, "output": 100}
    # mcp's start is 500 tokens larger than that of without: those are written, the other 1000 read.
    longer = {"first": {"tokens": 1500, "cache_read": 0}}
    bigger = tokens | {"cache_write_1h": 1500}
    runs = [record("a", "without", 100, True, tokens=tokens, **start)]
    runs += [record("a", "mcp", 100, True, tokens=bigger, **longer)]
    found = tasks.summarize([{"id": "a", "group": "old"}], runs)[tasks.HAIKU]["old"]
    price = tasks.PRICES[tasks.HAIKU]
    without = 1000 * price["cache_read"] + 100 * price["output"]
    assert found["ratios"]["cost"]["mean"] == pytest.approx((without + 500 * price["cache_write_1h"]) / without)


def test_a_logged_cost_that_the_prices_do_not_give_is_counted():
    price = tasks.PRICES[tasks.HAIKU]
    usd = 100 * price["output"] / 1e6
    assert tasks.mispriced([record("a", "mcp", 100, True, usd=usd)]) == []
    assert len(tasks.mispriced([record("a", "mcp", 100, True, usd=usd * 1.1)])) == 1


@pytest.mark.skipif(not shutil.which("bwrap"), reason="needs bubblewrap")
def test_a_bash_call_runs_in_a_sandbox_that_holds_the_tree_and_no_home(tmp_path):
    hook = tmp_path / "wrap.py"
    hook.write_text(tasks.WRAP)
    command = "ls -A /q/home /home; touch /q/repo/new; cd sub && cat 'a b.txt'"
    asked = json.dumps({"tool_input": {"command": command, "description": "look"}})
    done = subprocess.run([sys.executable, "-I", hook], input=asked, capture_output=True, text=True, check=True)
    answer = json.loads(done.stdout)["hookSpecificOutput"]
    assert answer["permissionDecision"] == "allow"
    assert answer["updatedInput"]["description"] == "look"
    home, repo = tmp_path / "home", tmp_path / "repo"
    (repo / "sub").mkdir(parents=True)
    (repo / "sub" / "a b.txt").write_text("in the tree\n")
    home.mkdir()
    (home / "login").write_text("secret\n")
    wrapped = answer["updatedInput"]["command"] + "; echo now in $PWD"
    done = subprocess.run(
        queries.box(tmp_path, ["bash", "-c", wrapped]), capture_output=True, text=True, check=False, timeout=60
    )
    if "bwrap:" in done.stderr:
        pytest.skip(f"no nested user namespaces here: {done.stderr}")
    assert done.stdout == "in the tree\nnow in /q/repo/sub\n"
    assert "Read-only file system" in done.stderr
    assert "/q/home': No such file or directory" in done.stderr


def test_a_tree_gets_its_extra_files_and_its_planted_change(tmp_path):
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    (checkout / "a.py").write_text("x = 1\n")
    queries.output("git", "-C", checkout, "init", "-q")
    queries.output("git", "-C", checkout, "add", "-A")
    change = "--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n"
    made = tmp_path / "tree"
    tasks.copy_tracked(checkout, made, {"patch": change, "files": {"CHANGE.diff": change}})
    assert (made / "a.py").read_text() == "x = 2\n"
    assert (made / "CHANGE.diff").read_text() == change


FILE = re.compile(r"([A-Za-z_][\w-]*)\\\.(py|ts|js|go|rs|java|kt|c|h|cc|sh|md|conf)(?![a-z])")
# How every pattern that names a file and a line writes what stands between the two.
SEPARATOR = r"(?:\s*:\s*|#L"


def test_no_pattern_takes_a_line_number_in_another_form():
    for name in ("tasks.json", "tasks-harder.json"):
        for task in json.loads((tasks.TASKS.parent / name).read_text())["tasks"]:
            for pattern in [*task["expect"]["all"], *task["expect"]["none"]]:
                assert not re.search(FILE.pattern + r"(?:\[`\*\]\*)?(?:\[: \]\+|\\W\*)(?=\d|\(\?:\d)", pattern), pattern


def line_patterns():
    """Every pattern of every task file that asks for, or forbids, a line number of a file."""
    for name in ("tasks.json", "tasks-harder.json"):
        for task in json.loads((tasks.TASKS.parent / name).read_text())["tasks"]:
            for pattern in [*task["expect"]["all"], *task["expect"]["none"]]:
                # `\d+ \(` is a line of a listing, whatever its number is.
                if FILE.search(pattern) and SEPARATOR in pattern:
                    yield pytest.param(pattern, id=f"{task['id']}-{len(pattern)}-{sum(map(ord, pattern))}")


@pytest.mark.parametrize("pattern", [*line_patterns()])
def test_a_line_number_has_a_digit_boundary_and_is_accepted_in_every_written_form(pattern):
    marker = re.search(r"\\b([A-Z][A-Z_]{3,})\\b", pattern)
    marker = marker[1] if marker else ""
    # What a pattern may want before the file and after the number.
    befores = [marker, f"{marker}:", "getAdapter", f"{marker} v0.76.0", f"{marker} v0.66.0"]
    afters = ["", " = 1000", " ->", " = dt.timedelta(seconds=1)", " PROTO_IOBUF_LEN", " maxmemory <bytes>"]
    found = 0
    for stem, extension in dict.fromkeys(FILE.findall(pattern)):
        file = f"{stem}.{extension}"
        for before, after in itertools.product(befores, afters):

            def accepts(written, before=before, after=after):
                return re.search(pattern, f"{before} {written}{after}")

            lines = [n for n in range(1, 8000) if accepts(f"{file}:{n}")]
            if not lines:
                continue
            for line in lines[:3] + lines[-3:]:
                found += 1
                for written in (f"`{file}`:{line}", f"{file}, line {line}"):
                    assert accepts(written), written
                if line * 10 not in lines:
                    assert not accepts(f"{file}:{line}0"), line
            break
    assert found
