"""Walk-forward backtest on a tiny synthetic history (no network)."""
from fearless_ledger.backtest import (
    backtest, load_games, match_key, score_slot, team_series, to_markdown, wilson,
)

ROLES = ("top", "jungle", "mid", "bot", "support")


def _team(name, side, won, champs, bans=()):
    return {"name": name, "side": side, "won": won, "bans": list(bans),
            "players": [{"role": r, "character": c} for r, c in zip(ROLES, champs)]}


def _game(match, no, date, us_champs, them_champs, us_won=True, us_bans=(), them_bans=(), opp="Rival"):
    return {"id": f"{match}_{no}", "date": date, "game_no": str(no), "teams": [
        _team("Us", "blue", us_won, us_champs, us_bans),
        _team(opp, "red", not us_won, them_champs, them_bans),
    ]}


A = ["Aatrox", "Vi", "Ahri", "Jinx", "Thresh"]
B = ["Gnar", "Sejuani", "Orianna", "Ezreal", "Nautilus"]
C = ["Renekton", "Xin Zhao", "Syndra", "Kai'Sa", "Rakan"]
X = ["Jax", "Lee Sin", "Azir", "Varus", "Leona"]
Y = ["Ornn", "Maokai", "Taliyah", "Xayah", "Braum"]


def history():
    g = []
    # three warm-up Bo3s (2-0), Us always plays A then B
    for i, d in enumerate(("2026-01-01", "2026-01-08", "2026-01-15")):
        g.append(_game(f"M{i}", 1, d + " 10:00:00", A, X, them_bans=["Jinx"]))
        g.append(_game(f"M{i}", 2, d + " 11:00:00", B, Y))
    # evaluated Bo3, 2-1: game 1 bans Aatrox, game 2 the rival picks Orianna
    g.append(_game("M9", 1, "2026-02-01 10:00:00", C, X, us_won=True, them_bans=["Aatrox"]))
    g.append(_game("M9", 2, "2026-02-01 11:00:00", B[:2] + ["Viktor"] + B[3:], ["Jax2", "Lee", "Orianna", "V", "L"],
                   us_won=False))
    g.append(_game("M9", 3, "2026-02-01 12:00:00", ["Camille", "Vi", "Ahri", "Jinx", "Thresh"], Y, us_won=True))
    return g


def test_grouping_and_best_of():
    games = load_games({"series": [{"games": history()}]})
    assert match_key(games[0]) == "M0"
    ss = team_series(games, "Us")
    assert [s["key"] for s in ss] == ["M0", "M1", "M2", "M9"]
    assert ss[-1]["score"] == (2, 1) and ss[-1]["best_of"] == 3
    assert ss[0]["best_of"] == 3 and ss[0]["opponent"] == "Rival"


def test_score_slot_reasons():
    games = load_games({"series": [{"games": history()}]})
    s = team_series(games, "Us")[-1]
    assert score_slot("Aatrox", "top", 0, s, "Us")[:2] == (False, "banned")
    assert score_slot("Renekton", "top", 0, s, "Us") == (True, None, True, True)
    assert score_slot("Orianna", "mid", 1, s, "Us")[:2] == (False, "opponent_picked")
    assert score_slot("Renekton", "top", 1, s, "Us")[:2] == (False, "burned_by_us")
    assert score_slot("Jax", "top", 1, s, "Us")[:2] == (False, "burned_by_opponent")
    ok, reason, mg, ms = score_slot("Sejuani", "jungle", 2, s, "Us")
    assert (ok, reason, mg, ms) == (False, "burned_by_us", False, True)  # played in G2, not G3
    assert score_slot("Vi", "jungle", 2, s, "Us") == (True, None, True, True)


def test_walk_forward_uses_only_earlier_games():
    games = load_games({"series": [{"games": history()}]})
    res = backtest(games, "Us", min_prior=4)
    assert [r["date"] for r in res["skipped"]] == ["2026-01-01", "2026-01-08"]
    rows = res["series"]
    assert len(rows) == 2
    # series M2 sees only M0+M1 (4 games); M9 sees 6
    assert rows[0]["prior_games"] == 4 and rows[1]["prior_games"] == 6
    # strictly-before: champions first played inside M9 (C, Viktor, Camille) are never planned for M9
    seen_before = set(A) | set(B)
    for r in rows:
        for p in ("planner", "greedy"):
            planned = {c for g in r["plans"][p].values() for c in g.values()}
            assert planned <= seen_before
            assert 0 < r["pre"][p]["slots"] <= r["played"] * 5
    # two champions per role in the pools -> at most two games can be filled per series
    assert rows[1]["pre"]["planner"]["slots"] == 10
    s = res["summary"]
    assert s["n_series"] == 2 and s["n_games"] == 5
    for mode in ("pre", "live"):
        for p in ("planner", "greedy"):
            x = s[mode][p]
            # live re-plans with real burns only, so G3 of M9 can still be filled
            assert 0 <= x["available"] <= x["slots"] == {"pre": 20, "live": 25}[mode]
            assert x["match_game"] <= x["match_series"] <= x["slots"]
            assert sum(x["unavailable_reasons"].values()) == x["slots"] - x["available"]
        lo, hi = s[mode]["bootstrap_availability"]["diff"]
        assert lo <= hi
    # the live mode never plans an already-burned champion
    assert "burned_by_us" not in s["live"]["planner"]["unavailable_reasons"]
    assert "burned_by_opponent" not in s["live"]["greedy"]["unavailable_reasons"]
    md = to_markdown(res)
    assert "Too few series (2)" in md and "| planner | 20 |" in md


def test_since_filter_and_scout_toggle():
    games = load_games({"series": [{"games": history()}]})
    res = backtest(games, "Us", since="2026-02-01", min_prior=1, scout=False, live=False)
    assert len(res["series"]) == 1 and res["series"][0]["opp_games"] == 0
    assert "live" not in res["summary"]


def test_raw_cargo_rows_are_accepted():
    import json
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    rows = json.loads((root / "examples/wiki_history.json").read_text())
    games = load_games(rows)
    ss = team_series(games, "Cloud9")
    assert len(ss) == 1 and ss[0]["opponent"] == "Team Liquid"


def test_wilson():
    lo, hi = wilson(50, 100)
    assert 0.40 < lo < 0.5 < hi < 0.60
