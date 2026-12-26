# Work Plan

Guide generates the backlog snapshot between the markers from GitHub labels.
For project goals and milestones, see the [roadmap](ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-26T21:10:55Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#331**: docs: record the automated selection to decline an ESD.7 equivalent *(held: champion ratification hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#5**: Track the gap to T1 (klayout-tools design-evidence-tiers.md)
- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#322**: Spec: re-derive the 5/6 V tap-spacing row against the 15 µm rule in the open PDK
- **#335**: Share routed clamp report validation between the pad and rail collectors

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#259**: Get DR-0009 (six-pad interface) accepted, with two corrections; #245 and #246 wait for it
- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series
- **#325**: Decide whether gf180 adopts an equivalent of sky130-io-ring ESD.7 (model validity ranges as the limit on simulated ESD results)

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#331**: docs: record the automated selection to decline an ESD.7 equivalent — closes #325 *(held: champion ratification hold)*

## Proposed

Issues carrying `loom:curated`.

- **#5**: Track the gap to T1 (klayout-tools design-evidence-tiers.md) *(curated)*
- **#259**: Get DR-0009 (six-pad interface) accepted, with two corrections; #245 and #246 wait for it *(curated)*
- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series *(curated)*
- **#322**: Spec: re-derive the 5/6 V tap-spacing row against the 15 µm rule in the open PDK *(curated)*
- **#325**: Decide whether gf180 adopts an equivalent of sky130-io-ring ESD.7 (model validity ranges as the limit on simulated ESD results) *(curated)*
- **#335**: Share routed clamp report validation between the pad and rail collectors *(curated)*

## Proposed (Architect / Hermit)

- **#271**: Remove the pin-order rewrite from gpio-pex now that klt follows --pins *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 2 |
| In Progress (`loom:building`) | 3 |
| Held, no other bucket | 5 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 1 |
| Curated | 6 |
| Architect / Hermit proposals | 1 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
