# sim/rail-clamp-routed — the rail-clamp pulses with the drawn metal included

`sim/gpio-corners` drives the rail clamps of the netlists, whose rails have no resistance. This
bench repeats those pulses with the resistance of the metal in `layout/gf180_io_ring.gds`, over the
15 DR-0002 process and temperature corners. Pre-silicon simulation only: **no cell here is
ESD-rated or qualified.** A row over its budget is reported as a miss; no limit is relaxed here.

## Run

    sim/rail-clamp-routed/run.sh                   # three requests -> `klt sim` batch fleet
    sim/rail-clamp-routed/run.sh --resume RECORD   # finish an interrupted run: submit if it has no report, then collect
    sim/rail-clamp-routed/run.sh --probe           # local, one corner (ss, 125 C), printed only: debug
    sim/rail-clamp-routed/selftest.py              # resume and probe against the committed record; no PDK, no fleet

A run extracts the networks from the committed stream (`layout/rail_resistance.sh`), writes
`records/<UTC stamp>/` (append-only: never edit or delete one) and exits non-zero if a submit fails
or a corner lacks a finite value. There is no local fallback for the grid. `record.md` holds the
results; `networks.json` the resistances and the digest of the stream they came from.

`origin.txt` holds the time, the repo commit and the PDK pin the requests were prepared under, and
`origin.sha256` the digests of it and of the prepared inputs. `--resume` reports that origin, not the
time and commit of the resuming checkout, and reads the klt client from each report. It leaves a
finished record unchanged, and it refuses an unfinished one whose digests are missing or do not
match: to change a request, start a new record. Both committed records were finished before these
files existed and have neither.

`--probe` exits non-zero if klt fails for a deck or if a report has other than the `ss`/125 °C corner
or lacks a finite value for a measurement. A row over its budget does not fail it.

## What runs

| Deck | Circuit | Budget |
|---|---|---|
| `dvdd_pair` | a `DVDD` pad, one GPIO cell and a `DVSS` pad, joined by their rails; the pulse enters `DVDD` at the outer edge of the first and leaves `DVSS` at the outer edge of the last | 6 V, from pad to pad and between the rails at each of the four cell edges on the way |
| `dvdd_single` | one `DVDD` pad, both edges of each rail tied | 6 V |
| `core_single` | one core-supply pad, both edges of each rail tied, pulse on `VDD` | 4.0 V |

The pulse (1.33 A, 10 ns rise), the budgets, the convergence options and the corners are imported
from `sim/gpio-corners/gen_requests.py`. The devices are those of `design/<cell>.spice`. Between
them and the cell edges sit the extracted networks of the supply, the ground and the clamp gate
net, with a separate node per clamp row, for the trigger inverter and for each edge.

`ss` corners use the PDK's high metal and via resistance, `ff` the low one, the rest the typical
one. Every resistor follows the Metal1–4 temperature coefficient (3.33e-3 per °C). Metal5's is
3.7e-3, which would add about 3 % to its share at 125 °C.

## Limits

- The supply pads have no bond landing yet, so the entry points of the pulse are assumptions.
- The pair leaves out the ring's other clamps, which would share the current.
- Between the pads only the rails of the GPIO cell are present, not its devices.
- Contacts, poly, diffusion and the substrate are not in the networks. Self-heating, current density
  and electromigration are not evaluated.
- The PDK gives 0 Ω as the low via value; 4.5 Ω, the typical one, is used instead.
