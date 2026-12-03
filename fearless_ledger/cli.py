import argparse, difflib, json, sys
from .planner import plan_series, greedy_baseline, evaluate_plan, ROLES
from .brief import build_brief, render_markdown


def validate_inputs(pools_or_args, best_of=5, p_win=0.5, burned="", next_game=1):
    if hasattr(pools_or_args, "pools"):
        pools = pools_or_args.pools
        best_of = getattr(pools_or_args, "best_of", best_of)
        p_win = getattr(pools_or_args, "p_win", p_win)
        burned = getattr(pools_or_args, "burned", burned)
        next_game = getattr(pools_or_args, "next_game", next_game)
    else:
        pools = pools_or_args

    if best_of not in (1, 3, 5):
        print(f"Error: --best-of must be one of {{1, 3, 5}}, got {best_of}", file=sys.stderr)
        sys.exit(1)
    if not (0.0 < p_win < 1.0):
        print(f"Error: --p-win must be strictly between 0 and 1, got {p_win}", file=sys.stderr)
        sys.exit(1)
    if not (1 <= next_game <= best_of):
        print(f"Error: --next-game must be between 1 and {best_of}, got {next_game}", file=sys.stderr)
        sys.exit(1)

    try:
        with open(pools, "r", encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        print(f"Error: pools file '{pools}' not found", file=sys.stderr)
        sys.exit(1)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        print(f"Error: pools file '{pools}' is not valid JSON ({e})", file=sys.stderr)
        sys.exit(1)
    except OSError as e:
        print(f"Error: failed to read pools file '{pools}': {e}", file=sys.stderr)
        sys.exit(1)

    if not isinstance(d, dict) or "pools" not in d or not d["pools"]:
        print(f"Error: missing or empty 'pools' key in '{pools}'", file=sys.stderr)
        sys.exit(1)

    all_champs = set()
    if isinstance(d["pools"], dict):
        for role, pool in d["pools"].items():
            if isinstance(pool, dict):
                all_champs.update(pool.keys())
            elif isinstance(pool, (list, set)):
                all_champs.update(pool)
    if not all_champs:
        print(f"Error: missing or empty 'pools' key in '{pools}'", file=sys.stderr)
        sys.exit(1)

    burned_set = {x.strip() for x in burned.split(",") if x.strip()} if isinstance(burned, str) else set(burned)
    unknown = [c for c in sorted(burned_set) if c not in all_champs]
    if unknown:
        suggestions = []
        for c in unknown:
            matches = difflib.get_close_matches(c, all_champs, n=1, cutoff=0.0)
            if matches:
                suggestions.append(f"'{c}' (did you mean '{matches[0]}'?)")
            else:
                suggestions.append(f"'{c}'")
        print(f"Error: unknown champion(s) in --burned: {', '.join(suggestions)}", file=sys.stderr)
        sys.exit(1)

    return d


def main(argv=None):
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
    a = ap.parse_args(argv)
    d = validate_inputs(a)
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
