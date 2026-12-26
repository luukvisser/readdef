#!/usr/bin/env python3
"""Measure size, speed and lookups of several names, and draw the charts: `python3 benchmarks/run.py`.

Needs Linux on x86-64, Python 3.11, git, Docker, network and a few GB of disk. It fetches the repositories of
repos.toml into benchmarks/work/, builds the image of tools/Dockerfile with the versions of versions.toml and measures
in containers without network, with the repositories mounted read-only. Results go to
benchmarks/results/<date>-<version>/, with versions.json.

    run.py [--only LANGUAGE ...] [--no-speed | --multi-only] [--set NAME=VERSION ...] [--readdef FOLDER]
           [--speed-readdef RESULTS_FOLDER]
"""

import argparse
import datetime
import itertools
import json
import os
import pathlib
import platform
import subprocess
import sys
import tomllib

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


def in_container(readdef, language, script, *args):
    name = f"{IMAGE}-{language}"
    mounts = {WORK / "repos": "/src:ro", readdef: "/readdef:ro", BENCH: "/bench:ro", WORK / "out": "/out"}
    volumes = [part for host, inside in mounts.items() for part in ("-v", f"{host}:{inside}")]
    workdir = args[0]
    command = ["docker", "run", "--rm", "--name", name, "--network", "none", "--cpus", "1"]
    command += ["--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp", *volumes, "-w", workdir]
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
    options = parser.parse_args()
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
            in_container(readdef, language, "size.py", workdir, listed, found)
            sizes[language] = json.loads((WORK / "out" / f"{language}.size.json").read_text())["summary"]
            if not options.no_speed:
                in_container(readdef, language, "speed.py", workdir, found, f"/out/{language}.speed.json")
                speeds[language] = json.loads((WORK / "out" / f"{language}.speed.json").read_text())
        in_container(readdef, language, "multi.py", workdir, listed, f"/out/{language}.multi.json")
        several[language] = json.loads((WORK / "out" / f"{language}.multi.json").read_text())["summary"]
    used = {name: value for name, value in tools.items() if not name.endswith("_sha256")}
    results = results_folder({"readdef": version} | used)
    for name, data in (("size", sizes), ("speed", speeds), ("multi", several)):
        if data:
            # A run of some languages (--only) keeps the folder's figures of the others.
            kept = results / f"{name}.json"
            data = (json.loads(kept.read_text()) if kept.exists() else {}) | data
            data = {language: data[language] for language in config["samples"] if language in data}
            kept.write_text(json.dumps(data, indent=1) + "\n")
    (results / "machine.txt").write_text(machine())
    charts.main()
    print(f"results: {results.relative_to(ROOT)}")


if __name__ == "__main__":
    sys.exit(main())
