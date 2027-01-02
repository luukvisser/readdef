"""The outline of a diff, --outline A..B; it starts git only through readdef_git."""

import contextlib
import io
import os
import re
import sys
import time
from collections import Counter, namedtuple
from collections.abc import Callable

from readdef_args import FROM, RANGE_CHARS, diff_range, unknown_option
from readdef_astgrep import CRASHED
from readdef_blocks import switched_note
from readdef_compare import Block, diff_block
from readdef_defs import outline
from readdef_files import folder_counts, name_paths, per_folder
from readdef_git import (
    Change,
    GitError,
    batch_hunks,
    blob_id,
    blobs_of,
    changes_of,
    commit_id,
    encodings,
    from_root,
    index_entries,
    may_be_there,
    names_commit,
    open_diff,
    out_of_reach,
    pathspecs_of,
    raw_diff,
    refuse_work_tree,
    repository,
    sizes_of,
    submodule_of,
    unreadable_files,
    untracked_files,
    work_tree_of,
)
from readdef_limit import MAX_CHARS, max_chars
from readdef_markdown import md_defs
from readdef_revs import blob_file, split_rev_path
from readdef_source import MARKDOWN, language_of
from readdef_state import CALL, BadUse, Def
from readdef_text import (
    as_argument,
    normalized,
    not_stdin,
    on_one_line,
    one_line_name,
    quoted,
    said_path,
    same_build,
    shown,
    slashed,
)

# Of a diff: a file with a side over the first is not compared, and no more than the second is read at a time.
DIFF_FILE_BYTES = 4_000_000
DIFF_BATCH_BYTES = 16_000_000
# The seconds after which a diff looks up no more definitions, well under the 60 that readdef-mcp gives a call, and the
# bytes of its first batch, which is read before any speed is known.
DIFF_SECONDS = 20.0
DIFF_FIRST_BYTES = 1_000_000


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
        lines.append(on_one_line(f"readdef: {left} more definition lines of it left out{where}"))
    out = "\n".join([block.header, *lines, *notes]) + "\n"
    if len(out) > room:
        out = f"{block.header}\nreaddef: its definitions are left out\n"
    return out if len(out) <= room else f"{block.header}\n"


def diff_repository(old_ref: str, new_ref: str) -> tuple[Callable[..., bytes], str, list[str]]:
    """The git of a diff of `old_ref` and `new_ref`, the working tree when that is "", the root of the working tree,
    "" when there is none, and the commit ids of the revisions. Raises GitError or BadUse when they cannot be compared.
    """
    try:
        inside = repository(os.getcwd())
    except OSError:
        inside = None  # the working folder is gone: open_diff() says so
    git = open_diff(filter(None, (old_ref, new_ref)), inside, CALL.bad_use.append)
    top = work_tree_of(git)
    # GIT_DIR and GIT_WORK_TREE outside a repository folder are the user's choice of what is read.
    if top and not (inside is None and {"GIT_DIR", "GIT_WORK_TREE"} & set(os.environ)):
        refuse_work_tree(git, top)
    if not top and not new_ref:
        raise BadUse("readdef: no working tree to compare with; give two revisions as A..B")
    # Only commit ids reach git diff, never what was typed.
    refs = filter(None, (old_ref, new_ref))
    return git, top, [commit_id(git, ref) for ref in refs]


def diff_holds(value: str, paths: list[str]) -> set[str]:
    """Those of `paths` that a side of the range `value` has a file of. All of them when that cannot be told:
    diff_outline() then says why.
    """
    old_ref, new_ref = diff_range(value) or ("", "")
    if len(value) > RANGE_CHARS or new_ref.startswith("."):
        return set(paths)
    try:
        git, top, revisions = diff_repository(old_ref, new_ref)
        missing = pathspecs_of(git, paths, revisions, top, listed_only=True)[1]
    except (BadUse, GitError):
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
            raise BadUse(on_one_line(f"readdef: {asked}: three dots are not supported; give two revisions as A..B"))
        if wrong := next((path for path in paths if path.startswith("-")), None):
            raise BadUse(unknown_option(wrong, ["--outline", asked, *paths]))
        try:
            return diff_printed(asked, old_ref, new_ref, paths, style)
        except GitError as e:
            raise BadUse(str(e)) from None
    except BadUse as e:
        print(e)
        return 2


def diff_printed(asked: str, old_ref: str, new_ref: str, paths: list[str], style: str | None) -> int:
    """diff_outline() for a range whose revisions resolve. Raises GitError or BadUse when it cannot be done."""
    began = time.monotonic()
    git, top, revisions = diff_repository(old_ref, new_ref)
    here = os.getcwd()  # after the check of the revisions, which says when the folder is gone
    # from:FILE goes on where a diff over the size limit stopped: only FILE and the files after it.
    starts = [path for path in paths if path.startswith(FROM) and not os.path.exists(path)]
    if len(starts) > 1:
        raise BadUse(f"readdef: give one from:FILE, not {' and '.join(map(quoted, starts))}")
    paths = [path for path in paths if path not in starts]
    paths = [narrowed(git, path, (old_ref, new_ref), top, here) for path in paths]
    specs_of_paths, missing = pathspecs_of(git, paths, revisions, top)
    unreadable: list[str] = []  # the tracked files that stop git, from the root of the repository
    try:
        listed = raw_diff(git, revisions, specs_of_paths)
    except GitError:
        if new_ref or not top or not (unreadable := unreadable_files(git, specs_of_paths, top)):
            raise
        specs_of_paths = specs_of_paths or [":(top)"]
        specs_of_paths += [f":(top,exclude,literal){path}" for path in unreadable]
        listed = raw_diff(git, revisions, specs_of_paths)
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
        listed = index_entries(git, specs_of_paths)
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
                word, line, failed = "not searched", on_one_line(f"readdef: not searched: {name} ({e.strerror})"), True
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
        hunks_by_path = batch_hunks(git, revisions, taken)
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
                start = f"readdef: not searched: {one_line_name(file)} ("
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
                on_one_line(f"readdef: not searched: {said_path(spec)} ({why[file]})")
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
        listed = untracked_files(git, specs_of_paths)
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
        print(on_one_line(f"readdef: no file of either side matches: {quoted(path)}{where}"))
        failed = True
    found = [path for path in paths if path not in missing]
    if not entries and not untracked and not (starts and not changes):
        if found or not paths:
            under = f" under {' '.join(map(quoted, found))}" if found else ""
            compared = " in the files that were compared" if unreadable or unchecked else ""
            print(on_one_line(f"readdef: no changes in {asked}{under}{compared}"))
        print(notes, end="")
        return 2 if failed else 1
    print_diff(asked, found or paths, entries, blocks, untracked + notes, style=style, late=late)
    return 2 if failed else 0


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


def narrowed(git: Callable[..., bytes], path: str, refs: tuple[str, str], top: str, here: str) -> str:
    """The PATH that narrows a diff for `path`: of a REF:path as a header of the diff spells it, REF one of `refs`, its
    path, which is from the root of the repository. Raises BadUse for another revision.
    """
    if os.path.exists(path) or not (split := split_rev_path(path)) or split[2]:
        return path
    ref, named, _ = split
    if ref not in refs:
        if not names_commit(git, ref):
            return path  # a file name with a colon
        raise BadUse(f"readdef: {quoted(path)}: a diff is narrowed by PATH, not REF:path; give {quoted(named)}")
    if not top or named.startswith(("./", "../")):
        return named
    return slashed(os.path.relpath(os.path.join(top, named), os.path.realpath(here)))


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
            raise BadUse(on_one_line(f"readdef: {start}: there are {len(changes)} changed files"))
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
            print(on_one_line(f"readdef: {named} is not {among}; going on from {onward}"))
            return changes[at:]
    print(on_one_line(f"readdef: {named} is not {among}, and no changed file comes after it"))
    return []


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
    head = on_one_line(f"readdef: {why}; {len(left)} changed files not printed")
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


same_build("4d157cd6681ee167")
