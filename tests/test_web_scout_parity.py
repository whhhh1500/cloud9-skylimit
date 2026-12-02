"""Parity: the Web UI's opponent scouting (web/opponents_data.js + web/scout.js) must match
the Python scout (fearless_ledger.scout) run on examples/wiki_history_lcs2026.json since 2026-08-01."""
import json, shutil, subprocess, pathlib
from fearless_ledger.oracles import date_ok
from fearless_ledger.scout import apply_scouting, scouting_payoff
from fearless_ledger.wiki import load_wiki_rows

ROOT = pathlib.Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
SINCE = "2026-08-01"
MUST = ("Team Liquid", "FlyQuest")


def _js_object(name):
    text = (ROOT / "web" / name).read_text()
    return json.loads(text[text.index("{"): text.rindex("}") + 1])


def _python_side():
    team = _js_object("cloud9_data.js")
    rows = json.loads((ROOT / "examples" / "wiki_history_lcs2026.json").read_text())
    blob = load_wiki_rows([r for r in rows if date_ok(str(r.get("DateTime UTC") or ""), SINCE, None)])
    out = {}
    for opp in _js_object("opponents_data.js")["opponents"]:
        tj = apply_scouting(team, blob, opp, us="Cloud9")
        pay = scouting_payoff(tj, sides=team.get("sides") or "alternate")
        out[opp] = {"threats": tj["threats"], "scouting": tj["scouting"], "payoff": pay}
    return out


def _browser_side():
    js = ("globalThis.window=globalThis;const d=process.argv[1];"
          "require(d+'/cloud9_data.js');require(d+'/opponents_data.js');const S=require(d+'/scout.js');"
          "const T=window.CLOUD9_TEAM,O=window.CLOUD9_OPPONENTS.opponents,out={};"
          "for(const [k,o] of Object.entries(O)){"
          "const p=S.payoff(T.pools,T.threats,o.threats,{bestOf:5,pWin:0.5,synergies:T.synergies,"
          "sides:T.sides||'alternate',sidePrefs:T.side_prefs});"
          "out[k]={n:o.n_games,w:o.weight,h2h:o.head_to_head,threats:o.threats,"
          "tailored:p.tailored_value,generic:p.generic_value_vs_opponent,gain:p.gain,changed:p.changed_slots,"
          "moves:S.poolMoves(T.pools,T.threats,o.threats,o.pool_rates)};}"
          "console.log(JSON.stringify(out))")
    res = subprocess.run([NODE, "-e", js, str(ROOT / "web")], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def test_web_scouting_matches_python():
    if NODE is None:  # node not installed: nothing to compare
        return
    py, js = _python_side(), _browser_side()
    assert set(MUST) <= set(js) and set(js) == set(py)
    for opp, b in js.items():
        p = py[opp]
        sc = p["scouting"]
        assert (b["n"], b["w"], b["h2h"]) == (sc["opponent_games"], sc["weight"], sc["head_to_head"]), opp
        assert b["w"] == round(b["n"] / (b["n"] + 8), 3)
        assert b["threats"] == p["threats"], opp  # baked table is exactly the Python tailored threats
        pay = p["payoff"]
        assert abs(b["tailored"] - pay["tailored_value"]) < 1e-6, (opp, b["tailored"], pay["tailored_value"])
        assert abs(b["generic"] - pay["generic_value_vs_opponent"]) < 1e-6, (opp, b["generic"], pay)
        assert abs(b["gain"] - pay["gain"]) < 1e-6, opp
        assert sorted(((c["game"], c["role"], c["generic"], c["tailored"]) for c in b["changed"])) == \
            sorted(((int(c["game"]), c["role"], c["generic"], c["tailored"]) for c in pay["changed_slots"])), opp
        assert [m["champion"] for m in b["moves"]] == [m["champion"] for m in sc["pool_moves"]], opp
        for bm, pm in zip(b["moves"], sc["pool_moves"]):
            assert (bm["general"], bm["vs_opponent"], bm["opponent_rate"]) == \
                (pm["general"], pm["vs_opponent"], pm["opponent_rate"]), (opp, bm, pm)


def test_page_renders_scouting_panel():
    """Run the real page scripts under a tiny DOM stub and read the scouting panel."""
    if NODE is None:
        return
    js = r"""
const fs=require('fs'),vm=require('vm'),path=require('path');const dir=process.argv[1];const els={};
const el=id=>els[id]||(els[id]={id,innerHTML:'',textContent:'',value:'',hidden:false,children:[],appendChild(c){this.children.push(c);}});
const ctx={console,structuredClone,location:{hash:'#opponent=FlyQuest'},localStorage:{getItem:()=>null,setItem(){}},alert(){},
  document:{getElementById:el,addEventListener(){},activeElement:null,createElement:()=>({})}};
ctx.window=ctx;ctx.self=ctx;vm.createContext(ctx);
for(const f of ['planner.js','brief.js','cloud9_data.js','opponents_data.js','scout.js','app.js'])
  vm.runInContext(fs.readFileSync(path.join(dir,f),'utf8'),ctx,{filename:f});
console.log(JSON.stringify({hidden:el('scoutWrap').hidden,scout:el('scout').innerHTML,summary:el('summary').innerHTML,
  selected:el('opponent').value,options:el('opponent').children.map(o=>o.value)}));
"""
    res = subprocess.run([NODE, "-e", js, str(ROOT / "web")], capture_output=True, text=True, check=True)
    d = json.loads(res.stdout)
    py = _python_side()["FlyQuest"]["payoff"]
    assert not d["hidden"] and d["selected"] == "FlyQuest" and set(MUST) <= set(d["options"])
    fmt = lambda x: f"{round(x * 10) / 10:.1f}"
    assert fmt(py["tailored_value"]) in d["scout"] and fmt(py["generic_value_vs_opponent"]) in d["scout"]
    assert "both scored against this opponent" in d["scout"]
    assert f"<b>{len(py['changed_slots'])}</b>" in d["scout"]
    assert fmt(py["tailored_value"]) in d["summary"]  # the main plan is re-solved on the tailored threats


if __name__ == "__main__":
    test_web_scouting_matches_python()
    test_page_renders_scouting_panel()
    print("scout parity ok")
