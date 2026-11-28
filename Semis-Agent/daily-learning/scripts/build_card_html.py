"""Render a semi-daily learning card (markdown) to a styled standalone HTML.

Usage:
    python build_card_html.py <card.md>           # render one card
    python build_card_html.py --all               # render every card in concepts/

Output: <card.html> next to <card.md>. Dark mode, optimized for reading,
no JS/CDN/build step — standalone file works when opened directly.
"""
from pathlib import Path
import sys
import re
import markdown

ROOT = Path(__file__).resolve().parent.parent
CONCEPTS = ROOT / "concepts"

CSS = """
:root {
  --bg: #0a0f1c;
  --panel: #111827;
  --border: #1f2937;
  --text: #e5e7eb;
  --muted: #9ca3af;
  --accent: #60a5fa;
  --accent-dim: #3b82f6;
  --heading: #f3f4f6;
  --code-bg: #1e293b;
  --hl: #fbbf24;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  padding: 48px 32px 96px;
  background: var(--bg);
  color: var(--text);
  font: 16px/1.7 ui-serif, "Iowan Old Style", "Apple Garamond", "Source Serif Pro", Georgia, serif;
}
.card {
  max-width: 760px;
  margin: 0 auto;
}
h1 {
  font-size: 28px;
  line-height: 1.25;
  margin: 0 0 8px;
  color: var(--heading);
  font-weight: 700;
  font-family: ui-sans-serif, -apple-system, "Segoe UI", Roboto, sans-serif;
}
h1 + p strong:first-child,
h1 + p {
  color: var(--muted);
  font-size: 14px;
  font-style: italic;
}
h2 {
  font-size: 22px;
  margin-top: 48px;
  margin-bottom: 12px;
  color: var(--accent);
  font-family: ui-sans-serif, -apple-system, "Segoe UI", Roboto, sans-serif;
  font-weight: 600;
  border-bottom: 1px solid var(--border);
  padding-bottom: 8px;
}
h3 {
  font-size: 18px;
  margin-top: 32px;
  margin-bottom: 8px;
  color: var(--heading);
  font-family: ui-sans-serif, -apple-system, "Segoe UI", Roboto, sans-serif;
  font-weight: 600;
}
h4 {
  font-size: 15px;
  margin-top: 24px;
  margin-bottom: 6px;
  color: var(--muted);
  font-family: ui-sans-serif, -apple-system, "Segoe UI", Roboto, sans-serif;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  font-weight: 600;
}
p, li {
  color: var(--text);
}
p { margin: 12px 0 16px; }
ul, ol { padding-left: 22px; margin: 12px 0 16px; }
li { margin-bottom: 6px; }
strong { color: var(--heading); font-weight: 600; }
em { color: #cbd5e1; }
a { color: var(--accent); text-decoration: none; border-bottom: 1px dotted var(--accent-dim); }
a:hover { color: var(--heading); border-bottom-color: var(--heading); }
hr {
  border: none;
  border-top: 1px solid var(--border);
  margin: 40px 0;
}
blockquote {
  border-left: 3px solid var(--accent-dim);
  margin: 16px 0;
  padding: 4px 16px;
  color: var(--muted);
  background: rgba(96, 165, 250, 0.04);
  font-style: italic;
}
code {
  background: var(--code-bg);
  padding: 2px 6px;
  border-radius: 3px;
  font-size: 13px;
  font-family: "JetBrains Mono", "Fira Code", "SF Mono", Consolas, monospace;
  color: #fde68a;
}
pre {
  background: var(--code-bg);
  padding: 16px 20px;
  border-radius: 6px;
  overflow-x: auto;
  font-size: 13px;
  line-height: 1.5;
  border: 1px solid var(--border);
}
pre code {
  background: none;
  padding: 0;
  color: var(--text);
}
table {
  width: 100%;
  border-collapse: collapse;
  margin: 20px 0 28px;
  background: var(--panel);
  border-radius: 6px;
  overflow: hidden;
  font-size: 14px;
  font-family: ui-sans-serif, -apple-system, "Segoe UI", Roboto, sans-serif;
}
th, td {
  padding: 10px 14px;
  text-align: left;
  border-bottom: 1px solid var(--border);
  vertical-align: top;
}
th {
  background: #1f2937;
  color: var(--muted);
  font-weight: 600;
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
tr:last-child td { border-bottom: none; }
tr:hover td { background: rgba(96, 165, 250, 0.05); }
/* Wiki-style links rendered by markdown extension or shown as raw [[...]] */
.card p { max-width: none; }
::selection { background: var(--accent-dim); color: var(--heading); }

/* Header band — distinguish meta line from body copy */
.card > p:first-of-type {
  color: var(--muted);
  font-size: 14px;
  margin-bottom: 24px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--border);
}

/* Footer */
.footer {
  max-width: 760px;
  margin: 64px auto 0;
  padding-top: 24px;
  border-top: 1px solid var(--border);
  color: var(--muted);
  font-size: 12px;
  font-family: ui-sans-serif, -apple-system, "Segoe UI", Roboto, sans-serif;
  text-align: center;
}
"""


def render(md_path: Path) -> Path:
    """Render one markdown card to HTML next to it. Returns the html path."""
    md_text = md_path.read_text(encoding="utf-8")

    # Convert wiki-links [[name]] to inline italic span (target file may or may not exist)
    md_text = re.sub(
        r"\[\[([^\]]+)\]\]",
        lambda m: f'<span class="wikilink">{m.group(1)}</span>',
        md_text,
    )

    body = markdown.markdown(
        md_text,
        extensions=["tables", "fenced_code", "nl2br", "sane_lists"],
    )

    title_match = re.search(r"<h1>(.*?)</h1>", body)
    page_title = title_match.group(1) if title_match else md_path.stem

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{page_title}</title>
<style>{CSS}</style>
</head>
<body>
<article class="card">
{body}
</article>
<div class="footer">Semi-investor daily learning · Source: <code>{md_path.name}</code></div>
</body>
</html>
"""

    html_path = md_path.with_suffix(".html")
    html_path.write_text(html_doc, encoding="utf-8")
    return html_path


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0

    if argv[0] == "--all":
        cards = sorted(CONCEPTS.glob("*.md"))
        if not cards:
            print(f"No .md cards found in {CONCEPTS}")
            return 1
        for c in cards:
            out = render(c)
            print(f"Wrote {out}")
        return 0

    md = Path(argv[0])
    if not md.exists():
        print(f"Not found: {md}")
        return 1
    out = render(md)
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
