"""Generate BIRK Deep Dive Report from synthesized research (no VA, public sources only).

DEPRECATED (2026-06-02): ticker-hardcoded generator (BIRK research inlined) — a
feedback_generic_sector_agnostic_design anti-pattern. Use the generic CLI instead:
    python generate_deepdive.py <TICKER>
which loads Finance/<TICKER>/Research/*_research_data.json. To fully migrate BIRK, dump the
RESEARCH dict below to Finance/BIRK/Research/<date>_research_data.json, then use the generic CLI.
Do NOT create new generate_<ticker>_deepdive.py wrappers.
"""
from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deep_dive.generator import generate_deep_dive
from deep_dive.stock_reaction import build_stock_reaction


RESEARCH = {
    'header': {
        'ticker': 'BIRK',
        'company_name': 'Birkenstock Holding plc',
        'date': '2026-05-16',
        'long_short': 'Long',
        'share_price': '$31.19',
        'market_cap': '$5.8B',
        'ev': '$7.0B (incl ~€1.15B net debt)',
        'framework': 'Compounder (brand-driven mid-teens revenue CAGR)',
        'sector_geo': 'Consumer brand / Premium footwear / Global',
        'idea_source': 'IPO Oct 2023 (L Catterton-backed); post-LBO public debut',
        'next_earnings': 'Q3 FY26 mid-Aug 2026 (TBC)',
    },
    'products': [
        {'name': 'Classic open-toe sandals (cork-footbed heritage)',
         'description': 'The brand-defining category: Arizona (two-strap), Boston (clog), Madrid (single-strap), Gizeh (thong), Mayari, Florida. Cork-latex footbed (BIRK\'s proprietary innovation since 1774) molds to wearer\'s foot. ASP €70-€150 wholesale; €100-€200 DTC. Materials: oiled nubuck, suede, EVA (lighter weight), Birko-Flor (synthetic). Estimated 60% of revenue. Manufactured 95%+ in Germany (Sankt Katharinen, Bernau, Görlitz facilities + new Pasewalk + Wittichenau).'},
        {'name': 'Closed-toe shoes (FASTEST growing — 30%+ YoY)',
         'description': 'Boston Suede (clog), Stalon (closed-toe sandal hybrid), Bend (sneaker), Lugano, Tokio. Mgmt called out "highest closed-toe penetration and ASP in APAC" at Q2-26 — Asia is the lead region for this category. Closed-toe transforms BIRK from a seasonal sandal house into year-round footwear; ASP €130-€220 (premium vs. open-toe). Boston Suede the breakout hero SKU since FY23. Estimated 30-35% of revenue (up from 20% in FY22).'},
        {'name': 'Professional / orthopedic',
         'description': 'Original B2B line for healthcare, hospitality, food service (chefs, dentists, nurses). Backed by orthopedic certifications. Lower ASP (€60-€100) but stable institutional channel. Sold via specialized distributors. Estimated 5-7% of revenue.'},
        {'name': 'Limited editions / brand collabs',
         'description': 'Manolo Blahnik (high-fashion sandal at €600-1200), Stüssy, Dior (sold-out drops), Tekla, Beams Japan. Drives social/PR halo; not a major rev contributor but key to brand premiumization narrative.'},
        {'name': 'Apparel + accessories (growth runway)',
         'description': 'Foot care (cork conditioner, insoles), socks, bags, sleep wear. Sub-€100M today (~3-4% of revenue). Mgmt sees brand extension runway via "lifestyle category expansion." Higher margin than footwear.'},
    ],
    'business_model': {
        'overview': (
            "Birkenstock is a 250-year-old German footwear brand founded 1774 in Bavaria, premium-priced (€70-€220 ASP) "
            "in cork-footbed sandals and closed-toe shoes. The company\'s structural moat is VERTICAL INTEGRATION: ~95% "
            "of production is in-house across 5 wholly-owned German facilities (Bernau, Görlitz, Pasewalk, Wittichenau, "
            "Sankt Katharinen) plus capacity expansion in Aruka, Portugal. Cork harvested from Portuguese cork oak "
            "(Quercus suber) under multi-decade procurement contracts. \n\n"
            "Ownership history: privately held by the Birkenstock family for 6 generations. In 2021, L Catterton "
            "(LVMH-affiliated PE firm) acquired BIRK in a €4B LBO. IPO completed October 2023 on NYSE at $46/share "
            "(below indicative range). L Catterton still owns ~73% of shares; remaining float ~27%. One secondary "
            "executed in FY25 (€176M net share issuance offset)."
        ),
        'revenue_composition': (
            "BY GEOGRAPHY (FY25): Americas €1,086M (52%) / EMEA €785M (37%) / APAC €222M (11%) / Corp €5M (0%). "
            "Q1 FY26 mix shifting toward APAC (15% vs 11% prior year).\n"
            "BY CHANNEL (FY25): B2B (Wholesale) €1,298M (62%) / DTC €795M (38%) / Corp/Other €5M. "
            "DTC includes birkenstock.com (e-commerce) + 111 owned retail doors (+60% cc growth Q2-26).\n"
            "BY CATEGORY (estimated): Open-toe sandals ~60% / Closed-toe ~33% / Apparel/accessories ~3% / Professional ~4%. "
            "Closed-toe up from 20% in FY22 — the structural category shift."
        ),
        'unit_economics': (
            "MARGINS: Adj GM 57-59% (vs DECK 56%, NKE 44%, ONON 64% — premium-priced premium-margin). "
            "Adj EBITDA margin 30-33% (industry-leading: DECK 22-24%, ONON 18-20%, NKE 11-12%, CROX 25-27%). "
            "Adj op income margin 26-28%.\n"
            "WORKING CAPITAL: Heavy inventory (300+ DSO in inv days) due to cork-cure aging requirement + capacity build. "
            "Light AR (28-30 days, mix of DTC + B2B). Moderate AP (55-60 days).\n"
            "RETAIL UNIT ECONOMICS: €400K-€800K capex per door, 12-18 month payback per mgmt. Q1 FY26: 9 new doors "
            "(106 total → 111 EoQ2). FY26 target: 40 new doors (+36%). Door productivity (sales per door per year) "
            "improving year over year per Q2 commentary. Owned retail Q2-26 grew +60% cc (peak retail growth).\n"
            "CAPITAL STRUCTURE: Post-LBO leverage 1.7x net debt/EBITDA at Q1 (€1.15B net debt). Target 1.3-1.4x EoFY26. "
            "$200M buyback authorized (unused at Q2-26)."
        ),
    },
    'industry': {
        'overview': 'Premium / luxury casual footwear. Birkenstock occupies a unique heritage-craft niche (250-year history) crossing into lifestyle wear via post-pandemic comfort tailwind. Key category trends: athleisure→comfort, closed-toe expansion (sandals→year-round wear), retail-store-led DTC growth, US tariff overhang on EU imports.',
        'market_size': 'Global luxury footwear ~$60B in 2026, growing 5-7% CAGR. Premium casual subset (BIRK\'s direct sandbox) ~$15-20B at 6-8% growth. BIRK 2.3B / 15-20B = 12-15% share of premium casual.',
        'competition': [
            {'category': 'Premium casual sandals',
             'analysis': 'BIRK vs Teva (smaller, outdoor positioning), Naot, Vionic. BIRK has structural lead via 250-yr heritage + vertical mfg.'},
            {'category': 'Athleisure crossover',
             'analysis': 'BIRK vs On Running (ONON), Hoka (DECK), Crocs (CROX), Nike (NKE). BIRK\'s heritage moat is defensible but APAC closed-toe push directly competes here.'},
            {'category': 'Luxury / aspirational',
             'analysis': 'BIRK vs LVMH (Berluti), Kering (Gucci), Prada\'s sandal lines. BIRK\'s €70-€150 ASP undercuts true luxury but premium vs mass-market.'},
        ],
        'swot': {
            'strengths': [
                '250-year brand heritage — narrative moat vs. modern competitors',
                'Vertical integration (~95% in-house mfg) — supply chain control',
                'Industry-leading 30-33% Adj EBITDA margins (vs DECK 22%, ONON 19%)',
                'Diversified channels: B2B + DTC + owned retail (111 stores → target 200+)',
                'L Catterton stewardship → disciplined capital allocation, $200M buyback authorized',
            ],
            'weaknesses': [
                'Heavy reliance on USD (Americas 52%) — FX exposure (350bps headwind FY26)',
                'L Catterton overhang (~73% holder; secondary risk)',
                'Heavy leverage post-LBO (€1.15B net debt; 1.7x net leverage)',
                'Closed-toe is newer category — execution risk in shifting brand perception',
                'Capacity constrained (Pasewalk facility ramping FY26-Q3)',
            ],
            'opportunities': [
                'APAC scaling — target to double APAC revenue by FY28 (currently +30% cc)',
                'Retail door expansion — 111 → 200+ doors by FY28; +60% retail growth Q2-26',
                'Closed-toe penetration in APAC at category peak',
                'Apparel + accessories extension — sub-€100M today, brand stretch runway',
                'Tariff dispute resolution — currently 20% post-Supreme Court ruling',
            ],
            'threats': [
                'US tariff escalation (10%→20% post-Supreme Court FY26)',
                'EUR strengthening vs USD (mid-2026 cycle reversal)',
                'EMEA geopolitical (Russia/Ukraine €10-12M FY26 revenue at risk)',
                'Fashion cycle risk — sandal category could cool if athleisure rebounds hard',
                'Hoka/On gaining premium casual share (DECK guiding mid-teens, ONON beat-raising)',
            ],
        },
    },
    'growth_strategy': {
        'overview': (
            "Five-pillar growth playbook articulated across the Q1-26 and Q2-26 calls: (1) APAC scaling — double "
            "regional revenue by FY28; (2) DTC channel mix shift via owned retail door expansion 111 → 200+ by FY28; "
            "(3) Category extension into closed-toe (already 30%+ growth) and apparel; (4) Capacity build via 5 "
            "facility investments to unlock supply; (5) Capital return via $200M buyback authorized."
        ),
        'pillars': [
            {'name': '1. APAC scaling (highest-priority pillar)',
             'description': (
                 "3-year target: 2x APAC revenue from €222M FY25 to ~€440M FY28 (implied ~26% CAGR). Q1 FY26 +37% cc, "
                 "Q2 FY26 +30% cc — already running above pace. Country-level breakdown (inferred from commentary): "
                 "Japan ~40-45% of APAC (longest-tenured market, mature retail), South Korea ~25-30% (highest growth "
                 "trajectory; closed-toe peak market), China ~15-20% (Tier 1 store rollout), SE Asia/Australia "
                 "remainder. APAC closed-toe penetration and ASP both PEAK vs. other regions per Q2 call. APAC "
                 "segment Adj EBITDA margin 32.6% Q1-26 — accretive to total."
             )},
            {'name': '2. DTC + owned retail door expansion',
             'description': (
                 "Door count trajectory: 91 EoFY24 → 102 EoFY25 → 106 Q1-26 → 111 Q2-26 → 140 target EoFY26 → 200+ "
                 "by FY28 (mgmt). FY26 net adds: 29 doors (+26% door growth). Door capex €400-800K (varies by city/format). "
                 "Payback 12-18 months. Q2 retail growth +60% cc (peak retail growth) signals door productivity scaling. "
                 "DTC channel grows +12-14% cc steady (Q1 +12%, Q2 +12%). Owned retail is the GM-accretive vector — "
                 "captures full retail margin vs. wholesale 50/50 split. Drives brand control + customer data + premium "
                 "experience curation. Top-priority capital allocation per mgmt."
             )},
            {'name': '3. Closed-toe + apparel category extension',
             'description': (
                 "Closed-toe (Boston suede, Stalon, Bend, Tokio) growing 30%+ YoY. Penetration estimated 20% FY22 → 33% "
                 "FY25 → 38%+ FY26. ASP €130-€220 (premium to open-toe €70-€150). Transforms BIRK from seasonal sandal "
                 "house to year-round footwear brand — eliminates seasonality drag. Apparel/accessories sub-€100M today "
                 "(~3-4% of rev) but brand extension runway: foot care, socks, bags, sleep. Higher margin than footwear "
                 "(no cork sourcing cost). Manolo Blahnik collab (€600-1200) anchors brand premium positioning."
             )},
            {'name': '4. Capacity expansion (5 facility investments)',
             'description': (
                 "FY26 capex €110-130M (vs €77M FY25; +50%). Key investments: PASEWALK (large facility absorption "
                 "completing FY26-Q3); WITTICHENAU (€18M acquisition closed Q1-26 — new mfg site); ARUKA, PORTUGAL "
                 "(EVA expansion + cork sourcing proximity); GÖRLITZ (existing facility expansion); SANKT KATHARINEN "
                 "(historical HQ, ongoing). Multi-year build supporting double-digit revenue growth without supply "
                 "constraints. FY27-28 capex normalizes back to 4-5% of sales as build completes."
             )},
            {'name': '5. Capital return (buyback + deleveraging)',
             'description': (
                 "$200M (≈€185M) buyback authorized at FY25 print; UNUSED as of Q2-26 end. Mgmt commentary: \"stock is "
                 "too cheap, does not reflect fundamental value.\" Structure options: open market OR structured "
                 "repurchase (similar to FY25 secondary structure). Net leverage 1.7x Q2 → target 1.3-1.4x EoFY26 "
                 "(excluding buyback execution impact). No dividend (capital prioritized to buyback + growth investments)."
             )},
        ],
    },
    'long_term_targets': {
        'overview': (
            "Mgmt has not held a formal Investor Day post-IPO (none scheduled at time of writing). LT targets are "
            "extracted from FY25 print commentary + Q1/Q2 FY26 earnings call statements. These are MANAGEMENT-STATED "
            "targets, not modeled outputs — they bound the Base case scenario."
        ),
        'source_note': 'Sources: BIRK Q1 FY26 call (2026-02-12), Q2 FY26 call (2026-05-13), FY25 print (2025-12-18).',
        'targets': [
            {'metric': 'Revenue (FY28E)', 'target': '€2.7-2.9B (low-double-digit CAGR from €2.10B FY25)',
             'timeframe': 'FY28', 'source': 'Implied from 3-yr APAC 2x target + global growth commentary'},
            {'metric': 'APAC revenue', 'target': '2x FY25 level → ~€440M', 'timeframe': 'FY28',
             'source': 'Q1 FY26 call explicit'},
            {'metric': 'Owned retail door count', 'target': '200+ doors', 'timeframe': 'FY28',
             'source': 'Q1/Q2 FY26 call'},
            {'metric': 'Adj GM (LT recovery)', 'target': '59-60%', 'timeframe': 'FY28-FY29 (post tariff/FX normalization)',
             'source': 'Q1 FY26 call ("32-32.5% margin ex external pressures")'},
            {'metric': 'Adj EBITDA margin (LT recovery)', 'target': '32-33%', 'timeframe': 'FY28-FY29',
             'source': 'Q1 FY26 call ("ex tariff and FX, margin would be 32-32.5%")'},
            {'metric': 'Closed-toe revenue mix', 'target': '40%+ (from ~33% FY25)', 'timeframe': 'FY27-FY28',
             'source': 'Inferred from 30%+ category growth commentary'},
            {'metric': 'Net leverage', 'target': '1.3-1.4x (from 1.7x Q2-26)', 'timeframe': 'EoFY26',
             'source': 'Q2 FY26 call explicit'},
            {'metric': 'Capex % of sales', 'target': '4% (from 5.2% FY26 guide)', 'timeframe': 'FY28+',
             'source': 'Implied as capacity build completes (Pasewalk EoFY26, Wittichenau FY27)'},
            {'metric': 'Buyback execution', 'target': '$200M auth (≈€185M)', 'timeframe': 'FY26 (subject to market)',
             'source': 'Q2 FY26 call ("unused as of quarter end, will execute opportunistically")'},
        ],
    },
    'operating_drivers': {
        'revenue_formula': 'Revenue = (B2B units × B2B ASP) + (DTC units × DTC ASP), where DTC = .com + 111 owned stores × store productivity. Cross-check via geo: Americas + EMEA + APAC + Corp. FX cross-cuts (350bps headwind FY26).',
        'revenue_drivers': [
            'B2B same-store growth + new door wins (B2B +24% cc Q1; +15% cc Q2)',
            'DTC same-site growth + new owned retail doors (target +40/yr)',
            'APAC geographic expansion (+30-37% cc near-term)',
            'Closed-toe category mix (highest growth product, 30%+ YoY)',
            'ASP uplift via price/mix (premiumization)',
        ],
        'margin_drivers': [
            'Vertical integration / capacity utilization (Pasewalk ramping)',
            'DTC mix shift (DTC margin ~+10pts vs B2B)',
            'APAC scale (segment EBITDA 32% Q1 vs Americas 30%)',
            'Tariff drag normalization (currently 100-150bps; resolution = upside)',
            'FX normalization (350bps drag FY26; recovery FY27)',
        ],
    },
    'historical_financials': {
        'commentary': 'BIRK has compounded revenue at ~17% CAGR since the 2021 L Catterton acquisition. FY23 →FY25 revenue grew from €1,492M to €2,097M (+40% cumulative). Adj EBITDA margin held 31-33% range despite tariff and FX headwinds. Q1 FY26 revenue €402M (+11% reported, +18% cc) and Q2 FY26 €618M (+8% reported, +14% cc) reaffirmed FY26 guidance range despite tariff Supreme Court ruling expanding US tariff from 10% to 20%.',
        'table': [
            {'Year': 'FY23', 'Revenue': '€1,492M', 'GM%': '57.8%', 'EBITDA%': '31.4%', 'FCF': '€220M'},
            {'Year': 'FY24', 'Revenue': '€1,805M (+21%)', 'GM%': '58.4%', 'EBITDA%': '30.8%', 'FCF': '€235M'},
            {'Year': 'FY25', 'Revenue': '€2,097M (+16%)', 'GM%': '59.1%', 'EBITDA%': '31.8%', 'FCF': '€305M'},
            {'Year': 'Q1 FY26', 'Revenue': '€402M (+11% rep)', 'GM%': '55.7%', 'EBITDA%': '26.5% (seas)', 'FCF': 'neg seas'},
            {'Year': 'Q2 FY26', 'Revenue': '€618M (+8% rep)', 'GM%': '53.7%', 'EBITDA%': '32.1%', 'FCF': '~€60M'},
        ],
    },
    'stock_reaction': build_stock_reaction('BIRK',
        ['2026-05-13', '2026-02-12', '2025-12-18', '2025-08-14'],
        consensus_diff={
            '2026-05-13': 'Rev €618M slight beat (vs €615M cons); EBITDA in-line; FY26 guide reiterated',
            '2026-02-12': 'Rev €402M (+11% rep, +18% cc) — beat cc consensus by ~300bps',
            '2025-12-18': 'FY25 results in-line; FY26 initial guide CAUTIOUS (13-15% cc vs hopes for 15%+)',
            '2025-08-14': 'Q3 FY25 results in-line; FY25 guide reiterated',
        },
        guidance_diff={
            '2026-05-13': 'FY26 guide REITERATED (13-15% cc, ≥€700M EBITDA, 30-30.5% margin)',
            '2026-02-12': 'FY26 guide REITERATED at Q1',
            '2025-12-18': 'FY26 INITIAL guide given (cautious)',
            '2025-08-14': 'FY25 guide held',
        },
        call_focus={
            '2026-05-13': 'Tariff Supreme Court ruling impact (10%→20%), EMEA war drag, retail door productivity, buyback timing ($200M unused)',
            '2026-02-12': 'FY26 guide vs initial cautious tone, APAC closed-toe momentum, tariff hedging',
            '2025-12-18': 'FY26 initial guide explanation (FX headwind quantification), L Catterton secondary timing',
            '2025-08-14': 'Q3 FY25 demand strength, APAC ramp, closed-toe penetration',
        }),
    'guidance_track_record': {
        'commentary': 'BIRK has been a serial REITERATER rather than beat-raiser at the FY level — though Q-level cc growth has consistently beat initial expectations. FY25 played out: initial ~13% cc → 14% (Q2 raise) → 15% (Q3 raise) → 18% actual. FY26 to date: 13-15% cc reiterated at Q1 and Q2 (tariff/FX caution).',
        'table': [
            {'Print': 'FY25 Q1 (Feb 25)', 'Initial guide': 'Rev cc +13%', 'Final actual': 'Rev cc +18%', 'Beat (bps)': '+500bps'},
            {'Print': 'FY25 Q2 (May 25)', 'Initial guide': 'Rev cc +14% (raised)', 'Final actual': '+18%', 'Beat (bps)': '+400bps'},
            {'Print': 'FY25 Q3 (Aug 25)', 'Initial guide': 'Rev cc +15% (raised)', 'Final actual': '+18%', 'Beat (bps)': '+300bps'},
            {'Print': 'FY26 Q1 (Feb 26)', 'Initial guide': 'Rev cc +13-15% (Q4 25 print)', 'Final actual': 'Q1 +18% / Q2 +14%', 'Beat (bps)': 'TBD — REITERATED (no raise yet)'},
            {'Print': 'FY26 Q2 (May 26)', 'Initial guide': 'Rev cc +13-15% (REITERATED)', 'Final actual': 'YTD +16%', 'Beat (bps)': 'TBD'},
        ],
        'archetype': 'Conservative reiterater with consistent quarterly beats. Tariff + FX overhang is keeping mgmt cautious at the FY level despite strong Q-results. Suggests Base case = guide reiteration, Bull case = inflection on tariff resolution.',
    },
    'scenarios': {
        'bull': {
            'thesis': 'Tariff dispute resolves + APAC scale + DTC retail leverage = FY30 EBITDA 34%, rev growth +13% LT.',
            'drivers': [
                'Tariff normalization (100-150bps margin recovery)',
                'APAC sustained +25% cc growth through FY30',
                'Retail door productivity beats plan (€800K capex → 10-month payback)',
                'EUR/USD reversal back to 1.15 (eliminates 350bps FY26 FX drag)',
            ],
            'numbers': {
                'FY+1 revenue growth': '+12% reported (+15% cc)',
                'FY+3 GM%': '59-60%',
                'FY+5 EBITDA margin': '33-34%',
                'Terminal multiple': '20x EV/EBITDA (mature premium consumer)',
            },
            'target_price': '$42-45 (35-45% upside)',
        },
        'base': {
            'thesis': 'Mgmt FY26 reiterated guide. Mid-recovery FY27-FY31 as tariff/FX normalize.',
            'drivers': [
                'FY26 guide hit at midpoint: €2.32B rev, €702M EBITDA (30.25%)',
                'APAC continues +25-30% but decelerates from peak',
                'Retail door target met (140 EoFY26, 200+ EoFY28)',
                'Tariff stays at 20% through FY26-27, normalizes FY28',
            ],
            'numbers': {
                'FY+1 revenue growth': '+11% reported (+14% cc)',
                'FY+3 GM%': '58-58.5%',
                'FY+5 EBITDA margin': '31-32%',
                'Terminal multiple': '15-17x EV/EBITDA',
            },
            'target_price': '$33-36 (5-15% upside)',
        },
        'bear': {
            'thesis': 'Tariff escalates further + EMEA war drag + retail expansion misses + L Catterton secondary overhang.',
            'drivers': [
                'US tariff escalates 20%→30% (or remains durable at 20% through FY28)',
                'EMEA war drag intensifies (€20M+ revenue impact)',
                'Retail door productivity disappoints — capex stranded',
                'L Catterton sells secondary (~73% holder; supply overhang)',
            ],
            'numbers': {
                'FY+1 revenue growth': '+9% reported (low end of guide)',
                'FY+3 GM%': '56-57%',
                'FY+5 EBITDA margin': '28-29%',
                'Terminal multiple': '12-13x EV/EBITDA',
            },
            'target_price': '$20-23 (25-35% downside)',
        },
    },
    'risks': [
        {'category': 'Tariff (#1 stock-mover)', 'risk': 'US import tariff durability + further escalation',
         'description': (
             'Supreme Court ruling pushed US import tariff from 10% to 20% in Q2-26. Quantified margin drag: 90bps Q2, '
             '~100bps Q3, ~50bps Q4 = ~75bps FY26 annualized. Catalyst: SCOTUS appeal timeline (typically 6-12 months) '
             'and any retaliatory escalation. If tariff durable through FY28 OR escalates to 30%, BIRK Base case '
             'margin recovery delayed 1-2 years. €30M IEEPA refund claim outstanding (one-time upside if won). '
             'Stock impact: Q2-26 print -12.9% 1-day on the announcement = clearly the dominant overhang.'
         )},
        {'category': 'FX (#2 stock-mover)', 'risk': 'EUR strength vs USD persistence',
         'description': (
             '350bps revenue headwind FY26 from EUR/USD averaging 1.17 vs 1.05 PY. Q1-26 670bps reported drag, '
             'Q2-26 640bps. If EUR strengthens further toward 1.20 (ECB hold scenario + USD weakness), guide low end '
             'at risk. Each 100bps FX headwind = ~€18M EBITDA hit at 30% margin. Catalyst: ECB Sept 2026 meeting; '
             'US Fed cut path. Stock impact: directly compounds with tariff for double-headwind quarters.'
         )},
        {'category': 'Capital structure (#3 stock-mover)', 'risk': 'L Catterton secondary overhang',
         'description': (
             'L Catterton owns ~73% post-IPO (~135M of 184M shares outstanding). Did one secondary FY25 (€176M net '
             'share issuance offset for buyback). Continued secondary = supply overhang. Estimated 10-15M share '
             'tranche worth ~$300-450M (5-7% of float). Catalyst timing: typically post-Q3 print (Aug window) per '
             'BIRK prior pattern. Stock impact: pre-print rallies (>+10%) historically faded when secondary rumor '
             'leaked. Negotiated with mgmt and timed for buyback offset capacity (FY25 precedent).'
         )},
        {'category': 'Competition', 'risk': 'ONON / Hoka encroachment in premium casual + closed-toe',
         'description': (
             "ONON beat-raising every print (FY26 guide 19.5-20% EBITDA); Hoka (DECK) guiding mid-teens; both have "
             "premium-casual product lines that compete directly with BIRK\'s closed-toe push (Boston Suede, Stalon). "
             "ONON\'s $30B mkt cap vs BIRK\'s $5.8B suggests market is awarding higher growth multiples to athleisure. "
             "Catalyst: ONON Apparel category launch ramp + Hoka non-running expansion. Stock impact: relative valuation "
             "compression if BIRK looks like a stagnant brand vs. growth peers."
         )},
        {'category': 'Capacity execution', 'risk': 'Pasewalk facility ramp + multi-site integration',
         'description': (
             'Pasewalk absorption completing FY26-Q3; Wittichenau (€18M acq, FY26-Q1 close) ramping; Aruka Portugal '
             'expansion ongoing. Concurrent multi-site execution risk: any single facility delay = supply '
             'constraint = revenue miss + margin disleverage. FY26 capex €110-130M (vs €77M FY25, +50% YoY) absorbs '
             'cash. Catalyst: Q3 FY26 print Pasewalk go-live commentary. Stock impact: capacity miss would unwind '
             'the "supply-constrained = pricing power" narrative.'
         )},
    ],
    'valuation': {
        'summary': 'BIRK trades at ~10x NTM EV/EBITDA (FY27E €805M EBITDA × 10 = €8B EV vs €7B current). Below 5-yr historical band of 13-16x. Discount reflects tariff + FX + L Catterton overhang. Peers DECK ~14x, ONON ~25x (growth), CROX ~7x (mature).',
        'current_multiples': {
            'EV/Sales (NTM)': '3.0x',
            'EV/EBITDA (NTM)': '10.0x',
            'P/E (NTM)': '16x',
            'FCF yield (NTM)': '6%',
        },
        'peer_comp_commentary': 'BIRK fair value range vs peer set: vs DECK (14x): premium for Hoka growth, BIRK closer to comparable. vs ONON (25x): growth premium not warranted, BIRK is more mature. vs CROX (7x): BIRK premium justified by margin and heritage. Fair multiple = 13-15x NTM EBITDA = $36-41/share.',
        'historical_band': 'Since IPO Oct 2023, BIRK has traded 10-16x NTM EBITDA. Currently at the low end of historical range despite reiterated guide.',
    },
    'future_work': [
        'Pull VA consensus broker panel for FY26-FY30 — currently using press release / mgmt commentary only',
        'Channel checks: B2B reseller restocking trends Q3 FY26 (Aug print)',
        'APAC region-level data (China vs Japan vs South Korea split) — currently aggregated',
        'L Catterton secondary timing assessment — typically post Q3 print (August window) per prior pattern',
        'Tariff resolution scenario sensitivity (Supreme Court appeal timeline)',
        'Wittichenau facility integration timeline + capex efficiency vs plan',
        'Closed-toe category sizing — currently inferred at ~35% of revenue; pin via category breakouts',
    ],
}


if __name__ == '__main__':
    out = generate_deep_dive('BIRK', research_data=RESEARCH)
    print(f"BIRK Deep Dive generated at: {out}")
    print(f"Open in Word: Start-Process -FilePath \"{out}\"")
