"""Oracle's Elixir CSV adapter."""
import json
import pathlib

from fearless_ledger.grid_estimates import estimate
from fearless_ledger.oracles import list_teams, load_oe_csv, load_oe_text
from fearless_ledger.planner import plan_series, greedy_baseline, evaluate_plan

ROOT = pathlib.Path(__file__).resolve().parents[1]
CSV = ROOT / "examples/oe_history.csv"
HIST = json.loads((ROOT / "examples/grid_history.json").read_text())


def test_list_teams_and_filters():
    teams = dict(list_teams(CSV))
    assert teams["Demo"] == 16
    assert teams["Opponent"] == 16
    blob = load_oe_csv(CSV, team="Demo", league="DEMO", year="2026")
    assert len(blob["series"]) == 16
    empty = load_oe_csv(CSV, team="Demo", league="LCK")
    assert empty["series"] == []


def test_oe_estimate_matches_grid_fixture():
    grid = estimate(HIST, "Demo")
    oe = estimate(load_oe_csv(CSV, team="Demo"), "Demo")
    assert oe["n_games"] == 16
    assert oe["n_games"] == grid["n_games"]
    assert oe["pools"] == grid["pools"]
    assert oe["threats"] == grid["threats"]
    assert oe["synergies"] == grid["synergies"]
    # same assertions as the GRID fixture test, so a format regression is obvious
    assert oe["pools"]["top"]["Aatrox"] > oe["pools"]["top"]["Sion"]
    assert oe["threats"]["Azir"] >= 0.5
    assert oe["threats"]["Kalista"] >= 0.5
    assert "Sylas+Vi" in oe["synergies"]["mid+jungle"]
    assert "Varus+Rell" in oe["synergies"]["bot+support"]


def test_player_rows_alone_are_enough():
    """Bans are repeated on player rows in real OE files; team rows are optional."""
    text = CSV.read_text()
    lines = text.splitlines()
    header, rows = lines[0], lines[1:]
    kept = [header] + [ln for ln in rows if ",team," not in "," + ln and not ln.endswith(",team,")]
    # Filter more carefully: drop position==team rows (11th field after side/position)
    def is_team_row(line):
        parts = line.split(",")
        # position is the 11th column (0-indexed 10)
        return len(parts) > 10 and parts[10] == "team"
    kept = [header] + [ln for ln in rows if not is_team_row(ln)]
    blob = load_oe_text("\n".join(kept) + "\n", team="Demo")
    oe = estimate(blob, "Demo")
    grid = estimate(HIST, "Demo")
    assert oe["pools"] == grid["pools"]
    assert oe["threats"] == grid["threats"]
    assert oe["synergies"] == grid["synergies"]


def test_oe_plan_runs_on_estimated_pools():
    oe = estimate(load_oe_csv(CSV, team="Demo"), "Demo")
    res = plan_series(oe["pools"], 5, 0.5, oe["threats"], set(), 1, synergies=oe["synergies"])
    gv = evaluate_plan(
        greedy_baseline(oe["pools"], 5, oe["threats"]),
        oe["pools"], 5, 0.5, oe["threats"], synergies=oe["synergies"],
    )
    assert res["expected_value"] > 0
    assert gv > 0
    # planner should beat or tie greedy on this fixture
    assert res["expected_value"] >= gv - 1e-6


if __name__ == "__main__":
    test_list_teams_and_filters()
    test_oe_estimate_matches_grid_fixture()
    test_player_rows_alone_are_enough()
    test_oe_plan_runs_on_estimated_pools()
    print("oracles ok")
