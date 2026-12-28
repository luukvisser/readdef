"""readdef NAME... [PATH...]: print the functions, methods, classes, types, constants and
variables named NAME, whole and with line numbers, from the comment above them, or their first decorator,
attribute or `template`, on, found with ast-grep's syntax tree. Local variables of functions are not results.
In C and C++ also macros, and ast-grep reads them a second time,
from a temporary copy without the preprocessor lines and macros that hide or cut a definition.

Arguments, in any order except that the first is a name even when a file or folder is called so, and a folder named
first, with a name after it, is looked up as a name too:
- NAME, or several split by spaces or commas. `Class.method`, `ns::Class::f` and `Class#method` print only what is in
  that container: an enclosing definition, a Go receiver, a Rust `impl` or `mod`, a C++ namespace or `Class::`.
  A NAME with `*` or `?` is a pattern and prints every matching definition, as in 'test_*'.
- A Markdown heading: its section is printed up to the next heading, with its subheadings listed. An argument is a
  heading when it starts with `#`, or has a space and a Markdown file is named or it is no list of names. In a
  folder, headings are searched only for a heading and for a NAME without a definition in code, and for a NAME only in
  the same case: one that differs in case is named as near.
- A release of a Markdown changelog, by its version: `1.2.3`, `v1.2.3`, `[1.2.3]`, `Unreleased` or `[Unreleased]`,
  with or without a date or link after it. Its whole section is printed, up to the next heading of the same or a
  higher level, so subsections like `### Added` are inside it, and `--outline` gives the heading that range. Only the
  version is compared, without brackets, a leading `v` or case, as Keep a Changelog, release-please,
  conventional-changelog, towncrier's Markdown mode and GitHub's release notes write them.
- PATH: a later argument that exists, and a first one that also has a `/` or a known file suffix, so `./x` is always
  a path. A first argument that is an existing folder is a path too when a name follows it, and is looked up as a
  name as well: a real definition wins, and when none is found it stays the path, so `src parse` looks up parse
  under src. One with a `/` or such a suffix that does not exist is an error: it is reported, and the other paths
  are searched; when no PATH exists, nothing is. A method called like a suffix is `Class::go`, not `Class.go`, and
  `res.json` of JavaScript is `res::json`. Without a NAME or heading, each PATH that is a file is printed whole, as
  FILE:1-<last line>. An existing file of a type readdef does not parse (no known suffix and no `#!` line that names
  a language) is a path too, even as a first argument without a `/`: one that is no valid name is a path at once,
  and one that is a valid name or `Class.method` is looked up as that first and printed whole when no definition or
  heading is found, so a real definition still wins. When all the arguments are such files, all are printed whole.
- FILE:LINE (also FILE:LINE:COL): the innermost function or class around that line, in a
  Markdown file the section. A class of more than 150 lines is printed as its header and a list of its members.
  A line outside every definition prints the top-level statement around it — a multi-line import, a constant,
  a config table, __all__ and so on — where the parser gives one; a long statement is cut as a long function is.
- FILE:A-B: lines A to B of any text file, also written FILE A B. A function or method that starts there and ends
  after B is printed to its end when that makes at most 250 lines, else one line says where it ends. FILE:A- prints
  from line A to the end of the file, FILE:-N the last N lines (the whole file when it has fewer than N).
- FILE:A-B,C-D or FILE:A,B: several of these lines and ranges in one file, also with FILE:A- and FILE:-N.

`readdef -e PATTERN [PATH...] [FILE:A-B...]` takes no NAME: it prints the innermost function or
method around each line that ripgrep's regex PATTERN finds, case-sensitive, and any
other hit outside every definition as the top-level statement around it, where the parser gives one
(a hit inside a class but no function keeps its path:line:text). When no hit is in a function or method, a hit in
a Markdown file prints the section around it. Binary files in folders are passed over, as rg does.
A function or section is printed whole, or in part when that leaves out 25 lines or more: its heading or the
10 lines from its name, those of the innermost function around each hit, and 3 lines on each side of each hit,
`...` for what is between, and the FILE:A-B that prints it whole.
Above 250 printed lines together, of the functions or sections that hold the first 50 hit lines,
those with the fewest lines to print are printed while they fit and the others are listed with their hit
lines, then the left-out hits per file.
FILE:A-B (also FILE:LINE, FILE:A-, FILE:-N, FILE:A-B,C) instead of a PATH counts only the hits in those lines, unless
FILE is also given whole. With no hit at all, a plain name the pattern holds gets the line a name lookup prints
for it: the defined names close to it in spelling or words.

`readdef --callers NAME[,NAME...] [PATH...]` (experimental) takes names and paths as above, and finds real call
expressions whose callee's last name is one of the names, with ast-grep, in every language below: for `a.b.c(1)`
the name is `c`. It prints them as -e prints hits: the innermost function or method around each call, whole or in
part, and a call in no function as path:line:text, under the same limits. It matches by name only: an alias, a call
through a variable, a dynamic call and a macro are not seen, and in bash a command name is the callee. A NAME with
no call gets one line `readdef: no call found: NAME` and the exit code is 1, as for a name that is not found.

`readdef --call-lines NAME[,NAME...] [PATH...]` (experimental) finds the same calls and prints one line per call,
and nothing around them, under the same limits: for listing where a name is called, not for reading the code
around each call. A call in a function or method prints as path:line: name: text, with the name of the innermost
function or method that holds it, which a name lookup finds again; a call in no function, at module or class
level or in a field initializer, keeps the bare path:line:text. Its limit is --callers' own: it matches by the
callee's last name only, so an alias or a call through a variable is missed. A NAME with no call gets
`readdef: no call found: NAME`, with the near defined names a name lookup suggests for it when it has no
definition, and the exit code is 1.

Languages, by file extension, or without one by the `#!` line: Python, JavaScript, TypeScript, TSX, Go, Kotlin,
Rust, Java, C, C++ (also in .h) and bash. The repository's docs/languages.md
lists the forms found and the limits.
PATH defaults to the current directory; hidden files are searched and
gitignored ones are not, unless named. A file ast-grep does not search is
reported. It needs ripgrep (rg): in a folder ast-grep gets only the files that hold a NAME as a word, so another
file there that cannot be searched is not reported, and .rgignore counts. In a folder of a git repository ripgrep
searches from the repository's root.
A definition wholly inside another of the same NAME, as a constructor in its class, is printed and counted with
that one only.
A NAME with several definitions in files found in folders that together have more than 250 lines has the smallest
printed while they fit, its variables chosen last, and at most 50 of the others listed by line numbers, without their
source. When only one would be listed, it is printed too if together they have at most 500 lines.
A NAME that is not found gets one line: defined
names close to it in spelling or words and where the word occurs; also files with the word whose
language is not read, such as .rb or .php, and where its repository defines it. Up to 5 lines with the word in code
that is not parsed follow as path:line:text. Not when the NAME is an existing file of a type readdef does not
parse: that file is printed whole instead, as FILE:1-<last line>.
FILE:LINE in a file type that is not covered prints the 5 lines on each side of that line and says that
the file is not parsed, or past its end how many lines it has.
Everything is printed on stdout, at most 24,000 characters of it (READDEF_MAX_CHARS): a harness may drop a longer
result. Then sources are printed whole while they fit, and the last line names the others as arguments for the next
call; when none fits, the first is cut at the end of a line.
When a better command exists, one last line `tip: <command>` suggests it, shell-quoted: a misspelled name, a name
that is also a file, a file printed whole while other places were given, -e with a bare defined name, a range cutting
a definition or equal to one, a large code file printed whole, and a quiet spelling (FILE A B, --grep and the other
aliases below). READDEF_HINTS=0 turns the tips off; no tip follows a bad use or a failed call, and none suggests a
command that fails. The quiet spellings: --grep, --around and --containing for -e,
--list and --signatures for --outline, --calls for --callers, and --head N, --tail N, --last N, --from N for
FILE:1-N, FILE:-N and FILE:N-. An option readdef does not know gets one line: the command without it when every
argument left is a real name or path, else the valid forms, not the usage. READDEF_RANGES=0 (experimental, for tests)
refuses a range: it is not printed, and one line gives the better command instead, with exit 2.
Exit 0 when everything asked for is found, with -e any hit, 1 when not, 2 on bad use, a PATH that does not
exist or is no file or folder, a named file that could not be searched or folder
that could not be listed, a folder that ast-grep got whole and crashed on, a match
that cannot be read, a failed second read of C or C++, no usable ast-grep or output
that cannot be written.
"""

import atexit
import binascii
import contextlib
import errno
import functools
import glob
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from bisect import bisect_left, bisect_right
from collections import Counter, namedtuple
from collections.abc import Callable, Iterable, Iterator

if sys.platform == "linux":  # only there is the limit below set
    import resource

USAGE = (
    'usage: readdef NAME... [PATH...] [FILE:LINE|FILE:A-B...]   (NAME, Class.method or "# Heading"; spaces or commas)\n'
    "without a NAME or heading, each file is printed whole, and a folder's files too\n"
    'example: readdef parse_args Config.load "## Setup" src/ app.py:42\n'
    "a NAME with * or ? is a pattern, as in 'test_*'; a PATH with *, ? or [...] is a glob of files\n"
    "FILE A B means FILE:A-B; a folder may come first\n"
    "FILE:A- prints line A to the end of the file, FILE:-N the last N lines\n"
    "a release by version (1.2.3, v1.2.3, [1.2.3], Unreleased) prints its whole section in a Markdown file\n"
    "an existing file readdef does not parse is printed whole when named and no name is found\n"
    "or: readdef -e PATTERN [PATH...] [FILE:A-B...]"
    "   (the function, or Markdown section, around each line the regex finds; long ones in part)\n"
    "--near (experimental): for a name that is not found, also print the first one suggested for it (not with -e)\n"
    "or: readdef --outline (experimental) FILE...   (each file's definitions: line range and signature, no bodies)\n"
    "or: readdef --callers (experimental) NAME[,NAME...] [PATH...]\n"
    "   (the function around each call of NAME, matched by the callee's last name only)\n"
    "or: readdef --agents   (the instruction text for AGENTS.md or CLAUDE.md)"
)
# What --agents prints; docs/agents.md shows the same text.
AGENTS = """\
- **Read code with `readdef`, not with `sed -n` or line ranges.** It prints numbered definitions. \
Ask for all at once.
  - A call fits what the harness keeps: make big ones separate tool calls in one step, \
not chained with `;`.
  - Known name: `readdef NAME[,NAME...] [PATH...]`, no search first.
  - Known text in it: `readdef -e PATTERN [PATH...]` prints the functions or Markdown sections around the hits, \
long ones in part.
  - Known line, range or file: `readdef FILE:LINE`, `readdef FILE:A-B,C-D` or `readdef FILE`.
  - A file's shape first: `readdef --outline FILE` lists each definition's signature with its line range, \
without the body.
  - Prefer a name over a whole file or folder: those print everything in them, which costs context.
  - Only where or which, or readdef finds nothing: `rg -n`. Do not print code too."""


class Lazy:
    """A regular expression that is compiled when it is first used, so that a call pays only for the ones it needs.

    What is looked up on it once stays on it, so that a use costs what one of a compiled pattern does.
    """

    def __init__(self, pattern: str, flags: int) -> None:
        self._source = pattern, flags

    def __getattr__(self, name: str) -> object:
        value = getattr(re.compile(*self._source), name)
        setattr(self, name, value)
        return value

    @property
    def __class__(self) -> type:  # so that the functions of `re` take it as a compiled pattern
        return re.Pattern


def lazy(pattern: str, flags: int = 0) -> re.Pattern[str]:
    """re.compile(), put off until the pattern is used."""
    return Lazy(pattern, flags)  # ty: ignore[invalid-explicit-return]


# The words of a name: setTypeAdd and set_type_add both hold set, type and add.
WORDS = lazy(r"[A-Z]+(?![a-z])|[A-Z][a-z0-9]*|[a-z0-9]+")
# A defined name that only shares words with the one asked for is suggested when they weigh this much: see
# ranked_by_words().
MIN_SCORE = 2.0
IDENT = lazy(r"[A-Za-z_$][A-Za-z0-9_$]*")
SEPARATOR = lazy(r"::|\.|#")  # between a container's name and a name
# FILE:LINE, FILE:LINE:COL, FILE:A-B, FILE:A- (to the end), FILE:-N (the last N lines) and several of them as
# FILE:A-B,C, also with the `:` that grep leaves behind. A spot is a line, optionally with a column or a last line;
# a last line of "" is the end of the file, and a negative line with no last line is the last -line lines.
SPOT = lazy(r"(-?\d+)(?::\d+|-(\d*))?")
LOCATION = lazy(r"(.*?[^:]):(-?\d+(?::\d+|-\d*)?(?:,-?\d+(?::\d+|-\d*)?)*):?", re.S)
# An argument with one of these, or with a `/`, is meant as a path.
PATH_SUFFIXES = frozenset(
    "py pyi js jsx mjs cjs ts tsx mts cts go rs java kt kts c h cc c++ cpp cu cxx hh hpp ino sh bash "  # noqa: SIM905
    "md markdown json yaml yml toml txt".split()
)


def looks_like_path(arg: str) -> bool:
    """Whether `arg` is meant as a path by its spelling alone: a dot folder, a `/`, or a known file suffix."""
    return arg in (".", "..") or "/" in arg or os.sep in arg or os.path.splitext(arg)[1][1:] in PATH_SUFFIXES


# git's core.excludesFile, as ripgrep reads it.
EXCLUDES_FILE = lazy(r'(?im)^\s*excludesfile\s*=\s*"?\s*(\S+?)\s*"?\s*$')
# What has a meaning of its own in one of ripgrep's globs.
GLOB_SPECIAL = lazy(r"[*?\[\]{}\\]")
# What makes a path a glob of files: *, ? and [...]. A bare name with * or ? stays a name pattern (is_pattern).
GLOB_CHARS = lazy(r"[*?[]")


def has_glob(path: str) -> bool:
    """Whether `path` holds a glob character — *, ? or [ — so it may name several files."""
    return bool(GLOB_CHARS.search(path))


# A class of more lines is not printed whole around a line.
CLASS_LINES = 150
# What follows the name of a member that a JavaScript class is set to, also through a chain.
CLASS_VALUE = lazy(r"(?:\s*=\s*[\w$.]+)*\s*=\s*class(?![\w$])")
# What stands before the own name of a JavaScript function or class that is a value.
OWN_NAME = lazy(r"=\s*(?:async\s+)?(?:function(?![\w$])\s*\*?|class(?![\w$]))\s*$")
# What stands before the name of a class on its line.
CLASS_HEAD = lazy(
    r"(?<![\w$])(class|interface|trait|namespace|object|record|struct|union)\s+(?:[\w$]+(?:\([^()]*\))?\s+)*$"
)
# The most that is read to say something about a name that is not found.
HINT_BYTES = 40_000_000

# Node kinds whose `name` field is the definition's name, per ast-grep language.
BY_NAME_FIELD = {
    "python": ("function_definition", "class_definition"),
    "bash": ("function_definition",),
    "go": ("function_declaration", "method_declaration", "method_elem", "type_spec", "type_alias"),
    "rust": (
        "function_item",
        "function_signature_item",
        "struct_item",
        "enum_item",
        "union_item",
        "trait_item",
        "type_item",
        "macro_definition",
    ),
    "java": (
        "class_declaration",
        "interface_declaration",
        "enum_declaration",
        "record_declaration",
        "annotation_type_declaration",
        "method_declaration",
        "constructor_declaration",
    ),
}
JS_KINDS = ("function_declaration", "generator_function_declaration", "method_definition", "class_declaration")
TS_ONLY = (
    "abstract_class_declaration",
    "enum_declaration",
    "interface_declaration",
    "type_alias_declaration",
    "function_signature",
    "method_signature",
    "abstract_method_signature",
    "internal_module",  # namespace
)
# C++ also has these kinds with a body, and these with a `name` field.
C_TYPES = ("struct_specifier", "union_specifier", "enum_specifier")
CPP_TYPES = (*C_TYPES, "class_specifier")
CPP_BY_NAME = ("alias_declaration", "concept_definition")
# Calls whose result is the function or component they are given.
WRAPPERS = r"^(React\.)?(memo|forwardRef|useCallback)$"
# Kotlin's grammar has no name field: the name is a direct child node.
KOTLIN_KINDS = ("function_declaration", "class_declaration", "object_declaration", "companion_object", "type_alias")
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
WALKED = frozenset(suffix for suffixes in EXTENSIONS.values() for suffix in suffixes.split())
# Files with code that no rule here reads, so that a name that is not found may be defined in one.
UNREAD = frozenset(
    "ahk asm astro awk bat clj cljc cljs cmd cr cs dart el erl ex exs f f90 f95 fish fs fsi fsx gradle groovy hrl hs "  # noqa: SIM905
    "jl lisp lua m ml mli mm nim nix pas php pl pm ps1 psm1 r rake rb rkt s sc scala scm sol sql sv svelte swift tcl v "
    "vb vim vue zig".split()
)
C_SUFFIXES = frozenset("c h cc c++ cpp cu cxx hh hpp ino".split())  # noqa: SIM905
# The languages whose grammar inserts a missing bracket as a zero-width token that the pattern rule in rules()
# finds, measured on broken samples and on valid real code: no valid file gave a hit in these. TypeScript, Kotlin,
# C and C++ are not in it: the rule fired on valid code there (webpack's WebpackOptions.ts, ha-android's
# HASearchField.kt, redis's .c files, fmt's .cc files).
MISSING_OK = frozenset("python javascript tsx go rust java bash".split())  # noqa: SIM905
# ast-grep reads a .h file as C. The C++ grammar reads C headers too, and most C++ is in .h files.
CONFIG = "languageGlobs: {cpp: ['*.h']}\n"
MARKDOWN = (".md", ".markdown")
ATX = lazy(r" {0,3}(#{1,6})(?:\s|$)")
SETEXT = lazy(r" {0,3}(=+|-+)\s*$")
FENCE = lazy(r"\s*(`{3,}|~{3,})")
# A line that starts a quote, table, list item or indented code, so an underline below it makes no setext heading.
BLOCK_START = lazy(r" {4}|\t| {0,3}(?:[>|]|[-*+](?:\s|$)|\d+[.)]\s)")
# A release by its version, as the common changelog formats write the heading: `1.2.3`, `v1.2.3`, `[1.2.3]`,
# `Unreleased`, `[Unreleased]`, with or without a date or link after it (Keep a Changelog, release-please,
# conventional-changelog, towncrier's Markdown mode, GitHub's release notes). release_key() compares the version
# alone: without the brackets and a leading `v`, casefolded, and nothing after it.
RELEASE = lazy(r"\[?\s*(?:v)?(\d+(?:\.\d+)+(?:[-+.]?[0-9A-Za-z][0-9A-Za-z.-]*)?|unreleased(?![0-9A-Za-z]))\s*\]?", re.I)
# Path characters for one ast-grep run. Windows allows 32,767 for the whole command line: there the rules, which
# grow with the names, the configuration's path and 200 for the other arguments come off that.
# Elsewhere, larger batches start ast-grep less often.
BATCH = 100_000
WINDOWS_LINE = 32_767 - 200
LARGE = 3_000_000  # bytes of a C or C++ file
# The address space of one ast-grep run, on Linux. A deeply nested file takes about 2 GB of memory for each MB.
MEMORY = 1 << 30
# After this many runs that crashed, a group of files that crashes is no longer split to find the file that does it.
CRASHES = 50
CRASHED = "ast-grep crashed or ran out of memory"
# The signals that end readdef and leave no temporary folder behind: all there are, without those that end no process
# by default, cannot be caught or are the system's own (getsignal: None), those that stand for a fault of a program,
# where a handler could be run again and again, and SIGPIPE, which Python ignores and cli() ends on.
STOPPED = {number for number in signal.valid_signals() if signal.getsignal(number) is not None} - {
    getattr(signal, f"SIG{name}", None)
    for name in "KILL STOP TSTP TTIN TTOU CONT CHLD URG WINCH INFO SEGV BUS FPE ILL TRAP PIPE".split()  # noqa: SIM905
}
# A name with several definitions in searched folders that have more than LINES lines together has LISTED of their
# places printed, without source. An extra call costs as much as about 180-330 unneeded lines (measured: re-read
# context of 8,200 tokens weighted, 7-13 tokens a line, 28 later turns that re-send the text).
LINES = 250
LISTED = 50
# A harness may replace a longer result by its start and a file path: Claude Code does that above 30,000 characters.
# The default leaves room for another command in the same step.
MAX_CHARS = 24_000
# A name that is not found is looked for in the whole repository only when the files that hold it have at most this
# many bytes together: that keeps a miss within about 100 ms of what it costs otherwise.
# shortcut: a common name gets no place then; search it in parts if that is missed.
ELSEWHERE_BYTES = 800_000
# Below this many bytes of files searched, the -error rules ride along in the search itself: matching them costs
# less than re-parsing the files in a second run (measured: about 0.03 s per MB of Python searched, against about
# 0.06 s per MB re-parsed plus a run). Above it they stay out — matching them costs every node of every file
# searched — and error_spans() runs them once over the files whose blocks are printed.
RIDE_BYTES = 2_000_000
# A comment above a definition is printed with it up to this many lines, in whole comment blocks.
COMMENT_LINES = 30
# `export` on a line of its own above a JavaScript or TypeScript definition.
EXPORT = lazy(r"\s*export(\s+default)?\s*$")
# A comment at the start of a file with one of these words is the file's, not its first definition's.
LICENCE = lazy(r"copyright|licen[cs]e|spdx", re.I)
# Where the name of a function or method comes after this word; for the other languages see is_function().
FUNCTION_WORDS = {"python": "def", "rust": "fn", "kotlin": "fun"}
# -e prints a block in part (its first lines or its heading, and CONTEXT lines on each side of each hit) when
# that leaves out at least SAVED lines.
CONTEXT = 3
SAVED = 25
# Of a function, an excerpt prints this many lines from the one with its name, which hold its signature.
HEADER = 10
# Around a line of a file that is not parsed, this many lines on each side.
NEAR = 5
# Of a name that is not found, at most this many lines that hold it in files that are not parsed.
MATCHES = 5
# How much of a line that PATTERN finds is printed.
CUT = 200
# Of more distinct words than this that share a word with a name, none is suggested.
# shortcut: in such a tree only names close in spelling are found.
WORD_POOL = 200_000
# What a `#!` line names, without a version number -> the suffix of its language.
INTERPRETERS = {
    **dict.fromkeys(("sh", "bash", "zsh", "ksh", "dash", "ash"), "sh"),
    **dict.fromkeys(("python", "pypy", "uv"), "py"),
    **dict.fromkeys(("node", "nodejs"), "js"),
    **dict.fromkeys(("bun", "deno", "ts-node", "tsx"), "ts"),
}
# ast-grep writes a status line in pieces, and the error for a folder it cannot list may land between two of them.
OS_ERROR = lazy(r"ERROR: (.*\(os error \d+\))\n")
# The status line of a file: `%s` is the pattern of its name.
STATUS = r"^sg: entity\|file\|(%s): (?:skipped=(\w+)|language=(\w+),appliedRuleCount=[1-9])"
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
NOT_NEWLINE = lazy(r"[^\n]")
C_TOKEN = lazy(r"[A-Za-z_]\w*|\d[\w.]*|::|->|[^\w\s]")
# What a macro is called, by convention.
MACRO = lazy(r"_*[A-Z][A-Z0-9_]{2,}")
QUALIFIERS = ("const", "noexcept", "override", "final", "volatile")
SPECIFIERS = ("static", "inline", "extern", "constexpr", "virtual", "explicit", "const", "friend", "typedef")

# An empty file that ast-grep and rg can read as a target or configuration, created on first use.
# os.devnull is `nul` on Windows, which neither program can open as a file; there an empty temporary file is
# made instead. The prefix is not `readdef-`, which the tests of a temporary folder's cleanup look for;
# cli() ends with os._exit(), which skips atexit. When no temporary folder can be made, os.devnull is the
# best there is, and on Windows the searches that need a real file say so themselves.
_EMPTY_FILE: list[str] = []


def empty_file() -> str:
    """The path of an empty file: os.devnull, which works on POSIX, or on Windows a temporary file, made once."""
    if not _EMPTY_FILE:
        if os.name == "posix":
            _EMPTY_FILE.append(os.devnull)
        else:
            try:
                fd, path = tempfile.mkstemp(prefix="rd-")
                os.close(fd)
                _EMPTY_FILE.append(path)
                atexit.register(remove_empty_file)
            except OSError:
                # shortcut: ast-grep cannot read `nul`, so the search fails; write no file elsewhere
                _EMPTY_FILE.append(os.devnull)
    return _EMPTY_FILE[0]


def remove_empty_file() -> None:
    """Remove the empty file of empty_file(), if it was made; called before os._exit(), which skips atexit."""
    if _EMPTY_FILE and _EMPTY_FILE[0] != os.devnull:
        with contextlib.suppress(OSError):
            os.unlink(_EMPTY_FILE[0])
        _EMPTY_FILE.clear()


# The root node kind and the statement kinds that can be its direct children, per ast-grep language, for finding
# the top-level statement a line belongs to. A -e hit or a FILE:LINE outside any definition prints that statement
# whole, as a definition is printed; a language not here keeps the old behaviour (the hit line, or "is in no
# definition"). The kinds are those the grammars give as direct children of the root, each checked against the
# ast-grep version in dependencies; a kind a grammar adds later is missed, and the old behaviour applies to a hit
# in it. ERROR is left out on purpose: in a file with a syntax error the old behaviour applies, not a guess at
# what the broken code means. Markdown is not here: a hit in it prints the section around it, as before.
#
# A container kind is not a statement: it holds other statements, and the statement a hit belongs to is the direct
# member inside it, also when nested (a namespace in a namespace, a declaration in an include guard). A hit on the
# container's own opening or closing line is in no member, so it keeps the old behaviour. CONTAINERS lists them per
# language; they are left out of the statement kinds above and become extra parents in statement_rules().
CONTAINERS = {
    "c": ("preproc_if", "preproc_ifdef", "preproc_else", "preproc_elif", "linkage_specification"),
    "cpp": (
        "preproc_if",
        "preproc_ifdef",
        "preproc_else",
        "preproc_elif",
        "linkage_specification",
        "namespace_definition",
        "template_declaration",
    ),
    "rust": ("mod_item", "foreign_mod_item"),
    "typescript": ("internal_module", "module", "ambient_declaration"),
    "tsx": ("internal_module", "module", "ambient_declaration"),
}
# Some grammars put an intermediate node between a container and its members: C++ and Rust wrap the members of
# a namespace or module in a declaration_list, TypeScript wraps them in a statement_block. The members are direct
# children of the intermediate node, not of the container, so statement_rules() looks through it. A language not
# here has the members as direct children of the container.
INTERMEDIATE = {
    "cpp": "declaration_list",
    "rust": "declaration_list",
    "typescript": "statement_block",
    "tsx": "statement_block",
}
TOP_LEVEL = {
    "python": (
        "module",
        (
            "import_statement",
            "import_from_statement",
            "future_import_statement",
            "expression_statement",
            "function_definition",
            "decorated_definition",
            "class_definition",
            "if_statement",
            "for_statement",
            "while_statement",
            "try_statement",
            "with_statement",
            "match_statement",
            "type_alias_statement",
            "pass_statement",
            "break_statement",
            "continue_statement",
            "return_statement",
            "global_statement",
            "nonlocal_statement",
            "delete_statement",
            "assert_statement",
            "exec_statement",
            "print_statement",
            "comment",
        ),
    ),
    "javascript": (
        "program",
        (
            "import_statement",
            "export_statement",
            "variable_declaration",
            "lexical_declaration",
            "function_declaration",
            "generator_function_declaration",
            "class_declaration",
            "expression_statement",
            "if_statement",
            "for_statement",
            "for_in_statement",
            "while_statement",
            "do_statement",
            "try_statement",
            "switch_statement",
            "comment",
            "debugger_statement",
            "empty_statement",
            "statement_block",
            "labeled_statement",
            "break_statement",
            "continue_statement",
            "return_statement",
            "throw_statement",
        ),
    ),
    "typescript": (
        "program",
        (
            "import_statement",
            "export_statement",
            "variable_declaration",
            "lexical_declaration",
            "function_declaration",
            "generator_function_declaration",
            "class_declaration",
            "abstract_class_declaration",
            "interface_declaration",
            "type_alias_declaration",
            "enum_declaration",
            "if_statement",
            "for_statement",
            "for_in_statement",
            "while_statement",
            "do_statement",
            "try_statement",
            "switch_statement",
            "comment",
        ),
    ),
    "tsx": (
        "program",
        (
            "import_statement",
            "export_statement",
            "variable_declaration",
            "lexical_declaration",
            "function_declaration",
            "generator_function_declaration",
            "class_declaration",
            "abstract_class_declaration",
            "interface_declaration",
            "type_alias_declaration",
            "enum_declaration",
            "if_statement",
            "for_statement",
            "for_in_statement",
            "while_statement",
            "do_statement",
            "try_statement",
            "switch_statement",
            "comment",
        ),
    ),
    "go": (
        "source_file",
        (
            "package_clause",
            "import_declaration",
            "const_declaration",
            "var_declaration",
            "type_declaration",
            "function_declaration",
            "method_declaration",
            "comment",
        ),
    ),
    "rust": (
        "source_file",
        (
            "use_declaration",
            "extern_crate_declaration",
            "const_item",
            "static_item",
            "function_item",
            "function_signature_item",
            "struct_item",
            "enum_item",
            "union_item",
            "trait_item",
            "impl_item",
            "type_item",
            "macro_definition",
            "macro_invocation",
            "attribute_item",
        ),
    ),
    "java": (
        "program",
        (
            "package_declaration",
            "import_declaration",
            "class_declaration",
            "interface_declaration",
            "enum_declaration",
            "record_declaration",
            "annotation_type_declaration",
            "method_declaration",
            "constructor_declaration",
            "field_declaration",
            "block",
            "static_initializer",
        ),
    ),
    "kotlin": (
        "source_file",
        (
            "package_header",
            "import_list",
            "function_declaration",
            "class_declaration",
            "object_declaration",
            "companion_object",
            "type_alias",
            "property_declaration",
            "secondary_constructor",
            "primary_constructor",
        ),
    ),
    "c": (
        "translation_unit",
        (
            "preproc_include",
            "preproc_def",
            "preproc_function_def",
            "preproc_call",
            "declaration",
            "function_definition",
            "struct_specifier",
            "union_specifier",
            "enum_specifier",
            "type_definition",
            "comment",
        ),
    ),
    "cpp": (
        "translation_unit",
        (
            "preproc_include",
            "preproc_def",
            "preproc_function_def",
            "preproc_call",
            "declaration",
            "function_definition",
            "struct_specifier",
            "union_specifier",
            "enum_specifier",
            "class_specifier",
            "type_definition",
            "alias_declaration",
            "concept_definition",
            "using_declaration",
            "friend_declaration",
            "comment",
        ),
    ),
    "bash": (
        "program",
        (
            "function_definition",
            "variable_assignment",
            "command",
            "if_statement",
            "for_statement",
            "while_statement",
            "case_statement",
            "pipeline",
            "list",
            "subshell",
            "redirected_statement",
            "comment",
            "command_substitution",
            "process_substitution",
            "heredoc_redirect",
            "file_redirect",
            "negated_command",
        ),
    ),
}


def rules(
    names: list[str],
    *,
    variables: bool = True,
    languages: set[str] | None = None,
) -> str:
    """The rules that find `names`: of `languages`, or of all; without `variables`, none for constants and variables.
    The -error rules are not emitted here: they cost every node of every file searched, so error_spans() runs them
    alone, over the few files that need them."""
    # Each name is checked against IDENT or PATTERN before it lands in the YAML; "$" is the only regex metacharacter
    # they allow, so it is escaped, and a pattern's `*` and `?` are translated.
    rx = "^(" + "|".join(name_rx(name) for name in names) + ")$"
    # `nm` is a wanted name. $N, the node that holds it, says which name and which definition a match is for.
    nm = f"nm: {{regex: '{rx}', pattern: $N}}"
    named = "{field: name, matches: nm}"

    docs: list[str] = []

    def doc(lang: str, alts: list[str], *utils: str, ident: str = "") -> None:
        if (languages is None or lang in languages) and (variables or not ident.endswith("-var")):
            head = f"id: {ident or lang}, language: {lang}, utils: {{{', '.join((nm, *utils))}}}"
            docs.append(f"{{{head}, rule: {{any: [{', '.join(alts)}]}}}}")

    def any_of(alts: list[str]) -> str:
        return f"{{any: [{', '.join(alts)}]}}"

    def of(kinds: tuple[str, ...]) -> str:
        return any_of([f"{{kind: {k}}}" for k in kinds])[1:-1]

    def by_name(kinds: tuple[str, ...]) -> list[str]:
        return [f"{{kind: {k}, has: {named}}}" for k in kinds]

    # A decorator or attribute that is a sibling before its definition, with only more of them and comments between.
    def before(kind: str, kinds: tuple[str, ...], comments: tuple[str, ...]) -> str:
        between = ", ".join(f"{{kind: {k}}}" for k in (kind, *comments))
        stop = f"stopBy: {{not: {{any: [{between}]}}}}"
        return f"{{kind: {kind}, precedes: {{any: [{', '.join(by_name(kinds))}], {stop}}}}}"

    alts = {lang: by_name(kinds) for lang, kinds in BY_NAME_FIELD.items()}
    # `type X = ...` and `type X[T] = ...`
    generic = "{kind: generic_type, has: {kind: identifier, matches: nm}}"
    alts["python"].append(
        f"{{kind: type_alias_statement, has: {{field: left, any: [{{matches: nm}}, {{has: {generic}}}]}}}}"
    )
    # These start before the definition they hold, at its decorators.
    alts["python"].append(f"{{kind: decorated_definition, has: {{field: definition, has: {named}}}}}")
    declared = f"{{has: {{field: declaration, has: {named}}}}}"
    exported = f"{{kind: export_statement, all: [{{has: {{kind: decorator}}}}, {declared}]}}"
    rust_comments = ("line_comment", "block_comment")
    alts["rust"].append(before("attribute_item", BY_NAME_FIELD["rust"], rust_comments))
    # A constant or static in a block is a local one.
    rust_values = ("const_item", "static_item")
    local = "{not: {inside: {kind: block, stopBy: end}}}"
    rust_variables = [f"{{all: [{alt}, {local}]}}" for alt in by_name(rust_values)]
    rust_variables.append(f"{{all: [{before('attribute_item', rust_values, rust_comments)}, {local}]}}")
    # One match can report one name. So a rule for a statement that can name several matches at each name, and $S is
    # the statement, whose lines are printed.
    for k in ("field_declaration", "constant_declaration") if variables else ():
        alts["java"].append(f"{{kind: variable_declarator, has: {named}, inside: {{kind: {k}, pattern: $S}}}}")
    # $G is the group around a constant without a value of its own.
    top = "inside: {kind: source_file}"
    go_name = "kind: identifier, matches: nm"
    spec = "kind: const_spec, pattern: $S"
    group = f"{{kind: const_declaration, pattern: $G, regex: '^const\\s*[(]', {top}}}"
    bare = "not: {has: {field: value, regex: .}}"
    if variables:
        alts["go"].append(f"{{{go_name}, inside: {{{spec}, {bare}, inside: {group}}}}}")
        alts["go"].append(f"{{{go_name}, inside: {{{spec}, inside: {{kind: const_declaration, {top}}}}}}}")
        alts["go"].append(
            f"{{{go_name}, inside: {{kind: var_spec, pattern: $S, inside: {{any: [{{kind: var_declaration, {top}}}, "
            f"{{kind: var_spec_list, inside: {{kind: var_declaration, {top}}}}}]}}}}}}"
        )
    for lang, a in alts.items():
        doc(lang, a)
    # A match is about a constant or variable when its id ends in -var or it has $S; see is_variable().
    doc("rust", rust_variables, ident="rust-var")
    # Python and bash variables have their own ids: of several assignments in a file only the first is printed.
    # The left side of an assignment, alone or in a list of targets.
    target = (
        "target: {any: [{inside: {kind: assignment, field: left, pattern: $S}}, "
        "{inside: {any: [{kind: pattern_list}, {kind: tuple_pattern}, {kind: list_pattern}], matches: target}}]}"
    )
    assigned = (
        "{kind: identifier, all: [{matches: nm}, {matches: target}, "
        "{not: {inside: {kind: function_definition, stopBy: end}}}]}"
    )
    doc("python", [assigned], target, ident="python-var")
    # Not in a function or subshell, and not set for one command only.
    inner = of(("function_definition", "command", "subshell", "command_substitution", "process_substitution"))
    own = f"{{not: {{inside: {{any: [{inner}], stopBy: end}}}}}}"
    assigned = f"{{kind: variable_assignment, all: [{{has: {named}}}, {own}]}}"
    doc("bash", [assigned], ident="bash-var")

    # What makes `const NAME = value` or a class field a function.
    fn = "{any: [{kind: arrow_function}, {kind: function_expression}]}"
    wrapped = "{any: [{matches: fn}, {kind: parenthesized_expression, has: {matches: fn}}]}"
    call = (
        f"{{kind: call_expression, all: [{{has: {{field: function, regex: '{WRAPPERS}'}}}}, "
        "{has: {field: arguments, has: {matches: fn, stopBy: end}}}]}"
    )
    cast = (
        "{any: [{kind: as_expression}, {kind: satisfies_expression}], "
        f"has: {{any: [{{matches: wrapped}}, {call}]}}}}"
    )
    for lang, field, name_field in (
        ("javascript", "field_definition", "property"),
        ("typescript", "public_field_definition", "name"),
        ("tsx", "public_field_definition", "name"),
    ):
        ts = lang != "javascript"
        values = ["{matches: wrapped}", call] + ([cast] if ts else [])
        utils = [f"fn: {fn}", f"wrapped: {wrapped}", f"value: {{any: [{', '.join(values)}]}}"]
        alts_js = [*by_name(JS_KINDS + (TS_ONLY if ts else ())), exported]
        # A variable of the file or of a namespace. What `require()` or `import()` gives is an import.
        scopes = ["{kind: program}", "{kind: export_statement, inside: {matches: scope}}"]
        if ts:
            body = of(("internal_module", "module", "ambient_declaration"))
            scopes.append("{kind: ambient_declaration, inside: {matches: scope}}")
            scopes.append(f"{{kind: statement_block, inside: {{any: [{body}]}}}}")
        utils.append(f"scope: {{any: [{', '.join(scopes)}]}}")
        imported = "{has: {field: value, regex: '^(await\\s+)?(require|import)\\s*[(]'}}"
        declaration = of(("lexical_declaration", "variable_declaration"))
        variable = (
            f"{{kind: variable_declarator, has: {named}, not: {imported}, "
            f"inside: {{any: [{declaration}], inside: {{matches: scope}}}}}}"
        )
        doc(lang, [variable], *utils, ident=f"{lang}-var")
        # A function or class set to a member, also through a chain `a.x = a.y = ...`. $F is the statement, whose
        # lines are printed: the expression statement around the chain, else the assignment.
        made = "{matches: value}, {kind: generator_function}, {kind: class}"
        utils.append(f"made: {{any: [{made}, {{kind: assignment_expression, has: {{field: right, matches: made}}}}]}}")
        around_chain = "{kind: expression_statement, pattern: $F, stopBy: {not: {kind: assignment_expression}}}"
        utils.append(f"statement: {{any: [{{inside: {around_chain}}}, {{pattern: $F}}]}}")
        assigned = "kind: assignment_expression, field: left, has: {field: right, matches: made}, matches: statement"
        member = f"{{kind: member_expression, field: property, inside: {{{assigned}}}}}"
        alts_js.append(f"{{kind: property_identifier, all: [{{matches: nm}}, {{inside: {member}}}]}}")
        # A function or class expression with a name of its own, wherever it stands, such as an argument. One that is
        # set to a member is printed with that statement, so that both names give one block.
        own = f"any: [{of(('function_expression', 'generator_function', 'class'))}], has: {named}"
        to_member = "has: {field: left, kind: member_expression}, matches: statement"
        alts_js.append(f"{{{own}, inside: {{kind: assignment_expression, field: right, {to_member}}}}}")
        alts_js.append(f"{{{own}}}")
        # Only TypeScript's grammars put a method's decorators beside it, not inside.
        alts_js.append(before("decorator", ("method_definition",), ("comment",)))
        for kind, key in (("variable_declarator", "name"), (field, name_field)):
            alts_js.append(
                f"{{kind: {kind}, all: [{{has: {{field: {key}, matches: nm}}}}, "
                "{has: {field: value, matches: value}}]}"
            )
        doc(lang, alts_js, *utils)
    # C and C++ have the name at the end of a chain of declarators. Only that chain is followed, so a parameter or a
    # call in the body with the name does not count.
    for lang in ("c", "cpp"):
        cpp = lang == "cpp"
        leaf = ["{matches: nm}"]
        if cpp:  # also `~Foo`, and the last part of `ns::Foo<T>::bar`
            leaf.append("{kind: destructor_name, has: {matches: nm}}")
            qualified = of(("qualified_identifier", "template_function", "template_type"))
            leaf.append(f"{{{qualified}, has: {{field: name, matches: chain}}}}")
        unfielded = ("parenthesized_declarator", "attributed_declarator", *(("reference_declarator",) * cpp))
        fielded = of(("function_declarator", "array_declarator", "pointer_declarator"))
        chain = [
            "{matches: name}",
            f"{{{fielded}, has: {{field: declarator, matches: chain}}}}",
            f"{{{of(unfielded)}, has: {{matches: chain}}}}",
        ]
        called = "any: [{kind: function_declarator}, {has: {kind: function_declarator, stopBy: end}}]"
        # `class EXPORT Name {` is read as a function called Name; with a base class, the name is in an ERROR node
        # and the "function" is called like the base.
        error = "{kind: ERROR, nthChild: 2}"
        macro = [
            "{has: {kind: ERROR, nthChild: 2, has: {kind: identifier, nthChild: 1, matches: nm}}}",
            f"{{not: {{has: {error}}}, has: {{field: declarator, matches: name}}}}",
        ]
        specifier = of(("class_specifier", "struct_specifier") if cpp else ("struct_specifier",))
        body = "{has: {field: body, regex: .}}"
        # `typedef struct X {...} X;` is one definition, the typedef.
        repeated = "{inside: {kind: type_definition, has: {field: declarator, pattern: $N}}}"
        defs = [
            f"{{kind: function_definition, has: {{field: declarator, matches: chain, {called}}}}}",
            f"{{kind: function_definition, all: [{{has: {{field: type, {specifier}}}}}, {any_of(macro)}]}}",
            f"{{{of(CPP_TYPES if cpp else C_TYPES)}, all: [{{has: {{field: name, matches: name}}}}, {body}, "
            f"{{not: {repeated}}}]}}",
            "{kind: type_definition, has: {field: declarator, matches: chain}}",
            f"{{{of(('preproc_def', 'preproc_function_def'))}, has: {named}}}",
        ]
        utils = [f"name: {any_of(leaf)}", f"chain: {any_of(chain)}"]
        top = ["{matches: def}"]
        if cpp:
            defs += by_name(CPP_BY_NAME)
            # A pure virtual method, as an abstract method of the other languages.
            pure = [
                "{kind: function_declarator, has: {field: declarator, matches: nm}}",
                "{kind: pointer_declarator, has: {field: declarator, matches: pure}}",
                "{kind: reference_declarator, has: {matches: pure}}",
            ]
            utils.append(f"pure: {any_of(pure)}")
            defs.append(
                "{kind: field_declaration, all: [{has: {field: default_value, regex: '^0$'}}, "
                "{has: {field: declarator, matches: pure}}]}"
            )
            # A deleted member template is read as a declaration.
            defs.append(
                "{kind: declaration, has: {kind: init_declarator, all: ["
                "{has: {field: value, kind: delete_expression}}, {has: {field: declarator, matches: pure}}]}}"
            )
            # A defaulted member is read as a declaration too; its value is an identifier `default`.
            defs.append(
                "{kind: declaration, has: {kind: init_declarator, all: ["
                "{has: {field: value, kind: identifier, regex: '^default$'}}, "
                "{has: {field: declarator, matches: pure}}]}}"
            )
            # A conversion operator (`operator bool() {`) has an operator_cast declarator, which holds no name
            # node: the whole declarator is its name, so a pattern over names finds it and a plain name does not.
            defs.append(
                "{kind: function_definition, has: {field: declarator, all: [{kind: operator_cast}, {matches: nm}]}}"
            )
            # These start before the definition they hold, at `template` or `friend`.
            outer = of(("template_declaration", "friend_declaration"))
            utils.append(f"outer: {{{outer}, has: {{any: [{{matches: def}}, {{matches: outer}}]}}}}")
            top.append("{matches: outer}")
        utils.append(f"def: {any_of(defs)}")
        # A variable of the file or of a namespace. A function declarator counts only as a pointer to a function.
        pointers = of(("array_declarator", "pointer_declarator", "init_declarator"))
        variable = [
            "{kind: identifier, matches: nm}",
            f"{{{pointers}, has: {{field: declarator, matches: variable}}}}",
            "{kind: function_declarator, has: {field: declarator, kind: parenthesized_declarator, "
            "has: {kind: pointer_declarator, matches: variable}}}",
        ]
        if cpp:
            variable.append("{kind: reference_declarator, has: {matches: variable}}")
            variable.append("{kind: qualified_identifier, has: {field: name, matches: variable}}")
        utils.append(f"variable: {any_of(variable)}")
        # What the grammar cannot read can put a whole namespace into an ERROR node; see file_level().
        scopes = (
            "translation_unit",
            "declaration_list",
            "preproc_if",
            "preproc_ifdef",
            "preproc_else",
            "preproc_elif",
            "ERROR",
        )
        scope = of((*scopes, *(("template_declaration",) * cpp)))
        within = of(("compound_statement", "field_declaration_list"))
        # `extern` without a value only declares.
        declares = (
            "{all: [{has: {kind: storage_class_specifier, regex: '^extern$'}}, {not: {has: {kind: init_declarator}}}]}"
        )
        declaration = (
            f"kind: declaration, inside: {{any: [{scope}]}}, "
            f"not: {{any: [{declares}, {{inside: {{any: [{within}], stopBy: end}}}}]}}"
        )
        # The name, the parent, then the walk up the tree. Each look upward costs the depth of the node, so only a
        # wanted name pays for one. Asked of every node first, a file of unclosed brackets takes many times as long.
        first = "{matches: variable}, {inside: {kind: declaration}}"
        if cpp and variables:  # from the `template` line on
            template = "{inside: {inside: {kind: template_declaration, pattern: $S}}}"
            top.append(f"{{all: [{first}, {{inside: {{{declaration}}}}}, {template}]}}")
        if variables:
            top.append(f"{{all: [{first}, {{inside: {{pattern: $S, {declaration}}}}}]}}")
        doc(lang, top, *utils)
    kt_name = "{any: [{kind: simple_identifier}, {kind: type_identifier}], matches: nm}"
    kotlin = [f"{{kind: {k}, has: {kt_name}}}" for k in KOTLIN_KINDS]
    # A property of the file, of an object or of a companion object, with the getter and setter on the lines below it.
    holders = "{any: [{kind: object_declaration}, {kind: companion_object}]}"
    scope = f"{{any: [{{kind: source_file}}, {{kind: class_body, inside: {holders}}}]}}"
    kt_property = (
        f"{{kind: property_declaration, has: {{kind: variable_declaration, has: {kt_name}}}, inside: {scope}}}"
    )
    accessors = of(("getter", "setter"))
    between = of(("getter", "setter", "line_comment", "multiline_comment"))
    after = f"{{any: [{accessors}], follows: {{all: [{kt_property}], stopBy: {{not: {{any: [{between}]}}}}}}}}"
    doc("kotlin", kotlin)
    doc("kotlin", [kt_property, after], ident="kotlin-var")
    return "\n---\n".join(docs)


def statement_rules(languages: set[str]) -> str:
    """The rules that find every top-level statement of `languages`: each direct child of the root node, by the kinds
    of TOP_LEVEL, and each direct member of a container kind of CONTAINERS, also when nested. The match is the
    statement itself, whose lines are printed whole. `inside` with `stopBy: neighbor` stops at the parent, so only
    direct children match. A container kind itself never matches: a hit on its own opening or closing line is in no
    member and keeps the old behaviour. Where a grammar puts an intermediate node between a container and its
    members (INTERMEDIATE), the members are looked up through it. In TypeScript and TSX an `export_statement`
    that wraps a container is skipped too: its members inside the container are the statements."""
    docs = []
    for lang in sorted(languages):
        if lang not in TOP_LEVEL:
            continue
        root, kinds = TOP_LEVEL[lang]
        containers = CONTAINERS.get(lang, ())
        alts = ", ".join(f"{{kind: {k}}}" for k in kinds)
        # Top-level statements: direct children of the root. In TypeScript and TSX an export_statement that wraps
        # a container is left out: the members inside the container are the statements, not the export around it.
        top = f"{{any: [{alts}], inside: {{kind: {root}, stopBy: neighbor}}}}"
        if lang in ("typescript", "tsx") and "export_statement" in kinds:
            wrapped = ", ".join(f"{{kind: {k}}}" for k in containers)
            top = f"{{all: [{top}, {{not: {{kind: export_statement, has: {{any: [{wrapped}]}}}}}}]}}"
        docs.append(f"{{id: {lang}-statement, language: {lang}, rule: {top}}}")
        # Members of a container: direct children of a container kind, at any nesting depth. Where the grammar
        # puts an intermediate node between the container and its members, the members are children of that node.
        if containers:
            parents = ", ".join(f"{{kind: {k}}}" for k in containers)
            if lang in INTERMEDIATE:
                middle = INTERMEDIATE[lang]
                via = f"{{all: [{{kind: {middle}}}, {{inside: {{any: [{parents}], stopBy: neighbor}}}}]}}"
                parents = f"{parents}, {via}"
            docs.append(
                f"{{id: {lang}-statement-in, language: {lang}, "
                f"rule: {{any: [{alts}], inside: {{any: [{parents}], stopBy: neighbor}}}}}}"
            )
    return "\n---\n".join(docs)


def error_rules(languages: set[str]) -> str:
    """The -error rules for `languages` alone: a node the grammar could not read (kind: ERROR), and, in the languages
    of MISSING_OK, a bracket it inserted as a zero-width token. That second form relies on ast-grep's pattern error
    recovery matching a MISSING token as an empty `}`, `)` or `]`; the tests of the warning fail when an upgrade
    changes that. The matches are split off in matches_of(), which is why the id ends in -error. Valid C and C++
    hold ERROR nodes often, from macros and the like, so their rule is emitted only where one is wanted."""
    missing = "{all: [{any: [{pattern: '}'}, {pattern: ')'}, {pattern: ']'}]}, {regex: '^$'}]}"
    docs = []
    for lang in sorted(languages):
        alts = ["{kind: ERROR}", *([missing] if lang in MISSING_OK else [])]
        docs.append(f"{{id: {lang}-error, language: {lang}, rule: {{any: [{', '.join(alts)}]}}}}")
    return "\n---\n".join(docs)


def root_rules(names: list[str]) -> str:
    """Rules for the root of each C and C++ file that holds one of `names` as a word: the files that the second search
    reads where ast-grep walks a folder. Their names come from the JSON output, which a file name cannot forge, unlike
    a status line.
    """
    # The root can be an ERROR node. Only ASCII ends a word here, so that no file is left out in which the second
    # search finds the name.
    words = "|".join(names).replace("$", r"\$")
    root = "[{kind: translation_unit}, {kind: ERROR, not: {inside: {regex: .}}}]"
    edge = "[^0-9A-Za-z_$]"
    word = f"(^|{edge})({words})($|{edge})"
    rule = f"rule: {{any: {root}, regex: '{word}'}}}}"
    return "".join(f"\n---\n{{id: {lang}-file, language: {lang}, {rule}" for lang in ("c", "cpp"))


def call_rules(names: list[str], languages: set[str] | None = None) -> str:
    """The rules that find each call whose callee's last name is one of `names`: for every language a rule for the
    call expression whose function or constructor ends in a name, in the style of rules(). `languages` limits the
    rules, as there. The match is the call expression, and $N is the callee's name node.
    """
    # Each name is checked against IDENT before it lands in the YAML; "$" is the only regex metacharacter IDENT
    # allows, so it is escaped.
    rx = "^(?:" + "|".join(names).replace("$", r"\$") + ")$"
    nm = f"nm: {{regex: '{rx}', pattern: $N}}"
    # A Java constructor's type is one node, also when qualified (`new Outer.Thing()`): its text ends in the name.
    last = f"last: {{regex: '(^|[.]){rx[1:]}', pattern: $N}}"
    docs: list[str] = []

    def doc(lang: str, alts: list[str], *utils: str) -> None:
        if languages is None or lang in languages:
            head = f"id: {lang}-call, language: {lang}, utils: {{{', '.join((nm, *utils))}}}"
            docs.append(f"{{{head}, rule: {{any: [{', '.join(alts)}]}}}}")

    plain = "{kind: identifier, matches: nm}"
    # A name at the end of a chain, by the kind of the chain and the field that holds the name.
    attribute = "{kind: attribute, has: {field: attribute, matches: nm}}"  # python: a.b.c
    member = "{kind: member_expression, has: {field: property, matches: nm}}"  # javascript and typescript
    selector = "{kind: selector_expression, has: {field: field, matches: nm}}"  # go: a.B
    field = "{kind: field_expression, has: {field: field, matches: nm}}"  # rust, C and C++: a.b, p->b
    scoped = "{kind: scoped_identifier, has: {field: name, matches: nm}}"  # rust: a::b
    # C++ nests a qualified or templated callee's last name (a::b::c, a::b<T>, a.b<T>): these utils recurse
    # through the name nodes down to the bare name, which $N captures, at any depth of ::.
    qualified = (
        "qualified: {kind: qualified_identifier, has: {field: name, any: [{matches: nm}, "
        "{matches: qualified}, {matches: template}]}}"
    )
    template = "template: {kind: template_function, has: {field: name, any: [{matches: nm}, {matches: qualified}]}}"
    method = "method: {kind: template_method, has: {field: name, matches: nm}}"  # C++: a.b<T>
    destructor = "{kind: destructor_name, has: {kind: identifier, matches: nm}}"  # C++: p->~B
    doc("python", [f"{{kind: call, has: {{field: function, any: [{plain}, {attribute}]}}}}"])
    chain = f"{plain}, {member}"
    for lang in ("javascript", "typescript", "tsx"):
        doc(
            lang,
            [
                f"{{kind: call_expression, has: {{field: function, any: [{chain}]}}}}",
                f"{{kind: new_expression, has: {{field: constructor, any: [{chain}]}}}}",
            ],
        )
    doc("go", [f"{{kind: call_expression, has: {{field: function, any: [{plain}, {selector}]}}}}"])
    # Rust wraps a turbofished callee in a generic_function (b::<T>, a::b::<T>, a.b::<T>).
    generic = f"generic: {{kind: generic_function, has: {{field: function, any: [{plain}, {field}, {scoped}]}}}}"
    doc(
        "rust",
        [
            "{kind: call_expression, has: {field: function, any: ["
            + ", ".join((plain, field, scoped, "{matches: generic}"))
            + "]}}"
        ],
        generic,
    )
    doc(
        "java",
        [
            "{kind: method_invocation, has: {field: name, matches: nm}}",
            "{kind: object_creation_expression, has: {field: type, matches: last}}",
        ],
        last,
    )
    doc("c", [f"{{kind: call_expression, has: {{field: function, any: [{plain}, {field}]}}}}"])
    # In C++ the field of a call can also be a destructor name, whose text starts with ~, or a template method.
    field_cpp = (
        "{kind: field_expression, has: {field: field, any: [{matches: nm}, {matches: method}, " + destructor + "]}}"
    )
    doc(
        "cpp",
        [
            "{kind: call_expression, has: {field: function, any: ["
            + ", ".join((plain, field_cpp, "{matches: qualified}", "{matches: template}"))
            + "]}}"
        ],
        qualified,
        template,
        method,
    )
    # Kotlin reads `a.b()` as one call_expression around a navigation_expression; the name is in its last
    # navigation_suffix, and a plain call has the name as a direct child. Without a call_suffix it is no call.
    kt_name = "{kind: simple_identifier, matches: nm}"
    kt_plain = "{all: [{has: " + kt_name + "}, {not: {has: {kind: navigation_expression}}}]}"
    kt_member = "{has: {kind: navigation_expression, has: {kind: navigation_suffix, has: " + kt_name + "}}}"
    kt_rule = "{kind: call_expression, all: [{has: {kind: call_suffix}}, {any: [" + kt_plain + ", " + kt_member + "]}]}"
    doc("kotlin", [kt_rule])
    # In bash a call is a command, and its name is the callee.
    doc("bash", ["{kind: command, has: {field: name, matches: nm}}"])
    return "\n---\n".join(docs)


def ripgrep(args: list[str], cwd: str | None = None) -> list[str] | None:
    """The files that `rg --hidden ARGS` lists, without what is in .git; None when it cannot tell."""
    command = ["rg", "--no-config", "--null", "--hidden", "-g", "!.git", *args]
    try:
        # stdin: rg reads it for a folder called "-".
        r = subprocess.run(command, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, check=False)
        # ast-grep panics on an argument that is not UTF-8, but copes with such a name in a folder it walks.
        r.stdout.decode()
    except (OSError, UnicodeDecodeError, MemoryError):
        return None
    if r.returncode not in (0, 1):
        return None
    return [os.fsdecode(file) for file in r.stdout.split(b"\0") if file]


def has_any(folder: os.PathLike, files: tuple[str, ...]) -> bool:
    return any(os.path.lexists(os.path.join(folder, file)) for file in files)


def read_if_there(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except (OSError, MemoryError):
        return ""


def global_ignore_differs(root: str) -> bool:
    """Whether git's global ignore file may mean something else to a ripgrep that runs in `root`: a pattern with a
    `/` in it is read relative to the current folder.
    """
    here = os.path.realpath(".")
    if here == root:
        return False
    home = os.path.expanduser("~")
    settings = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    files = [os.path.join(settings, "git", "ignore")]
    for config in (os.path.join(home, ".gitconfig"), os.path.join(settings, "git", "config")):
        files += map(os.path.expanduser, EXCLUDES_FILE.findall(read_if_there(config)))
    ends = os.path.basename(here), os.path.basename(root)
    for line in (line for file in files for line in read_if_there(file).splitlines()):
        pattern = line.strip().removeprefix("!").rstrip("/")
        anywhere = pattern.removeprefix("**/")
        if line.startswith("#") or "/" not in anywhere:
            continue
        # `**/dir/name` reads the same everywhere, but inside a `dir`; a `dir` with a wildcard may be any.
        folders = anywhere.split("/")[:-1]
        if anywhere == pattern or any(part in ends or GLOB_SPECIAL.search(part) for part in folders):
            return True
    return False


def repository(path: str) -> str | None:
    """The root of the git repository that holds `path`."""
    import pathlib  # noqa: PLC0415 - here: most runs need none, and loading it takes 5 ms

    real = pathlib.Path(os.path.realpath(path))
    return next((str(folder) for folder in (real, *real.parents) if os.path.exists(folder / ".git")), None)


def in_repository(search: list[str], folder: str) -> list[str] | None:
    """matching() for a folder of a git repository; None when ripgrep might not list what ast-grep reads there.

    ripgrep 14 reads some patterns of an ignore file above the folder it searches differently from git and ast-grep,
    but not those of the files in the tree. So it searches from the repository's root, only on the way to `folder` and
    in it.
    """
    import pathlib  # noqa: PLC0415 - here: most runs need none, and loading it takes 5 ms

    root = repository(folder)
    if root is None or any(has_any(path, (".ignore", ".rgignore")) for path in pathlib.Path(root).parents):
        return None
    if global_ignore_differs(root):
        return None
    parts = pathlib.Path(os.path.realpath(folder)).relative_to(root).parts
    others = []  # globs that leave out what is beside the way to the folder
    for depth, part in enumerate(parts):
        try:
            names = os.listdir(os.path.join(root, *parts[:depth]))
        except OSError:
            return None
        for name in names:
            if name != part:
                others += ["-g", "!/" + GLOB_SPECIAL.sub(r"\\\g<0>", "/".join((*parts[:depth], name)))]
    below = os.path.join(".", *parts, "")
    files = ripgrep([*search, *others, "--", "."], cwd=root)
    if files is None:
        return None
    # Printed with / on every platform, as not_stdin() spells a path; os.path.join gives "\" on Windows.
    files = [os.path.join(folder, file[len(below) :]).replace(os.sep, "/") for file in files if file.startswith(below)]
    # None at all can mean that the root's ignore files leave out the folder, which ast-grep searches all the same.
    # ast-grep does not read .rgignore files, so with one of them ripgrep could leave out more.
    if (parts and not files) or ripgrep(["--files", *others, "-g", ".rgignore", "--", "."], cwd=root) != []:
        return None
    return files


def below_ignore_files(folders: list[str]) -> bool:
    """Whether a folder above one of `folders` has an ignore file or is a repository."""
    import pathlib  # noqa: PLC0415 - here: most runs need none, and loading it takes 5 ms

    marks = (".git", ".gitignore", ".ignore", ".rgignore")
    spellings = (path for folder in folders for path in {os.path.abspath(folder), os.path.realpath(folder)})
    return any(has_any(parent, marks) for path in spellings for parent in pathlib.Path(path).parents)


def tree_files(folders: list[str]) -> set[str] | None:
    """The files that ast-grep's walk would read, and others, where with_names() chose below ignore files; else None."""
    if not below_ignore_files(folders):
        return None
    return {os.path.normpath(file) for folder in folders for file in in_repository(["--files"], folder) or []}


def with_names(names: list[str], folders: list[str]) -> list[str] | None:
    """The files under `folders` that hold one of `names` as a word, found with ripgrep; None when it cannot tell."""
    patterns = any(is_pattern(name) for name in names)
    search = ["--files-with-matches", "--text", "--case-sensitive", "--word-regexp"]
    if not patterns:
        search.append("--fixed-strings")
    search += [arg for name in names for arg in ("-e", name_rx(name) if patterns else name)]
    return matching(search, folders)


def matching(search: list[str], folders: list[str]) -> list[str] | None:
    """The files under `folders` that `rg SEARCH` lists, as ast-grep's walk would see them; None when it cannot tell."""
    if not below_ignore_files(folders):
        return ripgrep([*search, "--", *folders])
    found: list[str] = []
    for folder in folders:
        files = in_repository(search, folder)
        if files is None:
            return None
        found += files
    return found


def batches(paths: list[str], room: int) -> Iterator[list[str]]:
    batch, size = [], 0
    for path in paths:
        length = len(path) + 3  # quotes and a space
        if batch and size + length > room:
            yield batch
            batch, size = [], 0
        batch.append(path)
        size += length
    if batch:
        yield batch


def one_spelling(matches: list[dict], paths: list[str]) -> set[str]:
    """Give the matches of one real file one spelling; returns the spellings of the files named in `paths`.

    A file named in `paths` is spelled as it is there, any other as ast-grep reports it; of several such spellings
    the shortest, then the first in sort order.
    """
    named = {path for path in paths if os.path.isfile(path)}
    real = {file: os.path.realpath(file) for file in named | {m["file"] for m in matches}}
    shown: dict[str, str] = {}
    for file in sorted(real, key=lambda file: (file not in named, len(file), file)):
        shown.setdefault(real[file], not_stdin(file))
    for m in matches:
        m["file"] = shown[real[m["file"]]]
    return {shown[real[path]] for path in named}


def name_of(match: dict) -> tuple[str, int, int, str]:
    """The file, line and column of a match's name node, and the name."""
    name = match["metaVariables"]["single"]["N"]
    at = name["range"]["start"]
    return match["file"], at["line"], at["column"], name["text"]


def spans(matches: list[dict]) -> dict[tuple[str, int, int, str], tuple[int, int]]:
    """The first and last line of each definition, by name_of() it."""
    lines: dict[tuple[str, int, int, str], tuple[int, int]] = {}
    for m in matches:
        key = name_of(m)  # the matches that are about one definition hold the same name node
        end = m["range"]["end"]
        # A #define ends behind its line break, at column 0 of the next line.
        a, b = m["range"]["start"]["line"] + 1, end["line"] + (end["column"] > 0)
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
        group = m["metaVariables"]["single"].get("G")
        if group:
            where = group["range"]
            span = m["file"], m["range"]["start"]["line"] + 1, m["range"]["end"]["line"] + 1
            notes[span] = [f"in group {m['file']}:{where['start']['line'] + 1}-{where['end']['line'] + 1}"]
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
                again.setdefault(path, []).append(f"{path}:{a}")
        wanted[request] = asked - dropped
        for path, places in again.items():
            more = f" and {len(places) - LISTED} more" if len(places) > LISTED else ""
            note = f"{name} also assigned: {', '.join(places[:LISTED])}{more}"
            if note not in notes.setdefault(first[path], []):
                notes[first[path]].append(note)
    return notes


def plain_title(text: str) -> str:
    """A heading as it is compared, but for case: without #s, inline marks and link targets."""
    text = re.sub(r"\s+#+\s*$", "", text.strip().lstrip("#"))
    text = re.sub(r"\[([^\]]*)\](?:\([^)]*\)|\[[^\]]*\])", r"\1", text)
    return " ".join(re.sub(r"[`*_]", "", text).split())


def release_key(text: str) -> str | None:
    """The release `text` names, as it is compared: its version without brackets, a leading `v` and case, and
    nothing after it — a date or link is not part of it. None when `text` starts with no version or `Unreleased`.
    """
    m = RELEASE.match(text.strip().lstrip("#").strip())
    return m[1].casefold() if m else None


def md_headings(lines: list[str]) -> list[tuple[int, int, str]]:
    """The line (from 0), level and text of each heading; none in front matter or in a code fence."""
    headings: list[tuple[int, int, str]] = []
    start = 0
    if lines and lines[0].rstrip() == "---":
        start = next((n + 1 for n in range(1, len(lines)) if lines[n].rstrip() in ("---", "...")), 0)
    fence = ""
    text_line = -1  # the line that an underline would make a heading: a paragraph's first and only one
    after_break = True  # the line before is blank, a heading or the end of a fence
    for n in range(start, len(lines)):
        line = lines[n].rstrip()
        mark = FENCE.match(line)
        if fence:
            if mark and mark[1].startswith(fence) and not line[mark.end() :].strip():
                fence = ""
                after_break = True
            continue
        # Backticks after the first ones make it inline code.
        if mark and not (mark[1][0] == "`" and "`" in line[mark.end() :]):
            fence, text_line = mark[1], -1
            continue
        atx = ATX.match(line)
        underline = SETEXT.match(line) if text_line >= 0 else None
        if atx:
            headings.append((n, len(atx[1]), line[atx.end() :]))
        elif underline:
            headings.append((text_line, 1 if underline[1][0] == "=" else 2, lines[text_line]))
        text_line = n if after_break and line and not (atx or underline or BLOCK_START.match(line)) else -1
        after_break = bool(atx or underline) or not line
    return headings


def md_lines(path: str) -> list[str]:
    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            return f.read().removeprefix("\ufeff").split("\n")
    except MemoryError:
        raise OSError(errno.ENOMEM, os.strerror(errno.ENOMEM)) from None  # as read_lines() does


def md_section(
    path: str, lines: list[str], headings: list[tuple[int, int, str]], i: int, *, whole: bool = False
) -> tuple[tuple[str, int, int], list[str]]:
    """Heading `i`'s text up to the next heading as (path, first line, last line), and its subheadings.
    With `whole`, a release's whole section: up to the next heading of its own level or higher, so that its
    subsections are printed inside it and none is listed below it.
    """
    first, level, _ = headings[i]
    if whole:
        last = next((n for n, depth, _ in headings[i + 1 :] if depth <= level), len(lines))
    else:
        last = headings[i + 1][0] if i + 1 < len(headings) else len(lines)
    while last > first + 1 and not lines[last - 1].strip():
        last -= 1
    below = []
    if not whole:
        for n, depth, _ in headings[i + 1 :]:
            if depth <= level:
                break
            below.append(f"{path}:{n + 1} {lines[n].strip()}")
    return (path, first + 1, last), below


def sections_by_heading(
    path: str, heading: str, lines: list[str] | None = None, other_case: list[tuple] | None = None
) -> dict[tuple[str, int, int], list[str]]:
    """The sections of a Markdown file under `heading`, each with its subheadings.

    Case is ignored; with a list `other_case` it is not, and a heading that differs only in case goes there, as
    (title, path, line). A `heading` that is a release by its version is compared by the version alone, without
    case or the same-case rule, and each match gets its whole section, subsections inside it.
    """
    if lines is None:
        try:
            lines = md_lines(path)
        except OSError:
            return {}  # a hint says less when the file cannot be read
    headings, wanted = md_headings(lines), plain_title(heading)
    key = release_key(wanted)
    hits = []
    for i, (n, _, text) in enumerate(headings):
        title = plain_title(text)
        if key is not None:
            if release_key(title) == key:
                hits.append(i)
            continue
        if title.casefold() != wanted.casefold():
            continue
        if other_case is None or title == wanted:
            hits.append(i)
        else:
            other_case.append((title, path, n + 1))
    return dict(md_section(path, lines, headings, i, whole=key is not None) for i in hits)


def section_at(path: str, line: int) -> tuple[tuple[str, int, int], list[str]] | None:
    """The section of a Markdown file that line `line` is in, with its subheadings; None above the first heading."""
    lines = md_lines(path)
    headings = md_headings(lines)
    above = [i for i, (n, _, _) in enumerate(headings) if n < line]
    return md_section(path, lines, headings, above[-1]) if above and line <= len(lines) else None


def markdown_files(folders: list[str], queries: list[str]) -> list[str]:
    """The Markdown files under `folders` that may have a heading in `queries`.

    Only those that hold a word of one and are not gitignored.
    """
    command = ["rg", "--no-config", "--files-with-matches", "--null", "--hidden", "-g", "!.git"]
    command += ["--type-add", "doc:*.{[mM][dD],[mM][aA][rR][kK][dD][oO][wW][nN]}", "--type", "doc"]
    command += ["--ignore-case", "--fixed-strings"]
    for query in queries:  # the longest word of each: marks and links stand between words
        # A release is searched by its version's digits, not by a `v` or brackets the heading may not have.
        word = release_key(plain_title(query)) or query
        command += ["-e", max(re.findall(r"[^\W_]+", word), key=len, default="")]
    command += ["--", *folders]
    try:
        r = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    except (OSError, MemoryError):
        return []  # no Markdown files found: the heading lookup says not found
    files = [os.fsdecode(file) for file in r.stdout.split(b"\0") if file]  # also after an error elsewhere
    return sorted(not_stdin(os.path.normpath(file)) for file in files)


def markdown_sections(
    names: list[str], files: list[str], others: list[str], walked: list[str], cased: set[str]
) -> tuple[dict[str, dict[tuple[str, int, int], list[str]]], dict[str, list[tuple]], bool]:
    """The sections under a heading of `names` in the Markdown `files`, and under one of `walked` in `others`.

    In `others`, a heading of `cased` counts only in the same case; the second value has those that differ in case.
    True when a file of `files` could not be read.
    """
    wanted = dict.fromkeys(files, names)
    if walked:
        seen = {os.path.realpath(file) for file in files}
        for file in others:
            real = os.path.realpath(file)
            if real not in seen and os.path.isfile(file):
                seen.add(real)
                wanted[file] = walked
    found: dict[str, dict[tuple[str, int, int], list[str]]] = {}
    other_case: dict[str, list[tuple]] = {}
    failed = False
    for file, queries in wanted.items():
        try:
            lines = md_lines(file)
        except OSError as e:
            print(f"readdef: not searched: {file} ({e.strerror})")
            failed |= file in files
            continue
        for name in queries:
            near = other_case.setdefault(name, []) if name in cased and file not in files else None
            for span, below in sections_by_heading(file, name, lines, near).items():
                found.setdefault(name, {})[span] = below
    return found, other_case, failed


def total_lines(spans: list[tuple[str, int, int]]) -> int:
    """The lines of `spans` together, a line that two of them hold once."""
    return len({(path, n) for path, first, last in spans for n in range(first, last + 1)})


def too_long(spans: list[tuple[str, int, int]]) -> bool:
    """One definition is printed whole, however long."""
    return len(spans) > 1 and total_lines(spans) > LINES


def outermost(spans: set[tuple[str, int, int]]) -> list[tuple[str, int, int]]:
    """`spans` in order, without those wholly inside another: a constructor in its class is no second definition."""
    kept: list[tuple[str, int, int]] = []
    ends: dict[str, int] = {}  # path -> the last line that is held
    for path, first, last in sorted(spans, key=lambda span: (span[0], span[1], -span[2])):
        if last > ends.get(path, 0):
            kept.append((path, first, last))
            ends[path] = last
    return kept


def fitting(spans: list, taken: list) -> set:
    """`taken`, and each of `spans`, in their order, that fits in LINES with it and those before."""
    whole = list(taken)
    for span in spans:
        if total_lines([*whole, span]) <= LINES:
            whole.append(span)
    return set(whole)


def choose(
    requests: list[str],
    wanted: dict[str, set[tuple[str, int, int]]],
    variables: set[tuple[str, str, int, int]],
    named: set[str],
) -> dict[tuple[str, int, int], bool]:
    """The blocks to print, each with whether its source is printed; says which definitions are only listed."""
    blocks: dict[tuple[str, int, int], bool] = {}
    for request in requests:
        name = SEPARATOR.split(request)[-1]
        spans = outermost(wanted.get(request, set()))
        source = set(spans)
        walked = [span for span in spans if span[0] not in named]  # found by a folder search
        held = [span for span in walked if (name, *span) in variables]
        others = [span for span in walked if (name, *span) not in variables]
        listed = []
        if too_long(walked):
            taken = [] if too_long(others) else others  # one definition is printed however long
            # Variables come second: they never push a function, method, class, type or macro off the page.
            rest = sorted(set(walked) - set(taken), key=lambda s: ((name, *s) in variables, s[2] - s[1], s))
            whole = fitting(rest, taken)
            listed = [span for span in others + held if span not in whole]
            # A name asked for is wanted: a next call for the only one left out costs more than printing it.
            if len(listed) == 1 and total_lines(walked) <= 2 * LINES:
                listed = []
        if listed:
            source -= set(listed)
            for span in listed[:LISTED]:
                blocks.setdefault(span, False)
            alike, what = (held, "variables") if set(listed) <= set(held) else (walked, "definitions")
            of = f" of {len(alike)}" if len(listed) < len(alike) else ""
            first = f" (first {LISTED} listed)" if len(listed) > LISTED else ""
            why = f"{len(listed)}{of} {what}, {total_lines(listed)} lines, source not printed{first}"
            print(f"readdef: {request}: {why}; name a file to see it")
        blocks.update(dict.fromkeys(source, True))
    return blocks


def several(paths: list[str]) -> str:
    """One line's worth of name for `paths`, which are not empty."""
    return paths[0] if len(paths) == 1 else f"{len(paths)} files, such as {paths[0]}"


def status_lines(stderr: str, paths: list[str]) -> list[tuple[str, str, str]]:
    """The file, why it was skipped and its language of each status line in `stderr`, from which OS_ERROR is gone."""
    # A file with a line break in its name does not fit the pattern for any name: the name of each one in `paths` is
    # looked for, as given but for a leading "./".
    broken = {re.sub(r"^(\./+)+", "", path) for path in paths if "\n" in path}
    names = [".*", *map(re.escape, broken)]
    return [found for name in names for found in re.findall(STATUS % name, stderr, re.M)]


def report_unsearched(
    stderr: str,
    paths: list[str],
    found: set[str],
    unwalked: list[str],
    crashed: list[list[str]],
    *,
    what: str = "not searched",
) -> set[str]:
    """Say what ast-grep did not search, each line with `what`; the paths named in `paths` that are in it.

    `crashed` are the groups of targets that ast-grep cannot search. A folder that could be listed but not walked
    counts only when it is in one of them.
    """
    # Take the errors out first, which also makes a status line that one of them cut whole again.
    errors = OS_ERROR.findall(stderr)
    stderr = OS_ERROR.sub("", stderr)
    errors += re.findall(r"^ERROR: (.*)", stderr, re.M)
    # normpath: ast-grep drops a leading "./" from the paths it reports.
    named = {os.path.normpath(path): path for path in paths if os.path.isfile(path)}
    # One line per file and language; with no rule for the language, or no line at all, nothing was searched.
    states = [(os.path.normpath(path), why) for path, why, _ in status_lines(stderr, paths)]
    skipped = {path: why for path, why in states if why not in ("", "emptyFile")}
    # ast-grep reads any file given by name, also a ripgrep candidate of a type that a folder walk passes over.
    for path in {os.path.normpath(path) for path in unwalked} - named.keys():
        skipped.pop(path, None)
    for path in named.keys() - {path for path, _ in states} - {os.path.normpath(path) for path in found}:
        skipped[path] = "file type not covered"
    folders, groups = [], []
    for group in crashed:
        rest = []
        for path in group:
            if os.path.isdir(path):  # ast-grep walks it itself, so it cannot be split
                folders.append(path)
            elif os.path.normpath(path) in named:
                skipped[os.path.normpath(path)] = CRASHED
            else:
                rest.append(path)
        if rest:
            groups.append(rest)
    for path in folders:
        print(f"readdef: {what}: {path} ({CRASHED}; name a file or a smaller folder)")
    for group in sorted(groups):
        print(f"readdef: {what}: {several([not_stdin(path) for path in group])} ({CRASHED})")
    for path, why in sorted(skipped.items()):
        print(f"readdef: {what}: {named.get(path, not_stdin(path))} ({why})")
    for error in errors:
        print(f"readdef: {what}: {error}")
    closed = {path for path in paths if os.path.isdir(path) and not os.access(path, os.R_OK)}
    return {named[path] for path in named.keys() & skipped.keys()} | set(folders) | closed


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


def masked(text: str, literal: re.Pattern[str]) -> tuple[list[str], list[str]]:
    """The lines of `text` with comments as spaces, and those lines with literals as zeros: nothing in one counts."""
    copy = literal.sub(lambda m: blank(m[0]) if m["comment"] else m[0], text)
    return copy.split("\n"), literal.sub(lambda m: blank(m[0], "0"), copy).split("\n")


def literal_of(path: str) -> re.Pattern[str]:
    """What matches the comments and literals of the file `path`: only C++ has raw strings."""
    return C_LITERAL if path.endswith(".c") else CPP_LITERAL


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


def blank(text: str, fill: str = " ") -> str:
    """`fill` for every character of `text` but its line breaks."""
    return NOT_NEWLINE.sub(fill, text) if "\n" in text else fill * len(text)


def blank_spans(text: str, spans: list[tuple[int, int]]) -> str:
    """`text` with spaces in `spans`; line breaks stay."""
    parts, at = [], 0
    for start, end in spans:
        parts += [text[at:start], blank(text[start:end])]
        at = end
    return "".join(parts) + text[at:]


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


def libc():
    """The C library, for Linux's prctl(); None without ctypes, and ast-grep then outlives a readdef that is killed."""
    try:
        import ctypes  # noqa: PLC0415 - not every Python is built with it

        return ctypes.CDLL(None)
    except ImportError:
        return None


def confine(library, parent: int) -> None:
    """In the child, before it becomes ast-grep: have Linux limit its memory, and kill it when `parent` ends.

    A deeply nested file can keep ast-grep busy for long, with gigabytes of memory. A lower limit that is already
    set stays.
    """
    if library:
        library.prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG, which SIGKILL on the parent sets off too
    if os.getppid() != parent:  # it ended before the line above
        os._exit(1)
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    limit = MEMORY if soft == resource.RLIM_INFINITY else min(MEMORY, soft)  # soft is never above hard
    resource.setrlimit(resource.RLIMIT_AS, (limit, hard))


def crashed(code: int) -> bool:
    """Whether ast-grep died: by a signal, a panic (101) or a Windows fault. Its own errors have small codes."""
    return not 0 <= code <= 100


class ScanError(Exception):
    """ast-grep failed; the arguments are a reason without any path, and all there is to say."""


def file_level(match: dict) -> bool:
    """False for a C or C++ variable that does not begin in the first column.

    Where the grammar loses a brace, a local of a function or a class member looks like a variable of the file.
    """
    # shortcut: this also drops the variables of an indented namespace or #if block; use the braces if that is missed.
    variable = match.get("ruleId") in ("c", "cpp") and "S" in match["metaVariables"]["single"]
    return not (variable and match["range"]["start"]["column"])


def run(command: list[str], cwd: str | None) -> subprocess.CompletedProcess[str]:
    """One run of ast-grep."""
    # A file the C grammar cannot read can nest its tree so deep that matching overflows the 2 MiB of a thread.
    # glibc reserves 64 MiB of address space for each new malloc arena, up to 8 for each core: with 12 threads, the
    # most ast-grep starts by itself, a normal search then passes MEMORY. What the user has set for either wins.
    env = {"RUST_MIN_STACK": str(16 * 1024 * 1024), "MALLOC_ARENA_MAX": "4", **os.environ}
    try:
        return subprocess.run(
            command,
            cwd=cwd,
            env=env,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            preexec_fn=functools.partial(confine, libc(), os.getpid()) if sys.platform == "linux" else None,
        )
    except OSError as e:
        why = f"cannot run ast-grep (is it installed and on PATH?): {e.strerror}"
        # The rules are one argument and grow with the names; Linux takes at most 128 KiB in one.
        if e.errno == errno.E2BIG:
            why = "too many names for one search; give fewer"
        raise ScanError(why, f"readdef: {why}\n") from e
    except MemoryError:
        why = "ran out of memory reading ast-grep's answer"
        raise ScanError(why, f"readdef: {why}\n") from None


def matches_of(stdout: str) -> tuple[list[dict], list[dict]]:
    """The matches in ast-grep's JSON; each has the lines to print as its range. The second value holds the matches
    of the -error rules of rules(): the nodes of a file that the grammar could not parse, kept apart so that no
    definition is seen in them."""
    matches = json.loads(stdout)
    errors = [m for m in matches if m.get("ruleId", "").endswith("-error")]
    matches = [m for m in matches if not m.get("ruleId", "").endswith("-error")]
    for m in matches:
        if "metaVariables" in m:  # a match of root_rules() has none
            single = m["metaVariables"]["single"]
            # The statement around the name: S of a variable, see is_variable(), F of a function.
            m["range"] = single.get("S", single.get("F", m))["range"]
    return list(filter(file_level, matches)), errors


def scan(
    command: list[str], targets: list[str], room: int, cwd: str | None = None
) -> tuple[list[dict], str, list[list[str]], list[dict]]:
    """ast-grep's matches and status lines for `targets`, in as few runs as `room` allows, what it crashes on, and
    the matches of the -error rules.

    The targets of a run that crashes are searched again in two halves, until what makes it crash is alone. The last
    value but one has what still crashes, each target in a group of its own, or larger groups after CRASHES runs.
    """
    matches, stderr, errors = [], "", []
    todo = list(batches(targets, room))[::-1]
    lost: list[list[str]] = []
    crashes = 0
    while todo:
        batch = todo.pop()
        r = run(command + batch, cwd)
        # When it also crashes on an empty file, it is ast-grep that does not work, whatever the targets are.
        if crashed(r.returncode) and (crashes or not crashed(run([*command, empty_file()], cwd).returncode)):
            crashes += 1
            if len(batch) > 1 and crashes <= CRASHES:
                half = len(batch) // 2
                todo += [batch[half:], batch[:half]]
            else:
                lost.append(batch)
            continue
        if r.returncode not in (0, 1) or not r.stdout.strip():
            problem = "".join(line for line in r.stderr.splitlines(keepends=True) if not line.startswith("sg: "))
            why = f"ast-grep exited {r.returncode}"
            raise ScanError(why, problem or f"readdef: {why}\n")
        found, bad = matches_of(r.stdout)
        matches += found
        errors += bad
        stderr += r.stderr
    return matches, stderr, lost, errors


def may_read(targets: list[str]) -> Callable[[str], str | None]:
    """A function that gives the real path of a file that may be read, and None for any other: only a regular file
    that is a target or under one. A device or pipe may have no end.
    """
    given = {os.path.realpath(target) for target in targets}
    below = tuple(os.path.join(os.path.realpath(target), "") for target in targets if os.path.isdir(target))

    def real_path(path: str) -> str | None:
        real = os.path.realpath(path)
        return real if os.path.isfile(real) and (real in given or real.startswith(below)) else None

    return real_path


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


# The real path of a file -> the first and last line of each node there that the grammar could not parse,
# sorted; filled by record_syntax() from the -error matches of error_spans()'s run or of a search the -error rules
# rode along in, read by print_blocks() and lookup().
SYNTAX: dict[str, list[tuple[int, int]]] = {}
# The real paths of the files whose error nodes have been collected, so that error_spans() does not run them again.
CHECKED: set[str] = set()
# The real path of a Python file -> its bytes and whether this Python compiles them; filled by
# real_syntax_error() on first use, so that a file with several ERROR nodes is read and compiled once.
COMPILES: dict[str, tuple[bytes | None, bool]] = {}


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
    if path not in COMPILES:
        try:
            with open(path, "rb") as f:
                data: bytes | None = f.read()
        except Exception:  # unreadable, or too large to read: cannot tell, so the warning stays
            data = None
        COMPILES[path] = data, data is not None and compiles(data, path)
    data, ok = COMPILES[path]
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
    """Put the lines of the -error matches into SYNTAX, by real path; only a file that may_read() allows counts, so
    a cleaned piece of a C or C++ file or a copy of a script never lands under its own name. Every file may_read()
    allows is marked in CHECKED, also one without error matches."""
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
        SYNTAX[real] = sorted({*SYNTAX.get(real, []), *spans})
    for target in targets:
        if real := real_path(target):
            CHECKED.add(real)


def error_spans(files: list[str]) -> None:
    """Record into SYNTAX the nodes that the grammar could not parse in `files`, by one ast-grep run with only their
    -error rules: the files whose blocks are printed, or that hold a name that is not found. Done here and not in
    the searches, whose rules would cost every node of every file searched. What fails here is not said: a warning
    must not change the rest of the output or the exit code."""
    import tempfile  # noqa: PLC0415 - here: only a printed block or a name not found needs it

    files = [file for file in files if has_definitions(file) and os.path.realpath(file) not in CHECKED]
    if not files:
        return
    program = shutil.which("ast-grep") if os.name == "posix" else None
    program = os.path.abspath(program) if program else "ast-grep"
    rule_text = error_rules(present_languages(files))
    command = [program, "scan", "--inline-rules", rule_text, "--json=compact"]
    command += ["--no-ignore", "hidden"]
    scripts = {path: suffix for path in files if (suffix := script_suffix(path))}
    plain = [path for path in files if path not in scripts]

    def run_in(folder: str | None) -> None:
        config = empty_file()
        if folder is not None:
            config = os.path.join(folder, "sgconfig.yml")
            with open(config, "w") as f:
                f.write(CONFIG)  # as the searches read it: a .h file as C++
        room = WINDOWS_LINE - len(rule_text) - len(config) if os.name == "nt" else BATCH
        try:
            _, _, _, errors = scan([*command, "--config", config, "--"], plain, room)
            if scripts and folder is not None:
                _, _, _, bad = scan_scripts([*command, "--config", config], folder, room, scripts)
                errors += bad
            record_syntax(errors, files)
        except (OSError, ScanError, ValueError):
            return

    if not scripts and not any(os.path.splitext(path)[1][1:].lower() in C_SUFFIXES for path in plain):
        run_in(None)
        return
    try:  # a folder for the config and the copies of scripts, kept safe against a signal as in_temporary_folder()
        folder = os.path.join(tempfile.gettempdir(), f"readdef-{os.urandom(8).hex()}")
        try:
            os.mkdir(folder, 0o700)
            run_in(folder)
        finally:
            try:
                shutil.rmtree(folder, ignore_errors=True)
            finally:  # again: a first signal may have cut that short, and no further one can
                shutil.rmtree(folder, ignore_errors=True)
    except OSError:
        run_in(None)  # without a folder: no scripts, and a .h file read as C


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
    failures = [shown[path] + why for path, why in unread if path in shown]
    if folder is None:
        what = f".h files are read as C, and a {noun} in C or C++ may be missing or cut short"
        return matches, [f"readdef: no writable temporary folder: {what}"] if failures else []
    if found is None:
        found = []
        try:
            found, _, lost, _ = scan(command, list(written), room, cwd=folder)
            for group in lost:
                failures.append(f"{several(list(dict.fromkeys(written[name][0] for name in group)))}: {CRASHED}")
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


def scan_scripts(
    command: list[str], folder: str | None, room: int, scripts: dict[str, str]
) -> tuple[list[dict], str, list[list[str]], list[dict]]:
    """scan() for files that ast-grep cannot tell the language of: copies in `folder` that have the suffix.

    `scripts` is path -> suffix. Matches, status lines, what crashed ast-grep and the -error matches have the paths
    of the files.
    """
    copies: dict[str, str] = {}
    unread = ""
    for n, (path, suffix) in enumerate(scripts.items()):
        why = "noTemporaryFolder"
        if folder is not None:
            try:
                with open(path, "rb") as f:
                    data = f.read()
            except (OSError, MemoryError):
                why = "unreadable"
            else:
                copy = f"script{n}.{suffix}"
                with open(os.path.join(folder, copy), "wb") as f:
                    f.write(data)
                copies[copy] = os.path.normpath(path)  # as ast-grep spells a path
                continue
        unread += f"sg: entity|file|{path}: skipped={why}\n"
    matches, stderr, lost, errors = scan(command, list(copies), room, cwd=folder)
    for m in matches + errors:
        m["file"] = copies[m["file"]]
    for copy, path in copies.items():
        stderr = stderr.replace(f"|file|{copy}:", f"|file|{path}:")
    return matches, stderr + unread, [[copies[copy] for copy in group] for group in lost], errors


def together(
    command: list[str], files: list[str], folder: str, names: list[str], room: int
) -> tuple[list[dict], str, list, list[dict], list[dict]] | None:
    """One ast-grep run on `files` and on the pieces `names` in `folder`.

    Returns what scan() returns for `files`, then the matches in the pieces. None when the run does not go through,
    for example when it crashes: then the two are searched apart.
    """
    pieces = {os.path.join(folder, name): name for name in names}
    paths = files + list(pieces)
    if len(list(batches(paths, room))) != 1:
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
    the first search are recorded into SYNTAX.
    """
    # A configuration of our own, so that an sgconfig.yml of the searched project is not read; without a folder to
    # write one in, an empty one.
    config = empty_file()
    if folder is not None:
        config = os.path.join(folder, "sgconfig.yml")
        with open(config, "w") as f:
            f.write(CONFIG)
    before = [*command, "--config", config]
    command = [*before, "--"]
    room = WINDOWS_LINE - len(rule_text) - len(config) if os.name == "nt" else BATCH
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
    # An absolute path: the second search runs in another folder, where a relative PATH entry would not lead to it.
    # Not on Windows, which resolves one from this process's folder, and where which() may give a .cmd script.
    program = shutil.which("ast-grep") if os.name == "posix" else None
    program = os.path.abspath(program) if program else "ast-grep"
    if any(os.path.isdir(path) for path in targets):
        rule_text += root_rules(names)
    size = searched_bytes(targets)
    ride = size is not None and size <= RIDE_BYTES
    if ride and (errors := error_rules(present_languages(targets))):
        rule_text += "\n---\n" + errors  # small search: the -error rules cost less than a second run
    else:
        ride = False
    command = [program, "scan", "--inline-rules", rule_text, "--json=compact"]
    # entity: one stderr line for each file, with why it was skipped.
    command += ["--no-ignore", "hidden", "--inspect=entity"]
    try:
        matches, stderr, lost, cleaned, warnings = in_temporary_folder(
            command, targets, rule_text, names, noun, errors=ride
        )
    except ScanError as e:
        sys.stdout.write(e.args[1])
        return None
    except ValueError:
        # ast-grep printed no JSON, as search_cleaned() says of its own second search.
        sys.stdout.write("readdef: ast-grep's output cannot be read\n")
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

    `errors` says the -error rules rode along in `command`: their matches are recorded into SYNTAX.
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


def stop(number: int, frame: object) -> None:
    """End with an exception, so that the temporary folder is removed; a further signal does not cut that short."""
    if hasattr(signal, "pthread_sigmask"):  # at once: signals in quick succession nest this function
        signal.pthread_sigmask(signal.SIG_BLOCK, STOPPED)
    for other in STOPPED:
        signal.signal(other, signal.SIG_IGN)
    sys.exit(128 + number)


class BadUse(Exception):
    """Arguments that cannot be followed; the argument is the message to print. It clears the tips: no tip follows a
    bad-use line, which itself says what to do, so that only one command is offered."""

    def __init__(self, line: str) -> None:
        TIPS.clear()  # TIPS is defined below; at call time it exists
        super().__init__(line)


# A better command for this call, as (priority, command); a lower priority number wins. answer() prints at most one.
# The priorities: 1 a misspelled name (the full command with the suggestion), 2 a name that is also a file, 3 a file
# printed whole while other places were given (the -e command for that text), 4 -e with a bare defined name, 5 a range
# cutting a definition, 6 a large code file printed whole, 7 a quiet spelling used (FILE A B, an alias), 8 a range
# equal to one definition.
TIPS: list[tuple[int, str]] = []


def tip(priority: int, command: str) -> None:
    """Note a better command for this call; answer() prints at most one tip, the one with the lowest priority."""
    TIPS.append((priority, command))


# The options that switch the whole call, kept in the trial command of unknown_option().
MODES = frozenset({"-e", "--outline", "--callers", "--call-lines", "--near"})

# The valid forms, named in one line when an unknown option leaves nothing to suggest a command from.
FORMS = "readdef NAME... [PATH...], -e PATTERN [PATH...], --outline FILE..., --callers NAME... [PATH...]"


def real_argument(a: str) -> bool:
    """Whether `a` can be part of a command that does what was meant: a kept option, a name or list of names, an
    existing path, a FILE:LINE, a heading, or a release by its version."""
    if a in MODES or os.path.lexists(a) or LOCATION.fullmatch(a):
        return True
    if a[:1] == "#" and plain_title(a):
        return True
    if release_key(plain_title(a)):
        return True
    names = [part for part in re.split(r"[,\s]+", a) if part]
    return bool(names) and all(valid_name(name) for name in names)


def unknown_option(arg: str, argv: list[str]) -> str:
    """The one line for an option readdef does not know: with the command without the unknown options when every
    argument left is a real name or path, so that the suggestion does what was meant; when that cannot be known —
    an option with a value, or a leftover that is no name or path — the valid forms in one short line instead."""
    rest = [a for a in argv if not a.startswith("-") or a in MODES]
    if not rest:
        return f"readdef: unknown option: {arg}"
    if all(real_argument(a) for a in rest):
        return f"readdef: unknown option: {arg}; try: readdef {' '.join(quoted(a) for a in rest)}"
    return f"readdef: unknown option: {arg}; forms: {FORMS}"


def spots_of(numbers: str) -> Iterator[tuple[int, int | None]]:
    """The line and last line of each LINE, A-B, A- or -N in `numbers`, what follows FILE: in LOCATION. None is a
    single line (FILE:LINE), -1 a range to the end of the file (FILE:A-, or FILE:-N with a negative line, the last
    -line lines), any other number the last line of FILE:A-B.
    """
    for spot in SPOT.finditer(numbers):
        if any(len(number) > 18 for number in spot.groups("")):  # int() refuses thousands of digits
            raise BadUse("readdef: a line number has more than 18 digits")
        first, last = spot[1], spot[2]
        line = int(first)
        if last is None:
            if first.startswith("-"):
                if not line:
                    raise BadUse(USAGE)
                yield line, -1  # the last -line lines
            else:
                yield line, None
        elif not last:
            if line < 1:
                raise BadUse(USAGE)
            yield line, -1  # from line to the end
        else:
            end = int(last)
            if not 1 <= line <= end:
                raise BadUse(USAGE)
            yield line, end


PATTERN = lazy(r"[A-Za-z_$*?][A-Za-z0-9_$*?]*")


def is_pattern(name: str) -> bool:
    """Whether `name` is a pattern for definition names: `*` and `?` among name characters, not alone."""
    return (
        bool(PATTERN.fullmatch(name)) and any(c in name for c in "*?") and any(c.isalnum() or c in "_$" for c in name)
    )


def name_rx(name: str) -> str:
    """The regex source that matches `name`: a plain name with `$` escaped, a pattern with `*` and `?` translated."""
    if not is_pattern(name):
        return name.replace("$", r"\$")
    return "".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in name)


def valid_name(name: str) -> bool:
    """Whether `name` is a name or a `Class.method`, its last part possibly a pattern with `*` and `?`."""
    *outer, last = SEPARATOR.split(name)
    return all(IDENT.fullmatch(part) for part in outer) and bool(IDENT.fullmatch(last) or is_pattern(last))


def file_ranges(argv: list[str]) -> list[str]:
    """`FILE A B` as `FILE:A-B`: two line numbers after an existing file are its range, unless files so named exist."""
    out: list[str] = []
    i = 0
    changed = False
    while i < len(argv):
        if (
            i + 2 < len(argv)
            and os.path.isfile(argv[i])
            and all(re.fullmatch(r"\d+", argv[i + k]) and not os.path.lexists(argv[i + k]) for k in (1, 2))
        ):
            out.append(f"{argv[i]}:{argv[i + 1]}-{argv[i + 2]}")
            changed = True
            i += 3
        else:
            out.append(argv[i])
            i += 1
    if changed:
        tip(7, "readdef " + " ".join(quoted(a) for a in out))
    return out


def arguments(
    argv: list[str],
) -> tuple[list[str], list[str], list[str], list[tuple[str, int, int | None]], dict[str, str], dict[str, str]]:
    """The names asked for, the headings, the paths, the file, line and last line of each FILE:LINE (None but for a
    range, 0 for the whole file, -1 for one that runs to the end or starts from it), for each name that is also an
    existing file readdef does not parse, that file, and for each name that is also an existing folder, that folder —
    the folder named first with a name after it stays a path, a bare one prints its files when the name is not
    found. Without a name or heading, a PATH that is a file is among the locations, as lines 1 to 0 (its last), and
    not among the paths. A path may not exist: see missing_path(). Globs are expanded before this reads them.
    """
    requests: list[str] = []
    headings: list[str] = []
    paths: list[str] = []
    locations: list[tuple[str, int, int | None]] = []
    files: dict[str, str] = {}
    folders: dict[str, str] = {}
    if argv[:1] in (["-h"], ["--help"]):
        raise BadUse(USAGE)
    argv = file_ranges(argv)
    argv = expand_glob_args(argv)
    # When the arguments are all existing files readdef does not parse, all of them are printed whole, however they
    # are spelled and whether they are separated by spaces or commas. One argument alone keeps the rule below: it is
    # looked up as a name first, and a definition that is found wins.
    parts = [part for arg in argv for part in re.split(r"[,\s]+", arg) if part]
    if len(parts) > 1 and all(
        os.path.isfile(part) and not language_of(part) and not part.startswith(("-", "#")) for part in parts
    ):
        return [], [], [], [(not_stdin(part), 1, 0) for part in dict.fromkeys(parts)], {}, {}
    # A folder named first, with a name after it, is a path and is looked up as a name too: a real definition wins,
    # and when none is found it stays the path, so `src parse` looks up parse under src.
    folder_first = (
        len(argv) > 1
        and os.path.isdir(argv[0])
        and not (
            argv[0] in (".", "..")
            or "/" in argv[0]
            or os.sep in argv[0]
            or os.path.splitext(argv[0])[1][1:] in PATH_SUFFIXES
        )
        and any(
            (valid_name(a) or release_key(plain_title(a)))
            and not os.path.lexists(a)
            and not a.startswith("-")
            and not LOCATION.fullmatch(a)
            and not (a in (".", "..") or "/" in a or os.sep in a or os.path.splitext(a)[1][1:] in PATH_SUFFIXES)
            for a in argv[1:]
        )
    )
    markdown = any(arg.lower().endswith(MARKDOWN) and os.path.isfile(arg) for arg in argv)
    for i, arg in enumerate(argv):
        pathlike = looks_like_path(arg) or (i == 0 and folder_first)
        if os.path.exists(arg) and (i or pathlike):
            paths.append(not_stdin(arg))
            if os.path.isfile(arg):
                locations.append((paths[-1], 1, 0))  # here, to keep its place among the FILE:LINE
            elif i == 0 and folder_first and valid_name(arg):
                # Looked up as a name as well: a definition that is found wins, and when none is, the folder stays
                # the path it is and lookup() prints no not-found line for the name.
                requests.append(arg)
                folders[arg] = not_stdin(arg)
        elif arg.startswith("#") and plain_title(arg):
            headings.append(arg)
        # With a newline before the last character of its file, an argument is a location only of a file that is there.
        elif (m := LOCATION.fullmatch(arg)) and ("\n" not in m[1][:-1] or os.path.isfile(m[1])):
            locations += [(not_stdin(m[1]), *spot) for spot in spots_of(m[2])]
        else:
            names = [part for part in re.split(r"[,\s]+", arg) if part]
            valid = bool(names) and all(valid_name(name) for name in names)
            # A quoted argument with a space: names, unless a Markdown file is named or it is no list of names.
            if arg[:1] != "-" and len(arg.split()) > 1 and (markdown or not (valid or pathlike)):
                headings.append(arg)
            elif valid and not pathlike:
                requests += names
                # A name that is also an existing file readdef does not parse prints that file when it is not found.
                if len(names) == 1 and os.path.isfile(arg) and not language_of(arg):
                    files[names[0]] = not_stdin(arg)
                # A name that is also an existing folder prints the folder's files when it is not found.
                if len(names) == 1 and os.path.isdir(arg):
                    folders[names[0]] = not_stdin(arg)
            elif arg[:1] != "-" and os.path.isfile(arg) and not language_of(arg):
                # An existing file readdef does not parse, named as no name can be: a file, as a later one is.
                paths.append(not_stdin(arg))
                locations.append((paths[-1], 1, 0))
            elif not pathlike and arg[:1] != "-" and release_key(plain_title(arg)):
                # A release by its version, as a heading query: `1.2.3`, `v1.2.3`, `[1.2.3]`, `[Unreleased]`.
                headings.append(arg)
            elif pathlike or (i and arg[:1] != "-" and not (names and valid)):
                paths.append(arg)  # it does not exist
            elif arg == "--agents":
                raise BadUse(USAGE)  # known alone; with other arguments it is bad use
            else:
                raise BadUse(unknown_option(arg, argv) if arg[:1] == "-" else USAGE)
    if requests or headings:  # a file is then only a place to search
        locations = [location for location in locations if location[2] != 0]
    else:
        paths = [path for path in paths if not os.path.isfile(path)]
        if not paths and not locations:
            raise BadUse(USAGE)
    return list(dict.fromkeys(requests)), list(dict.fromkeys(headings)), paths, locations, files, folders


def file_list(folders: list[str]) -> list[str]:
    """The files under `folders` that ripgrep lists, hidden ones too."""
    if not folders:  # rg would list the current one
        return []
    command = ["rg", "--no-config", "--files", "--null", "--hidden", "-g", "!.git", "--", *folders]
    try:
        r = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    except (OSError, MemoryError):
        return []
    return [os.path.normpath(os.fsdecode(file)) for file in r.stdout.split(b"\0") if file]  # as ast-grep


def expand_glob(pattern: str) -> list[str]:
    """The existing files the glob `pattern` matches — *, ?, [...] and ** — as a folder search would find them:
    hidden files too, gitignored ones not, and no folders. The files are those ripgrep lists under the folder the
    pattern starts in, so its ignore rules are a folder search's. A file whose name holds glob characters is
    matched like any other; the caller does not expand a pattern that exists as written, so it wins."""
    head = re.split(r"[*?[]", pattern, maxsplit=1)[0]
    root = os.path.dirname(head) if "/" in head else ""
    try:
        matches = glob.glob(pattern, recursive=True, include_hidden=True)
    except (OSError, re.error):
        return []
    listed = set(file_list([root or "."]))
    return sorted(match for match in matches if os.path.isfile(match) and os.path.normpath(match) in listed)


def expand_glob_args(argv: list[str], *, keep_names: bool = True) -> list[str]:
    """`argv` with each glob argument replaced by the files it matches, a FILE:LINE keeping its lines. Stays as it
    is: an argument that exists as written (a file whose name holds glob characters wins), an option, a heading, a
    FILE:LINE of an existing file, and with `keep_names` a bare name or name pattern, which is looked up as names.
    A glob that matches nothing stays, for missing_path() to say that no file matches."""
    out: list[str] = []
    for arg in argv:
        m = LOCATION.fullmatch(arg)
        head, spots = (m[1], m[2]) if m else (arg, None)
        if (
            os.path.lexists(arg)
            or arg[:1] in ("-", "#")
            or (m and os.path.isfile(m[1]))
            or (keep_names and spots is None and valid_name(arg) and not looks_like_path(arg))
            or not has_glob(head)
        ):
            out.append(arg)
            continue
        matches = expand_glob(head)
        out += [f"{match}:{spots}" if spots else match for match in matches] or [arg]
    return out


def scripts_under(folders: list[str], names: list[str]) -> list[str]:
    """The files without a suffix under `folders` that have a `#!` line and hold one of `names`.

    For a folder that ast-grep walks: it passes such a file over.
    """
    # shortcut: ripgrep 14 reads some ignore patterns above a folder differently from ast-grep; list the files from
    # ast-grep's walk if it ever reports files of other types.
    plain = [name for name in names if not is_pattern(name)]
    patterns = [re.compile(name_rx(name)) for name in names if is_pattern(name)]
    found = []
    for file in file_list(folders):
        if not script_suffix(file):
            continue
        try:
            with open(file, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except (OSError, MemoryError):
            continue
        if any(name in text for name in plain) or any(pattern.search(text) for pattern in patterns):
            found.append(file)
    return found


def find(
    names: list[str], paths: list[str]
) -> tuple[list[dict], str, list[list[str]], list[dict], bool, list[str] | None] | None:
    """What search() returns for `names` under `paths`, then the files that ripgrep chose in folders, or None when
    ast-grep walked them. None when ast-grep fails.
    """
    folders = [path for path in paths if os.path.isdir(path)]
    candidates = with_names(names, folders) if folders else []
    if candidates is None:
        targets = paths + scripts_under(folders, names)
    else:
        targets = [path for path in paths if os.path.isfile(path)] + candidates
    languages = None if folders else languages_of(targets)
    searched = search(targets, rules(names, languages=languages), names)
    return None if searched is None else (*searched, candidates)


# line and column: where the name is.
Def = namedtuple("Def", "path first last name line column")


def not_read(lost: list[list[str]]) -> set[str]:
    """The paths that ast-grep crashed on, from scan()'s groups."""
    return {os.path.normpath(path) for group in lost for path in group}


def places(matches: list[dict]) -> dict[tuple[str, str], list[tuple[int, int]]]:
    """(file, name) -> the line and column of each of its name nodes, in order."""
    at: dict[tuple[str, str], list[tuple[int, int]]] = {}
    for path, line, column, name in sorted(map(name_of, matches)):
        at.setdefault((path, name), []).append((line + 1, column))
    return at


def define(at: dict[tuple[str, str], list[tuple[int, int]]], name: str, span: tuple[str, int, int]) -> Def:
    """The definition of `name` at `span`, with where its name is, from places()."""
    path, first, last = span
    return Def(path, first, last, name, *next(where for where in at[path, name] if first <= where[0] <= last))


def outline(
    paths: list[str], *, what: str = "not searched"
) -> tuple[dict[str, list[Def]], bool, set[str], set[str], set[tuple[str, int, int]]] | None:
    """Every function, class, type and macro in each of the files `paths`, what holds another first; whether the second
    search of C and C++ failed, which of the files were not searched, which of them ast-grep crashed on, and
    definitions()'s doubtful ends. None when ast-grep fails.
    `what` starts the line that says why a file is not searched.
    """
    every = rules([IDENT.pattern], variables=False, languages=languages_of(paths))
    searched = search(paths, every, [""])
    if searched is None:
        return None
    matches, stderr, lost, cleaned, cut = searched
    files = {m["file"] for m in matches}
    one_spelling(matches + cleaned, paths)
    skipped = report_unsearched(stderr, paths, files, [], lost, what=what)
    at = places(matches + cleaned)
    defs: dict[str, list[Def]] = {path: [] for path in paths}
    found, _, doubt = definitions(matches, cleaned)
    for name, spans in found.items():
        for span in spans:
            defs[span[0]].append(define(at, name, span))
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
            last = m["range"]["end"]["line"] + 1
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
            program = shutil.which("ast-grep") if os.name == "posix" else None
            program = os.path.abspath(program) if program else "ast-grep"
            command = [program, "scan", "--inline-rules", rules_text, "--json=compact"]
            command += ["--no-ignore", "hidden", "--inspect=entity", "--"]
            try:
                matches, _, _, _ = scan(command, c_like, BATCH)
            except ScanError:
                return None
            collect(matches)
    for listed in spans.values():
        listed.sort()
    return spans


def statement_at(spans: list[tuple[int, int]], line: int) -> tuple[int, int] | None:
    """The (first line, last line) of the statement in `spans` that holds `line`, or None when none does. `spans`
    are sorted; a line in two (which a grammar can give for nested kinds at the top level) takes the smaller."""
    holding = [(a, b) for a, b in spans if a <= line <= b]
    return min(holding, key=lambda s: (s[1] - s[0], s[0])) if holding else None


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


def python_header(show: list[str], code: list[str], d: Def) -> str:
    """The header of the Python definition `d` on one line: the decorators that change how it is called, and its
    signature, from the `def`, `class` or `type` on its name's line to the `:` that opens the body — without the
    body, the docstring, comments or the other decorators. A `type` alias has no `:`: its logical line is its
    header. The text comes from the display lines, so a comment never lands in it and a string default stays
    whole; the cut positions are found on the scan lines."""
    row = min(d.line, len(show)) - 1
    start = 0
    for m in PY_HEADER.finditer(code[row], 0, d.column):
        start = m.start()  # the last keyword before the name; `async def` is one match
    parts: list[str] = []
    for n in range(d.first - 1, row):  # the lines the span starts at before the name's line: decorators
        stripped = show[n].strip()
        m = DECORATOR.match(stripped)
        if m and m[1].rsplit(".", 1)[-1] in KEPT_DECORATORS:
            parts.append(stripped)
    depth = 0
    end_row, end_col = row, len(show[row])  # no `:` found: the name's line alone
    for n in range(row, min(d.last, len(code))):
        text = code[n]
        stopped = False
        for i in range(start if n == row else 0, len(text)):
            ch = text[i]
            if ch in OPENERS:
                depth += 1
            elif ch in CLOSERS:
                depth -= 1
            elif ch == ":" and depth == 0:
                end_row, end_col, stopped = n, i + 1, True
                break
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
    for n in range(start, last + 1):
        for i, ch in enumerate(code[n]):
            if ch in "{;" and depth == 0:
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
    if language:
        return brace_header(language, show, code, d)
    return d.name


def outline_lines(path: str, defs: list[Def]) -> list[str]:
    """One line per definition of `defs` in `path`, in their order: its file, line range and header, a definition
    wholly inside another indented under it, so that a method stands under its class. When the file cannot be read,
    the name alone.
    """
    try:
        show, code = blanked(path)
    except OSError:
        show = code = []
    out: list[str] = []
    stack: list[Def] = []  # the definitions that may hold the next one
    for d in defs:
        while stack and stack[-1].last < d.first:
            stack.pop()
        # `defs` is sorted by first line, so a holder starts no later; one span holds another only when it is larger.
        depth = sum(1 for holder in stack if holder.last >= d.last and (holder.first, holder.last) != (d.first, d.last))
        span = f"{d.first}" if d.first == d.last else f"{d.first}-{d.last}"
        header = header_of(path, show, code, d) if show else d.name
        out.append(f"{d.path}:{span} {'  ' * depth}{header}")
        stack.append(d)
    return out


def md_outline_lines(path: str) -> list[str] | None:
    """One line per heading of the Markdown file `path`: its section's range and the heading, indented by its level.
    A heading that is a release by its version gets its whole section, subsections inside it. None, with the reason
    printed, when the file cannot be read.
    """
    try:
        lines = md_lines(path)
    except OSError as e:
        print(f"readdef: not searched: {path} ({e.strerror})")
        return None
    headings = md_headings(lines)
    out = []
    for i, (n, level, text) in enumerate(headings):
        # A release heading gets its whole section, as `readdef VERSION FILE` prints it.
        (_, first, last), _ = md_section(path, lines, headings, i, whole=release_key(plain_title(text)) is not None)
        span = f"{first}" if first == last else f"{first}-{last}"
        out.append(f"{path}:{span} {'  ' * (level - 1)}{lines[n].strip()}")
    return out


def outlined(argv: list[str]) -> int:
    """`readdef --outline FILE...`: the definitions of each file, with their line ranges and headers, without their
    bodies. A FILE may be a glob, as in the other forms. Bad use: no FILE, a folder, a name, `-e` or FILE:LINE. Exit 0
    when every file holds a definition or heading, 1 when one holds none, 2 on bad use, a file that is not there or
    not searched, or a failed search.
    """
    if argv[:1] in (["-h"], ["--help"]):
        print(USAGE)
        return 0
    files: list[str] = []
    lost: list[str] = []
    try:
        for arg in expand_glob_args(argv, keep_names=False):
            if os.path.isfile(arg):
                files.append(not_stdin(arg))
            elif os.path.isdir(arg) or arg == "-e" or LOCATION.fullmatch(arg):
                raise BadUse(USAGE)  # a folder, -e or FILE:LINE: --outline takes files only
            elif "/" in arg or os.sep in arg or os.path.splitext(arg)[1][1:] in PATH_SUFFIXES:
                lost.append(arg)  # a path that is not there, reported below and searched past
            else:
                # a name, or an option readdef does not know
                raise BadUse(unknown_option(arg, ["--outline", *argv]) if arg[:1] == "-" else USAGE)
        if not files and not lost:
            raise BadUse(USAGE)
    except BadUse as e:
        print(e)
        return 2
    # One outline per real file, the first spelling of it kept.
    unique: dict[str, str] = {}
    for path in files:
        unique.setdefault(os.path.realpath(path), path)
    files = list(unique.values())
    said = missing_path(lost)  # a glob that matches no file says so, not that there is no such file
    if not files:
        print(said[lost[0]])
        return 2
    for arg in lost:
        print(said[arg])
    markdown = [path for path in files if path.lower().endswith(MARKDOWN)]
    code = [path for path in files if path not in markdown]
    found: dict[str, list[str]] = {}
    unsearched: set[str] = set()
    failed = bool(lost)
    if code:
        result = outline(code)
        if result is None:
            return 2
        defs, cut, unsearched, crashed, _ = result
        named = {os.path.normpath(path) for path in code}
        failed |= bool(cut) or bool(unsearched) or bool(crashed & named)
        for path in code:
            found[path] = outline_lines(path, defs[path])
    for path in markdown:
        lines = md_outline_lines(path)
        if lines is None:
            failed = True
            unsearched.add(path)
        else:
            found[path] = lines
    nothing = False
    for path in files:
        if found.get(path):
            print("\n".join(found[path]))
        elif path not in unsearched:  # of one not searched, the line that says why is already printed
            nothing = True
            print(f"readdef: no definitions found in {path}")
    return 2 if failed else 1 if nothing else 0


def cannot_read(e: OSError | MemoryError) -> str:
    """The reason a read failed, for the one line that says so: the OS error's own, or out of memory."""
    if isinstance(e, MemoryError):
        return os.strerror(errno.ENOMEM)
    return e.strerror or str(e)


def read_lines(path: str) -> list[str]:
    """The lines of `path`, split as ast-grep counts them. A read that runs out of memory raises OSError
    (ENOMEM) instead, so that the callers' cannot-read handling answers for the file and still answers the rest."""
    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            lines = f.read().split("\n")
    except MemoryError:
        raise OSError(errno.ENOMEM, os.strerror(errno.ENOMEM)) from None
    return lines[:-1] if lines[-1] == "" else lines


def braces_around(code: list[str], line: int, column: int) -> list[str]:
    """The namespaces, modules and `impl` types whose braces are open at that place of masked C++ or Rust `code`."""
    heads: list[str] = []  # for each open brace, what stands before it
    head = ""
    for text in [*code[: line - 1], code[line - 1][:column]]:
        for part in re.split(r"([{};])", text):
            if part == "{":
                heads.append(head)
            elif part == "}" and heads:
                heads.pop()
            head = "" if part in ("{", "}", ";") else head + part + " "
    names = []
    for head in heads:
        head = head.split(" where ")[0]
        if m := re.search(r"\b(?:namespace|mod)\s+((?:\w+\s*::\s*)*\w+)", head):
            names += re.findall(r"\w+", m[1])
        elif m := re.search(r"\bimpl\b(?:\s*<.*>)?\s+(?:.*\bfor\s+)?&?(?:dyn\s+)?(?:\w+::)*(\w+)", head):
            names.append(m[1])
    return names


def containers(definition: Def, defs: list[Def], lines: list[str], code: list[str]) -> list[str]:
    """The names of what `definition` is in, outermost first. `defs`, `lines` and `code` are its file's."""
    suffix = os.path.splitext(definition.path)[1][1:]
    names = []
    if suffix == "rs" or suffix in C_SUFFIXES:
        names = braces_around(code, definition.line, definition.column)
    names += [
        d.name
        for d in defs
        if d.first <= definition.first
        and definition.last <= d.last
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


def is_in(wanted: list[str], chain: list[str]) -> bool:
    """Whether the last of `wanted` is the innermost container and the others are around it, in this order."""
    if not chain or chain[-1] != wanted[-1]:
        return False
    rest = iter(chain[:-1])
    return all(name in rest for name in wanted[:-1])


def in_containers(
    requests: list[str], found: dict[str, set[tuple[str, int, int]]], at: dict[tuple[str, str], list[tuple[int, int]]]
) -> tuple[dict[str, set[tuple[str, int, int]]], dict[str, str], bool, set[str]] | None:
    """The definitions of each request; for each request with none, though its name is defined, what to say of that;
    whether the second search of C and C++ failed; and the files that ast-grep crashed on. `found` and `at` are from
    definitions() and places().

    None when ast-grep fails.
    """
    wanted: dict[str, set[tuple[str, int, int]]] = {}
    elsewhere: dict[str, str] = {}
    parts = [SEPARATOR.split(request) for request in requests]
    held = sorted({span[0] for *outer, name in parts if outer for span in found.get(name, ())})
    outlined = outline(held) if held else ({}, False, set(), set(), set())
    if outlined is None:
        return None
    by_path, cut, _, unread, _ = outlined
    files: dict[str, tuple[list[str], list[str]]] = {}  # path -> lines, masked lines
    for request in requests:
        # A pattern expands to the captured names, which can hold separators or
        # parentheses (an operator's whole declarator); such a request is a
        # definition name itself, not a container and a name.
        if direct := found.get(request):
            wanted[request] = direct
            continue
        *outer, name = SEPARATOR.split(request)
        spans = found.get(name, set())
        if not outer or not spans:
            wanted[request] = spans
            continue
        wanted[request] = set()
        others = []
        for path, first, last in sorted(spans):
            if os.path.normpath(path) in unread:  # what it is in is not known
                continue
            if path not in files:
                try:
                    lines = read_lines(path)
                    files[path] = lines, masked("\n".join(lines), literal_of(path))[1]
                except (OSError, MemoryError):
                    continue  # like a file outline() marked unread: this span is left out
            lines, code = files[path]
            chain = containers(define(at, name, (path, first, last)), by_path[path], lines, code)
            # `Foo.x` also names `Foo.prototype.x`, and `this.x` in Foo or in its constructor.
            bare = [part for part in chain if part not in ("prototype", "this")]
            short = [
                part
                for part, inner in zip(chain, [*chain, name][1:], strict=True)
                if part not in ("prototype", "this") and (part, inner) != ("constructor", "this")
            ]
            if is_in(outer, chain) or is_in(outer, bare) or is_in(outer, short):
                wanted[request].add((path, first, last))
            else:
                joint = SEPARATOR.search(request)
                assert joint is not None
                others.append(f"{joint[0].join([*bare, name])} {path}:{first}")
        if not wanted[request]:
            more = f", +{len(others) - 5} more" if len(others) > 5 else ""
            elsewhere[request] = f"; found: {', '.join(others[:5])}{more}" if others else ""
    return wanted, elsewhere, cut, unread


def bare(name: str) -> str:
    """`name` without case and `_`, as names are compared."""
    return name.replace("_", "").lower()


def words_of(name: str) -> set[str]:
    return {word.lower() for word in WORDS.findall(name)}


def near_pattern(name: str) -> str:
    """A ripgrep pattern, for whole words, for `name` and those that difflib may find close to it; in any case."""
    key = bare(name)
    chars = [re.escape(c) for c in key]
    # Two neighbours swapped: difflib keeps them close, and the forms below miss some of these.
    swapped = ["_?".join([*chars[:i], chars[i + 1], chars[i], *chars[i + 2 :]]) for i in range(len(chars) - 1)]
    if len(key) < 6:  # parts of it would match half the code: one character more, less or different, at most
        forms = [chars]
        if len(key) > 2:
            forms += [[*chars[:i], r"\w?", *chars[i + 1 :]] for i in range(len(chars))]
            forms += [[*chars[:i], r"\w", *chars[i:]] for i in range(len(chars) + 1)]
        return "|".join([re.escape(name), *("_?".join(form) for form in forms if form), *swapped])
    # A word with few typos still has one of these parts, at about the same place: difflib's candidates differ in length
    # by a quarter at most, and `_` needs room on top. Without the lengths, a part such as `nam` passes HINT_BYTES.
    count = 3 if len(key) > 8 else 2
    spread, room = len(key) // 4, len(key) // 4 + 2
    forms = [re.escape(name), *swapped]
    for i in range(count):
        first, last = len(key) * i // count, len(key) * (i + 1) // count
        before, after = (rf"[\w$]{{{max(0, n - spread)},{n + spread + room}}}" for n in (first, len(key) - last))
        forms.append(before + "_?".join(chars[first:last]) + after)
    return "|".join(forms)


def rg_words(names: list[str], paths: list[str]) -> dict[str, set[tuple[str, int]]]:
    """word -> (file, line) of what a hint or a heading may need under `paths`: `names` and the words close to one."""
    command = ["rg", "--no-config", "--only-matching", "--line-number", "--with-filename", "--no-heading", "--null"]
    command += ["--ignore-case", "--word-regexp", "--hidden", "-g", "!.git"]
    command.append("--no-unicode")  # names are ASCII, and ripgrep takes a third of the time
    command += [arg for name in names for arg in ("-e", near_pattern(name))]
    try:
        r = subprocess.run([*command, "--", *paths], stdin=subprocess.DEVNULL, capture_output=True, check=False)
    except (OSError, MemoryError):
        return {}
    named = {os.path.normpath(path): path for path in paths if os.path.isfile(path)}
    seen: dict[str, set[tuple[str, int]]] = {}
    spelling: dict[bytes, str] = {}
    # shortcut: what is behind HINT_BYTES of output is left out, in no fixed order; narrow the pattern if that happens.
    for found in r.stdout[:HINT_BYTES].split(b"\n")[:-1]:
        raw, _, rest = found.partition(b"\0")
        line, _, word = rest.partition(b":")
        if not line.isdigit():  # a note about a binary file
            continue
        if raw not in spelling:
            file = os.path.normpath(os.fsdecode(raw))
            spelling[raw] = named.get(file, file)
        seen.setdefault(word.decode(errors="replace"), set()).add((spelling[raw], int(line)))
    return seen


def search_words(names: list[str], paths: list[str]) -> dict[str, set[str]] | None:
    """word -> files, of the words in the code under `paths` that hold a word of at least 4 characters of one of
    `names` that has two words or more. None when ripgrep's output passes HINT_BYTES: what was left out is unknown.
    """
    parts = sorted({word for name in names if len(words := words_of(name)) > 1 for word in words if len(word) > 3})
    # ripgrep searches a named file whatever its type. shortcut: a script without a suffix is not searched here.
    paths = [path for path in paths if os.path.isdir(path) or os.path.splitext(path)[1][1:] in WALKED]
    if not parts or not paths:
        return {}
    command = ["rg", "--no-config", "--only-matching", "--no-line-number", "--with-filename", "--no-heading", "--null"]
    command += ["--ignore-case", "--word-regexp", "--no-unicode", "--hidden", "-g", "!.git"]
    command += ["--type-add", f"code:*.{{{','.join(sorted(WALKED))}}}", "--type", "code"]
    command += ["-e", rf"[\w$]*(?:{'|'.join(parts)})[\w$]*", "--", *paths]
    named = {os.path.normpath(path): path for path in paths}
    seen: dict[str, set[str]] = {}
    size = 0
    try:
        with subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        ) as rg:
            try:
                for found in rg.stdout or []:
                    size += len(found)
                    if size > HINT_BYTES:
                        rg.kill()
                        return None
                    if len(seen) > WORD_POOL:
                        rg.kill()
                        return None
                    raw, null, word = found.rstrip(b"\n").partition(b"\0")
                    if null:  # else a note about a binary file
                        file = os.path.normpath(os.fsdecode(raw))
                        seen.setdefault(word.decode(errors="replace"), set()).add(named.get(file, file))
            except BaseException:  # leaving would wait for its end
                rg.kill()
                raise
    except (OSError, MemoryError):
        return None
    return seen


def ranked_by_words(names: list[str], pool: list[str]) -> dict[str, list[str]]:
    """For each of `names`, at most 8 words of `pool` that share words with it: those with the rarest shared words
    first (idf over the pool), then the closest spelling.
    """
    import difflib  # noqa: PLC0415 - here: only a hint needs it
    import math  # noqa: PLC0415

    holds: dict[str, list[str]] = {}  # part of a word -> the words of `pool` that have it
    for word in pool:
        for part in words_of(word):
            holds.setdefault(part, []).append(word)
    ranked = {}
    for name in names:
        wanted, key = words_of(name), bare(name)
        scores: dict[str, float] = {}
        for part in sorted(wanted & holds.keys()):
            weight = math.log1p(len(pool) / len(holds[part]))
            for word in holds[part]:
                if word != name:
                    scores[word] = scores.get(word, 0) + weight
        best = sorted((word for word in scores if scores[word] >= MIN_SCORE), key=lambda word: (-scores[word], word))
        ratio = {word: difflib.SequenceMatcher(None, key, bare(word)).ratio() for word in best[:64]}  # slow: few
        ranked[name] = sorted(ratio, key=lambda word: (-scores[word], -ratio[word], word))[:8]
    return ranked


def holds_unread_code(path: str) -> bool:
    """Whether `path` holds code by its suffix or `#!` line, in a language that is not read."""
    if suffix := os.path.splitext(path)[1][1:]:
        return suffix.lower() in UNREAD
    try:
        with open(path, "rb") as f:
            return f.read(2) == b"#!" and not script_suffix(path)
    except OSError:
        return False


def unread_files(
    names: list[str], seen: dict[str, set[tuple[str, int]]], paths: list[str], listed: set[str] | None
) -> dict[str, str]:
    """What to say about each of `names` that is a word in files under folders of `paths` whose code is not read.

    `seen` is rg_words()'s, `listed` tree_files()'s.
    """
    said = {}
    for name in names:
        # A named file is reported as not searched already.
        files = {file for file, _ in seen.get(name, ()) if listed is None or file in listed}
        files = sorted(file for file in files - set(paths) if holds_unread_code(file))
        if files:
            more = f" and {len(files) - 3} more" if len(files) > 3 else ""
            said[name] = f"in files of a type readdef does not read: {', '.join(map(not_stdin, files[:3]))}{more}"
    return said


def unparsed_lines(
    names: list[str],
    seen: dict[str, set[tuple[str, int]]],
    paths: list[str],
    listed: set[str] | None,
    *,
    checked: bool,
    refused: set[str],
) -> dict[str, list[str]]:
    """For each of `names`, as path:line:text, the first MATCHES lines that hold it as a word in code that is not
    parsed: files of a language that is not read, and those of `refused`, which ast-grep did not search. `seen` and
    `listed` as in unread_files(). Without `checked`, whether git ignores a file in a folder is not known, so only
    files in `paths` count.
    """
    said = {}
    given = set(paths)

    @functools.cache
    def quotable(file: str) -> bool:
        """Whether lines of `file` may be printed."""
        unread = os.path.normpath(file) in refused and language_of(file)
        if not (unread or holds_unread_code(file)):
            return False
        try:
            with open(file, encoding="utf-8", errors="surrogateescape") as f:
                return not any("\0" in part for part in iter(lambda: f.read(1 << 20), ""))
        except (OSError, MemoryError):
            return False

    picked: dict[str, list[tuple[str, int]]] = {}
    for name in names:
        of_name = picked[name] = []
        for file, number in sorted(seen.get(name, ()), key=lambda at: (at[0] not in given, at)):
            if len(of_name) == MATCHES:
                break
            if file not in given and not (checked and (listed is None or file in listed)):
                continue
            if quotable(file):
                of_name.append((file, number))
    wanted: dict[str, set[int]] = {}
    for file, number in (at for of_name in picked.values() for at in of_name):
        wanted.setdefault(file, set()).add(number)
    texts: dict[tuple[str, int], str] = {}
    for file, numbers in wanted.items():
        last = max(numbers)
        try:  # split on "\n" only, as ripgrep counts lines, and read no further than needed
            with open(file, encoding="utf-8", errors="surrogateescape", newline="\n") as f:
                for number, line in enumerate(f, 1):
                    if number in numbers:
                        texts[file, number] = line.removesuffix("\n")
                    if number >= last:
                        break
        except (OSError, MemoryError):
            continue
    for name in names:
        found: list[str] = []
        replaced: dict[str, list[int]] = {}
        word = re.compile(rf"(?<![\w$]){re.escape(name)}(?![\w$])")
        for file, number in picked[name]:
            if (file, number) in texts:
                text = texts[file, number].rstrip("\r")
                if shown(text) != text:
                    replaced.setdefault(not_stdin(file), []).append(number)
                if len(text) > CUT:
                    m = word.search(text)
                    start = max(m.start() - CUT // 2, 0) if m and m.end() > CUT else 0
                    end = start + CUT
                    text = f"{'[cut] ' if start else ''}{text[start:end]}{' [cut]' if end < len(text) else ''}"
                found.append(f"{not_stdin(file)}:{number}:{shown(text)}")
        if found:
            notes = [note_of(path, line_spans(numbers)).rstrip() for path, numbers in replaced.items()]
            said[name] = found + notes
    return said


def hints(
    names: list[str],
    paths: list[str],
    stderr: str,
    candidates: list[str] | None,
    seen: dict[str, set[tuple[str, int]]],
    *,
    broke: set[str],
    titles: dict[str, list[tuple]],
    firsts: dict[str, str | tuple],
    reads: list[list[dict]],
) -> dict[str, str] | None:
    """What to say about each of `names`, which have no definition. `stderr` and `candidates` are find()'s, `seen` is
    rg_words()'s, `broke` the files that ast-grep crashed on, `titles` the headings that differ from a name in case.

    Puts the first suggestion for each name into `firsts`, a word or one of `titles`, and into `reads` the matches
    and cleaned matches that hold the definitions of the words.

    None when ast-grep fails.
    """
    folders = [path for path in paths if os.path.isdir(path)]
    named = dict.fromkeys(path for path in paths if os.path.isfile(path))  # in order, and quick to search
    # ast-grep walked the folders, and has a status line for every file that it read.
    status = re.findall(r"^sg: entity\|file\|(.*): language=", OS_ERROR.sub("", stderr), re.M)
    walked = {os.path.normpath(file) for file in status} if candidates is None else None
    # ripgrep reads some ignore files above a folder wrongly, here too.
    listed = None if candidates is None else tree_files(folders)

    @functools.cache
    def searched(file: str) -> bool:
        if file in named:
            return True
        if listed is not None and file not in listed:
            return False
        known = os.path.splitext(file)[1][1:] in WALKED if walked is None else file in walked
        return known or bool(script_suffix(file))

    unread = unread_files(names, seen, paths, listed)
    more = search_words(names, paths)
    held = {word: sorted((f not in named, f, n) for f, n in at if searched(f)) for word, at in seen.items()}
    held = {word: at for word, at in held.items() if at}
    said: dict[str, str] = {}
    places = {
        name: list(dict.fromkeys(f"{not_stdin(file)}:{line}" for _, file, line in held.get(name, [])))[:3]
        for name in names
    }
    spelled: dict[str, list[str]] = {}  # without `_` and case -> words
    for word in sorted(held):
        spelled.setdefault(bare(word), []).append(word)
    ranked: dict[str, list[str]] = {}
    if more is not None:
        for word, files in more.items():
            if word not in held and (at := sorted((f not in named, f, 0) for f in files if searched(f))):
                held[word] = at
        ranked = ranked_by_words(names, sorted(held))
    close: dict[str, list[str]] = {}
    spelt: dict[str, None] = {}  # those close in spelling, which are searched apart from the others
    for name in names:
        key = bare(name)
        near = [word for word in spelled.get(key, []) if word != name]
        if not places[name]:  # a word that is in the code is no typo
            spread = max(1, len(key) // 4)
            alike = [other for other in spelled if abs(len(other) - len(key)) <= spread]
            import difflib  # noqa: PLC0415 - here: only a hint needs it

            near += [word for other in difflib.get_close_matches(key, alike, 8, 0.8) for word in spelled[other]]
        # The words that only share words with the name come after those close in spelling.
        near = list(dict.fromkeys(near))[:8]
        spelt.update(dict.fromkeys(near))
        close[name] = list(dict.fromkeys([*near, *ranked.get(name, [])]))[:8]
    # Only identifiers are searched as names: a word ripgrep matched across punctuation (a part of a longer
    # name, say) would make an invalid regex in rules() and fail the whole search.
    asked = [word for word in spelt if IDENT.fullmatch(word)]
    added = [
        word
        for word in dict.fromkeys(word for near in close.values() for word in near if word not in spelt)
        if IDENT.fullmatch(word)
    ]
    found: dict[str, set[tuple[str, int, int]]] = {}

    # What ast-grep has crashed on is reported already.
    def holding(words: list[str]) -> list[str]:
        return sorted({file for word in words for _, file, _ in held[word] if os.path.normpath(file) not in broke})

    if files := holding(asked):
        result = search(files, rules(asked), asked)
        if result is None:
            return None
        matches, _, lost, cleaned, _ = result
        report_unsearched("", [], set(), [], lost)  # only the crashes
        one_spelling(matches + cleaned, paths)
        found = definitions(matches, cleaned)[0]
        reads += [matches, cleaned]
    if files := holding(added):
        # What fails here is not said: a suggestion must not change the rest of the output or the exit code.
        with contextlib.redirect_stdout(io.StringIO()):
            result = search(files, rules(added), added)
        if result is not None:
            matches, _, _, cleaned, _ = result
            one_spelling(matches + cleaned, paths)
            found |= definitions(matches, cleaned)[0]
            reads[:] = [[*reads[0], *matches], [*reads[1], *cleaned]] if reads else [matches, cleaned]
    for name, near in close.items():
        words = [word for word in near if word in found]
        headed = titles.get(name, [])
        if headed or words:
            firsts[name] = (headed or words)[0]
        defined = [f"{title} {path}:{line}" for title, path, line in headed]
        defined += [f"{word} {min(found[word])[0]}:{min(found[word])[1]}" for word in words]
        found_as = []
        if defined := defined[:3]:
            found_as.append(f"near: {', '.join(defined)}")
        if places[name]:
            found_as.append(f"the word is at {', '.join(places[name])}")
        if found_as:
            said[name] = "; ".join(found_as)
    for name, note in unread.items():
        said[name] = f"{said[name]}; {note}" if name in said else note
    states = status_lines(OS_ERROR.sub("", stderr), paths)
    refused = {os.path.normpath(path) for path, why, _ in states if why not in ("", "emptyFile")} | broke
    checked = candidates is not None
    for name, lines in unparsed_lines(names, seen, paths, listed, checked=checked, refused=refused).items():
        said[name] = "\n".join([said.get(name, ""), *lines])
    return said


def defined_elsewhere(names: list[str], paths: list[str]) -> dict[str, str]:
    """Where the repositories of `paths` define each of `names`, which are not defined under `paths`: at most three
    places. Nothing when the files that hold one of the names are too large together.

    Names that are no valid name (a pattern's captured names can hold parentheses) are left out: in rules() they
    would make an invalid regex and fail the search.
    """
    names = [name for name in names if valid_name(name)]
    roots = sorted({os.path.relpath(root) for path in paths if (root := repository(path))})
    files = [file for file in (with_names(names, roots) if roots else None) or [] if has_definitions(file)]
    if not files or sum(map(os.path.getsize, files)) > ELSEWHERE_BYTES:
        return {}
    # One run of ast-grep, without the second read of C and C++, which takes longer: a .h file is read as C here.
    command = [
        "ast-grep",
        "scan",
        "--inline-rules",
        rules(names, languages=languages_of(files)),
        "--json=compact",
    ]
    try:
        matches = scan([*command, "--no-ignore", "hidden", "--config", empty_file(), "--"], files, BATCH)[0]
    except (ScanError, ValueError):
        return {}
    one_spelling(matches, [])
    found, variables, _ = definitions(matches, [])
    said = {}
    for name, spans in found.items():
        first = sorted(spans, key=lambda span: ((name, *span) in variables, span))[:3]
        said[name] = f"defined at {', '.join(f'{path}:{line}' for path, line, _ in first)}"
    return said


def plain_names(pattern: str) -> list[str]:
    """The plain names a pattern holds: its runs of name characters, with the character a backslash escapes read
    as a separator, each once, in order."""
    return list(dict.fromkeys(IDENT.findall(re.sub(r"\\.", " ", pattern))))


def not_found_hints(names: list[str], paths: list[str]) -> dict[str, str]:
    """For each of `names` that has no definition under `paths`, what a not-found line of a name lookup says after
    the name: the defined names close to it in spelling or words and where the word occurs, and where its
    repository defines it. Nothing for a name that is defined or has nothing to say, and nothing when ast-grep
    fails."""
    code = [path for path in paths if not (path.lower().endswith(MARKDOWN) and os.path.isfile(path))]
    result = find(names, code) if names else None
    if result is None:
        return {}
    matches, stderr, lost, cleaned, _, candidates = result
    found = definitions(matches, cleaned)[0]
    missed = [name for name in names if name not in found]
    if not missed:
        return {}
    seen = rg_words(missed, paths)
    firsts: dict[str, str | tuple] = {}
    reads: list[list[dict]] = []
    said = hints(missed, paths, stderr, candidates, seen, broke=not_read(lost), titles={}, firsts=firsts, reads=reads)
    if said is None:
        return {}
    away = defined_elsewhere(missed, paths)
    out = {}
    for name in missed:
        hint, _, _ = said.get(name, "").partition("\n")
        if defined := away.get(name):
            hint = f"{hint}; {defined}" if hint else defined
        if hint:
            out[name] = hint
    return out


def first_suggestions(
    asked: dict[str, str], firsts: dict[str, str | tuple], reads: list[list[dict]], named: set[str], requests: list[str]
) -> tuple[dict[tuple[str, int, int], bool], dict, dict[tuple[str, int, int], str], set]:
    """For --near: the blocks of the first suggestion for each request in `asked`, whose value is its name, with the
    lines under them, the label of each, and definitions()'s doubtful ends. `firsts` and `reads` are of hints().
    """
    matches, cleaned = reads or ([], [])
    found, variables, doubt = definitions(matches, cleaned)
    wanted: dict[str, set] = {}
    notes: dict = {}
    askers: dict[str, list[str]] = {}
    for request, name in asked.items():
        if not (first := firsts.get(name)):
            continue
        if isinstance(first, str):
            word = first
            wanted[word] = found[word]
        else:
            word, path, _ = first
            sections = sections_by_heading(path, word)
            wanted[word] = set(sections)
            notes.update(sections)
        askers.setdefault(word, []).append(request)
    notes = {**notes_for(matches, wanted), **notes}
    wanted = {word: {with_comment(span) for span in spans} for word, spans in wanted.items()}
    variables = {(name, *with_comment((path, a, b))) for name, path, a, b in variables}
    labels = {}
    for word, spans in wanted.items():
        label = "; ".join(f"not found: {request}; showing {word}" for request in askers[word])
        labels.update(dict.fromkeys(spans, label))
    # A word that was asked for itself has its blocks, and what is said of them, already.
    blocks = choose([word for word in wanted if word not in requests], wanted, variables, named)
    notes = {with_comment(span): tail for span, tail in notes.items()}
    return blocks, notes, labels, {with_comment(span) for span in doubt}


def hidden_by_syntax(name: str, seen: dict[str, set[tuple[str, int]]]) -> str:
    """That a searched file that holds `name` as a word does not parse, which may hide its definition: each such
    file with the line of its unparsed node nearest the word, at most three files. `seen` is rg_words()'s; SYNTAX
    holds only the files error_spans() read for this name, so a file that was not searched says nothing."""
    lines_of: dict[str, int] = {}
    for word, at in seen.items():
        if word.casefold() == name.casefold():
            for file, line in at:
                lines_of[file] = min(line, lines_of.get(file, line))
    hidden = []
    for file, line in sorted(lines_of.items()):
        spans = SYNTAX.get(os.path.realpath(file))
        if not spans:
            continue
        near = min(
            spans,
            key=lambda span, at=line: 0 if span[0] <= at <= span[1] else min(abs(span[0] - at), abs(span[1] - at)),
        )
        hidden.append(f"{not_stdin(file)} near line {near[0]}")
    return f"may be hidden by a syntax error in {', '.join(hidden[:3])}" if hidden else ""


def expanded(requests: list[str], found: dict[str, set[tuple[str, int, int]]]) -> list[str]:
    """Each request whose last part is a pattern, as one request per name in `found` that it matches; a pattern that
    matches nothing stays as it is, and is reported as not found."""
    out: list[str] = []
    for request in requests:
        parts = re.split(f"({SEPARATOR.pattern})", request)
        if is_pattern(parts[-1]):
            matched = sorted(name for name in found if re.fullmatch(name_rx(parts[-1]), name))
            out += ["".join([*parts[:-1], name]) for name in matched] or [request]
        else:
            out.append(request)
    return out


def lookup(
    requests: list[str],
    headings: list[str],
    paths: list[str],
    given: list[str],
    *,
    near: bool,
    file_of: dict[str, str] | None = None,
    folder_of: dict[str, str] | None = None,
) -> (
    tuple[
        dict[tuple[str, int, int], bool],
        dict[tuple[str, int, int], list[str]],
        list[str],
        bool,
        set,
        dict,
        list[str],
        dict[str, str],
    ]
    | None
):
    """The blocks to print for the names and headings asked for, the lines to say under them, a line for each one
    missing, whether a search failed, definitions()'s doubtful ends, with `near` the label of each block of a
    suggestion, the asked names that are not found but name an existing file readdef does not parse, which is
    printed whole instead, and for each misspelled request the one with the suggestion in its place. None when
    ast-grep fails. `given` are the PATHs of the call, none when it has none. `file_of` names, for each name that is
    also such a file, the file it is. `folder_of` names, for each name that is also an existing folder, the folder:
    the one named first with a name after it stays the path that is searched when its name is not found, and a bare
    one prints its files whole instead of the not-found line.
    """
    markdown = [path for path in paths if path.lower().endswith(MARKDOWN) and os.path.isfile(path)]
    code = [path for path in paths if path not in markdown]
    names = list(dict.fromkeys(SEPARATOR.split(request)[-1] for request in requests))
    result = find(names, code) if names else ([], "", [], [], False, [])
    if result is None:
        return None
    matches, stderr, lost, cleaned, failed, candidates = result
    files = {m["file"] for m in matches}  # spelled as in ast-grep's status lines
    named = one_spelling(matches + cleaned, paths)
    found, variables, doubt = definitions(matches, cleaned)
    requests = expanded(requests, found)  # a pattern becomes one request per name it matches
    unwalked = [
        path for path in candidates or [] if os.path.splitext(path)[1][1:] not in WALKED and not script_suffix(path)
    ]
    failed |= bool(report_unsearched(stderr, code, files, unwalked, lost))
    inside = in_containers(requests, found, places(matches + cleaned))
    if inside is None:
        return None
    wanted, elsewhere, cut, crashed_inside = inside
    # A named file that ast-grep crashed on counts also when only the second of the two reads of it did.
    failed |= cut or bool(crashed_inside & {os.path.normpath(path) for path in code if os.path.isfile(path)})
    broke = not_read(lost) | crashed_inside  # what ast-grep crashed on
    note = ""
    if broke:
        what = "1 file was" if len(broke) == 1 else f"{len(broke)} files were"
        closed = sum(os.path.isdir(path) for path in broke)
        if closed:
            what = "a folder was" if closed == 1 else f"{closed} folders were"
        note = f" ({what} not searched)"
    without = [r for r in requests if r not in found and SEPARATOR.split(r)[-1] not in found]
    queries = list(dict.fromkeys(requests + headings))
    folders = [path for path in code if os.path.isdir(path)]
    missed = list(dict.fromkeys(SEPARATOR.split(r)[-1] for r in without))
    seen = rg_words(missed, paths) if missed else {}  # read once, for the headings and for the hints
    others: list[str] = []  # the Markdown files of `folders` that may have a heading asked for
    if folders:
        if not missed:
            others = markdown_files(folders, headings) if headings else []
        else:
            cased = {name.casefold() for name in missed}  # a heading is compared without case
            hits = [at for word, at in seen.items() if word.casefold() in cased]
            others = sorted({not_stdin(file) for at in hits for file, _ in at if file.lower().endswith(MARKDOWN)})
            others += markdown_files(folders, headings) if headings else []
    sections, other_case, unread = markdown_sections(queries, markdown, others, without + headings, set(requests))
    failed |= unread
    notes = notes_for(matches, wanted)
    for query, hits in sections.items():
        wanted[query] = wanted.get(query, set()) | hits.keys()
        notes.update(hits)
    wanted = {query: {with_comment(span) for span in spans} for query, spans in wanted.items()}
    # A name that is not found prints the file it names whole, when readdef does not parse that file's type.
    fallen = [request for request in requests if file_of and request in file_of and not wanted.get(request)]
    # The folder named first is looked up as a name too: a real definition wins, and when none is found it stays
    # the path that is searched, so no not-found line is printed for it. A folder named as a bare name, not a path
    # of the call, prints its files whole instead, as a file of a type not parsed does — but only when no path was
    # given to scope the search, which a folder outside it must not widen.
    rooted = [
        request
        for request in requests
        if folder_of and request in folder_of and not wanted.get(request) and folder_of[request] in paths
    ]
    fallen += [
        request
        for request in requests
        if folder_of
        and request in folder_of
        and not wanted.get(request)
        and folder_of[request] not in paths
        and not given
    ]
    if fallen or rooted:
        elsewhere = {
            request: said for request, said in elsewhere.items() if request not in fallen and request not in rooted
        }
    variables = {(name, *with_comment((path, first, last))) for name, path, first, last in variables}
    notes = {with_comment(span): tail for span, tail in notes.items()}
    doubt = {with_comment(span) for span in doubt}
    missing = [f"readdef: not found: {r}{note}{said}" for r, said in elsewhere.items() if r not in sections]
    nowhere = [r for r in without if r not in sections and r not in fallen and r not in rooted]
    firsts: dict[str, str | tuple] = {}
    reads: list[list[dict]] = []
    fixes: dict[str, str] = {}
    if nowhere:
        missed = list(dict.fromkeys(SEPARATOR.split(r)[-1] for r in nowhere))
        titles = {SEPARATOR.split(r)[-1]: other_case[r] for r in nowhere if r in other_case}
        said = hints(missed, paths, stderr, candidates, seen, broke=broke, titles=titles, firsts=firsts, reads=reads)
        if said is None:
            return None
        # A name not found may be hidden by a syntax error in a searched file that holds it as a word; their error
        # nodes are collected here alone, in one run over those files, not by the searches above.
        status = re.findall(r"^sg: entity\|file\|(.*): language=", OS_ERROR.sub("", stderr), re.M)
        walked = {os.path.normpath(file) for file in status} if candidates is None else None
        chosen = {os.path.normpath(file) for file in candidates or []} | {
            os.path.normpath(path) for path in paths if os.path.isfile(path)
        }
        holding = {
            file
            for name in missed
            for word, at in seen.items()
            if word.casefold() == name.casefold()
            for file, _ in at
            if has_definitions(file)
            and os.path.normpath(file) not in broke
            and (os.path.normpath(file) in chosen or (walked is not None and os.path.normpath(file) in walked))
        }
        if holding:
            error_spans(sorted(holding))
        # With `broke`, the place can be in what was not searched under the paths.
        away = {} if broke else defined_elsewhere(missed, given)
        lines_said: set[str] = set()  # names, whose lines are printed once
        for request in nowhere:
            name = SEPARATOR.split(request)[-1]
            hint, _, lines = said.get(name, "").partition("\n")  # lines of files that are not parsed
            lines = "" if name in lines_said else lines
            lines_said.add(name)
            # For the tip of a misspelled name (not with --near, which prints the suggestion itself).
            first = firsts.get(name)
            if not near and isinstance(first, str) and (corrected := correction(request, first, reads)):
                fixes[request] = corrected
            if defined := away.get(name):
                if name != request:
                    defined = f"{name} {defined}"  # the container asked for may not be the one there
                # What the given paths have is what was asked about, so it stays.
                hint = f"{hint}; {defined}" if hint else defined
            if hidden := hidden_by_syntax(name, seen):
                hint = f"{hint}; {hidden}" if hint else hidden
            said_of = f"readdef: not found: {request}{note}" + (f"; {hint}" if hint else "")
            missing.append(f"{said_of}\n{lines}" if lines else said_of)
    missing += [f"readdef: not found: {heading}" for heading in headings if heading not in sections]
    blocks = choose(queries, wanted, variables, named)
    labels: dict[tuple[str, int, int], tuple[str, bool]] = {}
    if near:
        asked = {r: SEPARATOR.split(r)[-1] for r in nowhere}
        more, more_notes, said_for, more_doubt = first_suggestions(asked, firsts, reads, named, requests)
        labels = {span: (label, span not in blocks) for span, label in said_for.items()}
        for span, source in more.items():
            blocks[span] = blocks.get(span, False) or source
        for span, tail in more_notes.items():
            notes[span] = list(dict.fromkeys(notes.get(span, []) + tail))
        doubt |= more_doubt
    return blocks, notes, missing, failed, doubt, labels, fallen, fixes


def correction(request: str, word: str, reads: list[list[dict]]) -> str:
    """`request` with `word` as its last part, when a lookup of that finds a definition, else "". `reads` is of
    hints().
    """
    parts = re.split(f"({SEPARATOR.pattern})", request)
    corrected = "".join([*parts[:-1], word])
    # As an argument it would be read as a path.
    if os.path.exists(corrected) or os.path.splitext(corrected)[1][1:] in PATH_SUFFIXES:
        return ""
    if len(parts) > 1:  # the suggested name may be defined in other containers only
        matches, cleaned = reads
        with contextlib.redirect_stdout(io.StringIO()):  # a tip adds no other line
            inside = in_containers([corrected], definitions(matches, cleaned)[0], places(matches + cleaned))
        if inside is None or not inside[0][corrected]:
            return ""
    return corrected


def corrected_command(argv: list[str], headings: list[str], fixes: dict[str, str]) -> str:
    """The command of `argv` with each misspelled request replaced by its one in `fixes`."""
    words = []
    for i, arg in enumerate(argv):
        if arg not in headings and not (i and os.path.exists(arg)):  # else a heading or a path
            arg = "".join(fixes.get(part, part) for part in re.split(r"([,\s]+)", arg))
        words.append(arg)
    return "readdef " + " ".join(quoted(word) for word in words)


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

    `ends` is filled on the first call: for `<<` and for `<<-`, where each line of `text` is, without its
    carriage return: a file with CRLF line breaks ends a here-document as one with LF breaks does.
    """
    if not ends:
        at = 0
        for line in text.split("\n"):
            for dash, word in (("", line), ("-", line.lstrip("\t"))):
                ends.setdefault(dash, {}).setdefault(word.removesuffix("\r"), []).append(at + len(line))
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


def parsed_comments(path: str, language: str, lines: list[str], shift: int) -> list[tuple[int, int]] | None:
    """Where ast-grep finds the comments of `path` in its `lines` joined; `shift` characters were taken off the first
    line. None when it cannot be asked.
    """
    rule = f"{{id: comment, language: {language}, rule: {{kind: comment}}}}"
    command = ["ast-grep", "scan", "--inline-rules", rule, "--json=compact", "--no-ignore", "hidden"]
    try:
        r = run([*command, "--config", empty_file(), "--", path], None)
        found = [m["range"] for m in json.loads(r.stdout)]
    except (ScanError, ValueError):
        return None
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line) + 1)

    def offset(place: dict) -> int:
        return max(starts[place["line"]] + place["column"] - (shift if not place["line"] else 0), 0)

    return sorted((offset(c["start"]), offset(c["end"])) for c in found)


def language_of(path: str) -> str:
    """The language of the file `path`, "" for one without definitions."""
    suffix = os.path.splitext(path)[1][1:] or script_suffix(path)
    return next((language for language, suffixes in EXTENSIONS.items() if suffix in suffixes.split()), "")


@functools.cache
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
    if jsx and any(markup_left_open(text[a:b]) for a, b in comments + templates):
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
        kind = number + 1 if text.startswith("/*", start) else 0
        for n in range(number, number + text.count("\n", start, end) + 1):
            held[n] = None if busy[n] else kind
    if lines[0].startswith("#!"):
        held[0] = None
    return lines, held


def indent(line: str) -> int:
    return len(line) - len(line.lstrip())


# For comment_above(), which needs no more than the line above for most definitions.
lines_of = functools.cache(read_lines)


def no_comment_above(path: str, first: int) -> bool:
    """Whether the lines alone show that comment_above() finds nothing, without reading the file for its comments."""
    language = language_of(path)
    if language not in ("python", "bash", "go", "java", "kotlin", "rust", "c", "cpp"):  # not those with `export`
        return False
    try:
        lines = lines_of(path)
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
    lines, held = comment_map(path)
    if first > len(lines):  # not read, or changed
        return first, first, ""
    bare, language = first, language_of(path)
    if language in ("javascript", "typescript", "tsx"):
        while first > 1 and EXPORT.match(lines[first - 2]):
            first -= 1
    blocks: list[list[int]] = []  # the first and last line and the kind of each comment block, the nearest first
    n = first - 1
    while n and (kind := held[n - 1]) is not None:
        if kind >= 0:
            # A Python comment indented further is in the body of the definition above, as ast-grep counts it.
            if language == "python" and indent(lines[n - 1]) > indent(lines[first - 1]):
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


# (path, first printed line) of a definition -> the line that says which of its comment is not printed.
NOT_PRINTED: dict[tuple[str, int], str] = {}


def with_comment(span: tuple[str, int, int]) -> tuple[str, int, int]:
    """`span` from the comment above it on, as far as that is printed."""
    path, first, last = span
    _, printed, note = comment_above(path, first)
    if note:
        NOT_PRINTED[path, printed] = note
    return path, printed, last


def holds(definition: Def, line: int) -> bool:
    """Whether `line` is in `definition` or in the comment above it."""
    if line > definition.last:
        return False
    return definition.first <= line or comment_above(definition.path, definition.first)[0] <= line


def around(line: int, defs: list[Def], lines: list[str]) -> tuple[tuple[int, int], list[str]] | str:
    """The first and last line to print for `line` and the lines to say after them, or why there is none.

    `defs` are the file's functions, classes, types and macros.
    """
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
    text = lines[inner.line - 1]
    head, after = CLASS_HEAD.search(text[: inner.column]), text[inner.column + len(inner.name) :]
    # `struct name make(void)` is a function.
    is_class = CLASS_VALUE.match(after) or (head and not (head[1] in ("struct", "union") and after.startswith("(")))
    first = with_comment((inner.path, inner.first, inner.last))[1]
    if not is_class or inner.last - inner.first < CLASS_LINES:
        return (first, inner.last), []
    members: list[Def] = []
    for d in defs:  # sorted: what holds another comes first
        inside = (d.line, d.column) > (inner.line, inner.column) and inner.first <= d.first and d.last <= inner.last
        if inside and not any(m.first <= d.first and d.last <= m.last for m in members):
            members.append(d)
    if not members:
        return (first, inner.last), []
    header = range(inner.line, min(inner.line + 10, inner.last) + 1)
    end = next((n for n in header if lines[n - 1].rstrip().endswith(("{", ":"))), inner.line)
    tail = [f"readdef: {inner.name} runs to line {inner.last}, too long to print around a line; its members:"]
    return (first, end), tail + [f"{d.path}:{d.first} {d.name}" for d in members]


def name_command(d: Def, defs: list[Def], lines: list[str]) -> list[str]:
    """The command that prints exactly the definition `d`: by name, with its containers where the bare name would
    print more of the file, or as FILE:LINE when no name form prints it alone. `defs` and `lines` are its file's."""
    same = [x for x in defs if x.name == d.name]
    if same == [d]:
        return [d.name, d.path]
    suffix = os.path.splitext(d.path)[1][1:]
    code = masked("\n".join(lines), literal_of(d.path))[1] if suffix == "rs" or suffix in C_SUFFIXES else []
    chains = [
        (x, [part for part in containers(x, defs, lines, code) if part not in ("prototype", "this")]) for x in same
    ]
    chain = next(c for x, c in chains if x == d)
    for k in range(1, len(chain) + 1):
        wanted = chain[-k:]
        if all(x == d or not is_in(wanted, c) for x, c in chains):
            name = ".".join([*wanted, d.name])
            if os.path.splitext(name)[1][1:] in PATH_SUFFIXES:  # a container named like a suffix: use ::
                name = "::".join([*wanted, d.name])
            return [name, d.path]
    return [f"{d.path}:{d.line}"]  # no name form prints it alone, as with overloads


def runs(functions: list[Def], a: int, last: int, defs: list[Def], lines: list[str]) -> list[str]:
    """A line for the innermost of `functions` that the lines `a` to `last` begin inside, past the line of its name,
    and one for the innermost that they end inside; each cut definition gets a tip with the command that prints
    exactly it. `defs` and `lines` are its file's, for the name the command uses.
    """
    cut = ([d for d in functions if d.line < a <= d.last], [d for d in functions if d.first <= last < d.last])
    inner = [min(held, key=lambda d: (d.last - d.first, -d.first, -d.line, -d.column)) for held in cut if held]
    for d in inner:
        tip(5, "readdef " + " ".join(quoted(c) for c in name_command(d, defs, lines)))
    return [f"readdef: {d.name} runs from {d.first} to {d.last}" for d in inner]


def range_blocks(
    asked: list[tuple[str, int, int]], extra: Iterable[tuple[str, int, int]] = (), single: bool = False
) -> tuple[dict[tuple[str, int, int], list[str]], list[str], bool, list[tuple[str, int, int]]] | None:
    """The blocks of the FILE:A-B in `asked`, B 0 for the last line and -1 for a range that runs to the end of the
    file or, with a negative A, starts -A lines before it, with what to say after each, ranges of one file that
    overlap as one; a line for each that starts past the end, whether a file could not be read, and `asked` with
    those ranges resolved to line numbers. `extra` are ranges not asked for, around a FILE:LINE in a file that is
    not parsed. `single` says the call asks for this one range alone. None when ast-grep fails.
    """
    ranges: dict[str, list[tuple[str, int, int]]] = {}
    for path, a, b in [*asked, *extra]:
        ranges.setdefault(os.path.realpath(path), []).append((path, a, b))
    lines: dict[str, list[str]] = {}
    counts: dict[str, int] = {}
    failed = False
    for of_file in ranges.values():
        path = of_file[0][0]
        try:
            text = read_lines(path)
        except (OSError, MemoryError) as e:
            print(f"readdef: cannot read {path}: {cannot_read(e)}")
            failed = True
            continue
        if any("\0" in line for line in text):
            print(f"readdef: not searched: {path} (binary file)")
            failed = True
            continue
        lines[path] = text
        counts[os.path.realpath(path)] = len(text)
    resolved = []
    for path, a, b in asked:
        if b == -1 and os.path.realpath(path) in counts:
            count = counts[os.path.realpath(path)]
            resolved.append((path, a if a > 0 else max(count + a + 1, 1), 0))
        else:
            resolved.append((path, a, b))  # unreadable or binary: said above, no block comes of it
    ranges = {}
    for path, a, b in [*resolved, *extra]:
        ranges.setdefault(os.path.realpath(path), []).append((path, a, b))
    found = functions_in(list(lines))
    if found is None:
        return None
    functions, _, cut, defs, skipped = found
    # A large code file printed whole is better outlined first, but only when ast-grep searched it and found a
    # definition: else --outline fails.
    for path, a, b in resolved:
        if a == 1 and b == 0 and defs.get(path) and len(lines[path]) > LINES and path not in skipped:
            tip(6, "readdef " + " ".join(quoted(c) for c in ("--outline", path)))
    # A range that is exactly one definition is better asked for by its name; with several asks a single name
    # would leave the others out, and a range that is the whole file needs no name, so only a single proper
    # subrange asked alone gets the tip.
    if single and len(asked) == 1:
        for path, a, b in asked:
            if 0 < b < len(lines.get(path, ())):
                for d in functions.get(path, []):
                    if with_comment((path, d.first, d.last)) == (path, a, b):
                        # The command must print this one definition, not every definition of its name.
                        command = name_command(d, defs.get(path, []), lines[path])
                        tip(8, "readdef " + " ".join(quoted(c) for c in command))
                        break
    blocks: dict[tuple[str, int, int], list[str]] = {}
    missing: list[str] = []
    for of_file in ranges.values():
        path = of_file[0][0]
        if path not in lines:
            continue
        count = len(lines[path])
        merged: list[tuple[int, int, list[str]]] = []  # first, last, notes
        for _, a, b in sorted(of_file, key=lambda asked: asked[1:]):
            if a > count:
                missing.append(f"readdef: {path} has {count} lines, no line {a}")
                continue
            notes = [f"readdef: {path} has {count} lines"] if b > count else []
            last = min(b or count, count)
            unfinished = [d for d in functions.get(path, []) if a <= d.line and d.first <= last < d.last]
            if unfinished:
                d = max(unfinished, key=lambda d: d.last)
                if d.last - a < LINES:
                    last = d.last
            merged.append((a, last, notes))
        merged.sort(key=lambda block: block[:2])
        at = 0
        while at < len(merged):
            a, last, notes = merged[at]
            at += 1
            while at < len(merged) and merged[at][0] <= last:
                last, notes = max(last, merged[at][1]), notes + merged[at][2]
                at += 1
            blocks[path, a, last] = list(
                dict.fromkeys(notes + runs(functions.get(path, []), a, last, defs.get(path, []), lines[path]))
            )
    return blocks, missing, failed or cut, resolved


def locate(
    locations: list[tuple[str, int, int | None]],
) -> tuple[dict[tuple[str, int, int], list[str]], list[str], bool, set, set] | None:
    """The blocks of the lines and ranges asked for with what to say after each, a line for each without one, whether
    a file could not be searched, definitions()'s doubtful ends, and the blocks that are ranges. None when ast-grep
    fails.
    """
    # Each path as not_stdin() spells it: outline() keys its definitions by the spelling given here, while
    # one_spelling() gives the matches the spelling not_stdin() makes of their files, so a spelling that
    # not_stdin() rewrites — a backslash on Windows, a leading # — would make the two differ.
    locations = [(not_stdin(path), a, b) for path, a, b in locations]
    blocks: dict[tuple[str, int, int], list[str]] = {}
    missing: list[str] = []
    failed = False
    doubt: set[tuple[str, int, int]] = set()
    # path -> definitions, lines, None when it cannot be read, not searched
    files: dict[str, tuple[list[Def], list[str] | None, bool]] = {}
    unparsed: list[tuple[str, int, int, int]] = []  # path, line, and the lines printed around it
    outside: list[tuple[str, int, str]] = []  # path, line, what around() said: tried for a statement below
    for path, line, last in locations:
        if last is not None:
            continue
        if path.lower().endswith(MARKDOWN):
            try:
                count, section = len(read_lines(path)), section_at(path, line)
            except (OSError, MemoryError) as e:
                print(f"readdef: cannot read {path}: {cannot_read(e)}")
                failed = True
                continue
            if not 1 <= line <= count:
                missing.append(f"readdef: {path} has {count} lines, no line {line}")
            elif section is None:
                missing.append(f"readdef: {path}:{line} is in no section")
            else:
                blocks[section[0]] = section[1]
            continue
        if path not in files:
            outlined = outline([path])
            if outlined is None:
                return None
            by_path, cut, skipped, _, unsure = outlined
            doubt |= unsure
            try:
                files[path] = by_path[path], read_lines(path), cut or bool(skipped)
            except (OSError, MemoryError) as e:
                print(f"readdef: cannot read {path}: {cannot_read(e)}")
                files[path] = [], None, True
        defs, lines, unsearched = files[path]
        failed |= unsearched
        if lines is None:
            continue
        if not 1 <= line <= len(lines):
            missing.append(f"readdef: {path} has {len(lines)} lines, no line {line}")
            continue
        if unsearched and not defs:
            # range_blocks() says so for a binary file.
            if not language_of(path):
                unparsed.append((path, line, max(line - NEAR, 1), min(line + NEAR, len(lines))))
            continue
        block = around(line, defs, lines)
        if isinstance(block, str):
            outside.append((path, line, block))
        else:
            blocks[(path, *block[0])] = []
            if block[1]:
                MEMBERS[os.path.realpath(path), *block[0]] = block[1]
    # A line outside any definition prints the top-level statement around it, where the parser gives one
    # (TOP_LEVEL); a language not in TOP_LEVEL keeps the line around() gave.
    if outside:
        by_file = sorted({path for path, _, _ in outside if language_of(path) in TOP_LEVEL})
        stmts = statements_in(by_file) if by_file else {}
        for path, line, said in outside:
            span = statement_at(stmts.get(path, []), line) if stmts else None
            if span is None:
                missing.append(f"readdef: {path}:{line} {said}")
            else:
                blocks[(path, span[0], span[1])] = []
    asked = [(path, line, last) for path, line, last in locations if last is not None]
    ranged = range_blocks(asked, [(path, a, b) for path, _, a, b in unparsed], single=len(locations) == 1)
    if ranged is None:
        return None
    noted: set[tuple[str, int, int]] = set()
    cut = dict.fromkeys(ranged[0])  # the blocks that no FILE:A-B asked for: their long lines are cut
    for path, a, b in ranged[3]:  # asked, with the ranges that run to or from the end resolved
        for span in [span for span in cut if os.path.realpath(span[0]) == os.path.realpath(path)]:
            if span[1] <= (b or span[2]) and a <= span[2]:
                del cut[span]
    for path, line, _, _ in unparsed:
        for span, said in ranged[0].items():  # none for a binary file
            inside = os.path.realpath(span[0]) == os.path.realpath(path) and span[1] <= line <= span[2]
            if inside and span not in noted:
                said.append(f"readdef: {path}:{line} is not parsed: these are the lines around it")
                noted.add(span)
    CUT_BLOCKS.update(span for span in cut if span in noted)
    for span, said in ranged[0].items():  # both what the line and what the range say
        blocks[span] = list(dict.fromkeys(blocks.get(span, []) + said))
    return blocks, missing + ranged[1], failed or ranged[2], doubt, set(ranged[0])


# (real path, first line, last line) of the header of a long class -> the list of its members, printed after the
# header and kept apart from what is said of the block.
MEMBERS: dict[tuple[str, int, int], list[str]] = {}
# The blocks of a FILE:LINE in a file that is not parsed: each of their lines is cut to CUT characters.
CUT_BLOCKS: set[tuple[str, int, int]] = set()
# A source in the output: where it starts in it, where its lines start and where it ends, its file and its first and
# last line, where the list of members after its lines ends, 0 without one, and what is said of it above and below
# the lines, as it is said without them.
# `guess`: --near printed it, and it was not asked for.
Source = namedtuple(
    "Source", "start body end path first last members above below excerpt binary guess", defaults=(False,)
)
SOURCES: list[Source] = []
# Where in the output a line that names a place starts -> its file, first and last line, and a count. A line of -e's
# hits has the same first and last line and the count 1, a definition listed without its source the count 0; a line that
# counts hits has no lines, only their number; the heading over the hit lines of a block not printed has neither.
HITS: dict[int, tuple[str, int, int, int]] = {}
# Where in the output a printed line with bytes that are not UTF-8 starts -> its file and line number.
REPLACED: dict[int, tuple[str, int]] = {}
SPANS = 10  # of the lines with replaced characters, at most these many runs are named
SUBHEADINGS = 10  # of a longer list, these many are said for a section that the cap cuts or leaves out


def line_spans(numbers: Iterable[int], spans: Iterable[tuple[int, int]] = ()) -> list[tuple[int, int]]:
    """The first and last line of each run of neighbours in `numbers` and in the runs `spans`."""
    found: list[tuple[int, int]] = []
    for a, b in sorted([*spans, *((n, n) for n in numbers)]):
        if found and a <= found[-1][1] + 1:
            found[-1] = found[-1][0], max(found[-1][1], b)
        else:
            found.append((a, b))
    return found


def seen_line(path: str, number: int, text: str) -> None:
    """Note in REPLACED that line `number` of `path`, which is printed next as `text`, has bytes that are not UTF-8."""
    if shown(text) != text:
        REPLACED[sys.stdout.tell()] = path, number


def note_of(path: str, spans: list[tuple[int, int]], count: int | None = None) -> str:
    """The line that says that characters are replaced in the lines `spans` of `path`. With `count`, the number of
    those lines, `spans` needs to hold only the first SPANS runs.
    """
    lines = ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in spans[:SPANS])
    if count is None:
        count = sum(b - a + 1 for a, b in spans)
    if more := count - sum(b - a + 1 for a, b in spans[:SPANS]):
        lines += f" and {more} more"
    return f"readdef: not UTF-8: {path}, replaced characters in lines {lines}\n"


def replaced_note() -> str:
    """For each file in REPLACED, a line that says in which of its lines characters are replaced."""
    files: dict[str, list[int]] = {}
    for path, number in REPLACED.values():
        files.setdefault(path, []).append(number)
    return "".join(note_of(path, line_spans(numbers)) for path, numbers in files.items())


def note_growth(noted: dict[str, tuple[list, int]], starts: Iterable[int]) -> tuple[int, dict[str, set[int]]]:
    """How many characters the note of replaced characters grows when the lines that start at `starts` of the output
    are printed too, and the numbers of those of them with replaced characters by file, for note_added(). `noted`
    has, by file, the runs of the lines that are printed and how many lines these are.
    """
    added: dict[str, set[int]] = {}
    for path, number in (REPLACED[at] for at in starts if at in REPLACED):
        added.setdefault(path, set()).add(number)
    grown = 0
    # Not all runs are gone through: that would take quadratic time for a block with many such lines.
    for path, numbers in added.items():
        spans, count = noted.get(path, ([], 0))
        # The first SPANS runs then are made of these: each new line joins at most two runs into one.
        head = line_spans(numbers, spans[: SPANS + len(numbers)])
        total = count + sum(not in_spans(spans, n) for n in numbers)
        grown += len(note_of(path, head, total)) - (len(note_of(path, spans, count)) if count else 0)
    return grown, added


def in_spans(spans: list[tuple[int, int]], n: int) -> bool:
    i = bisect_right(spans, (n, sys.maxsize))  # the runs before this one start at `n` or before it
    return i > 0 and n <= spans[i - 1][1]


def note_added(noted: dict[str, tuple[list, int]], added: dict[str, set[int]]) -> None:
    """Put into `noted` the lines `added`, as note_growth() gives them."""
    for path, numbers in added.items():
        spans, count = noted.get(path, ([], 0))
        for n in numbers:
            if in_spans(spans, n):
                continue
            i = bisect_right(spans, (n, sys.maxsize))
            low = i - 1 if i and spans[i - 1][1] == n - 1 else i  # the run that `n` goes on
            high = i + 1 if i < len(spans) and spans[i][0] == n + 1 else i  # past the run that goes on from `n`
            spans[low:high] = [(spans[low][0] if low < i else n, spans[i][1] if high > i else n)]
            count += 1
        noted[path] = spans, count


def unprinted(start: int, end: int) -> None:
    """Take from REPLACED the lines from `start` up to `end` of the output, which are not printed."""
    for at in [at for at in REPLACED if start <= at < end]:
        del REPLACED[at]


def print_hit(path: str, number: int, text: str, before: str = "", name: str = "") -> None:
    """One hit line: `before`, the number and the text; with `name`, the enclosing function's name after the
    number, as --call-lines prints a call that is in one."""
    HITS[sys.stdout.tell()] = path, number, number, 1
    seen_line(path, number, text)
    print(f"{before}{number}: {name}: {text}" if name else f"{before}{number}:{text}")


def alone(path: str, ref: str, tail: list[str]) -> list[str]:
    """The lines of `tail` as they are said without their block `ref` of the file `path`."""
    headings = [line for line in tail if line.startswith(f"{path}:")]  # of a Markdown section, its subheadings
    notes = [f"{ref} {line}" if line.startswith("in group ") else line for line in tail if line not in headings]
    if len(headings) > SUBHEADINGS:
        more = f"readdef: {len(headings) - SUBHEADINGS} more subheadings under {ref}"
        # shortcut: that pattern finds no underlined heading; say their lines if one is missed.
        headings[SUBHEADINGS:] = [f"{more}: rg -n '^ {{0,3}}#' -- {quoted(path)}"]
    return notes + headings


def print_blocks(
    blocks: dict[tuple[str, int, int], bool],
    tails: dict[tuple[str, int, int], list[str]],
    doubt: set,
    ranges: set | frozenset = frozenset(),
    given: tuple[str, ...] = (),
    *,
    excerpts: dict[tuple[str, int, int], list[tuple[int, int]]] | None = None,
    labels: dict[tuple[str, int, int], tuple[str, bool]] | None = None,
) -> bool:
    """Print the blocks, those of `blocks` that are True with their source; True when a file could not be read.

    A block in `ranges` gets no warning about its braces.
    A block in `doubt` gets the warning about its braces already when one of the two counts does not match.
    A block in `excerpts` is printed in part: only those runs of its lines, with `...` where lines are left out.
    With `given`, the real paths of all blocks, their files come in that order instead of by name.
    A block in `labels` has that text on its header; when True goes with it, the block was not asked for and comes
    after the others, so that a small cap leaves it out first.
    """
    failed = False
    braces: dict[str, tuple[list[str], set[int]]] = {}  # C and C++ file -> its code, the lines left out

    labels = labels or {}

    def place(block: tuple) -> tuple:
        return (
            labels.get(block[0], ("", False))[1],
            given.index(os.path.realpath(block[0][0])) if given else 0,
            block[0],
        )

    for (path, a, b), source in sorted(blocks.items(), key=place):
        label = f" ({labels[path, a, b][0]})" if (path, a, b) in labels else ""
        if not source:
            HITS[sys.stdout.tell()] = path, a, b, 0
            print(f"== {path}:{a}-{b}{label}")
            continue
        try:
            # Split on "\n" only, as ast-grep counts lines: splitlines() also splits on a form feed.
            # Kept apart from a U+FFFD of the file.
            with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
                text = f.read()
        except (OSError, MemoryError) as e:
            print(f"readdef: cannot read {path}: {cannot_read(e)}")
            failed = True
            continue
        start = sys.stdout.tell()
        runs_shown = (excerpts or {}).get((path, a, b))
        whole = f" excerpt, whole: {next_call([(path, f'{a}-{b}')])}" if runs_shown else ""
        print(f"== {path}:{a}-{b}{whole}{label}")
        above = []
        if note := NOT_PRINTED.get((path, a)):
            print(note)
            above.append(note)
        listed = MEMBERS.get((os.path.realpath(path), a, b), [])
        tail = tails.get((path, a, b), [])
        suffix = os.path.splitext(path)[1][1:]
        # A header that stands for a long class is cut on purpose.
        if not (listed or tail) and (path, a, b) not in ranges and suffix in C_SUFFIXES:
            if path not in braces:
                literal = literal_of(path)
                code = masked(text, literal)[1]
                braces[path] = code, set(left_out(code, continued(text, literal)))
            if unbalanced(*braces[path], a, b, any if (path, a, b) in doubt else all):
                why = "do not match: it may be cut short or run too long"
                print(f"readdef: the braces of this block {why}")
                above.append(f"readdef: the braces of {path}:{a}-{b} {why}")
        # A block that holds a node the grammar could not parse may be cut wrong. Not in C and C++: valid code there
        # has such nodes often, from macros and the like. A zero-width token of a missing bracket sits where the
        # grammar put it, which may be far from the mistake, so the line is named as near.
        if (path, a, b) not in ranges and suffix not in C_SUFFIXES:
            spans = SYNTAX.get(os.path.realpath(path), [])
            if near := next((first for first, last in spans if first <= b and a <= last), None):
                why = f"does not parse near line {near}: it may be cut wrong"
                print(f"readdef: the code of this block {why}")
                above.append(f"readdef: the code of {path}:{a}-{b} {why}")
        body = sys.stdout.tell()
        lines = text.split("\n")
        shown_to = a - 1
        for first, last in runs_shown or [(a, b)]:
            if a <= shown_to < first - 1:  # not before the first one, which has its number
                print("...")
            for i, t in enumerate(lines[first - 1 : last], first):
                if len(t) > CUT and (path, a, b) in CUT_BLOCKS:
                    t = f"{t[:CUT]} [cut]"
                seen_line(path, i, t)
                print(f"{i}:{t.removesuffix(chr(13))}")
            shown_to = last
        if runs_shown and shown_to < b:
            print("...")
        for t in listed:
            print(t)
        members = sys.stdout.tell() if listed else 0  # FILE:LINE prints that list again
        for t in tail:
            print(t)
        below = alone(path, f"{path}:{a}-{b}", tail)
        SOURCES.append(
            Source(
                start,
                body,
                sys.stdout.tell(),
                path,
                a,
                b,
                members,
                above,
                below,
                bool(runs_shown),
                "\0" in text,
                labels.get((path, a, b), ("", False))[1],
            )
        )
    return failed


def shown(text: str) -> str:
    """`text` as it can be printed: a file name, an argument or a source line may not be UTF-8."""
    return text.encode(errors="surrogateescape").decode(errors="replace")


def not_stdin(path: str) -> str:
    """`path` as it is given to other programs and printed: they read `-` as their input, and readdef reads an argument
    that starts with `#` as a heading. Printed with `/` on every platform, so that output is byte-identical everywhere.
    """
    path = path.replace(os.sep, "/")
    return "./" + path if path == "-" or path.startswith("#") else path


def as_argument(path: str) -> str:
    """`path` as a command argument of readdef's own: a leading `-` reads as an option and a leading `#` as a
    heading, so both get a `./` prefix. ripgrep drops a leading `./` from the paths it prints, so a spelling it
    gave can need one. Printed with `/` on every platform."""
    path = path.replace(os.sep, "/")
    return "./" + path if path[:1] in ("-", "#") else path


def missing_path(paths: list[str], *, file: bool = False) -> dict[str, str]:
    """For each of `paths` that is no file or folder, with `file` no file, the line that says so. A glob that
    matches no file says so, not that there is no such file or directory."""
    # ast-grep exits 0 for a path that does not exist or is a pipe or device, which would read as "not found".
    said = {}
    for path in paths:
        if os.path.isfile(path) or (not file and os.path.isdir(path)):
            continue
        why = f"not searched: {path} (not a {'file' if file else 'file or folder'})"
        if os.path.exists(path):
            said[path] = f"readdef: {why}"
        elif has_glob(path):
            said[path] = f"readdef: no file matches: {path}"
        else:
            said[path] = f"readdef: no such file or directory: {path}"
    return said


def json_bytes(value: dict) -> bytes:
    """A string of `rg --json`: as text, or in base64 when it is not UTF-8."""
    return value["text"].encode() if "text" in value else binascii.a2b_base64(value["bytes"])


def rg_lines(pattern: str, paths: list[str]) -> tuple[list[tuple[str, int, str]], list[str]]:
    """The path, number and text of each line under `paths` that ripgrep's regex `pattern` finds, in order, and what rg
    says it could not search. The files are those that a NAME is looked up in, without the binary ones in folders;
    each real file once, a named one as it is named.
    """
    search = ["--crlf", "--case-sensitive", "-e", pattern]
    listing = ["--files-with-matches", *search]
    folders = [path for path in paths if os.path.isdir(path)]
    listed = matching(listing, folders) if folders else []
    errors: list[str] = []

    def run(command: list[str]) -> bytes:
        r = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, check=False)
        if r.returncode == 2:  # else there are only warnings, about ignore files
            errors.extend(r.stderr.decode(errors="replace").splitlines())
        return r.stdout

    if listed is None:
        # shortcut: here ripgrep's own reading of the ignore files above a folder counts, which can differ from a
        # search for a NAME, see in_repository(); give this search the same globs if that is missed.
        out = run(["rg", "--no-config", "--null", "--hidden", "-g", "!.git", *listing, "--", *folders])
        listed = [os.fsdecode(file) for file in out.split(b"\0") if file]
    files: dict[str, str] = {}  # real path -> as it is shown
    for file in [path for path in paths if os.path.isfile(path)] + sorted(map(os.path.normpath, listed)):
        files.setdefault(os.path.realpath(file), not_stdin(file))
    found = []
    room = WINDOWS_LINE - len(pattern) if os.name == "nt" else BATCH
    for batch in batches(list(files.values()), room):
        out = run(["rg", "--no-config", "--json", "--text", *search, "--", *batch])
        try:
            records = list(map(json.loads, out.splitlines()))
        except json.JSONDecodeError as e:
            # A line that is no JSON means the tool is broken, not that the search failed: say so with the line,
            # and read no further output of it.
            errors.append(f"rg: its output is not JSON: {e.doc[:80]!r}")
            break
        for record in records:
            if record["type"] != "match":
                continue
            data = record["data"]
            text = json_bytes(data["lines"]).decode(errors="surrogateescape").rstrip("\r\n")
            if "\0" in text:
                text = "[binary line]"
            elif len(text) > CUT:
                text = f"{text[:CUT]} [cut]"
            file = os.fsdecode(json_bytes(data["path"])).replace(os.sep, "/")
            found.append((file, data["line_number"], text))
    return sorted(found), errors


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
        return re.search(rf"(?<![\w$]){word}(?![\w$])", before) is not None
    # A type, a namespace or a macro.
    words = r"(?:(?<![\w$])(?:class|interface|trait|namespace|module|object|record|enum|type)|#\s*define)\s+$"
    if re.search(words, before) or CLASS_VALUE.match(after):
        return False
    # These languages have no other definitions with a body.
    if language in ("bash", "javascript", "typescript", "tsx") or before.startswith("func"):
        return True
    if not after.strip() and definition.line < len(lines):  # the parameters start on the next line
        after = lines[definition.line]
    return re.match(r"\s*(<[^()]*>)?\s*\(", after) is not None


def functions_in(
    paths: list[str],
) -> tuple[dict[str, list[Def]], set, bool, dict[str, list[Def]], set[str]] | None:
    """The functions and methods of each of `paths` that may have some, read by one ast-grep run, definitions()'s
    doubtful ends, whether the second search of C and C++ failed, all the definitions of each file (for the name
    a tip uses), and the files ast-grep did not search. None when ast-grep fails.
    """
    known = [path for path in paths if has_definitions(path)]
    unsearched = "not searched for definitions"
    for path in paths:
        if path not in known and language_of(path):
            print(f"readdef: {unsearched}: {path} (file name is not UTF-8)")
    nothing: tuple = ({}, False, set(), set(), set())  # without a file, ast-grep would read the current folder
    outlined = outline(known, what=unsearched) if known else nothing
    if outlined is None:
        return None
    defs, cut, skipped, _, doubt = outlined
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
    and C++ failed, and all the definitions of each file (for telling a hit in a class from one outside every
    definition). None when ast-grep fails.
    """
    numbers: dict[str, list[int]] = {}
    for path, number, _ in hits:
        numbers.setdefault(path, []).append(number)
    found = functions_in(list(numbers))
    if found is None:
        return None
    functions, doubt, cut, defs, _ = found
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


def sections_around(
    hits: list[tuple[str, int, str]],
) -> tuple[dict[tuple[str, int], tuple[str, int, int]], dict[tuple[str, int, int], str]]:
    """For each of `hits` in a Markdown file, by its path and line, the section to print: from the heading above it to
    the next one, or the text above the first heading. Then the heading line of each section, "" for that text.
    """
    numbers: dict[str, list[int]] = {}
    for path, number, _ in hits:
        if path.lower().endswith(MARKDOWN):
            numbers.setdefault(path, []).append(number)
    inner: dict[tuple[str, int], tuple[str, int, int]] = {}
    names: dict[tuple[str, int, int], str] = {}
    for path, in_file in numbers.items():
        try:
            lines = md_lines(path)
        except OSError:
            continue
        headings = [(0, 0, ""), *md_headings(lines)]  # the first one stands for the text above the headings
        for number in in_file:
            i = max(i for i, (n, _, _) in enumerate(headings) if n < number)
            span = md_section(path, lines, headings, i)[0]
            if number <= span[2]:  # not a blank line at its end
                inner[path, number] = span
                names[span] = lines[span[1] - 1].strip() if i else ""
    return inner, names


def excerpts_of(
    hits: list[tuple[str, int, str]],
    blocks: set[tuple[str, int, int]],
    heads: dict[tuple[str, int, int], tuple[int, int]],
) -> dict[tuple[str, int, int], list[tuple[int, int]]]:
    """For each of `blocks` that is long compared with what `hits` need of it: the runs of its lines to print. Every
    hit in the block is in one, and so are the first lines or the heading of it and of each block of `heads` inside it.
    """
    numbers: dict[str, list[int]] = {}
    for path, number, _ in hits:  # sorted
        numbers.setdefault(path, []).append(number)
    found = {}
    for path, a, b in blocks:
        inside = [head for span, head in heads.items() if span[0] == path and a <= span[1] and span[2] <= b]
        if not inside:  # not read
            continue
        in_file = numbers[path]
        near = in_file[bisect_left(in_file, a) : bisect_right(in_file, b)]
        wanted = [*inside, *((max(n - CONTEXT, a), min(n + CONTEXT, b)) for n in near)]
        runs_shown: list[tuple[int, int]] = []
        for first, last in sorted(wanted):
            if runs_shown and first <= runs_shown[-1][1] + 2:  # `...` would take the room of the one line between
                runs_shown[-1] = runs_shown[-1][0], max(runs_shown[-1][1], last)
            else:
                runs_shown.append((first, last))
        if b - a + 1 - sum(last - first + 1 for first, last in runs_shown) >= SAVED:
            found[path, a, b] = runs_shown
    return found


def printed_lines(
    span: tuple[str, int, int], excerpts: dict[tuple[str, int, int], list[tuple[int, int]]]
) -> list[tuple[str, int, int]]:
    return [(span[0], a, b) for a, b in excerpts.get(span, [span[1:]])]


def heads_of(names: dict[tuple[str, int, int], str], lines_of_names: dict) -> dict:
    """For each block of `names`, the first and last line of its heading, which starts on the section's first line, or
    of the HEADER lines from the one that `lines_of_names` has for a function.
    """
    files: dict[str, list[str]] = {}
    heads = {}
    for span, name in names.items():
        path, a, b = span
        section = path.lower().endswith(MARKDOWN)
        try:
            if path not in files:
                lines = md_lines(path) if section else read_lines(path)
                # FILE:A-B does not print a binary file, so its blocks are printed whole here: without lines.
                files[path] = [] if any("\0" in line for line in lines) else lines
        except OSError:
            continue  # print_blocks() says so
        if not (lines := files[path]):
            continue
        if section:
            underlined = bool(name) and a < b and SETEXT.match(lines[a].rstrip())
            heads[span] = a, a + 1 if underlined else a
        else:
            line = lines_of_names[span]
            heads[span] = line, min(line + HEADER - 1, b)
    return heads


def has_nul(path: str) -> bool:
    """Whether the file has a NUL byte; False when it cannot be read."""
    try:
        with open(path, "rb") as f:
            return any(b"\0" in part for part in iter(lambda: f.read(1 << 20), b""))
    except (OSError, MemoryError):
        return False


def print_listed(
    hits: list[tuple[str, int, str]],
    inner: dict[tuple[str, int], tuple[str, int, int]],
    names: dict[tuple[str, int, int], str],
    doubt: set,
    what: str,
    *,
    excerpts: dict[tuple[str, int, int], list[tuple[int, int]]],
) -> bool:
    """The first LISTED of `hits` by their function, method or section, which `what` names: whole or in `excerpts`,
    the smallest chosen first, while they fit in LINES, else its hit lines. Then the others counted per file. True when
    a file could not be read.
    """
    listed = hits[:LISTED]
    spans = sorted({inner[hit[:2]] for hit in listed if hit[:2] in inner})
    lines = [(path, number, number) for path, number, _ in listed]
    size = {span: total_lines(printed_lines(span, excerpts)) for span in spans}
    whole: set = set()
    for span in sorted(spans, key=lambda s: (size[s], s)):
        with_it = [*lines, *printed_lines(span, excerpts)]
        if total_lines(with_it) <= LINES:
            lines = with_it
            whole.add(span)
    if without := len(set(spans) - whole):
        binary = functools.cache(has_nul)
        unread = [span for span in spans if span not in whole and binary(span[0])]  # FILE:A-B refuses these
        how = "; read one as FILE:A-B" if len(unread) < without else ""
        print(f"readdef: {what} with only their hit lines: {without} of {len(spans)}{how}")
        for span in unread:
            print(f"readdef: {span[0]}:{span[1]}-{span[2]} {binary_lines(*span)}")
    for path, number, text in listed:  # before the blocks, as in main()
        if (path, number) not in inner:
            print_hit(path, number, text, f"{path}:")
    failed = False
    # The warning about code that does not parse, for the blocks printed whole here alone.
    error_spans(sorted({span[0] for span in whole if os.path.splitext(span[0])[1][1:] not in C_SUFFIXES}))
    for span in spans:
        if span in whole:
            failed |= print_blocks({span: True}, {}, doubt, excerpts=excerpts)
            continue
        HITS[sys.stdout.tell()] = span[0], 0, 0, 0
        print(f"== {span[0]}:{span[1]}-{span[2]} {names[span]}".rstrip())
        for path, number, text in listed:
            if inner.get((path, number)) == span:
                print_hit(path, number, text)
    rest = [hit for hit in hits[LISTED:] if not any(hit[0] == p and a <= hit[1] <= b for p, a, b in whole)]
    if not rest:
        return failed
    counts = sorted(Counter(path for path, _, _ in rest).items(), key=lambda item: (-item[1], item[0]))
    print(f"readdef: hits left out: {len(rest)}, in {len(counts)} files")
    for path, count in counts[:LISTED]:
        HITS[sys.stdout.tell()] = path, 0, 0, count
        print(f"{path}: {count} hits")
    if more := counts[LISTED:]:
        print(f"readdef: more hits: {sum(count for _, count in more)}, in {len(more)} files")
    return failed


def pattern_refused(pattern: str) -> str:
    """Why `pattern` cannot be searched for, as a line to print, or ""."""
    # `-` reads the pattern's input from stdin, which is DEVNULL: os.devnull is `nul` on Windows, which rg
    # cannot open as a file.
    command = ["rg", "--no-config", "--crlf", "-e", pattern, "-"]
    try:
        r = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    except (OSError, MemoryError):
        return ""  # cannot tell: no refusal line; the search itself says what fails
    if r.returncode != 2:
        return ""
    said = r.stderr.decode(errors="replace").split("\n")
    why = next((line for line in said if line.startswith("error: ")), said[0])
    return f"readdef: bad pattern: {why.removeprefix('error: ').removeprefix('rg: ')}"


def asked_lines(args: list[str]) -> tuple[list[str], dict[str, tuple[str, list[str], list[tuple[int, int]]]]]:
    """The paths among `args`, and for each file of a FILE:A-B among them, by its real path: the file, the arguments
    that name it and their first and last lines, a range that runs to the end or starts from it resolved by the
    file's count of lines. An argument that exists as it is written is a path. Globs are expanded first; here every
    argument is a path or a FILE:A-B, never a name.
    """
    paths: list[str] = []
    files: dict[str, tuple[str, list[str], list[tuple[int, int]]]] = {}
    for arg in expand_glob_args(args, keep_names=False):
        m = None if os.path.exists(arg) else LOCATION.fullmatch(arg)
        if not (m and os.path.isfile(m[1])):
            paths.append(not_stdin(arg))
            continue
        path = not_stdin(m[1])
        _, given, spans = files.setdefault(os.path.realpath(path), (path, [], []))
        given.append(arg)
        count: int | None = None
        for line, last in spots_of(m[2]):
            if last == -1:  # to the end of the file, or the last -line lines
                if count is None:
                    try:
                        count = len(read_lines(path))
                    except OSError:
                        count = 0  # rg says what cannot be read; no hit falls in the range then
                spans.append((line if line > 0 else max(count + line + 1, 1), count))
            else:
                spans.append((line, last or line))
    return paths, files


def hits_in_lines(
    hits: list[tuple[str, int, str]], files: dict[str, tuple[str, list[str], list[tuple[int, int]]]]
) -> tuple[list[tuple[str, int, str]], list[str]]:
    """Those of `hits` that are in the lines asked for of their file, or in a file of which no lines are asked; then
    a line for each file of asked_lines() that has hits, but none in its lines.
    """
    real = {path: os.path.realpath(path) for path in {hit[0] for hit in hits}}
    kept = [
        hit for hit in hits if real[hit[0]] not in files or any(a <= hit[1] <= b for a, b in files[real[hit[0]]][2])
    ]
    total, found = Counter(real[hit[0]] for hit in hits), {real[hit[0]] for hit in kept}
    said = [
        f"readdef: no hit in {', '.join(given)}; hits elsewhere in the file: {total[file]}"
        for file, (_, given, _) in files.items()
        if total[file] and file not in found
    ]
    return kept, said


def present(
    hits: list[tuple[str, int, str]], failed: bool, *, sections: bool = True, bare: str = "", statements: bool = True
) -> int:
    """Print the innermost function or method around each of `hits`, whole or in part, and each hit in none as
    path:line:text; with `sections`, a hit in no function prints the Markdown section around it instead. With
    `statements`, a hit outside every definition prints the top-level statement around it, where the parser gives
    one. `failed` says whether something went wrong before. The exit code: 2 when something failed, else 0. `bare`
    is a bare name to look up by name instead, tipped when every block printed here has that name."""
    # More hit lines than LINES cannot fit with their source: then only the files of those listed are read.
    read = hits[:LISTED] if len(hits) > LINES else hits
    found = functions_around(read)
    if found is None:
        return 2
    inner, names, at, doubt, more, all_defs = found
    failed |= more
    what = "functions"
    if sections and not inner:  # code goes before a heading, as for a NAME
        (inner, names), what = sections_around(read), "sections"
    blocks = set(inner.values())
    others = [hit for hit in hits if hit[:2] not in inner]
    # A hit outside any function prints the top-level statement around it, where the parser gives one (TOP_LEVEL);
    # Markdown keeps the section behaviour above, a language not in TOP_LEVEL the hit line, and a hit inside a
    # class or another definition but no function keeps the hit line too, as before. Only a hit in `read` may get
    # a statement: `functions_around` read only those, so for a later hit there is no all_defs entry to tell a hit
    # inside a class from one outside every definition, and reading more files than the listed hits needs is slow.
    if others and statements:
        read_keys = {hit[:2] for hit in read}
        classified: list[tuple[tuple[str, int, str], bool]] = []
        by_file: dict[str, list[int]] = {}
        for hit in others:
            path, number, _ = hit
            candidate = (
                (path, number) in read_keys
                and not path.lower().endswith(MARKDOWN)
                and language_of(path) in TOP_LEVEL
                and not any(holds(d, number) for d in all_defs.get(path, []))
            )
            classified.append((hit, candidate))
            if candidate:
                by_file.setdefault(path, []).append(number)
        stmts = statements_in(list(by_file)) if by_file else {}
        kept = []
        for hit, candidate in classified:
            if not candidate:
                kept.append(hit)
                continue
            path, number, _ = hit
            span = statement_at(stmts.get(path, []), number) if stmts else None
            if span is None:
                kept.append(hit)
                continue
            block = (path, span[0], span[1])
            inner[(path, number)] = block
            blocks.add(block)
            names.setdefault(block, "")
            at.setdefault(block, block[1])
        others = kept
    # A bare name is better asked for by name only when the search found nothing but its own definition. The
    # command names the files the blocks came from: this call just searched them, so it cannot fail on a file
    # a name lookup cannot search, and it prints the same definitions.
    if bare and not others and blocks and all(names.get(span) == bare for span in blocks):
        files = sorted({as_argument(span[0]) for span in blocks})
        tip(4, "readdef " + " ".join(quoted(c) for c in (bare, *files)))
    excerpts = excerpts_of(hits, blocks, heads_of(names, at))
    printed = [run for span in blocks for run in printed_lines(span, excerpts)]
    if total_lines([*printed, *((path, n, n) for path, n, _ in others)]) <= LINES:
        for path, number, text in others:  # before the blocks, as in main()
            print_hit(path, number, text, f"{path}:")
        error_spans(sorted({path for path, _, _ in blocks if os.path.splitext(path)[1][1:] not in C_SUFFIXES}))
        failed |= print_blocks(dict.fromkeys(blocks, True), {}, doubt, excerpts=excerpts)
    else:
        failed |= print_listed(hits, inner, names, doubt, what, excerpts=excerpts)
    return 2 if failed else 0


def pattern_search(argv: list[str]) -> int:
    """`readdef -e PATTERN [PATH...] [FILE:A-B...]`: print the function or method around each line that PATTERN
    finds, or when no line is in one, the section around each line in a Markdown file.
    """
    at = argv.index("-e")
    args = argv[:at] + argv[at + 2 :]
    try:
        if "--near" in args:
            raise BadUse("readdef: --near does not go with -e")
        if at + 1 == len(argv) or "-e" in args:
            raise BadUse(USAGE)
        paths, files = asked_lines(args or ["."])
    except BadUse as e:
        print(e)
        return 2
    pattern = argv[at + 1]
    gone = missing_path(paths)
    paths = [path for path in paths if path not in gone]
    whole = {os.path.realpath(path) for path in paths if os.path.isfile(path)}
    files = {file: asked for file, asked in files.items() if file not in whole}
    paths += [path for path, _, _ in files.values()]
    for line in list(gone.values())[: None if paths else 1]:
        print(line)
    if not paths:
        return 2
    if why := pattern_refused(pattern):
        print(why)
        return 2
    try:
        hits, errors = rg_lines(pattern, paths)
    except MemoryError:
        print("readdef: ran out of memory reading the search's output")
        return 2
    for error in errors:
        print(f"readdef: not searched: {error.removeprefix('rg: ')}")
    hits, elsewhere = hits_in_lines(hits, files) if files else (hits, [])
    for line in elsewhere:
        print(line)
    if not hits:
        if not elsewhere:
            print(f"readdef: no hit: {pattern}")
            # A plain name the pattern holds may be misspelled: say what a name lookup suggests for it.
            for name, hint in not_found_hints(plain_names(pattern), paths).items():
                print(f"readdef: not found: {name}; {hint}")
        return 2 if errors or gone else 1
    # A pattern that is a bare defined name is better asked for by name.
    return present(hits, bool(errors or gone), bare=pattern if IDENT.fullmatch(pattern) else "")


def call_hits(matches: list[dict]) -> tuple[list[tuple[str, int, str]], set[str]]:
    """The (path, line, text) of each call in `matches`, sorted, one per line of a file, the text cut as rg_lines()
    cuts it, and the names that were called. A call of several lines counts on its first line; two calls on one line
    give one hit, as one line of ripgrep output would.
    """
    lines: dict[str, list[str] | None] = {}
    hits: dict[tuple[str, int], str] = {}
    called: set[str] = set()
    for m in matches:
        # $N is the callee's name node; a Java constructor's type is one node, also qualified, so its last part counts.
        if node := m.get("metaVariables", {}).get("single", {}).get("N"):
            called.add(node["text"].rsplit(".", 1)[-1])
        path, number = m["file"], m["range"]["start"]["line"] + 1
        if (path, number) in hits:
            continue
        if path not in lines:
            try:
                lines[path] = read_lines(path)
            except OSError:
                lines[path] = None
        source = lines[path]
        text = source[number - 1].removesuffix("\r") if source and number <= len(source) else ""
        if "\0" in text:
            text = "[binary line]"
        elif len(text) > CUT:
            text = f"{text[:CUT]} [cut]"
        hits[path, number] = text
    return [(path, number, text) for (path, number), text in sorted(hits.items())], called


def callers(argv: list[str], *, lines: bool = False) -> int:
    """`readdef --callers NAME[,NAME...] [PATH...]` (experimental): print the function or method around each
    call whose callee's last name is one of NAME, whole or in part, and a call in no function as path:line:text.
    With `lines`, `readdef --call-lines NAME[,NAME...] [PATH...]` prints one line per call instead, and nothing
    around them: path:line: name: text, with the name of the innermost function or method that holds the call, or
    the bare path:line:text when no function holds it. Exit 0 when every NAME has a call, 1 when one has none, 2
    on bad use or a search that failed.
    """
    if argv[:1] in (["-h"], ["--help"]):
        print(USAGE)
        return 0
    mode = "--call-lines" if lines else "--callers"
    names: list[str] = []
    rest: list[str] = []
    try:
        for arg in argv:
            if arg[:1] == "-":
                # A known option used here is bad use; an unknown one gets the one line with the command without it.
                raise BadUse(USAGE if arg in MODES or arg == "--agents" else unknown_option(arg, [mode, *argv]))
            parts = [part for part in re.split(r"[,\s]+", arg) if part]
            pathlike = (
                arg in (".", "..") or "/" in arg or os.sep in arg or os.path.splitext(arg)[1][1:] in PATH_SUFFIXES
            )
            # After the first name, a word that exists is a path: `--callers parse src`.
            pathlike = pathlike or (bool(names) and os.path.lexists(arg))
            if not rest and parts and not pathlike and all(IDENT.fullmatch(part) for part in parts):
                names += parts
            elif (
                not rest
                and not pathlike
                and not os.path.lexists(arg)
                and all(IDENT.fullmatch(part) for part in SEPARATOR.split(arg))
            ):
                last = SEPARATOR.split(arg)[-1]
                raise BadUse(f"readdef: {mode} matches the last name only: give {last}, not {arg}")
            else:
                rest.append(arg)
        if not names:
            # No name was given, or every argument was a path: one line with an example, not the whole usage.
            raise BadUse(USAGE if not argv else f"readdef: {mode} needs a NAME, e.g. readdef {mode} target a.py")
        names = list(dict.fromkeys(names))
        paths, files = asked_lines(rest or ["."])
    except BadUse as e:
        print(e)
        return 2
    gone = missing_path(paths)
    paths = [path for path in paths if path not in gone]
    whole = {os.path.realpath(path) for path in paths if os.path.isfile(path)}
    files = {file: asked for file, asked in files.items() if file not in whole}
    paths += [path for path, _, _ in files.values()]
    for line in list(gone.values())[: None if paths else 1]:
        print(line)
    if not paths:
        return 2
    folders = [path for path in paths if os.path.isdir(path)]
    candidates = with_names(names, folders) if folders else []
    if candidates is None:
        targets = paths + scripts_under(folders, names)
    else:
        targets = [path for path in paths if os.path.isfile(path)] + candidates
    languages = None if folders else languages_of(targets)
    searched = search(targets, call_rules(names, languages=languages), names, noun="call")
    if searched is None:
        return 2
    matches, stderr, lost, cleaned, cut = searched
    # Only the matches of the call rules count: a #define that the second read of C and C++ reports is no call.
    matches = [m for m in matches + cleaned if m.get("ruleId", "").endswith("-call")]
    found = {m["file"] for m in matches}  # spelled as in ast-grep's status lines
    one_spelling(matches, paths)
    unwalked = [
        path for path in candidates or [] if os.path.splitext(path)[1][1:] not in WALKED and not script_suffix(path)
    ]
    failed = cut or bool(report_unsearched(stderr, paths, found, unwalked, lost))
    hits, called = call_hits(matches)
    hits, elsewhere = hits_in_lines(hits, files) if files else (hits, [])
    for line in elsewhere:
        print(line)
    missing = [name for name in names if name not in called]
    if lines:
        # One line per call, with the name of the innermost function or method that holds it, as --callers chooses
        # it; a call in no function, at module or class level or in a field initializer, keeps the bare
        # path:line:text. A NAME with no call gets --callers' line, with what a name lookup suggests for it when
        # it has no definition.
        said = not_found_hints(missing, paths) if missing else {}
        for name in missing:
            print(f"readdef: no call found: {name}" + (f"; {said[name]}" if name in said else ""))
        enclosing = innermost_defs(hits) if hits else None
        if hits and enclosing is None:  # as present() answers when the search for functions fails
            return 2
        defs, _, more, _ = enclosing or ({}, set(), False, {})
        failed |= more
        for path, number, text in hits:
            d = defs.get((path, number))
            print_hit(path, number, text, f"{path}:", d.name if d else "")
    else:
        for name in missing:
            print(f"readdef: no call found: {name}")
        if hits:
            failed |= present(hits, failed, sections=False, statements=False) == 2
    # Without a hit every NAME is missing, so the exit code is 1 then, as for a name that is not found.
    return 2 if failed else 1 if missing else 0


def quoted(arg: str) -> str:
    """`arg` as a shell takes it, on one line: one that is not UTF-8, which would be printed with U+FFFD, or that
    holds control characters such as a newline, as `$'...'` with escapes."""
    if shown(arg) == arg:
        if any(ord(c) < 32 or ord(c) == 127 for c in arg):
            return (
                "$'"
                + "".join(
                    f"\\{ord(c):03o}"
                    if ord(c) < 32 or ord(c) == 127
                    else "\\\\"
                    if c == "\\"
                    else "\\'"
                    if c == "'"
                    else c
                    for c in arg
                )
                + "'"
            )
        import shlex  # noqa: PLC0415 - here: only a long output needs it

        word = shlex.quote(arg)
        return f"'{word}'" if word.startswith("=") else word  # zsh expands a bare leading `=`
    raw = arg.encode(errors="surrogateescape")
    return "$'" + "".join(chr(b) if 32 <= b < 127 and b not in b"'\\" else f"\\{b:03o}" for b in raw) + "'"


def next_call(refs: list[tuple[str, str]]) -> str:
    """The arguments of a call that prints `refs`, each a file and its line or lines."""
    files: dict[str, list[str]] = {}
    for path, lines in refs:
        files.setdefault(path, []).append(lines)
    return " ".join(quoted(f"{path}:{','.join(lines)}") for path, lines in files.items())


def ref(source: Source) -> tuple[str, str]:
    # A long class with its members is what FILE:LINE prints, not FILE:A-B.
    return source.path, f"{source.first}" if source.members else f"{source.first}-{source.last}"


def binary_lines(path: str, first: int, last: int) -> str:
    """What is said of lines that are not printed of a file with a NUL byte, which FILE:A-B takes as binary."""
    # Printed with / on every platform, as not_stdin() spells a path; os.path.join would give ".\" on Windows.
    file = quoted("./" + path if path.startswith("-") else path)  # sed reads a leading "-" as an option
    return f"not printed, and the file has a NUL byte: read them with sed -n '{first},{last}p' {file}"


def said_once(notes: Iterable[str]) -> str:
    return "".join(f"{note}\n" for note in dict.fromkeys(notes))


def notes_of(sources: list[Source]) -> list[str]:
    return [note for s in sources for note in (*s.above, *s.below)]


def not_printed(cap: int, sources: list[Source]) -> str:
    """What is said of the sources that are not printed, then the line that names them, or ""."""
    # shortcut: what is said of them is never cut, so very many notes pass a small cap; count them there if met.
    if not sources:
        return ""
    said = [f"readdef: over {cap} characters; {binary_lines(s.path, s.first, s.last)}" for s in sources if s.binary]
    if refs := [ref(s) for s in sources if not s.binary]:
        said.append(f"readdef: over {cap} characters; not printed, read next: {next_call(refs)}")
    return said_once(notes_of(sources)) + "".join(f"{line}\n" for line in said)


def hits_left(hits: list[tuple[str, int, int, int]], room: int, cap: int) -> str:
    """The line that names the places of HITS in `hits`, which are not printed: their lines as arguments for the next
    call, and with their number the files whose lines do not fit in `room` or are not known.
    """
    # shortcut: every such file is named, so a small cap can be passed; group them by folder if that is met.
    lines: dict[str, list[int]] = {}
    held: Counter = Counter()  # path -> how many of `hits` its `lines` are of
    counts: Counter = Counter()
    for path, first, last, count in hits:
        counts[path] += 0 if first else count
        if first:
            lines.setdefault(path, []).extend(range(first, last + 1))
            held[path] += 1
    # One call has hit lines (-e) or definitions listed without their source (a NAME), never both.
    listed = any(first and not count for _, first, _, count in hits)
    what, number = ("definitions", "definitions") if listed else ("hit lines", "hits")
    said = [f"readdef: over {cap} characters; {what} not printed"]
    room -= len(said[0]) + len("; read next: ")  # the fixed words of the line
    places: list[str] = []
    for path, numbers in lines.items():
        place = next_call([(path, ",".join(f"{a}-{b}" for a, b in line_spans(numbers)))])
        if len(place) < room:
            places.append(place)
            room -= len(place) + 1
        else:
            counts[path] += held[path]
    if places:
        said.append(f"read next: {' '.join(places)}")
    if rest := [f"{path} ({count})" for path, count in counts.items() if count]:
        said.append(f"number of {number} in: {', '.join(rest)}")
    return "; ".join(said) + "\n"


def shortened(messages: list[str], starts: list[int], room: int, cap: int, noted: dict) -> tuple[list[str], str]:
    """`messages`, which start at `starts` in the output, in at most `room` characters, in whole lines, those of
    readdef before any other such as hit lines; then the lines that name the hits and count the other lines that are
    left out. `room` also holds the note of the lines kept with replaced characters; `noted` gets their runs.
    """
    lines = [
        (i, m[0], HITS.get(start + m.start()), start + m.start())
        for i, (start, message) in enumerate(zip(starts, messages, strict=True))
        for m in re.finditer(r"[^\n]*\n|[^\n]+", message)
    ]
    cost, added = note_growth(noted, [at for _, _, _, at in lines])
    if sum(map(len, messages)) + cost <= room:
        note_added(noted, added)
        return messages, ""
    room -= 100  # the line that counts
    hits = [hit for _, _, hit, _ in lines if hit]
    # For the line that names the places, at most half.
    named = min(len(hits_left(hits, sys.maxsize, cap)), max(room // 2, 0)) if hits else 0
    room -= named
    kept = set()
    full = False  # then no later hit line goes in: none stands under the heading of another block
    for n in sorted(range(len(lines)), key=lambda n: (not lines[n][1].startswith("readdef: "), n)):
        _, line, hit, at = lines[n]
        cost, added = note_growth(noted, (at,))
        if len(line) + cost <= room and not (hit and full):
            kept.add(n)
            room -= len(line) + cost
            note_added(noted, added)
        elif hit:
            full = True
    said = [
        "".join(line for n, (i, line, _, _) in enumerate(lines) if i == at and n in kept) for at in range(len(messages))
    ]
    left = [hit for n, (_, _, hit, _) in enumerate(lines) if n not in kept]
    for n, (_, _, _, at) in enumerate(lines):
        if n not in kept:
            REPLACED.pop(at, None)
    gone = [hit for hit in left if hit and (hit[1] or hit[3])]
    others = left.count(None)
    last = f"readdef: over {cap} characters; lines of messages left out: {others}\n" if others else ""
    if gone:
        last += hits_left(gone, named, cap)  # it names the next call, so nothing of these lines follows it
    return said, last


def line_of(printed: list[str]) -> int:
    """The number of the last line of a file among `printed`, lines of an excerpt; 0 without one."""
    return next((int(line.partition(":")[0]) for line in reversed(printed) if line != "..."), 0)


def cut_source(text: str, source: Source, others: list[Source], cap: int, room: int, *, noted: dict) -> tuple[str, str]:
    """The start of `source`, as many of its lines as fit in `room` with their note of replaced characters, and at
    least one, so that each next call gets further; and the line that says what is not printed. `noted` as in
    shortened().
    """
    head = text[source.start : source.body]
    count = source.last - source.first + 1  # the lines of the file; a list of members may follow them
    lines = text[source.body : source.members or source.end].split("\n")[:-1]
    if source.excerpt:  # lines of the file and `...`; nothing follows them
        count = len(lines)
    if not source.members:
        del lines[count:]  # what follows them is said as `below`
    notes = said_once([*source.below, *notes_of(others)])
    room -= len(head) + len(notes)
    everything = [source, *others]
    room -= len(next_call([ref(s) for s in everything])) + 120  # and the other words of that line
    room -= sum(len(binary_lines(s.path, s.first, s.last)) for s in everything if s.binary)
    if source.members:
        room -= len(source.path) + 60  # the words that name the whole class
    n, at = 0, source.body
    # The number of the file's line in the printed line `i`, and of the last one before it.
    number = (lambda i: line_of(lines[: i + 1])) if source.excerpt else (lambda i: source.first + i)
    while n < len(lines):
        cost, added = note_growth(noted, (at,))
        if len(lines[n]) + cost >= room:
            break
        room -= len(lines[n]) + 1 + cost
        note_added(noted, added)
        at += len(lines[n]) + 1
        n += 1
    what = []
    if not n:
        room -= note_growth(noted, (at,))[0]  # the first line is printed all the same, with its note
        limit = max(room, cap // 2, 80)  # so that a very small cap leaves its number and short lines
        if len(lines[0]) >= limit:
            what.append(f"line {number(0)} is cut")
            lines[0] = f"{lines[0][: max(limit - 7, 0)]} [cut]"
        n = 1
    unprinted(source.body + sum(len(line) + 1 for line in lines[:n]), source.end)  # only a cut first line is longer
    if shown(lines[0]) == lines[0]:  # the cut can take the replaced characters
        REPLACED.pop(source.body, None)
    refs = [ref(s) for s in others if not s.binary]
    unread = [binary_lines(s.path, s.first, s.last) for s in others if s.binary]
    if n < count:
        what.append(f"cut after line {number(n - 1)}")
        # A plain range prints every line, so it starts at the first one that is not printed here.
        shown_lines = [line.partition(":")[0] for line in lines[:n]]
        missed = next((i for i, at in enumerate(shown_lines) if at != str(source.first + i)), n)
        if source.binary:
            unread.insert(0, binary_lines(source.path, source.first + missed, source.last))
        else:
            refs.insert(0, (source.path, f"{source.first + missed}-{source.last}"))
    what += unread
    after = max(n, count + 1)  # past the lines of the file and the line that heads a list of members
    if len(lines) > after:  # only such a list goes on there
        end = lines[count].partition(" runs to line ")[2].partition(",")[0]  # the class's last line, see around()
        whole = next_call([(source.path, f"{source.first}-{end}")])
        what.append(f"lines of the list of members left out: {len(lines) - after}, of the class {whole}")
    if refs:
        what.append(f"not printed, read next: {next_call(refs)}")
    said = "; ".join([f"readdef: over {cap} characters", *what]) + "\n" if what else ""
    return head + "".join(f"{line}\n" for line in lines[:n]), notes + said


def capped(text: str, sources: list[Source], cap: int) -> str:
    """`text`, the output of a call, in at most `cap` characters: its messages, and each of its `sources` that fits
    whole in the room they leave, in their order. What is said of the others follows, and a last line names them. When
    none fits, the first is cut. replaced_note() is of the lines that are printed.
    """
    note = replaced_note()
    if len(text) + len(note) <= cap:
        return text + note
    # path -> the runs of its printed lines with replaced characters, and how many lines these are
    noted: dict[str, tuple[list, int]] = {}
    ends = [0, *(s.end for s in sources)]
    messages = [text[a:b] for a, b in zip(ends, [*(s.start for s in sources), len(text)], strict=True)]
    # The sources get at least half, and a very small cap still shows the first messages.
    least = max(cap // 2, 500)
    messages, rest = shortened(messages, ends, max(cap - sum(s.end - s.start for s in sources), least), cap, noted)
    room = cap - sum(map(len, messages)) - len(rest) - sum(len(note_of(path, *of)) for path, of in noted.items())
    printed = [""] * len(sources)
    left: list[Source] = []
    short = False  # a block that was asked for is left out: then no guess takes its room
    starts = sorted(REPLACED)
    for i, source in enumerate(sources):
        cost, added = note_growth(noted, starts[bisect_left(starts, source.body) : bisect_left(starts, source.end)])
        size = source.end - source.start + cost
        if not (short and source.guess) and size + len(not_printed(cap, left + sources[i + 1 :])) <= room:
            printed[i] = text[source.start : source.end]
            room -= size
            note_added(noted, added)
        else:
            left.append(source)
            short = short or not source.guess
    said = not_printed(cap, left)
    if sources and not any(printed):
        printed[0], said = cut_source(text, sources[0], sources[1:], cap, room, noted=noted)
    for source, block in zip(sources, printed, strict=True):
        if not block:  # not unprinted(), which goes through all of REPLACED, here for each source
            for at in starts[bisect_left(starts, source.start) : bisect_left(starts, source.end)]:
                del REPLACED[at]
    output = "".join(a + b for a, b in zip(messages, [*printed, ""], strict=True))
    return output + replaced_note() + rest + said  # the note first: the next call stays the last line


def refused_range(locations: list[tuple[str, int, int | None]]) -> str:
    """The one line printed when ranges are refused (READDEF_RANGES=0, a test-only switch): the better command for
    the first range — the definition around its first line, by name, or the whole file when it has no definitions.
    Nothing else is printed and the exit code is 2."""
    for path, a, b in locations:
        if b in (None, 0):
            continue
        try:
            count = len(read_lines(path))
        except OSError:
            count = 0
        first = a if a > 0 else max(count + a + 1, 1)
        name = ""
        if language_of(path):
            with contextlib.redirect_stdout(io.StringIO()):  # a hint must not add lines of its own
                outlined = outline([path])
            if outlined is not None:
                holding = [d for d in outlined[0].get(path, []) if d.first <= first <= d.last]
                if holding:
                    name = min(holding, key=lambda d: (d.last - d.first, -d.first)).name
        command = [name, path] if name else [path]
        return "readdef: ranges are refused (READDEF_RANGES=0); use: readdef " + " ".join(quoted(c) for c in command)
    return USAGE


def reads_whole(path: str) -> bool:
    """Whether `path` can be printed whole: it can be read, is not empty, and holds no NUL byte, which
    range_blocks() calls a binary file and refuses. Read in chunks, so a large file costs no large memory."""
    try:
        with open(path, "rb") as f:
            while chunk := f.read(1 << 20):
                if b"\x00" in chunk:
                    return False
            return f.tell() > 0
    except (OSError, MemoryError):
        return False


def main(argv: list[str]) -> int:
    near = "--near" in argv
    argv = [arg for arg in argv if arg != "--near"]  # before the rest is read, which depends on an argument's place
    try:
        requests, headings, paths, locations, files, folders = arguments(argv)
        if os.environ.get("READDEF_RANGES") == "0" and any(b not in (None, 0) for _, _, b in locations):
            raise BadUse(refused_range(locations))  # test-only switch: a range is not printed
    except BadUse as e:
        print(e)
        return 0 if argv[:1] in (["-h"], ["--help"]) else 2
    gone = missing_path(paths)
    if not requests and not headings:
        # Without a name, a folder's files are printed whole, as a named file is, hidden ones too and gitignored
        # ones not; a folder that holds no files is said, as a path that is not there is.
        here = [path for path in paths if os.path.isdir(path)]
        for path in here:
            found = sorted(file_list([path]))
            if found:
                locations += [(file, 1, 0) for file in found]
            else:
                gone[path] = f"readdef: {path} is a folder with no files to print"
        paths = [path for path in paths if path not in here]
    unread = missing_path([location[0] for location in locations], file=True)
    for location in locations:
        if os.path.isdir(location[0]):
            unread[location[0]] = (
                f"readdef: {location[0]} is a folder: give a NAME to search it, or FILE:LINE of a file in it"
            )
    said = [*gone.values(), *unread.values()]
    left = [path for path in paths if path not in gone]
    locations = [location for location in locations if location[0] not in unread]
    # Nothing is left to do, or every PATH for the names is wrong: they are not looked up in the current folder instead.
    if said and not left and (not locations or (paths and (requests or headings))):
        print(said[0])
        return 2
    for line in said:
        print(line)
    paths = left or ["."]
    blocks: dict[tuple[str, int, int], bool] = {}
    tails: dict[tuple[str, int, int], list[str]] = {}
    missing: list[str] = []
    failed = False
    doubt: set[tuple[str, int, int]] = set()
    labels: dict[tuple[str, int, int], tuple[str, bool]] = {}
    fixes: dict[str, str] = {}
    if requests or headings:
        looked_up = lookup(requests, headings, paths, left, near=near, file_of=files, folder_of=folders)
        if looked_up is None:
            return 2
        blocks, tails, missing, failed, doubt, labels, fallen, fixes = looked_up
        # A name not found prints the file or folder it names whole, when readdef does not parse the file's type.
        for request in fallen:
            if request in files:
                locations.append((files[request], 1, 0))
            elif request in folders:
                found = sorted(file_list([folders[request]]))
                if found:
                    locations += [(file, 1, 0) for file in found]
                else:
                    missing.append(f"readdef: {folders[request]} is a folder with no files to print")
        for request in files:
            if request in fallen:
                # The file was printed whole while other places were given: offer the -e command for that text.
                if left:
                    tip(3, "readdef " + " ".join(quoted(c) for c in ("-e", re.escape(request), *left)))
                continue
            # The name is both a definition and a file: name the file, which ./-always means — but only when
            # reading it whole would succeed, or the tip suggests a command that fails.
            if reads_whole(files[request]):
                tip(2, f"readdef {quoted('./' + files[request])}")
    located = locate(locations)
    if located is None:
        return 2
    # Only when the corrected command finds all that was asked: each line that says what is missing is of a fixed name.
    if fixes and len(fixes) == len(missing) and not located[1]:
        tip(1, corrected_command(argv, headings, fixes))
    # One block once, also when the line and the name reach its file under two spellings.
    spelled = {(os.path.realpath(path), a, b): (path, a, b) for path, a, b in blocks}
    for (path, a, b), tail in located[0].items():
        key = spelled.setdefault((os.path.realpath(path), a, b), (path, a, b))
        blocks[key] = True
        tails[key] = list(dict.fromkeys(tails.get(key, []) + tail))  # both what the name and what the range say
    # Before the blocks: the end of a long output is what a caller cuts off.
    for line in missing + located[1]:
        print(line)
    # The files printed whole come in the order given, unless a name or heading is asked too: then the blocks come
    # in their own order and `given` stays empty, or a block of a file not in it would fail given.index().
    whole = any(last == 0 for _, _, last in locations) and not (requests or headings)
    given = tuple(os.path.realpath(path) for path, _, _ in locations) if whole else ()
    # The warning about code that does not parse, for the blocks printed here alone: one extra run over their files.
    error_spans(
        sorted(
            {
                path
                for (path, a, b), source in blocks.items()
                if source and (path, a, b) not in located[4] and os.path.splitext(path)[1][1:] not in C_SUFFIXES
            }
        )
    )
    failed |= (
        bool(said) | located[2] | print_blocks(blocks, tails, doubt | located[3], located[4], given, labels=labels)
    )
    if failed:
        return 2
    return 1 if missing or located[1] else 0


ALIASES = {
    "--grep": "-e",
    "--around": "-e",
    "--containing": "-e",
    "--list": "--outline",
    "--signatures": "--outline",
    "--calls": "--callers",
}


def aliases(argv: list[str]) -> tuple[list[str], str]:
    """`argv` with the quiet spellings replaced by the command they mean, and a line to print for a bad one ("" when
    all are good): --grep/--around/--containing for -e, --list/--signatures for --outline, --calls for --callers, and
    --head N, --tail N, --last N, --from N as FILE:1-N, FILE:-N and FILE:N- of each file named. The word right
    after -e, or an alias of it, is the text searched for and stays as it is."""
    out: list[str] = []
    texts: set[int] = set()  # where in `out` such a text is
    ranges: list[tuple[str, str]] = []  # the option and the spot it makes of a file
    i = 0
    while i < len(argv):
        arg = argv[i]
        if ALIASES.get(arg, arg) == "-e":
            out.append("-e")
            if i + 1 < len(argv):
                i += 1
                texts.add(len(out))
                out.append(argv[i])
        elif arg in ALIASES:
            out.append(ALIASES[arg])
        elif arg in ("--head", "--tail", "--last", "--from"):
            n = argv[i + 1] if i + 1 < len(argv) else ""
            if not (n.isascii() and n.isdigit() and len(n) <= 18 and int(n)):
                return argv, f"readdef: {arg} needs a positive line number"
            spot = {"--head": f"1-{n}", "--tail": f"-{n}", "--last": f"-{n}", "--from": f"{n}-"}[arg]
            ranges.append((arg, spot))
            i += 1
        else:
            out.append(arg)
        i += 1
    if ranges:
        files = [j for j, a in enumerate(out) if j not in texts and os.path.isfile(a) and not LOCATION.fullmatch(a)]
        if not files:
            return argv, f"readdef: {ranges[0][0]} needs a file to take lines from"
        for j in files:
            out[j] = f"{out[j]}:{','.join(spot for _, spot in ranges)}"
    if out != argv:
        tip(7, "readdef " + " ".join(quoted(a) for a in out))
    return out, ""


def answer(argv: list[str]) -> int:
    """pattern_search() or main() for `argv`, with what it prints held to READDEF_MAX_CHARS characters."""
    value = os.environ.get("READDEF_MAX_CHARS", str(MAX_CHARS))
    # int() refuses thousands of digits, and no output has that many characters.
    if not (value.isascii() and value.isdigit() and len(value) <= 18 and int(value)):
        print(f"readdef: READDEF_MAX_CHARS is not a positive integer: {value!r}")
        return 2
    if argv[:1] not in (["-h"], ["--help"]) and not shutil.which("rg"):
        print("readdef: needs ripgrep (rg), which is not found on PATH")
        return 2
    argv, line = aliases(argv)
    if line:
        print(line)
        return 2
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            # Right after -e it is the text to search for. With -e elsewhere, outlined() reports the bad use.
            if any(arg == "--outline" and before != "-e" for before, arg in zip(["", *argv], argv, strict=False)):
                code = outlined([arg for arg in argv if arg != "--outline"])
            elif any(arg == "--callers" and before != "-e" for before, arg in zip(["", *argv], argv, strict=False)):
                code = callers([arg for arg in argv if arg != "--callers"])
            elif any(arg == "--call-lines" and before != "-e" for before, arg in zip(["", *argv], argv, strict=False)):
                code = callers([arg for arg in argv if arg != "--call-lines"], lines=True)
            else:
                code = (pattern_search if "-e" in argv and argv[0] not in ("-h", "--help") else main)(argv)
            # No tip follows a failed call: next to a line that says what went wrong, a second command
            # would only confuse, and the tip was noted before the failure was known.
            # The command a quiet spelling means (7) exits as this call did, so it is offered only after exit 0.
            tips = [t for t in TIPS if code == 0 or t[0] != 7]
            if code != 2 and tips and os.environ.get("READDEF_HINTS") != "0":
                print(f"tip: {min(tips, key=lambda t: t[0])[1]}")
            return code
    finally:  # also what was printed before a signal or an error
        if sys.stdout is not None:  # a caller may have closed it
            # Here alone: a file name, an argument or a source line that is not UTF-8 cannot be printed as it is.
            sys.stdout.write(shown(capped(out.getvalue(), SOURCES, int(value))))


def cli() -> None:
    """What the start file readdef calls: main() for the command line, then the end of the process."""
    if sys.platform == "win32":
        # Windows' stdout and stderr default to a legacy encoding such as cp1252, which cannot encode the
        # Unicode that a source line or a file name may hold; UTF-8 with replacement prints every character.
        # newline="\n" keeps print() from translating to \r\n, so that output is byte-identical everywhere.
        for stream in (sys.stdout, sys.stderr):
            if stream is not None and hasattr(stream, "reconfigure"):
                with contextlib.suppress(OSError, ValueError):
                    stream.reconfigure(encoding="utf-8", errors="replace", newline="\n")
    for number in STOPPED:  # what the caller has set to be ignored, as nohup does, stays ignored
        if signal.getsignal(number) != signal.SIG_IGN:
            signal.signal(number, stop)
    try:
        argv = sys.argv[1:]
        if argv == ["--agents"]:
            print(AGENTS)
            code = 0
        else:
            code = answer(argv)
        if sys.stdout is None:  # a caller has closed it
            raise OSError(errno.EBADF, os.strerror(errno.EBADF))
        sys.stdout.flush()
    except OSError as e:  # a full disk or a closed pipe; 1 would read as not found
        # `readdef X | head` ends by the signal, without a traceback. Only here, after the temporary folder is gone.
        remove_empty_file()
        if isinstance(e, BrokenPipeError) and hasattr(signal, "SIGPIPE"):  # absent on Windows
            signal.signal(signal.SIGPIPE, signal.SIG_DFL)
            os.kill(os.getpid(), signal.SIGPIPE)
        code = 2
        with contextlib.suppress(OSError):
            print(f"readdef: the output is not complete: {e.strerror or e}", file=sys.stderr, flush=True)
    # Without Python's shutdown, which takes longer than some searches: nothing is left that it would have to do.
    remove_empty_file()
    os._exit(code)
