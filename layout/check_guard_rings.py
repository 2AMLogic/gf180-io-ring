# Closed-guard-ring check for the ring GDS (issue #306).
#
#   klayout -b -r layout/check_guard_rings.py                       # from the repo root
#   klayout -b -r layout/check_guard_rings.py -rd gds=<other.gds>   # e.g. a mutated copy
#
# For every transistor (each `m=` copy) and clamp diode of gpio, dvdd_pad,
# dvss_pad and core_pad, checked against design/<cell>.spice:
#
#   1. the device lies in a hole of a tap ring of the right type: P+ (COMP and
#      Pplus outside Nwell) around NMOS and the N+/substrate diode, N+ (COMP and
#      Nplus inside Nwell) around PMOS and the P+/Nwell diode;
#   2. that ring's COMP is one closed annulus, the implant covers all of it and
#      the Metal1 over it is closed too (metal beside the ring does not count);
#   3. every Metal1 piece over the ring, and the ring diffusion, are on the net
#      of the device's bulk (a diode's substrate or well terminal).
#
# A ring is a merged shape and may have several holes: the clamp arrays' rings
# carry a tap bar between two pairs of devices. A break of the perimeter opens
# one of the holes, so the devices in it are no longer enclosed. A break of the
# bar alone leaves them enclosed and is not reported.
#
# This says nothing about the foundry's GR.* guard-ring marker rules, about tap
# distance or ring width, or about latch-up. MOS capacitors are neither drivers
# nor clamps and are not checked.
import os
import re
import sys

import pya

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.abspath("layout")
ROOT = os.path.dirname(HERE)
CELLS = ("gpio", "dvdd_pad", "dvss_pad", "core_pad")
LAYERS = {"COMP": (22, 0), "NWELL": (21, 0), "POLY": (30, 0), "PPLUS": (31, 0), "NPLUS": (32, 0),
          "CONT": (33, 0), "M1": (34, 0), "V1": (35, 0), "M2": (36, 0), "V2": (38, 0),
          "M3": (42, 0), "V3": (40, 0), "M4": (46, 0), "V4": (41, 0), "M5": (81, 0),
          "DIODE_MK": (115, 5), "MOS_CAP_MK": (166, 5)}
NET_LABELS = {"M2": (36, 10), "M3": (42, 10), "M4": (46, 10), "M5": (81, 10)}
NAME_LABEL = (34, 10)   # transistors carry their instance name on Metal1
VIAS = (("M1", "V1"), ("V1", "M2"), ("M2", "V2"), ("V2", "M3"), ("M3", "V3"),
        ("V3", "M4"), ("M4", "V4"), ("V4", "M5"), ("M1", "CONT"))
RING = {"P": "PPLUS", "N": "NPLUS"}
DIODES = {"diode_nd2ps_06v0": "P", "diode_pd2nw_06v0": "N"}


def netlist(cell):
    """-> (transistors by instance name, clamp diodes, capacitor names) of design/<cell>.spice."""
    mos, diodes, caps = {}, [], set()
    text = open(os.path.join(ROOT, "design", cell + ".spice")).read().replace("\n+", " ")
    for ln in text.splitlines():
        tok = ln.split()
        if not tok:
            continue
        prm = dict(re.findall(r"\b(L|W|nf|m)=([0-9.]+)u?(?=\s|$)", ln))
        model = next((t for t in tok if re.match(r"(nfet|pfet)_|diode_", t)), None)
        if any(t.startswith("cap_nmos_") for t in tok):
            caps.add(tok[0])
        elif model in DIODES:
            kind = DIODES[model]
            # nodes are anode, cathode: the ring ties the substrate (anode) or the well (cathode)
            for _ in range(int(prm.get("m", 1))):
                diodes.append({"name": tok[0], "ring": kind, "net": tok[1] if kind == "P" else tok[2]})
        elif model:
            mos[tok[0]] = {"ring": "P" if model.startswith("n") else "N", "net": tok[4],
                           "w": float(prm["W"]), "l": float(prm["L"]),
                           "nf": int(prm.get("nf", 1)), "m": int(prm.get("m", 1))}
    return mos, diodes, caps


def annuli(region):
    """The merged polygons of `region` that have holes: [(polygon, [hole Region])]."""
    out = []
    for p in region.merged().each():
        holes = [pya.Region(pya.Polygon(list(p.each_point_hole(h)))) for h in range(p.holes())]
        if holes:
            out.append((p, holes))
    return out


def around(rings, device):
    """The ring polygon with a hole that contains all of `device`, or None."""
    found = [(h.area(), k) for k, (_, holes) in enumerate(rings) for h in holes if (device - h).is_empty()]
    return rings[min(found)[1]][0] if found else None


def um_box(b, dbu):
    return "(%.2f, %.2f)-(%.2f, %.2f)" % (b.left * dbu, b.bottom * dbu, b.right * dbu, b.top * dbu)


def check_cell(lay, name):
    cell = lay.cell(name)
    dbu = lay.dbu

    def shapes(spec):
        return pya.RecursiveShapeIterator(lay, cell, lay.layer(*spec))

    def texts(spec):
        it = shapes(spec)
        while not it.at_end():
            if it.shape().is_text():
                t = it.shape().text.transformed(it.trans())
                yield t.string, pya.Point(t.x, t.y)
            it.next()

    R = {k: pya.Region(shapes(v)).merged() for k, v in LAYERS.items()}
    mos, diodes, caps = netlist(name)
    errors, rows = [], []

    # tap diffusion of each type, and the rings it forms
    tap = {"P": (R["COMP"] & R["PPLUS"]) - R["NWELL"], "N": R["COMP"] & R["NPLUS"] & R["NWELL"]}
    rings = {k: annuli(v) for k, v in tap.items()}

    # --- devices in the layout ---------------------------------------------
    dbu_um = lambda v: int(round(v / dbu))
    comps = list(R["COMP"].each())
    gates = R["COMP"] & R["POLY"]
    claimed = pya.Region()
    devices = []   # (instance, copy, expectation, device Region)
    seen = {}
    for text, at in sorted(texts(NAME_LABEL), key=lambda t: (t[0], t[1].y, t[1].x)):
        if not text.startswith("X") or text in caps:
            continue
        d = mos.get(text)
        if d is None:
            errors.append("layout labels %s, which design/%s.spice does not have" % (text, name))
            continue
        # gen_ring.mos() labels (x, y); the device's COMP starts at (x, y + 0.4)
        probe = at + pya.Vector(dbu_um(0.1), dbu_um(0.5))
        hit = [p for p in comps if p.inside(probe)]
        if len(hit) != 1:
            errors.append("%s: no device COMP at its label %s" % (text, um_box(pya.Box(at, at), dbu)))
            continue
        dev = pya.Region(hit[0])
        seen[text] = seen.get(text, 0) + 1
        g = [p.bbox() for p in (gates & dev).each()]
        size = [(b.width(), b.height()) for b in g]
        if size != [(dbu_um(d["l"]), dbu_um(d["w"] / d["nf"]))] * d["nf"]:
            errors.append("%s#%d: gates in the layout do not match W=%g L=%g nf=%d" %
                          (text, seen[text], d["w"], d["l"], d["nf"]))
        imp = R["PPLUS" if d["ring"] == "N" else "NPLUS"]
        in_well = (dev - R["NWELL"]).is_empty()
        out_well = (dev & R["NWELL"]).is_empty()
        if not (dev - imp).is_empty() or not (in_well if d["ring"] == "N" else out_well):
            errors.append("%s#%d: implant or well does not match its model" % (text, seen[text]))
        if not (dev & claimed).is_empty():
            errors.append("%s#%d: shares its COMP with another instance" % (text, seen[text]))
        claimed += dev
        devices.append((text, seen[text], d, dev))
    for inst, d in mos.items():
        if seen.get(inst, 0) != d["m"]:
            errors.append("%s: %d in the layout, %d in the netlist" % (inst, seen.get(inst, 0), d["m"]))
    stray = gates.not_interacting(claimed).not_interacting(R["MOS_CAP_MK"])
    for p in stray.each():
        errors.append("gate with no listed instance at %s" % um_box(p.bbox(), dbu))

    found = {"P": 0, "N": 0}
    for p in sorted((R["COMP"] & R["DIODE_MK"]).each(), key=lambda p: (p.bbox().left, p.bbox().bottom)):
        dev = pya.Region(p)
        if (dev - R["NPLUS"]).is_empty() and (dev & R["NWELL"]).is_empty():
            kind = "P"
        elif (dev - R["PPLUS"]).is_empty() and (dev - R["NWELL"]).is_empty():
            kind = "N"
        else:
            errors.append("diode at %s is neither N+/substrate nor P+/Nwell" % um_box(p.bbox(), dbu))
            continue
        want = [d for d in diodes if d["ring"] == kind]
        if found[kind] < len(want):
            d = want[found[kind]]
            devices.append((d["name"], found[kind] + 1, d, dev))
        found[kind] += 1
    for kind in found:
        n = sum(d["ring"] == kind for d in diodes)
        if found[kind] != n:
            errors.append("diodes needing an %s+ ring: %d in the layout, %d in the netlist" % (kind, found[kind], n))

    # --- connectivity, as layout/check_connectivity.py extracts it -----------
    l2n = pya.LayoutToNetlist(pya.RecursiveShapeIterator(lay, cell, []))
    C = {k: l2n.make_layer(lay.layer(*LAYERS[k]), k)
         for k in ("COMP", "POLY", "CONT", "M1", "V1", "M2", "V2", "M3", "V3", "M4", "V4", "M5")}
    T = {k: l2n.make_text_layer(lay.layer(*v), "t" + k) for k, v in NET_LABELS.items()}
    diff = C["COMP"] - C["POLY"]
    for a, b in VIAS:
        l2n.connect(C[a], C[b])
    l2n.connect(C["CONT"], diff)
    l2n.connect(C["CONT"], C["POLY"])
    for k in ("M1", "M2", "M3", "M4", "M5", "POLY"):
        l2n.connect(C[k])
    l2n.connect(diff)
    for k in T:
        l2n.connect(C[k], T[k])
    l2n.extract_netlist()

    def nets_on(layer, region):
        """Net names of each merged piece of `region`, probed on conductor `layer`."""
        out = set()
        for p in region.merged().each():
            h = next(p.decompose_trapezoids().__iter__()).bbox().center()
            net = l2n.probe_net(layer, pya.DPoint(h.x * dbu, h.y * dbu))
            out.add((net.name if net else None) or "<unnamed>")
        return out

    # --- every device against its ring ---------------------------------------
    for inst, copy, d, dev in devices:
        kind, want = d["ring"], d["net"]
        who = "%s#%d" % (inst, copy)
        poly = around(rings[kind], dev)
        if poly is None:
            # say which layer is open, and where the open pieces are
            why = []
            if around(annuli(R["COMP"]), dev) is None:
                why.append("diffusion open")
            if around(annuli(R[RING[kind]]), dev) is None:
                why.append("implant open or wrong type")
            here = dev.bbox().center()
            near = [p.bbox() for p in R["COMP"].each()
                    if p.bbox().contains(here) and not pya.Region(p).interacting(dev).count()]
            where = min(near, key=lambda b: b.area()) if near else dev.bbox()
            errors.append("%s: no closed %s+ ring around it (%s); ring at %s" %
                          (who, kind, ", ".join(why) or "not a tap of that type all round",
                           um_box(where, dbu)))
            continue
        foot = pya.Region(poly)
        at = um_box(poly.bbox(), dbu)
        # the drawn COMP annulus this tap ring is part of must be tap all over
        comp = around(annuli(R["COMP"]), dev)
        if comp is None or not (pya.Region(comp) - foot).is_empty():
            errors.append("%s: implant or well does not cover the whole %s+ ring at %s" % (who, kind, at))
            continue
        m1 = R["M1"] & foot
        if around(annuli(m1), dev) is None:
            errors.append("%s: Metal1 open on the %s+ ring at %s" % (who, kind, at))
            continue
        nets = nets_on(C["M1"], m1) | nets_on(diff, foot)
        if nets != {want} or (R["CONT"] & m1).is_empty():
            errors.append("%s: %s+ ring at %s is on %s, expected %s" % (who, kind, at, sorted(nets), want))
            continue
        rows.append("  %-16s at %-32s %s+ ring %-34s net %s" %
                    (who, um_box(dev.bbox(), dbu), kind, at, want))

    total = sum(d["m"] for d in mos.values()) + len(diodes)
    return rows, errors, total


def main():
    path = globals().get("gds") or os.path.join(HERE, "gf180_io_ring.gds")
    lay = pya.Layout()
    lay.read(path)
    bad = 0
    for name in CELLS:
        rows, errors, total = check_cell(lay, name)
        ok = not errors and len(rows) == total
        print("%s: %d of %d devices of design/%s.spice in a closed ring  %s" %
              (name, len(rows), total, name, "ok" if ok else "FAIL"))
        for r in rows:
            print(r)
        for e in errors:
            print("  FAIL %s: %s" % (name, e))
        bad += not ok
    sys.exit(1 if bad else 0)


main()
