"""What belongs to a definition: its lines, container, comment and the function around a line; it prints no
block."""

import contextlib
import os
import re
import sys
from bisect import bisect_left
from collections.abc import Iterable

from readdef_astgrep import (
    C_SUFFIXES,
    ScanError,
    name_of,
    no_config,
    not_read,
    one_spelling,
    report_unsearched,
    room_for,
    scan,
    scan_files,
)
from readdef_find import say_not_utf_8, search, unbalanced
from readdef_rules import FILE_PATTERN, PLUGINS, TOP_LEVEL, comment_rules, rules, statement_rules
from readdef_source import (
    INDENT_COMMENT,
    PARSED_COMMENTS,
    blanked,
    braces_around,
    comment_spans,
    has_definitions,
    is_function,
    is_module,
    language_of,
    languages_of,
    long_class,
    markup_left_open,
    present_languages,
    script_suffix,
)
from readdef_state import CALL, Def
from readdef_text import (
    LISTED,
    blank,
    blank_spans,
    closing,
    indent,
    lazy,
    normalized,
    not_stdin,
    on_one_line,
    one_line_name,
    read_lines,
    same_build,
    total_lines,
)

# Between a container's name and a name; not inside backticks, and `#` only after a name, so `A.#x` keeps its `#x`.
SEPARATOR = lazy(r"(?:::|\.|(?<=[\w$`])#)(?=[^`]*(?:`[^`]*`[^`]*)*$)")


# What stands before the own name of a JavaScript function or class that is a value.
OWN_NAME = lazy(r"=\s*(?:async\s+)?(?:function(?![\w$])\s*\*?|class(?![\w$]))\s*$")


# A name with several definitions in searched folders that have more than LINES lines together has LISTED of their
# places printed, without source. An extra call costs as much as about 180-330 unneeded lines (measured: re-read
# context of 8,200 tokens weighted, 7-13 tokens a line, 28 later turns that re-send the text).
LINES = 250


# A comment above a definition is printed with it up to this many lines, in whole comment blocks.
COMMENT_LINES = 30
# `export` on a line of its own above a JavaScript or TypeScript definition.
EXPORT = lazy(r"\s*export(\s+default)?\s*$")
# A comment at the start of a file with one of these words is the file's, not its first definition's.
LICENCE = lazy(r"copyright|licen[cs]e|spdx", re.I)


# Around the line of a FILE:LINE whose definition does not fit a call, at most this many lines on each side.
AROUND = 40


# The words that start a new top-level definition in Kotlin, with the modifiers that may precede them; a class
# header the grammar cut at its name ends where one of these starts.
KOTLIN_NEXT = lazy(
    r"\s*(?:(?:public|private|internal|protected|abstract|open|sealed|data|enum|annotation|value|inner|companion"
    r"|expect|actual|external|tailrec|operator|infix|suspend|override|final|const|lateinit)\s+)*"
    r"(?:fun|class|object|interface|val|var|typealias|import|package)\b"
)


# What may stand between a cut class header and the `(` of its primary constructor: annotations and a visibility
# modifier, which Kotlin allows only with the word `constructor`, or nothing.
KOTLIN_CONSTRUCTOR = lazy(
    r"\s*(?:(?:(?:@[\w.:]+(?:\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))?|public|private|protected|internal)\s+)*"
    r"constructor\s*)?\("
)
# A string, raw string, character or backticked name, in a text without comments: a bracket in one does not count.
KOTLIN_LITERAL = lazy(
    r""""{3}[\s\S]*?"{3,}|"(?:\\.|\$\{[^{}\n]*\}|[^"\\\n])*"|'(?:\\u[0-9a-fA-F]{4}|\\.|[^'\\\n])'|`[^`\n]*`"""
)


def kotlin_class_end(path: str, last: int) -> int:
    """The last line of the Kotlin class whose header ends at `last`: over the comment, the annotations and the
    primary constructor on the lines below its name, its supertypes, to the closing brace of its body. The grammar
    cuts such a class at its name — a KDoc between the name and an annotated constructor reads as the end of the
    declaration. `last` unchanged when no primary constructor comes next."""
    if path not in CALL.kotlin:
        try:
            code = "\n".join(blanked(path)[1])
            CALL.kotlin[path] = KOTLIN_LITERAL.sub(lambda m: blank(m[0]), code).split("\n")
        except OSError:
            CALL.kotlin[path] = []
    # From the line after the header; comments and literals are blanked.
    text = "\n".join(CALL.kotlin[path][last:])
    head = KOTLIN_CONSTRUCTOR.match(text)
    if not head:
        return last
    end = closing(text, head.end() - 1, "(", ")")
    if end < 0:
        return last
    if re.compile(r"\s*(?::|where\b|\{)").match(text, end + 1):
        depth, i = 0, end + 1
        while i < len(text):
            c = text[i]
            if depth == 0:
                if c == "{":
                    end = max(end, closing(text, i, "{", "}"))
                    break
                # an outer block ends, or the next definition starts: no body
                if c in "}@" or (c == "\n" and KOTLIN_NEXT.match(text, i)):
                    break
            depth += (c == "(") - (c == ")")
            if not c.isspace():
                end = i
            i += 1
    return last + 1 + text.count("\n", 0, end)


def spans(matches: list[dict]) -> dict[tuple[str, int, int, str], tuple[int, int]]:
    """The first and last line of each definition, by name_of() it. A Kotlin class the grammar cut at its name is
    extended over its constructor and body (kotlin_class_end)."""
    lines: dict[tuple[str, int, int, str], tuple[int, int]] = {}
    for m in matches:
        key = name_of(m)  # the matches that are about one definition hold the same name node
        end = m["range"]["end"]
        # A #define ends behind its line break, at column 0 of the next line.
        a, b = m["range"]["start"]["line"] + 1, end["line"] + (end["column"] > 0)
        if m.get("ruleId") == "kotlin-class":
            b = max(b, kotlin_class_end(m["file"], b))
        first, last = lines.get(key, (a, b))
        lines[key] = min(a, first), max(b, last)
    return lines


def is_variable(match: dict) -> bool:
    """Whether a match is about a constant or variable, not a function, class, type or macro."""
    return match.get("ruleId", "").endswith("-var") or "S" in match["metaVariables"]["single"]


def definitions(
    matches: list[dict], cleaned: list[dict]
) -> tuple[dict[str, set[tuple[str, int, int]]], set[tuple[str, str, int, int]], set[tuple[str, int, int]]]:
    """Each name's definitions as (file, first line, last line), from the first decorator, attribute or template on,
    those that are only variables as (name, file, first line, last line), and those of the first search whose last line
    the second one does not confirm.

    `cleaned` are the matches of the second search. Where both searches found a definition, its last line is the
    second's, unless that one cuts it.
    """
    lines = spans(matches)
    first, confirmed = list(lines), set()
    piece_of = {name_of(m): m["piece"] for m in cleaned}
    for key, (a, b) in spans(cleaned).items():
        path, _, _, name = key
        piece = piece_of[key]
        while a - 1 in piece.macro:  # macros on the lines before are part of the definition
            a -= 1
        if key in lines:
            start, stop = lines[key]
            # A piece ends at a `}` in the first column, which the `if` of a body may have too.
            if unbalanced(piece.code, piece.left_out, a, b):
                continue
            # Of the two starts the earlier, unless a line between them ends something else or is before the piece.
            early, late = sorted((a, start))
            a = early if all(n > piece.offset and n not in piece.ends for n in range(early, late)) else late
            # A branch that the second search left out can hold the rest of the body.
            if b < stop and all(n in piece.left_out for n in range(b + 1, stop + 1)):
                b = stop
            if b == stop:
                confirmed.add(key)
        else:
            # A part of what the first search has under this name: a piece can end inside a definition.
            same = [span for other, span in lines.items() if (other[0], other[3]) == (path, name)]
            if any(start == a and b <= end for start, end in same):
                continue
            # What only the first search can see, in a branch that the second one left out, under the same name.
            unseen = {
                other: end
                for other, (start, end) in lines.items()
                if (other[0], other[3]) == (path, name)
                and other[1] + 1 in piece.left_out
                and start <= b
                and a <= end
                # Only a function: what a type holds under its own name, its constructors, is not the type again.
                and piece.code[key[1]][key[2] + len(name) :].lstrip().startswith("(")
            }
            # Ending on the same line, both are one definition with a header in each branch. Otherwise the second
            # search read past a branch into code that is not this definition's.
            if any(end != b for end in unseen.values()):
                continue
            for other in unseen:
                del lines[other]
        lines[key] = a, b
    # A name node that also one other match is about, such as an arrow function, is no variable.
    others = {name_of(m) for m in matches + cleaned if not is_variable(m)}
    found: dict[str, set[tuple[str, int, int]]] = {}
    variables: set[tuple[str, str, int, int]] = set()
    kept: set[tuple[str, str, int, int]] = set()
    for key, (a, b) in lines.items():
        path, _, _, name = key
        found.setdefault(name, set()).add((path, a, b))
        (kept if key in others else variables).add((name, path, a, b))
    doubt = {(key[0], *lines[key]) for key in first if key in lines and key not in confirmed}
    return found, variables - kept, doubt


def notes_for(
    matches: list[dict], wanted: dict[str, set[tuple[str, int, int]]]
) -> dict[tuple[str, int, int], list[str]]:
    """Lines to print under a block: a Go constant's group, and where else a Python or bash name is assigned.

    `wanted` are the definitions of each request. Takes from it every assignment of a name but the first one in each
    file, so that `Class.name` keeps the first one in the class.
    """
    notes: dict[tuple[str, int, int], list[str]] = {}
    for m in matches:
        # The brackets of a Go constant's group, see rules().
        found = m["metaVariables"].get("multi", {}).get("secondary", [])
        brackets = {node["text"]: node["range"] for node in found if node["text"] in ("(", ")")}
        if m.get("ruleId") == "go" and len(brackets) == 2:
            first, last = brackets["("]["start"]["line"] + 1, brackets[")"]["end"]["line"] + 1
            span = m["file"], m["range"]["start"]["line"] + 1, m["range"]["end"]["line"] + 1
            notes[span] = [f"in group {m['file']}:{first}-{last}"]
    assigned = spans([m for m in matches if m.get("ruleId") in ("python-var", "bash-var")])
    for request, asked in wanted.items():
        name = SEPARATOR.split(request)[-1]
        first: dict[str, tuple[str, int, int]] = {}
        again: dict[str, list[str]] = {}
        dropped: set[tuple[str, int, int]] = set()
        for (path, _, _, other), (a, b) in sorted(assigned.items()):
            span = path, a, b
            if other == name and span in asked and first.setdefault(path, span) != span:
                dropped.add(span)
                again.setdefault(path, []).append(f"{one_line_name(path)}:{a}")
        wanted[request] = asked - dropped
        for path, places in again.items():
            more = f" and {len(places) - LISTED} more" if len(places) > LISTED else ""
            note = f"{name} also assigned: {', '.join(places[:LISTED])}{more}"
            if note not in notes.setdefault(first[path], []):
                notes[first[path]].append(note)
    return notes


def too_long(spans: list[tuple[str, int, int]]) -> bool:
    """One definition is printed whole, however long."""
    return len(spans) > 1 and total_lines(spans) > LINES


def fitting(spans: list, taken: list) -> set:
    """`taken`, and each of `spans`, in their order, that fits in LINES with it and those before."""
    whole = list(taken)
    for span in spans:
        if total_lines([*whole, span]) <= LINES:
            whole.append(span)
    return set(whole)


def places(matches: list[dict]) -> dict[tuple[str, str], list[tuple[int, int]]]:
    """(file, name) -> the line and column of each of its name nodes, in order."""
    at: dict[tuple[str, str], list[tuple[int, int]]] = {}
    for path, line, column, name in sorted(map(name_of, matches)):
        at.setdefault((path, name), []).append((line + 1, column))
    return at


def define(at: dict[tuple[str, str], list[tuple[int, int]]], name: str, span: tuple[str, int, int]) -> Def:
    """The definition of `name` at `span`, with where its name is, from places()."""
    path, first, last = span
    named = at.get((path, name), [])
    i = bisect_left(named, (first,))
    return Def(path, first, last, name, *(named[i] if i < len(named) and named[i][0] <= last else (first, 0)))


def outline(
    paths: list[str], *, what: str = "not searched", variables: bool = False
) -> tuple[dict[str, list[Def]], bool, set[str], set[str], set[tuple[str, int, int]]] | None:
    """Every function, class, type and macro in each of the files `paths`, what holds another first; whether the second
    search of C and C++ failed, which of the files were not searched, which of them ast-grep crashed on, and
    definitions()'s doubtful ends. With `variables`, the module-level constants and variables too, which is what
    --outline lists. None when ast-grep fails.
    `what` starts the line that says why a file is not searched.
    """
    every = rules([""], variables=variables, languages=languages_of(paths))
    searched = search(paths, every, [""])
    if searched is None:
        return None
    matches, stderr, lost, cleaned, cut = searched
    files = {m["file"] for m in matches}
    one_spelling(matches + cleaned, paths)
    skipped = report_unsearched(stderr, paths, files, [], lost, what=what)
    at = places(matches + cleaned)
    back = {not_stdin(path): path for path in paths}  # the spelling one_spelling gave -> the path as given
    defs: dict[str, list[Def]] = {path: [] for path in paths}
    found, _, doubt = definitions(matches, cleaned)
    for name, spans in found.items():
        for span in spans:
            defs[back.get(span[0], span[0])].append(define(at, name, span))
    for listed in defs.values():
        listed.sort(key=lambda d: (d.first, -d.last, d.line, d.column))
    return defs, cut, skipped, not_read(lost), doubt


def statements_in(paths: list[str]) -> dict[str, list[tuple[int, int]]] | None:
    """The top-level statements of each of `paths` as (first line, last line), from one ast-grep run with the rules
    of statement_rules(). None when ast-grep fails; a file ast-grep did not search has no entry.

    C and C++ files are scanned directly, not through search(): the second search of C and C++ expects the N meta
    variable of the definition rules, which the statement rules do not capture. The other files go through
    search(), which copies a script file without a suffix to a temporary folder with one, so that ast-grep reads
    it; scan() alone would skip it."""
    known = [path for path in paths if has_definitions(path) and language_of(path) in TOP_LEVEL]
    if not known:
        return {}
    c_like = [p for p in known if os.path.splitext(p)[1][1:] in C_SUFFIXES]
    other = [p for p in known if p not in c_like]
    spans: dict[str, list[tuple[int, int]]] = {}

    def collect(matches: list[dict]) -> None:
        for m in matches:
            if m.get("ruleId", "").endswith("-error"):
                continue
            path = m["file"]
            first = m["range"]["start"]["line"] + 1
            end = m["range"]["end"]
            # A Rust doc comment and a C `#define` take their line break, so they end at column 0 of the next line.
            last = max(first, end["line"] + (end["column"] > 0))
            spans.setdefault(path, []).append((first, last))

    if other:
        languages = languages_of(other) or present_languages(other)
        rules_text = statement_rules(languages & set(TOP_LEVEL))
        if rules_text:
            searched = search(other, rules_text, [""], noun="statement")
            if searched is None:
                return None
            collect(searched[0])
    if c_like:
        languages = languages_of(c_like) or present_languages(c_like)
        rules_text = statement_rules(languages & set(TOP_LEVEL))
        if rules_text:
            config = no_config()  # else ast-grep reads the sgconfig.yml above the current folder
            command = ["ast-grep", "scan", "--inline-rules", rules_text, "--json=compact"]
            command += ["--no-ignore", "hidden", "--inspect=entity", "--config", config, "--"]
            try:
                matches, _, _, _ = scan(command, c_like, room_for(config, rules_text))
            except ScanError:
                return None
            collect(matches)
    for listed in spans.values():
        listed.sort()
    return spans


def statement_at(spans: list[tuple[int, int]], line: int) -> tuple[int, int] | None:
    """The (first line, last line) of the statements in `spans` that hold `line`, or None when none does. Two
    statements can share a line, as one and the comment after it do: the line then stands for both."""
    holding = [(a, b) for a, b in spans if a <= line <= b]
    return (min(a for a, _ in holding), max(b for _, b in holding)) if holding else None


def containers(definition: Def, defs: list[Def], lines: list[str], code: list[str]) -> list[str]:
    """The names of what `definition` is in, outermost first. `defs`, `lines` and `code` are its file's."""
    suffix = os.path.splitext(definition.path)[1][1:]
    names = []
    if suffix == "rs" or suffix in C_SUFFIXES:
        names = braces_around(code, definition.line, definition.column)
    if (pattern := FILE_PATTERN.get(suffix)) is not None:  # a definition that names what the whole file is
        names = [d.name for d in defs if d.line != definition.line and pattern.search(lines[d.line - 1][: d.column])]
    names += [
        d.name
        for d in defs
        if d.first <= definition.first
        and definition.last <= d.last
        and not is_module(d, lines)  # braces_around() names it
        and (d.line, d.column) < (definition.line, definition.column)
        # In `a.x = function y() {}` what is inside is in x: y is the same function.
        and not (
            OWN_NAME.search(lines[d.line - 1][: d.column])
            and any((o.first, o.last) == (d.first, d.last) and (o.line, o.column) < (d.line, d.column) for o in defs)
        )
    ]
    # What the name's own line says: a Go receiver, or `Class::` and `Type.` before the name.
    before = lines[definition.line - 1][: definition.column]
    if suffix == "go":
        m = re.match(r"\s*func\s*\(\s*(?:\w+\s+)?\*?\s*(\w+)", before)
    else:
        while (shorter := re.sub(r"<[^<>]*>", "", before)) != before:
            before = shorter
        m = re.search(r"((?:[A-Za-z_$][\w$]*\s*(?:::|\.)\s*)+)~?$", before)
    return names + (re.findall(r"[\w$]+", m[1]) if m else [])


def chains(definition: Def, defs: list[Def], lines: list[str], code: list[str]) -> tuple[list[str], ...]:
    """The containers() of `definition` in the three ways a request can name them: as they are, without `prototype`
    and `this`, so that `Foo.x` also names `Foo.prototype.x`, and also without the constructor of a `this.x`.
    """
    chain = containers(definition, defs, lines, code)
    bare = [part for part in chain if part not in ("prototype", "this")]
    short = [
        part
        for part, inner in zip(chain, [*chain, definition.name][1:], strict=True)
        if part not in ("prototype", "this") and (part, inner) != ("constructor", "this")
    ]
    return chain, bare, short


def chains_of(
    name: str, spans: set[tuple[str, int, int]], at: dict[tuple[str, str], list[tuple[int, int]]]
) -> dict[tuple[str, int, int], tuple[list[str], ...]]:
    """chains() of each of `spans`, definitions of `name`; {} when ast-grep fails."""
    outlined = outline(sorted({span[0] for span in spans}))
    if outlined is None:
        return {}
    by_path, _, _, unread, _ = outlined
    files: dict[str, tuple[list[str], list[str]]] = {}
    held: dict[tuple[str, int, int], tuple[list[str], ...]] = {}
    for span in spans:
        path = span[0]
        if normalized(path) in unread:
            continue
        if path not in files:
            try:
                files[path] = blanked(path)
            except (OSError, MemoryError):
                continue
        held[span] = chains(define(at, name, span), by_path[path], *files[path])
    return held


def innermost(ways: tuple[list[str], ...]) -> set[str]:
    """The containers by which `Class.name` asks for the definition that has the chains() `ways`."""
    return {chain[-1] for chain in ways if chain}


def read_comments(path: str, language: str) -> None:
    """Note in CALL.comments the ranges of the comments of `path`, None when ast-grep cannot be asked. For the language
    of a plug-in, the same run reads every file of it that had a match: one run for each file is slow.
    """
    files = {os.path.realpath(path): path}
    if language in PARSED_COMMENTS:
        for other in sorted(CALL.match_files):
            if os.path.splitext(other)[1][1:] in PLUGINS[language].suffixes and os.path.isfile(other):
                files.setdefault(os.path.realpath(other), other)
        files = {real: file for real, file in files.items() if real not in CALL.comments}
    ranges: dict[str, list[dict]] = {real: [] for real in files}
    rule = comment_rules({language})
    command = ["ast-grep", "scan", "--inline-rules", rule, "--json=compact", "--no-ignore", "hidden"]
    try:
        config = no_config()
        matches, _, lost, _ = scan([*command, "--config", config, "--"], list(files.values()), room_for(config, rule))
    except (ScanError, ValueError):
        if len(files) > 1:
            CALL.match_files.clear()  # each file alone from here
            read_comments(path, language)
        else:
            CALL.comments.update(dict.fromkeys(files))
        return
    if language in CALL.bad_comments:  # the run was made without its comment rule, so it says nothing of its comments
        CALL.comments.update(dict.fromkeys(files))
        return
    for m in matches:
        ranges[os.path.realpath(m["file"])].append(m["range"])
    CALL.comments.update(ranges)
    CALL.comments.update(dict.fromkeys(os.path.realpath(file) for group in lost for file in group))


def parsed_comments(path: str, language: str, lines: list[str], shift: int) -> list[tuple[int, int]] | None:
    """Where ast-grep finds the comments of `path` in its `lines` joined; `shift` characters were taken off the first
    line. None when it cannot be asked.
    """
    real = os.path.realpath(path)
    if real not in CALL.comments:
        read_comments(path, language)
    if (found := CALL.comments.get(real)) is None:
        return None
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line) + 1)
    if any(c["end"]["line"] >= len(starts) for c in found):
        return None  # the file got shorter since ast-grep read it

    def offset(place: dict) -> int:
        return max(starts[place["line"]] + place["column"] - (shift if not place["line"] else 0), 0)

    return sorted((offset(c["start"]), offset(c["end"])) for c in found)


def comment_map(path: str) -> tuple[list[str], list[int | None]]:
    """The lines of `path`, and for each what comment fills it: the first line of a `/* */`, 0 for comments of one
    line, -1 for a blank line outside them, None for a line with code. Two empty lists for a file that is not read.
    """
    language = language_of(path)
    try:
        lines = read_lines(path) if language else []
    except OSError:
        lines = []
    if not lines:
        return [], []
    shift = len(lines[0])
    lines[0] = lines[0].removeprefix("\ufeff")  # a byte order mark is not code
    shift -= len(lines[0])
    text = "\n".join(lines)
    comments, templates = comment_spans(text, path, language)
    # The scanner does not know the text of a JSX element; ast-grep does, but takes longer. It cannot tell the language
    # of a script by its `#!` line.
    jsx = language in ("javascript", "tsx") and not script_suffix(path)
    if language in PARSED_COMMENTS or (jsx and any(markup_left_open(text[a:b]) for a, b in comments + templates)):
        parsed = parsed_comments(path, language, lines, shift)
        comments = comments if parsed is None else parsed
    busy = [bool(line.strip()) for line in blank_spans(text, comments).split("\n")]  # the lines with code
    held: list[int | None] = [None if line.strip() else -1 for line in lines]
    number = at = 0
    for start, end in comments:
        number += text.count("\n", at, start)
        at = start
        if busy[number]:  # behind code, to which it then belongs
            continue
        # A plug-in's block comment can start as its line comment does, as Lua's `--[[`.
        block = text.startswith("/*", start) or (language in PARSED_COMMENTS and "\n" in text[start:end])
        kind = number + 1 if block else 0
        for n in range(number, number + text.count("\n", start, end) + 1):
            held[n] = None if busy[n] else kind
    if lines[0].startswith("#!"):
        held[0] = None
    return lines, held


def standalone_lines(data: bytes, spans: list[tuple[int, int]]) -> set[int]:
    """The numbers of the lines of `data` that the comments at the byte `spans` have to themselves: nothing but
    comments stands before one on its first line, nor after it on its last. A `#!` line is no comment.
    """
    code = bytearray(data.removeprefix(b"\xef\xbb\xbf"))
    shift = len(data) - len(code)
    trimmed = []
    for first, end in spans:
        a, b = first - shift, end - shift
        while b > a and data[b + shift - 1] in b"\r\n":  # a Rust doc comment takes its line break along
            b -= 1
        if a >= 0 and not (a == 0 and code.startswith(b"#!")):
            trimmed.append((a, b))
            code[a:b] = re.sub(rb"[^\n]", b" ", code[a:b])
    lines: set[int] = set()
    number, at = 1, 0
    for a, b in sorted(trimmed):
        number += code.count(b"\n", at, a)
        at = a
        end = code.find(b"\n", b)
        if not code[code.rfind(b"\n", 0, a) + 1 : a].strip() and not code[b : end if end >= 0 else None].strip():
            lines.update(range(number, number + code.count(b"\n", a, b) + 1))
    return lines


def leave_out_comments(paths: Iterable[str]) -> None:
    """Note in CALL.left_out, for each of the files `paths` that is not there yet, the lines of its comments. A file
    that ast-grep cannot be asked about keeps its comments.
    """
    files = [path for path in dict.fromkeys(paths) if path not in CALL.left_out and has_definitions(path)]
    if not files:
        return
    CALL.left_out.update((path, set()) for path in files)

    def note(matches: list[dict], _: list[dict]) -> None:
        spans: dict[str, list[tuple[int, int]]] = {}
        for m in matches:
            place = m["range"]["byteOffset"]
            spans.setdefault(m["file"], []).append((place["start"], place["end"]))
        for path in files:
            if (held := spans.get(normalized(path))) is None:
                continue
            # IndexError: the file got shorter since ast-grep read it.
            with contextlib.suppress(OSError, MemoryError, IndexError), open(path, "rb") as f:
                CALL.left_out[path] = standalone_lines(f.read(), held)

    scan_files(files, comment_rules(present_languages(files)), note)


def no_comment_above(path: str, first: int) -> bool:
    """Whether the lines alone show that comment_above() finds nothing, without reading the file for its comments."""
    language = language_of(path)
    if language not in ("python", "bash", "go", "java", "kotlin", "rust", "c", "cpp"):  # not those with `export`
        return False
    try:
        lines = CALL.once(read_lines)(path)  # the line above is mostly all that is needed
    except OSError:
        return False
    if not 1 < first <= len(lines) or "*/" in lines[first - 1]:  # a comment can end on the definition's own line
        return False
    n = first - 2
    while n and not lines[n].strip():
        n -= 1
    above = lines[n].removeprefix("\ufeff").strip()
    if language in ("python", "bash"):
        return bool(above) and not above.startswith("#")
    # In C and C++ a `\` carries a `//` comment on to the next line.
    carried = n > 0 and language in ("c", "cpp") and lines[n - 1].rstrip().endswith("\\")
    return bool(above) and not (above.startswith(("//", "/*")) or "*/" in above or carried)


def comment_above(path: str, first: int) -> tuple[int, int, str]:
    """For a definition that starts on line `first` of `path`: the first line of the comment above it, the first line
    to print, and the line that says which of the comment is not printed, or "".
    """
    if no_comment_above(path, first):
        return first, first, ""
    lines, held = CALL.once(comment_map)(path)
    if first > len(lines):  # not read, or changed
        return first, first, ""
    bare, language = first, language_of(path)
    if language in ("javascript", "typescript", "tsx"):
        while first > 1 and EXPORT.match(lines[first - 2]):
            first -= 1
    blocks: list[list[int]] = []  # the first and last line and the kind of each comment block, the nearest first
    n = first - 1
    while n and (kind := held[n - 1]) is not None:
        # //! and /*! say what is around them, not the item below.
        if language == "rust" and (inner := lines[n - 1].lstrip()).startswith(("//!", "/*!")):
            if inner.startswith("/*!"):  # its lines up to its end are collected already
                end = next((i for i in range(n, first) if "*/" in lines[i - 1]), first)
                blocks = [[max(a, end + 1), b, k] for a, b, k in blocks if b > end]
            break
        if kind >= 0:
            # A block comment is where its first line is.
            if language in INDENT_COMMENT and indent(lines[(kind or n) - 1]) > indent(lines[first - 1]):
                break
            if blocks and blocks[-1][0] == n + 1 and blocks[-1][2] == kind:
                blocks[-1][0] = n
            else:
                blocks.append([n, n, kind])
        n -= 1
    if n == 0 or (n == 1 and lines[0].startswith("#!")):  # nothing but comments up to the start of the file
        blocks = [b for b in blocks if not LICENCE.search("\n".join(lines[b[0] - 1 : b[1]]))]
    if not blocks:  # an `export` line is printed only with the comment above it
        return bare, bare, ""
    printed, used = first, 0
    for i, (start, end, _) in enumerate(blocks):
        used += end - start + 1
        if used > COMMENT_LINES:
            a, b = blocks[-1][0], blocks[i][1]
            return a, printed, f"[comment: {path}:{a}-{b}, {b - a + 1} lines]"
        printed = start
    return printed, printed, ""


def with_comment(span: tuple[str, int, int]) -> tuple[str, int, int]:
    """`span` from the comment above it on, as far as that is printed."""
    path, first, last = span
    _, printed, note = comment_above(path, first)
    if note:
        CALL.not_printed[path, printed] = note
    return path, printed, last


def holds(definition: Def, line: int) -> bool:
    """Whether `line` is in `definition` or in the comment above it."""
    if line > definition.last:
        return False
    return definition.first <= line or comment_above(definition.path, definition.first)[0] <= line


def near_by(lines: list[str], line: int, first: int, last: int, room: int) -> tuple[int, int]:
    """The lines to print around `line` of what runs from `first` to `last` of `lines`: at most AROUND on each side,
    and on each side at most `room` characters as printed, so that `line` itself is printed whatever its neighbours.
    """

    def size(n: int) -> int:
        return len(lines[n - 1].removesuffix(chr(13))) + len(str(n)) + 2

    a = b = line
    before = after = 0
    while a > max(first, line - AROUND) and (before := before + size(a - 1)) <= room:
        a -= 1
    while b < min(last, line + AROUND) and (after := after + size(b + 1)) <= room:
        b += 1
    return a, b


def around(line: int, defs: list[Def], lines: list[str]) -> tuple[tuple | None, list[str], tuple, str] | str:
    """The block to print for `line`, None for none; the list of members to say after it; the first and last line that
    may be printed around `line` when the block leaves it out, and what to say then; or why there is nothing to print.

    `defs` are the file's functions, classes, types and macros. A definition of more than LINES lines is no block.
    """
    defs = [d for d in defs if not is_module(d, lines)]
    holding = [d for d in defs if holds(d, line)]
    if not holding:
        ends = [d for d in defs if d.last < line]
        starts = [d for d in defs if d.first > line]
        near = []
        if ends:
            d = max(ends, key=lambda d: (d.last, -d.first))
            near.append(f"before: {d.name} {d.path}:{d.first}")
        if starts:
            d = min(starts, key=lambda d: (d.first, -d.last))
            near.append(f"after: {d.name} {d.path}:{d.first}")
        return "is in no definition" + (f"; {', '.join(near)}" if near else "")
    inner = min(holding, key=lambda d: (d.last - d.first, -d.first, -d.line, -d.column))
    first = with_comment((inner.path, inner.first, inner.last))[1]
    if not (long := long_class(inner, defs, lines)):
        if inner.last - inner.first < LINES:
            return (first, inner.last), [], (first, inner.last), ""
        return None, [], (first, inner.last), on_one_line(f"readdef: {inner.name} runs {inner.first}-{inner.last}")
    end, members = long
    said = on_one_line(
        f"readdef: {inner.name} runs to line {inner.last}, too long to print around a line; its members:"
    )
    return (first, end), [said, *members], (first, inner.last), ""


def functions_in(
    paths: list[str],
) -> tuple[dict[str, list[Def]], set, bool, dict[str, list[Def]], set[str]] | None:
    """The functions and methods of each of `paths` that may have some, read by one ast-grep run, definitions()'s
    doubtful ends, whether the second search of C and C++ failed, all the definitions of each file,
    and the files ast-grep did not search. None when ast-grep fails.
    """
    known = [path for path in paths if has_definitions(path)]
    unsearched = "not searched for definitions"
    listed_known = set(known)
    say_not_utf_8([path for path in paths if path not in listed_known and language_of(path)], unsearched)
    # A file that an earlier run of this call read is not parsed again, as when the other lines of --callers are in
    # the files of the calls. A run that had something to say is not kept, so that it says it again.
    new = [path for path in known if path not in CALL.definitions]
    defs: dict[str, list[Def]] = {path: CALL.definitions[path][0] for path in known if path in CALL.definitions}
    doubt: set = set().union(*(CALL.definitions[path][1] for path in defs))
    cut, skipped = False, set()
    if new:  # without a file, ast-grep would read the current folder
        said = sys.stdout.tell()
        outlined = outline(new, what=unsearched)
        if outlined is None:
            return None
        read, cut, skipped, _, unsure = outlined
        defs |= read
        doubt |= unsure
        if sys.stdout.tell() == said and not cut and not skipped:
            ends: dict[str, list[tuple[str, int, int]]] = {}
            for span in unsure:
                ends.setdefault(span[0], []).append(span)
            for path, listed in read.items():
                spelled = {d.path for d in listed}
                CALL.definitions[path] = listed, {span for file in spelled for span in ends.get(file, ())}
    functions: dict[str, list[Def]] = {}
    for path in known:
        try:
            lines = read_lines(path)
        except OSError:
            continue
        functions[path] = [d for d in defs[path] if is_function(d, lines)]
    return functions, doubt, cut, defs, skipped


def innermost_defs(
    hits: list[tuple[str, int, str]],
) -> tuple[dict[tuple[str, int], Def], set, bool, dict[str, list[Def]]] | None:
    """For each of `hits` that is in a function or method, by its path and line, the innermost definition that
    holds it, chosen as around() chooses. Then definitions()'s doubtful ends, whether the second search of C
    and C++ failed, and all the definitions of each file that was searched (for telling a hit in a class from one
    outside every definition). None when ast-grep fails.
    """
    numbers: dict[str, list[int]] = {}
    for path, number, _ in hits:
        numbers.setdefault(path, []).append(number)
    found = functions_in(list(numbers))
    if found is None:
        return None
    functions, doubt, cut, defs, skipped = found
    defs = {path: listed for path, listed in defs.items() if path not in skipped}
    inner: dict[tuple[str, int], Def] = {}
    for path, in_file in functions.items():
        for line in numbers[path]:
            holding = [d for d in in_file if holds(d, line)]
            if holding:
                inner[path, line] = min(holding, key=lambda d: (d.last - d.first, -d.first, -d.line, -d.column))
    return inner, doubt, cut, defs


def functions_around(
    hits: list[tuple[str, int, str]],
) -> (
    tuple[
        dict[tuple[str, int], tuple[str, int, int]],
        dict[tuple[str, int, int], str],
        dict,
        set,
        bool,
        dict[str, list[Def]],
    ]
    | None
):
    """For each of `hits` that is in a function or method, by its path and line, the block to print: the innermost one,
    or one around it that is printed for another hit. Then the name of each block, the line of that name,
    definitions()'s doubtful ends, whether the second search of C and C++ failed, and all the definitions of each
    file (for telling a hit in a class from one outside every definition). None when ast-grep fails.
    """
    found = innermost_defs(hits)
    if found is None:
        return None
    defs, doubt, cut, all_defs = found
    inner: dict[tuple[str, int], tuple[str, int, int]] = {}
    names: dict[tuple[str, int, int], str] = {}
    at: dict[tuple[str, int, int], int] = {}
    for key, d in defs.items():
        inner[key] = span = with_comment((d.path, d.first, d.last))
        names[span], at[span] = d.name, d.line
    blocks = set(inner.values())
    for key, (path, a, b) in inner.items():
        holders = [span for span in blocks if span[0] == path and span[1] <= a and b <= span[2]]
        inner[key] = min(holders, key=lambda span: (span[1], -span[2]))
    return inner, names, at, doubt, cut, all_defs


def without_modules(defs: dict[str, list[Def]]) -> dict[str, list[Def]]:
    """The definitions of each file of `defs` without its Rust modules, see is_module()."""
    kept = dict(defs)
    for path, in_file in defs.items():
        if language_of(path) == "rust":
            with contextlib.suppress(OSError):  # print_blocks() says so
                lines = read_lines(path)
                kept[path] = [d for d in in_file if not is_module(d, lines)]
    return kept


same_build("4d157cd6681ee167")
