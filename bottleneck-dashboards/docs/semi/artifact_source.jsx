import { useState, useMemo } from 'react';
import { Search, RefreshCw, X, Cpu, Server, Bot, AlertTriangle, TrendingUp, ChevronDown, ChevronRight, Lock, Filter, ExternalLink, Zap } from 'lucide-react';

// ============ LAYER DEFINITIONS ============
// stack: cs=compute, dc=datacenter physical, pa=physical AI
const LAYERS = {
  // COMPUTE STACK
  hyperscaler:     {n:"Hyperscalers & End Demand",      s:"cs", o:1,  d:"The buyers writing the checks"},
  ai_silicon:      {n:"Merchant AI Silicon",            s:"cs", o:2,  d:"GPUs, accelerators, custom ASICs"},
  cpu_server:      {n:"Server CPUs",                    s:"cs", o:3,  d:"Agentic pulls CPU demand back"},
  networking:      {n:"Networking & Optical",           s:"cs", o:4,  d:"AI fabric, transceivers, DSPs"},
  memory_hbm:      {n:"Memory & HBM",                   s:"cs", o:5,  d:"HBM the bottleneck; DRAM/NAND broader"},
  storage:         {n:"Storage Stack",                  s:"cs", o:6,  d:"NAND, SSD, HDD for agent memory"},
  eda:             {n:"EDA & IP",                       s:"cs", o:7,  d:"Design tools, IP cores"},
  foundry:         {n:"Foundries",                      s:"cs", o:8,  d:"Wafer fabrication"},
  packaging_t1:    {n:"Advanced Packaging / OSAT",      s:"cs", o:9,  d:"CoWoS, HBM stacking"},
  packaging_t2:    {n:"Packaging Equipment (T2)",       s:"cs", o:10, d:"Bonders, dicers, molding"},
  packaging_t3:    {n:"Packaging Materials (T3)",       s:"cs", o:11, d:"EMC, slurries, fillers"},
  substrates:      {n:"Substrates",                     s:"cs", o:12, d:"ABF substrates"},
  semicap:         {n:"Semicap Equipment",              s:"cs", o:13, d:"Litho, etch, dep, inspection"},
  euv_consumables: {n:"EUV Consumables (T2)",           s:"cs", o:14, d:"Mask blanks, pellicles"},
  photoresist:     {n:"Photoresists & Specialty Chem",  s:"cs", o:15, d:"JSR went private"},
  wafers:          {n:"Silicon Wafers",                 s:"cs", o:16, d:"Post-downturn cycle"},
  gases:           {n:"Industrial & Specialty Gases",   s:"cs", o:17, d:"Every new fab consumes massive volume"},
  metals_specialty:{n:"Specialty Metals & Targets",     s:"cs", o:18, d:"Sputtering, plating, niche feeds"},
  fab_automation:  {n:"Fab Automation",                 s:"cs", o:19, d:"Wafer-handling robotics"},
  polysilicon:     {n:"Polysilicon",                    s:"cs", o:20, d:"Electronic-grade poly"},
  raw_metals:      {n:"Strategic Metals & Rare Earths", s:"cs", o:21, d:"Cu, W, REE, Ga"},
  quartz:          {n:"High-Purity Quartz",             s:"cs", o:22, d:"Spruce Pine monopoly"},
  power_semi:      {n:"Power Management Semis",         s:"cs", o:23, d:"PMICs, SiC, GaN for server racks"},
  dpu_interface:   {n:"DPUs & Memory Interface",        s:"cs", o:24, d:"CXL, retimers, smart NICs"},
  server_odm:      {n:"Server ODMs & Builders",         s:"cs", o:25, d:"Hyperscale assembly"},
  edge_ai:         {n:"Edge / On-Device AI",            s:"cs", o:26, d:"Mobile, PC inference"},

  // DATACENTER PHYSICAL
  dc_operators:    {n:"Datacenter Operators",           s:"dc", o:1,  d:"REITs and colos"},
  power_gen:       {n:"Power Generation",               s:"dc", o:2,  d:"Nuclear, gas, renewables"},
  smr:             {n:"Next-Gen Nuclear / SMR",         s:"dc", o:3,  d:"Hyperscaler PPA-driven"},
  nuclear_fuel:    {n:"Nuclear Fuel & Enrichment",      s:"dc", o:4,  d:"HALEU, uranium upstream"},
  turbines:        {n:"Turbines & Backup Power",        s:"dc", o:5,  d:"Order books to 2028+"},
  turbine_alloys:  {n:"Turbine Superalloys (T3)",       s:"dc", o:6,  d:"Single-crystal castings"},
  nuclear_forgings:{n:"Nuclear Forgings (T3)",          s:"dc", o:7,  d:"Reactor vessels: JSW + Doosan"},
  centrifuge_cf:   {n:"Centrifuge Carbon Fiber (T3)",   s:"dc", o:8,  d:"HALEU rotors"},
  transformers:    {n:"Transformers & Switchgear",      s:"dc", o:9,  d:"2-4 year lead times"},
  goes_steel:      {n:"Grain-Oriented Electrical Steel (T3)", s:"dc", o:10, d:"THE choke point"},
  grid_epc:        {n:"Grid Build / EPC",               s:"dc", o:11, d:"Quanta and friends"},
  cooling:         {n:"Cooling",                        s:"dc", o:12, d:"Liquid cooling ramp"},
  cooling_supply:  {n:"Cooling Inputs (T3)",            s:"dc", o:13, d:"Copper tube, refrigerants"},
  cables:          {n:"Cables, Conduit & Fiber",        s:"dc", o:14, d:"DC interconnect + grid"},

  // PHYSICAL AI
  reducers:        {n:"Precision Reducers / Harmonic Drives", s:"pa", o:1, d:"Humanoid choke point #1"},
  servo_motors:    {n:"Servo Motors & Drives",          s:"pa", o:2,  d:"Precision motion"},
  linear_motion:   {n:"Linear Motion (Ball Screws)",    s:"pa", o:3,  d:"Dual: fabs AND robots"},
  image_sensors:   {n:"Image Sensors / Cameras",        s:"pa", o:4,  d:"Sony dominant"},
  mems_sensors:    {n:"MEMS, IMU & Force Sensors",      s:"pa", o:5,  d:"STM dominant"},
  lidar:           {n:"LiDAR / 3D Sensing",             s:"pa", o:6,  d:"Value trap or rerate"},
  edge_ai_robot:   {n:"Edge AI for Robotics",           s:"pa", o:7,  d:"Robot brains"},
  encoders:        {n:"Encoders & Precision Metrology", s:"pa", o:8,  d:"Every actuator needs them"},
  connectors:      {n:"Connectors & Specialty Cables",  s:"pa", o:9,  d:"Robot wiring"},
  robot_oem:       {n:"Robot OEMs & Integrators",       s:"pa", o:10, d:"Industrial, humanoid, surgical"},

  // === TIER 4 LAYERS ===
  pcb_substrates:     {n:"PCBs & Substrate Makers (T4)",         s:"cs", o:30, d:"AI server PCBs — Taiwanese dominance"},
  passive_components: {n:"Passive Components (T4)",              s:"cs", o:31, d:"MLCCs, capacitors — Murata-led"},
  server_silicon_t4:  {n:"Server Specialty Silicon (T4)",        s:"cs", o:32, d:"BMCs, high-speed connectors"},
  photonics_t4:       {n:"Photonics Components (T4)",            s:"cs", o:33, d:"Detectors and lasers behind inspection tools"},
  electronic_chem_t4: {n:"Specialty Electronic Chemistry (T4)",  s:"cs", o:34, d:"H2O2, photolithography precursors, EMC resins"},
  specialty_mining_t4:{n:"Specialty Mining (T4)",                s:"cs", o:35, d:"Rhenium, tin, silicon metal, manganese"},
  precision_steel_t4: {n:"Precision Steel & Heat Treatment (T4)",s:"pa", o:11, d:"Specialty alloys for reducers, bearings, encoders"},
};

// ============ COMPANY DATA ============
// Ratings: G=green (alpha), A=amber (partly priced), R=red (priced in), S=gray (not bottleneck), P=private/inaccessible
// pc=current bottleneck rating, pa=agentic rating, pp=physical AI rating
const COMPANIES = [
  // HYPERSCALERS
  {t:"MSFT",n:"Microsoft",x:"NASDAQ",l:"hyperscaler",tr:1,r:"US",mc:3300,pc:"R",pa:"A",pp:"S",th:"Largest AI capex spender. Demand pull, not bottleneck. Already priced for AI dominance.",p:430,cur:"USD",rt:[2,6,18,120,240],pe:32,pet:36,evs:13,evb:23},
  {t:"GOOGL",n:"Alphabet",x:"NASDAQ",l:"hyperscaler",tr:1,r:"US",mc:2200,pc:"A",pa:"A",pp:"S",th:"In-house TPU reduces NVDA dependence. Cheaper than peers; agentic search disruption is the swing factor.",p:175,cur:"USD",rt:[3,8,25,90,160],pe:22,pet:25,evs:6,evb:16},
  {t:"AMZN",n:"Amazon",x:"NASDAQ",l:"hyperscaler",tr:1,r:"US",mc:2100,pc:"A",pa:"A",pp:"S",th:"AWS Trainium/Inferentia ramping. Anthropic partnership. Agentic shift plays to AWS service breadth.",p:200,cur:"USD",rt:[4,10,30,75,140],pe:38,pet:48,evs:3,evb:18},
  {t:"META",n:"Meta Platforms",x:"NASDAQ",l:"hyperscaler",tr:1,r:"US",mc:1500,pc:"R",pa:"A",pp:"A",th:"MTIA silicon + huge NVDA buyer. Reality Labs holds physical AI optionality (smart glasses, robotics).",p:580,cur:"USD",rt:[5,12,35,280,190],pe:25,pet:28,evs:8,evb:14},
  {t:"ORCL",n:"Oracle",x:"NYSE",l:"hyperscaler",tr:1,r:"US",mc:450,pc:"R",pa:"A",pp:"S",th:"Late AI cloud entrant with OpenAI/TikTok contracts. Multiple expanded substantially.",p:165,cur:"USD",rt:[3,8,55,130,170],pe:25,pet:32,evs:8,evb:18},

  // MERCHANT AI SILICON
  {t:"NVDA",n:"NVIDIA",x:"NASDAQ",l:"ai_silicon",tr:1,r:"US",mc:3400,pc:"R",pa:"A",pp:"A",th:"Dominant training silicon ~80%+ share. Agentic shift introduces real inference competition. Jetson Thor entrenches in robotics. Priced for perfection on training; physical AI optionality less appreciated.",p:140,cur:"USD",rt:[5,12,120,950,1800],pe:32,pet:55,evs:25,evb:38},
  {t:"AMD",n:"AMD",x:"NASDAQ",l:"ai_silicon",tr:1,r:"US",mc:240,pc:"A",pa:"G",pp:"S",th:"MI300/MI350 better inference TCO than H100. EPYC share gains continue. Agentic shift is structurally bullish for AMD relative to NVDA. Multiple reset gives room.",p:150,cur:"USD",rt:[4,8,25,65,130],pe:28,pet:42,evs:7,evb:25},
  {t:"AVGO",n:"Broadcom",x:"NASDAQ",l:"ai_silicon",tr:1,r:"US",mc:880,pc:"R",pa:"A",pp:"S",th:"Custom ASIC for Google/Meta + Tomahawk + VMware. Heavily priced in but agentic extends pipeline.",p:190,cur:"USD",rt:[4,10,75,170,380],pe:32,pet:42,evs:18,evb:30},
  {t:"MRVL",n:"Marvell Technology",x:"NASDAQ",l:"ai_silicon",tr:1,r:"US",mc:80,pc:"A",pa:"A",pp:"S",th:"Custom ASIC for AWS + optical DSPs + DPUs. More leveraged to AI wins than AVGO.",p:95,cur:"USD",rt:[3,8,30,50,120],pe:30,pet:45,evs:12,evb:24},
  {t:"INTC",n:"Intel",x:"NASDAQ",l:"ai_silicon",tr:1,r:"US",mc:120,pc:"S",pa:"A",pp:"S",th:"Gaudi weak vs NVDA/AMD. Foundry pivot unproven. Optionality only if 18A delivers; otherwise decline.",p:28,cur:"USD",rt:[2,5,-5,-30,-50],pe:18,pet:null,evs:2,evb:8},

  // SERVER CPUS (agentic theme)
  {t:"ARM",n:"Arm Holdings",x:"NASDAQ",l:"cpu_server",tr:1,r:"UK",mc:140,pc:"R",pa:"A",pp:"A",th:"CPU IP licensed everywhere. Royalty model. Agentic shift broadens beyond mobile to server/edge/robotics. Priced in but TAM still expanding.",p:135,cur:"USD",rt:[3,6,35,null,null],pe:70,pet:130,evs:35,evb:90},

  // NETWORKING & OPTICAL
  {t:"ANET",n:"Arista Networks",x:"NYSE",l:"networking",tr:1,r:"US",mc:130,pc:"A",pa:"A",pp:"S",th:"DC switching for hyperscalers. Execution flawless; concentration risk. Mid-cycle multiple.",p:420,cur:"USD",rt:[4,9,45,230,380],pe:42,pet:48,evs:18,evb:32},
  {t:"COHR",n:"Coherent Corp",x:"NYSE",l:"networking",tr:1,r:"US",mc:18,pc:"A",pa:"A",pp:"A",th:"DC optical transceivers + SiC substrates. Agentic east-west bandwidth drives further volume.",p:115,cur:"USD",rt:[3,6,60,55,80],pe:35,pet:null,evs:4,evb:18},
  {t:"LITE",n:"Lumentum",x:"NASDAQ",l:"networking",tr:1,r:"US",mc:6,pc:"A",pa:"A",pp:"S",th:"Datacom transceivers ramping. Smaller, more volatile than COHR.",p:80,cur:"USD",rt:[5,12,75,-20,30],pe:30,pet:null,evs:3,evb:14},
  {t:"CIEN",n:"Ciena",x:"NYSE",l:"networking",tr:1,r:"US",mc:11,pc:"A",pa:"A",pp:"S",th:"Optical systems for DC interconnect. Hyperscaler buying ramping.",p:78,cur:"USD",rt:[2,6,55,35,65],pe:25,pet:32,evs:2,evb:14},
  {t:"CRDO",n:"Credo Technology",x:"NASDAQ",l:"networking",tr:1,r:"US",mc:11,pc:"R",pa:"A",pp:"S",th:"Active electrical cables for AI clusters. Multi-bagged. Multiple now extreme.",p:65,cur:"USD",rt:[6,18,280,null,null],pe:75,pet:null,evs:35,evb:null},
  {t:"ALAB",n:"Astera Labs",x:"NASDAQ",l:"networking",tr:1,r:"US",mc:14,pc:"R",pa:"A",pp:"S",th:"PCIe/CXL retimers for AI servers. Post-IPO rerating substantial; CXL is real agentic tailwind.",p:85,cur:"USD",rt:[5,15,120,null,null],pe:80,pet:null,evs:40,evb:null},

  // MEMORY & HBM
  {t:"MU",n:"Micron Technology",x:"NASDAQ",l:"memory_hbm",tr:1,r:"US",mc:130,pc:"R",pa:"A",pp:"S",th:"HBM3E/4 ramp + DRAM cycle peak. The classic priced-in AI memory name. Cyclical reversion risk.",p:115,cur:"USD",rt:[5,10,65,120,115],pe:11,pet:18,evs:5,evb:8},
  {t:"000660.KS",n:"SK Hynix",x:"KRX",l:"memory_hbm",tr:1,r:"KR",mc:160,pc:"R",pa:"A",pp:"S",th:"HBM market leader, primary NVDA supplier. Stock multi-bagged. Korean discount compressed.",p:240000,cur:"KRW",rt:[6,15,90,140,130],pe:8,pet:14,evs:4,evb:7},
  {t:"005930.KS",n:"Samsung Electronics",x:"KRX",l:"memory_hbm",tr:1,r:"KR",mc:380,pc:"A",pa:"A",pp:"A",th:"HBM laggard but catching up. Foundry + image sensors + memory. SOTP attractive vs Hynix.",p:75000,cur:"KRW",rt:[3,5,20,25,5],pe:11,pet:16,evs:1.5,evb:4},

  // STORAGE STACK (agentic theme)
  {t:"SNDK",n:"Sandisk",x:"NASDAQ",l:"storage",tr:1,r:"US",mc:11,pc:"S",pa:"G",pp:"S",th:"Recently spun from WDC. Pure NAND play. NAND has been priced as commodity; agentic context/KV-cache demand could rerate the entire sector. No AI premium in current multiple.",p:55,cur:"USD",rt:[8,18,null,null,null],pe:14,pet:null,evs:1.5,evb:6},
  {t:"WDC",n:"Western Digital",x:"NASDAQ",l:"storage",tr:1,r:"US",mc:18,pc:"A",pa:"G",pp:"S",th:"Post-split HDD pure-play. Agentic storage demand + nearline cloud drive a structural cycle. Cheap, under-owned.",p:55,cur:"USD",rt:[5,12,30,40,40],pe:11,pet:14,evs:1.5,evb:5},
  {t:"STX",n:"Seagate Technology",x:"NASDAQ",l:"storage",tr:1,r:"US",mc:22,pc:"A",pa:"G",pp:"S",th:"HDDs left for dead — but hyperscaler nearline + agent memory storage demand reversing decade-long narrative. HAMR ramp adds optionality.",p:100,cur:"USD",rt:[4,10,40,75,60],pe:12,pet:16,evs:2.5,evb:9},
  {t:"PSTG",n:"Pure Storage",x:"NYSE",l:"storage",tr:1,r:"US",mc:18,pc:"A",pa:"A",pp:"S",th:"All-flash arrays + DirectFlash. Hyperscaler design wins potential. Agentic IOPS demand structural.",p:55,cur:"USD",rt:[3,8,15,50,60],pe:28,pet:38,evs:5,evb:22},
  {t:"NTAP",n:"NetApp",x:"NASDAQ",l:"storage",tr:1,r:"US",mc:25,pc:"S",pa:"A",pp:"S",th:"Enterprise storage + cloud data services. Mature; AI tailwind exists but not pure.",p:120,cur:"USD",rt:[2,5,15,90,80],pe:16,pet:18,evs:4,evb:13},

  // EDA & IP
  {t:"SNPS",n:"Synopsys",x:"NASDAQ",l:"eda",tr:1,r:"US",mc:75,pc:"A",pa:"A",pp:"S",th:"Duopoly EDA with CDNS. AI chip design complexity drives seats. Ansys deal closing.",p:490,cur:"USD",rt:[2,5,5,50,120],pe:35,pet:40,evs:13,evb:30},
  {t:"CDNS",n:"Cadence Design Systems",x:"NASDAQ",l:"eda",tr:1,r:"US",mc:80,pc:"A",pa:"A",pp:"S",th:"Duopoly partner. Higher multiple, similar story. System analysis tailwind.",p:290,cur:"USD",rt:[2,5,8,55,130],pe:42,pet:48,evs:16,evb:38},

  // FOUNDRY
  {t:"TSM",n:"TSMC",x:"NYSE",l:"foundry",tr:1,r:"TW",mc:1000,pc:"A",pa:"A",pp:"A",th:"The bottleneck of bottlenecks. CoWoS the AI gating factor. Agentic, robotics, edge — every silicon path runs through them. Multiple still reasonable for monopoly position.",p:195,cur:"USD",rt:[4,10,65,130,160],pe:22,pet:28,evs:9,evb:14},
  {t:"GFS",n:"GlobalFoundries",x:"NASDAQ",l:"foundry",tr:1,r:"US",mc:25,pc:"S",pa:"A",pp:"A",th:"Trailing-edge specialty. Auto/industrial slow now, but robotics/IoT could revive demand.",p:45,cur:"USD",rt:[-1,2,-15,null,null],pe:18,pet:25,evs:3,evb:9},
  {t:"UMC",n:"United Microelectronics",x:"NYSE",l:"foundry",tr:1,r:"TW",mc:20,pc:"S",pa:"S",pp:"A",th:"Trailing-edge Taiwanese foundry. Limited AI tailwind; robotics adjacency.",p:8,cur:"USD",rt:[1,3,5,0,20],pe:12,pet:14,evs:2,evb:5},
  {t:"SMIC",n:"SMIC",x:"SEHK",l:"foundry",tr:1,r:"CN",mc:55,pc:"A",pa:"A",pp:"A",th:"China national champion. Self-sufficiency drive supports volume. Geopolitical optionality both ways.",p:55,cur:"HKD",rt:[3,8,45,25,60],pe:35,pet:55,evs:5,evb:10},

  // ADVANCED PACKAGING / OSAT (T1)
  {t:"ASX",n:"ASE Technology",x:"NYSE",l:"packaging_t1",tr:1,r:"TW",mc:25,pc:"A",pa:"A",pp:"S",th:"Largest OSAT globally. AI packaging tailwind real but late-cycle entry.",p:12,cur:"USD",rt:[3,8,55,80,120],pe:18,pet:22,evs:1.5,evb:8},
  {t:"AMKR",n:"Amkor Technology",x:"NASDAQ",l:"packaging_t1",tr:1,r:"US",mc:9,pc:"A",pa:"A",pp:"S",th:"#2 OSAT, Apple-heavy. Vietnam expansion. Less AI-pure.",p:38,cur:"USD",rt:[3,7,25,75,140],pe:22,pet:30,evs:1.5,evb:7},

  // PACKAGING EQUIPMENT (T2) — alpha layer
  {t:"BESI",n:"BE Semiconductor",x:"AMS",l:"packaging_t2",tr:2,r:"NL",mc:11,pc:"A",pa:"A",pp:"S",th:"Hybrid bonding equipment leader. Pure-play on 3D packaging. Multiple expanded; 2027+ HBM4 transition real.",p:140,cur:"EUR",rt:[4,9,35,160,210],pe:40,pet:55,evs:18,evb:38},
  {t:"6146.JP",n:"Disco Corporation",x:"TSE",l:"packaging_t2",tr:2,r:"JP",mc:30,pc:"A",pa:"A",pp:"S",th:"Dicing/grinding near-monopoly. Indispensable in every advanced packaging line.",p:41000,cur:"JPY",rt:[3,8,30,160,220],pe:35,pet:42,evs:12,evb:24},
  {t:"6315.JP",n:"Towa Corporation",x:"TSE",l:"packaging_t2",tr:2,r:"JP",mc:3,pc:"G",pa:"G",pp:"S",th:"Molding equipment near-monopoly for advanced packaging — most US investors don't know it exists. Direct CoWoS/HBM exposure with multiples not yet reflecting structural shift.",p:8200,cur:"JPY",rt:[5,14,55,120,140],pe:22,pet:28,evs:8,evb:18},
  {t:"042700.KS",n:"Hanmi Semiconductor",x:"KRX",l:"packaging_t2",tr:2,r:"KR",mc:8,pc:"R",pa:"A",pp:"S",th:"TC bonders for HBM stacks. SK Hynix primary customer. Multi-bagged; durable but priced in.",p:130000,cur:"KRW",rt:[4,10,90,520,680],pe:32,pet:45,evs:18,evb:30},
  {t:"522.HK",n:"ASMPT",x:"SEHK",l:"packaging_t2",tr:2,r:"HK",mc:6,pc:"G",pa:"A",pp:"S",th:"Hybrid bonding alternative to BESI + TCB capability. Trades at meaningful discount to BESI. Hong Kong listing creates ownership friction = inefficiency.",p:90,cur:"HKD",rt:[5,12,25,50,60],pe:25,pet:38,evs:5,evb:18},
  {t:"KLIC",n:"Kulicke & Soffa",x:"NASDAQ",l:"packaging_t2",tr:2,r:"US",mc:2,pc:"A",pa:"A",pp:"S",th:"Wire/ball bonders. Smaller cap, mixed end markets.",p:40,cur:"USD",rt:[2,5,-10,-15,-25],pe:25,pet:null,evs:3,evb:18},
  {t:"SMHN.DE",n:"SÜSS MicroTec",x:"XETRA",l:"packaging_t2",tr:2,r:"DE",mc:1,pc:"G",pa:"A",pp:"S",th:"German small-cap wafer bonding. Less known than BESI; hybrid bonding optionality.",p:50,cur:"EUR",rt:[4,10,40,280,380],pe:22,pet:30,evs:3,evb:14},

  // PACKAGING MATERIALS (T3) — top alpha
  {t:"4203.JP",n:"Sumitomo Bakelite",x:"TSE",l:"packaging_t3",tr:3,r:"JP",mc:3,pc:"G",pa:"G",pp:"S",th:"Epoxy molding compound (EMC) leader. Quiet near-monopoly behind Towa's tools. Direct HBM/CoWoS exposure with valuation that has not rerated. Highest-conviction Tier 3 name.",p:5800,cur:"JPY",rt:[4,10,35,90,160],pe:14,pet:17,evs:1.5,evb:8},
  {t:"4004.JP",n:"Resonac Holdings",x:"TSE",l:"packaging_t3",tr:3,r:"JP",mc:5,pc:"G",pa:"G",pp:"S",th:"Merged Showa Denko + Hitachi Chemical. EMC, CMP slurries, copper-clad laminates, gases. Four bottlenecks under one name. Multiple still reflects pre-merger industrial drag.",p:3500,cur:"JPY",rt:[4,9,40,130,75],pe:14,pet:18,evs:1,evb:7},
  {t:"5384.JP",n:"Fujimi",x:"TSE",l:"packaging_t3",tr:3,r:"JP",mc:1,pc:"G",pa:"A",pp:"S",th:"CMP slurry Japanese specialist. Small cap, illiquid. Direct exposure to every wafer planarization step.",p:5500,cur:"JPY",rt:[3,8,25,60,80],pe:18,pet:22,evs:2,evb:11},
  {t:"4061.JP",n:"Denka Company",x:"TSE",l:"packaging_t3",tr:3,r:"JP",mc:1.5,pc:"A",pa:"A",pp:"S",th:"Specialty fillers for EMC. Bottleneck-adjacent but conglomerate structure.",p:2300,cur:"JPY",rt:[2,5,-5,-20,-30],pe:14,pet:22,evs:0.8,evb:7},

  // SUBSTRATES
  {t:"4062.JP",n:"Ibiden",x:"TSE",l:"substrates",tr:2,r:"JP",mc:6,pc:"G",pa:"A",pp:"S",th:"Primary ABF substrate supplier for NVDA AI accelerators. Direct CoWoS substrate exposure. Japanese investor base undervaluing AI cycle relative to US peers.",p:6500,cur:"JPY",rt:[3,9,25,50,80],pe:18,pet:22,evs:3,evb:12},
  {t:"6967.JP",n:"Shinko Electric",x:"TSE",l:"substrates",tr:2,r:"JP",mc:5,pc:"A",pa:"A",pp:"S",th:"#2 ABF substrate maker. Take-private from JIC/Dai-Nippon overhang. Strategic if deal completes.",p:5800,cur:"JPY",rt:[2,4,15,45,90],pe:18,pet:20,evs:2.5,evb:10},
  {t:"ATS.VI",n:"AT&S",x:"VIE",l:"substrates",tr:2,r:"AT",mc:1,pc:"G",pa:"A",pp:"S",th:"European ABF substrate player. Major capacity buildout. Balance sheet thin; high-beta value name.",p:22,cur:"EUR",rt:[2,6,5,-50,-15],pe:15,pet:null,evs:1,evb:5},

  // SEMICAP
  {t:"ASML",n:"ASML Holding",x:"NASDAQ",l:"semicap",tr:1,r:"NL",mc:340,pc:"R",pa:"A",pp:"S",th:"EUV monopoly. Multi-year backlog. High-NA optionality. Priced as monopoly; China drag.",p:850,cur:"USD",rt:[2,4,15,60,170],pe:32,pet:38,evs:11,evb:22},
  {t:"AMAT",n:"Applied Materials",x:"NASDAQ",l:"semicap",tr:1,r:"US",mc:165,pc:"A",pa:"A",pp:"S",th:"Broadest semicap platform. Deposition + etch + inspection. HBM/foundry capex broad based.",p:200,cur:"USD",rt:[3,7,25,90,180],pe:22,pet:26,evs:6,evb:18},
  {t:"LRCX",n:"Lam Research",x:"NASDAQ",l:"semicap",tr:1,r:"US",mc:115,pc:"A",pa:"A",pp:"S",th:"Etch leader, NAND-heavy. HBM TSV etch a tailwind. Less AI-pure than ASML.",p:90,cur:"USD",rt:[3,8,30,80,170],pe:25,pet:30,evs:7,evb:20},
  {t:"KLAC",n:"KLA Corp",x:"NASDAQ",l:"semicap",tr:1,r:"US",mc:115,pc:"R",pa:"A",pp:"S",th:"Process control monopoly. Highest-margin semicap. Highly correlated to leading-edge ramp.",p:850,cur:"USD",rt:[3,7,35,160,270],pe:30,pet:34,evs:11,evb:24},
  {t:"TOELY",n:"Tokyo Electron",x:"OTC",l:"semicap",tr:1,r:"JP",mc:95,pc:"A",pa:"A",pp:"S",th:"Etch + coater/developer leadership. Memory + foundry exposure. Cheaper than US peers on USD basis.",p:90,cur:"USD",rt:[2,5,10,90,180],pe:22,pet:26,evs:6,evb:18},
  {t:"ASMI",n:"ASM International",x:"AMS",l:"semicap",tr:1,r:"NL",mc:25,pc:"A",pa:"A",pp:"S",th:"ALD leader. Leading-edge logic tied. Smaller, higher-beta semicap name.",p:550,cur:"EUR",rt:[3,7,5,120,280],pe:30,pet:35,evs:8,evb:24},
  {t:"ONTO",n:"Onto Innovation",x:"NYSE",l:"semicap",tr:1,r:"US",mc:7,pc:"A",pa:"A",pp:"S",th:"Advanced packaging inspection + lithography. Pure-play on AI packaging metrology.",p:180,cur:"USD",rt:[3,8,25,130,250],pe:30,pet:42,evs:7,evb:24},
  {t:"CAMT",n:"Camtek",x:"NASDAQ",l:"semicap",tr:1,r:"IL",mc:5,pc:"R",pa:"A",pp:"S",th:"AI packaging inspection. Multi-bagged. Israeli small cap with multiple stretched.",p:100,cur:"USD",rt:[4,10,75,380,540],pe:35,pet:48,evs:14,evb:32},

  // EUV CONSUMABLES (T2)
  {t:"6920.JP",n:"Lasertec",x:"TSE",l:"euv_consumables",tr:2,r:"JP",mc:13,pc:"A",pa:"A",pp:"S",th:"EUV mask inspection actinic monopoly. Every leading-edge fab needs it. Multiple stretched but monopoly durability underappreciated.",p:22000,cur:"JPY",rt:[3,8,20,120,850],pe:30,pet:40,evs:18,evb:35},
  {t:"7741.JP",n:"Hoya",x:"TSE",l:"euv_consumables",tr:2,r:"JP",mc:50,pc:"G",pa:"A",pp:"S",th:"EUV mask blank near-monopoly. Critical leading-edge input. Conglomerate (medical + IT) obscures pure-play SOTP.",p:18000,cur:"JPY",rt:[2,5,20,55,90],pe:30,pet:34,evs:8,evb:18},
  {t:"PLAB",n:"Photronics",x:"NASDAQ",l:"euv_consumables",tr:2,r:"US",mc:1.5,pc:"S",pa:"S",pp:"S",th:"Photomasks but trailing-edge weighted. Not really an EUV play.",p:25,cur:"USD",rt:[1,3,-10,30,60],pe:12,pet:15,evs:1.5,evb:5},
  {t:"7911.JP",n:"Toppan Holdings",x:"TSE",l:"euv_consumables",tr:2,r:"JP",mc:9,pc:"S",pa:"S",pp:"S",th:"Photomask + diversified printing. AI-adjacent but not pure-play.",p:4500,cur:"JPY",rt:[1,2,5,50,75],pe:14,pet:16,evs:1,evb:7},
  {t:"4183.JP",n:"Mitsui Chemicals",x:"TSE",l:"euv_consumables",tr:2,r:"JP",mc:6,pc:"S",pa:"S",pp:"S",th:"EUV pellicle exposure within massive chemicals conglomerate. Hard to isolate.",p:3500,cur:"JPY",rt:[1,2,-5,10,35],pe:10,pet:12,evs:0.6,evb:6},

  // PHOTORESISTS & CHEM
  {t:"4186.JP",n:"Tokyo Ohka Kogyo",x:"TSE",l:"photoresist",tr:2,r:"JP",mc:5,pc:"G",pa:"A",pp:"S",th:"EUV photoresist top-three globally. JSR went private (JIC), narrowing public exposure. Cheap on EV/sales for quasi-monopoly position in EUV chemistry.",p:14000,cur:"JPY",rt:[3,8,30,130,175],pe:24,pet:30,evs:4,evb:14},
  {t:"4063.JP",n:"Shin-Etsu Chemical",x:"TSE",l:"photoresist",tr:2,r:"JP",mc:75,pc:"A",pa:"A",pp:"S",th:"Photoresist + silicon wafers + PVC + quartz. Conglomerate but every leg has bottleneck exposure. Cheap relative to discrete US peers.",p:6000,cur:"JPY",rt:[2,5,15,35,80],pe:16,pet:19,evs:4,evb:9},
  {t:"DD",n:"DuPont de Nemours",x:"NYSE",l:"photoresist",tr:2,r:"US",mc:35,pc:"A",pa:"A",pp:"S",th:"E&I division has CMP slurries, deposition materials. Planned split could unlock semi-pure entity.",p:80,cur:"USD",rt:[2,5,10,0,30],pe:18,pet:22,evs:3,evb:11},
  {t:"ENTG",n:"Entegris",x:"NASDAQ",l:"photoresist",tr:2,r:"US",mc:18,pc:"A",pa:"A",pp:"S",th:"Specialty chemicals + filtration. Multiple subdued vs growth. Direct semi capex exposure.",p:120,cur:"USD",rt:[2,6,5,20,80],pe:25,pet:32,evs:5,evb:18},
  {t:"MRK.DE",n:"Merck KGaA",x:"XETRA",l:"photoresist",tr:2,r:"DE",mc:75,pc:"S",pa:"S",pp:"S",th:"Electronics (formerly Versum) is semi-relevant but diluted by pharma. Conglomerate discount.",p:165,cur:"EUR",rt:[1,3,5,0,25],pe:14,pet:18,evs:3,evb:10},

  // SILICON WAFERS
  {t:"3436.JP",n:"SUMCO Corporation",x:"TSE",l:"wafers",tr:2,r:"JP",mc:6,pc:"G",pa:"G",pp:"S",th:"#2 silicon wafer maker. Recovering from downcycle; AI fab buildout drives multi-year wafer demand. Cyclical recovery + structural growth combo.",p:1700,cur:"JPY",rt:[4,10,-10,-25,45],pe:18,pet:35,evs:2,evb:8},
  {t:"WAF.DE",n:"Siltronic",x:"XETRA",l:"wafers",tr:2,r:"DE",mc:2,pc:"G",pa:"A",pp:"S",th:"German wafer cyclical. Smaller and more volatile than SUMCO. European industrial discount.",p:55,cur:"EUR",rt:[3,8,-15,-45,-25],pe:14,pet:null,evs:1.5,evb:6},
  {t:"6488.TW",n:"GlobalWafers",x:"TWSE",l:"wafers",tr:2,r:"TW",mc:6,pc:"A",pa:"A",pp:"S",th:"Taiwanese wafer maker. Expansion capex high. Cycle recovery play.",p:380,cur:"TWD",rt:[3,7,0,-25,30],pe:18,pet:25,evs:3,evb:9},

  // GASES
  {t:"LIN",n:"Linde",x:"NYSE",l:"gases",tr:2,r:"DE",mc:230,pc:"A",pa:"A",pp:"S",th:"Largest industrial gas play. Semi gas meaningful but minority share. Steady compounder.",p:475,cur:"USD",rt:[1,3,15,50,110],pe:25,pet:28,evs:7,evb:14},
  {t:"APD",n:"Air Products & Chemicals",x:"NYSE",l:"gases",tr:2,r:"US",mc:65,pc:"S",pa:"S",pp:"S",th:"Hydrogen pivot drag. Semi gas exposure exists. Activist involvement adds optionality.",p:300,cur:"USD",rt:[1,3,10,-5,30],pe:20,pet:22,evs:6,evb:13},
  {t:"AI.PA",n:"Air Liquide",x:"EPA",l:"gases",tr:2,r:"FR",mc:100,pc:"G",pa:"A",pp:"S",th:"Electronics & specialty gases the most underappreciated bottleneck exposure in industrial gases. AI fab gas demand surging; not in the multiple.",p:175,cur:"EUR",rt:[2,5,15,40,75],pe:22,pet:25,evs:4,evb:11},
  {t:"4091.JP",n:"Nippon Sanso (Taiyo Nippon)",x:"TSE",l:"gases",tr:2,r:"JP",mc:11,pc:"G",pa:"A",pp:"S",th:"Japanese industrial gas leader. Electronics gases for TSMC, Samsung, SK Hynix. Trades cheap vs western peers.",p:5500,cur:"JPY",rt:[2,5,20,90,150],pe:18,pet:22,evs:2,evb:11},

  // SPECIALTY METALS & TARGETS
  {t:"MTRN",n:"Materion",x:"NYSE",l:"metals_specialty",tr:2,r:"US",mc:2,pc:"G",pa:"A",pp:"A",th:"Sputtering targets + specialty alloys + beryllium. Small cap with direct semi capex exposure. Lightly covered.",p:80,cur:"USD",rt:[2,5,-10,-15,15],pe:18,pet:22,evs:1.5,evb:10},
  {t:"AMG.AS",n:"AMG Critical Materials",x:"AMS",l:"metals_specialty",tr:2,r:"NL",mc:1,pc:"G",pa:"A",pp:"G",th:"Tantalum, vanadium, lithium, silicon metal. Multi-bottleneck specialty metals platform. Beaten up; very high optionality.",p:18,cur:"EUR",rt:[3,8,-25,-60,40],pe:14,pet:null,evs:1,evb:6},
  {t:"NEO.TO",n:"Neo Performance Materials",x:"TSX",l:"metals_specialty",tr:2,r:"CA",mc:0.3,pc:"G",pa:"A",pp:"G",th:"Rare earth processing in Estonia (ex-China). Magnetics for motors. Direct physical AI motor exposure plus Western supply chain premium.",p:6,cur:"CAD",rt:[3,8,-15,-30,-20],pe:12,pet:null,evs:0.8,evb:5},
  {t:"CRS",n:"Carpenter Technology",x:"NYSE",l:"metals_specialty",tr:2,r:"US",mc:9,pc:"A",pa:"S",pp:"A",th:"Superalloys for aerospace + power gen turbines. Premium pricing power. Has rerated.",p:180,cur:"USD",rt:[3,8,55,300,400],pe:25,pet:30,evs:2.5,evb:14},
  {t:"ATI",n:"ATI Inc",x:"NYSE",l:"metals_specialty",tr:2,r:"US",mc:9,pc:"A",pa:"S",pp:"A",th:"Titanium + nickel superalloys. Aerospace heavy, defense tailwind. Less semi-direct.",p:65,cur:"USD",rt:[3,7,30,180,260],pe:20,pet:24,evs:2,evb:11},
  {t:"HAYN",n:"Haynes International",x:"NASDAQ",l:"metals_specialty",tr:2,r:"US",mc:1,pc:"S",pa:"S",pp:"S",th:"Nickel superalloys small cap. Power gen + aerospace exposure.",p:75,cur:"USD",rt:[2,5,10,80,140],pe:18,pet:22,evs:1.5,evb:9},

  // FAB AUTOMATION
  {t:"6383.JP",n:"Daifuku",x:"TSE",l:"fab_automation",tr:2,r:"JP",mc:8,pc:"G",pa:"A",pp:"S",th:"Fab automation systems (AMHS). Every new TSMC/Samsung/Intel fab buys these. Picks-and-shovels on every buildout. Multiple still reflects warehouse automation base business.",p:3500,cur:"JPY",rt:[3,8,20,90,130],pe:25,pet:30,evs:2,evb:14},
  {t:"6323.JP",n:"Rorze",x:"TSE",l:"fab_automation",tr:2,r:"JP",mc:2,pc:"G",pa:"A",pp:"S",th:"Wafer transport robotics. Japanese small-mid cap. Pure semi fab capex exposure.",p:11000,cur:"JPY",rt:[3,8,30,120,180],pe:18,pet:24,evs:3,evb:12},

  // POLYSILICON
  {t:"WCH.DE",n:"Wacker Chemie",x:"XETRA",l:"polysilicon",tr:2,r:"DE",mc:5,pc:"S",pa:"S",pp:"S",th:"Polysilicon for solar + semi. Solar oversupply weighs. Semi-grade poly the smaller, premium leg.",p:90,cur:"EUR",rt:[1,3,-15,-50,-10],pe:15,pet:null,evs:0.8,evb:6},
  {t:"010060.KS",n:"OCI Holdings",x:"KRX",l:"polysilicon",tr:2,r:"KR",mc:1.5,pc:"S",pa:"S",pp:"S",th:"Korean polysilicon. Solar-weighted; semi exposure exists but minority.",p:60000,cur:"KRW",rt:[1,3,-5,-30,40],pe:8,pet:12,evs:0.6,evb:5},

  // STRATEGIC METALS & RARE EARTHS
  {t:"MP",n:"MP Materials",x:"NYSE",l:"raw_metals",tr:3,r:"US",mc:5,pc:"A",pa:"A",pp:"G",th:"Mountain Pass rare earth mine + magnet facility coming online. Direct NdFeB exposure for every motor including humanoids. US strategic asset.",p:30,cur:"USD",rt:[3,8,40,-25,80],pe:null,pet:null,evs:8,evb:35},
  {t:"LYC.AX",n:"Lynas Rare Earths",x:"ASX",l:"raw_metals",tr:3,r:"AU",mc:6,pc:"A",pa:"A",pp:"G",th:"Largest non-China rare earth producer. Texas refining capacity expanding. Physical AI magnet demand a structural tailwind.",p:8,cur:"AUD",rt:[4,10,30,-5,150],pe:35,pet:55,evs:8,evb:18},
  {t:"FCX",n:"Freeport-McMoRan",x:"NYSE",l:"raw_metals",tr:3,r:"US",mc:60,pc:"A",pa:"A",pp:"A",th:"Largest US copper miner. Copper is the AI/electrification multi-tailwind metal. Macro-sensitive but structural.",p:42,cur:"USD",rt:[3,8,15,55,170],pe:18,pet:22,evs:3,evb:9},
  {t:"SCCO",n:"Southern Copper",x:"NYSE",l:"raw_metals",tr:3,r:"US",mc:90,pc:"A",pa:"A",pp:"A",th:"Pure-play copper, Mexico/Peru. Higher-multiple peer to FCX. Premium quality.",p:115,cur:"USD",rt:[3,7,20,90,150],pe:22,pet:26,evs:9,evb:14},
  {t:"AII.TO",n:"Almonty Industries",x:"TSX",l:"raw_metals",tr:3,r:"CA",mc:0.5,pc:"G",pa:"A",pp:"G",th:"Western tungsten — Sangdong mine in Korea ramping. China dominates tungsten; ex-China supply premium real. Tiny, illiquid, very high optionality.",p:1.2,cur:"CAD",rt:[5,15,80,200,300],pe:null,pet:null,evs:10,evb:null},
  {t:"GLEN.L",n:"Glencore",x:"LSE",l:"raw_metals",tr:3,r:"CH",mc:60,pc:"A",pa:"A",pp:"A",th:"Cobalt + copper + nickel. Diversified miner with multi-bottleneck exposure. Trading franchise adds optionality.",p:380,cur:"GBp",rt:[2,5,-5,-15,75],pe:14,pet:18,evs:0.4,evb:6},

  // HIGH-PURITY QUARTZ
  {t:"SIBELCO",n:"Sibelco",x:"-",l:"quartz",tr:3,r:"BE",mc:0,pc:"G",pa:"G",pp:"G",th:"PRIVATE. Spruce Pine quartz quasi-monopoly. The bottleneck most people don't know about. No clean public access.",p:null,cur:null,rt:[null,null,null,null,null],pe:null,pet:null,evs:null,evb:null},
  {t:"TQC",n:"The Quartz Corp",x:"-",l:"quartz",tr:3,r:"NO",mc:0,pc:"G",pa:"G",pp:"G",th:"PRIVATE (Norwegian Crystallines). Other Spruce Pine major. Inaccessible publicly.",p:null,cur:null,rt:[null,null,null,null,null],pe:null,pet:null,evs:null,evb:null},

  // POWER MANAGEMENT SEMIS (agentic)
  {t:"VICR",n:"Vicor",x:"NASDAQ",l:"power_semi",tr:2,r:"US",mc:2,pc:"G",pa:"G",pp:"S",th:"High-density power modules specifically architected for AI server racks (factorized power). Small cap, volatile, direct AI rack power exposure. Most direct AI power-density play public.",p:55,cur:"USD",rt:[5,12,30,-20,80],pe:35,pet:null,evs:5,evb:24},
  {t:"MPWR",n:"Monolithic Power Systems",x:"NASDAQ",l:"power_semi",tr:2,r:"US",mc:35,pc:"A",pa:"A",pp:"A",th:"PMICs for AI servers. Lost some NVDA share to rumor; reset created opportunity. Triple exposure (server, EV, robotics).",p:760,cur:"USD",rt:[3,7,15,90,180],pe:38,pet:44,evs:18,evb:35},
  {t:"IFX.DE",n:"Infineon Technologies",x:"XETRA",l:"power_semi",tr:2,r:"DE",mc:55,pc:"A",pa:"G",pp:"G",th:"European power semi leader. SiC, GaN, motor control. Auto cycle drag has compressed multiple; agentic server power + physical AI motor drives are real catalysts.",p:42,cur:"EUR",rt:[2,5,5,15,70],pe:18,pet:22,evs:3,evb:9},
  {t:"STM",n:"STMicroelectronics",x:"NYSE",l:"power_semi",tr:2,r:"FR",mc:25,pc:"S",pa:"G",pp:"G",th:"Triple-bottleneck name: MEMS for robots + power semis + SiC. Beaten up on auto cycle. Multiple low; physical AI optionality not priced.",p:27,cur:"USD",rt:[2,5,-25,-15,30],pe:14,pet:18,evs:1.5,evb:6},
  {t:"ON",n:"Onsemi",x:"NASDAQ",l:"power_semi",tr:2,r:"US",mc:30,pc:"S",pa:"A",pp:"A",th:"SiC power leader. Auto-weighted weakness; data center power conversion + EV recovery double catalyst.",p:70,cur:"USD",rt:[3,7,-15,30,160],pe:15,pet:19,evs:4,evb:10},
  {t:"TXN",n:"Texas Instruments",x:"NASDAQ",l:"power_semi",tr:2,r:"US",mc:170,pc:"S",pa:"A",pp:"A",th:"Analog/PMIC megacap. Capacity buildout drag; cycle recovery the play. Less AI-pure.",p:185,cur:"USD",rt:[2,5,10,15,80],pe:30,pet:36,evs:9,evb:18},
  {t:"ADI",n:"Analog Devices",x:"NASDAQ",l:"power_semi",tr:2,r:"US",mc:110,pc:"S",pa:"A",pp:"A",th:"High-end analog/sensing/PMIC. Industrial cycle recovery + AI server power. Quality compounder.",p:220,cur:"USD",rt:[2,5,15,45,130],pe:28,pet:34,evs:11,evb:20},
  {t:"POWI",n:"Power Integrations",x:"NASDAQ",l:"power_semi",tr:2,r:"US",mc:4,pc:"S",pa:"A",pp:"A",th:"Niche power conversion. GaN exposure. Smaller, cycle-sensitive.",p:65,cur:"USD",rt:[2,5,-10,-30,30],pe:22,pet:30,evs:7,evb:18},
  {t:"WOLF",n:"Wolfspeed",x:"NYSE",l:"power_semi",tr:2,r:"US",mc:1,pc:"S",pa:"S",pp:"A",th:"SiC pure-play, deeply troubled. Mohawk Valley ramp painful. Optionality if execution turns.",p:8,cur:"USD",rt:[5,12,-60,-90,-85],pe:null,pet:null,evs:3,evb:null},

  // DPUs & MEMORY INTERFACE (agentic)
  {t:"RMBS",n:"Rambus",x:"NASDAQ",l:"dpu_interface",tr:2,r:"US",mc:8,pc:"A",pa:"G",pp:"S",th:"Memory interface IP royalties — direct DDR5/HBM bit-rate beneficiary. CXL controller business growing. Royalty model underappreciated.",p:75,cur:"USD",rt:[3,8,25,170,280],pe:30,pet:38,evs:18,evb:25},
  {t:"MCHP",n:"Microchip Technology",x:"NASDAQ",l:"dpu_interface",tr:2,r:"US",mc:35,pc:"S",pa:"A",pp:"A",th:"Embedded controllers, CXL, MCUs. Auto/industrial cycle drag. Recovery + agentic interconnect dual catalyst.",p:65,cur:"USD",rt:[2,5,-10,-15,55],pe:18,pet:25,evs:7,evb:16},
  {t:"SMTC",n:"Semtech",x:"NASDAQ",l:"dpu_interface",tr:2,r:"US",mc:3,pc:"A",pa:"A",pp:"S",th:"Copper PHY for AI clusters (post-Sierra Wireless reset). High-leverage AI networking small cap.",p:45,cur:"USD",rt:[4,10,30,-50,30],pe:18,pet:35,evs:4,evb:14},

  // SERVER ODMs
  {t:"SMCI",n:"Super Micro Computer",x:"NASDAQ",l:"server_odm",tr:1,r:"US",mc:25,pc:"R",pa:"A",pp:"S",th:"AI server pure-play. Audit/governance overhang. Multiple compressed from peak. Speculative recovery + structural AI demand.",p:42,cur:"USD",rt:[6,15,-50,250,440],pe:14,pet:18,evs:1,evb:9},
  {t:"2317.TW",n:"Hon Hai Precision",x:"TWSE",l:"server_odm",tr:1,r:"TW",mc:90,pc:"A",pa:"A",pp:"S",th:"Foxconn. AI server assembly + iPhone + EV. Diversified Taiwanese giant. AI server segment growing fastest.",p:180,cur:"TWD",rt:[3,8,40,90,160],pe:14,pet:16,evs:0.3,evb:7},
  {t:"2382.TW",n:"Quanta Computer",x:"TWSE",l:"server_odm",tr:1,r:"TW",mc:35,pc:"A",pa:"G",pp:"S",th:"AI server ODM, key NVDA partner. Taiwanese discount. Agentic capex cycle long-dated. Cheap on PE basis vs SMCI.",p:280,cur:"TWD",rt:[3,9,45,140,280],pe:14,pet:18,evs:1,evb:11},
  {t:"6669.TW",n:"Wiwynn",x:"TWSE",l:"server_odm",tr:1,r:"TW",mc:14,pc:"A",pa:"G",pp:"S",th:"Hyperscaler ODM purer-play than Quanta. AI/cloud server tailwind. Spun from Wistron.",p:3000,cur:"TWD",rt:[4,10,50,300,650],pe:18,pet:22,evs:1.5,evb:13},
  {t:"DELL",n:"Dell Technologies",x:"NYSE",l:"server_odm",tr:1,r:"US",mc:90,pc:"A",pa:"A",pp:"S",th:"AI server business growing fast off PC base. Mixed quality but agentic cycle real.",p:125,cur:"USD",rt:[2,5,30,180,250],pe:14,pet:16,evs:1,evb:10},

  // EDGE / ON-DEVICE AI
  {t:"QCOM",n:"Qualcomm",x:"NASDAQ",l:"edge_ai",tr:1,r:"US",mc:180,pc:"S",pa:"G",pp:"G",th:"Mobile AI + PC + auto + IoT + robotics (Snapdragon Ride). Trades at deep discount to AI peer group. Multi-vertical edge inference play.",p:165,cur:"USD",rt:[2,5,5,55,80],pe:14,pet:17,evs:4,evb:11},
  {t:"AAPL",n:"Apple",x:"NASDAQ",l:"edge_ai",tr:1,r:"US",mc:3500,pc:"S",pa:"A",pp:"A",th:"Vertical on-device AI. Vision Pro physical AI optionality. Multiple full.",p:225,cur:"USD",rt:[2,4,10,60,160],pe:30,pet:34,evs:8,evb:24},
  {t:"2454.TW",n:"MediaTek",x:"TWSE",l:"edge_ai",tr:1,r:"TW",mc:80,pc:"S",pa:"A",pp:"A",th:"Android-side AI SoCs. NVDA partnership for AI PC opens optionality. Taiwanese discount.",p:1400,cur:"TWD",rt:[3,7,15,55,90],pe:18,pet:22,evs:4,evb:14},

  // === DATACENTER PHYSICAL STACK ===
  // DC OPERATORS
  {t:"DLR",n:"Digital Realty Trust",x:"NYSE",l:"dc_operators",tr:1,r:"US",mc:55,pc:"A",pa:"A",pp:"S",th:"Largest DC REIT. AI capacity in demand. REIT structure caps upside but yield + growth combo.",p:170,cur:"USD",rt:[2,5,15,40,30],pe:null,pet:null,evs:14,evb:24},
  {t:"EQIX",n:"Equinix",x:"NASDAQ",l:"dc_operators",tr:1,r:"US",mc:80,pc:"A",pa:"A",pp:"S",th:"Premium DC REIT. Interconnection moat. Slower AI ramp but quality.",p:880,cur:"USD",rt:[2,4,10,30,40],pe:null,pet:null,evs:13,evb:24},
  {t:"IRM",n:"Iron Mountain",x:"NYSE",l:"dc_operators",tr:1,r:"US",mc:30,pc:"A",pa:"A",pp:"S",th:"Storage REIT pivoting to DC. Less pure but cheaper, growing.",p:100,cur:"USD",rt:[2,5,30,150,180],pe:null,pet:null,evs:6,evb:18},

  // POWER GENERATION
  {t:"CEG",n:"Constellation Energy",x:"NASDAQ",l:"power_gen",tr:1,r:"US",mc:80,pc:"R",pa:"A",pp:"S",th:"Largest US nuclear fleet. Microsoft Three Mile Island deal landmark. AI-driven PPA rerate already happened.",p:255,cur:"USD",rt:[3,8,60,400,500],pe:30,pet:35,evs:6,evb:14},
  {t:"VST",n:"Vistra Corp",x:"NYSE",l:"power_gen",tr:1,r:"US",mc:45,pc:"R",pa:"A",pp:"S",th:"Gas + nuclear merchant power. Multi-bagged on AI demand thesis. Priced in but durable.",p:130,cur:"USD",rt:[3,8,90,800,650],pe:22,pet:30,evs:3,evb:10},
  {t:"TLN",n:"Talen Energy",x:"NASDAQ",l:"power_gen",tr:1,r:"US",mc:11,pc:"R",pa:"A",pp:"S",th:"Susquehanna nuclear powering AWS. Pure AI power thesis. Has run hard.",p:230,cur:"USD",rt:[3,8,150,null,null],pe:25,pet:35,evs:5,evb:13},
  {t:"NEE",n:"NextEra Energy",x:"NYSE",l:"power_gen",tr:1,r:"US",mc:160,pc:"A",pa:"A",pp:"S",th:"Largest US renewable developer + Florida utility. AI demand a growth lever. Regulated stability.",p:80,cur:"USD",rt:[1,3,10,5,30],pe:22,pet:25,evs:6,evb:14},
  {t:"D",n:"Dominion Energy",x:"NYSE",l:"power_gen",tr:1,r:"US",mc:50,pc:"A",pa:"A",pp:"S",th:"Virginia utility — DC alley operator. Data center load growth largest in US. Regulated, slower.",p:58,cur:"USD",rt:[2,5,15,5,10],pe:18,pet:20,evs:4,evb:11},

  // SMR / NEXT-GEN NUCLEAR
  {t:"BWXT",n:"BWX Technologies",x:"NYSE",l:"smr",tr:2,r:"US",mc:11,pc:"A",pa:"A",pp:"S",th:"Naval nuclear + SMR fuel fabrication. Defense base + SMR optionality. Quality compounder.",p:120,cur:"USD",rt:[3,7,25,180,260],pe:30,pet:36,evs:4,evb:18},
  {t:"SMR",n:"NuScale Power",x:"NYSE",l:"smr",tr:2,r:"US",mc:5,pc:"A",pa:"A",pp:"S",th:"NRC-certified SMR design. Speculative; no near-term cash. Long-cycle optionality.",p:25,cur:"USD",rt:[4,12,200,null,null],pe:null,pet:null,evs:null,evb:null},
  {t:"OKLO",n:"Oklo",x:"NYSE",l:"smr",tr:2,r:"US",mc:4,pc:"A",pa:"A",pp:"S",th:"Sam Altman-backed micro-reactor. Pure speculation. Hyperscaler PPA optionality.",p:35,cur:"USD",rt:[5,15,400,null,null],pe:null,pet:null,evs:null,evb:null},
  {t:"NNE",n:"Nano Nuclear Energy",x:"NASDAQ",l:"smr",tr:2,r:"US",mc:1,pc:"A",pa:"A",pp:"S",th:"Micro-reactor startup. Highly speculative.",p:30,cur:"USD",rt:[6,18,150,null,null],pe:null,pet:null,evs:null,evb:null},

  // NUCLEAR FUEL
  {t:"CCJ",n:"Cameco",x:"NYSE",l:"nuclear_fuel",tr:1,r:"CA",mc:25,pc:"A",pa:"A",pp:"S",th:"Largest Western uranium miner. Nuclear renaissance thesis well-priced. Westinghouse stake added.",p:55,cur:"USD",rt:[3,8,40,170,360],pe:35,pet:55,evs:8,evb:25},
  {t:"KAP.L",n:"Kazatomprom",x:"LSE",l:"nuclear_fuel",tr:1,r:"KZ",mc:11,pc:"A",pa:"A",pp:"S",th:"World's largest uranium producer. Kazakhstan exposure. Cheaper than CCJ.",p:45,cur:"USD",rt:[2,5,15,80,110],pe:14,pet:16,evs:6,evb:9},
  {t:"LEU",n:"Centrus Energy",x:"AMEX",l:"nuclear_fuel",tr:2,r:"US",mc:1.5,pc:"G",pa:"G",pp:"S",th:"Only US HALEU enrichment capability. SMR fuel critical path. Tiny float, monopoly-like position for next-gen reactor fuel.",p:90,cur:"USD",rt:[5,15,90,600,1100],pe:25,pet:35,evs:4,evb:18},
  {t:"UUUU",n:"Energy Fuels",x:"AMEX",l:"nuclear_fuel",tr:2,r:"US",mc:1,pc:"A",pa:"A",pp:"A",th:"Uranium + rare earths Utah operations. Dual exposure. Speculative.",p:6,cur:"USD",rt:[4,10,-10,15,80],pe:null,pet:null,evs:5,evb:null},

  // TURBINES & BACKUP POWER
  {t:"GEV",n:"GE Vernova",x:"NYSE",l:"turbines",tr:1,r:"US",mc:90,pc:"R",pa:"A",pp:"S",th:"Gas turbines + grid + wind. Order book to 2028+. Has rerated significantly post-spin.",p:340,cur:"USD",rt:[3,8,75,null,null],pe:42,pet:55,evs:2.5,evb:30},
  {t:"ENR.DE",n:"Siemens Energy",x:"XETRA",l:"turbines",tr:1,r:"DE",mc:50,pc:"A",pa:"A",pp:"S",th:"Turbines + grid + wind. Comeback story; Siemens Gamesa drag resolving. Cheaper than GEV.",p:55,cur:"EUR",rt:[3,7,75,330,150],pe:22,pet:38,evs:0.8,evb:18},
  {t:"7011.JP",n:"Mitsubishi Heavy",x:"TSE",l:"turbines",tr:1,r:"JP",mc:55,pc:"A",pa:"A",pp:"S",th:"Gas turbines + defense + nuclear forgings (JSW majority owner). Multi-thematic Japanese conglomerate.",p:2400,cur:"JPY",rt:[3,7,40,280,440],pe:22,pet:28,evs:1.5,evb:14},
  {t:"CMI",n:"Cummins",x:"NYSE",l:"turbines",tr:1,r:"US",mc:55,pc:"A",pa:"A",pp:"S",th:"Backup generators for data centers + engines. Steady industrial; AI capex tailwind.",p:380,cur:"USD",rt:[2,5,20,100,200],pe:18,pet:22,evs:2,evb:14},
  {t:"CAT",n:"Caterpillar",x:"NYSE",l:"turbines",tr:1,r:"US",mc:170,pc:"A",pa:"A",pp:"S",th:"Heavy equipment + backup power for data centers. Diversified industrial.",p:360,cur:"USD",rt:[2,5,15,90,200],pe:18,pet:20,evs:2.5,evb:14},
  {t:"GNRC",n:"Generac",x:"NYSE",l:"turbines",tr:1,r:"US",mc:9,pc:"A",pa:"A",pp:"S",th:"Generator leader. Residential drag, commercial DC tailwind.",p:160,cur:"USD",rt:[2,5,10,-40,20],pe:18,pet:22,evs:2.5,evb:14},

  // TURBINE SUPERALLOYS (T3)
  {t:"HWM",n:"Howmet Aerospace",x:"NYSE",l:"turbine_alloys",tr:3,r:"US",mc:55,pc:"A",pa:"S",pp:"S",th:"Single-crystal turbine blade castings near-monopoly. Order book stretched. Has rerated significantly.",p:130,cur:"USD",rt:[3,8,80,330,440],pe:42,pet:48,evs:8,evb:25},

  // NUCLEAR FORGINGS (T3)
  {t:"5631.JP",n:"Japan Steel Works",x:"TSE",l:"nuclear_forgings",tr:3,r:"JP",mc:3,pc:"G",pa:"A",pp:"S",th:"Ultra-large forgings for nuclear reactor pressure vessels. Near-monopoly with Doosan. Unloved Japanese small/mid cap with multi-cycle nuclear tailwind.",p:4000,cur:"JPY",rt:[4,10,40,180,260],pe:14,pet:18,evs:1.2,evb:9},
  {t:"034020.KS",n:"Doosan Enerbility",x:"KRX",l:"nuclear_forgings",tr:3,r:"KR",mc:9,pc:"G",pa:"A",pp:"S",th:"Korean reactor vessels + gas turbines. Dual-bottleneck Korean discount name. SMR forging optionality.",p:25000,cur:"KRW",rt:[4,10,50,90,180],pe:18,pet:24,evs:1.5,evb:11},

  // CENTRIFUGE CARBON FIBER (T3)
  {t:"3402.JP",n:"Toray Industries",x:"TSE",l:"centrifuge_cf",tr:3,r:"JP",mc:11,pc:"G",pa:"A",pp:"G",th:"World's largest carbon fiber producer. Enrichment centrifuges + aerospace + robotics structural materials. Multi-thematic, beaten on chemicals cycle.",p:900,cur:"JPY",rt:[2,5,15,30,40],pe:18,pet:22,evs:0.8,evb:8},
  {t:"3401.JP",n:"Teijin",x:"TSE",l:"centrifuge_cf",tr:3,r:"JP",mc:2,pc:"A",pa:"A",pp:"A",th:"#2 carbon fiber + aramid + plastics. Smaller, cheaper than Toray.",p:1300,cur:"JPY",rt:[2,5,-5,-25,-20],pe:14,pet:18,evs:0.5,evb:7},
  {t:"HXL",n:"Hexcel",x:"NYSE",l:"centrifuge_cf",tr:3,r:"US",mc:5,pc:"A",pa:"S",pp:"A",th:"US carbon fiber. Aerospace recovery + robotics adjacency.",p:60,cur:"USD",rt:[2,5,-10,-20,-30],pe:30,pet:38,evs:3,evb:18},

  // TRANSFORMERS & SWITCHGEAR
  {t:"ETN",n:"Eaton Corporation",x:"NYSE",l:"transformers",tr:1,r:"IE",mc:135,pc:"R",pa:"A",pp:"S",th:"Electrical equipment leader. AI/DC capex pull. Has rerated; quality compounder.",p:340,cur:"USD",rt:[2,5,15,170,250],pe:32,pet:36,evs:5,evb:22},
  {t:"SU.PA",n:"Schneider Electric",x:"EPA",l:"transformers",tr:1,r:"FR",mc:160,pc:"A",pa:"A",pp:"S",th:"Power management + automation. DC capex tailwind. European discount vs Eaton.",p:230,cur:"EUR",rt:[2,5,20,90,150],pe:28,pet:32,evs:4,evb:18},
  {t:"ABBN.SW",n:"ABB",x:"SIX",l:"transformers",tr:1,r:"CH",mc:115,pc:"A",pa:"A",pp:"A",th:"Electrification + robotics. Triple-tailwind name (DC power, robotics, EV).",p:55,cur:"CHF",rt:[2,5,15,70,120],pe:25,pet:28,evs:3,evb:16},
  {t:"267260.KS",n:"Hyundai Electric",x:"KRX",l:"transformers",tr:1,r:"KR",mc:5,pc:"G",pa:"A",pp:"S",th:"Korean transformer maker. Massive backlog from US utility orders. Korean discount despite multi-year visibility. Underappreciated.",p:300000,cur:"KRW",rt:[5,12,60,500,800],pe:18,pet:24,evs:2,evb:14},
  {t:"HPS-A.TO",n:"Hammond Power Solutions",x:"TSX",l:"transformers",tr:1,r:"CA",mc:1,pc:"G",pa:"A",pp:"S",th:"Canadian transformer maker. Small cap, illiquid, direct grid buildout exposure. Less covered than US peers.",p:110,cur:"CAD",rt:[4,10,30,380,720],pe:18,pet:22,evs:2,evb:11},
  {t:"NVT",n:"nVent Electric",x:"NYSE",l:"transformers",tr:1,r:"US",mc:12,pc:"A",pa:"A",pp:"S",th:"Electrical enclosures + thermal + connections. DC capex play. Less covered mid-cap.",p:72,cur:"USD",rt:[2,5,20,90,160],pe:20,pet:24,evs:3,evb:14},
  {t:"HUBB",n:"Hubbell",x:"NYSE",l:"transformers",tr:1,r:"US",mc:23,pc:"A",pa:"A",pp:"S",th:"Grid components + electrical products. Quality industrial with grid investment tailwind.",p:430,cur:"USD",rt:[2,5,5,90,180],pe:25,pet:28,evs:5,evb:16},

  // GOES STEEL (T3) — the real choke point
  {t:"CLF",n:"Cleveland-Cliffs",x:"NYSE",l:"goes_steel",tr:3,r:"US",mc:7,pc:"G",pa:"G",pp:"S",th:"Only US producer of grain-oriented electrical steel (GOES). Strategic for every Made-in-America transformer. Cyclical steel exposure but unique GOES asset. Asymmetric upside if US grid buildout accelerates.",p:14,cur:"USD",rt:[3,8,-5,-25,80],pe:14,pet:null,evs:0.6,evb:7},
  {t:"5401.JP",n:"Nippon Steel",x:"TSE",l:"goes_steel",tr:3,r:"JP",mc:22,pc:"A",pa:"A",pp:"S",th:"Global GOES leader. US Steel deal saga overhang. Japanese discount.",p:3000,cur:"JPY",rt:[2,5,-5,40,80],pe:9,pet:11,evs:0.5,evb:6},
  {t:"5411.JP",n:"JFE Holdings",x:"TSE",l:"goes_steel",tr:3,r:"JP",mc:9,pc:"A",pa:"A",pp:"S",th:"#2 Japanese steel + GOES. Cheaper than Nippon. Cyclical play.",p:2100,cur:"JPY",rt:[2,5,-10,30,60],pe:9,pet:12,evs:0.4,evb:6},
  {t:"005490.KS",n:"POSCO",x:"KRX",l:"goes_steel",tr:3,r:"KR",mc:18,pc:"A",pa:"A",pp:"S",th:"Korean steel giant + GOES. Battery materials optionality.",p:280000,cur:"KRW",rt:[2,5,-15,-30,30],pe:8,pet:12,evs:0.6,evb:6},

  // GRID EPC
  {t:"PWR",n:"Quanta Services",x:"NYSE",l:"grid_epc",tr:1,r:"US",mc:50,pc:"R",pa:"A",pp:"S",th:"Largest US grid construction. Multi-year backlog. Premium valuation reflects monopoly-like position.",p:325,cur:"USD",rt:[2,5,30,160,330],pe:35,pet:42,evs:2,evb:24},
  {t:"MYRG",n:"MYR Group",x:"NASDAQ",l:"grid_epc",tr:1,r:"US",mc:2,pc:"A",pa:"A",pp:"S",th:"Smaller grid EPC. Recent execution stumbles; recovery play.",p:140,cur:"USD",rt:[3,7,-15,-10,80],pe:18,pet:25,evs:0.6,evb:11},
  {t:"MTZ",n:"MasTec",x:"NYSE",l:"grid_epc",tr:1,r:"US",mc:11,pc:"A",pa:"A",pp:"S",th:"Diversified infrastructure (grid, pipeline, telecom). DC capex pull.",p:140,cur:"USD",rt:[3,7,15,30,140],pe:22,pet:30,evs:0.9,evb:13},
  {t:"EME",n:"EMCOR Group",x:"NYSE",l:"grid_epc",tr:1,r:"US",mc:25,pc:"A",pa:"A",pp:"S",th:"Mechanical/electrical contracting. DC build leader. Has run on AI thesis.",p:540,cur:"USD",rt:[3,8,40,330,540],pe:24,pet:28,evs:1.5,evb:16},
  {t:"FIX",n:"Comfort Systems USA",x:"NYSE",l:"grid_epc",tr:1,r:"US",mc:18,pc:"A",pa:"A",pp:"S",th:"HVAC/mechanical contracting. Pure-ish DC tailwind. Mid-cap, premium multiple.",p:500,cur:"USD",rt:[3,8,80,440,800],pe:30,pet:36,evs:2,evb:22},

  // COOLING
  {t:"VRT",n:"Vertiv Holdings",x:"NYSE",l:"cooling",tr:1,r:"US",mc:50,pc:"R",pa:"A",pp:"S",th:"Liquid cooling + power for AI racks. Multi-bagged on AI capex. Has rerated significantly.",p:130,cur:"USD",rt:[3,8,90,1200,null],pe:42,pet:55,evs:6,evb:32},
  {t:"MOD",n:"Modine Manufacturing",x:"NYSE",l:"cooling",tr:1,r:"US",mc:6,pc:"R",pa:"A",pp:"S",th:"Air-to-liquid HVAC for DCs. Multi-bagged. Less liquid-cooling pure than Vertiv.",p:110,cur:"USD",rt:[3,8,75,750,1300],pe:25,pet:32,evs:1.5,evb:18},
  {t:"MTRS.ST",n:"Munters Group",x:"STO",l:"cooling",tr:1,r:"SE",mc:3,pc:"G",pa:"A",pp:"S",th:"Swedish data center cooling + battery cooling. Less covered than Vertiv/Modine. Premium liquid cooling exposure at discount.",p:170,cur:"SEK",rt:[3,8,30,150,280],pe:25,pet:30,evs:3,evb:16},
  {t:"TT",n:"Trane Technologies",x:"NYSE",l:"cooling",tr:1,r:"US",mc:90,pc:"A",pa:"A",pp:"S",th:"HVAC megacap. DC adjacency. Quality compounder, premium multiple.",p:400,cur:"USD",rt:[2,5,25,200,290],pe:32,pet:36,evs:5,evb:24},
  {t:"CARR",n:"Carrier Global",x:"NYSE",l:"cooling",tr:1,r:"US",mc:60,pc:"A",pa:"A",pp:"S",th:"HVAC. Less DC-pure than Trane. Multiple lower.",p:70,cur:"USD",rt:[2,5,10,90,140],pe:22,pet:25,evs:3,evb:18},
  {t:"JCI",n:"Johnson Controls",x:"NYSE",l:"cooling",tr:1,r:"US",mc:55,pc:"A",pa:"A",pp:"S",th:"HVAC + building tech. DC adjacency.",p:85,cur:"USD",rt:[2,5,30,55,90],pe:22,pet:25,evs:2,evb:16},

  // COOLING INPUTS (T3)
  {t:"MLI",n:"Mueller Industries",x:"NYSE",l:"cooling_supply",tr:3,r:"US",mc:9,pc:"G",pa:"A",pp:"S",th:"Copper tube/pipe leader. Direct cooling buildout exposure. Smaller, under-covered. AI/DC tailwind not in multiple.",p:80,cur:"USD",rt:[3,8,30,160,280],pe:14,pet:16,evs:1.5,evb:7},
  {t:"6367.JP",n:"Daikin Industries",x:"TSE",l:"cooling_supply",tr:3,r:"JP",mc:55,pc:"A",pa:"A",pp:"S",th:"HVAC + refrigerants global leader. DC adjacency + immersion cooling fluids optionality.",p:21000,cur:"JPY",rt:[2,5,5,20,40],pe:22,pet:25,evs:2,evb:13},
  {t:"CC",n:"Chemours",x:"NYSE",l:"cooling_supply",tr:3,r:"US",mc:3,pc:"A",pa:"A",pp:"S",th:"Specialty refrigerants + fluoropolymers. Litigation overhang; rerate optionality if cleared. Immersion cooling exposure.",p:20,cur:"USD",rt:[3,8,-15,-30,-20],pe:8,pet:14,evs:1,evb:7},

  // CABLES & FIBER
  {t:"GLW",n:"Corning",x:"NYSE",l:"cables",tr:2,r:"US",mc:35,pc:"G",pa:"A",pp:"S",th:"ULE glass for EUV masks (Hoya supplier) + fiber optic cable + display glass. Triple-thematic. Fiber business AI-pulled.",p:42,cur:"USD",rt:[2,5,30,30,50],pe:22,pet:28,evs:3,evb:14},
  {t:"PRY.MI",n:"Prysmian",x:"MIL",l:"cables",tr:1,r:"IT",mc:20,pc:"A",pa:"A",pp:"S",th:"World's largest cable maker. Grid + DC + EV. Italian discount.",p:70,cur:"EUR",rt:[2,5,40,150,300],pe:20,pet:24,evs:1,evb:13},
  {t:"NEX.PA",n:"Nexans",x:"EPA",l:"cables",tr:1,r:"FR",mc:5,pc:"A",pa:"A",pp:"S",th:"#2 European cable. Submarine + grid. Cheaper than Prysmian.",p:120,cur:"EUR",rt:[2,5,30,90,250],pe:18,pet:22,evs:0.6,evb:11},
  {t:"ATKR",n:"Atkore",x:"NYSE",l:"cables",tr:1,r:"US",mc:3,pc:"A",pa:"A",pp:"S",th:"Electrical conduit + cable management. Construction-cycle drag; DC tailwind real.",p:80,cur:"USD",rt:[3,8,-30,-15,180],pe:11,pet:14,evs:1.5,evb:6},
  {t:"5802.JP",n:"Sumitomo Electric",x:"TSE",l:"cables",tr:2,r:"JP",mc:14,pc:"A",pa:"A",pp:"S",th:"Optical fiber + automotive cables. DC interconnect adjacency. Japanese discount.",p:2900,cur:"JPY",rt:[2,5,10,55,90],pe:11,pet:13,evs:0.5,evb:7},
  {t:"5803.JP",n:"Fujikura",x:"TSE",l:"cables",tr:2,r:"JP",mc:4,pc:"G",pa:"A",pp:"S",th:"Optical fiber + electronics. Smaller Japanese cable maker. Hyperscaler fiber pull underappreciated.",p:2200,cur:"JPY",rt:[3,8,50,330,580],pe:18,pet:22,evs:0.6,evb:11},

  // === PHYSICAL AI STACK ===
  // PRECISION REDUCERS — humanoid choke point #1
  {t:"6324.JP",n:"Harmonic Drive Systems",x:"TSE",l:"reducers",tr:1,r:"JP",mc:3,pc:"S",pa:"S",pp:"G",th:"Invented the strain-wave gear. Near-duopoly with Nabtesco for precision reducers. Direct humanoid pure-play (20-40 reducers per robot). Stock has run on Optimus speculation but capacity buildout takes years — physical AI scaling means structural demand multiples of current capacity.",p:4500,cur:"JPY",rt:[4,10,15,5,30],pe:35,pet:50,evs:6,evb:22},
  {t:"6268.JP",n:"Nabtesco",x:"TSE",l:"reducers",tr:1,r:"JP",mc:3,pc:"S",pa:"S",pp:"G",th:"Cycloidal reducers for industrial robots, expanding into humanoid joint motors. Japanese industrial discount. Pure-play physical AI bottleneck.",p:2500,cur:"JPY",rt:[3,8,5,-15,10],pe:22,pet:28,evs:1.5,evb:13},
  {t:"6302.JP",n:"Sumitomo Heavy Industries",x:"TSE",l:"reducers",tr:1,r:"JP",mc:4,pc:"S",pa:"S",pp:"A",th:"Diversified heavy machinery + reducers (cyclo-drive). Conglomerate structure dilutes physical AI thesis.",p:3500,cur:"JPY",rt:[2,5,0,20,50],pe:11,pet:13,evs:0.4,evb:7},

  // SERVO MOTORS & DRIVES
  {t:"6594.JP",n:"Nidec",x:"TSE",l:"servo_motors",tr:1,r:"JP",mc:25,pc:"S",pa:"S",pp:"G",th:"Mr. Brushless Motor. Explicit humanoid actuator strategy. Stock depressed on auto/EV cycle. Physical AI optionality not in current multiple. Multi-bagger if humanoid scales play out.",p:2800,cur:"JPY",rt:[3,8,-10,-25,-15],pe:18,pet:22,evs:1.5,evb:12},
  {t:"6506.JP",n:"Yaskawa Electric",x:"TSE",l:"servo_motors",tr:1,r:"JP",mc:9,pc:"S",pa:"S",pp:"A",th:"Servo + drive leader + industrial robots. Japanese discount. Physical AI exposure broader than humanoid.",p:3200,cur:"JPY",rt:[2,5,-10,-15,30],pe:22,pet:26,evs:1.5,evb:14},
  {t:"6954.JP",n:"Fanuc",x:"TSE",l:"servo_motors",tr:1,r:"JP",mc:30,pc:"S",pa:"S",pp:"A",th:"Industrial robot leader. Premium multiple. Physical AI tailwind real but premium-priced.",p:3800,cur:"JPY",rt:[2,5,5,-25,20],pe:30,pet:36,evs:3,evb:18},
  {t:"6503.JP",n:"Mitsubishi Electric",x:"TSE",l:"servo_motors",tr:1,r:"JP",mc:35,pc:"S",pa:"A",pp:"A",th:"Factory automation + power semis + grid. Multi-thematic Japanese conglomerate.",p:2700,cur:"JPY",rt:[2,5,15,55,90],pe:14,pet:16,evs:0.7,evb:9},
  {t:"ROK",n:"Rockwell Automation",x:"NYSE",l:"servo_motors",tr:1,r:"US",mc:35,pc:"S",pa:"A",pp:"A",th:"US factory automation leader. Cyclical industrial; reshoring tailwind. Premium multiple.",p:300,cur:"USD",rt:[2,5,10,5,45],pe:24,pet:28,evs:4,evb:18},

  // LINEAR MOTION
  {t:"6481.JP",n:"THK",x:"TSE",l:"linear_motion",tr:1,r:"JP",mc:3,pc:"G",pa:"A",pp:"G",th:"Linear motion / ball screws / LM guides. Dual exposure: pulled by BOTH fab buildout AND robotics. Multi-tailwind name often overlooked. Japanese discount.",p:3000,cur:"JPY",rt:[3,8,10,5,60],pe:18,pet:22,evs:1,evb:11},
  {t:"2049.TW",n:"HIWIN Technologies",x:"TWSE",l:"linear_motion",tr:1,r:"TW",mc:2,pc:"A",pa:"A",pp:"G",th:"Taiwanese linear motion. Same dual exposure as THK. Smaller, more volatile.",p:230,cur:"TWD",rt:[3,8,5,-30,60],pe:22,pet:30,evs:2,evb:14},
  {t:"6471.JP",n:"NSK",x:"TSE",l:"linear_motion",tr:1,r:"JP",mc:3,pc:"S",pa:"S",pp:"A",th:"Bearings + linear motion + auto. Auto-cycle drag. Diversified play.",p:800,cur:"JPY",rt:[2,5,-5,-20,20],pe:14,pet:18,evs:0.5,evb:7},

  // IMAGE SENSORS
  {t:"6758.JP",n:"Sony Group",x:"TSE",l:"image_sensors",tr:1,r:"JP",mc:115,pc:"A",pa:"A",pp:"G",th:"~50%+ global CMOS image sensor share. Every robot needs cameras. Conglomerate structure (games + media + sensors) trades at SOTP discount. Image sensor dominance in physical AI not priced.",p:18,cur:"USD",rt:[2,5,30,40,90],pe:18,pet:22,evs:2,evb:11},
  {t:"2382.HK",n:"Sunny Optical Tech",x:"SEHK",l:"image_sensors",tr:1,r:"HK",mc:9,pc:"A",pa:"A",pp:"A",th:"Camera modules. Chinese listing creates ownership friction. Smartphone-heavy but auto + robotics tailwind.",p:75,cur:"HKD",rt:[3,8,30,-40,5],pe:22,pet:30,evs:1.5,evb:14},
  {t:"3008.TW",n:"Largan Precision",x:"TWSE",l:"image_sensors",tr:1,r:"TW",mc:6,pc:"S",pa:"S",pp:"A",th:"Premium camera lenses, Taiwanese. iPhone-concentrated; robotics adjacency.",p:2700,cur:"TWD",rt:[2,5,15,15,30],pe:14,pet:18,evs:3,evb:11},

  // MEMS, IMU & FORCE SENSORS
  {t:"6762.JP",n:"TDK",x:"TSE",l:"mems_sensors",tr:1,r:"JP",mc:13,pc:"S",pa:"A",pp:"G",th:"Owns InvenSense (IMUs). MEMS + magnets + batteries. Triple physical AI exposure across one Japanese mid-cap.",p:1700,cur:"JPY",rt:[2,5,10,30,55],pe:14,pet:17,evs:1,evb:8},

  // LIDAR / 3D SENSING
  {t:"HSAI",n:"Hesai Group",x:"NASDAQ",l:"lidar",tr:2,r:"CN",mc:1,pc:"A",pa:"A",pp:"A",th:"Chinese LiDAR leader. Geopolitical overhang heavy. Cheap if scale plays out — high optionality.",p:9,cur:"USD",rt:[5,15,30,null,null],pe:null,pet:null,evs:3,evb:null},
  {t:"LAZR",n:"Luminar Technologies",x:"NASDAQ",l:"lidar",tr:2,r:"US",mc:0.3,pc:"S",pa:"S",pp:"A",th:"Auto LiDAR, struggled commercially. Speculative recovery.",p:5,cur:"USD",rt:[3,8,-70,-95,-95],pe:null,pet:null,evs:3,evb:null},
  {t:"OUST",n:"Ouster",x:"NYSE",l:"lidar",tr:2,r:"US",mc:0.5,pc:"S",pa:"S",pp:"A",th:"Solid-state LiDAR. Smaller, post-merger consolidation. Speculative.",p:10,cur:"USD",rt:[5,12,20,-90,-90],pe:null,pet:null,evs:5,evb:null},

  // EDGE AI FOR ROBOTICS
  {t:"AMBA",n:"Ambarella",x:"NASDAQ",l:"edge_ai_robot",tr:1,r:"US",mc:2,pc:"S",pa:"A",pp:"G",th:"Pure-play computer vision SoCs. Small cap, beaten down. Direct robotics + auto vision exposure. Has been hated; setup attractive.",p:55,cur:"USD",rt:[4,10,-15,-50,-30],pe:null,pet:null,evs:6,evb:null},
  {t:"MBLY",n:"Mobileye",x:"NASDAQ",l:"edge_ai_robot",tr:1,r:"IL",mc:14,pc:"S",pa:"A",pp:"A",th:"Auto AI. Commercial struggles. Post-IPO derate. Robotics adjacency limited.",p:18,cur:"USD",rt:[3,8,-50,null,null],pe:30,pet:null,evs:5,evb:30},
  {t:"9660.HK",n:"Horizon Robotics",x:"SEHK",l:"edge_ai_robot",tr:1,r:"CN",mc:9,pc:"S",pa:"A",pp:"A",th:"Chinese auto AI. Geopolitical overhang. Recent IPO.",p:7,cur:"HKD",rt:[3,8,null,null,null],pe:null,pet:null,evs:18,evb:null},

  // ENCODERS & METROLOGY
  {t:"RSW.L",n:"Renishaw",x:"LSE",l:"encoders",tr:2,r:"UK",mc:3,pc:"A",pa:"A",pp:"G",th:"UK metrology + encoders. Every actuator needs position encoders. Underappreciated UK mid-cap with direct physical AI exposure. Founder structure limits speculative interest = inefficiency.",p:4000,cur:"GBp",rt:[2,5,10,-25,30],pe:22,pet:28,evs:3,evb:14},

  // CONNECTORS & CABLES
  {t:"APH",n:"Amphenol",x:"NYSE",l:"connectors",tr:1,r:"US",mc:90,pc:"A",pa:"A",pp:"A",th:"Interconnect leader. Robotics + DC + EV triple-thematic. Quality compounder, premium multiple.",p:75,cur:"USD",rt:[2,5,35,140,260],pe:32,pet:36,evs:6,evb:22},
  {t:"TEL",n:"TE Connectivity",x:"NYSE",l:"connectors",tr:1,r:"CH",mc:50,pc:"A",pa:"A",pp:"A",th:"Same story as Amphenol. Slightly cheaper, less premium.",p:165,cur:"USD",rt:[2,5,20,60,130],pe:20,pet:24,evs:3,evb:13},
  {t:"BDC",n:"Belden",x:"NYSE",l:"connectors",tr:1,r:"US",mc:5,pc:"A",pa:"A",pp:"A",th:"Industrial cabling + networking. Smaller, mid-cap. AI/industrial dual.",p:110,cur:"USD",rt:[2,5,15,50,110],pe:14,pet:16,evs:1.5,evb:11},

  // ROBOT OEMs
  {t:"TSLA",n:"Tesla",x:"NASDAQ",l:"robot_oem",tr:1,r:"US",mc:1100,pc:"S",pa:"S",pp:"R",th:"Optimus humanoid optionality embedded in stock price. EV core stagnant; valuation premium entirely about robotics + FSD. Most priced-in humanoid play in market.",p:340,cur:"USD",rt:[3,8,30,80,560],pe:90,pet:130,evs:11,evb:60},
  {t:"ISRG",n:"Intuitive Surgical",x:"NASDAQ",l:"robot_oem",tr:1,r:"US",mc:170,pc:"S",pa:"S",pp:"A",th:"Surgical robot monopoly. Quality compounder. Premium multiple.",p:480,cur:"USD",rt:[2,5,20,90,140],pe:55,pet:60,evs:20,evb:42},
  {t:"SYM",n:"Symbotic",x:"NASDAQ",l:"robot_oem",tr:1,r:"US",mc:13,pc:"A",pa:"A",pp:"A",th:"Warehouse robotics + Walmart partnership. Concentration risk but pure-play physical AI public name.",p:23,cur:"USD",rt:[5,12,-30,null,null],pe:50,pet:null,evs:6,evb:35},
  {t:"ABBN.SW_RB",n:"ABB (Robotics)",x:"SIX",l:"robot_oem",tr:1,r:"CH",mc:0,pc:"-",pa:"-",pp:"A",th:"See ABB under Transformers — also major industrial robot OEM. Single ticker, dual stack.",p:null,cur:null,rt:[null,null,null,null,null],pe:null,pet:null,evs:null,evb:null},
  {t:"9880.HK",n:"UBTech Robotics",x:"SEHK",l:"robot_oem",tr:1,r:"CN",mc:3,pc:"S",pa:"S",pp:"A",th:"Chinese humanoid OEM. Speculative, geopolitical overhang.",p:55,cur:"HKD",rt:[5,15,80,null,null],pe:null,pet:null,evs:30,evb:null},

  // === TIER 4 COMPANIES ===
  // PCBs & Substrates
  {t:"3037.TW",n:"Unimicron Technology",x:"TWSE",l:"pcb_substrates",tr:4,r:"TW",mc:6,pc:"G",pa:"A",pp:"S",th:"Taiwanese PCB + ABF substrate leader. Direct AI server exposure. Less covered than substrate cousin Ibiden. Multi-vector Taiwanese mid-cap.",p:140,cur:"TWD",rt:[3,8,40,180,260],pe:18,pet:22,evs:2,evb:14},
  {t:"8046.TW",n:"Nan Ya PCB",x:"TWSE",l:"pcb_substrates",tr:4,r:"TW",mc:3,pc:"G",pa:"A",pp:"S",th:"Taiwanese ABF substrate + PCB. Direct AI server exposure. Smaller, less covered than Unimicron.",p:280,cur:"TWD",rt:[4,10,55,90,180],pe:14,pet:18,evs:1.5,evb:9},
  {t:"TTMI",n:"TTM Technologies",x:"NASDAQ",l:"pcb_substrates",tr:4,r:"US",mc:2.5,pc:"A",pa:"A",pp:"S",th:"US PCB maker. Defense + AI server dual exposure. Smaller cap, recovery candidate.",p:22,cur:"USD",rt:[3,8,40,150,160],pe:14,pet:18,evs:1,evb:8},
  {t:"4958.TW",n:"Zhen Ding Technology",x:"TWSE",l:"pcb_substrates",tr:4,r:"TW",mc:5,pc:"A",pa:"A",pp:"S",th:"Foxconn-affiliated PCB maker. Apple-heavy mix; AI server diversification growing.",p:130,cur:"TWD",rt:[3,7,30,90,130],pe:14,pet:16,evs:1,evb:8},
  // Passive Components
  {t:"6981.JP",n:"Murata Manufacturing",x:"TSE",l:"passive_components",tr:4,r:"JP",mc:35,pc:"G",pa:"A",pp:"A",th:"Global MLCC leader (~35% share). Every AI server PCB contains thousands. Underappreciated by US AI investors despite being foundational. Triple-thematic (servers + auto + robotics).",p:2600,cur:"JPY",rt:[2,5,10,30,55],pe:18,pet:22,evs:2,evb:12},
  {t:"2327.TW",n:"Yageo",x:"TWSE",l:"passive_components",tr:4,r:"TW",mc:8,pc:"A",pa:"A",pp:"A",th:"#2 passive components globally. KEMET acquisition broadened. Cheaper than Murata, less coverage.",p:680,cur:"TWD",rt:[3,8,30,70,150],pe:14,pet:18,evs:2.5,evb:10},
  {t:"VSH",n:"Vishay Intertechnology",x:"NYSE",l:"passive_components",tr:4,r:"US",mc:2.5,pc:"S",pa:"A",pp:"A",th:"US passive components. Beaten down on auto cycle; recovery + AI server tailwind. Small cap.",p:18,cur:"USD",rt:[3,8,-25,-30,-15],pe:18,pet:25,evs:1,evb:9},
  {t:"2308.TW",n:"Delta Electronics",x:"TWSE",l:"passive_components",tr:4,r:"TW",mc:30,pc:"R",pa:"A",pp:"A",th:"Taiwanese power/thermal/EV multi-thematic giant. AI server PSU dominant + cooling + EV. Rerated significantly. Quality compounder.",p:380,cur:"TWD",rt:[3,8,50,180,300],pe:30,pet:34,evs:3,evb:20},
  // Server Specialty Silicon
  {t:"5274.TW",n:"Aspeed Technology",x:"TWSE",l:"server_silicon_t4",tr:4,r:"TW",mc:5,pc:"R",pa:"A",pp:"S",th:"BMC chip quasi-monopoly — every AI server has one. Multi-bagged on AI capex but monopoly durability still underappreciated.",p:4500,cur:"TWD",rt:[4,10,55,380,1100],pe:35,pet:42,evs:18,evb:30},
  {t:"3533.TW",n:"Lotes",x:"TWSE",l:"server_silicon_t4",tr:4,r:"TW",mc:5,pc:"R",pa:"A",pp:"S",th:"High-speed connectors for AI servers. NVDA partner. Multi-bagged on AI capex.",p:1900,cur:"TWD",rt:[4,10,60,540,1300],pe:30,pet:36,evs:9,evb:22},
  // Photonics Components
  {t:"6965.JP",n:"Hamamatsu Photonics",x:"TSE",l:"photonics_t4",tr:4,r:"JP",mc:6,pc:"G",pa:"A",pp:"A",th:"Photonics detectors used across every semicap inspection tool (ASML, Lasertec, KLA, Applied). Quiet Tier 4 quasi-monopoly. Japanese mid-cap with broad bottleneck adjacency.",p:1700,cur:"JPY",rt:[2,5,5,-25,30],pe:22,pet:28,evs:3,evb:11},
  {t:"IPGP",n:"IPG Photonics",x:"NASDAQ",l:"photonics_t4",tr:4,r:"US",mc:3,pc:"S",pa:"A",pp:"A",th:"Fiber laser leader. Crushed on auto/industrial cycle. Recovery + semicap exposure gives optionality. High-quality balance sheet.",p:75,cur:"USD",rt:[3,8,-25,-55,-50],pe:22,pet:35,evs:2.5,evb:11},
  {t:"MKSI",n:"MKS Instruments",x:"NASDAQ",l:"photonics_t4",tr:4,r:"US",mc:8,pc:"A",pa:"A",pp:"S",th:"Vacuum components + lasers + Atotech specialty chemistry. Multi-vector semicap supplier. Atotech merger digestion overhang.",p:120,cur:"USD",rt:[3,7,30,-15,40],pe:20,pet:32,evs:2,evb:13},
  {t:"MYCR.ST",n:"Mycronic",x:"STO",l:"photonics_t4",tr:4,r:"SE",mc:2,pc:"A",pa:"A",pp:"S",th:"Swedish pattern generators for masks + assembly equipment. Smaller cap photonics. Less covered.",p:280,cur:"SEK",rt:[3,8,20,80,180],pe:22,pet:26,evs:3,evb:14},
  // Specialty Electronic Chemistry
  {t:"4901.JP",n:"Fujifilm Holdings",x:"TSE",l:"electronic_chem_t4",tr:4,r:"JP",mc:33,pc:"G",pa:"A",pp:"S",th:"Photolithography materials + life sciences + bio. Multi-leg conglomerate. Electronic materials (CMP slurries, photoresists) underappreciated within consolidated multiple. Conglomerate discount = alpha.",p:3500,cur:"JPY",rt:[2,5,30,55,75],pe:18,pet:22,evs:2,evb:13},
  {t:"4182.JP",n:"Mitsubishi Gas Chemical",x:"TSE",l:"electronic_chem_t4",tr:4,r:"JP",mc:3,pc:"G",pa:"A",pp:"S",th:"Ultra-high-purity hydrogen peroxide for semi wet cleaning — global leader. BT resin for ABF substrates. Two distinct semi bottlenecks in one Japanese mid-cap. Cheap.",p:2700,cur:"JPY",rt:[2,5,15,30,50],pe:11,pet:13,evs:0.8,evb:7},
  {t:"4188.JP",n:"Mitsubishi Chemical Group",x:"TSE",l:"electronic_chem_t4",tr:4,r:"JP",mc:8,pc:"S",pa:"S",pp:"S",th:"Diversified chemicals giant. Semi exposure exists but heavily diluted.",p:900,cur:"JPY",rt:[1,3,-10,-30,-15],pe:11,pet:14,evs:0.4,evb:7},
  {t:"3407.JP",n:"Asahi Kasei",x:"TSE",l:"electronic_chem_t4",tr:4,r:"JP",mc:11,pc:"S",pa:"A",pp:"S",th:"Diversified Japanese chemicals. Semi materials one leg. Cheap diversified play.",p:1100,cur:"JPY",rt:[2,5,15,30,55],pe:13,pet:15,evs:0.6,evb:8},
  {t:"OLN",n:"Olin Corporation",x:"NYSE",l:"electronic_chem_t4",tr:4,r:"US",mc:5,pc:"S",pa:"A",pp:"S",th:"Epoxy resins (for EMC) + chlorine/caustic. Beaten down on chemicals cycle. Indirect AI capex exposure via EMC value chain feeding Sumitomo Bakelite.",p:38,cur:"USD",rt:[3,7,-15,-30,30],pe:14,pet:null,evs:1,evb:7},
  {t:"4980.JP",n:"Dexerials",x:"TSE",l:"electronic_chem_t4",tr:4,r:"JP",mc:2,pc:"G",pa:"A",pp:"A",th:"Anisotropic conductive films + bonding materials + optical films. Specialty Japanese small-cap with display + semi packaging exposure. Off-radar.",p:4200,cur:"JPY",rt:[3,8,15,90,180],pe:14,pet:18,evs:2,evb:9},
  // Specialty Mining
  {t:"KGH.WA",n:"KGHM",x:"WSE",l:"specialty_mining_t4",tr:4,r:"PL",mc:6,pc:"A",pa:"A",pp:"A",th:"Polish copper + silver + RHENIUM. Rhenium is the unloved single-crystal turbine alloy input. Diversified mining with hidden specialty metals exposure.",p:150,cur:"PLN",rt:[3,7,15,40,60],pe:11,pet:14,evs:1,evb:6},
  {t:"ERA.PA",n:"Eramet",x:"EPA",l:"specialty_mining_t4",tr:4,r:"FR",mc:1.5,pc:"G",pa:"A",pp:"A",th:"French specialty alloys — manganese, nickel, rare earths processing. Strategic European metals. Beaten down, multi-bottleneck.",p:55,cur:"EUR",rt:[3,8,-15,-50,-25],pe:8,pet:14,evs:0.6,evb:5},
  {t:"GSM",n:"Ferroglobe",x:"NASDAQ",l:"specialty_mining_t4",tr:4,r:"UK",mc:1,pc:"G",pa:"A",pp:"S",th:"Silicon metal + silicon-based alloys (US/EU). Critical for steel-grade silicon + chemicals. Cyclical post-bankruptcy reset. Asymmetric value name.",p:5,cur:"USD",rt:[4,10,-20,15,250],pe:12,pet:null,evs:0.8,evb:5},
  {t:"AFM.TO",n:"Alphamin Resources",x:"TSX",l:"specialty_mining_t4",tr:4,r:"CA",mc:1,pc:"G",pa:"A",pp:"A",th:"DRC tin producer — tin is solder, EUV plasma droplet source, robot electronics. Geopolitical risk (Congo) but unique exposure. Speculative small cap.",p:1.4,cur:"CAD",rt:[5,12,50,400,600],pe:14,pet:18,evs:5,evb:8},
  // Precision Steel & Heat Treatment (Physical AI)
  {t:"BOY.L",n:"Bodycote",x:"LSE",l:"precision_steel_t4",tr:4,r:"UK",mc:1.5,pc:"S",pa:"S",pp:"G",th:"UK heat treatment specialist for aerospace, turbines, precision mechanical. Every harmonic drive, every turbine blade needs heat treatment. Beaten down with broad bottleneck adjacency.",p:600,cur:"GBp",rt:[2,5,-15,-30,-10],pe:14,pet:18,evs:2,evb:9},
  {t:"VOE.VI",n:"Voestalpine",x:"VIE",l:"precision_steel_t4",tr:4,r:"AT",mc:5,pc:"S",pa:"S",pp:"G",th:"Austrian specialty steels — tool steel, bearing steel, aerospace steel. Beaten down on auto cycle. Physical AI demand for high-precision mechanical inputs underappreciated.",p:25,cur:"EUR",rt:[2,5,-15,-30,5],pe:8,pet:12,evs:0.4,evb:5},
  {t:"5471.JP",n:"Daido Steel",x:"TSE",l:"precision_steel_t4",tr:4,r:"JP",mc:1.5,pc:"S",pa:"S",pp:"A",th:"Japanese bearing/specialty steel. Cheap Japanese small-cap. Auto cycle drag; precision mechanical pull underappreciated.",p:7000,cur:"JPY",rt:[2,5,5,20,55],pe:10,pet:13,evs:0.4,evb:5},
  {t:"5481.JP",n:"Sanyo Special Steel",x:"TSE",l:"precision_steel_t4",tr:4,r:"JP",mc:1,pc:"S",pa:"S",pp:"A",th:"Japanese bearing steel specialist. Smaller, cheaper than Daido. Auto cycle weighed.",p:2300,cur:"JPY",rt:[2,5,-5,5,30],pe:8,pet:11,evs:0.3,evb:4},
  {t:"SAND.ST",n:"Sandvik",x:"STO",l:"precision_steel_t4",tr:4,r:"SE",mc:24,pc:"A",pa:"A",pp:"A",th:"Swedish cutting tools + specialty steel + mining tech. Diversified industrial. Multi-vector physical AI exposure.",p:230,cur:"SEK",rt:[2,5,10,40,75],pe:18,pet:22,evs:2,evb:11},
];

// ============ SUPPLY CHAIN RELATIONSHIPS ============
// Each entry: ticker -> { s: [supplier_tickers] }. Customers are derived.
const RELATIONSHIPS = {
  // Hyperscalers
  MSFT:{s:["NVDA","AMD","AVGO","MRVL","INTC","ARM"]},
  GOOGL:{s:["NVDA","AVGO","MRVL","TSM","ARM"]},
  AMZN:{s:["NVDA","AVGO","MRVL","ARM","TSM"]},
  META:{s:["NVDA","AVGO","TSM","ARM"]},
  ORCL:{s:["NVDA","TSM"]},
  // AI Silicon
  NVDA:{s:["TSM","MU","000660.KS","005930.KS","4062.JP","COHR","LITE","ALAB","ARM","SNPS","CDNS"]},
  AMD:{s:["TSM","MU","000660.KS","4062.JP","ARM","SNPS","CDNS"]},
  AVGO:{s:["TSM","4062.JP","SNPS","CDNS"]},
  MRVL:{s:["TSM","SNPS","CDNS","ARM"]},
  INTC:{s:["ASML","AMAT","LRCX","KLAC","TOELY","ASMI","6488.TW","WAF.DE","3436.JP","4063.JP","7741.JP","4186.JP","ENTG","SNPS"]},
  // CPU / IP
  ARM:{s:["SNPS","CDNS"]},
  // Networking
  ANET:{s:["AVGO","TSM"]}, COHR:{s:["TSM"]}, LITE:{s:["TSM"]}, CIEN:{s:["AVGO","TSM"]}, CRDO:{s:["TSM"]}, ALAB:{s:["TSM"]},
  // Memory
  MU:{s:["ASML","AMAT","LRCX","KLAC","TOELY","042700.KS","BESI","4186.JP","4063.JP","3436.JP","ENTG","6383.JP","4203.JP","4004.JP","LIN"]},
  "000660.KS":{s:["ASML","AMAT","LRCX","KLAC","TOELY","042700.KS","BESI","4186.JP","4063.JP","3436.JP","6383.JP","4203.JP","4004.JP","6488.TW"]},
  "005930.KS":{s:["ASML","AMAT","LRCX","KLAC","TOELY","042700.KS","4186.JP","4063.JP","3436.JP","6383.JP","4203.JP","4004.JP"]},
  // Storage
  SNDK:{s:["AMAT","LRCX","KLAC","4063.JP","4186.JP"]},
  WDC:{s:["6594.JP"]}, STX:{s:["6594.JP"]}, PSTG:{s:["SNDK","MU"]}, NTAP:{s:["SNDK","MU"]},
  // Foundry
  TSM:{s:["ASML","AMAT","LRCX","KLAC","TOELY","ASMI","ONTO","CAMT","BESI","6146.JP","6315.JP","522.HK","042700.KS","KLIC","SMHN.DE","4062.JP","6967.JP","ATS.VI","4063.JP","3436.JP","WAF.DE","6488.TW","6920.JP","7741.JP","PLAB","7911.JP","4183.JP","4186.JP","DD","ENTG","MRK.DE","AI.PA","LIN","APD","4091.JP","4203.JP","4004.JP","5384.JP","4061.JP","MTRN","6383.JP","6323.JP","SNPS","CDNS","GLW"]},
  GFS:{s:["AMAT","LRCX","KLAC","TOELY","3436.JP","4063.JP","4186.JP","LIN"]},
  UMC:{s:["AMAT","LRCX","KLAC","TOELY","3436.JP","4063.JP","4186.JP"]},
  SMIC:{s:["AMAT","LRCX","KLAC","TOELY","3436.JP","6488.TW","4186.JP"]},
  // OSAT
  ASX:{s:["BESI","6315.JP","6146.JP","KLIC","522.HK","4203.JP","4004.JP","4062.JP"]},
  AMKR:{s:["BESI","6315.JP","6146.JP","522.HK","4203.JP","4062.JP"]},
  // Packaging T2
  "6146.JP":{s:["5711.JP"]},
  "6315.JP":{s:["4203.JP","4061.JP"]},
  // Substrates
  "4062.JP":{s:["4063.JP","4061.JP","FCX"]},
  "6967.JP":{s:["4063.JP","4061.JP","FCX"]},
  "ATS.VI":{s:["4063.JP","FCX"]},
  // Semicap
  AMAT:{s:["MTRN"]},
  // EUV consumables
  "6920.JP":{s:["COHR"]},
  "7741.JP":{s:["GLW"]},
  // Photoresist / chem
  "4063.JP":{s:["WCH.DE","010060.KS"]},
  // Wafers
  "3436.JP":{s:["WCH.DE","010060.KS","4063.JP","LIN"]},
  "WAF.DE":{s:["WCH.DE","010060.KS"]},
  "6488.TW":{s:["WCH.DE","010060.KS"]},
  // Packaging T3
  "4203.JP":{s:["4061.JP"]},
  // Specialty metals
  MTRN:{s:["FCX","SCCO"]},
  CRS:{s:["GLEN.L","ATI"]},
  HAYN:{s:["GLEN.L"]},
  // Power semis
  VICR:{s:["TSM"]}, MPWR:{s:["TSM"]}, POWI:{s:["TSM"]},
  // DPU & interface
  MCHP:{s:["TSM"]}, SMTC:{s:["TSM"]},
  // Server ODMs
  SMCI:{s:["NVDA","AMD","AVGO","MU","MRVL","ALAB","VRT","MOD","APH","TEL"]},
  "2317.TW":{s:["NVDA","AMD","AVGO","MU"]},
  "2382.TW":{s:["NVDA","AMD","AVGO","MU"]},
  "6669.TW":{s:["NVDA","AMD","AVGO","MU","ALAB"]},
  DELL:{s:["NVDA","AMD","INTC","MU","AVGO"]},
  // Edge AI
  QCOM:{s:["TSM","005930.KS","ARM","SNPS","CDNS"]},
  AAPL:{s:["TSM","005930.KS","000660.KS","6758.JP","ARM","GLW"]},
  "2454.TW":{s:["TSM","ARM","SNPS","CDNS"]},
  // DC Physical: operators
  DLR:{s:["VRT","ETN","SU.PA","CMI","CAT"]},
  EQIX:{s:["VRT","ETN","CMI","CAT"]},
  // Power gen
  CEG:{s:["GEV","ENR.DE","CCJ","LEU","BWXT"]},
  VST:{s:["GEV","ENR.DE","CMI","CCJ"]},
  TLN:{s:["CCJ","LEU"]},
  NEE:{s:["GEV","ENR.DE"]},
  D:{s:["GEV","CMI"]},
  // SMR
  BWXT:{s:["LEU","CCJ","5631.JP","034020.KS"]},
  SMR:{s:["BWXT","CCJ"]}, OKLO:{s:["LEU"]},
  // Nuclear fuel
  LEU:{s:["CCJ","KAP.L","3402.JP","3401.JP"]},
  // Turbines
  GEV:{s:["HWM","CRS","ATI","HAYN","GLEN.L","5631.JP"]},
  "ENR.DE":{s:["HWM","CRS","ATI"]},
  "7011.JP":{s:["HWM","5631.JP","CRS"]},
  GNRC:{s:["CMI"]},
  // Superalloys & forgings
  HWM:{s:["CRS","ATI","HAYN","GLEN.L"]},
  "5631.JP":{s:["5401.JP","5411.JP"]},
  "034020.KS":{s:["005490.KS","5401.JP"]},
  // Transformers
  ETN:{s:["CLF","5401.JP","5411.JP","005490.KS","FCX","SCCO"]},
  "SU.PA":{s:["CLF","5401.JP","005490.KS","FCX"]},
  "ABBN.SW":{s:["CLF","5401.JP","005490.KS","FCX"]},
  "267260.KS":{s:["005490.KS","5401.JP","FCX"]},
  "HPS-A.TO":{s:["CLF","5401.JP","FCX"]},
  NVT:{s:["FCX","SCCO"]},
  HUBB:{s:["CLF","FCX"]},
  // Grid EPC
  PWR:{s:["ETN","SU.PA","CLF","PRY.MI","NEX.PA","ATKR"]},
  MYRG:{s:["ETN","CLF"]}, MTZ:{s:["ETN","PRY.MI"]},
  EME:{s:["VRT","TT","CARR","ETN"]},
  FIX:{s:["TT","CARR","JCI","VRT"]},
  // Cooling
  VRT:{s:["MLI","CC","6367.JP","FCX","SCCO","APH","TEL"]},
  MOD:{s:["MLI","FCX","CC"]},
  "MTRS.ST":{s:["MLI","CC"]},
  TT:{s:["MLI","CC","FCX"]}, CARR:{s:["MLI","CC"]}, JCI:{s:["MLI","CC"]},
  MLI:{s:["FCX","SCCO"]}, "6367.JP":{s:["CC"]},
  // Cables
  GLW:{s:["4063.JP"]},
  "PRY.MI":{s:["FCX","SCCO"]},
  "NEX.PA":{s:["FCX","SCCO"]},
  ATKR:{s:["CLF","FCX"]},
  "5802.JP":{s:["FCX","GLW"]},
  "5803.JP":{s:["GLW","FCX"]},
  // Physical AI - reducers
  "6324.JP":{s:["RSW.L","NEO.TO","MP","LYC.AX"]},
  "6268.JP":{s:["RSW.L","NEO.TO"]},
  "6302.JP":{s:["NEO.TO","FCX"]},
  // Motors & servos
  "6594.JP":{s:["MP","LYC.AX","NEO.TO","FCX","SCCO"]},
  "6506.JP":{s:["MP","NEO.TO","STM"]},
  "6954.JP":{s:["MP","6324.JP","6481.JP","STM"]},
  "6503.JP":{s:["MP","NEO.TO","STM","IFX.DE"]},
  ROK:{s:["STM","ADI","TXN"]},
  // Linear motion
  "6481.JP":{s:["MP","FCX"]},
  "2049.TW":{s:["MP","FCX"]},
  "6471.JP":{s:["MP","FCX"]},
  // Sensors
  "6758.JP":{s:["TSM","4063.JP","005930.KS"]},
  "2382.HK":{s:["6758.JP","TSM"]},
  "6762.JP":{s:["MP","NEO.TO"]},
  // LiDAR & edge AI
  HSAI:{s:["TSM"]}, LAZR:{s:["TSM"]}, OUST:{s:["TSM"]},
  AMBA:{s:["TSM","ARM","SNPS"]},
  MBLY:{s:["TSM","ARM"]},
  "9660.HK":{s:["TSM","ARM"]},
  // Connectors
  APH:{s:["FCX","SCCO"]}, TEL:{s:["FCX","SCCO"]}, BDC:{s:["FCX","SCCO"]},
  // Robot OEMs
  TSLA:{s:["6324.JP","6594.JP","6758.JP","STM","AMBA","NVDA","TSM","6481.JP","MP"]},
  ISRG:{s:["6324.JP","6594.JP","NVDA","STM","RSW.L"]},
  SYM:{s:["6594.JP","6324.JP","STM","NVDA"]},
  "9880.HK":{s:["6594.JP","6324.JP","6758.JP"]},

  // === TIER 4 RELATIONSHIPS ===
  // New T4 entries (their own suppliers)
  "3037.TW":{s:["FCX","SCCO","4063.JP"]},
  "8046.TW":{s:["FCX","4063.JP"]},
  TTMI:{s:["FCX","SCCO"]},
  "4958.TW":{s:["FCX","SCCO"]},
  "6981.JP":{s:["FCX","NEO.TO"]},
  "2327.TW":{s:["FCX","NEO.TO"]},
  VSH:{s:["FCX"]},
  "2308.TW":{s:["6981.JP","FCX","SCCO"]},
  "5274.TW":{s:["TSM","SNPS"]},
  "3533.TW":{s:["FCX","SCCO"]},
  IPGP:{s:["FCX"]},
  "VOE.VI":{s:["5401.JP"]},
  "5471.JP":{s:["5401.JP"]},
  "5481.JP":{s:["5401.JP"]},
  // Overrides — extending existing T2/T3 names with their newly visible T4 suppliers
  TSM:{s:["ASML","AMAT","LRCX","KLAC","TOELY","ASMI","ONTO","CAMT","BESI","6146.JP","6315.JP","522.HK","042700.KS","KLIC","SMHN.DE","4062.JP","6967.JP","ATS.VI","4063.JP","3436.JP","WAF.DE","6488.TW","6920.JP","7741.JP","PLAB","7911.JP","4183.JP","4186.JP","DD","ENTG","MRK.DE","AI.PA","LIN","APD","4091.JP","4203.JP","4004.JP","5384.JP","4061.JP","MTRN","6383.JP","6323.JP","SNPS","CDNS","GLW","6965.JP","4182.JP","4901.JP","MKSI","4980.JP","3037.TW","8046.TW"]},
  ASML:{s:["6965.JP","COHR","IPGP","MKSI"]},
  "6920.JP":{s:["COHR","6965.JP","IPGP","MKSI"]},
  CAMT:{s:["6965.JP"]},
  ONTO:{s:["6965.JP"]},
  KLAC:{s:["6965.JP","MKSI"]},
  AMAT:{s:["MTRN","MKSI"]},
  SMCI:{s:["NVDA","AMD","AVGO","MU","MRVL","ALAB","VRT","MOD","APH","TEL","6981.JP","2308.TW","5274.TW","3533.TW","3037.TW","8046.TW","TTMI"]},
  "2317.TW":{s:["NVDA","AMD","AVGO","MU","6981.JP","2308.TW","5274.TW","3533.TW","3037.TW","4958.TW"]},
  "2382.TW":{s:["NVDA","AMD","AVGO","MU","6981.JP","2308.TW","5274.TW","3533.TW","3037.TW","8046.TW"]},
  "6669.TW":{s:["NVDA","AMD","AVGO","MU","ALAB","6981.JP","2308.TW","5274.TW","3533.TW","3037.TW","8046.TW"]},
  DELL:{s:["NVDA","AMD","INTC","MU","AVGO","6981.JP","TTMI","2308.TW"]},
  "4203.JP":{s:["4061.JP","OLN"]},
  "6324.JP":{s:["RSW.L","NEO.TO","MP","LYC.AX","VOE.VI","BOY.L","5471.JP","5481.JP","SAND.ST"]},
  "6268.JP":{s:["RSW.L","NEO.TO","VOE.VI","BOY.L","5471.JP","5481.JP"]},
  "6481.JP":{s:["MP","FCX","5471.JP","BOY.L"]},
  "2049.TW":{s:["MP","FCX","5471.JP","BOY.L"]},
  "6471.JP":{s:["MP","FCX","5471.JP"]},
  HWM:{s:["CRS","ATI","HAYN","GLEN.L","KGH.WA"]},
  GEV:{s:["HWM","CRS","ATI","HAYN","GLEN.L","5631.JP","KGH.WA"]},
  CLF:{s:["GSM","ERA.PA"]},
  "5401.JP":{s:["GSM","ERA.PA"]},
  "5411.JP":{s:["GSM","ERA.PA"]},
  "005490.KS":{s:["GSM","ERA.PA"]},
};

function getRelations(ticker) {
  const supTickers = RELATIONSHIPS[ticker]?.s || [];
  const cusTickers = [];
  Object.entries(RELATIONSHIPS).forEach(([k, v]) => {
    if (v.s?.includes(ticker)) cusTickers.push(k);
  });
  const lookup = {};
  COMPANIES.forEach(c => { lookup[c.t] = c; });
  return {
    suppliers: supTickers.map(t => lookup[t]).filter(Boolean),
    customers: cusTickers.map(t => lookup[t]).filter(Boolean),
  };
}

function RelationCard({co, filterDim, onNavigate}) {
  const rating = co[filterDim];
  const meta = RATING_META[rating] || RATING_META.S;
  const layerName = LAYERS[co.l]?.n || "";
  return (
    <button onClick={() => onNavigate(co)}
      className="text-left bg-slate-800/40 hover:bg-slate-700/60 border border-slate-700/40 hover:border-slate-600 rounded p-1.5 transition min-w-0">
      <div className="flex items-center gap-1.5">
        <div className={`w-1.5 h-1.5 rounded-full shrink-0 ${meta.dot}`}></div>
        <div className="font-mono text-[10px] font-semibold shrink-0 text-slate-100">{co.t}</div>
        <div className="text-[10px] shrink-0">{REGION_FLAG[co.r] || ""}</div>
        <div className="text-[10px] text-slate-300 truncate flex-1">{co.n}</div>
      </div>
      <div className="text-[9px] text-slate-500 mt-0.5 truncate pl-3">{layerName} · T{co.tr}</div>
    </button>
  );
}

function SupplyChainSection({co, filterDim, onNavigate}) {
  const rel = getRelations(co.t);
  if (rel.suppliers.length === 0 && rel.customers.length === 0) {
    return (
      <div>
        <div className="text-[10px] uppercase tracking-wide text-slate-500 mb-1.5">Supply Chain Network</div>
        <div className="text-[11px] text-slate-500 italic bg-slate-800/30 border border-slate-700/40 rounded p-2.5">
          No upstream/downstream relationships mapped for this name yet.
        </div>
      </div>
    );
  }
  return (
    <div>
      <div className="flex items-center justify-between mb-1.5">
        <div className="text-[10px] uppercase tracking-wide text-slate-500">Supply Chain Network</div>
        <div className="text-[9px] text-slate-600">Click any related name to navigate</div>
      </div>
      {rel.suppliers.length > 0 && (
        <div className="mb-2">
          <div className="flex items-center gap-1.5 text-[10px] text-slate-400 mb-1.5 font-medium">
            <span className="text-sm leading-none text-slate-500">▲</span>
            <span>Upstream — {rel.suppliers.length} supplier{rel.suppliers.length===1?"":"s"}</span>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-1">
            {rel.suppliers.map(s => <RelationCard key={s.t} co={s} filterDim={filterDim} onNavigate={onNavigate} />)}
          </div>
        </div>
      )}
      <div className="flex items-center gap-2 my-2.5">
        <div className="border-t border-slate-700 flex-1"></div>
        <div className="px-2 py-0.5 bg-slate-700/60 border border-slate-600 rounded text-[10px] font-mono text-slate-200">{co.t}</div>
        <div className="border-t border-slate-700 flex-1"></div>
      </div>
      {rel.customers.length > 0 && (
        <div>
          <div className="flex items-center gap-1.5 text-[10px] text-slate-400 mb-1.5 font-medium">
            <span className="text-sm leading-none text-slate-500">▼</span>
            <span>Downstream — {rel.customers.length} customer{rel.customers.length===1?"":"s"}</span>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-1">
            {rel.customers.map(c => <RelationCard key={c.t} co={c} filterDim={filterDim} onNavigate={onNavigate} />)}
          </div>
        </div>
      )}
    </div>
  );
}

// ============ HELPERS ============
const RATING_META = {
  G: {label:"Alpha — Bottleneck not priced in", color:"#10b981", bg:"bg-emerald-500/15", text:"text-emerald-400", border:"border-emerald-500/40", dot:"bg-emerald-500"},
  A: {label:"Partly priced in",                color:"#f59e0b", bg:"bg-amber-500/15",   text:"text-amber-400",   border:"border-amber-500/40",   dot:"bg-amber-500"},
  R: {label:"Priced in",                       color:"#f43f5e", bg:"bg-rose-500/15",    text:"text-rose-400",    border:"border-rose-500/40",    dot:"bg-rose-500"},
  S: {label:"Not a current bottleneck",        color:"#64748b", bg:"bg-slate-500/15",   text:"text-slate-400",   border:"border-slate-600/40",   dot:"bg-slate-500"},
  P: {label:"Private / inaccessible",          color:"#3f3f46", bg:"bg-zinc-700/40",    text:"text-zinc-400",    border:"border-zinc-600/40",    dot:"bg-zinc-600"},
  "-":{label:"Cross-listed",                   color:"#475569", bg:"bg-slate-700/30",   text:"text-slate-500",   border:"border-slate-700",       dot:"bg-slate-600"},
};

const STACK_META = {
  cs: {name:"Compute Stack",         icon:Cpu,    color:"text-blue-400"},
  dc: {name:"Datacenter Physical",   icon:Server, color:"text-amber-400"},
  pa: {name:"Physical AI / Robotics",icon:Bot,    color:"text-emerald-400"},
};

const REGION_FLAG = {US:"🇺🇸",JP:"🇯🇵",KR:"🇰🇷",TW:"🇹🇼",DE:"🇩🇪",NL:"🇳🇱",FR:"🇫🇷",UK:"🇬🇧",IT:"🇮🇹",CH:"🇨🇭",SE:"🇸🇪",AT:"🇦🇹",CA:"🇨🇦",AU:"🇦🇺",CN:"🇨🇳",HK:"🇭🇰",BE:"🇧🇪",IE:"🇮🇪",NO:"🇳🇴",IL:"🇮🇱",KZ:"🇰🇿"};

function fmtMcap(m) {
  if (!m && m !== 0) return "—";
  if (m === 0) return "Private";
  if (m >= 1000) return `$${(m/1000).toFixed(1)}T`;
  if (m >= 1) return `$${m.toFixed(0)}B`;
  return `$${(m*1000).toFixed(0)}M`;
}

function fmtPrice(p, cur) {
  if (p === null || p === undefined) return "—";
  const s = {USD:"$", EUR:"€", JPY:"¥", KRW:"₩", GBp:"p", CHF:"CHF ", CAD:"C$", AUD:"A$", HKD:"HK$", SEK:"SEK ", TWD:"NT$"};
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

// ============ REFRESH VIA ANTHROPIC API ============
async function refreshTicker(ticker, name) {
  const prompt = `Search the web for current real-time market data on ${name} (${ticker}). Return ONLY a valid JSON object, no markdown formatting, no explanation:
{
  "price": <current price as number, in local currency>,
  "currency": "<3-letter currency code or 'GBp' for UK pence>",
  "marketCap": <market cap in USD billions>,
  "returns": {"m1": <1-month % return>, "m3": <3-month %>, "y1": <1-year %>, "y3": <3-year %>, "y5": <5-year %>},
  "peFwd": <forward PE or null>,
  "peTtm": <trailing PE or null>,
  "evSales": <EV/Revenue or null>,
  "evEbitda": <EV/EBITDA or null>
}
If data is unavailable, use null. Do not invent numbers.`;
  
  const res = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      model: "claude-sonnet-4-20250514",
      max_tokens: 1000,
      messages: [{role: "user", content: prompt}],
      tools: [{type: "web_search_20250305", name: "web_search"}]
    })
  });
  
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  const data = await res.json();
  const text = data.content.filter(b => b.type === "text").map(b => b.text).join("");
  const m = text.match(/\{[\s\S]*\}/);
  if (!m) throw new Error("No JSON found in response");
  return JSON.parse(m[0]);
}

// ============ MAIN COMPONENT ============
export default function App() {
  const [view, setView] = useState("map"); // map | board | thesis
  const [selectedCo, setSelectedCo] = useState(null);
  const [expandedLayer, setExpandedLayer] = useState(null);
  const [search, setSearch] = useState("");
  const [filterRating, setFilterRating] = useState("all"); // all | G | A | R | S | P
  const [filterDim, setFilterDim] = useState("pc"); // pc | pa | pp (which rating to use for filter)
  const [filterTier, setFilterTier] = useState("all");
  const [filterStack, setFilterStack] = useState("all");
  const [liveData, setLiveData] = useState({});
  const [loadingTickers, setLoadingTickers] = useState({});
  const [errors, setErrors] = useState({});
  const [sortBy, setSortBy] = useState("mcap");
  const [sortDir, setSortDir] = useState("desc");
  const [batchProgress, setBatchProgress] = useState(null);
  const [bloombergEndpoint, setBloombergEndpoint] = useState("");
  const [showEndpointInput, setShowEndpointInput] = useState(false);
  const [endpointDraft, setEndpointDraft] = useState("");

  const refreshOne = async (co) => {
    const url = bloombergEndpoint.trim().replace(/\/$/, "");
    if (url) {
      try {
        const ctrl = new AbortController();
        const timeoutId = setTimeout(() => ctrl.abort(), 6000);
        const res = await fetch(`${url}/quote/${encodeURIComponent(co.t)}`, {signal: ctrl.signal});
        clearTimeout(timeoutId);
        if (res.ok) {
          const data = await res.json();
          if (!data.error && data.price != null) return {...data, source: "bridge"};
        }
      } catch (e) { /* fall through to web search */ }
    }
    const data = await refreshTicker(co.t, co.n);
    return {...data, source: "web"};
  };

  const handleRefresh = async (co) => {
    setLoadingTickers(p => ({...p, [co.t]: true}));
    setErrors(p => ({...p, [co.t]: null}));
    try {
      const result = await refreshOne(co);
      setLiveData(p => ({...p, [co.t]: {...result, refreshedAt: new Date().toISOString()}}));
    } catch (e) {
      setErrors(p => ({...p, [co.t]: e.message}));
    } finally {
      setLoadingTickers(p => ({...p, [co.t]: false}));
    }
  };

  const handleRefreshBatch = async (cos) => {
    if (batchProgress) return;
    const targets = cos.filter(c => c.mc !== 0);
    if (targets.length === 0) return;
    setBatchProgress({done: 0, total: targets.length, errors: 0});
    let done = 0, errors = 0;
    const CONCURRENT = bloombergEndpoint ? 8 : 3;
    for (let i = 0; i < targets.length; i += CONCURRENT) {
      const chunk = targets.slice(i, i + CONCURRENT);
      await Promise.all(chunk.map(async co => {
        try {
          const result = await refreshOne(co);
          setLiveData(p => ({...p, [co.t]: {...result, refreshedAt: new Date().toISOString()}}));
        } catch (e) {
          errors++;
          setErrors(p => ({...p, [co.t]: e.message || "fetch failed"}));
        }
        done++;
        setBatchProgress({done, total: targets.length, errors});
      }));
    }
    setTimeout(() => setBatchProgress(null), 5000);
  };

  // Filtered companies for board view
  const filtered = useMemo(() => {
    let out = COMPANIES.filter(c => {
      if (filterRating !== "all" && c[filterDim] !== filterRating) return false;
      if (filterTier !== "all" && c.tr !== Number(filterTier)) return false;
      if (filterStack !== "all" && LAYERS[c.l]?.s !== filterStack) return false;
      if (search) {
        const s = search.toLowerCase();
        if (!c.t.toLowerCase().includes(s) && !c.n.toLowerCase().includes(s) && !LAYERS[c.l]?.n.toLowerCase().includes(s)) return false;
      }
      return true;
    });
    out.sort((a, b) => {
      const dir = sortDir === "asc" ? 1 : -1;
      if (sortBy === "ticker") return a.t.localeCompare(b.t) * dir;
      if (sortBy === "mcap") return ((a.mc || 0) - (b.mc || 0)) * dir;
      if (sortBy === "y1") return ((a.rt[2] ?? -999) - (b.rt[2] ?? -999)) * dir;
      if (sortBy === "y3") return ((a.rt[3] ?? -999) - (b.rt[3] ?? -999)) * dir;
      if (sortBy === "pe") return ((a.pe ?? 999) - (b.pe ?? 999)) * dir;
      if (sortBy === "rating") {
        const order = {G:0, A:1, R:2, S:3, P:4, "-":5};
        return (order[a[filterDim]] - order[b[filterDim]]) * dir;
      }
      return 0;
    });
    return out;
  }, [filterRating, filterDim, filterTier, filterStack, search, sortBy, sortDir]);

  // Stats
  const stats = useMemo(() => {
    const dim = filterDim;
    return {
      green: COMPANIES.filter(c => c[dim] === "G").length,
      amber: COMPANIES.filter(c => c[dim] === "A").length,
      red: COMPANIES.filter(c => c[dim] === "R").length,
      total: COMPANIES.length,
    };
  }, [filterDim]);

  // Group by layer for map
  const byLayer = useMemo(() => {
    const g = {};
    COMPANIES.forEach(c => {
      if (!g[c.l]) g[c.l] = [];
      g[c.l].push(c);
    });
    return g;
  }, []);

  const dimLabel = {pc: "Current bottleneck (today)", pa: "Agentic future (2026-28)", pp: "Physical AI (2027-32)"};

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100" style={{fontFamily: "system-ui, -apple-system, sans-serif"}}>
      {/* HEADER */}
      <div className="border-b border-slate-800 bg-slate-900/50 backdrop-blur sticky top-0 z-10">
        <div className="max-w-[1600px] mx-auto px-4 py-3">
          <div className="flex items-center justify-between flex-wrap gap-3">
            <div>
              <h1 className="text-lg font-bold tracking-tight">Semiconductor Supply Chain Bottleneck Hunter</h1>
              <div className="text-xs text-slate-400 mt-0.5 flex items-center gap-2">
                <AlertTriangle className="w-3 h-3 text-amber-500" />
                Snapshot: Jan 2026 approximate — hit refresh on any company for live data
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
              {[{k:"pc", l:"Current"}, {k:"pa", l:"Agentic"}, {k:"pp", l:"Physical AI"}].map(d => (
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
                {k:"P", l:"⚫", c:"bg-zinc-700"},
              ].map(r => (
                <button key={r.k} onClick={() => setFilterRating(r.k)}
                  className={`px-2 py-1 rounded text-xs ${filterRating===r.k ? r.c + " text-white" : "bg-slate-800/40 text-slate-400 hover:text-white"}`}>
                  {r.l}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-1 text-xs">
              <span className="text-slate-500 mr-1">Tier:</span>
              {["all", "1", "2", "3", "4"].map(t => (
                <button key={t} onClick={() => setFilterTier(t)}
                  className={`px-2 py-1 rounded text-xs ${filterTier===t ? "bg-slate-700 text-white" : "bg-slate-800/40 text-slate-400 hover:text-white"}`}>
                  {t === "all" ? "All" : `T${t}`}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-1 text-xs">
              <span className="text-slate-500 mr-1">Stack:</span>
              {[{k:"all", l:"All"}, {k:"cs", l:"Compute"}, {k:"dc", l:"DC Physical"}, {k:"pa", l:"Physical AI"}].map(s => (
                <button key={s.k} onClick={() => setFilterStack(s.k)}
                  className={`px-2 py-1 rounded text-xs ${filterStack===s.k ? "bg-slate-700 text-white" : "bg-slate-800/40 text-slate-400 hover:text-white"}`}>
                  {s.l}
                </button>
              ))}
            </div>
          </div>

          {/* Data source config */}
          <div className="text-[10px] text-slate-500 mt-2 flex items-center gap-2 flex-wrap">
            <span>Data source:</span>
            {bloombergEndpoint ? (
              <span className="text-emerald-400 font-mono">● Bridge ({bloombergEndpoint})</span>
            ) : (
              <span className="text-slate-400">Claude + web search (fallback)</span>
            )}
            {showEndpointInput ? (
              <span className="inline-flex items-center gap-1.5">
                <input
                  value={endpointDraft}
                  onChange={e => setEndpointDraft(e.target.value)}
                  placeholder="http://localhost:5000"
                  autoFocus
                  onKeyDown={e => {
                    if (e.key === "Enter") {
                      setBloombergEndpoint(endpointDraft.trim());
                      setShowEndpointInput(false);
                    } else if (e.key === "Escape") {
                      setShowEndpointInput(false);
                    }
                  }}
                  className="bg-slate-800 border border-slate-700 rounded px-2 py-0.5 text-xs text-slate-200 w-56 focus:outline-none focus:border-slate-500"
                />
                <button onClick={() => {
                  setBloombergEndpoint(endpointDraft.trim());
                  setShowEndpointInput(false);
                }} className="text-emerald-400 hover:text-emerald-300 underline underline-offset-2 cursor-pointer">save</button>
                <button onClick={() => setShowEndpointInput(false)} className="text-slate-500 hover:text-slate-300 underline underline-offset-2 cursor-pointer">cancel</button>
              </span>
            ) : (
              <>
                <button onClick={() => {
                  setEndpointDraft(bloombergEndpoint);
                  setShowEndpointInput(true);
                }} className="text-slate-300 hover:text-white underline underline-offset-2 cursor-pointer">
                  {bloombergEndpoint ? "change" : "configure data bridge endpoint"}
                </button>
                {bloombergEndpoint && (
                  <button onClick={() => setBloombergEndpoint("")} className="text-slate-500 hover:text-rose-400 underline underline-offset-2 cursor-pointer">
                    disable
                  </button>
                )}
              </>
            )}
          </div>
        </div>
      </div>

      {/* MAIN CONTENT */}
      <div className="max-w-[1600px] mx-auto px-4 py-4">
        {view === "map" && (
          <MapView layers={LAYERS} byLayer={byLayer} expandedLayer={expandedLayer} setExpandedLayer={setExpandedLayer}
                   setSelectedCo={setSelectedCo} filterDim={filterDim} filterStack={filterStack} filterRating={filterRating}
                   filterTier={filterTier} search={search} liveData={liveData} />
        )}
        {view === "board" && (
          <BoardView companies={filtered} setSelectedCo={setSelectedCo} liveData={liveData}
                     sortBy={sortBy} setSortBy={setSortBy} sortDir={sortDir} setSortDir={setSortDir}
                     filterDim={filterDim} dimLabel={dimLabel[filterDim]} />
        )}
        {view === "thesis" && <ThesisView />}
      </div>

      {/* COMPANY MODAL */}
      {selectedCo && (
        <CompanyModal co={selectedCo} onClose={() => setSelectedCo(null)} liveData={liveData[selectedCo.t]}
                      loading={loadingTickers[selectedCo.t]} error={errors[selectedCo.t]}
                      onRefresh={() => handleRefresh(selectedCo)} layers={LAYERS}
                      onNavigate={setSelectedCo} filterDim={filterDim} />
      )}
    </div>
  );
}

// ============ MAP VIEW ============
function MapView({layers, byLayer, expandedLayer, setExpandedLayer, setSelectedCo, filterDim, filterStack, filterRating, filterTier, search, liveData}) {
  const stacks = ["cs", "dc", "pa"];
  const visibleStacks = filterStack === "all" ? stacks : [filterStack];

  const matchesFilters = (c) => {
    if (filterRating !== "all" && c[filterDim] !== filterRating) return false;
    if (filterTier !== "all" && c.tr !== Number(filterTier)) return false;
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
              const counts = {G:0, A:0, R:0, S:0, P:0};
              companies.forEach(c => { if (counts[c[filterDim]] !== undefined) counts[c[filterDim]]++; });
              const isExpanded = expandedLayer === lk;
              const dominantRating = ["G", "A", "R", "S", "P"].reduce((best, k) => counts[k] > counts[best] ? k : best, "S");
              const dotColor = RATING_META[dominantRating].dot;
              return (
                <div key={lk} className="bg-slate-900/40 border border-slate-800 rounded-md overflow-hidden">
                  <button onClick={() => setExpandedLayer(isExpanded ? null : lk)}
                    className="w-full px-3 py-2 flex items-center justify-between hover:bg-slate-800/40 transition text-left">
                    <div className="flex items-center gap-2 min-w-0">
                      <div className={`w-1.5 h-8 rounded-sm ${dotColor}`}></div>
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-slate-200 truncate">{layer.n}</div>
                        <div className="text-[10px] text-slate-500 truncate">{layer.d}</div>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <div className="flex items-center gap-1 text-[10px]">
                        {counts.G > 0 && <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-400">{counts.G}</span>}
                        {counts.A > 0 && <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-400">{counts.A}</span>}
                        {counts.R > 0 && <span className="px-1.5 py-0.5 rounded bg-rose-500/15 text-rose-400">{counts.R}</span>}
                        {(counts.S + counts.P) > 0 && <span className="px-1.5 py-0.5 rounded bg-slate-500/15 text-slate-400">{counts.S + counts.P}</span>}
                      </div>
                      {isExpanded ? <ChevronDown className="w-3.5 h-3.5 text-slate-500" /> : <ChevronRight className="w-3.5 h-3.5 text-slate-500" />}
                    </div>
                  </button>
                  {isExpanded && (
                    <div className="border-t border-slate-800 divide-y divide-slate-800/60">
                      {companies.sort((a, b) => {
                        const order = {G:0, A:1, R:2, S:3, P:4, "-":5};
                        return (order[a[filterDim]] ?? 5) - (order[b[filterDim]] ?? 5);
                      }).map(c => <CompanyRow key={c.t} co={c} setSelectedCo={setSelectedCo} liveData={liveData[c.t]} filterDim={filterDim} />)}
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
  const price = liveData?.price ?? co.p;
  const cur = liveData?.currency ?? co.cur;
  const y1 = liveData?.returns?.y1 ?? co.rt[2];
  const isLive = !!liveData;

  return (
    <button onClick={() => setSelectedCo(co)}
      className="w-full px-3 py-2 flex items-center gap-2 hover:bg-slate-800/30 transition text-left">
      <div className={`w-1.5 h-1.5 rounded-full shrink-0 ${meta.dot}`}></div>
      <div className="text-[10px] text-slate-600 w-4 shrink-0">T{co.tr}</div>
      <div className="font-mono text-[11px] font-semibold text-slate-100 w-20 shrink-0 truncate">{co.t}</div>
      <div className="text-[10px] shrink-0">{REGION_FLAG[co.r] || ""}</div>
      <div className="text-[11px] text-slate-300 flex-1 truncate">{co.n}</div>
      <div className="text-[10px] text-slate-500 w-14 text-right shrink-0">{fmtMcap(liveData?.marketCap ?? co.mc)}</div>
      <div className="text-[10px] w-16 text-right shrink-0 hidden sm:block">
        {fmtPrice(price, cur)}{isLive && <span className="text-emerald-500 ml-0.5">●</span>}
      </div>
      <div className={`text-[10px] w-14 text-right shrink-0 hidden md:block font-medium ${y1 >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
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
              <th className="px-2 py-2 text-left">Tier</th>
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
              const price = live?.price ?? c.p;
              const cur = live?.currency ?? c.cur;
              const y1 = live?.returns?.y1 ?? c.rt[2];
              const y3 = live?.returns?.y3 ?? c.rt[3];
              return (
                <tr key={c.t} onClick={() => setSelectedCo(c)} className="hover:bg-slate-800/30 cursor-pointer transition">
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-1.5">
                      <div className={`w-1.5 h-1.5 rounded-full ${meta.dot}`}></div>
                      <span className={`text-[10px] ${meta.text}`}>{rating === "G" ? "Alpha" : rating === "A" ? "Partial" : rating === "R" ? "Priced" : rating === "P" ? "Private" : "—"}</span>
                    </div>
                  </td>
                  <td className="px-2 py-2 text-slate-500">T{c.tr}</td>
                  <td className="px-2 py-2 font-mono font-semibold">{c.t}</td>
                  <td className="px-2 py-2 text-slate-200">{REGION_FLAG[c.r]} {c.n}</td>
                  <td className="px-2 py-2 text-[10px] text-slate-400">{LAYERS[c.l]?.n}</td>
                  <td className="px-2 py-2 text-right">{fmtMcap(live?.marketCap ?? c.mc)}</td>
                  <td className="px-2 py-2 text-right">{fmtPrice(price, cur)}{live && <span className="text-emerald-500 ml-0.5">●</span>}</td>
                  <td className={`px-2 py-2 text-right ${y1 >= 0 ? "text-emerald-400" : "text-rose-400"}`}>{fmtPct(y1)}</td>
                  <td className={`px-2 py-2 text-right ${y3 >= 0 ? "text-emerald-400" : "text-rose-400"}`}>{fmtPct(y3)}</td>
                  <td className="px-2 py-2 text-right text-slate-400">{fmtMult(live?.peFwd ?? c.pe)}</td>
                  <td className="px-2 py-2 text-right text-slate-400">{fmtMult(live?.evSales ?? c.evs)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ============ COMPANY MODAL ============
function CompanyModal({co, onClose, liveData, loading, error, onRefresh, layers, onNavigate, filterDim}) {
  const isPrivate = co.mc === 0;
  const price = liveData?.price ?? co.p;
  const cur = liveData?.currency ?? co.cur;
  const mc = liveData?.marketCap ?? co.mc;
  const rt = liveData?.returns ?? {m1: co.rt[0], m3: co.rt[1], y1: co.rt[2], y3: co.rt[3], y5: co.rt[4]};
  const peFwd = liveData?.peFwd ?? co.pe;
  const peTtm = liveData?.peTtm ?? co.pet;
  const evs = liveData?.evSales ?? co.evs;
  const evb = liveData?.evEbitda ?? co.evb;

  return (
    <div className="fixed inset-0 z-20 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-slate-900 border border-slate-700 rounded-lg max-w-2xl w-full max-h-[90vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
        <div className="sticky top-0 bg-slate-900 border-b border-slate-800 px-5 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3 min-w-0">
            <div className="font-mono text-base font-bold">{co.t}</div>
            <div className="text-slate-300 truncate">{REGION_FLAG[co.r]} {co.n}</div>
            <div className="text-[10px] text-slate-500 hidden sm:block">{co.x}</div>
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
          {/* Layer + tier badges */}
          <div className="flex items-center gap-2 flex-wrap">
            <div className={`px-2 py-0.5 rounded text-[10px] ${STACK_META[layers[co.l]?.s]?.color} bg-slate-800/60`}>
              {STACK_META[layers[co.l]?.s]?.name}
            </div>
            <div className="px-2 py-0.5 rounded text-[10px] text-slate-300 bg-slate-800/60">
              {layers[co.l]?.n}
            </div>
            <div className="px-2 py-0.5 rounded text-[10px] text-slate-400 bg-slate-800/60">Tier {co.tr}</div>
          </div>

          {isPrivate && (
            <div className="bg-zinc-800/40 border border-zinc-700 rounded-md p-3 flex items-center gap-2">
              <Lock className="w-4 h-4 text-zinc-400" />
              <div className="text-xs text-zinc-300">Private company — no public investment vehicle. Listed for supply-chain completeness.</div>
            </div>
          )}

          {/* Three priced-in ratings */}
          <div className="grid grid-cols-3 gap-2">
            {[
              {k:"pc", label:"Current (training/today)"},
              {k:"pa", label:"Agentic (2026-28)"},
              {k:"pp", label:"Physical AI (2027-32)"},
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
            <div className="text-[10px] uppercase tracking-wide text-slate-500 mb-1">Thesis</div>
            <div className="text-sm text-slate-200 leading-relaxed">{co.th}</div>
          </div>

          <SupplyChainSection co={co} filterDim={filterDim} onNavigate={onNavigate} />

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
          Three dimensions, three different bottleneck maps. Names that screen green on multiple dimensions are the highest-conviction multi-thesis plays. Names where ratings diverge — green on agentic but red on current — are where the alpha lives, because the market hasn't woken up to the regime shift yet.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mt-4">
          <div className="bg-slate-800/40 border border-slate-700 rounded-md p-3">
            <div className="text-blue-400 font-semibold text-xs mb-1">1. Current Bottleneck</div>
            <div className="text-[11px] text-slate-400">Training-era demand. HBM, CoWoS, EUV, hyperscaler capex. Most of the obvious money has been made here.</div>
          </div>
          <div className="bg-slate-800/40 border border-slate-700 rounded-md p-3">
            <div className="text-purple-400 font-semibold text-xs mb-1">2. Agentic Future</div>
            <div className="text-[11px] text-slate-400">Inference at fleet scale shifts demand: CPUs back, NAND/HDD up, power semis matter, optical scales 10x, CXL/DPU emerges.</div>
          </div>
          <div className="bg-slate-800/40 border border-slate-700 rounded-md p-3">
            <div className="text-orange-400 font-semibold text-xs mb-1">3. Physical AI</div>
            <div className="text-[11px] text-slate-400">Humanoid + robotics scale-up. Bottleneck moves to precision mechatronics: reducers, motors, image sensors, NdFeB magnets.</div>
          </div>
        </div>
      </div>

      <div className="bg-slate-900/40 border border-slate-800 rounded-lg p-6">
        <h2 className="text-lg font-bold text-white mb-3">How "priced in" is determined</h2>
        <p className="text-slate-300 text-[11px] leading-relaxed mb-4">
          The rating is judgmental, not algorithmic — but it isn't vibes either. Each company is scored against the nine checks below. A name where most checks point the same way gets a clean rating; mixed signals settle into amber.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-5">
          <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-md p-3">
            <div className="text-emerald-400 font-semibold text-xs mb-1.5">🟢 Alpha — not priced in</div>
            <div className="text-[10px] text-slate-300 leading-relaxed">Real bottleneck position. Multiple at or below historical. Market hasn't recognized — coverage thin, stock flat-to-down, or conglomerate structure obscures the exposure.</div>
          </div>
          <div className="bg-amber-500/10 border border-amber-500/30 rounded-md p-3">
            <div className="text-amber-400 font-semibold text-xs mb-1.5">🟡 Partly priced in</div>
            <div className="text-[10px] text-slate-300 leading-relaxed">Bottleneck recognized. Multiple has expanded but not to peak. Stock has moved but not multi-bagged. Further upside requires the thesis to play out longer or fundamentals to beat.</div>
          </div>
          <div className="bg-rose-500/10 border border-rose-500/30 rounded-md p-3">
            <div className="text-rose-400 font-semibold text-xs mb-1.5">🔴 Fully priced in</div>
            <div className="text-[10px] text-slate-300 leading-relaxed">Consensus thesis. Multiple at or above peak. Stock has multi-bagged. Sell-side bullish. Further upside requires beat-and-raise dynamics; downside on any slip.</div>
          </div>
        </div>

        <div className="text-[10px] uppercase tracking-wide text-slate-500 mb-2">The nine-check framework</div>
        <div className="space-y-2 text-[11px]">
          {[
            {n:1, t:"Multiple vs history", d:"Forward P/E and EV/Sales relative to 5-10 year average. Meaningful premium = priced in. At or below average despite real bottleneck thesis = alpha candidate."},
            {n:2, t:"Stock performance trajectory", d:"Has the name multi-bagged on the AI thesis already? 5-10x in 3Y suggests the easy money is made. Flat-to-down despite bottleneck exposure = alpha candidate."},
            {n:3, t:"Coverage and consensus", d:"Is the thesis on CNBC and in every brokerage note? Names with no US sell-side coverage are structurally under-discovered. Foreign-language-only coverage is a strong alpha signal."},
            {n:4, t:"Order book vs valuation", d:"Multi-year visibility already in the multiple (GEV, ASML) vs long order book at trough multiple (Hyundai Electric, JSW). The latter is asymmetric."},
            {n:5, t:"Listing geography", d:"TSE, KRX, SEHK, ASX listings carry structural ownership friction for US institutional capital. Japanese names with identical fundamentals to US peers routinely trade at 30-50% discount."},
            {n:6, t:"Conglomerate dilution", d:"When the bottleneck is one leg of a diversified group (Sony image sensors, Hoya mask blanks, Shin-Etsu wafers, Mitsubishi Heavy nuclear), the pure-play exposure rarely gets full credit in the consolidated multiple."},
            {n:7, t:"Cyclical vs structural framing", d:"Pricing the company as a cyclical at trough when the bottleneck thesis is structural (SUMCO, STM, Infineon, Nidec) is the highest-quality setup — cycle recovery PLUS multiple rerate."},
            {n:8, t:"Float, liquidity, market cap", d:"Sub-$5B names with real bottleneck exposure are systematically under-discovered. Hammond Power, Almonty, Fujimi, Centrus don't show up in passive flows or large fund screens."},
            {n:9, t:"Quality of the bottleneck position", d:"Quasi-monopoly (Lasertec, Hoya, JSW, Centrus, CLF in US GOES) deserves higher conviction even when not cheap. Fragmented or commoditized bottleneck (NAND, polysilicon, base mining) needs a deeper discount to clear the hurdle."},
          ].map(c => (
            <div key={c.n} className="flex gap-3 bg-slate-800/30 border border-slate-700/40 rounded p-2">
              <div className="text-slate-500 font-mono text-[10px] shrink-0 w-4">{c.n}.</div>
              <div>
                <div className="text-slate-200 font-medium">{c.t}</div>
                <div className="text-slate-400 mt-0.5">{c.d}</div>
              </div>
            </div>
          ))}
        </div>

        <div className="mt-5">
          <div className="text-[10px] uppercase tracking-wide text-slate-500 mb-2">Worked examples</div>
          <div className="space-y-2 text-[11px]">
            <div className="bg-rose-500/10 border border-rose-500/30 rounded p-2.5">
              <div className="font-medium text-rose-300 mb-0.5">Micron (MU) — 🔴 Priced in</div>
              <div className="text-slate-300 leading-relaxed">+65% 1Y, +120% 3Y. HBM is the consensus narrative everywhere. Forward P/E looks deceptively low (11x) but reflects cyclical peak earnings. Checks 1, 2, 3 all flag red.</div>
            </div>
            <div className="bg-rose-500/10 border border-rose-500/30 rounded p-2.5">
              <div className="font-medium text-rose-300 mb-0.5">Vertiv (VRT) — 🔴 Priced in</div>
              <div className="text-slate-300 leading-relaxed">~12x return in 3Y. Forward P/E 42x. AI cooling is the consensus story; every datacenter ETF owns it. Real business, but the asymmetry is gone.</div>
            </div>
            <div className="bg-emerald-500/10 border border-emerald-500/30 rounded p-2.5">
              <div className="font-medium text-emerald-300 mb-0.5">Sumitomo Bakelite (4203.JP) — 🟢 Alpha</div>
              <div className="text-slate-300 leading-relaxed">EV/Sales 1.5x (industrial multiple) despite quasi-monopoly EMC position for advanced packaging. Negligible English-language coverage. TSE-listed mid-cap. Checks 1, 3, 5, 6 all flag green.</div>
            </div>
            <div className="bg-emerald-500/10 border border-emerald-500/30 rounded p-2.5">
              <div className="font-medium text-emerald-300 mb-0.5">Cleveland-Cliffs (CLF) — 🟢 Alpha</div>
              <div className="text-slate-300 leading-relaxed">Only US producer of grain-oriented electrical steel — genuine monopoly position for any Made-in-America transformer. Trades sub-1x EV/Sales on cyclical steel framing. Check 7 (cyclical-vs-structural mismatch) is the entire thesis.</div>
            </div>
            <div className="bg-emerald-500/10 border border-emerald-500/30 rounded p-2.5">
              <div className="font-medium text-emerald-300 mb-0.5">Harmonic Drive Systems (6324.JP) — 🟢 only on Physical AI</div>
              <div className="text-slate-300 leading-relaxed">Already run on Optimus speculation, so amber/red on current and agentic dimensions. But the capacity-vs-demand math at humanoid scale is so extreme that even after the rerate, the structural opportunity remains undercounted. Check 9 (monopoly quality + a TAM step-change) carries it.</div>
            </div>
          </div>
        </div>

        <div className="mt-5 bg-slate-800/30 border border-slate-700/40 rounded p-3">
          <div className="text-[10px] uppercase tracking-wide text-slate-500 mb-1.5">Caveats</div>
          <ul className="text-[11px] text-slate-300 leading-relaxed list-disc pl-4 space-y-1">
            <li>Ratings are judgmental. Reasonable investors will disagree on any given name.</li>
            <li>"Priced in" ≠ "going down." A 🔴 name can still compound at market rates if the bottleneck is durable and earnings keep growing.</li>
            <li>"Alpha" ≠ "buy now." Business quality, entry timing, and risk tolerance still matter. This screen identifies asymmetry; it doesn't guarantee returns.</li>
            <li>Snapshot multiples are approximate as of Jan 2026 — use the refresh button before acting on any specific number.</li>
            <li>A 🟢 rating can flip to 🔴 on a single earnings call once the thesis goes mainstream. Revisit periodically.</li>
          </ul>
        </div>
      </div>

      <div className="bg-slate-900/40 border border-slate-800 rounded-lg p-6">
        <h2 className="text-lg font-bold text-white mb-3">Top alpha names by dimension</h2>
        <div className="space-y-4">
          <div>
            <div className="text-emerald-400 font-semibold text-xs mb-2">🟢 Highest conviction across dimensions (multi-thesis greens)</div>
            <div className="text-[11px] text-slate-300 leading-relaxed">
              <strong className="text-white">Sumitomo Bakelite (4203.JP)</strong>, <strong className="text-white">Resonac (4004.JP)</strong> — green on current AND agentic. EMC and slurries are foundational to every advanced package, not exposed to any one workload type.
            </div>
          </div>
          <div>
            <div className="text-emerald-400 font-semibold text-xs mb-2">🟢 Current bottleneck alpha (training-era unloved)</div>
            <div className="text-[11px] text-slate-300 leading-relaxed">
              Towa (6315.JP), ASMPT (522.HK), Ibiden (4062.JP), Hoya (7741.JP), TOK (4186.JP), SUMCO (3436.JP), Air Liquide (AI.PA), Daifuku (6383.JP), Hyundai Electric (267260.KS), Hammond Power (HPS-A.TO), Cleveland-Cliffs (CLF), Japan Steel Works (5631.JP), Centrus Energy (LEU), Munters (MTRS.ST), Mueller Industries (MLI).
            </div>
          </div>
          <div>
            <div className="text-purple-400 font-semibold text-xs mb-2">🟢 Agentic future alpha (the shift not yet priced)</div>
            <div className="text-[11px] text-slate-300 leading-relaxed">
              AMD (inference TCO), Sandisk (SNDK), Western Digital (WDC), Seagate (STX) — NAND/HDD rerate. Vicor (VICR) — AI rack power density. Rambus (RMBS) — memory IP royalties. Qualcomm (QCOM) — edge inference. Quanta (2382.TW), Wiwynn (6669.TW) — Asian server ODMs at deep discount.
            </div>
          </div>
          <div>
            <div className="text-orange-400 font-semibold text-xs mb-2">🟢 Physical AI alpha (the 2027-32 thesis)</div>
            <div className="text-[11px] text-slate-300 leading-relaxed">
              <strong className="text-white">Harmonic Drive Systems (6324.JP)</strong> + Nabtesco (6268.JP) — precision reducers, the choke point #1. Nidec (6594.JP) — motors. Sony (6758.JP) — image sensors. THK (6481.JP), HIWIN (2049.TW) — linear motion (dual fab + robot pull). STMicro (STM) — MEMS + power + SiC triple. Renishaw (RSW.L) — encoders. Ambarella (AMBA) — vision SoC. MP Materials, Lynas, Neo Performance — NdFeB magnets. Toray (3402.JP) — carbon fiber structures.
            </div>
          </div>
        </div>
      </div>

      <div className="bg-slate-900/40 border border-slate-800 rounded-lg p-6">
        <h2 className="text-lg font-bold text-white mb-3">Bottlenecks with no clean public play</h2>
        <p className="text-[11px] text-slate-300 leading-relaxed">
          The deeper the supply chain goes, the more it ends in private hands. Flagged in the artifact under <span className="text-zinc-400">⚫ Private</span> ratings for completeness. Notable: <strong className="text-zinc-300">Carl Zeiss SMT</strong> (EUV optics), <strong className="text-zinc-300">TRUMPF</strong> (EUV laser source), <strong className="text-zinc-300">SCHOTT</strong> (specialty glass), <strong className="text-zinc-300">JSR</strong> (EUV photoresist, taken private by JIC), <strong className="text-zinc-300">CBMM</strong> (niobium monopoly), <strong className="text-zinc-300">Sibelco / The Quartz Corp</strong> (Spruce Pine high-purity quartz), <strong className="text-zinc-300">Precision Castparts</strong> (turbine castings, Berkshire), <strong className="text-zinc-300">Urenco</strong> (uranium enrichment), <strong className="text-zinc-300">Element Six</strong> (industrial diamond), <strong className="text-zinc-300">Ampere Computing</strong> (ARM server CPUs), <strong className="text-zinc-300">Figure / 1X / Apptronik / Agility / Sanctuary</strong> (humanoid OEMs). Watch for IPOs; these names would be highest-quality investments if listed.
        </p>
      </div>

      <div className="bg-slate-900/40 border border-slate-800 rounded-lg p-6">
        <h2 className="text-lg font-bold text-white mb-3">How to use this tool</h2>
        <ol className="text-[11px] text-slate-300 leading-relaxed list-decimal pl-5 space-y-1.5">
          <li>Start in <strong>Stack Map</strong> view. Toggle between the three dimensions (Current / Agentic / Physical AI) to see how the bottleneck map changes.</li>
          <li>Use the rating filter — set to <strong>🟢 Alpha</strong> to see only names where the bottleneck thesis is real and not priced in.</li>
          <li>Switch to <strong>Opportunity Board</strong> for a flat sortable table. Sort by 1Y return ascending to find unloved bottleneck names.</li>
          <li>Click any company for thesis + valuation. Hit <strong>Refresh live</strong> to pull current price/multiples via web search (takes 5-10 sec).</li>
          <li>Cross-reference: any name that screens 🟢 on two or more dimensions is a multi-thesis convergence — that's where the highest-quality compounders live.</li>
        </ol>
      </div>
    </div>
  );
}