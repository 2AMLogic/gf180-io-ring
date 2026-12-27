#!/usr/bin/env python3
"""Write the `klt sim` corner requests (and their netlists) for the GPIO cell's spec rows.

    python3 -I gen_requests.py <outdir> <modeldir> <design-dir> [--probe]

The device under test is `design/gpio.spice` (subckt `gpio`), the cell drawn in issue #14.
One request per (deck, supply mode): 5 process x 3 T = 15 corners each. The supply axes
(`DVDD` nominal -10 % / nominal / +10 %, crossed with core `VDD` 2.97 / 3.3 / 3.63 V, as
DR-0002 requires for anything through the level shifter) are NOT a `corners.params` axis:
the nine (DVDD, VDD) pairs are nine independent DUT instances in one netlist, each with its
own supplies and bias sources, and a measurement per instance (`<name>_d<i>v<j>`; i, j = 0, 1,
2 for low / nominal / high). That makes every request valid for any `klt sim` client, whereas
`corners.params` is dropped silently by some of them and refused by the fleet runner.

The spec limit of each row is the measurement's own `limits`, so the request's rollup
status is the pass/fail of the row over the whole grid. Rows that the spec states at the
nominal point only (pull resistance) are separate single-corner `*_nominal` requests.

Nothing here runs ngspice. With `KLT_SIM_BACKEND=batch` a multi-corner request goes to the
Spot fleet.

--probe writes ONE single-corner request per deck (typical, 25 C, all nine supply pairs) for
the local debug probe in run.sh --probe; a single corner is the one thing a dispatch host
may run locally.
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(1, os.path.dirname(os.path.realpath(__file__)))
import cross_domain  # noqa: E402
from gpio_common import (C_PAD_MAX, DVDD, EDGE_MAX, HYST_MIN, ILOAD, R_PULL, TEMPS,  # noqa: E402
                         VDD_CORE, VOH_DROP_MAX, VOL_MAX, VT_MINUS_FRAC_MIN,
                         VT_PLUS_FRAC_MAX, process_axis, request, write)

# mode -> DVDD (low, nominal, high), load current at the spec VOL/VOH point, VOH drop limit,
# rise/fall limit, hysteresis limit. Every value is a ratified spec row, defined once in
# sim/gpio_common.py; this only selects the shape this bench needs.
MODES = {m: dict(dvdd=DVDD[m], iload=ILOAD[m], voh_drop=VOH_DROP_MAX[m], edge=EDGE_MAX[m],
                 hyst=HYST_MIN[m]) for m in DVDD}
PINS = ("a", "oe", "ie", "pu", "pd")
# ESD stress assumptions (design/README.md, "Pad clamp diode sizing"): HBM 2 kV / 1.5 kohm,
# and a forward-drop budget of half the 6.0 V device class. Not spec rows.
I_HBM = 1.33
VF_BUDGET = 3.0
V_RAIL_BUDGET = 6.0
# Core VDD-VSS clamp budget (DR-0008): the DVDD headroom ratio (6.0 V budget over 5.0 V
# nominal) applied to the 3.3 V nominal, rounded. An assumption, not a spec row.
V_CORE_BUDGET = 4.0
# esd_rail_release bench assumptions (declared, not spec rows): the powered rail's series
# resistance, the window length, and where in it release is read. DR-0003 decision item 1 puts
# the trigger RC at "of the order of 0.5 us, not a result", so the window is about ten of those.
R_RAIL_SERIES = 50
T_REL_STOP = "5u"
T_REL_MEAS = "4.5u"
# The same assumptions for esd_core_rail_release (the deck's docstring justifies them).
R_CORE_SERIES = 50
T_CORE_REL_STOP = "5u"
T_CORE_REL_MEAS = "4.5u"
# The .options card of each unpowered rail deck, named once: sim/rail-clamp-routed repeats that
# deck with the routed metal and takes its card from here.
# esd_rail's convergence aid: without it some corners (fs/125 C, ss/-40 C, ff/125 C) abort with
# "timestep too small" in the trigger moscap.
ESD_RAIL_OPTIONS = ".options itl4=1000 gmin=1e-9 reltol=0.01 abstol=1e-10 rshunt=1e12"
# esd_core_rail's: the fleet's ngspice aborted fs/125 C (gmin=1e-9), then sf/125 C (gmin=1e-8),
# with "timestep too small" in the trigger moscap; both attempts are kept under the record's
# superseded/. gmin=1e-8 with cshunt=1e-14 (10 fF per node, against pF-scale devices) converged both.
ESD_CORE_RAIL_OPTIONS = ".options itl4=1000 gmin=1e-8 reltol=0.01 abstol=1e-9 rshunt=1e12 cshunt=1e-14"


def lim(lo=None, hi=None):
    out = {}
    if lo is not None:
        out["min"] = lo
    if hi is not None:
        out["max"] = hi
    return out


def mexpr(name, expr, unit, limits=None):
    m = {"name": name, "expr": expr, "unit": unit}
    if limits:
        m["limits"] = limits
    return m


def mspice(name, card, unit, limits=None):
    m = {"name": name, "spice": card, "unit": unit}
    if limits:
        m["limits"] = limits
    return m


# Each deck builder returns (pins, extra lines, measurements) for one DUT instance with
# suffix k, supplies dvdd/vdd (literals) and the mode's constants.
def d_vol(k, dvdd, vdd, M):
    return ({"oe": vdd}, [f"Iload{k} dvdd{k} pad{k} DC {M['iload']}"],
            [mexpr(f"vol{k}", f"v(pad{k})", "V", lim(hi=VOL_MAX))])


def d_voh(k, dvdd, vdd, M):
    return ({"a": vdd, "oe": vdd}, [f"Iload{k} pad{k} 0 DC {M['iload']}"],
            [mexpr(f"voh{k}", f"v(pad{k})", "V"),
             mexpr(f"voh_drop{k}", f"v(dvdd{k})-v(pad{k})", "V", lim(hi=M["voh_drop"]))])


def d_edges(k, dvdd, vdd, M):
    lo, hi = round(0.1 * dvdd, 6), round(0.9 * dvdd, 6)
    return ({"a": f"PULSE(0 {vdd} 2n 0.1n 0.1n 40n 80n)", "oe": vdd}, [f"Cl{k} pad{k} 0 15p"],
            [mspice(f"t_rise{k}", f".meas tran t_rise{k} TRIG v(pad{k}) VAL={lo} RISE=1 "
                    f"TARG v(pad{k}) VAL={hi} RISE=1", "s", lim(hi=M["edge"])),
             mspice(f"t_fall{k}", f".meas tran t_fall{k} TRIG v(pad{k}) VAL={hi} FALL=1 "
                    f"TARG v(pad{k}) VAL={lo} FALL=1", "s", lim(hi=M["edge"]))])


def d_xfer(k, dvdd, vdd, M):
    mid = round(0.5 * vdd, 6)
    return ({"ie": vdd}, [f"Vpad{k} pad{k} 0 PWL(0 0 100u {dvdd} 200u 0)"],
            [mspice(f"vt_plus{k}", f".meas tran vt_plus{k} FIND v(pad{k}) WHEN v(y{k})={mid} RISE=1",
                    "V", lim(hi=round(VT_PLUS_FRAC_MAX * dvdd, 6))),
             mspice(f"vt_minus{k}", f".meas tran vt_minus{k} FIND v(pad{k}) WHEN v(y{k})={mid} FALL=1",
                    "V", lim(lo=round(VT_MINUS_FRAC_MIN * dvdd, 6))),
             mspice(f"hyst{k}", f".meas tran hyst{k} PARAM='vt_plus{k}-vt_minus{k}'", "V",
                    lim(lo=M["hyst"]))])


def d_pullup(k, dvdd, vdd, M):
    return ({"pu": vdd}, [f"Vpad{k} pad{k} 0 DC {round(dvdd / 2, 6)}"],
            [mexpr(f"r_pullup{k}", f"0.5*v(dvdd{k})/abs(i(vpad{k}))", "ohm")])


def d_pulldown(k, dvdd, vdd, M):
    return ({"pd": vdd}, [f"Vpad{k} pad{k} 0 DC {round(dvdd / 2, 6)}"],
            [mexpr(f"r_pulldown{k}", f"0.5*v(dvdd{k})/abs(i(vpad{k}))", "ohm")])


def d_cap(k, dvdd, vdd, M):
    return ({"ie": vdd}, [f"Vpad{k} pad{k} 0 DC {round(dvdd / 2, 6)} AC 1"],
            [mexpr(f"c_pad{k}", f"-imag(i(vpad{k}))/(2*3.14159265358979*1e6)", "F", lim(hi=C_PAD_MAX))])


DECKS = {
    "vol": (d_vol, "VOL: A=0, OE=1; sink current from DVDD into PAD",
            {"kind": "op", "args": ""}),
    "voh": (d_voh, "VOH: A=1, OE=1; source current from PAD to ground",
            {"kind": "op", "args": ""}),
    "edges": (d_edges, "10-90 % rise/fall into 15 pF, OE=1, A pulsed",
              {"kind": "tran", "args": "20p 90n 0 50p"}),
    "xfer": (d_xfer, "input transfer curve: slow PAD ramp up then down, OE=0, IE=1",
             {"kind": "tran", "args": "0.2u 200u 0 0.2u"}),
    "pullup": (d_pullup, "pull-up equivalent R, PAD held at DVDD/2, OE=IE=0, PU=1",
               {"kind": "op", "args": ""}),
    "pulldown": (d_pulldown, "pull-down equivalent R, PAD held at DVDD/2, OE=IE=0, PD=1",
                 {"kind": "op", "args": ""}),
    "cap": (d_cap, "PAD small-signal capacitance at 1 MHz, input mode, PAD at DVDD/2",
            {"kind": "ac", "args": "lin 1 1meg 1meg"}),
}


def instance(k, dvdd, vdd, pins, extra, sub="gpio"):
    lines = [f"Vdvdd{k} dvdd{k} 0 {dvdd}", f"Vvdd{k} vdd{k} 0 {vdd}"]
    for p in PINS:
        lines.append(f"V{p}{k} {p}{k} 0 {pins.get(p, 0)}")
    lines += extra
    lines.append(f"Xdut{k} a{k} oe{k} ie{k} pu{k} pd{k} y{k} pad{k} dvdd{k} vdd{k} 0 0 {sub}")
    return lines


def header(deck, mode, doc, modeldir, extra_includes=("gpio.spice",), grid=False):
    return [f"* GPIO cell (design/gpio.spice), deck {deck}, {mode} mode: {doc}",
            "* Generated by gen_requests.py." + (" Nine independent instances, one per (DVDD, VDD) pair." if grid else ""),
            f".include {modeldir}/design.ngspice"] + [f".include {i}" for i in extra_includes]


def grid_corners():
    return {"process": process_axis(), "temperature_c": TEMPS}


def nominal_corners():
    return {"process": [process_axis()[0]], "temperature_c": [25]}


def build_deck(deck, mode, modeldir, only_nominal=False):
    fn, doc, analysis = DECKS[deck]
    M = MODES[mode]
    lines = header(deck, mode, doc, modeldir, grid=not only_nominal)
    meas = []
    for i, dvdd in enumerate(M["dvdd"]):
        for j, vdd in enumerate(VDD_CORE):
            if only_nominal and not (i == 1 and j == 1):
                continue
            k = f"_d{i}v{j}"
            pins, extra, ms = fn(k, dvdd, vdd, M)
            lines += instance(k, dvdd, vdd, pins, extra)
            meas += ms
    return "\n".join(lines) + "\n", analysis, meas


def esd_pad_netlist(modeldir):
    """The cell unpowered (every rail at 0 V); a current source forces the HBM-equivalent
    current (and 1 mA) into PAD (towards DVDD through the pull-up clamp diode) and out of
    PAD (from DVSS through the pull-down clamp diode)."""
    lines = header("esd_pad", "-", "pad clamp diodes in the cell, forced current", modeldir)
    meas = []
    for tag, sign, amp, limit in (("up_hbm", 1, I_HBM, VF_BUDGET), ("dn_hbm", -1, I_HBM, VF_BUDGET),
                                  ("up_1ma", 1, 1e-3, None), ("dn_1ma", -1, 1e-3, None)):
        k = f"_{tag}"
        src = f"Iforce{k} 0 pad{k} DC {amp}" if sign > 0 else f"Iforce{k} pad{k} 0 DC {amp}"
        lines += instance(k, 0, 0, {}, [src])
        expr = f"v(pad{k})" if sign > 0 else f"-v(pad{k})"
        meas.append(mexpr(f"vf_{tag}", expr, "V", lim(hi=limit) if limit else None))
    return "\n".join(lines) + "\n", {"kind": "op", "args": ""}, meas


def esd_rail_netlist(modeldir):
    """DVDD pad cell (RC-triggered clamp, DR-0003) unpowered; a 10 ns-rise current pulse
    into DVDD with DVSS, VDD, VSS grounded."""
    lines = header("esd_rail", "-", "DVDD-DVSS rail clamp, ESD-like current pulse", modeldir,
                   ("dvdd_pad.spice",))
    # The 1 Meg leak (6 uA at 6 V, against 1.33 A) is what converged ss/125 C and sf/125 C with the
    # 4800 um clamp; at 1 G they erred at 0.5 ns.
    lines += [ESD_RAIL_OPTIONS, "Rleak dvdd 0 1Meg",
              f"Ipulse 0 dvdd PULSE(0 {I_HBM} 1n 10n 10n 100n 1)",
              "Xrail dvdd 0 0 0 dvdd_pad"]
    meas = [mspice("v_peak", ".meas tran v_peak MAX v(dvdd)", "V", lim(hi=V_RAIL_BUDGET)),
            mspice("v_end", ".meas tran v_end FIND v(dvdd) AT=110n", "V")]
    return "\n".join(lines) + "\n", {"kind": "tran", "args": "0.1n 130n 0 0.2n"}, meas


def esd_core_rail_netlist(modeldir):
    """Core-supply pad cell (RC-triggered 3.3 V clamp, DR-0003) unpowered; the same 10 ns-rise
    current pulse as esd_rail into VDD with DVDD, DVSS, VSS grounded."""
    lines = header("esd_core_rail", "-", "VDD-VSS core rail clamp, ESD-like current pulse", modeldir,
                   ("core_pad.spice",))
    # Same convergence aid as esd_rail (DR-0003 Amendment 1, item 4): a 1 Meg leak at VDD.
    lines += [ESD_CORE_RAIL_OPTIONS, "Rleak vdd 0 1Meg",
              f"Ipulse 0 vdd PULSE(0 {I_HBM} 1n 10n 10n 100n 1)",
              "Xcore 0 vdd 0 0 core_pad"]
    meas = [mspice("v_peak", ".meas tran v_peak MAX v(vdd)", "V", lim(hi=V_CORE_BUDGET)),
            mspice("v_end", ".meas tran v_end FIND v(vdd) AT=110n", "V")]
    return "\n".join(lines) + "\n", {"kind": "tran", "args": "0.1n 130n 0 0.2n"}, meas


def esd_rail_release_netlist(modeldir):
    """DVDD pad cell with the rail POWERED at its nominal 5 V through a series resistance, the
    same 1.33 A / 10 ns-rise pulse injected, and a window running several trigger RC time
    constants past the pulse, so the clamp's release is measurable at all. DR-0003 Amendment 1
    item 3 records release after the pulse and absence of latching as "Not evaluated" precisely
    because the `esd_rail` deck is unpowered and ends at 130 ns, inside the plateau.

    This is NOT a second opinion on `esd_rail`'s peak. The two decks start from different
    quiescent states and are different questions: `esd_rail` is the unpowered HBM-like case,
    this is an ESD-like transient arriving on a rail that is already up.

    Bench assumptions, declared here and repeated in the record; neither is a spec row and
    neither is derived from the spec, which gives no release criterion:

    - `R_RAIL_SERIES` ohm from the supply to `DVDD`. Measured on the host probe (typical, 25 C),
      the choice is not load-bearing: over 20 / 50 / 100 ohm the peak moves 8.640 / 8.660 /
      8.666 V, a 0.3 % span, because the clamp and not the supply carries the pulse at every
      value. 50 ohm is the pick because the supply then diverts 73 mA of the 1.33 A (5.5 %,
      against 182 mA / 13.7 % at 20 ohm), while 100 ohm raises an ngspice `nonconvergence`
      warning ("Dynamic gmin stepping failed") at the operating point that 20 and 50 ohm do not.
      Quiescent drop is 275 nA x 50 ohm = 14 uV, so recovered `DVDD` is the supply to 5 figures
      and the recovery tolerance is not set by this resistance.
    - the window, `T_REL_STOP`, about ten times the "order of 0.5 us" trigger RC design intent of
      DR-0003 decision item 1, read at `T_REL_MEAS`. On the host probe the gate is already back
      to 4.7 uV at 1 us, so 4.5 us is ample at typical; a slow corner that has NOT released by
      then is the result for that corner, not a failure of the bench.

    `Vsense` is a 0 V sense source so the supply branch current has an unambiguous sign:
    `i(vsense)` is positive when the supply delivers current into `DVDD`. It is the whole rail's
    current (clamp plus trigger), not the clamp FET's drain current, which would need `@m.`
    device syntax two subckts deep.

    No measurement carries `limits`. The three release measurements have no criterion in
    `spec/io-ring.md` to carry one; `collect.py` instead assesses each corner against three declared
    bench assumptions (its `REL_*`), which are not limits and not spec rows. The two peak
    measurements are reported because a record that showed only a clean release would be misleading
    evidence, and the 6 V budget that `esd_rail` carries is an assumption about the UNPOWERED deck,
    so applying it here would be inventing a limit. Both are open questions for a decision record
    (see collect.py's record text).
    """
    dvdd = MODES["5v"]["dvdd"][1]
    lines = header("esd_rail_release", "-",
                   "DVDD-DVSS rail clamp release: powered rail, same pulse, long window",
                   modeldir, ("dvdd_pad.spice",))
    # The same option set as esd_rail (DR-0003 Amendment 1 item 4). esd_rail's `Rleak` is not
    # repeated: the series resistance already gives `dvdd` a DC path to a source, and the host
    # probe needs no convergence aid at 50 ohm. If a fleet corner misbehaves, `Rleak` is the
    # knob to reach for first.
    lines += [".options itl4=1000 gmin=1e-9 reltol=0.01 abstol=1e-10 rshunt=1e12",
              f"Vsup vsup 0 {dvdd}",
              f"Rsup vsup vsense {R_RAIL_SERIES}",
              "Vsense vsense dvdd 0",
              f"Ipulse 0 dvdd PULSE(0 {I_HBM} 1n 10n 10n 100n 1)",
              "Xrail dvdd 0 0 0 dvdd_pad"]
    meas = [mspice("v_gate_rel", f".meas tran v_gate_rel FIND v(xrail.gio) AT={T_REL_MEAS}", "V"),
            mspice("v_dvdd_rel", f".meas tran v_dvdd_rel FIND v(dvdd) AT={T_REL_MEAS}", "V"),
            mspice("i_rail_rel", f".meas tran i_rail_rel FIND i(vsense) AT={T_REL_MEAS}", "A"),
            mspice("v_peak_pwr", ".meas tran v_peak_pwr MAX v(dvdd)", "V"),
            mspice("v_gate_pk_pwr", ".meas tran v_gate_pk_pwr MAX v(xrail.gio)", "V")]
    return ("\n".join(lines) + "\n",
            {"kind": "tran", "args": f"1n {T_REL_STOP} 0 1n"}, meas)


def esd_core_rail_release_netlist(modeldir):
    """Core-supply pad cell with `VDD` POWERED at 3.3 V through a series resistance, the same
    1.33 A / 10 ns-rise pulse as `esd_core_rail`, and a window several trigger RC time constants
    long: the core clamp's counterpart of `esd_rail_release` (DR-0003 Amendment 3 item 5 recorded
    core release as Not evaluated because no deck powered the core rail). It is not a second
    opinion on `esd_core_rail`'s unpowered peak.

    `DVDD` is tied to 0, as in `esd_core_rail`: no device of `core_pad.spice` connects to it (the
    port only continues the ring rail through the cell), so there is nothing to power.

    Bench assumptions, declared here and repeated in the record; neither is a spec row:

    - `R_CORE_SERIES` ohm from the 3.3 V supply to `VDD`. On the host probe (typical, 25 C), over
      20 / 50 / 100 ohm the peak moves 7.836 / 7.896 / 7.915 V, a 1.0 % span, so the choice is not
      load-bearing: the clamp and not the supply carries the pulse at every value. 50 ohm is the
      `DVDD` deck's value; at the peak the supply then takes 92 mA of the 1.33 A (7 %, against
      227 mA / 17 % at 20 ohm), and a clamp held on could draw at most 3.3 V / 50 ohm = 66 mA.
      The quiescent drop is under 1 uA x 50 ohm = 50 uV, so it does not set the recovery tolerance.
    - the window, `T_CORE_REL_STOP`, about ten times the "order of 0.5 us" trigger RC design intent
      of DR-0003 (the core trigger is "the same topology"), read at `T_CORE_REL_MEAS`. On the host
      probe the gate is within 1 uV of 0 V at 1 us, so 4.5 us is ample at typical; a slow corner that has NOT
      released by then is the result for that corner, not a failure of the bench.

    `Vsense`, the absence of `limits` and the report-only peaks are as in
    `esd_rail_release_netlist`. The 4.0 V budget of `esd_core_rail` is for the UNPOWERED deck and
    is not applied here (DR-0006).
    """
    vdd = VDD_CORE[1]
    lines = header("esd_core_rail_release", "-",
                   "VDD-VSS core rail clamp release: powered rail, same pulse, long window",
                   modeldir, ("core_pad.spice",))
    # esd_rail_release's option set; esd_core_rail's `Rleak` is not repeated, since the series
    # resistance already gives `vdd` a DC path to a source. gmin stays at 1e-9, not
    # esd_core_rail's 1e-8, so that the convergence aid adds less to the measured rail current.
    lines += [".options itl4=1000 gmin=1e-9 reltol=0.01 abstol=1e-10 rshunt=1e12",
              f"Vsup vsup 0 {vdd}",
              f"Rsup vsup vsense {R_CORE_SERIES}",
              "Vsense vsense vdd 0",
              f"Ipulse 0 vdd PULSE(0 {I_HBM} 1n 10n 10n 100n 1)",
              "Xcore 0 vdd 0 0 core_pad"]
    meas = [mspice("v_gate_rel", f".meas tran v_gate_rel FIND v(xcore.gco) AT={T_CORE_REL_MEAS}", "V"),
            mspice("v_vdd_rel", f".meas tran v_vdd_rel FIND v(vdd) AT={T_CORE_REL_MEAS}", "V"),
            mspice("i_rail_rel", f".meas tran i_rail_rel FIND i(vsense) AT={T_CORE_REL_MEAS}", "A"),
            mspice("v_peak_pwr", ".meas tran v_peak_pwr MAX v(vdd)", "V"),
            mspice("v_gate_pk_pwr", ".meas tran v_gate_pk_pwr MAX v(xcore.gco)", "V")]
    return ("\n".join(lines) + "\n",
            {"kind": "tran", "args": f"1n {T_CORE_REL_STOP} 0 1n"}, meas)


def main():
    args = sys.argv[1:]
    probe = "--probe" in args
    if probe:
        args.remove("--probe")
    if len(args) != 3:
        sys.exit(__doc__)
    out, modeldir, designdir = args
    os.makedirs(out, exist_ok=True)
    for f in ("gpio.spice", "dvdd_pad.spice", "core_pad.spice"):
        shutil.copy(os.path.join(designdir, f), os.path.join(out, f))
    cor = nominal_corners() if probe else grid_corners()
    names = []
    for deck, (_, _, _) in DECKS.items():
        for mode in MODES:
            text, analysis, meas = build_deck(deck, mode, modeldir)
            stem = f"{deck}_{mode}"
            write(out, stem, text, request(stem + ".sp", modeldir, analysis, meas, cor))
            names.append(stem)
    text, analysis, meas = esd_pad_netlist(modeldir)
    write(out, "esd_pad", text, request("esd_pad.sp", modeldir, analysis, meas, cor))
    names.append("esd_pad")
    # The clamp FET of dvdd_pad.spice is 100 um x 10 fingers x m=48 (DR-0003 as amended: 4800 um): one
    # wide instance failed to bin on the fleet ("could not find a valid modelname").
    text, analysis, meas = esd_rail_netlist(modeldir)
    write(out, "esd_rail", text, request("esd_rail.sp", modeldir, analysis, meas, cor, 900))
    names.append("esd_rail")
    text, analysis, meas = esd_core_rail_netlist(modeldir)
    write(out, "esd_core_rail", text, request("esd_core_rail.sp", modeldir, analysis, meas, cor, 900))
    names.append("esd_core_rail")
    # Release after the pulse, the gap DR-0003 Amendment 1 item 3 records as Not evaluated.
    # Registered here, NOT under `if not probe:`, so --probe generates it too.
    text, analysis, meas = esd_rail_release_netlist(modeldir)
    write(out, "esd_rail_release", text,
          request("esd_rail_release.sp", modeldir, analysis, meas, cor, 1800))
    names.append("esd_rail_release")
    # The same question for the core rail (issue #304).
    text, analysis, meas = esd_core_rail_release_netlist(modeldir)
    write(out, "esd_core_rail_release", text,
          request("esd_core_rail_release.sp", modeldir, analysis, meas, cor, 1800))
    names.append("esd_core_rail_release")
    # The VDD/DVDD cross-supply path of DR-0005 and its two negative controls (issue #305).
    for variant in cross_domain.VARIANTS:
        stem = cross_domain.STEM + variant
        head = header(stem, "-", "VDD/DVDD cross-supply current pulse through both rail clamps",
                      modeldir, ("dvdd_pad.spice", "core_pad.spice"))
        text, analysis, meas, scratch = cross_domain.netlist(head, variant, designdir, I_HBM)
        for name, cell in scratch.items():
            with open(os.path.join(out, name), "w") as f:
                f.write(cell)
        write(out, stem, text, request(stem + ".sp", modeldir, analysis, meas, cor, 900))
        names.append(stem)
    if not probe:
        for deck in ("pullup", "pulldown"):
            for mode in MODES:
                text, analysis, meas = build_deck(deck, mode, modeldir, only_nominal=True)
                for m in meas:
                    m["limits"] = lim(*R_PULL)
                stem = f"{deck}_{mode}_nominal"
                write(out, stem, text, request(stem + ".sp", modeldir, analysis, meas, nominal_corners()))
                names.append(stem)
    print("\n".join(names))


if __name__ == "__main__":
    main()
