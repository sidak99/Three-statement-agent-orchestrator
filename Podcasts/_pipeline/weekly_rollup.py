"""
Weekly podcast roll-up.

Consolidates the week's episodes (across every feed in feeds.py) into one HTML page so
the week can be reviewed at a glance -- a companion to the per-day scan_and_brief.py.

What it does (read-only -- never downloads or transcribes):
  - For each feed, pull RSS and select episodes published within the week window.
  - Cross-reference local _transcripts/ to flag which episodes were already transcribed
    by the daily scanner (and link the transcript).
  - Render _briefs/weekly_<week-ending>.html (+ weekly_latest.html) grouped by show.
  - Auto-open the page (mirrors the daily auto-open); pass --no-open to suppress.

Window:
  --week-ending YYYY-MM-DD   last day of the window (default: today)
  --days N                   window length in days (default: 7)

Idempotent + side-effect-free apart from writing the two HTML files. Safe to re-run.
"""
import os, sys, glob
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from feeds import FEEDS
from lib import (
    fetch_rss, parse_feed, slugify, transcripts_dir, fmt_duration,
    BRIEF_DIR, LOG_DIR, open_in_browser,
)


def _arg(flag, default=None):
    if flag in sys.argv:
        i = sys.argv.index(flag)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return default


def wlog(msg, week_end):
    os.makedirs(LOG_DIR, exist_ok=True)
    path = os.path.join(LOG_DIR, f'weekly_{week_end}.log')
    ts = datetime.now().strftime('%H:%M:%S')
    with open(path, 'a', encoding='utf-8') as f:
        f.write(f'[{ts}] {msg}\n')


def main():
    # --- window ---------------------------------------------------------------------
    week_end_str = _arg('--week-ending')
    if week_end_str:
        end_dt = datetime.strptime(week_end_str, '%Y-%m-%d').replace(tzinfo=timezone.utc)
    else:
        end_dt = datetime.now(timezone.utc)
    days = int(_arg('--days', '7'))
    # inclusive end-of-day boundary
    end_bound = end_dt.replace(hour=23, minute=59, second=59, microsecond=0)
    start_bound = (end_bound - timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)
    week_end = end_dt.strftime('%Y-%m-%d')
    week_start = start_bound.strftime('%Y-%m-%d')

    wlog(f'=== Weekly roll-up start (window {week_start} .. {week_end}, {days}d) ===', week_end)

    sections = []
    for feed in FEEDS:
        show = feed['show']
        try:
            xml = fetch_rss(feed['feed_url'])
            episodes = parse_feed(xml)
        except Exception as e:
            wlog(f'[{show}] FAIL fetch: {str(e)[:200]}', week_end)
            sections.append({'show': show, 'label': feed['label'], 'tier': feed['tier'],
                             'status': 'feed_error', 'error': str(e)[:200], 'episodes': []})
            continue

        in_window = []
        for ep in episodes:
            dt = ep.get('pub_dt')
            if dt is None:
                continue
            if start_bound <= dt <= end_bound:
                ep_slug = slugify(ep['title']) or slugify(ep['guid'])
                date_prefix = dt.strftime('%Y-%m-%d')
                file_slug = f"{date_prefix}_{ep_slug}"
                tdir = transcripts_dir(show)
                exact = os.path.join(tdir, file_slug + '.txt')
                # Feeds sometimes re-title an episode after we transcribed it, so an exact
                # slug match misses the file. Fall back to any transcript for that show
                # dated the same day (same-day collisions within one show are rare).
                same_day = sorted(glob.glob(os.path.join(tdir, date_prefix + '_*.txt')))
                tpath = exact if os.path.exists(exact) else (same_day[0] if same_day else None)
                ep['_transcribed'] = tpath is not None
                ep['_transcript_path'] = tpath
                ep['_date'] = date_prefix
                in_window.append(ep)

        wlog(f'[{show}] {len(in_window)} episode(s) in window '
             f'({sum(1 for e in in_window if e["_transcribed"])} transcribed)', week_end)
        sections.append({'show': show, 'label': feed['label'], 'tier': feed['tier'],
                         'status': 'ok', 'episodes': in_window})

    html = render(sections, week_start, week_end)
    os.makedirs(BRIEF_DIR, exist_ok=True)
    out_path = os.path.join(BRIEF_DIR, f'weekly_{week_end}.html')
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(html)
    latest = os.path.join(BRIEF_DIR, 'weekly_latest.html')
    with open(latest, 'w', encoding='utf-8') as f:
        f.write(html)
    wlog(f'weekly brief written: {out_path}', week_end)

    if '--no-open' not in sys.argv:
        open_in_browser(out_path)

    print(f'OK: weekly roll-up at {out_path}')
    return out_path


def render(sections, week_start, week_end):
    all_eps = [e for s in sections for e in s['episodes']]
    n_total = len(all_eps)
    n_transcribed = sum(1 for e in all_eps if e.get('_transcribed'))
    n_pending = n_total - n_transcribed
    n_errors = sum(1 for s in sections if s.get('status') == 'feed_error')

    cards = []
    # Shows with episodes first (most episodes first), then feed errors.
    ordered = sorted([s for s in sections if s['episodes']],
                     key=lambda s: len(s['episodes']), reverse=True)
    for s in ordered:
        ep_html = []
        for ep in sorted(s['episodes'], key=lambda e: e.get('pub_dt'), reverse=True):
            transcribed = ep.get('_transcribed')
            badge_cls = 'done' if transcribed else ('ask' if s['tier'] == 'ask' else 'pending')
            badge_txt = ('TRANSCRIBED' if transcribed
                         else ('ASK-TIER (not auto-transcribed)' if s['tier'] == 'ask'
                               else 'NOT TRANSCRIBED'))
            tlink = ''
            if ep.get('_transcript_path'):
                tp = ep['_transcript_path'].replace('\\', '/').replace('C:/', 'file:///C:/')
                tlink = f'<a class="tlink" href="{tp}">Open transcript</a>'
            mp3 = ep.get('mp3_url') or ''
            mp3link = f'<a class="tlink" href="{escape(mp3)}">MP3</a>' if mp3 else ''
            desc = escape(ep.get('description', '')[:280])
            if len(ep.get('description', '')) > 280:
                desc += '&hellip;'
            ep_html.append(f"""
  <div class="ep {badge_cls}">
    <div class="ep-head">
      <span class="ep-title">{escape(ep['title'])}</span>
      <span class="ep-meta">{escape(fmt_duration(ep.get('duration_sec')))} &middot; {escape(ep.get('_date',''))}</span>
    </div>
    <div class="ep-desc">{desc}</div>
    <div class="ep-foot">
      <span class="badge badge-{badge_cls}">{badge_txt}</span>
      {tlink}{mp3link}
    </div>
  </div>""")

        cards.append(f"""
<div class="show-card">
  <div class="show-head">
    <span class="show-label">{escape(s['label'])}</span>
    <span class="show-count">{len(s['episodes'])} ep{'s' if len(s['episodes'])!=1 else ''}</span>
  </div>
  {''.join(ep_html)}
</div>""")

    for s in [x for x in sections if x.get('status') == 'feed_error']:
        cards.append(f"""
<div class="show-card error">
  <div class="show-head"><span class="show-label">{escape(s['label'])}</span>
  <span class="badge badge-err">FEED ERROR</span></div>
  <div class="err">{escape(s.get('error',''))}</div>
</div>""")

    body = ''.join(cards) if cards else '<p class="empty">No episodes published in this window.</p>'

    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>Podcast Weekly Roll-up &mdash; week ending {week_end}</title>
<style>
*{{box-sizing:border-box}}
body{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;margin:0;background:#f5f5f7;color:#1d1d1f;line-height:1.5}}
header{{background:#1d1d1f;color:#fff;padding:24px 32px;border-bottom:4px solid #5e5ce6}}
header h1{{margin:0 0 6px;font-size:22px;font-weight:600}}
header .sub{{font-size:13px;color:#a0a0a8}}
.stats{{display:flex;gap:24px;margin-top:12px;font-size:12px}}
.stats span{{color:#c0c0c8}} .stats b{{color:#fff;font-weight:600}}
.wrap{{max-width:1000px;margin:0 auto;padding:24px 32px 60px}}
.show-card{{background:#fff;border-radius:10px;padding:18px 22px;margin-bottom:18px;border:1px solid #e8e8ed;box-shadow:0 1px 3px rgba(0,0,0,0.04)}}
.show-card.error{{border-left:4px solid #c62828}}
.show-head{{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;padding-bottom:10px;border-bottom:1px solid #ececf0}}
.show-label{{font-size:15px;font-weight:700}}
.show-count{{font-size:11px;color:#777;font-family:ui-monospace,monospace}}
.ep{{background:#fafafc;padding:12px 16px;border-radius:8px;margin-bottom:10px;border:1px solid #e8e8ed}}
.ep.done{{border-left:3px solid #34c759}}
.ep.pending{{border-left:3px solid #ff9500}}
.ep.ask{{border-left:3px solid #0066cc}}
.ep-head{{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:4px}}
.ep-title{{font-size:14px;font-weight:600;flex:1}}
.ep-meta{{font-size:11px;color:#777;font-family:ui-monospace,monospace;white-space:nowrap}}
.ep-desc{{font-size:12px;color:#555;margin-bottom:8px}}
.ep-foot{{display:flex;gap:10px;align-items:center;flex-wrap:wrap}}
.badge{{font-size:9px;font-weight:700;padding:3px 8px;border-radius:10px;text-transform:uppercase;letter-spacing:.04em}}
.badge-done{{background:#d4f5d4;color:#1a6b1a}}
.badge-pending{{background:#fff4d4;color:#8a5a00}}
.badge-ask{{background:#e3f0ff;color:#0050a0}}
.badge-err{{background:#ffd4d4;color:#a02020}}
.tlink{{font-size:11px;color:#0066cc;text-decoration:none}}
.err{{font-family:ui-monospace,monospace;font-size:11px;color:#c62828;background:#fff0f0;padding:6px 10px;border-radius:4px}}
.empty{{text-align:center;color:#777;padding:40px;font-style:italic}}
.footer{{max-width:1000px;margin:0 auto;padding:0 32px 50px;font-size:11px;color:#999;line-height:1.6}}
</style></head>
<body>
<header>
  <h1>Podcast Weekly Roll-up</h1>
  <div class="sub">Week ending {week_end} (window {week_start} &ndash; {week_end})</div>
  <div class="stats">
    <span>Episodes: <b>{n_total}</b></span>
    <span>Transcribed: <b>{n_transcribed}</b></span>
    <span>Not transcribed: <b>{n_pending}</b></span>
    <span>Feed errors: <b>{n_errors}</b></span>
  </div>
</header>
<div class="wrap">{body}</div>
<div class="footer">
  <b>Methodology.</b> Read-only weekly consolidation of every feed in <code>feeds.py</code>:
  episodes whose RSS publish date falls in the window above, grouped by show, newest first.
  &ldquo;Transcribed&rdquo; is verified against local <code>&lt;show&gt;/_transcripts/</code> output
  written by the daily scanner. This page does not download or transcribe anything. For a deep
  per-episode synthesis, run the <code>/podcast_summary</code> skill on a specific episode.
</div>
</body></html>
"""


def escape(s):
    if not s:
        return ''
    return (str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            .replace('"', '&quot;').replace("'", '&#39;'))


if __name__ == '__main__':
    main()
