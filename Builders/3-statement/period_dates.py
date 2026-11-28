"""period_dates.py — ONE tested source of truth for parsing model period labels to calendar dates.

WHY THIS EXISTS (2026-06-02): a date-parse regex bug in audit_model_comprehensive's pre-IPO filter
mis-parsed 'Q1-2026' as year 2020 (the `Q\\d-(\\d{2})` alternative matched leftmost and grabbed the
first two digits of the 4-digit year). Every post-IPO period was then mis-classified as pre-IPO and
its integrity FAILs auto-graded COSMETIC -> the audit reported 0 FAIL on a model whose GAAP EBT/NI/CFO
did not tie reported. The fix is not just the regex: it is to have ONE parser, with TESTS, that every
audit imports — so a bug is caught by `test_period_dates.py` and can't silently diverge across files.

Label formats handled (case-insensitive): 'FY2024', 'FY24', 'Q1-2026', 'Q1-26', 'Q1-2026E',
'Q1 FY27', 'H1-2024', 'H2-2024E'. A 4-digit year (19xx/20xx) ALWAYS wins over a 2-digit fallback.
"""
import re
import calendar
import datetime

_FOURDIGIT = re.compile(r'(19|20)\d{2}')
_TWODIGIT = re.compile(r'FY\s*(\d{2})\b|Q\d[ -]?(\d{2})\b|H[12][ -]?(\d{2})\b', re.IGNORECASE)


def parse_year(label: str):
    """Return the 4-digit calendar/fiscal year referenced by a period label, or None.

    A full 4-digit year in the label ALWAYS takes precedence (this is the bugfix); only if there is
    no 4-digit year do we fall back to a 2-digit 'FY24'/'Q1-26'/'H1-24' form (-> 20xx).
    """
    s = str(label).strip()
    m4 = _FOURDIGIT.search(s)
    if m4:
        return int(m4.group(0))
    m2 = _TWODIGIT.search(s)
    if not m2:
        return None
    yr = next((g for g in m2.groups() if g), None)
    return None if yr is None else 2000 + int(yr)


def period_end_date(label: str, fye_month: int = 12):
    """Calendar end-date of a period label given the fiscal-year-end month.

    Quarterly Q<n> and semi-annual H<n> are resolved relative to the FY-end month; 'FY' = the
    fiscal-year-end month. Returns a datetime.date, or None if the label has no parseable year.
    """
    yr = parse_year(label)
    if yr is None:
        return None
    s = str(label).strip().upper()
    qm = re.search(r'Q([1-4])', s)
    hm = re.search(r'H([12])', s)
    if qm:
        qn = int(qm.group(1))
        end_month = ((fye_month + 3 * qn - 1) % 12) + 1
    elif hm:
        hn = int(hm.group(1))
        end_month = ((fye_month + 6 * hn - 1) % 12) + 1
    else:  # FY annual
        end_month = fye_month
    # fiscal year `yr` ends in `fye_month`; the period-end calendar year may roll back if the
    # period's end-month sits after the FY-end month within the fiscal year.
    end_year = yr if end_month <= fye_month else yr - 1
    last_day = calendar.monthrange(end_year, end_month)[1]
    return datetime.date(end_year, end_month, last_day)


def is_before(label: str, cutoff: datetime.date, fye_month: int = 12) -> bool:
    """True iff the period ends strictly before `cutoff` (e.g. a pre-IPO period)."""
    pe = period_end_date(label, fye_month)
    return pe is not None and pe < cutoff
