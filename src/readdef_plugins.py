"""Checking a plug-in file and adding it to the tables; it runs nothing of a plug-in."""

import os
import re

from readdef_rules import CAPTURE, COMMENT_KINDS, EVERY_NAME, FILE_PATTERN, PLUGIN_ERRORS, PLUGINS, Plugin
from readdef_source import (
    COMMENTS,
    EXTENSIONS,
    FUNCTION_WORDS,
    HEADERS,
    INDENT_COMMENT,
    MARKDOWN,
    PARSED_COMMENTS,
    PATH_SUFFIXES,
    QUOTED,
    UNREAD,
    WALKED,
    one_of,
)
from readdef_text import (
    on_one_line,
    same_build,
)

# A name in a plug-in's language: whatever its fragments take, as `valid?`, `go!`, `foo'` or `foo-bar`, but not a
# dotted or quoted text. readdef does not know what the language allows.
PLUGIN_NAME = r"""[^\s.:()\[\]{},;"`''][^\s.:()\[\]{},;"`]*"""


# The languages ast-grep has and readdef does not read: a plug-in of one of these names needs no grammar.
BUNDLED = frozenset("csharp dart elixir haskell hcl lua nix php ruby scala solidity swift zig".split())  # noqa: SIM905
# The character that ast-grep 0.51 also reads as `$` in those, where it has one.
EXPANDO = {**dict.fromkeys("csharp elixir haskell hcl php ruby swift".split(), "µ"), "nix": "_", "zig": "_"}  # noqa: SIM905
# Every name that ast-grep 0.51 takes as a language, its aliases too: no grammar of a plug-in may take one.
AST_GREP = BUNDLED | frozenset(
    "bash c cc cpp cxx cs css ex go golang hs html java javascript js jsx json kotlin kt md markdown py python rb rs "  # noqa: SIM905
    "rust sol ts tsx typescript yaml yml".split()
)
# How deep a rule fragment may nest: writing and reading it recurses.
NESTING_LIMIT = 32
TOML_TYPES: dict[object, str] = {str: "a string", list: "an array", dict: "a table", bool: "true or false"}
TOML_TYPES[str, dict] = "a string or a table"
# The keys of a rule fragment, with the types of their values.
FRAGMENT_KEYS = {
    "kind": str,
    "field": str,
    "pattern": str,
    "regex": str,
    "matches": str,
    "any": list,
    "all": list,
    "has": dict,
    "inside": dict,
    "precedes": dict,
    "follows": dict,
    "not": dict,
    "stopBy": (str, dict),
}


class PluginError(Exception):
    """Why a plug-in file cannot be used: the field and the reason."""


def taken(table: dict, field: str, key: str, kind: type, default: object = None):
    """`table[key]`, of type `kind`, or `default`; `table` loses the key, so that what is left over is unknown."""
    value = table.pop(key, default)
    if value is not default and not isinstance(value, kind):
        raise PluginError(f"{field}{key}: not {TOML_TYPES[kind]}")
    return value


def identifiers(value: list, field: str) -> tuple[str, ...]:
    """`value` when it is a list of node kinds, which are written into a rule as they are."""
    if not all(isinstance(kind, str) and re.fullmatch(r"\w+", kind) for kind in value):
        raise PluginError(f"{field}: not a list of node kinds")
    return tuple(value)


def check_fragment(value: object, field: str, expando: str, depth: int = 0) -> bool:
    """Refuse what is no rule fragment. True when every match of `value` holds the wanted name: a match without one
    cannot be read.
    """
    if depth > NESTING_LIMIT:
        raise PluginError(f"{field}: nested deeper than {NESTING_LIMIT}")
    if not isinstance(value, dict):
        raise PluginError(f"{field}: not a rule fragment, a table")
    named = False
    for key, item in value.items():
        if key not in FRAGMENT_KEYS:
            raise PluginError(f"{field}: unknown fragment key: {key!r}")
        if not isinstance(item, FRAGMENT_KEYS[key]):
            raise PluginError(f"{field}: {key}: not {TOML_TYPES[FRAGMENT_KEYS[key]]}")
        if key == "pattern":
            # ast-grep reads the language's expando character as `$`, so that spelling counts too.
            marks = "$" + re.escape(expando)
            if own := re.search(rf"(?<![A-Za-z0-9{marks}])[{marks}]+[NSF](?![A-Za-z0-9_])", item):
                raise PluginError(f"{field}: pattern: {own[0]!r} is a variable of readdef's own; use another name")
        if key == "matches":
            if item != "nm":
                raise PluginError(f'{field}: matches takes "nm", the wanted name, alone')
            named = True
        if key == "stopBy" and isinstance(item, str) and item not in ("end", "neighbor"):
            raise PluginError(f'{field}: stopBy: "end", "neighbor" or a rule')
        if isinstance(item, list):  # any needs the name in each of its rules, all in one
            found = [check_fragment(rule, field, expando, depth + 1) for rule in item]
            named |= bool(found) and (all(found) if key == "any" else any(found))
        elif isinstance(item, dict):
            found = check_fragment(item, field, expando, depth + 1)
            named |= found and key not in ("not", "stopBy")
    return named


def check_fragments(values: list, field: str, expando: str) -> None:
    for value in values:
        if not check_fragment(value, field, expando):
            raise PluginError(f'{field}: a fragment needs matches = "nm", the wanted name, outside "not"')


def compiled(value: str, field: str) -> re.Pattern[str]:
    import warnings  # noqa: PLC0415 - only with a plug-in

    try:
        with warnings.catch_warnings():  # as of "[[a]", which Python may read as a nested set one day
            warnings.simplefilter("ignore")
            return re.compile(value)
    except (re.error, OverflowError, RecursionError) as e:
        raise PluginError(f"{field}: not a regular expression: {e}") from None


def preceded_by(table: dict, field: str) -> tuple[str, tuple[str, ...], str | None] | None:
    spec = taken(table, field, "preceded_by", dict)
    if spec is None:
        return None
    skip = taken(spec, f"{field}preceded_by.", "except", str)
    if skip == "":
        raise PluginError(f"{field}preceded_by.except: empty; leave it out to skip no node")
    if set(spec) != {"kind", "between"} or not isinstance(spec["between"], list):
        raise PluginError(f"{field}preceded_by: a table of kind, between and, if wanted, except")
    kind = identifiers([spec["kind"]], f"{field}preceded_by")[0]
    return kind, identifiers(spec["between"], f"{field}preceded_by"), skip


def load_plugin(path: str) -> None:
    """Read the plug-in file `path` and add its language to the tables of the built-in ones; raises PluginError,
    OSError or ValueError, and then nothing is added.
    """
    import tomllib  # noqa: PLC0415 - only with a plug-in

    with open(path, "rb") as f:
        data = tomllib.load(f)
    if type(version := data.pop("format", None)) is not int or version != 1:
        raise PluginError(f"format: 1 is read, not {version!r}")
    name = taken(data, "", "name", str, "")
    # The name is written into YAML as it is, which reads these three as no string.
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or name in EXTENSIONS or name in ("null", "true", "false"):
        raise PluginError(f"name: not a new language name: {name!r}")
    suffixes = taken(data, "", "suffixes", list, [])
    if not suffixes or not all(isinstance(s, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+_-]*", s) for s in suffixes):
        raise PluginError("suffixes: not a list of suffixes")
    if clash := next((s for s in suffixes if s in WALKED or f".{s.lower()}" in MARKDOWN), None):
        raise PluginError(f"suffixes: .{clash} is read already")
    taken(data, "", "description", str, "")
    function_word = taken(data, "", "function_word", str, "")
    if function_word and not re.fullmatch(r"\w+", function_word):
        raise PluginError("function_word: not a word")

    library = symbol = expando_char = ""
    capture = "$N"
    grammar = taken(data, "", "grammar", dict)
    if grammar is None:
        if name not in AST_GREP:
            raise PluginError(f"grammar: needed, as ast-grep has no language {name}")
        if name not in BUNDLED:
            raise PluginError(f"name: without a grammar, one of {', '.join(sorted(BUNDLED))}")
    else:
        if name in AST_GREP:
            raise PluginError(f"name: ast-grep has a language {name} already")
        library = taken(grammar, "grammar.", "library", str, "")
        if not library:
            raise PluginError("grammar.library: missing")
        library = os.path.join(os.path.dirname(path), library)
        if not os.path.isfile(library):
            raise PluginError(f"grammar.library: no such file: {library!r}")
        symbol = taken(grammar, "grammar.", "symbol", str, "")
        if symbol and not re.fullmatch(r"\w+", symbol):
            raise PluginError("grammar.symbol: not a function name")
        expando_char = taken(grammar, "grammar.", "expando_char", str, "")
        if len(expando_char) > 1:
            raise PluginError("grammar.expando_char: not one character")
        capture = taken(grammar, "grammar.", "capture", str, "$N")
        if capture not in ("$N", "$$N"):
            raise PluginError('grammar.capture: "$N" or "$$N"')

    expando = expando_char or EXPANDO.get(name, "")
    definitions = taken(data, "", "definitions", dict, {})
    by_name = identifiers(taken(definitions, "definitions.", "by_name", list, []), "definitions.by_name")
    extra = taken(definitions, "definitions.", "extra", list, [])
    check_fragments(extra, "definitions.extra", expando)
    definitions_preceded_by = preceded_by(definitions, "definitions.")
    if not by_name and not extra:
        raise PluginError("definitions: by_name or extra is needed")
    variables = taken(data, "", "variables", dict, {})
    values = taken(variables, "variables.", "extra", list, [])
    check_fragments(values, "variables.extra", expando)
    variables_preceded_by = preceded_by(variables, "variables.")
    calls = taken(data, "", "calls", dict, {})
    called = taken(calls, "calls.", "extra", list, [])
    check_fragments(called, "calls.extra", expando)

    header = None
    head = taken(data, "", "header", dict, {})
    if head:
        if (style := taken(head, "header.", "style", str, "colon")) != "colon":
            raise PluginError(f'header.style: "colon" is the one style, not {style!r}')
        words = taken(head, "header.", "words", str, "")
        cut_at = taken(head, "header.", "cut_at", dict, {":": True})
        if not words or not all(len(k) == 1 and isinstance(v, bool) for k, v in cut_at.items()):
            raise PluginError("header: words and cut_at, a table of characters to true or false")
        header = compiled(words, "header.words"), tuple(cut_at.items())

    comments = taken(data, "", "comments", dict, {})
    alias = taken(comments, "comments.", "alias", str, "")
    if alias and alias not in COMMENTS:
        raise PluginError(f"comments.alias: one of {', '.join(sorted(COMMENTS))}")
    indented = taken(comments, "comments.", "indent_rule", bool, False)
    marker = taken(comments, "comments.", "line_comment", str, "")
    kinds = identifiers(taken(comments, "comments.", "kinds", list, []), "comments.kinds")

    containers_table = taken(data, "", "containers", dict, {})
    file_pattern = taken(containers_table, "containers.", "file_pattern", str, "")
    pattern = compiled(file_pattern, "containers.file_pattern") if file_pattern else None

    for field, table in (
        ("", data),
        ("grammar.", grammar or {}),
        ("definitions.", definitions),
        ("variables.", variables),
        ("calls.", calls),
        ("header.", head),
        ("comments.", comments),
        ("containers.", containers_table),
    ):
        if table:
            raise PluginError(f"{field}{next(iter(table))!r}: unknown field")

    # All of it is sound: the language joins the built-in ones.
    PLUGINS[name] = Plugin(
        tuple(suffixes),
        library,
        symbol,
        expando_char,
        by_name,
        tuple(extra),
        definitions_preceded_by,
        tuple(values),
        variables_preceded_by,
        tuple(called),
    )
    EXTENSIONS[name] = " ".join(suffixes)
    CAPTURE[name] = capture
    EVERY_NAME[name] = PLUGIN_NAME
    if function_word:
        FUNCTION_WORDS[name] = function_word
    if alias:
        COMMENTS[name] = COMMENTS[alias]
    else:  # the line comment alone, outside quoted strings; without one, no comment
        comment = rf"(?P<comment>{re.escape(marker)}[^\n]*)" if marker else "(?P<comment>(?!))"  # the group is read
        starts = f"[{re.escape(marker[:1])}\"']"
        COMMENTS[name] = one_of(starts, QUOTED, r"'(?:\\.|[^'\\\n])*'?", comment)
    if not alias:
        PARSED_COMMENTS.add(name)
    if indented:
        INDENT_COMMENT.add(name)
    if kinds:
        COMMENT_KINDS[name] = kinds
    if header:
        HEADERS[name] = header
    if pattern:
        FILE_PATTERN.update(dict.fromkeys(suffixes, pattern))
    PATH_SUFFIXES.update(suffixes)
    WALKED.update(suffixes)
    UNREAD.difference_update(suffixes)


def load_plugins(where: str) -> None:
    """The plug-ins at `where`, the value of READDEF_LANGUAGES: a file, or the *.toml files of a folder by name."""
    if not os.path.isabs(where) or not os.path.exists(where):
        PLUGIN_ERRORS.append(
            (on_one_line(f"readdef: READDEF_LANGUAGES is not an absolute, existing path: {where!r}"), None)
        )
        return
    try:
        files = sorted(os.listdir(where)) if os.path.isdir(where) else None
    except OSError as e:
        PLUGIN_ERRORS.append((f"readdef: READDEF_LANGUAGES: {where}: {e.strerror or e}", None))
        return
    for path in [where] if files is None else [os.path.join(where, f) for f in files if f.endswith(".toml")]:
        try:
            load_plugin(path)
        except (PluginError, OSError, ValueError, RecursionError) as e:
            line = on_one_line(f"readdef: plug-in {path}: {getattr(e, 'strerror', None) or e}")
            PLUGIN_ERRORS.append((line, declared_suffixes(path)))


def declared_suffixes(path: str) -> frozenset[str] | None:
    """The suffixes that the refused plug-in file `path` names, None when they cannot be read."""
    import tomllib  # noqa: PLC0415 - only with a plug-in

    try:
        with open(path, "rb") as f:
            found = tomllib.load(f).get("suffixes")
    except (OSError, ValueError, RecursionError):
        return None
    if not found or not isinstance(found, list) or not all(isinstance(suffix, str) for suffix in found):
        return None
    return frozenset(found)


same_build("4d157cd6681ee167")
