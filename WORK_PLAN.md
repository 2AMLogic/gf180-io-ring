# Work Plan

Guide generates the backlog snapshot between the markers from GitHub labels.
For project goals and milestones, see the [roadmap](ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T11:57:34Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#245**: Draw and verify the analog-capable GPIO cell *(held)*
- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

_None._

## Proposed

Issues carrying `loom:curated`.

- **#245**: Draw and verify the analog-capable GPIO cell *(curated)* *(held)*
- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series *(curated)*

## Proposed (Architect / Hermit)

- **#271**: Remove the pin-order rewrite from gpio-pex now that klt follows --pins *(hermit)* *(held)*
- **#345**: Share the routed-clamp resistance cards without loading the rail bench *(hermit)*
- **#350**: Share GPIO binding-point margin arithmetic across collectors and characterization *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 1 |
| Held, no other bucket | 4 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 0 |
| Curated | 2 |
| Architect / Hermit proposals | 3 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
