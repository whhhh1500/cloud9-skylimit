"""Series-level champion allocation under Fearless Draft.

Problem: in a Bo3/Bo5 Fearless series every champion a team plays is gone for
the rest of the series. A single-draft recommender picks the best champion
*now*; this planner decides which comfort picks to *spend* in which game.

Model (deliberately small and explainable):
  slot (g, role)        one pick per role per game
  value(role, c)        player comfort x meta strength, given by the coach
  reach(g)              probability that game g is played at all
  avail(c, g)           probability champion c is still open when we draft
                        in game g (opponent priority / ban threat)
  weight(g, role, c) = reach(g) * avail(c, g) * value(role, c)

Each champion may fill at most one slot in the whole series, so maximising the
total weight is an assignment problem, solved exactly with the linear-assignment
solver (scipy.optimize.linear_sum_assignment).
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import linear_sum_assignment

ROLES = ("top", "jungle", "mid", "bot", "support")


def series_reach(best_of: int, p_win: float = 0.5, played: int = 0, score=(0, 0)):
    """P(game g is played) for g = 1..best_of, given current score."""
    need = best_of // 2 + 1
    probs = []
    # dp over (our wins, their wins) starting from current score
    states = {tuple(score): 1.0}
    for g in range(1, best_of + 1):
        if g <= played:
            probs.append(1.0)
            continue
        alive = sum(p for (a, b), p in states.items() if a < need and b < need)
        probs.append(alive)
        nxt = {}
        for (a, b), p in states.items():
            if a >= need or b >= need:
                nxt[(a, b)] = nxt.get((a, b), 0) + p
                continue
            nxt[(a + 1, b)] = nxt.get((a + 1, b), 0) + p * p_win
            nxt[(a, b + 1)] = nxt.get((a, b + 1), 0) + p * (1 - p_win)
        states = nxt
    return probs


def plan_series(pools: dict, best_of: int = 5, p_win: float = 0.5,
                threats: dict | None = None, used: set | None = None,
                start_game: int = 1, score=(0, 0)):
    """Return {game: {role: (champion, value)}} plus expected series value.

    pools:   {role: {champion: value 0..10}}
    threats: {champion: probability the opponent picks/bans it per game}
    used:    champions already burned in earlier games (either team)
    """
    threats = threats or {}
    used = set(used or ())
    games = list(range(start_game, best_of + 1))
    reach = series_reach(best_of, p_win, played=start_game - 1, score=score)
    champs = sorted({c for r in ROLES for c in pools.get(r, {}) if c not in used})
    slots = [(g, r) for g in games for r in ROLES]
    W = np.zeros((len(slots), len(champs)))
    for i, (g, r) in enumerate(slots):
        k = g - start_game  # games of exposure to opponent threat before this one
        for j, c in enumerate(champs):
            v = pools.get(r, {}).get(c)
            if v is None:
                W[i, j] = -1e6  # player cannot play it in this role
                continue
            avail = (1 - threats.get(c, 0.0)) ** (k + 1)
            W[i, j] = reach[g - 1] * avail * v
    rows, cols = linear_sum_assignment(-W)
    plan = {g: {} for g in games}
    total = 0.0
    for i, j in zip(rows, cols):
        if W[i, j] <= -1e5:
            continue
        g, r = slots[i]
        plan[g][r] = (champs[j], round(float(pools[r][champs[j]]), 2))
        total += W[i, j]
    return {"plan": plan, "reach": dict(zip(range(1, best_of + 1), [round(x, 3) for x in reach])),
            "expected_value": round(float(total), 3)}


def replan_after_game(pools, burned, best_of=5, p_win=0.5, threats=None,
                      next_game=2, score=(0, 0)):
    """After each game, burn both teams' picks and re-solve the remaining series."""
    return plan_series(pools, best_of, p_win, threats, used=set(burned),
                       start_game=next_game, score=score)


def greedy_baseline(pools, best_of=5, threats=None):
    """What a single-draft recommender does: best available pick each game."""
    used, plan = set(), {}
    for g in range(1, best_of + 1):
        plan[g] = {}
        for r in ROLES:
            opts = [(v, c) for c, v in pools.get(r, {}).items() if c not in used]
            if not opts:
                continue
            v, c = max(opts)
            used.add(c)
            plan[g][r] = (c, v)
    return plan
