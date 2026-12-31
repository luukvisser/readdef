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
    in the working folder or its repository.
- Allowing `readdef` without a prompt lets an agent read any file that you can read.
- It starts `ast-grep`, `rg` and, for `REF:path`, `git`, each only from a folder that `PATH` gives as an absolute path.
- It gives every `ast-grep` run a configuration of its own, so a project's `sgconfig.yml` is not used and no custom
  language library that it names is loaded.
- It opens no network connection and writes only a temporary folder, which it removes, and Python's cache of the
  program. The folder stays behind when readdef is killed with `SIGKILL` or Python crashes; see
  [internals](docs/internals.md#the-temporary-folder).
- File names and source lines are printed as they are, terminal escape sequences included. In its messages, control
  characters in a path are escaped.

It is meant to be run on code you did not write, but it is no sandbox: the parsers of `ast-grep` read that code.

## Report a problem

Use **Report a vulnerability** on the repository's Security tab. Do not open a public issue.
