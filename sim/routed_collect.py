"""The report reader of the routed-metal benches (sim/pad-clamp-routed, sim/rail-clamp-routed).

Imported by path: the collectors run as `python3 -I`, which drops the script directory from
sys.path, so each puts `sim/` there before importing this. One reader for both benches, so the
two report checks cannot drift apart: a request's report is unreadable, its corner grid is not
the request's process x temperature grid (`grid_problems`, the rule of `sim/gpio-corners`), or a
requested measurement is missing or non-finite in a corner. The stem (which request to read),
the probe output, the budget reading and the record are each bench's own.
"""
import importlib.util
import os
import sys

SIM = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SIM)
from gpio_common import finite, load  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "corners_collect", os.path.join(SIM, "gpio-corners", "collect.py"))
corners_collect = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(corners_collect)


def read(rec, stem, problems):
    """corner id -> {measurement: value}, plus the request and the report.

    Appends to `problems` every reason the report of `stem` cannot be collected, each naming the
    request; an unreadable report yields no corners.
    """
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
