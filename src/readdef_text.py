"""How a path, name or argument is spelled and printed, line ranges, and finding a program; it knows nothing of
readdef."""

import binascii
import errno
import io
import itertools
import os
import re
import sys
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Iterator

# One digest of all module files, written by tests/stamp.py; each file ends with a call of same_build with it.
BUILD = "4d157cd6681ee167"
# The modules of this version that are whole.
BUILT: set[str] = set()


def same_build(digest: str) -> None:
    """The last statement of a module file: an ImportError that names it when it is of another version than this one."""
    caller = sys._getframe(1).f_globals
    if digest != BUILD:
        message = f"{caller['__file__']} is of another version of readdef than {__file__}"
        raise ImportError(message, name=caller["__name__"])
    BUILT.add(caller["__name__"])


def incomplete(e: Exception, beside: str) -> str | None:
    """What to say when `e` comes from a module of the core that is missing beside `beside`, cut off, damaged or of
    another version; None when it does not.
    """
    if "null bytes" in str(e):  # Python names no file: a part of one is zeros, as after a power cut
        folder = os.path.dirname(os.path.abspath(__file__))
        for name in sorted(os.listdir(folder)):
            if name.startswith("readdef_") and name.endswith(".py"):
                with open(os.path.join(folder, name), "rb") as f:
                    if b"\0" in f.read():
                        return f"{f.name} is cut off or damaged (null bytes)"
    if isinstance(e, SyntaxError):
        if not os.path.basename(e.filename or "").startswith("readdef_"):
            return None
        return f"{e.filename} is cut off or damaged (line {e.lineno}: {e.msg})"
    asked = isinstance(e, ImportError) and (e.name or "").startswith("readdef_")
    # A file that is cut off can fail in any way, as with a function that it lacks. "cannot import name" names the
    # module that was asked for it, also when it is the import line that is cut.
    if not asked or str(e).startswith("cannot import name"):
        try:
            check_whole()
        except ImportError as cut:
            e = cut
        else:
            said = failed_import(e)
            if said or not asked:
                return said
    return f"{e.name}.py is missing beside {beside}" if isinstance(e, ModuleNotFoundError) else str(e)


def failed_import(e: Exception) -> str | None:
    """What to say when `e` was raised by the top level of a module of readdef, as by a line that is cut in the middle:
    Python forgets a module whose import fails, so that only the traceback names it.
    """
    tb = e.__traceback__
    while tb and tb.tb_next:
        tb = tb.tb_next
    if tb is None or isinstance(e, (MemoryError, OSError, RecursionError)):
        return None
    code = tb.tb_frame.f_code
    if code.co_name != "<module>" or not os.path.basename(code.co_filename).startswith("readdef_"):
        return None
    return f"{code.co_filename} is cut off or damaged ({type(e).__name__}: {e})"


def refusing(call: Callable[[], None], beside: str) -> None:
    """Run `call`, which imports modules of the core: when they are not all there, whole and of one version, one line
    and exit 2 in place of a traceback.
    """
    try:
        call()
    except Exception as e:
        said = incomplete(e, beside)
        if said is None:
            raise
        # A path that the code page lacks must not end in a traceback.
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n")
        print(f"readdef: {said}; install all files")
        sys.exit(2)


def check_whole() -> None:
    """An ImportError when an imported module of readdef is cut off, as during an upgrade: it never ran its
    same_build, and what it still holds must not be run.
    """
    for name, module in list(sys.modules.items()):
        if name.startswith("readdef_") and name not in BUILT and name not in ("readdef_mcp", "readdef_start"):
            raise ImportError(f"{module.__file__} is cut off", name=name)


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


# A name that can be asked for: an identifier, a Kotlin name in backticks, a JavaScript `#private` one, a C++ operator
# of punctuation.
NAME = lazy(r"`[^`\n]+`|#?(?!\d)[\w$]+|operator(?:[^\w\s,.:#`]+|\(\)|\[\])")
# A bash function name as NAME does not spell it, such as `my-func`, `x+y` or `@test`. Such a word can be a file, so
# outside FILE:NAME it is a name only when no file or folder goes by it: see valid_name().
SHELL_NAME = lazy(r"(?![-~\d])(?=[\d+@!^~-]*[^\W\d])[\w+@!^~-]+")


def slashed(path: str) -> str:
    """`path` with `/` between its parts, as readdef prints a path on every platform; Windows takes it as well."""
    return path.replace(os.sep, "/")


def normalized(path: str) -> str:
    """os.path.normpath(), slashed()."""
    return slashed(os.path.normpath(path))


# What makes a path a glob of files: *, ? and [...]. A bare name with * or ? stays a name pattern (is_pattern).
GLOB_CHARS = lazy(r"[*?[]")


def has_glob(path: str) -> bool:
    """Whether `path` holds a glob character — *, ? or [ — so it may name several files."""
    return bool(GLOB_CHARS.search(path))


NOT_NEWLINE = lazy(r"[^\n]")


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


def total_lines(spans: list[tuple[str, int, int]]) -> int:
    """The lines of `spans` together, a line that two of them hold once."""
    return len({(path, n) for path, first, last in spans for n in range(first, last + 1)})


def outermost(spans: set[tuple[str, int, int]]) -> list[tuple[str, int, int]]:
    """`spans` in order, without those wholly inside another: a constructor in its class is no second definition."""
    kept: list[tuple[str, int, int]] = []
    ends: dict[str, int] = {}  # path -> the last line that is held
    for path, first, last in sorted(spans, key=lambda span: (span[0], span[1], -span[2])):
        if last > ends.get(path, 0):
            kept.append((path, first, last))
            ends[path] = last
    return kept


def several(paths: list[str]) -> str:
    """One line's worth of name for `paths`, which are not empty."""
    return paths[0] if len(paths) == 1 else f"{len(paths)} files, such as {paths[0]}"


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


PATTERN = lazy(r"(?![-~])[A-Za-z_$*?+@!^~][A-Za-z0-9_$*?+@!^~-]*")


def is_pattern(name: str) -> bool:
    """Whether `name` is a pattern for definition names: `*` and `?` among name characters, not alone."""
    return (
        bool(PATTERN.fullmatch(name)) and any(c in name for c in "*?") and any(c.isalnum() or c in "_$" for c in name)
    )


def name_rx(name: str) -> str:
    """The regex source that matches `name`: a name escaped, a pattern with `*` and `?` translated."""
    if not is_pattern(name):
        return re.escape(name)
    return "".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in name)


def name_part(part: str) -> bool:
    """Whether `part` is spelled as a name in some language."""
    return bool(NAME.fullmatch(part) or SHELL_NAME.fullmatch(part))


def line_ranges(numbers: list[int]) -> str:
    """The sorted `numbers` as ranges: 1-3, 7."""
    runs: list[list[int]] = []
    for n in numbers:
        if runs and n <= runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in runs)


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


def is_in(wanted: list[str], chain: list[str]) -> bool:
    """Whether the last of `wanted` is the innermost container and the others are around it, in this order."""
    if not chain or chain[-1] != wanted[-1]:
        return False
    rest = iter(chain[:-1])
    return all(name in rest for name in wanted[:-1])


def bare(name: str) -> str:
    """`name` without case and `_`, as names are compared."""
    return name.replace("_", "").lower()


def indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def line_spans(numbers: Iterable[int], spans: Iterable[tuple[int, int]] = ()) -> list[tuple[int, int]]:
    """The first and last line of each run of neighbours in `numbers` and in the runs `spans`."""
    found: list[tuple[int, int]] = []
    for a, b in sorted([*spans, *((n, n) for n in numbers)]):
        if found and a <= found[-1][1] + 1:
            found[-1] = found[-1][0], max(found[-1][1], b)
        else:
            found.append((a, b))
    return found


def in_spans(spans: list[tuple[int, int]], n: int) -> bool:
    i = bisect_right(spans, (n, sys.maxsize))  # the runs before this one start at `n` or before it
    return i > 0 and n <= spans[i - 1][1]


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


# What is listed of a long list of places or lines, see LINES in readdef_defs.
LISTED = 50


def on_one_line(message: str) -> str:
    """`message`, a line of rg, with its control characters escaped: no file name in it adds a line or a sequence."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]", lambda m: m[0].encode("unicode_escape").decode(), message)


CONTROL = r"[\x00-\x1f\x7f]"


def one_line_name(path: str) -> str:
    """said_path() of a name with control characters; another stays as it is, also when it is not UTF-8."""
    return quoted(path) if re.search(CONTROL, path) else path


def said_path(path: str) -> str:
    """`path` as it can be printed inside a message: a name with control characters or bytes that are not UTF-8
    escaped as `$'...'`, so that it cannot put lines of its own into the output; a plain name stays as it is."""
    if shown(path) == path and not re.search(CONTROL, path):
        return path
    return quoted(path)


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


def cannot_reach(path: str) -> str:
    """Why it cannot be told whether `path` is there, when a folder on the way may not be entered; else ""."""
    try:
        os.stat(path)
    except PermissionError as e:
        return cannot_read(e)
    except (OSError, ValueError):
        pass
    return ""


def json_bytes(value: dict) -> bytes:
    """A string of `rg --json`: as text, or in base64 when it is not UTF-8."""
    return value["text"].encode() if "text" in value else binascii.a2b_base64(value["bytes"])


def covering(numbers: list[int], count: int) -> list[tuple[int, int]]:
    """At most `count` runs of lines, the sorted `numbers` all within them, parted at the widest gaps between them."""
    spans = line_spans(numbers)
    widest = sorted(range(1, len(spans)), key=lambda i: spans[i - 1][1] - spans[i][0])[: count - 1]
    ends = [0, *sorted(widest), len(spans)]
    return [(spans[i][0], spans[j - 1][1]) for i, j in itertools.pairwise(ends)]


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


same_build("4d157cd6681ee167")
