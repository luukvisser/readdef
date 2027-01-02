"""The definitions of a name, with a second look at C and C++ macros and syntax errors; it prints no block."""

import contextlib
import io
import os
import re
import shutil
import sys
from collections import namedtuple
from collections.abc import Iterator

from readdef_astgrep import (
    C_SUFFIXES,
    CONFIG,
    CRASHED,
    OS_ERROR,
    ScanError,
    has_ignore_comment,
    matches_of,
    may_read,
    name_of,
    no_config,
    room_for,
    run,
    scan,
    scan_files,
    scan_scripts,
    status_lines,
)
from readdef_files import PATHS_ROOM, file_list, ripgrep, rule_skipped, say_not_listed, unsearched_line, with_names
from readdef_git import repository
from readdef_rules import PLUGINS, error_rules, root_rules, rules
from readdef_source import (
    C_LITERAL,
    CPP_LITERAL,
    has_definitions,
    language_of,
    languages_of,
    masked,
    present_languages,
    script_suffix,
)
from readdef_state import CALL, say_once
from readdef_text import (
    batches,
    blank_spans,
    cannot_read,
    is_pattern,
    lazy,
    name_rx,
    normalized,
    not_stdin,
    one_line_name,
    said_path,
    same_build,
    several,
    shown,
    slashed,
)

IDENT = lazy(r"[A-Za-z_$][A-Za-z0-9_$]*")


LARGE = 3_000_000  # bytes of a C or C++ file


# Below this many bytes of files searched, the -error rules ride along in the search itself: matching them costs
# less than re-parsing the files in a second run (measured: about 0.03 s per MB of Python searched, against about
# 0.06 s per MB re-parsed plus a run). Above it they stay out — matching them costs every node of every file
# searched — and error_spans() runs them once over the files whose blocks are printed.
RIDE_BYTES = 2_000_000


C_TOKEN = lazy(r"[A-Za-z_]\w*|\d[\w.]*|::|->|[^\w\s]")
# What a macro is called, by convention.
MACRO = lazy(r"_*[A-Z][A-Z0-9_]{2,}")
QUALIFIERS = ("const", "noexcept", "override", "final", "volatile")
SPECIFIERS = ("static", "inline", "extern", "constexpr", "virtual", "explicit", "const", "friend", "typedef")


def macros(code: str) -> Iterator[tuple[int, int]]:
    """Where `code` has a macro that the grammar may not read: an all-capital word, with its (...) if it has one."""
    tokens = [(m[0], m.start(), m.end()) for m in C_TOKEN.finditer(code)]
    closing, opened = {}, []
    for i, (word, _, _) in enumerate(tokens):
        if word == "(":
            opened.append(i)
        elif word == ")" and opened:
            closing[opened.pop()] = i
    before, i = ";", 0  # the last token that is no such macro
    while i < len(tokens):
        word, start, _ = tokens[i]
        if MACRO.fullmatch(word):
            args = i + 1 in closing
            last = closing[i + 1] if args else i
            after = tokens[last + 1][0] if last + 1 < len(tokens) else ""
            name = after[:1].isalpha() or after[:1] == "_" or after == "::"
            if before == ")" or before in QUALIFIERS:  # behind the parameters
                found = after in ("{", ";", ":", "->", *QUALIFIERS) or MACRO.fullmatch(after)
            elif before in ("class", "struct", "union", "enum"):
                found = name
            elif before in (";", "{", "}", ">", ":"):  # where a statement begins
                found = name or (after == "{" and not args)
            else:
                found = before in SPECIFIERS and name
            if found:
                yield start, tokens[last][2]
                i = last + 1
                continue
        before = word
        i += 1


def continued(text: str, literal: re.Pattern[str]) -> set[int]:
    """The numbers of the lines that the preprocessor reads on into the next one.

    Those with a backslash at the end, and those where a comment goes on that has code behind it.
    """
    numbers = {n for n, line in enumerate(text.split("\n"), 1) if line.rstrip().endswith("\\")}
    number, at = 1, 0
    for m in literal.finditer(text):
        if m["comment"] and "\n" in m[0]:
            number += text.count("\n", at, m.start())
            at = m.start()
            end = text.find("\n", m.end())
            if text[m.end() : end if end >= 0 else len(text)].strip():
                numbers.update(range(number, number + m[0].count("\n")))
    return numbers


def defines(code: list[str], joined: set[int], names: list[str]) -> Iterator[tuple[int, int, int, str]]:
    """The first and last line, the column of the name and the name of each #define of a wanted name.

    The grammar ends a #define at a comment in its body, and may then miss the next one.
    """
    either = "|".join(re.escape(name) if name else IDENT.pattern for name in names)  # "" asks for every name
    wanted = re.compile(rf"\s*#\s*define\s+({either})(?![\w$])")
    end = len(code) - (not code[-1])  # a final line break starts no further line
    for number, line in enumerate(code, 1):
        m = wanted.match(line)
        if m:
            last = number
            while last in joined and last < end:
                last += 1
            yield number, last, m.start(1), m[1]


def unbalanced(code: list[str], skipped: set[int], first: int, last: int, counts=all) -> bool:
    """Whether the braces from line `first` to `last` do not match, with and without what left_out() leaves out.

    With `counts=any`, whether they do not match in one of the two.
    """
    every = code[first - 1 : last]
    every[:1] = [line.lstrip(" \t}") for line in every[:1]]  # a `}` before the definition closes what came before
    read = [line for number, line in enumerate(every, first) if number not in skipped]
    return counts(text.count("{") != text.count("}") for text in ("".join(every), "".join(read)))


def left_out(code: list[str], joined: set[int]) -> Iterator[int]:
    """The numbers of the preprocessor's lines, and of each branch of an #if but the first that is not `#if 0`."""
    stack: list[tuple[bool, bool]] = []  # for each open #if: this branch is read, one of its branches was
    unread, more = 0, False
    for n, line in enumerate(code):
        directive = more or line.lstrip().startswith("#")
        if directive and not more:
            words = line.lstrip()[1:].replace("(", " ").split()
            word = words[0] if words else ""
            if word in ("if", "ifdef", "ifndef"):
                read = words[:2] != ["if", "0"]
                stack.append((read, read))
                unread += not read
            elif word in ("elif", "else") and stack:
                read, done = stack[-1]
                stack[-1] = (not done, True)
                unread += done - (not read)
            elif word == "endif" and stack:
                unread -= not stack.pop()[0]
        more = directive and n + 1 in joined
        if directive or unread:
            yield n + 1


# offset: the lines of the file before it. Then line numbers of the file, as sets. macro: the lines that had only
# macros; ends: what no header of a definition goes on behind, a `;`, `{`, `}` or access specifier. Of the whole file:
# left_out, what left_out() gave, and code, its lines as masked() gave them.
Piece = namedtuple("Piece", "offset text macro ends left_out code")


def pieces(copy: list[str], code: list[str], joined: set[int], wanted: re.Pattern[str]) -> Iterator[Piece]:
    """The parts that hold a wanted name of a copy of `text` that the C and C++ grammars read better.

    In the copy, comments, preprocessor lines, all but one branch of an #if and macros are spaces, so each line and
    column stays where it was. A part ends with a `}` or `};` in the first column: what the grammar still cannot read
    then spoils that part and not the rest of the file.
    """
    skipped = set(left_out(code, joined))
    whole, copy, code = code, copy.copy(), code.copy()
    for number in skipped:
        code[number - 1] = copy[number - 1] = " " * len(code[number - 1])
    start = 0
    for end, line in enumerate(code, 1):
        if end < len(code) and line.rstrip() not in ("}", "};"):
            continue
        part = "\n".join(copy[start:end])
        if wanted.search(part):
            spans = list(macros("\n".join(code[start:end])))
            piece = Piece(start, blank_spans(part, spans), set(), set(), skipped, whole)
            left = blank_spans("\n".join(code[start:end]), spans).split("\n")
            for number, (was, now) in enumerate(zip(code[start:end], left, strict=True), start + 1):
                if not now.strip():
                    if was.strip():
                        piece.macro.add(number)
                elif any(mark in now for mark in ";{}") or now.strip() in ("public:", "protected:", "private:"):
                    piece.ends.add(number)
            yield piece
        start = end


def c_files(stderr: str, targets: list[str]) -> list[tuple[str, str]]:
    """The path and language of each C and C++ file that the status lines in `stderr` say was searched.

    A status line is text, so a file name with a line break in it can forge one. Only what may_read() allows counts.
    """
    real_path = may_read(targets)
    files = {}  # one spelling of each real file; its matches get the spelling that is shown later
    for path, _, language in status_lines(OS_ERROR.sub("", stderr), targets):
        if language in ("C", "Cpp") and os.path.splitext(path)[1][1:] in C_SUFFIXES and (real := real_path(path)):
            files[real] = path, language
    return list(files.values())


def compiles(text: str | bytes, path: str) -> bool:
    """Whether this Python compiles `text`; False on anything compile() raises, so that a warning is never
    hidden and no file can crash readdef here. Compile-time warnings are suppressed: a SyntaxWarning about
    the code is not readdef's to print. Nothing is executed: compile() only parses and builds a code object."""
    import warnings  # noqa: PLC0415 - only a file with an ERROR node pays for it

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            compile(text, path, "exec")
        return True
    except Exception:  # anything compile() raises means the same: not compiled, so the warning stays
        return False


def logical_line(text: str, line: int) -> str | None:
    """The text of the one logical line of `text` that holds 1-based `line`; None when tokenizing cannot
    tell, as with an unclosed bracket at the end of a file, which keeps the warning."""
    import tokenize  # noqa: PLC0415 - only a file with an ERROR node pays for it

    rows = text.split("\n")
    first: int | None = None  # the row of the first token of the logical line being read
    skip = {tokenize.NL, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER}
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type == tokenize.NEWLINE:
                if first is not None and first <= line <= token.start[0]:
                    return "\n".join(rows[first - 1 : token.start[0]])
                first = None
            elif first is None and token.type not in skip:
                first = token.start[0]
    except Exception:  # the C tokenizer can raise anything, e.g. SystemError on a null byte: cannot tell
        return None  # None keeps the warning
    return None


def real_syntax_error(path: str, line: int) -> bool:
    """Whether the ERROR node at 1-based `line` of the Python file `path` may come from a real syntax
    error and so keeps its warning. It does not when this Python compiles the file — a compiling file
    has no syntax error, so its ERROR nodes are grammar limitations: valid syntax the bundled grammar
    cannot read yet, such as PEP 696 type parameter defaults — nor when the one logical line holding
    `line` compiles alone, with a dummy body when it is a header. Only a top-level line can compile
    alone, so an indented real error keeps its warning. The running Python must be as new as the
    file's syntax: an older one keeps the false warning rather than hiding a real error."""
    if path not in CALL.compiled:
        try:
            with open(path, "rb") as f:
                data: bytes | None = f.read()
        except Exception:  # unreadable, or too large to read: cannot tell, so the warning stays
            data = None
        CALL.compiled[path] = data, data is not None and compiles(data, path)
    data, ok = CALL.compiled[path]
    if ok:
        return False
    if data is None:
        return True
    try:
        text = data.decode("utf-8", errors="replace")
    except MemoryError:
        return True  # cannot tell: the warning stays
    stmt = logical_line(text, line)
    if stmt is None:
        return True
    indent = len(stmt) - len(stmt.lstrip())
    return not (compiles(stmt, path) or compiles(f"{stmt}\n{' ' * (indent + 4)}pass", path))


def record_syntax(errors: list[dict], targets: list[str]) -> None:
    """Put the lines of the -error matches into CALL.syntax, by real path; only a file that may_read() allows counts, so
    a cleaned piece of a C or C++ file or a copy of a script never lands under its own name. Every file may_read()
    allows is marked in CALL.checked, also one without error matches."""
    real_path = may_read(targets)
    cache: dict[str, str | None] = {}  # one realpath() per spelling, not per match
    per_file: dict[str, list[tuple[int, int]]] = {}
    for m in errors:
        file = m["file"]
        if file not in cache:
            cache[file] = real_path(file)
        if real := cache[file]:
            start, end = m["range"]["start"], m["range"]["end"]
            first, last = start["line"] + 1, end["line"] + (end["column"] > 0)
            if last < first:  # a zero-width token at the start of a line sits at the end of the one before
                first = last = max(start["line"], 1)
            elif m.get("ruleId") == "python-error" and start != end and not real_syntax_error(real, first):
                # No real syntax error can have caused this node: it is a grammar limitation.
                continue
            per_file.setdefault(real, []).append((first, last))
    for real, spans in per_file.items():
        CALL.syntax[real] = sorted({*CALL.syntax.get(real, []), *spans})
    for target in targets:
        if real := real_path(target):
            CALL.checked.add(real)


def error_spans(files: list[str]) -> None:
    """Record into CALL.syntax the nodes that the grammar could not parse in `files`, by one ast-grep run with only
    their -error rules: the files whose blocks are printed, or that hold a name that is not found. Done here and not in
    the searches, whose rules would cost every node of every file searched. What fails here is not said: a warning
    must not change the rest of the output or the exit code."""
    files = [file for file in files if has_definitions(file) and os.path.realpath(file) not in CALL.checked]
    if files:
        scan_files(files, error_rules(present_languages(files)), lambda _, errors: record_syntax(errors, files))


def write_pieces(
    folder: str | None, files: list[tuple[str, str]], names: list[str]
) -> tuple[list[dict], dict[str, tuple[str, Piece]], list[tuple[str, str]]]:
    """Write cleaned pieces of the C and C++ files `files`, each with its language, to `folder`.

    Returns the #defines in them; each piece's file name with its source and the piece; and each file that could not
    be read, with why. Without a folder, each file that has one of `names` is among the last.
    """
    matches: list[dict] = []
    written: dict[str, tuple[str, Piece]] = {}
    unread = []
    nothing = Piece(0, "", set(), set(), set(), [])  # for a #define, whose lines need no correction
    # A name as a word. The name comes before the look behind it, which makes the search many times faster.
    # "" asks for every name.
    words = (rf"{name}(?<![\w$]{name})(?![\w$])" if name else "" for name in map(re.escape, names))
    wanted = re.compile("|".join(words))
    for path, language in files:
        try:
            with open(path, encoding="utf-8", newline="") as f:
                text = f.read()
            if not wanted.search(text):
                continue
            literal = C_LITERAL if language == "C" else CPP_LITERAL
            copy, code = masked(text, literal)
            if not wanted.search("\n".join(copy)):  # only comments name it
                continue
            joined = continued(text, literal)
            for first, last, column, name in defines(code, joined, names):
                node = {"text": name, "range": {"start": {"line": first - 1, "column": column}}}
                where = {"start": {"line": first - 1}, "end": {"line": last - 1, "column": 1}}
                match = {"file": path, "range": where, "metaVariables": {"single": {"N": node}}, "piece": nothing}
                matches.append(match)
            if folder is None:
                unread.append((path, ""))
                continue
            for piece in pieces(copy, code, joined, wanted):
                name = f"{len(written)}{'.c' if language == 'C' else '.cc'}"
                with open(os.path.join(folder, name), "w", encoding="utf-8", newline="") as f:
                    f.write(piece.text)
                written[name] = path, piece
        except (OSError, ValueError, MemoryError) as e:
            unread.append((path, f": {getattr(e, 'strerror', None) or type(e).__name__}"))
    return matches, written, unread


def search_cleaned(
    command: list[str],
    folder: str | None,
    room: int,
    prepared: tuple[list[dict], dict[str, tuple[str, Piece]], list[tuple[str, str]]],
    shown: dict[str, str],
    *,
    found: list[dict] | None,
    noun: str = "definition",
) -> tuple[list[dict], list[str]]:
    """What the first search missed or cut in the C and C++ files that it read.

    `prepared` is what write_pieces() returned, maybe for more files; `shown` maps each that was read to its spelling.
    `found` are the matches in the pieces if ast-grep has searched them already. Every #define and every match in a
    piece has the path and line numbers of its file, and its piece. The second value has a line to say for each part of
    this search that failed. `noun` names what is searched for in the lines that say it may be missing.
    """
    matches, written, unread = prepared
    matches = [{**m, "file": shown[m["file"]]} for m in matches if m["file"] in shown]
    written = {name: (shown[path], piece) for name, (path, piece) in written.items() if path in shown}
    failures = [one_line_name(shown[path]) + why for path, why in unread if path in shown]
    if folder is None:
        what = f".h files are read as C, and a {noun} in C or C++ may be missing or cut short"
        return matches, [f"readdef: no writable temporary folder: {what}"] if failures else []
    if found is None:
        found = []
        try:
            found, _, lost, _ = scan(command, list(written), room, cwd=folder)
            for group in lost:
                failures.append(
                    f"{several(list(dict.fromkeys(one_line_name(written[name][0]) for name in group)))}: {CRASHED}"
                )
        except ScanError as e:
            failures.append(e.args[0])
        except ValueError:
            failures.append("ast-grep's output cannot be read")
    found = [m for m in found if m["file"] in written]
    for m in found:
        m["file"], piece = written[m["file"]]
        for where in (m["range"]["start"], m["range"]["end"], m["metaVariables"]["single"]["N"]["range"]["start"]):
            where["line"] += piece.offset
        m["piece"] = piece
    why = f"a {noun} in C or C++ may be missing or cut short"
    return found + matches, [f"readdef: second search failed, {why}: {failure}" for failure in failures]


def together(
    command: list[str], files: list[str], folder: str, names: list[str], room: int
) -> tuple[list[dict], str, list, list[dict], list[dict]] | None:
    """One ast-grep run on `files` and on the pieces `names` in `folder`.

    Returns what scan() returns for `files`, then the matches in the pieces. None when the run does not go through,
    for example when it crashes: then the two are searched apart. Also None with plug-ins, whose rules and
    configuration only scan() gives a run.
    """
    if PLUGINS:
        return None
    pieces = {slashed(os.path.join(folder, name)): name for name in names}
    paths = files + list(pieces)
    if len(list(batches(paths, room))) != 1 or any(map(has_ignore_comment, paths)):  # scan() copies such a file
        return None
    r = run(command + paths, None)
    if r.returncode not in (0, 1) or not r.stdout.strip():
        return None
    try:
        matches, errors = matches_of(r.stdout)
    except ValueError:
        return None
    found = [{**m, "file": pieces[m["file"]]} for m in matches if m["file"] in pieces]
    errors = [m for m in errors if m["file"] not in pieces]  # a piece is a copy: its errors are not the file's
    # The status lines of the pieces go. The errors go out first, as one can cut a status line.
    failed = "".join(m[0] for m in OS_ERROR.finditer(r.stderr))
    own = f"sg: entity|file|{folder}{os.sep}"
    status = [line for line in OS_ERROR.sub("", r.stderr).splitlines(keepends=True) if not line.startswith(own)]
    return [m for m in matches if m["file"] not in pieces], "".join(status) + failed, [], errors, found


def search_both(
    command: list[str],
    folder: str | None,
    targets: list[str],
    rule_text: str,
    names: list[str],
    *,
    noun: str = "definition",
    errors: bool = False,
) -> tuple[list[dict], str, list[list[str]], list[dict], list[str]]:
    """search() with `folder` for our files, or None when there is no folder to write them in; search_cleaned()'s
    lines are not printed yet. Raises ScanError when the first search fails. With `errors`, the -error matches of
    the first search are recorded into CALL.syntax.
    """
    # A configuration of our own, so that an sgconfig.yml of the searched project is not read; without a folder to
    # write one in, an empty one.
    if folder is None:
        config = no_config()
    else:
        config = os.path.join(folder, "sgconfig.yml")
        with open(config, "w") as f:
            f.write(CONFIG)
    before = [*command, "--config", config]
    command = [*before, "--"]
    room = room_for(config, rule_text)
    scripts = {path: suffix for path in targets if (suffix := script_suffix(path))}
    files = [path for path in targets if path not in scripts]
    real_path = may_read(targets)
    # Without a folder among the targets, the files are known now, and the pieces of the C and C++ ones can be in
    # the one run of ast-grep.
    known = {}
    if folder is not None and not any(os.path.isdir(path) for path in targets):
        known = {r: path for path in files if os.path.splitext(path)[1][1:] in C_SUFFIXES and (r := real_path(path))}
        # ast-grep skips some files above this size, so they are cleaned only once it has read them.
        if any(os.path.getsize(path) > LARGE for path in known.values()):
            known = {}
    by_suffix = [(path, "C" if path.endswith(".c") else "Cpp") for path in known.values()]
    prepared = write_pieces(folder, by_suffix, names) if known else None
    once = None
    if folder and prepared and prepared[1]:
        once = together(command, files, folder, list(prepared[1]), room)
    matches, stderr, lost, bad, found = once or (*scan(command, files, room), None)
    if scripts:
        more, lines, unsearched, worse = scan_scripts(command, folder, room, scripts)
        matches, stderr, lost = matches + more, stderr + lines, lost + unsearched
        bad += worse
    if any(os.path.isdir(path) for path in targets):  # the rules then have root_rules()
        roots = [m for m in matches if m.get("ruleId", "").endswith("-file")]
        matches = [m for m in matches if not m.get("ruleId", "").endswith("-file")]
        # One spelling of each real file; its matches get the spelling that is shown later.
        status = list({os.path.realpath(m["file"]): (m["file"], m["language"]) for m in roots}.values())
        command = [*before, "--off=c-file", "--off=cpp-file", "--off=c-error", "--off=cpp-error", "--"]
        # the pieces need no list of files, and their errors are not the file's
    else:
        status = c_files(stderr, targets)
        command = [*before, "--off=c-error", "--off=cpp-error", "--"]  # the pieces' errors are not the file's
    if prepared:
        # Only what the status lines say was read; they cannot add a file.
        read = {real_path(path): path for path, _ in status}
        shown = {path: read[real] for real, path in known.items() if real in read}
    else:
        prepared, shown = write_pieces(folder, status, names), {path: path for path, _ in status}
    if errors:
        record_syntax(bad, targets)
    return matches, stderr, lost, *search_cleaned(command, folder, room, prepared, shown, found=found, noun=noun)


def search(
    targets: list[str], rule_text: str, names: list[str], noun: str = "definition"
) -> tuple[list[dict], str, list[list[str]], list[dict], bool] | None:
    """scan()'s results for `targets`, then what search_cleaned() returns, with its lines printed: True when there
    were any.

    None, with the reason printed, when the first search fails. Without a writable temporary folder, ast-grep reads
    .h files as C and there are no cleaned pieces. Nothing is printed while the temporary folder exists, so that a
    reader that has gone away cannot keep it from being removed. `noun` names what is searched for in the lines
    that say a match in C or C++ may be missing.
    """
    if any(os.path.isdir(path) for path in targets):
        rule_text += root_rules(names)
    size = searched_bytes(targets)
    ride = size is not None and size <= RIDE_BYTES
    if ride and (errors := error_rules(present_languages(targets))):
        rule_text += "\n---\n" + errors  # small search: the -error rules cost less than a second run
    else:
        ride = False
    command = ["ast-grep", "scan", "--inline-rules", rule_text, "--json=compact"]
    # entity: one stderr line for each file, with why it was skipped.
    command += ["--no-ignore", "hidden", "--inspect=entity"]
    try:
        matches, stderr, lost, cleaned, warnings = in_temporary_folder(
            command, targets, rule_text, names, noun, errors=ride
        )
    except ScanError as e:
        sys.stdout.write(e.args[1])
        CALL.scan_errors.append(e.args[1])
        return None
    for warning in warnings:
        print(warning)
    return matches, stderr, lost, cleaned, bool(warnings)


def searched_bytes(targets: list[str]) -> int | None:
    """The bytes of the files among `targets`; None when a folder is among them (ast-grep walks it, size unknown)
    or a file cannot be sized."""
    if any(os.path.isdir(path) for path in targets):
        return None
    total = 0
    for path in targets:
        try:
            total += os.path.getsize(path)
        except OSError:
            return None
    return total


def in_temporary_folder(
    command: list[str],
    targets: list[str],
    rule_text: str,
    names: list[str],
    noun: str = "definition",
    *,
    errors: bool = False,
) -> tuple[list[dict], str, list[list[str]], list[dict], list[str]]:
    """search_both(), with a temporary folder where the targets need one and it can be made.

    `errors` says the -error rules rode along in `command`: their matches are recorded into CALL.syntax.
    """
    # The folder is for .h files, scripts and the second read of C and C++; named files without any need none.
    if not any(
        os.path.isdir(path) or os.path.splitext(path)[1][1:].lower() in C_SUFFIXES or script_suffix(path)
        for path in targets
    ):
        return search_both(command, None, targets, rule_text, names, noun=noun, errors=errors)
    import tempfile  # noqa: PLC0415 - here: most runs on named files need none

    try:
        # A name of our own, known before the folder exists, so that a signal at any moment leaves a folder to remove.
        folder = os.path.join(tempfile.gettempdir(), f"readdef-{os.urandom(8).hex()}")
        try:
            os.mkdir(folder, 0o700)
            return search_both(command, folder, targets, rule_text, names, noun=noun, errors=errors)
        finally:
            try:
                shutil.rmtree(folder, ignore_errors=True)
            finally:  # again: a first signal may have cut that short, and no further one can
                shutil.rmtree(folder, ignore_errors=True)
    except OSError:
        return search_both(command, None, targets, rule_text, names, noun=noun, errors=errors)


def file_holds(path: str, plain: list[str], patterns: list[re.Pattern[str]]) -> bool:
    """Whether the file `path` holds one of the `plain` names or what one of `patterns` finds. OSError or MemoryError
    when it cannot be read.
    """
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    return any(name in text for name in plain) or any(pattern.search(text) for pattern in patterns)


def split_names(names: list[str]) -> tuple[list[str], list[re.Pattern[str]]]:
    """The plain ones of `names`, and the regex of each pattern, for file_holds()."""
    patterns = [re.compile(name_rx(name)) for name in names if is_pattern(name)]
    return [name for name in names if not is_pattern(name)], patterns


def holding(files: list[str], names: list[str], *, scripts: bool = False) -> tuple[list[str], bool]:
    """Those of `files` that hold one of `names`, of the files of a type with definitions and the scripts with a `#!`
    line; with `scripts`, of the scripts alone. A file that cannot be read, which may be one of them, gets a line,
    the first few and a count when they are many: True then.
    """
    plain, patterns = split_names(names)
    found, unread = [], []
    for file in files:
        suffix = os.path.splitext(file)[1]
        if suffix and (scripts or not language_of(file)):
            continue
        try:
            if not suffix and not script_suffix(file):
                if os.path.isfile(file):
                    open(file, "rb").close()  # OSError when it cannot be told whether it is a script
                continue
            if file_holds(file, plain, patterns):
                found.append(file)
        except (OSError, MemoryError) as e:
            why = "permissionDenied" if isinstance(e, PermissionError) else cannot_read(e)
            unread.append(f"readdef: not searched: {said_path(not_stdin(normalized(file)))} ({why})")
    unread.sort()  # rg lists in no order: the same lines, said once, for each listing of these files
    for line in unread if len(unread) <= 4 else unread[:3]:
        say_once(line)
    if len(unread) > 4:
        say_once(f"readdef: not searched: {len(unread) - 3} more files (cannot be read)")
    return found, bool(unread)


def say_not_utf_8(files: list[str], what: str) -> None:
    """A line for each of `files` that ast-grep cannot be given, the first few and a count when they are many."""
    first = files if len(files) <= 4 else files[:3]
    for file in first:
        print(f"readdef: {what}: {one_line_name(file)} (file name is not UTF-8)")
    if len(files) > len(first):
        print(f"readdef: {what}: {len(files) - len(first)} more files (file name is not UTF-8)")


def chosen_files(names: list[str], folders: list[str]) -> tuple[list[str] | None, bool]:
    """The files under `folders` for ast-grep to read, or None for it to walk them; True when a line said that some
    are not searched.

    They are those that with_names() chooses. When it cannot, ast-grep walks the folders. In no repository it does
    not read .gitignore files: where it would read a file that they leave out, the files are read here instead.
    """
    files = with_names(names, folders) if folders else []
    said = False
    if files is None:
        if all(map(repository, folders)):
            return None, False
        errors: list[str] = []
        listed = file_list(folders, errors)
        # Without --no-require-git, rg reads the .gitignore files as ast-grep does.
        walked: list[str] | None = []
        for batch in batches(folders, PATHS_ROOM):
            more = ripgrep(["--files", "--", *batch], errors=[])
            walked = None if more is None or walked is None else walked + more
        # Where rg cannot say what is ignored, a search of more files is better than none.
        if listed is None or walked is None or {normalized(file) for file in walked} <= set(listed):
            return None, False
        for error in errors:
            print(unsearched_line(error))
            said |= not rule_skipped(error)
        files, unread = holding(listed, names)
        said |= unread
    # ast-grep panics on an argument that is not UTF-8.
    odd = [file for file in files if shown(file) != file and (language_of(file) or script_suffix(file))]
    if odd:
        say_not_utf_8([not_stdin(normalized(file)) for file in odd], "not searched")
        said = True
    return [file for file in files if shown(file) == file], said


def scripts_under(folders: list[str], names: list[str]) -> list[str]:
    """The files without a suffix under `folders` that have a `#!` line and hold one of `names`.

    For a folder that ast-grep walks: it passes such a file over.
    """
    errors: list[str] = []
    files = file_list(folders, errors)
    if files is None:
        say_not_listed(folders, errors)
    # A folder that cannot be listed gets its line from ast-grep's walk.
    return holding(files or [], names, scripts=True)[0]


# Files above this many bytes are searched all the same: ast-grep says that it skips one that is too large.
NARROW_BYTES = 1_000_000


def python_text(path: str) -> str | None:
    """The text of `path`; None when ast-grep would skip it with a reason, or it cannot tell."""
    try:
        with open(path, "rb") as f:
            data = f.read(NARROW_BYTES + 1)
        return None if len(data) > NARROW_BYTES else data.decode("utf-8-sig")
    except (OSError, UnicodeError, MemoryError):
        return None


def may_define(path: str, names: list[str]) -> bool:
    """False only when the Python file `path` can have no definition of the plain `names`; True when it cannot tell.

    Looser than the rules of rules(): `def`, `class` or `type` before the name, `=` or `:` after it, or a place in a
    list of assignment targets. A file that ast-grep would skip with a reason stays.
    """
    text = python_text(path) if language_of(path) == "python" else None
    if text is None:
        return True
    for name in names:
        if name not in text:
            continue
        rx = re.escape(name)
        # a space, a line break, a `\\` or a comment
        gap = r"(?:[\s\\]|#[^\n]*\n)"
        if re.search(rf"\b(?:def|class|type){gap}+{rx}\b", text):
            return True
        word = rf"{rx}(?<![\w.$]{rx})(?![\w$])"
        # `-> Name:` ends a signature.
        if re.search(rf"{word}(?<!-> {rx})(?:[ \t\r\f]|\\\r?\n)*(?:=(?!=)|:)", text):
            return True
        if any(in_targets(text, m.start(), m.end()) for m in re.finditer(rf"{word}{gap}*[,)\]]", text)):
            return True
    return False


def in_targets(text: str, start: int, end: int) -> bool:
    """Whether the name at `start`, with a `,` or a closing bracket just before `end`, may be one of a list of
    assignment targets: it starts a line or follows a separator, and a `=` comes before the statement ends.
    """
    before = text[text.rfind("\n", 0, start) + 1 : start].rstrip()
    if before and before[-1] not in ",([;:=*":
        return False
    at = end - 1
    while True:
        stop = text.find("\n", at)
        line = text[at : len(text) if stop < 0 else stop]
        if "=" in line:
            return True
        if stop < 0:
            return False
        at = stop + 1
        # A statement goes on to the next line inside brackets and after a `\\`.
        ends = (line.rstrip(), line.partition("#")[0].rstrip())
        if all(code and code[-1] not in ",([\\" for code in ends):
            rest = text[at : at + 200].lstrip()
            if not rest.startswith((",", ")", "]", "#")):
                return False


def find(
    names: list[str], paths: list[str]
) -> tuple[list[dict], str, list[list[str]], list[dict], bool, list[str] | None] | None:
    """What search() returns for `names` under `paths`, then the files that chosen_files() chose in folders, or None
    when ast-grep walked them. None when ast-grep fails.
    """
    folders = [path for path in paths if os.path.isdir(path)]
    candidates, said = chosen_files(names, folders)
    if candidates is None:
        targets = paths + scripts_under(folders, names)
    else:
        named = [path for path in paths if os.path.isfile(path)]
        targets = named + candidates
        if folders and not any(map(is_pattern, names)):
            found = find_narrowed(names, named, candidates)
            if found is not None:
                return (*found[:4], found[4] or said, candidates)
    languages = None if folders else languages_of(targets)
    searched = search(targets, rules(names, languages=languages), names)
    return None if searched is None else (*searched[:4], searched[4] or said, candidates)


def find_narrowed(
    names: list[str], named: list[str], candidates: list[str]
) -> tuple[list[dict], str, list[list[str]], list[dict], bool] | None:
    """search() of `named` and the `candidates` that may_define() keeps, when that finds every one of `names`; else
    None with nothing printed, as the lines on a name that is not found need the search of all of them.
    """
    kept = [path for path in candidates if may_define(path, names)]
    if len(kept) == len(candidates) or not (named or kept):
        return None
    printed, errors = io.StringIO(), len(CALL.scan_errors)
    with contextlib.redirect_stdout(printed):
        searched = search(named + kept, rules(names), names)
    if searched is None or not set(names) <= {name_of(m)[3] for m in searched[0] + searched[3]}:
        CALL.said_once.difference_update(CALL.scan_errors[errors:])
        del CALL.scan_errors[errors:]  # the search of all of them says it
        return None
    sys.stdout.write(printed.getvalue())
    return searched


same_build("4d157cd6681ee167")
