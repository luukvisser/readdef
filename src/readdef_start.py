"""The installed commands. `readdef` starts readdef_core.py as the start file `readdef` beside this one does,
`readdef-mcp` starts readdef_mcp.py."""

import os
import sys


def clean_path() -> None:
    # The start file runs with `python3 -I`. An installer writes its own command without that: leave PYTHONPATH out, so
    # that no file of the searched project stands for a module of Python's.
    paths = os.environ.get("PYTHONPATH")
    if paths:
        dropped = {os.path.abspath(path) for path in paths.split(os.pathsep)}
        sys.path[:] = [path for path in sys.path if os.path.abspath(path) not in dropped]


def beside(name: str) -> str | None:
    """The program `name` that is beside the command or the interpreter, or None."""
    if os.name == "nt":
        name += ".exe"
    for folder in (os.path.dirname(os.path.realpath(sys.argv[0])), os.path.dirname(sys.executable)):
        if os.path.isfile(os.path.join(folder, name)):
            return os.path.join(folder, name)
    return None


def use_bundled_ast_grep() -> None:
    """Put the folder of the ast-grep installed with this package first on PATH.

    It is beside the command, a folder that is not on PATH after `uv tool install`. It comes before any other: the
    version is the one this package asks for.
    """
    ast_grep = beside("ast-grep")
    if ast_grep:
        os.environ["PATH"] = os.path.dirname(ast_grep) + os.pathsep + os.environ.get("PATH", os.defpath)


def main() -> None:
    clean_path()
    use_bundled_ast_grep()
    import readdef_core  # noqa: PLC0415 - after sys.path is cleaned

    readdef_core.cli()


def mcp() -> int:
    clean_path()
    # The readdef that the server starts must not take a module from the searched project either.
    os.environ.pop("PYTHONPATH", None)
    if not os.environ.get("READDEF_BIN"):  # a set READDEF_BIN keeps the server on the subprocess backend
        if os.environ.get("READDEF_STAY_ALIVE") == "1":
            # The server's workers run the core beside it, which is the one this readdef starts: with its ast-grep.
            use_bundled_ast_grep()
        elif readdef := beside("readdef"):
            os.environ["READDEF_BIN"] = readdef
    import readdef_mcp  # noqa: PLC0415 - after sys.path is cleaned

    return readdef_mcp.main()
