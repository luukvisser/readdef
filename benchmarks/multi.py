"""multi.py LANGUAGE ITEMS OUT: several functions asked for at once: bytes, calls, completeness and time per tool.

Run by run.py inside the tools container, from the folder that holds the sampled files. From the definitions that
size.py samples from, it draws groups of 2, 3, 5 and 10 names, within one file and spread over files of one project.
Each tool is asked in the best form its command line has:

    readdef      one call: `FILE:NAME,NAME...` per file, so each name is looked up in its own file only
    ast-outline  `show FILE NAME...`: one call per file
    probe        one call: `extract FILE#NAME...`
    tilth        `tilth A,B --scope FILE --expand=N`: one call per file, of at most 5 names, with the smallest N that
                 prints all that any N does; an agent cannot know N beforehand, so this is tilth's best case
    tilth-each   the same with one call per name: more calls, and fewer lines of where a name is used
    serena       find_symbol takes one name: one call per name
    octocode     one `structureSearch` for all names and files, one `localFetch` for their lines; 5 files per call
    pitlane      `locate_code` and `read_code_unit` take one name: two calls per name
    cona         one call: `cona show --all FILE:NAME...`
    sem          one `sem_find` with all names of a file; a second for the ids of names it finds several of there
    rg           one `rg -A 20` with a pattern per name, then reads on as in size.py

A name whose definitions a tool did not print whole is then fetched like the rg row, in one search for all of them.
The calls count too: the bytes of each tool's name and arguments as an agent writes them. A group's time is the sum of
its calls', the fastest of 3 rounds after one that warms the file cache; the reads of the rg row are not timed.
"""

import json
import pathlib
import random
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import time

import size
import speed
from tools import adapters, serena_mcp

SIZES = (2, 3, 5, 10)  # names per request
PLACES = ("one", "spread")  # within one file, or each name in another file
GROUPS = 10  # per language, size and place
TIMED = 3  # the first groups of each are timed
TILTH_NAMES = 5  # tilth takes at most this many names in one search
TOOLS = (*size.TOOLS[:4], "tilth-each", *size.TOOLS[4:], "rg")
NAME = re.compile(r"[A-Za-z_$][\w$]*")


class Sample:
    """The names that can be asked for: per file, per name, the definitions as (the name's line, the last line)."""

    def __init__(self, language, files):
        self.language = language
        self.spans, self.found, self.contents, self.expands = {}, {}, {}, {}
        hashed = language in ("bash", "python")
        self.comment = re.compile(rb"\s*(#.*)?$" if hashed else rb"\s*(//.*|/\*.*|\*.*|\*/.*)?$")
        for part in size.definitions(language, files):
            for (file, name), spans in sorted(part.items()):
                if not NAME.fullmatch(name):
                    continue
                pattern = re.compile(self.pattern(name).encode())
                lines, spans = self.lines(file), sorted(spans)
                hits = [next((i for i in range(a, b + 1) if pattern.search(lines[i - 1])), None) for a, b in spans]
                if None in hits:  # size.py leaves these out too: the search could not find them
                    continue
                self.spans[file, name] = spans
                self.found[file, name] = list(zip(hits, [b for _, b in spans], strict=True))

    def pattern(self, name):
        return size.PATTERNS[self.language].format(re.escape(name))

    def lines(self, file):
        if file not in self.contents:
            lines = pathlib.Path(file).read_bytes().split(b"\n")
            self.contents[file] = lines[:-1] if lines[-1] == b"" else lines
        return self.contents[file]

    def tilth_whole(self, printed, file, name):
        """Whether tilth's output holds the definitions of `name`; comment lines, which it leaves out, aside."""
        return size.complete("tilth", printed, self.lines(file), self.spans[file, name], self.comment)

    def tilth_command(self, file, chunk):
        """The search of the names `chunk` in `file`, with the --expand of the module's note."""

        def command(expand):
            return ["tilth-bin", ",".join(chunk), "--scope", file, f"--expand={expand}"]

        def printed(expand):
            out = subprocess.run(command(expand), capture_output=True, check=False).stdout
            return {name for name in chunk if self.tilth_whole(out, file, name)}

        if (file, chunk) not in self.expands:
            low, high = 1, 10 * len(chunk)  # without --full, tilth lists at most 10 matches of a name
            most = printed(high)
            while low < high:
                middle = (low + high) // 2
                if printed(middle) >= most:
                    high = middle
                else:
                    low = middle + 1
            self.expands[file, chunk] = low
        return command(self.expands[file, chunk])

    def groups(self, place, count):
        """Up to GROUPS different lists of `count` (file, name), no name twice in one."""
        projects = {}
        for file, name in self.found:
            projects.setdefault(speed.searched(self.language, file), {}).setdefault(file, []).append(name)
        rng = random.Random(f"13/{self.language}/{place}/{count}")
        groups = []
        if place == "one":
            names = {file: found for files in projects.values() for file, found in files.items()}
            files = sorted(file for file, found in names.items() if len(found) >= count)
            rng.shuffle(files)
            for number in range(10 * GROUPS if files else 0):
                file = files[number % len(files)]
                group = [(file, name) for name in rng.sample(names[file], count)]
                if set(group) not in map(set, groups):
                    groups.append(group)
                if len(groups) == GROUPS:
                    break
            return groups
        large = sorted(project for project, files in projects.items() if len(files) >= count)
        for _ in range(10 * GROUPS if large else 0):
            files = projects[rng.choice(large)]
            group = [(file, rng.choice(files[file])) for file in rng.sample(sorted(files), count)]
            if len({name for _, name in group}) == count:
                groups.append(group)
            if len(groups) == GROUPS:
                break
        return groups


def by_file(group):
    files = {}
    for file, name in group:
        files.setdefault(file, []).append(name)
    return files


def rg_command(sample, group):
    """One search for every name; with several files, a NUL ends each file name in the output."""
    patterns = [part for _, name in group for part in ("-e", sample.pattern(name))]
    files = list(by_file(group))
    return ["rg", "--no-config", "-n", "-A", "20", *(["--null"] if len(files) > 1 else []), *patterns, "--", *files]


def commands(tool, sample, group):
    """The commands of one request for `group`, as they are run."""
    files = by_file(group)
    if tool == "readdef":
        return [[*speed.READDEF, *(f"{file}:{','.join(found)}" for file, found in files.items())]]
    if tool == "ast-outline":
        return [["ast-outline", "show", file, *found] for file, found in files.items()]
    if tool == "probe":
        return [["probe", "extract", "--allow-tests", "-o", "plain", *(f"{file}#{name}" for file, name in group)]]
    if tool.startswith("tilth"):
        most = 1 if tool == "tilth-each" else TILTH_NAMES
        return [
            sample.tilth_command(file, tuple(found[i : i + most]))
            for file, found in files.items()
            for i in range(0, len(found), most)
        ]
    return [rg_command(sample, group)]


def written(tool, arguments):
    """Bytes of one tool call as the agent writes it: the tool's name and its arguments as JSON."""
    return len(tool) + len(json.dumps(arguments))


def typed(command):
    """A command as an agent types it: by its own name, without the harness's parts."""
    if command[: len(speed.READDEF)] == speed.READDEF:
        command = ["readdef", *command[len(speed.READDEF) :]]
    command = ["tilth" if command[0] == "tilth-bin" else command[0], *command[1:]]
    return written("Bash", {"command": shlex.join(part for part in command if part != "--no-config")})


def search_and_read(sample, group):
    """The rg row for `group`: (bytes returned, bytes of the calls, calls)."""
    command = rg_command(sample, group)
    out = subprocess.run(command, capture_output=True, check=False).stdout
    files = by_file(group)
    seen = {file: set() for file in files}
    if len(files) > 1:
        for found in re.finditer(rb"^([^\0\n]*)\0(\d+)[:-]", out, re.M):
            seen[found[1].decode()].add(int(found[2]))
    else:
        seen[next(iter(files))] = {int(found[1]) for found in re.finditer(rb"^(\d+)[:-]", out, re.M)}
    returned, asked, calls = len(out), typed(command), 1
    for file, name in group:
        lines = sample.lines(file)
        for start, limit, new in size.reads(lines, sample.found[file, name], seen[file]):
            returned += size.as_read(lines, new)
            asked += written("Read", {"file_path": file, "offset": start, "limit": limit})
            calls += 1
    return returned, asked, calls


def answered(rival, sample, group):
    """The answer of octocode, pitlane, cona or sem to `group`."""
    return rival.find(list(by_file(group).items()), max(len(sample.spans[key]) for key in group))


def asked_of(tool, sample, group, serena, rivals):
    """One request: (bytes returned, bytes of the calls, calls, the texts to look for definitions in)."""
    if tool in rivals:
        answer = answered(rivals[tool], sample, group)
        asked = sum(written(*call) for call in answer.calls)
        return answer.returned, asked, len(answer.calls), answer.printed
    if tool == "serena":
        returned, asked, bodies = 0, 0, []
        for file, name in group:
            # No server for a language it does not support: an empty answer, a miss.
            answer = serena.find(name, file)[0] if serena else ""
            returned += len(answer.encode())
            arguments = {"name_path_pattern": name, "relative_path": file, "include_body": True}
            asked += written("mcp__serena__find_symbol", arguments)
            bodies += serena_mcp.bodies(answer)
        return returned, asked, len(group), "\n\0\n".join(bodies).encode()
    returned, asked, printed = 0, 0, []
    run = commands(tool, sample, group)
    for command in run:
        done = subprocess.run(command, capture_output=True, check=False)
        returned += len(done.stdout) + (len(done.stderr) if done.returncode else 0)
        asked += typed(command)
        printed.append(done.stdout)
    return returned, asked, len(run), b"\n\0\n".join(printed)


def supported(rivals):
    return [
        tool
        for tool in TOOLS
        if (tool == "rg" or adapters.selected(tool)) and (tool not in adapters.TOOLS or tool in rivals)
    ]


def measured(sample, group, serena, rivals):
    """Per tool: bytes returned, bytes written, calls, and the names it printed whole itself."""
    row = {}
    for tool in supported(rivals):
        if tool == "rg":
            returned, asked, calls = search_and_read(sample, group)
            row[tool] = {"bytes": returned, "call_bytes": asked, "calls": calls, "whole": len(group)}
            continue
        returned, asked, calls, printed = asked_of(tool, sample, group, serena, rivals)
        missed = []
        for file, name in group:
            if not size.complete(tool, printed, sample.lines(file), sample.spans[file, name], sample.comment):
                missed.append((file, name))
        if missed:
            more = search_and_read(sample, missed)
            returned, asked, calls = returned + more[0], asked + more[1], calls + more[2]
        row[tool] = {"bytes": returned, "call_bytes": asked, "calls": calls, "whole": len(group) - len(missed)}
    return row


def timed(sample, groups, serena, rivals, seconds):
    """Add each group's time per tool to `seconds`; serena after the others, as in speed.py. Returns its errors."""
    for tools in ([tool for tool in supported(rivals) if tool != "serena"], ["serena"] if serena else []):
        for key, group in groups:
            for round_ in range(speed.ROUNDS + 1):
                for tool in random.Random(round_).sample(tools, len(tools)):
                    if tool in rivals:
                        taken = answered(rivals[tool], sample, group).seconds
                    else:
                        run = [] if tool == "serena" else commands(tool, sample, group)
                        start = time.perf_counter()
                        if tool == "serena":
                            for file, name in group:
                                serena.find(name, file)
                        for command in run:
                            subprocess.run(command, capture_output=True, check=False)
                        taken = time.perf_counter() - start
                    if round_:
                        seconds.setdefault((key, tool), {}).setdefault(tuple(group), []).append(taken)


def main():
    language, listing, out = sys.argv[1:]
    files = [f for f in pathlib.Path(listing).read_bytes().decode().split("\0") if f and pathlib.Path(f).is_file()]
    sample = Sample(language, files)
    # A copy Python can write its bytecode beside, as beside an installed one; /readdef is read-only.
    shutil.copytree("/readdef", "/tmp/readdef", ignore=shutil.ignore_patterns("__pycache__"))
    serves = language in serena_mcp.SERVERS and adapters.selected("serena")
    serena = serena_mcp.Serena(language) if serves else None
    rivals = adapters.load(language)
    rows, to_time = [], []
    for place in PLACES:
        for count in SIZES:
            groups = sample.groups(place, count)
            for group in groups:
                found = measured(sample, group, serena, rivals)
                rows.append({"place": place, "names": count, "group": group, "tools": found})
            to_time += [((place, count), group) for group in groups[:TIMED]]
    seconds = {}
    timed(sample, to_time, serena, rivals, seconds)
    for server in (*rivals.values(), *([serena] if serena else [])):
        server.close()
    summary = {}
    for place in PLACES:
        for count in SIZES:
            found = [row["tools"] for row in rows if row["place"] == place and row["names"] == count]
            if not found:
                continue
            tools = {tool: {key: sum(row[tool][key] for row in found) for key in found[0][tool]} for tool in found[0]}
            for tool, figures in tools.items():
                if times := seconds.get(((place, count), tool)):
                    figures["seconds"] = round(statistics.median(map(min, times.values())), 4)
            summary.setdefault(place, {})[count] = {"groups": len(found), "tools": tools}
    pathlib.Path(out).write_text(json.dumps({"summary": summary, "rows": rows}))


if __name__ == "__main__":
    main()
