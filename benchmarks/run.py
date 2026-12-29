#!/usr/bin/env python3
"""Measure size, context, speed and lookups of several names, and draw the charts: `python3 benchmarks/run.py`.

Needs Linux on x86-64, Python 3.11, git, Docker, network and a few GB of disk. It fetches the repositories of
repos.toml into benchmarks/work/, builds the image of tools/Dockerfile with the versions of versions.toml and measures
in containers without network, with the repositories mounted read-only. Results go to
benchmarks/results/<date>-<version>/, with versions.json.

    run.py [--only LANGUAGE ...] [--no-speed | --multi-only] [--set NAME=VERSION ...] [--readdef FOLDER]
           [--tool NAME ... [--carry RESULTS_FOLDER]] [--headline] [--speed-readdef RESULTS_FOLDER]
           [--containers PREFIX]

--tool measures only the tools it names (repeatable). The other tools' figures are taken from the latest results folder
that has them, or from --carry, when that run measured the same sample (carry.py); versions.json records what was
taken from where. Speed figures are only carried between runs on the same machine.

--headline also writes the comparison table (headline.py, headline_report.py) to the results folder.
"""

import argparse
import datetime
import itertools
import json
import os
import pathlib
import platform
import shutil
import subprocess
import sys
import tomllib

import carry
import charts

BENCH = pathlib.Path(__file__).resolve().parent
ROOT = BENCH.parent
WORK = BENCH / "work"
IMAGE = "readdef-bench"
TIMEOUT = 3600  # per container; Serena's lookups in a large project take minutes together


def run(*command, **kwargs):
    return subprocess.run([str(part) for part in command], check=True, **kwargs)


def fetch(name, repo):
    folder = WORK / "repos" / name
    if not (folder / ".git").is_dir():
        run("git", "init", "-q", folder)
        run("git", "-C", folder, "remote", "add", "origin", repo["url"])
    run("git", "-C", folder, "fetch", "-q", "--depth", "1", "origin", repo["commit"])
    run("git", "-C", folder, "checkout", "-q", "--force", "--detach", repo["commit"])


def listing(sample):
    """The sample's tracked files, relative to the folder the container works in."""
    files = []
    for repo in sample["repos"]:
        folder = WORK / "repos" / repo
        command = ["git", "-C", folder, "ls-files", "-z", "--", *sample["glob"].split()]
        found = run(*command, capture_output=True).stdout.decode().split("\0")
        files += [f"{repo}/{file}" for file in found if file]
    return files


def in_container(readdef, language, script, *args, tools=(), containers=IMAGE):
    name = f"{containers}-{language}"
    mounts = {WORK / "repos": "/src:ro", readdef: "/readdef:ro", BENCH: "/bench:ro", WORK / "out": "/out"}
    volumes = [part for host, inside in mounts.items() for part in ("-v", f"{host}:{inside}")]
    workdir = args[0]
    command = ["docker", "run", "--rm", "--name", name, "--network", "none", "--cpus", "1"]
    command += ["--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp", *volumes, "-w", workdir]
    command += ["-e", f"BENCH_TOOLS={','.join(tools)}"] if tools else []
    command += [IMAGE, "python3", "-B", f"/bench/{script}", language, *args[1:]]
    try:
        run(*command, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "stop", name], check=False)
        raise


def pinned(changed):
    """The tools' versions of versions.toml, with the `NAME=VERSION` of `changed` in their place."""
    versions = tomllib.loads((BENCH / "versions.toml").read_text())["tools"]
    for item in changed:
        name, _, value = item.partition("=")
        if name not in versions or not value:
            sys.exit(f"--set {item}: give NAME=VERSION, with NAME one of {', '.join(versions)}")
        versions[name] = value
    return versions


def results_folder(used):
    """results/<date>-<version> for a run with the versions `used`, and its versions.json.

    A folder that records another version of anything is left as it is: the run gets the next one, -2, -3 and so on.
    """
    name = f"{datetime.date.today().isoformat()}-{used['readdef']}"
    for number in itertools.count(1):
        folder = BENCH / "results" / (name if number == 1 else f"{name}-{number}")
        stored = folder / "versions.json"
        recorded = json.loads(stored.read_text()) if stored.exists() else {}
        if all(recorded.get(key, value) == value for key, value in used.items()):
            folder.mkdir(parents=True, exist_ok=True)
            stored.write_text(json.dumps(recorded | used, indent=1) + "\n")
            return folder


def machine():
    cpu = "unknown"
    info = pathlib.Path("/proc/cpuinfo")
    if info.is_file():
        cpu = next(
            (line.split(":", 1)[1].strip() for line in info.read_text().splitlines() if "model name" in line), cpu
        )
    memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    docker = run("docker", "version", "--format", "{{.Server.Version}}", capture_output=True, text=True).stdout.strip()
    return (
        f"cpu: {cpu}\ncores: {os.cpu_count()}\nmemory: {memory:.0f} GiB\n"
        f"kernel: {platform.system()} {platform.release()}\ndocker: {docker}\n"
    )


def output(name):
    return json.loads((WORK / "out" / name).read_text())


class Carried:
    """The figures of the tools that --tool leaves out, taken from earlier results (carry.py), and their record."""

    def __init__(self, options):
        self.chosen = set(options.tool or ())
        self.folder = options.carry and options.carry.resolve()
        self.log, self.matched, self.folders = {}, {}, set()

    def earlier(self, name, language):
        return carry.earlier(BENCH / "results", name, language, self.folder)

    def note(self, name, folder, tools, language=None, **more):
        self.folders.add(folder)
        entry = self.log.setdefault(name, {}).setdefault(folder.name, {"tools": [], "languages": []})
        entry["tools"] = sorted({*entry["tools"], *tools})
        if language:
            entry["languages"].append(language)
        for key, value in more.items():
            entry[key] = sorted({*entry.get(key, []), *value})

    def size(self, language, new):
        if not self.chosen:
            return new
        folder, old = self.earlier("size", language)
        new, tools, stale = carry.size(new, old, self.chosen, language)
        self.note("size", folder, tools, language, without_follow_up_figures=stale)
        self.matched[language] = folder
        return new

    def speed(self, language, new):
        if not self.chosen:
            return new
        # From the folder whose size figures matched: speed.py times functions of that step's sample.
        folder = self.matched[language]
        stored, speeds = folder / "machine.txt", folder / "speed.json"
        old = json.loads(speeds.read_text()).get(language) if speeds.is_file() else None
        if old is None or not stored.is_file() or stored.read_text() != machine():
            sys.exit(f"not carried: {folder.name} has no speed figures from this machine and set-up. Add --no-speed.")
        new, tools = carry.speed(new, old, self.chosen)
        self.note("speed", folder, tools, language)
        return new

    def multi(self, language, new):
        if not self.chosen:
            return new
        folder, old = self.earlier("multi", language)
        stored = folder / "machine.txt"
        timed = stored.is_file() and stored.read_text() == machine()
        new, tools = carry.multi(new, old, self.chosen, language, timed)
        self.note("multi", folder, tools, language)
        return new

    def context(self, new):
        if not self.chosen:
            return new
        folder, old = self.earlier("context", None)
        new, tools = carry.context(new, old, self.chosen)
        self.note("context", folder, tools)
        return new

    def headline(self, language):
        if not self.chosen:
            return
        name = f"{language}.headline"
        folder, old = self.earlier(name, None)
        new, tools = carry.headline(output(f"{name}.json"), old, self.chosen, language)
        (WORK / "out" / f"{name}.json").write_text(json.dumps(new))
        self.note("headline", folder, tools, language)

    def versions(self, used):
        """`used` with, for each tool not measured, the version its carried figures were measured with."""
        if not self.chosen:
            return used
        earlier = {}
        for folder in sorted(self.folders):
            earlier |= json.loads((folder / "versions.json").read_text())
        for tool in carry.TOOLS:
            if tool != "readdef" and tool not in self.chosen:
                used.pop(tool, None)
                if tool in earlier:
                    used[tool] = earlier[tool]
        return used

    def record(self, results):
        if not self.log:
            return
        stored = results / "versions.json"
        recorded = json.loads(stored.read_text())
        recorded["measured"] = sorted(self.chosen)
        recorded["carried"] = recorded.get("carried", {}) | self.log
        stored.write_text(json.dumps(recorded, indent=1) + "\n")
        for name, entries in self.log.items():
            for folder, entry in entries.items():
                print(f"{name}: carried from {folder}: {', '.join(entry['tools']) or 'nothing'}")
                if stale := entry.get("without_follow_up_figures"):
                    print(f"  measure again for the whole-project follow-up figures: {', '.join(stale)}")


def speed_readdef(options):
    """Re-time only readdef's own entries; keep the other tools' figures from an earlier results folder.

    The size step is not repeated: the existing benchmarks/work/out/<language>.size.json names the same sample.
    The merged speed.json goes to a new results folder whose versions.json names the folder the other tools'
    figures come from.
    """
    baseline = options.speed_readdef.resolve()
    stored = baseline / "speed.json"
    if not stored.is_file():
        sys.exit(f"{stored} not found: --speed-readdef keeps the other tools' figures from an earlier results folder")
    old = json.loads(stored.read_text())
    readdef = options.readdef.resolve()
    config = tomllib.loads((BENCH / "repos.toml").read_text())
    samples = {name: config["samples"][name] for name in options.only or config["samples"]}
    version = tomllib.loads((readdef.parent / "pyproject.toml").read_text())["project"]["version"]
    tools = pinned(options.set)
    speeds = {}
    for language, sample in samples.items():
        found = WORK / "out" / f"{language}.size.json"
        if not found.is_file():
            sys.exit(f"{found} not found: run the size step first")
        # The same working folder as a full run: a one-repository sample works inside that repository.
        workdir = "/src" if language in ("c", "cpp") else f"/src/{sample['repos'][0]}"
        print(f"{language}: speed, readdef only", flush=True)
        in_container(
            readdef,
            language,
            "speed.py",
            workdir,
            f"/out/{language}.size.json",
            f"/out/{language}.speed.json",
            "--readdef-only",
        )
        new = json.loads((WORK / "out" / f"{language}.speed.json").read_text())
        merged = old.get(language, {})
        for place in ("file", "folder"):
            merged.setdefault(place, {}).update(new.get(place, {}))
        speeds[language] = merged
    used = {"readdef": version} | {name: value for name, value in tools.items() if not name.endswith("_sha256")}
    name = f"{datetime.date.today().isoformat()}-{version}-readdef-speed"
    for number in itertools.count(1):
        results = BENCH / "results" / (name if number == 1 else f"{name}-{number}")
        if not results.exists():
            results.mkdir(parents=True)
            break
    note = f"speed.json: readdef entries remeasured; the other tools' figures carried over from {baseline.name}/"
    (results / "versions.json").write_text(json.dumps(used | {"speed_note": note}, indent=1) + "\n")
    data = {language: speeds[language] for language in config["samples"] if language in speeds}
    (results / "speed.json").write_text(json.dumps(data, indent=1) + "\n")
    (results / "machine.txt").write_text(machine())
    charts.main(results)
    print(f"results: {results.relative_to(ROOT)}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", action="append", help="a language of repos.toml; repeat for several")
    parser.add_argument("--no-speed", action="store_true")
    parser.add_argument("--multi-only", action="store_true", help="only the lookups of several names at once")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VERSION", help="not as in versions.toml")
    parser.add_argument("--readdef", type=pathlib.Path, default=ROOT / "src", help="the folder of another readdef")
    parser.add_argument(
        "--speed-readdef",
        type=pathlib.Path,
        metavar="RESULTS_FOLDER",
        help="only re-time readdef (command and MCP); keep the other tools' speed figures from RESULTS_FOLDER",
    )
    parser.add_argument("--tool", action="append", choices=carry.TOOLS, help="measure only this tool; repeatable")
    parser.add_argument("--carry", type=pathlib.Path, metavar="RESULTS_FOLDER", help="with --tool: take from here")
    parser.add_argument("--headline", action="store_true", help="also the comparison table")
    parser.add_argument("--containers", default=IMAGE, metavar="PREFIX", help="start of the containers' names")
    options = parser.parse_args()
    if options.carry and not options.tool:
        parser.error("--carry goes with --tool")
    if options.speed_readdef:
        return speed_readdef(options)
    tools = pinned(options.set)
    readdef = options.readdef.resolve()
    config = tomllib.loads((BENCH / "repos.toml").read_text())
    samples = {name: config["samples"][name] for name in options.only or config["samples"]}
    version = tomllib.loads((readdef.parent / "pyproject.toml").read_text())["project"]["version"]
    for repo in sorted({repo for sample in samples.values() for repo in sample["repos"]}):
        fetch(repo, config["repos"][repo])
    arguments = {"RUN_UID": os.getuid()} | {name.upper().replace("-", "_"): value for name, value in tools.items()}
    build = [part for name, value in arguments.items() for part in ("--build-arg", f"{name}={value}")]
    run("docker", "build", "-q", *build, "-t", IMAGE, BENCH / "tools")
    (WORK / "out").mkdir(parents=True, exist_ok=True)
    sizes, speeds, several = {}, {}, {}
    context = None
    chosen = tuple(options.tool or ())
    taken = Carried(options)

    def measure(language, script, *args, only=chosen):
        in_container(readdef, language, script, *args, tools=only, containers=options.containers)

    for language, sample in samples.items():
        files = listing(sample)
        # A sample of one repository works inside it, so that its folder lookups search that repository.
        single = language not in ("c", "cpp")
        workdir = "/src"
        if single:
            repo = sample["repos"][0]
            workdir = f"/src/{repo}"
            files = [file.removeprefix(f"{repo}/") for file in files]
        (WORK / "out" / f"{language}.files").write_bytes("\0".join(files).encode())
        print(f"{language}: {len(files)} files", flush=True)
        listed = f"/out/{language}.files"
        if not options.multi_only:
            found = f"/out/{language}.size.json"
            measure(language, "size.py", workdir, listed, found)
            sizes[language] = taken.size(language, output(f"{language}.size.json")["summary"])
            if not options.no_speed:
                measure(language, "speed.py", workdir, found, f"/out/{language}.speed.json")
                speeds[language] = taken.speed(language, output(f"{language}.speed.json"))
            if options.headline:
                # The table rows name their functions: the sample is that of the size step.
                table = f"/out/{language}.headline.json"
                measure(language, "headline.py", workdir, listed, table, *chosen, only=chosen)
                taken.headline(language)
        measure(language, "multi.py", workdir, listed, f"/out/{language}.multi.json")
        several[language] = taken.multi(language, output(f"{language}.multi.json")["summary"])
        if language == "python" and not options.multi_only:  # once: what the tools put in context before a call
            measure(language, "context.py", workdir, "/out/context.json")
            context = json.dumps(taken.context(output("context.json")), indent=1) + "\n"
    used = {name: value for name, value in tools.items() if not name.endswith("_sha256")}
    used = taken.versions(used)
    results = results_folder({"readdef": version} | used)
    for name, data in (("size", sizes), ("speed", speeds), ("multi", several)):
        if data:
            # A run of some languages (--only) keeps the folder's figures of the others.
            kept = results / f"{name}.json"
            data = (json.loads(kept.read_text()) if kept.exists() else {}) | data
            data = {language: data[language] for language in config["samples"] if language in data}
            kept.write_text(json.dumps(data, indent=1) + "\n")
    if context:
        (results / "context.json").write_text(context)
    taken.record(results)
    (results / "machine.txt").write_text(machine())
    if options.headline and not options.multi_only:
        for language in sizes:
            shutil.copy(WORK / "out" / f"{language}.headline.json", results)
        if not (results / "context.json").is_file():  # a run without python: the latest one measured
            shutil.copy(carry.earlier(BENCH / "results", "context", None)[0] / "context.json", results)
        report = [sys.executable, "-I", BENCH / "headline_report.py", results, results / "context.json"]
        (results / "headline.md").write_bytes(run(*report, capture_output=True).stdout)
    charts.main()
    print(f"results: {results.relative_to(ROOT)}")


if __name__ == "__main__":
    sys.exit(main())
