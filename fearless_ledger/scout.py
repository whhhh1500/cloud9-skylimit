"""Opponent-specific threats: scout the team you actually play next.

The base estimator's threat list is "what opponents in general took away from
us". A Bo5 is against one team, so we scout that team's own games:

  scout[c] = (games the opponent picked c + games the opponent banned c) / n_opp

and shrink it toward the general list by sample size, so a 6-game scouting
sample does not override 40 games of evidence:

  w        = n_opp / (n_opp + K)          K = 8
  threat'  = w * scout[c] + (1 - w) * general[c], capped at 0.85

Head-to-head games (opponent vs. us) are counted and reported, not double-weighted.
"""
from __future__ import annotations

from collections import defaultdict

from .grid_estimates import iter_games

SHRINK_K = 8.0
CAP = 0.85
FLOOR = 0.1


def scout_rates(blob, opponent: str) -> tuple[dict, int]:
    """Return ({champ: pick-or-ban rate}, n_games) from *opponent*'s own games."""
    counts = defaultdict(int)
    n = 0
    for theirs, _other in iter_games(blob, opponent):
        if not theirs["picks"]:
            continue
        n += 1
        seen = set(theirs["picks"].values()) | set(theirs["bans"])
        for c in seen:
            counts[c] += 1
    if n == 0:
        raise ValueError(f"no games found for opponent {opponent!r}")
    return {c: k / n for c, k in counts.items()}, n


def head_to_head(blob, opponent: str, us: str) -> int:
    us_l = us.strip().lower()
    return sum(1 for _t, other in iter_games(blob, opponent)
               if str(other.get("name") or "").strip().lower() == us_l)


def blend_threats(general: dict, scout: dict, n_opp: int, k: float = SHRINK_K) -> tuple[dict, float]:
    w = n_opp / (n_opp + k)
    out = {}
    for c in set(general) | set(scout):
        t = w * scout.get(c, 0.0) + (1 - w) * float(general.get(c, 0.0) or 0.0)
        t = min(CAP, t)
        if t >= FLOOR:
            out[c] = round(t, 3)
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0]))), round(w, 3)


def apply_scouting(team_json: dict, opp_blob, opponent: str, us: str | None = None,
                   k: float = SHRINK_K) -> dict:
    """Return a copy of *team_json* with threats tailored to *opponent*."""
    rates, n_opp = scout_rates(opp_blob, opponent)
    general = dict(team_json.get("threats") or {})
    blended, w = blend_threats(general, rates, n_opp, k)
    out = dict(team_json)
    out["general_threats"] = general
    out["threats"] = blended
    pool_champs = {c for pool in (team_json.get("pools") or {}).values() for c in pool}
    moves = []
    for c in pool_champs:
        before = float(general.get(c, 0.0) or 0.0)
        after = float(blended.get(c, 0.0))
        if abs(after - before) >= 0.05:
            moves.append({"champion": c, "general": round(before, 3), "vs_opponent": after,
                          "opponent_rate": round(rates.get(c, 0.0), 3)})
    moves.sort(key=lambda m: (-abs(m["vs_opponent"] - m["general"]), m["champion"]))
    out["scouting"] = {
        "opponent": opponent,
        "opponent_games": n_opp,
        "head_to_head": head_to_head(opp_blob, opponent, us) if us else None,
        "weight": w,
        "shrink_k": k,
        "pool_moves": moves,
    }
    out["_note"] = (out.get("_note") or "") + (
        f" Threats tailored to {opponent}: {n_opp} of their games, weight {w}"
        f" (w = n/(n+{k:g})) on their own pick+ban rate, rest on the general list."
    )
    return out


def scouting_payoff(team_json: dict, best_of=5, p_win=0.5, sides="alternate") -> dict:
    """Value of the opponent-tailored plan vs. the generic plan, both scored vs. this opponent."""
    from .planner import plan_series, evaluate_plan
    pools = team_json["pools"]
    syn = team_json.get("synergies")
    prefs = team_json.get("side_prefs")
    gen = team_json.get("general_threats") or {}
    opp = team_json.get("threats") or {}
    generic = plan_series(pools, best_of, p_win, gen, synergies=syn, sides=sides, side_prefs=prefs)
    tailored = plan_series(pools, best_of, p_win, opp, synergies=syn, sides=sides, side_prefs=prefs)
    gv = evaluate_plan(generic["plan"], pools, best_of, p_win, opp,
                       synergies=syn, sides=sides, side_prefs=prefs)
    changed = []
    for g in tailored["plan"]:
        for r, (c, _v) in tailored["plan"][g].items():
            old = generic["plan"].get(g, {}).get(r)
            if not old or old[0] != c:
                changed.append({"game": g, "role": r, "generic": old[0] if old else None, "tailored": c})
    return {
        "tailored_value": tailored["expected_value"],
        "generic_value_vs_opponent": gv,
        "gain": round(tailored["expected_value"] - gv, 3),
        "changed_slots": changed,
    }
