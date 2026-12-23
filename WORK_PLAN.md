# Work Plan

Guide generates the backlog snapshot between the markers from GitHub labels.
For project goals and milestones, see the [roadmap](ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-23T14:19:30Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#20**: T1 item 7 (post-layout verification): klt pex delta of the GPIO spec suite against the extracted ring cell

## Important

`loom:important`; taken before unlabelled work.

- **#21**: T1 item 8 (characterization report): aggregated per-row characterization of the GPIO, supply pads and ring *(held)*
- **#261**: Sample global process spread in the GPIO Monte Carlo campaign
- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#20**: T1 item 7 (post-layout verification): klt pex delta of the GPIO spec suite against the extracted ring cell
- **#259**: Get DR-0009 (six-pad interface) accepted, with two corrections; #245 and #246 wait for it
- **#261**: Sample global process spread in the GPIO Monte Carlo campaign
- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

_None._

## Proposed

Issues carrying `loom:curated`.

- **#5**: Track the gap to T1 (klayout-tools design-evidence-tiers.md) *(curated)*
- **#251**: Correct the claim that 5/6 V FETs do not skew across process corners *(curated)* *(held)*
- **#259**: Get DR-0009 (six-pad interface) accepted, with two corrections; #245 and #246 wait for it *(curated)*
- **#261**: Sample global process spread in the GPIO Monte Carlo campaign *(curated)*
- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series *(curated)*

## Proposed (Architect / Hermit)

- **#264**: Use the PDK's own ngspice netlist in gpio-bi_t instead of translating the CDL *(hermit)* *(held)*
- **#271**: Remove the pin-order rewrite from gpio-pex now that klt follows --pins *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 1 |
| Important | 3 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 4 |
| Held, no other bucket | 6 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 0 |
| Curated | 5 |
| Architect / Hermit proposals | 2 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
