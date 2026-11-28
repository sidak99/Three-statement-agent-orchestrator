"""
Build the combined catalyst calendar workbook for MDB / SNOW / AMZN.

Coverage:  next ~90 days (2026-05-12 to 2026-08-10)
Layer:     company-specific + light macro
Output:    catalyst-calendar/2026-05-12/catalyst_calendar.xlsx
           catalyst-calendar/2026-05-12/weekly_preview.md

Inputs encoded inline below; Cleveland-CC and broker-conference confirmations
get folded in from outlook_scan.json (built by scan_outlook.py) if present.
"""
from __future__ import annotations
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import CellIsRule

HERE = Path(__file__).parent
OUT_XLSX = HERE / "catalyst_calendar.xlsx"
OUT_MD = HERE / "weekly_preview.md"
OUTLOOK_JSON = HERE / "outlook_scan.json"

# Window: today (2026-05-12) through ~2026-08-10
TODAY = date(2026, 5, 12)

# ---------------------------------------------------------------------------
# CATALYSTS
# Type values: Earnings | Corp | Conference | Product | Alt-Data | Macro
# Impact: H / M / L
# Positioning: Long / Short / Neutral / N-A
# Tickers list lets us filter the workbook by company.
# ---------------------------------------------------------------------------
CATALYSTS = [
    # ---- Macro layer (light) ----
    {"date": "2026-05-13", "time": "08:30 ET", "event": "US CPI (April)",
     "tickers": ["MACRO"], "type": "Macro", "impact": "M",
     "positioning": "Neutral",
     "notes": "Tone-setter for June FOMC; rate-sensitive growth names (MDB, SNOW) react."},
    {"date": "2026-05-14", "time": "08:30 ET", "event": "US Advance Retail Sales (April)",
     "tickers": ["MACRO", "AMZN"], "type": "Macro", "impact": "M",
     "positioning": "Neutral",
     "notes": "Direct read-through for AMZN retail demand; nonstore retail YoY is the line."},
    {"date": "2026-06-10", "time": "08:30 ET", "event": "US CPI (May)",
     "tickers": ["MACRO"], "type": "Macro", "impact": "M",
     "positioning": "Neutral", "notes": "Last CPI before June FOMC."},
    {"date": "2026-06-17", "time": "14:00 ET", "event": "FOMC decision + SEP + presser",
     "tickers": ["MACRO"], "type": "Macro", "impact": "M",
     "positioning": "Neutral",
     "notes": "Dot plot meeting. Discount-rate impact on SNOW/MDB multiples."},
    {"date": "2026-06-17", "time": "08:30 ET", "event": "US Advance Retail Sales (May)",
     "tickers": ["MACRO", "AMZN"], "type": "Macro", "impact": "M",
     "positioning": "Neutral",
     "notes": "Will capture early-June Prime-Day spillover if event runs week of Jun 15."},
    {"date": "2026-07-15", "time": "08:30 ET", "event": "US CPI (June) — approx",
     "tickers": ["MACRO"], "type": "Macro", "impact": "M",
     "positioning": "Neutral", "notes": "Date approximate; BLS schedule typically 10th-15th."},
    {"date": "2026-07-16", "time": "08:30 ET", "event": "US Advance Retail Sales (June) — approx",
     "tickers": ["MACRO", "AMZN"], "type": "Macro", "impact": "H",
     "positioning": "Neutral",
     "notes": "Largest read-through into AMZN Q2 print; captures June Prime Day."},
    {"date": "2026-07-29", "time": "14:00 ET", "event": "FOMC decision + presser",
     "tickers": ["MACRO"], "type": "Macro", "impact": "M",
     "positioning": "Neutral", "notes": "Lands one day before AMZN print."},

    # ---- AMZN ----
    {"date": "2026-05-20", "time": "09:00 PT", "event": "Annual Meeting of Shareholders (virtual)",
     "tickers": ["AMZN"], "type": "Corp", "impact": "L",
     "positioning": "Neutral",
     "notes": "Routine; watch for ESG/climate shareholder-proposal vote outcomes."},
    {"date": "2026-06-15", "time": "TBD", "event": "Prime Day 2026 (date TBD, week-of)",
     "tickers": ["AMZN"], "type": "Product", "impact": "H",
     "positioning": "Long",
     "notes": "Confirmed June 2026 by AMZN (shift from July). Exact dates not disclosed; YipitData/Edison panels capture GMV uplift in real time."},
    {"date": "2026-07-30", "time": "AMC", "event": "Q2 2026 earnings",
     "tickers": ["AMZN"], "type": "Earnings", "impact": "H",
     "positioning": "TBD",
     "notes": "Guide: $194-199B revenue, $20-24B OI, assumes Prime Day in Q2. Watch AWS growth + AI revenue commentary."},

    # ---- MDB ----
    {"date": "2026-05-28", "time": "AMC (5:00pm ET call)", "event": "Q1 FY27 earnings",
     "tickers": ["MDB"], "type": "Earnings", "impact": "H",
     "positioning": "TBD",
     "notes": "Guide: $659-664M rev (+20-21%), NG OI $105-109M, NG EPS $1.15-1.19. Focus on Atlas net adds + AI workload commentary."},

    # ---- SNOW ----
    {"date": "2026-05-27", "time": "AMC (2:00pm PT call)", "event": "Q1 FY27 earnings",
     "tickers": ["SNOW"], "type": "Earnings", "impact": "H",
     "positioning": "TBD",
     "notes": "Focus on product revenue growth, RPO, Cortex/AI adoption, NRR. Sets tone for Summit keynote 4 days later."},
    {"date": "2026-06-01", "time": "—", "event": "Snowflake Summit 26 begins (Jun 1-4)",
     "tickers": ["SNOW"], "type": "Product", "impact": "H",
     "positioning": "Long",
     "notes": "SF Moscone. Major product announcements (AI/Cortex/agents). 20k+ in-person; biggest annual catalyst outside earnings."},

    # ---- Broker conferences (in window) ----
    {"date": "2026-05-18", "time": "—", "event": "JPM 54th Global TMT Conf (May 18-20)",
     "tickers": ["AMZN", "MDB", "SNOW"], "type": "Conference", "impact": "H",
     "positioning": "Neutral",
     "notes": "Boston. Largest May tech conf — confirm AMZN/MDB/SNOW slots via IR pages closer to date."},
    {"date": "2026-05-27", "time": "—", "event": "Bernstein 42nd Strategic Decisions Conf (May 27-28)",
     "tickers": ["AMZN", "MDB", "SNOW"], "type": "Conference", "impact": "M",
     "positioning": "Neutral",
     "notes": "NYC. Conflicts with SNOW/MDB print dates; AMZN often presents."},
    {"date": "2026-06-02", "time": "—", "event": "William Blair 46th Growth Stock Conf (Jun 2-3)",
     "tickers": ["MDB", "SNOW"], "type": "Conference", "impact": "M",
     "positioning": "Neutral", "notes": "Chicago. Heavy growth-software roster historically."},
    {"date": "2026-06-03", "time": "—", "event": "BofA Global Technology Conf",
     "tickers": ["AMZN", "MDB", "SNOW"], "type": "Conference", "impact": "M",
     "positioning": "Neutral", "notes": "San Francisco."},
    {"date": "2026-06-03", "time": "—", "event": "Stifel Boston Cross-Sector 1x1 Conf",
     "tickers": ["MDB", "SNOW"], "type": "Conference", "impact": "L",
     "positioning": "Neutral", "notes": "Boston, invite-only."},
    {"date": "2026-06-09", "time": "—", "event": "Mizuho Global Technology Conf (Jun 9-10)",
     "tickers": ["AMZN", "MDB", "SNOW"], "type": "Conference", "impact": "L",
     "positioning": "Neutral", "notes": "New York."},
    {"date": "2026-06-09", "time": "—", "event": "Rosenblatt Tech Summit (Jun 9-10)",
     "tickers": ["AMZN", "SNOW"], "type": "Conference", "impact": "L",
     "positioning": "Neutral", "notes": "Virtual. AI theme."},
    {"date": "2026-08-09", "time": "—", "event": "KeyBanc Tech Leadership Forum (Aug 9-11)",
     "tickers": ["MDB", "SNOW"], "type": "Conference", "impact": "M",
     "positioning": "Neutral", "notes": "Park City, UT. Strong software roster historically."},
    {"date": "2026-08-10", "time": "—", "event": "Oppenheimer 29th Tech, Internet & Comms Conf (date approx)",
     "tickers": ["AMZN", "MDB", "SNOW"], "type": "Conference", "impact": "M",
     "positioning": "Neutral", "notes": "Date approximate; historically virtual, second week of August."},

    # ---- Alt-data recurring (concrete & non-feed only per skill) ----
    {"date": "2026-05-14", "time": "AM", "event": "YipitData AWS/Azure KPI dashboard (weekly Thur AM)",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A",
     "notes": "Recurring every Thursday AM through window. Per YipitData publishing-frequency doc."},
    {"date": "2026-05-21", "time": "AM", "event": "YipitData AWS/Azure KPI dashboard",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Thur AM."},
    {"date": "2026-05-28", "time": "AM", "event": "YipitData AWS/Azure KPI dashboard",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Thur AM (lands on MDB earnings day)."},
    {"date": "2026-06-04", "time": "AM", "event": "YipitData AWS/Azure KPI dashboard",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Thur AM."},
    {"date": "2026-06-11", "time": "AM", "event": "YipitData AWS/Azure KPI dashboard",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Thur AM."},
    {"date": "2026-06-15", "time": "—", "event": "YipitData Cloud Research monthly report (typical 2nd-3rd week)",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "M",
     "positioning": "N-A",
     "notes": "Date approximate. Includes AWS/Azure/GCP/ORCL share moves."},
    {"date": "2026-06-18", "time": "AM", "event": "YipitData AWS/Azure KPI dashboard",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Thur AM (day after FOMC)."},
    {"date": "2026-06-25", "time": "AM", "event": "YipitData AWS/Azure KPI dashboard",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Thur AM."},
    {"date": "2026-07-02", "time": "AM", "event": "YipitData AWS/Azure KPI dashboard",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Thur AM."},
    {"date": "2026-07-09", "time": "AM", "event": "YipitData AWS/Azure KPI dashboard",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Thur AM."},
    {"date": "2026-07-15", "time": "—", "event": "YipitData Cloud Research monthly report",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "M",
     "positioning": "N-A",
     "notes": "Last YD cloud read before AMZN Q2 print on Jul 30."},
    {"date": "2026-07-16", "time": "AM", "event": "YipitData AWS/Azure KPI dashboard",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Thur AM."},
    {"date": "2026-07-23", "time": "AM", "event": "YipitData AWS/Azure KPI dashboard",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Last YD weekly before AMZN Q2 print."},
    {"date": "2026-07-30", "time": "AM", "event": "YipitData AWS/Azure KPI dashboard",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Lands on AMZN earnings day."},

    # ---- NVDA (NVIDIA) ----
    {"date": "2026-05-20", "time": "AMC (2:00pm PT call)", "event": "Q1 FY27 earnings",
     "tickers": ["NVDA"], "type": "Earnings", "impact": "H",
     "positioning": "TBD",
     "notes": "Fiscal Q1 ended Apr 26, 2026. Largest catalyst — focus: data center revenue trajectory, Blackwell ramp, AI demand color, China commentary, Q2 guide. Lands one day after Google I/O keynote (5/19)."},
    {"date": "2026-06-01", "time": "8:00pm PT (11am Taiwan 6/1)", "event": "NVIDIA GTC Taipei keynote (Jensen Huang)",
     "tickers": ["NVDA"], "type": "Product", "impact": "H",
     "positioning": "Long",
     "notes": "Day before Computex opens. Major AI / data center product reveal venue; historically moves stock pre-market. GTC sessions Jun 2-4 at TICC."},
    {"date": "2026-06-02", "time": "—", "event": "Computex Taipei (Jun 2-5)",
     "tickers": ["NVDA", "TSM"], "type": "Industry", "impact": "M",
     "positioning": "Neutral",
     "notes": "Major Asian semis/AI hardware conference. NVDA + TSM both present. Watch keynotes from other AI partners (AMD/Intel/Supermicro)."},
    {"date": "2026-07-19", "time": "—", "event": "SIGGRAPH 2026 (Jul 19-23, LA)",
     "tickers": ["NVDA"], "type": "Industry", "impact": "L",
     "positioning": "Neutral",
     "notes": "Computer-graphics conference; NVDA AI/Omniverse keynotes typical. Lower stock-move impact than GTC but watch for Omniverse / robotics announcements."},

    # ---- GOOG (Alphabet) ----
    {"date": "2026-05-19", "time": "10:00am PT", "event": "Google I/O 2026 keynote (Day 1 of 2)",
     "tickers": ["GOOG"], "type": "Product", "impact": "H",
     "positioning": "Long bias",
     "notes": "Shoreline Amphitheatre, Mountain View. AI breakthroughs across Gemini, Android, search. Historically the biggest non-earnings catalyst for GOOG; Gemini + ads commentary moves stock."},
    {"date": "2026-07-23", "time": "AMC", "event": "Q2 2026 earnings (date unconfirmed; Thu cadence)",
     "tickers": ["GOOG"], "type": "Earnings", "impact": "H",
     "positioning": "TBD",
     "notes": "Watch Search revenue (AI cannibalization concerns), YouTube growth, Google Cloud growth + margin, capex commentary. Date is historical-pattern forecast; verify on IR page closer to print."},

    # ---- GTLB (GitLab) ----
    {"date": "2026-06-09", "time": "AMC (date approx)", "event": "Q1 FY27 earnings",
     "tickers": ["GTLB"], "type": "Earnings", "impact": "H",
     "positioning": "TBD",
     "notes": "Fiscal Q1 ended Apr 30, 2026. Early-June pattern; date approximate (early-/mid-Jun). Watch ARR growth, Duo AI uptake commentary, FY27 guide refresh. Verify against IR ~2 weeks ahead."},
    {"date": "2026-06-02", "time": "—", "event": "William Blair Growth Stock Conf (Jun 2-3) — likely",
     "tickers": ["GTLB"], "type": "Conference", "impact": "M",
     "positioning": "Neutral",
     "notes": "GTLB has historically presented at William Blair. Lands just before earnings; could see incremental commentary."},

    # ---- TSM (TSMC) ----
    {"date": "2026-06-10", "time": "AM Taiwan", "event": "TSMC May 2026 monthly revenue release",
     "tickers": ["TSM"], "type": "Alt-Data", "impact": "M",
     "positioning": "N-A",
     "notes": "TSMC reports monthly revenue ~10th of each month (Taiwan time). Provides first read on AI/HPC demand each month — moves NVDA / AMD / TSM."},
    {"date": "2026-07-10", "time": "AM Taiwan", "event": "TSMC June 2026 monthly revenue release",
     "tickers": ["TSM"], "type": "Alt-Data", "impact": "M",
     "positioning": "N-A",
     "notes": "Last monthly print before Q2 earnings — closely watched for Q2 trend confirmation."},
    {"date": "2026-07-16", "time": "BMO (Taiwan)", "event": "Q2 2026 earnings",
     "tickers": ["TSM"], "type": "Earnings", "impact": "H",
     "positioning": "TBD",
     "notes": "Q2 26 guide: $39.0-40.2B revenue (+32% YoY, +10% QoQ at midpoint). Focus: AI/HPC mix, 3nm/2nm yield + capacity, Arizona ramp, FY26 capex update."},
    {"date": "2026-08-10", "time": "AM Taiwan", "event": "TSMC July 2026 monthly revenue release (at window edge)",
     "tickers": ["TSM"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A",
     "notes": "First monthly print after Q2 earnings; sets up Q3 narrative."},

    # ---- Broker-conference participation for new tickers (TBC) ----
    {"date": "2026-05-18", "time": "—", "event": "JPM 54th Global TMT Conf (May 18-20) — see existing row; GOOG/NVDA/GTLB likely present",
     "tickers": ["GOOG", "NVDA", "GTLB"], "type": "Conference", "impact": "M",
     "positioning": "Neutral",
     "notes": "Boston. Existing JPM TMT row above covers the conference itself; this row tracks the new tickers' likely participation."},
    {"date": "2026-06-03", "time": "—", "event": "BofA Global Technology Conf — GOOG/NVDA/GTLB likely",
     "tickers": ["GOOG", "NVDA", "GTLB"], "type": "Conference", "impact": "M",
     "positioning": "Neutral", "notes": "San Francisco. Already on calendar — adding the new tickers to participation list."},
    {"date": "2026-06-09", "time": "—", "event": "Mizuho Global Technology Conf (Jun 9-10) — NVDA/TSM (semis)",
     "tickers": ["NVDA", "TSM"], "type": "Conference", "impact": "L",
     "positioning": "Neutral", "notes": "NY. Heavy semis coverage; existing row tracks the conference itself."},

    # ---- AMZN + GOOG: YipitData Cloud Research applies to BOTH per YD doc ----
    # (Cloud Research covers AMZN/MSFT/GOOG/ORCL — note that the AMZN AWS/Azure
    # weekly dashboard rows above also include Google Cloud KPI monthly. GOOG-
    # specific cloud monthly read is bundled into the same publication.)
    {"date": "(recurring)", "time": "—", "event": "YipitData Cloud Research — GOOG Cloud KPI monthly",
     "tickers": ["GOOG"], "type": "Alt-Data", "impact": "M",
     "positioning": "N-A",
     "notes": "Per YipitData publishing-frequency doc: Cloud Research dashboard includes AWS / Azure / GCP / ORCL. AWS/Azure are weekly Thu AM; Google Cloud is monthly. AMZN rows above already cover the AWS-side cadence."},

    # CE / Earnest US card-panel — refreshed weekly on Fridays per skill spec.
    # AMZN is well-covered (Amazon.com US retail); MDB/SNOW are B2B SaaS → not covered.
    {"date": "2026-05-15", "time": "Fri", "event": "Consumer Edge / Earnest US card-panel refresh (weekly)",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A",
     "notes": "Weekly Fri refresh. AMZN retail captured well; MDB/SNOW NOT covered (enterprise B2B)."},
    {"date": "2026-05-22", "time": "Fri", "event": "CE / Earnest card-panel refresh",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Fri refresh."},
    {"date": "2026-05-29", "time": "Fri", "event": "CE / Earnest card-panel refresh",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "M",
     "positioning": "N-A",
     "notes": "Weekly Fri refresh — first AMZN read after SNOW/MDB prints; useful for triangulating tone into AMZN setup."},
    {"date": "2026-06-05", "time": "Fri", "event": "CE / Earnest card-panel refresh",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Fri refresh."},
    {"date": "2026-06-12", "time": "Fri", "event": "CE / Earnest card-panel refresh",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Fri refresh."},
    {"date": "2026-06-19", "time": "Fri", "event": "CE / Earnest card-panel refresh",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "M",
     "positioning": "N-A",
     "notes": "Weekly Fri refresh — first card-panel read after Prime Day (week of Jun 15); GMV signal."},
    {"date": "2026-06-26", "time": "Fri", "event": "CE / Earnest card-panel refresh",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "M",
     "positioning": "N-A", "notes": "Weekly Fri refresh — full post-Prime-Day capture."},
    {"date": "2026-07-03", "time": "Fri", "event": "CE / Earnest card-panel refresh",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Fri refresh (may slip — July 4th observed)."},
    {"date": "2026-07-10", "time": "Fri", "event": "CE / Earnest card-panel refresh",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Fri refresh."},
    {"date": "2026-07-17", "time": "Fri", "event": "CE / Earnest card-panel refresh",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Fri refresh."},
    {"date": "2026-07-24", "time": "Fri", "event": "CE / Earnest card-panel refresh",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "M",
     "positioning": "N-A",
     "notes": "Last CE / Earnest weekly refresh before AMZN Q2 print on Jul 30 — critical pre-print read."},
    {"date": "2026-07-31", "time": "Fri", "event": "CE / Earnest card-panel refresh",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Fri refresh — first reaction-window cut after AMZN print."},
    {"date": "2026-08-07", "time": "Fri", "event": "CE / Earnest card-panel refresh",
     "tickers": ["AMZN"], "type": "Alt-Data", "impact": "L",
     "positioning": "N-A", "notes": "Weekly Fri refresh."},
]


# ---------------------------------------------------------------------------
# Fold in Cleveland-CC cadence + forward-looking pre/post-print CC catalysts
# ---------------------------------------------------------------------------
import re as _re

_TICKER_IN_SUBJ = _re.compile(
    r"\b(AMZN|MDB|SNOW|GTLB|NVDA|GOOG|GOOGL|TSM|TSMC|"
    r"MongoDB|Snowflake|Amazon|GitLab|NVIDIA|Nvidia|"
    r"Alphabet|Google|Taiwan Semiconductor)\b",
    _re.I,
)


def _norm(s: str) -> str:
    s = s.upper()
    return {
        "AMAZON": "AMZN", "AMAZON.COM": "AMZN",
        "MONGODB": "MDB",
        "SNOWFLAKE": "SNOW",
        "GITLAB": "GTLB",
        "NVIDIA": "NVDA",
        "ALPHABET": "GOOG", "GOOGLE": "GOOG", "GOOGL": "GOOG",
        "TSMC": "TSM", "TAIWAN SEMICONDUCTOR": "TSM",
    }.get(s, s)


WINDOW_END = date(2026, 8, 10)


def _project_dates(dates: list[date], window_end: date) -> tuple[list[date], dict]:
    """Cluster historical dates (consecutive within 7 days) into events, then
    forward-project using the median inter-cluster gap. Returns (projected, stats)."""
    if not dates:
        return [], {}
    dates = sorted(set(dates))
    clusters = [[dates[0]]]
    for d in dates[1:]:
        if (d - clusters[-1][-1]).days <= 7:
            clusters[-1].append(d)
        else:
            clusters.append([d])
    if len(clusters) < 2:
        # Not enough clusters to estimate a gap — fall back to "no projection".
        return [], {"clusters": len(clusters), "n": len(dates), "last": dates[-1]}

    starts = [c[0] for c in clusters]
    gaps = [(starts[i + 1] - starts[i]).days for i in range(len(starts) - 1)]
    # Use median: robust to outlier inter-print gaps.
    import statistics as _st
    median_gap = int(round(_st.median(gaps)))
    if median_gap < 7:
        median_gap = 7  # floor — never project sub-weekly
    projected = []
    d = starts[-1]
    while True:
        d = d + timedelta(days=median_gap)
        if d > window_end:
            break
        projected.append(d)
    stats = {
        "clusters": len(clusters),
        "n": len(dates),
        "last_cluster_start": starts[-1],
        "median_gap_d": median_gap,
        "gaps": gaps,
    }
    return projected, stats


def merge_outlook(rows: list[dict]) -> list[dict]:
    if not OUTLOOK_JSON.exists():
        print("[info] outlook_scan.json not present — skipping Cleveland-CC merge")
        return rows
    try:
        data = json.loads(OUTLOOK_JSON.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[warn] failed to read outlook_scan.json: {e}")
        return rows

    matches = data.get("matches", [])
    if not matches:
        return rows

    # Subject-line filter for ticker-specific Cleveland notes (cleaner signal
    # than body mentions, which include every cross-ticker weekly digest).
    cc_subj = {tk: set() for tk in ["AMZN", "MDB", "SNOW", "GTLB", "NVDA", "GOOG", "TSM"]}
    cc_body = {tk: set() for tk in ["AMZN", "MDB", "SNOW", "GTLB", "NVDA", "GOOG", "TSM"]}
    for m in matches:
        if not m.get("is_cleveland"):
            continue
        received = (m.get("received") or "")[:10]
        if not received:
            continue
        subj_hits = sorted({_norm(h) for h in _TICKER_IN_SUBJ.findall(m.get("subject") or "")})
        for tk in subj_hits:
            if tk in cc_subj:
                cc_subj[tk].add(received)
        for t in m.get("tickers", []):
            tk = _norm(t)
            if tk in cc_body:
                cc_body[tk].add(received)

    for ticker in ["AMZN", "MDB", "SNOW", "GTLB", "NVDA", "GOOG", "TSM"]:
        d_set = cc_subj[ticker]
        if not d_set:
            continue
        d_list = sorted(datetime.strptime(d, "%Y-%m-%d").date() for d in d_set)
        projected, stats = _project_dates(d_list, WINDOW_END)
        # Filter to dates strictly in the future (today onward)
        projected = [d for d in projected if d >= TODAY]
        if not projected:
            # Not enough history to project — keep a single cadence summary row.
            rows.append({
                "date": "(insufficient history)",
                "time": "—",
                "event": (f"Cleveland CC on {ticker} — insufficient history to project "
                          f"({len(d_list)} historical note(s))"),
                "tickers": [ticker],
                "type": "Alt-Data",
                "impact": "L",
                "positioning": "N-A",
                "notes": (f"Last note: {d_list[-1]}. Need ≥2 clusters of historical dates "
                          f"to estimate a forward cadence. See outlook_scan.json."),
            })
            continue

        cadence_label = f"~every {stats['median_gap_d']}d"
        for i, d in enumerate(projected, 1):
            rows.append({
                "date": d.isoformat(),
                "time": "est.",
                "event": (f"Cleveland Research CC on {ticker} (projected, "
                          f"{cadence_label})"),
                "tickers": [ticker],
                "type": "Alt-Data",
                "impact": "M" if ticker == "AMZN" else "L",
                "positioning": "N-A",
                "notes": (f"Projection #{i}. Based on {stats['clusters']} historical "
                          f"clusters ({stats['n']} notes) over last 12mo from "
                          f"\\Broker Research\\Cleveland; median inter-cluster gap "
                          f"{stats['median_gap_d']}d, last historical cluster start "
                          f"{stats['last_cluster_start']}. "
                          f"Forecast — verify against the folder closer to the date."),
            })

    return rows


# ---------------------------------------------------------------------------
# Build workbook
# ---------------------------------------------------------------------------
HEADER_FILL = PatternFill("solid", fgColor="1F2937")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
THIN = Side(style="thin", color="C0C0C0")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

IMPACT_FILL = {
    "H": PatternFill("solid", fgColor="FCA5A5"),  # red-ish
    "M": PatternFill("solid", fgColor="FDE68A"),  # amber
    "L": PatternFill("solid", fgColor="BBF7D0"),  # green
}


def build_workbook(rows: list[dict]) -> None:
    rows = sorted(rows, key=lambda r: (r["date"], r.get("time", "")))
    wb = openpyxl.Workbook()

    # ---- Sheet 1: combined sortable calendar ----
    ws = wb.active
    ws.title = "Calendar"
    cols = ["Date", "Time", "Event", "Tickers", "Type", "Impact", "Positioning", "Notes"]
    for i, c in enumerate(cols, 1):
        cell = ws.cell(row=1, column=i, value=c)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="left", vertical="center")
        cell.border = BORDER
    for ridx, r in enumerate(rows, start=2):
        ws.cell(row=ridx, column=1, value=r["date"]).border = BORDER
        ws.cell(row=ridx, column=2, value=r.get("time", "")).border = BORDER
        ws.cell(row=ridx, column=3, value=r["event"]).border = BORDER
        ws.cell(row=ridx, column=4, value=", ".join(r["tickers"])).border = BORDER
        ws.cell(row=ridx, column=5, value=r["type"]).border = BORDER
        impact_cell = ws.cell(row=ridx, column=6, value=r["impact"])
        impact_cell.border = BORDER
        impact_cell.alignment = Alignment(horizontal="center")
        if r["impact"] in IMPACT_FILL:
            impact_cell.fill = IMPACT_FILL[r["impact"]]
        ws.cell(row=ridx, column=7, value=r["positioning"]).border = BORDER
        notes_cell = ws.cell(row=ridx, column=8, value=r["notes"])
        notes_cell.border = BORDER
        notes_cell.alignment = Alignment(wrap_text=True, vertical="top")

    widths = [12, 18, 50, 18, 12, 8, 12, 80]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    # ---- Per-ticker sheets ----
    for ticker in ["AMZN", "MDB", "SNOW", "NVDA", "GOOG", "GTLB", "TSM", "MACRO"]:
        sub = [r for r in rows if ticker in r["tickers"]]
        s = wb.create_sheet(ticker)
        for i, c in enumerate(cols, 1):
            cell = s.cell(row=1, column=i, value=c)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="left", vertical="center")
            cell.border = BORDER
        for ridx, r in enumerate(sub, start=2):
            s.cell(row=ridx, column=1, value=r["date"]).border = BORDER
            s.cell(row=ridx, column=2, value=r.get("time", "")).border = BORDER
            s.cell(row=ridx, column=3, value=r["event"]).border = BORDER
            s.cell(row=ridx, column=4, value=", ".join(r["tickers"])).border = BORDER
            s.cell(row=ridx, column=5, value=r["type"]).border = BORDER
            impact_cell = s.cell(row=ridx, column=6, value=r["impact"])
            impact_cell.border = BORDER
            impact_cell.alignment = Alignment(horizontal="center")
            if r["impact"] in IMPACT_FILL:
                impact_cell.fill = IMPACT_FILL[r["impact"]]
            s.cell(row=ridx, column=7, value=r["positioning"]).border = BORDER
            notes_cell = s.cell(row=ridx, column=8, value=r["notes"])
            notes_cell.border = BORDER
            notes_cell.alignment = Alignment(wrap_text=True, vertical="top")
        for i, w in enumerate(widths, 1):
            s.column_dimensions[get_column_letter(i)].width = w
        s.freeze_panes = "A2"
        s.auto_filter.ref = s.dimensions

    # ---- Methodology sheet ----
    m = wb.create_sheet("Methodology")
    method_lines = [
        ("Catalyst Calendar — MDB / SNOW / AMZN", True),
        (f"Generated: {TODAY.isoformat()}", False),
        ("", False),
        ("Coverage window: 2026-05-12 → 2026-08-10 (~90 days)", False),
        ("Macro layer: light — FOMC, CPI, US retail sales only", False),
        ("", False),
        ("Sources:", True),
        ("  • Earnings dates: company IR press releases + Snowflake/MongoDB IR", False),
        ("  • Conferences: broker IR pages (JPM, Bernstein, BofA, William Blair, Stifel, Mizuho, Rosenblatt, KeyBanc, Oppenheimer)", False),
        ("  • Outlook 12-month inbox scan (catalyst-calendar/2026-05-12/outlook_scan.json)", False),
        ("  • AMZN Prime Day: aboutamazon.com announcement (June 2026 confirmed, exact dates TBD)", False),
        ("  • AMZN AGM: 2026 Proxy Statement", False),
        ("  • Snowflake Summit 26: snowflake.com/summit (Jun 1-4 SF Moscone)", False),
        ("  • Macro: federalreserve.gov FOMC calendar, BLS CPI schedule, Census Bureau retail-sales schedule", False),
        ("  • YipitData cadence: catalyst-calendar/YipitData_publishing_frequency.docx", False),
        ("", False),
        ("Alt-data coverage by ticker:", True),
        ("  • AMZN: YipitData Cloud Research (AWS KPI weekly Thur AM; monthly report 2nd-3rd week); CE/Earnest US card panel refreshed weekly Fri (retail)", False),
        ("  • MDB:  No YipitData research product; B2B Enterprise Cloud Data is a feed (excluded as catalyst per skill rules)", False),
        ("  • SNOW: No YipitData research product; same exclusion as MDB", False),
        ("  • Cleveland Research channel-check cadence: deduced from inbox scan (see outlook_scan.json)", False),
        ("", False),
        ("Caveats:", True),
        ("  • Conference participation lists are not yet confirmed for AMZN/MDB/SNOW — flagged 'TBC' where applicable; verify via each company's IR events page closer to the date", False),
        ("  • Prime Day 2026 specific dates not yet officially confirmed by Amazon", False),
        ("  • Some macro release dates (CPI Jun/Jul, Retail Sales May/Jun) are approximate to ±1 day", False),
        ("  • Earnings dates can still move — verify against Bloomberg/IR before any pre-positioning", False),
    ]
    for i, (text, bold) in enumerate(method_lines, 1):
        c = m.cell(row=i, column=1, value=text)
        if bold:
            c.font = Font(bold=True, size=12)
    m.column_dimensions["A"].width = 140

    wb.save(OUT_XLSX)
    print(f"Wrote {OUT_XLSX}")


# ---------------------------------------------------------------------------
# Weekly preview markdown (skill Step 4)
# ---------------------------------------------------------------------------
def write_weekly_preview(rows: list[dict]) -> None:
    # "This Week" = May 12-18; "Next Week" = May 19-25
    this_week_start, this_week_end = date(2026, 5, 12), date(2026, 5, 18)
    next_week_start, next_week_end = date(2026, 5, 19), date(2026, 5, 25)
    two_weeks_out_end = date(2026, 6, 1)

    def in_window(rstart, rend, r):
        try:
            d = datetime.strptime(r["date"], "%Y-%m-%d").date()
        except Exception:
            return False
        return rstart <= d <= rend

    def fmt_row(r):
        return (f"- **{r['date']}** ({r.get('time','—')}) — {r['event']} "
                f"`[{', '.join(r['tickers'])}]` "
                f"_Impact: {r['impact']} | Position: {r['positioning']}_  \n"
                f"  {r['notes']}")

    this_week = [r for r in rows if in_window(this_week_start, this_week_end, r)]
    next_week = [r for r in rows if in_window(next_week_start, next_week_end, r)]
    two_out = [r for r in rows if in_window(next_week_end, two_weeks_out_end, r)]

    high_impact_ahead = [r for r in rows if r["impact"] == "H"]

    lines = []
    lines.append(f"# Catalyst Calendar — Weekly Preview (week of {this_week_start.isoformat()})")
    lines.append("")
    lines.append("**Coverage:** AMZN, MDB, SNOW | **Horizon:** next ~90 days | **Generated:** "
                 f"{TODAY.isoformat()}")
    lines.append("")
    lines.append("## This Week's Key Events")
    if this_week:
        for r in sorted(this_week, key=lambda x: (x["date"], x.get("time", ""))):
            lines.append(fmt_row(r))
    else:
        lines.append("_No tracked events this week._")
    lines.append("")

    lines.append("## Next Week Preview")
    if next_week:
        for r in sorted(next_week, key=lambda x: (x["date"], x.get("time", ""))):
            lines.append(fmt_row(r))
    else:
        lines.append("_No tracked events next week._")
    lines.append("")

    lines.append("## Two Weeks Out (heads-up)")
    if two_out:
        for r in sorted(two_out, key=lambda x: (x["date"], x.get("time", ""))):
            lines.append(fmt_row(r))
    else:
        lines.append("_Quiet._")
    lines.append("")

    lines.append("## Position Implications")
    lines.append("")
    lines.append("**Binary print risk (May 27 / May 28):**  ")
    lines.append("- SNOW (5/27 AMC) and MDB (5/28 AMC) print back-to-back. Both are growth-software names heavily exposed to AI-workload narrative — earnings risk is highly correlated. Consider sizing or hedging accordingly; one print sets up the read on the other.")
    lines.append("")
    lines.append("**SNOW Summit overhang (Jun 1-4):**  ")
    lines.append("- Summit lands 4 trading days after SNOW print. Historically the keynote drives a short-term lift on product/AI announcements; a soft print + Summit can produce sharp dip-buy opportunity, while a strong print into Summit can compound. Watch Cortex / agents announcements.")
    lines.append("")
    lines.append("**AMZN Prime Day shift to June:**  ")
    lines.append("- Confirmed shift from July → June 2026 means Q2 print on Jul 30 will fully reflect Prime Day GMV (vs typical Q3 partial). YipitData AWS weekly + CE/Earnest retail panels are the highest-frequency reads ahead of print.")
    lines.append("")
    lines.append("**FOMC overlap:**  ")
    lines.append("- Jul 29 FOMC lands one day before AMZN's Jul 30 print — non-trivial setup risk if the Fed surprises.")
    lines.append("")
    lines.append("**High-impact events still ahead (next 90d):**")
    for r in sorted(high_impact_ahead, key=lambda x: x["date"]):
        lines.append(f"- {r['date']} — {r['event']} `[{', '.join(r['tickers'])}]`")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## Methodology")
    lines.append("")
    lines.append("- Earnings/conference dates sourced from company IR press releases and broker conference pages")
    lines.append("- AMZN alt-data: YipitData Cloud Research (AWS KPI weekly Thursday AM; monthly report 2nd-3rd week); CE/Earnest US card panel refreshed **weekly on Fridays** per skill spec")
    lines.append("- MDB/SNOW are not in YipitData's research roster (only the B2B Enterprise Cloud Data **feed**, which is excluded as a catalyst per skill rules)")
    lines.append("- CE/Earnest are credit/debit card US consumer panels — NOT relevant for MDB/SNOW (B2B SaaS)")
    lines.append("- Cleveland Research channel-check cadence deduced from a 12-month Outlook scan (`outlook_scan.json`)")
    lines.append("- Conference attendance lists for AMZN/MDB/SNOW are TBC until each company's IR confirms — re-verify ~2 weeks ahead")
    lines.append("- Macro layer is intentionally light: only FOMC, CPI, and US retail sales (the prints that materially move the three names)")
    lines.append("")
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT_MD}")


if __name__ == "__main__":
    rows = merge_outlook(list(CATALYSTS))
    build_workbook(rows)
    write_weekly_preview(rows)
