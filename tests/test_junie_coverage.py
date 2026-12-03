import json
from pathlib import Path

from fearless_ledger import replan_after_game
from fearless_ledger.grid_estimates import iter_games
from fearless_ledger.planner import ROLES

ROOT = Path(__file__).resolve().parents[1]
DEMO_TEAM = json.loads((ROOT / "examples/demo_team.json").read_text())
GRID_HIST = json.loads((ROOT / "examples/grid_history.json").read_text())


# ============================================================================
# Tests for fearless_ledger.replan_after_game
# ============================================================================

def test_replan_after_game_excludes_burned_and_plans_remaining_games():
    """Verify replan_after_game excludes both teams' burned champions and plans next games."""
    burned = {"Aatrox", "Sejuani", "Azir", "Varus", "Rell", "K'Sante", "Vi", "Orianna", "Kalista", "Nautilus"}
    res = replan_after_game(
        pools=DEMO_TEAM["pools"],
        burned=burned,
        best_of=5,
        p_win=0.5,
        threats=DEMO_TEAM["threats"],
        next_game=2,
        score=(1, 0),
    )

    # Games in plan should be 2, 3, 4, 5
    assert set(res["plan"].keys()) == {2, 3, 4, 5}

    # None of the burned champions should appear in the plan
    planned_champs = [champ for game_picks in res["plan"].values() for champ, _ in game_picks.values()]
    assert set(planned_champs).isdisjoint(burned)

    # All planned picks must be distinct across the remaining series
    assert len(planned_champs) == len(set(planned_champs)) == 20

    # Every role must have a pick in every remaining game
    for g in (2, 3, 4, 5):
        assert set(res["plan"][g].keys()) == set(ROLES)

    # Reach probabilities: G1 was played (reach 1.0), G2 must be played (reach 1.0),
    # conditional reach for G3, G4, G5 given score (1, 0)
    reach = res["reach"]
    assert reach[1] == 1.0
    assert reach[2] == 1.0
    assert 0.0 < reach[5] < reach[4] <= reach[3] <= 1.0
    assert res["expected_value"] > 0


def test_replan_after_game_deep_series_with_synergies_and_sides():
    """Verify replan_after_game handles later games (e.g. Game 4) with synergies and side prefs."""
    # Burn picks from 3 previous games (e.g., 15 champions)
    burned = {
        "Aatrox", "Renekton", "Jax",
        "Sejuani", "Vi", "Jarvan IV",
        "Azir", "Orianna", "Sylas",
        "Varus", "Kalista", "Lucian",
        "Rell", "Nautilus", "Leona",
    }
    res = replan_after_game(
        pools=DEMO_TEAM["pools"],
        burned=burned,
        best_of=5,
        p_win=0.5,
        threats=DEMO_TEAM["threats"],
        next_game=4,
        score=(2, 1),
        synergies=DEMO_TEAM.get("synergies"),
        sides="alternate",
        side_prefs=DEMO_TEAM.get("side_prefs"),
    )

    # Plan should only contain games 4 and 5
    assert set(res["plan"].keys()) == {4, 5}
    planned_champs = {champ for game_picks in res["plan"].values() for champ, _ in game_picks.values()}
    assert planned_champs.isdisjoint(burned)
    assert len(planned_champs) == 10

    # Sides should be mapped for all 5 games
    assert res["sides"] == {1: "blue", 2: "red", 3: "blue", 4: "red", 5: "blue"}


# ============================================================================
# Tests for fearless_ledger.grid_estimates.iter_games
# ============================================================================

def test_iter_games_with_grid_history_fixture():
    """Verify iter_games yields normalized (ours, opp) game pairs from repository fixture."""
    games = list(iter_games(GRID_HIST, "Demo"))
    assert len(games) == 16

    for ours, opp in games:
        # Check normalized structure
        assert "side" in ours and "won" in ours and "picks" in ours and "bans" in ours and "name" in ours
        assert "side" in opp and "won" in opp and "picks" in opp and "bans" in opp and "name" in opp
        assert ours["name"] == "Demo"
        assert isinstance(ours["won"], bool)
        assert isinstance(opp["won"], bool)
        assert isinstance(ours["picks"], dict)
        assert isinstance(ours["bans"], list)

        # Normalized picks should only contain valid canonical roles
        for role, champ in ours["picks"].items():
            assert role in ROLES
            assert isinstance(champ, str) and len(champ) > 0


def test_iter_games_input_formats_and_alias_normalization():
    """Verify iter_games normalizes aliases (roles, characters, sides, winner) across various input shapes."""
    sample_game = {
        "teams": [
            {
                "baseInfo": {"name": "Cloud9"},
                "side": "1",
                "winner": True,
                "players": [
                    {"role": "solo", "character": " Gnar "},
                    {"role": "jungler", "hero": "Xin Zhao"},
                    {"roles": ["mid laner"], "champion": "Azir"},
                    {"role": "adc", "character": "Kai'Sa"},
                    {"role": "utility", "character": "Rakan"},
                ],
                "bans": ["kalista", "  Jayce  "],
            },
            {
                "name": "Team Liquid",
                "side": "red",
                "score": 0,
                "players": [
                    {"role": "toplane", "character": "Sion"},
                    {"role": "jg", "character": "Sejuani"},
                    {"role": "middle", "character": "Taliyah"},
                    {"role": "carry", "character": "Varus"},
                    {"role": "sup", "character": "Braum"},
                ],
                "bans": ["Ashe"],
            },
        ]
    }

    # Format 1: Single game dict
    games_from_single = list(iter_games(sample_game, "cloud9"))
    assert len(games_from_single) == 1
    c9, tl = games_from_single[0]

    assert c9["won"] is True
    assert c9["side"] == "1"
    assert c9["bans"] == ["kalista", "Jayce"]
    assert c9["picks"] == {
        "top": "Gnar",
        "jungle": "Xin Zhao",
        "mid": "Azir",
        "bot": "Kai'Sa",
        "support": "Rakan",
    }

    assert tl["won"] is False
    assert tl["name"] == "Team Liquid"
    assert tl["picks"] == {
        "top": "Sion",
        "jungle": "Sejuani",
        "mid": "Taliyah",
        "bot": "Varus",
        "support": "Braum",
    }

    # Format 2: {"games": [...]}
    games_from_games_obj = list(iter_games({"games": [sample_game]}, "Cloud9"))
    assert len(games_from_games_obj) == 1
    assert games_from_games_obj[0][0]["picks"] == c9["picks"]

    # Format 3: Bare list of games
    games_from_list = list(iter_games([sample_game], "Cloud9"))
    assert len(games_from_list) == 1
    assert games_from_list[0][0]["picks"] == c9["picks"]

    # When querying a team not in the game, yields nothing
    unmatched = list(iter_games(sample_game, "FlyQuest"))
    assert len(unmatched) == 0
