"""Parity: the browser planner (web/planner.js) must match the Python solver."""
import json, random, shutil, subprocess, pathlib
from fearless_ledger.planner import plan_series, ROLES

ROOT = pathlib.Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


def _instances(n=40, seed=7):
    rng = random.Random(seed)
    names = [f"C{i}" for i in range(40)]
    out = []
    for _ in range(n):
        pools = {}
        for r in ROLES:
            pools[r] = {c: rng.randint(3, 10) for c in rng.sample(names, rng.randint(3, 8))}
        threats = {c: round(rng.random() * 0.7, 2) for c in rng.sample(names, 8)}
        bo = rng.choice([3, 5])
        start = rng.randint(1, bo)
        used = rng.sample(names, rng.randint(0, 10))
        need = bo // 2 + 1
        a = rng.randint(0, min(need - 1, start - 1)); b = min(start - 1 - a, need - 1)
        syn = {}
        if rng.random() < 0.5:
            mids, jngs = list(pools["mid"]), list(pools["jungle"])
            bots, sups = list(pools["bot"]), list(pools["support"])
            mj, bd = {}, {}
            for _i in range(3):
                mj[mids[rng.randrange(len(mids))] + "+" + jngs[rng.randrange(len(jngs))]] = rng.randint(1, 3)
                bd[bots[rng.randrange(len(bots))] + "+" + sups[rng.randrange(len(sups))]] = rng.randint(1, 3)
            syn = {"mid+jungle": mj, "bot+support": bd}
        sides = None
        prefs = None
        if rng.random() < 0.6:
            sides = rng.choice(["alternate", "red-first"])
            prefs = {"first_pick": {c: rng.randint(1, 2) for c in rng.sample(names, 4)},
                     "counter": {c: rng.randint(1, 2) for c in rng.sample(names, 4)}}
        out.append(dict(pools=pools, threats=threats, bestOf=bo, pWin=round(rng.uniform(0.3, 0.7), 2),
                        used=used, startGame=start, score=[a, b], synergies=syn,
                        sides=sides, sidePrefs=prefs, side_prefs=prefs))
    return out


def test_js_matches_python():
    if NODE is None:  # node not installed: nothing to compare
        return
    cases = _instances()
    js = ("const P=require(process.argv[1]);const cs=JSON.parse(require('fs').readFileSync(0,'utf8'));"
          "console.log(JSON.stringify(cs.map(c=>P.planSeries(c.pools,c).expectedValue)))")
    res = subprocess.run([NODE, "-e", js, str(ROOT / "web" / "planner.js")], input=json.dumps(cases),
                         capture_output=True, text=True, check=True)
    js_vals = json.loads(res.stdout)
    for c, jv in zip(cases, js_vals):
        pv = plan_series(c["pools"], c["bestOf"], c["pWin"], c["threats"], set(c["used"]),
                         c["startGame"], tuple(c["score"]), c.get("synergies"),
                         sides=c.get("sides"), side_prefs=c.get("side_prefs"))["expected_value"]
        assert abs(pv - jv) < 1e-2, (pv, jv, c.get("synergies"), c.get("sides"))


if __name__ == "__main__":
    test_js_matches_python()
    print("parity ok")
