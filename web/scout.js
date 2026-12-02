// Fearless Ledger opponent scouting — browser/Node port of the payoff half of
// fearless_ledger/scout.py. The tailored threat tables themselves are baked
// offline by scripts/bake_opponents.py (web/opponents_data.js); this file turns
// one of them into the "tailored vs generic plan, both scored against this
// opponent" comparison, the changed slots and the pool champions that moved.
(function (root) {
  "use strict";
  const FL = (typeof module !== "undefined" && module.exports) ? require("./planner.js") : root.FearlessLedger;
  const MOVE_MIN = 0.05;

  // Same rule as apply_scouting(): pool champions whose threat moved by >= 0.05.
  function poolMoves(pools, general, tailored, rates) {
    const champs = new Set();
    for (const p of Object.values(pools || {})) for (const c of Object.keys(p)) champs.add(c);
    const moves = [];
    for (const c of champs) {
      const before = Number(general[c] || 0), after = Number(tailored[c] || 0);
      if (Math.abs(after - before) >= MOVE_MIN) {
        moves.push({ champion: c, general: Math.round(before * 1000) / 1000, vs_opponent: after,
                     opponent_rate: Number((rates || {})[c] || 0) });
      }
    }
    moves.sort((a, b) => Math.abs(b.vs_opponent - b.general) - Math.abs(a.vs_opponent - a.general)
                         || (a.champion < b.champion ? -1 : a.champion > b.champion ? 1 : 0));
    return moves;
  }

  // Same as scouting_payoff(): plan once with the general threats, once with the
  // tailored threats, and score the generic plan against the tailored threats.
  // opts are planner options (bestOf, pWin, used, startGame, score, synergies,
  // sides, sidePrefs); opts.threats is ignored.
  function payoff(pools, general, tailored, opts) {
    const base = Object.assign({}, opts || {});
    const generic = FL.planSeries(pools, Object.assign({}, base, { threats: general }));
    const tail = FL.planSeries(pools, Object.assign({}, base, { threats: tailored }));
    const gv = FL.evaluatePlan(generic.plan, pools, Object.assign({}, base, { threats: tailored }));
    const changed = [];
    for (const g of Object.keys(tail.plan)) {
      for (const r of FL.ROLES) {
        const p = tail.plan[g][r];
        if (!p) continue;
        const old = (generic.plan[g] || {})[r];
        if (!old || old.champion !== p.champion) {
          changed.push({ game: Number(g), role: r, generic: old ? old.champion : null, tailored: p.champion });
        }
      }
    }
    return { tailored_value: tail.expectedValue, generic_value_vs_opponent: gv,
             gain: Math.round((tail.expectedValue - gv) * 1000) / 1000,
             changed_slots: changed, tailored_plan: tail, generic_plan: generic };
  }

  const api = { MOVE_MIN, poolMoves, payoff };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.FearlessScout = api;
})(typeof self !== "undefined" ? self : this);
