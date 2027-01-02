# T1 item 3: DRC clean (claim)

Evidence for item 3 of the T1 checklist (`manifests/design-evidence-tiers.md`).
Nothing here says any cell is ESD-rated or qualified: **clean means clean
against klt's open `gf180mcu` deck only**, which does not model every rule (see
the coverage quoted below). The PDK's own runset checks more and is **not clean**
on `io_ring`: 6 violations of 6 rules, all density minimums, listed under "The PDK's own runset".

## Reports

One `klt drc --format json` envelope per top cell of `layout/gf180_io_ring.gds`
(`input.content_hash` `sha256:b470e186c6904c9d80bab4cb7be62e11eb14bcbf5f852a8db2ff663c694cea53`, equal to
`manifests/evidence/item2.json`). Each was produced with
`uvx --from "klayout-tools==0.8.0" --with klayout==0.30.12 klt drc layout/gf180_io_ring.gds --deck gf180mcu --top <cell> --format json`
(no `--waivers`, `--rules` subset or `--allow-deck-errors`) and passes
`klt drc --check <report>`. Deck `gf180mcu`
`sha256:0eb6df1bafc5106ec50bd58479dbd7cda36bb685f1ef18cd3a2244a6e7e48666`; `provenance.klt_version` `0.8.0`;
KLayout `0.30.12` (the deck run; the stream itself is also generated
under KLayout 0.30.12, see `layout/README.md`).

| Cell | Envelope | status | violations |
|---|---|---|---|
| `io_ring` | `manifests/evidence/item3/io_ring.json` | `clean` | 0 |
| `gpio` | `manifests/evidence/item3/gpio.json` | `clean` | 0 |
| `dvdd_pad` | `manifests/evidence/item3/dvdd_pad.json` | `clean` | 0 |
| `dvss_pad` | `manifests/evidence/item3/dvss_pad.json` | `clean` | 0 |
| `core_pad` | `manifests/evidence/item3/core_pad.json` | `clean` | 0 |
| `corner` | `manifests/evidence/item3/corner.json` | `clean` | 0 |
| `filler` | `manifests/evidence/item3/filler.json` | `clean` | 0 |
| `filler_5` | `manifests/evidence/item3/filler_5.json` | `clean` | 0 |
| `filler_1` | `manifests/evidence/item3/filler_1.json` | `clean` | 0 |

The manifest cites the `io_ring` envelope; the other eight are per-cell
evidence for the same stream. Regenerate all with `layout/regen.sh` and the
command above, never by editing an envelope.

## The PDK's own runset

The PDK ships its own KLayout runset, `libs.tech/klayout/tech/drc/gf180mcu.drc`. It has rules
that klt's deck does not, and klt 0.8.0 names only some of those in `coverage.unmodeled_rules`:
`CO.7`, `CO.2b`, `PL.9`, `NW.2b_LV`, `CUP.2` and the density rules below are missing from that list.
A clean `klt drc` therefore says nothing about them (issue #276).

One run of the whole runset on `io_ring` is recorded in `manifests/evidence/item3/pdk/io_ring.json`,
written by `manifests/evidence/item3/pdk/run.sh`. It is a disclosure. The manifest does not cite it,
the item-3 claim does not rest on it, and CI does not run it. What it ran:

- the stream above (`provenance.input.content_hash`), variant `gf180mcuD`, KLayout 0.30.12 through klt 0.8.0;
- the runset of open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, `gf180mcu.drc`
  `sha256:e7c7d2597890cfcb4cf0e5312f5652051a119fb3e1cc1772a6e5c04594bc65d8`. The report's `deck.tree` hash
  leaves out the 41 files in `rule_decks/`, which hold the rules (klayout-tools#10169, fixed after 0.8.0).
  `cat rule_decks/*.rb | sha256sum` gives `b58d9025611fae5e8063a214dcd320043f6f82cfc04cb71c3545e98a73570e9c`.
  Whether the runset differs at `c6d73a35`, the revision the device models are pinned to, was not checked.

| Rule | Asks for | Previous stream (`f0d018ea`) | Now | What was done |
|---|---|---|---|---|
| `CO.7` | COMP contact to gate, 0.15 um | 138,264 | 0 | fixed: contacts centred in the source/drain column, 0.20 um from the gate |
| `CO.2b` | 0.28 um between contacts in arrays of 4 x 4 or more | 11,384 | 0 | fixed: 0.28 um in such arrays (the two pad-clamp diodes) |
| `PL.5a_MV`, `PL.5b_MV` | field Poly2 to COMP, 0.3 um | 3,924 each | 0 | fixed: gate bar and contact pad start 0.3 um above the COMP |
| `DV.8` | Dualgate encloses Poly2 by 0.4 um | 652 | 0 | fixed: Dualgate reaches 0.4 um past the gate bar |
| `PL.9` | no Poly2 across a Dualgate edge | 644 | 0 | fixed with `DV.8` |
| `MT.2b` | 0.6 um to MetalTop wider than 10 um | 8 | 0 | fixed: the extra core Metal5 of `core_pad` drawn 0.1 um shorter |
| `NW.2b_LV` | Nwells at different potential, 1.4 um | 8 | 0 | fixed: the `DVDD` and `VDD` wells of `gpio` were 0.8 um apart. Both hold 5/6 V devices, so they are now 1.7 um apart, the `NW.2b_MV` value |
| `ESD.3b`, `ESD.7` | no ESD implant on PCOMP | 8 each | 0 | fixed: one implant box per clamp device instead of one over the group and its P+ taps |
| `CUP.2` | bond-pad metal at least 1 um wide | 4 | 0 | fixed by the wide pad-clamp metal of issue #256, which replaced the 0.4 um wire that left each GPIO landing |
| `DCF.1b` | COMP density, 25 % | 1 | **1** | accepted, see below: 11.3 % |
| `PL.8` | Poly2 density, 14 % | 1 | **1** | accepted: 6.0 % |
| `M1.4`, `M2.4`, `M3.4`, `M4.4` | metal density, 30 % | 1 each | **1 each** | accepted: 6.1 %, 11.2 %, 15.7 %, 17.1 % |
| Total | | 158,834 | **6** | |

The runset reports a cell once per orientation, so the ring's four sides make each count four times
the count in one cell drawing.

**Why the density rules are accepted.** They are minimums "over the entire die" and the rule text
asks for dummy fill to reach them. This ring is not a die: fill goes in at chip level, after the core
is placed, and none is drawn here. The empty core is not the whole reason. It is 13 % of the window,
and the ring's own area is under each minimum too. Whoever integrates the ring has to add the fill
and run these rules again.

**What this run does not show.** A rule keyed to a layer the stream does not draw has nothing to
check, so its silence is not evidence: that covers the guard-ring marker (`GR.*`), LVPWELL, deep Nwell
and SAB. `ESD.10` asks for an `LVS_IO` marker over the I/O devices. None is drawn, and the runset
does not report a missing one. The density figures are from the runset's log for this stream; the
report holds only the violations.

## Coverage, quoted from `manifests/evidence/item3/io_ring.json`

`coverage.layers_in_stream_without_rules`:

```json
["0/0", "34/10", "36/10", "42/10", "46/10", "81/10", "166/5"]
```

`coverage.rules_skipped`:

```json
["bjt.separation.comp.1", "cap_mk.ongrid.1", "comp.separation.guard_ring_mk.1", "dnwell.ongrid.1", "drc_bjt.ongrid.1", "efuse_mk.ongrid.1", "fusetop.ongrid.1", "metal1.separation.guard_ring_mk.1", "metal2.separation.guard_ring_mk.1", "metal3.separation.guard_ring_mk.1", "metal4.separation.guard_ring_mk.1", "metal5.separation.guard_ring_mk.1", "metaltop.ongrid.1", "metaltop.separation.guard_ring_mk.1", "metaltop.space.1", "metaltop.width.1", "mim.enclosing.fusetop.1", "mim.enclosing.via4.1", "mim.space.1", "mim_l_mk.ongrid.1", "nwell.separation.guard_ring_mk.1", "plfuse.ongrid.1", "poly2.enclosing.sab.1", "poly2.separation.guard_ring_mk.1", "res_mk.ongrid.1", "resistor.ongrid.1", "sab.ongrid.1", "sab.separation.contact.1", "sab.space.1", "sab.width.1"]
```

`coverage.deck_scope`:

```json
["10.4.2 MIM Option B", "10.7 DRC_BJT Mark Layer", "7.12 Contact", "7.13 Metaln", "7.14 Vian", "7.15 MetalTop", "7.4 Nwell", "7.5 Comp", "7.7 Poly2", "7.8 Nplus", "7.9 Pplus", "9.1 Bond Pad", "ESD", "GR", "OFFGRID", "SB"]
```

The layers without rules are the stream's boundary layer (`0/0`), the
Metal1-5 label layers (`34/10`, `36/10`, `42/10`, `46/10`, `81/10`), which carry
only net names, and the MOS-capacitor recognition marker `MOS_CAP_MK` (`166/5`),
which `klt lvs` needs (T1 item 4) and the deck has no rule for. The diode
recognition marker `DIODE_MK` (`115/5`) is also drawn, over the 17.8 x 17.8 diode
Comp.

## Coverage against `spec/io-ring.md` §klt coverage

The spec table now follows this report (issue #307; `spec/check_klt_coverage.py`
holds the two together). At klt `0.8.0` the deck's
`coverage.rules_checked` includes `dualgate.ongrid.1`, `dualgate.space.1`,
`dualgate.width.1` and `esd.area.1`, `esd.holes_area.1`, `esd.overlap.comp.1`,
`esd.separation.nplus.1`, `esd.separation.pplus.1`, `esd.space.1`,
`esd.width.1`. The table below distinguishes the checks that passed from the gaps in
klt's deck. The PDK's runset covers several of those gaps (see above).

| Spec area | State at klt 0.8.0 |
|---|---|
| Guard-ring marker rules `GR.1`-`GR.11` | not checked: every `*.separation.guard_ring_mk.1` is in `rules_skipped`; `GR.1`, `GR.3`, `GR.4`, `GR.6`, `GR.11` are in `unmodeled_rules` |
| ESD implant remainder | `ESD.3a`, `ESD.3b`, `ESD.4a`, `ESD.6`, `ESD.7`, `ESD.9`, `ESD.10`, `ESD.pl` are in `unmodeled_rules` |
| Other Dualgate / 5-6 V rules | `DV.1`, `DV.3`, `DV.6`-`DV.9` and the `*_MV` columns are in `unmodeled_rules` |
| 5/6 V latch-up taps | Both 15 µm deck checks passed for `io_ring` (`comp.tap_distance.nwell.mv.1` and `comp.tap_distance.psub.mv.1`, the manual's `DF.13` and `DF.14`): each is in `coverage.rules_checked` of the committed envelope, `status: clean`, no violations. That is evidence for those two checks on this stream only. It does not tie any tap to its rail, and it says nothing about LVPWELL, `latchup_mk` or the guard-ring rules (next row) or about the density result of the PDK's own runset (above). The [spec row](../../spec/io-ring.md#latch-up-and-guard-rings) is derived in [DR-0013](../../spec/decisions/0013-mv-tap-spacing.md). |
| LVPWELL and `latchup_mk` | The `LPW.*_MV` rules are in `unmodeled_rules`. The report has no `latchup_mk` entry in any coverage list. |
| Pad opening | Both `pad.enclosing.metal5.1` and `pad.ongrid.1` passed. Opening size (`PAD.1`) and opening-to-opening spacing (`PAD.2`) are published, assembly-dependent guidelines outside this report's coverage. See [spec §klt coverage](../../spec/io-ring.md#klt-coverage-answer-to-open-question-a). |
| SAB, MetalTop | `sab.*`, `metaltop.*` are in `rules_skipped`. `via1.*`, `via2.*` and their Metal enclosures are checked now that the stream draws Via1/Via2 |

The Metal2/3/4 wiring, the wide rail metal and the wide metal of the pad clamps
(issue #256) are drawn and are inside this clean result (Via1 to Via4 and Metal1-5
spacing, width and enclosure rules are checked). The clamp's cut arrays sit on a
0.62 um lattice: 0.36 um between cuts, the array spacing of the DRM's `Vn.2b`, which
the deck does not model (its via rule is the plain 0.26 um of `Vn.2a`). Metal3 and
Metal4 run under the pad opening; the deck has no circuit-under-pad rule (the PDK's
`cup.rb` asks 1 um of width and of slot space there, and the plates are solid).
Gaps under 0.28 um that the router leaves between shapes of one net were
closed in the generator (`Wiring.close_gaps`; Metal2 in every wired cell, Metal3-4
in `gpio` and the supply pads), not waived. MetalTop and SAB are not checked;
connectivity is evidenced by `layout/check_connectivity.py` and `klt components`,
not by the deck.

## Negative control

`klt drc --negative-control` requires `--engine klayout` and a PDK-native deck; the
claim rests on the curated engine, which has no such option. Equivalent known-bad
layout for it: an earlier committed stream
(`origin/main` at `3152493`, content hash
`sha256:24e8f0ec7325264d699adcbf369f5677b7b904b87ad664a593bbca98e53f9c1e`),
same deck and options, `--top io_ring`: `status: violations`,
`violation_count: 2760`, `dualgate.space.1` 8, `metal1.space.1` 64, `nplus.enclosing.comp.1` 64, `nplus.enclosing.poly2.1` 1856, `pplus.enclosing.comp.1` 32, `pplus.enclosing.comp.far.1` 32, `pplus.enclosing.poly2.1` 704. So the deck does fail on
this stream's layers; the fix was in the generator geometry (implant extension
beyond comp and gate region raised to 0.4 um, diode tap rings moved off the
diode, one Dualgate marker over stacked rows), with no waiver.
