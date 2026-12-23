#!/usr/bin/env python3
"""Check the klt sim reports of a bi_t run and write the record.

    python3 -I collect.py <outdir> <klt-outdir> <spec/io-ring.md> <meta.txt>   full run
    python3 -I collect.py --probe KIND <outdir> <klt-rc>                       negative control

Full run: <klt-outdir>/<stem>/report.json for each of the 48 requests in
<outdir>/requests. Exit 0 only if every request exists, has all 15 corners (45 per deck and mode over the 3 DVDD values), every
corner passed, and every declared measurement is present and finite in every corner
(resistances and capacitances also > 0, times > 0). A failed measure fails the run:
no blank or NaN row is ever written. The comparison against the spec targets is
data; a target that is missed does not fail the run (these are reference values).

Negative control: judge the one probe run in <outdir> (probe-report.json, probe.stdout,
probe.stderr and requests/probe.json, as run.sh writes them; klt exited <klt-rc>).
Exit 3 only when the failure is the one KIND seeds, 0 when nothing failed, 2 for
anything else, which voids the control. The reason is on stderr. run.sh maps 3, 0, 2
to its own 1, 3, 2.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from gpio_common import (C_PAD_MAX, DVDD, EDGE_MAX, HYST_MIN, ILOAD, R_PULL,  # noqa: E402
                         VOH_DROP_MAX, VOL_MAX, VT_MINUS_FRAC_MIN, VT_PLUS_FRAC_MAX,
                         dvdd_nominal, finite, fmt, limitation, load, vlabel)

DECKS = ["vol", "voh", "edges", "pullup", "pulldown", "cap", "xfer_cs0", "xfer_cs1"]
MODES = ["5v", "3v3"]
EXPECT = {  # measurement names per deck
    "vol": ["vol"], "voh": ["voh", "voh_drop"], "edges": ["t_rise", "t_fall"],
    "pullup": ["r_pullup"], "pulldown": ["r_pulldown"], "cap": ["c_pad"],
    "xfer_cs0": ["vt_plus", "vt_minus", "hyst"], "xfer_cs1": ["vt_plus", "vt_minus", "hyst"],
}
POSITIVE = {"r_pullup", "r_pulldown", "c_pad", "t_rise", "t_fall", "vol"}
CORNERS = 45


def merged(kltout, deck, mode):
    """The three per-DVDD requests of (deck, mode) as one report with 45 corners."""
    out = {"corners": [], "environment": {}, "_parts": []}
    for v in DVDD[mode]:
        stem = f"{deck}_{mode}_{vlabel(v)}"
        rep = load(os.path.join(kltout, stem, "report.json"))
        if "_unreadable" in rep:
            out["_unreadable"] = f"{stem}: {rep['_unreadable']}"
            return out
        for c in rep.get("corners", []):
            c["params"] = {"dvdd": v}
        out["corners"] += rep.get("corners", [])
        e = rep.get("environment", {})
        out["environment"].setdefault("engine_version", e.get("engine_version"))
        out["_parts"].append((stem, (e.get("remote") or {}).get("job_id"), e.get("engine_host")))
    return out


def check_report(rep, names, ncorners, tag):
    """Return a list of problems for one report."""
    bad = []
    if "_unreadable" in rep:
        return [f"{tag}: report unreadable: {rep['_unreadable']}"]
    corners = rep.get("corners") or []
    if len(corners) != ncorners:
        bad.append(f"{tag}: {len(corners)} corners, expected {ncorners}")
    for c in corners:
        cid = c.get("corner_id")
        if c.get("status") != "pass":
            codes = [d.get("code") for d in c.get("diagnostics", [])]
            bad.append(f"{tag} {cid}: status {c.get('status')} {codes}")
            continue
        got = {m["name"]: m.get("value") for m in c.get("measurements", [])}
        for n in names:
            v = got.get(n)
            if not finite(v):
                bad.append(f"{tag} {cid}: measurement {n} missing or non-finite ({v!r})")
            elif n in POSITIVE and v <= 0:
                bad.append(f"{tag} {cid}: measurement {n} = {v} not > 0")
    return bad


def points(rep, name):
    out = []
    for c in rep["corners"]:
        for m in c["measurements"]:
            if m["name"] == name:
                out.append((c["corner_id"], c["params"]["dvdd"], m["value"]))
    return out


def worst(rep, name, key=lambda p: p[2], high=True):
    pts = points(rep, name)
    return (max if high else min)(pts, key=key)


def nominal(rep, name):
    for cid, dvdd, v in points(rep, name):
        if cid.startswith("typical/") and cid.endswith("/25C") and abs(dvdd - dvdd_nominal(rep["_mode"])) < 1e-9:
            return cid, v
    sys.exit(f"collect: no nominal point for {name}")


def table(reps):
    """One row per spec parameter and mode: foundry value at its binding corner."""
    rows = []
    for mode in MODES:
        iload = f"{ILOAD[mode] * 1e3:g} mA"
        vol_lim = VOL_MAX
        voh_lim = VOH_DROP_MAX[mode]
        rise_lim = EDGE_MAX[mode]
        hyst_lim = HYST_MIN[mode]
        r = {d: reps[(d, mode)] for d in DECKS}
        for d in DECKS:
            r[d]["_mode"] = mode
        cid, _, v = worst(r["vol"], "vol")
        rows.append((mode, f"VOL at {iload}", f"<= {vol_lim} V", fmt(v, "V"), "max", cid, v <= vol_lim))
        cid, _, v = worst(r["voh"], "voh_drop")
        rows.append((mode, f"VOH at {iload} (DVDD - VOH)", f"<= {voh_lim} V", fmt(v, "V"),
                     "max drop", cid, v <= voh_lim))
        cid, _, v = worst(r["edges"], "t_rise")
        rows.append((mode, "rise 10-90 % into 15 pF", f"<= {rise_lim * 1e9:g} ns", fmt(v, "s"),
                     "max", cid, v <= rise_lim))
        cid, _, v = worst(r["edges"], "t_fall")
        rows.append((mode, "fall 90-10 % into 15 pF", f"<= {rise_lim * 1e9:g} ns", fmt(v, "s"),
                     "max", cid, v <= rise_lim))
        for cs in (0, 1):
            x = r[f"xfer_cs{cs}"]
            cid, dvdd, v = worst(x, "vt_minus", key=lambda p: p[2] / p[1], high=False)
            lo = v / dvdd
            rows.append((mode, f"VIL as lower trip Vt-, CS={cs}",
                         f">= {VT_MINUS_FRAC_MIN:g}*DVDD (reads low up to {VT_MINUS_FRAC_MIN:g}*DVDD)",
                         f"{lo:.3f}*DVDD", "min", cid, lo >= VT_MINUS_FRAC_MIN))
            cid, dvdd, v = worst(x, "vt_plus", key=lambda p: p[2] / p[1])
            hi = v / dvdd
            rows.append((mode, f"VIH as upper trip Vt+, CS={cs}",
                         f"<= {VT_PLUS_FRAC_MAX:g}*DVDD (reads high from {VT_PLUS_FRAC_MAX:g}*DVDD)",
                         f"{hi:.3f}*DVDD", "max", cid, hi <= VT_PLUS_FRAC_MAX))
            cid, _, v = worst(x, "hyst", high=False)
            rows.append((mode, f"hysteresis, CS={cs}", f">= {hyst_lim} V", fmt(v, "V"),
                         "min", cid, v >= hyst_lim))
        for d, name, label in (("pullup", "r_pullup", "pull-up"), ("pulldown", "r_pulldown", "pull-down")):
            ncid, nv = nominal(r[d], name)
            lo = worst(r[d], name, high=False)
            hi = worst(r[d], name)
            rows.append((mode, f"{label} equivalent R (PAD at DVDD/2)",
                         f"{R_PULL[0] * 1e-3:g}-{R_PULL[1] * 1e-3:g} kohm at nominal",
                         f"{fmt(nv, 'ohm')} nominal; {fmt(lo[2], 'ohm')} .. {fmt(hi[2], 'ohm')} over the grid",
                         "nominal", ncid, R_PULL[0] <= nv <= R_PULL[1]))
        cid, _, v = worst(r["cap"], "c_pad")
        rows.append((mode, "PAD capacitance, input mode, 1 MHz", f"<= {C_PAD_MAX * 1e12:g} pF",
                     fmt(v, "F"), "max", cid, v <= C_PAD_MAX))
    return rows


def error_envelope(text):
    """klt's error envelope in text, if any: the first JSON object with an "error" object.
    klt prints it after any warning line, on stderr or on stdout depending on its version."""
    decoder = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch == "{":
            try:
                obj, _ = decoder.raw_decode(text, i)
            except ValueError:
                continue
            if isinstance(obj, dict) and isinstance(obj.get("error"), dict):
                return obj["error"]
    return None


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


#: What each negative control seeds and the failure klt reports for it, established on the
#: pinned toolchain (open_pdks c6d73a35, ngspice 47) with klt 0.8.0, 0.9.2 and 0.10.11, which
#: agree (2026-12-23, issues #292 and #295). A corner failure is (diagnostic codes, text each
#: message carries): the corner's diagnostics are exactly those codes. "refusal" is a request
#: klt refuses before running. bad-load is an operating point without a solution, that of a
#: 1e200 A load: 1e98 A, the largest current tried that still has one, gave 12.2 V, and the
#: 1 kA of the first seed 6.53 V.
SEEDED = {"bad-include": (("missing_include",), "does-not-exist.sp"),
          "bad-model-path": "refusal",
          "bad-measure": (("measurement",), None),
          "bad-load": (("timestep_too_small", "nonconvergence", "measurement", "analysis_aborted"), None)}


def probe(kind, out, klt_rc):
    """Negative-control verdict of the probe run in out, klt having exited klt_rc: 3 the
    failure KIND seeds, 0 nothing failed, 2 anything else. Says why on stderr."""
    rep = load(os.path.join(out, "probe-report.json"))
    request = load(os.path.join(out, "requests", "probe.json"))
    text = read(os.path.join(out, "probe.stdout")) + read(os.path.join(out, "probe.stderr"))

    def verdict(status, what):
        print(f"collect: negative control {kind} {what}", file=sys.stderr)
        return status

    if klt_rc == 0:
        if "_unreadable" in rep:
            return verdict(2, f"is void: klt exited 0 but its report is unreadable: {rep['_unreadable']}")
        names = [m["name"] for c in (rep.get("corners") or [])[:1] for m in c.get("measurements", [])]
        bad = check_report(rep, names or ["<none>"], 1, "probe")
        if bad:
            return verdict(2, "is void: klt exited 0 but its report does not pass: " + "; ".join(bad))
        return verdict(0, "did not fail: klt exited 0 and the corner passed")

    seed = SEEDED[kind]
    err = error_envelope(text)
    if seed == "refusal":
        lib = request.get("models", {}).get("lib")
        if not lib:
            return verdict(2, "is void: the probe request names no model library to match the refusal "
                              "against")
        if err is None:
            return verdict(2, f"is void: klt exited {klt_rc} without an error envelope, so not by the "
                              f"refusal {kind} seeds (a crash?)")
        if err.get("command") != "sim" or lib not in str(err.get("message")):
            return verdict(2, f"is void: klt exited {klt_rc} for another reason than the seeded model "
                              f"library {lib}: {err.get('message')}")
        return verdict(3, f"failed as it must: klt refused the request for its seeded model library: "
                          f"{err.get('message')}")
    if "_unreadable" in rep:
        return verdict(2, f"is void: klt exited {klt_rc} and left no readable report: {rep['_unreadable']}"
                          + (f"; klt says: {err.get('message')}" if err else ""))
    seeded, needle = seed
    corners = rep.get("corners") or []
    diags = [d for c in corners for d in c.get("diagnostics", [])]
    codes = [d.get("code") for d in diags]
    problems = []
    if len(corners) != 1:
        problems.append(f"{len(corners)} corners, expected the one")
    elif corners[0].get("status") != "error":
        problems.append(f"corner status {corners[0].get('status')}")
    if not codes or set(codes) != set(seeded):
        problems.append(f"diagnostics {codes}, expected exactly {list(seeded)}")
    if needle and any(needle not in str(d.get("message")) for d in diags):
        problems.append(f"no diagnostic names {needle}")
    if kind == "bad-measure" and len(diags) != len(request.get("measurements", [])):
        problems.append(f"{len(diags)} diagnostic(s) for {len(request.get('measurements', []))} measurement(s)")
    if problems:
        return verdict(2, f"is void: klt exited {klt_rc}, but not the way {kind} seeds: " + "; ".join(problems))
    return verdict(3, f"failed as it must: corner {corners[0].get('corner_id')} status error {codes}")


def main():
    if len(sys.argv) == 5 and sys.argv[1] == "--probe":
        if sys.argv[2] not in SEEDED:
            sys.exit(f"collect: --probe: unknown negative-control kind {sys.argv[2]!r}")
        sys.exit(probe(sys.argv[2], sys.argv[3], int(sys.argv[4])))
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    out, kltout, spec, meta = sys.argv[1:]
    problems, reps = [], {}
    for d in DECKS:
        for m in MODES:
            rep = merged(kltout, d, m)
            problems += check_report(rep, EXPECT[d], CORNERS, f"{d}_{m}")
            reps[(d, m)] = rep
    if problems:
        for p in problems[:40]:
            print("collect: FAIL: " + p, file=sys.stderr)
        print(f"collect: FAIL: {len(problems)} problem(s)", file=sys.stderr)
        sys.exit(1)

    with open(os.path.join(out, "results.tsv"), "w") as f:
        f.write("deck\tmode\tcorner_id\tmeasurement\tvalue\tunit\tdvdd\n")
        for (d, m), rep in reps.items():
            for c in rep["corners"]:
                for ms in c["measurements"]:
                    f.write(f"{d}\t{m}\t{c['corner_id']}\t{ms['name']}\t{ms['value']!r}\t"
                            f"{ms.get('unit', '')}\t{c['params']['dvdd']!r}\n")
    n_points = sum(len(r["corners"]) for r in reps.values())

    rows = table(reps)
    envs = []
    for (d, m), rep in sorted(reps.items()):
        for stem, job, host in rep["_parts"]:
            envs.append(f"- `{stem}`: job `{job}`, engine `{rep['environment'].get('engine_version')}`, "
                        f"host `{host}`")
    md = ["# gf180mcu_fd_io__bi_t versus the ratified GPIO electrical targets", "",
          "Reference values for the foundry cell, not results for this block. No ESD claim.", ""]
    md += [open(meta).read().strip(), ""]
    md += ["## Supply convention", "",
           "Foundry convention: `VDD` = `DVDD` (every logic device in `bi_t` is thick-oxide, so this is "
           "electrically consistent). This departs from the ratified spec, which holds core `VDD` at "
           "3.3 V while `DVDD` is 5 V; the level-shifter crossing is NOT exercised by this record.", "",
           "## Known limitation (quoted from spec/io-ring.md, section PVT corners)", "",
           "> " + limitation(spec).replace("\n", "\n> "), "",
           "## Grid", "",
           f"{len(reps) * 3} requests, {n_points} PVT points: process (typical, ff, ss, fs, sf) x "
           "-40/25/125 C x DVDD (4.5/5/5.5 V in 5 V mode; 2.97/3.3/3.63 V in 3.3 V mode). "
           "Pins: PDRV0=PDRV1=0, SL=0, PU=PD=0 unless the row says otherwise. "
           "Diode, resistor and MOS-capacitor sections follow typical/ff/ss; fs and sf use typical passives.", "",
           "## Comparison", "",
           "| Mode | Parameter | Target | Foundry (binding corner) | Binding | Corner | Meets target |",
           "|---|---|---|---|---|---|---|"]
    for mode, par, tgt, val, bind, cid, ok in rows:
        md.append(f"| {mode} | {par} | {tgt} | {val} | {bind} | `{cid}` | {'yes' if ok else 'NO'} |")
    md += ["", "Input thresholds: VIL/VIH are read from a slow PAD ramp up then down (Vt+ at the rising "
           "crossing of Y = DVDD/2, Vt- at the falling one). The rows use the receiver convention "
           "(reads low up to 0.3*DVDD means Vt- >= 0.3*DVDD; reads high from 0.7*DVDD means "
           "Vt+ <= 0.7*DVDD). The spec text does not state the convention; the raw Vt+/Vt- are in "
           "results.tsv. The corner ID repeats across the three DVDD requests of a deck and mode, so "
           "every `results.tsv` row carries its supply: the `dvdd` column is the DVDD in volts for "
           "that measurement. Hysteresis is compared in the Schmitt setting (CS=1); CS=0 is listed as "
           "measured.",
           "", "## Jobs", ""] + envs
    open(os.path.join(out, "record.md"), "w").write("\n".join(md) + "\n")
    print(f"collect: {len(reps) * 3} requests, {n_points} points, all finite; {sum(1 for r in rows if not r[-1])}"
          f" of {len(rows)} comparison rows miss their target (reference data, not a failure)")


if __name__ == "__main__":
    main()
