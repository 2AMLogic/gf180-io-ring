# Guard rings closed in the committed GDS (issue #306)

Result of `layout/check_guard_rings.py` on `layout/gf180_io_ring.gds`
(`sha256:b470e186c6904c9d80bab4cb7be62e11eb14bcbf5f852a8db2ff663c694cea53`), KLayout 0.30.12:

- `guard_rings/b470e186c690.txt`: one line per device with its ring and net.
- `guard_rings/b470e186c690.controls.txt`: the negative controls
  (`layout/check_guard_rings_controls.py`).

All 244 transistor copies and clamp diodes of `gpio`, `dvdd_pad`, `dvss_pad` and
`core_pad` lie inside a closed tap ring of the matching type (COMP, implant and
Metal1) on the net of their bulk terminal:

| Ring net | Ring type | Devices | Where |
|---|---|---|---|
| `DVSS` | P+ | 116 | `gpio`, `dvdd_pad`, `dvss_pad` |
| `DVDD` | N+ in Nwell | 41 | `gpio`, `dvdd_pad`, `dvss_pad` |
| `VSS` | P+ | 69 | `gpio`, `core_pad` (including its clamp) |
| `VDD` | N+ in Nwell | 18 | `gpio`, `core_pad` |

The Guard rings row of `spec/io-ring.md` names `DVSS` and `DVDD`. The result
supports that wording for the first two lines only. The `VSS` and `VDD` rings are
closed and tied to their devices' bulk, but they are not `DVSS`/`DVDD` rings.

Not covered: the foundry's `GR.1`–`GR.11` marker rules (still unchecked), ring
width, tap distance, latch-up, and MOS capacitors. A break in a clamp ring's
internal tap bar, with the perimeter whole, is not reported. Nothing here says
any cell is ESD-rated or qualified. This record is not cited by the signoff
manifest. Records are append-only: a new stream gets new files.

The previous stream `6d38fffb4df3` remains documented by its [device check](guard_rings/6d38fffb4df3.txt)
and [negative controls](guard_rings/6d38fffb4df3.controls.txt).
