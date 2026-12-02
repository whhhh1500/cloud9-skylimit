// Fearless Ledger planner — browser/Node port of fearless_ledger/planner.py.
// Exact assignment via a port of scipy's shortest-augmenting-path LSAP; mid-jungle and bot-support
// pairs are enumerated so synergy bonuses enter the objective. Optional
// blue/red sides change availability (ban-only on blue) and add first-pick
// / counter-pick bonuses. No dependencies.
(function (root) {
  "use strict";
  const ROLES = ["top", "jungle", "mid", "bot", "support"];
  const PAIR_GROUPS = [["mid", "jungle"], ["bot", "support"]];
  const ENUM_CAP = 2000000;
  const BAN_SHARE = 0.5;

  function seriesReach(bestOf, pWin, played, score) {
    if (pWin === undefined) pWin = 0.5;
    if (played === undefined) played = 0;
    if (!score) score = [0, 0];
    const need = Math.floor(bestOf / 2) + 1;
    let states = new Map([[score[0] + "," + score[1], 1.0]]);
    const probs = [];
    for (let g = 1; g <= bestOf; g++) {
      if (g <= played) { probs.push(1.0); continue; }
      let alive = 0;
      for (const [k, p] of states) {
        const [a, b] = k.split(",").map(Number);
        if (a < need && b < need) alive += p;
      }
      probs.push(alive);
      const nxt = new Map();
      const add = (k, p) => nxt.set(k, (nxt.get(k) || 0) + p);
      for (const [k, p] of states) {
        const [a, b] = k.split(",").map(Number);
        if (a >= need || b >= need) { add(k, p); continue; }
        add((a + 1) + "," + b, p * pWin);
        add(a + "," + (b + 1), p * (1 - pWin));
      }
      states = nxt;
    }
    return probs;
  }

  // Rectangular linear assignment (minimise), a line-by-line port of the
  // shortest-augmenting-path solver behind scipy.optimize.linear_sum_assignment
  // (Crouse 2016), including its tie-breaking, so exact ties (e.g. two
  // uncontested champions with the same comfort) resolve the same way as in
  // Python. Returns [[row, col], ...] sorted by row.
  function lsap(costIn) {
    let nr = costIn.length, nc = nr ? costIn[0].length : 0;
    if (!nr || !nc) return [];
    const transpose = nc < nr;
    let cost;
    if (transpose) {
      cost = new Float64Array(nr * nc);
      for (let i = 0; i < nr; i++) for (let j = 0; j < nc; j++) cost[j * nr + i] = costIn[i][j];
      const t = nr; nr = nc; nc = t;
    } else {
      cost = new Float64Array(nr * nc);
      for (let i = 0; i < nr; i++) for (let j = 0; j < nc; j++) cost[i * nc + j] = costIn[i][j];
    }
    const u = new Float64Array(nr), v = new Float64Array(nc), spc = new Float64Array(nc);
    const path = new Int32Array(nc).fill(-1), col4row = new Int32Array(nr).fill(-1), row4col = new Int32Array(nc).fill(-1);
    const SR = new Uint8Array(nr), SC = new Uint8Array(nc), remaining = new Int32Array(nc);
    for (let curRow = 0; curRow < nr; curRow++) {
      let minVal = 0, numRemaining = nc, i = curRow, sink = -1;
      for (let it = 0; it < nc; it++) remaining[it] = nc - it - 1;
      SR.fill(0); SC.fill(0); spc.fill(Infinity);
      while (sink === -1) {
        let index = -1, lowest = Infinity;
        SR[i] = 1;
        for (let it = 0; it < numRemaining; it++) {
          const j = remaining[it];
          const r = minVal + cost[i * nc + j] - u[i] - v[j];
          if (r < spc[j]) { path[j] = i; spc[j] = r; }
          if (spc[j] < lowest || (spc[j] === lowest && row4col[j] === -1)) { lowest = spc[j]; index = it; }
        }
        minVal = lowest;
        if (minVal === Infinity) return [];  // infeasible (not reachable with finite costs)
        const j = remaining[index];
        if (row4col[j] === -1) sink = j; else i = row4col[j];
        SC[j] = 1;
        remaining[index] = remaining[--numRemaining];
      }
      u[curRow] += minVal;
      for (let r = 0; r < nr; r++) if (SR[r] && r !== curRow) u[r] += minVal - spc[col4row[r]];
      for (let c = 0; c < nc; c++) if (SC[c]) v[c] -= minVal - spc[c];
      let j = sink;
      for (;;) {
        const r = path[j];
        row4col[j] = r;
        const t = col4row[r]; col4row[r] = j; j = t;
        if (r === curRow) break;
      }
    }
    const out = [];
    if (transpose) {
      // rows of the transposed problem are original columns; sort by original row
      for (let c = 0; c < nr; c++) out.push([col4row[c], c]);
      out.sort((x, y) => x[0] - y[0]);
    } else {
      for (let r = 0; r < nr; r++) out.push([r, col4row[r]]);
    }
    return out;
  }

  function maxAssign(W) {
    const n = W.length, m = n ? W[0].length : 0;
    if (!n || !m) return [];
    return lsap(W.map(r => r.map(x => -x)));
  }

  function parseSynergies(raw) {
    const out = {};
    if (!raw) return out;
    for (const [key, pairs] of Object.entries(raw)) {
      const parts = String(key).replace("–", "+").replace("-", "+").split("+");
      const rk = parts[0].trim() + "+" + parts[1].trim();
      const table = {};
      for (const [ck, bonus] of Object.entries(pairs || {})) {
        table[String(ck).replace("–", "+")] = +bonus;
      }
      out[rk] = table;
    }
    return out;
  }

  function resolveSides(sides, bestOf) {
    if (sides === undefined || sides === null || sides === false || sides === "") return null;
    if (sides === true || (typeof sides === "string" && ["alternate", "alt", "blue-first", "blue_first"].indexOf(sides.toLowerCase()) >= 0)) {
      return Array.from({ length: bestOf }, (_, i) => i % 2 === 0 ? "blue" : "red");
    }
    if (typeof sides === "string" && ["red-first", "red_first"].indexOf(sides.toLowerCase()) >= 0) {
      return Array.from({ length: bestOf }, (_, i) => i % 2 === 0 ? "red" : "blue");
    }
    const out = Array.from(sides).map(s => String(s).trim().toLowerCase());
    if (out.length < bestOf) throw new Error("sides has " + out.length + " entries, need " + bestOf);
    return out.slice(0, bestOf);
  }

  function sideOf(sides, g) {
    if (!sides) return null;
    const i = g - 1;
    return i >= 0 && i < sides.length ? sides[i] : null;
  }

  function sideBonus(sidePrefs, c, side) {
    if (!sidePrefs || !side) return 0;
    const table = sidePrefs[side === "blue" ? "first_pick" : "counter"] || {};
    return +(table[c] || 0);
  }

  function avail(threats, c, k, side, banShare) {
    if (banShare === undefined) banShare = BAN_SHARE;
    let t = +(threats[c] || 0);
    if (t < 0) t = 0; if (t > 0.95) t = 0.95;
    const p = side === "blue" ? t * banShare : t;
    return Math.pow(1 - p, k + 1);
  }

  function npr(n, k) {
    if (k < 0 || k > n) return 0;
    let p = 1; for (let i = 0; i < k; i++) p *= n - i; return p;
  }

  function pickPerms(arr, k) {
    if (k === 0) return [[]];
    if (k > arr.length) return [];
    const out = [];
    function rec(used, acc) {
      if (acc.length === k) { out.push(acc.slice()); return; }
      for (let i = 0; i < arr.length; i++) if (!used[i]) {
        used[i] = true; acc.push(arr[i]); rec(used, acc); acc.pop(); used[i] = false;
      }
    }
    rec(new Array(arr.length).fill(false), []);
    return out;
  }

  function slotWeight(reach, threats, pools, g, startGame, role, c, sides, sidePrefs, banShare) {
    const k = g - startGame;
    const side = sideOf(sides, g);
    const val = pools[role][c] + sideBonus(sidePrefs, c, side);
    return reach[g - 1] * avail(threats, c, k, side, banShare) * val;
  }

  function soloAssign(role, pools, games, reach, startGame, threats, used, sides, sidePrefs, banShare) {
    const champs = Object.keys(pools[role] || {}).filter(c => !used.has(c)).sort();
    if (!games.length || !champs.length) return { plan: {}, total: 0 };
    const W = games.map(g => champs.map(c => slotWeight(reach, threats, pools, g, startGame, role, c, sides, sidePrefs, banShare)));
    const plan = {}, total = { v: 0 };
    for (const [i, j] of maxAssign(W)) {
      if (j < 0 || W[i][j] <= -1e5) continue;
      const g = games[i];
      plan[g] = {}; plan[g][role] = { champion: champs[j], value: pools[role][champs[j]], weight: W[i][j] };
      total.v += W[i][j];
    }
    return { plan, total: total.v };
  }

  function pairAssign(r1, r2, pools, games, reach, startGame, threats, used, bonusMap, sides, sidePrefs, banShare) {
    const c1s = Object.keys(pools[r1] || {}).filter(c => !used.has(c));
    const c2s = Object.keys(pools[r2] || {}).filter(c => !used.has(c));
    const G = games.length;
    if (!G) return { plan: {}, total: 0 };
    const w = (g, c, role) => slotWeight(reach, threats, pools, g, startGame, role, c, sides, sidePrefs, banShare);
    const b = (g, a, bb) => {
      if (!bonusMap) return 0;
      const k = g - startGame;
      const side = sideOf(sides, g);
      return reach[g - 1] * avail(threats, a, k, side, banShare) * avail(threats, bb, k, side, banShare) * (bonusMap[a + "+" + bb] || 0);
    };
    if (!bonusMap || !Object.keys(bonusMap).length) {
      const a1 = soloAssign(r1, pools, games, reach, startGame, threats, used, sides, sidePrefs, banShare);
      const a2 = soloAssign(r2, pools, games, reach, startGame, threats, used, sides, sidePrefs, banShare);
      const plan = {};
      for (const g of games) plan[g] = Object.assign({}, a1.plan[g], a2.plan[g]);
      return { plan, total: a1.total + a2.total };
    }
    const k1 = Math.min(G, c1s.length), k2 = Math.min(G, c2s.length);
    if (npr(c1s.length, k1) * Math.max(1, npr(c2s.length, k2)) <= ENUM_CAP) {
      let best = -1e18, bestA = null, bestB = null;
      const p1s = pickPerms(c1s, k1), p2s = pickPerms(c2s, k2);
      for (const p1 of p1s) for (const p2 of p2s) {
        let tot = 0;
        for (let i = 0; i < G; i++) {
          const g = games[i];
          if (i < p1.length) tot += w(g, p1[i], r1);
          if (i < p2.length) tot += w(g, p2[i], r2);
          if (i < p1.length && i < p2.length) tot += b(g, p1[i], p2[i]);
        }
        if (tot > best) { best = tot; bestA = p1; bestB = p2; }
      }
      const plan = {};
      for (let i = 0; i < G; i++) {
        const g = games[i]; plan[g] = {};
        if (bestA && i < bestA.length) plan[g][r1] = { champion: bestA[i], value: pools[r1][bestA[i]], weight: w(g, bestA[i], r1) };
        if (bestB && i < bestB.length) plan[g][r2] = { champion: bestB[i], value: pools[r2][bestB[i]], weight: w(g, bestB[i], r2) };
      }
      return { plan, total: best > -1e17 ? best : 0 };
    }
    const a1 = soloAssign(r1, pools, games, reach, startGame, threats, used, sides, sidePrefs, banShare);
    const a2 = soloAssign(r2, pools, games, reach, startGame, threats, used, sides, sidePrefs, banShare);
    const plan = {};
    for (const g of games) plan[g] = Object.assign({}, a1.plan[g], a2.plan[g]);
    const score = () => {
      let tot = 0;
      for (const g of games) {
        const p = plan[g];
        if (p[r1]) tot += w(g, p[r1].champion, r1);
        if (p[r2]) tot += w(g, p[r2].champion, r2);
        if (p[r1] && p[r2]) tot += b(g, p[r1].champion, p[r2].champion);
      }
      return tot;
    };
    let cur = score(), improved = true;
    while (improved) {
      improved = false;
      for (let i = 0; i < G; i++) for (let j = i + 1; j < G; j++) {
        const g = games[i], h = games[j];
        if (!plan[g][r1] || !plan[h][r1]) continue;
        const tmp = plan[g][r1]; plan[g][r1] = plan[h][r1]; plan[h][r1] = tmp;
        const nxt = score();
        if (nxt > cur + 1e-9) { cur = nxt; improved = true; }
        else { const tmp2 = plan[g][r1]; plan[g][r1] = plan[h][r1]; plan[h][r1] = tmp2; }
      }
    }
    return { plan, total: cur };
  }

  function planSeries(pools, opts) {
    opts = opts || {};
    const bestOf = opts.bestOf || 5, pWin = opts.pWin == null ? 0.5 : opts.pWin;
    const threats = opts.threats || {}, used = new Set(opts.used || []);
    const startGame = opts.startGame || 1, score = opts.score || [0, 0];
    const syn = parseSynergies(opts.synergies);
    const sides = resolveSides(opts.sides, bestOf);
    const sidePrefs = opts.sidePrefs || opts.side_prefs || null;
    const banShare = opts.banShare == null ? BAN_SHARE : opts.banShare;
    const games = []; for (let g = startGame; g <= bestOf; g++) games.push(g);
    const reach = seriesReach(bestOf, pWin, startGame - 1, score);
    const plan = {}; for (const g of games) plan[g] = {};
    let total = 0;
    const top = soloAssign("top", pools, games, reach, startGame, threats, used, sides, sidePrefs, banShare);
    for (const g of games) Object.assign(plan[g], top.plan[g]);
    total += top.total;
    const hits = [];
    for (const [r1, r2] of PAIR_GROUPS) {
      const part = pairAssign(r1, r2, pools, games, reach, startGame, threats, used, syn[r1 + "+" + r2], sides, sidePrefs, banShare);
      for (const g of games) Object.assign(plan[g], part.plan[g]);
      total += part.total;
    }
    for (const g of games) {
      for (const [r1, r2] of PAIR_GROUPS) {
        if (plan[g][r1] && plan[g][r2]) {
          const table = syn[r1 + "+" + r2] || {};
          const key = plan[g][r1].champion + "+" + plan[g][r2].champion;
          const bonus = table[key] || 0;
          if (bonus) hits.push({ game: g, roles: r1 + "+" + r2, pair: key, bonus: bonus });
        }
      }
    }
    const reachMap = {}; reach.forEach((x, i) => reachMap[i + 1] = Math.round(x * 1000) / 1000);
    const sideMap = sides ? {} : null;
    if (sides) for (let g = 1; g <= bestOf; g++) sideMap[g] = sides[g - 1];
    return { plan, reach: reachMap, expectedValue: Math.round(total * 1000) / 1000, synergies: hits, sides: sideMap };
  }

  function greedyBaseline(pools, bestOf) {
    if (bestOf === undefined) bestOf = 5;
    const used = new Set(), plan = {};
    for (let g = 1; g <= bestOf; g++) {
      plan[g] = {};
      for (const r of ROLES) {
        let best = null;
        for (const [c, v] of Object.entries(pools[r] || {})) {
          if (!used.has(c) && (!best || v > best[0] || (v === best[0] && c > best[1]))) best = [v, c];
        }
        if (!best) continue;
        used.add(best[1]); plan[g][r] = { champion: best[1], value: best[0] };
      }
    }
    return plan;
  }

  function evaluatePlan(plan, pools, opts) {
    opts = opts || {};
    const bestOf = opts.bestOf || 5, pWin = opts.pWin == null ? 0.5 : opts.pWin;
    const threats = opts.threats || {}, startGame = opts.startGame || 1, score = opts.score || [0, 0];
    const syn = parseSynergies(opts.synergies);
    const sides = resolveSides(opts.sides, bestOf);
    const sidePrefs = opts.sidePrefs || opts.side_prefs || null;
    const banShare = opts.banShare == null ? BAN_SHARE : opts.banShare;
    const reach = seriesReach(bestOf, pWin, startGame - 1, score);
    let total = 0;
    for (const [gs, roles] of Object.entries(plan)) {
      const g = Number(gs), k = g - startGame;
      const side = sideOf(sides, g);
      for (const [r, pick] of Object.entries(roles)) {
        const c = pick.champion;
        const val = pools[r][c] + sideBonus(sidePrefs, c, side);
        total += reach[g - 1] * avail(threats, c, k, side, banShare) * val;
      }
      for (const [r1, r2] of PAIR_GROUPS) {
        if (roles[r1] && roles[r2]) {
          const bonus = (syn[r1 + "+" + r2] || {})[roles[r1].champion + "+" + roles[r2].champion] || 0;
          if (bonus) total += reach[g - 1] * avail(threats, roles[r1].champion, k, side, banShare) * avail(threats, roles[r2].champion, k, side, banShare) * bonus;
        }
      }
    }
    return Math.round(total * 1000) / 1000;
  }


  const SPARE_BAN_WEIGHT = 0.4;

  function formatG(x) {
    const n = Number(x);
    if (Number.isInteger(n)) return String(n);
    return String(parseFloat(n.toPrecision(15)));
  }
  function pctInt(p) { return String(Math.round(Number(p) * 100)) + "%"; }

  function pOpponentPick(threat, side, banShare) {
    if (banShare === undefined) banShare = BAN_SHARE;
    const t = Math.min(Math.max(+(threat || 0), 0), 0.95);
    if (side === "red") return t;
    return t * (1 - banShare);
  }

  function suggestBans(pools, opts) {
    opts = opts || {};
    const threats = opts.threats || {};
    const used = new Set(opts.used || []);
    const startGame = opts.startGame || 1;
    const bestOf = opts.bestOf || 5;
    const nBans = opts.nBans == null ? 5 : opts.nBans;
    const banShare = opts.banShare == null ? BAN_SHARE : opts.banShare;
    const sidePrefs = opts.sidePrefs || opts.side_prefs || null;
    const result = opts.result || planSeries(pools, opts);
    const plan = result.plan || {};
    const reach = result.reach || {};
    let sideMap = result.sides || null;
    if (!sideMap) {
      const resolved = resolveSides(opts.sides, bestOf);
      sideMap = {};
      if (resolved) for (let g = 1; g <= bestOf; g++) sideMap[g] = resolved[g - 1];
    }
    const nextSide = sideMap[startGame] || null;
    const now = new Set();
    const later = [];
    for (const [gs, row] of Object.entries(plan)) {
      const g = +gs;
      for (const [role, pick] of Object.entries(row || {})) {
        const c = pick.champion, v = +pick.value;
        if (g === startGame) now.add(c);
        else if (g > startGame) later.push([c, role, g, v]);
      }
    }
    const laterSet = new Set(later.map(x => x[0]));
    function pPick(c) { return pOpponentPick(threats[c] || 0, nextSide, banShare); }
    const cands = [];
    for (const [c, role, g, v] of later) {
      if (used.has(c) || now.has(c)) continue;
      const pp = pPick(c);
      if (pp <= 0) continue;
      const sideH = sideMap[g] || null;
      const val = v + sideBonus(sidePrefs, c, sideH);
      const rch = +(reach[g] != null ? reach[g] : 1);
      const sc = pp * rch * val;
      const t = +(threats[c] || 0);
      cands.push({
        champion: c, role: role, kind: "protect", game: g, value: v,
        threat: Math.round(t * 1000) / 1000,
        p_pick: Math.round(pp * 1000) / 1000,
        score: Math.round(sc * 1000) / 1000,
        reason: "hold for G" + g + " " + role + "; threat " + pctInt(t) + "; opponent pick risk this game " + pctInt(pp)
      });
    }
    for (const [role, champs] of Object.entries(pools || {})) {
      for (const [c, v] of Object.entries(champs || {})) {
        if (used.has(c) || now.has(c) || laterSet.has(c)) continue;
        const pp = pPick(c);
        if (pp <= 0) continue;
        const t = +(threats[c] || 0);
        const sc = pp * (+v) * SPARE_BAN_WEIGHT;
        cands.push({
          champion: c, role: role, kind: "spare", game: null, value: +v,
          threat: Math.round(t * 1000) / 1000,
          p_pick: Math.round(pp * 1000) / 1000,
          score: Math.round(sc * 1000) / 1000,
          reason: "spare " + role + " comfort " + formatG(+v) + "; threat " + pctInt(t) + "; opponent pick risk this game " + pctInt(pp)
        });
      }
    }
    cands.sort((a, b) => b.score - a.score || b.threat - a.threat || (a.champion < b.champion ? -1 : 1));
    const out = [], seen = new Set();
    for (const row of cands) {
      if (seen.has(row.champion) || row.score <= 0) continue;
      seen.add(row.champion);
      out.push(row);
      if (out.length >= nBans) break;
    }
    return out;
  }

  const api = { ROLES, PAIR_GROUPS, BAN_SHARE, SPARE_BAN_WEIGHT, seriesReach, maxAssign, planSeries, greedyBaseline, evaluatePlan, parseSynergies, resolveSides, suggestBans };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.FearlessLedger = api;
})(typeof self !== "undefined" ? self : this);
