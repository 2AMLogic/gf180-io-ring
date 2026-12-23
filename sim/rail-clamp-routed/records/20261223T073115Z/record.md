# Rail clamps with the routed metal included, DR-0002 PVT set

Simulated clamp behaviour of the drawn supply pads under the 1.33 A, 10 ns-rise pulse of `sim/gpio-corners`, with the resistance of the drawn metal between the rails and the clamp devices. No cell is ESD-rated or qualified. The budgets (6 V for `DVDD`, DR-0003 Amendment 1; 4.0 V for `VDD`, DR-0008) are design assumptions, unchanged here.

- date (UTC): 20261223T073115Z
- open_pdks revision (pinned, sim/toolchain.json): `c6d73a35f524070e85faff4a6a9eef49553ebc2b`, variant `gf180mcuD`
- klt client: `klt 0.10.0`; backend: batch
- repo commit: `5c41f292600bb35f2879a8ece7b05fa415a74b56`; DUT: `design/dvdd_pad.spice`, `design/dvss_pad.spice`, `design/core_pad.spice` with the metal of `layout/gf180_io_ring.gds`
- models staged with each job (`stage_model_inputs`): read from `/home/ubuntu/.volare/volare/gf180mcu/versions/c6d73a35f524070e85faff4a6a9eef49553ebc2b/gf180mcuD/libs.tech/ngspice/sm141064.ngspice` (sha256 `6edba54d23b38a2c60f8ffdbaa3eb75a7568c615e4820808969bd1121b77b1aa`), the same in all 3 requests of this record; source path from each saved request's `models.lib`, digest from its envelope's `staged_model_inputs` library entry (`source_sha256`)

## Result

| Row | Budget | Worst | Corner | Corners over budget |
|---|---|---|---|---|
| `DVDD` pad to `DVSS` pad, peak from pad to pad | 6 V | 4.767 V | `ss/novdd/125C` | 0 of 15 |
| the same pulse, highest peak between the rails inside any cell | 6 V | 4.760 V (`v_cell_dvdd_outer`) | `ss/novdd/125C` | 0 of 15 |
| one `DVDD` pad on its own, peak `DVDD` | 6 V | 5.475 V | `ss/novdd/125C` | 0 of 15 |
| one core-supply pad, peak `VDD` | 4 V | 4.134 V | `ss/novdd/125C` | **1 of 15** |

`v_cell_*` is `DVDD` minus `DVSS` at one of the four cell edges along the pulse's way: the outer and inner edge of the `DVDD` pad, then the inner and outer edge of the `DVSS` pad.

## Every corner

| Corner | dvdd_pair v_peak | dvdd_pair v_cell | dvdd_single v_peak | core_single v_peak |
|---|---|---|---|---|
| `ff/novdd/-40C` | 3.220 | 3.217 | 3.781 | 2.854 |
| `ff/novdd/125C` | 3.499 | 3.494 | 4.209 | 3.618 |
| `ff/novdd/25C` | 3.378 | 3.374 | 3.908 | 3.147 |
| `fs/novdd/-40C` | 3.742 | 3.739 | 4.236 | 3.149 |
| `fs/novdd/125C` | 3.945 | 3.939 | 4.431 | 3.729 |
| `fs/novdd/25C` | 3.872 | 3.868 | 4.328 | 3.237 |
| `sf/novdd/-40C` | 3.985 | 3.982 | 4.481 | 3.042 |
| `sf/novdd/125C` | 4.290 | 4.284 | 5.123 | 3.916 |
| `sf/novdd/25C` | 4.162 | 4.157 | 4.590 | 3.395 |
| `ss/novdd/-40C` | 4.566 | 4.561 | 4.954 | 3.213 |
| `ss/novdd/125C` | 4.767 | 4.760 | 5.475 | **4.134** |
| `ss/novdd/25C` | 4.696 | 4.691 | 5.020 | 3.555 |
| `typical/novdd/-40C` | 3.847 | 3.844 | 4.343 | 3.052 |
| `typical/novdd/125C` | 4.111 | 4.105 | 4.724 | 3.795 |
| `typical/novdd/25C` | 4.006 | 4.001 | 4.446 | 3.285 |

Volts; bold is over budget. Every measurement is in `results.tsv`.

## Resistance included

Extracted by `layout/rail_resistance.py` from GDS sha256 `5e79317a87f5152daf2530980de70b53252b29afe8dcd0cffac63fcfd2a9c71d` (`networks.json`), in ohm at 25 C. `ss` corners use the PDK's high values, `ff` the low ones, the others the typical ones; every resistor follows the metal temperature coefficient (+33 % at 125 C).

| Cell | Rail | Edge to edge, typical / high | Rail to clamp, typical / high |
|---|---|---|---|
| `gpio` | `DVSS` | 0.037 / 0.045 | - |
| `gpio` | `DVDD` | 0.040 / 0.049 | - |
| `gpio` | `VSS` | 0.214 / 0.262 | - |
| `gpio` | `VDD` | 0.214 / 0.262 | - |
| `dvdd_pad` | `DVSS` | 0.034 / 0.043 | 0.023 / 0.053 |
| `dvdd_pad` | `DVDD` | 0.036 / 0.046 | 0.020 / 0.047 |
| `dvdd_pad` | `VSS` | 0.214 / 0.263 | - |
| `dvdd_pad` | `VDD` | 0.214 / 0.263 | - |
| `dvss_pad` | `DVSS` | 0.034 / 0.043 | 0.023 / 0.053 |
| `dvss_pad` | `DVDD` | 0.036 / 0.046 | 0.020 / 0.047 |
| `dvss_pad` | `VSS` | 0.214 / 0.263 | - |
| `dvss_pad` | `VDD` | 0.214 / 0.263 | - |
| `core_pad` | `DVSS` | 0.037 / 0.045 | - |
| `core_pad` | `DVDD` | 0.040 / 0.049 | - |
| `core_pad` | `VSS` | 0.112 / 0.147 | 0.032 / 0.058 |
| `core_pad` | `VDD` | 0.091 / 0.118 | 0.029 / 0.056 |

## What this does not show

- The supply pads have no bond landing, so where the pulse enters is an assumption: the outer edge of the `DVDD` pad and the outer edge of the `DVSS` pad for the pair, both edges of each rail for the single pads.
- Only the two clamps of the pair are present. The ring's other supply pads would carry part of the pulse.
- Contacts, poly, diffusion and the substrate are not in the networks, and self-heating is not simulated.
- Current density in the metal and the cuts is not evaluated.
- Release after the pulse is not evaluated here.

## Requests

| Request | klt status | Job | Runner klt | ngspice |
|---|---|---|---|---|
| dvdd_pair | pass | `klt-sim-fbf61f4cfd19` | 0.10.0 | 47 |
| dvdd_single | pass | `klt-sim-8f5a2ae023a7` | 0.10.0 | 47 |
| core_single | fail | `klt-sim-c942cd773766` | 0.10.0 | 47 |
