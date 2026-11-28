"""audit_archetype_forecast_consistency.py - cross-check forecast curves vs archetype prescription.

Built 2026-05-21 after Sid caught HUBS validation lie: model FY26 op margin 20.26% sat at cons,
but archetype = serial_beat_raiser prescribes Base = mgmt guide + half-the-avg-beat = 21.75%
(149bps gap). My audit pipeline only compared vs cons (passed) and never vs archetype prescription.

This audit closes the gap. For each ticker, given:
  1. config.guidance.archetype label (e.g. 'serial_beat_raiser')
  2. config.guidance.values for current FY (mgmt guide low/high → mid)
  3. Track record table claims (2-yr avg beat magnitude on rev + margin)
  4. Model tab forecast values (FY26 Adj EBIT margin from r91/r10)

Compute the archetype-prescribed Base:
  - serial_beat_raiser: Base = guide + half-the-avg-beat (both dimensions)
  - modest_beat_raiser: Base = guide + ~25-50bps
  - conservative_reiterater: Base = at guide (with sandbag premium documented)
  - in_line: Base = at guide-mid; ±5% tolerance
  - aggressive: Base = below guide (rare)

FAIL if model forecast deviates from archetype-prescribed Base by more than:
  - revenue: ±100bps Y/Y growth
  - op margin: ±50bps absolute margin
  - EBITDA margin: ±50bps absolute margin

This is the FAILURE MODE the validate gate previously missed. It will catch:
- HUBS FY26 op margin 20.26% vs archetype-prescribed 21.75% (-149bps FAIL)
- Any future ticker where analyst silently calibrates to cons instead of archetype

Usage:
    python audit_archetype_forecast_consistency.py <TICKER>
"""
from __future__ import annotations
import sys
import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent

# Half-the-avg-beat prescription per archetype (revenue / op margin / EBITDA margin)
ARCHETYPE_RULES = {
    'serial_beat_raiser':    {'rev_bps': 150, 'opmgn_bps': 75, 'ebitdamgn_bps': 75,
                              'desc': 'Base = guide + half-beat (both dimensions)'},
    'modest_beat_raiser':    {'rev_bps': 75,  'opmgn_bps': 40, 'ebitdamgn_bps': 40,
                              'desc': 'Base = guide + modest premium ~40bps'},
    'conservative_reiterater': {'rev_bps': 0, 'opmgn_bps': 0, 'ebitdamgn_bps': 0,
                                'desc': 'Base = at guide (sandbag premium documented as Bull driver)'},
    'in_line':               {'rev_bps': 0,  'opmgn_bps': 0,  'ebitdamgn_bps': 0,
                              'desc': 'Base = at guide-mid; ±5% tolerance'},
    'mixed':                 {'rev_bps': 75, 'opmgn_bps': 40, 'ebitdamgn_bps': 40,
                              'desc': 'Per-dimension; default to modest_beat_raiser rules'},
    'aggressive':            {'rev_bps': -50, 'opmgn_bps': -25, 'ebitdamgn_bps': -25,
                              'desc': 'Base = below guide; reset/pre-announce expected'},
}

# Tolerance band (absolute) per dimension
TOL_OPMGN_BPS = 50
TOL_EBITDAMGN_BPS = 50
TOL_REV_BPS = 100


def load_config(ticker: str):
    config_path = REPO_ROOT / 'config_examples' / f'{ticker.lower()}_config.py'
    if not config_path.exists():
        raise FileNotFoundError(f"Config not found: {config_path}")
    sys.path.insert(0, str(REPO_ROOT))
    spec = importlib.util.spec_from_file_location(f'{ticker.lower()}_config', config_path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.CONFIG


def midpoint(vals: dict, metric: str, col: str):
    low = vals.get((metric, col, 'low'))
    high = vals.get((metric, col, 'high'))
    if isinstance(low, (int, float)) and isinstance(high, (int, float)):
        return (low + high) / 2.0
    return None


def main():
    if len(sys.argv) < 2:
        print("Usage: python audit_archetype_forecast_consistency.py <TICKER>")
        sys.exit(1)
    T = sys.argv[1].upper()
    config = load_config(T)
    archetype = getattr(config.guidance, 'archetype', None)
    if not archetype:
        print(f"FAIL: {T} config has no archetype set in guidance.archetype")
        sys.exit(1)
    rule = ARCHETYPE_RULES.get(archetype)
    if not rule:
        print(f"FAIL: archetype '{archetype}' not in ARCHETYPE_RULES")
        sys.exit(1)

    # Per-ticker empirical override (preferred over generic defaults).
    # Set via config.guidance.empirical_half_beat = {'rev_yy_bps': N, 'op_margin_bps': N, 'ebitda_margin_bps': N}
    # Derived from FY-1 and FY-2 actual-vs-initial-guide deltas / 2.
    emp = getattr(config.guidance, 'empirical_half_beat', None)
    if emp:
        rule = dict(rule)
        rule['rev_bps'] = emp.get('rev_yy_bps', rule['rev_bps'])
        rule['opmgn_bps'] = emp.get('op_margin_bps', rule['opmgn_bps'])
        rule['ebitdamgn_bps'] = emp.get('ebitda_margin_bps', rule['ebitdamgn_bps'])
        rule['desc'] = rule['desc'] + ' [EMPIRICAL OVERRIDE]'

    print("="*88)
    print(f"ARCHETYPE FORECAST CONSISTENCY -- {T}")
    print(f"  Archetype: {archetype}")
    print(f"  Rule: {rule['desc']}")
    print(f"  Half-beat: rev +{rule['rev_bps']}bps Y/Y, op mgn +{rule['opmgn_bps']}bps, EBITDA mgn +{rule['ebitdamgn_bps']}bps")
    print("="*88)
    print()

    # Load workbook
    from openpyxl import load_workbook
    wb = load_workbook(str(config.identity.output_path), data_only=True)
    ws = wb['Model']

    # Find FY+1 col (typically col 65 = FY26E for 2026 builds)
    fy_label = None
    fy_col = None
    last_period = config.time_axis.last_reported_period  # e.g. 'Q1 FY26'
    # Strip 'Q1 ' or 'H1 ' to get the current FY
    if ' FY' in last_period:
        current_fy_num = int(last_period.split('FY')[-1].strip())
        fy_label = f'FY{2000 + current_fy_num}E'
    for c in range(55, 75):
        v = ws.cell(3, c).value
        if isinstance(v, str) and v == fy_label:
            fy_col = c
            break
    if not fy_col:
        # Fallback: first 'FY' label with 'E' suffix
        for c in range(55, 75):
            v = ws.cell(3, c).value
            if isinstance(v, str) and v.upper().startswith('FY') and v.upper().endswith('E'):
                fy_col = c
                fy_label = v
                break
    if not fy_col:
        print(f"FAIL: could not locate FY+1 forecast col in Model tab")
        sys.exit(1)

    # Read FY+1 forecast values from model
    rev_fy = ws.cell(10, fy_col).value
    if not isinstance(rev_fy, (int, float)):
        rev_fy = ws.cell(232, fy_col).value
    adj_ebit_fy = ws.cell(91, fy_col).value
    adj_ebitda_fy = ws.cell(70, fy_col).value
    rev_pyr = ws.cell(10, fy_col - 1).value  # prior FY for Y/Y
    if not isinstance(rev_pyr, (int, float)):
        rev_pyr = ws.cell(232, fy_col - 1).value

    # Adj EBIT can legitimately be NEGATIVE (loss-making on a recognized-revenue basis — e.g. RBLX, whose
    # profitability is on bookings; revenue-basis Adj EBIT = Adj EBITDA - D&A is negative). So require only
    # revenue + Adj EBITDA to be valid/positive; Adj EBIT just needs to be a number (its op-margin check
    # below is skipped anyway when the company doesn't guide adj_op_income). Was: all three required >0,
    # which false-FAILed loss-making names. (2026-06-10 — generic fix, not an RBLX exemption.)
    if not (isinstance(rev_fy, (int, float)) and rev_fy > 0
            and isinstance(adj_ebitda_fy, (int, float)) and adj_ebitda_fy > 0
            and isinstance(adj_ebit_fy, (int, float))):
        print(f"FAIL: missing model FY+1 values: rev={rev_fy} EBIT={adj_ebit_fy} EBITDA={adj_ebitda_fy}")
        sys.exit(1)

    model_opmgn = adj_ebit_fy / rev_fy
    model_ebitdamgn = adj_ebitda_fy / rev_fy
    model_yy = (rev_fy / rev_pyr - 1) if isinstance(rev_pyr, (int, float)) and rev_pyr > 0 else None

    # Read mgmt guide values from config
    guide_rev_mid = midpoint(config.guidance.values, 'revenue', 'BM')
    guide_op_mid = midpoint(config.guidance.values, 'adj_op_income', 'BM')
    guide_ebitda_mid = midpoint(config.guidance.values, 'adj_ebitda', 'BM')

    fails = []
    warns = []

    print(f"FY+1 forecast vs mgmt guide ({fy_label}):")
    print()
    print(f"{'Metric':<25}{'Mgmt guide-mid':>18}{'Archetype Base':>18}{'My model':>16}{'Gap vs archetype':>22}{'Status':>12}")
    print('-' * 110)

    # Revenue Y/Y
    if guide_rev_mid and model_yy:
        guide_yy = guide_rev_mid / rev_pyr - 1 if rev_pyr else None
        if guide_yy:
            archetype_yy = guide_yy + rule['rev_bps'] / 10000
            gap_bps = (model_yy - archetype_yy) * 10000
            status = 'OK'
            if abs(gap_bps) > TOL_REV_BPS:
                status = 'FAIL'
                fails.append(f"Revenue Y/Y: model {model_yy:.1%} vs archetype-Base {archetype_yy:.1%} (gap {gap_bps:+.0f}bps)")
            print(f"{'Revenue Y/Y':<25}{guide_yy:>18.2%}{archetype_yy:>18.2%}{model_yy:>16.2%}{gap_bps:>20.0f}bps{status:>12}")

    # Op margin
    if guide_rev_mid and guide_op_mid:
        guide_opmgn = guide_op_mid / guide_rev_mid
        archetype_opmgn = guide_opmgn + rule['opmgn_bps'] / 10000
        gap_bps = (model_opmgn - archetype_opmgn) * 10000
        status = 'OK'
        if abs(gap_bps) > TOL_OPMGN_BPS:
            status = 'FAIL'
            fails.append(f"Adj op margin: model {model_opmgn:.2%} vs archetype-Base {archetype_opmgn:.2%} (gap {gap_bps:+.0f}bps)")
        print(f"{'Adj op margin':<25}{guide_opmgn:>18.2%}{archetype_opmgn:>18.2%}{model_opmgn:>16.2%}{gap_bps:>20.0f}bps{status:>12}")

    # EBITDA margin (if guide provided)
    if guide_rev_mid and guide_ebitda_mid:
        guide_ebmgn = guide_ebitda_mid / guide_rev_mid
        archetype_ebmgn = guide_ebmgn + rule['ebitdamgn_bps'] / 10000
        gap_bps = (model_ebitdamgn - archetype_ebmgn) * 10000
        status = 'OK'
        if abs(gap_bps) > TOL_EBITDAMGN_BPS:
            status = 'FAIL'
            fails.append(f"Adj EBITDA margin: model {model_ebitdamgn:.2%} vs archetype-Base {archetype_ebmgn:.2%} (gap {gap_bps:+.0f}bps)")
        print(f"{'Adj EBITDA margin':<25}{guide_ebmgn:>18.2%}{archetype_ebmgn:>18.2%}{model_ebitdamgn:>16.2%}{gap_bps:>20.0f}bps{status:>12}")

    print()
    print("="*88)
    if fails:
        print(f"FAIL -- {len(fails)} archetype-inconsistency issues:")
        for f in fails:
            print(f"  - {f}")
        sys.exit(1)
    else:
        print("PASS -- forecast curves consistent with archetype prescription.")
        sys.exit(0)


if __name__ == '__main__':
    main()
