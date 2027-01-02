"""Reading source text without another program: its language, comments, strings and headers; it searches nothing."""

import os
import re
from bisect import bisect_right

from readdef_state import Def
from readdef_text import blank, blank_spans, lazy, read_lines, same_build, shown

# An argument with one of these, or with a `/`, is meant as a path.
PATH_SUFFIXES = set(
    "py pyi js jsx mjs cjs ts tsx mts cts go rs java kt kts c h cc c++ cpp cu cxx hh hpp ino sh bash "  # noqa: SIM905
    "md markdown json yaml yml toml txt".split()
)


def looks_like_path(arg: str) -> bool:
    """Whether `arg` is meant as a path by its spelling alone: a dot folder, a `/`, or a known file suffix."""
    return arg in (".", "..") or "/" in arg or os.sep in arg or os.path.splitext(arg)[1][1:] in PATH_SUFFIXES


# A class of more lines is not printed whole around a line.
CLASS_LINES = 150
# What follows the name of a member that a JavaScript class is set to, also through a chain.
CLASS_VALUE = lazy(r"(?:\s*=\s*[\w$.]+)*\s*=\s*class(?![\w$])")


# What stands before the name of a class on its line.
CLASS_HEAD = lazy(
    r"(?<![\w$])(class|interface|trait|namespace|object|record|struct|union)\s+(?:[\w$]+(?:\([^()]*\))?\s+)*$"
)


# The extensions ast-grep picks up in a folder, by its language for them; .h by CONFIG's and by its own.
EXTENSIONS = {
    "bash": "bash bats cgi command env fcgi ksh sh tmux tool zsh",
    "javascript": "cjs js jsx mjs",
    "typescript": "cts mts ts",
    "tsx": "tsx",
    "python": "bazel bzl py py3 pyi",
    "go": "go",
    "java": "java",
    "kotlin": "kt ktm kts",
    "rust": "rs",
    "c": "c h",
    "cpp": "h cc c++ cpp cu cxx hh hpp ino",
}
WALKED = {suffix for suffixes in EXTENSIONS.values() for suffix in suffixes.split()}
# Files with code that no rule here reads, so that a name that is not found may be defined in one.
UNREAD = set(
    "ahk asm astro awk bat clj cljc cljs cmd cr cs dart el erl ex exs f f90 f95 fish fs fsi fsx gradle groovy hrl hs "  # noqa: SIM905
    "jl lisp lua m ml mli mm nim nix pas php pl pm ps1 psm1 r rake rb rkt s sc scala scm sol sql sv svelte swift tcl v "
    "vb vim vue zig".split()
)


MARKDOWN = (".md", ".markdown")


# Where the name of a function or method comes after this word; for the other languages see is_function().
FUNCTION_WORDS = {"python": "def", "rust": "fn", "kotlin": "fun"}


# What a `#!` line names, without a version number -> the suffix of its language.
INTERPRETERS = {
    **dict.fromkeys(("sh", "bash", "zsh", "ksh", "dash", "ash"), "sh"),
    **dict.fromkeys(("python", "pypy", "uv"), "py"),
    **dict.fromkeys(("node", "nodejs"), "js"),
    **dict.fromkeys(("bun", "deno", "ts-node", "tsx"), "ts"),
}


# Comments and literals, without and with C++'s raw strings. Each pattern also matches when its end is missing, so that
# no text is scanned twice.
C_LITERAL, CPP_LITERAL = (
    lazy(
        r"(?=[/R\"'uUL])(?:"  # where one can start, so that the rest of the text is passed over quickly
        r"(?P<comment>//(?:[^\\\n]+|\\\r?\n|\\)*|/\*.*?(?:\*/|\Z))"
        + raw
        + r'|"(?:[^"\\\n]+|\\\r\n|\\.)*"?'
        + r"|(?<![0-9A-Za-z_])(?:u8|[uUL])?'(?:\\.|[^'\\\n]){1,12}')",  # not the ' in 1'000
        re.S,
    )
    # The lookbehind: PRIuPTR"(" ends a name and starts an ordinary string.
    for raw in ("", r'|(?<![0-9A-Za-z_])(?:u8|[uUL])?R"(?P<mark>[^()\\\s"]{0,16})\(.*?(?:\)(?P=mark)"|\Z)')
)


def masked(text: str, literal: re.Pattern[str]) -> tuple[list[str], list[str]]:
    """The lines of `text` with comments as spaces, and those lines with literals as zeros: nothing in one counts."""
    copy = literal.sub(lambda m: blank(m[0]) if m["comment"] else m[0], text)
    return copy.split("\n"), literal.sub(lambda m: blank(m[0], "0"), copy).split("\n")


def literal_of(path: str) -> re.Pattern[str]:
    """What matches the comments and literals of the file `path`: only C++ has raw strings."""
    return C_LITERAL if path.endswith(".c") else CPP_LITERAL


def script_suffix(path: str) -> str:
    """The suffix for the language that the `#!` line of a file without one names, or ""."""
    if os.path.splitext(path)[1] or not os.path.isfile(path):
        return ""
    try:
        with open(path, "rb") as f:
            line = f.readline(200)
    except OSError:
        return ""
    if not line.startswith(b"#!"):
        return ""
    words = line[2:].decode(errors="replace").split()
    if words and os.path.basename(words[0]) == "env":
        words = [word for word in words[1:] if not word.startswith("-") and "=" not in word]
    return INTERPRETERS.get(os.path.basename(words[0]).rstrip("0123456789."), "") if words else ""


def languages_of(paths: list[str]) -> set[str] | None:
    """ast-grep's languages for the files `paths`; None, for every language, when one is not known by its name."""
    languages: set[str] = set()
    for path in paths:
        suffix = os.path.splitext(path)[1][1:] or script_suffix(path)
        known = {language for language, suffixes in EXTENSIONS.items() if suffix in suffixes.split()}
        if not known or not os.path.isfile(path):
            return None
        languages |= known
    return languages


def present_languages(paths: list[str]) -> set[str]:
    """The languages of `paths` by suffix or `#!` line. Unlike languages_of(), a path of an unknown kind adds
    nothing instead of failing everything: this is for what may be left out, not for what must be searched."""
    languages: set[str] = set()
    for path in paths:
        suffix = os.path.splitext(path)[1][1:] or script_suffix(path)
        languages |= {language for language, suffixes in EXTENSIONS.items() if suffix in suffixes.split()}
    return languages


# A Python decorator that changes how the definition is called is kept in an outline header; the rest are left out.
KEPT_DECORATORS = frozenset(("property", "staticmethod", "classmethod", "setter", "deleter"))
# The word a Python definition's header starts with, on the same line as its name.
PY_HEADER = lazy(r"\b(?:async\s+)?(?:def|class|type)\b")
# A decorator on a line of its own, with its dotted name.
DECORATOR = lazy(r"@([A-Za-z_][\w$]*(?:\.[A-Za-z_][\w$]*)*)")
# The brackets a header is cut at the body opener outside of.
OPENERS, CLOSERS = "([{", ")]}"
# The markers a line starts with that is an attribute or annotation rather than the signature, per language; a
# language without one keeps its whole span. Java's `@interface` declares a type, it is no annotation.
ATTRIBUTES = {
    "java": ("@",),
    "kotlin": ("@",),
    "javascript": ("@",),
    "typescript": ("@",),
    "tsx": ("@",),
    "rust": ("#[",),
    "c": ("[[",),
    "cpp": ("[[",),
}


def blanked(path: str) -> tuple[list[str], list[str]]:
    """Two readings of the lines of `path`, aligned column for column. The display lines blank comments but keep
    literals intact, so that a header holds no comment and a string default keeps its `#` or `//`; the scan lines
    blank comments and literals, so that a bracket inside one does not count when a header is cut at the token
    that opens the body. A blanked character keeps its place.

    In the interpolated languages (JavaScript, TypeScript, TSX, Kotlin, bash) the scan lines blank only comments
    and templates, not plain strings: a bracket inside a plain string there can still miscut a header.
    """
    lines = read_lines(path)
    language = language_of(path)
    text = "\n".join(lines)
    if language in ("c", "cpp"):
        show, code = masked(text, literal_of(path))
    elif language in COMMENTS:
        show, code = masked(text, COMMENTS[language])
    elif language in INTERPOLATED:
        comments, templates = comment_spans(text, path, language)
        show = blank_spans(text, comments).split("\n")
        code = blank_spans(text, comments + templates).split("\n")
    else:
        show = code = lines
    return show, code


def joined_header(parts: list[str]) -> str:
    """The parts of a header on one line: no space after an opener or before a closer, one space elsewhere, so that
    a header over several lines reads as one. A comma before a closer goes, as the one a trailing line leaves, and
    with it the gap a blanked comment left behind."""
    out = ""
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if part[0] in CLOSERS + ",;:":
            out = out.rstrip()
            if part[0] in CLOSERS and out.endswith(","):
                out = out[:-1].rstrip()
        if out and out[-1] not in OPENERS and not (part[0] in CLOSERS + ",;:" and out[-1] not in ",;:"):
            out += " "
        out += part
    return out


def python_header(
    show: list[str],
    code: list[str],
    d: Def,
    words: re.Pattern[str] = PY_HEADER,
    cut_at: tuple[tuple[str, bool], ...] = ((":", True),),
) -> str:
    """The header of the Python definition `d` on one line: the decorators that change how it is called, and its
    signature, from the `def`, `class` or `type` on its name's line to the `:` that opens the body — without the
    body, the docstring, comments or the other decorators. A `type` alias has no `:`: its logical line is its
    header. The text comes from the display lines, so a comment never lands in it and a string default stays
    whole; the cut positions are found on the scan lines. A plug-in gives its own `words` and `cut_at`."""
    row = min(d.line, len(show)) - 1
    start = 0
    for m in words.finditer(code[row], 0, d.column):
        start = m.start()  # the last keyword before the name; `async def` is one match
    parts: list[str] = []
    for n in range(d.first - 1, row):  # the lines the span starts at before the name's line: decorators
        stripped = show[n].strip()
        m = DECORATOR.match(stripped)
        if m and m[1].rsplit(".", 1)[-1] in KEPT_DECORATORS:
            parts.append(stripped)
    depth = 0
    cuts = dict(cut_at)
    end_row, end_col = row, len(show[row])  # no cut character found: the name's line alone
    for n in range(row, min(d.last, len(code))):
        text = code[n]
        stopped = False
        for i in range(start if n == row else 0, len(text)):
            ch = text[i]
            if ch in CLOSERS:
                depth -= 1
            if depth == 0 and ch in cuts:  # what ends the header, kept in it or not
                end_row, end_col, stopped = n, i + cuts[ch], True
                break
            if ch in OPENERS:
                depth += 1
        if stopped:
            break
        if depth <= 0 and not text.rstrip().endswith("\\"):
            end_row, end_col = n, len(text)  # a `type` alias: its logical line ends here
            break
    if end_row == row:
        parts.append(show[row][start:end_col])
    else:
        parts.append(show[row][start:])
        parts.extend(show[n] for n in range(row + 1, end_row))
        parts.append(show[end_row][:end_col])
    return joined_header(parts)


def brace_header(language: str, show: list[str], code: list[str], d: Def) -> str:
    """The header of the definition `d` on one line, for a language with braces: from its first line, past any
    attribute or annotation, to the `{` or `;` that opens the body — without the body or any comment. Closers
    alone behind the opener stay (`func Plain() {}`), and so does a `template` line, which is part of the
    signature. A preprocessor line gives its first line, without the `\\` that continues it. With no opener in
    the span — a declaration without a body, as an interface method — the lines up to the first that ends outside
    brackets. The text comes from the display lines; the cut positions are found on the scan lines."""
    last = min(d.last, len(show)) - 1
    first = min(d.first, len(show)) - 1
    if language in ("c", "cpp") and code[first].lstrip().startswith("#"):
        return show[first].rstrip().removesuffix("\\").rstrip()
    markers = ATTRIBUTES.get(language, ())

    def attribute(n: int) -> bool:
        stripped = code[n].strip()
        return bool(markers) and stripped.startswith(markers) and not stripped.startswith("@interface")

    start = first
    while start < last and attribute(start):  # past the whole attribute, also one over several lines
        depth = 0
        while start < last:
            for ch in code[start]:
                if ch in OPENERS:
                    depth += 1
                elif ch in CLOSERS:
                    depth -= 1
            start += 1
            if depth <= 0:
                break
    start = min(start, last)
    depth = 0
    cut: tuple[int, int] | None = None
    flat: int | None = None
    # A Rust block declared through a macro opens its body inside the macro's brackets, at the end of a line.
    through_macro = language == "rust" and re.match(r"\s*\w+!\(", code[start]) is not None
    for n in range(start, last + 1):
        for i, ch in enumerate(code[n]):
            if (ch in "{;" and depth == 0) or (through_macro and ch == "{" and not code[n][i + 1 :].strip()):
                cut = n, i + 1
                break
            if ch in OPENERS:
                depth += 1
            elif ch in CLOSERS:
                depth -= 1
        if cut:
            break
        if flat is None and depth <= 0:
            flat = n
    if cut:
        n, col = cut
        extra = 0  # closers alone behind the opener stay; a body behind them does not
        for i, ch in enumerate(code[n][col:]):
            if ch in " \t":
                continue
            if ch in CLOSERS + ";":
                extra = i + 1
            else:
                break
        end_row, end_col = n, col + extra
    else:
        end_row = flat if flat is not None else start
        end_col = len(show[end_row])
    if end_row == start:
        parts = [show[start][:end_col]]
    else:
        parts = [show[start], *show[start + 1 : end_row], show[end_row][:end_col]]
    return joined_header(parts)


def header_of(path: str, show: list[str], code: list[str], d: Def) -> str:
    """The header of the definition `d` on one line: its signature with its parameters, without the body."""
    language = language_of(path)
    if language == "python":
        return python_header(show, code, d)
    if (header := HEADERS.get(language)) is not None:
        row = min(d.line, len(show)) - 1
        if not header[0].search(code[row], 0, d.column):  # no header word, as of a variable: the line of the name
            return show[row].strip()
        return python_header(show, code, d, *header)
    if language:
        return brace_header(language, show, code, d)
    return d.name


def braces_around(code: list[str], line: int, column: int) -> list[str]:
    """The namespaces, modules and `impl` types whose braces are open at that place of masked C++ or Rust `code`."""
    heads: list[str] = []  # for each open brace, what stands before it
    head = ""
    for text in [*code[: line - 1], code[line - 1][:column]]:
        for part in re.split(r"([{};])", text.removesuffix("\r")):
            if part == "{":
                heads.append(head)
            elif part == "}" and heads:
                heads.pop()
            if part in ("{", "}"):
                head = ""
            elif part == ";" and head.count("<") <= head.count(">"):
                # a ';' ends the head, except inside the <> of a const generic, where it separates arguments
                head = ""
            else:
                head += part + " "
    names = []
    for head in heads:
        head = head.split(" where ")[0]
        if m := re.search(r"\b(?:namespace|mod)\s+((?:\w+\s*::\s*)*\w+)", head):
            names += re.findall(r"\w+", m[1])
        elif m := re.search(r"\bimpl\b(?:\s*<.*>)?\s+(?:.*\bfor\s+)?&?(?:dyn\s+)?(?:\w+::)*(\w+)", head):
            names.append(m[1])
    return names


# Before a name on its line, when the name is that of a type whose header may give parents.
CLASS_WORD = re.compile(r"\b(?:class|struct|interface|record|object)\b[^(){}=;:]*\Z")


def parents_of(definition: Def) -> list[str]:
    """The classes and interfaces that the header of the class `definition` gives as its parents, those written as a
    plain or dotted name; [] for what is no class of Python, JavaScript, TypeScript, Java, Kotlin or C++.
    """
    language = language_of(definition.path)
    if language not in ("python", "javascript", "typescript", "tsx", "java", "kotlin", "cpp"):
        return []
    _, code = blanked(definition.path)
    if not CLASS_WORD.search(code[definition.line - 1][: definition.column]):
        return []
    rest = code[definition.line - 1][definition.column + len(definition.name) :]
    text = " ".join([rest, *code[definition.line : min(definition.last, definition.line + 20)]])
    while (shorter := re.sub(r"<[^<>]*>|\[[^\[\]]*\]", "", text)) != text:
        text = shorter
    if language == "python":
        found = re.match(r"\s*\(([^()]*(?:\([^()]*\)[^()]*)*)\)", text)
        items = found[1].split(",") if found else []
    elif language == "kotlin":
        header = text.split("{")[0]
        while (shorter := re.sub(r"\([^()]*\)", "", header)) != header:
            header = shorter
        found = re.search(r":(.*)", header.split(" where ")[0])
        items = [re.split(r"\sby\s", item)[0] for item in found[1].split(",")] if found else []
    elif language == "cpp":
        found = re.search(r"(?<!:):(?!:)(.*)", text.split("{")[0])
        kept = re.sub(r"\b(?:public|protected|private|virtual)\b", "", found[1]) if found else ""
        items = kept.split(",")
    else:
        lists = re.findall(r"\b(?:extends|implements)\s+(.*?)(?=\bimplements\b|\bpermits\b|$)", text.split("{")[0])
        items = [item for listed in lists for item in listed.split(",")]
    plain = r"\s*(?:[\w$]+\s*(?:\.|::)\s*)*([A-Za-z_$][\w$]*)\s*"
    return [found[1] for item in items if (found := re.fullmatch(plain, item))]


def holds_unread_code(path: str) -> bool:
    """Whether `path` holds code by its suffix or `#!` line, in a language that is not read."""
    if suffix := os.path.splitext(path)[1][1:]:
        return suffix.lower() in UNREAD
    try:
        with open(path, "rb") as f:
            return f.read(2) == b"#!" and not script_suffix(path)
    except OSError:
        return False


def one_of(starts: str, *literals: str) -> re.Pattern[str]:
    """What matches one of `literals`. `starts` is a class of the characters that one of them can start with, so that
    the rest of the text is passed over quickly.
    """
    return lazy(f"(?={starts})(?:" + "|".join(literals) + ")", re.S)


def slashes(starts: str, *literals: str) -> re.Pattern[str]:
    """one_of() the `//` and `/* */` comments of a language and its `literals`, in which no comment starts."""
    return one_of(starts, *literals, r"(?P<comment>//[^\n]*|/\*.*?(?:\*/|\Z))")


QUOTED = r'"(?:\\.|[^"\\\n])*"?'
CHARACTER = r"'(?:\\[^'\n]{1,8}|[^'\\\n])'"
# A language with code inside its strings: its code, the same inside `${` or `$(`, and per kind of string one up to
# its end or the next such start. A `slash` may start a regular expression, see starts_regex().
SCRIPT = (
    QUOTED,
    r"'(?:\\.|[^'\\\n])*'?",
    r"(?P<comment>//[^\n]*|/\*.*?(?:\*/|\Z))",
    r"(?P<slash>/)",
    r"(?P<string>`)",
)
KOTLIN = (
    r"""(?P<raw>\"\"\")""",
    r'(?P<string>")',
    CHARACTER,
    r"`[^`\n]*`",
    r"(?P<comment>//[^\n]*|/\*.*?(?:\*/|\Z))",
)
SHELL = (
    r"\\.",
    r"(?<!\$)\$'(?:\\.|[^'\\])*'?",  # in $'..', unlike '..', a backslash quotes
    r"'[^']*'?",
    r'(?P<string>")',
    # The start of a here-document, see heredoc_end().
    r"""(?P<heredoc>(?<!<)<<(?!<)(?P<dash>-?)[ \t]*(?:'(?P<single>[^'\n]*)'|"(?P<double>[^"\n]*)\""""
    r"""|\\?(?P<bare>[^\s;&|<>()'"`\\]+)))""",
    r"(?P<comment>(?<![^\s;&|()])#[^\n]*)",
)
BRACES = (r"(?P<open>\{)", r"(?P<close>\})")
SCRIPT_CODE = (
    one_of(r"""[/"'`]""", *SCRIPT),
    one_of(r"""[/"'`{}]""", *SCRIPT, *BRACES),
    {"string": lazy(r"(?:\\.|\$(?!\{)|[^`\\$])*(?:`|(?P<open>\$\{))?", re.S)},
)
KOTLIN_CODE = (
    one_of(r"""[/"'`]""", *KOTLIN),
    one_of(r"""[/"'`{}]""", *KOTLIN, r"(?P<open>\{)", r"(?P<close>\})"),
    {
        "string": lazy(r'(?:\\.|\$(?!\{)|[^"\\$\n])*(?:"|(?P<open>\$\{))?'),
        "raw": lazy(r'(?:[^"$]|\$(?!\{)|"(?!""))*(?:"{3,}|(?P<open>\$\{))?'),
    },
)
# The same with every bracket, for a file in which a `/` after a `)` or `}` may start a regular expression or divide:
# following the brackets takes several times longer.
BRACKET_TOKEN = one_of(r"""[/"'`(){}]""", *SCRIPT, *BRACES, r"(?P<left>\()", r"(?P<right>\))")
BRACKET_CODE = (BRACKET_TOKEN, BRACKET_TOKEN, SCRIPT_CODE[2])
# A `/` with another one behind it on its line, as a regular expression has.
TWO_SLASHES = lazy(r"/(?<![*/]/)(?![*/])(?=[^/\n]*/)")
# shortcut: the `)` of a `case` pattern in a `$(` inside a string ends the `$(`; count `case` if that is met.
SHELL_CODE = (
    one_of(r"""[\\'"<#$]""", *SHELL),
    one_of(r"""[\\'"<#$()]""", *SHELL, r"(?P<open>\()", r"(?P<close>\))"),
    {"string": lazy(r'(?:\\.|`(?:\\.|[^`\\])*`|\$(?!\()|[^"\\$`])*(?:"|(?P<open>\$\())?', re.S)},
)
INTERPOLATED = {
    "javascript": SCRIPT_CODE,
    "typescript": SCRIPT_CODE,
    "tsx": SCRIPT_CODE,
    "kotlin": KOTLIN_CODE,
    "bash": SHELL_CODE,
}
# A regular expression; without its `end`, what was read as one up to the end of its line.
REGEX = lazy(r"/(?![*/])(?:\\.|\[(?:\\.|[^\]\\\n])*\]?|[^/\\\n\[])+(?P<end>/)?")
# The rest of a closing tag, after its `</`.
TAG_END = lazy(r"[\w$.:-]*\s*>")
# An opening or closing tag; a fragment has no name.
TAG = lazy(r"<(/?)([A-Za-z][\w.:-]*|(?=>))")
# A word after which a `/` starts a regular expression, and one before the `(` of a condition.
BEFORE_REGEX = lazy(
    r"(?<![\w$.])(?:return|typeof|instanceof|in|of|new|delete|void|throw|case|do|else|yield|await|default|extends)\Z"
)
# A word after which a `{` starts an object.
VALUE_WORD = lazy(r"(?<![\w$.])(?:return|yield|await|throw|in|of|default|case)\Z")
CONDITION = lazy(r"(?<![\w$.])(?:if|while|for|for await|with)\s*\Z")
# Language -> its comments and literals; C and C++ have literal_of().
COMMENTS = {
    "go": slashes(r"""[/"'`]""", QUOTED, CHARACTER, r"`[^`]*`?"),
    "java": slashes(r"""[/"']""", r'''"""(?:\\.|[^\\])*?(?:"""|\Z)''', QUOTED, CHARACTER),
    "rust": slashes(
        r"""[/"'bcr]""",
        r"""(?<![\w$])[bc]?r(?P<hashes>#*)".*?(?:"(?P=hashes)|\Z)""",
        r""""(?:\\.|[^"\\])*"?""",
        CHARACTER,
    ),
    "python": one_of(
        r"""[#"']""",
        r'''"""(?:\\.|[^\\])*?(?:"""|\Z)''',
        r"'''(?:\\.|[^\\])*?(?:'''|\Z)",
        QUOTED,
        r"'(?:\\.|[^'\\\n])*'?",
        r"(?P<comment>#[^\n]*)",
    ),
}
# The languages in which a `/* */` comment can hold another one.
NESTING = ("kotlin", "rust")
COMMENT_MARK = lazy(r"/\*|\*/")


def nested_end(text: str, start: int) -> int:
    """Where the `/* */` comment at `start` ends, with the ones inside it."""
    depth = 0
    for m in COMMENT_MARK.finditer(text, start):
        depth += 1 if m[0] == "/*" else -1
        if not depth:
            return m.end()
    return len(text)


def code_end(text: str, at: int, comments: list[tuple[int, int]]) -> int:
    """Where the code before `at` ends: blank space and `comments` are passed over."""
    end, i = at, len(comments)
    while True:
        while end and text[end - 1].isspace():
            end -= 1
        if not i or comments[i - 1][1] < end:
            return end
        i -= 1
        end = comments[i][0]


def opens_value(text: str, at: int, comments: list[tuple[int, int]], *, in_value: bool) -> bool:
    """Whether the `{` at `at` starts an object and not a block, so that a `/` after its `}` divides. `in_value` says
    that the `{` around it starts an object: then a `:` is before a value, else after a `case` or a label.
    """
    end = code_end(text, at, comments)
    last = text[end - 1 : end]
    if last.isalnum():
        return bool(VALUE_WORD.search(text, max(end - 12, 0), end))
    if last == ":":
        return in_value
    return last != "" and last in "=([,?!&|+-*%^~"


def starts_regex(text: str, at: int, comments: list[tuple[int, int]], divides: set[int]) -> bool:
    """Whether a `/` at `at` can start a regular expression, going by what stands before it, past `comments`.

    `divides` has where each `)` and `}` is after which a `/` divides.
    """
    end = code_end(text, at, comments)
    last = text[end - 1 : end]
    if last in (")", "}"):
        return end - 1 not in divides
    if last.isalnum() or last in ("_", "$"):
        return bool(BEFORE_REGEX.search(text, max(end - 12, 0), end))
    return last not in ('"', "'", "`", "]") and text[end - 2 : end] not in ("++", "--")


def slash_after_bracket(text: str) -> bool:
    """Whether a `/` that may start a regular expression can follow a `)` or `}`: true of more texts than have one."""
    for m in TWO_SLASHES.finditer(text):
        window = text[max(m.start() - 500, 0) : m.start()]  # 500: quick on any text
        before = window.rstrip()
        while True:  # past the comments before it
            if before.endswith("*/") and (start := before.rfind("/*")) >= 0:
                before = before[:start].rstrip()
                continue
            start = before.find("//", before.rfind("\n") + 1)
            if start < 0 or "\n" not in window[len(before) :]:
                break
            before = before[:start].rstrip()
        if before.endswith((")", "}")):
            return True
    return False


def heredoc_end(text: str, m: re.Match[str], ends: dict[str, dict[str, list[int]]]) -> int:
    """Where the here-document that `m` starts ends, or `m` itself without a line that ends it.

    `ends` is filled on the first call: for `<<` and for `<<-`, where each line of `text` is.
    """
    if not ends:
        at = 0
        for line in text.split("\n"):
            bare = line.removesuffix("\r")
            for dash, word in (("", bare), ("-", bare.lstrip("\t"))):
                ends.setdefault(dash, {}).setdefault(word, []).append(at + len(line))
            at += len(line) + 1
    word = next(w for w in m.group("single", "double", "bare") if w is not None)
    body = text.find("\n", m.end())
    found = ends[m["dash"]].get(word, [])
    i = bisect_right(found, body + 1) if body >= 0 else len(found)
    return found[i] if i < len(found) else m.end()


def comment_spans(text: str, path: str, language: str) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """Where each comment of `text` starts and ends, and each template; `path` and `language` are of its file."""
    comments: list[tuple[int, int]] = []
    templates: list[tuple[int, int]] = []
    if language in INTERPOLATED:
        code, inner, strings = INTERPOLATED[language]
    else:
        code = inner = literal_of(path) if language in ("c", "cpp") else COMMENTS[language]
        strings = {}
    script = strings is SCRIPT_CODE[2]
    if script and slash_after_bracket(text):
        code, inner, strings = BRACKET_CODE
    # What is open: for a `${` or `$(` its string and where that starts; for a bracket whether it is a value.
    braces: list[tuple[re.Pattern[str], int] | bool] = []
    parens: list[bool] = []  # of each `(` that is open, whether it is that of a condition
    divides: set[int] = set()  # see starts_regex()
    ends: dict[str, dict[str, list[int]]] = {}  # see heredoc_end()
    at = failed = 0  # failed: up to here a `/` was read as part of what turned out to be no regular expression
    while m := (inner if braces else code).search(text, at):
        at = m.end()
        kind = m.lastgroup
        string = None
        if kind == "comment":
            if language in NESTING and m[0].startswith("/*"):
                at = nested_end(text, m.start())
            comments.append((m.start(), at))
        elif kind == "slash":
            start = m.start()
            # In JSX the `/` of a closing tag starts no regular expression.
            tag = language != "typescript" and text[start - 1 : start] == "<" and TAG_END.match(text, at)
            if start >= failed and not tag and (regex := REGEX.match(text, start)):
                if not regex["end"]:
                    failed = regex.end()
                elif starts_regex(text, start, comments, divides):
                    at = regex.end()
        elif kind == "heredoc":
            at = heredoc_end(text, m, ends)
        elif kind == "left":
            end = code_end(text, m.start(), comments)
            parens.append(bool(CONDITION.search(text, max(end - 12, 0), end)))
        elif kind == "right":
            if not (parens and parens.pop()):
                divides.add(m.start())
        elif kind == "open":
            braces.append(
                inner is BRACKET_TOKEN and opens_value(text, m.start(), comments, in_value=braces[-1:] == [True])
            )
        elif kind == "close" and braces:
            top = braces.pop()
            if isinstance(top, tuple):
                string = top
            elif top:
                divides.add(m.start())
        elif kind and kind in strings:
            string = strings[kind], m.start()
        if string and (part := string[0].match(text, at)):  # always: all of it is optional
            at = part.end()
            if part["open"]:
                braces.append(string)
            elif script:
                templates.append((string[1], at))
    return comments, templates


def markup_left_open(part: str) -> bool:
    """Whether `part` closes an element that it does not open, as text of a JSX element read as code does."""
    # Only a `/* */` comment or a template of several lines can hide what is below its first line.
    if "</" not in part or "\n" not in part or part.startswith("//"):
        return False
    opened = set()
    for closes, name in TAG.findall(part):
        if closes and name not in opened:
            return True
        opened.add(name)
    return False


def language_of(path: str) -> str:
    """The language of the file `path`, "" for one without definitions."""
    suffix = os.path.splitext(path)[1][1:] or script_suffix(path)
    return next((language for language, suffixes in EXTENSIONS.items() if suffix in suffixes.split()), "")


# The languages in which a comment indented further than the definition is in the body of the one above, as ast-grep
# counts it.
INDENT_COMMENT = {"python"}
# The plug-ins' languages without an alias: the scanner knows their line comment alone, so ast-grep says the comments.
PARSED_COMMENTS: set[str] = set()


def is_module(definition: Def, lines: list[str]) -> bool:
    """Whether `definition` is a Rust `mod`; `lines` are its file's. It is found by its name and outlined, and is a
    container otherwise: a line or a name in it belongs to what is inside, as in a namespace of another language.
    """
    if language_of(definition.path) != "rust" or definition.line > len(lines):
        return False
    return re.search(r"(?<![\w$])mod\s+$", lines[definition.line - 1][: definition.column]) is not None


def long_class(definition: Def, defs: list[Def], lines: list[str]) -> tuple[int, list[str]] | None:
    """For a class of more than CLASS_LINES lines that has members: the last line of its header, and a line for each
    member. None for any other definition. `defs` and `lines` are its file's.
    """
    text = lines[definition.line - 1]
    head = CLASS_HEAD.search(text[: definition.column])
    after = text[definition.column + len(definition.name) :]
    # `struct name make(void)` is a function.
    is_class = CLASS_VALUE.match(after) or (head and not (head[1] in ("struct", "union") and after.startswith("(")))
    if not is_class or definition.last - definition.first < CLASS_LINES:
        return None
    members: list[Def] = []
    for d in defs:  # sorted: what holds another comes first
        inside = (d.line, d.column) > (definition.line, definition.column) and d.last <= definition.last
        if inside and d.first >= definition.first and not any(m.first <= d.first and d.last <= m.last for m in members):
            members.append(d)
    if not members:
        return None
    header = range(definition.line, min(definition.line + 10, definition.last) + 1)
    code = blanked(definition.path)[1]  # without comments: one may follow what ends the header
    end = next((n for n in header if code[n - 1].rstrip().endswith(("{", ":"))), definition.line)
    return end, [f"{d.path}:{d.first} {d.name}" for d in members]


def has_definitions(path: str) -> bool:
    """Whether ast-grep may find definitions in the file `path`. It panics on a name that is not UTF-8."""
    return shown(path) == path and bool(language_of(path))


def is_function(definition: Def, lines: list[str]) -> bool:
    """Whether `definition` is a function or method, by what stands around its name; `lines` are its file's."""
    if definition.line > len(lines):  # the file has changed
        return False
    language = language_of(definition.path)
    text = lines[definition.line - 1]
    before, after = text[: definition.column], text[definition.column + len(definition.name) :]
    if word := FUNCTION_WORDS.get(language):
        # Also a block that a Rust macro declares, see rules(); its name may be on the next line.
        opening = before if before.strip() or definition.line == 1 else lines[definition.line - 2]
        declared = language == "rust" and opening.rstrip().endswith("!(")
        return declared or re.search(rf"(?<![\w$]){word}(?![\w$])", before) is not None
    # A type, a namespace or a macro.
    words = r"(?:(?<![\w$])(?:class|interface|trait|namespace|module|object|record|enum|type)|#\s*define)\s+$"
    if re.search(words, before) or CLASS_VALUE.match(after):
        return False
    # These languages have no other definitions with a body.
    if language in ("bash", "javascript", "typescript", "tsx") or before.startswith("func"):
        return True
    if language == "go" and re.match(r"[^=:]*:?=\s*func\b", after):  # a closure, see rules()
        return True
    if not after.strip() and definition.line < len(lines):  # the parameters start on the next line
        after = lines[definition.line]
    return re.match(r"\s*(<[^()]*>)?\s*\(", after) is not None


def without_comments(lines: list[str], path: str, language: str) -> list[str]:
    """`lines` of the file `path` with its comments as spaces, as its language reads them: a `/*` in a string or in a
    `//` comment opens none.
    """
    text = "\n".join(lines)
    return blank_spans(text, comment_spans(text, path, language)[0]).split("\n")


HEADERS: dict[str, tuple[re.Pattern[str], tuple[tuple[str, bool], ...]]] = {}


same_build("4d157cd6681ee167")
