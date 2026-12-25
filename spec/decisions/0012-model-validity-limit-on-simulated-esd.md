# DR-0012: A model-validity limit on a simulated ESD result — whether to adopt the origin's ESD.7

**Status: Proposed.** The decision is the operator's, as for DR-0006 and DR-0011.
The record states one verdict, **decline**, as its recommendation: this
repository does not adopt an equivalent of the origin's ESD.7 now, because the
thing ESD.7 is made of — a model validity voltage range the PDK publishes — does
not exist for gf180mcu in any citable source read for this record. The one
candidate that could replace it, the foundry's measured characterisation sweeps
in the upstream model repository, is not called a validity range by any
document; turning it into one would be this repository's interpretation where
the origin's operator had a foundry page. That is left to the ruling.

**What does exist, and the ruling should see it.** GlobalFoundries' published
design manual and electrical parameters specification state *reliability* and
*process* voltage limits for these devices. They are DC or wafer-test figures,
not model validity ranges and not pulse ratings. Some recorded and probed peaks
exceed them ("The foundry's published voltage limits", below).

The record moves no limit: no deck, no manifest row, no spec row. No cell gains
an ESD claim from it. Numbering: `main` holds DR-0001 to DR-0011 and no open PR
takes 0012 (checked 2026-12-25).

## Context

`sky130-io-ring` ESD.7 makes the PDK model validity ranges the only limit on a
simulated ESD result. Its operator adopted them on 2026-12-22 for the 5 V
devices and the junction diodes (ruling on sky130-io-ring#296, recorded in its
DR-0004, "Adopted limit"). This repository simulates ESD pulses and has no rule
saying whether a simulated device voltage is inside what the models can be
trusted for. DR-0011 item 2(b) already recommends against adopting a range for
the powered core rail "for lack of a source"; it is Proposed and covered the
3.3 V devices only. DR-0005 Amendment 1 (PR #320, merged 2026-12-25) states
the divergence and defers the question here; this record appends a pointer
to that amendment and changes nothing else in it.

**Name collision.** In this repo `ESD.1`–`ESD.10` are gf180 DRC implant rules
(`spec/io-ring.md`, klt coverage). Any limit this record ever leads to needs a
name that is not `ESD.n`.

## What the origin has, and what it rests on

Read from `2AMLogic/sky130-io-ring` `main` at `54ae6aaae71e6cf45b412952d98814d6be9a1fab`
(2026-12-25): `spec/io-ring.md` (blob `9b43759d`) and
`spec/decisions/0004-esd-network-topology.md` (blob `9af75f81`).

- **Row ESD.7.** Throughout every simulated HBM pulse each standard or ESD
  5 V MOS keeps signed VDS, VGS and VBS inside the intervals of a validity
  table in its DR-0004, and each junction diode keeps |V| at or below 5.0 V in
  either polarity. An excursion fails ESD.7 and is reported as "outside model
  validity".
- **What the ranges are.** A published SkyWater device-details page states
  them as model validity, "not breakdown ratings". The ranges are sky130
  model ranges; none is carried into this record.
- **What the ruling did.** It adopted those ranges as the *only* limit on a
  simulated ESD result for the 5 V devices and the junction diodes. It fills
  no gap: absolute maxima, failure currents and the diodes' current and area
  ranges stay unknown. It does not cover the thin-oxide core devices. And it
  "ratifies nothing": both the origin's spec and its DR-0004 still read
  *proposed; ratification pending*.

So the rule this repo is asked to adopt or decline has two parts: a *form*
(signed terminal-pair intervals per device, excursion reported, nothing else
limited) and a *source* (a published validity range). This record finds that
the source is the part gf180mcu lacks.

## What was looked for

DR-0011's search is repeated here at the pinned revision and extended to the
5/6 V devices, the junction diodes and the upstream model repository. All
reads are of 2026-12-25.

| Where | Revision or file | What is there | What is not |
|---|---|---|---|
| `libs.tech/ngspice/sm141064.ngspice`, header | open_pdks `c6d73a35f524070e85faff4a6a9eef49553ebc2b`, `gf180mcuD`; document YI-141-SM064, Revision 9; file sha256 `6edba54d…1b1aa` | Class labels: "Subcircuit model for 6.0V NMOS", "Model for 6.0V N+/Psub diode", and the same for 3.3 V | Any voltage range for a FET or a diode |
| same file, `nfet_06v0.0`, `.1` and `pfet_06v0.0` cards | same | `lmin`, `lmax`, `wmin`, `wmax` geometry bins only (`nfet_06v0`: L 0.7–50 µm and 0.6–0.7 µm, W 0.3–100 µm; `pfet_06v0`: L 0.5–50 µm). `igcmod = 0`, `igbmod = 0`: no gate-current or oxide-breakdown model. `diomod = 1`. Impact-ionisation coefficients with no stated range | A voltage range (as DR-0011 found for the 3.3 V cards) |
| same file, `.LIB dio` | same | `diode_nd2ps_06v0`: `bv` 11 V, `ibv` 1 mA; `diode_pd2nw_06v0`: `bv` 10.5 V; `diode_nw2ps_06v0`: `bv` 14 V; the 3.3 V diodes 11, 10.5 and 11 V. Reverse-breakdown fit parameters, as `design/README.md` and DR-0006 read them | A forward or reverse validity range, a current or area range |
| same file, header lines 89–91 | same | The only voltage limit stated in the file: the MIM capacitors are "usable for Volt <=6V across capacitor" (`cap_mim_1f5fF`, `cap_mim_2f0fF`) and <=20 V (`cap_mim_1f0fF`) | Relevance to a FET, diode or moscap; no clamps here use a MIM cap |
| `libs.tech/ngspice/smbb000149.ngspice` | same revision; sha256 `14451e92…` | The 10 V LDNMOS/LDPMOS card ("0.18um MCU 10V high voltage process"). Not used by any deck here | A range for a 5/6 V device |
| the whole installed variant: 897 files under `libs.tech` and `libs.ref` with `.gds` and `.mag` excluded, searched for absolute maximum, validity, withstand, reliability, breakdown, damage, operating and maximum voltage | same revision | The KLayout device generators' parameter help ("Operating Voltage [3.3V, 5V, 6V]" for FETs, "[3.3V, 5V/6V]" for diodes) and the `ldpmos.drc` comments about metal reliability | A `docs/` directory, a datasheet, any rating. `SOURCES` holds the revision line only |
| `google/gf180mcu-pdk` at `de3240d7529a6970437ac3344820aaae7839f215`, `docs/physical_verification/design_manual`, chapter 14.1 "Chip Operating Conditions" | the foundry's design manual as published; the repository calls itself an "experimental preview" | Maximum DC voltages across the gate oxide, a 10 % supply tolerance and a drain and gate voltage ceiling (next but one section) | A model validity range, or any figure for an ESD pulse |
| same repository, `docs/analog/spice/elec_specs` | "Electrical Parameters Specification For 0.18um 3.3v/6v" | Wafer-test limits: BVDSS, BVDSF, oxide and junction breakdown, maximum operating voltage of the MIM capacitors | A model validity range, a diode forward limit, a current rating |
| same repository, `docs/analog/model_parameters` | "Model Reference Guide"; cites the specification as YI-141-EP059 | MOS extraction from DC I–V at −40, 25 and 125 °C "under zero and different biases"; geometry ranges per model; diode temperatures | The bias voltages of that extraction, or a voltage range for any model. Several "limitations" sections read "To be added" |
| upstream `fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr` at `faef89e8c1b392733c32820a7b12e3a3847cc18c`, the commit `nodeinfo.json` records as the installed primitive library | whole tree searched with the same keywords | `docs/` holds `code-of-conduct.rst` and `contributing.rst` only. `models/ngspice/README.md` describes the files and says `smbb000149.ngspice` is the "High voltage devices model card" | A device document. The same generator help strings as above, nothing more |

YI-141-SM064 Revision 9, the document the model header names and the natural
place for a validity statement, was looked for in the two public repositories
above and not found there. No other place was searched for it.

The simulation cannot supply the missing fact either: with `igcmod = 0` the
models have no gate-oxide failure, and snapback is not in them (DR-0003
Amendment 5 item 7). A simulated voltage is a value the model computes with,
not one it judges.

## Per device: validity range, and the measured sweeps beside it

**Validity voltage range: unknown for every device below.** No document or
model file read states one. Nothing in the table is carried over from sky130
or set here.

The last column is a different thing and is not a validity range: the foundry's
measured characterisation data that ships in the upstream model repository at
the commit above (`models/180MCU_SPICE_DATA_clean/gf180mcu_data`, described in
its README as the "clean data and sweeps used for simulation"). It says what
was measured and swept. No document says the compact models are valid over it,
and a sweep's end is not a statement about where a model stops being accurate.

| Device model | Where it is pulsed here | Validity voltage range | Measured sweep in the upstream data, with its corners and temperatures |
|---|---|---|---|
| `nfet_06v0` | `dvdd_pad` clamp and inverter, `gpio` driver, pulls and receiver | **unknown** | VDS 0 to 6.6 V, VGS 0 to 6.0 V, VBS −3.0 to 0 V; W 0.3, 1, 5, 10 µm; L 0.6, 0.7, 1, 5, 10 µm; **typical only**; −40, 25, 125 °C |
| `pfet_06v0` | `dvdd_pad` trigger resistor and inverter, `gpio` driver, pulls and receiver | **unknown** | VDS 0 to −6.6 V, VGS 0 to −6.0 V, VBS 0 to 3.0 V; W 0.3, 1, 5, 10 µm; L 0.5, 0.55, 1, 5, 10 µm; **typical only**; −40, 25, 125 °C |
| `nfet_03v3`, `pfet_03v3` | `core_pad` clamp, inverter and trigger resistor; `gpio` core-side devices | **unknown** (DR-0011 item 2) | VDS 0 to ±3.3 V, VGS 0 to ±3.3 V, VBS ∓3.3 to 0 V; W 0.22, 0.5, 1, 5, 10 µm; L 0.28, 0.5, 1, 5, 10 µm; **typical only**; −40, 25, 125 °C |
| `diode_nd2ps_06v0`, `diode_pd2nw_06v0` | `gpio` pad clamps `D_dn`, `D_up`; `sim/esd_clamp` | **unknown** | V from −12.13 V to +1.13 V in 0.13 V steps, areas 50 and 100 µm², typical, `ff`, `ss`; −40, 25, 125, 175 °C. Forward current at the top of the sweep, typical/25 °C, 100 µm²: 22.5 mA (`nd2ps`) and 27.9 mA (`pd2nw`) |
| `cap_nmos_06v0`, `cap_nmos_03v3` | trigger capacitors `XC_tio`, `XC_tco` | **unknown** | C–V only: Vj −6.6 to 6.0 V (`cap_nmos_06v0`) and −3.3 to 3.3 V (`cap_nmos_03v3`), 0.1 V steps, all three `moscap_*` sections; −40, 25, 175 °C |

Three things in that column matter for any reading taken from it. The measured
MOS geometries do not include the rail clamps (W 100 µm at L 0.8 µm and
0.6 µm) or the trigger resistors (W 1 µm at L 20 µm). The measured forward
diode sweep stops at +1.13 V and about 0.23 mA per square micrometre (22.5 mA
per 100 µm²), where the pad clamp carries 1.33 A in 178 µm². And the FET
body junctions are inside the FET models (`diomod = 1`), not `.LIB dio`
cards: the measured FET sweeps bias them in reverse only (VBS −3.0 to 0 V on
the 6 V NMOS, with the drain at or above the body), so no measured
forward-bias sweep of a FET junction was read.

## The unpowered decks at one corner

**Probes, not evidence.** One corner per deck, typical/25 °C, run on the
dispatch host on 2026-12-25 from the worktree of this record's PR. They are
admissible only as DR-0003 Amendment 1 item 2 admits its host probes. They are
not a corner grid and they re-grade nothing.

- **Command.** `ngspice -b <deck>.cir`, one deck at a time, with an isolated
  `HOME` and `NGSPICE_MEAS_PRECISION` unset. ngspice-47 on the host, binary
  sha256 `39ca1adb…`. Models: the pinned revision, `sm141064.ngspice`
  `6edba54d…` and `design.ngspice` `091cb530…`, read from a throwaway copy of
  the revision.
- **Committed decks, untouched.** `esd_rail.sp` of record
  `20261028T182957Z` (`ed0f0a49…`) and `esd_core_rail.sp` of record
  `20261223T101227Z` (`604f0669…`). Each probe includes a copy of the deck
  body whose only difference is the `.include` path of `design.ngspice`;
  `dvdd_pad.spice` (`8e9950d1…`) and `core_pad.spice` (`29db895e…`) are the
  records' copies.
- **Reproduced.** With only the record's own two `.meas` cards and the vectors
  saved, `v_peak` reads 4.43749 V and 2.89857 V, the records' printed values;
  `v_end` 3.89610 V against 3.89613 V and 2.89800 V against 2.898 V.
- **Forming the terminal pairs.** Each signed pair below is the extreme, over
  the whole 130 ns window, of a difference of two saved node voltages.
  Forming it inside ngspice with `.meas … par('v(a)-v(b)')` instead changed
  the run: a copy of each deck carrying 16 `par()` cards (28 and 27 `.meas`
  cards in all) reads `v_peak` 4.43723 V and 2.89961 V, 0.26 mV and 1.04 mV
  off the record, and a single `par()` card on the rail node alone already
  moves the core peak by 0.32 mV. Plain
  `v(node)` `.meas` cards do not. That matters for any deck that would have to
  record these pairs (below).
- **Probe deck digests**, sha256: `esd_rail` `8fe44a3a8e70f591…`, `esd_core_rail`
  `eef58ab8742d42e8…`; the post-processing script `9916231801ccddfe…`.

Every body in `dvdd_pad.spice` and `core_pad.spice` is tied to its device's
source rail, so VBS is 0 V on all eight FETs and VDB equals VDS.

`esd_rail`, the `DVDD` clamp, `*_06v0` devices. Volts, signed, over 0–130 ns.

| Instance | Role | VDS | VGS | VGD |
|---|---|---|---|---|
| `XMP_rio` W 1 µm, L 20 µm | trigger resistor, `pfet_06v0` | −3.650 to +0.758 | −4.437 to 0 | −0.911 to 0 |
| `XC_tio` 40 × 40 µm | trigger capacitor, `cap_nmos_06v0` | 0 to +0.911 | — | — |
| `XMP_iio` 10 × 10 µm, L 0.55 µm | inverter `pfet_06v0` | −3.354 to +0.852 | −3.650 to +0.758 | −3.068 to +0.071 |
| `XMN_iio` 20 µm, L 0.7 µm | inverter `nfet_06v0` | 0 to +3.884 | 0 to +0.911 | −3.068 to +0.071 |
| `XMN_clampio` 48 × 100 µm, L 0.8 µm | clamp `nfet_06v0` | 0 to +4.437 | 0 to +3.884 | −3.354 to +0.852 |

`esd_core_rail`, the core clamp, `*_03v3` devices.

| Instance | Role | VDS | VGS | VGD |
|---|---|---|---|---|
| `XMP_rco` W 1 µm, L 20 µm | trigger resistor, `pfet_03v3` | −2.045 to +0.661 | −2.899 to +0.037 | −0.994 to 0 |
| `XC_tco` 30 × 30 µm | trigger capacitor, `cap_nmos_03v3` | 0 to +0.994 | — | — |
| `XMP_ico` 8 × 50 µm, L 0.28 µm | inverter `pfet_03v3` | −2.052 to +0.773 | −2.045 to +0.661 | −1.728 to +0.271 |
| `XMN_ico` 4 × 70 µm, L 0.28 µm | inverter `nfet_03v3` | 0 to +2.666 | 0 to +0.994 | −1.728 to +0.271 |
| `XMN_clampco` 56 × 100 µm, L 0.6 µm | clamp `nfet_03v3` | −0.037 to +2.899 | 0 to +2.666 | −2.052 to +0.773 |

The sense node (`tio` 0.911 V, `tco` 0.994 V) and the clamp gate (3.884 V,
2.666 V) are not kept by either record; the unpowered decks record the rail
peak alone.

**Read against the measured sweeps, as context and as nothing else.** At this
corner every terminal pair of both clamps is inside the foundry's measured
VDS and VGS sweep for its device. Over the recorded 15 corners the picture
does not hold everywhere:

- **`DVDD` clamp, unpowered.** The rail peaks at 3.774 to 5.390 V
  (`20261028T182957Z`) and at 5.475 V with the drawn metal
  (`sim/rail-clamp-routed`), against a measured VDS sweep to 6.6 V. The clamp
  gate at other corners is not recorded.
- **Core clamp, unpowered.** The rail peaks at 2.615 to 3.492 V
  (`20261223T101227Z`) and at 3.757 V with the drawn metal, against a measured
  VDS sweep to 3.3 V. At the slow, hot corners the clamp drain is 0.19 V, and
  0.46 V with the metal, above the top of the measured sweep.
- **Pad diodes at the HBM current.** `esd_pad` reads 1.046 to 1.149 V
  (`vf_up_hbm`) and 1.216 to 1.283 V (`vf_dn_hbm`) forward. Every `vf_dn_hbm`
  row is beyond the +1.13 V top of the measured forward sweep; of the
  `vf_up_hbm` rows only the five at −40 °C are, and the 25 and 125 °C rows
  (1.046 to 1.114 V) are inside it. The diode's share of the 1.33 A is not
  recorded. In
  `sim/pad-clamp-routed`, where one 178 µm² diode carries the whole current,
  the diode alone reads 2.27 to 2.87 V: about 33 times the current density at
  the top of the measured forward sweep.
- **Powered decks.** DR-0006's and DR-0011's host probes put the clamp drain
  at 8.66 V (`DVDD`) and 7.90 V (core `VDD`), both report-only.
- **Cross path (DR-0005 Amendment 1).** The driven `DVDD` rises to 5.41 V,
  inside the measured VDS sweep. The return clamp's drain junction carries 90
  to 99.7 % of the pulse forward, at 0.84 to 1.04 V, a bias no measured FET
  sweep read for this record covers.

None of that is a failure, and none is a rating. It says where the compact
models extrapolate beyond the foundry's measured data. "Inside the sweep" is
not "valid", and "outside" is not "breakdown": no document says either.

## The foundry's published voltage limits

Read at `google/gf180mcu-pdk` `de3240d7`. Neither source is a model validity
range, and neither states a figure for an ESD pulse.

| Source | 3.3 V devices | 5/6 V devices |
|---|---|---|
| Design manual 14.1.4.2, maximum DC voltage "between the gate and any other FET node" | 3.63 V | "6.5V/6V for 5V/6V process thick gate" |
| Design manual 14.1.2, supply overshoot tolerance and drain and gate ceiling: 10 % over nominal or maximum operating voltage | 3.63 V | 5.5 or 6.6 V, for 5 V or 6 V |
| Specification, oxide breakdown `BVox`, smallest magnitude | 7 V | 12 V |
| Specification, `BVDSS` minimum (NMOS / PMOS magnitude) | 7 / 6.5 V | 8.5 / 8.5 V |
| Specification, `BVDSF` minimum (NMOS / PMOS magnitude) | 6.5 / 6.5 V | 8.5 / 8.5 V |

The manual lets the gate voltage exceed the DC figure periodically, by an
amount that depends on the duty cycle and TDDB lifetime, and gives no number.
The breakdown figures are wafer-test limits on stated geometries (for `BVDSS`,
L 0.28 µm and 0.7 µm / 0.55 µm), shorter than either rail clamp.

Set beside the recorded and probed peaks, as context only:

- **Unpowered `DVDD`** (up to 5.475 V): below the thick-oxide DC figures.
- **Unpowered core:** the recorded corners (up to 3.492 V) are below 3.63 V.
  With the drawn metal the peak is 3.757 V, 0.13 V above it. `XMP_rco` has its
  gate on `VSS` and its source on `VDD`, so that is its gate-source voltage.
- **Powered `DVDD`** (8.66 V, report-only): above both thick-oxide DC figures,
  and above the 8.5 V `BVDSS` minimum.
- **Powered core `VDD`** (7.90 V, host probe of DR-0011): above the 3.63 V DC
  figure, the 7 V oxide breakdown minimum and the 7 V NMOS `BVDSS` minimum.
  The trigger resistors have the rail across their gate oxide.

A pulse of about 100 ns is not DC, so an excursion here is neither a failure
nor evidence of damage. It does mean DR-0011 item 2(b)'s "for lack of a
source", and any reading of DR-0006 that assumes no foundry figure exists,
should be revisited: figures exist, though none is stated for a pulse. This
record edits neither.

## Decision items

### 1. Adopt the origin's ESD.7 as written: the PDK model validity ranges as the only limit?

- **(a) Adopt.** Rejected, and not available. The rule is made of a published
  validity range; none was found for gf180mcu, at the pinned model revision, in
  the installed variant, in the upstream model repository at its pinned commit
  or in the published documentation.
  Adopting the rule without the range would either import sky130's numbers,
  which are another process's model ranges, or write a range here. DR-0011
  item 2(b) says of the same move that "a range written for this PDK would be
  invented".
- **(b) Decline to adopt it now.** (Recommended.) Not because the origin's rule
  is wrong for the origin, but because its source has no counterpart here. This
  is the verdict of this record: **decline**. It leaves the question open to
  reopen when a citable range appears (Consequences).

### 2. Adapt it: keep the form and replace the source?

- **(a) The class labels, "6.0V" and "3.3V".** Rejected. A model header that
  says "Subcircuit model for 6.0V NMOS" is a device class, not a validity
  statement. DR-0008 already declines the 3.3 V label as a bound (it is below
  the 3.63 V supply corner), and DR-0003 Amendment 1 item 3 keeps 6.0 V an
  assumption, not a spec row.
- **(b) The `bv` fit parameters, 11 V and 10.5 V.** Rejected. They fit reverse
  breakdown and say nothing about the forward or operating range, which is
  where every ESD current in this ring flows. `design/README.md` and DR-0006
  already read them so.
- **(c) The foundry's measured characterisation sweeps.** **Not recommended
  without an operator ruling.** It is the only candidate with a citable
  revision, and the table above gives it. Against it: no document calls it a
  validity range; the measured geometries do not include the clamps or the
  trigger resistors, so a voltage reading from it would be about a sweep
  taken on other geometries; for the diodes it would mark every HBM-current
  row outside, which is true of the extrapolation and changes nothing any
  bench here can do; and the models carry no breakdown, so a reading inside
  the sweep would still say nothing about survival. In the origin the
  operator adopted a rule with a foundry statement behind it. And the FET data
  was measured at the typical corner alone, while this repository grades every
  analog result over 15 PVT corners: a fit domain taken from it would be a
  typical-corner domain applied to `ff` and `ss` results. Here the
  equivalent choice would be to adopt one with an interpretation behind it.
  That is the operator's to make, not the Builder's, and if it is made the
  next section says what it would require.
- **(d) Do not adapt.** (Recommended, with 1(b).)
- **(e) The foundry's published reliability and wafer-test figures**, as
  ceilings on terminal pairs. **Not recommended without an operator ruling.**
  This is the class of source `sg13g2-io-ring` uses (`main` at `eaaa1ad9`):
  its ESD.6 holds |VGS| and |VGD| to 3.30 V, with a provisional 4.0 V in the
  pulse window, and its ESD.7 holds |VDS| to 5.3 V, a published minimum
  breakdown. gf180mcu has the counterpart, tabulated above. It is not the
  origin's ESD.7: the DC figures carry no pulse allowance, so a pulse ceiling
  would have to be chosen here, and the breakdown minima are process-control
  figures on other geometries, not transient ratings. It is nevertheless a
  better-sourced bound than 2(c), and the operator should weigh it.

### 3. With neither adopted nor adapted, what bounds a simulated ESD result?

- **(a) Nothing changes from the status quo.** (Recommended.) The declared
  design budgets stay what they are, each an assumption and none a rating:
  the 6.0 V unpowered `DVDD` peak (`V_RAIL_BUDGET`; the `*_06v0` class label,
  DR-0003 Amendment 1 item 3), the 4.0 V unpowered core peak (`V_CORE_BUDGET`;
  a headroom ratio, DR-0008), and the 3.0 V forward drop at 1.33 A
  (`VF_BUDGET`; `design/README.md`). The release assessments stay bench
  assumptions (`REL_*`, `CORE_REL_*`). The powered-deck peaks stay
  report-only (DR-0006; DR-0011, Proposed). No per-device terminal voltage is
  checked, and none is recorded beyond the rail and, in the release decks, the
  clamp gate. The foundry figures above are not adopted as limits; they are on
  record so that the budgets are not read as covering them.
- **(b) Write a bound that is not sourced.** Rejected, for the reasons of
  items 1 and 2 and of DR-0006 item 2 and DR-0011 item 2.

## If the operator rules for 2(c): what an adapted rule would be

Written so the ruling can be acted on without a second record of this kind.
Each item is part of the recommendation only if 2(c) is chosen; none of it is
in force now.

1. **Rule.** Throughout every simulated ESD pulse, each MOS keeps each signed
   terminal pair (VDS, VGS, VGD; VBS and VDB where the body is not the source)
   inside the measured sweep of its model, and each junction diode keeps its
   signed voltage inside the measured sweep of its model. The reference is the
   upstream data at the commit named above, re-pinned when `sim/toolchain.json`
   moves. A row is reported `within fit domain` or `outside fit domain`. The
   word is *fit domain*, not *model validity*: no document states validity.
   Whether an excursion is report-only or fails the row is the ruling's to say.
2. **What each deck must record.** The signed extreme, over the whole window,
   of every pair of every device the pulse reaches.
   - `esd_rail`, `esd_rail_release`, `dvdd_single`, `dvdd_pair`: the sense
     node `v(xrail.tio)`, which no deck keeps. `v(dvdd)` is kept; the clamp
     gate `v(xrail.gio)` is kept by the release decks only.
   - `esd_core_rail`, `esd_core_rail_release`, `core_single`: `v(xcore.tco)`,
     and `v(xcore.gco)` in the unpowered deck.
   - `esd_pad` (`sim/gpio-corners`, `sim/gpio-pex`) and `pad_clamp`: the
     diode voltage is `vf_*` itself. In `gpio.spice` eight FETs have a
     terminal on `PAD`: the driver and the two pulls, with `PAD` on a drain,
     and the receiver's four input devices (`XMN_st1`, `XMN_st2`, `XMP_st1`,
     `XMP_st2`), with `PAD` on their gate, so their VGS is ±`vf_*` and their
     drains are internal nodes that can move. The other 44 FETs have no
     terminal on `PAD`. A complete reading of this deck therefore needs the
     vectors too, and the diode's own share of the forced current would have
     to be recorded for a current reading.
   - `sim/esd_clamp`: forward voltage per forced current, already recorded.
   - `esd_cross_domain` (DR-0005 Amendment 1): the deck keeps the voltage
     between the supplies, each supply against ground, and branch currents at
     the peak and at 110 ns. It keeps neither clamp's sense node nor gate.
     Its return clamp's drain junction is forward-biased by about 0.84 to
     1.04 V and carries 90 to 99.7 % of the pulse. That junction belongs to
     the FET model (`diomod = 1`), not to a `.LIB dio` card.
3. **How to form the pairs.** Save the node vectors, or keep plain `v(node)`
   `.meas` cards, and form the differences afterwards. `.meas … par('…')`
   cards change ngspice's timestep sequence and moved the recorded peak by up
   to 1.04 mV here; the differences of node extremes are not the extremes of
   the differences, so the vectors, not the extremes, are what the collector
   needs.
4. **Existing records are not re-graded.** They are append-only and were made
   under the budgets they cite. The rule applies to records made after the
   deck change, and the deck change is a later issue that adds the
   measurements, the manifest row under a name that is not `ESD.n`, and the
   `COVERS` entry, in that order.

## Consequences

- Under the ruling, if it follows the recommendations (1(b), 2(d), 3(a)): no
  equivalent of ESD.7 is adopted; nothing changes in `gen_requests.py`,
  `spec/io-ring.md`, the manifest or any `records/` directory. The budgets
  above keep their status as declared assumptions, and no recorded result
  changes meaning.
- **What a reader may take from the probes.** The unpowered `DVDD` clamp is
  inside the foundry's measured VDS sweep at every recorded corner. The
  unpowered core clamp's slow, hot corners, the pad diodes at the HBM current
  and both powered decks are beyond the measured sweeps of their devices, and
  the cross path's return junction sits at a forward bias those sweeps do not
  cover. That is a statement about the models' extrapolation. It is not a
  finding about the silicon, and no cell is ESD-rated or qualified by any of
  it.
- **The published HBM comparison point.** The foundry's own `gf180mcu_fd_io`
  library documents 2000 V HBM, 200 V MM and 500 V CDM as *targets*
  (<https://gf180mcu-pdk.readthedocs.io/en/latest/IPs/IO/gf180mcu_fd_io/esd.html>,
  read 2026-12-25), with no verification stated on that page. This ring's 2 kV
  HBM is likewise a design target only.
- **What reopens this record.** A published gf180mcu model validity range for
  these devices, or a foundry voltage limit stated for a pulse; an operator
  ruling for 2(c) or 2(e); or the origin ratifying its DR-0004
  or ESD.7. Until one of those, the divergence from the origin stated in
  DR-0005 Amendment 1 stands as stated, with the pointer this record appends
  to it.
- **Not decided here.** Whether a rail clamp's peak or a diode's forward drop
  is a *good* number is DR-0003, DR-0006, DR-0008 and DR-0011's business; this
  record says only that no per-device model range exists to judge it by.
- **Friction noted.** ngspice's `.meas` `par()` expressions perturb the
  transient they measure (above). It is recorded here because any deck that
  records terminal pairs meets it; it is not filed as a tool gap, the tool
  being upstream ngspice and not klt.
