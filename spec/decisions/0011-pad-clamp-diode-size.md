# DR-0011: GPIO pad clamp diodes at 17.8 × 17.8 µm

**Status: Accepted on merge of the pull request that carries it.** Issue #275 left
the choice among its three options to this record. The 3.0 V budget stands, so no
limit is relaxed and no operator ruling is needed.

Everything here is simulated clamp behaviour. No cell is ESD-rated or qualified.

## Context

`design/README.md` "Pad clamp diode sizing" sets an assumed budget of 3.0 V forward
drop at 1.33 A (2 kV / 1.5 kohm, HBM arithmetic; a design target only) for each pad
clamp diode of `gpio`, and sized both diodes at 178 µm² (10 × 17.8 µm) from
`sim/esd_clamp/records/20261023T172346Z/record.md`. That budget was for the diode's own
drop with ideal wiring.

Issue #256 put the metal of the layout in series with each diode and forced the whole
current through one of them (`sim/pad-clamp-routed`). With all of the 1.33 A in one
diode, the drop at the bond landing is over the budget at 5 of the 15 DR-0002 corners on
the way to `DVDD` (worst 3.439 V, `ss`/125 °C) and at 3 on the way from `DVSS` (worst
3.207 V): `sim/pad-clamp-routed/records/20261223T121439Z/record.md`. The diodes alone
drop 2.865 V and 2.731 V at worst; the drawn paths add 0.43 Ω and 0.45 Ω at the `ss`
corners, where the budget leaves 0.10 Ω and 0.29 Ω. Wider wires do not close it: what is
left is the cut count and the landing itself (#275, "Why the metal cannot close it").

## Decision

1. **Size.** Both clamp diodes of `gpio`, `D_up` (`diode_pd2nw_06v0` to `DVDD`) and
   `D_dn` (`diode_nd2ps_06v0` to `DVSS`), are drawn at **17.8 × 17.8 µm**, 316.8 µm²
   each, in the schematic, the netlists and the layout. That is the sizing record's
   316 µm² point on its 10^(1/8) grid.
2. **Budget.** The 3.0 V budget is unchanged and now covers the whole way from the
   landing to the rail: the diode and the metal from the landing to the diode and from
   its tap ring to the rail, with the whole 1.33 A in that one diode.
3. **Check.** A new `sim/pad-clamp-routed` record over the 15 DR-0002 corners, whose
   `networks.json` carries the digest of the stream it was extracted from. A corner
   over 3.0 V is a miss and sends the size back to this record; no limit moves.

## Why this size

Diode drops at `ss`/125 °C are from the sizing record; the path resistance is the
drawn path of #256 at the PDK's high values (0.32 Ω on the way to `DVDD`, 0.34 Ω from
`DVSS`, 25 °C) and gains a third at 125 °C. The last two columns are arithmetic on
those two records, not a simulation; the new record is.

| Each diode | `D_up` alone, `ss`/125 °C | `D_dn` alone, worst `ss` | Path the budget allows at 25 °C | With the #256 metal, worst |
|---|---|---|---|---|
| 178 µm² (10 × 17.8, before) | 2.868 V | 2.734 V (`ss`/−40 °C) | 0.07 Ω / 0.22 Ω | 3.44 V / 3.21 V |
| 237 µm² (13.3 × 17.8) | 2.383 V | 2.322 V (`ss`/−40 °C) | 0.35 Ω / 0.46 Ω | 2.95 V / 2.79 V |
| **316 µm² (17.8 × 17.8)** | **2.017 V** | **2.012 V** (`ss`/−40 °C) | **0.56 Ω / 0.64 Ω** | **2.59 V / 2.47 V** |

- 237 µm² meets 3.0 V by about 0.05 V on the way to `DVDD`, against a path resistance
  that is a lower bound (the diode's Metal1 and its tap ring are each one node in the
  solve). One step further, 316 µm², leaves about 0.4 V.
- Both diodes take the same size. `D_dn` needs less than `D_up` at every area, but two
  sizes would mean two layouts, two plates and two frames for 0.1 V of area.
- The area is the sizing record's swept point, not an interpolation.

## Result (simulated clamp behaviour, not a rating)

`sim/pad-clamp-routed/records/20261223T144313Z/record.md`: the whole 1.33 A in one diode,
the metal of the stream (`sha256:b470e186…`, its `networks.json`) in series, 15 DR-0002
corners on the batch fleet (runner klt 0.10.0, ngspice 47).

| Path at 1.33 A | Budget | Worst of 15 | Corner | Corners over budget | Before, 178 µm² |
|---|---|---|---|---|---|
| Landing to `DVDD` through `D_up` | 3.0 V | **2.467 V** | `ss`/125 °C | 0 | 3.439 V, 5 corners |
| `DVSS` to the landing through `D_dn` | 3.0 V | **2.381 V** | `ss`/125 °C | 0 | 3.207 V, 3 corners |

The diodes alone drop 2.015 V and 2.010 V at worst. The drawn paths are 0.084 Ω and 0.089 Ω
from the landing to a diode and 0.061 Ω and 0.060 Ω from a tap ring to its rail at typical
values (0.147, 0.154, 0.108 and 0.132 Ω at the PDK's high ones, 25 °C). The margin to the
budget at the binding corner is 0.53 V on the way to `DVDD`; with the path resistance a lower
bound, a path twice the drawn one would still meet it.

## Alternatives considered

- **Option 1: count the metal in the budget, 3.5 V for the whole way.** Rejected. It
  moves an assumption after seeing the result it is applied to, and it leaves 0.06 V at
  the worst corner. The 3.0 V was half of the 6.0 V class so that the rail clamp keeps
  the other half; spending it here is a different design decision, not a fix.
- **Option 2 at 237 µm².** Not taken: 0.05 V against a lower bound, above.
- **Option 3: accept the miss.** Rejected. HBM 2 kV is a design target only and the
  real pulse shares the current between both clamps and the other devices on `PAD`,
  but the bench is the evidence the repository has, and a known miss that a resize
  appears to fix should be fixed. Recording a miss is what #256 did; it is not a
  decision to keep it.
- **A denser cut lattice.** Not taken in #256 and not here: the arrays are at the
  0.36 µm spacing the DRM asks of a 4 × 4 array (`Vn.2b`).

## Consequences

- `design/gpio.sch`, `design/gpio.spice` and `design/io_ring.spice` carry
  `area='17.8u * 17.8u'`, `pj='2*17.8u + 2*17.8u'`. `layout/gen_ring.py` reads the diode's
  width and length from `design/gpio.spice`, asserts each ring in `CLAMPS` against them, and
  the plates, frames and `DVDD` tab of #256 are refitted to the wider rings.
  `layout/rail_resistance.py` `PAD_CLAMPS` carries the same boxes and
  `drawn_clamps()` fails if the stream disagrees.
- **LVS does not compare diode size** (klt 0.8.0 and 0.10.11 both matched the widened
  layout against the old netlist; klayout-tools#10538). The pull request therefore
  states each diode's drawn area, measured from the stream as COMP under `DIODE_MK`,
  beside the netlist's.
- **Capacitance.** The sizing record puts both diodes at 0.73 pF at 0 V (`ss`, 125 °C)
  at this area, against the 3 pF limit of `spec/io-ring.md`; the `cap_*` decks of
  `sim/gpio-corners` measure it in the cell and the record is rerun on the new
  netlist.
- **Evidence rerun on the new netlist.** `sim/gpio-corners`, the `sim/mc` campaign, the
  T1 item 5 and 6 citations and `sim/characterization`; DRC, LVS and ERC on the new
  stream.
- **Cost.** Each diode takes 139 µm² more. The two frames share the 68.7 µm between the
  trunk columns, so the `DVSS` frame is narrower beside its ring and its way to the rail
  is about 0.01 Ω longer; the way from the landing to each diode is about 0.04 Ω shorter.
- **Still open.** The stress current and the 3.0 V budget are assumptions, not spec
  rows. Self-heating, current density in the metal and the cuts, the HBM transient and
  the other devices on `PAD` are not evaluated. The rail clamps are not part of this
  record. The GPIO cell of #245 should take this size.
