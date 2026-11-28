"""
Build the combined catalyst calendar workbook + weekly preview for the full
watchlist universe (see tickers.py).

Coverage:  next ~90 days (TODAY -> TODAY + 90)
Layer:     company-specific earnings + alt-data + conferences + light macro

Outputs:
  • catalyst_calendar.xlsx   — Calendar sheet + per-ticker sheets + Methodology
  • weekly_preview.html      — standalone styled HTML (also used as the email body)
  • cleveland_scan.json (read) — from scan_cleveland.py (on-disk Cleveland notes)
"""
from __future__ import annotations
import json
import re
import statistics
from datetime import date, datetime, timedelta
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from tickers import TICKERS, all_tickers, aliases_for_regex, alias_to_ticker, by_ticker
from earnings import EARNINGS

HERE = Path(__file__).parent
OUT_XLSX = HERE / "catalyst_calendar.xlsx"
OUT_HTML = HERE / "weekly_preview.html"
CLEVELAND_JSON = HERE / "cleveland_scan.json"

TODAY = date.today()
# 2026-05-29: extended 90 -> 100 days to capture the early-Sept Q2 prints of newly-added
# CRM (Aug 26) / OKTA (Sep 2) / NTNX (Sep 2) / BRZE (~Sep 4). No conferences/macro are
# defined past mid-Aug, so the extension only adds those earnings + a few recurring alt-data rows.
# 2026-06-05: extended 100 -> 115 days so the Sid-supplied mid/late-Sept SaaS events
# (Dreamforce Sep 15-17, INBOUND Sep 16-18, INTU Investor Day Sep 17, MNDY Elevate Sep 17,
# Oktane Sep 22-24) are visible in this run rather than waiting for the next rebuild.
WINDOW_END = TODAY + timedelta(days=115)

# Subject-line ticker regex (mirrors scan_cleveland.py)
_aliases = aliases_for_regex()
_TICKER_IN_SUBJ = re.compile(
    r"\b(" + "|".join(re.escape(a) for a in _aliases) + r")\b",
    re.I,
)
_ALIAS = alias_to_ticker()


def _norm(s: str) -> str:
    return _ALIAS.get(s.upper(), s.upper())


# ---------------------------------------------------------------------------
# 1. EARNINGS rows (from earnings.py)
# ---------------------------------------------------------------------------
def earnings_rows() -> list[dict]:
    rows = []
    for ev in EARNINGS:
        if not (TODAY.isoformat() <= ev["date"] <= WINDOW_END.isoformat()):
            continue
        approx_tag = " (date approx)" if ev["status"] == "approx" else ""
        rows.append({
            "date": ev["date"],
            "time": ev["time"],
            "event": f"{ev['ticker']} {ev['focal_quarter']} earnings{approx_tag}",
            "tickers": [ev["ticker"]],
            "type": "Earnings",
            "impact": "H",
            "positioning": "TBD",
            "notes": ev["focus"] + (" Verify against IR ~2 weeks ahead." if ev["status"] == "approx" else ""),
            "_tz": ev["tz"],
            "_status": ev["status"],
        })
    return rows


# ---------------------------------------------------------------------------
# 2. MACRO rows (light layer: FOMC, CPI, retail sales)
# ---------------------------------------------------------------------------
MACRO_EVENTS = [
    {"date": "2026-06-10", "time": "08:30 ET", "event": "US CPI (May)",
     "tickers": ["MACRO"], "impact": "M",
     "notes": "Last CPI before June FOMC. Tone-setter for rate-sensitive growth multiples (MDB/SNOW/GTLB/SHOP)."},
    {"date": "2026-06-17", "time": "14:00 ET", "event": "FOMC decision + SEP + presser",
     "tickers": ["MACRO"], "impact": "M",
     "notes": "Dot-plot meeting. Discount-rate impact across long-duration tech."},
    {"date": "2026-06-17", "time": "08:30 ET", "event": "US Advance Retail Sales (May)",
     "tickers": ["MACRO", "AMZN"], "impact": "M",
     "notes": "Captures early-June Prime-Day spillover; nonstore retail Y/Y is the AMZN read-through."},
    {"date": "2026-07-15", "time": "08:30 ET", "event": "US CPI (June) — approx",
     "tickers": ["MACRO"], "impact": "M",
     "notes": "BLS schedule typically 10th-15th of month; ±1 day. Last CPI before earnings week kicks off."},
    {"date": "2026-07-16", "time": "08:30 ET", "event": "US Advance Retail Sales (June) — approx",
     "tickers": ["MACRO", "AMZN"], "impact": "H",
     "notes": "Largest read-through into AMZN Q2 print; captures June Prime Day GMV."},
    {"date": "2026-07-29", "time": "14:00 ET", "event": "FOMC decision + presser",
     "tickers": ["MACRO"], "impact": "M",
     "notes": "Lands one day before AMZN print and same day as META/MSFT prints — Fed surprise = correlated risk."},
    {"date": "2026-08-13", "time": "08:30 ET", "event": "US CPI (July) — approx",
     "tickers": ["MACRO"], "impact": "M",
     "notes": "Mid-summer print; usually a quieter beat-or-miss reaction post-FOMC."},
]


def macro_rows() -> list[dict]:
    return [{
        **e,
        "type": "Macro",
        "positioning": "Neutral",
    } for e in MACRO_EVENTS if TODAY.isoformat() <= e["date"] <= WINDOW_END.isoformat()]


# ---------------------------------------------------------------------------
# 3. CONFERENCE rows
# Roster derived from skill notes (broker spring/summer tech cycle) + assigned
# tickers based on sector mapping.
# ---------------------------------------------------------------------------
def _tickers_in_sectors(sectors: set[str]) -> list[str]:
    return [t["ticker"] for t in TICKERS if t["sector"] in sectors]


TECH_SECTORS = {"tech-megacap", "saas", "semis", "internet", "ads", "media", "fintech"}
CONSUMER_SECTORS = {"consumer-discretionary", "travel"}

CONFERENCES = [
    {"date": "2026-05-18", "end_date": "2026-05-20", "time": "—",
     "event": "JPM 54th Global TMT Conf (Boston)",
     "tickers": _tickers_in_sectors(TECH_SECTORS),
     "impact": "H",
     "notes": "Largest spring tech conference. Issuer participation TBC via IR pages — verify week-of."},
    {"date": "2026-05-19", "end_date": "2026-05-19", "time": "—",
     "event": "Google I/O 2026 keynote (Mountain View)",
     "tickers": ["GOOG"],
     "impact": "H",
     "notes": "Shoreline Amphitheatre. Keynote 10am PT / 6pm BST. Biggest non-earnings catalyst for GOOG."},
    {"date": "2026-05-20", "end_date": "2026-05-22", "time": "—",
     "event": "Microsoft Build 2026 (Seattle)",
     "tickers": ["MSFT"],
     "impact": "M",
     "notes": "Annual developer conference. AI / Copilot / Azure announcements."},
    {"date": "2026-05-27", "end_date": "2026-05-28", "time": "—",
     "event": "Bernstein 42nd Strategic Decisions Conf (NYC)",
     "tickers": _tickers_in_sectors(TECH_SECTORS | CONSUMER_SECTORS),
     "impact": "M",
     "notes": "Conflicts with SNOW/MDB print dates; AMZN often presents."},
    {"date": "2026-06-01", "end_date": "2026-06-04", "time": "—",
     "event": "Snowflake Summit 26 (SF Moscone)",
     "tickers": ["SNOW"],
     "impact": "H",
     "notes": "20k+ attendees. Major product reveal (Cortex / agents / data clean room). Biggest non-earnings catalyst for SNOW."},
    {"date": "2026-06-01", "end_date": "2026-06-01", "time": "11:00 Taiwan",
     "event": "NVIDIA GTC Taipei keynote (Jensen Huang)",
     "tickers": ["NVDA", "TSM"],
     "impact": "H",
     "notes": "11am Taiwan = 4am BST = 8pm Sun PT. Day before Computex; AI / DC reveals."},
    {"date": "2026-06-02", "end_date": "2026-06-05", "time": "—",
     "event": "Computex Taipei 2026",
     "tickers": ["NVDA", "TSM", "AMD", "ARM"],
     "impact": "M",
     "notes": "Major Asian semis / AI hardware conference. NVDA GTC sessions run in parallel at TICC."},
    {"date": "2026-06-02", "end_date": "2026-06-03", "time": "—",
     "event": "William Blair 46th Growth Stock Conf (Chicago)",
     "tickers": _tickers_in_sectors({"saas", "internet", "ads", "fintech", "consumer-discretionary", "travel"}),
     "impact": "M",
     "notes": "Heavy growth roster historically (GTLB / MNDY / HUBS / SHOP / TTD)."},
    {"date": "2026-06-03", "end_date": "2026-06-05", "time": "—",
     "event": "BofA Global Technology Conf (San Francisco)",
     "tickers": _tickers_in_sectors(TECH_SECTORS),
     "impact": "M",
     "notes": "Broad tech presenter list; semi + software focus."},
    {"date": "2026-06-03", "end_date": "2026-06-04", "time": "—",
     "event": "Stifel Cross-Sector 1x1 Conf (Boston)",
     "tickers": _tickers_in_sectors(TECH_SECTORS | CONSUMER_SECTORS),
     "impact": "L",
     "notes": "Invite-only 1x1 format. Watch for tactical commentary feeding into June prints."},
    {"date": "2026-06-09", "end_date": "2026-06-10", "time": "—",
     "event": "Mizuho Global Technology Conf (NYC)",
     "tickers": _tickers_in_sectors({"semis", "saas", "tech-megacap", "ads"}),
     "impact": "L",
     "notes": "Heavy semis coverage; complements other June tech conferences."},
    {"date": "2026-06-09", "end_date": "2026-06-10", "time": "—",
     "event": "Rosenblatt Tech Summit (virtual)",
     "tickers": _tickers_in_sectors({"semis", "tech-megacap", "saas"}),
     "impact": "L",
     "notes": "Virtual. AI theme."},
    {"date": "2026-08-09", "end_date": "2026-08-11", "time": "—",
     "event": "KeyBanc Tech Leadership Forum (Park City, UT)",
     "tickers": _tickers_in_sectors({"saas", "ads", "fintech", "internet"}),
     "impact": "M",
     "notes": "Strong software roster historically."},

    # ---- SaaS company events — Sid-supplied list 2026-06-05 ----
    # Off-watchlist tickers (TYL/DDOG/PTC/ZS/RBRK/CHKP/IOT/WK/ADSK/CRWD/SNPS/CDNS) are
    # tagged on their rows for context but are NOT in tickers.py (Sid decision 2026-06-05:
    # save events, no watchlist expansion). Watchlist read-throughs noted per row.
    {"date": "2026-06-08", "end_date": "2026-06-11", "time": "—",
     "event": "Zscaler Zenith Live (Las Vegas)",
     "tickers": ["ZS"],
     "impact": "L",
     "notes": "Off-watchlist. Security-platform consolidation narrative; read-through OKTA / NET."},
    {"date": "2026-06-08", "end_date": "2026-06-11", "time": "—",
     "event": "Rubrik Forward (Las Vegas)",
     "tickers": ["RBRK"],
     "impact": "L",
     "notes": "Off-watchlist. Data security / cyber-resilience; same-week overlap with Zenith Live."},
    {"date": "2026-06-09", "end_date": "2026-06-09", "time": "—",
     "event": "Tyler Technologies Investor Day (Frisco, TX)",
     "tickers": ["TYL"],
     "impact": "M",
     "notes": "Off-watchlist. Govtech SaaS; multi-year target refresh typical at investor days."},
    {"date": "2026-06-09", "end_date": "2026-06-09", "time": "—",
     "event": "Cloudflare Investor Day (NYC)",
     "tickers": ["NET"],
     "impact": "H",
     "notes": "Watchlist name. Expect multi-year model targets (rev durability, AI/edge monetization). Crowded SaaS event day (Datadog Dash, Mizuho Tech same window)."},
    {"date": "2026-06-09", "end_date": "2026-06-10", "time": "—",
     "event": "Datadog Dash (NYC)",
     "tickers": ["DDOG"],
     "impact": "M",
     "notes": "Off-watchlist. Observability/AI-agent product reveals; read-through SNOW / MDB infra-software complex."},
    {"date": "2026-06-09", "end_date": "2026-06-10", "time": "—",
     "event": "PTC NEXT Chicago",
     "tickers": ["PTC"],
     "impact": "L",
     "notes": "Off-watchlist. Industrial software / PLM-CAD user event."},
    {"date": "2026-06-15", "end_date": "2026-06-18", "time": "—",
     "event": "Databricks Data + AI Summit (SF)",
     "tickers": ["SNOW", "MDB"],
     "impact": "M",
     "notes": "Databricks is private — tagged to SNOW/MDB as the #1 competitive read-through (lakehouse, AI agents, OLTP/Postgres push). Watch pricing + workload-share claims vs Snowflake Summit (Jun 1-4) messaging."},
    {"date": "2026-06-17", "end_date": "2026-06-18", "time": "—",
     "event": "Check Point Engage (Chicago)",
     "tickers": ["CHKP"],
     "impact": "L",
     "notes": "Off-watchlist. Network security user event."},
    {"date": "2026-06-23", "end_date": "2026-06-25", "time": "—",
     "event": "Figma Config (SF)",
     "tickers": ["FIG"],
     "impact": "M",
     "notes": "Watchlist name. Flagship user conference — product/AI launches are the main non-earnings FIG catalyst."},
    {"date": "2026-06-23", "end_date": "2026-06-26", "time": "—",
     "event": "Samsara Beyond (Las Vegas)",
     "tickers": ["IOT"],
     "impact": "L",
     "notes": "Off-watchlist. Connected-operations / fleet IoT user event."},
    {"date": "2026-07-26", "end_date": "2026-07-29", "time": "—",
     "event": "DAC — Design Automation Conference (Long Beach, CA)",
     "tickers": ["SNPS", "CDNS"],
     "impact": "L",
     "notes": "Off-watchlist (EDA). AI-in-chip-design read-through to NVDA / ARM design ecosystem."},
    {"date": "2026-08-01", "end_date": "2026-08-06", "time": "—",
     "event": "Black Hat USA (Las Vegas)",
     "tickers": ["CRWD", "ZS", "OKTA", "NET"],
     "impact": "L",
     "notes": "Sector-wide cybersecurity event. OKTA / NET are the watchlist names; vendor research releases can move the group."},
    {"date": "2026-08-04", "end_date": "2026-08-06", "time": "—",
     "event": "AI4 Conference (Las Vegas)",
     "tickers": ["NVDA", "MSFT", "GOOG"],
     "impact": "L",
     "notes": "Broad enterprise-AI conference; light single-name signal — tagged to AI complex for awareness only."},
    {"date": "2026-08-31", "end_date": "2026-09-03", "time": "—",
     "event": "CrowdStrike Fal.Con (Las Vegas)",
     "tickers": ["CRWD"],
     "impact": "H",
     "notes": "CRWD off the calendar watchlist but actively tracked (Finance/CRWD earnings tracker). Falcon platform / module-adoption reveals; security read-through ZS / OKTA / NET."},
    {"date": "2026-09-14", "end_date": "2026-09-16", "time": "—",
     "event": "Workiva Amplify (Las Vegas)",
     "tickers": ["WK"],
     "impact": "L",
     "notes": "Off-watchlist. Financial-reporting / ESG SaaS user event."},
    {"date": "2026-09-15", "end_date": "2026-09-17", "time": "—",
     "event": "Autodesk University (Las Vegas)",
     "tickers": ["ADSK"],
     "impact": "L",
     "notes": "Off-watchlist. Design/make platform user event; AEC + manufacturing software read-through."},
    {"date": "2026-09-15", "end_date": "2026-09-17", "time": "—",
     "event": "Dreamforce 2026 (SF)",
     "tickers": ["CRM"],
     "impact": "H",
     "notes": "Watchlist name. Biggest non-earnings CRM catalyst — Agentforce adoption metrics + pricing; lands ~3 weeks after CRM Q2 print (Aug 26 approx)."},
    {"date": "2026-09-16", "end_date": "2026-09-18", "time": "—",
     "event": "HubSpot INBOUND (Boston)",
     "tickers": ["HUBS"],
     "impact": "M",
     "notes": "Watchlist name. Annual product launchpad (Breeze AI agents, pricing/packaging changes)."},
    {"date": "2026-09-17", "end_date": "2026-09-17", "time": "—",
     "event": "Intuit Investor Day (Mountain View, CA)",
     "tickers": ["INTU"],
     "impact": "H",
     "notes": "Watchlist name. FY27 guide framing + segment targets; first investor day of the Sept cluster (same day as MNDY Elevate)."},
    {"date": "2026-09-17", "end_date": "2026-09-17", "time": "—",
     "event": "monday.com Elevate (NYC)",
     "tickers": ["MNDY"],
     "impact": "M",
     "notes": "Watchlist name. User conference — product/AI announcements; modeled ticker (3-stmt fleet)."},
    {"date": "2026-09-22", "end_date": "2026-09-24", "time": "—",
     "event": "Oktane 2026 (Las Vegas)",
     "tickers": ["OKTA"],
     "impact": "M",
     "notes": "Watchlist name. Identity-security flagship; lands ~3 weeks after OKTA Q2 print (Sep 2 approx)."},
]


def conference_rows() -> list[dict]:
    rows = []
    for c in CONFERENCES:
        if not (TODAY.isoformat() <= c["date"] <= WINDOW_END.isoformat()):
            continue
        rows.append({
            "date": c["date"],
            "time": c["time"],
            "event": c["event"],
            "tickers": c["tickers"],
            "type": "Conference",
            "impact": c["impact"],
            "positioning": "Neutral",
            "notes": c["notes"],
            "_end_date": c["end_date"],
        })
    return rows


# ---------------------------------------------------------------------------
# 4. ALT-DATA rows (recurring)
#    a) YipitData AWS/Azure weekly Thursday AM (AMZN, MSFT)
#    b) YipitData Cloud Research monthly report (AMZN, MSFT, GOOG, ORCL)
#    c) YipitData GOOG Cloud KPI monthly
#    d) AMZN Marketplace quarterly
#    e) CE/Earnest US card panel — weekly Fridays — multi-ticker
#    f) TSMC monthly revenue release (~10th of month)
# ---------------------------------------------------------------------------
def _thursdays_in_window() -> list[date]:
    out = []
    d = TODAY
    while d <= WINDOW_END:
        if d.weekday() == 3:  # Thu
            out.append(d)
        d += timedelta(days=1)
    return out


def _fridays_in_window() -> list[date]:
    out = []
    d = TODAY
    while d <= WINDOW_END:
        if d.weekday() == 4:  # Fri
            out.append(d)
        d += timedelta(days=1)
    return out


def ce_covered_tickers() -> list[str]:
    return [t["ticker"] for t in TICKERS if t["ce_card"]]


def yipit_cloud_tickers() -> list[str]:
    return [t["ticker"] for t in TICKERS if t["yipit_cloud"]]


def altdata_rows() -> list[dict]:
    rows = []
    yc = yipit_cloud_tickers()
    # AWS/Azure weekly Thursday — applies to AMZN + MSFT only per skill kit
    aws_azure = [t for t in yc if t in {"AMZN", "MSFT"}]
    for d in _thursdays_in_window():
        rows.append({
            "date": d.isoformat(), "time": "AM",
            "event": "YipitData AWS / Azure KPI dashboard (weekly)",
            "tickers": aws_azure, "type": "Alt-Data", "impact": "L",
            "positioning": "N-A",
            "notes": "Recurring weekly Thursday AM per YipitData publishing-frequency doc."},
        )
    # Monthly YipitData Cloud Research report — 2nd-3rd week each month
    for ym in [(2026, 6, 15), (2026, 7, 14), (2026, 8, 12)]:
        d = date(*ym)
        if TODAY <= d <= WINDOW_END:
            rows.append({
                "date": d.isoformat(), "time": "—",
                "event": "YipitData Cloud Research monthly report (AWS/Azure/GCP/ORCL)",
                "tickers": yc, "type": "Alt-Data", "impact": "M",
                "positioning": "N-A",
                "notes": "Date approximate. Includes AWS/Azure/GCP/ORCL share moves."},
            )
    # AMZN Marketplace quarterly update — assume mid-Jul (post Prime Day)
    rows.append({
        "date": "2026-07-22", "time": "—",
        "event": "YipitData Marketplace quarterly update (AMZN)",
        "tickers": ["AMZN"], "type": "Alt-Data", "impact": "M",
        "positioning": "N-A",
        "notes": "Quarterly per YipitData doc. Date approximate; lands ~1 week pre-AMZN print."},
    )
    # CE/Earnest weekly Friday refresh — single multi-ticker row per Friday
    ce = ce_covered_tickers()
    for d in _fridays_in_window():
        # Skill: AMZN-aligned weeks (post Prime Day, pre-AMZN-print, post-print)
        # get elevated impact; default is L
        impact = "L"
        notes = "Weekly Friday refresh. Consumer-facing US-card-panel covered tickers."
        if d == date(2026, 6, 19):
            impact = "M"
            notes = "Weekly Friday refresh — first read after Prime Day (week of Jun 15)."
        elif d == date(2026, 6, 26):
            impact = "M"
            notes = "Weekly Friday refresh — full post-Prime-Day capture."
        elif d == date(2026, 7, 24):
            impact = "M"
            notes = "Last CE/Earnest weekly refresh before AMZN Q2 print on Jul 30 — critical pre-print read."
        rows.append({
            "date": d.isoformat(), "time": "Fri",
            "event": "Consumer Edge / Earnest US card-panel refresh (weekly)",
            "tickers": ce, "type": "Alt-Data", "impact": impact,
            "positioning": "N-A",
            "notes": notes,
        })
    # TSMC monthly revenue (~10th of month)
    for ym in [(2026, 6, 10), (2026, 7, 10), (2026, 8, 10)]:
        d = date(*ym)
        if TODAY <= d <= WINDOW_END:
            rows.append({
                "date": d.isoformat(), "time": "AM Taiwan",
                "event": f"TSMC {d.strftime('%B')} monthly revenue release",
                "tickers": ["TSM", "NVDA", "AMD", "ARM"],
                "type": "Alt-Data", "impact": "M",
                "positioning": "N-A",
                "notes": "TSMC reports monthly revenue ~10th of each month (Taiwan time). High-frequency read on AI/HPC demand; moves NVDA / AMD / TSM."},
            )
    return rows


# ---------------------------------------------------------------------------
# 5. CLEVELAND CC projections (per ticker) — read outlook_scan.json
# ---------------------------------------------------------------------------
def _project_dates(dates: list[date], window_end: date) -> tuple[list[date], dict]:
    if not dates:
        return [], {}
    dates = sorted(set(dates))
    clusters = [[dates[0]]]
    for d in dates[1:]:
        if (d - clusters[-1][-1]).days <= 7:
            clusters[-1].append(d)
        else:
            clusters.append([d])
    # Need >=3 clusters (>=2 inter-cluster gaps) to estimate a cadence. Two notes give
    # a single gap, which is not a cadence — projecting it forward floods the calendar
    # with spurious rows (e.g. 2 OKTA notes 8d apart implying weekly Cleveland coverage).
    # The on-disk archive is sparse, so under-projecting is the honest default.
    if len(clusters) < 3:
        return [], {"clusters": len(clusters), "n": len(dates), "last": dates[-1]}
    starts = [c[0] for c in clusters]
    gaps = [(starts[i + 1] - starts[i]).days for i in range(len(starts) - 1)]
    median_gap = int(round(statistics.median(gaps)))
    if median_gap < 7:
        median_gap = 7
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


def cleveland_rows() -> list[dict]:
    if not CLEVELAND_JSON.exists():
        print("[info] cleveland_scan.json not present — skipping Cleveland CC merge")
        return []
    data = json.loads(CLEVELAND_JSON.read_text(encoding="utf-8"))
    matches = data.get("matches", [])
    if not matches:
        return []

    cc_subj: dict[str, set[str]] = {t["ticker"]: set() for t in TICKERS if t["cleveland"]}
    for m in matches:
        if not m.get("is_cleveland"):
            continue
        received = (m.get("received") or "")[:10]
        if not received:
            continue
        # Use subj_tickers if available, else fall back to a fresh subject parse
        subj_hits = set(m.get("subj_tickers") or [])
        if not subj_hits:
            subj_hits = {_norm(h) for h in _TICKER_IN_SUBJ.findall(m.get("subject") or "")}
        for tk in subj_hits:
            if tk in cc_subj:
                cc_subj[tk].add(received)

    rows = []
    for ticker, d_set in cc_subj.items():
        if not d_set:
            continue
        d_list = sorted(datetime.strptime(d, "%Y-%m-%d").date() for d in d_set)
        projected, stats = _project_dates(d_list, WINDOW_END)
        projected = [d for d in projected if d >= TODAY]
        if not projected:
            continue
        cadence_label = f"~every {stats['median_gap_d']}d"
        for i, d in enumerate(projected, 1):
            rows.append({
                "date": d.isoformat(), "time": "est.",
                "event": f"Cleveland Research CC on {ticker} (projected, {cadence_label})",
                "tickers": [ticker], "type": "Alt-Data", "impact": "L",
                "positioning": "N-A",
                "notes": (f"Projection #{i}. {stats['clusters']} clusters / "
                          f"{stats['n']} notes over last 12mo; median gap "
                          f"{stats['median_gap_d']}d. Verify against folder closer to the date."),
            })
    return rows


# ---------------------------------------------------------------------------
# Workbook build
# ---------------------------------------------------------------------------
HEADER_FILL = PatternFill("solid", fgColor="1F2937")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
THIN = Side(style="thin", color="C0C0C0")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
IMPACT_FILL = {
    "H": PatternFill("solid", fgColor="FCA5A5"),
    "M": PatternFill("solid", fgColor="FDE68A"),
    "L": PatternFill("solid", fgColor="BBF7D0"),
}


def _write_sheet(ws, rows: list[dict]) -> None:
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
    widths = [12, 18, 60, 28, 12, 8, 12, 80]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = ws.dimensions


def build_workbook(rows: list[dict]) -> None:
    rows = sorted(rows, key=lambda r: (r["date"], r.get("time", "")))
    wb = openpyxl.Workbook()

    ws = wb.active
    ws.title = "Calendar"
    _write_sheet(ws, rows)

    # Per-ticker sheets — only for tickers with at least one row
    ticker_rows: dict[str, list[dict]] = {t: [] for t in all_tickers()}
    ticker_rows["MACRO"] = []
    for r in rows:
        for tk in r["tickers"]:
            if tk in ticker_rows:
                ticker_rows[tk].append(r)
    for tk, sub in ticker_rows.items():
        if not sub:
            continue
        s = wb.create_sheet(tk)
        _write_sheet(s, sub)

    # Methodology sheet
    m = wb.create_sheet("Methodology")
    method_lines = [
        ("Catalyst Calendar — full watchlist", True),
        (f"Generated: {TODAY.isoformat()}", False),
        (f"Coverage window: {TODAY.isoformat()} -> {WINDOW_END.isoformat()} (~100 days)", False),
        (f"Tickers tracked: {len(TICKERS)} (see watchlist)", False),
        ("", False),
        ("Sources:", True),
        ("  - Earnings dates: company IR press releases (confirmed) + prior-year reporting-week pattern (approx)", False),
        ("  - Conferences: broker IR pages + skill kit (JPM, Bernstein, BofA, William Blair, Stifel, Mizuho, Rosenblatt, KeyBanc)", False),
        ("  - On-disk Cleveland notes (Finance/*/cleveland/<TICKER>_<date>.html|pdf) for Cleveland Research CC cadence (NO Outlook)", False),
        ("  - YipitData publishing-frequency doc for Cloud Research weekly/monthly schedule", False),
        ("  - Skill notes for CE/Earnest US-card-panel weekly Friday refresh", False),
        ("", False),
        ("Alt-data coverage matrix:", True),
        ("  - CE/Earnest US card panel: consumer-facing tickers with US card-panel capture (no B2B SaaS)", False),
        ("  - YipitData Cloud Research: AMZN, MSFT, GOOG (Oracle excluded from watchlist)", False),
        ("  - TSMC monthly revenue: TSM + read-through to NVDA / AMD / ARM (AI/HPC complex)", False),
        ("  - Cleveland Research CC: distinct (ticker, date) notes on disk under Finance/*/cleveland/ over last 12mo", False),
        ("", False),
        ("Caveats:", True),
        ("  - Earnings dates flagged 'date approx' require IR verification ~2 weeks ahead", False),
        ("  - Conference participation lists are TBC until each issuer's IR confirms", False),
        ("  - Some macro release dates are estimated to +/-1 day", False),
        ("  - Cleveland CC projection is forecast-only; verify against the folder closer to the date", False),
    ]
    for i, (text, bold) in enumerate(method_lines, 1):
        c = m.cell(row=i, column=1, value=text)
        if bold:
            c.font = Font(bold=True, size=12)
    m.column_dimensions["A"].width = 140

    wb.save(OUT_XLSX)
    print(f"Wrote {OUT_XLSX}  ({len(rows)} rows)")


# ---------------------------------------------------------------------------
# Weekly preview HTML
# ---------------------------------------------------------------------------
def _week_bounds(d: date) -> tuple[date, date]:
    """Return (Mon, Sun) of the week containing d."""
    start = d - timedelta(days=d.weekday())
    return start, start + timedelta(days=6)


def _esc(s) -> str:
    s = "" if s is None else str(s)
    return (s.replace("&", "&amp;")
             .replace("<", "&lt;")
             .replace(">", "&gt;"))


PREVIEW_CSS = """
body { font-family: -apple-system, "Segoe UI", Roboto, Arial, sans-serif;
       font-size: 11pt; color: #1f2937; line-height: 1.45;
       max-width: 1000px; margin: 0 auto; padding: 24px; background: #f9fafb; }
.card { background: #ffffff; padding: 18px 24px; margin-bottom: 14px;
        border: 1px solid #e5e7eb; border-radius: 6px; }
h1   { font-size: 18pt; color: #111827; border-bottom: 2px solid #1f2937;
       padding-bottom: 6px; margin: 0 0 10px 0; }
h2   { font-size: 13pt; color: #111827; margin: 18px 0 8px 0;
       border-bottom: 1px solid #d1d5db; padding-bottom: 3px; }
h3   { font-size: 11pt; color: #1f2937; margin: 14px 0 6px 0; }
.meta { color: #4b5563; }
code { background: #f3f4f6; padding: 1px 5px; border-radius: 3px;
       font-family: Consolas, Monaco, monospace; font-size: 9.5pt;
       color: #1f2937; }
ul   { margin: 6px 0 10px 0; padding-left: 22px; }
li   { margin-bottom: 6px; }
em   { color: #4b5563; font-style: normal; }
.impact-H { color: #b91c1c; font-weight: 700; }
.impact-M { color: #92400e; font-weight: 600; }
.impact-L { color: #166534; font-weight: 500; }
.position { color: #4b5563; }
.note { display: block; margin-top: 3px; color: #374151; }
.empty { color: #6b7280; font-style: italic; }
.high-impact-list li { font-size: 10pt; }
.footer { background: #f3f4f6; padding: 12px 16px; margin-top: 20px;
          border-radius: 6px; font-size: 9pt; color: #4b5563;
          border-left: 3px solid #6b7280; }
.footer strong { color: #1f2937; }
"""


def _row_html(r: dict) -> str:
    tickers = ", ".join(r["tickers"])
    impact = r["impact"]
    return (
        f"<li><strong>{_esc(r['date'])}</strong> "
        f"({_esc(r.get('time', '—'))}) — {_esc(r['event'])} "
        f"<code>[{_esc(tickers)}]</code> "
        f"<em>| Impact: <span class='impact-{impact}'>{impact}</span> "
        f"| Position: <span class='position'>{_esc(r['positioning'])}</span></em>"
        f"<span class='note'>{_esc(r['notes'])}</span></li>"
    )


def write_weekly_preview(rows: list[dict]) -> None:
    this_week_start, this_week_end = _week_bounds(TODAY)
    next_week_start = this_week_end + timedelta(days=1)
    next_week_end = next_week_start + timedelta(days=6)
    two_out_end = next_week_end + timedelta(days=7)

    def in_window(rstart, rend, r):
        try:
            d = datetime.strptime(r["date"], "%Y-%m-%d").date()
        except Exception:
            return False
        return rstart <= d <= rend

    this_week = [r for r in rows if in_window(this_week_start, this_week_end, r)]
    next_week = [r for r in rows if in_window(next_week_start, next_week_end, r)]
    two_out = [r for r in rows if in_window(next_week_end + timedelta(days=1), two_out_end, r)]
    high_impact_ahead = [r for r in rows if r["impact"] == "H"]

    def group_by_day(group):
        from collections import defaultdict
        bucket: dict[str, list[dict]] = defaultdict(list)
        for r in group:
            bucket[r["date"]].append(r)
        return sorted(bucket.items(), key=lambda kv: kv[0])

    def grouped_section(title, group, empty_text):
        parts = [f"<h2>{_esc(title)}</h2>"]
        if not group:
            parts.append(f"<p class='empty'>{_esc(empty_text)}</p>")
            return "\n".join(parts)
        for day, drows in group_by_day(group):
            parts.append(f"<h3>{_esc(day)}</h3><ul>")
            for r in sorted(drows, key=lambda x: (x["impact"] != "H", x.get("time", ""))):
                parts.append(_row_html(r))
            parts.append("</ul>")
        return "\n".join(parts)

    def flat_section(title, group, empty_text):
        parts = [f"<h2>{_esc(title)}</h2>"]
        if not group:
            parts.append(f"<p class='empty'>{_esc(empty_text)}</p>")
            return "\n".join(parts)
        parts.append("<ul>")
        for r in sorted(group, key=lambda x: (x["date"], x["impact"] != "H", x.get("time", ""))):
            parts.append(_row_html(r))
        parts.append("</ul>")
        return "\n".join(parts)

    high_parts = ["<h2>High-Impact Events Still Ahead (next 100d)</h2>",
                  "<ul class='high-impact-list'>"]
    for r in sorted(high_impact_ahead, key=lambda x: x["date"]):
        high_parts.append(
            f"<li>{_esc(r['date'])} — {_esc(r['event'])} "
            f"<code>[{_esc(', '.join(r['tickers']))}]</code></li>"
        )
    high_parts.append("</ul>")

    title = f"Catalyst Calendar — Weekly Preview (week of {this_week_start.isoformat()})"
    header = (
        f"<div class='card'><h1>{_esc(title)}</h1>"
        f"<div class='meta'>"
        f"<strong>Coverage:</strong> {len(TICKERS)} watchlist tickers &nbsp;|&nbsp; "
        f"<strong>Horizon:</strong> {TODAY.isoformat()} → {WINDOW_END.isoformat()} &nbsp;|&nbsp; "
        f"<strong>Generated:</strong> {TODAY.isoformat()}"
        f"</div></div>"
    )

    footer = f"""
<div class='footer'>
  <strong>Methodology</strong><br>
  - Coverage: all {len(TICKERS)} tickers in <code>Finance/Watchlist/Watchlist_tickers.xlsx</code><br>
  - Earnings: company IR press releases (confirmed) or prior-year reporting-week pattern + 52w (approx — flagged in event title)<br>
  - Conferences: skill-kit roster (JPM TMT, Bernstein SD, William Blair, BofA Tech, Mizuho Tech, KeyBanc, etc.) with sector-based participation<br>
  - Alt-data: YipitData Cloud Research (AWS/Azure weekly Thu AM; monthly report 2nd-3rd week; GCP monthly); CE/Earnest US card panel (weekly Fri); TSMC monthly revenue (~10th)<br>
  - Cleveland Research CC: distinct (ticker, date) notes on disk under Finance/*/cleveland/ over last 12mo (NO Outlook); median-inter-cluster-gap projection capped at floor=7d<br>
  - Macro layer is light: FOMC, CPI, US retail sales only<br>
  <br>
  <strong>Caveats:</strong> Earnings dates flagged "date approx" require IR verification ~2 weeks ahead. Conference participation lists are TBC until each issuer's IR confirms. Cleveland CC projections are forecast-only — verify against the folder closer to the date. Some macro release dates are estimated to ±1 day.
</div>
"""

    body = (
        header
        + f"<div class='card'>{grouped_section('This Week', this_week, 'No tracked events this week.')}</div>"
        + f"<div class='card'>{grouped_section('Next Week', next_week, 'Quiet.')}</div>"
        + f"<div class='card'>{flat_section('Two Weeks Out (heads-up)', two_out, 'Quiet.')}</div>"
        + f"<div class='card'>{''.join(high_parts)}</div>"
        + footer
    )

    html = (
        "<!doctype html>\n"
        "<html lang='en'>\n"
        "<head>\n"
        "<meta charset='utf-8'>\n"
        f"<title>{_esc(title)}</title>\n"
        f"<style>{PREVIEW_CSS}</style>\n"
        "</head>\n"
        f"<body>\n{body}\n</body>\n</html>\n"
    )

    OUT_HTML.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT_HTML}")


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import os
    import sys as _sys
    # Mechanical gate: refuse to build if any earnings entry is past-dated or is an
    # unverified `approx` inside the verify window (the ASAN 2026-05-29 failure class).
    from check_earnings_staleness import run_gate
    _ok, _report = run_gate(
        today=TODAY, within=14,
        allow_stale=os.environ.get("CATALYST_ALLOW_STALE") == "1",
        ack_approx=os.environ.get("CATALYST_ACK_APPROX") == "1",
    )
    for _ln in _report:
        print(_ln)
    if not _ok:
        print("[GATE] earnings staleness gate FAILED — refusing to build. IR-verify the "
              "flagged entries (set status=confirmed or correct the date), or set "
              "CATALYST_ALLOW_STALE=1 / CATALYST_ACK_APPROX=1 to override deliberately.",
              file=_sys.stderr)
        _sys.exit(2)

    rows = []
    rows.extend(earnings_rows())
    rows.extend(macro_rows())
    rows.extend(conference_rows())
    rows.extend(altdata_rows())
    rows.extend(cleveland_rows())
    build_workbook(rows)
    write_weekly_preview(rows)
