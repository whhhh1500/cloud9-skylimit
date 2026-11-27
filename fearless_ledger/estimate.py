"""Build a planner JSON file from historical games or a live GRID pull."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .grid_estimates import estimate


def main(argv=None):
    ap = argparse.ArgumentParser(description="Estimate Fearless Ledger pools/threats/synergies from game history")
    ap.add_argument("history", nargs="?", help="JSON file of GRID-like series-state records")
    ap.add_argument("--team", required=True, help="Team name as it appears in the records")
    ap.add_argument("--out", help="Write planner JSON here (default: stdout)")
    ap.add_argument("--from-grid", metavar="TEAM", help="Pull recent series from GRID (needs GRID_API_KEY)")
    a = ap.parse_args(argv)

    if a.from_grid:
        from .grid_client import fetch_team_history
        blob = fetch_team_history(a.from_grid)
        a.team = a.from_grid
    elif a.history:
        blob = json.loads(Path(a.history).read_text())
    else:
        ap.error("give a history JSON file, or --from-grid TEAM")
        return 2

    res = estimate(blob, a.team)
    text = json.dumps(res, indent=2)
    if a.out:
        Path(a.out).write_text(text + "\n")
        print(f"wrote {a.out} ({res['n_games']} games)", file=sys.stderr)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
