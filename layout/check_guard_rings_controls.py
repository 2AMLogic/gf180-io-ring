# Negative controls for layout/check_guard_rings.py (issue #306).
#
#   klayout -b -r layout/check_guard_rings_controls.py      # from the repo root
#
# Each control damages one ring in a scratch copy of the committed GDS and runs
# both checks on it: check_guard_rings.py must fail and name the cell and ring,
# check_connectivity.py must still pass. Nothing in the repository is written.
import os
import shutil
import subprocess
import sys
import tempfile

import pya

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.abspath("layout")
ROOT = os.path.dirname(HERE)
COMP, PPLUS, NPLUS, M1 = (22, 0), (31, 0), (32, 0), (34, 0)


def region(lay, cell, spec):
    return pya.Region(cell.begin_shapes_rec(lay.layer(*spec))).merged()


def replace(lay, cell, spec, new):
    shapes = cell.shapes(lay.layer(*spec))
    shapes.clear()
    shapes.insert(new)


def um(*v):
    return pya.Box(*[int(round(a * 1000)) for a in v])


def cut(spec, x0, y0, x1, y1):
    def apply(lay, cell):
        before = region(lay, cell, spec)
        after = before - pya.Region(um(x0, y0, x1, y1))
        assert after.area() < before.area(), "the cut removes nothing"
        replace(lay, cell, spec, after)
    return apply


def swap_implant(x0, y0, x1, y1):
    """Pplus of the ring with outer box (x0,y0)-(x1,y1), 1 um wide, moved to Nplus."""
    def apply(lay, cell):
        donut = pya.Region(um(x0 - 0.2, y0 - 0.2, x1 + 0.2, y1 + 0.2)) - \
            pya.Region(um(x0 + 1.2, y0 + 1.2, x1 - 1.2, y1 - 1.2))
        p = region(lay, cell, PPLUS)
        moved = p & donut
        assert not moved.is_empty()
        replace(lay, cell, PPLUS, p - donut)
        replace(lay, cell, NPLUS, region(lay, cell, NPLUS) + moved)
    return apply


# (name, cell, damage, text the failure must contain)
SMALL = "P+ ring around it"
CONTROLS = [
    ("diffusion gap, device-group ring", "dvdd_pad", cut(COMP, 8.0, 142.6, 8.5, 144.2),
     [SMALL, "diffusion open", "ring at (1.00, 118.50)-(16.00, 143.90)"]),
    ("diffusion gap, two-hole clamp ring", "dvdd_pad", cut(COMP, 8.0, 334.3, 8.5, 336.0),
     ["XMN_clampio#", SMALL, "diffusion open", "ring at (1.00, 167.30)-(74.28, 335.60)"]),
    ("implant gap", "dvdd_pad", cut(PPLUS, 8.0, 142.6, 8.5, 144.2),
     [SMALL, "implant open", "(1.00, 118.50)-(16.00, 143.90)"]),
    ("implant type swapped", "dvdd_pad", swap_implant(1.0, 118.5, 16.0, 143.9),
     [SMALL, "wrong type", "(1.00, 118.50)-(16.00, 143.90)"]),
    ("Metal1 gap beside the gpio diode frame", "gpio", cut(M1, 3.5, 80.0, 4.5, 80.5),
     ["D_dn#1: Metal1 open on the P+ ring at (3.50, 65.50)-(18.50, 88.30)"]),
]


def run(script, *extra):
    p = subprocess.run(["klayout", "-b", "-r", script] + list(extra), stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True)
    return p.returncode, p.stdout


bad = 0
with tempfile.TemporaryDirectory() as tmp:
    os.mkdir(os.path.join(tmp, "layout"))
    shutil.copytree(os.path.join(ROOT, "design"), os.path.join(tmp, "design"))
    shutil.copy(os.path.join(HERE, "check_connectivity.py"), os.path.join(tmp, "layout"))
    gds = os.path.join(tmp, "layout", "gf180_io_ring.gds")
    for title, name, damage, wanted in CONTROLS:
        lay = pya.Layout()
        lay.read(os.path.join(HERE, "gf180_io_ring.gds"))
        damage(lay, lay.cell(name))
        lay.write(gds)
        rc, out = run(os.path.join(HERE, "check_guard_rings.py"), "-rd", "gds=" + gds)
        fails = [ln for ln in out.splitlines() if ln.startswith("  FAIL %s:" % name)]
        caught = rc == 1 and any(all(w in ln for w in wanted) for ln in fails)
        others = [ln for ln in out.splitlines() if ln.startswith("  FAIL ") and ln not in fails]
        crc, cout = run(os.path.join(tmp, "layout", "check_connectivity.py"))
        ok = caught and not others and crc == 0
        print("%-40s %-8s ring check %s (%d devices), connectivity %s  %s" %
              (title, name, "fails" if rc else "passes", len(fails),
               "passes" if crc == 0 else "fails", "ok" if ok else "CONTROL FAILED"))
        if fails:
            print("    " + fails[0].strip())
        if not ok:
            print(out + cout)
        bad += not ok
sys.exit(1 if bad else 0)
