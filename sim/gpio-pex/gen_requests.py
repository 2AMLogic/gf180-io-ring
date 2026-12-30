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

    python3 -I gen_requests.py --pins <gpio.spice>

prints that `.subckt gpio` pin order, comma-separated, for `run.sh` to hand to `klt pex --pins`.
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

# ngspice end-of-line comments, and where a card's positional fields end.
COMMENT = re.compile(r";|//|(?:^|\s)\$")
PARAMS = re.compile(r"\s+params:|\s+[^\s=]+\s*=", re.I)


def positional_fields(text):
    """The positional fields of each logical SPICE card: comments dropped, `+` lines joined first."""
    cards = []
    for line in text.splitlines():
        line = COMMENT.split(line, maxsplit=1)[0].strip()
        if not line or line.startswith("*"):
            continue
        if line.startswith("+") and cards:
            cards[-1] += " " + line[1:]
        else:
            cards.append(line)
    return [PARAMS.split(card, maxsplit=1)[0].split() for card in cards]


def has_gpio_instance(text):
    """True if an `Xdut` card's subcircuit name, its last positional field, is `gpio`."""
    return any(len(f) >= 3 and f[0].lower().startswith("xdut") and f[-1].lower() == "gpio"
               for f in positional_fields(text))


def header_pins(text):
    """The pins of `.subckt gpio` in their own spelling and order; empty if there is no such card."""
    for f in positional_fields(text):
        if [w.lower() for w in f[:2]] == [".subckt", "gpio"]:
            return f[2:]
    return []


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
    if len(args) == 2 and args[0] == "--pins":
        with open(args[1]) as f:
            print(",".join(header_pins(f.read())))
        return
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
