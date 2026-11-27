// Fearless Ledger planner — browser/Node port of fearless_ledger/planner.py.
// Exact assignment via the Hungarian algorithm (no dependencies).
(function (root) {
  "use strict";
  const ROLES = ["top", "jungle", "mid", "bot", "support"];

  function seriesReach(bestOf, pWin = 0.5, played = 0, score = [0, 0]) {
    const need = Math.floor(bestOf / 2) + 1;
    let states = new Map([[score[0] + "," + score[1], 1.0]]);
    const probs = [];
    for (let g = 1; g <= bestOf; g++) {
      if (g <= played) { probs.push(1.0); continue; }
      let alive = 0;
      for (const [k, p] of states) { const [a, b] = k.split(",").map(Number); if (a < need && b < need) alive += p; }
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

  // Min-cost assignment for an n x m cost matrix with n <= m (e-maxx Hungarian).
  // Returns assignment array a where a[i] = column for row i.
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

  // Max-weight assignment for any rectangular W; returns [[row, col], ...].
  function maxAssign(W) {
    const n = W.length, m = n ? W[0].length : 0;
    if (!n || !m) return [];
    if (n <= m) return hungarianMin(W.map(r => r.map(x => -x))).map((c, i) => [i, c]);
    const T = []; for (let j = 0; j < m; j++) { T.push([]); for (let i = 0; i < n; i++) T[j].push(-W[i][j]); }
    return hungarianMin(T).map((r, j) => [r, j]);
  }

  function planSeries(pools, { bestOf = 5, pWin = 0.5, threats = {}, used = [], startGame = 1, score = [0, 0] } = {}) {
    const usedSet = new Set(used);
    const games = []; for (let g = startGame; g <= bestOf; g++) games.push(g);
    const reach = seriesReach(bestOf, pWin, startGame - 1, score);
    const champSet = new Set();
    for (const r of ROLES) for (const c of Object.keys(pools[r] || {})) if (!usedSet.has(c)) champSet.add(c);
    const champs = [...champSet].sort();
    const slots = []; for (const g of games) for (const r of ROLES) slots.push([g, r]);
    const W = slots.map(([g, r]) => {
      const k = g - startGame;
      return champs.map(c => {
        const v = (pools[r] || {})[c];
        if (v === undefined || v === null) return -1e6;
        const avail = Math.pow(1 - (threats[c] || 0), k + 1);
        return reach[g - 1] * avail * v;
      });
    });
    const plan = {}; for (const g of games) plan[g] = {};
    let total = 0;
    for (const [i, j] of maxAssign(W)) {
      if (j < 0 || W[i][j] <= -1e5) continue;
      const [g, r] = slots[i];
      plan[g][r] = { champion: champs[j], value: pools[r][champs[j]], weight: W[i][j] };
      total += W[i][j];
    }
    const reachMap = {}; reach.forEach((x, i) => reachMap[i + 1] = Math.round(x * 1000) / 1000);
    return { plan, reach: reachMap, expectedValue: Math.round(total * 1000) / 1000 };
  }

  function greedyBaseline(pools, bestOf = 5) {
    const used = new Set(), plan = {};
    for (let g = 1; g <= bestOf; g++) {
      plan[g] = {};
      for (const r of ROLES) {
        let best = null;
        for (const [c, v] of Object.entries(pools[r] || {})) if (!used.has(c) && (!best || v > best[0] || (v === best[0] && c > best[1]))) best = [v, c];
        if (!best) continue;
        used.add(best[1]); plan[g][r] = { champion: best[1], value: best[0] };
      }
    }
    return plan;
  }

  // Expected value of any fixed plan under the same model (used to score greedy).
  function evaluatePlan(plan, pools, { bestOf = 5, pWin = 0.5, threats = {}, startGame = 1, score = [0, 0] } = {}) {
    const reach = seriesReach(bestOf, pWin, startGame - 1, score);
    let total = 0;
    for (const [gs, roles] of Object.entries(plan)) {
      const g = Number(gs), k = g - startGame;
      for (const [r, pick] of Object.entries(roles)) total += reach[g - 1] * Math.pow(1 - (threats[pick.champion] || 0), k + 1) * pools[r][pick.champion];
    }
    return Math.round(total * 1000) / 1000;
  }

  const api = { ROLES, seriesReach, maxAssign, planSeries, greedyBaseline, evaluatePlan };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.FearlessLedger = api;
})(typeof self !== "undefined" ? self : this);
