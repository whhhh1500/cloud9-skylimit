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
  synergy((r1, r2), (c1, c2), g)
                        bonus if those two champions are played together in
                        game g, weighted by reach(g) * avail(c1,g) * avail(c2,g)

Role pools are disjoint, so the series decomposes into a top assignment plus
two pair assignments (mid-jungle, bot-support). Pairs are solved exactly by
enumerating injections (tiny: 6P5^2 ~ 5e5) so synergy is in the objective, not
a post-pass. Each champion may fill at most one slot in the whole series.
"""
from __future__ import annotations

from itertools import permutations

import numpy as np
from scipy.optimize import linear_sum_assignment

ROLES = ("top", "jungle", "mid", "bot", "support")
PAIR_GROUPS = (("mid", "jungle"), ("bot", "support"))
SOLO_ROLES = ("top",)
ENUM_CAP = 2_000_000


def series_reach(best_of: int, p_win: float = 0.5, played: int = 0, score=(0, 0)):
    """P(game g is played) for g = 1..best_of, given current score."""
    need = best_of // 2 + 1
    probs = []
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


def parse_synergies(raw) -> dict:
    """Accept { 'mid+jungle': { 'Azir+Xin Zhao': 2.5, ... }, ... }."""
    out = {}
    if not raw:
        return out
    for key, pairs in raw.items():
        if isinstance(key, tuple):
            r1, r2 = key
        else:
            parts = str(key).replace("\u2013", "+").replace("-", "+").split("+")
            r1, r2 = parts[0].strip(), parts[1].strip()
        table = {}
        for ck, bonus in (pairs or {}).items():
            if isinstance(ck, tuple):
                a, b = ck
            else:
                a, b = str(ck).split("+", 1)
                a, b = a.strip(), b.strip()
            table[(a, b)] = float(bonus)
        out[(r1, r2)] = table
    return out


def _npr(n, k):
    if k < 0 or k > n:
        return 0
    p = 1
    for i in range(k):
        p *= n - i
    return p


def _avail(threats, c, k):
    return (1 - threats.get(c, 0.0)) ** (k + 1)


def _solo_assign(role, pools, games, reach, start_game, threats, used):
    champs = sorted(c for c in pools.get(role, {}) if c not in used)
    if not games or not champs:
        return {}, 0.0
    W = np.zeros((len(games), len(champs)))
    for i, g in enumerate(games):
        k = g - start_game
        for j, c in enumerate(champs):
            W[i, j] = reach[g - 1] * _avail(threats, c, k) * pools[role][c]
    rows, cols = linear_sum_assignment(-W)
    plan, total = {}, 0.0
    for i, j in zip(rows, cols):
        if i >= len(games) or W[i, j] <= -1e5:
            continue
        g = games[i]
        plan[g] = {role: (champs[j], round(float(pools[role][champs[j]]), 2))}
        total += W[i, j]
    return plan, float(total)


def _pair_assign(r1, r2, pools, games, reach, start_game, threats, used, bonus_map):
    c1s = [c for c in pools.get(r1, {}) if c not in used]
    c2s = [c for c in pools.get(r2, {}) if c not in used]
    G = len(games)
    if G == 0:
        return {}, 0.0

    def w(g, c, role):
        k = g - start_game
        return reach[g - 1] * _avail(threats, c, k) * pools[role][c]

    def b(g, a, bb):
        if not bonus_map:
            return 0.0
        k = g - start_game
        return reach[g - 1] * _avail(threats, a, k) * _avail(threats, bb, k) * bonus_map.get((a, bb), 0.0)

    if not bonus_map:
        a1, t1 = _solo_assign(r1, pools, games, reach, start_game, threats, used)
        a2, t2 = _solo_assign(r2, pools, games, reach, start_game, threats, used)
        plan = {g: {**a1.get(g, {}), **a2.get(g, {})} for g in games}
        return plan, float(t1 + t2)

    k1, k2 = min(G, len(c1s)), min(G, len(c2s))
    if _npr(len(c1s), k1) * max(1, _npr(len(c2s), k2)) <= ENUM_CAP:
        best, best_asg = -1e18, None
        p1s = list(permutations(c1s, k1)) if k1 else [()]
        p2s = list(permutations(c2s, k2)) if k2 else [()]
        for p1 in p1s:
            for p2 in p2s:
                tot = 0.0
                for i, g in enumerate(games):
                    if i < len(p1):
                        tot += w(g, p1[i], r1)
                    if i < len(p2):
                        tot += w(g, p2[i], r2)
                    if i < len(p1) and i < len(p2):
                        tot += b(g, p1[i], p2[i])
                if tot > best:
                    best, best_asg = tot, (p1, p2)
        p1, p2 = best_asg or ((), ())
        plan = {g: {} for g in games}
        for i, g in enumerate(games):
            if i < len(p1):
                plan[g][r1] = (p1[i], round(float(pools[r1][p1[i]]), 2))
            if i < len(p2):
                plan[g][r2] = (p2[i], round(float(pools[r2][p2[i]]), 2))
        return plan, float(best if best > -1e17 else 0.0)

    a1, _t1 = _solo_assign(r1, pools, games, reach, start_game, threats, used)
    a2, _t2 = _solo_assign(r2, pools, games, reach, start_game, threats, used)
    plan = {g: {**a1.get(g, {}), **a2.get(g, {})} for g in games}

    def score():
        tot = 0.0
        for g in games:
            p = plan[g]
            if r1 in p:
                tot += w(g, p[r1][0], r1)
            if r2 in p:
                tot += w(g, p[r2][0], r2)
            if r1 in p and r2 in p:
                tot += b(g, p[r1][0], p[r2][0])
        return tot

    cur = score()
    improved = True
    while improved:
        improved = False
        for i in range(G):
            for j in range(i + 1, G):
                g, h = games[i], games[j]
                if r1 not in plan[g] or r1 not in plan[h]:
                    continue
                plan[g][r1], plan[h][r1] = plan[h][r1], plan[g][r1]
                nxt = score()
                if nxt > cur + 1e-9:
                    cur, improved = nxt, True
                else:
                    plan[g][r1], plan[h][r1] = plan[h][r1], plan[g][r1]
    return plan, float(cur)


def plan_series(pools: dict, best_of: int = 5, p_win: float = 0.5,
                threats: dict | None = None, used: set | None = None,
                start_game: int = 1, score=(0, 0), synergies=None):
    """Return {game: {role: (champion, value)}} plus expected series value.

    pools:      {role: {champion: value 0..10}}
    threats:    {champion: probability the opponent picks/bans it per game}
    used:       champions already burned in earlier games (either team)
    synergies:  { 'mid+jungle': { 'Azir+Xin Zhao': 2.5 }, 'bot+support': {...} }
    """
    threats = threats or {}
    used = set(used or ())
    syn = parse_synergies(synergies)
    games = list(range(start_game, best_of + 1))
    reach = series_reach(best_of, p_win, played=start_game - 1, score=score)
    plan = {g: {} for g in games}
    total = 0.0
    for role in SOLO_ROLES:
        part, val = _solo_assign(role, pools, games, reach, start_game, threats, used)
        for g, picks in part.items():
            plan[g].update(picks)
        total += val
    for r1, r2 in PAIR_GROUPS:
        part, val = _pair_assign(
            r1, r2, pools, games, reach, start_game, threats, used, syn.get((r1, r2), {})
        )
        for g, picks in part.items():
            plan[g].update(picks)
        total += val
    syn_hits = []
    for g, p in plan.items():
        for r1, r2 in PAIR_GROUPS:
            if r1 in p and r2 in p:
                bonus = syn.get((r1, r2), {}).get((p[r1][0], p[r2][0]), 0)
                if bonus:
                    syn_hits.append({
                        "game": g,
                        "roles": r1 + "+" + r2,
                        "pair": p[r1][0] + "+" + p[r2][0],
                        "bonus": bonus,
                    })
    return {
        "plan": plan,
        "reach": dict(zip(range(1, best_of + 1), [round(x, 3) for x in reach])),
        "expected_value": round(float(total), 3),
        "synergies": syn_hits,
    }


def replan_after_game(pools, burned, best_of=5, p_win=0.5, threats=None,
                      next_game=2, score=(0, 0), synergies=None):
    """After each game, burn both teams' picks and re-solve the remaining series."""
    return plan_series(pools, best_of, p_win, threats, used=set(burned),
                       start_game=next_game, score=score, synergies=synergies)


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


def evaluate_plan(plan, pools, best_of=5, p_win=0.5, threats=None,
                  start_game=1, score=(0, 0), synergies=None):
    """Score any fixed plan (including greedy) under the same model, with synergy."""
    threats = threats or {}
    syn = parse_synergies(synergies)
    reach = series_reach(best_of, p_win, played=start_game - 1, score=score)
    total = 0.0
    for gs, roles in plan.items():
        g = int(gs)
        k = g - start_game
        for r, pick in roles.items():
            if isinstance(pick, (list, tuple)):
                c = pick[0]
            else:
                c = pick["champion"]
            total += reach[g - 1] * _avail(threats, c, k) * pools[r][c]
        for r1, r2 in PAIR_GROUPS:
            if r1 in roles and r2 in roles:
                c1 = roles[r1][0] if isinstance(roles[r1], (list, tuple)) else roles[r1]["champion"]
                c2 = roles[r2][0] if isinstance(roles[r2], (list, tuple)) else roles[r2]["champion"]
                bonus = syn.get((r1, r2), {}).get((c1, c2), 0.0)
                if bonus:
                    total += reach[g - 1] * _avail(threats, c1, k) * _avail(threats, c2, k) * bonus
    return round(float(total), 3)
