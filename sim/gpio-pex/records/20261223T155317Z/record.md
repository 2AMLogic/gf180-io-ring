# gpio cell: device-only control of the post-layout delta, 20261223T155317Z

The grid record's `klt pex` requests, run again with klt's `--device-only-leg`: a third, parasitic-free extraction (the same devices and junction areas, no R or C cards) is simulated beside the schematic and the extracted leg, so every delta row also carries how much of it is device representation (schematic to parasitic-free) and how much is parasitics (parasitic-free to extracted). It is a control for the per-row explanations of the grid record that cites it; these reports are not cited as T1 item 7 evidence. Pre-silicon simulation: no cell is ESD-rated or qualified.

## What ran

- Command: `sim/gpio-pex/run.sh --device-only-leg --only edges_5v --only edges_3v3 --only xfer_5v --only xfer_3v3 --only cap_5v --only cap_3v3 --only esd_pad` (each leg is its own `klt sim` job on the Spot fleet); record `20261223T155317Z`.
- Repository commit of the cold start: not recorded (the runner that made this record wrote no `origin.txt`); the reports pin the layout, the requests and the tool instead. The run read `layout/gf180_io_ring.gds` with sha256 `sha256:6d38fffb4df36d2907f107f27dc0b7e781fc4b52562ee7e71663ce9264cd866c`, equal to every report's `provenance.input.content_hash` and to the file on disk at collect time.
- Client: klt 0.10.0 (`klayout-tools==0.10.0`, commit `9152898a2cde84ba0ec2d95b1053ba3274053108`), KLayout 0.30.14 on the submitting host; the client extracts the netlist and submits each leg as its own batch job.
- PDK: variant `gf180mcuD`, `open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b`, through `--pdk-root`; deck `gf180mcu` `sha256:09232d1d451d53937b8796d243788049c5f3b124531b0d089f9e37b1fe1c5ea9`, options `{"metal_top": "9K", "mim_cap": "cap_mim_2f0_m4m5_noshield", "parasitic_corner": "nominal", "poly_res": "1k"}`.
- Extracted netlist: sha256 `sha256:3596d268a10cbc402a3632b70e183860424799d9729822a4cf4724cf9728df76`, the same in every report (one cell, extracted once per request); 96 devices, 33 nets; `.SUBCKT gpio A DVDD DVSS IE OE PAD PD PU VDD Y VSS`. Parasitic-free netlist (`--device-only-leg`): `sim/gpio-pex/records/20261223T155317Z/pex/edges_5v.device-only.spice`, sha256 `sha256:85577406072da8083ebe2a1202b56c2f95113fc2b64fee3731e819ca74de3fe5`, 97 device cards, `device_cards_match` True; hashed here as `sha256:85577406072da8083ebe2a1202b56c2f95113fc2b64fee3731e819ca74de3fe5`.
- Re-submitted in this record after an earlier attempt failed. Each earlier report or error envelope, and its stderr, is under `superseded/`. `edges_3v3` (2 attempts), `esd_pad`: the device-only leg produced no value; klt names no cause for a third leg that did not run (klayout-tools#10787); `edges_5v` (2 attempts): the instance-metadata credential lookup failed on the submitting host (`No credentials found in credential_source referenced in profile batch-runner-submit`); `xfer_3v3` (2 attempts): the instance-metadata credential lookup failed on the submitting host (`No credentials found in credential_source referenced in profile batch-runner-submit`); batch backend failed: client terminated by SIGTERM while waiting on job klt-sim-62c210965040 (region us-east-1); the remote job is left running -- the fleet has no cancel; `xfer_5v` (2 attempts): the instance-metadata credential lookup failed on the submitting host (`No credentials found in credential_source referenced in profile batch-runner-submit`); the device-only leg produced no value; klt names no cause for a third leg that did not run (klayout-tools#10787).

## Requests

| Request | Rows | Schematic job | Device-only job | Extracted job | Runner klt | Runner ngspice |
|---|---|---|---|---|---|---|
| `edges_5v` | pass (270 pass, 0 fail, 0 error) | `klt-sim-1f5ba11c85ec` m6i.4xlarge, us-east-1d; queued 38 s, ran 16 s, exit 0 | no device-only leg | `klt-sim-c032d591b026` c7i.4xlarge, us-east-1c; queued 35 s, ran 28 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `edges_3v3` | pass (270 pass, 0 fail, 0 error) | `klt-sim-7dd2cd74124c` c7i.4xlarge, us-east-1c; queued 35 s, ran 18 s, exit 0 | no device-only leg | `klt-sim-5a948e25a487` c7i.4xlarge, us-east-1c; queued 41 s, ran 26 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `xfer_5v` | pass (405 pass, 0 fail, 0 error) | `klt-sim-55a776c9e4a9` m6i.4xlarge, us-east-1d; queued 36 s, ran 27 s, exit 0 | no device-only leg | `klt-sim-653695d2a516` m6i.4xlarge, us-east-1d; queued 45 s, ran 41 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `xfer_3v3` | pass (405 pass, 0 fail, 0 error) | `klt-sim-c5f0a53dfb3e` m6i.4xlarge, us-east-1c; queued 36 s, ran 32 s, exit 0 | no device-only leg | `klt-sim-4130d0c4354a` m6i.4xlarge, us-east-1c; queued 39 s, ran 37 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `cap_5v` | pass (135 pass, 0 fail, 0 error) | `klt-sim-fcacecf95377` m6i.4xlarge, us-east-1d; queued 39 s, ran 12 s, exit 0 | no device-only leg | `klt-sim-8d362ef052dc` m6i.4xlarge, us-east-1c; queued 35 s, ran 14 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `cap_3v3` | pass (135 pass, 0 fail, 0 error) | `klt-sim-00265351103c` m6i.4xlarge, us-east-1c; queued 40 s, ran 29 s, exit 0 | no device-only leg | `klt-sim-967dc0689901` m6i.4xlarge, us-east-1c; queued 37 s, ran 13 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `esd_pad` | pass (60 pass, 0 fail, 0 error) | `klt-sim-828be5a406bc` m6i.4xlarge, us-east-1c; queued 69 s, ran 47 s, exit 0 | no device-only leg | `klt-sim-8385421783f7` m6i.4xlarge, us-east-1a; queued 52 s, ran 15 s, exit 0 | 0.10.0 (match) | ngspice-47 |

## Per-row split

`Delta` is schematic to extracted, as in the grid record; the two other columns are klt's own split of it (`representation_delta_pct`, `parasitic_delta_pct`), over the row's points.

| Row | Parameter | Delta (%) | Device representation (%) | Parasitics (%) | Device-only leg |
|---|---|---|---|---|---|
| `cap_3v3` | PAD capacitance, input mode, 1 MHz | +46.843 to +60.206 (median +52.425) | +8.333 to +10.406 (median +9.026) | +35.478 to +45.157 (median +39.459) | 0 of 135 fail |
| `cap_5v` | PAD capacitance, input mode, 1 MHz | +48.799 to +89.782 (median +54.708) | +7.568 to +17.442 (median +8.740) | +38.193 to +66.442 (median +42.284) | 0 of 135 fail |
| `esd_pad_dn` | pad clamp from DVSS, forward drop at the 1.33 A stress current | +31.810 to +36.757 (median +34.488) | -21.174 to -14.191 (median -16.961) | +59.373 to +67.216 (median +61.958) | 0 of 15 fail |
| `esd_pad_up` | pad clamp to DVDD, forward drop at the 1.33 A stress current | -0.278 to +4.215 (median +2.516) | -13.633 to -7.830 (median -9.966) | +13.064 to +15.474 (median +13.863) | 0 of 15 fail |
| `fall_3v3` | fall 90-10 % into 15 pF | +2.122 to +3.151 (median +2.548) | +0.234 to +0.563 (median +0.353) | +1.864 to +2.596 (median +2.162) | 0 of 135 fail |
| `fall_5v` | fall 90-10 % into 15 pF | +2.111 to +2.821 (median +2.412) | +0.205 to +0.415 (median +0.284) | +1.864 to +2.443 (median +2.114) | 0 of 135 fail |
| `hyst_3v3` | hysteresis Vt+ - Vt- | -0.294 to +0.534 (median +0.054) | -0.453 to +0.545 (median +0.023) | -0.511 to +0.460 (median +0.040) | 0 of 135 fail |
| `hyst_5v` | hysteresis Vt+ - Vt- | -0.617 to +0.479 (median -0.061) | -0.492 to +0.400 (median +0.022) | -0.451 to +0.443 (median -0.074) | 0 of 135 fail |
| `rise_3v3` | rise 10-90 % into 15 pF | +1.725 to +2.200 (median +1.924) | +0.228 to +0.357 (median +0.267) | +1.473 to +1.860 (median +1.639) | 0 of 135 fail |
| `rise_5v` | rise 10-90 % into 15 pF | +1.847 to +2.343 (median +2.029) | +0.204 to +0.331 (median +0.252) | +1.612 to +2.022 (median +1.765) | 0 of 135 fail |
| `vih_3v3` | VIH as upper trip Vt+ (reads high from the limit) | -0.087 to +0.103 (median +0.005) | -0.083 to +0.156 (median +0.003) | -0.152 to +0.100 (median +0.002) | 0 of 135 fail |
| `vih_5v` | VIH as upper trip Vt+ (reads high from the limit) | -0.027 to +0.131 (median -0.001) | -0.131 to +0.111 (median +0.001) | -0.110 to +0.131 (median -0.003) | 0 of 135 fail |
| `vil_3v3` | VIL as lower trip Vt- (reads low up to the limit) | -0.197 to +0.201 (median -0.017) | -0.244 to +0.215 (median -0.006) | -0.193 to +0.243 (median -0.011) | 0 of 135 fail |
| `vil_5v` | VIL as lower trip Vt- (reads low up to the limit) | -0.025 to +0.239 (median +0.018) | -0.052 to +0.186 (median -0.006) | -0.022 to +0.068 (median +0.024) | 0 of 135 fail |

Report-only context (`results.tsv`): `vf_dn_1ma` representation -0.517 %, parasitics +0.148 %; `vf_up_1ma` representation -1.223 %, parasitics +0.155 %.

## Files

- `pex/<request>.json`: the `klt pex` report with its three legs, as the run wrote it.
- `pex/<request>.spice`, `pex/<request>.device-only.spice`: the extracted and the parasitic-free netlist the legs simulated.
- `requests/`: the selected request, its testbench body and the DUT header copy.

## Reproducing

```sh
sim/gpio-pex/run.sh --device-only-leg --only edges_5v --only edges_3v3 --only xfer_5v --only xfer_3v3 --only cap_5v --only cap_3v3 --only esd_pad
python3 -I sim/gpio-pex/collect.py sim/gpio-pex/records/20261223T155317Z spec/io-ring.md
```

