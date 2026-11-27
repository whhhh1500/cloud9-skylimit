"""Leaguepedia Cargo adapter (offline fixture, no network)."""
import json
import pathlib

from fearless_ledger.grid_estimates import estimate
from fearless_ledger.oracles import date_ok, load_oe_csv, patch_ok
from fearless_ledger.planner import evaluate_plan, greedy_baseline, plan_series
from fearless_ledger.wiki import load_wiki_rows

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "examples/wiki_history.json").read_text())
CSV = ROOT / "examples/oe_history.csv"


def test_date_and_patch_helpers():
    assert date_ok("2026-01-24 21:24:00", since="2026-01-01", until="2026-12-31")
    assert not date_ok("2026-01-24", since="2026-02-01")
    assert not date_ok("2026-01-24", until="2026-01-23")
    assert not date_ok("", since="2026-01-01")
    assert date_ok("2026-01-01")
    assert patch_ok("26.17", "26.17")
    assert patch_ok("26.1.1", "26.1")
    assert not patch_ok("26.14", "26.1")
    assert not patch_ok("26.2", "26.1")


def test_oe_since_until_patch_filters():
    assert len(load_oe_csv(CSV, team="Demo", since="2026-01-01")["series"]) == 16
    assert load_oe_csv(CSV, team="Demo", since="2026-01-17")["series"] == []
    assert len(load_oe_csv(CSV, team="Demo", until="2026-01-01")["series"]) == 1
    assert load_oe_csv(CSV, team="Demo", until="2025-12-31")["series"] == []
    assert len(load_oe_csv(CSV, team="Demo", patch="16.1")["series"]) == 16
    assert load_oe_csv(CSV, team="Demo", patch="16.2")["series"] == []


def test_wiki_fixture_parses_sides_and_bans():
    blob = load_wiki_rows(FIX, source="fixture")
    assert blob["source"] == "leaguepedia"
    assert len(blob["series"]) == 2
    g1 = blob["series"][0]["games"][0]
    assert g1["id"].endswith("1_1")
    names = {t["side"]: t["name"] for t in g1["teams"]}
    assert names["blue"] == "Team Liquid"
    assert names["red"] == "Cloud9"
    c9 = next(t for t in g1["teams"] if t["name"] == "Cloud9")
    assert c9["won"] is True
    roles = {p["role"] for p in c9["players"]}
    assert roles == {"top", "jungle", "mid", "bot", "support"}
    assert "Nidalee" in [p["character"] for p in c9["players"]]
    assert "Malphite" in c9["bans"]
    g2 = blob["series"][1]["games"][0]
    c9b = next(t for t in g2["teams"] if t["name"] == "Cloud9")
    assert c9b["side"] == "blue" and c9b["won"] is True


def test_wiki_estimate_and_plan():
    blob = load_wiki_rows(FIX, source="fixture")
    est = estimate(blob, "Cloud9")
    assert est["n_games"] == 2
    assert "Nidalee" in est["pools"]["jungle"]
    assert est["pools"]["jungle"]["Nidalee"] > est["pools"]["jungle"].get("Xin Zhao", 0)
    assert est["threats"]["Ziggs"] >= 0.5
    assert "Azir+Nidalee" in est["synergies"]["mid+jungle"]
    res = plan_series(est["pools"], 3, 0.5, est["threats"], set(), 1, synergies=est["synergies"])
    gv = evaluate_plan(
        greedy_baseline(est["pools"], 3, est["threats"]),
        est["pools"], 3, 0.5, est["threats"], synergies=est["synergies"],
    )
    assert res["expected_value"] > 0
    assert res["expected_value"] >= gv - 1e-6


if __name__ == "__main__":
    test_date_and_patch_helpers()
    test_oe_since_until_patch_filters()
    test_wiki_fixture_parses_sides_and_bans()
    test_wiki_estimate_and_plan()
    print("wiki ok")
