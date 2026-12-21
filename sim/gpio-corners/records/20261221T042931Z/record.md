# rail clamps (the supply-pad cells) across the DR-0002 PVT set, simulated clamp behaviour

Pre-silicon simulation of the drawn cell across the DR-0002 PVT set. Results are measurements, not ratings: no cell is ESD-rated or qualified, and the ESD rows below are simulated clamp behaviour only.

- date (UTC): 20261221T042931Z
- open_pdks revision (pinned, sim/toolchain.json): `c6d73a35f524070e85faff4a6a9eef49553ebc2b`, variant `gf180mcuD`
- ngspice on the submitting host: `ngspice-47` (the fleet's own is per request below)
- klt client: `klt 0.10.0`; backend: batch (one `klt sim` request at a time)
- repo commit: `e8b50d783447f0fe5d54a32fde597be2d8df8778`; DUT: `design/dvdd_pad.spice`
- models staged with each job (`stage_model_inputs`): the pinned revision's sm141064.ngspice, read from `/tmp/issue45-pdk/volare/gf180mcu/versions/c6d73a35f524070e85faff4a6a9eef49553ebc2b/gf180mcuD/libs.tech/ngspice` (sha256 `6edba54d23b38a2c60f8ffdbaa3eb75a7568c615e4820808969bd1121b77b1aa`)

## Known limitation (quoted from spec/io-ring.md, section PVT corners; DR-0002)

> **Known limitation, measured.** In the model file, every top-level process
> section (`typical`, `ff`, `ss`, `fs`, `sf`) loads the *typical* sections
> `nfet_06v0_t`, `pfet_06v0_t`, `nfet_06v0_nvt_t` for the 5/6 V devices; only the
> 3.3 V FETs have skewed sections. So a process corner moves the core devices
> but **not the 5 V devices that carry the ring's I/O path**. `klt pdk corners`
> also reports `fs` and `sf` as incomplete (MOS skewed, other families left at
> typical). The recorded results must say so, and thick-oxide process spread is
> covered only by supply, temperature and an explicit margin, not by a corner.
> Reference points: the foundry Liberty set spans `ff_n40C_5v50`, `ff_125C_5v50`,
> `ss_125C_4v50`, `tt_025C_5v00` `[LIB]`.

**2026-12-21 clarification (DR-0003 Amendment 3).** In the pinned `sm141064.ngspice` (`c6d73a35`), the process sections share the 6 V clamp model card `nfet_06v0_t` and supply different parameter values. For example, `nfet_06v0_vth0` adds 0 V (typical), −0.1298 V (`ff`) or +0.1193 V (`ss`) to the card’s 0.67314 V base threshold parameter. The simulations exercise this modeled variation. Its coverage of silicon spread remains unverified. The `fs` and `sf` corners use typical passives.

## Grid

Process (typical, ff, ss, fs, sf) x -40/25/125 C = 15 corners per request. The `esd_*` requests are single-instance decks with one point per corner. Diode, resistor and MOS-capacitor sections follow typical/ff/ss; fs and sf use typical passives.

## Per-row verdict

A row passes only if every point of the grid is within its target. The binding point is the one with the least margin (or the extreme value for report-only rows).

| Row | Parameter | Target | Worst | Binding corner | Binding supply | Meets target | Failing points | Request |
|---|---|---|---|---|---|---|---|---|
| esd_rail_release_irail | supply current into DVDD at the end of the window (clamp + trigger; a latched clamp would hold this high) | report only | 0.0006452 mA | `ff/novdd/125C` | - | n/a | 0/15 | esd_rail_release |
| esd_rail_release_dvdd | DVDD at the end of the window, rail powered (recovered = back to the supply less the series-R drop) | report only | 5 V | `typical/novdd/-40C` | - | n/a | 0/15 | esd_rail_release |
| esd_rail_release_gate_peak | peak rail clamp gate with the rail powered (how hard the RC trigger drives it from a powered start) | report only | 3.735 V | `sf/novdd/125C` | - | n/a | 0/15 | esd_rail_release |
| esd_rail_release_gate | rail clamp gate at the end of the window, rail powered (released = back to 0 V) | report only | 8.748e-06 V | `ss/novdd/125C` | - | n/a | 0/15 | esd_rail_release |
| esd_rail_release_peak | peak DVDD under the same pulse with the rail powered (context for the release rows; NOT esd_rail's 6 V budget row) | report only | 9.102 V | `fs/novdd/-40C` | - | n/a | 0/15 | esd_rail_release |

## Release assessment (`esd_rail_release`)

**Declared bench assumptions, not spec rows, and not request limits**: the request carries none, so `klt` grades nothing here, and this is a simulated release assessment, not a ratified limit. The spec states no release criterion; these three numbers say what "released" means so that each corner gets an outcome instead of a bare number. A clamp held on after the pulse presents its on-resistance (ohms) to a 5 V / 50 ohm supply: `DVDD` collapses toward 0 V, the supply current sits near the 100 mA the series resistor allows, and its gate is not back at 0 V. The released state is microvolts, microamps and a rail within microvolts of the supply, so the choice of these numbers is not load-bearing (`collect.py`, `REL_*`).

- clamp gate `v_gate_rel` < 0.5 V (10 % of the nominal supply). This bench convention checks that the gate has returned near ground. Release also requires rail recovery and low current.
- `DVDD` `v_dvdd_rel` within 0.05 V (1 %) of the 5 V supply
- rail current `i_rail_rel` under 100 uA (quiescent is about 0.3 uA)

| Corner | Gate (V) | DVDD (V) | Rail current (A) | Released |
|---|---|---|---|---|
| `ff/novdd/-40C` | 3.73e-06 | 4.99999 | 2.882e-07 | yes |
| `ff/novdd/125C` | 6.765e-06 | 4.99997 | 6.452e-07 | yes |
| `ff/novdd/25C` | 4.823e-06 | 4.99999 | 2.847e-07 | yes |
| `fs/novdd/-40C` | 3.828e-06 | 4.99999 | 2.816e-07 | yes |
| `fs/novdd/125C` | 6.912e-06 | 4.99998 | 4.486e-07 | yes |
| `fs/novdd/25C` | 4.963e-06 | 4.99999 | 2.694e-07 | yes |
| `sf/novdd/-40C` | 4.521e-06 | 4.99999 | 2.862e-07 | yes |
| `sf/novdd/125C` | 8.426e-06 | 4.99999 | 2.736e-07 | yes |
| `sf/novdd/25C` | 5.939e-06 | 4.99999 | 2.794e-07 | yes |
| `ss/novdd/-40C` | 4.689e-06 | 4.99999 | 2.758e-07 | yes |
| `ss/novdd/125C` | 8.748e-06 | 4.99999 | 2.487e-07 | yes |
| `ss/novdd/25C` | 6.174e-06 | 4.99999 | 2.615e-07 | yes |
| `typical/novdd/-40C` | 4.117e-06 | 4.99999 | 2.843e-07 | yes |
| `typical/novdd/125C` | 7.529e-06 | 4.99999 | 2.928e-07 | yes |
| `typical/novdd/25C` | 5.368e-06 | 4.99999 | 2.747e-07 | yes |

**15 of 15 corners released** under these assumptions, read at `gen_requests.py`'s `T_REL_MEAS`. Simulated clamp behaviour: a rail current back at its quiescent value is evidence that the clamp released, not proof that no parasitic structure latched (see the latch-up note below).

## Reading the rows

- **Input thresholds.** VIL/VIH use the receiver convention: Vt- >= 0.3*`DVDD` and Vt+ <= 0.7*`DVDD`, read from a slow PAD ramp up then down at the point where `Y` crosses `VDD`/2. The spec text does not state a convention; the raw Vt+/Vt- are in results.tsv.
- **Pull resistance** is a nominal-point row: the `*_nominal` requests (typical, 25 C, nominal `DVDD`) carry the 25-100 kohm limit; the full-grid `pullup_*`/`pulldown_*` requests are report-only context.
- **ESD pad clamps.** The cell is unpowered (every rail at 0 V) and a current source forces 1.33 A (2 kV / 1.5 kohm, the HBM arithmetic of design/README.md) into PAD towards `DVDD` (`diode_pd2nw_06v0`) and out of PAD from `DVSS` (`diode_nd2ps_06v0`). The spec states no forward-drop number; the 3.0 V budget is the assumption recorded in design/README.md (half the 6.0 V device class) and is not a spec row. Turn-on voltage at 1 mA is reported (`vf_*_1ma`, results.tsv), without a limit.
- **Core rail clamp: NOT MEASURED in this record.** The request list of this run has no `esd_core_rail` deck, so the core `VDD`-`VSS` clamp (`design/core_pad.spice`) has no simulated row here and no core-rail peak is reported or implied; the record that carries `esd_core_rail` is the one that measures it.
- **No cross-domain structure simulated.** The `VDD`/`DVDD` coupling is the subject of DR-0005: no dedicated cross-domain structure is drawn, so nothing is simulated for it here.
- **ESD rail clamp release, rail powered (`esd_rail_release`).** The same pad cell and the same 1.33 A / 10 ns-rise pulse as `esd_rail`, but `DVDD` is held at its nominal 5 V through a 50 ohm series resistance and the window runs to 5 us, about ten times DR-0003 decision item 1's "order of 0.5 us" trigger RC design intent, with the rows read at 4.5 us. This is the gap DR-0003 Amendment 1 item 3 recorded as **Not evaluated** (release after the pulse and absence of latching) until DR-0003 Amendment 3. **Every row of this request is report-only and carries no limit**: the spec states no release criterion, and `esd_rail`'s 6 V budget is an assumption about the *unpowered* deck, so reusing it here would be inventing a limit. The two decks start from different quiescent states and answer different questions - this one is not a second opinion on `esd_rail`'s peak. The series resistance and the window length are declared bench assumptions (`gen_requests.py`), not spec rows. The current row is the whole rail's current (clamp plus trigger), not the clamp FET's drain current. Simulated clamp behaviour only: nothing here is an ESD rating.

## Open questions for a decision record

These are questions this bench raises and cannot answer. None is a limit, none is written into `spec/`, and nothing below was relaxed to make a row pass.

- **What counts as release?** `spec/io-ring.md` gives no criterion for the rail clamp after the pulse: no gate-voltage ceiling, no recovery tolerance on `DVDD`, no quiescent-current ceiling, and no time by which any of them must hold. The `esd_rail_release_*` rows therefore carry no spec target; the release assessment above applies three declared bench assumptions to give each corner an outcome, and is a simulated release assessment, not a ratified limit. Turning the rows into pass/fail spec rows needs a decision record to state the three numbers and the time - that is not this bench's call.
- **Is a transient on a POWERED rail in the clamp's duty at all, and under what budget?** DR-0006 (`spec/decisions/0006-powered-rail-transient-duty.md`, ratified) is the record for this question: a powered-rail transient is outside the ratified clamp duty (the spec's only stress rows, HBM and CDM, are unpowered handling events) and no ceiling applies until the operator ratifies a powered-state stress row and sources a number. `esd_rail_release_peak` is reported without a limit and is not a pass or a failure.
- **Latch-up is not fully covered by this bench.** A quiescent rail current back at its pre-pulse value is evidence the clamp released, not proof that no parasitic structure latched: the pad-side latch-up and guard-ring rules remain a klt deck gap (klayout-tools#3793, DR-0003 Amendment 1 item 3), so there is no rule check to pair with this measurement.

## Requests

| Request | Status | Job | Runner klt | ngspice |
|---|---|---|---|---|
| `esd_rail_release` | pass | `klt-sim-a3cdaa4a90d5` | `0.10.0` | `47` |
