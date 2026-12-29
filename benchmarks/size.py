"""size.py LANGUAGE ITEMS OUT: the text each tool makes an agent read to get one whole function.

Run by run.py inside the tools container, from the folder that holds the sampled files. It draws up to 100 functions
and looks each one up with every tool, by name and file. A tool that misses costs its own output plus `rg -A 20`
and reading on until the end of the function is in sight. Each function is scored twice: for the function alone, and
with the comments, decorators and annotations that touch it. Serena is a server, asked for the same name and file
(tools/serena_mcp.py); how octocode, pitlane and cona are asked is in tools/adapters.py. A tool that does not support
a language has no figures for it. Other ways an agent reads code are simulated on the same functions: `sed -n` blocks
and the whole file.

Each name is also looked up in the whole project, by every tool but Serena, whose first lookups there take minutes. A
miss then costs its output plus `rg -A 20` over the project and reading on in the file. A second figure, "followed",
first asks the tool again with what its output names (follow.py), and searches only when that misses too.

With --project-only, only the lookups in the whole project are run.
"""

import bisect
import collections
import json
import os
import pathlib
import random
import re
import subprocess
import sys

import braces
import follow
import speed
from tools import adapters, serena_mcp

READDEF = ["python3", "-I", "/readdef/readdef"]
TOOLS = ("readdef", "ast-outline", "probe", "tilth", "serena", *adapters.TOOLS)
PROJECT_TOOLS = ("readdef", "ast-outline", "probe", "tilth", *adapters.TOOLS)  # looked up in a whole project too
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


def read_on(file, pattern, lines, spans, *, block=None, folder=None):
    """Bytes and calls of a search and reading on until the end of every definition is in sight.

    The search is `rg -A 20`, and each further read twice as long as the one before; with `block`, it is `rg` and
    `sed -n` blocks of that many lines. With `folder`, the search is over that whole folder, which holds `file`.
    """
    where = ["--null", "--", folder] if folder else ["--", file]
    command = ["rg", "--no-config", "-n", *([] if block else ["-A", "20"]), "-e", pattern, *where]
    out = subprocess.run(command, capture_output=True, check=False).stdout
    size, calls = len(out), 1
    # The first `sed -n` block starts at the line the search found, so that line counts as not read yet.
    seen = set() if block else {int(m[1]) for m in re.finditer(rb"^(\d+)[:-]", out, re.M)}
    if folder:  # "path\0line:text"
        found = re.finditer(rb"^([^\0\n]*)\0(\d+)[:-]", out, re.M)
        seen = {int(m[2]) for m in found if os.path.normpath(os.fsdecode(m[1])) == file}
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


def whole(out, lines, spans, blank=True, cut=False):
    """Whether the output holds every line of every definition, each in order.

    Without `blank`, blank lines are not counted. With `cut`, a definition may start within its first line, after
    "export default ", say.
    """
    raw = out.split(b"\n")
    gots = [[line.strip() for line in raw], [re.sub(rb"^\s*\d+\s*[:\t|]", b"", line).strip() for line in raw]]
    want = [[line.strip() for line in lines[a - 1 : b]] for a, b in spans]
    if not blank:
        gots, want = ([[line for line in part if line] for part in parts] for parts in (gots, want))

    def at(got, i, w):
        if not cut:
            return got[i : i + len(w)] == w
        first = got[i] and (got[i] == w[0] or w[0].endswith(b" " + got[i]))
        return bool(first) and got[i + 1 : i + len(w)] == w[1:]

    return any(all(any(at(got, i, w) for i in range(len(got))) for w in want) for got in gots)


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


def complete(tool, printed, lines, spans, comment=None):
    """Whether what `tool` printed holds every definition whole; with `comment`, tilth may leave out comment lines.

    Serena's and pitlane's texts end where the definition does, and pitlane's starts there too. Octocode leaves out
    blank lines.
    """
    texts = [lines, unterminated(lines, spans)] if tool in ("serena", "pitlane") else [lines]
    if any(whole(printed, text, spans, blank=tool != "octocode", cut=tool == "pitlane") for text in texts):
        return True
    return bool(comment) and tool.startswith("tilth") and all_code(printed, lines, spans, comment)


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
        for tool in ("readdef", "rg") if "readdef" in row else ("rg",):
            bucket[tool] += row[tool]["bytes"]
    return found


def tilth_best(folder, name, check):
    """tilth in a whole folder with the --expand that serves it best, which no agent knows: the smallest that prints
    the function, 1 when none up to 10 does."""

    def run(expand):
        return subprocess.run(tool_command("tilth", folder, name, expand), capture_output=True, check=False)

    most = run(10)  # without --full, tilth lists at most 10 matches of a name
    if not check(most.stdout):
        return run(1)
    return next((done for done in map(run, range(1, 10)) if check(done.stdout)), most)


def asked_again(tool, place, count, *, name, file, text, rivals):
    """The follow-up call for `place`, the file or folder that `text` named: (bytes, printed, text, calls)."""
    if tool == "octocode" and count is None:  # the next page of the listing
        answer = adapters.Answer()
        answer.run(["octocode-mcp", "structureSearch", place])
        return answer.returned, b"", answer.output, 1
    if tool in rivals:
        if tool == "octocode":
            answer = adapters.Answer()
            ranges = follow.octocode_rows(text, name, file, (speed.searched(rivals[tool].language, file),))
            query = {"queries": [{"path": file, "ranges": ranges}]}
            answer.parts.append(answer.run(["octocode-mcp", "localFetch", json.dumps(query)]).stdout)
        else:
            definitions = adapters.PITLANE_LIMITS[1] if tool == "pitlane" else 1
            answer = rivals[tool].find([(place, [name])], definitions)
        return answer.returned, answer.printed, answer.output, len(answer.calls)
    if tool == "probe":
        command = ["probe", "extract", "--allow-tests", "-o", "plain", f"{place}#{name}"]
    else:
        command = tool_command(tool, place, name, min(count, 10))
    done = subprocess.run(command, capture_output=True, check=False)
    seen = done.stdout + (done.stderr if done.returncode else b"")
    return len(seen), done.stdout, seen.decode(errors="replace"), 1


def followed(tool, text, *, name, file, base, check, rivals):
    """The calls after a miss that the outputs name: (bytes, calls, whether one of them was whole, how many)."""
    size, calls, done = 0, 0, set()
    for _ in range(follow.STEPS + follow.PAGES):
        found = follow.target(tool, text, name, file, base)
        if not found or found[0] in done:
            break
        done.add(found[0])
        more, printed, text, made = asked_again(tool, *found, name=name, file=file, text=text, rivals=rivals)
        size, calls = size + more, calls + made
        if check(printed):
            return size, calls, True, len(done)
    return size, calls, False, len(done)


def in_project(language, file, name, spans, *, lines, named, comment, rivals):
    """One function looked up by name in its whole project: per tool bytes, calls and whether it was whole."""
    folder = speed.searched(language, file)
    pattern = PATTERNS[language].format(re.escape(name))
    search_size, search_calls = read_on(file, pattern, lines, named, folder=folder)
    row = {"rg": {"bytes": search_size, "calls": search_calls, "whole": True}}
    for tool in PROJECT_TOOLS:
        if not adapters.selected(tool) or (tool in adapters.TOOLS and tool not in rivals):
            continue
        calls = 1
        if tool in rivals:
            answer = rivals[tool].find([(folder, [name])])
            size, printed, calls = answer.returned, answer.printed, len(answer.calls)
            text = answer.output
        else:
            if tool == "tilth":
                done = tilth_best(folder, name, lambda out: complete("tilth", out, lines, spans, comment))
            elif tool == "probe":
                command = ["sh", "-c", speed.PROBE_FOLDER, "sh", name, folder]
                done = subprocess.run(command, capture_output=True, check=False)
            else:
                done = subprocess.run(tool_command(tool, folder, name, 0), capture_output=True, check=False)
            printed = done.stdout
            seen = done.stdout + (done.stderr if done.returncode else b"")
            size, text = len(seen), seen.decode(errors="replace")

        def check(printed, tool=tool):
            return complete(tool, printed, lines, spans, comment)

        ok = check(printed)
        second = {"bytes": size, "calls": calls, "whole": ok, "asked": 0}
        if not ok:
            more, made, found, asked = followed(
                tool, text, name=name, file=file, base=(folder,), check=check, rivals=rivals
            )
            second = {"bytes": size + more, "calls": calls + made, "whole": found, "asked": asked}
            if not found:
                second["bytes"] += search_size
                second["calls"] += search_calls
            size, calls = size + search_size, calls + search_calls
        row[tool] = {"bytes": size, "calls": calls, "whole": ok, "followed": second}
    return row


def project_totals(rows):
    """Per tool the sums of the whole-project lookups, without and with the follow-up the output names."""
    totals = {}
    for tool in rows[0]["project"]:
        cells = [row["project"][tool] for row in rows]
        totals[tool] = {
            "bytes": sum(cell["bytes"] for cell in cells),
            "whole": sum(cell["whole"] for cell in cells),
            "calls": round(sum(cell["calls"] for cell in cells) / len(rows), 3),
        }
        if "followed" in cells[0]:
            second = [cell["followed"] for cell in cells]
            totals[tool]["followed"] = {
                "bytes": sum(cell["bytes"] for cell in second),
                "whole": sum(cell["whole"] for cell in second),
                "calls": round(sum(cell["calls"] for cell in second) / len(rows), 3),
                "asked_again": sum(bool(cell["asked"]) for cell in second),
            }
    return totals


def measured(language, file, name, spans, *, serena, rivals, project_only=False):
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
    comment = re.compile(rb"\s*(#.*)?$" if language in ("bash", "python") else rb"\s*(//.*|/\*.*|\*.*|\*/.*)?$")
    if project_only:
        found = in_project(language, file, name, spans, lines=lines, named=named, comment=comment, rivals=rivals)
        return {"item": [file, name], "spans": spans, "project": found}
    search_size, search_calls = read_on(file, pattern, lines, named)
    leads = [above(language, lines, a) for a, _ in spans]
    wide = [(lead, b) for lead, (_, b) in zip(leads, spans, strict=True)]
    has_above = any(lead < a for lead, (a, _) in zip(leads, spans, strict=True))
    unread = sum(as_read(lines, range(lead, hit)) for lead, (hit, _) in zip(leads, named, strict=True))
    row = {
        "item": [file, name],
        "spans": spans,
        "has_above": has_above,
        "rg": simulated(search_size, search_calls, unread),
    }
    missed = sum(as_printed(lines, range(lead, hit)) for lead, (hit, _) in zip(leads, named, strict=True))
    for block in BLOCKS:
        row[f"sed{block}"] = simulated(*read_on(file, pattern, lines, named, block=block), missed)
    row["file"] = simulated(pathlib.Path(file).stat().st_size, 1, 0)  # as `cat` prints it
    for tool in TOOLS:
        if not adapters.selected(tool) or (tool in adapters.TOOLS and tool not in rivals):
            continue  # not supported for this language: no figure, not a miss
        calls = 1
        if tool == "serena":
            # No server for a language it does not support: an empty answer, a miss.
            answer = serena.find(name, file)[0] if serena else ""
            size = len(answer.encode())
            # The code is inside JSON: an agent reads the whole answer, the check reads the bodies.
            printed = "\n\0\n".join(serena_mcp.bodies(answer)).encode()
        elif tool in rivals:
            answer = rivals[tool].find([(file, [name])], len(spans))
            size, printed, calls = answer.returned, answer.printed, len(answer.calls)
        else:
            done = subprocess.run(tool_command(tool, file, name, len(spans)), capture_output=True, check=False)
            printed = done.stdout
            size = len(done.stdout) + (len(done.stderr) if done.returncode else 0)
        ok = complete(tool, printed, lines, spans, comment)
        if not ok:
            size, calls = size + search_size, calls + search_calls
        got_above = ok and (not has_above or complete(tool, printed, lines, wide))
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
    row["project"] = in_project(language, file, name, spans, lines=lines, named=named, comment=comment, rivals=rivals)
    return row


def main():
    language, listing, out, *options = sys.argv[1:]
    project_only = options == ["--project-only"]
    files = [f for f in pathlib.Path(listing).read_bytes().decode().split("\0") if f and pathlib.Path(f).is_file()]
    items, total = drawn(language, files)
    serves = language in serena_mcp.SERVERS and adapters.selected("serena") and not project_only
    serena = serena_mcp.Serena(language) if serves else None
    rivals = adapters.load(language)
    rows = [
        row
        for (file, name), spans in items
        if (row := measured(language, file, name, spans, serena=serena, rivals=rivals, project_only=project_only))
    ]
    for server in (*rivals.values(), *([serena] if serena else [])):
        server.close()
    if project_only:
        summary = {"functions": len(rows), "of": total, "left_out": len(items) - len(rows)}
        summary["project"] = project_totals(rows)
        pathlib.Path(out).write_text(json.dumps({"summary": summary, "rows": rows}))
        return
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
        if tool in rows[0]
    }
    summary["project"] = project_totals(rows)
    summary["not_supported"] = [tool for tool, without in adapters.UNSUPPORTED.items() if language in without]
    summary["by_length"] = by_length(rows)
    pathlib.Path(out).write_text(json.dumps({"summary": summary, "rows": rows}))


if __name__ == "__main__":
    main()
