#!/usr/bin/env python3
"""Reproducible demo-video recorder for the Fearless Ledger web UI.

Drives the static page (web/index.html, file://, no server, no address bar) with headless
Chromium via Playwright, screenshots each step, composes 1920x1080 frames with the page on top
and English captions burned into a black bar underneath (never over the page), then joins the
stills with ffmpeg. Numbers shown in captions are read from the page at record time.

    python3 scripts/record_demo.py [--out docs/fearless_ledger_demo.mp4] [--png docs/web_ui.png]
"""
import argparse, os, pathlib, shutil, re, subprocess, sys, tempfile, textwrap
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
W, H, PAGE_H = 1920, 1080, 930
BAR_H = H - PAGE_H
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def frame(shot, caption, path):
    img = Image.new("RGB", (W, H), "black")
    if shot is not None:
        img.paste(Image.open(shot).convert("RGB").crop((0, 0, W, PAGE_H)), (0, 0))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(FONT, 34)
    lines = textwrap.wrap(caption, 95)[:3]
    y = PAGE_H + (BAR_H - 44 * len(lines)) // 2
    for ln in lines:
        w = d.textlength(ln, font=f)
        d.text(((W - w) / 2, y), ln, font=f, fill="white")
        y += 44
    img.save(path)


def card(title, body, path):
    img = Image.new("RGB", (W, H), (14, 22, 36))
    d = ImageDraw.Draw(img)
    ft, fb = ImageFont.truetype(FONT_B, 84), ImageFont.truetype(FONT, 40)
    d.text(((W - d.textlength(title, font=ft)) / 2, 300), title, font=ft, fill=(0, 174, 239))
    y = 460
    for ln in body:
        d.text(((W - d.textlength(ln, font=fb)) / 2, y), ln, font=fb, fill="white")
        y += 62
    img.save(path)


def summary(page):
    cards = page.locator("#summary .card b").all_inner_texts()
    return cards[0], cards[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "docs/fearless_ledger_demo.mp4"))
    ap.add_argument("--png", default=str(ROOT / "docs/web_ui.png"))
    ap.add_argument("--tmp", default=None)
    a = ap.parse_args()
    tmp = pathlib.Path(a.tmp or tempfile.mkdtemp(prefix="fl_demo_"))
    tmp.mkdir(parents=True, exist_ok=True)
    scenes, facts = [], {}  # (png, seconds)

    def shot(page, name, caption, secs, selector=None):
        if selector:
            page.locator(selector).first.scroll_into_view_if_needed()
            page.evaluate("s => { const e = document.querySelector(s); window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - 20); }", selector)
        page.wait_for_timeout(300)
        raw = tmp / f"{len(scenes):02d}_{name}_raw.png"
        page.screenshot(path=str(raw))
        out = tmp / f"{len(scenes):02d}_{name}.png"
        frame(raw, caption, out)
        scenes.append((out, secs))

    with sync_playwright() as p:
        exe = os.environ.get("CHROME") or shutil.which("google-chrome") or None
        b = p.chromium.launch(executable_path=exe, args=["--disable-gpu", "--no-sandbox"])
        page = b.new_page(viewport={"width": W * 2 // 3, "height": PAGE_H * 2 // 3}, device_scale_factor=1.5)
        page.goto((ROOT / "web/index.html").as_uri())
        page.wait_for_selector("#summary .card")
        if page.locator("#fatal").inner_text().strip():
            sys.exit("page error: " + page.locator("#fatal").inner_text())

        page.click("#loadDemo"); page.wait_for_timeout(300)
        v, g = summary(page); facts["demo"] = (v, g)
        shot(page, "demo", f"Built-in demo roster, Bo5, G1 blue then alternating sides. Planned series value {v} vs {g} for the 'best pick now' greedy policy.", 9)
        shot(page, "demo_plan", "The whole series is solved at once: every game x role slot gets a champion, each champion used at most once (exact assignment).", 8, "#plan")

        page.click("#loadCloud9"); page.wait_for_timeout(500)
        v, g = summary(page); facts["c9"] = (v, g)
        shot(page, "c9", f"Load Cloud9: pools, threats and synergies estimated from real 2026 games (Leaguepedia). Plan {v} vs greedy {g}.", 9)
        shot(page, "c9_plan", "Series plan: which comfort picks to spend in G1-G2, which to hold for G4-G5 that may never be played (% played per game).", 10, "#plan")
        shot(page, "c9_bans", "Fearless ban recommendations for the next game: protect a later planned pick or a high-value spare, never a champion planned for this game.", 8, "#bansWrap")

        opt = page.locator("#opponent option", has_text="Liquid").first
        page.select_option("#opponent", value=opt.get_attribute("value")); page.wait_for_timeout(500)
        v, g = summary(page); facts["tl"] = (v, g)
        shot(page, "tl", f"Scout Team Liquid: threats re-estimated from their own games, shrunk toward the general list by sample size. Plan {v} vs greedy {g}.", 9)
        shot(page, "tl_scout", "Scouting report: which of our pool champions moved and what the tailored plan is worth against the generic one.", 9, "#scoutWrap")

        g1top = page.locator("#plan tr").nth(1).locator("td").nth(1).locator(".chip")
        before = g1top.get_attribute("data-c")
        shot(page, "g1_before", f"Mid-series: G1 top is planned on {before}. Click a chip to mark it used / burned.", 7, "#plan")
        g1top.click(); page.wait_for_timeout(500)
        after = page.locator("#plan tr").nth(1).locator("td").nth(1).locator(".chip").get_attribute("data-c")
        v, g = summary(page); facts["replan"] = (before, after, v, g)
        shot(page, "replan", f"{before} marked used: the whole remaining series re-plans instantly. G1 top is now {after}. Plan {v} vs greedy {g}.", 10, "#plan")
        shot(page, "replan_top", f"Summary after the re-plan: {v} planned vs {g} greedy.", 6)
        page.screenshot(path=str(tmp / "web_ui_full.png"))

        for i, cap in enumerate(["Staff brief, rendered as HTML: why this pick, in this game, on this side.",
                                 "The brief also lists what is held for later games and why; export as Markdown or print."]):
            sel = "#staffBriefWrap"
            if i:
                page.evaluate("() => window.scrollBy(0, 470)")
                shot(page, f"brief{i}", cap, 9)
            else:
                shot(page, f"brief{i}", cap, 10, sel)
        # README screenshot: top of page after the re-plan
        page.evaluate("() => window.scrollTo(0, 0)")
        page.set_viewport_size({"width": 1280, "height": 800}); page.wait_for_timeout(300)
        page.screenshot(path=a.png)
        b.close()

    bt = (ROOT / "examples/backtest_cloud9.md").read_text()
    rows = re.findall(r"\| (planner|greedy) \| (\d+) \| (\d+) \| ([0-9.]+) \|", bt)
    pre, live = rows[0:2], rows[2:4]
    pct = lambda r: f"{float(r[3]) * 100:.1f}%"
    facts["bt"] = (pct(pre[0]), pct(pre[1]), pct(live[0]), pct(live[1]))
    ns = re.search(r"Series evaluated: \*\*(\d+)\*\* \((\d+) games\)", bt).groups()
    endc = tmp / "99_end.png"
    card("Walk-forward backtest", [
        f"Real 2026 Cloud9 series: {ns[0]} series, {ns[1]} games, inputs re-estimated before each series",
        f"Pre-series plan, slot availability: planner {facts['bt'][0]} vs greedy {facts['bt'][1]}",
        f"Live re-plan before each game: planner {facts['bt'][2]} vs greedy {facts['bt'][3]}",
        "Availability = champion not banned, not taken, not burned. A proxy, not wins.",
        "Fearless Ledger  ·  runs fully in the browser, exact optimiser"], endc)
    scenes.append((endc, 12))
    introc = tmp / "00_intro.png"
    card("Fearless Ledger", ["Series-level champion budget planner for LoL Fearless Draft",
                             "Which comfort picks to spend in which game, and which to hold",
                             "Cloud9 x JetBrains: Sky's The Limit 2026  ·  Category 2 (LoL)"], introc)
    scenes.insert(0, (introc, 7))

    lst = tmp / "list.txt"
    with open(lst, "w") as fh:
        for pth, s in scenes:
            fh.write(f"file '{pth}'\nduration {s}\n")
        fh.write(f"file '{scenes[-1][0]}'\n")
    subprocess.run(["timeout", "300", "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                    "-threads", "2", "-movflags", "+faststart", a.out], check=True)
    print("facts:", facts)
    print("total seconds:", sum(s for _, s in scenes), "frames dir:", tmp)


if __name__ == "__main__":
    main()
