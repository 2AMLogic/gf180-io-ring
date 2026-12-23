# sim/characterization

One aggregated, current artifact giving per-spec-row performance across conditions, with
the evidence record behind each number. This is T1 item 8 (issue #21): the corner-matrix
(item 5), Monte Carlo (item 6) and post-layout (item 7) columns, one row per ratified spec
row, and the `"kind": "generic"` envelope that cites the report as item-8 evidence.

    sim/characterization/run.sh           # rewrite report.md, report.json and manifests/evidence/item8.json
    sim/characterization/run.sh --check   # fail if the committed report, envelope or item-8 pin is stale

- `build.py` — the generator. Reads `manifests/gf180-io-ring.json` and, through it, the
  files that manifest cites as T1 item-5, item-6 and item-7 evidence, plus the request
  file each cited `klt pex` report pins (where the post-layout column's limits live) and,
  for the one row named in its `RELATED` table, the latest record of a bench the manifest
  does not cite.
- `run.sh` — runner; `--check` builds into a temporary directory and byte-compares against
  the committed report and envelope, then checks that the manifest pins the envelope it
  would write.
- `report.json` — the machine twin, written first: one object per spec row, every number
  with the cited file it came from.
- `report.md` — rendered from `report.json` and nothing else, so the two forms cannot
  disagree.
- `manifests/evidence/item8.json` — the item-8 evidence envelope, derived from
  `report.json` by the same run.

It runs **no simulation** and needs nothing but `python3` — no klt, no PDK, no
ngspice — which is why `--check` is cheap enough to run on every pull request.

## What this report is not

It aggregates **pre-silicon simulation**. Nothing in it rates or qualifies anything:
the ESD rows are simulated clamp behaviour, and simulated clamp behaviour plus
rule-clean layout is pre-silicon evidence, not an ESD rating.

It is also **not** a second source of truth for the ratified spec. The generator
restates no limit of its own: every limit it prints is read from a cited envelope's
`measurements[].limits`, or in the post-layout column from the request a cited `klt pex`
report pins, and the row spine is the manifest's `spec_rows["5"]`. A changed spec limit
reaches this table only by way of a re-run bench and a re-cited envelope — never by
editing this directory.

## Regenerate it in the same change as the manifest

**Any change to `manifests/gf180-io-ring.json` must come with a regenerated report in
the same pull request.** A new citation, a re-pointed record, a `gap` closed or added
— all of them change this report, and `.github/workflows/signoff.yml` runs
`run.sh --check` on every pull request, so a stale committed report turns that job red
on whichever change moves the manifest next.

Since item 8 is cited, the regeneration is three steps, in this order:

1. `sim/characterization/run.sh` rewrites the report and the envelope, and prints the
   manifest entry that cites that envelope.
2. Put that entry in `evidence["8"]` of `manifests/gf180-io-ring.json` (`file` and
   `content_hash`; `--check` fails until the pin is the envelope the build derives).
3. Regenerate the verdict of record
   ([`manifests/README.md`](../../manifests/README.md)).

## What the grader enforces, and what `--check` has to enforce instead

Measured with `klt signoff` 0.9.2 on this envelope:

| Change | Item 8 in the verdict of record |
|---|---|
| envelope `status` is `fail` | `unmet`, `check_failed` |
| manifest pin is not the envelope's `provenance.input.content_hash` | `unmet`, `stale_evidence` |
| the cited envelope file is missing | `unmet`, `unreadable_evidence` |
| a report file is edited without regenerating the envelope | **still `met`**, with `input_verified: false` on the citation |
| the manifest cites the envelope with no `content_hash` at all | **still `met`** |

The last two rows are why `--check` exists and runs in CI. Item 8 is the one T1 item that
accepts a bare generic envelope, so the grader treats the artifact binding as a disclosure:
it re-hashes the two report files and records `input_verified`, but does not unmeet the
item on a stale binding. `--check` is what refuses a hand-edited report (it byte-compares
both forms against a fresh build) and a missing or stale pin.

The citation carries `attestation: {"tool_produced": false}`, which is accurate: the
envelope is hand-rolled, by this generator.

## The envelope's status is derived, not asserted

`manifests/evidence/item8.json` declares `"kind": "generic"`, `"t1_item": 8` and a
`status` that `build.py` computes from the rows:

> pass only when every spec row of the spine carries at least one cited evidence cell and
> none fails: a declared gap, a row with no cited cell, or a failing or errored corner,
> Monte Carlo or post-layout cell makes it fail.

The rule is in the envelope (`derivation.status_rule`) with the failing and unevidenced
rows named, so a `fail` says which row caused it. A row needs no evidence in every column
to pass: the Monte Carlo column cites 12 of the 21 rows and the post-layout column 19, and
those items are `met` on that coverage, so a row with corner evidence and no Monte Carlo or
post-layout citation is evidenced. A cell with no citation reads `no evidence` and is
never counted as a pass.

`selftest.py` pins the rule in both directions: a delta row failing on the extracted leg,
or a row with neither corner nor post-layout citation, turns the envelope `fail` and names
the row.

## The post-layout column

- **Source.** The `klt pex` reports the manifest cites for item 7, each a per-corner,
  per-measurement schematic-versus-extracted delta. The cell reports the extracted leg's
  point closest to its limit (the same normalized margin as the corner column), that
  point's `delta_pct` against the schematic leg of the same run, and the largest shift of
  the row.
- **Limits come from the request the report pins.** A `klt pex` report compares two legs
  and carries no limit. Each names its `klt sim` request by path and digest; the request
  is re-hashed before it is read, and its `measurements[].limits` is what the extracted leg
  was graded against. Four of the 19 reports (the per-supply pull sweeps) have no
  corner-matrix companion, so for them the pinned request is the only limit source.
- **Report-only points.** A measurement whose request declares no limit is carried as the
  row's range and shift, never as a verdict. The spec bounds the pull resistances at
  nominal only; their per-supply sweeps are characterisation, and the cell says so.
- **The schematic leg is the corner record.** Where a corner-matrix envelope of the same
  request is cited, each delta row's schematic value is compared with it, and the report
  states how closely the two agree, so the shift is known to be against the same baseline
  as the corner column.
- **Not every row has one.** The grid extracts the `gpio` cell alone, so the two rail
  clamps, drawn in other cells, have no post-layout row and read `no evidence`.

A build is refused, not approximated, when a cited report pins a request that no longer
re-hashes to the recorded digest, lacks a delta row for a declared measurement at a
compared corner, or is cited for a row that none of its delta rows reaches.

## Related records and open findings

One row has a record the manifest cites for no item that a reader must see next to it:
`esd_pad_clamp`, whose cited figure is the clamp path with ideal wiring, while
[`sim/pad-clamp-routed`](../pad-clamp-routed/README.md) measures the same drops with the
drawn metal in series. `RELATED` in `build.py` names that bench; on every build the
generator reads the bench's **latest** record and renders what it measured, with the
record's own status and the issue tracking it. Records are append-only and named by UTC
stamp, so a new record on a new layout or a new diode updates the line without an edit
here.

The finding is disclosed in the row, in its own section and in the envelope
(`derivation.related_records`). It is **not** folded into the envelope's `status`, which
follows the cited cells: the bench measures a different deck (the whole current in one
diode behind the extracted metal) that the manifest cites for no item, and folding it in
would make items 5 and 8 disagree on one row. When the latest record is within its budget,
the line stays, since the cited evidence still does not show it, but the report calls it a
related record rather than an open finding and drops the issue link. If the manifest ever
cites that record, it leaves `RELATED` and becomes a column.

## Caveats the report carries, and why they are there

**The columns do not always share a limit.** Four rows (`vil_5v`, `vih_5v`,
`vil_3v3`, `vih_3v3`) carry a different limit in the corner-matrix column than in the
Monte Carlo column. Both are correct readings of the one ratified rule
(VIL <= 0.3 * `DVDD`, VIH >= 0.7 * `DVDD`): the corner matrix evaluates it at the
binding `DVDD` extreme and the Monte Carlo campaign at nominal `DVDD`. The report
renders the Monte Carlo limit inline for those rows. Neither is relaxed and neither is
reconciled — reconciling them would be a spec change and belongs in a decision record.
Where a post-layout limit differed from its corner-matrix limit the report would render
that inline too, and say that the two records did not come from one request.

**Monte Carlo is never corner coverage.** Every cited yield campaign samples the model's
`statistical` section with both statistics switches on, so each sample draws global
(die-to-die) spread as well as device mismatch, around the typical centre
([`DR-0010`](../../spec/decisions/0010-monte-carlo-global-spread.md),
[`sim/mc/README.md`](../mc/README.md)). No skewed section is sampled, and the temperatures
cited differ per row (three for the output-level and transfer rows, 25 C alone for the pull
devices). A Monte Carlo figure therefore cannot stand in for a missing corner verdict, and the
report says so in each cell and in its methodology section, which names the sections it read
from the cited envelopes' `source_corners` rather than asserting them.

**The row-to-file mapping is asserted, not derived.** The manifest states which spec
rows each envelope is evidence for; `klt signoff` records every item-5 row source as
`asserted`. This report inherits that assertion. It checks the mapping for consistency
— a cited row no measurement can supply, an ambiguous join, or a measurement base name
unknown to `ROWS` all fail the build loudly, for the corner, Monte Carlo and post-layout
citations alike. The ambiguous-join refusal is literal: a cited row that no measurement
reaches fails the build even when the cited file carries unmatched measurements that could
be piled onto it, since those would be rendered against the orphan row's own limits at
exit 0. `selftest.py` pins the refusal for the corner mis-citation shapes and the
post-layout one, beside the benign unmatched population — but nothing here independently
proves that a given envelope measures the row it is cited for.

**Content hashes are not verified here, with one exception.** The manifest's item-5
`content_hash` is the envelope's own `environment.netlist_sha256`, not the sha256 of the
cited file, and item-6 citations carry none. The exception is the request each `klt pex`
report pins: it is the source of a limit, so it is re-hashed against the report's
`request_sha256` on every build. Artifact freshness is otherwise `klt signoff`'s job,
which `.github/workflows/signoff.yml` already enforces on every pull request.

**"No evidence" is never a pass, and neither is a number without a limit.** Each spec row
carrying a `gap` string reads `no evidence`, quoting that string. A row with no item-7
citation reads `no evidence` in its post-layout cell and says so. A post-layout
measurement with no limit is reported as a range and a shift, marked report-only. The gap
set is read from `spec_rows["5"][*].gap` on every build and is never hard-coded, so the
report follows the manifest when a gap is closed or added.

## Design notes

- **The spine is the manifest, not the spec document.** `spec/io-ring.md` names its
  parameters in prose and carries no row ids, so the ids come from
  `manifests/gf180-io-ring.json` `spec_rows` and the report links the spec section for
  the human-readable parameter name.
- **`rows.json` and `results.tsv` are not read.** They sit in the grid record directories
  and are convenient, but the manifest cites neither, and this report's provenance has to
  be the manifest's. Each cited corner envelope already carries the per-measurement
  reduction (`measurements[].worst_case`), and each cited `klt pex` report its per-corner
  delta rows, so nothing in the collectors' logic is reimplemented here. `rows.json` makes
  a good independent cross-check for a reviewer precisely because it is not an input.
- **The measurement base-name map is imported, not retyped.** `ROWS`, `CONTEXT`, `KEY`
  and `fmt` come from `sim/gpio-corners/collect.py`, loaded **by path**
  (`importlib.util.spec_from_file_location`) rather than through a `sys.path` insert:
  `sim/mc/collect.py` is also named `collect`, so a path insert would make which module
  wins depend on insert order.
- **The alias map is the one real design decision.** Item 5 names measurements
  (`r_pullup`, `vf_up_hbm`) while the manifest cites those envelopes for single spec
  rows (`pull_5v`, `esd_pad_clamp`), and item 6 splits the pull devices into their own
  spec rows (`pullup_5v`, `pulldown_5v`) which project back onto the spine's `pull_5v`.
  One `ALIAS` map in `build.py` covers both directions and the post-layout delta rows,
  and is printed in the report so the join is auditable rather than implicit.
- **The binding point is the least *relative* margin.** One envelope carries nine
  supply instances whose trip-point limits scale with `DVDD`, so the smallest absolute
  margin is not always the binding one. This is the same normalization
  `sim/gpio-corners/collect.py` applies.
- **Where a row's cited campaigns disagree, the weakest is reported** — the lowest
  confidence-interval low bound for Monte Carlo, the least relative margin for the
  corner matrix and for the post-layout extracted leg.
- **The envelope binds the set, not one file.** `provenance.input.paths` names both
  report files and `content_hash` is klt's input-set digest over them (the manifest pins
  that digest, not the hash of the envelope file), the same form item 1 uses.

There is no `klt` verb that produces this artifact at the signoff pin
(`klayout-tools==0.9.2`): `klt report` refuses a `klt sim` envelope outright
(`unrecognized shape (schema_version=3)`) and `klt signoff --manifest` grades T1-T4 tier
*items*, not spec *rows*. Two gaps are filed upstream per the repo's friction protocol,
both tool-scoped:

- `2AMLogic/klayout-tools#5691` (closed by klt #6255, after 0.9.2) adds a `spec_rows[]`
  table to `klt signoff --manifest` reports, carrying the corner and yield columns per
  row. It does not read `klt pex` reports, so it would replace at most this generator's
  first two columns, and only after a pin bump — the "One klt pin" question in
  [`ROADMAP.md`](../../ROADMAP.md). The post-layout column and the item-8 envelope stay
  here either way.
- `klt signoff --attest 8`, the tool-produced item-8 envelope, needs an
  `envelope_checks` command per cited envelope, "one that fails when it is stale", and
  at 0.9.2 no `klt sim`, `klt yield` or `klt pex` report has a `--check` verb to be that
  command. That is why this envelope is derived here rather than attested by klt, and
  why its citation reads `tool_produced: false`; the gap is filed as
  `2AMLogic/klayout-tools#10803`.
