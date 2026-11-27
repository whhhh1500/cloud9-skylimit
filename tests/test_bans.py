"""Ban recommendations: protect held picks, never ban the current game, JS parity."""
import json, shutil, subprocess, pathlib
from fearless_ledger.planner import plan_series, suggest_bans

ROOT = pathlib.Path(__file__).resolve().parents[1]
D = json.loads((ROOT / "examples/demo_team.json").read_text())
C = json.loads((ROOT / "examples/cloud9_estimated_team.json").read_text())
NODE = shutil.which("node")


def _demo_bans():
    res = plan_series(
        D["pools"], 5, 0.5, D["threats"], synergies=D["synergies"],
        sides=D["sides"], side_prefs=D["side_prefs"],
    )
    return res, suggest_bans(
        D["pools"], result=res, threats=D["threats"],
        sides=D["sides"], side_prefs=D["side_prefs"],
    )


def test_demo_bans_protects_held_not_current():
    res, bans = _demo_bans()
    now = {p[0] for p in res["plan"][1].values()}
    names = [b["champion"] for b in bans]
    assert names[0] == "Kalista" and names[1] == "Vi"
    assert set(names).isdisjoint(now)
    assert all(b["kind"] == "spare" for b in bans)
    assert abs(bans[0]["score"] - 1.08) < 1e-6
    assert abs(bans[0]["p_pick"] - 0.3) < 1e-6
    assert "threat 60%" in bans[0]["reason"]


def test_red_side_uses_full_threat():
    res = plan_series(
        D["pools"], 5, 0.5, D["threats"], synergies=D["synergies"],
        sides="red-first", side_prefs=D["side_prefs"],
    )
    bans = suggest_bans(
        D["pools"], result=res, threats=D["threats"],
        sides="red-first", side_prefs=D["side_prefs"],
    )
    kal = next(b for b in bans if b["champion"] == "Kalista")
    # G1 red: full threat 0.6, spare weight 0.4, value 9 -> 2.16
    assert abs(kal["p_pick"] - 0.6) < 1e-6
    assert abs(kal["score"] - 2.16) < 1e-6


def test_burned_and_current_plan_excluded():
    res = plan_series(
        D["pools"], 5, 0.5, D["threats"], used={"Kalista"},
        start_game=2, score=(1, 0), synergies=D["synergies"],
        sides=D["sides"], side_prefs=D["side_prefs"],
    )
    now = {p[0] for p in res["plan"][2].values()}
    bans = suggest_bans(
        D["pools"], result=res, threats=D["threats"], used={"Kalista"},
        start_game=2, score=(1, 0), sides=D["sides"], side_prefs=D["side_prefs"],
    )
    names = {b["champion"] for b in bans}
    assert "Kalista" not in names
    assert names.isdisjoint(now)


def test_cloud9_protects_later_plan():
    res = plan_series(
        C["pools"], 5, 0.5, C["threats"], synergies=C["synergies"],
        sides=C.get("sides") or "alternate",
    )
    bans = suggest_bans(
        C["pools"], result=res, threats=C["threats"],
        sides=C.get("sides") or "alternate",
    )
    now = {p[0] for p in res["plan"][1].values()}
    names = [b["champion"] for b in bans]
    assert names[:5] == ["Gnar", "Vi", "Nocturne", "Syndra", "Sylas"]
    assert set(names).isdisjoint(now)
    kinds = {b["champion"]: b["kind"] for b in bans}
    assert kinds["Gnar"] == "protect" and kinds["Syndra"] == "protect"
    assert kinds["Vi"] == "spare" and kinds["Nocturne"] == "spare"


def test_js_bans_match_python():
    if NODE is None:
        return
    res, py = _demo_bans()
    js = (
        "const P=require(process.argv[1]);const D=JSON.parse(require('fs').readFileSync(0,'utf8'));"
        + "const b=P.suggestBans(D.pools,{bestOf:5,pWin:0.5,threats:D.threats,synergies:D.synergies,"
        + "sides:D.sides,sidePrefs:D.side_prefs});"
        + "process.stdout.write(JSON.stringify(b));"
    )
    out = subprocess.run(
        [NODE, "-e", js, str(ROOT / "web" / "planner.js")],
        input=json.dumps(D), capture_output=True, text=True, check=False,
    )
    assert out.returncode == 0, out.stderr
    js_bans = json.loads(out.stdout)
    assert [b["champion"] for b in js_bans] == [b["champion"] for b in py]
    for a, b in zip(js_bans, py):
        assert a["kind"] == b["kind"] and a["reason"] == b["reason"]
        assert abs(a["score"] - b["score"]) < 1e-6
        assert abs(a["p_pick"] - b["p_pick"]) < 1e-6


if __name__ == "__main__":
    test_demo_bans_protects_held_not_current()
    test_red_side_uses_full_threat()
    test_burned_and_current_plan_excluded()
    test_cloud9_protects_later_plan()
    test_js_bans_match_python()
    print("bans ok")
