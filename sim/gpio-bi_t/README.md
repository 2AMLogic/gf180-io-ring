# sim/gpio-bi_t — foundry `gf180mcu_fd_io__bi_t` against the GPIO electrical targets

Comparison anchor for `spec/io-ring.md` §"GPIO electrical targets" (tracker #5). The
foundry cell is simulated across the §PVT corners; the numbers are **reference values,
not results for this block**, and carry no ESD claim.

## Cold start

    sim/gpio-bi_t/run.sh                          # full grid on the batch fleet
    sim/gpio-bi_t/run.sh --resume records/<stamp>  # finish an interrupted run; a finished record is left as it is
    sim/gpio-bi_t/run.sh --dry-run                # extract, generate, validate; no simulation
    sim/gpio-bi_t/run.sh --negative bad-include   # negative control, one local corner: 1 = failed as it must,
                         # also: bad-model-path | bad-load | bad-measure     3 = did not fail, 2 = void (see below)

A passing run exits 0 and writes `records/<UTC stamp>/` (append-only: never edit or delete
one). It exits non-zero if the env check fails (`sim/check_env.sh`), the cell is not found
in the PDK's spice netlist, a batch submit fails (there is **no local
fallback**), or any PVT point has a missing, failed or non-finite measurement.

`origin.txt` holds the time, the repo commit and the PDK pin the requests were prepared under, and
`origin.sha256` the digests of it and of the prepared inputs. `--resume` reports that origin, not
the time and commit of the resuming checkout, and marks a record it completes as such. It leaves a
finished record unchanged, and it refuses an unfinished one whose digests are missing or do not
match: to change a request, start a new record. Both committed records predate these files and have
neither.

    python3 -I sim/gpio-bi_t/selftest.py         # no PDK, no fleet: replay the committed records

`selftest.py` runs `collect.py` over the archived reports of `records/20261023T173526Z` into a
temporary directory and checks the tables of both records below. It also cold-starts a copy of
`run.sh` with a stand-in for everything it calls and checks that a resume reports the first run's
time, commit and PDK pin, leaves a finished record byte-identical and refuses a record without a
verifiable origin; and, with a `klt` double, that each negative control exits 1, 3 or 2 as
described below. `pnpm test` and CI run it.

## Negative controls

`run.sh --negative KIND` runs one probe, a single corner carrying a deliberate defect, locally
(`--backend local`), and `collect.py --probe` judges it. The control counts only the failure its
own defect causes:

| Exit | Meaning |
|---|---|
| 1 | Failed as it must: klt reported the failure `KIND` seeds (next table). |
| 3 | Did not fail: klt exited 0 and the corner passed. The control failed. |
| 2 | Void, not counted: a usage or environment error, or the probe broke another way. klt crashed, left no readable report, the corner failed with other diagnostics, or klt refused the request for another reason. The message names the cause. |

What each `KIND` seeds, and what klt 0.8.0, 0.9.2 and 0.10.11 report for it on the pinned PDK,
where they agree (established 2026-12-23, issues #292 and #295):

| `KIND` | Seeds | Failed as it must (exit 1) when |
|---|---|---|
| `bad-include` | the netlist includes `does-not-exist.sp` | the corner stopped with a `missing_include` diagnostic naming that file |
| `bad-model-path` | `models.lib` under a `missing/` directory | klt refused the request (exit 1, no report) with an error envelope naming that library: `model library not found` |
| `bad-measure` | the transient stops at 1 ns, before the 10–90 % crossings | one `measurement` diagnostic per declared measurement (`produced no value`) |
| `bad-load` | a 1e200 A load current | the corner is in error with exactly the `timestep_too_small`, `nonconvergence`, `measurement` and `analysis_aborted` diagnostics: ngspice finds no operating point |

A probe that passes is exit 3 for every `KIND`. Before this contract any non-zero `klt` or
collector status counted as "failed as it must", so a crashed `klt` (exit 127, no report) passed
all four controls. The probe carries the typical corner of a nominal request, its section bundle
included: with the bare `typical` section ngspice stops at `unknown subckt cap_nmos_06v0` before
any seeded defect is reached, which is what `bad-load` and `bad-measure` used to fail on.

`bad-load` was re-seeded (#295). Its first load, 1 kA, converges on the pinned toolchain
(VOL = 6.53 V), and so does 1e98 A (VOL = 12.2 V), the largest current tried that has an
operating point: from 1e100 A on, none of the currents tried has one. 1e200 A sits about a
hundred decades from that boundary and from the limit of a double.

## What runs

- `run.sh` extracts `gf180mcu_fd_io__bi_t` from the ngspice netlist the pinned PDK ships
  (`libs.ref/gf180mcu_fd_io/spice/gf180mcu_fd_io.spice`) into `bi_t.sp`. The PDK's CDL is
  not read, so a difference between the foundry's two netlists is not checked here. Records
  made before issue #264 say their netlist was translated from the CDL by `cdl2ngspice.py`,
  which is in git history.
- `gen_requests.py` — 8 decks × 2 modes × 3 `DVDD` = 48 `klt sim` requests, each
  5 process × 3 temperature = 15 corners: 720 PVT points. With `KLT_SIM_BACKEND=batch` a
  multi-corner request goes to the Spot fleet; the models are shipped with the job
  (`stage_model_inputs`), so the fleet simulates the pinned revision.
- `collect.py` — checks every report, writes `results.tsv` (every point) and `record.md`
  (one row per spec parameter: foundry value at its binding corner next to the target).

| Deck | Analysis | Measures |
|---|---|---|
| `vol`, `voh` | op | VOL / VOH at 4 mA (5 V) and 2 mA (3.3 V) |
| `edges` | tran | 10–90 % rise / 90–10 % fall into 15 pF |
| `xfer_cs0`, `xfer_cs1` | tran (slow PAD ramp up/down) | Vt+, Vt−, hysteresis, `CS`=0/1 |
| `pullup`, `pulldown` | op | equivalent R at PAD = `DVDD`/2 |
| `cap` | ac, 1 MHz | PAD capacitance, input mode |

## Conventions and limits

- **`VDD` = `DVDD`** (foundry convention). The spec holds core `VDD` at 3.3 V with `DVDD` at
  5 V; this bench does not exercise that level-shifter crossing. Stated in every record.
- **Thick-oxide process corners.** The five process sections vary the parameters of the
  shared 5/6 V FET cards. Both archived records quote the earlier interpretation of this
  sweep. DR-0002 Amendment 1 corrects it and retains the explicit thick-oxide margin.
- **Replay of `records/20261126T170416Z`.** Run `selftest.py`. It re-collects the archived
  reports with `fixtures/pvt-limitation-57b0217.md`, the hash-pinned spec paragraph of that
  date. Two comparisons are byte for byte: the six archived columns of `results.tsv`, and
  `record.md` after removal of the one sentence that describes the `dvdd` column. The current
  `collect.py` adds that sentence and column, so its direct output matches neither file. The
  command in that record's `meta.txt` reads the live spec, so its output also quotes the
  corrected paragraph.
- Pins: `PDRV0=PDRV1=0`, `SL=0`; `CS` is 0 or 1 only in the transfer decks.
- **`DVDD` is split across requests**, not a `corners.params` axis: the fleet worker image
  predates that axis (`params_unsupported_worker`).
- A VIL/VIH row is ranked on Vt / DVDD and its published ratio is taken at the selected
  point's own `DVDD`. The corner ID repeats across the three `DVDD` requests of a mode and
  the `Corner` column names no supply. Every `results.tsv` row states its own supply in the
  `dvdd` column (volts); both committed records predate that column, and there the binding
  supply is only in the per-request report under `klt/`.
- The VIL/VIH rows use the receiver convention stated in the record; the spec does not state one.

## Records

- `records/20261126T170416Z/` is the comparison of record: the same `klt sim` reports as the
  run below, re-collected with the corrected `collect.py` (no simulation). Its `meta.txt` says
  what it corrects and links the run.
- `records/20261023T173526Z/` is the characterization run (48 requests, 720 PVT points,
  completed by `--resume`). Its measurements, jobs and every row but the four VIL rows stand.
  Its VIL rows are superseded: the collector divided the selected lower trip by the lowest
  supply of the mode instead of by the selected point's own `DVDD`, publishing 0.296 /
  0.251 / 0.325 / 0.281 for 0.242 / 0.205 / 0.266 / 0.230 (5 V CS=0 / CS=1, then 3.3 V
  CS=0 / CS=1). The 3.3 V, CS=0 pass was a miss.
