"""Which if, loop or case decides whether a line runs; it does not search for the line."""

import re
from collections.abc import Iterator

from readdef_astgrep import scan_files
from readdef_source import has_definitions, present_languages, without_comments
from readdef_text import normalized, read_lines, same_build

# Of a function, an excerpt prints this many lines from the one with its name, which hold its signature.
HEADER = 10


def has_part(*selectors: str) -> str:
    """The rule part that sets $B, and $A, to the children that `selectors` name."""
    parts = [f"{{has: {{{child}, pattern: $${name}}}}}" for name, child in zip("BA", selectors, strict=False)]
    return f"all: [{', '.join(parts)}]"


# By language, the statements whose header decides whether a line inside them runs, and `try`, whose `else` needs
# it; each with how to find its body, nothing for one whose header is its first line.
_C_BLOCKS = {
    "if_statement": ("field: consequence", "field: alternative"),
    "for_statement": ("field: body",),
    "while_statement": ("field: body",),
    "do_statement": (),
    "switch_statement": ("field: body",),
    "case_statement": (),
}
_JS_BLOCKS = {
    **{kind: _C_BLOCKS[kind] for kind in _C_BLOCKS if kind != "case_statement"},
    "for_in_statement": ("field: body",),
    "switch_case": ("field: body",),
    "switch_default": ("field: body",),
    "catch_clause": ("field: body",),
}
DECIDING = {
    "python": {
        "if_statement": ("field: consequence",),
        "elif_clause": ("field: consequence",),
        "else_clause": (),
        "for_statement": ("field: body",),
        "while_statement": ("field: body",),
        "try_statement": (),
        "except_clause": ("kind: block",),
        "match_statement": ("field: body",),
        "case_clause": ("field: consequence",),
    },
    # Of bash the body is `then`, `in` or what starts with `do`, as the parser finds it: each of those words can also
    # be one of the condition.
    "bash": {
        "if_statement": ("regex: '^then$'",),
        "elif_clause": ("regex: '^then$'",),
        "else_clause": (),
        "for_statement": ("field: body",),
        "c_style_for_statement": ("field: body",),
        "while_statement": ("field: body",),
        "case_statement": ("regex: '^in$', not: {kind: word}",),  # not the word of `case in in`
        "case_item": (),
    },
    "javascript": _JS_BLOCKS,
    "typescript": _JS_BLOCKS,
    "tsx": _JS_BLOCKS,
    "c": _C_BLOCKS,
    "cpp": {**_C_BLOCKS, "for_range_loop": ("field: body",), "catch_clause": ("field: body",)},
    "java": {
        **{kind: _C_BLOCKS[kind] for kind in _C_BLOCKS if kind not in ("switch_statement", "case_statement")},
        "enhanced_for_statement": ("field: body",),
        "switch_expression": ("field: body",),
        "switch_block_statement_group": ("not: {kind: switch_label}",),
        "switch_rule": ("not: {kind: switch_label}",),
        "catch_clause": ("field: body",),
    },
    "kotlin": {
        "if_expression": ("field: consequence", "field: alternative"),
        **dict.fromkeys(("for_statement", "while_statement", "when_entry"), ("kind: control_structure_body",)),
        "do_while_statement": (),
        "when_expression": ("kind: when_entry",),
        "catch_block": (),
    },
    "go": {
        "if_statement": ("field: consequence", "field: alternative"),
        "for_statement": ("field: body",),
        **dict.fromkeys(
            ("expression_switch_statement", "type_switch_statement", "select_statement"),
            ("any: [{kind: expression_case}, {kind: type_case}, {kind: default_case}, {kind: communication_case}]",),
        ),
        **dict.fromkeys(
            ("expression_case", "type_case", "default_case", "communication_case"), ("kind: statement_list",)
        ),
    },
    "rust": {
        "if_expression": ("field: consequence", "field: alternative"),
        "for_expression": ("field: body",),
        "while_expression": ("field: body",),
        "loop_expression": ("field: body",),
        "match_expression": ("field: body",),
        "match_arm": ("field: value",),
        "let_declaration": ("field: alternative",),  # `let PATTERN = x else {`
    },
}
# The arms that a line with nothing but a label, right before, also leads into.
ARMS = frozenset(("case_statement", "switch_case", "switch_default"))


def deciding_rules(languages: set[str]) -> str:
    """The rules that find the statements of DECIDING in `languages`; the id is the language and the kind."""
    docs = []
    for language in sorted(languages & DECIDING.keys()):
        for kind, parts in DECIDING[language].items():
            alts = [f"{{kind: {kind}, {has_part(*parts[:n])}}}" for n in range(len(parts), 0, -1)]
            alts.append(f"{{kind: {kind}}}")
            docs.append(f"{{id: {language}:{kind}, language: {language}, rule: {{any: [{', '.join(alts)}]}}}}")
    return "\n---\n".join(docs)


class Statement:
    """A match of deciding_rules(): its kind, first and last line (from 1), bytes, and its body and alternative."""

    def __init__(self, match: dict) -> None:
        self.language, self.kind = match["ruleId"].split(":")
        span = match["range"]
        self.first, self.last = span["start"]["line"] + 1, span["end"]["line"] + 1
        self.column = span["start"]["column"]
        self.start, self.end = span["byteOffset"]["start"], span["byteOffset"]["end"]
        self.text = match["text"]
        parts = match.get("metaVariables", {}).get("single", {})
        self.body, self.alternative = (parts.get(name, {}).get("range") for name in "BA")

    def holds(self, line: int) -> bool:
        return self.first <= line <= self.last

    def header(self, lines: list[str]) -> tuple[int, int]:
        """Its first line up to where its body starts, at most HEADER lines; `lines` are of without_comments()."""
        last = self.first
        if self.body:
            at = self.body["start"]
            last = at["line"] + 1
            # In bash the line of the keyword that starts the body is part of the header.
            if self.language != "bash" and not lines[last - 1][: at["column"]].strip():
                last -= 1
                while last > self.first and not lines[last - 1].strip():
                    last -= 1
        return self.first, max(self.first, min(last, self.first + HEADER - 1))

    def else_line(self, lines: list[str]) -> int:
        """The line of the `else` before the alternative."""
        first = (self.body or {}).get("end", {}).get("line", self.first - 1) + 1
        last = self.alternative["start"]["line"] + 1
        return next((n for n in range(first, last + 1) if re.search(r"\belse\b", lines[n - 1])), last)


def chained(statement: Statement, ifs: list[Statement]) -> Statement | None:
    """The `if` that is the whole alternative of `statement`, as in `else if`."""
    at = statement.alternative["byteOffset"]
    return next((s for s in ifs if s.start >= at["start"] and s.end == at["end"]), None)


def deciding(statements: list[Statement], line: int, lines: list[str]) -> Iterator[tuple[int, int]]:
    """The first and last lines of the headers that decide whether `line` runs, among `statements`: the conditions,
    loops, cases and `catch` around it. Of a chain of `if` and `else if` only the branch that holds the line, and for
    an `else` also the `if` that opens it.
    """
    around = [s for s in statements if s.holds(line)]
    ifs = [s for s in statements if s.kind in ("if_statement", "if_expression")]
    inner_ifs = set()
    if around and around[0].language not in ("python", "bash"):
        inner_ifs = {chained(s, ifs) for s in ifs if s.alternative} - {None}
    for s in around:
        if s.language in ("python", "bash"):
            if s.kind == "if_statement":
                clauses = [
                    c
                    for c in statements
                    if c.kind in ("elif_clause", "else_clause")
                    and s.start < c.start
                    and c.end <= s.end
                    and (s.language == "bash" or c.column == s.column)
                ]
                if any(line >= c.first for c in clauses):
                    continue
            if s.kind == "else_clause":
                owners = [
                    o
                    for o in around
                    if o.kind != s.kind
                    and o.start < s.start
                    and s.end <= o.end
                    and (o.column == s.column if s.language == "python" else o.kind == "if_statement")
                ]
                if owners:
                    yield min(owners, key=lambda o: o.end - o.start).header(lines)
            if s.kind != "try_statement":
                yield s.header(lines)
        elif s in ifs:
            if s in inner_ifs:
                continue
            branch = s
            while branch.alternative and line >= branch.else_line(lines):
                if not (following := chained(branch, ifs)):
                    yield s.header(lines)
                    yield branch.else_line(lines), branch.else_line(lines)
                    break
                branch = following
            else:
                yield branch.header(lines)
        elif s.kind != "let_declaration" or (s.body and line >= s.body["start"]["line"] + 1):
            yield s.header(lines)
            if s.kind in ARMS:
                first = s.first
                for arm in sorted(statements, key=lambda a: -a.start):
                    bare = arm.kind in ARMS and arm.start < s.start and arm.text.rstrip().endswith(":")
                    if bare and arm.last == first - 1:
                        first = arm.first
                        yield arm.header(lines)


def deciding_lines(
    hits: list[tuple[str, int, str]], excerpts: dict[tuple[str, int, int], list[tuple[int, int]]]
) -> dict[tuple[str, int, int], list[tuple[int, int]]]:
    """For each block of `excerpts`: the lines of the headers that decide whether its `hits` run, from one ast-grep
    run over their files; nothing when that fails.
    """
    files = sorted({path for path, _, _ in excerpts if has_definitions(path)})
    rules_text = deciding_rules(present_languages(files))
    if not rules_text:
        return {}
    statements: dict[str, list[Statement]] = {}
    code: dict[str, list[str]] = {}  # file -> its lines of without_comments()

    def found(matches: list[dict], _: list[dict]) -> None:
        for match in matches:
            statements.setdefault(match["file"], []).append(Statement(match))

    scan_files(files, rules_text, found)
    more = {}
    for path, a, b in excerpts:
        inside = [s for s in statements.get(normalized(path), []) if a <= s.first and s.last <= b]
        if not inside:
            continue
        try:
            if path not in code:
                code[path] = without_comments(read_lines(path), path, inside[0].language)
        except (OSError, MemoryError):
            continue  # print_blocks() says so
        near = [n for other, n, _ in hits if other == path and a <= n <= b]
        more[path, a, b] = [run for n in near for run in deciding(inside, n, code[path])]
    return more


same_build("4d157cd6681ee167")
