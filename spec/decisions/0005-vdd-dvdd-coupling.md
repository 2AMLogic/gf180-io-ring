# DR-0005: No dedicated `VDD`/`DVDD` cross-domain coupling

**Status: Accepted.** The operator chose the shared-substrate topology in round
`20261206-r27`, Q18, option `a`. [Ruling on PR #50](https://github.com/2AMLogic/gf180-io-ring/pull/50#issuecomment-7473369774)

This decision is ratified on merge only if the independent EE reviewer has approved
DR-0003 Amendment 2’s hot-corner explanation at the commit being merged. The earlier
market assessment stands. If the ratification procedure requires a market key on that
commit, renew it before merge. [EE recheck scope](https://github.com/2AMLogic/gf180-io-ring/pull/50#issuecomment-6637360770)

## Context

`spec/io-ring.md` §ESD network lists, for "core rails ↔ I/O rails": "shared p-substrate
between `DVSS` and `VSS`; `VDD`/`DVDD` coupled by a clamp or diode pair, decision
record to follow". DR-0003 left the record open. No cell draws such a coupling, and
`manifests/gf180-io-ring.json` listed `esd_vdd_dvdd_coupling` as a gap before this decision.

## Decision

**None drawn: the coupling is "not applicable" in this ring.** The spec's "clamp or
diode pair" is read as the candidates, and this record picks neither.

Reason. The ring merges the two grounds: `DVSS` and `VSS` are one p-substrate (no
deep-Nwell isolation is drawn; LVS declares the `DVSS|VSS` short, `layout/README.md`).
Each supply then already has a clamp to that common node, so a `VDD`↔`DVDD` stress has
a path through two elements in series, with no `VDD`–`DVDD` device between them:

- `DVDD` high against `VDD`: `DVDD` clamp (DR-0003 Amendment 1) to `DVSS`≡`VSS`, then
  the drain-to-substrate diode of the core clamp's `nfet_03v3` forward into `VDD`.
- `VDD` high against `DVDD`: core clamp (DR-0003 Amendment 2) to `VSS`≡`DVSS`, then
  the drain-to-substrate diode of the `DVDD` clamp's `nfet_06v0` forward into `DVDD`.

A back-to-back diode pair between `VDD` and `DVDD` would add a path that bypasses the
clamps and would be a diode between a 3.3 V and a 5 V rail that conducts whenever the
supplies are sequenced the wrong way round. A third clamp would add layout and area for
a path the two existing clamps and the common substrate already provide.

## Alternatives considered

- **Back-to-back diode pair**: rejected, as above (sequencing hazard; bypasses the clamps).
- **A `VDD`↔`DVDD` clamp**: rejected, as above (a third clamp for a path that exists).
- **Draw one and simulate it**: rejected: it needs new layout for the cell that carries
  it and gains a path the substrate already gives.

## Consequences

- `esd_vdd_dvdd_coupling` is retired from item 5's declared gaps by this decision.
  `spec/io-ring.md` keeps its sentence until the operator edits it; this record does not
  edit the ratified spec.
- The cross path is argued from the netlist and the merged substrate. It is **not
  simulated** here: no bench forces `VDD` against `DVDD` through both clamps, so the
  statement is a design argument, not a measured result. A bench for it would be a new
  request beside `esd_rail` and `esd_core_rail`.
- The decision depends on the shared substrate confirmed in DR-0004 (#40).
  Isolating the grounds would require revisiting this decision.
- No rating or qualification is claimed.

## Amendment 1 (issue #305): the cross path, simulated

Appended; the decision and the text above are left as written. The decision does not change.
This replaces only the statement under Consequences that the path is not simulated.

Evidence: [`record.md`](../../sim/gpio-corners/records/20261225T131144Z/record.md)
(`esd_cross_domain`, 15 PVT corners, batch fleet). A `dvdd_pad` and a `core_pad`, unpowered,
grounds joined and floating; the `esd_rail` pulse (1.33 A, 10 ns rise) from one supply into the
other. No limit is specified for this path, so these are reported values, not a pass or a rating.

This differs from the origin. `sky130-io-ring` ESD.7 (operator ruling 2026-12-22) makes the PDK
model validity ranges the only limit on a simulated ESD result. This repository has not adopted
that rule or a gf180 equivalent, and this amendment does not decide it (tracked in #325): the voltages here (up to
6.17 V between the supplies, 5.41 V from `DVDD` to ground) have not been checked against any model
range. Appended 2026-12-25: [DR-0012](0012-model-validity-limit-on-simulated-esd.md) (Proposed)
recommends declining the rule for now. The sources it searched gave no model-validity voltage
interval for the devices in this deck. Its comparison with measured FET sweeps leaves this
record's model-range question open.

| | `DVDD` pulsed, `VDD` return | `VDD` pulsed, `DVDD` return |
|---|---|---|
| Between the supplies, peak, over the corners | 4.57 to 6.17 V | 3.58 to 4.36 V |
| Return supply below ground | 0.84 to 1.02 V | 0.86 to 1.04 V |
| Driven supply above ground, against its single-rail record | within 0.03 V | within 0.01 V |
| Return clamp FET **junction** share at 110 ns (full 1.33 A) | 90.4 to 98.2 % | 97.2 to 99.7 % |

- **In these netlists, the path described above conducts at full current.** The driven clamp's channel
  carries the pulse to the common ground, and the return clamp FET's drain junction carries most of
  it into the return supply. The rest of the return current is that FET's channel. At 110 ns every
  other branch together is at most 0.01 mA.
- **What the voltages are robust to, and what they are not.** Between the drawn cells and the two
  controls, the return current moves to other modeled elements and the voltage between the supplies
  moves by about 1.1 to 1.4 V. That comparison is ONE corner, run locally with unstaged models (below);
  it is not a 15-corner result. It is not a statement that the voltages are accurate. They have **not
  been checked against any model validity range**. The record keeps no per-device terminal voltages,
  so a per-device model-range reading cannot be taken from it.
- **One model limit, checked by a probe (not evidence).** The EE review of this amendment read the
  return junction's 1.2 to 1.33 A as about 13 times the card's `ijthsfwd` = 0.1 A, above which BSIM4
  (`diomod` = 1) linearises the diode. ngspice applies that limit per multiplier instance, and the
  clamps are `m` = 56 and `m` = 48, so each instance carries at most 28 mA. Probe (ngspice-47, pinned
  model revision, `typical`, 27 C, `nfet_03v3` with the drawn W/L and junction geometry): `m` = 56
  at 1.33 A and `m` = 1 at 1.33/56 A both give 0.946 V; `m` = 1 at 1.33 A gives 1.309 V. So the drop
  is not in that linearised region. That says nothing about the foundry's fit range.
- **The split between branches is model-structure-dependent.** The share is among the elements these
  netlists contain. They have no n-well-to-substrate diode, and this polarity forward-biases the
  return supply's n-wells by about 1 V, so a real structure could divide the current differently.
- **The early voltage spike is not fully accounted for.** With `DVDD` pulsed at 10 of 15 corners, and
  with `VDD` pulsed at 4, the voltage between the supplies peaks at 1.5 ns, as the trigger turns on
  with about 66 mA injected. At those 14 corner-polarity points the current not in the listed branches
  is up to 17.4 % (`DVDD` pulsed) and 19.4 % (`VDD` pulsed) of the current then injected, against a
  declared tolerance of 2 % of that current: **the accounting does not close there**, the record gives
  no junction share for them, and the remainder is not separated. In the listed branches, with `DVDD`
  pulsed the return clamp's *channel* carries 42 to 71 mA and its junction 0.01 to 36 mA; with `VDD`
  pulsed the junction carries 45 to 72 mA and the channel 7 to 30 mA. At the other 16 points the
  voltage peaks during full current and the remainder is within tolerance.
- **Negative controls, ONE corner only** (typical, 25 C; run locally with klt
  0.10.12.dev16, models not staged per job, so not strictly comparable with the batch rows; the
  fleet had no capacity for the 15-corner submits, including on a second attempt). Voltage between the supplies at 110 ns:

  | Return-side clamp FET | `DVDD` pulsed | `VDD` pulsed |
  |---|---|---|
  | as drawn | 4.85 V | 3.87 V |
  | removed | 5.98 V | 5.16 V |
  | drain/source junctions removed, channel kept | 5.95 V | 5.28 V |

  Without the junction, the trigger inverter `pfet`'s drain-to-n-well diode takes most of the
  current (0.97 and 1.22 A) and the channel the rest.

Not in these decks, so not in these numbers: metal and substrate resistance between the pads (which
would add to the voltage), n-well-to-substrate diodes (the netlists have none), and the GPIO cells
and other pads of a ring, which also sit on `DVDD` and `VDD`. No rating or qualification is claimed.

On 2026-12-26, #325 recorded the automated selection to decline a gf180mcu equivalent of
ESD.7 for now. [DR-0012](0012-model-validity-limit-on-simulated-esd.md) remains Proposed.
The cross-domain peaks above remain report-only.
