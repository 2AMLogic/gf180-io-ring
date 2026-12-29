# DR-0013: Tap spacing for 5/6 V devices — the published 15 µm maximum replaces the 20 µm stand-in

**Status: Accepted.** The row made this decision when the spec was ratified: its
target was "stricter of the foundry DRM and 20 µm until the DRM value is
obtained". The manual publishes 15 µm for both tap types, so the target is
15 µm and no new choice is made here. This record applies the rule, withdraws
the 20 µm fallback, and clears the `pending: #322` mark that DR-0003's note
for #307 left on the row. Issue
[#322](https://github.com/2AMLogic/gf180-io-ring/issues/322).

Scope: one spec row and the text that cites it. The 3.3 V tap row, every layout
file and every committed evidence artifact keep their contents. Nothing here is
evidence of latch-up immunity, and no cell gains an ESD claim.

## Context

`spec/io-ring.md` §Latch-up and guard rings carries two tap rows. The 3.3 V row
is 20 µm, from klt's deck (`comp.tap_distance.*.lv.1`). The 5/6 V row was
written before the foundry design rule manual (DRM) had been read: 20 µm as a
stand-in in both Target and Fallback, with the target defined as the stricter
of the manual and the stand-in once the manual's value was obtained.

PR #313 (issue #307, merged 2026-12-26) found that klt's deck checks the 5/6 V
distance at 15 µm, so the 20 µm sat above a checked maximum. It corrected the
klt coverage table, added a note under the latch-up table that withdraws the
stand-in as a design limit, and left both cells of the row at 20 µm, marked
`pending: #322`. A fallback of 20 µm would permit geometry that fails the
foundry rule.

## What was read

All reads on 2026-12-27, from the worktree of this record's PR, `main` at
`f6d6bdc`.

| Where | Revision and file | What it says |
|---|---|---|
| Foundry DRM §7.5 Comp, `DF.13` | `google/gf180mcu-pdk` at `de3240d7529a6970437ac3344820aaae7839f215`, `docs/physical_verification/design_manual/tables_clear/14_COMP33_1.csv` line 24; file sha256 `a4a421c674b2…` | "Max distance of Nwell tap (NCOMP inside Nwell) from (PCOMP inside Nwell)": **20** in the 3.3V column, **15** in the 5V/6V column |
| Foundry DRM §7.5 Comp, `DF.14` | same file, line 25 | "Max distance of substrate tap (PCOMP outside Nwell) from (NCOMP outside Nwell)": **20** (3.3V), **15** (5V/6V) |
| PDK runset, `DF.13_MV` | installed `gf180mcuD`, open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, `libs.tech/klayout/tech/drc/rule_decks/comp.rb`, registry id `df_13_mv`; file sha256 `97030747eb61…` | "…is 15um". Sizes `ntap` by 15 µm in 0.5 µm steps and `and(nwell)`; tests `pactive.overlapping(dualgate)` against it |
| PDK runset, `DF.14_MV` | same file, registry id `df_14_mv` | "…is 15um". `ptap.sized(15.0.um, diamond_limit)`; tests `nactive.overlapping(dualgate)` against it |
| klt `0.8.0` deck | `klt deck rules --deck gf180mcu --format json` | `comp.tap_distance.nwell.mv.1` and `comp.tap_distance.psub.mv.1`: "15um (5V/6V)", scope "7.5 Comp", `limits.max_distance_um` 15.0; `provenance.rule_id` `DF.13_MV` and `DF.14_MV`, `provenance.commit` `f6eeac7…`, `comp.rb` |
| Committed DRC envelope | [`manifests/evidence/item3/io_ring.json`](../../manifests/evidence/item3/io_ring.json), klt `0.8.0`, KLayout `0.30.12`, deck hash `sha256:0eb6df1b…` | `status` `clean`, `violation_count` 0; both klt IDs in `coverage.rules_checked`; `coverage.voltage_domain_warnings` calls them "the MV (15 um) selector"; `provenance.input.content_hash` `sha256:6d38fffb…`, the committed `layout/gf180_io_ring.gds` |
| Origin | `2AMLogic/sky130-io-ring` `main` at `54ae6aaae71e6cf45b412952d98814d6be9a1fab`, `spec/io-ring.md` (blob `9b43759d`), row LU.2 | Still a proposal. Its form is inherited: every point of non-tap diffusion within the limit of a contacted tap wired to its well or substrate net, the limit being the PDK's own ("No internal margin is added"), and a fallback looser than the limit withdrawn on 2026-12-22. Its 6 µm is SkyWater's and is not carried over |

The manual is published as [drm_07_06, Comp](https://gf180mcu-pdk.readthedocs.io/en/latest/physical_verification/design_manual/drm_07_06.html#comp);
the values above were read from the pinned source table. The `_LV` rules in
the same `comp.rb` use 20 µm and select the active that touches neither
`v5_xtor` nor `dualgate`. That is the 3.3 V row, which this record does not
move; the manual's 3.3V column reads 20 µm, so that row already agrees with it.

## Decision

1. **Target: 15 µm.** `min(20 µm, 15 µm) = 15 µm`. The row's rule takes the
   stricter of its stand-in and the manual, and the manual's 5V/6V column gives
   15 µm in both `DF.13` and `DF.14`, so both tap types get the same ceiling.
   The measure is unchanged: distance to a contacted tap diffusion wired to its
   well or substrate net.
2. **Fallback: same, 15 µm.** A fallback is the value a row may relax to and
   still meet its purpose. This row's number is a DRC maximum that the foundry's
   runset checks (`DF.13_MV`, `DF.14_MV`), so there is no looser value that
   still meets it: a 20 µm fallback would permit geometry that fails both rules.
   The fallback is withdrawn rather than kept, as the origin withdrew the
   fallback looser than LU.2.
3. **Stretch: none.** The row keeps its dash.
4. **Rule mapping.** Each manual rule has one runset check and one klt check:

| Manual (DRM §7.5) | Measures | PDK runset | klt `0.8.0` deck | Limit |
|---|---|---|---|---|
| `DF.13` | Nwell tap (NCOMP inside Nwell) to PCOMP inside Nwell | `DF.13_MV` | `comp.tap_distance.nwell.mv.1` | 15 µm |
| `DF.14` | Substrate tap (PCOMP outside Nwell) to NCOMP outside Nwell | `DF.14_MV` | `comp.tap_distance.psub.mv.1` | 15 µm |

5. **The open question is closed for tap distance.** Guard-ring dimensions stay
   open: the foundry's `GR.*` rules are written for the marker-based ring, and
   no `GR.*` rule has passed (DR-0003).

## What the committed evidence shows, and what it does not

The committed stream passes both klt checks: the envelope is `clean` with no
violation and lists both IDs in `coverage.rules_checked`.
`spec/check_klt_coverage.py` ties that envelope to the committed GDS by hash,
holds the klt coverage row and the item 3 narrative to the deck's 15 µm and the
same two IDs, and holds the spec row and item 3 to the same `pending` status.

- **Two checks, one stream, klt's deck.** That is the whole claim. It is not a
  tie of any tap to its rail: the `comp.tap_distance.*` rules read no Contact or
  Metal layer. The tie evidence is `manifests/evidence/guard_rings.md` and item
  11, each with its own limits.
- **A pass can under-report.** The deck selects whole active polygons with no
  part within reach of a tap (its approximation D1), so a long active with one
  end near a tap passes. The voltage selectors also leave a gap (D3): active
  that touches only `v5_xtor` is in neither the 3.3 V nor the 5/6 V check.
- **LVPWELL and the guard-ring marker are separate.** `LPW.*_MV` is in the
  report's `unmodeled_rules`, `latchup_mk` is in none of its coverage lists, and
  no `GR.*` rule has passed. A clean tap result says nothing about them.
- **The PDK's own runset is a different run.** Its one recorded run on this
  stream (`manifests/evidence/item3/pdk/`) is **not clean**: six density
  minimums, `DCF.1b`, `PL.8` and `M1.4` to `M4.4`. It is outside the DRC claim
  and is not cited for the tap rules.
- **Not latch-up immunity.** No latch-up test is simulated or implied.

## Alternatives considered

- **Keep 20 µm as target and fallback.** Rejected. Both permit geometry that
  fails `DF.13_MV` and `DF.14_MV`, and the row's own rule already selects the
  manual's value.
- **Keep 20 µm as the fallback only.** Rejected (Decision 2).
- **Tighten below 15 µm for margin.** Rejected. No source gives a smaller
  number, and the origin adds no internal margin to LU.2.
- **Wait for the origin to ratify LU.2.** Not applicable. The distance is
  PDK-level and the origin's number is SkyWater's. Only the row's form is
  inherited, and this repo's row was ratified with its own rule.

## Consequences

- `spec/io-ring.md`: the 5/6 V row reads 15 µm in Target and Fallback, loses
  `pending: #322`, and the open question cites this record. The 3.3 V row, the
  klt coverage table and every other row are unchanged.
- `layout/README.md` and `manifests/evidence/item3.md` give the same 15 µm and
  cite the committed envelope for the two checks. Both drop the `pending` mark,
  as the coverage check requires the spec row and item 3 to agree on it.
- `spec/README.md` lists this record.
- No layout or evidence artifact changes: the committed stream already passes
  both checks on klt's deck. This record tightens a row; it relaxes none.
