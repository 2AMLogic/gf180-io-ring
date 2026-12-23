#!/usr/bin/env python3
"""Check the klt sim reports of a rail-clamp-routed run and write the record.

    python3 -I collect.py <recorddir> <meta.txt>
    python3 -I collect.py --probe <dir>

Reads the reports named in <recorddir>/requests.list and writes results.tsv (every point) and
record.md. Exits 1 if a request lacks a readable report, one of the 15 corners or a finite value
for a measurement. A row over its budget is a result, not a failed run.

--probe makes the same checks against the one corner of each probe request and prints its
values. It writes nothing.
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

ROWS = [("dvdd_pair", "v_peak", "`DVDD` pad to `DVSS` pad, peak from pad to pad"),
        ("dvdd_pair", "v_cell", "the same pulse, highest peak between the rails inside any cell"),
        ("dvdd_single", "v_peak", "one `DVDD` pad on its own, peak `DVDD`"),
        ("core_single", "v_peak", "one core-supply pad, peak `VDD`")]


def read(rec, stem, problems):
    """corner id -> {measurement: value}, plus the request and report."""
    rep = load(os.path.join(rec, "klt", stem + ".json"))
    req = load(os.path.join(rec, "requests", stem + ".json"))
    if "_unreadable" in rep:
        problems.append(f"{stem}: report unreadable: {rep['_unreadable']}")
        return {}, req, rep
    problems += corners_collect.grid_problems(stem, req["corners"], rep.get("corners") or [])
    out = {}
    for c in rep.get("corners") or []:
        got = {m["name"]: m.get("value") for m in c.get("measurements", [])}
        for m in req["measurements"]:
            if not finite(got.get(m["name"])):
                codes = [d.get("code") for d in c.get("diagnostics", [])]
                problems.append(f"{stem} {c.get('corner_id')}: {m['name']} missing or non-finite {codes}")
        out[c.get("corner_id")] = got
    return out, req, rep


def value(stem, row, got):
    """(value, where) of a table row at one corner."""
    if row != "v_cell":
        return got[row], ""
    cells = {k: v for k, v in got.items() if k.startswith("v_cell_")}
    where = max(cells, key=cells.get)
    return cells[where], where


def main():
    args = sys.argv[1:]
    probe = args[:1] == ["--probe"]
    args = args[1:] if probe else args
    if len(args) != (1 if probe else 2):
        sys.exit(__doc__)
    problems, data = [], {}
    for stem in open(os.path.join(args[0], "requests.list")).read().split():
        data[stem] = read(args[0], stem, problems)
    if problems:
        for p in problems[:40]:
            print("collect: FAIL: " + p, file=sys.stderr)
        sys.exit(1)
    if probe:
        for stem, (got, _, _) in data.items():
            for corner, values in sorted(got.items()):
                print(stem, corner, values)
        return
    rec, meta = args
    nets = json.load(open(os.path.join(rec, "networks.json")))

    with open(os.path.join(rec, "results.tsv"), "w") as f:
        f.write("request\tcorner_id\tmeasurement\tvalue\tunit\n")
        for stem, (got, _, _) in data.items():
            for corner in sorted(got):
                for name, v in got[corner].items():
                    f.write(f"{stem}\t{corner}\t{name}\t{v!r}\tV\n")

    md = ["# Rail clamps with the routed metal included, DR-0002 PVT set", "",
          "Simulated clamp behaviour of the drawn supply pads under the 1.33 A, 10 ns-rise pulse of "
          "`sim/gpio-corners`, with the resistance of the drawn metal between the rails and the clamp "
          "devices. No cell is ESD-rated or qualified. The budgets (6 V for `DVDD`, DR-0003 Amendment 1; "
          "4.0 V for `VDD`, DR-0008) are design assumptions, unchanged here.", "",
          open(meta).read().strip(), "",
          "## Result", "",
          "| Row | Budget | Worst | Corner | Corners over budget |", "|---|---|---|---|---|"]
    detail = []
    for stem, row, label in ROWS:
        if stem not in data:
            continue
        got, req, _ = data[stem]
        limit = next(m["limits"]["max"] for m in req["measurements"] if m["name"].startswith(row))
        points = {c: value(stem, row, g) for c, g in got.items()}
        worst = max(points, key=lambda c: points[c][0])
        over = [c for c in points if points[c][0] > limit]
        v, where = points[worst]
        md.append(f"| {label} | {limit:g} V | {v:.3f} V{f' (`{where}`)' if where else ''} | `{worst}` | "
                  f"{f'**{len(over)} of {len(points)}**' if over else f'0 of {len(points)}'} |")
        detail.append((stem, row, {c: p[0] for c, p in points.items()}, limit))
    md += ["", "`v_cell_*` is `DVDD` minus `DVSS` at one of the four cell edges along the pulse's way: the outer and "
           "inner edge of the `DVDD` pad, then the inner and outer edge of the `DVSS` pad.", "",
           "## Every corner", "",
           "| Corner | " + " | ".join(f"{s} {r}" for s, r, _, _ in detail) + " |",
           "|---|" + "---|" * len(detail)]
    for corner in sorted(detail[0][2]):
        cells = [f"**{p[corner]:.3f}**" if p[corner] > lim else f"{p[corner]:.3f}" for _, _, p, lim in detail]
        md.append(f"| `{corner}` | " + " | ".join(cells) + " |")
    md += ["", "Volts; bold is over budget. Every measurement is in `results.tsv`.", "",
           "## Resistance included", "",
           f"Extracted by `layout/rail_resistance.py` from GDS sha256 `{nets['sha256']}` (`networks.json`), in ohm at 25 C. "
           "`ss` corners use the PDK's high values, `ff` the low ones, the others the typical ones; every resistor follows "
           "the metal temperature coefficient (+33 % at 125 C).", "",
           "| Cell | Rail | Edge to edge, typical / high | Rail to clamp, typical / high |", "|---|---|---|---|"]
    for cell in ("gpio", "dvdd_pad", "dvss_pad", "core_pad"):
        for rail, r in nets["cells"][cell]["rails"].items():
            e, c = r["edge_to_edge_ohm"], r.get("rail_to_clamp_ohm")
            md.append(f"| `{cell}` | `{rail}` | {e['typical']:.3f} / {e['high']:.3f} | "
                      f"{'%.3f / %.3f' % (c['typical'], c['high']) if c else '-'} |")
    md += ["", "## What this does not show", "",
           "- The supply pads have no bond landing, so where the pulse enters is an assumption: the outer edge of the "
           "`DVDD` pad and the outer edge of the `DVSS` pad for the pair, both edges of each rail for the single pads.",
           "- Only the two clamps of the pair are present. The ring's other supply pads would carry part of the pulse.",
           "- Contacts, poly, diffusion and the substrate are not in the networks, and self-heating is not simulated.",
           "- Current density in the metal and the cuts is not evaluated.",
           "- Release after the pulse is not evaluated here.", "",
           "## Requests", "", "| Request | klt status | Job | Runner klt | ngspice |", "|---|---|---|---|---|"]
    for stem, (_, _, rep) in data.items():
        env = rep.get("environment") or {}
        remote = env.get("remote") or {}
        md.append(f"| {stem} | {rep.get('status')} | `{remote.get('job_id')}` | {remote.get('runner_klt_version')} | "
                  f"{env.get('engine_version')} |")
    with open(os.path.join(rec, "record.md"), "w") as f:
        f.write("\n".join(md) + "\n")
    print("\n".join(md[md.index("## Result"):md.index("## Every corner")]))


if __name__ == "__main__":
    main()
