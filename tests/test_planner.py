import json, pathlib
from fearless_ledger.planner import plan_series, series_reach, ROLES

D = json.loads((pathlib.Path(__file__).parent.parent / "examples/demo_team.json").read_text())


def test_reach_bo5():
    r = series_reach(5, 0.5)
    assert r[:3] == [1.0, 1.0, 1.0] and abs(r[3] - 0.75) < 1e-9 and abs(r[4] - 0.375) < 1e-9


def test_no_champion_reused():
    res = plan_series(D["pools"], 5, 0.5, D["threats"])
    picks = [c for g in res["plan"].values() for c, _ in g.values()]
    assert len(picks) == len(set(picks)) == 25


def test_burned_respected():
    res = plan_series(D["pools"], 5, 0.5, D["threats"], used={"Azir", "Vi"}, start_game=2)
    picks = {c for g in res["plan"].values() for c, _ in g.values()}
    assert not picks & {"Azir", "Vi"} and set(res["plan"]) == {2, 3, 4, 5}


def test_synergy_improves_demo():
    r0 = plan_series(D["pools"], 5, 0.5, D["threats"])
    r = plan_series(D["pools"], 5, 0.5, D["threats"], synergies=D["synergies"])
    assert abs(r0["expected_value"] - 144.725) < 1e-6
    assert abs(r["expected_value"] - 157.775) < 1e-6
    assert r["synergies"] and all(h["bonus"] > 0 for h in r["synergies"])
    picks = [c for g in r["plan"].values() for c, _ in g.values()]
    assert len(picks) == len(set(picks)) == 25
