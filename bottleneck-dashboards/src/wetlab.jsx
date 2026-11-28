import React, { useState, useEffect, useMemo } from 'react';
import { createRoot } from 'react-dom/client';
import { Search, RefreshCw, X, Pill, FlaskConical, Atom, AlertTriangle, ChevronDown, ChevronRight, Lock } from 'lucide-react';

// ============ LAYER DEFINITIONS ============
// stack: dm=demand, op=operations, mt=materials
const LAYERS = {
  pharma:        {n:"Big Pharma & End Demand",         s:"dm", o:1,  d:"The buyers writing the checks for AI-discovered molecules"},
  ai_disc:       {n:"AI Drug Discovery Platforms",     s:"dm", o:2,  d:"Generative biology + foundation models for drug design"},
  ai_found:      {n:"AI Bio Foundation Models",        s:"dm", o:3,  d:"Mostly private; the demand accelerant"},
  biotech:       {n:"Clinical-Stage Biotech",          s:"dm", o:4,  d:"Pipeline companies pulling reagents through trials"},
  cellgene:      {n:"Gene & Cell Therapy",             s:"dm", o:5,  d:"AAV, autologous CAR-T, base editing"},
  mrna:          {n:"mRNA & Vaccines",                 s:"dm", o:6,  d:"Sustained pull on LNPs, IVT enzymes, capping"},
  dx:            {n:"Diagnostics & MDx",               s:"dm", o:7,  d:"Sequencing, PCR, liquid biopsy as bulk reagent consumers"},
  cdmo:          {n:"CDMOs & CROs",                    s:"dm", o:8,  d:"The offload layer — Lonza, Catalent, WuXi"},

  oligo:         {n:"Oligo & Gene Synthesis",          s:"op", o:9,  d:"★ The CoWoS equivalent — converts AI sequences into physical DNA/RNA", star:true},
  seq:           {n:"DNA Sequencing Instruments",      s:"op", o:10, d:"NGS, long-read, single-cell platforms"},
  mass:          {n:"Mass Spec & Analytical",          s:"op", o:11, d:"LC-MS, NMR — analytical capacity for validation"},
  auto:          {n:"Lab Automation & Liquid Handling",s:"op", o:12, d:"Robotic platforms — the throughput multiplier"},
  imaging:       {n:"Imaging & Microscopy",            s:"op", o:13, d:"Electron, light-sheet, cryo-EM, high-content screening"},
  bior:          {n:"Bioreactors (Single-Use)",        s:"op", o:14, d:"SUB systems — the fab equivalent for biologics"},
  chrom:         {n:"Chromatography & Filtration",     s:"op", o:15, d:"Protein A resins, TFF — purification chokepoint"},
  fill:          {n:"Fill-Finish & Aseptic",           s:"op", o:16, d:"Vials, syringes, sterile fill capacity"},
  cold:          {n:"Cold Chain & Biostorage",         s:"op", o:17, d:"-80°C / cryo storage — the slow-scaling infrastructure layer"},

  reagent:       {n:"Specialty Reagents & Enzymes",    s:"mt", o:18, d:"★ The HBM equivalent — polymerases, restriction enzymes, T7 RNAP", star:true},
  lnp:           {n:"Lipid Nanoparticle Components",   s:"mt", o:19, d:"Ionisable lipids, PEG-lipids, cholesterol — concentrated supply"},
  media:         {n:"Cell Culture Media",              s:"mt", o:20, d:"Defined media, serum substitutes, supplements"},
  aav:           {n:"AAV & Viral Vector Inputs",       s:"mt", o:21, d:"Plasmids, helper viruses, producer cell lines"},
  ab:            {n:"Antibody Reagents",               s:"mt", o:22, d:"Primary/secondary antibodies, ELISA, flow cytometry"},
  plasmid:       {n:"Plasmid DNA & Raw mRNA",          s:"mt", o:23, d:"GMP plasmid, capping reagents (CleanCap), modified NTPs"},
  chem:          {n:"Specialty Chemicals & Solvents",  s:"mt", o:24, d:"Sigma-Aldrich, Avantor, HPLC-grade solvents"},
  fermentation:  {n:"Fermentation Inputs",             s:"mt", o:25, d:"Yeast/E. coli strains, growth factors — China-concentrated"},
};

// ============ COMPANY DATA ============
// Supply tightness (t0/t1/t2):   B=Bottleneck, T=Tight, N=Normal, S=Soft
// Priced-in (pt=thesis, pr=reagent): G=Alpha, A=Partial, R=Priced in, S=N/A
const C = (n,t,l,k,t0,t1,t2,note='',pt=null,pr=null) => ({n,t,l,k,t0,t1,t2,note,pt,pr});

const COMPANIES = [
  C("Eli Lilly",            "LLY",       "pharma","public","S","T","T","GLP-1 + AI partnerships; massive reagent/CDMO consumer","R","S"),
  C("Novo Nordisk",          "NVO",       "pharma","public","S","T","T","GLP-1 manufacturing pull-through","R","S"),
  C("Roche",                 "ROG.SW",    "pharma","public","S","T","T","Diagnostics + pharma; reagent insider via Roche Diagnostics","A","A"),
  C("Merck & Co",            "MRK",       "pharma","public","S","T","N","Major reagent consumer; AI partnerships with Exscientia","A","S"),
  C("Pfizer",                "PFE",       "pharma","public","S","T","N","Post-COVID consumable wind-down; AI biology investments","A","S"),
  C("Johnson & Johnson",     "JNJ",       "pharma","public","S","S","N","Diversified pull on reagents and devices","A","S"),
  C("AbbVie",                "ABBV",      "pharma","public","S","T","T","Post-Humira pipeline rebuild via AI bio partnerships","A","S"),
  C("AstraZeneca",           "AZN",       "pharma","public","S","T","T","Oncology + rare disease pipeline; large reagent consumer","A","S"),
  C("Bristol-Myers Squibb",  "BMY",       "pharma","public","S","S","N","Cell therapy capacity expansion","A","S"),
  C("Sanofi",                "SNY",       "pharma","public","S","T","N","mRNA platform via Translate Bio acquisition","A","S"),
  C("GSK",                   "GSK",       "pharma","public","S","S","N","Vaccines + specialty reagents pull","A","S"),
  C("Novartis",              "NVS",       "pharma","public","S","T","T","Radioligand + cell therapy capacity binds","A","S"),
  C("Takeda",                "TAK",       "pharma","public","S","S","N","Cell & gene therapy footprint","A","S"),
  C("Amgen",                 "AMGN",      "pharma","public","S","T","N","Biologics-heavy; bioreactor/chrom consumer","A","S"),
  C("Gilead Sciences",       "GILD",      "pharma","public","S","S","N","Cell therapy via Kite; reagent dependent","A","S"),
  C("Bayer",                 "BAYRY",     "pharma","public","S","S","N","Cell + gene therapy build-out via BlueRock, AskBio","A","S"),

  C("Recursion Pharma",      "RXRX",      "ai_disc","public","T","T","B","Imaging-based AI platform; consumes high-content reagents","R","S"),
  C("Schrödinger",           "SDGR",      "ai_disc","public","S","T","T","Physics-based + AI; software heavy, lab-light","R","S"),
  C("Relay Therapeutics",    "RLAY",      "ai_disc","public","T","T","T","Motion-based drug design; cryo-EM heavy","A","S"),
  C("AbCellera",             "ABCL",      "ai_disc","public","T","T","B","Antibody discovery — high antibody reagent pull","A","S"),
  C("Absci",                 "ABSI",      "ai_disc","public","T","B","B","Generative AI for protein design; AI-native","R","S"),
  C("Exscientia",            "EXAI",      "ai_disc","public","T","T","T","AI-first small molecule; Sanofi/BMS partnerships","A","S"),
  C("Lantern Pharma",        "LTRN",      "ai_disc","public","S","T","T","AI for oncology repositioning","A","S"),
  C("BenevolentAI",          "BAI.AS",    "ai_disc","public","S","T","T","Knowledge graph + AI; struggling commercially","G","S"),
  C("Verve Therapeutics",    "VERV",      "ai_disc","public","T","B","B","In vivo base editing — heavy LNP + enzyme pull","A","S"),

  C("Isomorphic Labs",       "—",         "ai_found","private","T","B","B","Alphabet subsidiary; AlphaFold commercial arm"),
  C("Generate Biomedicines", "—",         "ai_found","private","T","B","B","Generative biology; Flagship-backed"),
  C("EvolutionaryScale",     "—",         "ai_found","private","T","B","B","ESM3 protein language model"),
  C("Cradle Bio",            "—",         "ai_found","private","T","B","B","Generative protein design for industrial enzymes"),
  C("Profluent Bio",         "—",         "ai_found","private","T","B","B","Open-source protein design"),
  C("Inceptive",             "—",         "ai_found","private","T","B","B","RNA foundation models"),
  C("Insitro",               "—",         "ai_found","private","T","B","B","ML-driven drug discovery"),
  C("Xaira Therapeutics",    "—",         "ai_found","private","T","B","B","Foundation models for biology"),

  C("Vertex Pharmaceuticals", "VRTX",     "biotech","public","S","T","T","Cell therapy (Casgevy); reagent heavy","A","S"),
  C("Regeneron",             "REGN",      "biotech","public","S","T","N","Antibody platforms; reagent consumer","A","S"),
  C("Moderna",               "MRNA",      "biotech","public","T","B","B","Anchor LNP + IVT enzyme consumer","R","S"),
  C("BioNTech",              "BNTX",      "biotech","public","T","B","B","Same as Moderna; mRNA platform","R","S"),
  C("Alnylam",               "ALNY",      "biotech","public","T","T","T","siRNA — heavy oligo synthesis dependency","A","S"),
  C("Ionis Pharmaceuticals", "IONS",      "biotech","public","T","T","T","ASOs — oligo intensive","A","S"),
  C("Beam Therapeutics",     "BEAM",      "biotech","public","T","B","B","Base editing; LNP + enzyme dependent","A","S"),
  C("CRISPR Therapeutics",   "CRSP",      "biotech","public","T","T","T","Ex vivo CAR-T + Casgevy","A","S"),
  C("Intellia",              "NTLA",      "biotech","public","T","B","B","In vivo CRISPR — heavy LNP pull","A","S"),
  C("Editas Medicine",       "EDIT",      "biotech","public","T","T","T","Ex vivo + in vivo CRISPR","G","S"),
  C("Sarepta",               "SRPT",      "biotech","public","T","B","B","AAV-based DMD therapies; viral vector bound","A","S"),
  C("BioMarin",              "BMRN",      "biotech","public","T","T","N","Rare disease + AAV","A","S"),

  C("uniQure",               "QURE",      "cellgene","public","T","B","B","AAV gene therapy","A","S"),
  C("Sangamo Therapeutics",  "SGMO",      "cellgene","public","T","T","T","Zinc finger + AAV","G","S"),
  C("Adaptimmune",           "ADAP",      "cellgene","public","T","T","T","TCR-engineered T-cell therapies","G","S"),
  C("Solid Biosciences",     "SLDB",      "cellgene","public","T","B","B","DMD gene therapy","A","S"),
  C("2seventy bio",          "TSVT",      "cellgene","public","T","T","T","Oncology cell therapy","A","S"),
  C("Krystal Biotech",       "KRYS",      "cellgene","public","T","T","T","Topical HSV gene therapy","A","S"),
  C("Rocket Pharmaceuticals","RCKT",      "cellgene","public","T","B","B","AAV + lentiviral platform","A","S"),
  C("Ultragenyx",            "RARE",      "cellgene","public","T","T","T","AAV + ASO rare disease portfolio","A","S"),
  C("REGENXBIO",             "RGNX",      "cellgene","public","T","T","T","NAV AAV technology licensing","A","S"),

  C("CureVac",               "CVAC",      "mrna","public","T","T","T","mRNA platform; smaller scale","A","S"),
  C("Arcturus Therapeutics", "ARCT",      "mrna","public","T","T","T","Self-amplifying mRNA + LNP platform","A","S"),
  C("Replicate Bioscience",  "—",         "mrna","private","T","B","B","Self-replicating mRNA"),
  C("Strand Therapeutics",   "—",         "mrna","private","T","B","B","Programmable mRNA"),

  C("Illumina",              "ILMN",      "dx","public","S","T","T","Sequencing leader; sequencing reagents dominant share","R","A"),
  C("Abbott Laboratories",   "ABT",       "dx","public","S","S","N","Diversified diagnostics","A","S"),
  C("Becton Dickinson",      "BDX",       "dx","public","S","S","N","Flow cytometry, antibodies, fill-finish","A","A"),
  C("Hologic",               "HOLX",      "dx","public","S","S","N","Molecular diagnostics + women's health","A","S"),
  C("Quest Diagnostics",     "DGX",       "dx","public","S","S","N","Reference lab; reagent consumer","A","S"),
  C("Laboratory Corp",       "LH",        "dx","public","S","S","N","Reference lab","A","S"),
  C("Exact Sciences",        "EXAS",      "dx","public","S","T","T","Cologuard + MRD; reagent-heavy assays","A","S"),
  C("Natera",                "NTRA",      "dx","public","S","T","T","NIPT + Signatera; sequencing-heavy","R","S"),
  C("Guardant Health",       "GH",        "dx","public","S","T","T","Liquid biopsy; oligo + sequencing heavy","A","S"),

  C("Lonza",                 "LONN.SW",   "cdmo","public","T","B","B","Top-tier biologics CDMO; capacity-constrained","A","G"),
  C("Catalent",              "CTLT",      "cdmo","public","T","T","T","Now Novo-Holdings owned; AAV + fill-finish","A","A"),
  C("Samsung Biologics",     "207940.KS", "cdmo","public","T","T","T","Largest biologics capacity globally","A","G"),
  C("WuXi Biologics",        "2269.HK",   "cdmo","public","T","T","B","BIOSECURE Act overhang","A","A"),
  C("WuXi AppTec",           "2359.HK",   "cdmo","public","T","T","B","Same overhang; small molecule + biologics","A","A"),
  C("Charles River Labs",    "CRL",       "cdmo","public","T","T","T","Research models + CRO services","A","A"),
  C("IQVIA",                 "IQV",       "cdmo","public","N","N","N","Clinical CRO + data","A","S"),
  C("ICON plc",              "ICLR",      "cdmo","public","N","N","N","Clinical CRO post-PRA merger","A","S"),
  C("Syngene International", "SYNGENE.NS","cdmo","public","T","T","T","India-based CDMO; BIOSECURE beneficiary","A","G"),
  C("Evotec",                "EVT.DE",    "cdmo","public","T","T","T","Discovery CRO with AI partnerships","G","G"),
  C("Recipharm",             "—",         "cdmo","private","T","T","T","Sterile fill-finish CDMO"),

  C("Twist Bioscience",      "TWST",      "oligo","public","B","B","B","The most direct CoWoS analogue; silicon-based synthesis","A","G"),
  C("Danaher (IDT)",         "DHR",       "oligo","public","B","B","B","IDT is the largest oligo player; embedded in Danaher","R","A"),
  C("GenScript Biotech",     "1548.HK",   "oligo","public","B","B","T","Largest gene synthesis globally; BIOSECURE risk","A","A"),
  C("Eurofins Scientific",   "ERF.PA",    "oligo","public","T","T","T","Eurofins Genomics; European oligo capacity","A","A"),
  C("Telesis Bio",           "TBIO",      "oligo","public","T","T","T","Codex DNA; benchtop synthesis (BioXp)","G","G"),
  C("Ginkgo Bioworks",       "DNA",       "oligo","public","T","T","T","Foundry model; AI-bio platform play","A","A"),
  C("New England Biolabs",   "—",         "oligo","private","B","B","B","Critical for enzymatic synthesis components"),
  C("Ansa Biotechnologies",  "—",         "oligo","private","B","B","B","Enzymatic DNA synthesis; long oligos"),
  C("DNA Script",            "—",         "oligo","private","T","B","B","Enzymatic DNA printer (SYNTAX)"),
  C("Molecular Assemblies",  "—",         "oligo","private","T","B","B","Enzymatic DNA synthesis"),
  C("Camena Bioscience",     "—",         "oligo","private","T","T","T","Enzymatic synthesis; UK"),
  C("Touchlight Genetics",   "—",         "oligo","private","T","T","T","Doggybone DNA (dbDNA); plasmid alternative"),

  C("Pacific Biosciences",   "PACB",      "seq","public","T","T","T","HiFi long-read; reagent margins under pressure","A","A"),
  C("Oxford Nanopore",       "ONT.L",     "seq","public","T","T","T","Long-read portable sequencing","A","A"),
  C("10x Genomics",          "TXG",       "seq","public","T","T","T","Single-cell + spatial; reagent-rich consumables","A","A"),
  C("MGI Tech",              "688114.SS", "seq","public","T","T","T","BGI spin-out; cheap sequencing capacity","A","A"),
  C("Singular Genomics",     "OMIC",      "seq","public","T","T","T","Short-read; struggling vs Illumina/Element","G","G"),
  C("Quantum-Si",            "QSI",       "seq","public","T","T","T","Single-molecule protein sequencing","G","G"),
  C("Nautilus Biotechnology","NAUT",      "seq","public","T","T","T","Single-molecule proteomics platform","G","G"),
  C("Element Biosciences",   "—",         "seq","private","T","T","T","Avidity-based sequencing; Illumina challenger"),
  C("Ultima Genomics",       "—",         "seq","private","T","T","T","$100 genome platform"),

  C("Thermo Fisher Scientific","TMO",     "mass","public","T","T","T","Dominant in LC-MS; reagent + instrument empire","R","A"),
  C("Agilent Technologies",  "A",         "mass","public","T","T","T","LC-MS + chrom systems; AI-bio beneficiary","A","A"),
  C("Waters Corp",           "WAT",       "mass","public","T","T","T","HPLC + mass spec; merging with BD biosciences","A","A"),
  C("Bruker Corp",           "BRKR",      "mass","public","T","T","T","NMR + mass spec; cryo-EM crossover","A","G"),
  C("Shimadzu",              "7701.JP",   "mass","public","T","T","T","Japanese LC-MS + analytical","A","G"),
  C("Revvity (PerkinElmer)", "RVTY",      "mass","public","T","T","T","Analytical + life science reagents","A","A"),
  C("Mettler-Toledo",        "MTD",       "mass","public","N","N","N","Precision instrumentation","A","S"),

  C("Tecan Group",           "TECN.SW",   "auto","public","T","T","T","Liquid handling; capex cycle weighing","A","A"),
  C("Azenta Life Sciences",  "AZTA",      "auto","public","T","T","T","Sample mgmt + cold storage; multi-thesis","G","A"),
  C("Standard BioTools",     "LAB",       "auto","public","S","T","T","Fluidigm legacy + IsoPlexis merger","G","A"),
  C("Bio-Rad Laboratories",  "BIO",       "auto","public","T","T","T","Digital PCR + Western blot equipment","A","A"),
  C("Hamilton",              "—",         "auto","private","T","T","T","Premium liquid handling; private"),
  C("Eppendorf",             "—",         "auto","private","T","T","T","Family-owned; pipettes + bioprocessing"),
  C("Beckman Coulter",       "DHR",       "auto","public","T","T","T","Embedded in Danaher; flow + automation","R","A"),
  C("Opentrons",             "—",         "auto","private","T","T","T","Low-cost lab robotics"),
  C("Automata",              "—",         "auto","private","T","T","T","Modular lab automation; UK"),
  C("Strateos",              "—",         "auto","private","T","T","T","Cloud lab platform"),
  C("Emerald Cloud Lab",     "—",         "auto","private","T","T","T","Remote lab execution"),

  C("Carl Zeiss Meditec",    "AFX.DE",    "imaging","public","T","T","T","Listed Zeiss subsidiary; medical optics","A","A"),
  C("Olympus",               "7733.JP",   "imaging","public","T","T","T","Endoscopy + microscopy","A","G"),
  C("Evident",               "—",         "imaging","private","T","T","T","Olympus microscopy spin-out"),
  C("Nikon",                 "7731.JP",   "imaging","public","T","T","T","Microscopy + lithography legacy","A","G"),
  C("Leica Microsystems",    "DHR",       "imaging","public","T","T","T","Embedded in Danaher","R","A"),
  C("Carl Zeiss AG",         "—",         "imaging","private","B","B","B","Private parent; optical monopoly across EM/lithography"),

  C("Sartorius",             "SRT3.DE",   "bior","public","T","B","T","Single-use bioprocessing leader; cyclical pressure","A","G"),
  C("Sartorius Stedim",      "DIM.PA",    "bior","public","T","B","T","French listing of Sartorius bioprocess","A","G"),
  C("Cytiva",                "DHR",       "bior","public","T","B","T","Embedded in Danaher; bioreactors + Pall + chrom","R","A"),
  C("Repligen",              "RGEN",      "bior","public","T","B","T","Single-use process tech; protein A resins","A","G"),
  C("ABEC",                  "—",         "bior","private","T","T","T","Large-scale custom bioreactor systems"),
  C("Solaris Biotech",       "—",         "bior","private","T","T","T","Lab + pilot scale bioreactors"),
  C("Applikon (Getinge)",    "GETI-B.ST", "bior","public","T","T","T","Embedded in Getinge","A","A"),

  C("Merck KGaA",            "MKKGY",     "chrom","public","B","B","T","MilliporeSigma; the #1 reagent + chrom diversified play","A","G"),
  C("Tosoh Corp",            "4042.JP",   "chrom","public","T","T","T","Japanese chrom resins specialist","A","G"),
  C("Ecolab (Purolite)",     "ECL",       "chrom","public","T","T","T","Embedded resin business via Purolite acquisition","A","S"),
  C("Avantor",               "AVTR",      "chrom","public","T","T","T","Lab chemicals + bioprocessing","A","A"),

  C("West Pharmaceutical",   "WST",       "fill","public","T","B","T","Stoppers + closures; underrated bottleneck","A","A"),
  C("Stevanato Group",       "STVN",      "fill","public","T","B","T","Glass vials + drug delivery","A","A"),
  C("Gerresheimer",          "GXI.DE",    "fill","public","T","T","T","Glass + plastic primary packaging","A","A"),
  C("Schott",                "—",         "fill","private","B","B","T","Specialty glass for pharma; private"),
  C("Corning",               "GLW",       "fill","public","T","T","T","Valor glass + life science consumables","A","S"),
  C("AptarGroup",            "ATR",       "fill","public","T","T","T","Drug delivery systems","A","A"),

  C("Cryoport",              "CYRX",      "cold","public","T","B","B","Specialist cold-chain for cell/gene therapy","G","G"),
  C("Stirling Ultracold",    "—",         "cold","private","T","T","T","ULT freezers"),
  C("Cencora (Amerisource)", "COR",       "cold","public","N","N","N","World Courier specialty logistics","A","S"),
  C("UPS Healthcare",        "UPS",       "cold","public","N","N","N","Logistics arm","A","S"),
  C("Marken (UPS)",          "UPS",       "cold","public","N","N","N","Clinical trial logistics","A","S"),

  C("Bio-Techne",            "TECH",      "reagent","public","B","B","B","Highest-conviction public play on AI-bio reagent demand","A","G"),
  C("Thermo Fisher Scientific","TMO",     "reagent","public","B","B","B","Gibco/Invitrogen reagent empire; the diversified giant","R","A"),
  C("Danaher",               "DHR",       "reagent","public","B","B","B","Cytiva + IDT + Beckman + Aldevron + Abcam stack","R","A"),
  C("Merck KGaA",            "MKKGY",     "reagent","public","B","B","B","MilliporeSigma; the European Bio-Techne analogue","A","G"),
  C("Takara Bio",            "4974.JP",   "reagent","public","B","B","B","Asian polymerase + enzyme manufacturer","G","G"),
  C("Codexis",               "CDXS",      "reagent","public","T","B","B","Engineered enzymes; AI-designed protein leader","G","G"),
  C("Bio-Rad Laboratories",  "BIO",       "reagent","public","T","T","T","Antibody + PCR reagents; struggling","G","A"),
  C("Revvity",               "RVTY",      "reagent","public","T","T","T","Life science reagents post-PerkinElmer rebrand","A","A"),
  C("New England Biolabs",   "—",         "reagent","private","B","B","B","THE most critical reagent node; private"),
  C("Promega",               "—",         "reagent","private","B","B","B","Family-owned reagent producer"),
  C("Cell Signaling Technology","—",      "reagent","private","B","B","B","Antibody-based signaling reagents; private"),
  C("Sino Biological",       "—",         "reagent","private","T","T","B","Chinese recombinant protein leader"),
  C("ATCC",                  "—",         "reagent","private","T","T","T","Cell line repository; non-profit"),

  C("Croda International",   "CRDA.L",    "lnp","public","T","B","B","Avanti Polar Lipids; THE LNP play post-acquisition","A","G"),
  C("NOF Corporation",       "4403.JP",   "lnp","public","T","B","B","PEG-lipids; quiet Japanese monopoly","G","G"),
  C("Evonik Industries",     "EVK.DE",    "lnp","public","T","T","T","Lipid excipients + drug delivery","A","A"),
  C("Maravai LifeSciences",  "MRVI",      "lnp","public","T","T","T","CleanCap mRNA capping; struggling post-COVID","G","A"),
  C("Acuitas Therapeutics",  "—",         "lnp","private","B","B","B","Ionisable lipid IP (Moderna/Pfizer/BioNTech licensee)"),
  C("Polymun Scientific",    "—",         "lnp","private","T","T","T","Austrian LNP manufacturing"),
  C("Genevant Sciences",     "—",         "lnp","private","T","T","T","LNP delivery platform"),
  C("Precision NanoSystems", "DHR",       "lnp","public","T","T","T","NanoAssemblr platform inside Danaher","R","A"),

  C("Thermo Fisher (Gibco)", "TMO",       "media","public","B","B","T","Gibco brand; the dominant media supplier","R","A"),
  C("Fujifilm Holdings",     "4901.JP",   "media","public","T","T","T","Irvine Scientific media + bioprocessing","A","A"),
  C("Merck KGaA",            "MKKGY",     "media","public","T","T","T","MilliporeSigma media","A","G"),
  C("Sartorius (Xell)",      "SRT3.DE",   "media","public","T","T","T","Xell media acquisition","A","G"),
  C("Lonza",                 "LONN.SW",   "media","public","T","T","T","Cell culture media + BioWhittaker","A","G"),
  C("HiMedia Laboratories",  "—",         "media","private","T","T","T","Indian media supplier"),

  C("Oxford Biomedica",      "OXB.L",     "aav","public","T","B","B","UK viral vector CDMO; Lonza-style biology","G","G"),
  C("Aldevron (Danaher)",    "DHR",       "aav","public","B","B","B","Plasmid DNA + GMP mRNA leader inside Danaher","R","A"),
  C("Forge Biologics",       "—",         "aav","private","T","T","T","AAV CDMO; private (Ajinomoto)"),
  C("ProBio (GenScript)",    "1548.HK",   "aav","public","T","T","T","GenScript's CDMO arm","A","A"),
  C("Vigene Biosciences",    "—",         "aav","private","T","T","T","Viral vector CDMO"),
  C("Vibalogics (Recipharm)","—",         "aav","private","T","T","T","Viral vector CDMO"),

  C("Bio-Techne (R&D)",      "TECH",      "ab","public","B","B","B","R&D Systems + Novus + Tocris antibody empire","A","G"),
  C("Abcam (Danaher)",       "DHR",       "ab","public","B","B","B","Acquired by Danaher 2023; recombinant antibody leader","R","A"),
  C("Revvity (BioLegend)",   "RVTY",      "ab","public","T","T","T","BioLegend antibody business","A","A"),
  C("Becton Dickinson",      "BDX",       "ab","public","T","T","T","Flow cytometry antibodies + reagents","A","A"),
  C("Jackson ImmunoResearch","—",         "ab","private","T","T","T","Secondary antibody specialist; private"),
  C("Cell Signaling Tech",   "—",         "ab","private","B","B","B","Phospho-specific antibody leader; private"),

  C("Maravai (TriLink)",     "MRVI",      "plasmid","public","T","B","B","CleanCap capping + modified NTPs","G","A"),
  C("Aldevron",              "DHR",       "plasmid","public","B","B","B","Largest GMP plasmid supplier; inside Danaher","R","A"),
  C("VGXI",                  "—",         "plasmid","private","T","T","T","Plasmid CDMO"),
  C("Nature Technology",     "DHR",       "plasmid","public","T","T","T","Plasmid backbone IP; Aldevron-owned","R","A"),
  C("Cobra Biologics (CRL)", "CRL",       "plasmid","public","T","T","T","Inside Charles River","A","A"),
  C("Hongene Biotech",       "—",         "plasmid","private","T","T","B","Chinese modified NTPs"),

  C("Avantor",               "AVTR",      "chem","public","T","T","T","Lab chemicals + ultrapure water","A","A"),
  C("Honeywell",             "HON",       "chem","public","S","S","N","HPLC solvents + research chemicals","A","S"),
  C("Air Liquide",           "AI.PA",     "chem","public","S","S","N","Industrial + medical gases","A","S"),
  C("Mitsubishi Chemical",   "4188.JP",   "chem","public","S","S","N","Specialty + life science chemicals","A","S"),
  C("BASF",                  "BASFY",     "chem","public","S","S","N","Pharma intermediates + excipients","A","S"),
  C("Sigma-Aldrich (Merck)", "MKKGY",     "chem","public","T","T","T","Inside Merck KGaA","A","G"),

  C("Novozymes (Novonesis)", "NSIS-B.CO", "fermentation","public","T","T","T","Enzyme manufacturer; Chr. Hansen merger","A","A"),
  C("Chr. Hansen (Novonesis)","NSIS-B.CO","fermentation","public","T","T","T","Microbial cultures; now Novonesis","A","A"),
  C("Ginkgo Bioworks",       "DNA",       "fermentation","public","T","T","T","Foundry strain engineering","A","A"),
  C("Amyris",                "—",         "fermentation","private","T","T","T","Bankrupt 2023; precision fermentation"),
  C("Evolva (Danstar)",      "—",         "fermentation","private","T","T","T","Precision fermentation; private"),
];

// ============ META ============
const RATING_META = {
  G: {label:"Alpha — Bottleneck not priced in", color:"#10b981", bg:"bg-emerald-500/15", text:"text-emerald-400", border:"border-emerald-500/40", dot:"bg-emerald-500"},
  A: {label:"Partly priced in",                color:"#f59e0b", bg:"bg-amber-500/15",   text:"text-amber-400",   border:"border-amber-500/40",   dot:"bg-amber-500"},
  R: {label:"Priced in",                       color:"#f43f5e", bg:"bg-rose-500/15",    text:"text-rose-400",    border:"border-rose-500/40",    dot:"bg-rose-500"},
  S: {label:"Not a picks-and-shovels play",    color:"#64748b", bg:"bg-slate-500/15",   text:"text-slate-400",   border:"border-slate-600/40",   dot:"bg-slate-500"},
  P: {label:"Private / inaccessible",          color:"#3f3f46", bg:"bg-zinc-700/40",    text:"text-zinc-400",    border:"border-zinc-600/40",    dot:"bg-zinc-600"},
};

const TIGHTNESS_META = {
  B: {label:"Bottleneck", text:"text-rose-400",   bg:"bg-rose-500/15",   border:"border-rose-500/40"},
  T: {label:"Tight",      text:"text-amber-400",  bg:"bg-amber-500/15",  border:"border-amber-500/40"},
  N: {label:"Normal",     text:"text-emerald-400",bg:"bg-emerald-500/15",border:"border-emerald-500/40"},
  S: {label:"Soft",       text:"text-slate-400",  bg:"bg-slate-500/15",  border:"border-slate-600/40"},
};

const STACK_META = {
  dm: {name:"Demand Stack",     icon:Pill,         color:"text-purple-400"},
  op: {name:"Operations Stack", icon:FlaskConical, color:"text-teal-400"},
  mt: {name:"Materials Stack",  icon:Atom,         color:"text-amber-400"},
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
  if (m === 0) return "Private";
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

// ============ BRIDGE ============
async function refreshTicker(ticker) {
  const res = await fetch(`/quote/${encodeURIComponent(ticker)}`);
  if (!res.ok) throw new Error(`Bridge error ${res.status}`);
  const data = await res.json();
  if (data.error) throw new Error(data.error);
  return data;
}

// ============ MAIN ============
export default function App() {
  const [view, setView] = useState("map");
  const [selectedCo, setSelectedCo] = useState(null);
  const [expandedLayer, setExpandedLayer] = useState(null);
  const [search, setSearch] = useState("");
  const [filterRating, setFilterRating] = useState("all");
  const [filterDim, setFilterDim] = useState("pt"); // pt | pr
  const [filterStack, setFilterStack] = useState("all");
  const [liveData, setLiveData] = useState(() => {
    try {
      const stored = localStorage.getItem('wetlabLiveData');
      return stored ? JSON.parse(stored) : {};
    } catch { return {}; }
  });
  useEffect(() => {
    try { localStorage.setItem('wetlabLiveData', JSON.stringify(liveData)); }
    catch (e) { console.warn('localStorage write failed', e); }
  }, [liveData]);
  const [loadingTickers, setLoadingTickers] = useState({});
  const [errors, setErrors] = useState({});
  const [sortBy, setSortBy] = useState("mcap");
  const [sortDir, setSortDir] = useState("desc");
  const [batchProgress, setBatchProgress] = useState(null);

  const handleRefresh = async (co) => {
    if (co.t === "—") return;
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
    const targets = cos.filter(c => c.k === "public" && c.t !== "—" && !seen.has(c.t) && seen.add(c.t));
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

  // Filtered list for board view + refresh count
  const filtered = useMemo(() => {
    const out = COMPANIES.filter(c => {
      if (c.k === "private") return false;
      if (filterRating !== "all" && c[filterDim] !== filterRating) return false;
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
      if (sortBy === "rating") {
        const order = {G:0, A:1, R:2, S:3, P:4};
        return ((order[a[filterDim]] ?? 5) - (order[b[filterDim]] ?? 5)) * dir;
      }
      return 0;
    });
    return out;
  }, [filterRating, filterDim, filterStack, search, sortBy, sortDir, liveData]);

  const stats = useMemo(() => {
    const dim = filterDim;
    return {
      green: COMPANIES.filter(c => c.k === "public" && c[dim] === "G").length,
      amber: COMPANIES.filter(c => c.k === "public" && c[dim] === "A").length,
      red:   COMPANIES.filter(c => c.k === "public" && c[dim] === "R").length,
      total: COMPANIES.length,
    };
  }, [filterDim]);

  const byLayer = useMemo(() => {
    const g = {};
    COMPANIES.forEach(c => { if (!g[c.l]) g[c.l] = []; g[c.l].push(c); });
    return g;
  }, []);

  const dimLabel = {pt: "Thesis priced-in", pr: "Reagent picks-and-shovels priced-in"};

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100" style={{fontFamily: "system-ui, -apple-system, sans-serif"}}>
      {/* HEADER */}
      <div className="border-b border-slate-800 bg-slate-900/50 backdrop-blur sticky top-0 z-10">
        <div className="max-w-[1600px] mx-auto px-4 py-3">
          <div className="flex items-center justify-between flex-wrap gap-3">
            <div>
              <h1 className="text-lg font-bold tracking-tight">Wet Lab Supply Chain Bottleneck Hunter</h1>
              <div className="text-xs text-slate-400 mt-0.5 flex items-center gap-2">
                <AlertTriangle className="w-3 h-3 text-amber-500" />
                The HBM/CoWoS of biology — hit refresh on any company for live data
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

          {/* STATS BAR */}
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
              {[{k:"pt", l:"Thesis"}, {k:"pr", l:"Reagent"}].map(d => (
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
              <span className="text-slate-500 mr-1">Stack:</span>
              {[{k:"all", l:"All"}, {k:"dm", l:"Demand"}, {k:"op", l:"Operations"}, {k:"mt", l:"Materials"}].map(s => (
                <button key={s.k} onClick={() => setFilterStack(s.k)}
                  className={`px-2 py-1 rounded text-xs ${filterStack===s.k ? "bg-slate-700 text-white" : "bg-slate-800/40 text-slate-400 hover:text-white"}`}>
                  {s.l}
                </button>
              ))}
            </div>
          </div>

          {/* Data source */}
          <div className="text-[10px] text-slate-500 mt-2 flex items-center gap-2 flex-wrap">
            <span>Data source:</span>
            <span className="text-emerald-400 font-mono">● Local bridge (yfinance)</span>
            {Object.keys(liveData).length > 0 && (
              <button onClick={() => {
                if (confirm('Clear all cached live data?')) {
                  setLiveData({});
                  localStorage.removeItem('wetlabLiveData');
                }
              }} className="text-slate-500 hover:text-rose-400 underline underline-offset-2 cursor-pointer">
                clear cached data ({Object.keys(liveData).length} tickers)
              </button>
            )}
          </div>
        </div>
      </div>

      {/* MAIN CONTENT */}
      <div className="max-w-[1600px] mx-auto px-4 py-4">
        {view === "map" && (
          <MapView layers={LAYERS} byLayer={byLayer} expandedLayer={expandedLayer} setExpandedLayer={setExpandedLayer}
                   setSelectedCo={setSelectedCo} filterDim={filterDim} filterStack={filterStack} filterRating={filterRating}
                   search={search} liveData={liveData} />
        )}
        {view === "board" && (
          <BoardView companies={filtered} setSelectedCo={setSelectedCo} liveData={liveData}
                     sortBy={sortBy} setSortBy={setSortBy} sortDir={sortDir} setSortDir={setSortDir}
                     filterDim={filterDim} dimLabel={dimLabel[filterDim]} />
        )}
        {view === "thesis" && <ThesisView />}
      </div>

      {/* MODAL */}
      {selectedCo && (
        <CompanyModal co={selectedCo} onClose={() => setSelectedCo(null)} liveData={liveData[selectedCo.t]}
                      loading={loadingTickers[selectedCo.t]} error={errors[selectedCo.t]}
                      onRefresh={() => handleRefresh(selectedCo)} layers={LAYERS} />
      )}
    </div>
  );
}

// ============ MAP VIEW ============
function MapView({layers, byLayer, expandedLayer, setExpandedLayer, setSelectedCo, filterDim, filterStack, filterRating, search, liveData}) {
  const stacks = ["dm", "op", "mt"];
  const visibleStacks = filterStack === "all" ? stacks : [filterStack];

  const matchesFilters = (c) => {
    if (c.k === "private") return false;
    if (filterRating !== "all" && c[filterDim] !== filterRating) return false;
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
                          {layer.star && <span className="text-amber-400">★</span>}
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
  const price = liveData?.price;
  const cur = liveData?.currency;
  const y1 = liveData?.returns?.y1;
  const isLive = !!liveData;

  return (
    <button onClick={() => setSelectedCo(co)}
      className="w-full px-3 py-2 flex items-center gap-2 hover:bg-slate-800/30 transition text-left">
      <div className={`w-1.5 h-1.5 rounded-full shrink-0 ${meta.dot}`}></div>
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
              const live = liveData[c.t];
              const price = live?.price;
              const cur = live?.currency;
              const y1 = live?.returns?.y1;
              const y3 = live?.returns?.y3;
              return (
                <tr key={c.t + c.l} onClick={() => setSelectedCo(c)} className="hover:bg-slate-800/30 cursor-pointer transition">
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-1.5">
                      <div className={`w-1.5 h-1.5 rounded-full ${meta.dot}`}></div>
                      <span className={`text-[10px] ${meta.text}`}>{rating === "G" ? "Alpha" : rating === "A" ? "Partial" : rating === "R" ? "Priced" : "—"}</span>
                    </div>
                  </td>
                  <td className="px-2 py-2 font-mono font-semibold">{c.t}</td>
                  <td className="px-2 py-2 text-slate-200">{tickerFlag(c.t)} {c.n}</td>
                  <td className="px-2 py-2 text-[10px] text-slate-400">{LAYERS[c.l]?.n}</td>
                  <td className="px-2 py-2 text-right">{fmtMcap(live?.marketCap)}</td>
                  <td className="px-2 py-2 text-right">{fmtPrice(price, cur)}{live && <span className="text-emerald-500 ml-0.5">●</span>}</td>
                  <td className={`px-2 py-2 text-right ${y1 == null ? "text-slate-600" : y1 >= 0 ? "text-emerald-400" : "text-rose-400"}`}>{fmtPct(y1)}</td>
                  <td className={`px-2 py-2 text-right ${y3 == null ? "text-slate-600" : y3 >= 0 ? "text-emerald-400" : "text-rose-400"}`}>{fmtPct(y3)}</td>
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
  const isPrivate = co.k === "private" || co.t === "—";
  const price = liveData?.price;
  const cur = liveData?.currency;
  const mc = liveData?.marketCap;
  const rt = liveData?.returns ?? {m1: null, m3: null, y1: null, y3: null, y5: null};
  const peFwd = liveData?.peFwd;
  const peTtm = liveData?.peTtm;
  const evs = liveData?.evSales;
  const evb = liveData?.evEbitda;

  return (
    <div className="fixed inset-0 z-20 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-slate-900 border border-slate-700 rounded-lg max-w-2xl w-full max-h-[90vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
        <div className="sticky top-0 bg-slate-900 border-b border-slate-800 px-5 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3 min-w-0">
            <div className="font-mono text-base font-bold">{co.t}</div>
            <div className="text-slate-300 truncate">{tickerFlag(co.t)} {co.n}</div>
          </div>
          <div className="flex items-center gap-2">
            {!isPrivate && (
              <button onClick={onRefresh} disabled={loading}
                className="flex items-center gap-1.5 px-2.5 py-1 bg-emerald-600/20 hover:bg-emerald-600/30 disabled:opacity-50 border border-emerald-600/40 rounded text-xs text-emerald-400 transition">
                <RefreshCw className={`w-3 h-3 ${loading ? "animate-spin" : ""}`} />
                {loading ? "Fetching…" : "Refresh live"}
              </button>
            )}
            <button onClick={onClose} className="p-1 hover:bg-slate-800 rounded">
              <X className="w-4 h-4 text-slate-400" />
            </button>
          </div>
        </div>

        <div className="p-5 space-y-4">
          {/* Stack + Layer badges */}
          <div className="flex items-center gap-2 flex-wrap">
            <div className={`px-2 py-0.5 rounded text-[10px] ${STACK_META[layers[co.l]?.s]?.color} bg-slate-800/60`}>
              {STACK_META[layers[co.l]?.s]?.name}
            </div>
            <div className="px-2 py-0.5 rounded text-[10px] text-slate-300 bg-slate-800/60">
              {layers[co.l]?.n}
            </div>
            {layers[co.l]?.star && (
              <div className="px-2 py-0.5 rounded text-[10px] text-amber-400 bg-amber-500/10 border border-amber-500/30">★ Bottleneck layer</div>
            )}
          </div>

          {isPrivate && (
            <div className="bg-zinc-800/40 border border-zinc-700 rounded-md p-3 flex items-center gap-2">
              <Lock className="w-4 h-4 text-zinc-400" />
              <div className="text-xs text-zinc-300">Private company — no public investment vehicle. Listed for supply-chain completeness.</div>
            </div>
          )}

          {/* Two priced-in ratings (pt, pr) */}
          {!isPrivate && (co.pt || co.pr) && (
            <div className="grid grid-cols-2 gap-2">
              {[
                {k:"pt", label:"Thesis (AI-bio narrative)"},
                {k:"pr", label:"Reagent (picks-and-shovels)"},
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
          )}

          {/* Thesis */}
          <div>
            <div className="text-[10px] uppercase tracking-wide text-slate-500 mb-1">Thesis</div>
            <div className="text-sm text-slate-200 leading-relaxed">{co.note}</div>
          </div>

          {/* Supply tightness trajectory (replaces supply chain network) */}
          <div>
            <div className="text-[10px] uppercase tracking-wide text-slate-500 mb-1">Supply tightness trajectory</div>
            <div className="grid grid-cols-3 gap-2">
              {[
                {k:"t0", label:"Now"},
                {k:"t1", label:"2026-28"},
                {k:"t2", label:"2028+"},
              ].map(d => {
                const r = co[d.k];
                const m = TIGHTNESS_META[r] || TIGHTNESS_META.S;
                return (
                  <div key={d.k} className={`border rounded-md p-2 ${m.bg} ${m.border}`}>
                    <div className="text-[9px] uppercase tracking-wide text-slate-400 mb-1">{d.label}</div>
                    <div className={`text-xs font-semibold ${m.text}`}>{m.label}</div>
                  </div>
                );
              })}
            </div>
          </div>

          {!isPrivate && (
            <>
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
            </>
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
          AI is doing to biology what it previously did to compute: compressing the time from hypothesis to candidate by orders of magnitude. Every AI-designed protein, drug candidate, or gene therapy still has to be physically synthesised, expressed, purified, and validated — and the pricing power sits with the picks-and-shovels suppliers at the bottleneck nodes.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mt-4">
          <div className="bg-slate-800/40 border border-slate-700 rounded-md p-3">
            <div className="text-purple-400 font-semibold text-xs mb-1">1. Demand stack</div>
            <div className="text-[11px] text-slate-400">Big pharma, AI drug discovery platforms, clinical-stage biotech — the buyers. Mostly priced in (e.g. LLY) or hype-driven (e.g. RXRX).</div>
          </div>
          <div className="bg-slate-800/40 border border-slate-700 rounded-md p-3">
            <div className="text-teal-400 font-semibold text-xs mb-1">2. Operations stack</div>
            <div className="text-[11px] text-slate-400">Oligo synthesis (the CoWoS), sequencing, mass spec, automation, bioreactors, chromatography, fill-finish, cold chain. The throughput layer.</div>
          </div>
          <div className="bg-slate-800/40 border border-slate-700 rounded-md p-3">
            <div className="text-amber-400 font-semibold text-xs mb-1">3. Materials stack</div>
            <div className="text-[11px] text-slate-400">Specialty reagents (the HBM), LNPs, media, AAV inputs, antibodies, plasmids — the chokepoint where pricing power compounds.</div>
          </div>
        </div>
      </div>

      <div className="bg-slate-900/40 border border-slate-800 rounded-lg p-6">
        <h2 className="text-lg font-bold text-white mb-3">How "priced in" is determined</h2>
        <p className="text-slate-300 text-[11px] leading-relaxed mb-4">
          Each public name carries two priced-in ratings. <strong className="text-emerald-400">Thesis priced-in</strong> asks whether the broad AI-bio narrative is reflected in the multiple and sentiment. <strong className="text-emerald-400">Reagent priced-in</strong> is more specific: does the market recognise this name as a picks-and-shovels beneficiary of the AI-driven reagent/synthesis bottleneck? Many incumbents have the AI story partly in the multiple but the specific bottleneck mechanism is not — that's where the alpha sits.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-5">
          <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-md p-3">
            <div className="text-emerald-400 font-semibold text-xs mb-1.5">🟢 Alpha — not priced in</div>
            <div className="text-[10px] text-slate-300 leading-relaxed">Real bottleneck position. Multiple at or below historical. Coverage thin, stock flat-to-down post-2023, or conglomerate structure obscures the exposure.</div>
          </div>
          <div className="bg-amber-500/10 border border-amber-500/30 rounded-md p-3">
            <div className="text-amber-400 font-semibold text-xs mb-1.5">🟡 Partly priced in</div>
            <div className="text-[10px] text-slate-300 leading-relaxed">Bottleneck recognized. Multiple has expanded but not to peak. Stock has moved but not multi-bagged. Further upside requires the thesis to play out longer.</div>
          </div>
          <div className="bg-rose-500/10 border border-rose-500/30 rounded-md p-3">
            <div className="text-rose-400 font-semibold text-xs mb-1.5">🔴 Fully priced in</div>
            <div className="text-[10px] text-slate-300 leading-relaxed">Consensus thesis. Multiple at or above peak. Stock has multi-bagged. Sell-side bullish. Further upside requires beat-and-raise; downside on any slip.</div>
          </div>
        </div>

        <div className="text-[11px] text-slate-400 leading-relaxed">
          <strong className="text-slate-200">Highest-conviction names:</strong> Bio-Techne (TECH), Repligen (RGEN), Twist Bioscience (TWST), Azenta (AZTA), Sartorius (SRT3.DE), Lonza (LONN.SW), Merck KGaA (MKKGY), Danaher (DHR) — most trading at discounts to historical multiples following the 2022–24 biotech/CDMO correction, while the AI-driven demand thesis is still emerging.
        </div>
      </div>

      <div className="bg-slate-900/40 border border-slate-800 rounded-lg p-6">
        <h2 className="text-lg font-bold text-white mb-3 flex items-center gap-2"><AlertTriangle className="w-4 h-4 text-amber-500" /> Key risks</h2>
        <div className="space-y-2 text-[11px]">
          {[
            ["AI drug discovery underwhelms", "If generative biology produces fewer near-term clinical candidates than hyped, the anticipated pull-through on consumables disappoints before it delivers."],
            ["Reagent supply more elastic than assumed", "Some biological reagents can be reformulated or dual-sourced over 12–24 months. The bottleneck may be less durable than the semiconductor precedent."],
            ["China competitive pressure", "Chinese reagent and synthesis companies could aggressively undercut Western suppliers. BIOSECURE Act risk cuts both ways."],
            ["Lumpy demand profile", "AI drug discovery may produce candidates in waves rather than a smooth ramp — consumables pull-through would be similarly lumpy."],
            ["Technology substitution", "Cell-free synthesis, in-silico validation improvements, or lab-on-chip technologies could reduce the physical wet lab throughput required per candidate."],
          ].map(([t, body]) => (
            <div key={t} className="bg-slate-800/30 border border-slate-700/50 rounded-md p-3">
              <div className="text-rose-300 font-semibold text-xs mb-1">{t}</div>
              <div className="text-slate-400 leading-relaxed">{body}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

const rootEl = document.getElementById('root');
if (rootEl) {
  createRoot(rootEl).render(<App />);
}
