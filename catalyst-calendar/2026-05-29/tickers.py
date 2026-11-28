"""
Single source of truth for the watchlist tickers tracked by the catalyst
calendar pipeline. scan_cleveland.py and build_calendar.py both import from
here so adding a ticker only touches one file.

Coverage flags drive which alt-data rows / conference participation rows /
Cleveland CC projections get generated per ticker.
"""
from __future__ import annotations

# Each entry:
#   ticker:   canonical ticker symbol used in the workbook + emails
#   name:     full company name (for IR-page reference)
#   aliases:  regex-friendly alternative names that may appear in email
#             subjects/bodies (case-insensitive). Always includes company name.
#   fiscal:   "cy" (calendar-year fiscal) or "jan" (fiscal year ends January)
#             or "apr" (rare; e.g., FROG). Drives expected next-print quarter.
#   sector:   "tech-megacap" | "saas" | "semis" | "internet" |
#             "consumer-discretionary" | "consumer-staples" | "fintech" |
#             "travel" | "auto-retail" | "media" | "ads" — used for
#             conference roster + alt-data mapping.
#   ce_card:  bool — is the name covered by Consumer Edge / Earnest US card
#             panel (consumer-facing US capture)?
#   yipit_cloud: bool — is the name in the YipitData Cloud Research roster
#             (AMZN/MSFT/GOOG/ORCL)?
#   cleveland: bool — does Cleveland Research cover the name (large-cap heavy)?
#             Drives whether we project a CC cadence row.

TICKERS = [
    # ---- Megacap tech / internet ----
    {"ticker": "AMZN", "name": "Amazon",      "aliases": ["Amazon", "Amazon.com"], "fiscal": "cy", "sector": "tech-megacap", "ce_card": True,  "yipit_cloud": True,  "cleveland": True},
    {"ticker": "MSFT", "name": "Microsoft",   "aliases": ["Microsoft"], "fiscal": "jun", "sector": "tech-megacap", "ce_card": False, "yipit_cloud": True,  "cleveland": True},
    {"ticker": "GOOG", "name": "Alphabet",    "aliases": ["Alphabet", "Google", "GOOGL"], "fiscal": "cy", "sector": "tech-megacap", "ce_card": False, "yipit_cloud": True,  "cleveland": True},
    {"ticker": "META", "name": "Meta",        "aliases": ["Meta", "Meta Platforms", "Facebook"], "fiscal": "cy", "sector": "tech-megacap", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "NFLX", "name": "Netflix",     "aliases": ["Netflix"], "fiscal": "cy", "sector": "media", "ce_card": True,  "yipit_cloud": False, "cleveland": True},

    # ---- Semis / AI hardware ----
    {"ticker": "NVDA", "name": "NVIDIA",      "aliases": ["NVIDIA", "Nvidia"], "fiscal": "jan", "sector": "semis", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "AMD",  "name": "AMD",         "aliases": ["AMD", "Advanced Micro Devices"], "fiscal": "cy", "sector": "semis", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "TSM",  "name": "Taiwan Semiconductor", "aliases": ["TSMC", "Taiwan Semiconductor"], "fiscal": "cy", "sector": "semis", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "ARM",  "name": "Arm Holdings", "aliases": ["Arm Holdings", "ARM Holdings"], "fiscal": "mar", "sector": "semis", "ce_card": False, "yipit_cloud": False, "cleveland": False},

    # ---- Enterprise SaaS (FY ends Jan or April) ----
    {"ticker": "MDB",  "name": "MongoDB",     "aliases": ["MongoDB"], "fiscal": "jan", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "SNOW", "name": "Snowflake",   "aliases": ["Snowflake"], "fiscal": "jan", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "GTLB", "name": "GitLab",      "aliases": ["GitLab"], "fiscal": "jan", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": False},
    {"ticker": "TEAM", "name": "Atlassian",   "aliases": ["Atlassian"], "fiscal": "jun", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "NOW",  "name": "ServiceNow",  "aliases": ["ServiceNow"], "fiscal": "cy", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "HUBS", "name": "HubSpot",     "aliases": ["HubSpot", "Hubspot"], "fiscal": "cy", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "MNDY", "name": "monday.com",  "aliases": ["monday.com", "Monday.com"], "fiscal": "cy", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": False},
    {"ticker": "INTU", "name": "Intuit",      "aliases": ["Intuit"], "fiscal": "jul", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "ASAN", "name": "Asana",       "aliases": ["Asana"], "fiscal": "jan", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": False},
    {"ticker": "FROG", "name": "JFrog",       "aliases": ["JFrog", "Jfrog"], "fiscal": "cy", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": False},
    {"ticker": "FRSH", "name": "Freshworks",  "aliases": ["Freshworks"], "fiscal": "cy", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": False},
    {"ticker": "DV",   "name": "DoubleVerify", "aliases": ["DoubleVerify", "Doubleverify"], "fiscal": "cy", "sector": "ads", "ce_card": False, "yipit_cloud": False, "cleveland": False},
    {"ticker": "TTD",  "name": "The Trade Desk", "aliases": ["The Trade Desk", "Trade Desk"], "fiscal": "cy", "sector": "ads", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "FIG",  "name": "Figma",       "aliases": ["Figma"], "fiscal": "cy", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": False},
    {"ticker": "GTM",  "name": "ZoomInfo",    "aliases": ["ZoomInfo", "Zoominfo"], "fiscal": "cy", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": False},
    {"ticker": "NET",  "name": "Cloudflare",  "aliases": ["Cloudflare", "Cloudfare"], "fiscal": "cy", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    # Added 2026-05-29 (Sid watchlist extension). cleveland flags are best-estimates; scan_cleveland.py
    # empirically confirms cluster counts (0-cluster tickers get no CC projection row — graceful).
    {"ticker": "CRM",  "name": "Salesforce",  "aliases": ["Salesforce", "Salesforce.com"], "fiscal": "jan", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "OKTA", "name": "Okta",        "aliases": ["Okta"], "fiscal": "jan", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "BRZE", "name": "Braze",       "aliases": ["Braze"], "fiscal": "jan", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": False},
    {"ticker": "NTNX", "name": "Nutanix",     "aliases": ["Nutanix"], "fiscal": "jul", "sector": "saas", "ce_card": False, "yipit_cloud": False, "cleveland": True},

    # ---- Internet / marketplaces / online consumer ----
    {"ticker": "W",    "name": "Wayfair",     "aliases": ["Wayfair"], "fiscal": "cy", "sector": "internet", "ce_card": True,  "yipit_cloud": False, "cleveland": True},
    {"ticker": "ETSY", "name": "Etsy",        "aliases": ["Etsy"], "fiscal": "cy", "sector": "internet", "ce_card": True,  "yipit_cloud": False, "cleveland": True},
    {"ticker": "EBAY", "name": "eBay",        "aliases": ["eBay", "Ebay"], "fiscal": "cy", "sector": "internet", "ce_card": True,  "yipit_cloud": False, "cleveland": True},
    {"ticker": "SE",   "name": "Sea Limited", "aliases": ["Sea Limited", "Sea Ltd"], "fiscal": "cy", "sector": "internet", "ce_card": False, "yipit_cloud": False, "cleveland": False},
    {"ticker": "MELI", "name": "MercadoLibre", "aliases": ["MercadoLibre", "Mercadolibre", "Mercado Libre"], "fiscal": "cy", "sector": "internet", "ce_card": False, "yipit_cloud": False, "cleveland": False},
    {"ticker": "PINS", "name": "Pinterest",   "aliases": ["Pinterest"], "fiscal": "cy", "sector": "internet", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "SHOP", "name": "Shopify",     "aliases": ["Shopify"], "fiscal": "cy", "sector": "internet", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "CART", "name": "Instacart",   "aliases": ["Instacart", "Maplebear"], "fiscal": "cy", "sector": "internet", "ce_card": True,  "yipit_cloud": False, "cleveland": True},
    {"ticker": "GDDY", "name": "GoDaddy",     "aliases": ["GoDaddy", "Godaddy"], "fiscal": "cy", "sector": "internet", "ce_card": False, "yipit_cloud": False, "cleveland": False},
    {"ticker": "WIX",  "name": "Wix.com",     "aliases": ["Wix.com", "Wix"], "fiscal": "cy", "sector": "internet", "ce_card": False, "yipit_cloud": False, "cleveland": False},

    # ---- Travel + ride-hail ----
    {"ticker": "BKNG", "name": "Booking Holdings", "aliases": ["Booking Holdings", "Booking.com", "Booking"], "fiscal": "cy", "sector": "travel", "ce_card": True,  "yipit_cloud": False, "cleveland": True},
    {"ticker": "EXPE", "name": "Expedia",     "aliases": ["Expedia"], "fiscal": "cy", "sector": "travel", "ce_card": True,  "yipit_cloud": False, "cleveland": True},
    {"ticker": "ABNB", "name": "Airbnb",      "aliases": ["Airbnb"], "fiscal": "cy", "sector": "travel", "ce_card": True,  "yipit_cloud": False, "cleveland": True},
    {"ticker": "UBER", "name": "Uber",        "aliases": ["Uber"], "fiscal": "cy", "sector": "internet", "ce_card": True,  "yipit_cloud": False, "cleveland": True},
    {"ticker": "LYFT", "name": "Lyft",        "aliases": ["Lyft"], "fiscal": "cy", "sector": "internet", "ce_card": True,  "yipit_cloud": False, "cleveland": True},

    # ---- Auto retail ----
    {"ticker": "CVNA", "name": "Carvana",     "aliases": ["Carvana"], "fiscal": "cy", "sector": "auto-retail", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "KMX",  "name": "CarMax",      "aliases": ["CarMax", "Carmax"], "fiscal": "feb", "sector": "auto-retail", "ce_card": False, "yipit_cloud": False, "cleveland": True},

    # ---- Apparel / footwear / consumer brands ----
    {"ticker": "NKE",  "name": "Nike",        "aliases": ["Nike"], "fiscal": "may", "sector": "consumer-discretionary", "ce_card": True,  "yipit_cloud": False, "cleveland": True},
    {"ticker": "DECK", "name": "Deckers",     "aliases": ["Deckers"], "fiscal": "mar", "sector": "consumer-discretionary", "ce_card": True,  "yipit_cloud": False, "cleveland": True},
    {"ticker": "ONON", "name": "On Holding",  "aliases": ["On Holding", "On Running"], "fiscal": "cy", "sector": "consumer-discretionary", "ce_card": True,  "yipit_cloud": False, "cleveland": True},
    {"ticker": "AS",   "name": "Amer Sports", "aliases": ["Amer Sports"], "fiscal": "cy", "sector": "consumer-discretionary", "ce_card": True,  "yipit_cloud": False, "cleveland": True},
    {"ticker": "COLM", "name": "Columbia Sportswear", "aliases": ["Columbia Sportswear"], "fiscal": "cy", "sector": "consumer-discretionary", "ce_card": True,  "yipit_cloud": False, "cleveland": False},
    {"ticker": "WWW",  "name": "Wolverine World Wide", "aliases": ["Wolverine World Wide", "Wolverine Worldwide"], "fiscal": "cy", "sector": "consumer-discretionary", "ce_card": True,  "yipit_cloud": False, "cleveland": False},
    {"ticker": "VFC",  "name": "VF Corporation", "aliases": ["VF Corporation", "VF Corp", "V.F. Corporation"], "fiscal": "mar", "sector": "consumer-discretionary", "ce_card": True,  "yipit_cloud": False, "cleveland": True},
    {"ticker": "KTB",  "name": "Kontoor Brands", "aliases": ["Kontoor Brands"], "fiscal": "cy", "sector": "consumer-discretionary", "ce_card": True,  "yipit_cloud": False, "cleveland": False},
    {"ticker": "IPAR", "name": "Inter Parfums", "aliases": ["Inter Parfums", "Interparfums"], "fiscal": "cy", "sector": "consumer-discretionary", "ce_card": True,  "yipit_cloud": False, "cleveland": False},

    # ---- Streaming / audio ----
    {"ticker": "SPOT", "name": "Spotify",     "aliases": ["Spotify"], "fiscal": "cy", "sector": "media", "ce_card": True,  "yipit_cloud": False, "cleveland": True},

    # ---- Fintech / payments ----
    {"ticker": "TOST", "name": "Toast",       "aliases": ["Toast"], "fiscal": "cy", "sector": "fintech", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "AFRM", "name": "Affirm",      "aliases": ["Affirm"], "fiscal": "jun", "sector": "fintech", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "KLAR", "name": "Klarna",      "aliases": ["Klarna"], "fiscal": "cy", "sector": "fintech", "ce_card": False, "yipit_cloud": False, "cleveland": False},
    {"ticker": "PYPL", "name": "PayPal",      "aliases": ["PayPal", "Paypal"], "fiscal": "cy", "sector": "fintech", "ce_card": False, "yipit_cloud": False, "cleveland": True},
    {"ticker": "ADYEN", "name": "Adyen",      "aliases": ["Adyen"], "fiscal": "cy", "sector": "fintech", "ce_card": False, "yipit_cloud": False, "cleveland": False},

    # ---- Restaurants ----
    {"ticker": "WEN",  "name": "Wendy's",     "aliases": ["Wendy's", "Wendys"], "fiscal": "cy", "sector": "consumer-discretionary", "ce_card": True,  "yipit_cloud": False, "cleveland": True},
]


def all_tickers() -> list[str]:
    return [t["ticker"] for t in TICKERS]


def aliases_for_regex() -> list[str]:
    """Return a flat list of alias strings (plus tickers themselves) for use
    in re.compile. Sorted by length desc so longer matches win over short ones
    (e.g., 'Trade Desk' must match before 'TTD' substring within other words)."""
    seen: set[str] = set()
    out: list[str] = []
    for t in TICKERS:
        for s in [t["ticker"]] + list(t["aliases"]):
            if s and s not in seen:
                seen.add(s)
                out.append(s)
    out.sort(key=len, reverse=True)
    return out


def alias_to_ticker() -> dict[str, str]:
    """Map every alias (uppercased) back to its canonical ticker."""
    m: dict[str, str] = {}
    for t in TICKERS:
        for s in [t["ticker"]] + list(t["aliases"]):
            m[s.upper()] = t["ticker"]
    return m


def by_ticker() -> dict[str, dict]:
    return {t["ticker"]: t for t in TICKERS}
