# JetBrains Qodana inspection: Fearless Ledger

**Tool:** JetBrains Qodana CLI 2026.3.2, linter `qodana-python-community` (Qodana for Python
Community, build QDPYC-263.8792, the PyCharm 2026.3 inspection engine), run in native mode
(`--within-docker false`) on Linux x86_64. Profile: `qodana.starter`. Date: 2026-12-03.

```
qodana scan -i . --linter qodana-python-community --within-docker false
```

(`qodana.yaml` in the repo root pins the linter and profile, so a bare `qodana scan` reproduces it.)

## Result

| Run | Problems | High | Moderate | Raw report |
|---|---:|---:|---:|---|
| Before fixes (commit `beeed7f`) | 18 | 4 | 14 | [qodana-before.sarif.json](qodana-before.sarif.json) |
| After fixes | 5 | 1 | 4 | [qodana-after.sarif.json](qodana-after.sarif.json) |

13 of 18 findings fixed. The 38-test suite passes after the changes (`python3 -m pytest -q`).

## Findings and what was done

| Inspection | Severity | Count | Action |
|---|---|---:|---|
| Unreachable code (`estimate.py` 47, 63, 72) | High | 3 | **Fixed.** `return 2` after `ArgumentParser.error()`, which always exits. Dead code removed. |
| Shadowing names from outer scopes | Moderate | 7 | **Fixed.** Sort-key lambdas and nested helpers (`backtest.py`, `brief.py`, `grid_estimates.py`, `planner.py`) reused a loop variable's name. Renamed so a later edit can't accidentally read the outer value. |
| Redundant parentheses | Moderate | 3 | **Fixed.** Tuple returns in `backtest.wilson` and `oracles` sort key. |
| PEP 8 naming (`W`, `G`, `L`) | Moderate | 3 | Kept. Matrix and count names follow the math notation used in the code and docstrings. |
| Unused parameter `threats` in `greedy_baseline` | Moderate | 1 | Kept on purpose. The greedy baseline ignores opponent threats by design. The parameter keeps its call signature the same as the planner's. |
| Stub packages advertiser (`scipy-stubs`) | High | 1 | Kept. This suggests a dev-environment type-stub package. It is not a defect in the code. |

The per-inspection timing tables Qodana produced are kept as CSV:
[before](qodana-before-inspections.csv), [after](qodana-after-inspections.csv).

## Junie CLI (AI workflow)

**Tool:** JetBrains Junie CLI 26.9.7 (build 3110.7), authenticated with a JetBrains account.
Date: 2026-12-03 (UTC+8). Non-interactive run:

```
junie --skip-update-check --project=. --share-anonymous-statistics=false \
  --output-format=json-stream --json-output-file=docs/jetbrains/junie/session-20261203-1429.jsonl \
  --task="..."
```

The task asked Junie to find public `fearless_ledger` functions with no unit-test coverage and add
focused tests in `tests/test_junie_coverage.py`. Junie identified `replan_after_game` and
`iter_games`, wrote four tests (mid-series replan / burn exclusion / reach and sides; GRID history
fixture plus role/alias/input-shape normalization for `iter_games`), and did not change package code.

`python3 -m pytest -q`: **42 passed** in about 115s (38 existing + 4 new). Session evidence is in
[`junie/`](junie/) (task prompt, stdout, pytest log, JSONL session, CLI logs). CLI logs were
scanned for tokens and secrets; an email address and HTTP trace-id header values were redacted
before commit. A first attempt at 14:26 UTC+8 exited immediately because of an invalid
`--trust-project` flag; that run's logs are kept too.

### Second Junie task: CLI input validation (feature)

Date: 2026-12-03 15:26 UTC+8, same CLI and flags, session file
[`junie/session-20261203-1526.jsonl`](junie/session-20261203-1526.jsonl), prompt in
[`junie/task-20261203-1526.txt`](junie/task-20261203-1526.txt).

The task asked Junie to replace raw tracebacks in the planner CLI with clear one-line errors. Junie added
`validate_inputs()` to `fearless_ledger/cli.py`, which checks for: a missing file or bad JSON, a missing or empty `pools`,
`--burned` champions that are in no pool (with a `difflib` suggestion), `--best-of` not in {1, 3, 5},
`--p-win` outside (0, 1), and `--next-game` outside 1..best-of. It also wrote `tests/test_cli_validation.py`. Valid inputs behave
as before (`examples/demo_team.json` exits 0). A manual check after the run:

```
$ python -m fearless_ledger.cli examples/demo_team.json --burned Ahrri
Error: unknown champion(s) in --burned: 'Ahrri' (did you mean 'Ahri'?)   # exit 1
```

`python3 -m pytest -q`: **61 passed**. We reviewed the diff before committing it (commit `8258990`). We masked HTTP trace-id values
in the CLI logs, and the logs contain no emails or tokens.

PyCharm project (`.idea`) evidence is still optional and is not in this commit.
