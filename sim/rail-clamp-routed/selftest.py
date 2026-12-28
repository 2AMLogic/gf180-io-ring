#!/usr/bin/env python3
"""Exercise run.sh's resume and probe against the committed record, without a fleet or a PDK.

    python3 -I sim/rail-clamp-routed/selftest.py

The sandbox and the resume cases, shared with the other routed-metal bench, are sim/routed_selftest.py.
Pinned here, for this bench's collect.py:

- --probe fails when klt fails for any deck, and when a report has other than the ss / 125 C
  corner or lacks a finite value for a measurement, each failure naming the request. A row over
  its budget passes.
"""
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True      # loading the shared module must not leave a cache in the checkout
_spec = importlib.util.spec_from_file_location("routed_selftest", HERE.parent / "routed_selftest.py")
routed_selftest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(routed_selftest)


def probes(box):
    """One over-budget corner passes; anything less than the whole corner of every deck fails."""
    stems = box.stems
    corner = {s: box.corner(s) for s in stems}
    other = {s: box.corner(s, "ss/novdd/25C") for s in stems}
    good = {s: [corner[s]] for s in stems}

    def edited(stem, change):
        ms = json.loads(json.dumps(corner[stem]["measurements"]))
        return dict(corner[stem], measurements=change(ms))

    box.probe(good, ok=True, says="ss/novdd/125C")
    box.probe({**good, stems[0]: [edited(stems[0], lambda ms: [dict(m, value=9.5) if m["name"] == "v_peak" else m
                                                            for m in ms])]}, ok=True, says="'v_peak': 9.5")
    box.probe({s: None for s in stems}, ok=False, says="klt rc=1", klt_rc=1)
    box.probe({s: None for s in stems}, ok=False, says=f"{stems[0]}: report unreadable", klt_rc=0)
    box.probe(good, ok=False, says="klt rc=4", klt_rc=4)
    box.probe(good, ok=False, says=f"{stems[1]}: klt rc=1", refuse=(stems[1],))
    box.probe({**good, stems[2]: []}, ok=False, says=f"{stems[2]}: missing corner ss/novdd/125C")
    box.probe({**good, stems[0]: [other[stems[0]]]}, ok=False, says=f"{stems[0]}: missing corner ss/novdd/125C")
    box.probe({**good, stems[1]: [corner[stems[1]], other[stems[1]]]}, ok=False, says=f"{stems[1]}: unexpected corner")
    ms = corner[stems[0]]["measurements"]
    for i, m in enumerate(ms):
        says = f"{stems[0]} ss/novdd/125C: {m['name']} missing or non-finite"
        for broken in (ms[:i] + ms[i + 1:], ms[:i] + [dict(m, value=float("nan"))] + ms[i + 1:]):
            box.probe({**good, stems[0]: [dict(corner[stems[0]], measurements=broken)]}, ok=False, says=says)


if __name__ == "__main__":
    routed_selftest.main(HERE, "20261223T101014Z", probes)
