# Short / Long Thesis Vetting — fundamental-investor discipline

**When to use:** any time a model produces a below-/above-consensus result and you're tempted to call it a SHORT or a LONG — or when screening/sizing a directional bet. This is the discipline that turns "my model is below cons" into a defensible, sourced, second-order-checked trade thesis (or honestly kills it). Codifies the `feedback_base_case_consensus_anchor` rule and the `diagnostic_claim_gate.py` BASE=CONS gate.

Origin: VC (Visteon) memory-squeeze short, 2026-06-26 — Sid drove the vetting that turned a sloppy "below cons → short" into a sourced, second-order thesis. The same loop applies to every name.

---

## Rule 0 — A divergence is NOT a thesis

`Below cons` (or above) that comes from **your own assumptions or from fixing a model error is a CALIBRATION ARTIFACT** — calibrate the Base to cons and move on. To call it a short/long you need **STRONG DIFFERENTIATED EVIDENCE**: a transcript / filing / deck / mgmt-guidance / industry-expert citation backing the *direction*, AND you must have **factored M&A and structural drivers**. No citation ⇒ no thesis. (This is exactly what the Stop-hook `diagnostic_claim_gate.py` enforces — if it fires on "is a short / short setup / can't get below", you have not yet shown the citation.)

The litmus question: **"Would this divergence survive if I calibrated every line I'm unsure about to cons?"** If the only thing left below cons is the ONE line your differentiated evidence supports — that's the thesis. If lots of lines are below cons, most of it is calibration error masquerading as edge.

---

## Rule 1 — The VERDICT is the consensus-trajectory gap, NOT the DCF

**Short vs long is decided by how the model's forecast stacks against CONSENSUS in the coming years.** Materially BELOW cons (revenue / adj EBIT / adj EBITDA / adj EPS) across the forecast years, evidence-backed ⇒ **SHORT**. Materially ABOVE ⇒ **LONG**. The catalyst is **consensus REVISION** — as the company reports, cons cuts its out-year estimates toward your (lower) numbers and the stock, priced on the old trajectory, de-rates with the cuts (mirror for a long). The gap to cons in the forecast years *is* the bet.

**Do NOT use the DCF to decide short vs long.** A DCF is a **sanity check + terminal-value check** only — it is dominated by outer-year and terminal-multiple/growth assumptions and swings tens of percent on small changes, so it routinely *masks* a real short (a cheap multiple + net cash + a terminal that recovers a cyclical dip can print DCF "upside" on a name whose FY+1..FY+4 earnings are 15% below cons). Report the DCF as "sanity check: terminal value reasonable / exit multiple market-implied," never "DCF +X% so it's a long." If the DCF disagrees with the consensus-gap call, **the consensus gap governs the thesis**; the DCF cheapness is a separate risk/entry note (downside cushion vs value-trap), not the verdict. (See `feedback_thesis_is_consensus_trajectory_not_dcf` — VC 2026-06-26: a +15% DCF nearly buried a −12% to −17%-below-cons short.)

---

## The vetting loop (run in order; stop early if it fails)

### 1. Isolate the differentiated line(s)
Calibrate everything you have no edge on to cons (revenue if you have no demand view, tax, capex, WC days). What remains off-cons should be the *single* lever your evidence supports (for VC: gross margin; revenue tracked cons because Q1 rev *beat* and the backlog is organic). A thesis is one or two lines, not a whole P&L.

### 2. Source the direction EXTERNALLY — not just from the company
The company's own guidance is the WEAKEST evidence for a thesis that cuts against it (mgmt downplays risks, reaffirms, doesn't guide far out). For a **supply-chain / input-cost** thesis, the evidence lives **upstream/downstream**, not in the subject's IR deck:
- VC's memory-cost risk → **Micron / Samsung / SK Hynix** commentary + **TrendForce / IDC / Gartner** forecasts (the suppliers set the price VC pays).
- A retailer's traffic → card/foot-traffic alt-data; a chip co's demand → its customers' capex.
- Triangulate ≥2-3 independent sources (a supplier CEO + an industry research house + a sell-side channel check). One source = a data point; three aligned = a thesis.

### 3. Mind the TIME-HORIZON gap between guidance and the thesis
The most common real edge: **mgmt guides the near term (which they'll deliver) but the thesis bites in the out-years they don't guide.** VC mgmt recovered the FY26 cost bump ("neutral by Q2", reaffirmed) — so a FY26 short gets run over. The cited super-cycle peaks in **FY27**, which mgmt doesn't guide. Put the thesis where the evidence says it bites, not where the screen first noticed it. Don't fight the recoverable near-term.

### 4. Valuation context — NEVER conclude on "cheap" / "expensive" alone
"Too cheap to short" / "too expensive to long" is a lazy dismissal. Pull the actual numbers:
- **Current multiple vs the stock's OWN recent history** (not a 10-yr median inflated by regime-change years) **AND vs peers.** (VC ~5.6x fwd EV/EBITDA = mid-range auto Tier-1, *not* distressed.)
- **Net cash / leverage** — net cash is a downside cushion that weakens a short; high leverage amplifies it.
- A low multiple does NOT preclude a short: a **value trap** falls as estimates get cut (cheap × falling EPS = lower price). A high multiple does NOT preclude a long.

### 5. Price action — what is already priced?
- **YTD / 52-wk return.** A stock UP into the risk (VC +21% over 52wk) is pricing the *bull* case → the risk is **unpriced** → short setup. A stock already crashed has the bad news **priced** → short is late.
- Ask: "what narrative is the current price paying for?" The thesis works when reality breaks *that* narrative.

### 6. SECOND-ORDER thinking (the part that separates a real thesis from a screen hit)
Go past the first-order mechanic (cost up → margin down). Ask:
- **Pricing power / who's the squeezed middle?** Who in the chain *sets* price vs *takes* it? The taker with fixed output pricing is the loser. (VC: takes memory price, gives locked OEM price → squeezed.) The clean trade is often **long the price-setter / short the squeezed converter** — consider expressing it as a pair.
- **Repeated game dynamics.** Does the offsetting mechanism (cost recovery, price hikes) get EASIER or HARDER as the cycle intensifies? (VC's OEM recoveries get harder as OEMs face their own inflation → leakage widens, not narrows.)
- **Balance-sheet/inventory second effects.** Does a defensive action create a future drag? (VC stocks memory at peak cost → high-cost inventory locks into future COGS *and* drags FCF.)
- **The double-whammy (the payoff).** A short pays when **estimates fall AND the multiple de-rates together** (the bull narrative breaks). Size the downside as `Δestimates × Δmultiple`, not just the EPS cut. (A long is the mirror: estimate beats × re-rate.)
- **Substitution / relief lag.** How fast can the pressure resolve? (New auto-grade memory must *qualify* → relief is 2027+ → squeeze persists.)
- **Reflexivity / crowding / borrow.** Is it a crowded short (hard borrow, squeeze risk)? Is mgmt incentivized to defend (buyback)? (VC just authorized $800M buyback — a floor under the short.)

### 7. Factor M&A and structural drivers
Check acquisitions/divestitures over the forecast horizon before trusting the trajectory — a deal changes the revenue/margin base the model and cons are built on. (VC: only $50M tuck-ins, immaterial → no adjustment.) A divestiture can *create* a fake "decline"; an acquisition can *mask* organic weakness. Always net them out.

### 8. Only THEN frame the thesis — verdict = the consensus gap; place Base vs Bear correctly
- **The verdict is the forecast-year gap to cons** (Rule 1): materially below across FY+1..FY+4, evidence-backed ⇒ short; above ⇒ long. Quantify the gap per metric per year (`audit_va_consensus_delta`) and name the estimate-revision catalyst (which years' cons must move, and what reported event forces it).
- If the evidence makes the divergence your **MOST-LIKELY** view → it belongs in the **BASE** (the Base may sit below/above cons; that gap IS your bet). Document each off-cons annual line in `CONFIG.consensus.divergence_evidence[(metric,col)]` with the citation.
- If it's **scenario-conditional** ("if X happens") → it's **Bull/Bear**, and Base tracks cons.
- **DCF = sanity check only:** confirm the numbers aren't absurd and the terminal value is reasonable, using the **market-implied exit multiple** (per `feedback_terminal_value_high_growth`). Do NOT read the DCF %upside/downside as the verdict — it's too terminal-sensitive and will mask the consensus-gap call.

---

## Failure modes this skill exists to stop

- **Thesis-from-divergence** — calling a calibration artifact a trade. (Rule 0.)
- **"Too cheap / too expensive" dismissal** — concluding without the multiple-history + price-action. (Steps 4-5.)
- **Manufacturing the short** — reverse-engineering a Bear (lower multiple, deeper haircut) just to print downside. If you find yourself tuning assumptions until the DCF goes red, STOP — that's `feedback_no_audit_exemption_for_target_defect`. The downside must FALL OUT of cited evidence, not be dialed in.
- **Fighting the recoverable near-term** — shorting the quarter mgmt will deliver. (Step 3.)
- **First-order-only** — stopping at "cost up → margin down" without the squeezed-middle / repeated-game / double-whammy second-order. (Step 6.)
- **Trusting the subject's guidance for a thesis that cuts against it** — the evidence is upstream. (Step 2.)

---

## Worked example — VC (Visteon) memory short, 2026-06

1. **Isolate:** revenue → cons (Q1 beat, organic backlog); the differentiated line is **gross margin**.
2. **Source externally:** Micron CEO (tightness into 2027; fabs not at volume until 2027+); TrendForce (DRAM +58-63% QoQ Q2-26, hikes "well into 2027", DDR4 output → ~20% of 2025 levels, **"memory is the single largest cost pressure for autos"**, auto fulfillment **<50%**); industry (~+275-300% DRAM 2025→2027, HBM crowds out legacy at 3x wafers).
3. **Horizon gap:** mgmt recovered FY26 ("neutral by Q2", reaffirmed) → **the short is FY27**, the super-cycle peak mgmt doesn't guide.
4. **Valuation:** ~5.6x fwd EV/EBITDA (mid-range, NOT distressed), net cash ~$385M (cushion).
5. **Price action:** **+21% over 52wk** → priced for *recovery/expansion* → risk unpriced → short setup.
6. **2nd-order:** squeezed middle (price-taker in / price-giver locked out); OEM recoveries harder as the cycle bites; peak-cost inventory locks into COGS; **double-whammy** if FY27 margin *declines* (estimate cuts + de-rate of the +21% optimism); auto-qualification lag delays relief to 2027+; $800M buyback = a floor.
7. **M&A:** $50M tuck-ins only → immaterial.
8. **Frame (verdict = the consensus gap, Rule 1):** cited evidence ⇒ FY27 GM *declines* (cost peak outruns lagged/partial recovery) and stays below cons's expansion to 15.4% ⇒ **adj EBIT/NI run −12% to −17% below cons across FY27–30 (EPS −8% to −13%)** while FY26 is in-line (mgmt recovers). That sustained, evidence-backed below-cons trajectory **IS the short** — catalyst: cons cuts FY27–30 toward our numbers as the expansion fails, and the +21% stock de-rates with the cuts. **DCF was a trap here:** at the market 5.6x it printed **+15% "upside"** (cheap multiple + net cash + a terminal that recovered the cyclical dip) — which nearly buried the short until the call was put back on the consensus gap. DCF used only to confirm the terminal/multiple were sane.

**Generalize:** the loop — isolate → source upstream → mind the horizon gap → valuation/price-action *context* → second-order → M&A → **verdict on the consensus-trajectory gap (Rule 1), DCF as sanity check only** → frame Base-vs-Bear. The edge is rarely the first-order number or the DCF; it's the second-order dynamic the market hasn't priced, backed by evidence the subject's own guidance won't give you, expressed as a *durable gap to consensus in the forecast years*.
