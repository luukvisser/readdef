"""What one call asks for and notes, in Request, Call and CALL; it reads no source and prints nothing of a
result."""

import copy
import functools
import os
import sys
from collections import namedtuple
from collections.abc import Callable

from readdef_text import same_build, slashed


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


class BadUse(Exception):
    """Arguments that cannot be followed; the argument is the message to print. It notes that the call was bad use,
    which keeps its exit code 2 whatever is printed."""

    def __init__(self, line: str) -> None:
        CALL.bad_use.append(line)
        super().__init__(line)


def say_once(line: str) -> None:
    line += "\n"
    if line not in CALL.said_once:
        CALL.said_once.add(line)
        CALL.scan_errors.append(line)
        sys.stdout.write(line)


# line and column: where the name is.
Def = namedtuple("Def", "path first last name line column")


# A FILE:LINE: `line` of the file said as `shown`, the `first` and `last` line that may be printed around it, what
# is said then; the file's `lines` as print_blocks() reads them, and `left_out`, its comments with --code.
Wanted = namedtuple("Wanted", "shown line first last told lines left_out")


# A source in the output: where it starts in it, where its lines start and where it ends, its file and its first and
# last line, where the list of members after its lines ends, 0 without one, and what is said of it above and below
# the lines, as it is said without them.
# `guess`: --near printed it, and it was not asked for.
# `dropped`: how many of its lines --code leaves out.
# `names`: the NAMEs that asked for it.
# `listing`: its lines are those of signature_lines(), not the file's. `rank`: what the size limit keeps first, the
# smaller the sooner, see print_blocks(). `upto`: the last line a range asked for, of a source that goes on to the end
# of a definition, 0 else; `whole`: a file or an open range asked for; `core` and `after` are where the lines past it
# start and end in the output.
Source = namedtuple(
    "Source",
    "start body end path first last members above below excerpt binary guess dropped listing rank "
    "core after upto names whole",
    defaults=(False, 0, False, (1,), 0, 0, 0, (), False),
)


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
        self.cached: dict[Callable, Callable] = {}  # function -> the same with its results kept, see once()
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
        # names or headings that ask for a block, and the last line asked of a range that goes on to a definition's end.
        self.numbered: set[tuple[str, int, int]] = set()
        self.asked_whole: set[tuple[str, int, int]] = set()  # those of a FILE or FILE:N-, see was_asked()
        self.asked_by: dict[tuple[str, int, int], tuple[str, ...]] = {}
        self.asked_end: dict[tuple[str, int, int], int] = {}
        self.asked_ranges: set[tuple[str, int, int]] = set()  # the blocks of the FILE:A-B, see capped()
        self.pattern_span = (0, 0)  # where the output of a pattern beside names is, see shortened()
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
        self.said_once: set[str] = set()  # those of say_once(), to find a line again
        self.long_lines: dict[str, bool] = {}  # real path -> passed_over()
        self.pcre2_spent = 0.0  # the seconds of pcre2_seconds() that the reading of the pattern took

    def moved(self, old: tuple[str, int, int], new: tuple[str, int, int]) -> None:
        """What was noted of the block `old` is of `new`, which is printed in its place."""
        real = os.path.realpath(old[0])
        was, now = (real, *old[1:]), (real, *new[1:])
        if was in self.asked_by:
            names = self.asked_by.pop(was)
            self.asked_by[now] = tuple(dict.fromkeys([*self.asked_by.get(now, ()), *names]))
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
            (self.asked_whole, (real, *old[1:]), (real, *new[1:])),
            (self.cut_blocks, old, new),
        ):
            if was in noted:
                noted.remove(was)
                noted.add(now)

    def once(self, function: Callable) -> Callable:
        """`function`, which runs once in the call for each of its arguments."""
        if (kept := self.cached.get(function)) is None:
            kept = self.cached[function] = functools.cache(function)
        return kept

    def copied(self) -> "Call":
        """A Call that starts as this one, for tried(): what printing adds to is copied, what is read once and the
        temporary files are shared.
        """
        other = copy.copy(self)
        for name in (
            "members",
            "cut_blocks",
            "numbered",
            "asked_whole",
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
        other.said_once = set(self.said_once)
        return other


CALL = Call()


def renewed(call: Call) -> None:
    """Give CALL the notes of `call`. CALL stays the one object, so that every file that imported it sees them."""
    CALL.__dict__ = call.__dict__


def noted() -> Call:
    """The notes that CALL has now, to give it back later with renewed()."""
    now = Call.__new__(Call)
    now.__dict__ = CALL.__dict__
    return now


same_build("4d157cd6681ee167")
