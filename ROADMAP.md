# Roadmap

gf180-io-ring is a 5 V I/O ring with ESD cells on the gf180mcu open PDK, ported from
[sky130-io-ring](https://github.com/2AMLogic/sky130-io-ring) and verified with
[klayout-tools](https://github.com/2AMLogic/klayout-tools) (`klt`), xschem and ngspice.
The deliverable it is driving toward is T1 (sim-validated) on the klayout-tools
design-evidence checklist: all 11 items `met` in `manifests/gf180-io-ring.signoff.json`,
at which point the tracker (#5) closes. The characterization report (8) completed the
11-item checklist (#21) before #275 resized the clamp diodes.
Everything here is pre-silicon evidence; no cell is ESD-rated.

**Status as of 2026-12-28, PR #284 after merging `main`.** Tracker: #5
(gap to T1).
`WORK_PLAN.md` is the machine-generated label view; this file is the reasoned plan. The
evidence of record is the signoff verdict, `manifests/evidence/`, the append-only
`sim/*/records/` and the decision records in `spec/decisions/`.

## Where it stands

The verdict of record, `manifests/gf180-io-ring.signoff.json` (klt 0.9.2, checked by
`.github/workflows/signoff.yml`), grades **9 of 11 T1 items `met`**. Items 6 and 7 are unmet pending fresh Monte Carlo and post-layout campaigns on the resized clamp diodes (#275).

| Item | Grade | Evidence or open work |
|---|---|---|
| 1 Design sources | met | `design/*.sch`, `*.spice`, `manifests/evidence/item1.json`; re-attestation confirmed current (#49) |
| 2 Layout | met | `layout/gen_ring.py`, `layout/gf180_io_ring.gds`, `manifests/evidence/item2.json` |
| 3 DRC clean | met | `manifests/evidence/item3/` |
| 4 LVS clean | met | `manifests/evidence/item4/`; declared `DVSS`/`VSS` substrate join (DR-0004) |
| 5 Corner verification | met | `sim/gpio-corners/records/`; the two declared ESD gaps closed (#48, PR #50) |
| 6 Monte Carlo | unmet | rerun on the 17.8 x 17.8 µm clamp diodes outstanding; `sim/mc/README.md` (#275) |
| 7 Post-layout | unmet | rerun on the resized layout outstanding; the historical 19-request grid `sim/gpio-pex/records/20261223T142540Z/` pins the previous GDS (#275) |
| 8 Characterization report | met | `sim/characterization/report.md`, cited through `manifests/evidence/item8.json`: one row per spec row across the corner, Monte Carlo and post-layout columns, each number linked to its record (#21) |
| 9 Testbenches shipped | met | `attest/item9.json`, `manifests/evidence/item9.json` |
| 10 Repo hygiene | met | `manifests/item10-attestation.json` |
| 11 Power delivery | met | `manifests/evidence/item11/` |

Accepted decisions: DR-0001 (ESD structure), DR-0002 (PVT corner
set), DR-0003 (rail clamp devices, three amendments), DR-0004 (merged `DVSS`/`VSS` in
pex), DR-0005 (`VDD`/`DVDD` coupling retired on the shared substrate), DR-0006 (powered
rail transient duty), DR-0007 (KLayout version range for layout regeneration), DR-0008
(4.0 V core rail clamp budget), DR-0013 (17.8 × 17.8 µm GPIO pad clamp diodes, accepted on merge of #284).

Delivered since the 2026-11-14 edition of this file:

- **Item 5 is `met`.** PR #50 merged after its decision records were accepted; #48 closed
  on 2026-12-07. The README records the core clamp peak, 3.881 V across 15 simulated
  corners against the DR-0008 budget.
- **The grading pin moved from klt 0.8.0 to 0.9.2** and the verdict was regenerated (#135).
- **Clamp release across corners (#45, PR #233, closed 2026-12-21).** The 15-corner
  `esd_rail_release` record is `sim/gpio-corners/records/20261221T042931Z/`; DR-0003
  Amendment 3 reads it as 15 of 15 corners released for the `DVDD`/`DVSS` clamp.
- **Item 1 re-attestation (#49)** closed 2026-12-07 as already current; nothing changed.
- A run of single-definition refactors and collector fixes in `sim/` and `layout/`
  (#125 to #234), none of which moved a grade.

Gaps the repository states and does not yet plan to close: the cross-domain path is narrowed, not closed
(DR-0005 Amendment 1 simulates two supply pads only, with no pad-to-pad metal or substrate resistance, no
well diodes and no GPIO cells, so the GPIO-to-core path is unsimulated); and klt's deck checks the ESD,
Dualgate and 5/6 V rules only in part. The 5/6 V tap distance and some ESD and Dualgate rules pass, no
guard-ring rule applies to the layout, and the rest are unmodeled. Inside Dualgate, rules without a 5/6 V
form in the deck apply 3.3 V limits (`spec/io-ring.md`, klt coverage).

## Now

Measured before the diode resize on 2026-12-23: the item-7 grid has run on the batch fleet at `089d4d3`
(`sim/gpio-pex/records/20261223T142540Z/record.md`). The item-5 GPIO suite re-run by `klt pex`
on the extracted `gpio` cell gives 3034 delta rows, none errored, every limited row within its
limit on the extracted leg, `body_bias` `biased`. The largest deltas are the PAD capacitance
(+47 % to +90 %), the pad clamp drop from `DVSS` (+32 % to +37 %) and the edges (+1.7 % to
+3.2 %); each row's delta is explained from the extracted R and C in the record, and item 7
was `met` for that layout. The resized GDS has a different digest, so the old grid is uncited. The run needed `run.sh --resume`: of the twelve archived
attempts, one launch was refused at the fleet's vCPU budget and eleven (on eight requests)
lost a leg to the instance-metadata credential flake of 2AMLogic/2am#9953; two resumes
completed the record.

Item 8 is `met` since #21. `sim/characterization/report.md` carries, for each of the 21
spec rows, the corner-matrix figure, the Monte Carlo yield where one is cited, and the
post-layout extracted leg with its shift against the schematic leg, every number linked to
the record it came from. The manifest cites it through `manifests/evidence/item8.json`, a
generic envelope whose `status` is derived from the rows rather than asserted, and the
verdict of record graded the block T1 before the resize. The report now carries the related
routed-metal record `sim/pad-clamp-routed/records/20261223T144313Z/`: the landing-to-rail
clamp drop is within the 3 V budget on both paths at every corner. The item-6 and item-7
columns will be populated when the reruns are complete.

## Next

In dependency order, each unblocked by the one before it:

- **#275, the pad clamp diodes with the drawn metal in series (PR #284).** The 3 V budget
  stands and DR-0013 records the new diode size. Complete the 43-report Monte Carlo campaign
  (14 already collected) and the 19-request post-layout grid, cite both, then regenerate the
  characterization report, the item-8 envelope and the verdict of record.
- **Close the tracker (#5).** Once `klt signoff` grades the block T1 again, recording that and
  closing the tracker is an owner step: this repo's checklist does not itself grant a tier
  (`manifests/design-evidence-tiers.md`).

## Later

- **One klt pin.** The pins differ by bench: signoff CI 0.9.2, `sim/gpio-corners` 0.10.0,
  `sim/gpio-pex` 0.10.0 by default, `sim/mc` and the item 3, 4 and 11 evidence scripts
  0.8.0. Question first: does regenerating items 3, 4 and 11 under a newer klt change any
  verdict or hash? A newer pin also brings klt's own `spec_rows[]` table on `--manifest`
  reports (klt #6255, after 0.9.2), which could replace the characterization report's
  corner and yield columns but does not read `klt pex`; and `klt yield` and `klt pex`
  still have no `--check` (klt #10803), so a tool-produced item-8 envelope is out of reach
  at every current pin.
- **Rows inherited from the origin.** `spec/io-ring.md` marks the cell set, GPIO function
  list, ring structure and the ESD-evidence wording `pending: sky130-io-ring#2`. Question
  first: what does the origin ratify, and does any row diverge here by decision record?
- **Origin harness on gf180mcu** (spec open question b). Question first: does the origin
  ship a harness, and does it run unchanged with this PDK's model section names?
- **Item-5 margins on the extracted netlist.** The item-7 record answers the question for
  the drawn cell: no row crosses its limit on the extracted leg, and the nearest is
  `rise_3v3` at 6.61 ns against 8 ns. What remains is the thick-oxide margin itself.
- **Stretch rows** (analog pass-through pad, selectable drive, slew control, in the
  stretch column of `spec/io-ring.md`). Question first: is T1 closed, and does the origin
  define them?

## Blocked and waiting

- **#61, no longer waiting.** Two launches on 2026-12-23 were refused with
  `batch_no_capacity`, because stale admission holds took 192 of the fleet's 224 vCPU
  (2AMLogic/2am#10100, closed 08:23 UTC). A later run that day launched both legs and
  returned the numeric extracted result (`sim/gpio-pex/records/20261223T092413Z/record.md`).
- **#21 (item 8)**, no longer waiting: built on the item-7 citations #20 landed.
- **#66** is an automated hold digest, not work.

## Not planned

- An ESD rating or any HBM/CDM claim before measured silicon (`spec/io-ring.md`, README).
- The core, the package, or wrapping the foundry `gf180mcu_fd_io` library (README scope).
- Tiers above T1: the signoff record marks them `tier_not_supported` for this build.
- Relaxing a ratified spec row to make an item pass; changes go through `spec/decisions/`.
- Deciding here what the origin has not ratified; it is tracked there (README, `CLAUDE.md`).

## Open direction questions

1. The README's maturity ladder ends at "shuttle seat → measured silicon", and its current
   position reads "no shuttle seat, no silicon". Once T1 closes, is a shuttle seat an
   intended next step for this block, or does the block stop at T1?
2. Every open item waits on the #61 batch proof. Until the fleet can run it, should new work
   be proposed on the gaps the repository states but does not track (a powered deck for core `VDD`/`VSS` clamp release), or should the
   block hold until item 7 lands?
3. Should the klt pins be brought to one version before item-7 evidence is cited, or do
   the item 3, 4 and 11 records stay at the 0.8.0 they were generated with?
4. Do the rows marked `pending: sky130-io-ring#2` gate closing #5, or does the block close
   T1 with those rows still pending on the origin?
