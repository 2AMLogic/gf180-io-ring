# Work Plan

Guide generates the backlog snapshot between the markers from GitHub labels.
For project goals and milestones, see the [roadmap](ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-25T09:30:56Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#5**: Track the gap to T1 (klayout-tools design-evidence-tiers.md)
- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#305**: Simulate a pulse between VDD and DVDD through both rail clamps, in both polarities
- **#306**: Check that every pad-side driver and clamp sits inside a closed guard ring in the committed GDS
- **#307**: Correct the klt coverage table: ESD, 5/6 V tap-distance and Dualgate rules are now partly checked

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#259**: Get DR-0009 (six-pad interface) accepted, with two corrections; #245 and #246 wait for it
- **#264**: Use the PDK's own ngspice netlist in gpio-bi_t instead of translating the CDL
- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series
- **#304**: Simulate release of the core VDD/VSS clamp on a powered rail over 15 corners
- **#308**: Share one runner between the rail-clamp-routed and pad-clamp-routed benches

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#310**: sim: share one runner between the rail-clamp-routed and pad-clamp-routed benches

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

_None._

## Proposed

Issues carrying `loom:curated`.

- **#5**: Track the gap to T1 (klayout-tools design-evidence-tiers.md) *(curated)*
- **#251**: Correct the claim that 5/6 V FETs do not skew across process corners *(curated)* *(held)*
- **#259**: Get DR-0009 (six-pad interface) accepted, with two corrections; #245 and #246 wait for it *(curated)*
- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series *(curated)*
- **#295**: sim: gpio-bi_t negative control bad-load does not fail on the pinned toolchain (its 1 kA load converges) *(curated)* *(held)*
- **#304**: Simulate release of the core VDD/VSS clamp on a powered rail over 15 corners *(curated)*
- **#305**: Simulate a pulse between VDD and DVDD through both rail clamps, in both polarities *(curated)*
- **#306**: Check that every pad-side driver and clamp sits inside a closed guard ring in the committed GDS *(curated)*
- **#307**: Correct the klt coverage table: ESD, 5/6 V tap-distance and Dualgate rules are now partly checked *(curated)*

## Proposed (Architect / Hermit)

- **#271**: Remove the pin-order rewrite from gpio-pex now that klt follows --pins *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 3 |
| In Progress (`loom:building`) | 5 |
| Held, no other bucket | 5 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 0 |
| Curated | 9 |
| Architect / Hermit proposals | 1 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
