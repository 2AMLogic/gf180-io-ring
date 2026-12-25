#!/usr/bin/env python3
"""Check the klt sim reports of a gpio-corners run and write the record.

    python3 -I collect.py [--probe] <recorddir> <spec/io-ring.md> <meta.txt>

Reads <recorddir>/klt/<stem>.json (the `klt sim` envelope of each request listed in
<recorddir>/requests.list) and writes results.tsv (every point), rows.json (per spec row:
verdict, worst value, binding corner and supply pair, the envelope that carries it) and
record.md.

Exit 0 only if every request has a readable envelope with every declared corner and every
declared measurement present and finite in every corner. A spec row that MISSES its target
is data, not a failure of the run: it is reported, and the envelope itself is `fail`
(which keeps T1 item 5 unmet). Nothing here relaxes a limit.

--probe writes the record of a run.sh --probe: ONE local corner per deck instead of the PVT
grid. It changes only the record text (the grid paragraph, and a leading statement that the
record is not the PVT result and is not citable evidence); the checks are identical. A probe
record is refused by cite.py.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from gpio_common import DVDD, VDD_CORE, finite, fmt, limitation, load  # noqa: E402
sys.path.insert(1, os.path.dirname(os.path.realpath(__file__)))
import cross_domain  # noqa: E402

# measurement base name -> (row id prefix, label, unit)
ROWS = {
    "vol": ("vol", "VOL at the spec load", "V"),
    "voh_drop": ("voh", "VOH drop, DVDD - VOH, at the spec load", "V"),
    "t_rise": ("rise", "rise 10-90 % into 15 pF", "s"),
    "t_fall": ("fall", "fall 90-10 % into 15 pF", "s"),
    "vt_minus": ("vil", "VIL as lower trip Vt- (reads low up to the limit)", "V"),
    "vt_plus": ("vih", "VIH as upper trip Vt+ (reads high from the limit)", "V"),
    "hyst": ("hyst", "hysteresis Vt+ - Vt-", "V"),
    "c_pad": ("cap", "PAD capacitance, input mode, 1 MHz", "F"),
    "r_pullup": ("pullup", "pull-up equivalent R, PAD at DVDD/2", "ohm"),
    "r_pulldown": ("pulldown", "pull-down equivalent R, PAD at DVDD/2", "ohm"),
    "vf_up_hbm": ("esd_pad_up", "pad clamp to DVDD, forward drop at the 1.33 A stress current", "V"),
    "vf_dn_hbm": ("esd_pad_dn", "pad clamp from DVSS, forward drop at the 1.33 A stress current", "V"),
    "v_peak": ("esd_rail", "DVDD-DVSS rail clamp, peak DVDD under a 1.33 A / 10 ns-rise pulse", "V"),
    # esd_rail_release: the powered-rail deck. Every row is report-only (no limits in the
    # request): the spec states no release criterion, and esd_rail's 6 V budget is an assumption
    # about the UNPOWERED deck, so it is not reused here. Base names are deliberately distinct
    # from v_peak/v_end so esd_rail's own row set cannot move.
    "v_gate_rel": ("esd_rail_release_gate", "rail clamp gate at the end of the window, rail "
                   "powered (released = back to 0 V)", "V"),
    "v_dvdd_rel": ("esd_rail_release_dvdd", "DVDD at the end of the window, rail powered "
                   "(recovered = back to the supply less the series-R drop)", "V"),
    "i_rail_rel": ("esd_rail_release_irail", "supply current into DVDD at the end of the window "
                   "(clamp + trigger; a latched clamp would hold this high)", "A"),
    "v_peak_pwr": ("esd_rail_release_peak", "peak DVDD under the same pulse with the rail "
                   "powered (context for the release rows; NOT esd_rail's 6 V budget row)", "V"),
    "v_gate_pk_pwr": ("esd_rail_release_gate_peak", "peak rail clamp gate with the rail powered "
                      "(how hard the RC trigger drives it from a powered start)", "V"),
}
# (request, measurement) pairs whose row differs from the measurement's default row
ROWS_BY_STEM = {
    ("esd_core_rail", "v_peak"): ("esd_core_rail", "core VDD-VSS rail clamp, peak VDD under a 1.33 A / 10 ns-rise pulse", "V"),
}
for _v in cross_domain.VARIANTS:
    ROWS_BY_STEM.update(cross_domain.rows(cross_domain.STEM + _v))
# The core rail's release deck (issue #304). Same measurement names as esd_rail_release except the
# rail's own, but their own row ids: a record holding both decks must not merge or overwrite them.
ROWS_BY_STEM.update({("esd_core_rail_release", base): row for base, row in {
    "v_gate_rel": ("esd_core_rail_release_gate", "core rail clamp gate at the end of the window, rail "
                   "powered (released = back to 0 V)", "V"),
    "v_vdd_rel": ("esd_core_rail_release_vdd", "VDD at the end of the window, rail powered "
                  "(recovered = back to the supply less the series-R drop)", "V"),
    "i_rail_rel": ("esd_core_rail_release_irail", "supply current into VDD at the end of the window "
                   "(clamp + trigger; a latched clamp would hold this high)", "A"),
    "v_peak_pwr": ("esd_core_rail_release_peak", "peak VDD under the same pulse with the rail "
                   "powered (context for the release rows; NOT esd_core_rail's 4.0 V budget row)", "V"),
    "v_gate_pk_pwr": ("esd_core_rail_release_gate_peak", "peak core rail clamp gate with the rail "
                      "powered (how hard the RC trigger drives it from a powered start)", "V"),
}.items()})
# Report-only context measurements (no limit, listed in results.tsv and the record)
CONTEXT = {"voh", "vf_up_1ma", "vf_dn_1ma", "v_end"}
KEY = re.compile(r"^(?P<base>.+?)(_d(?P<i>\d)v(?P<j>\d))?$")
# Release assessment of the esd_rail_release rows: declared bench assumptions, NOT spec rows and
# NOT request limits (the request carries none, so klt grades nothing here and cite.py has no row
# for it). The spec states no release criterion; these three numbers say what "released" means so
# each corner gets an outcome instead of a bare number. They are placed by the latched state, which
# is far away: a clamp held on presents its on-resistance (ohms) to the 5 V / 50 ohm supply, so DVDD
# collapses toward 0 V, the supply current sits near the 100 mA the series resistor allows and the
# gate is not back at 0 V. The released state is microvolts, microamps and a rail within microvolts of
# the supply, so the choice between these numbers is not load-bearing.
REL_SUPPLY = 5.0     # V: the esd_rail_release deck's supply (gen_requests.py, MODES["5v"] nominal)
REL_GATE_MAX = 0.5   # V: 10 % of the nominal supply as a bench convention for a low gate
REL_DVDD_TOL = 0.05  # V: the recovered rail within 1 % of the supply
REL_IRAIL_MAX = 100e-6  # A: the rail current under 100 uA (quiescent is about 0.3 uA)
# The same rules for the esd_core_rail_release deck, scaled to its 3.3 V supply. The current bound
# keeps the ratio to what the 50 ohm resistor allows a held-on clamp (66 mA here), and is far above
# the clamp leakage DR-0003 Amendment 5 item 6 records (0.306 uA at ff / 125 C / 3.63 V).
CORE_REL_SUPPLY = 3.3     # V: the deck's supply (gpio_common.VDD_CORE nominal)
CORE_REL_GATE_MAX = 0.33  # V: 10 % of the supply
CORE_REL_VDD_TOL = 0.033  # V: 1 % of the supply
CORE_REL_IRAIL_MAX = 66e-6  # A
# release request -> (rail name, its end-of-window measurement, supply, gate max, rail tolerance, current max)
RELEASE = {
    "esd_rail_release": ("DVDD", "v_dvdd_rel", REL_SUPPLY, REL_GATE_MAX, REL_DVDD_TOL, REL_IRAIL_MAX),
    "esd_core_rail_release": ("VDD", "v_vdd_rel", CORE_REL_SUPPLY, CORE_REL_GATE_MAX, CORE_REL_VDD_TOL,
                              CORE_REL_IRAIL_MAX),
}


def release_assessment(points, stem):
    """Per-corner (corner, gate V, rail V, rail current A, released) of one release request's rows."""
    _, rail_meas, supply_v, gate_max, rail_tol, irail_max = RELEASE[stem]
    by_corner = {}
    for p in points:
        if p["stem"] == stem:
            by_corner.setdefault(p["corner"], {})[p["base"]] = p["value"]
    out = []
    for corner in sorted(by_corner):
        v = by_corner[corner]
        gate, rail, irail = v.get("v_gate_rel"), v.get(rail_meas), v.get("i_rail_rel")
        ok = (all(finite(x) for x in (gate, rail, irail)) and gate < gate_max
              and abs(rail - supply_v) <= rail_tol and abs(irail) < irail_max)
        out.append((corner, gate, rail, irail, ok))
    return out


def release_section(points, stem):
    """The record.md lines of one release request: its assumptions, per-corner table and count."""
    rail, rail_meas, supply_v, gate_max, rail_tol, irail_max = RELEASE[stem]
    rel = release_assessment(points, stem)
    n_ok = sum(1 for r in rel if r[4])
    if stem == "esd_rail_release":
        why = ("A clamp held on after the pulse presents its on-resistance (ohms) to a 5 V / 50 ohm "
               "supply: `DVDD` collapses toward 0 V, the supply current sits near the 100 mA the series "
               "resistor allows, and its gate is not back at 0 V. The released state is microvolts, "
               "microamps and a rail within microvolts of the supply, so the choice of these numbers "
               "is not load-bearing (`collect.py`, `REL_*`).")
        t_meas, quiescent = "`T_REL_MEAS`", "quiescent is about 0.3 uA"
    else:
        why = ("A clamp held on after the pulse presents its on-resistance (ohms) to a 3.3 V / 50 ohm "
               "supply: `VDD` collapses toward 0 V, the supply current sits near the 66 mA the series "
               "resistor allows, and its gate is not back at 0 V. These are the `DVDD` deck's rules "
               "scaled to 3.3 V (`collect.py`, `CORE_REL_*`).")
        t_meas = "`T_CORE_REL_MEAS`"
        quiescent = ("DR-0003 Amendment 5 item 6 records 0.306 uA of clamp leakage at ff/125 C/3.63 V; "
                     "readings below about 1 uA here are at the solver's noise floor")
    md = ["", f"## Release assessment (`{stem}`)", "",
          "**Declared bench assumptions, not spec rows, and not request limits**: the request "
          "carries none, so `klt` grades nothing here, and this is a simulated release assessment, "
          "not a ratified limit. The spec states no release criterion; these three numbers say "
          "what \"released\" means so that each corner gets an outcome instead of a bare number. " + why, "",
          f"- clamp gate `v_gate_rel` < {gate_max} V (10 % of the nominal supply). "
          "This bench convention checks that the gate has returned near ground. Release also "
          "requires rail recovery and low current.",
          f"- `{rail}` `{rail_meas}` within {rail_tol} V (1 %) of the {supply_v:g} V supply",
          f"- rail current `i_rail_rel` under {irail_max * 1e6:g} uA ({quiescent})", "",
          f"| Corner | Gate (V) | {rail} (V) | Rail current (A) | Released |",
          "|---|---|---|---|---|"]
    for corner, gate, volts, irail, ok in rel:
        g = f"{gate:.4g}" if finite(gate) else "n/a"
        d = f"{volts:.5f}" if finite(volts) else "n/a"
        i = f"{irail:.4g}" if finite(irail) else "n/a"
        md.append(f"| `{corner}` | {g} | {d} | {i} | {'yes' if ok else '**NO**'} |")
    md += ["", f"**{n_ok} of {len(rel)} corners released** under these assumptions, read at "
           f"`gen_requests.py`'s {t_meas}. Simulated clamp behaviour: a rail current back at its "
           "quiescent value is evidence that the clamp released, not proof that no parasitic "
           "structure latched (see the latch-up note below)."]
    return md


def measurement_row(stem, base):
    """Row ID, label and unit for a measurement, before any nominal-only suffix."""
    rid, label, unit = ROWS_BY_STEM.get((stem, base)) or ROWS[base]
    if not stem.startswith("esd"):
        mode = "3v3" if "3v3" in stem else "5v"
        rid = f"{rid}_{mode}"
    return rid, label, unit


def supply(stem, base, i, j):
    """(DVDD, VDD) of instance (i, j) for the request `stem`."""
    mode = "3v3" if "3v3" in stem else "5v"
    return DVDD[mode][i], VDD_CORE[j]


def grid_problems(stem, axes, corners):
    """Check klt's IDs and coordinates against this deck's process x temperature grid."""
    # Supply is swept inside the netlist, so every klt corner has the 'novdd' label.
    expected = {f"{p['name']}/novdd/{t:g}C": (p["name"], t)
                for p in axes["process"] for t in axes["temperature_c"]}
    if not expected or len(expected) != len(axes["process"]) * len(axes["temperature_c"]):
        return [f"{stem}: empty or repeated process/temperature in the requested grid"]
    problems = []
    seen = set()
    for c in corners:
        cid = c.get("corner_id")
        if not isinstance(cid, str) or cid not in expected:
            problems.append(f"{stem}: unexpected corner {cid!r}")
            continue
        if cid in seen:
            problems.append(f"{stem}: duplicate corner {cid}")
        seen.add(cid)
        coords = (c.get("process"), c.get("temperature_c"))
        if coords != expected[cid]:
            problems.append(f"{stem}: corner {cid} reports {coords}, expected {expected[cid]}")
    for cid in sorted(expected.keys() - seen):
        problems.append(f"{stem}: missing corner {cid}")
    return problems


def main():
    args = sys.argv[1:]
    probe = "--probe" in args
    if probe:
        args.remove("--probe")
    if len(args) != 3:
        sys.exit(__doc__)
    rec, spec, meta = args
    stems = open(os.path.join(rec, "requests.list")).read().split()
    problems, points, envs, verdict = [], [], [], {}
    for stem in stems:
        rep = load(os.path.join(rec, "klt", stem + ".json"))
        req = load(os.path.join(rec, "requests", stem + ".json"))
        if "_unreadable" in rep:
            problems.append(f"{stem}: report unreadable: {rep['_unreadable']}")
            continue
        names = [m["name"] for m in req["measurements"]]
        limits_of = {m["name"]: m.get("limits") for m in req["measurements"]}
        corners = rep.get("corners") or []
        invalid_grid = grid_problems(stem, req["corners"], corners)
        if invalid_grid:
            problems.extend(invalid_grid)
            continue
        remote = (rep.get("environment") or {}).get("remote") or {}
        envs.append((stem, rep.get("status"), remote.get("job_id"), remote.get("runner_klt_version"),
                     (rep.get("environment") or {}).get("engine_version")))
        verdict[stem] = rep.get("status")
        for c in corners:
            if c.get("status") not in ("pass", "fail"):
                codes = [d.get("code") for d in c.get("diagnostics", [])]
                problems.append(f"{stem} {c.get('corner_id')}: status {c.get('status')} {codes}")
                continue
            got = {}
            for m in c.get("measurements", []):
                name = m["name"]
                if name in got:
                    problems.append(f"{stem} {c['corner_id']}: duplicate measurement {name}")
                got[name] = m
            for n in names:
                m = got.get(n)
                if m is None or not finite(m.get("value")):
                    problems.append(f"{stem} {c.get('corner_id')}: {n} missing or non-finite")
                    continue
                k = KEY.match(n)
                base = k["base"]
                i = int(k["i"]) if k["i"] else None
                j = int(k["j"]) if k["j"] else None
                points.append(dict(stem=stem, corner=c["corner_id"], name=n, base=base, i=i, j=j,
                                   value=m["value"], unit=m.get("unit", ""), status=m.get("status"),
                                   limits=limits_of[n]))
    if problems:
        for p in problems[:40]:
            print("collect: FAIL: " + p, file=sys.stderr)
        print(f"collect: FAIL: {len(problems)} problem(s)", file=sys.stderr)
        sys.exit(1)

    with open(os.path.join(rec, "results.tsv"), "w") as f:
        f.write("request\tcorner_id\tmeasurement\tvalue\tunit\tklt_status\n")
        for p in points:
            f.write(f"{p['stem']}\t{p['corner']}\t{p['name']}\t{p['value']!r}\t{p['unit']}\t{p['status']}\n")

    # one row per (stem, base); worst over every corner and supply pair
    rows = {}
    for p in points:
        if p["base"] not in ROWS and (p["stem"], p["base"]) not in ROWS_BY_STEM:
            continue
        rows.setdefault((p["stem"], p["base"]), []).append(p)
    out_rows, md_rows = {}, []
    for (stem, base), pts in sorted(rows.items()):
        row_id, label, unit = measurement_row(stem, base)
        if stem.endswith("_nominal"):
            row_id += "_nominal"
        lim = pts[0]["limits"] or {}
        hi_bound, lo_bound = lim.get("max"), lim.get("min")
        # the binding point is the one with the least margin to its own limit
        def margin(p):
            l = p["limits"] or {}
            m = []
            if l.get("max") is not None:
                m.append((l["max"] - p["value"]) / abs(l["max"]))
            if l.get("min") is not None:
                m.append((p["value"] - l["min"]) / abs(l["min"]))
            return min(m) if m else 0.0
        worst = min(pts, key=margin) if (hi_bound is not None or lo_bound is not None) else max(pts, key=lambda p: p["value"])
        nfail = sum(1 for p in pts if p["status"] == "fail")
        has_limit = hi_bound is not None or lo_bound is not None
        ok = (nfail == 0) if has_limit else None
        sp = ""
        if worst["i"] is not None:
            d, v = supply(stem, base, worst["i"], worst["j"])
            sp = f"DVDD {d} V, VDD {v} V"
        tgt = " and ".join(([f">= {fmt(lo_bound, unit)}"] if lo_bound is not None else []) +
                           ([f"<= {fmt(hi_bound, unit)}"] if hi_bound is not None else [])) or "report only"
        out_rows[row_id] = dict(row=row_id, request=stem, measurement=base, target=tgt,
                                verdict=("n/a" if ok is None else "pass" if ok else "fail"),
                                worst=worst["value"], unit=unit, binding_corner=worst["corner"],
                                binding_supply=sp, points=len(pts), points_failing=nfail)
        md_rows.append((row_id, label, tgt, fmt(worst["value"], unit), f"`{worst['corner']}`", sp or "-",
                        "n/a" if ok is None else ("yes" if ok else "**NO**"), f"{nfail}/{len(pts)}", stem))
    json.dump(out_rows, open(os.path.join(rec, "rows.json"), "w"), indent=2, sort_keys=True)
    open(os.path.join(rec, "rows.json"), "a").write("\n")

    when = lambda cond, *items: items if cond else ()
    # what this record's request list actually simulated (a --resume keeps the original list)
    has_rail = "esd_rail" in stems
    has_core = "esd_core_rail" in stems
    has_rel = "esd_rail_release" in stems
    has_core_rel = "esd_core_rail_release" in stems
    has_cross = any(x.startswith(cross_domain.STEM) for x in stems)
    has_rail_deck = has_rail or has_core or has_rel or has_core_rel or has_cross
    has_pad = "esd_pad" in stems
    has_supply_grid = any(not x.startswith("esd_") and not x.endswith("_nominal") for x in stems)
    has_nominal = any(x.endswith("_nominal") for x in stems)
    if probe:
        title = ("# gpio cell (design/gpio.spice): ONE-CORNER LOCAL PROBE, not the PVT result")
        lead = ("**This record is a single-corner local debug probe, not evidence.** It is one "
                "corner (typical process, 25 C) run locally on the submitting host, not the "
                "DR-0002 PVT set, and the host's ngspice and klt are not the fleet runner's "
                "(see the provenance block below). It does NOT establish any row, it is NOT the "
                "PVT result, and `cite.py` refuses it as T1 item 5 evidence. Results are "
                "measurements, not ratings: no cell is ESD-rated or qualified, and the ESD rows "
                "below are simulated clamp behaviour only.")
        grid = ("ONE corner: typical process, 25 C. A probe cannot show the process or "
                "temperature spread of the full 15-corner bench. ")
    else:
        title = ("# gpio cell (design/gpio.spice) versus the ratified GPIO electrical targets"
                 if has_supply_grid or has_nominal or has_pad
                 else "# rail clamps (the supply-pad cells) across the DR-0002 PVT set, simulated clamp behaviour")
        lead = ("Pre-silicon simulation of the drawn cell across the DR-0002 PVT set. Results are "
                "measurements, not ratings: no cell is ESD-rated or qualified, and the ESD rows "
                "below are simulated clamp behaviour only.")
        grid = ("Process (typical, ff, ss, fs, sf) x -40/25/125 C = 15 corners per request. "
                if has_supply_grid or has_pad or has_rail_deck else "")
    if has_supply_grid:
        grid += ("`DVDD` nominal -10 % / nominal / +10 % (4.5/5/5.5 V in 5 V mode, "
                 "2.97/3.3/3.63 V in 3.3 V mode) crossed with core `VDD` 2.97/3.3/3.63 V "
                 "gives nine GPIO instances per supply-sweep netlist "
                 f"({9 if probe else 135} points per row). ")
    if has_nominal:
        grid += ("The `*_nominal` requests each use one corner (typical, 25 C) and one "
                 "GPIO instance at nominal `DVDD` and `VDD` 3.3 V. ")
    if has_pad:
        grid += ("The `esd_pad` deck uses four unpowered GPIO instances, one per combination "
                 "of current direction and magnitude (1.33 A or 1 mA). Each measurement has "
                 "one point per corner. ")
    if has_rail_deck:
        decks = "rail-clamp" if has_pad else "`esd_*`"
        grid += (f"The {decks} requests are single-instance decks with one point per corner. " if not has_cross
                 else "Each `esd_cross_domain*` deck holds two independent two-pad instances, one per "
                      "polarity, with one point per corner. ")
    if has_supply_grid:
        grid += "Pins not named by a deck are 0; core-side inputs swing 0..`VDD`. "
    if not probe:
        grid += ("Diode, resistor and MOS-capacitor sections follow typical/ff/ss; fs and sf use "
                 "typical passives.")
    md = [title, "", lead, "", open(meta).read().strip(), "",
          "## Known limitation (quoted from spec/io-ring.md, section PVT corners; DR-0002)", "",
          "> " + limitation(spec).replace("\n", "\n> "), "",
          "**2026-12-21 clarification (DR-0003 Amendment 3).** In the pinned `sm141064.ngspice` "
          "(`c6d73a35`), the process sections share the 6 V clamp model card `nfet_06v0_t` and "
          "supply different parameter values. For example, `nfet_06v0_vth0` adds 0 V (typical), "
          "−0.1298 V (`ff`) or +0.1193 V (`ss`) to the card’s 0.67314 V base threshold parameter. "
          "The simulations exercise this modeled variation. Its coverage of silicon spread remains "
          "unverified. The `fs` and `sf` corners use typical passives.", "",
          "## Grid", "", grid.rstrip(), "",
          "## Per-row verdict", "",
          "A row passes only if every point of the grid is within its target. The binding point is the "
          "one with the least margin (or the extreme value for report-only rows).", "",
          "| Row | Parameter | Target | Worst | Binding corner | Binding supply | Meets target | Failing points | Request |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in md_rows:
        md.append("| " + " | ".join(r) + " |")
    for stem in stems:
        if stem in RELEASE:
            md += release_section(points, stem)
    md += cross_domain.section(points, stems)
    md += cross_domain.local_controls(rec, points, stems)
    md += ["", "## Reading the rows", "",
           *when(has_supply_grid,
           "- **Input thresholds.** VIL/VIH use the receiver convention: Vt- >= 0.3*`DVDD` and "
           "Vt+ <= 0.7*`DVDD`, read from a slow PAD ramp up then down at the point where `Y` crosses "
           "`VDD`/2. The spec text does not state a convention; the raw Vt+/Vt- are in results.tsv.",
           ),
           *when(has_supply_grid or has_nominal,
           "- **Pull resistance** is a nominal-point row: the `*_nominal` requests (typical, 25 C, nominal "
           "`DVDD`) carry the 25-100 kohm limit; the full-grid `pullup_*`/`pulldown_*` requests are "
           "report-only context.",
           ),
           *when(has_pad,
           "- **ESD pad clamps.** The cell is unpowered (every rail at 0 V) and a current source forces "
           "1.33 A (2 kV / 1.5 kohm, the HBM arithmetic of design/README.md) into PAD towards `DVDD` "
           "(`diode_pd2nw_06v0`) and out of PAD from `DVSS` (`diode_nd2ps_06v0`). The spec states no "
           "forward-drop number; the 3.0 V budget is the assumption recorded in design/README.md "
           "(half the 6.0 V device class) and is not a spec row. Turn-on voltage at 1 mA is reported "
           "(`vf_*_1ma`, results.tsv), without a limit.",
           ),
           *when(has_rail,
           "- **ESD rail clamp (simulated transient).** The `DVDD` pad cell (RC-triggered `nfet_06v0`, "
           "DR-0003 as amended; 48 x 100 um via `m=48`, trigger-inverter `pfet` 10 x 10 um via `m=10`, since one wider instance does not bin on the fleet) is unpowered; a "
           "1.33 A / 10 ns-rise pulse is forced into `DVDD`. The 6 V peak limit is the `*_06v0` device class, "
           "an assumption and not a spec row. Simulated clamp behaviour only: nothing here is an ESD rating.",
           ),
           *when(has_core,
           "- **ESD core rail clamp (simulated transient).** The core-supply pad cell (RC-triggered "
           "`nfet_03v3`, DR-0003 as amended twice; 56 x 100 um via `m=56`, trigger inverter `pfet` 8 x 50 um and "
           "`nfet` 4 x 70 um) is unpowered; the same 1.33 A / 10 ns-rise pulse is forced into `VDD`. The 4.0 V "
           "peak limit is the DR-0008 budget: an assumption and not a spec row. Simulated clamp "
           "behaviour only: nothing here is an ESD rating.",
           ),
           *when(not has_core and not has_core_rel and not has_cross,
           "- **Core rail clamp: NOT MEASURED in this record.** The request list of this run has no "
           "`esd_core_rail` deck, so the core `VDD`-`VSS` clamp (`design/core_pad.spice`) has no "
           "simulated row here and no core-rail peak is reported or implied; the record that carries "
           "`esd_core_rail` is the one that measures it.",
           ),
           *when(has_core_rel,
           "- **ESD core rail clamp release, rail powered (`esd_core_rail_release`).** The core-supply pad "
           "cell and the same 1.33 A / 10 ns-rise pulse as `esd_core_rail`, but `VDD` is held at 3.3 V "
           "through a 50 ohm series resistance (`DVDD`, which no device of the cell uses, stays at 0 V) "
           "and the window runs to 5 us, read at 4.5 us. **Every row is report-only and carries no "
           "limit**: the spec states no release criterion, and `esd_core_rail`'s 4.0 V budget (DR-0008) "
           "is for the *unpowered* deck, so this request neither checks nor replaces it. The series "
           "resistance and the window length are declared bench assumptions (`gen_requests.py`). The "
           "current row is the whole rail's current, clamp plus trigger. Simulated clamp behaviour only: "
           "nothing here is an ESD rating.",
           ),
           *when(not has_cross,
           "- **No cross-domain structure simulated.** The `VDD`/`DVDD` coupling is the subject of "
           "DR-0005: no dedicated cross-domain structure is drawn, so nothing is simulated for it here.",
           ),
           *when(has_rel,
           "- **ESD rail clamp release, rail powered (`esd_rail_release`).** The same pad cell and the "
           "same 1.33 A / 10 ns-rise pulse as `esd_rail`, but `DVDD` is held at its nominal 5 V through "
           "a 50 ohm series resistance and the window runs to 5 us, about ten times DR-0003 decision "
           "item 1's \"order of 0.5 us\" trigger RC design intent, with the rows read at 4.5 us. This "
           "is the gap DR-0003 Amendment 1 item 3 recorded as **Not evaluated** (release after the pulse "
           "and absence of latching) until DR-0003 Amendment 3. **Every row of this request is "
           "report-only and carries no "
           "limit**: the spec states no release criterion, and `esd_rail`'s 6 V budget is an assumption "
           "about the *unpowered* deck, so reusing it here would be inventing a limit. The two decks "
           "start from different quiescent states and answer different questions - this one is not a "
           "second opinion on `esd_rail`'s peak. The series resistance and the window length are "
           "declared bench assumptions (`gen_requests.py`), not spec rows. The current row is the whole "
           "rail's current (clamp plus trigger), not the clamp FET's drain current. Simulated clamp "
           "behaviour only: nothing here is an ESD rating.",
           ),
           "", "## Open questions for a decision record", "",
           "These are questions this bench raises and cannot answer. None is a limit, none is written "
           "into `spec/`, and nothing below was relaxed to make a row pass.", "",
           *when(has_core_rel,
           "- **What may `VDD` reach when a pulse arrives on a powered core rail?** The spec's stress rows "
           "are unpowered handling events and DR-0006 ruled on the powered `DVDD` rail; "
           "`esd_core_rail_release_peak` is reported without a limit and is not a pass or a failure. "
           "No release criterion is ratified for the core clamp either.",
           ),
           *when(has_rel,
           "- **What counts as release?** `spec/io-ring.md` gives no criterion for the rail clamp after "
           "the pulse: no gate-voltage ceiling, no recovery tolerance on `DVDD`, no quiescent-current "
           "ceiling, and no time by which any of them must hold. The `esd_rail_release_*` rows "
           "therefore carry no spec target; the release assessment above applies three declared bench "
           "assumptions to give each corner an outcome, and is a simulated release assessment, not a "
           "ratified limit. Turning the rows into pass/fail spec rows needs a decision record to state "
           "the three numbers and the time - that is not this bench's call.",
           "- **Is a transient on a POWERED rail in the clamp's duty at all, and under what budget?** "
           "DR-0006 (`spec/decisions/0006-powered-rail-transient-duty.md`, ratified) is the record for "
           "this question: a powered-rail transient is outside the ratified clamp duty (the spec's only "
           "stress rows, HBM and CDM, are unpowered handling events) and no ceiling applies until the "
           "operator ratifies a powered-state stress row and sources a number. `esd_rail_release_peak` "
           "is reported without a limit and is not a pass or a failure.",
           ),
           "- **Latch-up is not fully covered by this bench.** A quiescent rail current back at its "
           "pre-pulse value is evidence the clamp released, not proof that no parasitic structure "
           "latched: the pad-side latch-up and guard-ring rules remain a klt deck gap "
           "(klayout-tools#3793, DR-0003 Amendment 1 item 3), so there is no rule check to pair with "
           "this measurement.",
           "", "## Requests", "",
           "| Request | Status | Job | Runner klt | ngspice |", "|---|---|---|---|---|"]
    for stem, st, job, rk, eng in envs:
        md.append(f"| `{stem}` | {st} | `{job}` | `{rk}` | `{eng}` |")
    open(os.path.join(rec, "record.md"), "w").write("\n".join(md) + "\n")
    missed = [r for r in out_rows.values() if r["verdict"] == "fail"]
    print(f"collect: {len(stems)} requests, {len(points)} points, all finite; {len(missed)} of "
          f"{len(out_rows)} rows miss their target: " + ", ".join(r["row"] for r in missed))


if __name__ == "__main__":
    main()
