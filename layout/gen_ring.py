# gf180-io-ring layout generator (issue #15).
#
#   klayout -b -r layout/gen_ring.py            # from the repo root
#
# Writes layout/gf180_io_ring.gds. Pure KLayout-Python, no network, no
# timestamps in the stream, so two runs are byte-identical.
#
# What is drawn: the six cells of design/*.spice (gpio, dvdd_pad, dvss_pad,
# core_pad, corner, filler) plus 1/5 um filler variants, and io_ring, the closed
# ring around an empty core. Geometry follows spec/io-ring.md "Geometry".
# Devices are placed from the netlists (W, L, nf) inside guard rings and wired
# from the same netlists: S/D straps and gate contacts on Metal2, tap rings tied
# to their rail, a small grid router (Metal2/3/4) for the nets, and pre-planned
# Metal4 trunks that tie every rail stub of a net together. The rails cross each
# cell as full-height Metal5 stripes; in the corner the stripes turn as nested
# L shapes. Wide Metal3/4 straps join the stripes to the rail clamp (issue #253).
# In gpio the bond landing meets its two clamp diodes and their tap rings meet
# their rails through wide metal and arrays of cuts (issue #256).
# layout/rail_resistance.py measures all of it. LVS (#17) is the proof of
# connectivity. Nothing here is ESD-rated or qualified.
import heapq
import math
import os
import re

import pya

try:
    HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:  # pragma: no cover - older klayout -r
    HERE = os.path.abspath("layout")
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "gf180_io_ring.gds")

# gf180mcu layer numbers: libs.tech/klayout/tech/gf180mcu.lyp, open_pdks f6eeac7
L = {
    "COMP": (22, 0), "NWELL": (21, 0), "POLY": (30, 0), "PPLUS": (31, 0),
    "NPLUS": (32, 0), "CONT": (33, 0), "M1": (34, 0), "V1": (35, 0),
    "M2": (36, 0), "V2": (38, 0), "M3": (42, 0), "V3": (40, 0),
    "M4": (46, 0), "V4": (41, 0), "M5": (81, 0), "PAD": (37, 0),
    "DUALGATE": (55, 0), "ESD": (24, 0), "DIODE_MK": (115, 5), "MOS_CAP_MK": (166, 5), "BNDRY": (0, 0),
    "M1_LBL": (34, 10), "M2_LBL": (36, 10), "M3_LBL": (42, 10),
    "M4_LBL": (46, 10), "M5_LBL": (81, 10),
}
VIA_AT = ("V2", "V3")  # via between routing layer l and l + 1 (M2/M3/M4)
ROUTE_LAYERS = ("M2", "M3", "M4")

PITCH, DEPTH, CORNER = 75.0, 350.0, 355.0
SIDE_FILL = 10.0  # the ring's filler cell is the 10 um variant
DBU = 0.001

layout = pya.Layout()
layout.dbu = DBU
LI = {k: layout.layer(*v) for k, v in L.items()}


def um(v):
    return int(round(v / DBU))


def box(cell, layer, x0, y0, x1, y1):
    cell.shapes(LI[layer]).insert(pya.Box(um(x0), um(y0), um(x1), um(y1)))


def label(cell, layer, text, x, y):
    cell.shapes(LI[layer]).insert(pya.Text(text, um(x), um(y)))


# --- rail stubs (spec Geometry): Metal3/4/5, 1 um wide, both cell edges -------
# The spec gives each rail's y extent; per-stub heights (7 or 15 um) are
# chosen here so that no two rails overlap on an edge.
# (net, y0, y1). DVDD spans 118-341, DVSS 70-348.4 (top stub shortened to fit
# above DVDD), core rails at the spec's four y ranges.
STUBS = [
    ("DVSS", 70.0, 85.0), ("DVDD", 118.0, 133.0), ("DVSS", 136.0, 151.0),
    ("DVDD", 160.0, 175.0), ("DVSS", 190.0, 205.0), ("DVDD", 208.0, 223.0),
    ("DVSS", 226.0, 241.0), ("VSS", 246.0, 253.0), ("VDD", 254.0, 261.0),
    ("DVSS", 264.0, 279.0), ("DVDD", 280.0, 295.0), ("VDD", 310.0, 317.0),
    ("VSS", 318.0, 325.0), ("DVDD", 326.0, 341.0), ("DVSS", 342.4, 348.4),
]
RAIL_LAYERS = ["M3", "M4", "M5"]


def check_stubs():
    ext = {}
    for net, a, b in STUBS:
        lo, hi = ext.get(net, (1e9, -1e9))
        ext[net] = (min(lo, a), max(hi, b))
    assert ext["DVDD"] == (118.0, 341.0), ext
    assert ext["DVSS"] == (70.0, 348.4), ext
    ys = sorted((a, b) for _, a, b in STUBS)
    for (a0, b0), (a1, b1) in zip(ys, ys[1:]):
        assert b0 < a1, "stub overlap %s %s" % ((a0, b0), (a1, b1))


def stub_stack(cell, x0, x1, y0, y1, net):
    for lyr in RAIL_LAYERS:
        box(cell, lyr, x0, y0, x1, y1)
    # one column of Via3/Via4 at 0.56 um pitch joins the three layers
    xc = (x0 + x1) / 2.0
    y = y0 + 0.4
    while y + 0.26 <= y1 - 0.2:
        for v in ("V3", "V4"):
            box(cell, v, xc - 0.13, y, xc + 0.13, y + 0.26)
        y += 0.56
    for lyr in ("M3_LBL", "M4_LBL", "M5_LBL"):
        label(cell, lyr, net, xc, (y0 + y1) / 2.0)


def rails(cell, width=PITCH, height=DEPTH):
    """Rail stubs on both edges, joined across the cell by a Metal5 stripe of full stub height."""
    for net, a, b in STUBS:
        for x0, x1 in ((0.0, 1.0), (width - 1.0, width)):
            stub_stack(cell, x0, x1, a, b, net)
        box(cell, "M5", 0.0, a, width, b)


# --- wiring: terminals, rail trunks, grid router -------------------------------
# Routing grid shared by the pad cells (Metal2 vertical-preferred, Metal3
# horizontal-preferred, Metal4 vertical-preferred). Nodes are 0.78 um apart,
# wires 0.4 um wide, via pads 0.46 um, so two wires on adjacent tracks keep
# 0.38 um. Rail trunks sit on the first columns (Metal4) and tie every stub of
# a net to one conductor; the router connects everything else.
GP, GX0, NX = 0.78, 2.4, 91          # x_i = 2.4 + 0.78 i: i = 90 mirrors i = 0
GY0, NY = 64.0, 364                  # rows span y = 64 ... 347.1 (below the pad)
WIRE, VPAD, VIA = 0.4, 0.46, 0.26
VIA_ENC, GRID = 0.2, 0.005           # wide metal around a via array; manufacturing grid
INFLATE = 0.6        # M2 nodes this close to another net's M2 shape are unusable
SPACE = 0.3          # stub-to-foreign-M2 clearance
TRUNK_I = {"DVSS": 0, "DVDD": 2, "VSS": 4, "VDD": 6}
BUCKET = 4.0


def gx(i):
    return GX0 + GP * i


def gy(j):
    return GY0 + GP * j


# --- arrays of cuts ------------------------------------------------------------
PADCUT = 0.62   # cut pitch of the pad-clamp arrays: 0.36 um between cuts, the array value of Vn.2b


class Cuts:
    """Via cuts of one cell by layer. put() drops a cut only where no cut of that layer is
    within PADCUT, so arrays never crowd each other or the router's own cuts."""

    def __init__(self, cell):
        self.cell, self.at = cell, {}

    def near(self, cut, x, y):
        """Whether a cut of layer `cut` lies within PADCUT of (x, y)."""
        kx, ky = math.floor(x / PADCUT), math.floor(y / PADCUT)
        for a in (kx - 1, kx, kx + 1):
            for b in (ky - 1, ky, ky + 1):
                for u, v in self.at.get(cut, {}).get((a, b), ()):
                    if (u - x) ** 2 + (v - y) ** 2 < (PADCUT - GRID) ** 2:
                        return True
        return False

    def add(self, cut, x, y):
        """One cut at (x, y), wherever the others are."""
        k = (math.floor(x / PADCUT), math.floor(y / PADCUT))
        self.at.setdefault(cut, {}).setdefault(k, []).append((x, y))
        box(self.cell, cut, x - VIA / 2, y - VIA / 2, x + VIA / 2, y + VIA / 2)

    def put(self, cut, pts):
        """A cut at each lattice point that is clear; an array that would be empty is an error."""
        n = 0
        for x, y in pts:
            if not self.near(cut, x, y):
                self.add(cut, x, y)
                n += 1
        assert n, "%s: empty %s array" % (self.cell.name, cut)


def lattice(x0, y0, x1, y1, keep, dx=0.0, dy=0.0):
    """Points at PADCUT spacing about the centre of (x0,y0)-(x1,y1), moved by (dx, dy), that
    satisfy keep(x, y)."""
    cx, cy = (x0 + x1) / 2.0 + dx, (y0 + y1) / 2.0 + dy
    nx, ny = int((x1 - x0) / PADCUT / 2) + 1, int((y1 - y0) / PADCUT / 2) + 1
    xs = [round((cx + k * PADCUT) / GRID) * GRID for k in range(-nx, nx + 1)]
    ys = [round((cy + m * PADCUT) / GRID) * GRID for m in range(-ny, ny + 1)]
    return [(x, y) for y in ys for x in xs if keep(x, y)]


def inside(rects, m=0.0):
    """keep() for lattice(): the points whose cut keeps m of metal around it inside one of `rects`."""
    m += VIA / 2
    return lambda x, y: any(r[0] + m <= x <= r[2] - m and r[1] + m <= y <= r[3] - m for r in rects)


class Wiring:
    def __init__(self, cell):
        self.cell = cell
        self.occ = {}      # (layer, i, j) -> net: node carries drawn metal of net
        self.blk = {}      # (0, i, j) -> net or "#": too close to foreign M2
        self.m2 = []       # (net, x0, y0, x1, y1) every drawn M2 shape
        self.hash = {}
        self.terms = {}    # net -> [(x, y)] M2 points awaiting a grid node
        self.groups = {}   # net -> [[node, ...]] metal already on the grid
        self.unrouted = []
        self.cuts = Cuts(cell)
        self.inwide = set()  # (layer, i, j) nodes inside a wide shape; an array joins it to its neighbour layer

    # -- M2 shapes ------------------------------------------------------------
    def m2rect(self, net, x0, y0, x1, y1, draw=True):
        if draw:
            box(self.cell, "M2", x0, y0, x1, y1)
        k = len(self.m2)
        self.m2.append((net, x0, y0, x1, y1))
        for bx in range(int(x0 // BUCKET), int(x1 // BUCKET) + 1):
            for by in range(int(y0 // BUCKET), int(y1 // BUCKET) + 1):
                self.hash.setdefault((bx, by), []).append(k)
        i0 = max(0, math.ceil((x0 - INFLATE - GX0) / GP))
        i1 = min(NX - 1, math.floor((x1 + INFLATE - GX0) / GP))
        j0 = max(0, math.ceil((y0 - INFLATE - GY0) / GP))
        j1 = min(NY - 1, math.floor((y1 + INFLATE - GY0) / GP))
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                cur = self.blk.get((0, i, j))
                self.blk[(0, i, j)] = net if cur in (None, net) else "#"

    def conflict(self, net, x0, y0, x1, y1):
        seen = set()
        for bx in range(int((x0 - SPACE) // BUCKET), int((x1 + SPACE) // BUCKET) + 1):
            for by in range(int((y0 - SPACE) // BUCKET), int((y1 + SPACE) // BUCKET) + 1):
                for k in self.hash.get((bx, by), ()):
                    if k in seen:
                        continue
                    seen.add(k)
                    n, a, b, c, d = self.m2[k]
                    if n != net and a < x1 + SPACE and c > x0 - SPACE \
                            and b < y1 + SPACE and d > y0 - SPACE:
                        return True
        return False

    def via1(self, net, x, y):
        box(self.cell, "V1", x - VIA / 2, y - VIA / 2, x + VIA / 2, y + VIA / 2)
        self.m2rect(net, x - VPAD / 2, y - VPAD / 2, x + VPAD / 2, y + VPAD / 2)

    def terminal(self, net, x, y, route=True):
        """One net label per terminal; route=False for a terminal already on drawn metal."""
        if route:
            self.terms.setdefault(net, []).append((x, y))
        label(self.cell, "M2_LBL", net, x, y)

    # -- gate / diffusion contacts -------------------------------------------
    def m1_contact(self, net, xc, yc, route=True):
        """M1 pad with V1 + M2 pad at (xc, yc); registers the terminal."""
        box(self.cell, "M1", xc - 0.25, yc - 0.25, xc + 0.25, yc + 0.25)
        self.via1(net, xc, yc)
        self.terminal(net, xc, yc, route)

    def poly_contact(self, net, xc, yc, route=True):
        box(self.cell, "POLY", xc - POLY_PAD, yc - POLY_PAD, xc + POLY_PAD, yc + POLY_PAD)
        box(self.cell, "CONT", xc - CT / 2, yc - CT / 2, xc + CT / 2, yc + CT / 2)
        self.m1_contact(net, xc, yc, route)

    # -- wide metal -------------------------------------------------------------
    @staticmethod
    def nodes_near(x0, y0, x1, y1):
        """Grid (i, j) inside the closed box, clipped to the grid."""
        i0, i1 = max(0, math.ceil((x0 - GX0) / GP)), min(NX - 1, math.floor((x1 - GX0) / GP))
        j0, j1 = max(0, math.ceil((y0 - GY0) / GP)), min(NY - 1, math.floor((y1 - GY0) / GP))
        return [(i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1)]

    def wide(self, l, net, x0, y0, x1, y1):
        """Draw a wide shape on routing layer l (1 = Metal3, 2 = Metal4). Grid nodes inside it
        belong to `net`, and only `net` may use the nodes close to its edge (close_gaps fills
        the slivers this leaves). Returns the nodes inside."""
        box(self.cell, ROUTE_LAYERS[l], x0, y0, x1, y1)
        half, keep, nodes = VPAD / 2, VPAD / 2 + SPACE, []
        for i, j in self.nodes_near(x0 - keep, y0 - keep, x1 + keep, y1 + keep):
            x, y = gx(i), gy(j)
            if x0 + half <= x <= x1 - half and y0 + half <= y <= y1 - half:
                assert self.occ.get((l, i, j)) in (None, net), (net, l, x, y)
                self.occ[(l, i, j)] = net
                nodes.append((l, i, j))
                self.inwide.add((l, i, j))
            elif x0 - keep < x < x1 + keep and y0 - keep < y < y1 + keep:
                assert self.occ.get((l, i, j)) in (None, net), (net, l, x, y)
                cur = self.blk.get((l, i, j))
                self.blk[(l, i, j)] = net if cur in (None, net) else "#"
        return nodes

    def plate(self, net, x0, y0, x1, y1):
        """Draw a wide Metal2 shape; returns the grid nodes inside it."""
        self.m2rect(net, x0, y0, x1, y1)
        half = VPAD / 2
        nodes = [(0, i, j) for i, j in self.nodes_near(x0 + half, y0 + half, x1 - half, y1 - half)]
        for nd in nodes:
            assert self.occ.get(nd) in (None, net), (net, nd)
            self.occ[nd] = net
        return nodes

    def via_array(self, cut, x0, y0, x1, y1, pitch):
        """Cuts at `pitch` centred in the overlap (x0,y0)-(x1,y1) of two wide shapes."""
        def ticks(a, b):
            n = int((b - a - 2 * VIA_ENC - VIA) / pitch + 1e-9) + 1
            first = (a + b - (n - 1) * pitch) / 2
            return [round((first + k * pitch) / GRID) * GRID for k in range(n)]
        for y in ticks(y0, y1):
            for x in ticks(x0, x1):
                box(self.cell, cut, x - VIA / 2, y - VIA / 2, x + VIA / 2, y + VIA / 2)

    # -- rail trunks ------------------------------------------------------------
    def trunks(self, stubs, width=PITCH, skip=()):
        """Metal4 trunk per rail net on each side, Metal3 bars from every stub. The Metal5
        stripes join the two sides, so both trunks of a net are one group for the router.
        A net in `skip` has its stripes tied by wide straps instead."""
        for net, ti in TRUNK_I.items():
            if net in skip:
                continue
            ss = [(a, b) for n, a, b in stubs if n == net]
            for side in (0, 1):
                i = ti if side == 0 else NX - 1 - ti
                x = gx(i)
                rows = []
                for a, b in ss:
                    j = min(range(NY), key=lambda jj: abs(gy(jj) - (a + b) / 2))
                    assert a + 0.3 <= gy(j) <= b - 0.3, (net, a, b)
                    rows.append(j)
                    ex = 0.6 if side == 0 else width - 0.6
                    box(self.cell, "M3", min(ex, x) - 0.2, gy(j) - 0.2, max(ex, x) + 0.2, gy(j) + 0.2)
                    lo, hi = sorted((i, 0 if side == 0 else NX - 1))
                    for ii in range(lo, hi + 1):
                        self.occ[(1, ii, j)] = net
                    self.via23(1, x, gy(j))
                box(self.cell, "M4", x - 0.2, gy(min(rows)) - 0.2, x + 0.2, gy(max(rows)) + 0.2)
                nodes = [(2, i, j) for j in range(min(rows), max(rows) + 1)]
                for nd in nodes:
                    self.occ[nd] = net
                self.on_rail(net, nodes)

    def on_rail(self, net, nodes):
        """Grid nodes of metal that the Metal5 stripes already join to the rest of `net`."""
        gs = self.groups.setdefault(net, [[]])
        gs[0].extend(nodes)

    def close_gaps(self, layer="M2", gap=0.15):
        """Fill sub-minimum gaps between drawn Metal2 shapes (morphological
        close). The deck's spacing rule is geometric, so a 0.1 um sliver
        between two shapes of the same net is a violation; a gap this small
        between two nets would be a short, which check_connectivity.py catches."""
        shapes = self.cell.shapes(LI[layer])
        reg = pya.Region(shapes)
        closed = reg.sized(int(gap / layout.dbu), 2).sized(-int(gap / layout.dbu), 2)
        shapes.clear()
        shapes.insert(closed)

    def via23(self, l, x, y):
        """Via between routing layer l and l+1 with pads on both."""
        self.cuts.add(VIA_AT[l], x, y)
        for lyr in (ROUTE_LAYERS[l], ROUTE_LAYERS[l + 1]):
            box(self.cell, lyr, x - VPAD / 2, y - VPAD / 2, x + VPAD / 2, y + VPAD / 2)

    # -- terminal -> grid node ---------------------------------------------------
    def stub(self, x, y, nx, ny, order):
        h = WIRE / 2
        if order == 0:   # horizontal first, then vertical
            return [(min(x, nx) - h, y - h, max(x, nx) + h, y + h),
                    (nx - h, min(y, ny) - h, nx + h, max(y, ny) + h)]
        return [(x - h, min(y, ny) - h, x + h, max(y, ny) + h),
                (min(x, nx) - h, ny - h, max(x, nx) + h, ny + h)]

    def attach(self, net, x, y):
        i0, j0 = round((x - GX0) / GP), round((y - GY0) / GP)
        cands = sorted(((di, dj) for di in range(-10, 11) for dj in range(-10, 11)),
                       key=lambda t: (gx(i0 + t[0]) - x) ** 2 + (gy(j0 + t[1]) - y) ** 2)
        for di, dj in cands:
            i, j = i0 + di, j0 + dj
            if not (0 <= i < NX and 0 <= j < NY):
                continue
            key = (0, i, j)
            if not self.usable(key, net):
                continue
            nxp, nyp = gx(i), gy(j)
            for order in (0, 1):
                rects = self.stub(x, y, nxp, nyp, order)
                pad = (nxp - VPAD / 2, nyp - VPAD / 2, nxp + VPAD / 2, nyp + VPAD / 2)
                if any(self.conflict(net, *r) for r in rects + [pad]):
                    continue
                for r in rects + [pad]:
                    self.m2rect(net, *r)
                self.occ[key] = net
                return key
        raise RuntimeError("no grid access for net %s at (%.2f, %.2f)" % (net, x, y))

    def usable(self, key, net):
        o = self.occ.get(key)
        return o == net or (o is None and self.blk.get(key) in (None, net))

    # -- router ------------------------------------------------------------------
    def route(self):
        groups = {n: [list(g) for g in gs] for n, gs in self.groups.items()}
        for net in sorted(self.terms):
            for (x, y) in self.terms[net]:
                groups.setdefault(net, []).append([self.attach(net, x, y)])
        order = sorted(groups, key=lambda n: (n not in TRUNK_I, self.span(groups[n])))
        for net in order:
            self.route_net(net, groups[net])
        return self.unrouted

    @staticmethod
    def span(gs):
        pts = [(gx(n[1]), gy(n[2])) for g in gs for n in g[:1]]
        xs, ys = zip(*pts)
        return (max(xs) - min(xs)) + (max(ys) - min(ys))

    def route_net(self, net, gs):
        if len(gs) < 2:
            return
        tree = set(gs[0])
        left = [set(g) for g in gs[1:]]
        while left:
            goal = {}
            for k, g in enumerate(left):
                for n in g:
                    goal[n] = k
            path = self.dijkstra(net, tree, goal)
            if path is None:
                self.unrouted.append(net)
                return
            k = goal[path[-1]]
            self.draw(net, path)
            tree |= set(path) | left[k]
            left.pop(k)

    def dijkstra(self, net, src, goal):
        dist = {n: 0 for n in src}
        prev = {}
        heap = [(0, n) for n in src]
        heapq.heapify(heap)
        while heap:
            d, n = heapq.heappop(heap)
            if d > dist.get(n, 1e18):
                continue
            if n in goal:
                path = [n]
                while path[-1] in prev:
                    path.append(prev[path[-1]])
                return path[::-1]
            l, i, j = n
            moves = []
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                horiz = di != 0
                pref = (not horiz) if l != 1 else horiz
                moves.append(((l, i + di, j + dj), 1.0 if pref else 3.0))
            for dl in (-1, 1):
                m = (l + dl, i, j)
                if 0 <= l + dl <= 2 and (self.joined(n, m) or
                                         not self.cuts.near(VIA_AT[min(l, l + dl)], gx(i), gy(j))):
                    moves.append((m, 6.0))
            for m, c in moves:
                if not (0 <= m[1] < NX and 0 <= m[2] < NY):
                    continue
                if not self.usable(m, net) and m not in goal:
                    continue
                nd = d + c
                if nd < dist.get(m, 1e18):
                    dist[m] = nd
                    prev[m] = n
                    heapq.heappush(heap, (nd, m))
        return None

    def joined(self, a, b):
        """Nodes of one grid point on neighbouring routing layers that lie inside wide shapes:
        an array of cuts joins them, so the router adds none."""
        return a in self.inwide and b in self.inwide

    def draw(self, net, path):
        h = WIRE / 2
        for a, b in zip(path, path[1:]):
            if a[0] == b[0]:
                xa, ya, xb, yb = gx(a[1]), gy(a[2]), gx(b[1]), gy(b[2])
                box(self.cell, ROUTE_LAYERS[a[0]], min(xa, xb) - h, min(ya, yb) - h,
                    max(xa, xb) + h, max(ya, yb) + h)
            elif not self.joined(a, b):
                self.via23(min(a[0], b[0]), gx(a[1]), gy(a[2]))
        for n in path:
            self.occ[n] = net


# --- device primitives --------------------------------------------------------
CT = 0.22        # contact
SD = 0.62        # source/drain column width
RING_W = 1.0     # tap ring width
NW_ENC = 0.6     # Nwell beyond its tap ring
WELL_GAP = 1.5 + 0.5 - 2 * NW_ENC    # between the wells of two groups place_group() stacks
IMP_ENC = 0.4    # Nplus/Pplus extension beyond a device's comp and gate region
# Rules of the PDK's own runset that klt's curated deck does not model (issue #276)
GATE_CT = 0.2    # side of a source/drain column to its contact: CO.7 asks 0.15 to the gate
CT_SPACE, CT_SPACE_ARRAY = 0.25, 0.28    # CO.2a; CO.2b in an array of 4 x 4 or more
POLY_LEAD = 0.3  # comp to the gate bar and its contact pad: PL.5a_MV, PL.5b_MV
POLY_PAD = 0.3   # half width of the poly pad under a gate contact
DG_POLY = 0.4    # Dualgate enclosure of poly: DV.8, and PL.9 with it
NW_SPACE = 1.7   # between Nwells of different nets, 5/6 V devices: NW.2b_MV


# Rail-clamp metal (issue #253): Metal2 plates over the fingers, Metal3 + Metal4 straps from the
# plates to the Metal5 stripes, a gate spine in the middle. Cut pitches are (Via1, Via2 and
# Via3, Via4); the core rails have half the stripe area and the tighter budget, so their cuts
# are at the 0.36 um array spacing.
CUTS = {"io": (0.8, 0.8, 1.0), "core": (0.62, 0.62, 0.62)}
STRAPS = 8                           # vertical straps, alternating supply and ground
STRAP_GAP = 0.5
FEED = ((1, 2), (0, 1))              # (side, strap) that feeds the trigger inverter: supply, ground
V3_FILL = 0.8                        # Via3 pitch along the whole core straps
SPINE_X, SPINE_W = 37.5, 2.0         # on grid column 45
# Free Metal5 beside the core stripes of core_pad: (net, y0, y1), drawn between the cell's stubs
# and 0.6 um from the stripes of the I/O rails, which are over 10 um wide (MT.2b).
CORE_M5 = [("VSS", 241.6, 246.0), ("VDD", 261.0, 263.4), ("VDD", 295.6, 310.0)]


def plate_span(y0, y1):
    """(source, drain) Metal2 plate y ranges over a finger drawn from y0 to y1."""
    ym = (y0 + y1) / 2.0
    return (ym + 0.2, y1), (y0, ym - 0.2)


def minus(a, b, holes):
    """The parts of (a, b) outside `holes`, bottom first."""
    out = []
    for h0, h1 in sorted(holes):
        if h1 <= a or h0 >= b:
            continue
        if h0 > a:
            out.append((a, h0))
        a = max(a, h1)
    return out + ([(a, b)] if b > a else [])


def contacts(cell, x0, y0, x1, y1, xenc, yenc):
    """Contacts over (x0,y0)-(x1,y1), xenc and yenc in from its sides, at the array spacing if
    there are four or more both ways."""
    def count(a, b, space):
        return math.floor((b - a - CT + 1e-9) / (CT + space)) + 1
    ax, bx, ay, by = x0 + xenc, x1 - xenc, y0 + yenc, y1 - yenc
    dense = min(count(ax, bx, CT_SPACE), count(ay, by, CT_SPACE)) >= 4
    space = CT_SPACE_ARRAY if dense else CT_SPACE
    for j in range(count(ay, by, space)):
        for i in range(count(ax, bx, space)):
            x, y = ax + i * (CT + space), ay + j * (CT + space)
            box(cell, "CONT", x, y, x + CT, y + CT)


def mos(cell, x, y, kind, w, l, nf, thick, rows, nets, wr, v1_pitch=None):
    """nf-finger MOS, W total split over fingers (and `rows` stacked blocks).
    nets = (drain, gate, source); the S/D columns get Metal2 straps
    (source = even columns at the top, drain = odd columns at the bottom) and
    the gates a poly bar with one contact. With `v1_pitch` each S/D column gets a
    column of Via1 over half the finger instead, and plate_row() draws the Metal2 over
    it. Returns (x1, y1) of the drawn extent (COMP + poly, before implant)."""
    per_row = nf // rows
    wf = w / nf
    pitch = l + SD
    width = per_row * pitch + SD
    ytop = y
    dg_y0 = dg_y1 = None
    for r in range(rows):
        y0 = ytop + 0.4
        y1 = y0 + wf
        box(cell, "COMP", x, y0, x + width, y1)
        for i in range(per_row):
            gx = x + SD + i * pitch
            box(cell, "POLY", gx, y0 - 0.3, gx + l, y1 + 0.3)
        for i in range(per_row + 1):
            sx = x + i * pitch
            contacts(cell, sx, y0, sx + SD, y1, GATE_CT, 0.12)
            box(cell, "M1", sx + 0.06, y0, sx + SD - 0.06, y1)
        imp = "NPLUS" if kind == "n" else "PPLUS"
        # implant overlaps the gate region by IMP_ENC (deck: nplus/pplus
        # enclosing poly2 and comp)
        box(cell, imp, x - IMP_ENC, y0 - IMP_ENC, x + width + IMP_ENC, y1 + IMP_ENC)
        dg_y0 = y0 if dg_y0 is None else dg_y0
        dg_y1 = y1
        drain, gate, source = nets
        for par, net, yv in ((0, source, y1 - 0.37), (1, drain, y0 + 0.37)):
            cols = [x + i * pitch + SD / 2 for i in range(par, per_row + 1, 2)]
            if v1_pitch:
                ya, yb = plate_span(y0, y1)[par]
                for xc in cols:
                    wr.via_array("V1", xc - SD / 2, ya, xc + SD / 2, yb, v1_pitch)
                wr.terminal(net, cols[0], (ya + yb) / 2, route=False)
                continue
            for xc in cols:
                wr.via1(net, xc, yv)
            if len(cols) > 1:
                wr.m2rect(net, cols[0] - VPAD / 2, yv - VPAD / 2, cols[-1] + VPAD / 2, yv + VPAD / 2)
            wr.terminal(net, cols[0], yv)
        g0, g1 = x + SD, x + SD + (per_row - 1) * pitch + l
        box(cell, "POLY", g0, y1 + POLY_LEAD, g1, y1 + 0.6 + POLY_PAD)
        wr.poly_contact(gate, g0 + min(l, 1.0) / 2, y1 + 0.6, route=not v1_pitch)
        ytop = y1 + 1.4
    if thick:
        # one marker over all stacked rows, so no sub-minimum gap between rows
        box(cell, "DUALGATE", x - 0.4, dg_y0 - 0.3 - DG_POLY, x + width + 0.4, dg_y1 + 0.6 + POLY_PAD + DG_POLY)
    return x + width, ytop - 0.4


def tap_ring(cell, x0, y0, x1, y1, kind, net):
    """Non-broken tap ring around (x0,y0)-(x1,y1): P+ tap for 'p' substrate
    (tied DVSS/VSS), N+ tap inside an Nwell for 'n' well (tied DVDD/VDD).
    Returns the ring's outer extent."""
    o = RING_W
    ox0, oy0, ox1, oy1 = x0 - o, y0 - o, x1 + o, y1 + o
    imp = "PPLUS" if kind == "p" else "NPLUS"
    for (a, b, c, d) in ((ox0, oy0, ox1, y0), (ox0, y1, ox1, oy1),
                         (ox0, y0, x0, y1), (x1, y0, ox1, y1)):
        box(cell, "COMP", a, b, c, d)
        box(cell, imp, a - 0.16, b - 0.16, c + 0.16, d + 0.16)
        contacts(cell, a, b, c, d, 0.2, 0.2)
        box(cell, "M1", a, b, c, d)
    if kind == "n":
        box(cell, "NWELL", ox0 - NW_ENC, oy0 - NW_ENC, ox1 + NW_ENC, oy1 + NW_ENC)
    label(cell, "M1_LBL", net, ox0 + 0.5, oy0 + 0.5)
    return ox0, oy0, ox1, oy1


def ring(cell, x0, y0, x1, y1, kind, net, wr):
    """A tap ring tied to its rail through one Metal2 point (Wiring.terminal)."""
    ox0, oy0, ox1, oy1 = tap_ring(cell, x0, y0, x1, y1, kind, net)
    wr.via1(net, ox0 + 0.5, (y0 + y1) / 2)
    wr.terminal(net, ox0 + 0.5, (y0 + y1) / 2)
    return ox0, oy0, ox1, oy1


def parse_spice(path):
    """-> list of dict(name, model, params) for X (device) lines; joined
    continuation lines. Skips the sch_path comment and .subckt lines."""
    text = open(path).read().replace("\n+", " ")
    devs = []
    for ln in text.splitlines():
        if not ln.startswith("X"):
            continue
        tok = ln.split()
        model = next(t for t in tok if re.match(r"(nfet|pfet|cap_nmos)_", t))
        prm = {}
        for t in tok:
            m = re.match(r"(L|W|nf|c_width|c_length|m)=([0-9.]+)u?$", t)
            if m:
                prm[m.group(1)] = float(m.group(2))
        nets = tuple(tok[1:5]) if model.startswith(("nfet", "pfet")) else tuple(tok[1:3])
        devs.append({"name": tok[0], "model": model, "p": prm, "n": nets})
    return devs


def classify(d):
    m = d["model"]
    return ("n" if m.startswith("nfet") else "p", m.endswith("06v0"))


def diode_sizes(path):
    """name -> (width, length) in um of every diode card `D.. a b model area='w * l '` in a netlist."""
    out = {}
    with open(path) as fh:
        text = fh.read()
    for ln in text.replace("\n+", " ").splitlines():
        m = re.match(r"^(D\S+) \S+ \S+ \S+ area='([0-9.]+)u \* ([0-9.]+)u ' pj=", ln)
        if m:
            out[m.group(1)] = (float(m.group(2)), float(m.group(3)))
    return out


MAXW = 67.5


def add_to_row(rows, nets, length, x0, x1, y0, y1):
    """Extend the last plated row if the device sits beside it, else start a new one."""
    if rows and rows[-1][4] == y0:
        x0 = rows.pop()[2]
    rows.append((nets, length, x0, x1, y0, y1))


def place_group(cell, devs, y, kind, thick, net, wr, plated=None):
    """Pack single/multi-finger devices of one flavour into rows inside a tap
    ring tied to `net`. Returns the y above the group's outer ring. `plated` is
    (device name, Via1 pitch, list): that device is drawn for plate_row(), and each row
    of it is appended to the list as (nets, L, x0, x1, y0, y1)."""
    x0 = RING_W + 1.5 + 1.0
    cx, cy, rowh, xmax, first = x0, y + RING_W + 1.5, 0.0, x0, True
    for d in devs:
        p = d["p"]
        nf = int(p.get("nf", 1))
        rows = 1
        while (nf // rows) * (p["L"] + SD) + SD > MAXW - 1.0 and rows < nf:
            rows += 1
        wf = p["W"] / nf
        w_est = (nf // rows) * (p["L"] + SD) + SD
        # `m=` copies are drawn as separate devices: klt lvs expands m into unit devices
        for _ in range(int(p.get("m", 1))):
            if cx + w_est > x0 + MAXW and not first:
                cx, cy, rowh = x0, cy + rowh + 2.5, 0.0
            v1 = plated[1] if plated and d["name"] == plated[0] else None
            ex, ey = mos(cell, cx, cy, kind, p["W"], p["L"], nf, thick, rows,
                         d["n"][:3], wr, v1)
            if v1:
                assert rows == 1, d["name"]
                add_to_row(plated[2], d["n"][:3], p["L"], cx, ex, cy + 0.4, cy + 0.4 + wf)
            label(cell, "M1_LBL", d["name"], cx, cy)
            rowh = max(rowh, ey - cy)
            xmax = max(xmax, ex)
            cx = ex + 2.5
            first = False
    gx1 = max(xmax, x0 + 10.0)
    gy1 = cy + rowh + 1.0
    ring(cell, x0 - 1.5, y + RING_W + 0.5, gx1 + 1.5, gy1 + 0.0, "p" if kind == "n" else "n", net, wr)
    return gy1 + RING_W + 1.5


def place_clamp_array(cell, d, y, net, wr, thick, v1_pitch):
    """The `m=` copies of the clamp FET as rows of 2 + 2 devices, with a shared P+ tap bar
    between the two pairs and the usual ring around: every NCOMP stays within the 5/6 V
    substrate-tap distance (comp.tap_distance.psub.mv.1) of a ring side or the bar.
    Returns the y above the group, its plated rows and the x range of the tap bar."""
    p = d["p"]
    nf = int(p["nf"])
    x0 = RING_W + 1.5 + 1.0
    cx, cy, rowh, xmax = x0, y + RING_W + 1.5, 0.0, x0
    bar_x = None
    rows = []
    for k in range(int(p["m"])):
        if k % 4 == 0 and k:
            cx, cy = x0, cy + rowh + 2.5
        if k % 4 == 2:
            bar_x = cx
            cx += 1.0 + 1.5
        ex, ey = mos(cell, cx, cy, "n", p["W"], p["L"], nf, thick, 1, d["n"][:3], wr, v1_pitch)
        label(cell, "M1_LBL", d["name"], cx, cy)
        fy0, fy1 = cy + 0.4, cy + 0.4 + p["W"] / nf
        if thick:   # the ESD implant follows each device's Nplus: none on the P+ taps (ESD.3b, ESD.7)
            box(cell, "ESD", cx - IMP_ENC, fy0 - IMP_ENC, ex + IMP_ENC, fy1 + IMP_ENC)
        add_to_row(rows, d["n"][:3], p["L"], cx, ex, fy0, fy1)
        rowh = ey - cy
        xmax = max(xmax, ex)
        cx = ex + 2.5 if k % 4 != 1 else ex + 1.5
    gy1 = cy + rowh + 1.0
    ring(cell, x0 - 1.5, y + RING_W + 0.5, xmax + 1.5, gy1, "p", net, wr)
    bx0, bx1 = bar_x, bar_x + 1.0
    by0, by1 = y + RING_W + 0.5, gy1
    box(cell, "COMP", bx0, by0, bx1, by1)
    box(cell, "PPLUS", bx0 - 0.16, by0 - 0.16, bx1 + 0.16, by1 + 0.16)
    contacts(cell, bx0, by0, bx1, by1, 0.2, 0.2)
    box(cell, "M1", bx0, by0, bx1, by1)
    assert d["n"][3] == d["n"][2] == net, d["name"]     # the bar ties to the source plates
    return gy1 + RING_W + 1.5, rows, (bx0, bx1)


def plate_row(row, wr):
    """The Metal2 of one plated row: a source plate over the upper half of all its fingers, a
    drain plate over the lower half, a bar over the gate contacts. The plates run on to the
    gate spine if the row stops short of it. Returns [(net, x0, x1, y0, y1)] of the plates."""
    (drain, gate, source), length, x0, x1, y0, y1 = row
    px0, px1 = min(x0, SPINE_X - SPINE_W / 2), max(x1, SPINE_X + SPINE_W / 2)
    out = []
    for net, (a, b) in zip((source, drain), plate_span(y0, y1)):
        wr.on_rail(net, wr.plate(net, px0, a, px1, b))
        out.append((net, px0, px1, a, b))
    gx0 = x0 + SD + min(length, 1.0) / 2
    wr.m2rect(gate, gx0 - VPAD / 2, y1 + 0.6 - VPAD / 2, max(x1 - SD, gx0 + VPAD / 2), y1 + 0.6 + VPAD / 2)
    return out


def clamp_metal(cell, wr, clamp_rows, inverter_rows, bar, xs, cuts, bands, m5):
    """The metal between the rail stripes and the rail clamp.

    Over the clamp, STRAPS vertical straps on Metal3 and Metal4 alternate between supply and
    ground, with the gate spine in the middle. The spine and one strap per rail (FEED) run on
    down to the trigger inverter, on Metal4 only, so the router keeps Metal3 there. A feed
    strap skips the clamp rows below its lowest stripe: the inverter then sees the rail, not
    the clamp's own voltage drop. With `bands`, each stripe of the two rails also has Metal4
    of its own net across the whole strap range `xs`; the other net's straps pass under it on
    Metal3. `m5` lists the Metal5 of the two rails beyond the stripes."""
    v1, v23, v4 = cuts
    supply, spine_net, ground = clamp_rows[0][0]
    plates = [pl for row in inverter_rows + clamp_rows for pl in plate_row(row, wr)]
    for net, _, _, a, b in plates[2 * len(inverter_rows):]:
        if net == ground:
            wr.via_array("V1", bar[0], a, bar[1], b, v1)
    for (_, gate, _), length, x0, _, _, y1 in inverter_rows:      # the trigger node
        wr.terminal(gate, x0 + SD + min(length, 1.0) / 2, y1 + 0.6)
    ylo, yhi = clamp_rows[0][4], clamp_rows[-1][5]
    half = SPINE_W / 2
    # taps of the spine: the clamp's gate bars and the inverter's drain plates
    taps = [(spine_net, SPINE_X - half, SPINE_X + half, r[5] + 0.6 - VPAD / 2, r[5] + 0.6 + VPAD / 2) for r in clamp_rows]
    foot = {n: min([ylo] + [a for m, _, _, a, _ in plates if m == n]) for n in (supply, ground, spine_net)}
    stripes = {n: [(a, b) for m, a, b in STUBS if m == n and b > ylo and a < yhi] for n in (supply, ground)}
    band = {n: stripes[n] if bands else [] for n in (supply, ground)}

    def vertical(net, x0, x1, bottom, top, tap, fill):
        holes = [(a - STRAP_GAP, b + STRAP_GAP) for n in band if n != net for a, b in band[n]]
        m4 = minus(bottom, top, holes)
        nodes = wr.wide(1, net, x0, ylo, x1, top)
        for a, b in m4:
            nodes += wr.wide(2, net, x0, a, x1, b)
        for n, px0, px1, a, b in tap:
            qx0, qx1 = max(x0, px0), min(x1, px1)
            if n != net or qx1 - qx0 < 1.0 or b <= bottom:
                continue
            if b < ylo:
                nodes += wr.wide(1, net, qx0, a, qx1, b)
            wr.via_array("V2", qx0, a, qx1, b, v23)
            for c, e in m4:
                if min(b, e) - max(a, c) > VPAD - GRID and not (fill and a > ylo - GRID):
                    wr.via_array("V3", qx0, max(a, c), qx1, min(b, e), v23)
        for c, e in m4 if fill else ():
            wr.via_array("V3", x0, max(c, ylo), x1, e, V3_FILL)
        return nodes, m4

    nodes, _ = vertical(spine_net, SPINE_X - half, SPINE_X + half, foot[spine_net], yhi + 0.6 + VPAD / 2, taps + plates, False)
    wr.groups.setdefault(spine_net, [[]])[0].extend(nodes)
    mid, per_side = half + STRAP_GAP, STRAPS // 2
    for side, (xa, xb) in enumerate(((xs[0], SPINE_X - mid), (SPINE_X + mid, xs[1]))):
        w = int((xb - xa - (per_side - 1) * STRAP_GAP) / per_side / GRID) * GRID
        for k in range(per_side):
            net = (supply, ground)[k % 2]
            x0 = xa + k * (w + STRAP_GAP)
            first = min(a for a, _ in stripes[net])
            feed = FEED[net == ground] == (side, k)
            bottom = min(foot[net] if feed else ylo, first)
            top = max([yhi] + [b for _, b in stripes[net]])
            tap = [pl for pl in plates if not (feed and ylo <= pl[3] < first)]
            nodes, m4 = vertical(net, x0, x0 + w, bottom, top, tap, bands)
            wr.on_rail(net, nodes)
            for a, b in ([] if bands else [(a, b) for m, a, b in STUBS if m == net]) + [(a, b) for m, a, b in m5 if m == net]:
                for c, e in m4:
                    if min(b, e) - max(a, c) >= 1.0:
                        wr.via_array("V4", x0, max(a, c), x0 + w, min(b, e), v4)
    for net in band:
        for a, b in band[net]:
            wr.on_rail(net, wr.wide(2, net, xs[0], a, xs[1], b))
            wr.via_array("V4", xs[0], a, xs[1], b, v4)
    for net, a, b in m5:
        box(cell, "M5", 1.5, a, PITCH - 1.5, b)


# --- pad clamps of gpio (issue #256) ---------------------------------------------
# The landing carries Metal3 and Metal4 under all of it, each clamp diode a plate of Metal2,
# Metal3 and Metal4 that reaches the landing on Metal3 and Metal4, and each diode's tap ring a
# frame of Metal1 to Metal4 around three sides of it: IN to the diode's plate, `a` and `b` out to
# the free metal on either side, and up to FTOP. The DVSS frame lies under the DVSS stripe that
# crosses the cell; a block of DVDD Metal5 comes down to the DVDD frame. Between the layers,
# arrays of cuts on a PADCUT lattice. The landing and the blocks carry no grid node.
LAND = (7.5, 2.0, 67.5, 62.0)    # Metal5 landing (spec Geometry)
OPEN = (9.5, 4.0, 65.5, 60.0)    # its pad opening: no cut under it
IN = 1.0                         # how far a frame reaches from the ring towards the diode's plate
FTOP = 97.5                      # where a frame ends above the ring: 1.0 um below the first device group
# From the left: the diode's x, its tap ring inside (x0,y0)-(x1,y1), the tap kind, the rail, how
# far the frame reaches left and right of the ring, and the Metal5 over the frame where the cell
# does not already draw its stripe there. The DVDD block is a wide tab over the frame on three
# stems to the stripe, each under 30 um wide: Metal5 may not run wider than that without slots
# (MSLOT5.1), and the landing is the only Metal5 of the cell that is exempt, being under a pad.
# Each diode is 17.8 x 17.8 um (DR-0011), 7.8 um wider than a 10 um one, so each ring is that much
# wider and the two frames share what is left between them and the trunk columns (x = 1.3 to 70).
# The size is read from the netlist (diode_sizes): klt lvs does not compare a diode's area.
CLAMPS = [
    (6.0, (4.5, 66.5, 25.3, 87.3), "p", "DVSS", 2.2, 8.0, ()),
    (46.0, (44.5, 66.5, 65.3, 87.3), "n", "DVDD", 7.7, 3.7,
     ((1.5, 86.5, 73.5, 97.5), (1.5, 97.5, 29.5, 118.0), (31.5, 97.5, 59.5, 118.0), (61.5, 97.5, 73.5, 118.0))),
]


def both(a, b):
    """keep() for lattice(): the points that satisfy a and b."""
    return lambda x, y: a(x, y) and b(x, y)


def diode(cell, wr, x, y, kind, area_w, area_h, net):
    """diode_nd2ps_06v0 (N+/Psub) or diode_pd2nw_06v0 (P+/Nwell), area_w x area_h as in the netlist, on its plate: Metal2
    over it and on to 0.5 um below the frame over its ring (tap_frame), Metal3 and Metal4 the
    same and on down to the landing. A Via1 array over the diode, Via2 and Via3 over the plate.
    The plate is on the grid as `net` (Wiring.on_rail)."""
    box(cell, "COMP", x, y, x + area_w, y + area_h)
    box(cell, "DIODE_MK", x, y, x + area_w, y + area_h)
    box(cell, "DUALGATE", x - 0.5, y - 0.5, x + area_w + 0.5, y + area_h + 0.5)
    if kind == "n":
        box(cell, "NPLUS", x - 0.2, y - 0.2, x + area_w + 0.2, y + area_h + 0.2)
    else:
        box(cell, "PPLUS", x - 0.2, y - 0.2, x + area_w + 0.2, y + area_h + 0.2)
        box(cell, "NWELL", x - 1.0, y - 1.0, x + area_w + 1.0, y + area_h + 1.0)
    contacts(cell, x, y, x + area_w, y + area_h, 0.3, 0.3)
    m1 = (x + 0.2, y + 0.2, x + area_w - 0.2, y + area_h - 0.2)
    box(cell, "M1", *m1)
    plate = (x, y - 0.1, x + area_w, y + area_h + 1.0)
    run = (x, LAND[3], x + area_w, plate[3])
    nodes = wr.plate(net, *plate)
    for l in (1, 2):
        nodes += wr.wide(l, net, *run)
    wr.on_rail(net, nodes)
    wr.cuts.put("V1", lattice(*m1, inside([m1], 0.1)))
    wr.cuts.put("V2", lattice(*plate, inside([plate], VIA_ENC)))
    wr.cuts.put("V3", lattice(*run, inside([run], VIA_ENC), PADCUT / 2, PADCUT / 2))


def tap_frame(cell, wr, x0, y0, x1, y1, kind, net, a, b, m5):
    """The tap ring of a clamp diode (tap_ring around (x0,y0)-(x1,y1)) in a frame of Metal1, Metal2,
    Metal3 and Metal4: IN towards the diode's plate on both sides, `a` and `b` beyond the ring, up
    to FTOP above it, open towards the landing, where that plate passes. The bottom bar of the ring
    gets Metal1 and Metal2 only, under the plate and on down towards the landing. `m5` lists the
    Metal5 that carries the rail over the frame, drawn by the caller. Via1 over the frame and the
    strip, Via2 and Via3 over the frame, Via4 where it lies under `m5`. The frame is on the grid as
    `net`, already tied to the rail (Wiring.on_rail)."""
    ox0, oy0, ox1, oy1 = tap_ring(cell, x0, y0, x1, y1, kind, net)
    fx0, fx1 = ox0 - a, ox1 + b
    bars = [(fx0, oy0, x0 - IN, FTOP), (x1 + IN, oy0, fx1, FTOP), (fx0, y1, fx1, FTOP)]
    strip = (fx0, oy0 - 2.5, fx1, oy0 + 1.9)
    nodes = wr.plate(net, *strip)
    for r in [strip] + bars:
        box(cell, "M1", *r)
    for r in bars:
        nodes += wr.plate(net, *r)
    for l in (1, 2):
        for r in bars:
            nodes += wr.wide(l, net, *r)
    wr.on_rail(net, nodes)
    frame, under = inside(bars, VIA_ENC), inside(m5, VIA_ENC)
    all5 = (min(r[0] for r in m5), min(r[1] for r in m5), max(r[2] for r in m5), max(r[3] for r in m5))
    wr.cuts.put("V4", lattice(*all5, both(under, frame)))
    wr.cuts.put("V3", lattice(fx0, oy0, fx1, FTOP, frame, PADCUT / 2, PADCUT / 2))
    wr.cuts.put("V2", lattice(fx0, oy0, fx1, FTOP, frame))
    wr.cuts.put("V1", lattice(fx0, oy0, fx1, FTOP, inside(bars + [strip], VIA_ENC)))


def mos_cap(cell, x, y, w, h, thick, gate, body, wr):
    box(cell, "COMP", x, y, x + w, y + h)
    box(cell, "MOS_CAP_MK", x, y, x + w, y + h)
    box(cell, "POLY", x + 1.0, y - 0.3, x + w - 1.0, y + h + 0.3)
    box(cell, "NPLUS", x - IMP_ENC, y - IMP_ENC, x + w + IMP_ENC, y + h + IMP_ENC)
    if thick:
        box(cell, "DUALGATE", x - 0.5, y - 0.3 - DG_POLY, x + w + 0.5, y + h + 1.15 + DG_POLY)
    # gate: poly lead above the plate; body: both diffusion strips beside the poly
    box(cell, "POLY", x + 1.0, y + h, x + 2.2, y + h + 1.15)
    wr.poly_contact(gate, x + 1.6, y + h + 0.8)
    for sx in (x + 0.2, x + w - 0.8):
        contacts(cell, sx, y + 0.3, sx + 0.6, y + h - 0.3, 0.19, 0.19)
        box(cell, "M1", sx, y + 0.3, sx + 0.6, y + h - 0.3)
        wr.via1(body, sx + 0.3, y + h / 2)
        wr.terminal(body, sx + 0.3, y + h / 2)


# --- cells --------------------------------------------------------------------
def new_cell(name, strapped=()):
    c = layout.create_cell(name)
    box(c, "BNDRY", 0, 0, PITCH, DEPTH)
    rails(c)
    wr = Wiring(c)
    wr.trunks(STUBS, skip=strapped)
    return c, wr


def pad_landing(c, wr):
    """The landing: Metal5 with the pad opening (spec Geometry), Metal3 and Metal4 under all of it.
    Via4 and Via3 arrays sit in the 2 um between the opening and the edge of the landing, none
    under the opening. No grid node lies on it; the plates of the diodes (diode) reach it."""
    x0, y0, x1, y1 = LAND
    box(c, "M5", x0, y0, x1, y1)
    box(c, "PAD", *OPEN)
    label(c, "M5_LBL", "PAD", (x0 + x1) / 2.0, (y0 + y1) / 2.0)
    for l in (1, 2):
        wr.wide(l, "PAD", x0, y0, x1, y1)
    ox0, oy0, ox1, oy1 = OPEN
    m = VIA_ENC + VIA / 2      # the cut's centre, this far from the opening and from the edge

    def rim(x, y):
        return (x0 + m <= x <= x1 - m and y0 + m <= y <= y1 - m
                and not (ox0 - m < x < ox1 + m and oy0 - m < y < oy1 + m))
    wr.cuts.put("V4", lattice(x0, y0, x1, y1, rim))
    wr.cuts.put("V3", lattice(x0, y0, x1, y1, rim, PADCUT / 2, PADCUT / 2))


def pin(c, name, x, y, wr, layer="M2"):
    box(c, layer, x - 0.5, y - 0.5, x + 0.5, y + 0.5)
    label(c, layer + "_LBL", name, x, y)
    wr.m2rect(name, x - 0.5, y - 0.5, x + 0.5, y + 0.5, draw=False)
    wr.terminal(name, x, y)


def pick(devs, kind, thick, bulk, names=None, skip=()):
    out = []
    for d in devs:
        if d["name"] in skip or (names is not None and d["name"] not in names):
            continue
        if classify(d) == (kind, thick) and d["n"][3] == bulk:
            out.append(d)
    return out


# gpio: core-side pins on Metal2 along the top edge, port order of gpio.spice
GPIO_CORE_PINS = [(n, 12.0 + i * 10.0, 347.5)
                  for i, n in enumerate(("A", "OE", "IE", "PU", "PD", "Y"))]


def build_gpio():
    c, wr = new_cell("gpio")
    pad_landing(c, wr)
    devs = parse_spice(os.path.join(ROOT, "design", "gpio.spice"))
    by = {d["name"]: d for d in devs}
    # pad-side clamps (spec ESD network, 17.8 x 17.8 um by DR-0011): D_dn then D_up, each in
    # its own tap ring (1.5 um clear of the diode): PAD is the N+ side of D_dn
    # and the P+ side of D_up. Both meet the landing and their ring meets its rail
    # through wide metal (CLAMPS). Both are the size the netlist gives and one size, and
    # each ring in CLAMPS is 1.5 um around its diode.
    sizes = diode_sizes(os.path.join(ROOT, "design", "gpio.spice"))
    assert set(sizes) == {"D_up", "D_dn"} and len(set(sizes.values())) == 1, sizes
    diode_w, diode_h = sizes["D_up"]
    for x, (rx0, ry0, rx1, ry1), tap, rail, a, b, m5 in CLAMPS:
        want = (x - 1.5, 66.5, x + diode_w + 1.5, 66.5 + 1.5 + diode_h + 1.5)
        assert [round(v, 3) for v in (rx0, ry0, rx1, ry1)] == [round(v, 3) for v in want], (rail, rx0, ry0, rx1, ry1)
        diode(c, wr, x, ry0 + 1.5, "n" if tap == "p" else "p", diode_w, diode_h, "PAD")
        for r in m5:
            box(c, "M5", *r)
        tap_frame(c, wr, rx0, ry0, rx1, ry1, tap, rail, a, b, m5 or ((0.0, STUBS[0][1], PITCH, STUBS[0][2]),))
    # output driver devices: PMOS in Nwell + N+ ring, NMOS + P+ ring; every
    # group shares one bulk net, so the ring ties exactly that net
    y = 98.0
    drv = ("XMN_drv", "XMP_drv")
    todo = [("n", True, "DVSS", ("XMN_drv",), ()), ("p", True, "DVDD", ("XMP_drv",), ()),
            ("n", True, "DVSS", None, drv), ("p", True, "DVDD", None, drv),
            ("p", True, "VDD", None, ()), ("n", True, "VSS", None, ())]
    placed, well = 0, None      # `well`: the net of the Nwell just below, if there is one
    for kind, thick, bulk, names, skip in todo:
        g = pick(devs, kind, thick, bulk, names, skip)
        if g:
            placed += len(g)
            if kind == "p" and well not in (None, bulk):
                y += NW_SPACE - WELL_GAP
            y = place_group(c, g, y, kind, thick, bulk, wr)
            well = bulk if kind == "p" else None
    assert y < 240, y
    yc = max(y, 250.0)
    for kind, bulk in (("n", "VSS"), ("p", "VDD")):
        g = pick(devs, kind, False, bulk)
        placed += len(g)
        yc = place_group(c, g, yc, kind, False, bulk, wr)
    assert placed == len(devs), (placed, len(devs))
    assert yc < 346, "gpio overflows the cell: %s" % yc
    for n, px, py in GPIO_CORE_PINS:
        pin(c, n, px, py, wr)
    assert not wr.route(), wr.unrouted
    for lyr in ROUTE_LAYERS:
        wr.close_gaps(lyr)
    return c


def build_clamp_pad(name):
    devs = parse_spice(os.path.join(ROOT, "design", name + ".spice"))
    caps = [d for d in devs if d["model"].startswith("cap")]
    fets = [d for d in devs if d["model"].startswith(("nfet", "pfet"))]
    clamps = [d for d in fets if d["name"].startswith("XMN_clamp")]
    assert len(clamps) == 1, "%s: expected one XMN_clamp* device, found %d" % (name, len(clamps))
    clamp = clamps[0]
    thick = classify(clamp)[1]
    gnd, rail = clamp["n"][2], clamp["n"][0]
    # The core rails have two short stripes each, both within the clamp group, so the straps tie
    # them and take the place of their trunks. The I/O rails reach below it and keep theirs.
    strapped = () if thick else (rail, gnd)
    c, wr = new_cell(name, strapped)
    edge = max(gx(i) for n, i in TRUNK_I.items() if n not in strapped) + VPAD / 2 + STRAP_GAP
    rest = [d for d in fets if d is not clamp]
    y = 70.0
    for cp in caps:
        p = cp["p"]
        x = 37.0 - p["c_width"] / 2.0
        mos_cap(c, x, y + 2.0, p["c_width"], p["c_length"], cp["model"].endswith("06v0"),
                cp["n"][0], cp["n"][1], wr)
        if thick:
            label(c, "M1_LBL", cp["name"], x, y + 2.0)
        y += p["c_length"] + 8.0
    # the trigger inverter drives the clamp gate, so its supply and output are plated too
    cuts, inverter = CUTS["io" if thick else "core"], []
    for kind, bulk in (("n", gnd), ("p", rail)):
        group = [d for d in rest if classify(d)[0] == kind]
        drivers = [d["name"] for d in group if d["n"][0] == clamp["n"][1]]
        assert len(drivers) == 1, (name, kind, drivers)
        y = place_group(c, group, y, kind, thick, bulk, wr, (drivers[0], cuts[0], inverter))
    y, rows, bar = place_clamp_array(c, clamp, y + 4.0, gnd, wr, thick, cuts[0])
    clamp_metal(c, wr, rows, inverter, bar, (edge, PITCH - edge), cuts, not thick, [] if thick else CORE_M5)
    assert y < 346, "%s overflows: %s" % (name, y)
    assert not wr.route(), wr.unrouted
    for lyr in ROUTE_LAYERS:
        wr.close_gaps(lyr)
    return c


def build_filler(name, width):
    c = layout.create_cell(name)
    box(c, "BNDRY", 0, 0, width, DEPTH)
    # fillers carry the rails through as one stripe per net edge-to-edge
    for net, a, b in STUBS:
        for lyr in RAIL_LAYERS:
            box(c, lyr, 0.0, a, width, b)
    return c


def build_corner():
    c = layout.create_cell("corner")
    box(c, "BNDRY", 0, 0, CORNER, CORNER)
    # rail stubs on the right edge (x=354..355, mate with the next pad cell)
    # and on the top edge (y=354..355), same ordinate list, so the turn closes
    # The turn: each stub's Metal5 runs on as an L of full stub width with its elbow at
    # (a, a). A stub further from the pad edge has its elbow further in, so the L's nest.
    for net, a, b in STUBS:
        stub_stack(c, CORNER - 1.0, CORNER, a, b, net)
        stub_stack_h(c, a, b, CORNER - 1.0, CORNER, net)
        box(c, "M5", a, a, CORNER, b)
        box(c, "M5", a, a, b, CORNER)
    # The ties between the L's of one net: per net an L of Metal4 (vertical trunk x_k
    # joined to a horizontal trunk y_k at their corner), Metal3 bars from every
    # right-edge stub to the vertical trunk and from every top-edge stub down to the
    # horizontal one. Nets nest (outer x_k, y_k first), so no two trunks cross.
    for k, net in enumerate(("DVSS", "DVDD", "VSS", "VDD")):
        xk = yk = CORNER - 2.6 - 1.6 * k
        mids = [(a + b) / 2.0 for n, a, b in STUBS if n == net]
        for m in mids:
            box(c, "M3", xk - 0.2, m - 0.2, CORNER - 0.6, m + 0.2)   # right stub -> trunk
            box(c, "V3", xk - 0.13, m - 0.13, xk + 0.13, m + 0.13)
            box(c, "M3", m - 0.2, yk - 0.2, m + 0.2, CORNER - 0.6)   # top stub -> trunk
            box(c, "V3", m - 0.13, yk - 0.13, m + 0.13, yk + 0.13)
        box(c, "M4", xk - 0.2, min(mids) - 0.2, xk + 0.2, yk + 0.2)
        box(c, "M4", min(mids) - 0.2, yk - 0.2, xk + 0.2, yk + 0.2)
    return c


def stub_stack_h(cell, xa, xb, y0, y1, net):
    for lyr in RAIL_LAYERS:
        box(cell, lyr, xa, y0, xb, y1)
    yc = (y0 + y1) / 2.0
    x = xa + 0.4
    while x + 0.26 <= xb - 0.2:
        for v in ("V3", "V4"):
            box(cell, v, x, yc - 0.13, x + 0.26, yc + 0.13)
        x += 0.56
    for lyr in ("M3_LBL", "M4_LBL", "M5_LBL"):
        label(cell, lyr, net, (xa + xb) / 2.0, yc)


def build_ring():
    ring_c = layout.create_cell("io_ring")
    side = 5 * PITCH + SIDE_FILL
    total = 2 * CORNER + side
    seq = ["gpio", "dvdd_pad", "gpio", "dvss_pad", "core_pad", "filler"]
    width = {"filler": SIDE_FILL}
    cellref = {n: layout.cell(n) for n in
               ("gpio", "dvdd_pad", "dvss_pad", "core_pad", "corner", "filler")}
    origins = [(0, 0), (total, 0), (total, total), (0, total)]
    gp = 0
    for rotation, (x, y) in enumerate(origins):  # R0, R90, R180, R270
        side_tr = pya.Trans(rotation, False, um(x), um(y))
        ring_c.insert(pya.CellInstArray(cellref["corner"].cell_index(), side_tr))
        t = CORNER
        for n in seq:
            w = width.get(n, PITCH)
            tr = side_tr * pya.Trans(um(t), 0)
            ring_c.insert(pya.CellInstArray(cellref[n].cell_index(), tr))
            if n == "gpio":
                lbl = "PAD%d" % gp
                p = tr * pya.Point(um(37.5), um(32.0))
                ring_c.shapes(LI["M5_LBL"]).insert(pya.Text(lbl, p.x, p.y))
                for pn, px, py in GPIO_CORE_PINS:
                    q = tr * pya.Point(um(px), um(py))
                    ring_c.shapes(LI["M2_LBL"]).insert(
                        pya.Text(pn + str(gp), q.x, q.y))
                gp += 1
            t += w
    return ring_c


check_stubs()
build_gpio()
build_clamp_pad("dvdd_pad")
build_clamp_pad("dvss_pad")
build_clamp_pad("core_pad")
build_corner()
build_filler("filler", SIDE_FILL)
build_filler("filler_1", 1.0)
build_filler("filler_5", 5.0)
top = build_ring()

# spec Geometry: every cell's bbox is exactly its nominal size
for name, (w, h) in {"gpio": (PITCH, DEPTH), "dvdd_pad": (PITCH, DEPTH),
                     "dvss_pad": (PITCH, DEPTH), "core_pad": (PITCH, DEPTH),
                     "filler": (SIDE_FILL, DEPTH), "filler_5": (5.0, DEPTH),
                     "filler_1": (1.0, DEPTH), "corner": (CORNER, CORNER)}.items():
    bb = layout.cell(name).bbox()
    assert (bb.left, bb.bottom, bb.right, bb.top) == (0, 0, um(w), um(h)), (name, bb)

# every cut is drawn once: a coincident copy changes no check, only the stream
for c in layout.each_cell():
    for cut in ("V1", "V2", "V3", "V4"):
        at = [str(s.bbox()) for s in c.shapes(LI[cut]).each()]
        assert len(at) == len(set(at)), "%s: %d coincident %s cuts" % (c.name, len(at) - len(set(at)), cut)

opts = pya.SaveLayoutOptions()
opts.format = "GDS2"
opts.gds2_write_timestamps = False
opts.gds2_write_cell_properties = False
opts.gds2_libname = "gf180_io_ring"
layout.write(OUT, opts)
print("wrote", OUT, "top =", top.name)
