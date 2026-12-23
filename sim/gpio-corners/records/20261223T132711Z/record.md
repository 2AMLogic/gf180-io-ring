# gpio cell (design/gpio.spice) versus the ratified GPIO electrical targets

Pre-silicon simulation of the drawn cell across the DR-0002 PVT set. Results are measurements, not ratings: no cell is ESD-rated or qualified, and the ESD rows below are simulated clamp behaviour only.

- date (UTC): 20261223T132711Z
- open_pdks revision (pinned, sim/toolchain.json): `c6d73a35f524070e85faff4a6a9eef49553ebc2b`, variant `gf180mcuD`
- ngspice on the submitting host: `ngspice-47` (the fleet's own is per request below)
- klt client: `klt 0.10.0`; backend: batch (one `klt sim` request at a time)
- repo commit: `1dc6a9475309f9022bbb4ecc4577237750f12e39`; DUT: `design/gpio.spice`, `design/dvdd_pad.spice`, `design/core_pad.spice`
- models staged with each job (`stage_model_inputs`): read from `/tmp/issue45-pdk/volare/gf180mcu/versions/c6d73a35f524070e85faff4a6a9eef49553ebc2b/gf180mcuD/libs.tech/ngspice/sm141064.ngspice` (sha256 `6edba54d23b38a2c60f8ffdbaa3eb75a7568c615e4820808969bd1121b77b1aa`), the same in all 22 requests of this record; source path from each saved request's `models.lib`, digest from its envelope's `staged_model_inputs` library entry (`source_sha256`)

## Known limitation (quoted from spec/io-ring.md, section PVT corners; DR-0002)

> **Known limitation, measured.** The five MOS process sections in the pinned
> gf180mcuD model set corner-specific parameters before loading the shared
> 5/6 V FET cards. The five-process sweeps therefore exercise modeled variation
> on the 5 V I/O path as well as on the 3.3 V path. At `fs` and `sf` the MOS
> devices skew while the benches use typical passive sections. How well the
> modeled thick-oxide spread covers silicon remains unverified. Record this
> limitation and retain the explicit thick-oxide margin (DR-0002 Amendment 1).

**2026-12-21 clarification (DR-0003 Amendment 3).** In the pinned `sm141064.ngspice` (`c6d73a35`), the process sections share the 6 V clamp model card `nfet_06v0_t` and supply different parameter values. For example, `nfet_06v0_vth0` adds 0 V (typical), −0.1298 V (`ff`) or +0.1193 V (`ss`) to the card’s 0.67314 V base threshold parameter. The simulations exercise this modeled variation. Its coverage of silicon spread remains unverified. The `fs` and `sf` corners use typical passives.

## Grid

Process (typical, ff, ss, fs, sf) x -40/25/125 C = 15 corners per request. `DVDD` nominal -10 % / nominal / +10 % (4.5/5/5.5 V in 5 V mode, 2.97/3.3/3.63 V in 3.3 V mode) crossed with core `VDD` 2.97/3.3/3.63 V gives nine GPIO instances per supply-sweep netlist (135 points per row). The `*_nominal` requests each use one corner (typical, 25 C) and one GPIO instance at nominal `DVDD` and `VDD` 3.3 V. The `esd_pad` deck uses four unpowered GPIO instances, one per combination of current direction and magnitude (1.33 A or 1 mA). Each measurement has one point per corner. The rail-clamp requests are single-instance decks with one point per corner. Pins not named by a deck are 0; core-side inputs swing 0..`VDD`. Diode, resistor and MOS-capacitor sections follow typical/ff/ss; fs and sf use typical passives.

## Per-row verdict

A row passes only if every point of the grid is within its target. The binding point is the one with the least margin (or the extreme value for report-only rows).

| Row | Parameter | Target | Worst | Binding corner | Binding supply | Meets target | Failing points | Request |
|---|---|---|---|---|---|---|---|---|
| cap_3v3 | PAD capacitance, input mode, 1 MHz | <= 3 pF | 0.635 pF | `ss/novdd/125C` | DVDD 2.97 V, VDD 2.97 V | yes | 0/135 | cap_3v3 |
| cap_5v | PAD capacitance, input mode, 1 MHz | <= 3 pF | 0.5894 pF | `ss/novdd/125C` | DVDD 4.5 V, VDD 2.97 V | yes | 0/135 | cap_5v |
| fall_3v3 | fall 90-10 % into 15 pF | <= 8 ns | 6.225 ns | `ss/novdd/125C` | DVDD 2.97 V, VDD 2.97 V | yes | 0/135 | edges_3v3 |
| rise_3v3 | rise 10-90 % into 15 pF | <= 8 ns | 6.571 ns | `ss/novdd/125C` | DVDD 2.97 V, VDD 3.3 V | yes | 0/135 | edges_3v3 |
| fall_5v | fall 90-10 % into 15 pF | <= 5 ns | 4.437 ns | `ss/novdd/125C` | DVDD 4.5 V, VDD 2.97 V | yes | 0/135 | edges_5v |
| rise_5v | rise 10-90 % into 15 pF | <= 5 ns | 4.203 ns | `ss/novdd/125C` | DVDD 4.5 V, VDD 2.97 V | yes | 0/135 | edges_5v |
| esd_core_rail | core VDD-VSS rail clamp, peak VDD under a 1.33 A / 10 ns-rise pulse | <= 4 V | 3.492 V | `ss/novdd/125C` | - | yes | 0/15 | esd_core_rail |
| esd_pad_dn | pad clamp from DVSS, forward drop at the 1.33 A stress current | <= 3 V | 1.261 V | `ss/novdd/-40C` | - | yes | 0/15 | esd_pad |
| esd_pad_up | pad clamp to DVDD, forward drop at the 1.33 A stress current | <= 3 V | 1.141 V | `ss/novdd/-40C` | - | yes | 0/15 | esd_pad |
| esd_rail | DVDD-DVSS rail clamp, peak DVDD under a 1.33 A / 10 ns-rise pulse | <= 6 V | 5.388 V | `ss/novdd/125C` | - | yes | 0/15 | esd_rail |
| esd_rail_release_irail | supply current into DVDD at the end of the window (clamp + trigger; a latched clamp would hold this high) | report only | 0.0006452 mA | `ff/novdd/125C` | - | n/a | 0/15 | esd_rail_release |
| esd_rail_release_dvdd | DVDD at the end of the window, rail powered (recovered = back to the supply less the series-R drop) | report only | 5 V | `typical/novdd/-40C` | - | n/a | 0/15 | esd_rail_release |
| esd_rail_release_gate_peak | peak rail clamp gate with the rail powered (how hard the RC trigger drives it from a powered start) | report only | 3.735 V | `sf/novdd/125C` | - | n/a | 0/15 | esd_rail_release |
| esd_rail_release_gate | rail clamp gate at the end of the window, rail powered (released = back to 0 V) | report only | 8.748e-06 V | `ss/novdd/125C` | - | n/a | 0/15 | esd_rail_release |
| esd_rail_release_peak | peak DVDD under the same pulse with the rail powered (context for the release rows; NOT esd_rail's 6 V budget row) | report only | 9.102 V | `fs/novdd/-40C` | - | n/a | 0/15 | esd_rail_release |
| pulldown_3v3 | pull-down equivalent R, PAD at DVDD/2 | report only | 84.28 kohm | `ss/novdd/125C` | DVDD 2.97 V, VDD 2.97 V | n/a | 0/135 | pulldown_3v3 |
| pulldown_3v3_nominal | pull-down equivalent R, PAD at DVDD/2 | >= 25 kohm and <= 100 kohm | 43 kohm | `typical/novdd/25C` | DVDD 3.3 V, VDD 3.3 V | yes | 0/1 | pulldown_3v3_nominal |
| pulldown_5v | pull-down equivalent R, PAD at DVDD/2 | report only | 54.48 kohm | `ss/novdd/125C` | DVDD 4.5 V, VDD 2.97 V | n/a | 0/135 | pulldown_5v |
| pulldown_5v_nominal | pull-down equivalent R, PAD at DVDD/2 | >= 25 kohm and <= 100 kohm | 28.92 kohm | `typical/novdd/25C` | DVDD 5.0 V, VDD 3.3 V | yes | 0/1 | pulldown_5v_nominal |
| pullup_3v3 | pull-up equivalent R, PAD at DVDD/2 | report only | 103.1 kohm | `ss/novdd/125C` | DVDD 2.97 V, VDD 2.97 V | n/a | 0/135 | pullup_3v3 |
| pullup_3v3_nominal | pull-up equivalent R, PAD at DVDD/2 | >= 25 kohm and <= 100 kohm | 55.34 kohm | `typical/novdd/25C` | DVDD 3.3 V, VDD 3.3 V | yes | 0/1 | pullup_3v3_nominal |
| pullup_5v | pull-up equivalent R, PAD at DVDD/2 | report only | 60.02 kohm | `ss/novdd/125C` | DVDD 4.5 V, VDD 2.97 V | n/a | 0/135 | pullup_5v |
| pullup_5v_nominal | pull-up equivalent R, PAD at DVDD/2 | >= 25 kohm and <= 100 kohm | 34.78 kohm | `typical/novdd/25C` | DVDD 5.0 V, VDD 3.3 V | yes | 0/1 | pullup_5v_nominal |
| voh_3v3 | VOH drop, DVDD - VOH, at the spec load | <= 0.4 V | 0.2517 V | `ss/novdd/125C` | DVDD 2.97 V, VDD 2.97 V | yes | 0/135 | voh_3v3 |
| voh_5v | VOH drop, DVDD - VOH, at the spec load | <= 0.5 V | 0.3294 V | `ss/novdd/125C` | DVDD 4.5 V, VDD 2.97 V | yes | 0/135 | voh_5v |
| vol_3v3 | VOL at the spec load | <= 0.4 V | 0.1956 V | `ss/novdd/125C` | DVDD 2.97 V, VDD 2.97 V | yes | 0/135 | vol_3v3 |
| vol_5v | VOL at the spec load | <= 0.4 V | 0.2793 V | `ss/novdd/125C` | DVDD 4.5 V, VDD 2.97 V | yes | 0/135 | vol_5v |
| hyst_3v3 | hysteresis Vt+ - Vt- | >= 0.25 V | 0.4512 V | `ff/novdd/125C` | DVDD 2.97 V, VDD 2.97 V | yes | 0/135 | xfer_3v3 |
| vil_3v3 | VIL as lower trip Vt- (reads low up to the limit) | >= 0.891 V | 1.024 V | `fs/novdd/-40C` | DVDD 2.97 V, VDD 3.63 V | yes | 0/135 | xfer_3v3 |
| vih_3v3 | VIH as upper trip Vt+ (reads high from the limit) | <= 2.079 V | 1.764 V | `sf/novdd/-40C` | DVDD 2.97 V, VDD 3.63 V | yes | 0/135 | xfer_3v3 |
| hyst_5v | hysteresis Vt+ - Vt- | >= 0.4 V | 0.5847 V | `ff/novdd/125C` | DVDD 4.5 V, VDD 3.63 V | yes | 0/135 | xfer_5v |
| vil_5v | VIL as lower trip Vt- (reads low up to the limit) | >= 1.35 V | 1.615 V | `fs/novdd/125C` | DVDD 4.5 V, VDD 2.97 V | yes | 0/135 | xfer_5v |
| vih_5v | VIH as upper trip Vt+ (reads high from the limit) | <= 3.15 V | 2.547 V | `sf/novdd/-40C` | DVDD 4.5 V, VDD 2.97 V | yes | 0/135 | xfer_5v |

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
- **ESD rail clamp (simulated transient).** The `DVDD` pad cell (RC-triggered `nfet_06v0`, DR-0003 as amended; 48 x 100 um via `m=48`, trigger-inverter `pfet` 10 x 10 um via `m=10`, since one wider instance does not bin on the fleet) is unpowered; a 1.33 A / 10 ns-rise pulse is forced into `DVDD`. The 6 V peak limit is the `*_06v0` device class, an assumption and not a spec row. Simulated clamp behaviour only: nothing here is an ESD rating.
- **ESD core rail clamp (simulated transient).** The core-supply pad cell (RC-triggered `nfet_03v3`, DR-0003 as amended twice; 56 x 100 um via `m=56`, trigger inverter `pfet` 8 x 50 um and `nfet` 4 x 70 um) is unpowered; the same 1.33 A / 10 ns-rise pulse is forced into `VDD`. The 4.0 V peak limit is the DR-0008 budget: an assumption and not a spec row. Simulated clamp behaviour only: nothing here is an ESD rating.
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
| `vol_5v` | pass | `klt-sim-5f2d2aabcff5` | `0.10.0` | `47` |
| `vol_3v3` | pass | `klt-sim-4cfdfa3bbf2f` | `0.10.0` | `47` |
| `voh_5v` | pass | `klt-sim-cbee94dbab30` | `0.10.0` | `47` |
| `voh_3v3` | pass | `klt-sim-f7cedae025db` | `0.10.0` | `47` |
| `edges_5v` | pass | `klt-sim-fd52faadd20c` | `0.10.0` | `47` |
| `edges_3v3` | pass | `klt-sim-5bb00f69cbed` | `0.10.0` | `47` |
| `xfer_5v` | pass | `klt-sim-b9934a1fabc0` | `0.10.0` | `47` |
| `xfer_3v3` | pass | `klt-sim-f1d4d5f03f1d` | `0.10.0` | `47` |
| `pullup_5v` | pass | `klt-sim-d4c229d97f9d` | `0.10.0` | `47` |
| `pullup_3v3` | pass | `klt-sim-e74b043410f9` | `0.10.0` | `47` |
| `pulldown_5v` | pass | `klt-sim-11a5b508fa95` | `0.10.0` | `47` |
| `pulldown_3v3` | pass | `klt-sim-dc0f04161b94` | `0.10.0` | `47` |
| `cap_5v` | pass | `klt-sim-d34923d174cb` | `0.10.0` | `47` |
| `cap_3v3` | pass | `klt-sim-c2899712b613` | `0.10.0` | `47` |
| `esd_pad` | pass | `klt-sim-2dd4239342e6` | `0.10.0` | `47` |
| `esd_rail` | pass | `klt-sim-b8edd216721f` | `0.10.0` | `47` |
| `esd_core_rail` | pass | `klt-sim-46a68de4465c` | `0.10.0` | `47` |
| `esd_rail_release` | pass | `klt-sim-70ce5e7a4a2b` | `0.10.0` | `47` |
| `pullup_5v_nominal` | pass | `klt-sim-9273fa8c0fa1` | `0.10.0` | `47` |
| `pullup_3v3_nominal` | pass | `klt-sim-906aa763130b` | `0.10.0` | `47` |
| `pulldown_5v_nominal` | pass | `klt-sim-b227e0ff98f8` | `0.10.0` | `47` |
| `pulldown_3v3_nominal` | pass | `klt-sim-6fb4f522b454` | `0.10.0` | `47` |
