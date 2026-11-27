import json, pathlib
from fearless_ledger.planner import plan_series, evaluate_plan, greedy_baseline, resolve_sides, ROLES

D = json.loads((pathlib.Path(__file__).parent.parent / "examples/demo_team.json").read_text())


def test_resolve_sides():
    assert resolve_sides(None, 5) is None
    assert resolve_sides("alternate", 5) == ["blue", "red", "blue", "red", "blue"]
    assert resolve_sides("red-first", 3) == ["red", "blue", "red"]


def test_no_sides_unchanged():
    r0 = plan_series(D["pools"], 5, 0.5, D["threats"])
    r = plan_series(D["pools"], 5, 0.5, D["threats"], synergies=D["synergies"])
    assert abs(r0["expected_value"] - 144.725) < 1e-6
    assert abs(r["expected_value"] - 157.775) < 1e-6
    assert r["sides"] is None


def test_sides_reshuffle_and_beat_greedy():
    kw = dict(threats=D["threats"], synergies=D["synergies"],
              sides=D["sides"], side_prefs=D["side_prefs"])
    unsided = plan_series(D["pools"], 5, 0.5, D["threats"], synergies=D["synergies"])
    sided = plan_series(D["pools"], 5, 0.5, **kw)
    assert sided["sides"][1] == "blue" and sided["sides"][2] == "red"
    # value should rise: high-threat champs are more available on blue,
    # and side bonuses are extra expected value
    assert sided["expected_value"] > unsided["expected_value"] + 1
    gb = greedy_baseline(D["pools"], 5)
    gv = evaluate_plan(gb, D["pools"], 5, 0.5, **kw)
    assert sided["expected_value"] > gv
    # Jax (counter +2) should land on a red game when used
    jax_games = [g for g, picks in sided["plan"].items() if picks.get("top", ("",))[0] == "Jax"]
    assert jax_games, sided["plan"]
    assert all(sided["sides"][g] == "red" for g in jax_games), jax_games
    picks = [c for g in sided["plan"].values() for c, _ in g.values()]
    assert len(picks) == len(set(picks)) == 25


def test_evaluate_matches_plan():
    kw = dict(threats=D["threats"], synergies=D["synergies"],
              sides="alternate", side_prefs=D["side_prefs"])
    res = plan_series(D["pools"], 5, 0.5, **kw)
    ev = evaluate_plan(res["plan"], D["pools"], 5, 0.5, **kw)
    assert abs(ev - res["expected_value"]) < 1e-6
