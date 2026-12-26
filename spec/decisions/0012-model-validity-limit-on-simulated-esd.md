# DR-0012: A model-validity limit on a simulated ESD result — whether to adopt the origin's ESD.7

**Status: Proposed.** On 2026-12-26, **decline** (1(b), 2(d), 3(a)) was
auto-selected under `--yolo` with 86% confidence. This selection was not an
operator ruling. [Decision on #325](https://github.com/2AMLogic/gf180-io-ring/issues/325#issuecomment-8084038540)

The gf180mcu sources searched below give no model-validity voltage interval
for the devices in these decks. Two alternatives have sources. The measured
characterisation sweeps could support comparisons with individual voltage
axes (2(c)). The design manual and electrical specification give DC reliability
and wafer-test figures (2(e)). Using either to set a pulse criterion requires
an operator ruling.

The existing rail-peak and forward-drop budgets remain design assumptions.
This proposal adds no limit, changes no signoff result and confers no ESD rating.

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
limited) and a *source* (a published validity range). The gf180mcu sources searched
below do not supply that interval.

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

The last column gives the endpoints of each voltage axis in the foundry's
measurements. Each sweep specifies the other biases, geometry, process
section and temperature. Taking the endpoints independently discards those
conditions. [Pinned sweep files](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr/tree/faef89e8c1b392733c32820a7b12e3a3847cc18c/models/180MCU_SPICE_DATA_clean/gf180mcu_data)

| Device model | Where it is pulsed here | Validity voltage range | Measured sweep in the upstream data, with its corners and temperatures |
|---|---|---|---|
| `nfet_06v0` | `dvdd_pad` clamp and inverter, `gpio` driver, pulls and receiver | **unknown** | VDS 0 to 6.6 V, VGS 0 to 6.0 V, VBS −3.0 to 0 V; W 0.3, 1, 5, 10 µm; L 0.6, 0.7, 1, 5, 10 µm; **typical only**; −40, 25, 125 °C |
| `pfet_06v0` | `dvdd_pad` trigger resistor and inverter, `gpio` driver, pulls and receiver | **unknown** | VDS 0 to −6.6 V, VGS 0 to −6.0 V, VBS 0 to 3.0 V; W 0.3, 1, 5, 10 µm; L 0.5, 0.55, 1, 5, 10 µm; **typical only**; −40, 25, 125 °C |
| `nfet_03v3`, `pfet_03v3` | `core_pad` clamp, inverter and trigger resistor; `gpio` core-side devices | **unknown** (DR-0011 item 2) | VDS 0 to ±3.3 V, VGS 0 to ±3.3 V, VBS ∓3.3 to 0 V; W 0.22, 0.5, 1, 5, 10 µm; L 0.28, 0.5, 1, 5, 10 µm; **typical only**; −40, 25, 125 °C |
| `diode_nd2ps_06v0`, `diode_pd2nw_06v0` | `gpio` pad clamps `D_dn`, `D_up`; `sim/esd_clamp` | **unknown** | V from −12.13 V to +1.13 V in 0.13 V steps, areas 50 and 100 µm², typical, `ff`, `ss`; −40, 25, 125, 175 °C. Forward current at the top of the sweep, typical/25 °C, 100 µm²: 22.5 mA (`nd2ps`) and 27.9 mA (`pd2nw`) |
| `cap_nmos_06v0`, `cap_nmos_03v3` | trigger capacitors `XC_tio`, `XC_tco` | **unknown** | C–V only: Vj −6.6 to 6.0 V (`cap_nmos_06v0`) and −3.3 to 3.3 V (`cap_nmos_03v3`), 0.1 V steps, all three `moscap_*` sections; −40, 25, 175 °C |

The MOS I–V datasets omit the clamp lengths (0.8 µm I/O, 0.6 µm core) and
the 20 µm trigger resistors. The MOSCAP C–V datasets use 1 or 50 µm on each
side. Neither the 40 × 40 µm nor the 30 × 30 µm trigger capacitor was measured.
The MOS body junctions belong to the FET model (`diomod = 1`). The MOS I–V
sweeps hold the junctions at zero or reverse bias. The separate diode I–V
files characterise the two pad-diode models.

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
| `XMP_iio` 10 × 10 µm, L 0.55 µm | inverter `pfet_06v0` | −3.354 to +0.852 | −3.650 to +0.758 | −3.068 to +0.071 |
| `XMN_iio` 20 µm, L 0.7 µm | inverter `nfet_06v0` | 0 to +3.884 | 0 to +0.911 | −3.068 to +0.071 |
| `XMN_clampio` 48 × 100 µm, L 0.8 µm | clamp `nfet_06v0` | 0 to +4.437 | 0 to +3.884 | −3.354 to +0.852 |

`esd_core_rail`, the core clamp, `*_03v3` devices.

| Instance | Role | VDS | VGS | VGD |
|---|---|---|---|---|
| `XMP_rco` W 1 µm, L 20 µm | trigger resistor, `pfet_03v3` | −2.045 to +0.661 | −2.899 to +0.037 | −0.994 to 0 |
| `XMP_ico` 8 × 50 µm, L 0.28 µm | inverter `pfet_03v3` | −2.052 to +0.773 | −2.045 to +0.661 | −1.728 to +0.271 |
| `XMN_ico` 4 × 70 µm, L 0.28 µm | inverter `nfet_03v3` | 0 to +2.666 | 0 to +0.994 | −1.728 to +0.271 |
| `XMN_clampco` 56 × 100 µm, L 0.6 µm | clamp `nfet_03v3` | −0.037 to +2.899 | 0 to +2.666 | −2.052 to +0.773 |

**Signed endpoint check at typical/25 °C.** At the precision shown, four
PMOS drains rise above their sources, crossing the 0 V end of their VDS
sweeps. The maxima are +0.758 V (`XMP_rio`), +0.852 V (`XMP_iio`),
+0.661 V (`XMP_rco`) and +0.773 V (`XMP_ico`). Three PMOS gate-source
voltages also cross zero, reaching +0.758 V (`XMP_iio`), +0.037 V
(`XMP_rco`) and +0.661 V (`XMP_ico`). The core NMOS clamp crosses
the other way, to −0.037 V VDS. The other VDS and VGS extrema in the two
tables stay between their signed endpoints. None crosses the high-magnitude
end. VGD and VDB have no independently swept interval in the cited MOS data.

For the capacitors the measured axis is **Vj**, terminal 1 minus terminal 2.
The probe gives 0 to +0.911 V on `XC_tio` (`tio − DVSS`) and 0 to +0.994 V
on `XC_tco` (`tco − VSS`). Both fall between the respective C–V endpoints.

**What the archived measurements establish**

- **Unpowered schematic rails.** In `esd_rail` and `esd_core_rail` the
  clamp drain is the injection rail and the source is grounded. The 15
  recorded maxima span 3.774–5.390 V on `DVDD` (`20261028T182957Z`) and
  2.615–3.492 V on core `VDD` (`20261223T101227Z`). All `DVDD` maxima
  are below +6.6 V. At 125 °C, `ss` (3.49173 V) and `sf` (3.38392 V)
  exceed +3.3 V. These records save the maximum and the value at 110 ns.
  They cannot establish the minimum or the gate trajectory at each corner.
- **Unpowered routed rails.** In `dvdd_single` and `core_single`, the largest
  injection-terminal peaks are 5.4746 V and 3.7571 V, both at `ss`/125 °C.
  Resistance separates these terminals from the trigger and the individual
  clamp rows. The archived peaks alone give no local device excursion.
  [Routed record](../../sim/rail-clamp-routed/records/20261223T101014Z/record.md)
- **Pad diodes under DC injection.** In the schematic `esd_pad` record
  (`20261028T182957Z`), the upper diode's forward voltage is 1.046–1.149 V.
  Five of its 15 values exceed +1.13 V, all at −40 °C. The typical/25 °C
  value is 1.113216 V. All 15 lower-diode values (1.216–1.283 V) exceed
  +1.13 V. The source drives 1.33 A through the *whole cell*. The archive
  gives no individual diode current from which to calculate current density.
- **Isolated diode current density.** In `pad_clamp` one 178 µm² diode
  carries the full 1.33 A (7.47 mA/µm²). At +1.13 V and typical/25 °C the
  foundry's 100 µm² samples carried 22.5022 mA (`nd2ps`) and 27.9346 mA
  (`pd2nw`). The simulated density is **33.2×** and **26.7×** those
  respective endpoint densities. The record's `vf_*_ideal` controls measure
  the diode alone, about 2.27–2.87 V. Its routed `vf_*_hbm` also includes
  the landing and tap drops. [Routed pad record](../../sim/pad-clamp-routed/records/20261223T121439Z/record.md)
- **Powered schematic rails.** At typical/25 °C, DR-0006 reports 8.66 V
  on `DVDD` and DR-0011 reports 7.90 V on core `VDD`. With the schematic
  clamp source grounded, these peaks exceed the corresponding positive VDS
  endpoints. Both peaks are report-only.
- **Cross path.** DR-0005 Amendment 1 records up to 5.41 V from the driven
  `DVDD` to the common ground. The return clamp's drain junction is forward
  biased by about 0.84–1.04 V. At 110 ns it carries 90.4–99.7 % of the pulse
  across the two directions. The MOS sweeps cited above omit that forward bias.

## The foundry's published voltage limits

Design manual 14.1 gives DC gate-node and supply limits. Section 14.1.2 also
gives a 10 % ceiling above the maximum operating voltage for the high-voltage
drain and gate. The manual ties periodic
gate overvoltage to duty cycle and TDDB lifetime, without giving a limit for
this pulse. The electrical specification gives wafer-test values for specific
process options. It lists the gate option for BVox without a test W/L. In the
table, voltages are magnitudes and W/L is in µm.
[Design manual §14.1](https://github.com/google/gf180mcu-pdk/blob/de3240d7529a6970437ac3344820aaae7839f215/docs/physical_verification/design_manual/drm_14_1.rst) · [Pinned electrical specification tables](https://github.com/google/gf180mcu-pdk/tree/de3240d7529a6970437ac3344820aaae7839f215/docs/analog/spice/elec_specs/tables_clear)

| Reference (V) | 3.3 V option | 5 V option | 6 V option |
|---|---|---|---|
| §14.1.4.2 maximum DC gate-to-any-other-node voltage | 3.63 | 6.5 | 6.0 |
| §14.1.2 supply overshoot, 10 % over nominal | 3.63 | 5.5 | 6.6 |
| General specification, oxide breakdown `BVox`, smallest magnitude | 7 (3.3 V gate) | No 5 V gate row | 12 (6 V gate) |
| Transistor tables, `BVDSS`, NMOS / PMOS | 7 / 6.5, both 10/0.28 | 8.5 / 8.5, 10/0.6 and 10/0.5 | 8.5 / 8.5, 10/0.7 and 10/0.55 |
| Transistor tables, `BVDSF`, NMOS / PMOS | 6.5 / 6.5, both 210/0.28 | No row | 8.5 / 8.5, both 200/0.36 |

In the schematic unpowered core deck, the trigger PMOS source and gate
connect directly to `VDD` and ground. Its gate-source magnitude at the
highest positive rail peak is 3.492 V. In the routed core deck the same
terminals are `Xpad.VDD_t` and `Xpad.VSS_t`. A separate **host replay**
of `core_single` at `ss`/125 °C (ngspice 47, archived request and input
model digests) gives the following maxima over 130 ns. Only the first
quantity is a peak saved in the corner record.

| Quantity | Maximum (V) | Comparison |
|---|---:|---|
| Injection terminal, `v(vdd)` | 3.75710 | Archived `v_peak` = 3.7571 V |
| Trigger PMOS, magnitude of `VSS_t − VDD_t` | 3.60086 | Below the 3.63 V DC gate reference |
| Clamp VDS, `VDD_cNN − VSS_cNN`, maximum over 14 rows | 3.60091 | 0.301 V above the +3.3 V measured VDS endpoint |

To replay the signed MOS extrema, the whole-cell diode example and the
routed comparison, run the following from the repository root with ngspice
47. The check verifies the model files against the archived digests, performs
four local simulations and checks the six readings to within 1 mV. These are
regression checks on the examples in this proposal. [Replay script](../../sim/check_dr0012.py)

```sh
python3 -I sim/check_dr0012.py /path/to/gf180mcuD/libs.tech/ngspice
```

The powered schematic trigger PMOS devices have the rail between gate and
source. Their typical peaks (8.66 V I/O, 7.90 V core) exceed the respective
DC gate references. The grounded-source clamps also exceed the respective
NMOS `BVDSS` wafer-test minima at those peaks. These source comparisons
supply context for DR-0006 and DR-0011. Neither document cited in the table
gives a breakdown or survival criterion for a 100 ns pulse on these cells.

## Decision items

### 1. Adopt the origin's ESD.7 as written: the PDK model validity ranges as the only limit?

- **(a) Adopt.** The prerequisite is a published model-validity interval for
  each device. The pinned model files, installed variant and upstream sources
  listed above yielded none. Sky130's intervals belong to that process.
- **(b) Decline to adopt it now (recommended).** Revisit when a citable
  gf180mcu interval becomes available.

### 2. Adapt it: keep the form and replace the source?

- **(a) The class labels, "6.0V" and "3.3V".** Rejected. A model header that
  says "Subcircuit model for 6.0V NMOS" is a device class, not a validity
  statement. DR-0008 already declines the 3.3 V label as a bound (it is below
  the 3.63 V supply corner), and DR-0003 Amendment 1 item 3 keeps 6.0 V an
  assumption, not a spec row.
- **(b) The `bv` fit parameters, 11 V and 10.5 V.** Rejected. They describe
  reverse breakdown. They give no forward voltage or current interval for the
  forward-biased pad diode in either injection direction.
- **(c) Compare signed terminal voltages with the measured sweep endpoints.**
  The sweep files provide traceable voltage axes. They cover selected bias
  combinations, geometries and corners. A voltage between the endpoints
  can accompany an unmeasured bias combination or an unknown current density.
  The comparison below would report those quantities separately.
- **(d) Do not adapt (recommended).** Retain the declared bench budgets and
  their existing meanings under 3(a).
- **(e) Use the foundry's DC reliability and wafer-test figures.** The
  `sg13g2-io-ring` proposals (`main` at `eaaa1ad9`) take this approach.
  ESD.6 uses a 3.30 V gate differential with a provisional 4.0 V pulse-window
  value. ESD.7 uses 5.3 V across drain and source from a published breakdown
  minimum. The gf180mcu figures above distinguish 3.3, 5 and 6 V process
  options. To make them ceilings, the operator would have to specify which
  terminal pairs, test geometries and pulse duration or duty cycle each
  criterion covers, and how to treat a missing reference. The sources give
  no transient ceiling for these cells.

### 3. With neither adopted nor adapted, what bounds a simulated ESD result?

- **(a) Nothing changes from the status quo.** (Recommended.) The declared
  design budgets stay what they are, each an assumption and none a rating:
  the 6.0 V unpowered `DVDD` peak (`V_RAIL_BUDGET`; the `*_06v0` class label,
  DR-0003 Amendment 1 item 3), the 4.0 V unpowered core peak (`V_CORE_BUDGET`;
  a headroom ratio, DR-0008), and the 3.0 V forward drop at 1.33 A
  (`VF_BUDGET`; `design/README.md`). The release assessments stay bench
  assumptions (`REL_*`, `CORE_REL_*`). The powered-deck peaks stay
  report-only (DR-0006 and proposed DR-0011). The rail and clamp-gate
  measurements serve those benches. They do not constitute a per-device
  model-validity check.
- **(b) Write a bound that is not sourced.** Rejected, for the reasons of
  items 1 and 2 and of DR-0006 item 2 and DR-0011 item 2.

## If the operator chooses 2(c)

**Comparison.** For each device report the minimum and maximum of each signed
voltage, its axis endpoints and units. For MOS I–V, compare VDS, VGS and VBS.
Record VGD and VDB as `no independent sweep`. For a junction diode compare
anode minus cathode. Report diode current density separately when the branch
current and area are known. For a MOS capacitor compare Vj, terminal 1 minus
terminal 2, to its model's C–V sweep.

Use `between endpoints` when both extrema lie within the inclusive axis
interval. Report `below minimum` and/or `above maximum` with the signed
extremum for each crossing. Compare before rounding for display. Separately identify the device model, drawn
geometry (including fingers and multiplicity), process section, temperature
and fixed biases of the referenced sweep. Mark missing matches
`uncharacterized` and missing observations `unmeasured`. These comparisons
give no joint fit-domain or validity verdict. The operator would decide
whether a reported crossing affects a future bench result.

For example, a 6 V NMOS at VDS = 6 V, VGS = 6 V, VBS = −3 V is between all
three endpoints. The referenced drain sweep holds VBS at 0 V and the body-bias
sweep holds VDS at 0.05 V. Neither measured that combination. A typical/25 °C
`esd_pad` upper diode at 1.113216 V is between voltage endpoints, with its
branch-current density unmeasured. [Pinned 6 V NMOS sweeps](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr/blob/faef89e8c1b392733c32820a7b12e3a3847cc18c/models/180MCU_SPICE_DATA_clean/gf180mcu_data/MOS_iv/nfet_06v0_sweeps_id.csv)

**Acquisition.** Save the local pin voltages at the same timesteps throughout
a transient, form each difference sample by sample, then take its minimum
and maximum. For DC, subtract voltages from the same operating point and
instance at the same forced current, polarity and corner. Independent node
extrema lose their time ordering. The host probes above also found that adding
`.meas ... par(...)` cards can perturb the waveform.

| Deck | Nodes and quantities needed |
|---|---|
| Schematic `esd_rail` / `esd_rail_release` and `esd_core_rail` / `esd_core_rail_release` | Save the rail and its ground plus `xrail.tio` and `xrail.gio` (I/O), or `xcore.tco` and `xcore.gco` (core). Together these are all local MOS and capacitor terminals of each schematic clamp. |
| Routed `dvdd_single`, `core_single`, `dvdd_pair` | Both singles use `Xpad`. Sample **both** `Xdvdd` and `Xdvss` in the pair. In each subcircuit use the trigger's `DVDD_t/DVSS_t` or `VDD_t/VSS_t`, its sense node `tio/tco`, and separate inverter drains `gio_p/gio_n` or `gco_p/gco_n`. For every clamp row use that row's drain, gate and source/body (`DVDD_cNN, gio_cNN, DVSS_cNN` or `VDD_cNN, gco_cNN, VSS_cNN`). Both rails and the gate vary along the rows. |
| Cross-domain `esd_cross_domain` | In each of the `up` and `dn` copies sample both `Xdvdd_pad_*` and `Xcore_pad_*`, their sense and gate nodes, the connected supplies and their moving common ground (`g_up/g_dn`). Form the return NMOS drain-to-body voltage and pair it with that FET's junction current. |
| Schematic `esd_pad` | For each `Xdut_up_*` and `Xdut_dn_*` operating point, use `PAD − DVDD` for `D_up` and `DVSS − PAD` for `D_dn`, and save each branch current. The eight FETs directly connected to `PAD` include four driver/pull drains and four receiver gates. Use the D/G/S/B pins of each instance, including the internal receiver nodes below. |
| Extracted `esd_pad` (`sim/gpio-pex`) | Resolve D/G/S/B or anode/cathode in the extracted netlist for that leg. For example, in `20261223T155317Z/pex/esd_pad.spice`, `D$95` sees `DVSS__t35 − PAD__t0` and `D$96` sees `PAD__t1 − DVDD__t0`. Each receiver and driver finger also has local terminals. |
| Routed `pad_clamp` | For the HBM-current copies use `pad_up_hbm_d − dvdd_up_hbm_tap` and `dvss_dn_hbm_tap − pad_dn_hbm_d`. Use the corresponding `1ma` nodes for low current. The external `vf_*_hbm` includes both resistors. The ideal controls omit them. Each copy forces the stated current through one diode. |
| Isolated `sim/esd_clamp` | At each forward DC sweep point the diode's anode is `f_*` and its cathode is ground. Use that voltage, forced branch current and the area of that instance. |

The schematic receiver pairs apply at both polarities. Under positive
injection use the nodes of `Xdut_up_hbm`. Under negative injection use those
of `Xdut_dn_hbm`. The 1 mA copies follow the same pin order.

| Instance | VGS | VGD | VDS | VBS | VDB |
|---|---|---|---|---|---|
| `XMP_st1` | PAD − DVDD | PAD − sa | sa − DVDD | 0 | sa − DVDD |
| `XMP_st2` | PAD − sa | PAD − sb | sb − sa | DVDD − sa | sb − DVDD |
| `XMN_st1` | PAD − sn | PAD − sb | sb − sn | DVSS − sn | sb − DVSS |
| `XMN_st2` | PAD − DVSS | PAD − sn | sn − DVSS | 0 | sn − DVSS |

If the operator chooses this option, a follow-up would instrument the decks
and specify how to report excursions on future runs. A manifest row would
need an identifier distinct from the `ESD.n` implant rules and a `COVERS`
entry. The existing append-only records keep their original grading.

## Consequences

- Under option 3(a), the declared rail and forward-drop budgets
  continue to govern their respective benches. No per-device model interval
  was found in the sources searched.
- The typical schematic probes show polarity reversals. The archived rail
  maxima can establish a high-side excursion where the rail is the device
  differential. The routed core replay illustrates why a local pair is needed
  when the rails include metal resistance. In the whole GPIO, the diode
  voltage can be compared even though branch-current density is unknown.
  The single-diode topology of `pad_clamp` supports the two density ratios above.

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
- DR-0003, DR-0006, DR-0008 and DR-0011 address the design budgets and
  release criteria. The voltage comparisons here supply no silicon rating.
