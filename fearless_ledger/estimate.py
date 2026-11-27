"""Build a planner JSON file from historical games, a live GRID pull, or an Oracle's Elixir CSV."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .grid_estimates import estimate


def main(argv=None):
    ap = argparse.ArgumentParser(description="Estimate Fearless Ledger pools/threats/synergies from game history")
    ap.add_argument("history", nargs="?", help="JSON file of GRID-like series-state records")
    ap.add_argument("--team", help="Team name as it appears in the records (required unless --list-teams)")
    ap.add_argument("--out", help="Write planner JSON here (default: stdout)")
    ap.add_argument("--from-grid", metavar="TEAM", help="Pull recent series from GRID (needs GRID_API_KEY)")
    ap.add_argument("--from-oe", metavar="CSV", help="Oracle's Elixir match-data CSV (local path; download at most once per day)")
    ap.add_argument("--league", help="Filter OE rows to this league (e.g. LCS, LCK)")
    ap.add_argument("--year", help="Filter OE rows to this year")
    ap.add_argument("--split", help="Filter OE rows to this split (substring, e.g. Spring)")
    ap.add_argument("--list-teams", action="store_true", help="With --from-oe, list team names and game counts")
    a = ap.parse_args(argv)

    if a.from_oe and a.list_teams:
        from .oracles import list_teams
        for name, n in list_teams(a.from_oe):
            print(f"{n:4d}  {name}")
        return 0

    if not a.team and not a.from_grid:
        ap.error("--team is required (or pass --from-grid TEAM / --list-teams)")
        return 2

    if a.from_grid:
        from .grid_client import fetch_team_history
        blob = fetch_team_history(a.from_grid)
        a.team = a.from_grid
    elif a.from_oe:
        from .oracles import load_oe_csv
        if not a.team:
            ap.error("--team is required with --from-oe")
            return 2
        blob = load_oe_csv(a.from_oe, team=a.team, league=a.league, year=a.year, split=a.split)
    elif a.history:
        blob = json.loads(Path(a.history).read_text())
    else:
        ap.error("give a history JSON file, --from-oe CSV, or --from-grid TEAM")
        return 2

    res = estimate(blob, a.team)
    if a.from_oe:
        res["_note"] = (res.get("_note") or "") + " Source: Oracle's Elixir CSV " + str(a.from_oe) + "."
        res["source"] = "oracles-elixir"
    text = json.dumps(res, indent=2)
    if a.out:
        Path(a.out).write_text(text + "\n")
        print(f"wrote {a.out} ({res['n_games']} games)", file=sys.stderr)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
