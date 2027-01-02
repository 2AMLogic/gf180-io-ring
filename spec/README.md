# spec

The ratified target specification, the porting plan and decision records.

| Document | Contents |
|---|---|
| [`io-ring.md`](io-ring.md) | Target / fallback / stretch for every parameter, PVT corners, klt rule coverage |
| [`porting-plan.md`](porting-plan.md) | Items inherited from `sky130-io-ring` (with commit), items re-derived, sibling commits read |
| [`decisions/`](decisions/) | Decision records, numbered monotonically across the whole spec |

Decision records:

- [DR-0001](decisions/0001-esd-structure-from-gf180-tmds-tx.md): ESD structure from `gf180-tmds-tx` (partial adopt)
- [DR-0002](decisions/0002-pvt-corner-set.md): PVT corner set and the thick-oxide corner limitation
- [DR-0003](decisions/0003-rail-clamp-devices.md): rail-clamp devices for `DVDD`/`DVSS` and the core rails (Amendments 1 and 2 size the I/O and core rail clamps)
- [DR-0004](decisions/0004-pex-merged-dvss-vss.md): `DVSS` and `VSS` are one extracted net; pex ties the declared pins
- [DR-0005](decisions/0005-vdd-dvdd-coupling.md): no dedicated `VDD`/`DVDD` coupling in the shared-substrate ring
- [DR-0006](decisions/0006-powered-rail-transient-duty.md): duty and peak budget for a transient on a powered `DVDD` rail
- [DR-0007](decisions/0007-klayout-version-range-for-layout-regen.md): tolerated KLayout version range (`0.28.16`–`0.30.12`) and write guard for layout regeneration
- [DR-0008](decisions/0008-core-rail-clamp-budget.md): 4.0 V peak budget for the unpowered core rail clamp
- [DR-0009](decisions/0009-six-pad-support.md): six-pad interface for a 3.3 V part, with analog GPIO, tied power pads and a single row (design targets only, its spec rows stay Proposed)
- [DR-0010](decisions/0010-monte-carlo-global-spread.md): global process spread in the Monte Carlo campaign, and how the campaign combines with the process corners
- [DR-0011](decisions/0011-powered-core-rail-transient-duty.md) (Proposed): duty and ceiling for a transient on a powered core `VDD` rail, with the clamp gate drive instrumented
- [DR-0012](decisions/0012-model-validity-limit-on-simulated-esd.md) (Proposed) records the automated selection on #325 to decline an equivalent of the origin's ESD.7 for now. The gf180mcu sources searched give measured sweeps and DC or wafer-test references, but no model-validity voltage interval for the simulated devices.
- [DR-0013](decisions/0013-mv-tap-spacing.md): tap spacing for 5/6 V devices is the published 15 µm maximum, derived from the row's stricter-of rule; the 20 µm stand-in and its fallback are withdrawn
- [DR-0014](decisions/0014-pad-clamp-diode-size.md): GPIO pad clamp diodes at 17.8 × 17.8 µm, the 3.0 V budget covering the whole way from the landing to the rail

Rows marked `pending: sky130-io-ring#2` wait on the origin; when it ratifies, a
decision record updates them. Spec changes go through a decision record.
