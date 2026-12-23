# DR-0009: Six-pad interface for a 3.3 V part

**Status: Accepted** (#259).

This decision is ratified on merge only if the EE and market reviewer keys both
approve the latest commit of the PR that accepts it. The operator ruled on
2026-12-03 that the two keys are enough, with a 24-hour veto after the merge
([loom#16708](https://github.com/2AMLogic/loom/issues/16708)).

Acceptance fixes the interface, topology and limits as design targets, so #245
(GPIO) can start, followed by #246 (power pads and assembly). It ratifies none of
the eight spec rows. The cells do not exist yet, so each row stays Proposed until a
PR commits its [evidence](#evidence-each-row-still-needs).

`gf180-tiny10-mcu` needs four pins that can each serve as a GPIO or an ADC
input, one supply pin and one ground pin. The origin's draft cell set puts a
separate analog pad in stretch and retains a corner even in fallback. All six
pins are assigned, and four passive corners would take more area than the six
pads. This record makes the following gf180-specific departure.
The inherited cell-set and ring rows still await sky130-io-ring#2. The six-pad
rows are outside the existing ring's T1 claim. See the
[sibling revisions](../porting-plan.md#sibling-commits-read) and the
[proposed spec rows](../io-ring.md#six-pad-assembly-proposed).

## Analog input on each GPIO

Use a new `gpio_analog` cell. Bring the diode-protected pad to a high-impedance
core analog input (`AIN`), with the primary steering diodes at `PAD`. Keep the
3.3 V digital GPIO functions. In analog mode the consumer sets `OE`, `IE`,
`PU` and `PD` low. Disabling the receiver must suppress its mid-supply current
and hold the digital output `Y` low while the analog path conducts.

The existing `gpio` keeps its present `IE` behavior. It holds `Y` low but the
Schmitt gates connect directly to `PAD`. At typical, 25 °C and both supplies at
3.3 V, debug sweeps on #244 drew 193 µA rising and 117 µA falling at 1.65 V.
The rising sweep peaked at 239 µA at 1.82 V. Those probes describe the old
receiver only. They explain why gating only the digital output, or checking just
half-supply, would miss the problem.
Changing `gpio` would also require re-verifying the ring. A dedicated analog
pad such as the foundry `asig_5p0` illustrates rail-steering diodes with no
series resistor in the signal path, but consumes a pin without providing GPIO.

### Disabling the receiver

The new cell adds two devices to the Schmitt stage of `design/gpio.spice` and
keeps that netlist's node names:

```spice
* The source of XMN_st2 moves from DVSS to the new node sf.
XMN_en sf ie_s DVSS DVSS nfet_06v0 L=0.7u  W=8u
XMP_en sb ie_s DVDD DVDD pfet_06v0 L=0.55u W=1u
```

`ie_s` is `IE` at the `DVDD` level. With the supplies tied, `IE` can drive it
directly. When `IE` is low, `XMN_en` opens the ground end of the NMOS stack, which
also cuts the path through its feedback device `XMN_st3`. `XMP_en` holds `sb` at
`DVDD`. That turns off `XMP_st3`, the feedback path from the PMOS stack to
ground. The existing output gating still holds `Y` low.

Local debug probes swept `PAD` from 0 to the supply and back in 10 mV steps,
without an `AIN` route. They show that the circuit works in principle and are
not recorded results:

| Receiver | Condition | Peak supply current, `IE` low | Trip points, `IE` high |
|---|---|---|---|
| Existing `gpio` | typical, 25 °C, 3.3 V | 239 µA | 1.825 V rising, 1.265 V falling |
| With the two devices | typical, 25 °C, 3.3 V | 0.11 nA | 1.885 V rising, 1.275 V falling |
| With the two devices | `ff`, 125 °C, 3.63 V | 18 nA | 2.015 V rising, 1.445 V falling |

The widths are starting points. `XMN_en` is in series with the input stage and
moves the rising trip point by 60 mV, so #245 must verify the digital rows again
as well as analog mode.

### Limits

Per-cell limits in analog mode, with both supplies tied:

| Quantity | Limit | Basis |
|---|---|---|
| Series resistance from `PAD` to `AIN` | ≤ 1 kΩ incremental, over the input range | Adds at most 10% to the consumer's 10 kΩ source. No path has been measured. |
| Added capacitance seen at `PAD` | ≤ 3 pF, including landing and cell routing, at 1 MHz with `AIN` unloaded | The ADC settling estimate allocates 3 pF to the pad. Existing `gpio` measured 0.427 pF at schematic level in [the characterization report](../../sim/characterization/report.md). That figure has no landing metal and no `AIN` route, so it supports feasibility only. |
| DC pad leakage | Magnitude ≤ 250 nA across corners, tightened to ≤ 100 nA at 25 °C | Even 250 nA through 11 kΩ costs only 2.75 mV, or 0.24 LSB at the 2.97 V, 8-bit corner. This allocates error. It does not show what the cell leaks. |
| Disabled-input supply current | ≤ 1 µA drawn from the common supply per cell, with no baseline subtraction | Allocates at most 4 µA to four idle GPIOs. This is a pad allocation. The consumer's whole-chip sleep-current budget is open. |

Use the DR-0002 process and temperature corners and a common supply of 2.97,
3.30 or 3.63 V. Bundle the `diode_*`, `res_*` and `moscap_*` skews with the
process sections as `sim/gpio_common.py` does. The pad diodes set much of the
leakage and capacitance, so a MOS-only corner is not enough. Sweep `PAD` from 0
to the supply and back, including both endpoints, with the digital controls
static. Use a high-impedance analog load for the DC current checks. Measure the
signed pad current and the total current from the tied supply separately, and
report the 25 °C leakage against its own limit. For path resistance, hold the
pad bias and measure the change in `AIN` voltage per small change in load
current. For capacitance, apply a small AC signal to `PAD` with both rails at AC
ground. State which metal parasitics are included when reporting against the
full pad budget.

The receiver is built from 5/6 V devices. DR-0002 item 3 says these stay typical
at every process corner, but in the pinned model they move: `ff` and `ss` shift
the `nfet_06v0` threshold by −0.13 V and +0.12 V ([DR-0003, Amendment
3](0003-rail-clamp-devices.md), item 5(d); the correction is #251). How well
that covers silicon is unverified, so the disabled-current result must state its
worst-corner margin to 1 µA, the explicit thick-oxide margin DR-0002 asks for.

The consumer allows 7.5 µs for acquisition and estimates 18.254 pF at the
ADC. Even charging that plus the full 3 pF through 11 kΩ takes about 1.46 µs
to settle a full-scale step to half an 8-bit LSB (6.24 time constants). This is
arithmetic at the proposed limits, not a measured settling time.
Leakage leaves less room because the consumer already allocates about 1.4 of its
proposed ±2 LSB to converter error. The origin's draft GE.6 permits 1 µA at
125 °C, which would cost 10 mV through the source alone, or 0.86 LSB at
2.97 V. This sets the tighter hot leakage target here. ADC accuracy still
requires verification with the consumer's mux and sampling network.

## One bondable supply and one bondable ground

Join `DVDD` and `VDD` in metal at the supply landing and `DVSS` and `VSS` in
metal at the ground landing. This leaves no separate supply pair to couple, the
question [DR-0005](0005-vdd-dvdd-coupling.md) settled for the ring. Operation is
limited to 3.3 V ±10%. Put **two full-size RC-triggered `nfet_03v3` rail clamps
in parallel** across these common nets. The supply cell and the ground cell each
get the complete 5600 µm clamp of `core_pad` with its own trigger. The four
GPIOs carry the pad-steering diodes. These are the only two rail clamps in the
assembly. Give both power pads the same 60 × 60 µm Metal5 landing and enclosed
opening as the GPIO. Of the existing cells only `gpio` has both features.

The budget is **≤ 4.0 V peak on the tied rail relative to the common ground**,
because it feeds 3.3 V devices. In #246, inject 1.33 A into the unpowered
assembly at the supply bond landing and return it at the ground bond landing
(10 ns rise, 100 ns plateau). Use the actual pair of sized clamps and triggers
over all five DR-0002 processes and three temperatures. Include the extracted
resistance of the whole pulse path:

- both connections from landing to rail, with their vias
- the routed rails between the cells
- the metal and vias from the rails to each clamp

The rail resistance and the local trigger timing decide how the clamps share the
current, so the voltage differs along the row. Report the peak from pad to pad,
measured at the two landings, and the largest peak between the rails inside any
of the six cells. Both must stay within 4.0 V. The 2 kV HBM figure motivating
the pulse is a design target only. Simulation checks clamp behavior and confers
no ESD rating.

Size both landing connections for the pulse. Each carries the full 1.33 A, so
every 0.1 Ω in either one adds 133 mV from pad to pad, however the clamps share
the current. Do not copy the exit from the `gpio` landing, which is one Via4 cut
into a 0.4 µm Metal4 wire. At the PDK's nominal 4.5 Ω per cut, that cut alone
would drop 6.0 V.

One alternative is to retain the two 4800 µm I/O clamps from `dvdd_pad` and
`dvss_pad`. Their sizing was verified against a 6 V budget, itself an
assumption from the device class, with a peak of 5.39 V for a single clamp. We
chose the core topology because its existing 5600 µm clamp peaked at 3.881 V
alone. That clamp and the landing fit in one 350 µm cell: the landing in `gpio`
ends at y = 62 µm, and everything drawn in `core_pad` starts at y = 70 µm.

The other alternative is to divide one clamp between the two cells. Together the
halves have only the width of the one recorded clamp, which leaves 0.12 V of
margin before any landing or rail resistance is counted. We chose two full-size
clamps as the conservative option. The half-size alternative is unverified, and
this record does not claim that it fails.

No parallel combination has a recorded peak. The two triggers' turn-on and the
sharing of pulse current require a simulation of the pair. If the routed pair
misses 4.0 V, return the topology for decision before offering a tied supply. See
[DR-0003, Amendments 1 and 2](0003-rail-clamp-devices.md) and
[DR-0008](0008-core-rail-clamp-budget.md).

### Rail resistance between the clamps

The two power pads sit three cells apart. Their clamps share the pulse only if
the rails between them have low resistance, and the standard rail stubs are not
enough. **Every cell in the row, including the GPIO from #245, needs Metal5 rails
drawn from edge to edge.** The widths in `layout/gen_ring.py` and the nominal
sheet resistances in the PDK's `gf180mcuD.tech` show the difference for one 75 µm
cell:

| Conductor across the cell | Squares | Resistance |
|---|---|---|
| One 0.4 µm wire on Metal1 to Metal4 (0.09 Ω per square), as routed in `gpio` | 188 | 17 Ω |
| One 15 µm Metal5 stripe (0.04 Ω per square), as drawn by `build_filler` | 5 | 0.20 Ω |

Local debug probes show the effect on the clamps. They used one corner, `ss`,
125 °C, with a lumped resistor in each rail:

| Resistance of each rail between the two power pads | Peak, two full-size clamps |
|---|---|
| near 0 | 3.00 V |
| 0.54 Ω (three cells with edge-to-edge Metal5, 0.18 Ω each) | 3.04 V |
| 2 Ω | 4.01 V |
| 48 Ω (rails drawn as in the existing cells) | 34.6 V |

These peaks are not recorded results, and no deck or extraction is committed for
them. They used the PDK revision on the host, `f6eeac7`, not the pinned `c6d73a3`.
They also leave out the landing connections, so the peak at the bond pads will be
higher. The 0.18 Ω and 48 Ω figures are debug extractions from #246.

The same probes gave 3.85, 4.20 and 5.17 V for two half-size clamps at the first
three resistances, with the clamp device halved and the full trigger kept. The
choice of full-size clamps does not rest on them.

The resistances are guidance for the layout. The limit is still 4.0 V, and rail
resistance gets no spec row.

In a further debug probe, one full-size clamp leaked 0.24 µA at 3.63 V, `ff`,
125 °C. The pair would add about 0.5 µA to the consumer's sleep current. No row
limits this.

## One row of six

Place six 75 × 350 µm cells on one edge, all landings facing out. From pin 1
to pin 6 the order is **PB0, GND, PB1, PB2, supply, PB3/RESET**. Abut the
standard stubs on Metal3/4/5 through all five interfaces, and join each cell's
left and right stubs with
[edge-to-edge Metal5](#rail-resistance-between-the-clamps). The row ends at
pins 1 and 6. Each rail must reach every cell and its respective bond pad.
Check DRC, LVS and ERC on this assembly with both rail ties declared.

The nominal row is 450 × 350 µm (0.1575 mm² of pad cells). Report the actual
assembly outline in #246. Two rows of three would put three pins on each of
two edges but would require explicit inter-row straps for supply and return.
The single row uses existing abutments throughout. Four 355 µm square
corners would add 0.5041 mm² just to turn rails. Package bond-wire routing
and fit remain with the consumer.

## Evidence each row still needs

This record can state limits but cannot show that they are met. A row in the
[spec table](../io-ring.md#six-pad-assembly-proposed) can be ratified only by a PR
that commits the evidence below, from a testbench that runs on the pinned PDK.
A result that misses its limit comes back here for decision. The items are those
of the T1 checklist in klayout-tools' `docs/design-evidence-tiers.md`.

| Row | Evidence | T1 items | Issue |
|---|---|---|---|
| Analog GPIO | The schematic with the disabled receiver above. In analog mode, `Y` low and the current rows below. In digital mode, the existing 3.3 V GPIO rows for drive, edges, thresholds, hysteresis and pulls. | 1, 5, 9 | #245 |
| Analog path resistance | Magnitude of ΔV(`AIN`)/ΔI(load) across the pad range, at each supply and corner. | 5, 9 | #245, then #250 on the extracted cell |
| Added pad capacitance | Admittance at `PAD` at 1 MHz with `AIN` unloaded, from the extracted cell with its landing and `AIN` route. | 5, 7, 9 | #250 |
| Pad leakage in analog mode | Signed pad current over the full sweep with the diode skews, and the separate 25 °C limit. | 5, 9 | #245 |
| Disabled-input supply current | Total current from the tied supply in both sweep directions, with the worst-corner margin. | 5, 9 | #245 |
| Tied supply and ground | DRC, LVS and ERC of the assembled layout, with each rail traced to its own bond pad. | 2, 3, 4, 11 | #246 |
| Tied-rail clamp peak | The pulse on the sized, routed pair at all 15 process and temperature points, applied and returned at the bond landings through the extracted landing connections, rails and clamp access. Peaks from pad to pad and inside each cell. | 5, 9 | #246 |
| Pad order and rail continuity | The same layout checks, covering all five abutments. | 2, 3, 4, 11 | #246 |
