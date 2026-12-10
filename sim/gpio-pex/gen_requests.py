#!/usr/bin/env python3
"""Write the `klt pex` testbench requests for the GPIO cell: the item-5 requests, made pex-shaped.

    python3 -I gen_requests.py <outdir> <modeldir> <design-dir> [--probe]

The corner grid, decks and spec limits are the ones in ../gpio-corners/gen_requests.py,
unchanged: this calls its generator and rewrites each testbench. Two differences:

* `klt pex` swaps exactly one `.include` (the DUT) for the extracted netlist, so the PDK
  switch-parameter include (`design.ngspice`, only `.param` defaults) is inlined into the
  testbench body, which both legs then share.
* The positional `Xdut` line is rewritten to the extracted pin order, and the `.subckt gpio`
  header of the copied `gpio.spice` (in <outdir> only) is rewritten to that order: one
  subcircuit, no wrapper, every byte outside the header the design's own. `design/` and the
  corners generator are untouched.
* Decks are selected by what they instantiate, not by name: a request is kept only when its
  generated deck carries the `.include gpio.spice` card (the cell the pex run extracts); a deck
  for any other DUT (the `dvdd_pad` rail clamps `esd_rail` and `esd_rail_release`) is removed
  from the output directory, `.sp` and `.json`, so a new non-GPIO deck in the corner generator
  cannot break pex generation. The pin-order check stays strict for every selected deck.

--probe writes the single-corner requests (typical, 25 C) for a local debug run.
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "gpio-corners", "gen_requests.py")
# The DUT include card of a deck this run can extract. The corner generator emits
# `.include gpio.spice` for GPIO decks and `.include dvdd_pad.spice` for the rail
# clamps, while every deck's header COMMENT mentions `design/gpio.spice` -- so the
# selection matches the directive itself, never a mere mention of the cell.
DUT_INCLUDE = re.compile(r"^\.include\s+gpio\.spice\s*$", re.M)

# Pin order of the extracted `.SUBCKT gpio`, as `klt pex --tie-declared-pins` (klt 0.9.0) emits it:
# records/20261105T0900Z-probe/extracted-gpio.spice:21. klt reuses the testbench's positional
# `Xdut` line on both legs, so the line and the schematic-leg subckt are put in this order.
EXTRACTED_PINS = "A DVDD DVSS IE OE PAD PD PU VDD Y VSS".split()
# Design order (design/gpio.spice:2) -> the node the corner generator wires to each pin.
DESIGN_PINS = "A OE IE PU PD Y PAD DVDD VDD DVSS VSS".split()


def inline_params(text, modeldir):
    """Replace `.include <modeldir>/design.ngspice` with its non-comment cards."""
    path = os.path.join(modeldir, "design.ngspice")
    cards = [l for l in open(path).read().splitlines() if l.strip() and not l.lstrip().startswith("*")]
    pat = re.compile(r"^\.include\s+" + re.escape(path) + r"\s*$", re.M)
    if not pat.search(text):
        sys.exit("gpio-pex: gen_requests: no design.ngspice include to inline")
    return pat.sub("* design.ngspice (inlined: pex swaps exactly one .include)\n" + "\n".join(cards), text)


def reorder_xdut(text):
    """Rewrite each `Xdut<k> <11 design-order nodes> gpio` line to the extracted pin order."""
    def sub(m):
        nodes = m.group(2).split()
        if len(nodes) != len(DESIGN_PINS):
            sys.exit("gpio-pex: gen_requests: Xdut%s has %d nodes, expected %d" % (m.group(1), len(nodes), len(DESIGN_PINS)))
        by = dict(zip(DESIGN_PINS, nodes))
        return "Xdut%s %s %s" % (m.group(1), " ".join(by[p] for p in EXTRACTED_PINS), m.group(3))
    text, n = re.subn(r"^Xdut(\S*)\s+(.+?)\s+(gpio)\s*$", sub, text, flags=re.M)
    if not n:
        sys.exit("gpio-pex: gen_requests: no Xdut line to reorder")
    return text


def write_header_copy(out, designdir):
    """Write <out>/gpio.spice: the design cell with its `.subckt gpio` header in extracted pin order.

    Only the header card changes; every device line is the design's, byte for byte. The schematic
    body refers to its pins by name, so presenting them in the extracted order needs no wrapper."""
    # newline="" keeps CRLF/blank lines exactly as the design has them; only the header's own
    # characters (never the line break or what follows) are replaced.
    with open(os.path.join(designdir, "gpio.spice"), newline="") as f:
        text = f.read()
    m = re.search(r"^\.subckt[ \t]+gpio[ \t]+([^\r\n]*?)[ \t]*(?=\r?$)", text, flags=re.M | re.I)
    if not m or m.group(1).split() != DESIGN_PINS:
        sys.exit("gpio-pex: gen_requests: design/gpio.spice pin list is not the expected design order")
    # A continuation may follow blank or `*` comment lines; the generator only rewrites line one.
    if re.match(r"(?:\r?\n[ \t]*(?:\*[^\r\n]*)?)*\r?\n[ \t]*\+", text[m.end():]):
        sys.exit("gpio-pex: gen_requests: design/gpio.spice .subckt gpio card has a continuation line; unsupported")
    header = ".subckt gpio " + " ".join(EXTRACTED_PINS)
    with open(os.path.join(out, "gpio.spice"), "w", newline="") as f:
        f.write(text[:m.start()] + header + text[m.end():])


def main():
    args = sys.argv[1:]
    if len(args) not in (3, 4):
        sys.exit(__doc__)
    out, modeldir, designdir = args[:3]
    r = subprocess.run([sys.executable, "-I", SRC] + args, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr)
    write_header_copy(out, designdir)
    for stem in r.stdout.split():
        sp = os.path.join(out, stem + ".sp")
        text = open(sp).read()
        if not DUT_INCLUDE.search(text):
            for ext in (".sp", ".json"):
                os.remove(os.path.join(out, stem + ext))
            continue
        text = reorder_xdut(inline_params(text, modeldir))
        open(sp, "w").write(text)
        print(stem)


if __name__ == "__main__":
    main()
