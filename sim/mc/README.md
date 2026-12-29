# sim/mc — Monte Carlo evidence for the own-design GPIO (T1 item 6)

`klt yield` evidence for the statistical rows of `spec/io-ring.md` §"GPIO electrical targets":
input thresholds (VIL/VIH), hysteresis, pull-up / pull-down, and VOL / VOH, at 5 V and 3.3 V
`DVDD`. The cell is the block's own `design/gpio.spice`, **not** the foundry `bi_t` (that is
`sim/gpio-bi_t/`, comparison only). Pre-silicon simulation: **no ESD claim**. Each sample
draws **global (die-to-die) spread and device mismatch** around the typical centre
([DR-0010](../../spec/decisions/0010-monte-carlo-global-spread.md)). No skewed process
section is sampled.

## Model finding (pinned open_pdks `c6d73a3`, variant `gf180mcuD`)

Recorded with the commands that produced it; `$F` is `sm141064.ngspice` from `sim/check_env.sh`.

| Question | Answer | Command |
|---|---|---|
| Defaults off? | `design.ngspice` sets `sw_stat_global = 0`, `sw_stat_mismatch = 0`, `mc_skew = 3`. Every sample is identical unless the netlist turns them on. | `grep -n "sw_stat_global\|sw_stat_mismatch\|mc_skew" $PDK_MODELDIR/design.ngspice` |
| Global hooks reach the 06v0 FETs? | **Yes, and only in `.LIB statistical`.** 17 `nfet_06v0`/`pfet_06v0` parameter lines carry `*sw_stat_global*mc_skew` (e.g. `nfet_06v0_vth0='(8e-3*mc_sig_vth+28e-3*mc_sig_vthN)*sw_stat_global*mc_skew'`), and all 17 are inside `.LIB statistical` (lines 566 to 710). So are all 16 for the 3.3 V FETs. `typical` and the four corners set fixed values instead, so `sw_stat_global=1` does nothing there. The first campaign (below) loaded `typical`. | `sed -n '/^\.LIB statistical/,/^\.ENDL/p' $F \| grep -E "(nfet\|pfet)_06v0" \| grep -c sw_stat_global` |
| Does `statistical` go on top of a corner? | **No.** It sets the same MOS parameters as `typical`, `ff`, `ss`, `fs` and `sf` and includes other cards for the PMOS and the 3.3 V devices. A one-device deck loading both does not simulate on ngspice-47, in either order: 15 `redefinition of .subckt ..., ignored` warnings, then `Undefined parameter [var_vth]` (DR-0010). | `sed -n '566,710p' $F \| grep -n "^ \.lib"` |
| Mismatch reaches the 06v0 FETs? | Yes: the `nfet_06v0` and `pfet_06v0` subcircuits instantiate `m0 ... delvto='mis_vth*sw_stat_mismatch' mulu0='1-mis_k*sw_stat_mismatch'`, with `mis_vth = agauss(0, var_vth, 1)` (Pelgrom `par_vth/sqrt(area)`). `nfet_06v0` has `par_k = 0` (V<sub>th</sub> mismatch only); `pfet_06v0` has both. | `grep -n "^.subckt \(n\|p\)fet_06v0 " -A32 $F` |
| Pull devices? | The pull-up/pull-down are `pfet_06v0`/`nfet_06v0` channels (`XMP_pu`, `XMN_pd`), **not** poly resistors, so they see the MOS hooks above. The cell has no resistor, so the known gf180mcu resistor-mismatch gap (`mis_r` ships disabled) does not touch these rows. | `grep -n "XMP_pu\|XMN_pd" design/gpio.spice` |

`klt sim` reports `family_mismatch` for the cell as `other`/`active: null` (it classifies the
hierarchy, not the underlying devices); that is the tool's "not independently verified", not
a finding about the devices. The campaign shows empirically that both hooks are live:
`collect.py` refuses any sample set with zero spread, `run.sh --negative nostat` shows the
guard firing when the switches are left at their default 0, and the switch controls (below)
show which switch moved each row.

`collect.py` also reads every request. A netlist that sets `sw_stat_global=1` over a section
other than `statistical` samples no global spread, and that passed the first campaign because
mismatch alone moved every row. The collector now refuses it, as it refuses a switch left off,
a report that names another model deck, and a nominal record without both switch controls.

The deck check needs the pinned model: `collect.py` hashes `$PDK_MODELDIR/sm141064.ngspice` and
compares it with every report's `provenance.deck.content_hash`. `run.sh` gets `PDK_MODELDIR` from
`check_env.sh` and passes it to the collector on both of its calls (run, resume and
`--negative`), so a campaign checks every report's deck without the caller exporting anything.
A collector that cannot locate the model does not skip the check: it refuses the record (exit 2,
and `run.sh --negative` then exits 2 without counting the control). A direct `collect.py` call
needs `PDK_MODELDIR` exported.

## Campaign (reduced, by design)

A full 5 × 3 × 3 corner × MC grid is not run. Each request is one process entry with
`monte_carlo` `n = 300`, `seed = 20261027`, `vary = both`:

- **Process**: the `statistical` MOS section with typical diode, resistor and MOS-cap
  sections (DR-0010). Each sample draws every global variable once, which is one die. The
  skewed sections `ff`, `ss`, `fs` and `sf` are not sampled: `statistical` cannot be loaded
  with one. The five-process sweep (item 5) remains the process bound for the rows graded over
  it; the pull rows are graded at nominal only (DR-0010, decision 3).
- **Variation**: global and mismatch. Every netlist sets `sw_stat_global=1 sw_stat_mismatch=1`.
- **Temperature**: −40 / 25 / 125 °C for thresholds, hysteresis, VOL, VOH. Pull rows are
  "at nominal" in the spec, so 25 °C only.
- **Supply**: nominal `DVDD` (5.0 V and 3.3 V), core `VDD` = 3.3 V. The supply-corner spread is
  covered by the PVT records, not repeated here.
- 22 requests × 300 samples = 6600 units, plus 10 known-bad variants, 10 switch controls and
  one repeat run (6300 units), all through `klt sim --backend batch`.

Threshold resolution: the receiver flips within one timestep, so Vt± are interpolated on the
time grid. The ramp is 5 V in 100 µs with `tmax` 0.1 µs, i.e. 5 mV of grid, which is far below the
margins to the limits but is the floor of the measured spread (a reported spread below ~2 mV is
grid-limited, not device-limited). The smallest threshold spread in the cited record is 18 mV,
so no row is grid-limited.

Spec limits ride in each request (`measurements[].limits`, `target_yield` 0.98 (a campaign choice: the spec states no yield; with zero failures n = 300 gives a Clopper-Pearson lower bound of 0.9878, so 0.99 would need n >= 369)). Receiver
convention (as in `sim/gpio-bi_t`, the spec does not state one): VIL row = lower trip
Vt− ≥ 0.3·`DVDD`; VIH row = upper trip Vt+ ≤ 0.7·`DVDD`.

## Cold start

    sim/mc/run.sh                            # KLT_SIM and KLT_YIELD default as under "Tool constraints"
    sim/mc/run.sh --dry-run                  # generate, `klt sim --dry-run`, check seed determinism
    sim/mc/run.sh --negative rx|pull|nostat  # must exit 1 and say "failed as it must"
    sim/mc/run.sh --resume records/<stamp>   # finish an interrupted campaign; a complete record is left as it is

Exit 0: all rows meet their target yield. Exit 3: data valid but a row misses its limit (the
record says which; the spec is not relaxed). Exit 1: invalid data or a harness failure. Exit 2:
usage, the environment check, or a negative control that could not be judged (`collect.py`
refused the record for another reason, crashed, or found no pinned model): that is not the
control failing, and it is not counted.
Records under `records/<UTC stamp>/` are append-only. `meta.txt` names the section, the
switches and the Monte Carlo settings of every request group in the record, read from the
requests themselves, so controls and known-bad variants are described too.

`PDK_ROOT` is read by `sim/check_env.sh` only. `run.sh` unsets it before any `klt` call: with
it set, klt leaves the netlist's `design.ngspice` include to the runner, whose PDK is the
image's, and every unit dies on `missing_include`
([`sim/gpio-corners/README.md`](../gpio-corners/README.md), "The pinned revision on the worker").

`origin.txt` holds the time, the repo commit and the PDK pin the requests were prepared under, and
`origin.sha256` the digests of it and of the prepared inputs. `--resume` reports that origin, not
the time and commit of the resuming checkout. Of a complete record (`result=PASS` or `ROWS_FAIL`)
it changes no byte and exits with the status of that verdict; an unfinished one whose digests are
missing or do not match it refuses: to change a request, start a new campaign. The committed
records predate these files and have neither.

    python3 -I sim/mc/selftest.py            # no PDK, no fleet: campaign verdicts, resume and the collector's guards

`selftest.py` cold-starts a copy of `run.sh` with a stand-in for everything it calls and checks
that `record.txt`, the terminal message and the exit status give the same verdict for every
combination of submission status, repeat run and collector status, and that a resume reports the
first campaign's time, commit and PDK pin, leaves a complete record byte-identical and refuses a
record without a verifiable origin. It then runs `collect.py` on synthetic records, with a double
for `klt yield`: the first campaign's request shape, a global-only control with no spread, a
missing control, a foreign deck hash and a model that cannot be located are each refused, and a
valid record passes with the control columns. Last, the production `run.sh` and the production
`collect.py` run together with `PDK_MODELDIR` absent from the caller's environment: a campaign
passes with every deck hash checked, a report from another model deck is refused on a cold start
and on `--resume`, and `--negative` counts only the control's own failure: rows that miss their
limits (for `nostat`, its refusal), never a collector that refused the record for another reason,
crashed, or could not check the decks. `pnpm test` and CI run it.

### Tool constraints met while building this

- **Two klt installs, both from PyPI.** The fleet runner is pinned to klt 0.10.9
  (`infra/aws/batch-image-pins.env` in 2AMLogic/2am; the published image reported 0.10.0 on
  2026-12-23, and the gate is major.minor), so `KLT_SIM` defaults to a throwaway
  `uvx --from klayout-tools==0.10.9 klt`. `klt yield` needs the `klt_yield_native` extension,
  which ships as the `yield` extra, so `KLT_YIELD` defaults to
  `uvx --from klayout-tools[yield]==0.10.9 klt`. Neither is the host-wide klt. The first record
  used a 0.8.0 client and a yield build made from a klayout-tools checkout.
- **`PDK_ROOT` breaks the batch run.** See above. `run.sh` did not unset it before, and its
  default client was 0.8.0, which the 0.10 runner refuses.
- **OpenMP oversubscription on the fleet.** The runner does not pin `OMP_NUM_THREADS`; with
  several units per instance a transient that takes 0.4 s alone takes minutes (8 identical units:
  all timed out at 100 s), while operating-point decks are unaffected. Each netlist carries
  `.control` / `set num_threads=1` / `.endc`, which restores 0.4 s per unit. (`.options
  num_threads` and `options.threads_per_worker` had no effect on the runner.)
- **Fleet capacity and credentials.** A launch refused at the fleet's capacity cap waits with
  backoff inside klt (`--wait-for-capacity 600`). A submit can also fail outside klt's control:
  on 2026-12-23, 15 of 58 submits died on `batch_launch_credentials` (`No credentials found in
  credential_source referenced in profile batch-runner-submit`, the worker's EC2 instance
  metadata under load). `run.sh` fails the run, keeps the record and names the request;
  `--resume` resubmits only the requests without a report. The cited record needed two resumes.
  Nothing falls back to local ngspice.
- **Duplicate report copies.** klt 0.10 writes its report into its `-o` directory as well as to
  stdout. `submit()` removes that copy when it is byte-identical to the report it captured, so
  the record carries each report once. The batch receipts stay under `art/`.
- **Job-ceiling warning.** klt 0.10 warns that a 300-unit request's conservative bound
  (`timeout_s` × units) exceeds the fleet's 3600 s whole-job ceiling. The bound assumes one
  unit at a time; these jobs took 12 to 63 s.

## Negative controls

`--negative rx` shrinks the Schmitt feedback devices (`XMN_st3`/`XMP_st3`, `W` → 0.3 µm) and
`--negative pull` cuts the pull channel lengths to 1/4 (floored at 0.7 µm), each with the **same seed** and request
shape as the nominal campaign, on `statistical` with both switches on; `collect.py` pairs them
with `klt yield-samples` and requires `negative_control.verdict = detected` for `hyst` and
`r_pulldown`. The pull-up has no control of its own: the pull-down control exercises the same
flow and the pull-up rows are graded against their limits directly. `--negative nostat` leaves
`sw_stat_*` at 0 and must be refused for zero variance. Determinism: `--dry-run` shows
identical per-sample seeds on regeneration, in the known-bad requests and in the switch
controls, and each record resubmits `pulldown_5v_25C` and requires bit-identical values.
- **Out-of-bin length fails the whole job.** A negative-control deck with `L` below the 06v0 model
  bin (0.375 µm) made the fleet job fail at once with no per-unit result, so `--negative pull`
  floors the shrunk length at 0.7 µm.

A control counts as having failed as it must only on the evidence it exists to give. For `rx`
and `pull` that is the known-bad variant's rows missing their limits, which `collect.py` reports
as exit 3, the status of a nominal row miss; `run.sh` counts only that status and exits 1. Every
other collector outcome voids the control: `run.sh` exits 2, says so, and does not count it. A
collector refusal for another reason (a bad request shape, a bad report, a foreign deck, a `klt
yield` failure, a control not `detected`) and a crash both exit 1, so neither can pass for the
seeded defect; no pinned model is exit 2. `nostat` is counted on its refusal (exit 1) as before.

## Switch controls

A zero-variance check cannot tell which switch moved a row, and it passes whenever mismatch
alone moves. That is how the first campaign went unnoticed. The record therefore carries two
controls, the five decks at 5 V and 25 °C run a second and a third time on `statistical` with
the campaign's seed:

| Control | Request directory | Netlist | Report directory |
|---|---|---|---|
| global only | `ctl-global/` | `sw_stat_global=1 sw_stat_mismatch=0` | `control/global/` |
| mismatch only | `ctl-mismatch/` | `sw_stat_global=0 sw_stat_mismatch=1` | `control/mismatch/` |

`collect.py` holds both to the request-shape and spread checks, so a global-only control that
loads `typical`, or whose samples do not move, is refused. `results.tsv` and `table.md` list
each control's standard deviation beside the matching nominal row, with `spread from`, the
switch that produced the larger one.

## Results

**Rerun outstanding (#275).** The record below predates the 17.8 × 17.8 µm clamp diodes of
[DR-0014](../../spec/decisions/0014-pad-clamp-diode-size.md). It does not describe the current
`design/gpio.spice`, so the signoff manifest does not cite it and T1 item 6 is unmet until a rerun
on that netlist is complete.

`records/20261223T192602Z/` is that rerun, **incomplete and cited by nothing**: it holds only some of
the 43 reports (17 collected, 26 missing) and has no `record.txt`, yield or table. Its requests name
the pinned PDK under `/tmp/pdk284.Ob4s`, which must be installed there first. Use a worker with
`batch-fleet-provision.sh`, the batch submit profile and AWS CLI. For a short session, submit up to
8 missing requests with `klt sim --backend batch --submit-only --wait-for-capacity 600`; retain the
request path, intended report path, and returned job ID in the record so a later session can use
`--job-status` and `--attach` on those same requests. Commit the collected reports between passes.
`pending.tsv` in that record lists eight requests of a 2026-12-28 attempt that uploaded their
inputs but had no launch confirmed when the submitting session ended. At 05:4x UTC that day all
eight still read `pending` and no running or pending instance carried their `JobId` tag, so
attaching to them would only wait. Check `--job-status` and the instance tags first: attach to a
job that has run or has an instance, and submit again otherwise. Install the pinned PDK with
`uvx volare enable --pdk gf180mcu --pdk-root /tmp/pdk284.Ob4s c6d73a35f524070e85faff4a6a9eef49553ebc2b`.
A later attempt the same day started the 29 missing requests, 8 at a time, and stopped after about
17 minutes with none collected: the shared fleet was at its vCPU budget.
`submitted-20261228T0626Z.tsv` in that record lists a later submit-only pass of eight requests. Its
three finished jobs are collected; the other five read `pending`, never started, at 07:36 UTC, so
submit those requests again. A `--batch-set` of the seven missing nominal requests then ran into its
client's 15-minute limit with no report and no job ID saved, so do not rely on it for IDs.
A single `--submit-only` call prints the job ID on stderr before it uploads
(`klt: batch job <id> submitting to ...`): keep that stream. `submitted-20261228T0756Z.tsv` holds the
one such ID, from a call stopped after 100 s; check its `--job-status` before attaching.
`submitted-20261229T2048Z.tsv` in that record lists eight requests submitted on 2026-12-29 and not
collected when the session ended about 19 minutes later. No instance carried their `JobId` tag at
21:00 UTC, so check `--job-status` before attaching and submit again if they never ran. No report was
added. A post-layout grid started beside them lost its first six requests to
`batch-fleet-provision.sh launch timed out after 900.0s`, so run the two campaigns in a session long
enough to wait for fleet capacity.
To collect a finished job, run from the request's directory with the client that submitted it,
send the report on stdout to the exact report path `--resume` looks for, and keep `-o` for the
receipt (`-o <dir>` alone writes `<dir>/report.json`, which `--resume` does not read). For example,
from `records/20261223T192602Z/requests/`:

```sh
uvx --from klayout-tools==0.10.9 klt sim voh_3v3_125C.json --backend batch --attach <job id> \
  --format json -o ../art/requests/voh_3v3_125C \
  > ../klt/voh_3v3_125C.json 2> ../klt/voh_3v3_125C.stderr
```

Exit 0 or 3 is a complete report; on any other exit, move the file away before resuming. The three
attaches above took 32 to 35 s each.
`submitted-20261229T2218Z.tsv` lists eight more, submitted on 2026-12-29 with `--wait-for-capacity
600` and stopped by the submitting script's 1000 s limit while still in the fleet launch step: no
report was added. Six post-layout requests started at 22:20 UTC had no report after about 17 minutes
either. Check `--job-status` before attaching to any of them.
When the 43 reports are present, `--resume` runs the collector and repeat check without resubmitting
complete reports. Keep the record uncited until validation completes.

Record `records/20261223T105502Z/` (committed, append-only; `meta.txt` has the pins). Design under
test: `design/gpio.spice` at repo commit `6be166e`, the same netlist as the first campaign;
`gpio.spice.nominal` in the record is the exact netlist. `klt sim` client 0.10.9 on the batch
fleet (runner 0.10.0), `klt yield` over every report. All 43 reports name the pinned model
(`provenance.deck.content_hash` = the sha256 of `sm141064.ngspice` at `c6d73a35`).

- 22 requests × 300 samples, seed 20261027, `vary = both`, `statistical` section, −40/25/125 °C
  for thresholds, hysteresis, VOL and VOH, 25 °C for the pulls, at 5 V and 3.3 V `DVDD`.
- **All 34 measurement rows meet target yield 0.98** with `sample_size = sufficient`
  (Clopper-Pearson lower bound 0.988 at zero failures). No row missed, and no limit was moved.
  `table.md` lists mean, spread, Cpk and the controls per row.
- **The lowest Cpk is 1.79**, on `pulldown_5v_25C`: mean 28.88 kΩ, σ 721 Ω, lowest sample
  26.75 kΩ against the 25 kΩ minimum. The first campaign had 33.4 there, because its spread was
  mismatch only (39 Ω). Next lowest are `pullup_5v_25C` at 3.24 and `pulldown_3v3_25C` at 4.37.
- **The centre does not move.** Every mean agrees with the first campaign's within 0.3 %.
- **The global switch produced the spread** of every kind of row at 5 V and 25 °C. Standard
  deviation, both switches on / global only / mismatch only: upper trip 20.6 / 20.1 / 5.2 mV,
  lower trip 21.9 / 22.2 / 4.1 mV, hysteresis 8.9 / 8.3 / 4.7 mV, pull-up 1003 / 991 / 128 Ω,
  pull-down 721 / 722 / 37 Ω, VOH drop 9.26 / 9.26 / 0.15 mV, VOL 4.62 / 4.61 / 0.11 mV. The
  mismatch-only column reproduces the first campaign's spread.
- **Negative controls:** the mis-sized receiver and the shortened pull devices, same seed, are
  `detected` for hysteresis (6 corners) and r_pulldown (2 modes). `--negative nostat` is refused
  for zero variance. Resubmitting `pulldown_5v_25C` gives bit-identical samples.
- **Not covered.** Mismatch at `ff`, `ss`, `fs` and `sf`, and global spread anywhere but around
  typical (DR-0010).
- Pre-silicon simulation only: no ESD claim, and nothing here rates or qualifies a cell.

### Earlier records (kept, not cited)

- `records/20261223T134322Z/` ran the resized GPIO with the earlier campaign's `typical` MOS section.
  It measures mismatch alone and lacks the switch controls required by DR-0010. The rerun in
  `records/20261223T192602Z/` requests `statistical` and both controls.
- `records/20261028T232951Z/` ran the pre-resize netlist with `sw_stat_global=1` over the `typical`
  section, so its samples carry device mismatch only. Its yields and Cpk values (all above 17)
  describe that and nothing wider. `collect.py` now refuses its request shape. It was the item 6
  record until DR-0010.
- `records/20261027T050850Z/` was run on the previous `gpio.spice` (pull-up `L = 8 µm`, driver
  `W = 40 µm`), where the pull-up (183 kΩ at 5 V, 307 kΩ at 3.3 V) and the 5 V/125 °C VOH row
  missed their limits. The cell was resized on `main` afterwards.
