# Security

## What readdef does on your machine

- It reads the files under the paths you name, and the ignore files that apply to them, git's global excludes file among
  them.
- Naming a path does not keep it inside that path:
  - a name that is not found there is searched in the git repository of a path, else in the working folder, and its
    definition may be printed;
  - `--callers`, and `calls` of the MCP server, also search the rest of the working folder's repository (or the working
    folder itself) when paths are given;
  - for a path that is not there, the nearest folder above it may be searched, and files of the same name are looked for
    in the working folder or its repository;
  - a path with a folder that is not there, such as `forms/fields.py`, reads the one file below the working folder that
    ends with it, such as `django/forms/fields.py`. With `paths` of the MCP server only a file in them is read this way,
    or one beside or above them, up to the root of their git repository (never past a folder outside a repository, or
    to a root that holds a home folder). A rule that judges the arguments sees the short path only. No hidden file,
    ignored file or link is read this way;
  - `REF:path` reads the history of the repository of the working folder, of an absolute path, of the file, or of the
    `paths` or other arguments, so committed files that are deleted, ignored or hidden now can be read. No program that
    such a repository's configuration names is run: only `git --version`, `git config`, `git rev-parse` and `git
    cat-file` run, with lazy fetching, every transport, the hooks folder (`core.hooksPath`), `fetch.bundleURI`, and
    `core.useGvfsHelper`, `gvfs.sharedCache` and `core.virtualFilesystem` (of Microsoft's fork of git) switched off,
    so a partial clone does not fetch. A git that does not honour `GIT_NO_LAZY_FETCH` could still fetch, so with one
    nothing is read at a revision where git's config marks a partial clone (`extensions.partialclone`,
    `remote.*.promisor` or `remote.*.partialclonefilter`). It is honoured by git 2.45 and later and by 2.39.4, 2.40.2,
    2.41.1, 2.42.2, 2.43.4, 2.44.1 and the later releases of those series; any other version string, as a distribution's
    own, counts as a git that does not. Known limit with Microsoft's fork: an `objects/info/alternates` entry of `/` can
    still make it try to create the empty folder `/pack`, which needs write access to `/`.
- Allowing `readdef` without a prompt lets an agent read any file that you can read.
- It starts `ast-grep`, `rg` and, for `REF:path` and `--outline A..B`, `git`, each only from a folder that `PATH` gives
  as an absolute path.
- `--outline A..B` and `--outline A..` run `git` on the repository with external diff programs, textconv, filters,
  fsmonitor, the hooks folder, lazy fetching, every transport, `fetch.bundleURI`, `core.useGvfsHelper`,
  `gvfs.sharedCache` and `core.virtualFilesystem` switched off, and without writing its index. A partial clone is
  refused as for `REF:path`.
- What starts `git`, and with which settings, is in [`src/readdef_git.py`](src/readdef_git.py).
- It gives every `ast-grep` run a configuration of its own, so a project's `sgconfig.yml` is not used and no custom
  language library that it names is loaded.
- `READDEF_LANGUAGES` names [plug-in files](docs/languages.md#plug-ins). A grammar library that one names is native code
  that `ast-grep` loads and runs with your rights, on every file of its suffixes. The variable is the one way to
  name a plug-in, so keep a repository from setting it (as through an `.envrc` that you allow without reading it).
  With a plug-in, a run writes a configuration file in the system's temporary directory and removes it.
- It opens no network connection and writes only a temporary folder, which it removes, and Python's cache of the
  program. The folder stays behind when readdef is killed with `SIGKILL` or Python crashes; see
  [internals](docs/internals.md#the-temporary-folder).
- File names and source lines are printed as they are, terminal escape sequences included. In its messages, control
  characters in a path are escaped.

It is meant to be run on code you did not write, but it is no sandbox: the parsers of `ast-grep` read that code.

## Report a problem

Use **Report a vulnerability** on the repository's Security tab. Do not open a public issue.
