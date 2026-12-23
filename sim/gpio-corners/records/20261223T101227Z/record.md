# rail clamps (the supply-pad cells) across the DR-0002 PVT set, simulated clamp behaviour

Pre-silicon simulation of the drawn cell across the DR-0002 PVT set. Results are measurements, not ratings: no cell is ESD-rated or qualified, and the ESD rows below are simulated clamp behaviour only.

- date (UTC): 20261223T101227Z
- open_pdks revision (pinned, sim/toolchain.json): `c6d73a35f524070e85faff4a6a9eef49553ebc2b`, variant `gf180mcuD`
- ngspice on the submitting host: `ngspice-47` (the fleet's own is per request below)
- klt client: `klt 0.10.0`; backend: batch (one `klt sim` request at a time)
- repo commit: `719e76b0c59c3a5a8666e6dbb8c503f2ebc32429`; DUT: `design/core_pad.spice`
- models staged with each job (`stage_model_inputs`): read from `/tmp/issue45-pdk/volare/gf180mcu/versions/c6d73a35f524070e85faff4a6a9eef49553ebc2b/gf180mcuD/libs.tech/ngspice/sm141064.ngspice` (sha256 `6edba54d23b38a2c60f8ffdbaa3eb75a7568c615e4820808969bd1121b77b1aa`), the same in all 1 request of this record; source path from each saved request's `models.lib`, digest from its envelope's `staged_model_inputs` library entry (`source_sha256`)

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
| esd_core_rail | core VDD-VSS rail clamp, peak VDD under a 1.33 A / 10 ns-rise pulse | <= 4 V | 3.492 V | `ss/novdd/125C` | - | yes | 0/15 | esd_core_rail |

## Reading the rows

- **Input thresholds.** VIL/VIH use the receiver convention: Vt- >= 0.3*`DVDD` and Vt+ <= 0.7*`DVDD`, read from a slow PAD ramp up then down at the point where `Y` crosses `VDD`/2. The spec text does not state a convention; the raw Vt+/Vt- are in results.tsv.
- **Pull resistance** is a nominal-point row: the `*_nominal` requests (typical, 25 C, nominal `DVDD`) carry the 25-100 kohm limit; the full-grid `pullup_*`/`pulldown_*` requests are report-only context.
- **ESD pad clamps.** The cell is unpowered (every rail at 0 V) and a current source forces 1.33 A (2 kV / 1.5 kohm, the HBM arithmetic of design/README.md) into PAD towards `DVDD` (`diode_pd2nw_06v0`) and out of PAD from `DVSS` (`diode_nd2ps_06v0`). The spec states no forward-drop number; the 3.0 V budget is the assumption recorded in design/README.md (half the 6.0 V device class) and is not a spec row. Turn-on voltage at 1 mA is reported (`vf_*_1ma`, results.tsv), without a limit.
- **ESD core rail clamp (simulated transient).** The core-supply pad cell (RC-triggered `nfet_03v3`, DR-0003 as amended twice; 56 x 100 um via `m=56`, trigger inverter `pfet` 8 x 50 um and `nfet` 4 x 70 um) is unpowered; the same 1.33 A / 10 ns-rise pulse is forced into `VDD`. The 4.0 V peak limit is the DR-0008 budget: an assumption and not a spec row. Simulated clamp behaviour only: nothing here is an ESD rating.
- **No cross-domain structure simulated.** The `VDD`/`DVDD` coupling is the subject of DR-0005: no dedicated cross-domain structure is drawn, so nothing is simulated for it here.

## Open questions for a decision record

These are questions this bench raises and cannot answer. None is a limit, none is written into `spec/`, and nothing below was relaxed to make a row pass.

- **Latch-up is not fully covered by this bench.** A quiescent rail current back at its pre-pulse value is evidence the clamp released, not proof that no parasitic structure latched: the pad-side latch-up and guard-ring rules remain a klt deck gap (klayout-tools#3793, DR-0003 Amendment 1 item 3), so there is no rule check to pair with this measurement.

## Requests

| Request | Status | Job | Runner klt | ngspice |
|---|---|---|---|---|
| `esd_core_rail` | pass | `klt-sim-4610079f926d` | `0.10.0` | `47` |
