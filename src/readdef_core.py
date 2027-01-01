"""readdef NAME... [PATH...]: print the functions, methods, classes, types, constants and
variables named NAME, whole and with line numbers, from the comment above them, or their first decorator,
attribute or `template`, on, found with ast-grep's syntax tree. Local variables of functions are not results.
In C and C++ also macros, and ast-grep reads them a second time,
from a temporary copy without the preprocessor lines and macros that hide or cut a definition.

Arguments, in any order except that the first is a name even when a file or folder is called so, and a folder named
first, with a name after it, is looked up as a name too:
- NAME, or several split by spaces or commas. `Class.method`, `ns::Class::f` and `Class#method` print only what is in
  that container: an enclosing definition, a Go receiver, a Rust `impl` or `mod`, a C++ namespace or `Class::`.
  A NAME with `*` or `?` is a pattern and prints every matching definition, as in 'test_*'. A name that is no
  identifier is asked for as written: a Kotlin name in backticks, `Class.#name` or `FILE:#name` for a JavaScript
  private one, a C++ operator of punctuation, a bash name such as `my-func`. A bash name that a file, a folder or a
  glob of files also goes by is that path: ask for it as `FILE:my-func`.
- A Markdown heading: its section is printed up to the next heading, with its subheadings listed. An argument is a
  heading when it starts with `#`, or has a space and a Markdown file is named or it is no list of names. In a
  folder, headings are searched only for a heading and for a NAME without a definition in code, and for a NAME only in
  the same case: one that differs in case is named as near. A heading that nothing matches as a whole is also taken as
  the start of one, up to the end of a word, at the level of its `#`s; a NAME is too when every PATH is a Markdown
  file and no definition of it is found. The only such heading is printed, several are listed.
- A release of a Markdown changelog, by its version: `1.2.3`, `v1.2.3`, `[1.2.3]`, `Unreleased` or `[Unreleased]`,
  with or without a date or link after it. Its whole section is printed, up to the next heading of the same or a
  higher level, so subsections like `### Added` are inside it, and `--outline` gives the heading that range. Only the
  version is compared, without brackets, a leading `v` or case, as Keep a Changelog, release-please,
  conventional-changelog, towncrier's Markdown mode and GitHub's release notes write them.
- PATH: a later argument that exists, and a first one that also has a `/` or a known file suffix, so `./x` is always
  a path. A first argument that is an existing folder is a path too when a name follows it, and is looked up as a
  name as well: a real definition wins, and when none is found it stays the path, so `src parse` looks up parse
  under src, and one line says what was taken as a folder. One with a `/` or such a suffix that does not exist is
  an error: it is reported, and the other paths are searched; when no PATH exists, nothing is. A method called
  like a suffix is `Class::go`, not `Class.go`, and
  `res.json` of JavaScript is `res::json`. Without a NAME or heading, each PATH that is a file is printed whole, as
  FILE:1-<last line>. An existing file of a type readdef does not parse (no known suffix and no `#!` line that names
  a language) is a path too, even as a first argument without a `/`: one that is no valid name is a path at once,
  and one that is a valid name or `Class.method` is looked up as that first and printed whole when no definition or
  heading is found, so a real definition still wins. When all the arguments are such files, all are printed whole.
- FILE:LINE (also FILE:LINE:COL): the innermost function or class around that line, in a
  Markdown file the section. A class of more than 150 lines is printed as its header and a list of its members;
  a name of such a class gets that too, when the class does not fit the call.
  A line outside every definition prints the top-level statement around it — a multi-line import, a constant,
  a config table, __all__ and so on — where the parser gives one; a long statement is cut as a long function is.
- FILE:NAME (also FILE:Class.name, FILE:Class::name and FILE:a,b): the names are looked up in FILE alone, while
  other names are looked up in the PATHs. One FILE per argument. NAME is not spelled as a path, so REF:path at a git
  revision stays one.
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
10 lines from its name, those of the innermost function around each hit, the headers that decide whether a hit runs
(the conditions, loops, cases and `catch` around it, of an if chain only its branch, for an `else` also the `if`), and
3 lines on each side of each hit, `...` for what is between, and the FILE:A-B that prints it whole.
Above 250 printed lines together, of the functions or sections that hold the first 50 hit lines,
those with the fewest lines to print are printed while they fit and the others are listed with their hit
lines, then the left-out hits per file.
FILE:A-B (also FILE:LINE, FILE:A-, FILE:-N, FILE:A-B,C) instead of a PATH counts only the hits in those lines, unless
FILE is also given whole. With `--names` it prints one line per hit instead of the code around it: path:line: name:
text, with the name of the innermost definition that holds the hit. With no hit at all, a plain name the pattern
holds gets the line a name lookup prints for it: the defined names close to it in spelling or words.

`readdef --callers NAME[,NAME...] [PATH...]` (experimental) takes names and paths as above, and finds real call
expressions whose callee's last name is one of the names, with ast-grep, in every language below: for `a.b.c(1)`
the name is `c`, and a qualified name such as `Class.method` is taken as its last name. Names given before the
flag are looked up as definitions in the same call. It prints them as -e prints hits: the innermost function or
method around each call, whole or in
part (without the headers that decide whether it runs), and a call in no function as path:line:text, under the same
limits. It matches by name only: an alias, a call
through a variable, a dynamic call and a macro are not seen, and in bash a command name is the callee. A NAME with
no call gets one line `readdef: no call found: NAME`, with why where that can be said: the first line that refers
to it without calling it, or where it is defined.

`readdef --call-lines NAME[,NAME...] [PATH...]` (experimental) finds the same calls and prints one line per call,
and nothing around them: every call gets its line, within the size limit of one call alone. It is for listing where
a name is called, not for reading the code around each call. A call in a function or method prints as
path:line: name: text, with the name of the innermost function or method that holds it, which a name lookup finds
again; a call in no function, at module or class level or in a field initializer, keeps the bare path:line:text.
Its limit is --callers' own: it matches by the callee's last name only, so an alias or a call through a variable is
missed. A NAME with no call gets the same line as with --callers.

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
A Class.name whose name has one definition, not in Class, gets the line that names it, and that definition under a
header that says so.
A NAME that is not found gets one line: defined
names close to it in spelling or words and where the word occurs; also files with the word whose
language is not read, such as .rb or .php, and where its repository defines it. Up to 5 lines with the word in code
that is not parsed follow as path:line:text. Not when the NAME is an existing file of a type readdef does not
parse: that file is printed whole instead, as FILE:1-<last line>, and so are the files of an existing folder whose
name is not found and that no PATH scopes, with one line saying so.
FILE:LINE in a file type that is not covered prints the 5 lines on each side of that line and says that
the file is not parsed, or past its end how many lines it has.
Everything is printed on stdout, at most 24,000 characters of it: a harness may drop a longer result. Sources are
printed whole while they fit, the one that crosses that limit too when the output then stays within 29,000, and the
last line names the others as arguments for the next call; when none fits, the first is cut at the end of a line.
READDEF_MAX_CHARS sets another limit, which is not passed from about 1,000 up: below that, the lines that say what
is left out can pass it.
The quiet spellings: --grep, --around and --containing for -e,
--list and --signatures for --outline, --calls for --callers, and --head N, --tail N, --last N, --from N for
FILE:1-N, FILE:-N and FILE:N-. An option readdef does not know gets one line: the command without it when every
argument left is a real name or path, else the valid forms, not the usage. READDEF_RANGES=0 (experimental, for tests)
refuses a range: it is not printed, and one line gives the better command instead, with exit 2.
Exit 0 when the call printed something useful, a line that is no readdef: message, also when some name or
file was not found. With nothing useful printed: 1 when not found or with -e no hit, 2 on a PATH that does not
exist or is no file or folder, a named file that could not be searched or folder that could not be listed, a folder
that ast-grep got whole and crashed on, a match that cannot be read, a failed second read of C or C++, no usable
ast-grep or output that cannot be written. Bad use is 2 whatever is printed.
"""

import binascii
import contextlib
import copy
import errno
import functools
import io
import itertools
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import time
from bisect import bisect_left, bisect_right
from collections import Counter, deque, namedtuple
from collections.abc import Callable, Container, Iterable, Iterator, Sequence

if sys.platform == "linux":  # only there is the limit below set
    import resource

VERSION = "0.1.0"  # the same as in pyproject.toml
# What --version of readdef and of readdef-mcp prints.
VERSION_TEXT = (
    f"readdef {VERSION}\nCopyright (c) 2026 Luuk Visser\nBSD 3-Clause License, https://github.com/luukvisser/readdef"
)

USAGE = (
    'usage: readdef NAME... [PATH...] [FILE:LINE|FILE:A-B...]   (NAME, Class.method or "# Heading"; spaces or commas)\n'
    "without a NAME or heading, each file is printed whole, and a folder's files too\n"
    'example: readdef parse_args Config.load "## Setup" src/ app.py:42\n'
    "FILE:NAME (or FILE:a,b) looks NAME up in that file alone; one FILE per argument\n"
    "--code leaves out the comments and Python docstrings that have their lines to themselves\n"
    "a NAME with * or ? is a pattern, as in 'test_*'; a PATH with *, ? or [...] is a glob of files\n"
    "FILE A B means FILE:A-B; a folder may come first\n"
    "FILE may be REF:path at a git revision; REF:./path is relative to the current folder\n"
    "FILE:A- prints line A to the end of the file, FILE:-N the last N lines\n"
    "a release by version (1.2.3, v1.2.3, [1.2.3], Unreleased) prints its whole section in a Markdown file\n"
    "an existing file readdef does not parse is printed whole when named and no name is found\n"
    "or: readdef -e PATTERN [PATH...] [FILE:A-B...]"
    "   (the function, or Markdown section, around each line the regex finds; long ones in part)\n"
    "--near (experimental): for a name that is not found, also print the first one suggested for it (not with -e)\n"
    "or: readdef --outline (experimental) FILE...   (each file's or folder's definitions: line range and\n"
    "   signature or name only, no bodies; --names/--signatures force the style, else readdef picks)\n"
    "or: readdef --callers (experimental) NAME[,NAME...] [PATH...]\n"
    "   (the function around each call of NAME, matched by the callee's last name only)\n"
    "or: readdef --agents   (the instruction text for AGENTS.md or CLAUDE.md)\n"
    "or: readdef --version   (the version, copyright and license)"
)
# What --agents prints; docs/agents.md shows the same text.
AGENTS = """\
- **Read code with `readdef`, not with `sed -n` or line ranges.** It prints numbered definitions. \
Ask for all at once.
  - A call fits what the harness keeps: make big ones separate tool calls in one step, \
not chained with `;`.
  - Known name: `readdef NAME[,NAME...] [PATH...]`, no `rg` or other search first. A name may hold `*` and \
`?` patterns, as in `*Backchannel` or `test_*`.
  - Known text in it: `readdef -e PATTERN [PATH...]` prints the functions or Markdown sections around the hits, \
long ones in part.
  - Known line, range or file: `readdef FILE:LINE`, `readdef FILE:A-B,C-D` or `readdef FILE`.
  - A file at a git revision: readdef REF:path reads it at that revision (REF:./path from the current folder).
  - Only when you do not know the names: `readdef --outline FILE` lists each definition's signature \
with its line range, without the body; a folder lists names only, and `--names`/`--signatures` force a style. \
Outline the folders \
you need, not the root.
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
# Between a container's name and a name; not inside backticks, and `#` only after a name, so `A.#x` keeps its `#x`.
SEPARATOR = lazy(r"(?:::|\.|(?<=[\w$`])#)(?=[^`]*(?:`[^`]*`[^`]*)*$)")
# A name that can be asked for: an identifier, a Kotlin name in backticks, a JavaScript `#private` one, a C++ operator
# of punctuation.
NAME = lazy(r"`[^`\n]+`|#?(?!\d)[\w$]+|operator(?:[^\w\s,.:#`]+|\(\)|\[\])")
# A bash function name as NAME does not spell it, such as `my-func`, `x+y` or `@test`. Such a word can be a file, so
# outside FILE:NAME it is a name only when no file or folder goes by it: see valid_name().
SHELL_NAME = lazy(r"(?![-~\d])(?=[\d+@!^~-]*[^\W\d])[\w+@!^~-]+")
# What a name or name pattern of bash alone holds.
SHELL_CHARS = lazy(r"[-+@!^~]")
# The words of a list of names; backticks keep their spaces.
NAME_WORDS = lazy(r"(?:`[^`\n]*`|[^,\s`])+|`")
# FILE:LINE, FILE:LINE:COL, FILE:A-B, FILE:A- (to the end), FILE:-N (the last N lines) and several of them as
# FILE:A-B,C, also with the `:` that grep leaves behind. A spot is a line, optionally with a column or a last line;
# a last line of "" is the end of the file, and a negative line with no last line is the last -line lines.
SPOT = lazy(r"(-?\d+)(?::\d+|-(\d*))?")
LOCATION = lazy(r"(.*?[^:]):(-?\d+(?::\d+|-\d*)?(?:,-?\d+(?::\d+|-\d*)?)*):?", re.S)
# A name, or C++'s `operator()`, followed by its parameters or by the start of them: the group is the name. The
# parameters may hold parentheses one level deep and end the argument, so `f(a), g(b)` is no call. See called_name().
CALLED = lazy(
    r"((?:[A-Za-z_$][A-Za-z0-9_$]*(?:\.|::))*(?:operator\(\)|[A-Za-z_$][A-Za-z0-9_$]*))"
    r"\((?:(?:[^()]|\([^()]*\))*\)|[^()]*)"
)
# An argument with one of these, or with a `/`, is meant as a path.
PATH_SUFFIXES = frozenset(
    "py pyi js jsx mjs cjs ts tsx mts cts go rs java kt kts c h cc c++ cpp cu cxx hh hpp ino sh bash "  # noqa: SIM905
    "md markdown json yaml yml toml txt".split()
)


def slashed(path: str) -> str:
    """`path` with `/` between its parts, as readdef prints a path on every platform; Windows takes it as well."""
    return path.replace(os.sep, "/")


def normalized(path: str) -> str:
    """os.path.normpath(), slashed()."""
    return slashed(os.path.normpath(path))


# A TOML table as its header spells it, `[features]` or `[[bin]]`.
TOML_TABLE = re.compile(r"\[\[?([A-Za-z_][\w.-]*)\]\]?")


def looks_like_path(arg: str) -> bool:
    """Whether `arg` is meant as a path by its spelling alone: a dot folder, a `/`, or a known file suffix."""
    return arg in (".", "..") or "/" in arg or os.sep in arg or os.path.splitext(arg)[1][1:] in PATH_SUFFIXES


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
# The longest name, without `_`, that near_pattern() writes the close forms of: they grow with the square of the
# length, and past this they are more than Linux takes in one argument of a program.
NEAR_KEY = 200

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
        "mod_item",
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
# ast-grep leaves out the matches on the line of a comment that starts with this word and on the next one, or a whole
# file, and has no switch for that: see scan().
IGNORE_WORD = b"ast-grep-ignore"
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
RELEASE = lazy(
    r"\[?\s*(?:v)?(\d+(?:\.\d+)+(?:[-+.]?[0-9A-Za-z][0-9A-Za-z.-]*)?"
    # No `Unreleased work in API`, which names no release; `Unreleased changes` is one.
    r"|unreleased(?![0-9A-Za-z]|\s*\]?\s*(?!changes\b)[^\W\d_]))\s*\]?",
    re.I,
)
# Path characters for one ast-grep run. Windows allows 32,767 for the whole command line: there the rules, which
# grow with the names, the configuration's path, 300 for the program's path and 200 for the other arguments come off
# that. Rules longer than LONG_RULES go to ast-grep in a file, as do the patterns for ripgrep, on every platform: see
# leaving_out(). Elsewhere, larger batches start ast-grep less often.
BATCH = 100_000
WINDOWS_LINE = 32_767 - 300 - 200
LONG_RULES = 16_000
# Path characters for one rg run.
PATHS_ROOM = WINDOWS_LINE - LONG_RULES if os.name == "nt" else BATCH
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
# A name with too many definitions that can be told apart is answered without source: a line on how to narrow down
# and the places, in about this many characters.
SHORT_CHARS = 4000
# A name with no more definitions than this gets the smallest of them printed, not the short answer.
SHORT_ABOVE = 20
# How many classes of the first places are tried for the `Class.name` that a short answer gives.
OWNERS_TRIED = 3
# For what listed places are in, the files of this many are outlined at a time.
PLACE_BATCH = 60
# Where most definitions of a name are in at least this many folders side by side, as one per component or plugin, the
# folder tells them apart: the short answer asks for one, and lists this many places.
SIBLINGS = 10
SIBLING_PLACES = 5
# A harness may replace a longer result by its start and a file path: Claude Code does that above 30,000 characters.
# The default leaves room for another command in the same step.
MAX_CHARS = 24_000
# The block that crosses the limit is still finished when the output stays within this many characters, and nothing
# follows it, so that the last lines of a definition or file cost no second call. It is below the 30,000 at which
# Claude Code replaces a Bash result. An env-set READDEF_MAX_CHARS is not gone past for it, and hit lines, messages and
# the outline of a folder or glob stay within the normal limit.
OVER_CHARS = 29_000
# A name that is not found is looked for in the whole repository only when the files that hold it have at most this
# many bytes together: that keeps a miss within about 100 ms of what it costs otherwise.
# shortcut: a common name gets no place then; search it in parts if that is missed.
ELSEWHERE_BYTES = 800_000
# The one candidate of a misspelled name that is not found is printed too (only_candidates()): at most ONLY_EACH
# characters of source for one, and ONLY_TOTAL over the call; a larger one is only named. Small, so that a candidate
# that is not wanted costs little next to the call it saves when it is. The one definition of a name asked for in the
# wrong place has neither limit: it is spelled as asked.
ONLY_EACH = 2_000
ONLY_TOTAL = 4_000
# A name defined outside the given paths was asked for by name, so its definitions there are printed up to more: at
# most OUTSIDE_SHOWN of them, as many places as its not-found line names, within OUTSIDE_TOTAL characters over the
# call (outside_definitions()).
OUTSIDE_SHOWN = 3
OUTSIDE_TOTAL = 8_000
# A hit list (-e --names) is broad when it is over a BROAD_SHARE-th of the size limit and half as much again:
# left_out_hits() cuts it to about that share, as a search of one file costs less than the lines of all the others.
BROAD_SHARE = 3
# A hit list of at most this many characters is not compared with the code of the same search: the code could save
# little of it, and writing it out takes as long as the search.
SHORT_LIST = 2000
# A hit list that is cut to the length of the code names the lines of the hits left out of up to this many files.
FEW_FILES = 3
# The most characters that further requests add to the header of a block shown for several of them.
LABEL_CHARS = 200
# The searches outside the given paths are only hints, and read the whole working folder or repository: a file above
# ELSEWHERE_BYTES is not parsed, and ripgrep is stopped after this many seconds. Either leaves a line that says so.
OUTSIDE_SECONDS = 2
# shortcut: ripgrep reads no file above this in those searches and says nothing of it, so that a large data file does
# not use up OUTSIDE_SECONDS; list such files if code that large turns up.
UNREAD_BYTES = 10 * ELSEWHERE_BYTES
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
# Around the line of a FILE:LINE whose definition does not fit a call, at most this many lines on each side.
AROUND = 40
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
            "raise_statement",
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
            "using_declaration",
            "with_statement",
            "hash_bang_line",
            "html_comment",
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
            "with_statement",
            "debugger_statement",
            "empty_statement",
            "labeled_statement",
            "break_statement",
            "continue_statement",
            "return_statement",
            "throw_statement",
            "function_signature",
            "import_alias",
            "hash_bang_line",
            "html_comment",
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
            "with_statement",
            "debugger_statement",
            "empty_statement",
            "labeled_statement",
            "break_statement",
            "continue_statement",
            "return_statement",
            "throw_statement",
            "function_signature",
            "import_alias",
            "hash_bang_line",
            "html_comment",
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
            "expression_statement",
            "inner_attribute_item",
            "line_comment",
            "block_comment",
            "shebang",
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
            "local_variable_declaration",
            "module_declaration",
            "line_comment",
            "block_comment",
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
            "call_expression",
            "assignment",
            "infix_expression",
            "postfix_expression",
            "navigation_expression",
            "if_expression",
            "when_expression",
            "try_expression",
            "for_statement",
            "while_statement",
            "do_while_statement",
            "file_annotation",
            "shebang_line",
            "line_comment",
            "multiline_comment",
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
            "expression_statement",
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
            "expression_statement",
            "static_assert_declaration",
            "template_instantiation",
            "namespace_alias_definition",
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
            "c_style_for_statement",
            "compound_statement",
            "declaration_command",
            "test_command",
            "unset_command",
        ),
    ),
}
# Kinds that are a statement only in one shape, as the rule that says which.
_CONTAINING = ", ".join(f"{{kind: {k}}}" for k in CONTAINERS["typescript"])
_TS_SHAPED = (
    "{kind: expression_statement, not: {has: {kind: internal_module}}}",  # `namespace N {}` is read as one
    f"{{kind: statement_block, not: {{inside: {{any: [{_CONTAINING}]}}}}}}",  # a block, not the body of a container
)
SHAPED = {
    "rust": ("{kind: mod_item, not: {has: {field: body, regex: .}}}",),  # `mod x;`, not a container
    "typescript": _TS_SHAPED,
    "tsx": _TS_SHAPED,
}


def only_where(relation: str) -> str:
    """A rule's `inside:` as a test alone. ast-grep reports the text of every node that a relation matched, so a
    plain `inside:` of the root or of a large container puts that whole text into each match: the output then grows
    with the number of matches times the size of the file. What stands under `not:` is not reported.
    """
    return f"not: {{not: {{{relation}}}}}"


# The names a definition can have, by language, for a search of every one of them; ast-grep's regex syntax. Quotes are
# doubled for the YAML they land in.
WORD = r"[\p{L}_$][\p{L}\p{M}\p{N}_$]*"
JS_NAME = WORD + r"""|#""" + WORD + r"""|"(?:\\.|[^"\\])*"|''(?:\\.|[^''\\])*''|\[.+\]|[0-9][0-9A-Za-z_.]*"""
EVERY_NAME = {
    "kotlin": WORD + "|`[^`]+`",
    "javascript": JS_NAME,
    "typescript": JS_NAME,
    "tsx": JS_NAME,
    "bash": r"""[^\s()<>;&|$"''`=]+""",
    "cpp": WORD + r"|operator(?:\s*(?:new|delete)(?:\s*\[\])?|\(\)|\[\]|[^\w\s(][^\s(]*)",
}


# A name in a plug-in's language: whatever its fragments take, as `valid?`, `go!`, `foo'` or `foo-bar`, but not a
# dotted or quoted text. readdef does not know what the language allows.
PLUGIN_NAME = r"""[^\s.:()\[\]{},;"`''][^\s.:()\[\]{},;"`]*"""


def rules(
    names: list[str],
    *,
    variables: bool = True,
    languages: set[str] | None = None,
) -> str:
    """The rules that find `names`, [""] for every name: of `languages`, or of all; without `variables`, none for
    constants and variables. The -error rules are not emitted here: they cost every node of every file searched, so
    error_spans() runs them alone, over the few files that need them."""
    # Each name is checked against NAME or PATTERN before it lands in the YAML; name_rx() escapes it.
    wanted = "" if names == [""] else "|".join(name_rx(name) for name in names).replace("'", "''")

    def name_regex(lang: str) -> str:
        return f"^(?:r#)?({wanted or EVERY_NAME.get(lang, WORD)})$"

    named = "{field: name, matches: nm}"

    docs: list[str] = []

    def doc(lang: str, alts: list[str], *utils: str, ident: str = "") -> None:
        if (languages is None or lang in languages) and (variables or not ident.endswith("-var")):
            # `nm` is a wanted name. $N, the node that holds it, says which name and which definition a match is for.
            nm = f"nm: {{regex: '{name_regex(lang)}', pattern: {CAPTURE.get(lang, '$N')}}}"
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
    # A block declared through a macro, `rgtest!(name, |dir| { ... });`: outside every function, a name as the first
    # argument and a block at the end of the last one.
    first = "{kind: identifier, nthChild: 1, matches: nm, precedes: {regex: '^,$'}}"
    block = "{kind: token_tree, regex: '^[{]', precedes: {regex: '^[)]$'}}"
    body = f"{{kind: token_tree, regex: '^[(]', all: [{{has: {first}}}, {{has: {block}}}]}}"
    call = f"{{kind: macro_invocation, has: {body}}}"
    module = "{kind: declaration_list, inside: {kind: mod_item}}"
    outside = only_where(f"inside: {{any: [{{kind: source_file}}, {module}]}}")
    declared = [f"{{kind: expression_statement, has: {call}, {outside}}}", f"{{all: [{call}, {outside}]}}"]
    attribute = ", ".join(f"{{kind: {k}}}" for k in ("attribute_item", *rust_comments))
    stop = f"stopBy: {{not: {{any: [{attribute}]}}}}"
    alts["rust"] += [*declared, f"{{kind: attribute_item, precedes: {{any: [{', '.join(declared)}], {stop}}}}}"]
    # A constant or static in a block is a local one.
    rust_values = ("const_item", "static_item")
    local = "{not: {inside: {kind: block, stopBy: end}}}"
    rust_variables = [f"{{all: [{alt}, {local}]}}" for alt in by_name(rust_values)]
    rust_variables.append(f"{{all: [{before('attribute_item', rust_values, rust_comments)}, {local}]}}")
    # One match can report one name. So a rule for a statement that can name several matches at each name, and $S is
    # the statement, whose lines are printed.
    for k in ("field_declaration", "constant_declaration") if variables else ():
        alts["java"].append(f"{{kind: variable_declarator, has: {named}, inside: {{kind: {k}, pattern: $S}}}}")
    # A constant without a value of its own takes it from its group: the brackets of the group are matched as
    # siblings of the constant, which gives notes_for() their lines.
    top = only_where("inside: {kind: source_file}")
    go_name = "kind: identifier, matches: nm"
    # A closure that `:=` or `var` gives a name: the whole statement. A match reports one name, so each place among
    # several targets has a rule of its own.
    # shortcut: the first three targets, add places when a statement that names more closures is met.
    closures: list[list[str]] = []  # for each place
    for place in (1, 2, 3):
        value = f"{{field: value, has: {{nthChild: {place}, kind: func_literal}}}}"
        right = f"{{field: right, has: {{nthChild: {place}, kind: func_literal}}}}"
        left = f"{{field: left, has: {{nthChild: {place}, {go_name}}}}}"
        closures.append(
            [
                f"{{kind: short_var_declaration, all: [{{has: {left}}}, {{has: {right}}}]}}",
                f"{{kind: var_spec, all: [{{has: {{field: name, nthChild: {place}, {go_name}}}}}, {{has: {value}}}]}}",
            ]
        )
    spec = "kind: const_spec, pattern: $S"
    declared_at_top = only_where(f"inside: {{kind: const_declaration, {top}}}")
    brackets = 'follows: {pattern: "(", stopBy: end}, precedes: {pattern: ")", stopBy: end}'
    bare = "not: {has: {field: value, regex: .}}"
    if variables:
        alts["go"].append(f"{{{go_name}, inside: {{{spec}, {brackets}, all: [{{{bare}}}, {{{declared_at_top}}}]}}}}")
        alts["go"].append(f"{{{go_name}, inside: {{{spec}, {declared_at_top}}}}}")
        var_list = f"{{kind: var_spec_list, {only_where(f'inside: {{kind: var_declaration, {top}}}')}}}"
        in_var = only_where(f"inside: {{any: [{{kind: var_declaration, {top}}}, {var_list}]}}")
        alts["go"].append(f"{{{go_name}, inside: {{kind: var_spec, pattern: $S, {in_var}}}}}")
    for lang, a in alts.items():
        doc(lang, a)
    for place, named_there in enumerate(closures, 1):
        doc("go", named_there, ident=f"go-closure-{place}")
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
        in_scope = only_where(f"inside: {{any: [{declaration}], inside: {{matches: scope}}}}")
        # `const [a, b] =` has no name of its own.
        unnamed = "{has: {field: name, kind: array_pattern}}"
        variable = (
            f"{{kind: variable_declarator, has: {named}, "
            f"all: [{{not: {imported}}}, {{not: {unnamed}}}, {{{in_scope}}}]}}"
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
            f"kind: declaration, all: [{{{only_where(f'inside: {{any: [{scope}]}}')}}}, "
            f"{{not: {{any: [{declares}, {{inside: {{any: [{within}], stopBy: end}}}}]}}}}]"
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
    kotlin = [f"{{kind: {k}, has: {kt_name}}}" for k in KOTLIN_KINDS if k != "class_declaration"]
    # A property of the file, of an object or of a companion object, with the getter and setter on the lines below it.
    holders = "{any: [{kind: object_declaration}, {kind: companion_object}]}"
    scope = f"{{any: [{{kind: source_file}}, {{kind: class_body, inside: {holders}}}]}}"
    kt_property = (
        f"{{kind: property_declaration, has: {{kind: variable_declaration, has: {kt_name}}}, "
        f"{only_where(f'inside: {scope}')}}}"
    )
    accessors = of(("getter", "setter"))
    between = of(("getter", "setter", "line_comment", "multiline_comment"))
    after = f"{{any: [{accessors}], follows: {{all: [{kt_property}], stopBy: {{not: {{any: [{between}]}}}}}}}}"
    # A class whose primary constructor a comment or an annotation puts on the lines below its name is cut by the
    # grammar at the name, and then has neither constructor nor body; its own rule id lets spans() extend it over
    # them.
    whole = f"{{has: {{{of(('primary_constructor', 'class_body', 'enum_class_body'))}}}}}"
    kotlin.append(f"{{kind: class_declaration, has: {kt_name}, all: [{whole}]}}")
    cut = f"{{kind: class_declaration, has: {kt_name}, not: {whole}}}"
    doc("kotlin", kotlin)
    doc("kotlin", [cut], ident="kotlin-class")
    doc("kotlin", [kt_property, after], ident="kotlin-var")
    # The plug-ins' languages: their rule fragments are data, serialized by fragment().
    for lang, plugin in PLUGINS.items():
        found = by_name(plugin.by_name) + [fragment(f) for f in plugin.definitions]
        if found and plugin.definitions_preceded_by:
            found.append(preceded(found, plugin.definitions_preceded_by))
        if found:
            doc(lang, found)
        values = [fragment(f) for f in plugin.variables]
        if values and plugin.variables_preceded_by:
            values.append(preceded(values, plugin.variables_preceded_by))
        if values:
            doc(lang, values, ident=f"{lang}-var")
    return "\n---\n".join(docs)


def statement_rules(languages: set[str]) -> str:
    """The rules that find every top-level statement of `languages`: each direct child of the root node, by the kinds
    of TOP_LEVEL and the rules of SHAPED, and each direct member of a container kind of CONTAINERS, also when
    nested. The match is the statement itself, whose lines are printed whole. `inside` with `stopBy: neighbor`
    stops at the parent, so only direct children match. A container kind itself never matches, but for what SHAPED
    allows: a hit on its own opening or closing line is in no member and keeps the old behaviour. Where a grammar
    puts an intermediate node between a container and its members (INTERMEDIATE), the members are looked up through
    it. In TypeScript and TSX an `export_statement` that wraps a container is skipped too: its members inside the
    container are the statements."""
    docs = []
    for lang in sorted(languages):
        if lang not in TOP_LEVEL:
            continue
        root, kinds = TOP_LEVEL[lang]
        containers = CONTAINERS.get(lang, ())
        alts = ", ".join([*(f"{{kind: {k}}}" for k in kinds), *SHAPED.get(lang, ())])
        # Top-level statements: direct children of the root. In TypeScript and TSX an export_statement that wraps
        # a container is left out: the members inside the container are the statements, not the export around it.
        top = f"{{any: [{alts}], {only_where(f'inside: {{kind: {root}, stopBy: neighbor}}')}}}"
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
                f"rule: {{any: [{alts}], {only_where(f'inside: {{any: [{parents}], stopBy: neighbor}}')}}}}}"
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
    words = "|".join(name_rx(name) for name in names).replace("'", "''")
    root = "[{kind: translation_unit}, {kind: ERROR, not: {inside: {regex: .}}}]"
    edge = "[^0-9A-Za-z_$]"
    word = f"(^|{edge})({words})($|{edge})"
    rule = f"rule: {{any: {root}, regex: '{word}'}}}}"
    return "".join(f"\n---\n{{id: {lang}-file, language: {lang}, {rule}" for lang in ("c", "cpp"))


def call_rules(names: list[str], languages: set[str] | None = None) -> str:
    """The rules that find each call whose callee's last name is one of `names`: for every language a rule for the
    call or `new` expression whose function, constructor or type ends in a name, in the style of rules(). `languages`
    limits the rules, as there. The match is the call expression, and $N is the callee's name node.
    """
    # Each name is checked against NAME before it lands in the YAML, and is escaped.
    rx = "^(?:r#)?(?:" + "|".join(re.escape(name) for name in names).replace("'", "''") + ")$"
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
    # A JavaScript or TypeScript callee is looked for through what can stand around its name: parentheses, `!` and
    # `as`, and the operators that the TypeScript grammar puts there, which reads `await f<T>(x)`, `!f<T>(x)` and
    # `a + f<T>(x)` as calls of `await f`, `!f` and `a + f`.
    around = [
        "{kind: await_expression, has: {matches: callee}}",
        "{kind: unary_expression, has: {field: argument, matches: callee}}",
        "{kind: update_expression, has: {field: argument, matches: callee}}",
        "{kind: binary_expression, has: {field: right, matches: callee}}",
        "{kind: parenthesized_expression, has: {matches: callee}}",
    ]
    typed = ["non_null_expression", "as_expression", "satisfies_expression"]
    # TSX has no `<T>x`.
    for lang, kinds in (("javascript", []), ("typescript", [*typed, "type_assertion"]), ("tsx", typed)):
        through = around + [f"{{kind: {kind}, has: {{matches: callee}}}}" for kind in kinds]
        doc(
            lang,
            [
                "{kind: call_expression, has: {field: function, matches: callee}}",
                "{kind: new_expression, has: {field: constructor, matches: callee}}",
            ],
            f"callee: {{any: [{', '.join((plain, member, *through))}]}}",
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
            "{kind: object_creation_expression, has: {field: type, matches: created}}",
        ],
        last,
        "created: {any: [{matches: last}, {kind: generic_type, has: {matches: last}}]}",  # new Thing<>()
    )
    doc("c", [f"{{kind: call_expression, has: {{field: function, any: [{plain}, {field}]}}}}"])
    # In C++ the field of a call can also be a destructor name, whose text starts with ~, or a template method.
    field_cpp = (
        "{kind: field_expression, has: {field: field, any: [{matches: nm}, {matches: method}, " + destructor + "]}}"
    )
    # The type after `new`, which can be qualified and templated at any depth: new a::Thing<int>.
    made = (
        "made: {any: [{kind: type_identifier, matches: nm}, "
        "{kind: qualified_identifier, has: {field: name, matches: made}}, "
        "{kind: template_type, has: {field: name, matches: made}}, "
        # new struct Thing(), new class Thing()
        "{kind: struct_specifier, has: {field: name, matches: made}}, "
        "{kind: class_specifier, has: {field: name, matches: made}}]}"
    )
    doc(
        "cpp",
        [
            "{kind: call_expression, has: {field: function, any: ["
            + ", ".join((plain, field_cpp, "{matches: qualified}", "{matches: template}"))
            + "]}}",
            "{kind: new_expression, has: {field: type, matches: made}}",
        ],
        qualified,
        template,
        method,
        made,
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
    for lang, plugin in PLUGINS.items():
        if plugin.calls:
            doc(lang, [fragment(f) for f in plugin.calls])
    return "\n---\n".join(docs)


def find_program(name: str) -> str | None:
    """The full path of the program `name` in a folder of PATH, or None.

    Only an absolute entry counts, so that no file of the working folder or of a searched one runs: Windows looks for a
    bare name in the working folder before PATH, as shutil.which() does there, and a relative entry leads into the
    working folder everywhere.
    """
    if sys.platform == "win32" and os.path.splitext(name)[1].lower() not in (".exe", ".com", ".bat", ".cmd"):
        name += ".exe"  # also to a name with a dot, as readdef-1.2
    for folder in os.environ.get("PATH", os.defpath).split(os.pathsep):
        if sys.platform == "win32":
            folder = folder.strip('"')  # an entry may be written in quotes there
        path = os.path.join(folder, name)
        if os.path.isabs(folder) and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def program(name: str) -> str:
    """find_program() for one that is to be started: FileNotFoundError when there is none."""
    if path := find_program(name):
        return path
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), name)


def rg_before_12() -> bool:
    """Whether rg says that it is older than 12.0."""
    command = [program("rg"), "--version"]
    try:
        r = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=10)
    except (OSError, MemoryError, subprocess.TimeoutExpired):
        return False  # the search itself says what fails
    version = re.match(rb"ripgrep (\d+)\.", r.stdout)
    return version is not None and int(version[1]) < 12


def since_12(flag: str) -> tuple[str, ...]:
    """`flag`, which ripgrep takes from 12.0 on, as arguments; none for an older rg, which then reads no .gitignore
    outside a repository (--no-require-git) and searches words more slowly (--no-unicode).
    """
    return () if CALL.rg_before_12() else (flag,)


def ripgrep(
    args: list[str],
    cwd: str | None = None,
    until: float | None = None,
    unreadable: set[str] | None = None,
    errors: list[str] | None = None,
) -> list[str] | None:
    """The files that `rg --hidden ARGS` lists, without what is in .git; None when it cannot tell, or has not ended
    at the time.monotonic() `until`. A name that is not UTF-8 is listed as Python spells such a name. With
    `unreadable`, a run whose only errors are refused permissions is complete without what it was refused, and the
    paths of that are added to the set. With `errors`, for a listing that is printed, what rg listed is given however
    it ended, and its lines on what it could not list are added to `errors`, for --files its warnings too; the last
    one says why when it could not run or ended with nothing listed.
    """
    command = ["--no-config", "--null", "--hidden", "-g", "!.git", *args]
    timeout = None if until is None else max(until - time.monotonic(), 0.001)
    try:
        # stdin: rg reads it for a folder called "-".
        r = subprocess.run(
            [program("rg"), *command],
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
    except (OSError, MemoryError, subprocess.TimeoutExpired) as e:
        if errors is not None:
            errors.append(f"cannot run rg: {getattr(e, 'strerror', None) or type(e).__name__}")
        return None
    if errors is not None:
        if r.returncode == 2 or args[:1] == ["--files"]:  # else there are only warnings, about ignore files
            said = r.stderr.decode(errors="replace").splitlines()
            said = [line.removeprefix("rg: ") for line in said if line.strip()]
            # An error that is not about a file or folder, with nothing listed: rg did not search, as when it
            # refuses an argument. Its first line says why, and the last line given here is the one for that.
            if r.returncode == 2 and not r.stdout and said and not any("(os error " in line for line in said):
                errors += [*said[1:], said[0]]
                return None
            errors += said
        if r.returncode not in (0, 1, 2):  # a signal or a crash
            errors.append(f"rg ended with status {r.returncode}")
            if not r.stdout:
                return None
    elif r.returncode == 2 and unreadable is not None:
        # With or without `rg: ` before it. EPERM and EACCES; on Windows ERROR_ACCESS_DENIED.
        code = rb"5" if os.name == "nt" else rb"(?:1|13)"
        denied = [
            re.fullmatch(rb"(?:rg: )?(.+): [^:]*\(os error " + code + rb"\)", line) for line in r.stderr.splitlines()
        ]
        if not denied or not all(denied):
            return None
        unreadable.update(os.path.realpath(os.path.join(cwd or ".", os.fsdecode(m[1]))) for m in denied if m)
    elif r.returncode not in (0, 1):
        return None
    return [slashed(os.fsdecode(file)) for file in r.stdout.split(b"\0") if file]


def has_any(folder: os.PathLike, files: tuple[str, ...]) -> bool:
    return any(os.path.lexists(os.path.join(folder, file)) for file in files)


def repository(path: str) -> str | None:
    """The root of the git repository that holds `path`."""
    import pathlib  # noqa: PLC0415 - here: most runs need none, and loading it takes 5 ms

    real = pathlib.Path(os.path.realpath(path))
    return next((str(folder) for folder in (real, *real.parents) if os.path.exists(folder / ".git")), None)


def rev_display(path: str) -> str:
    """`path` as it is shown: the REF:path spelling of a blob read at a revision, or `path` itself."""
    return CALL.rev_spellings.get(os.path.realpath(path), path) if CALL.rev_spellings else path


def revs_spelled(text: str) -> str:
    """`text` with each temporary file of a blob spelled as its REF:path, however its separators are written."""
    # Every temporary file is in one folder: without its name there is nothing to spell, and a diff has thousands.
    if not CALL.rev_folder or os.path.basename(CALL.rev_folder[0]) not in text:
        return text
    for real, display in CALL.rev_spellings.items():
        text = text.replace(real, display).replace(slashed(real), display)
    return text


def knows_no_lazy_fetch(version: bytes) -> bool:
    """Whether `version`, what `git --version` printed, is of a git that honours GIT_NO_LAZY_FETCH: 2.45.0 and later,
    and the security releases 2.39.4, 2.40.2, 2.41.1, 2.42.2, 2.43.4 and 2.44.1 with the later ones of their series.
    A spelling that is not known, as a release candidate or a suffix of a distribution, does not count.
    """
    m = re.fullmatch(rb"git version (\d+)\.(\d+)\.(\d+)(?:\.windows\.\d+| \(Apple Git-[\d.]+\))?\s*", version)
    if m is None:
        return False
    major, minor, patch = map(int, m.groups())
    fixed = {39: 4, 40: 2, 41: 1, 42: 2, 43: 4, 44: 1}.get(minor)
    return (major, minor) >= (2, 45) or (major == 2 and fixed is not None and patch >= fixed)


# The settings that make a clone partial, how git says that it cannot read an object, and what that may mean there.
PARTIAL_KEYS = r"^(extensions\.partialclone|remote\..*\.(promisor|partialclonefilter))$"
# Anchored: a message may name a path, as "path 'bad file/x.py' does not exist in 'HEAD'".
NO_OBJECT = re.compile(r"^(unable to read|bad object|could not (fetch|get))|: bad file$")
PARTIAL_NOTE = " (a partial clone may not hold it, and nothing is fetched)"


def fetch_refusal(git: Callable[..., subprocess.CompletedProcess[bytes]], ref: str, name: str) -> str:
    """The error line for a repository where `git` may fetch a missing object despite GIT_NO_LAZY_FETCH, else "".

    A git that does not honour it fetches in a partial clone: it writes partialclonefilter into the repository's
    config, and starts what that config names for the remote, as a `git remote-` for a helper with an empty name.
    So such a git gets no command that can look up an object where its config has one of the settings that make a
    partial clone, whatever their value. `git config` looks up none.
    """
    if knows_no_lazy_fetch(git("--version").stdout):
        return ""
    listed = git("config", "--includes", "--get-regexp", PARTIAL_KEYS)
    if listed.returncode == 1:  # none of them
        return ""
    if listed.returncode:
        return f"readdef: git cannot open the repository for {ref}:{name}: {git_reason(listed)}"
    takes = "that takes git 2.45, or a security release since 2.39.4"
    return f"readdef: git may fetch in this partial clone, so {ref}:{name} is not read: {takes}"


def lacks_tree(git: Callable[..., subprocess.CompletedProcess[bytes]], ref: str, path: str) -> bool:
    """Whether the repository lacks a tree on the way to `path` at `ref`: that of the nearest folder above it that
    the trees name, else that of the root.
    """
    parts = path.split("/")
    for end in range(len(parts) - 1, 0, -1):
        folder = "/".join(parts[:end])
        # Only "./" and "../" are read from the current folder.
        at = f"{ref}:{folder}/" if folder in {".", ".."} else f"{ref}:{folder}"
        if not git("rev-parse", "-q", "--verify", at).returncode:
            return git("cat-file", "-e", at).returncode != 0
    return git("cat-file", "-e", f"{ref}^{{tree}}").returncode != 0


def git_blob(
    ref: str, path: str, *, read: bool = True, at: str | None = None, name: str | None = None
) -> tuple[bytes | None, str]:
    """The blob of `path` at `ref` in the repository of the folder `at`, else of the current folder, or an error line
    ("" when it worked). `name` is how the lines spell `path`.
    Without `read`, only `ref` is resolved: the blob is b"" when it names a commit.
    Git finds the repository and reads a ./ or ../ path from that folder. In a folder of a repository, GIT_DIR
    and the other variables that name a repository or a part of one do not count. The settings that `git -c` passes
    on in the environment do, as a safe.directory.

    Reads with `git cat-file blob`, which gives the raw object: no textconv, filters or external diff programs run.
    GIT_NO_LAZY_FETCH=1 keeps a partial clone from fetching, and GIT_NO_REPLACE_OBJECTS=1 ignores replace objects.
    A git that does not honour GIT_NO_LAZY_FETCH reads no partial clone: see fetch_refusal().
    Should one fetch all the same, GIT_ALLOW_PROTOCOL allows one transport with a random name, which nothing has: an
    empty value would allow a remote helper with an empty name. fetch.bundleURI, which a fetch downloads before it
    looks at the transport, is emptied, as are the other settings of GIT_OFF.
    No shell: `ref` and `path` go as arguments, and neither may start with `-`, which git would read as an option.
    The repository's config cannot run a program here: cat-file reads no attributes, fsmonitor is not triggered by
    it, and core.pager and diff drivers apply to other commands.
    """
    error = ""
    blob: bytes | None = None
    name = name or path
    try:
        root = repository(at or os.getcwd())
    except OSError:
        return None, f"readdef: the working folder is gone, so {ref}:{name} cannot be read"
    if ref.startswith("-") or path.startswith("-"):
        error = f"readdef: a ref or path may not start with '-': {ref}:{name}"
    elif (git_path := find_program("git")) is None:
        error = "readdef: git is not found on PATH"
    else:
        env = dict(os.environ)

        def git(*args: str) -> subprocess.CompletedProcess[bytes]:
            command = [git_path, *(part for setting in GIT_OFF for part in ("-c", setting)), *args]
            return subprocess.run(
                command, cwd=at, env=env, stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=30
            )

        try:
            if root is not None:
                drop_git_variables(env, git("rev-parse", "--local-env-vars").stdout)
            env |= GIT_SETTINGS
            no_transport(env)
            # git passes by a .git folder that is empty or broken, and reads the repository around it. It also opens
            # another one than that folder in a bare repository inside a working tree, where the folder is a repository.
            # Without `read` nothing is taken from it: a diff compares what git itself opens there.
            if read and root is not None and os.path.isdir(own := os.path.join(root, ".git")):
                opened = git("rev-parse", "--absolute-git-dir")
                # A very old git knows no --absolute-git-dir and prints it back.
                where = os.fsdecode(opened.stdout.rstrip(b"\r\n"))
                if (
                    not opened.returncode
                    and os.path.isabs(where)
                    and not os.path.samefile(where, own)
                    and git(f"--git-dir={own}", "rev-parse", "--git-dir").returncode
                ):
                    why = "its .git folder is not a repository"
                    return None, f"readdef: git cannot open the repository for {ref}:{name}: {why}"
            if refusal := fetch_refusal(git, ref, name):
                return None, refusal
            found = git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
            # A git that runs nothing, as the macOS stub without developer tools, exits 1 too, with a message.
            if found.returncode == 1 and not (found.stderr and git("--version").returncode):
                error = f"readdef: unknown revision: {ref}"
            elif found.returncode != 0:
                why = git_reason(found)
                error = f"readdef: git cannot open the repository for {ref}:{name}: {why}"
                if why.startswith("not a git repository ("):
                    error = "readdef: not a git repository"
                # The repository opens and the name alone does not resolve, as HEAD@{99}, past the end of the log. The
                # name of a commit that is corrupt does.
                elif (
                    not git("rev-parse", "--git-dir").returncode and git("rev-parse", "-q", "--verify", ref).returncode
                ):
                    error = f"readdef: unknown revision: {ref}"
            elif not read:
                blob = b""
            else:
                result = git("cat-file", "blob", f"{ref}:{path}")
                if result.returncode == 0:
                    blob = result.stdout
                elif git("cat-file", "-t", f"{ref}:{path}").stdout.strip() == b"tree":
                    error = f"readdef: {name} is a folder in {ref}: a REF:path takes one file"
                else:
                    why = git_reason(result)
                    error = unread_blob(ref, name, why)
                    # git says of a path under a tree that is not there that the path is not in the revision.
                    gone = "does not exist in" in why or "exists on disk, but not in" in why
                    partial = ("config", "--includes", "--get-regexp", PARTIAL_KEYS)
                    asks = (gone or NO_OBJECT.search(why)) and not git(*partial).returncode
                    if asks and (not gone or lacks_tree(git, ref, path)):
                        error += PARTIAL_NOTE
        except (OSError, subprocess.TimeoutExpired):
            error = f"readdef: cannot run git: {ref}:{name}"
    return blob, error


# What every git command on a repository gets as -c, over the repository's config. core.hooksPath: no hook of the
# hooks folder; a hook that the config itself defines is not covered. The last three keys are of Microsoft's fork of
# git. For a missing object it starts `git gvfs-helper` or makes folders in gvfs.sharedCache, for which it takes /..
# for unset and passes by an empty value. It runs core.virtualFilesystem through a shell when it reads the index, and
# takes an empty value for unset.
GIT_OFF = (
    "fetch.bundleURI=",
    "core.hooksPath=/dev/null",
    "core.useGvfsHelper=false",
    "gvfs.sharedCache=/..",
    "core.virtualFilesystem=",
)
# Without a fetch in a partial clone or replace objects, and with git's reasons in English. A git that does not know
# GIT_NO_LAZY_FETCH is kept from a partial clone by fetch_refusal().
GIT_SETTINGS = {"GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1", "LC_ALL": "C"}


def drop_git_variables(env: dict[str, str], listed: bytes) -> None:
    """Drop from `env` what names a repository or a part of one: `listed` is git's own list of them, as it drops them
    when it enters another repository, but for the two that hold the settings of `git -c`.
    """
    for variable in listed.decode().split():
        if variable not in ("GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT"):
            env.pop(variable, None)


def no_transport(env: dict[str, str]) -> None:
    """Should a git fetch all the same, allow it one transport with a random name, which nothing has: an empty value
    would allow a remote helper with an empty name. Also drop GIT_CONFIG, the one file that `git config` would read,
    and no other command.
    """
    env["GIT_ALLOW_PROTOCOL"] = f"none-{os.urandom(8).hex()}"
    env.pop("GIT_CONFIG", None)


def git_reason(done: subprocess.CompletedProcess[bytes]) -> str:
    """The first line with which git said why it failed."""
    lines = [line for line in done.stderr.decode(errors="replace").splitlines() if line.strip()]
    said = (line.split(": ", 1)[1] for line in lines if line.startswith(("fatal: ", "error: ")))
    return next(said, lines[0] if lines else f"git exited with {done.returncode}")


def unread_blob(ref: str, path: str, why: str) -> str:
    """The line for a `ref` that resolves, where git gave no blob of `path` and said `why`."""
    if "is outside repository" in why:
        return f"readdef: {path} is outside the repository"
    if "does not exist in" in why or "exists on disk, but not in" in why:
        glob = " (a REF:path takes one file, not a glob)" if has_glob(path) else ""
        return f"readdef: {path} is not in {ref}{glob}"
    return f"readdef: cannot read {ref}:{path}: {why}"


def split_rev_path(arg: str) -> tuple[str, str, str] | None:
    """Split `arg` as (ref, path, line spec) of a REF:path[:LINE] argument; None when it is not that form.

    A Windows drive letter (one letter before the colon, a backslash or slash after it) is not a ref, and neither is
    a `::` name separator. The line spec is the `:LINE`, `:A-B` or `:A-` suffix, "" without one.
    """
    if ":" not in arg:
        return None
    ref, rest = arg.split(":", 1)
    # std::a, a URL, or FILE:-N, the last lines of a file
    if not ref or not rest or rest.startswith((":", "//")) or re.fullmatch(r"-\d+:?", rest):
        return None
    if " " in ref and "@{" not in ref:  # a heading such as "## Setup: a/b"; no revision holds a space
        return None
    if len(ref) == 1 and ref.isalpha() and rest[:1] in ("\\", "/"):
        return None  # a Windows drive letter
    m = LOCATION.fullmatch(rest)
    if m:
        path, spots = m[1], m[2]
    else:
        path, spots = rest, ""
    if not path:
        return None
    return ref, path, spots


def in_working_tree(path: str) -> bool:
    """Whether the PATH of a REF:PATH is here, from the current folder or from the root of its repository."""
    return os.path.exists(path) or os.path.exists(os.path.join(repository(os.getcwd()) or ".", path))


def is_file_of(other: str, file: str) -> bool:
    """Whether FILE:OTHER names two files: FILE, and OTHER as written, from the root of the repository, or beside
    FILE, where its includes find it.
    """
    return os.path.isfile(file) and any(
        os.path.isfile(os.path.join(base, other))
        for base in (".", repository(os.getcwd()) or ".", os.path.dirname(file))
    )


def only_files(file: str, text: str) -> str | None:
    """The lines for FILE:OTHER or FILE:OTHER,OTHER where FILE and each OTHER is a file, else None."""
    words = [word for word in re.split(r"[,\s]+", text) if word]
    if words and all(is_file_of(word, file) for word in words):
        return "\n".join(not_a_name(file, word) for word in words)
    return None


def not_a_name(file: str, other: str) -> str:
    """The line for FILE:OTHER where OTHER is a file, as in a search for an include of it: OTHER itself is not read,
    and the call that prints the lines of FILE that mention it is named.
    """
    pattern = re.escape(other)
    both = f'{json.dumps(pattern)}, "paths": [{json.dumps(file)}]'
    return (
        f"readdef: {shown(file)}:{shown(other)}: {shown(other)} is a file, not a name; for the lines of {shown(file)}"
        f' that mention it: readdef -e {quoted(pattern)} {quoted(as_argument(file))} (MCP: "pattern": {both})'
    )


def revisions_asked(placed: list[str]) -> dict[str, str]:
    """`placed` holds pairs: a value of readdef-mcp whose FILE it took from `paths`, then that value as it was asked.
    Those values, each with the one asked, whose asked REF:path has a REF that git resolves: they are read at that
    revision. The server leaves this to the call, because git can be slow.
    """
    back: dict[str, str] = {}
    for value, asked in zip(placed[::2], placed[1::2], strict=False):
        split = split_rev_path(asked)
        if split and git_blob(split[0], split[1], read=False)[0] is not None:
            back[value] = asked
    return back


def blob_anywhere(ref: str, path: str, repos: list[str]) -> tuple[bytes | None, str, str | None, str]:
    """git_blob() of `path` at `ref`, with the folder of the repository that gave it (None: the current folder's) and
    the path in it. An absolute `path` is read in the repository that holds it. A relative one is read in that of the
    current folder and, unless it starts with ./ or ../, by elsewhere_blob() in others.
    """
    if os.path.isabs(path):
        real = os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))
        top = repository(os.path.dirname(real))
        if top is None:
            return None, f"readdef: {ref}:{shown(path)}: not in a git repository", None, path
        inside = slashed(os.path.relpath(real, top))
        return (*git_blob(ref, inside, at=top, name=path), top, inside)
    blob, error = git_blob(ref, path)
    if not path.startswith(("./", "../", "-")) and not ref.startswith("-"):
        return elsewhere_blob(ref, path, repos, blob, error)
    return blob, error, None, path


def elsewhere_blob(
    ref: str, path: str, repos: list[str], ours: bytes | None, error: str
) -> tuple[bytes | None, str, str | None, str]:
    """blob_anywhere() for a relative `path`, of which the current folder's repository gave the blob `ours`, or none,
    with `error`: the repository that holds the file `path` and `repos` are read too, and all that have it must have
    the same contents.
    """
    try:
        here = repository(os.getcwd())
    except OSError:
        return ours, error, None, path
    places = [(top, path) for top in repos]
    if os.path.isfile(path) and (top := repository(os.path.dirname(os.path.realpath(path)))):
        places.insert(0, (top, slashed(os.path.relpath(os.path.realpath(path), top))))
    # each blob -> the first repository that has it, and the path there
    found: dict[bytes, tuple[str, str]] = {} if ours is None else {ours: (here or os.getcwd(), path)}
    other = ""  # why a repository that has `ref` gave no blob
    # The repositories that could not be read, which may hold another file.
    unread = {here: error} if here and ours is None and may_be_in(error) else {}
    for top, inside in dict.fromkeys(places):
        if top == here:
            continue
        theirs, why = git_blob(ref, inside, at=top)
        if theirs is not None:
            found.setdefault(theirs, (top, inside))
            continue
        if may_be_in(why):
            unread[top] = why
        if "unknown revision" not in why and "cannot open" not in why:
            other = other or why
    if len(found) == 1:
        for top, why in unread.items():
            line = f"readdef: {ref}:{shown(path)} is not compared with the repository {said_path(top)}: "
            CALL.rev_unread[line + why.removeprefix("readdef: ")] = None
        if ours is not None:
            return ours, "", None, path
        (blob, (top, inside)), *_ = found.items()
        return blob, "", top, inside
    if found:
        where = ", ".join(said_path(top) for top, _ in found.values())
        error = f"readdef: {ref}:{path} differs between the repositories {where}: give its absolute path"
    # A ref that only another repository has says more than one that this one does not know.
    elif other and looks_like_path(path) and error.startswith(("readdef: unknown", "readdef: not a git repository")):
        error = other
    return None, error, None, path


def may_be_in(why: str) -> bool:
    """Whether the line `why`, for a REF:path that git_blob() did not give, leaves open that the repository has the
    file: it does not say that the revision or the file is not there.
    """
    absent = (" is not in ", " is a folder in ", " is outside the repository")
    return bool(why) and not why.startswith("readdef: unknown revision") and not any(part in why for part in absent)


def glob_of_paths(word: str) -> list[str]:
    """The files that the argument `word` matches, when it is a glob with a folder."""
    return (expand_glob(word) or []) if has_glob(word) and "/" in slashed(word) else []


def resolve_rev_args(
    argv: list[str], failed: list[str], within: list[str] | None = None, *, outlining: bool = False
) -> list[str]:
    """`argv` with each REF:path[:LINE] argument replaced by the temporary file holding the blob at that revision.

    An argument that exists on disk keeps its meaning, and so does one whose FILE part of a FILE:LINE exists. Of the
    rest, one whose ref resolves as a git revision is read at that revision; any other stays as it is, for the usual
    handling, and CALL.rev_errors keeps the reason for one spelled like a path, or that can be nothing else. The word
    after -e, or an alias of -e, is the pattern searched for, never a path. REF:FILE:NAME, where no file is called
    FILE:NAME at REF, is the FILE:NAME of the blob of FILE. What a ref that resolves does not give gets its line in
    `failed`, and the call ends with those lines. Raises BadUse when the blob cannot be written.

    With `outlining`, `argv` are the values of --outline: beside a range none is read at a revision, as they narrow the
    diff or say where to go on from.

    The repositories of the other arguments that exist, and of `within`, the `paths` of readdef-mcp, are read too: see
    blob_anywhere().
    """
    if outlining and any(map(diff_range, argv)):
        return list(argv)
    given = [*(within or []), *(arg for arg in argv if not arg.startswith("-"))]
    repos = functools.cache(
        lambda: list(
            dict.fromkeys(
                top
                for word in given
                for file in [word if os.path.exists(word) else file_part(word)]
                for path in ([file] if os.path.exists(file) else glob_of_paths(file))
                if (top := repository(path))
            )
        )
    )
    out: list[str] = []
    skip = False  # the word after -e is the pattern
    for arg in argv:
        if skip:
            skip = False
            out.append(arg)
            continue
        if arg == "-e" or ALIASES.get(arg) == "-e":
            skip = True
            out.append(arg)
            continue
        if arg.startswith("-") or os.path.exists(arg):
            out.append(arg)
            continue
        if several_file_names(arg) or ((found := scoped_in(arg)) and os.path.exists(found[0])):
            out.append(arg)
            continue
        m = LOCATION.fullmatch(arg)
        if m and os.path.exists(m[1]):
            out.append(arg)
            continue
        split = split_rev_path(arg)
        if split is None:
            # FILE:OTHER whose FILE no revision can be: one with a space, or a Windows path with its drive.
            file, _, other = arg.rpartition(":")
            if lines := only_files(file, other):
                CALL.rev_errors[arg] = lines
            out.append(arg)
            continue
        ref, path, spots = split
        forms = [(path, spots)]  # the (path, line spec) that the argument can be read as
        # A FILE such as bin/tool is no file by its spelling: its form counts only when the revision has it.
        scoped, named = scoped_in(arg), FILE_NAMES.fullmatch(arg)
        head = scoped[0] if scoped else named[1] if named else ""
        if (file := split_rev_path(head)) and file[0] == ref and not file[2] and not os.path.isabs(file[1]):
            forms.append((file[1], arg[len(head) + 1 :]))
        # Only a ref that resolves makes this a git reference for certain: without one the argument is kept, and the
        # rest of the call is answered.
        unread = ("unknown revision", "not a git repository", "git is not found", "git cannot open", "git may fetch")
        unread = tuple(f"readdef: {reason}" for reason in (*unread, "the working folder is gone"))
        read, spots = forms[0]
        blob, error, top, inside = blob_anywhere(ref, read, repos())
        if blob is None and len(forms) > 1 and not error.startswith(unread):
            (read, spots) = forms[1]
            blob, error, top, inside = blob_anywhere(ref, read, repos())
        if blob is None and outlining and ref == FROM[:-1] and error.startswith("readdef: unknown revision"):
            failed.append(
                f"readdef: {quoted(arg)} goes on with a diff and needs its range: readdef --outline A..B from:FILE;"
                " no revision is called from"
            )
            out.append(arg)
            continue
        if blob is None:
            if error.startswith(unread):
                if lines := only_files(ref, path):
                    CALL.rev_errors[arg] = CALL.rev_errors[f"{ref}:{path}"] = lines
                # A URL or a name such as std:a/b is spelled like a ref and a path: the ref or the repository is
                # what is wrong only when the path is one that is here. Without git or a repository, HEAD:Makefile
                # is nothing else either: not a FILE:NAME, as no file stands before the colon, and not a FILE:LINE
                # or a text such as a heading.
                elif (
                    looks_like_path(path)
                    and (error.startswith(("readdef: git ", "readdef: the working")) or in_working_tree(path))
                ) or (
                    not looks_like_path(path)
                    and not error.startswith("readdef: unknown revision")
                    and not os.path.isfile(ref)
                    and not scoped_in(arg)
                    and not re.search(r"\s", arg)
                    and not re.fullmatch(r"[\d:-]+", path)
                ):
                    # bin/tool:main may as well be a mistyped FILE:NAME: say both.
                    if looks_like_path(ref) and not os.path.exists(ref) and "unknown revision" not in error:
                        why = error.removeprefix("readdef: ")
                        error = f"readdef: no such file or directory: {shown(ref)}; not read as REF:path: {why}"
                    CALL.rev_errors[arg] = CALL.rev_errors[f"{ref}:{path}"] = error
                # REF:path:NAME, whose FILE is the REF:path: the line is for that FILE.
                elif (
                    (found := scoped_in(arg))
                    and found[0].startswith(f"{ref}:")
                    and in_working_tree(found[0].removeprefix(f"{ref}:"))
                ):
                    CALL.rev_errors[found[0]] = error
                out.append(arg)
                continue
            if not path[:1].isspace():  # with a space after the colon it may well be a heading
                failed.append(error)
            out.append(arg)
            continue
        spelled = read if os.path.isabs(read) else inside
        target = blob_file(blob, os.path.splitext(read)[1], f"{ref}:{spelled}")
        # The base is the one that git_blob() reads the path from.
        base = top or (os.getcwd() if read.startswith(("./", "../")) else repository(os.getcwd()) or "")
        CALL.rev_working.append(os.path.realpath(os.path.join(base, inside)))
        # A relative spelling does not say which repository it was read in.
        if top and not os.path.isabs(read) and top != repository(os.getcwd()):
            CALL.rev_elsewhere[f"{ref}:{spelled}"] = top
        out.append(f"{target}:{spots}" if spots else target)
    return out


def blob_file(blob: bytes, suffix: str, spelled: str) -> str:
    """A temporary file that holds `blob`, shown as `spelled` and removed when the call ends. Raises BadUse when it
    cannot be written.
    """
    try:
        if not CALL.rev_folder:
            import tempfile  # noqa: PLC0415 - here: only a call that reads a revision needs it

            # The name is noted before the folder exists, so that a signal at any moment leaves it to be removed.
            CALL.rev_folder.append(
                os.path.join(os.path.realpath(tempfile.gettempdir()), f"readdef-rev-{os.urandom(8).hex()}")
            )
            os.mkdir(CALL.rev_folder[0], 0o700)
        target = slashed(os.path.join(CALL.rev_folder[0], f"blob{len(CALL.rev_spellings)}{suffix}"))
        with open(target, "wb") as f:
            f.write(blob)
    except OSError as e:
        raise BadUse(f"readdef: cannot write the blob of {spelled}: {cannot_read(e)}") from None
    CALL.rev_spellings[os.path.realpath(target)] = spelled
    return target


def clear_temporary() -> None:
    """Remove the temporary files and folders of the call, and the spellings mapping.

    What is removed stays noted, so that a second run removes what a signal left of the first.
    """
    for folder in CALL.rev_folder:
        shutil.rmtree(folder, ignore_errors=True)
    for file in [*CALL.no_config, *CALL.rule_files.values()]:
        with contextlib.suppress(OSError):
            os.remove(file)
    CALL.rev_spellings.clear()
    CALL.rev_errors.clear()
    CALL.rev_working.clear()


def rg_ways(folder: str) -> list[tuple[str | None, tuple[str, ...], str | None]]:
    """The ways for ripgrep to search `folder`, the best one first: the folder to run it in, its flags for the ignore
    files, and the root of the repository that a second run reads its rules from, or None; with no folder to run in,
    it is given `folder` as it is.

    ripgrep 14 reads some patterns of an ignore file wrong when it searches below the folder of that file. So it runs
    in the highest of the root of the repository of `folder` and the folders above it with an ignore file, only on the
    way to `folder` and in it. The ignore files are .ignore and .rgignore, and in no repository also .gitignore: a
    .gitignore above a repository does not count in it. git reads a pattern with a `/` of its global excludes from the
    root of the repository, and ripgrep from the folder it runs in: so where that is above the repository, a run from
    the repository's root says what the global excludes leave. The other ways are for a folder of which the rules
    above leave nothing.
    """
    import pathlib  # noqa: PLC0415 - here: most runs need none, and loading it takes 5 ms

    real = pathlib.Path(os.path.realpath(folder))
    repo = repository(folder)
    marks = (".ignore", ".rgignore")
    always: tuple[str, ...] = ()
    if repo is None:
        marks, always = (".gitignore", *marks), since_12("--no-require-git")
    marked = [str(path) for path in real.parents if has_any(path, marks)]
    top = min(filter(None, [repo, *marked[-1:]]), key=len, default=None)
    if top is None or not os.path.isdir(folder):
        return [(None, always, None)]
    if repo in (None, top):
        ways = [(top, always, None)]
    else:
        ways = [(top, ("--no-ignore-global",), repo), (repo, ("--no-ignore-parent",), None)]
    return [*ways, (None, ("--no-ignore-parent", *since_12("--no-require-git")), None)]


def starts_above(start: str) -> list[str]:
    """The starts of the paths of the folders above the one whose paths start with `start`: of "./a/b/", "./" and
    "./a/"."""
    return [start[: i + 1] for i, c in enumerate(start[:-1]) if c == "/"]


def start_of(path: str, starts: Container[str]) -> str:
    """The start in `starts` that `path` has, else ""."""
    at = path.find("/")
    while at >= 0:
        if path[: at + 1] in starts:
            return path[: at + 1]
        at = path.find("/", at + 1)
    return ""


def leaving_out(cwd: str, starts: Iterable[str], listed: dict[str, list[str]]) -> list[str] | None:
    """The arguments for ripgrep, run in `cwd`, that leave out what is beside the ways to the folders whose paths
    start with `starts`; `listed` keeps what each folder on a way holds. None when they are too long for a command
    line and no file can hold them. OSError when a folder on a way cannot be listed.
    """
    on_way = dict.fromkeys(at for start in starts for at in (*starts_above(start), start))
    patterns = []
    for at in dict.fromkeys(at for start in starts for at in starts_above(start)):
        path = os.path.normpath(os.path.join(cwd, at))
        if path not in listed:
            listed[path] = os.listdir(path)
        for name in listed[path]:
            # A path that is not UTF-8 or holds a line break, or a name that ends in a space, is no pattern that
            # ripgrep takes, or it stands for another name: it is searched, and what it holds is not on a way.
            beside = at + name
            if f"{beside}/" not in on_way and shown(beside) == beside == beside.rstrip() and "\n" not in beside:
                patterns.append("/" + GLOB_SPECIAL.sub(r"\\\g<0>", beside[2:]))
    # Every argument has a length the system limits: a folder of many entries goes to ripgrep in a file.
    if sum(map(len, patterns)) + 8 * len(patterns) <= LONG_RULES:
        return [arg for pattern in patterns for arg in ("-g", f"!{pattern}")]
    file = temporary_file("".join(f"{pattern}\n" for pattern in patterns), ".ignore")
    return None if file is None else ["--ignore-file", file]


def listed_from(
    repo: str, cwd: str, starts: Iterable[str], listed: dict[str, list[str]], until: float | None = None
) -> set[str] | None:
    """The files that rg, run in the repository `repo` below `cwd`, lists in the folders whose paths from `cwd` start
    with `starts`, spelled as from `cwd`; None when it cannot tell.
    """
    prefix = "./" + slashed(os.path.join(os.path.relpath(repo, cwd), ""))
    left_out = leaving_out(repo, ["./" + start[len(prefix) :] for start in starts], listed)
    if left_out is None:
        return None
    found = ripgrep(["--files", "--no-ignore-parent", *left_out, "--", "."], repo, until, errors=[])
    return None if found is None else {prefix + path.removeprefix("./") for path in found}


def spelled_below(
    cwd: str,
    folders: dict[str, str],
    allowed: set[str] | None,
    hit: set[str],
    path: str,
    *,
    said: bool = False,
) -> str | None:
    """`path`, as rg run in `cwd` lists it, as a path below its folder of `folders`, keyed by how the paths below
    each start; None when it is below none or not in `allowed`, and `hit` gets the start otherwise. With `said`,
    `path` is a line of rg that starts with a path: it is spelled the same way, or else with `cwd`.
    """
    if said:
        name, colon, rest = path.partition(": ")
        name = slashed(name)
        if start := start_of(f"{name}/", folders):
            below = name[len(start) :]
            name = slashed(os.path.join(folders[start], below)) if below else folders[start]
        elif name.startswith("./"):
            name = slashed(os.path.join(cwd, name[2:]))
        else:
            return path
        return name + colon + rest
    start = start_of(path, folders)
    if not start or (allowed is not None and path not in allowed):
        return None
    hit.add(start)
    return slashed(os.path.join(folders[start], path[len(start) :]))


def disk_case(cwd: str, parts: tuple[str, ...], listed: dict[str, list[str]]) -> list[str]:
    """`parts`, a path below `cwd`, spelled as the folders list them: a disk that does not tell the cases apart, as
    macOS has, keeps the typed case in a real path. `listed` is leaving_out()'s.
    """
    spelled: list[str] = []
    for part in parts:
        folder = os.path.normpath(os.path.join(cwd, *spelled))
        try:
            if folder not in listed:
                listed[folder] = os.listdir(folder)
            if part not in listed[folder]:
                path = os.path.join(folder, part)
                same = (
                    name
                    for name in listed[folder]
                    if name.casefold() == part.casefold() and os.path.samefile(os.path.join(folder, name), path)
                )
                part = next(same, part)
        except OSError:
            pass
        spelled.append(part)
    return spelled


def gitignore_above(path: str) -> bool:
    """Whether a folder above `path` has a .gitignore."""
    real = os.path.realpath(path)
    while (above := os.path.dirname(real)) != real:
        if os.path.lexists(os.path.join(above, ".gitignore")):
            return True
        real = above
    return False


def nested_repositories(folders: list[str], until: float | None) -> list[str]:
    """The repositories in those of `folders` that are in no repository, where a .gitignore above one may hide files
    of it: git reads none above a repository, but with --no-require-git ripgrep does, so each is searched apart. One
    that such a file leaves out as a whole is not found, and stays left out; so is one whose .git is a symlink when its
    files are all left out. Says when they cannot be looked for.
    """
    if (key := tuple(folders)) in CALL.nested:
        return CALL.nested[key]
    outside = [folder for folder in folders if repository(folder) is None]
    roots: set[str] = set()
    seen: set[str] = set()  # the folders of listed files that are looked at
    why: list[str] = []  # for the walks that did not end well

    def files(args: list[str], cwd: str | None) -> list[str]:
        errors: list[str] = []
        found = ripgrep(["--files", *args], cwd, until, errors=errors)
        if found is None or any(error.startswith("rg ended with ") for error in errors):
            why.append(errors[-1])
        return found or []

    def walk(cwd: str | None, last: list[str], there: Callable[..., str | None]) -> tuple[bool, list[str]]:
        # Of a .git folder, HEAD alone is read; a .git file stands in a worktree and a submodule.
        marks = ["-g", "**/.git/HEAD", "-g", "**/.git", "-g", "!**/.git/*/", "-g", "**/.gitignore"]
        ignoring = False
        for file in files([*marks, *last], cwd):
            if (path := there(file)) is not None:
                folder, name = os.path.split(path)
                ignoring = ignoring or name == ".gitignore"
                if name == ".git":
                    roots.add(os.path.normpath(folder or "."))
                elif name == "HEAD" and os.path.basename(folder) == ".git":
                    roots.add(os.path.normpath(os.path.dirname(folder) or "."))
        # rg lists no symlink: a repository whose .git is one is found by its other files.
        if ignoring or any(map(gitignore_above, outside)):
            for file in files(last, cwd):
                folder = os.path.dirname(there(file) or "")
                while folder not in seen:
                    seen.add(folder)
                    mark = os.path.join(folder, ".git")
                    if os.path.islink(mark) and os.path.exists(mark):
                        roots.add(os.path.normpath(folder or "."))
                    folder = os.path.dirname(folder)
        return bool(why), []

    if outside and since_12("--no-require-git"):
        below_folders(outside, walk, until, apart=False)
    given = {os.path.realpath(folder) for folder in folders}
    apart: list[str] = []
    for root in sorted(roots):
        # A repository inside one that is searched apart is read with it.
        if any(root.startswith(os.path.join(outer, "")) for outer in apart) or os.path.realpath(root) in given:
            continue
        if gitignore_above(root):
            apart.append(root)
    if not why:
        CALL.nested[key] = apart
    elif until is None or time.monotonic() < until:  # past `until`, the search itself says that it took too long
        names = ", ".join(map(said_path, outside))
        say_once(f"readdef: not searched: repositories below {names} with a .gitignore above (no walk: {why[0]})")
    return apart


def below_folders(
    folders: list[str],
    search: Callable[[str | None, list[str], Callable[..., str | None]], tuple[bool, list[str]]],
    until: float | None = None,
    *,
    apart: bool = True,
) -> list[str]:
    """`search(cwd, last, there)` for the runs of ripgrep that read the ignore files above `folders` right: in `cwd`
    (None: the current folder), with `last` as its last arguments, it lists paths that `there` spells as below their
    folder of `folders`, None for one that is not there. With `said`, `there` spells a line of rg.

    The folders that one run can take share it. `search` returns whether it could not run, and its lines on what it
    could not search. Where a run lists no file below a folder, the rules above hide a folder that is named, and it
    is searched again the next of the ways of rg_ways(). Returns the lines, without those of a run that was done
    again for all its folders. With `apart`, the repositories of nested_repositories() are searched too.
    """
    import pathlib  # noqa: PLC0415 - here: most runs need none, and loading it takes 5 ms

    ways = [(folder, rg_ways(folder)) for folder in folders]
    alone: list[tuple[str | None, tuple[str, ...], str | None]] = [(None, ("--no-ignore-parent",), None)]
    for root in nested_repositories(folders, until) if apart else []:
        way = rg_ways(root)
        # With no .ignore above, one run takes all such repositories.
        ways.append((root, alone if way[0][0] is None or os.path.samefile(way[0][0], root) else way))
    listed: dict[str, list[str]] = {}  # a folder on a way -> what it holds
    lines: list[str] = []
    while ways:
        direct: dict[tuple[str, ...], list[str]] = {}  # flags -> the folders that rg is given as they are
        # What a run shares -> for each such run, the start of each folder's paths -> the folder and its ways, and
        # the starts of all folders on the way to one. No folder of a run is inside another: leaving out what is
        # beside the way to the inner one would leave out files of the outer one.
        shared: dict[tuple[str, tuple[str, ...], str | None], list[tuple[dict[str, tuple], set[str]]]] = {}
        for folder, left in ways:
            cwd, flags, repo = left[0]
            if cwd is None:
                direct.setdefault(flags, []).append(folder)
                continue
            parts = pathlib.Path(os.path.realpath(folder)).relative_to(cwd).parts
            start = "/".join((".", *disk_case(cwd, parts, listed), ""))
            above = starts_above(start)
            runs = shared.setdefault((cwd, flags, repo), [])
            for members, on_ways in runs:
                if start not in on_ways and members.keys().isdisjoint(above):
                    break
            else:
                members, on_ways = {}, set()
                runs.append((members, on_ways))
            members[start] = (folder, left)
            on_ways.update(above, (start,))
        ways = []
        for (cwd, flags, repo), runs in shared.items():
            for members, _ in runs:
                try:
                    left_out = leaving_out(cwd, members, listed)
                except OSError:
                    left_out = None
                if left_out is None:  # rg is given the folders themselves
                    for folder, _ in members.values():
                        always = () if repository(folder) else since_12("--no-require-git")
                        direct.setdefault(always, []).append(folder)
                    continue
                last = [*flags, *left_out, "--", "."]
                # Without it, what the global excludes leave out in the repository is searched too.
                allowed = listed_from(repo, cwd, members, listed, until) if repo else None
                below = {start: folder for start, (folder, _) in members.items()}
                hit: set[str] = set()
                there = functools.partial(spelled_below, cwd, below, allowed, hit)
                failed, said = search(cwd, last, there)
                again: list[str] = []
                # Nothing above hides the root that ripgrep runs in.
                missed = [start for start in members if start != "./" and start not in hit]
                if missed and not failed:
                    held = ripgrep(["--files", *last], cwd, until, errors=[])
                    if held is None:  # it cannot tell: the next way lists a folder again rather than not at all
                        again = missed
                    else:
                        kept = {start_of(path, below) for path in held if allowed is None or path in allowed}
                        again = [start for start in missed if start not in kept]
                ways += [(members[start][0], members[start][1][1:]) for start in again]
                if len(again) < len(members):
                    lines += [line for said_line in said if (line := there(said_line, said=True)) is not None]
        for flags, paths in direct.items():
            for batch in batches(paths, PATHS_ROOM):
                lines += search(None, [*flags, "--", *batch], lambda path, *, said=False: path)[1]
    return list(dict.fromkeys(lines))


def with_names(
    names: list[str], folders: list[str], until: float | None = None, unreadable: set[str] | None = None
) -> list[str] | None:
    """The files under `folders` that hold one of `names` as a word, found with ripgrep; None when it cannot tell.
    With `until`, a time.monotonic() at which to give up, files above UNREAD_BYTES are not read.
    """
    patterns = any(is_pattern(name) for name in names)
    search = ["--files-with-matches", "--text", "--case-sensitive", "--word-regexp"]
    if not patterns:
        search.append("--fixed-strings")
    if until is not None:
        search += ["--max-filesize", str(UNREAD_BYTES)]
    search += [arg for name in names for arg in ("-e", name_rx(name) if patterns else name)]
    return matching(search, folders, until, unreadable)


def matching(
    search: list[str],
    folders: list[str],
    until: float | None = None,
    unreadable: set[str] | None = None,
    errors: list[str] | None = None,
) -> list[str] | None:
    """The files under `folders` that `rg SEARCH` lists, with the ignore files above them read as git reads them;
    None when it cannot tell. The other arguments are ripgrep()'s.
    """
    found: list[str] = []
    failed = False

    def run(cwd: str | None, last: list[str], there: Callable[..., str | None]) -> tuple[bool, list[str]]:
        nonlocal failed
        lines: list[str] = []
        if not failed:
            files = ripgrep([*search, *last], cwd, until, unreadable, None if errors is None else lines)
            failed = files is None
            found.extend(path for file in files or [] if (path := there(file)) is not None)
        return failed, lines

    said = below_folders(folders, run, until)
    if errors is not None:
        errors += said
    if nested_repositories(folders, until):  # a file of one may be listed twice, spelled two ways
        found = list({os.path.normpath(file): file for file in found}.values())
    return None if failed else found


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
    return match["file"], at["line"], at["column"], name["text"].removeprefix("r#")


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


def closing(text: str, at: int, opener: str, closer: str) -> int:
    """Where the bracket that opens at `at` of `text` closes; -1 when it does not."""
    depth = 0
    for i in range(at, len(text)):
        if text[i] == opener:
            depth += 1
        elif text[i] == closer:
            depth -= 1
            if not depth:
                return i
    return -1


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


def version_alone(wanted: str) -> str | None:
    """release_key() of `wanted`, a plain_title(), when no word follows the version; None otherwise: with words after
    it, as `1.1 Remove`, it is a heading like any other.
    """
    m = RELEASE.match(wanted)  # plain_title() has taken its #s off
    return m[1].casefold() if m and not re.search(r"[^\W\d_]", wanted[m.end() :]) else None


def sections_by_heading(
    path: str, heading: str, lines: list[str] | None = None, other_case: list[tuple] | None = None
) -> dict[tuple[str, int, int], list[str]]:
    """The sections of a Markdown file under `heading`, each with its subheadings.

    Case is ignored; with a list `other_case` it is not, and a heading that differs only in case goes there, as
    (title, path, line). A `heading` that is a release by its version, without words after it, is compared by the
    version alone, without case or the same-case rule; with words, as `1.1 Remove`, as any heading. A heading that
    is a release gets its whole section, subsections inside it. `Unreleased` is also a release whose heading says so
    after its version, as in `1.2.0 (unreleased)` or `[1.2.0] - Unreleased`.
    """
    if lines is None:
        try:
            lines = md_lines(path)
        except OSError:
            return {}  # a hint says less when the file cannot be read
    headings, wanted = md_headings(lines), plain_title(heading)
    key = version_alone(wanted)
    hits = []
    for i, (n, _, text) in enumerate(headings):
        title = plain_title(text)
        if key is not None:
            found = release_key(title)
            said = (
                key == "unreleased" and found and re.search(r"[-(\[\u2013\u2014]\s*unreleased\s*[\])]?$", title, re.I)
            )
            if found == key or said:
                hits.append(i)
            continue
        if title.casefold() != wanted.casefold():
            continue
        if other_case is None or title == wanted:
            hits.append(i)
        else:
            other_case.append((title, path, n + 1))
    return dict(
        md_section(path, lines, headings, i, whole=release_key(plain_title(headings[i][2])) is not None) for i in hits
    )


def headings_by_start(query: str, files: list[str]) -> dict[tuple[str, int, int], tuple[list[str], str, str]]:
    """The sections of the Markdown `files` whose heading starts with `query` and goes on after the end of a word, each
    with its subheadings, `path:line` and heading line: what stands for a query that nothing matches as a whole. Case is
    ignored. `#`s with a space after them give the level; `#Setup` is any level. Nothing for a release by its version,
    which is compared by that alone.
    """
    wanted = plain_title(query)
    if not wanted or version_alone(wanted):
        return {}
    marks = re.match(r"\s*(#+)\s", query)
    # No word goes on after the start, and `4` is no start of `4.9`.
    start = re.compile(re.escape(wanted) + r"(?!\w|(?<=\d)[.,]\d)", re.I)
    found: dict[tuple[str, int, int], tuple[list[str], str, str]] = {}
    seen: set[str] = set()
    for path in files:
        real = os.path.realpath(path)
        if real in seen or not os.path.isfile(path):
            continue
        seen.add(real)
        try:
            lines = md_lines(path)
        except OSError:
            continue  # markdown_sections() has said so
        headings = md_headings(lines)
        for i, (n, level, text) in enumerate(headings):
            title = plain_title(text)
            if (marks and level != len(marks[1])) or not start.match(title):
                continue
            span, below = md_section(path, lines, headings, i, whole=release_key(title) is not None)
            found[span] = below, f"{as_argument(rev_display(path))}:{n + 1}", lines[n].strip()
    return found


def several_headings(query: str, found: dict[tuple[str, int, int], tuple[list[str], str, str]]) -> str:
    """The not-found line for a `query` that starts several headings, those of headings_by_start(), and each of them."""
    places = [f"{place}: {heading}" for _, place, heading in found.values()]
    first = f" (first {LISTED} listed)" if len(places) > LISTED else ""
    said = f"readdef: not found: {query}; {len(places)} headings start so{first}; name one in full"
    return "\n".join([said, *places[:LISTED]])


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
    search = ["--files-with-matches", "--type-add", "doc:*.{[mM][dD],[mM][aA][rR][kK][dD][oO][wW][nN]}"]
    search += ["--type", "doc", "--ignore-case", "--fixed-strings"]
    for query in queries:  # the longest word of each: marks and links stand between words
        # A release is searched by its version's digits, not by a `v` or brackets the heading may not have.
        word = release_key(plain_title(query)) or query
        search += ["-e", max(re.findall(r"[^\W_]+", word), key=len, default="")]
    errors: list[str] = []
    files = matching(search, folders, errors=errors)
    if files is None:
        say_not_listed(folders, errors)
    else:
        say_rg_errors(errors)
    return sorted(not_stdin(normalized(file)) for file in files or [])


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
    asked: tuple[dict, dict, list[str] | None],
) -> dict[tuple[str, int, int], bool]:
    """The blocks to print, each with whether its source is printed; says which definitions are only listed. `asked`
    is definitions()'s first result, places() and the PATHs of the call. With PATHs, none of them included, a name
    with more than SHORT_ABOVE definitions, too many to print, can get short_answer(). With None for them, as for the
    suggestions of --near, and for a Markdown heading, the smallest are printed.
    """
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
            rest = sorted(
                set(walked) - set(taken),
                key=lambda s: (set_apart(s[0]), (name, *s) in variables, s[2] - s[1], s),
            )
            whole = fitting(rest, taken)
            listed = sorted((span for span in others + held if span not in whole), key=lambda s: set_apart(s[0]))
            # A name asked for is wanted: a next call for the only one left out costs more than printing it.
            if len(listed) == 1 and total_lines(walked) <= 2 * LINES:
                listed = []
        if listed:
            alike, what = (held, "variables") if set(listed) <= set(held) else (walked, "definitions")
            short = None
            found, at, given = asked
            if given is not None and what == "definitions" and len(walked) > SHORT_ABOVE:
                short = short_answer(request, walked, variables, (found, at, given))
            if short:
                # No source of this name; a block that something else of the call prints stays printed.
                source -= set(walked)
                line, listed = short
            else:
                source -= set(listed)
                of = f" of {len(alike)}" if len(listed) < len(alike) else ""
                first = f" (first {LISTED} listed)" if len(listed) > LISTED else ""
                why = f"{len(listed)}{of} {what}, {total_lines(listed)} lines, source not printed{first}"
                line, listed = f"readdef: {request}: {why}; name a file to see it", listed[:LISTED]
                qualify(name, listed, found, at)
            for span in listed:
                blocks.setdefault(span, False)
            print(line)
        blocks.update(dict.fromkeys(source, True))
        for path, a, b in source:
            CALL.asked_by.setdefault((os.path.realpath(path), a, b), request)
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
    found = (status for name in names for status in re.findall(STATUS % name, stderr, re.M))
    return [(slashed(path), why, language) for path, why, language in found]


def of_unused_plugin(path: str) -> bool:
    """Whether the suffix of `path` is one of a plug-in that was refused or cannot run."""
    suffix = os.path.splitext(path)[1][1:]
    refused = any(suffix in suffixes for _, suffixes in PLUGIN_ERRORS if suffixes)
    return refused or any(suffix in PLUGINS[name].suffixes for name in CALL.broken if name in PLUGINS)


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
    named = {normalized(path): path for path in paths if os.path.isfile(path)}
    # One line per file and language; with no rule for the language, or no line at all, nothing was searched.
    states = [(normalized(path), why) for path, why, _ in status_lines(stderr, paths)]
    skipped = {path: why for path, why in states if why not in ("", "emptyFile")}
    # ast-grep reads any file given by name, also a ripgrep candidate of a type that a folder walk passes over.
    for path in {normalized(path) for path in unwalked} - named.keys():
        skipped.pop(path, None)
    for path in named.keys() - {path for path, _ in states} - {normalized(path) for path in found}:
        unused = "its plug-in is not used, see the plug-in line below"
        skipped[path] = unused if of_unused_plugin(path) else "file type not covered"
    folders, groups = [], []
    for group in crashed:
        rest = []
        for path in group:
            if os.path.isdir(path):  # ast-grep walks it itself, so it cannot be split
                folders.append(path)
            elif normalized(path) in named:
                skipped[normalized(path)] = CRASHED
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


# The key in ast-grep's JSON that holds the whole source lines of a match.
LINES_KEY = b'"lines":"'


def without_lines(chunks: Iterable[bytes]) -> bytes:
    """ast-grep's JSON with the string of each "lines" emptied as it is read. Nothing reads it, and in a file of one
    long line, as minified JavaScript is, it is that line once for each match: gigabytes.
    """
    out, pending, inside = bytearray(), b"", False
    for chunk in chunks:
        data, at = pending + chunk, 0
        while at < len(data):
            if inside:
                quote = data.find(b'"', at)
                end = len(data) if quote < 0 else quote
                first = end
                while first > at and data[first - 1] == ord("\\"):
                    first -= 1
                escaping = (end - first) % 2  # an odd number of backslashes: the last one escapes what follows
                if quote < 0:
                    at = end - escaping  # that backslash is read again with the next chunk
                    break
                at, inside = quote + escaping, bool(escaping)
            elif (key := data.find(LINES_KEY, at)) >= 0:
                out += data[at : key + len(LINES_KEY)]
                at, inside = key + len(LINES_KEY), True
            else:
                kept = max(at, len(data) - len(LINES_KEY) + 1)  # the end may be the start of a key
                out += data[at:kept]
                at = kept
                break
        pending = data[at:]
    return bytes(out if inside else out + pending)


def room_for(config: str, rule_text: str) -> int:
    """The path characters of one ast-grep run with these rules and the configuration at `config`."""
    if os.name != "nt":
        return BATCH
    return WINDOWS_LINE - len(config) - (len(rule_text) if len(rule_text) <= LONG_RULES else 0)


def rules_in_a_file(command: list[str]) -> list[str]:
    """`command`, on Windows with long --inline-rules in a file instead: its command line has no room for them.
    As it is when that file cannot be written."""
    if os.name != "nt" or "--inline-rules" not in command:
        return command
    at = command.index("--inline-rules")
    rule_text = command[at + 1]
    if len(rule_text) <= LONG_RULES:
        return command
    if (file := temporary_file(rule_text, ".yml")) is None:
        return command
    return [*command[:at], "--rule", file, *command[at + 2 :]]


def temporary_file(text: str, suffix: str) -> str | None:
    """A file that holds `text`, in the temporary folder until answer() removes it; None when it cannot be written."""
    if text not in CALL.rule_files:
        import tempfile  # noqa: PLC0415 - here: only a long command line needs a file

        try:
            # Its name is known before it exists, so that a signal at any moment leaves a file to remove.
            CALL.rule_files[text] = os.path.join(tempfile.gettempdir(), f"readdef-{os.urandom(8).hex()}{suffix}")
            with open(CALL.rule_files[text], "x", encoding="utf-8") as f:
                f.write(text)
        except (OSError, UnicodeError):
            if file := CALL.rule_files.pop(text, None):  # not written whole: a later run does not read it
                with contextlib.suppress(OSError):
                    os.remove(file)
            return None
    return CALL.rule_files[text]


def run(command: list[str], cwd: str | None) -> subprocess.CompletedProcess[str]:
    """One run of ast-grep; in its output each "lines" is empty."""
    command = rules_in_a_file(command)
    # A file the C grammar cannot read can nest its tree so deep that matching overflows the 2 MiB of a thread.
    # glibc reserves 64 MiB of address space for each new malloc arena, up to 8 for each core: with 12 threads, the
    # most ast-grep starts by itself, a normal search then passes MEMORY. What the user has set for either wins.
    env = {"RUST_MIN_STACK": str(16 * 1024 * 1024), "MALLOC_ARENA_MAX": "4", **os.environ}
    import threading  # noqa: PLC0415 - here: a run without ast-grep needs none

    try:
        with subprocess.Popen(
            [program(command[0]), *command[1:]],
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            # The thread below starts after the fork.
            preexec_fn=functools.partial(confine, libc(), os.getpid()) if sys.platform == "linux" else None,  # noqa: PLW1509
        ) as process:
            assert process.stdout and process.stderr
            errors = io.TextIOWrapper(process.stderr, encoding="utf-8", errors="replace")
            said: list[str] = []
            # stderr is read beside stdout: a full pipe of either would stop ast-grep.
            reader = threading.Thread(target=lambda: said.append(errors.read()), daemon=True)
            try:
                reader.start()
                read = process.stdout.read
                stdout = without_lines(iter(lambda: read(1 << 20), b"")).decode(errors="replace")
                reader.join()
            except BaseException:  # also a signal: ast-grep does not run on
                process.kill()
                raise
        return subprocess.CompletedProcess(command, process.returncode, stdout, "".join(said))
    except OSError as e:
        why = f"cannot run ast-grep (is it installed and on PATH?): {e.strerror}"
        # The rules are one argument and grow with the names; Linux takes at most 128 KiB in one.
        if e.errno == errno.E2BIG:
            why = "too many or too long names for one search; give fewer or shorter ones"
        raise ScanError(why, f"readdef: {why}\n") from e
    except MemoryError:
        why = "ran out of memory reading ast-grep's answer"
        raise ScanError(why, f"readdef: {why}\n") from None


def widened(a: dict, b: dict) -> dict:
    """The range of ast-grep that holds both `a` and `b`."""

    def place(at: dict) -> tuple[int, int]:
        return at["line"], at["column"]

    first = min(a, b, key=lambda r: place(r["start"]))
    last = max(a, b, key=lambda r: place(r["end"]))
    offsets = {"start": first["byteOffset"]["start"], "end": last["byteOffset"]["end"]}
    return {"start": first["start"], "end": last["end"], "byteOffset": offsets}


def matches_of(stdout: str) -> tuple[list[dict], list[dict]]:
    """The matches in ast-grep's JSON; each has the lines to print as its range. The second value holds the matches
    of the -error rules of rules(): the nodes of a file that the grammar could not parse, kept apart so that no
    definition is seen in them."""
    matches = json.loads(stdout)
    errors = [m for m in matches if m.get("ruleId", "").endswith("-error")]
    matches = [m for m in matches if not m.get("ruleId", "").endswith("-error")]
    for m in errors:
        m["file"] = slashed(m["file"])
    for m in matches:
        m["file"] = slashed(m["file"])
        if "metaVariables" in m:  # a match of root_rules() has none
            single = m["metaVariables"]["single"]
            # The statement around the name: S of a variable, see is_variable(), F of a function.
            m["range"] = single.get("S", single.get("F", m))["range"]
            # A plug-in's rule can hold the name outside what it matches, as with `inside`: the lines reach it.
            if m.get("ruleId", "").split("-")[0] in PLUGINS and (node := single.get("N")):
                m["range"] = widened(m["range"], node["range"])
    return list(filter(file_level, matches)), errors


def has_ignore_comment(path: str) -> bool:
    """Whether the file `path`, of a type that ast-grep searches, has a comment that unignored() changes; False when it
    cannot be read.
    """
    suffix = os.path.splitext(path)[1][1:]
    if (suffix not in WALKED and suffix.lower() not in WALKED) or not os.path.isfile(path):
        return False
    try:
        with open(path, "rb") as f:
            data = f.read()
        return unignored(data, suffix) != data
    except (OSError, MemoryError):
        return False


def unignored(data: bytes, suffix: str) -> bytes:
    """`data` with the IGNORE_WORD of each comment spelled so that ast-grep does not know it, at the same length: every
    line and column stays. Only where a comment can start before the word with no letter between, so that a string or
    a name as a bash function's `ast-grep-ignore` stays.

    A plug-in does not say how all its comments start: in a file with its `suffix`, any mark but a letter counts.
    shortcut: a marker that is a word, as `REM`, is not seen; read it from the plug-in when one has that.
    """
    plugin = any(suffix in p.suffixes for p in PLUGINS.values())
    at, out = data.find(IGNORE_WORD), None
    while at >= 0:
        start = at
        while start and not data[start - 1 : start].isalpha():  # no further than the word before
            start -= 1
        openers = (b"#", b"//", b"/*", b"<!--", b"-->")
        if any(data.find(opener, start, at) >= 0 for opener in openers) or (plugin and data[start:at].strip()):
            out = bytearray(data) if out is None else out
            out[at + IGNORE_WORD.index(b"-ignore")] = ord("_")
        at = data.find(IGNORE_WORD, at + len(IGNORE_WORD))
    return data if out is None else bytes(out)


def scan(
    command: list[str], targets: list[str], room: int, cwd: str | None = None
) -> tuple[list[dict], str, list[list[str]], list[dict]]:
    """scan_as_is(), with each file that has an ignore comment, named or in a folder, searched as a copy without it.
    With plug-ins, the files with a match are noted for read_comments().
    """

    def there(path: str) -> str:
        return os.path.join(cwd or "", path)

    folders = [target for target in targets if os.path.isdir(there(target))]
    inside: list[str] | None = []
    if folders:  # ast-grep walks them itself: rg says which files in them have the word
        word = IGNORE_WORD.decode()
        search = ["--files-with-matches", "--text", "--fixed-strings", "-e", word, "--", *folders]
        inside = ripgrep(search, cwd, errors=[])
    copied: dict[str, str] = {}  # real path -> one spelling, that of a target when it is one
    for path in [*targets, *(inside or [])]:
        if has_ignore_comment(there(path)):
            copied.setdefault(os.path.realpath(there(path)), path)
    if not copied:
        return noted_files(scan_as_is(command, targets, room, cwd), cwd)
    import tempfile  # noqa: PLC0415 - here: only an ignore comment needs it

    scripts = {path: os.path.splitext(path)[1][1:] for path in copied.values()}
    try:  # kept safe against a signal as in_temporary_folder()
        folder = os.path.join(tempfile.gettempdir(), f"readdef-{os.urandom(8).hex()}")
        try:
            os.mkdir(folder, 0o700)
            more, lines, unsearched, worse = scan_scripts(command, folder, room, scripts, cwd)
        finally:
            try:
                shutil.rmtree(folder, ignore_errors=True)
            finally:  # again: a first signal may have cut that short, and no further one can
                shutil.rmtree(folder, ignore_errors=True)
    except OSError:
        # shortcut: without a writable temporary folder what the comments hide is not found, and nothing says so; say
        # it when that is met.
        return noted_files(scan_as_is(command, targets, room, cwd), cwd)
    rest = [target for target in targets if os.path.realpath(there(target)) not in copied]
    matches, stderr, lost, errors = scan_as_is(command, rest, room, cwd)
    if folders:  # what a walk found in a copied file is in the copy's matches too
        matches = [m for m in matches if os.path.realpath(there(m["file"])) not in copied]
        errors = [m for m in errors if os.path.realpath(there(m["file"])) not in copied]
    return noted_files((matches + more, stderr + lines, lost + unsearched, errors + worse), cwd)


def noted_files(
    found: tuple[list[dict], str, list[list[str]], list[dict]], cwd: str | None
) -> tuple[list[dict], str, list[list[str]], list[dict]]:
    """`found`, what a scan returns, with the files of its matches noted where a plug-in may ask for their comments."""
    if PARSED_COMMENTS and cwd is None:  # under another folder the paths are those of copies
        CALL.match_files.update(m["file"] for m in found[0])
    return found


def scan_as_is(
    command: list[str], targets: list[str], room: int, cwd: str | None = None
) -> tuple[list[dict], str, list[list[str]], list[dict]]:
    """scan_batches(), with what the plug-ins add to the run, where there are any: see scan_with_plugins()."""
    if PLUGINS:
        return scan_with_plugins(command, targets, room, cwd)
    return scan_batches(command, targets, room, cwd)


def rule_language(doc: str) -> str:
    """The language of one document of the rules."""
    m = re.search(r"language: (\w+)", doc)
    return m[1] if m else ""


def plugin_command(command: list[str], rule_text: str, config: str, names: set[str]) -> list[str]:
    """`command` with the rules `rule_text` and, written to `config`, the configuration of the plug-ins `names`."""
    globs = ["cpp: ['*.h']"]
    libraries = []
    for name in sorted(names):
        plugin = PLUGINS[name]
        extensions = json.dumps(plugin.suffixes)
        if plugin.library:
            parts = [f"libraryPath: {json.dumps(plugin.library)}", f"extensions: {extensions}"]
            parts += [f"expandoChar: {json.dumps(plugin.expando_char)}"] if plugin.expando_char else []
            parts += [f"languageSymbol: {plugin.symbol}"] if plugin.symbol else []
            libraries.append(f"{name}: {{{', '.join(parts)}}}")
        else:
            globs.append(f"{name}: {json.dumps([f'*.{suffix}' for suffix in plugin.suffixes])}")
    with contextlib.suppress(FileNotFoundError):
        os.remove(config)  # of a run before this one
    # It names the native library to load: a new file, for its owner alone.
    with open(config, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
        f.write(f"languageGlobs: {{{', '.join(globs)}}}\n")
        if libraries:
            f.write(f"customLanguages: {{{', '.join(libraries)}}}\n")
    new = list(command)
    new[new.index("--inline-rules") + 1] = rule_text
    new[new.index("--config") + 1] = config
    if libraries:
        new[2:2] = ["--custom-languages", "allow"]
    return new


def crash_reason(code: int) -> str:
    return f"ast-grep crashed with its grammar (status {code})"


def of_plugin(language: str, path: str) -> bool:
    """False for the language of a plug-in and a file without one of its suffixes."""
    plugin = PLUGINS.get(language)
    return plugin is None or os.path.splitext(path)[1][1:] in plugin.suffixes


def only_plugin_files(matches: list[dict], stderr: str) -> tuple[list[dict], str]:
    """Without what the rules of a plug-in found in a file without one of its suffixes, and without that file's status
    line, so that it is said to be of a type that is not covered. ast-grep reads more of a language than a plug-in
    names, as Ruby's .gemspec.
    """
    # A file name can hold a line break.
    status = r"(?ms)^sg: entity\|file\|((?:(?!sg: entity).)*?): language=(\w+),appliedRuleCount=\d+\n"
    stderr = re.sub(status, lambda m: m[0] if of_plugin(m[2].lower(), m[1]) else "", stderr)
    return [m for m in matches if of_plugin(m.get("ruleId", "").split("-")[0], m["file"])], stderr


def scan_with_plugins(
    command: list[str], targets: list[str], room: int, cwd: str | None
) -> tuple[list[dict], str, list[list[str]], list[dict]]:
    """scan_batches() for a call with plug-ins. The run gets the rules and the configuration of the plug-ins whose files
    may be among `targets`, and the rules of no other one. When it then fails, each is tried alone: one that cannot run
    is said in CALL.broken and the run made again without it. One of which only the comment kinds are wrong stays, is
    said in CALL.bad_comments, and the run is made again without its comment rule.
    """
    folders = any(os.path.isdir(os.path.join(cwd or "", target)) for target in targets)
    suffixes = {os.path.splitext(target)[1][1:] for target in targets}
    wanted = {
        name
        for name, plugin in PLUGINS.items()
        if name not in CALL.broken and (folders or suffixes.intersection(plugin.suffixes))
    }
    docs = command[command.index("--inline-rules") + 1].split("\n---\n")
    unusable = tuple(f"{{id: {name}-comment," for name in CALL.bad_comments)
    docs = [doc for doc in docs if not doc.startswith(unusable)]
    kept = [doc for doc in docs if rule_language(doc) not in PLUGINS or rule_language(doc) in wanted]
    if not kept:
        return [], "", [], []
    rule_text = "\n---\n".join(kept)
    if not wanted:
        new = list(command)
        new[new.index("--inline-rules") + 1] = rule_text
        return scan_batches(new, targets, room, cwd)
    import tempfile  # noqa: PLC0415 - here: only a plug-in needs it

    # A name of our own, known before the file exists, so that a signal at any moment leaves a file to remove.
    config = os.path.join(tempfile.gettempdir(), f"readdef-{os.urandom(8).hex()}.yml")
    try:
        try:
            new = plugin_command(command, rule_text, config, wanted)
        except OSError:
            for name in wanted:
                CALL.broken[name] = f"readdef: plug-in {name}: no temporary folder for its configuration"
            return scan_with_plugins(command, targets, room, cwd)
        try:
            matches, stderr, lost, errors = scan_batches(new, targets, room, cwd)
        except ScanError:
            broken, dead = {}, set()
            known = len(CALL.bad_comments)
            for name in sorted(wanted):
                own = [doc for doc in docs if rule_language(doc) == name]
                if not own:
                    own = [f"{{id: {name}-error, language: {name}, rule: {{kind: ERROR}}}}"]
                probe = run([*plugin_command(command, "\n---\n".join(own), config, {name}), os.devnull], cwd)
                if probe.returncode not in (0, 1):
                    why = [line.strip() for line in probe.stderr.splitlines() if line.strip()]
                    reason = next((line for line in reversed(why) if "\u2570" in line), why[-1] if why else "")
                    reason = reason.lstrip("\u2570\u25bb ")  # the marks before ast-grep's cause
                    # Of a regex, the cause is on a line of its own, after the pattern.
                    if reason.endswith(":") and (cause := next((s for s in why if s.startswith("error: ")), "")):
                        reason = f"{reason} {cause.removeprefix('error: ')}"
                    if crashed(probe.returncode) or not reason:  # what a crash leaves is no reason
                        reason = crash_reason(probe.returncode)
                    # The rules of comment_rules() alone: with any other kind, do these comment kinds still fail?
                    if name in COMMENT_KINDS and all(doc.startswith(f"{{id: {name}-comment,") for doc in own):
                        plain = f"{{id: {name}-error, language: {name}, rule: {{kind: ERROR}}}}"
                        if run([*plugin_command(command, plain, config, {name}), os.devnull], cwd).returncode in (0, 1):
                            CALL.bad_comments[name] = f"readdef: plug-in {name}: comments.kinds is wrong: {reason}"
                            continue
                    broken[name] = f"readdef: plug-in {name} cannot run: {reason}"
            if not broken and len(CALL.bad_comments) == known:
                raise
            CALL.broken.update(broken)
        else:
            # A file that a grammar crashes on is isolated, see scan_batches(), and said as any such file. Only a
            # group that was not split, as after CRASHES runs or of a folder, takes other files along: there the
            # plug-in whose own rules crash on it is left out.
            mixed = [group for group in lost if len(group) > 1 or os.path.isdir(os.path.join(cwd or "", group[0]))]
            broken, dead = {}, set()
            for name in sorted(wanted) if mixed else ():
                own = [doc for doc in docs if rule_language(doc) == name]
                if PLUGINS[name].library and own:
                    alone = plugin_command(command, "\n---\n".join(own), config, {name})
                    # Group by group: all that was lost may not fit in one command line.
                    if code := next((c for group in mixed if crashed(c := run(alone + group, cwd).returncode)), 0):
                        broken[name] = f"readdef: plug-in {name} cannot run: {crash_reason(code)}"
                        dead.update(PLUGINS[name].suffixes)
            if not broken:
                matches, stderr = only_plugin_files(matches, stderr)
                return matches, stderr, lost, errors
            CALL.broken.update(broken)
    finally:
        with contextlib.suppress(OSError):
            os.remove(config)
    # Without the plug-ins that cannot run. The files of one that crashed are lost, not of a type that is not read.
    left = [
        target
        for target in targets
        if os.path.splitext(target)[1][1:] in dead and not os.path.isdir(os.path.join(cwd or "", target))
    ]
    rest = [target for target in targets if target not in set(left)]
    matches, stderr, lost, errors = scan_with_plugins(command, rest, room, cwd) if rest else ([], "", [], [])
    return matches, stderr, lost + ([left] if left else []), errors


def scan_batches(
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
        if crashed(r.returncode) and (crashes or not crashed(run([*command, os.devnull], cwd).returncode)):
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


def no_config() -> str:
    """The path of an empty configuration for ast-grep, so that it reads no sgconfig.yml of the searched project.

    ast-grep on Windows cannot read NUL as one (os error 87): there it is an empty file, which answer() removes.
    When that cannot be written, NUL all the same, which ast-grep
    refuses with its own message.
    """
    if os.name != "nt":
        return os.devnull
    if not CALL.no_config:
        import tempfile  # noqa: PLC0415 - here: only Windows needs a file

        try:
            # Its name is known before it exists, so that a signal at any moment leaves a file to remove.
            CALL.no_config.append(os.path.join(tempfile.gettempdir(), f"readdef-{os.urandom(8).hex()}.yml"))
            with open(CALL.no_config[0], "x"):
                pass
        except OSError:
            CALL.no_config.clear()
            return os.devnull
    return CALL.no_config[0]


def error_spans(files: list[str]) -> None:
    """Record into CALL.syntax the nodes that the grammar could not parse in `files`, by one ast-grep run with only
    their -error rules: the files whose blocks are printed, or that hold a name that is not found. Done here and not in
    the searches, whose rules would cost every node of every file searched. What fails here is not said: a warning
    must not change the rest of the output or the exit code."""
    files = [file for file in files if has_definitions(file) and os.path.realpath(file) not in CALL.checked]
    if files:
        scan_files(files, error_rules(present_languages(files)), lambda _, errors: record_syntax(errors, files))


def scan_files(files: list[str], rule_text: str, found: Callable[[list[dict], list[dict]], None]) -> None:
    """One ast-grep run of `rule_text` over `files`, scripts among them; `found` gets the matches and those of the
    -error rules, their paths as normalized() spells them. Nothing is said, and `found` is not called, when it fails.
    """
    import tempfile  # noqa: PLC0415 - here: only a printed block or a name not found needs it

    command = ["ast-grep", "scan", "--inline-rules", rule_text, "--json=compact"]
    command += ["--no-ignore", "hidden"]
    scripts = {path: suffix for path in files if (suffix := script_suffix(path))}
    plain = [path for path in files if path not in scripts]

    def run_in(folder: str | None) -> None:
        if folder is None:
            config = no_config()
        else:
            config = os.path.join(folder, "sgconfig.yml")
            with open(config, "w") as f:
                f.write(CONFIG)  # as the searches read it: a .h file as C++
        room = room_for(config, rule_text)
        try:
            matches, _, _, errors = scan([*command, "--config", config, "--"], plain, room)
            if scripts and folder is not None:
                more, _, _, bad = scan_scripts([*command, "--config", config], folder, room, scripts)
                matches += more
                errors += bad
            found(matches, errors)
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
    command: list[str], folder: str | None, room: int, scripts: dict[str, str], cwd: str | None = None
) -> tuple[list[dict], str, list[list[str]], list[dict]]:
    """scan() of copies in `folder`: of files that ast-grep cannot tell the language of, which get the suffix, and of
    files with an ignore comment. A copy has none, see unignored().

    `scripts` is path -> suffix, the paths relative to `cwd`. Matches, status lines, what crashed ast-grep and the
    -error matches have the paths of the files.
    """
    copies: dict[str, str] = {}
    unread = ""
    for n, (path, suffix) in enumerate(scripts.items()):
        why = "noTemporaryFolder"
        if folder is not None:
            try:
                with open(os.path.join(cwd or "", path), "rb") as f:
                    data = unignored(f.read(), suffix)
            except (OSError, MemoryError):
                why = "unreadable"
            else:
                copy = f"script{n}.{suffix}"
                with open(os.path.join(folder, copy), "wb") as f:
                    f.write(data)
                copies[copy] = normalized(path)  # as ast-grep spells a path
                continue
        unread += f"sg: entity|file|{path}: skipped={why}\n"
    # Not scan(), which would copy again a file that has the word outside a comment.
    matches, stderr, lost, errors = scan_as_is(command, list(copies), room, cwd=folder)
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


def stop(number: int, frame: object) -> None:
    """End with an exception, so that the temporary folder is removed; a further signal does not cut that short."""
    if hasattr(signal, "pthread_sigmask"):  # at once: signals in quick succession nest this function
        signal.pthread_sigmask(signal.SIG_BLOCK, STOPPED)
    for other in STOPPED:
        signal.signal(other, signal.SIG_IGN)
    sys.exit(128 + number)


class BadUse(Exception):
    """Arguments that cannot be followed; the argument is the message to print. It notes that the call was bad use,
    which keeps its exit code 2 whatever is printed."""

    def __init__(self, line: str) -> None:
        CALL.bad_use.append(line)
        super().__init__(line)


# The options that switch the whole call, kept in the trial command of unknown_option().
MODES = frozenset({"-e", "--outline", "--callers", "--call-lines", "--near", "--names", "--signatures"})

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
    names = NAME_WORDS.findall(a)
    return bool(names) and all(valid_name(name) for name in names)


def unknown_option(arg: str, argv: list[str]) -> str:
    """The one line for an option readdef does not know: with the command without the unknown options when every
    argument left is a real name or path, so that the suggestion does what was meant; when that cannot be known —
    an option with a value, a leftover that is no name or path, or nothing but mode flags, which would be a bad use
    itself — the valid forms in one short line instead."""
    rest = [a for a in argv if not a.startswith("-") or a in MODES]
    if not rest or all(a in MODES for a in rest):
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


PATTERN = lazy(r"(?![-~])[A-Za-z_$*?+@!^~][A-Za-z0-9_$*?+@!^~-]*")


def is_pattern(name: str) -> bool:
    """Whether `name` is a pattern for definition names: `*` and `?` among name characters, not alone."""
    return (
        bool(PATTERN.fullmatch(name)) and any(c in name for c in "*?") and any(c.isalnum() or c in "_$" for c in name)
    )


# The prefix of a Rust raw identifier, which names the same thing with or without it.
RAW_PREFIX = lazy(r"(?<![\w$])r#(?=[A-Za-z_])")


def name_rx(name: str) -> str:
    """The regex source that matches `name`: a name escaped, a pattern with `*` and `?` translated."""
    if not is_pattern(name):
        return re.escape(name)
    return "".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in name)


def name_part(part: str) -> bool:
    """Whether `part` is spelled as a name in some language."""
    return bool(NAME.fullmatch(part) or SHELL_NAME.fullmatch(part))


def valid_name(name: str, *, on_disk: bool = True) -> bool:
    """Whether `name` is a name or a `Class.method`, its last part possibly a pattern with `*` and `?`. One that only
    bash spells so is none when it is a file or folder, or a glob that matches some; without `on_disk`, the spelling
    alone decides.
    """
    *outer, last = SEPARATOR.split(name)
    if not (all(map(name_part, outer)) and (name_part(last) or is_pattern(last))):
        return False
    if all(NAME.fullmatch(part) for part in outer) and (
        NAME.fullmatch(last) or (is_pattern(last) and not SHELL_CHARS.search(last))
    ):
        return True
    return not (on_disk and (os.path.lexists(name) or (has_glob(name) and expand_glob(name))))


# FILE:NAME and FILE:a,b: the names are looked up in that file alone. The last single colon splits, so a Windows drive
# letter and a FILE with a colon stay part of FILE.
_WORD = r"(?:`[^`\n]*`|[^\s:,`])+"
_NAME = rf"{_WORD}(?:::{_WORD})*"
FILE_NAMES = lazy(rf"(.*[^:]):({_NAME}(?:[,\s]+{_NAME})*)[,\s]*")


def file_like(file: str) -> bool:
    """Whether the text before the colon of a FILE:NAME reads as a file: it is there, ends like a source file, or is a
    glob, which main() refuses. A glob has a `/` or starts with `*` and holds no space: other text with `*`, `?` or
    `[` is not taken for one.
    """
    if os.path.exists(file) or os.path.splitext(file)[1][1:] in PATH_SUFFIXES:
        return True
    return has_glob(file) and ("/" in file or os.sep in file or file.startswith("*")) and not re.search(r"\s", file)


def several_file_names(arg: str) -> bool:
    """Whether `arg` holds more than one FILE:NAME or FILE:LINE, which is refused: each is its own argument."""
    if ":" not in arg or arg.startswith(("-", "#")) or os.path.exists(arg):
        return False
    if (m := FILE_NAMES.fullmatch(arg)) and os.path.isfile(m[1]):
        return False  # a FILE with a space or colon in it
    parts = [word.rpartition(":") for word in re.split(r"[,\s]+", arg)]
    found = [f for f, _, n in parts if f and n[:1] not in ("", "/", "\\") and not f.endswith(":") and file_like(f)]
    return len(found) > 1


def scoped_in(arg: str) -> tuple[str, list[str], list[str]] | None:
    """FILE, its names and the lines for what stands among them and is no name, of a FILE:NAME[,NAME...] argument;
    else None, also when it holds no name at all: a FILE:LINE, a REF:path, or files alone, see only_files(). The NAME
    of a Markdown file may be one heading, written with its `#`s.
    """
    if arg.startswith(("-", "#")) or os.path.exists(arg):
        return None
    # Before FILE:LINE and several FILE:NAMEs: a heading such as `## Chapter 3:16` reads as both.
    heading = re.fullmatch(r"(.+?):\s*(#.*)", arg)
    if (
        heading
        and heading[1].lower().endswith(MARKDOWN)
        and plain_title(heading[2])
        # One that is not there is said to be missing; a text with a space may be a heading itself.
        and (os.path.isfile(heading[1]) or not re.search(r"\s", heading[1]))
    ):
        return heading[1], [heading[2]], []
    m = FILE_NAMES.fullmatch(arg)
    if not m or LOCATION.fullmatch(arg) or several_file_names(arg):
        return None
    file, tail = m[1], m[2]
    # A FILE that is not there and has a space, with words after the colon, is a text such as a heading.
    if not file_like(file) or (not os.path.exists(file) and re.search(r"\s", file) and re.search(r"\s", tail)):
        return None
    names: list[str] = []
    lines: list[str] = []
    for word in NAME_WORDS.findall(tail):
        if (table := TOML_TABLE.fullmatch(word)) and not os.path.lexists(word):
            word = table[1]
        # A file beside FILE, not spelled as a path: a suffix readdef does not know, as in `x.def`. A name without
        # a suffix, as `main` beside a binary, stays one.
        if (os.path.splitext(word)[1] or looks_like_path(word)) and is_file_of(word, file):
            lines.append(not_a_name(file, word))
        elif not word.strip("#"):
            continue  # the #s of a heading, which only a Markdown FILE takes
        elif (valid_name(word) or (language_of(file) == "bash" and SHELL_NAME.fullmatch(word))) and not looks_like_path(
            word
        ):
            names.append(word)
        else:
            lines.append(f"readdef: {shown(file)}:{shown(word)}: {shown(word)} is not a name, and no such file")
    return (file, list(dict.fromkeys(names)), lines) if names else None


def name_list(arg: str) -> tuple[list[str], bool]:
    """The words of `arg` as names, and whether it is a list of names."""
    names = [RAW_PREFIX.sub("", part) for part in NAME_WORDS.findall(arg)]
    valid = bool(names) and all(valid_name(name, on_disk=not isinstance(arg, Named)) for name in names)
    # Words with spaces between them, as `read-only mode`, are names only when each is an identifier.
    if valid and len(names) > 1 and len(arg.split()) > 1:
        parts = [part for name in names for part in SEPARATOR.split(name) if part[:1] != "`"]
        valid = all(IDENT.fullmatch(part) for part in parts)
    return names, valid


def called_name(arg: str) -> str:
    """NAME when `arg` is NAME followed by parameters, as `fromJson(JsonReader, Type)`, and neither a name as it
    stands, as `operator()`, nor a file; else "".
    """
    m = CALLED.fullmatch(arg)
    return m[1] if m and not valid_name(arg) and (isinstance(arg, Named) or not os.path.lexists(arg)) else ""


class Named(str):
    """A value of `names` or `calls` of readdef-mcp that is spelled as a name: it is looked up as one, and is no path
    whatever the current folder holds.
    """


def bare_name(arg: str) -> bool:
    """Whether `arg` is spelled as a name, a heading or a release, and not as a path, FILE:NAME, FILE:LINE or REF:path,
    whatever is on disk.
    """
    if arg.startswith("#"):
        return True
    if looks_like_path(arg) or LOCATION.fullmatch(arg) or split_rev_path(arg):
        return False
    if several_file_names(arg) or scoped_in(arg):
        return False
    if CALLED.fullmatch(arg) or release_key(plain_title(arg)) or len(arg.split()) > 1:
        return True
    words = [RAW_PREFIX.sub("", word) for word in NAME_WORDS.findall(arg)]
    return bool(words) and all(valid_name(word, on_disk=False) for word in words)


def marked(words: list[str], start: int, count: int) -> list[str]:
    """`words` with those of the `count` from `start` that are spelled as names marked as Named."""
    end = start + count
    return [*words[:start], *(Named(w) if bare_name(w) else w for w in words[start:end]), *words[end:]]


def has_heading(heading: str, paths: list[str]) -> bool:
    """Whether a Markdown file among `paths`, or under a folder of them, has `heading`."""
    files = [path for path in paths if path.lower().endswith(MARKDOWN) and os.path.isfile(path)]
    folders = [path for path in paths if os.path.isdir(path)]
    others = markdown_files(folders, [heading]) if folders else []
    return bool(markdown_sections([heading], files, others, [heading], set())[0])


def looked_up(arg: str, *, markdown: bool) -> bool:
    """Whether arguments() looks `arg` up in the paths, as a name or a heading: the MCP tool leaves out paths that
    nothing is looked up in. `markdown`: a Markdown file is among the arguments.
    """
    if bare_name(arg):
        return True
    m = FILE_NAMES.fullmatch(arg) or LOCATION.fullmatch(arg)
    if m and re.search(r"\s", m[1]) and not (os.path.exists(m[1]) or "/" in m[1] or os.sep in m[1]):
        # A heading such as `Chapter 3:16` reads as a FILE:LINE. Only beside a Markdown file is it one to look up:
        # with other paths kept, the files among them are printed whole.
        return markdown
    if several_file_names(arg) or scoped_in(arg) or LOCATION.fullmatch(arg):
        return False
    if called_name(arg):
        return True
    # What is spelled as a path is one, but for words that a Markdown file makes a heading.
    if looks_like_path(arg):
        return markdown and len(arg.split()) > 1 and not os.path.exists(arg)
    # A name, a heading or a release; anything else is taken for a path.
    return len(arg.split()) > 1 or name_list(arg)[1] or bool(release_key(plain_title(arg)))


def file_ranges(argv: list[str]) -> list[str]:
    """`FILE A B` as `FILE:A-B`: two line numbers after an existing file are its range, unless files so named exist."""
    out: list[str] = []
    i = 0
    while i < len(argv):
        if (
            i + 2 < len(argv)
            and not isinstance(argv[i], Named)
            and os.path.isfile(argv[i])
            and all(re.fullmatch(r"\d+", argv[i + k]) and not os.path.lexists(argv[i + k]) for k in (1, 2))
        ):
            out.append(f"{argv[i]}:{argv[i + 1]}-{argv[i + 2]}")
            i += 3
        else:
            out.append(argv[i])
            i += 1
    return out


def arguments(
    argv: list[str],
    scoped: dict[str, list[str]],
    others: list[str] | None = None,
    called: dict[str, str] | None = None,
) -> tuple[list[str], list[str], list[str], list[tuple[str, int, int | None]], dict[str, str], dict[str, str]]:
    """The names asked for, the headings, the paths, the file, line and last line of each FILE:LINE (None but for a
    range, 0 for the whole file, -1 for one that runs to the end or starts from it), for each name that is also an
    existing file readdef does not parse, that file, and for each name that is also an existing folder, that folder —
    the folder named first with a name after it stays a path, a bare one prints its files when the name is not
    found. Without a name or heading, a PATH that is a file is among the locations, as lines 1 to 0 (its last), and
    not among the paths. A path may not exist: see missing_path(). Globs are expanded before this reads them.
    The names of each FILE:NAME are put in `scoped`, by file, and the lines for what is wrong in one in `others`.
    A NAME followed by parameters is a request for NAME, and `called` gets the argument as typed, by NAME.
    """
    requests: list[str] = []
    headings: list[str] = []
    paths: list[str] = []
    locations: list[tuple[str, int, int | None]] = []
    files: dict[str, str] = {}
    folders: dict[str, str] = {}
    others = [] if others is None else others
    if argv[:1] in (["-h"], ["--help"]):
        raise BadUse(USAGE)
    argv = file_ranges(argv)
    argv = expand_glob_args(argv)
    # When the arguments are all existing files readdef does not parse, all of them are printed whole, however they
    # are spelled and whether they are separated by spaces or commas. One argument alone keeps the rule below: it is
    # looked up as a name first, and a definition that is found wins.
    parts = [part for arg in argv for part in re.split(r"[,\s]+", arg) if part]
    if (
        len(parts) > 1
        and not any(isinstance(arg, Named) for arg in argv)
        and all(os.path.isfile(part) and not language_of(part) and not part.startswith(("-", "#")) for part in parts)
    ):
        return [], [], [], [(not_stdin(part), 1, 0) for part in dict.fromkeys(parts)], {}, {}
    # A folder named first, with a name after it, is a path and is looked up as a name too: a real definition wins,
    # and when none is found it stays the path, so `src parse` looks up parse under src.
    folder_first = (
        len(argv) > 1
        and not isinstance(argv[0], Named)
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
        on_disk = not isinstance(arg, Named)  # a Named value is no file or folder, also when one is called so
        if several_file_names(arg):
            others.append(f"readdef: {shown(arg)}: give each FILE:NAME as its own argument")
        elif found := scoped_in(arg):
            file, names, lines = found
            scoped[not_stdin(file)] = list(dict.fromkeys([*scoped.get(not_stdin(file), []), *names]))
            others += lines
        elif on_disk and os.path.exists(arg) and (i or pathlike):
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
        elif (m := re.fullmatch(r"(.+?):\s*#+\s*", arg)) and m[1].lower().endswith(MARKDOWN):
            example = quoted(f"{m[1]}:## Setup")
            others.append(f"readdef: {shown(arg)}: give the heading's words after the #, as in {example}")
        # With a newline before the last character of its file, an argument is a location only of a file that is there.
        elif (m := LOCATION.fullmatch(arg)) and ("\n" not in m[1][:-1] or os.path.isfile(m[1])):
            locations += [(not_stdin(m[1]), *spot) for spot in spots_of(m[2])]
        elif arg in CALL.rev_errors:
            paths.append(arg)  # resolve_rev_args() says why it is not read
        elif len(arg.split()) == 1 and (name := called_name(arg)):
            # With a space it is a heading first: main() takes it for a name when no file has that heading.
            requests.append(name)
            if called is not None:
                called[name] = arg
        else:
            names, valid = name_list(arg)
            # A quoted argument with a space: names, unless a Markdown file is named or it is no list of names.
            if arg[:1] != "-" and len(arg.split()) > 1 and (markdown or not (valid or pathlike)):
                headings.append(arg)
            elif valid and not pathlike:
                requests += names
                # A name that is also an existing file readdef does not parse prints that file when it is not found.
                if on_disk and len(names) == 1 and os.path.isfile(arg) and not language_of(arg):
                    files[names[0]] = not_stdin(arg)
                # A name that is also an existing folder prints the folder's files when it is not found.
                if on_disk and len(names) == 1 and os.path.isdir(arg):
                    folders[names[0]] = not_stdin(arg)
            elif on_disk and arg[:1] != "-" and os.path.isfile(arg) and not language_of(arg):
                # An existing file readdef does not parse, named as no name can be: a file, as a later one is.
                paths.append(not_stdin(arg))
                locations.append((paths[-1], 1, 0))
            elif not pathlike and arg[:1] != "-" and release_key(plain_title(arg)):
                # A release by its version, as a heading query: `1.2.3`, `v1.2.3`, `[1.2.3]`, `[Unreleased]`.
                headings.append(arg)
            elif pathlike or (i and arg[:1] != "-" and not (names and valid)):
                paths.append(arg)  # it does not exist
            elif table := TOML_TABLE.fullmatch(arg):
                # TOML is not parsed: looked up as the name in the brackets, so it is found or said to be missing.
                requests.append(table[1])
            elif arg in ("--agents", "--version"):
                raise BadUse(USAGE)  # known alone; with other arguments it is bad use
            else:
                raise BadUse(unknown_option(arg, argv) if arg[:1] == "-" else USAGE)
    # The folder of the first name, given again as a PATH, is one: it limits the search as any other does.
    if not folder_first and argv and normalized(argv[0]) in {normalized(path) for path in paths}:
        folders.pop(argv[0], None)
    if requests or headings:  # a file is then only a place to search
        locations = [location for location in locations if location[2] != 0]
    elif scoped or others:  # a folder is where plain names are looked up, and there are none
        paths = [path for path in paths if not os.path.isdir(path)]
    else:
        paths = [path for path in paths if not os.path.isfile(path)]
        if not paths and not locations:
            raise BadUse(USAGE)
    return list(dict.fromkeys(requests)), list(dict.fromkeys(headings)), paths, locations, files, folders


def file_list(folders: list[str], errors: list[str] | None = None) -> list[str] | None:
    """The files under `folders` that ripgrep lists, hidden ones too, as matching() does; with `errors`, the lines
    ripgrep gave for what it could not list, without its `rg: ` prefix. None when they cannot be listed: the last of
    those lines then says why.
    """
    found = matching(["--files"], folders, errors=[] if errors is None else errors)
    return None if found is None else [normalized(file) for file in found]  # as ast-grep


def folder_lists(folders: list[str]) -> dict[str, tuple[list[str] | None, list[str]]]:
    """file_list() of each of `folders` with its lines on what it could not list, from one listing of them all, so
    that many folders take few runs of rg; each is listed by itself when that one cannot list them.
    """
    errors: list[str] = []
    found = file_list(folders, errors) if len(folders) > 1 else None
    if found is None:
        lists = {}
        for folder in folders:
            errors = []
            lists[folder] = (file_list([folder], errors), errors)
        return lists
    below: dict[str, dict[str, None]] = {normalized(folder): {} for folder in folders}
    for file in found:
        at = file
        while at != os.path.dirname(at):
            at = os.path.dirname(at)
            if (at or ".") in below:
                below[at or "."][file] = None
    return {folder: (list(below[normalized(folder)]), errors) for folder in folders}


def not_listed(folders: list[str], errors: list[str]) -> str:
    """The line that says why file_list() could not list the files under `folders`."""
    why = errors[-1] if errors else "rg failed"
    names = ", ".join(said_path(folder) for folder in folders)
    return f"readdef: not searched: {names} (cannot list the files: {why})"


def say_not_listed(folders: list[str], errors: list[str]) -> None:
    """Print not_listed()'s line, once in a call."""
    say_once(not_listed(folders, errors))


def say_once(line: str) -> None:
    line += "\n"
    if line not in CALL.scan_errors:
        CALL.scan_errors.append(line)
        sys.stdout.write(line)


def rule_skipped(error: str) -> bool:
    """Whether rg's line `error` is about a line of an ignore file that it cannot read: no file is left out."""
    return "(os error " not in error and re.search(r": line \d+: ", error) is not None


def unsearched_line(error: str) -> str:
    """The line for rg's line `error` on what it could not search or read."""
    return f"readdef: {'ignore rule skipped' if rule_skipped(error) else 'not searched'}: {error}"


def say_rg_errors(errors: list[str]) -> None:
    """Print a line for each of `errors`, lines of rg, once in a call."""
    # The search for definitions, which says such a line itself, may have printed it already.
    printed = getattr(sys.stdout, "getvalue", str)()
    for error in errors:
        # A search from "." names a path with ./ before it, one of a folder below it without.
        if all(unsearched_line(spelled) + "\n" not in printed for spelled in (error, f"./{error}")):
            say_once(unsearched_line(error))


def glob_rx(pattern: str) -> re.Pattern[str]:
    """The regex that matches the paths the glob `pattern` matches: `**` any number of folders, also none, `*` and
    `?` within one path part, and `[...]` a class of characters. Matched against the paths ripgrep lists, so no
    folder is walked to expand a pattern — a link that points back at its own folder cannot hang the expansion."""
    out, i = "", 0
    while i < len(pattern):
        c = pattern[i]
        if c == "*":
            if pattern[i : i + 2] == "**":
                i += 2
                if i < len(pattern) and pattern[i] == "/":
                    out += "(?:.*/)?"  # `**/` also matches no folder at all
                    i += 1
                elif i == len(pattern) and out.endswith("/"):
                    out = out[:-1] + "(?:/.*)?"  # a trailing `/**` also matches the folder itself
                else:
                    out += ".*"
            else:
                out += "[^/]*"
                i += 1
        elif c == "?":
            out += "[^/]"
            i += 1
        elif c == "[":
            j = i + 1
            if j < len(pattern) and pattern[j] in "!^":
                j += 1
            if j < len(pattern) and pattern[j] == "]":
                j += 1
            while j < len(pattern) and pattern[j] != "]":
                j += 1
            if j < len(pattern):
                negated = pattern[i + 1] in "!^"
                # Escaped: what `re` would read as the end of the class or warn about as a set operation, and a
                # first `-`, which would make a range with the `/` before it.
                body = re.sub(r"[\[\]\\&~|]|^-", r"\\\g<0>", pattern[i + 1 + negated : j])
                out += f"[^/{body}]" if negated else f"[{body}]"  # no class of a negation matches a `/`
                i = j + 1
            else:
                out += re.escape(c)
                i += 1
        else:
            out += re.escape(c)
            i += 1
    return re.compile(out, re.S)


def expand_glob(pattern: str, *, with_folders: bool = False, errors: list[str] | None = None) -> list[str] | None:
    """The existing files the glob `pattern` matches — *, ?, [...] and ** — as a folder search would find them:
    hidden files too, gitignored ones not, and no folders unless `with_folders`, which also gives the folders a
    folder search would read, never a link. The files are those ripgrep lists under the folder the pattern starts
    in, so its ignore rules are a folder search's, and the pattern is matched against them in Python, without
    walking the folders itself. A file whose name holds glob characters is matched like any other; the caller does
    not expand a pattern that exists as written, so it wins. None when the files cannot be listed, with file_list()'s
    lines in `errors`."""
    folders_only = pattern.endswith("/")  # a trailing slash matches folders, never files
    if folders_only:
        pattern = pattern.rstrip("/")
    pattern = slashed(pattern)
    head = re.split(r"[*?[]", pattern, maxsplit=1)[0]
    root = os.path.dirname(head) if "/" in head else ""
    try:
        os.stat(root or ".")
    except (FileNotFoundError, NotADirectoryError):
        return []  # nothing to list: missing_path() says that no file matches, not what rg says of the folder
    except OSError:
        pass  # rg says why
    found = file_list([root or "."], errors)
    if found is None:
        return None
    listed = set(found)
    folders: set[str] = set()
    if with_folders:
        for file in listed:  # the folders a folder search would read, from the files it lists
            folder = os.path.dirname(file)
            while folder and folder not in folders:
                folders.add(folder)
                folder = os.path.dirname(folder)
    try:
        rx = glob_rx(normalized(pattern))
    except re.error:
        return []
    out = [] if folders_only else sorted(file for file in listed if rx.fullmatch(file))
    # Files first: a file a glob matches keeps its signature outline, and a folder it matches outlines only what
    # is left. A folder that is a link is never outlined: a folder search does not read through it.
    return out + sorted(folder for folder in folders if rx.fullmatch(folder) and not os.path.islink(folder))


def expand_glob_args(argv: list[str], *, keep_names: bool = True, with_folders: bool = False) -> list[str]:
    """`argv` with each glob argument replaced by the files it matches, a FILE:LINE keeping its lines. Stays as it
    is: an argument that exists as written (a file whose name holds glob characters wins), an option, a heading, a
    FILE:LINE of an existing file, and with `keep_names` a bare name or name pattern, which is looked up as names.
    A glob that matches nothing stays, for missing_path() to say that no file matches. With `with_folders` the
    folders a glob matches are kept too, for the caller that outlines them."""
    out: list[str] = []
    for arg in argv:
        m = LOCATION.fullmatch(arg)
        head, spots = (m[1], m[2]) if m else (arg, None)
        if (
            isinstance(arg, Named)
            or os.path.lexists(arg)
            or arg[:1] in ("-", "#")
            or (keep_names and TOML_TABLE.fullmatch(arg))  # not a set of characters
            or (m and os.path.isfile(m[1]))
            or (keep_names and spots is None and valid_name(arg) and not looks_like_path(arg))
            or not has_glob(head)
        ):
            out.append(arg)
            continue
        errors: list[str] = []
        matches = expand_glob(head, with_folders=with_folders, errors=errors)
        if matches is None:  # missing_path() says this, not that no file matches
            CALL.rev_errors[head] = not_listed([os.path.dirname(re.split(r"[*?[]", slashed(head))[0]) or "."], errors)
        else:
            say_rg_errors(errors)
        out += [f"{match}:{spots}" if spots else match for match in matches or []] or [arg]
    return out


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
            unread.append(f"readdef: not searched: {not_stdin(normalized(file))} ({why})")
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
        print(f"readdef: {what}: {file} (file name is not UTF-8)")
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
        del CALL.scan_errors[errors:]  # the search of all of them says it
        return None
    sys.stdout.write(printed.getvalue())
    return searched


# line and column: where the name is.
Def = namedtuple("Def", "path first last name line column")


def not_read(lost: list[list[str]]) -> set[str]:
    """The paths that ast-grep crashed on, from scan()'s groups."""
    return {normalized(path) for group in lost for path in group}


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


def outline_lines(
    path: str, defs: list[Def], *, names_only: bool = False, marks: dict[Def, str] | None = None
) -> list[str]:
    """`== FILE`, then one line per definition of `defs` in `path`, in their order: its line range and header, a
    definition wholly inside another indented under it, so that a method stands under its class. A range is read as
    FILE:A-B. With `names_only` — a folder's files — the name alone, no signature. When the file cannot be read,
    the name alone.
    """
    if names_only:
        show = code = []
    else:
        try:
            show, code = blanked(path)
        except OSError:
            show = code = []
    # the path spelled as an argument, so a leading - or # gets ./ and FILE:A-B pastes back
    out = [f"== {as_argument(rev_display(defs[0].path))}"]
    # The spans that may hold the next one, each with how many definitions have it: on a line with thousands of
    # definitions there is still one span.
    holding: dict[tuple[int, int], int] = {}
    for d in defs:
        for over in [span for span in holding if span[1] < d.first]:
            del holding[over]
        own = d.first, d.last
        # `defs` is sorted by first line, so a holder starts no later; one span holds another only when it is larger.
        depth = sum(count for span, count in holding.items() if span[1] >= d.last and span != own)
        span = f"{d.first}" if d.first == d.last else f"{d.first}-{d.last}"
        header = header_of(path, show, code, d) if show else d.name
        line = f"{span} {'  ' * depth}{header}{marks.get(d, '') if marks else ''}"
        if line == out[-1]:  # as of two names of one statement, whose header is the same
            continue
        out.append(line)
        holding[own] = holding.get(own, 0) + 1
    return out


def md_outline_lines(path: str, asked: list[tuple[int, int]] | None = None) -> list[str] | None:
    """`== FILE`, then one line per heading of the Markdown file `path`: its section's range and the heading,
    indented by its level; with `asked`, of the sections that reach into those first and last lines. A heading that
    is a release by its version gets its whole section, subsections inside it. Nothing without such a heading. None,
    with the reason printed, when the file cannot be read.
    """
    try:
        lines = md_lines(path)
    except OSError as e:
        print(f"readdef: not searched: {rev_display(path)} ({e.strerror})")
        return None
    headings = md_headings(lines)
    out = []
    for i, (n, level, text) in enumerate(headings):
        # A release heading gets its whole section, as `readdef VERSION FILE` prints it.
        (_, first, last), _ = md_section(path, lines, headings, i, whole=release_key(plain_title(text)) is not None)
        if asked is not None and not any(first <= b and a <= last for a, b in asked):
            continue
        span = f"{first}" if first == last else f"{first}-{last}"
        out.append(f"{span} {'  ' * (level - 1)}{lines[n].strip()}")
    return [f"== {as_argument(rev_display(path))}", *out] if out else []


def per_folder(paths: list[str]) -> Counter:
    """How many of `paths` each of their folders holds."""
    return Counter(os.path.dirname(path) or "." for path in paths)


def folder_counts(counts: Counter, room: int, *, apart: bool = False) -> str:
    """The folders of `counts` with their number each, the deepest folders counted in their parents until that takes
    at most `room` characters or one folder is left; "" when `counts` holds one folder to begin with. With `apart`,
    where the parents would be one folder, which says nothing, the folders with the most that fit are named and the
    others counted together.
    """
    if len(counts) < 2:
        return ""

    def depth(folder: str) -> int:
        return 0 if folder == "." else normalized(folder).count("/") + 1

    while True:
        order = sorted(counts.items(), key=lambda item: (set_apart(os.path.join(item[0], "_")), item[0]))
        said = ", ".join(f"{quoted(folder)} ({count})" for folder, count in order)
        if len(said) <= room or len(counts) == 1:
            return said
        deepest = max(map(depth, counts))
        merged: Counter = Counter()
        for folder, count in counts.items():
            merged[os.path.dirname(folder) or "." if depth(folder) == deepest else folder] += count
        if merged == counts:
            return said
        if apart and len(merged) == 1:
            return most_counted(counts, room)
        counts = merged


def most_counted(counts: Counter, room: int) -> str:
    """The folders of `counts` with the most, source folders first, within `room` characters, and in one figure what
    the others hold.
    """
    order = sorted(counts, key=lambda folder: (set_apart(os.path.join(folder, "_")), -counts[folder], folder))
    said: list[str] = []
    for folder in order:
        part = f"{quoted(folder)} ({counts[folder]})"
        if said and len(", ".join([*said, part])) > room:
            break
        said.append(part)
    if others := order[len(said) :]:
        said.append(f"{sum(counts[folder] for folder in others)} in {len(others)} other folders")
    return ", ".join(said)


def left_out_line(cap: int, left: list[tuple[str, str]], names: bool) -> str:
    """The line for the blocks the size limit left out: what they are and the command that outlines them, keeping
    the style they were shown in — --signatures when signatures were shown, since the automatic pick may switch
    to names — with the MCP form. `left` holds each one's path and, for a FILE:A-B, what follows the path; the path
    is spelled as an argument, so a leading - or # gets ./ and the MCP tool, which refuses a value that starts with
    -, accepts it. A list too long for its share of the limit becomes the folders with their counts, or when the
    files are all in one folder, as many of them as fit and the number of the others.
    """
    flag = "--names" if names else "--signatures"
    args = [quoted(as_argument(rev_display(path)) + spot) for path, spot in left]
    room = max(cap // 8, 200)
    start = f"readdef: over {cap} characters; not printed"
    end = f' (MCP: give them in "outline" with "style": "{flag[2:]}")\n'
    if len(" ".join(args)) <= room:
        return f"{start}, read next: --outline {flag} {' '.join(args)}{end}"
    if folders := folder_counts(per_folder([as_argument(rev_display(path)) for path, _ in left]), room):
        return f"{start}, {len(left)} files in: {folders}; read next: --outline {flag} with one of these folders{end}"
    shown = []
    for arg in args:
        if len(" ".join([*shown, arg])) > room and shown:
            break
        shown.append(arg)
    more = f" ({len(args) - len(shown)} more)" if len(args) > len(shown) else ""
    return f"{start}, read next: --outline {flag} {' '.join(shown)}{more}{end}"


def names_by_folder(paths: list[str], room: int) -> str:
    """One line per folder with the names of the files of `paths` in it, `folder/: name name`, folders of tests last,
    within `room` characters; the files that do not fit are counted by folder in one more line.
    """
    groups: dict[str, list[str]] = {}
    for path in paths:
        folder, name = os.path.split(as_argument(rev_display(path)))
        groups.setdefault(folder or ".", []).append(name)
    order = sorted(groups, key=lambda folder: (set_apart(os.path.join(folder, "_")), folder))
    lines = {folder: f"{quoted(folder)}/: {' '.join(map(quoted, groups[folder]))}\n" for folder in order}
    if sum(map(len, lines.values())) <= room:
        return "".join(lines.values())
    kept = min(max(room // 8, 200), 1100)  # for the line that counts what is not named
    room -= kept
    out = ""
    left: list[str] = []
    for folder in order:
        names = [quoted(name) for name in groups[folder]]
        line = f"{quoted(folder)}/:"
        taken = 0
        while taken < len(names) and len(out) + len(line) + len(names[taken]) + 2 <= room:
            line += " " + names[taken]
            taken += 1
        if taken:
            out += line + "\n"
        left += [slashed(os.path.join(folder, name)) for name in groups[folder][taken:]]
    counted = folder_counts(per_folder(left), kept)
    if not counted:  # all in one folder
        counted = f"{quoted(os.path.dirname(left[0]))} ({len(left)})"
    return f"{out}readdef: {len(left)} more files, not named, in: {counted}\n"


def switched_note(cap: int) -> str:
    """The line printed when an automatic outline showed names instead of signatures for the size limit."""
    return (
        f"readdef: over {cap} characters with signatures; showing names instead;"
        ' for signatures add --signatures (MCP: "style": "signatures")\n'
    )


# A path that reads as a test file: a `test`, `tests` or `testing` folder, or a name part that is `test` or
# `tests`, as in test_a.py, a_test.py, a.test.js or Test.java — not the `test` inside `contest` or `latest`.
TEST_FILE = lazy(r"(?i)(?:^|[/\\])(?:tests?|testing)(?:[/\\]|$)|(?:^|[._-])tests?(?=[._-]|$)")


def is_test_file(path: str) -> bool:
    """Whether `path` reads as a test file."""
    return bool(TEST_FILE.search(path))


# Folders of examples, of test data, of benchmarks and of code from elsewhere. Their files, test files and minified
# files come after the others, see set_apart().
SUPPORT_FOLDERS = frozenset(
    "example examples fixture fixtures __fixtures__ __mocks__ testdata benchmark benchmarks deps vendor".split()  # noqa: SIM905
)


def name_paths(paths: Iterable[str], *, anew: bool = True) -> None:
    """Note `paths` as the files and folders given by name, `anew` instead of those noted before."""
    if anew:
        CALL.named_files.clear()
        CALL.named_folders.clear()
    CALL.set_apart.clear()
    cwd = slashed(os.getcwd()).rstrip("/") + "/"
    for named in map(normalized, paths):
        if not os.path.isdir(named):
            CALL.named_files.add(named)
            continue
        # Of an absolute folder outside the current one, only its own name says what it holds.
        if named.startswith(cwd):
            root = named.removeprefix(cwd)
        else:
            root = os.path.basename(named) if os.path.isabs(named) else named
        prefix = "" if named == "." else named.rstrip("/") + "/"
        CALL.named_folders[named] = prefix, reads_as_support(root + "/")


def reads_as_support(path: str) -> bool:
    """Whether `path`, a file or a folder with a final slash, reads as a test or minified file or as in one of
    SUPPORT_FOLDERS.
    """
    *folders, name = path.lower().split("/")
    # The file name by itself too: TEST_FILE sees the start of a name only at the start of the text.
    test = is_test_file(path) or is_test_file(name)
    return test or name.endswith(".min.js") or not SUPPORT_FOLDERS.isdisjoint(folders)


def set_apart(path: str) -> bool:
    """Whether the file `path` comes after the others in a result over folders: below a searched folder, it
    reads_as_support(). Never a file given by its name, nor one below a given folder that reads so itself.
    """
    if (answer := CALL.set_apart.get(path)) is None:
        answer = CALL.set_apart[path] = below_named(normalized(path))
    return answer


def below_named(path: str) -> bool:
    """set_apart() of the normalized() `path`, not yet cached."""
    if path in CALL.named_files or path in CALL.named_folders:
        return False
    below = path
    for prefix, support in CALL.named_folders.values():
        if path.startswith(prefix):
            if support:
                return False
            below = path.removeprefix(prefix)
    return reads_as_support(below)


def source_first(files: Iterable[str]) -> list[str]:
    """`files` in order, those that are set_apart() after the others."""
    return sorted(files, key=lambda file: (set_apart(file), file))


# One side of A..B: a name without what a ref cannot hold, then ~N, ^N, ^{...} or @{...}.
REVISION = lazy(r"[^\s*?\[\]\\:~^./][^\s*?\[\]\\:~^]*?(?:[~^]\d*|\^\{[^{}]*\}|@\{[^{}]*\})*")


# Of the definitions of one name that a changed line range overlaps, how many on each side are compared.
PAIR_NEAR = 8
OVERLOADING = frozenset(("cpp", "java", "kotlin"))
# A PATH of a diff that starts with this says which changed file to go on from.
FROM = "from:"
# Of a diff: a file with a side over the first is not compared, and no more than the second is read at a time.
DIFF_FILE_BYTES = 4_000_000
DIFF_BATCH_BYTES = 16_000_000
# The seconds after which a diff looks up no more definitions, well under the 60 that readdef-mcp gives a call, and the
# bytes of its first batch, which is read before any speed is known.
DIFF_SECONDS = 20.0
DIFF_FIRST_BYTES = 1_000_000
# A longer value is not read as a range: REVISION takes seconds to refuse some of many thousands of characters.
RANGE_CHARS = 1000


def diff_range(value: str) -> tuple[str, str] | None:
    """(A, B) of a value of --outline that asks for a diff: A..B, or A.. with B "" for the working tree; None for any
    other: a path that exists, a FILE:A-B, a glob, or a path that is not there.
    """
    if ".." not in value or value.startswith("-") or os.path.exists(value):
        return None
    if len(value) > RANGE_CHARS:
        return value, ""  # diff_outline() refuses it
    old, _, new = value.partition("..")
    after = new.removeprefix(".")  # A...B is a range too, which diff_outline() refuses by name
    if not old or os.path.splitext(after)[1][1:] in PATH_SUFFIXES:
        return None
    for side in filter(None, (old, after)):
        if ".." in side or "/." in side or side.endswith("/") or not REVISION.fullmatch(side):
            return None
    return old, new


# quiet: git counts no lines for it, as for a file of the working tree that only has another time. edited: git counts
# lines added or removed, so its patch has hunks.
Change = namedtuple("Change", "status old_mode new_mode old_oid new_oid old new binary quiet edited")
HUNK = rb"(?m)^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@"  # of git diff


def diff_git(root_of_cwd: str | None) -> Callable[..., bytes]:
    """A function that runs git for a diff and gives what it printed, raising BadUse when git fails.

    What the repository's config names is not run: no external diff or textconv (the flags of the diff), no fsmonitor,
    no hook of the hooks folder, no fetch, no write of the index, and every clean, smudge and process
    filter is set to nothing.
    """
    git_path = find_program("git")
    if git_path is None:
        raise BadUse("readdef: git is not found on PATH")
    env = dict(os.environ)
    settings = ["--no-optional-locks", "-c", "core.fsmonitor=false"]
    settings += [part for setting in GIT_OFF for part in ("-c", setting)]
    # git diff writes the index to note new file times; an order file that the config names may be missing.
    settings += ["-c", "diff.autoRefreshIndex=false", "-c", "diff.orderFile=/dev/null"]

    def git(*args: str, accept: tuple[int, ...] = (0,), feed: bytes = b"") -> bytes:
        try:
            done = subprocess.run(
                [git_path, *settings, *args],
                env=env,
                input=feed,
                capture_output=True,
                check=False,
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise BadUse("readdef: cannot run git for the diff") from None
        if done.returncode not in accept:
            why = git_reason(done)
            if NO_OBJECT.search(why) and git("config", "--includes", "--get-regexp", PARTIAL_KEYS, accept=(0, 1)):
                why += PARTIAL_NOTE
            raise BadUse(f"readdef: git: {why}")
        return done.stdout

    if root_of_cwd is not None:
        drop_git_variables(env, git("rev-parse", "--local-env-vars"))
    env |= {**GIT_SETTINGS, "READDEF_EMPTY": "", "READDEF_FALSE": "false"}
    no_transport(env)  # before `git config`, which lists the filters to switch off
    env.pop("GIT_LITERAL_PATHSPECS", None)
    env.pop("GIT_DIFF_OPTS", None)  # it overrides -U0
    keys = git(
        "config", "-z", "--name-only", "--get-regexp", r"^filter\..*\.(clean|smudge|process|required)$", accept=(0, 1)
    )
    for name in sorted({key.rsplit(".", 1)[0] for key in os.fsdecode(keys).split("\0") if key}):
        # --config-env splits at the last =, so that a filter with = in its name is switched off too.
        settings += [f"--config-env={name}.{key}=READDEF_EMPTY" for key in ("clean", "smudge", "process")]
        settings.append(f"--config-env={name}.required=READDEF_FALSE")
    return git


def changes_of(listed: bytes) -> list[Change]:
    """The files of `git diff --raw --numstat -z`: its raw entries, then a count of lines for each, "-" when binary."""
    words = iter(os.fsdecode(listed).split("\0"))
    raw: list[tuple] = []
    binary: set[str] = set()
    counted: set[str] = set()
    edited: set[str] = set()
    for word in words:
        if word.startswith(":"):
            old_mode, new_mode, old_oid, new_oid, status = word[1:].split(" ")
            old = next(words)
            new = next(words) if status[0] in "RC" else old
            raw.append((status, old_mode, new_mode, old_oid, new_oid, old, new))
        elif word:
            added, removed, path = word.split("\t", 2)
            if not path:  # a rename: its two paths follow
                next(words)
                path = next(words)
            counted.add(path)
            if added == removed == "-":
                binary.add(path)
            elif added != "0" or removed != "0":
                edited.add(path)
    return [Change(*entry, entry[-1] in binary, entry[-1] not in counted, entry[-1] in edited) for entry in raw]


def unquoted(path: bytes) -> bytes:
    """A path of a git diff header: one in quotes has C escapes."""
    if not path.startswith(b'"'):
        return path
    plain = {b"a": 7, b"b": 8, b"t": 9, b"n": 10, b"v": 11, b"f": 12, b"r": 13}

    def byte(m: re.Match[bytes]) -> bytes:
        return bytes([int(m[1], 8) if m[1] else plain.get(m[2], m[2][0])])

    return re.sub(rb"\\(?:([0-7]{3})|(.))", byte, path[1:-1])


def hunks_of(patch: bytes) -> dict[str, list[tuple[int, int, int, int]]]:
    """The (old first, count, new first, count) of each file of `patch`, a git diff with the prefixes a/ and b/, by
    the path of its new side.
    """
    found: dict[str, list[tuple[int, int, int, int]]] = {}
    # A line of a hunk starts with a space, +, - or \, so only a header starts with these words.
    for section in re.split(rb"(?m)^(?=diff |\* Unmerged )", patch):
        head = section.partition(b"\n@@ ")[0]
        if not (name := re.search(rb"(?m)^\+\+\+ (.*?)\t?$", head)) or name[1] == b"/dev/null":
            continue
        found[os.fsdecode(unquoted(name[1])[2:])] = [hunk_of(m) for m in re.finditer(HUNK, section)]
    return found


def hunk_of(m: re.Match[bytes]) -> tuple[int, int, int, int]:
    """(old first, count, new first, count) of a match of HUNK."""
    a, b, c, d = (1 if part is None else int(part) for part in m.groups())
    return a, b, c, d


def blobs_of(git: Callable[..., bytes], oids: list[str]) -> dict[str, bytes]:
    """The content of each of the blobs `oids`, read by one git."""
    blobs: dict[str, bytes] = {}
    if not oids:
        return blobs
    out = git("cat-file", "--batch", feed="".join(f"{oid}\n" for oid in oids).encode())
    at = 0
    for oid in oids:
        end = out.find(b"\n", at)
        head = out[at:end].split()
        if end < 0 or len(head) != 3:
            raise BadUse(f"readdef: git: cannot read the object {oid}")
        size = int(head[2])
        blobs[oid] = out[end + 1 : end + 1 + size]
        at = end + size + 2
    return blobs


def qualified_defs(defs: list[Def], apart: str) -> list[tuple[str, Def]]:
    """Each of `defs`, sorted as outline() gives them, with the names of those around it before its own."""
    around: list[tuple[str, Def]] = []
    out = []
    for d in defs:
        while around and around[-1][1].last < d.last:
            around.pop()
        # One of the same lines takes its place: the stack stays as deep as the nesting, also in a one-line file.
        if around and (around[-1][1].first, around[-1][1].last) == (d.first, d.last):
            around.pop()
        name = f"{around[-1][0]}{apart}{d.name}" if around else d.name
        out.append((name, d))
        around.append((name, d))
    return out


def md_defs(path: str) -> tuple[list[Def], dict[Def, str]]:
    """The sections of the Markdown file `path` as definitions, and for each its line in an outline."""
    lines = md_lines(path)
    headings = md_headings(lines)
    defs, shown_as = [], {}
    for i, (n, level, text) in enumerate(headings):
        (_, first, last), _ = md_section(path, lines, headings, i, whole=release_key(plain_title(text)) is not None)
        d = Def(path, first, last, lines[n].strip(), n + 1, 0)
        span = f"{first}" if first == last else f"{first}-{last}"
        defs.append(d)
        shown_as[d] = f"{span} {'  ' * (level - 1)}{d.name}"
    return defs, shown_as


def line_ranges(numbers: list[int]) -> str:
    """The sorted `numbers` as ranges: 1-3, 7."""
    runs: list[list[int]] = []
    for n in numbers:
        if runs and n <= runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in runs)


def line_image(n: int, hunks: list[tuple[int, int, int, int]], ends: list[int]) -> tuple[int, int]:
    """The new lines that stand for the old line `n`, as (first, last); first is above last when `n` was removed and
    nothing came for it. `ends` holds the last old line of each of `hunks`, or the line that one adds after.
    """
    i = bisect_left(ends, n)
    if i < len(hunks):
        a, b, c, d = hunks[i]
        if b and a <= n < a + b:
            return (c, c + d - 1) if d else (c + 1, c)
    shift = 0
    if i:
        a, b, c, d = hunks[i - 1]
        shift = (c + d - 1 if d else c) - (a + b - 1 if b else a)
    return n + shift, n + shift


def reach_of(spans: list[tuple[int, int]]) -> tuple[list[int], list[int]]:
    """Of the (first, last) `spans`, sorted by first: the firsts, and the furthest last up to each, for bisect."""
    return [first for first, _ in spans], list(itertools.accumulate((last for _, last in spans), max))


def paired_defs(
    old: list[tuple[str, Def]],
    new: list[tuple[str, Def]],
    headers: tuple[list[str], list[str]],
    hunks: list[tuple[int, int, int, int]],
    *,
    by_name: bool = True,
) -> dict[int, int]:
    """Which of `old` each of `new` is, by place in the lists: of one name, first those with the same header at the
    same lines, then with the same header elsewhere, as when moved, then at the same lines with another header. With
    `by_name`, a name that occurs once on each side is the same one too, as when moved and given another header.
    """
    named: dict[str, list[int]] = {}
    alike: dict[tuple[str, str], deque[int]] = {}
    for j, (name, _) in enumerate(new):
        named.setdefault(name, []).append(j)
        alike.setdefault((name, headers[1][j]), deque()).append(j)
    reach = {name: reach_of([(new[j][1].first, new[j][1].last) for j in js]) for name, js in named.items()}
    ends = [a + b - 1 if b else a for a, b, _, _ in hunks]
    same_lines: list[tuple[bool, int, int, int, int]] = []
    ranks: Counter = Counter()  # of each old one among those of its name
    for i, (name, d) in enumerate(old):
        rank = ranks[name]
        ranks[name] += 1
        if name not in named:
            continue
        first, last = line_image(d.first, hunks, ends)[0], line_image(d.last, hunks, ends)[1]
        firsts, lasts = reach[name]
        low, high = bisect_left(lasts, first), bisect_right(firsts, last)
        # Where a rewrite makes many of one name overlap, only those around the same rank are compared: line numbers
        # shift with what is added above.
        if high - low > 2 * PAIR_NEAR:
            middle = high if rank > high else low if rank < low else rank
            low, high = max(low, middle - PAIR_NEAR), min(high, middle + PAIR_NEAR)
        for j in named[name][low:high]:
            overlap = min(last, new[j][1].last) - max(first, new[j][1].first) + 1
            if overlap > 0:
                other = headers[0][i] != headers[1][j]
                same_lines.append((other, -overlap, abs(new[j][1].first - first), i, j))
    same_lines.sort()
    paired: dict[int, int] = {}
    taken: set[int] = set()

    def pair(i: int, j: int) -> None:
        if i not in taken and j not in paired:
            paired[j] = i
            taken.add(i)

    for other, _, _, i, j in same_lines:
        if not other:
            pair(i, j)
    for i, (name, _) in enumerate(old):
        queue = alike.get((name, headers[0][i]))
        while queue and queue[0] in paired:
            queue.popleft()
        if queue and i not in taken:
            pair(i, queue.popleft())
    for other, _, _, i, j in same_lines:
        if other:
            pair(i, j)
    for i, (name, _) in enumerate(old):
        if by_name and ranks[name] == 1 and len(named.get(name, ())) == 1:
            pair(i, named[name][0])
    return paired


def def_headers(path: str, defs: list[tuple[str, Def]], shown_as: dict[Def, str] | None) -> list[str]:
    """The header of each of `defs` of the file `path`, its name where that is all there is."""
    show = code = []
    if defs and shown_as is None:
        with contextlib.suppress(OSError):
            show, code = blanked(path)
    return [header_of(path, show, code, d) if show else d.name for _, d in defs]


# A changed file as printed: its header, the lines of its definitions, and then lists as (label, items, what to read
# for the items that the size limit leaves out).
Block = namedtuple("Block", "header lines notes spec")


def diff_block(
    header: str,
    *,
    files: tuple[str, str],
    hunks: list[tuple[int, int, int, int]],
    sides: tuple[list[bytes], list[bytes]],
    defs: tuple[list[Def], list[Def]],
    shown_as: tuple[dict[Def, str], dict[Def, str]] | None,
    specs: tuple[str, str],
    added_file: bool,
    names_only: tuple[bool, bool],
    comparable: bool,
    unread: list[str],
) -> tuple[Block, Block]:
    """The Blocks of one changed file, one for each of `names_only`: the definitions of the new side that hold a changed
    line, those removed by name, and the changed lines that are in none. `hunks` holds (old first, count, new first,
    count); `files`, `sides`, `defs` and `specs` hold the old and the new side's file with its definitions, its lines
    and how it is read. Unless `comparable`, a side was not read for definitions: none is said to be added or removed.
    `unread` are the lines that say why a side was not searched.
    """
    old_lines, new_lines = sides
    old_defs, new_defs = defs
    if not comparable:
        old_defs = []
    apart = " > " if shown_as is not None else "."
    old_named, new_named = qualified_defs(old_defs, apart), qualified_defs(new_defs, apart)
    removed_spans = [(a, a + count - 1) for a, count, _, _ in hunks if count]
    new_spans = [(c, c + count - 1) for _, _, c, count in hunks if count]

    def touched(d: Def, spans: list[tuple[int, int]]) -> bool:
        i = bisect_left(spans, d.first, key=lambda span: span[1])
        return i < len(spans) and spans[i][0] <= d.last

    # Only the names that a hunk touches on a side are paired, so that no other header is built.
    hit = {name for name, d in old_named if touched(d, removed_spans)}
    hit |= {name for name, d in new_named if touched(d, new_spans)}
    old_named = [pair for pair in old_named if pair[0] in hit]
    new_named = [pair for pair in new_named if pair[0] in hit]
    headers = (
        def_headers(files[0], old_named, None if shown_as is None else shown_as[0]),
        def_headers(files[1], new_named, None if shown_as is None else shown_as[1]),
    )
    # Where a name can be overloaded, another header elsewhere is another definition.
    by_name = language_of(files[1]) not in OVERLOADING and not files[1].endswith(".h")  # .h is read as C++
    paired = paired_defs(old_named, new_named, headers, hunks, by_name=by_name)
    old_touched = {i for i, (_, d) in enumerate(old_named) if touched(d, removed_spans)}
    changed, marks = [], {}
    for j, (_, d) in enumerate(new_named):
        if touched(d, new_spans) or paired.get(j) in old_touched:
            changed.append(d)
            if j not in paired and not added_file and comparable:
                marks[d] = "  (added)"
    kept = set(paired.values())
    gone = [old_named[i][0] for i in sorted(old_touched - kept)]
    listed: dict[bool, list[str]] = {}
    for alone in names_only:
        if alone in listed:
            continue
        listed[alone] = []
        if changed and files[1]:
            if shown_as is not None:
                listed[alone] = [shown_as[1][d] + marks.get(d, "") for d in changed]
            else:
                listed[alone] = outline_lines(files[1], changed, names_only=alone, marks=marks)[1:]
    notes: list[tuple[str, list[str], str]] = [(line, [], "") for line in unread]
    if gone:
        notes.append(("removed", gone, specs[0]))

    old_reach = reach_of(sorted((d.first, d.last) for d in old_defs))
    new_reach = reach_of(sorted((d.first, d.last) for d in new_defs))

    def outside(n: int, text: list[bytes], reach: tuple[list[int], list[int]]) -> bool:
        i = bisect_right(reach[0], n)
        return n <= len(text) and bool(text[n - 1].strip()) and not (i and reach[1][i - 1] >= n)

    loose = [n for a, b in new_spans for n in range(a, b + 1) if outside(n, new_lines, new_reach)]
    cut = [
        c - 1 if new_count else c
        for a, count, c, new_count in hunks
        if any(outside(n, old_lines, old_reach) for n in range(a, a + count))
        and not any(outside(n, new_lines, new_reach) for n in range(c, c + new_count))
    ]
    if loose:
        label = "outside definitions" if new_defs or old_defs else "changed lines"
        notes.append((label, line_ranges(loose).split(", "), specs[1]))
    if cut:
        notes.append(("lines removed after", [str(n) for n in cut], specs[0]))
    if not any(listed.values()) and not notes:
        notes.append(("only blank lines changed", [], ""))
    first, second = (Block(header, listed[alone], notes, specs[1]) for alone in names_only)
    return first, second


def note_line(label: str, items: list[str]) -> str:
    return f"{label}: {', '.join(items)}" if items else label


def block_text(block: Block) -> str:
    return "\n".join([block.header, *block.lines, *(note_line(label, items) for label, items, _ in block.notes)]) + "\n"


def cut_block(block: Block, room: int) -> str:
    """`block` in at most `room` characters, saying how much of each part is left out and what to read for it. Its
    header stays, whatever the room.
    """
    longest = max(room // 8, 60)  # a file named longer than this is not named again
    free = room - len(block.header) - 1
    share = free // 2 if block.lines else free
    notes = []
    for label, items, spec in block.notes:
        where = f", in {quoted(spec)}" if spec and len(quoted(spec)) <= longest else ""
        kept = 0
        used = len(label) + len(where) + 30
        while kept < len(items) and used + len(items[kept]) + 2 <= share // len(block.notes):
            used += len(items[kept]) + 2
            kept += 1
        line = note_line(label, items[:kept])
        if left := len(items) - kept:
            line = f"{label}: {', '.join([*items[:kept], f'{left} more not named{where}'])}"
        notes.append(line)
        free -= len(line) + 1
    where = f"; read next: {quoted(block.spec)}" if len(quoted(block.spec)) <= longest else ""
    free -= len(where) + 60
    lines: list[str] = []
    for line in block.lines:
        if len(line) + 1 > free:
            break
        lines.append(line)
        free -= len(line) + 1
    if left := len(block.lines) - len(lines):
        lines.append(f"readdef: {left} more definition lines of it left out{where}")
    out = "\n".join([block.header, *lines, *notes]) + "\n"
    if len(out) > room:
        out = f"{block.header}\nreaddef: its definitions are left out\n"
    return out if len(out) <= room else f"{block.header}\n"


def diff_repository(old_ref: str, new_ref: str) -> tuple[Callable[..., bytes], str, list[str]]:
    """The git of a diff of `old_ref` and `new_ref`, the working tree when that is "", the root of the working tree,
    "" when there is none, and the commit ids of the revisions. Raises BadUse when they cannot be compared.
    """
    inside = repository(os.getcwd())
    git = diff_git(inside)
    top = os.fsdecode(git("rev-parse", "--show-toplevel", accept=(0, 128))).rstrip("\r\n")
    # GIT_DIR and GIT_WORK_TREE outside a repository folder are the user's choice of what is read.
    if top and not (inside is None and {"GIT_DIR", "GIT_WORK_TREE"} & set(os.environ)):
        refuse_work_tree(git, top)
    if not top and not new_ref:
        raise BadUse("readdef: no working tree to compare with; give two revisions as A..B")
    # Only commit ids reach git diff, never what was typed.
    refs = filter(None, (old_ref, new_ref))
    return git, top, [git("rev-parse", "--verify", f"{ref}^{{commit}}").decode().strip() for ref in refs]


def diff_holds(value: str, paths: list[str]) -> set[str]:
    """Those of `paths` that a side of the range `value` has a file of. All of them when that cannot be told:
    diff_outline() then says why.
    """
    old_ref, new_ref = diff_range(value) or ("", "")
    if len(value) > RANGE_CHARS or new_ref.startswith("."):
        return set(paths)
    for ref in filter(None, (old_ref, new_ref)):
        if git_blob(ref, ".", read=False)[0] is None:
            return set(paths)
    try:
        git, top, revisions = diff_repository(old_ref, new_ref)
        missing = pathspecs_of(git, paths, revisions, top, listed_only=True)[1]
    except BadUse:
        return set(paths)
    return set(paths) - set(missing)


def diff_outline(asked: str, paths: list[str], style: str | None) -> int:
    """`readdef --outline A..B [PATH...]`: for each file the diff of the two revisions changes, under `paths` when
    given, the definitions that hold changed lines, with the line numbers of B; `A..` compares with the working tree.
    Exit 0 when something changed, 1 when nothing did, 2 on bad use or a file that is not read.
    """
    old_ref, new_ref = diff_range(asked) or ("", "")
    try:
        if len(asked) > RANGE_CHARS:
            raise BadUse(f"readdef: a range of more than {RANGE_CHARS} characters is not read")
        if new_ref.startswith("."):
            raise BadUse(f"readdef: {asked}: three dots are not supported; give two revisions as A..B")
        if wrong := next((path for path in paths if path.startswith("-")), None):
            raise BadUse(unknown_option(wrong, ["--outline", asked, *paths]))
        for ref in filter(None, (old_ref, new_ref)):
            blob, error = git_blob(ref, ".", read=False)
            if blob is None:
                raise BadUse(error)
        return diff_printed(asked, old_ref, new_ref, paths, style)
    except BadUse as e:
        print(e)
        return 2


def refuse_work_tree(git: Callable[..., bytes], top: str) -> None:
    """Raise BadUse when the repository's own config names `top` as its working tree and `top` does not lead back to
    the repository: core.worktree in a repository that someone else made may name any folder. A submodule's does lead
    back, by the .git file in it.
    """
    scopes = git("config", "-z", "--show-scope", "--get-all", "core.worktree", accept=(0, 1)).split(b"\0")[::2]
    if not {b"local", b"worktree"} & set(scopes):
        return
    own = git("rev-parse", "--absolute-git-dir")
    if git("-C", top, "rev-parse", "--absolute-git-dir", accept=(0, 128)) != own:
        where = quoted(os.fsdecode(own).rstrip("\r\n"))
        raise BadUse(
            f"readdef: core.worktree of the repository {where} names {quoted(top)} as its working tree: not compared"
        )


def diff_printed(asked: str, old_ref: str, new_ref: str, paths: list[str], style: str | None) -> int:
    """diff_outline() for a range whose revisions resolve. Raises BadUse when git fails."""
    began = time.monotonic()
    here = os.getcwd()
    git, top, revisions = diff_repository(old_ref, new_ref)
    # from:FILE goes on where a diff over the size limit stopped: only FILE and the files after it.
    starts = [path for path in paths if path.startswith(FROM) and not os.path.exists(path)]
    if len(starts) > 1:
        raise BadUse(f"readdef: give one from:FILE, not {' and '.join(map(quoted, starts))}")
    paths = [path for path in paths if path not in starts]
    paths = [narrowed(git, path, (old_ref, new_ref), top, here) for path in paths]
    specs_of_paths, missing = pathspecs_of(git, paths, revisions, top)
    diff = ["diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-relative", "--ignore-submodules=dirty", "-M"]
    raw = [*diff, "--raw", "--numstat", "--no-abbrev", "-z", *revisions, "--"]
    unreadable: list[str] = []  # the tracked files that stop git, from the root of the repository
    try:
        listed = git(*raw, *specs_of_paths)
    except BadUse:
        if new_ref or not top or not (unreadable := unreadable_files(git, specs_of_paths, top)):
            raise
        specs_of_paths = specs_of_paths or [":(top)"]
        specs_of_paths += [f":(top,exclude,literal){path}" for path in unreadable]
        listed = git(*raw, *specs_of_paths)
    changes = changes_of(listed)
    changes.sort(key=lambda change: os.fsencode(change.new))  # the order that a from: cursor goes by

    def local(path: str) -> str:
        """The working-tree file `path`, from the root of the repository, as it is reached from here."""
        return slashed(os.path.relpath(os.path.join(top, path), os.path.realpath(here))) if top else path

    def spelled(ref: str, path: str) -> str:
        return f"{ref}:{path}" if ref else local(path)

    # The working-tree files that the index no longer has: git names them as deleted.
    unindexed: set[str] = set()
    if not new_ref and top:
        for change in changes:
            path = os.path.join(top, change.old)
            if change.status == "D" and os.path.isfile(path) and os.path.realpath(path) == os.path.abspath(path):
                unindexed.add(local(change.old))
    total = len(changes)
    if starts:
        changes = changes_from(changes, starts[0], top, local, narrowed_by_paths=bool(paths))
    offset = total - len(changes)

    # What the index holds: the unmerged files, those git does not compare and the submodules. Of a diff with the
    # working tree.
    unmerged: set[str] = set()
    unchecked: list[str] = []
    links: list[str] = []
    hidden: list[str] = []  # in a folder that cannot be searched, from the root
    if not new_ref and top:
        listed = git("ls-files", "-v", "--stage", "--full-name", "-z", "--", *(specs_of_paths or [":(top)"]))
        for record in listed.split(b"\0"):
            if not record:
                continue
            about, path = os.fsdecode(record).split("\t", 1)
            tag, file_mode, _, stage = about.split(" ")
            if file_mode == "160000":
                links.append(local(path))
            if stage != "0":
                unmerged.add(path)
            # assume-unchanged gives a small letter, skip-worktree S: git diff does not look at the file.
            elif (tag.islower() or tag == "S") and may_be_there(os.path.join(top, path)):
                unchecked.append(local(path))
            elif out_of_reach(os.path.join(top, path)):
                hidden.append(path)
        links = list(dict.fromkeys(links))
    # Of a file that is in neither commit nor reach, as one only added to the index, git says nothing.
    unreadable += sorted(
        set(hidden) - {path for change in changes for path in (change.old, change.new)} - set(unreadable)
    )

    failed = bool(unreadable)
    encoded = {} if new_ref else encodings(git, [local(change.new) for change in changes])
    # One for each changed file, in the order of their paths; `line` is "" for those whose content decides.
    first: list[tuple[int, Change, str, str, str, str]] = []  # (at, change, kind, line, renamed from, mode)
    for at, change in enumerate(changes, offset):
        kind = change.status[0]
        conflict = change.new in unmerged
        if kind == "M" and change.quiet and change.old_mode == change.new_mode and not conflict:
            continue  # only its time differs, or its bytes in a way that git converts back
        name = said_path(local(change.new) if not new_ref else change.new)
        renamed = f" (renamed from {said_path(local(change.old) if not new_ref else change.old)})"
        renamed = renamed if kind == "R" else ""
        mode = ""
        if kind not in "AD" and change.old_mode != change.new_mode:
            mode = f" (mode {change.old_mode} -> {change.new_mode})"
        word, line = "changed", ""
        # git reports a file in a folder that cannot be searched as deleted, or as renamed to a file that is like it.
        if kind in "DR" and not new_ref and top and out_of_reach(os.path.join(top, change.old)):
            said = name
            if kind == "R":
                said = f"{said_path(local(change.old))} (git takes {name} for it, renamed)"
            word, line, failed = "not compared", f"not compared, cannot be read: {said}", True
        elif kind == "D":
            there = " (from the index only: the file is still there)" if local(change.old) in unindexed else ""
            word, line = "deleted", f"deleted: {name}{there}"
        elif kind == "U":
            word, line = "unmerged", f"unmerged: {name}"
        elif "160000" in (change.old_mode, change.new_mode):
            word, line = "submodule", f"submodule changed: {name}{renamed}"
        elif "120000" in (change.old_mode, change.new_mode):
            word, line = "symlink", f"symlink changed: {name}{renamed}"
        elif change.binary:
            word, line = "binary", f"binary: {name}{renamed}{mode}"
        elif change.status == "R100":
            word, line = "renamed", f"renamed: {name}{renamed}{mode}"
        elif encoding := encoded.get(local(change.new)):
            word = "not compared"
            line = f"not compared, stored as {encoding} (working-tree-encoding), compare two revisions: "
            line += f"{name}{renamed}{mode}"
            failed = True
        first.append((at, change, word, line, renamed, mode))

    wanted = [change.old_oid for _, change, _, line, _, _ in first if not line and change.status[0] != "A"]
    wanted += [change.new_oid for _, change, _, line, _, _ in first if not line and new_ref]
    sizes = sizes_of(git, list(dict.fromkeys(wanted)))
    entries: list[Entry] = []
    files: list[tuple[Entry, Change, int, int]] = []  # whose definitions are to be listed, with the bytes of each side
    for at, change, word, line, renamed, mode in first:
        kind = change.status[0]
        flag = " (unmerged)" if change.new in unmerged and kind != "U" else ""
        old = local(change.old) if kind == "R" else ""
        if not line:
            name = said_path(local(change.new) if not new_ref else change.new)
            old_size = 0 if kind == "A" else sizes[change.old_oid]
            same = False
            try:
                if new_ref:
                    new_size = sizes[change.new_oid]
                    same = change.old_oid == change.new_oid
                else:
                    path = os.path.join(top, change.new)
                    new_size = os.stat(path).st_size
                    if kind != "A" and change.edited and new_size <= DIFF_FILE_BYTES:
                        same = blob_id(path, change.old_oid) == change.old_oid
            except OSError as e:
                word, line, failed = "not searched", f"readdef: not searched: {name} ({e.strerror})", True
            else:
                if kind == "A" and not new_size:
                    word, line = "new", f"added, empty: {name}"
                elif kind != "A" and (same or not change.edited):
                    if mode and (change.quiet or not change.edited):
                        word, line = "mode changed", f"mode changed: {name}{renamed}{mode}"
                    elif flag and change.quiet:
                        word, line, flag = "unmerged", f"unmerged: {name}{renamed}", ""
                    else:
                        word = "same bytes"
                        line = "changed in git's view only (line endings or an attribute), same bytes: "
                        line += f"{name}{renamed}{mode}"
                elif max(old_size, new_size) > DIFF_FILE_BYTES:
                    word, line = "too large", f"not compared, over {DIFF_FILE_BYTES} bytes: {name}{renamed}{mode}"
                    failed = True
        entry = Entry(at, local(change.new), old, word, line + flag if line else "")
        entries.append(entry)
        if not line:
            files.append((entry, change, old_size, new_size))

    # The definitions are looked up for some files at a time, until what is to be printed is over the size limit: the
    # files after that are only counted. Each time one git gives the hunks, each file in its own part, and one the
    # blobs, so that no more than these files are held.
    cap = max_chars() or MAX_CHARS
    blocks: dict[int, tuple[Block, Block]] = {}  # by Entry.at: signatures, names
    lines_before = [0]  # the characters of the one-line entries before each entry
    for entry in entries:
        lines_before.append(lines_before[-1] + (len(entry.line) + 1 if entry.line else 0))
    position = {entry.at: i for i, entry in enumerate(entries)}
    size, done, some = 0, 0, 16  # size: the characters of the blocks so far
    limit, read_bytes, late = DIFF_FIRST_BYTES, 0, False
    looking = time.monotonic()
    # Only what precedes a file in the order of the paths decides whether it can still be printed.
    while done < len(files) and size + lines_before[position[files[done][0].at]] <= cap:
        # After the first batch, so that every call gets further.
        if late := bool(done) and time.monotonic() - began >= DIFF_SECONDS:
            break
        taken, held, total = [], 0, 0  # bytes: of the sides that may be searched for definitions, and of all
        for _, change, old_size, new_size in files[done : done + some]:
            # A side without suffix counts here, though it is searched only when it is a script.
            searched = old_size if read_for_defs(change.old) else 0
            searched += new_size if read_for_defs(change.new) else 0
            if taken and (held + searched > limit or total + old_size + new_size > DIFF_BATCH_BYTES):
                break
            held += searched
            total += old_size + new_size
            taken.append(change)
        hunks_by_path = batch_hunks(git, diff, revisions, taken)
        wanted = [change.old_oid for change in taken if change.status[0] != "A"]
        wanted += [change.new_oid for change in taken if new_ref]
        blobs = blobs_of(git, list(dict.fromkeys(wanted)))
        batch = []  # (entry, change, old file or "", new file or "", hunks, old lines, new lines, lines on a side)
        for (entry, change, _, _), _ in zip(files[done:], taken, strict=False):
            kind = change.status[0]
            unread: list[str] = []
            old_blob = b"" if kind == "A" else blobs[change.old_oid]
            new_blob = b""
            if new_ref:
                new_blob = blobs[change.new_oid]
            else:
                try:
                    with open(os.path.join(top, change.new), "rb") as f:
                        new_blob = f.read()
                except OSError as e:
                    unread.append(f"readdef: not searched: {said_path(local(change.new))} ({e.strerror})")
                    failed = True
            old_file = new_file = ""
            if kind != "A":
                old_file = side_file(change.old, old_blob, f"{old_ref}:{change.old}")
            if new_ref:
                new_file = side_file(change.new, new_blob, f"{new_ref}:{change.new}")
            elif not unread and shown(change.new) == change.new:
                path = not_stdin(local(change.new))
                new_file = path if language_of(path) or path.lower().endswith(MARKDOWN) else ""
            hunks = hunks_by_path.get(change.new, [])
            if kind == "A":
                hunks = [(0, 0, 1, len(new_blob.splitlines()))]
            batch.append(
                (entry, change, old_file, new_file, hunks, (old_blob.split(b"\n"), new_blob.split(b"\n")), unread)
            )
        done += len(batch)
        code_files = [file for item in batch for file in item[2:4] if file and not file.lower().endswith(MARKDOWN)]
        name_paths(code_files)
        defs_of: dict[str, list[Def]] = {}
        why: dict[str, str] = {}  # the files that were not searched for definitions
        if code_files:
            # Only what outline() gets says how fast the search is: not every side that may be searched is.
            for file in code_files:
                with contextlib.suppress(OSError):
                    read_bytes += os.path.getsize(file)
            # What it says of a file goes under the header of that file.
            with contextlib.redirect_stdout(io.StringIO()) as said:
                result = outline(code_files, variables=True)
            if result is None:
                print(said.getvalue(), end="")
                return 2
            defs_of, cut, unsearched, crashed, _ = result
            told = said.getvalue().splitlines()
            for file in code_files:
                start = f"readdef: not searched: {file} ("
                if line := next((line for line in told if line.startswith(start)), ""):
                    told.remove(line)
                    why[file] = line.removeprefix(start).removesuffix(")")
                elif file in unsearched or normalized(file) in crashed:
                    why[file] = CRASHED
                elif cut and language_of(file) in ("c", "cpp"):
                    why[file] = "the search for C and C++ failed in part"
            for line in told:
                print(line)
            failed |= bool(cut) or bool(why)
        for entry, change, old_file, new_file, hunks, sides, unread in batch:
            kind = change.status[0]
            specs = (f"{old_ref}:{change.old}", as_argument(spelled(new_ref, change.new)))
            header = f"== {said_path(specs[1])}"
            if kind == "A":
                header += " (new file)"
            elif kind == "R":
                header += f" (renamed from {said_path(change.old if new_ref else local(change.old))})"
            if kind != "A" and change.old_mode != change.new_mode:
                header += f" (mode {change.old_mode} -> {change.new_mode})"
            if change.new in unmerged:
                header += " (unmerged)"
            # Both sides are read as the same kind of file, or nothing is said to be added or removed.
            markdown = new_file.lower().endswith(MARKDOWN)
            comparable = bool(new_file) and new_file not in why
            if kind != "A":
                comparable = comparable and bool(old_file) and old_file not in why
                comparable = comparable and old_file.lower().endswith(MARKDOWN) == markdown
            unread += [
                f"readdef: not searched: {said_path(spec)} ({why[file]})"
                for file, spec in zip((old_file, new_file), specs, strict=True)
                if file in why
            ]
            shown_as = None
            old_defs, new_defs = defs_of.get(old_file, []), defs_of.get(new_file, [])
            if markdown:
                try:
                    new_defs, new_shown = md_defs(new_file)
                    old_defs, old_shown = md_defs(old_file) if old_file and comparable else ([], {})
                    shown_as = old_shown, new_shown
                except OSError as e:
                    unread.append(f"readdef: not searched: {said_path(specs[1])} ({e.strerror})")
                    new_defs, comparable, failed = [], False, True
            blocks[entry.at] = diff_block(
                header,
                files=(old_file, new_file),
                hunks=hunks,
                sides=sides,
                defs=(old_defs, new_defs),
                shown_as=shown_as,
                specs=specs,
                added_file=kind == "A",
                names_only=(style == "names", style != "signatures"),
                comparable=comparable,
                unread=unread,
            )
            size += len(block_text(blocks[entry.at][1]))  # the style that is printed when not all of it fits
        # As many as are likely to fill what is left, and a few more.
        read = size + lines_before[position[entry.at]]
        some = min(max((cap - read) * done // max(read, 1) + 8, 16), 4 * some)
        # No more than the time that is left, or a quarter of it all, is likely to take at the speed so far: the limit
        # is looked at between batches only.
        spent = max(time.monotonic() - looking, 0.001)
        left_s = max(min(DIFF_SECONDS - (time.monotonic() - began), DIFF_SECONDS / 4), 0)
        if read_bytes:
            limit = min(max(int(read_bytes / spent * left_s), 1), 4 * limit, DIFF_BATCH_BYTES)

    # The trailing lines name some files and count the others.
    def some_of(names: list[str]) -> tuple[str, int]:
        taken, used = [], 0
        for name in names[:5]:
            used += len(quoted(name)) + 1
            if used > max(cap // 8, 100):
                break
            taken.append(quoted(name))
        return " ".join(taken), len(names) - len(taken)

    def listing(lead: str, names: list[str], hint: str = "") -> str:
        named, more = some_of(names)
        if not named:
            return f"{lead}: {len(names)} files{hint}\n"
        return f"{lead}: {named}{f' ({more} more{hint})' if more else ''}\n"

    untracked = ""
    if not new_ref and top:
        listed = git("ls-files", "--others", "--exclude-standard", "-z", "--", *(specs_of_paths or [":(top)"]))
        new = [os.fsdecode(path) for path in listed.split(b"\0") if path]
        if new := [path for path in new if path not in unindexed]:
            untracked = listing("untracked, not in the diff", new, "; git status lists them")
    notes = ""
    if unreadable:
        named = [local(path) for path in unreadable]
        notes = listing("readdef: not compared, cannot be read or not a regular file", named)
    if unchecked:
        notes += listing("readdef: not compared, marked assume-unchanged or skip-worktree in the index", unchecked)
    if links:
        # The index names them: git stays out of their config, and so does not see what is not committed in them.
        notes += listing("readdef: changes not committed inside submodules are not compared", links)
    for path in missing:
        where = submodule_of(git, path, revisions, top)
        where = f": it is in the submodule {quoted(where)}, whose files are not compared" if where else ""
        print(f"readdef: no file of either side matches: {quoted(path)}{where}")
        failed = True
    found = [path for path in paths if path not in missing]
    if not entries and not untracked and not (starts and not changes):
        if found or not paths:
            under = f" under {' '.join(map(quoted, found))}" if found else ""
            compared = " in the files that were compared" if unreadable or unchecked else ""
            print(f"readdef: no changes in {asked}{under}{compared}")
        print(notes, end="")
        return 2 if failed else 1
    print_diff(asked, found or paths, entries, blocks, untracked + notes, style=style, late=late)
    return 2 if failed else 0


def batch_hunks(
    git: Callable[..., bytes], diff: list[str], revisions: list[str], changes: list[Change]
) -> dict[str, list[tuple[int, int, int, int]]]:
    """The hunks of each of `changes`, by its new path, for the very pairs of files that the whole diff found. One git
    gives those that kept their path, with no rename detection; a renamed one takes a git of its own, as rename
    detection over some of the files can pair them in another way.
    """
    patch = [*diff, "-U0", "--inter-hunk-context=0", "--submodule=short", "--src-prefix=a/", "--dst-prefix=b/"]
    found: dict[str, list[tuple[int, int, int, int]]] = {}
    if kept := [f":(top,literal){change.new}" for change in changes if change.status[0] not in "AR"]:
        found = hunks_of(git(*patch, "--no-renames", *revisions, "--", *kept))
    for change in changes:
        if change.status[0] == "R" and change.edited:
            # The two blobs, or the old blob and the working-tree file.
            if len(revisions) == 2:
                # By their ids: git reads REF:PATH with .. in it as a range. "--": a file may be named as an id.
                pair = [change.old_oid, change.new_oid, "--"]
            else:
                pair = [change.old_oid, "--", f":(top,literal){change.new}"]
            found[change.new] = [hunk_of(m) for m in re.finditer(HUNK, git(*patch, *pair))]
    return found


def out_of_reach(path: str) -> bool:
    """Whether `path` cannot be looked at, as in a folder without the right to search it."""
    try:
        os.lstat(path)
    except PermissionError:
        return True
    except OSError:
        return False
    return False


def may_be_there(path: str) -> bool:
    return os.path.lexists(path) or out_of_reach(path)


def unreadable_files(git: Callable[..., bytes], specs: list[str], top: str) -> list[str]:
    """The tracked files under `specs` that git cannot take in: not to be read, or no file, symlink or folder, as a
    FIFO.
    """
    found = []
    for name in git("ls-files", "-z", "--full-name", "--", *(specs or [":(top)"])).split(b"\0"):
        path = os.path.join(top, os.fsdecode(name))
        try:
            mode = os.lstat(path).st_mode
        except OSError:
            continue  # gone: git says so itself
        kind = stat.S_IFMT(mode)
        odd = kind not in (stat.S_IFREG, stat.S_IFLNK, stat.S_IFDIR)
        if name and (odd or (kind == stat.S_IFREG and not os.access(path, os.R_OK))):
            found.append(os.fsdecode(name))
    return list(dict.fromkeys(found))


def read_for_defs(name: str) -> bool:
    """Whether the file `name` is of a kind to look up definitions in; one without suffix may be a script."""
    return not os.path.splitext(name)[1] or bool(language_of(name)) or name.lower().endswith(MARKDOWN)


def side_file(name: str, blob: bytes, spelled: str) -> str:
    """A temporary file for one side of a changed file, `blob` of the file `name`, to look up definitions in; "" when
    it is of a kind that has none. A script without suffix is known by its first line. A name that is not UTF-8 is not
    searched: ast-grep panics on it.
    """
    suffix = os.path.splitext(name)[1]
    if shown(name) != name or not read_for_defs(name):
        return ""
    path = blob_file(blob, suffix, spelled)
    return path if suffix or language_of(path) else ""


def blob_id(path: str, like: str) -> str:
    """The object id that git gives the bytes of the file `path`, with the hash of the id `like`."""
    import hashlib  # noqa: PLC0415 - here: only a diff needs it

    digest = (hashlib.sha1 if len(like) == 40 else hashlib.sha256)(usedforsecurity=False)
    with open(path, "rb") as f:
        digest.update(b"blob %d\0" % os.fstat(f.fileno()).st_size)
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def sizes_of(git: Callable[..., bytes], oids: list[str]) -> dict[str, int]:
    """The size of each of the blobs `oids`, read by one git."""
    if not oids:
        return {}
    out = git("cat-file", "--batch-check", feed="".join(f"{oid}\n" for oid in oids).encode())
    sizes = {}
    for oid, line in zip(oids, out.split(b"\n"), strict=False):
        words = line.split()
        if len(words) != 3:
            raise BadUse(f"readdef: git: cannot read the object {oid}")
        sizes[oid] = int(words[2])
    if len(sizes) < len(oids):
        raise BadUse(f"readdef: git: cannot read the object {oids[len(sizes)]}")
    return sizes


def narrowed(git: Callable[..., bytes], path: str, refs: tuple[str, str], top: str, here: str) -> str:
    """The PATH that narrows a diff for `path`: of a REF:path as a header of the diff spells it, REF one of `refs`, its
    path, which is from the root of the repository. Raises BadUse for another revision.
    """
    if os.path.exists(path) or not (split := split_rev_path(path)) or split[2]:
        return path
    ref, named, _ = split
    if ref not in refs:
        try:
            git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
        except BadUse:
            return path  # a file name with a colon
        raise BadUse(f"readdef: {quoted(path)}: a diff is narrowed by PATH, not REF:path; give {quoted(named)}")
    if not top or named.startswith(("./", "../")):
        return named
    return slashed(os.path.relpath(os.path.join(top, named), os.path.realpath(here)))


def from_root(path: str, top: str) -> str:
    """`path`, relative to the current folder or absolute, from the root `top` of the repository. Symlinked folders are
    followed, as git follows none.
    """
    if not top:
        return slashed(os.path.normpath(path))
    head, base = os.path.split(os.path.normpath(path))
    real = os.path.join(os.path.realpath(head or "."), base)
    return slashed(os.path.relpath(real, os.path.realpath(top)))


def changes_from(
    changes: list[Change], start: str, top: str, local: Callable[[str], str], *, narrowed_by_paths: bool
) -> list[Change]:
    """The `changes`, in the order of their paths, from the file that `start`, as from:FILE, names; when it is not among
    them, from the next one, with a line that says so. from:#N starts at the Nth of them, as readdef gives it where a
    FILE is too long for the size limit.
    """
    path = start.removeprefix(FROM)
    if path.startswith("#") and path[1:].isascii() and path[1:].isdigit() and len(path) <= 12 and int(path[1:]):
        if int(path[1:]) > len(changes):
            raise BadUse(f"readdef: {start}: there are {len(changes)} changed files")
        return changes[int(path[1:]) - 1 :]
    wanted = from_root(path, top) if path else ".."
    if wanted == ".." or wanted.startswith("../"):
        raise BadUse(f"readdef: {quoted(start)} names no file of the repository")
    key = os.fsencode(wanted)
    for at, change in enumerate(changes):
        if change.new == wanted:
            return changes[at:]
    among = "among the changed files of these PATHs" if narrowed_by_paths else "in the diff"
    long = len(path) > (max_chars() or MAX_CHARS) // 8
    named = "the from: file" if long else quoted(path)
    for at, change in enumerate(changes):
        if os.fsencode(change.new) > key:
            onward = "the next one" if long else quoted(local(change.new))
            print(f"readdef: {named} is not {among}; going on from {onward}")
            return changes[at:]
    print(f"readdef: {named} is not {among}, and no changed file comes after it")
    return []


def submodule_of(git: Callable[..., bytes], path: str, revisions: list[str], top: str) -> str:
    """The submodule of one of `revisions`, or of the index, that holds `path`, as reached from here; "" for none."""
    if not top:
        return ""
    parts = from_root(path, top).split("/")
    above = ["/".join(parts[:n]) for n in range(1, len(parts))]
    if not above or parts[0] == "..":
        return ""
    specs = [f":(top,literal){folder}" for folder in above]
    listed = b"".join(git("ls-tree", "--full-tree", "-z", rev, "--", *above) for rev in revisions)
    listed += git("ls-files", "--stage", "--full-name", "-z", "--", *specs)
    for entry in listed.split(b"\0"):
        about, _, name = os.fsdecode(entry).partition("\t")
        if about.startswith("160000 ") and name in above:
            return slashed(os.path.relpath(os.path.join(top, name), os.path.realpath(os.getcwd())))
    return ""


def resolved_path(path: str) -> str:
    """`path` with its symlinked folders resolved, relative to the current folder."""
    head, base = os.path.split(path)
    real = os.path.realpath(path) if base in ("", ".", "..") else os.path.join(os.path.realpath(head or "."), base)
    return slashed(os.path.relpath(real, os.path.realpath(os.getcwd())))


def pathspecs_of(
    git: Callable[..., bytes], paths: list[str], revisions: list[str], top: str, *, listed_only: bool = False
) -> tuple[list, list]:
    """The pathspecs of `paths`, and those of `paths` that name no file of the `revisions`, or of the working tree when
    there is one. The paths that are no glob and go through no symlink are looked up by one git for all of them. With
    `listed_only`, one of these that this lookup does not find is missing, and gets no lookup of its own.
    """
    if not paths:
        return [], []
    empty = git("hash-object", "-t", "tree", "--stdin").decode().strip()  # the tree without files; nothing is written
    plain: dict[str, str] = {}  # path -> the same from the root of the repository
    for path in paths if top else []:
        norm = slashed(os.path.normpath(path))
        if norm == resolved_path(path) and not (has_glob(path) and not os.path.exists(path)):
            root = from_root(norm, top)
            if root != ".." and not root.startswith("../"):
                plain[path] = root
    held: set[str] = set()  # the files that they match, and the folders that hold those
    folders: set[str] = set()
    asked: set[str] = set()  # the paths that one git has answered for
    if len(plain) > 1 or (listed_only and plain):
        specs = [f":(literal){path}" for path in plain]
        # What git refuses here is looked up path by path.
        with contextlib.suppress(BadUse):
            listing = ["diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", empty]
            listed = b"".join(git(*listing, rev, "--", *specs) for rev in revisions)
            if len(revisions) == 1:
                listed += git("ls-files", "-z", "--full-name", "--cached", "--others", "--", *specs)
            for name in filter(None, os.fsdecode(listed).split("\0")):
                held.add(name)
                while name:
                    name = name.rpartition("/")[0]
                    folders.add(name or ".")
            if listed_only:
                asked = set(plain)
    specs_of_paths, missing = [], []
    for path in paths:
        root = plain.get(path)
        if root is not None and (root in folders or (root in held and not path.endswith("/"))):
            spec, found = f":(literal){path}", True
        elif path in asked:
            spec, found = f":(literal){path}", False
        else:
            spec, found = pathspec_of(git, path, revisions, top, empty)
        specs_of_paths.append(spec)
        if not found:
            missing.append(path)
    return specs_of_paths, missing


def pathspec_of(git: Callable[..., bytes], path: str, revisions: list[str], top: str, empty: str) -> tuple[str, bool]:
    """The pathspec of `path`, and whether it names a file of one of the `revisions`, or of the working tree when there
    is one. Git follows no symlinked folder, so a path that matches nothing is tried with its folders resolved. `empty`
    is the tree without files.
    """
    specs = [
        f":({'glob' if has_glob(spelling) and not os.path.exists(spelling) else 'literal'}){spelling}"
        for spelling in dict.fromkeys((path, resolved_path(path)))
    ]
    for spec in specs:
        # Git refuses a path outside the repository, which the resolved spelling may not be.
        with contextlib.suppress(BadUse):
            if in_either(git, spec, revisions, top, empty):
                return spec, True
    return specs[-1], False


def in_either(git: Callable[..., bytes], spec: str, revisions: list[str], top: str, empty: str) -> bool:
    """Whether the pathspec `spec` names a file of one of the `revisions`, or of the working tree when there is one."""
    if any(git("diff", "--no-ext-diff", "--no-renames", "--name-only", empty, rev, "--", spec) for rev in revisions):
        return True
    return len(revisions) == 1 and bool(top) and bool(git("ls-files", "-z", "--cached", "--others", "--", spec))


def encodings(git: Callable[..., bytes], paths: list[str]) -> dict[str, str]:
    """Of the working-tree files `paths`, those that a working-tree-encoding attribute stores in another encoding than
    UTF-8, with its name.
    """
    stored: dict[str, str] = {}
    for start in range(0, len(paths), 500):
        words = os.fsdecode(git("check-attr", "-z", "working-tree-encoding", "--", *paths[start : start + 500]))
        parts = words.split("\0")
        for path, value in zip(parts[::3], parts[2::3], strict=False):
            if value.lower() not in ("unspecified", "unset", "set", "utf-8", "utf8", ""):
                stored[path] = said_path(value)
    return stored


# One changed file: its place among the changed files, its path and that it was renamed from, as reached from here, what
# happened to it, and its one line, or "" for one whose definitions are listed.
Entry = namedtuple("Entry", "at path old kind line")


def rest_line(left: list[Entry], call: str, cap: int, folders_room: int, budget: int, *, late: bool = False) -> str:
    """The line that counts the changed files `left` out of a diff and says how to go on from the first of them: `call`
    is the call without its cursor. It is as full as `budget` characters allow. `late`: the time limit stopped the
    diff, not the size limit.
    """
    kinds = Counter(entry.kind for entry in left)
    what = "" if set(kinds) == {"changed"} else f" ({', '.join(f'{n} {kind}' for kind, n in kinds.items())})"
    first = left[0].path
    number = quoted(f"{FROM}#{left[0].at + 1}")
    cursor = quoted(FROM + (f"./{first}" if first.startswith("#") else first))  # from:#N is a number
    if shown(first) != first:
        cursor = number  # readdef-mcp takes no argument with bytes that are not UTF-8
    onward = f"{call} {cursor}"
    if len(onward) > cap // 4:  # many or long PATHs are not repeated
        onward = f"this call again with {cursor} as its from:"
    why = f"stopped after {DIFF_SECONDS:g} s" if late else f"over {cap} characters"
    head = f"readdef: {why}; {len(left)} changed files not printed"
    folders = ""
    if folders_room:
        counts = per_folder([as_argument(entry.path) for entry in left])
        folders = folder_counts(counts, folders_room, apart=True) or quoted(next(iter(counts)))
        folders = f", in: {folders}" if len(folders) <= folders_room else ""
    for line in (f'{head}{what}{folders}; read next: {onward} (MCP: "outline")\n', f"{head}; read next: {onward}\n"):
        if len(line) <= budget:
            return line
    return f"readdef: {len(left)} more files; read next: this call again with {number} as its from:\n"


def print_diff(
    asked: str,
    paths: list[str],
    entries: list[Entry],
    blocks: dict[int, tuple[Block, Block]],
    trailer: str,
    *,
    style: str | None,
    late: bool,
) -> None:
    """Print the changed files `entries` of a diff, in the order of their paths, and the `trailer` lines within the size
    limit: with names when the signatures do not fit, unless a style is forced. When not all fits, the files up to one
    of them are printed, each under its header or in its line, and the rest is counted, with the call that goes on
    there: so each file is printed once. With `late`, the time limit ended the looking up.
    `blocks` holds, by Entry.at, what lists the definitions: signatures and names; it may lack those after a file that
    a limit is passed at.
    """
    cap = max_chars() or MAX_CHARS
    room = cap - sys.stdout.tell()
    asked = asked if re.fullmatch(r"[\w./~^-]+", asked) else quoted(asked)
    flags = [f"--{style}"] if style else []
    call = " ".join(["--outline", *flags, asked, *map(quoted, paths)])
    ready = [bool(entry.line) or entry.at in blocks for entry in entries]
    side = 0

    def text_of(entry: Entry) -> str:
        return f"{entry.line}\n" if entry.line else block_text(blocks[entry.at][side])

    def joined(shown_ones: list[str]) -> str:
        """The texts of the first entries: the blocks, then the lines."""
        of = list(zip(entries, shown_ones, strict=False))
        return "".join(t for e, t in of if not e.line) + "".join(t for e, t in of if e.line)

    def whole() -> int:
        return sum(len(text_of(entry)) for entry, there in zip(entries, ready, strict=True) if there) + len(trailer)

    note = ""
    if whole() > room and style is None:
        side = 1
        if any(signatures != names for signatures, names in blocks.values()):
            note = switched_note(cap)
    if all(ready) and whole() + len(note) <= room:
        print(joined([text_of(entry) for entry in entries]), trailer, note, sep="", end="")
        return
    folders_room = max(cap // 32, 60)
    room -= len(trailer)

    def reserve(at: int) -> int:
        """At most what the line takes that goes on from entries[at]."""
        if at == len(entries):
            return 0
        return len(rest_line(entries[at:], call, cap, 0, cap * 2)) + folders_room + 6

    texts: list[str] = []
    used = 0
    for i, entry in enumerate(entries):
        if not ready[i]:
            break
        text = text_of(entry)
        # One file at least, so that the next call starts further on.
        if i and used + len(text) + reserve(i + 1) + len(note) > room:
            break
        texts.append(text)
        used += len(text)
    left = entries[len(texts) :]
    late = late and bool(left) and not ready[len(texts)]  # or the size limit ends it sooner
    line = rest_line(left, call, cap, folders_room, cap * 2, late=late) if left else ""
    if len(texts) == 1 and used + len(line) + len(note) > room:
        note = ""
        entry = entries[0]
        header = entry.line.split(" (renamed from ")[0] if entry.line else blocks[entry.at][side].header
        if left:
            line = rest_line(left, call, cap, folders_room, room - min(used, len(header) + 60), late=late)
        if used > room - len(line):
            texts = [f"{header}\n" if entry.line else cut_block(blocks[entry.at][side], room - len(line))]
    print(joined(texts), trailer, note, line, sep="", end="")


def outlined(argv: list[str], typed: list[str] | None = None) -> int:  # noqa: PLR0911 - one per way to end
    """`readdef --outline FILE...`: the definitions of each file, with their line ranges and headers, without their
    bodies, in one of two styles — signatures (the header) or names (the name alone). A FILE may be a glob, as in
    the other forms; a folder, named or matched by a glob, outlines the files a folder search reads, skipping
    silently the types readdef does not cover and the files without definitions. Without a
    style flag readdef picks: signatures for a named file, names for a folder's files, and names throughout when
    the signatures would not fit the size limit, with one line saying so and how to get signatures. --names and
    --signatures force a style, which is never switched; a forced style that does not fit is capped as usual. Bad
    use — no FILE, a name, `-e`, `--near` or FILE:LINE — gets one line saying what to give instead, not the usage.
    Exit 0 when every named file holds a definition or heading, 1 when one holds none, 2 on bad use, a file that
    is not there or not searched, or a failed search.
    """
    if argv[:1] in (["-h"], ["--help"]):
        print(USAGE)
        return 0
    # The style flags are taken out before globs are expanded, so a glob that matches a file named --names or
    # --signatures outlines that file instead of setting the style. The word after -e is the text searched for,
    # never a flag.
    style: str | None = None  # "names" or "signatures" forced by the caller; None: readdef picks
    rest: list[str] = []
    items: list[tuple[str, bool]] = []  # (path, is_folder) in the order given, one per real file or folder
    seen: set[str] = set()
    whole: set[str] = set()  # real paths given without lines
    ranged: dict[str, tuple[list[str], list[tuple[int, int]]]] = {}  # real path -> the lines given, as typed and read
    lost: list[str] = []
    try:
        texts = pattern_words(argv)
        for i, arg in enumerate(argv):
            if arg in ("--names", "--signatures") and i not in texts:
                forced = arg[2:]
                if style is not None and style != forced:
                    raise BadUse('readdef: choose one of --names and --signatures, not both (MCP: "style")')
                style = forced
            else:
                rest.append(arg)
        texts = pattern_words(rest)
        if ranges := [arg for i, arg in enumerate(rest) if i not in texts and diff_range(arg)]:
            if len(ranges) > 1:
                raise BadUse(f"readdef: give one range, not {' and '.join(map(quoted, ranges))}")
            others = list(rest)
            others.remove(ranges[0])
            return diff_outline(ranges[0], others, style)
        for arg in expand_glob_args(rest, keep_names=False, with_folders=True):
            if os.path.isfile(arg) or os.path.isdir(arg):
                path = not_stdin(arg)
                real = os.path.realpath(path)
                whole.add(real)
                if real not in seen:  # one outline per real file or folder, the first spelling kept
                    seen.add(real)
                    items.append((path, os.path.isdir(arg)))
            elif arg == "-e":
                # -e with --outline: the modes do not go together; without --outline the call is the -e form,
                # whose word after -e is the text searched for, so the suggested command keeps it.
                if rest[-1] == "-e":  # no pattern after -e: there is no -e command to suggest
                    raise BadUse(
                        "readdef: --outline does not go with -e; give files to outline, or search with readdef -e"
                        ' PATTERN FILE (MCP: "pattern")'
                    )
                command = "readdef " + " ".join(quoted(a) for a in rest)
                # the flag the caller gave, not one aliases() added: --outline when it was typed, else the style flag
                drop = "--outline" if not typed or "--outline" in typed else typed[-1]
                raise BadUse(
                    f'readdef: --outline does not go with -e; drop {drop}: {command} (MCP: give it in "pattern")'
                )
            elif arg == "--near":
                raise BadUse("readdef: --near does not go with --outline")
            elif m := LOCATION.fullmatch(arg):
                if all(last is None for _, last in spots_of(m[2])):
                    # a FILE:LINE: the definition around it is read without --outline, as a plain location
                    raise BadUse(
                        f"readdef: --outline takes a file or FILE:A-B; for the definition around a line use readdef"
                        f' {quoted(arg)} (MCP: give it in "locations")'
                    )
                if os.path.isdir(m[1]):
                    raise BadUse(f"readdef: --outline takes a line range of a file, not of the folder {quoted(m[1])}")
                if not os.path.isfile(m[1]):
                    lost.append(m[1])
                    continue
                path = not_stdin(m[1])
                real = os.path.realpath(path)
                typed_lines, spans = ranged.setdefault(real, ([], []))
                typed_lines.append(m[2])
                spans.extend(lines_asked(path, m[2]))
                if real not in seen:
                    seen.add(real)
                    items.append((path, False))
            elif has_glob(arg):
                lost.append(arg)  # a glob that matches nothing: missing_path says no file matches, not a name
            elif "/" in arg or os.sep in arg or os.path.splitext(arg)[1][1:] in PATH_SUFFIXES:
                lost.append(arg)  # a path that is not there, reported below and searched past
            elif arg[:1] == "-":
                # an option readdef does not know; the suggestion keeps the style flag, which stands apart from rest
                raise BadUse(unknown_option(arg, ["--outline", *([f"--{style}"] if style else []), *rest]))
            elif valid_name(arg):
                # a name: --outline takes files only; the plain form prints the definition
                raise BadUse(
                    f"readdef: --outline takes files, not the name {quoted(arg)}; for its definition use readdef"
                    f' {quoted(arg)} (MCP: give it in "names")'
                )
            else:
                raise BadUse(
                    f"readdef: --outline takes files, not {quoted(arg)}; give a file, e.g. readdef --outline a.py"
                    ' (MCP: "outline": ["a.py"])'
                )
        if not items and not lost:
            raise BadUse('readdef: --outline needs a file, e.g. readdef --outline a.py (MCP: "outline": ["a.py"])')
    except BadUse as e:
        print(e)
        return 2
    said = missing_path(lost)  # a glob that matches no file says so, not that there is no such file
    # Beside an argument that is not there, a folder is where that file was looked for: it is not outlined whole.
    left_out = [path for path, is_folder in items if is_folder] if lost else []
    items = [item for item in items if item[0] not in left_out]
    if not items:
        print(said[lost[0]])
        return 2
    if left_out:
        print(f"readdef: not outlined beside an argument that is not there: {' '.join(left_out)}")
    for arg in lost:
        print(said[arg])
    name_paths(path for path, _ in items)
    # A folder outlines the files a folder search reads, minus what is already outlined: named files win wherever
    # they are given, and earlier folders win over later ones. A folder with no files says so.
    named = {os.path.realpath(path) for path, is_folder in items if not is_folder}
    emitted = set(named)
    direct = {os.path.realpath(arg) for arg in rest if os.path.isdir(arg)}  # named, not matched by a glob
    expanded: list[tuple[str, bool]] = []  # (file, from_folder), in the order given
    failed = bool(lost)
    lists = folder_lists([path for path, is_folder in items if is_folder])
    for path, is_folder in items:
        if not is_folder:
            expanded.append((path, False))
            continue
        # A folder search reads only the file types readdef covers; the others are skipped silently, not reported
        # one by one, so they cannot push the definitions out or fail the call. A folder a glob matched that holds
        # no covered files is skipped silently too; a named folder says so, as before.
        listed, errors = lists[path]
        if listed is None:
            failed = True
            say_not_listed([path], errors)
            continue
        files = source_first(f for f in listed if language_of(f) or f.lower().endswith(MARKDOWN))
        say_rg_errors(errors)
        failed |= not all(map(rule_skipped, errors))
        new = []
        for file in files:
            real = os.path.realpath(file)
            if real not in emitted:
                emitted.add(real)
                new.append(file)
        if not files and os.path.realpath(path) in direct:
            failed = True
            print(f"readdef: {path} is a folder with no files to outline")
        expanded.extend((file, True) for file in new)
    code_items = [(path, from_folder) for path, from_folder in expanded if not path.lower().endswith(MARKDOWN)]
    md_items = [(path, from_folder) for path, from_folder in expanded if path.lower().endswith(MARKDOWN)]
    defs_of: dict[str, list[Def]] = {}
    md_of: dict[str, list[str]] = {}
    unsearched: set[str] = set()
    odd = [path for path, _ in code_items if shown(path) != path]  # ast-grep panics on a name that is not UTF-8
    if odd:
        say_not_utf_8(odd, "not searched")
        failed = True
        code_items = [item for item in code_items if item[0] not in odd]
    if code_items:
        result = outline([path for path, _ in code_items], variables=True)
        if result is None:
            return 2
        defs, cut, unsearched, crashed, _ = result
        code_paths = {normalized(path) for path, _ in code_items}
        failed |= bool(cut) or bool(unsearched) or bool(crashed & code_paths)
        defs_of = {path: defs[path] for path, _ in code_items}
    unsearched |= set(odd)
    ranged = {real: asked for real, asked in ranged.items() if real not in whole}
    spots: dict[str, str] = {}  # a path given with lines -> what follows it
    for path, from_folder in expanded:
        if not from_folder and ranged and (asked := ranged.get(os.path.realpath(path))):
            spots[path] = f":{','.join(asked[0])}"
    spans_of = {path: ranged[os.path.realpath(path)][1] for path in spots}
    for path, spans in spans_of.items():
        if path in defs_of:  # those that start or end in the lines asked for, and those around them
            defs_of[path] = [d for d in defs_of[path] if any(d.first <= b and a <= d.last for a, b in spans)]
    for path, _ in md_items:
        lines = md_outline_lines(path, spans_of.get(path))
        if lines is None:
            failed = True
            unsearched.add(path)
        else:
            md_of[path] = lines
    nothing = False
    # (path, signatures text, names text, from a folder), in the order given; a text is None when that style is
    # not computed — forced the other way, or not needed for the automatic pick. A Markdown heading and a
    # no-definitions line read the same in both styles.
    blocks: list[tuple[str, str | None, str | None, bool]] = []
    for path, from_folder in expanded:
        if path in spots and path not in unsearched and not (md_of.get(path) or defs_of.get(path)):
            nothing = True
            line = f"readdef: no definitions found in {rev_display(path)}{spots[path]}\n"
            blocks.append((path, line, line, from_folder))
            continue
        if path in md_of:
            text = "\n".join(md_of[path]) + "\n"
            blocks.append((path, text, text, from_folder))
            continue
        defs = defs_of.get(path)
        if defs:
            # Signatures only where they may be shown — forced, or picked for a named file — and names unless
            # forced away: under --names no signature is computed at all.
            sig = (
                None
                if style == "names" or (style is None and from_folder)
                else "\n".join(outline_lines(path, defs, names_only=False)) + "\n"
            )
            names = None if style == "signatures" else "\n".join(outline_lines(path, defs, names_only=True)) + "\n"
            blocks.append((path, sig, names, from_folder))
        elif path in defs_of and path not in unsearched and not from_folder:
            # a named file searched without definitions; of one not searched, the line that says why is already
            # printed. A folder's files without definitions are skipped silently, so they cannot push the
            # definitions of the other files out either.
            nothing = True
            line = f"readdef: no definitions found in {path}\n"
            blocks.append((path, line, line, from_folder))
    if not blocks and not failed and not nothing:
        # every file came from a folder and holds no definitions: one line, not one per file
        print("readdef: no definitions found")
        nothing = True
    # The style of each block: forced by the caller, or readdef's pick — signatures for a named file, names for a
    # file a folder gave. An automatic outline whose signatures would not fit the size limit shows names
    # throughout and says so; a forced style is never switched.
    code = 2 if failed else 1 if nothing else 0
    cap = max_chars() or MAX_CHARS
    try:
        pos = sys.stdout.tell()  # what the messages above printed; outlined() runs inside answer()'s redirect
    except OSError:  # a stdout that cannot tell where it is: no room is assumed, every block is named below
        pos = cap
    chosen: list[str] = []
    names_alone: list[bool] = []  # for each of them, whether it has names alone
    for _, sig, names, from_folder in blocks:
        if style == "signatures":
            text, in_names = sig, False
        elif style == "names":
            text, in_names = names, True
        else:
            text, in_names = (names, True) if from_folder else (sig, False)
        assert text is not None  # computed for the style above, for every block
        chosen.append(text)
        names_alone.append(in_names)
    # The outline of named files may cross the limit, as a definition may; one of a folder or glob, or one after
    # definitions, may not.
    named_only = not any(os.path.isdir(arg) or (has_glob(arg) and not os.path.exists(arg)) for arg in rest)
    hard = not named_only or CALL.sources or "READDEF_MAX_CHARS" in os.environ
    over = cap if hard else max(cap, OVER_CHARS)
    note = ""

    def held_line(left: list[int]) -> str:
        """The line naming the blocks in `left`, with the command that prints them in the style they were shown."""
        paths = [(blocks[i][0], spots.get(blocks[i][0], "")) for i in left]
        return left_out_line(cap, paths, all(names_alone[i] for i in left))

    # The size limit: of named files, whole blocks that do not fit are held back and named in one line with the
    # command that prints them in the style shown; a folder or glob outline that does not fit names its files instead.
    def fit(given: list[str]) -> list[int]:
        """The blocks of `given` that do not fit, in file order; the lines naming them must fit too."""
        left: list[int] = []
        reserve = 0
        for _ in range(len(blocks) + 2):  # the naming lines grow as blocks move between printed and left
            room = cap - pos - reserve
            crossed = False  # a block was taken past the limit: nothing follows it
            left = []
            for i, block in enumerate(given):
                size = len(block)
                if not crossed and (size <= room or (room > 0 and size <= room + over - cap)):
                    crossed = size > room
                    room -= size
                else:
                    left.append(i)
            line = held_line(left) if left else ""
            if len(note) + len(line) <= reserve:
                break
            reserve = len(note) + len(line)
        return left

    switched = (
        style is None
        and any(sig != names and not from_folder for _, sig, names, from_folder in blocks)
        and pos + sum(map(len, chosen)) > cap
        and (over == cap or bool(fit(chosen)))
    )
    if switched:
        chosen = []
        for _, _, names, _ in blocks:
            assert names is not None  # computed unless signatures were forced, and switched implies not forced
            chosen.append(names)
        names_alone = [True] * len(blocks)
    note = switched_note(cap) if switched else ""
    if pos + sum(map(len, chosen)) + len(note) <= cap:
        left = []
    else:
        left = fit(chosen)
        if left and not named_only:
            # A folder or glob outline that does not fit gives the names of its files, without their definitions.
            # A file the caller named keeps its outline where that leaves room for the names.
            typed_files = {os.path.realpath(arg) for arg in rest if os.path.isfile(arg)} | set(ranged)
            head = (
                f"readdef: over {cap} characters; files named without their definitions, for those give a file or a"
                ' subfolder to --outline (MCP: "outline")\n'
            )
            room = cap - pos - len(head)
            kept: dict[str, str] = {}  # a path the caller named -> its outline
            for (path, *_), text in zip(blocks, chosen, strict=True):
                if os.path.realpath(path) in typed_files and len(text) <= room - cap // 4:
                    kept[path] = text
                    room -= len(text)
            listed = names_by_folder([path for path, _ in expanded if path not in kept], room)
            chosen, note, left = [*kept.values(), head + listed], "", []
        if blocks and len(left) == len(blocks) and (len(blocks) > 1 or CALL.sources):
            # Not one block fits whole: the first block prints its lines while they fit, and one line names every
            # file not printed whole, with the command that outlines them — no file is dropped without being named.
            held = held_line(list(range(len(blocks))))
            room = cap - pos - len(note) - len(held)
            taken: list[str] = []
            for row in chosen[0].splitlines(keepends=True):
                if len(row) > room:
                    break
                taken.append(row)
                room -= len(row)
            print("".join(taken), end="")
            print(note, end="")
            print(held, end="")
            return code
        if blocks and len(left) == len(blocks):
            left = []  # one file alone: all print, and the limit in answer() cuts them as it always has
    left_set = set(left)
    for i, text in enumerate(chosen):
        if i not in left_set:
            print(text, end="")
    print(note, end="")
    if left:
        print(held_line(left), end="")
    if over > cap and pos < cap and sys.stdout.seekable() and sys.stdout.tell() <= over:
        CALL.outline_limit = over  # answer() leaves it whole
    return code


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


def is_in(wanted: list[str], chain: list[str]) -> bool:
    """Whether the last of `wanted` is the innermost container and the others are around it, in this order."""
    if not chain or chain[-1] != wanted[-1]:
        return False
    rest = iter(chain[:-1])
    return all(name in rest for name in wanted[:-1])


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


def as_request(owner: str, name: str) -> str:
    """The request for the `name` that `owner` holds, as an argument."""
    request = f"{owner}.{name}"
    # As an argument, `a.sh` or an existing `a.b` is read as a path.
    if os.path.exists(request) or os.path.splitext(request)[1][1:] in PATH_SUFFIXES:
        return f"{owner}#{name}"
    return request


def set_qualified(
    name: str,
    held: dict[tuple[str, int, int], tuple[list[str], ...]],
    cooked: dict[tuple[str, int, int], tuple[str, int, int]],
) -> None:
    """Note in CALL.qualified what each definition of `name` in `held`, of chains_of(), is in. `cooked` has for each the
    span that is printed.
    """
    for span, (_, _, short) in held.items():
        # `constructor.name` is what a constructor's own locals would give: no class. A C macro that makes definitions,
        # as TEST_F, is in a namespace at most, which tells them not apart.
        macro = MACRO.fullmatch(name) and os.path.splitext(span[0])[1][1:] in C_SUFFIXES
        if short and short[-1] != "constructor" and not macro and IDENT.fullmatch(short[-1]) and IDENT.fullmatch(name):
            CALL.qualified[cooked[span]] = as_request(short[-1], name)


def qualify(
    name: str,
    listed: list[tuple[str, int, int]],
    found: dict[str, set[tuple[str, int, int]]],
    at: dict[tuple[str, str], list[tuple[int, int]]],
) -> None:
    """set_qualified() for the places `listed`, which are printed spans of definitions of `name`, if it has code."""
    files = {path for path, _, _ in listed}
    cooked = {span: with_comment(span) for span in found.get(name, ()) if span[0] in files}
    places_listed = set(listed)
    set_qualified(name, chains_of(name, {span for span in cooked if cooked[span] in places_listed}, at), cooked)


def in_turns(
    name: str, walked: list[tuple[str, int, int]], variables: set[tuple[str, str, int, int]]
) -> list[tuple[str, int, int]]:
    """`walked` with one definition of each folder in turn, so that the first of them are not all of one folder:
    those of source files first, and of those, variables last.
    """
    ranked: dict[tuple[tuple[bool, bool], str], list[tuple[str, int, int]]] = {}
    for span in sorted(walked):
        rank = set_apart(span[0]), (name, *span) in variables
        ranked.setdefault((rank, os.path.dirname(span[0])), []).append(span)
    turns = [(rank, turn, folder, span) for (rank, folder), held in ranked.items() for turn, span in enumerate(held)]
    return [span for *_, span in sorted(turns)]


def side_by_side(spans: list[tuple[str, int, int]], shown: dict[str, str]) -> tuple[str, int, int, str] | None:
    """Where more than half of `spans` are in SIBLINGS or more folders with the same parent, and more than half of
    those in folders whose definitions can all be printed: that parent, the number of those folders, how many of
    `spans` they hold, and the first of the folders, by `spans`, that can be printed. `shown` has each file's path as
    it is written.
    """
    held: dict[str, list[tuple[str, int, int]]] = {}  # folder -> those in it or below
    for span in spans:
        folder = os.path.dirname(shown[span[0]])
        while folder and folder != os.path.dirname(folder):
            held.setdefault(folder, []).append(span)
            folder = os.path.dirname(folder)
    beside: dict[str, list[str]] = {}
    for folder in held:
        beside.setdefault(os.path.dirname(folder), []).append(folder)
    for parent, folders in sorted(beside.items(), key=lambda item: -len(item[1])):
        count = sum(len(held[folder]) for folder in folders)
        if len(folders) >= SIBLINGS and 2 * count > len(spans):
            fit = [folder for folder in folders if not too_long(held[folder])]
            if 2 * sum(len(held[folder]) for folder in fit) > count:
                return parent or ".", len(folders), count, fit[0]
    return None


def may_hold(path: str, owner: str) -> bool:
    """Whether the file `path` can have something in a container named `owner`. In Python such a container is a class
    or a def, so the file has that line. shortcut: in other languages a container has too many forms, so the word is
    enough and a name in thousands of files costs an outline of each; narrow a language when that is measured slow.
    """
    word = owner.encode("utf-8", "surrogateescape")
    try:
        with open(path, "rb") as f:
            text = f.read()
    except (OSError, MemoryError):
        return False
    if word not in text:
        return False
    if language_of(path) != "python":
        return True
    return re.search(rb"\b(?:class|def)[ \t]+" + re.escape(word) + rb"\b", text) is not None


def class_request(
    name: str,
    sample: list[tuple[str, int, int]],
    held: dict[tuple[str, int, int], tuple[list[str], ...]],
    *,
    found: set[tuple[str, int, int]],
    cooked: dict[tuple[str, int, int], tuple[str, int, int]],
    at: dict[tuple[str, str], list[tuple[int, int]]],
) -> str:
    """`Class.name` for a Class of the definitions `sample` that has few enough definitions of `name` to have them all
    printed, else "". `held` is chains_of() `sample` or more, `found` are the definitions of `name` and `cooked` has
    for each the span that is printed.
    """
    owners = dict.fromkeys(owner for span in sample if span in held for owner in sorted(innermost(held[span])))
    fit = [
        owner
        for owner in owners
        if owner not in ("prototype", "this", "constructor") and IDENT.fullmatch(owner) and IDENT.fullmatch(name)
    ]
    files = {path for path, _, _ in found}
    for owner in fit[:OWNERS_TRIED]:
        # Only the files that can hold it need an outline.
        holding = {path for path in files if may_hold(path, owner)}
        of_file = chains_of(name, {span for span in found if span[0] in holding}, at)
        its = outermost({cooked[span] for span, ways in of_file.items() if owner in innermost(ways)})
        if its and not too_long(its):
            return as_request(owner, name)
    return ""


def short_answer(
    request: str,
    walked: list[tuple[str, int, int]],
    variables: set[tuple[str, str, int, int]],
    asked: tuple[dict, dict, list[str]],
) -> tuple[str, list[tuple[str, int, int]]] | None:
    """For a name with more definitions in searched folders than are printed: the line that counts them by folder and
    says how to get one, and as many of their places as SHORT_CHARS holds, or SIBLING_PLACES where the line asks for
    a folder. None when nothing tells them apart, so that none can be asked for alone. `walked` are the definitions,
    `asked` is as in choose().
    """
    found, at, given = asked
    parts = SEPARATOR.split(request)
    name = parts[-1]
    if not found.get(name):  # a heading
        return None
    files = {path for path, _, _ in walked}
    cooked = {span: with_comment(span) for span in found[name]}
    # A request that already names a container can only be narrowed by folder or file. So can a C macro that makes
    # definitions, as TEST_F: what it is in is not what tells them apart.
    macro = MACRO.fullmatch(name) and all(os.path.splitext(path)[1][1:] in C_SUFFIXES for path in files)
    classed = len(parts) == 1 and not macro
    if len(files) == 1:
        searched = set(walked)
        inside = [span for span in cooked if cooked[span] in searched]
        ways = chains_of(name, set(inside), at) if classed else {}
        if len({frozenset(innermost(ways[span])) if span in ways else frozenset() for span in inside}) < 2:
            return None
    spans = in_turns(name, walked, variables)
    by_printed = {printed: span for span, printed in cooked.items()}
    shown = {path: as_argument(rev_display(path)) for path in files}

    def count_line(listed: int) -> str:
        cut = f" (first {listed} listed)" if listed < len(spans) else ""
        return f"readdef: {request}: {len(spans)} definitions, {total_lines(spans)} lines, source not printed{cut}"

    if apart := side_by_side(spans, shown):
        parent, folders, count, example = apart
        listed = spans[:SIBLING_PLACES]
        set_qualified(name, chains_of(name, {by_printed[span] for span in listed}, at), cooked)
        where = f"{count} of them in {folders} folders side by side in {quoted(parent + '/')}"
        how = f"readdef {quoted(request)} {quoted(example)}"
        form = f'"names": {json.dumps([request])}, "paths": {json.dumps([example])}'
        line = f"{count_line(len(listed))}; {where}; pass the folder you mean, for example with {how} (MCP: {form})"
        return line, listed
    first_ones = [by_printed[span] for span in spans[:PLACE_BATCH]]
    held = chains_of(name, set(first_ones), at)
    set_qualified(name, held, cooked)
    first = spans[0]
    if len(files) == 1:
        where = f"all in {quoted(shown[first[0]])}"
    else:
        folders = per_folder(list(shown[path] for path, _, _ in walked))
        counted = folder_counts(folders, SHORT_CHARS // 4, apart=True)
        where = f"by folder: {counted}" if counted else f"all in {quoted(next(iter(folders)) + '/')}"
    hints, forms = [], []
    paths = [as_argument(rev_display(path)) for path in given]
    # With very many paths the command would not be worth its length.
    if (
        classed
        and len(" ".join(paths)) <= SHORT_CHARS // 8
        and (one := class_request(name, first_ones[:SHORT_ABOVE], held, found=found[name], cooked=cooked, at=at))
    ):
        owner = SEPARATOR.split(one)[0]
        hints.append(f"those in {owner} with readdef " + " ".join(map(quoted, [one, *paths])))
        forms.append(f'"names": {json.dumps([one])}' + (f', "paths": {json.dumps(paths)}' if paths else ""))
    if len(files) > 1:
        of_file: dict[str, list[tuple[str, int, int]]] = {}
        for span in walked:
            of_file.setdefault(span[0], []).append(span)
        # A file whose definitions all fit is printed whole, without a cut at the size limit.
        file = shown[next((span[0] for span in spans if total_lines(of_file[span[0]]) <= LINES), first[0])]
        hints.append(f"those of one file with readdef {quoted(request)} {quoted(file)}")
        forms.append(f'"names": {json.dumps([request])}, "paths": {json.dumps([file])}')
    elif not hints:
        location = f"{shown[first[0]]}:{first[1]}-{first[2]}"
        hints.append(f"one definition with readdef {quoted(location)}")
        forms.append(f'"locations": {json.dumps([location])}')

    def line(listed: int) -> str:
        return f"{count_line(listed)}; {where}; read {', or '.join(hints)} (MCP: {'; or '.join(forms)})"

    room = SHORT_CHARS - len(line(len(spans) - 1)) - 1
    listed: list[tuple[str, int, int]] = []
    for place, (path, a, b) in enumerate(spans):
        if place and not place % PLACE_BATCH:
            batch = {by_printed[span] for span in spans[place : place + PLACE_BATCH]}
            set_qualified(name, chains_of(name, batch, at), cooked)
        said = f" ({CALL.qualified[path, a, b]})" if (path, a, b) in CALL.qualified else ""
        room -= len(f"== {shown[path]}:{a}-{b}{said}\n")
        if room < 0 and listed:
            break
        listed.append((path, a, b))
    return line(len(listed)), listed


def in_containers(
    requests: list[str], found: dict[str, set[tuple[str, int, int]]], at: dict[tuple[str, str], list[tuple[int, int]]]
) -> tuple[dict[str, set[tuple[str, int, int]]], dict[str, str], bool, set[str], dict[str, tuple[set, str]]] | None:
    """The definitions of each request; for each request with none, though its name is defined, what to say of that;
    whether the second search of C and C++ failed; the files that ast-grep crashed on; and for each request whose
    name has one definition, which is not in the containers asked for: that definition, and its name with the
    containers it is in. `found` and `at` are from definitions() and places().

    None when ast-grep fails.
    """
    wanted: dict[str, set[tuple[str, int, int]]] = {}
    elsewhere: dict[str, str] = {}
    only: dict[str, tuple[set, str]] = {}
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
        for path, first, last in sorted(spans, key=lambda span: (set_apart(span[0]), span)):
            if normalized(path) in unread:  # what it is in is not known
                continue
            if path not in files:
                try:
                    files[path] = blanked(path)
                except (OSError, MemoryError):
                    continue  # like a file outline() marked unread: this span is left out
            lines, code = files[path]
            chain, bare, short = chains(define(at, name, (path, first, last)), by_path[path], lines, code)
            if is_in(outer, chain) or is_in(outer, bare) or is_in(outer, short):
                wanted[request].add((path, first, last))
            else:
                joint = SEPARATOR.search(request)
                assert joint is not None
                others.append((joint[0].join([*bare, name]), f"{path}:{first}"))
        if not wanted[request]:
            listed = ", ".join(f"{said} {place}" for said, place in others[:5])
            more = f", +{len(others) - 5} more" if len(others) > 5 else ""
            elsewhere[request] = f"; found: {listed}{more}" if others else ""
            # One definition in all: a second one that could not be read, and so is not listed, counts too.
            if others and len(spans) == 1:
                only[request] = set(spans), others[0][0]
    return wanted, elsewhere, cut, unread, only


# Before a name on its line, when the name is that of a type whose header may give parents.
CLASS_WORD = re.compile(r"\b(?:class|struct|interface|record|object)\b[^(){}=;:]*\Z")
# How many generations of parents are searched for a method.
PARENT_HOPS = 5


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


def from_parents(
    requests: list[str],
    found: dict[str, set[tuple[str, int, int]]],
    at: dict[tuple[str, str], list[tuple[int, int]]],
    paths: list[str],
) -> dict[str, tuple[set[tuple[str, int, int]], str]] | None:
    """For each `Class.name` or `Outer.Class.name` of `requests` whose Class has no `name`: the definitions of `name`
    in the nearest parents of Class that have one, with the line to say under them. The classes are searched in
    `paths`; `found` and `at` are of the names asked for. None when ast-grep fails.
    """
    out: dict[str, tuple[set[tuple[str, int, int]], str]] = {}
    known: dict[str, list[str]] = {}  # class -> its parents, so that one class is searched once
    for request in requests:
        parts = SEPARATOR.split(request)
        if len(parts) < 2 or not found.get(parts[-1]):
            continue
        *_, child, name = parts
        level, seen = [".".join(parts[:-1])], {child}  # an Outer.Class is the Class that is in Outer
        for _ in range(PARENT_HOPS):
            if unread := [cls for cls in level if cls not in known]:
                result = find([SEPARATOR.split(cls)[-1] for cls in unread], paths)
                if result is None:
                    return None
                matches, _, _, cleaned, _, _ = result
                where = places(matches + cleaned)
                classes = in_containers(unread, definitions(matches, cleaned)[0], where)
                if classes is None:
                    return None
                for cls in unread:
                    known[cls] = []
                    for span in sorted(classes[0].get(cls, ())):
                        with contextlib.suppress(OSError, MemoryError):
                            known[cls] += parents_of(define(where, SEPARATOR.split(cls)[-1], span))
            parents: list[str] = []
            for cls in level:
                parents += [parent for parent in known[cls] if parent not in seen]
                seen.update(known[cls])
            if not parents:
                break
            asked = {parent: f"{parent}.{name}" for parent in parents}
            inside = in_containers(list(asked.values()), found, at)
            if inside is None:
                return None
            if hits := {parent: inside[0][one] for parent, one in asked.items() if inside[0][one]}:
                said = f"{child} has no {name} of its own; this is from its parent {', '.join(hits)}"
                out[request] = (set().union(*hits.values()), said)
                break
            level = parents
    return out


def bare(name: str) -> str:
    """`name` without case and `_`, as names are compared."""
    return name.replace("_", "").lower()


def words_of(name: str) -> set[str]:
    return {word.lower() for word in WORDS.findall(name)}


def near_pattern(name: str) -> str:
    """A ripgrep pattern, for whole words, for `name` and those that difflib may find close to it; in any case."""
    key = bare(name)
    # The forms below grow with the square of the length: for a longer name, only the name itself.
    if len(key) > NEAR_KEY:
        return re.escape(name)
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
    command = ["--no-config", "--only-matching", "--line-number", "--with-filename", "--no-heading", "--null"]
    command += ["--ignore-case", "--word-regexp", "--hidden", "-g", "!.git"]
    command += since_12("--no-unicode")  # names are ASCII, and ripgrep takes a third of the time
    command += [arg for name in names for arg in ("-e", near_pattern(name))]
    named = {normalized(path): path for path in paths if os.path.isfile(path)}
    seen: dict[str, set[tuple[str, int]]] = {}

    def run(cwd: str | None, last: list[str], there: Callable[..., str | None]) -> tuple[bool, list[str]]:
        try:
            r = subprocess.run(
                [program("rg"), *command, *last], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, check=False
            )
        except (OSError, MemoryError):
            return True, []
        spelling: dict[bytes, str | None] = {}
        # shortcut: what is behind HINT_BYTES of output is left out, in no fixed order; narrow the pattern if that
        # happens.
        for found in r.stdout[:HINT_BYTES].split(b"\n")[:-1]:
            raw, _, rest = found.partition(b"\0")
            line, _, word = rest.partition(b":")
            if not line.isdigit():  # a note about a binary file
                continue
            if raw not in spelling:
                path = there(slashed(os.fsdecode(raw)))
                file = None if path is None else normalized(path)
                spelling[raw] = None if file is None else named.get(file, file)
            if file := spelling[raw]:
                seen.setdefault(word.decode(errors="replace"), set()).add((file, int(line)))
        return False, []

    for batch in batches([path for path in paths if not os.path.isdir(path)], PATHS_ROOM):
        run(None, ["--", *batch], str)
    below_folders([path for path in paths if os.path.isdir(path)], run)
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
    command = ["--no-config", "--only-matching", "--no-line-number", "--with-filename", "--no-heading", "--null"]
    command += ["--ignore-case", "--word-regexp", *since_12("--no-unicode"), "--hidden", "-g", "!.git"]
    command += ["--type-add", f"code:*.{{{','.join(sorted(WALKED))}}}", "--type", "code"]
    command += ["-e", rf"[\w$]*(?:{'|'.join(parts)})[\w$]*"]
    named = {normalized(path): path for path in paths}
    seen: dict[str, set[str]] = {}
    size = 0
    cut = False

    def run(cwd: str | None, last: list[str], there: Callable[..., str | None]) -> tuple[bool, list[str]]:
        nonlocal size, cut
        if cut:
            return True, []
        try:
            with subprocess.Popen(
                [program("rg"), *command, *last],
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            ) as rg:
                try:
                    for found in rg.stdout or []:
                        size += len(found)
                        if size > HINT_BYTES or len(seen) > WORD_POOL:
                            rg.kill()
                            cut = True
                            break
                        raw, null, word = found.rstrip(b"\n").partition(b"\0")
                        if null and (path := there(slashed(os.fsdecode(raw)))) is not None:  # no note on a binary file
                            file = normalized(path)
                            seen.setdefault(word.decode(errors="replace"), set()).add(named.get(file, file))
                except BaseException:  # leaving would wait for its end
                    rg.kill()
                    raise
        except (OSError, MemoryError):
            cut = True
        return cut, []

    for batch in batches([path for path in paths if not os.path.isdir(path)], PATHS_ROOM):
        run(None, ["--", *batch], str)
    below_folders([path for path in paths if os.path.isdir(path)], run)
    return None if cut else seen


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


def unread_files(names: list[str], seen: dict[str, set[tuple[str, int]]], paths: list[str]) -> dict[str, str]:
    """What to say about each of `names` that is a word in files under folders of `paths` whose code is not read.

    `seen` is rg_words()'s.
    """
    said = {}
    for name in names:
        # A named file is reported as not searched already.
        files = {file for file, _ in seen.get(name, ())}
        files = sorted(file for file in files - set(paths) if holds_unread_code(file))
        if files:
            more = f" and {len(files) - 3} more" if len(files) > 3 else ""
            said[name] = f"in files of a type readdef does not read: {', '.join(map(not_stdin, files[:3]))}{more}"
    return said


def unparsed_lines(
    names: list[str],
    seen: dict[str, set[tuple[str, int]]],
    paths: list[str],
    *,
    checked: bool,
    refused: set[str],
) -> dict[str, list[str]]:
    """For each of `names`, as path:line:text, the first MATCHES lines that hold it as a word in code that is not
    parsed: files of a language that is not read, and those of `refused`, which ast-grep did not search. `seen` as
    in unread_files(). Without `checked`, whether git ignores a file in a folder is not known, so only
    files in `paths` count.
    """
    said = {}
    given = set(paths)

    @functools.cache
    def quotable(file: str) -> bool:
        """Whether lines of `file` may be printed."""
        unread = normalized(file) in refused and language_of(file)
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
            if file not in given and not checked:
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
                m = word.search(text)
                text = cut_around(text, *(m.span() if m else (0, 0)))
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
    known: Container[str] = (),
    counts: dict[str, int] | None = None,
) -> dict[str, str] | None:
    """What to say about each of `names`, which have no definition. `stderr` and `candidates` are find()'s, `seen` is
    rg_words()'s, `broke` the files that ast-grep crashed on, `titles` the headings that differ from a name in case.

    Puts the first suggestion for each name into `firsts`, a word or one of `titles`, and into `reads` the matches
    and cleaned matches that hold the definitions of the words. `counts` gets how many definitions and headings are
    suggested for each.

    Where the word occurs is left out for the names in `known`, whose definition the caller says.

    None when ast-grep fails.
    """
    named = dict.fromkeys(path for path in paths if os.path.isfile(path))  # in order, and quick to search
    # ast-grep walked the folders, and has a status line for every file that it read.
    status = re.findall(r"^sg: entity\|file\|(.*): language=", OS_ERROR.sub("", stderr), re.M)
    walked = {normalized(file) for file in status} if candidates is None else None

    @functools.cache
    def searched(file: str) -> bool:
        if file in named:
            return True
        known = os.path.splitext(file)[1][1:] in WALKED if walked is None else file in walked
        return known or bool(script_suffix(file))

    unread = unread_files(names, seen, paths)
    more = search_words(names, paths)
    held = {word: sorted((f not in named, f, n) for f, n in at if searched(f)) for word, at in seen.items()}
    held = {word: at for word, at in held.items() if at}
    said: dict[str, str] = {}
    places = {
        name: list(dict.fromkeys(quoted(f"{as_argument(file)}:{line}") for _, file, line in held.get(name, [])))[:3]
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
        return sorted({file for word in words for _, file, _ in held[word] if normalized(file) not in broke})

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
        if counts is not None:
            counts[name] = len(headed) + sum(len(found[word]) for word in words)
        if headed or words:
            firsts[name] = (headed or words)[0]
        defined = [f"{quoted(title)} {quoted(as_argument(path) + ':' + str(line))}" for title, path, line in headed]
        for word in words:
            path, first, _ = min(found[word])
            defined.append(f"{quoted(word)} {quoted(as_argument(path) + ':' + str(first))}")
        found_as = []
        if defined := defined[:3]:
            found_as.append(f"near: {', '.join(defined)}")
        if places[name] and name not in known:
            found_as.append(f"the word is at {', '.join(places[name])}")
        if found_as:
            said[name] = "; ".join(found_as)
    for name, note in unread.items():
        said[name] = f"{said[name]}; {note}" if name in said else note
    states = status_lines(OS_ERROR.sub("", stderr), paths)
    refused = {normalized(path) for path, why, _ in states if why not in ("", "emptyFile")} | broke
    checked = candidates is not None
    for name, lines in unparsed_lines(names, seen, paths, checked=checked, refused=refused).items():
        said[name] = "\n".join([said.get(name, ""), *lines])
    return said


def defined_elsewhere(
    names: list[str],
    paths: list[str],
    spans_of: dict[str, set[tuple[str, int, int]]] | None = None,
    reads: list[dict] | None = None,
) -> tuple[dict[str, str], str]:
    """Where the projects of `paths` (search_area()) define each of `names`, which are not defined under `paths`,
    outside them: at most three places. With it, why that search was skipped or stopped (within_bytes()), else "".
    `spans_of` gets every definition found, when the search left nothing out, and `reads` the matches that hold them.

    Names that are no valid name (a pattern's captured names can hold parentheses) are left out: in rules() they
    would make an invalid regex and fail the search.
    """
    names = [name for name in names if valid_name(name)]
    areas = sorted({slashed(os.path.relpath(area)) for path in paths if (area := search_area(path))})
    if not names or not areas:
        return {}, ""
    files, unlisted, unread = files_outside(names, areas, paths)
    files, left = within_bytes(files, lambda file: has_definitions(file) and may_define(file, names))
    why = "; ".join(filter(None, (unlisted or left, unread)))
    if not files:
        return {}, why
    # One run of ast-grep, without the second read of C and C++, which takes longer: a .h file is read as C here.
    rule_text = rules(names, languages=languages_of(files))
    command = ["ast-grep", "scan", "--inline-rules", rule_text, "--json=compact"]
    try:
        config = no_config()
        room = room_for(config, rule_text)
        matches = scan([*command, "--no-ignore", "hidden", "--config", config, "--"], files, room)[0]
    except (ScanError, ValueError):
        return {}, "; ".join(filter(None, ("the search failed", unread)))
    one_spelling(matches, [])
    found, variables, _ = definitions(matches, [])
    if spans_of is not None and not why:  # what was skipped may hold another
        spans_of.update(found)
        if reads is not None:
            reads.extend(matches)
    said = {}
    for name, spans in found.items():
        first = sorted(spans, key=lambda span: ((name, *span) in variables, span))[:3]
        said[name] = f"defined at {', '.join(f'{path}:{line}' for path, line, _ in first)} (outside the given paths)"
    return said, why


def plain_names(pattern: str) -> list[str]:
    """The plain names a pattern holds: its runs of name characters, with the character a backslash escapes read
    as a separator, and what is regex syntax rather than text — a `(?...)` group's flags, name or comment, a
    `[...]` class — left out, each name once, in order."""
    text = re.sub(r"\\.", " ", pattern)  # an escaped character separates, and is no name
    text = re.sub(r"\(\?P<[^>]*>|\(\?P=[^)]*\)|\(\?#[^)]*\)|\(\?<[=!]|\(\?[:=!]|\(\?[aiLmsux-]+", " ", text)
    text = re.sub(r"\[[^\]]*\]", " ", text)
    return list(dict.fromkeys(IDENT.findall(text)))


def say_unsearched(why: str, names: list[str], away: dict[str, str]) -> None:
    """The line for a search for definitions outside the given paths that left one of `names` without a place."""
    if why and any(name not in away for name in names):
        print(f"readdef: not searched outside the paths: {why}")


def not_found_hints(names: list[str], paths: list[str], only: dict[str, tuple] | None = None) -> dict[str, str]:
    """For each of `names` that has no definition under `paths`, what a not-found line of a name lookup says after
    the name: the defined names close to it in spelling or words and where the word occurs, and where its
    repository defines it. Nothing for a name that is defined or has nothing to say, and nothing when ast-grep
    fails. `only` gets, for each name with one candidate, what print_only() prints of it."""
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
    outside: dict[str, set[tuple[str, int, int]]] = {}
    counts: dict[str, int] = {}
    away, why = defined_elsewhere(missed, paths, outside)
    say_unsearched(why, missed, away)
    broke = not_read(lost)
    said = hints(
        missed, paths, stderr, candidates, seen,
        broke=broke, titles={}, firsts=firsts, reads=reads, known=away, counts=counts,
    )  # fmt: skip
    if said is None:
        return {}
    if only is not None and not broke:
        headers: dict[tuple[str, int, int], dict] = {}  # the labels each block is printed under
        for name in missed:
            before = set(CALL.chosen)
            blocks, notes, labels, doubt = only_candidates(
                {name: name}, counts, outside, firsts, reads, requests=missed
            )
            for span, label in labels.items():
                if span not in before:  # printed once, also for a candidate of several names
                    headers[span] = {span: (label, True)}
                    only[name] = blocks, notes, doubt, headers[span]
                elif span in headers:  # whose header names this one too
                    headers[span][span] = (*headers[span][span][0], *label), True
    out = {}
    for name in missed:
        hint, _, _ = said.get(name, "").partition("\n")
        if defined := away.get(name):
            hint = f"{hint}; {defined}" if hint else defined
        if hint:
            out[name] = hint
    return out


def print_only(found: tuple) -> None:
    """Print the one candidate not_found_hints() found for a name, under its not-found line."""
    blocks, notes, doubt, labels = found
    print_blocks(blocks, notes, doubt, labels=labels)


def first_suggestions(
    asked: dict[str, str], firsts: dict[str, str | tuple], reads: list[list[dict]], named: set[str], requests: list[str]
) -> tuple[dict[tuple[str, int, int], bool], dict, dict[tuple[str, int, int], tuple[str, ...]], set]:
    """For --near: the blocks of the first suggestion for each request in `asked`, whose value is its name, with the
    lines under them, the labels of each, one per request, and definitions()'s doubtful ends. `firsts` and `reads`
    are of hints().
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
        label = tuple(f"not found: {request}; showing {word}" for request in askers[word])
        labels.update(dict.fromkeys(spans, label))
    # A word that was asked for itself has its blocks, and what is said of them, already.
    words = [word for word in wanted if word not in requests]
    blocks = choose(words, wanted, variables, named, (found, places(matches + cleaned), None))
    notes = {with_comment(span): tail for span, tail in notes.items()}
    return blocks, notes, labels, {with_comment(span) for span in doubt}


def block_chars(span: tuple[str, int, int], label: str) -> int | None:
    """The characters of the block of `span` as printed, its header with `label` and its numbered lines, None when
    its file cannot be read.
    """
    path, a, b = span
    try:
        lines = read_lines(path)[a - 1 : b]
    except (OSError, MemoryError):
        return None
    header = len(f"== {as_argument(rev_display(path))}:{a}-{b} ({label})\n")
    return header + sum(len(f"{i}:{line.removesuffix(chr(13))}\n") for i, line in enumerate(lines, a))


def take_candidate(span: tuple[str, int, int], label: str) -> bool:
    """Whether the block of `span`, a candidate that was not asked for, is printed: it fits ONLY_EACH and what is left
    of ONLY_TOTAL. One that fits is added to CALL.chosen and counted once.
    """
    if span in CALL.chosen:
        return True
    size = block_chars(span, label)
    if size is None or size > ONLY_EACH or sum(CALL.chosen.values()) + size > ONLY_TOTAL:
        return False
    CALL.chosen[span] = size
    return True


def shared_label(labels: tuple[str, ...], room: int) -> str:
    """The first of `labels`, as many of the others as add at most `room` characters, and how many are left out when
    there is room to say so.
    """
    first, *others = labels
    # No label is under 20 characters.
    for count in range(min(len(others), max(room, 0) // 20), -1, -1):
        added = "".join(f"; {label}" for label in others[:count])
        if left := len(others) - count:
            added += f"; and {left} more"
        if len(added) <= room:
            return first + added
    return first


def header_label(span: tuple[str, int, int], labels: tuple[str, ...]) -> str:
    """The text on the header of the block of `span`, shown for the requests of `labels`, one each: within
    LABEL_CHARS and, for a candidate, within ONLY_EACH and ONLY_TOTAL. Their not-found lines name them all.
    """
    room = LABEL_CHARS
    if span in CALL.chosen:
        room = min(room, ONLY_EACH - CALL.chosen[span], ONLY_TOTAL - sum(CALL.chosen.values()))
    text = shared_label(labels, room)
    if span in CALL.chosen:
        CALL.chosen[span] += len(text) - len(labels[0])
    return text


def outside_definitions(
    asked: dict[str, str], outside: dict[str, set[tuple[str, int, int]]], reads: list[dict]
) -> tuple[dict[tuple[str, int, int], bool], dict[tuple[str, int, int], tuple[str, ...]], set[str]]:
    """For each request in `asked`, whose value is its name, that is defined outside the given paths (`outside` and
    `reads`, of defined_elsewhere()): the blocks of its definitions there and their labels, as only_candidates()
    gives them; and the requests that got theirs.

    Printed are definitions in the working folder alone, so of no file that a call without PATHs would not read, and
    of a Class.method those that Class holds. All of a request's or none: at most OUTSIDE_SHOWN, within OUTSIDE_TOTAL.
    """
    blocks: dict[tuple[str, int, int], bool] = {}
    labels: dict[tuple[str, int, int], tuple[str, ...]] = {}
    printed: set[str] = set()
    try:
        here = [os.path.realpath(".")]
    except OSError:  # a working folder that was deleted
        return blocks, labels, printed
    for request, name in asked.items():
        spans = {span for span in outside.get(name, ()) if under(span[0], here)}
        if spans and name != request:
            with contextlib.redirect_stdout(io.StringIO()):  # what cannot be read is left out, without a line
                inside = in_containers([request], {name: spans}, places(reads))
            spans = inside[0][request] if inside else set()
        shown = [with_comment(span) for span in outermost(spans)]
        label = f"not found: {request}; showing {request}, outside the given paths"
        if not shown or len(shown) > OUTSIDE_SHOWN:
            continue
        new = {span: block_chars(span, label) for span in shown if span not in CALL.chosen}
        sizes = [size for size in new.values() if size is not None]
        if len(sizes) < len(new) or sum(CALL.chosen.values()) + sum(sizes) > OUTSIDE_TOTAL:
            continue
        CALL.chosen.update(zip(new, sizes, strict=True))
        for span in shown:
            blocks[span] = True
            labels[span] = (*labels.get(span, ()), label)
        printed.add(request)
    return blocks, labels, printed


def only_candidates(
    asked: dict[str, str],
    counts: dict[str, int],
    outside: dict[str, set[tuple[str, int, int]]],
    firsts: dict[str, str | tuple],
    reads: list[list[dict]],
    *,
    requests: list[str],
) -> tuple[dict[tuple[str, int, int], bool], dict, dict[tuple[str, int, int], tuple[str, ...]], set]:
    """For each request in `asked`, whose value is its name, that has exactly one candidate, a suggestion of
    hints() (`counts`, `firsts`, `reads`) or a definition outside the given paths (`outside`): its block, as
    first_suggestions() gives them, when take_candidate() takes it.
    """
    blocks: dict[tuple[str, int, int], bool] = {}
    notes: dict = {}
    labels: dict[tuple[str, int, int], tuple[str, ...]] = {}
    doubt: set = set()
    for request, name in asked.items():
        away = outside.get(name, set())
        if counts.get(name, 0) + len(away) != 1:
            continue
        # A container asked for has to hold the candidate: of one outside the paths that is not known.
        if name != request and (away or not correction(request, str(firsts.get(name, "")), reads)):
            continue
        if away:
            path, first, last = next(iter(away))
            span = with_comment((path, first, last))
            more, more_notes, more_doubt = {span: True}, {}, set()
            said = {span: (f"not found: {request}; showing {name}, outside the given paths",)}
        else:
            more, more_notes, said, more_doubt = first_suggestions({request: name}, firsts, reads, set(), requests)
        if len(more) != 1:  # a heading with several sections
            continue
        span, source = next(iter(more.items()))
        if not source or not take_candidate(span, said[span][0]):
            continue
        blocks[span] = True
        notes.update(more_notes)
        labels[span] = labels.get(span, ()) + said[span]
        doubt |= more_doubt
    return blocks, notes, labels, doubt


def hidden_by_syntax(name: str, seen: dict[str, set[tuple[str, int]]]) -> str:
    """That a searched file that holds `name` as a word does not parse there, which may hide its definition: each file
    with an unparsed node that holds a line with the word, or is one line beside it, with the node's first line; at
    most three files. An error farther from every such line cannot have taken the definition. `seen` is
    rg_words()'s; CALL.syntax holds only the files error_spans() read for this name, so a file that was not searched
    says nothing."""
    lines_of: dict[str, set[int]] = {}
    for word, at in seen.items():
        if word.casefold() == name.casefold():
            for file, line in at:
                lines_of.setdefault(file, set()).add(line)
    hidden = []
    for file, lines in sorted(lines_of.items()):
        spans = CALL.syntax.get(os.path.realpath(file), ())
        near = next((a for line in sorted(lines) for a, b in spans if a - 1 <= line <= b + 1), None)
        if near is not None:
            hidden.append(f"{not_stdin(file)} near line {near}")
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
    definitions_of: dict[str, int] | None = None,
    not_found: set[str] | None = None,
) -> (
    tuple[
        dict[tuple[str, int, int], bool],
        dict[tuple[str, int, int], list[str]],
        list[str],
        bool,
        set,
        dict,
        list[str],
        list[str],
    ]
    | None
):
    """The blocks to print for the names and headings asked for, the lines to say under them, a line for each one
    missing, whether a search failed, definitions()'s doubtful ends, with `near` the label of each block of a
    suggestion, the asked names that are not found but name an existing file readdef does not parse, which is
    printed whole instead, and for each misspelled request the one with the suggestion in its place, and the
    requests with no definition found. None when ast-grep fails. `not_found` gets the requests and headings that a
    "not found" line is for. `given` are the PATHs of the call, none when it
    has none. `definitions_of` gets the number of definitions found for each request. `file_of` names, for each name
    that is also such a file, the file it is. `folder_of` names, for each name that is also an existing folder, the
    folder: the one named first with a name after it stays the path that is searched when its name is not found, and a
    bare one prints its files whole instead of the not-found line.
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
    # A name that is also a folder stays the folder when only Rust modules have it: `tests` and `mod tests`.
    # With other paths given and not that folder, the name is searched like any other.
    for name in [name for name in found if folder_of and name in folder_of and (folder_of[name] in paths or not given)]:
        with contextlib.suppress(OSError):
            at = places(matches + cleaned)
            if all(is_module(define(at, name, span), read_lines(span[0])) for span in found[name]):
                del found[name]
    typed = set(requests)
    requests = expanded(requests, found)  # a pattern becomes one request per name it matches
    unwalked = [
        path for path in candidates or [] if os.path.splitext(path)[1][1:] not in WALKED and not script_suffix(path)
    ]
    failed |= bool(report_unsearched(stderr, code, files, unwalked, lost))
    inside = in_containers(requests, found, places(matches + cleaned))
    if inside is None:
        return None
    wanted, elsewhere, cut, crashed_inside, only = inside
    inherited = from_parents(list(elsewhere), found, places(matches + cleaned), code)
    if inherited is None:
        return None
    # A named file that ast-grep crashed on counts also when only the second of the two reads of it did.
    failed |= cut or bool(crashed_inside & {normalized(path) for path in code if os.path.isfile(path)})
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
            others = sorted({file for at in hits for file, _ in at if file.lower().endswith(MARKDOWN)})
            others += markdown_files(folders, headings) if headings else []
    sections, other_case, unread = markdown_sections(queries, markdown, others, without + headings, set(requests))
    failed |= unread
    # Only what nothing matches as a whole is taken for the start of a heading.
    started = {
        heading: headings_by_start(heading, [*markdown, *others]) for heading in headings if heading not in sections
    }
    for request, (spans, _) in inherited.items():
        wanted[request] = spans
        del elsewhere[request]
    # A name asked for in a container it is not in, with one definition elsewhere: that one is printed too, and the
    # not-found line stays. Not for a name a pattern gave, which was not asked for, nor where the request is a
    # heading, or a file or folder that is printed instead: a folder is not when other PATHs are given.
    instead = {
        request: only[request]
        for request in elsewhere
        if CALL.names_alone
        and request in only
        and request in typed
        and request not in sections
        and request not in (file_of or {})
        and not (folder_of and request in folder_of and (folder_of[request] in paths or not given))
    }
    wanted |= {request: spans for request, (spans, _) in instead.items()}
    notes = notes_for(matches, wanted)
    for spans, said in inherited.values():
        for span in spans:
            notes.setdefault(span, []).append(said)
    for query, hits in sections.items():
        wanted[query] = wanted.get(query, set()) | hits.keys()
        notes.update(hits)
    wanted = {query: {with_comment(span) for span in spans} for query, spans in wanted.items()}
    if definitions_of is not None:
        definitions_of.update({query: len(outermost(spans)) for query, spans in wanted.items()})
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
    counts: dict[str, int] = {}
    outside: dict[str, set[tuple[str, int, int]]] = {}
    away_reads: list[dict] = []
    if nowhere:
        missed = list(dict.fromkeys(SEPARATOR.split(r)[-1] for r in nowhere))
        # With `broke`, the place can be in what was not searched under the paths.
        away, why = ({}, "") if broke else defined_elsewhere(missed, given, outside, away_reads)
        # A bare name is taken for the start of a heading only where that cannot stand for code: every PATH is a
        # Markdown file given by name, and no definition of the name is found in their project. A REF:path has no
        # project that is searched.
        if not (code or broke or why) and all(rev_display(path) == path for path in markdown):
            bare = [r for r in nowhere if r == SEPARATOR.split(r)[-1] and r not in away and not is_pattern(r)]
            started |= {r: headings_by_start(r, markdown) for r in bare}
            nowhere = [r for r in nowhere if not started.get(r)]
    if nowhere:
        missed = list(dict.fromkeys(SEPARATOR.split(r)[-1] for r in nowhere))
        titles = {SEPARATOR.split(r)[-1]: other_case[r] for r in nowhere if r in other_case}
        said = hints(
            missed, paths, stderr, candidates, seen,
            broke=broke, titles=titles, firsts=firsts, reads=reads, known=away, counts=counts,
        )  # fmt: skip
        if said is None:
            return None
        # A name not found may be hidden by a syntax error in a searched file that holds it as a word; their error
        # nodes are collected here alone, in one run over those files, not by the searches above.
        status = re.findall(r"^sg: entity\|file\|(.*): language=", OS_ERROR.sub("", stderr), re.M)
        walked = {normalized(file) for file in status} if candidates is None else None
        chosen = {normalized(file) for file in candidates or []} | {
            normalized(path) for path in paths if os.path.isfile(path)
        }
        holding = {
            file
            for name in missed
            if name not in away  # where it is defined is known
            for word, at in seen.items()
            if word.casefold() == name.casefold()
            for file, _ in at
            if has_definitions(file)
            and normalized(file) not in broke
            and (normalized(file) in chosen or (walked is not None and normalized(file) in walked))
        }
        if holding:
            error_spans(sorted(holding))
        lines_said: set[str] = set()  # names, whose lines are printed once
        for request in nowhere:
            name = SEPARATOR.split(request)[-1]
            hint, _, lines = said.get(name, "").partition("\n")  # lines of files that are not parsed
            lines = "" if name in lines_said else lines
            lines_said.add(name)
            if defined := away.get(name):
                if name != request:
                    defined = f"{name} {defined}"  # the container asked for may not be the one there
                # What the given paths have is what was asked about, so it stays.
                hint = f"{hint}; {defined}" if hint else defined
            if not defined and (hidden := hidden_by_syntax(name, seen)):
                hint = f"{hint}; {hidden}" if hint else hidden
            said_of = f"readdef: not found: {request}{note}" + (f"; {hint}" if hint else "")
            missing.append(f"{said_of}\n{lines}" if lines else said_of)
        if why and any(name not in away for name in missed):
            missing.append(f"readdef: not searched outside the paths: {why}")
    missing += [f"readdef: not found: {h}" for h in headings if h not in sections and not started.get(h)]
    missing += [several_headings(query, found_by) for query, found_by in started.items() if len(found_by) > 1]
    labels: dict[tuple[str, int, int], tuple[tuple[str, ...], bool]] = {}
    for query, found_by in started.items():
        if len(found_by) == 1:
            ((span, (below, _, heading)),) = found_by.items()
            wanted[query], notes[span] = {span}, below
            label = f"{query}: taken as the start of {heading}"
            labels[span] = (*labels.get(span, ((), False))[0], label), False
    asked_for = {span for request, spans in wanted.items() if request not in instead for span in spans}
    for request, (_, shown_as) in instead.items():
        label = f"not found: {request}; showing {shown_as}"
        # True: not asked for, main() keeps it for the end of the call.
        for span in wanted[request]:
            if span not in asked_for:
                CALL.instead.add(span)
            labels[span] = (*labels.get(span, ((), False))[0], label), span not in asked_for
    blocks = choose(queries, wanted, variables, named, (found, places(matches + cleaned), given))
    more, more_notes, said_for, more_doubt = {}, {}, {}, set()
    asked = {r: SEPARATOR.split(r)[-1] for r in nowhere}
    theirs, their_labels, shown = outside_definitions(asked, outside, away_reads)
    asked = {request: name for request, name in asked.items() if request not in shown}
    if near:
        more, more_notes, said_for, more_doubt = first_suggestions(asked, firsts, reads, named, requests)
    elif asked and not broke:  # with `broke`, there may be another candidate in what was not searched
        more, more_notes, said_for, more_doubt = only_candidates(
            asked, counts, outside, firsts, reads, requests=requests
        )
    more = theirs | more
    said_for = {span: their_labels.get(span, ()) + said_for.get(span, ()) for span in their_labels | said_for}
    if more or said_for:
        for span, label in said_for.items():
            said, guess = labels.get(span, ((), span not in blocks))
            labels[span] = said + label, guess
        for span, source in more.items():
            blocks[span] = blocks.get(span, False) or source
        for span, tail in more_notes.items():
            notes[span] = list(dict.fromkeys(notes.get(span, []) + tail))
        doubt |= more_doubt
    if not_found is not None:
        not_found.update(elsewhere.keys() - sections.keys(), nowhere)
        not_found.update(h for h in headings if h not in sections and not started.get(h))
        not_found.update(query for query, found_by in started.items() if len(found_by) > 1)
    return blocks, notes, missing, failed, doubt, labels, fallen, without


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
        with contextlib.redirect_stdout(io.StringIO()):  # the trial adds no line
            inside = in_containers([corrected], definitions(matches, cleaned)[0], places(matches + cleaned))
        if inside is None or not inside[0][corrected]:
            return ""
    return corrected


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


def language_of(path: str) -> str:
    """The language of the file `path`, "" for one without definitions."""
    suffix = os.path.splitext(path)[1][1:] or script_suffix(path)
    return next((language for language, suffixes in EXTENSIONS.items() if suffix in suffixes.split()), "")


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


# The kinds of a comment in the grammars that do not call it `comment`.
COMMENT_KINDS: dict[str, tuple[str, ...]] = {
    "rust": ("line_comment", "block_comment"),
    "java": ("line_comment", "block_comment"),
    "kotlin": ("line_comment", "multiline_comment"),
}
# A string with an f, t or b prefix runs code or holds bytes: no docstring, and nothing that --code leaves out.
NOT_PLAIN = "{kind: string, regex: '^[rR]?[fFtTbB]'}"
# A plain Python string that is the first statement of a module, class or function, and all of that statement: in
# `"doc", launch()` the statement runs code.
DOCSTRING = (
    f"{{kind: expression_statement, has: {{any: [{{kind: string, not: {NOT_PLAIN}}}, "
    f"{{kind: concatenated_string, not: {{has: {NOT_PLAIN}}}}}]}}, all: [{{not: {{has: {{not: {{any: ["
    "{kind: string}, {kind: concatenated_string}, {kind: comment}]}}}}], inside: {any: ["
    "{kind: module}, {kind: block, inside: {any: [{kind: function_definition}, {kind: class_definition}]}}]}, "
    "not: {follows: {not: {kind: comment}, stopBy: end}}}"
)


def comment_rules(languages: set[str]) -> str:
    """The rules for the comments of `languages`, and for the docstrings of Python."""
    docs = []
    for lang in sorted(languages):
        alts = [f"{{kind: {kind}}}" for kind in COMMENT_KINDS.get(lang, ("comment",))]
        alts += [DOCSTRING] if lang == "python" else []
        docs.append(f"{{id: {lang}-comment, language: {lang}, rule: {{any: [{', '.join(alts)}]}}}}")
    return "\n---\n".join(docs)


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


def indent(line: str) -> int:
    return len(line) - len(line.lstrip())


# The languages in which a comment indented further than the definition is in the body of the one above, as ast-grep
# counts it.
INDENT_COMMENT = {"python"}
# The plug-ins' languages without an alias: the scanner knows their line comment alone, so ast-grep says the comments.
PARSED_COMMENTS: set[str] = set()


def no_comment_above(path: str, first: int) -> bool:
    """Whether the lines alone show that comment_above() finds nothing, without reading the file for its comments."""
    language = language_of(path)
    if language not in ("python", "bash", "go", "java", "kotlin", "rust", "c", "cpp"):  # not those with `export`
        return False
    try:
        lines = CALL.lines_of(path)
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
    lines, held = CALL.comment_map(path)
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


def is_module(definition: Def, lines: list[str]) -> bool:
    """Whether `definition` is a Rust `mod`; `lines` are its file's. It is found by its name and outlined, and is a
    container otherwise: a line or a name in it belongs to what is inside, as in a namespace of another language.
    """
    if language_of(definition.path) != "rust" or definition.line > len(lines):
        return False
    return re.search(r"(?<![\w$])mod\s+$", lines[definition.line - 1][: definition.column]) is not None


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
        return None, [], (first, inner.last), f"readdef: {inner.name} runs {inner.first}-{inner.last}"
    end, members = long
    said = f"readdef: {inner.name} runs to line {inner.last}, too long to print around a line; its members:"
    return (first, end), [said, *members], (first, inner.last), ""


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


def class_outline(span: tuple[str, int, int], limit: int) -> tuple[str, int, int] | None:
    """For the block `span` of a class that has more than `limit` characters to print: the block of its header, with
    the list of its members noted in CALL.members, as FILE:LINE prints a long class. None for any other block.
    """
    path, a, b = span
    if b - a < CLASS_LINES or not has_definitions(path):
        return None
    if CALL.code_only:
        leave_out_comments([path])
    try:
        lines = read_lines(path)
    except (OSError, MemoryError):
        return None  # print_blocks() says so
    dropped = CALL.left_out.get(path, set())
    kept = (n for n in range(a, min(b, len(lines)) + 1) if n not in dropped)
    if sum(len(f"{n}:{lines[n - 1].removesuffix(chr(13))}\n") for n in kept) <= limit:
        return None
    with contextlib.redirect_stdout(io.StringIO()):  # the file has been searched: what is said of it is said
        outlined = outline([path])
    if outlined is None:
        return None
    defs = outlined[0].get(path, [])
    own = next((d for d in defs if d.last == b and d.first >= a), None)  # sorted: what holds another comes first
    if own is None or not (long := long_class(own, defs, lines)):
        return None
    end, members = long
    said = (
        f"readdef: {own.name} runs to line {b}, too long to print whole; read a member as the FILE:LINE before its"
        f" name, other lines as {as_argument(rev_display(path))}:A-B:"
    )
    CALL.members[os.path.realpath(path), a, end] = [said, *members]
    return path, a, end


def runs(functions: list[Def], a: int, last: int) -> list[str]:
    """A line for the innermost of `functions` that the lines `a` to `last` begin inside, past the line of its name,
    and one for the innermost that they end inside.
    """
    cut = ([d for d in functions if d.line < a <= d.last], [d for d in functions if d.first <= last < d.last])
    inner = [min(held, key=lambda d: (d.last - d.first, -d.first, -d.line, -d.column)) for held in cut if held]
    return [f"readdef: {d.name} runs {d.first}-{d.last}" for d in inner]


def range_blocks(
    asked: list[tuple[str, int, int]], extra: Iterable[tuple[str, int, int]] = ()
) -> tuple[dict[tuple[str, int, int], list[str]], list[str], bool, list[tuple[str, int, int]]] | None:
    """The blocks of the FILE:A-B in `asked`, B 0 for the last line and -1 for a range that runs to the end of the
    file or, with a negative A, starts -A lines before it, with what to say after each, ranges of one file that
    overlap as one; a line for each that starts past the end, whether a file could not be read, and `asked` with
    those ranges resolved to line numbers. `extra` are ranges not asked for, around a FILE:LINE in a file that is
    not parsed. None when ast-grep fails.
    """
    ranges: dict[str, list[tuple]] = {}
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
    # Of each: whether its lines are given by number, as those of an open range.
    for (path, a, b), (_, _, was) in zip(resolved, asked, strict=True):
        ranges.setdefault(os.path.realpath(path), []).append((path, a, b, b != 0 or was == -1))
    for path, a, b in extra:
        ranges.setdefault(os.path.realpath(path), []).append((path, a, b, True))
    found = functions_in(list(lines))
    if found is None:
        return None
    functions, _, cut, _, _ = found
    blocks: dict[tuple[str, int, int], list[str]] = {}
    missing: list[str] = []
    for of_file in ranges.values():
        path = of_file[0][0]
        if path not in lines:
            continue
        count = len(lines[path])
        # first, last, notes, the last line asked for by number, 0 without one, and the last line of a file or range
        # that was asked for otherwise, 0 without one
        merged: list[tuple[int, int, list[str], int, int]] = []
        for _, a, b, numbered in sorted(of_file, key=lambda asked: asked[1:]):
            if a > count:
                missing.append(f"readdef: {path} has {count} lines, no line {a}")
                continue
            notes = [f"readdef: {path} has {count} lines"] if b > count else []
            last = min(b or count, count)
            asked_last, other_last = (last, 0) if numbered else (0, last)
            unfinished = [d for d in functions.get(path, []) if a <= d.line and d.first <= last < d.last]
            if unfinished:
                d = max(unfinished, key=lambda d: d.last)
                if d.last - a < LINES:
                    last = d.last
            merged.append((a, last, notes, asked_last, other_last))
        merged.sort(key=lambda block: block[:2])
        at = 0
        while at < len(merged):
            a, last, notes, asked_last, other_last = merged[at]
            at += 1
            while at < len(merged) and merged[at][0] <= last:
                last, notes = max(last, merged[at][1]), notes + merged[at][2]
                asked_last, other_last = max(asked_last, merged[at][3]), max(other_last, merged[at][4])
                at += 1
            if asked_last:
                span = os.path.realpath(path), a, last
                CALL.numbered.add(span)
                if asked_last < last and other_last <= asked_last:
                    CALL.asked_end[span] = asked_last
            blocks[path, a, last] = list(dict.fromkeys(notes + runs(functions.get(path, []), a, last)))
    return blocks, missing, failed or cut, resolved


# A FILE:LINE: `line` of the file said as `shown`, the `first` and `last` line that may be printed around it, what
# is said then; the file's `lines` as print_blocks() reads them, and `left_out`, its comments with --code.
Wanted = namedtuple("Wanted", "shown line first last told lines left_out")


def want_lines(wanted: list[tuple[str, int, int, int, str]]) -> None:
    """Keep the lines asked for in CALL.wanted, so that capped() can print those that no block prints."""
    if CALL.code_only:
        leave_out_comments(path for path, *_ in wanted)
    files: dict[str, list[str] | None] = {}  # None for a binary file
    for path, line, first, last, told in wanted:
        if path not in files:
            try:
                with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
                    text = f.read()
            except (OSError, MemoryError):
                continue  # said where the file was read for its blocks
            files[path] = None if "\0" in text else text.split("\n")
        out = CALL.left_out.get(path, set())
        if line in out:  # a comment with --code: the nearest line of code, which its block or window holds
            near = (*range(line + 1, last + 1), *range(line - 1, first - 1, -1))
            line = next((n for n in near if n not in out), 0)
        if line and files[path] is not None:
            CALL.wanted.append(Wanted(rev_display(path), line, first, last, told, files[path], out))


def locate(
    locations: list[tuple[str, int, int | None]],
) -> tuple[dict[tuple[str, int, int], list[str]], list[str], bool, set, set] | None:
    """The blocks of the lines and ranges asked for with what to say after each, a line for each without one, whether
    a file could not be searched, definitions()'s doubtful ends, and the blocks that are ranges. None when ast-grep
    fails.
    """
    blocks: dict[tuple[str, int, int], list[str]] = {}
    missing: list[str] = []
    failed = False
    doubt: set[tuple[str, int, int]] = set()
    # path -> definitions, lines, None when it cannot be read, not searched
    files: dict[str, tuple[list[Def], list[str] | None, bool]] = {}
    unparsed: list[tuple[str, int, int, int]] = []  # path, line, and the lines printed around it
    binary: dict[str, bool] = {}  # path -> whether it has a NUL byte
    outside: list[tuple[str, int, str]] = []  # path, line, what around() said: tried for a statement below
    # path, line, the first and last line that may be printed around it, what to say then
    wanted: list[tuple[str, int, int, int, str]] = []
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
                wanted.append((path, line, *section[0][1:], ""))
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
                wanted.append((path, line, *unparsed[-1][2:], ""))
            continue
        found = around(line, defs, lines)
        if isinstance(found, str):
            outside.append((path, line, found))
            continue
        block, members, span, told = found
        if block is None:
            if path not in binary:
                binary[path] = any("\0" in text for text in lines)
            if binary[path]:
                block = span  # no lines are printed around a line of a binary file
        # A line of the header of a long class is what its block with the list of members answers.
        if not (members and block and line <= block[1]):
            wanted.append((path, line, *span, told))
        if block:
            blocks[(path, *block)] = []
            CALL.numbered.add((os.path.realpath(path), *block))
            if members:
                CALL.members[os.path.realpath(path), *block] = members
    # A line outside any definition prints the top-level statement around it, where the parser gives one
    # (TOP_LEVEL); a language not in TOP_LEVEL keeps the line around() gave.
    if outside:
        by_file = sorted({path for path, _, _ in outside if language_of(path) in TOP_LEVEL})
        stmts = statements_in(by_file) if by_file else {}
        for path, line, said in outside:
            span = statement_at(stmts.get(path, []), line) if stmts else None
            if span is None:
                missing.append(f"readdef: {path}:{line} {said}")
            elif span[1] - span[0] >= LINES:
                told = f"readdef: the statement at line {line} runs {span[0]}-{span[1]}"
                wanted.append((path, line, *span, told))
            else:
                blocks[(path, span[0], span[1])] = []
                CALL.numbered.add((os.path.realpath(path), span[0], span[1]))
                wanted.append((path, line, *span, ""))
    want_lines(wanted)
    asked = [(path, line, last) for path, line, last in locations if last is not None]
    extra = [(path, a, b) for path, _, a, b in unparsed]
    ranged = range_blocks(asked, extra)
    if ranged is None:
        return None
    noted: set[tuple[str, int, int]] = set()
    cut = dict.fromkeys(ranged[0])  # the blocks that no FILE:A-B asked for: their long lines are cut
    cut_in: dict[str, list[tuple[str, int, int]]] = {}  # real path -> its blocks, so that each is resolved once
    for span in cut:
        cut_in.setdefault(os.path.realpath(span[0]), []).append(span)
    for path, a, b in ranged[3]:  # asked, with the ranges that run to or from the end resolved
        for span in cut_in.get(os.path.realpath(path), []):
            if span[1] <= (b or span[2]) and a <= span[2]:
                cut.pop(span, None)
    for path, line, _, _ in unparsed:
        for span, said in ranged[0].items():  # none for a binary file
            inside = os.path.realpath(span[0]) == os.path.realpath(path) and span[1] <= line <= span[2]
            if inside and span not in noted:
                said.append(f"readdef: {path}:{line} is not parsed: these are the lines around it")
                noted.add(span)
    CALL.cut_blocks.update(span for span in cut if span in noted)
    CALL.asked_ranges = {(normalized(rev_display(path)), a, b) for path, a, b in ranged[0].keys() - cut.keys()}
    trim_line_blocks(blocks, ranged[0])
    for span, said in ranged[0].items():  # both what the line and what the range say
        blocks[span] = list(dict.fromkeys(blocks.get(span, []) + said))
    return blocks, missing + ranged[1], failed or ranged[2], doubt, set(ranged[0])


def trim_line_blocks(blocks: dict[tuple[str, int, int], list[str]], ranged: Iterable[tuple[str, int, int]]) -> None:
    """Take from each of `blocks`, those of FILE:LINE, the lines that a block of `ranged` has too at its start or end;
    one with none left goes. A list of members stays as it is, and so does a block with a range in its middle.
    What is left is noted in CALL.trimmed with the lines of the whole block.
    """
    for path, first, last in ranged:
        real = os.path.realpath(path)
        for key in [k for k in blocks if os.path.realpath(k[0]) == real and k != (path, first, last)]:
            _, a, b = key
            if (real, a, b) in CALL.members or b < first or a > last or (a < first and b > last):
                continue
            said = blocks.pop(key)
            whole = CALL.trimmed.pop((real, a, b), (a, b))
            a, b = (last + 1, b) if a >= first else (a, first - 1)
            if a <= b:
                blocks[key[0], a, b] = said
                CALL.trimmed[real, a, b] = whole


# A source in the output: where it starts in it, where its lines start and where it ends, its file and its first and
# last line, where the list of members after its lines ends, 0 without one, and what is said of it above and below
# the lines, as it is said without them.
# `guess`: --near printed it, and it was not asked for.
# `dropped`: how many of its lines --code leaves out.
# `listing`: its lines are those of signature_lines(), not the file's. `rank`: what the size limit keeps first, the
# smaller the sooner, see print_blocks(). `upto`: the last line a range asked for, of a source that goes on to the end
# of a definition, 0 else; `core` and `after` are where the lines past it start and end in the output.
Source = namedtuple(
    "Source",
    "start body end path first last members above below excerpt binary guess dropped listing rank core after upto",
    defaults=(False, 0, False, (1,), 0, 0, 0),
)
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
    """Note in CALL.replaced that line `number` of `path`, printed next as `text`, has bytes that are not UTF-8."""
    if shown(text) != text:
        CALL.replaced[sys.stdout.tell()] = path, number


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
    """For each file in CALL.replaced, a line that says in which of its lines characters are replaced."""
    files: dict[str, list[int]] = {}
    for path, number in CALL.replaced.values():
        files.setdefault(path, []).append(number)
    return "".join(note_of(path, line_spans(numbers)) for path, numbers in files.items())


def note_growth(noted: dict[str, tuple[list, int]], starts: Iterable[int]) -> tuple[int, dict[str, set[int]]]:
    """How many characters the note of replaced characters grows when the lines that start at `starts` of the output
    are printed too, and the numbers of those of them with replaced characters by file, for note_added(). `noted`
    has, by file, the runs of the lines that are printed and how many lines these are.
    """
    added: dict[str, set[int]] = {}
    for path, number in (CALL.replaced[at] for at in starts if at in CALL.replaced):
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
    """Take from CALL.replaced the lines from `start` up to `end` of the output, which are not printed."""
    for at in [at for at in CALL.replaced if start <= at < end]:
        del CALL.replaced[at]


def print_hit(path: str, number: int, text: str, before: str = "", name: str = "") -> None:
    """One hit line: `before`, the number and the text; with `name`, the enclosing function's name after the
    number, as --call-lines prints a call that is in one."""
    CALL.hits[sys.stdout.tell()] = path, number, number, 1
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


# The suffixes of a file of documentation.
DOCS = (*MARKDOWN, ".rst", ".txt", ".adoc")


def code_rank(path: str) -> int:
    """0 for a source file, 1 for documentation, 2 for one that is set_apart(): the order in which -e prints its
    hits, so that the room under the size limit goes to code.
    """
    return 2 if set_apart(path) else 1 if rev_display(path).lower().endswith(DOCS) else 0


def around_blocks(
    hits: list[tuple[str, int, str]], code_first: bool
) -> tuple[list[tuple[str, int, str]], list[tuple[str, int, str]]]:
    """The hit lines of `hits` to print before the blocks and after them: with `code_first`, those of documentation
    and tests come after the source.
    """
    later = [hit for hit in hits if code_first and code_rank(hit[0])]
    return [hit for hit in hits if not (code_first and code_rank(hit[0]))], later


def signature_lines(spans: list[tuple[str, int, int]]) -> dict[tuple[str, int, int], list[str]]:
    """For each of the blocks `spans` that is a definition with a header, from its comment on: the lines that stand
    for its source, as --outline lists the definition and those inside it. A block without one, as a constant or a
    Markdown section, is not in the result.
    """
    spans = [span for span in spans if has_definitions(span[0])]
    if not spans:
        return {}
    with contextlib.redirect_stdout(io.StringIO()):  # the files have been searched: what is said of them is said
        outlined = outline(list(dict.fromkeys(path for path, _, _ in spans)))
    if outlined is None:
        return {}
    out = {}
    for path, a, b in spans:
        inside = [d for d in outlined[0].get(path, []) if a <= d.first and d.last <= b]
        own = next((d for d in inside if d.last == b), None)  # sorted: what holds another comes first
        if own is None:
            continue
        try:
            code = blanked(path)[1]
        except (OSError, MemoryError):
            continue  # print_blocks() says so
        # Code before the definition makes the block more than it: a constant that ends in a function, say.
        if not any(line.strip() and not EXPORT.match(line) for line in code[a - 1 : own.first - 1]):
            out[path, a, b] = outline_lines(path, inside)[1:]
    return out


def print_blocks(
    blocks: dict[tuple[str, int, int], bool],
    tails: dict[tuple[str, int, int], list[str]],
    doubt: set,
    ranges: set | frozenset = frozenset(),
    given: tuple[str, ...] = (),
    *,
    excerpts: dict[tuple[str, int, int], list[tuple[int, int]]] | None = None,
    labels: dict[tuple[str, int, int], tuple[tuple[str, ...], bool]] | None = None,
    code_first: bool = False,
    signatures: set | frozenset = frozenset(),
) -> bool:
    """Print the blocks, those of `blocks` that are True with their source; True when a file could not be read.

    A block in `ranges` gets no warning about its braces.
    A block in `doubt` gets the warning about its braces already when one of the two counts does not match.
    A block in `excerpts` is printed in part: only those runs of its lines, with `...` where lines are left out.
    A block in `signatures` that signature_lines() has is printed as those lines, under `== FILE`.
    With `given`, the real paths of all blocks, their files come in that order instead of by name. Without it,
    those of files that are set_apart() come last, and with `code_first` they come by code_rank() first.
    A block in `labels` has those texts on its header, as header_label() joins them; when True goes with them, the
    block was not asked for and comes after the others, so that a small cap leaves it out first.
    """
    failed = False
    braces: dict[str, tuple[list[str], set[int]]] = {}  # C and C++ file -> its code, the lines left out

    labels = labels or {}

    def place(block: tuple) -> tuple:
        return (
            labels.get(block[0], ("", False))[1],
            code_rank(block[0][0]) if code_first else 0,
            not given and set_apart(block[0][0]),
            given.index(os.path.realpath(block[0][0])) if given else 0,
            block[0],
        )

    if CALL.code_only:
        leave_out_comments(path for (path, _, _), source in blocks.items() if source)
    listings = signature_lines([span for span, source in blocks.items() if source and span in signatures])
    for (path, a, b), source in sorted(blocks.items(), key=place):
        label = f" ({header_label((path, a, b), labels[path, a, b][0])})" if (path, a, b) in labels else ""
        if not source:
            CALL.hits[sys.stdout.tell()] = rev_display(path), a, b, 0
            said = f" ({CALL.qualified[path, a, b]})" if (path, a, b) in CALL.qualified else ""
            print(f"== {as_argument(rev_display(path))}:{a}-{b}{said}{label}")
            continue
        try:
            # Split on "\n" only, as ast-grep counts lines: splitlines() also splits on a form feed.
            # surrogateescape keeps a byte that is not UTF-8 apart from a U+FFFD of the file.
            with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
                text = f.read()
        except (OSError, MemoryError) as e:
            print(f"readdef: cannot read {rev_display(path)}: {cannot_read(e)}")
            failed = True
            continue
        if printed_already((path, a, b), guess=labels.get((path, a, b), ("", False))[1]):
            continue
        start = sys.stdout.tell()
        runs_shown = (excerpts or {}).get((path, a, b))
        shown_path = rev_display(path)
        whole = f" excerpt, whole: {next_call([(shown_path, f'{a}-{b}')])}" if runs_shown else ""
        listing = listings.get((path, a, b))
        lines_of = "" if listing else f":{a}-{b}"  # each line of a listing has its own
        print(f"== {as_argument(shown_path)}{lines_of}{whole}{label}")
        above = []
        if not (CALL.code_only or listing) and (note := CALL.not_printed.get((path, a))):
            print(note)
            above.append(note)
        listed = CALL.members.get((os.path.realpath(path), a, b), [])
        tail = tails.get((path, a, b), [])
        suffix = os.path.splitext(path)[1][1:]
        real = os.path.realpath(path), a, b
        # Of a block that a range took lines from, the whole one is checked: a part of it need not be balanced.
        low, high = CALL.trimmed.get(real, (a, b))
        # A header that stands for a long class is cut on purpose.
        if not (listed or tail) and (path, a, b) not in ranges and suffix in C_SUFFIXES:
            if path not in braces:
                literal = literal_of(path)
                code = masked(text, literal)[1]
                braces[path] = code, set(left_out(code, continued(text, literal)))
            if unbalanced(*braces[path], low, high, any if (path, low, high) in doubt else all):
                why = "do not match: it may be cut short or run too long"
                print(f"readdef: the braces of this block {why}")
                above.append(f"readdef: the braces of {shown_path}:{a}-{b} {why}")
        # A block that holds a node the grammar could not parse may be cut wrong. Not in C and C++: valid code there
        # has such nodes often, from macros and the like. A zero-width token of a missing bracket sits where the
        # grammar put it, which may be far from the mistake, so the line is named as near.
        if (path, a, b) not in ranges and suffix not in C_SUFFIXES:
            spans = CALL.syntax.get(os.path.realpath(path), [])
            if near := next((first for first, last in spans if first <= high and low <= last), None):
                why = f"does not parse near line {near}: it may be cut wrong"
                print(f"readdef: the code of this block {why}")
                above.append(f"readdef: the code of {shown_path}:{a}-{b} {why}")
        body = sys.stdout.tell()
        lines = text.split("\n")
        shown_to = a - 1
        out_of_code, dropped = CALL.left_out.get(path, set()), 0
        for row in listing or []:
            print(row)
        upto = 0 if listing else CALL.asked_end.get(real, 0)
        core = 0
        for first, last in [] if listing else runs_shown or [(a, b)]:
            if a <= shown_to < first - 1:  # not before the first one, which has its number
                print("...")
            for i, t in enumerate(lines[first - 1 : last], first):
                if upto and not core and i > upto:
                    core = sys.stdout.tell()
                if i in out_of_code:
                    dropped += 1
                    continue
                t = t.removesuffix(chr(13))
                if len(t) > CUT and (path, a, b) in CALL.cut_blocks:
                    t = f"{t[:CUT]} [cut]"
                seen_line(shown_path, i, t)
                print(f"{i}:{t}")
            shown_to = last
        if runs_shown and shown_to < b:
            print("...")
        after = sys.stdout.tell()
        # Not asked for: a guess, and what a range left of the definition around a line, which gets the lines around it
        # when this is left out.
        guess = labels.get((path, a, b), ("", False))[1] or (real in CALL.trimmed and real not in CALL.asked_by)
        if guess:
            rank = (2,)
        elif real in CALL.numbered:
            rank = (0,)
        elif request := CALL.asked_by.get(real):
            rank = 1, CALL.places.get(request, len(CALL.places))
        else:
            rank = (1, len(CALL.places) + 1)
        for t in listed:
            print(t)
        members = sys.stdout.tell() if listed else 0  # FILE:LINE prints that list again
        for t in tail:
            print(t)
        if (path, a, b) in CALL.chosen and labels.get((path, a, b), ("", False))[1]:
            CALL.unasked.append((start, sys.stdout.tell()))
        below = alone(shown_path, f"{shown_path}:{a}-{b}", tail)
        CALL.sources.append(
            Source(
                start,
                body,
                sys.stdout.tell(),
                shown_path,
                a,
                b,
                members,
                above,
                below,
                bool(runs_shown or listing),
                "\0" in text,
                guess,
                dropped,
                bool(listing),
                rank,
                core,
                after,
                upto if core else 0,
            )
        )
    return failed


def printed_whole(span: tuple[str, int, int]) -> bool:
    """Whether a block that is printed whole holds all the lines of `span`."""
    path, a, b = span
    real = os.path.realpath(rev_display(path))
    return any(
        not s.excerpt and s.first <= a and b <= s.last and os.path.realpath(s.path) == real for s in CALL.sources
    )


def printed_already(span: tuple[str, int, int], *, guess: bool) -> bool:
    """Whether the block of `span`, a candidate or a block asked for that was also one, is printed already: a
    candidate (`guess`) when a source holds all its lines, a block asked for when it was printed as the candidate,
    which then counts as asked for.
    """
    if span not in CALL.chosen:
        return False
    path, a, b = span
    real = os.path.realpath(rev_display(path))
    for i, source in enumerate(CALL.sources):
        if source.excerpt or os.path.realpath(source.path) != real:
            continue
        if guess and source.first <= a and b <= source.last:
            return True
        if not guess and source.guess and (source.first, source.last) == (a, b):
            CALL.sources[i] = source._replace(guess=False)
            if (source.start, source.end) in CALL.unasked:
                CALL.unasked.remove((source.start, source.end))
            return True
    return False


def shown(text: str) -> str:
    """`text` as it can be printed: a file name, an argument or a source line may not be UTF-8."""
    return text.encode(errors="surrogateescape").decode(errors="replace")


def not_stdin(path: str) -> str:
    """`path` as it is given to other programs and printed: they read `-` as their input, and readdef reads an argument
    that starts with `#` as a heading.
    """
    path = slashed(path)
    return f"./{path}" if path == "-" or path.startswith("#") else path


def as_argument(path: str) -> str:
    """`path` as a command argument of readdef's own: a leading `-` reads as an option and a leading `#` as a
    heading, so both get a `./` prefix. ripgrep drops a leading `./` from the paths it prints, so a spelling it
    gave can need one."""
    return f"./{path}" if path[:1] in ("-", "#") else path


def walkable(folder: str) -> bool:
    """Whether the real path `folder` may be searched as a whole for what was not asked for: it is no root folder
    and holds no home folder, whether the password entry or $HOME names it.
    """
    homes = {os.path.realpath(os.path.expanduser("~"))}
    if home := os.environ.get("HOME"):  # which expanduser() does not read on Windows
        homes.add(os.path.realpath(home))
    try:
        import pwd  # noqa: PLC0415 - POSIX only, and only here

        homes.add(os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir))
    except (ImportError, KeyError, OSError):
        pass
    return os.path.dirname(folder) != folder and not any(
        folder == home or home.startswith(folder + os.sep) for home in homes
    )


def under(path: str, bases: list[str]) -> bool:
    """Whether `path` is one of the real paths `bases` or lies in one."""
    real = os.path.realpath(path)
    return any(real == base or real.startswith(os.path.join(base, "")) for base in bases)


def search_area(path: str) -> str | None:
    """The folder that stands for the project of `path`: the git repository that holds it, else the working folder
    when the path is in it, each only when it is walkable(). None when neither is.
    """
    area = repository(path)
    if area and walkable(area):
        return area
    try:
        here = os.path.realpath(os.getcwd())
    except OSError:  # a working folder that was deleted
        return None
    return here if under(path, [here]) and walkable(here) else None


def files_outside(names: list[str], areas: list[str], paths: list[str]) -> tuple[list[str], str, str]:
    """The files under `areas`, and not under `paths`, that hold one of `names` as a word; why they could not be
    listed, else ""; and how many files there could not be read, else "". None when `paths` are folders that
    search_nearby() gave: an area can lie above the current folder.
    """
    bases = [os.path.realpath(path) for path in paths]
    if CALL.nearby or all(under(area, bases) for area in areas):
        return [], "", ""
    until = time.monotonic() + OUTSIDE_SECONDS
    refused: set[str] = set()
    found = with_names(names, areas, until, refused)
    if found is None:
        return [], "the search took too long" if time.monotonic() >= until else "the search failed", ""
    count = sum(not under(file, bases) for file in refused)
    unread = f"{count} file{'s' if count != 1 else ''} could not be read" if count else ""
    return [file for file in found if not under(file, bases)], "", unread


def holding_folders(files: list[str]) -> str:
    """The folders of `files`, with how many of them each holds, as many as fit one line."""
    counts = per_folder([as_argument(file) for file in files])
    return folder_counts(counts, 100, apart=True) or quoted(next(iter(counts)))


def within_bytes(files: list[str], counts: Callable[[str], bool]) -> tuple[list[str], str]:
    """Those of the `files` of a search outside the given paths to parse, and why that is not all that `counts`,
    else "": a file above ELSEWHERE_BYTES is left out, and every file when the others are above it together.
    """
    read: list[str] = []
    total, why = 0, ""
    for file in files:
        try:
            size = os.path.getsize(file)
        except OSError:
            return [], "the search failed"
        if not counts(file):
            continue
        if size > ELSEWHERE_BYTES:
            why = "a file holding it is too large"
            continue
        total += size
        if total > ELSEWHERE_BYTES:
            folders = holding_folders([file for file in files if counts(file)])
            return [], f"too many files hold it; give one of these folders as a path: {folders}"
        read.append(file)
    return read, why


def same_names(bases: list[str]) -> dict[str, tuple[str, ...]]:
    """For each base name, the files with exactly that name under search_area() of the working folder — the git
    repository it is in, or the folder itself — as a folder search there lists them (hidden ones too, gitignored ones
    not, no link followed out of the area), relative to the working folder, sorted. Never a walk of a root folder
    or of one that holds the home folder, whether the password entry or $HOME names it. One walk of the area for
    all the base names, memoized per area and base name; the names are filtered in Python, because a positive
    --glob would override the ignore rules. A working folder that was deleted, or a walk that fails, gives no
    suggestions; what rg listed before it failed still suggests."""
    try:
        here = os.getcwd()
    except OSError:  # a working folder that was deleted
        return {base: () for base in bases}
    area = search_area(here)
    if area is None:
        return {base: () for base in bases}
    todo = [base for base in dict.fromkeys(bases) if base and (area, base) not in CALL.same_name]
    if todo:
        found: dict[str, list[str]] = {base: [] for base in todo}
        # What rg listed before it failed still suggests: an unreadable folder or one name that is not UTF-8 must
        # not switch off all the suggestions.
        for full in file_list([area]) or []:
            base = os.path.basename(full)
            if base in found:
                found[base].append(slashed(os.path.relpath(full, here)))
        for base in todo:
            CALL.same_name[(area, base)] = tuple(sorted(found[base]))
    return {base: CALL.same_name.get((area, base), ()) for base in bases}


def said_path(path: str) -> str:
    """`path` as it can be printed inside a message: a name with control characters or bytes that are not UTF-8
    escaped as `$'...'`, so that it cannot put lines of its own into the output; a plain name stays as it is."""
    if shown(path) == path and not any(ord(c) < 32 or ord(c) == 127 for c in path):
        return path
    return quoted(path)


def by_end(files: Iterable[str]) -> dict[str, list[str]]:
    """Each run of whole last components of each of `files` -> the files that end with it, in their order."""
    ends: dict[str, list[str]] = {}
    for file in files:
        parts = file.split("/")
        for i in range(len(parts)):
            ends.setdefault("/".join(parts[i:]), []).append(file)
    return ends


def file_part(arg: str) -> str:
    """The file of an argument FILE, FILE:A-B or FILE:NAME[,NAME...]."""
    if m := LOCATION.fullmatch(arg):
        return m[1]
    return scoped[0] if (scoped := scoped_in(arg)) else arg


def is_gone(path: str) -> bool:
    """Whether there is nothing at `path`, not even a broken link. False when that cannot be told, as below a folder
    that may not be entered.
    """
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return True
    except (OSError, ValueError):
        return False
    return False


def hidden(path: str) -> bool:
    """Whether a component of the normalized() `path` starts with a dot."""
    return any(part.startswith(".") for part in path.split("/"))


def may_be_short(file: str) -> bool:
    """Whether the file `file`, as typed, may stand for a longer path: it is spelled as a path with a folder, none of
    it hidden, is no glob or REF:path, nothing a shell would expand, and has no `..` and no final `/` or `/.`.
    """
    if file.startswith(("~", "$")) or has_glob(file) or split_rev_path(file):
        return False
    parts = slashed(file).split("/")
    end = normalized(file)
    return parts[-1] not in ("", ".") and ".." not in parts and "/" in end


def files_by_name() -> dict[str, list[str]]:
    """Base name -> the files that a search of the current folder reads. Empty when not all of them can be listed, as
    the one file that ends with a path is not known then, and when the current folder is a root or holds a home folder.
    """
    try:
        here = os.path.realpath(os.getcwd())
    except OSError:  # a working folder that was deleted
        return {}
    errors: list[str] = []
    files = file_list(["."], errors) if walkable(here) else None
    if files is None or any("(os error " in line or line.startswith("rg ended") for line in errors):
        return {}
    named: dict[str, list[str]] = {}
    for file in files:
        named.setdefault(os.path.basename(file), []).append(file)
    return named


def above_paths(file: str, bases: list[str]) -> list[str]:
    """The files `file` in a folder of the real paths `bases` (for a file: in its folder) or in a folder above it, up
    to the root of the git repository that holds it; in no repository, or one that is a root folder or holds a home
    folder, in that folder alone. Only files that a search of the repository or folder reads: no ignored ones, and no
    link on the way; outside the folders of `bases`, none that is hidden below that root. When none of those is `file`
    in a folder of `bases` itself, the files further down in them that end with `file` count too. Each is spelled from
    the current folder when it is below it.
    """
    end = normalized(file)
    found: dict[str, None] = {}
    listed: dict[str, set[str]] = {}
    for base in bases:
        folder = base if os.path.isdir(base) else os.path.dirname(base)
        top = repository(folder)
        if top is None or not walkable(top):
            top = folder
            if not walkable(top):
                continue
        while True:
            path = os.path.join(folder, end)
            if os.path.isfile(path) and slashed(os.path.realpath(path)) == slashed(path):
                if top not in listed:
                    listed[top] = set(file_list([top]) or [])
                if slashed(path) in listed[top] and (folder == base or not hidden(slashed(os.path.relpath(path, top)))):
                    found[path] = None
            if folder == top:
                break
            folder = os.path.dirname(folder)
    if found and not any(os.path.join(base, end) in found for base in bases):
        for base in filter(os.path.isdir, bases):
            for path in (file_list([base]) or []) if walkable(base) else []:
                inside = slashed(os.path.relpath(path, base))
                if f"/{inside}".endswith(f"/{end}") and not hidden(inside):
                    found[path] = None
    try:
        here = os.path.realpath(os.getcwd())
    except OSError:
        return list(found)
    return [slashed(os.path.relpath(path, here)) if under(path, [here]) else slashed(path) for path in found]


def may_be_above(file: str, arg: str) -> bool:
    """Whether the file `file` of the argument `arg` may be one beside or above the `paths` of readdef-mcp: one that
    its spelling makes a file, not a name, that is not hidden, is no glob or REF:path, nothing a shell would expand,
    and has no `..` and no final `/` or `/.`.
    """
    if file.startswith(("~", "$")) or os.path.isabs(file) or has_glob(file) or split_rev_path(file):
        return False
    parts = slashed(file).split("/")
    if parts[-1] in ("", ".") or ".." in parts or hidden(normalized(file)):
        return False
    return file != arg or looks_like_path(file)


def short_paths(
    argv: list[str], *also: list[str] | None, within: list[str] | None = None
) -> tuple[list[str], list[list[str] | None], dict[str, str]]:
    """`argv` and the further argument lists `also`, with each file that is not there, but is the end of exactly one
    path that a search of the current folder reads, spelled as that path; and each such file -> that path. See
    may_be_short() for what is taken for such a file; never a text after -e, an option or a heading, and never a hidden
    file. `within` are the `paths` of readdef-mcp: then only a file in them, or one that stands for one of them, is
    taken, and else the one that above_paths() finds. With several of those, CALL.rev_errors has the line that names
    them.
    """
    index = functools.cache(files_by_name)  # listed once, and only for a path that is not there
    ends = functools.cache(lambda base: by_end(index().get(base, ())))

    @functools.cache
    def longer(file: str) -> str | None:
        if not (may_be_short(file) and is_gone(file)):
            return None
        end = normalized(file)
        found = ends(os.path.basename(end)).get(end, ())
        return found[0] if len(found) == 1 and not hidden(found[0]) else None

    @functools.cache
    def allowed() -> list[str]:
        reals: list[str] = []
        for path in within or []:
            if has_glob(path) and is_gone(path):
                reals += map(os.path.realpath, expand_glob(path) or [])
            elif found := path if os.path.exists(path) else longer(file_part(path)):
                reals.append(os.path.realpath(found))
        return reals

    used: dict[str, str] = {}  # the file as typed -> the one read
    argv = list(argv)
    also_out = [None if words is None else list(words) for words in also]
    for words in [argv, *(words for words in also_out if words is not None)]:
        texts = pattern_words(words)
        # Only for a diff is git started. aliases(), which runs later, makes --outline of the other two.
        flags = {word for i, word in enumerate(words) if i not in texts}
        outlines = words is (also_out[2] if len(also_out) > 2 else None)
        outlines = outlines or not flags.isdisjoint(("--outline", "--list", "--signatures"))
        ranges = [word for i, word in enumerate(words) if outlines and i not in texts and diff_range(word)]
        held: set[str] = set()  # the PATHs that a side of the range has
        if ranges:
            paths = [w for i, w in enumerate(words) if i not in texts and not w.startswith(("-", "#")) and is_gone(w)]
            if paths := [path for path in dict.fromkeys(paths) if path not in ranges]:
                held = diff_holds(ranges[0], paths)
        for i, arg in enumerate(words):
            if i in texts or arg.startswith(("-", "#")):
                continue
            file = file_part(arg)
            # An argument that is there keeps its meaning, as a file called `a.py:2`.
            if not is_gone(arg):
                continue
            # Beside a range, a PATH that a side of it has keeps its meaning too.
            if arg in held:
                continue
            found = longer(file)
            if within and arg not in within:
                if found is not None and not under(found, allowed()):
                    found = None
                # FILE:NAME whose FILE has no known suffix is no FILE:NAME while the file is not there.
                if file == arg and (named := re.match(r"([^:]{2,}):(?!:)[^/\\]+$", arg)):
                    file = named[1]
                if found is None and may_be_above(file, arg) and is_gone(file):
                    several = above_paths(file, allowed())
                    if len(several) == 1:
                        found = several[0]
                    elif several:
                        said = ", ".join(said_path(path) for path in several)
                        line = f"readdef: several files {said_path(file)}: {said}; give one by its path"
                        CALL.rev_errors[file] = CALL.rev_errors[arg] = line
            if found is None:
                continue
            used[file] = found
            words[i] = as_argument(found) + arg[len(file) :]
    return argv, also_out, used


def cannot_reach(path: str) -> str:
    """Why it cannot be told whether `path` is there, when a folder on the way may not be entered; else ""."""
    try:
        os.stat(path)
    except PermissionError as e:
        return cannot_read(e)
    except (OSError, ValueError):
        pass
    return ""


def missing_path(paths: list[str], *, file: bool = False) -> dict[str, str]:
    """For each of `paths` that is no file or folder, with `file` no file, the line that says so. A glob that
    matches no file says so, not that there is no such file or directory. A path that is not there also names the
    files with its base name, when any exist where readdef would search: only those that end with the path, when any
    does. A path below a folder that may not be entered is not said to be missing."""
    # ast-grep exits 0 for a path that does not exist or is a pipe or device, which would read as "not found".
    said = {}
    missing: list[str] = []
    for path in paths:
        if os.path.isfile(path) or (not file and os.path.isdir(path)):
            continue
        why = f"not searched: {said_path(path)} (not a {'file' if file else 'file or folder'})"
        if path in CALL.rev_errors:
            said[path] = CALL.rev_errors[path]
        elif os.path.exists(path):
            said[path] = f"readdef: {why}"
        elif has_glob(path):
            said[path] = f"readdef: no file matches: {said_path(path)}"
        elif reason := cannot_reach(path):
            said[path] = f"readdef: not searched: {said_path(path)} ({reason})"
        else:
            said[path] = f"readdef: no such file or directory: {said_path(path)}"
            missing.append(path)
    if missing:
        found = same_names([os.path.basename(path) for path in missing])
        ends = functools.cache(lambda base: by_end(found.get(base, ())))
        for path in missing:
            base = os.path.basename(path)
            matches = ends(base).get(normalized(path)) or found.get(base, ())
            if matches:
                more = f" ({len(matches) - 3} more)" if len(matches) > 3 else ""
                said[path] += f"; same name: {', '.join(said_path(match) for match in matches[:3])}{more}"
    return said


def search_nearby(paths: list[str], gone: dict[str, str]) -> list[str]:
    """The folders to search in place of `paths`, none of which is there: for each the nearest folder above it that
    exists, which its line in `gone`, as of missing_path(), then says. Only the current folder, or one below it that
    a search of the current folder reads files in: a path that points out of it, through a link or not, gets none,
    nor does one into a folder that is ignored, nor any path when the current folder is a root or holds a home folder.
    """
    try:
        here = os.path.realpath(os.getcwd())
    except OSError:  # a working folder that was deleted
        return []
    if not walkable(here):
        return []
    folders: dict[str, None] = {}
    files: list[str] | None = None  # the files that a search of the current folder reads
    for path in paths:
        # A glob, a REF:path, a mistyped option, and what a shell would expand to a place elsewhere are no mistyped
        # path in here.
        if not gone[path].startswith("readdef: no such file or directory: "):
            continue
        if path.startswith(("-", "~", "$")) or split_rev_path(path) or not under(path, [here]):
            continue
        folder = os.path.dirname(path.rstrip("/"))
        while not os.path.isdir(folder or "."):
            folder = os.path.dirname(folder)
        real = os.path.realpath(folder or ".")
        if real == here:
            folder = "."
        else:
            if not under(real, [here]):
                continue
            # A folder that is named is searched even when it is ignored: it has to be one that is not.
            if files is None:
                files = file_list(["."]) or []
            below = slashed(os.path.relpath(real, here)) + "/"
            if not any(file.startswith(below) for file in files):
                continue
        gone[path] += f"; searched {said_path(folder)} instead"
        folders[folder] = None
    if folders:
        CALL.nearby = True
    return list(folders)


def json_bytes(value: dict) -> bytes:
    """A string of `rg --json`: as text, or in base64 when it is not UTF-8."""
    return value["text"].encode() if "text" in value else binascii.a2b_base64(value["bytes"])


def cut_around(text: str, start: int, end: int) -> str:
    """`text`, or when it is longer than CUT, CUT characters of it around its match from `start` to `end`, with
    `[cut]` on each side that is cut: the first ones when the match ends among them, else those from CUT // 2 before
    the match.
    """
    if len(text) <= CUT:
        return text
    first = max(start - CUT // 2, 0) if end > CUT else 0
    last = first + CUT
    return f"{'[cut] ' if first else ''}{text[first:last]}{' [cut]' if last < len(text) else ''}"


def rg_lines(pattern: str, paths: list[str], *, whole: bool = False) -> tuple[list[tuple[str, int, str]], list[str]]:
    """The path, number and text of each line under `paths` that ripgrep's regex `pattern` finds, in order, and what rg
    says it could not search. The files are those that a NAME is looked up in, without the binary ones in folders;
    each real file once, a named one as it is named. A long line is cut around its first match, unless `whole`.
    """
    search = ["--crlf", "--case-sensitive", "-e", pattern]
    listing = ["--files-with-matches", *search]
    folders = [path for path in paths if os.path.isdir(path)]
    errors: list[str] = []
    listed = matching(listing, folders, errors=errors) if folders else []

    def run(command: list[str]) -> bytes:
        try:
            r = subprocess.run([program("rg"), *command], stdin=subprocess.DEVNULL, capture_output=True, check=False)
        except (OSError, MemoryError) as e:
            errors.append(f"cannot run rg: {getattr(e, 'strerror', None) or type(e).__name__}")
            return b""
        if r.returncode == 2:  # else there are only warnings, about ignore files
            errors.extend(r.stderr.decode(errors="replace").splitlines())
        elif r.returncode not in (0, 1):  # a signal or a crash
            errors.append(f"rg ended with status {r.returncode}")
        return r.stdout

    if listed is None:
        # shortcut: rg failed where it ran from above the folders; here its own reading of the ignore files above a
        # folder counts, see rg_ways(). Search each folder from above on its own if that hides or shows too much.
        errors.clear()  # they are of the runs that these replace, which say their own
        listed = []
        apart = nested_repositories(folders, None)  # their own rules, which a run from above does not read
        for outside in False, True:  # in no repository a .gitignore counts too
            group = [folder for folder in (*folders, *apart) if (repository(folder) is None) == outside]
            flags = since_12("--no-require-git") if outside else ()
            for batch in batches(group, PATHS_ROOM):
                out = run(["--no-config", "--null", "--hidden", "-g", "!.git", *flags, *listing, "--", *batch])
                listed += [os.fsdecode(file) for file in out.split(b"\0") if file]
    files: dict[str, str] = {}  # real path -> as it is shown
    for file in [path for path in paths if os.path.isfile(path)] + sorted(map(os.path.normpath, listed)):
        files.setdefault(os.path.realpath(file), not_stdin(file))
    found = []
    room = WINDOWS_LINE - len(pattern) if os.name == "nt" else BATCH
    for batch in batches(list(files.values()), room):
        out = run(["--no-config", "--json", "--text", *search, "--", *batch])
        for line in out.splitlines():
            try:
                record = json.loads(line)
            except ValueError:  # the last line of an rg that was killed, which run() says
                continue
            if record["type"] != "match":
                continue
            data = record["data"]
            text = json_bytes(data["lines"]).decode(errors="surrogateescape").rstrip("\r\n")
            if "\0" in text:
                text = "[binary line]"
            elif not whole and len(text) > CUT:
                raw = json_bytes(data["lines"])
                match = (data["submatches"] or [{"start": 0, "end": 0}])[0]  # its offsets count bytes
                start, end = (len(raw[: match[at]].decode(errors="surrogateescape")) for at in ("start", "end"))
                text = cut_around(text, start, end)
            found.append((os.fsdecode(json_bytes(data["path"])), data["line_number"], text))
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


def without_comments(lines: list[str], path: str, language: str) -> list[str]:
    """`lines` of the file `path` with its comments as spaces, as its language reads them: a `/*` in a string or in a
    `//` comment opens none.
    """
    text = "\n".join(lines)
    return blank_spans(text, comment_spans(text, path, language)[0]).split("\n")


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


def excerpts_of(
    hits: list[tuple[str, int, str]],
    blocks: set[tuple[str, int, int]],
    heads: dict[tuple[str, int, int], tuple[int, int]],
    more: dict[tuple[str, int, int], list[tuple[int, int]]] | None = None,
) -> dict[tuple[str, int, int], list[tuple[int, int]]]:
    """For each of `blocks` that is long compared with what `hits` need of it: the runs of its lines to print. Every
    hit in the block is in one, and so are the first lines or the heading of it and of each block of `heads` inside it,
    and the lines that `more` has for it.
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
        wanted = [
            *inside,
            *((max(n - CONTEXT, a), min(n + CONTEXT, b)) for n in near),
            *(more or {}).get((path, a, b), []),
        ]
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


def names_of_pattern(pattern: str) -> frozenset[str]:
    """The names of a pattern that is a name, or names joined by `|`; none for any other."""
    parts = pattern.split("|")
    return frozenset(parts) if all(IDENT.fullmatch(part) for part in parts) else frozenset()


def defining_hits(
    hits: list[tuple[str, int, str]], all_defs: dict[str, list[Def]], names: frozenset[str]
) -> set[tuple[str, int]]:
    """The path and line of each of `hits` that has the name of a definition of one of `names`."""
    return {
        (path, number)
        for path, number, _ in hits
        if any(d.line == number and d.name in names for d in all_defs.get(path, ()))
    }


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
    code_first: bool = False,
    defining: set | frozenset = frozenset(),
) -> bool:
    """The first LISTED of `hits` by their function, method or section, which `what` names: whole or in `excerpts`,
    the smallest chosen first, while they fit in LINES, else its hit lines. Then the others counted per file. True when
    a file could not be read. The hit lines of `defining`, and their blocks, come first.
    """
    listed = hits[:LISTED]
    rank = functools.cache(code_rank if code_first else set_apart)
    spans = sorted({inner[hit[:2]] for hit in listed if hit[:2] in inner}, key=lambda s: (rank(s[0]), s))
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
    loose = [hit for hit in listed if hit[:2] not in inner]
    sooner, later = around_blocks([hit for hit in loose if hit[:2] not in defining], code_first)
    failed = False
    # The warning about code that does not parse, for the blocks printed whole here alone.
    error_spans(sorted({span[0] for span in whole if os.path.splitext(span[0])[1][1:] not in C_SUFFIXES}))

    def show(these: list) -> None:
        nonlocal failed
        for span in these:
            if span in whole:
                failed |= print_blocks({span: True}, {}, doubt, excerpts=excerpts)
                continue
            CALL.hits[sys.stdout.tell()] = span[0], 0, 0, 0
            print(f"== {span[0]}:{span[1]}-{span[2]} {names[span]}".rstrip())
            for path, number, text in listed:
                if inner.get((path, number)) == span:
                    print_hit(path, number, text)

    top = {inner[key] for key in defining if key in inner}
    for path, number, text in [hit for hit in loose if hit[:2] in defining]:
        print_hit(path, number, text, f"{path}:")
    show([span for span in spans if span in top])
    for path, number, text in sooner:  # before the other blocks, as in main()
        print_hit(path, number, text, f"{path}:")
    show([span for span in spans if span not in top])
    for path, number, text in later:
        print_hit(path, number, text, f"{path}:")
    rest = [hit for hit in hits[LISTED:] if not any(hit[0] == p and a <= hit[1] <= b for p, a, b in whole)]
    if not rest:
        return failed
    CALL.hits_left += len(rest)
    counts = sorted(Counter(path for path, _, _ in rest).items(), key=lambda item: (rank(item[0]), -item[1], item[0]))
    print(f"readdef: hits left out: {len(rest)}, in {len(counts)} files")
    for path, count in counts[:LISTED]:
        CALL.hits[sys.stdout.tell()] = path, 0, 0, count
        print(f"{path} ({count})")
    if more := counts[LISTED:]:
        print(f"readdef: more hits: {sum(count for _, count in more)}, in {len(more)} files")
    return failed


# A look-ahead or look-behind group, with one level of groups inside it.
LOOK_AROUND = lazy(r"\(\?<?[=!](?:[^()\\]|\\.|\((?:[^()\\]|\\.)*\))*\)")


def pattern_refused(pattern: str) -> str:
    """Why `pattern` cannot be searched for, as a line to print, or ""."""
    command = ["--no-config", "--crlf", "-e", pattern, "--", "-"]
    try:  # an empty input, not os.devnull: ripgrep on Windows cannot search NUL
        r = subprocess.run([program("rg"), *command], input=b"", capture_output=True, check=False)
    except (OSError, MemoryError):
        return ""  # cannot tell: no refusal line; the search itself says what fails
    if r.returncode != 2:
        return ""
    said = r.stderr.decode(errors="replace").split("\n")
    why = next((line for line in said if line.startswith("error: ")), said[0])
    why = why.removeprefix("error: ").removeprefix("rg: ")
    if "look-around" in why:
        # Without the look-around the pattern finds no less, unless that leaves an empty one or an empty branch.
        # One with no name left, such as `^`, finds too much to be of use.
        rest = LOOK_AROUND.sub("", pattern)
        useless = re.search(r"(^|[|(])($|[|)])", rest) or not plain_names(rest)
        if rest != pattern and not useless and not pattern_refused(rest):
            why += f"; the pattern {quoted(rest)}, without it, finds those lines and more"
        else:
            why += "; search for the text itself and pick the lines from the hits"
    return f"readdef: bad pattern: {why}"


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
        if m and not os.path.lexists(m[1]):
            # The file of a FILE:A-B is not there: report the file itself, so that the missing-path line can
            # name the files with its base name, as the plain form does.
            paths.append(not_stdin(m[1]))
            continue
        if not (m and os.path.isfile(m[1])):
            paths.append(not_stdin(arg))
            continue
        path = not_stdin(m[1])
        _, given, spans = files.setdefault(os.path.realpath(path), (path, [], []))
        given.append(arg)
        spans.extend(lines_asked(path, m[2]))
    return paths, files


def lines_asked(path: str, numbers: str) -> list[tuple[int, int]]:
    """The first and last line of each LINE or range in `numbers`, what follows FILE: of the file `path`; a range
    that runs to the end or starts from it is resolved by the file's count of lines.
    """
    spans: list[tuple[int, int]] = []
    count: int | None = None
    for line, last in spots_of(numbers):
        if last == -1:  # to the end of the file, or the last -line lines
            if count is None:
                try:
                    count = len(read_lines(path))
                except OSError:
                    count = 0  # whoever reads the file says why; nothing falls in the range then
            spans.append((line if line > 0 else max(count + line + 1, 1), count))
        else:
            spans.append((line, last or line))
    return spans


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


def without_modules(defs: dict[str, list[Def]]) -> dict[str, list[Def]]:
    """The definitions of each file of `defs` without its Rust modules, see is_module()."""
    kept = dict(defs)
    for path, in_file in defs.items():
        if language_of(path) == "rust":
            with contextlib.suppress(OSError):  # print_blocks() says so
                lines = read_lines(path)
                kept[path] = [d for d in in_file if not is_module(d, lines)]
    return kept


def present(
    hits: list[tuple[str, int, str]],
    failed: bool,
    *,
    sections: bool = True,
    statements: bool = True,
    code_first: bool = False,
    conditions: bool = False,
    defined: frozenset[str] = frozenset(),
    unrepeated: bool = False,
) -> int:
    """Print the innermost function or method around each of `hits`, whole or in part, and each hit in none as
    path:line:text; with `sections`, a hit in no function prints the Markdown section around it instead. With
    `statements`, a hit outside every definition prints the top-level statement around it, where the parser gives
    one. `failed` says whether something went wrong before. The exit code: 2 when something failed, else 0. With
    `code_first`, the blocks come by code_rank() of their file, then by name. With `conditions`, a block printed in
    part also has the headers that decide whether a hit runs. Where a hit is the definition of a name of `defined`,
    that hit line or its block comes first. With `unrepeated`, a block that this call printed whole before is not
    printed again: its hits are printed as lines."""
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
        in_definitions = without_modules(all_defs)
        for hit in others:
            path, number, _ = hit
            candidate = (
                (path, number) in read_keys
                and path in all_defs  # not a file ast-grep failed on: it would only fail on it again
                and not path.lower().endswith(MARKDOWN)
                and language_of(path) in TOP_LEVEL
                and not any(holds(d, number) for d in in_definitions.get(path, []))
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
    if unrepeated:
        inner = {key: span for key, span in inner.items() if not printed_whole(span)}
        blocks = set(inner.values())
        others = [hit for hit in hits if hit[:2] not in inner]
    heads = heads_of(names, at)
    excerpts = excerpts_of(hits, blocks, heads)
    if conditions and excerpts:
        excerpts = excerpts_of(hits, blocks, heads, deciding_lines(hits, excerpts))
    # shortcut: with more than LINES hits only a definition among the first LISTED is put first; a NAME lookup finds
    # any other.
    defining = defining_hits(read, all_defs, defined)
    printed = [run for span in blocks for run in printed_lines(span, excerpts)]
    if total_lines([*printed, *((path, n, n) for path, n, _ in others)]) <= LINES:
        sooner, later = around_blocks([hit for hit in others if hit[:2] not in defining], code_first)
        top = {inner[key] for key in defining if key in inner}
        for path, number, text in [hit for hit in others if hit[:2] in defining]:
            print_hit(path, number, text, f"{path}:")
        error_spans(sorted({path for path, _, _ in blocks if os.path.splitext(path)[1][1:] not in C_SUFFIXES}))
        if top:
            failed |= print_blocks(dict.fromkeys(top, True), {}, doubt, excerpts=excerpts, code_first=code_first)
        for path, number, text in sooner:  # before the other blocks, as in main()
            print_hit(path, number, text, f"{path}:")
        rest = dict.fromkeys(blocks - top, True)
        failed |= print_blocks(rest, {}, doubt, excerpts=excerpts, code_first=code_first)
        for path, number, text in later:
            print_hit(path, number, text, f"{path}:")
    else:
        failed |= print_listed(
            hits, inner, names, doubt, what, excerpts=excerpts, code_first=code_first, defining=defining
        )
    return 2 if failed else 0


def stray_name(arg: str) -> bool:
    """Whether `arg`, which is no file or folder, is a name given to a form that takes paths alone, and no mistyped
    path: it is spelled as names are and not as a path or a glob, and no file has it as its base name. A mistyped
    path spelled that way, as a folder without a `/`, cannot be told apart from a name.
    """
    if os.path.lexists(arg) or looks_like_path(arg) or has_glob(arg) or arg.split() != [arg] or arg in CALL.rev_errors:
        return False
    parts = [RAW_PREFIX.sub("", part) for part in NAME_WORDS.findall(arg)]
    return bool(parts) and all(valid_name(part) for part in parts) and not same_names([arg])[arg]


def pattern_search(argv: list[str]) -> int:
    """`readdef -e PATTERN [PATH...] [FILE:A-B...]`: print the function or method around each line that PATTERN
    finds, or when no line is in one, the section around each line in a Markdown file. With `--names`, one line
    per hit instead: path:line: name: text, with the name of the innermost definition that holds the hit.
    """
    at = argv.index("-e")
    args = argv[:at] + argv[at + 2 :]
    lines = "--names" in args  # the hit list; the word after -e is the pattern, never this flag
    args = [arg for arg in args if arg != "--names"]
    try:
        if "--near" in args:
            raise BadUse("readdef: --near does not go with -e")
        if at + 1 == len(argv) or "-e" in args:
            raise BadUse(USAGE)
        if scoped := next((a for a in args if not os.path.exists(a) and scoped_in(a)), None):
            raise BadUse(f"readdef: FILE:NAME does not go with -e: {scoped}; give the file alone")
        paths, files = asked_lines(args or ["."])
        gone = missing_path(paths)
        # A name beside the paths makes the call bad use: nothing is searched. Only an argument as typed can be one,
        # not the FILE of a FILE:A-B.
        if strays := [path for path in gone if path in args and stray_name(path)]:
            raise BadUse(
                f"readdef: no such file or directory: {', '.join(said_path(name) for name in strays)}; names do not go"
                " with -e: give only files and folders after PATTERN, or ask for a name without -e"
            )
    except BadUse as e:
        print(e)
        return 2
    pattern = argv[at + 1]
    paths = [path for path in paths if path not in gone]
    name_paths(paths)
    whole = {os.path.realpath(path) for path in paths if os.path.isfile(path)}
    files = {file: asked for file, asked in files.items() if file not in whole}
    paths += [path for path, _, _ in files.values()]
    if not paths:  # not for the FILE of a FILE:A-B, which asks for lines of that file alone
        paths = search_nearby([path for path in gone if path in args], gone)
        name_paths(paths)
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
        print(unsearched_line(error.removeprefix("rg: ")))
    hits, elsewhere = hits_in_lines(hits, files) if files else (hits, [])
    for line in elsewhere:
        print(line)
    if not hits:
        if not elsewhere:
            print(f"readdef: no hit: {pattern}")
            # A plain name the pattern holds may be misspelled: say what a name lookup suggests for it.
            only: dict[str, tuple] = {}
            for name, hint in not_found_hints(plain_names(pattern), paths, only).items():
                print(f"readdef: not found: {name}; {hint}")
                if name in only:
                    print_only(only[name])
        return 2 if errors or gone else 1
    ranks = {path: code_rank(path) for path in {hit[0] for hit in hits}}
    hits.sort(key=lambda hit: ranks[hit[0]])  # stable: by file and line within a rank
    defined = names_of_pattern(pattern)
    # `unrepeated`: readdef-mcp can have this search follow the blocks of names and locations in one call.
    as_code = functools.partial(
        present,
        hits,
        bool(errors or gone),
        code_first=True,
        conditions=True,
        defined=defined,
        unrepeated=True,
    )
    if lines:
        asked = {normalized(path) for path, _, _ in files.values()}
        code = hit_list(hits, bool(errors or gone), defined, asked, as_code)
    else:
        code = as_code()
    return code


def left_out_hits(
    rows: list[tuple[str, int, str, Def | None]], defining: set[tuple[str, int]], asked: set[str]
) -> set[int]:
    """The indices of the `rows` of a hit list that are not printed, none unless the list is broad. Each row is a hit
    and the definition that holds it, or None. Never left out: a hit of `defining`, and one in a file given by name or
    in `asked`. Of the others, those in documentation and set_apart() files are left out when some hit is in source.
    The rest share the room: a hit of each definition before further ones, the files in turn.
    """
    room = max(max_chars() or 0, MAX_CHARS) // BROAD_SHARE
    broad = room * 3 // 2
    sizes = [len(f"{path}:{number}: {d.name if d else ''}: {text}\n") for path, number, text, d in rows]
    if sum(sizes) <= broad:
        return set()
    named = CALL.named_files | asked
    given = {i for i, row in enumerate(rows) if normalized(row[0]) in named}
    defines = {i for i, row in enumerate(rows) if row[:2] in defining}
    others = [i for i in range(len(rows)) if i not in given | defines]
    pool = others
    if any(not code_rank(row[0]) for row in rows):
        pool = [i for i in others if not code_rank(rows[i][0])]
    room -= sum(sizes[i] for i in defines - given)  # what was given by name takes nothing from the others
    if sum(sizes[i] for i in pool) > broad:
        turns: Counter = Counter()
        seen: set = set()
        order = []
        for i in pool:
            path, number, _, d = rows[i]
            key = (path, d.first, d.last) if d else (path, number)
            further = key in seen
            seen.add(key)
            order.append((further, turns[further, path], i))
            turns[further, path] += 1
        pool = []
        for _, _, i in sorted(order):
            if sizes[i] > room:
                break
            room -= sizes[i]
            pool.append(i)
    return set(others).difference(pool)


# What a way to print something gave, see tried(): CALL as it then was, what it added to the output, the exit code,
# the characters of the whole output with it within the limit, and whether the limit and print_listed() left nothing
# of it out.
Tried = namedtuple("Tried", "call text code length whole")


def tried(print_it: Callable[[], int]) -> Tried:
    """print_it() after what the call has printed so far, on a copy of CALL and of the output: adopted() takes it
    over, and without that nothing of it stays.
    """
    global CALL  # noqa: PLW0603
    real = CALL
    assert isinstance(sys.stdout, io.StringIO)  # answer() buffers the output
    before = sys.stdout.getvalue()
    out = Printed()
    io.StringIO.write(out, before)
    CALL = real.copied()
    try:
        with contextlib.redirect_stdout(out):
            code = print_it()
        call, text = CALL, out.getvalue()
        CALL = call.copied()  # capped() takes the lines that it cuts out of CALL.replaced
        cap = max_chars() or MAX_CHARS
        note = replaced_note()
        shown_text = capped(text, CALL.sources, cap, over_chars(cap))
        whole = not call.hits_left and shown_text == text + note
    finally:
        CALL = real
    return Tried(call, text[len(before) :], code, len(shown_text), whole)


def adopted(way: Tried) -> int:
    global CALL  # noqa: PLW0603
    CALL = way.call
    sys.stdout.write(way.text)
    return way.code


def hit_list(
    hits: list[tuple[str, int, str]], failed: bool, defined: frozenset[str], asked: set[str], as_code: Callable[[], int]
) -> int:
    """The hits of `-e PATTERN --names`: one line per hit, or what `as_code` prints for the same search without
    --names, when the hit lines have more than SHORT_LIST characters and that leaves nothing out and is shorter. With
    CALL.signatures, which asks for no bodies, then only as many hit lines as are no longer are printed, and the lines
    of the others are named.
    """
    enclosing = innermost_defs(hits)
    if hits and enclosing is None:  # as present() answers when the search for functions fails
        return 2
    inner, _, more, all_defs = enclosing or ({}, set(), False, {})
    defining = defining_hits(hits, all_defs, defined)
    rows = []
    for path, number, text in sorted(hits, key=lambda hit: hit[:2] not in defining):  # stable
        d = inner.get((path, number))
        if d is None:
            holding = [d for d in all_defs.get(path, ()) if holds(d, number)]
            d = min(holding, key=lambda d: (d.last - d.first, -d.first, -d.line, -d.column)) if holding else None
        rows.append((path, number, text, d))
    left = left_out_hits(rows, defining, asked)
    code = 2 if failed or more else 0
    names = tried(functools.partial(hit_lines, rows, left, code))
    # Without the comparison, which takes as long as the search: a short list, which the code could not shorten by
    # much, and one whose hit lines alone are too long to be printed whole without --names.
    over = over_chars(max_chars() or MAX_CHARS)
    if len(names.text) <= SHORT_LIST or sum(len(text) + len(str(number)) + 2 for _, number, text in hits) > over:
        return adopted(names)
    full = tried(as_code)
    if full.whole and names.length > full.length:
        if not CALL.signatures:
            return adopted(full)
        named = CALL.named_files | asked
        # The largest number of hit lines that fits: hits that define a searched name first, then a hit of each
        # definition before further ones, the files in turn.
        turns: Counter = Counter()
        seen: set = set()
        keys = {}
        for i, (path, number, _, d) in enumerate(rows):
            if i not in left:
                key = (path, d.first, d.last) if d else (path, number)
                keys[i] = (rows[i][:2] not in defining, code_rank(path), key in seen, turns[path, key in seen], i)
                turns[path, key in seen] += 1
                seen.add(key)
        order = sorted(keys, key=keys.__getitem__)
        room = max(full.length // 4, 100)
        low, high = 0, len(order) - 1
        cut = functools.partial(hit_lines, code=code, room=room, named=named)
        names = tried(functools.partial(cut, rows, left.union(order)))
        while low < high:
            middle = (low + high + 1) // 2
            way = tried(functools.partial(cut, rows, left.union(order[middle:])))
            if way.length <= full.length:
                low, names = middle, way
            else:
                high = middle - 1
    return adopted(names)


def covering(numbers: list[int], count: int) -> list[tuple[int, int]]:
    """At most `count` runs of lines, the sorted `numbers` all within them, parted at the widest gaps between them."""
    spans = line_spans(numbers)
    widest = sorted(range(1, len(spans)), key=lambda i: spans[i - 1][1] - spans[i][0])[: count - 1]
    ends = [0, *sorted(widest), len(spans)]
    return [(spans[i][0], spans[j - 1][1]) for i, j in itertools.pairwise(ends)]


def hit_lines(
    rows: list[tuple[str, int, str, Def | None]],
    left: set[int],
    code: int,
    room: int = MAX_CHARS,
    *,
    named: set[str] | None = None,
) -> int:
    """One line per hit, as `readdef -e PATTERN --names` prints them: path:line: name: text, with the name of
    the innermost definition that holds the hit — the function or method, or where no function holds the line,
    the class or statement around it; a hit in no definition keeps the bare path:line:text. The size limit and
    the line that says what it left out come from answer()'s cap, which counts hit lines. The `rows` of `left` are
    counted per file, in about `room` characters at most. With `named`, the files given by name, where the same search
    would leave them out again: of these, or of the files when they are few, the lines are named, as FILE:A-B that the
    next call takes. Returns `code`.
    """
    for i, (path, number, text, d) in enumerate(rows):
        if i not in left:
            print_hit(path, number, text, f"{path}:", d.name if d else "")
    if left:
        counts = Counter(rows[i][0] for i in sorted(left))
        ordered = dict(sorted(counts.items(), key=lambda item: (code_rank(item[0]), -item[1], item[0])))
        room = min(room, naming_room(min(max_chars() or MAX_CHARS, MAX_CHARS // BROAD_SHARE)))
        places = []
        if named is not None:
            spelled = [path for path in ordered if len(ordered) <= FEW_FILES or normalized(path) in named]
            for path in spelled[:FEW_FILES]:
                numbers = sorted(rows[i][1] for i in left if rows[i][0] == path)
                spans = covering(numbers, max(room // len(spelled[:FEW_FILES]) // 12, 1))
                lines = ",".join(f"{a}" if a == b else f"{a}-{b}" for a, b in spans)
                places.append(f"{next_call([(path, lines)])} ({ordered.pop(path)})")
        if ordered:
            places.append(counted_files(ordered, room))
        print(f"readdef: hits left out: {len(left)}, in: {', '.join(places)}")
    return code


def call_hits(matches: list[dict]) -> tuple[list[tuple[str, int, str]], set[str]]:
    """The (path, line, text) of each call in `matches`, sorted, one per line of a file, a long line cut around the
    name of its first call, and the names that were called. A call of several lines counts on its first line; two calls
    on one line give one hit, as one line of ripgrep output would.
    """
    spots: dict[tuple[str, int], tuple[int, int]] = {}  # (path, line) -> columns of what a long line is cut around
    called: set[str] = set()
    for m in matches:
        # $N is the callee's name node; a Java constructor's type is one node, also qualified, so its last part counts.
        if node := m.get("metaVariables", {}).get("single", {}).get("N"):
            called.add(node["text"].rsplit(".", 1)[-1].removeprefix("r#"))
        path, number = m["file"], m["range"]["start"]["line"] + 1
        # The name, or where it is on a later line of the call, the call from its start.
        at = node["range"] if node and node["range"]["start"]["line"] == number - 1 else m["range"]
        start = at["start"]["column"]
        spot = start, at["end"]["column"] if at["end"]["line"] == number - 1 else start + CUT
        spots[path, number] = min(spot, spots.get((path, number), spot))
    lines: dict[str, list[str] | None] = {}
    hits: list[tuple[str, int, str]] = []
    for (path, number), spot in sorted(spots.items()):
        if path not in lines:
            try:
                lines[path] = read_lines(path)
            except OSError:
                lines[path] = None
        source = lines[path]
        text = source[number - 1].removesuffix("\r") if source and number <= len(source) else ""
        hits.append((path, number, "[binary line]" if "\0" in text else cut_around(text, *spot)))
    return hits, called


def call_args(argv: list[str], mode: str) -> tuple[list[str], list[str]]:
    """The call names and the paths of `argv`, as callers() reads them; BadUse on a bad argument. A dotted name
    such as Class.method is taken as its last name: the call rules match the callee's last name, so it finds the
    calls of method and cannot tell them apart from other.method's or self.method's.
    """
    names: list[str] = []
    rest: list[str] = []
    for arg in argv:
        if arg[:1] == "-":
            # A known option used here is bad use; an unknown one gets the one line with the command without it.
            raise BadUse(
                USAGE if arg in MODES or arg in ("--agents", "--version") else unknown_option(arg, [mode, *argv])
            )
        parts = [RAW_PREFIX.sub("", part) for part in NAME_WORDS.findall(arg)]
        on_disk = not isinstance(arg, Named)  # a Named value is no file or folder, also when one is called so
        pathlike = arg in (".", "..") or "/" in arg or os.sep in arg or os.path.splitext(arg)[1][1:] in PATH_SUFFIXES
        # After the first name, a word that exists is a path: `--callers parse src`.
        pathlike = pathlike or (on_disk and bool(names) and os.path.lexists(arg))
        # A name that only bash spells so is none when it is a file or folder.
        plain = all(
            NAME.fullmatch(part) or (SHELL_NAME.fullmatch(part) and valid_name(part, on_disk=on_disk)) for part in parts
        )
        if not rest and parts and not pathlike and plain:
            names += parts
        elif (
            not rest
            and not pathlike
            and not (on_disk and os.path.lexists(arg))
            and all(map(name_part, SEPARATOR.split(RAW_PREFIX.sub("", arg))))
        ):
            names.append(SEPARATOR.split(RAW_PREFIX.sub("", arg))[-1])
        else:
            rest.append(arg)
    if not names:
        # No name was given, or every argument was a path: one line with an example, not the whole usage.
        need = f'readdef: {mode} needs a NAME, e.g. readdef {mode} target a.py (MCP: "calls": ["target"])'
        raise BadUse(USAGE if not argv else need)
    return list(dict.fromkeys(names)), rest


# The start of a line that only imports or re-exports names: a reference is shown by another line when there is one.
# shortcut: a later line of an import over several lines is not told apart; follow the brackets if that is met.
IMPORT = lazy(r"\s*(?:from\s[^=]*\bimport\b|import\b|export\s*(?:type\s*)?[{*]|(?:pub\s+)?use\s|#\s*include\b)")


# The most lines that are listed for a name that is referred to but never called.
REFERENCES = 10


def word_spot(match: dict) -> tuple[str, int, int]:
    """The file as it is on disk, the line and the column where the last word of a match's name node stands: past a
    qualifier and past the `r#` of a Rust raw identifier.
    """
    node = match["metaVariables"]["single"]["N"]
    start = node["range"]["start"]  # the matches of a #define give no end of the name
    word = node["text"].rsplit(".", 1)[-1].removeprefix("r#")
    return os.path.realpath(match["file"]), start["line"] + 1, start["column"] + len(node["text"]) - len(word)


def references(
    names: list[str],
    paths: list[str],
    files: dict,
    called_at: set[tuple[str, int, int]] | frozenset = frozenset(),
    listed: set[tuple[str, int]] | frozenset = frozenset(),
) -> tuple[dict[str, list[tuple[str, int, str]]], dict[str, str]]:
    """For each of `names`, the lines under `paths` (in the lines of `files`, as of asked_lines()) that have it as a
    word in code, other than as a definition's own name or at a place of `called_at` (real path, line, column), and
    not the lines of `listed` (real path, line); the lines that only import it last. Then name -> where its first
    definition is, in a file that has such a line.
    """
    # Whole lines: each name's note cuts them around its own reference.
    hits, errors = rg_lines(rf"(?:^|[^\w$])(?:{'|'.join(map(re.escape, names))})(?:[^\w$]|$)", paths, whole=True)
    for error in errors:  # what cannot be read has its line from the search; this is an rg that did not finish
        if error.startswith(("rg ended with ", "cannot run rg: ")):
            say_once(unsearched_line(error))
    words = {name: re.compile(rf"(?<![\w$]){re.escape(name)}(?![\w$])") for name in names}
    real = functools.cache(os.path.realpath)
    scanned: dict[str, list[str]] = {}  # file -> its lines without comments and literals, see blanked()

    def code_of(path: str) -> list[str]:
        if path not in scanned:
            try:
                scanned[path] = blanked(path)[1] if language_of(path) else []
            except (OSError, MemoryError):
                scanned[path] = []
        return scanned[path]

    candidates: list[tuple[str, tuple[str, int, str], list[re.Match]]] = []  # name, its line, where it stands there
    for path, number, text in hits:
        if (real(path), number) in listed or number > len(code := code_of(path)):
            continue
        for name, word in words.items():
            spots = [m for m in word.finditer(code[number - 1]) if (real(path), number, m.start()) not in called_at]
            if spots:
                candidates.append((name, (path, number, text), spots))
    # Only the files with a candidate line are parsed for definitions: no file is no file to search.
    found = find(names, list(dict.fromkeys(line[0] for _, line, _ in candidates))) if candidates else None
    matches = found[0] + found[3] if found else []
    matches = [m for m in matches if "N" in m.get("metaVariables", {}).get("single", {})]
    name_at = {word_spot(m) for m in matches}  # where a definition's own name stands
    defined: dict[str, str] = {}  # name -> where its first definition is
    for (path, name), spots in sorted(places(matches).items()):
        defined.setdefault(name, f"{rev_display(not_stdin(normalized(path)))}:{spots[0][0]}")
    asked = set(hits_in_lines([line for _, line, _ in candidates], files)[0]) if files else None
    entries: dict[str, list] = {}  # name -> (whether the line only imports, whether its file is set apart, the line)
    for name, (path, number, text), spots in candidates:
        ref = next((m for m in spots if (real(path), number, m.start()) not in name_at), None)
        if ref is None or (asked is not None and (path, number, text) not in asked):
            continue
        line = path, number, cut_around(text, *ref.span())
        entries.setdefault(name, []).append((IMPORT.match(text) is not None, set_apart(path), line))
    refs = {}
    for name in names:
        if name in entries:
            entries[name].sort(key=lambda entry: entry[:2])  # stable: by file and line within each
            refs[name] = [line for _, _, line in entries[name]]
    return refs, defined


def why_no_call(
    names: list[str],
    paths: list[str],
    files: dict,
    only: dict[str, tuple],
    refs: dict[str, list[tuple[str, int, str]]],
) -> dict[str, str]:
    """For each of `names` without a call under `paths` (in the lines of `files`, as of asked_lines()), why, where
    that can be said: that lines refer to it without calling it, as one that passes a callback does, and `refs` gets
    them, as references() gives them; or else where it is defined. A name with neither gets the near names of a name
    lookup, when there are any, and `only` what not_found_hints() gives it.
    """
    referred, defined = references(names, paths, files)
    refs.update(referred)
    said = {}
    for name in names:
        if name in refs:
            # A call that the rules do not read, as in the body of a Rust macro, is still a call to the eye.
            written = re.search(rf"(?<![\w$]){re.escape(name)}\s*\(", refs[name][0][2]) is not None
            # A plug-in without [calls]: none of its calls is read.
            unread = any((p := PLUGINS.get(language_of(ref[0]))) and not p.calls for ref in refs[name])
            said[name] = "written only where calls are not read" if written or unread else "referenced without a call"
        elif name in defined:
            said[name] = f"defined at {defined[name]}, not called or referenced in the searched files"
    other = [name for name in names if name not in said]
    return {**(not_found_hints(other, paths, only) if other else {}), **said}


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
    try:
        names, rest = call_args(argv, mode)
        paths, files = asked_lines(rest or ["."])
    except BadUse as e:
        print(e)
        return 2
    gone = missing_path(paths)
    paths = [path for path in paths if path not in gone]
    whole = {os.path.realpath(path) for path in paths if os.path.isfile(path)}
    files = {file: asked for file, asked in files.items() if file not in whole}
    paths += [path for path, _, _ in files.values()]
    if not paths:  # not for the FILE of a FILE:A-B, which asks for lines of that file alone
        paths = search_nearby([path for path in gone if path in rest], gone)
    name_paths(paths)
    for line in list(gone.values())[: None if paths else 1]:
        print(line)
    if not paths:
        return 2
    folders = [path for path in paths if os.path.isdir(path)]
    candidates, said = chosen_files(names, folders)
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
    failed = cut or said or bool(report_unsearched(stderr, paths, found, unwalked, lost))
    hits, called = call_hits(matches)
    hits.sort(key=lambda hit: set_apart(hit[0]))  # stable: by file and line within each
    hits, elsewhere = hits_in_lines(hits, files) if files else (hits, [])
    for line in elsewhere:
        print(line)
    missing = [name for name in names if name not in called]
    only: dict[str, tuple] = {}
    refs: dict[str, list[tuple[str, int, str]]] = {}
    said = why_no_call(missing, paths, files, only, refs) if missing else {}

    def no_call(name: str) -> None:
        folder = f"; {name} is also a folder: to search in it write ./{name}" if os.path.isdir(name) else ""
        why = f"; {said[name]}" if name in said else ""
        print(f"readdef: no call found: {name}{folder}{why}" + (":" if name in refs else ""))

    for name in missing:
        if name not in refs:
            no_call(name)
            if name in only:
                print_only(only[name])
    if lines:
        # One line per call, with the name of the innermost function or method that holds it, as --callers chooses
        # it; a call in no function, at module or class level or in a field initializer, keeps the bare
        # path:line:text.
        enclosing = innermost_defs(hits) if hits else None
        if hits and enclosing is None:  # as present() answers when the search for functions fails
            return 2
        defs, _, more, _ = enclosing or ({}, set(), False, {})
        failed |= more
        for path, number, text in hits:
            d = defs.get((path, number))
            print_hit(path, number, text, f"{path}:", d.name if d else "")
    elif hits:
        CALL.hits_left = 0  # the names before --callers may have left hits out of their own list
        failed |= present(hits, failed, sections=False, statements=False) == 2
    # The other lines that have a called NAME. They are not searched when the call list is cut, by the size limit or
    # with hits left out: the caller has to narrow the search then.
    cut_list = sys.stdout.tell() >= (max_chars() or MAX_CHARS) or (not lines and bool(CALL.hits_left))
    if called and not cut_list:
        refs |= other_lines([n for n in names if n in called], paths, files, matches, hits)
    outside = io.StringIO()  # printed last, but its size is needed before the other lines take the room that is left
    if rest:
        with contextlib.redirect_stdout(outside):
            outside_calls(names, paths)
    if refs:  # after the calls, so that no call line reads as one of these
        shown = [
            hit
            for name, listed in refs.items()
            if name in missing or len(listed) <= REFERENCES
            for hit in listed[:REFERENCES]
        ]
        enclosing = innermost_defs(shown) if shown else ({}, set(), False, {})  # no file is no file to search
        defs, _, more, _ = enclosing or ({}, set(), True, {})
        failed |= more
        for name, listed in refs.items():
            if name in missing:
                no_call(name)
            else:
                count = f"{len(listed)} line{'s' if len(listed) != 1 else ''}"
                said_of = f"readdef: {count} with {name} not listed as calls, imports included"
                # These lines were not asked for, so they take only room that is left: over the limit, calls would be
                # cut to keep them. 500 characters stay free, or what the lines of outside_calls() take where more.
                left = (max_chars() or MAX_CHARS) - sys.stdout.tell() - max(500, len(outside.getvalue()))
                size = len(said_of) + sum(
                    len(path) + len(text) + len(d.name if (d := defs.get((path, number))) else "") + 16
                    for path, number, text in listed[:REFERENCES]
                )
                if len(listed) > REFERENCES or size > left:
                    summary = f"{said_of}, such as {listed[0][0]}:{listed[0][1]}"
                    if len(summary) < left:
                        print(summary)
                    continue
                print(f"{said_of}:")
            for path, number, text in listed[:REFERENCES]:
                d = defs.get((path, number))
                print_hit(path, number, text, f"{path}:", d.name if d else "")
            if len(listed) > REFERENCES:
                print(f"readdef: {len(listed) - REFERENCES} more references to {name} not printed")
    sys.stdout.write(outside.getvalue())
    # Without a hit every NAME is missing, so the exit code is 1 then, as for a name that is not found.
    return 2 if failed else 1 if missing else 0


def other_lines(
    names: list[str], paths: list[str], files: dict, matches: list[dict], hits: list[tuple[str, int, str]]
) -> dict[str, list[tuple[str, int, str]]]:
    """For each of `names`, the lines that references() gives and that are not among the call `hits`. A call of
    several lines is listed by its first one, so the callee name of each of the call `matches` is no reference.
    """
    called_at = {word_spot(m) for m in matches if "N" in m.get("metaVariables", {}).get("single", {})}
    listed = {(os.path.realpath(path), number) for path, number, _ in hits}
    return references(names, paths, files, called_at, listed)[0]


def outside_calls(names: list[str], paths: list[str]) -> None:
    """Say when a called name has calls outside the given paths: the search was scoped to them, and a scoped list
    is not all the calls there are. The rest of the working folder or its repository is searched for the names as
    words, and the call rules run on those files only, under the same byte bound as a name lookup's elsewhere
    search; what is found is counted, not printed, and its warnings are not this call's output.
    """
    try:
        here = os.getcwd()
    except OSError:
        return
    area = search_area(here)
    if area is None:
        return
    outside, unlisted, unread = files_outside(names, [area], [*paths, *CALL.rev_working])
    outside, left = within_bytes(outside, has_definitions)
    why = unlisted or left
    found = None
    per_name: dict[str, set[str]] = {}
    if outside:
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            found = search(outside, call_rules(names), names, noun="call")
        if found is None:
            sys.stdout.write(said.getvalue())  # what ast-grep said
            why = "the search failed"
    matches, _, _, cleaned, _ = found or ([], "", set(), [], False)
    for m in matches + cleaned:
        if not m.get("ruleId", "").endswith("-call"):
            continue
        node = m.get("metaVariables", {}).get("single", {}).get("N")
        if node:
            per_name.setdefault(node["text"].rsplit(".", 1)[-1].removeprefix("r#"), set()).add(m["file"])
    for name in names:
        files = per_name.get(name)
        if files:
            print(
                f"readdef: {name} has calls outside the given paths, in {len(files)}"
                f" file{'s' if len(files) != 1 else ''}, such as"
                f" {slashed(os.path.relpath(sorted(files)[0], here))} (not printed)"
            )
    why = "; ".join(filter(None, (why, unread)))
    if why and any(name not in per_name for name in names):
        print(f"readdef: calls outside the paths not searched: {why}")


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
    """The arguments of a call that prints `refs`, each a file and its line or lines, the file spelled as an
    argument so a leading - or # gets ./."""
    files: dict[str, list[str]] = {}
    for path, lines in refs:
        files.setdefault(path, []).append(lines)
    return " ".join(quoted(f"{as_argument(rev_display(path))}:{','.join(lines)}") for path, lines in files.items())


def naming_room(cap: int) -> int:
    """What a list of what is not printed may take of the limit."""
    return max(cap // 4, 200)


def some_of_next_call(refs: list[tuple[str, str]], room: int) -> str:
    """next_call(refs) in about `room` characters: as many of `refs` as fit, at least one, and how many more there
    are, in how many files.
    """
    taken = 0
    size = 0
    files: set[str] = set()
    for path, lines in refs:
        size += len(lines) + 1 if path in files else len(next_call([(path, lines)])) + 1
        if size > room and taken:
            break
        files.add(path)
        taken += 1
    said = next_call(refs[:taken])
    if taken == len(refs):
        return said
    others = len({path for path, _ in refs[taken:]})
    return f"{said} (and {len(refs) - taken} more in {others} file{'s' if others > 1 else ''})"


def binary_lines(path: str, first: int, last: int) -> str:
    """What is said of lines that are not printed of a file with a NUL byte, which FILE:A-B takes as binary."""
    path = rev_display(path)
    file = quoted(f"./{path}" if path.startswith("-") else path)  # sed reads a leading "-" as an option
    return f"not printed, and the file has a NUL byte: read them with sed -n '{first},{last}p' {file}"


def said_once(notes: Iterable[str]) -> str:
    return "".join(f"{note}\n" for note in dict.fromkeys(notes))


def notes_of(sources: list[Source]) -> list[str]:
    return [note for s in sources for note in (*s.above, *s.below)]


def lines_of(source: Source, block: str) -> list[tuple[int, int]]:
    """The runs of the lines of the file that `block`, what is printed of `source`, has."""
    if source.listing or not block:
        return []
    if source.excerpt:
        return line_spans(int(n) for n in re.findall(r"^(\d+):", block, re.MULTILINE))
    for line in reversed(block.split("\n")):  # cut, it ends before `last`
        if (number := line.partition(":")[0]).isdigit():
            return [(source.first, int(number))]
    return []


def add_span(spans: list[tuple[int, int]], a: int, b: int) -> None:
    """Put the lines `a` to `b` into `spans`, runs in order that neither overlap nor touch."""
    i = bisect_left(spans, (a,))
    if i and spans[i - 1][1] >= a - 1:
        i -= 1
        a = spans[i][0]
    j = i
    while j < len(spans) and spans[j][0] <= b + 1:
        b = max(b, spans[j][1])
        j += 1
    spans[i:j] = [(a, b)]


def without(first: int, last: int, spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The runs of the lines from `first` to `last` that are in none of `spans`, runs as add_span() keeps them."""
    runs_left = []
    i = bisect_right(spans, (first, sys.maxsize))
    if i and spans[i - 1][1] >= first:
        first = spans[i - 1][1] + 1
    while i < len(spans) and first <= last and spans[i][0] <= last:
        a, b = spans[i]
        if a > first:
            runs_left.append((first, a - 1))
        first = b + 1
        i += 1
    return [*runs_left, (first, last)] if first <= last else runs_left


def refs_of(sources: list[Source], done: dict[str, list[tuple[int, int]]]) -> list[tuple[str, str]]:
    """What to read next of `sources`, each a file and its line or lines: none of the lines of `done`, the runs printed
    of each file, and none twice.
    """
    named = {path: list(spans) for path, spans in done.items()}
    refs = []
    for s in sources:
        spans = named.setdefault(normalized(s.path), [])
        if s.binary:
            continue
        # A long class with its members is what FILE:LINE prints, not FILE:A-B.
        if s.members:
            # Asked for by a line, the list is not what another block with that line answers.
            if s.rank == (0,) or without(s.first, s.first, spans):
                refs.append((s.path, f"{s.first}"))
                add_span(spans, s.first, s.first)
            continue
        for a, b in without(s.first, s.last, spans):
            refs.append((s.path, f"{a}-{b}"))
        add_span(spans, s.first, s.last)
    return refs


def not_printed(
    cap: int, sources: list[Source], done: dict, lines: Sequence[Wanted] = (), room: int = sys.maxsize
) -> str:
    """What is said of the sources that are not printed, then the line that names them, or "". The lines of `done`
    are not named. Of `lines`, those that no source has are named on that line too, before the sources. That line
    takes about `room` characters at most.
    """
    has: dict[str, list[tuple[int, int]]] = {path: list(spans) for path, spans in done.items()}
    for s in sources:
        if not s.members:
            add_span(has.setdefault(normalized(s.path), []), s.first, s.last)
    alone = []
    for w in lines:
        spans = has.setdefault(normalized(w.shown), [])
        if not in_spans(spans, w.line):
            alone.append((w.shown, f"{w.line}"))
            add_span(spans, w.line, w.line)
    if not sources and not alone:
        return ""
    said = [
        f"{over_limit(cap)}; {binary_lines(s.path, s.first, s.last)}"
        for s in sources
        if s.binary and without(s.first, s.last, done.get(normalized(s.path), []))
    ]
    if refs := alone + refs_of(sources, done):
        calls = some_of_next_call(refs, min(naming_room(cap), room))
        said.append(f"{over_limit(cap)}; not printed, read next: {calls}")
    return some_notes(notes_of(sources), cap) + "".join(f"{line}\n" for line in said)


def over_limit(cap: int) -> str:
    """The start of a line about the size limit. `cap` is the room for the output, which is less than the limit of
    the call where lines about plug-ins follow it.
    """
    return f"readdef: over {CALL.limit or cap} characters"


def some_notes(notes: list[str], cap: int) -> str:
    """said_once(notes) while it fits in naming_room(cap), and the number of the notes left out."""
    lines = said_once(notes).splitlines(keepends=True)
    # More than for the names of places: what is said of one block, such as its subheadings, is kept whole.
    room = max(cap // 2, 1000)
    taken = 0
    while taken < len(lines) and len(lines[taken]) <= room:
        room -= len(lines[taken])
        taken += 1
    left = len(lines) - taken
    return "".join(lines[:taken]) + (f"{over_limit(cap)}; lines of messages left out: {left}\n" if left else "")


# The most characters that hits_left() takes for lines to read next: further line numbers are not worth their room.
NAMED_LINES = 1000


def hits_left(hits: list[tuple[str, int, int, int]], room: int, cap: int) -> str:
    """The line that names the places of CALL.hits in `hits`, which are not printed: their first lines as arguments for
    the next call, as far as `room` and NAMED_LINES allow, and per file the number of those whose lines do not fit or
    are not known. Of very many such files, their folders are named instead, or in one folder the files that fit and how
    many more there are.
    """
    lines: dict[str, list[int]] = {}
    firsts: dict[str, list[int]] = {}  # path -> the first line of each of `hits` that its `lines` are of
    counts: Counter = Counter()
    for path, first, last, count in hits:
        counts[path] += 0 if first else count
        if first:
            lines.setdefault(path, []).extend(range(first, last + 1))
            firsts.setdefault(path, []).append(first)
    # One call has hit lines (-e) or definitions listed without their source (a NAME), never both.
    listed = any(first and not count for _, first, _, count in hits)
    what, number = ("definitions", "definitions") if listed else ("hit lines", "hits")
    said = [f"{over_limit(cap)}; {what} not printed"]
    room -= len(said[0]) + len("; read next: ")  # the fixed words of the line
    runs = {path: line_spans(numbers) for path, numbers in lines.items()}
    every = {path: [f"{a}-{b}" for a, b in spans] for path, spans in runs.items()}
    named = NAMED_LINES
    kept = 0  # for the files that are counted, when some will be
    length = sum(len(next_call([(path, ",".join(spans))])) + 1 for path, spans in every.items())
    if any(counts.values()) or length > min(room, named):
        kept = max(min(naming_room(cap), room // 2), 0)
    places: list[str] = []
    for path, spans in every.items():
        taken = 0
        size = len(next_call([(path, spans[0])]))
        while taken < len(spans) and size < min(room - kept, named):
            taken += 1
            size += len(spans[taken]) + 1 if taken < len(spans) else 0
        if taken:
            place = next_call([(path, ",".join(spans[:taken]))])
            places.append(place)
            room -= len(place) + 1
            named -= len(place) + 1
        if taken < len(spans):
            after = runs[path][taken - 1][1] if taken else 0
            counts[path] += sum(first > after for first in firsts[path])
    if places:
        said.append(f"read next: {' '.join(places)}")
    if rest := {path: count for path, count in counts.items() if count}:
        said.append(f"number of {number} in: {counted_files(rest, max(room - 50, 150))}")
    return "; ".join(said) + "\n"


def counted_files(counts: dict[str, int], room: int) -> str:
    """`path (count)` for each of `counts`, in `room` characters: else its folders with their counts, or when the
    files are all in one folder, as many as fit and the number of the others.
    """
    listed = [f"{rev_display(path)} ({count})" for path, count in counts.items()]
    if len(said := ", ".join(listed)) <= room:
        return said
    folders: Counter = Counter()
    for path, count in counts.items():
        folders[os.path.dirname(rev_display(path)) or "."] += count
    # A summary that is mostly the searched folder itself gives the next call nothing: then files are named.
    searched = {".", *(prefix.rstrip("/") for prefix, _ in CALL.named_folders.values())}
    most = max(folders, key=folders.__getitem__)
    if not (most in searched and folders[most] * 2 > sum(folders.values())):
        said = folder_counts(folders, room, apart=True)
        if said:
            return said
    taken = 1
    size = len(listed[0])
    while taken < len(listed) and size + len(listed[taken]) + 2 <= room:
        size += len(listed[taken]) + 2
        taken += 1
    return f"{', '.join(listed[:taken])} and {len(listed) - taken} more files"


def shortened(messages: list[str], starts: list[int], room: int, cap: int, noted: dict) -> tuple[list[str], str]:
    """`messages`, which start at `starts` in the output, in at most `room` characters, in whole lines, those of
    readdef before any other such as hit lines; then the lines that name the hits and count the other lines that are
    left out. `room` also holds the note of the lines kept with replaced characters; `noted` gets their runs.
    """
    lines = [
        (i, m[0], CALL.hits.get(start + m.start()), start + m.start())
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
            CALL.replaced.pop(at, None)
    gone = [hit for hit in left if hit and (hit[1] or hit[3])]
    others = left.count(None)
    last = f"{over_limit(cap)}; lines of messages left out: {others}\n" if others else ""
    if gone:
        last += hits_left(gone, named, cap)  # it names the next call, so nothing of these lines follows it
    return said, last


def line_of(printed: list[str]) -> int:
    """The number of the last line of a file among `printed`, lines of an excerpt; 0 without one."""
    return next((int(line.partition(":")[0]) for line in reversed(printed) if line != "..."), 0)


def headed(block: str, source: Source, last: int) -> str:
    """`block`, the output of `source` printed up to line `last` alone, with that range in its header."""
    header = f"== {as_argument(source.path)}:{source.first}-"
    return block.replace(f"{header}{source.last}", f"{header}{last}", 1)


def cut_source(
    text: str, source: Source, others: list[Source], cap: int, room: int, *, noted: dict, done: dict
) -> tuple[str, str]:
    """The start of `source`, as many of its lines as fit in `room` with their note of replaced characters, and at
    least one, so that each next call gets further; and the line that says what is not printed. `noted` as in
    shortened(); `done` are the runs of lines of each file that are printed elsewhere:
    the source is cut before them.
    """
    head = text[source.start : source.body]
    count = source.last - source.first + 1 - source.dropped  # the lines of the file; a list of members may follow
    lines = text[source.body : source.members or source.end].split("\n")[:-1]
    if source.excerpt:  # lines of the file and `...`; nothing follows them
        count = len(lines)
    if not source.members:
        del lines[count:]  # what follows them is said as `below`
    notes = some_notes([*source.below, *notes_of(others)], cap)
    room -= len(head) + len(notes)
    everything = [source, *others]
    room -= len(some_of_next_call(refs_of(everything, {}), naming_room(cap))) + 120  # and the line's words
    room -= sum(len(binary_lines(s.path, s.first, s.last)) for s in everything if s.binary)
    if source.members:
        room -= len(source.path) + 60  # the words that name the whole class
    n, at = 0, source.body
    elsewhere = done.get(normalized(source.path), [])
    # The number of the file's line in the printed line `i`, and of the last one before it.
    numbered = source.excerpt or source.dropped  # their numbers are not one after the other
    number = (lambda i: line_of(lines[: i + 1])) if numbered else (lambda i: source.first + i)
    while n < len(lines):
        cost, added = note_growth(noted, (at,))
        if len(lines[n]) + cost >= room or (n and elsewhere and not source.listing and in_spans(elsewhere, number(n))):
            break
        room -= len(lines[n]) + 1 + cost
        note_added(noted, added)
        at += len(lines[n]) + 1
        n += 1
    what = []
    if not n and lines:  # none of a range that is all comments, with --code
        room -= note_growth(noted, (at,))[0]  # the first line is printed all the same, with its note
        limit = max(room, cap // 2, 80)  # so that a very small cap leaves its number and short lines
        if len(lines[0]) >= limit:
            what.append(f"line {number(0)} is cut")
            lines[0] = f"{lines[0][: max(limit - 7, 0)]} [cut]"
        n = 1
    unprinted(source.body + sum(len(line) + 1 for line in lines[:n]), source.end)  # only a cut first line is longer
    if lines and shown(lines[0]) == lines[0]:  # the cut can take the replaced characters
        CALL.replaced.pop(source.body, None)
    # What is in this block is above, or in the lines of it that are named to read next.
    seen = {path: list(spans) for path, spans in done.items()}
    mine = seen.setdefault(normalized(source.path), [])
    if not source.listing:
        for a, b in lines_of(source._replace(excerpt=True), "".join(f"{line}\n" for line in lines[:n])):
            add_span(mine, a, b)
    unread = [binary_lines(s.path, s.first, s.last) for s in others if s.binary]
    rest: list[tuple[str, str]] = []  # of this source
    if n < count and source.listing:
        # A line of the list starts with the lines of its definition: the next call reads from the first left out.
        at_line = re.match(r"\d+", lines[n])
        what.append("the list of definitions is cut")
        rest = [(source.path, f"{at_line[0] if at_line else source.first}-{source.last}")]
        add_span(mine, int(at_line[0]) if at_line else source.first, source.last)
    elif n < count:
        head = headed(head, source, number(n - 1))
        what.append(f"cut after line {number(n - 1)}")
        # A plain range prints every line, so it starts at the first one that is not printed here.
        shown_lines = [line.partition(":")[0] for line in lines[:n]]
        missed = next((i for i, at in enumerate(shown_lines) if at != str(source.first + i)), n)
        if source.dropped and not source.excerpt:  # a comment left out is not a line to read next
            missed = number(n - 1) + 1 - source.first
        if source.binary:
            unread.insert(0, binary_lines(source.path, source.first + missed, source.last))
        else:
            left = without(source.first + missed, source.last, mine)
            rest = [(source.path, f"{a}-{b}") for a, b in left]
            add_span(mine, source.first + missed, source.last)
    what += unread
    after = max(n, count + 1)  # past the lines of the file and the line that heads a list of members
    if len(lines) > after:  # only such a list goes on there
        end = lines[count].partition(" runs to line ")[2].partition(",")[0]  # the class's last line, see around()
        whole = next_call([(source.path, f"{source.first}-{end}")])
        what.append(f"lines of the list of members left out: {len(lines) - after}, of the class {whole}")
    if refs := rest + refs_of(others, seen):
        what.append(f"not printed, read next: {some_of_next_call(refs, naming_room(cap))}")
    said = "; ".join([over_limit(cap), *what]) + "\n" if what else ""
    return head + "".join(f"{line}\n" for line in lines[:n]), notes + said


def first_kept(sources: list[Source], i: int, room: int) -> tuple:
    """The rank of sources[i]: that of a block which holds lines given by number when it holds some and fits in `room`
    with all the other such lines, so that the one block answers both.
    """
    source = sources[i]
    if source.rank == (0,) or source.excerpt:
        return source.rank
    numbered = [s for s in sources if s.rank == (0,)]
    inside = [s for s in numbered if s.path == source.path and source.first <= s.first and s.last <= source.last]
    others = sum(s.end - s.start for s in numbered if s not in inside)
    return (0,) if inside and source.end - source.start + others <= room else source.rank


def capped(text: str, sources: list[Source], cap: int, over: int = 0, *, asked: bool = False) -> str:
    """`text`, the output of a call, in at most `cap` characters: its messages, and each of its `sources` that fits
    whole in the room they leave, in their order. The first source that crosses `cap` is still printed whole when the
    output then has at most `over` characters, and no source follows it. What is said of the others follows, and a
    last line names them. When none fits, the first is cut. replaced_note() is of the lines that are printed.
    With `asked`, the lines of CALL.wanted that no source prints are printed after the sources. These take no room from
    a source that fits whole: they get what the others leave of `over`, at most seven eighths of `cap`, and those
    that do not fit are named to read next. A source that is cut leaves them their room.
    """
    starts = sorted(CALL.replaced)

    def replaced_in(a: int, b: int) -> list[int]:
        return starts[bisect_left(starts, a) : bisect_left(starts, b)]

    def windows(done: dict, most: int, first: bool) -> tuple[str, dict[str, list[tuple[int, int]]]]:
        if not asked:
            return "", {}
        missing = [w for w in CALL.wanted if not in_spans(done.get(normalized(w.shown), []), w.line)]
        return asked_windows(missing, done, cap, notes_of(sources), most, first=first) if missing else ("", {})

    keys = [(normalized(s.path), s.first, s.last) for s in sources]
    paths = {s.start: key[0] for s, key in zip(sources, keys, strict=True)}
    # The lines of each block, and of each part of one, are read once: this is asked for each block again.
    read: dict[tuple[int, int], list[tuple[int, int]]] = {}

    def runs_of(source: Source, block: str) -> list[tuple[int, int]]:
        if (source.start, len(block)) not in read:
            read[source.start, len(block)] = lines_of(source, block)
        return read[source.start, len(block)]

    def add_lines(done: dict, source: Source, block: str) -> None:
        spans = done.setdefault(paths[source.start], [])
        for a, b in runs_of(source, block):
            add_span(spans, a, b)

    def done_by(blocks: Iterable[tuple[Source, str]], also: dict) -> dict[str, list[tuple[int, int]]]:
        done: dict[str, list[tuple[int, int]]] = {}
        for path, spans in also.items():
            for a, b in spans:
                add_span(done.setdefault(path, []), a, b)
        for source, block in blocks:
            add_lines(done, source, block)
        return done

    def spared_to(s: Source) -> int:
        """The last line that other blocks must print, from its first on, so that `s` is left out: 0 for one that is
        never left out for that. A long class asked for by name goes with its header; asked for by a line, only with
        the whole class, as the list of its members says more than the header. A block asked for by number goes with
        its lines.
        """
        if not s.members:
            return s.last if s.rank == (0,) else 0
        if s.rank != (0,):
            return s.last
        end = re.search(r"^readdef: .* runs to line (\d+),", text[s.body : s.members], re.MULTILINE)
        return int(end[1]) if end else s.last

    def shown_elsewhere(printed: list[str]) -> set[int]:
        """The long classes whose header, and the blocks asked for by number whose lines, other blocks print."""
        runs_in: dict[str, list[tuple[int, int, int]]] = {}  # path -> first line, last line and source of each run
        for j, (o, block) in enumerate(zip(sources, printed, strict=True)):
            if block and not o.members:
                runs_in.setdefault(keys[j][0], []).extend((a, b, j) for a, b in runs_of(o, block))
        reached: dict[str, list[int]] = {}  # path -> the last line that the runs up to each one come to
        for path, of in runs_in.items():
            of.sort()
            reached[path] = list(itertools.accumulate((b for _, b, _ in of), max))
        found: set[int] = set()
        for i, s in enumerate(sources):
            if not (last := spared_to(s)):
                continue
            path = keys[i][0]
            of = runs_in.get(path, [])
            line = s.first  # the first one not found in another block
            for n in range(bisect_left(reached.get(path, []), s.first), len(of)):
                a, b, j = of[n]
                if a > line or line > last:
                    break
                if j != i and j not in found:
                    line = max(line, b + 1)
            if line > last:
                found.add(i)
        return found

    everything = [text[s.start : s.end] for s in sources]
    spared = shown_elsewhere(everything)
    shown_whole = [(s, "" if i in spared else b) for i, (s, b) in enumerate(zip(sources, everything, strict=True))]
    most = cap - cap // 8  # the most the lines around take
    extra_text = windows(done_by(shown_whole, {}), most, True)[0]
    if len(text) + len(extra_text) - sum(len(everything[i]) for i in spared) + len(replaced_note()) <= cap:
        for i in sorted(spared, reverse=True):
            for at in replaced_in(sources[i].start, sources[i].end):
                del CALL.replaced[at]
            text = text[: sources[i].start] + text[sources[i].end :]
        at = OTHER_HEADING.search(text)
        at = at.start() if at and extra_text else len(text)
        return text[:at] + extra_text + text[at:] + replaced_note()
    extra = max(over - cap, 0)
    # path -> the runs of its printed lines with replaced characters, and how many lines these are
    noted: dict[str, tuple[list, int]] = {}
    ends = [0, *(s.end for s in sources)]
    messages = [text[a:b] for a, b in zip(ends, [*(s.start for s in sources), len(text)], strict=True)]
    # The sources get at least half, and a very small cap still shows the first messages.
    least = max(cap // 2, 500)
    messages, rest = shortened(messages, ends, max(cap - sum(s.end - s.start for s in sources), least), cap, noted)
    room = cap - sum(map(len, messages)) - len(rest) - sum(len(note_of(path, *of)) for path, of in noted.items())
    # The blocks asked for by a line alone, each with its lines: one that is cut before them is not printed, the lines
    # around them say more.
    only_line: dict[tuple, list[int]] = {}
    if asked:
        for w in CALL.wanted:
            only_line.setdefault((normalized(w.shown), w.first, w.last), []).append(w.line)
        for key in [*CALL.asked_ranges, *CALL.named_too]:
            only_line.pop(key, None)
    printed = [""] * len(sources)
    left: list[Source] = []
    whole: list[tuple[Source, str]] = []  # those printed, each with what is printed of it
    # Their lines, and those of the ones that are no list of members.
    whole_done: dict[str, list[tuple[int, int]]] = {}
    code_done: dict[str, list[tuple[int, int]]] = {}

    def with_block(source: Source, block: str) -> dict[str, list[tuple[int, int]]]:
        """`whole_done` with the lines of `block` too."""
        path = paths[source.start]
        seen = {**whole_done, path: list(whole_done.get(path, []))}
        add_lines(seen, source, block)
        return seen

    def keep(source: Source, block: str) -> None:
        whole.append((source, block))
        add_lines(whole_done, source, block)
        if not source.members:
            add_lines(code_done, source, block)

    short = False  # a block that was asked for is left out: then no guess takes its room
    crossed = False  # a source was printed past `cap`: nothing follows it
    # The size and the length of the name of a block that did not fit since one was last printed: one as large with a
    # name no longer does not fit either, so not_printed(), which goes through all that is left, is not built for it.
    refused: tuple[int, int] | None = None
    # What was asked first takes the room first, see print_blocks(); of a range that goes on to the end of a
    # definition, only the lines asked for. The output keeps the order of `sources`.
    order = sorted(range(len(sources)), key=lambda i: (first_kept(sources, i, room), bool(sources[i].members)))
    firsts = [s._replace(last=s.upto) if s.upto else s for s in sources]
    past: dict[int, Source] = {}  # index -> the lines of such a source past those asked, while not printed
    for at, i in enumerate(order):
        source = sources[i]
        to = spared_to(source)
        if to and not without(source.first, to, code_done.get(keys[i][0], [])):
            continue
        lines_end = source.core if source.upto else source.end
        ats = replaced_in(source.body, lines_end)
        if source.upto:
            ats += replaced_in(source.after, source.end)
        cost, added = note_growth(noted, ats)
        size = source.end - source.start - (source.after - source.core if source.upto else 0) + cost
        named = len(source.path) + len(str(source.last))
        may_fit = not (crossed or (short and source.guess) or size > room + extra)
        if may_fit and refused and size >= refused[0] and named <= refused[1]:
            may_fit = bool(source.binary or source.above or source.below)  # said in other words than the refused one
        fits = over_cap = False
        if may_fit:
            later = [*left, *past.values(), *(sources[j] for j in order[at + 1 :])]
            if source.upto:
                later.append(source._replace(first=source.upto + 1, upto=0))
            seen = with_block(firsts[i], text[source.start : source.end])
            needed = size + len(not_printed(cap, later, seen))
            over_cap = needed > room
            fits = not over_cap or (room > 0 and needed <= room + extra and not source.guess)
        if fits:
            if source.upto:
                part = text[source.start : source.core] + text[source.after : source.end]
                printed[i] = headed(part, source, source.upto)
                past[i] = source._replace(first=source.upto + 1, upto=0)
                keep(firsts[i], printed[i])
            else:
                printed[i] = text[source.start : source.end]
                keep(source, printed[i])
            room -= size
            note_added(noted, added)
            crossed = over_cap
            refused = None
        else:
            left.append(source)
            short = short or not source.guess
            if may_fit and not source.guess:
                refused = (size, named)
    # Then the ends of the definitions, as far as there is room.
    for i in [i for i in order if i in past]:
        source = sources[i]
        cost, added = note_growth(noted, replaced_in(source.core, source.after))
        size = source.after - source.core + cost
        others = [*left, *(rest for j, rest in past.items() if j != i)]
        mine = text[source.start : source.end]
        seen = with_block(source, mine)  # it has the lines of the part that is printed
        needed = size + len(not_printed(cap, others, seen))
        if needed <= room or (not crossed and room > 0 and needed <= room + extra):
            crossed = crossed or needed > room
            printed[i] = text[source.start : source.end]
            whole[next(n for n, w in enumerate(whole) if w[0] is firsts[i])] = source, mine
            add_lines(whole_done, source, mine)
            del past[i]
            room -= size
            note_added(noted, added)
    left += past.values()
    shown_there = shown_elsewhere(printed)
    for i in shown_there:  # one that was printed before the block that prints its lines
        if printed[i]:
            whole.remove((sources[i], printed[i]))
            printed[i] = ""
    left = [s for s in left if s not in [sources[i] for i in shown_there]]
    # A block too long for the room is printed in part when the others leave the output nearly empty, seven eighths of
    # the limit unused: the one of the highest rank.
    unprinted_ones = [
        i for i in order if not printed[i] and i not in shown_there and (not sources[i].guess or not any(printed))
    ]
    first = None
    if unprinted_ones and (not any(printed) or room >= cap - cap // 8):
        first = unprinted_ones[0]
    extra_text, covered, taken = "", {}, 0  # `taken`: what the cut block leaves for the lines around
    if first is not None:
        unshown = [past.get(i, sources[i]) for i in order if i != first and (not printed[i] or i in past)]
        for turn in range(4):
            if turn == 3:
                taken = most
            # A first cut tells which lines the block has, so that no window repeats them.
            replaced, counted = dict(CALL.replaced), {path: (list(spans), n) for path, (spans, n) in noted.items()}
            done = done_by(whole, {})
            tentative = cut_source(text, sources[first], unshown, cap, room - taken, noted=counted, done=done)[0]
            CALL.replaced = replaced
            cut_to = lines_of(sources[first], tentative)
            if not all(in_spans(cut_to, line) for line in only_line.get(keys[first], [])):
                first = None
                break
            extra_text, covered = windows(done_by([*whole, (sources[first], tentative)], {}), most, False)
            if len(extra_text) <= taken:
                break
            taken = len(extra_text)
    if first is None:
        used = cap - room + len(not_printed(cap, left, done_by(whole, {})))
        around_most = min(most, over - used)
        before = sum(map(len, messages)) + sum(map(len, printed)) + len(replaced_note()) + len(rest)
        while True:
            extra_text, covered = windows(done_by(whole, {}), around_most, not any(printed))
            said = not_printed(cap, left, done_by(whole, covered))
            # The lines to read next grow when lines around are taken out of their ranges: then these get less.
            excess = before + len(extra_text) + len(said) - max(over, cap)
            if excess <= 0 or around_most <= 0:
                break
            around_most = max(around_most - excess, 0)
        # No room under 29,000 for a line about the lines asked for and one about the ranges.
        if excess > 0 and over > cap and any(printed):
            extra_text, covered = "", {}
            wanted = CALL.wanted if asked else ()  # 150: the words of the line, and "and N more"
            said = not_printed(cap, left, done_by(whole, {}), wanted, max(over, cap) - before - 150)
        elif excess > 0:  # the ranges in one piece are shorter than around many lines that are named beside them
            said = min(said, not_printed(cap, left, done_by(whole, {})), key=len)
    else:
        done = done_by(whole, covered)
        printed[first], said = cut_source(text, sources[first], unshown, cap, room - taken, noted=noted, done=done)
    for i, (source, block) in enumerate(zip(sources, printed, strict=True)):
        if not block:  # not unprinted(), which goes through all of CALL.replaced, here for each source
            for at in replaced_in(source.start, source.end):
                del CALL.replaced[at]
        elif i in past:
            for at in replaced_in(source.core, source.after):
                del CALL.replaced[at]
    output = "".join(a + b for a, b in zip(messages, [*printed, ""], strict=True))
    # The note first: the next call stays the last line.
    at = OTHER_HEADING.search(output)  # the lines around stand with the definitions, not under another heading
    at = at.start() if at and extra_text else len(output)
    return output[:at] + extra_text + output[at:] + replaced_note() + rest + said


def asked_windows(
    missing: list[Wanted], done: dict, cap: int, said: list[str], most: int, *, first: bool
) -> tuple[str, dict[str, list[tuple[int, int]]]]:
    """The lines around each of `missing` that no run of `done` has, and the runs of each file that this prints or
    names. At most AROUND lines on each side, fewer when all of them do not fit in `most` characters, and those that
    still do not fit are named to read next; with `first`, nothing else is printed, so the first is printed whatever
    its size. What `said` has is not said again.
    """
    spans = []
    for w in missing:
        real = normalized(w.shown)
        a, b = max(w.line - AROUND, w.first), min(w.line + AROUND, w.last, len(w.lines))
        spans += [(real, w, x, y) for x, y in without(a, b, done.get(real, [])) if x <= w.line <= y]

    def row(w: Wanted, n: int, most: int) -> str:
        t = w.lines[n - 1].removesuffix(chr(13))
        return f"{n}:{t[:most]} [cut]\n" if len(t) > most else f"{n}:{t}\n"

    def blocks(spans: list, most: int = sys.maxsize) -> list[tuple[str, list[Wanted], int, int, str]]:
        """Each window of `spans`, joined where they touch: real path, its lines asked for, first, last, text."""
        merged: list[list] = []
        for real, w, a, b in sorted(spans, key=lambda s: (s[0], s[2])):
            if merged and merged[-1][0] == real and a <= merged[-1][3] + 1:
                merged[-1][1].append(w)
                merged[-1][3] = max(merged[-1][3], b)
            else:
                merged.append([real, [w], a, b])
        made, told = [], set()
        for real, of, a, b in merged:
            w = of[0]
            rows = [n for n in range(a, b + 1) if n not in w.left_out]
            asked = {x.line for x in of}
            block = f"== {as_argument(w.shown)}:{a}-{b}\n" + "".join(
                row(w, n, most if n in asked else CUT) for n in rows
            )
            for x in of:
                if (
                    x.told
                    and x.told not in said
                    and (a > x.first or b < x.last)
                    and (real, x.first, x.last) not in told
                ):
                    told.add((real, x.first, x.last))
                    block += f"{x.told}\n"
            if replaced := [n for n in rows if shown(w.lines[n - 1]) != w.lines[n - 1]]:
                block += note_of(w.shown, line_spans(replaced))
            made.append((real, of, a, b, block))
        return made

    made = blocks(spans)
    width = sys.maxsize  # the most of a line asked for that is printed
    # Long lines: then each side of each window gets a share of the limit, the line itself none.
    if sum(len(block) for *_, block in made) > most:
        # Lines near one another share a window.
        groups = sum(
            len(line_spans(w.line for real, w, _, _ in spans if real == path)) for path in {s[0] for s in spans}
        )
        room = most * 3 // 7 // groups
        spans = [(real, w, *near_by(w.lines, w.line, a, b, room)) for real, w, a, b in spans]
        made = blocks(spans)
        # Last, the lines asked for.
        if sum(len(block) for *_, block in made) > most:
            width = max(room, CUT)
            made = blocks(spans, width)
    out, covered, left = "", {}, []
    if sum(len(block) for *_, block in made) > most:  # the line that names the others takes room too
        refs = [(of[0].shown, f"{x.line}") for _, of, *_ in made for x in of]
        most -= len(some_of_next_call(refs, naming_room(cap))) + 60
    around = {id(w): (real, w, a, b) for real, w, a, b in spans}
    for real, of, a, b, block in made:
        parts = [(real, of, a, b, block)]
        room = most - len(out)
        if len(block) > room and (room > len(row(of[0], of[0].line, CUT)) or (first and not out)):
            for near in (AROUND // 2, AROUND // 8, 2, 0):  # fewer lines around, before the lines are only named
                parts = blocks(
                    [
                        (r, w, max(x, w.line - near), min(y, w.line + near))
                        for r, w, x, y in (around[id(w)] for w in of)
                    ],
                    width,
                )
                if sum(len(part[-1]) for part in parts) <= room:
                    break
        if sum(len(part[-1]) for part in parts) > room and (out or not first):
            left += [(of[0].shown, f"{x.line}") for x in of]
            for x in of:
                add_span(covered.setdefault(real, []), x.line, x.line)  # the others are not said here
        else:
            for *_, x, y, part in parts:
                add_span(covered.setdefault(real, []), x, y)
                out += part
    if left:
        calls = some_of_next_call(left, naming_room(cap))
        out += f"{over_limit(cap)}; not printed, read next: {calls}\n"
    return out, covered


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


def look_in_files(
    scoped: dict[str, list[str]],
    *,
    near: bool,
    blocks: dict[tuple[str, int, int], bool],
    tails: dict[tuple[str, int, int], list[str]],
    missing: list[str],
    spelled: dict[tuple[str, int, int], tuple[str, int, int]],
    doubt: set[tuple[str, int, int]],
    labels: dict[tuple[str, int, int], tuple[tuple[str, ...], bool]],
    unfound: set[str],
) -> bool | None:
    """lookup() of the names of each FILE:NAME in its file alone, added to what the other arguments gave; `spelled`
    has the block that stands for a real file's lines, and `unfound` gets the real path of each file in which a name
    was not found. Whether a search failed, None when ast-grep does.
    """
    failed = False
    for file, names in scoped.items():
        # In another file a `#` starts a name, as of a JavaScript private method.
        headings = [name for name in names if name.startswith("#") and file.lower().endswith(MARKDOWN)]
        looked_up = lookup([name for name in names if name not in headings], headings, [file], [file], near=near)
        if looked_up is None:
            return None
        more, more_tails, more_missing, more_failed, more_doubt, more_labels, *_ = looked_up
        for (path, a, b), source in more.items():
            key = spelled.setdefault((os.path.realpath(path), a, b), (path, a, b))
            asked = key in blocks and not labels.get(key, ("", False))[1]
            blocks[key] = blocks.get(key, False) or source
            if tail := more_tails.get((path, a, b)):
                tails[key] = list(dict.fromkeys(tails.get(key, []) + tail))
            label, guess = more_labels.get((path, a, b), ((), False))
            if label:
                earlier = labels.get(key, ((), False))[0]
                labels[key] = (*earlier, *(one for one in label if one not in earlier)), guess and not asked
            elif key in labels:  # asked for here
                labels[key] = labels[key][0], False
        missing += [line.replace("not found: ", f"not found: {said_path(file)}:", 1) for line in more_missing]
        failed |= more_failed
        if more_missing or not more:
            unfound.add(os.path.realpath(file))
        doubt |= more_doubt
    return failed


def asked_places(argv: list[str]) -> dict[str, int]:
    """Each argument, and each name in it, -> its position among `argv`, as it stands first."""
    places: dict[str, int] = {}
    for at, arg in enumerate(argv):
        for word in (arg, *re.split(r"[,\s]+|(?<!:):(?!:)", arg)):
            places.setdefault(word, at)
            if name := called_name(word):
                places.setdefault(name, at)
    return places


# Plug-ins: languages that a file describes. READDEF_LANGUAGES, and nothing else, says where: the absolute path of a
# TOML file or of a folder of them. Nothing of the searched repository is looked at, as a plug-in can name a grammar
# library, which is native code. A file is data, see docs/languages.md. One that cannot be used is left out and said
# in PLUGIN_ERRORS; without the variable this costs one environment lookup.

Plugin = namedtuple(
    "Plugin",
    "suffixes library symbol expando_char by_name definitions definitions_preceded_by variables "
    "variables_preceded_by calls",
)
PLUGINS: dict[str, Plugin] = {}
# The line of each plug-in that is not used, with the suffixes its file names: None when they cannot be read.
PLUGIN_ERRORS: list[tuple[str, frozenset[str] | None]] = []
# Per plug-in language: the pattern that captures the name node; the words its header starts with and what ends it;
# by suffix, the words before the name of a definition that names what the whole file is.
CAPTURE: dict[str, str] = {}
HEADERS: dict[str, tuple[re.Pattern[str], tuple[tuple[str, bool], ...]]] = {}
FILE_PATTERN: dict[str, re.Pattern[str]] = {}
# The languages ast-grep has and readdef does not read: a plug-in of one of these names needs no grammar.
BUNDLED = frozenset("csharp dart elixir haskell hcl lua nix php ruby scala solidity swift zig".split())  # noqa: SIM905
# The character that ast-grep 0.51 also reads as `$` in those, where it has one.
EXPANDO = {**dict.fromkeys("csharp elixir haskell hcl php ruby swift".split(), "µ"), "nix": "_", "zig": "_"}  # noqa: SIM905
# Every name that ast-grep 0.51 takes as a language, its aliases too: no grammar of a plug-in may take one.
AST_GREP = BUNDLED | frozenset(
    "bash c cc cpp cxx cs css ex go golang hs html java javascript js jsx json kotlin kt md markdown py python rb rs "  # noqa: SIM905
    "rust sol ts tsx typescript yaml yml".split()
)
# How deep a rule fragment may nest: writing and reading it recurses.
NESTING_LIMIT = 32
TOML_TYPES: dict[object, str] = {str: "a string", list: "an array", dict: "a table", bool: "true or false"}
TOML_TYPES[str, dict] = "a string or a table"
# The keys of a rule fragment, with the types of their values.
FRAGMENT_KEYS = {
    "kind": str,
    "field": str,
    "pattern": str,
    "regex": str,
    "matches": str,
    "any": list,
    "all": list,
    "has": dict,
    "inside": dict,
    "precedes": dict,
    "follows": dict,
    "not": dict,
    "stopBy": (str, dict),
}


def fragment(value: object) -> str:
    """A rule fragment of a plug-in as flow YAML. A string is written as a JSON string, which YAML reads as it is, so
    that no text of the file can end its own rule; load_plugin() has checked the keys and the shapes.
    """
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k}: {fragment(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(fragment(v) for v in value) + "]"
    return json.dumps(value)


def preceded(alts: list[str], spec: tuple[str, tuple[str, ...], str | None]) -> str:
    """What matches a node of `spec`'s kind before one of `alts`, with only its `between` kinds in between: a
    definition that starts at an annotation on a line of its own. A node whose text `spec`'s last part, a regex,
    matches is not that start.
    """
    kind, between, skip = spec
    stop = ", ".join(f"{{kind: {k}}}" for k in between)
    unless = f", not: {fragment({'regex': skip})}" if skip else ""
    return f"{{kind: {kind}{unless}, precedes: {{any: [{', '.join(alts)}], stopBy: {{not: {{any: [{stop}]}}}}}}}}"


class PluginError(Exception):
    """Why a plug-in file cannot be used: the field and the reason."""


def taken(table: dict, field: str, key: str, kind: type, default: object = None):
    """`table[key]`, of type `kind`, or `default`; `table` loses the key, so that what is left over is unknown."""
    value = table.pop(key, default)
    if value is not default and not isinstance(value, kind):
        raise PluginError(f"{field}{key}: not {TOML_TYPES[kind]}")
    return value


def identifiers(value: list, field: str) -> tuple[str, ...]:
    """`value` when it is a list of node kinds, which are written into a rule as they are."""
    if not all(isinstance(kind, str) and re.fullmatch(r"\w+", kind) for kind in value):
        raise PluginError(f"{field}: not a list of node kinds")
    return tuple(value)


def check_fragment(value: object, field: str, expando: str, depth: int = 0) -> bool:
    """Refuse what is no rule fragment. True when every match of `value` holds the wanted name: a match without one
    cannot be read.
    """
    if depth > NESTING_LIMIT:
        raise PluginError(f"{field}: nested deeper than {NESTING_LIMIT}")
    if not isinstance(value, dict):
        raise PluginError(f"{field}: not a rule fragment, a table")
    named = False
    for key, item in value.items():
        if key not in FRAGMENT_KEYS:
            raise PluginError(f"{field}: unknown fragment key: {key!r}")
        if not isinstance(item, FRAGMENT_KEYS[key]):
            raise PluginError(f"{field}: {key}: not {TOML_TYPES[FRAGMENT_KEYS[key]]}")
        if key == "pattern":
            # ast-grep reads the language's expando character as `$`, so that spelling counts too.
            marks = "$" + re.escape(expando)
            if own := re.search(rf"(?<![A-Za-z0-9{marks}])[{marks}]+[NSF](?![A-Za-z0-9_])", item):
                raise PluginError(f"{field}: pattern: {own[0]!r} is a variable of readdef's own; use another name")
        if key == "matches":
            if item != "nm":
                raise PluginError(f'{field}: matches takes "nm", the wanted name, alone')
            named = True
        if key == "stopBy" and isinstance(item, str) and item not in ("end", "neighbor"):
            raise PluginError(f'{field}: stopBy: "end", "neighbor" or a rule')
        if isinstance(item, list):  # any needs the name in each of its rules, all in one
            found = [check_fragment(rule, field, expando, depth + 1) for rule in item]
            named |= bool(found) and (all(found) if key == "any" else any(found))
        elif isinstance(item, dict):
            found = check_fragment(item, field, expando, depth + 1)
            named |= found and key not in ("not", "stopBy")
    return named


def check_fragments(values: list, field: str, expando: str) -> None:
    for value in values:
        if not check_fragment(value, field, expando):
            raise PluginError(f'{field}: a fragment needs matches = "nm", the wanted name, outside "not"')


def compiled(value: str, field: str) -> re.Pattern[str]:
    import warnings  # noqa: PLC0415 - only with a plug-in

    try:
        with warnings.catch_warnings():  # as of "[[a]", which Python may read as a nested set one day
            warnings.simplefilter("ignore")
            return re.compile(value)
    except (re.error, OverflowError, RecursionError) as e:
        raise PluginError(f"{field}: not a regular expression: {e}") from None


def preceded_by(table: dict, field: str) -> tuple[str, tuple[str, ...], str | None] | None:
    spec = taken(table, field, "preceded_by", dict)
    if spec is None:
        return None
    skip = taken(spec, f"{field}preceded_by.", "except", str)
    if skip == "":
        raise PluginError(f"{field}preceded_by.except: empty; leave it out to skip no node")
    if set(spec) != {"kind", "between"} or not isinstance(spec["between"], list):
        raise PluginError(f"{field}preceded_by: a table of kind, between and, if wanted, except")
    kind = identifiers([spec["kind"]], f"{field}preceded_by")[0]
    return kind, identifiers(spec["between"], f"{field}preceded_by"), skip


def load_plugin(path: str) -> None:
    """Read the plug-in file `path` and add its language to the tables of the built-in ones; raises PluginError,
    OSError or ValueError, and then nothing is added.
    """
    global PATH_SUFFIXES, UNREAD, WALKED  # noqa: PLW0603 - the sets of suffixes grow while the module is read
    import tomllib  # noqa: PLC0415 - only with a plug-in

    with open(path, "rb") as f:
        data = tomllib.load(f)
    if type(version := data.pop("format", None)) is not int or version != 1:
        raise PluginError(f"format: 1 is read, not {version!r}")
    name = taken(data, "", "name", str, "")
    # The name is written into YAML as it is, which reads these three as no string.
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or name in EXTENSIONS or name in ("null", "true", "false"):
        raise PluginError(f"name: not a new language name: {name!r}")
    suffixes = taken(data, "", "suffixes", list, [])
    if not suffixes or not all(isinstance(s, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+_-]*", s) for s in suffixes):
        raise PluginError("suffixes: not a list of suffixes")
    if clash := next((s for s in suffixes if s in WALKED or f".{s.lower()}" in MARKDOWN), None):
        raise PluginError(f"suffixes: .{clash} is read already")
    taken(data, "", "description", str, "")
    function_word = taken(data, "", "function_word", str, "")
    if function_word and not re.fullmatch(r"\w+", function_word):
        raise PluginError("function_word: not a word")

    library = symbol = expando_char = ""
    capture = "$N"
    grammar = taken(data, "", "grammar", dict)
    if grammar is None:
        if name not in AST_GREP:
            raise PluginError(f"grammar: needed, as ast-grep has no language {name}")
        if name not in BUNDLED:
            raise PluginError(f"name: without a grammar, one of {', '.join(sorted(BUNDLED))}")
    else:
        if name in AST_GREP:
            raise PluginError(f"name: ast-grep has a language {name} already")
        library = taken(grammar, "grammar.", "library", str, "")
        if not library:
            raise PluginError("grammar.library: missing")
        library = os.path.join(os.path.dirname(path), library)
        if not os.path.isfile(library):
            raise PluginError(f"grammar.library: no such file: {library!r}")
        symbol = taken(grammar, "grammar.", "symbol", str, "")
        if symbol and not re.fullmatch(r"\w+", symbol):
            raise PluginError("grammar.symbol: not a function name")
        expando_char = taken(grammar, "grammar.", "expando_char", str, "")
        if len(expando_char) > 1:
            raise PluginError("grammar.expando_char: not one character")
        capture = taken(grammar, "grammar.", "capture", str, "$N")
        if capture not in ("$N", "$$N"):
            raise PluginError('grammar.capture: "$N" or "$$N"')

    expando = expando_char or EXPANDO.get(name, "")
    definitions = taken(data, "", "definitions", dict, {})
    by_name = identifiers(taken(definitions, "definitions.", "by_name", list, []), "definitions.by_name")
    extra = taken(definitions, "definitions.", "extra", list, [])
    check_fragments(extra, "definitions.extra", expando)
    definitions_preceded_by = preceded_by(definitions, "definitions.")
    if not by_name and not extra:
        raise PluginError("definitions: by_name or extra is needed")
    variables = taken(data, "", "variables", dict, {})
    values = taken(variables, "variables.", "extra", list, [])
    check_fragments(values, "variables.extra", expando)
    variables_preceded_by = preceded_by(variables, "variables.")
    calls = taken(data, "", "calls", dict, {})
    called = taken(calls, "calls.", "extra", list, [])
    check_fragments(called, "calls.extra", expando)

    header = None
    head = taken(data, "", "header", dict, {})
    if head:
        if (style := taken(head, "header.", "style", str, "colon")) != "colon":
            raise PluginError(f'header.style: "colon" is the one style, not {style!r}')
        words = taken(head, "header.", "words", str, "")
        cut_at = taken(head, "header.", "cut_at", dict, {":": True})
        if not words or not all(len(k) == 1 and isinstance(v, bool) for k, v in cut_at.items()):
            raise PluginError("header: words and cut_at, a table of characters to true or false")
        header = compiled(words, "header.words"), tuple(cut_at.items())

    comments = taken(data, "", "comments", dict, {})
    alias = taken(comments, "comments.", "alias", str, "")
    if alias and alias not in COMMENTS:
        raise PluginError(f"comments.alias: one of {', '.join(sorted(COMMENTS))}")
    indented = taken(comments, "comments.", "indent_rule", bool, False)
    marker = taken(comments, "comments.", "line_comment", str, "")
    kinds = identifiers(taken(comments, "comments.", "kinds", list, []), "comments.kinds")

    containers_table = taken(data, "", "containers", dict, {})
    file_pattern = taken(containers_table, "containers.", "file_pattern", str, "")
    pattern = compiled(file_pattern, "containers.file_pattern") if file_pattern else None

    for field, table in (
        ("", data),
        ("grammar.", grammar or {}),
        ("definitions.", definitions),
        ("variables.", variables),
        ("calls.", calls),
        ("header.", head),
        ("comments.", comments),
        ("containers.", containers_table),
    ):
        if table:
            raise PluginError(f"{field}{next(iter(table))!r}: unknown field")

    # All of it is sound: the language joins the built-in ones.
    PLUGINS[name] = Plugin(
        tuple(suffixes),
        library,
        symbol,
        expando_char,
        by_name,
        tuple(extra),
        definitions_preceded_by,
        tuple(values),
        variables_preceded_by,
        tuple(called),
    )
    EXTENSIONS[name] = " ".join(suffixes)
    CAPTURE[name] = capture
    EVERY_NAME[name] = PLUGIN_NAME
    if function_word:
        FUNCTION_WORDS[name] = function_word
    if alias:
        COMMENTS[name] = COMMENTS[alias]
    else:  # the line comment alone, outside quoted strings; without one, no comment
        comment = rf"(?P<comment>{re.escape(marker)}[^\n]*)" if marker else "(?P<comment>(?!))"  # the group is read
        starts = f"[{re.escape(marker[:1])}\"']"
        COMMENTS[name] = one_of(starts, QUOTED, r"'(?:\\.|[^'\\\n])*'?", comment)
    if not alias:
        PARSED_COMMENTS.add(name)
    if indented:
        INDENT_COMMENT.add(name)
    if kinds:
        COMMENT_KINDS[name] = kinds
    if header:
        HEADERS[name] = header
    if pattern:
        FILE_PATTERN.update(dict.fromkeys(suffixes, pattern))
    PATH_SUFFIXES = PATH_SUFFIXES | frozenset(suffixes)
    WALKED = WALKED | frozenset(suffixes)
    UNREAD = UNREAD - frozenset(suffixes)


def load_plugins(where: str) -> None:
    """The plug-ins at `where`, the value of READDEF_LANGUAGES: a file, or the *.toml files of a folder by name."""
    if not os.path.isabs(where) or not os.path.exists(where):
        PLUGIN_ERRORS.append((f"readdef: READDEF_LANGUAGES is not an absolute, existing path: {where!r}", None))
        return
    try:
        files = sorted(os.listdir(where)) if os.path.isdir(where) else None
    except OSError as e:
        PLUGIN_ERRORS.append((f"readdef: READDEF_LANGUAGES: {where}: {e.strerror or e}", None))
        return
    for path in [where] if files is None else [os.path.join(where, f) for f in files if f.endswith(".toml")]:
        try:
            load_plugin(path)
        except (PluginError, OSError, ValueError, RecursionError) as e:
            line = f"readdef: plug-in {path}: {getattr(e, 'strerror', None) or e}"
            PLUGIN_ERRORS.append((line, declared_suffixes(path)))


def declared_suffixes(path: str) -> frozenset[str] | None:
    """The suffixes that the refused plug-in file `path` names, None when they cannot be read."""
    import tomllib  # noqa: PLC0415 - only with a plug-in

    try:
        with open(path, "rb") as f:
            found = tomllib.load(f).get("suffixes")
    except (OSError, ValueError, RecursionError):
        return None
    if not found or not isinstance(found, list) or not all(isinstance(suffix, str) for suffix in found):
        return None
    return frozenset(found)


def would_search(argv: list[str], suffixes: frozenset[str] | None) -> bool:
    """Whether the call `argv` would have searched a file of a plug-in that is not used, which has `suffixes`: it
    searches a folder, the current one when it names no file, or it names such a file. With unknown suffixes, any
    file of a type readdef does not read counts.
    """
    if suffixes is not None and not (suffixes := suffixes - WALKED):
        return False
    if not argv or argv[0] in ("-h", "--help", "--version", "--agents"):
        return False
    texts, named = pattern_words(argv), False
    for i, arg in enumerate(argv):
        if i in texts or arg.startswith("-"):
            continue
        path = arg if os.path.exists(arg) else arg.rsplit(":", 1)[0]  # FILE:LINE or FILE:NAME
        globbed = not os.path.exists(path) and has_glob(path)
        for found in (expand_glob(path, with_folders=True) or []) if globbed else [path]:
            if os.path.isdir(found):
                return True
            if not os.path.isfile(found):
                continue
            named = True
            suffix = os.path.splitext(found)[1][1:]
            if suffixes is not None:
                if suffix in suffixes:
                    return True
            elif suffix and suffix not in WALKED and f".{suffix.lower()}" not in MARKDOWN:
                return True
    return not named


def plugin_lines(request: list[list[str]], *, calls: bool, code: int, printed: str, room: int) -> str:
    """What this call has to say about plug-ins, in about `room` characters: each that could not run, and each that
    is not used and would have been searched. A call that did not find all it was asked for names every one that is
    not used. `request` are the lists of arguments of the call; `calls`, whether it lists calls, which also looks for
    them outside the paths given.
    """
    failed = code or re.search(r"^readdef: not found", printed, re.M)
    lines = [*CALL.broken.values(), *CALL.bad_comments.values()]
    asked = [*request, ["."]] if calls else request
    lines += [line for line, suffixes in PLUGIN_ERRORS if failed or any(would_search(argv, suffixes) for argv in asked)]
    out = "".join(f"{line}\n" for line in lines)
    if len(out) > room:
        # A long reason is cut, after the file and its start, before a whole line is left out.
        most = max(min(room - 61, 300), 40)
        lines = [line if len(line) <= most else f"{line[: most - 6]} [cut]" for line in lines]
        out = "".join(f"{line}\n" for line in lines)
    if len(out) > room:
        kept, size = 0, 60  # the line that says how many are left out
        while size + len(lines[kept]) + 1 <= room:
            size += len(lines[kept]) + 1
            kept += 1
        left = len(lines) - kept
        out = "".join(f"{line}\n" for line in lines[:kept])
        out += f"readdef: and {left} more {'lines' if left > 1 else 'line'} about plug-ins\n"
    return shown(out)


if os.environ.get("READDEF_LANGUAGES"):
    load_plugins(os.environ["READDEF_LANGUAGES"])


def main(argv: list[str]) -> int:
    near = "--near" in argv
    argv = [arg for arg in argv if arg != "--near"]  # before the rest is read, which depends on an argument's place
    of_file: dict[str, list[str]] = {}  # file -> the names of its FILE:NAMEs
    others: list[str] = []  # the lines for files among the names of a FILE:NAME
    called: dict[str, str] = {}  # a name asked for with its parameters -> as typed
    try:
        requests, headings, paths, locations, files, folders = arguments(argv, of_file, others, called)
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
        # Beside an argument that is not there, a folder is where that file was looked for: it is not printed whole.
        if here and (gone or not all(os.path.isfile(file) for file, _, _ in locations)):
            if any(os.path.isfile(file) for file, _, _ in locations):  # else the error is all there is to say
                print(f"readdef: not printed whole beside an argument that is not there: {' '.join(here)}")
            paths = [path for path in paths if path not in here]
            here = []
        lists = folder_lists(here)
        for path in here:
            name_paths([path])
            listed, errors = lists[path]
            if listed is not None:
                say_rg_errors(errors)  # what was left out of the list, as a folder that cannot be read
            if listed:
                locations += [(file, 1, 0) for file in source_first(listed)]
            elif listed is None:
                gone[path] = not_listed([path], errors)
            else:
                gone[path] = f"readdef: {path} is a folder with no files to print"
        paths = [path for path in paths if path not in here]
    unread = missing_path([location[0] for location in locations], file=True)
    for location in locations:
        if os.path.isdir(location[0]):
            unread[location[0]] = (
                f"readdef: {location[0]} is a folder: give a NAME to search it, or FILE:LINE of a file in it"
            )
    unread |= missing_path(list(of_file), file=True)
    for file, names in of_file.items():
        if has_glob(file) and not os.path.exists(file):
            both = f'"names": {json.dumps(names)}, "paths": [{json.dumps(file)}]'
            command = " ".join(quoted(word) for word in (*names, file))
            unread[file] = (
                f"readdef: a glob cannot stand before :NAME: {file}:{','.join(names)}; give one file, or the glob"
                f" apart: readdef {command} (MCP: {both})"
            )
    had_of_file = bool(of_file)
    of_file = {file: names for file, names in of_file.items() if file not in unread}
    left = [path for path in paths if path not in gone]
    nearby: list[str] = []
    if (requests or headings) and paths and not left:
        left = nearby = search_nearby(paths, gone)
    said = [*others, *gone.values(), *unread.values()]
    locations = [location for location in locations if location[0] not in unread]
    # Nothing is left to do, or every PATH for the names is wrong: they are not looked up in the current folder instead.
    nothing = said and not left and not of_file and (not locations or (paths and (requests or headings)))
    # A refused or missing FILE:NAME is no PATH: the plain names beside it are still looked up.
    if nothing and not (not paths and (requests or headings) and (others or had_of_file)):
        print("\n".join(said if others or had_of_file else said[:1]))
        return 2
    for line in said:
        print(line)
    paths = left or ["."]
    name_paths(paths)
    CALL.places = asked_places(argv)
    blocks: dict[tuple[str, int, int], bool] = {}
    tails: dict[tuple[str, int, int], list[str]] = {}
    missing: list[str] = []
    failed = False
    doubt: set[tuple[str, int, int]] = set()
    labels: dict[tuple[str, int, int], tuple[tuple[str, ...], bool]] = {}
    if requests or headings:
        # A heading spelled as NAME with parameters that no file has is asked for by that NAME. It is found out
        # before the lookup, which says each path it cannot search for a heading.
        signed = {
            heading: name
            for heading in headings
            if (name := called_name(heading)) and not has_heading(heading, left or ["."])
        }
        headings = [heading for heading in headings if heading not in signed]
        CALL.names_alone &= not locations
        requests = list(dict.fromkeys([*requests, *signed.values()]))
        called |= {name: heading for heading, name in signed.items()}
        # A folder named first with a name after it is looked up as a name too: a real definition wins, and only
        # when none is found does the folder stay the path that is searched, so `src parse` looks up parse under
        # src. The search therefore first runs without that folder, and again under it when its name is not found
        # there, which the output then says.
        # A folder that is searched only in place of a path that is not there was not given as one.
        given_folders = {} if nearby else folders
        scoped = {
            request: given_folders[request]
            for request in requests
            if request in given_folders and given_folders[request] in left
        }
        wide = [path for path in left if path not in set(scoped.values())]
        counted: dict[str, int] = {}
        lost: set[str] = set()
        look = functools.partial(
            lookup, near=near, file_of=files, folder_of=folders, definitions_of=counted, not_found=lost
        )
        looked_up = look(requests, headings, wide or ["."], wide)
        # `without` is lookup()'s last result: the requests with no definition found. When a folder named first is
        # among them, it stays the path that is searched, and the search runs again under it.
        narrowed = looked_up is not None and any(request in looked_up[7] for request in scoped)
        if narrowed:
            looked_up = look(requests, headings, paths, left)
        if looked_up is None:
            return 2
        blocks, tails, missing, failed, doubt, labels, fallen, without = looked_up
        for name, typed in called.items():
            if counted.get(name, 0) > 1:
                print(f"readdef: {shown(typed)}: read as the name {name}, which has {counted[name]} definitions")
        if narrowed:
            where = "searched only in it" if len(set(left)) == 1 else "searched in it and the other paths"
            for request in scoped:
                if request in without:
                    print(f"readdef: {said_path(request)} is a folder, not a definition: {where}")
        # A name not found prints the file or folder it names whole, when readdef does not parse the file's type.
        # A Named value is a name only: say how to get the file or folder that is called so.
        named = {name for arg in argv if isinstance(arg, Named) for name in (arg, *name_list(arg)[0])}
        for name in [n for n in dict.fromkeys([*requests, *headings]) if n in named & lost and os.path.lexists(n)]:
            missing.append(
                f"readdef: {shown(name)} is read as a name here; for the file or folder, give "
                f"{shown('./' + name)} in a call of its own"
            )
        lists = folder_lists([folders[request] for request in fallen if request in folders and not said])
        for request in fallen:
            if request in files:
                locations.append((files[request], 1, 0))
            elif request in folders:
                if said:  # as without a name: beside an argument that is not there a folder is not printed whole
                    print(f"readdef: not printed whole beside an argument that is not there: {folders[request]}")
                    continue
                listed, errors = lists[folders[request]]
                if listed is not None:
                    say_rg_errors(errors)
                if listed:
                    print(f"readdef: {said_path(request)} is a folder, not a definition: its files are printed whole")
                    locations += [(file, 1, 0) for file in source_first(listed)]
                elif listed is None:
                    missing.append(not_listed([folders[request]], errors))
                    failed = True
                else:
                    missing.append(f"readdef: {folders[request]} is a folder with no files to print")
    # One block once, also when two lookups, or a line and a name, reach its file under two spellings.
    spelled = {(os.path.realpath(path), a, b): (path, a, b) for path, a, b in blocks}
    unfound: set[str] = set()
    in_files = look_in_files(
        of_file,
        near=near,
        blocks=blocks,
        tails=tails,
        missing=missing,
        spelled=spelled,
        doubt=doubt,
        labels=labels,
        unfound=unfound,
    )
    if of_file and any(last == 0 for _, _, last in locations):
        # A path that only repeats the FILE of a FILE:NAME does not print that file whole, once all its names are
        # found. A file that a glob matches is printed as the glob asks.
        repeated = {os.path.realpath(file) for file in of_file} - unfound
        repeated -= {
            os.path.realpath(match)
            for arg in argv
            if has_glob(arg) and not isinstance(arg, Named) and not os.path.exists(arg)
            for match in expand_glob(arg) or []
        }
        locations = [spot for spot in locations if spot[2] != 0 or os.path.realpath(spot[0]) not in repeated]
    name_paths([*(file for file, _, _ in locations), *of_file], anew=False)
    located = locate(locations)
    if located is None or in_files is None:
        return 2
    failed |= in_files
    for (path, a, b), tail in located[0].items():
        key = spelled.setdefault((os.path.realpath(path), a, b), (path, a, b))
        if blocks.get(key):  # a name asks for it too
            CALL.named_too.add((normalized(rev_display(key[0])), a, b))
        blocks[key] = True
        tails[key] = list(dict.fromkeys(tails.get(key, []) + tail))  # both what the name and what the range say
        if key in labels:
            labels[key] = labels[key][0], False
    # Before the blocks: the end of a long output is what a caller cuts off.
    for line in missing + located[1]:
        print(line)
    # The files printed whole come in the order given, unless a name or heading is asked too: then the blocks come
    # in their own order and `given` stays empty, or a block of a file not in it would fail given.index().
    whole = any(last == 0 for _, _, last in locations) and not (requests or headings or of_file)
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
    # What a FILE:LINE or a range asks for is printed as those do, also when a name asks for it too.
    wanted = {spelled[os.path.realpath(path), a, b] for path, a, b in located[0]}
    # What a name asks for, as signatures; what is asked by its lines is printed as lines.
    signatures = {span for span in blocks if CALL.signatures and span not in wanted | located[4]}
    # A class that a name asks for and that no call can print whole: its header and members, not its first lines.
    for key in [span for span, source in blocks.items() if source]:
        if key in wanted or key in located[4] or key in signatures:
            continue
        if header := class_outline(key, over_chars(max_chars() or MAX_CHARS)):
            blocks[header] = blocks.pop(key)
            CALL.moved(key, header)
            if key in tails:
                tails[header] = tails.pop(key)
            if key in labels:
                labels[header] = labels.pop(key)
    # A definition that was not asked for is printed in the room the size limit leaves, see with_unasked(): one for a
    # Class.method always, and beside an outline, hits or lines every one, as the room of those is counted as they are
    # printed and capped() does not see them.
    for key in [span for span, source in blocks.items() if source]:
        guessed = key in CALL.instead or (not CALL.names_alone and key in CALL.chosen)
        if guessed and labels.get(key, ((), False))[1]:
            del blocks[key]
            CALL.later.append((key, tails.get(key, []), key in doubt, labels[key], key in signatures))
    failed |= bool(said) | located[2]
    failed |= print_blocks(
        blocks,
        tails,
        doubt | located[3],
        located[4],
        given,
        labels=labels,
        signatures=signatures,
    )
    if failed:
        return 2
    return 1 if missing or located[1] else 0


ALIASES = {
    "--grep": "-e",
    "--around": "-e",
    "--containing": "-e",
    "--list": "--outline",
    "--calls": "--callers",
}


def pattern_words(argv: list[str]) -> set[int]:
    """The places in `argv` of the texts searched for: the word after -e, or an alias of it, whatever it is spelled as,
    also -e.
    """
    places: set[int] = set()
    for i, arg in enumerate(argv):
        if i not in places and ALIASES.get(arg, arg) == "-e":
            places.add(i + 1)
    return places


def aliases(argv: list[str]) -> tuple[list[str], str]:
    """`argv` with the quiet spellings replaced by the command they mean, and a line to print for a bad one ("" when
    all are good): --grep/--around/--containing for -e, --list for --outline, --signatures for --outline with the
    signature style forced, --calls for --callers, and --head N, --tail N, --last N, --from N as FILE:1-N, FILE:-N
    and FILE:N- of each file named. The word right after -e, or an alias of it, is the text searched for and stays
    as it is."""
    out: list[str] = []
    texts: set[int] = set()  # where in `out` such a text is
    ranges: list[tuple[str, str]] = []  # the option and the spot it makes of a file
    forced = False  # --signatures was read as the style flag, not as the text after -e
    i = 0
    while i < len(argv):
        arg = argv[i]
        if ALIASES.get(arg, arg) == "-e":
            out.append("-e")
            if i + 1 < len(argv):
                i += 1
                texts.add(len(out))
                out.append(argv[i])
        elif arg == "--signatures":
            # --signatures is --outline with signatures forced; outlined() reads the flag that stays in the arguments
            forced = True
            if "--outline" not in out:
                out.append("--outline")
            out.append(arg)
        elif arg == "--outline" and forced:
            pass  # --outline came already with --signatures; one is enough
        elif arg in ALIASES:
            alias = ALIASES[arg]
            if alias == "--outline" and "--outline" in out:
                pass  # one --outline is enough, also when --list follows --signatures
            else:
                out.append(alias)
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
    return out, ""


def over_chars(cap: int) -> int:
    """What the block that crosses `cap` may make the output; see OVER_CHARS."""
    return cap if "READDEF_MAX_CHARS" in os.environ else max(cap, OVER_CHARS)


def max_chars() -> int | None:
    """The most one call may print, from READDEF_MAX_CHARS; None when it is not a positive integer."""
    value = os.environ.get("READDEF_MAX_CHARS", str(MAX_CHARS))
    # int() refuses thousands of digits, and no output has that many characters.
    if value.isascii() and value.isdigit() and len(value) <= 18 and int(value):
        return int(value)
    return None


class Printed(io.StringIO):
    """What a call prints, with the temporary file of a blob spelled as the REF:path asked for as it is written, so
    that the size limit and the places in it count what is shown.
    """

    def write(self, text: str) -> int:
        return super().write(revs_spelled(text))


class Request:
    """What one call asks for. `argv` are the arguments of the command line. readdef-mcp also asks for what it answers
    after them, the arguments of -e, of --call-lines and of --outline, and for what no argument says.
    """

    def __init__(
        self,
        argv: list[str],
        *,
        pattern: list[str] | None = None,
        calls: list[str] | None = None,
        outline: list[str] | None = None,
        signatures: bool = False,  # the blocks of names as signatures, and hit lines that never give way to code
        note: list[str] | None = None,  # lines of readdef-mcp, printed first so that they are within the limit
        named: tuple[int, int] | None = None,  # how many values of `names` and `calls` there are: see marked()
        placed: list[str] | None = None,  # see revisions_asked()
        within: list[str] | None = None,  # the `paths` of readdef-mcp: see short_paths()
    ) -> None:
        self.argv = argv
        self.pattern = pattern
        self.calls = calls
        self.outline = outline
        self.signatures = signatures
        self.note = note
        self.named = named
        self.placed = placed
        self.within = within


class Call:
    """What one call notes while it runs; answer() starts each call with a new one. The one there is before is for
    the functions that run outside a call.
    """

    def __init__(self) -> None:
        # Temporary files and folders, which answer() removes when the call ends.
        self.broken: dict[str, str] = {}  # plug-in that cannot run -> the line that says so
        self.bad_comments: dict[str, str] = {}  # plug-in with wrong comment kinds -> the line that says so
        self.match_files: set[str] = set()  # with plug-ins, the files that had a match, see read_comments()
        self.comments: dict[str, list[dict] | None] = {}  # real path -> the ranges of its comments
        self.limit: int | None = None  # the size limit of the call, set when its output is cut to it
        self.no_config: list[str] = []  # the file of no_config() on Windows
        # Rules too long for the command line of Windows -> the file that holds them: rules_in_a_file().
        self.rule_files: dict[str, str] = {}
        self.rev_folder: list[str] = []  # the folder the blobs of the REF:path arguments are written in
        # A REF:path argument is read at a git revision. The blob is written to a temporary file, and this maps the
        # real path of that file to the REF:path spelling shown in the output, so that a follow-up call can reuse it.
        self.rev_spellings: dict[str, str] = {}
        # A REF:path spelled like a path whose revision cannot be read: the line that missing_path() says for it.
        self.rev_errors: dict[str, str] = {}
        self.rev_elsewhere: dict[str, str] = {}  # a REF:path read outside the current folder's repository -> the root
        self.rev_unread: dict[str, None] = {}  # the lines for repositories that a REF:path is not compared with
        self.rev_working: list[str] = []  # the working-tree files of the blobs, which count as given paths

        # What the arguments ask for.
        self.code_only = False  # --code: source without the comments on lines of their own
        self.signatures = False  # readdef-mcp asks for the blocks of names as signatures
        # The files and folders that the call was given to search or print, see name_paths(): set_apart() judges only
        # what is below. A folder has the start of the paths below it, and whether it reads_as_support() itself.
        self.named_files: set[str] = set()
        self.named_folders: dict[str, tuple[str, bool]] = {}
        self.set_apart: dict[str, bool] = {}  # what set_apart() answered since the last name_paths()
        self.nearby = False  # search_nearby() gave folders in place of the paths, and nothing outside them is read

        # What is read or parsed once.
        self.lines_of = functools.cache(read_lines)  # for comment_above(), which mostly needs only the line above
        self.comment_map = functools.cache(comment_map)
        self.rg_before_12 = functools.cache(rg_before_12)
        # Folders -> the repositories in those of them that are in none, searched apart.
        self.nested: dict[tuple[str, ...], list[str]] = {}
        self.same_name: dict[tuple[str, str], tuple[str, ...]] = {}  # (folder, basename) -> the files: same_names()
        self.kotlin: dict[str, list[str]] = {}  # path -> the scan lines of a Kotlin file: kotlin_class_end()
        # The real path of a file -> the first and last line of each node there that the grammar could not parse,
        # sorted; filled by record_syntax() from the -error matches of error_spans()'s run or of a search the -error
        # rules rode along in, read by print_blocks() and lookup().
        self.syntax: dict[str, list[tuple[int, int]]] = {}
        self.checked: set[str] = set()  # the real paths of the files whose error nodes have been collected
        # The real path of a Python file -> its bytes and whether this Python compiles them; filled by
        # real_syntax_error() on first use, so that a file with several ERROR nodes is read and compiled once.
        self.compiled: dict[str, tuple[bytes | None, bool]] = {}
        # A file -> its definitions and the doubtful ends among them, see functions_in().
        self.definitions: dict[str, tuple[list[Def], set[tuple[str, int, int]]]] = {}
        # A file -> the numbers of the lines of the comments that --code leaves out.
        self.left_out: dict[str, set[int]] = {}
        # (path, first printed line) of a definition -> the line that says which of its comment is not printed.
        self.not_printed: dict[tuple[str, int], str] = {}

        # What the printing of blocks goes by.
        # (real path, first line, last line) of the header of a long class -> the list of its members, printed after
        # the header and kept apart from what is said of the block.
        self.members: dict[tuple[str, int, int], list[str]] = {}
        # The blocks of a FILE:LINE in a file that is not parsed: each of their lines is cut to CUT characters.
        self.cut_blocks: set[tuple[str, int, int]] = set()
        # For a listed place that something holds: the request that asks for it by that, as `Class.name`.
        self.qualified: dict[tuple[str, int, int], str] = {}
        # For the size limit, by (real path, first line, last line): the blocks that lines given by number ask for, the
        # name or heading that asks for a block, and the last line asked of a range that goes on to a definition's end.
        self.numbered: set[tuple[str, int, int]] = set()
        self.asked_by: dict[tuple[str, int, int], str] = {}
        self.asked_end: dict[tuple[str, int, int], int] = {}
        self.asked_ranges: set[tuple[str, int, int]] = set()  # the blocks of the FILE:A-B, see capped()
        # what trim_line_blocks() left of a block: real path, first and last line -> those of the whole one
        self.trimmed: dict[tuple[str, int, int], tuple[int, int]] = {}
        self.named_too: set[tuple[str, int, int]] = set()  # the blocks of a FILE:LINE that a name asks for too
        self.places: dict[str, int] = {}  # a name or heading -> the position of its argument, see asked_places()
        self.wanted: list[Wanted] = []  # the lines asked for by FILE:LINE, see capped()
        # The blocks only_candidates() chose with the characters of each, and where in the output those not asked for
        # were printed: they do not make a call that found nothing succeed.
        self.chosen: dict[tuple[str, int, int], int] = {}
        self.unasked: list[tuple[int, int]] = []
        # Whether the call asks for names and no lines, pattern, calls or outline. Then lookup() takes the one
        # definition of a name asked for in the wrong place, in `instead`; `later` has those to print at the end, each
        # with its tail, whether its end is doubtful, its label and whether it is printed as signatures.
        self.names_alone = False
        self.instead: set[tuple[str, int, int]] = set()
        self.later: list[tuple[tuple[str, int, int], list[str], bool, tuple, bool]] = []

        # What was printed, for the limit: answer() cuts the output by it.
        self.sources: list[Source] = []
        # Where in the output a line that names a place starts -> its file, first and last line, and a count. A line
        # of -e's hits has the same first and last line and the count 1, a definition listed without its source the
        # count 0; a line that counts hits has no lines, only their number; the heading over the hit lines of a block
        # not printed has neither.
        self.hits: dict[int, tuple[str, int, int, int]] = {}
        # Where in the output a printed line with bytes that are not UTF-8 starts -> its file and line number.
        self.replaced: dict[int, tuple[str, int]] = {}
        self.outline_limit: int | None = None  # the size limit of an outline that fits past the normal one
        self.hits_left = 0  # how many hits print_listed() left out, for callers() to see that its list is cut

        # What the call says besides, and what its exit code goes by.
        self.bad_use: list[str] = []  # the bad-use lines
        # What a failed search of ast-grep said, as printed: it may hold ast-grep's own lines, which are no result.
        self.scan_errors: list[str] = []

    def moved(self, old: tuple[str, int, int], new: tuple[str, int, int]) -> None:
        """What was noted of the block `old` is of `new`, which is printed in its place."""
        real = os.path.realpath(old[0])
        was, now = (real, *old[1:]), (real, *new[1:])
        if was in self.asked_by:
            self.asked_by[now] = self.asked_by.pop(was)
        if was in self.asked_end:
            self.asked_end[now] = self.asked_end.pop(was)
        if old in self.qualified:
            self.qualified[new] = self.qualified.pop(old)
        if old in self.chosen:
            self.chosen[new] = self.chosen.pop(old)
        if old in self.instead:
            self.instead.add(new)
        for noted, was, now in (
            (self.numbered, (real, *old[1:]), (real, *new[1:])),
            (self.cut_blocks, old, new),
        ):
            if was in noted:
                noted.remove(was)
                noted.add(now)

    def copied(self) -> "Call":
        """A Call that starts as this one, for tried(): what printing adds to is copied, what is read once and the
        temporary files are shared.
        """
        other = copy.copy(self)
        for name in (
            "members",
            "cut_blocks",
            "numbered",
            "asked_by",
            "asked_end",
            "wanted",
            "qualified",
            "chosen",
            "instead",
            "not_printed",
            "hits",
            "replaced",
        ):
            setattr(other, name, getattr(self, name).copy())
        for name in ("sources", "later", "unasked", "bad_use", "scan_errors"):
            setattr(other, name, list(getattr(self, name)))
        return other


CALL = Call()


def answer(request: Request) -> int:
    """pattern_search() or main() for `request`, with what it prints held to READDEF_MAX_CHARS characters."""
    cap = max_chars()
    if cap is None:
        value = os.environ.get("READDEF_MAX_CHARS", str(MAX_CHARS))
        print(f"readdef: READDEF_MAX_CHARS is not a positive integer: {value!r}")
        return 2
    if request.argv[:1] not in (["-h"], ["--help"]) and not find_program("rg"):
        print("readdef: needs ripgrep (rg), which is not found on PATH")
        return 2
    global CALL  # noqa: PLW0603 - the one place that replaces it, so that nothing of a call reaches the next
    CALL = Call()
    try:
        return held(request, cap)
    finally:
        try:  # also after a signal or an error while a revision is read
            clear_temporary()
        except BaseException:
            clear_temporary()  # again: a first signal cut that short, and no further one can
            raise


def calls(before: list[str], after: list[str], rest: list[str], *, lines: bool) -> int:
    """--callers with arguments `before` the flag: the names among them are looked up as definitions, the files and
    folders limit the calls too. `after` follows the flag, and `rest` is its paths.
    """
    given = [
        a
        for a in before
        if not isinstance(a, Named) and (os.path.exists(a) or (has_glob(a) and looks_like_path(a) and not scoped_in(a)))
    ]
    # A path that is not there is not looked up as a name.
    lost = missing_path(
        [a for a in before if a not in given and looks_like_path(a) and not (LOCATION.fullmatch(a) or scoped_in(a))]
    )
    nearby = search_nearby(list(lost), lost) if lost and not given and not rest else []
    for line in lost.values():
        print(line)
    if lost and not given and not rest and not nearby:  # every path is wrong, and no folder stands in for one
        return 2
    for folder in given:
        if valid_name(folder) and "/" not in folder and folder not in (".", "..") and os.path.isdir(folder):
            print(f"readdef: {folder} is a folder, not looked up as a name: calls are searched in it")
    code = 2 if lost else 0
    asked = [a for a in before if a not in given and a not in lost]
    if asked:
        # FILE:LINE, FILE:A-B and FILE:NAME alone go without the paths, which would be printed whole beside them.
        only_lines = all(LOCATION.fullmatch(a) or scoped_in(a) for a in asked)
        code = max(code, main(asked if only_lines else [*(a for a in before if a not in lost), *nearby, *rest]))
    return max(code, callers([*after, *given, *nearby], lines=lines))


def with_unasked(text: str, cap: int) -> str:
    """`text`, the cut output of a call that asks for names alone, with each definition of CALL.later after it that
    shares no line with what is printed and fits whole in the room left of `cap`. Its not-found line names the others.
    """
    printed = CALL.sources
    unasked = list(CALL.unasked)  # print_blocks() below adds places in a buffer of its own
    for span, tail, doubtful, label, signature in CALL.later:
        path, a, b = span
        real = os.path.realpath(rev_display(path))
        if any(s.first <= b and a <= s.last and os.path.realpath(s.path) == real for s in printed):
            continue
        CALL.sources = []
        with contextlib.redirect_stdout(Printed()) as out:
            print_blocks(
                {span: True},
                {span: tail},
                {span} if doubtful else set(),
                labels={span: label},
                signatures={span} if signature else set(),
            )
        block = out.getvalue()  # no characters are replaced: ast-grep reads no file that is not UTF-8
        if len(text) + len(block) <= cap:
            text += block
            printed += CALL.sources
    CALL.unasked[:] = unasked
    return text


def held(request: Request, cap: int) -> int:
    """answer() for a `cap` that holds; the temporary files of revisions are removed by the caller."""
    argv, pattern_too, calls_too, outline_too = request.argv, request.pattern, request.calls, request.outline
    # How many values of `names` and of `calls` readdef-mcp put in the arguments: see marked(). The names come first,
    # after --code, and the calls after --call-lines or in `calls`.
    if request.named:
        names, called = request.named
        argv = marked(argv, int(argv[:1] == ["--code"]), names)
        # The word after -e is the text to search for, also when it is spelled as the flag.
        texts = pattern_words(argv)
        flags = [i for i, word in enumerate(argv) if word == "--call-lines" and i not in texts]
        if flags:
            argv = marked(argv, flags[0] + 1, called)
        calls_too = None if calls_too is None else marked(calls_too, 0, called)
    # readdef-mcp takes more for a name than --call-lines does. No calls are listed then: the first must be a name, or
    # it would be read as a path, and none may be read as an option.
    if calls_too is not None:
        first = calls_too[0]
        if (
            not all(IDENT.fullmatch(part) or SHELL_NAME.fullmatch(part) for part in SEPARATOR.split(first))
            or (not (isinstance(first, Named) or IDENT.fullmatch(first)) and os.path.lexists(first))
            or any(word[:1] in ("", "-") for word in calls_too)
        ):
            calls_too = None
    if request.placed:
        back = revisions_asked(request.placed)
        argv = [back.get(word, word) for word in argv]
        pattern_too = None if pattern_too is None else [back.get(word, word) for word in pattern_too]
    try:
        failed: list[str] = []  # the revision files that are not there, all said before the call ends
        argv = resolve_rev_args(argv, failed, request.within, outlining="--outline" in argv)
        outline_also = (
            None if outline_too is None else resolve_rev_args(outline_too, failed, request.within, outlining=True)
        )
        pattern_also = None if pattern_too is None else resolve_rev_args(pattern_too, failed, request.within)
        calls_also = None if calls_too is None else resolve_rev_args(calls_too, failed, request.within)
        if failed:
            raise BadUse("\n".join(dict.fromkeys(failed)))
    except BadUse as e:
        print(e)
        return 2
    # Before aliases(), which takes the lines of --head and the like from files that are there.
    argv, (pattern_also, calls_also, outline_also), used = short_paths(
        argv, pattern_also, calls_also, outline_also, within=request.within
    )
    typed = [a for a in argv if a in ("--outline", "--names", "--signatures")]  # before aliases() adds any
    argv, line = aliases(argv)
    if line:
        print(line)
        return 2
    CALL.signatures = request.signatures
    # Taken out here, for every form of call; right after -e it is the text to search for.
    texts = pattern_words(argv)
    kept = [arg for i, arg in enumerate(argv) if arg != "--code" or i in texts]
    if len(kept) < len(argv):
        argv = kept
        CALL.code_only = True
    over = over_chars(cap)
    out = Printed()
    code = 2
    noted = 0  # the characters of the note, which is no result
    using = (0, 0)  # where the lines of short_paths() are
    try:
        with contextlib.redirect_stdout(out):
            if request.note:
                print(*request.note, sep="\n")
                noted = out.tell()
            # Right after -e it is the text to search for. With -e elsewhere, outlined() reports the bad use.
            # A style flag without --outline is a bad use too; --signatures always brings --outline with it.
            texts = pattern_words(argv)
            asked = [arg for i, arg in enumerate(argv) if i not in texts]
            if CALL.code_only and {"--outline", "--names", "--signatures"}.intersection(asked):
                print(
                    "readdef: --code leaves comments out of source; it does not go with --outline, --names or"
                    ' --signatures, which print none (MCP: "style" takes one value)'
                )
                return 2
            if "--names" in asked and "--outline" not in asked and "-e" not in argv:
                print(
                    "readdef: --names goes with --outline or -e, e.g. readdef --outline --names a.py or"
                    ' readdef -e PATTERN --names (MCP: "style": "names" with "outline" or "pattern")'
                )
                return 2
            using = out.tell(), out.tell()
            for asked_as, path in used.items():
                print(f"readdef: no file {said_path(asked_as)}: using {said_path(path)}")
            for said in CALL.rev_unread:
                print(said)
            for spelled, top in CALL.rev_elsewhere.items():
                print(f"readdef: {said_path(spelled)} is read in the repository {said_path(top)}")
            using = using[0], out.tell()
            calling = [i for i, arg in enumerate(argv) if arg in ("--callers", "--call-lines") and i not in texts]
            parts = (pattern_also, calls_also, outline_also)
            others = calling or "--outline" in asked or "-e" in argv or any(part is not None for part in parts)
            CALL.names_alone = not others
            if "--outline" in asked:
                code = outlined([arg for arg in argv if arg != "--outline"], typed)
            elif calling:
                # Names before the flag are looked up as definitions, in the same paths as the calls after it.
                # A file or folder before it limits both and is not printed. A repeated flag is taken once.
                at = calling[0]
                flag = argv[at]
                before, after = argv[:at], [arg for arg in argv[at + 1 :] if arg != flag]
                try:
                    _, rest = call_args(after, flag)
                except BadUse as e:
                    print(e)
                    code = 2
                else:
                    code = calls(before, after, rest, lines=flag == "--call-lines")
            else:
                code = (pattern_search if "-e" in argv and argv[0] not in ("-h", "--help") else main)(argv)
            if pattern_also is not None:
                print("--- pattern ---")
                code = max(code, pattern_search(pattern_also))
            if calls_also is not None:
                code = max(code, callers(calls_also, lines=True))
            if outline_also is not None:
                print("--- outline ---")
                code = max(code, outlined(outline_also))
            # A bad use of a call with one part reads nothing: no line says which file it would have read, unless the
            # message about it names that file. With another part, as of --callers, the file may have been searched.
            rest = out.getvalue()[using[1] :]
            named = any(said_path(path) in rest for path in used.values())
            alone = not calling and all(part is None for part in parts)
            if CALL.bad_use and alone and not named:
                out.seek(using[0])
                out.truncate()
                out.write(rest)
    finally:  # also what was printed before a signal or an error
        if sys.stdout is not None:  # a caller may have closed it
            # Here alone: a file name, an argument or a source line that is not UTF-8 cannot be printed as it is.
            limit = cap if CALL.outline_limit is None else CALL.outline_limit
            # The lines about plug-ins follow the output and count toward the limit.
            plugins = ""
            if PLUGINS or PLUGIN_ERRORS:
                texts = pattern_words(argv)
                listing = calls_also is not None or any(
                    arg in ("--callers", "--call-lines") for i, arg in enumerate(argv) if i not in texts
                )
                asked = [each for each in (argv, pattern_also, outline_also) if each]
                share = max(limit // 4, min(limit // 2, 500))
                plugins = plugin_lines(asked, calls=listing, code=code, printed=out.getvalue(), room=share)
            # They leave the output 500 characters, or a smaller limit whole: a cut to nothing says nothing.
            room, most = (max(n - len(plugins), min(n, 500)) for n in (limit, over))
            CALL.limit = limit
            text = capped(out.getvalue(), CALL.sources, room, most, asked=True)
            text = with_unasked(text, room)
            # A note that was kept from before it was written still has the temporary path.
            sys.stdout.write(shown(revs_spelled(text)) + plugins)
    # A call that printed something useful succeeded for its caller, also when a name or file was not found, which
    # its line says. The same notion as the MCP server's: a line that is no message of readdef.
    printed = out.getvalue()
    for start, end in sorted(CALL.unasked, reverse=True):
        printed = printed[:start] + printed[end:]
    printed = printed[noted:]
    for said in CALL.scan_errors:
        printed = printed.replace(said, "")
    # A line break in an argument splits its message into lines that would pass for results.
    broken = any("\n" in arg for arg in argv)
    # A line asked for is printed, in its block or in the lines around it.
    if code and not CALL.bad_use and not broken and (CALL.wanted or useful(printed)):
        return 0
    return 2 if code == 1 and CALL.broken else code  # what a plug-in would read was not searched


SEPARATORS = ("--- outline ---", "--- pattern ---")
OTHER_HEADING = lazy(r"(?m)^--- (?:outline|pattern) ---$")


def useful(text: str) -> bool:
    """Whether `text`, the output of a call, holds a line that is no message of readdef, nor a line that
    stands before the outline or the pattern hits that a call of readdef-mcp has beside its definitions.
    """
    return any(line and line not in SEPARATORS and not line.startswith("readdef: ") for line in text.splitlines())


# The variables in which a readdef-mcp that started this command per call said what no argument says.
OLD_SERVER = (
    "READDEF_OUTLINE",
    "READDEF_PATTERN",
    "READDEF_NOTE",
    "READDEF_NAMED",
    "READDEF_SIGNATURES",
    "READDEF_CALLS",
    "READDEF_PLACED",
)


def older_server() -> bool:
    """Whether a readdef-mcp that still runs from before an upgrade started this command and asks for more than the
    arguments say: answering them alone would leave that out unsaid. A value that is no JSON list of strings, as one set
    by hand may be, does not count.
    """
    for variable in OLD_SERVER:
        try:
            words = json.loads(os.environ.get(variable, ""))
        except (ValueError, RecursionError):
            continue
        if isinstance(words, list) and all(isinstance(word, str) for word in words):
            return True
    return False


def dispatch(argv: list[str]) -> int:
    """The exit code of a call with the arguments `argv`, whose lines it prints."""
    if argv == ["--agents"]:
        print(AGENTS)
        return 0
    if argv == ["--version"]:
        print(VERSION_TEXT)
        return 0
    texts = pattern_words(argv)
    if any(arg in ("-h", "--help") and i not in texts for i, arg in enumerate(argv)):
        # Help wins over the bad-use lines: --names -h and --help --names show the usage. The word right after
        # -e or one of its aliases is the pattern, never help.
        print(USAGE)
        return 0
    if older_server():
        print("readdef: upgraded since this MCP server started: restart the readdef MCP server")
        return 2
    return answer(Request(argv))


def cli(request: Request | None = None) -> None:
    """One call, then the end of the process: what the start file readdef calls, for dispatch() of the command line,
    and what readdef-mcp calls with its `request`.
    """
    for number in STOPPED:  # what the caller has set to be ignored, as nohup does, stays ignored
        if signal.getsignal(number) != signal.SIG_IGN:
            signal.signal(number, stop)
    try:
        # UTF-8 with LF line ends, not the locale's encoding or the Windows code page, which may lack a character
        # of a source line or of ast-grep's message, and not CRLF, which would double the CR of a CRLF file.
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n")
        code = dispatch(sys.argv[1:]) if request is None else answer(request)
        if sys.stdout is None:  # a caller has closed it
            raise OSError(errno.EBADF, os.strerror(errno.EBADF))
        sys.stdout.flush()
    except OSError as e:  # a full disk or a closed pipe; 1 would read as not found
        # `readdef X | head` ends by the signal, without a traceback. Only here, after the temporary folder is gone.
        if isinstance(e, BrokenPipeError) and hasattr(signal, "SIGPIPE"):  # absent on Windows
            signal.signal(signal.SIGPIPE, signal.SIG_DFL)
            os.kill(os.getpid(), signal.SIGPIPE)
        code = 2
        with contextlib.suppress(OSError):
            print(f"readdef: the output is not complete: {e.strerror or e}", file=sys.stderr, flush=True)
    # Without Python's shutdown, which takes longer than some searches: nothing is left that it would have to do.
    os._exit(code)


# The last statement: a copy of this file that is cut off, as during an upgrade, does not have it.
LOADED = True
