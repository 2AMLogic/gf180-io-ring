# gpio-pex `vol_5v` probe on the batch fleet, 2026-12-23 (numeric extracted leg; item 7 still NOT met)

Issue #61. The single-corner `vol_5v` probe ran on the deployed batch runner with a matching
klt 0.10.0 client. Both legs are numeric: nine extracted voltages, no errored row, no
`ngspice_fatal`. This is the fleet receipt #61 asked for. It is one corner of one deck and
not the item-7 grid; the 19-request grid is #20.

## What ran

- Command: `PDK_ROOT=/tmp/issue61-pdk sim/gpio-pex/run.sh --probe-batch`, exit 0
  (`gpio-pex: vol_5v: klt rc=0`, `pdk gf180mcuD; 9 rows, 0 errored; body_bias biased`).
  Host `loom-crew-6`, a crew host with `cloud-profile:batch-runner-submit`. Run stamp
  `20261223T092413Z`, 09:24 to 09:37 UTC.
- Repository commit `2504115631f094efde210e5fcee0c7a3c5629144` (`main` at the time). The run
  read `layout/gf180_io_ring.gds` with sha256
  `2a489f66af9318f50e40ed391aebc6b7da2b66d1ebe5fbc39a0c27e76d735904`, equal to the report's
  `provenance.input.content_hash`.
- Deck `vol_5v`, corner `typical/novdd/25C`, measurements `vol_d0v0` to `vol_d2v2`.
- Client: klt 0.10.0 (`uvx --from klayout-tools==0.10.0 klt`, commit `9152898a2cde`), with
  KLayout 0.30.14 on the submitting host. The client extracts the netlist and submits each
  leg as its own `klt sim` batch job.
- PDK: `provenance.pdk.name` is `gf180mcuD` at `open_pdks
  c6d73a35f524070e85faff4a6a9eef49553ebc2b`, the pinned revision, installed in a throwaway
  Volare store and passed through `--pdk-root`. klt reports `compatibility.status: mismatch`
  against its own package pin (`f6eeac7d...`), as in `../20261108T2200Z-probe-gf180mcuD/`;
  not acted on.

## The two fleet jobs

Each leg's job is `testbenches[0].sides.<leg>.environment.remote` in the report.

| Leg | Job | Instance | Submitted | Launched | Terminal | Exit | Runner time |
| --- | --- | --- | --- | --- | --- | ---: | ---: |
| schematic | `klt-sim-693b13dd17c2` | `i-0b54bc29cd3bbbb29`, c7i.4xlarge, us-east-1c | 09:24:17Z | 09:25:20Z | 09:25:52Z | 0 | 15 s |
| extracted | `klt-sim-142b304da714` | `i-01468293f7848f623`, c7i.4xlarge, us-east-1d | 09:25:53Z | 09:36:38Z | 09:37:10Z | 0 | 12 s |

Both jobs: image profile `sim`, AMI `ami-001472b34c8e75632`, Spot, `runner_klt_version`
0.10.0, `client_klt_version` 0.10.0, `runner_compatibility: match`, `runner_request_features.status:
supported`, `netlist_closure_verified_by: worker`, state `done`. The engine is ngspice-47 on the
worker (`/usr/local/bin/ngspice`, binary sha256 `b53a1e335ff21d2f323fcc433dc74e6d3f28f4e1004ed3525c8511c3cf784c9e`).

The extracted leg launched 645 s after it was submitted, with the script's
`--wait-for-capacity 600` in force. Neither job was refused; this run saw no
`batch_no_capacity`.

## Which models the worker executed

The request names the pinned store's `sm141064.ngspice` and sets `options.stage_model_inputs:
true`, so the model files travelled with the job. The worker hashed the files it executed
(`model_inputs`) and `pdk_stamp_comparison.status` is `match` on the `staged_model_inputs`
basis.

| File | Hash the worker reported | Original in the pinned store |
| --- | --- | --- |
| `sm141064.ngspice` | `9e2f6679897eb8d8e65773d3b52536de2e6ce53d22293b881729ddc84d6b1957` | `6edba54d23b38a2c60f8ffdbaa3eb75a7568c615e4820808969bd1121b77b1aa` |
| `sm141064_mim.ngspice` | `b7918b5ad4f4dad0ce5cb2fc08114e25b10ff5f9f827754334bb0bdfe2a89767` | the same |

klt 0.10.0 stages `sm141064.ngspice` as a rewritten copy, which is why the two hashes differ.
Re-producing the staging locally with klt 0.10.0 (`sim_staging.stage_sim_job` on the archived
request) gives the same two digests. The rewrite changes 67 lines, all of them `.lib` file
directives: the file name goes from single to double quotes, and three lines lose trailing
whitespace. Line count, file names, section names and every model card are unchanged. The
`mim` file is a dependency and ships unmodified. The staged closure is these two files.

The worker's `pdk.stamp_text` (`open_pdks f6eeac7d...`) describes the image's PDK tree, not
the files that ran.

## Extracted leg netlist

- `extracted-gpio.spice`, sha256
  `3469ca48e17618c5438f1d63985b9b9dab630bb3ce825a39802a75c8b5c010f4`, equal to
  `extraction.netlist_sha256`; 96 devices, 33 nets; `.SUBCKT gpio A DVDD DVSS IE OE PAD PD PU
  VDD Y VSS`, the generated header's order.
- The extractor still writes the two diodes with `A=178P P=55.6U` (lines 305 and 307), the
  cards ngspice rejected (`../20261109T2000Z-probe-diode-params/record.md`). klt 0.10.0
  rewrites exactly those two lines to `area=178p pj=55.6u` before submitting the extracted
  request, and nothing else in the file.
- The rewritten DUT has sha256
  `a14d5ba61785563d56c8c5201a2d1159ad2cdfe0e8e83df2050e7e11f8aa00ec`. That is the second entry
  of the extracted leg's `runner_netlist_closure`, so the worker checked that it simulated
  this file. In the schematic leg the same slot holds `b4a17eb0...`, the generated
  `gpio.spice` header.

## Measurements

Corner `typical/novdd/25C`. Fleet values from this run; the local column is the control below.

| Spec row | Schematic, fleet (V) | Extracted, fleet (V) | Delta (%) | Extracted, local (V) | Status |
| --- | ---: | ---: | ---: | ---: | --- |
| vol_d0v0 | 0.1633215 | 0.1657454 | 1.484 | 0.1657454 | pass |
| vol_d0v1 | 0.1633215 | 0.1657454 | 1.484 | 0.1657454 | pass |
| vol_d0v2 | 0.1633215 | 0.1657454 | 1.484 | 0.1657454 | pass |
| vol_d1v0 | 0.1523869 | 0.1547968 | 1.581 | 0.1547968 | pass |
| vol_d1v1 | 0.1523869 | 0.1547968 | 1.581 | 0.1547968 | pass |
| vol_d1v2 | 0.1523869 | 0.1547968 | 1.581 | 0.1547968 | pass |
| vol_d2v0 | 0.1445476 | 0.1469478 | 1.66 | 0.1469478 | pass |
| vol_d2v1 | 0.1445476 | 0.1469478 | 1.66 | 0.1469478 | pass |
| vol_d2v2 | 0.1445476 | 0.1469478 | 1.66 | 0.1469478 | pass |

Report: `status: pass`, `passed` 9, `failed` 0, `errored` 0, `schematic_failed` 0,
`unfinished` empty. `pin_count_mismatch`, `pin_order_mismatch` and `backend_failure` are
null. `body_bias.status` is `biased`. `model_mismatch.kind` is `count_only` (finger
decomposition), as in the earlier probe records. Each corner on each leg has empty
diagnostics and `produced_value: true`.

## Local control at the same commit

`PDK_ROOT=/tmp/issue61-pdk sim/gpio-pex/run.sh --probe` on the same host at `2504115`, exit 0,
`9 rows, 0 errored`; klt 0.10.0, KLayout 0.30.14, this host's ngspice-47.

- All nine rows are identical to the fleet run at the precision klt reports: schematic,
  extracted and delta on every row. There is no difference to report.
- Identical between the two reports: the extracted netlist hash, `reference_netlist_sha256`
  (`b4a17eb01449cf08a62913a12152157c6d3c011be96e197479d48e1d01c6cadc`), the request
  (`46c00c8e1fe547230be93cdd3498bd7bdc0542631b738d5bccd7f4f963106953`), the testbench
  (`1fd045afe2c33613da37a03da7a830b6cec117bfa0ee1a8385001aff7d9fa4f1`), the deck and the
  layout input.
- The two reports differ only in `netlist.path` and `reference_netlist.path`: the fleet run
  wrote inside the repository (`scope: repo`), the local run in a temporary directory
  (`scope: external`). The extracted request and testbench files differ only in that embedded
  output path.

The values are also those of `../20261210T0850Z-probe-header/record.md`, which used the same
layout file.

## Limits of this record

- One deck and one corner (`typical`, 25 C): nine rows. It carries no PVT coverage and is
  not an item-7 verdict. The grid and the per-row item-7 reading belong to #20.
- This run used the layout as it stood at `2504115` (GDS sha256 `2a489f66...`). PR #266, for
  #253, merged at 09:40 UTC after the run and replaced `layout/gf180_io_ring.gds` (now
  `5e79317a87f5152daf2530980de70b53252b29afe8dcd0cffac63fcfd2a9c71d`), and #256 is still
  changing it. The proof is not repeated for those layouts; #20 covers the final layout.
- klt warns that the client's KLayout engine, 0.30.14, is not the 0.30.13 klt 0.10.0 was
  tested against (`klayout_version_mismatch: true`). The verdict is unaffected, klt states,
  but an extracted netlist's device parameters and parasitic R and C can differ between
  engines. The `run.sh` default client does not pin KLayout. The local control used the same
  engine and gave the same netlist hash.
- `engine_build_comparison.status` is `mismatch` on both legs: the worker's ngspice-47 build
  differs from this host's, so results from the two can differ in principle. Here they agree.
- Two earlier launches on 2026-12-23 (07:17 and 07:28 UTC, from `loom-crew-7`, on the PR #260
  branch before it merged) were refused with `batch_no_capacity`. The #61 thread attributes
  them to stale admission holds (2AMLogic/2am#10100), which closed as completed at 08:23 UTC.
  This run did not read the admission ledger. It records only that both of its jobs launched.

## Files

- `pex-vol_5v.json`: the `klt pex` report, as the run wrote it to `pex/vol_5v.json`, moved
  unedited. Its `netlist.path` (`.../pex/vol_5v.spice`) and `reference_netlist.path`
  (`.../requests/gpio.spice`) name the run's output layout.
- `extracted-gpio.spice`: the extracted netlist, as the run wrote it to `pex/vol_5v.spice`,
  moved unedited.
- `reference_netlist.path` names the generated `requests/gpio.spice`, which `gen_requests.py`
  regenerates on every run. It is not committed, as in the earlier probe records.

## Reproducing

```sh
uvx --from volare volare enable --pdk gf180mcu --pdk-root /tmp/issue61-pdk \
    -l gf180mcu_fd_pr c6d73a35f524070e85faff4a6a9eef49553ebc2b
PDK_ROOT=/tmp/issue61-pdk sim/gpio-pex/run.sh --probe-batch   # fleet
PDK_ROOT=/tmp/issue61-pdk sim/gpio-pex/run.sh --probe          # local control
# the rewritten DUT the extracted leg's worker verified (a14d5ba6...):
sed -e '305s/A=178P P=55.6U/area=178p pj=55.6u/' \
    -e '307s/A=178P P=55.6U/area=178p pj=55.6u/' extracted-gpio.spice | sha256sum
```
