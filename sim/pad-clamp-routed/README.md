# sim/pad-clamp-routed — the pad clamp diodes with the drawn metal in series

`sim/gpio-corners` `esd_pad` forces the HBM-equivalent current into `PAD` of the `gpio` netlist, whose wires
have no resistance, and reads the drop from `PAD` to the rail. There most of the current leaves through the
other devices on `PAD` (the driver, the pulls), which no metal of the layout feeds. This bench puts the
resistance of the metal in `layout/gf180_io_ring.gds` in series with each clamp diode and forces the whole
current through that one diode, over the 15 DR-0002 process and temperature corners, against the 3 V budget
of `design/README.md`. Pre-silicon simulation only: **no cell here is ESD-rated or qualified.** A row over
its budget is reported as a miss; no limit is relaxed here.

## Run

    sim/pad-clamp-routed/run.sh                   # one request -> `klt sim` batch fleet
    sim/pad-clamp-routed/run.sh --resume RECORD   # finish an interrupted run: submit if it has no report, then collect
    sim/pad-clamp-routed/run.sh --probe           # local, one corner (ss, 125 C), printed only: debug
    sim/pad-clamp-routed/selftest.py              # resume and probe against the committed record; no PDK, no fleet

A run extracts the resistances from the committed stream (`layout/rail_resistance.sh --out`), writes
`records/<UTC stamp>/` (append-only: never edit or delete one) and exits non-zero if the submit fails or a
corner lacks a finite value. There is no local fallback for the grid. `record.md` holds the results,
`networks.json` the resistances and the digest of the stream they came from, `resistance.txt` the
extractor's table.

`origin.txt` holds the time, the repo commit and the PDK pin the request was prepared under, and
`origin.sha256` the digests of it and of the prepared inputs. `--resume` reports that origin, not the time
and commit of the resuming checkout. It leaves a finished record unchanged, and it refuses an unfinished one
whose digests are missing or do not match. `records/20261223T121439Z` was finished before these files existed
and has neither.

`--probe` exits non-zero if klt fails or if the report lacks the `ss`/125 °C corner or a finite value for one
of the six measurements. A drop over the budget does not fail it.

## What runs

One deck, `pad_clamp`, one operating point, six instances:

| Instance | Circuit | Budget |
|---|---|---|
| `up_hbm` | 1.33 A into the middle of the landing, through the metal from the landing to `D_up`, `D_up`, and the metal from its tap ring to both cell edges of `DVDD`; read at the landing | 3 V |
| `dn_hbm` | 1.33 A the other way, from both cell edges of `DVSS` through the tap ring, `D_dn` and the metal to the landing; read at the landing | 3 V |
| `up_1ma`, `dn_1ma` | the same paths at 1 mA, as in `esd_pad` | none |
| `up_ideal`, `dn_ideal` | the diode alone at 1.33 A, no metal | none |

The current, the budget, the corner set and the diode cards (`design/gpio.spice`) are those of
`../gpio-corners`, imported and unchanged. The two resistances per path are the `landing_to_diode_ohm` and
`tap_to_rail_ohm` values `layout/rail_resistance.py` gives for `gpio`, at the PDK's typical, high and low
values. `ss` corners use the high ones, `ff` the low ones, the rest the typical ones, and every resistor follows
the Metal1–4 temperature coefficient, as in `../rail-clamp-routed`.

## Limits

- A DC operating point, not the HBM transient.
- The current enters at the middle 10 × 10 µm of the landing: where a bond wire feeds it is an assumption.
- Only one diode path is in the deck at a time. The other devices on `PAD` and the other clamp diode are not;
  the latter conducts in reverse at these voltages.
- In the extraction the diode's Metal1 and its tap ring are each one node, so the resistances are lower bounds.
- Contacts, diffusion and the substrate are not in the networks. Self-heating, current density and
  electromigration are not evaluated.
- The PDK gives 0 Ω as the low via value; 4.5 Ω, the typical one, is used instead.
