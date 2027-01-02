"""headline.py LANGUAGE ITEMS OUT [TOOL ...]: what one request for a function costs an agent, under rules that are the
same for every tool. headline_report.py turns the output into the tables.

A request asks for one sampled function of size.py by name, in its file ("file"), in the folder of the unit it is in
("area", AREA_RULES) and in its project ("folder"). No tool is told anything else about the answer. The rules:

    interface   each tool as its authors set an agent up: tilth, serena, octocode, pitlane and sem as MCP servers
                (octocode's calls through its command line); readdef, ast-outline, probe and cona as commands.
    cut         an agent gets what Claude Code passes on. Command output over 30,000 characters (10,000 when the
                command fails) and MCP results over 50,000 characters or 25,000 tokens are cut or replaced by a path:
                https://code.claude.com/docs/en/tools-reference and https://code.claude.com/docs/en/mcp (2026-12-29).
                What is cut is not there.
    code        every line of the definitions that is not only a comment (as the parser tells it).
    full        also the comment lines, and the comments, decorators and annotations above the definition.
    miss        without the code: the follow-up that the output names (follow.py), else `rg -A 20` and reading on.
                Without only comment lines: one read of those lines. A project search over the command limit
                is cut like any command and repeated in the file that holds the definition, for every tool.

The two PLAIN lines are an agent with no special tool: see plain() for their rules.

Per cell the bytes and calls the agent pays, the same bytes with comment lines removed from every output by one
parser-based filter, and the uncut bytes. The calls of readdef (`--code`, comment lines and
docstrings) and ast-outline (`--no-doc`, the doc comments above a definition) are repeated with their own option for
one more figure; the other tools have none.
"""

import collections
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
import typing

import follow
import size
import speed
from tools import adapters, serena_mcp

TOOLS = ("readdef", "ast-outline", "probe", "tilth", "serena", "octocode", "pitlane", "cona", "sem")
MCP = ("tilth", "serena", "octocode", "pitlane", "sem")
PLACES = ("file", "area", "folder")  # BENCH_PLACES names the ones to measure, comma separated
# "area": the name with the folder of the unit a caller would name, one rule per repository, over the path inside the
# project. A rule that gives no folder means the whole project.
AREA_RULES = {
    "python": "`components/<x>` of `homeassistant` or `tests`; else the first two folders of the path",
    "typescript": "the first two folders of the path (`src/<x>`, `tests/<x>`)",
    "javascript": "the first two folders of the path (`lib/<x>`)",
    "rust": "the crate: `crates/<x>`; else the first folder of the path",
    "go": "the package: the file's folder",
    "java": "the Maven module: the nearest folder above the file with a `pom.xml`",
    "kotlin": "the Gradle module: the nearest folder above the file with a `build.gradle` or `build.gradle.kts`",
    "c": "the first folder of the path, the first two under `deps`, `modules`, `tests` and `utils`",
    "bash": "the first folder of the path, the first two under `deps`, `modules`, `tests` and `utils`",
    "cpp": "the first folder of the path inside the project (`db`, `util`, `include`, `test`)",
}
MANIFESTS = {"java": ("pom.xml",), "kotlin": ("build.gradle", "build.gradle.kts")}
# No special tool: Claude Code's own Grep and Read, simulated by plain() by these rules.
PLAIN = ("no tool: Grep, Read a window", "no tool: Grep, Read the file")
WINDOW = 80  # lines of one Read
GREP_LINES = 250  # Grep's default head_limit
READ_BYTES = 100_000  # Read's 25,000 tokens a call, at 4 bytes a token
READ_FILE_BYTES = 256 * 1024  # a larger file cannot be read whole
READ_REFUSED = b"File content exceeds maximum allowed size (256KB). Use offset and limit to read a portion.\n"
# The options of the tools themselves that leave comment text out.
OWN_OPTIONS = {"readdef": "--code", "ast-outline": "--no-doc"}
CLI_LIMIT, CLI_PREVIEW = 30_000, 2_000
CLI_FAILED_LIMIT = 10_000
MCP_LIMIT = 50_000  # characters; the 25,000 tokens of the other limit are more than that
MCP_FAILED_LIMIT, MCP_FAILED_KEPT = 11_000, 5_000
SAVED = b"\n[Output too large: the full text is saved to a file in the session folder]\n"  # the message in its place
NUMBER = re.compile(rb"^ *\d+(?: *[:\t|]| |$)")
COMMENT_KINDS = {
    "rust": ("line_comment", "block_comment"),
    "java": ("line_comment", "block_comment"),
    "kotlin": ("line_comment", "multiline_comment"),
}


def cut(mcp, data, failed):
    """What of one result reaches the agent."""
    if mcp:
        if failed and len(data) > MCP_FAILED_LIMIT:
            return data[:MCP_FAILED_KEPT] + data[-MCP_FAILED_KEPT:]
        return SAVED if len(data) > MCP_LIMIT else data
    if failed and len(data) > CLI_FAILED_LIMIT:
        half = CLI_FAILED_LIMIT // 2
        return data[:half] + data[-half:]
    return data[:CLI_PREVIEW] + SAVED if len(data) > CLI_LIMIT else data


class Reply:
    """One request to a tool: per call its result (bytes, whether it failed), and the text of the calls."""

    def __init__(self, results=(), calls=()):
        self.results, self.calls = list(results), list(calls)

    def seen(self, mcp):
        return [cut(mcp, data, failed) for data, failed in self.results]


def command_reply(command, cwd=None):
    done = subprocess.run(command, capture_output=True, check=False, cwd=cwd)
    data = done.stdout + (done.stderr if done.returncode else b"")
    return Reply([(data, bool(done.returncode))], [shlex.join(command)])


class Tools:
    def __init__(self, language, chosen):
        self.language = language
        self.rivals = {tool: rival for tool, rival in adapters.load(language).items() if tool in chosen}
        self.names = [t for t in chosen if t not in adapters.TOOLS or t in self.rivals]
        if "serena" in self.names and language not in serena_mcp.SERVERS:
            self.names.remove("serena")
        self.serena = serena_mcp.Serena(language) if "serena" in self.names else None
        self.tilth = adapters.Client(["tilth-bin", "--mcp"]) if "tilth" in self.names else None
        self.hello = {}

    def ask(self, tool, where, name, count=None):
        """The first call for `name` in `where`; `count` is set on a follow-up: the entries the output listed."""
        if tool in ("readdef", "ast-outline"):
            command = [*size.READDEF, name, where] if tool == "readdef" else ["ast-outline", "show", where, name]
            return command_reply(command)
        if tool == "probe":
            if pathlib.Path(where).is_file():
                return command_reply(["probe", "extract", "--allow-tests", "-o", "plain", f"{where}#{name}"])
            return command_reply(["sh", "-c", speed.PROBE_FOLDER, "sh", name, where])
        if tool == "tilth":
            arguments = {"query": name, "scope": os.path.abspath(where)}
            if count:
                arguments["expand"] = min(count, 10)
            assert self.tilth
            text, failed = self.tilth.call("tilth_search", arguments)
            return Reply([(text.encode(), failed)], [json.dumps(arguments)])
        if tool == "serena":
            assert self.serena
            answer, failed = self.serena.find(name, where)
            return Reply([(answer.encode(), failed)], [json.dumps({"name": name, "relative_path": where})])
        rival = self.rivals[tool]
        definitions = adapters.PITLANE_LIMITS[1] if tool == "pitlane" and count else 1
        answer = rival.find([(where, [name])], definitions)
        return Reply(
            [(data, False) for data in answer.outputs],
            [json.dumps(arguments) for _, arguments in answer.calls],
        )

    def follow(self, tool, found, text, name, file, *, base):
        place, count = found
        if tool == "octocode" and count is None:  # the next page of the listing
            return command_reply(["octocode-mcp", "structureSearch", place])
        if tool == "octocode":
            ranges = follow.octocode_rows(text, name, file, base)
            query = {"queries": [{"path": file, "ranges": ranges}]}
            return command_reply(["octocode-mcp", "localFetch", json.dumps(query)])
        return self.ask(tool, place, name, count)

    def close(self):
        for server in (*self.rivals.values(), self.serena, self.tilth):
            if server:
                server.close()


def code_texts(data):
    """The result as lines of text: the strings of a JSON answer, else the text itself."""
    try:
        found, todo = [], [json.loads(data)]
    except ValueError:
        return data
    while todo:
        value = todo.pop(0)
        if isinstance(value, str):
            found.append(value)
        elif isinstance(value, dict):
            todo[:0] = value.values()
        elif isinstance(value, list):
            todo[:0] = value
    return "\n\0\n".join(found).encode()


def area(language, file):
    """The folder of AREA_RULES for `file`, relative to the sample folder as `file` is."""
    parts = file.split("/")
    project = parts[:1] if language in ("c", "cpp") else []  # several repositories side by side
    folders = parts[len(project) : -1]
    if language in MANIFESTS:
        depth = next(
            (
                n
                for n in range(len(folders), 0, -1)
                if any(pathlib.Path(*folders[:n], name).is_file() for name in MANIFESTS[language])
            ),
            0,
        )
    elif language == "python":
        depth = 3 if folders[:1] in (["homeassistant"], ["tests"]) and folders[1:2] == ["components"] else 2
    elif language in ("c", "bash"):
        depth = 2 if folders[:1] and folders[0] in ("deps", "modules", "tests", "utils") else 1
    elif language == "rust":
        depth = 2 if folders[:1] == ["crates"] else 1
    else:
        depth = {"typescript": 2, "javascript": 2, "cpp": 1, "go": len(folders)}[language]
    return "/".join(project + folders[:depth]) or "."


class Source:
    """The lines of a file and which of them hold only a comment."""

    cache: typing.ClassVar[dict] = {}

    def __init__(self, language, file):
        self.lines = pathlib.Path(file).read_bytes().split(b"\n")
        if self.lines[-1] == b"":
            self.lines.pop()
        kinds = COMMENT_KINDS.get(language, ("comment",))
        rule = ", ".join(f"{{kind: {kind}}}" for kind in kinds)
        language = "cpp" if language == "c" and file.endswith((".cc", ".cpp", ".hpp")) else language
        rule = f"{{id: x, language: {language}, rule: {{any: [{rule}]}}}}"
        command = ["ast-grep", "scan", "--inline-rules", rule, "--json=compact", "--", file]
        # No match is exit 0 too: any other is a failed run, not a file without comments.
        scan = subprocess.run(command, capture_output=True, check=True)
        inside = {}  # line: the bytes of it that are comment
        for match in json.loads(scan.stdout):
            start, end = match["range"]["start"], match["range"]["end"]
            for i in range(start["line"], end["line"] + 1):
                line = self.lines[i] if i < len(self.lines) else b""
                first = start["column"] if i == start["line"] else 0
                last = end["column"] if i == end["line"] else len(line.decode(errors="replace"))
                inside.setdefault(i + 1, []).append((first, last))
        self.comments = set()
        for number, spans in inside.items():
            text = list(self.lines[number - 1].decode(errors="replace"))
            for first, last in spans:
                text[first:last] = " " * len(text[first:last])
            if not "".join(text).strip():
                self.comments.add(number)

    @classmethod
    def of(cls, language, file):
        if file not in cls.cache:
            cls.cache[file] = cls(language, file)
        return cls.cache[file]

    def comment_texts(self):
        """The text of the comment lines that no code line of the file also has."""
        comments = {self.lines[n - 1].strip() for n in self.comments}
        return comments - {line.strip() for n, line in enumerate(self.lines, 1) if n not in self.comments}


def without(data, texts):
    """`data` without the lines that are one of `texts`, numbered or not. In a JSON answer the lines are those of its
    strings, where a newline is written as \\n; in any other text a \\n is part of the source and stays.
    """
    try:
        json.loads(data)
    except ValueError:
        escaped = False
    else:
        escaped = True
    # A backslash and the character after it are one unit, so the \\n of a source line's "\\n" is not a newline.
    parts = re.findall(rb"((?:\\[^n]|[^\\\n])*)(\\n|\n|$)", data) if escaped else None
    if parts is None:
        parts = re.findall(rb"([^\n]*)(\n|$)", data)
    kept = bytearray()
    for part, newline in parts:
        line = re.sub(rb"\\(.)", lambda m: b"\t" if m[1] == b"t" else m[1], part) if escaped else part
        if (part or newline) and (NUMBER.sub(b"", line).strip() in texts or line.strip() in texts):
            continue
        kept += part + newline
    return bytes(kept)


def named_files(data):
    return {f for f in re.findall(r"[\w./@+-]+\.[A-Za-z]{1,4}\b", data.decode(errors="replace")) if os.path.isfile(f)}


def holds(tool, seen, lines, spans, texts):
    """Whether the results hold every one of `lines` in `spans`, blank lines and the lines of `texts` aside."""
    printed = b"\n\0\n".join(without(code_texts(data), texts) for data in seen)
    if tool == "cona":  # its lines are " 12 code": without the padded number, they are the file's
        printed = re.sub(rb"(?m)^ *\d+(?: |$)", b"", printed)
    forms = [lines, size.unterminated(lines, spans)] if tool in ("serena", "pitlane", "sem") else [lines]
    return any(size.whole(printed, form, spans, blank=False, cut=tool == "pitlane") for form in forms)


def numbered(lines, numbers):
    """The lines as Read shows them."""
    return b"".join(b"%d\t%s\n" % (n, lines[n - 1]) for n in numbers)


def plain(tool, file, where, *, pattern, lines, named):
    """The replies to Grep for the definition and then Read, as an agent without a special tool gets them.

    Grep asks for the pattern of the `rg` fallback in `where`. From the listed hits the agent takes those in `file`
    that are definitions of the name; when the line limit left one out, it repeats the search in that file. Read
    then gives either windows of WINDOW lines from each hit until the end of the definition is in sight, or the whole
    file and, past the limit of one call, windows for what that did not hold.
    """
    results, calls = [], []

    def grep(path):
        command = ["rg", "--no-config", "--sort", "path", "-n", "-e", pattern, "--", path]
        out = subprocess.run(command, capture_output=True, check=False).stdout.splitlines(keepends=True)
        data = re.sub(rb"(?m)^\./", b"", b"".join(out[:GREP_LINES]))
        results.append((data, False))
        arguments = {"pattern": pattern, "path": os.path.abspath(path), "output_mode": "content", "-n": True}
        calls.append(json.dumps(arguments))
        return data

    def read(data, **part):
        results.append((data, False))
        calls.append(json.dumps({"file_path": os.path.abspath(file), **part}))

    listed = grep(where)
    start = b"" if where == file else re.escape(os.fsencode(file)) + b":"
    if not all(re.search(rb"(?m)^" + start + b"%d:" % hit, listed) for hit, _ in named):
        grep(file)
    seen = set()
    if tool == PLAIN[1]:
        if pathlib.Path(file).stat().st_size > READ_FILE_BYTES:
            read(READ_REFUSED)
        else:
            size_read = 0
            for n, line in enumerate(lines, 1):
                size_read += len(b"%d\t%s\n" % (n, line))
                if size_read > READ_BYTES:
                    break
                seen.add(n)
            read(numbered(lines, sorted(seen)))
    for first, limit, new in size.reads(lines, named, seen, WINDOW):
        read(numbered(lines, sorted(new)), offset=first, limit=limit)
        seen |= new  # reads() counts them too
    return results, calls, seen


def fall_back(file, pattern, lines, named, folder):
    """Bytes and calls of `rg -A 20` and reading on as the agent gets them, and the uncut bytes. A search over the
    folder above the command limit is cut to its preview; the search is then repeated in the one file.
    """
    size_read, calls = size.read_on(file, pattern, lines, named, folder=folder)
    if folder:
        command = ["rg", "--no-config", "-n", "-A", "20", "-e", pattern, "--null", "--", folder]
        if len(subprocess.run(command, capture_output=True, check=False).stdout) > CLI_LIMIT:
            in_file, more = size.read_on(file, pattern, lines, named)
            return CLI_PREVIEW + len(SAVED) + in_file, 1 + more, size_read
    return size_read, calls, size_read


def cell(tools, tool, language, place, file, *, name, spans):
    source = Source.of(language, file)
    lines = source.lines
    searched_in = speed.searched(language, file)
    where = {"file": file, "area": area(language, file), "folder": searched_in}[place]
    base = (searched_in, where) if place == "area" else (searched_in,)
    pattern = size.PATTERNS[language].format(re.escape(name))
    named = [(next(i for i in range(a, b + 1) if re.search(pattern.encode(), lines[i - 1])), b) for a, b in spans]
    leads = [size.above(language, lines, a) for a, _ in spans]
    wide = [(lead, b) for lead, (_, b) in zip(leads, spans, strict=True)]
    only_code = [b"" if n in source.comments else line for n, line in enumerate(lines, 1)]
    comments = source.comment_texts()
    mcp = tool in MCP

    if tool in PLAIN:
        results, calls, numbers = plain(tool, file, where, pattern=pattern, lines=lines, named=named)
        seen = [data for data, _ in results]  # within their limits already
        listed = [re.sub(rb"(?m)^[^:\n]+:(?=\d+:)", b"", seen[0])]  # without the path before each hit
        first_code = holds(tool, listed, only_code, spans, comments)
        first_full = first_code and holds(tool, listed, lines, wide, set())
        has_code = True
        # From the line of the name on: what is above it counts as a comment or decorator does.
        assert all(n in numbers for hit, b in named for n in range(hit, b + 1) if lines[n - 1].strip()), (file, name)
    else:
        reply = tools.ask(tool, where, name)
        results, seen, calls = list(reply.results), reply.seen(mcp), list(reply.calls)
        has_code = holds(tool, seen, only_code, spans, comments)
        first_code = has_code
        first_full = has_code and holds(tool, seen, lines, wide, set())
    asked, latest = set(), seen
    while not has_code and len(asked) < follow.STEPS + follow.PAGES:
        text = b"\n".join(latest).decode(errors="replace")
        found = follow.target(tool, text, name, file, base)
        if not found or found[0] in asked:
            break
        asked.add(found[0])
        more = tools.follow(tool, found, text, name, file, base=base)
        results += more.results
        latest = more.seen(mcp)
        seen += latest
        calls += more.calls
        has_code = holds(tool, latest, only_code, spans, comments)

    searched, search_calls, search_uncut = 0, 0, 0
    if not has_code:
        folder = None if place == "file" else where
        searched, search_calls, search_uncut = fall_back(file, pattern, lines, named, folder)
    texts = set(comments)
    for other in named_files(b"\n".join(seen)) - {file}:
        texts |= Source.of(language, other).comment_texts()
    paid = sum(map(len, seen))
    code = {
        "bytes": paid + searched,
        "filtered": sum(len(without(data, texts)) for data in seen) + searched,
        "uncut": sum(len(data) for data, _ in results) + search_uncut,
        "calls": len(calls) + search_calls,
    }
    if option := OWN_OPTIONS.get(tool):
        bare = [command_reply([*shlex.split(call), option]).seen(mcp)[0] for call in calls]
        code["own"] = sum(map(len, bare)) + searched
    # What is still missing of the lines with their comments: the lines above and the comment lines, one read.
    extra = 0
    if not (has_code and holds(tool, seen, lines, wide, set())):
        shown = {line.strip() for data in seen for line in code_texts(data).split(b"\n")}
        shown |= {NUMBER.sub(b"", line).strip() for line in shown}
        if has_code:
            missing = [n for a, b in wide for n in range(a, b + 1) if lines[n - 1].strip() not in shown]
        else:  # the search starts at the line of the name
            missing = [n for lead, (hit, _) in zip(leads, named, strict=True) for n in range(lead, hit)]
        extra = size.as_read(lines, missing)
    full = {key: value + extra for key, value in code.items() if key not in ("calls", "own")}
    full["calls"] = code["calls"] + bool(extra)
    return {
        "first": {"code": first_code, "full": first_full},
        "asked_again": len(asked),
        "searched": bool(searched),
        "code": code,
        "full": full,
        "call_bytes": sum(len(call.encode()) for call in calls),
    }


def main():
    language, listing, out, *chosen = sys.argv[1:]
    files = [f for f in pathlib.Path(listing).read_bytes().decode().split("\0") if f and pathlib.Path(f).is_file()]
    items, total = size.drawn(language, files)
    tools = Tools(language, [*(chosen or TOOLS), *PLAIN])
    places = os.environ.get("BENCH_PLACES", ",".join(PLACES)).split(",")
    sizes = collections.Counter()  # folder: sampled files under it
    for file in files:
        folders = pathlib.PurePath(file).parts[:-1]
        sizes.update(["." if not folders else "/".join(folders[:n]) for n in range(1, len(folders) + 1)])
        sizes.update(["."] if folders else [])
    rows = []
    for number, ((file, name), spans) in enumerate(items, 1):
        lines = Source.of(language, file).lines
        pattern = size.PATTERNS[language].format(re.escape(name)).encode()
        if not all(any(re.search(pattern, lines[i - 1]) for i in range(a, b + 1)) for a, b in spans):
            continue  # size.py leaves these out too
        cells = {
            tool: {place: cell(tools, tool, language, place, file, name=name, spans=spans) for place in places}
            for tool in tools.names
        }
        folder = area(language, file)
        about = {
            "folder": folder,
            "files": sizes[folder],
            "own_single": folder == (os.path.dirname(file) or ".") and sizes[folder] == 1,
            "whole": folder == speed.searched(language, file),
        }
        rows.append({"item": [file, name], "spans": spans, "area": about, "tools": cells})
        print(f"{language}: {number}/{len(items)}", flush=True)
    tools.close()
    summary = {"functions": len(rows), "of": total, "tools": tools.names, "area_rule": AREA_RULES[language]}
    pathlib.Path(out).write_text(json.dumps({"summary": summary, "rows": rows}))


if __name__ == "__main__":
    main()
