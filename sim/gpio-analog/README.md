# Standalone 3.3 V analog GPIO bench

The DUT is `design/gpio_analog.spice` with the two supply pins on a common source
and both grounds at zero. The batch campaign measures the schematic targets in
[DR-0009](../../spec/decisions/0009-six-pad-support.md). Issue #250 owns the
landing-to-core extracted resistance and full 1 MHz pad capacitance.

## Run

From the repository root on a batch-enabled host with `uvx`, ngspice and the
pinned gf180mcuD models:

    sim/check_env.sh
    python3 -I sim/gpio-analog/run.py
    python3 -I sim/gpio-analog/run.py --resume sim/gpio-analog/records/<stamp>

`sim/check_env.sh` selects open_pdks `c6d73a35f524070e85faff4a6a9eef49553ebc2b`.
Set `PDK_ROOT` to its store if needed, following the [installation example](../gpio-corners/README.md).
Keep the prepared model directory available for a resume. The runner stages the
models with klt 0.10.9 and submits one request at a time. Each UTC record keeps
the copied DUT, input hashes, requests, job reports, waveforms for the DC runs and
yield reports. A retry writes a new attempt directory. Exit 0 indicates a completed
passing batch run, 3 a measured limit miss, and 1 an incomplete campaign. The
summary in `record.md` identifies failed and pending requests. Return a limit miss
to DR-0009 for decision.

To validate request expansion, or to run the eight deterministic decks at a
single typical 25 °C, 3.30 V debug point, use a fresh output directory:

    python3 -I sim/gpio-analog/run.py --dry-run /tmp/gpio-analog-plan
    python3 -I sim/gpio-analog/run.py --probe /tmp/gpio-analog-probe

The measurement and coverage regression checks run with Python alone:

    python3 -I sim/gpio-analog/selftest.py

## Measurements

- **Analog DC.** With A, OE, IE, PU and PD grounded, step PAD by 10 mV from
  zero to the rail and back in one DC sweep. Sweep 2.97, 3.30 and 3.63 V at
  every DR-0002 process and temperature (45 combinations). `ff` and `ss` take
  their corresponding diode, resistor and MOS-cap skews. `fs` and `sf` take
  typical passives. Start with zero load current at AIN, then repeat on the
  same device with a 1 µA sink. The collector checks the two PAD bias grids and
  actual load currents before dividing the change in AIN voltage by the load
  step. The 1 mΩ schematic link represents an uninterrupted metal connection.
- **Currents and Y.** Positive `i(Vsense)` flows into PAD. Total consumption is
  `−i(Vrail)` with both supply pins on the source, measured directly at zero AIN
  load. The signed leakage has magnitude limits of 250 nA across PVT and
  100 nA at 25 °C. The common source must deliver at most 1 µA. At each grid
  point the bench checks that unloaded AIN follows PAD within 1 µV and uses
  0.4 V (the GPIO low-output limit) as the ceiling for |Y|. With
  `gmin=1e-12 S`, one reverse-biased junction at 3.63 V can contribute 3.63 pA
  of numerical current. The reported sum also contains MOS and junction leakage.
- **Capacitance.** At each PVT point, excite separate unloaded DUTs at DC biases
  of zero, half supply and full supply. A unit AC voltage at 1 MHz gives
  C = −Im(I(Vpad))/(2πf) with the supply at AC ground. The result covers
  schematic devices, including the pad diodes and MOS capacitances. #250 adds
  the landing and routed metal and grades the 3 pF limit.
- **Digital.** The ring's existing 3.3 V stimuli and limits exercise 2 mA
  VOL/VOH, 10–90% edges into 15 pF, both Schmitt trips and hysteresis. Each
  supply has a separate, tied-rail DUT. The 25–100 kΩ pulls are graded at
  typical, 25 °C and 3.30 V with PAD held at half supply.
- **Statistics.** At nominal supply, take 300 samples per request with seed
  20261027, `vary=both`, the `statistical` MOS section and typical passive
  sections. Sample the trip points, hysteresis, drive levels and maximum
  absolute pad leakage at −40, 25 and 125 °C, and pulls at 25 °C. Repeat each
  kind of measurement with only the global or only the mismatch switch on at
  25 °C. The yield comparison uses the ring campaign's 0.98 target and the
  95% Clopper–Pearson lower bound. Diode process skews are covered by the
  deterministic DC sweeps. See [DR-0010](../../spec/decisions/0010-monte-carlo-global-spread.md).

These are pre-silicon measurements at the six-pad interface's 3.3 V supply range.
