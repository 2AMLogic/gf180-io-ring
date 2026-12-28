# sim/gpio-corners — the drawn GPIO cell against the ratified spec rows

T1 item 5 (tracker #5, issue #18): PVT corner-matrix simulation of `design/gpio.spice` (the
cell from #14) against `spec/io-ring.md` §GPIO electrical targets and §ESD evidence, with
per-row pass/fail and the binding corner recorded. Pre-silicon simulation only: **no cell
here is ESD-rated or qualified.** A row that misses its target is reported as a miss; no
spec row is relaxed.

## Cold start

    sim/gpio-corners/run.sh                    # 26 requests -> `klt sim` batch fleet
    sim/gpio-corners/run.sh --only esd_rail_release   # one request into a new record
    sim/gpio-corners/run.sh --only esd_cross_domain,esd_cross_domain_noclamp,esd_cross_domain_nojunction
    sim/gpio-corners/run.sh --dry-run          # generate and validate every request; no simulation
    sim/gpio-corners/run.sh --resume RECORD    # finish an interrupted run; a finished record is left as it is
    sim/gpio-corners/run.sh --probe            # local, ONE corner per deck (typical, 25 C): debug only
    python3 -I sim/gpio-corners/cite.py RECORD manifests/gf180-io-ring.json   # cite it as item 5 evidence

A run writes `records/<UTC stamp>/` (append-only: never edit or delete one):
`record.md` (per-row verdict, worst value, binding corner and supply pair, the quoted
DR-0002 limitation), `rows.json`, `results.tsv` (every point), the generated netlists and
requests, and one `klt/<request>.json` envelope each. It exits non-zero if the env check
fails, a batch submit fails (there is **no local fallback**), or any corner has a missing,
errored or non-finite measurement. A row that misses its target does not fail the run: it is
the result, and the request's envelope reads `fail`, which keeps item 5 unmet.

`--only STEM[,STEM...]` accepts exact request names (for example `esd_rail_release`). It writes
the selected requests, netlists and design includes into a new record. The runner accepts
one mode per invocation. If a new run or probe collides with an existing UTC timestamp,
it exits before writing to that record.

Use `--resume RECORD` to continue an interrupted batch run. Before retrying a request
without a readable JSON report, the runner copies its previous stderr, partial report and
`record.txt`, when present, into a separate directory under `superseded/`. This preserves
the diagnostic from each capacity refusal (`batch_no_capacity`).

`origin.txt` holds the time, the repo commit and the PDK pin the requests were prepared under,
and `origin.sha256` the digests of it and of the prepared inputs. `--resume` reports that origin,
not the time and commit of the resuming checkout. It leaves a finished record (`result=PASS`, or
`PROBE`) unchanged, and it refuses an unfinished one whose digests are missing or do not match: to
change a request, start a new record. The records committed before these files existed have neither.

The model source path and digest that `meta.txt` (so `record.md`) reports are read from the
record's own saved requests (`models.lib`) and envelopes (`staged_model_inputs[].source_sha256`),
never from the resuming host's PDK store: a resume under another `PDK_ROOT` reports what the
fleet was given, a field the saved evidence lacks reads `unavailable`, and requests that
disagree are each listed.

Then regenerate `manifests/gf180-io-ring.signoff.json` (see `manifests/README.md`).

In the [2026-10-28 batch record](records/20261028T182957Z/record.md), “DR-0004”
refers to the clamp budget subsequently accepted as [DR-0008](../../spec/decisions/0008-core-rail-clamp-budget.md).
The coupling decision kept its original number, [DR-0005](../../spec/decisions/0005-vdd-dvdd-coupling.md).

## `--probe` records are not evidence

`--probe` writes a `records/<UTC stamp>/` of the same shape as a batch run -- `meta.txt`,
`results.tsv`, `rows.json`, `record.md`, the netlists and requests, one `klt/<request>.json`
each -- so a probe is reproducible and reviewable instead of vanishing into a temp dir. It is
still **not evidence**, in three ways that `record.md` and `meta.txt` both state outright:

- **One corner.** Typical process, 25 C, with all nine (`DVDD`, `VDD`) instances still present
  in the gpio decks. No process or temperature spread, which is where this bench's ESD and
  timing rows are binding.
- **The host's engine, not the fleet's.** `--probe` runs the host `ngspice` and the host-wide
  `klt`, where a batch record is made with the runner image's ngspice-46 through the pinned
  `uvx --from klayout-tools==0.8.0 klt` client. `meta.txt` records both.
- **Mechanically refused as a citation.** The record carries `result=PROBE` in `record.txt` and
  `probe=true` in `meta.txt`, and `cite.py` exits on either without touching the manifest. A
  probe record is structurally citable -- it has the same envelopes -- so this is a check
  rather than a naming convention.

A probe never fails the pass: a deck that errs locally is the thing being debugged, so
`record.txt` carries `probe_rc` and `collect_rc` and the run still exits 0. Records are
append-only like any other: never edit or delete one.

## What runs

`gen_requests.py` writes one `klt sim` request per (deck, supply mode), each 5 process x
3 temperature = 15 corners, with the spec limit as the measurement's own `limits`.
`DVDD` (nominal -10 % / nominal / +10 %) crossed with core `VDD` (2.97 / 3.3 / 3.63 V) is
nine independent DUT instances in one netlist, not a `corners.params` axis (see "Client and
fleet" below): 135 points per row.

| Request | Analysis | Row(s) |
|---|---|---|
| `vol_*`, `voh_*` | op | VOL / VOH drop at 4 mA (5 V), 2 mA (3.3 V) |
| `edges_*` | tran | rise / fall 10-90 % into 15 pF |
| `xfer_*` | tran (slow PAD ramp up/down) | VIL (Vt-), VIH (Vt+), hysteresis |
| `cap_*` | ac, 1 MHz | PAD capacitance, input mode |
| `pullup_*_nominal`, `pulldown_*_nominal` | op, 1 corner | pull R 25-100 kohm at nominal (typical, 25 C) |
| `pullup_*`, `pulldown_*` | op | the same over the whole grid, report only |
| `esd_pad` | op | pad clamp diodes in the cell, forward drop at 1.33 A and 1 mA |
| `esd_rail` | tran, 130 ns | `DVDD`-`DVSS` rail clamp **unpowered**: peak `DVDD` under the pulse |
| `esd_core_rail` | tran, 130 ns | peak `VDD` of the unpowered core rail clamp against the 4.0 V budget |
| `esd_rail_release` | tran, 5 us | the same clamp with the rail **powered**: release after the pulse, report only, with a per-corner release assessment |
| `esd_core_rail_release` | tran, 5 us | the core clamp with `VDD` **powered** at 3.3 V: the same, report only, with its own release assessment |
| `esd_cross_domain` | tran, 130 ns | the same pulse from `DVDD` into `VDD` and the reverse, through both unpowered rail clamps, report only |
| `esd_cross_domain_noclamp`, `..._nojunction` | tran, 130 ns | negative controls on scratch copies of the return-side cell: clamp FET removed, or its drain/source junctions removed |

## Conventions and limits

- **Thick-oxide process variation.** The pinned process sections share the 6 V clamp model
  card and supply corner-specific parameters, including a threshold offset. How well those
  corners cover silicon spread remains open (DR-0003 Amendment 3). The `fs` and `sf`
  corners use typical passives.
- **VIL/VIH convention**: receiver convention (Vt- >= 0.3·DVDD, Vt+ <= 0.7·DVDD); the spec
  text does not state one. `Y` is read at `VDD`/2.
- **ESD assumptions, not spec rows**: 1.33 A is 2 kV / 1.5 kohm HBM arithmetic and the 3.0 V
  forward-drop budget is the one recorded in `design/README.md`. The spec states no number
  for either. Turn-on (forward drop at 1 mA) is reported without a limit.
- **Device voltages during ESD simulation.** The unpowered rail decks save the peak and a
  late rail voltage. The release decks also measure the clamp gate. The sources searched
  for DR-0012 yielded no gf180mcu model-validity interval for these devices. Some signed
  device voltages cross a measured sweep endpoint, and the whole-GPIO pad bench leaves
  diode branch current unknown. DR-0012 recommends retaining the existing budgets.
  [Proposed DR-0012](../../spec/decisions/0012-model-validity-limit-on-simulated-esd.md)
- **Declared gaps** (manifest `spec_rows`): none. DR-0008 gives the core `VDD`-`VSS` clamp a 4.0 V peak budget
  (an assumption, not a spec row) and the `esd_core_rail` request checks it; DR-0005 retires the
  `VDD`/`DVDD` coupling as not applicable.
  The 15-corner record is [20261225T131144Z](records/20261225T131144Z/record.md); its two controls
  were run at one corner only ([note](records/20261225T131144Z/NOTE.md)).
- **Cross-supply path** (`cross_domain.py`, DR-0005 Amendment 1). `record.md` gives, per polarity and
  corner, the voltage between the supplies and of each supply to ground, and the currents of both clamp
  FETs split into channel and drain junction. It carries no limit. To remove a junction the control
  sets `ad`/`as` to 1e-20 m2 and `pd`/`ps` to 1e-12 m, **not** 0: at exactly zero area and perimeter
  ngspice substitutes a default saturation current and the junction conducts more, not less.
- **Core rail clamp.** `esd_core_rail`: the same 1.33 A / 10 ns-rise pulse into `VDD` of
  `core_pad.spice`, peak `VDD` against 4.0 V, at the 15 corners. The clamp is 56 x 100 um via `m=56` with
  a 0.6 um channel, and the trigger inverter `pfet` 8 x 50 um, `nfet` 4 x 70 um (DR-0003 Amendments 2
  and 5). **The 15-corner record is [20261223T132711Z](records/20261223T132711Z/record.md)** (batch
  fleet, runner klt 0.10.0, ngspice-47), the whole bench on the 17.8 × 17.8 µm clamp diodes of
  [DR-0013](../../spec/decisions/0013-pad-clamp-diode-size.md): worst 3.492 V at `ss`/125 °C, 15 of 15
  within 4.0 V. With the channel at 0.8 um it was 3.881 V (`20261028T182957Z`, the last record on the
  178 µm² diodes, which item 5 cited before).
  With the drawn metal included the same pad peaks at 3.757 V
  ([`sim/rail-clamp-routed`](../rail-clamp-routed/records/20261223T101014Z/record.md)).
- **Rail clamp on the fleet.** `gen_requests.py` always writes the `esd_rail` request: a 1.33 A /
  10 ns-rise pulse into `dvdd_pad.spice`, peak `DVDD` against the 6 V budget (the `*_06v0`
  device class of `design/README.md`; an assumption, not a spec row). Simulated clamp behaviour
  only: no cell is ESD-rated or qualified. The fleet (ngspice-46) fails to bin any single
  instance wider than about 100 um (`could not find a valid modelname`, klayout-tools#1214; it is
  not reproducible on the host): a 600 um clamp FET and a 160 um driver both erred there, so
  wide devices are drawn as `m=` copies of at most 100 um (clamp 48 x 100 um since issue #38, `pfet` driver
  2 x 80 um). The ngspice-42 probe (about 11.7 V) of the earlier record is not evidence.
  The trigger `cap_nmos_06v0` makes the transient fragile ("timestep too small" at some
  corners), so the request carries `.options itl4=1000 gmin=1e-9 reltol=0.01 abstol=1e-10
  rshunt=1e12`; the earlier tighter sets are kept under the record's `superseded/`.
- **Rail clamp release, rail powered** (`esd_rail_release`). DR-0003 Amendment 1 item 3 recorded
  release after the pulse and absence of latching as **Not evaluated**: `esd_rail` leaves the
  rail unpowered and stops at 130 ns, inside the 100 ns plateau, so it measures no recovery at
  all. `esd_rail_release` is the same pad cell and the same 1.33 A / 10 ns-rise pulse with
  `DVDD` held at its nominal 5 V through a 50 ohm series resistance, over a 5 us window (about
  ten times DR-0003 decision item 1's "order of 0.5 us" trigger RC design intent), read at
  4.5 us. **Every row is report-only and carries no limit**: the spec states no release
  criterion, and `esd_rail`'s 6 V budget is an assumption about the *unpowered* deck, so
  reusing it here would be inventing a limit. The two decks start from different quiescent
  states and answer different questions - this one is not a second opinion on `esd_rail`'s
  peak, and its own peak row is context, not a verdict. The duty and ceiling question for
  that peak - which stress events the clamp must handle when the rail is already up, and
  under what number - is DR-0006 (`spec/decisions/0006-powered-rail-transient-duty.md`,
  ratified): the powered-rail transient is outside the ratified clamp duty and the row
  stays report-only until the operator ratifies a powered-state stress row and sources a
  ceiling. The series resistance and the window
  length are declared bench assumptions (`gen_requests.py` documents how each was chosen), not
  spec rows; the current row is the whole rail's current, clamp plus trigger, not the clamp
  FET's drain current. Simulated clamp behaviour only: no cell is ESD-rated or
  qualified.
  **The 15-corner record is [20261223T132711Z](records/20261223T132711Z/record.md)** (batch
  fleet, runner klt 0.10.0, ngspice-47; first [20261221T042931Z](records/20261221T042931Z/record.md)):
  15 of 15 corners released. Its `record.md` carries
  a **release assessment**: each corner's gate, `DVDD` and rail current read against three
  declared bench assumptions (`collect.py`, `REL_*`: gate under 0.5 V, `DVDD` within 1 % of
  5 V, rail current under 100 uA), which are not request limits and not spec rows, so klt
  grades nothing on that deck and `cite.py` has no row for it. At 4.5 us the gate is
  3.73-8.75 uV, `DVDD` 4.99997-4.99999 V and the rail current 0.249-0.645 uA. The powered
  peak over the grid is 8.27-9.10 V, context only (DR-0006). The assessment is a simulated
  release assessment, not a ratified limit; `record.md` lists what a release criterion would
  have to state as an open question for a decision record. DR-0003 Amendment 3 is the
  decision-record entry.
- **Core rail clamp release, rail powered** (`esd_core_rail_release`). The same question for
  `core_pad`: `VDD` held at 3.3 V through 50 ohm, the same pulse and window, `DVDD` at 0 V (the
  cell has no device on it), report only. The release rules are the `DVDD` ones scaled to 3.3 V
  (`CORE_REL_*`: gate under 0.33 V, `VDD` within 1 %, rail current under 66 uA).
  **The 15-corner record is [20261225T114522Z](records/20261225T114522Z/record.md)**: 15 of 15
  corners released. The powered peak over the grid is 7.60-8.10 V on a 3.3 V rail, reported
  without a limit and covered by no ratified duty or ceiling (DR-0003 Amendment 6).
  [DR-0011](../../spec/decisions/0011-powered-core-rail-transient-duty.md) (Proposed) is
  the record for that question, awaiting the operator's ruling: its host probes show the
  clamp gate driven at roughly half its unpowered voltage from a powered start, with about
  30 % of the pulse carried by the clamp's modelled impact-ionisation current.

## Client and fleet

The published fleet runner is klt 0.10.0 (`klt sim --backend batch --dry-run` reports it as
`published_runner` without a submit; it was 0.8.0 for the 2026-10-28 record) and `run.sh`
submits through a throwaway `uvx --from klayout-tools==0.10.0 klt` (`KLT_CLIENT` overrides
it), so the client and the runner match; the gate is major.minor. Requests are still
submitted one at a time and the supply axes are still instances rather than a
`corners.params` axis; that design is unchanged here. klt's own provenance block reports the
PDK it found on the submitting host (`~/.ciel`, open_pdks `f6eeac7`, which is also what the
runner image carries, with ngspice 47); the models actually simulated are the ones
`stage_model_inputs` ships from the pinned revision in `sim/toolchain.json`, and each
envelope's `staged_model_inputs[].source_sha256` names them.

**The pinned revision on the worker.** A worker's provisioned stores (`~/.volare`, `~/.ciel`)
may not hold the pinned revision: on 2026-12-21 `~/.ciel` held `f6eeac7` only and
`check_env.sh` refused the run. Install the pinned revision into a throwaway store and point
`PDK_ROOT` at it; `check_env.sh` searches that root after `search_roots` and before the home
stores, and still requires the revision exactly:

    uvx --from volare volare enable --pdk gf180mcu --pdk-root /tmp/issue45-pdk \
        -l gf180mcu_fd_pr c6d73a35f524070e85faff4a6a9eef49553ebc2b
    PDK_ROOT=/tmp/issue45-pdk sim/gpio-corners/run.sh --only esd_rail_release

`PDK_ROOT` is read by `check_env.sh` only: `run.sh` removes it from the `klt` calls that
stage models (`env -u PDK_ROOT`). With it set, klt rewrites the netlist's `.include` of the
PDK's `design.ngspice` to `$PDK_ROOT/...` and leaves it to the runner, whose PDK is the
image's and not the pinned tree, so every corner dies on `missing_include`; without it the
include is staged like any other external file, as in every earlier record (the failed
attempt is kept under
`records/20261221T042931Z/superseded/second-submit-pdk_root-include-on-runner/`).

Fleet note: a request normally returns in 1-5 minutes; one (`xfer_3v3`) produced no result
for over an hour and was killed and resubmitted, after which it returned in minutes.
`run.sh` itself has no per-request timeout; wrap `KLT_CLIENT` in `timeout` if that matters.
