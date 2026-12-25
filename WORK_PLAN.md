# Work Plan

Guide generates the backlog snapshot between the markers from GitHub labels.
For project goals and milestones, see the [roadmap](ROADMAP.md).

<!-- guide:plan-body:start -->
_Generated: 2026-12-25T17:50:02Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#262**: docs: accept DR-0009 with full-size clamps and wide Metal5 rails *(held: champion ratification hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#5**: Track the gap to T1 (klayout-tools design-evidence-tiers.md)
- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#317**: Powered core rail: VDD peaks at 7.60-8.10 V under the ESD pulse, with no ratified duty or ceiling

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#259**: Get DR-0009 (six-pad interface) accepted, with two corrections; #245 and #246 wait for it
- **#264**: Use the PDK's own ngspice netlist in gpio-bi_t instead of translating the CDL
- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series
- **#305**: Simulate a pulse between VDD and DVDD through both rail clamps, in both polarities
- **#307**: Correct the klt coverage table: ESD, 5/6 V tap-distance and Dualgate rules are now partly checked

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#313**: Correct the klt coverage table: ESD, 5/6 V tap-distance and Dualgate rules are partly checked

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#262**: docs: accept DR-0009 with full-size clamps and wide Metal5 rails — closes #259 *(held: champion ratification hold)*
- **#319**: sim: take bi_t from the PDK's ngspice netlist and drop the CDL translator — closes #264

## Proposed

Issues carrying `loom:curated`.

- **#5**: Track the gap to T1 (klayout-tools design-evidence-tiers.md) *(curated)*
- **#251**: Correct the claim that 5/6 V FETs do not skew across process corners *(curated)* *(held)*
- **#259**: Get DR-0009 (six-pad interface) accepted, with two corrections; #245 and #246 wait for it *(curated)*
- **#275**: GPIO pad clamp diodes exceed the 3 V forward-drop budget with the drawn metal in series *(curated)*
- **#305**: Simulate a pulse between VDD and DVDD through both rail clamps, in both polarities *(curated)*
- **#307**: Correct the klt coverage table: ESD, 5/6 V tap-distance and Dualgate rules are now partly checked *(curated)*
- **#317**: Powered core rail: VDD peaks at 7.60-8.10 V under the ESD pulse, with no ratified duty or ceiling *(curated)*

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
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 5 |
| Held, no other bucket | 5 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 2 |
| Curated | 7 |
| Architect / Hermit proposals | 1 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
