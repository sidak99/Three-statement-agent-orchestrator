"""
Feed configuration for daily podcast scanner.

Tiers:
  always  — every new episode is auto-downloaded + transcribed
  ask     — episode is logged to brief; user runs greenlight_episode.py to process
"""

FEEDS = [
    # Tier 1 — always transcribe
    {
        "show": "BG2Pod",
        "label": "BG2 Pod (Gerstner + Gurley)",
        "feed_url": "https://anchor.fm/s/f06c2370/podcast/rss",
        "tier": "always",
        "expected_cadence_days": 7,
        "relevance_hint": "Late-stage tech / public-private crossover; AI capex / hyperscaler theses",
    },
    {
        "show": "Acquired",
        "label": "Acquired (Gilbert + Rosenthal)",
        "feed_url": "https://feeds.transistor.fm/acquired",
        "tier": "always",
        "expected_cadence_days": 14,
        "relevance_hint": "Company / sector deep dives, 3-4hr; foundational for archetype matching",
    },
    {
        "show": "DwarkeshPodcast",
        "label": "Dwarkesh Podcast",
        "feed_url": "https://apple.dwarkesh-podcast.workers.dev/feed.rss",
        "tier": "always",
        "expected_cadence_days": 10,
        "relevance_hint": "AI lab founders/researchers; primary source on bitter-lesson, continual learning",
    },
    {
        "show": "NoPriors",
        "label": "No Priors (Sarah Guo + Elad Gil)",
        "feed_url": "https://feeds.megaphone.fm/nopriors",
        "tier": "always",
        "expected_cadence_days": 7,
        "relevance_hint": "AI-native VC; one layer below mainstream tech press; chip/app-layer theses",
    },
    {
        "show": "InvestLikeTheBest",
        "label": "Invest Like the Best (O'Shaughnessy)",
        "feed_url": "https://feeds.megaphone.fm/CLS2859450455",
        "tier": "always",
        "expected_cadence_days": 7,
        "relevance_hint": "Highest-quality founder/operator/investor interviews",
    },

    # Tier 2 — ask (user greenlights what to transcribe)
    {
        "show": "Founders",
        "label": "Founders (David Senra)",
        "feed_url": "https://feeds.megaphone.fm/DSLLC6297708582",
        "tier": "ask",
        "expected_cadence_days": 7,
        "relevance_hint": "Business biographies; pick by relevance to active research",
    },
    {
        "show": "OddLots",
        "label": "Odd Lots (Bloomberg)",
        "feed_url": "https://www.omnycontent.com/d/playlist/e73c998e-6e60-432f-8610-ae210140c5b1/8a94442e-5a74-4fa2-8b8d-ae27003a8d6b/982f5071-765c-403d-969d-ae27003a8d83/podcast.rss",
        "tier": "ask",
        "expected_cadence_days": 3,
        "relevance_hint": "Macro/commodity/credit/semis supply chain; transcribe ~30% by topic",
    },
    {
        "show": "CapitalAllocators",
        "label": "Capital Allocators (Ted Seides)",
        "feed_url": "https://rss.libsyn.com/shows/94820/destinations/482814.xml",
        "tier": "ask",
        "expected_cadence_days": 7,
        "relevance_hint": "Allocator/manager process; transcribe when guest is a known great manager",
    },
    {
        "show": "SharpTech",
        "label": "Sharp Tech (Ben Thompson + Andrew Sharp)",
        "feed_url": "https://sharptech.fm/feed/podcast",
        "tier": "ask",
        "expected_cadence_days": 7,
        "relevance_hint": "Ben Thompson's live extension of Stratechery; aggregation theory + hyperscaler/platform framing",
    },
    {
        "show": "Exponent",
        "label": "Exponent (Ben Thompson + James Allworth)",
        "feed_url": "https://exponent.fm/feed/",
        "tier": "ask",
        "expected_cadence_days": 21,
        "relevance_hint": "Long-form tech-strategy frameworks; useful for hyperscaler / platform / aggregation theses",
    },
]


def by_show(show_name):
    for f in FEEDS:
        if f["show"] == show_name:
            return f
    raise KeyError(show_name)
