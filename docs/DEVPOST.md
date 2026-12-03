# Devpost submission: Fearless Ledger

> Paste-ready fields for https://cloud9.devpost.com/ (Category 2: League of Legends). Every number is taken from
> README.md, examples/ or docs/jetbrains/. Update them here if those change.

## Project name
Fearless Ledger

## Elevator pitch (≤200 characters)
Under Fearless Draft every champion you play is gone for the series. Fearless Ledger plans the whole Bo3/Bo5 at once: which comfort picks to spend in which game, and what to ban.

## Inspiration
Under Fearless Draft every champion a team plays is gone for the rest of the series. Coaches told Dot Esports that "from games four and five ... you always end up improvising". G2's analyst said top teams have "internal systems and software designed specifically for this", and most teams don't. The RFT.GG one-year review calls it "a Rubik's cube you have to solve". Existing draft assistants, including last year's Cloud9 winners, recommend the best pick inside *one* draft. Nobody plans which comfort picks to *spend* in which game.

## What it does
- **Plans the whole remaining series at once.** Every game × role slot gets a champion, each champion is used at most once, and each game is weighted by the probability it is actually played (Bo3/Bo5, from the current score). The core solver is exact linear assignment.
- **Coach-set synergies and sides.** Mid–jungle and bot–support synergy bonuses, side / first-pick awareness (on blue only the ban half of a threat applies), and re-planning after every game.
- **Fearless ban recommendations.** A ban doesn't burn a champion, but an opponent pick does, so it names bans that protect later planned picks.
- **Opponent scouting.** Re-estimates threats from the next opponent's own games, shrunk by sample size (w = n/(n+8)).
- **Real data in, no key needed.** GRID (Open Access), Oracle's Elixir CSV, or Leaguepedia Cargo; the last two need no key.
- **Staff-ready output.** A one-page staff brief and a no-install web UI running the same solver in the browser (parity-tested against scipy).

**Does it help?** Walk-forward backtest on real 2026 Cloud9 series: 32 series, 97 games, 485 slots per policy, inputs estimated only from games *before* each series. A planned pick counts as *available* if it wasn't banned, taken by the opponent, or already played.

| | Fearless Ledger | "best pick now" greedy |
|---|---|---|
| Pre-series plan available | 0.691 | 0.518 (+0.173, 95% CI 0.115–0.237) |
| Live re-plan available | 0.724 | 0.639 (+0.085, 95% CI 0.038–0.133) |

Limits: availability is a proxy, not wins, and on this metric scouting showed no clear gain.

## How we built it
Python (numpy, scipy `linear_sum_assignment`) for the planner, estimators and CLI, plus a dependency-free JavaScript port of the solver for the single-page web UI. Data adapters cover GRID, Oracle's Elixir and Leaguepedia Cargo.

**JetBrains tools** (raw evidence committed in `docs/jetbrains/`):
- **Qodana** (Qodana for Python, PyCharm 2026.3 engine) inspected the repo. We fixed 13 of 18 findings (unreachable code, shadowed names) and documented why we kept the other 5. Before/after SARIF reports and `qodana.yaml` are in the repo.
- **Junie CLI** (JetBrains AI coding agent) ran two sessions, with task prompts, stdout/stderr and CLI logs committed:
  1. Found untested public functions and added 4 unit tests.
  2. Added CLI input validation with `difflib` "did you mean" suggestions plus a test file. The suite grew to 61 passing tests.
  We reviewed every Junie diff and checked it by hand before committing.

## Challenges we ran into
- Synergy pairs make the problem non-separable. Exact enumeration is feasible for small pools (about 6P5² ≈ 5×10⁵), but Cloud9's real 11–16-champion pools exceed the cap, so that step falls back to a local search.
- Reproducing scipy's tie-breaking exactly in the browser, so web and Python plans match.
- Building an honest evaluation without counterfactual drafts. We chose availability and report its limits.

## Accomplishments that we're proud of
- On real Cloud9 series, planned picks were available 17 percentage points more often than greedy's (0.691 vs 0.518, 95% CI +0.115 to +0.237).
- Runs fully offline, with no vendor key required, from either a CLI or a no-install web page.

## What we learned
Most of the value in a Fearless series comes from *not* spending contested picks early. Scouting changes the plan much more than it changes the measured outcome.

## What's next for Fearless Ledger
Optimising for win probability instead of availability once outcome data allows it, and a live draft-phase companion view.

## Built with
python, numpy, scipy, javascript, html, qodana, junie, grid, leaguepedia, oracles-elixir

## Try it out
- Source code: https://github.com/whhhh1500/cloud9-skylimit (must be public before submitting)
- Web UI: `cd web && python3 -m http.server`, then open http://localhost:8000 (or open `web/index.html`)

## Video demo link
https://youtu.be/aYW8RdI_GTc (2:16, silent, English captions). A repo copy is in `docs/fearless_ledger_demo.mp4`.
