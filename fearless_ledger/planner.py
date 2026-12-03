"""Series-level champion allocation under Fearless Draft.

Problem: in a Bo3/Bo5 Fearless series every champion a team plays is gone for
the rest of the series. A single-draft recommender picks the best champion
*now*; this planner decides which comfort picks to *spend* in which game.

Model (deliberately small and explainable):
  slot (g, role)        one pick per role per game
  value(role, c)        player comfort x meta strength, given by the coach
  reach(g)              probability that game g is played at all
  avail(c, g, side)     probability champion c is still open when we draft
                        in game g (opponent priority / ban threat)
  side(g)               blue (first pick) or red (counter-pick), optional
  side_bonus(c, side)   first-pick bonus on blue, counter-pick bonus on red
  weight(g, role, c) = reach(g) * avail(c, g, side) * (value + side_bonus)
  synergy((r1, r2), (c1, c2), g)
                        bonus if those two champions are played together in
                        game g, weighted by reach(g) * avail(c1) * avail(c2)

When sides are omitted, avail is the original (1 - threat)^(games ahead)
model and side bonuses are zero — results match earlier versions exactly.

On blue, only the ban share of a threat applies (we can first-pick a
contested champion after bans). On red, the full threat applies (ban plus
the opponent's first pick). BAN_SHARE = 0.5 by default.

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
BAN_SHARE = 0.5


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


def resolve_sides(sides, best_of: int):
    """Return a list of 'blue'/'red' of length best_of, or None to ignore sides.

    Accepts None/False (disabled), True/'alternate'/'blue-first' (G1 blue,
    then alternating), 'red-first', or an explicit list.
    """
    if sides is None or sides is False or sides == "":
        return None
    if sides is True or (isinstance(sides, str) and sides.lower() in
                         {"alternate", "alt", "blue-first", "blue_first"}):
        return ["blue" if i % 2 == 0 else "red" for i in range(best_of)]
    if isinstance(sides, str) and sides.lower() in {"red-first", "red_first"}:
        return ["red" if i % 2 == 0 else "blue" for i in range(best_of)]
    out = [str(s).strip().lower() for s in sides]
    if len(out) < best_of:
        raise ValueError(f"sides has {len(out)} entries, need {best_of}")
    for s in out[:best_of]:
        if s not in ("blue", "red"):
            raise ValueError(f"invalid side {s!r}")
    return out[:best_of]


def _side_of(sides, g):
    if not sides:
        return None
    i = g - 1
    return sides[i] if 0 <= i < len(sides) else None


def _side_bonus(side_prefs, c, side):
    if not side_prefs or not side:
        return 0.0
    key = "first_pick" if side == "blue" else "counter"
    table = side_prefs.get(key) or {}
    return float(table.get(c, 0.0) or 0.0)


def _npr(n, k):
    if k < 0 or k > n:
        return 0
    p = 1
    for i in range(k):
        p *= n - i
    return p


def _avail(threats, c, k, side=None, ban_share=BAN_SHARE):
    t = float(threats.get(c, 0.0) or 0.0)
    t = min(max(t, 0.0), 0.95)
    p = t * ban_share if side == "blue" else t
    return (1 - p) ** (k + 1)


def _slot_weight(reach, threats, pools, g, start_game, role, c,
                 sides=None, side_prefs=None, ban_share=BAN_SHARE):
    k = g - start_game
    side = _side_of(sides, g)
    val = pools[role][c] + _side_bonus(side_prefs, c, side)
    return reach[g - 1] * _avail(threats, c, k, side, ban_share) * val


def _solo_assign(role, pools, games, reach, start_game, threats, used,
                 sides=None, side_prefs=None, ban_share=BAN_SHARE):
    champs = sorted(c for c in pools.get(role, {}) if c not in used)
    if not games or not champs:
        return {}, 0.0
    W = np.zeros((len(games), len(champs)))
    for i, g in enumerate(games):
        for j, c in enumerate(champs):
            W[i, j] = _slot_weight(reach, threats, pools, g, start_game, role, c,
                                   sides, side_prefs, ban_share)
    rows, cols = linear_sum_assignment(-W)
    plan, total = {}, 0.0
    for i, j in zip(rows, cols):
        if i >= len(games) or W[i, j] <= -1e5:
            continue
        g = games[i]
        plan[g] = {role: (champs[j], round(float(pools[role][champs[j]]), 2))}
        total += W[i, j]
    return plan, float(total)


def _pair_assign(r1, r2, pools, games, reach, start_game, threats, used, bonus_map,
                 sides=None, side_prefs=None, ban_share=BAN_SHARE):
    c1s = [c for c in pools.get(r1, {}) if c not in used]
    c2s = [c for c in pools.get(r2, {}) if c not in used]
    G = len(games)
    if G == 0:
        return {}, 0.0

    def w(g, c, role):
        return _slot_weight(reach, threats, pools, g, start_game, role, c,
                            sides, side_prefs, ban_share)

    def b(g, a, bb):
        if not bonus_map:
            return 0.0
        k = g - start_game
        side = _side_of(sides, g)
        return (reach[g - 1]
                * _avail(threats, a, k, side, ban_share)
                * _avail(threats, bb, k, side, ban_share)
                * bonus_map.get((a, bb), 0.0))

    kw = dict(sides=sides, side_prefs=side_prefs, ban_share=ban_share)
    if not bonus_map:
        a1, t1 = _solo_assign(r1, pools, games, reach, start_game, threats, used, **kw)
        a2, t2 = _solo_assign(r2, pools, games, reach, start_game, threats, used, **kw)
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

    a1, _t1 = _solo_assign(r1, pools, games, reach, start_game, threats, used, **kw)
    a2, _t2 = _solo_assign(r2, pools, games, reach, start_game, threats, used, **kw)
    plan = {g: {**a1.get(g, {}), **a2.get(g, {})} for g in games}

    def score():
        pair_total = 0.0
        for g in games:
            p = plan[g]
            if r1 in p:
                pair_total += w(g, p[r1][0], r1)
            if r2 in p:
                pair_total += w(g, p[r2][0], r2)
            if r1 in p and r2 in p:
                pair_total += b(g, p[r1][0], p[r2][0])
        return pair_total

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
                start_game: int = 1, score=(0, 0), synergies=None,
                sides=None, side_prefs=None, ban_share=BAN_SHARE):
    """Return {game: {role: (champion, value)}} plus expected series value.

    pools:      {role: {champion: value 0..10}}
    threats:    {champion: probability the opponent picks/bans it per game}
    used:       champions already burned in earlier games (either team)
    synergies:  { 'mid+jungle': { 'Azir+Xin Zhao': 2.5 }, 'bot+support': {...} }
    sides:      'alternate' (G1 blue) / 'red-first' / ['blue','red',...] / None
    side_prefs: { 'first_pick': {champ: bonus}, 'counter': {champ: bonus} }
    """
    threats = threats or {}
    used = set(used or ())
    syn = parse_synergies(synergies)
    sides = resolve_sides(sides, best_of)
    games = list(range(start_game, best_of + 1))
    reach = series_reach(best_of, p_win, played=start_game - 1, score=score)
    plan = {g: {} for g in games}
    total = 0.0
    kw = dict(sides=sides, side_prefs=side_prefs, ban_share=ban_share)
    for role in SOLO_ROLES:
        part, val = _solo_assign(role, pools, games, reach, start_game, threats, used, **kw)
        for g, picks in part.items():
            plan[g].update(picks)
        total += val
    for r1, r2 in PAIR_GROUPS:
        part, val = _pair_assign(
            r1, r2, pools, games, reach, start_game, threats, used, syn.get((r1, r2), {}), **kw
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
    side_map = None
    if sides:
        side_map = {g: sides[g - 1] for g in range(1, best_of + 1)}
    return {
        "plan": plan,
        "reach": dict(zip(range(1, best_of + 1), [round(x, 3) for x in reach])),
        "expected_value": round(float(total), 3),
        "synergies": syn_hits,
        "sides": side_map,
    }


def replan_after_game(pools, burned, best_of=5, p_win=0.5, threats=None,
                      next_game=2, score=(0, 0), synergies=None,
                      sides=None, side_prefs=None, ban_share=BAN_SHARE):
    """After each game, burn both teams' picks and re-solve the remaining series."""
    return plan_series(pools, best_of, p_win, threats, used=set(burned),
                       start_game=next_game, score=score, synergies=synergies,
                       sides=sides, side_prefs=side_prefs, ban_share=ban_share)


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
                  start_game=1, score=(0, 0), synergies=None,
                  sides=None, side_prefs=None, ban_share=BAN_SHARE):
    """Score any fixed plan (including greedy) under the same model, with synergy."""
    threats = threats or {}
    syn = parse_synergies(synergies)
    sides = resolve_sides(sides, best_of)
    reach = series_reach(best_of, p_win, played=start_game - 1, score=score)
    total = 0.0
    for gs, roles in plan.items():
        g = int(gs)
        k = g - start_game
        side = _side_of(sides, g)
        for r, pick in roles.items():
            if isinstance(pick, (list, tuple)):
                c = pick[0]
            else:
                c = pick["champion"]
            val = pools[r][c] + _side_bonus(side_prefs, c, side)
            total += reach[g - 1] * _avail(threats, c, k, side, ban_share) * val
        for r1, r2 in PAIR_GROUPS:
            if r1 in roles and r2 in roles:
                c1 = roles[r1][0] if isinstance(roles[r1], (list, tuple)) else roles[r1]["champion"]
                c2 = roles[r2][0] if isinstance(roles[r2], (list, tuple)) else roles[r2]["champion"]
                bonus = syn.get((r1, r2), {}).get((c1, c2), 0.0)
                if bonus:
                    total += (reach[g - 1]
                              * _avail(threats, c1, k, side, ban_share)
                              * _avail(threats, c2, k, side, ban_share)
                              * bonus)
    return round(float(total), 3)


SPARE_BAN_WEIGHT = 0.4


def _pick_tuple(pick):
    if isinstance(pick, dict):
        return pick["champion"], float(pick["value"])
    return pick[0], float(pick[1])


def _p_opponent_pick(threat, side, ban_share=BAN_SHARE):
    """P(opponent picks c this game | we do not pick it).

    A Fearless *ban* does not burn the champion for later games; a *pick* does.
    On our red, the opponent has first pick, so the full threat applies. On our
    blue (or when sides are ignored) only the pick share of the threat applies.
    """
    t = min(max(float(threat or 0.0), 0.0), 0.95)
    if side == "red":
        return t
    return t * (1.0 - ban_share)


def suggest_bans(pools, result=None, threats=None, used=None, start_game=1,
                 best_of=5, p_win=0.5, score=(0, 0), synergies=None,
                 sides=None, side_prefs=None, n_bans=5, ban_share=BAN_SHARE):
    """Recommend up to n_bans for the next game of a Fearless series.

    Never ban a champion planned for the current game. Priority:
      1. protect — planned for a later game (stop the opponent burning it now)
      2. spare — high-value leftover comfort, discounted by SPARE_BAN_WEIGHT

    Score = P(opponent pick this game) × remaining value (× reach for protect).
    """
    threats = threats or {}
    used = set(used or ())
    if result is None:
        result = plan_series(
            pools, best_of, p_win, threats, used, start_game, score,
            synergies, sides=sides, side_prefs=side_prefs, ban_share=ban_share,
        )
    plan = result.get("plan") or {}
    reach = result.get("reach") or {}
    side_map = result.get("sides")
    if not side_map:
        resolved = resolve_sides(sides, best_of)
        side_map = {g: resolved[g - 1] for g in range(1, best_of + 1)} if resolved else {}
    next_side = side_map.get(start_game)

    now, later = set(), []
    for gs, row in plan.items():
        g = int(gs)
        for role, pick in (row or {}).items():
            c, v = _pick_tuple(pick)
            if g == start_game:
                now.add(c)
            elif g > start_game:
                later.append((c, role, g, float(v)))

    def pct(p):
        return str(int(round(float(p) * 100))) + "%"

    def p_pick(champ):
        return _p_opponent_pick(threats.get(champ, 0.0), next_side, ban_share)

    cands = []
    later_set = {c for c, _, _, _ in later}
    for c, role, g, v in later:
        if c in used or c in now:
            continue
        pp = p_pick(c)
        if pp <= 0:
            continue
        side_h = side_map.get(g)
        val = v + _side_bonus(side_prefs, c, side_h)
        rch = float(reach.get(g, 1.0) or 0.0)
        sc = pp * rch * val
        t = float(threats.get(c, 0.0) or 0.0)
        cands.append({
            "champion": c,
            "role": role,
            "kind": "protect",
            "game": g,
            "value": v,
            "threat": round(t, 3),
            "p_pick": round(pp, 3),
            "score": round(sc, 3),
            "reason": (
                "hold for G" + str(g) + " " + role
                + "; threat " + pct(t)
                + "; opponent pick risk this game " + pct(pp)
            ),
        })
    for role, champs in (pools or {}).items():
        for c, v in champs.items():
            if c in used or c in now or c in later_set:
                continue
            pp = p_pick(c)
            if pp <= 0:
                continue
            t = float(threats.get(c, 0.0) or 0.0)
            sc = pp * float(v) * SPARE_BAN_WEIGHT
            cands.append({
                "champion": c,
                "role": role,
                "kind": "spare",
                "game": None,
                "value": float(v),
                "threat": round(t, 3),
                "p_pick": round(pp, 3),
                "score": round(sc, 3),
                "reason": (
                    "spare " + role + " comfort " + format(float(v), "g")
                    + "; threat " + pct(t)
                    + "; opponent pick risk this game " + pct(pp)
                ),
            })
    cands.sort(key=lambda x: (-x["score"], -x["threat"], x["champion"]))
    out, seen = [], set()
    for row in cands:
        if row["champion"] in seen or row["score"] <= 0:
            continue
        seen.add(row["champion"])
        out.append(row)
        if len(out) >= n_bans:
            break
    return out
