# DR-0009: Six-pad interface for a 3.3 V part

**Status: Proposed.** The consumer can use these limits for planning. Acceptance
of this record is the decision needed by #245 (GPIO) and #246 (power pads and
assembly). Merging the proposal alone does not authorize the cell work.

`gf180-tiny10-mcu` needs four pins that can each serve as a GPIO or an ADC
input, one supply pin and one ground pin. The origin's draft cell set puts a
separate analog pad in stretch and retains a corner even in fallback. All six
pins are assigned, and four passive corners would take more area than the six
pads. We propose the following gf180-specific departure.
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
The rising sweep peaked at 239 µA at 1.82 V. Those probes explain why gating
only the digital output, or checking just half-supply, would miss the problem.
Changing `gpio` would also require re-verifying the ring. A dedicated analog
pad such as the foundry `asig_5p0` illustrates rail-steering diodes with no
series resistor in the signal path, but consumes a pin without providing GPIO.

Proposed per-cell limits in analog mode, with both supplies tied:

| Quantity | Limit | Basis |
|---|---|---|
| Series resistance from `PAD` to `AIN` | ≤ 1 kΩ incremental, over the input range | Adds at most 10% to the consumer's 10 kΩ source. |
| Added capacitance seen at `PAD` | ≤ 3 pF, including landing and cell routing, at 1 MHz with `AIN` unloaded | The ADC settling estimate allocates 3 pF to the pad. Existing `gpio` measured 0.427 pF at schematic level in [the characterization report](../../sim/characterization/report.md). |
| DC pad leakage | Magnitude ≤ 250 nA across corners, tightened to ≤ 100 nA at 25 °C | Even 250 nA through 11 kΩ costs only 2.75 mV, or 0.24 LSB at the 2.97 V, 8-bit corner. |
| Disabled-input supply current | ≤ 1 µA drawn from the common supply per cell, with no baseline subtraction | Allocates at most 4 µA to four idle GPIOs. This is a pad allocation. The consumer's whole-chip sleep-current budget is open. |

Use the DR-0002 process and temperature corners and a common supply of 2.97,
3.30 or 3.63 V. Sweep `PAD` from 0 to the supply and back, including both
endpoints, with the digital controls static. Use a high-impedance analog load
for the DC current checks. Measure current at the pad and at the supply
separately. For path resistance, hold the pad bias and measure the change
in `AIN` voltage per small change in load current. For capacitance, apply a
small AC signal to `PAD` with both rails at AC ground. State which metal
parasitics are included when reporting against the full pad budget.

The consumer allows 7.5 µs for acquisition and estimates 18.254 pF at the
ADC. Even charging that plus the full 3 pF through 11 kΩ takes about 1.46 µs
to settle a full-scale step to half an 8-bit LSB (6.24 time constants).
Leakage leaves less room because the consumer already allocates about 1.4 of its
proposed ±2 LSB to converter error. The origin's draft GE.6 permits 1 µA at
125 °C, which would cost 10 mV through the source alone, or 0.86 LSB at
2.97 V. This sets the tighter hot leakage target here. ADC accuracy still
requires verification with the consumer's mux and sampling network.

## One bondable supply and one bondable ground

Join `DVDD` and `VDD` in metal at the supply landing and `DVSS` and `VSS` in
metal at the ground landing. Operation is limited to 3.3 V ±10%. Put **two
RC-triggered `nfet_03v3` rail clamps in parallel** across these common nets,
one complete clamp with its local trigger in the supply cell and one in the
ground cell. The four GPIOs carry the pad-steering diodes. These are the only
two rail clamps in the assembly. Give both power pads the same 60 × 60 µm
Metal5 landing and enclosed opening as the GPIO. Of the existing cells only
`gpio` has both features.

The budget is **≤ 4.0 V peak on the tied rail relative to the common ground**,
because it feeds 3.3 V devices. In #246, inject 1.33 A into the unpowered
supply pad relative to the ground pad (10 ns rise, 100 ns plateau). Measure
the peak with the actual pair of clamps and triggers over all five DR-0002
processes and three temperatures. The 2 kV HBM figure motivating the pulse is
a design target only. Simulation checks clamp behavior and confers no ESD rating.

One alternative is to retain the two 4800 µm I/O clamps from `dvdd_pad` and
`dvss_pad`. Their sizing was verified against a 6 V budget, with a peak of
5.39 V for a single clamp. We chose the core topology because its existing
5600 µm clamp peaked at 3.881 V alone. That clamp fills the device space of
its 350 µm cell, so copying it whole would leave the supply landing unresolved.
Dividing the clamp between the two cells lets #246 size the devices and
triggers around both landings. No parallel combination has a recorded peak.
The two triggers' turn-on and the sharing of pulse current require a
simulation of the pair. If it cannot fit and meet 4.0 V, return the topology
for decision before offering a tied supply. See
[DR-0003, Amendments 1 and 2](0003-rail-clamp-devices.md) and
[DR-0008](0008-core-rail-clamp-budget.md).

## One row of six

Place six 75 × 350 µm cells on one edge, all landings facing out. From pin 1
to pin 6 the order is **PB0, GND, PB1, PB2, supply, PB3/RESET**. Abut the
standard stubs on Metal3/4/5 through all five interfaces. The row ends at
pins 1 and 6. Each rail must reach every cell and its respective bond pad.
Check DRC, LVS and ERC on this assembly with both rail ties declared.

The nominal row is 450 × 350 µm (0.1575 mm² of pad cells). Report the actual
assembly outline in #246. Two rows of three would put three pins on each of
two edges but would require explicit inter-row straps for supply and return.
The single row uses existing abutments throughout. Four 355 µm square
corners would add 0.5041 mm² just to turn rails. Package bond-wire routing
and fit remain with the consumer.
