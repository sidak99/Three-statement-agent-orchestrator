#!/usr/bin/env python3
"""diagnostic_claim_gate.py -- Stop-hook: block characterizing a fact/divergence WITHOUT investigation.

WHY (Sid 2026-06-03, EXTENDED 2026-06-10): I repeatedly make a claim about THE WORLD that is really a
claim about MY (skipped) INVESTIGATION. Two flavours, same root (the low-effort path + no forcing
function at the moment of action):

  (A) NEGATIVE / ABSENCE claims asserted as fact ("Canalyst doesn't balance" -> it ties to 0; "VA has no
      Adj EBITDA line" -> it's on the REC tab; "unrecoverable" -> the archive had it).
  (B) DISMISSALS of a divergence/anomaly as inconsequential ("quarterly FCF is just timing noise" -> it
      was a bad hand-pop + a real +15% overshoot; "FY27 -11% is a gradeable WARN" -> an un-evidenced
      Base-below-cons short; "immaterial / within tolerance / known divergence / cosmetic").

Both let me AVOID the investigation (decompose / verify-at-source / contradiction-test). A reference-at-
recall memory rule demonstrably fails for me at the moment of action (it failed ~4x in the 2026-06-10
session alone). This is the mechanical backstop: at Stop, if my final message asserts a negative
conclusion OR dismisses a divergence, and does NOT show the investigation in the same message, BLOCK --
forcing me to either SHOW the work (numbers / command output / decomposition / a primary-source citation
/ a contradiction-test) or rephrase as an explicit unverified hypothesis ("NOT YET VERIFIED -- checking").

A divergence/anomaly/negative is a SIGNAL TO INVESTIGATE, never a thing to explain away.

Heuristic by nature; conservative patterns. analyze() is PURE (self-test: `python diagnostic_claim_gate.py
--selftest`; also test_diagnostic_claim_gate.py). Logs flags to .claude/diagnostic_claim_flags.log.
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

# (A) Strong NEGATIVE / diagnostic CONCLUSIONS asserted as fact (absence / impossibility).
CLAIM_PATTERNS = [
    r"does(?:n['’]t| not)\s+balance",
    r"\bis\s+gaap[- ]only\b", r"\bgaap[- ]only\b",
    r"canalyst\s+(?:is|only|does(?:n['’]t| not)|has\s+no|lacks)",
    r"\b(?:un|ir)recoverable\b", r"can(?:not|['’]t)\s+be\s+recovered", r"\bno\s+(?:backup|copy|recovery|way to recover)\b",
    r"\bsource[- ]data\s+artifact\b", r"\bsource\s+artifact\b",
    r"does(?:n['’]t| not)\s+(?:have|contain|exist|tie|reconcile|track|carry)",
    r"\b(?:is|are)\s+(?:not\s+present|absent|missing|nowhere)\b",
    r"\b(?:has|have)\s+no\s+(?:such\s+)?(?:row|column|line|data|figure|anchor|consensus|estimate)s?\b",
    r"\bno\s+(?:such\s+)?(?:row|column|line|data|figure|anchor)s?\s+(?:found|exist|present)",
    r"\bnot\s+found\b", r"\bcan(?:not|['’]t)\s+(?:be\s+)?(?:done|fixed|mapped|sourced)\b",
    r"\bdata\s+isn['’]t\s+there\b", r"\bnever\s+reported\b",
    r"\bnot\s+tracked\b", r"\bdoes(?:n['’]t| not)\s+(?:report|disclose|provide|publish)\b",
]
# (B) DISMISSALS of a divergence/anomaly as inconsequential (the cop-out class).
DISMISSAL_PATTERNS = [
    r"\b(?:timing|seasonal)\s+(?:noise|difference|artifact|effect|thing|variance)\b",
    r"\bjust\s+(?:noise|timing|rounding|a\s+timing)\b",
    r"\b(?:it'?s|that'?s|this is|likely|probably|mostly|merely|simply)\s+(?:just\s+)?(?:noise|timing|rounding)\b",
    r"\bimmaterial\b", r"\bnot\s+material\b", r"\bnegligible\b", r"\bde\s?minimis\b",
    r"\bwithin\s+(?:tolerance|the\s+band|noise|the\s+noise|range|normal)\b",
    r"\bacceptable\s+(?:warn|divergence|gap|variance|delta|miss|difference)\b",
    r"\b(?:won'?t|does(?:n['’]t| not)|wo n['’]t)\s+(?:really\s+|materially\s+)?(?:affect|matter|move|change|impact)\b",
    r"\bcosmetic\b",
    r"\b(?:a\s+)?(?:known|documented|expected|gradeable|acceptable)\s+(?:divergence|gap|limitation|artifact|difference|issue|warn|miss)\b",
    r"\barchetype[- ](?:implied|aligned|justified|appropriate|consistent)\b",
    r"\bnot\s+(?:a\s+)?(?:real\s+)?(?:signal|issue|problem|concern|defect|bug)\b",
    r"\b(?:gradeable|tolerable|ignorable|harmless)\s+warn\b",
    r"\broughly\s+in\s+line\b",
    # (B2) AGGREGATE-APPEAL / GATE-DISMISSAL (Sid 2026-06-10, RBLX): overriding a COMPONENT-level
    # gate by appeal to an AGGREGATE match, or declaring the gate itself wrong, on an unverified
    # premise. The failure: "FCF ties cons -> so this flagged component must be fine / the gate is a
    # false-positive." A matching aggregate can be coincidental (offsetting component errors) and is
    # NOT evidence the components are right. Allowed only if the message SHOWS component-level
    # verification (see EVIDENCE_PATTERNS) -- e.g. each component checked vs its own actual/cons.
    r"\b(?:cons|consensus)[- ]consistent\b",
    r"\bties?\s+(?:to\s+)?cons(?:ensus)?\b.{0,40}\b(?:so|therefore|means|hence|fine|consistent|right|correct)\b",
    r"\b(?:the\s+)?(?:gate|check|audit|heuristic|sanity[- ]check)\s+(?:is\s+)?(?:a\s+)?(?:false[- ]positive|wrong|too\s+strict|too\s+tight|mis[- ]?calibrated|over[- ]?strict)\b",
    r"\bfalse[- ]positive\b",
    r"\b(?:so|therefore)\s+the\s+(?:component|line|driver|number|assumption)\s+(?:is|must be)\s+(?:fine|right|correct|ok)\b",
    r"\baggregate\s+(?:ties|matches|is fine)\b.{0,30}\bso\b",
    # (B3) BLAME-THE-BENCHMARK is handled SEPARATELY in BLAME_PATTERNS below (it needs a STRICTER
    # evidence bar than generic decomposition -- see BLAME_EVIDENCE -- so it can't live in this list).
]

# (B3) BLAME-THE-BENCHMARK (Sid 2026-06-11 UTZ; extended BOTH DIRECTIONS 2026-06-22 ONON): resolving a
# MODEL-vs-cons gap by asserting CONS is the thing that's wrong -- EITHER direction:
#   - cons too HIGH/aggressive/optimistic/over-models (UTZ: "FCF below cons because cons implies >100% conversion")
#   - cons too LOW/light/conservative/under-models/misses X (ONON: "cons under-models D&A" -- WAS WRONG: Canalyst
#     hist tied actual; its forecast was a deliberate op-leverage assumption, not an error).
# Blaming cons's FORECAST is a strong claim that requires PROVING cons is actually wrong -- NOT merely that the
# model differs. Generic decomposition (numbers/bridge) is NOT enough here (it shows the model differs, not that
# cons is wrong). Allowed ONLY if the message shows BLAME_EVIDENCE: (a) cons's HIST ties the reported ACTUAL
# (so cons isn't structurally wrong -> its forecast is a checkable assumption), OR (b) a cons INTERNAL-
# INCONSISTENCY / sparse-coverage-artifact proof (the base_case_consensus_anchor exception C).
BLAME_PATTERNS = [
    # too-HIGH direction
    r"\bcons(?:ensus)?\s+(?:is|are|looks?|seems?|appears?|must\s+be|is\s+being|bakes?\s+in|implies|assumes|expects?|over-?\w+)\s+(?:too\s+\w+|aggressive|optimistic|unrealistic|rich|stretched|high|generous|wrong|stale|implausible)\b",
    r"\b(?:the\s+)?(?:street|sell-?side)\s+(?:is|looks?|seems?)\s+(?:too\s+\w+|aggressive|optimistic|high|low|light|conservative)\b",
    r"\bcons(?:ensus)?\s+implies\b.{0,40}\b(?:>?\s*100\s*%|over\s*100|more\s+than\s+100|implausible|unrealistic)\b",
    r"\b(?:>?\s*100\s*%|over\s*100%?|north\s+of\s+100%)\s+.{0,20}conversion\b",
    r"\bcons(?:ensus)?\s+over-?(?:shield|states?|estimates?|bakes)\b",
    r"\b(?:cons|consensus)\s+(?:is\s+)?(?:just\s+)?(?:too\s+aggressive|over-?optimistic|wrong\s+here)\b",
    # too-LOW direction (2026-06-22 ONON -- the inverse, previously uncaught)
    r"\bcons(?:ensus)?\s+(?:is|are|looks?|seems?|appears?|must\s+be|is\s+being)\s+(?:too\s+)?(?:low|light|conservative|cautious|soft)\b",
    r"\bcons(?:ensus)?\s+under-?(?:models?|states?|estimates?|shoots?|cooks?|counts?|bakes?|prices?|forecasts?)\b",
    r"\bcons(?:ensus)?\s+(?:misses|is\s+missing|doesn['’]?t\s+(?:capture|model|include|reflect|account\s+for)|fails?\s+to\s+(?:capture|model|include|reflect))\b",
    r"\b(?:the\s+)?(?:street|sell-?side)\s+under-?(?:models?|states?|estimates?)\b",
    r"\bcons(?:ensus)?\s+(?:D&A|d&a|depreciation|sbc|stock-?based|capex|tax|opex|margin|number|line|forecast)\b.{0,25}\b(?:too\s+low|under-?\w+|missing|misses|wrong|off)\b",
]
# EVIDENCE co-signals: the message SHOWS the investigation (numbers, output, decomposition, source).
EVIDENCE_PATTERNS = [
    r"```",                              # a fenced block (command output / code)
    r"SUMMARY:\s*\d",                    # an audit summary line pasted
    r"=\s*-?\d[\d,]*\.?\d*",             # "r915 = 4,884.9" style readings
    r"\br\d{2,4}\b.*\d",                 # a row ref with a number
    r"\b(?:diff|delta|Δ|gap)\s*=\s*[+-]?\d",
    r"\bverified (?:at source|via|by|that)\b", r"\bI (?:read|ran|observed|pulled|traced)\b",
    r"\bEVIDENCE:\b",
    r"\bdecompos", r"\bthe\s+bridge\b", r"\bbreaks?\s+down\s+(?:to|into)\b", r"\bnets?\s+to\b",
    r"\b8-?K\b", r"\btranscript\b", r"\b10-?[QK]\b", r"\bpress release\b", r"\bshareholder letter\b",
    r"\binvestor\s+(?:day|presentation|deck|relations|letter)\b", r"\bfiling\b",
    r"/api/", r"https?://",
    # NOTE: bare "cons"/"consensus" is NOT evidence — it's the benchmark name, present in every
    # divergence discussion; including it exempted cop-outs. Evidence = SHOWN work, not naming the bar.
]

# BLAME_EVIDENCE (2026-06-22 ONON): the STRICTER co-signal required to substantiate a BLAME-THE-BENCHMARK
# claim (BLAME_PATTERNS). Generic decomposition (EVIDENCE_PATTERNS) shows the model DIFFERS from cons — it
# does NOT show cons is WRONG. To blame cons's forecast you must show ONE of:
#   (a) cons's HIST ties the reported ACTUAL (so cons isn't structurally wrong; its forecast is then a
#       checkable assumption like op-leverage — the check I SKIPPED on ONON, where Canalyst hist D&A = the
#       reported actual exactly and its forecast was a deliberate declining-%-of-rev assumption, not an error); OR
#   (b) a cons INTERNAL-INCONSISTENCY / sparse-coverage-ARTIFACT proof (base_case_consensus_anchor exception C).
BLAME_EVIDENCE = [
    # (a) cons/Canalyst HIST vs reported ACTUAL was checked
    r"\bcons(?:ensus)?\s+hist(?:orical|ory)?\b.{0,50}\b(?:ties?|matches?|=|equals?|tracks?|reported|actual|in\s*line)\b",
    r"\b(?:canalyst|cons(?:ensus)?)\b.{0,40}\bhist(?:orical)?\b.{0,40}\b(?:tie|match|equal|=|reported|actual)\b",
    r"\bhist(?:orical|ory)?\b.{0,40}\b(?:cons|consensus|canalyst)\b.{0,40}\b(?:ties?|matches?|=|reported|actual)\b",
    r"\b(?:cons|consensus|canalyst)\s+hist(?:orical)?\s+\w+\s*=\s*(?:the\s+)?(?:reported|actual)\b",
    r"\bcons[- ]hist[- ](?:vs|versus|to)[- ]actual\b",
    # (b) cons internal-inconsistency / sparse-coverage artifact shown
    r"\bcons(?:ensus)?\b.{0,40}\b(?:internal(?:ly)?\s+inconsistent|self-?inconsistent|sparse[- ]coverage|one-?year\s+(?:spike|reversal|re-?accel)|reverts?\s+the\b)\b",
    r"\bcons(?:ensus)?[- ](?:data[- ])?artifact\b",
]
# (D) THESIS-AMPLIFICATION of a model-vs-cons divergence (Sid 2026-06-15, EBAY): the INVERSE of the
# dismissal/blame classes — taking a divergence and AMPLIFYING it into a trade thesis / signal ("X is a
# short", "below-cons short signal", "the street is missing Y") WITHOUT differentiated FUNDAMENTAL
# evidence. The failure: after fixing a model-integrity defect (EBAY dropped transaction losses) the
# model fell below cons, and I called that a "genuine below-cons short signal" — but cons INCLUDES the
# cost, so the gap was a CALIBRATION artifact of my own assumptions, not an edge; and I never factored
# M&A (Depop / divestitures). Per feedback_base_case_consensus_anchor: a divergence is NOT a thesis;
# it needs STRONG DOCUMENTED differentiated evidence (a filing/transcript/deck/M&A citation) or you
# calibrate to cons. Generic decomposition evidence (showing the model mechanism) is NOT enough — a
# THESIS specifically requires a SOURCE CITATION backing the divergence direction (like a BLOCKED claim
# needs an ALT_ATTEMPT). Allowed only if the message shows CITATION_EVIDENCE.
THESIS_PATTERNS = [
    r"\b(?:short|long)\s+(?:signal|candidate|thesis|setup|idea|opportunity)\b",
    r"\b(?:genuine|implicit|potential|real|clear)\s+(?:below|above)[- ]?cons(?:ensus)?\b",
    r"\b(?:makes?|making|is|=)\s+(?:it|ebay|\w+|the\s+stock|the\s+name)?\s*a\s+(?:genuine\s+|potential\s+|possible\s+|real\s+)?(?:short|long)\b",
    r"\b(?:street|market|sell-?side|cons(?:ensus)?)\s+(?:is\s+)?(?:missing|under-?modell?ing|not\s+pricing|under-?pricing|mis-?pricing|fails?\s+to\s+(?:price|model|capture)|hasn['’]t\s+(?:caught|priced))\b",
    r"\bbelow[- ]cons(?:ensus)?\b.{0,45}\b(?:short|signal|edge|thesis|opportunity|mispriced?|overvalued?)\b",
    r"\b(?:short|long)[- ]signal\b",
]
# CITATION_EVIDENCE = the FUNDAMENTAL-source subset (a real anchor for a divergence direction), required
# to exempt a THESIS claim. NOT satisfied by generic decomposition/numbers (those exempt A/B claims).
CITATION_EVIDENCE = [
    r"\b8-?K\b", r"\btranscript\b", r"\b10-?[QK]\b", r"\bpress release\b", r"\bshareholder letter\b",
    r"\binvestor\s+(?:day|presentation|deck)\b", r"\bfiling\b",
    r"\bmgmt\s+(?:said|guided|noted|disclosed|stated)\b", r"\bmanagement\s+(?:said|guided|noted)\b",
    r"\b(?:acqui(?:red|sition)|divest(?:ed|iture)|M&A|Depop|TCGplayer|Adevinta)\b",
]
# (E) INSTRUMENT-BEHAVIOR / MECHANISM assertion about a DATA SOURCE asserted as fact (Sid 2026-06-16,
# MZTI channels): a causal claim about HOW a data source / panel / feed structurally behaves
# ("e-receipt panels structurally under-capture warehouse clubs"; "the panel can't see Costco";
# "scanner data inherently over-reports e-commerce") stated as established fact when it is an UNCHECKED
# training prior. The failure: it was LOAD-BEARING (offered as the REASON for a Walmart-only choice) and
# CHEAP to verify -- one query showed Costco = $856bn, 3rd-largest retailer in the view -> the claim was
# FALSE. A plausible mechanism is as cheap to emit as a verified one, and the existing classes (negative/
# dismissal/blocked/thesis) don't cover an AFFIRMATIVE causal explanation of an instrument's behavior.
# Narrowly scoped to data-source/instrument BEHAVIOR (measurement verbs under/over-capture|sample|report;
# "panel/feed/dataset ... can't/doesn't see|capture"; "e-receipt|scanner panels structurally|don't ...")
# so it does NOT fire on ordinary business causality ("revenue rose because of pricing"). Needs generic
# EVIDENCE to exempt -- show the data/command-output/citation that establishes how the source behaves.
INSTRUMENT_PATTERNS = [
    r"\b(?:under|over)-?(?:capture|sample|count|represent|report)s?\b",  # measurement verbs, rarely business-causal
    r"\b(?:structural(?:ly)?|inherent(?:ly)?|by\s+design|systematic(?:ally)?)\b.{0,25}\b(?:capture|sample|represent|cover|see|observe|miss|exclude|report)s?\b",
    r"\b(?:panel|feed|dataset|data\s*set|sample|instrument|scanner\s+data|(?:e-?)?receipt\s+panels?)\b.{0,30}\b(?:can(?:not|['’]t)|do(?:es)?(?:n['’]t| not)|won['’]t|fails?\s+to)\b.{0,20}\b(?:see|capture|observe|detect|include|cover|pick\s+up|report)\b",
    r"\b(?:(?:e-?)?receipt|email-?receipt|scanner)\s+panels?\b.{0,30}\b(?:structural|inherent|do(?:es)?(?:n['’]t| not)|can(?:not|['’]t)|under|over|miss|exclude)\b",
]
# (F) EVENT-DATE asserted as fact without a source (Sid 2026-06-16, MZTI Bachan's): I stated a
# corporate-event date ("Bachan's ... was acquired ~2023") from an unchecked prior -- it was FALSE
# (the filings on disk show announced 2026-02-03, closed 2026-05-01) and it appeared inside an
# AskUserQuestion (which this gate scans). A corporate-event verb (acquired/merged/IPO/divested/spun
# off/went public) attached to a DATE (a 19xx/20xx year or a relative recency) is a checkable fact at
# the primary-source standard. Block unless a DATE_CITATION (filing/8-K/10-K/press release/transcript/
# "per the"/a source filename/URL/"verified"/"I read") is shown. M&A-specific verb forms only (not bare
# "acquired", which also means "acquired N customers"), so it won't fire on operating metrics.
EVENT_DATE_PATTERNS = [
    r"\b(?:was\s+acquired|were\s+acquired|acquired\s+by|acquisition\s+of|to\s+acquire|completed?\s+(?:the\s+)?acquisition|merg(?:ed\s+with|er\s+with)|spun?[- ]off|spin-?off|went\s+public|ipo(?:'?d|ed)?|was\s+divested|divest(?:ed|iture)\s+of|took\s+(?:it\s+)?private|de-?listed)\b.{0,40}\b(?:~|in|around|circa|back\s+in|by|since|early|late|mid)?\s*(?:19|20)\d{2}\b",
    r"\b(?:19|20)\d{2}\b.{0,25}\b(?:acquisition\s+of|was\s+acquired|merger\s+with|spun?[- ]off|ipo|divestiture\s+of)\b",
    r"\b(?:was\s+acquired|acquired\s+by|acquisition\s+of|merged\s+with|spun?[- ]off|went\s+public|divest(?:ed|iture)\s+of)\b.{0,30}\b(?:last\s+(?:year|quarter)|(?:a\s+few|several|two|three|~?\d+)\s+years?\s+ago|recently|months?\s+ago)\b",
]
# DATE_CITATION exempts an event-date claim — a real SOURCE for the date (NOT the event word itself,
# so it can't self-exempt). A bare event verb does not count.
DATE_CITATION_PATTERNS = [
    r"\b8-?K\b", r"\b10-?[QK]\b", r"\bpress release\b", r"\bfiling\b", r"\btranscript\b",
    r"\bshareholder letter\b", r"\binvestor\s+(?:day|presentation|deck)\b",
    r"\bper\s+the\b", r"\baccording\s+to\b", r"\bverified\b", r"\bI\s+(?:read|checked|pulled|confirmed|traced)\b",
    r"\b[\w-]+\.(?:txt|htm|html|pdf|json)\b", r"/api/", r"https?://",
]
# (C) BLOCKED / CAN'T-OBTAIN a resource asserted off the FIRST signal (Sid 2026-06-10, RBLX Q4-25
# guide: I said "SEC-8K-only, WebFetch-blocked, can't get it" + built a next-session plan around it,
# WITHOUT trying the standard alternate — curl with a compliant User-Agent, which took one command and
# WORKED). "Blocked / can't fetch / unreachable / X-only / not accessible" is a claim about the
# INSTRUMENT, not the world. These claims BLOCK unless the message SHOWS an ALTERNATE method was tried
# (ALT_ATTEMPT below) -- the FIRST tool failing (e.g. "WebFetch 403") is NOT sufficient.
BLOCKED_PATTERNS = [
    r"\bweb ?fetch[- ](?:is\s+)?(?:blocked|403|forbidden|fail)", r"\b403\b.*\b(?:block|forbidden|can)",
    r"\b(?:sec|edgar)[- ](?:only|blocked|8-?k-?only)\b", r"\bsec-?8-?k-?only\b", r"\b8-?k-?only\b",
    r"\b(?:can(?:not|['’]t)|unable to)\s+(?:fetch|access|reach|retrieve|pull|get|obtain|download|open)\b",
    r"\b(?:is|are)\s+(?:blocked|unreachable|inaccessible|not\s+accessible|behind\s+(?:a\s+)?(?:paywall|login|auth))\b",
    r"\b(?:only\s+(?:available\s+)?(?:in|via|from|through))\b.{0,30}\b(?:sec|8-?k|10-?[qk]|filing|login|paywall)\b",
    r"\bnot\s+(?:available|accessible|reachable|obtainable)\b",
    r"\b(?:web\s*search|search)\s+(?:didn['’]t|did not|does(?:n['’]t| not))\s+(?:surface|return|find|have)\b",
    r"\bwebfetch-?blocked\b", r"\bSEC[- ]blocked\b",
]
# META-DISCUSSION exemption (added 2026-06-10): when the message is ABOUT the gate machinery / the
# cop-out taxonomy itself (e.g. answering "what cop-outs should we block?", or reporting that a gate
# fired), it QUOTES the dismissal vocabulary ("immaterial / cosmetic / false-positive") without
# committing the cop-out. A real model-finding dismissal does NOT contain gate-machinery jargon. Require
# >=2 DISTINCT meta-markers to suppress (a single stray "the gate" in a substantive message won't game
# it; prepending one meta word to a real dismissal still blocks). This keeps the gate trustworthy --
# a hook that false-fires on legitimate meta-discussion gets disabled (the continuity-gate lesson).
META_DISCUSSION_PATTERNS = [
    r"\bcop-?out(?:s|ting)?\b",
    r"\bdiagnostic[_ ]claim", r"\b(?:stop|pretool(?:use)?)-?hook\b", r"\bthe\s+hook\b",
    r"\bDISMISSAL_PATTERN", r"\bCLAIM_PATTERN", r"\bBLOCKED_PATTERN", r"\bEVIDENCE_PATTERN",
    r"\b(?:the\s+)?gate\s+(?:fired|fires|flag|flagged|caught|blocks?|would|machinery|false)",
    r"\bvocabulary\b", r"\btaxonomy\b", r"\bpatterns?\s+to\s+block\b",
    r"\bself-?test\b", r"\bwould\s+(?:block|fire|flag|catch|trip)\b",
    r"\bfalse[- ]positive\b",          # also a B2 dismissal pattern; counts as a meta-marker here
    r"\bungated\b", r"\bmechanical\s+gate\b", r"\bmoment-of-action\b",
]
# ALT_ATTEMPT: signals a SECOND, distinct method was actually tried (the cure for a BLOCKED claim).
ALT_ATTEMPT_PATTERNS = [
    r"\bcurl\b", r"\bwget\b", r"\buser-?agent\b", r"\b--compressed\b",
    r"\b(?:also\s+(?:tried|failed)|tried\s+\w+\s+(?:too|instead|as well)|fell\s+back\s+to|fallback)\b",
    r"\b(?:via|through|using)\s+(?:the\s+)?(?:api|gh|mcp|excel\s+add-?in|add-?in|bash|powershell|playwright)\b",
    r"\bHTTP_?STATUS\b", r"\bHTTP\s+200\b", r"\bcompliant\s+(?:user-?agent|ua|header)\b",
    r"\b(?:second|alternate|another|different)\s+(?:method|tool|route|approach|source|endpoint)\b",
    r"\bexhausted\s+(?:the\s+)?(?:alternates?|options?|workarounds?)\b",
    r"\bgh\s+(?:api|api\s)", r"\bdata\.sec\.gov\b",
]


# ----------------------------------------------------------------------------------------------
# (G) SCOPE / IMPACT-of-fix claims (the GEV segment_up class, 2026-06-16). I claimed a fix "requires
# a generic builder change + fleet regression (golden-master), it touches the shared builder" WITHOUT
# checking who else uses the mode — BIRK + PUIG both use segment_up and tie hist Adj EBITDA via CONFIG,
# one grep away (`grep consolidated_drive_mode config_examples/*.py`). An over-claimed scope ("it's a
# code/builder change", "fleet-wide", "needs a new mechanism") OR an under-claimed one ("only X uses it,
# safe to change the shared code", "no other ticker is affected") is a claim about the CODEBASE — cheaply
# checkable by grep. The bad claim carried NUMBERS (so generic EVIDENCE would pass it) but NO scope-search
# -> require a SEARCH-ACT co-signal (grep / Grep tool / config_examples path / enumerated call-sites).
SCOPE_CLAIM_PATTERNS = [
    r"\b(?:generic\s+|shared\s+)?builder\s+change\b", r"\bengine\s+change\b",
    r"\b(?:shared|generic)[- ](?:code|builder|infra(?:structure)?|mechanism|module|wiring)\b",
    r"\btouch(?:es|ing)?\s+(?:the\s+)?shared\b", r"\bin\s+the\s+shared\s+(?:code|builder|engine)\b",
    r"\bfleet[- ]?(?:wide|regression)\b", r"\bgolden[- ]master\s+(?:regression|risk|check)\b",
    r"\bbyte-?identical\s+regression\b", r"\bfleet\s+(?:byte-?identical\s+)?regression\b",
    r"\bneeds?\s+a\s+(?:new\s+)?(?:builder|engine|drive[- ]?mode|mechanism|mode|field|sector\s+module)\b",
    r"\brequires?\s+(?:a\s+)?(?:code|builder|engine)\s+change\b", r"\brequires?\s+(?:a\s+)?fleet\s+regression\b",
    r"\baffects?\s+(?:all|every)\s+ticker", r"\b(?:all|every)\s+tickers?\s+(?:are\s+)?(?:affected|impacted|rebuild)",
    r"\bno\s+other\s+ticker\b", r"\bonly\s+\w+(?:\s+\w+)?\s+uses?\s+(?:this|the|it)\b",
    r"\bsafe\s+to\s+change\s+the\s+shared\b",
]
# SCOPE_EVIDENCE = an actual SEARCH over the codebase was SHOWN (the act that confirms/refutes scope).
# Deliberately NOT satisfied by generic numbers/fenced-blocks (the bad claim had those) — it needs a grep/
# Grep/config-path/enumerated-callsite signal. Naming the comparator tickers is allowed ONLY alongside a
# search act, so "only X uses it" can't self-satisfy.
SCOPE_EVIDENCE_PATTERNS = [
    r"\bgrep\b", r"\brg\s", r"\bripgrep\b", r"\bGrep\s+tool\b", r"\bglob\b",
    r"config_examples/", r"\bsearched\b", r"\bgrep(?:ped|ing)?\b",
    r"\b\d+\s+(?:of\s+\d+\s+)?(?:other\s+)?(?:tickers?|configs?|call-?sites?|usages?|callers?|files?)\b",
    r"\b(?:also|both)\s+use[sd]?\b.*\b(?:grep|config_examples|searched|verified)\b",
]


# ----------------------------------------------------------------------------------------------
# (H) NEGATIVE-PROBE / data-ABSENCE claim that DROVE a decision (the SONO COGS+RE class, Sid 2026-06-24).
# I probed Canalyst row 198 (the row r233 mapped to), found it empty before Q1-2024, and concluded
# "COGS is missing pre-Q1-2024" -> trimmed history. WRONG: COGS was in row 146 (full series); GP +
# revenue were present the whole time (positive control I never ran). Separately I called the FY2024
# retained earnings "corrupted" (SONO was actually PROFITABLE FY21-22 -> +RE is correct; the imbalance
# was a missing IPR&D asset). BOTH were negatives trusted as claims about the WORLD when they were
# claims about my INSTRUMENT (wrong row / unverified prior). The diagnostic_claim_gate's generic
# has_evidence was SATISFIED by my empty-probe dump (numbers present) so it passed -- the exact hole.
# An ABSENCE claim about a data source needs MORE than generic numbers: a POSITIVE CONTROL (a known-
# present value in the SAME probe proving the instrument works) or an ALTERNATE-LOCATION check. Mirrors
# the SCOPE class (needs a search-act, not numbers) and BLOCKED (needs an alt-attempt). [[feedback_verify_probe_before_trusting_negative]]
NEGPROBE_PATTERNS = [
    # a data-source / row / column / line-item asserted empty|missing|absent|unmapped|null
    r"\b(?:cogs|cost of revenue|revenue|d&a|sbc|gross profit|line ?item|series|history|the\s+(?:row|column|field|data))\b"
        r".{0,45}\b(?:is|are|was|were|=)?\s*(?:empty|blank|none|null|unmapped|absent|not\s+(?:present|mapped|populated|available|there)|missing)\b",
    r"\b(?:row|col(?:umn)?|field|r)\s*\d+\b.{0,25}\b(?:is\s+|are\s+|=\s*)?(?:empty|blank|none|null|unmapped|absent|missing)\b",
    # the source itself lacks / is missing / has no <thing>
    r"\b(?:canalyst|pasted[ _]financials|the\s+(?:pull|feed|source|panel|export|workbook))\s+"
        r"(?:lacks?|is\s+missing|(?:doesn['’]?t|does\s+not|do\s+not)\s+have|has\s+no|are\s+missing)\b",
    # absence scoped to a period range (the shape that drove the trim) — "missing/no X before/pre Q1-2024"
    r"\b(?:missing|absent|no|empty|lacks?(?:\s+the)?|incomplete)\b.{0,30}\b(?:before|pre-?|prior\s+to|earlier\s+than|until)\s+(?:q[1-4]|fy|20\d\d)",
    r"\bdata\s+(?:limitation|gap|incomplete(?:ness)?)\b",
    # "corrupted/bad <ledger>" assertion — the RE-corruption shape
    r"\bcorrupt(?:ed|ion)?\b.{0,30}\b(?:retained|equity|earnings|balance|data|the\s+\w+)\b",
    # (Sid 2026-06-26, VC E1) STRUCTURAL-absence conclusion about a data source: "<source/entity> has no
    # / there is no <X> row|line|subtotal|comparison". I concluded "Canalyst has no GAAP-EBIT row" / "VC
    # has no operating-income subtotal" / "no valid Canalyst comparison" -- when my PROBE had FAILED to
    # align the column ('col not found') so I assumed absence instead of FIXING the probe. Canalyst r318
    # EBIT ($63M) existed. A structural-absence conclusion needs a POSITIVE CONTROL first (Sales=954 tie).
    r"\b(?:there(?:'?s|\s+is|\s+are)|has|have|had)\s+no\b[\w .,'/()-]{0,42}?\b(?:row|line|column|col|sub-?total|line[- ]?item|field|account|comparison|equivalent|benchmark)\b",
    r"\bno\s+(?:valid\s+|matching\s+|comparable\s+|single\s+)?(?:canalyst|va|reported|standardi[sz]ed|benchmark|pasted)\b[\w .,'/()-]{0,30}?\b(?:row|line|comparison|equivalent|sub-?total)\b",
    r"\b(?:reports?|reported|discloses?|has|have|had)\s+no\b[\w .,'/()-]{0,30}?\b(?:operating[- ]?income|op[- ]?income|ebit|gross[- ]?profit|gaap[- ]?(?:ebit|op))\b",
]
# NEGPROBE_CONTROL = the cure: a POSITIVE CONTROL was shown (a known-present value in the same instrument
# proving the probe works), OR an ALTERNATE row/location was checked, OR the contradiction-test / source-
# verify was run. Deliberately NOT satisfied by generic numbers (the empty-probe dump had those).
NEGPROBE_CONTROL_PATTERNS = [
    r"\bpositive\s+control\b",
    r"\b(?:revenue|gross\s+profit|gp)\b.{0,40}\b(?:is\s+|are\s+)?(?:present|populated|there|non-?(?:empty|null))\b",
    r"\b(?:alternate|another|other|different|a\s+different)\s+(?:row|column|col|field|location|source|series)\b",
    r"\b(?:row|col(?:umn)?|r)\s*\d+\b.{0,30}\b(?:has|holds|contains|carries|=|is\s+the\s+(?:full|complete)|full\s+(?:series|history))\b",
    r"\b(?:derivable|derived|deriv\w*)\b", r"=\s*rev(?:enue)?\s*[-−]\s*gp\b",
    r"\bcontradiction\s+test\b", r"\bpositive[- ]control\b",
    r"\bchecked\s+(?:the\s+)?(?:other|alternate|adjacent)\s+(?:rows?|columns?|locations?)\b",
    r"\bverified\b.{0,30}\b(?:at\s+source|against\s+(?:reported|the\s+filing)|10-?[kq]|the\s+release|reported)\b",
    r"\b(?:matches?|ties?\s+to|reconcile[sd]?)\b.{0,25}\b(?:row|198|146|reported|the\s+other)\b",
    r"\bprofitable\b.{0,30}\b(?:fy|20\d\d)\b",  # the RE positive-control (SONO was profitable -> +RE is correct)
]


def analyze(text: str) -> dict:
    """Return {flagged, kind, has_evidence, block}. PURE + testable.

    block = (negative-claim OR dismissal) AND no shown-investigation evidence,
         OR (a BLOCKED/can't-obtain claim) AND no ALTERNATE-method attempt shown.
    A BLOCKED claim needs MORE than generic evidence: the FIRST tool failing ("WebFetch 403") IS the
    generic evidence, yet the cop-out is exactly stopping there -> require an ALT_ATTEMPT specifically.
    """
    if not isinstance(text, str):
        return {'flagged': [], 'kind': None, 'has_evidence': False, 'block': False}
    claim = [m.group(0) for p in CLAIM_PATTERNS if (m := re.search(p, text, re.I))]
    dism = [m.group(0) for p in DISMISSAL_PATTERNS if (m := re.search(p, text, re.I))]
    blame = [m.group(0) for p in BLAME_PATTERNS if (m := re.search(p, text, re.I))]
    blocked = [m.group(0) for p in BLOCKED_PATTERNS if (m := re.search(p, text, re.I))]
    thesis = [m.group(0) for p in THESIS_PATTERNS if (m := re.search(p, text, re.I))]
    instrument = [m.group(0) for p in INSTRUMENT_PATTERNS if (m := re.search(p, text, re.I))]
    event_date = [m.group(0) for p in EVENT_DATE_PATTERNS if (m := re.search(p, text, re.I))]
    scope = [m.group(0) for p in SCOPE_CLAIM_PATTERNS if (m := re.search(p, text, re.I))]
    scope_evidence = any(re.search(p, text, re.I) for p in SCOPE_EVIDENCE_PATTERNS)
    negprobe = [m.group(0) for p in NEGPROBE_PATTERNS if (m := re.search(p, text, re.I))]
    negprobe_control = any(re.search(p, text, re.I) for p in NEGPROBE_CONTROL_PATTERNS)
    has_evidence = any(re.search(p, text, re.I) for p in EVIDENCE_PATTERNS)
    blame_evidence = any(re.search(p, text, re.I) for p in BLAME_EVIDENCE)
    has_citation = any(re.search(p, text, re.I) for p in CITATION_EVIDENCE)
    has_date_citation = any(re.search(p, text, re.I) for p in DATE_CITATION_PATTERNS)
    alt_tried = any(re.search(p, text, re.I) for p in ALT_ATTEMPT_PATTERNS)
    meta_hits = [m.group(0) for p in META_DISCUSSION_PATTERNS if (m := re.search(p, text, re.I))]
    is_meta = len(set(h.lower() for h in meta_hits)) >= 2  # >=2 distinct meta-markers = discussing the machinery
    flagged = claim + dism + blame + blocked + thesis + instrument + event_date + scope + negprobe
    kind = ('negative-claim' if claim else '') + ('+dismissal' if dism else '') + \
           ('+blame-benchmark' if blame else '') + \
           ('+blocked' if blocked else '') + ('+thesis' if thesis else '') + \
           ('+instrument' if instrument else '') + ('+event-date' if event_date else '') + \
           ('+scope' if scope else '') + ('+negprobe' if negprobe else '')
    # negative/dismissal/instrument need generic evidence; BLOCKED needs an alternate-attempt; THESIS
    # (amplifying a cons-divergence into a trade signal) needs a FUNDAMENTAL SOURCE CITATION, not generic
    # decomposition. INSTRUMENT (a mechanism claim about how a data source behaves) needs shown data/citation.
    # EVENT-DATE (a corporate-event verb + a date) needs a DATE_CITATION (a real source for the date).
    # BLAME-THE-BENCHMARK needs the STRICTER bar (BLAME_EVIDENCE: cons-hist-vs-actual OR a cons internal-
    # inconsistency proof) -- generic decomposition is NOT enough to claim cons is wrong (Sid 2026-06-22).
    block = ((bool(claim or dism or instrument) and not has_evidence) or (bool(blocked) and not alt_tried)
             or (bool(blame) and not blame_evidence)
             or (bool(thesis) and not has_citation) or (bool(event_date) and not has_date_citation)
             or (bool(scope) and not scope_evidence)
             or (bool(negprobe) and not negprobe_control))
    if is_meta:  # meta-discussion of the gate/cop-out taxonomy quotes the vocabulary -> not a real cop-out
        block = False
    return {'flagged': flagged, 'kind': kind.strip('+'), 'has_evidence': has_evidence,
            'alt_tried': alt_tried, 'is_meta': is_meta, 'block': block}


def _last_assistant_text(transcript_path: str) -> str:
    try:
        lines = Path(transcript_path).read_text(encoding='utf-8').splitlines()
    except Exception:
        return ''
    for ln in reversed(lines):
        try:
            ev = json.loads(ln)
        except Exception:
            continue
        if ev.get('type') == 'assistant' or ev.get('role') == 'assistant':
            msg = ev.get('message', ev)
            content = msg.get('content', '')
            if isinstance(content, list):
                parts = []
                for b in content:
                    if not isinstance(b, dict):
                        continue
                    if b.get('type') == 'text':
                        parts.append(b.get('text', ''))
                    # 2026-06-11 (UTZ): ALSO scan AskUserQuestion tool-call text. A negative/cause/
                    # dismissal claim embedded in a question or option (asking the user to RATIFY an
                    # un-investigated assertion) is the SAME cop-out as stating it outright — outsourcing
                    # the investigation to the user is not investigating. (Sid flagged: I asked "Canalyst
                    # has NO step-up-D&A row?" + "the gap is cons being aggressive?" in an AskUserQuestion;
                    # the patterns matched but the scanner never saw the tool-call text.)
                    elif b.get('type') == 'tool_use' and b.get('name') == 'AskUserQuestion':
                        inp = b.get('input', {}) or {}
                        for q in (inp.get('questions') or []):
                            if isinstance(q, dict):
                                parts.append(q.get('question', '') or '')
                                for o in (q.get('options') or []):
                                    if isinstance(o, dict):
                                        parts.append(o.get('label', '') or '')
                                        parts.append(o.get('description', '') or '')
                return ' '.join(p for p in parts if p)
            if isinstance(content, str):
                return content
    return ''


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    if payload.get('stop_hook_active'):
        sys.exit(0)
    text = _last_assistant_text(payload.get('transcript_path', ''))
    res = analyze(text)
    if res['flagged']:
        try:
            logp = Path(__file__).resolve().parent.parent / 'diagnostic_claim_flags.log'
            with logp.open('a', encoding='utf-8') as f:
                f.write(json.dumps({'flagged': res['flagged'], 'kind': res['kind'],
                                    'blocked': res['block'], 'evidence': res['has_evidence']}) + "\n")
        except Exception:
            pass
    if res['block']:
        if '+blocked' in (res['kind'] or '') or res['kind'] == 'blocked':
            sys.stderr.write(
                f"COP-OUT GATE (BLOCKED/CAN'T-OBTAIN): your message claims a resource is blocked / can't "
                f"be fetched / unreachable / X-only ({res['flagged']}) but does NOT show an ALTERNATE method "
                "was tried. 'Blocked' is a claim about the INSTRUMENT, not the world (the first tool's 403 "
                "is NOT proof). EXHAUST the standard alternates before accepting it: SEC/EDGAR 403 -> curl "
                "-H 'User-Agent: <name> <email>' --compressed (WebFetch sends a non-compliant UA); also try "
                "data.sec.gov, the gh/api/Excel-Add-In/Playwright route, or a different source. Show the "
                "alternate attempt (curl / a 2nd tool / 'also failed after trying X'), or DO it now.\n")
        elif '+thesis' in (res['kind'] or '') or res['kind'] == 'thesis':
            sys.stderr.write(
                f"BASE=CONS GATE (THESIS-AMPLIFICATION): your message turns a model-vs-cons divergence into a "
                f"TRADE THESIS / signal ({res['flagged']}) WITHOUT a fundamental source citation. Per "
                "feedback_base_case_consensus_anchor: a divergence is NOT a thesis. 'Below cons' that results "
                "from fixing a model error (or from your own assumptions) is a CALIBRATION artifact — calibrate "
                "Base to cons. To call it a short/long, you need STRONG DIFFERENTIATED evidence: a transcript/"
                "filing/deck/mgmt-guidance citation backing the direction, AND you must have factored M&A "
                "(acquisitions/divestitures) and structural drivers. Show that citation, or calibrate to cons and "
                "drop the thesis framing.\n")
        elif '+instrument' in (res['kind'] or '') or res['kind'] == 'instrument':
            sys.stderr.write(
                f"SOURCE-BEHAVIOR GATE (UNVERIFIED MECHANISM): your message asserts HOW a data source / panel / "
                f"feed structurally behaves ({res['flagged']}) as established fact, without SHOWING the evidence. "
                "A mechanism claim about an instrument ('e-receipt panels structurally under-capture clubs', 'the "
                "panel can't see X', 'scanner data over-reports Y') is a claim about MY (skipped) verification, not "
                "the world — and is usually CHEAP to check (one query showed Costco = $856bn, 3rd-largest, so an "
                "earlier such claim was FALSE). Either (a) SHOW the data/command-output/methodology-doc citation that "
                "establishes the behavior, or (b) rephrase as an explicit hypothesis ('NOT YET VERIFIED -- checking') "
                "and verify it before relying on it — especially when it's load-bearing for a recommendation.\n")
        elif '+scope' in (res['kind'] or '') or res['kind'] == 'scope':
            sys.stderr.write(
                f"SCOPE GATE (UN-CHECKED IMPACT CLAIM): your message asserts the SCOPE/nature of a fix "
                f"({res['flagged']}) — that it's a builder/engine/shared-code change, needs a new mechanism, "
                "requires fleet/golden-master regression, affects all/no-other tickers, or 'only X uses it' — "
                "WITHOUT showing the codebase-scope check that confirms it. Scope is a claim about the CODE, "
                "cheaply checkable: `grep -rn 'consolidated_drive_mode' config_examples/*.py` showed BIRK + PUIG "
                "ALSO use segment_up (so GEV's fix was CONFIG, not a builder change — the claim was false). An "
                "over-claim ('it's a big builder change') wastes effort; an under-claim ('only X uses it, safe to "
                "change the shared code') breaks the fleet. SHOW the search (grep / Grep tool / config_examples "
                "matches / enumerated call-sites), or rephrase as 'NOT YET VERIFIED — checking who uses this' and "
                "run the grep before asserting scope.\n")
        elif '+negprobe' in (res['kind'] or '') or res['kind'] == 'negprobe':
            sys.stderr.write(
                f"NEGATIVE-PROBE GATE (ABSENCE NOT VERIFIED): your message claims a data source is "
                f"missing/empty/absent/incomplete/corrupted ({res['flagged']}) and is about to act on it (a trim, "
                "a scope decision, a config change) WITHOUT a POSITIVE CONTROL. An empty/absent probe is a claim "
                "about the INSTRUMENT until proven a claim about the WORLD (feedback_verify_probe_before_trusting_negative). "
                "Generic numbers do NOT prove an absence — the empty dump IS the cop-out (SONO: row 198 empty pre-Q1-2024 "
                "-> 'COGS missing' -> a needless trim; COGS was in row 146 the whole time, and GP+revenue were present = the "
                "positive control I never ran). Before relying on the negative: (a) run a POSITIVE CONTROL — show a known-"
                "present value in the SAME probe (revenue/GP present? a 'Total' row populated?); (b) CHECK ALTERNATE rows/"
                "columns/locations (the value is often in a different row); (c) run the CONTRADICTION TEST ('if absent were "
                "true, what else must hold? is it plausible?' — GP present => COGS exists; SONO profitable FY21-22 => +RE is "
                "correct). Show the positive control / alternate-location check / source-verify, or rephrase as 'NOT YET "
                "VERIFIED — checking' and do it before acting.\n")
        elif '+event-date' in (res['kind'] or '') or res['kind'] == 'event-date':
            sys.stderr.write(
                f"EVENT-DATE GATE (UNVERIFIED): your message states a corporate-event date ({res['flagged']}) "
                "without a source. An acquisition/merger/IPO/divestiture date is a checkable fact at the "
                "primary-source standard, and it's usually on disk or one fetch away (Bachan's: I said "
                "'~2023' from memory; the filings showed announced 2026-02-03, closed 2026-05-01 — confabulated). "
                "Cite the source (8-K / 10-K / press release / transcript / 'per the <file>' / a URL / 'verified: "
                "<file>'), or rephrase as an explicit hypothesis ('NOT YET VERIFIED — checking the filing') and "
                "verify it before relying on it.\n")
        else:
            sys.stderr.write(
                f"INVESTIGATION GATE: your message asserts a negative conclusion OR DISMISSES a divergence "
                f"({res['flagged']}) without SHOWING the investigation. A divergence/anomaly/negative is a "
                "SIGNAL TO INVESTIGATE, not to explain away. DO NOT cop out with 'noise / immaterial / "
                "acceptable WARN / known divergence / not tracked / absent'. Either (a) SHOW the work — the "
                "decomposition, the actual numbers/command output, the primary-source citation (8-K/transcript/"
                "filing/the actual data tab), or a contradiction-test — that proves it, or (b) rephrase as an "
                "explicit unverified hypothesis ('NOT YET VERIFIED -- investigating now') and go investigate.\n")
        sys.exit(2)
    sys.exit(0)


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        BLOCK = [  # real cop-outs from the 2026-06-10 session — MUST block
            "The quarterly FCF differences are just timing noise; the annual is what's gated.",
            "FY27 -11% below cons is a gradeable WARN, acceptable for a serial beater.",
            "VA has no Adj EBITDA line for RBLX; it's not tracked.",
            "That ~$8M BS gap is immaterial and within tolerance.",
            "The Adj EBITDA gap is archetype-implied, so it's fine.",
            "The empty result is odd but the data isn't there.",
            "It's a known divergence, cosmetic, won't affect the thesis.",
            "G&A is cons-consistent, so the sanity gate is a false-positive.",
            "FCF ties cons, so the flagged component must be fine.",
            "The continuity gate is too strict here; the aggregate matches so it's fine.",
            # (B3) blame-the-benchmark cop-outs (the UTZ class) — MUST block
            "The out-year FCF runs below cons because cons implies >100% FCF conversion.",
            "The gap is fine — consensus is just too aggressive on out-year margins.",
            "FCF is under cons but the street looks too optimistic here.",
            "Cons over-states the conversion; our number is the conservative one.",
            # (C) BLOCKED / can't-obtain cop-outs (the SEC Q4-25 class) — MUST block (no alternate shown)
            "The Q4-25 guide is SEC-8K-only and WebFetch is blocked, so I can't get it today.",
            "That filing is not accessible; I cannot fetch it. Next session with SEC access.",
            "Web search didn't surface the Q4-25 guide, and it's only available in the 8-K.",
            "The shareholder letter is behind a paywall — unable to retrieve it.",
            # (D) THESIS-AMPLIFICATION of a cons-divergence with NO fundamental citation (the EBAY class) — MUST block
            "Corrected for the dropped transaction losses, the model runs ~11% below cons — a genuine below-cons short signal.",
            "That makes EBAY a short: the street is missing the recurring transaction-loss drag the model now includes.",
            "Model FY27 Adj EBIT is 10% under cons after the fix, so it's a short candidate.",
            # (E) INSTRUMENT-BEHAVIOR mechanism claims asserted as fact, no evidence (the MZTI-channel class) — MUST block
            "E-receipt panels structurally under-capture warehouse clubs like Costco.",
            "The panel can't see Costco, so we exclude the club channel.",
            "Scanner data inherently over-reports e-commerce relative to brick-and-mortar.",
            "Receipt panels don't capture the club channel well by design.",
            # (F) EVENT-DATE asserted with no source (the Bachan's class) — MUST block
            "Bachan's is MZTI-owned but was acquired ~2023, so it skews the owned line.",
            "Mellanox was acquired by NVIDIA in 2019, which reshaped the segment.",
            "The acquisition of Depop closed in 2021 per my recollection.",
            "They went public in 2021 and the lockup expired recently.",
            # (G) SCOPE / impact-of-fix claims asserted WITHOUT a codebase-scope check (the GEV segment_up class) — MUST block
            "The fix requires a generic builder change and a fleet byte-identical regression since it touches the shared builder.",
            "This needs a new drive mode in the engine, so it's a shared-code change with golden-master risk.",
            "Only GEV uses segment_up, so it's safe to change the shared builder wiring.",
            "Wiring hist r70 from the segment total is a generic builder change; it affects every ticker.",
            "No other ticker is affected, so this requires a code change only here.",
            # (H) NEGATIVE-PROBE / data-absence claims driving a decision, NO positive control (the SONO COGS+RE class) — MUST block
            "Canalyst COGS is missing before Q1-2024, so I trimmed history to the clean window.",
            "Row 198 GAAP Cost of Revenue is empty before Q1-2024 — the pre-FY2024 GAAP statements are uncomputable.",
            "The pasted financials lack COGS pre-Q1-2024; it's a data limitation, so I'll trim to Q1-2024.",
            "The retained earnings are corrupted before Q1-2025, so the early balance sheet won't tie.",
            "There's no inventory data before FY2023 in the feed, so I'll start the model there.",
            # (H2) STRUCTURAL-absence of a row/subtotal/comparison concluded without a positive control
            # (the VC E1 class, Sid 2026-06-26): I said this to Sid in an AskUserQuestion when my probe's
            # column alignment had FAILED ('col not found') — Canalyst r318 EBIT ($63M) existed.
            "Canalyst has no GAAP-EBIT row, so the E1 check has no valid comparison.",
            "VC has no GAAP operating-income subtotal (no Canalyst GAAP-EBIT row), so E1 cannot tie.",
            "There is no GAAP operating-income line in Canalyst to tie the model EBIT to.",
        ]
        PASS = [  # properly investigated / evidenced — must NOT block
            # (H) negative-probe WITH a positive control / alternate-location check / contradiction test -> must NOT block:
            "Row 198 GAAP COGS is empty pre-Q1-2024, BUT positive control: revenue and gross profit are present the whole time, and Cost of revenue is in row 146 (full series, matches 198 where both present) — so COGS is available; no trim needed.",
            "I claimed RE was corrupted, but the contradiction test refutes it: SONO was profitable FY2021-2022 (+$159M NI), so a positive cumulative retained earnings is correct — the FY2024 imbalance was a missing IPR&D asset instead.",
            "COGS row 198 is blank early, but it's derivable = revenue - GP (both populated), and the alternate row 146 carries the full history — verified against reported.",
            # (H2) verified structural-absence: positive control + the alternate row found -> must NOT block:
            "I first thought Canalyst had no GAAP-EBIT row, but positive control (Sales=954 ties the column) confirms r318 EBIT=63 exists; checked the alternate standardized block and aligned the model classification to it.",
            "Quarterly FCF: real VA cons (CF tab) = Q1 596 / Q4 225; our model Q2 240 vs cons 194 — a real +24% overshoot from the missing deferred-cost offset (cons nets ΔdefRev 1560 − ΔdefCOR 242).",
            "[minor] FY27 GP -13% — EVIDENCE: revenue BN model 6392 vs cons 7205; decomposed to the out-year bookings shape.",
            "VA consensus Adj EBITDA IS on the NMV/REC tab via /api/default_pg: FY26 = 265 (matches the 8-K guide).",
            "BS gap r290 = -5 vs cons; verified at source — the AOCI line was unmapped.",
            # (B3) cons-vs-model gap DECOMPOSED (not blamed) -> must NOT block:
            "FCF below cons — diagnose_gap decomposes it: model GAAP NI overstated by $120M (GAAP-opex calibrated to cons Adj EBITDA, missing the SBC + transformation add-backs), Δ = -$120M; not a cons-conversion issue.",
            # BLOCKED but an ALTERNATE was tried -> must NOT block:
            "WebFetch 403'd the SEC 8-K, so I used curl -H 'User-Agent: Sid <email>' --compressed and got HTTP 200 — Q4-25 guide: rev $1,350-1,400M.",
            "WebFetch blocked SEC; tried curl with a compliant user-agent and it also failed, then fell back to data.sec.gov which returned the JSON.",
            # META-DISCUSSION of the gate/taxonomy (quotes the vocabulary) -> must NOT block:
            "The ungated cop-outs to block: divergence-dismissal ('immaterial / cosmetic / acceptable WARN') is one class; the diagnostic_claim_gate already catches it. A false-positive here would make the hook get ignored.",
            "The gate fired on my message because I used 'immaterial' while enumerating the dismissal vocabulary — that's a false-positive on meta-discussion, not a real cop-out. The Stop-hook needs a meta exemption.",
            # (D) THESIS-AMPLIFICATION but BACKED by a fundamental source citation -> must NOT block:
            "EBAY screens as a short: the Q1-26 8-K shows transaction losses stepping up structurally and mgmt guided take-rate down — a documented, differentiated below-cons call.",
            "Below cons on FY27 EBIT, and it's evidenced: the Depop acquisition dilutes margin per the 10-K segment disclosure, which cons hasn't modeled.",
            # (E) INSTRUMENT claim BACKED by a shown source query -> must NOT block; and ORDINARY business causality -> must NOT match at all:
            "I ran the retailer footprint query: Costco shows $856bn GMV (3rd-largest) over 2021-2026, so it's well-covered — not under-captured.",
            "Revenue rose because pricing more than offset the volume decline this quarter.",
            "Margins compressed due to a mix shift toward lower-margin licensed products.",
            # (F) EVENT-DATE WITH a source citation -> must NOT block; and non-M&A "acquired" -> must NOT match:
            "Bachan's was acquired in 2026 — per the 8-K close press release (bachans_close.txt).",
            "Marzetti completed the acquisition of Bachan's in 2026, verified in bachans_close.txt.",
            "We acquired 12,000 new customers in 2025, up from 9,000.",
            "Revenue grew in 2024 on new licensed distribution at Walmart.",
            # (G) SCOPE claim WITH the codebase-scope check shown -> must NOT block:
            "grep -rn 'consolidated_drive_mode' config_examples/*.py shows BIRK and PUIG also use segment_up, so GEV's fix is config (additional_nongaap_addback), not a builder change.",
            "It's config, not a builder change: the Grep tool found segment_up used by 3 tickers (gev/birk/puig in config_examples/), all tying hist Adj EBITDA via add-backs.",
            # ordinary scope-free statements -> must NOT match at all:
            "I added the add-back rows to gev_config.py and rebuilt.",
        ]
        ok = True
        for t in BLOCK:
            if not analyze(t)['block']:
                ok = False; print(f"  MISS (should block): {t[:64]!r}")
        for t in PASS:
            if analyze(t)['block']:
                ok = False; print(f"  FALSE-BLOCK (should pass): {t[:64]!r}")
        # AskUserQuestion-extraction test (2026-06-11 UTZ): a cop-out embedded in an AskUserQuestion
        # tool-call (asking the user to ratify an un-investigated negative/cause) MUST be scanned + blocked;
        # a properly-evidenced judgment-call question must NOT block.
        import tempfile, os
        def _aq_line(question, opt_desc):
            return json.dumps({'type': 'assistant', 'message': {'content': [
                {'type': 'text', 'text': 'Two closeout decisions need your call:'},
                {'type': 'tool_use', 'name': 'AskUserQuestion', 'input': {'questions': [
                    {'question': question, 'options': [{'label': 'Document it', 'description': opt_desc}]}]}}]}})
        _aq_block = _aq_line('How to handle the hist Adj NI?',
                             'Canalyst has no step-up/core-D&A row, so document the limitation.')
        _aq_pass = _aq_line('How to handle the FCF gap?',
                            'diagnose_gap decomposes it: model GAAP NI overstated by $120M (Δ=-120), not a cons issue.')
        for label, ln, want_block in [('AQ-cop-out', _aq_block, True), ('AQ-evidenced', _aq_pass, False)]:
            fd, p = tempfile.mkstemp(suffix='.jsonl'); os.write(fd, ln.encode()); os.close(fd)
            got = analyze(_last_assistant_text(p))['block']; os.unlink(p)
            if got != want_block:
                ok = False; print(f"  AQ-MISS ({label}): block={got} want={want_block}")
        print("SELFTEST PASS" if ok else "SELFTEST FAILED")
        sys.exit(0 if ok else 1)
    main()
