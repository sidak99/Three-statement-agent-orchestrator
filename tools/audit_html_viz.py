"""audit_html_viz.py — pre-submit consistency audit for self-contained HTML deliverables
that contain BOTH Chart.js charts and HTML tables.

Catches the failure class that shipped a wrong MZTI exhibit (2026-06-10): a chart that
rendered inconsistently with its own table. Two checks:

  CHECK 1 (config lint, FAILS the run) — deterministic Chart.js gotchas:
    1a. line dataset on a `stacked:true` axis without a separate non-stacked yAxisID
        (lines get cumulatively stacked -> do NOT sit at their true values).
    1b. a dataset `data` array whose length != the chart's `labels` length.
    1c. duplicate <canvas id="..."> in the document.

  CHECK 2 (tie-out, WARNS only) — chart<->table numeric drift:
    For JS arrays whose name implies a scenario/headline series
    (net|base|bull|bear|scenario|implied|nowcast), every value should appear in some
    HTML table cell. Flags values present in the chart but absent from every table.

ADVISORY, NOT EXHAUSTIVE. A clean run does not prove correctness — still visually
confirm the rendered chart matches the table. Usage:  python tools/audit_html_viz.py <file.html>
Exit code 1 if any CHECK-1 flag, else 0.
"""
import re, sys
from pathlib import Path

MINUS = "−"  # unicode minus used in HTML

def _match_brace(s, i):
    """Given index i of an opening { or [, return index just past the matching close."""
    open_c = s[i]; close_c = "}" if open_c == "{" else "]"
    depth = 0; instr = None
    while i < len(s):
        c = s[i]
        if instr:
            if c == instr and s[i-1] != "\\": instr = None
        elif c in "'\"": instr = c
        elif c in "{[": depth += 1
        elif c in "}]":
            depth -= 1
            if depth == 0: return i + 1
        i += 1
    return len(s)

def _top_level_objects(arr_body):
    """Yield each top-level {...} object substring inside an array body."""
    i = 0
    while i < len(arr_body):
        if arr_body[i] == "{":
            j = _match_brace(arr_body, i)
            yield arr_body[i:j]; i = j
        else:
            i += 1

def _nums(text):
    """All numbers in a blob, normalized (unicode minus -> -), abs-rounded to 1dp set."""
    t = text.replace(MINUS, "-")
    out = set()
    for m in re.findall(r"-?\d+(?:\.\d+)?", t):
        try: out.add(round(abs(float(m)), 1))
        except ValueError: pass
    return out

def audit(path):
    s = Path(path).read_text(encoding="utf-8")
    fails, warns = [], []

    # --- 1c. duplicate canvas ids ---
    ids = re.findall(r'<canvas[^>]*\bid="([^"]+)"', s)
    dups = {x for x in ids if ids.count(x) > 1}
    for d in dups: fails.append(f"[config] duplicate <canvas id=\"{d}\">")

    # collect const var arrays for length/value lookups: name -> list-literal text
    const_arrays = {}
    for m in re.finditer(r'\b(?:const|let|var)\s+([A-Za-z_]\w*)\s*=\s*\[', s):
        b = m.end() - 1
        const_arrays[m.group(1)] = s[b:_match_brace(s, b)]

    def arr_len(text):
        # length of a JS array literal by counting top-level commas (+1), ignoring nested
        body = text.strip()[1:-1]
        if not body.strip(): return 0
        depth = 0; n = 1; instr = None
        for k, c in enumerate(body):
            if instr:
                if c == instr and body[k-1] != "\\": instr = None
            elif c in "'\"": instr = c
            elif c in "{[(": depth += 1
            elif c in "}])": depth -= 1
            elif c == "," and depth == 0: n += 1
        return n

    # --- per-chart analysis ---
    for cm in re.finditer(r'new\s+Chart\s*\(', s):
        # config object = first { after the canvas arg
        b = s.find("{", cm.end())
        if b < 0: continue
        cfg = s[b:_match_brace(s, b)]

        # stacked axes from options.scales
        stacked_axes, nonstacked_axes = set(), set()
        sm = re.search(r'scales\s*:\s*\{', cfg)
        if sm:
            sb = sm.end() - 1; scales = cfg[sb:_match_brace(cfg, sb)]
            inner = scales[1:-1]; i = 0
            while i < len(inner):
                am = re.match(r'\s*([A-Za-z_]\w*)\s*:\s*\{', inner[i:])
                if am:
                    key = am.group(1); ob = i + am.end() - 1
                    obj = inner[ob:_match_brace(inner, ob)]
                    if re.search(r'stacked\s*:\s*true', obj): stacked_axes.add(key)
                    elif re.search(r'stacked\s*:\s*false', obj): nonstacked_axes.add(key)
                    i = ob + len(obj)
                else:
                    i += 1
        y_stacked = any(a.startswith("y") for a in stacked_axes)

        # labels length
        lab_len = None
        lm = re.search(r'labels\s*:\s*([A-Za-z_]\w*|\[)', cfg)
        if lm:
            tok = lm.group(1)
            if tok == "[":
                lb = lm.end() - 1; lab_len = arr_len(cfg[lb:_match_brace(cfg, lb)])
            elif tok in const_arrays:
                lab_len = arr_len(const_arrays[tok])

        # datasets
        dm = re.search(r'datasets\s*:\s*\[', cfg)
        if not dm: continue
        db = dm.end() - 1; ds_arr = cfg[db:_match_brace(cfg, db)]
        for ds in _top_level_objects(ds_arr[1:-1]):
            is_line = re.search(r'type\s*:\s*["\']line["\']', ds)
            yax = re.search(r'yAxisID\s*:\s*["\'](\w+)["\']', ds)
            yax_id = yax.group(1) if yax else "y"
            # 1a stacked-line bug
            if is_line and y_stacked:
                on_stacked = (yax_id in stacked_axes) or (not yax and y_stacked)
                if on_stacked and yax_id not in nonstacked_axes:
                    lbl = re.search(r'label\s*:\s*["\']([^"\']*)["\']', ds)
                    fails.append(f"[config] line dataset '{lbl.group(1) if lbl else '?'}' is on a "
                                 f"stacked axis ('{yax_id}') -> will render cumulatively stacked, "
                                 f"not at its true value. Put it on a non-stacked yAxisID.")
            # 1b length mismatch
            dmm = re.search(r'\bdata\s*:\s*([A-Za-z_]\w*|\[)', ds)
            if dmm and lab_len is not None:
                tok = dmm.group(1); dl = None
                if tok == "[":
                    bb = dmm.end() - 1; dl = arr_len(ds[bb:_match_brace(ds, bb)])
                elif tok in const_arrays:
                    dl = arr_len(const_arrays[tok])
                if dl is not None and dl != lab_len:
                    lbl = re.search(r'label\s*:\s*["\']([^"\']*)["\']', ds)
                    fails.append(f"[config] dataset '{lbl.group(1) if lbl else '?'}' has {dl} points "
                                 f"but labels has {lab_len}")

    # --- CHECK 2: scenario/headline arrays must tie to a table ---
    table_nums = _nums(" ".join(re.findall(r'<table.*?</table>', s, flags=re.S)))
    if table_nums:
        for name, lit in const_arrays.items():
            if not re.search(r'(?i)\b(net|base|bull|bear|scenario|implied|nowcast)\b|net$', name):
                continue
            vals = _nums(lit)
            missing = sorted(v for v in vals if not any(abs(v - t) <= 0.05 for t in table_nums))
            if missing:
                warns.append(f"[tie-out] array '{name}' has value(s) not found in any table: {missing}")

    # --- CHECK 3: US Brands data-source mischaracterization (FAILS) ---
    # The US Brands panel is a MODELED estimate from a licensed transaction/receipt panel
    # (in-store) + a proprietary email-receipt panel (online) — NOT an "e-receipt panel".
    # See us-brands/CLAUDE.md "Panel methodology". This is a recurring truthfulness defect
    # (UTZ/MZTI 2026), so it is mechanically blocked here on the deliverable itself.
    src_fails = []
    is_usbrands = re.search(r'US_BRANDS_PRODUCTS|us_brands_products|CONSUMER_(?:BRANDS|RETAILERS)_WEEKLY|Consumer Retail', s)
    if is_usbrands:
        plain = re.sub(r'<[^>]+>', ' ', s)  # strip tags so we read rendered prose
        for m in re.finditer(r'(?i)e-receipts?\b', plain):
            # sentence-ish window around the hit
            a = plain.rfind('.', 0, m.start()); a = a + 1 if a >= 0 else max(0, m.start() - 140)
            b2 = plain.find('.', m.end()); b2 = b2 if b2 >= 0 else min(len(plain), m.end() + 140)
            win = plain[a:b2].lower()
            # allowlist: correct component/negated usages ("proprietary email-receipt panel"
            # uses 'email-receipt' so won't match; these cover the corrective/online mentions)
            if any(c in win for c in (" not ", "online", "offline", "proprietary")):
                continue
            snip = re.sub(r"\s+", " ", plain[max(0, m.start() - 45):m.end() + 45]).strip()
            src_fails.append("[source] US Brands panel mischaracterized as 'e-receipt' near: "
                             f"\"...{snip}...\" — it is a MODELED estimate from a licensed "
                             "transaction/receipt panel (in-store) + proprietary email-receipt "
                             "panel (online). Use the us-brands/CLAUDE.md 'Panel methodology' wording.")

    print(f"=== audit_html_viz: {path} ===")
    if fails:
        print(f"CHECK 1 (config) — {len(fails)} FLAG(S):")
        for f in fails: print("  FAIL", f)
    else:
        print("CHECK 1 (config) — no flags")
    if warns:
        print(f"CHECK 2 (chart<->table tie-out) — {len(warns)} warning(s):")
        for w in warns: print("  WARN", w)
    else:
        print("CHECK 2 (chart<->table tie-out) — no warnings")
    if src_fails:
        print(f"CHECK 3 (US Brands data-source characterization) — {len(src_fails)} FLAG(S):")
        for f in src_fails: print("  FAIL", f)
    elif is_usbrands:
        print("CHECK 3 (US Brands data-source characterization) — no flags")
    print("ADVISORY: a clean run is necessary, not sufficient — still visually confirm "
          "the rendered chart matches the table.")
    return 1 if (fails or src_fails) else 0

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__); sys.exit(2)
    sys.exit(audit(sys.argv[1]))
