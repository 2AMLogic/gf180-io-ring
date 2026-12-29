# gf180-io-ring

A 5 V I/O ring with ESD on the [gf180mcu](https://github.com/google/gf180mcu-pdk)
open PDK — general-purpose I/O, power and ground pads, corner cells and
fillers, assembled into a closed ring — designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the
open-source xschem + ngspice flow.

**Status: all ring cells drawn and clean under klt's DRC deck; pre-silicon evidence only, nothing is ESD-rated.**
The verdict of record, [`manifests/gf180-io-ring.signoff.json`](manifests/gf180-io-ring.signoff.json),
grades 9 of 11 tier-1 items `met`. Monte Carlo (6) and post-layout verification (7) are
unmet: the last citable campaigns ran before the clamp diode resize. Both must be rerun
([Monte Carlo](sim/mc/README.md), [post-layout](sim/gpio-pex/README.md)). Met: design sources (1),
layout (2), DRC (3), LVS (4), corner verification (5), the characterization report (8),
testbenches (9), repo hygiene (10) and structural power delivery (11).
The per-row figures behind items 5 to 7 are in one place,
[`sim/characterization/report.md`](sim/characterization/report.md).
`layout/gf180_io_ring.gds` holds every ring cell (GPIO, `DVDD`, `DVSS` and core-supply pads,
corner, fillers), with the DRC, LVS and ERC evidence under `manifests/evidence/`.
The PDK's own DRC runset checks more rules than klt's deck and still reports 6 violations on the
ring: die-density minimums, which need chip-level fill ([list](manifests/evidence/item3.md)).

The core clamp, its channel shortened to 0.6 µm, peaks at 3.757 V across 15 simulated corners
against the 4.0 V budget in [DR-0008](spec/decisions/0008-core-rail-clamp-budget.md) with the
resistance of the drawn metal included
([record](sim/rail-clamp-routed/records/20261223T101014Z/record.md)), and at 3.492 V without it
([record](sim/gpio-corners/records/20261223T101227Z/record.md)). At 0.8 µm it reached 4.134 V at
one corner with the metal included, over that budget, which sent the length back for decision
([DR-0003](spec/decisions/0003-rail-clamp-devices.md), Amendment 5). The `DVDD` clamp stays
within its 6 V.
The GPIO pad clamps are drawn in wide metal: 0.08 to 0.09 Ω from the landing to a clamp diode
and 0.06 Ω from its tap ring to the rail. Both clamp diodes are 17.8 × 17.8 µm
([DR-0014](spec/decisions/0014-pad-clamp-diode-size.md)). With that metal in series and the whole
1.33 A in one diode, the drop at the landing is at most 2.47 V on the way to `DVDD` and 2.38 V on
the way from `DVSS` over the 15 corners, inside the 3 V budget at every one of them; the diodes
alone drop at most 2.02 V and 2.01 V
([record](sim/pad-clamp-routed/records/20261223T144313Z/record.md)). With 178 µm² diodes the same
check reached 3.44 V and 3.21 V, over the budget at 5 and at 3 corners
([record](sim/pad-clamp-routed/records/20261223T121439Z/record.md)), which sent the size back for
decision. The 3 V budget stands and covers the whole way from the landing to the rail.
[DR-0005](spec/decisions/0005-vdd-dvdd-coupling.md) retires the dedicated cross-domain
coupling on the basis of the shared substrate. Simulated with the two supply pads alone, a 1.33 A
pulse between the supplies puts at most 6.17 V (`DVDD` pulsed) and 4.36 V (`VDD` pulsed) across them
over 15 corners, without pad-to-pad metal or substrate resistance, well diodes or GPIO cells; no limit is specified for it
([record](sim/gpio-corners/records/20261225T131144Z/record.md), DR-0005 Amendment 1).

Before the clamp diode resize, the item-5 GPIO suite was re-run by `klt pex` on the extracted netlist
(19 requests, 3034 delta rows, both legs on the batch fleet) and kept every row within its limit
on the extracted leg of that earlier layout. The largest deltas are the PAD capacitance (+47 % to +90 %; 0.63 pF at
the worst corner against 3 pF), the pad clamp drop from `DVSS` (+32 % to +37 %; 1.75 V against
3 V) and the edges (+1.7 % to +3.2 %; 6.61 ns against 8 ns, 4.49 ns against 5 ns). VOL moves
under 2.1 %, the VOH drop under 0.4 %, the trip points under 0.62 % and the pull resistances
under 0.02 %. Each row's delta is explained from the extracted R and C, and `body_bias` is
`biased`, in the record ([record](sim/gpio-pex/records/20261223T142540Z/record.md)). The
extraction is lumped: the clamp diode's own feed is measured by
[`sim/pad-clamp-routed`](sim/pad-clamp-routed/README.md), not by this run.

Open items:

- **#275, the pad clamp budget with the drawn metal in series.** The resized diodes meet
  the 3 V budget at all 15 corners. Complete the Monte Carlo campaign and rerun the post-layout
  grid against the resized layout before closing the issue.

The upper tiers (T2 to T4) are not supported by this build. ESD robustness is not claimed:
the evidence is simulated clamp behaviour plus rule-clean layout.

**Built agent-native.** Every specification, decision record, testbench, and
line of documentation here is produced by AI agents working from a ratified
spec and an append-only evidence trail — not human-authored work that agents
merely assisted with. Verification is the product: every claim traces to a
recorded result under PVT corners. Where the agents hit friction with the
open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction is
filed as a public issue against the tool itself, so the fix benefits everyone
using gf180mcu, not just this repo.

## Why this block, on this PDK

This is a **port, not a new design**. It follows
[sky130-io-ring](https://github.com/2AMLogic/sky130-io-ring), which is
master for the cell set, the spec structure, the verification harness and
the decision records. The experimental design is the one every fleet port
uses: **the PDK is the variable, not the design.** Anything that breaks here
should be assumed to be the PDK, the deck or the tools before it is assumed
to be the ring.

Both repos open at the same time, so the port runs behind its origin: what
the origin has ratified is inherited; what it has not is tracked there, not
decided twice here.

The difference that matters is voltage. gf180mcu is a dual-gate-oxide
process with 3.3 V and 5/6 V devices, and its foundry I/O library
(`gf180mcu_fd_io`) is a 5 V wide-range GPIO library whose cells carry an
I/O-domain supply pair (`DVDD`/`DVSS`) alongside the core pair. A 5 V ring
reopens the device-level choices — the ESD devices, the clamp, the level
shifter, guard-ring construction and latch-up spacing — and each of those is
re-derived here, with departures from the origin argued in decision records.

Same-PDK prior work exists: `gf180-tmds-tx` drew a custom pad cell with a
diode-clamp ESD structure on this PDK and recorded a pad-ring/ESD survey.
Read it before designing a clamp; adopt what fits or record why not.

## Scope

- **In scope**: a bidirectional GPIO pad cell (driver, receiver, core-side
  level shifting, ESD), I/O-supply and core-supply pad cells with clamps, a
  corner cell, fillers, and a small demonstration ring around an empty core.
- **Not in scope**: the core, the package, and any ESD rating claim before
  measured silicon. The foundry `gf180mcu_fd_io` library is the reference
  and comparison, not something this repo wraps or re-tiles.

## Target specification

The ratified targets (target / fallback / stretch, with rationale) are in
[`spec/io-ring.md`](spec/io-ring.md); what is inherited from the origin and
what is re-derived is in [`spec/porting-plan.md`](spec/porting-plan.md). All
figures are design targets, not results and not ratings. Summary of the target
column (the spec is authoritative):

| Parameter | Target |
|---|---|
| Cell set | GPIO, `DVDD` pad, `DVSS` pad, core-supply pad, corner, fillers |
| I/O supply `DVDD` | 5 V ±10 % (fallback 3.3 V ±10 %) |
| Core interface | 3.3 V ±10 % `VDD`, level-shifted in the pad |
| Pad-side devices | 5/6 V thick-oxide (`nfet_06v0`, `pfet_06v0`, `diode_nd2ps_06v0`, `diode_pd2nw_06v0`) |
| Output drive, 5 V | VOL ≤ 0.4 V at 4 mA sink; VOH ≥ `DVDD` − 0.5 V at 4 mA source |
| Rise/fall (10–90 %) | ≤ 5 ns into 15 pF at 5 V; ≤ 8 ns at 3.3 V |
| Input thresholds | VIL ≤ 0.3·`DVDD`, VIH ≥ 0.7·`DVDD`; hysteresis ≥ 0.4 V at 5 V |
| Pad capacitance | ≤ 3 pF added by the pad, input mode |
| Geometry | 75 µm pitch, 350 µm depth, 355 × 355 µm corner |
| ESD network | pad diodes to `DVDD`/`DVSS` plus a rail clamp; HBM 2 kV is a design target only |
| PVT | 5 process × −40/25/125 °C × `DVDD` ±10 %, including modeled 5/6 V FET process skew |

ESD robustness is a silicon property. Pre-silicon, this repo can show that
the clamp network turns on and carries the intended current in simulation
and that the layout satisfies the ESD and latch-up rules — nothing more.

Maturity ladder: porting plan recorded → spec ratified → GPIO cell simulated
across PVT → cells DRC/LVS-clean → ring assembled, DRC/LVS/ERC-clean →
shuttle seat → measured silicon. **Current position: ring assembled and DRC/LVS/ERC-clean
(items 2 to 4 and 11 `met`); corner verification (item 5) and characterization (item 8) `met`.
Monte Carlo and post-layout verification (items 6 and 7) need fresh campaigns on the resized
diodes. Nine of 11 items are `met` in the verdict of record. No shuttle seat, no silicon.**

## Reproduce

Every committed result regenerates from a cold start. Simulation records are
append-only: a run adds a new `records/<UTC stamp>/`, it never edits one. On a
dispatch worker the multi-corner grids go to the batch fleet.

```console
sim/smoke/run.sh                      # model smoke bench; --bad-model-path is its negative control
sim/esd_clamp/run.sh                  # pad-clamp diode sizing; --bad-model-path is its negative control
sim/gpio-bi_t/run.sh                  # foundry bi_t vs targets; --dry-run validates without simulating
sim/gpio-corners/run.sh               # item 5: 23 requests -> `klt sim` batch fleet
sim/gpio-corners/run.sh --dry-run     # generate and validate every request; no simulation
sim/gpio-corners/run.sh --probe       # local, ONE corner per deck: debug only
sim/mc/run.sh                         # item 6: Monte Carlo, 22 requests via `klt sim --backend batch`
sim/mc/run.sh --dry-run               # generate, `klt sim --dry-run`, check seed determinism
sim/gpio-pex/run.sh                   # item 7 bench: 19 requests, each `klt pex --backend batch`
sim/gpio-pex/run.sh --resume RECORD   # re-submit only the requests a refused launch left without a report
sim/gpio-pex/run.sh --probe           # one corner of one deck, local, for debugging
sim/gpio-pex/run.sh --probe-batch     # the same corner on the batch fleet, kept as a record
python3 -I sim/gpio-pex/collect.py RECORD spec/io-ring.md      # record.md: each row's delta from the extracted R/C
python3 -I sim/gpio-pex/cite.py RECORD manifests/gf180-io-ring.json   # cite the record as item 7 evidence
sim/characterization/run.sh               # item 8: the per-row report and the envelope the manifest cites
layout/regen.sh                       # regenerate the ring GDS twice, assert equal bytes, rewrite the item-2 envelope
layout/regen.sh --check               # regenerate and compare to the committed stream
uvx --from "klayout-tools==0.9.2" klt signoff --attest 10 \
    --inventory manifests/item10-inventory.json \
    -o manifests/item10-attestation.json       # re-attest item 10 first
uvx --from "klayout-tools==0.9.2" klt signoff \
    --manifest manifests/gf180-io-ring.json \
    --tiers-doc manifests/design-evidence-tiers.md \
    --format json > manifests/gf180-io-ring.signoff.json
```

The `sim/gpio-corners`, `sim/mc` and `sim/gpio-pex` grids run on the Spot batch fleet only, with no
local fallback; `--probe` is the single-corner local exception. DRC, LVS and ERC regeneration
commands are in [`manifests/README.md`](manifests/README.md).

See [`sim/README.md`](sim/README.md) and [`manifests/README.md`](manifests/README.md).

## Repo layout

```
spec/          ratified spec, porting plan + decision records
design/        pad cell schematics (xschem) and netlists: gpio, supply pads, corner, filler, ring
sim/           testbenches + PVT corner results (ngspice)
layout/        ring generator, regen script and ring GDS
manifests/     block manifest, signoff verdict of record, evidence/ (DRC, LVS, ERC reports)
measurements/  silicon characterization (empty until tape-out)
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
