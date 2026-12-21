# Roadmap

gf180-io-ring is a 5 V I/O ring with ESD cells on the gf180mcu open PDK, ported from
[sky130-io-ring](https://github.com/2AMLogic/sky130-io-ring) and verified with
[klayout-tools](https://github.com/2AMLogic/klayout-tools) (`klt`), xschem and ngspice.
The deliverable it is driving toward is T1 (sim-validated) on the klayout-tools
design-evidence checklist: all 11 items `met` in `manifests/gf180-io-ring.signoff.json`,
at which point the tracker (#5) closes. Two items remain, post-layout verification (7)
and the characterization report (8). Everything here is pre-silicon evidence; no cell is
ESD-rated.

**Status as of 2026-12-21, `main` @ `a74c4c8`.** Tracker: #5 (gap to T1).
`WORK_PLAN.md` is the machine-generated label view; this file is the reasoned plan. The
evidence of record is the signoff verdict, `manifests/evidence/`, the append-only
`sim/*/records/` and the decision records in `spec/decisions/`.

## Where it stands

The verdict of record, `manifests/gf180-io-ring.signoff.json` (klt 0.9.2, checked by
`.github/workflows/signoff.yml`), grades **9 of 11 T1 items `met`**; its `tier` is still
null.

| Item | Grade | Evidence or open work |
|---|---|---|
| 1 Design sources | met | `design/*.sch`, `*.spice`, `manifests/evidence/item1.json`; re-attestation confirmed current (#49) |
| 2 Layout | met | `layout/gen_ring.py`, `layout/gf180_io_ring.gds`, `manifests/evidence/item2.json` |
| 3 DRC clean | met | `manifests/evidence/item3/` |
| 4 LVS clean | met | `manifests/evidence/item4/`; declared `DVSS`/`VSS` substrate join (DR-0004) |
| 5 Corner verification | met | `sim/gpio-corners/records/`; the two declared ESD gaps closed (#48, PR #50) |
| 6 Monte Carlo | met | `sim/mc/records/` |
| 7 Post-layout | unmet, `no_evidence` | `sim/gpio-pex/` harness and seven local probe records; no grid run, #20 behind #61 |
| 8 Characterization report | unmet, `no_evidence` | `sim/characterization/` report on `main` with corner and Monte Carlo columns, not cited; #21 behind #20 |
| 9 Testbenches shipped | met | `attest/item9.json`, `manifests/evidence/item9.json` |
| 10 Repo hygiene | met | `manifests/item10-attestation.json` |
| 11 Power delivery | met | `manifests/evidence/item11/` |

Decision records on `main`, all Accepted: DR-0001 (ESD structure), DR-0002 (PVT corner
set), DR-0003 (rail clamp devices, three amendments), DR-0004 (merged `DVSS`/`VSS` in
pex), DR-0005 (`VDD`/`DVDD` coupling retired on the shared substrate), DR-0006 (powered
rail transient duty), DR-0007 (KLayout version range for layout regeneration), DR-0008
(4.0 V core rail clamp budget).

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

Gaps the repository states and does not yet plan to close: the cross-domain path has no
simulation (README); release of the core `VDD`/`VSS` clamp is not evaluated, since it has
no powered deck (DR-0003 Amendment 3, item 5); and the 5/6 V latch-up and guard-ring
rules are unchecked by the klt deck (`spec/io-ring.md`, klt coverage).

## Now

Measured 2026-12-21: there are no open pull requests, and no open issue carries the ready
label (`loom:issue`). Every open work item is `loom:blocked`. Nothing is startable by an
automated role; the single thread that moves the tier is the one below.

1. **Single-corner batch proof of the extracted GPIO leg (#61).** The local control
   passed all nine `vol_5v` rows with klt 0.10.0 (#61, comment of 2026-12-15), and the
   batch dry run validated. The live submit did not happen, so there is no fleet receipt.
   Done when a `vol_5v` request returns a numeric extracted-leg result from the deployed
   batch runner, recorded under `sim/gpio-pex/records/`. See Blocked and waiting.

## Next

In dependency order, each unblocked by the one before it:

- **Item 7 grid run (#20).** `sim/gpio-pex/run.sh` on the batch fleet, 19 requests, every
  extracted leg numeric. Done when a `klt pex` report with each delta explained per row,
  and a clean `body_bias` block, is cited in `manifests/gf180-io-ring.json` and item 7
  reads `met`.
- **Item 8 `met` (#21).** Add the post-layout column to the per-row report in
  `sim/characterization/`, wrap it in a generic evidence envelope and cite it. #21 also
  carries a suggestion to share the binding-margin arithmetic with the corner collector.
- **Close the tracker (#5).** When `klt signoff` grades the block T1.

## Later

- **One klt pin.** The pins differ by bench: signoff CI 0.9.2, `sim/gpio-corners` 0.10.0,
  `sim/gpio-pex` 0.9.0 by default, `sim/mc` and the item 3, 4 and 11 evidence scripts
  0.8.0. Question first: does regenerating items 3, 4 and 11 under a newer klt change any
  verdict or hash?
- **Rows inherited from the origin.** `spec/io-ring.md` marks the cell set, GPIO function
  list, ring structure and the ESD-evidence wording `pending: sky130-io-ring#2`. Question
  first: what does the origin ratify, and does any row diverge here by decision record?
- **Origin harness on gf180mcu** (spec open question b). Question first: does the origin
  ship a harness, and does it run unchanged with this PDK's model section names?
- **Item-5 margins on the extracted netlist.** Question first: do the item-7 deltas move
  any GPIO row across its limit at the binding corner?
- **Stretch rows** (analog pass-through pad, selectable drive, slew control, in the
  stretch column of `spec/io-ring.md`). Question first: is T1 closed, and does the origin
  define them?

## Blocked and waiting

- **#61, on a host that can submit to the batch fleet.** Its park record (2026-12-15)
  says the proof needs a host runtime with the batch-submit capability and names
  2AMLogic/2am#9353. The reproduction command is on the issue. Whether the deployed
  runner image carries the diode `area=`/`pj=` fix is what that proof would show.
- **#20 (item 7), on #61.**
- **#21 (item 8), on #20.**
- **#66** is an automated hold digest, not work.

Two in-repo texts lag #61 and should not be read as the current blocker: the README's
item-7 paragraph still describes a planned 0.10.0 runner, and `sim/gpio-pex/run.sh`
still defaults `KLT_CLIENT` to 0.9.0, which cannot produce an extracted leg
(`sim/gpio-pex/README.md`).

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
2. Every open item waits on the #61 batch proof. Until a host can run it, should new work
   be proposed on the gaps the repository states but does not track (a simulation of the
   cross-domain path, a powered deck for core `VDD`/`VSS` clamp release), or should the
   block hold until item 7 lands?
3. Should the klt pins be brought to one version before item-7 evidence is cited, or do
   the item 3, 4 and 11 records stay at the 0.8.0 they were generated with?
4. Do the rows marked `pending: sky130-io-ring#2` gate closing #5, or does the block close
   T1 with those rows still pending on the origin?
