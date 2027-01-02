# GPIO pad clamps with the drawn metal included, DR-0002 PVT set

Simulated forward drop of the two pad clamp diodes of `gpio` under the 1.33 A current of `sim/gpio-corners` `esd_pad` (2 kV / 1.5 kohm, `design/README.md` "Pad clamp diode sizing"), with the whole current in one diode and the resistance of the metal in `layout/gf180_io_ring.gds` between the landing and the diode and between the diode's tap ring and its rail. No cell is ESD-rated or qualified. The 3 V budget is a design assumption, unchanged here.

- date (UTC): 20261223T133402Z
- open_pdks revision (pinned, sim/toolchain.json): `c6d73a35f524070e85faff4a6a9eef49553ebc2b`, variant `gf180mcuD`
- klt client: `klt 0.10.0`; backend: batch
- repo commit: `03c6b691f1196e87693349d0f19817240ab025b4`; DUT: `design/gpio.spice` (its two clamp diodes) with the metal of `layout/gf180_io_ring.gds`
- models staged with each job (`stage_model_inputs`): read from `/tmp/issue45-pdk/volare/gf180mcu/versions/c6d73a35f524070e85faff4a6a9eef49553ebc2b/gf180mcuD/libs.tech/ngspice/sm141064.ngspice` (sha256 `6edba54d23b38a2c60f8ffdbaa3eb75a7568c615e4820808969bd1121b77b1aa`), the same in all 1 request of this record; source path from each saved request's `models.lib`, digest from its envelope's `staged_model_inputs` library entry (`source_sha256`)

## Result

| Row | Budget | Worst | Corner | Corners over budget |
|---|---|---|---|---|
| landing to `DVDD` through `D_up`, 1.33 A | 3 V | 2.467 V | `ss/novdd/125C` | 0 of 15 |
| `DVSS` to the landing through `D_dn`, 1.33 A | 3 V | 2.381 V | `ss/novdd/125C` | 0 of 15 |
| `D_up` alone at 1.33 A, no metal | - | 2.015 V | `ss/novdd/125C` | - |
| `D_dn` alone at 1.33 A, no metal | - | 2.010 V | `ss/novdd/-40C` | - |
| landing to `DVDD` through `D_up`, 1 mA | - | 0.912 V | `ss/novdd/-40C` | - |
| `DVSS` to the landing through `D_dn`, 1 mA | - | 0.924 V | `ss/novdd/-40C` | - |

The two rows with a budget repeat `esd_pad`'s `vf_up_hbm` and `vf_dn_hbm` with the drawn metal in series and none of the other devices of the cell. The rows without one show what is metal: the diode alone at the same current, and the path at 1 mA, where the metal adds nothing.

## Every corner

| Corner | landing to `DVDD` through `D_up`, 1.33 A | `DVSS` to the landing through `D_dn`, 1.33 A | `D_up` alone at 1.33 A, no metal | `D_dn` alone at 1.33 A, no metal | landing to `DVDD` through `D_up`, 1 mA | `DVSS` to the landing through `D_dn`, 1 mA |
|---|---|---|---|---|---|---|
| `ff/novdd/-40C` | 1.867 | 1.977 | 1.735 | 1.837 | 0.906 | 0.918 |
| `ff/novdd/125C` | 2.033 | 1.932 | 1.808 | 1.694 | 0.660 | 0.657 |
| `ff/novdd/25C` | 1.935 | 1.964 | 1.767 | 1.785 | 0.812 | 0.820 |
| `fs/novdd/-40C` | 1.964 | 2.079 | 1.813 | 1.923 | 0.909 | 0.921 |
| `fs/novdd/125C` | 2.168 | 2.049 | 1.911 | 1.784 | 0.665 | 0.662 |
| `fs/novdd/25C` | 2.047 | 2.072 | 1.854 | 1.873 | 0.815 | 0.824 |
| `sf/novdd/-40C` | 1.964 | 2.079 | 1.813 | 1.923 | 0.909 | 0.921 |
| `sf/novdd/125C` | 2.168 | 2.049 | 1.911 | 1.784 | 0.665 | 0.662 |
| `sf/novdd/25C` | 2.047 | 2.072 | 1.854 | 1.873 | 0.815 | 0.824 |
| `ss/novdd/-40C` | 2.157 | 2.308 | 1.891 | 2.010 | 0.912 | 0.924 |
| `ss/novdd/125C` | 2.467 | 2.381 | 2.015 | 1.874 | 0.671 | 0.668 |
| `ss/novdd/25C` | 2.282 | 2.342 | 1.943 | 1.962 | 0.820 | 0.829 |
| `typical/novdd/-40C` | 1.964 | 2.079 | 1.813 | 1.923 | 0.909 | 0.921 |
| `typical/novdd/125C` | 2.168 | 2.049 | 1.911 | 1.784 | 0.665 | 0.662 |
| `typical/novdd/25C` | 2.047 | 2.072 | 1.854 | 1.873 | 0.815 | 0.824 |

Volts; bold is over budget. Every measurement is in `results.tsv`.

## Resistance included

Extracted by `layout/rail_resistance.py` from GDS sha256 `ba202974e9cb87a454c7c44e8c8cd451c7c380df972cf7497e8cb04369d63995` (`networks.json`), in ohm at 25 C. `ss` corners use the PDK's high values, `ff` the low ones, the others the typical ones; every resistor follows the metal temperature coefficient (+33 % at 125 C). The diode's Metal1 and its tap ring are each one node, so these are lower bounds of what the drawn metal gives.

| Diode path | Landing to diode, typical / high / low | Tap ring to rail, typical / high / low |
|---|---|---|
| `DVSS` | 0.089 / 0.154 / 0.079 | 0.060 / 0.132 / 0.055 |
| `DVDD` | 0.084 / 0.147 / 0.075 | 0.061 / 0.108 / 0.052 |

## What this does not show

- The current is a DC operating point, not the HBM pulse: nothing here says how the drop develops in time.
- The current enters at the middle 10 x 10 um of the landing. Where a bond wire feeds it is an assumption.
- All of the current is in one diode. The other devices on `PAD` (the driver, the pulls) and the other clamp diode, which conducts in reverse at these voltages, are not in the deck; with ideal wiring they carry most of the current in `esd_pad`.
- Contacts, diffusion and the substrate are not in the networks, and self-heating is not simulated.
- Current density in the metal and the cuts is not evaluated.
- The PDK gives 0 ohm as the low via value; 4.5 ohm, the typical one, is used instead.

## Requests

| Request | klt status | Job | Runner klt | ngspice |
|---|---|---|---|---|
| pad_clamp | pass | `klt-sim-5c73743b36fb` | 0.10.0 | 47 |
