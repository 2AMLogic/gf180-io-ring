# DR-0003: Rail-clamp devices for `DVDD`/`DVSS` and the core rails

**Status: Accepted.**

## Context

`spec/io-ring.md` §ESD network leaves the device choice for the `DVDD`↔`DVSS`
rail clamp and the core `VDD`↔`VSS` rail clamp to a decision record. The rows give
the Target as "one per supply-pad cell" (and "3.3 V devices" for the core rail) and
the Fallback as "big `nfet_06v0` RC-triggered or GGNMOS, whichever is checkable".
Issue #14 needs the choice to capture the supply-pad schematics.

Checkability, from `spec/io-ring.md` §klt coverage: the gf180mcu deck has no
ESD-implant rules (`ESD.1`–`ESD.10`, `ESD.pl`; klayout-tools#3792) and no 5/6 V
latch-up tap rules (#3793). A grounded-gate NMOS is only an ESD clamp with the ESD
implant, so its layout could not be rule-checked here at all.

## Decision

1. **`DVDD`↔`DVSS` clamp** (in both the `DVDD` and the `DVSS` pad cell): an
   RC-triggered big `nfet_06v0` (600 µm total, 60 fingers, L = 0.8 µm, no ESD
   implant). Trigger: a `pfet_06v0` with its gate on `DVSS` as a long-channel
   resistor (W/L = 1/20 µm) from `DVDD` to the sense node, a `cap_nmos_06v0`
   (40 × 40 µm) from the sense node to `DVSS`, and a `pfet_06v0`/`nfet_06v0`
   inverter driving the big device's gate. The RC time constant is a design
   intent of the order of 0.5 µs, not a result.
2. **Core `VDD`↔`VSS` clamp** (in the core-supply pad cell): the same topology in
   3.3 V devices (`nfet_03v3` 400 µm / 40 fingers, `pfet_03v3` resistor,
   `cap_nmos_03v3` 30 × 30 µm, `*_03v3` inverter), per the spec's "3.3 V devices".
3. The trigger resistor is a MOS device, not a poly resistor, so every device in
   the netlists stays in the spec's named families (`*_06v0` pad side, `*_03v3`
   core side).
4. The sizes above are capture-time starting points. They are not derived from a
   discharge simulation; sizing against the stress current is the later ESD design
   issue, and the evidence is "rule-clean layout plus simulation", never a rating.

## Alternatives considered

- **GGNMOS** (grounded-gate `nfet_06v0` with ESD implant): rejected, because the
  deck cannot check the ESD implant rules, so "whichever is checkable" excludes it.
- **Diode-only (substrate-diode) path**: rejected for `DVDD`/`DVSS` (it is the spec's
  Fallback for the core rail only) because it gives no `DVDD`↔`DVSS` clamp.
- **Poly resistor in the trigger**: rejected to keep the device families as named.

### Reconsidering the grounded-gate NMOS (issue #326)

**Amendment status: Proposed.** Retain the RC-triggered `nfet_06v0` on `DVDD`↔`DVSS`.
The GGNMOS rejection stands on narrower grounds. The PDK can check much of the implant
geometry. Two checks need supplementary evidence, the ring contains no GGNMOS to check,
and the pinned device models omit the snapback mechanism that would carry the discharge.

**What the decks test.** In the committed klt 0.8.0 report, seven checks cover implant
width, spacing, overlap with COMP, area, hole area and separation from Nplus and Pplus.
Its `coverage.unmodeled_rules` lists the eight rules below. The middle column is a reading
of `libs.tech/klayout/tech/drc/rule_decks/esd.rb` in gf180mcuD at open_pdks
`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`. The last column counts findings on the
PDK's own test layout. [Item-3 klt report](../../manifests/evidence/item3/io_ring.json)

| Rule | Geometry the PDK runset tests | Findings on `esd.gds` |
|---|---|---:|
| `ESD.3a` | Checks 0.6 µm separation between ESD and NCOMP. | 1 |
| `ESD.3b` | Uses `esd.not_outside(pcomp)`, identical to `ESD.7`. The rule title calls for min/max space to a butted PCOMP, but the predicate measures no distance. | 7 |
| `ESD.4a` | Checks 0.24 µm enclosure of NCOMP edges by ESD edges, excluding ESD edges that interact with PCOMP. | 4 |
| `ESD.6` | Checks 0.45 µm ESD extension perpendicular to the Poly2 gate, using projected enclosure of Poly2 edges that interact with transistor-gate edges. | 2 |
| `ESD.7` | Reports ESD implant on PCOMP using the same polygon selection as `ESD.3b`. | 7 |
| `ESD.9` | Selects ESD polygons with no Dualgate overlap. Partial overlap satisfies the predicate. | 1 |
| `ESD.10` | For COMP ∩ ESD polygons overlapping `LVS_IO`, reports the portion outside the marker. It measures no enclosure margin. A wholly missing marker yields no finding. | 2 |
| `ESD.pl` | Checks 0.8 µm minimum gate length on Poly2 overlapping Dualgate and interacting with ESD, using only edges shared with the transistor gate. | 1 |

Run the control with KLayout 0.30.12 from a scratch directory. The final command
checks that the shipped report still has its original checksum.

```sh
drc="${PDK_ROOT:-$HOME/.ciel}/gf180mcuD/libs.tech/klayout/tech/drc"
reference_checksum=$(sha256sum "$drc/testing/unit/esd.lyrdb") &&
klayout -b -r "$drc/gf180mcu.drc" -rd input="$drc/testing/unit/esd.gds" \
  -rd report="$PWD/esd-run.lyrdb" -rd topcell=7_11_ESD -rd variant=gf180mcuD \
  -rd decks=esd -rd run_mode=flat -rd workers=1 -rd threads=1 &&
printf '%s\n' "$reference_checksum" | sha256sum --check
```

Compare `esd-run.lyrdb` with the shipped `testing/unit/esd.lyrdb` by rule, cell
and marker geometry. All 38 markers matched. Clearing all 30 `LVS_IO` shapes
(119/5) in a copy of that input reduced the two `ESD.10` findings to zero.
Every other finding matched the original.

**When a PDK check counts.** A PDK runset check counts toward “whichever is checkable”
for the geometry it verifies on the candidate GGNMOS. Record the cell, stream hash, tool
version, PDK revision and rule-file hashes with a reproducible command and passing results
for the applicable rules. Exercise each with a known-bad control. Supplement
`ESD.3b` with an explicit butted-PCOMP spacing check and `ESD.10` with a coverage
check for every intended I/O active area, including a missing-marker control. A
reviewable, committed record suffices. CI can repeat it. [Rail-clamp fallback](../io-ring.md#esd-network)

The existing whole-ring PDK run is a disclosure outside the manifest and CI. Its input
contains the RC-triggered clamp and lacks `LVS_IO`. Whether its `f6eeac7` runset
differs from the one at the model pin `c6d73a35` is unverified.
[Item-3 PDK disclosure](../../manifests/evidence/item3.md#the-pdks-own-runset) ·
[Model pin](../../sim/toolchain.json)

**Electrical evidence for reopening.** With its gate grounded, the candidate relies on
drain breakdown triggering the parasitic bipolar transistor into snapback. Amendment 5
item 7 records that snapback is absent from the models. They cannot establish the trigger
voltage or the voltage the GGNMOS holds during discharge. Reopen the device choice when
the candidate has the geometry evidence above and measured pulsed I–V data or a
snapback model validated against such data for the intended device and current range.

## Consequences

- The `VDD`/`DVDD` cross-domain coupling (clamp or diode pair) is still open and
  needs its own record; no cell here draws it.
- Whether the RC trigger turns on fast enough and releases without latching is
  unverified until simulated; the pad-side latch-up and guard-ring rules stay a
  klt gap (#3793).

## Amendment 1 (issue #38): `DVDD`↔`DVSS` clamp sizing from the transient record

Appended; decision items 1–4 above are left as written. Evidence:
`sim/gpio-corners/records/20261027T091449Z/` (`esd_rail`, 15 PVT corners, batch
fleet). The earlier record `20261027T064449Z` (600 µm, peak 10.5–13.5 V against the
6 V budget, 15/15 corners failing) is left untouched.

1. **Sizing.** The clamp `nfet_06v0` is 4800 µm total: 48 × (100 µm, 10 fingers,
   L = 0.8 µm) via `m=48` (the fleet does not bin a single instance wider than about
   100 µm). The trigger inverter's `pfet_06v0` is 10 × (10 µm) via `m=10`, up from
   one 10 µm device. `design/dvdd_pad.*` and `design/dvss_pad.*` carry the same change.
2. **Why the trigger changed too.** Width alone does not meet the budget: in host
   single-corner probes at `ss/125 °C` a 600 µm clamp peaks at 13.4 V, 6000 µm with the original inverter still
   at 7.6 V, because the peak falls at the end of the 10 ns rise, before the gate is
   driven. The inverter `pfet` sets how fast the gate follows `DVDD` into a clamp whose
   gate capacitance grows with its width. The RC time constant (resistor, 40 × 40 µm
   capacitor) is unchanged, so the trigger topology and the design intent of decision
   item 1 stand; only the inverter's drive grew. Rejected: retuning the RC alone
   (the clamp is still carrying the pulse at 110 ns, so it is width-limited as well).
3. **Result (simulated clamp behaviour, not a rating).** Peak `DVDD` under the
   1.33 A / 10 ns-rise pulse is at most 5.39 V (`ss/125 °C`, worst of 15) against
   the 6 V budget, which stays an assumption (the `*_06v0` device class), not a spec row.
   `v_end` (DVDD at 110 ns, still inside the 100 ns plateau) is 3.24–5.04 V.
   **Not evaluated:** release after the pulse and absence of latching; the bench ends at
   130 ns and measures no recovery, so the trigger re-check in the issue's criteria is
   limited to turn-on speed (the peak above). The pad-side latch-up rules stay a klt gap
   (#3793).
4. **Request change.** The `esd_rail` bench's DC leak at `DVDD` went from 1 GΩ to 1 MΩ
   (6 µA at 6 V against 1.33 A): at 1 GΩ the `ss/125 °C` and `sf/125 °C` corners
   failed to converge in the trigger capacitor at 0.5 ns, before the pulse. The first
   attempt is kept under the record's `superseded/`.
5. **Cost.** The two supply-pad cells grow their clamp group from about 70 µm to
   about 170 µm of the 350 µm cell depth (`layout/gen_ring.py`, now drawing each `m=`
   copy and a shared substrate-tap bar to meet the 15 µm tap distance). Normal-operation
   leakage of the wider device is not simulated here.
6. **Still open.** The core `VDD`↔`VSS` clamp (3.3 V devices, 400 µm) and the
   `VDD`/`DVDD` coupling are unchanged and unsimulated; the bench still declares them
   as gaps.

## Amendment 2 (issue #48): core `VDD`↔`VSS` clamp sizing against the DR-0008 budget

Appended; decision items 1–4 and Amendment 1 are left as written. Evidence:
`sim/gpio-corners/records/20261028T182957Z/` (`esd_core_rail`, 15 PVT corners, batch
fleet). The budget is the 4.0 V design assumption accepted in DR-0008.

1. **The captured clamp could not be simulated as drawn.** Item 2's 400 µm as one
   `nf=40` instance does not bin on the fleet (`could not find a valid modelname`, as in
   Amendment 1 item 2). As four 100 µm copies, a host probe (ngspice-42, typical, 25 °C,
   not a record) peaks at 13.7 V under the 1.33 A / 10 ns-rise pulse. No fleet record of
   the 400 µm clamp exists.
2. **Sizing.** The clamp `nfet_03v3` is 5600 µm total: 56 × (100 µm, 10 fingers,
   L = 0.8 µm) via `m=56`. The trigger inverter is `pfet_03v3` 8 × (50 µm, 10 fingers,
   L = 0.28 µm), up from one 5 µm device, and `nfet_03v3` 4 × (70 µm, 14 fingers,
   L = 0.28 µm), up from one 8 µm device. The RC trigger (20 µm-long `pfet` resistor,
   30 × 30 µm `cap_nmos_03v3`) is unchanged, so decision item 2's topology stands.
   `design/core_pad.*`, `design/io_ring.spice` and the layout carry the change.
3. **Why this size.** As in Amendment 1, width alone does not meet the budget; the
   inverter drive matters as much. Where the peak falls depends on temperature. At
   -40 °C it falls at the end of the 10 ns rise, before the gate is driven (`ss`:
   `v_peak` 3.205 V, `v_end` 3.035 V). At 125 °C the largest difference between
   `v_peak` and `v_end` is 0.01124 V, at `ss` (3.88147 V and 3.87023 V).
   The clamp on-resistance on the plateau, Ron(T), sets the 0.12 V margin at
   this corner. The simulation omits self-heating despite about 5 W of clamp
   dissipation for 100 ns. Host probes at `ss`/125 °C (not records) peaked at 4.2 V (4800 µm, inverter
   `pfet` 200 µm and `nfet` 160 µm), 4.4 V (6400 µm, the same inverter) and 3.6 V (6400 µm,
   inverter `pfet` 400 µm and `nfet` 320 µm). The peak is not monotone in clamp width. 5600 µm is
   the largest clamp group the 350 µm cell holds: 64 copies overflow `build_core_pad`'s
   346 µm limit, and the inverter `nfet` was made 14-finger so 56 copies fit.
4. **Result (simulated clamp behaviour, not a rating).** Peak `VDD` under the 1.33 A /
   10 ns-rise pulse reaches 3.88147 V (`ss`/125 °C, worst of 15) against the 4.0 V
   budget, 15/15 corners within it. `v_end` (`VDD` at 110 ns, inside the 100 ns plateau)
   is 2.75–3.87 V. The margin to the budget at the binding corner is 0.12 V, so a budget
   below about 3.9 V would send the clamp back for another resize. **Not evaluated:**
   release after the pulse and absence of latching (the bench ends at 130 ns; #45),
   normal-operation leakage of the wider device, and the `ss`/`ff` spread of the
   5/6 V devices (DR-0002); the pad-side latch-up rules stay a klt gap (#3793).
5. **Request.** The `esd_core_rail` bench carries a 1 MΩ leak at `VDD` and
   `.options itl4=1000 gmin=1e-8 reltol=0.01 abstol=1e-9 rshunt=1e12 cshunt=1e-14`. With
   `gmin=1e-9` the fleet aborted `fs`/125 °C ("timestep too small" in the trigger
   moscap); with `gmin=1e-8` it aborted `sf`/125 °C. Both attempts are kept under the
   record's `superseded/`, with the first submit that the shared fleet refused
   (`batch_concurrency_cap`) and the retries that followed. Convergence aids do not
   change a limit.
6. **Cost.** The core-supply pad cell's clamp group grows to fill the cell: the generator
   draws each `m=` copy, as for the `DVDD` clamp, and `build_core_pad` asserts the rows
   stay under 346 µm of the 350 µm depth. Normal-operation leakage is not simulated.
7. **Cross-domain coupling.** DR-0005 retires the dedicated `VDD`/`DVDD` coupling
   as inapplicable for the shared-substrate topology.

## Amendment 3 (issue #45): `DVDD`↔`DVSS` clamp release after the pulse, rail powered

Appended; decision items 1–4 and Amendments 1–2 are left as written. Evidence:
`sim/gpio-corners/records/20261221T042931Z/` (`esd_rail_release`, 15 PVT corners, batch
fleet: Spot job `klt-sim-a3cdaa4a90d5`, runner klt 0.10.0, ngspice-47). This retires
Amendment 1 item 3's **Not evaluated** for release after the pulse and absence of
latching, for the `DVDD`↔`DVSS` clamp; item 5 says what stays open.

1. **The bench.** `esd_rail_release` (PR #83, unchanged here) drives the same `dvdd_pad`
   cell and the same 1.33 A / 10 ns-rise pulse as `esd_rail`, but with `DVDD` held at its
   nominal 5 V through a 50 Ω series resistance, over a 5 µs window, about ten times
   decision item 1's "order of 0.5 µs" trigger RC design intent; the rows are read at
   4.5 µs. Latching is only defined with a supply present: in the unpowered `esd_rail`
   deck `DVDD` would discharge through the clamp whether or not it stayed on. The series
   resistance and the window are declared bench assumptions (`gen_requests.py`), not spec
   rows.
2. **What counts as released.** The spec states no release criterion, so the request
   carries no limit: no row of this record is a spec row or a pass/fail row in the signoff
   system, and nothing here changes `spec/io-ring.md`. The record assesses each corner
   against three declared bench assumptions (`collect.py`, `REL_*`), read at 4.5 µs:
   - Clamp gate below 0.5 V. The bench uses 10 % of the nominal supply to indicate that
     the gate has returned near ground. At `ff`/125 °C the cutoff exceeds the modeled
     device threshold (0.480368 V), while the measured gate is only 6.765 µV.
   - `DVDD` within 0.05 V (1 %) of the 5 V supply.
   - Rail current below 100 µA (quiescent is about 0.3 µA).

   All three conditions must hold. A clamp held on would pull `DVDD` down and draw
   current near the 100 mA available through the 50 Ω series resistor.
3. **Result (simulated clamp behaviour, not a rating).** 15 of 15 corners released under
   those assumptions. At 4.5 µs the clamp gate is 3.73–8.75 µV (largest at `ss`/125 °C),
   `DVDD` is 4.99997–4.99999 V, and the rail current is 0.249–0.645 µA (largest at
   `ff`/125 °C). The typical, 25 °C point reproduces the PR #83 probe record
   (`20261114T185642Z`) to every printed digit. Two `ff` corners (`-40 °C`, `25 °C`)
   reported ngspice's "Dynamic gmin stepping failed" at the operating point and recovered
   by gmin stepping; `fs`/25 °C recovered the same way without the warning. Every corner
   ran to 5 µs with finite measurements and no error diagnostic.
4. **Peak on the powered rail: context only.** With the rail up, `DVDD` peaks at 8.27 V
   (`sf`/-40 °C) to 9.10 V (`fs`/-40 °C) and the clamp gate at 1.92–3.73 V. Both are
   reported without a limit, per DR-0006: a powered-rail transient is outside the ratified
   clamp duty and no ceiling applies. Nothing here is a verdict on that peak, and this
   deck is not a second opinion on `esd_rail`'s unpowered peak (Amendment 1 item 3).
5. **What this does not show.** (a) Release is evaluated for the `DVDD`↔`DVSS` clamp
   only: the core `VDD`↔`VSS` clamp has no powered deck, so its release stays **Not
   evaluated** (Amendment 2 item 4). (b) A rail current back at its quiescent value is
   evidence that the clamp released, not proof that no parasitic structure latched; the
   pad-side latch-up and guard-ring rules stay a klt gap (#3793), so there is no rule
   check to pair with this measurement. (c) The rows are read at one time: the record
   shows that release had happened by 4.5 µs, not when it happened. (d) **Clarification
   of DR-0002 for the pinned model (2026-12-21).** The process sections share the
   `nfet_06v0_t` card. In `sm141064.ngspice` the card adds `nfet_06v0_vth0` to
   0.67314 V. The offset is 0 V at typical, −0.1298 V at `ff` and +0.1193 V at `ss`.
   Local ngspice-47 replays of the powered deck at 125 °C measured the clamp instance
   threshold (`@m.xrail.xmn_clampio.m0[vth]`) at 4.5 µs as 0.480368 V at `ff` and
   0.722608 V at `ss`. These corners exercise modeled process variation. How well
   they cover the spread in silicon remains unverified.
6. **Provenance.** The models executed are the pinned revision's (`c6d73a35`,
   `sim/toolchain.json`), staged with the job. The envelope's `staged_model_inputs` names
   `sm141064.ngspice` by source digest `6edba54d…` and `sm141064_mim.ngspice` by
   `b7918b5a…`; its `pdk_stamp_comparison` is `match` on the `staged_model_inputs` basis,
   so the worker ran exactly those bytes, and its `runner_model_inputs` digests are those
   of the 2026-10-28 `esd_rail` record. The `client_stamp` beside it is the `SOURCES`
   stamp of the PDK klt located on the submitting host (`f6eeac7`, the runner image's
   revision), not of the staged files. The runner image is newer than that record's (klt
   0.10.0, ngspice-47 against 0.8.0 and ngspice-46). Four earlier submits of the same
   request are kept under the record's `superseded/`: three the fleet refused for
   capacity (`batch_no_capacity`), and one whose 15 corners all died on `missing_include`
   because the client's `PDK_ROOT` made klt resolve the `design.ngspice` include on the
   runner (`run.sh` now removes `PDK_ROOT` from that call).

## Amendment 4 (issue #253): the clamps with the drawn metal included; the core budget is missed

Appended; decision items 1–4 and Amendments 1–3 are left as written. Evidence:
`sim/rail-clamp-routed/records/20261223T073115Z/` (15 PVT corners, batch fleet), with the resistance of
the metal in `layout/gf180_io_ring.gds` (sha256 `5e79317a…`) between the cell edges and
the clamp devices. Amendments 1 and 2 simulated the netlists, whose rails have no resistance.

1. **Layout.** The rails cross every cell as Metal5 stripes and the clamps are fed through wide
   Metal2–4 (`layout/README.md` §Rail resistance has the values). The devices, their sizes and
   their netlists are unchanged.
2. **`DVDD`↔`DVSS`: within budget (simulated clamp behaviour, not a rating).** With the pulse
   entering a `DVDD` pad and leaving the `DVSS` pad one GPIO away, the peak from pad to pad is at
   most 4.77 V and the highest peak between the rails at any cell edge on the way 4.76 V. One `DVDD`
   pad on its own reaches 5.47 V. The budget is 6 V; all three worst cases are at `ss`/125 °C.
3. **Core `VDD`↔`VSS`: budget missed at one corner.** Peak `VDD` on one core-supply pad is
   4.13 V at `ss`/125 °C against the 4.0 V of DR-0008. The other 14 corners are within it; the
   next highest is 3.92 V at `sf/125 °C`. Amendment 2 item 4's 15 of 15 holds for the netlist
   without metal only.
4. **Why more metal does not settle it.** The margin without metal is 0.12 V. At this corner the
   PDK's high metal and via values apply, a third higher again at 125 °C, and the drawn metal
   costs 0.25 V. Host probes at `ss`/125 °C (not records) put the peak at 4.05 V with the
   typical via value instead of the high one, and at 3.99 V with every metal sheet at a tenth of
   its resistance. Neither more cuts nor more metal alone gives a margin.
5. **Open, and not decided here.** The 4.0 V budget stands. Ways to meet it, none evaluated:
   a stronger clamp in the same cell depth (a shorter channel, or fewer tap bars), or a check
   that counts the core-supply pads of the ring in parallel, which the rail resistance between
   them limits. Each needs a decision and a new record.
6. **Not shown.** The limits of the bench are in `sim/rail-clamp-routed/README.md`: no bond
   landing, no contacts or diffusion in the networks, no self-heating, no current-density check.
   Antenna rules are not checked either, and the wide metal raises the antenna ratio of the gates
   tied to `DVSS` and `VSS` up to sevenfold (`manifests/evidence/item11.md` §Limits).

## Amendment 5 (issue #265): core clamp channel at 0.6 µm; the budget is met with the drawn metal

Appended; decision items 1–4 and Amendments 1–4 are left as written. Evidence:
`sim/rail-clamp-routed/records/20261223T101014Z/` (15 PVT corners, batch fleet: Spot job
`klt-sim-6111b2317d8d`, runner klt 0.10.0, ngspice-47), with the metal of
`layout/gf180_io_ring.gds` (sha256 `f0d018ea…`) between the cell edges and the clamp devices, and
`sim/gpio-corners/records/20261223T101227Z/` (`esd_core_rail`, 15 PVT corners, batch fleet). This
answers Amendment 4 item 5 for the core `VDD`↔`VSS` clamp and retires its miss.

1. **Decision.** The core clamp `nfet_03v3` keeps its 5600 µm (56 × 100 µm, 10 fingers, via
   `m=56`) and its channel shortens from 0.8 to 0.6 µm: `L=0.6u` on `MN_clampco` in
   `design/core_pad.sch`. The netlists are regenerated with `klt netlist` and the stream with
   `layout/regen.sh`. The trigger, the clamp width, the rail plan and DR-0008's 4.0 V budget are
   unchanged.
2. **Why the shorter channel.** Amendment 4 item 4 showed that neither more metal nor more cuts
   give back the 0.25 V the drawn metal costs at `ss`/125 °C. At 125 °C the peak falls on the
   plateau, where the clamp's on-resistance sets it (Amendment 2 item 3), and 5600 µm is already
   the widest group the cell holds. The channel shortens that resistance without growing the
   cell. Not taken:
   - **Fewer substrate-tap bars.** The bars keep every NCOMP within the deck's substrate-tap
     distance (`place_clamp_array`), so removing them trades a checked rule for clamp width, and
     width alone was not the lever (Amendment 1 item 2, Amendment 2 item 3).
   - **Counting the ring's core-supply pads in parallel.** That changes what DR-0008 bounds and
     needs wider core rail stripes, which change the ratified rail plan and every cell that
     abuts. It is not needed while one pad meets the budget at all 15 corners.
   - **0.5 µm.** 0.6 µm leaves 0.24 V, and a shorter channel brings the clamp nearer snapback,
     which the models do not cover (item 7).
   The deck's `ESD.pl` minimum of 0.8 µm covers 5/6 V gates under the ESD implant. This clamp is
   a 3.3 V device without that implant, so it does not apply.
3. **Result with the drawn metal (simulated clamp behaviour, not a rating).** Peak `VDD` on one
   core-supply pad is at most 3.757 V (`ss`/125 °C, worst of 15) against the 4.0 V of DR-0008:
   15 of 15 corners within it, none over. The next highest is 3.545 V at `sf`/125 °C. The margin
   at the binding corner is 0.24 V, where 0.8 µm missed by 0.13 V. The `DVDD` rows of the same
   record are unchanged: 4.767 V from pad to pad and 5.475 V for one pad, against 6 V.
4. **Result without metal.** `esd_core_rail`, the netlist alone: peak `VDD` is at most 3.492 V
   (`ss`/125 °C, worst of 15), against 3.881 V at 0.8 µm (Amendment 2 item 4). This record is
   the item-5 evidence for `esd_core_rail_clamp`; the 2026-10-28 record it replaces stays
   untouched.
5. **Cost in metal.** Each clamp row is 8 µm narrower. In `core_pad` the `VSS` way from a rail to
   the clamp rises from 0.032 to 0.040 Ω (0.058 to 0.071 Ω at the PDK's high values) and edge to
   edge from 0.112 to 0.121 Ω. The outer `VSS` strap now overlaps its Metal2 plate by 0.9 µm,
   under the 1 µm `clamp_metal` needs for a Via2 array, so it has no Via2 onto the plates. The
   `VDD` values do not move: 0.029 Ω to the clamp. Both results above include this.
6. **Cost in leakage (local probes, not records).** With the cell powered at 3.63 V and no pulse,
   the current into `VDD` at `ff`/125 °C is 0.306 µA against 0.243 µA at 0.8 µm: local ngspice-47
   operating points on the pinned models, one corner each. The clamp gate sits at 0 V, so this is
   clamp leakage, about 0.06 µA more per cell and 0.25 µA over the ring's four core-supply pads.
   At typical/25 °C it is 0.35 nA at either length. It is not a corner record and sets no limit.
7. **Not evaluated.** Snapback of the clamp is not in the models, and nothing here bounds the
   headroom to it; the shorter channel makes that gap matter more, not less. Release after the
   pulse on a powered core rail stays **Not evaluated** (Amendment 3 item 5). Self-heating,
   current density and the antenna rules stay as in Amendment 4 item 6; the largest ungraded
   antenna ratio on `VSS` moves from 1405 to 1378 (`manifests/evidence/item11.md` §Limits).
   No cell is ESD-rated or qualified.
8. **Physical verification.** For the new stream the nine `klt drc` reports are `clean`, the six
   `klt lvs` compares `match` against the regenerated netlists, and `klt erc` has no finding.
   The same layout against the 0.8 µm netlist fails the compare on `l_um`, so the match is on
   the new length.
9. **Provenance.** The models executed are the pinned revision's (`c6d73a35`, `sim/toolchain.json`),
   staged with each job; the envelopes' `staged_model_inputs` name `sm141064.ngspice` by source
   digest `6edba54d…` and `sm141064_mim.ngspice` by `b7918b5a…`, as in Amendment 3 item 6. The
   client was klt 0.10.0, the same as the runner. The first submit of each request returned; no
   attempt was refused for capacity.

## Amendment 6 (issue #304): core `VDD`↔`VSS` clamp release after the pulse, rail powered

Appended; decision items 1–4 and Amendments 1–5 are left as written. Evidence:
`sim/gpio-corners/records/20261225T114522Z/` (`esd_core_rail_release`, 15 PVT corners, batch
fleet: Spot job `klt-sim-7429421fd966`, runner klt 0.10.0, ngspice-47). This retires the
**Not evaluated** of Amendment 3 item 5(a) and Amendment 5 item 7 for release after the pulse
on a powered core rail.

1. **The bench.** `esd_core_rail_release` drives `core_pad` (clamp channel 0.6 µm,
   Amendment 5) with the same 1.33 A / 10 ns-rise pulse as `esd_core_rail`, but with `VDD`
   held at 3.3 V through a 50 Ω series resistance, over a 5 µs window; the rows are read at
   4.5 µs. `DVDD` stays at 0 V: no device of the cell connects to it. The series resistance and
   the window are declared bench assumptions (`gen_requests.py`), not spec rows. The netlist
   has no drawn metal.
2. **What counts as released.** As in Amendment 3 item 2, the spec states no criterion, the
   request carries no limit and nothing here changes `spec/io-ring.md`. Each corner is assessed
   against the same three rules scaled to 3.3 V (`collect.py`, `CORE_REL_*`): clamp gate below
   0.33 V, `VDD` within 0.033 V (1 %) of 3.3 V, and rail current below 66 µA (the leakage of
   Amendment 5 item 6 is 0.306 µA). All three must hold. A scratch copy of the cell with the
   clamp gate held at 3.3 V, run at typical/25 °C on the host and read by the same code, is
   assessed **not released** (`VDD` 2.26 V, 20.8 mA). It is a check of the bench, not a record.
3. **Outcome per corner (simulated clamp behaviour, not a rating).** 15 of 15 released.

   | Corner | Gate at 4.5 µs (µV) | `VDD` at 4.5 µs (V) | Rail current at 4.5 µs (µA) | Outcome |
   |---|---|---|---|---|
   | typical / −40 °C | 0.114 | 3.29999 | 0.190 | released |
   | typical / 25 °C | 0.132 | 3.29999 | 0.175 | released |
   | typical / 125 °C | 0.172 | 3.29999 | 0.181 | released |
   | `ff` / −40 °C | 0.111 | 3.29999 | 0.202 | released |
   | `ff` / 25 °C | 0.128 | 3.29999 | 0.192 | released |
   | `ff` / 125 °C | 0.336 | 3.29998 | 0.450 | released |
   | `ss` / −40 °C | 0.116 | 3.29999 | 0.174 | released |
   | `ss` / 25 °C | 0.134 | 3.29999 | 0.155 | released |
   | `ss` / 125 °C | 0.166 | 3.29999 | 0.134 | released |
   | `fs` / −40 °C | 0.108 | 3.29999 | 0.186 | released |
   | `fs` / 25 °C | 0.122 | 3.29999 | 0.169 | released |
   | `fs` / 125 °C | 0.148 | 3.29999 | 0.285 | released |
   | `sf` / −40 °C | 0.122 | 3.29999 | 0.195 | released |
   | `sf` / 25 °C | 0.141 | 3.29999 | 0.181 | released |
   | `sf` / 125 °C | 0.274 | 3.29999 | 0.178 | released |

   The currents are at the solver's noise floor (the reading moves with `gmin` in a host probe),
   so they show a released clamp and are not a leakage measurement.
4. **Peak on the powered rail: context only, and high.** With the rail up, `VDD` peaks at
   7.60 V (`ff`/−40 °C) to 8.10 V (`ss`/125 °C) and the clamp gate at 1.11–1.63 V. The
   unpowered netlist peaks at no more than 3.49 V (Amendment 5 item 4). Both rows are reported
   without a limit: the spec has no powered-state stress row, DR-0008's 4.0 V budget is read
   on the unpowered deck, and DR-0006 ruled on the `DVDD` rail. This is not a pass. The powered
   peak is far above the 3.3 V class of the devices on this rail, and no record here says what
   they tolerate. Why the clamp turns on less from a powered start was not instrumented.
5. **What this does not show.** (a) A current back at its quiescent level is evidence that the
   clamp released, not proof that no parasitic structure latched (#3793). (b) The rows are read
   at one time: release had happened by 4.5 µs, not when it happened. (c) Snapback is not in
   the models. (d) The drawn metal is not in this netlist. No cell is ESD-rated or qualified.
6. **Provenance.** The staged models are the pinned revision's (`c6d73a35`): the envelope names
   `sm141064.ngspice` by source digest `6edba54d…` and `sm141064_mim.ngspice` by `b7918b5a…`;
   `pdk_stamp_comparison` is `match`. ngspice reported `nonconvergence` warnings at
   typical/−40 °C and `ss`/125 °C and recovered by homotopy; all 15 corners ran with finite
   measurements. The record's `superseded/` keeps nine earlier attempts: one cut off by the
   submitting session's time limit, one launch refused for unreadable instance credentials and
   seven refused for fleet capacity (`batch_no_capacity`).

## Note (issue #307): klt deck coverage has moved since the text above

Context says the gf180mcu deck has no ESD-implant rules and no 5/6 V latch-up tap rules, and
Amendment 3 item 5 says the pad-side latch-up and guard-ring rules stay a klt gap. Those
statements are kept as written. klayout-tools#3792 and #3793 are now closed, and the committed
DRC report `manifests/evidence/item3/io_ring.json` (klt 0.8.0, `clean`) shows:

- **Checked and passed:** `ESD.1`, `ESD.2`, `ESD.4b`, `ESD.5a`, `ESD.5b`, `ESD.8`, and the 5/6 V
  tap distance (`comp.tap_distance.*.mv.1`, 15 µm in the deck).
- **In the deck, not applicable:** the `GR.2` guard-ring marker separations. The layout has no
  `GUARD_RING_MK` shape, so no guard-ring rule has passed.
- **Still unmodeled:** `ESD.3a`, `ESD.3b`, `ESD.4a`, `ESD.6`, `ESD.7`, `ESD.9`, `ESD.10`,
  `ESD.pl`, `GR.1`, `GR.3`, `GR.4`, `GR.6`, `GR.11`.

The rejection of GGNMOS under Alternatives considered rested on the deck being unable to check
the ESD implant rules. That now holds only in part: the six `ESD.*` rules checked above are
geometric, and `ESD.3a`, `ESD.3b`, `ESD.4a`, `ESD.6`, `ESD.7` and `ESD.pl` (with `ESD.9` and
`ESD.10`) remain unmodeled. The remainder keeps the ground standing as far as klt goes:
`ESD.3a`, `ESD.3b`, `ESD.4a`, `ESD.6`, `ESD.7` and `ESD.pl` are the rules that place the implant
against diffusion and gate and set the gate length, which a GGNMOS depends on. The open PDK's own
runset (`rule_decks/esd.rb`) does carry them. Whether that makes GGNMOS "checkable" is not
decided here; the alternative is not re-evaluated, and #326 tracks it.

`spec/io-ring.md` §klt coverage has the full table. This note does not change the clamp device
choice, and a clean deck run is still not evidence of latch-up immunity or of ESD robustness. The
same change marks the 5/6 V tap-spacing row of `spec/io-ring.md` `pending: #322`, because its
20 µm is above the PDK's 15 µm maximum. No target or fallback value is edited.
