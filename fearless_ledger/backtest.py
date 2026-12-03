"""Walk-forward backtest on real series: did the planned champions survive the draft?

For every real series of TEAM (games grouped by match, in date order) we rebuild
the estimate from games played strictly before that series (same estimator and
opponent scouting as the CLI), then produce two plans from that pre-series state:

  planner   plan_series(...)       the Fearless Ledger series plan
  greedy    greedy_baseline(...)   "best pick now": top comfort pick per role, per game

Both are checked against the games that were actually played.

Metrics (per planned slot = one role in one played game):

  available   the planned champion was still pickable for TEAM in that game:
              not banned by either side in that game, not picked by the opponent
              in that game, and not burned earlier in the series by either team
              (hard Fearless). A champion TEAM really played in an earlier game
              counts as burned, even if the plan wanted it later; that is the
              real cost of a plan disagreeing with what happened.
  match_game  TEAM actually played the planned champion in that role in that game.
  match_series TEAM played the planned champion in that role in any game of the series.

Availability alone would reward naming obscure champions nobody bans, so every
slot also carries its pre-series comfort score: mean comfort planned, and mean
"realised" comfort where an unavailable slot scores 0.

Caveats, stated up front: availability is a proxy, not a win-rate. It cannot tell
whether a pick would have won, and the opponent's bans would have reacted to a
different draft. Slots inside a series are correlated, so confidence intervals
bootstrap whole series. Wilson intervals on raw slot counts are shown for
reference only (they treat slots as independent and are too narrow).

A second, "live" mode re-plans before every game with the real burns so far
(how the tool is used during a series). There the burned check cannot fail, so
it isolates ban / opponent-pick losses.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

from .grid_estimates import estimate
from .planner import ROLES, greedy_baseline, plan_series
from .scout import apply_scouting
from .wiki import load_wiki_rows

POLICIES = ("planner", "greedy")


# ---------------------------------------------------------------- loading

def load_games(path_or_obj) -> list[dict]:
    """Return a flat, date-sorted list of games (GRID-like teams[]) from a file or object.

    Accepts raw Leaguepedia Cargo rows (examples/wiki_history*.json) or a history blob.
    """
    if isinstance(path_or_obj, (str, Path)):
        data = json.loads(Path(path_or_obj).read_text())
    else:
        data = path_or_obj
    if isinstance(data, list) and data and "Champion" in data[0]:
        data = load_wiki_rows(data)
    items = data["series"] if isinstance(data, dict) and "series" in data else data
    if isinstance(items, dict):
        items = [items]
    games = []
    for s in items:
        for g in s.get("games", [s] if "teams" in s else []):
            games.append(g)
    games.sort(key=lambda gm: (str(gm.get("date") or ""), _game_no(gm), str(gm.get("id") or "")))
    return games


def _game_no(g) -> int:
    try:
        return int(float(g.get("game_no") or 0))
    except (TypeError, ValueError):
        return 0


def _names(g) -> list[str]:
    return [str(t.get("name") or "") for t in g.get("teams") or []]


def match_key(g) -> str:
    """Leaguepedia GameId = MatchId + '_' + game number; else day + team pair."""
    gid = str(g.get("id") or "")
    no = str(_game_no(g))
    if gid and _game_no(g) and gid.endswith("_" + no):
        return gid[: -(len(no) + 1)]
    return str(g.get("date") or "")[:10] + "|" + "|".join(sorted(_names(g)))


def _side(g, team: str):
    tl = team.strip().lower()
    ours = theirs = None
    for t in g.get("teams") or []:
        if str(t.get("name") or "").strip().lower() == tl:
            ours = t
        else:
            theirs = t
    return ours, theirs


def _picks(t) -> dict:
    out = {}
    for p in (t or {}).get("players") or []:
        r, c = p.get("role"), p.get("character")
        if r in ROLES and c:
            out[r] = c
    return out


def team_series(games: list[dict], team: str) -> list[dict]:
    """Group *team*'s games into series, chronological."""
    by = {}
    for g in games:
        ours, theirs = _side(g, team)
        if ours is None or theirs is None:
            continue
        key = match_key(g)
        s = by.setdefault(key, {"key": key, "opponent": str(theirs.get("name") or ""), "games": []})
        s["games"].append(g)
    out = []
    for s in by.values():
        s["games"].sort(key=lambda gm: (_game_no(gm), str(gm.get("date") or "")))
        wins = sum(1 for g in s["games"] if _side(g, team)[0].get("won"))
        losses = len(s["games"]) - wins
        s["score"] = (wins, losses)
        top = max(wins, losses)
        s["best_of"] = max(1, 2 * top - 1)
        s["date"] = str(s["games"][0].get("date") or "")
        out.append(s)
    out.sort(key=lambda sr: (sr["date"], sr["key"]))
    return out


# ---------------------------------------------------------------- planning

def pre_series_estimate(prior: list[dict], team: str, opponent: str | None, scout: bool = True):
    blob = {"series": [{"games": prior}]}
    est = estimate(blob, team)
    info = {"prior_games": est["n_games"], "opp_games": 0, "weight": 0.0}
    if scout and opponent:
        try:
            est = apply_scouting(est, blob, opponent, us=team)
            info["opp_games"] = est["scouting"]["opponent_games"]
            info["weight"] = est["scouting"]["weight"]
        except ValueError:
            pass  # opponent never seen before: general threats only
    return est, info


def _sides_for(mode, series, team):
    if mode in (None, "none"):
        return None
    if mode == "alternate":
        return "alternate"
    if mode == "actual-g1":  # G1 side is known before the series; alternate afterwards
        s0 = str(_side(series["games"][0], team)[0].get("side") or "blue").lower()
        return "alternate" if s0 == "blue" else "red-first"
    raise ValueError("sides must be none / alternate / actual-g1")


def _greedy_live(pools, used):
    out = {}
    for r in ROLES:
        opts = [(v, c) for c, v in (pools.get(r) or {}).items() if c not in used]
        if opts:
            out[r] = max(opts)[1]
    return out


def score_slot(c, role, g_idx, series, team):
    """Return (available, reason, match_game, match_series) for champion c at game g_idx."""
    games = series["games"]
    g = games[g_idx]
    ours, theirs = _side(g, team)
    banned = set((ours or {}).get("bans") or []) | set((theirs or {}).get("bans") or [])
    opp_now = set(_picks(theirs).values())
    burned_us, burned_them = set(), set()
    for prev in games[:g_idx]:
        o, t = _side(prev, team)
        burned_us |= set(_picks(o).values())
        burned_them |= set(_picks(t).values())
    if c in burned_us:
        reason = "burned_by_us"
    elif c in burned_them:
        reason = "burned_by_opponent"
    elif c in banned:
        reason = "banned"
    elif c in opp_now:
        reason = "opponent_picked"
    else:
        reason = None
    actual = _picks(ours)
    m_game = actual.get(role) == c
    m_series = any(_picks(_side(x, team)[0]).get(role) == c for x in games)
    return reason is None, reason, m_game, m_series


def _blank():
    return {"slots": 0, "available": 0, "match_game": 0, "match_series": 0,
            "comfort": 0.0, "available_comfort": 0.0, "reasons": defaultdict(int)}


def _add(acc, value, ok, reason, mg, ms):
    acc["slots"] += 1
    acc["comfort"] += value
    acc["available_comfort"] += value if ok else 0.0
    acc["available"] += int(ok)
    acc["match_game"] += int(mg)
    acc["match_series"] += int(ms)
    if reason:
        acc["reasons"][reason] += 1


def backtest(games, team="Cloud9", since=None, until=None, min_prior=10,
             p_win=0.5, sides=None, scout=True, live=True) -> dict:
    allseries = team_series(games, team)
    rows = []
    skipped = []
    for s in allseries:
        day = s["date"][:10]
        if since and day < since:
            continue
        if until and day > until:
            continue
        start = s["date"]
        prior = [g for g in games if str(g.get("date") or "") < start]
        n_prior_team = sum(1 for g in prior if _side(g, team)[0] is not None)
        if n_prior_team < min_prior:
            skipped.append({"date": day, "opponent": s["opponent"], "prior_games": n_prior_team})
            continue
        est, info = pre_series_estimate(prior, team, s["opponent"], scout=scout)
        pools, threats, syn = est["pools"], est.get("threats") or {}, est.get("synergies")
        bo = s["best_of"]
        sd = _sides_for(sides, s, team)
        plans = {
            "planner": plan_series(pools, bo, p_win, threats, synergies=syn, sides=sd)["plan"],
            "greedy": greedy_baseline(pools, bo, threats),
        }
        row = {"date": day, "opponent": s["opponent"], "best_of": bo, "score": list(s["score"]),
               "played": len(s["games"]), **info, "pre": {p: _blank() for p in POLICIES},
               "plans": {p: {g: {r: v[0] for r, v in plans[p][g].items()} for g in plans[p]}
                         for p in POLICIES}}
        if live:
            row["live"] = {p: _blank() for p in POLICIES}
        used = set()
        for gi in range(len(s["games"])):
            gno = gi + 1
            for p in POLICIES:
                for r, pick in plans[p].get(gno, {}).items():
                    _add(row["pre"][p], pools[r][pick[0]], *score_slot(pick[0], r, gi, s, team))
            if live:
                w = sum(1 for x in s["games"][:gi] if _side(x, team)[0].get("won"))
                lp = plan_series(pools, bo, p_win, threats, used=used, start_game=gno,
                                 score=(w, gi - w), synergies=syn, sides=sd)["plan"].get(gno, {})
                live_plans = {"planner": {r: v[0] for r, v in lp.items()},
                              "greedy": _greedy_live(pools, used)}
                for p in POLICIES:
                    for r, c in live_plans[p].items():
                        _add(row["live"][p], pools[r][c], *score_slot(c, r, gi, s, team))
            o, t = _side(s["games"][gi], team)
            used |= set(_picks(o).values()) | set(_picks(t).values())
        rows.append(row)
    return {"team": team, "since": since, "until": until, "min_prior": min_prior,
            "sides": sides or "none", "scout": scout, "series": rows, "skipped": skipped,
            "summary": summarize(rows, live=live)}


# ---------------------------------------------------------------- stats

def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(c - h, 3), round(c + h, 3)


def _pct(xs, q):
    xs = sorted(xs)
    i = min(len(xs) - 1, max(0, int(round(q * (len(xs) - 1)))))
    return xs[i]


def bootstrap(rows, mode, key, n_boot=2000, seed=0):
    """Series-level (cluster) bootstrap of planner rate, greedy rate, and their difference."""
    if not rows:
        return None
    rng = random.Random(seed)
    pr, gr, df = [], [], []
    for _ in range(n_boot):
        pick = [rows[rng.randrange(len(rows))] for _ in rows]
        ps = sum(r[mode]["planner"]["slots"] for r in pick) or 1
        gs = sum(r[mode]["greedy"]["slots"] for r in pick) or 1
        a = sum(r[mode]["planner"][key] for r in pick) / ps
        b = sum(r[mode]["greedy"][key] for r in pick) / gs
        pr.append(a)
        gr.append(b)
        df.append(a - b)
    ci = lambda xs: (round(_pct(xs, 0.025), 3), round(_pct(xs, 0.975), 3))
    return {"planner": ci(pr), "greedy": ci(gr), "diff": ci(df)}


def summarize(rows, live=True):
    out = {"n_series": len(rows), "n_games": sum(r["played"] for r in rows)}
    for mode in (("pre", "live") if live else ("pre",)):
        m = {}
        for p in POLICIES:
            acc = _blank()
            for r in rows:
                for k in ("slots", "available", "match_game", "match_series", "comfort", "available_comfort"):
                    acc[k] += r[mode][p][k]
                for k, v in r[mode][p]["reasons"].items():
                    acc["reasons"][k] += v
            n = acc["slots"]
            m[p] = {
                "slots": n,
                "available": acc["available"],
                "availability": round(acc["available"] / n, 3) if n else None,
                "availability_wilson": wilson(acc["available"], n),
                "match_game": acc["match_game"],
                "match_game_rate": round(acc["match_game"] / n, 3) if n else None,
                "match_series": acc["match_series"],
                "match_series_rate": round(acc["match_series"] / n, 3) if n else None,
                "mean_comfort": round(acc["comfort"] / n, 2) if n else None,
                "mean_available_comfort": round(acc["available_comfort"] / n, 2) if n else None,
                "unavailable_reasons": dict(sorted(acc["reasons"].items())),
            }
        wins = sum(1 for r in rows if r[mode]["planner"]["slots"] and r[mode]["greedy"]["slots"]
                   and r[mode]["planner"]["available"] / r[mode]["planner"]["slots"]
                   > r[mode]["greedy"]["available"] / r[mode]["greedy"]["slots"])
        losses = sum(1 for r in rows if r[mode]["planner"]["slots"] and r[mode]["greedy"]["slots"]
                     and r[mode]["planner"]["available"] / r[mode]["planner"]["slots"]
                     < r[mode]["greedy"]["available"] / r[mode]["greedy"]["slots"])
        m["series_planner_better"] = wins
        m["series_greedy_better"] = losses
        m["series_tied"] = len(rows) - wins - losses
        m["bootstrap_availability"] = bootstrap(rows, mode, "available")
        m["bootstrap_match_game"] = bootstrap(rows, mode, "match_game")
        out[mode] = m
    return out


# ---------------------------------------------------------------- report

def _fmt_ci(ci):
    return f"[{ci[0]:.3f}, {ci[1]:.3f}]"


def to_markdown(res, source="") -> str:
    s = res["summary"]
    L = [f"# Walk-forward backtest: {res['team']}", ""]
    if source:
        L.append(f"Source: `{source}` (Leaguepedia Cargo, attribute https://lol.fandom.com/).")
    L.append(
        f"Window: since {res['since'] or 'start'}, until {res['until'] or 'end'}; "
        f"each series needs >= {res['min_prior']} earlier {res['team']} games; sides model: {res['sides']}; "
        f"opponent scouting: {'on' if res['scout'] else 'off'}."
    )
    L.append(f"Series evaluated: **{s['n_series']}** ({s['n_games']} games); skipped for too little history: "
             f"{len(res['skipped'])}.")
    L.append("")
    if s["n_series"] < 10:
        L.append(f"**Too few series ({s['n_series']}) for a conclusion; read the counts, not the rates.**")
        L.append("")
    for mode, title in (("pre", "Pre-series plan (whole series planned before G1)"),
                        ("live", "Live re-plan (re-solved before each game with real burns)")):
        if mode not in s:
            continue
        m = s[mode]
        L += [f"## {title}", "",
              "| policy | slots | available | availability | Wilson 95% (naive) | bootstrap 95% (by series) "
              "| same pick same game | same pick in series | mean comfort planned | mean comfort realised |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for p in POLICIES:
            x = m[p]
            if not x["slots"]:
                continue
            boot = m["bootstrap_availability"][p] if m["bootstrap_availability"] else None
            L.append(f"| {p} | {x['slots']} | {x['available']} | {x['availability']:.3f} | "
                     f"{_fmt_ci(x['availability_wilson'])} | {_fmt_ci(boot) if boot else '-'} | "
                     f"{x['match_game']} ({x['match_game_rate']:.3f}) | {x['match_series']} ({x['match_series_rate']:.3f}) | "
                     f"{x['mean_comfort']:.2f} | {x['mean_available_comfort']:.2f} |")
        if m["bootstrap_availability"]:
            L.append("")
            L.append(f"Availability difference planner - greedy: "
                     f"{m['planner']['availability'] - m['greedy']['availability']:+.3f}, "
                     f"bootstrap 95% {_fmt_ci(m['bootstrap_availability']['diff'])}. "
                     f"Same-game match difference: {m['planner']['match_game_rate'] - m['greedy']['match_game_rate']:+.3f}, "
                     f"bootstrap 95% {_fmt_ci(m['bootstrap_match_game']['diff'])}. "
                     f"Series where planner availability was higher / lower / tied: "
                     f"{m['series_planner_better']} / {m['series_greedy_better']} / {m['series_tied']}.")
        L.append("")
        for p in POLICIES:
            L.append(f"- {p} unavailable because: " + (", ".join(
                f"{k} {v}" for k, v in m[p]["unavailable_reasons"].items()) or "none"))
        L.append("")
    L += ["## Per series (pre-series plan)", "",
          "| date | opponent | Bo | score | prior games | opp games (w) | planner avail | greedy avail "
          "| planner match | greedy match |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in res["series"]:
        pp, gg = r["pre"]["planner"], r["pre"]["greedy"]
        L.append(f"| {r['date']} | {r['opponent']} | {r['best_of']} | {r['score'][0]}-{r['score'][1]} | "
                 f"{r['prior_games']} | {r['opp_games']} ({r['weight']}) | {pp['available']}/{pp['slots']} | "
                 f"{gg['available']}/{gg['slots']} | {pp['match_game']} | {gg['match_game']} |")
    L += ["", "Definitions: a slot is one role in one game actually played. *Available* = not banned by "
          "either side in that game, not picked by the opponent in that game, not played by either team "
          "earlier in the series. *Same pick* = the team really played that champion in that role. "
          "*Mean comfort planned* = average estimated comfort (0-10) of the planned slots; *realised* counts "
          "an unavailable slot as 0, so a plan cannot look good just by naming obscure champions nobody bans. "
          "Bootstrap resamples whole series (2000 draws, seed 0). This measures whether the plan "
          "survived real drafts, not whether it would have won games.", ""]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Walk-forward backtest of the Fearless Ledger plan vs. greedy")
    ap.add_argument("history", help="Leaguepedia Cargo rows JSON (examples/wiki_history*.json) or a history blob")
    ap.add_argument("--team", default="Cloud9")
    ap.add_argument("--since", help="Only evaluate series on/after this date (earlier games still feed the estimate)")
    ap.add_argument("--until", help="Only evaluate series on/before this date")
    ap.add_argument("--min-prior", type=int, default=10, help="Skip series with fewer earlier team games (default 10)")
    ap.add_argument("--sides", default="none", choices=["none", "alternate", "actual-g1"])
    ap.add_argument("--no-scout", action="store_true", help="Do not tailor threats to the actual opponent")
    ap.add_argument("--p-win", type=float, default=0.5)
    ap.add_argument("--out", help="Write a markdown report here")
    ap.add_argument("--json", action="store_true", help="Print the full JSON result instead of the summary")
    a = ap.parse_args(argv)
    games = load_games(a.history)
    res = backtest(games, a.team, since=a.since, until=a.until, min_prior=a.min_prior,
                   p_win=a.p_win, sides=a.sides, scout=not a.no_scout)
    s = res["summary"]
    if a.json:
        print(json.dumps(res, indent=2, default=dict))
    else:
        print(f"{a.team}: {s['n_series']} series, {s['n_games']} games evaluated "
              f"({len(res['skipped'])} skipped, < {a.min_prior} prior games)")
        for mode in ("pre", "live"):
            if mode not in s:
                continue
            m = s[mode]
            for p in POLICIES:
                x = m[p]
                if not x["slots"]:
                    print(f"  [{mode}] {p}: no slots")
                    continue
                print(f"  [{mode}] {p:7s} slots {x['slots']:4d}  available {x['available']:4d} "
                      f"({x['availability']:.3f}, series-bootstrap {_fmt_ci(m['bootstrap_availability'][p])})  "
                      f"same-game match {x['match_game']} ({x['match_game_rate']:.3f})  "
                      f"in-series match {x['match_series']} ({x['match_series_rate']:.3f})  "
                      f"comfort planned {x['mean_comfort']:.2f} realised {x['mean_available_comfort']:.2f}")
            if m["bootstrap_availability"]:
                print(f"  [{mode}] availability diff planner-greedy "
                      f"{m['planner']['availability'] - m['greedy']['availability']:+.3f} "
                      f"(95% {_fmt_ci(m['bootstrap_availability']['diff'])}); series better/worse/tied "
                      f"{m['series_planner_better']}/{m['series_greedy_better']}/{m['series_tied']}")
        if s["n_series"] < 10:
            print(f"  too few series ({s['n_series']}) for a conclusion", file=sys.stderr)
    if a.out:
        Path(a.out).write_text(to_markdown(res, source=a.history))
        print(f"wrote {a.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
