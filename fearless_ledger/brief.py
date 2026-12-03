"""One-page pre-series staff brief for Fearless Ledger.

Turns a solved plan into a coaching handout: game-by-game picks with reasons,
champions deliberately held, where the plan disagrees with "best pick now",
and leftover comfort if a planned pick is denied (then re-plan, don't improvise).
"""
from __future__ import annotations

from .planner import (
    BAN_SHARE,
    PAIR_GROUPS,
    ROLES,
    _side_bonus,
    _side_of,
    evaluate_plan,
    greedy_baseline,
    plan_series,
    resolve_sides,
    suggest_bans,
)


def _champ(pick):
    if isinstance(pick, (list, tuple)):
        return pick[0], pick[1]
    return pick["champion"], pick["value"]


def _fmt(x):
    return f"{round(float(x) * 10) / 10:.1f}"


def _pct(p):
    return f"{int(round(float(p) * 100))}%"


def _sides_label(sides_arg, sides_list):
    if not sides_list:
        return "ignored"
    if isinstance(sides_arg, str):
        s = sides_arg.lower()
        if s in {"alternate", "alt", "blue-first", "blue_first", "true"}:
            return "alternate (G1 blue)"
        if s in {"red-first", "red_first"}:
            return "alternate (G1 red)"
    return ", ".join(f"G{i + 1} {s}" for i, s in enumerate(sides_list))


def _pair_group(role):
    for r1, r2 in PAIR_GROUPS:
        if role == r1 or role == r2:
            return r1 + "+" + r2
    return None


def _pick_reasons(c, value, side, threats, side_prefs, hit):
    reasons = [f"comfort {value:g}"]
    if hit:
        reasons.append("combo " + hit["pair"] + " +" + format(hit["bonus"], "g"))
    bonus = _side_bonus(side_prefs, c, side)
    if bonus:
        kind = "blue first-pick" if side == "blue" else "red counter"
        reasons.append(kind + " +" + format(bonus, "g"))
    t = float((threats or {}).get(c, 0) or 0)
    if t > 0:
        if side == "blue":
            reasons.append("contested " + _pct(t) + ", spent on blue (ban half only)")
        elif side == "red":
            reasons.append("contested " + _pct(t) + " on red (full threat)")
        else:
            reasons.append("contested " + _pct(t))
    return reasons


def _held_why(value, threat):
    if threat >= 0.4:
        return "held: threat " + _pct(threat) + " would waste expected value"
    if value >= 8:
        return "held: better as a spare than forced into a low-reach game"
    return "spare after the plan"


def _greedy_remaining(pools, best_of, used, start_game):
    plan, leftover = {}, set(used)
    for g in range(start_game, best_of + 1):
        plan[g] = {}
        for r in ROLES:
            opts = [(v, c) for c, v in (pools.get(r) or {}).items() if c not in leftover]
            if not opts:
                continue
            v, c = max(opts)
            leftover.add(c)
            plan[g][r] = (c, v)
    return plan


def build_brief(pools, best_of=5, p_win=0.5, threats=None, used=None,
                start_game=1, score=(0, 0), synergies=None, sides=None,
                side_prefs=None, ban_share=BAN_SHARE, result=None):
    threats = threats or {}
    used = set(used or [])
    score = tuple(score)
    if result is None:
        result = plan_series(
            pools, best_of, p_win, threats, used, start_game, score,
            synergies, sides=sides, side_prefs=side_prefs, ban_share=ban_share,
        )
    sides_list = resolve_sides(sides, best_of)
    hits = {(h["game"], h["roles"]): h for h in (result.get("synergies") or [])}

    if start_game == 1 and not used:
        greedy_plan = greedy_baseline(pools, best_of, threats)
    else:
        greedy_plan = _greedy_remaining(pools, best_of, used, start_game)
    greedy_value = evaluate_plan(
        greedy_plan, pools, best_of, p_win, threats,
        start_game, score, synergies, sides=sides, side_prefs=side_prefs,
        ban_share=ban_share,
    )

    ev = float(result["expected_value"])
    gv = float(greedy_value)
    gain_pct = round((ev / gv - 1) * 1000) / 10 if gv > 0 else 0.0

    games = []
    planned = {}
    for g in range(start_game, best_of + 1):
        side = (result.get("sides") or {}).get(g) or _side_of(sides_list, g)
        row = result["plan"].get(g) or {}
        picks = {}
        combos = []
        for r in ROLES:
            if r not in row:
                continue
            c, v = _champ(row[r])
            planned[c] = (r, g, v)
            group = _pair_group(r)
            hit = hits.get((g, group)) if group else None
            picks[r] = {
                "champion": c,
                "value": v,
                "reasons": _pick_reasons(c, v, side, threats, side_prefs, hit),
            }
        for r1, r2 in PAIR_GROUPS:
            h = hits.get((g, r1 + "+" + r2))
            if h:
                combos.append({"roles": h["roles"], "pair": h["pair"], "bonus": h["bonus"]})
        games.append({
            "game": g,
            "side": side or "",
            "reach": float(result["reach"].get(g, 0)),
            "picks": picks,
            "combos": combos,
        })

    held = []
    spares = {r: [] for r in ROLES}
    for r in ROLES:
        for c, v in sorted((pools.get(r) or {}).items(), key=lambda kv: (-kv[1], kv[0])):
            if c in used or c in planned:
                continue
            t = float(threats.get(c, 0) or 0)
            spares[r].append({"champion": c, "value": v, "threat": t})
            if v >= 7 or t >= 0.3:
                held.append({
                    "champion": c,
                    "role": r,
                    "value": v,
                    "threat": t,
                    "why": _held_why(v, t),
                })
    held.sort(key=lambda h: (-h["value"], -h["threat"], h["champion"]))

    greedy_at = {}
    for g, roles in greedy_plan.items():
        for r, pick in roles.items():
            c, v = _champ(pick)
            greedy_at[c] = (r, int(g), v)

    diffs = []
    for c, (r, g, v) in sorted(greedy_at.items(), key=lambda kv: (kv[1][1], ROLES.index(kv[1][0]), kv[0])):
        if c in planned or c in used:
            continue
        diffs.append({
            "kind": "skipped",
            "champion": c,
            "role": r,
            "greedy_game": g,
            "planned_game": None,
            "value": v,
            "note": "greedy spends in G" + str(g) + "; we do not spend this champion",
        })
    for c, (r, g, v) in sorted(planned.items(), key=lambda kv: (kv[1][1], ROLES.index(kv[1][0]), kv[0])):
        if c not in greedy_at:
            diffs.append({
                "kind": "inserted",
                "champion": c,
                "role": r,
                "greedy_game": None,
                "planned_game": g,
                "value": v,
                "note": "we spend in G" + str(g) + "; greedy never picks this champion",
            })
            continue
        gg = greedy_at[c][1]
        if g != gg:
            kind = "deferred" if g > gg else "advanced"
            diffs.append({
                "kind": kind,
                "champion": c,
                "role": r,
                "greedy_game": gg,
                "planned_game": g,
                "value": v,
                "note": "greedy G" + str(gg) + " -> our G" + str(g),
            })

    def _keep_diff(d):
        if d["kind"] == "skipped":
            return d["value"] >= 7
        if d["kind"] == "inserted":
            return True
        if d["value"] >= 8:
            return True
        planned_g, greedy_g = d["planned_game"], d["greedy_game"]
        if planned_g is not None and greedy_g is not None and abs(planned_g - greedy_g) >= 2 and d["value"] >= 7:
            return True
        return False

    diffs = [d for d in diffs if _keep_diff(d)]

    risks = []
    for row in games:
        if row["reach"] < 1:
            for r, p in row["picks"].items():
                if p["value"] <= 5 or (p["value"] <= 6 and row["reach"] < 0.5):
                    risks.append(
                        "Game " + str(row["game"]) + " " + r + " is " + p["champion"]
                        + " (comfort " + format(p["value"], "g") + ")"
                        + " — low comfort if the series gets this far ("
                        + _pct(row["reach"]) + " played)."
                    )
    for h in held:
        if h["value"] >= 8:
            risks.append(
                h["champion"] + " (" + h["role"] + ", comfort " + format(h["value"], "g")
                + ") is deliberately unused and remains available if a planned pick is denied."
            )

    pools_out = []
    for r in ROLES:
        planned_cs = [
            {"champion": c, "value": v, "game": g}
            for c, (rr, g, v) in planned.items() if rr == r
        ]
        planned_cs.sort(key=lambda x: x["game"])
        burned_cs = sorted(c for c in (pools.get(r) or {}) if c in used)
        pools_out.append({
            "role": r,
            "planned": planned_cs,
            "spare": spares[r],
            "burned": burned_cs,
        })

    bans = suggest_bans(
        pools, result=result, threats=threats, used=used,
        start_game=start_game, best_of=best_of, p_win=p_win, score=score,
        synergies=synergies, sides=sides, side_prefs=side_prefs,
        ban_share=ban_share,
    )
    next_side = ""
    if games:
        next_side = games[0]["side"] or ""

    return {
        "title": "Fearless Ledger — pre-series staff brief",
        "best_of": best_of,
        "score": [int(score[0]), int(score[1])],
        "p_win": p_win,
        "start_game": start_game,
        "burned": sorted(used),
        "sides_label": _sides_label(sides, sides_list),
        "expected_value": ev,
        "greedy_value": gv,
        "gain_pct": gain_pct,
        "games": games,
        "held": held,
        "diffs": diffs,
        "pools": pools_out,
        "risks": risks,
        "bans": bans,
        "next_side": next_side,
    }


def render_markdown(brief):
    b = brief
    lines = [
        "# " + b["title"],
        "",
        "Bo" + str(b["best_of"]) + " · score " + str(b["score"][0]) + "-" + str(b["score"][1])
        + " · est. win rate " + _pct(b["p_win"]) + " · sides " + b["sides_label"],
        "Burned: " + (", ".join(b["burned"]) if b["burned"] else "none"),
        "",
        "**Planned value " + _fmt(b["expected_value"]) + "** vs greedy " + _fmt(b["greedy_value"])
        + " (**+" + _fmt(b["gain_pct"]) + "%**).",
        "",
        "If a planned pick is denied, mark it burned and re-plan. Do not improvise off this page.",
        "",
    ]
    g0 = b["start_game"]
    side = (" — " + b["next_side"]) if b.get("next_side") else ""
    lines += [
        "## Bans for game " + str(g0) + side,
        "",
        "Fearless bans do not burn a champion for later games; an opponent pick would. Ban these so a held pick stays available.",
        "",
    ]
    if b.get("bans"):
        for row in b["bans"]:
            kind = row["kind"]
            extra = ""
            if kind == "protect" and row.get("game"):
                extra = ", for G" + str(row["game"])
            lines.append(
                "- **" + row["champion"] + "** (" + row["role"] + ", " + kind + extra
                + ") — " + row["reason"]
            )
    else:
        lines.append("No ban recommendations (no remaining pick-threat on held or spare champions).")
    lines += ["", "## Game plan", ""]
    for row in b["games"]:
        side = (" — " + row["side"]) if row["side"] else ""
        lines.append("### Game " + str(row["game"]) + side + " · " + _pct(row["reach"]) + " played")
        lines.append("")
        lines.append("| Role | Pick | Comfort | Why |")
        lines.append("|---|---|---|---|")
        for r in ROLES:
            p = row["picks"].get(r)
            if not p:
                lines.append("| " + r + " | — | — | — |")
                continue
            lines.append(
                "| " + r + " | " + p["champion"] + " | " + format(p["value"], "g")
                + " | " + "; ".join(p["reasons"]) + " |"
            )
        if row["combos"]:
            combos = ", ".join(h["pair"] + " +" + format(h["bonus"], "g") for h in row["combos"])
            lines.append("")
            lines.append("Combos: " + combos)
        lines.append("")

    lines += ["## Held / not spent", ""]
    if b["held"]:
        for h in b["held"]:
            threat = (", threat " + _pct(h["threat"])) if h["threat"] else ""
            lines.append(
                "- **" + h["champion"] + "** (" + h["role"] + ", comfort "
                + format(h["value"], "g") + threat + ") — " + h["why"]
            )
    else:
        lines.append("None — every high-comfort champion is allocated.")
    lines.append("")

    lines += ["## Where the plan disagrees with \"best pick now\"", ""]
    if b["diffs"]:
        for d in b["diffs"]:
            lines.append("- **" + d["champion"] + "** (" + d["role"] + ", " + d["kind"] + "): " + d["note"])
    else:
        lines.append("The plan matches a one-game-at-a-time greedy pick on this input.")
    lines.append("")

    lines += ["## Leftover pool", ""]
    lines.append("| Role | Spare (comfort) |")
    lines.append("|---|---|")
    for p in b["pools"]:
        spare = ", ".join(s["champion"] + " " + format(s["value"], "g") for s in p["spare"]) or "—"
        lines.append("| " + p["role"] + " | " + spare + " |")
    lines.append("")

    lines += ["## Risks", ""]
    if b["risks"]:
        for r in b["risks"]:
            lines.append("- " + r)
    else:
        lines.append("No thin late-game or high-value-held callouts.")
    lines.append("")
    return "\n".join(lines)
