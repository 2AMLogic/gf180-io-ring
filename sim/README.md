# sim

Pinned toolchain and the model smoke bench. Scope: see the repo README.

- `pdk.json`, `toolchain.json` — pinned gf180mcu open_pdks revision/variant and
  ngspice/python floors. The ngspice floor is 42 (what the dispatch workers run).
- `check_env.sh` — verifies the pins; exits non-zero naming the mismatched
  field. Models resolve from the pinned revision, never from `current`.
- `smoke/` — typical-corner, 27 C, single operating point: 3.3 V NMOS,
  thick-oxide (`*_06v0`; this revision has no `*_05v0`) NMOS and two diodes.
- `esd_clamp/` — pad-clamp diode I-V, leakage and capacitance vs area across
  diode process sections and −40/25/125 °C, through `klt sim`; derives the area
  that meets a forward-drop budget at the HBM design-target current. See its README.

- [`gpio-analog/`](gpio-analog/README.md) exercises the standalone `gpio_analog` with
  both supplies tied at 3.3 V ±10%. `python3 -I sim/gpio-analog/run.py` starts its
  batch PVT and statistical campaign from the pinned PDK.

- `gpio-bi_t/` — foundry `gf180mcu_fd_io__bi_t` against the ratified GPIO electrical
  targets across the PVT set (comparison anchor, reference values only); grid goes to
  the batch fleet via `klt sim`. See its README.

- `rail-clamp-routed/` — the rail-clamp pulses of `gpio-corners` repeated with the
  resistance of the drawn metal between the rails and the clamps, extracted from
  `layout/gf180_io_ring.gds`; 15 corners through `klt sim` on the batch fleet. See its
  README.

- `pad-clamp-routed/` — the `esd_pad` forward-drop check of `gpio-corners` repeated with each
  pad clamp diode carrying the whole 1.33 A and the resistance of the metal from the landing
  to the diode and from its tap ring to the rail, extracted from `layout/gf180_io_ring.gds`;
  15 corners through `klt sim` on the batch fleet. See its README.

- `characterization/` — T1 item 8: aggregates the evidence `manifests/gf180-io-ring.json` cites
  for T1 items 5, 6 and 7 into one per-spec-row report (`report.md` plus a `report.json`
  twin): limit and worst value and binding corner, Monte Carlo yield, and the post-layout
  extracted leg with its shift against the schematic leg, with a link to the record behind
  each number; and derives `manifests/evidence/item8.json`, the generic evidence envelope
  the manifest cites for item 8. Runs no simulation (`python3` only); `run.sh --check` fails
  if the committed report, envelope or item-8 pin is stale, and runs on every PR.
  See its README.

## Cold start

    sim/smoke/run.sh                   # exit 0 = all sections loaded and conducting
    sim/smoke/run.sh --bad-model-path  # negative control: must exit non-zero

Each passing run writes `sim/smoke/records/<UTC stamp>/` (netlist, log,
measurements, `record.txt` with PDK revision and ngspice version). Records are
append-only; never edit or delete one. The runner fails on a model/include error
in the log or a missing/zero/non-finite current, not only on the exit code.

ESD clamp sizing: `sim/esd_clamp/run.sh` (grid goes to the batch fleet on a
dispatch worker); `sim/esd_clamp/run.sh --bad-model-path` is its negative control.
