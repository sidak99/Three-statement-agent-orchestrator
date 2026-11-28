import { useState, useMemo, useEffect } from 'react';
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
  {t:"MSFT",n:"Microsoft",x:"NASDAQ",l:"hyperscaler",tr:1,r:"US",mc:2751.9,pc:"G",pa:"A",pp:"S",th:"Largest AI capex spender feeding the >$630bn 2026 buildout; demand pull, not a bottleneck. OpenAI tie + in-house Maia silicon. Priced for AI dominance; the swing is capex-ROI scrutiny.",p:370.45,cur:"USD",rt:[-11.5,-0.4,-23.2,13.2,45.5],pe:32,pet:36,evs:13,evb:23},
  {t:"GOOGL",n:"Alphabet",x:"NASDAQ",l:"hyperscaler",tr:1,r:"US",mc:4222.7,pc:"R",pa:"R",pp:"S",th:"In-house TPU (scaled via Broadcom) cuts NVDA dependence; cheapest mega-cap on a low-20s P/E. Agentic-search disruption is the two-sided swing factor.",p:346.05,cur:"USD",rt:[-9.6,19.2,110.1,185.3,185.8],pe:22,pet:25,evs:6,evb:16},
  {t:"AMZN",n:"Amazon",x:"NASDAQ",l:"hyperscaler",tr:1,r:"US",mc:2512.3,pc:"A",pa:"A",pp:"S",th:"AWS custom silicon (Trainium+Graviton) past a $10bn run-rate -- the in-sourcing thesis is converting. Anthropic partnership deepening; agentic shift plays to AWS service breadth.",p:233.54,cur:"USD",rt:[-12.3,12.7,12.0,80.6,33.3],pe:38,pet:48,evs:3,evb:18},
  {t:"META",n:"Meta Platforms",x:"NASDAQ",l:"hyperscaler",tr:1,r:"US",mc:1428.3,pc:"G",pa:"A",pp:"A",th:"MTIA silicon ramping alongside huge NVDA buys; signed a multi-gigawatt Broadcom ASIC deal. Reality Labs holds physical-AI optionality. Re-rated but FCF strong.",p:562.66,cur:"USD",rt:[-7.7,-5.0,-19.2,96.6,66.7],pe:25,pet:28,evs:8,evb:14},
  {t:"ORCL",n:"Oracle",x:"NYSE",l:"hyperscaler",tr:1,r:"US",mc:508.5,pc:"A",pa:"A",pp:"S",th:"OpenAI/Stargate-era capacity wins drove a large multiple expansion; execution and capex intensity are now the question. Late but real AI-cloud entrant.",p:176.81,cur:"USD",rt:[-7.9,20.6,-13.7,54.4,142.2],pe:25,pet:32,evs:8,evb:18},

  // MERCHANT AI SILICON
  {t:"NVDA",n:"NVIDIA",x:"NASDAQ",l:"ai_silicon",tr:1,r:"US",mc:5072.8,pc:"R",pa:"R",pp:"R",th:"Still ~80%+ training share, but now only ~23x forward (earnings grew into the price) so the multiple is no longer the risk -- forward-estimate durability vs hyperscaler ASIC encroachment (AWS >$10bn, AVGO $100bn FY27) is. Jetson Thor entrenches robotics. Quality intact; we prefer TSM/AVGO to express the theme.",p:209.44,cur:"USD",rt:[-2.6,19.7,45.5,397.2,1002.9],pe:32,pet:55,evs:25,evb:38},
  {t:"AMD",n:"AMD",x:"NASDAQ",l:"ai_silicon",tr:1,r:"US",mc:878.3,pc:"R",pa:"A",pp:"S",th:"MI accelerator ramp has repeatedly slipped, ROCm remains far from CUDA, and there is no manufacturing edge vs NVDA. EPYC share gains are real, but the multiple embeds a bull case that has not converted -- weakest risk/reward in the compute cohort.",p:538.66,cur:"USD",rt:[15.2,162.3,315.7,389.6,542.6],pe:28,pet:42,evs:7,evb:25},
  {t:"AVGO",n:"Broadcom",x:"NASDAQ",l:"ai_silicon",tr:1,r:"US",mc:1887.1,pc:"R",pa:"R",pp:"S",th:"The custom-ASIC winner: Q2-FY26 AI revenue +143%, FY27 AI-semi guide >$100bn, multi-gigawatt deals signed with Google, Anthropic, OpenAI and Meta; VMware annuity + Hock Tan capital allocation. Premium ~33-37x forward but the growth is converting -- top-tier AI exposure.",p:396.66,cur:"USD",rt:[-4.2,24.6,57.2,399.4,832.2],pe:32,pet:42,evs:18,evb:30},
  {t:"MRVL",n:"Marvell Technology",x:"NASDAQ",l:"ai_silicon",tr:1,r:"US",mc:262.2,pc:"R",pa:"R",pp:"S",th:"Custom ASIC (AWS) + optical DSPs + DPUs; added to the S&P 500 and moving to TSMC 1.4nm. But ~70-76x forward and the whole story pivots on the binary AWS Trainium3 sourcing call (vs Alchip) at re:Invent Dec-2026 -- pair-trade, not a clean long.",p:299.73,cur:"USD",rt:[52.7,224.8,324.8,423.9,460.7],pe:30,pet:45,evs:12,evb:24},
  {t:"INTC",n:"Intel",x:"NASDAQ",l:"ai_silicon",tr:1,r:"US",mc:693.5,pc:"S",pa:"A",pp:"S",th:"Foundry pivot under Lip-Bu Tan unproven; 18A yield + external customers are make-or-break; Gaudi sub-scale. A long-dated option, not a fundamental long -- the cleaner expression is long TSM / short INTC.",p:137.99,cur:"USD",rt:[15.2,213.2,551.3,326.7,172.9],pe:18,pet:null,evs:2,evb:8},

  // SERVER CPUS (agentic theme)
  {t:"ARM",n:"Arm Holdings",x:"NASDAQ",l:"cpu_server",tr:1,r:"UK",mc:433.6,pc:"R",pa:"A",pp:"A",th:"CPU IP royalty model licensed everywhere; agentic shift broadens the TAM from mobile into server, edge and robotics. ~70x+ prices the expansion, but the royalty base keeps compounding.",p:407.5,cur:"USD",rt:[32.9,201.7,172.7,540.4,540.4],pe:70,pet:130,evs:35,evb:90},

  // NETWORKING & OPTICAL
  {t:"ANET",n:"Arista Networks",x:"NYSE",l:"networking",tr:1,r:"US",mc:212.3,pc:"R",pa:"R",pp:"S",th:"DC switching for hyperscalers; execution flawless but hyperscaler concentration + white-box/CPO encroachment are the risks. Mid-to-rich multiple after a strong run.",p:168.61,cur:"USD",rt:[9.5,28.9,83.4,353.2,639.9],pe:42,pet:48,evs:18,evb:32},
  {t:"COHR",n:"Coherent Corp",x:"NYSE",l:"networking",tr:1,r:"US",mc:78.5,pc:"R",pa:"R",pp:"A",th:"DC optical transceivers + SiC substrates; agentic east-west bandwidth and the 800G/1.6T ramp drive volume. Re-rated but secular; turnaround on margins still has runway.",p:401.1,cur:"USD",rt:[6.2,47.3,397.4,758.7,472.5],pe:35,pet:null,evs:4,evb:18},
  {t:"LITE",n:"Lumentum",x:"NASDAQ",l:"networking",tr:1,r:"US",mc:64.8,pc:"R",pa:"R",pp:"S",th:"Datacom transceivers ramping into the AI cycle; smaller and more volatile than Coherent. Margin-turnaround + AI-datacom leverage.",p:833.32,cur:"USD",rt:[-12.0,3.9,834.6,1407.2,929.4],pe:30,pet:null,evs:3,evb:14},
  {t:"CIEN",n:"Ciena",x:"NYSE",l:"networking",tr:1,r:"US",mc:62.0,pc:"R",pa:"R",pp:"S",th:"Optical systems for DC interconnect; hyperscaler DCI buying ramping. Cheaper optical-systems way to play AI networking.",p:438.08,cur:"USD",rt:[-25.0,2.0,480.7,968.0,666.2],pe:25,pet:32,evs:2,evb:14},
  {t:"CRDO",n:"Credo Technology",x:"NASDAQ",l:"networking",tr:1,r:"US",mc:54.3,pc:"R",pa:"R",pp:"S",th:"Active electrical cables for AI clusters -- multi-bagged to an extreme multiple (~75x+). A transitional interconnect tier with a structural CPO-displacement threat (2027-28) + heavy AWS concentration: tactical/short-lean, not a structural long.",p:291.45,cur:"USD",rt:[33.4,190.6,244.6,1571.1,2401.7],pe:75,pet:null,evs:35,evb:null},
  {t:"ALAB",n:"Astera Labs",x:"NASDAQ",l:"networking",tr:1,r:"US",mc:71.2,pc:"R",pa:"R",pp:"S",th:"PCIe/CXL retimers (Aries) + Scorpio scale-up fabric -- the best-positioned small-cap AI-infra name, less CPO-exposed than Credo. But +200% in three months to ~113x forward and ~70% above Street targets (Nasdaq-100 inclusion): great business, priced for perfection -- avoid chasing.",p:415.34,cur:"USD",rt:[35.3,241.1,383.2,569.6,569.6],pe:80,pet:null,evs:40,evb:null},

  // MEMORY & HBM
  {t:"MU",n:"Micron Technology",x:"NASDAQ",l:"memory_hbm",tr:1,r:"US",mc:1332.4,pc:"R",pa:"R",pp:"S",th:"HBM/DRAM super-cycle at only ~10x forward (FY27 EPS ~$103-106) -- the cheapest large semi, but that prices peak memory earnings and MU is #3 in HBM4 behind Hynix and Samsung. High asymmetry with cyclical-peak risk; fiscal-Q3 prints June 24.",p:1181.52,cur:"USD",rt:[57.4,198.9,870.3,1733.6,1433.4],pe:11,pet:18,evs:5,evb:8},
  {t:"000660.KS",n:"SK Hynix",x:"KRX",l:"memory_hbm",tr:1,r:"KR",mc:2072066.4,pc:"R",pa:"R",pp:"S",th:"HBM leader -- secured ~60-70% of NVDA Vera Rubin HBM4 orders; the structural HBM winner. Multi-bagged; the old Korean discount has compressed.",p:2919000.0,cur:"KRW",rt:[58.4,174.5,1028.3,2339.3,2289.4],pe:8,pet:14,evs:4,evb:7},
  {t:"005930.KS",n:"Samsung Electronics",x:"KRX",l:"memory_hbm",tr:1,r:"KR",mc:2321280.1,pc:"R",pa:"A",pp:"A",th:"HBM4 in volume production (~25-30% of Rubin) and catching up; foundry + image sensors + memory. SOTP still attractive vs Hynix on the memory leg alone.",p:353500.0,cur:"KRW",rt:[28.3,77.9,508.5,426.3,390.7],pe:11,pet:16,evs:1.5,evb:4},

  // STORAGE STACK (agentic theme)
  {t:"SNDK",n:"Sandisk",x:"NASDAQ",l:"storage",tr:1,r:"US",mc:340.4,pc:"S",pa:"A",pp:"S",th:"Pure NAND post-WDC spin. Agentic context/KV-cache and AI-storage demand could re-rate NAND off commodity multiples; little AI premium in the current price -- under-owned optionality.",p:2298.29,cur:"USD",rt:[55.4,227.2,4795.2,6284.1,6284.1],pe:14,pet:null,evs:1.5,evb:6},
  {t:"WDC",n:"Western Digital",x:"NASDAQ",l:"storage",tr:1,r:"US",mc:258.3,pc:"R",pa:"R",pp:"S",th:"Post-split HDD pure-play; nearline cloud + agent-memory demand driving a structural cycle. Cheap and under-owned despite the AI-storage tailwind.",p:749.38,cur:"USD",rt:[54.8,149.0,1144.5,2530.7,1338.4],pe:11,pet:14,evs:1.5,evb:5},
  {t:"STX",n:"Seagate Technology",x:"NASDAQ",l:"storage",tr:1,r:"US",mc:244.6,pc:"R",pa:"R",pp:"S",th:"HDDs re-rating on hyperscaler nearline + the HAMR ramp -- the left-for-dead narrative reversing. Has run, but the cycle still has legs.",p:1081.31,cur:"USD",rt:[33.0,154.9,723.0,1820.4,1379.8],pe:12,pet:16,evs:2.5,evb:9},
  {t:"PSTG",n:"Pure Storage",x:"NYSE",l:"storage",tr:1,r:"US",mc:18,pc:"A",pa:"A",pp:"S",th:"All-flash arrays + DirectFlash; hyperscaler design-win optionality and structural agentic IOPS demand. Higher multiple than the HDD names.",p:55,cur:"USD",rt:[3,8,15,50,60],pe:28,pet:38,evs:5,evb:22},
  {t:"NTAP",n:"NetApp",x:"NASDAQ",l:"storage",tr:1,r:"US",mc:30.9,pc:"S",pa:"A",pp:"S",th:"Enterprise storage + cloud data services; mature, with an AI tailwind that exists but is diluted by the legacy base.",p:157.74,cur:"USD",rt:[13.2,52.0,54.2,129.3,120.0],pe:16,pet:18,evs:4,evb:13},

  // EDA & IP
  {t:"SNPS",n:"Synopsys",x:"NASDAQ",l:"eda",tr:1,r:"US",mc:87.2,pc:"A",pa:"A",pp:"S",th:"EDA duopoly with Cadence; AI chip-design complexity + the Ansys integration drive seat growth. Quality compounder.",p:455.55,cur:"USD",rt:[-13.2,9.6,-3.3,8.6,69.4],pe:35,pet:40,evs:13,evb:30},
  {t:"CDNS",n:"Cadence Design Systems",x:"NASDAQ",l:"eda",tr:1,r:"US",mc:105.3,pc:"R",pa:"A",pp:"S",th:"EDA duopoly partner; higher multiple, similar story, plus a system-analysis/AI tailwind. Premium quality.",p:381.82,cur:"USD",rt:[2.2,34.3,30.1,69.5,187.1],pe:42,pet:48,evs:16,evb:38},

  // FOUNDRY
  {t:"TSM",n:"TSMC",x:"NYSE",l:"foundry",tr:1,r:"TW",mc:2429.3,pc:"A",pa:"R",pp:"A",th:"The bottleneck of bottlenecks -- raised 2026 capex to $52-56bn on a 4th straight record quarter (rev +35%). Every AI, robotics and edge silicon path runs through it, yet still only ~24x: the cheapest large AI exposure and a genuine monopoly. Geopolitical (Taiwan) discount is the main risk, not operations.",p:468.39,cur:"USD",rt:[16.1,36.8,125.2,379.5,337.8],pe:22,pet:28,evs:9,evb:14},
  {t:"GFS",n:"GlobalFoundries",x:"NASDAQ",l:"foundry",tr:1,r:"US",mc:49.3,pc:"S",pa:"A",pp:"A",th:"Trailing-edge specialty foundry; auto/industrial soft now, but robotics/IoT and US-strategic domestic capacity give optionality.",p:89.8,cur:"USD",rt:[4.9,94.9,136.0,55.7,93.5],pe:18,pet:25,evs:3,evb:9},
  {t:"UMC",n:"United Microelectronics",x:"NYSE",l:"foundry",tr:1,r:"TW",mc:69.3,pc:"S",pa:"S",pp:"A",th:"Trailing-edge Taiwanese foundry; limited direct AI tailwind, some robotics/specialty adjacency. Cheap, lower-beta.",p:27.62,cur:"USD",rt:[51.6,205.2,261.7,293.7,295.9],pe:12,pet:14,evs:2,evb:5},
  {t:"SMIC",n:"SMIC",x:"SEHK",l:"foundry",tr:1,r:"CN",mc:632.2,pc:"A",pa:"A",pp:"A",th:"China national champion; the self-sufficiency drive supports volume regardless of cycle. Geopolitical optionality cuts both ways.",p:78.9,cur:"HKD",rt:[11.7,34.4,94.9,240.8,229.7],pe:35,pet:55,evs:5,evb:10},

  // ADVANCED PACKAGING / OSAT (T1)
  {t:"ASX",n:"ASE Technology",x:"NYSE",l:"packaging_t1",tr:1,r:"TW",mc:94.9,pc:"R",pa:"R",pp:"S",th:"Largest OSAT globally; the AI advanced-packaging tailwind is real but late-cycle and competitive against TSMC in-house CoWoS.",p:43.24,cur:"USD",rt:[24.2,100.9,335.8,470.8,568.2],pe:18,pet:22,evs:1.5,evb:8},
  {t:"AMKR",n:"Amkor Technology",x:"NASDAQ",l:"packaging_t1",tr:1,r:"US",mc:22.6,pc:"R",pa:"R",pp:"S",th:"#2 OSAT, Apple-heavy, expanding US/Arizona + Vietnam capacity for domestic packaging. Less AI-pure than the equipment names.",p:91.32,cur:"USD",rt:[39.1,81.9,354.7,270.0,323.3],pe:22,pet:30,evs:1.5,evb:7},

  // PACKAGING EQUIPMENT (T2) — alpha layer
  {t:"BESI",n:"BE Semiconductor",x:"AMS",l:"packaging_t2",tr:2,r:"NL",mc:25.4,pc:"A",pa:"R",pp:"S",th:"Hybrid-bonding equipment leader and pure-play on 3D packaging; the HBM4 + sub-2um hybrid-bonding transition (2026-27) is the catalyst. Multiple has expanded with the theme.",p:320.3,cur:"EUR",rt:[17.1,75.1,156.4,240.6,437.1],pe:40,pet:55,evs:18,evb:38},
  {t:"6146.JP",n:"Disco Corporation",x:"TSE",l:"packaging_t2",tr:2,r:"JP",mc:9597.2,pc:"R",pa:"R",pp:"S",th:"Dicing/grinding near-monopoly -- indispensable in every advanced-packaging line. Re-rated on AI but the franchise is durable.",p:88480.0,cur:"JPY",rt:[38.4,30.8,139.8,276.4,689.2],pe:35,pet:42,evs:12,evb:24},
  {t:"6315.JP",n:"Towa Corporation",x:"TSE",l:"packaging_t2",tr:2,r:"JP",mc:265.6,pc:"G",pa:"G",pp:"S",th:"Molding-equipment near-monopoly for advanced packaging, with direct CoWoS/HBM exposure most US investors still miss. Alpha-rated hidden bottleneck; multiple has not fully reflected the structural shift.",p:3540.0,cur:"JPY",rt:[28.1,40.6,100.9,305.7,365.8],pe:22,pet:28,evs:8,evb:18},
  {t:"042700.KS",n:"Hanmi Semiconductor",x:"KRX",l:"packaging_t2",tr:2,r:"KR",mc:28598.2,pc:"R",pa:"R",pp:"S",th:"TC bonders for HBM stacks, SK Hynix primary customer; multi-bagged and durable but priced in. The HBM4 move toward hybrid bonding is a watch-item for the TCB franchise.",p:301500.0,cur:"KRW",rt:[2.6,-4.7,219.9,869.6,1785.0],pe:32,pet:45,evs:18,evb:30},
  {t:"522.HK",n:"ASMPT",x:"SEHK",l:"packaging_t2",tr:2,r:"HK",mc:87.0,pc:"R",pa:"R",pp:"S",th:"Hybrid-bonding + TCB alternative to BESI, trading at a meaningful discount; Hong Kong listing creates ownership friction = inefficiency.",p:207.4,cur:"HKD",rt:[23.4,99.8,297.7,163.8,137.9],pe:25,pet:38,evs:5,evb:18},
  {t:"KLIC",n:"Kulicke & Soffa",x:"NASDAQ",l:"packaging_t2",tr:2,r:"US",mc:6.3,pc:"R",pa:"A",pp:"S",th:"Wire/ball bonders with mixed end-markets; smaller-cap, advanced-packaging optionality rather than a core AI position.",p:119.97,cur:"USD",rt:[15.1,76.6,260.4,126.4,133.7],pe:25,pet:null,evs:3,evb:18},
  {t:"SMHN.DE",n:"SÜSS MicroTec",x:"XETRA",l:"packaging_t2",tr:2,r:"DE",mc:2.1,pc:"R",pa:"A",pp:"S",th:"German small-cap wafer-bonding name; hybrid-bonding optionality, less-known than BESI. Multi-bagged on the theme, higher beta.",p:108.5,cur:"EUR",rt:[20.1,92.3,163.7,298.4,348.6],pe:22,pet:30,evs:3,evb:14},

  // PACKAGING MATERIALS (T3) — top alpha
  {t:"4203.JP",n:"Sumitomo Bakelite",x:"TSE",l:"packaging_t3",tr:3,r:"JP",mc:677.4,pc:"G",pa:"R",pp:"S",th:"Epoxy molding compound (EMC) leader -- a quiet near-monopoly sitting behind Towa's tools, with direct HBM/CoWoS exposure and a valuation that has not re-rated. Highest-conviction Tier-3 hidden bottleneck.",p:7721.0,cur:"JPY",rt:[22.2,58.6,102.5,193.4,262.1],pe:14,pet:17,evs:1.5,evb:8},
  {t:"4004.JP",n:"Resonac Holdings",x:"TSE",l:"packaging_t3",tr:3,r:"JP",mc:3497.5,pc:"R",pa:"R",pp:"S",th:"Showa Denko + Hitachi Chemical merged: EMC, CMP slurries, copper-clad laminates and gases -- four bottlenecks under one name. Multiple still reflects pre-merger industrial drag; re-rating candidate.",p:19325.0,cur:"JPY",rt:[15.6,76.5,500.1,746.7,507.2],pe:14,pet:18,evs:1,evb:7},
  {t:"5384.JP",n:"Fujimi",x:"TSE",l:"packaging_t3",tr:3,r:"JP",mc:377.6,pc:"G",pa:"A",pp:"S",th:"CMP slurry specialist with direct exposure to every wafer-planarization step. Small-cap, illiquid, off-radar alpha.",p:5090.0,cur:"JPY",rt:[52.6,78.1,171.3,56.8,222.5],pe:18,pet:22,evs:2,evb:11},
  {t:"4061.JP",n:"Denka Company",x:"TSE",l:"packaging_t3",tr:3,r:"JP",mc:390.7,pc:"G",pa:"A",pp:"S",th:"Specialty fillers for EMC -- bottleneck-adjacent, but the conglomerate structure dilutes the pure-play exposure.",p:4533.0,cur:"JPY",rt:[15.1,41.1,143.3,93.1,43.9],pe:14,pet:22,evs:0.8,evb:7},

  // SUBSTRATES
  {t:"4062.JP",n:"Ibiden",x:"TSE",l:"substrates",tr:2,r:"JP",mc:7379.1,pc:"R",pa:"R",pp:"S",th:"Primary ABF substrate supplier for NVDA accelerators -- direct CoWoS substrate exposure. Japanese investor base still undervalues the AI cycle vs US peers.",p:26425.0,cur:"JPY",rt:[57.0,226.3,697.8,515.0,739.5],pe:18,pet:22,evs:3,evb:12},
  {t:"6967.JP",n:"Shinko Electric",x:"TSE",l:"substrates",tr:2,r:"JP",mc:5,pc:"A",pa:"A",pp:"S",th:"#2 ABF substrate maker; JIC/Dai-Nippon take-private overhang. Strategic asset if the deal completes.",p:5800,cur:"JPY",rt:[2,4,15,45,90],pe:18,pet:20,evs:2.5,evb:10},
  {t:"ATS.VI",n:"AT&S",x:"VIE",l:"substrates",tr:2,r:"AT",mc:9.3,pc:"R",pa:"A",pp:"S",th:"European ABF substrate player mid major capacity buildout; thin balance sheet makes it a high-beta value name.",p:239.0,cur:"EUR",rt:[82.7,381.4,1495.5,651.1,613.2],pe:15,pet:null,evs:1,evb:5},

  // SEMICAP
  {t:"ASML",n:"ASML Holding",x:"NASDAQ",l:"semicap",tr:1,r:"NL",mc:730.1,pc:"R",pa:"A",pp:"S",th:"The EUV monopoly -- no leading-edge/AI wafer is made without it -- plus the High-NA ramp and a multi-year backlog; TSMC's $52-56bn capex flows straight here. China export drag the offset. Quality monopoly one derivative removed from AI.",p:1894.19,cur:"USD",rt:[16.0,35.7,144.8,178.5,190.9],pe:32,pet:38,evs:11,evb:22},
  {t:"AMAT",n:"Applied Materials",x:"NASDAQ",l:"semicap",tr:1,r:"US",mc:494.0,pc:"R",pa:"R",pp:"S",th:"Broadest semicap platform (deposition + etch + inspection) with broad HBM/foundry capex exposure -- but the 2026 rally has pushed it to ~50x forward, so the historical value case has largely closed. Prefer the monopolies.",p:622.16,cur:"USD",rt:[44.0,66.6,264.5,368.6,378.9],pe:22,pet:26,evs:6,evb:18},
  {t:"LRCX",n:"Lam Research",x:"NASDAQ",l:"semicap",tr:1,r:"US",mc:491.8,pc:"R",pa:"R",pp:"S",th:"Etch leader, NAND/memory-heavy; HBM TSV-etch and 3D-NAND layer-count growth are tailwinds. More memory-cyclical than ASML; cheaper.",p:393.25,cur:"USD",rt:[28.9,64.8,331.6,563.6,563.6],pe:25,pet:30,evs:7,evb:20},
  {t:"KLAC",n:"KLA Corp",x:"NASDAQ",l:"semicap",tr:1,r:"US",mc:345.1,pc:"R",pa:"A",pp:"S",th:"Process-control near-monopoly (~50%+ share, ~60% GM); spend scales with process complexity (GAA, backside power), not just wafer volume. +65% YTD has re-rated the multiple -- quality intact, entry now richer.",p:264.17,cur:"USD",rt:[39.9,68.9,210.5,493.0,794.0],pe:30,pet:34,evs:11,evb:24},
  {t:"TOELY",n:"Tokyo Electron",x:"OTC",l:"semicap",tr:1,r:"JP",mc:224.2,pc:"A",pa:"A",pp:"S",th:"Etch + coater/developer leadership with memory and foundry exposure; cheaper than US peers on a USD basis.",p:246.5,cur:"USD",rt:[57.0,96.1,201.5,271.1,244.2],pe:22,pet:26,evs:6,evb:18},
  {t:"ASMI",n:"ASM International",x:"AMS",l:"semicap",tr:1,r:"NL",mc:52.7,pc:"A",pa:"A",pp:"S",th:"ALD leader tied to leading-edge logic (the GAA transition); smaller and higher-beta than the big-three semicap names.",p:1079.0,cur:"EUR",rt:[19.8,59.2,108.0,190.6,325.9],pe:30,pet:35,evs:8,evb:24},
  {t:"ONTO",n:"Onto Innovation",x:"NYSE",l:"semicap",tr:1,r:"US",mc:16.9,pc:"R",pa:"R",pp:"S",th:"Advanced-packaging inspection + litho -- pure-play on AI-packaging metrology. Multi-bagged on the theme.",p:339.54,cur:"USD",rt:[29.5,54.7,262.0,222.0,388.5],pe:30,pet:42,evs:7,evb:24},
  {t:"CAMT",n:"Camtek",x:"NASDAQ",l:"semicap",tr:1,r:"IL",mc:9.1,pc:"R",pa:"A",pp:"S",th:"AI-packaging inspection; multi-bagged Israeli small-cap with a stretched multiple after a big run.",p:196.82,cur:"USD",rt:[17.6,9.8,163.0,528.9,456.3],pe:35,pet:48,evs:14,evb:32},

  // EUV CONSUMABLES (T2)
  {t:"6920.JP",n:"Lasertec",x:"TSE",l:"euv_consumables",tr:2,r:"JP",mc:5152.9,pc:"R",pa:"R",pp:"S",th:"EUV actinic mask-inspection monopoly -- every leading-edge fab needs it. Multiple stretched, but monopoly durability is under-appreciated.",p:57490.0,cur:"JPY",rt:[54.6,72.0,256.7,165.2,164.3],pe:30,pet:40,evs:18,evb:35},
  {t:"7741.JP",n:"Hoya",x:"TSE",l:"euv_consumables",tr:2,r:"JP",mc:9023.5,pc:"R",pa:"R",pp:"S",th:"EUV mask-blank near-monopoly and a critical leading-edge input; the medical + IT conglomerate structure obscures the pure-play SOTP.",p:26975.0,cur:"JPY",rt:[2.8,0.6,61.8,61.9,93.1],pe:30,pet:34,evs:8,evb:18},
  {t:"PLAB",n:"Photronics",x:"NASDAQ",l:"euv_consumables",tr:2,r:"US",mc:1.9,pc:"S",pa:"S",pp:"S",th:"Photomasks, but trailing-edge weighted -- not really an EUV play. Cheap, low-growth.",p:33.05,cur:"USD",rt:[-35.8,-22.3,80.4,43.4,148.9],pe:12,pet:15,evs:1.5,evb:5},
  {t:"7911.JP",n:"Toppan Holdings",x:"TSE",l:"euv_consumables",tr:2,r:"JP",mc:1416.9,pc:"S",pa:"S",pp:"S",th:"Photomask + diversified printing; AI-adjacent but not a pure-play.",p:5031.0,cur:"JPY",rt:[3.4,0.3,23.2,55.1,166.2],pe:14,pet:16,evs:1,evb:7},
  {t:"4183.JP",n:"Mitsui Chemicals",x:"TSE",l:"euv_consumables",tr:2,r:"JP",mc:777.0,pc:"S",pa:"S",pp:"S",th:"EUV pellicle exposure buried inside a massive chemicals conglomerate -- hard to isolate the bottleneck value.",p:2149.5,cur:"JPY",rt:[6.3,20.3,39.7,20.7,36.6],pe:10,pet:12,evs:0.6,evb:6},

  // PHOTORESISTS & CHEM
  {t:"4186.JP",n:"Tokyo Ohka Kogyo",x:"TSE",l:"photoresist",tr:2,r:"JP",mc:1368.7,pc:"R",pa:"R",pp:"S",th:"EUV photoresist top-three globally (JSR went private, narrowing public exposure). Cheap on EV/sales for a quasi-monopoly position in EUV chemistry.",p:11415.0,cur:"JPY",rt:[11.9,40.8,186.7,316.4,425.3],pe:24,pet:30,evs:4,evb:14},
  {t:"4063.JP",n:"Shin-Etsu Chemical",x:"TSE",l:"photoresist",tr:2,r:"JP",mc:13587.7,pc:"A",pa:"A",pp:"S",th:"Photoresist + silicon wafers + quartz + PVC -- a conglomerate where every leg has bottleneck exposure. Cheap relative to discrete US peers.",p:7307.0,cur:"JPY",rt:[6.8,21.4,68.3,61.4,122.8],pe:16,pet:19,evs:4,evb:9},
  {t:"DD",n:"DuPont de Nemours",x:"NYSE",l:"photoresist",tr:2,r:"US",mc:19.5,pc:"A",pa:"A",pp:"S",th:"E&I division holds CMP slurries + deposition materials; the planned split could unlock a cleaner semi-pure entity.",p:48.19,cur:"USD",rt:[0.1,6.7,75.1,80.1,66.3],pe:18,pet:22,evs:3,evb:11},
  {t:"ENTG",n:"Entegris",x:"NASDAQ",l:"photoresist",tr:2,r:"US",mc:28.0,pc:"A",pa:"A",pp:"S",th:"Specialty chemicals + filtration with direct semi-capex exposure; multiple subdued relative to the growth.",p:183.77,cur:"USD",rt:[35.8,51.1,142.8,79.5,58.0],pe:25,pet:32,evs:5,evb:18},
  {t:"MRK.DE",n:"Merck KGaA",x:"XETRA",l:"photoresist",tr:2,r:"DE",mc:57.8,pc:"S",pa:"S",pp:"S",th:"Electronics (ex-Versum) is semi-relevant but diluted by pharma; trades at a conglomerate discount.",p:133.0,cur:"EUR",rt:[3.4,31.3,24.1,-8.3,-7.6],pe:14,pet:18,evs:3,evb:10},

  // SILICON WAFERS
  {t:"3436.JP",n:"SUMCO Corporation",x:"TSE",l:"wafers",tr:2,r:"JP",mc:1476.1,pc:"R",pa:"G",pp:"S",th:"#2 silicon-wafer maker recovering from the downcycle; the AI fab buildout drives multi-year wafer demand. Cyclical recovery + structural growth combination.",p:4221.0,cur:"JPY",rt:[40.9,166.5,334.0,117.0,81.3],pe:18,pet:35,evs:2,evb:8},
  {t:"WAF.DE",n:"Siltronic",x:"XETRA",l:"wafers",tr:2,r:"DE",mc:2.9,pc:"A",pa:"A",pp:"S",th:"German wafer cyclical -- smaller and more volatile than SUMCO, with a European industrial discount.",p:96.3,cur:"EUR",rt:[3.2,72.6,155.8,43.3,-24.2],pe:14,pet:null,evs:1.5,evb:6},
  {t:"6488.TW",n:"GlobalWafers",x:"TWSE",l:"wafers",tr:2,r:"TW",mc:533.1,pc:"A",pa:"A",pp:"S",th:"Taiwanese wafer maker with high expansion capex; a cycle-recovery play on fab buildout.",p:1115.0,cur:"TWD",rt:[66.9,136.7,281.0,137.4,49.7],pe:18,pet:25,evs:3,evb:9},

  // GASES
  {t:"LIN",n:"Linde",x:"NYSE",l:"gases",tr:2,r:"DE",mc:237.8,pc:"G",pa:"A",pp:"S",th:"Largest industrial-gas play; semi gas is meaningful but a minority share. Steady compounder rather than a pure AI bet.",p:514.28,cur:"USD",rt:[-0.3,7.5,13.4,44.2,93.3],pe:25,pet:28,evs:7,evb:14},
  {t:"APD",n:"Air Products & Chemicals",x:"NYSE",l:"gases",tr:2,r:"US",mc:63.2,pc:"S",pa:"S",pp:"S",th:"Hydrogen-pivot drag with real semi-gas exposure underneath; activist involvement adds restructuring optionality.",p:283.64,cur:"USD",rt:[-2.0,-0.3,6.6,7.0,10.5],pe:20,pet:22,evs:6,evb:13},
  {t:"AI.PA",n:"Air Liquide",x:"EPA",l:"gases",tr:2,r:"FR",mc:105.4,pc:"G",pa:"A",pp:"S",th:"Electronics & specialty gases -- the most under-appreciated bottleneck in industrial gases. AI-fab gas demand is surging and is not in the multiple. Alpha.",p:165.7,cur:"EUR",rt:[-8.1,-0.1,-3.3,21.0,46.4],pe:22,pet:25,evs:4,evb:11},
  {t:"4091.JP",n:"Nippon Sanso (Taiyo Nippon)",x:"TSE",l:"gases",tr:2,r:"JP",mc:2376.4,pc:"G",pa:"A",pp:"S",th:"Japanese industrial-gas leader supplying electronics gases to TSMC, Samsung and SK Hynix. Trades cheap versus Western peers.",p:5490.0,cur:"JPY",rt:[-4.3,-3.9,2.5,83.0,174.1],pe:18,pet:22,evs:2,evb:11},

  // SPECIALTY METALS & TARGETS
  {t:"MTRN",n:"Materion",x:"NYSE",l:"metals_specialty",tr:2,r:"US",mc:5.8,pc:"A",pa:"A",pp:"A",th:"Sputtering targets + specialty alloys + beryllium with direct semi-capex exposure. Lightly-covered small-cap.",p:277.77,cur:"USD",rt:[29.3,96.5,258.1,162.8,262.6],pe:18,pet:22,evs:1.5,evb:10},
  {t:"AMG.AS",n:"AMG Critical Materials",x:"AMS",l:"metals_specialty",tr:2,r:"NL",mc:1.3,pc:"G",pa:"A",pp:"G",th:"Tantalum, vanadium, lithium and silicon-metal -- a multi-bottleneck specialty-metals platform. Beaten up, very high optionality.",p:36.56,cur:"EUR",rt:[-5.4,11.4,107.0,-17.7,41.8],pe:14,pet:null,evs:1,evb:6},
  {t:"NEO.TO",n:"Neo Performance Materials",x:"TSX",l:"metals_specialty",tr:2,r:"CA",mc:1.7,pc:"R",pa:"A",pp:"G",th:"Rare-earth processing in Estonia (ex-China) + magnetics for motors -- direct physical-AI motor exposure plus a Western supply-chain premium.",p:36.36,cur:"CAD",rt:[22.1,66.5,189.4,407.9,167.1],pe:12,pet:null,evs:0.8,evb:5},
  {t:"CRS",n:"Carpenter Technology",x:"NYSE",l:"metals_specialty",tr:2,r:"US",mc:29.2,pc:"A",pa:"S",pp:"A",th:"Superalloys for aerospace + power-gen turbines with premium pricing power. Has re-rated on the turbine cycle.",p:587.56,cur:"USD",rt:[35.3,47.2,125.4,1065.5,1462.1],pe:25,pet:30,evs:2.5,evb:14},
  {t:"ATI",n:"ATI Inc",x:"NYSE",l:"metals_specialty",tr:2,r:"US",mc:27.7,pc:"R",pa:"S",pp:"A",th:"Titanium + nickel superalloys; aerospace-heavy with a defense tailwind. Less semi-direct.",p:202.62,cur:"USD",rt:[24.9,35.5,142.8,416.2,849.9],pe:20,pet:24,evs:2,evb:11},
  {t:"HAYN",n:"Haynes International",x:"NASDAQ",l:"metals_specialty",tr:2,r:"US",mc:1,pc:"S",pa:"S",pp:"S",th:"Nickel-superalloys small-cap with power-gen + aerospace exposure.",p:75,cur:"USD",rt:[2,5,10,80,140],pe:18,pet:22,evs:1.5,evb:9},

  // FAB AUTOMATION
  {t:"6383.JP",n:"Daifuku",x:"TSE",l:"fab_automation",tr:2,r:"JP",mc:2675.8,pc:"R",pa:"A",pp:"S",th:"Fab automation (AMHS) -- every new TSMC/Samsung/Intel fab buys these. Picks-and-shovels on every buildout; the multiple still reflects the warehouse-automation base business.",p:7277.0,cur:"JPY",rt:[6.7,30.8,102.2,150.3,137.8],pe:25,pet:30,evs:2,evb:14},
  {t:"6323.JP",n:"Rorze",x:"TSE",l:"fab_automation",tr:2,r:"JP",mc:870.6,pc:"A",pa:"A",pp:"S",th:"Wafer-transport robotics -- a Japanese small/mid-cap with pure semi-fab-capex exposure.",p:5020.0,cur:"JPY",rt:[39.5,81.1,172.1,319.6,413.4],pe:18,pet:24,evs:3,evb:12},

  // POLYSILICON
  {t:"WCH.DE",n:"Wacker Chemie",x:"XETRA",l:"polysilicon",tr:2,r:"DE",mc:5.0,pc:"S",pa:"S",pp:"S",th:"Polysilicon for solar + semi; solar oversupply weighs on the stock, with semi-grade poly the smaller, premium leg.",p:99.75,cur:"EUR",rt:[-1.9,30.2,63.4,-11.2,-4.8],pe:15,pet:null,evs:0.8,evb:6},
  {t:"010060.KS",n:"OCI Holdings",x:"KRX",l:"polysilicon",tr:2,r:"KR",mc:4597.7,pc:"S",pa:"S",pp:"S",th:"Korean polysilicon, solar-weighted; semi exposure exists but is a minority.",p:247000.0,cur:"KRW",rt:[-7.6,26.4,260.3,173.3,179.8],pe:8,pet:12,evs:0.6,evb:5},

  // STRATEGIC METALS & RARE EARTHS
  {t:"MP",n:"MP Materials",x:"NYSE",l:"raw_metals",tr:3,r:"US",mc:11.0,pc:"R",pa:"A",pp:"G",th:"Mountain Pass mine + magnet facility ramping -- direct NdFeB exposure for every motor including humanoids. A US strategic asset with government/Apple backing behind it.",p:61.81,cur:"USD",rt:[-4.1,16.0,69.1,188.2,82.1],pe:null,pet:null,evs:8,evb:35},
  {t:"LYC.AX",n:"Lynas Rare Earths",x:"ASX",l:"raw_metals",tr:3,r:"AU",mc:18.7,pc:"R",pa:"A",pp:"G",th:"Largest non-China rare-earth producer with Texas refining capacity expanding; physical-AI magnet demand is a structural tailwind.",p:18.62,cur:"AUD",rt:[-1.3,-4.8,103.9,160.4,240.4],pe:35,pet:55,evs:8,evb:18},
  {t:"FCX",n:"Freeport-McMoRan",x:"NYSE",l:"raw_metals",tr:3,r:"US",mc:99.0,pc:"A",pa:"A",pp:"A",th:"Largest US copper miner -- copper is the multi-tailwind AI/electrification metal. Macro-sensitive but structurally short supply.",p:68.83,cur:"USD",rt:[11.0,22.1,70.1,86.7,98.3],pe:18,pet:22,evs:3,evb:9},
  {t:"SCCO",n:"Southern Copper",x:"NYSE",l:"raw_metals",tr:3,r:"US",mc:158.2,pc:"A",pa:"A",pp:"A",th:"Pure-play copper (Mexico/Peru); a higher-multiple, premium-quality peer to Freeport.",p:189.61,cur:"USD",rt:[5.5,20.4,112.8,207.1,291.4],pe:22,pet:26,evs:9,evb:14},
  {t:"AII.TO",n:"Almonty Industries",x:"TSX",l:"raw_metals",tr:3,r:"CA",mc:7.6,pc:"R",pa:"A",pp:"G",th:"Western tungsten -- the Sangdong mine in Korea ramping. China dominates tungsten, so ex-China supply carries a real premium. Tiny, illiquid, very high optionality.",p:26.96,cur:"CAD",rt:[4.5,32.9,459.9,2998.9,1490.6],pe:null,pet:null,evs:10,evb:null},
  {t:"GLEN.L",n:"Glencore",x:"LSE",l:"raw_metals",tr:3,r:"CH",mc:6547.7,pc:"A",pa:"A",pp:"A",th:"Cobalt + copper + nickel + a trading franchise -- a diversified miner with multi-bottleneck exposure to the buildout.",p:558.9,cur:"GBp",rt:[-1.8,5.9,95.8,29.3,80.7],pe:14,pet:18,evs:0.4,evb:6},

  // HIGH-PURITY QUARTZ
  {t:"SIBELCO",n:"Sibelco",x:"-",l:"quartz",tr:3,r:"BE",mc:0,pc:"G",pa:"G",pp:"G",th:"PRIVATE. Spruce Pine quartz quasi-monopoly -- the bottleneck most people do not know about. No clean public access.",p:null,cur:null,rt:[null,null,null,null,null],pe:null,pet:null,evs:null,evb:null},
  {t:"TQC",n:"The Quartz Corp",x:"-",l:"quartz",tr:3,r:"NO",mc:0,pc:"G",pa:"G",pp:"G",th:"PRIVATE (Norwegian Crystallines). The other Spruce Pine major; inaccessible publicly.",p:null,cur:null,rt:[null,null,null,null,null],pe:null,pet:null,evs:null,evb:null},

  // POWER MANAGEMENT SEMIS (agentic)
  {t:"VICR",n:"Vicor",x:"NASDAQ",l:"power_semi",tr:2,r:"US",mc:16.3,pc:"R",pa:"G",pp:"S",th:"High-density factorized power modules architected for AI server racks -- the most direct public AI rack power-density play. Small-cap and volatile.",p:356.54,cur:"USD",rt:[33.0,97.5,713.5,571.8,271.4],pe:35,pet:null,evs:5,evb:24},
  {t:"MPWR",n:"Monolithic Power Systems",x:"NASDAQ",l:"power_semi",tr:2,r:"US",mc:74.9,pc:"R",pa:"R",pp:"A",th:"PMICs for AI servers; the NVDA-share-loss rumor reset created the opportunity. Triple exposure across server, EV and robotics power.",p:1524.94,cur:"USD",rt:[-4.1,38.7,121.8,208.3,351.8],pe:38,pet:44,evs:18,evb:35},
  {t:"IFX.DE",n:"Infineon Technologies",x:"XETRA",l:"power_semi",tr:2,r:"DE",mc:111.7,pc:"A",pa:"G",pp:"G",th:"European power-semi leader (SiC/GaN/motor control), power >50% of revenue and ~40% AI-server-power share -- a key beneficiary of the AI server-power buildout (Bernstein lifted its target on the power-demand-outstripping-supply thesis) plus a CPU-power second engine and auto recovery. Auto-cycle drag compressed the multiple; catalysts are real.",p:85.94,cur:"EUR",rt:[17.1,124.3,150.3,147.4,177.9],pe:18,pet:22,evs:3,evb:9},
  {t:"STM",n:"STMicroelectronics",x:"NYSE",l:"power_semi",tr:2,r:"FR",mc:70.5,pc:"S",pa:"G",pp:"G",th:"Triple-bottleneck name -- MEMS for robots + power semis + SiC. Beaten down on the auto cycle; physical-AI optionality is not in the low multiple.",p:79.35,cur:"USD",rt:[18.7,148.4,176.1,76.0,129.1],pe:14,pet:18,evs:1.5,evb:6},
  {t:"ON",n:"Onsemi",x:"NASDAQ",l:"power_semi",tr:2,r:"US",mc:50.7,pc:"S",pa:"A",pp:"A",th:"SiC power leader, but auto-weighted weakness plus SiC pricing pressure (Wolfspeed bankruptcy + Chinese oversupply) and Tesla concentration weigh. Prefer TXN/ADI for clean cohort exposure.",p:130.46,cur:"USD",rt:[12.3,109.4,145.5,49.2,253.8],pe:15,pet:19,evs:4,evb:10},
  {t:"TXN",n:"Texas Instruments",x:"NASDAQ",l:"power_semi",tr:2,r:"US",mc:299.4,pc:"S",pa:"A",pp:"A",th:"Analog/PMIC megacap with a 300mm cost moat and best-in-class capital allocation -- the quality non-AI compounder and portfolio ballast. +80% YTD means the cycle-recovery entry is partly spent.",p:328.95,cur:"USD",rt:[6.4,69.9,67.9,114.2,103.8],pe:30,pet:36,evs:9,evb:18},
  {t:"ADI",n:"Analog Devices",x:"NASDAQ",l:"power_semi",tr:2,r:"US",mc:214.1,pc:"S",pa:"A",pp:"A",th:"High-end analog/sensing/PMIC; industrial-cycle recovery + AI server power. A quality compounder at a premium multiple.",p:439.61,cur:"USD",rt:[11.0,37.0,92.9,148.2,192.4],pe:28,pet:34,evs:11,evb:20},
  {t:"POWI",n:"Power Integrations",x:"NASDAQ",l:"power_semi",tr:2,r:"US",mc:5.0,pc:"S",pa:"A",pp:"A",th:"Niche power conversion with GaN exposure; smaller and cycle-sensitive.",p:89.51,cur:"USD",rt:[26.7,76.6,66.0,7.5,19.8],pe:22,pet:30,evs:7,evb:18},
  {t:"WOLF",n:"Wolfspeed",x:"NYSE",l:"power_semi",tr:2,r:"US",mc:2.8,pc:"S",pa:"S",pp:"A",th:"SiC pure-play, deeply troubled and through bankruptcy restructuring; the Mohawk Valley ramp has been painful. Equity is largely a stub/option on an execution turn.",p:53.78,cur:"USD",rt:[-23.1,222.6,143.3,143.3,143.3],pe:null,pet:null,evs:3,evb:null},

  // DPUs & MEMORY INTERFACE (agentic)
  {t:"RMBS",n:"Rambus",x:"NASDAQ",l:"dpu_interface",tr:2,r:"US",mc:14.7,pc:"R",pa:"R",pp:"S",th:"Memory-interface IP royalties -- a direct DDR5/HBM bit-rate beneficiary -- plus a growing CXL controller business. The royalty model is under-appreciated.",p:136.23,cur:"USD",rt:[-4.7,47.0,127.0,129.8,490.3],pe:30,pet:38,evs:18,evb:25},
  {t:"MCHP",n:"Microchip Technology",x:"NASDAQ",l:"dpu_interface",tr:2,r:"US",mc:55.1,pc:"S",pa:"A",pp:"A",th:"Embedded controllers + CXL + MCUs; auto/industrial cycle drag is bottoming. Recovery + agentic interconnect is the dual catalyst.",p:101.73,cur:"USD",rt:[8.9,55.8,52.4,33.7,54.5],pe:18,pet:25,evs:7,evb:16},
  {t:"SMTC",n:"Semtech",x:"NASDAQ",l:"dpu_interface",tr:2,r:"US",mc:15.8,pc:"R",pa:"A",pp:"S",th:"Copper PHY for AI clusters post the Sierra Wireless reset -- a high-leverage AI-networking small-cap.",p:169.2,cur:"USD",rt:[7.9,117.1,312.1,601.5,162.7],pe:18,pet:35,evs:4,evb:14},

  // SERVER ODMs
  {t:"SMCI",n:"Super Micro Computer",x:"NASDAQ",l:"server_odm",tr:1,r:"US",mc:22.7,pc:"G",pa:"A",pp:"S",th:"AI server pure-play with a lingering audit/governance overhang; multiple compressed from the peak. Speculative recovery layered on structural AI server demand.",p:35.1,cur:"USD",rt:[-1.3,57.9,-14.1,62.5,922.3],pe:14,pet:18,evs:1,evb:9},
  {t:"2317.TW",n:"Hon Hai Precision",x:"TWSE",l:"server_odm",tr:1,r:"TW",mc:3759.5,pc:"G",pa:"A",pp:"S",th:"Foxconn -- AI server assembly + iPhone + EV, with the AI server segment growing fastest. Diversified Taiwanese giant, cheap.",p:268.5,cur:"TWD",rt:[9.6,32.3,78.4,165.9,200.7],pe:14,pet:16,evs:0.3,evb:7},
  {t:"2382.TW",n:"Quanta Computer",x:"TWSE",l:"server_odm",tr:1,r:"TW",mc:1464.7,pc:"G",pa:"G",pp:"S",th:"AI server ODM and key NVDA partner at a Taiwanese discount; long-dated agentic capex cycle. Cheaper on P/E than SMCI.",p:380.0,cur:"TWD",rt:[29.7,32.6,39.2,171.2,482.6],pe:14,pet:18,evs:1,evb:11},
  {t:"6669.TW",n:"Wiwynn",x:"TWSE",l:"server_odm",tr:1,r:"TW",mc:902.3,pc:"A",pa:"G",pp:"S",th:"Hyperscaler ODM, a purer play than Quanta; AI/cloud server tailwind. Multi-bagged since the Wistron spin.",p:4855.0,cur:"TWD",rt:[4.9,34.8,106.4,341.9,526.0],pe:18,pet:22,evs:1.5,evb:13},
  {t:"DELL",n:"Dell Technologies",x:"NYSE",l:"server_odm",tr:1,r:"US",mc:271.7,pc:"A",pa:"A",pp:"S",th:"AI server business growing fast off a PC base; mixed quality but the agentic capex cycle is real.",p:420.52,cur:"USD",rt:[42.5,138.4,261.7,772.0,819.0],pe:14,pet:16,evs:1,evb:10},

  // EDGE / ON-DEVICE AI
  {t:"QCOM",n:"Qualcomm",x:"NASDAQ",l:"edge_ai",tr:1,r:"US",mc:239.4,pc:"S",pa:"G",pp:"G",th:"Mobile AI + PC + auto + IoT + robotics (Snapdragon Ride) at a deep discount to the AI peer group. A multi-vertical edge-inference play.",p:227.11,cur:"USD",rt:[-4.3,77.2,51.4,113.7,86.7],pe:14,pet:17,evs:4,evb:11},
  {t:"AAPL",n:"Apple",x:"NASDAQ",l:"edge_ai",tr:1,r:"US",mc:4414.1,pc:"S",pa:"A",pp:"A",th:"Vertical on-device AI with Vision Pro physical-AI optionality; multiple full and AI-feature execution the swing factor.",p:300.54,cur:"USD",rt:[-2.7,19.5,49.7,63.2,130.6],pe:30,pet:34,evs:8,evb:24},
  {t:"2454.TW",n:"MediaTek",x:"TWSE",l:"edge_ai",tr:1,r:"TW",mc:7126.6,pc:"S",pa:"A",pp:"A",th:"Android-side AI SoCs with an NVDA AI-PC partnership opening optionality; trades at a Taiwanese discount.",p:4465.0,cur:"TWD",rt:[39.1,158.2,255.1,589.4,585.4],pe:18,pet:22,evs:4,evb:14},

  // === DATACENTER PHYSICAL STACK ===
  // DC OPERATORS
  {t:"DLR",n:"Digital Realty Trust",x:"NYSE",l:"dc_operators",tr:1,r:"US",mc:68.3,pc:"A",pa:"A",pp:"S",th:"Largest DC REIT with AI capacity in demand; the REIT structure caps upside but offers a yield + growth combination.",p:194.45,cur:"USD",rt:[1.9,12.0,12.8,104.9,51.8],pe:null,pet:null,evs:14,evb:24},
  {t:"EQIX",n:"Equinix",x:"NASDAQ",l:"dc_operators",tr:1,r:"US",mc:109.6,pc:"A",pa:"A",pp:"S",th:"Premium DC REIT with an interconnection moat; slower AI ramp but high quality.",p:1111.6,cur:"USD",rt:[2.9,15.8,27.7,58.7,52.6],pe:null,pet:null,evs:13,evb:24},
  {t:"IRM",n:"Iron Mountain",x:"NYSE",l:"dc_operators",tr:1,r:"US",mc:39.4,pc:"A",pa:"A",pp:"S",th:"Storage REIT pivoting to data centers -- less pure but cheaper and growing.",p:132.46,cur:"USD",rt:[5.5,32.4,32.9,170.8,270.0],pe:null,pet:null,evs:6,evb:18},

  // POWER GENERATION
  {t:"CEG",n:"Constellation Energy",x:"NASDAQ",l:"power_gen",tr:1,r:"US",mc:97.5,pc:"G",pa:"A",pp:"S",th:"Largest US nuclear fleet; the Microsoft Three Mile Island restart was a landmark and the AI-driven PPA re-rate has largely happened.",p:273.1,cur:"USD",rt:[-7.1,-7.2,-12.9,208.5,574.5],pe:30,pet:35,evs:6,evb:14},
  {t:"VST",n:"Vistra Corp",x:"NYSE",l:"power_gen",tr:1,r:"US",mc:56.3,pc:"G",pa:"A",pp:"S",th:"Gas + nuclear merchant power, multi-bagged on the AI-demand thesis. Priced in but durable.",p:166.95,cur:"USD",rt:[6.8,9.3,-10.2,584.5,930.4],pe:22,pet:30,evs:3,evb:10},
  {t:"TLN",n:"Talen Energy",x:"NASDAQ",l:"power_gen",tr:1,r:"US",mc:20.7,pc:"A",pa:"A",pp:"S",th:"Susquehanna nuclear powering AWS -- a pure AI-power thesis that has run hard.",p:433.8,cur:"USD",rt:[16.5,37.4,48.8,833.9,832.9],pe:25,pet:35,evs:5,evb:13},
  {t:"NEE",n:"NextEra Energy",x:"NYSE",l:"power_gen",tr:1,r:"US",mc:181.3,pc:"A",pa:"A",pp:"S",th:"Largest US renewable developer + Florida utility; AI demand is a growth lever on top of regulated stability.",p:86.93,cur:"USD",rt:[-1.1,-4.4,26.5,28.1,35.2],pe:22,pet:25,evs:6,evb:14},
  {t:"D",n:"Dominion Energy",x:"NYSE",l:"power_gen",tr:1,r:"US",mc:60.6,pc:"G",pa:"A",pp:"S",th:"Virginia utility at the centre of data-center alley -- the largest US data-center load growth. Regulated and slower-moving.",p:68.93,cur:"USD",rt:[2.9,15.5,28.8,53.7,15.6],pe:18,pet:20,evs:4,evb:11},

  // SMR / NEXT-GEN NUCLEAR
  {t:"BWXT",n:"BWX Technologies",x:"NYSE",l:"smr",tr:2,r:"US",mc:19.5,pc:"R",pa:"A",pp:"S",th:"Naval nuclear + SMR fuel fabrication -- a defense base with SMR optionality. Quality compounder.",p:212.9,cur:"USD",rt:[4.9,4.1,50.7,223.2,283.0],pe:30,pet:36,evs:4,evb:18},
  {t:"SMR",n:"NuScale Power",x:"NYSE",l:"smr",tr:2,r:"US",mc:4.1,pc:"A",pa:"A",pp:"S",th:"NRC-certified SMR design; speculative with no near-term cash. Long-cycle optionality on hyperscaler nuclear.",p:11.73,cur:"USD",rt:[2.9,2.7,-67.8,61.4,16.7],pe:null,pet:null,evs:null,evb:null},
  {t:"OKLO",n:"Oklo",x:"NYSE",l:"smr",tr:2,r:"US",mc:10.1,pc:"A",pa:"A",pp:"S",th:"Altman-backed micro-reactor -- pure speculation on hyperscaler PPA optionality.",p:58.28,cur:"USD",rt:[-11.5,6.0,5.8,449.9,484.0],pe:null,pet:null,evs:null,evb:null},
  {t:"NNE",n:"Nano Nuclear Energy",x:"NASDAQ",l:"smr",tr:2,r:"US",mc:1.4,pc:"A",pa:"A",pp:"S",th:"Micro-reactor startup; highly speculative.",p:26.48,cur:"USD",rt:[-0.9,22.5,-25.6,410.2,410.2],pe:null,pet:null,evs:null,evb:null},

  // NUCLEAR FUEL
  {t:"CCJ",n:"Cameco",x:"NYSE",l:"nuclear_fuel",tr:1,r:"CA",mc:46.9,pc:"R",pa:"A",pp:"S",th:"Largest Western uranium miner + a Westinghouse stake; the nuclear-renaissance thesis is well-priced.",p:107.61,cur:"USD",rt:[2.7,-0.4,54.6,262.0,453.0],pe:35,pet:55,evs:8,evb:25},
  {t:"KAP.L",n:"Kazatomprom",x:"LSE",l:"nuclear_fuel",tr:1,r:"KZ",mc:7.6,pc:"A",pa:"A",pp:"S",th:"World's largest uranium producer with Kazakhstan exposure; cheaper than Cameco.",p:29.4,cur:"USD",rt:[3.7,-4.6,71.3,216.0,231.4],pe:14,pet:16,evs:6,evb:9},
  {t:"LEU",n:"Centrus Energy",x:"AMEX",l:"nuclear_fuel",tr:2,r:"US",mc:3.5,pc:"R",pa:"G",pp:"S",th:"The only US HALEU enrichment capability -- a critical path for SMR fuel. Tiny float, monopoly-like position for next-gen reactor fuel.",p:179.76,cur:"USD",rt:[0.2,-8.2,-6.5,451.9,554.6],pe:25,pet:35,evs:4,evb:18},
  {t:"UUUU",n:"Energy Fuels",x:"AMEX",l:"nuclear_fuel",tr:2,r:"US",mc:4.1,pc:"R",pa:"A",pp:"A",th:"Uranium + rare earths from Utah operations -- dual exposure, speculative.",p:16.35,cur:"USD",rt:[-9.4,-9.5,198.4,171.1,161.6],pe:null,pet:null,evs:5,evb:null},

  // TURBINES & BACKUP POWER
  {t:"GEV",n:"GE Vernova",x:"NYSE",l:"turbines",tr:1,r:"US",mc:301.7,pc:"R",pa:"A",pp:"S",th:"Gas turbines + grid + wind with an order book to 2028+; gas-turbine slot scarcity is the moat. Has re-rated significantly post-spin.",p:1122.82,cur:"USD",rt:[8.1,23.5,125.2,759.1,759.1],pe:42,pet:55,evs:2.5,evb:30},
  {t:"ENR.DE",n:"Siemens Energy",x:"XETRA",l:"turbines",tr:1,r:"DE",mc:143.9,pc:"R",pa:"A",pp:"S",th:"Turbines + grid + wind; the Siemens Gamesa drag is resolving. A comeback story, cheaper than GE Vernova.",p:169.14,cur:"EUR",rt:[-3.6,11.6,94.5,1059.5,585.7],pe:22,pet:38,evs:0.8,evb:18},
  {t:"7011.JP",n:"Mitsubishi Heavy",x:"TSE",l:"turbines",tr:1,r:"JP",mc:13135.1,pc:"A",pa:"A",pp:"S",th:"Gas turbines + defense + nuclear forgings (majority owner of Japan Steel Works) -- a multi-thematic Japanese conglomerate.",p:3909.0,cur:"JPY",rt:[-2.7,-13.0,11.3,493.2,1176.6],pe:22,pet:28,evs:1.5,evb:14},
  {t:"CMI",n:"Cummins",x:"NYSE",l:"turbines",tr:1,r:"US",mc:100.3,pc:"A",pa:"A",pp:"S",th:"Backup gensets for data centers + engines; steady industrial with an AI-capex tailwind.",p:726.92,cur:"USD",rt:[13.7,31.4,133.5,234.1,243.4],pe:18,pet:22,evs:2,evb:14},
  {t:"CAT",n:"Caterpillar",x:"NYSE",l:"turbines",tr:1,r:"US",mc:468.3,pc:"R",pa:"A",pp:"S",th:"Heavy equipment + backup power for data centers; diversified industrial exposure to the buildout.",p:1016.72,cur:"USD",rt:[15.6,42.1,180.6,353.7,420.1],pe:18,pet:20,evs:2.5,evb:14},
  {t:"GNRC",n:"Generac",x:"NYSE",l:"turbines",tr:1,r:"US",mc:17.2,pc:"A",pa:"A",pp:"S",th:"Generator leader -- residential drag offset by a commercial/data-center tailwind.",p:291.58,cur:"USD",rt:[7.9,39.4,118.4,125.9,-28.2],pe:18,pet:22,evs:2.5,evb:14},

  // TURBINE SUPERALLOYS (T3)
  {t:"HWM",n:"Howmet Aerospace",x:"NYSE",l:"turbine_alloys",tr:3,r:"US",mc:111.6,pc:"R",pa:"S",pp:"S",th:"Single-crystal turbine-blade casting near-monopoly with a stretched order book. Has re-rated significantly on the aero + power-gen cycle.",p:278.82,cur:"USD",rt:[8.7,16.5,59.1,506.7,736.8],pe:42,pet:48,evs:8,evb:25},

  // NUCLEAR FORGINGS (T3)
  {t:"5631.JP",n:"Japan Steel Works",x:"TSE",l:"nuclear_forgings",tr:3,r:"JP",mc:600.9,pc:"G",pa:"A",pp:"S",th:"Ultra-large forgings for nuclear reactor pressure vessels -- a near-monopoly with Doosan. Unloved Japanese small/mid-cap with a multi-cycle nuclear tailwind.",p:8163.0,cur:"JPY",rt:[-2.4,-17.0,-1.8,178.7,198.0],pe:14,pet:18,evs:1.2,evb:9},
  {t:"034020.KS",n:"Doosan Enerbility",x:"KRX",l:"nuclear_forgings",tr:3,r:"KR",mc:60206.3,pc:"R",pa:"A",pp:"S",th:"Korean reactor vessels + gas turbines -- a dual-bottleneck Korean-discount name with SMR-forging optionality.",p:94200.0,cur:"KRW",rt:[-3.4,-10.7,60.5,408.0,281.3],pe:18,pet:24,evs:1.5,evb:11},

  // CENTRIFUGE CARBON FIBER (T3)
  {t:"3402.JP",n:"Toray Industries",x:"TSE",l:"centrifuge_cf",tr:3,r:"JP",mc:1707.3,pc:"G",pa:"A",pp:"G",th:"World's largest carbon-fiber producer -- enrichment centrifuges + aerospace + robotics structural materials. Multi-thematic, beaten on the chemicals cycle.",p:1171.5,cur:"JPY",rt:[7.7,11.5,22.2,59.8,70.4],pe:18,pet:22,evs:0.8,evb:8},
  {t:"3401.JP",n:"Teijin",x:"TSE",l:"centrifuge_cf",tr:3,r:"JP",mc:310.6,pc:"G",pa:"A",pp:"A",th:"#2 carbon fiber + aramid + plastics; smaller and cheaper than Toray.",p:1610.0,cur:"JPY",rt:[-0.5,7.2,43.4,25.9,7.7],pe:14,pet:18,evs:0.5,evb:7},
  {t:"HXL",n:"Hexcel",x:"NYSE",l:"centrifuge_cf",tr:3,r:"US",mc:7.5,pc:"A",pa:"S",pp:"A",th:"US carbon fiber on an aerospace recovery with a robotics adjacency.",p:98.93,cur:"USD",rt:[14.8,22.5,81.7,42.0,63.4],pe:30,pet:38,evs:3,evb:18},

  // TRANSFORMERS & SWITCHGEAR
  {t:"ETN",n:"Eaton Corporation",x:"NYSE",l:"transformers",tr:1,r:"IE",mc:167.9,pc:"A",pa:"A",pp:"S",th:"Electrical-equipment leader with strong AI/DC capex pull; a re-rated quality compounder.",p:432.43,cur:"USD",rt:[10.5,15.9,31.4,131.2,224.3],pe:32,pet:36,evs:5,evb:22},
  {t:"SU.PA",n:"Schneider Electric",x:"EPA",l:"transformers",tr:1,r:"FR",mc:164.6,pc:"G",pa:"A",pp:"S",th:"Power management + automation with a DC-capex tailwind; European discount versus Eaton.",p:292.75,cur:"EUR",rt:[8.8,23.0,39.7,94.3,138.5],pe:28,pet:32,evs:4,evb:18},
  {t:"ABBN.SW",n:"ABB",x:"SIX",l:"transformers",tr:1,r:"CH",mc:160.7,pc:"A",pa:"A",pp:"A",th:"Electrification + robotics -- a triple-tailwind name across DC power, robotics and EV.",p:88.56,cur:"CHF",rt:[5.7,35.3,94.9,172.7,232.8],pe:25,pet:28,evs:3,evb:16},
  {t:"267260.KS",n:"Hyundai Electric",x:"KRX",l:"transformers",tr:1,r:"KR",mc:37180.5,pc:"R",pa:"A",pp:"S",th:"Korean transformer maker with a massive backlog from US utility orders; Korean discount despite multi-year visibility. Underappreciated.",p:1033000.0,cur:"KRW",rt:[1.1,12.5,130.1,1845.7,5421.9],pe:18,pet:24,evs:2,evb:14},
  {t:"HPS-A.TO",n:"Hammond Power Solutions",x:"TSX",l:"transformers",tr:1,r:"CA",mc:4.1,pc:"R",pa:"A",pp:"S",th:"Canadian transformer maker -- small, illiquid, with direct grid-buildout exposure and less coverage than US peers.",p:347.7,cur:"CAD",rt:[16.1,76.5,205.0,626.7,3576.5],pe:18,pet:22,evs:2,evb:11},
  {t:"NVT",n:"nVent Electric",x:"NYSE",l:"transformers",tr:1,r:"US",mc:29.0,pc:"R",pa:"A",pp:"S",th:"Electrical enclosures + thermal + connections -- a less-covered mid-cap DC-capex play.",p:179.62,cur:"USD",rt:[9.1,43.2,155.9,284.9,526.7],pe:20,pet:24,evs:3,evb:14},
  {t:"HUBB",n:"Hubbell",x:"NYSE",l:"transformers",tr:1,r:"US",mc:28.2,pc:"G",pa:"A",pp:"S",th:"Grid components + electrical products; a quality industrial with a grid-investment tailwind.",p:534.15,cur:"USD",rt:[12.8,6.0,37.0,75.1,216.2],pe:25,pet:28,evs:5,evb:16},

  // GOES STEEL (T3) — the real choke point
  {t:"CLF",n:"Cleveland-Cliffs",x:"NYSE",l:"goes_steel",tr:3,r:"US",mc:6.9,pc:"A",pa:"G",pp:"S",th:"The only US producer of grain-oriented electrical steel (GOES) -- strategic for every Made-in-America transformer. Cyclical steel exposure but a unique asset; asymmetric upside if the US grid buildout accelerates.",p:12.06,cur:"USD",rt:[7.4,45.1,74.3,-23.8,-43.0],pe:14,pet:null,evs:0.6,evb:7},
  {t:"5401.JP",n:"Nippon Steel",x:"TSE",l:"goes_steel",tr:3,r:"JP",mc:2938.7,pc:"G",pa:"A",pp:"S",th:"Global GOES leader; the US Steel deal saga is resolved but overhang lingers. Japanese discount.",p:562.3,cur:"JPY",rt:[3.5,-2.3,14.1,19.9,118.1],pe:9,pet:11,evs:0.5,evb:6},
  {t:"5411.JP",n:"JFE Holdings",x:"TSE",l:"goes_steel",tr:3,r:"JP",mc:1022.3,pc:"G",pa:"A",pp:"S",th:"#2 Japanese steel + GOES -- cheaper than Nippon Steel, a cyclical play.",p:1607.0,cur:"JPY",rt:[-1.4,-11.3,0.7,-7.1,65.6],pe:9,pet:12,evs:0.4,evb:6},
  {t:"005490.KS",n:"POSCO",x:"KRX",l:"goes_steel",tr:3,r:"KR",mc:26202.6,pc:"G",pa:"A",pp:"S",th:"Korean steel giant + GOES with battery-materials optionality.",p:346500.0,cur:"KRW",rt:[-14.1,4.3,40.9,0.3,25.2],pe:8,pet:12,evs:0.6,evb:6},

  // GRID EPC
  {t:"PWR",n:"Quanta Services",x:"NYSE",l:"grid_epc",tr:1,r:"US",mc:108.1,pc:"R",pa:"A",pp:"S",th:"Largest US grid construction with a multi-year backlog; the premium valuation reflects a monopoly-like position.",p:720.43,cur:"USD",rt:[-0.4,24.6,97.2,287.6,708.9],pe:35,pet:42,evs:2,evb:24},
  {t:"MYRG",n:"MYR Group",x:"NASDAQ",l:"grid_epc",tr:1,r:"US",mc:7.3,pc:"A",pa:"A",pp:"S",th:"Smaller grid EPC recovering from execution stumbles -- a turnaround play.",p:468.43,cur:"USD",rt:[4.8,64.9,170.3,252.2,448.2],pe:18,pet:25,evs:0.6,evb:11},
  {t:"MTZ",n:"MasTec",x:"NYSE",l:"grid_epc",tr:1,r:"US",mc:31.2,pc:"R",pa:"A",pp:"S",th:"Diversified infrastructure (grid, pipeline, telecom) with DC-capex pull.",p:394.42,cur:"USD",rt:[3.2,22.2,137.1,256.8,281.6],pe:22,pet:30,evs:0.9,evb:13},
  {t:"EME",n:"EMCOR Group",x:"NYSE",l:"grid_epc",tr:1,r:"US",mc:37.5,pc:"A",pa:"A",pp:"S",th:"Mechanical/electrical contracting -- a DC-build leader that has run hard on the AI thesis.",p:843.02,cur:"USD",rt:[-0.7,10.8,70.8,383.9,603.2],pe:24,pet:28,evs:1.5,evb:16},
  {t:"FIX",n:"Comfort Systems USA",x:"NYSE",l:"grid_epc",tr:1,r:"US",mc:70.6,pc:"R",pa:"A",pp:"S",th:"HVAC/mechanical contracting with a pure-ish DC tailwind; premium multiple after a very large run.",p:2005.85,cur:"USD",rt:[9.7,37.3,299.7,1162.2,2503.2],pe:30,pet:36,evs:2,evb:22},

  // COOLING
  {t:"VRT",n:"Vertiv Holdings",x:"NYSE",l:"cooling",tr:1,r:"US",mc:132.9,pc:"R",pa:"A",pp:"S",th:"Liquid cooling + power for AI racks -- the liquid-cooling bellwether, multi-bagged and re-rated significantly.",p:345.98,cur:"USD",rt:[5.7,27.7,197.2,1368.8,1188.5],pe:42,pet:55,evs:6,evb:32},
  {t:"MOD",n:"Modine Manufacturing",x:"NYSE",l:"cooling",tr:1,r:"US",mc:15.1,pc:"R",pa:"A",pp:"S",th:"Air-to-liquid HVAC for data centers; multi-bagged, less liquid-cooling-pure than Vertiv.",p:286.14,cur:"USD",rt:[9.8,25.2,194.5,806.1,1664.1],pe:25,pet:32,evs:1.5,evb:18},
  {t:"MTRS.ST",n:"Munters Group",x:"STO",l:"cooling",tr:1,r:"SE",mc:32.5,pc:"A",pa:"A",pp:"S",th:"Swedish data-center + battery cooling -- premium liquid-cooling exposure at a discount, less covered than Vertiv/Modine.",p:178.1,cur:"SEK",rt:[-13.0,7.3,41.7,51.5,149.3],pe:25,pet:30,evs:3,evb:16},
  {t:"TT",n:"Trane Technologies",x:"NYSE",l:"cooling",tr:1,r:"US",mc:107.6,pc:"A",pa:"A",pp:"S",th:"HVAC megacap with a DC adjacency; a quality compounder at a premium multiple.",p:486.54,cur:"USD",rt:[8.1,13.4,14.8,169.0,187.8],pe:32,pet:36,evs:5,evb:24},
  {t:"CARR",n:"Carrier Global",x:"NYSE",l:"cooling",tr:1,r:"US",mc:59.9,pc:"G",pa:"A",pp:"S",th:"HVAC, less DC-pure than Trane and at a lower multiple.",p:72.11,cur:"USD",rt:[14.2,23.5,1.9,55.7,67.3],pe:22,pet:25,evs:3,evb:18},
  {t:"JCI",n:"Johnson Controls",x:"NYSE",l:"cooling",tr:1,r:"US",mc:89.2,pc:"A",pa:"A",pp:"S",th:"HVAC + building tech with a DC adjacency.",p:146.26,cur:"USD",rt:[6.0,7.5,42.4,136.2,141.6],pe:22,pet:25,evs:2,evb:16},

  // COOLING INPUTS (T3)
  {t:"MLI",n:"Mueller Industries",x:"NYSE",l:"cooling_supply",tr:3,r:"US",mc:15.3,pc:"A",pa:"A",pp:"S",th:"Copper tube/pipe leader with direct cooling-buildout exposure; smaller and under-covered, the AI/DC tailwind not yet in the multiple.",p:138.56,cur:"USD",rt:[4.1,25.0,81.9,243.5,588.6],pe:14,pet:16,evs:1.5,evb:7},
  {t:"6367.JP",n:"Daikin Industries",x:"TSE",l:"cooling_supply",tr:3,r:"JP",mc:6653.6,pc:"A",pa:"A",pp:"S",th:"HVAC + refrigerants global leader with a DC adjacency and immersion-cooling-fluids optionality.",p:23905.0,cur:"JPY",rt:[1.2,29.4,51.6,-14.6,20.3],pe:22,pet:25,evs:2,evb:13},
  {t:"CC",n:"Chemours",x:"NYSE",l:"cooling_supply",tr:3,r:"US",mc:3.2,pc:"A",pa:"A",pp:"S",th:"Specialty refrigerants + fluoropolymers with immersion-cooling exposure; a litigation overhang caps the multiple with re-rate optionality if cleared.",p:21.28,cur:"USD",rt:[-0.4,4.9,105.2,-29.2,-26.7],pe:8,pet:14,evs:1,evb:7},

  // CABLES & FIBER
  {t:"GLW",n:"Corning",x:"NYSE",l:"cables",tr:2,r:"US",mc:169.3,pc:"R",pa:"A",pp:"S",th:"ULE glass for EUV masks (it supplies Hoya) + fiber-optic cable + display glass -- triple-thematic, with the fiber business AI-pulled.",p:196.67,cur:"USD",rt:[1.5,38.7,283.8,522.6,447.7],pe:22,pet:28,evs:3,evb:14},
  {t:"PRY.MI",n:"Prysmian",x:"MIL",l:"cables",tr:1,r:"IT",mc:45.2,pc:"A",pa:"A",pp:"S",th:"World's largest cable maker -- grid + DC + EV. Italian discount.",p:154.7,cur:"EUR",rt:[3.3,64.4,180.5,358.7,460.6],pe:20,pet:24,evs:1,evb:13},
  {t:"NEX.PA",n:"Nexans",x:"EPA",l:"cables",tr:1,r:"FR",mc:7.0,pc:"G",pa:"A",pp:"S",th:"#2 European cable, submarine + grid; cheaper than Prysmian.",p:159.0,cur:"EUR",rt:[0.3,40.1,69.5,128.3,146.3],pe:18,pet:22,evs:0.6,evb:11},
  {t:"ATKR",n:"Atkore",x:"NYSE",l:"cables",tr:1,r:"US",mc:2.8,pc:"G",pa:"A",pp:"S",th:"Electrical conduit + cable management; construction-cycle drag offset by a real DC tailwind.",p:81.74,cur:"USD",rt:[-3.6,36.1,21.9,-41.0,19.1],pe:11,pet:14,evs:1.5,evb:6},
  {t:"5802.JP",n:"Sumitomo Electric",x:"TSE",l:"cables",tr:2,r:"JP",mc:10528.9,pc:"R",pa:"A",pp:"S",th:"Optical fiber + automotive cables with a DC-interconnect adjacency; Japanese discount.",p:13500.0,cur:"JPY",rt:[28.1,48.0,374.2,760.7,857.6],pe:11,pet:13,evs:0.5,evb:7},
  {t:"5803.JP",n:"Fujikura",x:"TSE",l:"cables",tr:2,r:"JP",mc:10200.5,pc:"R",pa:"A",pp:"S",th:"Optical fiber + electronics -- a smaller Japanese cable maker whose hyperscaler fiber pull is under-appreciated.",p:6161.0,cur:"JPY",rt:[20.2,27.9,354.1,2643.4,7272.9],pe:18,pet:22,evs:0.6,evb:11},

  // === PHYSICAL AI STACK ===
  // PRECISION REDUCERS — humanoid choke point #1
  {t:"6324.JP",n:"Harmonic Drive Systems",x:"TSE",l:"reducers",tr:1,r:"JP",mc:824.5,pc:"S",pa:"S",pp:"G",th:"Invented the strain-wave gear; near-duopoly with Nabtesco in precision reducers and a direct humanoid pure-play (20-40 reducers per robot). Optimus speculation drove the stock, but capacity buildout takes years and physical-AI scaling implies demand multiples of current capacity.",p:8710.0,cur:"JPY",rt:[31.2,103.6,182.9,65.1,38.0],pe:35,pet:50,evs:6,evb:22},
  {t:"6268.JP",n:"Nabtesco",x:"TSE",l:"reducers",tr:1,r:"JP",mc:668.8,pc:"S",pa:"S",pp:"G",th:"Cycloidal reducers for industrial robots, expanding into humanoid joints; a Japanese industrial-discount pure-play on the physical-AI bottleneck.",p:5707.0,cur:"JPY",rt:[8.6,32.8,126.0,74.2,42.8],pe:22,pet:28,evs:1.5,evb:13},
  {t:"6302.JP",n:"Sumitomo Heavy Industries",x:"TSE",l:"reducers",tr:1,r:"JP",mc:664.0,pc:"S",pa:"S",pp:"A",th:"Diversified heavy machinery + reducers (cyclo-drive); the conglomerate structure dilutes the physical-AI thesis.",p:5582.0,cur:"JPY",rt:[9.5,16.3,104.1,81.0,111.7],pe:11,pet:13,evs:0.4,evb:7},

  // SERVO MOTORS & DRIVES
  {t:"6594.JP",n:"Nidec",x:"TSE",l:"servo_motors",tr:1,r:"JP",mc:3162.7,pc:"S",pa:"S",pp:"G",th:"Brushless-motor leader with an explicit humanoid-actuator strategy; the stock is depressed on the auto/EV cycle and the physical-AI optionality is not in the multiple.",p:2759.0,cur:"JPY",rt:[4.9,25.1,-6.1,-30.4,-56.0],pe:18,pet:22,evs:1.5,evb:12},
  {t:"6506.JP",n:"Yaskawa Electric",x:"TSE",l:"servo_motors",tr:1,r:"JP",mc:1985.5,pc:"S",pa:"S",pp:"A",th:"Servo + drive leader + industrial robots at a Japanese discount; physical-AI exposure broader than just humanoid.",p:7655.0,cur:"JPY",rt:[17.3,68.0,127.4,12.2,44.4],pe:22,pet:26,evs:1.5,evb:14},
  {t:"6954.JP",n:"Fanuc",x:"TSE",l:"servo_motors",tr:1,r:"JP",mc:7427.9,pc:"S",pa:"S",pp:"A",th:"Industrial-robot leader at a premium multiple; the physical-AI tailwind is real but priced.",p:7960.0,cur:"JPY",rt:[2.1,33.5,104.2,53.1,56.9],pe:30,pet:36,evs:3,evb:18},
  {t:"6503.JP",n:"Mitsubishi Electric",x:"TSE",l:"servo_motors",tr:1,r:"JP",mc:12653.1,pc:"S",pa:"A",pp:"A",th:"Factory automation + power semis + grid -- a multi-thematic Japanese conglomerate.",p:6183.0,cur:"JPY",rt:[5.3,18.3,103.5,223.4,291.6],pe:14,pet:16,evs:0.7,evb:9},
  {t:"ROK",n:"Rockwell Automation",x:"NYSE",l:"servo_motors",tr:1,r:"US",mc:53.1,pc:"S",pa:"A",pp:"A",th:"US factory-automation leader; cyclical industrial with a reshoring tailwind at a premium multiple.",p:476.9,cur:"USD",rt:[5.4,32.4,49.4,60.1,81.5],pe:24,pet:28,evs:4,evb:18},

  // LINEAR MOTION
  {t:"6481.JP",n:"THK",x:"TSE",l:"linear_motion",tr:1,r:"JP",mc:918.6,pc:"A",pa:"A",pp:"G",th:"Linear motion / ball screws / LM guides -- dual exposure pulled by BOTH fab buildout AND robotics. An often-overlooked multi-tailwind name at a Japanese discount.",p:8196.0,cur:"JPY",rt:[12.2,71.3,113.6,190.3,177.4],pe:18,pet:22,evs:1,evb:11},
  {t:"2049.TW",n:"HIWIN Technologies",x:"TWSE",l:"linear_motion",tr:1,r:"TW",mc:121.5,pc:"R",pa:"A",pp:"G",th:"Taiwanese linear motion with the same fabs-and-robots dual exposure as THK; smaller and more volatile.",p:343.5,cur:"TWD",rt:[-10.9,49.9,58.4,43.4,-4.4],pe:22,pet:30,evs:2,evb:14},
  {t:"6471.JP",n:"NSK",x:"TSE",l:"linear_motion",tr:1,r:"JP",mc:596.0,pc:"S",pa:"S",pp:"A",th:"Bearings + linear motion + auto; auto-cycle drag, a diversified play.",p:1218.0,cur:"JPY",rt:[2.8,9.8,94.8,51.5,46.3],pe:14,pet:18,evs:0.5,evb:7},

  // IMAGE SENSORS
  {t:"6758.JP",n:"Sony Group",x:"TSE",l:"image_sensors",tr:1,r:"JP",mc:18747.4,pc:"G",pa:"A",pp:"A",th:"~50%+ global CMOS image-sensor share -- every robot needs cameras. The games + media + sensors conglomerate trades at an SOTP discount, and the image-sensor dominance in physical AI is not priced.",p:3183.0,cur:"USD",rt:[-12.9,-1.2,-14.3,16.6,49.1],pe:18,pet:22,evs:2,evb:11},
  {t:"2382.HK",n:"Sunny Optical Tech",x:"SEHK",l:"image_sensors",tr:1,r:"HK",mc:85.2,pc:"G",pa:"A",pp:"A",th:"Camera modules; the Chinese listing creates ownership friction. Smartphone-heavy with an auto + robotics tailwind.",p:79.35,cur:"HKD",rt:[29.8,49.4,24.3,0.8,-62.4],pe:22,pet:30,evs:1.5,evb:14},
  {t:"3008.TW",n:"Largan Precision",x:"TWSE",l:"image_sensors",tr:1,r:"TW",mc:678.2,pc:"S",pa:"S",pp:"A",th:"Premium camera lenses, Taiwanese; iPhone-concentrated with a robotics adjacency.",p:5185.0,cur:"TWD",rt:[54.4,120.6,125.6,166.9,117.4],pe:14,pet:18,evs:3,evb:11},

  // MEMS, IMU & FORCE SENSORS
  {t:"6762.JP",n:"TDK",x:"TSE",l:"mems_sensors",tr:1,r:"JP",mc:7712.2,pc:"S",pa:"A",pp:"G",th:"Owns InvenSense (IMUs) plus MEMS + magnets + batteries -- triple physical-AI exposure in one Japanese mid-cap.",p:4063.0,cur:"JPY",rt:[32.8,93.2,159.2,266.3,384.6],pe:14,pet:17,evs:1,evb:8},

  // LIDAR / 3D SENSING
  {t:"HSAI",n:"Hesai Group",x:"NASDAQ",l:"lidar",tr:2,r:"CN",mc:2.6,pc:"G",pa:"A",pp:"A",th:"Chinese LiDAR leader with a heavy geopolitical overhang; cheap if scale plays out -- high optionality.",p:16.7,cur:"USD",rt:[-19.0,-17.5,-8.3,67.3,-20.7],pe:null,pet:null,evs:3,evb:null},
  {t:"LAZR",n:"Luminar Technologies",x:"NASDAQ",l:"lidar",tr:2,r:"US",mc:0.3,pc:"S",pa:"S",pp:"A",th:"Auto LiDAR that has struggled commercially and is deeply impaired; a speculative recovery.",p:5,cur:"USD",rt:[3,8,-70,-95,-95],pe:null,pet:null,evs:3,evb:null},
  {t:"OUST",n:"Ouster",x:"NYSE",l:"lidar",tr:2,r:"US",mc:3.1,pc:"S",pa:"S",pp:"A",th:"Solid-state LiDAR post-merger consolidation; speculative.",p:49.12,cur:"USD",rt:[32.6,138.8,107.3,806.3,-62.7],pe:null,pet:null,evs:5,evb:null},

  // EDGE AI FOR ROBOTICS
  {t:"AMBA",n:"Ambarella",x:"NASDAQ",l:"edge_ai_robot",tr:1,r:"US",mc:3.1,pc:"S",pa:"A",pp:"G",th:"Pure-play computer-vision SoCs -- a small-cap, beaten-down name with direct robotics + auto-vision exposure. Hated; the setup is attractive.",p:69.63,cur:"USD",rt:[-20.5,27.7,35.0,-11.2,-33.4],pe:null,pet:null,evs:6,evb:null},
  {t:"MBLY",n:"Mobileye",x:"NASDAQ",l:"edge_ai_robot",tr:1,r:"IL",mc:7.1,pc:"S",pa:"A",pp:"A",th:"Auto AI with commercial struggles and a post-IPO derate; the robotics adjacency is limited.",p:8.43,cur:"USD",rt:[-17.2,18.3,-48.7,-77.3,-70.9],pe:30,pet:null,evs:5,evb:30},
  {t:"9660.HK",n:"Horizon Robotics",x:"SEHK",l:"edge_ai_robot",tr:1,r:"CN",mc:60.5,pc:"S",pa:"A",pp:"A",th:"Chinese auto AI with a geopolitical overhang; recent IPO.",p:4.15,cur:"HKD",rt:[-29.6,-42.4,-35.5,3.2,3.2],pe:null,pet:null,evs:18,evb:null},

  // ENCODERS & METROLOGY
  {t:"RSW.L",n:"Renishaw",x:"LSE",l:"encoders",tr:2,r:"UK",mc:381.1,pc:"A",pa:"A",pp:"G",th:"UK metrology + encoders -- every actuator needs position encoders. An under-appreciated UK mid-cap with direct physical-AI exposure; the founder structure limits speculative interest = inefficiency.",p:5240.0,cur:"GBp",rt:[0.1,38.3,92.3,34.7,1.1],pe:22,pet:28,evs:3,evb:14},

  // CONNECTORS & CABLES
  {t:"APH",n:"Amphenol",x:"NYSE",l:"connectors",tr:1,r:"US",mc:202.3,pc:"G",pa:"A",pp:"A",th:"Interconnect leader -- robotics + DC + EV triple-thematic. A quality compounder at a premium multiple.",p:164.43,cur:"USD",rt:[24.5,28.5,73.6,319.5,409.5],pe:32,pet:36,evs:6,evb:22},
  {t:"TEL",n:"TE Connectivity",x:"NYSE",l:"connectors",tr:1,r:"CH",mc:62.0,pc:"G",pa:"A",pp:"A",th:"Same interconnect story as Amphenol, slightly cheaper and less premium.",p:212.24,cur:"USD",rt:[4.7,3.2,29.3,66.8,73.5],pe:20,pet:24,evs:3,evb:13},
  {t:"BDC",n:"Belden",x:"NYSE",l:"connectors",tr:1,r:"US",mc:4.8,pc:"G",pa:"A",pp:"A",th:"Industrial cabling + networking -- a smaller mid-cap with AI/industrial dual exposure.",p:122.37,cur:"USD",rt:[15.5,3.1,9.4,35.5,145.5],pe:14,pet:16,evs:1.5,evb:11},

  // ROBOT OEMs
  {t:"TSLA",n:"Tesla",x:"NASDAQ",l:"robot_oem",tr:1,r:"US",mc:1528.8,pc:"S",pa:"S",pp:"R",th:"Optimus humanoid optionality is embedded in the price; the EV core is stagnant and the valuation premium is entirely about robotics + FSD. The most priced-in humanoid play in the market.",p:407.06,cur:"USD",rt:[-4.5,6.3,16.7,58.6,86.0],pe:90,pet:130,evs:11,evb:60},
  {t:"ISRG",n:"Intuitive Surgical",x:"NASDAQ",l:"robot_oem",tr:1,r:"US",mc:143.2,pc:"S",pa:"S",pp:"A",th:"Surgical-robot monopoly -- a quality compounder at a premium multiple.",p:404.43,cur:"USD",rt:[-7.7,-14.3,-21.5,23.6,34.0],pe:55,pet:60,evs:20,evb:42},
  {t:"SYM",n:"Symbotic",x:"NASDAQ",l:"robot_oem",tr:1,r:"US",mc:5.1,pc:"R",pa:"A",pp:"A",th:"Warehouse robotics + a Walmart partnership; concentration risk but a pure-play public physical-AI name.",p:39.84,cur:"USD",rt:[-26.3,-24.8,21.1,0.8,300.4],pe:50,pet:null,evs:6,evb:35},
  {t:"ABBN.SW_RB",n:"ABB (Robotics)",x:"SIX",l:"robot_oem",tr:1,r:"CH",mc:0,pc:"-",pa:"-",pp:"A",th:"See ABB under Transformers -- also a major industrial robot OEM. Single ticker, dual stack.",p:null,cur:null,rt:[null,null,null,null,null],pe:null,pet:null,evs:null,evb:null},
  {t:"9880.HK",n:"UBTech Robotics",x:"SEHK",l:"robot_oem",tr:1,r:"CN",mc:52.9,pc:"S",pa:"S",pp:"A",th:"Chinese humanoid OEM; speculative, with a geopolitical overhang.",p:105.0,cur:"HKD",rt:[-2.3,9.4,35.0,19.2,19.2],pe:null,pet:null,evs:30,evb:null},

  // === TIER 4 COMPANIES ===
  // PCBs & Substrates
  {t:"3037.TW",n:"Unimicron Technology",x:"TWSE",l:"pcb_substrates",tr:4,r:"TW",mc:1582.0,pc:"R",pa:"A",pp:"S",th:"Taiwanese PCB + ABF substrate leader with direct AI-server exposure -- less covered than substrate cousin Ibiden. Multi-vector Taiwanese mid-cap.",p:1005.0,cur:"TWD",rt:[18.3,74.7,846.8,463.5,702.6],pe:18,pet:22,evs:2,evb:14},
  {t:"8046.TW",n:"Nan Ya PCB",x:"TWSE",l:"pcb_substrates",tr:4,r:"TW",mc:558.3,pc:"R",pa:"A",pp:"S",th:"Taiwanese ABF substrate + PCB with direct AI-server exposure; smaller and less covered than Unimicron.",p:864.0,cur:"TWD",rt:[9.5,61.6,708.9,226.8,161.2],pe:14,pet:18,evs:1.5,evb:9},
  {t:"TTMI",n:"TTM Technologies",x:"NASDAQ",l:"pcb_substrates",tr:4,r:"US",mc:22.6,pc:"R",pa:"A",pp:"S",th:"US PCB maker with defense + AI-server dual exposure; smaller-cap recovery candidate.",p:217.21,cur:"USD",rt:[14.4,103.0,487.9,1523.4,1412.6],pe:14,pet:18,evs:1,evb:8},
  {t:"4958.TW",n:"Zhen Ding Technology",x:"TWSE",l:"pcb_substrates",tr:4,r:"TW",mc:671.4,pc:"R",pa:"A",pp:"S",th:"Foxconn-affiliated PCB maker, Apple-heavy, with AI-server diversification growing.",p:622.0,cur:"TWD",rt:[58.2,208.5,551.6,553.5,703.2],pe:14,pet:16,evs:1,evb:8},
  // Passive Components
  {t:"6981.JP",n:"Murata Manufacturing",x:"TSE",l:"passive_components",tr:4,r:"JP",mc:22298.6,pc:"R",pa:"A",pp:"A",th:"Global MLCC leader (~35% share) -- every AI server PCB contains thousands. Foundational and under-appreciated by US AI investors; triple-thematic across servers, auto and robotics.",p:12250.0,cur:"JPY",rt:[90.6,238.1,476.0,346.0,361.1],pe:18,pet:22,evs:2,evb:12},
  {t:"2327.TW",n:"Yageo",x:"TWSE",l:"passive_components",tr:4,r:"TW",mc:2192.5,pc:"R",pa:"A",pp:"A",th:"#2 passive components globally, broadened by the KEMET acquisition; cheaper than Murata with less coverage.",p:1065.0,cur:"TWD",rt:[118.9,301.4,820.8,1040.8,815.2],pe:14,pet:18,evs:2.5,evb:10},
  {t:"VSH",n:"Vishay Intertechnology",x:"NYSE",l:"passive_components",tr:4,r:"US",mc:8.7,pc:"S",pa:"A",pp:"A",th:"US passive components, beaten down on the auto cycle; recovery + AI-server tailwind. Small-cap.",p:63.74,cur:"USD",rt:[35.1,249.6,323.0,143.9,229.9],pe:18,pet:25,evs:1,evb:9},
  {t:"2308.TW",n:"Delta Electronics",x:"TWSE",l:"passive_components",tr:4,r:"TW",mc:5584.7,pc:"R",pa:"A",pp:"A",th:"Taiwanese power/thermal/EV multi-thematic giant -- dominant in AI-server PSUs plus cooling and EV. Re-rated; a quality compounder.",p:2150.0,cur:"TWD",rt:[12.9,46.5,439.6,514.0,712.0],pe:30,pet:34,evs:3,evb:20},
  // Server Specialty Silicon
  {t:"5274.TW",n:"Aspeed Technology",x:"TWSE",l:"server_silicon_t4",tr:4,r:"TW",mc:728.6,pc:"R",pa:"A",pp:"S",th:"BMC-chip quasi-monopoly -- every AI server has one. Multi-bagged on AI capex, but the monopoly durability is still under-appreciated.",p:19275.0,cur:"TWD",rt:[19.1,61.4,314.4,595.3,943.1],pe:35,pet:42,evs:18,evb:30},
  {t:"3533.TW",n:"Lotes",x:"TWSE",l:"server_silicon_t4",tr:4,r:"TW",mc:259.8,pc:"A",pa:"A",pp:"S",th:"High-speed connectors for AI servers; an NVDA partner, multi-bagged on AI capex.",p:2315.0,cur:"TWD",rt:[-1.5,10.9,64.2,180.5,365.9],pe:30,pet:36,evs:9,evb:22},
  // Photonics Components
  {t:"6965.JP",n:"Hamamatsu Photonics",x:"TSE",l:"photonics_t4",tr:4,r:"JP",mc:818.6,pc:"A",pa:"A",pp:"A",th:"Photonics detectors used across every semicap inspection tool (ASML, Lasertec, KLA, Applied) -- a quiet Tier-4 quasi-monopoly. Japanese mid-cap with broad bottleneck adjacency.",p:2825.5,cur:"JPY",rt:[6.2,58.9,75.1,-16.9,-11.6],pe:22,pet:28,evs:3,evb:11},
  {t:"IPGP",n:"IPG Photonics",x:"NASDAQ",l:"photonics_t4",tr:4,r:"US",mc:5.0,pc:"S",pa:"A",pp:"A",th:"Fiber-laser leader crushed on the auto/industrial cycle; recovery + semicap exposure give optionality, backed by a high-quality balance sheet.",p:117.74,cur:"USD",rt:[-1.1,-6.3,74.6,-11.7,-43.0],pe:22,pet:35,evs:2.5,evb:11},
  {t:"MKSI",n:"MKS Instruments",x:"NASDAQ",l:"photonics_t4",tr:4,r:"US",mc:27.8,pc:"R",pa:"A",pp:"S",th:"Vacuum components + lasers + Atotech specialty chemistry -- a multi-vector semicap supplier with Atotech-merger digestion overhang.",p:412.06,cur:"USD",rt:[28.6,69.3,349.9,316.5,151.4],pe:20,pet:32,evs:2,evb:13},
  {t:"MYCR.ST",n:"Mycronic",x:"STO",l:"photonics_t4",tr:4,r:"SE",mc:60.7,pc:"A",pa:"A",pp:"S",th:"Swedish pattern generators for masks + assembly equipment -- a smaller-cap photonics name, less covered.",p:310.6,cur:"SEK",rt:[-0.3,47.4,68.2,155.6,158.8],pe:22,pet:26,evs:3,evb:14},
  // Specialty Electronic Chemistry
  {t:"4901.JP",n:"Fujifilm Holdings",x:"TSE",l:"electronic_chem_t4",tr:4,r:"JP",mc:4022.0,pc:"G",pa:"A",pp:"S",th:"Photolithography materials + life sciences + bio -- a multi-leg conglomerate where the electronic materials (CMP slurries, photoresists) are under-appreciated within the consolidated multiple. Conglomerate discount = alpha.",p:3364.0,cur:"JPY",rt:[7.6,18.4,11.5,24.4,39.5],pe:18,pet:22,evs:2,evb:13},
  {t:"4182.JP",n:"Mitsubishi Gas Chemical",x:"TSE",l:"electronic_chem_t4",tr:4,r:"JP",mc:1104.6,pc:"A",pa:"A",pp:"S",th:"Ultra-high-purity hydrogen peroxide for semi wet cleaning (global leader) + BT resin for ABF substrates -- two distinct semi bottlenecks in one cheap Japanese mid-cap.",p:5665.0,cur:"JPY",rt:[17.6,44.5,158.4,190.7,170.3],pe:11,pet:13,evs:0.8,evb:7},
  {t:"4188.JP",n:"Mitsubishi Chemical Group",x:"TSE",l:"electronic_chem_t4",tr:4,r:"JP",mc:1493.7,pc:"S",pa:"S",pp:"S",th:"Diversified chemicals giant; the semi exposure exists but is heavily diluted.",p:1099.5,cur:"JPY",rt:[9.1,28.3,50.1,47.9,40.3],pe:11,pet:14,evs:0.4,evb:7},
  {t:"3407.JP",n:"Asahi Kasei",x:"TSE",l:"electronic_chem_t4",tr:4,r:"JP",mc:2465.2,pc:"S",pa:"A",pp:"S",th:"Diversified Japanese chemicals with semi materials as one leg; a cheap diversified play.",p:1823.5,cur:"JPY",rt:[7.1,23.3,91.7,101.1,71.7],pe:13,pet:15,evs:0.6,evb:8},
  {t:"OLN",n:"Olin Corporation",x:"NYSE",l:"electronic_chem_t4",tr:4,r:"US",mc:2.5,pc:"S",pa:"A",pp:"S",th:"Epoxy resins (for EMC) + chlor-alkali; beaten down on the chemicals cycle, with indirect AI-capex exposure via the EMC value chain feeding Sumitomo Bakelite.",p:21.66,cur:"USD",rt:[-16.8,-20.9,14.1,-51.6,-48.5],pe:14,pet:null,evs:1,evb:7},
  {t:"4980.JP",n:"Dexerials",x:"TSE",l:"electronic_chem_t4",tr:4,r:"JP",mc:826.0,pc:"A",pa:"A",pp:"A",th:"Anisotropic conductive films + bonding + optical films -- a specialty Japanese small-cap with display + semi-packaging exposure. Off-radar.",p:4931.0,cur:"JPY",rt:[29.5,129.0,128.4,409.5,629.9],pe:14,pet:18,evs:2,evb:9},
  // Specialty Mining
  {t:"KGH.WA",n:"KGHM",x:"WSE",l:"specialty_mining_t4",tr:4,r:"PL",mc:73.6,pc:"A",pa:"A",pp:"A",th:"Polish copper + silver + RHENIUM -- rhenium being the unloved single-crystal-turbine-alloy input. Diversified mining with hidden specialty-metals exposure.",p:368.05,cur:"PLN",rt:[11.4,39.4,205.4,236.7,105.8],pe:11,pet:14,evs:1,evb:6},
  {t:"ERA.PA",n:"Eramet",x:"EPA",l:"specialty_mining_t4",tr:4,r:"FR",mc:1.4,pc:"G",pa:"A",pp:"A",th:"French specialty alloys -- manganese, nickel, rare-earth processing. Strategic European metals, beaten down, multi-bottleneck.",p:49.22,cur:"EUR",rt:[-7.8,3.6,7.1,-37.6,3.7],pe:8,pet:14,evs:0.6,evb:5},
  {t:"GSM",n:"Ferroglobe",x:"NASDAQ",l:"specialty_mining_t4",tr:4,r:"UK",mc:0.7,pc:"G",pa:"A",pp:"S",th:"Silicon metal + silicon-based alloys (US/EU) -- critical for steel-grade silicon and chemicals. A cyclical post-bankruptcy reset; asymmetric value name.",p:3.71,cur:"USD",rt:[-13.5,-9.5,3.0,-23.6,-34.7],pe:12,pet:null,evs:0.8,evb:5},
  {t:"AFM.TO",n:"Alphamin Resources",x:"TSX",l:"specialty_mining_t4",tr:4,r:"CA",mc:1.9,pc:"G",pa:"A",pp:"A",th:"DRC tin producer -- tin is solder, the EUV plasma droplet source, and robot electronics. Congo geopolitical risk but unique exposure; speculative small-cap.",p:1.5,cur:"CAD",rt:[8.7,38.9,80.7,79.4,171.2],pe:14,pet:18,evs:5,evb:8},
  // Precision Steel & Heat Treatment (Physical AI)
  {t:"BOY.L",n:"Bodycote",x:"LSE",l:"precision_steel_t4",tr:4,r:"UK",mc:121.7,pc:"S",pa:"S",pp:"G",th:"UK heat-treatment specialist for aerospace, turbines and precision mechanical parts -- every harmonic drive and turbine blade needs heat treatment. Beaten down with broad bottleneck adjacency.",p:714.5,cur:"GBp",rt:[-14.1,11.3,27.3,15.3,-17.5],pe:14,pet:18,evs:2,evb:9},
  {t:"VOE.VI",n:"Voestalpine",x:"VIE",l:"precision_steel_t4",tr:4,r:"AT",mc:7.7,pc:"S",pa:"S",pp:"G",th:"Austrian specialty steels -- tool, bearing and aerospace steel. Beaten down on the auto cycle; physical-AI demand for high-precision mechanical inputs is under-appreciated.",p:44.96,cur:"EUR",rt:[-2.3,14.6,103.6,55.0,57.4],pe:8,pet:12,evs:0.4,evb:5},
  {t:"5471.JP",n:"Daido Steel",x:"TSE",l:"precision_steel_t4",tr:4,r:"JP",mc:580.8,pc:"S",pa:"S",pp:"A",th:"Japanese bearing/specialty steel -- a cheap small-cap with auto-cycle drag and an under-appreciated precision-mechanical pull.",p:2906.0,cur:"JPY",rt:[45.3,41.2,170.7,156.6,191.2],pe:10,pet:13,evs:0.4,evb:5},
  {t:"5481.JP",n:"Sanyo Special Steel",x:"TSE",l:"precision_steel_t4",tr:4,r:"JP",mc:1,pc:"S",pa:"S",pp:"A",th:"Japanese bearing-steel specialist -- smaller and cheaper than Daido, weighed by the auto cycle.",p:2300,cur:"JPY",rt:[2,5,-5,5,30],pe:8,pet:11,evs:0.3,evb:4},
  {t:"SAND.ST",n:"Sandvik",x:"STO",l:"precision_steel_t4",tr:4,r:"SE",mc:508.0,pc:"A",pa:"A",pp:"A",th:"Swedish cutting tools + specialty steel + mining tech -- a diversified industrial with multi-vector physical-AI exposure.",p:405.0,cur:"SEK",rt:[5.9,19.4,97.1,113.1,121.8],pe:18,pet:22,evs:2,evb:11},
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

// ============ REFRESH VIA LOCAL BRIDGE ============
async function refreshTicker(ticker, name) {
  const res = await fetch(`/quote/${encodeURIComponent(ticker)}`);
  if (!res.ok) throw new Error(`Bridge error ${res.status}`);
  const data = await res.json();
  if (data.error) throw new Error(data.error);
  return data;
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
  const [liveData, setLiveData] = useState(() => {
    try {
      const stored = localStorage.getItem('liveData');
      return stored ? JSON.parse(stored) : {};
    } catch { return {}; }
  });
  useEffect(() => {
    try { localStorage.setItem('liveData', JSON.stringify(liveData)); }
    catch (e) { console.warn('localStorage write failed', e); }
  }, [liveData]);
  const [loadingTickers, setLoadingTickers] = useState({});
  const [errors, setErrors] = useState({});
  const [sortBy, setSortBy] = useState("mcap");
  const [sortDir, setSortDir] = useState("desc");
  const [batchProgress, setBatchProgress] = useState(null);

  const refreshOne = async (co) => {
    const data = await refreshTicker(co.t, co.n);
    return {...data, source: "bridge"};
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
    const CONCURRENT = 8;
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

          {/* Data source indicator */}
          <div className="text-[10px] text-slate-500 mt-2 flex items-center gap-2 flex-wrap">
            <span>Data source:</span>
            <span className="text-emerald-400 font-mono">● Local bridge (yfinance)</span>
            {Object.keys(liveData).length > 0 && (
              <button onClick={() => {
                if (confirm('Clear all cached live data?')) {
                  setLiveData({});
                  localStorage.removeItem('liveData');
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