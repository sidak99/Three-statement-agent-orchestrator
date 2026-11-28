"""
Distillation layer for the podcast pipeline.

The daily scanner (scan_and_brief.py) downloads + transcribes episodes but STOPS at
the transcript — distilling a transcript into key takeaways + verbatim snippets needs
an LLM reading the full text, which a headless cron cannot do. This module is the
agent-in-the-loop bridge:

  1. `pending()`            — find transcripts that are READY but NOT yet distilled
                              (the agent's worklist).
  2. agent reads each transcript and authors a payload (takeaways + snippets).
  3. `render_episode()`     — write <show>/episodes/<slug>/{payload.json, dashboard.html, takeaways.md}.
  4. `build_index()`        — regenerate the distilled archive (_briefs/distilled_index.html),
                              newest-first, carrying the takeaways + snippets.

CLI:
  python distill.py pending                         # list ready-but-undistilled transcripts
  python distill.py render <show> <slug> <payload.json>
  python distill.py index                           # rebuild the distilled archive

Payload schema (same shape as the interactive /podcast_summary skill, so the two are
interchangeable; guest/host/themes/numbers are optional):
  {
    "show": str, "label": str?, "episode": str, "date": "YYYY-MM-DD", "duration": str?,
    "guest": str?, "host": str?,
    "overview": "<p>..</p>",            # raw HTML paragraph(s)
    "themes": [str, ...]?,
    "takeaways": [{"header": str, "detail": str}, ...],   # 6-9
    "snippets":  [{"topic": str, "speaker": str, "quote": str}, ...],  # 5-8 verbatim
    "numbers":   [str, ...]?,
    "methodology": ["<p>..</p>", ...]?
  }
"""
import os, sys, json, glob
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import ROOT, BRIEF_DIR, transcripts_dir, episode_show_dir, log_line

# A transcript shorter than this is treated as not-yet-complete (still transcribing / failed).
MIN_TRANSCRIPT_BYTES = 2000


# ---------------------------------------------------------------- paths
def episodes_dir(show):
    p = os.path.join(episode_show_dir(show), 'episodes')
    os.makedirs(p, exist_ok=True)
    return p


def episode_dir(show, slug):
    p = os.path.join(episodes_dir(show), slug)
    os.makedirs(p, exist_ok=True)
    return p


def payload_path(show, slug):
    return os.path.join(episodes_dir(show), slug, 'payload.json')


def transcript_path(show, slug):
    return os.path.join(transcripts_dir(show), f'{slug}.txt')


def is_distilled(show, slug):
    return os.path.exists(payload_path(show, slug))


def load_payload(show, slug):
    p = payload_path(show, slug)
    if not os.path.exists(p):
        return None
    try:
        with open(p, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


# ---------------------------------------------------------------- discovery
def _all_shows():
    """Show folders are the dirs under Podcasts/ that have a _transcripts subfolder."""
    out = []
    for name in sorted(os.listdir(ROOT)):
        d = os.path.join(ROOT, name)
        if os.path.isdir(d) and name not in ('_pipeline', 'themes') and not name.startswith('_') \
           and os.path.isdir(os.path.join(d, '_transcripts')):
            out.append(name)
    return out


def _slug_to_title(slug):
    """'2026-06-21_The_Walt_Disney_Company' -> ('2026-06-21', 'The Walt Disney Company')."""
    date = ''
    rest = slug
    if len(slug) >= 10 and slug[:4].isdigit() and slug[4] == '-':
        date, rest = slug[:10], slug[11:]
    title = rest.replace('_', ' ').strip()
    return date, title


def pending(show=None):
    """Return [{show, slug, transcript_path, bytes, date, title}] for transcripts that are
    complete (>= MIN_TRANSCRIPT_BYTES) but have no distilled payload yet."""
    shows = [show] if show else _all_shows()
    out = []
    for sh in shows:
        tdir = transcripts_dir(sh)
        for tx in sorted(glob.glob(os.path.join(tdir, '*.txt'))):
            base = os.path.basename(tx)
            if base.endswith('.timestamped.txt'):
                continue
            slug = base[:-4]  # strip .txt
            try:
                size = os.path.getsize(tx)
            except OSError:
                continue
            if size < MIN_TRANSCRIPT_BYTES:
                continue  # still transcribing / empty
            if is_distilled(sh, slug):
                continue
            date, title = _slug_to_title(slug)
            out.append({'show': sh, 'slug': slug, 'transcript_path': tx,
                        'bytes': size, 'date': date, 'title': title})
    # newest first by date prefix, then by slug
    out.sort(key=lambda r: (r['date'], r['slug']), reverse=True)
    return out


# ---------------------------------------------------------------- write
REQUIRED_KEYS = ('episode', 'takeaways', 'snippets')


def save_payload(show, slug, payload):
    missing = [k for k in REQUIRED_KEYS if not payload.get(k)]
    if missing:
        raise ValueError(f'payload missing required keys: {missing}')
    payload.setdefault('show', show)
    payload.setdefault('slug', slug)
    d, t = _slug_to_title(slug)
    payload.setdefault('date', d)
    payload.setdefault('episode', t)
    payload['distilled_at'] = datetime.now().strftime('%Y-%m-%d %H:%M')
    episode_dir(show, slug)  # ensure <show>/episodes/<slug>/ exists
    with open(payload_path(show, slug), 'w', encoding='utf-8') as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    return payload_path(show, slug)


def render_episode(show, slug, payload):
    """Persist payload.json + dashboard.html + takeaways.md for one episode."""
    save_payload(show, slug, payload)
    ed = episode_dir(show, slug)
    # dashboard.html
    with open(os.path.join(ed, 'dashboard.html'), 'w', encoding='utf-8') as f:
        f.write(_episode_html(payload))
    # takeaways.md (machine/L2-friendly)
    with open(os.path.join(ed, 'takeaways.md'), 'w', encoding='utf-8') as f:
        f.write(_takeaways_md(payload))
    log_line(f'[distill:{show}/{slug}] rendered episode dashboard + takeaways.md')
    return ed


# ---------------------------------------------------------------- render helpers
def esc(s):
    if not s:
        return ''
    return (str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            .replace('"', '&quot;').replace("'", '&#39;'))


def _takeaways_html(payload, heading_level='h3'):
    """Inline takeaways + snippets block — shared by the episode page, the daily brief and the index."""
    parts = []
    if payload.get('overview'):
        parts.append(f'<div class="ov">{payload["overview"]}</div>')  # raw HTML <p>
    if payload.get('themes'):
        chips = ''.join(f'<span class="chip">{esc(t)}</span>' for t in payload['themes'])
        parts.append(f'<div class="chips">{chips}</div>')
    tk = payload.get('takeaways') or []
    if tk:
        items = ''.join(
            f'<li><b>{esc(t.get("header",""))}</b> — {esc(t.get("detail",""))}</li>' for t in tk)
        parts.append(f'<div class="blk"><{heading_level}>Key takeaways</{heading_level}><ul class="tk">{items}</ul></div>')
    sn = payload.get('snippets') or []
    if sn:
        items = ''.join(
            f'<blockquote class="snip"><span class="q">“{esc(s.get("quote",""))}”</span>'
            f'<span class="attr">— {esc(s.get("speaker","?"))}'
            f'{(" · " + esc(s.get("topic"))) if s.get("topic") else ""}</span></blockquote>' for s in sn)
        parts.append(f'<div class="blk"><{heading_level}>Key snippets</{heading_level}>{items}</div>')
    nums = payload.get('numbers') or []
    if nums:
        items = ''.join(f'<li>{esc(n)}</li>' for n in nums)
        parts.append(f'<div class="blk"><{heading_level}>Numbers &amp; named facts</{heading_level}><ul class="nums">{items}</ul></div>')
    return ''.join(parts)


_STYLE = """
*{box-sizing:border-box}
body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;margin:0;background:#f5f5f7;color:#1d1d1f;line-height:1.55}
header{background:#1d1d1f;color:#fff;padding:24px 32px;border-bottom:4px solid #0066cc}
header h1{margin:0 0 6px;font-size:22px;font-weight:600}
header .sub{font-size:13px;color:#a0a0a8}
.wrap{max-width:1000px;margin:0 auto;padding:24px 32px 60px}
.card{background:#fff;border-radius:10px;padding:18px 22px;margin-bottom:18px;border:1px solid #e8e8ed;box-shadow:0 1px 3px rgba(0,0,0,.04)}
.ep-h{display:flex;justify-content:space-between;align-items:baseline;gap:12px;border-bottom:1px solid #ececf0;padding-bottom:10px;margin-bottom:12px}
.ep-t{font-size:17px;font-weight:700}
.ep-m{font-size:11px;color:#777;font-family:ui-monospace,monospace;white-space:nowrap}
.ep-show{font-size:12px;color:#0066cc;font-weight:600;margin-bottom:2px}
.ov{font-size:13px;color:#444;margin-bottom:10px}
.ov p{margin:.3em 0}
.chips{margin-bottom:12px}
.chip{display:inline-block;background:#eef2f7;color:#33415c;font-size:11px;padding:3px 9px;border-radius:12px;margin:0 5px 5px 0}
.blk{margin:12px 0}
h3{font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:#86868b;margin:0 0 8px}
ul.tk{margin:0;padding-left:20px}
ul.tk li{font-size:13.5px;margin:6px 0}
ul.nums{margin:0;padding-left:20px;columns:2;font-size:12.5px;color:#444}
blockquote.snip{margin:8px 0;padding:8px 14px;border-left:3px solid #0066cc;background:#fafafc;border-radius:0 6px 6px 0}
blockquote.snip .q{display:block;font-size:13px;color:#1d1d1f}
blockquote.snip .attr{display:block;font-size:11px;color:#86868b;margin-top:4px;font-weight:600}
.links{font-size:11px;margin-top:10px}
.links a{color:#0066cc;text-decoration:none;margin-right:14px}
.empty{text-align:center;color:#777;padding:40px;font-style:italic}
"""


def _episode_html(payload):
    title = esc(payload.get('episode', ''))
    show = esc(payload.get('label') or payload.get('show', ''))
    meta = ' · '.join([x for x in [esc(payload.get('date', '')), esc(payload.get('duration', '')),
                                   esc(payload.get('guest', ''))] if x])
    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>{title}</title><style>{_STYLE}</style></head>
<body>
<header><h1>{title}</h1><div class="sub">{show}{(' · ' + meta) if meta else ''}</div></header>
<div class="wrap"><div class="card">{_takeaways_html(payload)}</div></div>
</body></html>"""


def _takeaways_md(payload):
    lines = [f"# {payload.get('episode','')}",
             f"_{payload.get('label') or payload.get('show','')} · {payload.get('date','')}_", ""]
    if payload.get('takeaways'):
        lines.append("## Key takeaways")
        for t in payload['takeaways']:
            lines.append(f"- **{t.get('header','')}** — {t.get('detail','')}")
        lines.append("")
    if payload.get('snippets'):
        lines.append("## Key snippets")
        for s in payload['snippets']:
            topic = f" ({s.get('topic')})" if s.get('topic') else ""
            lines.append(f"> \"{s.get('quote','')}\" — {s.get('speaker','?')}{topic}")
        lines.append("")
    if payload.get('numbers'):
        lines.append("## Numbers & named facts")
        for n in payload['numbers']:
            lines.append(f"- {n}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- distilled archive index
def build_index():
    """Scan every <show>/episodes/*/payload.json, render the distilled archive newest-first."""
    rows = []
    for sh in _all_shows():
        for pj in glob.glob(os.path.join(episodes_dir(sh), '*', 'payload.json')):
            try:
                with open(pj, 'r', encoding='utf-8') as f:
                    p = json.load(f)
            except Exception:
                continue
            rows.append(p)
    rows.sort(key=lambda p: (p.get('date', ''), p.get('distilled_at', '')), reverse=True)

    cards = []
    for p in rows:
        meta = ' · '.join([x for x in [esc(p.get('date', '')), esc(p.get('duration', '')),
                                       esc(p.get('guest', ''))] if x])
        cards.append(f"""<div class="card">
  <div class="ep-h"><div><div class="ep-show">{esc(p.get('label') or p.get('show',''))}</div>
    <span class="ep-t">{esc(p.get('episode',''))}</span></div>
    <span class="ep-m">{meta}</span></div>
  {_takeaways_html(p)}
</div>""")
    body = ''.join(cards) if cards else '<p class="empty">No distilled episodes yet. Run <code>distill.py pending</code>.</p>'
    today = datetime.now().strftime('%Y-%m-%d')
    html = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>Podcast Takeaways — distilled archive</title><style>{_STYLE}</style></head>
<body>
<header><h1>Podcast Takeaways — distilled archive</h1>
<div class="sub">{len(rows)} episode(s) distilled · rebuilt {today}</div></header>
<div class="wrap">{body}</div>
</body></html>"""
    os.makedirs(BRIEF_DIR, exist_ok=True)
    out = os.path.join(BRIEF_DIR, 'distilled_index.html')
    with open(out, 'w', encoding='utf-8') as f:
        f.write(html)
    return out, len(rows)


# ---------------------------------------------------------------- CLI
def _cli():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    cmd = sys.argv[1]
    if cmd == 'pending':
        show = sys.argv[2] if len(sys.argv) > 2 else None
        rows = pending(show)
        os.makedirs(os.path.join(os.path.dirname(__file__), '_state'), exist_ok=True)
        qpath = os.path.join(os.path.dirname(__file__), '_state', 'distill_queue.json')
        with open(qpath, 'w', encoding='utf-8') as f:
            json.dump(rows, f, indent=2)
        print(f'{len(rows)} transcript(s) ready to distill (no payload yet):\n')
        for r in rows:
            print(f"  [{r['show']}] {r['slug']}  ({r['bytes']//1024} KB)")
        print(f'\nworklist written: {qpath}')
        print('Agent: read each transcript_path, author a payload, then '
              '`python distill.py render <show> <slug> <payload.json>`.')
    elif cmd == 'render':
        show, slug, ppath = sys.argv[2], sys.argv[3], sys.argv[4]
        with open(ppath, 'r', encoding='utf-8') as f:
            payload = json.load(f)
        ed = render_episode(show, slug, payload)
        out, n = build_index()
        print(f'OK: episode dashboard at {ed}')
        print(f'OK: index rebuilt ({n} episodes) at {out}')
    elif cmd == 'index':
        out, n = build_index()
        print(f'OK: distilled index rebuilt ({n} episodes) at {out}')
    else:
        print(f'unknown command: {cmd}'); print(__doc__); sys.exit(1)


if __name__ == '__main__':
    _cli()
