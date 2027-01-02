"""Figures of tools that a run did not measure (run.py --tool), taken from an earlier results folder.

Figures are only taken over when both runs measured the same sample. The rows that are computed without any tool (rg
and the reads after it) are measured in every run, so their byte counts are the check: they are sums over the sampled
functions and the files' text. A sample that differs is refused.
"""

import json
import pathlib

TOOLS = ("readdef", "ast-outline", "probe", "tilth", "serena", "octocode", "pitlane", "cona", "sem")
BASELINES = ("rg", "sed45", "sed160", "file")  # no third-party tool: measured in every run


class Refused(SystemExit):
    """The earlier figures belong to another sample."""


def base(name):
    """The --tool name a row or entry belongs to: "readdef-mcp" and "tilth-each" go with their tool."""
    name = name.split(",", maxsplit=1)[0]
    return next((tool for tool in TOOLS if name == tool or name.startswith(f"{tool}-")), name)


def kept(figures, chosen):
    """Of `figures` by tool, those of the tools that are not measured now."""
    return {name: value for name, value in figures.items() if base(name) in TOOLS and base(name) not in chosen}


def same(what, old, new):
    if old != new:
        raise Refused(f"not carried, the sample differs: {what} was {old} and is {new}. Measure all tools.")


def size(new, old, chosen, where):
    """`new` summary of size.py with the other tools' figures of `old`, and the tools whose figures predate a rule."""
    for key in ("functions", "of", "left_out", "with_text_above"):
        same(f"{where} {key}", old.get(key), new.get(key))
    for tool in BASELINES:
        same(f"{where} the {tool} figures", old["tools"].get(tool), new["tools"].get(tool))
    carried = kept(old["tools"], chosen)
    new["tools"].update(carried)
    project = old.get("project", {})
    if "rg" in project:
        same(f"{where} the rg figures of the project lookups", project["rg"]["bytes"], new["project"]["rg"]["bytes"])
    new["project"].update(kept(project, chosen))
    if "readdef" not in chosen:
        new["by_length"] = old["by_length"]
    stale = [tool for tool in carried if "followed" not in project.get(tool, {})]
    return new, list(carried), stale


def multi(new, old, chosen, where, timed):
    """The same for the summary of multi.py; without `timed` the carried figures lose their seconds."""
    taken = set()
    for place, counts in new.items():
        for count, found in counts.items():
            before = old.get(place, {}).get(count)
            same(f"{where} {place} {count} groups", before and before["groups"], found["groups"])
            for key in ("bytes", "call_bytes", "calls"):
                same(f"{where} {place} {count} rg {key}", before["tools"]["rg"][key], found["tools"]["rg"][key])
            carried = kept(before["tools"], chosen)
            if not timed:
                carried = {tool: {k: v for k, v in of.items() if k != "seconds"} for tool, of in carried.items()}
            found["tools"].update(carried)
            taken.update(carried)
    return new, sorted(taken)


def speed(new, old, chosen):
    """The same for speed.py, whose sample and machine the caller has checked."""
    taken = set()
    for place in ("file", "folder"):
        carried = kept(old.get(place, {}), chosen)
        new.setdefault(place, {}).update(carried)
        taken.update(carried)
    if index := kept(old.get("index", {}), chosen):
        new.setdefault("index", {}).update(index)
    if "serena" not in chosen and "serena_once" in old:
        new["serena_once"] = old["serena_once"]
    return new, sorted(taken)


def context(new, old, chosen):
    """The same for context.py."""
    same("context project", old["project"], new["project"])
    carried = kept(old["tools"], chosen)
    new["tools"].update(carried)
    return new, sorted(carried)


def headline(new, old, chosen, where):
    """The same for headline.py, row by row: the rows name their functions."""
    earlier = {json.dumps([row["item"], row["spans"]]): row["tools"] for row in old["rows"]}
    same(f"{where} number of functions", len(old["rows"]), len(new["rows"]))
    taken = set()
    for row in new["rows"]:
        found = earlier.get(json.dumps([row["item"], row["spans"]]))
        if found is None:
            raise Refused(f"not carried, the sample differs: {where} {row['item']} is new. Measure all tools.")
        carried = kept(found, chosen)
        row["tools"].update(carried)
        taken.update(carried)
    listed = new["summary"]["tools"]  # also the lines with no special tool, which are never carried
    new["summary"]["tools"] = [tool for tool in TOOLS if tool in {*listed, *taken}]
    new["summary"]["tools"] += [tool for tool in listed if tool not in TOOLS]
    return new, sorted(taken)


def earlier(results, name, language, folder=None):
    """(folder name, data) of `language` in the latest results folder that has it in `name`.json, or in `folder`."""
    folders = [folder] if folder else sorted(pathlib.Path(results).iterdir(), reverse=True)
    for found in folders:
        stored = found / f"{name}.json"
        if stored.is_file():
            data = json.loads(stored.read_text())
            if language is None or language in data:
                return found, data if language is None else data[language]
    raise Refused(f"not carried: no earlier results folder has {name}.json for {language or 'this run'}")
