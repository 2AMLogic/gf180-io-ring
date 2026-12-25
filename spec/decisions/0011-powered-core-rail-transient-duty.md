# DR-0011: An ESD-like transient on a powered core `VDD` rail — clamp duty and ceiling

**Status: Proposed.** The decision is the operator's, as for DR-0006 (#96). The
record answers the questions DR-0006 answered for `DVDD` for the core rail,
backed by instrumented probes of the clamp gate drive. It proposes no limit and
moves none: no limit in a deck, no manifest row, no spec row. No cell gains an
ESD claim from it. Numbering: `main` holds DR-0001 to DR-0010 and no open PR
takes 0011 (checked 2026-12-25).

## Context

The `esd_core_rail_release` deck (DR-0003 Amendment 6, record
`sim/gpio-corners/records/20261225T114522Z`) drives `core_pad` with the same
1.33 A / 10 ns-rise pulse as the unpowered `esd_core_rail` deck, but with `VDD`
held at 3.3 V through 50 Ω. All 15 corners released. With the rail up, `VDD`
peaks at 7.60 V (`ff`/−40 °C) to 8.10 V (`ss`/125 °C); unpowered, the netlist
peaks at no more than 3.49 V (Amendment 5 item 4). The core interface is built
from 3.3 V devices. The peak row is report-only: it has no limit, and it is not
a pass.

The spec and two records border this one, and none answers the question:

- `spec/io-ring.md` §ESD network has two stress rows, `HBM | 2 kV, design
  target only` and `CDM | not targeted in this spec`. Both are unpowered
  handling events. There is no powered-state stress row for anything to be in
  duty under.
- DR-0008 bounds peak `VDD` at 4.0 V for the **unpowered** deck (its items 3
  and 4: `DVDD`, `DVSS`, `VSS` at 0 V and the cell unpowered). The figure is
  the `DVDD` headroom ratio applied to 3.3 V, an assumption, not a spec row.
- DR-0006 ruled on the powered `DVDD` rail only: outside the ratified duty, no
  ceiling, report-only. It says nothing about the core rail, and its mechanism
  was measured on the `DVDD` clamp.

The origin keeps the same boundary. `sky130-io-ring` DR-0004 (proposed,
ratification pending; `684ad708`) has a powered-pulse criterion, R2-P, that
tests one thing: that the clamp is not held on across a powered rail. It
reports the peak rail voltage and sets no ceiling for it. Its §ESD.7 records
that the sky130 PDK publishes model validity ranges, "not breakdown ratings",
and that no absolute maximum was found. Whether this clamp owns a powered
transient is therefore open here, and it is the operator's call.

Duty and device limit are kept apart, as in DR-0006. **Duty** is which events
the clamp must handle: a spec choice. **Device limit** is what the silicon
tolerates: a PDK fact, and this PDK does not document one.

## The number this record is about

Recorded results (batch fleet, 15 corners, DR-0003 Amendment 6), simulated
clamp behaviour, not a rating:

| Figure | Value | Source |
|---|---|---|
| `esd_core_rail_release_peak`, powered | 7.60085 V (`ff`/−40 °C) to 8.09616 V (`ss`/125 °C) | `records/20261225T114522Z/results.tsv`, `v_peak_pwr` |
| clamp gate peak, powered | 1.10655 V (`fs`/−40 °C) to 1.62887 V (`sf`/125 °C) | same record, `v_gate_pk_pwr` |
| `esd_core_rail` peak, unpowered netlist | 2.6147 V to 3.49173 V | `records/20261223T101227Z/results.tsv`, `v_peak` |
| 4.0 V | unpowered-deck budget | DR-0008; `V_CORE_BUDGET`, `gen_requests.py` |
| 1.33 A / 10 ns rise, 50 Ω series, 5 µs window | bench inputs and assumptions | `gen_requests.py`; not spec rows |

## Reproduction and instrumentation

Probes, not evidence: one corner per deck, run on the dispatch host
(`loom-crew-6`) on 2026-12-25 from the worktree of this record's PR. They are
admissible only as DR-0003 Amendment 1 item 2 admits its host probes.

- **Command.** `ngspice -b <deck>.cir`, one corner at a time, with an isolated
  `HOME` and `NGSPICE_MEAS_PRECISION` unset, as `klt sim` runs a corner. Each
  `.cir` is composed as `klt sim` composes one: the corner's four `.lib`
  sections, an `.include` of the deck, `.temp`, then `.meas` cards.
- **Engine.** ngspice-47 on the host, binary sha256 `39ca1adb…`, the build the
  record's envelope names as its client engine. The fleet runner's is
  `b53a1e33…`.
- **Models.** The pinned revision, open_pdks `c6d73a35`, variant `gf180mcuD`:
  `sm141064.ngspice` sha256 `6edba54d…`, the digest the record's envelope names.
  It was read from a throwaway copy of the revision, not staged with a job.
- **Netlist digest.** The committed decks are untouched. Each probe includes a
  copy of the deck body whose only difference from the record's `.sp` is the
  `.include` path of `design.ngspice`.

| File | sha256 |
|---|---|
| committed `esd_core_rail_release.sp` (record `20261225T114522Z`) | `f5d08467e6f9a848acf29e88df3cce9bbe847d148e2c8de39bc1e1637f9f59b0` |
| committed `esd_core_rail.sp` (record `20261223T101227Z`) | `604f06697306e894c6a0dc1be4b6c5e79b45743ade75e41b4445fa43b2123a32` |
| probe copy, powered | `c374634dece519309e065e03b8e1758fd8275699ca0e6c895853cbc9f4a877fa` |
| probe copy, unpowered | `692513551f58b0227c61808fd680d6e1c77f415b3fe2d0149ac3cfefa601bb69` |
| `design/core_pad.spice`, identical to both records' copies | `29db895e67bd53273ac30718bdaea322839bf4c4e47ee5cd30bf76ad072d6cd2` |

- **Reproduced.** At typical/25 °C, `ss`/125 °C and `ff`/−40 °C the probes
  return the record's `v_peak_pwr` and `v_gate_pk_pwr` (powered) and `v_peak`
  (unpowered) to every printed digit. The rows read at 4.5 µs were not
  reproduced: the powered probes stop at 300 ns, past the pulse and short of
  the record's read time.
- **Composed probe decks**, sha256 to 16 digits: powered at typical/25 °C
  `a146dae7df96bfc9`, at `ss`/125 °C `0ecb42497f631e05`, at `ff`/−40 °C
  `d16027c5c7e71149`; unpowered `39caccf779cf7360`, `9da84eddfcaa69bc`,
  `ce48ac4c675de67d`; supply control at 0, 2.97 and 3.63 V `6899a7dc1f19520e`,
  `0278e1b68bd73674`, `ddff5c5f34411222`; timestep controls `f7ae64e9d475ad2b`
  and `32117a8258eca3c2`; the `DVDD` deck `9a94e6f6b93484c9`.
- **Added.** `.meas` cards on `vdd`, the clamp gate `gco`, the trigger sense
  node `tco`, and the BSIM4 instance currents of the clamp and of the trigger
  inverter (`id`, and the clamp's `isub`), at fixed times and as peaks.
- **Window.** The powered deck's 1 ns maximum step is not under-sampling the
  peak: at 0.2 ns the peak moves by 0.16 mV and every value through the plateau
  by under 1 mV. The unpowered deck is more step-sensitive: at a 1 ns step its
  peak moves from 2.89857 to 2.89334 V and its reading at 110 ns from 2.898 to
  2.84507 V. Both moves are far below the 4.6 to 5.0 V between the decks at
  these corners.

## What the clamp gate does from a powered start

Three corners, the two ends of the record's powered-peak range and the
typical point. Volts unless stated.

| Quantity | Deck | typical/25 °C | `ss`/125 °C | `ff`/−40 °C |
|---|---|---|---|---|
| peak `VDD` | powered | 7.8955 | 8.09616 | 7.60085 |
| peak `VDD` | unpowered | 2.89857 | 3.49173 | 2.6147 |
| time of the peak (ns) | powered | 111.00 | 111.00 | 111.00 |
| time of the peak (ns) | unpowered | 111.00 | 11.00 | 1.50 |
| `tco` quiescent, at 0.5 ns | powered | 3.29999 | 3.29999 | 3.29999 |
| `tco` quiescent, at 0.5 ns | unpowered | ≈ 0 | ≈ 0 | ≈ 0 |
| clamp gate quiescent, at 0.5 ns | both | ≈ 0 | ≈ 0 | ≈ 0 |
| `tco` at 11 ns | powered | 3.79463 | 3.78399 | 3.80307 |
| `tco` at 11 ns | unpowered | 0.939451 | 0.998249 | 0.891616 |
| `tco` at 60 ns | powered | 3.98301 | 3.94807 | 4.0235 |
| `tco` at 60 ns | unpowered | 0.964812 | 1.02324 | 0.921471 |
| `VDD` at 11 ns | powered | 7.60291 | 7.76182 | 7.32887 |
| `VDD` at 11 ns | unpowered | 2.8804 | 3.49173 | 2.48167 |
| `VDD` at 60 ns | powered | 7.75549 | 7.93295 | 7.47474 |
| `VDD` at 60 ns | unpowered | 2.87113 | 3.4655 | 2.49364 |
| clamp gate peak | powered | 1.29206 | 1.55312 | 1.12354 |
| clamp gate peak | unpowered | 2.66577 | 3.28532 | 2.22522 |
| time of the gate peak (ns) | powered | 11.30 | 11.30 | 11.00 |
| time of the gate peak (ns) | unpowered | 11.06 | 11.06 | 11.06 |
| clamp gate at 60 ns | powered | 1.25439 | 1.49018 | 1.09524 |
| clamp gate at 60 ns | unpowered | 2.66297 | 3.28244 | 2.22217 |
| clamp gate at 111 ns | powered | 1.224 | 1.43899 | 1.07324 |
| clamp gate at 111 ns | unpowered | 2.6612 | 3.28087 | 2.21981 |

The mechanism DR-0006 measured on the `DVDD` clamp is present here, and it is
now measured rather than inferred:

1. **The trigger idles at the rail.** `tco` sits at `VDD` before the pulse
   (3.29999 V) because the trigger resistor is a `pfet_03v3` with its gate on
   `VSS` and conducts always. That holds the inverter's `nfet` on, and the
   clamp gate rests at 0 V in both decks.
2. **The inverter divides instead of switching.** On the pulse `tco` follows
   its RC and reaches 3.78 to 3.80 V at 11 ns while `VDD` is at 7.33 to
   7.76 V. The `nfet` then has 3.8 V of gate drive where the unpowered deck
   gives it 0.89 to 1.0 V, and the `pfet` has 3.5 to 4.0 V of source-gate
   drive against 1.6 to 2.5 V. Both conduct: their drain currents are equal to
   within 3 % at 11 ns (0.144 and 0.146 A at typical, 0.113 and 0.114 A at
   `ss`/125 °C, 0.170 and 0.174 A at `ff`/−40 °C), against 8 to 14 mA each in
   the unpowered deck. The gate settles where the two currents cross, 1.1 to
   1.7 V lower than unpowered.
3. **The clamp is driven at roughly half.** The gate peaks at 1.12 to 1.55 V
   against 2.23 to 3.29 V unpowered, at the same three corners, and in both
   decks it peaks within 0.3 ns of the end of the rise.

This explains the higher peak, and a control shows the cause is the quiescent
state and not the harness. With the same powered deck, options and timestep,
and only the supply changed (typical/25 °C):

| `Vsup` (V) | 0 | 2.97 | 3.3 | 3.63 |
|---|---|---|---|---|
| peak `VDD` (V) | 2.83809 | 7.63842 | 7.8955 | 8.08296 |
| clamp gate peak (V) | 2.60362 | 1.38997 | 1.29206 | 1.23442 |
| `tco` quiescent (V) | ≈ 0 | 2.96999 | 3.29999 | 3.62999 |

With the supply at 0 V the powered deck peaks at 2.84 V with the gate at
2.60 V, the unpowered behaviour. At every supply point of DR-0002's core axis
it peaks between 7.64 and 8.08 V. The peak moves by 0.44 V across the ±10 %
supply range; the step from a 0 V supply to the low end of the axis is 4.80 V.

## Where the pulse current goes: a mechanism DR-0006 does not report

In the unpowered deck the clamp's channel current alone accounts for 99 % of
the pulse at the `VDD` node. In the powered deck the balance closes only when
the clamp's `isub` is counted. `isub` is the BSIM4 impact-ionisation substrate
current. Amperes unless stated; the pulse is 1.33 A.

| Current, powered deck | typical @11 ns | typical @111 ns | `ss` @11 ns | `ss` @111 ns | `ff` @11 ns | `ff` @111 ns |
|---|---|---|---|---|---|---|
| `VDD` (V) | 7.60291 | 7.8955 | 7.76182 | 8.09616 | 7.32887 | 7.60085 |
| clamp gate (V) | 1.29095 | 1.224 | 1.54847 | 1.43899 | 1.12354 | 1.07324 |
| clamp channel `id` | 0.694037 | 0.684047 | 0.694479 | 0.684784 | 0.699195 | 0.687801 |
| clamp `isub` | 0.404908 | 0.400882 | 0.429988 | 0.428614 | 0.379254 | 0.37577 |
| trigger inverter `pfet` `id` | 0.144076 | 0.14815 | 0.11305 | 0.117923 | 0.16973 | 0.173068 |
| supply branch | 0.0860582 | 0.0919099 | 0.0892363 | 0.0959232 | 0.0805773 | 0.0860169 |
| sum, less the pulse | −0.0009208 | −0.0050111 | −0.0032467 | −0.0027558 | −0.0012437 | −0.0073441 |
| sum without `isub`, less the pulse | −0.405829 | −0.405893 | −0.433235 | −0.43137 | −0.380498 | −0.383114 |

| Unpowered deck at 60 ns | typical/25 °C | `ss`/125 °C | `ff`/−40 °C |
|---|---|---|---|
| `VDD` (V) | 2.87113 | 3.4655 | 2.49364 |
| clamp gate (V) | 2.66297 | 3.28244 | 2.22217 |
| clamp channel `id` (A) | 1.31965 | 1.32111 | 1.31629 |
| clamp `isub` (A) | 2.2758e-05 | 1.02212e-04 | 9.54607e-06 |
| trigger inverter `pfet` `id` (A) | 0.0103171 | 0.00877981 | 0.0136913 |

What this says, and what it does not:

- **Unpowered**, the clamp channel carries 99 % of the pulse at `VDD` 2.5 to
  3.5 V, and `isub` is about 0.1 mA at most.
- **Powered**, the channel carries 51 to 53 % at `VDD` 7.3 to 8.1 V. The
  model's impact-ionisation current carries another 28 to 32 %. The trigger
  inverter, with both devices on, burns 8 to 13 % from `VDD` to `VSS`, and the
  supply branch takes 6 to 7 %. The remainder, 1 to 7 mA, charges the
  capacitances.
- **The peak is the balance point of that model.** 7.60 to 8.10 V is where the
  compact model's channel and impact-ionisation currents, the inverter and the
  supply add up to the pulse. The card the clamp bins into (`nfet_03v3.13`,
  L 0.5 to 1.2 µm, W 10 to 100 µm) carries `alpha0 = 6.7040286e-06` and
  `beta0 = 21.084`, and states no voltage range over which they were fitted:
  the model file gives geometry ranges only. Snapback is not in the models
  (DR-0003 Amendment 5 item 7). So the number says where the model balances.
  It is not evidence of what the device holds.
- **The same check on the `DVDD` deck of DR-0006** (typical/25 °C; its
  `v_peak_pwr` 8.65956 V, `v_gate_pk_pwr` 2.53352 V, `tio` 5.32844 V, `DVDD`
  8.43124 V and `gio` 2.40438 V at 60 ns all reproduce) gives a channel
  current of 0.582177 A and `isub` 0.669979 A at 60 ns, and 0.51571 A against
  0.731518 A at 111 ns: there roughly half of the pulse is impact ionisation.
  DR-0006's statement that the clamp "conducts weakly instead of hard" holds
  for the channel; the record did not look at the rest.

**Reported as found:** the trigger mechanism matches DR-0006. A second
component, the clamp's modelled impact ionisation at 7 to 9 V of drain
voltage, is in both powered decks and in neither record.

## Device tolerance: what was looked for

No absolute-maximum rating, operating-voltage limit or model validity voltage
range for the 3.3 V devices was found. Nothing below is a device limit, and no
number in this record is offered as one.

| Where | Revision or file | What is there |
|---|---|---|
| `libs.tech/ngspice/sm141064.ngspice`, header | open_pdks `c6d73a35`, `gf180mcuD`; document YI-141-SM064, Revision 9 | Class labels only: "0.18um 3.3V/6V high voltage MCU process", "Subcircuit model for 3.3V NMOS". No voltage range |
| same file, `nfet_03v3_t` and its corner cards | bins `.0` to `.15` | `lmin`, `lmax`, `wmin`, `wmax` geometry ranges only. `igcmod = 0`, `igbmod = 0`: no gate-current or oxide-breakdown model. `diomod = 1`. Impact-ionisation coefficients with no stated range |
| same file, `.LIB dio` | standalone diode models | `bv` of 11, 10.5 and 11 V on the 3.3 V-area diodes (`diode_nd2ps_03v3`, `diode_pd2nw_03v3`, `diode_nw2ps_03v3`): junction reverse-breakdown fit parameters, as DR-0006 reads the 6 V values. Not a FET limit and not used by these decks |
| `libs.tech/ngspice/design.ngspice` | same revision | Monte Carlo and flicker-noise switches only |
| the whole installed variant: 2,131 text files under `libs.tech` and `libs.ref` (`.gds` and `.mag` excluded) | same revision | A search for absolute maximum, maximum or operating voltage, rating, withstand, reliability and oxide-breakdown wording returns only the parameter help of the PDK's KLayout device generators ("Operating Voltage [3.3V, 5V, 6V]") and three comments in `ldpmos.drc` about metal reliability |
| `libs.ref/gf180mcu_fd_io` | same revision | Liberty file names carry operating conditions (`tt_025C_3v30`, `ff_n40C_3v63`): nominal and ±10 %. No maximum |
| `SOURCES`, and any `docs/` directory | same revision | `SOURCES` holds the revision line only. No documentation ships in the install |

The simulation itself cannot supply the missing fact: with `igcmod = 0` the
models have no gate-oxide failure, so a simulated 8 V on the rail is a
voltage the model computes with, not one it judges.

## Decision items

### 1. Is a transient on an already-powered `VDD` in the core clamp's duty?

- **(a) Yes, under the ratified stress model.** Rejected. The only ratified
  stress rows are HBM and CDM, both unpowered handling events. There is no
  powered-state row for anything to be in duty under.
- **(b) No — outside the ratified duty as the spec stands.** (Recommended, as
  DR-0006 item 1.) The clamp's ratified job is the unpowered HBM-like event
  the `esd_core_rail` deck models. A powered-rail transient is a different
  event. Whether this clamp, a separate structure or none owns it is a spec
  choice the operator makes by ratifying a stress row in §ESD network; a bench
  result cannot decide it. The origin's R2-P does not decide it either: it
  uses the powered pulse to test release and sets no peak ceiling. So this is
  not a second decision on something the origin has ratified.
- **(c) Yes, as a declared design target without a spec row.** Rejected. It
  writes a bound outside the spec, which ages into a de-facto limit without
  ratification, the move DR-0003 Amendment 1 item 3 declines for the
  unpowered case.

### 2. If the event is ever in duty, what ceiling applies to powered `VDD`?

- **(a) Reuse DR-0008's 4.0 V.** Rejected. That budget is a headroom ratio
  declared for the unpowered deck, whose worst corner reads 3.49 V. On the
  powered deck every corner would miss it by 3.6 V or more. Applying it there
  compounds one assumption into two (DR-0006 item 2).
- **(b) Adopt a model validity range, as the origin's operator did for
  sky130.** Rejected here, for lack of a source. The sky130 PDK publishes
  voltage ranges; the gf180mcu install at the pinned revision publishes
  geometry ranges only. A range written for this PDK would be invented.
- **(c) Set a number from this deck.** Rejected. 7.60 to 8.10 V is where the
  compact model balances, with 28 to 32 % of the pulse in its impact
  ionisation, and snapback is not modelled. A ceiling at or above it would be
  a limit read off the result; one below it would be a limit the bench fails
  by construction. Neither says what the device tolerates.
- **(d) Attach no ceiling now.** (Recommended.) The row stays report-only until
  a sourced number exists: a foundry absolute-maximum or operating-voltage
  statement for the 3.3 V devices, or an operator-set design target written
  into §ESD network with the stress row of item 1. Either is the operator's
  call.

### 3. Does `esd_core_rail_release_peak` become a pass/fail row, or stay report-only?

- **(a) Pass/fail now.** Rejected twice over. No ceiling exists to fail against
  (item 2). And the manifest cost is real: `manifests/gf180-io-ring.json` has
  no `esd_core_rail_release` row id, and `COVERS` in `sim/gpio-corners/cite.py`
  maps `esd_core_rail` only. A pass/fail row would be a new declared row that
  tracker item 5 grades uncovered until a 15-corner record cites it.
- **(b) Stay report-only.** (Recommended, and implied by 1(b) + 2(d).) The row
  is context for the release rows: it says how far the rail moved while the
  clamp released, and it is not a pass or a failure.

## Consequences

- Under the ruling, if it follows the recommendations: `esd_core_rail_release_peak`
  stays report-only with no target; 7.60 to 8.10 V is context, not a verdict;
  and the release rows of record `20261225T114522Z` remain what that record
  shows. Nothing changes in `gen_requests.py`, `spec/io-ring.md`, the manifest
  or any `records/` directory.
- **How to read the powered peak.** It is a high-drain-voltage operating point
  of a 3.3 V device that the compact model reaches without snapback, gate
  breakdown or self-heating. It should not be quoted as a voltage the cell
  withstands, nor as one it fails. The netlist also has no drawn metal
  (DR-0003 Amendment 6 item 5). This record makes no ESD rating or
  qualification claim.
- **DR-0006 is incomplete, not wrong.** Its gate-drive mechanism stands. Its
  powered `DVDD` peak, 8.66 V at typical, is likewise a balance of channel and
  modelled impact ionisation. Amending DR-0006's mechanism text is a change to
  an Accepted record and is left to the operator; this record does not make it.
- **Path to a budgeted row**, as in DR-0006: (i) ratify a powered or
  system-level stress row in §ESD network; (ii) source or set the ceiling for
  it; (iii) decide what a simulated check of it can be, given that the pulse
  drives the clamp into a regime the model does not validate; (iv) only then a
  later issue adds the limit, the manifest row and the `COVERS` entry.
- **If the powered event is ever put in duty**, the trigger is where the work
  starts, not the ceiling. The sense node idling at the rail is what halves
  the gate drive; the trigger was sized for the unpowered case (DR-0003
  decision item 1). Redesign is outside this record's scope (#317).
- **What is not shown.** Probes at three corners on one host engine, not a
  15-corner fleet record. No self-heating, no snapback, no current-density
  check. The 4.5 µs rows were not reproduced. No cell is ESD-rated or
  qualified.
