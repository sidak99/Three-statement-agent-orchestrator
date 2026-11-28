import React, { useState, useEffect, useMemo } from 'react';
import { createRoot } from 'react-dom/client';
import { Search, RefreshCw, X, Utensils, Stethoscope, Pill, AlertTriangle, ChevronDown, ChevronRight, Star } from 'lucide-react';

// ============ LAYERS ============
// stack: dm=direct consumption, co=comorbidity, tx=competing therapeutics
const LAYERS = {
  food:         {n:"Packaged Food & Snacks",     s:"dm", o:1,  d:"Processed food, snacks, candy, sweetener supply"},
  bev:          {n:"Beverages — Non-Alcoholic",  s:"dm", o:2,  d:"Sodas, energy drinks, bottlers"},
  alc:          {n:"Alcohol",                    s:"dm", o:3,  d:"Beer, wine, spirits — meta-analysis shows ~20-30% lower alcohol use on GLP-1"},
  restaurants:  {n:"Restaurants — QSR & Full-Service", s:"dm", o:4,  d:"Calorie-heavy formats, large portions, all-you-can-eat"},
  formats:      {n:"Plus-Size / Format-Specific",s:"dm", o:5,  d:"Plus-size apparel, cruise/buffet formats"},

  sleep:        {n:"Sleep Apnea",                s:"co", o:6,  d:"★ Obesity-driven; CPAP, oral devices, implants", star:true},
  bariatric:    {n:"Bariatric & Weight Management", s:"co", o:7,  d:"Gastric bands, weight-loss MLMs, telehealth"},
  dialysis:     {n:"Dialysis (long-tail)",       s:"co", o:8,  d:"★ Diabetic nephropathy 10-20y horizon — sell-side hasn't haircut", star:true},
  ortho:        {n:"Orthopedics — anti-shorts",  s:"co", o:9,  d:"Joint replacement grew with GLP-1 in '24 — likely longs not shorts"},
  cgm:          {n:"CGM & Insulin — mixed",      s:"co", o:10, d:"CGM beneficial, insulin Type-2 displacement"},

  sglt2:        {n:"SGLT2 Inhibitors",           s:"tx", o:11, d:"Share loss to GLP-1; combo prescribing offsets"},
  nash:         {n:"NASH/MASH — TAM compression",s:"tx", o:12, d:"★ TAM shrinks if GLP-1 reverses upstream NASH", star:true},
  older_dx:     {n:"Older Anti-Diabetics",       s:"tx", o:13, d:"Inhaled insulin, generics — Type-2 leakage"},
};

// ============ COMPANIES ============
// imp = impact severity (B=Bottleneck, T=Tight, N=Normal, S=Soft)
// pt  = thesis priced-in (G=Alpha, A=Partial, R=Priced, S=N/A)
// pi  = impact-priced (same scheme)
const C = (n,t,l,imp,pt,pi,note='') => ({n,t,l,k:"public",imp,pt,pi,note});

const COMPANIES = [
  // Stack 1: Direct Consumption — Packaged Food & Snacks
  C("Hershey",                    "HSY",   "food", "B","R","G","Chocolate/candy; down >35% on GLP-1 + cocoa squeeze. Forward EPS still embeds pre-GLP-1 volume run-rate."),
  C("Tootsie Roll",               "TR",    "food", "B","G","G","Pure candy micro-cap; under-followed. Tight float; HIGHEST-CONVICTION differentiated short candidate."),
  C("Kraft Heinz",                "KHC",   "food", "T","R","R","Processed food/condiments. Down ~30%. Mgmt says no impact yet; sell-side numbers haven't bottomed."),
  C("Mondelez",                   "MDLZ",  "food", "T","A","A","Oreo + Cadbury; sweets-heavy. Cocoa + GLP-1 stack."),
  C("General Mills",              "GIS",   "food", "T","A","R","Cereal + snacks; pet food provides partial offset."),
  C("Kellanova",                  "K",     "food", "T","A","A","Snacks-spinoff of Kellogg; cereal pure-play."),
  C("Hormel",                     "HRL",   "food", "N","A","R","Meat protein — may BENEFIT from protein-seeking diets."),
  C("Campbell Soup",              "CPB",   "food", "T","A","R","Snacks (Goldfish, Snyder's) + soup."),
  C("Conagra",                    "CAG",   "food", "T","A","R","Frozen + snacks."),
  C("Lamb Weston",                "LW",    "food", "T","R","R","French fries (restaurant pull-through). Down 50%; multiple compressed — PRICED TRAP."),
  C("J.M. Smucker",               "SJM",   "food", "T","A","R","Hostess Twinkies + Jif + Uncrustables. Acquired Hostess at peak."),
  C("Post Holdings",              "POST",  "food", "T","A","R","Cereal + Weetabix + eggs."),
  C("Ingredion",                  "INGR",  "food", "T","G","A","High-fructose corn syrup + sweeteners. Under-discussed angle. DIFFERENTIATED SHORT."),
  C("International Flavors",      "IFF",   "food", "T","A","A","Flavor systems for processed food."),
  C("Darling Ingredients",        "DAR",   "food", "T","A","G","Rendering / animal fats. Long-tail short on protein demand."),

  // Beverages
  C("Coca-Cola",                  "KO",    "bev",  "T","R","G","The crowded short. Mgmt neutralized narrative; numbers haircut. PRICED TRAP."),
  C("PepsiCo",                    "PEP",   "bev",  "T","R","R","Frito-Lay snacks bigger exposure than sodas; Frito has held up."),
  C("Monster Beverage",           "MNST",  "bev",  "N","A","G","Energy drinks — GLP-1 users still need energy; may benefit."),
  C("Keurig Dr Pepper",           "KDP",   "bev",  "T","A","R","Coffee neutral; sodas at risk."),
  C("Celsius Holdings",           "CELH",  "bev",  "N","S","R","Zero-cal energy — beneficiary."),
  C("Coca-Cola Consolidated",     "COKE",  "bev",  "T","A","G","Bottler; tracks KO."),

  // Alcohol
  C("Constellation Brands",       "STZ",   "alc",  "T","R","R","Modelo beer + wine. Down ~25%."),
  C("Anheuser-Busch InBev",       "BUD",   "alc",  "T","A","G","Global beer; Bud Light recovery is separate issue."),
  C("Molson Coors",               "TAP",   "alc",  "T","A","R","US beer."),
  C("Diageo",                     "DEO",   "alc",  "T","R","R","Spirits. Down significantly."),
  C("Brown-Forman",               "BF-B",  "alc",  "T","R","A","Jack Daniel's. Down ~40%; PRICED."),
  C("Boston Beer",                "SAM",   "alc",  "T","A","R","Truly hard seltzer rolling over independently."),

  // Restaurants
  C("McDonald's",                 "MCD",   "restaurants","T","R","R","Sentiment loud; low-income consumer weak separately."),
  C("Yum Brands",                 "YUM",   "restaurants","T","A","R","Taco Bell holding up; KFC + Pizza Hut at risk."),
  C("Chipotle",                   "CMG",   "restaurants","N","S","R","Higher-quality protein-forward; less narrative."),
  C("Wendy's",                    "WEN",   "restaurants","T","A","R","QSR mid-tier."),
  C("Domino's",                   "DPZ",   "restaurants","T","A","R","Pizza."),
  C("Papa John's",                "PZZA",  "restaurants","T","A","R","Pizza #2."),
  C("Shake Shack",                "SHAK",  "restaurants","T","S","R","Premium positioning offsets."),
  C("Texas Roadhouse",            "TXRH",  "restaurants","T","S","G","Steakhouse — beef may benefit; portions huge but value mix."),
  C("Cheesecake Factory",         "CAKE",  "restaurants","B","A","G","Massive portion-size full-service. Calorie-bomb format directly hit. HIGH-CONVICTION."),
  C("Brinker / Chili's",          "EAT",   "restaurants","T","A","G","Casual dining."),
  C("Darden",                     "DRI",   "restaurants","T","A","G","Olive Garden unlimited breadsticks."),
  C("Bloomin' / Outback",         "BLMN",  "restaurants","T","A","R","Steakhouses + Carrabba's."),
  C("BJ's Restaurants",           "BJRI",  "restaurants","T","A","G","Brewhouse format."),
  C("Denny's",                    "DENN",  "restaurants","B","A","G","All-day breakfast / pancake-heavy. HIGH-CONVICTION."),
  C("Wingstop",                   "WING",  "restaurants","T","A","R","Wings + fries; multi-bagged so de-rate risk structural."),
  C("Restaurant Brands Intl",     "QSR",   "restaurants","T","A","G","Burger King + Tim Hortons + Popeyes."),
  C("Jack in the Box",            "JACK",  "restaurants","T","A","R","QSR."),
  C("Starbucks",                  "SBUX",  "restaurants","N","A","G","Coffee OK; Frappuccinos at risk."),
  C("Krispy Kreme",               "DNUT",  "restaurants","B","R","R","Donuts. Down >70%; high impact + partial discount. Borderline priced."),

  // Plus-size / formats
  C("Torrid",                     "CURV",  "formats","B","R","R","Plus-size women's apparel. Down ~80%. Priced; may be a LONG."),
  C("Carnival Cruise",            "CCL",   "formats","N","S","G","Cruise eaters might eat less, offset by recovered demand."),

  // Stack 2: Comorbidity — Sleep
  C("ResMed",                     "RMD",   "sleep","B","R","R","CPAP. Down hard 2023; mgmt extensively neutralized. LONG candidate, not short."),
  C("Inspire Medical Systems",    "INSP",  "sleep","B","R","R","Implant for sleep apnea — high-impact but small TAM, concentrated risk."),

  // Bariatric & weight management
  C("Medtronic — gastric bands",  "MDT",   "bariatric","T","A","R","Gastric bands declining for a decade; mostly priced."),
  C("Intuitive Surgical",         "ISRG",  "bariatric","N","S","R","Bariatric small portion of platform."),
  C("J&J Ethicon bariatric",      "JNJ",   "bariatric","N","S","G","Small share of JNJ."),
  C("WW International / Sequence","WW",    "bariatric","B","R","R","Pivoted to Sequence telehealth GLP-1. Stock distressed; PRICED."),
  C("USANA Health Sciences",      "USNA",  "bariatric","T","A","R","Weight loss + nutrition MLM. Under-followed. DIFFERENTIATED SHORT."),
  C("Medifast",                   "MED",   "bariatric","B","R","A","OPTAVIA meal-replacement; revenue collapsed. Down ~95%. Possibly priced."),
  C("Herbalife",                  "HLF",   "bariatric","T","A","A","Weight management nutrition MLM."),

  // Dialysis
  C("DaVita",                     "DVA",   "dialysis","T","A","G","Diabetic nephropathy is the main driver. 10–20y horizon — sell-side hasn't haircut. LONG-TAIL DIFFERENTIATED SHORT."),
  C("Fresenius Medical Care",     "FMS",   "dialysis","T","A","G","Same dynamic; even less covered in US."),
  C("Baxter",                     "BAX",   "dialysis","N","S","R","Dialysis products smaller piece."),

  // Orthopedics (anti-shorts)
  C("Zimmer Biomet",              "ZBH",   "ortho","T","A","R","Joint replacement. Grew with GLP-1 in '24 — patients who couldn't get cleared can now. Likely LONG."),
  C("Stryker",                    "SYK",   "ortho","T","A","R","Mako robot. Same dynamic. Likely LONG."),
  C("Smith & Nephew",             "SNN",   "ortho","T","A","G","UK-listed; similar story."),

  // CGM & Insulin
  C("Dexcom",                     "DXCM",  "cgm",  "N","R","R","CGM usage HIGH among GLP-1 patients. Punished as a 'GLP-1 loser' — actually a beneficiary. LONG candidate."),
  C("Abbott (FreeStyle Libre)",   "ABT",   "cgm",  "N","A","R","Same dynamic; less concentrated."),
  C("Tandem Diabetes",            "TNDM",  "cgm",  "B","R","R","Type 2 insulin pump — direct displacement risk."),
  C("Insulet (Omnipod)",          "PODD",  "cgm",  "T","A","R","Less Type 2 mix than TNDM; Type 1 anchor intact."),

  // Stack 3: Competing Therapeutics — SGLT2
  C("AstraZeneca (Farxiga)",      "AZN",   "sglt2","T","A","A","Some share loss to GLP-1; combo prescribing offsets."),

  // NASH/MASH
  C("Madrigal Pharmaceuticals",   "MDGL",  "nash", "B","A","G","Rezdiffra first-approved NASH drug; if GLP-1 reverses upstream NASH, TAM shrinks. DIFFERENTIATED SHORT."),
  C("Akero Therapeutics",         "AKRO",  "nash", "T","A","G","EFX (efruxifermin)."),
  C("89bio",                      "ETNB",  "nash", "T","A","G","Pegozafermin NASH."),
  C("Viking Therapeutics",        "VKTX",  "nash", "S","S","S","Has own GLP-1 candidate VK2735 — beneficiary."),

  // Older anti-diabetics
  C("MannKind (Afrezza)",         "MNKD",  "older_dx","T","A","R","Inhaled insulin — Type 2 leakage."),
  C("Bausch Health",              "BHC",   "older_dx","N","A","R","Mostly separate distress story; GLP-1 marginal."),
];

// ============ META ============
const IMPACT_META = {
  B: {label:"Bottleneck", desc:">20% revenue at risk over 5y",  bg:"bg-rose-500/15",    text:"text-rose-400",    border:"border-rose-500/40",    dot:"bg-rose-500"},
  T: {label:"Tight",      desc:"5–20% at risk",                 bg:"bg-amber-500/15",   text:"text-amber-400",   border:"border-amber-500/40",   dot:"bg-amber-500"},
  N: {label:"Normal",     desc:"Modest / second-order",         bg:"bg-emerald-500/15", text:"text-emerald-400", border:"border-emerald-500/40", dot:"bg-emerald-500"},
  S: {label:"Soft",       desc:"Insulated / not a short",       bg:"bg-slate-500/15",   text:"text-slate-400",   border:"border-slate-600/40",   dot:"bg-slate-500"},
};

// SHORT-SIDE priced-in: Alpha = multiple still at/above historical (de-rate ahead);
// Priced = multiple at/near trough (de-rate behind us, crowded short / likely long instead)
const RATING_META = {
  G: {label:"Alpha — short de-rate ahead",    bg:"bg-emerald-500/15", text:"text-emerald-400", border:"border-emerald-500/40", dot:"bg-emerald-500"},
  A: {label:"Partly priced in",               bg:"bg-amber-500/15",   text:"text-amber-400",   border:"border-amber-500/40",   dot:"bg-amber-500"},
  R: {label:"Priced — multiple at trough",    bg:"bg-rose-500/15",    text:"text-rose-400",    border:"border-rose-500/40",    dot:"bg-rose-500"},
  S: {label:"N/A — not a GLP-1 short",        bg:"bg-slate-500/15",   text:"text-slate-400",   border:"border-slate-600/40",   dot:"bg-slate-500"},
};

const STACK_META = {
  dm: {name:"Direct Consumption",        icon:Utensils,    color:"text-purple-400"},
  co: {name:"Comorbidity & Devices",     icon:Stethoscope, color:"text-teal-400"},
  tx: {name:"Competing Therapeutics",    icon:Pill,        color:"text-amber-400"},
};

const SUFFIX_FLAG = {
  ".JP":"🇯🇵", ".T":"🇯🇵", ".KS":"🇰🇷", ".HK":"🇭🇰", ".L":"🇬🇧", ".DE":"🇩🇪", ".PA":"🇫🇷",
  ".SW":"🇨🇭", ".ST":"🇸🇪", ".CO":"🇩🇰", ".AS":"🇳🇱", ".NS":"🇮🇳", ".SS":"🇨🇳",
};
function tickerFlag(t) {
  if (!t || t === "—") return "";
  for (const sfx of Object.keys(SUFFIX_FLAG)) {
    if (t.endsWith(sfx)) return SUFFIX_FLAG[sfx];
  }
  return "🇺🇸";
}

// ============ FORMATTERS ============
function fmtMcap(m) {
  if (m === null || m === undefined) return "—";
  if (m >= 1000) return `$${(m/1000).toFixed(1)}T`;
  if (m >= 1) return `$${m.toFixed(0)}B`;
  return `$${(m*1000).toFixed(0)}M`;
}
function fmtPrice(p, cur) {
  if (p === null || p === undefined) return "—";
  const s = {USD:"$", EUR:"€", JPY:"¥", KRW:"₩", GBp:"p", CHF:"CHF ", CAD:"C$", AUD:"A$", HKD:"HK$", SEK:"SEK ", DKK:"DKK ", INR:"₹", CNY:"¥"};
  const sym = s[cur] || "";
  if (p > 10000) return `${sym}${p.toLocaleString()}`;
  if (p > 100) return `${sym}${p.toFixed(0)}`;
  return `${sym}${p.toFixed(2)}`;
}
function fmtPct(v) {
  if (v === null || v === undefined) return "—";
  const sign = v >= 0 ? "+" : "";
  return `${sign}${v.toFixed(0)}%`;
}
function fmtMult(v) {
  if (v === null || v === undefined) return "—";
  return `${v.toFixed(1)}x`;
}

async function refreshTicker(ticker) {
  const res = await fetch(`/quote/${encodeURIComponent(ticker)}`);
  if (!res.ok) throw new Error(`Bridge error ${res.status}`);
  const data = await res.json();
  if (data.error) throw new Error(data.error);
  return data;
}

const LIVE_KEY = "glp1LiveData";

// ============ MAIN ============
export default function App() {
  const [view, setView] = useState("map");
  const [selectedCo, setSelectedCo] = useState(null);
  const [expandedLayer, setExpandedLayer] = useState(null);
  const [search, setSearch] = useState("");
  const [filterRating, setFilterRating] = useState("all");
  const [filterDim, setFilterDim] = useState("pt"); // pt | pi
  const [filterImpact, setFilterImpact] = useState("all");
  const [filterStack, setFilterStack] = useState("all");
  const [liveData, setLiveData] = useState(() => {
    try { const stored = localStorage.getItem(LIVE_KEY); return stored ? JSON.parse(stored) : {}; }
    catch { return {}; }
  });
  useEffect(() => {
    try { localStorage.setItem(LIVE_KEY, JSON.stringify(liveData)); }
    catch (e) { console.warn('localStorage write failed', e); }
  }, [liveData]);
  const [loadingTickers, setLoadingTickers] = useState({});
  const [errors, setErrors] = useState({});
  const [sortBy, setSortBy] = useState("mcap");
  const [sortDir, setSortDir] = useState("desc");
  const [batchProgress, setBatchProgress] = useState(null);

  const handleRefresh = async (co) => {
    setLoadingTickers(p => ({...p, [co.t]: true}));
    setErrors(p => ({...p, [co.t]: null}));
    try {
      const data = await refreshTicker(co.t);
      setLiveData(p => ({...p, [co.t]: {...data, refreshedAt: new Date().toISOString()}}));
    } catch (e) {
      setErrors(p => ({...p, [co.t]: e.message}));
    } finally {
      setLoadingTickers(p => ({...p, [co.t]: false}));
    }
  };

  const handleRefreshBatch = async (cos) => {
    if (batchProgress) return;
    const seen = new Set();
    const targets = cos.filter(c => c.t && c.t !== "—" && !seen.has(c.t) && seen.add(c.t));
    if (targets.length === 0) return;
    setBatchProgress({done: 0, total: targets.length, errors: 0});
    let done = 0, errs = 0;
    const CONCURRENT = 8;
    for (let i = 0; i < targets.length; i += CONCURRENT) {
      const chunk = targets.slice(i, i + CONCURRENT);
      await Promise.all(chunk.map(async co => {
        try {
          const data = await refreshTicker(co.t);
          setLiveData(p => ({...p, [co.t]: {...data, refreshedAt: new Date().toISOString()}}));
        } catch (e) {
          errs++;
          setErrors(p => ({...p, [co.t]: e.message}));
        } finally {
          done++;
          setBatchProgress({done, total: targets.length, errors: errs});
        }
      }));
    }
    setBatchProgress(null);
  };

  const filtered = useMemo(() => {
    const out = COMPANIES.filter(c => {
      if (filterRating !== "all" && c[filterDim] !== filterRating) return false;
      if (filterImpact !== "all" && c.imp !== filterImpact) return false;
      if (filterStack !== "all" && LAYERS[c.l]?.s !== filterStack) return false;
      if (search) {
        const s = search.toLowerCase();
        if (!c.t.toLowerCase().includes(s) && !c.n.toLowerCase().includes(s) && !LAYERS[c.l]?.n.toLowerCase().includes(s)) return false;
      }
      return true;
    });
    out.sort((a, b) => {
      const dir = sortDir === "asc" ? 1 : -1;
      const aLive = liveData[a.t] || {};
      const bLive = liveData[b.t] || {};
      if (sortBy === "ticker") return a.t.localeCompare(b.t) * dir;
      if (sortBy === "mcap") return ((aLive.marketCap ?? 0) - (bLive.marketCap ?? 0)) * dir;
      if (sortBy === "y1") return ((aLive.returns?.y1 ?? -999) - (bLive.returns?.y1 ?? -999)) * dir;
      if (sortBy === "y3") return ((aLive.returns?.y3 ?? -999) - (bLive.returns?.y3 ?? -999)) * dir;
      if (sortBy === "pe") return ((aLive.peFwd ?? 999) - (bLive.peFwd ?? 999)) * dir;
      if (sortBy === "impact") {
        const order = {B:0, T:1, N:2, S:3};
        return ((order[a.imp] ?? 4) - (order[b.imp] ?? 4)) * dir;
      }
      if (sortBy === "rating") {
        const order = {G:0, A:1, R:2, S:3};
        return ((order[a[filterDim]] ?? 4) - (order[b[filterDim]] ?? 4)) * dir;
      }
      return 0;
    });
    return out;
  }, [filterRating, filterDim, filterImpact, filterStack, search, sortBy, sortDir, liveData]);

  const stats = useMemo(() => {
    const dim = filterDim;
    return {
      total: COMPANIES.length,
      green: COMPANIES.filter(c => c[dim] === "G").length,
      amber: COMPANIES.filter(c => c[dim] === "A").length,
      red:   COMPANIES.filter(c => c[dim] === "R").length,
    };
  }, [filterDim]);

  const byLayer = useMemo(() => {
    const g = {};
    COMPANIES.forEach(c => { if (!g[c.l]) g[c.l] = []; g[c.l].push(c); });
    return g;
  }, []);

  const dimLabel = {pt:"Thesis priced-in (broad GLP-1 narrative)", pi:"Impact-priced (specific magnitude)"};

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100" style={{fontFamily: "system-ui, -apple-system, sans-serif"}}>
      {/* HEADER */}
      <div className="border-b border-slate-800 bg-slate-900/50 backdrop-blur sticky top-0 z-10">
        <div className="max-w-[1600px] mx-auto px-4 py-3">
          <div className="flex items-center justify-between flex-wrap gap-3">
            <div>
              <h1 className="text-lg font-bold tracking-tight">GLP-1 Short Screen — Bottleneck Hunter</h1>
              <div className="text-xs text-slate-400 mt-0.5 flex items-center gap-2">
                <AlertTriangle className="w-3 h-3 text-amber-500" />
                Companies negatively impacted by GLP-1 mass adoption — hit refresh for live prices
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button onClick={() => handleRefreshBatch(filtered)} disabled={!!batchProgress}
                className="flex items-center gap-1.5 px-2.5 py-1.5 bg-emerald-600/20 hover:bg-emerald-600/30 disabled:opacity-50 border border-emerald-600/40 rounded text-xs text-emerald-400 transition whitespace-nowrap">
                <RefreshCw className={`w-3 h-3 ${batchProgress ? "animate-spin" : ""}`} />
                {batchProgress
                  ? `${batchProgress.done}/${batchProgress.total}${batchProgress.errors > 0 ? ` · ${batchProgress.errors} err` : ""}`
                  : `Refresh ${filtered.length} live`}
              </button>
              <div className="flex items-center gap-1 bg-slate-800/60 rounded-md p-0.5">
                {[
                  {k:"map", l:"Stack Map"},
                  {k:"board", l:"Opportunity Board"},
                  {k:"thesis", l:"Thesis Summary"},
                ].map(t => (
                  <button key={t.k} onClick={() => setView(t.k)}
                    className={`px-3 py-1.5 text-xs font-medium rounded transition ${view===t.k ? "bg-slate-700 text-white" : "text-slate-400 hover:text-white"}`}>
                    {t.l}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* STATS */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-3">
            <div className="bg-slate-800/40 border border-slate-700/40 rounded-md px-3 py-2">
              <div className="text-[10px] uppercase tracking-wide text-slate-500">Total names</div>
              <div className="text-lg font-bold">{stats.total}</div>
            </div>
            <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-md px-3 py-2">
              <div className="text-[10px] uppercase tracking-wide text-emerald-500">🟢 Alpha (not priced in)</div>
              <div className="text-lg font-bold text-emerald-400">{stats.green}</div>
            </div>
            <div className="bg-amber-500/10 border border-amber-500/30 rounded-md px-3 py-2">
              <div className="text-[10px] uppercase tracking-wide text-amber-500">🟡 Partly priced in</div>
              <div className="text-lg font-bold text-amber-400">{stats.amber}</div>
            </div>
            <div className="bg-rose-500/10 border border-rose-500/30 rounded-md px-3 py-2">
              <div className="text-[10px] uppercase tracking-wide text-rose-500">🔴 Fully priced in</div>
              <div className="text-lg font-bold text-rose-400">{stats.red}</div>
            </div>
          </div>

          {/* FILTERS */}
          <div className="flex flex-wrap items-center gap-2 mt-3">
            <div className="relative flex-1 min-w-[200px] max-w-md">
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-500" />
              <input value={search} onChange={e => setSearch(e.target.value)}
                placeholder="Search ticker, name, or layer..."
                className="w-full bg-slate-800/60 border border-slate-700 rounded-md pl-8 pr-3 py-1.5 text-xs placeholder-slate-500 focus:outline-none focus:border-slate-500" />
            </div>

            <div className="flex items-center gap-1 text-xs">
              <span className="text-slate-500 mr-1">Dimension:</span>
              {[{k:"pt", l:"Thesis"}, {k:"pi", l:"Impact-priced"}].map(d => (
                <button key={d.k} onClick={() => setFilterDim(d.k)}
                  className={`px-2 py-1 rounded text-xs ${filterDim===d.k ? "bg-slate-700 text-white" : "bg-slate-800/40 text-slate-400 hover:text-white"}`}>
                  {d.l}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-1 text-xs">
              <span className="text-slate-500 mr-1">Rating:</span>
              {[
                {k:"all", l:"All", c:"bg-slate-700"},
                {k:"G", l:"🟢", c:"bg-emerald-500/30"},
                {k:"A", l:"🟡", c:"bg-amber-500/30"},
                {k:"R", l:"🔴", c:"bg-rose-500/30"},
                {k:"S", l:"⚪", c:"bg-slate-500/30"},
              ].map(r => (
                <button key={r.k} onClick={() => setFilterRating(r.k)}
                  className={`px-2 py-1 rounded text-xs ${filterRating===r.k ? r.c + " text-white" : "bg-slate-800/40 text-slate-400 hover:text-white"}`}>
                  {r.l}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-1 text-xs">
              <span className="text-slate-500 mr-1">Impact:</span>
              {[
                {k:"all", l:"All"},
                {k:"B", l:"Bottleneck"},
                {k:"T", l:"Tight"},
                {k:"N", l:"Normal"},
                {k:"S", l:"Soft"},
              ].map(r => (
                <button key={r.k} onClick={() => setFilterImpact(r.k)}
                  className={`px-2 py-1 rounded text-xs ${filterImpact===r.k ? "bg-slate-700 text-white" : "bg-slate-800/40 text-slate-400 hover:text-white"}`}>
                  {r.l}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-1 text-xs">
              <span className="text-slate-500 mr-1">Stack:</span>
              {[{k:"all", l:"All"}, {k:"dm", l:"Direct"}, {k:"co", l:"Comorbidity"}, {k:"tx", l:"Therapeutics"}].map(s => (
                <button key={s.k} onClick={() => setFilterStack(s.k)}
                  className={`px-2 py-1 rounded text-xs ${filterStack===s.k ? "bg-slate-700 text-white" : "bg-slate-800/40 text-slate-400 hover:text-white"}`}>
                  {s.l}
                </button>
              ))}
            </div>
          </div>

          <div className="text-[10px] text-slate-500 mt-2 flex items-center gap-2 flex-wrap">
            <span>Data source:</span>
            <span className="text-emerald-400 font-mono">● Local bridge (yfinance)</span>
            {Object.keys(liveData).length > 0 && (
              <button onClick={() => {
                if (confirm('Clear all cached live data?')) {
                  setLiveData({});
                  localStorage.removeItem(LIVE_KEY);
                }
              }} className="text-slate-500 hover:text-rose-400 underline underline-offset-2 cursor-pointer">
                clear cached data ({Object.keys(liveData).length} tickers)
              </button>
            )}
          </div>
        </div>
      </div>

      {/* CONTENT */}
      <div className="max-w-[1600px] mx-auto px-4 py-4">
        {view === "map" && (
          <MapView layers={LAYERS} byLayer={byLayer} expandedLayer={expandedLayer} setExpandedLayer={setExpandedLayer}
                   setSelectedCo={setSelectedCo} filterDim={filterDim} filterStack={filterStack} filterRating={filterRating}
                   filterImpact={filterImpact} search={search} liveData={liveData} />
        )}
        {view === "board" && (
          <BoardView companies={filtered} setSelectedCo={setSelectedCo} liveData={liveData}
                     sortBy={sortBy} setSortBy={setSortBy} sortDir={sortDir} setSortDir={setSortDir}
                     filterDim={filterDim} dimLabel={dimLabel[filterDim]} />
        )}
        {view === "thesis" && <ThesisView />}
      </div>

      {selectedCo && (
        <CompanyModal co={selectedCo} onClose={() => setSelectedCo(null)} liveData={liveData[selectedCo.t]}
                      loading={loadingTickers[selectedCo.t]} error={errors[selectedCo.t]}
                      onRefresh={() => handleRefresh(selectedCo)} layers={LAYERS} />
      )}
    </div>
  );
}

// ============ MAP VIEW ============
function MapView({layers, byLayer, expandedLayer, setExpandedLayer, setSelectedCo, filterDim, filterStack, filterRating, filterImpact, search, liveData}) {
  const stacks = ["dm", "co", "tx"];
  const visibleStacks = filterStack === "all" ? stacks : [filterStack];

  const matchesFilters = (c) => {
    if (filterRating !== "all" && c[filterDim] !== filterRating) return false;
    if (filterImpact !== "all" && c.imp !== filterImpact) return false;
    if (search) {
      const s = search.toLowerCase();
      if (!c.t.toLowerCase().includes(s) && !c.n.toLowerCase().includes(s) && !layers[c.l]?.n.toLowerCase().includes(s)) return false;
    }
    return true;
  };

  return (
    <div className={`grid gap-4 ${visibleStacks.length === 1 ? "grid-cols-1" : "grid-cols-1 lg:grid-cols-3"}`}>
      {visibleStacks.map(sk => {
        const meta = STACK_META[sk];
        const Icon = meta.icon;
        const sortedLayers = Object.entries(layers).filter(([k, l]) => l.s === sk).sort((a, b) => a[1].o - b[1].o);
        return (
          <div key={sk} className="space-y-2">
            <div className="flex items-center gap-2 px-1 pb-1 border-b border-slate-800">
              <Icon className={`w-4 h-4 ${meta.color}`} />
              <h2 className={`text-sm font-bold ${meta.color}`}>{meta.name}</h2>
            </div>
            {sortedLayers.map(([lk, layer]) => {
              const companies = (byLayer[lk] || []).filter(matchesFilters);
              if (companies.length === 0) return null;
              const counts = {G:0, A:0, R:0, S:0};
              companies.forEach(c => { if (counts[c[filterDim]] !== undefined) counts[c[filterDim]]++; });
              const isExpanded = expandedLayer === lk;
              const dominant = ["G", "A", "R", "S"].reduce((best, k) => counts[k] > counts[best] ? k : best, "S");
              const dotColor = RATING_META[dominant].dot;
              return (
                <div key={lk} className="bg-slate-900/40 border border-slate-800 rounded-md overflow-hidden">
                  <button onClick={() => setExpandedLayer(isExpanded ? null : lk)}
                    className="w-full px-3 py-2 flex items-center justify-between hover:bg-slate-800/40 transition text-left">
                    <div className="flex items-center gap-2 min-w-0">
                      <div className={`w-1.5 h-8 rounded-sm ${dotColor}`}></div>
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-slate-200 truncate flex items-center gap-1">
                          {layer.star && <Star className="w-3 h-3 text-amber-400" fill="currentColor" />}
                          {layer.n}
                        </div>
                        <div className="text-[10px] text-slate-500 truncate">{layer.d}</div>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <div className="flex items-center gap-1 text-[10px]">
                        {counts.G > 0 && <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-400">{counts.G}</span>}
                        {counts.A > 0 && <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-400">{counts.A}</span>}
                        {counts.R > 0 && <span className="px-1.5 py-0.5 rounded bg-rose-500/15 text-rose-400">{counts.R}</span>}
                        {counts.S > 0 && <span className="px-1.5 py-0.5 rounded bg-slate-500/15 text-slate-400">{counts.S}</span>}
                      </div>
                      {isExpanded ? <ChevronDown className="w-3.5 h-3.5 text-slate-500" /> : <ChevronRight className="w-3.5 h-3.5 text-slate-500" />}
                    </div>
                  </button>
                  {isExpanded && (
                    <div className="border-t border-slate-800 divide-y divide-slate-800/60">
                      {companies.sort((a, b) => {
                        const order = {G:0, A:1, R:2, S:3};
                        return (order[a[filterDim]] ?? 4) - (order[b[filterDim]] ?? 4);
                      }).map(c => <CompanyRow key={c.t + c.l} co={c} setSelectedCo={setSelectedCo} liveData={liveData[c.t]} filterDim={filterDim} />)}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        );
      })}
    </div>
  );
}

function CompanyRow({co, setSelectedCo, liveData, filterDim}) {
  const rating = co[filterDim];
  const meta = RATING_META[rating] || RATING_META.S;
  const impMeta = IMPACT_META[co.imp] || IMPACT_META.S;
  const price = liveData?.price;
  const cur = liveData?.currency;
  const y1 = liveData?.returns?.y1;
  const isLive = !!liveData;

  return (
    <button onClick={() => setSelectedCo(co)}
      className="w-full px-3 py-2 flex items-center gap-2 hover:bg-slate-800/30 transition text-left">
      <div className={`w-1.5 h-1.5 rounded-full shrink-0 ${meta.dot}`}></div>
      <div className={`text-[9px] font-mono ${impMeta.text} w-4 text-center shrink-0`}>{co.imp}</div>
      <div className="font-mono text-[11px] font-semibold text-slate-100 w-20 shrink-0 truncate">{co.t}</div>
      <div className="text-[10px] shrink-0">{tickerFlag(co.t)}</div>
      <div className="text-[11px] text-slate-300 flex-1 truncate">{co.n}</div>
      <div className="text-[10px] text-slate-500 w-14 text-right shrink-0">{fmtMcap(liveData?.marketCap)}</div>
      <div className="text-[10px] w-16 text-right shrink-0 hidden sm:block">
        {fmtPrice(price, cur)}{isLive && <span className="text-emerald-500 ml-0.5">●</span>}
      </div>
      <div className={`text-[10px] w-14 text-right shrink-0 hidden md:block font-medium ${y1 == null ? "text-slate-600" : y1 >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
        {fmtPct(y1)}
      </div>
    </button>
  );
}

// ============ BOARD VIEW ============
function BoardView({companies, setSelectedCo, liveData, sortBy, setSortBy, sortDir, setSortDir, filterDim, dimLabel}) {
  const toggleSort = (col) => {
    if (sortBy === col) setSortDir(sortDir === "asc" ? "desc" : "asc");
    else { setSortBy(col); setSortDir("desc"); }
  };
  const SortBtn = ({col, label}) => (
    <button onClick={() => toggleSort(col)} className="hover:text-white transition flex items-center gap-1">
      {label}
      {sortBy === col && <span className="text-slate-400">{sortDir === "asc" ? "↑" : "↓"}</span>}
    </button>
  );

  return (
    <div className="bg-slate-900/30 border border-slate-800 rounded-md overflow-hidden">
      <div className="px-3 py-2 border-b border-slate-800 bg-slate-800/30 flex items-center justify-between">
        <div className="text-xs text-slate-400">
          <span className="text-slate-200 font-medium">{companies.length} names</span> · ranked by <span className="text-slate-300">{dimLabel}</span>
        </div>
        <div className="text-[10px] text-slate-500">Click any row for thesis + refresh</div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="bg-slate-800/20 text-[10px] uppercase tracking-wider text-slate-500">
            <tr>
              <th className="px-3 py-2 text-left"><SortBtn col="rating" label="Rating" /></th>
              <th className="px-2 py-2 text-left"><SortBtn col="impact" label="Impact" /></th>
              <th className="px-2 py-2 text-left"><SortBtn col="ticker" label="Ticker" /></th>
              <th className="px-2 py-2 text-left">Name</th>
              <th className="px-2 py-2 text-left">Layer</th>
              <th className="px-2 py-2 text-right"><SortBtn col="mcap" label="Mcap" /></th>
              <th className="px-2 py-2 text-right">Price</th>
              <th className="px-2 py-2 text-right"><SortBtn col="y1" label="1Y" /></th>
              <th className="px-2 py-2 text-right"><SortBtn col="y3" label="3Y" /></th>
              <th className="px-2 py-2 text-right"><SortBtn col="pe" label="P/E (f)" /></th>
              <th className="px-2 py-2 text-right">EV/Sales</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {companies.map(c => {
              const rating = c[filterDim];
              const meta = RATING_META[rating] || RATING_META.S;
              const impMeta = IMPACT_META[c.imp] || IMPACT_META.S;
              const live = liveData[c.t];
              return (
                <tr key={c.t + c.l} onClick={() => setSelectedCo(c)} className="hover:bg-slate-800/30 cursor-pointer transition">
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-1.5">
                      <div className={`w-1.5 h-1.5 rounded-full ${meta.dot}`}></div>
                      <span className={`text-[10px] ${meta.text}`}>{rating === "G" ? "Alpha" : rating === "A" ? "Partial" : rating === "R" ? "Priced" : "—"}</span>
                    </div>
                  </td>
                  <td className="px-2 py-2"><span className={`px-1.5 py-0.5 rounded text-[10px] font-mono ${impMeta.bg} ${impMeta.text} border ${impMeta.border}`}>{impMeta.label}</span></td>
                  <td className="px-2 py-2 font-mono font-semibold">{c.t}</td>
                  <td className="px-2 py-2 text-slate-200">{tickerFlag(c.t)} {c.n}</td>
                  <td className="px-2 py-2 text-[10px] text-slate-400">{LAYERS[c.l]?.n}</td>
                  <td className="px-2 py-2 text-right">{fmtMcap(live?.marketCap)}</td>
                  <td className="px-2 py-2 text-right">{fmtPrice(live?.price, live?.currency)}{live && <span className="text-emerald-500 ml-0.5">●</span>}</td>
                  <td className={`px-2 py-2 text-right ${live?.returns?.y1 == null ? "text-slate-600" : live.returns.y1 >= 0 ? "text-emerald-400" : "text-rose-400"}`}>{fmtPct(live?.returns?.y1)}</td>
                  <td className={`px-2 py-2 text-right ${live?.returns?.y3 == null ? "text-slate-600" : live.returns.y3 >= 0 ? "text-emerald-400" : "text-rose-400"}`}>{fmtPct(live?.returns?.y3)}</td>
                  <td className="px-2 py-2 text-right text-slate-400">{fmtMult(live?.peFwd)}</td>
                  <td className="px-2 py-2 text-right text-slate-400">{fmtMult(live?.evSales)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ============ MODAL ============
function CompanyModal({co, onClose, liveData, loading, error, onRefresh, layers}) {
  const price = liveData?.price;
  const cur = liveData?.currency;
  const mc = liveData?.marketCap;
  const rt = liveData?.returns ?? {m1: null, m3: null, y1: null, y3: null, y5: null};
  const peFwd = liveData?.peFwd;
  const peTtm = liveData?.peTtm;
  const evs = liveData?.evSales;
  const evb = liveData?.evEbitda;
  const impMeta = IMPACT_META[co.imp] || IMPACT_META.S;

  return (
    <div className="fixed inset-0 z-20 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-slate-900 border border-slate-700 rounded-lg max-w-2xl w-full max-h-[90vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
        <div className="sticky top-0 bg-slate-900 border-b border-slate-800 px-5 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3 min-w-0">
            <div className="font-mono text-base font-bold">{co.t}</div>
            <div className="text-slate-300 truncate">{tickerFlag(co.t)} {co.n}</div>
          </div>
          <div className="flex items-center gap-2">
            <button onClick={onRefresh} disabled={loading}
              className="flex items-center gap-1.5 px-2.5 py-1 bg-emerald-600/20 hover:bg-emerald-600/30 disabled:opacity-50 border border-emerald-600/40 rounded text-xs text-emerald-400 transition">
              <RefreshCw className={`w-3 h-3 ${loading ? "animate-spin" : ""}`} />
              {loading ? "Fetching…" : "Refresh live"}
            </button>
            <button onClick={onClose} className="p-1 hover:bg-slate-800 rounded">
              <X className="w-4 h-4 text-slate-400" />
            </button>
          </div>
        </div>

        <div className="p-5 space-y-4">
          {/* Stack + Layer + Impact badges */}
          <div className="flex items-center gap-2 flex-wrap">
            <div className={`px-2 py-0.5 rounded text-[10px] ${STACK_META[layers[co.l]?.s]?.color} bg-slate-800/60`}>
              {STACK_META[layers[co.l]?.s]?.name}
            </div>
            <div className="px-2 py-0.5 rounded text-[10px] text-slate-300 bg-slate-800/60">
              {layers[co.l]?.n}
            </div>
            <div className={`px-2 py-0.5 rounded text-[10px] ${impMeta.text} ${impMeta.bg} border ${impMeta.border}`}>
              Impact: {impMeta.label}
            </div>
            {layers[co.l]?.star && (
              <div className="px-2 py-0.5 rounded text-[10px] text-amber-400 bg-amber-500/10 border border-amber-500/30">★ Highlighted layer</div>
            )}
          </div>

          {/* Two priced-in cards */}
          <div className="grid grid-cols-2 gap-2">
            {[
              {k:"pt", label:"Thesis priced-in"},
              {k:"pi", label:"Impact-priced (magnitude)"},
            ].map(d => {
              const r = co[d.k];
              const m = RATING_META[r] || RATING_META.S;
              return (
                <div key={d.k} className={`border rounded-md p-2 ${m.bg} ${m.border}`}>
                  <div className="text-[9px] uppercase tracking-wide text-slate-400 mb-1">{d.label}</div>
                  <div className={`text-xs font-semibold ${m.text}`}>{m.label}</div>
                </div>
              );
            })}
          </div>

          {/* Thesis */}
          <div>
            <div className="text-[10px] uppercase tracking-wide text-slate-500 mb-1">Short thesis</div>
            <div className="text-sm text-slate-200 leading-relaxed">{co.note}</div>
          </div>

          {error && (
            <div className="bg-rose-900/30 border border-rose-800 rounded-md p-2 text-xs text-rose-300">
              Refresh error: {error}
            </div>
          )}

          {/* Price + market cap */}
          <div className="grid grid-cols-2 gap-2">
            <div className="bg-slate-800/40 border border-slate-700/40 rounded-md p-3">
              <div className="text-[10px] uppercase tracking-wide text-slate-500">Price</div>
              <div className="text-lg font-bold mt-0.5">
                {fmtPrice(price, cur)}
                {liveData && <span className="text-[10px] text-emerald-500 ml-1 align-middle">● LIVE</span>}
              </div>
            </div>
            <div className="bg-slate-800/40 border border-slate-700/40 rounded-md p-3">
              <div className="text-[10px] uppercase tracking-wide text-slate-500">Market Cap</div>
              <div className="text-lg font-bold mt-0.5">{fmtMcap(mc)}</div>
            </div>
          </div>

          {/* Returns */}
          <div>
            <div className="text-[10px] uppercase tracking-wide text-slate-500 mb-1">Total Returns</div>
            <div className="grid grid-cols-5 gap-1">
              {[
                {k:"m1", l:"1M", v:rt.m1},
                {k:"m3", l:"3M", v:rt.m3},
                {k:"y1", l:"1Y", v:rt.y1},
                {k:"y3", l:"3Y", v:rt.y3},
                {k:"y5", l:"5Y", v:rt.y5},
              ].map(p => (
                <div key={p.k} className="bg-slate-800/40 border border-slate-700/40 rounded p-2 text-center">
                  <div className="text-[9px] text-slate-500">{p.l}</div>
                  <div className={`text-xs font-bold mt-0.5 ${p.v == null ? "text-slate-600" : p.v >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
                    {fmtPct(p.v)}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Valuation */}
          <div>
            <div className="text-[10px] uppercase tracking-wide text-slate-500 mb-1">Valuation Multiples</div>
            <div className="grid grid-cols-4 gap-1">
              {[
                {l:"P/E (fwd)", v:peFwd},
                {l:"P/E (ttm)", v:peTtm},
                {l:"EV/Sales", v:evs},
                {l:"EV/EBITDA", v:evb},
              ].map(p => (
                <div key={p.l} className="bg-slate-800/40 border border-slate-700/40 rounded p-2 text-center">
                  <div className="text-[9px] text-slate-500">{p.l}</div>
                  <div className="text-xs font-bold mt-0.5 text-slate-200">{fmtMult(p.v)}</div>
                </div>
              ))}
            </div>
          </div>

          {liveData?.refreshedAt && (
            <div className="text-[10px] text-slate-500 text-right">
              Live data refreshed {new Date(liveData.refreshedAt).toLocaleString()}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ============ THESIS VIEW ============
function ThesisView() {
  return (
    <div className="max-w-4xl mx-auto space-y-6 text-sm">
      <div className="bg-slate-900/40 border border-slate-800 rounded-lg p-6">
        <h2 className="text-lg font-bold text-white mb-3">The framework</h2>
        <p className="text-slate-300 leading-relaxed mb-3">
          GLP-1 mass adoption (Wegovy, Zepbound, soon oral GLP-1) compresses appetite and alcohol consumption. The question for shorts isn't whether the second-order revenue hit is real — Walmart data and management commentary confirm it is. The question is: <strong className="text-white">which names trade as if pre-GLP-1 numbers still hold?</strong>
        </p>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mt-4">
          <div className="bg-slate-800/40 border border-slate-700 rounded-md p-3">
            <div className="text-purple-400 font-semibold text-xs mb-1">1. Direct Consumption</div>
            <div className="text-[11px] text-slate-400">Packaged food, snacks, sodas, alcohol, restaurants. The obvious shorts. Most are already at compressed multiples.</div>
          </div>
          <div className="bg-slate-800/40 border border-slate-700 rounded-md p-3">
            <div className="text-teal-400 font-semibold text-xs mb-1">2. Comorbidity &amp; Devices</div>
            <div className="text-[11px] text-slate-400">Sleep apnea, dialysis, joint replacement, insulin pumps. Long-tail destruction. Some "obvious" shorts are actually beneficiaries.</div>
          </div>
          <div className="bg-slate-800/40 border border-slate-700 rounded-md p-3">
            <div className="text-amber-400 font-semibold text-xs mb-1">3. Competing Therapeutics</div>
            <div className="text-[11px] text-slate-400">SGLT2, NASH/MASH, older anti-diabetics. TAM compression. NASH TAM particularly under-discussed.</div>
          </div>
        </div>
      </div>

      <div className="bg-slate-900/40 border border-slate-800 rounded-lg p-6">
        <h2 className="text-lg font-bold text-white mb-3">How "priced in" is determined</h2>
        <p className="text-slate-300 text-[11px] leading-relaxed mb-4">
          Each name carries two priced-in ratings.{" "}
          <strong className="text-emerald-400">Thesis priced-in</strong> asks whether the broad GLP-1 negative narrative is in the multiple/sentiment.{" "}
          <strong className="text-emerald-400">Impact-priced</strong> is the differentiated leg: has the market specifically modeled the magnitude of the hit? Many incumbents have the AI-bio/GLP-1 narrative partly in the multiple but the specific volume-decline mechanism is not — that's where the alpha sits.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-5">
          <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-md p-3">
            <div className="text-emerald-400 font-semibold text-xs mb-1.5">🟢 Alpha — de-rate ahead</div>
            <div className="text-[10px] text-slate-300 leading-relaxed">Real headwind, <strong>multiple at or above historical average</strong>. Sell-side EPS still embeds pre-GLP-1 volume. Mgmt hasn't been pressed on GLP-1 risk on calls. Coverage thin, short interest low. Often a layer-deeper supplier (sweeteners, rendering) or long-tail comorbidity (dialysis).</div>
          </div>
          <div className="bg-amber-500/10 border border-amber-500/30 rounded-md p-3">
            <div className="text-amber-400 font-semibold text-xs mb-1.5">🟡 Partly priced in</div>
            <div className="text-[10px] text-slate-300 leading-relaxed">Narrative discussed; <strong>multiple ~10-20% below historical</strong>. Sell-side EPS partially haircut. Mgmt acknowledges GLP-1 risk. Further short return requires the thesis to play out longer or volume to decelerate.</div>
          </div>
          <div className="bg-rose-500/10 border border-rose-500/30 rounded-md p-3">
            <div className="text-rose-400 font-semibold text-xs mb-1.5">🔴 Priced — multiple at trough</div>
            <div className="text-[10px] text-slate-300 leading-relaxed">Consensus thesis. <strong>Multiple 30%+ below history, often decade-low.</strong> Sell-side EPS aggressively haircut. Mgmt defensive on calls. Crowded shorts: KO, MCD, RMD. <strong>Likely long candidates instead.</strong></div>
          </div>
        </div>

        <div className="text-[11px] text-slate-400 leading-relaxed">
          <strong className="text-slate-200">Differentiated short candidates</strong> (real impact × at least one Alpha rating):{" "}
          TR (Tootsie Roll), INGR (Ingredion sweeteners), CAKE (Cheesecake Factory), DENN (Denny's), DAR (Darling Ingredients), DVA + FMS (dialysis 10y horizon), USNA (USANA), MDGL (NASH TAM compression), AKRO / ETNB.
        </div>
      </div>

      <div className="bg-slate-900/40 border border-slate-800 rounded-lg p-6">
        <h2 className="text-lg font-bold text-white mb-3 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-amber-500" /> Anti-shorts — avoid these
        </h2>
        <div className="text-[11px] text-slate-400 leading-relaxed mb-3">
          Names that look like obvious GLP-1 shorts but the multiple over-discounts the risk, mgmt has neutralized the narrative, or the company actually benefits:
        </div>
        <ul className="text-[11px] text-slate-300 space-y-1.5 list-disc pl-5">
          <li><strong className="text-rose-300">RMD</strong> — mgmt explicit that GLP-1 users still buy CPAPs; AHI driven by more than weight</li>
          <li><strong className="text-rose-300">DXCM, ABT</strong> — CGM adoption HIGH among GLP-1 patients; benefiting from secular trend</li>
          <li><strong className="text-rose-300">ZBH, SYK</strong> — joint replacement volumes grew because GLP-1 cleared previously-uncleared patients</li>
          <li><strong className="text-rose-300">KO, MCD</strong> — narratives already in the multiple; mgmt has been transparent</li>
          <li><strong className="text-rose-300">TOO, MED, WTW</strong> — already down 80-95%; distressed valuation reflects worst case</li>
          <li><strong className="text-rose-300">LW, BF-B</strong> — multiple compressed below trough levels; priced trap</li>
        </ul>
      </div>
    </div>
  );
}

const rootEl = document.getElementById('root');
if (rootEl) {
  createRoot(rootEl).render(<App />);
}
