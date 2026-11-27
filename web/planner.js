// Fearless Ledger planner — browser/Node port of fearless_ledger/planner.py.
// Exact assignment via the Hungarian algorithm; mid-jungle and bot-support
// pairs are enumerated so synergy bonuses enter the objective. No dependencies.
(function (root) {
  "use strict";
  const ROLES = ["top", "jungle", "mid", "bot", "support"];
  const PAIR_GROUPS = [["mid", "jungle"], ["bot", "support"]];
  const ENUM_CAP = 2000000;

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

  function hungarianMin(cost) {
    const n = cost.length, m = cost[0].length;
    const INF = Infinity;
    const u = new Array(n + 1).fill(0), v = new Array(m + 1).fill(0);
    const p = new Array(m + 1).fill(0), way = new Array(m + 1).fill(0);
    for (let i = 1; i <= n; i++) {
      p[0] = i; let j0 = 0;
      const minv = new Array(m + 1).fill(INF), used = new Array(m + 1).fill(false);
      do {
        used[j0] = true;
        const i0 = p[j0]; let delta = INF, j1 = 0;
        for (let j = 1; j <= m; j++) if (!used[j]) {
          const cur = cost[i0 - 1][j - 1] - u[i0] - v[j];
          if (cur < minv[j]) { minv[j] = cur; way[j] = j0; }
          if (minv[j] < delta) { delta = minv[j]; j1 = j; }
        }
        for (let j = 0; j <= m; j++) {
          if (used[j]) { u[p[j]] += delta; v[j] -= delta; } else minv[j] -= delta;
        }
        j0 = j1;
      } while (p[j0] !== 0);
      do { const j1 = way[j0]; p[j0] = p[j1]; j0 = j1; } while (j0);
    }
    const a = new Array(n).fill(-1);
    for (let j = 1; j <= m; j++) if (p[j]) a[p[j] - 1] = j - 1;
    return a;
  }

  function maxAssign(W) {
    const n = W.length, m = n ? W[0].length : 0;
    if (!n || !m) return [];
    if (n <= m) return hungarianMin(W.map(r => r.map(x => -x))).map((c, i) => [i, c]);
    const T = []; for (let j = 0; j < m; j++) { T.push([]); for (let i = 0; i < n; i++) T[j].push(-W[i][j]); }
    return hungarianMin(T).map((r, j) => [r, j]);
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

  function avail(threats, c, k) { return Math.pow(1 - (threats[c] || 0), k + 1); }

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

  function soloAssign(role, pools, games, reach, startGame, threats, used) {
    const champs = Object.keys(pools[role] || {}).filter(c => !used.has(c)).sort();
    if (!games.length || !champs.length) return { plan: {}, total: 0 };
    const W = games.map(g => {
      const k = g - startGame;
      return champs.map(c => reach[g - 1] * avail(threats, c, k) * pools[role][c]);
    });
    const plan = {}, total = { v: 0 };
    for (const [i, j] of maxAssign(W)) {
      if (j < 0 || W[i][j] <= -1e5) continue;
      const g = games[i];
      plan[g] = {}; plan[g][role] = { champion: champs[j], value: pools[role][champs[j]], weight: W[i][j] };
      total.v += W[i][j];
    }
    return { plan, total: total.v };
  }

  function pairAssign(r1, r2, pools, games, reach, startGame, threats, used, bonusMap) {
    const c1s = Object.keys(pools[r1] || {}).filter(c => !used.has(c));
    const c2s = Object.keys(pools[r2] || {}).filter(c => !used.has(c));
    const G = games.length;
    if (!G) return { plan: {}, total: 0 };
    const w = (g, c, role) => reach[g - 1] * avail(threats, c, g - startGame) * pools[role][c];
    const b = (g, a, bb) => {
      if (!bonusMap) return 0;
      const k = g - startGame;
      return reach[g - 1] * avail(threats, a, k) * avail(threats, bb, k) * (bonusMap[a + "+" + bb] || 0);
    };
    if (!bonusMap || !Object.keys(bonusMap).length) {
      const a1 = soloAssign(r1, pools, games, reach, startGame, threats, used);
      const a2 = soloAssign(r2, pools, games, reach, startGame, threats, used);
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
    const a1 = soloAssign(r1, pools, games, reach, startGame, threats, used);
    const a2 = soloAssign(r2, pools, games, reach, startGame, threats, used);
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
    const games = []; for (let g = startGame; g <= bestOf; g++) games.push(g);
    const reach = seriesReach(bestOf, pWin, startGame - 1, score);
    const plan = {}; for (const g of games) plan[g] = {};
    let total = 0;
    const top = soloAssign("top", pools, games, reach, startGame, threats, used);
    for (const g of games) Object.assign(plan[g], top.plan[g]);
    total += top.total;
    const hits = [];
    for (const [r1, r2] of PAIR_GROUPS) {
      const part = pairAssign(r1, r2, pools, games, reach, startGame, threats, used, syn[r1 + "+" + r2]);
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
    return { plan, reach: reachMap, expectedValue: Math.round(total * 1000) / 1000, synergies: hits };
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
    const reach = seriesReach(bestOf, pWin, startGame - 1, score);
    let total = 0;
    for (const [gs, roles] of Object.entries(plan)) {
      const g = Number(gs), k = g - startGame;
      for (const [r, pick] of Object.entries(roles)) {
        const c = pick.champion;
        total += reach[g - 1] * avail(threats, c, k) * pools[r][c];
      }
      for (const [r1, r2] of PAIR_GROUPS) {
        if (roles[r1] && roles[r2]) {
          const bonus = (syn[r1 + "+" + r2] || {})[roles[r1].champion + "+" + roles[r2].champion] || 0;
          if (bonus) total += reach[g - 1] * avail(threats, roles[r1].champion, k) * avail(threats, roles[r2].champion, k) * bonus;
        }
      }
    }
    return Math.round(total * 1000) / 1000;
  }

  const api = { ROLES, PAIR_GROUPS, seriesReach, maxAssign, planSeries, greedyBaseline, evaluatePlan, parseSynergies };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.FearlessLedger = api;
})(typeof self !== "undefined" ? self : this);
