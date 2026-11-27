import argparse, json
from .planner import plan_series, greedy_baseline, evaluate_plan, ROLES
from .brief import build_brief, render_markdown


def main():
    ap = argparse.ArgumentParser(description="Fearless Draft series champion budget planner")
    ap.add_argument("pools", help="JSON file: {pools, threats, synergies, sides, side_prefs}")
    ap.add_argument("--best-of", type=int, default=5)
    ap.add_argument("--p-win", type=float, default=0.5)
    ap.add_argument("--burned", default="", help="comma-separated champions already used")
    ap.add_argument("--next-game", type=int, default=1)
    ap.add_argument("--sides", default=None,
                    help="alternate | red-first | omit to use JSON 'sides' or ignore sides")
    ap.add_argument("--brief", nargs="?", const="-", metavar="PATH",
                    help="write a one-page staff brief as markdown (stdout if PATH is - or omitted)")
    a = ap.parse_args()
    d = json.load(open(a.pools))
    burned = {x.strip() for x in a.burned.split(",") if x.strip()}
    syn = d.get("synergies")
    sides = a.sides if a.sides is not None else d.get("sides")
    prefs = d.get("side_prefs")
    res = plan_series(d["pools"], a.best_of, a.p_win, d.get("threats"), burned,
                      a.next_game, synergies=syn, sides=sides, side_prefs=prefs)
    print(f"P(game played): {res['reach']}")
    if res.get("sides"):
        print("Sides:", ", ".join(f"G{g}={s}" for g, s in res["sides"].items()))
    for g, picks in res["plan"].items():
        side = (res.get("sides") or {}).get(g, "")
        label = f"Game {g}" + (f" ({side})" if side else "")
        print(f"{label}: " + ", ".join(f"{r}={picks[r][0]}({picks[r][1]})" for r in ROLES if r in picks))
    if res.get("synergies"):
        print("Synergy hits:", ", ".join(f"G{h['game']} {h['pair']} +{h['bonus']}" for h in res["synergies"]))
    print("Expected series value:", res["expected_value"])
    if a.next_game == 1 and not burned:
        gb = greedy_baseline(d["pools"], a.best_of, d.get("threats"))
        gv = evaluate_plan(gb, d["pools"], a.best_of, a.p_win, d.get("threats"),
                           synergies=syn, sides=sides, side_prefs=prefs)
        print("Greedy 'best pick now' value under the same model:", gv)
    if a.brief is not None:
        brief = build_brief(d["pools"], a.best_of, a.p_win, d.get("threats"), burned,
                            a.next_game, synergies=syn, sides=sides, side_prefs=prefs)
        md = render_markdown(brief)
        if not md.endswith("\n"):
            md += "\n"
        if a.brief == "-":
            print()
            print(md, end="")
        else:
            open(a.brief, "w", encoding="utf-8").write(md)
            print("Wrote staff brief to", a.brief)


if __name__ == "__main__":
    main()
