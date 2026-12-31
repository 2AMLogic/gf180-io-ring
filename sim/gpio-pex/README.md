# gpio-pex

T1 item 7 (post-layout verification): the item-5 GPIO spec suite re-run on the netlist extracted
from `layout/gf180_io_ring.gds`, reported by `klt pex` as a per-corner, per-row
schematic-vs-extracted delta. **Status: met.** The grid record is
[`records/20261223T142540Z`](records/20261223T142540Z/record.md): 19 requests, 3034 delta rows,
none errored, every limited row within its limit on both legs, `body_bias.status` `biased`
(no anonymous body net). Each row's delta is explained there from the extracted R/C. Pre-silicon
simulation of a lumped-RC extraction: no cell is ESD-rated or qualified.

```console
sim/gpio-pex/run.sh                     # 19 requests, each a `klt pex --backend batch` (fleet only; no local fallback)
sim/gpio-pex/run.sh --resume RECORD     # re-submit only the requests without a complete report, in that record
sim/gpio-pex/run.sh --probe             # one corner of one deck, local, for debugging
sim/gpio-pex/run.sh --probe-batch       # the same corner on the batch fleet; writes records/<UTC stamp>/
sim/gpio-pex/run.sh --device-only-leg --only STEM   # one request with klt's parasitic-free third leg (a control)
python3 -I sim/gpio-pex/collect.py [--control CONTROL] RECORD spec/io-ring.md   # record.md, rows.json, results.tsv
python3 -I sim/gpio-pex/cite.py RECORD manifests/gf180-io-ring.json             # cite it as item 7 evidence
```

## What the record holds

A run writes `records/<UTC stamp>/`: `pex/<request>.json` (the `klt pex` report of each request),
`pex/<request>.spice` (the extracted netlist each report names; one cell, so the same file in every
request), `requests/` (the generated requests, testbench bodies and the DUT netlist copy) and
`requests.list`. `collect.py` adds `record.md`, `rows.json` (per spec row: the delta over the grid,
the worst point of each leg and the first-order quantity the extracted R/C predicts) and
`results.tsv` (every delta row), `origin.txt` (the time and repository commit of the cold start; the two
records of 2026-12-23 predate it and have none) and `pex.flags` (the extra klt flags a resume must keep).
Records are append-only: never edit or delete one.

The `requests/` files are committed because each report records their digests
(`request_sha256`, `netlist_sha256`, `schematic_netlist_sha256`, `reference_netlist_sha256`):
`klt signoff` re-hashes them on the item-7 citation (`pex_inputs`, `input_verified`), so a citation
is anchored to the exact schematic-side inputs as well as to the layout hash.

## Resuming a record

The fleet refuses a launch at its vCPU budget (`batch_no_capacity`), and a submit can fail before
it reaches the fleet (on 2026-12-23 eleven attempts on eight requests of the grid record lost a leg
to `No credentials found in credential_source referenced in profile batch-runner-submit`, an
instance-metadata credential lookup that failed on the submitting host; 2AMLogic/2am#9953,
again as 2AMLogic/2am#10133). `run.sh` exits non-zero in both cases and never falls back to a
local run. `run.sh --resume RECORD` re-submits only the requests
without a complete report, in the same record: a report is complete when its legs all ran to the
end on the fleet (a `fail` against the limits is a result and is kept; an error is not). Each
re-run request has its earlier report, netlist and stderr moved under `superseded/`, so every
refusal stays in the record; `record.md` lists them.

## Single-pad rail clamps

`sim/gpio-pex/run.sh --rail-clamps` extracts `dvdd_pad` and `core_pad` from the committed ring and
submits the two unpowered item-5 decks to the batch fleet. Add `--probe` to debug both at typical,
25 °C. The supply pads have no bond landing. Each deck connects the current pulse to the single
external pin for both edges of the stressed rail. Both edges of the return rail, the inactive
supply and the other ground are at zero. The lumped extraction resolves one hub per rail.

| Request | Cell | Pulse entry | Return | Peak limit |
| --- | --- | --- | --- | --- |
| `esd_rail` | `dvdd_pad` | `DVDD` | `DVSS` | 6.0 V (DR-0003 Amendment 1) |
| `esd_core_rail` | `core_pad` | `VDD` | `VSS` | 4.0 V (DR-0008) |

The request retains the item-5 transient, including the 1.33 A pulse with a 10 ns rise, the
convergence settings and the DR-0002 grid. Each copied schematic supplies its own pin order.
`--resume RECORD` finishes an interrupted batch run. Cite the completed record with
`python3 -I sim/gpio-pex/cite.py RECORD manifests/gf180-io-ring.json`, then follow the
[item-8 regeneration steps](../characterization/README.md#regenerate-it-in-the-same-change-as-the-manifest).
Citation checks both legs, all 15 peak measurements per leg, the extracted pin order and the
layout hash. The characterization table gives the worst extracted peak. A limit miss stays
in the evidence with its corner and voltage.

## The grid

The grid is the item-5 grid, unchanged: `gen_requests.py` calls `../gpio-corners/gen_requests.py`
(one corner grid, not two) and makes each request pex-shaped. `klt pex` swaps exactly one
`.include`, the DUT, so the PDK switch-parameter include is inlined into the testbench body, which
both legs then share. Requests are selected by what the deck instantiates, not by name: by default only a
deck carrying the `.include gpio.spice` card is kept; the supply-pad decks are outside this GPIO grid. The unpowered
clamp requests run separately with `--rail-clamps`. Every kept deck must
carry an `Xdut` line that instantiates `gpio`, or generation fails.

Which requests make up the grid, and which spec rows their delta rows measure, is declared once,
in `grid.py`: `collect.py` tabulates the measurements it lists and `cite.py` cites the reports it
names, so neither can move without the other. `selftest.py` checks the definition against the
generated requests and the committed item-7 citations.

Both re-hash a record's files through the one digest `sha256_file` in `../gpio_common.py` (the
`sha256:` form `klt` reports name), so the collector's check and the citation's cannot drift on
the prefix or the byte handling; each keeps its own refusal.

The client default is klt 0.10.0 (`run.sh`), the runner image's version. `--tie-declared-pins`
binds the merged `DVSS`/`VSS` net to both declared pins (DR-0004). The simulated `gpio.spice` is
`design/gpio.spice`, unedited: the runner reads its `.subckt gpio` pin order for `klt pex --pins`,
so the extracted leg, the schematic leg and each `Xdut` line use the design's order. Records made
before #271 hold a copy with the header and `Xdut` lines in another order.

The GPIO grid checks for a GPIO instance before submission. If the pins of `design/gpio.spice` were reordered
without the testbenches, the cell would be wired wrongly in both legs: it could show only as a
failed limit, or not show in a deck that does not notice.

`run.sh` passes `--pdk "$VARIANT"` (the `sim/pdk.json` variant, `gf180mcuD`) next to `--pdk-root`
and fails if a report's `provenance.pdk.name` differs. Without `--pdk`, klt picks a variant from
the shared `<rev>` directory (it picked `gf180mcuA` in `records/20261027T1000Z-probe/`). Pex
figures are citable only from records whose `provenance.pdk.name` is `gf180mcuD`.

## Device-only control

`run.sh --device-only-leg --only STEM` runs one request with klt's parasitic-free third leg (the
same devices and junction areas, no R or C cards): each delta row then also carries how much of it
is device representation (schematic to parasitic-free) and how much is parasitics. Such a record is
a control, not item-7 evidence (`cite.py` refuses it); `collect.py --control` reads one into the
grid record, where each controlled row's explanation quotes the measured split.

A third leg whose submission fails is silent in klt 0.10.0: every row reads `device_only_status`
`error` with no value, and the report names no cause and exits 0 (klayout-tools#10787). `run.sh`
treats such a report as incomplete, exits 1, and `--resume` re-submits the request with its third
leg (`pex.flags` records the flags of the cold start).

## What the extraction does not represent

The lumped-RC model is stated verbatim in each report (`extraction.model`) and in `record.md`:
one R per star leg and one C per net, vertical-overlap coupling only, quasi-static. A device the
layout feeds through many contacts but the extractor sees as one terminal (each clamp diode) sits
behind a single leg of several ohms, so in this extraction the HBM current crosses the body diodes
of the driver fingers, not the clamp diode. The `esd_pad_clamp` row shows that the extracted cell
carries the HBM current within budget; how the clamp diode itself is fed, with its drawn metal, is
the subject of [`../pad-clamp-routed`](../pad-clamp-routed/README.md).

## Extracted-leg diode parameters (#61)

klt 0.9.0 writes diodes with `A=`/`P=`, which ngspice rejects (`ngspice_fatal` on every extracted
leg). The fix shipped in klt 0.9.2: `klt pex` adapts the diode cards before submitting the
extracted request, so the submitting client needs it as well as the runner image. `run.sh`
defaults to klt 0.10.0, which carries the fix and matches the runner's major.minor.

A worker's stores may lack the pinned open_pdks revision. Install it in a throwaway store and set
`PDK_ROOT`, as `../gpio-corners/README.md` describes ("The pinned revision on the worker"); `run.sh`
uses it to find the models and unsets it before calling `klt`, so they are staged with the job.
See `records/20261109T2200Z-probe-klt-diode-fix/record.md`.
