#!/usr/bin/env python3
"""Check the klt sim report of a pad-clamp-routed run and write the record.

    python3 -I collect.py <recorddir> <meta.txt>
    python3 -I collect.py --probe <dir>

Reads the report named in <recorddir>/requests.list and writes results.tsv (every point) and
record.md. Exits 1 if the request lacks a readable report, one of the 15 corners or a finite value
for a measurement. A row over its budget is a result, not a failed run.

--probe makes the same checks against the one corner of a probe request and prints its values.
It writes nothing.
"""
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
sys.path.insert(0, SIM)
from gpio_common import finite, load  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "corners_collect", os.path.join(SIM, "gpio-corners", "collect.py"))
corners_collect = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(corners_collect)

STEM = "pad_clamp"
# measurement -> (row label, whether it carries the budget)
ROWS = [("vf_up_hbm", "landing to `DVDD` through `D_up`, 1.33 A", True),
        ("vf_dn_hbm", "`DVSS` to the landing through `D_dn`, 1.33 A", True),
        ("vf_up_ideal", "`D_up` alone at 1.33 A, no metal", False),
        ("vf_dn_ideal", "`D_dn` alone at 1.33 A, no metal", False),
        ("vf_up_1ma", "landing to `DVDD` through `D_up`, 1 mA", False),
        ("vf_dn_1ma", "`DVSS` to the landing through `D_dn`, 1 mA", False)]


def read(rec, problems):
    """corner id -> {measurement: value}, plus the request and the report."""
    rep = load(os.path.join(rec, "klt", STEM + ".json"))
    req = load(os.path.join(rec, "requests", STEM + ".json"))
    if "_unreadable" in rep:
        problems.append(f"{STEM}: report unreadable: {rep['_unreadable']}")
        return {}, req, rep
    problems += corners_collect.grid_problems(STEM, req["corners"], rep.get("corners") or [])
    out = {}
    for c in rep.get("corners") or []:
        got = {m["name"]: m.get("value") for m in c.get("measurements", [])}
        for m in req["measurements"]:
            if not finite(got.get(m["name"])):
                codes = [d.get("code") for d in c.get("diagnostics", [])]
                problems.append(f"{STEM} {c.get('corner_id')}: {m['name']} missing or non-finite {codes}")
        out[c.get("corner_id")] = got
    return out, req, rep


def table(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + \
           ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    probe = sys.argv[1] == "--probe"
    rec, meta = (sys.argv[2], None) if probe else sys.argv[1:]
    problems = []
    got, req, rep = read(rec, problems)
    if problems:
        for p in problems[:40]:
            print("collect: FAIL: " + p, file=sys.stderr)
        sys.exit(1)
    if probe:
        for corner, values in got.items():
            print(STEM, corner, values)
        return
    nets = json.load(open(os.path.join(rec, "networks.json")))
    clamp = nets["cells"]["gpio"]["pad_clamp"]
    limits = {m["name"]: m["limits"]["max"] for m in req["measurements"] if m.get("limits")}

    with open(os.path.join(rec, "results.tsv"), "w") as f:
        f.write("request\tcorner_id\tmeasurement\tvalue\tunit\n")
        for corner in sorted(got):
            for name, v in got[corner].items():
                f.write(f"{STEM}\t{corner}\t{name}\t{v!r}\tV\n")

    md = ["# GPIO pad clamps with the drawn metal included, DR-0002 PVT set", "",
          "Simulated forward drop of the two pad clamp diodes of `gpio` under the 1.33 A current of "
          "`sim/gpio-corners` `esd_pad` (2 kV / 1.5 kohm, `design/README.md` \"Pad clamp diode sizing\"), "
          "with the whole current in one diode and the resistance of the metal in `layout/gf180_io_ring.gds` "
          "between the landing and the diode and between the diode's tap ring and its rail. No cell is "
          "ESD-rated or qualified. The 3 V budget is a design assumption, unchanged here.", "",
          open(meta).read().strip(), "",
          "## Result", ""]
    rows, detail = [], []
    for name, label, budget in ROWS:
        points = {c: got[c][name] for c in got}
        worst = max(points, key=points.get)
        over = [c for c in points if points[c] > limits.get(name, 1e9)] if budget else []
        bold = "**%s**"
        rows.append((label, f"{limits[name]:g} V" if budget else "-",
                     (bold % f"{points[worst]:.3f} V") if over else f"{points[worst]:.3f} V", f"`{worst}`",
                     (bold % f"{len(over)} of {len(points)}") if over else (f"0 of {len(points)}" if budget else "-")))
        detail.append((name, label, points))
    md += table(["Row", "Budget", "Worst", "Corner", "Corners over budget"], rows)
    md += ["", "The two rows with a budget repeat `esd_pad`'s `vf_up_hbm` and `vf_dn_hbm` with the drawn metal "
           "in series and none of the other devices of the cell. The rows without one show what is metal: "
           "the diode alone at the same current, and the path at 1 mA, where the metal adds nothing.", "",
           "## Every corner", ""]
    md += table(["Corner"] + [label for _, label, _ in detail],
                [[f"`{c}`"] + [bold % ("%.3f" % p[c]) if p[c] > limits.get(n, 1e9) else "%.3f" % p[c]
                               for n, _, p in detail] for c in sorted(got)])
    md += ["", "Volts; bold is over budget. Every measurement is in `results.tsv`.", "",
           "## Resistance included", "",
           f"Extracted by `layout/rail_resistance.py` from GDS sha256 `{nets['sha256']}` (`networks.json`), in ohm at 25 C. "
           "`ss` corners use the PDK's high values, `ff` the low ones, the others the typical ones; every resistor follows "
           "the metal temperature coefficient (+33 % at 125 C). The diode's Metal1 and its tap ring are each one node, "
           "so these are lower bounds of what the drawn metal gives.", ""]
    md += table(["Diode path", "Landing to diode, typical / high / low", "Tap ring to rail, typical / high / low"],
                [(f"`{rail}`", " / ".join(f"{clamp[rail]['landing_to_diode_ohm'][s]:.3f}" for s in ("typical", "high", "low")),
                  " / ".join(f"{clamp[rail]['tap_to_rail_ohm'][s]:.3f}" for s in ("typical", "high", "low")))
                 for rail in ("DVSS", "DVDD")])
    md += ["", "## What this does not show", "",
           "- The current is a DC operating point, not the HBM pulse: nothing here says how the drop develops in time.",
           "- The current enters at the middle 10 x 10 um of the landing. Where a bond wire feeds it is an assumption.",
           "- All of the current is in one diode. The other devices on `PAD` (the driver, the pulls) and the other "
           "clamp diode, which conducts in reverse at these voltages, are not in the deck; with ideal wiring they "
           "carry most of the current in `esd_pad`.",
           "- Contacts, diffusion and the substrate are not in the networks, and self-heating is not simulated.",
           "- Current density in the metal and the cuts is not evaluated.",
           "- The PDK gives 0 ohm as the low via value; 4.5 ohm, the typical one, is used instead.", "",
           "## Requests", "", "| Request | klt status | Job | Runner klt | ngspice |", "|---|---|---|---|---|"]
    env = rep.get("environment") or {}
    remote = env.get("remote") or {}
    md.append(f"| {STEM} | {rep.get('status')} | `{remote.get('job_id')}` | {remote.get('runner_klt_version')} | "
              f"{env.get('engine_version')} |")
    with open(os.path.join(rec, "record.md"), "w") as f:
        f.write("\n".join(md) + "\n")
    print("\n".join(md[md.index("## Result"):md.index("## Every corner")]))


if __name__ == "__main__":
    main()
