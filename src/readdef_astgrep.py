"""One run of ast-grep, from its command line to its JSON; it does not choose which files or names to ask for."""

import contextlib
import errno
import functools
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from collections.abc import Callable, Iterable

from readdef_files import (
    BATCH,
    LONG_RULES,
    WINDOWS_LINE,
    of_unused_plugin,
    passed_over,
    ripgrep,
    temporary_file,
)
from readdef_rules import COMMENT_KINDS, PLUGINS, rule_language
from readdef_source import PARSED_COMMENTS, WALKED, script_suffix
from readdef_state import CALL
from readdef_text import (
    batches,
    lazy,
    normalized,
    not_stdin,
    on_one_line,
    one_line_name,
    program,
    said_path,
    same_build,
    several,
    slashed,
)

if sys.platform == "linux":  # only there is the limit below set
    import resource


C_SUFFIXES = frozenset("c h cc c++ cpp cu cxx hh hpp ino".split())  # noqa: SIM905


# ast-grep reads a .h file as C. The C++ grammar reads C headers too, and most C++ is in .h files.
CONFIG = "languageGlobs: {cpp: ['*.h']}\n"
# ast-grep leaves out the matches on the line of a comment that starts with this word and on the next one, or a whole
# file, and has no switch for that: see scan().
IGNORE_WORD = b"ast-grep-ignore"


# The address space of one ast-grep run, on Linux. A deeply nested file takes about 2 GB of memory for each MB.
MEMORY = 1 << 30
# After this many runs that crashed, a group of files that crashes is no longer split to find the file that does it.
CRASHES = 50
CRASHED = "ast-grep crashed or ran out of memory"


# ast-grep writes a status line in pieces, and the error for a folder it cannot list may land between two of them.
OS_ERROR = lazy(r"ERROR: (.*\(os error \d+\))\n")
# The status line of a file: `%s` is the pattern of its name.
STATUS = r"^sg: entity\|file\|(%s): (?:skipped=(\w+)|language=(\w+),appliedRuleCount=[1-9])"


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


def status_lines(stderr: str, paths: list[str]) -> list[tuple[str, str, str]]:
    """The file, why it was skipped and its language of each status line in `stderr`, from which OS_ERROR is gone."""
    # A file with a line break in its name does not fit the pattern for any name: the name of each one in `paths` is
    # looked for, as given but for a leading "./".
    broken = {re.sub(r"^(\./+)+", "", path) for path in paths if "\n" in path}
    names = [".*", *map(re.escape, broken)]
    found = (status for name in names for status in re.findall(STATUS % name, stderr, re.M))
    return [(slashed(path), why, language) for path, why, language in found]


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
        print(f"readdef: {what}: {one_line_name(path)} ({CRASHED}; name a file or a smaller folder)")
    for group in sorted(groups):
        print(f"readdef: {what}: {several([one_line_name(not_stdin(path)) for path in group])} ({CRASHED})")
    for path, why in sorted(skipped.items()):
        if path not in named or not passed_over(named[path]):  # which says it itself
            print(f"readdef: {what}: {one_line_name(named.get(path) or said_path(not_stdin(path)))} ({why})")
    for error in errors:
        print(on_one_line(f"readdef: {what}: {error}"))
    closed = {path for path in paths if os.path.isdir(path) and not os.access(path, os.R_OK)}
    return {named[path] for path in named.keys() & skipped.keys()} | set(folders) | closed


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
                CALL.broken[name] = on_one_line(f"readdef: plug-in {name}: no temporary folder for its configuration")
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
                            CALL.bad_comments[name] = on_one_line(
                                f"readdef: plug-in {name}: comments.kinds is wrong: {reason}"
                            )
                            continue
                    broken[name] = on_one_line(f"readdef: plug-in {name} cannot run: {reason}")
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
                        broken[name] = on_one_line(f"readdef: plug-in {name} cannot run: {crash_reason(code)}")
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
            said = [line for line in r.stderr.split("\n") if line and not line.startswith("sg: ")]
            problem = "".join(f"{on_one_line(line)}\n" for line in said)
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


def not_read(lost: list[list[str]]) -> set[str]:
    """The paths that ast-grep crashed on, from scan()'s groups."""
    return {normalized(path) for group in lost for path in group}


same_build("4d157cd6681ee167")
