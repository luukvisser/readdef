"""Everything that starts git or reads its output; it holds no state and prints nothing."""

import contextlib
import os
import re
import stat
import subprocess
from collections import namedtuple
from collections.abc import Callable, Iterable

from readdef_text import (
    find_program,
    has_glob,
    on_one_line,
    quoted,
    said_path,
    same_build,
    slashed,
)


def repository(path: str) -> str | None:
    """The root of the git repository that holds `path`."""
    import pathlib  # noqa: PLC0415 - here: most runs need none, and loading it takes 5 ms

    real = pathlib.Path(os.path.realpath(path))
    return next((str(folder) for folder in (real, *real.parents) if os.path.exists(folder / ".git")), None)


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
        return on_one_line(f"readdef: git cannot open the repository for {ref}:{name}: {git_reason(listed)}")
    takes = "that takes git 2.45, or a security release since 2.39.4"
    return on_one_line(f"readdef: git may fetch in this partial clone, so {ref}:{name} is not read: {takes}")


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


def _start(
    command: list[str], env: dict[str, str], *, cwd: str | None = None, feed: bytes | None = None
) -> subprocess.CompletedProcess[bytes]:
    """Run git's `command` for at most 30 s, with `feed`, else nothing, as its input. Every start of git is here."""
    stdin = subprocess.DEVNULL if feed is None else None
    return subprocess.run(
        command, cwd=cwd, env=env, stdin=stdin, input=feed, capture_output=True, check=False, timeout=30
    )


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
        return None, on_one_line(f"readdef: the working folder is gone, so {ref}:{name} cannot be read")
    if ref.startswith("-") or path.startswith("-"):
        error = on_one_line(f"readdef: a ref or path may not start with '-': {ref}:{name}")
    elif (git_path := find_program("git")) is None:
        error = "readdef: git is not found on PATH"
    else:
        env = dict(os.environ)

        def git(*args: str) -> subprocess.CompletedProcess[bytes]:
            command = [git_path, *(part for setting in GIT_OFF for part in ("-c", setting)), *args]
            return _start(command, env, cwd=at)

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
                    return None, on_one_line(f"readdef: git cannot open the repository for {ref}:{name}: {why}")
            if refusal := fetch_refusal(git, ref, name):
                return None, refusal
            found = git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
            # A git that runs nothing, as the macOS stub without developer tools, exits 1 too, with a message.
            if found.returncode == 1 and not (found.stderr and git("--version").returncode):
                error = on_one_line(f"readdef: unknown revision: {ref}")
            elif found.returncode != 0:
                why = git_reason(found)
                error = on_one_line(f"readdef: git cannot open the repository for {ref}:{name}: {why}")
                if why.startswith("not a git repository ("):
                    error = "readdef: not a git repository"
                # The repository opens and the name alone does not resolve, as HEAD@{99}, past the end of the log. The
                # name of a commit that is corrupt does.
                elif (
                    not git("rev-parse", "--git-dir").returncode and git("rev-parse", "-q", "--verify", ref).returncode
                ):
                    error = on_one_line(f"readdef: unknown revision: {ref}")
            elif not read:
                blob = b""
            else:
                result = git("cat-file", "blob", f"{ref}:{path}")
                if result.returncode == 0:
                    blob = result.stdout
                elif git("cat-file", "-t", f"{ref}:{path}").stdout.strip() == b"tree":
                    error = on_one_line(f"readdef: {name} is a folder in {ref}: a REF:path takes one file")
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
            error = on_one_line(f"readdef: cannot run git: {ref}:{name}")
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
        return on_one_line(f"readdef: {path} is outside the repository")
    if "does not exist in" in why or "exists on disk, but not in" in why:
        glob = " (a REF:path takes one file, not a glob)" if has_glob(path) else ""
        return on_one_line(f"readdef: {path} is not in {ref}{glob}")
    return on_one_line(f"readdef: cannot read {ref}:{path}: {why}")


# quiet: git counts no lines for it, as for a file of the working tree that only has another time. edited: git counts
# lines added or removed, so its patch has hunks.
Change = namedtuple("Change", "status old_mode new_mode old_oid new_oid old new binary quiet edited")
HUNK = rb"(?m)^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@"  # of git diff


class GitError(Exception):
    """Git cannot do what was asked; the argument is the line to print."""


def open_diff(refs: Iterable[str], root: str | None, noted: Callable[[str], object]) -> Callable[..., bytes]:
    """_diff_git() for a diff of the revisions `refs`; a GitError when one does not name a commit of the repository of
    the current folder, which `noted` does not get.
    """
    for ref in refs:
        blob, error = git_blob(ref, ".", read=False)
        if blob is None:
            raise GitError(error)
    return _diff_git(root, noted)


def _diff_git(root_of_cwd: str | None, noted: Callable[[str], object]) -> Callable[..., bytes]:
    """A function that runs git for a diff and gives what it printed, raising GitError when git fails. `noted` gets the
    line of every failed run, also of one whose GitError is caught.

    What the repository's config names is not run: no external diff or textconv (the flags of the diff), no fsmonitor,
    no hook of the hooks folder, no fetch, no write of the index, and every clean, smudge and process
    filter is set to nothing.
    """

    def failed(line: str) -> GitError:
        noted(line)
        return GitError(line)

    git_path = find_program("git")
    if git_path is None:
        raise failed("readdef: git is not found on PATH")
    env = dict(os.environ)
    settings = ["--no-optional-locks", "-c", "core.fsmonitor=false"]
    settings += [part for setting in GIT_OFF for part in ("-c", setting)]
    # git diff writes the index to note new file times; an order file that the config names may be missing.
    settings += ["-c", "diff.autoRefreshIndex=false", "-c", "diff.orderFile=/dev/null"]

    def git(*args: str, accept: tuple[int, ...] = (0,), feed: bytes = b"") -> bytes:
        try:
            done = _start([git_path, *settings, *args], env, feed=feed)
        except (OSError, subprocess.TimeoutExpired):
            raise failed("readdef: cannot run git for the diff") from None
        if done.returncode not in accept:
            why = git_reason(done)
            if NO_OBJECT.search(why) and git("config", "--includes", "--get-regexp", PARTIAL_KEYS, accept=(0, 1)):
                why += PARTIAL_NOTE
            raise failed(on_one_line(f"readdef: git: {why}"))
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


# The git diff of the diff outline; its output does not depend on the repository's config for these.
DIFF = ("diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-relative", "--ignore-submodules=dirty", "-M")


def work_tree_of(git: Callable[..., bytes]) -> str:
    """The root of the working tree, "" when there is none."""
    return os.fsdecode(git("rev-parse", "--show-toplevel", accept=(0, 128))).rstrip("\r\n")


def commit_id(git: Callable[..., bytes], ref: str) -> str:
    """The id of the commit that `ref` names."""
    return git("rev-parse", "--verify", f"{ref}^{{commit}}").decode().strip()


def names_commit(git: Callable[..., bytes], ref: str) -> bool:
    """Whether `ref` names a commit."""
    try:
        git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    except GitError:
        return False
    return True


def raw_diff(git: Callable[..., bytes], revisions: list[str], specs: list[str]) -> bytes:
    """The raw entries and the line counts of the files of the diff under `specs`, as changes_of() reads them."""
    return git(*DIFF, "--raw", "--numstat", "--no-abbrev", "-z", *revisions, "--", *specs)


def index_entries(git: Callable[..., bytes], specs: list[str]) -> bytes:
    """The entries of the index under `specs`, all without one: tag, mode, id, stage and path from the root, ended by
    a NUL each.
    """
    return git("ls-files", "-v", "--stage", "--full-name", "-z", "--", *(specs or [":(top)"]))


def untracked_files(git: Callable[..., bytes], specs: list[str]) -> bytes:
    """The files under `specs`, all without one, that git does not track and does not ignore, ended by a NUL each."""
    return git("ls-files", "--others", "--exclude-standard", "-z", "--", *(specs or [":(top)"]))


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
            raise GitError(f"readdef: git: cannot read the object {oid}")
        size = int(head[2])
        blobs[oid] = out[end + 1 : end + 1 + size]
        at = end + size + 2
    return blobs


def refuse_work_tree(git: Callable[..., bytes], top: str) -> None:
    """Raise GitError when the repository's own config names `top` as its working tree and `top` does not lead back to
    the repository: core.worktree in a repository that someone else made may name any folder. A submodule's does lead
    back, by the .git file in it.
    """
    scopes = git("config", "-z", "--show-scope", "--get-all", "core.worktree", accept=(0, 1)).split(b"\0")[::2]
    if not {b"local", b"worktree"} & set(scopes):
        return
    own = git("rev-parse", "--absolute-git-dir")
    if git("-C", top, "rev-parse", "--absolute-git-dir", accept=(0, 128)) != own:
        where = quoted(os.fsdecode(own).rstrip("\r\n"))
        raise GitError(
            on_one_line(
                f"readdef: core.worktree of the repository {where} names {quoted(top)} as its working tree: not "
                "compared"
            )
        )


def batch_hunks(
    git: Callable[..., bytes], revisions: list[str], changes: list[Change]
) -> dict[str, list[tuple[int, int, int, int]]]:
    """The hunks of each of `changes`, by its new path, for the very pairs of files that the whole diff found. One git
    gives those that kept their path, with no rename detection; a renamed one takes a git of its own, as rename
    detection over some of the files can pair them in another way.
    """
    patch = [*DIFF, "-U0", "--inter-hunk-context=0", "--submodule=short", "--src-prefix=a/", "--dst-prefix=b/"]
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
            raise GitError(f"readdef: git: cannot read the object {oid}")
        sizes[oid] = int(words[2])
    if len(sizes) < len(oids):
        raise GitError(f"readdef: git: cannot read the object {oids[len(sizes)]}")
    return sizes


def from_root(path: str, top: str) -> str:
    """`path`, relative to the current folder or absolute, from the root `top` of the repository. Symlinked folders are
    followed, as git follows none.
    """
    if not top:
        return slashed(os.path.normpath(path))
    head, base = os.path.split(os.path.normpath(path))
    real = os.path.join(os.path.realpath(head or "."), base)
    return slashed(os.path.relpath(real, os.path.realpath(top)))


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
        with contextlib.suppress(GitError):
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
        with contextlib.suppress(GitError):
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


same_build("4d157cd6681ee167")
