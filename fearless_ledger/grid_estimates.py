"""Estimate planner inputs from historical games (GRID Series State-shaped).

Given end-of-series records in the shape used by GRID's Series State API
(teams with a side, a won flag, players with a role and character, plus
optional bans), this module builds:

  pools[role][champ]   comfort 0..10 from volume and win rate
  threats[champ]       opponent pick+ban rate per game
  synergies            mid-jungle / bot-support bonuses from co-occurrence

The formulas are small and explainable on purpose:

  volume  = 6 * (1 - exp(-n / 3))     # 0..6, ~4.2 after 4 games
  form    = 4 * wins / n              # 0..4
  comfort = volume + form             # 0..10

  threat  = (opponent picks + opponent bans) / n_games, capped at 0.85

  pair bonus (n >= 2 co-occurrences):
      1 + 4 * (n / games), capped at 3

Replace the bundled fixture with a live GRID pull via grid_client when
GRID_API_KEY is set. See docs at
https://grid.helpjuice.com/en_US/cloud9-x-jetbrains-hackathon/hackathon-data-quickstart
"""
from __future__ import annotations

import math
from collections import defaultdict

from .planner import PAIR_GROUPS, ROLES

ROLE_ALIASES = {
    "top": "top", "top laner": "top", "toplane": "top", "solo": "top",
    "jungle": "jungle", "jungler": "jungle", "jng": "jungle", "jg": "jungle",
    "mid": "mid", "middle": "mid", "mid laner": "mid",
    "bot": "bot", "bottom": "bot", "adc": "bot", "carry": "bot",
    "support": "support", "sup": "support", "utility": "support",
}


def _norm_role(r):
    if not r:
        return None
    return ROLE_ALIASES.get(str(r).strip().lower())


def _norm_champ(c):
    return " ".join(str(c).split()) if c else None


def iter_games(blob, team: str):
    """Yield normalized games for *team* from a series-state-like blob.

    Accepts {"series":[{"games":[...]}]} or a bare list of series or games.
    Each game has teams[{name, side, won, players[{role, character}], bans}].
    """
    if isinstance(blob, list):
        items = blob
    elif "series" in blob:
        items = blob["series"]
    elif "games" in blob:
        items = [blob]
    else:
        items = [blob]
    team_l = team.strip().lower()
    for series in items:
        games = series.get("games", [series] if "teams" in series else [])
        for game in games:
            teams = list(game.get("teams") or [])
            ours = none = None
            for t in teams:
                name = str(t.get("name") or t.get("baseInfo", {}).get("name") or "")
                if name.strip().lower() == team_l:
                    ours = t
                else:
                    none = t
            if ours is None:
                continue
            def pack(side_obj):
                if not side_obj:
                    return {"side": None, "won": False, "picks": {}, "bans": []}
                picks = {}
                for p in side_obj.get("players") or []:
                    role = _norm_role(p.get("role"))
                    if role is None:
                        roles = p.get("roles")
                        if isinstance(roles, list) and roles:
                            role = _norm_role(roles[0])
                        elif roles:
                            role = _norm_role(roles)
                    champ = _norm_champ(p.get("character") or p.get("champion") or p.get("hero"))
                    if role and champ:
                        picks[role] = champ
                bans = [_norm_champ(b) for b in (side_obj.get("bans") or [])]
                won = side_obj.get("won")
                if won is None:
                    won = bool(side_obj.get("winner") or side_obj.get("score"))
                return {
                    "side": (str(side_obj.get("side") or "")).strip().lower() or None,
                    "won": bool(won),
                    "picks": picks,
                    "bans": [b for b in bans if b],
                    "name": str(side_obj.get("name") or ""),
                }
            yield pack(ours), pack(none)


def estimate(blob, team: str) -> dict:
    """Return {pools, threats, synergies, n_games, notes} for *team*."""
    games = list(iter_games(blob, team))
    if not games:
        raise ValueError(f"no games found for team {team!r}")

    stats = {r: defaultdict(lambda: {"n": 0, "w": 0}) for r in ROLES}
    pairs = {k: defaultdict(int) for k in PAIR_GROUPS}
    opp_deny = defaultdict(int)
    n = 0
    for ours, opp in games:
        if not ours["picks"]:
            continue
        n += 1
        won = ours["won"]
        for role, champ in ours["picks"].items():
            if role not in stats:
                continue
            stats[role][champ]["n"] += 1
            stats[role][champ]["w"] += int(won)
        for r1, r2 in PAIR_GROUPS:
            if r1 in ours["picks"] and r2 in ours["picks"]:
                pairs[(r1, r2)][ours["picks"][r1] + "+" + ours["picks"][r2]] += 1
        for champ in list(opp["picks"].values()) + list(opp["bans"]):
            opp_deny[champ] += 1

    if n == 0:
        raise ValueError(f"games for {team!r} had no picks")

    pools = {}
    notes = []
    for role in ROLES:
        pool = {}
        for champ, s in stats[role].items():
            volume = 6.0 * (1.0 - math.exp(-s["n"] / 3.0))
            form = 4.0 * s["w"] / s["n"]
            pool[champ] = round(volume + form, 2)
        if pool:
            pools[role] = dict(sorted(pool.items(), key=lambda kv: -kv[1]))
        else:
            notes.append(f"no {role} history")

    threats = {}
    for champ, k in opp_deny.items():
        t = min(0.85, k / n)
        if t >= 0.1:
            threats[champ] = round(t, 3)
    threats = dict(sorted(threats.items(), key=lambda kv: -kv[1]))

    synergies = {}
    for r1, r2 in PAIR_GROUPS:
        table = {}
        for pair, k in pairs[(r1, r2)].items():
            if k < 2:
                continue
            table[pair] = round(min(3.0, 1.0 + 4.0 * (k / n)), 2)
        if table:
            synergies[r1 + "+" + r2] = dict(sorted(table.items(), key=lambda kv: -kv[1]))

    notes.append(f"{n} games for {team}")
    return {
        "team": team,
        "n_games": n,
        "pools": pools,
        "threats": threats,
        "synergies": synergies,
        "notes": notes,
        "_note": (
            f"Estimated from {n} historical games for {team}. "
            "comfort = 6*(1-exp(-n/3)) + 4*winrate; "
            "threat = (opp picks+bans)/games; "
            "synergy bonus = 1+4*(co-occ/games) if co-occ>=2, cap 3."
        ),
    }
