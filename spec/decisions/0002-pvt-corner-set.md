# DR-0002: PVT corner set and the thick-oxide corner limitation

**Status: Accepted.**

## Context

Every recorded analog result needs PVT corners (`CLAUDE.md`). Issue #2 asks for
the set to be fixed and named against this PDK's model library. The sibling
`gf180-tmds-tx` DR-0013 ratified 3 temperatures × ±10 % supply × 5 MOS corners,
using 27 °C.

Reading `libs.tech/ngspice/sm141064.ngspice` (open_pdks `f6eeac7`, variant
`gf180mcuD`): the top-level process sections are `typical`, `ff`, `ss`, `fs`,
`sf`. Each loads `nfet_06v0_t`, `pfet_06v0_t` and `nfet_06v0_nvt_t` for the 5/6 V
devices; only the 3.3 V FETs (`nfet_03v3_{t,f,s,fs,sf}`) have skewed sections.
`klt pdk corners --pdk gf180mcuD` reports `fs` and `sf` as incomplete.

## Decision

1. The matrix in `spec/io-ring.md` §PVT corners is the ratified set:
   `typical, ff, ss, fs, sf` × −40 / 25 / 125 °C × `DVDD` and core `VDD` at
   nominal ±10 %, with `res_*`, `diode_*`, `moscap_*`, `mimcap_*` skews added for
   results that depend on those devices.
2. Temperature nominal is **25 °C**, departing from the sibling's 27 °C, so results
   are comparable with the foundry Liberty files, characterized at 25 °C.
3. Because the 5/6 V models do not skew, a result at `ff` or `ss` is **not**
   evidence about thick-oxide process spread. Every recorded result for the 5 V
   path states this. Thick-oxide spread is covered by the supply and temperature
   axes and an explicit margin until a skewed model or a documented parameter
   skew exists. The agent does not invent skew parameters.

## Alternatives considered

- Copy the sibling's 27 °C: rejected (comparability with foundry libraries).
- Add invented `±x %` parameter skews to the 6 V models: rejected; no evidence for
  the values, and the spec must not be made to pass by assumption.

## Consequences

- The gap is a klt friction item (`spec/io-ring.md` §klt coverage, gap 4).
- Results from other PDK variants (A–C) are out of scope; the PDK pin is issue #3.

## Amendment 1 (issue #251) — modeled 5/6 V process spread

The five MOS sections exercise the 5/6 V FETs. This corrects the process
interpretation in decision item 3, DR-0003 Amendment 2 item 4 and DR-0008
item 4. How well the modeled spread covers silicon remains unverified.
Continue to apply item 3's explicit thick-oxide margin alongside the process,
supply and temperature sweeps.

In `libs.tech/ngspice/sm141064.ngspice` (gf180mcuD, open_pdks `c6d73a35`),
each process section sets its parameters before including the shared
`nfet_06v0_t`, `pfet_06v0_t` and `nfet_06v0_nvt_t` cards. For example, the
NMOS and PMOS cards add `nfet_06v0_vth0` to 0.67314 V and `pfet_06v0_dvth0`
to −0.8978 V, respectively (lines 37640 and 37973). Both offsets are zero at
typical. At `ff` they are −0.1298 V and +0.1245 V, and at `ss` they are
+0.1193 V and −0.1225 V. The mixed corners set their own offsets. The
`f6eeac7` revision cited in the original decision uses the same offsets. Its
line numbers differ:

| `sm141064.ngspice` line | `c6d73a35` (pinned) | `f6eeac7` |
|---|---|---|
| Sections `typical`, `ff`, `ss`, `fs`, `sf` | 105, 140, 175, 210, 245 | 105, 137, 169, 201, 233 |
| `nfet_06v0_vth0` in each section | 112, 147, 182, 217, 252 | 111, 143, 175, 207, 239 |
| `pfet_06v0_dvth0` in each section | 125, 160, 195, 230, 265 | 124, 156, 188, 220, 252 |
| NMOS cards that add the offset (both bins) | 37549, 37640 | 37337, 37675 |
| PMOS card that adds the offset | 37973 | 38274 |
| Section `statistical` | 566 to 710 | 556 to 673 |

- **Five-process records.** The runs exercised modeled thick-oxide skew even
  where the record quotes the original limitation. For example, the GPIO
  `vol_5v` deck gives `vol_d0v0` of 0.1423 V at `ff`, 0.1633 V at typical and
  0.1952 V at `ss`, all at 25 °C. At `fs` and `sf`, where the passive sections
  stay typical, it gives 0.1481 V and 0.1849 V. The highest value in that deck
  is 0.2793 V, at `ss` and 125 °C. [Recorded measurements](../../sim/gpio-corners/records/20261028T182957Z/results.tsv).
- **Monte Carlo.** The campaign sampled device mismatch at `typical` only. Its
  stated rationale that the other corners would repeat typical was wrong.
  - Global (die-to-die) spread is not evaluated at any corner, `typical`
    included. The MOS parameters that `sw_stat_global` scales are set only in
    the `statistical` section, and no request loads it. The cell has only FETs
    and diodes, so setting the switch to 1 changed nothing.
    [#261](https://github.com/2AMLogic/gf180-io-ring/issues/261) tracks the
    missing campaign.
  - Mismatch spread at `ff`, `ss`, `fs` and `sf` is not evaluated.
  - The recorded yields and Cpk values describe mismatch at `typical` and
    nothing wider. The `nostat` control sets both switches to 0, so it could
    not show this.
- **Coverage metadata.** Older klt envelopes wrongly list `06v0` in
  `unmoved_devices` because the included card names match at every corner.
  The error was in reporting. [klayout-tools#5663](https://github.com/2AMLogic/klayout-tools/issues/5663).

### Sibling records read

Neither sibling has ratified its corner or Monte Carlo rows, so nothing is
inherited here. This amendment decides only how to read the gf180mcuD model and
this repository's records. The commits are listed in the
[porting plan](../porting-plan.md#sibling-commits-read).

- **`sky130-io-ring` DR-0003 (PVT.1 to PVT.5, ratification pending).** It
  answers the same thick-oxide question with a card survey and one operating
  point at `tt`. The line table above is the equivalent survey. **Departure:**
  no new probe was run, because the archived GPIO sweep already simulates
  the ring's own cell at all five sections. In sky130 each corner selects its own
  5 V card. Here the corners share one card and change its parameters.
- **`sg13g2-io-ring` MC.2 and MC.7 (proposed).** MC.2 names the mismatch
  sections. MC.7 repeats the seeds with only mismatch removed and requires zero
  spread. **Departure:** gf180mcuD selects mismatch with `sw_stat_mismatch`, not
  a section, so the equivalent control keeps `sw_stat_global=1` and sets
  `sw_stat_mismatch=0`. The recorded campaign has no such control. A later
  campaign needs one before it claims to separate the two kinds of spread.
