# Fearless Ledger

**A series-level champion budget planner for League of Legends Fearless Draft.**
Category 2 (LoL) entry for Cloud9 × JetBrains: Sky's The Limit 2026.

## The problem

Under Fearless Draft every champion played in a series is gone for the rest of that
series. Coaches no longer prepare a handful of drilled comps; they have to decide
*which comfort picks to spend in which game*, knowing games 4–5 may never happen
and that the opponent will deny some of their best picks.

Evidence that this is a real, current pain for pro staffs:

- Coaches from five regions (Dot Esports): "from games four and five ... you always end up
  improvising"; G2 analyst Rodrigo: "we have internal systems and software designed
  specifically for this" — top teams build in-house tools, most teams do not have them.
  https://dotesports.com/league-of-legends/news/coaches-from-five-regions-explain-how-fearless-draft-transformed-lol-esports
- RFT.GG one-year review: "It's like a Rubik's cube you have to solve — what's left, what am I forced to play?";
  coaches now "think in combinations ... that can be reassembled across games as the pool depletes".
  https://rft.gg/news/fear-no-more-first-assessment-of-fearless-draft-after-a-full-year
- r/PedroPeepos "BO5 Fearless draft strategy": spend priority picks early vs. save them for a Bo5 is an open question.
  https://www.reddit.com/r/PedroPeepos/comments/1o2gya3/bo5_fearless_draft_strategy/
- The hackathon brief itself asks for tools that "eliminate spreadsheet chaos" and a Fearless-aware draft organizer.

## What it does (current MVP)

- Takes each player's champion pool (comfort × meta value), the opponent's threat list
  (probability a champion gets picked/banned away), series length and an estimated win rate.
- Computes the probability each game is actually played (Bo3/Bo5, from the current score).
- Solves the whole series at once as an assignment problem (game × role slots → champions,
  each champion used at most once) with an exact linear-assignment solver (scipy `linear_sum_assignment`) — an exact optimum, not a heuristic.
- Mid–jungle and bot–support **synergy pairs**: a coach-set bonus if both champions are played
  in the same game. The bonus is inside the objective (exact enumeration of the pair
  assignments, typically 6P5² ≈ 5×10⁵), not a post-pass.
- **Side / first-pick awareness**: each remaining game can be blue (first pick) or red
  (counter-pick). On blue only the ban half of an opponent threat applies, because you can
  first-pick a contested champion after bans; on red the full threat (ban + opponent first
  pick) applies. Optional first-pick and counter-pick bonuses are added on the matching side.
- Re-plans after every game with both teams' burned champions removed.
- Compares against the "best pick now" greedy policy that single-draft recommenders follow.
- Estimates those inputs from a GRID-like history dump, a live GRID pull (when `GRID_API_KEY` is set), a public Oracle's Elixir match CSV, or a live Leaguepedia Cargo pull — the last two need no vendor key. Date / patch / tournament filters keep the estimate on the current split or patch, not the whole year.
- Renders a one-page pre-series staff brief (why this pick, in this game, on this side; what is held and why).
- **Fearless ban recommendations** for the next game: because a ban does not burn a champion for later games but an opponent *pick* would, the planner names up to five bans that protect a later planned pick or a high-value spare. Never bans a champion planned for the current game. On our red (opponent first pick) the full threat is used; on our blue only the pick share of the threat applies.
- **Opponent scouting** (`--opponent TEAM`): a Bo5 is against one team, so the threat list is
  re-estimated from that team's own games (their pick-or-ban rate per champion) and shrunk toward
  the general list by sample size (`w = n/(n+8)`), same source and date window. Head-to-head games
  are counted. The estimate reports which of our pool champions moved and what the tailored plan
  is worth against the generic plan, both scored against that opponent.

```bash
pip install -r requirements.txt
python -m fearless_ledger.cli examples/demo_team.json
python -m fearless_ledger.cli examples/demo_team.json --sides alternate
python -m fearless_ledger.cli examples/demo_team.json --sides alternate --brief examples/demo_brief.md
python -m fearless_ledger.cli examples/demo_team.json --next-game 3 --burned "Aatrox,Vi,Orianna,Varus,Rell,Azir"
# Optional: estimate pools / threats / synergies from a GRID-like history dump
python -m fearless_ledger.estimate examples/grid_history.json --team Demo --out examples/estimated_team.json
# Live GRID pull (Cloud9 x JetBrains Open Access) once GRID_API_KEY is set:
# python -m fearless_ledger.estimate --from-grid "Cloud9" --out examples/estimated_team.json
# No API key: the same estimator reads a local Oracle's Elixir match CSV
# (https://oracleselixir.com/tools/downloads — fetch at most once per day):
python -m fearless_ledger.estimate --from-oe examples/oe_history.csv --team Demo --out examples/oe_estimated_team.json
python -m fearless_ledger.estimate --from-oe 2026_LoL_esports_match_data_from_OraclesElixir.csv --list-teams
python -m fearless_ledger.cli examples/oe_estimated_team.json --sides alternate --brief examples/oe_brief.md
# Drive often blocks cloud IPs; Leaguepedia Cargo pulls one team with no file:
python -m fearless_ledger.estimate --from-wiki Cloud9 --list-tournaments
python -m fearless_ledger.estimate --from-wiki Cloud9 --since 2026-08-01 --out examples/cloud9_estimated_team.json
python -m fearless_ledger.cli examples/cloud9_estimated_team.json --sides alternate --brief examples/cloud9_brief.md
# OE / wiki windows: --since / --until / --patch / --tournament
# Tailor threats to the next opponent (works with history JSON, --from-oe, --from-wiki, --from-grid):
python -m fearless_ledger.estimate --from-wiki Cloud9 --since 2026-08-01 --opponent "Team Liquid" --out examples/cloud9_vs_team_liquid.json
python -m fearless_ledger.cli examples/cloud9_vs_team_liquid.json --sides alternate --brief
```

Scouting example (Leaguepedia, since 2026-08-01): Team Liquid has 31 games in the window (4 against Cloud9),
weight 0.795. Cassiopeia moves from 41% general threat to 83% (Liquid picked or banned it in 94% of
their games), Vi from 44% to 63%, while Bard drops from 28% to 11%. The tailored plan changes 13 of 25
slots and is worth **131.8 vs. 129.3** for the generic plan when both are scored against Liquid's
threats (+2.0% inside the model; see [Backtest](#backtest) for what survives real drafts — on availability, scouting did not measurably help). Against FlyQuest (38 games, weight 0.826): 130.2 vs. 128.7, 11 slots changed.

On the bundled fictional demo, without synergies or sides, the planner's expected series value is 144.7 vs. 135.1 for greedy
under the same model: it holds contested picks (Azir, Kalista) instead of losing them, and
spreads comfort picks across the games that are likely to be played.
With the demo synergy table (e.g. Sylas+Vi, Xayah+Rakan), the plan is **157.8 vs. greedy 138.3**:
it will sit a slightly weaker comfort pick to unlock a combo, and it still refuses high-threat Azir/Kalista.
With alternating sides (G1 blue) and the demo first-pick / counter-pick table, the plan is
**166.8 vs. greedy 148.5**. Azir (threat 50%) is now spent on blue game 1 with Xin Zhao, where
only the ban half of the threat applies and a first-pick bonus is added; Jax and Ezreal are held
for red (counter-pick) games. High-threat Kalista is still refused.

The same planner, but fed pools / threats / synergies estimated from the bundled Oracle's Elixir-shaped fixture (`examples/oe_history.csv`, 16 games for Demo; numbers match the GRID-shaped dump), plans **117.8 vs. greedy 109.9 (+7.2%)** with alternating sides. G1 spends Aatrox / Vi / Sylas / Varus / Rell on blue (Sylas+Vi, Varus+Rell). The comfort scores here come from volume and win rate, not a hand-tuned tier list, so the absolute value is lower than the authored demo; the planner still beats "best pick now".

For a real roster, `--from-wiki Cloud9` pulls Leaguepedia scoreboards (attribute [lol.fandom.com](https://lol.fandom.com/)) and the same estimator. A 2026 window from 1 August through Worlds Play-In (39 games, Leaguepedia) is saved in `examples/cloud9_estimated_team.json` / `examples/cloud9_brief.md`: **134.4 vs. greedy 117.5 (+14.4%)** with alternating sides. G1 on blue spends Rumble / Jarvan IV / Orianna / Ezreal / Karma (Orianna+Jarvan IV, Ezreal+Karma); Kalista+Renata Glasc is held for a later blue game. Suggested G1 bans on that estimate: Gnar (protect for G3), Vi and Nocturne (high-threat jungle spares), Syndra (protect for G3), Sylas (protect for G2). Alternatively, point `--from-oe` at a local daily OE CSV (fetch at most once per day; do not commit the 70+ MB file). Both accept `--since` / `--until` / `--patch` so late-split form is not diluted by Lock-In games.

## Backtest

`python -m fearless_ledger.backtest examples/wiki_history_lcs2026.json --team Cloud9 --out examples/backtest_cloud9.md`

Walk-forward on real 2026 series. `examples/wiki_history_lcs2026.json` is one Leaguepedia Cargo pull
(all LCS 2026 games plus every Cloud9 game, 289 games). For each Cloud9 series in date order, pools /
threats / synergies are re-estimated from games **strictly before** that series, threats are scouted
toward the actual opponent (LCS opponents only; Americas Cup / Worlds opponents have no games in the
file and fall back to general threats), and both the Fearless Ledger plan and the "best pick now"
greedy plan are checked against the games actually played. A slot counts as *available* if that
champion was not banned by either side in that game, not picked by the opponent, and not played by
either team earlier in the series. Series with fewer than 10 earlier Cloud9 games are skipped.

32 series (97 games, 485 slots per policy; 4 early series skipped):

| | planner | greedy | difference (series bootstrap 95%) |
|---|---|---|---|
| Pre-series plan: available | 335/485 = 0.691 | 251/485 = 0.518 | +0.173 [0.115, 0.237] |
| Pre-series plan: same champion Cloud9 played (same game) | 37 (0.076) | 42 (0.087) | -0.011 [-0.040, 0.018] |
| Live re-plan before each game: available | 351/485 = 0.724 | 310/485 = 0.639 | +0.085 [0.038, 0.133] |
| Live re-plan: same champion Cloud9 played (same game) | 62 (0.128) | 60 (0.124) | +0.004 [-0.026, 0.033] |

Planner availability was higher in 25 of 32 series, lower in 3 (pre-series plan). Mean planned comfort is
lower for the planner (7.53 vs 8.05) because it avoids contested picks; counting an unavailable slot as 0,
the realised comfort is 5.20 vs 4.24. With opponent scouting switched off (`--no-scout`) planner
availability is 0.699 pre-series and 0.711 live, so on this metric the scouting step shows no clear gain.

What this does **not** show: availability is a proxy, not wins. Opponents would have drafted differently
against a different plan, overlap with Cloud9's real picks is low for both policies (the estimator only
knows champions already played), and 32 series from one team is a small sample. Full table, unavailable
reasons and per-series rows: [`examples/backtest_cloud9.md`](examples/backtest_cloud9.md).

## Demo video

**Watch on YouTube: https://youtu.be/aYW8RdI_GTc** (2:16, silent, English captions in a bar below the page). It walks through the web UI: Cloud9 2026 late-split plan, Team Liquid scouting, mid-series re-plan after a burned pick, and the walk-forward backtest numbers. A copy is in [docs/fearless_ledger_demo.mp4](docs/fearless_ledger_demo.mp4); re-record with `python3 scripts/record_demo.py`.

## Web UI (no install)

`web/` is a dependency-free single page: `cd web && python3 -m http.server` and open
http://localhost:8000 (or just open `web/index.html`). It runs the same exact optimiser in the
browser (a line-by-line port of scipy's shortest-augmenting-path assignment solver, including its
tie-breaking, plus pair enumeration in `web/planner.js`; checked against the Python/scipy solver on 40
random series in `tests/test_web_parity.py`, and on the real Cloud9 estimate in `tests/test_web_scout_parity.py`).

- Series plan table: every remaining game × role, with the probability each game is played.
- Click any champion to mark it burned; set the score and the plan re-solves for the rest of the series.
- Pool burn-down per role: burned / planned / spare picks.
- Planned value vs. "best pick now" greedy, live, including synergy bonuses.
- Synergy pairs shown on the plan and editable in the JSON.
- Side of each game (Blue / Red), with first-pick and counter-pick bonuses, also editable in the JSON.
- One-page **staff brief**: game-by-game picks with reasons (combo, first-pick / counter, contested),
  champions deliberately held, recommended bans for the next game, where the plan disagrees with "best pick now", leftover comfort, and late-series risks.
  Export as Markdown or print the page. If a planned pick is denied, mark it burned and re-plan.
- **Load Cloud9 (2026 late split)** bakes the Leaguepedia estimate into the page (no network). **Load demo** returns to the fictional roster.
- **Bans for the next game**: a panel lists protect vs spare recommendations with reasons; it updates when you burn a champion or change the score / side.
- **Opponent** selector (next to *Load Cloud9*): pick one of the seven LCS teams Cloud9 played since
  2026-08-01 (Team Liquid, FlyQuest, Shopify Rebellion, LYON, Dignitas, Disguised, Sentinels). The threat
  list is replaced by that team's tailored threats and the plan, bans and brief re-solve. A scouting panel
  shows the team's sample (n games, head-to-head, weight `w = n/(n+8)`), **tailored vs generic plan value,
  both scored against this opponent**, the slots that changed, and our pool champions whose threat moved
  most (general → tailored, with the team's own pick/ban rate). The tables are baked offline by
  `python3 scripts/bake_opponents.py` from `examples/wiki_history_lcs2026.json` with the same
  `fearless_ledger.scout` code (`web/opponents_data.js`, ~14 KB, no network); `tests/test_web_scout_parity.py`
  checks threats, plan values, changed slots and moved champions against Python for every team.
  Deep link: `index.html#opponent=FlyQuest`. On this LCS-only file (fewer games per team than the live
  pull quoted above): FlyQuest 23 games, w 0.742, **134.6 vs 129.7**, 13 slots changed; Team Liquid
  24 games, w 0.75, 131.4 vs 131.8 — with Cloud9's 11–16-champion pools the mid–jungle / bot–support
  step exceeds the enumeration cap and uses a local search (Python and browser alike), so a tailored plan
  can trail slightly.
- Edit pools, threats, synergies, sides and side prefs as JSON.

![Web UI after game 1](docs/web_ui.png)

## How this differs from existing tools

| Existing | What it does | Fearless Ledger |
|---|---|---|
| Last year's Cloud9 winners (Cloud9 Draft Assistant, Synapse, DraftOracle…) | recommend the best pick/ban *within one draft* | plans the *whole series*: which picks to spend in which game, and which champions to ban this game so a later pick is not burned |
| Fearless draft lobby simulators (e.g. drafter-style pick/ban boards) | enforce the rule, no planning | optimises allocation and re-plans after each game |
| Team spreadsheets | manual tier lists walked top-down | exact optimiser + series-reach weighting + opponent denial + synergy pairs + side / first-pick |

## Roadmap

2. ~~GRID data: estimate comfort / threats / pair rates from match history.~~ Done as `fearless_ledger.estimate` over a GRID Series State-like dump (`examples/grid_history.json`). Live pull with `GRID_API_KEY` via `grid_client`. Public Oracle's Elixir CSVs (`--from-oe`) and Leaguepedia Cargo (`--from-wiki`, no Drive file) feed the same estimator; `--since` / `--until` / `--patch` / `--tournament` narrow the window.
3. ~~Side / first-pick awareness.~~ Done (blue/red availability + first-pick/counter bonuses, Python and browser). Next: tighter synergy when a live GRID pull gives real pair rates.
4. ~~Export a one-page pre-series plan for the coaching staff.~~ Done as `fearless_ledger.brief`
   (CLI `--brief`, `examples/demo_brief.md`, and the Web UI staff-brief panel / print).
5. ~~Fearless ban recommendations for the next game.~~ Done as `fearless_ledger.planner.suggest_bans`
   (Python and browser; included in the staff brief and the Web UI ban panel). Protects later planned
   picks and high-value spares; never bans the current game's planned champions.
6. ~~Opponent-specific threats.~~ Done as `fearless_ledger.scout` (`--opponent TEAM`, shrinkage toward the
   general list, payoff vs. the generic plan), and in the Web UI (Opponent selector with baked per-team
   threat tables for Cloud9's LCS opponents, payoff panel, parity-tested against Python).

## Built with JetBrains

- **JetBrains Qodana** (CLI 2026.3.2, linter `qodana-python-community`, build QDPYC-263.8792, the
  PyCharm 2026.3 inspection engine) inspected the whole repository in native mode. The first run
  found **18 problems** (4 high, 14 moderate). The real ones were 3 unreachable-code blocks, 7 shadowed
  names and 3 redundant parentheses. **13 were fixed**, and a re-run shows **5 remaining**: math-style
  matrix names, an intentionally unused baseline parameter and a `scipy-stubs` suggestion, each kept
  with a stated reason. All 38 tests passed after the fixes; the suite is now 42 after the Junie tests below. Reports (SARIF) and a summary are in
  [`docs/jetbrains/`](docs/jetbrains/). `qodana.yaml` makes the run reproducible.
- **JetBrains Junie CLI** 26.9.7 (build 3110.7) wrote `tests/test_junie_coverage.py`, covering two
  previously untested public functions (`replan_after_game` and `iter_games`). The full suite is
  **42 passed**. Task prompt, session log and pytest output are in
  [`docs/jetbrains/junie/`](docs/jetbrains/junie/). See [`docs/jetbrains/README.md`](docs/jetbrains/README.md).

## License

MIT — see [LICENSE](LICENSE).
