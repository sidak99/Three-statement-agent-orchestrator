"""Hand-pass pa/pp revisions for Tier 1 + select Tier 2 names.

Reads revised_ratings.json (pc diff + live data), adds judgment-driven
pa/pp revisions where the thesis has clearly shifted, and writes
rating_diff.md combining everything.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "scripts" / "revised_ratings.json"
OUT = ROOT / "scripts" / "rating_diff.md"

# (ticker, dim, new_val, rationale)
# Only proposing changes where thesis shift + price action both point same way.
HAND_PA = {
    # AI silicon — inference / agentic shift now meaningfully priced
    "NVDA":   ("R", "1Y +67% from already-priced level; inference share + agentic narrative now in multiple"),
    "AMD":    ("A", "1Y +269%, EV/EBITDA 92x — the inference TCO + agentic thesis is no longer alpha"),
    "AVGO":   ("R", "Custom ASIC pipeline for hyperscalers + Tomahawk + VMware fully priced"),
    "MRVL":   ("R", "1Y +172%, ASIC inflection now priced"),
    "GOOGL":  ("R", "TPU + agentic search rerate priced; Fwd 27x, 1Y +143%"),
    "META":   ("A", "MTIA + Llama agentic optionality remains; multiple compressed from R level"),
    # Memory / storage — agentic memory thesis materialized
    "MU":     ("R", "HBM cycle peak + agent KV-cache thesis already in stock"),
    "000660.KS": ("R", "1Y +812%; agentic memory + HBM4 fully priced"),
    "WDC":    ("R", "1Y +873%; HDD agentic storage thesis is now consensus"),
    "STX":    ("R", "1Y +650%; nearline + HAMR + agentic narrative consensus"),
    "SNDK":   ("A", "NAND rerate underway; agentic context demand partially recognized"),
    # Networking — east-west bandwidth scaling
    "ANET":   ("R", "AI switching priced (EV/Sales 17x, EV/EBITDA 39x)"),
    "CIEN":   ("R", "1Y +595%, EV/EBITDA 138x — DC interconnect rerate fully reflected"),
    "COHR":   ("R", "1Y +385%; optical transceivers + SiC priced"),
    "LITE":   ("R", "1Y +1148%; transceiver ramp consensus"),
    "ALAB":   ("R", "Post-IPO + CXL retimer narrative; agentic priced"),
    "CRDO":   ("R", "Multi-bagger; AEC for AI clusters fully priced"),
    # Semicap — agentic broadens demand to power semis + HBM tools
    "AMAT":   ("R", "1Y +152%, HBM/packaging capex rerate priced"),
    "LRCX":   ("R", "1Y +238%; HBM TSV etch thesis consensus"),
    "ONTO":   ("R", "1Y +177%; AI packaging metrology priced"),
    "MPWR":   ("R", "1Y +120%, EV/Sales 25x — power semis for inference priced"),
    "RMBS":   ("R", "1Y +124%; HBM/CXL interface IP priced"),
    # Packaging — CoWoS + HBM advanced packaging is the agentic gating factor
    "TSM":    ("R", "CoWoS + N2 + agentic-driven capacity demand priced; Fwd not stretched but A-bag in stock"),
    "ASX":    ("R", "1Y +245%; OSAT rerate"),
    "AMKR":   ("R", "1Y +257%; advanced packaging consensus"),
    "BESI":   ("R", "Hybrid bonding multiple stretched"),
    "6146.JP": ("R", "Disco; 1Y +83%, EV/Sales 15x — dicing/grinding rerate priced"),
    "6920.JP": ("R", "Lasertec; 1Y +155%, EV/Sales 13x — EUV mask inspection priced"),
    "522.HK":  ("R", "ASMPT; 1Y +207%; TCB/hybrid bonding rerate"),
    "042700.KS": ("R", "Hanmi; was already R — keep"),
    # Substrates
    "4062.JP":  ("R", "Ibiden; 1Y +516% — ABF substrate for NVDA AI silicon now priced"),
    # EUV consumables / mask blanks
    "7741.JP":  ("R", "Hoya; 1Y +58%, Fwd 41x — EUV mask blank priced"),
    "4186.JP":  ("R", "TOK; 1Y +206% — EUV photoresist priced"),
    # T3 packaging materials — late to recognize but now rerated
    "4203.JP":  ("R", "Sumitomo Bakelite; 1Y +89% — EMC priced for HBM"),
    "4004.JP":  ("R", "Resonac; 1Y +493% — multi-bottleneck rerate"),
    # Foundry trailing-edge — keep
    "GFS":      None,
    "UMC":      None,
}

HAND_PP = {
    # NVDA Jetson Thor / Cosmos — agentic awareness has bumped pp recognition
    "NVDA":    ("R", "Robotics/Jetson narrative now widely held; pp priced for upside"),
    # Meta smart-glasses + reality labs — Ray-Ban Meta success is a real signal
    "META":    ("A", "Smart glasses traction + AI wearables; multiple compressed leaves room"),
    # Sony image sensors — physical AI thesis quietly recognized
    "6758.JP": ("A", "Sony image sensors for robotics/AR partially recognized; not stretched"),
    # Hand: pp stays mostly S for non-robotics names — no broad revision
    # Robot OEMs — most haven't moved much; keep G unless rerated
}


def main():
    d = json.loads(DATA.read_text(encoding="utf-8"))
    pc_diffs = d["diffs"]
    cos = d["companies"]
    results = d["results"]

    # Index by ticker
    by_t = {c["t"]: c for c in cos}
    pc_by_t = {x["t"]: x for x in pc_diffs}

    # Build pa/pp diffs from hand-pass
    pa_diffs, pp_diffs = [], []
    for t, override in HAND_PA.items():
        if override is None or t not in by_t:
            continue
        co = by_t[t]
        new_val, rationale = override
        if co["pa"] == new_val:
            continue
        q = results.get(t, {})
        pa_diffs.append({
            "t": t, "n": co["n"], "l": co["l"], "tr": co["tr"], "mc": co["mc"],
            "old": co["pa"], "new": new_val, "rationale": rationale,
            "y1": (q.get("returns") or {}).get("y1"),
            "peFwd": q.get("peFwd"), "evSales": q.get("evSales"), "evEbitda": q.get("evEbitda"),
        })
    for t, override in HAND_PP.items():
        if override is None or t not in by_t: continue
        co = by_t[t]
        new_val, rationale = override
        if co["pp"] == new_val: continue
        q = results.get(t, {})
        pp_diffs.append({
            "t": t, "n": co["n"], "l": co["l"], "tr": co["tr"], "mc": co["mc"],
            "old": co["pp"], "new": new_val, "rationale": rationale,
            "y1": (q.get("returns") or {}).get("y1"),
            "peFwd": q.get("peFwd"), "evSales": q.get("evSales"), "evEbitda": q.get("evEbitda"),
        })

    # Sort by mcap
    pc_diffs.sort(key=lambda x: -x["mc"])
    pa_diffs.sort(key=lambda x: -x["mc"])
    pp_diffs.sort(key=lambda x: -x["mc"])

    # Persist combined for next step
    out_combined = ROOT / "scripts" / "all_revisions.json"
    out_combined.write_text(json.dumps({
        "pc_diffs": pc_diffs,
        "pa_diffs": pa_diffs,
        "pp_diffs": pp_diffs,
    }, indent=2, default=str), encoding="utf-8")

    # Write markdown
    def fmt(v, d=1):
        if v is None: return "—"
        try: return f"{v:.{d}f}"
        except: return str(v)

    md = []
    md.append("# Rating revision — full diff (pc rule-based + pa/pp hand pass)\n")
    md.append(f"- pc changes: **{len(pc_diffs)}** (rule-based across all 225 names)")
    md.append(f"- pa changes: **{len(pa_diffs)}** (hand pass, Tier 1 + select Tier 2)")
    md.append(f"- pp changes: **{len(pp_diffs)}** (hand pass, top names only)")
    md.append("\nLegend: **G** = alpha (not priced in) · **A** = partly priced · **R** = fully priced · S/P unchanged.\n")

    # pc: group by direction
    from collections import defaultdict
    by_dir = defaultdict(list)
    for x in pc_diffs:
        by_dir[f"{x['old_pc']}->{x['new_pc']}"].append(x)
    for k in by_dir: by_dir[k].sort(key=lambda x: -x['mc'])

    md.append("## pc — Current (training/today) dimension\n")
    md.append("Rule: score-weighted across 1Y return, Fwd P/E, EV/Sales, EV/EBITDA. 1Y >200% forces R; 1Y >100% blocks G.\n")
    section_order = [("A->R", "Got more priced in (likely correct on multi-baggers)"),
                     ("G->R", "From alpha to priced in (big rerate flagged)"),
                     ("A->G", "Multiple compressed, room to re-rate (defensible but selective)"),
                     ("G->A", "Partial recognition emerged"),
                     ("R->A", "Some unwinding of priced-in tag"),
                     ("R->G", "Major pullback / disappointed name")]
    for k, label in section_order:
        items = by_dir.get(k, [])
        if not items: continue
        md.append(f"### {k}  ({len(items)} names) — {label}\n")
        md.append("| Ticker | Name | T | Layer | mcap$B | 1Y % | Fwd P/E | EV/Sales | EV/EBITDA |")
        md.append("|---|---|:-:|---|---:|---:|---:|---:|---:|")
        for x in items:
            md.append(f"| {x['t']} | {x['n']} | {x['tr']} | {x['l']} | {x['mc']:.1f} | {fmt(x['y1'],0)} | {fmt(x['peFwd'])} | {fmt(x['evSales'])} | {fmt(x['evEbitda'])} |")
        md.append("")

    md.append("\n## pa — Agentic (2026-28) dimension — hand pass\n")
    md.append("Limited to names where the thesis is empirically anchored and price has confirmed.\n")
    md.append("| Ticker | Name | T | Layer | mcap$B | old | new | 1Y % | Rationale |")
    md.append("|---|---|:-:|---|---:|:-:|:-:|---:|---|")
    for x in pa_diffs:
        md.append(f"| {x['t']} | {x['n']} | {x['tr']} | {x['l']} | {x['mc']:.1f} | {x['old']} | **{x['new']}** | {fmt(x['y1'],0)} | {x['rationale']} |")

    md.append("\n## pp — Physical AI (2027-32) dimension — hand pass\n")
    md.append("Most names already S (not bottleneck for physical AI); only a handful flip.\n")
    md.append("| Ticker | Name | T | Layer | mcap$B | old | new | 1Y % | Rationale |")
    md.append("|---|---|:-:|---|---:|:-:|:-:|---:|---|")
    for x in pp_diffs:
        md.append(f"| {x['t']} | {x['n']} | {x['tr']} | {x['l']} | {x['mc']:.1f} | {x['old']} | **{x['new']}** | {fmt(x['y1'],0)} | {x['rationale']} |")

    OUT.write_text("\n".join(md), encoding="utf-8")
    print(f"Wrote {OUT}")
    print(f"pc changes: {len(pc_diffs)},  pa changes: {len(pa_diffs)},  pp changes: {len(pp_diffs)}")


if __name__ == "__main__":
    main()
