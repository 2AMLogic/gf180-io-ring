#!/usr/bin/env python3
"""Write the `klt pex` testbench requests for the GPIO cell: the item-5 requests, made pex-shaped.

    python3 -I gen_requests.py <outdir> <modeldir> <design-dir> [--probe]

The corner grid, decks and spec limits are the ones in ../gpio-corners/gen_requests.py,
unchanged: this calls its generator and rewrites each testbench. What differs:

* `klt pex` swaps exactly one `.include` (the DUT) for the extracted netlist, so the PDK
  switch-parameter include (`design.ngspice`, only `.param` defaults) is inlined into the
  testbench body, which both legs then share.
* Every selected deck must carry an `Xdut` line that instantiates `gpio`: with none, both legs
  measure the same empty bench and `klt pex` reports a pass. Pin order is left as it is: `run.sh`
  passes the `.subckt gpio` order of the copied `gpio.spice` to `klt pex --pins`.
* Decks are selected by what they instantiate, not by name: a request is kept only when its
  generated deck carries the `.include gpio.spice` card (the cell the pex run extracts); a deck
  for any other DUT (the `dvdd_pad` rail clamps `esd_rail` and `esd_rail_release`) is removed
  from the output directory, `.sp` and `.json`, so a new non-GPIO deck in the corner generator
  cannot break pex generation.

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

# On a single-line X card, the subcircuit name is the last positional field,
# before any named parameters or ngspice end-of-line comment.
INSTANCE_TAIL = re.compile(r";|//|\s\$|\s+params:|\s+[^\s=]+\s*=", re.I)


def has_gpio_instance(text):
    for line in text.splitlines():
        if line.lstrip().lower().startswith("xdut"):
            fields = INSTANCE_TAIL.split(line, maxsplit=1)[0].split()
            if len(fields) >= 3 and fields[-1].lower() == "gpio":
                return True
    return False


def inline_params(text, modeldir):
    """Replace `.include <modeldir>/design.ngspice` with its non-comment cards."""
    path = os.path.join(modeldir, "design.ngspice")
    cards = [l for l in open(path).read().splitlines() if l.strip() and not l.lstrip().startswith("*")]
    pat = re.compile(r"^\.include\s+" + re.escape(path) + r"\s*$", re.M)
    if not pat.search(text):
        sys.exit("gpio-pex: gen_requests: no design.ngspice include to inline")
    return pat.sub("* design.ngspice (inlined: pex swaps exactly one .include)\n" + "\n".join(cards), text)


def main():
    args = sys.argv[1:]
    if len(args) not in (3, 4):
        sys.exit(__doc__)
    out, modeldir = args[:2]
    r = subprocess.run([sys.executable, "-I", SRC] + args, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr)
    for stem in r.stdout.split():
        sp = os.path.join(out, stem + ".sp")
        text = open(sp).read()
        if not DUT_INCLUDE.search(text):
            for ext in (".sp", ".json"):
                os.remove(os.path.join(out, stem + ext))
            continue
        if not has_gpio_instance(text):
            sys.exit(f"gpio-pex: gen_requests: {stem}: no Xdut line instantiates gpio")
        text = inline_params(text, modeldir)
        open(sp, "w").write(text)
        print(stem)


if __name__ == "__main__":
    main()
