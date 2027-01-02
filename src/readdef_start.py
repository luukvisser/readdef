"""The installed commands. `readdef` starts readdef_core.py as the start file `readdef` beside this one does,
`readdef-mcp` starts readdef_mcp.py."""

import io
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


def incomplete_text(e: Exception) -> None:
    """One line and exit 2 when readdef_text, which says what is wrong with the others, cannot be imported."""
    if isinstance(e, (MemoryError, OSError, RecursionError)):
        raise e  # no damage of the file, and the traceback says what it is
    if isinstance(sys.stdout, io.TextIOWrapper):  # a path that the code page lacks must not end in a traceback
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n")
    missing = isinstance(e, ModuleNotFoundError) and e.name == "readdef_text"
    state = "missing" if missing else "cut off or damaged"
    cause = "" if missing else f" ({type(e).__name__}: {e})"
    print(f"readdef: readdef_text.py is {state} beside {os.path.realpath(__file__)}{cause}; install all files")
    sys.exit(2)


def main() -> None:
    clean_path()
    use_bundled_ast_grep()
    try:
        from readdef_text import check_whole, refusing  # noqa: PLC0415 - after sys.path is cleaned
    except Exception as e:
        incomplete_text(e)

    def command() -> None:
        import readdef_core  # noqa: PLC0415

        check_whole()  # before cli(): a copy of it that is cut off could end without a word
        readdef_core.cli()

    refusing(command, os.path.realpath(__file__))


def mcp() -> int:
    clean_path()
    # The Python that the server starts for a call must not take a module from the searched project either.
    os.environ.pop("PYTHONPATH", None)
    # The server runs the core beside it without starting the readdef command: with its ast-grep.
    use_bundled_ast_grep()
    import readdef_mcp  # noqa: PLC0415 - after sys.path is cleaned

    return readdef_mcp.main()
