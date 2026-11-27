import json, pathlib
from fearless_ledger.grid_estimates import estimate

ROOT = pathlib.Path(__file__).resolve().parents[1]
HIST = json.loads((ROOT / "examples/grid_history.json").read_text())


def test_estimate_demo_history():
    r = estimate(HIST, "Demo")
    assert r["n_games"] == 16
    # Aatrox is the most-played, high-WR top; comfort should lead the role
    assert r["pools"]["top"]["Aatrox"] > r["pools"]["top"]["Sion"]
    assert r["pools"]["top"]["Aatrox"] > r["pools"]["top"]["Gnar"]
    # Jax is the red-side counter staple
    assert r["pools"]["top"]["Jax"] >= 5
    # Azir / Kalista are constantly picked or banned by the opponent
    assert r["threats"]["Azir"] >= 0.5
    assert r["threats"]["Kalista"] >= 0.5
    # Recurring combos survive the n>=2 cutoff
    assert "Sylas+Vi" in r["synergies"]["mid+jungle"]
    assert "Varus+Rell" in r["synergies"]["bot+support"]
    assert r["synergies"]["mid+jungle"]["Sylas+Vi"] >= 1.5
    # comfort in (0, 10]
    for pool in r["pools"].values():
        for v in pool.values():
            assert 0 < v <= 10
