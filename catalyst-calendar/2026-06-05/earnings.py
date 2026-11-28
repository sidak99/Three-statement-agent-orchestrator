"""
Watchlist earnings dates inside the catalyst-calendar window
(2026-05-29 -> 2026-09-06; ~100 days — extended from the default 90 to capture
the early-Sept Q2 prints of newly-added CRM/OKTA/BRZE/NTNX).

date convention:
  • "yyyy-mm-dd"       — confirmed via IR press release
  • status="approx"    — best-guess from prior-year reporting week +52w pattern;
                         must be re-verified ~2 weeks ahead per skill convention

Tickers absent from this list have no expected print inside the window
(e.g., AFRM Q4 FY26 is end of August, ADYEN is semi-annual, FIG is too new
to have established a Q2 pattern yet).
"""
from __future__ import annotations

# Schema: ticker, date (ISO), time (display), status, focal_quarter, time_tz, focus_notes
EARNINGS = [
    # ===== CONFIRMED (sourced from IR press releases / prior build) =====
    # NVDA/SNOW/MDB Q1 FY27 printed 5/20, 5/27, 5/28 (now past) — rolled forward to
    # approx Q2 dates (prior-year +52w). Re-verify against IR ~2 weeks ahead.
    {"ticker": "NVDA", "date": "2026-08-26", "time": "AMC (5:00pm ET)", "status": "approx", "focal_quarter": "Q2 FY27", "tz": "Eastern Standard Time",
     "focus": "Data Center revenue trajectory, Blackwell/Rubin ramp, AI demand color, China commentary, Q3 guide. (Q1 FY27 printed 5/20.)"},
    {"ticker": "SNOW", "date": "2026-08-26", "time": "AMC (5:00pm ET / 2:00pm PT)", "status": "approx", "focal_quarter": "Q2 FY27", "tz": "Eastern Standard Time",
     "focus": "Product revenue growth, RPO, Cortex / AI workload adoption, NRR. (Q1 FY27 printed 5/27 — beat; logged RIGHT in L/S ledger.)"},
    {"ticker": "MDB",  "date": "2026-09-02", "time": "AMC (5:00pm ET)", "status": "approx", "focal_quarter": "Q2 FY27", "tz": "Eastern Standard Time",
     "focus": "Atlas net adds, AI workload commentary, consumption trends, op-margin trajectory. (Q1 FY27 printed 5/28 — beat-and-raise; logged RIGHT in L/S ledger.)"},
    {"ticker": "GTLB", "date": "2026-09-03", "time": "AMC (4:30pm ET)", "status": "approx", "focal_quarter": "Q2 FY27", "tz": "Eastern Standard Time",
     "focus": "Fiscal Q2 ends Jul 31. Watch ARR growth, Duo AI uptake, FY27 guide raise follow-through. (Q1 FY27 printed 6/2 — beat, FY27 guide RAISED, slotted into model 6/3. Q2 date = prior-yr cadence Sep 3, 2025; verify via IR ~2 weeks ahead.)"},
    # ===== NEW 2026-05-29 (Sid watchlist additions) — all reported Apr-qtr on 5/27-5/28; next prints below =====
    {"ticker": "CRM",  "date": "2026-08-26", "time": "AMC (5:00pm ET)", "status": "approx", "focal_quarter": "Q2 FY27", "tz": "Eastern Standard Time",
     "focus": "Agentforce/Data Cloud ARR traction, cRPO growth, subscription rev by cloud, op-margin, FY27 guide. (Q1 FY27 printed 5/27.) Date is aggregator estimate; verify IR."},
    {"ticker": "OKTA", "date": "2026-09-02", "time": "AMC (5:00pm ET)", "status": "approx", "focal_quarter": "Q2 FY27", "tz": "Eastern Standard Time",
     "focus": "cRPO growth, new-vs-upsell mix, Identity Governance/Privileged Access traction, op-margin, FY27 guide. (Q1 FY27 printed 5/28.) Date is aggregator estimate; verify IR."},
    {"ticker": "BRZE", "date": "2026-09-04", "time": "AMC (4:30pm ET)", "status": "approx", "focal_quarter": "Q2 FY27", "tz": "Eastern Standard Time",
     "focus": "Net new ARR, DBNRR, large-customer adds, AI/Sage features, FCF margin. (Q1 FY27 printed 5/27.) Prior-yr Q2 = 9/4; verify."},
    {"ticker": "NTNX", "date": "2026-09-02", "time": "AMC (4:30pm ET)", "status": "approx", "focal_quarter": "Q4 FY26", "tz": "Eastern Standard Time",
     "focus": "ACV billings, ARR growth, net-new vs renewals, VMware-displacement tailwind, FCF, FY27 framing. (Q3 FY26 printed 5/27 — strong beat.) Date is aggregator estimate; verify IR."},
    {"ticker": "AMZN", "date": "2026-07-30", "time": "AMC (5:00pm ET)", "status": "confirmed", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Guide: $194-199B revenue, $20-24B OI, assumes Prime Day in Q2. Watch AWS growth, AI revenue commentary, retail margin, ads growth."},
    {"ticker": "TSM",  "date": "2026-07-16", "time": "2:00pm Taiwan (7am BST / 2am ET)", "status": "confirmed", "focal_quarter": "Q2 2026", "tz": "Taipei Standard Time",
     "focus": "Guide: $39.0-40.2B revenue (+32% Y/Y, +10% Q/Q at midpoint). Focus: AI/HPC mix, 3nm/2nm yield + capacity, Arizona ramp, FY26 capex update."},
    {"ticker": "GOOG", "date": "2026-07-23", "time": "AMC (5:00pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Thu cadence forecast. Search rev (AI cannibalization concern), YouTube growth, Google Cloud growth + margin, capex commentary, Gemini monetization."},

    # ===== APPROX — calendar Q2 prints (mid-Jul to mid-Aug) =====
    # Netflix consistently kicks off mega-cap season mid-July
    {"ticker": "NFLX", "date": "2026-07-16", "time": "AMC (4:00pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Subscriber adds (post-paid-sharing crackdown), ad-tier scaling, content slate (games, live), engagement metrics, FX-adjusted ARPU."},
    {"ticker": "MSFT", "date": "2026-07-29", "time": "AMC (5:30pm ET)", "status": "approx", "focal_quarter": "Q4 FY26", "tz": "Eastern Standard Time",
     "focus": "FY-Jun fiscal: Q4 FY26 = calendar Q2. Azure growth + Azure AI mix, Copilot monetization, capex, OpenAI commentary, FY27 framing."},
    {"ticker": "META", "date": "2026-07-29", "time": "AMC (5:00pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Ad revenue + impressions/price split, capex (AI infra), Reels engagement, WhatsApp/Threads monetization, Llama 4 commentary."},
    {"ticker": "SPOT", "date": "2026-07-28", "time": "BMO (8:00am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "MAUs, premium subs, ARPU, gross margin trajectory, ad-supported business, podcast strategy update."},
    {"ticker": "PYPL", "date": "2026-07-29", "time": "BMO (8:00am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "TPV growth, branded checkout share, Venmo monetization, take-rate, transaction margin dollars."},
    {"ticker": "NOW",  "date": "2026-07-22", "time": "AMC (5:00pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "cRPO growth, federal commentary, Now Assist AI uptake, large-deal commentary, FY26 guide refresh."},
    {"ticker": "DECK", "date": "2026-07-23", "time": "AMC (4:15pm ET)", "status": "approx", "focal_quarter": "Q1 FY27", "tz": "Eastern Standard Time",
     "focus": "FY-Mar fiscal: Q1 FY27 = calendar Q2. HOKA growth (key swing), UGG, international mix, FY27 guide refresh."},

    # Travel cluster
    {"ticker": "BKNG", "date": "2026-08-04", "time": "AMC (4:30pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Room nights, ADR, gross bookings, marketing leverage, US vs Europe split, AI / Connected Trip commentary."},
    {"ticker": "EXPE", "date": "2026-08-06", "time": "AMC (4:00pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Lodging room nights, B2B segment, Vrbo trajectory, marketing efficiency, FX-adjusted growth."},
    {"ticker": "ABNB", "date": "2026-08-05", "time": "AMC (4:30pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Nights & Experiences booked, ADR, GBV, free cash flow, regulatory commentary (NY/Barcelona etc.), Experiences relaunch."},
    {"ticker": "UBER", "date": "2026-08-05", "time": "BMO (7:00am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Mobility/Delivery gross bookings, take-rate, EBITDA margin, ad revenue, Waymo / AV commentary, capital return."},
    {"ticker": "LYFT", "date": "2026-08-06", "time": "AMC (4:05pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Active riders, rides growth, take-rate, EBITDA margin, ad business, FCF guidance."},

    # E-commerce / marketplaces
    {"ticker": "SHOP", "date": "2026-08-05", "time": "BMO (7:00am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "GMV growth, GMV mix (offline/cross-border), MRR, free cash flow margin, gross margin trajectory, AI Shopping commentary."},
    {"ticker": "ETSY", "date": "2026-07-29", "time": "BMO (7:00am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Active buyers, GMS Y/Y, take-rate, marketing spend, marketplace consolidations (Reverb / Depop) commentary."},
    {"ticker": "EBAY", "date": "2026-07-29", "time": "AMC (4:15pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "GMV ex-FX, advertising revenue, buyer count, focus-categories growth, take-rate."},
    {"ticker": "W",    "date": "2026-08-03", "time": "BMO (8:00am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "US active customers, orders, AOV, gross margin, ad spend efficiency, profitability path, B2B + new categories."},
    {"ticker": "MELI", "date": "2026-08-04", "time": "AMC (5:00pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "GMV (FX-neutral), TPV, fintech monetization, credit book quality, BR/MX/AR mix, advertising growth."},
    {"ticker": "SE",   "date": "2026-08-11", "time": "BMO (7:30am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Shopee GMV, take-rate, contribution margin, Garena bookings, SeaMoney credit book, profitability trajectory."},
    {"ticker": "CART", "date": "2026-08-12", "time": "AMC (4:05pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "GTV growth, transaction revenue take-rate, advertising revenue, EBITDA margin, Connected Stores commentary."},
    {"ticker": "PINS", "date": "2026-08-05", "time": "AMC (4:30pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "MAUs (US vs ROW), ARPU, ad pricing, lower-funnel monetization, Performance+ ramp, Amazon partnership."},
    {"ticker": "GDDY", "date": "2026-08-05", "time": "AMC (4:05pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Bookings, customer count, ARPU, Aero AI bookings, FCF margin."},
    {"ticker": "WIX",  "date": "2026-08-05", "time": "BMO (7:30am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Bookings, Studio (partners) revenue, AI features uptake, FCF margin, share-repurchase cadence."},

    # Semis
    {"ticker": "AMD",  "date": "2026-08-04", "time": "AMC (5:00pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "DC GPU revenue (MI3xx), server CPU share gains, client trajectory, gaming/embedded weakness, FY26 capex framing."},
    {"ticker": "ARM",  "date": "2026-07-29", "time": "AMC (5:00pm ET)", "status": "approx", "focal_quarter": "Q1 FY27", "tz": "Eastern Standard Time",
     "focus": "FY-Mar fiscal. Royalty rev (v9 mix), license rev cadence, AI-server CPU traction, Compute Subsystems (CSS) progress."},

    # Ads / data
    {"ticker": "TTD",  "date": "2026-08-05", "time": "AMC (4:15pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Revenue growth, CTV mix, Kokai adoption, take-rate disclosures, FCF margin."},
    {"ticker": "DV",   "date": "2026-08-05", "time": "AMC (4:30pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Activation revenue, Social/CTV revenue, measurement vol, customer concentration, AI/Scibids leverage."},

    # SaaS Q2 (calendar-fiscal)
    {"ticker": "HUBS", "date": "2026-08-05", "time": "AMC (4:30pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Customer net adds, ARPC trajectory (downsell concerns), AI Hubs / Breeze uptake, op margin."},
    {"ticker": "MNDY", "date": "2026-08-10", "time": "BMO (8:00am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "NDR, enterprise (>$50K) account adds, AI Service product traction, FCF margin."},
    {"ticker": "TEAM", "date": "2026-07-31", "time": "AMC (5:00pm ET)", "status": "approx", "focal_quarter": "Q4 FY26", "tz": "Eastern Standard Time",
     "focus": "FY-Jun fiscal. Cloud revenue growth, Data Center → Cloud migration progress, paid-seat trends, FY27 framing."},
    {"ticker": "NET",  "date": "2026-07-30", "time": "AMC (5:00pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Large-customer adds (>$100K, >$500K, >$1M), pool-of-funds commentary, AI Workers / inference revenue, op margin."},
    # ASAN Q1 FY27 already PRINTED 2026-05-28 (rev $205.1M +9.5% Y/Y, beat; StackAI acq). Rolled to Q2.
    {"ticker": "ASAN", "date": "2026-09-02", "time": "AMC (4:30pm ET)", "status": "approx", "focal_quarter": "Q2 FY27", "tz": "Eastern Standard Time",
     "focus": "FY-Jan. >$100K customer adds, NRR, AI Studio / StackAI monetization, op-margin. (Q1 FY27 printed 5/28.) Prior-yr Q2 ~Sep 3; verify IR."},
    {"ticker": "FROG", "date": "2026-08-05", "time": "AMC (4:30pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Cloud revenue growth, ML/AI artifacts traction, large-customer adds, FCF margin."},
    {"ticker": "FRSH", "date": "2026-08-05", "time": "AMC (4:30pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "EX/CX product mix, AI Copilots adoption, net new ARR, op margin."},
    {"ticker": "GTM",  "date": "2026-08-05", "time": "AMC (4:30pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "GTM Studio adoption, downgrade trends, NRR stabilization, ARR by cohort."},
    {"ticker": "FIG",  "date": "2026-08-11", "time": "AMC (4:30pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Newer name post-IPO; first / second full Q reports. Watch ARR growth, enterprise mix, AI-feature contribution."},
    {"ticker": "INTU", "date": "2026-08-20", "time": "AMC (4:00pm ET)", "status": "approx", "focal_quarter": "Q4 FY26", "tz": "Eastern Standard Time",
     "focus": "FY-Jul fiscal. Consumer Group (TurboTax) results from completed season, Credit Karma trajectory, FY27 framing, AI agents commentary."},

    # Consumer brands / apparel
    {"ticker": "NKE",  "date": "2026-06-25", "time": "AMC (4:15pm ET)", "status": "approx", "focal_quarter": "Q4 FY26", "tz": "Eastern Standard Time",
     "focus": "FY-May fiscal. NA wholesale, Greater China growth, gross margin recovery, FY27 framing under new CEO, DTC / Nike Direct."},
    {"ticker": "ONON", "date": "2026-08-11", "time": "BMO (8:00am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "DTC growth, channel mix, GM expansion, APAC scale, FY26 guide refresh."},
    {"ticker": "AS",   "date": "2026-08-11", "time": "BMO (7:00am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Arc'teryx growth, Salomon footwear momentum, Greater China, GM."},
    {"ticker": "COLM", "date": "2026-07-30", "time": "AMC (4:00pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "US wholesale order book, DTC growth, fall/holiday positioning, GM."},
    {"ticker": "WWW",  "date": "2026-08-12", "time": "BMO (7:00am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Merrell + Saucony momentum, US wholesale, GM trajectory, FY26 guide."},
    {"ticker": "VFC",  "date": "2026-07-30", "time": "BMO (7:00am ET)", "status": "approx", "focal_quarter": "Q1 FY27", "tz": "Eastern Standard Time",
     "focus": "FY-Mar fiscal. Vans turnaround, North Face wholesale, Reinvent program savings, net debt path."},
    {"ticker": "KTB",  "date": "2026-07-30", "time": "BMO (7:00am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Wrangler US, Lee international, GM trajectory, FY26 guide."},
    {"ticker": "IPAR", "date": "2026-08-06", "time": "BMO (8:30am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Brand portfolio growth (Coach, Lacoste, etc.), US prestige fragrance mix, FY26 guide."},

    # Auto retail
    {"ticker": "CVNA", "date": "2026-08-05", "time": "AMC (4:30pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Retail units sold Y/Y, GPU (gross profit per unit), EBITDA margin, debt commentary, ADESA integration progress."},
    {"ticker": "KMX",  "date": "2026-06-17", "time": "BMO (call 8:00am ET)", "status": "confirmed", "focal_quarter": "Q1 FY27", "tz": "Eastern Standard Time",
     "focus": "FY-Feb fiscal. Used unit comp, GPU, CAF income, market share data, omni mix. (Confirmed via CarMax PR: Q1 ended May 31 results BMO Jun 17, call 8am ET.)"},

    # Restaurants / fintech consumer
    {"ticker": "WEN",  "date": "2026-08-06", "time": "BMO (7:00am ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Global SSS, US traffic, breakfast daypart, value menu performance, unit growth."},
    {"ticker": "TOST", "date": "2026-08-04", "time": "AMC (4:00pm ET)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "Eastern Standard Time",
     "focus": "Locations net adds, ARR per location, take-rate, EBITDA margin, enterprise/international rollout."},
    {"ticker": "KLAR", "date": "2026-08-20", "time": "BMO (Stockholm)", "status": "approx", "focal_quarter": "Q2 2026", "tz": "GMT Standard Time",
     "focus": "Newly-public name (Sep 2025 IPO). GMV growth, take-rate, credit losses, AI agent monetization."},
    {"ticker": "ADYEN", "date": "2026-08-13", "time": "BMO (Amsterdam)", "status": "approx", "focal_quarter": "H1 2026", "tz": "GMT Standard Time",
     "focus": "Reports semi-annually. Processed volume, EBITDA margin, take-rate, unified-commerce mix, US/APAC growth."},
]


def in_window(ev: dict, window_start: str, window_end: str) -> bool:
    return window_start <= ev["date"] <= window_end
