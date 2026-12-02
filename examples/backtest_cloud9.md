# Walk-forward backtest: Cloud9

Source: `examples/wiki_history_lcs2026.json` (Leaguepedia Cargo, attribute https://lol.fandom.com/).
Window: since start, until end; each series needs >= 10 earlier Cloud9 games; sides model: none; opponent scouting: on.
Series evaluated: **32** (97 games); skipped for too little history: 4.

## Pre-series plan (whole series planned before G1)

| policy | slots | available | availability | Wilson 95% (naive) | bootstrap 95% (by series) | same pick same game | same pick in series | mean comfort planned | mean comfort realised |
|---|---|---|---|---|---|---|---|---|---|
| planner | 485 | 335 | 0.691 | [0.648, 0.730] | [0.645, 0.743] | 37 (0.076) | 112 (0.231) | 7.53 | 5.20 |
| greedy | 485 | 251 | 0.518 | [0.473, 0.562] | [0.462, 0.570] | 42 (0.087) | 132 (0.272) | 8.05 | 4.24 |

Availability difference planner - greedy: +0.173, bootstrap 95% [0.115, 0.237]. Same-game match difference: -0.011, bootstrap 95% [-0.040, 0.018]. Series where planner availability was higher / lower / tied: 25 / 3 / 4.

- planner unavailable because: banned 55, burned_by_opponent 35, burned_by_us 29, opponent_picked 31
- greedy unavailable because: banned 103, burned_by_opponent 36, burned_by_us 55, opponent_picked 40

## Live re-plan (re-solved before each game with real burns)

| policy | slots | available | availability | Wilson 95% (naive) | bootstrap 95% (by series) | same pick same game | same pick in series | mean comfort planned | mean comfort realised |
|---|---|---|---|---|---|---|---|---|---|
| planner | 485 | 351 | 0.724 | [0.682, 0.762] | [0.671, 0.778] | 62 (0.128) | 119 (0.245) | 7.99 | 5.81 |
| greedy | 485 | 310 | 0.639 | [0.595, 0.681] | [0.587, 0.691] | 60 (0.124) | 112 (0.231) | 8.35 | 5.39 |

Availability difference planner - greedy: +0.085, bootstrap 95% [0.038, 0.133]. Same-game match difference: +0.004, bootstrap 95% [-0.026, 0.033]. Series where planner availability was higher / lower / tied: 19 / 5 / 8.

- planner unavailable because: banned 97, opponent_picked 37
- greedy unavailable because: banned 130, opponent_picked 45

## Per series (pre-series plan)

| date | opponent | Bo | score | prior games | opp games (w) | planner avail | greedy avail | planner match | greedy match |
|---|---|---|---|---|---|---|---|---|---|
| 2026-02-22 | Sentinels | 5 | 3-0 | 10 | 13 (0.619) | 7/15 | 7/15 | 1 | 2 |
| 2026-03-01 | LYON (2024 American Team) | 5 | 1-3 | 13 | 18 (0.692) | 10/20 | 8/20 | 3 | 3 |
| 2026-03-04 | FURIA | 3 | 0-2 | 17 | 0 (0.0) | 8/10 | 7/10 | 3 | 3 |
| 2026-03-05 | RED Canids | 5 | 3-2 | 19 | 0 (0.0) | 14/25 | 13/25 | 3 | 4 |
| 2026-03-07 | Sentinels | 5 | 3-1 | 24 | 20 (0.714) | 10/20 | 3/20 | 1 | 0 |
| 2026-03-08 | FURIA | 5 | 0-3 | 28 | 2 (0.2) | 8/15 | 5/15 | 0 | 2 |
| 2026-04-04 | LYON (2024 American Team) | 3 | 2-1 | 31 | 22 (0.733) | 12/15 | 9/15 | 1 | 1 |
| 2026-04-12 | Sentinels | 3 | 2-1 | 34 | 27 (0.771) | 13/15 | 9/15 | 2 | 3 |
| 2026-04-15 | Dignitas | 3 | 2-0 | 37 | 12 (0.6) | 6/10 | 6/10 | 0 | 1 |
| 2026-04-18 | Disguised | 3 | 2-0 | 39 | 22 (0.733) | 9/10 | 6/10 | 0 | 0 |
| 2026-04-21 | Sentinels | 3 | 0-2 | 41 | 33 (0.805) | 7/10 | 5/10 | 2 | 1 |
| 2026-04-22 | Team Liquid | 3 | 0-2 | 43 | 23 (0.742) | 7/10 | 3/10 | 1 | 0 |
| 2026-04-25 | Shopify Rebellion | 3 | 2-0 | 45 | 12 (0.6) | 10/10 | 5/10 | 0 | 1 |
| 2026-05-02 | Dignitas | 3 | 2-1 | 47 | 19 (0.704) | 11/15 | 5/15 | 2 | 0 |
| 2026-05-10 | FlyQuest | 3 | 2-1 | 50 | 27 (0.771) | 12/15 | 5/15 | 0 | 0 |
| 2026-05-16 | Team Liquid | 3 | 2-0 | 53 | 33 (0.805) | 8/10 | 5/10 | 0 | 1 |
| 2026-05-23 | FlyQuest | 5 | 3-2 | 55 | 33 (0.805) | 18/25 | 8/25 | 1 | 1 |
| 2026-06-07 | LYON (2024 American Team) | 5 | 0-3 | 60 | 45 (0.849) | 11/15 | 7/15 | 1 | 0 |
| 2026-06-13 | Team Liquid | 5 | 0-3 | 63 | 47 (0.855) | 12/15 | 9/15 | 3 | 3 |
| 2026-07-26 | Team Liquid | 3 | 0-2 | 66 | 53 (0.869) | 8/10 | 8/10 | 0 | 1 |
| 2026-08-01 | Dignitas | 3 | 2-1 | 68 | 29 (0.784) | 10/15 | 11/15 | 1 | 0 |
| 2026-08-08 | Disguised | 3 | 2-1 | 71 | 36 (0.818) | 13/15 | 10/15 | 1 | 1 |
| 2026-08-16 | FlyQuest | 3 | 2-0 | 74 | 51 (0.864) | 9/10 | 7/10 | 0 | 1 |
| 2026-08-29 | LYON (2024 American Team) | 3 | 0-2 | 76 | 60 (0.882) | 10/10 | 7/10 | 0 | 1 |
| 2026-08-30 | Shopify Rebellion | 3 | 2-1 | 78 | 37 (0.822) | 9/15 | 9/15 | 1 | 0 |
| 2026-09-05 | Sentinels | 3 | 2-0 | 81 | 62 (0.886) | 8/10 | 6/10 | 3 | 2 |
| 2026-09-12 | Shopify Rebellion | 5 | 3-0 | 83 | 42 (0.84) | 8/15 | 7/15 | 0 | 3 |
| 2026-09-19 | LYON (2024 American Team) | 5 | 3-1 | 86 | 66 (0.892) | 12/20 | 13/20 | 0 | 1 |
| 2026-09-27 | Team Liquid | 5 | 1-3 | 90 | 71 (0.899) | 11/20 | 14/20 | 1 | 0 |
| 2026-10-03 | LYON (2024 American Team) | 5 | 1-3 | 94 | 74 (0.902) | 14/20 | 13/20 | 0 | 3 |
| 2026-10-15 | Karmine Corp | 5 | 2-3 | 98 | 0 (0.0) | 19/25 | 11/25 | 5 | 2 |
| 2026-10-16 | FURIA | 5 | 1-3 | 103 | 5 (0.385) | 11/20 | 10/20 | 1 | 1 |

Definitions: a slot is one role in one game actually played. *Available* = not banned by either side in that game, not picked by the opponent in that game, not played by either team earlier in the series. *Same pick* = the team really played that champion in that role. *Mean comfort planned* = average estimated comfort (0-10) of the planned slots; *realised* counts an unavailable slot as 0, so a plan cannot look good just by naming obscure champions nobody bans. Bootstrap resamples whole series (2000 draws, seed 0). This measures whether the plan survived real drafts, not whether it would have won games.
