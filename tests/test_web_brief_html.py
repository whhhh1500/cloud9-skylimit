"""The Web UI renders the staff brief as HTML (not raw Markdown) and escapes all text."""
import json, shutil, subprocess, pathlib
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")


def _node(js):
    out = subprocess.run([NODE, "-e", "globalThis.window=globalThis;" + js, str(ROOT / "web")],
                         capture_output=True, text=True, timeout=60, check=True)
    return json.loads(out.stdout)


def test_brief_renders_html_structure():
    r = _node("const d=process.argv[1];require(d+'/planner.js');require(d+'/cloud9_data.js');"
              "const B=require(d+'/brief.js');const T=window.CLOUD9_TEAM;"
              "const b=B.buildBrief(T.pools,{bestOf:5,pWin:0.5,threats:T.threats,synergies:T.synergies,"
              "sides:T.sides||'alternate',sidePrefs:T.side_prefs});"
              "console.log(JSON.stringify({md:B.renderMarkdown(b),html:B.renderHtml(b)}))")
    html = r["html"]
    assert html.startswith("<h1>")
    assert "<h2>Game plan</h2>" in html and "<table>" in html and "<th>Role</th>" in html
    assert "<strong>" in html and "<li>" in html
    # no raw markdown syntax left on the page
    assert "**" not in html and "|---" not in html and "\n# " not in html and "### " not in html
    # the downloadable .md is unchanged markdown
    assert r["md"].startswith("# ") and "|---|" in r["md"]


def test_markdown_to_html_escapes_markup():
    md = ("# <img src=x onerror=alert(1)>\n\n- **<script>x</script>** & \"q\"\n\n"
          "| Role | Pick |\n|---|---|\n| Top | <b>Jax</b> |\n")
    r = _node("const d=process.argv[1];require(d+'/planner.js');const B=require(d+'/brief.js');"
              "console.log(JSON.stringify(B.markdownToHtml(" + json.dumps(md) + ")))")
    assert "<script>" not in r and "<img" not in r and "<b>Jax" not in r
    assert "&lt;img src=x onerror=alert(1)&gt;" in r
    assert "<strong>&lt;script&gt;x&lt;/script&gt;</strong> &amp; &quot;q&quot;" in r
    assert "<td>&lt;b&gt;Jax&lt;/b&gt;</td>" in r
