"""Replay the local voltage comparisons in proposed DR-0012 with ngspice 47.

Usage: python3 -I sim/check_dr0012.py /path/to/gf180mcuD/libs.tech/ngspice
"""
import argparse
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

SIM = Path(__file__).resolve().parent
IO = SIM / "gpio-corners/records/20261028T182957Z/requests"
CORE = SIM / "gpio-corners/records/20261223T101227Z/requests"
ROUTED = SIM / "rail-clamp-routed/records/20261223T101014Z/requests"


def replay(requests, name, models, process, temperature, expressions):
    """Evaluate scalar expressions on the completed DC point or transient vectors."""
    request = json.loads((requests / f"{name}.json").read_text())
    body = (requests / request["netlist"]).read_text().splitlines()
    deck = []
    for line in body:
        if line.startswith(".include "):
            filename = Path(line.split(maxsplit=1)[1]).name
            directory = models if filename == "design.ngspice" else requests
            line = f'.include "{directory / filename}"'
        deck.append(line)
    corner = next(c for c in request["corners"]["process"] if c["name"] == process)
    library = models / Path(request["models"]["lib"]).name
    deck.extend(f'.lib "{library}" {section}' for section in corner["sections"])
    deck.extend(m["spice"] for m in request["measurements"] if "spice" in m)
    analysis = request["analysis"]
    deck.extend([f".temp {temperature}", ".control", "set numdgt=12",
                 f"{analysis['kind']} {analysis['args']}"])
    if analysis["kind"] == "tran":
        # An interrupted transient can still have plausible extrema before it stops.
        expressions = {**expressions, "end_ns": "1e9 * vecmax(time)"}
    for label, expr in expressions.items():
        deck.extend([f"let {label} = {expr}", f"print {label}"])
    deck.extend(["quit", ".endc", ".end"])
    with TemporaryDirectory() as work:
        (Path(work) / "probe.cir").write_text("\n".join(deck) + "\n")
        run = subprocess.run(["ngspice", "-n", "-b", "probe.cir"], cwd=work,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    values = {}
    for line in run.stdout.splitlines():
        label, sep, value = line.partition(" = ")
        if sep and label in expressions:
            values[label] = float(value)
    if run.returncode or values.keys() != expressions.keys():
        raise RuntimeError(f"{name}: missing or failed probe\n{run.stdout}")
    if "end_ns" in values and not isclose(values["end_ns"], 130):
        raise ValueError(f"{name}: transient stopped at {values['end_ns']} ns")
    return values


def check(label, value, expected):
    print(f"{label}: {value:.6f} V")
    if not isclose(value, expected, abs_tol=0.001, rel_tol=0):
        raise ValueError(f"{label}: expected {expected} V within 1 mV")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path, help="directory containing the pinned ngspice inputs")
    models = parser.parse_args().models.resolve()
    report = json.loads((ROUTED.parent / "klt/core_single.json").read_text())
    env = report["environment"]
    digests = {m["name"]: m["source_sha256"] for m in env["staged_model_inputs"]}
    # design.ngspice is the routed request's only external netlist include.
    design, = (entry for entry in env["netlist_closure"] if entry["scope"] == "external")
    digests["design.ngspice"] = design["sha256"]
    for filename, digest in digests.items():
        if sha256((models / filename).read_bytes()).hexdigest() != digest:
            parser.error(f"{filename} differs from the archived model input")

    io = replay(IO, "esd_rail", models, "typical", 25,
                {"pmos_vds_max": "vecmax(v(xrail.gio) - v(dvdd))"})
    check("I/O inverter PMOS maximum VDS", io["pmos_vds_max"], 0.85215)
    core = replay(CORE, "esd_core_rail", models, "typical", 25,
                  {"nmos_vds_min": "vecmin(v(vdd))"})
    check("Core clamp NMOS minimum VDS", core["nmos_vds_min"], -0.03658)
    pad = replay(IO, "esd_pad", models, "typical", 25,
                 {"diode_v": "v(pad_up_hbm) - v(dvdd_up_hbm)"})
    check("GPIO upper diode at 1.33 A cell injection", pad["diode_v"], 1.113216)

    exprs = {"rail": "vecmax(v(vdd))", "trigger": "vecmax(abs(v(xpad.vss_t) - v(xpad.vdd_t)))"}
    row_labels = [f"c{row:02d}" for row in range(14)]
    for label in row_labels:
        exprs[label] = f"vecmax(v(xpad.vdd_{label}) - v(xpad.vss_{label}))"
    routed = replay(ROUTED, "core_single", models, "ss", 125, exprs)
    check("Routed injection-terminal peak", routed["rail"], 3.75710)
    check("Routed trigger maximum |VGS|", routed["trigger"], 3.60086)
    check("Routed maximum local clamp VDS", max(routed[label] for label in row_labels), 3.60091)


if __name__ == "__main__":
    main()
