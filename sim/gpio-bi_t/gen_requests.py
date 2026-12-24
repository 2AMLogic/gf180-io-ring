#!/usr/bin/env python3
"""Write the `klt sim` corner requests (and their netlists) for the foundry bi_t bench.

    python3 -I gen_requests.py <outdir> <modeldir> <bi_t.sp> [--probe KIND]

One request per (deck, supply mode, DVDD value): 5 process x 3 T = 15 corners each, so
8 decks x 2 modes x 3 DVDD = 48 requests and 720 PVT points. `klt sim` sends a
multi-corner request to the batch fleet (KLT_SIM_BACKEND=batch); nothing here runs
ngspice. The foundry convention VDD = DVDD is used throughout.

DVDD and the load current are literals in each netlist's `.param` line, not a
`corners.params` axis: the fleet's worker image predates that axis and `klt sim`
refuses its result (params_unsupported_worker), so the supply axis is split over
requests instead. The .meas thresholds are expressions of `dvdd`.

--probe KIND writes ONE single-corner request (typical, 25 C, nominal DVDD) that
carries a deliberate defect, for the negative controls in run.sh. A single corner
is the one thing a dispatch host may run locally. KINDs: bad-include (the netlist
includes a missing file), bad-model-path (models.lib does not exist), bad-load (a
load current of 1e200 A, which has no operating point), bad-measure (the transient
is stopped before the 10-90 % crossings happen, so the .meas cannot be evaluated).
The corner is the typical section bundle of the nominal requests, passives included:
bi_t instantiates cap_nmos_06v0, which only the moscap section defines, so with the
bare `typical` section ngspice stops at `unknown subckt` before any seeded defect
is reached.
What each KIND does on the pinned toolchain is in README.md, "Negative controls".
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from gpio_common import (DVDD, ILOAD, TEMPS, dvdd_nominal, process_axis, request,  # noqa: E402
                         vlabel, write)

# name: (DVDD low/nominal/high, load current at the spec VOL/VOH point). Both are ratified
# spec rows, defined once in sim/gpio_common.py; this bench takes the axis without the
# limits (the foundry cell is a reference, so its measurements carry no `limits`).
MODES = {m: (DVDD[m], ILOAD[m]) for m in DVDD}


# Pin biases are SPICE value strings; core-side pins are referenced to VDD = DVDD.
BASE = {"a": "0", "oe": "{dvdd}", "ie": "0", "pu": "0", "pd": "0", "cs": "0", "sl": "0",
        "pdrv0": "0", "pdrv1": "0"}

DECKS = {
    "vol": dict(
        doc="VOL: A=0, OE=1; sink current from DVDD into PAD",
        pins={}, extra="Iload dvdd pad DC {iload}",
        analysis={"kind": "op", "args": ""},
        meas=[{"name": "vol", "expr": "v(pad)", "unit": "V"}]),
    "voh": dict(
        doc="VOH: A=1, OE=1; source current from PAD to ground",
        pins={"a": "{dvdd}"}, extra="Iload pad 0 DC {iload}",
        analysis={"kind": "op", "args": ""},
        meas=[{"name": "voh", "expr": "v(pad)", "unit": "V"},
              {"name": "voh_drop", "expr": "v(dvdd)-v(pad)", "unit": "V"}]),
    "edges": dict(
        doc="10-90 % rise/fall into 15 pF; PDRV=00, SL=0",
        pins={"a": "PULSE(0 {dvdd} 2n 0.1n 0.1n 40n 80n)"}, extra="Cl pad 0 15p",
        analysis={"kind": "tran", "args": "20p 90n 0 50p"},
        meas=[{"name": "t_rise", "spice": ".meas tran t_rise TRIG v(pad) VAL='0.1*dvdd' "
               "RISE=1 TARG v(pad) VAL='0.9*dvdd' RISE=1", "unit": "s"},
              {"name": "t_fall", "spice": ".meas tran t_fall TRIG v(pad) VAL='0.9*dvdd' "
               "FALL=1 TARG v(pad) VAL='0.1*dvdd' FALL=1", "unit": "s"}]),
    "pullup": dict(
        doc="pull-up equivalent resistance, PAD held at DVDD/2, OE=IE=0, PU=1",
        pins={"oe": "0", "pu": "{dvdd}"}, extra="Vpad pad 0 DC {0.5*dvdd}",
        analysis={"kind": "op", "args": ""},
        meas=[{"name": "r_pullup", "expr": "0.5*v(dvdd)/abs(i(vpad))", "unit": "ohm"}]),
    "pulldown": dict(
        doc="pull-down equivalent resistance, PAD held at DVDD/2, OE=IE=0, PD=1",
        pins={"oe": "0", "pd": "{dvdd}"}, extra="Vpad pad 0 DC {0.5*dvdd}",
        analysis={"kind": "op", "args": ""},
        meas=[{"name": "r_pulldown", "expr": "0.5*v(dvdd)/abs(i(vpad))", "unit": "ohm"}]),
    "cap": dict(
        doc="PAD small-signal capacitance at 1 MHz, input mode, PAD biased at DVDD/2",
        pins={"oe": "0", "ie": "{dvdd}"}, extra="Vpad pad 0 DC {0.5*dvdd} AC 1",
        analysis={"kind": "ac", "args": "lin 1 1meg 1meg"},
        meas=[{"name": "c_pad", "expr": "-imag(i(vpad))/(2*3.14159265358979*1e6)",
               "unit": "F"}]),
}
for _cs in (0, 1):
    DECKS[f"xfer_cs{_cs}"] = dict(
        doc=f"input transfer curve, slow PAD ramp up then down, CS={_cs}",
        pins={"oe": "0", "ie": "{dvdd}", "cs": "{dvdd}" if _cs else "0"},
        extra="Vpad pad 0 PWL(0 0 100u {dvdd} 200u 0)",
        analysis={"kind": "tran", "args": "0.2u 200u 0 0.2u"},
        meas=[{"name": "vt_plus", "spice": ".meas tran vt_plus FIND v(pad) WHEN "
               "v(y)='0.5*dvdd' RISE=1", "unit": "V"},
              {"name": "vt_minus", "spice": ".meas tran vt_minus FIND v(pad) WHEN "
               "v(y)='0.5*dvdd' FALL=1", "unit": "V"},
              {"name": "hyst", "spice": ".meas tran hyst PARAM='vt_plus-vt_minus'",
               "unit": "V"}])


def netlist(deck, mode, d, dvdd, iload, modeldir):
    pins = dict(BASE, **d["pins"])
    lines = [f"* gf180mcu_fd_io__bi_t, deck {deck}, {mode} mode: {d['doc']}",
             "* Generated by gen_requests.py; foundry convention VDD = DVDD.",
             f".include {modeldir}/design.ngspice",
             ".include bi_t.sp",
             f".param dvdd={dvdd} iload={iload}",
             "Vdvdd dvdd 0 {dvdd}", "Vvdd vdd 0 {dvdd}",
             "Vvss vss 0 0", "Vdvss dvss 0 0"]
    for p in ("a", "oe", "ie", "pu", "pd", "cs", "sl", "pdrv0", "pdrv1"):
        lines.append(f"V{p} {p} 0 {pins[p]}")
    lines.append(d["extra"])
    lines.append("Xdut a cs dvdd dvss ie oe pad pd pdrv0 pdrv1 pu sl vdd vss y "
                 "gf180mcu_fd_io__bi_t")
    return "\n".join(lines) + "\n"


PROBES = ("bad-include", "bad-model-path", "bad-load", "bad-measure")


def write_probe(out, modeldir, kind):
    deck = "edges" if kind == "bad-measure" else "vol"
    dvdd, iload = dvdd_nominal("5v"), ILOAD["5v"]
    iload = 1e200 if kind == "bad-load" else iload
    text = netlist(deck, "5v", DECKS[deck], dvdd, iload, modeldir)
    if kind == "bad-include":
        text = text.replace(".include bi_t.sp", ".include does-not-exist.sp")
    libdir = modeldir + ("/missing" if kind == "bad-model-path" else "")
    analysis = dict(DECKS[deck]["analysis"])
    if kind == "bad-measure":
        analysis["args"] = "20p 1n 0 50p"
    write(out, "probe", text, request("probe.sp", libdir, analysis, DECKS[deck]["meas"],
                                      {"process": process_axis()[:1], "temperature_c": [25]},
                                      timeout=120))
    print("probe")


def main():
    args = sys.argv[1:]
    kind = None
    if len(args) == 5 and args[3] == "--probe" and args[4] in PROBES:
        kind, args = args[4], args[:3]
    if len(args) != 3:
        sys.exit(__doc__)
    out, modeldir, bi_t = args
    os.makedirs(out, exist_ok=True)
    shutil.copy(bi_t, os.path.join(out, "bi_t.sp"))
    if kind:
        return write_probe(out, modeldir, kind)
    names = []
    for deck, d in DECKS.items():
        for mode, (dvdds, iload) in MODES.items():
            for dvdd in dvdds:
                stem = f"{deck}_{mode}_{vlabel(dvdd)}"
                write(out, stem, netlist(deck, mode, d, dvdd, iload, modeldir),
                      request(stem + ".sp", modeldir, d["analysis"], d["meas"],
                              {"process": process_axis(), "temperature_c": TEMPS}))
                names.append(stem)
    print("\n".join(names))


if __name__ == "__main__":
    main()
