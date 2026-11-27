"""Staff brief: demo contents, and browser JS must match the Python markdown."""
import json, shutil, subprocess, pathlib
from fearless_ledger.brief import build_brief, render_markdown

ROOT = pathlib.Path(__file__).resolve().parents[1]
D = json.loads((ROOT / "examples/demo_team.json").read_text())
NODE = shutil.which("node")


def _demo():
    return build_brief(
        D["pools"], 5, 0.5, D["threats"], synergies=D["synergies"],
        sides=D["sides"], side_prefs=D["side_prefs"],
    )


def test_demo_brief_values():
    b = _demo()
    assert abs(b["expected_value"] - 166.8) < 1e-6
    assert abs(b["greedy_value"] - 148.455) < 1e-6
    assert abs(b["gain_pct"] - 12.4) < 1e-6
    assert b["sides_label"] == "alternate (G1 blue)"
    held = {h["champion"]: h for h in b["held"]}
    assert "Kalista" in held and "Vi" in held and "Taliyah" in held
    assert "threat 60%" in held["Kalista"]["why"]
    g1 = b["games"][0]
    assert g1["side"] == "blue" and g1["picks"]["mid"]["champion"] == "Azir"
    why = "; ".join(g1["picks"]["mid"]["reasons"])
    assert "combo Azir+Xin Zhao +3" in why
    assert "blue first-pick +1.5" in why
    assert "spent on blue" in why
    assert b["games"][3]["picks"]["top"]["champion"] == "Jax"
    kinds = {(d["kind"], d["champion"]) for d in b["diffs"]}
    assert ("skipped", "Kalista") in kinds and ("skipped", "Vi") in kinds
    assert ("inserted", "Jax") in kinds and ("deferred", "Aatrox") in kinds
    assert any("Kalista" in r for r in b["risks"])
    assert any("Jax" in r for r in b["risks"])


def test_demo_markdown_shape():
    md = render_markdown(_demo())
    assert md.startswith("# Fearless Ledger")
    assert "Planned value 166.8" in md and "greedy 148.5" in md and "+12.4%" in md
    assert "### Game 1 — blue · 100% played" in md
    assert "**Kalista** (bot, comfort 9, threat 60%)" in md
    assert "Leftover pool" in md and "Vi 9" in md
    assert "Do not improvise off this page." in md
    assert "## Bans for game 1 — blue" in md
    assert "**Kalista** (bot, spare)" in md and "**Vi** (jungle, spare)" in md
    assert "opponent pick risk this game 30%" in md


def test_js_brief_matches_python():
    if NODE is None:
        return
    b = _demo()
    py_md = render_markdown(b)
    js = (
        "const B=require(process.argv[1]);const D=JSON.parse(require('fs').readFileSync(0,'utf8'));"
        + "const b=B.buildBrief(D.pools,{bestOf:5,pWin:0.5,threats:D.threats,synergies:D.synergies,"
        + "sides:D.sides,sidePrefs:D.side_prefs});"
        + "process.stdout.write(B.renderMarkdown(b));"
    )
    res = subprocess.run(
        [NODE, "-e", js, str(ROOT / "web" / "brief.js")],
        input=json.dumps(D), capture_output=True, text=True, check=False,
    )
    assert res.returncode == 0, res.stderr
    assert res.stdout == py_md, (res.stdout, py_md)


if __name__ == "__main__":
    test_demo_brief_values()
    test_demo_markdown_shape()
    test_js_brief_matches_python()
    print("brief ok")
