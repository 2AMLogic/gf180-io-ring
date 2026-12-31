# Work Log

Chronological record of merged PRs and closed issues, maintained by the Guide
triage role. Newest first.

## Archives

- [2026-10](work_log/WORK_LOG_2026-10.md)

## Entries

### 2026-12-31

- **PR #357**: refactor(sim): share the GPIO binding-point margin arithmetic across collectors and characterization
- **Issue #350** (closed): Share GPIO binding-point margin arithmetic across collectors and characterization
- **PR #356**: Use the shared chunked hash for the Monte Carlo model
- **Issue #352** (closed): Reuse gpio_common.sha256_file for the Monte Carlo model digest
- **PR #355**: Share the routed clamp resistance cards
- **Issue #345** (closed): Share the routed-clamp resistance cards without loading the rail bench

### 2026-12-30

- **PR #353**: refactor(gpio-pex): drop the pin-order rewrite now that klt follows --pins
- **Issue #271** (closed): Remove the pin-order rewrite from gpio-pex now that klt follows --pins

### 2026-12-29

- **PR #349**: chore(loom): resync installed Loom to v0.20.203
- **PR #262**: docs: accept DR-0009 with full-size clamps and wide Metal5 rails
- **PR #347**: chore(loom): resync installed Loom to v0.20.200
- **PR #346**: chore(loom): resync installed Loom to v0.20.199
- **Issue #259** (closed): Get DR-0009 (six-pad interface) accepted, with two corrections; #245 and #246 wait for it

### 2026-12-28

- **PR #344**: chore(loom): resync installed Loom to v0.20.196
- **PR #339**: Spec: derive the 5/6 V tap-spacing row at 15 µm in DR-0013
- **Issue #5** (closed): Track the gap to T1 (klayout-tools design-evidence-tiers.md)
- **Issue #322** (closed): Spec: re-derive the 5/6 V tap-spacing row against the 15 µm rule in the open PDK

### 2026-12-27

- **PR #342**: refactor(routed): pass the convergence cards to the routed rail-clamp decks directly
- **PR #338**: refactor(routed): share the request and report reader between the two routed-metal collectors
- **PR #331**: docs: record the automated selection to decline an ESD.7 equivalent
- **Issue #341** (closed): Pass convergence cards directly to routed rail-clamp decks
- **Issue #335** (closed): Share routed clamp report validation between the pad and rail collectors
- **Issue #325** (closed): Decide whether gf180 adopts an equivalent of sky130-io-ring ESD.7 (model validity ranges as the limit on simulated ESD results)

### 2026-12-26

- **PR #336**: chore(loom): resync installed Loom to v0.20.187
- **PR #334**: Share the GPIO PEX file digest between collection and citation
- **PR #332**: refactor(gpio-pex): share the request-to-row mapping between collection and citation
- **PR #313**: Correct the klt coverage table: ESD, 5/6 V tap-distance and Dualgate rules are partly checked
- **PR #327**: spec: propose DR-0012 on a model-validity limit for simulated ESD results (#325)
- **PR #330**: chore(loom): resync installed Loom to v0.20.186
- **PR #328**: docs: propose retaining the RC rail clamp after GGNMOS review
- **Issue #333** (closed): Share the GPIO PEX file digest implementation between collection and citation
- **Issue #329** (closed): Share the GPIO PEX request-to-row mapping between collection and citation
- **Issue #307** (closed): Correct the klt coverage table: ESD, 5/6 V tap-distance and Dualgate rules are now partly checked
- **Issue #251** (closed): Correct the claim that 5/6 V FETs do not skew across process corners
- **Issue #326** (closed): Decide whether DR-0003's rejection of GGNMOS still holds now that ESD rules are partly checkable

### 2026-12-25

- **PR #320**: sim: simulate a VDD/DVDD pulse through both rail clamps, both polarities (#305)
- **PR #324**: spec: propose DR-0011 on a powered core rail transient: duty and ceiling (#317)
- **PR #323**: chore(loom): resync installed Loom to v0.20.184
- **PR #319**: sim: take bi_t from the PDK's ngspice netlist and drop the CDL translator
- **PR #318**: sim: share one self-test harness between the two routed-metal benches
- **PR #316**: sim: core VDD/VSS clamp release on a powered rail, 15 corners (#304)
- **Issue #305** (closed): Simulate a pulse between VDD and DVDD through both rail clamps, in both polarities
- **Issue #317** (closed): Powered core rail: VDD peaks at 7.60-8.10 V under the ESD pulse, with no ratified duty or ceiling
- **Issue #264** (closed): Use the PDK's own ngspice netlist in gpio-bi_t instead of translating the CDL
- **Issue #314** (closed): Share one self-test harness between the two routed-metal benches
- **Issue #304** (closed): Simulate release of the core VDD/VSS clamp on a powered rail over 15 corners
- **Issue #295** (closed): sim: gpio-bi_t negative control bad-load does not fail on the pinned toolchain (its 1 kA load converges)
- **PR #312**: layout: check closed guard rings in the committed GDS
- **PR #310**: sim: share one runner between the rail-clamp-routed and pad-clamp-routed benches
- **Issue #306** (closed): Check that every pad-side driver and clamp sits inside a closed guard ring in the committed GDS
- **Issue #308** (closed): Share one runner between the rail-clamp-routed and pad-clamp-routed benches

### 2026-12-24

- **PR #302**: chore(loom): resync installed Loom to v0.20.176

### 2026-12-23

- **PR #299**: fix(sim): re-seed the bi_t bad-load control with a load that has no operating point
- **PR #297**: feat(sim): add the post-layout column to the characterization report
- **PR #296**: fix(sim): count bi_t and esd_clamp controls only on seeded failure
- **Issue #21** (closed): T1 item 8 (characterization report): aggregated per-row characterization of the GPIO, supply pads and ring
- **Issue #292** (closed): sim: gpio-bi_t and esd_clamp negative controls count a crashed klt as the control failing as it must
- **PR #293**: feat(sim): cite the item-7 post-layout grid as pex evidence
- **PR #291**: fix(mc): count a negative control only when its known-bad rows miss their limits
- **Issue #20** (closed): T1 item 7 (post-layout verification): klt pex delta of the GPIO spec suite against the extracted ring cell
- **Issue #289** (closed): sim/mc: --negative counts any collector refusal as the control failing as it must
- **PR #288**: fix(mc): pass PDK_MODELDIR to collect.py so the deck check runs
- **Issue #285** (closed): sim/mc: the pinned-model deck check is skipped when run.sh invokes collect.py
- **PR #281**: fix: sample global process spread in the GPIO Monte Carlo campaign
- **Issue #282** (closed): sim/mc/run.sh hands PDK_ROOT to the klt client, so every fleet unit fails with missing_include
- **Issue #261** (closed): Sample global process spread in the GPIO Monte Carlo campaign
- **PR #279**: fix: clear the PDK runset's device, well and metal rules in the ring
- **PR #280**: fix: keep a record's saved time, commit and PDK pin when resumed
- **PR #277**: fix: carry the GPIO pad clamp current on wide metal with via arrays
- **PR #274**: test: run the bench self-tests from one list plus the ESD clamp test
- **Issue #276** (closed): The PDK's own DRC runset reports 158,830 violations on io_ring that klt's deck does not model
- **Issue #278** (closed): Resuming a rail-clamp-routed record overwrites its commit and can blank its date
- **Issue #256** (closed): GPIO pad reaches its clamp diodes through 0.4 µm metal, about 25 Ω
- **Issue #267** (closed): Run the bench self-tests from one list, and include the ESD clamp test CI misses
- **Issue #265** (closed): Core rail clamp misses its 4.0 V budget at one corner with the drawn metal included
- **PR #272**: fix: shorten the core rail clamp to 0.6 um and re-record its peaks
- **Issue #268** (closed): rail_resistance.py hardcodes the clamp geometry it probes: an nf change drifts silently
- **PR #269**: fix(layout): read the probed clamp sizes from the netlists
- **Issue #61** (closed): gpio-pex: record a numeric vol_5v extracted leg from the batch runner (follow-on from PR #60)
- **PR #270**: test: record the vol_5v extracted leg from the batch fleet
- **Issue #253** (closed): Pad cells carry each supply rail through 0.4 µm metal, 16 to 44 Ω per cell
- **PR #266**: fix: carry pad-cell rails and clamp current on wide metal
- **Issue #258** (closed): Remove the unused --probe mode from the Monte Carlo request generator
- **PR #263**: refactor(mc): drop the unused --probe mode from the request generator
- **PR #254**: fix: correct thick-oxide process corner coverage
- **PR #260**: fix: run the pex probe on the batch fleet with a klt 0.10.0 client
- **Issue #255** (closed): layout/README.md still describes the DVDD/DVSS clamp as 60 fingers in two rows
- **PR #257**: docs: correct the DVDD/DVSS clamp finger count
- **Issue #244** (closed): Decide six-pad support: analog GPIO, one supply pad, no corners (spec only)
- **PR #248**: docs(spec): propose a six-pad 3.3 V interface
- **Issue #249** (closed): Draw the three supply pads with one function in the layout generator
- **PR #252**: refactor: draw the three supply pads with one clamp-pad function

### 2026-12-22

- **PR #241**: chore(loom): resync installed Loom to v0.20.165
- **PR #239**: chore(loom): resync installed Loom to v0.20.164

### 2026-12-21

- **PR #238**: docs: refresh the roadmap to 2026-12-21
- **PR #236**: fix(sim): derive staged model provenance from saved evidence
- **PR #233**: feat(sim): record 15-corner rail clamp release and amend DR-0003
- **Issue #234** (closed): Preserve staged model provenance when resuming GPIO corner records
- **Issue #45** (closed): Evaluate DVDD/DVSS rail clamp release after the pulse (no-latch) in the esd_rail bench
- **Issue #76** (closed): Follow-on: Work identified in PR #70

### 2026-12-17

- **PR #229**: Bump Repo Skills 0.26.1 -> 0.29.20

### 2026-12-16

- **PR #227**: chore(loom): resync installed Loom to v0.20.144
- **PR #225**: chore(loom): resync installed Loom to v0.20.136

### 2026-12-13

- **PR #224**: chore(loom): resync installed Loom to v0.20.125

### 2026-12-10

- **Issue #217** (closed): Remove the generated schematic-leg wrapper from GPIO PEX
- **PR #222**: refactor(gpio-pex): replace schematic-leg wrapper with a pin-order header edit

### 2026-12-08

- **PR #221**: chore(loom): resync installed Loom to v0.20.112

### 2026-12-07

- **Issue #48** (closed): T1 item 5 (corner verification): close the two declared ESD gaps (core VDD-VSS rail clamp budget, VDD/DVDD coupling DR) holding item 5 at partial_coverage
- **PR #50**: feat: simulate the core VDD-VSS clamp against a proposed budget and propose no VDD/DVDD coupling
- **PR #220**: chore(loom): resync installed Loom to v0.20.108
- **PR #218**: chore(loom): resync installed Loom to v0.20.103
- **Issue #49** (closed): Re-attest T1 item 1 after the core_pad resize (needs an xschem 3.4.7 host)
- **PR #215**: chore(loom): resync installed Loom to v0.20.101

### 2026-12-05

- **PR #211**: chore(loom): resync installed Loom to v0.20.92

### 2026-12-04

- **PR #209**: chore(loom): resync installed Loom to v0.20.87
- **PR #207**: chore(loom): resync installed Loom to v0.20.86
- **PR #204**: chore(loom): resync installed Loom to v0.20.84

### 2026-12-03

- **Issue #201** (closed): Define the ngspice request envelope once in sim/gpio_common.py
- **PR #202**: refactor: define the klt sim request envelope once in gpio_common
- **PR #198**: chore(loom): resync installed Loom to v0.20.79
- **Issue #146** (closed): Preserve both item-2 KLayout reproduction records and reject out-of-range regeneration writes
- **PR #193**: fix: guard layout regen by KLayout range and keep dual provenance

### 2026-12-02

- **Issue #191** (closed): Reuse each ring corner transform to place the cells along its side
- **PR #192**: refactor: place ring cells with their side transform
- **Issue #154** (closed): Release each Monte Carlo report after validation
- **PR #190**: perf: release Monte Carlo reports after validation
- **Issue #149** (closed): Drop the discarded diode-name list from the layout netlist parser
- **PR #189**: refactor: return the device list directly from parse_spice

### 2026-12-01

- **Issue #158** (closed): create-pr.sh exits 126 when the private config defaults tier exceeds the 128 KiB argument limit

### 2026-11-30

- **PR #177**: chore(loom): resync installed Loom to v0.20.59

### 2026-11-28

- **PR #174**: refactor: share one GPIO core pin table between the gpio cell and the ring
- **Issue #171** (closed): Define the GPIO core pin positions once in the layout generator
- **PR #173**: refactor: load gpio-corners collect.py once per invocation
- **Issue #172** (closed): Load sim/gpio-corners/collect.py once in sim/characterization/build.py

### 2026-11-27

- **PR #168**: chore: ignore loom-daemon's account-ranking cache under .loom/
- **Issue #166** (closed): chore: check-main-clean.sh exits 3 on loom-daemon's untracked account-ranking cache
- **PR #167**: fix: decide the Monte Carlo campaign verdict once in run.sh
- **Issue #165** (closed): Compute the Monte Carlo campaign verdict once

### 2026-11-26

- **PR #164**: refactor: select the Monte Carlo typical corner from the shared axis
- **Issue #162** (closed): Use the shared GPIO typical process corner in the Monte Carlo generator
- **Issue #159** (closed): Reuse the validated ESD clamp corner when deriving capacitance
- **PR #161**: fix: read ESD clamp measurements from validated corner rows
- **Issue #152** (closed): gpio-bi_t: results.tsv does not record each point's DVDD
- **PR #157**: fix: record each bi_t results.tsv point's DVDD in a dvdd column
- **Issue #151** (closed): Use the selected DVDD when reporting foundry bi_t thresholds
- **PR #153**: fix: grade bi_t trip points at their own DVDD, add corrected record

### 2026-11-24

- **PR #143**: refactor: require the wiring argument in gen_ring device helpers
- **Issue #125** (closed): Require wiring when placing devices in the ring layout generator

### 2026-11-20

- **PR #138**: fix: select gpio-pex requests by the deck's DUT include card, not by name
- **Issue #134** (closed): gpio-pex: request generation exits 1 on esd_rail_release ("no Xdut line to reorder"); select GPIO decks by their DUT include
- **PR #136**: ci: pin the signoff grader to klt 0.9.2 and refresh its records
- **Issue #135** (closed): Bump the klt grading pin 0.8.0 -> 0.9.2 and regenerate the verdict of record before item-7 evidence lands
- **PR #130**: fix: keep selftest sandboxes and build outputs under the shared temp dir
- **Issue #128** (closed): Clean up temporary sandboxes after the characterization self-test

### 2026-11-18

- **PR #120**: ci: add merge_group trigger to the signoff workflow
- **Issue #119** (closed): Merge queue: add the merge_group trigger to the required-check workflow(s)

### 2026-11-17

- **PR #115**: build: replace always-green package.json stubs with real repo checks
- **Issue #116** (closed): CI does not run the new pnpm test entry point (join-refusal selftest is agent-only)
- **Issue #112** (closed): Replace vacuous package.json test/lint/check scripts that always exit 0
- **PR #111**: chore(loom): resync installed Loom to v0.19.1306

### 2026-11-16

- **PR #106**: docs: mark DR-0006 Accepted per operator ruling q107 (1b/2c/3b)
- **Issue #96** (closed): Operator ruling: DR-0006 powered-rail transient duty and peak budget
- **PR #104**: chore(loom): resync installed Loom to v0.19.1302

### 2026-11-15

- **PR #101**: docs: record gpio-bi_t capacity-policy exception at the batch-set call site
- **Issue #100** (closed): Decide gpio-bi_t's batch capacity policy: --wait-for-capacity 600 alongside --capacity-retries 3, or record the exception
- **PR #99**: docs: cite tracker item 5 by its real title in DR-0006 item 3(a)
- **Issue #97** (closed): DR-0006 glosses tracker item 5 as "klt rule coverage"; item 5 is "Full corner verification vs a ratified spec"
- **PR #95**: fix: write spec_rows per-key in gpio-corners cite.py
- **Issue #84** (closed): bug: cite.py replaces the whole spec_rows map, silently deleting item 6's declared rows
- **PR #94**: sim: use klt --wait-for-capacity 600 instead of a hand-rolled retry loop
- **Issue #93** (closed): Replace hand-rolled batch-capacity retry in sim/mc/run.sh with klt's --wait-for-capacity
- **PR #90**: spec: propose DR-0006 on powered-rail transient duty and peak budget
- **Issue #85** (closed): Decision record needed: is a transient on a POWERED DVDD rail in the clamp's duty, and under what peak budget?
- **PR #92**: refactor: centralize input-threshold and pad-capacitance spec limits in sim/gpio_common.py
- **Issue #79** (closed): Share the 3 pF pad-capacitance limit and the 0.3/0.7 input-threshold fractions via sim/gpio_common.py
- **PR #89**: characterization: refuse an unresolvable citation join instead of pairing onto an orphan row
- **Issue #82** (closed): sim/characterization: a mis-cited envelope is absorbed by the single-orphan-row join rung instead of failing the build
- **PR #88**: refactor(sim): drop the never-read ROW map in the MC collector and fix its stale docstring
- **Issue #75** (closed): Delete the never-read ROW map in sim/mc/collect.py and correct its stale docstring
- **PR #86**: docs: refresh ROADMAP.md against the 2026-11-14 tracker — all three Now items delivered

### 2026-11-14

- **PR #78**: refactor: define the ratified GPIO spec limits once in sim/gpio_common.py
- **Issue #69** (closed): Share the ratified spec limits via sim/gpio_common.py instead of five literal copies
- **PR #83**: feat(sim): add a powered-rail esd_rail_release deck and make --probe write a record
- **Issue #73** (closed): esd_rail_release request: powered deck, dry-run validation and a one-corner probe (first slice of #45)
- **PR #81**: feat(sim): aggregate cited item-5/item-6 evidence into a per-spec-row report
- **Issue #72** (closed): Characterization report generator for the item-5 and item-6 rows (first slice of #21)
- **PR #74**: refactor(layout): drop dead tie_bar(), STUB_X and stub_stack text= flag
- **Issue #68** (closed): Remove born-dead code in layout/gen_ring.py: tie_bar(), STUB_X, stub_stack text= parameter
- **PR #77**: docs: point item-7 blocker at the runner-image rebake, not closed #40/#53
- **Issue #71** (closed): Correct stale item-7 blocker references in README.md and sim/gpio-pex/README.md
- **PR #70**: docs: roadmap as of 2026-11-13

### 2026-11-12

- **PR #64**: Bump Repo Skills 0.25.10 -> 0.26.1

### 2026-11-09

- **PR #63**: docs(gpio-pex): record extracted leg running with klt diode fix
- **PR #62**: docs(gpio-pex): record A=/P= diode params as cause of extracted-leg ngspice_fatal
- **Issue #53** (closed): gpio-pex: wrap schematic DUT in extracted pin order (pin_order_mismatch)
- **PR #60**: feat(gpio-pex): wrap schematic leg and reorder Xdut to extracted pin order
- **Issue #40** (closed): gpio: DVSS and VSS merge through the substrate, so pex cannot bind the extracted cell
- **PR #54**: feat: tie declared DVSS/VSS pins in gpio-pex, add DR-0004

### 2026-11-08

- **Issue #58** (closed): pex: extraction probe uses gf180mcuA while the repo pins gf180mcuD
- **PR #59**: fix(gpio-pex): pass pinned PDK variant to klt pex and assert it in provenance

### 2026-11-07

- **PR #57**: Bump Repo Skills 0.25.1 -> 0.25.10

### 2026-11-06

- **Issue #55** (closed): Bring README status, maturity position and Reproduce section in line with the signoff record
- **PR #56**: docs: align README status, reproduce and layout with the signoff record

### 2026-11-01

- **PR #52**: Bump Repo Skills 0.24.7 -> 0.25.1

