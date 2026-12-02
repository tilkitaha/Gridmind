# GridMind Lab

The desktop workbench of the GridMind thesis. It runs the simulations of the Polish day-ahead study on any battery, ran the 15-day live paper test, turns trading results into an investment case, re-runs every thesis experiment against its recorded result and exports the thesis figures. It uses the research code of this repository (`src/gridmind_research`), so a result in the app and a result of the scripts mean the same thing.

Screenshots and the method of the live test: [docs/GRIDMIND_LAB.md](../docs/GRIDMIND_LAB.md). Development history: [CHANGELOG.md](CHANGELOG.md).

## Start

From the repository root, with the repository's Python environment:

```bash
python -m pip install -r requirements-extension.txt -r lab/requirements.txt
python lab/run_lab.py
```

On Windows the small launcher in `launcher/` can be built into `GridMind Lab.exe`, which starts `run_lab.py` with the repository's `.venv` (`python lab/launcher/build.py`; the exe itself is not committed).

## Pages

| Page | What it does |
|---|---|
| Simulation lab | Any battery, any day or period, every agent on the same prices |
| Live test | Paper trading: schedules fixed before the 12:00 gate, scored after publication, hash-chained ledger |
| Finance | NPV, IRR, payback, LCOS and sensitivity from a simulated period |
| Data | ENTSO-E token, downloads, hash checks of every price file |
| Experiments | Every thesis experiment, re-run and compared number by number with the recorded result |
| Chart studio | Thesis figures (Times, 15 cm, 300 dpi PNG and PDF) with the LaTeX block |

## ENTSO-E data

The prices come from the ENTSO-E Transparency Platform and are used under its Terms of Use; the rules this repository follows are in [docs/ENTSOE_DATA_USE.md](../docs/ENTSOE_DATA_USE.md). In short:

- **Token.** Each user downloads with their own ENTSO-E security token. The app keeps it in the Windows Credential Manager, or reads it from the `ENTSOE_TOKEN` variable; it is never written to a file, a log or the provenance, and it is passed to child processes in the environment, never on the command line.
- **Prices stay local.** Downloaded responses and day files go to `data/polish/*/raw` and `data/polish/*/days`, which git ignores. Only `provenance.json`, with the query, retrieval time and SHA-256 of every file, is committed.
- **Results only.** "Add to the thesis repository" copies a result into `results/` with an `ORIGIN.json`; anything that carries a price series is refused.
- **Reports.** The full daily report of the live test, with every quarter-hour price, is written to `~/Desktop/GridMind Lab Reports`, outside the repository. The public report in `results/live_paper_trading/reports/` has the same results without prices.

## What the app writes

| Where | What | Committed |
|---|---|---|
| `lab/outputs/` | Figures, logs, runs, screenshots | No (git-ignored) |
| `data/polish/live/raw`, `data/polish/live/days` | ENTSO-E responses and day files | No (git-ignored) |
| `data/polish/live/provenance.json` | SHA-256 of every downloaded file | Yes |
| `results/live_paper_trading/` | Ledger, standings, public daily reports | Yes |
| `results/finance/`, `results/lab/` | Results published from the app, never overwritten | Yes |

A local `lab/lab.json` (git-ignored) can override the repository path, the output folder or the report folder.

## Live paper test

The test ran for 15 delivery days, October 26–November 9, 2026, and is complete. During the test two Windows Task Scheduler tasks (folder "GridMind Lab") ran `live_task.py commit` at 10:00 and `live_task.py score` at 14:30 Warsaw time; after the fifteenth day the commit step stops by itself.

```bash
python lab/live_task.py status          # ledger check and standings
python lab/verify_live_schedules.py     # recompute every schedule from the price history before its delivery day
```

`verify_live_schedules.py` needs the development and live price files on the computer (Data page, own token). It rebuilds the price history and the forecast of every ledger entry, checks both SHA-256 hashes and recomputes the 96 power values of every agent.

## Tests and style

```bash
python -m pytest lab/tests
python -m ruff check lab
```

The lab tests need PySide6 and, for some of them, the local price files, so they run on the team computer rather than in the repository's CI.
