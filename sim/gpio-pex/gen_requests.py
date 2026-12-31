#!/usr/bin/env python3
"""Write the `klt pex` testbench requests for the GPIO cell: the item-5 requests, made pex-shaped.

    python3 -I gen_requests.py <outdir> <modeldir> <design-dir> [--probe] [--rail-clamps]

With --rail-clamps, select just the unpowered esd_rail and esd_core_rail decks and
check the driven node against each pad's own pin order. Otherwise, select GPIO decks.

The corner grid, decks and spec limits are the ones in ../gpio-corners/gen_requests.py,
unchanged: this calls its generator and rewrites each testbench. What differs:

* `klt pex` swaps exactly one `.include` (the DUT) for the extracted netlist, so the PDK
  switch-parameter include (`design.ngspice`, only `.param` defaults) is inlined into the
  testbench body, which both legs then share.
* Every selected GPIO deck must carry an `Xdut` line that instantiates `gpio`: with none, both legs
  measure the same empty bench and `klt pex` reports a pass. Pin order is left as it is: `run.sh`
  passes the `.subckt gpio` order of the copied `gpio.spice` to `klt pex --pins`.
* GPIO decks are selected by what they instantiate, not by name: a request is kept only when its
  generated deck carries the `.include gpio.spice` card (the cell the pex run extracts); a deck
  for any other DUT (the `dvdd_pad` rail clamps `esd_rail` and `esd_rail_release`) is removed
  from the output directory, `.sp` and `.json`, so a new non-GPIO deck in the corner generator
  cannot break pex generation.

--probe writes the single-corner requests (typical, 25 C) for a local debug run.

    python3 -I gen_requests.py --target <deck.sp>

prints the DUT and its ordered pins for `klt pex --top` and `--pins`.
"""
import os
import re
import shutil
import tempfile
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pex_dut import RAIL_CLAMPS, extraction_target, header_pins, positional_fields  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "gpio-corners", "gen_requests.py")
# The DUT include card of a deck this run can extract. The corner generator emits
# `.include gpio.spice` for GPIO decks and `.include dvdd_pad.spice` for the rail
# clamps, while every deck's header COMMENT mentions `design/gpio.spice` -- so the
# selection matches the directive itself, never a mere mention of the cell.
DUT_INCLUDE = re.compile(r"^\.include\s+gpio\.spice\s*$", re.M)


def has_gpio_instance(text):
    """True if an `Xdut` card's subcircuit name, its last positional field, is `gpio`."""
    return any(len(f) >= 3 and f[0].lower().startswith("xdut") and f[-1].lower() == "gpio"
               for f in positional_fields(text))


def inline_params(text, modeldir):
    """Replace `.include <modeldir>/design.ngspice` with its non-comment cards."""
    path = os.path.join(modeldir, "design.ngspice")
    cards = [l for l in open(path).read().splitlines() if l.strip() and not l.lstrip().startswith("*")]
    pat = re.compile(r"^\.include\s+" + re.escape(path) + r"\s*$", re.M)
    if not pat.search(text):
        sys.exit("gpio-pex: gen_requests: no design.ngspice include to inline")
    return pat.sub("* design.ngspice (inlined: pex swaps exactly one .include)\n" + "\n".join(cards), text)


def generate(args):
    proc = subprocess.run([sys.executable, "-I", SRC, *args], capture_output=True, text=True)
    if proc.returncode:
        sys.exit(proc.stderr)
    return proc.stdout.split()


def main():
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "--target":
        print(*extraction_target(Path(args[1])))
        return
    rails = "--rail-clamps" in args
    if rails:
        args.remove("--rail-clamps")
    if len(args) == 2 and args[0] == "--pins":
        with open(args[1]) as f:
            print(",".join(header_pins(f.read())))
        return
    if len(args) not in (3, 4):
        sys.exit(__doc__)
    out, modeldir = args[:2]
    if rails:
        with tempfile.TemporaryDirectory() as source:
            generate([source, *args[1:]])
            out = Path(out)
            out.mkdir(parents=True, exist_ok=True)
            for stem, (cell, rail, ground) in RAIL_CLAMPS.items():
                src = Path(source)
                shutil.copyfile(src / (cell + ".spice"), out / (cell + ".spice"))
                shutil.copyfile(src / (stem + ".json"), out / (stem + ".json"))
                text = (src / (stem + ".sp")).read_text().split("\n", 1)[1]
                heading = (f"* Single {cell}, pulse on {rail}, return on {ground}. "
                           "Both edges of each rail share its external pin.\n")
                sp = out / (stem + ".sp")
                sp.write_text(heading + inline_params(text, modeldir))
                extraction_target(sp)
                print(stem)
        return
    for stem in generate(args):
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
    try:
        main()
    except (OSError, ValueError) as e:
        sys.exit(str(e))
