# GPIO header and wrapper comparison

The local `vol_5v` probe for #217 passed on both schematic representations at
`typical/novdd/25C`. All nine schematic voltages and all nine extracted voltages
matched their respective wrapper baselines exactly at the precision klt reported.

## Reproducing the comparison

Use the wrapper generator from `499015f` and the header generator from `88e53ff`.
Use this PR's `sim/gpio-pex/run.sh` in both checkouts. The old runner passed the
design pin order to klt 0.9.2. On both original revisions the reports showed
`pin_order_mismatch` and the extracted leg produced zero values. The corrected
runner takes `--pins` from the generated `.subckt gpio` on each revision.
Both supplied `A,DVDD,DVSS,IE,OE,PAD,PD,PU,VDD,Y,VSS` with `--tie-declared-pins`.

```sh
KLT_CLIENT="uvx --from klayout-tools==0.9.2 klt" sim/gpio-pex/run.sh --probe
```

Both runs used ngspice 47, KLayout 0.30.14 and gf180mcuD at open_pdks
`c6d73a35f524070e85faff4a6a9eef49553ebc2b`. The scratch checkouts used
the same `sim/pdk.json` search root for the pinned Volare release.
`check_env.sh` selected that model directory and klt reported gf180mcuD
from `--pdk-root`. Neither run emitted a duplicate-PDK warning.

As a control, the default klt 0.9.0 produced the same extracted netlist hash
with the original wrapper runner and with the corrected header runner. Both
0.9.0 probes stopped at the line-305 diode error documented in #61.

## Measurements

| Spec row | Wrapper schematic (V) | Header schematic (V) | Wrapper extracted (V) | Header extracted (V) |
| --- | ---: | ---: | ---: | ---: |
| vol_d0v0 | 0.1633215 | 0.1633215 | 0.1657454 | 0.1657454 |
| vol_d0v1 | 0.1633215 | 0.1633215 | 0.1657454 | 0.1657454 |
| vol_d0v2 | 0.1633215 | 0.1633215 | 0.1657454 | 0.1657454 |
| vol_d1v0 | 0.1523869 | 0.1523869 | 0.1547968 | 0.1547968 |
| vol_d1v1 | 0.1523869 | 0.1523869 | 0.1547968 | 0.1547968 |
| vol_d1v2 | 0.1523869 | 0.1523869 | 0.1547968 | 0.1547968 |
| vol_d2v0 | 0.1445476 | 0.1445476 | 0.1469478 | 0.1469478 |
| vol_d2v1 | 0.1445476 | 0.1445476 | 0.1469478 | 0.1469478 |
| vol_d2v2 | 0.1445476 | 0.1445476 | 0.1469478 | 0.1469478 |

Both klt runs exited 0 with nine passing rows, empty corner diagnostics on both legs
and `pin_order_mismatch: null`. The request, testbench and extracted netlist hashes
match across runs. The schematic netlist hashes differ. [Wrapper report](wrapper-vol_5v.json) · [Header report](header-vol_5v.json)

The reports expose the nine `vol_d*v*` measurement names. Each request measures
a top-level pad node, from `v(pad_d0v0)` through `v(pad_d2v2)`. No measurement
or diagnostic refers to an internal GPIO instance path. The wrapper report lists
`gpio_design` as a reference-only model. The header report lists the same model
set on both legs and reports only instance-count differences (`count_only`).
The item-7 grid belongs to #20.
