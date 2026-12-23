# DR-0010: Global process spread in the Monte Carlo campaign

**Status: Accepted.**

Scope: how to read the gf180mcuD model and this repository's records, as in
DR-0002 Amendment 1. No spec row value changes and no limit moves.

## Context

The first T1 item 6 campaign (`sim/mc/records/20261028T232951Z`) set
`sw_stat_global=1` in every netlist and loaded the `typical` section. None of
its yields or Cpk values contain global (die-to-die) spread. The EE-key review
of PR #254 found it (finding F1). DR-0002 Amendment 1 recorded the fact and
left the evidence to
[#261](https://github.com/2AMLogic/gf180-io-ring/issues/261).

In `libs.tech/ngspice/sm141064.ngspice` (gf180mcuD, open_pdks `c6d73a35`):

| Line(s) | What is there |
|---|---|
| 566 to 710 | `.LIB statistical`, the only top-level section whose MOS parameters carry `sw_stat_global`. 35 parameter lines: for the 3.3 V devices from 616, for the 5/6 V devices from 669, and for the diffusion sheet resistances (699, 700). The requests do not sample the last: see Consequences, "Not evaluated". |
| 570, 576, 583 | The global variables, each `agauss(0, 1, 3)` and drawn once per simulation: `mc_sig_vth2`, `mc_sig_vthN2`, `mc_sig_vthP2`. The variables for `tox`, `xl`, `xw`, `xj` and `rdsw` have the same form. |
| 672, 680 | `nfet_06v0_vth0 = '(8e-3*mc_sig_vth+28e-3*mc_sig_vthN)*sw_stat_global*mc_skew'` and `pfet_06v0_vth0 = '-0.8978 + (8e-3*mc_sig_vth+30e-3*mc_sig_vthP)*sw_stat_global*mc_skew'`. |
| 671 to 677, 681 to 685 | `vsat`, `xl`, `xw` and `tox` of the NMOS, and `tox`, `xl`, `xw`, `xj` and `rdsw` of the PMOS, in the same form. |
| 703 to 708 | The cards it includes: `nfet_03v3_stat`, `pfet_03v3_stat`, `nfet_06v0_t`, `pfet_06v0_stat` and `nfet_06v0_nvt_stat`. `typical` and each corner include the `_t` card of each instead (132 to 134). |
| 37973, 46896 | `pfet_06v0_t` takes `vth0 = '-0.8978+pfet_06v0_dvth0'`. `pfet_06v0_stat` takes `vth0 = pfet_06v0_vth0`. |

`design.ngspice` sets `sw_stat_global = 0`, `sw_stat_mismatch = 0` and
`mc_skew = 3` (lines 64, 65 and 69). A netlist sets the switches after that
include. In `typical` the global switch has nothing to scale: `nfet_06v0_vth0`
and `pfet_06v0_dvth0` are fixed at 0 there (lines 112 and 125).

Two measurements lie behind this record. Each was one local debug run on
ngspice-47 against the pinned model. Neither is a record.

- **Scale of one global draw.** Over 6000 draws, `agauss(0, 1, 3)` had a
  standard deviation of 0.328. With `mc_skew = 3` the multiplier is 0.984, so
  each coefficient above is a 1σ value to within 2 %: 29 mV for
  `nfet_06v0_vth0` and 31 mV for `pfet_06v0_vth0`.
- **The sections do not stack.** A one-device deck that loads `statistical`
  together with `typical`, or with `ff`, does not simulate, in either order.
  ngspice-47 reports 15 `redefinition of .subckt ..., ignored` warnings, then
  fails with `Undefined parameter [var_vth]` and exits 1.

## Decision

1. **Both kinds of spread are sampled.** Every Monte Carlo request loads
   `statistical` for the MOS devices, with the typical diode, resistor and
   MOS-cap sections, and sets `sw_stat_global=1 sw_stat_mismatch=1`. With
   `vary: both` each sample is one die: one draw of every global variable, plus
   the library's per-instance mismatch.
2. **`statistical` takes the place of a corner section.** It sets the same MOS
   parameters as `typical`, `ff`, `ss`, `fs` and `sf` and loads different cards
   for the PMOS and the 3.3 V devices. A request loads it instead of one of
   them, never together with one.
3. **The corner sweeps stay as they are, and Monte Carlo gives the yield
   around the typical centre.** Item 5 (the five-process sweep) is unchanged.
   It remains the process bound for the rows whose limits it grades over that
   sweep. It is not a bound for the pull-up and pull-down rows. Their spec
   scope is "at nominal", item 5 cites only the one-corner `*_nominal` reports
   for them, and the 15-corner `pull*_5v.json` and `pull*_3v3.json` sweeps in
   `sim/gpio-corners/records/20261028T182957Z` carry no limits. Over their
   corners and measured points those sweeps run from 17.0 to 103.1 kΩ, outside
   the 25 to 100 kΩ range at both ends, so they characterise the pulls and do
   not bound them. Item 6 samples global spread and mismatch around typical, at
   nominal supply. Mismatch is not sampled at `ff`, `ss`, `fs` or `sf`.
   - The model offers no way to draw global spread at a skewed corner (item
     2), so the two readings put to #261 differ only in where mismatch is
     sampled.
   - Mismatch is small against every margin measured. The mismatch-only
     control gives 4 to 5 mV on the trip points, 37 to 128 Ω on the pulls and
     0.11 to 0.15 mV on VOL and VOH (table under Consequences). Sampling it at
     four more sections would multiply the fleet load, and no row graded over
     the corners is near enough to its limit for it to matter.
   - For threshold voltage the corners also lie well outside the global
     distribution. For the other global parameters they lie closer, and PMOS
     `xj` and `rdsw` are not skewed at any corner (table below). The corners
     are therefore not a bound on global spread as a whole. That part is what
     the campaign measures, around typical.

   | 5/6 V parameter | 1σ, from `statistical` | `ff` offset | `ss` offset | Offset in σ, `ff` and `ss` |
   |---|---|---|---|---|
   | NMOS `vth0` | 29 mV | −129.8 mV (147) | +119.3 mV (182) | 4.5, 4.1 |
   | NMOS `vsat` | 6.3 % | +8.46 % | −10.1 % | 1.3, 1.6 |
   | NMOS `tox` | 0.42 nm | −1.0 nm | +1.0 nm | 2.4, 2.4 |
   | NMOS `xl` | 20 nm | −42 nm | +70 nm | 2.1, 3.5 |
   | NMOS `xw` | 17.5 nm | +50 nm | −50 nm | 2.9, 2.9 |
   | PMOS `vth0` | 31 mV | +124.5 mV (160) | −122.5 mV (195) | 4.0, 3.9 |
   | PMOS `tox` | 0.41 nm | −1.0 nm | +1.0 nm | 2.4, 2.4 |
   | PMOS `xl` | 20 nm | −46.5 nm | +69 nm | 2.3, 3.4 |
   | PMOS `xw` | 17.5 nm | +50 nm | −50 nm | 2.9, 2.9 |
   | PMOS `xj` | 10 nm | not skewed | not skewed | — |
   | PMOS `rdsw` | 20 % | not skewed | not skewed | — |

   The 1σ column is the coefficient pair combined in quadrature; the offsets
   are in the `ff` and `ss` sections (140 to 172 and 175 to 207). The 3.3 V
   devices of the core-side logic have their own global parameters, with 1σ of
   threshold up to 30 mV for the NMOS and 38 mV for the PMOS (618 and 644).
   Their corner cards select other bins and were not reduced to offsets here.
   **Sample count.** Each request draws 300 samples. A row is graded on a
   target yield of 0.98, for which `klt yield` reports `required_n = 183`, and
   300 samples with no failure put the Clopper-Pearson lower bound at 0.988.
   That supports the 0.98 claim and no 3σ claim. `sg13g2-io-ring` MC.4 takes
   1200 draws because 300 fell short of a 3σ bound; its pass criterion (MC.6)
   is not the one used here.
4. **Two controls show which switch produced the spread.** Five decks at 5 V
   and 25 °C run once with `sw_stat_global=1 sw_stat_mismatch=0` and once with
   `sw_stat_global=0 sw_stat_mismatch=1`, on `statistical` and with the
   campaign's seed. `collect.py` refuses a global-only control with zero
   spread, a request whose global switch is on over any other section, a
   request with a switch off, and a nominal record without both controls. Each
   control's spread is listed beside its nominal row with the switch that
   produced the larger one.
5. **No limit moves.** Every row is graded against the limit it had in the
   first campaign. A row that misses its target yield is reported, not
   relaxed.
6. **Every report names the pinned model.** `provenance.deck.content_hash`
   must equal the sha256 of the pinned `sm141064.ngspice`,
   `6edba54d23b38a2c60f8ffdbaa3eb75a7568c615e4820808969bd1121b77b1aa`.
   `collect.py` refuses a report that names another deck.

## Alternatives considered

- **Reading 2: mismatch at the skewed sections as well.** Not taken (item 3).
  It changes nothing here: the corners' cards take `sw_stat_mismatch` on their
  own, so a later record can add it.
- **Load `statistical` on top of a corner.** Not possible (item 2).
- **Keep the first campaign as the item 6 record.** Rejected. Its yields leave
  out most of the spread of every pull row: the 5 V pull-down has Cpk 1.79
  once global spread is included, against 33.4 there.
- **Lower the yield target or widen a limit.** Not an option (CLAUDE.md:
  agents do not relax the spec to make results pass). No row needed it.

## What this supersedes in DR-0002 Amendment 1

The amendment stays as written. Four of its statements describe the first
campaign and are superseded by this record and by
`sim/mc/records/20261223T105502Z/`:

- "Global (die-to-die) spread is not evaluated at any corner, `typical`
  included." Superseded: it is sampled around typical.
- "The recorded yields and Cpk values describe mismatch at `typical` and
  nothing wider. The `nostat` control sets both switches to 0, so it could not
  show this." True of `20261028T232951Z`, which is no longer cited. The cited
  record has the two controls of item 4.
- "[#261] tracks the missing campaign." Delivered.
- Of the `sg13g2-io-ring` departure: "The recorded campaign has no such
  control. A later campaign needs one before it claims to separate the two
  kinds of spread." The cited record has it.

Still true and unchanged: "Mismatch spread at `ff`, `ss`, `fs` and `sf` is not
evaluated."

## Sibling records read

Neither sibling has decided how global spread combines with corners, so
nothing is inherited here. As with DR-0002 Amendment 1, this record decides
only how to read the gf180mcuD model and this repository's records. The commits
are in the [porting plan](../porting-plan.md#sibling-commits-read).

- **`sky130-io-ring` DR-0003 at `45aa09dc` (its `main`).** It covers PVT.1 to
  PVT.5, ratification is still pending, and it says of Monte Carlo only that
  the `_mm` sections are stretch. Its `spec/decisions/` holds 0001 to 0005.
- **`sg13g2-io-ring` MC.2, MC.4, MC.6 and MC.7 at `b4915ebf` (its `main`, proposed).**
  MC.2 draws mismatch only, because its corner files are skewed means and not
  samples of a process distribution. MC.7 repeats the seeds with `_mismatch`
  removed and requires zero spread. **Departure:** gf180mcuD selects mismatch
  with a switch and not with a section, so the equivalent control keeps
  `sw_stat_global=1` and sets `sw_stat_mismatch=0`. Zero spread cannot be
  required of it, because removing mismatch leaves the global spread. The
  control is read the other way round here: each must show spread, and the
  larger one names the source.

## Consequences

**The record.** `sim/mc/records/20261223T105502Z/`, on the same
`design/gpio.spice` as the first campaign (sha256 `238ca882…`), through `klt
sim --backend batch`: 22 requests of 300 samples, 10 seeded known-bad variants,
2 × 5 switch controls and a repeat run. Client klt 0.10.9, fleet runner
0.10.0, deck hash as in item 6 on all 43 reports. Item 6 cites it; the two
earlier records stay as they are and are not cited.

- **Every row meets target yield 0.98** with `sample_size = sufficient`:
  34 rows at yield 1.000 (Clopper-Pearson lower bound 0.988 at n = 300). None
  missed, so none had to be reported.
- **The lowest Cpk is 1.79**, on `pulldown_5v_25C` (33.4 in the first
  campaign): mean 28.88 kΩ, σ 721 Ω, lowest sample 26.75 kΩ against the 25 kΩ
  minimum. Next are `pullup_5v_25C` at 3.24 (26.7) and `pulldown_3v3_25C` at
  4.37 (66.4). Every other row is at 4.9 or above.
- **The centre does not move.** Every mean agrees with the first campaign's
  within 0.3 %, as sampling noise allows.
- **The global switch produced the spread** of each kind of row at 5 V and
  25 °C. The mismatch-only control reproduces the first campaign's spread,
  which is direct evidence that that campaign sampled mismatch alone.

  | Measurement | σ, both on | σ, global only | σ, mismatch only | σ, first campaign |
  |---|---|---|---|---|
  | `vt_plus` | 20.6 mV | 20.1 mV | 5.22 mV | 5.5 mV |
  | `vt_minus` | 21.9 mV | 22.2 mV | 4.13 mV | 4.1 mV |
  | `hyst` | 8.92 mV | 8.3 mV | 4.67 mV | 4.6 mV |
  | `r_pullup` | 1003 Ω | 991 Ω | 128 Ω | 122 Ω |
  | `r_pulldown` | 721 Ω | 722 Ω | 37.3 Ω | 39 Ω |
  | `voh_drop` | 9.26 mV | 9.26 mV | 0.151 mV | 0.15 mV |
  | `vol` | 4.62 mV | 4.61 mV | 0.110 mV | 0.11 mV |

- **The known-bad variants are detected** at every pairing: `hyst` at six
  corners, with means of 28 to 34 mV at 5 V and 42 to 50 mV at 3.3 V against
  limits of 0.4 V and 0.25 V, and `r_pulldown` in both modes, 9.1 kΩ at 5 V and
  12.8 kΩ at 3.3 V against a 25 kΩ minimum. `--negative nostat` is still
  refused for zero variance: on `statistical` with both switches off its 10
  samples are identical. The repeat run of `pulldown_5v_25C` is bit-identical.
- **`sim/characterization`** now describes this campaign: its Monte Carlo
  column and methodology name the sections read from the cited envelopes.

**Not evaluated, and not claimed.**

- Mismatch at `ff`, `ss`, `fs` and `sf`.
- Diffusion sheet-resistance spread. `statistical` defines `mc_rsh_nplus_u` and
  `mc_rsh_pplus_u`, but every request loads `res_typical` after it, and
  `res_typical` includes `res_statistical_par`, which sets both to 0. A local
  one-deck check on ngspice with the global switch on gave non-zero values with
  `statistical` alone and 0 with `res_typical` added. In the pulls this
  resistance is a small series term (the EE-key review of PR #281 put it near
  22 Ω of 28.9 kΩ).
- Global spread anywhere but around typical. The model has no section that
  draws it at a corner, and PMOS `xj` and `rdsw` are skewed at no corner, so a
  die near a corner with an unlucky global draw is outside both the sweeps and
  this campaign.
- Whether the modelled spread describes silicon. These are pre-silicon
  simulation results; nothing here rates or qualifies a cell, and no ESD claim
  is made.
