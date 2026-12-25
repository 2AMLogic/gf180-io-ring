# rail clamps (the supply-pad cells) across the DR-0002 PVT set, simulated clamp behaviour

Pre-silicon simulation of the drawn cell across the DR-0002 PVT set. Results are measurements, not ratings: no cell is ESD-rated or qualified, and the ESD rows below are simulated clamp behaviour only.

- date (UTC): 20261225T131144Z
- open_pdks revision (pinned, sim/toolchain.json): `c6d73a35f524070e85faff4a6a9eef49553ebc2b`, variant `gf180mcuD`
- ngspice on the submitting host: `ngspice-47` (the fleet's own is per request below)
- klt client: `klt 0.10.0`; backend: batch (one `klt sim` request at a time)
- repo commit: `f35f2c97efc3f4259a54703155958b111ea27a45`; DUT: `design/dvdd_pad.spice`, `design/core_pad.spice`
- models staged with each job (`stage_model_inputs`): read from `/tmp/issue305-pdk/volare/gf180mcu/versions/c6d73a35f524070e85faff4a6a9eef49553ebc2b/gf180mcuD/libs.tech/ngspice/sm141064.ngspice` (sha256 `6edba54d23b38a2c60f8ffdbaa3eb75a7568c615e4820808969bd1121b77b1aa`), the same in all 1 request of this record; source path from each saved request's `models.lib`, digest from its envelope's `staged_model_inputs` library entry (`source_sha256`)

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

Process (typical, ff, ss, fs, sf) x -40/25/125 C = 15 corners per request. Each `esd_cross_domain*` deck holds two independent two-pad instances, one per polarity, with one point per corner. Diode, resistor and MOS-capacitor sections follow typical/ff/ss; fs and sf use typical passives.

## Per-row verdict

A row passes only if every point of the grid is within its target. The binding point is the one with the least margin (or the extreme value for report-only rows).

| Row | Parameter | Target | Worst | Binding corner | Binding supply | Meets target | Failing points | Request |
|---|---|---|---|---|---|---|---|---|
| esd_cross_domain_i_dch_dn | VDD pulsed, DVDD return: driven-side clamp FET channel current at the voltage peak | report only | 1323 mA | `sf/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_dch_end_dn | VDD pulsed, DVDD return: driven-side clamp FET channel current at 110n | report only | 1325 mA | `ss/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_dch_end_up | DVDD pulsed, VDD return: driven-side clamp FET channel current at 110n | report only | 1330 mA | `typical/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_dch_up | DVDD pulsed, VDD return: driven-side clamp FET channel current at the voltage peak | report only | 1328 mA | `ff/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_dj_dn | VDD pulsed, DVDD return: driven-side clamp FET drain junction (substrate diode) current at the voltage peak | report only | -0.001426 mA | `ff/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_dj_end_dn | VDD pulsed, DVDD return: driven-side clamp FET drain junction (substrate diode) current at 110n | report only | -0.001426 mA | `ff/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_dj_end_up | DVDD pulsed, VDD return: driven-side clamp FET drain junction (substrate diode) current at 110n | report only | -0.001554 mA | `ff/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_dj_up | DVDD pulsed, VDD return: driven-side clamp FET drain junction (substrate diode) current at the voltage peak | report only | -0.001814 mA | `ff/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_inj_dn | VDD pulsed, DVDD return: injected current at the voltage peak | report only | 1330 mA | `typical/novdd/25C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_inj_end_dn | VDD pulsed, DVDD return: injected current at 110n | report only | 1330 mA | `typical/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_inj_end_up | DVDD pulsed, VDD return: injected current at 110n | report only | 1330 mA | `typical/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_inj_up | DVDD pulsed, VDD return: injected current at the voltage peak | report only | 1330 mA | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_rch_dn | VDD pulsed, DVDD return: return-side clamp FET channel current at the voltage peak | report only | 37.05 mA | `ff/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_rch_end_dn | VDD pulsed, DVDD return: return-side clamp FET channel current at 110n | report only | 37.05 mA | `ff/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_rch_end_up | DVDD pulsed, VDD return: return-side clamp FET channel current at 110n | report only | 127.8 mA | `ff/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_rch_up | DVDD pulsed, VDD return: return-side clamp FET channel current at the voltage peak | report only | 71.08 mA | `typical/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_rj_dn | VDD pulsed, DVDD return: return-side clamp FET drain junction (substrate diode) current at the voltage peak | report only | 1334 mA | `ss/novdd/25C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_rj_end_dn | VDD pulsed, DVDD return: return-side clamp FET drain junction (substrate diode) current at 110n | report only | 1326 mA | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_rj_end_up | DVDD pulsed, VDD return: return-side clamp FET drain junction (substrate diode) current at 110n | report only | 1306 mA | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_rj_up | DVDD pulsed, VDD return: return-side clamp FET drain junction (substrate diode) current at the voltage peak | report only | 1303 mA | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_rpj_dn | VDD pulsed, DVDD return: return-side trigger PFET drain junction current at the voltage peak | report only | 0.005213 mA | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_rpj_end_dn | VDD pulsed, DVDD return: return-side trigger PFET drain junction current at 110n | report only | 0.002067 mA | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_rpj_end_up | DVDD pulsed, VDD return: return-side trigger PFET drain junction current at 110n | report only | 0.003123 mA | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_i_rpj_up | DVDD pulsed, VDD return: return-side trigger PFET drain junction current at the voltage peak | report only | 0.01067 mA | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_t_x_dn | VDD pulsed, DVDD return: time of the peak voltage between the supplies, peak | report only | 111 ns | `typical/novdd/25C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_t_x_up | DVDD pulsed, VDD return: time of the peak voltage between the supplies, peak | report only | 11 ns | `typical/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_v_dg_dn | VDD pulsed, DVDD return: driven supply above ground, peak | report only | 3.494 V | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_v_dg_end_dn | VDD pulsed, DVDD return: driven supply above ground at 110n | report only | 3.486 V | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_v_dg_end_up | DVDD pulsed, VDD return: driven supply above ground at 110n | report only | 5.037 V | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_v_dg_up | DVDD pulsed, VDD return: driven supply above ground, peak | report only | 5.413 V | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_v_gr_dn | VDD pulsed, DVDD return: return supply below ground, peak | report only | 1.035 V | `ff/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_v_gr_end_dn | VDD pulsed, DVDD return: return supply below ground at 110n | report only | 1.035 V | `ff/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_v_gr_end_up | DVDD pulsed, VDD return: return supply below ground at 110n | report only | 1.02 V | `ss/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_v_gr_up | DVDD pulsed, VDD return: return supply below ground, peak | report only | 1.02 V | `ss/novdd/-40C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_v_x_dn | VDD pulsed, DVDD return: voltage between the supplies, peak | report only | 4.358 V | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_v_x_end_dn | VDD pulsed, DVDD return: voltage between the supplies at 110n | report only | 4.35 V | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_v_x_end_up | DVDD pulsed, VDD return: voltage between the supplies at 110n | report only | 5.879 V | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |
| esd_cross_domain_v_x_up | DVDD pulsed, VDD return: voltage between the supplies, peak | report only | 6.174 V | `ss/novdd/125C` | - | n/a | 0/15 | esd_cross_domain |

## Cross-domain pulse (`esd_cross_domain`): the drawn cells

### `DVDD` pulsed, `VDD` return

Voltages are peaks over the window, in V. Single-rail peaks: `DVDD` from `esd_rail` in `records/20261028T182957Z`, `VDD` from `esd_core_rail` in `records/20261223T101227Z`. The return supply is below ground here and above it in its single-rail deck, so only magnitudes compare.

| Corner | DVDD to VDD | DVDD above ground | DVDD single-rail | VDD below ground | VDD single-rail | Peak at (ns) |
|---|---|---|---|---|---|---|
| `ff/novdd/-40C` | 4.565 | 3.779 | 3.774 | 1.019 | 2.615 | 1.50 |
| `ff/novdd/125C` | 4.994 | 4.153 | 4.154 | 0.841 | 3.116 | 11.00 |
| `ff/novdd/25C` | 4.696 | 3.904 | 3.901 | 0.954 | 2.773 | 1.50 |
| `fs/novdd/-40C` | 5.034 | 4.231 | 4.231 | 1.019 | 2.960 | 1.50 |
| `fs/novdd/125C` | 5.210 | 4.369 | 4.366 | 0.841 | 3.222 | 11.00 |
| `fs/novdd/25C` | 5.125 | 4.319 | 4.321 | 0.954 | 2.990 | 1.50 |
| `sf/novdd/-40C` | 5.392 | 4.472 | 4.473 | 1.020 | 2.780 | 1.50 |
| `sf/novdd/125C` | 5.897 | 5.055 | 5.054 | 0.842 | 3.384 | 11.00 |
| `sf/novdd/25C` | 5.433 | 4.576 | 4.580 | 0.954 | 2.997 | 1.50 |
| `ss/novdd/-40C` | 5.866 | 4.934 | 4.939 | 1.020 | 3.097 | 1.50 |
| `ss/novdd/125C` | 6.174 | 5.413 | 5.390 | 0.841 | 3.492 | 11.00 |
| `ss/novdd/25C` | 5.856 | 4.995 | 5.004 | 0.954 | 3.105 | 1.50 |
| `typical/novdd/-40C` | 5.190 | 4.337 | 4.336 | 1.020 | 2.865 | 1.50 |
| `typical/novdd/125C` | 5.500 | 4.659 | 4.657 | 0.841 | 3.272 | 11.00 |
| `typical/novdd/25C` | 5.272 | 4.435 | 4.437 | 0.954 | 2.899 | 1.50 |

Currents at the peak of the voltage between the supplies, in mA. `other` = injected minus the three listed return-side branches: every other device and all displacement (capacitive) current, not separated (negative: the listed branches sum to more than the injected current). The accounting tolerance is 2% of the current injected at that instant; the return junction share is given only where the accounting is within it and the junction current does not exceed the injected current.

| Corner | Injected | Driven channel | Driven junction | Return channel | Return junction | Return trigger PFET junction | Other | Other / injected | Within tolerance | Return junction share |
|---|---|---|---|---|---|---|---|---|---|---|
| `ff/novdd/-40C` | 66.53 | 68.24 | -0.00 | 69.84 | 0.01 | 0.00 | -3.32 | 5.0 % | **no** | - |
| `ff/novdd/125C` | 1329.97 | 1328.08 | -0.00 | 70.69 | 1262.18 | 0.00 | -2.90 | 0.2 % | yes | 94.9 % |
| `ff/novdd/25C` | 66.50 | 63.56 | -0.00 | 66.44 | 2.44 | 0.00 | -2.39 | 3.6 % | **no** | - |
| `fs/novdd/-40C` | 66.49 | 61.82 | -0.00 | 70.44 | 0.03 | 0.00 | -3.97 | 6.0 % | **no** | - |
| `fs/novdd/125C` | 1329.97 | 1328.04 | -0.00 | 66.10 | 1267.25 | 0.00 | -3.38 | 0.3 % | yes | 95.3 % |
| `fs/novdd/25C` | 66.47 | 57.75 | -0.00 | 65.52 | 4.10 | 0.00 | -3.16 | 4.8 % | **no** | - |
| `sf/novdd/-40C` | 66.45 | 48.40 | -0.00 | 63.14 | 9.10 | 0.00 | -5.78 | 8.7 % | **no** | - |
| `sf/novdd/125C` | 1329.98 | 1327.15 | -0.00 | 36.49 | 1299.35 | 0.01 | -5.87 | 0.4 % | yes | 97.7 % |
| `sf/novdd/25C` | 66.43 | 44.67 | -0.00 | 46.51 | 29.88 | 0.00 | -9.96 | 15.0 % | **no** | - |
| `ss/novdd/-40C` | 66.42 | 41.16 | -0.00 | 57.29 | 16.34 | 0.00 | -7.22 | 10.9 % | **no** | - |
| `ss/novdd/125C` | 1329.99 | 1326.08 | -0.00 | 33.14 | 1302.87 | 0.01 | -6.03 | 0.5 % | yes | 98.0 % |
| `ss/novdd/25C` | 66.40 | 37.97 | -0.00 | 42.08 | 35.87 | 0.00 | -11.55 | 17.4 % | **no** | - |
| `typical/novdd/-40C` | 66.48 | 55.73 | -0.00 | 71.08 | 0.34 | 0.00 | -4.94 | 7.4 % | **no** | - |
| `typical/novdd/125C` | 1329.98 | 1327.83 | -0.00 | 50.87 | 1283.82 | 0.00 | -4.72 | 0.4 % | yes | 96.5 % |
| `typical/novdd/25C` | 66.45 | 51.87 | -0.00 | 58.50 | 13.87 | 0.00 | -5.92 | 8.9 % | **no** | - |

Largest |other| / injected: 17.4 %; within the 2% tolerance the injected current is **NOT accounted for** at 10 of 15 corners (marked `no`).

Currents at 110n, the end of the full-current plateau, in mA. `other` = injected minus the three listed return-side branches: every other device and all displacement (capacitive) current, not separated (negative: the listed branches sum to more than the injected current). The accounting tolerance is 2% of the current injected at that instant; the return junction share is given only where the accounting is within it and the junction current does not exceed the injected current.

| Corner | Injected | Driven channel | Driven junction | Return channel | Return junction | Return trigger PFET junction | Other | Other / injected | Within tolerance | Return junction share |
|---|---|---|---|---|---|---|---|---|---|---|
| `ff/novdd/-40C` | 1330.00 | 1329.77 | -0.00 | 127.76 | 1202.24 | 0.00 | -0.00 | 0.0 % | yes | 90.4 % |
| `ff/novdd/125C` | 1330.00 | 1329.61 | -0.00 | 64.80 | 1265.20 | 0.00 | -0.00 | 0.0 % | yes | 95.1 % |
| `ff/novdd/25C` | 1330.00 | 1329.70 | -0.00 | 101.81 | 1228.19 | 0.00 | 0.00 | 0.0 % | yes | 92.3 % |
| `fs/novdd/-40C` | 1330.00 | 1329.87 | -0.00 | 119.28 | 1210.72 | 0.00 | 0.00 | 0.0 % | yes | 91.0 % |
| `fs/novdd/125C` | 1330.00 | 1329.70 | -0.00 | 62.89 | 1267.11 | 0.00 | 0.00 | 0.0 % | yes | 95.3 % |
| `fs/novdd/25C` | 1330.00 | 1329.80 | -0.00 | 95.28 | 1234.72 | 0.00 | 0.00 | 0.0 % | yes | 92.8 % |
| `sf/novdd/-40C` | 1330.00 | 1329.86 | -0.00 | 70.45 | 1259.55 | 0.00 | 0.00 | 0.0 % | yes | 94.7 % |
| `sf/novdd/125C` | 1330.00 | 1329.53 | -0.00 | 25.85 | 1304.15 | 0.00 | 0.00 | 0.0 % | yes | 98.1 % |
| `sf/novdd/25C` | 1330.00 | 1329.77 | -0.00 | 54.79 | 1275.21 | 0.00 | -0.00 | 0.0 % | yes | 95.9 % |
| `ss/novdd/-40C` | 1330.00 | 1329.83 | -0.00 | 63.29 | 1266.71 | 0.00 | -0.00 | 0.0 % | yes | 95.2 % |
| `ss/novdd/125C` | 1330.00 | 1329.34 | -0.00 | 24.34 | 1305.66 | 0.00 | -0.00 | 0.0 % | yes | 98.2 % |
| `ss/novdd/25C` | 1330.00 | 1329.71 | -0.00 | 50.17 | 1279.83 | 0.00 | -0.00 | 0.0 % | yes | 96.2 % |
| `typical/novdd/-40C` | 1330.00 | 1329.90 | -0.00 | 93.99 | 1236.01 | 0.00 | -0.00 | 0.0 % | yes | 92.9 % |
| `typical/novdd/125C` | 1330.00 | 1329.72 | -0.00 | 43.83 | 1286.17 | 0.00 | 0.00 | 0.0 % | yes | 96.7 % |
| `typical/novdd/25C` | 1330.00 | 1329.84 | -0.00 | 74.68 | 1255.32 | 0.00 | -0.00 | 0.0 % | yes | 94.4 % |

Largest |other| / injected: 0.0 %; within the 2% tolerance the injected current is accounted for at all 15 corners.

### `VDD` pulsed, `DVDD` return

Voltages are peaks over the window, in V. Single-rail peaks: `VDD` from `esd_core_rail` in `records/20261223T101227Z`, `DVDD` from `esd_rail` in `records/20261028T182957Z`. The return supply is below ground here and above it in its single-rail deck, so only magnitudes compare.

| Corner | VDD to DVDD | VDD above ground | VDD single-rail | DVDD below ground | DVDD single-rail | Peak at (ns) |
|---|---|---|---|---|---|---|
| `ff/novdd/-40C` | 3.582 | 2.619 | 2.615 | 1.035 | 3.774 | 111.00 |
| `ff/novdd/125C` | 3.985 | 3.119 | 3.116 | 0.866 | 4.154 | 111.00 |
| `ff/novdd/25C` | 3.751 | 2.778 | 2.773 | 0.973 | 3.901 | 111.00 |
| `fs/novdd/-40C` | 3.924 | 2.961 | 2.960 | 1.035 | 4.231 | 1.50 |
| `fs/novdd/125C` | 4.091 | 3.226 | 3.222 | 0.866 | 4.366 | 111.00 |
| `fs/novdd/25C` | 3.876 | 2.990 | 2.990 | 0.973 | 4.321 | 1.50 |
| `sf/novdd/-40C` | 3.770 | 2.780 | 2.780 | 1.034 | 4.473 | 111.00 |
| `sf/novdd/125C` | 4.250 | 3.385 | 3.384 | 0.865 | 5.054 | 111.00 |
| `sf/novdd/25C` | 3.973 | 3.001 | 2.997 | 0.972 | 4.580 | 111.00 |
| `ss/novdd/-40C` | 4.061 | 3.089 | 3.097 | 1.034 | 4.939 | 1.50 |
| `ss/novdd/125C` | 4.358 | 3.494 | 3.492 | 0.864 | 5.390 | 11.00 |
| `ss/novdd/25C` | 4.056 | 3.099 | 3.105 | 0.972 | 5.004 | 11.00 |
| `typical/novdd/-40C` | 3.835 | 2.865 | 2.865 | 1.035 | 4.336 | 1.50 |
| `typical/novdd/125C` | 4.138 | 3.273 | 3.272 | 0.865 | 4.657 | 111.00 |
| `typical/novdd/25C` | 3.874 | 2.902 | 2.899 | 0.973 | 4.437 | 111.00 |

Currents at the peak of the voltage between the supplies, in mA. `other` = injected minus the three listed return-side branches: every other device and all displacement (capacitive) current, not separated (negative: the listed branches sum to more than the injected current). The accounting tolerance is 2% of the current injected at that instant; the return junction share is given only where the accounting is within it and the junction current does not exceed the injected current.

| Corner | Injected | Driven channel | Driven junction | Return channel | Return junction | Return trigger PFET junction | Other | Other / injected | Within tolerance | Return junction share |
|---|---|---|---|---|---|---|---|---|---|---|
| `ff/novdd/-40C` | 1330.00 | 1314.00 | -0.00 | 37.05 | 1292.95 | 0.00 | -0.00 | 0.0 % | yes | 97.2 % |
| `ff/novdd/125C` | 1330.00 | 1309.24 | -0.00 | 23.07 | 1306.93 | 0.00 | -0.01 | 0.0 % | yes | 98.3 % |
| `ff/novdd/25C` | 1330.00 | 1311.78 | -0.00 | 29.56 | 1300.45 | 0.00 | -0.01 | 0.0 % | yes | 97.8 % |
| `fs/novdd/-40C` | 66.45 | 24.62 | -0.00 | 29.76 | 44.84 | 0.00 | -8.15 | 12.3 % | **no** | - |
| `fs/novdd/125C` | 1330.00 | 1312.67 | -0.00 | 19.19 | 1310.82 | 0.00 | -0.01 | 0.0 % | yes | 98.6 % |
| `fs/novdd/25C` | 66.44 | 22.08 | -0.00 | 23.64 | 53.08 | 0.00 | -10.27 | 15.5 % | **no** | - |
| `sf/novdd/-40C` | 1330.00 | 1322.80 | -0.00 | 9.66 | 1320.36 | 0.00 | -0.02 | 0.0 % | yes | 99.3 % |
| `sf/novdd/125C` | 1330.00 | 1317.72 | -0.00 | 5.42 | 1324.59 | 0.00 | -0.01 | 0.0 % | yes | 99.6 % |
| `sf/novdd/25C` | 1330.00 | 1320.48 | -0.00 | 8.01 | 1322.00 | 0.00 | -0.02 | 0.0 % | yes | 99.4 % |
| `ss/novdd/-40C` | 66.45 | 13.65 | -0.00 | 6.85 | 72.34 | 0.00 | -12.75 | 19.2 % | **no** | - |
| `ss/novdd/125C` | 1329.99 | 1319.67 | -0.00 | 5.35 | 1329.59 | 0.01 | -4.96 | 0.4 % | yes | 100.0 % |
| `ss/novdd/25C` | 1330.00 | 1322.80 | -0.00 | 6.41 | 1333.85 | 0.00 | -10.26 | 0.8 % | yes | - |
| `typical/novdd/-40C` | 66.47 | 23.79 | -0.00 | 17.32 | 62.02 | 0.00 | -12.87 | 19.4 % | **no** | - |
| `typical/novdd/125C` | 1330.00 | 1315.55 | -0.00 | 10.59 | 1319.41 | 0.00 | -0.01 | 0.0 % | yes | 99.2 % |
| `typical/novdd/25C` | 1330.00 | 1318.30 | -0.00 | 14.72 | 1315.29 | 0.00 | -0.02 | 0.0 % | yes | 98.9 % |

Largest |other| / injected: 19.4 %; within the 2% tolerance the injected current is **NOT accounted for** at 4 of 15 corners (marked `no`).

Currents at 110n, the end of the full-current plateau, in mA. `other` = injected minus the three listed return-side branches: every other device and all displacement (capacitive) current, not separated (negative: the listed branches sum to more than the injected current). The accounting tolerance is 2% of the current injected at that instant; the return junction share is given only where the accounting is within it and the junction current does not exceed the injected current.

| Corner | Injected | Driven channel | Driven junction | Return channel | Return junction | Return trigger PFET junction | Other | Other / injected | Within tolerance | Return junction share |
|---|---|---|---|---|---|---|---|---|---|---|
| `ff/novdd/-40C` | 1330.00 | 1314.04 | -0.00 | 37.05 | 1292.95 | 0.00 | -0.00 | 0.0 % | yes | 97.2 % |
| `ff/novdd/125C` | 1330.00 | 1309.27 | -0.00 | 23.07 | 1306.93 | 0.00 | 0.00 | 0.0 % | yes | 98.3 % |
| `ff/novdd/25C` | 1330.00 | 1311.81 | -0.00 | 29.56 | 1300.43 | 0.00 | 0.01 | 0.0 % | yes | 97.8 % |
| `fs/novdd/-40C` | 1330.00 | 1317.65 | -0.00 | 31.50 | 1298.50 | 0.00 | 0.00 | 0.0 % | yes | 97.6 % |
| `fs/novdd/125C` | 1330.00 | 1312.69 | -0.00 | 19.19 | 1310.81 | 0.00 | -0.00 | 0.0 % | yes | 98.6 % |
| `fs/novdd/25C` | 1330.00 | 1315.41 | -0.00 | 25.07 | 1304.93 | 0.00 | 0.00 | 0.0 % | yes | 98.1 % |
| `sf/novdd/-40C` | 1330.00 | 1322.83 | -0.00 | 9.66 | 1320.34 | 0.00 | 0.00 | 0.0 % | yes | 99.3 % |
| `sf/novdd/125C` | 1330.00 | 1317.74 | -0.00 | 5.42 | 1324.57 | 0.00 | 0.00 | 0.0 % | yes | 99.6 % |
| `sf/novdd/25C` | 1330.00 | 1320.51 | -0.00 | 8.01 | 1321.98 | 0.00 | 0.01 | 0.0 % | yes | 99.4 % |
| `ss/novdd/-40C` | 1330.00 | 1325.29 | -0.00 | 7.49 | 1322.51 | 0.00 | 0.00 | 0.0 % | yes | 99.4 % |
| `ss/novdd/125C` | 1330.00 | 1320.16 | -0.00 | 4.22 | 1325.78 | 0.00 | -0.00 | 0.0 % | yes | 99.7 % |
| `ss/novdd/25C` | 1330.00 | 1323.07 | -0.00 | 6.37 | 1323.63 | 0.00 | 0.00 | 0.0 % | yes | 99.5 % |
| `typical/novdd/-40C` | 1330.00 | 1320.68 | -0.00 | 18.52 | 1311.48 | 0.00 | -0.00 | 0.0 % | yes | 98.6 % |
| `typical/novdd/125C` | 1330.00 | 1315.57 | -0.00 | 10.60 | 1319.40 | 0.00 | 0.00 | 0.0 % | yes | 99.2 % |
| `typical/novdd/25C` | 1330.00 | 1318.32 | -0.00 | 14.72 | 1315.28 | 0.00 | -0.00 | 0.0 % | yes | 98.9 % |

Largest |other| / injected: 0.0 %; within the 2% tolerance the injected current is accounted for at all 15 corners.

### Left out of these decks

- Metal and substrate resistance between the pads, which would add to the voltages.
- N-well-to-substrate diodes (the PFET wells on each supply): the netlists have none.
- The GPIO cells and every other pad of a ring, which also sit on `DVDD` and `VDD`.
- The substrate diodes are not netlist elements: they are the BSIM4 drain junctions inside the clamp FETs, so their current is read as the FET's `ibd`.

No limit applies to this path; these are reported values of simulated behaviour, not an ESD rating.

## Negative controls: ONE corner only, run locally

Voltage between the supplies at 110n, in V, at `typical/novdd/25C`. These are **not** a 15-corner result: the fleet refused both control submits (`batch_no_capacity`). They were run with `klt sim --backend local` (klt 0.10.12.dev16+g9ff9a5764e1a, ngspice-47, models not staged per job), so they are not strictly comparable with the batch rows. The `As drawn` column is this record's batch result at the same corner. Artifacts: `controls-local/`; history: `NOTE.md` and `superseded/`.

| Pulsed | As drawn | FET removed | Junction removed |
|---|---|---|---|
| `DVDD` | 4.851 | 5.982 | 5.948 |
| `VDD` | 3.873 | 5.163 | 5.277 |

## Reading the rows


## Open questions for a decision record

These are questions this bench raises and cannot answer. None is a limit, none is written into `spec/`, and nothing below was relaxed to make a row pass.

- **Latch-up is not fully covered by this bench.** A quiescent rail current back at its pre-pulse value is evidence the clamp released, not proof that no parasitic structure latched: the pad-side latch-up and guard-ring rules remain a klt deck gap (klayout-tools#3793, DR-0003 Amendment 1 item 3), so there is no rule check to pair with this measurement.

## Requests

| Request | Status | Job | Runner klt | ngspice |
|---|---|---|---|---|
| `esd_cross_domain` | pass | `klt-sim-7b03af3fadbf` | `0.10.0` | `47` |
