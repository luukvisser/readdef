# Contributing

## Set up

You need [uv](https://docs.astral.sh/uv/) and `rg`; the tests also use `git` and `zsh`.

```sh
uv sync
```

## Check

```sh
uv run ruff check
uv run ruff format --check
uv run ty check
uv run pytest -n auto
```

Most tests call `dispatch()` of `src/readdef_core.py` in their own process; what needs a process of its own runs
`src/readdef` or the server as a user does. Both use the `ast-grep` of the environment and the `rg` of the system.

Each `src/readdef_*.py` but the server and the installed commands ends with a digest of all of them, and a file of
another version is refused. After a change in one of them or in the server, write it again
with `uv run python tests/stamp.py`.

For a change that must print what the code before it did, compare the two with
`uv run python tests/same.py REVISION`; its docstring says what is compared.

To run these checks on every commit, install [pre-commit](https://pre-commit.com) (`uv tool install pre-commit`) and run
`pre-commit install` once in your clone. The `ruff`, `ty` and lock hooks call `uv run --locked`, so they use the
versions `uv.lock` pins and check the whole tree, as CI does. The file, workflow and secret hooks have their versions in
`.pre-commit-config.yaml`.

## Pull requests

Open an issue first for a larger change. A change in behaviour has a test of the output, and `docs/reference.md` and
`CHANGELOG.md` follow it.

## Add a language

A language can also be a [plug-in file](docs/languages.md#plug-ins), with no change to readdef. A built-in one is in
[`src/readdef_source.py`](src/readdef_source.py) (reading source text) and
[`src/readdef_rules.py`](src/readdef_rules.py) (`BY_NAME_FIELD` and `rules()`).

1. Add its suffixes to `EXTENSIONS`, under ast-grep's name for the language, and remove them from `UNREAD`.
2. Add the node kinds that define a name: to `BY_NAME_FIELD` when the grammar has a `name` field, else a rule of its
   own in `rules()`. Add constants and variables there too.
3. Add what a `#!` line names to `INTERPRETERS`, its comment forms to `COMMENTS`, and a suffix to `PATH_SUFFIXES`.
4. Check `is_function()` and `FUNCTION_WORDS`, which decide what `-e` prints a block of.
5. Put a sample in `tests/fixtures/<language>/`, name it in `NAMES` of `tests/helpers.py`, and write tests that
   compare the whole output.
6. Update the usage text, `docs/languages.md` and `docs/reference.md`.

## Code scanning

CodeQL's default setup is enabled for this repository on GitHub. It needs nothing in this repository: no workflow
file and no build step for Python.

## Release

1. Set `version` in `pyproject.toml` and `VERSION` in `src/readdef_core.py`, run `uv lock`, and give the version its date
   in `CHANGELOG.md`.
2. Merge to `main`, then push the tag `v` followed by that version, for example `v0.1.0`.

`.github/workflows/release.yml` checks that tag and version match, runs CI and publishes the wheel and sdist that CI
built and installed. No token is stored: PyPI trusts the workflow (Trusted Publishing).

Before the first release, create the environment `pypi` in the repository's settings, and add a pending publisher for
GitHub at <https://pypi.org/manage/account/publishing/>:

| Field | Value |
|---|---|
| PyPI project name | `readdef` |
| Owner | `luukvisser` |
| Repository name | `readdef` |
| Workflow name | `release.yml` |
| Environment name | `pypi` |

A pending publisher does not reserve the name; the first release does.
