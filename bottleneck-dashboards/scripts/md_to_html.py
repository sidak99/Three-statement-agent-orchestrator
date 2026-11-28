"""Render rating_diff.md to a styled standalone HTML file."""
from pathlib import Path
import markdown

ROOT = Path(__file__).resolve().parent.parent
MD = ROOT / "scripts" / "rating_diff.md"
HTML = ROOT / "scripts" / "rating_diff.html"

body = markdown.markdown(
    MD.read_text(encoding="utf-8"),
    extensions=["tables", "fenced_code", "toc"],
)

# Highlight rating cells (G/A/R) in tables
import re
body = re.sub(r"<td>(<strong>)?([GAR])(</strong>)?</td>",
              lambda m: f'<td class="rating r-{m.group(2)}">{m.group(0)[4:-5]}</td>',
              body)

CSS = """
:root {
  --bg: #020617; --panel: #0f172a; --border: #1e293b;
  --text: #e2e8f0; --muted: #94a3b8; --accent: #38bdf8;
  --g: #10b981; --a: #f59e0b; --r: #ef4444;
}
* { box-sizing: border-box; }
body {
  margin: 0; padding: 32px 48px; background: var(--bg); color: var(--text);
  font: 14px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  max-width: 1400px; margin-left: auto; margin-right: auto;
}
h1 { font-size: 24px; border-bottom: 1px solid var(--border); padding-bottom: 12px; margin-top: 32px; }
h2 { font-size: 18px; margin-top: 36px; color: var(--accent); }
h3 { font-size: 15px; margin-top: 24px; color: var(--muted); font-weight: 600; }
p, li { color: var(--text); }
strong { color: #f1f5f9; }
hr { border: none; border-top: 1px solid var(--border); margin: 32px 0; }
ul { padding-left: 20px; }
table {
  width: 100%; border-collapse: collapse; margin: 12px 0 24px;
  background: var(--panel); border-radius: 6px; overflow: hidden;
  font-size: 13px;
}
th, td {
  padding: 7px 10px; text-align: left; border-bottom: 1px solid var(--border);
  white-space: nowrap;
}
th { background: #1e293b; color: var(--muted); font-weight: 600; font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; }
tr:last-child td { border-bottom: none; }
tr:hover td { background: rgba(56, 189, 248, 0.04); }
td.rating { text-align: center; font-weight: 700; width: 32px; }
.r-G { color: var(--g); }
.r-A { color: var(--a); }
.r-R { color: var(--r); }
/* Right-align numeric columns: last few in each table tend to be numbers */
td:nth-last-child(-n+5) { text-align: right; font-variant-numeric: tabular-nums; }
/* tables with rationale column (last col is text), keep it left-aligned */
table:has(th:last-child:nth-child(9)) td:last-child { text-align: left; white-space: normal; max-width: 480px; }
code { background: var(--panel); padding: 2px 6px; border-radius: 3px; font-size: 12px; }
.summary-bar {
  display: flex; gap: 20px; padding: 16px 20px; background: var(--panel);
  border-left: 3px solid var(--accent); border-radius: 4px; margin: 20px 0;
}
.summary-bar div { flex: 1; }
.summary-bar .label { color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; }
.summary-bar .val { font-size: 22px; font-weight: 700; color: var(--text); margin-top: 4px; }
"""

doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>Rating revision — full diff</title>
<style>{CSS}</style>
</head>
<body>
{body}
</body>
</html>
"""

HTML.write_text(doc, encoding="utf-8")
print(f"Wrote {HTML}")
