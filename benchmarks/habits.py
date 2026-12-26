#!/usr/bin/env python3
"""Count how agents read code files in Claude Code's session logs: `python3 benchmarks/habits.py`.

Reads every *.jsonl and *.jsonl.zst below ~/.claude/projects, the latter with zstdcat. Prints totals only, never a path,
a command or anything a log holds. habits.json has the totals behind "How agents read" in README.md, next to this file.
"""

import collections
import glob
import io
import json
import os
import re
import shlex
import subprocess

CODE = re.compile(r"\.(py|js|mjs|cjs|jsx|ts|tsx|go|rs|java|kt|kts|c|h|sh|bash)$")
ROOT = os.path.expanduser("~/.claude/projects")

sizes = collections.defaultdict(list)  # per kind of read, the lines each call asked for
counts = collections.Counter()


def lines_of(path):
    """The lines of a log; OSError when it cannot be read."""
    if not path.endswith(".zst"):
        with open(path, errors="replace") as log:
            yield from log
        return
    # zstdcat's own messages name the file.
    with subprocess.Popen(["zstdcat", "--", path], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        assert process.stdout
        yield from io.TextIOWrapper(process.stdout, errors="replace")
    if process.returncode:
        raise OSError


def add(kind, size=None):
    counts[kind] += 1
    if size is not None and size > 0:
        sizes[kind].append(size)


def number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def context(words):
    """Lines after a hit that an rg or grep call asks for, or 0."""
    after = 0
    for i, word in enumerate(words):
        m = re.fullmatch(r"-[a-zA-Z]*?([AC])(\d*)", word) or re.fullmatch(r"--(after-context|context)(?:=(\d+))?", word)
        if m:
            value = m.group(2) or (words[i + 1] if i + 1 < len(words) else "")
            after = max(after, number(value) or 0)
    return after


HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)(\w+)\1([^\n]*)\n.*?^[ \t]*\2$", re.S | re.M)


def tokens(command):
    """The words and operators of a shell command, a quoted text as one word; ValueError when a quote stays open."""
    lex = shlex.shlex(command, posix=True, punctuation_chars="();<>|&\n")
    lex.whitespace, lex.commenters, lex.whitespace_split = " \t\r", "", True
    return list(lex)


def commands(command):
    """Per command of a shell line the words of the first program of its pipe, and whether it writes to a file."""
    command = HEREDOC.sub(r"\3", command.replace("\\\n", " "))  # the text of a here-document is no command
    try:
        found = tokens(command)
    except ValueError:  # an open quote, such as an apostrophe in a comment: line by line
        found = []
        for line in command.split("\n"):
            try:
                found += [*tokens(line), "\n"]
            except ValueError:
                continue
    words, piped, writes, target = [], False, False, False
    for token in [*found, "\n"]:
        if token and set(token) <= set("();<>|&\n"):
            if set(token) & set("<>"):
                writes |= ">" in token and "&" not in token
                target = True  # the next word is the redirection's file
            elif token == "|":  # noqa: S105 - the pipe sign
                piped = True
            else:
                if words:
                    yield words, writes
                words, piped, writes, target = [], False, False, False
        elif target:
            target = False
        elif not piped:
            words.append(token)


def bash(command):
    """Count the reads and searches of a shell command, each by the first program of its pipe."""
    for words, writes in commands(command):
        name = os.path.basename(words[0])
        code = any(CODE.search(w) for w in words[1:])
        if name == "sed" and code and "-n" in words:
            ranges = [r for w in words[1:] for r in re.findall(r"(\d+),(\d+)p", w)]
            if ranges:
                add("sed -n A,Bp", sum(int(b) - int(a) + 1 for a, b in ranges))
        elif name in ("head", "tail") and code:
            m = re.search(r"(?:^| )-(?:n ?)?(\d+)", " ".join(words[1:]))
            add("head/tail", int(m.group(1)) if m else 10)
        elif name == "cat" and code and not writes:
            add("whole file (cat or Read)")
        elif name in ("rg", "grep"):
            after = context(words[1:])
            # A search of a folder names no file: it counts as one of code only with a file type or a glob.
            typed = code or any(w.startswith(("-t", "--type", "-g", "--glob", "--include")) for w in words[1:])
            if not typed:
                add("search, target unknown (with context)" if after else "search, target unknown (no context)")
            elif after:
                add("search with lines after", after)
            else:
                add("search only")


def tool(name, args):
    """Count one tool call."""
    if name == "Read":
        if not CODE.search(str(args.get("file_path", ""))):
            return
        limit, offset = number(args.get("limit")), number(args.get("offset"))
        if limit:
            add("Read a block", limit)
        elif offset and offset > 1:
            add("Read from a line to the end")
        else:
            add("whole file (cat or Read)")
    elif name == "Bash":
        bash(str(args.get("command", "")))
    elif name == "Grep":
        if args.get("output_mode") != "content":
            add("Grep tool, no content")
            return
        after = max(number(args.get(k)) or 0 for k in ("-A", "-C", "context"))
        if after:
            add("Grep tool with lines after", after)
        else:
            add("Grep tool, matching lines")


def main():
    files = [f for f in glob.glob(f"{ROOT}/**/*.jsonl*", recursive=True) if f.endswith((".jsonl", ".jsonl.zst"))]
    seen, unreadable = set(), 0  # a call that several logs hold counts once
    for path in files:
        try:
            for line in lines_of(path):
                if '"tool_use"' not in line:
                    continue
                try:
                    content = json.loads(line)["message"]["content"]
                except (ValueError, KeyError, TypeError):
                    continue
                for block in content if isinstance(content, list) else []:
                    if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("id") not in seen:
                        seen.add(block.get("id"))
                        if isinstance(block.get("input"), dict):
                            tool(block.get("name"), block["input"])
        except OSError:  # its message would name the file
            unreadable += 1

    print(f"log files {len(files)}, tool calls {len(seen)}")
    if unreadable:
        print(f"{unreadable} log files could not be read in full (a .zst needs zstdcat)")
    for kind, n in counts.most_common():
        values = sorted(sizes.get(kind, []))
        if values:
            q = [values[int(p * (len(values) - 1))] for p in (0.1, 0.25, 0.5, 0.75, 0.9)]
            print(f"{n:7d}  {kind}: lines p10/25/50/75/90 = {q}")
        else:
            print(f"{n:7d}  {kind}")


if __name__ == "__main__":
    main()
