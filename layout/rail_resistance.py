#!/usr/bin/env python3
"""Extract the supply-rail resistance of the ring cells from the drawn GDS (issue #253), and of
the pad clamps of gpio (issue #256).

    layout/rail_resistance.sh                 # table, from the committed stream
    layout/rail_resistance.sh --out nets.json # also write the networks sim/rail-clamp-routed and
                                              # sim/pad-clamp-routed use
    layout/rail_resistance.sh --gds FILE      # another stream
    layout/rail_resistance.sh --selftest      # the solver on known shapes, the probes on a test netlist

(the wrapper supplies the pinned klayout, numpy and scipy). Two numbers per rail:

edge to edge   left Metal5 edge to right Metal5 edge (corner: right edge to top edge), all stubs
               of the net tied at each edge, which is how abutting cells meet
rail to clamp  both Metal5 edges tied, to the middle of every clamp FET finger, fingers tied

and, for gpio, two per pad clamp (issue #256):

landing to diode  the middle 10 x 10 um of the landing (Metal5, tied) to the Metal1 of the clamp
                  diode (tied), on the PAD net
tap to rail       the Metal1 of the diode's tap ring (tied) to both Metal5 edges of its rail

The clamp and inverter fingers are found from L, W and nf in design/<cell>.spice, so the stream has
to be drawn from those netlists (layout/regen.sh --check).

Method: a two-dimensional sheet solve. The metal of one net is cut into rectangles along its own
edges, no longer than --step on a side; neighbours on a layer are joined by their sheet
resistance and layers by one resistor per via cut. Eliminating the interior nodes gives the exact
DC resistance between the ports of that mesh. The table uses the PDK's nominal values at 25 C.
Contacts, diffusion and the substrate are not included. This is not a current-capacity or
electromigration check. The diode's Metal1 and the tap ring are each one node, so the pad-clamp
values are a lower bound of what the drawn metal can give.

With --out each supply pad also gets the network the bench needs, at the PDK's typical, high and
low values: ports `a` and `b` (the two edges), `cNN` (clamp row NN, fingers tied) and `t` (the
trigger inverter's supply pins) on the two rails, and `p`, `n` (inverter drains) and `cNN` (clamp
gate contacts of row NN) on the gate net. gpio gets its two pad-clamp resistances, in the same
three value sets.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

import klayout.db as pya
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from pad_diodes import pad_diode_sizes

LAYERS = {"M1": (34, 0), "V1": (35, 0), "M2": (36, 0), "V2": (38, 0), "M3": (42, 0),
          "V3": (40, 0), "M4": (46, 0), "V4": (41, 0), "M5": (81, 0)}
LABELS = {"M2": (36, 10), "M3": (42, 10), "M4": (46, 10), "M5": (81, 10)}
M1_LABEL = (34, 10)
COMP, DIODE_MK = (22, 0), (115, 5)
METALS = ("M1", "M2", "M3", "M4", "M5")
CUTS = (("M1", "V1", "M2"), ("M2", "V2", "M3"), ("M3", "V3", "M4"), ("M4", "V4", "M5"))
# Metal1-4 and Metal5 in ohm per square, one via cut in ohm. Sheet values: rsh_rm1..4 and
# rsh_tm11k in the res_typical / res_ss / res_ff sections of the pinned sm141064.ngspice. Cuts:
# magic/gf180mcuD.tech, nominal and high; its low value is 0, so `low` keeps the nominal cut.
VALUES = {"typical": (0.09, 0.04, 4.5), "high": (0.102, 0.049, 15.0), "low": (0.078, 0.031, 4.5)}
RAILS = ("DVSS", "DVDD", "VSS", "VDD")
CELLS = ("gpio", "dvdd_pad", "dvss_pad", "core_pad", "corner")
# Rails, gate net and FETs of each supply pad's clamp; pad_devices() adds the FET sizes. A FET's
# label sits at the origin gen_ring.py passes to mos(), so the finger columns follow from its
# constants: source on the even columns, drain on the odd ones.
IO = {"supply": "DVDD", "ground": "DVSS", "gate": "gio",
      "clamp": "XMN_clampio", "pfet": "XMP_iio", "nfet": "XMN_iio"}
CORE = {"supply": "VDD", "ground": "VSS", "gate": "gco",
        "clamp": "XMN_clampco", "pfet": "XMP_ico", "nfet": "XMN_ico"}
CLAMP = {"dvdd_pad": IO, "dvss_pad": IO, "core_pad": CORE}
# The pad clamps of gpio, as gen_ring.py CLAMPS draws them: rail of the diode's tap ring, the
# diode's 17.8 x 17.8 um (DR-0013), the outer extent of the tap ring 1.5 um around it.
# drawn_clamps() checks them against the stream.
PAD_CLAMPS = {"gpio": [("DVSS", (6.0, 68.0, 23.8, 85.8), (3.5, 65.5, 26.3, 88.3)),
                       ("DVDD", (46.0, 68.0, 63.8, 85.8), (43.5, 65.5, 66.3, 88.3))]}
LANDING = (32.5, 27.0, 42.5, 37.0)    # the middle 10 x 10 um of the landing, where the current enters
SD = 0.62
DESIGN = os.path.join(os.path.dirname(HERE), "design")
MERGE = 0.05       # grid lines closer than this are one line, um


# --- sheet solver ---------------------------------------------------------------
class Mesh:
    """`metal`: name -> [(x0, y0, x1, y1)] um, `cuts`: name -> [(x, y)] um, of one net."""

    def __init__(self, metal, cuts, step):
        self.x = self.lines([v for b in metal.values() for r in b for v in (r[0], r[2])], step)
        self.y = self.lines([v for b in metal.values() for r in b for v in (r[1], r[3])], step)
        dx, dy = np.diff(self.x), np.diff(self.y)
        cx, cy = self.x[:-1] + dx / 2, self.y[:-1] + dy / 2
        self.dx, self.dy = dx, dy
        self.id, self.n = {}, 0
        self.edges = {"low": [], "top": [], "via": []}      # (i, j, conductance * ohm)
        for m, boxes in metal.items():
            on = np.zeros((len(dx), len(dy)), bool)
            for x0, y0, x1, y1 in boxes:
                i0, i1 = np.searchsorted(cx, (x0, x1))
                j0, j1 = np.searchsorted(cy, (y0, y1))
                on[i0:i1, j0:j1] = True
            ids = np.full(on.shape, -1)
            ids[on] = np.arange(self.n, self.n + on.sum())
            self.n += int(on.sum())
            self.id[m] = ids
            kind = "top" if m == "M5" else "low"
            i, j = np.nonzero(on[:-1] & on[1:])
            self.edges[kind].append((ids[i, j], ids[i + 1, j], dy[j] / ((dx[i] + dx[i + 1]) / 2)))
            i, j = np.nonzero(on[:, :-1] & on[:, 1:])
            self.edges[kind].append((ids[i, j], ids[i, j + 1], dx[i] / ((dy[j] + dy[j + 1]) / 2)))
        for lo, cut, hi in CUTS:
            if cuts.get(cut):
                a, b = (self.at(m, cuts[cut]) for m in (lo, hi))
                self.edges["via"].append((a, b, np.ones(len(a))))

    @staticmethod
    def lines(values, step):
        out = []
        for v in sorted(set(values)):
            if out and v - out[-1] < MERGE:
                continue
            if out:
                k = int(np.ceil((v - out[-1]) / step - 1e-9))
                out.extend(out[-1] + (v - out[-1]) * np.arange(1, k) / k)
            out.append(v)
        return np.array(out)

    def at(self, metal, points):
        """Node of `metal` under each point."""
        p = np.array(points)
        i = np.clip(np.searchsorted(self.x, p[:, 0], side="right") - 1, 0, len(self.dx) - 1)
        j = np.clip(np.searchsorted(self.y, p[:, 1], side="right") - 1, 0, len(self.dy) - 1)
        ids = self.id[metal][i, j]
        assert (ids >= 0).all(), "no %s under %s" % (metal, p[ids < 0][:3])
        return ids

    def network(self, ports, values):
        """Conductance matrix between ports. A port is ("points", metal, [(x, y)]), which ties the
        nodes there, or ("side", metal, "left"/"right"/"top"), the metal's end on that side."""
        low, top, cut = VALUES[values]
        ohm = {"low": low, "top": top, "via": cut}
        name = list(ports)
        node = np.arange(self.n) + len(name)
        rows = []
        for k, p in enumerate(name):
            kind, metal, where = ports[p]
            if kind == "points":
                node[self.at(metal, where)] = k
        for kind, parts in self.edges.items():
            rows += [(node[a], node[b], g / ohm[kind]) for a, b, g in parts]
        for k, p in enumerate(name):
            kind, metal, where = ports[p]
            if kind == "side":
                ids = self.id[metal]
                line, along, d = {"left": (ids[0], self.dy, self.dx[0]), "right": (ids[-1], self.dy, self.dx[-1]),
                                  "top": (ids[:, -1], self.dx, self.dy[-1])}[where]
                on = line >= 0
                assert on.any(), "%s has no metal on the %s side" % (p, where)
                g = along[on] / (d / 2) / ohm["top" if metal == "M5" else "low"]
                rows.append((np.full(on.sum(), k), node[line[on]], g))
        a, b, g = (np.concatenate(c) for c in zip(*rows))
        keep = a != b
        a, b, g = a[keep], b[keep], g[keep]
        size = len(name) + self.n
        lap = coo_matrix((np.concatenate((g, g, -g, -g)),
                          (np.concatenate((a, b, a, b)), np.concatenate((a, b, b, a)))), (size, size)).tocsc()
        live = np.flatnonzero(lap.diagonal() > 0)            # nodes tied into a port are empty
        inner = live[live >= len(name)]
        port = np.arange(len(name))
        lii, lip = lap[inner][:, inner], lap[inner][:, port].toarray()
        lu = splu(lii, permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options={"SymmetricMode": True})
        return name, lap[port][:, port].toarray() - lip.T @ lu.solve(lip)


def between(name, g, one, two):
    """Resistance between two groups of ports, each tied; the other ports float."""
    ties = [one, two] + [[p] for p in name if p not in one and p not in two]
    t = np.array([[1.0 if p in grp else 0.0 for grp in ties] for p in name])
    m = t.T @ g @ t
    if len(ties) > 2:
        m = m[:2, :2] - m[:2, 2:] @ np.linalg.solve(m[2:, 2:], m[2:, :2])
    return float(-1.0 / m[0, 1])


def resistors(name, g):
    """The network as [port, port, ohm]; links above 1 Gohm are left out."""
    n = len(name)
    return [[*sorted((name[i], name[j])), float(-1.0 / g[i, j])]
            for i in range(n) for j in range(i + 1, n) if g[i, j] < -1e-9]


# --- the ring's cells -----------------------------------------------------------
def pad_devices(cname, design=DESIGN):
    """The CLAMP entry of a supply pad with each FET as (label, L, fingers, finger width) in um,
    read from <cell>.spice; None for the other cells. W in the netlist is over all fingers."""
    if cname not in CLAMP:
        return None
    pad = dict(CLAMP[cname])
    with open(os.path.join(design, cname + ".spice")) as f:
        lines = f.read().replace("\n+", " ").splitlines()
    for role in ("clamp", "pfet", "nfet"):
        name = pad[role]
        found = [ln for ln in lines if ln.split()[:1] == [name]]
        assert len(found) == 1, "%s.spice: %d devices named %s, expected one" % (cname, len(found), name)
        value = {}
        for prm, form in (("L", r"([0-9.]+)u"), ("W", r"([0-9.]+)u"), ("nf", r"([1-9][0-9]*)")):
            m = re.search(r"\s%s=%s(?!\S)" % (prm, form), found[0])
            assert m, "%s.spice: %s has no readable %s" % (cname, name, prm)
            value[prm] = float(m.group(1))
        nf = int(value["nf"])
        pad[role] = (name, value["L"], nf, value["W"] / nf)
    return pad


def net_shapes(lay, cell):
    """net name -> {layer: merged Region} of the drawn metal, named by the Metal2-5 labels."""
    l2n = pya.LayoutToNetlist(pya.RecursiveShapeIterator(lay, cell, []))
    reg = {k: l2n.make_layer(lay.layer(*v), k) for k, v in LAYERS.items()}
    for m in METALS:
        l2n.connect(reg[m])
    for lo, cut, hi in CUTS:
        l2n.connect(reg[lo], reg[cut])
        l2n.connect(reg[cut], reg[hi])
    for k, v in LABELS.items():
        l2n.connect(reg[k], l2n.make_text_layer(lay.layer(*v), "t" + k))
    l2n.extract_netlist()
    nets = {}
    for net in l2n.netlist().circuit_by_name(cell.name).each_net():
        if net.name:
            assert net.name not in nets, "%s: %s is open" % (cell.name, net.name)
            nets[net.name] = {k: l2n.shapes_of_net(net, reg[k], True).merged() for k in LAYERS}
    return nets


def mesh_of(shapes, dbu, step):
    metal, cuts = {}, {}
    for k, region in shapes.items():
        if k in METALS:
            parts = [p.bbox() for p in region.decompose_trapezoids_to_region().each()]
            assert sum(b.area() for b in parts) == region.area(), "%s is not rectilinear" % k
            metal[k] = [(b.left * dbu, b.bottom * dbu, b.right * dbu, b.top * dbu) for b in parts]
        else:
            cuts[k] = [(p.bbox().center().x * dbu, p.bbox().center().y * dbu) for p in region.each()]
    return Mesh(metal, cuts, step)


def device_rows(lay, cell, fet):
    """Device origins of one FET, grouped into rows, bottom first."""
    rows = {}
    for s in cell.shapes(lay.layer(*M1_LABEL)).each():
        if s.is_text() and s.text.string == fet[0]:
            rows.setdefault(s.text.y, []).append((s.text.x * lay.dbu, s.text.y * lay.dbu))
    assert rows, "%s: no %s label" % (cell.name, fet[0])
    return [sorted(rows[y]) for y in sorted(rows)]


def fingers(lay, cell, fet, drain):
    """Per device row: the mid-finger points of the drain (or source) columns."""
    _, length, nf, wf = fet
    return [[(x + i * (length + SD) + SD / 2, y + 0.4 + wf / 2) for x, y in row for i in range(1 if drain else 0, nf + 1, 2)]
            for row in device_rows(lay, cell, fet)]


def gate_contacts(lay, cell, fet):
    _, length, _, wf = fet
    return [[(x + SD + min(length, 1.0) / 2, y + 0.4 + wf + 0.6) for x, y in row] for row in device_rows(lay, cell, fet)]


def points(region, dbu, step):
    """Points `step` apart that lie in `region`, on a grid about its centre and off its lines."""
    box = region.bbox()
    cx, cy = (box.left + box.right) / 2.0 * dbu, (box.bottom + box.top) / 2.0 * dbu
    nx, ny = int(box.width() * dbu / step / 2) + 1, int(box.height() * dbu / step / 2) + 1
    out = []
    parts = [p.bbox() for p in region.decompose_trapezoids_to_region().each()]   # rectilinear, as in mesh_of
    for k in range(-nx, nx):
        for m in range(-ny, ny):
            x, y = cx + (k + 0.5) * step, cy + (m + 0.5) * step
            if any(b.contains(pya.Point(int(round(x / dbu)), int(round(y / dbu)))) for b in parts):
                out.append((x, y))
    return out


def drawn_clamps(lay, cell, clamps, sizes):
    """Check the marked diffusion against the netlist-sized ports, and locate their tap rings."""
    def boxes(layer):
        return [tuple(round(v * lay.dbu, 3) for v in (b.left, b.bottom, b.right, b.top))
                for b in (s.bbox() for s in cell.shapes(layer).each())]

    comp_layer, marker_layer = lay.layer(*COMP), lay.layer(*DIODE_MK)
    marks, comp = boxes(marker_layer), boxes(comp_layer)
    expected = pya.Region()
    for rail, diode, (x0, y0, x1, y1) in clamps:
        assert diode in marks, "%s: no clamp diode at %s" % (rail, diode)
        port_size = round(diode[2] - diode[0], 3), round(diode[3] - diode[1], 3)
        assert port_size == sizes[rail], f"{rail}: diode port {port_size} um, {sizes[rail]} in {cell.name}.spice"
        expected.insert(pya.DBox(*diode).to_itype(lay.dbu))
        # the ring's bottom and top bars run its full width
        assert any((b[0], b[1], b[2]) == (x0, y0, x1) for b in comp) \
            and any((b[0], b[2], b[3]) == (x0, x1, y1) for b in comp), "%s: no tap ring at %s" % (rail, (x0, y0, x1, y1))

    markers = pya.Region(cell.begin_shapes_rec(marker_layer))
    active = markers & pya.Region(cell.begin_shapes_rec(comp_layer))
    difference = active ^ expected
    assert difference.is_empty(), (
        f"{cell.name}: COMP under DIODE_MK differs from diode ports at {difference.bbox().to_dtype(lay.dbu)} um"
    )


def pad_clamp(lay, shapes, clamps, step, sets):
    """rail -> {landing_to_diode_ohm, tap_to_rail_ohm}, each by value set (see the module docstring).
    The tap port is all of the rail's Metal1 inside the ring's outer box, so it also holds the part
    of the frame's top bar that lies there."""
    dbu = lay.dbu

    def part(net, layer, r):
        """The `layer` of `net` inside r, merged."""
        return (shapes[net][layer] & pya.Region(pya.Box(*[int(round(v / dbu)) for v in r]))).merged()

    ports = {"land": ("points", "M5", points(part("PAD", "M5", LANDING), dbu, step / 2))}
    for rail, diode, _ in clamps:
        ports[rail] = ("points", "M1", points(part("PAD", "M1", diode), dbu, step / 2))
    mesh = mesh_of(shapes["PAD"], dbu, step)
    out = {rail: {"landing_to_diode_ohm": {}} for rail, _, _ in clamps}
    for v in sets:
        name, g = mesh.network(ports, v)
        for rail in out:
            out[rail]["landing_to_diode_ohm"][v] = between(name, g, ["land"], [rail])
    for rail, _, ring in clamps:
        ends = {"a": ("side", "M5", "left"), "b": ("side", "M5", "right"),
                "tap": ("points", "M1", points(part(rail, "M1", ring), dbu, step / 2))}
        mesh = mesh_of(shapes[rail], dbu, step)
        out[rail]["tap_to_rail_ohm"] = {v: between(*mesh.network(ends, v), ["tap"], ["a", "b"]) for v in sets}
    return out


def solve_cell(job):
    gds, cname, step, sets, pad = job
    lay = pya.Layout()
    lay.read(gds)
    cell = lay.cell(cname)
    shapes = net_shapes(lay, cell)
    rec = {"rails": {}}
    side = "top" if cname == "corner" else "left"
    for rail in RAILS:
        mesh = mesh_of(shapes[rail], lay.dbu, step)
        ends = {"a": ("side", "M5", side), "b": ("side", "M5", "right")}
        # no clamp ports here: a port ties its fingers, which would shorten the way across
        row = {"edge_to_edge_ohm": {v: between(*mesh.network(ends, v), ["a"], ["b"]) for v in sets}}
        if pad and rail in (pad["supply"], pad["ground"]):
            hot = rail == pad["supply"]
            taps = fingers(lay, cell, pad["clamp"], hot)
            names = ["c%02d" % k for k in range(len(taps))]
            ports = dict(ends, **{n: ("points", "M1", p) for n, p in zip(names, taps)})
            inverter = fingers(lay, cell, pad["pfet" if hot else "nfet"], False)
            ports["t"] = ("points", "M1", [p for r in inverter for p in r])
            nets = {v: mesh.network(ports, v) for v in sets}
            row["rail_to_clamp_ohm"] = {v: between(*nets[v], ["a", "b"], names) for v in sets}
            rec.setdefault("nets", {})[rail] = {v: resistors(*nets[v]) for v in sets}
        rec["rails"][rail] = row
    if pad:
        taps = gate_contacts(lay, cell, pad["clamp"])
        ports = {"c%02d" % k: ("points", "M1", p) for k, p in enumerate(taps)}
        for n, fet in (("p", "pfet"), ("n", "nfet")):
            ports[n] = ("points", "M1", [p for r in fingers(lay, cell, pad[fet], True) for p in r])
        mesh = mesh_of(shapes[pad["gate"]], lay.dbu, step)
        rec["nets"][pad["gate"]] = {v: resistors(*mesh.network(ports, v)) for v in sets}
        rec["rows"] = len(taps)
    if cname in PAD_CLAMPS:
        sizes = pad_diode_sizes(os.path.join(DESIGN, cname + ".spice"))
        drawn_clamps(lay, cell, PAD_CLAMPS[cname], {"DVSS": sizes["d_dn"], "DVDD": sizes["d_up"]})
        rec["pad_clamp"] = pad_clamp(lay, shapes, PAD_CLAMPS[cname], step, sets)
    return rec


def geometry(lay, cname):
    """Digest of a cell's metal, so that two cells drawn alike are solved once."""
    h = hashlib.sha256()
    for v in list(LAYERS.values()) + [M1_LABEL]:
        h.update(repr(sorted(str(s) for s in lay.cell(cname).shapes(lay.layer(*v)).each())).encode())
    return h.hexdigest()


def netlist_selftest():
    """The probe points follow the netlist: sizes unlike those in design/, and gaps in the file."""
    sizes = {"clamp": (0.6, 12, 10.0), "pfet": (0.5, 12, 4.0), "nfet": (0.4, 16, 5.0)}
    lines = {role: "%s d g s b fet_03v3 L=%gu W=%gu\n+ nf=%d ad='int((nf+1)/2) * W/nf * 0.18u' m=2\n"
             % (CORE[role], length, nf * wf, nf) for role, (length, nf, wf) in sizes.items()}
    lay = pya.Layout()
    cell = lay.create_cell("core_pad")
    for role in sizes:
        cell.shapes(lay.layer(*M1_LABEL)).insert(pya.Text(CORE[role], 0, 0))

    def read(text):
        with tempfile.TemporaryDirectory() as design:
            with open(os.path.join(design, "core_pad.spice"), "w") as f:
                f.write(text)
            return pad_devices("core_pad", design)

    def refused(text):
        try:
            read(text)
        except AssertionError:
            return True
        return False
    good = "".join(lines.values())
    pad = read(good)
    out = []
    for role, (length, nf, wf) in sizes.items():
        # nf fingers have nf + 1 source and drain columns
        want = [(i * (length + 0.62) + 0.31, 0.4 + wf / 2) for i in range(nf + 1)]
        got = sorted(p for drain in (False, True) for p in fingers(lay, cell, pad[role], drain)[0])
        out.append(("%s, nf = %d: %d of %d columns probed" % (role, nf, len(got), len(want)),
                    len(got) == len(want) and np.allclose(got, want)))
    out.append(("missing device refused", refused(good.replace(lines["nfet"], ""))))
    for prm in ("L=0.5u ", "W=48u", "nf=12 "):
        assert prm in lines["pfet"], prm
        gap = lines["pfet"].replace(prm, "")
        out.append(("missing %s refused" % prm.split("=")[0], refused(good.replace(lines["pfet"], gap))))

    # the pad clamp diode: its area is read from the netlist as width and length, and a drawn
    # diode of another size is refused (klt lvs does not compare a diode's area)
    def diode(text):
        with tempfile.TemporaryDirectory() as design:
            path = os.path.join(design, "test_cell.spice")
            with open(path, "w") as f:
                f.write("D_dn DVSS PAD diode_nd2ps_06v0 area='9u * 11u'\n" + text)
            return pad_diode_sizes(path)["d_up"]
    card = "D_up PAD DVDD diode_pd2nw_06v0 area='17.8u * 17.8u ' pj='2*17.8u + 2*17.8u ' m=1\n"
    for name, text, want in (("diode area read as width and length", card, (17.8, 17.8)),
                             ("diode size on a continuation line", card.replace(" area='17.8u", "\n+ area='10u"), (10, 17.8)),
                             ("duplicate diode refused", card + card.replace("D_up", "d_UP"), None),
                             ("diode area not written as width times length refused",
                              card.replace("area='17.8u * 17.8u '", "area=3.16e-10"), None),
                             ("missing diode refused", card.replace("D_up", "D_x"), None)):
        try:
            ok = diode(text) == want
        except ValueError as exc:
            ok = want is None and "test_cell.spice" in str(exc)
        out.append((name, ok))
    lay = pya.Layout()
    cell = lay.create_cell("gpio")
    marker = pya.Box(0, 0, 10000, 17800)
    cell.shapes(lay.layer(*DIODE_MK)).insert(marker)
    ring_bars = [pya.Box(-1500, -1500, 11500, -500), pya.Box(-1500, 18300, 11500, 19300)]
    clamp = [("DVSS", (0.0, 0.0, 10.0, 17.8), (-1.5, -1.5, 11.5, 19.3))]
    size = (10.0, 17.8)
    left = pya.Box(0, 0, 6000, 17800)
    for name, netlist_size, active, want in (
            ("drawn diode of the netlist's size accepted", size, [marker], True),
            ("drawn diode of another size than the netlist's refused", (17.8, 17.8), [marker], False),
            ("narrow COMP under an intact diode marker refused", size, [left], False),
            ("gap in COMP with the full diode bounding box refused",
             size, [left, pya.Box(6001, 0, 10000, 17800)], False),
            ("abutting COMP shapes filling the diode marker accepted",
             size, [left, pya.Box(6000, 0, 10000, 17800)], True)):
        comp = cell.shapes(lay.layer(*COMP))
        comp.clear()
        for box in ring_bars + active:
            comp.insert(box)
        try:
            drawn_clamps(lay, cell, clamp, {"DVSS": netlist_size})
            ok = True
        except AssertionError:
            ok = False
        out.append((name, ok == want))
    return out


def selftest():
    """Shapes with a closed-form answer, then the sizes read from a netlist."""
    ends = {"a": ("side", "M5", "left"), "b": ("side", "M5", "right")}
    def r(metal, cuts=None, ports=ends, step=0.5):
        return between(*Mesh(metal, cuts or {}, step).network(ports, "typical"), ["a"], ["b"])
    square = 0.04
    cases = [
        ("strip, 5 squares", r({"M5": [(0, 0, 75, 15)]}), 5 * square, 1e-6),
        ("two abutting strips are one", r({"M5": [(0, 0, 75, 15), (0, 15, 75, 30)]}), 2.5 * square, 1e-6),
        # a right-angle bend counts 0.5587 squares
        ("bend", r({"M5": [(0, 0, 20, 10), (10, 0, 20, 20)]}, step=0.1,
                   ports={"a": ends["a"], "b": ("side", "M5", "top")}), 2.5587 * square, 2e-3),
        # bars one cut wide, so the current is one-dimensional up to the cut and after it
        ("Metal5 bar, one cut, Metal4 bar",
         r({"M5": [(0, 0, 10, 0.26)], "M4": [(9, 0, 20, 0.26)]}, {"V4": [(9.625, 0.13)]},
           {"a": ends["a"], "b": ("side", "M4", "right")}, step=0.26),
         9.625 / 0.26 * square + 4.5 + 10.375 / 0.26 * 0.09, 1e-6),
        # the pad-clamp ports: the cells under tied points are the ports themselves, so no half
        # cell: 15 cells of Metal5 to the cut, the cut, 24 cells of Metal4
        ("tied points at both ends",
         r({"M5": [(0, 0, 10, 0.5)], "M4": [(5, 0, 20, 0.5)]}, {"V4": [(7.75, 0.25)]},
           {"a": ("points", "M5", [(0.25, 0.25)]), "b": ("points", "M4", [(19.75, 0.25)])}),
         15 * square + 4.5 + 24 * 0.09, 1e-9),
    ]
    bad = 0
    for name, got, want, tol in cases:
        ok = abs(got / want - 1) <= tol
        bad += not ok
        print("%-4s %-34s %.5f ohm, expected %.5f" % ("ok" if ok else "FAIL", name, got, want))
    # points(): one point per cell of its grid over a 10 x 10 um region, none on its lines
    grid = points(pya.Region(pya.Box(0, 0, 10000, 10000)), 0.001, 1.0)
    ok = len(grid) == 100 and all(0 < x < 10 and 0 < y < 10 for x, y in grid)
    bad += not ok
    print("%-4s %-34s %d points, expected 100" % ("ok" if ok else "FAIL", "points fill a 10 x 10 um region", len(grid)))
    for name, ok in netlist_selftest():
        bad += not ok
        print("%-4s %s" % ("ok" if ok else "FAIL", name))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description="supply-rail and pad-clamp resistance of the ring cells")
    ap.add_argument("--gds", default=os.path.join(HERE, "gf180_io_ring.gds"))
    ap.add_argument("--out")
    ap.add_argument("--step", type=float, default=1.0, help="longest mesh rectangle, um")
    ap.add_argument("--cells", nargs="+", default=CELLS)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    lay = pya.Layout()
    lay.read(args.gds)
    sets = tuple(VALUES) if args.out else ("typical",)
    pads = {c: pad_devices(c) for c in args.cells}
    twin, first = {}, {}
    for c in args.cells:
        twin[c] = first.setdefault((geometry(lay, c), repr(pads[c])), c)
    todo = sorted(set(twin.values()))
    with ProcessPoolExecutor(2) as pool:
        solved = dict(zip(todo, pool.map(solve_cell, [(args.gds, c, args.step, sets, pads[c]) for c in todo])))
    print("%-9s %-5s %14s %16s" % ("cell", "rail", "edge to edge", "rail to clamp"))
    for c in args.cells:
        for rail, row in solved[twin[c]]["rails"].items():
            clamp = row.get("rail_to_clamp_ohm")
            print("%-9s %-5s %10.3f ohm %s" % (c, rail, row["edge_to_edge_ohm"]["typical"],
                                               "%12.3f ohm" % clamp["typical"] if clamp else "%12s" % "-"))
    shown = False
    for c in args.cells:
        clamp = solved[twin[c]].get("pad_clamp")
        if not clamp:
            continue
        if not shown:
            shown = True
            print("%-9s %-24s %10s %s" % ("cell", "pad clamp path", "typical", "high" if args.out else ""))
        for rail, row in clamp.items():
            for what, label in (("landing_to_diode_ohm", "landing to diode"),
                                ("tap_to_rail_ohm", "tap ring to rail")):
                print("%-9s %-24s %10.3f ohm %s" % (
                    c, "%s, %s" % (label, rail), row[what]["typical"],
                    "%10.3f ohm" % row[what]["high"] if args.out else ""))
    if args.out:
        with open(args.gds, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        doc = {"gds": os.path.basename(args.gds), "sha256": digest, "step_um": args.step,
               "values": {k: dict(zip(("metal1_4_ohm_sq", "metal5_ohm_sq", "via_ohm"), v)) for k, v in VALUES.items()},
               "cells": {c: solved[twin[c]] for c in args.cells}}
        with open(args.out, "w") as f:
            json.dump(doc, f, indent=1)
            f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
