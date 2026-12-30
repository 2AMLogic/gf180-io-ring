# layout

Generated layout of the 5 V I/O ring (T1 item 2). Nothing here is ESD-rated or
qualified. The stream is `klt drc` clean against klt's open `gf180mcu` deck only
(T1 item 3, `manifests/evidence/item3.md`, which lists what that deck does not
check); it is LVS-compared against the item-1 netlists with `klt lvs`
(T1 item 4, `manifests/evidence/item4.md`, which states what that compare does
and does not cover). The four supply rails are `klt erc` checked on the
assembled ring (T1 item 11, `manifests/evidence/item11.md`, which states what
that run does and does not cover).

## Regenerate

```console
klayout -b -r layout/gen_ring.py             # writes layout/gf180_io_ring.gds
layout/regen.sh                              # checks KLayout is in 0.28.16..0.30.12, runs gen_ring.py twice (about 25 s each), asserts equal bytes, updates manifests/evidence/item2.json
layout/regen.sh --check                      # regenerate and byte-compare to the committed stream without writing item2.json
python3 -I layout/selftest.py                # version-guard and provenance selftest (stub klayout; chained in CI)
klayout -b -r layout/check_connectivity.py   # shorts / opens / unreached nets per cell
layout/rail_resistance.sh                    # rail and pad-clamp resistance per cell, from the committed stream (--selftest, --out FILE)
```

Write mode (`layout/regen.sh`) probes `klayout -v` before the first generator
invocation and refuses to run or open `manifests/evidence/item2.json` for
writing if the probe fails, is unreadable, or falls outside `0.28.16` through
`0.30.12` inclusive. When the regenerated GDS SHA-256 matches the existing
envelope, write mode preserves `provenance.klayout_version` and every recorded
reproduction tied to that digest (running either `0.28.16` or `0.30.12` leaves
both records intact and byte-stable). If a layout change produces a new GDS
SHA-256, records for the old hash are dropped and only the running release is
recorded against the new hash; update the cited GDS `content_hash` for item 2 in
`manifests/gf180-io-ring.json` and regenerate the verdict of record (see
`manifests/README.md`).

Check mode (`layout/regen.sh --check`) performs a byte comparison only and does
not apply the write-range guard or touch `manifests/evidence/item2.json`, so a
newer KLayout release can be evaluated before deciding whether to widen the
tolerated range.

Pins and policy ([DR-0007](../spec/decisions/0007-klayout-version-range-for-layout-regen.md),
[operator ruling on issue #146](https://github.com/2AMLogic/gf180-io-ring/issues/146#issuecomment-7361966748),
2026-12-02 UTC, round `20261201-r23`, question
`r23-io146`, option `a`):

- **Tolerated KLayout write range (policy):** `0.28.16` through `0.30.12`
  inclusive (`klayout -v`).
- **Recorded KLayout reproductions (evidence):** the committed stream
  (`sha256:6d38fffb4df36d2907f107f27dc0b7e781fc4b52562ee7e71663ce9264cd866c`) was
  produced and reproduced under KLayout `0.30.12`. No other release in the
  tolerated range has a recorded reproduction of this stream; the `0.28.16` record
  belonged to an earlier one.
- **klt:** `0.8.0` on KLayout `0.30.12`, for every DRC, LVS and ERC report
  (`uvx --from "klayout-tools==0.8.0" --with klayout==0.30.12 klt`). Without the second pin
  uv installs whatever `klayout` wheel is newest.

The stream is written with `gds2_write_timestamps = False`, so it is byte-stable
(the byte hash of two runs matched). CI does not run `regen.sh --check` (CI has
no KLayout installed); CI runs `layout/selftest.py` via
`sim/characterization/selftest.py` to test the write guard and provenance logic.

PDK: open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` (`gf180mcuD`, as
resolved by `klt pdk find`); layer numbers are from its
`libs.tech/klayout/tech/gf180mcu.lyp`. This is the revision the spec geometry
used (the item-1 attestation pins the sim side to `c6d73a35…`; see
`spec/io-ring.md` §Geometry).

## Contents

`gf180_io_ring.gds` is one stream: cells `gpio`, `dvdd_pad`, `dvss_pad`,
`core_pad`, `corner`, `filler` (10 µm), `filler_5`, `filler_1`, and `io_ring`
(closed ring, 4 corners + 4 sides of GPIO, `DVDD`, GPIO, `DVSS`, core-supply,
filler; same mix as `design/io_ring.sch`). Cell and pin names follow
`design/*.spice`. `filler_5`/`filler_1` are not instantiated in the ring.

`m=` copies of a device are drawn as separate devices (`klt lvs` expands `m` into unit
devices). The `DVDD`/`DVSS` pad clamp is 48 such copies in rows of 2 + 2 with a shared
P+ tap bar between the pairs, so every NCOMP stays within the 5/6 V tap distance. The
core-supply pad clamp is 56 copies drawn the same way (3.3 V devices, 0.6 um channel, no ESD
marker); its rows fit under the generator's 346 µm limit (an assertion in `build_clamp_pad`). The clamp
FETs and the inverter that drives their gate have a column of Via1 over half of every finger;
all other devices have one Via1 per source or drain column.

## Standalone analog GPIO

`gpio_analog.gds` contains one 75 × 350 µm cell for the tied-rail 3.3 V row.
Coordinates below are in µm from its lower left, with the bond edge at y = 0.
The pad opening is (9.5, 4) to (65.5, 60), inside the 60 × 60 µm Metal5 landing.
For #250 use **Metal5 (37.5, 32)** at the landing and **Metal2 (72, 347.5)** at the
centre of the 1 × 1 µm core-side `AIN` pin. They are two locations on one drawn
conductor. Preserve both locations when extracting the resistance between them.

The Metal3/4/5 abutment stubs follow `STUBS` in `gen_ring.py`. Each Metal5 stripe
extends its full stub height across x = 0–75. A Metal5 bridge over x = 2–73 and
y = 240–247 joins `DVSS` to `VSS`. A second bridge over the same x range and
y = 294–311 joins `DVDD` to `VDD`.

| Joined rail, left to right | Typical at 25 °C | High at 25 °C |
|---|---:|---:|
| `DVDD` and `VDD` | 0.02728 Ω | 0.03347 Ω |
| `DVSS` and `VSS` | 0.02968 Ω | 0.03663 Ω |

The [metal extraction](gpio_analog/rails.json) groups shapes by connected metal
and vias alone and meshes them at 1 µm maximum spacing. Each terminal spans all
Metal5 stripe ends of the joined rail on one edge. The high case uses 0.102 Ω/sq
on Metal1–4, 0.049 Ω/sq on Metal5 and 15 Ω per via cut. See
[Rail resistance](#rail-resistance) for the sheet model. These values are for
one cell and edge ports. #246 measures the assembled pulse path.

From the repository root, generate with KLayout 0.30.12 and compare the stream:

    klayout -b -rd cell=gpio_analog -r layout/gen_ring.py
    git diff --exit-code -- layout/gpio_analog.gds
    layout/regen.sh --check

Reproduce the [DRC](gpio_analog/drc.json), [LVS](gpio_analog/lvs.json) and resistance
reports with:

    klt_check=(uvx --from klayout-tools==0.10.9 --with klayout==0.30.14 klt)
    "${klt_check[@]}" drc layout/gpio_analog.gds --deck gf180mcu --top gpio_analog --format json > layout/gpio_analog/drc.json
    "${klt_check[@]}" lvs layout/gpio_analog/lvs-request.json --format json > layout/gpio_analog/lvs.json
    "${klt_check[@]}" drc --check layout/gpio_analog/drc.json
    "${klt_check[@]}" lvs --check layout/gpio_analog/lvs.json
    layout/rail_resistance.sh --gds layout/gpio_analog.gds --cells gpio_analog --out layout/gpio_analog/rails.json

The open gf180mcu DRC deck reports zero violations. LVS matches the extracted
devices, including MOS oxide flavour. The [LVS request](gpio_analog/lvs-request.json)
replaces exactly the three schematic metal-link resistors with their intended
shorts on the reference side. The layout side is extracted directly from the GDS.
These checks are pre-silicon evidence for the standalone cell.

## Wiring

`gen_ring.py` wires each cell from its `design/<cell>.spice`, not from a net
table. Terminals (`Wiring.terminal`) are: source/drain straps on Metal2 (source
columns at the top of the fingers, drain columns at the bottom), one poly
contact per gate bar, the diode plates, the MOS-capacitor gate and diffusion
strips, one Metal2 tie per tap ring, and the `A OE IE PU PD Y` pins. A
grid router (Metal2/3/4, 0.78 µm grid, 0.4 µm wires) joins the terminals of
each net.

Pad clamps (issue #256): the way from the bond landing to each clamp diode and from each
diode's tap ring to its rail is drawn wide, with arrays of cuts between the layers, because
a 1.33 A pulse through the router's wires would have dropped tens of volts before it reached
a diode. The landing carries Metal3 and Metal4 under all of it, with Via4 and Via3 arrays in
the 2 µm between the pad opening and its edge and no cut under the opening. Each diode has a
plate of Metal2, Metal3 and Metal4 that runs down to the landing. Each tap ring sits in a
frame of Metal1 to Metal4 that reaches 1 µm towards the diode's plate, out into the free metal
beside it and up to y = 97.5 µm; it is open towards the landing, where the plate passes, and
the ring's bottom bar has Metal1 and Metal2 only. The `DVSS` frame lies under the `DVSS`
stripe (y = 70 to 85 µm) and meets it through Via4. A tab of `DVDD` Metal5 (y = 86.5 to
97.5 µm, x = 1.5 to 73.5 µm) lies over the `DVDD` frame for the same purpose and reaches the
`DVDD` stripe on three stems, each under 30 µm wide: Metal5 may not run wider than that
without slots (`MSLOT5.1`), and the landing is the only Metal5 of the cell that is exempt,
being under a pad. Cuts sit on a 0.62 µm lattice, the array spacing of the DRM's `Vn.2b`. The
router knows all of this metal (`Wiring.wide`, `plate`, `on_rail`), keeps its own wires 0.3 µm
from it and drops no cut of its own within a lattice pitch of an array cut. No device, well
or implant layer changed.

Rails: every stub runs across the cell as a Metal5 stripe of its full height, so a rail's way
through a cell is a set of parallel wide stripes. The stripes of one net are tied to each other
by a Metal4 trunk on each side of the cell (columns 0, 2, 4, 6 for `DVSS`, `DVDD`, `VSS`, `VDD`;
mirrored on the right edge) with Metal3 bars and Via3 to every stub. In the corner each stripe
turns as an L of Metal5 of its full width, the L's nested so that none crosses another; a thin L
of Metal4 with Metal3 bars ties the stripes of one net.

Rail to clamp, in the three supply pads (`clamp_metal`): a source plate and a drain plate of
Metal2 cover the fingers of each clamp row, eight vertical straps on Metal3 and Metal4 alternate
between supply and ground over the whole clamp, and Via2, Via3 and Via4 arrays join plates,
straps and stripes. A 2 µm spine in the middle carries the clamp gate net to every row. The
trigger inverter hangs on its own length of strap, joined to the rail and not to the clamp rows
below, so the clamp's own voltage drop is not taken off its gate drive. In `core_pad` the straps
replace the `VDD` and `VSS` trunks, each `VDD` and `VSS` stripe is doubled in Metal4, and the free
Metal5 beside the stripes is used too, because these rails have two short stripes each and the
tighter budget.

Net labels sit on a Metal2 pad of every terminal, so `klt components` and
`layout/check_connectivity.py` can name each component.

## Per-cell status

| Cell | Drawn | Placeholder / not drawn |
|---|---|---|
| all pad cells | 75 × 350 µm boundary; `DVDD`/`DVSS`/`VDD`/`VSS` stubs 1 µm wide on Metal3/4/5 (joined by Via3/Via4) at x = 0–1 and 74–75, y ranges per spec; a Metal5 stripe of full stub height joining each pair; Metal4 trunks and Metal3 bars, or the clamp straps, tying all stubs of a net | per-stub heights (7 or 15 µm; top `DVSS` stub 6 µm) are my choice within the spec's extents, so rails do not overlap |
| `gpio` | Metal5 60 × 60 µm landing at (7.5, 2) with a Pad opening (2 µm enclosure), on Metal3 and Metal4; both pad clamps at 10 × 17.8 µm, each in its own tap ring; every transistor of `gpio.spice` at its W/L/nf (driver 16 × 5 µm PMOS / 8 × 5 µm NMOS), thick ones under Dualgate, grouped by (type, oxide, bulk net) in tap rings tied to that bulk net; all 34 nets wired (level shifters, NAND/NOR, Schmitt, input stage, pad); `A OE IE PU PD Y` Metal2 pins on the core edge | devices are grouped by flavour, not placed by function, so signal nets run long |
| `dvdd_pad`, `dvss_pad` | devices of the netlist (MOS cap, 48 copies of `XMN_clampio` with 10 fingers each in rows of 2 + 2, each under its own ESD implant, others) with tap rings; all nets wired (`tio`, `gio`, the four rails); wide metal from the `DVDD`/`DVSS` stripes to the clamp; the two cells are identical per the netlists | – |
| `core_pad` | 3.3 V devices of the netlist with tap rings; all nets wired; wide metal from the `VDD`/`VSS` stripes to the clamp | – |
| `corner` | 355 × 355 µm boundary; rail stubs on its right and top edges; each stripe turned as a Metal5 L of full width | – |
| `filler*` | 1/5/10 µm × 350 µm boundary with rail stripes edge to edge | – |

What the drawing does not settle: `DVSS`-bulk and `VSS`-bulk NMOS groups sit on
the one p-substrate (no deep-Nwell isolation is drawn), so the substrate taps of
both domains share the substrate; LVS reads that as one net `DVSS|VSS`, so the
item-4 compare declares `hints.short_nets` `DVSS`/`VSS` (see
`manifests/evidence/item4.md`).
The Metal2/3/4 wiring is inside the `klt drc` run below (spacing, width and
enclosure of Metal1-4 and Via1-3 are in the deck); that deck does not check density, and
the PDK's runset finds it too low (below). The
router leaves sub-minimum gaps between shapes of one net, so each wired cell closes
gaps under 0.3 µm on Metal2 after routing (`Wiring.close_gaps`), and `gpio` and the
supply pads on Metal3 and Metal4 as well.

Tap spacing for 5/6 V devices: 15 µm, the published maximum (`DF.13`, `DF.14`, 5/6 V
column), derived in [DR-0013](../spec/decisions/0013-mv-tap-spacing.md); the 20 µm stand-in
is withdrawn from the spec row. The runset implements it as `DF.13_MV` and `DF.14_MV`, and
klt's deck checks it (`comp.tap_distance.nwell.mv.1`, `comp.tap_distance.psub.mv.1`): both are
in `coverage.rules_checked` of the committed DRC report (`manifests/evidence/item3/io_ring.json`,
`status: clean`, no violations). That is evidence for those two checks only. The check selects
whole active polygons, so a long active with one end near a tap passes (klt's approximation D1),
and it reads no Contact or Metal layer, so the tie of each tap ring to its rail is evidenced
separately (below, and `manifests/evidence/guard_rings.md`). LVPWELL, `latchup_mk` and the
guard-ring rules are not covered by that pass.

## Rail resistance

From `layout/rail_resistance.sh` on the committed stream, in ohm, at the PDK's typical values
(Metal1–4 0.09 Ω/sq, Metal5 0.04 Ω/sq, 4.5 Ω per via cut, 25 °C). `rail_resistance.py` states
the method. *Edge to edge* is the way through the cell to its neighbours, all stripes of the rail
together; for the corner it is right edge to top edge. *Rail to clamp* is from both cell edges to
the middle of every clamp finger.

| Cell | `DVSS` | `DVDD` | `VSS` | `VDD` |
|---|---|---|---|---|
| `gpio`, edge to edge | 0.036 | 0.035 | 0.214 | 0.214 |
| `dvdd_pad`, `dvss_pad`, edge to edge | 0.034 | 0.036 | 0.214 | 0.214 |
| `dvdd_pad`, `dvss_pad`, rail to clamp | 0.023 | 0.020 | – | – |
| `core_pad`, edge to edge | 0.037 | 0.040 | 0.121 | 0.091 |
| `core_pad`, rail to clamp | – | – | 0.040 | 0.029 |
| `corner`, edge to edge | 0.063 | 0.061 | 0.277 | 0.319 |

At the PDK's high values (0.102 and 0.049 Ω/sq, 15 Ω per cut) the ways to the clamp rise to
0.053 Ω on `DVSS`, 0.047 Ω on `DVDD`, 0.071 Ω on `VSS` and 0.056 Ω on `VDD`, and the metal gains a
further third at 125 °C.

The stream before issue #253 had 33 to 43 Ω edge to edge in `gpio`, 12 to 26 Ω in the corner, and
1.3 to 4.2 Ω from a rail to its clamp. With the core clamp's channel at 0.8 um it was 0.112 Ω edge to
edge and 0.032 Ω to the clamp on `VSS` (0.058 Ω high). Each clamp row is now 8 um narrower, so in
`core_pad` the outer `VSS` strap overlaps its Metal2 plate by 0.9 um, under the 1 um `clamp_metal`
needs for a Via2 array, and has no Via2 onto the plates (1078 cuts before). The `VDD` straps are
inner and unchanged.

What these resistances do to the clamp pulse is simulated in `sim/rail-clamp-routed`. Its latest
record is of an earlier stream (`f0d018ea…`). On this one the `core_pad` and `gpio` networks
differ. In `core_pad` no entry differs by more than 2 %, some are slightly higher, by up to 1 %,
and no `core_pad` value above changes at the digits shown. The rails of `gpio` also differ: `DVDD`
is 12 % lower and `DVSS` 2 % lower, and `VSS` and `VDD` are unchanged at the digits shown. Not
included here: contacts, diffusion and the substrate. Current density and electromigration are
not evaluated.

## Pad-clamp resistance

Also from `layout/rail_resistance.sh` on the committed stream, in `gpio`, in ohm at the typical
and at the high values (25 °C). *Landing to diode* runs from the middle 10 × 10 µm of the
landing (Metal5, where the current is taken to enter) to the Metal1 of the clamp diode, on the
`PAD` net. *Tap ring to rail* runs from the Metal1 of the diode's tap ring to both cell edges of
its rail. The diode's Metal1 and the tap ring are each one node in the solve, so both are lower
bounds of what the drawn metal gives.

| Clamp diode | Landing to diode, typical / high | Tap ring to rail, typical / high |
|---|---|---|
| `D_dn`, to `DVSS` | 0.137 / 0.234 | 0.051 / 0.102 |
| `D_up`, to `DVDD` | 0.122 / 0.215 | 0.063 / 0.109 |

The previous stream, which left the landing through one Via4 and a 0.4 µm wire and tied each
tap ring through one Via1, gave 27.3 and 24.6 Ω from the landing to the two diodes and 10.3 and
32.2 Ω from the tap rings to the rails at typical values (70.5, 67.5, 32.2 and 66.0 Ω at the high
ones): more than 30 V at 1.33 A before the current reached a diode. What the new resistances do
to the forward drop is simulated in `sim/pad-clamp-routed`. Its latest record is of the stream
`0d3fb21c…`, before the device-rule fixes of issue #276; the resistances above are the same on
both at the digits shown.

## Checks run

- `klt drc` (klt 0.8.0, deck `gf180mcu`) over `io_ring` and each of the eight
  cells: `status: clean`; envelopes in `manifests/evidence/item3/`. Clean was
  reached by geometry (Nplus/Pplus extension of 0.4 µm beyond comp and gate
  region, diode tap rings 1.5 µm clear of the diode, one Dualgate marker over
  stacked rows, Metal2 gap closing), not by waivers or rule subsets. This
  covers the Metal2/3/4 wiring and its vias.
- The PDK's own DRC runset over `io_ring` (`manifests/evidence/item3/pdk/run.sh`): 6 violations,
  all density minimums, down from 158,834 on the stream `f0d018ea…`. `manifests/evidence/item3.md`
  lists them and says why they remain. The constants that answer to it are at the head of the device primitives in
  `gen_ring.py`.

- `klayout -b -r layout/check_connectivity.py`: for `gpio`, `dvdd_pad`,
  `dvss_pad`, `core_pad` and `corner`, no conductor carries two net labels, no
  net label sits on two conductors, and every net of `design/<cell>.spice` has a
  conductor (34, 6, 6, 6 and 4 nets). It is a label-based geometric check, not
  LVS: a device placed with the wrong terminal would pass it.
- `klayout -b -r layout/check_guard_rings.py`: every transistor copy and clamp
  diode of `gpio`, `dvdd_pad`, `dvss_pad` and `core_pad` lies inside a tap ring
  of the matching type whose COMP, implant and Metal1 are closed, on the net of
  its bulk terminal (`VSS`/`VDD` for the core-domain devices, not
  `DVSS`/`DVDD`). `check_guard_rings_controls.py` cuts and mistypes rings in a
  scratch copy and expects it to fail. It does not check the foundry's `GR.*`
  rules. Record and limits: `manifests/evidence/guard_rings.md`. Re-run both
  after any change to the stream.
- `klt components` (Metal2–5, Via2–4, 0.8.0) on `io_ring`: `DVSS`, `DVDD`, `VSS`
  and `VDD` are each one ring-wide component across all abutments and corners.
- `klt cells layout/gf180_io_ring.gds`: `io_ring` instantiates `core_pad`,
  `corner`, `dvdd_pad`, `dvss_pad`, `filler`, `gpio`; bboxes 75 × 350, 355 × 355,
  10 × 350 (also asserted by the generator).
- Earlier pass (#15): `klt components` over Metal3/4/5 + Via3/Via4 showed every
  stub merged with its neighbour's across each abutment; the stubs of one net
  were then separate segments, now they are one conductor (above). This is
  geometric continuity; the ERC run is item 11 (#24, `manifests/evidence/item11.md`).
