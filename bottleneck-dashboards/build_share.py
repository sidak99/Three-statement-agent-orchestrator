"""Build a self-contained shareable HTML of the semi bottleneck dashboard.

Inlines bundle.js and pre-seeds localStorage with the live-refreshed snapshot
so recipients open the file and immediately see today's prices/multiples.
"""
import json
import os
import sys

PROJECT = r'C:\Users\SidSingh\alt-data\bottleneck-dashboards'
INDEX_PATH = os.path.join(PROJECT, 'static', 'index.html')
BUNDLE_PATH = os.path.join(PROJECT, 'static', 'bundle.js')
PAYLOAD_PATH = r'C:\Users\SidSingh\.claude\projects\C--Users-SidSingh-alt-data\10829a44-b39d-44d4-b6ae-46489646bee5\tool-results\mcp-playwright-browser_evaluate-1779094791692.txt'
OUT_PATH = os.path.join(PROJECT, 'semi-dashboard-2026-05-18.html')

with open(INDEX_PATH, 'r', encoding='utf-8') as f:
    html = f.read()
with open(BUNDLE_PATH, 'r', encoding='utf-8') as f:
    bundle = f.read()
with open(PAYLOAD_PATH, 'r', encoding='utf-8') as f:
    payload_text = f.read()

# Find the JS-string-literal line in the payload file (starts with `"{`, ends with `}"`).
json_string_literal = None
for raw_line in payload_text.split('\n'):
    s = raw_line.strip()
    if s.startswith('"{') and s.endswith('}"'):
        json_string_literal = s
        break
if not json_string_literal:
    print('Could not find JSON-string-literal in payload file', file=sys.stderr)
    sys.exit(1)

# Sanity-check: parse it
inner_json = json.loads(json_string_literal)
parsed = json.loads(inner_json)
n_tickers = len(parsed)
sample_ticker = next(iter(parsed))
print(f'Payload: {n_tickers} tickers, sample {sample_ticker} @ ${parsed[sample_ticker].get("price")}')

seed_script = f"""<script>
try {{
  localStorage.setItem('liveData', {json_string_literal});
}} catch(e) {{ console.warn('seed liveData failed', e); }}
</script>"""

# Inline bundle (escape any literal </script> just in case)
inline_bundle = bundle.replace('</script>', '<\\/script>')
bundle_script = f'<script>{inline_bundle}</script>'

# Replace the relative-path bundle tag and insert seed before it
old_tag = '<script src="/static/bundle.js"></script>'
if old_tag not in html:
    print(f'Could not find "{old_tag}" in index.html', file=sys.stderr)
    sys.exit(1)
html = html.replace(old_tag, seed_script + '\n  ' + bundle_script)

with open(OUT_PATH, 'w', encoding='utf-8') as f:
    f.write(html)

size_kb = os.path.getsize(OUT_PATH) / 1024
print(f'Wrote {OUT_PATH} ({size_kb:.0f} KB)')
