"""The outline of files and folders, --outline FILE; it does not compare revisions."""

import os
import sys

from readdef_args import (
    USAGE,
    diff_range,
    expand_glob_args,
    lines_asked,
    pattern_words,
    spots_of,
    unknown_option,
    valid_name,
)
from readdef_blocks import left_out_line, md_outline_lines, outline_lines, switched_note
from readdef_defs import outline
from readdef_files import (
    folder_lists,
    name_paths,
    names_by_folder,
    rule_skipped,
    say_not_listed,
    say_rg_errors,
    source_first,
)
from readdef_find import say_not_utf_8
from readdef_limit import MAX_CHARS, OVER_CHARS, max_chars
from readdef_missing import missing_path
from readdef_revs import LOCATION
from readdef_source import MARKDOWN, PATH_SUFFIXES, language_of
from readdef_state import CALL, BadUse, Def, rev_display
from readdef_text import (
    check_whole,
    has_glob,
    normalized,
    not_stdin,
    one_line_name,
    quoted,
    same_build,
    shown,
)


def outlined(argv: list[str], typed: list[str] | None = None) -> int:  # noqa: PLR0911 - one per way to end
    """`readdef --outline FILE...`: the definitions of each file, with their line ranges and headers, without their
    bodies, in one of two styles — signatures (the header) or names (the name alone). A FILE may be a glob, as in
    the other forms; a folder, named or matched by a glob, outlines the files a folder search reads, skipping
    silently the types readdef does not cover and the files without definitions. Without a
    style flag readdef picks: signatures for a named file, names for a folder's files, and names throughout when
    the signatures would not fit the size limit, with one line saying so and how to get signatures. --names and
    --signatures force a style, which is never switched; a forced style that does not fit is capped as usual. Bad
    use — no FILE, a name, `-e`, `--near` or FILE:LINE — gets one line saying what to give instead, not the usage.
    Exit 0 when every named file holds a definition or heading, 1 when one holds none, 2 on bad use, a file that
    is not there or not searched, or a failed search.
    """
    if argv[:1] in (["-h"], ["--help"]):
        print(USAGE)
        return 0
    # The style flags are taken out before globs are expanded, so a glob that matches a file named --names or
    # --signatures outlines that file instead of setting the style. The word after -e is the text searched for,
    # never a flag.
    style: str | None = None  # "names" or "signatures" forced by the caller; None: readdef picks
    rest: list[str] = []
    items: list[tuple[str, bool]] = []  # (path, is_folder) in the order given, one per real file or folder
    seen: set[str] = set()
    whole: set[str] = set()  # real paths given without lines
    ranged: dict[str, tuple[list[str], list[tuple[int, int]]]] = {}  # real path -> the lines given, as typed and read
    lost: list[str] = []
    try:
        texts = pattern_words(argv)
        for i, arg in enumerate(argv):
            if arg in ("--names", "--signatures") and i not in texts:
                forced = arg[2:]
                if style is not None and style != forced:
                    raise BadUse('readdef: choose one of --names and --signatures, not both (MCP: "style")')
                style = forced
            else:
                rest.append(arg)
        texts = pattern_words(rest)
        if ranges := [arg for i, arg in enumerate(rest) if i not in texts and diff_range(arg)]:
            if len(ranges) > 1:
                raise BadUse(f"readdef: give one range, not {' and '.join(map(quoted, ranges))}")
            others = list(rest)
            others.remove(ranges[0])
            from readdef_diff import diff_outline  # noqa: PLC0415 - here: only some calls need diff

            check_whole()

            return diff_outline(ranges[0], others, style)
        for arg in expand_glob_args(rest, keep_names=False, with_folders=True):
            if os.path.isfile(arg) or os.path.isdir(arg):
                path = not_stdin(arg)
                real = os.path.realpath(path)
                whole.add(real)
                if real not in seen:  # one outline per real file or folder, the first spelling kept
                    seen.add(real)
                    items.append((path, os.path.isdir(arg)))
            elif arg == "-e":
                # -e with --outline: the modes do not go together; without --outline the call is the -e form,
                # whose word after -e is the text searched for, so the suggested command keeps it.
                if rest[-1] == "-e":  # no pattern after -e: there is no -e command to suggest
                    raise BadUse(
                        "readdef: --outline does not go with -e; give files to outline, or search with readdef -e"
                        ' PATTERN FILE (MCP: "pattern")'
                    )
                command = "readdef " + " ".join(quoted(a) for a in rest)
                # the flag the caller gave, not one aliases() added: --outline when it was typed, else the style flag
                drop = "--outline" if not typed or "--outline" in typed else typed[-1]
                raise BadUse(
                    f'readdef: --outline does not go with -e; drop {drop}: {command} (MCP: give it in "pattern")'
                )
            elif arg == "--near":
                raise BadUse("readdef: --near does not go with --outline")
            elif m := LOCATION.fullmatch(arg):
                if all(last is None for _, last in spots_of(m[2])):
                    # a FILE:LINE: the definition around it is read without --outline, as a plain location
                    raise BadUse(
                        f"readdef: --outline takes a file or FILE:A-B; for the definition around a line use readdef"
                        f' {quoted(arg)} (MCP: give it in "locations")'
                    )
                if os.path.isdir(m[1]):
                    raise BadUse(f"readdef: --outline takes a line range of a file, not of the folder {quoted(m[1])}")
                if not os.path.isfile(m[1]):
                    lost.append(m[1])
                    continue
                path = not_stdin(m[1])
                real = os.path.realpath(path)
                typed_lines, spans = ranged.setdefault(real, ([], []))
                typed_lines.append(m[2])
                spans.extend(lines_asked(path, m[2]))
                if real not in seen:
                    seen.add(real)
                    items.append((path, False))
            elif has_glob(arg):
                lost.append(arg)  # a glob that matches nothing: missing_path says no file matches, not a name
            elif "/" in arg or os.sep in arg or os.path.splitext(arg)[1][1:] in PATH_SUFFIXES:
                lost.append(arg)  # a path that is not there, reported below and searched past
            elif arg[:1] == "-":
                # an option readdef does not know; the suggestion keeps the style flag, which stands apart from rest
                raise BadUse(unknown_option(arg, ["--outline", *([f"--{style}"] if style else []), *rest]))
            elif valid_name(arg):
                # a name: --outline takes files only; the plain form prints the definition
                raise BadUse(
                    f"readdef: --outline takes files, not the name {quoted(arg)}; for its definition use readdef"
                    f' {quoted(arg)} (MCP: give it in "names")'
                )
            else:
                raise BadUse(
                    f"readdef: --outline takes files, not {quoted(arg)}; give a file, e.g. readdef --outline a.py"
                    ' (MCP: "outline": ["a.py"])'
                )
        if not items and not lost:
            raise BadUse('readdef: --outline needs a file, e.g. readdef --outline a.py (MCP: "outline": ["a.py"])')
    except BadUse as e:
        print(e)
        return 2
    said = missing_path(lost)  # a glob that matches no file says so, not that there is no such file
    # Beside an argument that is not there, a folder is where that file was looked for: it is not outlined whole.
    left_out = [path for path, is_folder in items if is_folder] if lost else []
    items = [item for item in items if item[0] not in left_out]
    if not items:
        print(said[lost[0]])
        return 2
    if left_out:
        print(f"readdef: not outlined beside an argument that is not there: {' '.join(map(one_line_name, left_out))}")
    for arg in lost:
        print(said[arg])
    name_paths(path for path, _ in items)
    # A folder outlines the files a folder search reads, minus what is already outlined: named files win wherever
    # they are given, and earlier folders win over later ones. A folder with no files says so.
    named = {os.path.realpath(path) for path, is_folder in items if not is_folder}
    emitted = set(named)
    direct = {os.path.realpath(arg) for arg in rest if os.path.isdir(arg)}  # named, not matched by a glob
    expanded: list[tuple[str, bool]] = []  # (file, from_folder), in the order given
    failed = bool(lost)
    lists = folder_lists([path for path, is_folder in items if is_folder])
    for path, is_folder in items:
        if not is_folder:
            expanded.append((path, False))
            continue
        # A folder search reads only the file types readdef covers; the others are skipped silently, not reported
        # one by one, so they cannot push the definitions out or fail the call. A folder a glob matched that holds
        # no covered files is skipped silently too; a named folder says so, as before.
        listed, errors = lists[path]
        if listed is None:
            failed = True
            say_not_listed([path], errors)
            continue
        files = source_first(f for f in listed if language_of(f) or f.lower().endswith(MARKDOWN))
        say_rg_errors(errors)
        failed |= not all(map(rule_skipped, errors))
        new = []
        for file in files:
            real = os.path.realpath(file)
            if real not in emitted:
                emitted.add(real)
                new.append(file)
        if not files and os.path.realpath(path) in direct:
            failed = True
            print(f"readdef: {one_line_name(path)} is a folder with no files to outline")
        expanded.extend((file, True) for file in new)
    code_items = [(path, from_folder) for path, from_folder in expanded if not path.lower().endswith(MARKDOWN)]
    md_items = [(path, from_folder) for path, from_folder in expanded if path.lower().endswith(MARKDOWN)]
    defs_of: dict[str, list[Def]] = {}
    md_of: dict[str, list[str]] = {}
    unsearched: set[str] = set()
    odd = [path for path, _ in code_items if shown(path) != path]  # ast-grep panics on a name that is not UTF-8
    if odd:
        say_not_utf_8(odd, "not searched")
        failed = True
        code_items = [item for item in code_items if item[0] not in odd]
    if code_items:
        result = outline([path for path, _ in code_items], variables=True)
        if result is None:
            return 2
        defs, cut, unsearched, crashed, _ = result
        code_paths = {normalized(path) for path, _ in code_items}
        failed |= bool(cut) or bool(unsearched) or bool(crashed & code_paths)
        defs_of = {path: defs[path] for path, _ in code_items}
    unsearched |= set(odd)
    ranged = {real: asked for real, asked in ranged.items() if real not in whole}
    spots: dict[str, str] = {}  # a path given with lines -> what follows it
    for path, from_folder in expanded:
        if not from_folder and ranged and (asked := ranged.get(os.path.realpath(path))):
            spots[path] = f":{','.join(asked[0])}"
    spans_of = {path: ranged[os.path.realpath(path)][1] for path in spots}
    for path, spans in spans_of.items():
        if path in defs_of:  # those that start or end in the lines asked for, and those around them
            defs_of[path] = [d for d in defs_of[path] if any(d.first <= b and a <= d.last for a, b in spans)]
    for path, _ in md_items:
        lines = md_outline_lines(path, spans_of.get(path))
        if lines is None:
            failed = True
            unsearched.add(path)
        else:
            md_of[path] = lines
    nothing = False
    # (path, signatures text, names text, from a folder), in the order given; a text is None when that style is
    # not computed — forced the other way, or not needed for the automatic pick. A Markdown heading and a
    # no-definitions line read the same in both styles.
    blocks: list[tuple[str, str | None, str | None, bool]] = []
    for path, from_folder in expanded:
        if path in spots and path not in unsearched and not (md_of.get(path) or defs_of.get(path)):
            nothing = True
            line = f"readdef: no definitions found in {one_line_name(rev_display(path))}{spots[path]}\n"
            blocks.append((path, line, line, from_folder))
            continue
        if path in md_of:
            text = "\n".join(md_of[path]) + "\n"
            blocks.append((path, text, text, from_folder))
            continue
        defs = defs_of.get(path)
        if defs:
            # Signatures only where they may be shown — forced, or picked for a named file — and names unless
            # forced away: under --names no signature is computed at all.
            sig = (
                None
                if style == "names" or (style is None and from_folder)
                else "\n".join(outline_lines(path, defs, names_only=False)) + "\n"
            )
            names = None if style == "signatures" else "\n".join(outline_lines(path, defs, names_only=True)) + "\n"
            blocks.append((path, sig, names, from_folder))
        elif path in defs_of and path not in unsearched and not from_folder:
            # a named file searched without definitions; of one not searched, the line that says why is already
            # printed. A folder's files without definitions are skipped silently, so they cannot push the
            # definitions of the other files out either.
            nothing = True
            line = f"readdef: no definitions found in {one_line_name(path)}\n"
            blocks.append((path, line, line, from_folder))
    if not blocks and not failed and not nothing:
        # every file came from a folder and holds no definitions: one line, not one per file
        print("readdef: no definitions found")
        nothing = True
    # The style of each block: forced by the caller, or readdef's pick — signatures for a named file, names for a
    # file a folder gave. An automatic outline whose signatures would not fit the size limit shows names
    # throughout and says so; a forced style is never switched.
    code = 2 if failed else 1 if nothing else 0
    cap = max_chars() or MAX_CHARS
    try:
        pos = sys.stdout.tell()  # what the messages above printed; outlined() runs inside answer()'s redirect
    except OSError:  # a stdout that cannot tell where it is: no room is assumed, every block is named below
        pos = cap
    chosen: list[str] = []
    names_alone: list[bool] = []  # for each of them, whether it has names alone
    for _, sig, names, from_folder in blocks:
        if style == "signatures":
            text, in_names = sig, False
        elif style == "names":
            text, in_names = names, True
        else:
            text, in_names = (names, True) if from_folder else (sig, False)
        assert text is not None  # computed for the style above, for every block
        chosen.append(text)
        names_alone.append(in_names)
    # The outline of named files may cross the limit, as a definition may; one of a folder or glob, or one after
    # definitions, may not.
    named_only = not any(os.path.isdir(arg) or (has_glob(arg) and not os.path.exists(arg)) for arg in rest)
    hard = not named_only or CALL.sources or "READDEF_MAX_CHARS" in os.environ
    over = cap if hard else max(cap, OVER_CHARS)
    note = ""

    def held_line(left: list[int]) -> str:
        """The line naming the blocks in `left`, with the command that prints them in the style they were shown."""
        paths = [(blocks[i][0], spots.get(blocks[i][0], "")) for i in left]
        return left_out_line(cap, paths, all(names_alone[i] for i in left))

    # The size limit: of named files, whole blocks that do not fit are held back and named in one line with the
    # command that prints them in the style shown; a folder or glob outline that does not fit names its files instead.
    def fit(given: list[str]) -> list[int]:
        """The blocks of `given` that do not fit, in file order; the lines naming them must fit too."""
        left: list[int] = []
        reserve = 0
        for _ in range(len(blocks) + 2):  # the naming lines grow as blocks move between printed and left
            room = cap - pos - reserve
            crossed = False  # a block was taken past the limit: nothing follows it
            left = []
            for i, block in enumerate(given):
                size = len(block)
                if not crossed and (size <= room or (room > 0 and size <= room + over - cap)):
                    crossed = size > room
                    room -= size
                else:
                    left.append(i)
            line = held_line(left) if left else ""
            if len(note) + len(line) <= reserve:
                break
            reserve = len(note) + len(line)
        return left

    switched = (
        style is None
        and any(sig != names and not from_folder for _, sig, names, from_folder in blocks)
        and pos + sum(map(len, chosen)) > cap
        and (over == cap or bool(fit(chosen)))
    )
    if switched:
        chosen = []
        for _, _, names, _ in blocks:
            assert names is not None  # computed unless signatures were forced, and switched implies not forced
            chosen.append(names)
        names_alone = [True] * len(blocks)
    note = switched_note(cap) if switched else ""
    if pos + sum(map(len, chosen)) + len(note) <= cap:
        left = []
    else:
        left = fit(chosen)
        if left and not named_only:
            # A folder or glob outline that does not fit gives the names of its files, without their definitions.
            # A file the caller named keeps its outline where that leaves room for the names.
            typed_files = {os.path.realpath(arg) for arg in rest if os.path.isfile(arg)} | set(ranged)
            head = (
                f"readdef: over {cap} characters; files named without their definitions, for those give a file or a"
                ' subfolder to --outline (MCP: "outline")\n'
            )
            room = cap - pos - len(head)
            kept: dict[str, str] = {}  # a path the caller named -> its outline
            for (path, *_), text in zip(blocks, chosen, strict=True):
                if os.path.realpath(path) in typed_files and len(text) <= room - cap // 4:
                    kept[path] = text
                    room -= len(text)
            listed = names_by_folder([path for path, _ in expanded if path not in kept], room)
            chosen, note, left = [*kept.values(), head + listed], "", []
        if blocks and len(left) == len(blocks) and (len(blocks) > 1 or CALL.sources):
            # Not one block fits whole: the first block prints its lines while they fit, and one line names every
            # file not printed whole, with the command that outlines them — no file is dropped without being named.
            held = held_line(list(range(len(blocks))))
            room = cap - pos - len(note) - len(held)
            taken: list[str] = []
            for row in chosen[0].splitlines(keepends=True):
                if len(row) > room:
                    break
                taken.append(row)
                room -= len(row)
            print("".join(taken), end="")
            print(note, end="")
            print(held, end="")
            return code
        if blocks and len(left) == len(blocks):
            left = []  # one file alone: all print, and the limit in answer() cuts them as it always has
    left_set = set(left)
    for i, text in enumerate(chosen):
        if i not in left_set:
            print(text, end="")
    print(note, end="")
    if left:
        print(held_line(left), end="")
    if over > cap and pos < cap and sys.stdout.seekable() and sys.stdout.tell() <= over:
        CALL.outline_limit = over  # answer() leaves it whole
    return code


same_build("4d157cd6681ee167")
