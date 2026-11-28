"""Opponent scouting: shrinkage, head-to-head count, and planner payoff."""
import json, pathlib
from fearless_ledger.scout import scout_rates, blend_threats, apply_scouting, scouting_payoff, head_to_head

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEMO = json.loads((ROOT / "examples/demo_team.json").read_text())


def _game(opp_picks, opp_bans, other="Someone"):
    roles = ["top", "jungle", "mid", "bot", "support"]
    return {"teams": [
        {"name": "Rival", "side": "blue", "won": True, "bans": opp_bans,
         "players": [{"role": r, "character": c} for r, c in zip(roles, opp_picks)]},
        {"name": other, "side": "red", "won": False, "bans": [],
         "players": [{"role": r, "character": c} for r, c in zip(roles, ["Gnar", "Sejuani", "Ahri", "Jinx", "Lulu"])]},
    ]}


# Rival picks or bans Jax every game and never touches Azir.
RIVAL = {"series": [{"games": [
    _game(["Jax", "Lee Sin", "Taliyah", "Aphelios", "Nautilus"], ["Kalista", "Rell", "Ksante"]),
    _game(["Renekton", "Lee Sin", "Taliyah", "Ezreal", "Nautilus"], ["Jax", "Kalista", "Rell"], other="Demo"),
    _game(["Jax", "Maokai", "Corki", "Aphelios", "Braum"], ["Kalista", "Vi", "Xayah"]),
    _game(["Jax", "Lee Sin", "Taliyah", "Ezreal", "Nautilus"], ["Kalista", "Rell", "Orianna"]),
]}]}


def test_rates_and_h2h():
    rates, n = scout_rates(RIVAL, "Rival")
    assert n == 4
    assert rates["Jax"] == 1.0          # picked 3x + banned 1x, counted once per game
    assert rates["Kalista"] == 1.0
    assert rates.get("Azir", 0) == 0
    assert head_to_head(RIVAL, "Rival", "Demo") == 1


def test_shrinkage():
    general = {"Azir": 0.5, "Jax": 0.0}
    out, w = blend_threats(general, {"Jax": 1.0}, 4)
    assert w == round(4 / 12, 3)
    assert abs(out["Jax"] - 4 / 12) < 1e-3        # small sample moves only a third
    assert abs(out["Azir"] - 0.5 * 8 / 12) < 1e-3
    out_big, _ = blend_threats(general, {"Jax": 1.0}, 400)
    assert out_big["Jax"] == 0.85                   # cap
    assert "Azir" not in out_big                    # below floor once scouting dominates


def test_tailored_plan_beats_generic_vs_that_opponent():
    tj = apply_scouting(DEMO, RIVAL, "Rival", us="Demo")
    sc = tj["scouting"]
    assert sc["opponent_games"] == 4 and sc["head_to_head"] == 1
    assert tj["threats"]["Jax"] > DEMO["threats"].get("Jax", 0)
    assert tj["threats"]["Azir"] < DEMO["threats"]["Azir"]
    assert any(m["champion"] == "Jax" for m in sc["pool_moves"])
    pay = scouting_payoff(tj)
    # The tailored plan is exact under the tailored threats, so it can never lose there.
    assert pay["tailored_value"] >= pay["generic_value_vs_opponent"] - 1e-9
    assert pay["gain"] > 0 and pay["changed_slots"]


def test_saved_cloud9_vs_liquid():
    d = json.loads((ROOT / "examples/cloud9_vs_team_liquid.json").read_text())
    sc = d["scouting"]
    assert sc["opponent"] == "Team Liquid" and sc["opponent_games"] > 0
    assert sc["payoff"]["tailored_value"] >= sc["payoff"]["generic_value_vs_opponent"]
    assert set(d["general_threats"]) and d["threats"] != d["general_threats"]


if __name__ == "__main__":
    test_rates_and_h2h()
    test_shrinkage()
    test_tailored_plan_beats_generic_vs_that_opponent()
    test_saved_cloud9_vs_liquid()
    print("scout ok")
