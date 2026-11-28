"""Render the GLP-1 short screen as a single self-contained Tailwind-styled HTML page.

Source-of-truth data is in COMPANIES below. Edit ratings here and re-run.
Output: docs/glp1/glp1-short-screen.html
"""
import html as _html
import os

OUT_PATH = os.path.join(os.path.dirname(__file__), 'glp1-short-screen.html')

STACKS = {
    "1": ("Direct Consumption Demand Destruction",
          "GLP-1 users eat ~10% fewer calories and drink less alcohol. Packaged food, snacks, sugary drinks, alcohol, restaurants.",
          "text-purple-400", "border-purple-500/30"),
    "2": ("Comorbidity & Medical Device Destruction",
          "Markets that scale with obesity prevalence: diabetes, sleep apnea, dialysis, joint replacement.",
          "text-teal-400", "border-teal-500/30"),
    "3": ("Competing Therapeutics & TAM Compression",
          "Drugs whose addressable market shrinks as GLP-1 dominates the obesity/diabetes axis.",
          "text-amber-400", "border-amber-500/30"),
}

LAYERS = {
    "1A": ("Packaged Food & Snacks", "1"),
    "1B": ("Beverages — Non-Alcoholic", "1"),
    "1C": ("Alcohol", "1"),
    "1D": ("Restaurants — QSR & Full-Service", "1"),
    "1E": ("Plus-Size / Format-Specific", "1"),
    "2A": ("Sleep Apnea", "2"),
    "2B": ("Bariatric & Weight Management", "2"),
    "2C": ("Dialysis (long-tail)", "2"),
    "2D": ("Orthopedics — flagged as anti-shorts", "2"),
    "2E": ("CGM & Insulin — mixed (mostly anti-shorts)", "2"),
    "3A": ("SGLT2 Inhibitors", "3"),
    "3B": ("NASH/MASH — TAM compression", "3"),
    "3C": ("Older Anti-Diabetics", "3"),
}

# (ticker, name, layer, impact, thesis, impact_priced, note)
COMPANIES = [
    # 1A
    ("HSY", "Hershey", "1A", "B", "R", "A", "Chocolate/candy; down >35% on GLP-1 + cocoa squeeze. Multi causes overlap — impact-priced partial because forward EPS still embeds pre-GLP-1 volume run-rate."),
    ("TR", "Tootsie Roll", "1A", "B", "G", "G", "Pure candy micro-cap; under-followed. Tight float skews short cost. HIGHEST-CONVICTION differentiated short candidate."),
    ("KHC", "Kraft Heinz", "1A", "T", "R", "A", "Processed food/condiments. Down ~30%. Mgmt says no impact yet; sell-side numbers haven't bottomed."),
    ("MDLZ", "Mondelez", "1A", "T", "A", "A", "Oreo + Cadbury; sweets-heavy. Cocoa + GLP-1 stack."),
    ("GIS", "General Mills", "1A", "T", "A", "A", "Cereal + snacks; pet food provides partial offset."),
    ("K", "Kellanova", "1A", "T", "A", "A", "Snacks-spinoff of Kellogg; cereal pure-play."),
    ("HRL", "Hormel", "1A", "N", "A", "A", "Meat protein — may BENEFIT from protein-seeking diets."),
    ("CPB", "Campbell Soup", "1A", "T", "A", "A", "Snacks (Goldfish, Snyder's) + soup."),
    ("CAG", "Conagra", "1A", "T", "A", "A", "Frozen + snacks."),
    ("LW", "Lamb Weston", "1A", "T", "R", "R", "French fries (restaurant pull-through). Down 50% on multiple factors; PRICED TRAP."),
    ("SJM", "J.M. Smucker", "1A", "T", "A", "A", "Hostess Twinkies + Jif + Uncrustables. Acquired Hostess at peak."),
    ("POST", "Post Holdings", "1A", "T", "A", "A", "Cereal + Weetabix + eggs."),
    ("INGR", "Ingredion", "1A", "T", "G", "G", "High-fructose corn syrup + sweeteners. Under-discussed angle. DIFFERENTIATED SHORT."),
    ("IFF", "International Flavors & Fragrances", "1A", "T", "A", "A", "Flavor systems for processed food."),
    ("DAR", "Darling Ingredients", "1A", "T", "A", "G", "Rendering / animal fats. Long-tail short on protein-supply demand if meat consumption falls."),
    # 1B
    ("KO", "Coca-Cola", "1B", "T", "R", "R", "The crowded short. Mgmt neutralized narrative; numbers haircut. PRICED TRAP."),
    ("PEP", "PepsiCo", "1B", "T", "R", "A", "Frito-Lay snacks bigger exposure than sodas; Frito has held up."),
    ("MNST", "Monster Beverage", "1B", "N", "A", "A", "Energy drinks — GLP-1 users still need energy; may benefit."),
    ("KDP", "Keurig Dr Pepper", "1B", "T", "A", "A", "Coffee neutral; sodas at risk."),
    ("CELH", "Celsius Holdings", "1B", "N", "S", "S", "Zero-cal energy — beneficiary."),
    ("COKE", "Coca-Cola Consolidated", "1B", "T", "A", "A", "Bottler; tracks KO."),
    # 1C
    ("STZ", "Constellation Brands", "1C", "T", "R", "A", "Modelo beer + wine. Down ~25%."),
    ("BUD", "Anheuser-Busch InBev", "1C", "T", "A", "A", "Global beer; Bud Light recovery is separate issue."),
    ("TAP", "Molson Coors", "1C", "T", "A", "A", "US beer."),
    ("DEO", "Diageo", "1C", "T", "R", "A", "Spirits. Down significantly."),
    ("BF.B", "Brown-Forman", "1C", "T", "R", "R", "Jack Daniel's. Down ~40%; PRICED."),
    ("SAM", "Boston Beer", "1C", "T", "A", "A", "Truly hard seltzer rolling over independently."),
    # 1D
    ("MCD", "McDonald's", "1D", "T", "R", "A", "Sentiment loud; low-income consumer weak separately."),
    ("YUM", "Yum Brands", "1D", "T", "A", "A", "Taco Bell holding up; KFC + Pizza Hut at risk."),
    ("CMG", "Chipotle", "1D", "N", "S", "S", "Higher-quality protein-forward; less narrative."),
    ("WEN", "Wendy's", "1D", "T", "A", "A", ""),
    ("DPZ", "Domino's", "1D", "T", "A", "A", "Pizza."),
    ("PZZA", "Papa John's", "1D", "T", "A", "A", ""),
    ("SHAK", "Shake Shack", "1D", "T", "S", "S", "Premium positioning offsets."),
    ("TXRH", "Texas Roadhouse", "1D", "T", "S", "S", "Steakhouse — beef may benefit; portions are huge but value mix."),
    ("CAKE", "Cheesecake Factory", "1D", "B", "A", "G", "Massive portion-size full-service. Calorie-bomb format directly hit. HIGH-CONVICTION."),
    ("EAT", "Brinker / Chili's", "1D", "T", "A", "A", ""),
    ("DRI", "Darden", "1D", "T", "A", "A", "Olive Garden unlimited breadsticks."),
    ("BLMN", "Bloomin' / Outback", "1D", "T", "A", "A", "Steakhouses + Carrabba's."),
    ("BJRI", "BJ's Restaurants", "1D", "T", "A", "A", "Brewhouse format."),
    ("DENN", "Denny's", "1D", "B", "A", "G", "All-day breakfast / pancake-heavy. HIGH-CONVICTION."),
    ("WING", "Wingstop", "1D", "T", "A", "A", "Wings + fries; multi-bagged so de-rate risk is structural."),
    ("QSR", "Restaurant Brands Intl", "1D", "T", "A", "A", "Burger King + Tim Hortons + Popeyes."),
    ("JACK", "Jack in the Box", "1D", "T", "A", "A", ""),
    ("SBUX", "Starbucks", "1D", "N", "A", "A", "Coffee OK; Frappuccinos at risk."),
    ("DNUT", "Krispy Kreme", "1D", "B", "R", "A", "Donuts. Down >70%; high impact + partial discount. Borderline priced."),
    # 1E
    ("TOO", "Torrid", "1E", "B", "R", "R", "Plus-size women's apparel. Down ~80%. Priced; may be a LONG."),
    ("CCL", "Carnival Cruise", "1E", "N", "S", "S", "Cruise eaters might eat less, offset by recovered demand."),
    # 2A
    ("RMD", "ResMed", "2A", "B", "R", "R", "CPAP. Down hard 2023; mgmt extensively neutralized. LONG candidate, not short."),
    ("INSP", "Inspire Medical Systems", "2A", "B", "R", "A", "Implant for sleep apnea — high-impact but small TAM, concentrated risk."),
    ("PHG", "Philips", "2A", "S", "S", "S", "Already exited Respironics via recall."),
    # 2B
    ("MDT", "Medtronic — gastric bands", "2B", "T", "A", "A", "Gastric bands declining for a decade; mostly priced."),
    ("ISRG", "Intuitive Surgical", "2B", "N", "S", "S", "Bariatric small portion of platform."),
    ("JNJ", "JNJ Ethicon bariatric", "2B", "N", "S", "S", "Small share of JNJ."),
    ("WTW", "WW International / Sequence", "2B", "B", "R", "R", "Pivoted to Sequence telehealth GLP-1. Stock distressed; PRICED."),
    ("USNA", "USANA Health Sciences", "2B", "T", "A", "G", "Weight loss + nutrition MLM. Under-followed."),
    ("MED", "Medifast", "2B", "B", "R", "A", "OPTAVIA meal-replacement; revenue collapsed. Down ~95%. Possibly priced."),
    ("HLF", "Herbalife", "2B", "T", "A", "A", "Weight management nutrition MLM."),
    # 2C
    ("DVA", "DaVita", "2C", "T", "A", "G", "Diabetic nephropathy is the main driver. 10–20y horizon — sell-side hasn't haircut. LONG-TAIL DIFFERENTIATED SHORT."),
    ("FMS", "Fresenius Medical Care", "2C", "T", "A", "G", "Same dynamic; even less covered in US."),
    ("BAX", "Baxter", "2C", "N", "S", "S", "Dialysis products smaller piece."),
    # 2D
    ("ZBH", "Zimmer Biomet", "2D", "T", "A", "R", "Joint replacement. Grew with GLP-1 in '24 — patients who couldn't get cleared can now. Likely LONG."),
    ("SYK", "Stryker", "2D", "T", "A", "R", "Mako robot. Same dynamic. Likely LONG."),
    ("SNN", "Smith & Nephew", "2D", "T", "A", "A", "UK-listed; similar story."),
    # 2E
    ("DXCM", "Dexcom", "2E", "N", "R", "R", "CGM usage HIGH among GLP-1 patients. Punished as a 'GLP-1 loser' — actually a beneficiary. LONG candidate."),
    ("ABT", "Abbott (FreeStyle Libre)", "2E", "N", "A", "R", "Same dynamic; less concentrated."),
    ("TNDM", "Tandem Diabetes", "2E", "B", "R", "A", "Type 2 insulin pump — direct displacement risk."),
    ("PODD", "Insulet (Omnipod)", "2E", "T", "A", "A", "Less Type 2 mix than TNDM; Type 1 anchor intact."),
    # 3A
    ("AZN", "AstraZeneca (Farxiga)", "3A", "T", "A", "A", "Some share loss to GLP-1; combo prescribing offsets."),
    # 3B
    ("MDGL", "Madrigal Pharmaceuticals", "3B", "B", "A", "G", "Rezdiffra first-approved NASH drug; if GLP-1 reverses upstream NASH, TAM shrinks. DIFFERENTIATED SHORT."),
    ("AKRO", "Akero Therapeutics", "3B", "T", "A", "G", "EFX (efruxifermin)."),
    ("ETNB", "89bio", "3B", "T", "A", "G", "Pegozafermin NASH."),
    ("VKTX", "Viking Therapeutics", "3B", "S", "S", "S", "Has own GLP-1 candidate VK2735 — beneficiary."),
    # 3C
    ("MNKD", "MannKind (Afrezza)", "3C", "T", "A", "A", "Inhaled insulin — Type 2 leakage."),
    ("BHC", "Bausch Health", "3C", "N", "A", "A", "Mostly separate distress story; GLP-1 marginal."),
]

DIFFERENTIATED = ["TR", "INGR", "CAKE", "DENN", "DAR", "DVA", "FMS", "USNA", "MDGL", "AKRO", "ETNB"]
ANTI_SHORTS = ["RMD", "DXCM", "ABT", "ZBH", "SYK", "KO", "MCD", "TOO", "MED", "WTW", "LW", "BF.B"]

IMPACT_META = {
    "B": ("Bottleneck", "rose"),
    "T": ("Tight", "amber"),
    "N": ("Normal", "emerald"),
    "S": ("Soft", "slate"),
}
PRICED_META = {
    "G": ("Alpha", "emerald", "🟢"),
    "A": ("Partial", "amber", "🟡"),
    "R": ("Priced", "rose", "🔴"),
    "S": ("N/A", "slate", "⚪"),
}


def chip(code, meta_table):
    if code not in meta_table:
        return f'<span class="text-slate-600">—</span>'
    label, color, *rest = meta_table[code]
    return (f'<span class="inline-flex items-center justify-center min-w-[58px] px-2 py-0.5 rounded text-[10px] font-mono '
            f'bg-{color}-500/15 text-{color}-400 border border-{color}-500/40">{label}</span>')


def stack_section(stack_id):
    stack_name, stack_desc, color_text, color_border = STACKS[stack_id]
    layer_ids = [l for l in LAYERS if LAYERS[l][1] == stack_id]

    parts = [f'<section class="mb-8">']
    parts.append(f'<div class="flex items-baseline gap-3 pb-2 border-b {color_border} mb-4">')
    parts.append(f'  <h2 class="text-lg font-bold {color_text}">Stack {stack_id}: {_html.escape(stack_name)}</h2>')
    parts.append(f'</div>')
    parts.append(f'<p class="text-xs text-slate-400 mb-4 max-w-3xl">{_html.escape(stack_desc)}</p>')

    for lid in layer_ids:
        rows = [c for c in COMPANIES if c[2] == lid]
        if not rows:
            continue
        layer_name = LAYERS[lid][0]
        parts.append(f'<div class="mb-5">')
        parts.append(f'  <h3 class="text-sm font-semibold text-slate-300 mb-2">{lid} — {_html.escape(layer_name)}</h3>')
        parts.append(f'  <div class="bg-slate-900/40 border border-slate-800 rounded-md overflow-hidden">')
        parts.append('  <table class="w-full text-xs">')
        parts.append('    <thead class="bg-slate-800/40 text-[10px] uppercase tracking-wider text-slate-500">')
        parts.append('      <tr>')
        parts.append('        <th class="px-3 py-2 text-left w-20">Ticker</th>')
        parts.append('        <th class="px-3 py-2 text-left">Name</th>')
        parts.append('        <th class="px-2 py-2 text-center w-24">Impact</th>')
        parts.append('        <th class="px-2 py-2 text-center w-24">Thesis</th>')
        parts.append('        <th class="px-2 py-2 text-center w-24">Impact priced</th>')
        parts.append('        <th class="px-3 py-2 text-left">Note</th>')
        parts.append('      </tr>')
        parts.append('    </thead>')
        parts.append('    <tbody class="divide-y divide-slate-800/60">')
        for ticker, name, _, imp, thesis, ip, note in rows:
            is_diff = ticker in DIFFERENTIATED
            is_anti = ticker in ANTI_SHORTS
            row_class = "hover:bg-slate-800/30"
            if is_diff:
                row_class += " bg-emerald-500/5"
            elif is_anti:
                row_class += " bg-rose-500/5"
            parts.append(f'      <tr class="{row_class}">')
            parts.append(f'        <td class="px-3 py-2 font-mono font-semibold text-slate-100">{_html.escape(ticker)}</td>')
            parts.append(f'        <td class="px-3 py-2 text-slate-200">{_html.escape(name)}</td>')
            parts.append(f'        <td class="px-2 py-2 text-center">{chip(imp, IMPACT_META)}</td>')
            parts.append(f'        <td class="px-2 py-2 text-center">{chip(thesis, PRICED_META)}</td>')
            parts.append(f'        <td class="px-2 py-2 text-center">{chip(ip, PRICED_META)}</td>')
            parts.append(f'        <td class="px-3 py-2 text-[11px] text-slate-400">{_html.escape(note)}</td>')
            parts.append('      </tr>')
        parts.append('    </tbody>')
        parts.append('  </table>')
        parts.append('  </div>')
        parts.append('</div>')

    parts.append('</section>')
    return '\n'.join(parts)


def stats():
    n = len(COMPANIES)
    b = sum(1 for c in COMPANIES if c[3] == "B")
    t = sum(1 for c in COMPANIES if c[3] == "T")
    g_thesis = sum(1 for c in COMPANIES if c[4] == "G")
    g_impact = sum(1 for c in COMPANIES if c[5] == "G")
    return n, b, t, g_thesis, g_impact


def main():
    n, b, t, g_thesis, g_impact = stats()
    stat_tiles = [
        ("Total names",            str(n),         "slate"),
        ("🔴 Bottleneck-impact",   str(b),         "rose"),
        ("🟠 Tight-impact",        str(t),         "amber"),
        ("🟢 Thesis-alpha",        str(g_thesis),  "emerald"),
        ("🟢 Impact-priced alpha", str(g_impact),  "emerald"),
    ]

    tile_html = ""
    for label, val, color in stat_tiles:
        tile_html += f'''<div class="bg-{color}-500/10 border border-{color}-500/30 rounded-md px-3 py-2">
          <div class="text-[10px] uppercase tracking-wide text-{color}-400">{label}</div>
          <div class="text-lg font-bold text-{color}-300">{val}</div>
        </div>'''

    diff_list = "\n".join(
        f'<li><span class="font-mono font-semibold text-emerald-300">{t}</span> — {next((c[1] for c in COMPANIES if c[0]==t), "")}</li>'
        for t in DIFFERENTIATED
    )
    anti_list = "\n".join(
        f'<li><span class="font-mono font-semibold text-rose-300">{t}</span> — {next((c[1] for c in COMPANIES if c[0]==t), "")}</li>'
        for t in ANTI_SHORTS
    )

    sections = "\n".join(stack_section(s) for s in STACKS)

    html_doc = f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>GLP-1 Short Screen — Draft v1 2026-05-18</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <style>
    body {{ margin: 0; background: #020617; color: #f1f5f9; font-family: system-ui, -apple-system, sans-serif; }}
  </style>
</head>
<body class="min-h-screen bg-slate-950 text-slate-100">

<div class="max-w-[1400px] mx-auto px-6 py-6">
  <!-- HEADER -->
  <div class="border-b border-slate-800 pb-4 mb-6">
    <div class="text-[10px] uppercase tracking-widest text-emerald-400 mb-1">GLP-1 Short Screen · Draft v1 · 2026-05-18</div>
    <h1 class="text-2xl font-bold tracking-tight">Short ideas: companies negatively impacted by GLP-1 mass adoption</h1>
    <p class="text-sm text-slate-400 mt-2 max-w-3xl">
      Alpha = real impact × multiple still reflects pre-GLP-1 baseline. Crowded shorts (KO, MCD, RMD)
      already trade at a discount; differentiated shorts are one layer deeper — specific ingredient
      suppliers, comorbidity long-tails, NASH TAM compression.
    </p>
  </div>

  <!-- STATS -->
  <div class="grid grid-cols-2 md:grid-cols-5 gap-2 mb-6">
    {tile_html}
  </div>

  <!-- RATING LEGENDS -->
  <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
    <div class="bg-slate-900/40 border border-slate-800 rounded-md p-3">
      <div class="text-[10px] uppercase tracking-wide text-slate-500 mb-2">Impact severity (5-year structural revenue/EPS hit)</div>
      <div class="flex flex-wrap gap-2 text-[10px]">
        <span class="px-2 py-0.5 rounded font-mono bg-rose-500/15 text-rose-400 border border-rose-500/40">Bottleneck</span>
        <span class="text-slate-400">&gt;20% revenue at risk</span>
        <span class="ml-2 px-2 py-0.5 rounded font-mono bg-amber-500/15 text-amber-400 border border-amber-500/40">Tight</span>
        <span class="text-slate-400">5-20% at risk</span>
        <span class="ml-2 px-2 py-0.5 rounded font-mono bg-emerald-500/15 text-emerald-400 border border-emerald-500/40">Normal</span>
        <span class="text-slate-400">modest exposure</span>
        <span class="ml-2 px-2 py-0.5 rounded font-mono bg-slate-500/15 text-slate-400 border border-slate-500/40">Soft</span>
        <span class="text-slate-400">insulated</span>
      </div>
    </div>
    <div class="bg-slate-900/40 border border-slate-800 rounded-md p-3">
      <div class="text-[10px] uppercase tracking-wide text-slate-500 mb-2">Priced-in (thesis / impact-magnitude)</div>
      <div class="flex flex-wrap gap-2 text-[10px]">
        <span class="px-2 py-0.5 rounded font-mono bg-emerald-500/15 text-emerald-400 border border-emerald-500/40">🟢 Alpha</span>
        <span class="text-slate-400">not priced</span>
        <span class="ml-2 px-2 py-0.5 rounded font-mono bg-amber-500/15 text-amber-400 border border-amber-500/40">🟡 Partial</span>
        <span class="text-slate-400">some haircut</span>
        <span class="ml-2 px-2 py-0.5 rounded font-mono bg-rose-500/15 text-rose-400 border border-rose-500/40">🔴 Priced</span>
        <span class="text-slate-400">consensus / multi-compressed</span>
        <span class="ml-2 px-2 py-0.5 rounded font-mono bg-slate-500/15 text-slate-400 border border-slate-500/40">⚪ N/A</span>
        <span class="text-slate-400">not a meaningful GLP-1 short</span>
      </div>
    </div>
  </div>

  <!-- HIGHLIGHTS -->
  <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-8">
    <div class="bg-emerald-500/5 border border-emerald-500/40 rounded-md p-4">
      <div class="text-emerald-400 font-semibold text-sm mb-2">🟢 Differentiated short candidates</div>
      <div class="text-[11px] text-slate-400 mb-3">Real impact × at least one Alpha rating. Highlighted in green throughout.</div>
      <ul class="text-[12px] space-y-1 list-disc pl-5 text-slate-200">
        {diff_list}
      </ul>
    </div>
    <div class="bg-rose-500/5 border border-rose-500/40 rounded-md p-4">
      <div class="text-rose-400 font-semibold text-sm mb-2">🔴 Anti-shorts (look obvious but priced/beneficiary)</div>
      <div class="text-[11px] text-slate-400 mb-3">Avoid as shorts — multiple over-discounts, mgmt has neutralized narrative, or actually benefit. Highlighted in red.</div>
      <ul class="text-[12px] space-y-1 list-disc pl-5 text-slate-200">
        {anti_list}
      </ul>
    </div>
  </div>

  <!-- STACKS -->
  {sections}

  <!-- METHODOLOGY -->
  <div class="bg-slate-900/40 border border-slate-800 rounded-md p-4 mt-8 text-[11px] text-slate-400">
    <div class="text-slate-300 font-semibold mb-2">Methodology caveats</div>
    <ul class="list-disc pl-5 space-y-1">
      <li>Ratings are analyst snapshot, not algorithmic. Edit freely in <span class="font-mono">build_screen_html.py</span> and re-render.</li>
      <li>Crowded-short check: high <span class="font-mono">impact</span> + <span class="font-mono">thesis R</span> + <span class="font-mono">impact-priced R</span> = priced trap.</li>
      <li>Watch for negative-correlation surprises (ZBH/SYK joint replacement grew BECAUSE of GLP-1 cleared patients).</li>
      <li>Time horizon: ratings reflect 5y impact. Near-term volatility may diverge.</li>
      <li>Drafted from <span class="font-mono">reference_glp1_short_playbook.md</span>. Companion markdown at <span class="font-mono">docs/glp1/glp1-short-screen.md</span>.</li>
    </ul>
  </div>
</div>
</body>
</html>
'''

    with open(OUT_PATH, 'w', encoding='utf-8') as f:
        f.write(html_doc)
    print(f'Wrote {OUT_PATH} ({os.path.getsize(OUT_PATH)/1024:.1f} KB · {len(COMPANIES)} names)')


if __name__ == '__main__':
    main()
