"""
Pull a transcript for a YouTube video using its own captions (no audio download,
no third-party website). Uses yt-dlp's caption fetch, preferring the json3 format
(pre-segmented, clean) and falling back to VTT.

Usage:
  python youtube_transcript.py <youtube_url> [--show SHOW] [--slug SLUG] [--lang en]

Defaults:
  --show : derived from the channel/uploader name (slugified)
  --slug : <upload_date>_<title_slug>  (matches the RSS pipeline convention)
  --lang : en   (also tries en-US / en-GB / auto-translated en)

Writes, matching transcribe_episode.py output shape:
  <Podcasts>/<show>/_transcripts/<slug>.txt
  <Podcasts>/<show>/_transcripts/<slug>.timestamped.txt
  <Podcasts>/<show>/_transcripts/<slug>.segments.json

Quality note: MANUAL (uploader) captions are used when present (clean). Otherwise
AUTO-generated captions are used — these are good but not whisper-grade; minor word
errors are expected. The chosen track + source is printed and recorded in the
segments.json header so downstream summaries know the provenance.
"""
import os, sys, re, json, glob, argparse, tempfile, shutil

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import transcripts_dir, slugify, log_line


def hms(seconds):
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f'{h:02d}:{m:02d}:{s:02d}'


def vtt_ts_to_sec(ts):
    # 00:01:02.345  ->  62.345
    parts = ts.split(':')
    parts = [float(p) for p in parts]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0]


def parse_json3(path):
    """YouTube json3 caption events -> list of {start, end, text}. Clean, no rolling dupes."""
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    out = []
    for ev in data.get('events', []):
        segs = ev.get('segs')
        if not segs:
            continue
        text = ''.join(seg.get('utf8', '') for seg in segs)
        text = re.sub(r'\s+', ' ', text).strip()
        if not text:
            continue
        start = ev.get('tStartMs', 0) / 1000.0
        end = start + ev.get('dDurationMs', 0) / 1000.0
        out.append({'start': start, 'end': end, 'text': text})
    return out


def parse_vtt(path):
    """Fallback VTT parser with rolling-duplicate dedup (auto-captions reveal word-by-word)."""
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    ts_re = re.compile(r'(\d{2}:\d{2}:\d{2}\.\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}\.\d{3})')
    raw = []
    for block in re.split(r'\n\s*\n', content):
        lines = block.strip().splitlines()
        m = idx = None
        for i, ln in enumerate(lines):
            mm = ts_re.search(ln)
            if mm:
                m, idx = mm, i
                break
        if m is None:
            continue
        start = vtt_ts_to_sec(m.group(1))
        end = vtt_ts_to_sec(m.group(2))
        text = ' '.join(lines[idx + 1:])
        text = re.sub(r'<[^>]+>', '', text)      # strip <c>/<00:00:00.000> inline tags
        text = re.sub(r'\s+', ' ', text).strip()
        if text:
            raw.append({'start': start, 'end': end, 'text': text})
    # dedup the rolling reveal: collapse identical / prefix-growth / subset cues
    out = []
    for cue in raw:
        if out:
            prev = out[-1]
            if cue['text'] == prev['text'] or prev['text'].startswith(cue['text']):
                prev['end'] = cue['end']
                continue
            if cue['text'].startswith(prev['text']):
                prev['text'] = cue['text']
                prev['end'] = cue['end']
                continue
        out.append(dict(cue))
    return out


def fetch_captions(url, lang, tmpdir):
    """Download captions via yt-dlp. Returns (info, caption_path, source) where
    source in {'manual','auto'}. Prefers manual subs, prefers json3 format."""
    import yt_dlp

    langs = [lang, f'{lang}-US', f'{lang}-GB', f'{lang}-orig', f'{lang}.*']
    ydl_opts = {
        'skip_download': True,
        'writesubtitles': True,
        'writeautomaticsub': True,
        'subtitleslangs': langs,
        'subtitlesformat': 'json3/vtt/best',
        'outtmpl': os.path.join(tmpdir, '%(id)s.%(ext)s'),
        'quiet': True,
        'no_warnings': True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)

    has_manual = bool(info.get('requested_subtitles')) and any(
        not (info.get('automatic_captions', {}).get(k)) is False
        for k in (info.get('subtitles') or {})
    )
    # Determine source by which dict the chosen lang came from
    manual_keys = set((info.get('subtitles') or {}).keys())
    chosen_lang = None
    for cand in langs:
        cand_base = cand.replace('.*', '')
        if cand_base in manual_keys:
            chosen_lang = cand_base
            break
    source = 'manual' if chosen_lang else 'auto'

    # Find the written caption file (prefer json3, then vtt)
    files = glob.glob(os.path.join(tmpdir, '*'))
    json3 = [f for f in files if f.endswith('.json3')]
    vtt = [f for f in files if f.endswith('.vtt')]
    cap = (json3 or vtt or [None])[0]
    return info, cap, source


def write_outputs(show, slug, segments, header):
    tdir = transcripts_dir(show)
    base = os.path.join(tdir, slug)

    plain = ' '.join(s['text'] for s in segments)
    with open(base + '.txt', 'w', encoding='utf-8') as f:
        f.write(plain + '\n')

    with open(base + '.timestamped.txt', 'w', encoding='utf-8') as f:
        for s in segments:
            f.write(f"[{hms(s['start'])}] {s['text']}\n")

    with open(base + '.segments.json', 'w', encoding='utf-8') as f:
        json.dump({'_source': header, 'segments': segments}, f, indent=2)

    return base, len(segments), len(plain)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('url')
    ap.add_argument('--show', default=None, help='Show folder (default: derived from channel)')
    ap.add_argument('--slug', default=None, help='Filename slug (default: <upload_date>_<title>)')
    ap.add_argument('--lang', default='en')
    args = ap.parse_args()

    tmpdir = tempfile.mkdtemp(prefix='ytcap_')
    try:
        info, cap, source = fetch_captions(args.url, args.lang, tmpdir)
        if not cap:
            print('ERROR: no captions available for this video in language '
                  f'"{args.lang}". Captions may be disabled, or try --lang <code>.')
            sys.exit(2)

        if cap.endswith('.json3'):
            segments = parse_json3(cap)
        else:
            segments = parse_vtt(cap)
        if not segments:
            print('ERROR: caption file fetched but parsed to 0 segments.')
            sys.exit(3)

        title = info.get('title') or info.get('id') or 'youtube'
        uploader = info.get('uploader') or info.get('channel') or 'YouTube'
        upload_date = info.get('upload_date') or ''      # YYYYMMDD
        date_part = (f'{upload_date[:4]}-{upload_date[4:6]}-{upload_date[6:]}'
                     if len(upload_date) == 8 else 'undated')

        show = args.show or slugify(uploader, maxlen=40)
        slug = args.slug or f'{date_part}_{slugify(title, maxlen=70)}'

        header = {
            'platform': 'youtube',
            'url': args.url,
            'video_id': info.get('id'),
            'title': title,
            'uploader': uploader,
            'upload_date': date_part,
            'duration_sec': info.get('duration'),
            'caption_source': source,          # 'manual' (clean) or 'auto' (approx)
            'caption_format': 'json3' if cap.endswith('.json3') else 'vtt',
            'lang': args.lang,
        }

        base, nseg, nchar = write_outputs(show, slug, segments, header)
        log_line(f'[youtube:{show}/{slug}] {source} captions, {nseg} segs, {nchar} chars')
        print('OK')
        print(f'  show     : {show}')
        print(f'  slug     : {slug}')
        print(f'  source   : {source} captions ({header["caption_format"]})'
              + ('  (clean)' if source == 'manual' else '  (auto — minor word errors expected)'))
        print(f'  segments : {nseg}   chars: {nchar}')
        print(f'  written  : {base}.txt / .timestamped.txt / .segments.json')
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == '__main__':
    main()
