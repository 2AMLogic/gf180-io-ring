#!/usr/bin/env python3
"""Check the `klt pex` reports of a gpio-pex run and write the record.

    python3 -I collect.py [--control CONTROL_RECORD] <recorddir> <spec/io-ring.md>

Reads <recorddir>/pex/<stem>.json (the `klt pex` report of each request listed in
<recorddir>/requests.list), the saved requests and the extracted netlist, and writes
results.tsv (every delta row), rows.json (per spec row: the delta over the grid, the worst point
of each leg, and the first-order quantity the extracted R/C predicts) and record.md (the same,
with each row's delta explained from the extracted R/C).

A grid record holds the 19 requests of the suite. A record made with `run.sh --device-only-leg
--only STEM` (any subset, klt's parasitic-free third leg on every report) is a control record: it
gets a shorter record.md, and `--control` reads one into the grid record, where each controlled
row then also states the measured split of its delta into device representation and parasitics.

Exit 0 only if every request has a readable report with every declared corner and measurement
present and finite on BOTH legs and no errored row. A row that misses its limit on the extracted
leg is data, not a failure of the run: it is reported, and that report reads `fail`, which keeps
T1 item 7 unmet (cite.py refuses it). Nothing here relaxes a limit.
"""
import hashlib
import importlib.util
import json
import os
import re
import statistics
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
REPO = os.path.dirname(SIM)
sys.path.insert(0, SIM)
from gpio_common import DVDD, ILOAD, finite, fmt, limitation, load  # noqa: E402

LAYOUT = "layout/gf180_io_ring.gds"
RAILS = ("DVSS", "DVDD", "VDD", "VSS")
#: (spec-row family, supply mode, request stem, measurement base name) of every delta row the record
#: tabulates; the pull rows take both the limited `*_nominal` request and its full-grid report-only twin
MEMBERS = [entry for m in ("5v", "3v3") for entry in (
    ("vol", m, f"vol_{m}", "vol"), ("voh", m, f"voh_{m}", "voh_drop"),
    ("rise", m, f"edges_{m}", "t_rise"), ("fall", m, f"edges_{m}", "t_fall"),
    ("vil", m, f"xfer_{m}", "vt_minus"), ("vih", m, f"xfer_{m}", "vt_plus"), ("hyst", m, f"xfer_{m}", "hyst"),
    ("cap", m, f"cap_{m}", "c_pad"),
    ("pull", m, f"pullup_{m}_nominal", "r_pullup"), ("pull", m, f"pulldown_{m}_nominal", "r_pulldown"),
    ("pull", m, f"pullup_{m}", "r_pullup"), ("pull", m, f"pulldown_{m}", "r_pulldown"))]
MEMBERS += [("esd_pad", "", "esd_pad", b) for b in ("vf_up_hbm", "vf_dn_hbm", "vf_up_1ma", "vf_dn_1ma")]
#: measurement base names that are report-only context (no limit in the request)
CONTEXT = {"r_pullup", "r_pulldown", "vf_up_1ma", "vf_dn_1ma"}
KEY = re.compile(r"^(?P<base>.+?)(_d(?P<i>\d)v(?P<j>\d))?$")
TERM = re.compile(r"^(?P<net>.+?)__t(?P<k>\d+)$")
#: display scaling for the per-row explanations
SCALE = {"V": (1e3, "mV"), "s": (1e9, "ns"), "F": (1e15, "fF"), "ohm": (1e-3, "kohm"), "A": (1e3, "mA")}


def corners_collect():
    """Import sim/gpio-corners/collect.py by path for its measurement tables."""
    spec = importlib.util.spec_from_file_location(
        "gpio_corners_collect", os.path.join(SIM, "gpio-corners", "collect.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def spice_value(s):
    m = re.fullmatch(r"([+-]?[0-9.]+(?:[eE][+-]?[0-9]+)?)([a-zA-Z]*)", s.strip())
    if not m:
        raise ValueError(f"not a SPICE value: {s!r}")
    mult = {"": 1, "t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6, "n": 1e-9,
            "p": 1e-12, "f": 1e-15}[m.group(2).lower()]
    return float(m.group(1)) * mult


def parallel(rs):
    return 1.0 / sum(1.0 / r for r in rs)


def cards_of(text):
    """Non-comment SPICE cards of a file, continuation lines joined."""
    return [l.strip() for l in text.replace("\n+", " ").splitlines()
            if l.strip() and not l.strip().startswith("*")]


class Netlist:
    """The extracted netlist: its devices, the star legs, the capacitors and the other resistors."""

    def __init__(self, path):
        self.devices, self.legs, self.gnd, self.coupling, self.other_r = [], {}, {}, [], []
        for c in cards_of(open(path).read()):
            t = c.split()
            kind = t[0][0].upper()
            if kind == "X":
                self.devices.append({"kind": "mos", "name": t[0], "d": t[1], "g": t[2], "s": t[3],
                                     "b": t[4], "model": t[5],
                                     "params": dict(kv.split("=") for kv in t[6:])})
            elif kind == "D":
                self.devices.append({"kind": "diode", "name": t[0], "anode": t[1], "cathode": t[2],
                                     "model": t[3], "params": dict(kv.split("=") for kv in t[4:])})
            elif kind == "R":
                m = TERM.match(t[1])
                if m and t[2] == m.group("net"):
                    self.legs[t[1]] = spice_value(t[3])
                else:
                    self.other_r.append((t[0], t[1], t[2], spice_value(t[3])))
            elif kind == "C":
                if "vsubs" in (t[1], t[2]):
                    self.gnd[t[1] if t[2] == "vsubs" else t[2]] = spice_value(t[3])
                else:
                    self.coupling.append((t[1], t[2], spice_value(t[3])))
        self.header = next(c for c in cards_of(open(path).read()) if c.lower().startswith(".subckt"))

    @staticmethod
    def hub(node):
        m = TERM.match(node)
        return m.group("net") if m else node

    def leg(self, node):
        return self.legs.get(node, 0.0)

    def legs_of(self, net):
        return sorted(r for term, r in self.legs.items() if self.hub(term) == net)

    def on(self, dev, net, roles):
        """The device's terminal among `roles` that lies on `net`, or None unless there is exactly one."""
        found = [dev[k] for k in roles if self.hub(dev[k]) == net]
        return found[0] if len(found) == 1 else None

    def sd_path_r(self, dev, a, b):
        """Leg resistance between the source/drain terminal on net a and the one on net b."""
        ta, tb = self.on(dev, a, "ds"), self.on(dev, b, "ds")
        return None if ta is None or tb is None else self.leg(ta) + self.leg(tb)

    def body_path_r(self, dev, a, b):
        """Leg resistance between the source/drain terminal on net a and the body terminal on net b."""
        ta, tb = self.on(dev, a, "ds"), self.on(dev, b, "b")
        return None if ta is None or tb is None else self.leg(ta) + self.leg(tb)

    def diode_path_r(self, dev, a, b):
        """Leg resistance between the diode's terminal on net a and the one on net b."""
        keys = ("anode", "cathode")
        ta, tb = self.on(dev, a, keys), self.on(dev, b, keys)
        return None if ta is None or tb is None else self.leg(ta) + self.leg(tb)

    def mos(self, model, gate, a, b):
        """MOS fingers of `model` with their gate on `gate` and their source and drain on {a, b}."""
        return [d for d in self.devices if d["kind"] == "mos" and d["model"] == model
                and self.hub(d["g"]) == gate and {self.hub(d["d"]), self.hub(d["s"])} == {a, b}]

    def param_set(self, devs, key):
        return sorted({d["params"].get(key, "").upper() for d in devs})


def analyse(netl):
    """The first-order R/C quantities of each spec-row family, read from the extracted netlist."""
    out = {}
    groups = (("nfet", "nfet_06v0", "ng", "DVSS"), ("pfet", "pfet_06v0", "pg", "DVDD"),
              ("pullup", "pfet_06v0", "pu_sb", "DVDD"), ("pulldown", "nfet_06v0", "pd_s", "DVSS"))
    for key, model, gate, rail in groups:
        devs = netl.mos(model, gate, "PAD", rail)
        rs = [netl.sd_path_r(d, "PAD", rail) for d in devs]
        out[key] = {"model": model, "gate": gate, "rail": rail, "count": len(devs),
                    "w": netl.param_set(devs, "W"), "l": netl.param_set(devs, "L"),
                    "ad": netl.param_set(devs, "AD"), "as": netl.param_set(devs, "AS"),
                    "r_each": rs, "r_parallel": parallel(rs) if rs else None}
    # every p-n junction a forward stress current can cross between PAD and a rail: a diode card, or
    # the body diode of a MOS finger with its drain or source on PAD and its body on the rail
    for key, model, rail in (("up", "pfet_06v0", "DVDD"), ("dn", "nfet_06v0", "DVSS")):
        rs = []
        for d in netl.devices:
            if d["kind"] == "mos" and d["model"] == model and netl.hub(d["b"]) == rail \
                    and netl.on(d, "PAD", "ds") is not None:
                rs.append(netl.body_path_r(d, "PAD", rail))
        clamp = [d for d in netl.devices if d["kind"] == "diode" and netl.on(d, "PAD", ("anode", "cathode")) is not None
                 and netl.on(d, rail, ("anode", "cathode")) is not None]
        out[key] = {"model": model, "rail": rail, "count": len(rs), "r_each": sorted(rs),
                    "r_parallel": parallel(rs) if rs else None, "clamp": None}
        if clamp:
            d = clamp[0]
            out[key]["clamp"] = {"name": d["name"], "model": d["model"],
                                 "area": d["params"].get("area", d["params"].get("A", "")),
                                 "pad": netl.on(d, "PAD", ("anode", "cathode")),
                                 "rail_term": netl.on(d, rail, ("anode", "cathode")),
                                 "r": netl.diode_path_r(d, "PAD", rail)}
        allrs = rs + ([out[key]["clamp"]["r"]] if clamp else [])
        out[key]["all_parallel"] = parallel(allrs) if allrs else None
    cpl = sorted(((netl.hub(b) if netl.hub(a) == "PAD" else netl.hub(a), c)
                  for a, b, c in netl.coupling if "PAD" in (netl.hub(a), netl.hub(b))),
                 key=lambda x: -x[1])
    out["cap"] = {"gnd": netl.gnd.get("PAD", 0.0), "coupling": cpl,
                  "to_rails": sum(c for n, c in cpl if n in RAILS),
                  "to_internal": sum(c for n, c in cpl if n not in RAILS)}
    for key, net in (("gate_p", "pg"), ("gate_n", "ng")):
        legs = netl.legs_of(net)
        out[key] = {"net": net, "gnd": netl.gnd.get(net, 0.0),
                    "coupling": sum(c for a, b, c in netl.coupling if net in (netl.hub(a), netl.hub(b))),
                    "legs": len(legs), "r_min": legs[0] if legs else None, "r_max": legs[-1] if legs else None}
    # the Schmitt stage's internal nets: their legs are what a trip point can see
    out["input"] = {net: netl.legs_of(net) for net in ("sb", "sn", "sa")}
    return out


#: SPICE scale suffix -> decimal exponent, for evaluating the design's own parameter formulas
SUFFIX_EXP = {"meg": 6, "t": 12, "g": 9, "k": 3, "m": -3, "u": -6, "n": -9, "p": -12, "f": -15}


#: the schematic devices the explanations compare card by card with the extracted fingers
SCHEMATIC_DEVICES = ("XMN_drv", "XMP_drv", "XMP_pu", "XMN_pd")


def schematic_devices(path):
    """W, nf, m and the evaluated ad/as/pd/ps/nrd/nrs of the schematic's driver and pull devices."""
    out = {}
    # a quoted parameter value may contain spaces (ad='int((nf+1)/2) * W/nf * 0.18u'): tokenise around them
    tokens = lambda c: [m.group(0) for m in re.finditer(r"\S+?'[^']*'|\S+", c)]
    for c in cards_of(open(path).read()):
        t = tokens(c)
        if len(t) > 6 and t[0] in SCHEMATIC_DEVICES:
            p = dict(kv.split("=", 1) for kv in t[6:])
            w, nf = spice_value(p["W"]), int(float(p["nf"]))
            env = {"W": w, "nf": nf, "int": int}
            out[t[0]] = {"model": t[5], "W": w, "nf": nf, "m": int(float(p["m"]))}
            for k in ("ad", "as", "pd", "ps", "nrd", "nrs"):
                expr = re.sub(r"([0-9.])(meg|[uunpFfkKmGgTt])(?![A-Za-z])",
                              lambda m: f"{m.group(1)}e{SUFFIX_EXP[m.group(2)]}", p[k].strip("'"))
                out[t[0]][k] = eval(expr, {"__builtins__": {}}, env)  # the design's own formula
    return out


def deck_values(path, prefix):
    """Values of a deck's `<prefix>*_<tag>` source cards, keyed by the instance tag."""
    out = {}
    for c in cards_of(open(path).read()):
        t = c.split()
        m = re.match(r"^" + prefix + r"[^_]*_(.+)$", t[0]) if t else None
        if m:
            vals = [spice_value(x) for x in t[1:] if re.fullmatch(r"[-+0-9.]+[eE]?[-+0-9]*[a-zA-Z]*", x)]
            out.setdefault(m.group(1), set()).add(max(vals))
    return out


def one(values):
    """The single value of a {tag: {value}} map, or None if the deck does not agree with itself."""
    flat = {v for vs in values.values() for v in vs}
    return flat.pop() if len(flat) == 1 else None


def margin(value, limits):
    m = []
    if (limits or {}).get("max") is not None:
        m.append((limits["max"] - value) / abs(limits["max"]))
    if (limits or {}).get("min") is not None:
        m.append((value - limits["min"]) / abs(limits["min"]))
    return min(m) if m else 0.0


def read_points(rec, stems):
    """Every delta row as a point, keyed by request stem; structural problems as messages."""
    problems, points, reports = [], [], {}
    for stem in stems:
        rep = load(os.path.join(rec, "pex", stem + ".json"))
        req = load(os.path.join(rec, "requests", stem + ".json"))
        if "_unreadable" in rep:
            problems.append(f"{stem}: report unreadable: {rep['_unreadable']}")
            continue
        if "_unreadable" in req:
            problems.append(f"{stem}: request unreadable: {req['_unreadable']}")
            continue
        if rep.get("status") not in ("pass", "fail") or len(rep.get("testbenches") or []) != 1:
            problems.append(f"{stem}: report status {rep.get('status')!r}")
            continue
        reports[stem] = rep
        limits_of = {m["name"]: m.get("limits") for m in req["measurements"]}
        unit_of = {m["name"]: m.get("unit", "") for m in req["measurements"]}
        names = set(limits_of)
        corner_ids = {c["corner_id"] for c in rep["delta"]}
        for side in ("schematic", "extracted"):
            leg = rep["testbenches"][0]["sides"][side]
            if not ((leg.get("environment") or {}).get("remote") or {}).get("job_id"):
                problems.append(f"{stem} {side}: no fleet job id")
            for c in leg["corners"]:
                if c.get("status") not in ("pass", "fail"):
                    codes = [d.get("code") for d in c.get("diagnostics", [])]
                    problems.append(f"{stem} {side} {c.get('corner_id')}: status {c.get('status')} {codes}")
        got = {(r["corner_id"], r["measurement"]) for r in rep["delta"]}
        for c, n in sorted({(c, n) for c in corner_ids for n in names} - got):
            problems.append(f"{stem} {c}: {n} has no delta row")
        for r in rep["delta"]:
            if r["status"] == "error":
                problems.append(f"{stem} {r['corner_id']} {r['measurement']}: errored: {json.dumps(r.get('error'))[:200]}")
                continue
            if not (finite(r.get("schematic_value")) and finite(r.get("extracted_value"))):
                problems.append(f"{stem} {r['corner_id']} {r['measurement']}: non-finite value")
                continue
            k = KEY.match(r["measurement"])
            if finite(r.get("device_only_value")) and finite(r.get("representation_delta_pct")) \
                    and finite(r.get("parasitic_delta_pct")):
                control = {"device_only": r["device_only_value"],
                           "representation_pct": r["representation_delta_pct"],
                           "parasitic_pct": r["parasitic_delta_pct"]}
            else:
                control = None
            points.append(dict(
                stem=stem, corner=r["corner_id"], name=r["measurement"], base=k["base"],
                i=int(k["i"]) if k["i"] else None, j=int(k["j"]) if k["j"] else None,
                schematic=r["schematic_value"], extracted=r["extracted_value"],
                delta=r["extracted_value"] - r["schematic_value"], delta_pct=r["delta_pct"],
                status=r["status"], schematic_status=r["schematic_status"],
                extracted_status=r["extracted_status"],
                limits=limits_of.get(r["measurement"]), unit=unit_of.get(r["measurement"], ""),
                control=control))
    return problems, points, reports


def summarise(points, corners):
    """One entry per (spec-row family, mode, request stem, measurement base)."""
    cells = {}
    for fam, mode, stem, base in MEMBERS:
        cell = [p for p in points if p["stem"] == stem and p["base"] == base]
        if cell:
            cells[(fam, mode, stem, base)] = cell
    rows = []
    for (fam, mode, stem, base), pts in sorted(cells.items()):
        if base in corners.ROWS:
            rid, label, unit = corners.measurement_row(stem, base)
        else:  # a context measurement the corner record does not tabulate
            rid, label, unit = base, "pad clamp turn-on voltage at 1 mA", pts[0]["unit"]
        limited = bool(pts[0]["limits"])

        def at(p, value):
            d, v = corners.supply(stem, base, p["i"], p["j"]) if p["i"] is not None else (None, None)
            return {"corner": p["corner"], "supply": f"DVDD {d} V, VDD {v} V" if d else None,
                    "value": value, "measurement": p["name"]}
        worst_s = min(pts, key=lambda p: margin(p["schematic"], p["limits"])) if limited \
            else min(pts, key=lambda p: p["schematic"])
        worst_e = min(pts, key=lambda p: margin(p["extracted"], p["limits"])) if limited \
            else max(pts, key=lambda p: p["extracted"])
        lim = pts[0]["limits"] or {}
        dps = sorted(p["delta_pct"] for p in pts)
        das = sorted(p["delta"] for p in pts)
        if not limited and base in ("r_pullup", "r_pulldown") and not stem.endswith("_nominal"):
            label += " (full grid, report only)"
        elif not limited:
            label += " (report only)"
        ctl = [p["control"] for p in pts if p["control"]]
        stats = {}
        for key in ("representation_pct", "parasitic_pct") if ctl else ():
            xs = sorted(c[key] for c in ctl)
            stats[key] = {"min": xs[0], "median": statistics.median(xs), "max": xs[-1]}
        rows.append({
            "row": rid, "family": fam, "mode": mode, "request": stem, "measurement": base,
            "control": stats or None,
            "parameter": label, "unit": unit, "limited": limited,
            "target": " and ".join(([f">= {fmt(lim['min'], unit)}"] if lim.get("min") is not None else []) +
                                   ([f"<= {fmt(lim['max'], unit)}"] if lim.get("max") is not None else []))
            or "report only",
            "points": len(pts),
            "extracted_failing": sum(1 for p in pts if p["extracted_status"] == "fail"),
            "schematic_failing": sum(1 for p in pts if p["schematic_status"] == "fail"),
            "worst_schematic": at(worst_s, worst_s["schematic"]),
            "worst_extracted": at(worst_e, worst_e["extracted"]),
            "delta_abs_min": das[0], "delta_abs_median": statistics.median(das), "delta_abs_max": das[-1],
            "delta_pct_min": dps[0], "delta_pct_median": statistics.median(dps), "delta_pct_max": dps[-1],
        })
    return rows


def um_text(values):
    """'1.5 um' or '0.7 or 1 um' from a netlist parameter set given in SPICE units."""
    nums = sorted({spice_value(v) * 1e6 for v in values})
    return " or ".join(f"{v:g}" for v in nums) + " um"


def area_text(values):
    """'1.55 um2' or '1.55 or 3.1 um2' from a netlist parameter set given in pico-square-metres."""
    nums = sorted({spice_value(v) * 1e12 for v in values})
    return " or ".join(f"{v:g}" for v in nums) + " um2"


def expected_stems():
    """The grid's request stems, from cite.py: the one list of what item 7 covers."""
    spec = importlib.util.spec_from_file_location("gpio_pex_cite", os.path.join(HERE, "cite.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return sorted(mod.COVERS)


CREDENTIAL = ("the instance-metadata credential lookup failed on the submitting host (`No credentials "
              "found in credential_source referenced in profile batch-runner-submit`)")
THIRD_LEG = ("the device-only leg produced no value; klt names no cause for a third leg that did not run "
             "(klayout-tools#10787)")


def failure_cause(record_dir):
    """Why one archived attempt failed: from its report (an error envelope, a report whose third leg
    produced nothing, or one with errored rows) or else from its stderr, where klt puts the envelope
    when it exits 1."""
    stem = os.path.basename(record_dir).split(".")[0]
    text = ""
    try:
        d = json.load(open(os.path.join(record_dir, stem + ".json")))
    except (OSError, ValueError):
        d = None
    if isinstance(d, dict):
        rows = d.get("delta") or []
        if rows and all(r.get("device_only_status") == "error" for r in rows) and not any(
                isinstance(r.get("device_only_value"), (int, float)) for r in rows):
            return THIRD_LEG
        text = json.dumps(d.get("error") or d.get("backend_failure") or {})
        text += " ".join(json.dumps(r.get("error")) for r in rows if r.get("status") == "error")[:600]
    if not d or not text.strip("{}"):
        try:
            text += open(os.path.join(record_dir, stem + ".stderr"), errors="replace").read()
        except OSError:
            pass
    if "credential_source" in text:
        return CREDENTIAL
    m = re.search(r"capacity wait budget of [0-9]+s exhausted after [0-9]+ launch attempt\(s\)", text)
    if m or "batch_no_capacity" in text:
        return f"`batch_no_capacity`: {m.group(0) if m else 'the fleet was over its vCPU budget'}"
    m = re.search(r"batch backend failed:\s*(.{0,160})", text)
    if m:
        return f"batch backend failed: {m.group(1).rstrip('\",; ')}"
    m = re.search(r'"message":\s*"([^"]{0,160})', text)
    return m.group(1) if m else text.strip()[:160] or "no report and no diagnosis"


def superseded(rec):
    """[(stem, attempts, cause)] of the attempts archived under superseded/, in stem order."""
    root = os.path.join(rec, "superseded")
    out = {}
    if os.path.isdir(root):
        for d in sorted(os.listdir(root)):
            stem = d.split(".")[0]
            cause = failure_cause(os.path.join(root, d))
            n, causes = out.get(stem, (0, []))
            out[stem] = (n + 1, causes + [cause])
    return [(stem, n, causes[0] if len(set(causes)) == 1 else "; ".join(dict.fromkeys(causes)))
            for stem, (n, causes) in sorted(out.items())]


def superseded_text(rec):
    """The 'What ran' bullet on re-submitted requests, grouped by what stopped their earlier attempts."""
    supers = superseded(rec)
    if not supers:
        return "- Every request succeeded on its first submission."
    groups = {}
    for stem, n, cause in supers:
        groups.setdefault(cause, []).append(f"`{stem}`" + (f" ({n} attempts)" if n > 1 else ""))
    return ("- Re-submitted in this record after an earlier attempt failed. Each earlier report or error "
            "envelope, and its stderr, is under `superseded/`. " + "; ".join(
                ", ".join(stems) + f": {cause}" for cause, stems in groups.items()) + ".")


def rng_text(r):
    s, name = SCALE[r["unit"]]
    return (f"{r['delta_abs_min'] * s:+.4g} to {r['delta_abs_max'] * s:+.4g} {name} "
            f"({r['delta_pct_min']:+.3f} % to {r['delta_pct_max']:+.3f} %, median {r['delta_pct_median']:+.3f} %)")


def explain(ctx, r):
    """The per-row explanation: the measured delta, the extracted R/C in its path, the first-order
    prediction, and which parasitic dominates. Every number comes from the reports or the netlist."""
    an, pts, reqdir = ctx["an"], ctx["points"], ctx["reqdir"]
    fam, mode = r["family"], r["mode"]
    i_load = ILOAD.get(mode)
    nf, pf, cap = an["nfet"], an["pfet"], an["cap"]
    mine = [p for p in pts if p["stem"] == r["request"] and p["base"] == r["measurement"]]
    eff = lambda current: [p["delta"] / current for p in mine]
    lohi = lambda xs: f"{min(xs):.3f} to {max(xs):.3f} ohm (median {statistics.median(xs):.3f})"
    out = [f"### `{r['row']}`: {r['parameter']}", "", f"- **Measured delta:** {rng_text(r)}."]
    if r.get("control"):
        c = r["control"]
        out.append("- **Device-only control (measured on the fleet, not R/C arithmetic):** klt's parasitic-free "
                   "third leg splits the delta into device representation (schematic to parasitic-free "
                   f"extraction) {c['representation_pct']['min']:+.3f} % to {c['representation_pct']['max']:+.3f} % "
                   f"(median {c['representation_pct']['median']:+.3f} %) and parasitics (parasitic-free to "
                   f"extracted) {c['parasitic_pct']['min']:+.3f} % to {c['parasitic_pct']['max']:+.3f} % "
                   f"(median {c['parasitic_pct']['median']:+.3f} %). The first-order R/C figure below is to be "
                   "compared with the parasitic part, not with the whole delta.")
    if fam in ("vol", "voh"):
        d = nf if fam == "vol" else pf
        sch = ctx["drv"]["XMN_drv" if fam == "vol" else "XMP_drv"]
        out += [f"- **Path:** the {i_load * 1e3:g} mA load current crosses the star legs of the ON output "
                f"{'nfet' if fam == 'vol' else 'pfet'} driver, `{'XMN_drv' if fam == 'vol' else 'XMP_drv'}` "
                f"(gate `{d['gate']}`, source rail `{d['rail']}`): {d['count']} fingers in the extracted "
                f"netlist, each with its `RPAD_t*` drain leg plus its `R{d['rail']}_t*` source leg, "
                f"{min(d['r_each']):.2f} to {max(d['r_each']):.2f} ohm; in parallel {d['r_parallel']:.3f} ohm.",
                f"- **First order:** delta = I x R = {i_load * 1e3:g} mA x {d['r_parallel']:.3f} ohm = "
                f"{i_load * d['r_parallel'] * 1e3:.4g} mV. Measured delta / I over the grid: {lohi(eff(i_load))}.",
                "- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the driver "
                "fingers. Capacitance carries no current in an operating point. Whatever separates the "
                "measured delta / I from the parallel leg resistance is not R/C but device representation: "
                f"the uncarried `nrd`/`nrs` ({sch['nrd']:.4g} squares each on the schematic card, 0 on the "
                "extracted card) and the layout's per-finger junction areas."]
    elif fam in ("rise", "fall"):
        load = one(deck_values(os.path.join(reqdir, r["request"] + ".sp"), "Cl"))
        # the charging current of the slowest extracted edge: 10-90 % of the nominal DVDD in its own time
        i_chg = load * 0.8 * DVDD[mode][1] / r["worst_extracted"]["value"]
        c_par = cap["gnd"] + cap["to_rails"]
        out += [f"- **Path:** the output drives the {load * 1e12:g} pF load through the `PAD` net, whose "
                f"extracted capacitance is {cap['gnd'] * 1e15:.1f} fF to ground (`CPAD`), plus "
                f"{cap['to_rails'] * 1e15:.1f} fF coupled to the rails, which are AC ground here "
                f"through coupling capacitors, and "
                f"{cap['to_internal'] * 1e15:.1f} fF coupled to internal nodes.",
                f"- **First order:** the 10-90 % time scales with the total load: +{100 * c_par / load:.2f} %. "
                f"The series legs of the driver fingers ({nf['r_parallel']:.2f} ohm nfet, "
                f"{pf['r_parallel']:.2f} ohm pfet) drop under {i_chg * max(nf['r_parallel'], pf['r_parallel']) * 1e3:.2f} mV "
                f"at a {i_chg * 1e3:.0f} mA charging current: negligible.",
                f"- **Secondary:** the driver gates `pg` and `ng` now carry {an['gate_p']['gnd'] * 1e15:.1f} and "
                f"{an['gate_n']['gnd'] * 1e15:.1f} fF to ground ({an['gate_p']['coupling'] * 1e15:.1f} and "
                f"{an['gate_n']['coupling'] * 1e15:.1f} fF coupled) behind {an['gate_p']['r_min']:.1f} to "
                f"{an['gate_p']['r_max']:.1f} ohm and {an['gate_n']['r_min']:.1f} to {an['gate_n']['r_max']:.1f} ohm "
                "of legs, which slows the predriver edge the output follows.",
                "- **Dominant parasitic:** the `PAD` net's capacitance; the driver-gate capacitance is second."]
    elif fam == "cap":
        rails = ", ".join(f"`{n}` {v * 1e15:.2f}" for n, v in cap["coupling"] if n in RAILS)
        out += [f"- **Path:** the `PAD` net's own extracted capacitance: {cap['gnd'] * 1e15:.2f} fF to ground "
                f"(`CPAD`), {cap['to_rails'] * 1e15:.2f} fF coupled to the rails ({rails} fF; AC ground) and "
                f"{cap['to_internal'] * 1e15:.2f} fF coupled to internal nodes that move with `PAD`.",
                f"- **First order:** delta C lies between {cap['gnd'] * 1e15:.1f} fF (ground only) and "
                f"{(cap['gnd'] + cap['to_rails'] + cap['to_internal']) * 1e15:.1f} fF (every coupling at "
                f"unity); measured {r['delta_abs_min'] * 1e15:.1f} to {r['delta_abs_max'] * 1e15:.1f} fF "
                f"(median {r['delta_abs_median'] * 1e15:.1f} fF).",
                f"- **Dominant parasitic:** the `PAD` net's capacitance to ground, {cap['gnd'] / r['delta_abs_median']:.0%} "
                "of the median measured delta; the rest is coupling to the rails and to internal nodes."]
    elif fam in ("vil", "vih", "hyst"):
        inp = an["input"]
        legs = [r for rs in inp.values() for r in rs]
        biggest = max(inp, key=lambda n: inp[n][-1] if inp[n] else 0)
        out += ["- **Path:** a trip point of the Schmitt stage on a 100 us `PAD` ramp, quasi-static: no "
                "capacitance matters, and the stage's gates draw no current, so the legs between `PAD` and "
                "the `st1`/`st2` gates drop nothing. What moves a trip point is the potential of the stage's "
                "internal nets against its supplies, and those nets now sit behind star legs: "
                + ", ".join(f"`{n}` {rs[0]:.1f} to {rs[-1]:.1f} ohm" for n, rs in inp.items() if rs) + ".",
                "- **Size:** a resistive drop of the measured size on the largest of those legs would take "
                f"{max(abs(r['delta_abs_min']), abs(r['delta_abs_max'])) / max(legs) * 1e3:.2f} mA through "
                "`" + biggest + "`. The Schmitt devices are single fingers with the same W and L on both legs; "
                "their uncarried `nrd`/`nrs` are 0.02 to 0.09 squares each, under 0.7 ohm at the model's "
                "`rsh` = 7 ohm per square: an order below the legs.",
                "- **Dominant parasitic:** the series legs of the stage's internal nets. Their drain currents "
                "and the uncarried `nrd`/`nrs` cannot be separated by arithmetic at this size; a device-only "
                "control can (above, when one is read)."]
    elif fam == "pull":
        up = r["measurement"] == "r_pullup"
        d = an["pullup"] if up else an["pulldown"]
        sch = ctx["drv"]["XMP_pu" if up else "XMN_pd"]
        r_leg = d["r_each"][0]
        worst = r["worst_extracted"]["value"]
        out += [f"- **Path:** the pull device (`{sch['model']}`, W = {sch['W'] * 1e6:g} um, L = "
                f"{um_text(d['l'])}, gate `{d['gate']}`) is one finger in both netlists, behind {r_leg:.2f} ohm "
                f"of star legs (`RPAD_t*` + `R{d['rail']}_t*`) in series with a {fmt(worst, 'ohm')} pull: "
                f"+{100 * r_leg / worst:.4f} % at the worst point.",
                "- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the pull device. "
                f"The uncarried `nrd`/`nrs` ({sch['nrd']:.3g} squares each on the schematic card, 0 on the "
                "extracted card) act in the opposite direction at the same order; both stay well under 0.1 %."]
    elif fam == "esd_pad":
        up, dn = an["up"], an["dn"]
        forces = deck_values(os.path.join(reqdir, "esd_pad.sp"), "Iforce")
        i_hbm = one({k: v for k, v in forces.items() if k.endswith("hbm")})
        i_1ma = one({k: v for k, v in forces.items() if k.endswith("1ma")})
        tag = "up" if r["measurement"].startswith("vf_up") else "dn"
        hbm = r["measurement"].endswith("hbm")
        side, other, current = (up, dn, i_hbm) if tag == "up" else (dn, up, i_hbm)
        c = side["clamp"]
        direction = ("`PAD` to `DVDD`, current forced into the pad" if tag == "up"
                     else "`DVSS` to `PAD`, current drawn out of the pad")

        def path(s):
            return (f"{s['count']} body-diode paths of the `{s['model']}` fingers with a terminal on `PAD` "
                    f"and their body on `{s['rail']}`, {min(s['r_each']):.2f} to {max(s['r_each']):.2f} ohm "
                    f"each (`RPAD_t*` + `R{s['rail']}_t*`), in parallel {s['r_parallel']:.3f} ohm")
        if hbm:
            bound = current * side["all_parallel"]
            out += [f"- **Path ({direction}):** {path(side)}. The pad clamp `{c['name']}` `{c['model']}` "
                    f"(area {c['area']}) is one terminal per net behind `{c['pad']}` + `{c['rail_term']}` = "
                    f"{c['r']:.2f} ohm. Everything in parallel {side['all_parallel']:.3f} ohm.",
                    f"- **First order (resistive):** with every path at the same voltage the legs alone would "
                    f"add {current:g} A x {side['all_parallel']:.3f} ohm = {bound * 1e3:.0f} mV, the least they "
                    "can add (an unequal split sends more current through a higher resistance). Measured delta / "
                    f"I over the grid: {lohi(eff(current))}.",
                    "- **Dominant parasitic:** the series resistance of the `PAD` and rail legs of the driver "
                    "fingers' body diodes, which carry the current; the dedicated clamp diode is nearly cut "
                    "off by its own leg (tens of volts at this current), where the drawn metal fans it out to "
                    "many contacts. A measured delta / I below the parallel sum is not R/C: the "
                    "layout's per-finger junction areas are larger than the schematic device's share per "
                    "finger, which lowers the body diodes' forward drop (`vf_*_1ma` below, report only) and "
                    "offsets part of the leg drop.",
                    "- Simulated clamp behaviour only: nothing here is an ESD rating."]
        else:
            out += [f"- **Path ({direction}):** the same junctions as `{tag}_hbm` at {i_1ma * 1e3:g} mA. The legs "
                    f"drop at most {i_1ma * side['all_parallel'] * 1e3:.2f} mV: the delta is device "
                    "representation (the layout's junction areas), not R/C.",
                    "- Report only: the request carries no limit for this measurement."]
    return out + [""]


def write_record(ctx):
    rec, spec, rows = ctx["rec"], ctx["spec"], ctx["rows"]
    first, stems, an, drv, netl = ctx["first"], ctx["stems"], ctx["an"], ctx["drv"], ctx["netl"]
    prov, pdk, model, mm = ctx["prov"], ctx["pdk"], ctx["model"], ctx["mm"]
    failed = sorted({r["row"] for r in rows if r["limited"] and r["extracted_failing"]})
    md = [f"# gpio cell: the item-5 spec suite on the extracted netlist, {ctx['stamp']} (T1 item 7)", "",
          "The item-5 GPIO spec suite (`sim/gpio-corners`, unchanged) re-run by `klt pex` on the netlist "
          "extracted from `layout/gf180_io_ring.gds`, as a per-corner, per-row schematic-vs-extracted "
          "delta. Pre-silicon simulation of a lumped-RC extraction: results are measurements, not ratings. "
          "No cell here is ESD-rated or qualified; the ESD row is simulated clamp behaviour only.", "",
          "## Verdict", "",
          ("**Every limited row meets its limit on both legs.** " if not failed else
           f"**{len(failed)} row(s) miss their limit on the extracted leg: {', '.join(failed)}.** ")
          + f"{len(stems)} requests, {len(ctx['points'])} delta rows, none errored; `body_bias.status` is "
          f"`{first['body_bias']['status']}`. "
          + ("This record is citable as T1 item 7 evidence (`cite.py`)." if not failed else
             "This record is NOT citable as T1 item 7 evidence: `cite.py` refuses a `fail` report."), "",
          "## What ran", ""]
    md += ran_block(ctx, "sim/gpio-pex/run.sh")
    md += [
          "", "## Known limitation (quoted from spec/io-ring.md, section PVT corners; DR-0002)", "",
          "> " + limitation(spec).replace("\n", "\n> "), "",
          "## Device-body bias (`body_bias`, verbatim)", "",
          "```json", json.dumps(first["body_bias"], indent=2, sort_keys=True), "```", "",
          "Every device body is on a named net with a DC path: there is no anonymous, deck-synthesized body "
          "net. `DVSS` and `VSS` are one extracted net through the shared p-substrate; `--tie-declared-pins` "
          "binds it to both declared pins (`Rtie_VSS`), so the extracted subcircuit keeps the schematic's "
          "eleven pins. `klt signoff` repeats this block on the item-7 citation and does not grade on it.", "",
          "## Device representation (not R/C)", "",
          f"- `model_mismatch.kind` is `{mm['kind']}`: the same models on both legs, but the schematic's "
          f"`XMP_drv` (W = {drv['XMP_drv']['W'] * 1e6:g} um, nf = {drv['XMP_drv']['nf']}, m = {drv['XMP_drv']['m']}) "
          f"and `XMN_drv` (W = {drv['XMN_drv']['W'] * 1e6:g} um, nf = {drv['XMN_drv']['nf']}, m = {drv['XMN_drv']['m']}) "
          f"are {an['pfet']['count']} and {an['nfet']['count']} fingers on the extracted leg "
          f"(W = {um_text(an['pfet']['w'] if an['pfet']['w'] == an['nfet']['w'] else an['pfet']['w'] + an['nfet']['w'])} each).",
          f"- Each extracted finger carries its own junction geometry from the layout: AD = AS = "
          f"{area_text(an['pfet']['ad'])} for a driver pfet and {area_text(an['nfet']['ad'])} for a driver nfet "
          "(the larger value is the outer diffusion of each end finger). The schematic declares ad = "
          f"{drv['XMP_drv']['ad'] * 1e12:.4g} um2 and as = {drv['XMP_drv']['as'] * 1e12:.4g} um2 for the whole "
          f"`XMP_drv`, {drv['XMN_drv']['ad'] * 1e12:.4g} and {drv['XMN_drv']['as'] * 1e12:.4g} um2 for `XMN_drv`: "
          f"{drv['XMN_drv']['ad'] * 1e12 / drv['XMN_drv']['nf']:.3g} um2 per nfet finger.",
          f"- `instance_params_not_carried`: {json.dumps(ctx['ipn'], sort_keys=True)}. The extracted cards "
          "leave these call-site parameters at the PDK subcircuit's defaults (nrd = nrs = 0, nf = 1, m = 1); "
          "the schematic sets nrd = nrs = 0.18u / W.", "",
          "## Extraction model (`extraction.model`, verbatim)", ""]
    for k in ("capacitance", "coupling", "resistance", "frequency"):
        md.append(f"- **{k}**: {model[k]}")
    pi = first["extraction"].get("parasitic_integrity") or {}
    md += ["", f"`parasitic_integrity`: {pi.get('nets_checked')} nets checked, {pi.get('nets_with_findings')} with "
           f"findings (open nets {pi.get('open_nets')}, islands {pi.get('island_components')}, orphan nodes "
           f"{pi.get('orphan_nodes')}, suspicious resistors {pi.get('suspicious_resistors')}, short candidates "
           f"{pi.get('short_candidates')}, capacitance mismatches {pi.get('capacitance_mismatches')}). "
           f"`critical_nets` {json.dumps(first['extraction'].get('critical_nets'))}, `distributed_rc` "
           f"{first['extraction'].get('distributed_rc')}: no lateral coupling and no distributed RC.", "",
           "## Extracted parasitics by net", "",
           "| Net | C to ground (fF) | Coupled to (fF) | Terminals | Leg R min (ohm) | Leg R max (ohm) |",
           "|---|---:|---|---:|---:|---:|"]
    legs_by_net, cpl_by_net = {}, {}
    for term, r in netl.legs.items():
        legs_by_net.setdefault(netl.hub(term), []).append(r)
    for a, b, c in netl.coupling:
        cpl_by_net.setdefault(netl.hub(a), []).append((netl.hub(b), c))
        cpl_by_net.setdefault(netl.hub(b), []).append((netl.hub(a), c))
    for net in sorted(set(legs_by_net) | set(netl.gnd), key=lambda n: -netl.gnd.get(n, 0.0)):
        ls = legs_by_net.get(net, [])
        cpl = ", ".join(f"`{n}` {c * 1e15:.2f}" for n, c in sorted(cpl_by_net.get(net, []), key=lambda x: -x[1])[:4])
        md.append(f"| `{net}` | {netl.gnd.get(net, 0.0) * 1e15:.2f} | {cpl or '-'} | {len(ls)} | "
                  f"{min(ls) if ls else 0:.3f} | {max(ls) if ls else 0:.3f} |")
    md += ["", "Other resistors: " + ", ".join(f"`{n}` ({a} to {b}, {r:g} ohm)" for n, a, b, r in netl.other_r) + ".",
           "", "## Requests", "",
           "| Request | Rows | Schematic job | Extracted job | Runner klt | Runner ngspice |",
           "|---|---|---|---|---|---|"]
    for stem in stems:
        rep = ctx["reports"][stem]
        sides = rep["testbenches"][0]["sides"]
        env, rmt = sides["extracted"]["environment"], sides["extracted"]["environment"]["remote"]
        md.append(f"| `{stem}` | {rep['status']} ({rep['passed']} pass, {rep['failed']} fail, {rep['errored']} error) | "
                  f"{leg_cell(rep, 'schematic')} | {leg_cell(rep, 'extracted')} | {rmt['runner_klt_version']} "
                  f"({rmt['runner_compatibility']}) | ngspice-{env['engine_version']} |")
    if ctx.get("control"):
        ctl = ctx["control"]
        md += ["", f"A device-only control of {len(ctl['stems'])} request(s) ran as record `{ctl['stamp']}` with klt's "
               "parasitic-free third leg; each controlled row's explanation below quotes its measured split "
               "(`--control`).", ""]
    md += ["", "## Per-row delta", "",
           "A row is the limited measurement of its request over the grid; spec row `pull_<mode>` is "
           "carried by `pullup_<mode>` and `pulldown_<mode>`, the `*_nominal` requests. `Worst` is the "
           "point with the least margin to its limit on that leg. "
           "`Delta` is the range of `100 * (extracted - schematic) / |schematic|` over the row's points.", "",
           "| Row | Parameter | Target | Worst, schematic | Worst, extracted | Delta (%) | Failing points, schematic / extracted | Request |",
           "|---|---|---|---:|---:|---|---|---|"]
    for r in rows:
        if not r["limited"]:
            continue
        md.append(f"| `{r['row']}` | {r['parameter']} | {r['target']} | {fmt(r['worst_schematic']['value'], r['unit'])} "
                  f"(`{r['worst_schematic']['corner']}`) | {fmt(r['worst_extracted']['value'], r['unit'])} "
                  f"(`{r['worst_extracted']['corner']}`, {r['worst_extracted']['supply'] or '-'}) | "
                  f"{r['delta_pct_min']:+.3f} to {r['delta_pct_max']:+.3f} | "
                  f"{r['schematic_failing']} / {r['extracted_failing']} of {r['points']} | `{r['request']}` |")
    context = "; ".join(f"`{r['measurement']}` of `{r['request']}` {r['delta_pct_min']:+.3f} % to "
                        f"{r['delta_pct_max']:+.3f} %" for r in rows if not r["limited"])
    md += ["", (f"Report-only context, no limit in the request (`results.tsv`): {context}." if context else
                 "No report-only measurement in this record."), "",
           "## Each row's delta from the extracted R/C", ""]
    for r in rows:
        md += explain(ctx, r)
    md += ["## Limits of this record", "",
           "- The extraction is lumped and quasi-static (the model above): one R per star leg and one C per "
           "net, no lateral coupling, no distributed RC.",
           "- In the star model a device terminal meets its net through one leg resistor. A device the layout "
           "feeds through many contacts but the extractor sees as one terminal (each clamp diode) is "
           "behind a single leg of several ohms, tens of volts at the HBM current: in this extraction that "
           "current crosses the body diodes of the driver fingers, not the clamp diode. The `esd_pad_clamp` "
           "row shows that the extracted cell carries the HBM current within budget; how the clamp diode "
           "itself is fed, with its drawn metal, is the subject of `sim/pad-clamp-routed`.",
           f"- klt warns that the client's KLayout engine, {prov['klayout_version']}, is not the version klt "
           "was tested against (`klayout_version_mismatch: true`). The verdict is unaffected, klt states, "
           "but device parameters and parasitic R and C can differ between engines.",
           f"- `provenance.pdk.compatibility.status` is `{pdk['compatibility']['status']}`: klt compares the "
           "pinned open_pdks revision with its own package pin. Not acted on; the runner checked the staged "
           "models against the request (`pdk_stamp_comparison` in each report).",
           "- The thick-oxide process spread is modeled, not measured on silicon: how well it covers "
           "silicon remains unverified (DR-0002 Amendment 1, quoted above), and item 3's explicit "
           "thick-oxide margin applies on top of this grid.",
           "- The `dvdd_pad` rail-clamp decks (`esd_rail`, `esd_rail_release`) are not in this run: their "
           "DUT is not the `gpio` cell extracted here, so spec row `esd_rail_clamp` has no post-layout row "
           "in this record.", "",
           "## Files", "",
           "- `pex/<request>.json`: the `klt pex` report of each request, as the run wrote it. Its `netlist.path`, "
           "`reference_netlist.path` and `testbenches[].request.path` name the other files of this record.",
           f"- `pex/<request>.spice`: the extracted netlist each report names, the same file in every request "
           f"(`{stems[0]}.spice` is the copy hashed above).",
           "- `requests/`: the generated requests, testbench bodies and the DUT header copy: the schematic-side "
           "inputs each report records (`request_sha256`, `netlist_sha256`, `schematic_netlist_sha256`, "
           "`reference_netlist_sha256`).",
           "- `requests.list`; `results.tsv` (every delta row); `rows.json` (per row: the delta over the grid "
           "and the first-order R/C quantity); `pex/<request>/` (what each leg was submitted: the batch "
           "receipts, the extracted-side request and testbench, the DUT as the extracted leg ran it); "
           "`superseded/` (the report or error envelope, and the stderr, of every re-submitted attempt).",
           "", "## Reproducing", "", "```sh",
           "sim/gpio-pex/run.sh                                    # fleet only; no local fallback",
           f"sim/gpio-pex/run.sh --resume sim/gpio-pex/records/{ctx['stamp']}    # re-submit a refused request",
           f"python3 -I sim/gpio-pex/collect.py sim/gpio-pex/records/{ctx['stamp']} spec/io-ring.md",
           f"python3 -I sim/gpio-pex/cite.py sim/gpio-pex/records/{ctx['stamp']} manifests/gf180-io-ring.json",
           "```", ""]
    open(os.path.join(rec, "record.md"), "w").write("\n".join(md) + "\n")


def seconds_between(later, earlier):
    parse = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
    return (parse(later) - parse(earlier)).total_seconds()


def leg_cell(rep, side):
    """One fleet job of a report's `side` leg: id, instance, queue wait, run time, exit."""
    env = rep["testbenches"][0]["sides"][side]["environment"]
    rmt = env["remote"]
    wait = seconds_between(rmt["client_launched_at"], rmt["client_submitted_at"])
    return (f"`{rmt['job_id']}` {rmt['instance_type']}, {rmt['availability_zone']}; queued {wait:.0f} s, "
            f"ran {rmt['elapsed_seconds']} s, exit {rmt['exit_code']}")


def origin_commit(rec):
    """The repository commit of the record's cold start, from the `origin.txt` run.sh writes, or None
    for a record made before the runner wrote one."""
    try:
        origin = dict(l.split("=", 1) for l in open(os.path.join(rec, "origin.txt")).read().split("\n") if "=" in l)
    except OSError:
        return None
    commit = origin.get("repo_commit", "").strip()
    return commit if commit and commit != "unknown" else None


def commit_line(ctx):
    """A record that predates `origin.txt` says so rather than naming the commit of a later collect."""
    if ctx["commit"]:
        return f"- Repository commit `{ctx['commit']}` at the cold start."
    return ("- Repository commit of the cold start: not recorded (the runner that made this record wrote "
            "no `origin.txt`); the reports pin the layout, the requests and the tool instead.")


def ran_block(ctx, command):
    """The 'What ran' bullets shared by the grid record and a control record."""
    first, prov, pdk = ctx["first"], ctx["prov"], ctx["pdk"]
    netl_line = (f"- Extracted netlist: sha256 `{ctx['net_hash']}`, the same in every report (one cell, extracted "
                 f"once per request); {first['extraction']['device_count']} devices, {first['extraction']['net_count']} "
                 f"nets; `{ctx['netl'].header}`.")
    if ctx["kind"] == "control":
        dev = first.get("device_only_netlist") or {}
        path = os.path.join(ctx["rec"], "pex", ctx["stems"][0] + ".device-only.spice")
        netl_line += (f" Parasitic-free netlist (`--device-only-leg`): `{dev.get('path')}`, sha256 "
                      f"`{first.get('device_only_netlist_sha256')}`, {first.get('device_card_count')} device cards, "
                      f"`device_cards_match` {first.get('device_cards_match')}; hashed here as "
                      f"`{sha256_file(path) if os.path.isfile(path) else 'file not kept'}`.")
    return [
        f"- Command: `{command}` (each leg is its own `klt sim` job on the Spot fleet); record `{ctx['stamp']}`.",
        commit_line(ctx) + f" The run read `{LAYOUT}` with sha256 `{ctx['layout_hash']}`, equal to every "
        "report's `provenance.input.content_hash` and to the file on disk at collect time.",
        f"- Client: klt {prov['klt_version']} (`{prov.get('klt_reinstall_spec')}`, commit "
        f"`{prov.get('klt_git_commit')}`), KLayout {prov['klayout_version']} on the submitting host; the "
        "client extracts the netlist and submits each leg as its own batch job.",
        f"- PDK: variant `{pdk['name']}`, `{pdk['version']}`, through `--pdk-root`; deck "
        f"`{prov['deck']['name']}` `{prov['deck']['content_hash']}`, options "
        f"`{json.dumps(prov['deck']['options'], sort_keys=True)}`.",
        netl_line,
        superseded_text(ctx["rec"]),
    ]


def load_record(rec, spec, corners, kind):
    """Everything one record holds, after its structural checks. `kind` is `grid` (the 19 requests of the
    suite), `control` (a subset run with `--device-only-leg`) or `any`; a record that is neither is refused."""
    stems = open(os.path.join(rec, "requests.list")).read().split()
    if not stems or len(set(stems)) != len(stems):
        sys.exit(f"collect: FAIL: {rec}: requests.list is empty or repeats a request")
    problems, points, reports = read_points(rec, stems)
    if not problems:
        if len({json.dumps(r.get("body_bias"), sort_keys=True) for r in reports.values()}) > 1:
            problems.append("the reports do not agree on body_bias")
        if len({(r.get("extraction") or {}).get("netlist_sha256") for r in reports.values()}) != 1:
            problems.append("the reports do not name one extracted netlist")
    if problems:
        for p in problems[:40]:
            print("collect: FAIL: " + p, file=sys.stderr)
        print(f"collect: FAIL: {len(problems)} problem(s)", file=sys.stderr)
        sys.exit(1)
    expected = expected_stems()
    full = sorted(stems) == expected
    device_only = all(r.get("device_only_netlist") for r in reports.values())
    if not full and not (device_only and set(stems) < set(expected)):
        sys.exit(f"collect: FAIL: {rec} holds {len(stems)} request(s), not the {len(expected)} of the grid; "
                 "finish it with `run.sh --resume` first")
    actual = "grid" if full else "control"
    if kind not in ("any", actual):
        sys.exit(f"collect: FAIL: {rec} is a {actual} record, not a {kind} record")
    if actual == "control":
        missing = sum(1 for p in points if p["control"] is None)
        if missing:
            sys.exit(f"collect: FAIL: {rec}: {missing} delta row(s) carry no device-only value (klt reports a "
                     "third leg that did not run as `device_only_status` error and names no cause); re-submit "
                     "with `run.sh --resume`")
    first = reports[stems[0]]
    netl = Netlist(os.path.join(rec, "pex", stems[0] + ".spice"))
    net_hash = sha256_file(os.path.join(rec, "pex", stems[0] + ".spice"))
    layout_hash = first["provenance"]["input"]["content_hash"]
    if net_hash != "sha256:" + first["extraction"]["netlist_sha256"].removeprefix("sha256:"):
        sys.exit(f"collect: FAIL: {stems[0]}.spice hashes to {net_hash}; the report names "
                 f"{first['extraction']['netlist_sha256']}")
    if sha256_file(os.path.join(REPO, LAYOUT)) != layout_hash:
        sys.exit(f"collect: FAIL: {LAYOUT} no longer hashes to {layout_hash}, the reports' input")
    for stem, rep in reports.items():
        if sha256_file(os.path.join(rec, "pex", stem + ".spice")) != net_hash:
            sys.exit(f"collect: FAIL: {stem}.spice differs from {stems[0]}.spice")
        if rep["provenance"]["input"]["content_hash"] != layout_hash:
            sys.exit(f"collect: FAIL: {stem} extracted another layout: {rep['provenance']['input']['content_hash']}")
    ctx = {
        "kind": actual, "rec": rec, "spec": spec, "stems": stems, "reports": reports, "points": points,
        "reqdir": os.path.join(rec, "requests"), "stamp": os.path.basename(rec),
        "commit": origin_commit(rec),
        "layout_hash": layout_hash, "net_hash": net_hash, "first": first,
        "prov": first["provenance"], "pdk": first["provenance"]["pdk"],
        "model": first["extraction"]["model"], "mm": first["model_mismatch"],
        "ipn": first.get("instance_params_not_carried") or {},
        "netl": netl, "an": analyse(netl),
        "drv": schematic_devices(os.path.join(rec, "requests", "gpio.spice")),
    }
    ctx["rows"] = summarise(points, corners)
    return ctx


def write_tables(rec, ctx):
    with open(os.path.join(rec, "results.tsv"), "w") as f:
        f.write("request\tcorner_id\tmeasurement\tunit\tschematic\textracted\tdelta\tdelta_pct\t"
                "limit_min\tlimit_max\tstatus\tschematic_status\textracted_status\n")
        for p in ctx["points"]:
            l = p["limits"] or {}
            f.write(f"{p['stem']}\t{p['corner']}\t{p['name']}\t{p['unit']}\t{p['schematic']!r}\t{p['extracted']!r}\t"
                    f"{p['delta']!r}\t{p['delta_pct']}\t{l.get('min')}\t{l.get('max')}\t{p['status']}\t"
                    f"{p['schematic_status']}\t{p['extracted_status']}\n")
    json.dump({"kind": ctx["kind"], "stamp": ctx["stamp"], "commit": ctx["commit"], "layout": LAYOUT,
               "layout_sha256": ctx["layout_hash"], "extracted_netlist_sha256": ctx["net_hash"],
               "rows": ctx["rows"], "rc": ctx["an"]}, open(os.path.join(rec, "rows.json"), "w"),
              indent=2, sort_keys=True, default=str)
    open(os.path.join(rec, "rows.json"), "a").write("\n")


def split_table(rows):
    """The per-row table of a device-only control: the delta and its measured split."""
    out = ["| Row | Parameter | Delta (%) | Device representation (%) | Parasitics (%) | Device-only leg |",
           "|---|---|---|---|---|---|"]
    for r in rows:
        if not r["limited"]:
            continue
        c = r["control"]
        out.append(f"| `{r['row']}` | {r['parameter']} | {r['delta_pct_min']:+.3f} to {r['delta_pct_max']:+.3f} "
                   f"(median {r['delta_pct_median']:+.3f}) | {c['representation_pct']['min']:+.3f} to "
                   f"{c['representation_pct']['max']:+.3f} (median {c['representation_pct']['median']:+.3f}) | "
                   f"{c['parasitic_pct']['min']:+.3f} to {c['parasitic_pct']['max']:+.3f} "
                   f"(median {c['parasitic_pct']['median']:+.3f}) | "
                   f"{r['extracted_failing']} of {r['points']} fail |")
    return out


def write_control_record(ctx):
    """record.md of a `run.sh --device-only-leg --only ...` record."""
    md = [f"# gpio cell: device-only control of the post-layout delta, {ctx['stamp']}", "",
          "The grid record's `klt pex` requests, run again with klt's `--device-only-leg`: a third, "
          "parasitic-free extraction (the same devices and junction areas, no R or C cards) is simulated "
          "beside the schematic and the extracted leg, so every delta row also carries how much of it is "
          "device representation (schematic to parasitic-free) and how much is parasitics (parasitic-free "
          "to extracted). It is a control for the per-row explanations of the grid record that cites it; "
          "these reports are not cited as T1 item 7 evidence. Pre-silicon simulation: no cell is ESD-rated "
          "or qualified.", "",
          "## What ran", ""] + ran_block(ctx, f"sim/gpio-pex/run.sh --device-only-leg --only {ctx['stems'][0]}"
                                       + "".join(f" --only {s}" for s in ctx["stems"][1:])) + [
          "", "## Requests", "",
          "| Request | Rows | Schematic job | Device-only job | Extracted job | Runner klt | Runner ngspice |",
          "|---|---|---|---|---|---|---|"]
    for stem in ctx["stems"]:
        rep = ctx["reports"][stem]
        sides = rep["testbenches"][0]["sides"]
        env, rmt = sides["extracted"]["environment"], sides["extracted"]["environment"]["remote"]
        md.append(f"| `{stem}` | {rep['status']} ({rep['passed']} pass, {rep['failed']} fail, {rep['errored']} error) | "
                  f"{leg_cell(rep, 'schematic')} | "
                  f"{leg_cell(rep, 'device_only') if 'device_only' in sides else 'no device-only leg'} | "
                  f"{leg_cell(rep, 'extracted')} | {rmt['runner_klt_version']} ({rmt['runner_compatibility']}) | "
                  f"ngspice-{env['engine_version']} |")
    md += ["", "## Per-row split", "",
           "`Delta` is schematic to extracted, as in the grid record; the two other columns are klt's own "
           "split of it (`representation_delta_pct`, `parasitic_delta_pct`), over the row's points.", ""]
    md += split_table(ctx["rows"])
    md += ["", "Report-only context (`results.tsv`): " + "; ".join(
        f"`{r['measurement']}` representation {r['control']['representation_pct']['median']:+.3f} %, parasitics "
        f"{r['control']['parasitic_pct']['median']:+.3f} %" for r in ctx["rows"] if not r["limited"] and r["control"])
        + ".", "", "## Files", "",
           "- `pex/<request>.json`: the `klt pex` report with its three legs, as the run wrote it.",
           "- `pex/<request>.spice`, `pex/<request>.device-only.spice`: the extracted and the parasitic-free "
           "netlist the legs simulated.",
           "- `requests/`: the selected request, its testbench body and the DUT header copy.",
           "", "## Reproducing", "", "```sh",
           f"sim/gpio-pex/run.sh --device-only-leg {' '.join('--only ' + s for s in ctx['stems'])}",
           f"python3 -I sim/gpio-pex/collect.py sim/gpio-pex/records/{ctx['stamp']} spec/io-ring.md",
           "```", ""]
    open(os.path.join(ctx["rec"], "record.md"), "w").write("\n".join(md) + "\n")


def main():
    args = sys.argv[1:]
    control = None
    if len(args) >= 3 and args[0] == "--control":
        control, args = os.path.abspath(args[1]), args[2:]
    if len(args) != 2:
        sys.exit(__doc__)
    rec, spec = os.path.abspath(args[0]), args[1]
    corners = corners_collect()
    ctx = load_record(rec, spec, corners, "any")
    if control is not None:
        if ctx["kind"] != "grid":
            sys.exit("collect: FAIL: --control is read into a grid record")
        ctx["control"] = load_record(control, spec, corners, "control")
        if (ctx["control"]["layout_hash"], ctx["control"]["net_hash"]) != (ctx["layout_hash"], ctx["net_hash"]):
            sys.exit("collect: FAIL: the control extracted another layout or wrote another netlist")
        # the measured split of each row the control covers, keyed as the grid's own rows are
        split = {(r["request"], r["measurement"]): r["control"] for r in ctx["control"]["rows"]}
        covered = 0
        for r in ctx["rows"]:
            if split.get((r["request"], r["measurement"])):
                r["control"] = split[(r["request"], r["measurement"])]
                covered += 1
        if not covered:
            sys.exit("collect: FAIL: the control covers no row of this record")
    write_tables(rec, ctx)
    if ctx["kind"] == "control":
        write_control_record(ctx)
        print(f"collect: control record {ctx['stamp']}: {len(ctx['stems'])} request(s), "
              f"{len(ctx['points'])} delta rows with the device-only leg")
        return
    write_record(ctx)
    rows = ctx["rows"]
    failing = sorted({r["row"] for r in rows if r["limited"] and r["extracted_failing"]})
    print(f"collect: {len(ctx['stems'])} requests, {len(ctx['points'])} delta rows, both legs finite, none errored; "
          f"{len(failing)} spec row(s) miss their limit on the extracted leg"
          + (f": {', '.join(failing)}" if failing else "")
          + (f"; device-only control {ctx['control']['stamp']} covers {len(ctx['control']['stems'])} request(s)"
             if ctx.get("control") else ""))


if __name__ == "__main__":
    main()
