# gpio cell: the item-5 spec suite on the extracted netlist, 20261223T142540Z (T1 item 7)

The item-5 GPIO spec suite (`sim/gpio-corners`, unchanged) re-run by `klt pex` on the netlist extracted from `layout/gf180_io_ring.gds`, as a per-corner, per-row schematic-vs-extracted delta. Pre-silicon simulation of a lumped-RC extraction: results are measurements, not ratings. No cell here is ESD-rated or qualified; the ESD row is simulated clamp behaviour only.

## Verdict

**Every limited row meets its limit on both legs.** 19 requests, 3034 delta rows, none errored; `body_bias.status` is `biased`. This record is citable as T1 item 7 evidence (`cite.py`).

## What ran

- Command: `sim/gpio-pex/run.sh` (each leg is its own `klt sim` job on the Spot fleet); record `20261223T142540Z`.
- Repository commit of the cold start: not recorded (the runner that made this record wrote no `origin.txt`); the reports pin the layout, the requests and the tool instead. The run read `layout/gf180_io_ring.gds` with sha256 `sha256:6d38fffb4df36d2907f107f27dc0b7e781fc4b52562ee7e71663ce9264cd866c`, equal to every report's `provenance.input.content_hash` and to the file on disk at collect time.
- Client: klt 0.10.0 (`klayout-tools==0.10.0`, commit `9152898a2cde84ba0ec2d95b1053ba3274053108`), KLayout 0.30.14 on the submitting host; the client extracts the netlist and submits each leg as its own batch job.
- PDK: variant `gf180mcuD`, `open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b`, through `--pdk-root`; deck `gf180mcu` `sha256:09232d1d451d53937b8796d243788049c5f3b124531b0d089f9e37b1fe1c5ea9`, options `{"metal_top": "9K", "mim_cap": "cap_mim_2f0_m4m5_noshield", "parasitic_corner": "nominal", "poly_res": "1k"}`.
- Extracted netlist: sha256 `sha256:3596d268a10cbc402a3632b70e183860424799d9729822a4cf4724cf9728df76`, the same in every report (one cell, extracted once per request); 96 devices, 33 nets; `.SUBCKT gpio A DVDD DVSS IE OE PAD PD PU VDD Y VSS`.
- Re-submitted in this record after an earlier attempt failed. Each earlier report or error envelope, and its stderr, is under `superseded/`. `cap_3v3` (3 attempts), `pulldown_3v3_nominal`, `pulldown_5v`, `pullup_3v3`, `pullup_3v3_nominal`, `pullup_5v_nominal` (2 attempts), `voh_3v3`, `xfer_5v`: the instance-metadata credential lookup failed on the submitting host (`No credentials found in credential_source referenced in profile batch-runner-submit`); `vol_5v`: `batch_no_capacity`: capacity wait budget of 600s exhausted after 6 launch attempt(s).

## Known limitation (quoted from spec/io-ring.md, section PVT corners; DR-0002)

> **Known limitation, measured.** The five MOS process sections in the pinned
> gf180mcuD model set corner-specific parameters before loading the shared
> 5/6 V FET cards. The five-process sweeps therefore exercise modeled variation
> on the 5 V I/O path as well as on the 3.3 V path. At `fs` and `sf` the MOS
> devices skew while the benches use typical passive sections. How well the
> modeled thick-oxide spread covers silicon remains unverified. Record this
> limitation and retain the explicit thick-oxide margin (DR-0002 Amendment 1).

## Device-body bias (`body_bias`, verbatim)

```json
{
  "status": "biased",
  "unbiased_device_count": 0,
  "unbiased_nets": [],
  "unbiased_pmos_body_nets": []
}
```

Every device body is on a named net with a DC path: there is no anonymous, deck-synthesized body net. `DVSS` and `VSS` are one extracted net through the shared p-substrate; `--tie-declared-pins` binds it to both declared pins (`Rtie_VSS`), so the extracted subcircuit keeps the schematic's eleven pins. `klt signoff` repeats this block on the item-7 citation and does not grade on it.

## Device representation (not R/C)

- `model_mismatch.kind` is `count_only`: the same models on both legs, but the schematic's `XMP_drv` (W = 80 um, nf = 16, m = 2) and `XMN_drv` (W = 60 um, nf = 12, m = 1) are 32 and 12 fingers on the extracted leg (W = 5 um each).
- Each extracted finger carries its own junction geometry from the layout: AD = AS = 1.55 or 3.1 um2 for a driver pfet and 1.55 or 3.1 um2 for a driver nfet (the larger value is the outer diffusion of each end finger). The schematic declares ad = 7.2 um2 and as = 8.1 um2 for the whole `XMP_drv`, 5.4 and 6.3 um2 for `XMN_drv`: 0.45 um2 per nfet finger.
- `instance_params_not_carried`: {"diode_nd2ps_06v0": ["area", "m", "pj"], "diode_pd2nw_06v0": ["area", "m", "pj"], "nfet_03v3": ["m", "nf", "nrd", "nrs", "sa", "sb", "sd"], "nfet_06v0": ["m", "nf", "nrd", "nrs", "sa", "sb", "sd"], "pfet_03v3": ["m", "nf", "nrd", "nrs", "sa", "sb", "sd"], "pfet_06v0": ["m", "nf", "nrd", "nrs", "sa", "sb", "sd"]}. The extracted cards leave these call-site parameters at the PDK subcircuit's defaults (nrd = nrs = 0, nf = 1, m = 1); the schematic sets nrd = nrs = 0.18u / W.

## Extraction model (`extraction.model`, verbatim)

- **capacitance**: net-to-ground for every net's own (non-coupled) area/perimeter, plus net-to-net for the vertical-overlap coupling `coupling` describes below -- a coupled net pair gets a direct capacitor between their two hub nodes, not just capacitors to the deck's ground/substrate net
- **coupling**: vertical overlap (crossover) unconditionally -- where one net's conductor on an adjacent metal level sits directly over another *distinct* net's conductor, that overlap area is charged between the two nets instead of to ground (issue #760) -- plus lateral (same-layer, sidewall) coupling, but only for a net pair naming one of the caller's declared `--critical-net` nets (issue #976): facing-edge length within that layer's own minimum-spacing lookback is charged between the two nets, *additively* (not deducted from either net's substrate fringe term, unlike the vertical case -- a known simplification). Any same-layer pair with neither side named `--critical-net`, and fringe shielding in general, are still not modelled
- **resistance**: single lumped series resistance per net, distributed as a star across that net's device terminals (issue #592) -- not a per-segment, distributed RC ladder, *unless* `--distributed-rc` names this net via `--critical-net` (issue #977, Epic #709 Phase 2b): then the net's terminals are ordered along their approximate physical spread and its total R/C is broken into a chain of per-segment resistors (segment length proportional to inter-terminal distance) with a ground capacitor at each terminal node (proportional to its adjacent segment length/2), instead of one star hub -- still an approximation (terminal position is a device-placement proxy, not true per-segment routing geometry), but a strictly finer-grained one than the single-hub star
- **frequency**: quasi-static -- one frequency-independent R and C per net; no skin effect, no distributed transmission-line behavior

`parasitic_integrity`: 33 nets checked, 0 with findings (open nets 0, islands 0, orphan nodes 0, suspicious resistors 0, short candidates 0, capacitance mismatches 0). `critical_nets` [], `distributed_rc` False: no lateral coupling and no distributed RC.

## Extracted parasitics by net

| Net | C to ground (fF) | Coupled to (fF) | Terminals | Leg R min (ohm) | Leg R max (ohm) |
|---|---:|---|---:|---:|---:|
| `DVSS` | 281.77 | `DVDD` 29.30, `PAD` 14.96, `VDD` 2.04, `A` 0.89 | 73 | 0.954 | 7.387 |
| `DVDD` | 248.78 | `DVSS` 29.30, `PAD` 4.42, `VDD` 1.38, `A` 0.52 | 95 | 1.141 | 5.955 |
| `PAD` | 172.81 | `DVSS` 14.96, `DVDD` 4.42, `ng` 0.03, `sb` 0.03 | 52 | 0.402 | 11.207 |
| `VDD` | 51.97 | `DVSS` 2.04, `DVDD` 1.38, `A` 0.16, `OE` 0.14 | 17 | 2.720 | 12.827 |
| `pg` | 18.79 | `DVDD` 0.07, `DVSS` 0.06, `nn` 0.01, `PAD` 0.01 | 35 | 5.847 | 86.450 |
| `PD` | 18.52 | `DVSS` 0.76, `DVDD` 0.48, `VDD` 0.12, `PU` 0.04 | 3 | 31.421 | 70.836 |
| `PU` | 17.90 | `DVSS` 0.71, `DVDD` 0.48, `VDD` 0.13, `PD` 0.04 | 3 | 30.897 | 69.699 |
| `OE` | 16.96 | `DVSS` 0.72, `DVDD` 0.49, `VDD` 0.14, `A` 0.03 | 3 | 30.157 | 68.035 |
| `A` | 16.36 | `DVSS` 0.89, `DVDD` 0.52, `VDD` 0.16, `OE` 0.03 | 3 | 29.776 | 67.189 |
| `ng` | 13.25 | `DVSS` 0.12, `DVDD` 0.05, `PAD` 0.03, `oe_sb` 0.01 | 15 | 11.643 | 94.893 |
| `sb` | 12.22 | `DVDD` 0.27, `DVSS` 0.25, `PAD` 0.03, `a_s` 0.03 | 6 | 18.764 | 26.760 |
| `a_s` | 10.38 | `DVSS` 0.29, `oe_s` 0.09, `DVDD` 0.07, `a_sb` 0.07 | 7 | 16.169 | 25.845 |
| `PDb` | 10.23 | `DVSS` 0.72, `DVDD` 0.51, `pd_sb` 0.03, `pu_s` 0.03 | 3 | 13.631 | 30.703 |
| `PUb` | 9.98 | `DVSS` 0.74, `DVDD` 0.49, `oe_s` 0.03, `oe_sb` 0.03 | 3 | 13.417 | 30.249 |
| `Y` | 9.98 | `VDD` 0.05, `PD` 0.03, `IE` 0.03, `PU` 0.03 | 2 | 15.239 | 15.239 |
| `OEb` | 9.86 | `DVSS` 0.73, `DVDD` 0.51, `ynor` 0.05, `a_s` 0.03 | 3 | 13.300 | 29.989 |
| `ynor` | 9.78 | `DVSS` 0.63, `DVDD` 0.24, `VDD` 0.11, `IE` 0.05 | 5 | 12.755 | 23.464 |
| `Ab` | 9.44 | `DVSS` 0.87, `DVDD` 0.49, `VDD` 0.04, `a_sb` 0.01 | 3 | 13.063 | 29.472 |
| `IE` | 9.11 | `DVSS` 0.05, `ynor` 0.05, `VDD` 0.04, `Y` 0.03 | 2 | 40.671 | 40.671 |
| `oe_sb` | 8.72 | `DVDD` 0.09, `DVSS` 0.08, `oe_s` 0.08, `a_s` 0.03 | 5 | 13.776 | 25.458 |
| `IEb` | 8.72 | `DVSS` 0.13, `VDD` 0.05, `ynor` 0.02 | 4 | 16.474 | 21.012 |
| `oe_s` | 7.91 | `DVDD` 0.12, `a_s` 0.09, `oe_sb` 0.08, `DVSS` 0.08 | 5 | 13.960 | 23.785 |
| `pd_s` | 7.37 | `DVSS` 0.08, `DVDD` 0.07, `pd_sb` 0.07, `a_s` 0.01 | 4 | 42.786 | 87.869 |
| `sn` | 6.23 | `PAD` 0.03, `a_s` 0.02, `oe_s` 0.02, `oe_sb` 0.02 | 3 | 4.240 | 9.531 |
| `pu_sb` | 6.11 | `DVDD` 0.09, `DVSS` 0.07, `pu_s` 0.07, `PDb` 0.03 | 4 | 11.009 | 35.683 |
| `pu_s` | 3.56 | `DVDD` 0.09, `DVSS` 0.07, `pu_sb` 0.07, `PDb` 0.03 | 3 | 8.306 | 16.558 |
| `sa` | 3.40 | `sb` 0.03 | 3 | 0.552 | 3.718 |
| `a_sb` | 3.28 | `a_s` 0.07, `DVDD` 0.06, `DVSS` 0.04, `Ab` 0.01 | 3 | 8.171 | 16.095 |
| `pd_sb` | 3.17 | `DVDD` 0.07, `pd_s` 0.07, `DVSS` 0.05, `PDb` 0.03 | 3 | 8.197 | 15.959 |
| `yb` | 2.79 | `DVSS` 0.05, `VDD` 0.03, `PD` 0.02, `IE` 0.01 | 4 | 13.964 | 16.561 |
| `nn` | 2.73 | `pg` 0.01, `DVSS` 0.01, `oe_sb` 0.01, `pd_s` 0.01 | 2 | 3.176 | 3.176 |
| `xp` | 2.44 | `DVDD` 0.07, `pu_sb` 0.01, `ng` 0.01 | 2 | 2.749 | 2.749 |
| `dm` | 1.40 | `VDD` 0.05 | 2 | 1.572 | 1.572 |

Other resistors: `Rvsubs_dctie` (vsubs to 0, 1e+12 ohm), `Rtie_VSS` (VSS to DVSS, 1e-06 ohm).

## Requests

| Request | Rows | Schematic job | Extracted job | Runner klt | Runner ngspice |
|---|---|---|---|---|---|
| `vol_5v` | pass (135 pass, 0 fail, 0 error) | `klt-sim-791dca5919b6` m6i.4xlarge, us-east-1c; queued 45 s, ran 13 s, exit 0 | `klt-sim-6e645f159182` m6i.4xlarge, us-east-1c; queued 41 s, ran 16 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `vol_3v3` | pass (135 pass, 0 fail, 0 error) | `klt-sim-f3260628ae5d` m6i.4xlarge, us-east-1b; queued 144 s, ran 28 s, exit 0 | `klt-sim-a8cb79a10791` m6i.4xlarge, us-east-1b; queued 32 s, ran 20 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `voh_5v` | pass (270 pass, 0 fail, 0 error) | `klt-sim-f458bc943d17` m6i.4xlarge, us-east-1b; queued 64 s, ran 13 s, exit 0 | `klt-sim-0a66f847532f` c7i.4xlarge, us-east-1a; queued 366 s, ran 13 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `voh_3v3` | pass (270 pass, 0 fail, 0 error) | `klt-sim-b08f99234240` m6i.4xlarge, us-east-1c; queued 36 s, ran 12 s, exit 0 | `klt-sim-ed5e6e473728` m6i.4xlarge, us-east-1c; queued 40 s, ran 17 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `edges_5v` | pass (270 pass, 0 fail, 0 error) | `klt-sim-9a89b58357ab` c7i.4xlarge, us-east-1c; queued 58 s, ran 17 s, exit 0 | `klt-sim-7de0a86c051b` c7i.4xlarge, us-east-1a; queued 130 s, ran 25 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `edges_3v3` | pass (270 pass, 0 fail, 0 error) | `klt-sim-dd3654d8e972` m6i.4xlarge, us-east-1d; queued 49 s, ran 20 s, exit 0 | `klt-sim-589933a5098f` m6i.4xlarge, us-east-1c; queued 44 s, ran 29 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `xfer_5v` | pass (405 pass, 0 fail, 0 error) | `klt-sim-af8a2b3a3f56` m6i.4xlarge, us-east-1c; queued 37 s, ran 21 s, exit 0 | `klt-sim-a3e107115ba9` m6i.4xlarge, us-east-1c; queued 39 s, ran 39 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `xfer_3v3` | pass (405 pass, 0 fail, 0 error) | `klt-sim-dee2ea321b9c` m6i.4xlarge, us-east-1d; queued 38 s, ran 22 s, exit 0 | `klt-sim-cc54ec0607c1` m6i.4xlarge, us-east-1d; queued 56 s, ran 40 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `pullup_5v` | pass (135 pass, 0 fail, 0 error) | `klt-sim-6fe87157f470` c7i.4xlarge, us-east-1c; queued 41 s, ran 12 s, exit 0 | `klt-sim-e081e1bbd4c5` c7i.4xlarge, us-east-1c; queued 52 s, ran 13 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `pullup_3v3` | pass (135 pass, 0 fail, 0 error) | `klt-sim-a320e0a22e07` m6i.4xlarge, us-east-1c; queued 38 s, ran 12 s, exit 0 | `klt-sim-d55808790078` m6i.4xlarge, us-east-1d; queued 36 s, ran 32 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `pulldown_5v` | pass (135 pass, 0 fail, 0 error) | `klt-sim-0e6aa21ae6a5` m6i.4xlarge, us-east-1d; queued 40 s, ran 12 s, exit 0 | `klt-sim-50256356e41d` c7i.4xlarge, us-east-1a; queued 37 s, ran 14 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `pulldown_3v3` | pass (135 pass, 0 fail, 0 error) | `klt-sim-90146be63519` m6i.4xlarge, us-east-1d; queued 55 s, ran 13 s, exit 0 | `klt-sim-2b54fa5990f7` m6i.4xlarge, us-east-1d; queued 37 s, ran 12 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `cap_5v` | pass (135 pass, 0 fail, 0 error) | `klt-sim-e1c6ed44fa2a` c7i.4xlarge, us-east-1d; queued 35 s, ran 12 s, exit 0 | `klt-sim-8e7ac20c0af3` c7i.4xlarge, us-east-1d; queued 43 s, ran 11 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `cap_3v3` | pass (135 pass, 0 fail, 0 error) | `klt-sim-e147d1872860` m6i.4xlarge, us-east-1b; queued 42 s, ran 14 s, exit 0 | `klt-sim-7ae72b6fc401` m6i.4xlarge, us-east-1b; queued 38 s, ran 13 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `esd_pad` | pass (60 pass, 0 fail, 0 error) | `klt-sim-ea65c7b74c89` c7i.4xlarge, us-east-1d; queued 41 s, ran 12 s, exit 0 | `klt-sim-09d331bc515e` m6i.4xlarge, us-east-1d; queued 42 s, ran 12 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `pullup_5v_nominal` | pass (1 pass, 0 fail, 0 error) | `klt-sim-6bcd409e035b` m6i.4xlarge, us-east-1d; queued 35 s, ran 15 s, exit 0 | `klt-sim-1dc57edd532a` m6i.4xlarge, us-east-1d; queued 41 s, ran 11 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `pullup_3v3_nominal` | pass (1 pass, 0 fail, 0 error) | `klt-sim-0c82be301ba2` c7i.4xlarge, us-east-1d; queued 42 s, ran 12 s, exit 0 | `klt-sim-374c655d58c6` c7i.4xlarge, us-east-1d; queued 35 s, ran 18 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `pulldown_5v_nominal` | pass (1 pass, 0 fail, 0 error) | `klt-sim-96ad4e5a8e4e` c7i.4xlarge, us-east-1c; queued 146 s, ran 11 s, exit 0 | `klt-sim-ee46cfbd080f` m6i.4xlarge, us-east-1d; queued 156 s, ran 12 s, exit 0 | 0.10.0 (match) | ngspice-47 |
| `pulldown_3v3_nominal` | pass (1 pass, 0 fail, 0 error) | `klt-sim-355c7eb345f5` m6i.4xlarge, us-east-1d; queued 44 s, ran 16 s, exit 0 | `klt-sim-e08cffcabff6` m6i.4xlarge, us-east-1d; queued 40 s, ran 22 s, exit 0 | 0.10.0 (match) | ngspice-47 |

A device-only control of 7 request(s) ran as record `20261223T155317Z` with klt's parasitic-free third leg; each controlled row's explanation below quotes its measured split (`--control`).


## Per-row delta

A row is the limited measurement of its request over the grid; spec row `pull_<mode>` is carried by `pullup_<mode>` and `pulldown_<mode>`, the `*_nominal` requests. `Worst` is the point with the least margin to its limit on that leg. `Delta` is the range of `100 * (extracted - schematic) / |schematic|` over the row's points.

| Row | Parameter | Target | Worst, schematic | Worst, extracted | Delta (%) | Failing points, schematic / extracted | Request |
|---|---|---|---:|---:|---|---|---|
| `cap_3v3` | PAD capacitance, input mode, 1 MHz | <= 3 pF | 0.4266 pF (`ss/novdd/125C`) | 0.6264 pF (`ss/novdd/125C`, DVDD 2.97 V, VDD 2.97 V) | +46.843 to +60.206 | 0 / 0 of 135 | `cap_3v3` |
| `cap_5v` | PAD capacitance, input mode, 1 MHz | <= 3 pF | 0.4051 pF (`ss/novdd/125C`) | 0.6046 pF (`fs/novdd/-40C`, DVDD 5.5 V, VDD 2.97 V) | +48.799 to +89.782 | 0 / 0 of 135 | `cap_5v` |
| `esd_pad_dn` | pad clamp from DVSS, forward drop at the 1.33 A stress current | <= 3 V | 1.283 V (`ss/novdd/-40C`) | 1.747 V (`ss/novdd/-40C`, -) | +31.810 to +36.757 | 0 / 0 of 15 | `esd_pad` |
| `esd_pad_up` | pad clamp to DVDD, forward drop at the 1.33 A stress current | <= 3 V | 1.149 V (`sf/novdd/-40C`) | 1.196 V (`ff/novdd/-40C`, -) | -0.278 to +4.215 | 0 / 0 of 15 | `esd_pad` |
| `fall_3v3` | fall 90-10 % into 15 pF | <= 8 ns | 6.146 ns (`ss/novdd/125C`) | 6.305 ns (`ss/novdd/125C`, DVDD 2.97 V, VDD 2.97 V) | +2.122 to +3.151 | 0 / 0 of 135 | `edges_3v3` |
| `fall_5v` | fall 90-10 % into 15 pF | <= 5 ns | 4.384 ns (`ss/novdd/125C`) | 4.491 ns (`ss/novdd/125C`, DVDD 4.5 V, VDD 2.97 V) | +2.111 to +2.821 | 0 / 0 of 135 | `edges_5v` |
| `hyst_3v3` | hysteresis Vt+ - Vt- | >= 0.25 V | 0.4512 V (`ff/novdd/125C`) | 0.4511 V (`ff/novdd/125C`, DVDD 2.97 V, VDD 2.97 V) | -0.294 to +0.534 | 0 / 0 of 135 | `xfer_3v3` |
| `hyst_5v` | hysteresis Vt+ - Vt- | >= 0.4 V | 0.5847 V (`ff/novdd/125C`) | 0.5841 V (`ff/novdd/125C`, DVDD 4.5 V, VDD 3.63 V) | -0.617 to +0.479 | 0 / 0 of 135 | `xfer_5v` |
| `pulldown_3v3` | pull-down equivalent R, PAD at DVDD/2 | >= 25 kohm and <= 100 kohm | 43 kohm (`typical/novdd/25C`) | 43 kohm (`typical/novdd/25C`, DVDD 3.3 V, VDD 3.3 V) | +0.012 to +0.012 | 0 / 0 of 1 | `pulldown_3v3_nominal` |
| `pullup_3v3` | pull-up equivalent R, PAD at DVDD/2 | >= 25 kohm and <= 100 kohm | 55.34 kohm (`typical/novdd/25C`) | 55.34 kohm (`typical/novdd/25C`, DVDD 3.3 V, VDD 3.3 V) | +0.011 to +0.011 | 0 / 0 of 1 | `pullup_3v3_nominal` |
| `pulldown_5v` | pull-down equivalent R, PAD at DVDD/2 | >= 25 kohm and <= 100 kohm | 28.92 kohm (`typical/novdd/25C`) | 28.93 kohm (`typical/novdd/25C`, DVDD 5.0 V, VDD 3.3 V) | +0.018 to +0.018 | 0 / 0 of 1 | `pulldown_5v_nominal` |
| `pullup_5v` | pull-up equivalent R, PAD at DVDD/2 | >= 25 kohm and <= 100 kohm | 34.78 kohm (`typical/novdd/25C`) | 34.78 kohm (`typical/novdd/25C`, DVDD 5.0 V, VDD 3.3 V) | +0.019 to +0.019 | 0 / 0 of 1 | `pullup_5v_nominal` |
| `rise_3v3` | rise 10-90 % into 15 pF | <= 8 ns | 6.485 ns (`ss/novdd/125C`) | 6.605 ns (`ss/novdd/125C`, DVDD 2.97 V, VDD 2.97 V) | +1.725 to +2.200 | 0 / 0 of 135 | `edges_3v3` |
| `rise_5v` | rise 10-90 % into 15 pF | <= 5 ns | 4.153 ns (`ss/novdd/125C`) | 4.234 ns (`ss/novdd/125C`, DVDD 4.5 V, VDD 2.97 V) | +1.847 to +2.343 | 0 / 0 of 135 | `edges_5v` |
| `vih_3v3` | VIH as upper trip Vt+ (reads high from the limit) | <= 2.079 V | 1.764 V (`sf/novdd/-40C`) | 1.764 V (`sf/novdd/-40C`, DVDD 2.97 V, VDD 2.97 V) | -0.087 to +0.103 | 0 / 0 of 135 | `xfer_3v3` |
| `vih_5v` | VIH as upper trip Vt+ (reads high from the limit) | <= 3.15 V | 2.547 V (`sf/novdd/-40C`) | 2.547 V (`sf/novdd/-40C`, DVDD 4.5 V, VDD 2.97 V) | -0.027 to +0.131 | 0 / 0 of 135 | `xfer_5v` |
| `vil_3v3` | VIL as lower trip Vt- (reads low up to the limit) | >= 0.891 V | 1.024 V (`fs/novdd/-40C`) | 1.023 V (`fs/novdd/-40C`, DVDD 2.97 V, VDD 3.3 V) | -0.197 to +0.201 | 0 / 0 of 135 | `xfer_3v3` |
| `vil_5v` | VIL as lower trip Vt- (reads low up to the limit) | >= 1.35 V | 1.615 V (`fs/novdd/125C`) | 1.615 V (`fs/novdd/125C`, DVDD 4.5 V, VDD 2.97 V) | -0.025 to +0.239 | 0 / 0 of 135 | `xfer_5v` |
| `voh_3v3` | VOH drop, DVDD - VOH, at the spec load | <= 0.4 V | 0.2517 V (`ss/novdd/125C`) | 0.2519 V (`ss/novdd/125C`, DVDD 2.97 V, VDD 2.97 V) | +0.092 to +0.291 | 0 / 0 of 135 | `voh_3v3` |
| `voh_5v` | VOH drop, DVDD - VOH, at the spec load | <= 0.5 V | 0.3294 V (`ss/novdd/125C`) | 0.3298 V (`ss/novdd/125C`, DVDD 4.5 V, VDD 2.97 V) | +0.137 to +0.379 | 0 / 0 of 135 | `voh_5v` |
| `vol_3v3` | VOL at the spec load | <= 0.4 V | 0.1956 V (`ss/novdd/125C`) | 0.1967 V (`ss/novdd/125C`, DVDD 2.97 V, VDD 2.97 V) | +0.542 to +1.626 | 0 / 0 of 135 | `vol_3v3` |
| `vol_5v` | VOL at the spec load | <= 0.4 V | 0.2793 V (`ss/novdd/125C`) | 0.2814 V (`ss/novdd/125C`, DVDD 4.5 V, VDD 2.97 V) | +0.748 to +2.049 | 0 / 0 of 135 | `vol_5v` |

Report-only context, no limit in the request (`results.tsv`): `vf_dn_1ma` of `esd_pad` -0.638 % to +0.040 %; `vf_up_1ma` of `esd_pad` -2.845 % to -0.018 %; `r_pulldown` of `pulldown_3v3` +0.006 % to +0.021 %; `r_pullup` of `pullup_3v3` +0.006 % to +0.019 %; `r_pulldown` of `pulldown_5v` +0.010 % to +0.031 %; `r_pullup` of `pullup_5v` +0.011 % to +0.028 %.

## Each row's delta from the extracted R/C

### `cap_3v3`: PAD capacitance, input mode, 1 MHz

- **Measured delta:** +185 to +199.8 fF (+46.843 % to +60.206 %, median +52.425 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) +8.333 % to +10.406 % (median +9.026 %) and parasitics (parasitic-free to extracted) +35.478 % to +45.157 % (median +39.459 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path:** the `PAD` net's own extracted capacitance: 172.81 fF to ground (`CPAD`), 19.38 fF coupled to the rails (`DVSS` 14.96, `DVDD` 4.42 fF; AC ground) and 0.12 fF coupled to internal nodes that move with `PAD`.
- **First order:** delta C lies between 172.8 fF (ground only) and 192.3 fF (every coupling at unity); measured 185.0 to 199.8 fF (median 196.3 fF).
- **Dominant parasitic:** the `PAD` net's capacitance to ground, 88% of the median measured delta; the rest is coupling to the rails and to internal nodes.

### `cap_5v`: PAD capacitance, input mode, 1 MHz

- **Measured delta:** +150 to +270.8 fF (+48.799 % to +89.782 %, median +54.708 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) +7.568 % to +17.442 % (median +8.740 %) and parasitics (parasitic-free to extracted) +38.193 % to +66.442 % (median +42.284 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path:** the `PAD` net's own extracted capacitance: 172.81 fF to ground (`CPAD`), 19.38 fF coupled to the rails (`DVSS` 14.96, `DVDD` 4.42 fF; AC ground) and 0.12 fF coupled to internal nodes that move with `PAD`.
- **First order:** delta C lies between 172.8 fF (ground only) and 192.3 fF (every coupling at unity); measured 150.0 to 270.8 fF (median 195.6 fF).
- **Dominant parasitic:** the `PAD` net's capacitance to ground, 88% of the median measured delta; the rest is coupling to the rails and to internal nodes.

### `vf_dn_1ma`: pad clamp turn-on voltage at 1 mA (report only)

- **Measured delta:** -4.349 to +0.273 mV (-0.638 % to +0.040 %, median -0.370 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) -1.233 % to -0.003 % (median -0.517 %) and parasitics (parasitic-free to extracted) +0.034 % to +0.625 % (median +0.148 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path (`DVSS` to `PAD`, current drawn out of the pad):** the same junctions as `dn_hbm` at 1 mA. The legs drop at most 0.49 mV: the delta is device representation (the layout's junction areas), not R/C.
- Report only: the request carries no limit for this measurement.

### `esd_pad_dn`: pad clamp from DVSS, forward drop at the 1.33 A stress current

- **Measured delta:** +390.7 to +469.4 mV (+31.810 % to +36.757 %, median +34.488 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) -21.174 % to -14.191 % (median -16.961 %) and parasitics (parasitic-free to extracted) +59.373 % to +67.216 % (median +61.958 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path (`DVSS` to `PAD`, current drawn out of the pad):** 13 body-diode paths of the `nfet_06v0` fingers with a terminal on `PAD` and their body on `DVSS`, 5.46 to 10.59 ohm each (`RPAD_t*` + `RDVSS_t*`), in parallel 0.510 ohm. The pad clamp `D$95` `diode_nd2ps_06v0` (area 178P) is one terminal per net behind `PAD__t0` + `DVSS__t35` = 12.81 ohm. Everything in parallel 0.490 ohm.
- **First order (resistive):** with every path at the same voltage the legs alone would add 1.33 A x 0.490 ohm = 652 mV, the least they can add (an unequal split sends more current through a higher resistance). Measured delta / I over the grid: 0.294 to 0.353 ohm (median 0.328).
- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the driver fingers' body diodes, which carry the current; the dedicated clamp diode is nearly cut off by its own leg (tens of volts at this current), where the drawn metal fans it out to many contacts. A measured delta / I below the parallel sum is not R/C: the layout's per-finger junction areas are larger than the schematic device's share per finger, which lowers the body diodes' forward drop (`vf_*_1ma` below, report only) and offsets part of the leg drop.
- Simulated clamp behaviour only: nothing here is an ESD rating.

### `vf_up_1ma`: pad clamp turn-on voltage at 1 mA (report only)

- **Measured delta:** -18.82 to -0.1442 mV (-2.845 % to -0.018 %, median -1.070 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) -3.067 % to -0.027 % (median -1.223 %) and parasitics (parasitic-free to extracted) +0.009 % to +0.265 % (median +0.155 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path (`PAD` to `DVDD`, current forced into the pad):** the same junctions as `up_hbm` at 1 mA. The legs drop at most 0.10 mV: the delta is device representation (the layout's junction areas), not R/C.
- Report only: the request carries no limit for this measurement.

### `esd_pad_up`: pad clamp to DVDD, forward drop at the 1.33 A stress current

- **Measured delta:** -2.916 to +48.38 mV (-0.278 % to +4.215 %, median +2.516 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) -13.633 % to -7.830 % (median -9.966 %) and parasitics (parasitic-free to extracted) +13.064 % to +15.474 % (median +13.863 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path (`PAD` to `DVDD`, current forced into the pad):** 33 body-diode paths of the `pfet_06v0` fingers with a terminal on `PAD` and their body on `DVDD`, 1.55 to 13.48 ohm each (`RPAD_t*` + `RDVDD_t*`), in parallel 0.103 ohm. The pad clamp `D$96` `diode_pd2nw_06v0` (area 178P) is one terminal per net behind `PAD__t1` + `DVDD__t0` = 15.11 ohm. Everything in parallel 0.102 ohm.
- **First order (resistive):** with every path at the same voltage the legs alone would add 1.33 A x 0.102 ohm = 136 mV, the least they can add (an unequal split sends more current through a higher resistance). Measured delta / I over the grid: -0.002 to 0.036 ohm (median 0.021).
- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the driver fingers' body diodes, which carry the current; the dedicated clamp diode is nearly cut off by its own leg (tens of volts at this current), where the drawn metal fans it out to many contacts. A measured delta / I below the parallel sum is not R/C: the layout's per-finger junction areas are larger than the schematic device's share per finger, which lowers the body diodes' forward drop (`vf_*_1ma` below, report only) and offsets part of the leg drop.
- Simulated clamp behaviour only: nothing here is an ESD rating.

### `fall_3v3`: fall 90-10 % into 15 pF

- **Measured delta:** +0.05977 to +0.1587 ns (+2.122 % to +3.151 %, median +2.548 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) +0.234 % to +0.563 % (median +0.353 %) and parasitics (parasitic-free to extracted) +1.864 % to +2.596 % (median +2.162 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path:** the output drives the 15 pF load through the `PAD` net, whose extracted capacitance is 172.8 fF to ground (`CPAD`), plus 19.4 fF coupled to the rails, which are AC ground here through coupling capacitors, and 0.1 fF coupled to internal nodes.
- **First order:** the 10-90 % time scales with the total load: +1.28 %. The series legs of the driver fingers (0.54 ohm nfet, 0.10 ohm pfet) drop under 3.36 mV at a 6 mA charging current: negligible.
- **Secondary:** the driver gates `pg` and `ng` now carry 18.8 and 13.3 fF to ground (0.2 and 0.2 fF coupled) behind 5.8 to 86.5 ohm and 11.6 to 94.9 ohm of legs, which slows the predriver edge the output follows.
- **Dominant parasitic:** the `PAD` net's capacitance; the driver-gate capacitance is second.

### `fall_5v`: fall 90-10 % into 15 pF

- **Measured delta:** +0.04796 to +0.1064 ns (+2.111 % to +2.821 %, median +2.412 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) +0.205 % to +0.415 % (median +0.284 %) and parasitics (parasitic-free to extracted) +1.864 % to +2.443 % (median +2.114 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path:** the output drives the 15 pF load through the `PAD` net, whose extracted capacitance is 172.8 fF to ground (`CPAD`), plus 19.4 fF coupled to the rails, which are AC ground here through coupling capacitors, and 0.1 fF coupled to internal nodes.
- **First order:** the 10-90 % time scales with the total load: +1.28 %. The series legs of the driver fingers (0.54 ohm nfet, 0.10 ohm pfet) drop under 7.15 mV at a 13 mA charging current: negligible.
- **Secondary:** the driver gates `pg` and `ng` now carry 18.8 and 13.3 fF to ground (0.2 and 0.2 fF coupled) behind 5.8 to 86.5 ohm and 11.6 to 94.9 ohm of legs, which slows the predriver edge the output follows.
- **Dominant parasitic:** the `PAD` net's capacitance; the driver-gate capacitance is second.

### `hyst_3v3`: hysteresis Vt+ - Vt-

- **Measured delta:** -1.591 to +2.847 mV (-0.294 % to +0.534 %, median +0.054 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) -0.453 % to +0.545 % (median +0.023 %) and parasitics (parasitic-free to extracted) -0.511 % to +0.460 % (median +0.040 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path:** a trip point of the Schmitt stage on a 100 us `PAD` ramp, quasi-static: no capacitance matters, and the stage's gates draw no current, so the legs between `PAD` and the `st1`/`st2` gates drop nothing. What moves a trip point is the potential of the stage's internal nets against its supplies, and those nets now sit behind star legs: `sb` 18.8 to 26.8 ohm, `sn` 4.2 to 9.5 ohm, `sa` 0.6 to 3.7 ohm.
- **Size:** a resistive drop of the measured size on the largest of those legs would take 0.11 mA through `sb`. The Schmitt devices are single fingers with the same W and L on both legs; their uncarried `nrd`/`nrs` are 0.02 to 0.09 squares each, under 0.7 ohm at the model's `rsh` = 7 ohm per square: an order below the legs.
- **Dominant parasitic:** the series legs of the stage's internal nets. Their drain currents and the uncarried `nrd`/`nrs` cannot be separated by arithmetic at this size; a device-only control can (above, when one is read).

### `hyst_5v`: hysteresis Vt+ - Vt-

- **Measured delta:** -4.566 to +3.288 mV (-0.617 % to +0.479 %, median -0.061 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) -0.492 % to +0.400 % (median +0.022 %) and parasitics (parasitic-free to extracted) -0.451 % to +0.443 % (median -0.074 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path:** a trip point of the Schmitt stage on a 100 us `PAD` ramp, quasi-static: no capacitance matters, and the stage's gates draw no current, so the legs between `PAD` and the `st1`/`st2` gates drop nothing. What moves a trip point is the potential of the stage's internal nets against its supplies, and those nets now sit behind star legs: `sb` 18.8 to 26.8 ohm, `sn` 4.2 to 9.5 ohm, `sa` 0.6 to 3.7 ohm.
- **Size:** a resistive drop of the measured size on the largest of those legs would take 0.17 mA through `sb`. The Schmitt devices are single fingers with the same W and L on both legs; their uncarried `nrd`/`nrs` are 0.02 to 0.09 squares each, under 0.7 ohm at the model's `rsh` = 7 ohm per square: an order below the legs.
- **Dominant parasitic:** the series legs of the stage's internal nets. Their drain currents and the uncarried `nrd`/`nrs` cannot be separated by arithmetic at this size; a device-only control can (above, when one is read).

### `pulldown_3v3`: pull-down equivalent R, PAD at DVDD/2 (full grid, report only)

- **Measured delta:** +0.00431 to +0.00557 kohm (+0.006 % to +0.021 %, median +0.011 %).
- **Path:** the pull device (`nfet_06v0`, W = 1 um, L = 6 um, gate `pd_s`) is one finger in both netlists, behind 10.59 ohm of star legs (`RPAD_t*` + `RDVSS_t*`) in series with a 84.28 kohm pull: +0.0126 % at the worst point.
- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the pull device. The uncarried `nrd`/`nrs` (0.18 squares each on the schematic card, 0 on the extracted card) act in the opposite direction at the same order; both stay well under 0.1 %.

### `pulldown_3v3`: pull-down equivalent R, PAD at DVDD/2

- **Measured delta:** +0.005 to +0.005 kohm (+0.012 % to +0.012 %, median +0.012 %).
- **Path:** the pull device (`nfet_06v0`, W = 1 um, L = 6 um, gate `pd_s`) is one finger in both netlists, behind 10.59 ohm of star legs (`RPAD_t*` + `RDVSS_t*`) in series with a 43 kohm pull: +0.0246 % at the worst point.
- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the pull device. The uncarried `nrd`/`nrs` (0.18 squares each on the schematic card, 0 on the extracted card) act in the opposite direction at the same order; both stay well under 0.1 %.

### `pullup_3v3`: pull-up equivalent R, PAD at DVDD/2 (full grid, report only)

- **Measured delta:** +0.00587 to +0.00714 kohm (+0.006 % to +0.019 %, median +0.011 %).
- **Path:** the pull device (`pfet_06v0`, W = 1 um, L = 1.5 um, gate `pu_sb`) is one finger in both netlists, behind 13.48 ohm of star legs (`RPAD_t*` + `RDVDD_t*`) in series with a 103.1 kohm pull: +0.0131 % at the worst point.
- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the pull device. The uncarried `nrd`/`nrs` (0.18 squares each on the schematic card, 0 on the extracted card) act in the opposite direction at the same order; both stay well under 0.1 %.

### `pullup_3v3`: pull-up equivalent R, PAD at DVDD/2

- **Measured delta:** +0.00623 to +0.00623 kohm (+0.011 % to +0.011 %, median +0.011 %).
- **Path:** the pull device (`pfet_06v0`, W = 1 um, L = 1.5 um, gate `pu_sb`) is one finger in both netlists, behind 13.48 ohm of star legs (`RPAD_t*` + `RDVDD_t*`) in series with a 55.34 kohm pull: +0.0244 % at the worst point.
- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the pull device. The uncarried `nrd`/`nrs` (0.18 squares each on the schematic card, 0 on the extracted card) act in the opposite direction at the same order; both stay well under 0.1 %.

### `pulldown_5v`: pull-down equivalent R, PAD at DVDD/2 (full grid, report only)

- **Measured delta:** +0.00483 to +0.00575 kohm (+0.010 % to +0.031 %, median +0.018 %).
- **Path:** the pull device (`nfet_06v0`, W = 1 um, L = 6 um, gate `pd_s`) is one finger in both netlists, behind 10.59 ohm of star legs (`RPAD_t*` + `RDVSS_t*`) in series with a 54.49 kohm pull: +0.0194 % at the worst point.
- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the pull device. The uncarried `nrd`/`nrs` (0.18 squares each on the schematic card, 0 on the extracted card) act in the opposite direction at the same order; both stay well under 0.1 %.

### `pulldown_5v`: pull-down equivalent R, PAD at DVDD/2

- **Measured delta:** +0.00534 to +0.00534 kohm (+0.018 % to +0.018 %, median +0.018 %).
- **Path:** the pull device (`nfet_06v0`, W = 1 um, L = 6 um, gate `pd_s`) is one finger in both netlists, behind 10.59 ohm of star legs (`RPAD_t*` + `RDVSS_t*`) in series with a 28.93 kohm pull: +0.0366 % at the worst point.
- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the pull device. The uncarried `nrd`/`nrs` (0.18 squares each on the schematic card, 0 on the extracted card) act in the opposite direction at the same order; both stay well under 0.1 %.

### `pullup_5v`: pull-up equivalent R, PAD at DVDD/2 (full grid, report only)

- **Measured delta:** +0.00586 to +0.00735 kohm (+0.011 % to +0.028 %, median +0.019 %).
- **Path:** the pull device (`pfet_06v0`, W = 1 um, L = 1.5 um, gate `pu_sb`) is one finger in both netlists, behind 13.48 ohm of star legs (`RPAD_t*` + `RDVDD_t*`) in series with a 60.03 kohm pull: +0.0225 % at the worst point.
- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the pull device. The uncarried `nrd`/`nrs` (0.18 squares each on the schematic card, 0 on the extracted card) act in the opposite direction at the same order; both stay well under 0.1 %.

### `pullup_5v`: pull-up equivalent R, PAD at DVDD/2

- **Measured delta:** +0.00656 to +0.00656 kohm (+0.019 % to +0.019 %, median +0.019 %).
- **Path:** the pull device (`pfet_06v0`, W = 1 um, L = 1.5 um, gate `pu_sb`) is one finger in both netlists, behind 13.48 ohm of star legs (`RPAD_t*` + `RDVDD_t*`) in series with a 34.78 kohm pull: +0.0388 % at the worst point.
- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the pull device. The uncarried `nrd`/`nrs` (0.18 squares each on the schematic card, 0 on the extracted card) act in the opposite direction at the same order; both stay well under 0.1 %.

### `rise_3v3`: rise 10-90 % into 15 pF

- **Measured delta:** +0.04393 to +0.12 ns (+1.725 % to +2.200 %, median +1.924 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) +0.228 % to +0.357 % (median +0.267 %) and parasitics (parasitic-free to extracted) +1.473 % to +1.860 % (median +1.639 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path:** the output drives the 15 pF load through the `PAD` net, whose extracted capacitance is 172.8 fF to ground (`CPAD`), plus 19.4 fF coupled to the rails, which are AC ground here through coupling capacitors, and 0.1 fF coupled to internal nodes.
- **First order:** the 10-90 % time scales with the total load: +1.28 %. The series legs of the driver fingers (0.54 ohm nfet, 0.10 ohm pfet) drop under 3.21 mV at a 6 mA charging current: negligible.
- **Secondary:** the driver gates `pg` and `ng` now carry 18.8 and 13.3 fF to ground (0.2 and 0.2 fF coupled) behind 5.8 to 86.5 ohm and 11.6 to 94.9 ohm of legs, which slows the predriver edge the output follows.
- **Dominant parasitic:** the `PAD` net's capacitance; the driver-gate capacitance is second.

### `rise_5v`: rise 10-90 % into 15 pF

- **Measured delta:** +0.03494 to +0.08168 ns (+1.847 % to +2.343 %, median +2.029 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) +0.204 % to +0.331 % (median +0.252 %) and parasitics (parasitic-free to extracted) +1.612 % to +2.022 % (median +1.765 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path:** the output drives the 15 pF load through the `PAD` net, whose extracted capacitance is 172.8 fF to ground (`CPAD`), plus 19.4 fF coupled to the rails, which are AC ground here through coupling capacitors, and 0.1 fF coupled to internal nodes.
- **First order:** the 10-90 % time scales with the total load: +1.28 %. The series legs of the driver fingers (0.54 ohm nfet, 0.10 ohm pfet) drop under 7.59 mV at a 14 mA charging current: negligible.
- **Secondary:** the driver gates `pg` and `ng` now carry 18.8 and 13.3 fF to ground (0.2 and 0.2 fF coupled) behind 5.8 to 86.5 ohm and 11.6 to 94.9 ohm of legs, which slows the predriver edge the output follows.
- **Dominant parasitic:** the `PAD` net's capacitance; the driver-gate capacitance is second.

### `vih_3v3`: VIH as upper trip Vt+ (reads high from the limit)

- **Measured delta:** -1.81 to +2.09 mV (-0.087 % to +0.103 %, median +0.005 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) -0.083 % to +0.156 % (median +0.003 %) and parasitics (parasitic-free to extracted) -0.152 % to +0.100 % (median +0.002 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path:** a trip point of the Schmitt stage on a 100 us `PAD` ramp, quasi-static: no capacitance matters, and the stage's gates draw no current, so the legs between `PAD` and the `st1`/`st2` gates drop nothing. What moves a trip point is the potential of the stage's internal nets against its supplies, and those nets now sit behind star legs: `sb` 18.8 to 26.8 ohm, `sn` 4.2 to 9.5 ohm, `sa` 0.6 to 3.7 ohm.
- **Size:** a resistive drop of the measured size on the largest of those legs would take 0.08 mA through `sb`. The Schmitt devices are single fingers with the same W and L on both legs; their uncarried `nrd`/`nrs` are 0.02 to 0.09 squares each, under 0.7 ohm at the model's `rsh` = 7 ohm per square: an order below the legs.
- **Dominant parasitic:** the series legs of the stage's internal nets. Their drain currents and the uncarried `nrd`/`nrs` cannot be separated by arithmetic at this size; a device-only control can (above, when one is read).

### `vih_5v`: VIH as upper trip Vt+ (reads high from the limit)

- **Measured delta:** -0.78 to +3.29 mV (-0.027 % to +0.131 %, median -0.001 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) -0.131 % to +0.111 % (median +0.001 %) and parasitics (parasitic-free to extracted) -0.110 % to +0.131 % (median -0.003 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path:** a trip point of the Schmitt stage on a 100 us `PAD` ramp, quasi-static: no capacitance matters, and the stage's gates draw no current, so the legs between `PAD` and the `st1`/`st2` gates drop nothing. What moves a trip point is the potential of the stage's internal nets against its supplies, and those nets now sit behind star legs: `sb` 18.8 to 26.8 ohm, `sn` 4.2 to 9.5 ohm, `sa` 0.6 to 3.7 ohm.
- **Size:** a resistive drop of the measured size on the largest of those legs would take 0.12 mA through `sb`. The Schmitt devices are single fingers with the same W and L on both legs; their uncarried `nrd`/`nrs` are 0.02 to 0.09 squares each, under 0.7 ohm at the model's `rsh` = 7 ohm per square: an order below the legs.
- **Dominant parasitic:** the series legs of the stage's internal nets. Their drain currents and the uncarried `nrd`/`nrs` cannot be separated by arithmetic at this size; a device-only control can (above, when one is read).

### `vil_3v3`: VIL as lower trip Vt- (reads low up to the limit)

- **Measured delta:** -2.65 to +2.77 mV (-0.197 % to +0.201 %, median -0.017 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) -0.244 % to +0.215 % (median -0.006 %) and parasitics (parasitic-free to extracted) -0.193 % to +0.243 % (median -0.011 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path:** a trip point of the Schmitt stage on a 100 us `PAD` ramp, quasi-static: no capacitance matters, and the stage's gates draw no current, so the legs between `PAD` and the `st1`/`st2` gates drop nothing. What moves a trip point is the potential of the stage's internal nets against its supplies, and those nets now sit behind star legs: `sb` 18.8 to 26.8 ohm, `sn` 4.2 to 9.5 ohm, `sa` 0.6 to 3.7 ohm.
- **Size:** a resistive drop of the measured size on the largest of those legs would take 0.10 mA through `sb`. The Schmitt devices are single fingers with the same W and L on both legs; their uncarried `nrd`/`nrs` are 0.02 to 0.09 squares each, under 0.7 ohm at the model's `rsh` = 7 ohm per square: an order below the legs.
- **Dominant parasitic:** the series legs of the stage's internal nets. Their drain currents and the uncarried `nrd`/`nrs` cannot be separated by arithmetic at this size; a device-only control can (above, when one is read).

### `vil_5v`: VIL as lower trip Vt- (reads low up to the limit)

- **Measured delta:** -0.58 to +4.76 mV (-0.025 % to +0.239 %, median +0.018 %).
- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free third leg splits the delta into device representation (schematic to parasitic-free extraction) -0.052 % to +0.186 % (median -0.006 %) and parasitics (parasitic-free to extracted) -0.022 % to +0.068 % (median +0.024 %). The first-order R/C figure below is to be compared with the parasitic part, not with the whole delta.
- **Path:** a trip point of the Schmitt stage on a 100 us `PAD` ramp, quasi-static: no capacitance matters, and the stage's gates draw no current, so the legs between `PAD` and the `st1`/`st2` gates drop nothing. What moves a trip point is the potential of the stage's internal nets against its supplies, and those nets now sit behind star legs: `sb` 18.8 to 26.8 ohm, `sn` 4.2 to 9.5 ohm, `sa` 0.6 to 3.7 ohm.
- **Size:** a resistive drop of the measured size on the largest of those legs would take 0.18 mA through `sb`. The Schmitt devices are single fingers with the same W and L on both legs; their uncarried `nrd`/`nrs` are 0.02 to 0.09 squares each, under 0.7 ohm at the model's `rsh` = 7 ohm per square: an order below the legs.
- **Dominant parasitic:** the series legs of the stage's internal nets. Their drain currents and the uncarried `nrd`/`nrs` cannot be separated by arithmetic at this size; a device-only control can (above, when one is read).

### `voh_3v3`: VOH drop, DVDD - VOH, at the spec load

- **Measured delta:** +0.217 to +0.2308 mV (+0.092 % to +0.291 %, median +0.170 %).
- **Path:** the 2 mA load current crosses the star legs of the ON output pfet driver, `XMP_drv` (gate `pg`, source rail `DVDD`): 32 fingers in the extracted netlist, each with its `RPAD_t*` drain leg plus its `RDVDD_t*` source leg, 1.55 to 6.82 ohm; in parallel 0.104 ohm.
- **First order:** delta = I x R = 2 mA x 0.104 ohm = 0.2078 mV. Measured delta / I over the grid: 0.108 to 0.115 ohm (median 0.110).
- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the driver fingers. Capacitance carries no current in an operating point. Whatever separates the measured delta / I from the parallel leg resistance is not R/C but device representation: the uncarried `nrd`/`nrs` (0.00225 squares each on the schematic card, 0 on the extracted card) and the layout's per-finger junction areas.

### `voh_5v`: VOH drop, DVDD - VOH, at the spec load

- **Measured delta:** +0.4335 to +0.4522 mV (+0.137 % to +0.379 %, median +0.234 %).
- **Path:** the 4 mA load current crosses the star legs of the ON output pfet driver, `XMP_drv` (gate `pg`, source rail `DVDD`): 32 fingers in the extracted netlist, each with its `RPAD_t*` drain leg plus its `RDVDD_t*` source leg, 1.55 to 6.82 ohm; in parallel 0.104 ohm.
- **First order:** delta = I x R = 4 mA x 0.104 ohm = 0.4156 mV. Measured delta / I over the grid: 0.108 to 0.113 ohm (median 0.110).
- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the driver fingers. Capacitance carries no current in an operating point. Whatever separates the measured delta / I from the parallel leg resistance is not R/C but device representation: the uncarried `nrd`/`nrs` (0.00225 squares each on the schematic card, 0 on the extracted card) and the layout's per-finger junction areas.

### `vol_3v3`: VOL at the spec load

- **Measured delta:** +1.011 to +1.06 mV (+0.542 % to +1.626 %, median +0.964 %).
- **Path:** the 2 mA load current crosses the star legs of the ON output nfet driver, `XMN_drv` (gate `ng`, source rail `DVSS`): 12 fingers in the extracted netlist, each with its `RPAD_t*` drain leg plus its `RDVSS_t*` source leg, 5.46 to 7.78 ohm; in parallel 0.535 ohm.
- **First order:** delta = I x R = 2 mA x 0.535 ohm = 1.071 mV. Measured delta / I over the grid: 0.505 to 0.530 ohm (median 0.512).
- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the driver fingers. Capacitance carries no current in an operating point. Whatever separates the measured delta / I from the parallel leg resistance is not R/C but device representation: the uncarried `nrd`/`nrs` (0.003 squares each on the schematic card, 0 on the extracted card) and the layout's per-finger junction areas.

### `vol_5v`: VOL at the spec load

- **Measured delta:** +2.017 to +2.089 mV (+0.748 % to +2.049 %, median +1.335 %).
- **Path:** the 4 mA load current crosses the star legs of the ON output nfet driver, `XMN_drv` (gate `ng`, source rail `DVSS`): 12 fingers in the extracted netlist, each with its `RPAD_t*` drain leg plus its `RDVSS_t*` source leg, 5.46 to 7.78 ohm; in parallel 0.535 ohm.
- **First order:** delta = I x R = 4 mA x 0.535 ohm = 2.141 mV. Measured delta / I over the grid: 0.504 to 0.522 ohm (median 0.509).
- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the driver fingers. Capacitance carries no current in an operating point. Whatever separates the measured delta / I from the parallel leg resistance is not R/C but device representation: the uncarried `nrd`/`nrs` (0.003 squares each on the schematic card, 0 on the extracted card) and the layout's per-finger junction areas.

## Limits of this record

- The extraction is lumped and quasi-static (the model above): one R per star leg and one C per net, no lateral coupling, no distributed RC.
- In the star model a device terminal meets its net through one leg resistor. A device the layout feeds through many contacts but the extractor sees as one terminal (each clamp diode) is behind a single leg of several ohms, tens of volts at the HBM current: in this extraction that current crosses the body diodes of the driver fingers, not the clamp diode. The `esd_pad_clamp` row shows that the extracted cell carries the HBM current within budget; how the clamp diode itself is fed, with its drawn metal, is the subject of `sim/pad-clamp-routed`.
- klt warns that the client's KLayout engine, 0.30.14, is not the version klt was tested against (`klayout_version_mismatch: true`). The verdict is unaffected, klt states, but device parameters and parasitic R and C can differ between engines.
- `provenance.pdk.compatibility.status` is `mismatch`: klt compares the pinned open_pdks revision with its own package pin. Not acted on; the runner checked the staged models against the request (`pdk_stamp_comparison` in each report).
- The thick-oxide process spread is modeled, not measured on silicon: how well it covers silicon remains unverified (DR-0002 Amendment 1, quoted above), and item 3's explicit thick-oxide margin applies on top of this grid.
- The `dvdd_pad` rail-clamp decks (`esd_rail`, `esd_rail_release`) are not in this run: their DUT is not the `gpio` cell extracted here, so spec row `esd_rail_clamp` has no post-layout row in this record.

## Files

- `pex/<request>.json`: the `klt pex` report of each request, as the run wrote it. Its `netlist.path`, `reference_netlist.path` and `testbenches[].request.path` name the other files of this record.
- `pex/<request>.spice`: the extracted netlist each report names, the same file in every request (`vol_5v.spice` is the copy hashed above).
- `requests/`: the generated requests, testbench bodies and the DUT header copy: the schematic-side inputs each report records (`request_sha256`, `netlist_sha256`, `schematic_netlist_sha256`, `reference_netlist_sha256`).
- `requests.list`; `results.tsv` (every delta row); `rows.json` (per row: the delta over the grid and the first-order R/C quantity); `pex/<request>/` (what each leg was submitted: the batch receipts, the extracted-side request and testbench, the DUT as the extracted leg ran it); `superseded/` (the report or error envelope, and the stderr, of every re-submitted attempt).

## Reproducing

```sh
sim/gpio-pex/run.sh                                    # fleet only; no local fallback
sim/gpio-pex/run.sh --resume sim/gpio-pex/records/20261223T142540Z    # re-submit a refused request
python3 -I sim/gpio-pex/collect.py sim/gpio-pex/records/20261223T142540Z spec/io-ring.md
python3 -I sim/gpio-pex/cite.py sim/gpio-pex/records/20261223T142540Z manifests/gf180-io-ring.json
```

