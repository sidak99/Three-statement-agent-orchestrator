"""Apply pc/pa/pp diffs to src/app.jsx in place."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "src" / "app.jsx"
DIFFS = ROOT / "scripts" / "all_revisions.json"

d = json.loads(DIFFS.read_text(encoding="utf-8"))

# Combine into [(ticker, dim, old, new), ...]
changes = []
for x in d["pc_diffs"]:
    changes.append((x["t"], "pc", x["old_pc"], x["new_pc"]))
for x in d["pa_diffs"]:
    changes.append((x["t"], "pa", x["old"], x["new"]))
for x in d["pp_diffs"]:
    changes.append((x["t"], "pp", x["old"], x["new"]))

src = APP.read_text(encoding="utf-8")
applied, missing, mismatched = 0, [], []

for ticker, dim, old, new in changes:
    # Find the company entry: {t:"<ticker>",...,<dim>:"X",...,
    t_esc = re.escape(ticker)
    # Pattern matches the entire entry up to and including the dim field
    pat = re.compile(
        rf'(\{{t:"{t_esc}",[^}}]*?{dim}:")([A-Z])(")',
    )
    m = pat.search(src)
    if not m:
        missing.append((ticker, dim))
        continue
    found_old = m.group(2)
    if found_old != old:
        mismatched.append((ticker, dim, old, found_old))
        # apply anyway since rule may have been computed off slightly different baseline
    src = pat.sub(rf'\g<1>{new}\g<3>', src, count=1)
    applied += 1

APP.write_text(src, encoding="utf-8")
print(f"Applied {applied}/{len(changes)} changes")
if missing:
    print(f"MISSING ({len(missing)}):", missing[:10])
if mismatched:
    print(f"MISMATCHED baseline ({len(mismatched)}) — applied anyway:", mismatched[:10])
