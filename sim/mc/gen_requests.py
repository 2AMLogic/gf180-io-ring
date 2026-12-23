#!/usr/bin/env python3
"""Write the Monte Carlo `klt sim` requests (and their netlists) for the own-design GPIO.

    python3 -I gen_requests.py <outdir> <modeldir> <gpio.spice> [--negative rx|pull]
                                                   [--control global|mismatch] [--no-stat]

One request per (deck, supply mode, temperature): a single process entry with `monte_carlo`
n samples, so each request is a multi-unit job that `klt sim` sends to the batch fleet
(KLT_SIM_BACKEND=batch). Nothing here runs ngspice. The spec limits ride in the request
(`measurements[].limits`), so `klt yield <report>` needs no separate limits file.

Reduced campaign, stated in README.md: the `statistical` MOS section, -40/25/125 C, nominal
DVDD (5.0 V and 3.3 V), core VDD = 3.3 V. The pull rows are nominal-only in the spec, so
they run at 25 C only. The skewed sections ff/ss/fs/sf are not sampled: `statistical` sets
the same MOS parameters as a corner section and cannot be loaded with one (DR-0010).

Variation (DR-0010): `vary: both` re-seeds every sample. The process entry loads the
library's `statistical` section with typical passives. That section draws a global
(die-to-die) shift per sample and sets the MOS parameters from it, scaled by
`sw_stat_global`; the device cards it includes add per-instance mismatch, scaled by
`sw_stat_mismatch`. `.param sw_stat_global=1 sw_stat_mismatch=1` in the netlist (after the
model includes, so it wins over design.ngspice's 0 defaults) turns both on. No skew or sigma
is invented here. (`monte_carlo.mismatch_scale` is not used: the fleet runner predates it,
see README.)

--negative KIND writes the seeded known-bad variant of the nominal campaign (same seed,
same requests, both switches on, deliberately mis-sized cell) for `klt yield-samples
--negative-control`:
  rx    the Schmitt feedback devices st3 are shrunk, collapsing the hysteresis
  pull  the pull-up/pull-down channel lengths are cut to 1/4, so the equivalent R drops
--control KIND writes the five decks at 5 V and 25 C, on the same section, with one switch
on. collect.py reports each control's spread beside the matching nominal row, so the record
shows which switch produced it:
  global    sw_stat_global=1 sw_stat_mismatch=0
  mismatch  sw_stat_global=0 sw_stat_mismatch=1
--no-stat writes ONE request (pull-up, 5 V, 25 C, 10 samples) with sw_stat_global and
sw_stat_mismatch left at the library default 0: every sample is identical, and collect.py
must refuse it (zero variance is not a pass).
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from gpio_common import (DVDD, HYST_MIN, ILOAD, PASSIVES, R_PULL, TEMPS, VOH_DROP_MAX,  # noqa: E402
                         VOL_MAX, VT_MINUS_FRAC_MIN, VT_PLUS_FRAC_MAX, dvdd_nominal,
                         request, vdd_core_nominal, write)

MC_N = 300
MC_SEED = 20261027
# name: (DVDD, load current at the spec VOL/VOH point, hysteresis limit, VOH drop limit).
# Every value is a ratified spec row, defined once in sim/gpio_common.py. The reduced
# campaign (README.md) runs the nominal supply point only, so this selects the nominal
# point of the shared DVDD axis rather than carrying its own number.
MODES = {m: (dvdd_nominal(m), ILOAD[m], HYST_MIN[m], VOH_DROP_MAX[m]) for m in DVDD}
VDD_CORE = vdd_core_nominal()  # scalar: the campaign holds core VDD at its nominal point
TARGET_YIELD = 0.98

# The campaign samples around the typical centre of the MOS models (DR-0010). This replaces
# the `typical` entry of the shared process axis with the library's `statistical` section,
# which draws a global shift per sample and sets the MOS parameters from it. The passive
# sections stay typical, exactly as they are at `typical` in sim/gpio_common.py.
PROCESS = {"name": "statistical",
           "sections": ["statistical"] + [p.format("typical") for p in PASSIVES]}

# The switch controls (README.md "Switch controls"): which statistics switch each keeps on,
# as (sw_stat_global, sw_stat_mismatch). Both run the five decks at one supply mode and
# temperature, which cover every kind of row without the full grid.
CONTROLS = {"global": (1, 0), "mismatch": (0, 1)}
CONTROL_MODE, CONTROL_TEMP = "5v", 25
BOTH = (1, 1)
NONE = (0, 0)

BASE = {"a": "0", "oe": "0", "ie": "0", "pu": "0", "pd": "0"}


def lim(**kw):
    return dict(kw, target_yield=TARGET_YIELD)


def decks(mode):
    dvdd, iload, hyst, vohd = MODES[mode]
    return {
        "xfer": dict(
            doc="input transfer curve, slow PAD ramp up then down (receiver thresholds)",
            temps=TEMPS, pins={"ie": "{vdd}"},
            extra="Vpad pad 0 PWL(0 0 100u {dvdd} 200u 0)",
            analysis={"kind": "tran", "args": "0.1u 200u 0 0.1u"},
            meas=[{"name": "vt_plus", "unit": "V", "limits": lim(max=VT_PLUS_FRAC_MAX * dvdd),
                   "spice": ".meas tran vt_plus FIND v(pad) WHEN v(y)='0.5*vdd' RISE=1"},
                  {"name": "vt_minus", "unit": "V", "limits": lim(min=VT_MINUS_FRAC_MIN * dvdd),
                   "spice": ".meas tran vt_minus FIND v(pad) WHEN v(y)='0.5*vdd' FALL=1"},
                  {"name": "hyst", "unit": "V", "limits": lim(min=hyst),
                   "spice": ".meas tran hyst PARAM='vt_plus-vt_minus'"}]),
        "vol": dict(
            doc="VOL: A=0, OE=1; sink current from DVDD into PAD",
            temps=TEMPS, pins={"oe": "{vdd}"}, extra="Iload dvdd pad DC {iload}",
            analysis={"kind": "op", "args": ""},
            meas=[{"name": "vol", "expr": "v(pad)", "unit": "V", "limits": lim(max=VOL_MAX)}]),
        "voh": dict(
            doc="VOH: A=1, OE=1; source current from PAD to ground",
            temps=TEMPS, pins={"a": "{vdd}", "oe": "{vdd}"}, extra="Iload pad 0 DC {iload}",
            analysis={"kind": "op", "args": ""},
            meas=[{"name": "voh_drop", "expr": "v(dvdd)-v(pad)", "unit": "V",
                   "limits": lim(max=vohd)}]),
        "pullup": dict(
            doc="pull-up equivalent resistance, PAD held at DVDD/2, OE=IE=0, PU=1",
            temps=[25], pins={"pu": "{vdd}"}, extra="Vpad pad 0 DC {0.5*dvdd}",
            analysis={"kind": "op", "args": ""},
            meas=[{"name": "r_pullup", "expr": "0.5*v(dvdd)/abs(i(vpad))", "unit": "ohm",
                   "limits": lim(min=R_PULL[0], max=R_PULL[1])}]),
        "pulldown": dict(
            doc="pull-down equivalent resistance, PAD held at DVDD/2, OE=IE=0, PD=1",
            temps=[25], pins={"pd": "{vdd}"}, extra="Vpad pad 0 DC {0.5*dvdd}",
            analysis={"kind": "op", "args": ""},
            meas=[{"name": "r_pulldown", "expr": "0.5*v(dvdd)/abs(i(vpad))", "unit": "ohm",
                   "limits": lim(min=R_PULL[0], max=R_PULL[1])}]),
    }


def netlist(deck, mode, d, modeldir, sw=BOTH):
    """`sw` is (sw_stat_global, sw_stat_mismatch), set after the model includes."""
    dvdd, iload = MODES[mode][:2]
    pins = dict(BASE, **d["pins"])
    lines = [f"* own-design gpio, deck {deck}, {mode} mode: {d['doc']}",
             "* Generated by sim/mc/gen_requests.py. Core VDD = 3.3 V.",
             f".include {modeldir}/design.ngspice",
             ".include gpio.spice",
             # the fleet runner (klt 0.7.0) does not pin OMP_NUM_THREADS: with several units
             # per instance ngspice 42's OpenMP threads oversubscribe the cores and a transient
             # takes minutes instead of 0.4 s. One thread per unit is the fix.
             ".control", "set num_threads=1", ".endc",
             f".param sw_stat_global={sw[0]} sw_stat_mismatch={sw[1]}",
             f".param dvdd={dvdd} vdd={VDD_CORE} iload={iload}",
             "Vdvdd dvdd 0 {dvdd}", "Vvdd vdd 0 {vdd}", "Vvss vss 0 0", "Vdvss dvss 0 0"]
    for p in ("a", "oe", "ie", "pu", "pd"):
        lines.append(f"V{p} {p} 0 {pins[p]}")
    lines.append(d["extra"])
    lines.append("Xdut a oe ie pu pd y pad dvdd vdd dvss vss gpio")
    return "\n".join(lines) + "\n"


def mis_size(text, kind):
    """The deliberate defect for the negative control."""
    if kind == "rx":
        for name in ("XMN_st3", "XMP_st3"):
            text, n = re.subn(rf"(?m)^({name} .*?\bW=)[0-9.]+u", r"\g<1>0.3u", text)
            assert n == 1, name
    else:
        for name in ("XMP_pu", "XMN_pd"):
            # length / 4, floored at 0.7 um so the thick-oxide bin still resolves (an out-of-bin L fails the whole job)
            text, n = re.subn(rf"(?m)^({name} .*?\bL=)([0-9.]+)u",
                              lambda m: f"{m.group(1)}{max(float(m.group(2)) / 4, 0.7):g}u", text)
            assert n == 1, name
    return text


def main():
    args = sys.argv[1:]
    neg = ctl = None
    nostat = True if "--no-stat" in args else None
    for flag, allowed in (("--negative", ("rx", "pull")), ("--control", tuple(CONTROLS))):
        if flag in args:
            i = args.index(flag)
            kind = args[i + 1] if i + 1 < len(args) else None
            if kind not in allowed:
                sys.exit(__doc__)
            if flag == "--negative":
                neg = kind
            else:
                ctl = kind
            del args[i:i + 2]
    if nostat:
        args.remove("--no-stat")
    if sum(x is not None for x in (neg, ctl, nostat)) > 1 or len(args) != 3:
        sys.exit(__doc__)
    out, modeldir, gpio = args
    os.makedirs(out, exist_ok=True)
    text = open(gpio).read()
    if neg:
        text = mis_size(text, neg)
    open(os.path.join(out, "gpio.spice"), "w").write(text)
    sw = NONE if nostat else CONTROLS.get(ctl, BOTH)

    def wanted(deck, mode, t):
        """Cells this run writes: a flag selects a subset, the default is the whole campaign."""
        if neg == "rx":
            return deck == "xfer"
        if neg == "pull":
            return deck.startswith("pull")
        if nostat:
            return deck == "pullup" and mode == CONTROL_MODE and t == CONTROL_TEMP
        if ctl:
            return mode == CONTROL_MODE and t == CONTROL_TEMP
        return True

    names = []
    for mode in MODES:
        for deck, d in decks(mode).items():
            for t in d["temps"]:
                if not wanted(deck, mode, t):
                    continue
                stem = f"{deck}_{mode}_{'m' if t < 0 else ''}{abs(t)}C"
                req = request(stem + ".sp", modeldir, d["analysis"], d["meas"],
                              {"process": [PROCESS], "temperature_c": [t]})
                req["monte_carlo"] = {"n": 10 if nostat else MC_N, "seed": MC_SEED,
                                      "vary": "both"}
                write(out, stem, netlist(deck, mode, d, modeldir, sw), req)
                names.append(stem)
    print("\n".join(names))


if __name__ == "__main__":
    main()
