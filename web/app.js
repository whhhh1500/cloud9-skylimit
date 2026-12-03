// Fearless Ledger web UI. No build step, no network: open index.html.
(function () {
  "use strict";
  const FL = window.FearlessLedger, FB = window.FearlessBrief, FS = window.FearlessScout, ROLES = FL.ROLES;
  const OPP = (window.CLOUD9_OPPONENTS && window.CLOUD9_OPPONENTS.opponents) || {};
  const DEMO = {
    pools: {
      top: { Aatrox: 9, Rumble: 8, Gnar: 7, Ksante: 7, Renekton: 6, Jax: 5, Sion: 5 },
      jungle: { Vi: 9, "Xin Zhao": 8, Sejuani: 7, Maokai: 7, Wukong: 6, "Lee Sin": 6 },
      mid: { Azir: 9, Orianna: 9, Taliyah: 7, Sylas: 7, Ahri: 6, Galio: 6 },
      bot: { Kalista: 9, Varus: 8, Ezreal: 7, Xayah: 7, Jinx: 6, Ashe: 6 },
      support: { Rell: 9, Rakan: 8, Nautilus: 7, Braum: 6, Alistar: 6, Leona: 5 }
    },
    threats: { Azir: 0.5, Kalista: 0.6, Vi: 0.3, Rumble: 0.4, Rell: 0.3 },
    synergies: {
      "mid+jungle": { "Azir+Xin Zhao": 3, "Orianna+Sejuani": 2.5, "Taliyah+Sejuani": 2.5, "Sylas+Vi": 2, "Ahri+Wukong": 2, "Galio+Maokai": 1.5 },
      "bot+support": { "Kalista+Rakan": 3, "Xayah+Rakan": 3, "Varus+Rell": 2, "Jinx+Nautilus": 2, "Ashe+Braum": 2, "Ezreal+Rakan": 1.5 }
    },
    sides: "alternate",
    side_prefs: {
      first_pick: { Azir: 1.5, Orianna: 1.0, Kalista: 1.5, Rumble: 1.0, Vi: 0.5 },
      counter: { Jax: 2.0, Ezreal: 1.5, Sylas: 1.5, "Lee Sin": 1.0 }
    }
  };
  const KEY = "fearless-ledger-v3";
  const $ = id => document.getElementById(id);
  let S = load() || fresh(DEMO);

  function fresh(d, source) {
    return { pools: structuredClone(d.pools), threats: structuredClone(d.threats || {}),
             synergies: structuredClone(d.synergies || {}),
             sides: d.sides || "alternate",
             side_prefs: structuredClone(d.side_prefs || { first_pick: {}, counter: {} }),
             bestOf: 5, pWin: 0.5, score: [0, 0], burned: [],
             source: source || d.source || "demo" };
  }
  const pct = x => Math.round(Number(x) * 100) + "%";
  const short = name => String(name).replace(/\s*\(.*\)\s*$/, "");

  function cloud9Base() {
    const T = window.CLOUD9_TEAM;
    if (!T || !T.pools) return null;
    return { pools: T.pools, threats: T.threats, synergies: T.synergies, sides: T.sides || "alternate",
             side_prefs: T.side_prefs || { first_pick: {}, counter: {} } };
  }

  // Replace the threats with the opponent-tailored table (Cloud9 pools only)
  // and keep the general list so the payoff can be compared.
  function chooseOpponent(name) {
    const base = cloud9Base();
    if (!name) {
      if (S.opponent) { S.threats = structuredClone(S.general_threats || S.threats); }
      S.opponent = null; S.general_threats = null; render(); return;
    }
    const o = OPP[name];
    if (!o || !base) return;
    if (S.source !== "cloud9") S = fresh(base, "cloud9");
    S.general_threats = structuredClone(base.threats);
    S.threats = structuredClone(o.threats);
    S.opponent = name;
    render();
  }

  function renderScout(o) {
    const wrap = $("scoutWrap");
    if (!wrap) return;
    const opp = S.opponent && OPP[S.opponent];
    if ($("opponent")) $("opponent").value = opp ? S.opponent : "";
    if (!opp || !FS || seriesOver()) { wrap.hidden = true; return; }
    wrap.hidden = false;
    const W = window.CLOUD9_OPPONENTS, name = short(S.opponent);
    const pay = FS.payoff(S.pools, S.general_threats || {}, S.threats, o);
    const moves = FS.poolMoves(S.pools, S.general_threats || {}, S.threats, opp.pool_rates);
    const gain = pay.gain, sign = gain >= 0 ? "+" : "";
    const fresh0 = o.startGame === 1 && !S.burned.length;
    let h = '<p class="hint">' + esc(name) + ": " + opp.n_games + " of their games " + esc(W.window) + " (" +
      opp.head_to_head + " vs Cloud9), weight w = " + opp.weight + " on their own pick-or-ban rate, " +
      (Math.round((1 - opp.weight) * 1000) / 1000) + " on the general list. Source: " + esc(W.source) + ".</p>";
    h += '<div class="cards">' +
      '<div class="card">Tailored plan vs ' + esc(name) + "<b>" + fmt(pay.tailored_value) + "</b></div>" +
      '<div class="card">Generic plan vs ' + esc(name) + "<b>" + fmt(pay.generic_value_vs_opponent) + "</b></div>" +
      '<div class="card">Gain from scouting<b>' + sign + pay.gain.toFixed(3) + "</b></div>" +
      '<div class="card">Slots changed<b>' + pay.changed_slots.length + "</b></div></div>";
    h += '<p class="hint">Tailored vs generic plan value, both scored against this opponent\'s threats' +
      (fresh0 ? "" : " (remaining games only, from the current score and burned champions)") + ".";
    if (gain < 0) h += " The tailored plan can trail slightly here: with pools this large the mid–jungle / bot–support pair step falls back to a local search, the same as in Python.";
    h += "</p>";
    h += "<h3>Slots that changed</h3>" + (pay.changed_slots.length
      ? '<div class="moves">' + pay.changed_slots.map(c => '<span class="chip">G' + c.game + " " + c.role + ": " +
        esc(c.generic || "—") + " → <b>" + esc(c.tailored) + "</b></span>").join("") + "</div>"
      : '<span class="hint">none — the generic plan already fits this opponent</span>');
    h += "<h3>Our pool champions whose threat moved most</h3>" + (moves.length
      ? '<div class="moves">' + moves.slice(0, 10).map(m => '<span class="chip">' + esc(m.champion) + " " + pct(m.general) +
        " → <b>" + pct(m.vs_opponent) + "</b> <small>(" + esc(name) + " pick/ban " + pct(m.opponent_rate) + ")</small></span>").join("") + "</div>"
      : '<span class="hint">no pool champion moved by 5 points or more</span>');
    $("scout").innerHTML = h;
  }

  function load() { try { return JSON.parse(localStorage.getItem(KEY)); } catch (e) { return null; } }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) { /* private mode */ } }
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const fmt = x => (Math.round(x * 10) / 10).toFixed(1);

  function opts() {
    return { bestOf: S.bestOf, pWin: S.pWin, threats: S.threats, used: S.burned,
             startGame: S.score[0] + S.score[1] + 1, score: S.score, synergies: S.synergies,
             sides: S.sides || null, sidePrefs: S.side_prefs || null };
  }
  function seriesOver() { const need = Math.floor(S.bestOf / 2) + 1; return S.score[0] >= need || S.score[1] >= need; }

  function greedyRemaining(o) {
    const used = new Set(o.used), plan = {};
    for (let g = o.startGame; g <= o.bestOf; g++) {
      plan[g] = {};
      for (const r of ROLES) {
        let best = null;
        for (const [c, v] of Object.entries(S.pools[r] || {})) {
          if (!used.has(c) && (!best || v > best[0] || (v === best[0] && c > best[1]))) best = [v, c];
        }
        if (best) { used.add(best[1]); plan[g][r] = { champion: best[1], value: best[0] }; }
      }
    }
    return FL.evaluatePlan(plan, S.pools, o);
  }

  function toggleBurn(c) {
    const i = S.burned.indexOf(c);
    if (i >= 0) S.burned.splice(i, 1); else S.burned.push(c);
    render();
  }

  function render() {
    save();
    $("bestOf").value = S.bestOf; $("pWin").value = S.pWin;
    $("scoreUs").value = S.score[0]; $("scoreThem").value = S.score[1];
    if ($("sides")) $("sides").value = S.sides || "";
    const o = opts(), over = seriesOver();
    $("nextGame").textContent = over ? "Series finished" : "Next: game " + o.startGame;
    const res = over ? { plan: {}, reach: {}, expectedValue: 0, synergies: [], sides: null } : FL.planSeries(S.pools, o);
    const greedy = over ? 0 : greedyRemaining(o);
    const planned = new Set();
    for (const g in res.plan) for (const r in res.plan[g]) planned.add(res.plan[g][r].champion);
    const hitAt = {};
    for (const h of (res.synergies || [])) hitAt[h.game + ":" + h.roles] = h;

    renderScout(o);
    $("summary").innerHTML = over ? "" :
      '<div class="card">Planned series value<b>' + fmt(res.expectedValue) + '</b></div>' +
      '<div class="card">"Best pick now" greedy<b>' + fmt(greedy) + '</b></div>' +
      '<div class="card">Gain from planning<b>' + (greedy > 0 ? "+" + fmt((res.expectedValue / greedy - 1) * 100) + "%" : "–") + '</b></div>' +
      '<div class="card">Synergy pairs used<b>' + ((res.synergies || []).length) + '</b></div>';

    let t = '<table><tr><th>Game</th>' + ROLES.map(r => "<th>" + r + "</th>").join("") + "<th>combos</th></tr>";
    for (let g = 1; g <= S.bestOf; g++) {
      const side = (res.sides && res.sides[g]) || "";
      const sideTag = side ? ' <span class="side ' + side + '">' + side + "</span>" : "";
      if (g < o.startGame) { t += '<tr class="done"><td>G' + g + sideTag + '</td><td colspan="6">played</td></tr>'; continue; }
      const row = res.plan[g] || {};
      t += "<tr><td>G" + g + sideTag + ' <span class="reach">' + (res.reach[g] !== undefined ? Math.round(res.reach[g] * 100) + "% played" : "") + "</span></td>";
      for (const r of ROLES) {
        const p = row[r];
        t += "<td>" + (p ? '<span class="chip planned" data-c="' + esc(p.champion) + '">' + esc(p.champion) + " <small>" + p.value + "</small></span>" : "—") + "</td>";
      }
      const combos = ["mid+jungle", "bot+support"].map(k => hitAt[g + ":" + k]).filter(Boolean);
      t += "<td class='reach'>" + (combos.map(h => esc(h.pair) + " +" + h.bonus).join("<br>") || "—") + "</td></tr>";
    }
    $("plan").innerHTML = t + "</table>";

    let bd = "";
    for (const r of ROLES) {
      const pool = Object.keys(S.pools[r] || {}), n = pool.length || 1;
      const b = pool.filter(c => S.burned.includes(c)).length, p = pool.filter(c => planned.has(c) && !S.burned.includes(c)).length;
      const f = pool.length - b - p;
      bd += '<div class="bd"><span>' + r + '</span><div class="bar"><i class="b" style="width:' + (b / n * 100) + '%"></i><i class="p" style="width:' + (p / n * 100) + '%"></i><i class="f" style="width:' + (f / n * 100) + '%"></i></div><span>' + b + " burned · " + p + " planned · " + f + " spare</span></div>";
    }
    $("burndown").innerHTML = bd;

    if ($("staffBrief") && FB && !over) {
      const brief = FB.buildBrief(S.pools, o);
      $("staffBrief").innerHTML = FB.renderHtml(brief);  // escaped in brief.js
    } else if ($("staffBrief")) {
      $("staffBrief").textContent = over ? "Series finished." : "";
    }

    if ($("bans")) {
      if (over || !FL.suggestBans) {
        $("bans").innerHTML = over ? '<span class="empty">Series finished.</span>' : "";
      } else {
        const bans = FL.suggestBans(S.pools, o);
        if (!bans.length) {
          $("bans").innerHTML = '<span class="empty">No ban recommendations (no remaining pick-threat on held or spare champions).</span>';
        } else {
          $("bans").innerHTML = bans.map(b => {
            const extra = (b.kind === "protect" && b.game) ? " · G" + b.game : "";
            return '<div class="ban ' + b.kind + '"><span class="kind">' + esc(b.kind) + extra
              + '</span><b>' + esc(b.champion) + '</b><span class="why">' + esc(b.reason) + "</span></div>";
          }).join("");
        }
      }
    }
    if ($("footNote")) {
      const model = " Model: weight = P(game played) × P(still open | side) × (value + side bonus). On blue only the ban half of a threat applies (you can first-pick after bans); on red the full threat applies. Each champion used at most once; solved exactly.";
      $("footNote").textContent = (S.source === "cloud9"
        ? "Cloud9 late-2026 estimate from Leaguepedia Cargo (39 games since 2026-08-01)." +
          (S.opponent ? " Threats tailored to " + short(S.opponent) + "." : "")
        : "Fictional demo data.") + model;
    }

    let pl = "";
    for (const r of ROLES) {
      const entries = Object.entries(S.pools[r] || {}).sort((a, b) => b[1] - a[1]);
      pl += "<div><b>" + r + "</b> " + entries.map(([c, v]) => '<span class="chip' + (S.burned.includes(c) ? " burned" : planned.has(c) ? " planned" : "") + '" data-c="' + esc(c) + '">' + esc(c) + " <small>" + v + "</small></span>").join("") + "</div>";
    }
    $("pools").innerHTML = pl;
    $("threats").innerHTML = Object.entries(S.threats).sort((a, b) => b[1] - a[1]).map(([c, p]) => '<span class="chip' + (S.burned.includes(c) ? " burned" : "") + '" data-c="' + esc(c) + '">' + esc(c) + " <small>" + Math.round(p * 100) + "%</small></span>").join("") || '<span class="hint">none</span>';
    let syn = "";
    for (const [grp, pairs] of Object.entries(S.synergies || {})) {
      syn += "<div><b>" + esc(grp) + "</b> " + Object.entries(pairs).sort((a,b)=>b[1]-a[1]).map(([k,v]) => '<span class="chip">' + esc(k) + " <small>+" + v + "</small></span>").join("") + "</div>";
    }
    if ($("synergies")) $("synergies").innerHTML = syn || '<span class="hint">none — add mid+jungle / bot+support pairs in the JSON</span>';
    if ($("sidePrefs")) {
      const fp = Object.entries((S.side_prefs || {}).first_pick || {});
      const ct = Object.entries((S.side_prefs || {}).counter || {});
      $("sidePrefs").innerHTML =
        "<div><b>first pick (blue)</b> " + (fp.sort((a,b)=>b[1]-a[1]).map(([k,v]) => '<span class="chip">' + esc(k) + " <small>+" + v + "</small></span>").join("") || '<span class="hint">none</span>') + "</div>" +
        "<div><b>counter (red)</b> " + (ct.sort((a,b)=>b[1]-a[1]).map(([k,v]) => '<span class="chip">' + esc(k) + " <small>+" + v + "</small></span>").join("") || '<span class="hint">none</span>') + "</div>";
    }
    if (document.activeElement !== $("json")) $("json").value = JSON.stringify({ pools: S.pools, threats: S.threats, synergies: S.synergies, sides: S.sides, side_prefs: S.side_prefs }, null, 1);
  }

  function exportMd() {
    const o = opts();
    const md = FB.renderMarkdown(FB.buildBrief(S.pools, o));
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([md], { type: "text/markdown" }));
    a.download = "fearless-brief-G" + o.startGame + ".md"; a.click();
  }

  document.addEventListener("click", e => { const c = e.target.closest(".chip[data-c]"); if (c) toggleBurn(c.dataset.c); });
  $("bestOf").onchange = e => { S.bestOf = Number(e.target.value); const m = Math.floor(S.bestOf / 2); S.score = S.score.map(x => Math.min(x, m + 1)); render(); };
  $("pWin").onchange = e => { S.pWin = Math.min(0.95, Math.max(0.05, Number(e.target.value) || 0.5)); render(); };
  $("scoreUs").onchange = e => { S.score[0] = Math.max(0, Number(e.target.value) || 0); render(); };
  $("scoreThem").onchange = e => { S.score[1] = Math.max(0, Number(e.target.value) || 0); render(); };
  if ($("sides")) $("sides").onchange = e => { S.sides = e.target.value; render(); };
  $("reset").onclick = () => { S.score = [0, 0]; S.burned = []; render(); };
  $("loadDemo").onclick = () => { S = fresh(DEMO, "demo"); render(); };
  if ($("opponent")) {
    for (const name of Object.keys(OPP)) {
      const opt = document.createElement("option");
      opt.value = name; opt.textContent = short(name) + " (" + OPP[name].n_games + " games, w " + OPP[name].weight + ")";
      $("opponent").appendChild(opt);
    }
    $("opponent").onchange = e => chooseOpponent(e.target.value);
  }
  if ($("loadCloud9")) $("loadCloud9").onclick = () => {
    const base = cloud9Base();
    if (!base) { alert("Cloud9 estimate failed to load."); return; }
    S = fresh(base, "cloud9");
    render();
  };
  $("exportPlan").onclick = exportMd;
  if ($("printBrief")) $("printBrief").onclick = () => window.print();
  $("applyJson").onclick = () => {
    try {
      const d = JSON.parse($("json").value);
      if (!d.pools || typeof d.pools !== "object") throw new Error("missing 'pools'");
      for (const r of Object.keys(d.pools)) if (!ROLES.includes(r)) throw new Error("unknown role: " + r);
      S.pools = d.pools; S.threats = d.threats || {}; S.synergies = d.synergies || {};
      if (d.sides !== undefined) S.sides = d.sides;
      if (d.side_prefs !== undefined) S.side_prefs = d.side_prefs;
      S.source = d.team === "Cloud9" ? "cloud9" : "custom";
      S.opponent = null; S.general_threats = null;
      $("jsonErr").textContent = ""; render();
    } catch (err) { $("jsonErr").textContent = err.message; }
  };
  // Deep link: index.html#opponent=Team%20Liquid loads Cloud9 tailored to that team.
  const m = /(?:^#|&)opponent=([^&]+)/.exec(location.hash || "");
  if (m && OPP[decodeURIComponent(m[1])] && cloud9Base()) {
    S = fresh(cloud9Base(), "cloud9");
    chooseOpponent(decodeURIComponent(m[1]));
  } else {
    render();
  }
})();
