# Internals

How readdef works inside. None of this is needed to use it.

![A coding agent calls the MCP server, which runs readdef, or runs the command in its shell; readdef picks the files, parses them and prints whole definitions](assets/architecture.svg)

## Choosing the files

ast-grep gets only the files of a folder that hold a `NAME` as a word, as ripgrep finds them. When ripgrep cannot choose
them, ast-grep walks the folder and reads the ignore files its own way, so `.rgignore` does not count then; in a folder
of no repository where that would read more than the ignore files leave, readdef reads the files that ripgrep lists
instead. A name or call lookup and `--outline` do not search a file whose path is not UTF-8, and say so for code.

In a folder of no repository, a `.gitignore` above it does not count inside a repository below it. readdef finds those
repositories with one more walk and searches each as a repository; one that such a `.gitignore` leaves out as a whole
stays out, and so does one whose `.git` is a symlink when the ignore files leave none of its files.

ripgrep 14 reads some patterns of an ignore file wrong when it searches below the folder of that file. So ripgrep
searches from the root of the git repository, or from a folder above with an ignore file that counts, only on the way to
the named folder and in it. A pattern with a `/` in git's global excludes file counts from the repository's root; in a
repository below the searched folder it may not count, which shows more than git would.

## Programs it starts

readdef starts `ast-grep`, `rg` and, for `REF:path` and `--outline A..B`, `git`. Each runs only from a folder that `PATH` gives as an
absolute path, so a program of that name in the working folder or in a searched one does not run, unless `PATH` names
that folder so. The `ast-grep` installed with readdef, beside the command, comes first.

## The temporary folder

readdef gives every ast-grep run a configuration of its own, so a project's `sgconfig.yml` plays no part: one in a
temporary folder, or an empty one. The empty one serves the search for the statement around a line, the search outside
the given paths, the reading of comments in JSX, and the runs over named files that are not C or C++ and have a suffix.
It is `/dev/null`; on Windows it is an empty file in the temporary folder.

ast-grep leaves out what an `ast-grep-ignore` comment covers, so it gets a copy of such a file, from the temporary
folder, with that word changed.

The temporary folder is removed when readdef ends, also on a signal that would end it, unless the signal was ignored
when readdef started. `SIGKILL` and a crash of Python itself leave it behind, with the copies in it; so do `SIGSEGV`,
`SIGBUS`, `SIGFPE`, `SIGILL` and `SIGTRAP`.

When no temporary folder can be written, other languages are searched as usual, but `.h` files are read as C and there
is no second read of C and C++, and readdef says so. On Windows ast-grep then has no configuration it can read, and the
search fails.

## C and C++

C and C++ are read without the preprocessor, and the parser does not know macros. So readdef reads a file that holds a
`NAME` a second time, from a temporary copy with blanks for comments, preprocessor lines, macros in all capitals (three
characters or more) and each branch of an `#if` but the first that is not `#if 0`. It finds a `#define` by itself: a
comment in it does not end it, but a comment of several lines behind its last code is not part of it.

What is printed is always your file. readdef counts the braces of a printed block twice, with and without the lines that
the second read leaves out. When neither count matches, a line says that the block may be cut short or run too long.
Where the two reads differ about where a block ends, one count that does not match is enough for that line.

## The warning about code that does not parse

A printed block that holds a node the parser could not read gets a line that names a line near it. It is not given for C
or C++, where valid code holds such nodes often. In Python it is not given when the running Python compiles the file, or
the one statement the node sits in: then it is valid syntax that the parser does not know yet.

## After a crash of ast-grep

When ast-grep crashes or runs out of memory, readdef searches what that run was given again in halves, until the file
that does it is alone, and prints what it finds in the others. After 50 such runs it halves no more. A folder that
ast-grep walks itself is not split: the line names it, and readdef exits with 2.

## The MCP server

A worker forked from the server keeps readdef's modules imported, their patterns compiled and their imports loaded. It
runs the same code with the same limit, environment and cleanup as the command.

Where the server does not fork, it starts a Python for each call, which runs the request that the server read: with
`READDEF_STAY_ALIVE=0`, without `os.fork` (Windows), and when the modules cannot be imported, with a warning on stderr.
Once one of their files is replaced on disk, as by an upgrade, every call is answered with the request to restart the
server, whose own code is still that from before.

A client that does not read its replies stalls no call. A call is ended with `SIGTERM`, on which readdef removes its
temporary folder; what still runs half a second later is killed and waited for another half second, 1.0 s in total.
Windows has no such signal: `taskkill` ends the call with everything it started, and its temporary folder stays
behind; the wait there is 2.5 s at most. A process that outlives the wait is reaped later. A server killed with `SIGKILL` cannot do any of
this: on Linux its workers, or the Python it started for a call, and their `ast-grep` die with it, but an `rg` or `git`
that one of them had started runs until it ends by itself, and a temporary folder stays behind. Elsewhere its calls run
until they end by themselves.

A server that forks is a single thread and forks only from it. One that does not uses threads to wait on stdin, stdout
and the calls' pipes, as Windows cannot watch pipes with a selector.
