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
    assert "left as they are: benchmark, trace-edit, trace-research" in capsys.readouterr().err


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
    runs = [
        {"task": "a", "arm": "without", "round": 2, "turns": 3, "tool_calls": 2, "usd": 0.004},
        {"task": "a", "arm": "mcp", "round": 5, "turns": 2, "tool_calls": 1, "usd": 0.001},
    ]
    read = {"reply": 1, "tool": "readdef", "arguments": ["first_name", "second_name"], "chars": 900}
    grep = {"reply": 1, "tool": "Grep", "arguments": ["a|b"], "chars": 100}
    traced = {
        "without": {"round": 2, "steps": [grep, grep | {"reply": 2, "tool": "Read"}]},
        "mcp": {"round": 5, "steps": [read]},
    }
    trace = {"task": "a", "kind": "research", "tree": "somewhere", "runs": traced}
    older, newest = tmp_path / "results" / "2026-01-01", tmp_path / "results" / "2026-01-02"
    for folder, shown in ((older, {"all": {}}), (newest, summary)):
        folder.mkdir(parents=True)
        (folder / "bench3.json").write_text(json.dumps({"summary": shown, "runs": runs}), encoding="utf-8")
    (newest / "bench3-traces.json").write_text(json.dumps({"traces": [trace]}), encoding="utf-8")
    monkeypatch.setattr(charts, "ASSETS", tmp_path / "assets")
    monkeypatch.setattr(charts, "RESULTS", tmp_path / "results")
    charts.main()
    chart = texts(tmp_path / "assets" / "benchmark.svg")
    assert {"0.91×", "0.88×", "0.96×", "0.86×"} <= set(chart)
    assert chart.count("no saving shown") == 1
    drawn = texts(tmp_path / "assets" / "trace-research.svg")
    assert "3 model turns · 2 tool calls · cost 1.00×" in drawn
    assert "2 model turns · 1 tool call · cost 0.25×" in drawn
    assert {"Grep", "Read", "readdef", "first_name", "second_name", "900 chars"} <= set(drawn)
    assert drawn.count("answer") == 2
    assert capsys.readouterr().err.strip().endswith("left as they are: trace-edit")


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
