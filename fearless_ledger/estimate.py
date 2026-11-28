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
    ap.add_argument("--from-wiki", metavar="TEAM", help="Pull scoreboards from Leaguepedia Cargo (no API key, no Drive file)")
    ap.add_argument("--league", help="Filter OE rows to this league (e.g. LCS, LCK)")
    ap.add_argument("--year", help="Filter OE rows to this year")
    ap.add_argument("--split", help="Filter OE rows to this split (substring, e.g. Spring)")
    ap.add_argument("--since", help="Keep games on or after this date (YYYY-MM-DD)")
    ap.add_argument("--until", help="Keep games on or before this date (YYYY-MM-DD)")
    ap.add_argument("--patch", help="Keep this patch only (exact or dotted prefix, e.g. 26.17)")
    ap.add_argument("--tournament", help="With --from-wiki, substring filter on the tournament name")
    ap.add_argument("--opponent", metavar="TEAM",
                    help="Tailor threats to this opponent from their own games (same source and window)")
    ap.add_argument("--list-teams", action="store_true", help="With --from-oe, list team names and game counts")
    ap.add_argument("--list-tournaments", action="store_true", help="With --from-wiki, list tournament names and game counts")
    a = ap.parse_args(argv)

    if a.from_oe and a.list_teams:
        from .oracles import list_teams
        for name, n in list_teams(a.from_oe):
            print(f"{n:4d}  {name}")
        return 0

    if a.from_wiki and a.list_tournaments:
        from .wiki import list_tournaments
        for name, n in list_tournaments(a.from_wiki, since=a.since, until=a.until):
            print(f"{n:4d}  {name}")
        return 0

    if not a.team and not a.from_grid and not a.from_wiki:
        ap.error("--team is required (or pass --from-grid TEAM / --from-wiki TEAM / --list-teams)")
        return 2

    if a.from_grid:
        from .grid_client import fetch_team_history
        blob = fetch_team_history(a.from_grid)
        a.team = a.from_grid
    elif a.from_wiki:
        from .wiki import load_wiki_team
        a.team = a.from_wiki
        blob = load_wiki_team(
            a.team, since=a.since, until=a.until, tournament=a.tournament, patch=a.patch,
        )
    elif a.from_oe:
        from .oracles import load_oe_csv
        if not a.team:
            ap.error("--team is required with --from-oe")
            return 2
        blob = load_oe_csv(
            a.from_oe, team=a.team, league=a.league, year=a.year, split=a.split,
            since=a.since, until=a.until, patch=a.patch,
        )
    elif a.history:
        blob = json.loads(Path(a.history).read_text())
    else:
        ap.error("give a history JSON file, --from-oe CSV, --from-wiki TEAM, or --from-grid TEAM")
        return 2

    res = estimate(blob, a.team)
    if a.from_oe:
        res["_note"] = (res.get("_note") or "") + " Source: Oracle's Elixir CSV " + str(a.from_oe) + "."
        res["source"] = "oracles-elixir"
    if a.from_wiki:
        res["_note"] = (res.get("_note") or "") + " Source: Leaguepedia Cargo for " + a.team + "."
        res["source"] = "leaguepedia"
    if a.since or a.until or a.patch or a.tournament:
        window = []
        if a.since:
            window.append("since " + a.since)
        if a.until:
            window.append("until " + a.until)
        if a.patch:
            window.append("patch " + a.patch)
        if a.tournament:
            window.append("tournament " + a.tournament)
        res["window"] = ", ".join(window)
        res["_note"] = (res.get("_note") or "") + " Window: " + res["window"] + "."
    if a.opponent:
        from .scout import apply_scouting, scouting_payoff
        if a.from_grid:
            from .grid_client import fetch_team_history
            opp_blob = fetch_team_history(a.opponent)
        elif a.from_wiki:
            from .wiki import load_wiki_team
            opp_blob = load_wiki_team(
                a.opponent, since=a.since, until=a.until, tournament=a.tournament, patch=a.patch,
            )
        elif a.from_oe:
            from .oracles import load_oe_csv
            opp_blob = load_oe_csv(
                a.from_oe, team=a.opponent, league=a.league, year=a.year, split=a.split,
                since=a.since, until=a.until, patch=a.patch,
            )
        else:
            opp_blob = blob
        res = apply_scouting(res, opp_blob, a.opponent, us=a.team)
        pay = scouting_payoff(res)
        res["scouting"]["payoff"] = pay
        sc = res["scouting"]
        print(
            f"scouted {a.opponent}: {sc['opponent_games']} games (h2h {sc['head_to_head']}), weight {sc['weight']}; "
            f"tailored plan {pay['tailored_value']} vs generic plan {pay['generic_value_vs_opponent']} "
            f"against this opponent ({len(pay['changed_slots'])} slots changed)",
            file=sys.stderr,
        )
    text = json.dumps(res, indent=2)
    if a.out:
        Path(a.out).write_text(text + "\n")
        print(f"wrote {a.out} ({res['n_games']} games)", file=sys.stderr)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
