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
`f6eeac7` revision cited in the original decision uses the same offsets.

- **Five-process records.** The runs exercised modeled thick-oxide skew even
  where the record quotes the original limitation. For example, the GPIO
  `vol_5v` deck gives `vol_d0v0` of 0.1423 V at `ff`, 0.1633 V at typical and
  0.1952 V at `ss`, all at 25 °C. The highest value in that deck is 0.2793 V,
  at `ss` and 125 °C. [Recorded measurements](../../sim/gpio-corners/records/20261028T182957Z/results.tsv).
- **Monte Carlo.** The campaign sampled statistical variation at typical only.
  Its stated rationale that the other corners would repeat typical was wrong.
  Statistical spread at `ff`, `ss`, `fs` and `sf` remains unevaluated.
- **Coverage metadata.** Older klt envelopes wrongly list `06v0` in
  `unmoved_devices` because the included card names match at every corner.
  The error was in reporting. [klayout-tools#5663](https://github.com/2AMLogic/klayout-tools/issues/5663).
