"""The right answers, typos, scoring and summary of benchmarks/queries.py, the diagrams of charts.py, and how the
benchmark scripts read them when the results are not there."""

import ast
import json
import random
import re
import subprocess
import sys
import textwrap
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import charts
import pytest
import queries
import run


def function(code):
    return ast.parse(textwrap.dedent(code)).body[0]


@pytest.mark.parametrize(
    ("ask", "code", "answer"),
    [
        (
            queries.ask_variables,
            """
            def f(self, values, factor=2):
                total = 0
                total += factor
                for index, value in values:
                    pair: tuple = (index, value)
                with open(total) as handle:
                    values[0] = handle
                self.other = value
            """,
            5,  # total, index, value, pair, handle
        ),
        (queries.ask_variables, "def f(a):\n    x = a\n    y = [n for n in x]\n    z = 1\n", None),
        (queries.ask_variables, "def f(a):\n    a = 1\n    x = 2\n    y = 3\n    z = 4\n", None),
        (queries.ask_variables, "def f():\n    x = 1\n    y = 2\n", None),
        (
            queries.ask_constant,
            "def f(a=ARG_DEFAULT):\n    'DOC_NAME'\n    x = a.FIRST_ONE + NEXT_ONE\n",
            "FIRST_ONE",
        ),
        (queries.ask_constant, "def f():\n    a(LIMIT)\n    a(MAX_SIZE)\n", None),
        (queries.ask_defaults, "def f(self, a, b=1, *c, d, e=None):\n    pass\n", ["b", "e"]),
        (queries.ask_defaults, "def f(self, b=1):\n    pass\n", None),
        (queries.ask_returns, "def f(a):\n    if a:\n        return\n    return 1\n", 2),
        (queries.ask_returns, "def f():\n    def g():\n        return 1\n    return g\n", None),
        (queries.ask_calls, "def f(a):\n    a.b.c(1)\n    d()\n    e(d())\n    a.g()\n", ["c", "d", "e", "g"]),
        (queries.ask_calls, "def f(a):\n    a[0]()\n    b()\n    c()\n    d()\n    e()\n", None),
        (queries.ask_decorators, "@a.cache(maxsize=1)\n@property\ndef f():\n    pass\n", ["cache", "property"]),
        (
            queries.ask_raises,
            "def f(a):\n    if a:\n        raise x.BadThing('no')\n    raise ValueError\n",
            "BadThing",
        ),
        (queries.ask_raises, "def f():\n    try:\n        g()\n    except OSError:\n        raise\n", None),
        (queries.ask_awaits, "async def f(a):\n    await a()\n    await a()\n", 2),
        (queries.ask_awaits, "async def f(a):\n    async for b in a:\n        await b\n        await b\n", None),
    ],
)
def test_right_answer_or_no_question(ask, code, answer):
    found = ask(function(code))
    assert (found[1] if found else None) == answer


MODULE = """\
async def load_settings(path, retries=3):
    first = await open_file(path)
    second = await first.read_all()
    third = parse_text(second)
    log_done(third)
    if not third:
        return None
    return third


@functools.cache
def stored_value(key):
    if key is None:
        raise errors.MissingKey(key)
    return TABLE_ITEMS.get(key, DEFAULT_VALUE) or config.OTHER_VALUE
"""


def test_one_question_per_type_with_a_typo_in_every_other_one():
    found = queries.questions(MODULE, "package/settings.py", 0)
    assert {q["type"]: (q["function"], q["expected"]) for q in found} == {
        "variables": ("load_settings", 3),
        "first constant": ("stored_value", "TABLE_ITEMS"),
        "defaults": ("load_settings", ["retries"]),
        "returns": ("load_settings", 2),
        "calls": ("load_settings", ["log_done", "open_file", "parse_text", "read_all"]),
        "decorators": ("stored_value", ["cache"]),
        "first raise": ("stored_value", "MissingKey"),
        "awaits": ("load_settings", 2),
    }
    assert [q["typo"] for q in found] == [False, True] * 4
    for q in found:
        assert (q["asked"] != q["function"]) == q["typo"]
        assert f"`{q['asked']}`" in q["prompt"]
    assert [q["typo"] for q in queries.questions(MODULE, "package/settings.py", 1) or []] == [True, False] * 4


def test_distance():
    assert queries.distance("parse", "parse") == 0
    assert [queries.distance("parse", other) for other in ("prase", "pars", "parrse", "parsa")] == [1, 1, 1, 1]
    assert queries.distance("parse", "prsae") == 2


def test_a_typo_is_near_one_function_only():
    names = ["load_settings", "stored_value"]
    for seed in range(20):
        typo = queries.misspelled("load_settings", names, MODULE, random.Random(seed))  # noqa: S311 - fixed seeds
        assert typo
        assert typo not in MODULE
        assert queries.distance(typo, "load_settings") == 1
    # Every typo of one of two names this close is nearly as near to the other.
    assert queries.misspelled("parse_event", ["parse_event", "parse_events"], "", random.Random(7)) is None  # noqa: S311 - a fixed seed


@pytest.mark.parametrize(
    ("compare", "expected", "final", "right"),
    [
        ("number", 5, "Five of them.\nANSWER: 5", True),
        ("number", 5, "**ANSWER:** 5.", True),
        ("number", 5, "There are 5.", False),
        ("number", 5, "ANSWER: 4\nno, counted again:\nANSWER: 5", True),
        ("number", 5, "ANSWER: 15", False),
        ("name", "BadThing", "ANSWER: `errors.BadThing`", True),
        ("name", "MAX_SIZE", "ANSWER: MIN_SIZE", False),
        ("names", ["cache", "property"], "ANSWER: @property, @a.cache(maxsize=1, typed=True)", True),
        ("names", ["c", "d"], "ANSWER: `d()`, `a.c`", True),
        ("names", ["c", "d"], "ANSWER: c", False),
        ("names", ["c", "d"], "ANSWER: c, d, e", False),
    ],
)
def test_scoring(compare, expected, final, right):
    assert queries.correct(compare, expected, final) is right


def test_tokens_and_tool_calls_of_a_run():
    call = {"type": "tool_use", "id": "a", "name": "Bash", "input": {}}
    usage = {"inputTokens": 10, "outputTokens": 100, "cacheReadInputTokens": 1000, "cacheCreationInputTokens": 300}
    events = [
        {"type": "assistant", "message": {"content": [call]}},
        {"type": "assistant", "message": {"content": [call, call | {"id": "b", "name": "Read"}]}},
        {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "result": "ANSWER: 1",
            "usage": {"cache_creation": {"ephemeral_1h_input_tokens": 200}},
            "modelUsage": {"some-model": usage},
        },
    ]
    record = queries.parsed("\n".join(json.dumps(event) for event in events) + "\nnot json\n")
    assert record["tool_calls"] == 2
    assert record["tools"] == {"Bash": 1, "Read": 1}
    assert record["error"] is None
    assert record["tokens"]["weighted"] == 10 + 200 * 2 + 100 * 1.25 + 1000 * 0.1 + 100 * 5
    assert queries.parsed("")["tokens"] is None


def record(question, arm, weighted, calls, right, *, steps=None):
    tokens = {"weighted": weighted, "output": weighted // 10}
    return {
        "question": question,
        "arm": arm,
        "tokens": tokens,
        "tool_calls": calls,
        "correct": right,
        "timeout": False,
        "error": None,
        "denied": 0,
        "steps": steps if steps is not None else ["Read" if arm == "without" else "readdef"] * calls,
    }


def made_up():
    asked = [
        {"id": "a-1", "type": "returns", "typo": False, "module": "a.py"},
        {"id": "b-1", "type": "calls", "typo": True, "module": "a.py"},
    ]
    runs = [
        record("a-1", "without", 1000, 2, True),
        record("a-1", "with", 500, 1, True),
        record("b-1", "without", 1000, 2, False),
        record("b-1", "with", 2000, 2, True),
    ]
    return asked, queries.summarize(asked, runs)


def test_summary_of_ratios_and_right_answers():
    _, summary = made_up()
    overall = summary["overall"]
    assert overall["ratios"]["weighted"]["mean"] == pytest.approx(1.0)  # half and twice
    assert (overall["ratios"]["weighted"]["min"], overall["ratios"]["weighted"]["max"]) == pytest.approx((0.5, 2.0))
    assert overall["correct"] == {"without": [1, 2], "with": [2, 2]}
    assert summary["typo"]["ratios"]["weighted"]["mean"] == pytest.approx(2.0)
    assert summary["exact"]["ratios"]["tool_calls"]["mean"] == pytest.approx(0.5)
    assert list(summary["types"]) == ["returns", "calls"]


@pytest.mark.parametrize(
    ("command", "programs"),
    [
        ("readdef f a.py", ["readdef"]),
        ("cd /x && timeout 10 /opt/tools/readdef f 2>&1 | head -5", ["readdef"]),
        ("A=1 rg -n 'readdef (x|y)' . ; echo readdef", ["rg"]),
        ('grep -n "a; readdef b" file', ["grep"]),
        ("rg -l def . | xargs readdef f", ["rg", "readdef"]),
        ("ls -a\nfor f in *.py; do readdef g $f || true; done", ["ls", "readdef"]),
        ("cat a.py | rg readdef", ["cat"]),
    ],
)
def test_programs_that_a_shell_command_runs(command, programs):
    assert queries.programs(command) == programs


def test_steps_name_each_call_and_what_was_denied():
    def use(ident, name, **arguments):
        block = {"type": "tool_use", "id": ident, "name": name, "input": arguments}
        return {"type": "assistant", "message": {"content": [block]}}

    events = [
        use("1", "Grep", pattern="readdef"),
        use("2", "Bash", command="rg -n f .; readdef f"),
        use("3", "Bash", command="sed -n 1p a.py"),
        use("4", "mcp__readdef__read", names=["f"]),
        use("5", "Bash", command="readdef g"),
        {"type": "result", "permission_denials": [{"tool_use_id": "5"}]},
    ]
    stream = "\n".join(json.dumps(event) for event in events)
    assert queries.steps(stream) == ["Grep", "readdef+rg", "Bash:sed", "readdef", "denied"]


def test_runs_that_ran_readdef_are_also_counted_apart():
    asked = [{"id": "a-1", "type": "returns", "typo": False}, {"id": "b-1", "type": "calls", "typo": True}]
    runs = [
        record("a-1", "without", 1000, 2, True),
        record("a-1", "with", 400, 1, True),
        record("a-1", "with", 900, 2, False, steps=["Grep", "Read"]),
        record("b-1", "without", 1000, 2, True),
        record("b-1", "with", 800, 3, True, steps=["Grep", "readdef", "Read"]),
        record("b-1", "near", 500, 1, True),
    ]
    summary = queries.summarize(asked, runs)
    assert summary["overall"]["questions"] == 2
    assert list(summary["arms"]) == ["near"]
    assert summary["arms"]["near"]["typo"]["ratios"]["weighted"]["mean"] == pytest.approx(0.5)
    with_runs = summary["readdef"]["with"]["overall"]
    assert with_runs["using"]["runs"] == [2, 3]
    assert with_runs["using"]["ratios"]["weighted"]["mean"] == pytest.approx((0.4 * 0.8) ** 0.5)
    assert with_runs["not_using"]["runs"] == [1, 3]
    assert with_runs["not_using"]["questions"] == 1
    assert with_runs["not_using"]["correct"] == {"without": [1, 1], "with": [0, 1]}
    assert with_runs["only"]["runs"] == [1, 3]
    assert with_runs["mixed"]["ratios"]["weighted"]["mean"] == pytest.approx(0.8)
    assert with_runs["around"] == {"before": {"Grep": 1}, "after": {"Read": 1}}
    assert summary["readdef"]["near"]["typo"]["only"]["runs"] == [1, 1]
    assert summary["readdef"]["with"]["types"]["returns"]["using"]["runs"] == [1, 2]


def texts(path):
    """The lines of text of a picture that charts.py drew, which has to parse as SVG."""
    root = ET.fromstring(path.read_text(encoding="utf-8"))  # noqa: S314 - drawn by the test
    return [element.text for element in root.iter("{http://www.w3.org/2000/svg}text")]


def test_without_results_the_pictures_drawn_from_them_are_left(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(charts, "ASSETS", tmp_path / "assets")
    monkeypatch.setattr(charts, "RESULTS", tmp_path / "results")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "benchmark.svg").write_text("as committed", encoding="utf-8")
    charts.main()
    drawn = sorted(path.name for path in (tmp_path / "assets").iterdir())
    assert drawn == ["agents.svg", "architecture.svg", "benchmark.svg"]
    assert (tmp_path / "assets" / "benchmark.svg").read_text(encoding="utf-8") == "as committed"
    for name in ("agents.svg", "architecture.svg"):
        assert texts(tmp_path / "assets" / name)
    left = "benchmark, completeness, cost, speed, speed-total, trace-edit, trace-large, trace-message, trace-one, "
    left += "trace-research, trace-several"
    assert f"left as they are: {left}" in capsys.readouterr().err


def test_the_chart_and_the_traces_are_drawn_from_the_results(tmp_path, monkeypatch, capsys):
    def block(cost, high):
        ratios = {"mean": 0.5, "interval": [0.4, 0.6]}
        return {
            "tasks": 4,
            "ratios": {"cost": {"mean": cost, "interval": [0.5, high]}}
            | dict.fromkeys(("turns", "tool_calls"), ratios),
        }

    summary = {"all": block(0.91, 0.98), "held-out": block(0.88, 0.97), "research": block(0.96, 1.06)}
    summary["edit"] = block(0.86, 0.94)

    def step(turn, tool, chars, asked, *, reads=(), hits=None, **more):
        return {
            "turn": turn,
            "tool": tool,
            "chars": chars,
            "asked": asked,
            "reads": list(reads),
            "hits": hits or {},
        } | more

    def run(steps, *, correct, written, read, output, cached, usd):
        tokens = {"input": 0, "cache_write_5m": 0, "cache_write_1h": written, "cache_read": read, "output": output}
        drawn = {"tokens": tokens, "first": {"cache_read": cached}, "usd": usd, "thinking": [1], "correct": correct}
        counts = {"turns": steps[-1]["turn"] + 1, "tool_calls": len(steps), "chars": sum(s["chars"] for s in steps)}
        return drawn | counts | {"answer_chars": 120, "steps": steps}

    lines = ["pkg/mod.py", 5, 14]
    change = {"file_path": "pkg/mod.py"}
    builtin = [
        step(1, "Grep", 100, {"pattern": "a|b"}, hits={"pkg/mod.py": [5], "pkg/other.py": [2]}),
        step(2, "Read", 300, {"file_path": "pkg/mod.py", "offset": 5, "limit": 10}, reads=[lines]),
        step(3, "Edit", 50, change, edited=["pkg/mod.py", 7, 1, 2]),
        step(4, "Bash", 10, {"command": "make test"}, failed=True, trouble=["No module named pip"]),
    ]
    by_name = step(1, "readdef", 900, {"names": ["first_name", "second_name"]}, reads=[lines])
    by_name |= {"found": {"first_name": [lines]}, "notes": ["not found: second_name"]}
    ours = [by_name, step(2, "Edit", 50, change, edited=["pkg/mod.py", 7, 0, 1])]
    # The run with readdef found 300,000 tokens less in the cache than a running agent has: they count as read.
    traced = {
        "without": run(
            builtin, correct=False, written=100_000, read=2_000_000, output=100_000, cached=500_000, usd=0.2
        ),
        "mcp": run(ours, correct=True, written=400_000, read=1_000_000, output=10_000, cached=200_000, usd=0.1),
    }
    repo = {"url": "https://example.org/owner/somewhere", "commit": "0123456789", "tag": "v1", "language": "python"}
    trace = {"task": "a", "kind": "edit", "tree": "somewhere", "group_size": 3, "runs": traced}
    trace |= {"repo": repo | {"files": 12, "code_files": 2, "code_lines": 50}, "prompt": "Do the `thing`."}
    trace |= {"rounds": 6, "right": {"without": 5, "mcp": 6}, "start": 500_000}
    trace |= {"files": {"pkg/mod.py": 40, "pkg/other.py": 10}}
    traces = {
        "versions": {"model_id": ["claude-haiku-5-5"], "claude": "2.0.0", "readdef": "0.1.0"},
        "date": "1-1-2026",
        "instructions_lines": 5,
        # an example of a way of asking, and one picked by hand
        "traces": [
            trace,
            trace | {"kind": "research", "use": "one"},
            trace | {"use": "large", "rank": 2, "tasks": 56, "cost_ratio": 0.54},
        ],
    }
    older, newest = tmp_path / "results" / "2026-01-01", tmp_path / "results" / "2026-01-02"
    for folder, shown in ((older, {"all": {}}), (newest, summary)):
        folder.mkdir(parents=True)
        (folder / "bench3.json").write_text(json.dumps({"summary": shown}), encoding="utf-8")
    (newest / "bench3-traces.json").write_text(json.dumps(traces), encoding="utf-8")
    monkeypatch.setattr(charts, "ASSETS", tmp_path / "assets")
    monkeypatch.setattr(charts, "RESULTS", tmp_path / "results")
    charts.main()
    chart = texts(tmp_path / "assets" / "benchmark.svg")
    assert {"0.91×", "0.88×", "0.96×", "0.86×"} <= set(chart)
    assert chart.count("no saving shown") == 1

    drawn = texts(tmp_path / "assets" / "trace-edit.svg")
    assert "A code change on somewhere: cost 58% lower with readdef" in drawn
    assert {"58% less", "€0.0843", "€0.0356", "as logged: €0.1873 → €0.0937", "1,300,000", "-58%"} <= set(drawn)
    assert {"right", "wrong", "thinking (its text is not recorded)", "900 chars"} <= set(drawn)
    assert {"a|b", "pkg/mod.py:5-14", "line 7 became 2 lines", "1 line added after line 6"} <= set(drawn)
    assert {"print 2 definitions by name", "first_name → pkg/mod.py lines 5-14", "second_name → not printed"} <= set(
        drawn
    )
    assert {"not found: second_name", "40 lines", "green: edit, step 3", "green: edit, step 2"} <= set(drawn)
    assert "nothing read around them, in 1 other file: pkg/other.py" in " ".join(drawn)
    assert drawn.count("answer (120 chars)") == 2
    example = texts(tmp_path / "assets" / "trace-one.svg")
    assert "One definition, a research question on somewhere: cost 58% lower with readdef" in example
    assert "nearest the group's median" in " ".join(example)
    large = texts(tmp_path / "assets" / "trace-large.svg")
    assert "A rare large saving, a code change on somewhere: cost 58% lower with readdef" in large
    said = " ".join(large)
    assert "nearest the group's median" not in said
    assert "0.54× that without, number 2 of 56 tasks by saving." in said
    assert "Calls after the edit: 1 without readdef and 0 with it" in said
    assert {"the call failed", "No module named pip"} <= set(large)
    left = "completeness, cost, speed, speed-total, trace-message, trace-research, trace-several"
    assert capsys.readouterr().err.strip().endswith(f"left as they are: {left}")

    traced["mcp"]["tokens"] = {}
    (newest / "bench3-traces.json").write_text(json.dumps(traces), encoding="utf-8")
    with pytest.raises(SystemExit, match="no token counts for a run of the task a"):
        charts.main()


def test_the_comparisons_with_other_tools_are_drawn_from_the_results(tmp_path, monkeypatch):
    def cell(size, whole, above):
        return {"bytes": size, "whole": whole, "printed_above": above}

    def sample(functions, above, **tools):
        return {"functions": functions, "with_text_above": above, "tools": tools}

    size = {
        "one": sample(10, 4, readdef=cell(100, 10, 4), cona=cell(50, 5, 0)),
        "two": sample(30, 6, readdef=cell(100, 29, 6), rg=cell(400, 30, None), sed160=cell(800, 30, None)),
    }
    speed = {
        language: {"file": {"readdef": {"median": time}}, "folder": {"readdef": {"median": 4 * time}}}
        for language, time in (("one", 0.01), ("two", 0.04))
    }
    speed["two"]["file"]["cona"] = speed["two"]["folder"]["cona"] = {"median": 0.005}
    speed["one"]["file"]["rg"] = speed["one"]["folder"]["rg"] = {"median": 0.002}

    def took(build, steady, changed=None, **more):
        return {"build": build, "steady": steady, "changed": steady if changed is None else changed, **more}

    # pitlane starts 3 s later than readdef MCP and saves 0.095 + 0.05 * 0.02 s on each further lookup; cona was timed
    # in the second language only, where readdef MCP is slower still.
    edit = {
        "one": {"readdef-mcp-stay": took(1, 0.1), "pitlane": took(4, 0.004, 0.024)},
        "two": {
            "readdef-mcp-stay": took(1, 0.1),
            "cona": took(2, 9),
            "cona-show": took(9, 0.01, twin_new=False),
        },
    }
    above = {
        "runs_without_readdef": 7,
        "by_tree": {"one": {}, "two": {}},
        "first_line_seen": {"functions": 8, "functions_with_all": 2},
        "body_read": {"functions": 5, "functions_with_all": 4},
    }

    def looked_up(size, calls, first):
        place = {"code": {"bytes": size, "calls": calls}, "call_bytes": 40, "first": {"code": first}}
        return {"file": place, "folder": place}

    def language(**tools):
        return {"summary": {"tools": list(tools)}, "rows": [{"tools": tools}]}

    # A lookup costs $0.45 per 1,000 for each 100 tokens of result, $10 for each call and $0.10 for the call text;
    # pitlane was measured in C only, so the totals are over C.
    headline = {
        "context": {
            "tools": {
                "readdef": {"blocks": {"readdef --agents": 1600}},
                "cona": {"mcp": {"tool_bytes": 4000, "instruction_bytes": 400}},
            }
        },
        "languages": {
            "c": language(
                readdef=looked_up(4000, 1, False),
                cona=looked_up(400, 2, True),
                pitlane=looked_up(400, 3, False),
                **{
                    "no tool: Grep, Read a window": looked_up(4000, 2, False),
                    "no tool: Grep, Read the file": looked_up(40000, 2, False),
                },
            ),
            "go": language(readdef=looked_up(4000, 1, False), cona=looked_up(400, 1, True)),
        },
    }
    folder = tmp_path / "results" / "2026-01-01"
    folder.mkdir(parents=True)
    read = {"languages": {"one": {"read": 0.001}}}
    files = (("size", size), ("above", above), ("speed", speed), ("read", read), ("edit", edit), ("headline", headline))
    for name, data in files:
        (folder / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(charts, "ASSETS", tmp_path / "assets")
    monkeypatch.setattr(charts, "RESULTS", tmp_path / "results")
    charts.main()

    drawn = texts(tmp_path / "assets" / "cost.svg")
    # 1,000 lookups and what their 50 sessions pay once, in a whole project; the named file's total beside it
    figures = {"$14.69 = 14.60 + 0.09", "$20.80 = 20.55 + 0.25", "$30.55 = 30.55 + 0.00", "$14.69", "1,100"}
    figures |= {"$24.60-65.10"}  # "rg, then a read": from windows of the file to the whole file
    assert figures <= set(drawn)
    assert drawn.count("—") == 1  # "rg, then a read" always takes a second call, so has no first-call figure
    assert "Found on the first call more often than by readdef: cona." in drawn
    assert "In a named file another tool's lookups cost less than readdef's in Go, by up to $4.05 per 1,000." in drawn
    assert any(line.startswith("1 functions in C, the languages") for line in drawn)

    drawn = texts(tmp_path / "assets" / "completeness.svg")
    # readdef: 39 of 40 functions and 10 of 10 comments; cona: half as much text, in one of the two languages
    figures = {"97.5 %", "100.0 %", "50.0 %", "0.0 %", "0.50×", "4.00-8.00×", "25-80 % ‡", "cona (1 languages)"}
    assert figures <= set(drawn)

    drawn = texts(tmp_path / "assets" / "speed.svg")
    assert {"20 ms", "80 ms", "cona (1 languages)"} <= set(drawn)  # the geometric means of 10 and 40 ms, 40 and 160
    assert drawn.count("5 ms") == 2
    both = {"rg only (1 languages)", "2 ms", "rg, then a read (1 languages)", "3 ms"}
    assert both <= set(drawn)  # the search, and the search with the read

    drawn = texts(tmp_path / "assets" / "speed-total.svg")
    # a total of N lookups is the first one and N - 1 more, 5 % of them right after an edit
    assert "1.7 min at 1,000 · 2 languages" in drawn
    assert {"rg, then a read", "3.0 s at 1,000 · 1 languages"} <= set(drawn)  # 1,000 times its search and read
    assert "rg only" not in drawn
    assert "9.0 s at 1,000 · 1 languages" in drawn  # pitlane
    assert "12 s at 1,000 · 1 languages" in drawn  # cona: the first lookup of `cona`, the later ones of `cona-show`
    assert "pitlane ahead of readdef MCP from 33 lookups" in drawn
    assert "cona show ahead of readdef MCP from 13 lookups" in drawn
    assert "In 1 of 1 languages cona did not show a new function that had the name of an older one." in drawn


def test_speed_readdef_without_an_earlier_results_folder_fails_clearly(tmp_path):
    options = SimpleNamespace(speed_readdef=tmp_path / "gone", readdef=tmp_path, only=None, set=[])
    with pytest.raises(SystemExit, match="not found"):
        run.speed_readdef(options)


def test_call_sites_are_summed_apart(tmp_path):
    asked = [{"id": "call-sites-1", "type": "call sites", "typo": False, "module": "pkg/"}]
    score = {"expected": 3, "found": 3, "missed": 0, "invented": 0, "misshapen": 0}
    short = score | {"found": 2, "missed": 1, "invented": 1}
    runs = [
        record("call-sites-1", "without", 1000, 2, False) | {"sites": short},
        record("call-sites-1", "without", 1000, 2, True) | {"sites": score},
        record("call-sites-1", "forced", 500, 1, True) | {"sites": score},
    ]
    summary = queries.summarize(asked, runs)
    assert summary["arms"]["forced"]["overall"]["sites"] == {
        "without": {"expected": 6, "found": 5, "missed": 1, "invented": 1, "misshapen": 0},
        "forced": {"expected": 3, "found": 3, "missed": 0, "invented": 0, "misshapen": 0},
    }
    assert summary["arms"]["forced"]["overall"]["correct"] == {"without": [1, 2], "forced": [1, 1]}


def test_a_side_not_asked_a_kind_of_question_has_no_figures_for_it():
    asked = [{"id": "returns-1", "type": "returns", "typo": False, "module": "a.py"}]
    runs = [
        record("returns-1", "without", 1000, 2, True),
        record("returns-1", "with", 500, 1, True),
        record("call-sites-1", "callers", 500, 1, True),
    ]
    assert "callers" not in queries.summarize(asked, runs)["arms"]


SOURCES = {
    "__init__.py": """\
from pyatv import connect_device
from .helpers import registry
from . import store


class Manager:
    async def disconnect_all(self, *names, force=False):
        pass

    def reload_entries(self):
        pass

    def connect_device(self):
        pass

    def setdefault(self):
        pass

    def only_in_one_file(self):
        only_in_one_file()
        only_in_one_file()
        only_in_one_file()


@store.register_listener("a")
def setup(manager, names, options):
    try:
        manager.disconnect_all(*names, force=True)
    except KeyError, ValueError:
        pass
    manager.disconnect_all(
        "a", "b", **options
    )
    registry.reload_entries()
    connect_device()
    options.setdefault("a", 1)
""",
    "store.py": """\
def register_listener(name):
    return name


async def stop(self, manager):
    await (manager
           .disconnect_all())
    manager.reload_entries()
    manager.reload_entries()
    connect_device()
    connect_device()
    manager.setdefault()
    manager.setdefault()
    register_listener(name="b")
    store.register_listener("c")
""",
}


def test_call_sites_of_a_function_of_the_folder():
    found = queries.site_questions(SOURCES, "pkg/thing/", "pkg.thing", 0)
    # Left out: reload_entries is called on an import from outside, connect_device is itself one, setdefault is a
    # method of dict, and only_in_one_file has no call in a second file.
    assert sorted(q["function"] for q in found) == ["disconnect_all", "register_listener"]
    assert [q["typo"] for q in found] == [False, True]
    assert [q["id"] for q in found] == ["call-sites-1", "call-sites-2"]
    expected = {q["function"]: q["expected"] for q in found}
    assert expected["disconnect_all"] == [
        ["__init__.py", 28, 1, ["force"]],
        ["__init__.py", 31, 2, ["**"]],
        ["store.py", 7, 0, []],  # the line of the name, not of the object before it
    ]
    assert expected["register_listener"] == [
        ["__init__.py", 25, 1, []],
        ["store.py", 14, 0, ["name"]],
        ["store.py", 15, 1, []],
    ]
    for q in found:
        assert f"`{q['asked']}`" in q["prompt"]
        assert (q["asked"] != q["function"]) == q["typo"]
    assert queries.site_questions(SOURCES, "pkg/thing/", "pkg.thing", 1)[0]["typo"]


RIGHT = "CALL: a.py:3 positional=1 keywords=-\nCALL: b.py:9 positional=0 keywords=x,y"


@pytest.mark.parametrize(
    ("final", "found", "missed", "invented", "misshapen"),
    [
        (RIGHT, 2, 0, 0, 0),
        (
            "Found two:\n- **CALL:** `/q/repo/b.py:9` positional=0 keywords=y, x\n1. CALL: a.py:3, positional=1, "
            "keywords=none",
            2,
            0,
            0,
            0,
        ),
        (RIGHT + "\n" + RIGHT, 2, 0, 0, 0),
        ("CALL: a.py:3 positional=2 keywords=-\nCALL: b.py:9 positional=0 keywords=x", 2, 0, 0, 2),
        ("CALL: a.py:3 positional=1 keywords=-\nCALL: a.py:4 positional=1 keywords=-", 1, 1, 1, 0),
        ("a.py:3 and b.py:9", 0, 2, 0, 0),
    ],
)
def test_scoring_of_call_sites(final, found, missed, invented, misshapen):
    expected = [["a.py", 3, 1, []], ["b.py", 9, 0, ["x", "y"]]]
    score = queries.scored_sites(expected, final)
    assert score == {"expected": 2, "found": found, "missed": missed, "invented": invented, "misshapen": misshapen}


def test_the_forced_side_is_told_of_no_tool_it_does_not_have():
    call = "import sys; sys.path.append(sys.argv.pop(1)); import readdef_start; sys.exit(readdef_start.mcp())"
    command = [sys.executable, "-I", "-B", "-c", call, str(queries.ROOT / "src"), "--agents"]
    text = subprocess.run(command, capture_output=True, text=True, check=True).stdout
    forced = queries.forced_agents(text)
    assert queries.TOOL in forced
    assert not re.search(r"\b(Read|Grep|Glob|Bash)\b", forced)
