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
[sibling revisions](../porting-plan.md#sibling-commits-read), the
[comparison with the origin's ESD record](#relation-to-the-origins-esd-record) and
the [proposed spec rows](../io-ring.md#six-pad-assembly-proposed).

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
| Disabled-input supply current | ≤ 1 µA drawn from the common supply per cell, with no baseline subtraction | Allocates at most 4 µA to four idle GPIOs. This is a pad allocation. It excludes the [leakage of the two rail clamps](#clamp-leakage), which sit in the power cells. The consumer's whole-chip sleep-current budget is open. |

Use the DR-0002 process and temperature corners and a common supply of 2.97,
3.30 or 3.63 V. Bundle the `diode_*`, `res_*` and `moscap_*` skews with the
process sections as `sim/gpio_common.py` does. The pad diodes set much of the
leakage and capacitance, so a MOS-only corner is not enough. Sweep `PAD` from 0
to the supply and back, including both endpoints, with the digital controls
static. Use a high-impedance analog load for the DC current checks. Measure the
signed pad current and the total current from the tied supply separately, and
report the 25 °C leakage against its own limit. For path resistance, hold the
pad bias and measure the change in `AIN` voltage per small change in load
current, between [two separate extracted points](#post-layout-check-of-the-analog-path).
For capacitance, apply a small AC signal to `PAD` with both rails at AC
ground. State which metal parasitics are included when reporting against the
full pad budget.

The receiver is built from 5/6 V devices. In the pinned model these move with the
process corner: `ff` and `ss` shift the `nfet_06v0` threshold by −0.13 V and
+0.12 V ([DR-0002, Amendment 1](0002-pvt-corner-set.md), which corrects item 3 of
that record). How well that covers silicon is unverified, so the disabled-current
result must state its worst-corner margin to 1 µA, the explicit thick-oxide margin
DR-0002 asks for.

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
metal at the ground landing. Tie the same two pairs in metal
[in every cell of the row](#rail-resistance-between-the-clamps). This leaves no
separate supply pair to couple, the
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
- the routed rails between the cells and the ties in each cell
- the metal and vias from the rails to each clamp

Use the PDK's [high-resistance values](#which-resistance-values-to-use) for all of it,
at every one of the 15 points.

The rail resistance and the local trigger timing decide how the clamps share the
current, so the voltage differs along the row. Report the peak from pad to pad,
measured at the two landings, and the largest peak between the rails inside any
of the six cells. Both must stay within 4.0 V. In each of the 15 pulse runs, also
report each clamp's share of the current at the moment of the pad-to-pad peak. The
share has no limit, but #246 has to explain one outside 30% to 70% of the pulse
([why](#relation-to-the-origins-esd-record)). Trigger mismatch between the two
clamps is not sampled in these runs. The 2 kV HBM figure motivating the
pulse is a design target only. Simulation checks clamp behavior and confers no ESD
rating.

Size both landing connections for the pulse. Each carries the full 1.33 A, so
every 0.1 Ω in either one adds 133 mV from pad to pad, however the clamps share
the current.

**Copy the way the `gpio` landing is built.** It has Metal3 and Metal4 under all of
it and, in the 2 µm between the pad opening and its edge, arrays of 744 Via4 and 752
Via3 cuts (`pad_landing()` in `layout/gen_ring.py`). At the high value the Via4 array
is 0.02 Ω, or 27 mV at 1.33 A. The extracted way from the landing to each clamp
diode, with its metal and vias, is
[0.122 to 0.137 Ω typical and 0.215 to 0.234 Ω high](../../layout/README.md#pad-clamp-resistance)
at 25 °C, so up to 0.31 V at 1.33 A. At 125 °C that is about 0.41 V, by arithmetic.
That way ends at the diodes. The power cells need one to a rail, which has its own
length, so copying the construction does not show that it meets a resistance.

One alternative is to retain the two 4800 µm I/O clamps from `dvdd_pad` and
`dvss_pad`. Their sizing was verified against a 6 V budget, itself an
assumption from the device class, with a peak of 5.39 V for a single clamp. We
chose the core topology because its existing 5600 µm clamp alone stays within 4.0 V at
all 15 corners. Its worst peak, at `ss`, 125 °C, is [3.757 V with its drawn
metal](../../sim/rail-clamp-routed/records/20261223T101014Z/record.md)
and [3.492 V without it](../../sim/gpio-corners/records/20261223T101227Z/record.md).
That clamp and the landing fit in one 350 µm cell: the landing in `gpio` ends at
y = 62 µm, and everything drawn in `core_pad` starts at y = 70 µm.

**The 3.757 V record and its extraction are of an earlier layout stream**
(`f0d018ea…`). The committed stream was extracted again with
`layout/rail_resistance.sh`; no pulse was re-simulated. As
[`layout/README.md`](../../layout/README.md#rail-resistance) says, no entry of the
`core_pad` network, which holds that clamp, differs by more than 2%. Some are
slightly higher, by up to 1%. The rails of `gpio` also differ: `DVDD` is 12% lower
and `DVSS` 2% lower, and `VSS` and `VDD` are unchanged at the digits shown.

**#246 uses this clamp with its 0.6 µm channel**, the length since #265
([DR-0003, Amendment 5](0003-rail-clamp-devices.md)). At 0.8 µm the same clamp reached
4.13 V with its metal. Both records are for one clamp without a bond landing. No record
shows that the pair passes.

The other alternative is to divide one clamp between the two cells. We chose two
full-size clamps because each cell then repeats the circuit that has a record: the
5600 µm clamp with its own complete trigger. The ratio of gate drive to clamp gate
capacitance is the recorded one, and neither clamp has to carry more than the
recorded 1.33 A.

Extra width is not the reason, because the peak does not simply fall as the clamp
gets wider. In the probes in DR-0003, Amendment 2, item 3, one trigger inverter
gave 4.2 V with a 4800 µm clamp and 4.4 V with a 6400 µm clamp, both at the earlier
0.8 µm channel.

Dividing the clamp has no record to rest on:

- **Trigger halved too:** the ratio is kept. With no resistance between them, the
  halves are electrically the one recorded clamp. That leaves 0.24 V of margin with the
  metal of `core_pad`, before the two landing connections.
- **Full trigger kept:** the ratio of drive to gate capacitance has never been
  recorded.

Both forms are unverified, and this record does not claim that either fails. Their
advantage is lower [leakage](#clamp-leakage).

No parallel combination has a recorded peak. The two triggers' turn-on and the
sharing of pulse current require a simulation of the pair. If the routed pair
misses 4.0 V, return the topology for decision before offering a tied supply. See
[DR-0003, Amendments 1, 2, 4 and 5](0003-rail-clamp-devices.md) and
[DR-0008](0008-core-rail-clamp-budget.md).

### Rail resistance between the clamps

The two power pads sit three cells apart. Their clamps share the pulse only if
the rails between them have low resistance, and rail stubs joined by 0.4 µm wires are
not enough. **Every cell in the row, including the GPIO from #245, needs Metal5 rails
drawn from edge to edge**, with [one exception](#crossing-in-the-supply-cell) in the
supply cell. The existing pad cells have them since #253, from `rails()` in
`layout/gen_ring.py`. For one 75 µm cell at 25 °C, from its left edge to its right edge:

| Conductor across the cell | Squares | Typical | High |
|---|---|---|---|
| One 0.4 µm wire on Metal1 to Metal4, as routed before #253, without its vias | 188 | 17 Ω | 19 Ω |
| One 15 µm Metal5 stripe | 5 | 0.20 Ω | 0.25 Ω |
| All `DVSS` stripes of `gpio` together, extracted | | 0.037 Ω | 0.045 Ω |
| All `DVDD` stripes of `gpio` together, extracted | | 0.040 Ω | 0.049 Ω |
| All `VSS` stripes of `gpio` together, extracted | | 0.214 Ω | 0.262 Ω |
| All `VDD` stripes of `gpio` together, extracted | | 0.214 Ω | 0.262 Ω |

The extracted values are from the
[routed-clamp record](../../sim/rail-clamp-routed/records/20261223T101014Z/record.md),
which is of the [earlier stream](#one-bondable-supply-and-one-bondable-ground). On the
committed stream `gpio` gives 0.035 Ω typical and 0.043 Ω high on `DVDD`, and 0.036 Ω
and 0.045 Ω on `DVSS`.

Local debug probes show the effect on the clamps. They used one corner, `ss`,
125 °C, with a lumped resistor in each rail:

| Resistance of each rail between the two power pads | Peak, two full-size clamps |
|---|---|
| near 0 | 2.88 V |
| 0.54 Ω | 2.90 V |
| 2 Ω | 3.76 V |
| 48 Ω (rails drawn as before #253) | 34.3 V |

**Every cell in the row, including the GPIO from #245, ties `DVDD` to `VDD` and `DVSS` to
`VSS` in metal.** Both clamps sit between `VDD` and `VSS` (`design/core_pad.spice`), and
those core rails are much narrower than the `DVDD` and `DVSS` stripes. With ties at the two
landings only, the current from one clamp to the other stays on the core rails: three cells
of `VDD` or `VSS` come to about 1.1 Ω at the high value and 125 °C. That lies between the
0.54 Ω and 2 Ω probes, and the 2 Ω probe leaves only 0.24 V below the limit before the
landing connections.

With a tie in every cell, each core rail runs in parallel with its wide rail. Over the same
three cells, at the high value and 125 °C:

| Rail pair | Core rail alone | Wide rail alone | In parallel, ideal ties |
|---|---|---|---|
| `VDD` with `DVDD` | 1.08 Ω | 0.20 Ω | 0.17 Ω |
| `VSS` with `DVSS` | 1.08 Ω | 0.18 to 0.23 Ω | 0.16 to 0.19 Ω |

The `DVSS` range runs from all six stripes to the five that remain on Metal5 if the
[crossing](#crossing-in-the-supply-cell) carries nothing. These are arithmetic on the
extracted values, scaled by the Metal5 factor of 1.370. Both pairs are inside the 0.54 Ω
probe. The ties have their own resistance, which the table and the probes leave out. A
clamp's current passes through them to reach the wide rail, so size them for the pulse:
0.1 Ω carrying all 1.33 A drops 133 mV.

These peaks are not recorded results, and no deck or extraction is committed for
them. They used the 0.6 µm channel and the pinned `sm141064.ngspice`. The same deck gave
3.492 V for one clamp, the recorded value. The probes leave out the landing connections
and the metal from the rails to each clamp, so the peak at the bond pads will be higher.
In `core_pad` the drawn metal costs a single clamp 0.27 V. The 48 Ω figure is a debug
extraction from #246.

The same probes gave 3.47, 3.82 and 4.79 V for two half-size clamps at the first
three resistances, with the clamp device halved and the full trigger kept. The
choice of full-size clamps does not rest on them.

The resistances are guidance for the layout. The limit is still 4.0 V, and rail
resistance gets no spec row.

### Which resistance values to use

**#246 extracts the pulse path at the PDK's high-resistance corner, `hrhc`, and uses it
at all 15 process and temperature points.** Metal and transistors vary independently, so
high resistance can meet any transistor corner. This is stricter than
`sim/rail-clamp-routed`, which uses the high values at `ss` only.

**`hrhc` is the chosen test condition. It is not shown to bound `hrlc`**, the PDK's other
high-resistance corner. The two have the same resistances and differ only in metal
capacitance, which is lower at `hrlc`. **Checking at `hrhc` only is expected to be the
optimistic side for capacitance: less of it should raise the peak.** The two nodes that
matter pull opposite ways, and `tco` is much the stronger. On the clamp gate, extra capacitance
slows turn-on. On the trigger's sense node (`tco` in `design/core_pad.spice`), it keeps
the inverter driving that gate for longer. In a local debug probe of one clamp without
metal, at `ss`, 125 °C, 1 pF added to the gate raised the peak by 3 mV, and 1 pF added to
`tco` lowered it by 0.12 V. We picked 1 pF for the probe. The wiring capacitance of these
nodes has not been extracted, so the size of the effect at `hrlc` is unknown. The
direction assumes the two nodes change by similar amounts.

The choice between the two matters for the
[runs that carry capacitance](#post-layout-check-of-the-clamp-peak), because networks
extracted as in `sim/rail-clamp-routed` contain no capacitance. A bench without
capacitance is not shown to bound either corner, so **`hrlc` is [not evaluated](#not-evaluated) and is required**:
the row cannot be ratified until the `klt pex` run and the
[combined run](#post-layout-check-of-the-clamp-peak) are also committed at `hrlc`.

| Value at 25 °C | Typical | High |
|---|---|---|
| Metal1 to Metal4 | 0.09 Ω per square | 0.102 Ω per square |
| Metal5 | 0.04 Ω per square | 0.049 Ω per square |
| One via cut | 4.5 Ω | 15 Ω |
| Via4 cuts for 0.1 Ω | 45 | 150 |
| 26 cuts, as in the Via3 or the Via4 array of one 15 µm rail stub | 0.17 Ω | 0.58 Ω |

These are the values in `layout/rail_resistance.py`. The sheet values come from the
pinned `sm141064.ngspice` and the cuts from `gf180mcuD.tech`. That Magic file gives
0.104 Ω for Metal1 to Metal4 at `hrhc`. At the pinned revision it also gives 0.07 Ω for
Metal5, which `f6eeac7` corrects to 0.049 Ω.

**#246 scales each layer to the simulated temperature with its own coefficient.** The
factors are relative to 25 °C:

| Conductor | Coefficient per °C | At −40 °C | At 125 °C |
|---|---|---|---|
| Metal1 to Metal4 (`rm1` to `rm4`) | 3.33e-3 | 0.784 | 1.333 |
| Metal5 (`tm11k`) | 3.7e-3 | 0.760 | 1.370 |
| Via cuts | none in the PDK, 3.33e-3 assumed | 0.784 | 1.333 |

**The via coefficient is an assumption, not a PDK value.** It is the Metal1 to Metal4
figure, borrowed. Taking more series resistance as the conservative side, a larger
coefficient is conservative above 25 °C and a smaller one below it. At −40 °C the assumed
value takes 22% off each cut, so there it errs towards optimistic if the cuts change less
than that. The assumed value is not shown to be conservative at any temperature.

The scaling has to come before the network is reduced to its ports, because a reduced
resistor mixes layers. That means one extraction for each of the three temperatures.
`sim/rail-clamp-routed` instead applies 3.33e-3 to every reduced resistor. **#246 cannot
copy that step**, because the rails of the six-pad row are mostly Metal5. For the single
clamp of `core_pad` the difference is small: in a local debug probe at `ss`, 125 °C,
scaling each layer first gave 3.759 V, and that bench's method gave the recorded 3.757 V.

**At the high value and 125 °C, 0.1 Ω takes 200 Via4 cuts.** There is room for them: a
60 µm wide array at the 0.62 µm pitch of `core_pad` holds 96 cuts per row.

The margin has to cover the whole path. The probe at 0.54 Ω per rail leaves 1.10 V below
the limit, and the two landing connections, the ties and the metal to each clamp still have
to come out of that. Two landing connections of 0.1 Ω each take 0.27 V.

### Crossing in the supply cell

The supply landing ends at y = 62 µm, and the lowest `DVDD` stripe is at
y = 118 to 133 µm. The `DVSS` stripe at y = 70 to 85 µm lies between them. Drawn
from edge to edge on Metal5, it would cut the landing off from its rail.

**In the supply cell only, that one `DVSS` stripe leaves Metal5 between the edge
stubs.** It crosses on Metal3 and Metal4 in parallel, both from edge to edge at the
full 15 µm height. The supply landing then continues on Metal5 to the `DVDD` stripe.
All other `DVSS` stripes stay on Metal5.

The table gives the resistance of that one stripe at 25 °C, from its Metal5 edge on the
left of the cell to its Metal5 edge on the right. In each stub the current passes a Via4
array between Metal5 and Metal4. The part that crosses on Metal3 also passes a Via3 array
in each stub. Every array has 26 cuts, as drawn today.

| Part of the path | Typical | High |
|---|---|---|
| Via4 arrays of the two stubs, in series | 0.35 Ω | 1.15 Ω |
| Metal4 path | 0.45 Ω | 0.51 Ω |
| Metal3 path, with the Via3 arrays of the two stubs | 0.80 Ω | 1.66 Ω |
| Metal4 and Metal3 paths in parallel | 0.29 Ω | 0.39 Ω |
| **Crossing, total** (Via4 arrays plus the parallel paths) | **0.63 Ω** | **1.54 Ω** |
| Metal5 stripe it replaces | 0.20 Ω | 0.25 Ω |

A debug run of the sheet solver in `layout/rail_resistance.py` on this geometry gives the
same two totals.

The vias dominate, so the crossing stripe carries little of the current unless its Via3
and Via4 arrays grow. The other five `DVSS` stripes are 66 of the 81 µm of `DVSS`
Metal5. Without any help from the crossing they give 0.056 Ω across the cell at the high
value, against 0.045 Ω for all six.

The ground landing needs no exception, because the same `DVSS` stripe is the first
one it meets.

If #246 takes the supply under the stripe instead, the rule needs no exception, but
every Via4 array on that path carries the whole pulse, and any part on Metal3 passes Via3
as well. To add no more than 0.1 Ω, or 133 mV, one Via4 array needs 150 cuts at the high
value and 200 at 125 °C.

Higher up in both power cells, `DVDD` and `DVSS` stripes alternate. Any metal that
joins two stripes of one net, or takes a stripe to the clamp, has to pass the other
net on a lower layer. Size those vias for their share of the pulse too.

### Clamp leakage

The cost of two full-size clamps is leakage. Local debug probes at 3.63 V, `ff`,
125 °C on the pinned PDK gave the values below. They are not recorded results, and
no deck is committed for them.

| Clamp in each power cell | One clamp | Pair |
|---|---|---|
| Full size | 0.31 µA | 0.61 µA |
| Half size, full trigger kept | 0.17 µA | 0.35 µA |

We accept the extra 0.26 µA so that each cell uses the clamp with a recorded peak. The
0.6 µm channel accounts for 0.06 µA of each full-size clamp (DR-0003, Amendment 5).

No row limits this. The disabled-input row allocates current to each GPIO, and the
clamps are in the power cells. The consumer's sleep-current budget is still open, so
there is no figure to derive a clamp limit from. #246 reports the pair's leakage without
a limit, from one DC measurement with the tied supply powered at 3.63 V, at `ff`, 125 °C.
That measurement is separate from the 15 pulse runs, in which the assembly is unpowered.
The consumer has to add the result to the 4 µA allocated to the four GPIOs.

### Not evaluated

The simulations cited here do not cover the following. The pulse check as defined above
does not cover them either:

- **The pulse path from a GPIO pad.** The 15 runs inject at the supply landing and return
  at the ground landing. A pulse entering at a GPIO pad takes a longer path: with the pad
  positive to ground, through its upper diode to `DVDD`, along the rails and ties to the
  clamps, and back to the ground landing. That adds the diode and more metal, so the pad
  voltage is higher than in the path checked. **Assigned to #246.** It stays not evaluated
  until a result is committed there.
- **Monte Carlo for the two-leg peak** (T1 item 6). This is an **open gap**, not an
  inapplicable item. Trigger and clamp mismatch between the two legs is not sampled, so
  neither its effect on the peak nor its effect on the current split is known.
- **Self-heating.** One clamp carrying the whole pulse dissipates about 5 W for 100 ns
  (DR-0003, Amendment 2, item 3), and the simulation does not model the heating. This
  assembly uses that clamp twice. Each carries only part of the pulse, but the real peak
  may still be higher than the simulated one.
- **Supply ramp and release.** Whether this clamp stays off while the supply ramps, and
  whether it releases after a pulse, is unknown. DR-0003, Amendment 3 shows release for
  the `DVDD` clamp only.
- **Snapback and failure current.** The simulation shows neither. How much current each
  clamp can carry therefore stays open, even when the rail stays within 4.0 V. The shorter
  0.6 µm channel makes this gap matter more (DR-0003, Amendment 5).
- **Current density** and electromigration in the metal and the via cuts.
- **The peak at `hrlc`.** It is **required** and has no result. Lower metal capacitance is
  expected to raise the peak, by an unknown amount. No committed evidence shows that the
  [primary bench](#which-resistance-values-to-use), which has no capacitance, bounds it.
  **Assigned to #246**, as a second `klt pex` run and in the combined run below.
- **Temperature-scaled resistance together with extracted capacitance.** The primary bench
  has the first without the second, and `klt pex` has the second without the first. Rail
  drop depends on the resistance and on the clamp current at that instant, and the
  capacitance of the sense node and the clamp gate changes that current. No committed
  evidence shows that the separate runs bound the combined case. **Assigned to #246**, as
  the [combined run](#post-layout-check-of-the-clamp-peak).
- **Substrate resistance.** Metal networks extracted as in `sim/rail-clamp-routed` also
  leave out contacts and diffusion.

### Relation to the origin's ESD record

The origin's
[DR-0004](https://github.com/2AMLogic/sky130-io-ring/blob/446c2bea7eb216dca451398f08c95f665d3b2eb2/spec/decisions/0004-esd-network-topology.md)
and its ESD rows are still proposed. This record compares with them as follows:

| Origin | This record |
|---|---|
| RC-triggered NMOS supply clamps, with grounded-gate clamps as fallback only (ESD.4, ESD.5) | Consistent. Both clamps are RC-triggered, and there is no grounded-gate clamp. |
| Simulation can show turn-on, path choice, current split and node voltage. It cannot show failure current or an HBM or CDM level. | Consistent. #246 reports the peaks and each clamp's share of the current. |
| A thick-oxide clamp on the I/O supply, a thin-oxide clamp on the core supply, and no direct clamp between the two supplies (ESD.4 to ESD.6) | Departure. The supplies are tied, so there is one rail to clamp. Both clamps are 3.3 V devices. |
| Devices stay within their model voltage ranges during the pulse (ESD.7). No limit is adopted for thin-oxide devices. | Departure. The limit is the 4.0 V budget of DR-0008, itself an assumption. |
| Parallel clamp legs share the current within ±25%, or ±40% as fallback, with rail resistance included (ESD.9) | Departure. The split is reported but is not a pass criterion. The ±40% fallback is the reporting threshold. See below. |
| A series resistor and a local clamp at the receiver gate, with the diode pair and supply clamp alone as fallback (ESD.3) | The origin's fallback, as in this repo's [ESD network](../io-ring.md#esd-network), where a secondary stage is a stretch. |

Rail resistance is no reason to depart from ESD.9, because ESD.9 already includes it. Nor
is the split hidden from simulation: it is reported in all 15 runs. It is report-only
because ESD.9 is still proposed at the origin, its band a design target, and this repo does
not ratify a row ahead of the origin. If the origin ratifies it, it comes here as a new
decision. Until then the pass criterion is the rail voltage, under the DR-0008 budget: 4.0 V
at the landings and in every cell. One clamp alone took the whole 1.33 A at 3.757 V in the
record with its drawn metal. That record has no bond landing, so it does not show the same
for this assembly.

**A peak within 4.0 V does not show that an uneven split is safe for the clamps.** The clamp
that carries more current also absorbs more of the pulse energy, and the simulation models
neither self-heating nor failure current. Each clamp's current-carrying margin
[stays open](#not-evaluated), which is why #246 reports the split. We read ±40% as each
clamp carrying 30% to 70% of the pulse. #246 has to explain a split outside that range, but
the range is not a limit.

**Trigger mismatch is not sampled.** The 15 runs are deterministic and use two identical
clamp and trigger instances, so the split comes only from the asymmetry of the rails and
of the cells' positions. ESD.9 calls uneven sharing the usual early failure in a wide
clamp. A split inside 30% to 70% here says nothing about what mismatch would add.

The origin leaves its clamp device and sizing (gate G5) and its trigger time constant
(gate G6) open. It lists clamp devices and time constants as specific to each PDK.
This record reuses the device and trigger of DR-0003, so it settles neither gate for
the origin.

Gate G6 also proposes a limit on how fast the supply may ramp and a recovery check
after the pulse. Neither is ratified, so this record sets no such requirement, and
[neither has been evaluated](#not-evaluated) for this clamp. If the origin ratifies
those requirements, they come here as a new decision.

## One row of six

Place six 75 × 350 µm cells on one edge, all landings facing out. From pin 1
to pin 6 the order is **PB0, GND, PB1, PB2, supply, PB3/RESET**. Abut the
standard stubs on Metal3/4/5 through all five interfaces, and join each cell's
left and right stubs with
[edge-to-edge Metal5](#rail-resistance-between-the-clamps), apart from the
[one crossing in the supply cell](#crossing-in-the-supply-cell). The row ends at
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

Item 7 is post-layout verification, and `klt signoff` accepts only a `klt pex` report
for it. Every row that lists item 7 commits that report and states two of its fields:
`extraction.model`, which says what the parasitic model covers, and `body_bias`, which
says whether every device body had a proper bias.

| Row | Evidence | T1 items | Item 6 (statistical) | Issue |
|---|---|---|---|---|
| Analog GPIO | The schematic with the disabled receiver above. In analog mode, `Y` low and the current rows below. In digital mode, the existing 3.3 V GPIO rows for drive, edges, thresholds, hysteresis and pulls. | 1, 5, 6, 9 | Applies to the digital-mode thresholds, hysteresis, `VOL`/`VOH` and pulls, as [sampled for the ring](../../sim/mc/README.md), on the new cell. Not to the analog-mode functions. | #245 |
| Analog path resistance | Magnitude of ΔV(`AIN`)/ΔI(load) across the pad range, at each supply and corner. On the extracted cell, between [two separate points](#post-layout-check-of-the-analog-path). | 5, 7, 9 | Does not apply. A one-sided parasitic bound, held over corners and extraction. | #245, then #250 on the extracted cell (item 7) |
| Added pad capacitance | Admittance at `PAD` at 1 MHz with `AIN` unloaded, from the extracted cell with its landing and `AIN` route. | 5, 7, 9 | Does not apply. A one-sided parasitic bound, held over corners and extraction, as for the ring's capacitance rows. | #250 |
| Pad leakage in analog mode | Signed pad current over the full sweep with the diode skews, and the separate 25 °C limit. | 5, 6, 9 | Applies. The limit is an ADC accuracy allocation. Monte Carlo is combined with the corner sweep, and the diode leakage stays bounded by the corner skews. | #245 |
| Disabled-input supply current | Total current from the tied supply in both sweep directions, with the worst-corner margin. | 5, 9 | Does not apply. A one-sided supply-current bound, held over corners. | #245 |
| Tied supply and ground | DRC, LVS and ERC of the assembled layout, with each rail traced to its own bond pad. | 2, 3, 4, 11 | Does not apply. A connectivity check. | #246 |
| Tied-rail clamp peak | The pulse on the sized, routed pair at all 15 process and temperature points, applied and returned at the bond landings through the extracted landing connections, rails and clamp access. At each point, the peaks from pad to pad and inside each cell, and each clamp's share of the current at the pad-to-pad peak. The same pulse through `klt pex` on the extracted assembly, as [described below](#post-layout-check-of-the-clamp-peak), at `hrhc` and at `hrlc`. The [combined run](#post-layout-check-of-the-clamp-peak) at both. | 5, 7, 9 | **Open gap.** Item 6 is [not evaluated](#not-evaluated): the peak of two parallel legs depends on how well they match, and no run samples mismatch between the two clamps or their triggers. | #246 |
| Pad order and rail continuity | The same layout checks, covering all five abutments. | 2, 3, 4, 11 | Does not apply. A layout check. | #246 |

### Post-layout check of the analog path

The resistance runs from the `PAD` bond landing to the point where `AIN` leaves the cell.
#250 needs both as separate nodes in the extracted netlist, with the resistance of the
route between them.

`klt pex` does not give that for a plain metal route. It writes two labels on one net as one
pin, `AIN|PAD`, so ΔV(`AIN`)/ΔI reads zero whatever the route is. A debug extraction of
`gpio` with an `AIN` label added on its `PAD` metal did this in klt 0.10.0, also with
`--resistance-graph --resistance-network`
([klayout-tools#10720](https://github.com/2AMLogic/klayout-tools/issues/10720)). #250
therefore has to separate the two points and check the netlist it simulates. A netlist in
which they are one node is not evidence for this row.

### Post-layout check of the clamp peak

The default `klt pex` model gives each net one lumped resistance, which cannot show a
voltage drop along a rail. For this row, #246 runs it with these options, both present
in klt 0.10.0:

- `--deck-option parasitic_corner=hrhc`, the
  [high-resistance corner](#which-resistance-values-to-use), and a second run with
  `parasitic_corner=hrlc`, which is required as well
- `--resistance-graph --resistance-network`, which keeps the resistance between the
  terminals of a net

The report lists the nets that fell back to the lumped model. If a rail or a landing net
is among them, the report is not evidence for this row.

**A net that did not fall back can still take the pulse in the wrong place.** The pulse is
applied and returned at the two bond landings, so each needs its own node in the written
netlist, with the current from it to the clamps passing through the extracted access metal
and vias. In the review of this record, a klt 0.10.0 probe moved a supply label along an
access wire on a test rail: the written SPICE did not change, the supply pin sat on a
transistor drain, and the net was reported as reduced, with no fallback. That probe is a
review finding, with no committed testbench. #246 therefore identifies both landing ports
in each netlist it simulates and shows the extracted resistance between each port and the
clamps, against the landing geometry. A netlist that cannot represent either landing is
not evidence for this row, and item 7 stays open. Later klt releases describe separate
pins for labels at different positions. That has not been tried here.

`klt pex` also does not scale metal with temperature
([klayout-tools#12122](https://github.com/2AMLogic/klayout-tools/issues/12122)).
The bench for items 5 and 9 does, with
[each layer's own coefficient](#which-resistance-values-to-use), but carries no
capacitance. **#246 therefore also runs a combined case:** the pulse at all 15 points on
the distributed network, with each layer scaled to the simulated temperature and with the
extracted capacitance, once with that of `hrhc` and once with that of `hrlc`. The
landing-port rule above applies to it too. Committed evidence that the separate runs bound
the combined case would replace it. If #246 can produce neither, the peak stays open.

The results of the bench, of both `klt pex` runs and of the combined run have to stay
within 4.0 V.
