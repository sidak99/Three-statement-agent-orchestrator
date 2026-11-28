"""Shared helpers for the podcast pipeline."""
import os, re, json, time, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
STATE_FILE = os.path.join(os.path.dirname(__file__), '_state', 'seen_episodes.json')
LOG_DIR = os.path.join(os.path.dirname(__file__), '_logs')
BRIEF_DIR = os.path.join(os.path.dirname(__file__), '_briefs')
FFMPEG_DIR = os.path.join(ROOT, '..', '.tools', 'ffmpeg')

UA = {'User-Agent': 'Mozilla/5.0 (compatible; PodcastPipeline/1.0)'}


def load_state():
    if not os.path.exists(STATE_FILE):
        return {}
    with open(STATE_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=2)


def slugify(s, maxlen=80):
    s = re.sub(r'[^\w\s-]', '', s).strip().replace(' ', '_')
    s = re.sub(r'_+', '_', s)
    return s[:maxlen]


def fetch_rss(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def parse_feed(xml_bytes):
    """Return list of {guid, title, pub_date, mp3_url, duration_sec, description}, newest first."""
    root = ET.fromstring(xml_bytes)
    channel = root.find('channel')
    if channel is None:
        return []
    out = []
    ns = {'itunes': 'http://www.itunes.com/dtds/podcast-1.0.dtd'}
    for item in channel.findall('item'):
        guid_el = item.find('guid')
        guid = (guid_el.text if guid_el is not None else None) or item.findtext('title') or ''
        title = item.findtext('title') or ''
        pub_date_str = item.findtext('pubDate') or ''
        try:
            pub_dt = parsedate_to_datetime(pub_date_str)
            if pub_dt.tzinfo is None:
                pub_dt = pub_dt.replace(tzinfo=timezone.utc)
        except Exception:
            pub_dt = None
        enc = item.find('enclosure')
        mp3_url = enc.get('url') if enc is not None else ''
        # Duration via itunes:duration
        dur_str = item.findtext('itunes:duration', namespaces=ns) or ''
        duration_sec = parse_duration(dur_str)
        desc = item.findtext('description') or ''
        out.append({
            'guid': guid.strip(),
            'title': title.strip(),
            'pub_date': pub_dt.isoformat() if pub_dt else '',
            'pub_dt': pub_dt,
            'mp3_url': mp3_url,
            'duration_sec': duration_sec,
            'description': desc[:2000],
        })
    out.sort(key=lambda e: e.get('pub_dt') or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return out


def parse_duration(s):
    if not s:
        return 0
    s = s.strip()
    if s.isdigit():
        return int(s)
    parts = s.split(':')
    try:
        parts = [int(p) for p in parts]
        if len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
        if len(parts) == 2:
            return parts[0] * 60 + parts[1]
    except ValueError:
        return 0
    return 0


def download_mp3(url, dest_path, timeout=600):
    """Stream download with progress to dest_path."""
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(dest_path, 'wb') as out:
        while True:
            chunk = resp.read(64 * 1024)
            if not chunk:
                break
            out.write(chunk)
    return os.path.getsize(dest_path)


def log_line(msg):
    today = datetime.now().strftime('%Y-%m-%d')
    os.makedirs(LOG_DIR, exist_ok=True)
    path = os.path.join(LOG_DIR, f'daily_{today}.log')
    ts = datetime.now().strftime('%H:%M:%S')
    with open(path, 'a', encoding='utf-8') as f:
        f.write(f'[{ts}] {msg}\n')


def episode_show_dir(show):
    return os.path.join(ROOT, show)


def raw_dir(show):
    p = os.path.join(episode_show_dir(show), '_raw')
    os.makedirs(p, exist_ok=True)
    return p


def transcripts_dir(show):
    p = os.path.join(episode_show_dir(show), '_transcripts')
    os.makedirs(p, exist_ok=True)
    return p


def fmt_duration(sec):
    if not sec:
        return '?'
    m, s = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    if h:
        return f'{h}h{m:02d}m'
    return f'{m}m'


def open_in_browser(path):
    """Open an HTML file in the default browser (Windows). Best-effort; logs on failure.

    The scheduled tasks run with an InteractiveToken, so os.startfile surfaces a real
    browser window in the user's session (same mechanism the AI-Daily Auto-Open task uses).
    """
    try:
        os.startfile(path)  # Windows-only; the pipeline is Windows-only
        log_line(f'opened in browser: {path}')
    except Exception as e:
        log_line(f'open-in-browser FAILED for {path}: {e}')
