import argparse, json
from .planner import plan_series, greedy_baseline, evaluate_plan, ROLES


def main():
    ap = argparse.ArgumentParser(description="Fearless Draft series champion budget planner")
    ap.add_argument("pools", help="JSON file: {pools:{role:{champ:value}}, threats:{champ:p}}")
    ap.add_argument("--best-of", type=int, default=5)
    ap.add_argument("--p-win", type=float, default=0.5)
    ap.add_argument("--burned", default="", help="comma-separated champions already used")
    ap.add_argument("--next-game", type=int, default=1)
    a = ap.parse_args()
    d = json.load(open(a.pools))
    burned = {x.strip() for x in a.burned.split(",") if x.strip()}
    syn = d.get("synergies")
    res = plan_series(d["pools"], a.best_of, a.p_win, d.get("threats"), burned, a.next_game, synergies=syn)
    print(f"P(game played): {res['reach']}")
    for g, picks in res["plan"].items():
        print(f"Game {g}: " + ", ".join(f"{r}={picks[r][0]}({picks[r][1]})" for r in ROLES if r in picks))
    if res.get("synergies"):
        print("Synergy hits:", ", ".join(f"G{h['game']} {h['pair']} +{h['bonus']}" for h in res["synergies"]))
    print("Expected series value:", res["expected_value"])
    if a.next_game != 1 or burned:
        return
    gb = greedy_baseline(d["pools"], a.best_of, d.get("threats"))
    gv = evaluate_plan(gb, d["pools"], a.best_of, a.p_win, d.get("threats"), synergies=syn)
    print("Greedy 'best pick now' value under the same model:", gv)


if __name__ == "__main__":
    main()
