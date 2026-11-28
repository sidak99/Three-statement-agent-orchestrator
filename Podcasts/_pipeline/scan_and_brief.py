"""
Daily podcast scanner.

For each feed in feeds.py:
  - Pull RSS
  - Find episodes not yet in state
  - "always" tier: download MP3 + queue background transcription
  - "ask" tier: just log to today's brief
  - Update state
  - Render HTML brief at _briefs/daily_<date>.html

Idempotent: safe to re-run; only acts on episodes not already in seen_episodes.json.
"""
import os, sys, subprocess, json
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from feeds import FEEDS
from lib import (
    load_state, save_state, fetch_rss, parse_feed, slugify, download_mp3,
    log_line, raw_dir, transcripts_dir, fmt_duration, BRIEF_DIR, open_in_browser
)
import distill  # distillation layer (takeaways + snippets from completed transcripts)

SUMMARY_STATE = os.path.join(os.path.dirname(__file__), '_state', 'last_summary.json')

PYTHON_EXE = sys.executable


def main():
    state = load_state()
    today = datetime.now().strftime('%Y-%m-%d')
    log_line(f'=== Daily scan start ===')

    summary = []  # rows for the brief

    for feed in FEEDS:
        show = feed['show']
        log_line(f'[{show}] fetching {feed["feed_url"]}')
        try:
            xml = fetch_rss(feed['feed_url'])
            episodes = parse_feed(xml)
        except Exception as e:
            log_line(f'[{show}] FAIL fetch: {e}')
            summary.append({'show': show, 'label': feed['label'], 'status': 'feed_error',
                           'error': str(e)[:200], 'tier': feed['tier'], 'episodes': []})
            continue

        seen = set(state.get(show, []))
        new_eps = [e for e in episodes if e['guid'] and e['guid'] not in seen]
        log_line(f'[{show}] {len(episodes)} eps in feed, {len(new_eps)} new')

        # Only act on the most-recent N new eps (cap to avoid backfill flooding)
        CAP = 3
        if len(new_eps) > CAP:
            log_line(f'[{show}] capping new-eps at {CAP} (had {len(new_eps)} new — backfill skip)')
            new_eps = new_eps[:CAP]

        # Special-case first run: if state is empty for this show, just mark the most-recent ep
        # as seen WITHOUT processing (so we don't re-process the inaugural Gavin Baker episode etc.)
        first_run = show not in state
        if first_run:
            log_line(f'[{show}] FIRST RUN — marking all {len(episodes)} current eps as seen; not processing')
            state[show] = [e['guid'] for e in episodes if e['guid']]
            summary.append({'show': show, 'label': feed['label'], 'status': 'first_run_seeded',
                           'tier': feed['tier'], 'episodes': []})
            continue

        show_summary = {'show': show, 'label': feed['label'], 'status': 'ok',
                        'tier': feed['tier'], 'episodes': []}

        for ep in new_eps:
            if not ep['mp3_url']:
                log_line(f'[{show}] skip ep "{ep["title"][:60]}" — no MP3 url')
                continue

            ep_slug = slugify(ep['title']) or slugify(ep['guid'])
            date_prefix = (ep['pub_dt'].strftime('%Y-%m-%d') if ep['pub_dt'] else 'unknown')
            file_slug = f"{date_prefix}_{ep_slug}"

            ep_entry = {
                'guid': ep['guid'],
                'title': ep['title'],
                'pub_date': ep['pub_date'],
                'duration_sec': ep['duration_sec'],
                'duration_label': fmt_duration(ep['duration_sec']),
                'mp3_url': ep['mp3_url'],
                'description': ep['description'][:600],
                'file_slug': file_slug,
                'tier': feed['tier'],
                'relevance_hint': feed['relevance_hint'],
            }

            if feed['tier'] == 'always':
                # Download MP3
                mp3_path = os.path.join(raw_dir(show), f'{file_slug}.mp3')
                if not os.path.exists(mp3_path):
                    try:
                        log_line(f'[{show}] downloading "{ep["title"][:60]}"')
                        size = download_mp3(ep['mp3_url'], mp3_path)
                        log_line(f'[{show}] downloaded {size//1024//1024} MB')
                    except Exception as e:
                        log_line(f'[{show}] download FAIL: {e}')
                        ep_entry['status'] = 'download_failed'
                        ep_entry['error'] = str(e)[:200]
                        show_summary['episodes'].append(ep_entry)
                        continue
                ep_entry['mp3_path'] = mp3_path

                # Queue background transcription via subprocess (fire-and-forget)
                txt_path = os.path.join(transcripts_dir(show), f'{file_slug}.txt')
                if not os.path.exists(txt_path):
                    cmd = [PYTHON_EXE, os.path.join(os.path.dirname(__file__), 'transcribe_episode.py'),
                           '--show', show, '--slug', file_slug]
                    log_line(f'[{show}] launching background transcribe for {file_slug}')
                    log_path = os.path.join(os.path.dirname(__file__), '_logs',
                                           f'transcribe_{show}_{file_slug}.log')
                    log_f = open(log_path, 'w', encoding='utf-8')
                    # On Windows, use CREATE_NEW_PROCESS_GROUP + DETACHED_PROCESS so this survives
                    DETACHED_PROCESS = 0x00000008
                    CREATE_NEW_PROCESS_GROUP = 0x00000200
                    flags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
                    subprocess.Popen(cmd, stdout=log_f, stderr=subprocess.STDOUT,
                                     creationflags=flags)
                    ep_entry['status'] = 'transcribing'
                    ep_entry['transcribe_log'] = log_path
                else:
                    ep_entry['status'] = 'already_transcribed'
                ep_entry['transcript_path'] = txt_path
            else:
                # Ask tier — just note in brief
                ep_entry['status'] = 'awaiting_review'
                ep_entry['greenlight_cmd'] = (
                    f'python {os.path.join(os.path.dirname(__file__), "greenlight_episode.py")} '
                    f'--show {show} --guid "{ep["guid"]}"'
                )

            show_summary['episodes'].append(ep_entry)
            # Mark seen
            state.setdefault(show, []).append(ep['guid'])

        summary.append(show_summary)

    save_state(state)
    log_line(f'state saved with {sum(len(v) for v in state.values())} seen episodes total')

    # Persist the scan summary so rebuild_brief.py can re-render with distilled takeaways
    # once the (async) transcriptions complete and the agent distills them.
    try:
        os.makedirs(os.path.dirname(SUMMARY_STATE), exist_ok=True)
        with open(SUMMARY_STATE, 'w', encoding='utf-8') as f:
            json.dump({'today': today, 'summary': summary}, f, indent=2)
    except Exception as e:
        log_line(f'WARN: could not persist summary: {e}')

    # Render HTML brief
    brief_path = os.path.join(BRIEF_DIR, f'daily_{today}.html')
    os.makedirs(BRIEF_DIR, exist_ok=True)
    html = render_brief(summary, today)
    with open(brief_path, 'w', encoding='utf-8') as f:
        f.write(html)
    log_line(f'brief written: {brief_path}')

    # Also write latest.html as a stable path
    latest_path = os.path.join(BRIEF_DIR, 'latest.html')
    with open(latest_path, 'w', encoding='utf-8') as f:
        f.write(html)

    # Auto-open the brief so it isn't missed (mirrors AI-Daily Auto-Open). Pass --no-open
    # to suppress (e.g. an idempotent re-run from a terminal that shouldn't pop a tab).
    if '--no-open' not in sys.argv:
        open_in_browser(brief_path)

    print(f'OK: brief at {brief_path}')
    return brief_path


def render_brief(summary, today):
    n_always_new = sum(len([e for e in s['episodes'] if e.get('tier') == 'always'])
                       for s in summary if s.get('episodes'))
    n_ask_new = sum(len([e for e in s['episodes'] if e.get('tier') == 'ask'])
                    for s in summary if s.get('episodes'))
    n_first_run = sum(1 for s in summary if s.get('status') == 'first_run_seeded')
    n_errors = sum(1 for s in summary if s.get('status') == 'feed_error')

    sections = []
    for s in summary:
        if s.get('status') == 'feed_error':
            sections.append(f"""
<div class="feed-card error">
  <div class="feed-head">
    <span class="feed-label">{escape(s['label'])}</span>
    <span class="badge badge-error">FEED ERROR</span>
  </div>
  <div class="error-msg">{escape(s.get('error', ''))}</div>
</div>""")
            continue

        if s.get('status') == 'first_run_seeded':
            sections.append(f"""
<div class="feed-card seeded">
  <div class="feed-head">
    <span class="feed-label">{escape(s['label'])}</span>
    <span class="badge badge-seeded">FIRST RUN — seeded, no action</span>
  </div>
</div>""")
            continue

        if not s.get('episodes'):
            continue

        ep_cards = []
        for ep in s['episodes']:
            status_class = {
                'transcribing': 'transcribing',
                'already_transcribed': 'done',
                'awaiting_review': 'ask',
                'download_failed': 'error',
            }.get(ep.get('status', ''), '')
            status_label = {
                'transcribing': 'TRANSCRIBING (background)',
                'already_transcribed': 'TRANSCRIBED',
                'awaiting_review': 'AWAITING YOUR GREENLIGHT',
                'download_failed': 'DOWNLOAD FAILED',
            }.get(ep.get('status', ''), ep.get('status', '?').upper())

            cmd_block = ''
            if ep.get('status') == 'awaiting_review':
                cmd_block = f'<div class="cmd">To process: <code>{escape(ep["greenlight_cmd"])}</code></div>'

            transcript_block = ''
            if ep.get('transcript_path'):
                tp = ep['transcript_path'].replace('\\', '/').replace('C:/', 'file:///C:/')
                transcript_block = f'<div class="transcript-link"><a href="{tp}">Open transcript</a></div>'

            # Distilled takeaways + snippets — inline when this episode has been distilled.
            payload = distill.load_payload(s['show'], ep.get('file_slug', '')) if ep.get('file_slug') else None
            distilled_block = ''
            if payload:
                status_class = 'distilled'
                status_label = 'DISTILLED'
                desc_block = ''  # the distilled overview replaces the RSS blurb
                distilled_block = f'<div class="distilled">{distill._takeaways_html(payload, heading_level="h4")}</div>'
            else:
                desc = escape(ep.get('description', '')[:400])
                desc_block = f'<div class="ep-desc">{desc}{("…" if len(ep.get("description", "")) > 400 else "")}</div>'

            ep_cards.append(f"""
<div class="ep-card {status_class}">
  <div class="ep-head">
    <span class="ep-title">{escape(ep['title'])}</span>
    <span class="ep-meta">{escape(ep.get('duration_label', '?'))} · {escape((ep.get('pub_date') or '')[:10])}</span>
  </div>
  <div class="ep-hint">{escape(ep.get('relevance_hint', ''))}</div>
  {desc_block}
  <div class="badges">
    <span class="badge badge-status-{status_class}">{status_label}</span>
    <span class="badge badge-tier-{ep.get('tier', '')}">{escape(ep.get('tier', '').upper())}</span>
  </div>
  {cmd_block}
  {transcript_block}
  {distilled_block}
</div>""")

        tier_label = 'AUTO-TRANSCRIBED' if s['episodes'][0]['tier'] == 'always' else 'ASK TIER'
        sections.append(f"""
<div class="feed-card">
  <div class="feed-head">
    <span class="feed-label">{escape(s['label'])}</span>
    <span class="badge badge-tier-{s['episodes'][0]['tier']}">{tier_label}</span>
  </div>
  {''.join(ep_cards)}
</div>""")

    body = ''.join(sections) if sections else '<p class="empty">No new episodes today.</p>'

    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>Podcast Brief — {today}</title>
<style>
*{{box-sizing:border-box}}
body{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;margin:0;background:#f5f5f7;color:#1d1d1f;line-height:1.5}}
header{{background:#1d1d1f;color:#fff;padding:24px 32px;border-bottom:4px solid #0066cc}}
header h1{{margin:0 0 6px;font-size:22px;font-weight:600}}
header .sub{{font-size:13px;color:#a0a0a8}}
.stats{{display:flex;gap:24px;margin-top:12px;font-size:12px}}
.stats span{{color:#c0c0c8}}
.stats b{{color:#fff;font-weight:600}}
.wrap{{max-width:1000px;margin:0 auto;padding:24px 32px 60px}}
.feed-card{{background:#fff;border-radius:10px;padding:18px 22px;margin-bottom:18px;border:1px solid #e8e8ed;box-shadow:0 1px 3px rgba(0,0,0,0.04)}}
.feed-card.error{{border-left:4px solid #c62828}}
.feed-card.seeded{{border-left:4px solid #aaa;opacity:.75}}
.feed-head{{display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;padding-bottom:10px;border-bottom:1px solid #ececf0}}
.feed-label{{font-size:15px;font-weight:700;color:#1d1d1f}}
.ep-card{{background:#fafafc;padding:12px 16px;border-radius:8px;margin-bottom:10px;border:1px solid #e8e8ed}}
.ep-card.transcribing{{border-left:3px solid #ff9500}}
.ep-card.done{{border-left:3px solid #34c759}}
.ep-card.ask{{border-left:3px solid #0066cc}}
.ep-card.error{{border-left:3px solid #c62828}}
.ep-head{{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:4px}}
.ep-title{{font-size:14px;font-weight:600;color:#1d1d1f;flex:1}}
.ep-meta{{font-size:11px;color:#777;font-family:ui-monospace,monospace;white-space:nowrap}}
.ep-hint{{font-size:11px;color:#0066cc;font-style:italic;margin-bottom:6px}}
.ep-desc{{font-size:12px;color:#555;margin-bottom:8px}}
.badges{{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px}}
.badge{{font-size:9px;font-weight:700;padding:3px 8px;border-radius:10px;text-transform:uppercase;letter-spacing:.04em}}
.badge-tier-always{{background:#d4f5d4;color:#1a6b1a}}
.badge-tier-ask{{background:#e3f0ff;color:#0050a0}}
.badge-status-transcribing{{background:#fff4d4;color:#8a5a00}}
.badge-status-done{{background:#d4f5d4;color:#1a6b1a}}
.badge-status-ask{{background:#e3f0ff;color:#0050a0}}
.badge-status-error{{background:#ffd4d4;color:#a02020}}
.badge-error{{background:#ffd4d4;color:#a02020}}
.badge-seeded{{background:#e8e8ed;color:#555}}
.cmd{{background:#1d1d1f;color:#c0e0ff;padding:8px 12px;border-radius:6px;font-family:ui-monospace,monospace;font-size:11px;margin-top:6px}}
.cmd code{{color:#a0e0ff}}
.transcript-link{{font-size:11px;margin-top:4px}}
.transcript-link a{{color:#0066cc;text-decoration:none}}
.empty{{text-align:center;color:#777;padding:40px;font-style:italic}}
.error-msg{{font-family:ui-monospace,monospace;font-size:11px;color:#c62828;background:#fff0f0;padding:6px 10px;border-radius:4px}}
.ep-card.distilled{{border-left:3px solid #5856d6}}
.badge-status-distilled{{background:#e8e6ff;color:#4b3fc4}}
.distilled{{margin-top:10px;border-top:1px solid #ececf0;padding-top:8px}}
.distilled .ov{{font-size:12.5px;color:#444;margin-bottom:8px}}
.distilled .ov p{{margin:.3em 0}}
.distilled .chips{{margin-bottom:8px}}
.distilled .chip{{display:inline-block;background:#eef2f7;color:#33415c;font-size:10px;padding:2px 8px;border-radius:11px;margin:0 4px 4px 0}}
.distilled .blk{{margin:10px 0}}
.distilled h4{{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:#86868b;margin:0 0 6px}}
.distilled ul.tk{{margin:0;padding-left:18px}}
.distilled ul.tk li{{font-size:12.5px;margin:5px 0}}
.distilled ul.nums{{margin:0;padding-left:18px;font-size:11.5px;color:#555}}
.distilled blockquote.snip{{margin:6px 0;padding:6px 12px;border-left:3px solid #0066cc;background:#fff;border-radius:0 6px 6px 0}}
.distilled blockquote.snip .q{{display:block;font-size:12px;color:#1d1d1f}}
.distilled blockquote.snip .attr{{display:block;font-size:10px;color:#86868b;margin-top:3px;font-weight:600}}
</style></head>
<body>
<header>
  <h1>Podcast Brief — {today}</h1>
  <div class="sub">Daily scan: 8 feeds across always/ask tiers</div>
  <div class="stats">
    <span>New (auto): <b>{n_always_new}</b></span>
    <span>New (ask): <b>{n_ask_new}</b></span>
    <span>First-run seeded: <b>{n_first_run}</b></span>
    <span>Feed errors: <b>{n_errors}</b></span>
  </div>
</header>
<div class="wrap">{body}</div>
</body></html>
"""


def escape(s):
    if not s:
        return ''
    return (str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            .replace('"', '&quot;').replace("'", '&#39;'))


if __name__ == '__main__':
    main()
