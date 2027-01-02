"""The follow-up after a miss, the same rule for every tool: ask it again with what its own output names.

A tool that misses a name often says where else to look: a list of the definitions it did not print, of the files that
match, or of the folders that hold them. An agent picks the entry it wants from that list and asks the same tool for
it. That pick is the only knowledge of the answer used here: an entry counts when its file is the wanted one, or for a
folder when the folder holds it. A tool whose output names no such entry gets no follow-up, and the search fallback
stands. A follow-up that still misses may name the next one (folder, then file); no request is made twice.

What is read from each tool's output:

    readdef      "== path:a-b" entries, asked as `readdef NAME FILE`; else the "by folder:" line
    ast-outline  "# note: N definitions of 'x' - re-run against one file: path (kind La-b), ...", asked as
                 `ast-outline show FILE NAME`
    probe        "File: path" blocks, asked as `probe extract FILE#NAME`
    tilth        "path:a-b" headings and "path (n)" lines, asked with the file as --scope and --expand as large as
                 the number of entries it listed for that file, at most 10
    octocode     "path:a-b: method name (...)" rows, those ranges asked with `localFetch`; else the "# next:" call
                 of a paged listing
    pitlane      a result of `locate_code` in the wanted file, asked again within that file with the largest limit
    cona         "path:a-b  (name)" headings and the "also matched:" line, asked as `cona show --all path:name`
    sem          the files of "is ambiguous (N matches)", asked with the file as `in`
"""

import collections
import os
import re

STEPS = 2  # folder, then file
PAGES = 10  # the most further pages of a paged listing that are read
NEXT_PAGE = r"(?m)^# next: octocode-mcp structureSearch '(\{\"cursor\":\"[^\"]+\"\})'"
# (path, "a-b:name") of one row of octocode's listing: "path:a-b: method name (parent A)".
OCTOCODE_ROW = r"(?m)^(\S+?):(\d+(?:-\d+)?: (?:function|method|constructor|property) \S+)"


def same(listed, base, file):
    """Whether `listed`, a path as a tool prints it (from the sample folder or from a folder of `base`, a tuple),
    is `file`."""
    if os.path.isabs(listed):
        listed = os.path.relpath(listed)
    return file in (os.path.normpath(listed), *(os.path.normpath(os.path.join(folder, listed)) for folder in base))


def _entries(tool, text, name):
    """{path as printed: number of entries} of the definitions or files the output of `tool` names."""
    found = collections.Counter()
    if tool == "readdef":
        for path in re.findall(r"(?m)^== (.+?):\d+(?:-\d+)?(?: .*)?$", text):
            found[path] += 1
    elif tool == "ast-outline":
        for line in re.findall(r"(?m)^# note: \d+ definitions of .*re-run against one file: (.*)$", text):
            for path in re.findall(r"(?:^|, )(\S+) \([^()]*L\d+-\d+\)", line):
                found[path] += 1
    elif tool == "probe":
        for path in re.findall(r"(?m)^File: (.+)$", text):
            found[path.strip()] += 1
    elif tool == "tilth":
        for path in re.findall(r"(?m)^### (\S+?):\d+", text):
            found[path] += 1
        for path, count in re.findall(r"(?m)^(\S+) \((\d+)\)$", text):
            found[path] = max(found[path], int(count))
        for path, numbers in re.findall(r"(?m)^([^\s:#]+):(\d+(?:,\d+)*)$", text):
            found[path] = max(found[path], len(numbers.split(",")))
    elif tool == "octocode":
        for path, symbol in re.findall(OCTOCODE_ROW, text):
            if symbol.split()[-1] == name:
                found[path] += 1
    elif tool == "pitlane":
        for path in re.findall(r'"file":\s*"([^"]+)"', text):
            found[path] += 1
    elif tool == "cona":
        for path in re.findall(rf"(?m)^(\S+?):\d+-\d+  \({re.escape(name)}\)$", text):
            found[path] += 1
        for line in re.findall(r"(?m)^also matched: (.*)$", text):
            for path in re.findall(rf"(?:^|, )[^,]*?\b{re.escape(name)} (\S+?):\d+", line):
                found[path] += 1
    elif tool == "sem":
        for paths in re.findall(r"is ambiguous \(\d+ matches\)\. Pass file_path to pick one: (.+)", text):
            found.update(paths.strip().split(", "))
    return found


def target(tool, text, name, file, base):
    """What the output names that leads to `name` in `file`: (file or folder to ask for, entries listed), (the next
    page of the listing, None), or None.

    `base` is the folder the tool's own paths may be relative to. The file or folder returned is relative to the sample
    folder.
    """
    for path, count in _entries(tool, text, name).items():
        if same(path, base, file):
            return file, count
    if tool == "octocode" and (page := re.search(NEXT_PAGE, text)):
        return page[1], None  # a page: the count tells it from a file or folder
    if tool == "readdef":
        holding = []
        for line in re.findall(r"by folder: (.*?);", text):
            for folder, count in re.findall(r"(?:^|, )(\S+?) \((\d+)\)", line):
                folder = os.path.normpath(folder)
                if file.startswith(folder + "/"):
                    holding.append((len(folder), folder, int(count)))
        if holding:
            _, folder, count = max(holding)
            return folder, count
    return None


def octocode_rows(text, name, file, base):
    """The line ranges octocode's listing gives for `name` in `file`, as `localFetch` takes them."""
    ranges = []
    for path, symbol in re.findall(OCTOCODE_ROW, text):
        lines, _, found = symbol.split()
        lines = lines.removesuffix(":")
        if found == name and same(path, base, file):
            first, _, last = lines.partition("-")
            ranges.append({"startLine": int(first), "endLine": int(last or first)})
    return ranges
