# Rules for agents in this repository

- Set-up, checks and how to add a language: [CONTRIBUTING.md](CONTRIBUTING.md). Run the checks before a change is done.
- `src/readdef` stays a small start file: Python caches the compiled `readdef_core.py`, not the script it starts.
- Every change in behaviour has a test of the output, and `docs/reference.md` follows it.
- `docs/agents.md` holds exactly what `readdef --agents` prints.
- A number in the documentation comes from a file in `benchmarks/results/`; `<MEASURE>` stands where there is none.
- Draw the diagrams and charts with `benchmarks/charts.py`; never edit its SVG files by hand.
- Comments and documents describe the current state, not the history.
