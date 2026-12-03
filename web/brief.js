// Staff brief renderer — browser/Node port of fearless_ledger/brief.py.
(function (root) {
  "use strict";
  const FL = (typeof module !== "undefined" && module.exports) ? require("./planner.js") : root.FearlessLedger;
  const ROLES = FL.ROLES, PAIR_GROUPS = FL.PAIR_GROUPS;

  function champ(pick) { return [pick.champion, pick.value]; }
  function fmt(x) { return (Math.round(Number(x) * 10) / 10).toFixed(1); }
  function pct(p) { return Math.round(Number(p) * 100) + "%"; }

  function sidesLabel(sidesArg, sidesList) {
    if (!sidesList) return "ignored";
    if (typeof sidesArg === "string") {
      const s = sidesArg.toLowerCase();
      if (["alternate", "alt", "blue-first", "blue_first", "true"].indexOf(s) >= 0) return "alternate (G1 blue)";
      if (["red-first", "red_first"].indexOf(s) >= 0) return "alternate (G1 red)";
    }
    return sidesList.map((s, i) => "G" + (i + 1) + " " + s).join(", ");
  }

  function pairGroup(role) {
    for (const [r1, r2] of PAIR_GROUPS) if (role === r1 || role === r2) return r1 + "+" + r2;
    return null;
  }

  function sideBonus(sidePrefs, c, side) {
    if (!sidePrefs || !side) return 0;
    const table = sidePrefs[side === "blue" ? "first_pick" : "counter"] || {};
    return +(table[c] || 0);
  }

  function pickReasons(c, value, side, threats, sidePrefs, hit) {
    const reasons = ["comfort " + Number(value).toString().replace(/\.0$/, "")];
    // Python format(v, 'g') — use same as format g for ints/floats
    reasons[0] = "comfort " + formatG(value);
    if (hit) reasons.push("combo " + hit.pair + " +" + formatG(hit.bonus));
    const bonus = sideBonus(sidePrefs, c, side);
    if (bonus) {
      const kind = side === "blue" ? "blue first-pick" : "red counter";
      reasons.push(kind + " +" + formatG(bonus));
    }
    const t = +((threats || {})[c] || 0);
    if (t > 0) {
      if (side === "blue") reasons.push("contested " + pct(t) + ", spent on blue (ban half only)");
      else if (side === "red") reasons.push("contested " + pct(t) + " on red (full threat)");
      else reasons.push("contested " + pct(t));
    }
    return reasons;
  }

  function formatG(x) {
    // Approximate Python format(x, 'g') for our small numbers.
    const n = Number(x);
    if (Number.isInteger(n)) return String(n);
    let s = n.toPrecision(15).replace(/\.?0+$/, "");
    // 1.5, 2.5, 3 stay short
    s = String(parseFloat(n.toPrecision(15)));
    return s;
  }

  function heldWhy(value, threat) {
    if (threat >= 0.4) return "held: threat " + pct(threat) + " would waste expected value";
    if (value >= 8) return "held: better as a spare than forced into a low-reach game";
    return "spare after the plan";
  }

  function greedyRemaining(pools, bestOf, used, startGame) {
    const plan = {}, leftover = new Set(used);
    for (let g = startGame; g <= bestOf; g++) {
      plan[g] = {};
      for (const r of ROLES) {
        let best = null;
        for (const [c, v] of Object.entries(pools[r] || {})) {
          if (leftover.has(c)) continue;
          if (!best || v > best[0] || (v === best[0] && c > best[1])) best = [v, c];
        }
        if (best) { leftover.add(best[1]); plan[g][r] = { champion: best[1], value: best[0] }; }
      }
    }
    return plan;
  }

  function keepDiff(d) {
    if (d.kind === "skipped") return d.value >= 7;
    if (d.kind === "inserted") return true;
    if (d.value >= 8) return true;
    if (d.planned_game != null && d.greedy_game != null && Math.abs(d.planned_game - d.greedy_game) >= 2 && d.value >= 7) return true;
    return false;
  }

  function buildBrief(pools, opts) {
    opts = opts || {};
    const bestOf = opts.bestOf || 5, pWin = opts.pWin == null ? 0.5 : opts.pWin;
    const threats = opts.threats || {}, used = new Set(opts.used || []);
    const startGame = opts.startGame || 1, score = opts.score || [0, 0];
    const synergies = opts.synergies, sides = opts.sides, sidePrefs = opts.sidePrefs || opts.side_prefs || null;
    const banShare = opts.banShare == null ? FL.BAN_SHARE : opts.banShare;
    const planOpts = { bestOf, pWin, threats, used: [...used], startGame, score, synergies, sides, sidePrefs, side_prefs: sidePrefs, banShare };
    const result = opts.result || FL.planSeries(pools, planOpts);
    const sidesList = FL.resolveSides(sides, bestOf);
    const hits = {};
    for (const h of (result.synergies || [])) hits[h.game + ":" + h.roles] = h;

    let greedyPlan;
    if (startGame === 1 && used.size === 0) greedyPlan = FL.greedyBaseline(pools, bestOf);
    else greedyPlan = greedyRemaining(pools, bestOf, used, startGame);
    const greedyValue = FL.evaluatePlan(greedyPlan, pools, planOpts);
    const ev = result.expectedValue, gv = greedyValue;
    const gainPct = gv > 0 ? Math.round((ev / gv - 1) * 1000) / 10 : 0;

    const games = [], planned = {};
    for (let g = startGame; g <= bestOf; g++) {
      const side = (result.sides && result.sides[g]) || (sidesList ? sidesList[g - 1] : null);
      const row = result.plan[g] || {};
      const picks = {}, combos = [];
      for (const r of ROLES) {
        if (!row[r]) continue;
        const c = row[r].champion, v = row[r].value;
        planned[c] = [r, g, v];
        const group = pairGroup(r);
        const hit = group ? hits[g + ":" + group] : null;
        picks[r] = { champion: c, value: v, reasons: pickReasons(c, v, side, threats, sidePrefs, hit) };
      }
      for (const [r1, r2] of PAIR_GROUPS) {
        const h = hits[g + ":" + r1 + "+" + r2];
        if (h) combos.push({ roles: h.roles, pair: h.pair, bonus: h.bonus });
      }
      games.push({ game: g, side: side || "", reach: +(result.reach[g] || 0), picks, combos });
    }

    const held = [], spares = {};
    for (const r of ROLES) {
      spares[r] = [];
      const entries = Object.entries(pools[r] || {}).sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1));
      for (const [c, v] of entries) {
        if (used.has(c) || planned[c]) continue;
        const t = +(threats[c] || 0);
        spares[r].push({ champion: c, value: v, threat: t });
        if (v >= 7 || t >= 0.3) held.push({ champion: c, role: r, value: v, threat: t, why: heldWhy(v, t) });
      }
    }
    held.sort((a, b) => b.value - a.value || b.threat - a.threat || (a.champion < b.champion ? -1 : 1));

    const greedyAt = {};
    for (const [gs, roles] of Object.entries(greedyPlan)) {
      for (const [r, pick] of Object.entries(roles)) {
        greedyAt[pick.champion] = [r, Number(gs), pick.value];
      }
    }

    let diffs = [];
    const gItems = Object.entries(greedyAt).sort((a, b) => a[1][1] - b[1][1] || ROLES.indexOf(a[1][0]) - ROLES.indexOf(b[1][0]) || (a[0] < b[0] ? -1 : 1));
    for (const [c, [r, g, v]] of gItems) {
      if (planned[c] || used.has(c)) continue;
      diffs.push({ kind: "skipped", champion: c, role: r, greedy_game: g, planned_game: null, value: v,
        note: "greedy spends in G" + g + "; we do not spend this champion" });
    }
    const pItems = Object.entries(planned).sort((a, b) => a[1][1] - b[1][1] || ROLES.indexOf(a[1][0]) - ROLES.indexOf(b[1][0]) || (a[0] < b[0] ? -1 : 1));
    for (const [c, [r, g, v]] of pItems) {
      if (!greedyAt[c]) {
        diffs.push({ kind: "inserted", champion: c, role: r, greedy_game: null, planned_game: g, value: v,
          note: "we spend in G" + g + "; greedy never picks this champion" });
        continue;
      }
      const gg = greedyAt[c][1];
      if (g !== gg) {
        const kind = g > gg ? "deferred" : "advanced";
        diffs.push({ kind, champion: c, role: r, greedy_game: gg, planned_game: g, value: v,
          note: "greedy G" + gg + " -> our G" + g });
      }
    }
    diffs = diffs.filter(keepDiff);

    const risks = [];
    for (const row of games) {
      if (row.reach < 1) {
        for (const r of ROLES) {
          const p = row.picks[r];
          if (!p) continue;
          if (p.value <= 5 || (p.value <= 6 && row.reach < 0.5)) {
            risks.push("Game " + row.game + " " + r + " is " + p.champion
              + " (comfort " + formatG(p.value) + ")"
              + " — low comfort if the series gets this far (" + pct(row.reach) + " played).");
          }
        }
      }
    }
    for (const h of held) {
      if (h.value >= 8) {
        risks.push(h.champion + " (" + h.role + ", comfort " + formatG(h.value)
          + ") is deliberately unused and remains available if a planned pick is denied.");
      }
    }

    const poolsOut = [];
    for (const r of ROLES) {
      const plannedCs = Object.entries(planned).filter(([c, x]) => x[0] === r)
        .map(([c, x]) => ({ champion: c, value: x[2], game: x[1] }))
        .sort((a, b) => a.game - b.game);
      const burnedCs = Object.keys(pools[r] || {}).filter(c => used.has(c)).sort();
      poolsOut.push({ role: r, planned: plannedCs, spare: spares[r], burned: burnedCs });
    }

    const bans = FL.suggestBans(pools, planOpts);
    const nextSide = games.length ? (games[0].side || "") : "";

    return {
      title: "Fearless Ledger — pre-series staff brief",
      best_of: bestOf,
      score: [score[0] | 0, score[1] | 0],
      p_win: pWin,
      start_game: startGame,
      burned: [...used].sort(),
      sides_label: sidesLabel(sides, sidesList),
      expected_value: ev,
      greedy_value: gv,
      gain_pct: gainPct,
      games,
      held,
      diffs,
      pools: poolsOut,
      risks,
      bans,
      next_side: nextSide
    };
  }

  function renderMarkdown(b) {
    const lines = [
      "# " + b.title,
      "",
      "Bo" + b.best_of + " · score " + b.score[0] + "-" + b.score[1]
        + " · est. win rate " + pct(b.p_win) + " · sides " + b.sides_label,
      "Burned: " + (b.burned.length ? b.burned.join(", ") : "none"),
      "",
      "**Planned value " + fmt(b.expected_value) + "** vs greedy " + fmt(b.greedy_value)
        + " (**+" + fmt(b.gain_pct) + "%**).",
      "",
      "If a planned pick is denied, mark it burned and re-plan. Do not improvise off this page.",
      "",
    ];
    const g0 = b.start_game;
    const side = b.next_side ? " — " + b.next_side : "";
    lines.push(
      "## Bans for game " + g0 + side,
      "",
      "Fearless bans do not burn a champion for later games; an opponent pick would. Ban these so a held pick stays available.",
      ""
    );
    if (b.bans && b.bans.length) {
      for (const row of b.bans) {
        let extra = "";
        if (row.kind === "protect" && row.game) extra = ", for G" + row.game;
        lines.push("- **" + row.champion + "** (" + row.role + ", " + row.kind + extra + ") — " + row.reason);
      }
    } else {
      lines.push("No ban recommendations (no remaining pick-threat on held or spare champions).");
    }
    lines.push("", "## Game plan", "");
    for (const row of b.games) {
      const side = row.side ? " — " + row.side : "";
      lines.push("### Game " + row.game + side + " · " + pct(row.reach) + " played");
      lines.push("");
      lines.push("| Role | Pick | Comfort | Why |");
      lines.push("|---|---|---|---|");
      for (const r of ROLES) {
        const p = row.picks[r];
        if (!p) { lines.push("| " + r + " | — | — | — |"); continue; }
        lines.push("| " + r + " | " + p.champion + " | " + formatG(p.value) + " | " + p.reasons.join("; ") + " |");
      }
      if (row.combos.length) {
        lines.push("");
        lines.push("Combos: " + row.combos.map(h => h.pair + " +" + formatG(h.bonus)).join(", "));
      }
      lines.push("");
    }
    lines.push("## Held / not spent", "");
    if (b.held.length) {
      for (const h of b.held) {
        const threat = h.threat ? ", threat " + pct(h.threat) : "";
        lines.push("- **" + h.champion + "** (" + h.role + ", comfort " + formatG(h.value) + threat + ") — " + h.why);
      }
    } else lines.push("None — every high-comfort champion is allocated.");
    lines.push("");
    lines.push("## Where the plan disagrees with \"best pick now\"", "");
    if (b.diffs.length) {
      for (const d of b.diffs) lines.push("- **" + d.champion + "** (" + d.role + ", " + d.kind + "): " + d.note);
    } else lines.push("The plan matches a one-game-at-a-time greedy pick on this input.");
    lines.push("");
    lines.push("## Leftover pool", "");
    lines.push("| Role | Spare (comfort) |");
    lines.push("|---|---|");
    for (const p of b.pools) {
      const spare = p.spare.map(s => s.champion + " " + formatG(s.value)).join(", ") || "—";
      lines.push("| " + p.role + " | " + spare + " |");
    }
    lines.push("");
    lines.push("## Risks", "");
    if (b.risks.length) for (const r of b.risks) lines.push("- " + r);
    else lines.push("No thin late-game or high-value-held callouts.");
    lines.push("");
    return lines.join("\n");
  }

  function escapeHtml(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  // Inline markdown on already-escaped text: only **bold** is used by renderMarkdown.
  function inlineHtml(s) {
    return escapeHtml(s).replace(/\*\*([^*]+?)\*\*/g, "<strong>$1</strong>");
  }

  function splitRow(line) {
    return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(c => c.trim());
  }

  // Minimal, dependency-free Markdown -> HTML for the subset renderMarkdown emits
  // (headings, paragraphs, "- " lists, pipe tables, **bold**). All text is HTML-escaped
  // before any tag is added, so champion names / notes cannot inject markup.
  function markdownToHtml(md) {
    const lines = String(md).split("\n"), out = [];
    let para = [], i = 0;
    const flush = () => { if (para.length) { out.push("<p>" + para.map(inlineHtml).join("<br>") + "</p>"); para = []; } };
    while (i < lines.length) {
      const line = lines[i];
      const h = /^(#{1,6}) (.*)$/.exec(line);
      if (h) { flush(); const n = h[1].length; out.push("<h" + n + ">" + inlineHtml(h[2]) + "</h" + n + ">"); i++; continue; }
      if (/^\s*\|/.test(line) && i + 1 < lines.length && /^\s*\|[\s|:-]+\|\s*$/.test(lines[i + 1])) {
        flush();
        const head = splitRow(line);
        let html = "<table><thead><tr>" + head.map(c => "<th>" + inlineHtml(c) + "</th>").join("") + "</tr></thead><tbody>";
        i += 2;
        while (i < lines.length && /^\s*\|/.test(lines[i])) {
          html += "<tr>" + splitRow(lines[i]).map(c => "<td>" + inlineHtml(c) + "</td>").join("") + "</tr>";
          i++;
        }
        out.push(html + "</tbody></table>");
        continue;
      }
      if (/^- /.test(line)) {
        flush();
        const items = [];
        while (i < lines.length && /^- /.test(lines[i])) { items.push("<li>" + inlineHtml(lines[i].slice(2)) + "</li>"); i++; }
        out.push("<ul>" + items.join("") + "</ul>");
        continue;
      }
      if (!line.trim()) { flush(); i++; continue; }
      para.push(line); i++;
    }
    flush();
    return out.join("\n");
  }

  function renderHtml(b) { return markdownToHtml(renderMarkdown(b)); }

  const api = { buildBrief, renderMarkdown, renderHtml, markdownToHtml, escapeHtml, formatG, fmt, pct };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.FearlessBrief = api;
})(typeof self !== "undefined" ? self : this);
