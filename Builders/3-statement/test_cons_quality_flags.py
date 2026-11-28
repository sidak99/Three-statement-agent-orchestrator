"""test_cons_quality_flags.py — self-test for the C5/C6 dual-evidence cons-quality gate
(2026-06-04, Sid-approved minimum-scope design). Tests the PURE evaluator
`audit_cons_quality.evaluate_fcf_quality_flags` — a flag must require BOTH checks; missing
hist evidence must produce NO flags; either check alone must produce NO flags.

Run: python test_cons_quality_flags.py  (exit 0 = all pass)
"""
import sys

from audit_cons_quality import evaluate_fcf_quality_flags, evaluate_fcf_rich_flags

# Hist actual (fcf, ebitda) pairs -> conversions 88.2% / 90.7% / 87.0%; floor 87.0%
HIST = [(665.6, 754.3), (709.0, 781.5), (638.8, 734.5)]


def t_dual_evidence_fires():
    """ETSY FY27 shape: conv 80.9% (C5) + FCF -0.3% vs EBITDA +5.2% (C6) -> exactly 1 flag."""
    fcf = {2026: 687.3, 2027: 685.2, 2028: 754.8}
    ebitda = {2026: 804.8, 2027: 846.6, 2028: 892.2}
    flags = evaluate_fcf_quality_flags(fcf, ebitda, HIST)
    assert len(flags) == 1, f"expected 1 flag, got {len(flags)}: {flags}"
    assert flags[0]['metric'] == 'fcf' and flags[0]['period_fy'] == 2027


def t_c5_alone_no_flag():
    """Low conversion (78.0%) but FCF still GROWING -> C6 absent -> no flag."""
    fcf = {2026: 653.4, 2027: 660.0}
    ebitda = {2026: 804.8, 2027: 846.6}
    flags = evaluate_fcf_quality_flags(fcf, ebitda, HIST)
    assert flags == [], f"C5-only must not flag: {flags}"


def t_c6_alone_no_flag():
    """FCF declines while EBITDA grows, but conversion 84.3% is inside the 3pp floor buffer."""
    fcf = {2026: 718.0, 2027: 714.0}
    ebitda = {2026: 804.8, 2027: 846.6}
    flags = evaluate_fcf_quality_flags(fcf, ebitda, HIST)
    assert flags == [], f"C6-only (conv inside buffer) must not flag: {flags}"


def t_no_hist_no_flag():
    """1 hist pair < MIN_HIST_PAIRS -> conservative: no flags."""
    fcf = {2026: 687.3, 2027: 685.2}
    ebitda = {2026: 804.8, 2027: 846.6}
    flags = evaluate_fcf_quality_flags(fcf, ebitda, [(638.8, 734.5)])
    assert flags == [], f"insufficient hist evidence must not flag: {flags}"


def t_no_prior_fy_no_flag():
    """C6 needs the prior FY in the cons set -> undeterminable -> no flag."""
    flags = evaluate_fcf_quality_flags({2027: 685.2}, {2027: 846.6}, HIST)
    assert flags == [], f"no prior-FY cons -> no flag: {flags}"


def t_two_bad_years_two_flags():
    """Both FY27+FY28 dual-flag -> evaluator returns 2 (the CONSUMER cap-1 then blocks all
    downgrades — asserted at the va_delta layer; here we assert the evaluator emits both)."""
    fcf = {2026: 687.3, 2027: 660.0, 2028: 650.0}
    ebitda = {2026: 804.8, 2027: 846.6, 2028: 892.2}
    flags = evaluate_fcf_quality_flags(fcf, ebitda, HIST)
    assert len(flags) == 2, f"expected 2 flags: {flags}"


def t_rich_mirror_fires():
    """MNDY FY31 shape: GM declines 4 yrs then +223bps AND conversion jumps +15pts -> 1 flag."""
    fcf = {2030: 566.1, 2031: 704.0}
    ebitda = {2030: 481.7, 2031: 529.9}
    gm = {2026: 0.886, 2027: 0.874, 2028: 0.872, 2029: 0.869, 2030: 0.867, 2031: 0.890}
    flags = evaluate_fcf_rich_flags(fcf, ebitda, gm)
    assert len(flags) == 1 and flags[0]['period_fy'] == 2031, f"expected (fcf,2031): {flags}"


def t_rich_no_gm_reversal_no_flag():
    """Conversion jumps but GM path keeps declining -> C6b absent -> no flag."""
    fcf = {2030: 566.1, 2031: 704.0}
    ebitda = {2030: 481.7, 2031: 529.9}
    gm = {2028: 0.872, 2029: 0.869, 2030: 0.867, 2031: 0.860}
    assert evaluate_fcf_rich_flags(fcf, ebitda, gm) == []


def t_rich_no_conv_jump_no_flag():
    """GM reverses but conversion stable -> C5b absent -> no flag."""
    fcf = {2030: 566.1, 2031: 630.0}
    ebitda = {2030: 481.7, 2031: 529.9}  # conv 117.5% -> 118.9% (+1.4pts)
    gm = {2028: 0.872, 2029: 0.869, 2030: 0.867, 2031: 0.890}
    assert evaluate_fcf_rich_flags(fcf, ebitda, gm) == []


CASES = [
    ('rich_mirror_fires', t_rich_mirror_fires),
    ('rich_no_gm_reversal_no_flag', t_rich_no_gm_reversal_no_flag),
    ('rich_no_conv_jump_no_flag', t_rich_no_conv_jump_no_flag),
    ('dual_evidence_fires', t_dual_evidence_fires),
    ('c5_alone_no_flag', t_c5_alone_no_flag),
    ('c6_alone_no_flag', t_c6_alone_no_flag),
    ('no_hist_no_flag', t_no_hist_no_flag),
    ('no_prior_fy_no_flag', t_no_prior_fy_no_flag),
    ('two_bad_years_two_flags', t_two_bad_years_two_flags),
]


def main() -> int:
    bad = 0
    for name, fn in CASES:
        try:
            fn()
            print(f"  [PASS] {name}")
        except AssertionError as e:
            print(f"  [FAIL] {name}: {e}")
            bad += 1
    print(f"test_cons_quality_flags: {len(CASES) - bad}/{len(CASES)} passed")
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
