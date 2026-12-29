# Security

## What readdef does on your machine

- It reads the files under the paths you name, git's global ignore settings, and, for a name or path that is not
  found, the working folder or the whole git repository it is in, to suggest the files with the same name.
- It starts `ast-grep` and `rg`, found on `PATH`.
- It opens no network connection and writes only a temporary folder, which it removes, and Python's cache of the program.
  The folder stays behind when readdef is killed with `SIGKILL` or Python crashes; what that means for the MCP server
  is in [the reference](docs/reference.md#mcp-server).
- It gives `ast-grep` a configuration of its own, so a project's `sgconfig.yml` is not used.

It is meant to be run on code you did not write, but it is no sandbox: the parsers of `ast-grep` read that code.

## Code scanning

CodeQL's default setup is enabled for this repository on GitHub. It needs nothing in this repository: no workflow
file and no build step for Python.

## Report a problem

Use **Report a vulnerability** on the repository's Security tab. Do not open a public issue.
