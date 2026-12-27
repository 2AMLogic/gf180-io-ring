#!/usr/bin/env python3
"""Exercise run.sh's resume and probe against the committed record, without a fleet or a PDK.

    python3 -I sim/pad-clamp-routed/selftest.py

The sandbox and the resume cases, shared with the other routed-metal bench, are sim/routed_selftest.py.
Pinned here, for this bench's collect.py:

- --probe fails on a failed klt run, and on a report without exactly the ss / 125 C corner and six
  finite values, each failure naming the request. A probe over the 3 V budget passes.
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
    """One over-budget corner passes; anything less than the whole corner fails, naming the request."""
    stem, = box.stems
    corner, other = box.corner(stem), box.corner(stem, "ss/novdd/25C")

    def probe(corners, **kw):
        box.probe({stem: corners}, **kw)

    def values(edit):
        ms = json.loads(json.dumps(corner["measurements"]))
        return [dict(corner, measurements=edit(ms))]

    probe([corner], ok=True, says="3.439")
    probe(None, ok=False, says="klt rc=1", klt_rc=1)
    probe(None, ok=False, says=f"{stem}: report unreadable", klt_rc=0)
    probe([corner], ok=False, says="klt rc=4", klt_rc=4)
    probe([], ok=False, says=f"{stem}: missing corner ss/novdd/125C")
    probe([other], ok=False, says=f"{stem}: missing corner ss/novdd/125C")
    probe([corner, other], ok=False, says=f"{stem}: unexpected corner")
    for i, m in enumerate(corner["measurements"]):
        says = f"{stem} ss/novdd/125C: {m['name']} missing or non-finite"
        probe(values(lambda ms: ms[:i] + ms[i + 1:]), ok=False, says=says)
        probe(values(lambda ms: ms[:i] + [dict(ms[i], value=float("nan"))] + ms[i + 1:]), ok=False, says=says)


if __name__ == "__main__":
    routed_selftest.main(HERE, "20261223T121439Z", probes, links=("rail-clamp-routed",))
