# Porting plan: sky130-io-ring → gf180-io-ring

Status: recorded for issue #2. This is the ledger of what this repo inherits
from its origin, what it re-derives for gf180mcu, and which sibling commits
were read. `spec/io-ring.md` holds the resulting targets.

The origin, `2AMLogic/sky130-io-ring`, opened at the same time as this repo.
**As of its `main` @ `9cf5d41` (read 2026-10-17) it has ratified nothing:**
`spec/` holds only the placeholder `README.md`, `sim/` has no harness, and its
own spec issue [sky130-io-ring#2](https://github.com/2AMLogic/sky130-io-ring/issues/2)
is still open. Per the porting rule, an unratified origin item is **not
decided here**: its row stays `pending: sky130-io-ring#2` and is updated by a
decision record when the origin ratifies. Nothing below invents origin content.

## Sibling commits read

| Repo | Commit read | What was read |
|---|---|---|
| `2AMLogic/sky130-io-ring` | `9cf5d41503b5566935da2bc0b74ccb50a00fcfab` | `README.md` (draft table, scope), `spec/README.md`, tree listing |
| `2AMLogic/sky130-io-ring` | [`049992d578ab5be6412e0937aabdf2b3f66d6bce`](https://github.com/2AMLogic/sky130-io-ring/blob/049992d578ab5be6412e0937aabdf2b3f66d6bce/spec/io-ring.md) | Draft `spec/io-ring.md`, especially GF.2 (input enable), GE.6 (pad leakage) and CELL.1 (analog stretch and corner fallback) |
| `2AMLogic/sky130-io-ring` | [`446c2bea7eb216dca451398f08c95f665d3b2eb2`](https://github.com/2AMLogic/sky130-io-ring/blob/446c2bea7eb216dca451398f08c95f665d3b2eb2/spec/decisions/0004-esd-network-topology.md) | Proposed `spec/decisions/0004-esd-network-topology.md` (ESD network topology, evidence limits, gates G1 and G6), and in `spec/io-ring.md` the rows ESD.1 to ESD.10 and section 5.1. `spec/review-2026-10.md` for gates G5 and G6 |
| `2AMLogic/sky130-io-ring` | [`8ae19fb0990bd1a54cf7238635d59e54489b4bed`](https://github.com/2AMLogic/sky130-io-ring/blob/8ae19fb0990bd1a54cf7238635d59e54489b4bed/spec/decisions/0003-pvt-corner-set.md) | DR-0003 (PVT.1 to PVT.5, ratification pending): 5 V card survey and `tt` probe, for DR-0002 Amendment 1 |
| `2AMLogic/sg13g2-io-ring` | [`b4915ebf169cb68090626547420907876a5fa0a8`](https://github.com/2AMLogic/sg13g2-io-ring/blob/b4915ebf169cb68090626547420907876a5fa0a8/spec/io-ring.md) | Proposed `spec/io-ring.md`, rows MC.1 to MC.7 (mismatch sections and Monte Carlo control), for DR-0002 Amendment 1 |
| `2AMLogic/gf180-tiny10-mcu` | [`26457bccda0c7505ae195cbdbd1eb15b84a6c9fc`](https://github.com/2AMLogic/gf180-tiny10-mcu/tree/26457bccda0c7505ae195cbdbd1eb15b84a6c9fc/spec) | PR #11: `spec/target-spec.md` (C1, A1–A5, A13), `spec/calc.py` (ADC source, pad capacitance, area), `spec/decision-records/DR-0002-analog-blocks.md` |
| `2AMLogic/gf180-tmds-tx` | `9a55961ab5e4608d42ffefb70308adcb4b42213e` | `spec/pad-ring-esd-survey.md`, `spec/decisions/0010-pdk-variant.md`, `0011-pad-esd-strategy.md`, `0013-operating-conditions.md` |
| `2AMLogic/2am` | `b477b950a2b39fd2cd199242ddc4cb1c6949e8da` | `REUSE.md` (stamped-copy and adopt-or-record rules) |
| `2AMLogic/sky130-io-ring` | [`45aa09dcd8d795862495b5b5640e07e8ca63decf`](https://github.com/2AMLogic/sky130-io-ring/blob/45aa09dcd8d795862495b5b5640e07e8ca63decf/spec/decisions/0003-pvt-corner-set.md) | Its `main` at the time: `spec/decisions/` holds 0001 to 0005, none on Monte Carlo; DR-0003 (PVT.1 to PVT.5) still has ratification pending and says of Monte Carlo only that the `_mm` sections are stretch, for DR-0010 |
| `2AMLogic/sky130-io-ring` | [`0b1b4df4a5e5f1409daf9def7790bf4f071bebd6`](https://github.com/2AMLogic/sky130-io-ring/blob/0b1b4df4a5e5f1409daf9def7790bf4f071bebd6/spec/decisions/0004-esd-network-topology.md) | Its `main` at the time (read 2026-12-25), for DR-0011: `spec/decisions/` holds 0001 to 0005 and DR-0004 (blob `684ad708`) is still proposed. Its R2-P uses a powered pulse to test release and sets no ceiling on the peak rail voltage; its §ESD.7 records that the sky130 PDK publishes model validity ranges, not breakdown ratings, and that no absolute maximum was found |
| `2AMLogic/sg13g2-io-ring` | [`b4915ebf169cb68090626547420907876a5fa0a8`](https://github.com/2AMLogic/sg13g2-io-ring/blob/b4915ebf169cb68090626547420907876a5fa0a8/spec/io-ring.md) | Its `main` at the time, read again for DR-0010: MC.2 (proposed) draws mismatch only, because the corner files are skewed means; MC.4 (proposed) takes 1200 draws per point and MC.6 requires every draw to pass; MC.7 (proposed) repeats the seeds without `_mismatch` and requires zero spread; its only decision record is DR-0001 |
| `2AMLogic/sky130-io-ring` | [`54ae6aaae71e6cf45b412952d98814d6be9a1fab`](https://github.com/2AMLogic/sky130-io-ring/blob/54ae6aaae71e6cf45b412952d98814d6be9a1fab/spec/decisions/0004-esd-network-topology.md) | Its `main` at the time (read 2026-12-25), for DR-0012: `spec/io-ring.md` row ESD.7 and DR-0004 (blob `9af75f81`), both still *proposed; ratification pending*. ESD.7 makes the sky130 PDK's published model validity ranges the only limit on a simulated ESD result for the 5 V devices and the junction diodes, by operator ruling of 2026-12-22 ("Adopted limit"), and reports an excursion as "outside model validity"; the ruling covers no thin-oxide device and ratifies nothing. Its ranges are sky130 model ranges and none is adopted here |
| `2AMLogic/sg13g2-io-ring` | [`eaaa1ad9bc1bcea1f7cac19342781545af6dfd21`](https://github.com/2AMLogic/sg13g2-io-ring/blob/eaaa1ad9bc1bcea1f7cac19342781545af6dfd21/spec/io-ring.md) | Read 2026-12-25, for DR-0012: ESD.6 (3.30 V on HV gate differentials, provisional 4.0 V in the pulse window) and ESD.7 (HV `\|VDS\|` 5.3 V, from published minimum breakdown). A source class DR-0012 records as option 2(e); no number is carried over |

PDK and tool facts in `spec/io-ring.md` were read from the installed PDK
(`gf180mcuD`, open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, the
revision `klt pdk find` resolves on the build host) and from `klt`
`0.7.1.dev1743+g7ee09483b748`, deck content hash
`sha256:612a48b497a015b1e92d6eb93c98a4dc35e00c954dd7ba93a924d8ea6c49d1e7`
(`klt deck info --deck gf180mcu`, `released: False`, a development build).
The PDK pin itself is issue #3's job; see DR-0002.

## Six-pad consumer requirements (2026-12-23)

At the later origin revision above, GF.2 defines the core input level when
disabled, GE.6 proposes up to 100 nA pad leakage at 25 °C and 1 µA at
125 °C, and CELL.1 still treats an analog pass-through pad as a stretch.
These rows await ratification. The consumer proposes an 8-bit ADC with ±2 LSB
total error from a 10 kΩ source and budgets 3 pF for the pad. Its six-pin
assignment leaves four signals, one supply and one ground.
[DR-0009](decisions/0009-six-pad-support.md) defines a gf180-only assembly
for those constraints. It also
[compares its clamps](decisions/0009-six-pad-support.md#relation-to-the-origins-esd-record)
with the origin's proposed ESD record, read at `446c2be`. The inheritance ledger
below records the earlier `9cf5d41` baseline.

## Inherited items

| Item | Origin state | This repo | Source |
|---|---|---|---|
| Draw-vs-adopt decision on foundry cells | not ratified | `pending: sky130-io-ring#2`. Working stance, from this repo's README and CLAUDE.md only: `gf180mcu_fd_io` is reference and comparison, not wrapped or re-tiled | origin `9cf5d41` |
| Cell set | draft only (README table row "Cell set") | draft row mirrored in `spec/io-ring.md` §Cell set, marked `pending: sky130-io-ring#2` | origin `9cf5d41` README |
| GPIO function list | draft only (README table row "GPIO") | mirrored, `pending: sky130-io-ring#2` | origin `9cf5d41` README |
| Ring structure | draft only (README table row "Ring") | mirrored, `pending: sky130-io-ring#2` | origin `9cf5d41` README |
| ESD-evidence rule (what pre-silicon evidence can and cannot show) | draft wording only (README, "ESD robustness is a silicon property") | adopted verbatim as the working rule in `spec/io-ring.md` §ESD evidence; formal ratification `pending: sky130-io-ring#2` | origin `9cf5d41` README |
| Spec structure (target / fallback / stretch columns, decision records) | not ratified; origin `spec/README.md` is a placeholder | followed by convention (target / fallback / stretch; numbered records in `spec/decisions/`), `pending: sky130-io-ring#2` | origin `9cf5d41` |
| Signoff definitions (DRC, LVS, latch-up/guard-ring, ring ERC) | draft only (README table row "Signoff") | mirrored, `pending: sky130-io-ring#2`; the gf180mcu rule coverage of each is re-derived (below) | origin `9cf5d41` README |
| Harness and testbench logic | none exists in the origin (`sim/` is a placeholder) | `pending: sky130-io-ring#2`; no stamped copy possible yet. Whether the harness runs unchanged on gf180mcu cannot be answered until it exists (recorded as an open question in `spec/io-ring.md` §Open questions). When it lands it arrives as a stamped copy per `2am/REUSE.md`, not a rewrite | origin `9cf5d41` tree |

## Re-derived items

| Item | Reason it is re-derived | Where |
|---|---|---|
| Supplies and device flavor per path | gf180mcu is dual gate oxide (3.3 V and 5/6 V); the origin's process has no equivalent split | `io-ring.md` §Supplies and devices |
| GPIO electrical targets | device-level; values depend on 5/6 V devices | §GPIO electrical targets |
| Geometry (pitch, depth, pad, rails) | surveyed from `gf180mcu_fd_io` LEF and the `gf180-tmds-tx` survey, not assumed | §Geometry |
| ESD network and discharge paths | different devices (`diode_nd2ps_06v0`, `diode_pd2nw_06v0`, 6 V GGNMOS with ESD implant); DR-0001 | §ESD network |
| Latch-up and guard rings | gf180mcu rules differ; klt coverage measured | §Latch-up and guard rings |
| PVT corners | gf180mcuD defines the process names and applies corner-specific parameters to shared 5/6 V FET cards (DR-0002 Amendment 1) | §PVT corners |
| klt deck coverage | the deck and its gaps are per PDK | §klt coverage |

## Same-PDK sibling: adopt or record

`gf180-tmds-tx` drew a custom pad and a diode-clamp ESD structure on this PDK.
Outcome in [DR-0001](decisions/0001-esd-structure-from-gf180-tmds-tx.md):
adopt the device family and the ring-continuity and substrate-tap
requirements; do not adopt its pad-specific sizing, capacitance budget, or the
GGNMOS pad cell. A general-purpose rail clamp is not covered by that sibling
and stays open.

No `consumes:` edge is declared (see CLAUDE.md); reading the sibling is
awareness, not a dependency, and no file was copied from it.
