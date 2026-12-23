# gpio-pex

T1 item 7 (post-layout verification): the item-5 GPIO spec suite re-run on the netlist extracted
from `layout/gf180_io_ring.gds`, reported by `klt pex` as a per-corner, per-row
schematic-vs-extracted delta. **Status: not met.** See the latest record's `record.md`.
The deployed runner is klt 0.10.0, which carries the diode `area=`/`pj=` fix. On 2026-12-23
`--probe-batch` ran the one-corner `vol_5v` probe on the fleet (#61), at the layout of commit
`2504115`: both legs numeric, nine rows, none errored, equal to a local `--probe` at the same
commit ([record](records/20261223T092413Z/record.md)). Two earlier launches that day were
refused with `batch_no_capacity`. The 19-request grid has not run; that is #20.

```console
sim/gpio-pex/run.sh           # 19 requests, each a `klt pex --backend batch` (fleet only; no local fallback)
sim/gpio-pex/run.sh --probe   # one corner of one deck, local, for debugging
sim/gpio-pex/run.sh --probe-batch   # the same corner on the batch fleet; writes records/<UTC stamp>/
```

`gen_requests.py` calls `../gpio-corners/gen_requests.py` (one corner grid, not two) and inlines
the PDK switch-parameter include, because `klt pex` swaps exactly one `.include`, the DUT. Requests
are selected by what the deck instantiates, not by name: only a deck carrying the `.include
gpio.spice` card (the cell the pex run extracts) is kept; a deck for any other DUT (the `dvdd_pad`
rail clamps `esd_rail` and `esd_rail_release`) is removed from the output directory, `.sp` and
`.json`, so a new non-GPIO deck in the corner generator cannot silently break pex generation. The
client default is klt 0.10.0 (`run.sh`), the runner image's version; `--tie-declared-pins` binds the merged `DVSS`/`VSS` net to both declared pins (DR-0004).
The generator writes the design cell with its `.subckt gpio` header in `EXTRACTED_PINS` order
and wires each `Xdut` in that order. The runner reads the generated header for `klt pex --pins`
so the extracted cell presents the same interface. The pinned-PDK probe compares this header
edit with the former schematic wrapper. [Measurements and reports](records/20261210T0850Z-probe-header/record.md)
Records under `records/` are append-only. Do not edit the layout or netlists from here.

`run.sh` passes `--pdk "$VARIANT"` (the `sim/pdk.json` variant, `gf180mcuD`) next to `--pdk-root`
and fails if a report's `provenance.pdk.name` differs. Without `--pdk`, klt picks a variant from
the shared `<rev>` directory (it picked `gf180mcuA` in `records/20261027T1000Z-probe/`). Pex figures
are citable only from records whose `provenance.pdk.name` is `gf180mcuD`.

## Extracted-leg diode parameters (#61)

klt 0.9.0 writes diodes with `A=`/`P=`, which ngspice rejects (`ngspice_fatal` on every extracted
leg). The fix shipped in klt 0.9.2: `klt pex` adapts the diode cards before submitting the
extracted request, so the submitting client needs it as well as the runner image. `run.sh`
defaults to klt 0.10.0, which carries the fix and matches the runner's major.minor.

A worker's stores may lack the pinned open_pdks revision. Install it in a throwaway store and set
`PDK_ROOT`, as `../gpio-corners/README.md` describes ("The pinned revision on the worker"); `run.sh`
uses it to find the models and unsets it before calling `klt`, so they are staged with the job.
See `records/20261109T2200Z-probe-klt-diode-fix/record.md`.
