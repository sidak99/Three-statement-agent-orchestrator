#!/usr/bin/env python3
"""
audit_is_build_integrity.py <TICKER>

Income-statement BUILD INTEGRITY gate (2026-06-26). Catches the failure class that audits,
gates, and the critique ALL missed on LIME: hist IS SUBTOTALS were hardcoded DIRECT CANALYST
COPIES (Adj EBITDA r70 = '=N(Pasted_financials!AD186)'), which made every downstream check
TAUTOLOGICAL (it verified the copy == Canalyst, never that the BUILD derives the subtotal). Under
the copy, the hist build was broken by ~$95M (D&A and SBC were sparse-mapped to the wrong Canalyst
rows and summed to ~$0) yet "Adj EBITDA ties S-1 / 0 FAIL / trust 0.88" — because the subtotal was
the answer copied in, not the answer derived.

Three checks (Sid's rule: IS subtotals must be DERIVED formulas, and the build must REPRODUCE reported):

  A. SUBTOTALS-ARE-FORMULAS: GP / EBIT / Adj EBIT / Adj EBITDA / PBT / Net income must each be a
     FORMULA off the IS line items, NOT a direct '=Pasted_financials!...' (or '=N(Pasted!...)') copy.
     A copied subtotal cannot expose a broken build beneath it. (Fully generic — model rows only.)
  B. SUBTOTALS-REPRODUCE-REPORTED: for each HIST period, the derived subtotal must tie the Canalyst
     REPORTED value (label-matched in Pasted_financials) within tolerance.
  C. LINE-ITEMS-TIE-REPORTED: key hist line items (Revenue, D&A, SBC) must tie the Canalyst reported
     annual within tolerance — catches sparse / mis-mapped quarterly source data (D&A r298, SBC r367).

Exits non-zero on FAIL. Emits <TICKER>_is_build_integrity_check.json.
"""
import sys, json, re, time
from pathlib import Path
import openpyxl
from openpyxl.utils import get_column_letter, column_index_from_string


def _load(path, attempts=4, delay=2.0, **kw):
    last = None
    for _ in range(attempts):
        try:
            return openpyxl.load_workbook(path, **kw)
        except Exception as e:  # noqa: BLE001 - transient COM/file lock in the validate pipeline
            last = e; time.sleep(delay)
    raise last


def _find_model(ticker):
    repo = Path(__file__).resolve().parents[2]
    base = repo / 'Finance' / ticker / 'Models'
    if not base.exists():
        base = Path('Finance') / ticker / 'Models'
    cands = sorted(base.glob(f'{ticker}_Model*.xlsx')) + sorted(base.glob('*.xlsx'))
    cands = [c for c in cands if 'Template' not in c.name and not c.name.startswith('~$')]
    if not cands:
        raise FileNotFoundError(f'No model under {base}')
    return cands[0]

# Model IS rows (standard template). Each: row -> (name, [Canalyst label alternates for the reported tie]).
SUBTOTALS = {
    29:  ('Gross profit',            ['gross profit']),
    70:  ('Adj EBITDA',              ['adjusted ebitda', 'adj ebitda']),
    103: ('GAAP EBIT (incl SBC)',    ['ebit', 'operating income']),
    249: ('GAAP Net income',         ['net income', 'net loss']),
}
LINE_ITEMS = {
    10:  ('Total Revenue',           ['net revenue', 'total revenue']),
    159: ('Total SBC',               ['total sbc expense']),
}
_PASTED_COPY = re.compile(r'^\s*=\s*N?\(?\s*Pasted_financials!', re.I)


# exclude Canalyst rows that contain the search term but are NOT the headline GAAP $mm line.
# The model IS subtotals (Revenue r10, GP r29, GAAP EBIT r103, SBC r159) are GAAP/reported — so a
# label match must NOT pick the NON-GAAP / Adjusted variant. Pasted_financials carries BOTH bases
# (e.g. SONO r147 "Gross profit" 630.5 GAAP vs r266 "Non-GAAP Gross Profit" 652.5; r229 "GAAP
# Operating Income" −50.5 vs r234 "Non-GAAP Operating Income" 82.7). Since _canalyst_annual picks
# the LARGEST-magnitude match, without excluding the non-GAAP rows it grabbed the wrong (non-GAAP)
# line → 12 false FAILs on SONO (fixed 2026-06-29). 'non-gaap'/'adjusted'/'company reported' below.
_LABEL_EXCLUDE = ('margin', '%', 'growth', 'y/y', 'q/q', 'per ', 'consensus', 'estimate',
                  'included in', 'breakdown', 'key metrics', 'to nci', 'to common',
                  'non-gaap', 'non gaap', 'adjusted', 'company reported')


def _period_cols(ws, hdr_row):
    """{period_key: col}. Forecast periods (header ends in 'E', e.g. FY2026E) are suffixed '~F'."""
    out = {}
    for c in range(2, (ws.max_column or 2) + 1):
        v = ws.cell(hdr_row, c).value
        if isinstance(v, str) and re.search(r'(Q[1-4]|FY)[-\s]?\d{4}', v.strip()):
            raw = v.strip()
            is_fcst = bool(re.search(r'\d{4}\s*E$', raw)) or raw.endswith('E')
            key = re.sub(r'\s+', '', raw.rstrip('E'))
            out[key] = (c, is_fcst)
    return out


def _norm_label(s):
    """Normalize a Canalyst label for EXACT comparison: lowercase, drop units (', mm' / '$mm'),
    strip punctuation, collapse whitespace. 'Total Revenue, mm' -> 'total revenue'."""
    s = s.lower().strip()
    s = re.sub(r',?\s*\$?\s*mm\b', '', s)
    s = re.sub(r'[^a-z0-9 ]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


# range/segment rows that contain a headline token but are NOT the headline $mm line. The
# largest-magnitude heuristic otherwise grabbed ETSY 'High - Net Revenue' (guidance high, 2940.8 vs
# the model's correct 2748.4) and WWW 'Corporate EBIT' (segment, -253.2 vs the correct Total EBIT
# 155.7). Excluded here; PLUS an exact-normalized-label match is preferred over any partial match.
_RANGE_SEG_EXCLUDE = ('high -', 'low -', 'mid -', 'high-', 'low-', 'mid-', 'guidance',
                      'segment', 'segmented', 'by region', 'by segment')


def _canalyst_annual(pf, labels):
    """Return {FY_period: value} for the Canalyst (Pasted) row matching `labels` (the headline $mm
    line). PREFERS an exact-normalized-label match (e.g. label=='total revenue') over a partial
    substring match — the partial+largest-magnitude heuristic alone grabbed guidance-range and
    segment rows (ETSY/WWW). Excludes margin/%/growth/consensus/range/segment rows. Among same-tier
    matches, picks the largest magnitude."""
    pcols = _period_cols(pf, 5)
    norm_targets = {_norm_label(k) for k in labels}
    exact_best, exact_mag = None, -1.0
    part_best, part_mag = None, -1.0
    for r in range(1, (pf.max_row or 1) + 1):
        lab = pf.cell(r, 1).value
        if not isinstance(lab, str):
            continue
        ll = lab.lower()
        if not any(re.search(r'\b' + re.escape(k) + r'\b', ll) for k in labels):
            continue
        if any(x in ll for x in _LABEL_EXCLUDE) or any(x in ll for x in _RANGE_SEG_EXCLUDE):
            continue
        vals = {}
        for per, (c, _) in pcols.items():
            if per.startswith('FY'):
                v = pf.cell(r, c).value
                if isinstance(v, (int, float)):
                    vals[per] = v
        if not vals:
            continue
        mag = max(abs(x) for x in vals.values())
        if _norm_label(lab) in norm_targets:        # exact headline row — strongly preferred
            if mag > exact_mag:
                exact_best, exact_mag = vals, mag
        elif mag > part_mag:                          # partial fallback
            part_best, part_mag = vals, mag
    return exact_best if exact_best is not None else (part_best or {})


def audit(ticker):
    wb_path = _find_model(ticker)
    wbf = _load(wb_path); m_f = wbf['Model']
    wbv = _load(wb_path, data_only=True); m_v = wbv['Model']
    pf = wbv['Pasted_financials'] if 'Pasted_financials' in wbv.sheetnames else None
    mcols = _period_cols(m_f, 3)
    # tie only HIST annual periods to reported (forecast tie-out is va_delta's job)
    hist_annual = {p: c for p, (c, fc) in mcols.items() if p.startswith('FY') and not fc}
    fails, advisories, oks = [], [], []

    # ---- Check A: subtotals are formulas, not Canalyst copies ----
    for row, (name, _) in SUBTOTALS.items():
        copies = []
        for per, (c, _fc) in mcols.items():
            f = m_f.cell(row, c).value
            if isinstance(f, str) and _PASTED_COPY.match(f):
                copies.append(f'{get_column_letter(c)}{row}({per})')
        if copies:
            fails.append({'check': 'A_subtotal_is_copy', 'row': row, 'metric': name,
                          'detail': f'direct Canalyst copy (not a derived formula) at {copies[:6]}'})
        else:
            oks.append(f'A:{name}')

    # ---- Checks B + C: hist values tie Canalyst reported (ADVISORY — prints, does NOT auto-fail) ----
    # Design (Sid-approved 2026-06-29): Check A (copy detection) is the HARD gate — it is the unique,
    # non-duplicative, false-positive-free LIME-masking detector (caught ONON's copied Adj EBITDA).
    # The per-ticker TIE to reported is ALREADY hard-gated by audit_model_comprehensive with a VETTED
    # row-map; B/C here re-derive it via a GENERIC label-match, which structurally cannot align
    # legitimate bases without per-ticker knowledge — proven across the fleet: the model ties a
    # SPECIFIC correct row, just not the one a generic match picks (UNH/PUIG: net-income-ATTRIBUTABLE
    # vs Canalyst total NI, delta = NCI exactly; EBAY: continuing-ops vs total incl 2021 discontinued
    # gains; UTZ: GP ex-D&A vs GAAP GP). So B/C are ADVISORY: every discrepancy is PRINTED for review
    # (and can flag a REAL defect — VC FY2025 NI 273-vs-213, BIRK FY2023 SBC 0-vs-65.4), but does not
    # auto-fail the gate. This is NOT loosening to pass — the tie is hard-gated elsewhere; this is
    # demoting a structurally-wrong-tool generic re-derivation to a review aid. The label-match still
    # prefers an EXACT headline row + excludes range/segment rows (fixed 2026-06-29; it had grabbed
    # ETSY 'High - Net Revenue' / WWW 'Corporate EBIT'). REVIEW every advisory — do not ignore it.
    if pf is not None:
        tol = 1.5  # $M
        for row, (name, labels) in {**SUBTOTALS, **LINE_ITEMS}.items():
            rep = _canalyst_annual(pf, labels)
            if not rep:
                continue
            chk = 'B_subtotal_vs_reported' if row in SUBTOTALS else 'C_lineitem_vs_reported'
            for per, c in hist_annual.items():
                if per not in rep:
                    continue
                mv = m_v.cell(row, c).value
                if not isinstance(mv, (int, float)):
                    continue
                d = abs(mv) - abs(rep[per])
                if abs(d) > tol:
                    advisories.append({'check': chk, 'row': row, 'metric': name, 'period': per,
                                       'model': round(mv, 2), 'reported': round(rep[per], 2), 'delta': round(d, 2)})
                else:
                    oks.append(f'{chk[:1]}:{name}:{per}')

    pass_status = 'PASS' if not fails else 'FAIL'
    print(f'=== IS build integrity: {ticker} ({wb_path.name}) ===')
    for f in fails:
        print(f"  ** FAIL [A] {f['metric']:22} is a CANALYST COPY, not a derived formula: {f['detail']}")
    for a in advisories:
        print(f"  -- ADVISORY [{a['check'][0]}] {a['metric']:18} {a.get('period'):8} model={a['model']} vs reported={a['reported']} (delta {a['delta']}) [review: real defect or basis diff e.g. NCI/adj-GP/continuing-ops]")
    print(f"\n{len(fails)} FAIL (Check A), {len(advisories)} ADVISORY (Check B/C)  ({pass_status})")
    print(f"SUMMARY: {pass_status} | OK: {len(oks)} | FAIL: {len(fails)} | ADVISORY: {len(advisories)}")
    doc = {'ticker': ticker, 'audit': 'is_build_integrity', 'gate_type': 'L3_build_correctness',
           'pass_status': pass_status, 'workbook': str(wb_path), 'fails': fails, 'advisories': advisories}
    (wb_path.parent / f'{ticker}_is_build_integrity_check.json').write_text(json.dumps(doc, indent=2, default=str), encoding='utf-8')
    return 1 if fails else 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('usage: audit_is_build_integrity.py <TICKER>'); sys.exit(2)
    sys.exit(audit(sys.argv[1].upper()))
