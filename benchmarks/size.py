"""size.py LANGUAGE ITEMS OUT: the text each tool makes an agent read to get one whole function.

Run by run.py inside the tools container, from the folder that holds the sampled files. It draws up to 100 functions
and looks each one up with every tool, by name and file. A tool that misses costs its own output plus `rg -A 20`
and reading on until the end of the function is in sight. Each function is scored twice: for the function alone, and
with the comments, decorators and annotations that touch it. Serena is a server, asked for the same name and file
(tools/serena_mcp.py). Other ways an agent reads code are simulated on the same functions: `sed -n` blocks and the
whole file.
"""

import bisect
import collections
import json
import pathlib
import random
import re
import subprocess
import sys

import braces
from tools import serena_mcp

READDEF = ["python3", "-I", "/readdef/readdef"]
TOOLS = ("readdef", "ast-outline", "probe", "tilth", "serena")
BLOCKS = (45, 160)  # lines per `sed -n` block: the median and about the 90 % point of those counted
# Not run but simulated, by an agent that knows where the function ends.
SIMULATED = ("rg", *(f"sed{block}" for block in BLOCKS), "file")
LENGTHS = ("1-5", "6-10", "11-17", "18-22", "23-40", "41-80", ">80")  # function lengths in lines
BOUNDS = (5, 10, 17, 22, 40, 80)  # the longest function of each but the last
SAMPLE = 100
FILES = 1500  # the most files that are searched for functions
KINDS = {
    "typescript": ["function_declaration", "method_definition"],
    "javascript": ["function_declaration", "method_definition"],
    "rust": ["function_item"],
    "java": ["method_declaration", "constructor_declaration"],
    "kotlin": ["function_declaration"],
    "go": ["function_declaration", "method_declaration"],
    "bash": ["function_definition"],
    "python": ["function_definition"],
}
# The `rg` pattern that finds the line of a definition's name.
JS = r"^\s*((export|default|async|static|public|private|protected|override|get|set|function\*?)\s+)*[*#]?{}\s*(<.*)?\("
PATTERNS = {
    "typescript": JS,
    "javascript": JS,
    "rust": r"\bfn\s+{}\b",
    "java": r"^\s*[\w@<>\[\],.? ]*\b{}\s*\(",
    "kotlin": r"\bfun\s+(<[^>]*>\s*)?([\w.<>?, ]+\.)?`?{}\b",
    "go": r"^func\s+(\([^)]*\)\s*)?{}\b",
    "bash": r"^\s*(function\s+)?{}\s*\(\)",
    "python": r"^\s*(async\s+)?def\s+{}\b",
    "c": r"^(\w[^;]*)?\b{}\s*\(([^;]*$|[^;]*\{{)",
    "cpp": r"^[\w\s*&:<>,~()\[\]]*\b{}\s*\(([^;]*$|[^;]*\{{)",
}


def tool_command(tool, file, name, definitions):
    if tool == "readdef":
        return [*READDEF, name, file]
    if tool == "ast-outline":
        return ["ast-outline", "show", file, name]
    if tool == "probe":
        return ["probe", "extract", "--allow-tests", "-o", "plain", f"{file}#{name}"]
    return ["tilth-bin", name, "--scope", file, f"--expand={definitions}"]


def as_read(lines, numbers):
    """Bytes of lines as an agent's read tool shows them: each with its number and a tab."""
    return sum(len(f"{n}\t") + len(lines[n - 1]) + 1 for n in numbers)


def as_printed(lines, numbers):
    """Bytes of lines as `sed -n` prints them: without numbers."""
    return sum(len(lines[n - 1]) + 1 for n in numbers)


def read_on(file, pattern, lines, spans, block=None):
    """Bytes and calls of a search and reading on until the end of every definition is in sight.

    The search is `rg -A 20`, and each further read twice as long as the one before; with `block`, it is `rg` and
    `sed -n` blocks of that many lines.
    """
    command = ["rg", "--no-config", "-n", *([] if block else ["-A", "20"]), "-e", pattern, "--", file]
    out = subprocess.run(command, capture_output=True, check=False).stdout
    size, calls = len(out), 1
    # The first `sed -n` block starts at the line the search found, so that line counts as not read yet.
    seen = set() if block else {int(m[1]) for m in re.finditer(rb"^(\d+)[:-]", out, re.M)}
    for _, _, new in reads(lines, spans, seen, block):
        size, calls = size + (as_printed(lines, new) if block else as_read(lines, new)), calls + 1
    return size, calls


def reads(lines, spans, seen, block=None):
    """The further reads until the end of every definition is in `seen`: (first line, limit, the new lines) each."""
    for first, last in spans:
        end = next((n for n in range(last + 1, len(lines) + 1) if lines[n - 1].strip()), len(lines))
        step = block or 50
        while end not in seen:
            start = next(n for n in range(first, end + 1) if n not in seen)
            new = set(range(start, min(start + step, len(lines) + 1))) - seen
            yield start, step, new
            step = step if block else step * 2
            seen |= new


def whole(out, lines, spans):
    """Whether the output holds every line of every definition, each in order."""
    raw = out.split(b"\n")
    gots = [[line.strip() for line in raw], [re.sub(rb"^\s*\d+\s*[:\t|]", b"", line).strip() for line in raw]]
    want = [[line.strip() for line in lines[a - 1 : b]] for a, b in spans]
    return any(all(any(got[i : i + len(w)] == w for i in range(len(got))) for w in want) for got in gots)


def all_code(out, lines, spans, comment):
    """tilth leaves out comment lines: whether every other line of the definitions is there."""
    got = {int(a): b.strip() for a, b in re.findall(rb"^\s*(\d+) \| ?(.*)$", out, re.M)}
    return all(
        got.get(i) == lines[i - 1].strip() or (i not in got and comment.match(lines[i - 1]))
        for a, b in spans
        for i in range(a, b + 1)
    )


def unterminated(lines, spans):
    """The lines without a "," or ";" behind a definition: Serena's text stops where the definition does."""
    ends = {b for _, b in spans}
    return [line.rstrip().rstrip(b",;") if n in ends else line for n, line in enumerate(lines, 1)]


def above(language, lines, first_line):
    """First line of the comments, decorators and annotations that touch the definition at `first_line`."""
    hashed = language in ("bash", "python")
    i = first_line - 1
    while i >= 1:
        text = lines[i - 1].strip()
        indent = len(lines[i - 1]) - len(lines[i - 1].lstrip())
        start = None
        if text.startswith(b"#" if hashed else (b"//", b"@", b"#[")) or (
            language == "python" and text.startswith(b"@")
        ):
            start = i
        elif not hashed and text.endswith(b"*/"):
            start = next((k for k in range(i, 0, -1) if b"/*" in lines[k - 1]), None)
            if start and not lines[start - 1].strip().startswith(b"/*"):
                start = None  # a comment behind code
        elif text[:1] in (b")", b"]", b"}"):  # a decorator or annotation over several lines
            start = next(
                (
                    k
                    for k in range(i - 1, max(i - 30, 0), -1)
                    if lines[k - 1].strip().startswith((b"@", b"#["))
                    and len(lines[k - 1]) - len(lines[k - 1].lstrip()) == indent
                ),
                None,
            )
        if start is None:
            break
        i = start - 1
    top = i + 1
    header = b"\n".join(lines[: first_line - 1])
    if top == 1 and top < first_line and re.search(rb"(?i)copyright|licen[sc]e", header):
        return first_line  # the file's licence header belongs to no function
    return top


def definitions(language, files):
    """The definitions in the files, {(file, name): [(first line, last line), ...]}: one such per repository for C
    and C++, else one for all."""
    if language in ("c", "cpp"):
        repos = collections.defaultdict(list)
        for file in files:
            repos[file.split("/")[0]].append(file)
        parts = []
        for part in repos.values():
            found = collections.defaultdict(list)
            for file in part:
                try:
                    text = pathlib.Path(file).read_text()
                except UnicodeDecodeError:
                    continue
                for name, first, _, close in braces.functions(text):
                    if name != "operator":
                        found[file, name].append((first, close))
            parts.append(found)
        return parts
    found = collections.defaultdict(set)
    random.Random(7).shuffle(files)
    name = "{any: [{kind: simple_identifier}], pattern: $N}" if language == "kotlin" else "{field: name, pattern: $N}"
    kinds = ", ".join(f"{{kind: {kind}, has: {name}}}" for kind in KINDS[language])
    rule = f"{{id: x, language: {language}, rule: {{any: [{kinds}]}}}}"
    command = ["ast-grep", "scan", "--inline-rules", rule, "--json=compact", "--", *files[:FILES]]
    scan = subprocess.run(command, capture_output=True, text=True, check=False)
    for match in json.loads(scan.stdout):
        key = match["file"], match["metaVariables"]["single"]["N"]["text"]
        found[key].add((match["range"]["start"]["line"] + 1, match["range"]["end"]["line"] + 1))
    return [found]


def drawn(language, files):
    """The sampled functions as ((file, name), [(first line, last line), ...]), and how many there are."""
    parts = definitions(language, files)
    if language in ("c", "cpp"):
        items = []
        for found in parts:
            items += random.Random(7).sample(sorted(found.items()), min(SAMPLE // len(parts), len(found)))
        return items, len(items)
    [found] = parts
    items = sorted((k, sorted(v)) for k, v in found.items() if re.fullmatch(r"[A-Za-z_$][\w$]*", k[1]))
    return random.Random(7).sample(items, min(SAMPLE, len(items))), len(items)


def simulated(size, calls, unread):
    """The row of a simulated read; `unread`: the bytes of the text above the function that it has not printed."""
    return {
        "bytes": size,
        "calls": calls,
        "whole": True,
        "bytes_above": size + unread,
        "calls_above": calls + bool(unread),
        "above": not unread,
    }


def by_length(rows):
    """Per function length, the number of functions and the bytes of readdef and of `rg -A 20`."""
    found = {length: {"functions": 0, "readdef": 0, "rg": 0} for length in LENGTHS}
    for row in rows:
        bucket = found[LENGTHS[bisect.bisect_left(BOUNDS, sum(b - a + 1 for a, b in row["spans"]))]]
        bucket["functions"] += 1
        for tool in ("readdef", "rg"):
            bucket[tool] += row[tool]["bytes"]
    return found


def measured(language, file, name, spans, serena):
    """One function's row: per tool bytes, calls and whether it was whole, alone and with the text above it."""
    lines = pathlib.Path(file).read_bytes().split(b"\n")
    if lines[-1] == b"":
        lines.pop()
    pattern = PATTERNS[language].format(re.escape(name))
    named = []  # (line of the name, last line): a decorator or annotation line may start the node
    for a, b in spans:
        hit = next((i for i in range(a, b + 1) if re.search(pattern.encode(), lines[i - 1])), None)
        if hit is None:
            return None
        named.append((hit, b))
    search_size, search_calls = read_on(file, pattern, lines, named)
    leads = [above(language, lines, a) for a, _ in spans]
    wide = [(lead, b) for lead, (_, b) in zip(leads, spans, strict=True)]
    has_above = any(lead < a for lead, (a, _) in zip(leads, spans, strict=True))
    unread = sum(as_read(lines, range(lead, hit)) for lead, (hit, _) in zip(leads, named, strict=True))
    comment = re.compile(rb"\s*(#.*)?$" if language in ("bash", "python") else rb"\s*(//.*|/\*.*|\*.*|\*/.*)?$")
    row = {
        "item": [file, name],
        "spans": spans,
        "has_above": has_above,
        "rg": simulated(search_size, search_calls, unread),
    }
    missed = sum(as_printed(lines, range(lead, hit)) for lead, (hit, _) in zip(leads, named, strict=True))
    for block in BLOCKS:
        row[f"sed{block}"] = simulated(*read_on(file, pattern, lines, named, block), missed)
    row["file"] = simulated(pathlib.Path(file).stat().st_size, 1, 0)  # as `cat` prints it
    for tool in TOOLS:
        texts = [lines]  # the forms of the file's lines that count as printed
        if tool == "serena":
            # No server for a language it does not support: an empty answer, a miss.
            answer = serena.find(name, file)[0] if serena else ""
            size = len(answer.encode())
            # The code is inside JSON: an agent reads the whole answer, the check reads the bodies.
            printed = "\n\0\n".join(serena_mcp.bodies(answer)).encode()
            texts.append(unterminated(lines, spans))
        else:
            done = subprocess.run(tool_command(tool, file, name, len(spans)), capture_output=True, check=False)
            printed = done.stdout
            size = len(done.stdout) + (len(done.stderr) if done.returncode else 0)
        ok = any(whole(printed, text, spans) for text in texts) or (
            tool == "tilth" and all_code(printed, lines, spans, comment)
        )
        calls = 1
        if not ok:
            size, calls = size + search_size, calls + search_calls
        got_above = ok and (not has_above or any(whole(printed, text, wide) for text in texts))
        extra = 0
        if not got_above:
            extra = (
                sum(as_read(lines, range(lead, a)) for lead, (a, _) in zip(leads, spans, strict=True)) if ok else unread
            )
        row[tool] = {
            "bytes": size,
            "calls": calls,
            "whole": ok,
            "bytes_above": size + extra,
            "calls_above": calls + bool(extra),
            "above": got_above,
        }
    return row


def main():
    language, listing, out = sys.argv[1:]
    files = [f for f in pathlib.Path(listing).read_bytes().decode().split("\0") if f and pathlib.Path(f).is_file()]
    items, total = drawn(language, files)
    serena = serena_mcp.Serena(language) if language in serena_mcp.SERVERS else None
    rows = [row for (file, name), spans in items if (row := measured(language, file, name, spans, serena))]
    if serena:
        serena.close()
    have = [row for row in rows if row["has_above"]]
    summary = {"functions": len(rows), "of": total, "left_out": len(items) - len(rows), "with_text_above": len(have)}
    summary["tools"] = {
        tool: {
            "bytes": sum(row[tool]["bytes"] for row in rows),
            "bytes_above": sum(row[tool]["bytes_above"] for row in rows),
            "whole": sum(row[tool]["whole"] for row in rows),
            "printed_above": None if tool in SIMULATED else sum(row[tool]["above"] for row in have),
            "calls": round(sum(row[tool]["calls"] for row in rows) / len(rows), 3),
            "calls_above": round(sum(row[tool]["calls_above"] for row in rows) / len(rows), 3),
        }
        for tool in (*TOOLS, *SIMULATED)
    }
    summary["by_length"] = by_length(rows)
    pathlib.Path(out).write_text(json.dumps({"summary": summary, "rows": rows}))


if __name__ == "__main__":
    main()
