"""`esd_cross_domain`: a current pulse between `VDD` and `DVDD` through both rail clamps (issue #305).

The deck (`netlist`, used by gen_requests.py) and the record section (`section`, used by
collect.py) for DR-0005's cross-supply path. Each request holds two independent copies of a
`dvdd_pad` + `core_pad` pair with their grounds joined, one per polarity: the esd_rail pulse is
forced into one supply with the other supply (node 0) as the return, and ground floats apart
from a 1 Meg solver leak. Nothing here carries a limit: the spec states none for this path.

`esd_cross_domain_noclamp` and `..._nojunction` are negative controls on scratch copies of the
RETURN-side cell only: its clamp FET removed, or that FET's ad/as/pd/ps made vanishingly small
(which removes its drain/source junction current and junction capacitance; see NO_JUNCTION).
"""
import csv
import json
import os
import re

STEM = "esd_cross_domain"
VARIANTS = ("", "_noclamp", "_nojunction")
T_END = "110n"  # last full-current instant of the pulse (1 ns delay + 10 ns rise + 100 ns width)
TOL_FRAC = 0.02  # accounting tolerance: unlisted current, as a fraction of the current injected at that instant
# NOT zero: with area and perimeter both exactly 0 ngspice's BSIM4 substitutes a default junction
# saturation current, and the "removed" junction then conducts more than the drawn one.
NO_JUNCTION = {"ad": "1e-20", "as": "1e-20", "pd": "1e-12", "ps": "1e-12"}
CLAMP = {"dvdd_pad": "XMN_clampio", "core_pad": "XMN_clampco"}
TRIGGER_PFET = {"dvdd_pad": "XMP_iio", "core_pad": "XMP_ico"}  # drain junction into the n-well
# polarity -> driven cell, return cell, driven supply, return supply
POLS = {"up": ("dvdd_pad", "core_pad", "DVDD", "VDD"),
        "dn": ("core_pad", "dvdd_pad", "VDD", "DVDD")}
HERE = os.path.dirname(os.path.realpath(__file__))
# supply -> the single-rail record and request its voltage to ground is compared with
SINGLE = {"DVDD": ("20261028T182957Z", "esd_rail"), "VDD": ("20261223T101227Z", "esd_core_rail")}

CURRENTS = (("i_inj", "injected current"),
            ("i_dch", "driven-side clamp FET channel current"),
            ("i_dj", "driven-side clamp FET drain junction (substrate diode) current"),
            ("i_rch", "return-side clamp FET channel current"),
            ("i_rj", "return-side clamp FET drain junction (substrate diode) current"),
            ("i_rpj", "return-side trigger PFET drain junction current"))
VOLTS = (("v_x", "voltage between the supplies"),
         ("v_dg", "driven supply above ground"),
         ("v_gr", "return supply below ground"))


def measurement_names(variant):
    absent = ("i_rch", "i_rj") if variant == "_noclamp" else ()
    for pol in POLS:
        for base, label in VOLTS + (("t_x", "time of the peak voltage between the supplies"),):
            yield pol, base, label, "s" if base == "t_x" else "V", False
        for end in (False, True):
            for base, label in (VOLTS if end else ()) + CURRENTS:
                if base not in absent:
                    yield pol, base, label, "A" if base.startswith("i_") else "V", end


def rows(stem):
    """(stem, measurement) -> (row id, label, unit), the shape of collect.ROWS_BY_STEM."""
    out = {}
    for pol, base, label, unit, end in measurement_names(stem[len(STEM):]):
        drv, ret = POLS[pol][2:]
        name = f"{base}_{'end_' if end else ''}{pol}"
        when = f" at {T_END}" if end else (" at the voltage peak" if unit == "A" else ", peak")
        out[(stem, name)] = (f"{stem}_{name}", f"{drv} pulsed, {ret} return: {label}{when}", unit)
    return out


def scratch_cell(text, cell, variant):
    """A renamed copy of `cell` with only its clamp FET line removed or de-junctioned."""
    name = cell + variant
    text = re.sub(rf"^\.subckt {cell}\b", f".subckt {name}", text, flags=re.M)
    card = re.search(rf"^{CLAMP[cell]} .*\n(\+.*\n)*", text, flags=re.M)
    new = ""
    if variant == "_nojunction":
        new, n = re.subn(r"\b(ad|as|pd|ps)='[^']*'", lambda m: f"{m[1]}={NO_JUNCTION[m[1]]}", card[0])
        assert n == 4, (cell, n)
    return name, text[:card.start()] + new + text[card.end():]


def netlist(header, variant, designdir, amps):
    """(deck text, analysis, measurements, {scratch netlist file name: text})."""
    lines, saved, files = list(header), [], {}
    signals = {}
    for pol, (drv, ret, dsup, _) in POLS.items():
        ret_name = ret
        if variant:
            with open(os.path.join(designdir, ret + ".spice")) as f:
                ret_name, files[ret + variant + ".spice"] = scratch_cell(f.read(), ret, variant)
            lines.append(f".include {ret_name}.spice")
        node = f"{dsup.lower()}_{pol}"
        ports = f"{node if dsup == 'DVDD' else 0} {node if dsup == 'VDD' else 0} g_{pol} g_{pol}"
        lines += [f"Ipulse_{pol} 0 src_{pol} PULSE(0 {amps} 1n 10n 10n 100n 1)",
                  f"Vin_{pol} src_{pol} {node} 0",
                  f"Rleak_{pol} g_{pol} 0 1Meg",
                  f"X{drv}_{pol} {ports} {drv}",
                  f"X{ret}_{pol} {ports} {ret_name}"]

        def fet(cell, card, what, pol=pol):
            vec = f"@m.x{cell}_{pol}.{card.lower()}.m0[{what}]"
            saved.append(vec)
            return vec

        # dg_<pol> is a B-source node for the one difference a .meas card has to FIND
        lines.append(f"Bdg_{pol} dg_{pol} 0 V=v({node})-v(g_{pol})")
        sig = {"v_x": f"v({node})", "v_dg": f"v(dg_{pol})", "v_gr": f"v(g_{pol})",
               "i_inj": f"i(vin_{pol})",
               "i_dch": fet(drv, CLAMP[drv], "id"), "i_dj": fet(drv, CLAMP[drv], "ibd"),
               "i_rpj": fet(ret, TRIGGER_PFET[ret], "ibd")}
        if variant != "_noclamp":
            sig.update(i_rch=fet(ret, CLAMP[ret], "id"), i_rj=fet(ret, CLAMP[ret], "ibd"))
        signals[pol] = sig
    # esd_core_rail's option set, which converged both cells' trigger moscaps.
    lines += [".options itl4=1000 gmin=1e-8 reltol=0.01 abstol=1e-9 rshunt=1e12 cshunt=1e-14",
              ".save all " + " ".join(saved)]
    meas = []
    for pol, base, _, unit, end in measurement_names(variant):
        sig = signals[pol]
        name = f"{base}_{'end_' if end else ''}{pol}"
        if end:
            meas.append({"name": name, "unit": unit,
                         "spice": f".meas tran {name} FIND {sig[base]} AT={T_END}"})
        else:
            peak = f"({sig['v_x']} ge vecmax({sig['v_x']}))"
            if unit == "A":
                expr = f"mean({sig[base]}*{peak})/mean({peak})"
            elif base == "t_x":
                expr = f"mean(time*{peak})/mean({peak})"
            else:
                expr = f"vecmax({sig[base]})"
            meas.append({"name": name, "unit": unit, "expr": expr})
    return "\n".join(lines) + "\n", {"kind": "tran", "args": "0.1n 130n 0 0.2n"}, meas, files


def single_rail(supply):
    """corner -> peak voltage of `supply` in the single-rail record it is compared with.

    Empty if that record is not there: the comparison column then reads `-`."""
    record, stem = SINGLE[supply]
    path = os.path.join(HERE, "records", record, "results.tsv")
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return {r["corner_id"]: float(r["value"]) for r in csv.DictReader(f, delimiter="\t")
                if r["request"] == stem and r["measurement"] == "v_peak"}


def _volts(value):
    return "-" if value is None else f"{value:.3f}"


def control_table(points, stems):
    """record.md lines comparing the voltage between the supplies at T_END, drawn cells and controls."""
    columns = [(STEM + v, label) for v, label in zip(VARIANTS, ("As drawn", "FET removed", "Junction removed"))
               if STEM + v in stems]
    if len(columns) < 2:
        return []
    value = {(p["stem"], p["corner"], p["name"]): p["value"] for p in points}
    corners = sorted({p["corner"] for p in points if p["stem"].startswith(STEM)})
    md = ["", f"## Negative controls: voltage between the supplies at {T_END} (V)", "",
          "| Pulsed | Corner | " + " | ".join(label for _, label in columns) + " |",
          "|" + "---|" * (len(columns) + 2)]
    for pol, (_, _, dsup, _) in POLS.items():
        for c in corners:
            md.append(f"| `{dsup}` | `{c}` | " + " | ".join(
                _volts(value.get((stem, c, f"v_x_end_{pol}"))) for stem, _ in columns) + " |")
    return md


def local_controls(rec, points, stems):
    """record.md lines for one-corner local control runs kept under `<rec>/controls-local/`."""
    found = {}
    for variant in VARIANTS[1:]:
        path = os.path.join(rec, "controls-local", STEM + variant + ".report.json")
        if STEM + variant not in stems and os.path.exists(path):
            with open(path) as f:
                corner = json.load(f)["corners"][0]
            found[variant] = (corner["corner_id"], {m["name"]: m["value"] for m in corner["measurements"]})
    if STEM not in stems or len(found) != 2:
        return []
    (corner, noclamp), (other, nojunction) = found["_noclamp"], found["_nojunction"]
    assert corner == other, (corner, other)
    drawn = {p["name"]: p["value"] for p in points if p["stem"] == STEM and p["corner"] == corner}
    md = ["", "## Negative controls: ONE corner only, run locally", "",
          f"Voltage between the supplies at {T_END}, in V, at `{corner}`. These are **not** a 15-corner "
          "result: the fleet refused both control submits (`batch_no_capacity`). They were run with "
          "`klt sim --backend local` (klt 0.10.12.dev16+g9ff9a5764e1a, ngspice-47, models not staged "
          "per job), so they are not strictly comparable with the batch rows. The `As drawn` column is "
          "this record's batch result at the same corner. Artifacts: `controls-local/`; history: "
          "`NOTE.md` and `superseded/`.", "",
          "| Pulsed | As drawn | FET removed | Junction removed |", "|---|---|---|---|"]
    for pol, (_, _, dsup, _) in POLS.items():
        name = f"v_x_end_{pol}"
        md.append(f"| `{dsup}` | {drawn[name]:.3f} | {noclamp[name]:.3f} | {nojunction[name]:.3f} |")
    return md


def section(points, stems):
    """record.md lines for every cross-domain request of a record."""
    md = []
    for stem in [s for s in stems if s.startswith(STEM)]:
        variant = stem[len(STEM):]
        by = {}
        for p in points:
            if p["stem"] == stem:
                by.setdefault(p["corner"], {})[p["name"]] = p["value"]
        what = {"": "the drawn cells",
                "_noclamp": "NEGATIVE CONTROL, return-side clamp FET removed (scratch netlist)",
                "_nojunction": "NEGATIVE CONTROL, return-side clamp FET drain/source junctions "
                               "removed, ad/as = 1e-20 m2 and pd/ps = 1e-12 m (scratch netlist)"}[variant]
        md += ["", f"## Cross-domain pulse (`{stem}`): {what}", ""]
        for pol, (drv, ret, dsup, rsup) in POLS.items():
            dref, rref = single_rail(dsup), single_rail(rsup)
            md += [f"### `{dsup}` pulsed, `{rsup}` return", "",
                   f"Voltages are peaks over the window, in V. Single-rail peaks: `{dsup}` from "
                   f"`{SINGLE[dsup][1]}` in `records/{SINGLE[dsup][0]}`, `{rsup}` from "
                   f"`{SINGLE[rsup][1]}` in `records/{SINGLE[rsup][0]}`. The return supply is "
                   "below ground here and above it in its single-rail deck, so only magnitudes "
                   "compare.", "",
                   f"| Corner | {dsup} to {rsup} | {dsup} above ground | {dsup} single-rail | "
                   f"{rsup} below ground | {rsup} single-rail | Peak at (ns) |",
                   "|---|---|---|---|---|---|---|"]
            for c in sorted(by):
                v = by[c]
                md.append(f"| `{c}` | {v[f'v_x_{pol}']:.3f} | {v[f'v_dg_{pol}']:.3f} | {_volts(dref.get(c))} | "
                          f"{v[f'v_gr_{pol}']:.3f} | {_volts(rref.get(c))} | {v[f't_x_{pol}'] * 1e9:.2f} |")
            for tag, when in (("", "at the peak of the voltage between the supplies"),
                              ("end_", f"at {T_END}, the end of the full-current plateau")):
                listed = "the one listed return-side branch" if variant == "_noclamp" else \
                    "the three listed return-side branches"
                md += ["", f"Currents {when}, in mA. `other` = injected minus {listed}"
                       ": every other device and all displacement (capacitive) "
                       "current, not separated (negative: the listed branches sum to more than the injected "
                       f"current). The accounting tolerance is {TOL_FRAC:.0%} of the current injected at that "
                       "instant; the return junction share is given only where the accounting is within it "
                       "and the junction current does not exceed the injected current.", "",
                       "| Corner | Injected | Driven channel | Driven junction | Return channel | "
                       "Return junction | Return trigger PFET junction | Other | Other / injected | Within "
                       "tolerance | Return junction share |",
                       "|---|---|---|---|---|---|---|---|---|---|---|"]
                worst, outside = 0.0, []
                for c in sorted(by):
                    v = by[c]
                    cur = [v.get(f"{b}_{tag}{pol}") for b, _ in CURRENTS]
                    inj = cur[0]
                    other = inj - sum(x for x in cur[3:] if x is not None)
                    ratio = abs(other) / inj
                    worst = max(worst, ratio)
                    within = ratio <= TOL_FRAC
                    if not within:
                        outside.append(c)
                    share = f"{100 * cur[4] / inj:.1f} %" if within and cur[4] is not None and cur[4] <= inj else "-"
                    md.append(f"| `{c}` | " + " | ".join("-" if x is None else f"{x * 1e3:.2f}"
                              for x in cur + [other]) +
                              f" | {100 * ratio:.1f} % | {'yes' if within else '**no**'} | {share} |")
                verdict = f"**NOT accounted for** at {len(outside)} of {len(by)} corners (marked `no`)" \
                    if outside else f"accounted for at all {len(by)} corners"
                md += ["", f"Largest |other| / injected: {100 * worst:.1f} %; within the {TOL_FRAC:.0%} "
                       f"tolerance the injected current is {verdict}."]
            md.append("")
    if md:
        md += ["### Left out of these decks", "",
               "- Metal and substrate resistance between the pads, which would add to the voltages.",
               "- N-well-to-substrate diodes (the PFET wells on each supply): the netlists have none.",
               "- The GPIO cells and every other pad of a ring, which also sit on `DVDD` and `VDD`.",
               "- The substrate diodes are not netlist elements: they are the BSIM4 drain junctions "
               "inside the clamp FETs, so their current is read as the FET's `ibd`.",
               "",
               "No limit applies to this path; these are reported values of simulated behaviour, "
               "not an ESD rating."]
    return control_table(points, stems) + md
