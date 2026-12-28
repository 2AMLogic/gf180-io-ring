# rail clamps (the supply-pad cells) across the DR-0002 PVT set, simulated clamp behaviour

Pre-silicon simulation of the drawn cell across the DR-0002 PVT set. Results are measurements, not ratings: no cell is ESD-rated or qualified, and the ESD rows below are simulated clamp behaviour only.

- date (UTC): 20261225T114522Z
- open_pdks revision (pinned, sim/toolchain.json): `c6d73a35f524070e85faff4a6a9eef49553ebc2b`, variant `gf180mcuD`
- ngspice on the submitting host: `ngspice-47` (the fleet's own is per request below)
- klt client: `klt 0.10.0`; backend: batch (one `klt sim` request at a time)
- repo commit: `660318bb21f579ccc6476037e1ddd44b84e5ddb1`; DUT: `design/core_pad.spice`
- models staged with each job (`stage_model_inputs`): read from `/home/ubuntu/.cache/loom/session-scratch/80308d10-631a-4ec8-9aee-a237e7efc6c7/pdk-304/volare/gf180mcu/versions/c6d73a35f524070e85faff4a6a9eef49553ebc2b/gf180mcuD/libs.tech/ngspice/sm141064.ngspice` (sha256 `6edba54d23b38a2c60f8ffdbaa3eb75a7568c615e4820808969bd1121b77b1aa`), the same in all 1 request of this record; source path from each saved request's `models.lib`, digest from its envelope's `staged_model_inputs` library entry (`source_sha256`)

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

Process (typical, ff, ss, fs, sf) x -40/25/125 C = 15 corners per request. The `esd_*` requests are single-instance decks with one point per corner. Diode, resistor and MOS-capacitor sections follow typical/ff/ss; fs and sf use typical passives.

## Per-row verdict

A row passes only if every point of the grid is within its target. The binding point is the one with the least margin (or the extreme value for report-only rows).

| Row | Parameter | Target | Worst | Binding corner | Binding supply | Meets target | Failing points | Request |
|---|---|---|---|---|---|---|---|---|
| esd_core_rail_release_irail | supply current into VDD at the end of the window (clamp + trigger; a latched clamp would hold this high) | report only | 0.0004496 mA | `ff/novdd/125C` | - | n/a | 0/15 | esd_core_rail_release |
| esd_core_rail_release_gate_peak | peak core rail clamp gate with the rail powered (how hard the RC trigger drives it from a powered start) | report only | 1.629 V | `sf/novdd/125C` | - | n/a | 0/15 | esd_core_rail_release |
| esd_core_rail_release_gate | core rail clamp gate at the end of the window, rail powered (released = back to 0 V) | report only | 3.363e-07 V | `ff/novdd/125C` | - | n/a | 0/15 | esd_core_rail_release |
| esd_core_rail_release_peak | peak VDD under the same pulse with the rail powered (context for the release rows; NOT esd_core_rail's 4.0 V budget row) | report only | 8.096 V | `ss/novdd/125C` | - | n/a | 0/15 | esd_core_rail_release |
| esd_core_rail_release_vdd | VDD at the end of the window, rail powered (recovered = back to the supply less the series-R drop) | report only | 3.3 V | `typical/novdd/-40C` | - | n/a | 0/15 | esd_core_rail_release |

## Release assessment (`esd_core_rail_release`)

**Declared bench assumptions, not spec rows, and not request limits**: the request carries none, so `klt` grades nothing here, and this is a simulated release assessment, not a ratified limit. The spec states no release criterion; these three numbers say what "released" means so that each corner gets an outcome instead of a bare number. A clamp held on after the pulse presents its on-resistance (ohms) to a 3.3 V / 50 ohm supply: `VDD` collapses toward 0 V, the supply current sits near the 66 mA the series resistor allows, and its gate is not back at 0 V. These are the `DVDD` deck's rules scaled to 3.3 V (`collect.py`, `CORE_REL_*`).

- clamp gate `v_gate_rel` < 0.33 V (10 % of the nominal supply). This bench convention checks that the gate has returned near ground. Release also requires rail recovery and low current.
- `VDD` `v_vdd_rel` within 0.033 V (1 %) of the 3.3 V supply
- rail current `i_rail_rel` under 66 uA (DR-0003 Amendment 5 item 6 records 0.306 uA of clamp leakage at ff/125 C/3.63 V; readings below about 1 uA here are at the solver's noise floor)

| Corner | Gate (V) | VDD (V) | Rail current (A) | Released |
|---|---|---|---|---|
| `ff/novdd/-40C` | 1.105e-07 | 3.29999 | 2.018e-07 | yes |
| `ff/novdd/125C` | 3.363e-07 | 3.29998 | 4.496e-07 | yes |
| `ff/novdd/25C` | 1.283e-07 | 3.29999 | 1.921e-07 | yes |
| `fs/novdd/-40C` | 1.076e-07 | 3.29999 | 1.857e-07 | yes |
| `fs/novdd/125C` | 1.481e-07 | 3.29999 | 2.853e-07 | yes |
| `fs/novdd/25C` | 1.22e-07 | 3.29999 | 1.691e-07 | yes |
| `sf/novdd/-40C` | 1.216e-07 | 3.29999 | 1.949e-07 | yes |
| `sf/novdd/125C` | 2.742e-07 | 3.29999 | 1.782e-07 | yes |
| `sf/novdd/25C` | 1.412e-07 | 3.29999 | 1.81e-07 | yes |
| `ss/novdd/-40C` | 1.163e-07 | 3.29999 | 1.742e-07 | yes |
| `ss/novdd/125C` | 1.655e-07 | 3.29999 | 1.339e-07 | yes |
| `ss/novdd/25C` | 1.336e-07 | 3.29999 | 1.55e-07 | yes |
| `typical/novdd/-40C` | 1.143e-07 | 3.29999 | 1.905e-07 | yes |
| `typical/novdd/125C` | 1.716e-07 | 3.29999 | 1.81e-07 | yes |
| `typical/novdd/25C` | 1.316e-07 | 3.29999 | 1.749e-07 | yes |

**15 of 15 corners released** under these assumptions, read at `gen_requests.py`'s `T_CORE_REL_MEAS`. Simulated clamp behaviour: a rail current back at its quiescent value is evidence that the clamp released, not proof that no parasitic structure latched (see the latch-up note below).

## Reading the rows

- **Input thresholds.** VIL/VIH use the receiver convention: Vt- >= 0.3*`DVDD` and Vt+ <= 0.7*`DVDD`, read from a slow PAD ramp up then down at the point where `Y` crosses `VDD`/2. The spec text does not state a convention; the raw Vt+/Vt- are in results.tsv.
- **Pull resistance** is a nominal-point row: the `*_nominal` requests (typical, 25 C, nominal `DVDD`) carry the 25-100 kohm limit; the full-grid `pullup_*`/`pulldown_*` requests are report-only context.
- **ESD pad clamps.** The cell is unpowered (every rail at 0 V) and a current source forces 1.33 A (2 kV / 1.5 kohm, the HBM arithmetic of design/README.md) into PAD towards `DVDD` (`diode_pd2nw_06v0`) and out of PAD from `DVSS` (`diode_nd2ps_06v0`). The spec states no forward-drop number; the 3.0 V budget is the assumption recorded in design/README.md (half the 6.0 V device class) and is not a spec row. Turn-on voltage at 1 mA is reported (`vf_*_1ma`, results.tsv), without a limit.
- **ESD core rail clamp release, rail powered (`esd_core_rail_release`).** The core-supply pad cell and the same 1.33 A / 10 ns-rise pulse as `esd_core_rail`, but `VDD` is held at 3.3 V through a 50 ohm series resistance (`DVDD`, which no device of the cell uses, stays at 0 V) and the window runs to 5 us, read at 4.5 us. **Every row is report-only and carries no limit**: the spec states no release criterion, and `esd_core_rail`'s 4.0 V budget (DR-0008) is for the *unpowered* deck, so this request neither checks nor replaces it. The series resistance and the window length are declared bench assumptions (`gen_requests.py`). The current row is the whole rail's current, clamp plus trigger. Simulated clamp behaviour only: nothing here is an ESD rating.
- **No cross-domain structure simulated.** The `VDD`/`DVDD` coupling is the subject of DR-0005: no dedicated cross-domain structure is drawn, so nothing is simulated for it here.

## Open questions for a decision record

These are questions this bench raises and cannot answer. None is a limit, none is written into `spec/`, and nothing below was relaxed to make a row pass.

- **What may `VDD` reach when a pulse arrives on a powered core rail?** The spec's stress rows are unpowered handling events and DR-0006 ruled on the powered `DVDD` rail; `esd_core_rail_release_peak` is reported without a limit and is not a pass or a failure. No release criterion is ratified for the core clamp either.
- **Latch-up is not fully covered by this bench.** A quiescent rail current back at its pre-pulse value is evidence the clamp released, not proof that no parasitic structure latched: the pad-side latch-up and guard-ring rules remain a klt deck gap (klayout-tools#3793, DR-0003 Amendment 1 item 3), so there is no rule check to pair with this measurement.

## Requests

| Request | Status | Job | Runner klt | ngspice |
|---|---|---|---|---|
| `esd_core_rail_release` | pass | `klt-sim-7429421fd966` | `0.10.0` | `47` |
