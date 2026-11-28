import { useState, useMemo } from 'react';
import { Search, X, Pill, FlaskConical, Atom, AlertTriangle, TrendingUp, ChevronDown, ChevronRight, Lock, Filter, ExternalLink, Star } from 'lucide-react';

// ============ LAYER DEFINITIONS ============
// stack: dm=demand, op=operations, mt=materials
const LAYERS = {
  // DEMAND STACK
  pharma:        {n:"Big Pharma & End Demand",       s:"dm", o:1,  d:"The buyers writing the checks for AI-discovered molecules"},
  ai_disc:       {n:"AI Drug Discovery Platforms",   s:"dm", o:2,  d:"Generative biology + foundation models for drug design"},
  ai_found:      {n:"AI Bio Foundation Models",      s:"dm", o:3,  d:"Mostly private; the demand accelerant"},
  biotech:       {n:"Clinical-Stage Biotech",        s:"dm", o:4,  d:"Pipeline companies pulling reagents through trials"},
  cellgene:      {n:"Gene & Cell Therapy",           s:"dm", o:5,  d:"AAV, autologous CAR-T, base editing"},
  mrna:          {n:"mRNA & Vaccines",               s:"dm", o:6,  d:"Sustained pull on LNPs, IVT enzymes, capping"},
  dx:            {n:"Diagnostics & MDx",             s:"dm", o:7,  d:"Sequencing, PCR, liquid biopsy as bulk reagent consumers"},
  cdmo:          {n:"CDMOs & CROs",                  s:"dm", o:8,  d:"The offload layer — Lonza, Catalent, WuXi"},

  // OPERATIONS STACK
  oligo:         {n:"Oligo & Gene Synthesis",        s:"op", o:9,  d:"★ The CoWoS equivalent — converts AI sequences into physical DNA/RNA", star:true},
  seq:           {n:"DNA Sequencing Instruments",    s:"op", o:10, d:"NGS, long-read, single-cell platforms"},
  mass:          {n:"Mass Spec & Analytical",        s:"op", o:11, d:"LC-MS, NMR — analytical capacity for validation"},
  auto:          {n:"Lab Automation & Liquid Handling", s:"op", o:12, d:"Robotic platforms — the throughput multiplier"},
  imaging:       {n:"Imaging & Microscopy",          s:"op", o:13, d:"Electron, light-sheet, cryo-EM, high-content screening"},
  bior:          {n:"Bioreactors (Single-Use)",      s:"op", o:14, d:"SUB systems — the fab equivalent for biologics"},
  chrom:         {n:"Chromatography & Filtration",   s:"op", o:15, d:"Protein A resins, TFF — purification chokepoint"},
  fill:          {n:"Fill-Finish & Aseptic",         s:"op", o:16, d:"Vials, syringes, sterile fill capacity"},
  cold:          {n:"Cold Chain & Biostorage",       s:"op", o:17, d:"-80°C / cryo storage — the slow-scaling infrastructure layer"},

  // MATERIALS STACK
  reagent:       {n:"Specialty Reagents & Enzymes",  s:"mt", o:18, d:"★ The HBM equivalent — polymerases, restriction enzymes, T7 RNAP", star:true},
  lnp:           {n:"Lipid Nanoparticle Components", s:"mt", o:19, d:"Ionisable lipids, PEG-lipids, cholesterol — concentrated supply"},
  media:         {n:"Cell Culture Media",            s:"mt", o:20, d:"Defined media, serum substitutes, supplements"},
  aav:           {n:"AAV & Viral Vector Inputs",     s:"mt", o:21, d:"Plasmids, helper viruses, producer cell lines"},
  ab:            {n:"Antibody Reagents",             s:"mt", o:22, d:"Primary/secondary antibodies, ELISA, flow cytometry"},
  plasmid:       {n:"Plasmid DNA & Raw mRNA",        s:"mt", o:23, d:"GMP plasmid, capping reagents (CleanCap), modified NTPs"},
  chem:          {n:"Specialty Chemicals & Solvents", s:"mt", o:24, d:"Sigma-Aldrich, Avantor, HPLC-grade solvents"},
  fermentation:  {n:"Fermentation Inputs",           s:"mt", o:25, d:"Yeast/E. coli strains, growth factors — China-concentrated"},
};

// ============ COMPANY DATA ============
// Rating codes:  B=Bottleneck (severe), T=Tight, N=Normal, S=Soft, P=Private (no public exposure)
// Time horizons: t0=Today  t1=2026-28  t2=2028+
const C = (n,t,l,k,t0,t1,t2,note='') => ({n,t,l,k,t0,t1,t2,note});

const COMPANIES = [
  // ============ PHARMA ============
  C("Eli Lilly",            "LLY",       "pharma","public","S","T","T","GLP-1 + AI partnerships; massive reagent/CDMO consumer"),
  C("Novo Nordisk",          "NVO",       "pharma","public","S","T","T","GLP-1 manufacturing pull-through"),
  C("Roche",                 "ROG.SW",    "pharma","public","S","T","T","Diagnostics + pharma; reagent insider via Roche Diagnostics"),
  C("Merck & Co",            "MRK",       "pharma","public","S","T","N","Major reagent consumer; AI partnerships with Exscientia"),
  C("Pfizer",                "PFE",       "pharma","public","S","T","N","Post-COVID consumable wind-down; AI biology investments"),
  C("Johnson & Johnson",     "JNJ",       "pharma","public","S","S","N","Diversified pull on reagents and devices"),
  C("AbbVie",                "ABBV",      "pharma","public","S","T","T","Post-Humira pipeline rebuild via AI bio partnerships"),
  C("AstraZeneca",           "AZN",       "pharma","public","S","T","T","Oncology + rare disease pipeline; large reagent consumer"),
  C("Bristol-Myers Squibb",  "BMY",       "pharma","public","S","S","N","Cell therapy capacity expansion"),
  C("Sanofi",                "SNY",       "pharma","public","S","T","N","mRNA platform via Translate Bio acquisition"),
  C("GSK",                   "GSK",       "pharma","public","S","S","N","Vaccines + specialty reagents pull"),
  C("Novartis",              "NVS",       "pharma","public","S","T","T","Radioligand + cell therapy capacity binds"),
  C("Takeda",                "TAK",       "pharma","public","S","S","N","Cell & gene therapy footprint"),
  C("Amgen",                 "AMGN",      "pharma","public","S","T","N","Biologics-heavy; bioreactor/chrom consumer"),
  C("Gilead Sciences",       "GILD",      "pharma","public","S","S","N","Cell therapy via Kite; reagent dependent"),
  C("Bayer",                 "BAYRY",     "pharma","public","S","S","N","Cell + gene therapy build-out via BlueRock, AskBio"),

  // ============ AI DRUG DISCOVERY (PUBLIC) ============
  C("Recursion Pharma",      "RXRX",      "ai_disc","public","T","T","B","Imaging-based AI platform; consumes high-content reagents"),
  C("Schrödinger",           "SDGR",      "ai_disc","public","S","T","T","Physics-based + AI; software heavy, lab-light"),
  C("Relay Therapeutics",    "RLAY",      "ai_disc","public","T","T","T","Motion-based drug design; cryo-EM heavy"),
  C("AbCellera",             "ABCL",      "ai_disc","public","T","T","B","Antibody discovery — high antibody reagent pull"),
  C("Absci",                 "ABSI",      "ai_disc","public","T","B","B","Generative AI for protein design; AI-native"),
  C("Exscientia",            "EXAI",      "ai_disc","public","T","T","T","AI-first small molecule; Sanofi/BMS partnerships"),
  C("Lantern Pharma",        "LTRN",      "ai_disc","public","S","T","T","AI for oncology repositioning"),
  C("BenevolentAI",          "BAI.AS",    "ai_disc","public","S","T","T","Knowledge graph + AI; struggling commercially"),
  C("Verve Therapeutics",    "VERV",      "ai_disc","public","T","B","B","In vivo base editing — heavy LNP + enzyme pull"),

  // ============ AI BIO FOUNDATION MODELS ============
  C("Isomorphic Labs",       "—",         "ai_found","private","T","B","B","Alphabet subsidiary; AlphaFold commercial arm"),
  C("Generate Biomedicines", "—",         "ai_found","private","T","B","B","Generative biology; Flagship-backed"),
  C("EvolutionaryScale",     "—",         "ai_found","private","T","B","B","ESM3 protein language model"),
  C("Cradle Bio",            "—",         "ai_found","private","T","B","B","Generative protein design for industrial enzymes"),
  C("Profluent Bio",         "—",         "ai_found","private","T","B","B","Open-source protein design"),
  C("Inceptive",             "—",         "ai_found","private","T","B","B","RNA foundation models"),
  C("Insitro",               "—",         "ai_found","private","T","B","B","ML-driven drug discovery"),
  C("Xaira Therapeutics",    "—",         "ai_found","private","T","B","B","Foundation models for biology"),

  // ============ CLINICAL-STAGE BIOTECH ============
  C("Vertex Pharmaceuticals", "VRTX",     "biotech","public","S","T","T","Cell therapy (Casgevy); reagent heavy"),
  C("Regeneron",             "REGN",      "biotech","public","S","T","N","Antibody platforms; reagent consumer"),
  C("Moderna",               "MRNA",      "biotech","public","T","B","B","Anchor LNP + IVT enzyme consumer"),
  C("BioNTech",              "BNTX",      "biotech","public","T","B","B","Same as Moderna; mRNA platform"),
  C("Alnylam",               "ALNY",      "biotech","public","T","T","T","siRNA — heavy oligo synthesis dependency"),
  C("Ionis Pharmaceuticals", "IONS",      "biotech","public","T","T","T","ASOs — oligo intensive"),
  C("Beam Therapeutics",     "BEAM",      "biotech","public","T","B","B","Base editing; LNP + enzyme dependent"),
  C("CRISPR Therapeutics",   "CRSP",      "biotech","public","T","T","T","Ex vivo CAR-T + Casgevy"),
  C("Intellia",              "NTLA",      "biotech","public","T","B","B","In vivo CRISPR — heavy LNP pull"),
  C("Editas Medicine",       "EDIT",      "biotech","public","T","T","T","Ex vivo + in vivo CRISPR"),
  C("Sarepta",               "SRPT",      "biotech","public","T","B","B","AAV-based DMD therapies; viral vector bound"),
  C("BioMarin",              "BMRN",      "biotech","public","T","T","N","Rare disease + AAV"),

  // ============ GENE & CELL THERAPY ============
  C("uniQure",               "QURE",      "cellgene","public","T","B","B","AAV gene therapy"),
  C("Sangamo Therapeutics",  "SGMO",      "cellgene","public","T","T","T","Zinc finger + AAV"),
  C("Adaptimmune",           "ADAP",      "cellgene","public","T","T","T","TCR-engineered T-cell therapies"),
  C("Solid Biosciences",     "SLDB",      "cellgene","public","T","B","B","DMD gene therapy"),
  C("2seventy bio",          "TSVT",      "cellgene","public","T","T","T","Oncology cell therapy"),
  C("Krystal Biotech",       "KRYS",      "cellgene","public","T","T","T","Topical HSV gene therapy"),
  C("Rocket Pharmaceuticals","RCKT",      "cellgene","public","T","B","B","AAV + lentiviral platform"),
  C("Ultragenyx",            "RARE",      "cellgene","public","T","T","T","AAV + ASO rare disease portfolio"),
  C("REGENXBIO",             "RGNX",      "cellgene","public","T","T","T","NAV AAV technology licensing"),

  // ============ mRNA & VACCINES ============
  C("CureVac",               "CVAC",      "mrna","public","T","T","T","mRNA platform; smaller scale"),
  C("Arcturus Therapeutics", "ARCT",      "mrna","public","T","T","T","Self-amplifying mRNA + LNP platform"),
  C("Replicate Bioscience",  "—",         "mrna","private","T","B","B","Self-replicating mRNA"),
  C("Strand Therapeutics",   "—",         "mrna","private","T","B","B","Programmable mRNA"),

  // ============ DIAGNOSTICS ============
  C("Illumina",              "ILMN",      "dx","public","S","T","T","Sequencing leader; sequencing reagents dominant share"),
  C("Abbott Laboratories",   "ABT",       "dx","public","S","S","N","Diversified diagnostics"),
  C("Becton Dickinson",      "BDX",       "dx","public","S","S","N","Flow cytometry, antibodies, fill-finish"),
  C("Hologic",               "HOLX",      "dx","public","S","S","N","Molecular diagnostics + women's health"),
  C("Quest Diagnostics",     "DGX",       "dx","public","S","S","N","Reference lab; reagent consumer"),
  C("Laboratory Corp",       "LH",        "dx","public","S","S","N","Reference lab"),
  C("Exact Sciences",        "EXAS",      "dx","public","S","T","T","Cologuard + MRD; reagent-heavy assays"),
  C("Natera",                "NTRA",      "dx","public","S","T","T","NIPT + Signatera; sequencing-heavy"),
  C("Guardant Health",       "GH",        "dx","public","S","T","T","Liquid biopsy; oligo + sequencing heavy"),

  // ============ CDMO / CRO ============
  C("Lonza",                 "LONN.SW",   "cdmo","public","T","B","B","Top-tier biologics CDMO; capacity-constrained"),
  C("Catalent",              "CTLT",      "cdmo","public","T","T","T","Now Novo-Holdings owned; AAV + fill-finish"),
  C("Samsung Biologics",     "207940.KS", "cdmo","public","T","T","T","Largest biologics capacity globally"),
  C("WuXi Biologics",        "2269.HK",   "cdmo","public","T","T","B","BIOSECURE Act overhang"),
  C("WuXi AppTec",           "2359.HK",   "cdmo","public","T","T","B","Same overhang; small molecule + biologics"),
  C("Charles River Labs",    "CRL",       "cdmo","public","T","T","T","Research models + CRO services"),
  C("IQVIA",                 "IQV",       "cdmo","public","N","N","N","Clinical CRO + data"),
  C("ICON plc",              "ICLR",      "cdmo","public","N","N","N","Clinical CRO post-PRA merger"),
  C("Syngene International", "SYNGENE.NS","cdmo","public","T","T","T","India-based CDMO; BIOSECURE beneficiary"),
  C("Evotec",                "EVT.DE",    "cdmo","public","T","T","T","Discovery CRO with AI partnerships"),
  C("Recipharm",             "—",         "cdmo","private","T","T","T","Sterile fill-finish CDMO"),

  // ============ ★ OLIGO & GENE SYNTHESIS (CoWoS EQUIVALENT) ============
  C("Twist Bioscience",      "TWST",      "oligo","public","B","B","B","The most direct CoWoS analogue; silicon-based synthesis"),
  C("Danaher (IDT)",         "DHR",       "oligo","public","B","B","B","IDT is the largest oligo player; embedded in Danaher"),
  C("GenScript Biotech",     "1548.HK",   "oligo","public","B","B","T","Largest gene synthesis globally; BIOSECURE risk"),
  C("Eurofins Scientific",   "ERF.PA",    "oligo","public","T","T","T","Eurofins Genomics; European oligo capacity"),
  C("Telesis Bio",           "TBIO",      "oligo","public","T","T","T","Codex DNA; benchtop synthesis (BioXp)"),
  C("Ginkgo Bioworks",       "DNA",       "oligo","public","T","T","T","Foundry model; AI-bio platform play"),
  C("New England Biolabs",   "—",         "oligo","private","B","B","B","Critical for enzymatic synthesis components"),
  C("Ansa Biotechnologies",  "—",         "oligo","private","B","B","B","Enzymatic DNA synthesis; long oligos"),
  C("DNA Script",            "—",         "oligo","private","T","B","B","Enzymatic DNA printer (SYNTAX)"),
  C("Molecular Assemblies",  "—",         "oligo","private","T","B","B","Enzymatic DNA synthesis"),
  C("Camena Bioscience",     "—",         "oligo","private","T","T","T","Enzymatic synthesis; UK"),
  C("Touchlight Genetics",   "—",         "oligo","private","T","T","T","Doggybone DNA (dbDNA); plasmid alternative"),

  // ============ DNA SEQUENCING ============
  C("Pacific Biosciences",   "PACB",      "seq","public","T","T","T","HiFi long-read; reagent margins under pressure"),
  C("Oxford Nanopore",       "ONT.L",     "seq","public","T","T","T","Long-read portable sequencing"),
  C("10x Genomics",          "TXG",       "seq","public","T","T","T","Single-cell + spatial; reagent-rich consumables"),
  C("MGI Tech",              "688114.SS", "seq","public","T","T","T","BGI spin-out; cheap sequencing capacity"),
  C("Singular Genomics",     "OMIC",      "seq","public","T","T","T","Short-read; struggling vs Illumina/Element"),
  C("Quantum-Si",            "QSI",       "seq","public","T","T","T","Single-molecule protein sequencing"),
  C("Nautilus Biotechnology","NAUT",      "seq","public","T","T","T","Single-molecule proteomics platform"),
  C("Element Biosciences",   "—",         "seq","private","T","T","T","Avidity-based sequencing; Illumina challenger"),
  C("Ultima Genomics",       "—",         "seq","private","T","T","T","$100 genome platform"),

  // ============ MASS SPEC & ANALYTICAL ============
  C("Thermo Fisher Scientific","TMO",     "mass","public","T","T","T","Dominant in LC-MS; reagent + instrument empire"),
  C("Agilent Technologies",  "A",         "mass","public","T","T","T","LC-MS + chrom systems; AI-bio beneficiary"),
  C("Waters Corp",           "WAT",       "mass","public","T","T","T","HPLC + mass spec; merging with BD biosciences"),
  C("Bruker Corp",           "BRKR",      "mass","public","T","T","T","NMR + mass spec; cryo-EM crossover"),
  C("Shimadzu",              "7701.JP",   "mass","public","T","T","T","Japanese LC-MS + analytical"),
  C("Revvity (PerkinElmer)", "RVTY",      "mass","public","T","T","T","Analytical + life science reagents"),
  C("Mettler-Toledo",        "MTD",       "mass","public","N","N","N","Precision instrumentation"),

  // ============ LAB AUTOMATION ============
  C("Tecan Group",           "TECN.SW",   "auto","public","T","T","T","Liquid handling; capex cycle weighing"),
  C("Azenta Life Sciences",  "AZTA",      "auto","public","T","T","T","Sample mgmt + cold storage; multi-thesis"),
  C("Standard BioTools",     "LAB",       "auto","public","S","T","T","Fluidigm legacy + IsoPlexis merger"),
  C("Bio-Rad Laboratories",  "BIO",       "auto","public","T","T","T","Digital PCR + Western blot equipment"),
  C("Hamilton",              "—",         "auto","private","T","T","T","Premium liquid handling; private"),
  C("Eppendorf",             "—",         "auto","private","T","T","T","Family-owned; pipettes + bioprocessing"),
  C("Beckman Coulter",       "DHR",       "auto","public","T","T","T","Embedded in Danaher; flow + automation"),
  C("Opentrons",             "—",         "auto","private","T","T","T","Low-cost lab robotics"),
  C("Automata",              "—",         "auto","private","T","T","T","Modular lab automation; UK"),
  C("Strateos",              "—",         "auto","private","T","T","T","Cloud lab platform"),
  C("Emerald Cloud Lab",     "—",         "auto","private","T","T","T","Remote lab execution"),

  // ============ IMAGING & MICROSCOPY ============
  C("Carl Zeiss Meditec",    "AFX.DE",    "imaging","public","T","T","T","Listed Zeiss subsidiary; medical optics"),
  C("Olympus",               "7733.JP",   "imaging","public","T","T","T","Endoscopy + microscopy"),
  C("Evident",               "—",         "imaging","private","T","T","T","Olympus microscopy spin-out"),
  C("Nikon",                 "7731.JP",   "imaging","public","T","T","T","Microscopy + lithography legacy"),
  C("Leica Microsystems",    "DHR",       "imaging","public","T","T","T","Embedded in Danaher"),
  C("Carl Zeiss AG",         "—",         "imaging","private","B","B","B","Private parent; optical monopoly across EM/lithography"),

  // ============ BIOREACTORS ============
  C("Sartorius",             "SRT3.DE",   "bior","public","T","B","T","Single-use bioprocessing leader; cyclical pressure"),
  C("Sartorius Stedim",      "DIM.PA",    "bior","public","T","B","T","French listing of Sartorius bioprocess"),
  C("Cytiva",                "DHR",       "bior","public","T","B","T","Embedded in Danaher; bioreactors + Pall + chrom"),
  C("Repligen",              "RGEN",      "bior","public","T","B","T","Single-use process tech; protein A resins"),
  C("ABEC",                  "—",         "bior","private","T","T","T","Large-scale custom bioreactor systems"),
  C("Solaris Biotech",       "—",         "bior","private","T","T","T","Lab + pilot scale bioreactors"),
  C("Applikon (Getinge)",    "GETI-B.ST", "bior","public","T","T","T","Embedded in Getinge"),

  // ============ CHROMATOGRAPHY ============
  C("Merck KGaA",            "MKKGY",     "chrom","public","B","B","T","MilliporeSigma; the #1 reagent + chrom diversified play"),
  C("Tosoh Corp",            "4042.JP",   "chrom","public","T","T","T","Japanese chrom resins specialist"),
  C("Ecolab (Purolite)",     "ECL",       "chrom","public","T","T","T","Embedded resin business via Purolite acquisition"),
  C("Avantor",               "AVTR",      "chrom","public","T","T","T","Lab chemicals + bioprocessing"),

  // ============ FILL-FINISH ============
  C("West Pharmaceutical",   "WST",       "fill","public","T","B","T","Stoppers + closures; underrated bottleneck"),
  C("Stevanato Group",       "STVN",      "fill","public","T","B","T","Glass vials + drug delivery"),
  C("Gerresheimer",          "GXI.DE",    "fill","public","T","T","T","Glass + plastic primary packaging"),
  C("Schott",                "—",         "fill","private","B","B","T","Specialty glass for pharma; private"),
  C("Corning",               "GLW",       "fill","public","T","T","T","Valor glass + life science consumables"),
  C("AptarGroup",            "ATR",       "fill","public","T","T","T","Drug delivery systems"),

  // ============ COLD CHAIN ============
  C("Cryoport",              "CYRX",      "cold","public","T","B","B","Specialist cold-chain for cell/gene therapy"),
  C("Stirling Ultracold",    "—",         "cold","private","T","T","T","ULT freezers"),
  C("Cencora (Amerisource)", "COR",       "cold","public","N","N","N","World Courier specialty logistics"),
  C("UPS Healthcare",        "UPS",       "cold","public","N","N","N","Logistics arm"),
  C("Marken (UPS)",          "UPS",       "cold","public","N","N","N","Clinical trial logistics"),

  // ============ ★ SPECIALTY REAGENTS & ENZYMES (HBM EQUIVALENT) ============
  C("Bio-Techne",            "TECH",      "reagent","public","B","B","B","Highest-conviction public play on AI-bio reagent demand"),
  C("Thermo Fisher Scientific","TMO",     "reagent","public","B","B","B","Gibco/Invitrogen reagent empire; the diversified giant"),
  C("Danaher",               "DHR",       "reagent","public","B","B","B","Cytiva + IDT + Beckman + Aldevron + Abcam stack"),
  C("Merck KGaA",            "MKKGY",     "reagent","public","B","B","B","MilliporeSigma; the European Bio-Techne analogue"),
  C("Takara Bio",            "4974.JP",   "reagent","public","B","B","B","Asian polymerase + enzyme manufacturer"),
  C("Codexis",               "CDXS",      "reagent","public","T","B","B","Engineered enzymes; AI-designed protein leader"),
  C("Bio-Rad Laboratories",  "BIO",       "reagent","public","T","T","T","Antibody + PCR reagents; struggling"),
  C("Revvity",               "RVTY",      "reagent","public","T","T","T","Life science reagents post-PerkinElmer rebrand"),
  C("New England Biolabs",   "—",         "reagent","private","B","B","B","THE most critical reagent node; private"),
  C("Promega",               "—",         "reagent","private","B","B","B","Family-owned reagent producer"),
  C("Cell Signaling Technology","—",      "reagent","private","B","B","B","Antibody-based signaling reagents; private"),
  C("Sino Biological",       "—",         "reagent","private","T","T","B","Chinese recombinant protein leader"),
  C("ATCC",                  "—",         "reagent","private","T","T","T","Cell line repository; non-profit"),

  // ============ LNP COMPONENTS ============
  C("Croda International",   "CRDA.L",    "lnp","public","T","B","B","Avanti Polar Lipids; THE LNP play post-acquisition"),
  C("NOF Corporation",       "4403.JP",   "lnp","public","T","B","B","PEG-lipids; quiet Japanese monopoly"),
  C("Evonik Industries",     "EVK.DE",    "lnp","public","T","T","T","Lipid excipients + drug delivery"),
  C("Maravai LifeSciences",  "MRVI",      "lnp","public","T","T","T","CleanCap mRNA capping; struggling post-COVID"),
  C("Acuitas Therapeutics",  "—",         "lnp","private","B","B","B","Ionisable lipid IP (Moderna/Pfizer/BioNTech licensee)"),
  C("Polymun Scientific",    "—",         "lnp","private","T","T","T","Austrian LNP manufacturing"),
  C("Genevant Sciences",     "—",         "lnp","private","T","T","T","LNP delivery platform"),
  C("Precision NanoSystems", "DHR",       "lnp","public","T","T","T","NanoAssemblr platform inside Danaher"),

  // ============ CELL CULTURE MEDIA ============
  C("Thermo Fisher (Gibco)", "TMO",       "media","public","B","B","T","Gibco brand; the dominant media supplier"),
  C("Fujifilm Holdings",     "4901.JP",   "media","public","T","T","T","Irvine Scientific media + bioprocessing"),
  C("Merck KGaA",            "MKKGY",     "media","public","T","T","T","MilliporeSigma media"),
  C("Sartorius (Xell)",      "SRT3.DE",   "media","public","T","T","T","Xell media acquisition"),
  C("Lonza",                 "LONN.SW",   "media","public","T","T","T","Cell culture media + BioWhittaker"),
  C("HiMedia Laboratories",  "—",         "media","private","T","T","T","Indian media supplier"),

  // ============ AAV / VIRAL VECTOR INPUTS ============
  C("Oxford Biomedica",      "OXB.L",     "aav","public","T","B","B","UK viral vector CDMO; Lonza-style biology"),
  C("Aldevron (Danaher)",    "DHR",       "aav","public","B","B","B","Plasmid DNA + GMP mRNA leader inside Danaher"),
  C("Forge Biologics",       "—",         "aav","private","T","T","T","AAV CDMO; private (Ajinomoto)"),
  C("ProBio (GenScript)",    "1548.HK",   "aav","public","T","T","T","GenScript's CDMO arm"),
  C("Vigene Biosciences",    "—",         "aav","private","T","T","T","Viral vector CDMO"),
  C("Vibalogics (Recipharm)","—",         "aav","private","T","T","T","Viral vector CDMO"),

  // ============ ANTIBODY REAGENTS ============
  C("Bio-Techne (R&D)",      "TECH",      "ab","public","B","B","B","R&D Systems + Novus + Tocris antibody empire"),
  C("Abcam (Danaher)",       "DHR",       "ab","public","B","B","B","Acquired by Danaher 2023; recombinant antibody leader"),
  C("Revvity (BioLegend)",   "RVTY",      "ab","public","T","T","T","BioLegend antibody business"),
  C("Becton Dickinson",      "BDX",       "ab","public","T","T","T","Flow cytometry antibodies + reagents"),
  C("Jackson ImmunoResearch","—",         "ab","private","T","T","T","Secondary antibody specialist; private"),
  C("Cell Signaling Tech",   "—",         "ab","private","B","B","B","Phospho-specific antibody leader; private"),

  // ============ PLASMID DNA & RAW mRNA ============
  C("Maravai (TriLink)",     "MRVI",      "plasmid","public","T","B","B","CleanCap capping + modified NTPs"),
  C("Aldevron",              "DHR",       "plasmid","public","B","B","B","Largest GMP plasmid supplier; inside Danaher"),
  C("VGXI",                  "—",         "plasmid","private","T","T","T","Plasmid CDMO"),
  C("Nature Technology",     "DHR",       "plasmid","public","T","T","T","Plasmid backbone IP; Aldevron-owned"),
  C("Cobra Biologics (CRL)", "CRL",       "plasmid","public","T","T","T","Inside Charles River"),
  C("Hongene Biotech",       "—",         "plasmid","private","T","T","B","Chinese modified NTPs"),

  // ============ SPECIALTY CHEMICALS & SOLVENTS ============
  C("Avantor",               "AVTR",      "chem","public","T","T","T","Lab chemicals + ultrapure water"),
  C("Honeywell",              "HON",       "chem","public","S","S","N","HPLC solvents + research chemicals"),
  C("Air Liquide",           "AI.PA",     "chem","public","S","S","N","Industrial + medical gases"),
  C("Mitsubishi Chemical",   "4188.JP",   "chem","public","S","S","N","Specialty + life science chemicals"),
  C("BASF",                  "BASFY",     "chem","public","S","S","N","Pharma intermediates + excipients"),
  C("Sigma-Aldrich (Merck)", "MKKGY",     "chem","public","T","T","T","Inside Merck KGaA"),

  // ============ FERMENTATION INPUTS ============
  C("Novozymes (Novonesis)", "NSIS-B.CO", "fermentation","public","T","T","T","Enzyme manufacturer; Chr. Hansen merger"),
  C("Chr. Hansen (Novonesis)","NSIS-B.CO","fermentation","public","T","T","T","Microbial cultures; now Novonesis"),
  C("Ginkgo Bioworks",       "DNA",       "fermentation","public","T","T","T","Foundry strain engineering"),
  C("Amyris",                "—",         "fermentation","private","T","T","T","Bankrupt 2023; precision fermentation"),
  C("Evolva (Danstar)",      "—",         "fermentation","private","T","T","T","Precision fermentation; private"),
];

// ============ RATING CONFIG ============
const RATING_INFO = {
  B: {label:"Bottleneck", c:"#ef4444", bg:"rgba(239,68,68,0.12)", bd:"rgba(239,68,68,0.35)", desc:"Severely supply-constrained; pricing power high"},
  T: {label:"Tight",      c:"#f59e0b", bg:"rgba(245,158,11,0.12)", bd:"rgba(245,158,11,0.35)", desc:"Supply tight; some pricing leverage"},
  N: {label:"Normal",     c:"#10d98a", bg:"rgba(16,217,138,0.10)", bd:"rgba(16,217,138,0.30)", desc:"Adequate supply; no pricing leverage"},
  S: {label:"Soft",       c:"#64748b", bg:"rgba(100,116,139,0.10)", bd:"rgba(100,116,139,0.25)", desc:"Oversupply / weak demand"},
};

const STACK_INFO = {
  dm: {n:"Demand Stack",     desc:"Where the demand originates",        icon:Pill,         color:"#a78bfa"},
  op: {n:"Operations Stack", desc:"Synthesis, instruments, processing", icon:FlaskConical, color:"#2dd4bf"},
  mt: {n:"Materials Stack",  desc:"The physical inputs (chokepoints)",  icon:Atom,         color:"#f59e0b"},
};

// ============ COMPARISON DATA ============
const COMP_ROWS = [
  ["Critical bottleneck node",        "HBM + CoWoS advanced packaging",                "Specialty reagents/enzymes + oligo synthesis"],
  ["Buyer concentration",             "5 hyperscalers absorbing near-all supply",       "Thousands of biotech/pharma — distributed"],
  ["Demand shock speed",              "Violent — hyperscaler capex near-instantaneous", "Gradual — biological R&D scales over years"],
  ["Capital intensity to add supply", "Extreme ($10–20B per HBM fab, 3–5 years)",       "Moderate — enzyme plant is cheaper, faster"],
  ["Substitute availability",         "Near-zero in short run. No HBM3 alternative.",   "Partial — some reagents reformulated in 12–24 months"],
  ["Price signal",                    "Violent, immediate (600%+ DRAM surge in 2025)",  "Slow-burn, opaque — contract pricing"],
  ["Geographic concentration",        "Critical — Taiwan/South Korea single-point risk","More distributed; China controls fermentation"],
  ["Regulatory friction",             "Export controls (US-China chip rules)",          "GMP re-validation delays substitution 12–24 months"],
  ["Market recognition",              "Fully recognised — SK Hynix, Micron re-rated",   "Largely unrecognised — early innings. The alpha."],
];

const BOTTLENECK_NODES = [
  {color:"#ef4444", label:"Specialty reagents & enzymes → the HBM equivalent",
   text:"High-fidelity polymerases, restriction enzymes, T7 RNA polymerase, LNP ionisable lipids — produced by a small set of qualified manufacturers. Qualifying an alternative supplier in a GMP environment takes 12–24 months minimum. If AI-driven throughput scales 5–10×, these inputs face exactly the same demand shock / inelastic supply dynamic as HBM. Bio-Techne (TECH) and Merck KGaA (MilliporeSigma) are the most investable public versions; NEB is the most critical node but privately held."},
  {color:"#ef4444", label:"Oligo & gene synthesis → the CoWoS equivalent",
   text:"Synthesising DNA and RNA at scale is specialised, capital-intensive, and concentrated in 3–4 players (Twist, IDT/Danaher, GenScript). It converts AI-designed sequences into physical reality — exactly as CoWoS converts logic dies and HBM stacks into usable AI accelerators. Twist Bioscience (TWST) is the most direct public exposure; currently trading near cash value with the bottleneck thesis not yet priced in."},
  {color:"#f59e0b", label:"Bioprocessing components → advanced packaging T2",
   text:"Filtration resins, chromatography, single-use bioreactors — enabling components for scaled biologics manufacturing. Repligen (RGEN) and Sartorius (SRT3.DE) are the cleanest plays; both heavily beaten down post-2023 CDMO correction and now offer recovery + bottleneck optionality at compressed multiples."},
  {color:"#64748b", label:"Cold chain infrastructure → the power grid analogue",
   text:"ULT storage and specialist logistics is the physical infrastructure layer that scales slowly. Azenta (AZTA) is the only listed pure-play; it sits at the intersection of cold-chain and lab automation, making it a high-conviction multi-thesis name across this supply chain."},
];

const RISKS = [
  ["AI drug discovery underwhelms",       "If generative biology produces fewer near-term clinical candidates than hyped, the anticipated pull-through on consumables disappoints before it delivers."],
  ["Reagent supply more elastic than assumed", "Unlike HBM, some biological reagents can be reformulated or dual-sourced over 12–24 months. The bottleneck may be less durable than the semiconductor precedent."],
  ["China competitive pressure",          "Chinese reagent and synthesis companies (GenScript, MGI Tech, Sino Biological) could aggressively undercut Western suppliers. BIOSECURE Act risk cuts both ways."],
  ["Lumpy demand profile",                "AI drug discovery may produce candidates in waves rather than a smooth ramp — consumables pull-through would be similarly lumpy, creating timing risk."],
  ["Technology substitution",             "Cell-free synthesis, in-silico validation improvements, or lab-on-chip technologies could reduce the physical wet lab throughput required per candidate."],
];

// ============ COMPONENT ============
export default function WetLabSupplyChain() {
  const [tab, setTab] = useState("map");
  const [expanded, setExpanded] = useState({reagent:true, oligo:true});
  const [search, setSearch] = useState("");
  const [filterStatus, setFilterStatus] = useState("all");
  const [filterStack, setFilterStack] = useState("all");
  const [filterHorizon, setFilterHorizon] = useState("t0");
  const [selectedCo, setSelectedCo] = useState(null);

  const layersByStack = useMemo(() => {
    const out = {dm:[], op:[], mt:[]};
    Object.entries(LAYERS).forEach(([k,v]) => out[v.s].push([k,v]));
    Object.keys(out).forEach(s => out[s].sort((a,b) => a[1].o - b[1].o));
    return out;
  }, []);

  const companiesByLayer = useMemo(() => {
    const out = {};
    COMPANIES.forEach(c => {
      if (!out[c.l]) out[c.l] = [];
      out[c.l].push(c);
    });
    return out;
  }, []);

  const filteredOpps = useMemo(() => {
    return COMPANIES.filter(c => {
      if (c.k === "private") return false;
      const q = search.toLowerCase();
      if (q && !c.n.toLowerCase().includes(q) && !c.t.toLowerCase().includes(q) && !(c.note||"").toLowerCase().includes(q)) return false;
      if (filterStack !== "all" && LAYERS[c.l].s !== filterStack) return false;
      if (filterStatus !== "all" && c[filterHorizon] !== filterStatus) return false;
      return true;
    });
  }, [search, filterStatus, filterStack, filterHorizon]);

  const stats = useMemo(() => {
    const pub = COMPANIES.filter(c => c.k === "public");
    return {
      total: COMPANIES.length,
      public: pub.length,
      private: COMPANIES.length - pub.length,
      bottleneck: pub.filter(c => c.t0 === "B").length,
      tight: pub.filter(c => c.t0 === "T").length,
    };
  }, []);

  const toggleLayer = (k) => setExpanded(e => ({...e, [k]: !e[k]}));

  return (
    <div style={{background:"#07090f", color:"#e2e8f0", minHeight:"100vh", fontFamily:"'IBM Plex Sans', system-ui, sans-serif", fontSize:14}}>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@300;400;500;600&display=swap');
        * { box-sizing: border-box; }
        .mono { font-family: 'IBM Plex Mono', monospace; }
        .tab-btn { background: transparent; border: none; padding: 10px 18px; color: #64748b; cursor: pointer; font-family: 'IBM Plex Mono', monospace; font-size: 11px; letter-spacing: 0.12em; text-transform: uppercase; border-bottom: 2px solid transparent; transition: all 0.15s; }
        .tab-btn:hover { color: #94a3b8; }
        .tab-btn.active { color: #e2e8f0; border-bottom-color: #2dd4bf; }
        .layer-row { display: flex; align-items: center; padding: 14px 16px; cursor: pointer; border-bottom: 1px solid #1a2233; transition: background 0.1s; }
        .layer-row:hover { background: #0c1018; }
        .co-row { transition: background 0.1s; }
        .co-row:hover { background: rgba(45,212,191,0.04); }
        .rating-cell { display: inline-flex; align-items: center; justify-content: center; min-width: 24px; height: 22px; padding: 0 7px; border-radius: 4px; font-family: 'IBM Plex Mono', monospace; font-size: 10px; font-weight: 600; letter-spacing: 0.05em; }
        input, select { background: #0c1018; border: 1px solid #1e2a3d; color: #e2e8f0; padding: 8px 12px; border-radius: 6px; font-family: 'IBM Plex Sans', sans-serif; font-size: 13px; outline: none; }
        input:focus, select:focus { border-color: #2dd4bf; }
        .opp-row { display: grid; grid-template-columns: minmax(220px, 2fr) 90px 1fr 100px 100px 100px; gap: 12px; padding: 11px 16px; border-bottom: 1px solid #14202e; align-items: center; }
        .opp-row:hover { background: #0c1018; }
        .opp-row.header { background: #0c1018; border-bottom: 1px solid #2a3a52; font-family: 'IBM Plex Mono', monospace; font-size: 10px; letter-spacing: 0.1em; text-transform: uppercase; color: #64748b; }
        .opp-row.header:hover { background: #0c1018; }
        table.cmp { width: 100%; border-collapse: collapse; font-size: 12px; }
        table.cmp th, table.cmp td { padding: 12px 14px; text-align: left; vertical-align: top; border-bottom: 1px solid #1a2233; line-height: 1.6; }
        table.cmp th { background: #0c1018; font-family: 'IBM Plex Mono', monospace; font-size: 10px; letter-spacing: 0.1em; text-transform: uppercase; color: #94a3b8; font-weight: 500; }
        table.cmp td:first-child { color: #94a3b8; font-weight: 500; width: 26%; }
        @keyframes pulse-bot { 0%, 100% { opacity: 1; } 50% { opacity: 0.55; } }
      `}</style>

      {/* HEADER */}
      <div style={{background:"#0c1018", borderBottom:"1px solid #1e2a3d", padding:"20px 28px 16px"}}>
        <div className="mono" style={{fontSize:10, letterSpacing:"0.15em", textTransform:"uppercase", color:"#2dd4bf", marginBottom:6}}>
          AI-Bio Bottleneck Tracker · Wet Lab Supply Chain
        </div>
        <h1 style={{fontSize:22, fontWeight:600, color:"#e2e8f0", letterSpacing:"-0.03em", margin:0}}>
          The HBM/CoWoS of Biology
        </h1>
        <div style={{fontSize:12, color:"#94a3b8", marginTop:6}}>
          {stats.total} companies · {stats.public} public, {stats.private} private · {stats.bottleneck} priced as bottleneck today, {stats.tight} as tight
        </div>
      </div>

      {/* TABS */}
      <div style={{background:"#0c1018", borderBottom:"1px solid #1e2a3d", padding:"0 28px", display:"flex", gap:8}}>
        <button className={`tab-btn ${tab==="map"?"active":""}`} onClick={()=>setTab("map")}>Supply Chain Map</button>
        <button className={`tab-btn ${tab==="opp"?"active":""}`} onClick={()=>setTab("opp")}>Opportunity Board</button>
        <button className={`tab-btn ${tab==="summary"?"active":""}`} onClick={()=>setTab("summary")}>Thesis & Comparison</button>
      </div>

      <div style={{padding:"24px 28px", maxWidth:1280, margin:"0 auto"}}>

        {/* ============ MAP TAB ============ */}
        {tab === "map" && (
          <div>
            <div style={{display:"grid", gridTemplateColumns:"repeat(auto-fit, minmax(220px, 1fr))", gap:12, marginBottom:24}}>
              {Object.entries(RATING_INFO).map(([k, r]) => (
                <div key={k} style={{background:"#0c1018", border:`1px solid ${r.bd}`, borderLeft:`3px solid ${r.c}`, borderRadius:6, padding:"10px 12px"}}>
                  <div className="mono" style={{fontSize:10, letterSpacing:"0.1em", color:r.c, marginBottom:3}}>{r.label}</div>
                  <div style={{fontSize:11, color:"#94a3b8", lineHeight:1.5}}>{r.desc}</div>
                </div>
              ))}
            </div>

            {Object.entries(STACK_INFO).map(([sk, si]) => {
              const Icon = si.icon;
              return (
                <div key={sk} style={{marginBottom:28}}>
                  <div style={{display:"flex", alignItems:"center", gap:10, marginBottom:10, paddingBottom:8, borderBottom:`1px solid ${si.color}33`}}>
                    <Icon size={18} color={si.color} />
                    <div>
                      <div style={{fontSize:15, fontWeight:600, color:"#e2e8f0", letterSpacing:"-0.01em"}}>{si.n}</div>
                      <div style={{fontSize:11, color:"#64748b"}}>{si.desc}</div>
                    </div>
                  </div>

                  <div style={{background:"#0c1018", border:"1px solid #1e2a3d", borderRadius:8, overflow:"hidden"}}>
                    {layersByStack[sk].map(([k, v]) => {
                      const isOpen = expanded[k];
                      const cos = companiesByLayer[k] || [];
                      const pub = cos.filter(c => c.k==="public").length;
                      const priv = cos.length - pub;
                      return (
                        <div key={k}>
                          <div className="layer-row" onClick={()=>toggleLayer(k)}>
                            {isOpen ? <ChevronDown size={14} color="#64748b" /> : <ChevronRight size={14} color="#64748b" />}
                            {v.star && <Star size={13} color="#f59e0b" fill="#f59e0b" style={{marginLeft:6}} />}
                            <div style={{marginLeft:10, flex:1}}>
                              <div style={{fontSize:13, fontWeight:500, color:"#e2e8f0"}}>{v.n}</div>
                              <div style={{fontSize:11, color:"#64748b", marginTop:2}}>{v.d}</div>
                            </div>
                            <div className="mono" style={{fontSize:10, color:"#64748b", textAlign:"right"}}>
                              {pub} public{priv ? ` · ${priv} private` : ""}
                            </div>
                          </div>
                          {isOpen && (
                            <div style={{background:"#07090f", borderTop:"1px solid #14202e"}}>
                              <div className="mono" style={{display:"grid", gridTemplateColumns:"minmax(200px,2fr) 80px 1fr 60px 60px 60px", gap:12, padding:"8px 16px 6px 40px", fontSize:9, letterSpacing:"0.1em", textTransform:"uppercase", color:"#3d4f66", borderBottom:"1px solid #14202e"}}>
                                <div>Company</div><div>Ticker</div><div>Note</div><div style={{textAlign:"center"}}>Now</div><div style={{textAlign:"center"}}>26–28</div><div style={{textAlign:"center"}}>28+</div>
                              </div>
                              {cos.map((c, i) => (
                                <div key={i} className="co-row" style={{display:"grid", gridTemplateColumns:"minmax(200px,2fr) 80px 1fr 60px 60px 60px", gap:12, padding:"9px 16px 9px 40px", borderBottom:"1px solid #14202e", alignItems:"center", fontSize:12}}>
                                  <div style={{color:c.k==="private"?"#64748b":"#e2e8f0", display:"flex", alignItems:"center", gap:6}}>
                                    {c.k==="private" && <Lock size={10} />}
                                    {c.n}
                                  </div>
                                  <div className="mono" style={{fontSize:11, color:c.k==="private"?"#3d4f66":"#94a3b8"}}>{c.t}</div>
                                  <div style={{fontSize:11, color:"#64748b", lineHeight:1.4}}>{c.note}</div>
                                  {["t0","t1","t2"].map(h => {
                                    const r = RATING_INFO[c[h]];
                                    return (
                                      <div key={h} style={{textAlign:"center"}}>
                                        <span className="rating-cell" style={{background:r.bg, color:r.c, border:`1px solid ${r.bd}`}}>{c[h]}</span>
                                      </div>
                                    );
                                  })}
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* ============ OPPORTUNITY BOARD TAB ============ */}
        {tab === "opp" && (
          <div>
            <div style={{display:"grid", gridTemplateColumns:"2fr 1fr 1fr 1fr", gap:10, marginBottom:16}}>
              <div style={{position:"relative"}}>
                <Search size={14} style={{position:"absolute", top:11, left:11, color:"#64748b"}} />
                <input style={{paddingLeft:32, width:"100%"}} placeholder="Search company, ticker or note..." value={search} onChange={e=>setSearch(e.target.value)} />
              </div>
              <select value={filterStack} onChange={e=>setFilterStack(e.target.value)}>
                <option value="all">All stacks</option>
                <option value="dm">Demand</option>
                <option value="op">Operations</option>
                <option value="mt">Materials</option>
              </select>
              <select value={filterStatus} onChange={e=>setFilterStatus(e.target.value)}>
                <option value="all">All statuses</option>
                <option value="B">Bottleneck only</option>
                <option value="T">Tight</option>
                <option value="N">Normal</option>
                <option value="S">Soft</option>
              </select>
              <select value={filterHorizon} onChange={e=>setFilterHorizon(e.target.value)}>
                <option value="t0">Filter by: Now</option>
                <option value="t1">Filter by: 2026–28</option>
                <option value="t2">Filter by: 2028+</option>
              </select>
            </div>

            <div style={{fontSize:11, color:"#64748b", marginBottom:12, display:"flex", justifyContent:"space-between", alignItems:"center"}}>
              <span>{filteredOpps.length} public companies match filters</span>
              {(search||filterStatus!=="all"||filterStack!=="all") && (
                <button onClick={()=>{setSearch("");setFilterStatus("all");setFilterStack("all");}} style={{background:"transparent", border:"1px solid #2a3a52", color:"#94a3b8", padding:"4px 10px", borderRadius:4, cursor:"pointer", fontSize:11, display:"flex", alignItems:"center", gap:6}}>
                  <X size={11} /> Reset filters
                </button>
              )}
            </div>

            <div style={{background:"#0c1018", border:"1px solid #1e2a3d", borderRadius:8, overflow:"hidden"}}>
              <div className="opp-row header">
                <div>Company</div><div>Ticker</div><div>Layer</div>
                <div style={{textAlign:"center"}}>Now</div>
                <div style={{textAlign:"center"}}>2026–28</div>
                <div style={{textAlign:"center"}}>2028+</div>
              </div>
              {filteredOpps.map((c, i) => {
                const layer = LAYERS[c.l];
                const stackColor = STACK_INFO[layer.s].color;
                return (
                  <div key={i} className="opp-row" onClick={()=>setSelectedCo(c)} style={{cursor:"pointer"}}>
                    <div>
                      <div style={{color:"#e2e8f0", fontWeight:500, display:"flex", alignItems:"center", gap:6}}>
                        {layer.star && <Star size={11} color="#f59e0b" fill="#f59e0b" />}
                        {c.n}
                      </div>
                      <div style={{fontSize:10, color:"#64748b", marginTop:2}}>{c.note}</div>
                    </div>
                    <div className="mono" style={{fontSize:11, color:"#94a3b8"}}>{c.t}</div>
                    <div style={{fontSize:11, color:stackColor}}>{layer.n}</div>
                    {["t0","t1","t2"].map(h => {
                      const r = RATING_INFO[c[h]];
                      return (
                        <div key={h} style={{textAlign:"center"}}>
                          <span className="rating-cell" style={{background:r.bg, color:r.c, border:`1px solid ${r.bd}`}}>{c[h]}</span>
                        </div>
                      );
                    })}
                  </div>
                );
              })}
              {filteredOpps.length === 0 && (
                <div style={{padding:40, textAlign:"center", color:"#64748b", fontSize:13}}>No matches. Try adjusting filters.</div>
              )}
            </div>

            <div style={{marginTop:14, fontSize:10, color:"#3d4f66", fontStyle:"italic"}}>
              Public companies only · Private/inaccessible names shown on Supply Chain Map · Ratings approximate — not investment advice
            </div>
          </div>
        )}

        {/* ============ SUMMARY TAB ============ */}
        {tab === "summary" && (
          <div style={{maxWidth:900}}>
            <div style={{marginBottom:32}}>
              <h2 style={{fontSize:16, fontWeight:600, color:"#e2e8f0", marginBottom:12, paddingBottom:8, borderBottom:"1px solid #1e2a3d"}}>
                Core thesis: AI as the demand multiplier
              </h2>
              <p style={{fontSize:13, color:"#cbd5e1", lineHeight:1.75, marginBottom:14}}>
                AI is doing to biology what it previously did to compute: compressing the time from hypothesis to candidate by orders of magnitude. AlphaFold derivatives, generative biology platforms, and foundation models for drug design are accelerating the rate at which novel molecules enter physical validation. <strong style={{color:"#e2e8f0"}}>Every AI-designed protein, drug candidate, or gene therapy still has to be physically synthesised, expressed, purified, and validated.</strong>
              </p>
              <p style={{fontSize:13, color:"#cbd5e1", lineHeight:1.75, marginBottom:14}}>
                In semiconductors, the market initially focused on GPU designers (Nvidia) and only later recognised that the real pricing power was at the bottleneck node — SK Hynix (HBM), TSMC (CoWoS). The wet lab equivalent is identifying which reagent or synthesis capacity providers sit at the analogous chokepoint <em>before</em> the demand inflection becomes obvious. The semiconductor world gave a violent price signal. <strong style={{color:"#2dd4bf"}}>The wet lab world will give a slow boil</strong> — harder to detect, more likely to manifest as persistent supply tightness and sustained pricing power for speciality suppliers.
              </p>
              <p style={{fontSize:13, color:"#cbd5e1", lineHeight:1.75}}>
                <strong style={{color:"#e2e8f0"}}>Highest-conviction names:</strong> Bio-Techne (TECH), Repligen (RGEN), Twist Bioscience (TWST), Azenta (AZTA), Sartorius (SRT3.DE), Lonza (LONN.SW), Merck KGaA (MKKGY), Danaher (DHR) — most trading at discounts to historical multiples following the 2022–24 biotech/CDMO correction, while the AI-driven demand thesis is still emerging.
              </p>
            </div>

            <div style={{marginBottom:32}}>
              <h2 style={{fontSize:16, fontWeight:600, color:"#e2e8f0", marginBottom:12, paddingBottom:8, borderBottom:"1px solid #1e2a3d"}}>
                Side-by-side: Semiconductors vs Wet Lab
              </h2>
              <div style={{background:"#0c1018", border:"1px solid #1e2a3d", borderRadius:8, overflow:"hidden"}}>
                <table className="cmp">
                  <thead>
                    <tr>
                      <th>Dimension</th>
                      <th style={{color:"#60a5fa"}}>Semiconductors (recognised)</th>
                      <th style={{color:"#2dd4bf"}}>Wet Lab (emerging)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {COMP_ROWS.map((r, i) => (
                      <tr key={i}>
                        <td>{r[0]}</td>
                        <td style={{color:"#cbd5e1"}}>{r[1]}</td>
                        <td style={{color:"#cbd5e1"}}>{r[2]}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div style={{marginBottom:32}}>
              <h2 style={{fontSize:16, fontWeight:600, color:"#e2e8f0", marginBottom:14, paddingBottom:8, borderBottom:"1px solid #1e2a3d"}}>
                Bottleneck node analogies
              </h2>
              <div style={{display:"grid", gap:12}}>
                {BOTTLENECK_NODES.map((n, i) => (
                  <div key={i} style={{background:"#0c1018", border:"1px solid #1e2a3d", borderLeft:`3px solid ${n.color}`, borderRadius:6, padding:"14px 18px"}}>
                    <div style={{fontSize:13, fontWeight:600, color:n.color, marginBottom:8}}>{n.label}</div>
                    <div style={{fontSize:12, color:"#cbd5e1", lineHeight:1.7}}>{n.text}</div>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <h2 style={{fontSize:16, fontWeight:600, color:"#e2e8f0", marginBottom:14, paddingBottom:8, borderBottom:"1px solid #1e2a3d", display:"flex", alignItems:"center", gap:8}}>
                <AlertTriangle size={16} color="#f59e0b" /> Key risks to the thesis
              </h2>
              <div style={{display:"grid", gap:10}}>
                {RISKS.map((r, i) => (
                  <div key={i} style={{background:"#0c1018", border:"1px solid #1e2a3d", borderRadius:6, padding:"12px 16px"}}>
                    <div style={{fontSize:12, fontWeight:600, color:"#f87171", marginBottom:4}}>{r[0]}</div>
                    <div style={{fontSize:12, color:"#94a3b8", lineHeight:1.65}}>{r[1]}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* COMPANY DETAIL DRAWER */}
      {selectedCo && (
        <div onClick={()=>setSelectedCo(null)} style={{position:"fixed", inset:0, background:"rgba(0,0,0,0.6)", zIndex:50, display:"flex", justifyContent:"flex-end"}}>
          <div onClick={e=>e.stopPropagation()} style={{background:"#0c1018", width:420, maxWidth:"100%", borderLeft:"1px solid #2a3a52", padding:24, overflowY:"auto"}}>
            <div style={{display:"flex", justifyContent:"space-between", alignItems:"flex-start", marginBottom:16}}>
              <div>
                <div className="mono" style={{fontSize:10, letterSpacing:"0.1em", color:"#64748b", marginBottom:4}}>{LAYERS[selectedCo.l].n}</div>
                <div style={{fontSize:18, fontWeight:600, color:"#e2e8f0"}}>{selectedCo.n}</div>
                <div className="mono" style={{fontSize:12, color:"#94a3b8", marginTop:2}}>{selectedCo.t}</div>
              </div>
              <button onClick={()=>setSelectedCo(null)} style={{background:"transparent", border:"none", color:"#64748b", cursor:"pointer"}}><X size={18}/></button>
            </div>
            <div style={{fontSize:13, color:"#cbd5e1", lineHeight:1.7, marginBottom:20}}>{selectedCo.note}</div>
            <div style={{display:"grid", gridTemplateColumns:"1fr 1fr 1fr", gap:8, marginBottom:20}}>
              {[["Now","t0"],["2026–28","t1"],["2028+","t2"]].map(([label, key]) => {
                const r = RATING_INFO[selectedCo[key]];
                return (
                  <div key={key} style={{background:r.bg, border:`1px solid ${r.bd}`, borderRadius:6, padding:"10px 12px", textAlign:"center"}}>
                    <div className="mono" style={{fontSize:9, letterSpacing:"0.1em", color:"#64748b", marginBottom:4}}>{label}</div>
                    <div style={{fontSize:13, fontWeight:600, color:r.c}}>{r.label}</div>
                  </div>
                );
              })}
            </div>
            {selectedCo.t !== "—" && (
              <a href={`https://finance.yahoo.com/quote/${selectedCo.t}`} target="_blank" rel="noreferrer" style={{display:"inline-flex", alignItems:"center", gap:6, fontSize:12, color:"#2dd4bf", textDecoration:"none"}}>
                View on Yahoo Finance <ExternalLink size={11}/>
              </a>
            )}
          </div>
        </div>
      )}
    </div>
  );
}