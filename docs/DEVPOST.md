# Devpost submission draft: Fearless Ledger

> Working draft for https://cloud9.devpost.com/ (Category 2: League of Legends). Every number below is taken from
> README.md, examples/ or docs/jetbrains/. Update them if those change.

**Tagline:** Plan the whole Fearless Bo5, not just the next draft.

## Inspiration
Under Fearless Draft every champion a team plays is gone for the rest of the series. Coaches told Dot Esports that
"from games four and five ... you always end up improvising". G2's analyst said top teams have
"internal systems and software designed specifically for this", and most teams don't. The RFT.GG one-year review calls it
"a Rubik's cube you have to solve". Existing draft assistants, including last year's Cloud9 winners, recommend the best pick inside
*one* draft. Nobody plans which comfort picks to *spend* in which game.

## What it does
- Solves the whole remaining series at once. Every game × role slot is assigned a champion, each champion is used at most once, and each game is
  weighted by the probability it is actually played (Bo3/Bo5, from the current score). The solver is exact linear assignment.
- Coach-set mid–jungle and bot–support synergy bonuses, side / first-pick awareness (on blue only the ban half of a threat
  applies), and re-planning after every game.
- Fearless ban recommendations. A ban doesn't burn a champion, but an opponent pick does, so it names bans that protect later planned picks.
- Opponent scouting. It re-estimates threats from the next opponent's own games, shrunk by sample size (w = n/(n+8)).
- Inputs come from GRID (Open Access), Oracle's Elixir CSV, or Leaguepedia Cargo. The last two need no key.
- A one-page staff brief and a no-install web UI with the same solver ported to the browser (parity-tested against scipy).

## Does it help? (walk-forward backtest, real 2026 Cloud9 series)
32 series, 97 games, 485 slots per policy. Inputs are estimated only from games *before* each series. A planned pick counts as *available* if it
wasn't banned, taken by the opponent, or already played in the series.

| | Fearless Ledger | "best pick now" greedy |
|---|---|---|
| Pre-series plan available | 0.691 | 0.518 (+0.173, 95% CI 0.115–0.237) |
| Live re-plan available | 0.724 | 0.639 (+0.085, 95% CI 0.038–0.133) |

What this does **not** show: availability is a proxy, not wins, and on this metric scouting showed no clear gain. The README covers both.

## How we built it
Python (numpy / scipy `linear_sum_assignment`), with a dependency-free JS port of the solver for the web UI. Data adapters
for GRID, Oracle's Elixir and Leaguepedia.

**JetBrains tools** (details and raw evidence in `docs/jetbrains/`):
- **Qodana** (Qodana for Python, PyCharm 2026.3 engine) inspected the repo. We fixed 13 of 18 findings (unreachable code, shadowed
  names) and documented the 5 we kept. The SARIF reports from before and after are in the repo, along with `qodana.yaml`.
- **Junie CLI** (AI coding agent, JetBrains account) ran two sessions, both with logs committed:
  1. Found untested public functions and added 4 unit tests.
  2. Added CLI input validation with `difflib` suggestions plus a test file. The suite grew to 61 passing tests.
  We reviewed every Junie diff and checked it by hand before committing.

## Challenges
- Synergy pairs make the problem non-separable. Enumerating them exactly is feasible for small pools (about 6P5² ≈ 5×10⁵).
  Cloud9's real 11–16-champion pools exceed the cap, so that step falls back to a local search.
- Reproducing scipy's tie-breaking exactly in the browser, so the web and Python plans match.
- Building an honest evaluation without counterfactual drafts. We chose availability and report its limits.

## Accomplishments
- On real Cloud9 series, the planned picks were available 17 percentage points more often than greedy's.
- Runs fully offline, with no vendor key required.

## What we learned
Most of the value in a Fearless series comes from *not* spending contested picks early. Scouting changes the plan much more
than it changes the measured outcome.

## What's next
Optimising for win probability instead of availability once outcome data allows it, and a live draft-phase companion view.

## Built with
python, numpy, scipy, javascript, html, qodana, junie, grid, leaguepedia, oracles-elixir

## Links
- Repo: https://github.com/whhhh1500/cloud9-skylimit (make public before submitting)
- Demo video: [docs/fearless_ledger_demo.mp4](fearless_ledger_demo.mp4) (2:15, silent, English captions below the page). Upload this file to YouTube or Devpost before submitting; the repo copy is the master.
