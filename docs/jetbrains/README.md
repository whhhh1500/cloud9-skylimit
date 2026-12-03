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

JetBrains IDE (PyCharm) and Junie usage evidence is still to be added. See the main README.
