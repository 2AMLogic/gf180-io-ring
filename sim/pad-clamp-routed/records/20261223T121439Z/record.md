# GPIO pad clamps with the drawn metal included, DR-0002 PVT set

Simulated forward drop of the two pad clamp diodes of `gpio` under the 1.33 A current of `sim/gpio-corners` `esd_pad` (2 kV / 1.5 kohm, `design/README.md` "Pad clamp diode sizing"), with the whole current in one diode and the resistance of the metal in `layout/gf180_io_ring.gds` between the landing and the diode and between the diode's tap ring and its rail. No cell is ESD-rated or qualified. The 3 V budget is a design assumption, unchanged here.

- date (UTC): 20261223T121439Z
- open_pdks revision (pinned, sim/toolchain.json): `c6d73a35f524070e85faff4a6a9eef49553ebc2b`, variant `gf180mcuD`
- klt client: `klt 0.10.0`; backend: batch
- repo commit: `5fed600e88bda6dc46614c61b3a5a2270a3ab31b`; DUT: `design/gpio.spice` (its two clamp diodes) with the metal of `layout/gf180_io_ring.gds`
- models staged with each job (`stage_model_inputs`): read from `/tmp/loom-issue-256/pdk/volare/gf180mcu/versions/c6d73a35f524070e85faff4a6a9eef49553ebc2b/gf180mcuD/libs.tech/ngspice/sm141064.ngspice` (sha256 `6edba54d23b38a2c60f8ffdbaa3eb75a7568c615e4820808969bd1121b77b1aa`), the same in all 1 request of this record; source path from each saved request's `models.lib`, digest from its envelope's `staged_model_inputs` library entry (`source_sha256`)

## Result

| Row | Budget | Worst | Corner | Corners over budget |
|---|---|---|---|---|
| landing to `DVDD` through `D_up`, 1.33 A | 3 V | **3.439 V** | `ss/novdd/125C` | **5 of 15** |
| `DVSS` to the landing through `D_dn`, 1.33 A | 3 V | **3.207 V** | `ss/novdd/125C` | **3 of 15** |
| `D_up` alone at 1.33 A, no metal | - | 2.865 V | `ss/novdd/125C` | - |
| `D_dn` alone at 1.33 A, no metal | - | 2.731 V | `ss/novdd/-40C` | - |
| landing to `DVDD` through `D_up`, 1 mA | - | 0.922 V | `ss/novdd/-40C` | - |
| `DVSS` to the landing through `D_dn`, 1 mA | - | 0.936 V | `ss/novdd/-40C` | - |

The two rows with a budget repeat `esd_pad`'s `vf_up_hbm` and `vf_dn_hbm` with the drawn metal in series and none of the other devices of the cell. The rows without one show what is metal: the diode alone at the same current, and the path at 1 mA, where the metal adds nothing.

## Every corner

| Corner | landing to `DVDD` through `D_up`, 1.33 A | `DVSS` to the landing through `D_dn`, 1.33 A | `D_up` alone at 1.33 A, no metal | `D_dn` alone at 1.33 A, no metal | landing to `DVDD` through `D_up`, 1 mA | `DVSS` to the landing through `D_dn`, 1 mA |
|---|---|---|---|---|---|---|
| `ff/novdd/-40C` | 2.435 | 2.603 | 2.265 | 2.428 | 0.915 | 0.929 |
| `ff/novdd/125C` | 2.794 | 2.595 | 2.506 | 2.298 | 0.676 | 0.671 |
| `ff/novdd/25C` | 2.579 | 2.605 | 2.363 | 2.382 | 0.824 | 0.833 |
| `fs/novdd/-40C` | 2.594 | 2.775 | 2.401 | 2.579 | 0.918 | 0.932 |
| `fs/novdd/125C` | **3.013** | 2.787 | 2.685 | 2.454 | 0.681 | 0.677 |
| `fs/novdd/25C` | 2.762 | 2.785 | 2.516 | 2.535 | 0.827 | 0.837 |
| `sf/novdd/-40C` | 2.594 | 2.775 | 2.401 | 2.579 | 0.918 | 0.932 |
| `sf/novdd/125C` | **3.013** | 2.787 | 2.685 | 2.454 | 0.681 | 0.677 |
| `sf/novdd/25C` | 2.762 | 2.785 | 2.516 | 2.535 | 0.827 | 0.837 |
| `ss/novdd/-40C` | 2.875 | **3.081** | 2.538 | 2.731 | 0.922 | 0.936 |
| `ss/novdd/125C` | **3.439** | **3.207** | 2.865 | 2.611 | 0.686 | 0.683 |
| `ss/novdd/25C` | **3.100** | **3.136** | 2.670 | 2.689 | 0.832 | 0.842 |
| `typical/novdd/-40C` | 2.594 | 2.775 | 2.401 | 2.579 | 0.918 | 0.932 |
| `typical/novdd/125C` | **3.013** | 2.787 | 2.685 | 2.454 | 0.681 | 0.677 |
| `typical/novdd/25C` | 2.762 | 2.785 | 2.516 | 2.535 | 0.827 | 0.837 |

Volts; bold is over budget. Every measurement is in `results.tsv`.

## Resistance included

Extracted by `layout/rail_resistance.py` from GDS sha256 `0d3fb21c7e18a98fde8e0e95207f17bcf1a647e390206128608947d08266a1cd` (`networks.json`), in ohm at 25 C. `ss` corners use the PDK's high values, `ff` the low ones, the others the typical ones; every resistor follows the metal temperature coefficient (+33 % at 125 C). The diode's Metal1 and its tap ring are each one node, so these are lower bounds of what the drawn metal gives.

| Diode path | Landing to diode, typical / high / low | Tap ring to rail, typical / high / low |
|---|---|---|
| `DVSS` | 0.137 / 0.234 / 0.122 | 0.051 / 0.102 / 0.045 |
| `DVDD` | 0.122 / 0.215 / 0.110 | 0.063 / 0.109 / 0.053 |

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
| pad_clamp | fail | `klt-sim-3fe32289c538` | 0.10.0 | 47 |
