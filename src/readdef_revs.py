"""REF:path, split, and the temporary file of its blob; it starts no git itself."""

import contextlib
import json
import os
import re
import shutil

from readdef_git import git_blob, repository
from readdef_source import looks_like_path
from readdef_state import CALL, BadUse
from readdef_text import (
    as_argument,
    cannot_read,
    lazy,
    on_one_line,
    quoted,
    said_path,
    same_build,
    shown,
    slashed,
)

LOCATION = lazy(r"(.*?[^:]):(-?\d+(?::\d+|-\d*)?(?:,-?\d+(?::\d+|-\d*)?)*):?", re.S)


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
    return on_one_line(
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
            return None, on_one_line(f"readdef: {ref}:{shown(path)}: not in a git repository"), None, path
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
            line = on_one_line(f"readdef: {ref}:{shown(path)} is not compared with the repository {said_path(top)}: ")
            CALL.rev_unread[line + why.removeprefix("readdef: ")] = None
        if ours is not None:
            return ours, "", None, path
        (blob, (top, inside)), *_ = found.items()
        return blob, "", top, inside
    if found:
        where = ", ".join(said_path(top) for top, _ in found.values())
        error = on_one_line(f"readdef: {ref}:{path} differs between the repositories {where}: give its absolute path")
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
        raise BadUse(on_one_line(f"readdef: cannot write the blob of {spelled}: {cannot_read(e)}")) from None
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


same_build("4d157cd6681ee167")
