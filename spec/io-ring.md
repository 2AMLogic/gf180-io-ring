# gf180-io-ring target specification

Status: ratified by the merge of the PR that closes issue #2, except for the
`pending` rows and the Proposed six-pad rows below. Every number is a
**design target**, not a result and not a rating. Inheritance from the origin is ledgered in
[`porting-plan.md`](porting-plan.md); departures are in
[`decisions/`](decisions/).

Each parameter gives **target / fallback / stretch** with a rationale. "—" means
the column is intentionally empty, with the reason given.

**No cell is ESD-rated or qualified, and none will be called so before
measured silicon.** HBM 2 kV is a design target only (see §ESD evidence).

## Sources

| Tag | Source |
|---|---|
| `[LEF]` | `gf180mcu_fd_io` LEFs, `~/.ciel/gf180mcuD/libs.ref/gf180mcu_fd_io/lef/`, open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` |
| `[LIB]` | `gf180mcu_fd_io` Liberty files, same tree, `lib/` |
| `[CDL]` | `gf180mcu_fd_io.cdl`, same tree, `cdl/` |
| `[MODEL]` | `libs.tech/ngspice/sm141064.ngspice` and `design.ngspice`, same PDK |
| `[ESDRB]` | `libs.tech/klayout/tech/drc/rule_decks/esd.rb`, `guard_ring.rb` |
| `[TMDS]` | `2AMLogic/gf180-tmds-tx` @ `9a55961`, `spec/pad-ring-esd-survey.md`, DR-0010/0011/0013 |
| `[KLT]` | `klt 0.7.1.dev1743+g7ee09483b748`, `klt deck info/rules --deck gf180mcu`, deck hash `sha256:612a48b4…49d1e7` (unreleased dev build). This is the source of deck queries, not of the DRC report behind §klt coverage's rule table, which names its own version |

The open PDK ships **no I/O datasheet**: `[LIB]` carries timing, capacitance
and power tables only (no VOL/VOH/IOH/IOL/VIL/VIH). Electrical targets below are
therefore chosen here with a stated rationale, then to be compared against
`gf180mcu_fd_io__bi_t` by simulation across the §PVT corners. They are not
transcribed foundry limits.

## Cell set, GPIO function list, ring structure  (`pending: sky130-io-ring#2`)

Mirrors the origin's draft rows (origin `9cf5d41`); not ratified there.

| Parameter | Target | Fallback | Stretch |
|---|---|---|---|
| Cell set | GPIO, I/O-supply pad (`DVDD`), I/O-ground pad (`DVSS`), core-supply pad, corner, fillers | GPIO + one supply pair + corner | analog pass-through pad |
| GPIO functions | bidirectional, output enable, input enable, pull-up/pull-down | output + input only | selectable drive strength, slew control |
| Ring | closed demonstration ring around an empty core, supply rails continuous | one side + corner | — (no stretch: closing the ring is the target) |

Reference: the foundry library has the same families (`bi_t`, `bi_24t`, `in_c`,
`in_s`, `asig_5p0`, `dvdd`, `dvss`, `cor`, `fill*`, `brk*`) `[LEF]`; it has no
dedicated core-supply pad, as `VDD`/`VSS` run as rails through every cell.

## Supplies and devices per path

| Path | Target | Fallback | Stretch |
|---|---|---|---|
| I/O supply `DVDD` | 5 V ±10 % (4.5–5.5 V) | 3.3 V ±10 % (2.97–3.63 V) | selectable 3.3 V / 5 V on one design |
| Core interface | 3.3 V ±10 % `VDD`, level-shifted in the pad | — (a single core voltage is the premise of the interface) | — |
| Pad-side devices (output driver, ESD, input front end, pull devices) | 5/6 V thick-oxide: `nfet_06v0`, `pfet_06v0`, `diode_nd2ps_06v0`, `diode_pd2nw_06v0` | same | `nfet_06v0_nvt` where a native device simplifies the receiver |
| Core-side devices (level-shifter core half, enable/data buffers) | 3.3 V: `nfet_03v3`, `pfet_03v3` | same | — |

Rationale. Operating limit is the 6.0 V device rating `[MODEL]`; 5 V + 10 % is
5.5 V, leaving 0.5 V of headroom, which is why the 5 V path cannot use 3.3 V
devices. `4.5 V / 5.5 V / 2.97 V / 3.63 V` match the foundry characterization
corners (`ss_4v50`, `ff_5v50`, `ss_2v97`, `ff_3v63`) `[LIB]`.

**Departure from the foundry cell.** Each foundry Liberty file characterizes a
single supply with `VDD` equal to `DVDD` (5 V libs: both 5.0; 3.3 V libs: 3.3)
`[LIB]`, and the foundry cell is built from `nfet_06v0`/`pfet_06v0` throughout
`[CDL]`. This spec instead holds `VDD` at 3.3 V while `DVDD` is 5 V, so the
level shifter crosses a 3.3 → 5 V boundary in normal operation. That crossing is
not covered by any foundry characterization and is verified here only by
simulation (see §PVT corners for the supply matrix).

## GPIO electrical targets

Chosen as conventional 5 V CMOS GPIO levels; see the datasheet note above.
Loads are lumped capacitances, not package models.

| Parameter | Target | Fallback | Stretch | Rationale |
|---|---|---|---|---|
| Output drive, `DVDD` = 5 V | VOL ≤ 0.4 V at 4 mA sink; VOH ≥ `DVDD` − 0.5 V at 4 mA source | same levels at 2 mA | selectable 4 / 8 mA | 4 mA is the lowest drive step a general MCU pad is useful at; the foundry `bi_t` exposes two drive-select pins (`PDRV0/1`) `[LEF]` |
| Output drive, `DVDD` = 3.3 V | VOL ≤ 0.4 V at 2 mA; VOH ≥ `DVDD` − 0.4 V at 2 mA | same levels at 1 mA | selectable 2 / 4 mA | lower overdrive at 3.3 V halves the achievable current at the same device size |
| Rise/fall (10–90 %) | ≤ 5 ns into 15 pF at 5 V; ≤ 8 ns into 15 pF at 3.3 V | ≤ 10 ns into 15 pF | slew control with a slow setting ≥ 10 ns | foundry `bi_t` characterizes up to 30 pF at `PAD` and has an `SL` slew pin `[LIB]` `[LEF]`; 15 pF is half that |
| Input thresholds | VIL ≤ 0.3·`DVDD`, VIH ≥ 0.7·`DVDD`, at both 5 V and 3.3 V | same | — | standard CMOS levels; scale with `DVDD` |
| Input hysteresis | ≥ 0.4 V at 5 V; ≥ 0.25 V at 3.3 V | none required (thresholds only) | `CS`-style selectable CMOS / Schmitt | the foundry `bi_t` has a `CS` select, with separate `in_c`/`in_s` cells `[LEF]` |
| Pull-up / pull-down | enabled by control, equivalent 25–100 kΩ at nominal | pull-down only | strength select | weak pulls hold a floating pad without loading a driver |
| Pad capacitance | ≤ 3 pF added by the pad, input mode | ≤ 5 pF | ≤ 2 pF | the foundry `bi_t` presents 2.79 pF at `PAD` `[LIB]`; this is a comparison anchor, not a requirement from a consumer |

## Geometry

| Parameter | Target | Fallback | Stretch | Source |
|---|---|---|---|---|
| Pad pitch (along the ring) | 75 µm | 75 µm (fillers of 1 / 5 / 10 µm sum to a multiple of the pitch) | tighter custom pitch, only by decision record | `[LEF]` every pad cell is `SIZE 75 BY 350`: 75 µm wide along the ring; fillers are `1`, `5`, `10` µm wide by 350 µm tall |
| Cell depth (pad edge to core) | 350 µm | 350 µm | — (depth fixes compatibility with foundry fillers and corner) | `[LEF]` |
| Corner cell | 355 × 355 µm | same | — | `[LEF]` `gf180mcu_fd_io__cor` |
| Bond-pad landing | Metal5 landing 60 × 60 µm at (7.5, 2) to (67.5, 62) inside the 75 µm cell, i.e. 7.5 µm margin each side, pad end of the cell | smaller landing, but not below the pad-enclosure rule | — | `[LEF]` bi_t `PAD` pin, open_pdks `f6eeac7`. Metal5 must overlap the pad opening by ≥ 2.0 µm (`pad.enclosing.metal5.1`) `[KLT]` |
| Pad-opening rule coverage | pad-opening size, pad spacing: foundry DRM only | — | — | The public DRM gives assembly-dependent guidelines. The committed klt run checked enclosure and grid. See [§klt coverage](#klt-coverage-answer-to-open-question-a). |
| `DVDD`/`DVSS` rails | Metal3, Metal4 and Metal5 stubs 1 µm wide at both cell edges (x = 0–1 and 74–75 µm), 7 or 15 µm tall, `DVDD` spanning y = 118–341 µm and `DVSS` y = 70–348.4 µm | same | — | `[LEF]` bi_t |
| Core `VDD`/`VSS` rails | Metal3/4/5, 1 µm × 7 µm stubs at both edges: `VSS` at y = 246–253 and 318–325 µm, `VDD` at y = 254–261 and 310–317 µm | same | — | `[LEF]` bi_t |
| Rail continuity | every abutting cell meets its neighbour's `DVDD`, `DVSS`, `VDD`, `VSS` stubs on all three layers | one side continuous plus corner | — | `[TMDS]` DR-0011 requires continuity. Mating edges use the same `STUBS` dimensions on Metal3–5 by construction ([layout generator](../layout/gen_ring.py)). Ring ERC found one labelled island per rail across the combined stack and zero unlabelled islands ([item 11](../manifests/evidence/item11.md)). |

Notes for readers of `[TMDS]`:

- That survey (§1, §8) and DR-0011 state the standard pad as "75 µm deep by
  350 µm wide" and adopt "350 µm pitch / 75 µm depth". The LEF says
  `SIZE 75.000 BY 350.000` with fillers `1.0`–`10.0` µm wide by 350 µm tall and
  the `PAD` pin at the low-y end, so the **pitch along the ring is 75 µm and the
  depth is 350 µm**: the two figures are transposed there. This spec uses the
  LEF reading. Filed as [gf180-tmds-tx#234](https://github.com/2AMLogic/gf180-tmds-tx/issues/234); not decided here.
- The survey quotes a 25 × 25 µm `PAD` landing at (25, 20) from open_pdks
  `c6d73a3`. The newer revision `f6eeac7` resolved by `klt pdk find`
  (`~/.ciel/gf180mcuD`) shows 60 × 60 µm at (7.5, 2). That is a PDK revision
  difference, which is why the PDK pin (issue #3) matters for geometry.

## ESD network

Devices (all 6 V rated, hence the thick-oxide path): `diode_nd2ps_06v0`
(N+/P-substrate) and `diode_pd2nw_06v0` (P+/Nwell) as pad clamps, which is also
what the foundry pad cells use `[CDL]` (8 and 53 instances respectively); a
grounded-gate NMOS (`nfet_06v0` with ESD implant, gate length ≥ 0.8 µm per
`ESD.pl`) `[ESDRB]` as the candidate rail clamp. DR-0001 records the
adopt/reject against `gf180-tmds-tx`.

| Parameter | Target | Fallback | Stretch |
|---|---|---|---|
| Clamp on every pad | pad→`DVDD` (`diode_pd2nw_06v0`) and pad→`DVSS` (`diode_nd2ps_06v0`) | pad→`DVSS` diode only, with the rail clamp alone covering `DVDD` strikes | add a series resistor / secondary clamp stage to the input gate |
| Rail clamp `DVDD`↔`DVSS` | one per supply-pad cell, device choice recorded in a later decision record | big `nfet_06v0` RC-triggered or GGNMOS, whichever is checkable | both, compared in simulation |
| Core rail clamp `VDD`↔`VSS` | one per core-supply pad, 3.3 V devices | shared substrate-diode path only | — |
| HBM | 2 kV, **design target only** | 1 kV | — |
| CDM | not targeted in this spec | — | design target to be set after a first discharge simulation |

Discharge paths required between every pad-type pair (the *claim* here is that
a path exists in the schematic and layout; sizing is by the later ESD design
issue and judged only by simulation plus rule-clean layout):

| From → to | Intended path |
|---|---|
| GPIO → `DVSS` | pad `diode_nd2ps_06v0` forward to ground; reverse via rail clamp |
| GPIO → `DVDD` | pad `diode_pd2nw_06v0` to the supply rail |
| `DVDD` ↔ `DVSS` | rail clamp |
| GPIO ↔ GPIO | pad diode to a rail, rail clamp, second pad diode (no direct path is drawn) |
| core `VDD` ↔ `VSS` | core rail clamp |
| core rails ↔ I/O rails | shared p-substrate between `DVSS` and `VSS` (DR-0004); `VDD`/`DVDD` coupled by a clamp or diode pair, decision record to follow |
| GPIO → core `VDD`/`VSS` | through the I/O rails and the cross-domain coupling above; never a direct drawn path |

### ESD evidence

Pre-silicon evidence is limited to (1) the clamp network turning on and carrying
the intended current in simulation with the PDK's models across PVT, and (2) a
layout that satisfies the ESD and latch-up rules the tools can check. It proves
nothing about HBM/CDM robustness. Words such as "rated" and "qualified" are
used in this spec only to forbid them. (Rule inherited in draft form from the
origin, `pending: sky130-io-ring#2`.)

## Latch-up and guard rings

| Parameter | Target | Fallback | Stretch |
|---|---|---|---|
| Guard rings | every pad-side NMOS driver and clamp enclosed by a non-broken P+ substrate tap ring tied to `DVSS`; every PMOS by an N+ well-tap ring tied to `DVDD` | rings on the driver devices only | double rings on the output stage |
| Tap spacing, 3.3 V logic | ≤ 20 µm to a tap (deck rule `comp.tap_distance.*.lv.1`) | same | — |
| Tap spacing, 5/6 V devices | ≤ 15 µm to a tap (DRM `DF.13`/`DF.14`, 5/6 V column; deck rules `comp.tap_distance.*.mv.1`; DR-0013), to a contacted tap diffusion wired to its well or substrate net (see the note below the table) | same | — |
| Guard-ring marker layers | `latchup_mk` / `GUARD_RING_MK` rules `GR.1`–`GR.11` where used | not used | used |

**5/6 V tap spacing.** [DR-0013](decisions/0013-mv-tap-spacing.md) derives the
row from the rule it already carried, the stricter of the foundry DRM and the
20 µm stand-in. The manual's 5/6 V column gives 15 µm for both Nwell and
substrate taps (`DF.13`, `DF.14` in DRM §7.5), so min(20 µm, 15 µm) = 15 µm.
The runset implements them as `DF.13_MV` and `DF.14_MV` in
`gf180mcuD/libs.tech/klayout/tech/drc/rule_decks/comp.rb` (open_pdks
`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`), which klt checks as
`comp.tap_distance.*.mv.1`. The **20 µm stand-in is withdrawn** from both
Target and Fallback: a fallback may relax a design target, not a published
maximum, so it is the same 15 µm. [#307](https://github.com/2AMLogic/gf180-io-ring/issues/307)
corrected the coverage table.

The committed layout passes both klt distance checks (§klt coverage). The
checks read no Contact or Metal layer, so each tap's contact and connection
to its net need separate verification. The report gives no coverage for
`latchup_mk`, and no `GR.*` rule has passed.

Rationale. The foundry's own GR rules (12 µm minimum metal width, 16 µm minimum
PCOMP width, 10 µm space to the prime die) `[ESDRB]` are written for the
marker-based guard ring, not for in-cell rings, so they are not adopted as ring
dimensions; the construction is a design choice recorded when the driver is
drawn.

## PVT corners

Fixed and named (DR-0002):

| Axis | Values |
|---|---|
| Process, MOS | `typical`, `ff`, `ss`, `fs`, `sf` (top-level `.lib` sections of `libs.tech/ngspice/sm141064.ngspice` in gf180mcuD: lines 105, 140, 175, 210, 245 at the pinned open_pdks `c6d73a35`, and 105, 137, 169, 201, 233 at `f6eeac7`; names confirmed by `klt pdk corners --pdk gf180mcuD`) |
| Statistical (Monte Carlo) | `statistical` (line 566 at `c6d73a35`): takes the place of the MOS process section in a Monte Carlo request and cannot be loaded with one (DR-0010) |
| Process, passives | `res_typical`, `res_ff`, `res_ss`; `diode_typical`, `diode_ff`, `diode_ss`; `moscap_*`; `mimcap_*`; `bjt_*` where used |
| Temperature | −40 °C, 25 °C, 125 °C |
| `DVDD` | nominal −10 % / nominal / nominal +10 %: 4.5 / 5.0 / 5.5 V in 5 V mode; 2.97 / 3.3 / 3.63 V in 3.3 V mode |
| Core `VDD` | 2.97 / 3.3 / 3.63 V, crossed with `DVDD` for any result involving the level shifter |

**Known limitation, measured.** The five MOS process sections in the pinned
gf180mcuD model set corner-specific parameters before loading the shared
5/6 V FET cards. The five-process sweeps therefore exercise modeled variation
on the 5 V I/O path as well as on the 3.3 V path. At `fs` and `sf` the MOS
devices skew while the benches use typical passive sections. How well the
modeled thick-oxide spread covers silicon remains unverified. Record this
limitation and retain the explicit thick-oxide margin (DR-0002 Amendment 1).

**Statistical coverage.** The recorded Monte Carlo campaign loads the model's
`statistical` section with both statistics switches on, so each sample draws
global (die-to-die) spread as well as device mismatch, around the typical
centre (DR-0010). `statistical` sets the same MOS parameters as a corner
section and cannot be loaded with one, so the skewed sections are not sampled
and the five-process sweeps above remain the process bound for the rows graded
over them. They do not bound pull-up and pull-down, which this spec limits at
nominal only; the corner sweeps of those rows are characterisation. Mismatch at
the skewed corners and diffusion sheet-resistance spread are not evaluated.

The foundry Liberty set spans `ff_n40C_5v50`, `ff_125C_5v50`,
`ss_125C_4v50`, `tt_025C_5v00` `[LIB]`.

Temperature is 25 °C, not the 27 °C that `[TMDS]` DR-0013 uses, because the
foundry libraries are characterized at 25 °C `[LIB]` and this repo compares
against them.

## klt coverage (answer to open question a)

Source of the rule table: the committed DRC report of `layout/gf180_io_ring.gds`,
top cell `io_ring`,
[`manifests/evidence/item3/io_ring.json`](../manifests/evidence/item3/io_ring.json):
`klt` `0.8.0`, `--deck gf180mcu`, deck hash `sha256:0eb6df1b…`, status `clean`.
The columns are the report's `coverage.rules_checked`,
`coverage.inapplicable` and `coverage.unmodeled_rules`.
`spec/check_klt_coverage.py` compares the backticked rule IDs with the report
and catches omissions within the rule families covered by the table. The
first two rule columns use deck rule IDs, with the DRM rule in parentheses (from
`klt deck rules --deck gf180mcu` `provenance.rule_id`); the last uses DRM names,
as the report does. A rule under "passed" passed on this layout against klt's
deck only. The official rule decks are `[ESDRB]`.

| Rule area | Checked, and passed on this layout | In the deck, not applicable to this layout | Not modeled by the deck (**gap**) |
|---|---|---|---|
| 5/6 V COMP width and spacing | `comp.width.mv.1` (DF.1a_MV, 0.3 µm), `comp.space.mv.1` (DF.3a_MV, 0.36 µm) | — | — |
| Dualgate layer rules | `dualgate.width.1` (DV.5), `dualgate.space.1` (DV.2), `dualgate.ongrid.1` (grid) | — | `DV.1`, `DV.3`, `DV.6`, `DV.7`, `DV.8`, `DV.9` |
| Other 5/6 V COMP, Nwell, poly and LVPWELL rules | — | — | `DF.*_MV` (17 rules), `NW.*_MV` (7 rules), `PL.*_MV` (8 rules), `LPW.*_MV` (3 rules) |
| ESD implant | `esd.width.1` (ESD.1), `esd.space.1` (ESD.2), `esd.overlap.comp.1` (ESD.4b), `esd.area.1` (ESD.5a), `esd.holes_area.1` (ESD.5b), `esd.separation.nplus.1` and `esd.separation.pplus.1` (ESD.8) | — | `ESD.3a`, `ESD.3b`, `ESD.4a`, `ESD.6`, `ESD.7`, `ESD.9`, `ESD.10`, `ESD.pl` |
| Guard-ring marker | — | `comp.separation.guard_ring_mk.1`, `nwell.separation.guard_ring_mk.1`, `poly2.separation.guard_ring_mk.1`, `metal1.separation.guard_ring_mk.1`, `metal2.separation.guard_ring_mk.1`, `metal3.separation.guard_ring_mk.1`, `metal4.separation.guard_ring_mk.1`, `metal5.separation.guard_ring_mk.1`, `metaltop.separation.guard_ring_mk.1` (all GR.2) | `GR.1`, `GR.3`, `GR.4`, `GR.6`, `GR.11` |
| Latch-up: tap distance, 3.3 V devices | `comp.tap_distance.nwell.lv.1`, `comp.tap_distance.psub.lv.1` (20 µm) | — | — |
| Latch-up: tap distance, 5/6 V devices | `comp.tap_distance.nwell.mv.1` (DF.13_MV), `comp.tap_distance.psub.mv.1` (DF.14_MV), 15 µm in the deck | — | — |
| Pad opening | `pad.enclosing.metal5.1` (2.0 µm), `pad.ongrid.1` | — | — |

What the table does not say:

- **Inside Dualgate, a clean run can apply 3.3 V limits.** The report's
  `coverage.voltage_domain_warnings` says that, apart from the Dualgate (`55/0`)
  and 5/6 V rules klt models, every other deck rule applies its 3.3 V threshold
  inside the 5/6 V domain (e.g. DF.6 0.24 µm where 5/6 V needs 0.40 µm, PL.5a/5b
  0.10 µm where it needs 0.30 µm). A pass of those rules says nothing about the
  5/6 V limit: an earlier stream that klt called clean had 3,924 `PL.5a_MV` and
  3,924 `PL.5b_MV` violations under the PDK's runset.
- **"Gap" means a gap in klt's deck only.** The PDK's own KLayout runset checks
  some of these rules. [`manifests/evidence/item3.md`](../manifests/evidence/item3.md)
  §The PDK's own runset records one run of it, outside the DRC claim and CI, where
  for example `ESD.3b`, `ESD.7`, `DV.8` and `PL.5a_MV`/`PL.5b_MV` went to 0 after
  layout fixes. That section also gives the run's limits.
- **The report's unmodeled list is not complete.** `PL.9` and `NW.2b_LV`, for
  example, are in the PDK's runset and in none of the report's coverage lists
  (same section).
- **No guard-ring rule has passed.** The only `GR.*` rules in the deck are the
  GR.2 separations, and the layout draws no `GUARD_RING_MK` shape for them to
  test.
- **A tap-distance pass says nothing about the tap's connection.** The
  `comp.tap_distance.*` rules read no Contact or Metal layer, so they measure
  the distance to tap diffusion, contacted and tied to a rail or not. The tie
  evidence is separate:
  [`manifests/evidence/guard_rings.md`](../manifests/evidence/guard_rings.md)
  (`layout/check_guard_rings.py`) and
  [item 11](../manifests/evidence/item11.md), each with its own limits.
- **A tap-distance pass can under-report.** klt's `0.8.0` deck records that
  the `comp.tap_distance.*` rules select *whole* active polygons with no part in
  reach of a tap (its approximation D1, as in the PDK's runset). A long active
  with one end near a tap therefore passes, so a clean result does not show
  that every point of the active is within the distance. The voltage selectors
  also leave a gap (D3). Active touching only `v5_xtor` falls outside both
  the 3.3 V and 5/6 V tap checks.
- `latchup_mk` appears in none of the report's coverage lists, so the report is
  not evidence either way for it.
- The public GF180 design manual gives default opening sizes by bond type
  (`PAD.1`) and opening-to-opening spacing (`PAD.2`). The assembly house
  determines which values are acceptable. The klt 0.8.0 report lists neither
  guideline. [Bond-pad table](https://github.com/google/gf180mcu-pdk/blob/de3240d7529a6970437ac3344820aaae7839f215/docs/physical_verification/design_manual/tables_clear/29_BondPad2_70.csv#L7-L8) · [Assembly guidance](https://github.com/google/gf180mcu-pdk/blob/de3240d7529a6970437ac3344820aaae7839f215/docs/physical_verification/design_manual/drm_09_2.rst#L9-L11)
- The report's other unmodeled rules (contact, metal and via) are outside this
  table.

Outside the DRC report:

| Area | Checked by klt? | Gap |
|---|---|---|
| Diode device recognition (`diode_nd2ps_06v0`, `diode_pd2nw_06v0`) in extraction/LVS | yes (`klt deck info`, `[KLT]`) | — |
| `DVDD`/`DVSS`/core rail continuity across the ring | DRC deck: no. `klt erc` `0.8.0` on the assembled ring: `erc_status` `clean`, and `DVDD`, `DVSS`, `VDD`, `VSS` are each one Metal3-5 island with no unlabelled Metal3-5 conductor ([item 11](../manifests/evidence/item11.md), [report](../manifests/evidence/item11/io_ring.json)) | `klt ring-check` has not been run. The substrate join of `DVSS` and `VSS` is outside the ERC model (item 11 §DVSS and VSS) |

Generic tool gaps filed at `2AMLogic/klayout-tools` (each described as a
tool gap, without design detail):

1. **Closed, partly covered.** Dualgate/5-6 V rule coverage beyond COMP width and spacing: [klayout-tools#3791](https://github.com/2AMLogic/klayout-tools/issues/3791).
2. **Closed, partly covered.** ESD implant rules (`ESD.*`) and guard-ring marker rules (`GR.*`): [#3792](https://github.com/2AMLogic/klayout-tools/issues/3792).
3. **Closed.** Latch-up tap distance for 5/6 V devices: [#3793](https://github.com/2AMLogic/klayout-tools/issues/3793).
   What items 1 and 2 leave unmodeled is filed as
   [#11142](https://github.com/2AMLogic/klayout-tools/issues/11142).
4. **Partly closed.** A corner report should show which MOS flavours move at each
   corner ([#3794](https://github.com/2AMLogic/klayout-tools/issues/3794)).
   `klt pdk corners --format json` now lists `03v3`, `06v0` and `06v0_nvt` separately.
   klt 0.8.0 and 0.9.2 compare section names only and wrongly report `06v0` as `typical`
   at every corner. [#5663](https://github.com/2AMLogic/klayout-tools/issues/5663)
   corrected that classification, and 0.10.0 reports `06v0` as `param` at `ff`, `ss`,
   `fs` and `sf`. **Still open:** the default text table prints one `mos` entry per
   corner and hides the split:
   [#10686](https://github.com/2AMLogic/klayout-tools/issues/10686).

Items 1–4 were found by `klt deck`/`klt pdk` queries, before a layout existed,
and filed on 2026-10-17; #5663, #10686 and #11142 were filed later. The rule
table above comes from the layout run it names.

## Six-pad assembly (Proposed)

[DR-0009](decisions/0009-six-pad-support.md) is accepted and fixes these rows as
design targets. Every row is still **Proposed** and **outside the existing ring's
T1 claim**. The targets apply only to this six-pad, tied-rail assembly. Neither
accepting DR-0009 nor merging this table ratifies a row. Each stays Proposed until
a PR commits the
[evidence DR-0009 lists for it](decisions/0009-six-pad-support.md#evidence-each-row-still-needs).
A fallback of “same” keeps the stated limit.
An empty stretch (—) means the consumer has requested no further capability.

| Parameter | Target | Fallback | Stretch | Rationale |
|---|---|---|---|---|
| Analog GPIO | Four `gpio_analog` cells, each with the 3.3 V GPIO functions and a diode-protected `PAD` to core `AIN` path. In analog mode disable driver, receiver and pulls, and hold `Y` low. | Same | — | All four signal pins must serve as both digital I/O and ADC inputs. |
| Analog path resistance | ≤ 1 kΩ incremental from `PAD` to `AIN` | Same | — | Adds ≤ 10% to a 10 kΩ source during acquisition. |
| Added pad capacitance | ≤ 3 pF at 1 MHz, including landing and cell routing, excluding the consumer load | Same | ≤ 2 pF | The ADC budgets 3 pF. Less capacitance shortens acquisition. |
| Pad leakage in analog mode | DC magnitude ≤ 250 nA, and ≤ 100 nA at 25 °C | Same | — | At 250 nA even 11 kΩ costs less than a quarter of an 8-bit LSB at 2.97 V. |
| Disabled-input supply current | ≤ 1 µA total from the tied supply per GPIO | Same | — | Bounds the contribution of all four disabled receivers and their pad circuitry to 4 µA. |
| Tied supply and ground | One bond pad for `DVDD` and `VDD` at 2.97–3.63 V, one for `DVSS` and `VSS`. Both use the 60 × 60 µm Metal5 landing and pad opening in §Geometry. | Same | — | Only two package pins are available for power and return. |
| Tied-rail clamp peak | ≤ 4.0 V from pad to pad, measured at the bond landings, and between the rails inside every cell, with two full-size RC-triggered `nfet_03v3` clamps in parallel, one in each power pad, under the unpowered DR-0008 pulse | Same | — | The tied rail supplies 3.3 V devices. The peak must be established with both clamps present. |
| Pad order and rail continuity | One straight row: PB0, GND, PB1, PB2, supply, PB3/RESET. Tie `DVDD` to `VDD` and `DVSS` to `VSS` in metal in every cell. Match Metal3/4/5 rail stubs at each abutment, with Metal5 rails from edge to edge in every cell and no corners. One `DVSS` stripe in the supply cell may [cross on Metal3 and Metal4](decisions/0009-six-pad-support.md#crossing-in-the-supply-cell) instead. | Same | — | A 450 µm row connects all six cells without inter-row straps. |

For the analog limits set `OE = IE = PU = PD = 0`. Sweep `PAD` both ways
over the full 0 to `DVDD` range at the DR-0002 process and temperature
corners, including the diode, resistor and MOS-capacitor skews, with
`VDD = DVDD` at 2.97, 3.30 and 3.63 V. The pulse check uses the unpowered
assembly at all 15 process/temperature corners. Apply and return the pulse at the
bond landings, and include the extracted resistance of the landing connections,
the routed rails, the ties and the metal to each clamp, at the PDK's
[high-resistance values](decisions/0009-six-pad-support.md#which-resistance-values-to-use),
with each layer scaled to the simulated temperature by its own coefficient.
The via cuts have no PDK coefficient, so theirs is
[assumed](decisions/0009-six-pad-support.md#which-resistance-values-to-use).
The peak at `hrlc` is not evaluated and is required, from a second `klt pex` run.
Also required, at both corners, is one network that carries the temperature-scaled
resistance and the extracted capacitance together, unless committed evidence shows that
the separate runs bound that case. In every extracted netlist that is used as evidence,
[both bond landings are identified](decisions/0009-six-pad-support.md#post-layout-check-of-the-clamp-peak)
and the current passes through their access metal and vias.
Monte Carlo (T1 item 6) for the two-leg peak is an open gap.
In each of these 15 runs, also report each clamp's share of the current at the moment
of the pad-to-pad peak. The clamp pair's leakage is a separate DC measurement, with the
tied supply powered at 3.63 V, at `ff`, 125 °C. Neither the share nor the leakage has a
limit. Self-heating and each clamp's current-carrying margin are
[not evaluated](decisions/0009-six-pad-support.md#not-evaluated). So is the pulse path
from a GPIO pad, which is assigned to #246.
The 2 kV HBM value is a design target only.

## Open questions

- **(a) klt deck coverage**: answered in §klt coverage.
- **(b) Origin harness on gf180mcu**: `pending: sky130-io-ring#2`. The origin has
  no harness (`sim/` is a placeholder at `9cf5d41`), so there is nothing to run.
  When one lands, record whether it runs unchanged or a divergence by decision
  record. Candidate divergences include the PDK model section names and the
  parameter skews used for 5/6 V devices.
- **(c) `gf180-tmds-tx` clamp for a general-purpose pad**: answered in DR-0001.
- Rail-clamp device choice and the `VDD`/`DVDD` cross-domain coupling: deferred to
  the ESD design issue; each gets a decision record.
- 5/6 V latch-up tap distance: closed by [DR-0013](decisions/0013-mv-tap-spacing.md);
  the row is 15 µm, the published maximum (§Latch-up and guard rings).
- Guard-ring dimensions: DRM values not in the open PDK; obtain before the layout
  relies on them.
