#!/usr/bin/env python3
"""Ask a small model simple questions about one module, with and without readdef: `python3 benchmarks/queries.py`.

Needs Linux, Python 3.11, git, bubblewrap (bwrap), rg, ast-grep, the `claude` command signed in (or ANTHROPIC_API_KEY)
and network. It spends tokens of your account. The modules come from the pinned Python sample of repos.toml, fetched
into benchmarks/work/; the right answers are computed with `ast`. A second kind of question, "call sites", asks for
every call of a function in the .py files of a module's folder. Every run is kept in --raw, so a stopped call goes on
where it was. When all runs are there, it writes queries.json and versions.json to
benchmarks/results/<date>-<version>/. One uncounted run goes first, so that no counted run pays for writing the shared
system prompt to the API's cache.

Each run is `claude -p` in a bubblewrap box: the system folders read-only, a private /tmp, an empty HOME, the one
module (for call sites: the .py files of its folder) read-only, and of your files only the claude program and, without
a token in the environment, its login file. No settings, instruction files, hooks, memory or MCP servers of yours reach
it. It may search and read in its folder and call readdef, and nothing else: it cannot run the module. The box has
network, for the API. The two sides differ only in readdef on PATH and the text of `readdef --agents` as CLAUDE.md.

The side of --arm forced has no tool but the `read` tool of readdef's MCP server; its CLAUDE.md is the text of the
server's --agents without what points at Read and Grep (NOT_THERE). The side of --arm callers is asked only the
call-site questions; its CLAUDE.md has one line more, which names `readdef --callers` (CALLERS_LINE).
"""

import argparse
import ast
import builtins
import collections
import concurrent.futures
import functools
import hashlib
import json
import math
import os
import pathlib
import random
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import time
import tomllib
import warnings

import run

BENCH = pathlib.Path(__file__).resolve().parent
ROOT = BENCH.parent
ARMS = ("without", "with")
EXTRA = ("near", "mcp", "forced", "callers")  # sides of --arm, each held against "without" like "with"
SERVED = ("mcp", "forced")  # the sides that reach readdef through its MCP server
TOOL = "mcp__readdef__read"
# What the side callers is told on top of `readdef --agents`, for the experimental --callers.
CALLERS_LINE = "  - To list the calls of a function: `readdef --callers NAME PATH`."
# What the server's --agents says about tools that the side forced does not have.
NOT_THERE = (
    " instead of Read with line ranges",
    ", not Grep",
    "Use Read for an image or PDF, or a long file you need whole. ",
)
ROUNDS = 3
SIZES = ((150, 300), (600, 900), (1800, 2600))  # lines of the small, the medium and the large module
TIMEOUT = 300  # seconds per run
SKIPPED = ("do", "then", "else", "time", "timeout", "nice", "nohup", "command", "env", "exec", "xargs", "{")
QUIET = ("cd", "echo", "printf", "true", "false", ":", "for", "done", "if", "fi", "}", "test", "[")
WEIGHTS = {"input": 1.0, "cache_write_5m": 1.25, "cache_write_1h": 2.0, "cache_read": 0.1, "output": 5.0}
RATIOS = ("weighted", "output", "tool_calls")
FRAME = (
    "In the file `{module}` in the current folder: {question} The function name may be slightly misspelled: then "
    "take the function whose name is closest to it. Do not change or run the code. End your answer with one line "
    "`ANSWER: <value>`."
)
SITES_PER_FOLDER = 4  # call-site questions about one folder, at most
SITES_CALLS = (3, 15)  # calls a function of such a question has, in two files or more
SITES_FRAME = (
    "In the `.py` files of the current folder (not of subfolders): list every call of something named `{name}`, that "
    "is `{name}(...)` or `anything.{name}(...)`, whatever object it is called on. Definitions, imports and uses "
    "without parentheses, such as passing the name as a callback, are not calls. The function name may be slightly "
    "misspelled: then take the function defined in these files whose name is closest to it. Do not change or run the "
    "code. End your answer with one line per call, in exactly this form: "
    "`CALL: FILE:LINE positional=N keywords=NAMES`. FILE is the file's name, LINE the line on which the called name "
    "stands, N the number of positional arguments as written (`*a` counts as one), NAMES the names of the keyword "
    "arguments separated by commas, `**` for a `**a`, or `-` for none."
)
SITES_KEYS = ("expected", "found", "missed", "invented", "misshapen")
CALL_LINE = re.compile(
    r"(?m)^[\s>#*`\d.-]*CALL[*`]*\s*:[*`\s]*([\w./-]*?\.py)[*`]*\s*:\s*(\d+)[*`]*[\s,]+positional\s*=\s*(\d+)"
    r"[\s,]+keywords\s*=(.*)$"
)
# Python 3.14 allows `except A, B:`; in parentheses every Python of this script reads it, on the same lines.
BARE_EXCEPT = re.compile(r"(?m)^([ \t]*except\*? +)([\w.]+(?:, *[\w.]+)+):")
CONSTANT = re.compile(r"_*[A-Z][A-Z0-9_]+")
SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
BINDERS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.NamedExpr, ast.Global, ast.Nonlocal)


# The questions. Each takes a function's syntax tree and returns (preference, right answer), or None when the question
# about this function could be read in more than one way or would be trivial.


def body_nodes(function):
    """Every node of the function's body, in source order."""
    nodes = [node for statement in function.body for node in ast.walk(statement)]
    return sorted(nodes, key=lambda node: (getattr(node, "lineno", 0), getattr(node, "col_offset", 0)))


def nested(nodes):
    return any(isinstance(node, SCOPES) for node in nodes)


def parameters(function):
    args = function.args
    named = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
    return [arg.arg for arg in named if arg]


def last_name(node):
    """`c` of `a.b.c` and of `a.b.c(1)`, or None."""
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else None


def ask_variables(function):
    nodes = body_nodes(function)
    # What a reader may or may not count: names bound by other statements, and a parameter that is bound again.
    unclear = (*SCOPES, *BINDERS, ast.Import, ast.ImportFrom, ast.Match, ast.Delete)
    if any(isinstance(n, unclear) or (isinstance(n, ast.ExceptHandler) and n.name) for n in nodes):
        return None
    if any(isinstance(n, ast.AnnAssign) and n.value is None for n in nodes):
        return None
    names = {n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    if len(names) < 3 or "_" in names or names & set(parameters(function)):
        return None
    return 0, len(names)


def ask_constant(function):
    nodes = body_nodes(function)
    if nested(nodes):
        return None
    found = []
    for node in nodes:
        name = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else None
        if name and CONSTANT.fullmatch(name):
            # An attribute's name ends where the attribute does.
            found.append((node.end_lineno, node.end_col_offset, name))
    names = [name for *_, name in sorted(found)]
    # The first one is also the first for a reader who counts only names with a `_` inside.
    usual = [name for name in names if "_" in name and not name.startswith("_")]
    if not usual or names[0] != usual[0] or len(set(names)) < 2:
        return None
    return 0, names[0]


def ask_defaults(function):
    args = function.args
    positional = [*args.posonlyargs, *args.args]
    given = [arg.arg for arg in positional[len(positional) - len(args.defaults) :]]
    given += [arg.arg for arg, default in zip(args.kwonlyargs, args.kw_defaults, strict=True) if default]
    others = set(parameters(function)) - set(given) - {"self", "cls"}
    if not given or not others:
        return None
    return min(len(given), 2), sorted(given)


def ask_returns(function):
    nodes = body_nodes(function)
    count = sum(isinstance(n, ast.Return) for n in nodes)
    return None if nested(nodes) or count < 2 else (min(count, 3), count)


def ask_calls(function):
    nodes = body_nodes(function)
    if nested(nodes):
        return None
    names = [last_name(n) for n in nodes if isinstance(n, ast.Call)]
    if None in names or not 4 <= len(set(names)) <= 12:
        return None
    return 0, sorted(set(names))


def ask_decorators(function):
    names = [last_name(decorator) for decorator in function.decorator_list]
    if not names or None in names:
        return None
    return min(len(set(names)), 2), sorted(set(names))


def ask_raises(function):
    nodes = body_nodes(function)
    raised = [n.exc for n in nodes if isinstance(n, ast.Raise)]
    if nested(nodes) or not raised:
        return None
    names = [last_name(exc) if exc else None for exc in raised]
    # A bare `raise`, and `raise error` with a variable, name no class.
    if not names[0] or not names[0][0].isupper():
        return None
    return len({name for name in names if name}), names[0]


def ask_awaits(function):
    nodes = body_nodes(function)
    if nested(nodes) or any(isinstance(n, (ast.AsyncFor, ast.AsyncWith, ast.comprehension)) for n in nodes):
        return None
    count = sum(isinstance(n, ast.Await) for n in nodes)
    return None if count < 2 else (min(count, 3), count)


# type: (how the answer is compared, the function that computes it, the question)
TYPES = {
    "variables": (
        "number",
        ask_variables,
        "how many distinct local variables does the body of the function `{name}` assign? A variable is a plain name "
        "that the body binds with `=`, `+=` and the like, `name: type = value`, a `for` target or `with ... as`, "
        "tuple unpacking included. Count each name once. Parameters, attributes such as `self.x` and items such as "
        "`d[k]` are not variables. Answer with a number.",
    ),
    "first constant": (
        "name",
        ask_constant,
        "what is the first constant in the body of the function `{name}`? A constant is a name, or an attribute name, "
        "written in capital letters, digits and `_` only, such as `MAX_SIZE`; for `a.MAX_SIZE` it is `MAX_SIZE`. "
        "First means first in the source text of the body; the signature, decorators, comments and strings do not "
        "count. Answer with the name.",
    ),
    "defaults": (
        "names",
        ask_defaults,
        "which parameters of the function `{name}` have a default value in its signature? Answer with their names, "
        "separated by commas.",
    ),
    "returns": (
        "number",
        ask_returns,
        "how many `return` statements does the function `{name}` contain? A bare `return` counts too. Answer with a "
        "number.",
    ),
    "calls": (
        "names",
        ask_calls,
        "what does the body of the function `{name}` call? Count every call, also of a class or a method, by its last "
        "name only: for `a.b.c(1)` that is `c`. Answer with each name once, separated by commas.",
    ),
    "decorators": (
        "names",
        ask_decorators,
        "which decorators does the function `{name}` have? Answer with their names without `@` and arguments, "
        "separated by commas; for `@a.b(1)` that is `b`.",
    ),
    "first raise": (
        "name",
        ask_raises,
        "which exception class does the first `raise` statement in the function `{name}` raise, first in the order of "
        "the source text? Answer with the class name only, without module or arguments.",
    ),
    "awaits": (
        "number",
        ask_awaits,
        "how many `await` expressions does the function `{name}` contain? Answer with a number.",
    ),
}


def distance(a, b):
    """Edits from `a` to `b`: a letter added, dropped or changed, or two neighbours swapped."""
    rows = [list(range(len(b) + 1))]
    for i in range(1, len(a) + 1):
        row = [i]
        for j in range(1, len(b) + 1):
            cost = min(rows[-1][j] + 1, row[-1] + 1, rows[-1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cost = min(cost, rows[-2][j - 2] + 1)
            row.append(cost)
        rows.append(row)
    return rows[-1][-1]


def misspelled(name, names, source, rng):
    """`name` with one typo that the source does not hold and that only `name` is near, or None."""
    edits = []
    for i in range(1, len(name) - 2):
        if name[i] != name[i + 1] and "_" not in name[i : i + 2]:
            edits.append(name[:i] + name[i + 1] + name[i] + name[i + 2 :])
        if name[i] != "_":
            edits += [name[:i] + name[i + 1 :], name[: i + 1] + name[i:]]
    rng.shuffle(edits)
    for edit in edits:
        others = (other for other in names if other != name)
        if edit not in source and distance(edit, name) == 1 and all(distance(edit, other) >= 3 for other in others):
            return edit
    return None


def questions(source, module, index):
    """One question of each type about `source`, the `index`th module; None when a type finds no function."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        tree = ast.parse(source)
    functions = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    times = collections.Counter(function.name for function in functions)
    single = sorted(
        (f for f in functions if times[f.name] == 1 and len(f.name) >= 8 and not f.name.startswith("__")),
        key=lambda f: f.lineno,
    )
    found, used = [], set()
    for number, (kind, (compare, ask, text)) in enumerate(TYPES.items()):
        rng = random.Random(f"7/{module}/{kind}")
        typo = (number + index) % 2 == 1  # every other question, the other way round in the next module
        candidates = []
        for function in single:
            answer = ask(function)
            if answer is None:
                continue
            asked = misspelled(function.name, times, source, rng) if typo else function.name
            if asked:
                # A function that no other question is about, then the preference of the question.
                candidates.append(((function.name not in used, answer[0]), function.name, asked, answer[1]))
        if not candidates:
            return None
        best = max(candidate[0] for candidate in candidates)
        _, name, asked, expected = rng.choice([c for c in candidates if c[0] == best])
        used.add(name)
        found.append(
            {
                "id": f"{kind.replace(' ', '-')}-{index + 1}",
                "type": kind,
                "module": module,
                "typo": typo,
                "function": name,
                "asked": asked,
                "compare": compare,
                "expected": expected,
                "prompt": FRAME.format(module=pathlib.PurePath(module).name, question=text.format(name=asked)),
            }
        )
    return found


def answer_of(final):
    """The value of the last `ANSWER:` line, or None."""
    found = re.findall(r"(?m)^[\s>#*`]*ANSWER[*`]*\s*:(.*)$", final)
    return found[-1].strip(" \t*`") if found else None


def correct(compare, expected, final):
    value = answer_of(final)
    if value is None:
        return False
    if compare == "number":
        return value.rstrip(".") == str(expected)

    def name(text):
        return re.sub(r"\(.*", "", text.strip(" \t*`'\".[]")).lstrip("@").rsplit(".", 1)[-1]

    if compare == "name":
        return name(value) == expected
    count = 1
    while count:  # arguments, which may hold commas
        value, count = re.subn(r"\([^()]*\)", "", value)
    return {name(part) for part in value.split(",")} - {""} == set(expected)


# The call-site questions: every call of one function in the .py files of one folder.


def outside_imports(trees, package):
    """Names that the files of the folder `package` bind by an import from outside it."""
    own = {pathlib.PurePath(name).stem for name in trees}
    nodes = [node for tree in trees.values() for node in ast.walk(tree)]
    defined = {n.name for n in nodes if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    outside = set()
    for node in nodes:
        if isinstance(node, ast.Import):
            outside |= {alias.asname or alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if (node.level == 1 and not module) or (not node.level and module == package):  # from . import x
                outside |= {a.asname or a.name for a in node.names if a.name not in own | defined}
                continue
            inside = module in own if node.level == 1 else not node.level and module.startswith(f"{package}.")
            if not (inside and module.removeprefix(f"{package}.") in own):
                outside |= {alias.asname or alias.name for alias in node.names}
    return outside


def receiver(call):
    """`a` of `a.b.c()`; None for a bare name and for a call on the result of an expression."""
    node = call.func
    if not isinstance(node, ast.Attribute):
        return None
    while isinstance(node, ast.Attribute):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def shape(file, call):
    """[file, line of the called name, number of positional arguments, keyword names]."""
    return [file, call.func.end_lineno, len(call.args), sorted(keyword.arg or "**" for keyword in call.keywords)]


def site_questions(sources, folder, package, first):
    """Up to SITES_PER_FOLDER questions about the folder `folder` with the files `sources` {name: text}.

    A function asked for is defined once in the folder, is no name of a builtin or of one of its types, is called
    SITES_CALLS times in two files or more, and neither its name nor the object of any such call comes from an import
    from outside the folder: so the calls are calls of this function. Every other question has a typo; `first` is the
    number of call-site questions before these.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        trees = {name: ast.parse(BARE_EXCEPT.sub(r"\1(\2):", text)) for name, text in sorted(sources.items())}
    kinds = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    defined = collections.Counter(n.name for t in trees.values() for n in ast.walk(t) if isinstance(n, kinds))
    functions = {n.name for t in trees.values() for n in ast.walk(t) if isinstance(n, kinds[:2])}
    calls = collections.defaultdict(list)
    for file, tree in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and last_name(node) in functions:
                calls[last_name(node)].append((file, node))
    outside = outside_imports(trees, package)
    common = set(dir(builtins)).union(*(dir(kind) for kind in (str, bytes, list, dict, set, tuple)))
    names = sorted(
        name
        for name, found in calls.items()
        if defined[name] == 1
        and len(name) >= 8
        and not name.startswith("__")
        and name not in common | outside
        and SITES_CALLS[0] <= len(found) <= SITES_CALLS[1]
        and len({file for file, _ in found}) > 1
        and not any(receiver(node) in outside for _, node in found)
    )
    rng = random.Random(f"11/{folder}")
    rng.shuffle(names)
    asked = []
    for name in names:
        number = first + len(asked)
        typo = number % 2 == 1
        written = misspelled(name, defined, "\n".join(sources.values()), rng) if typo else name
        if not written or len(asked) == SITES_PER_FOLDER:
            continue
        expected = sorted(shape(file, node) for file, node in calls[name])
        asked.append(
            {
                "id": f"call-sites-{number + 1}",
                "type": "call sites",
                "module": folder,
                "typo": typo,
                "function": name,
                "asked": written,
                "compare": "sites",
                "expected": expected,
                "prompt": SITES_FRAME.format(name=written),
                "calls": len(expected),
            }
        )
    return asked


def scored_sites(expected, final):
    """How many of the expected calls, by file and line, the answer's CALL lines find and miss, how many places they
    list that hold no such call, and how many found places get another shape of arguments.
    """
    wanted, listed = collections.defaultdict(set), collections.defaultdict(set)
    for file, line, positional, keywords in expected:
        wanted[file, line].add((positional, tuple(keywords)))
    for file, line, positional, keywords in CALL_LINE.findall(final):
        names = {word for word in re.split(r"[\s,`'\[\]()]+", keywords) if word not in ("", "-", "none", "None")}
        listed[pathlib.PurePath(file).name, int(line)].add((int(positional), tuple(sorted(names))))
    found = wanted.keys() & listed.keys()
    return {
        "expected": len(wanted),
        "found": len(found),
        "missed": len(wanted) - len(found),
        "invented": len(listed) - len(found),
        "misshapen": sum(wanted[place] != listed[place] for place in found),
    }


# The runs.


def offered(stream):
    """The tools that claude's first event says the model has."""
    for line in stream.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            return sorted(event.get("tools") or [])
    return []


def parsed(stream):
    """What one run's `--output-format stream-json` says: tokens, tool calls, the final answer."""
    record = {"tokens": None, "final": "", "error": "no result", "model": [], "tool_calls": 0, "denied": 0, "tools": {}}
    calls = {}
    for line in stream.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "assistant":
            for block in event["message"].get("content", []):
                if block.get("type") == "tool_use":
                    calls[block["id"]] = block["name"]
        elif event.get("type") == "result":
            record["error"] = None if event.get("subtype") == "success" and not event.get("is_error") else "failed"
            record["final"] = event.get("result") or ""
            record["denied"] = len(event.get("permission_denials") or [])
            usage = event.get("usage") or {}
            hour = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
            models = event.get("modelUsage") or {}
            total = {
                key: sum(model.get(field) or 0 for model in models.values())
                for key, field in (
                    ("input", "inputTokens"),
                    ("cache_read", "cacheReadInputTokens"),
                    ("output", "outputTokens"),
                )
            }
            written = sum(model.get("cacheCreationInputTokens") or 0 for model in models.values())
            total["cache_write_1h"], total["cache_write_5m"] = min(hour, written), written - min(hour, written)
            if any(total.values()):
                total["weighted"] = round(sum(total[key] * weight for key, weight in WEIGHTS.items()))
                record["tokens"] = total
            record["model"] = sorted(models)
    record["tools"] = dict(collections.Counter(calls.values()))
    record["tool_calls"] = len(calls)
    return record


def programs(command):
    """The programs a shell command runs, without cd, echo and the like and without those that filter a pipe."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars="();<>|&\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    try:
        tokens = list(lexer)
    except ValueError:  # an unclosed quote
        return ["?"]
    found, words, piped = [], [], False
    for token in [*tokens, ";"]:
        if set(token) - set(";|&()\n"):  # a word or a redirection
            words.append(token)
            continue
        filters = piped
        while words and (words[0] in SKIPPED or re.match(r"\w+=|-|\d+$", words[0])):
            filters = filters and words[0] != "xargs"  # xargs runs a program on what the pipe names
            words = words[1:]
        name = words[0].rsplit("/", 1)[-1] if words else ""
        if name and not filters and name not in QUIET and not name.startswith("#"):
            found.append(name)
        words, piped = [], token.strip("\n") in ("|", "|&")
    return found


def step(name, arguments):
    """One tool call as a word: the tool; for Bash its programs; "readdef" first when it ran readdef."""
    if name == TOOL:
        return "readdef"
    if name != "Bash":
        return name
    found = set(programs(arguments.get("command") or ""))
    others = "+".join(sorted(found - {"readdef"}))
    if "readdef" in found:
        return f"readdef+{others}" if others else "readdef"
    return f"Bash:{others}"


def steps(stream):
    """The tool calls of one run in their order; a call that was denied ran nothing."""
    calls, denied = {}, set()
    for line in stream.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "assistant":
            for block in event["message"].get("content", []):
                if block.get("type") == "tool_use":
                    calls[block["id"]] = step(block["name"], block.get("input") or {})
        elif event.get("type") == "result":
            denied = {denial.get("tool_use_id") for denial in event.get("permission_denials") or []}
    return ["denied" if ident in denied else label for ident, label in calls.items()]


def ran_readdef(record):
    return any(label.startswith("readdef") for label in record["steps"])


def login_file():
    return pathlib.Path(os.environ.get("CLAUDE_CONFIG_DIR") or pathlib.Path.home() / ".claude") / ".credentials.json"


def box(folder, command, mounts=()):
    """`command` in bubblewrap: the system read-only, a private /tmp, HOME and the module's folder under /q."""
    args = ["bwrap", "--unshare-pid", "--die-with-parent", "--new-session"]
    for name in ("/usr", "/etc", "/bin", "/sbin", "/lib", "/lib32", "/lib64"):
        if os.path.islink(name):
            args += ["--symlink", os.readlink(name), name]
        elif os.path.isdir(name):
            args += ["--ro-bind", name, name]
    resolver = pathlib.Path("/etc/resolv.conf").resolve()
    if resolver.is_file() and not resolver.is_relative_to("/etc"):
        args += ["--ro-bind", str(resolver), str(resolver)]
    args += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    # The same paths in every run, so that the model sees no difference between runs or sides.
    args += ["--bind", str(folder / "home"), "/q/home", "--ro-bind", str(folder / "repo"), "/q/repo", *mounts]
    return [*args, "--remount-ro", "/", "--chdir", "/q/repo", "--", *command]


def environment(arm):
    env = {key: os.environ[key] for key in ("LANG", "LC_ALL", "TERM") if key in os.environ}
    path = "/usr/local/bin:/usr/bin:/bin"
    tools = f"/opt/tools:{path}"
    path = {"with": tools, "near": f"/opt/near:{tools}", "callers": tools}.get(arm, path)
    env |= {"PATH": path, "HOME": "/q/home", "SHELL": "/bin/bash"}
    env |= {"PYTHONDONTWRITEBYTECODE": "1", "ENABLE_TOOL_SEARCH": "false"}
    env |= {"DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
    env |= {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}
    return env


# Both are written into a run's folder and bound into its box.
NEAR = """#!/bin/sh
for arg; do [ "$arg" = -e ] && exec /opt/tools/readdef "$@"; done
exec /opt/tools/readdef --near "$@"
"""
SERVER = """#!/usr/bin/python3 -IB
import sys

sys.path.append("/opt/mcp")
from readdef_start import mcp

sys.exit(mcp())
"""


def script(folder, name, content):
    """The arguments of bwrap that put the program `content` at /opt/`name`."""
    path = folder / "opt" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(0o755)
    return ["--ro-bind", str(path), f"/opt/{name}"]


def mounts_of(setup, arm, folder):
    """What the box of the side `arm` holds beyond the system."""
    if arm == "with":
        return tool_mounts(setup)
    if arm == "callers":
        return tool_mounts(setup | {"readdef": setup["callers_readdef"]})
    if arm == "near":  # the same, with a readdef before it on PATH that adds --near
        return [*tool_mounts(setup), *script(folder, "near/readdef", NEAR)]
    if arm in SERVED:  # the same files in a folder that only the server has on PATH
        sources = {name: setup["readdef"] / name for name in ("readdef_mcp.py", "readdef_start.py")}
        mounts = [part for name, path in sources.items() for part in ("--ro-bind", str(path), f"/opt/mcp/{name}")]
        return [*tool_mounts(setup, "/opt/mcp"), *mounts, *script(folder, "mcp/readdef-mcp", SERVER)]
    return []


def server_config():
    env = {"PATH": "/opt/mcp:/usr/local/bin:/usr/bin:/bin"}
    return json.dumps({"mcpServers": {"readdef": {"type": "stdio", "command": "/opt/mcp/readdef-mcp", "env": env}}})


def command_files(folder):
    """The start file `readdef` in `folder` and the modules that it imports."""
    served = ("readdef_mcp.py", "readdef_start.py")
    return [folder / "readdef", *sorted(path for path in folder.glob("readdef_*.py") if path.name not in served)]


def tool_mounts(setup, at="/opt/tools"):
    """readdef and the ast-grep it starts, for the sides that have them."""
    sources = {path.name: path for path in command_files(setup["readdef"])} | {"ast-grep": setup["ast_grep"]}
    return [part for name, path in sources.items() for part in ("--ro-bind", str(path), f"{at}/{name}")]


def seen(setup, question, arm, record, transcript):
    """`record` with what its transcript says: the calls made, the tools the model had, for call sites the score."""
    stream = transcript.read_text(errors="replace")
    tools = offered(stream)
    if arm == "forced" and tools != [TOOL]:
        sys.exit(f"a run of the side forced had other tools than readdef's: {tools}; see {transcript}")
    if question["compare"] == "sites":
        score = scored_sites(question["expected"], parsed(stream)["final"])
        wrong = score["missed"] + score["invented"] + score["misshapen"]
        record = record | {"sites": score, "correct": not record["error"] and not wrong}
    return record | {"steps": steps(stream), "offered": tools}


def one(setup, question, arm, rnd):
    """One run, kept in the raw folder; None when the API never answered, so that the next call repeats it."""
    kept = setup["raw"] / f"{question['id']}-{arm}-{rnd}.json"
    transcript = setup["raw"] / f"{kept.stem}.jsonl"
    if kept.exists():
        return seen(setup, question, arm, json.loads(kept.read_text()), transcript)
    folder = setup["tmp"] / secrets.token_hex(4)
    (folder / "repo").mkdir(parents=True)
    (folder / "home" / ".claude").mkdir(parents=True)
    for source in setup["files"][question["module"]]:
        shutil.copyfile(source, folder / "repo" / source.name)
    if arm != "without":
        own = {"mcp": "agents_mcp", "forced": "agents_forced", "callers": "agents_callers"}
        agents = setup[own.get(arm, "agents")]
        (folder / "home" / ".claude" / "CLAUDE.md").write_text(agents)
    env, mounts = environment(arm), mounts_of(setup, arm, folder)
    token = {key: os.environ[key] for key in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN") if os.environ.get(key)}
    env |= token
    # shortcut: the login is inside the box, where only Claude Code's permission rules keep the model from it; give the
    # box no login (a proxy that adds it) before running questions about code that is not trusted.
    if not token:  # writable, never read here: the CLI renews the login in this file
        mounts += ["--bind", str(login_file()), "/q/home/.claude/.credentials.json"]
    mounts += ["--ro-bind", str(setup["claude"]), "/opt/cli/claude"]
    # A first message that no earlier run sent: each run pays for writing it to the API's cache, as a new session does.
    prompt = f"(Run {secrets.token_hex(4)}.) {question['prompt']}"
    command = ["/opt/cli/claude", "-p", prompt, "--model", setup["model"]]
    command += ["--output-format", "stream-json", "--verbose", "--strict-mcp-config", "--permission-mode", "dontAsk"]
    # Claude Code allows reading and read-only commands inside the folder by itself; readdef is all that is added.
    built_in = "" if arm == "forced" else "Read,Grep,Glob,Bash"
    command += ["--tools", built_in, "--allowedTools", TOOL if arm in SERVED else "Bash(readdef *)"]
    command += ["--disallowedTools", "Bash(*credentials*)", "Bash(*.claude*)"]
    if arm in SERVED:
        command += ["--mcp-config", server_config()]
    started, timed_out = time.monotonic(), False
    with open(transcript, "w") as stream:
        try:
            subprocess.run(
                box(folder, command, mounts),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                timeout=TIMEOUT,
                check=False,
            )
        except subprocess.TimeoutExpired:
            timed_out = True
    seconds = round(time.monotonic() - started, 1)
    stranded = [p for p in (folder / "home" / ".claude").glob(".credentials.json?*") if p.stat().st_size]
    if stranded:
        sys.exit(f"claude could not write its renewed login back: move {stranded[0]} over {login_file()}")
    shutil.rmtree(folder)
    record = parsed(transcript.read_text(errors="replace"))
    final = record.pop("final")
    record |= {"question": question["id"], "arm": arm, "round": rnd, "seconds": seconds, "timeout": timed_out}
    record["correct"] = not record["error"] and correct(question["compare"], question["expected"], final)
    if record["tokens"] is None and not timed_out:
        return None
    kept.write_text(json.dumps(record, indent=1) + "\n")
    return seen(setup, question, arm, record, transcript)


def warm_up(setup, question, arm):
    """One run that is not counted: it puts the system prompt of the side `arm` into the API's cache. The sides
    without, with and near have the same one; the tools of mcp and of forced make each of theirs another.
    """
    folder = setup["tmp"] / "warm-up"
    folder.mkdir(parents=True, exist_ok=True)
    one(setup | {"raw": folder}, question, arm, 0)
    shutil.rmtree(folder)


# The summary.


def interval(logs):
    """A 95 % bootstrap interval of the geometric mean, over the questions."""
    rng = random.Random(7)
    means = sorted(sum(rng.choices(logs, k=len(logs))) / len(logs) for _ in range(10000))
    return [math.exp(means[250]), math.exp(means[9749])]


def group(asked, runs, arm="with"):
    """Ratios of the side `arm` over without, right answers and failures over the questions `asked`."""
    arms = ("without", arm)
    by = {(side, q["id"]): [] for side in arms for q in asked}
    for record in runs:
        if (record["arm"], record["question"]) in by:
            by[record["arm"], record["question"]].append(record)

    def mean(side, question, key):
        found = [
            r["tool_calls"] if key == "tool_calls" else r["tokens"][key] for r in by[side, question] if r["tokens"]
        ]
        return sum(found) / len(found) if found else 0

    out = {"questions": len(asked), "ratios": {}, "mean": {}, "correct": {}, "timeouts": {}, "errors": {}, "denied": {}}
    if any("sites" in record for records in by.values() for record in records):  # over all their runs
        out["sites"] = {
            side: {key: sum(r["sites"][key] for q in asked for r in by[side, q["id"]]) for key in SITES_KEYS}
            for side in arms
        }
    for key in RATIOS:
        pairs = [(mean(arm, q["id"], key), mean("without", q["id"], key)) for q in asked]
        logs = [math.log(a / b) for a, b in pairs if a and b]
        if logs:
            values = [math.exp(value) for value in logs]
            out["ratios"][key] = {
                "mean": math.exp(sum(logs) / len(logs)),
                "min": min(values),
                "max": max(values),
                "interval": interval(logs),
                "questions": len(logs),
            }
    for side in arms:
        found = [r for q in asked for r in by[side, q["id"]]]
        out["correct"][side] = [sum(r["correct"] for r in found), len(found)]
        out["mean"][side] = {key: sum(mean(side, q["id"], key) for q in asked) / max(len(asked), 1) for key in RATIOS}
        out["timeouts"][side] = sum(r["timeout"] for r in found)
        out["errors"][side] = sum(bool(r["error"]) and not r["timeout"] for r in found)
        out["denied"][side] = sum(r["denied"] for r in found)
    return out


def part(asked, runs, arm, keep):
    """group() over only the runs of `arm` that `keep` takes, against without in the same questions; "runs" is how
    many of the side's runs those are.
    """
    own = [r for r in runs if r["arm"] == arm and r["question"] in {q["id"] for q in asked}]
    kept = [r for r in own if keep(r)]
    some = [q for q in asked if any(r["question"] == q["id"] for r in kept)]
    out = group(some, [*kept, *(r for r in runs if r["arm"] == "without")], arm)
    return out | {"runs": [len(kept), len(own)]}


def only_readdef(record):
    return bool(record["steps"]) and all(label == "readdef" for label in record["steps"])


def parts(asked, runs, arm):
    """The side `arm` by whether a run ran readdef, which the model chose by itself, and what else such runs called."""
    out = {
        "using": part(asked, runs, arm, ran_readdef),
        "not_using": part(asked, runs, arm, lambda r: not ran_readdef(r)),
        "only": part(asked, runs, arm, only_readdef),
        "mixed": part(asked, runs, arm, lambda r: ran_readdef(r) and not only_readdef(r)),
    }
    around = {"before": collections.Counter(), "after": collections.Counter()}
    for record in runs:
        if record["arm"] != arm or record["question"] not in {q["id"] for q in asked} or not ran_readdef(record):
            continue
        side = "before"
        for label in record["steps"]:
            if label.startswith("readdef"):
                side = "after"
                label = label.removeprefix("readdef").removeprefix("+")  # what the same call ran besides
                label = label and f"with readdef in one call: {label}"
            if label:
                around[side][label] += 1
    return out | {"around": {side: dict(counts.most_common()) for side, counts in around.items()}}


def split(asked):
    """The questions as the summary takes them apart."""
    kinds = dict.fromkeys(q["type"] for q in asked)
    named = {"overall": asked, "typo": [q for q in asked if q["typo"]], "exact": [q for q in asked if not q["typo"]]}
    return named, {kind: [q for q in asked if q["type"] == kind] for kind in kinds}


def summarize(asked, runs):
    """The side with readdef at the top; under "arms" the sides of --arm; under "readdef" each side by ran_readdef()."""
    named, kinds = split(asked)

    def table(figures):
        out = {name: figures(questions) for name, questions in named.items()}
        return out | {"types": {kind: figures(questions) for kind, questions in kinds.items()}}

    out = table(lambda questions: group(questions, runs))
    out["arms"], out["readdef"] = {}, {}
    for arm in ("with", *EXTRA):
        if not any(r["arm"] == arm and r["question"] in {q["id"] for q in asked} for r in runs):
            continue
        if arm == "near":  # asked only where a name has a typo
            out["arms"][arm] = {"typo": group(named["typo"], runs, arm)}
            out["readdef"][arm] = {"typo": parts(named["typo"], runs, arm)}
            continue
        if arm != "with":
            out["arms"][arm] = table(lambda questions, arm=arm: group(questions, runs, arm))
        out["readdef"][arm] = table(lambda questions, arm=arm: parts(questions, runs, arm))
    return out


# Putting it together.


def modules(config):
    """The three modules and their questions: per size the first, in a fixed order, that every type fits; then the
    call-site questions about their folders. The first value holds the files of each module and folder.
    """
    sample = config["samples"]["python"]
    for repo in sample["repos"]:
        if not (run.WORK / "repos" / repo / "pyproject.toml").is_file():
            run.fetch(repo, config["repos"][repo])
    listed = sorted(file for file in run.listing(sample) if file.split("/")[1] == "homeassistant")
    random.Random(7).shuffle(listed)
    files, asked = {}, []
    for index, (low, high) in enumerate(SIZES):
        for file in listed:
            path = run.WORK / "repos" / file
            if file in files or path.is_symlink():
                continue
            try:
                source = path.read_text()
                lines = source.count("\n")
                found = questions(source, file, index) if low <= lines <= high else None
            except (SyntaxError, UnicodeDecodeError):  # newer syntax than this Python reads
                continue
            if found:
                files[file] = [path]
                asked += [question | {"lines": lines} for question in found]
                break
        else:
            sys.exit(f"no module of {low} to {high} lines fits every question")
    sites = []
    for module in list(files):
        folder = module.rsplit("/", 1)[0] + "/"
        here = (f for f in run.listing(sample) if f.endswith(".py") and f == folder + pathlib.PurePath(f).name)
        paths = sorted(path for path in (run.WORK / "repos" / f for f in here) if not path.is_symlink())
        sources = {path.name: path.read_text() for path in paths}
        package = ".".join(folder.strip("/").split("/")[1:])
        found = site_questions(sources, folder, package, len(sites))
        files[folder] = paths
        sites += [q | {"lines": sum(text.count("\n") for text in sources.values())} for q in found]
    return files, asked, sites


def output(*command):
    return subprocess.run([str(c) for c in command], capture_output=True, text=True, check=True).stdout.strip()


def digest(*parts):
    return hashlib.sha256(b"\0".join(parts)).hexdigest()[:12]


def forced_agents(text):
    for part in NOT_THERE:
        if part not in text:
            sys.exit(f"the server's --agents no longer holds {part!r}: see NOT_THERE")
        text = text.replace(part, "")
    return text


def base_setup(options):
    """What every run needs, whatever it asks: the programs, readdef, its instructions and the versions."""
    for program in ("bwrap", "rg", "git"):
        if not shutil.which(program):
            sys.exit(f"{program} is not on PATH")
    claude, ast_grep = shutil.which(options.claude), shutil.which(options.ast_grep)
    if not claude or not ast_grep:
        sys.exit("claude or ast-grep not found: see --claude and --ast-grep")
    if os.path.isdir("/etc/claude-code"):
        sys.exit("/etc/claude-code holds managed settings, which would reach every run")
    readdef = pathlib.Path(options.readdef).resolve()
    raw = pathlib.Path(options.raw).resolve()
    setup = {
        "raw": raw,
        "tmp": pathlib.Path(options.tmp).resolve() if options.tmp else raw / "tmp",
        "model": options.model,
        "claude": pathlib.Path(claude).resolve(),
        "ast_grep": pathlib.Path(ast_grep).resolve(),
        "readdef": readdef,
        "agents": output(sys.executable, "-I", "-B", readdef / "readdef", "--agents") + "\n",
    }
    if set(SERVED) & set(options.arm or []):
        call = "import sys; sys.path.append(sys.argv.pop(1)); import readdef_start; sys.exit(readdef_start.mcp())"
        setup["agents_mcp"] = output(sys.executable, "-I", "-B", "-c", call, readdef, "--agents") + "\n"
        setup["agents_forced"] = forced_agents(setup["agents_mcp"])
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    setup["versions"] = {
        "model": options.model,
        "claude": output(claude, "--version").split()[0],
        "readdef": version,
        "readdef_sha256": digest(*(path.read_bytes() for path in command_files(readdef))),
        "ast-grep": output(ast_grep, "--version").split()[-1],
    }
    pinned = tomllib.loads((BENCH / "versions.toml").read_text())["queries"]["claude"]
    if setup["versions"]["claude"] != pinned:
        print(f"note: claude {setup['versions']['claude']}, not {pinned} as in versions.toml", flush=True)
    return setup


def prepared(options):
    setup = base_setup(options)
    files, asked, sites = modules(tomllib.loads((BENCH / "repos.toml").read_text()))
    setup["files"] = files
    other = pathlib.Path(options.callers_readdef or setup["readdef"]).resolve()  # of the side callers
    if "callers" in (options.arm or []):
        setup["callers_readdef"] = other
        setup["agents_callers"] = (
            output(sys.executable, "-I", "-B", other / "readdef", "--agents") + f"\n{CALLERS_LINE}\n"
        )
    setup["versions"]["questions_sha256"] = digest(json.dumps(asked, sort_keys=True).encode())
    setup["versions"]["call_sites_sha256"] = digest(json.dumps(sites, sort_keys=True).encode())
    if "callers" in (options.arm or []):
        setup["versions"]["callers_readdef_sha256"] = digest(*(path.read_bytes() for path in command_files(other)))
    return setup, asked, sites


def checked(setup, arms):
    """Fails unless the box of each side holds what it should, and no more, and its readdef answers."""
    folder = setup["tmp"] / "check"
    for name in ("home", "repo"):
        (folder / name).mkdir(parents=True, exist_ok=True)
    (folder / "repo" / "x.py").write_text("def a_function():\n    return 1\n")
    look = (
        "command -v readdef readdef-mcp ast-grep; ls -A /q/home; touch /q/repo/x /x 2>/dev/null && echo WRITABLE; true"
    )
    call = {"name": "read", "arguments": {"names": ["a_function"]}}
    asked = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}]
    asked.append({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": call})
    for arm in arms:
        mounts, env = mounts_of(setup, arm, folder), environment(arm)

        def inside(command, env=env, mounts=mounts, **more):
            return subprocess.run(
                box(folder, command, mounts), env=env, capture_output=True, text=True, check=False, **more
            )

        done = inside(["bash", "-c", look])
        tools = "/opt/tools/readdef\n/opt/tools/ast-grep\n"
        want = {"with": tools, "near": "/opt/near/readdef\n/opt/tools/ast-grep\n", "callers": tools}.get(arm, "")
        good = not done.returncode and done.stdout == want
        if good and arm == "callers":
            done = inside(["bash", "-c", "echo 'a_function()' > /tmp/y.py; readdef --callers a_function /tmp/y.py"])
            good = "y.py:1:a_function()" in done.stdout
        if good and arm == "near":  # a name with a typo gets its definition; -e, which --near does not go with, works
            done = inside(["bash", "-c", "readdef a_functoin x.py; readdef -e return x.py"])
            good = done.stdout.count("def a_function") == 2
        if good and arm == "mcp":
            server = json.loads(server_config())["mcpServers"]["readdef"]
            lines = "".join(json.dumps(message) + "\n" for message in asked)
            done = inside([server["command"]], env=env | server["env"], input=lines)
            good = "def a_function" in done.stdout and '"isError": false' in done.stdout
        if not good:
            sys.exit(f"the box of the side {arm} is not as expected: {done.stdout}{done.stderr}")
    shutil.rmtree(folder)


def measured(setup, wanted, arms, rounds):
    """The records of `rounds` runs of each question of `wanted` on each side of `arms`, kept in the raw folder; adds
    to the versions what only the runs tell.
    """
    setup["raw"].mkdir(parents=True, exist_ok=True)
    stamp = setup["raw"] / "versions.json"
    recorded = json.loads(stamp.read_text()) if stamp.exists() else {}
    if any(setup["versions"].get(key, value) != value for key, value in recorded.items()):
        sys.exit(f"the runs in {setup['raw']} were made with other versions or questions: give another --raw")
    stamp.write_text(json.dumps(recorded | setup["versions"], indent=1) + "\n")
    checked(setup, arms)

    def sides(question):
        only = {"near": question.get("typo"), "callers": question.get("type") == "call sites"}
        return [arm for arm in arms if only.get(arm, True)]

    def missing(arm):
        names = (f"{q['id']}-{arm}-{rnd}.json" for q in wanted for rnd in range(1, rounds + 1) if arm in sides(q))
        return not all((setup["raw"] / name).exists() for name in names)

    if any(missing(arm) for arm in arms if arm not in SERVED):
        warm_up(setup, wanted[0], ARMS[0])
    for arm in SERVED:
        if arm in arms and missing(arm):
            warm_up(setup, wanted[0], arm)
    runs = []
    with concurrent.futures.ThreadPoolExecutor(len(ARMS)) as pool:
        for rnd in range(1, rounds + 1):
            for number, question in enumerate(wanted):
                # Two at the same moment; which side starts first alternates.
                order = sides(question)[:: 1 if (number + rnd) % 2 else -1]
                done = list(pool.map(functools.partial(one, setup, question, rnd=rnd), order))
                for arm, record in zip(order, done, strict=True):
                    if record is None:
                        sys.exit(f"{question['id']} {arm} {rnd}: the API did not answer; see {setup['raw']}")
                    used = (record["tokens"] or {}).get("weighted")
                    print(
                        f"{question['id']} {arm} {rnd}: {used} weighted, {record['tool_calls']} calls, "
                        f"{'right' if record['correct'] else 'wrong'}, {record['seconds']} s",
                        flush=True,
                    )
                runs += done
    setup["versions"]["model_id"] = sorted({model for r in runs for model in r["model"]})
    if set(SERVED) & set(arms):
        files = ("readdef_mcp.py", "readdef_start.py")
        setup["versions"]["readdef_mcp_sha256"] = digest(*((setup["readdef"] / name).read_bytes() for name in files))
    return runs


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    pins = tomllib.loads((BENCH / "versions.toml").read_text())["queries"]
    parser.add_argument("--model", default=pins["model"])
    parser.add_argument("--claude", default="claude", help="the claude program")
    parser.add_argument("--readdef", default=ROOT / "src", help="the folder with readdef and readdef_*.py")
    parser.add_argument("--callers-readdef", help="another such folder for the side callers; default: --readdef")
    parser.add_argument("--ast-grep", default="ast-grep", help="the ast-grep program readdef gets")
    parser.add_argument("--rounds", type=int, default=ROUNDS)
    parser.add_argument("--raw", default=BENCH / "work" / "queries", help="keeps every run and its transcript")
    parser.add_argument("--tmp", help="for the folders of the running runs; default: in --raw")
    parser.add_argument("--only", action="append", help="a question id; repeat for several; writes no result")
    parser.add_argument(
        "--arm",
        action="append",
        choices=EXTRA,
        help="also run this side; repeat for several. near: readdef --near (experimental), typo questions only; "
        "mcp: readdef's MCP server instead of the command; forced: the server's tool and no other; callers: call-site "
        "questions only, with readdef --callers (experimental) named",
    )
    parser.add_argument("--list", action="store_true", help="print the questions and their answers, run nothing")
    options = parser.parse_args()
    setup, asked, sites = prepared(options)
    questioned = [*asked, *sites]
    if options.list:
        for q in questioned:
            print(f"{q['id']} ({q['module']}, {q['lines']} lines, {q['function']})")
            print(f"  {q['prompt']}\n  -> {q['expected']}")
        return
    wanted = [q for q in questioned if not options.only or q["id"] in options.only]
    arms = [*ARMS, *(arm for arm in EXTRA if arm in (options.arm or []))]
    runs = measured(setup, wanted, arms, options.rounds)
    if options.only or options.rounds != ROUNDS:
        return
    tools = {arm: sorted({tool for r in runs if r["arm"] == arm for tool in r["offered"]}) for arm in arms}
    shown = ("id", "type", "module", "lines", "typo", "function", "asked", "calls")
    result = {
        "versions": setup["versions"],
        "rounds": options.rounds,
        "offered_tools": tools,
        "questions": [{key: q[key] for key in shown if key in q} for q in questioned],
        "summary": summarize(asked, runs) | {"call sites": summarize(sites, runs)},
        "runs": [{k: v for k, v in r.items() if k not in ("model", "offered")} for r in runs],
    }
    results = run.results_folder(setup["versions"])
    (results / "queries.json").write_text(json.dumps(result, indent=1) + "\n")
    print(f"results: {results.relative_to(ROOT)}")


if __name__ == "__main__":
    sys.exit(main())
