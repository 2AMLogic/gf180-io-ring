# DR-0008: Peak-voltage budget for the core `VDD`↔`VSS` rail clamp

**Status: Accepted.** The operator chose the 4.0 V budget in round
`20261206-r27`, Q18, option `a`. [Ruling on PR #50](https://github.com/2AMLogic/gf180-io-ring/pull/50#issuecomment-7473369774)

This decision is ratified on merge only if the independent EE reviewer has approved
DR-0003 Amendment 2’s hot-corner explanation at the commit being merged. The earlier
market assessment stands. If the ratification procedure requires a market key on that
commit, renew it before merge. [EE recheck scope](https://github.com/2AMLogic/gf180-io-ring/pull/50#issuecomment-6637360770)

The proposal was numbered DR-0004 at ratification. That number now identifies the
merged-ground PEX decision on `main`.

## Context

`spec/io-ring.md` §ESD network gives the core rail clamp only a device class
("one per core-supply pad, 3.3 V devices") and no voltage the clamp must hold. DR-0003
chose the clamp (RC-triggered `nfet_03v3`) and its Amendment 1 gave the `DVDD` clamp a
6 V peak budget, the `*_06v0` device class, labelled an assumption. Before this decision the core
clamp had no such budget. The manifest listed `esd_core_rail_clamp` as a gap holding
item 5 at `partial_coverage`.

## Decision

1. **Budget.** Peak core `VDD` under the stress pulse is at most **4.0 V**.
2. **Source (an assumption, not a spec row).** The `DVDD` budget is 6.0 V against a
   5.0 V nominal, a headroom ratio of 1.2. The same ratio on the 3.3 V nominal is
   3.96 V, rounded to 4.0 V. A `*_03v3` "device class" label (3.3 V) cannot serve as
   the bound as it does for `*_06v0`: it is below the 3.63 V that DR-0002's +10 % supply
   corner already applies in normal operation. The open PDK states no absolute-maximum
   rating for the 3.3 V devices that this record could cite instead.
3. **Stress.** The same pulse as the `DVDD` bench (DR-0003 Amendment 1): 1.33 A
   (2 kV / 1.5 kohm HBM arithmetic, a design target only), 10 ns rise, 100 ns plateau,
   into `VDD` with `DVDD`, `DVSS`, `VSS` at 0 V and the cell unpowered.
4. **Check.** `esd_core_rail` request in `sim/gpio-corners`, `v_peak` bounded by 4.0 V,
   at the 15 PVT corners of DR-0002. The 3.3 V devices skew in `ff`/`ss`/`fs`/`sf`, so
   unlike the `DVDD` bench this one does see process spread on its main devices. The
   bench is unpowered, as in DR-0003, so the 3.63 V supply corner is not a separate point.

## Alternatives considered

- **Stay at the `*_03v3` label, 3.3 V.** Rejected: below normal operation.
- **Use 6.0 V, as `DVDD`.** Rejected: that is the 6 V device class's number; it would
  let a 3.3 V gate see nearly twice its nominal.
- **Relax the budget until the as-captured 400 µm clamp passes.** Rejected (CLAUDE.md:
  agents do not relax a bound to make results pass). The bench is built to the bound
  and the clamp is resized (DR-0003 Amendment 2).

## Consequences

- If the operator picks another budget, `V_CORE_BUDGET` in
  `sim/gpio-corners/gen_requests.py` changes with it and the record is rerun; the
  failing or superseded record stays untouched.
- The 4.0 V figure is not a rating and not a claim about gate-oxide reliability.
  Release after the pulse, absence of latching and normal-operation leakage of the wider
  clamp are not evaluated (the bench ends at 130 ns).
- The item 5 envelope for `esd_core_rail` retires the `esd_core_rail_clamp` gap.
  Its worst peak was 3.881 V at `ss` and 125 °C across the 15 corners.
