"""Prepare the DR-0009 tied-supply PVT and statistical requests for klt sim."""
from pathlib import Path
import runpy
import shutil
import sys

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))
sys.path.insert(0, str(SIM / "gpio-corners"))
import gen_requests as gpio
from gpio_common import DVDD, R_PULL, TEMPS, process_axis, request, write

# Use the same MOS section, passive sections, switches, seeds and sample size
# as the ring's DR-0010 campaign. No existing bench or DUT is modified.
mc = runpy.run_path(str(SIM / "mc" / "gen_requests.py"))
SUPPLIES = DVDD["3v3"]
ANALOG_STEP_V = 0.01
LOAD_A = 1e-6
GMIN = 1e-12
LEAK_25, LEAK_ALL = 100e-9, 250e-9
CURRENT_MAX, RESISTANCE_MAX = 1e-6, 1000.0
DIGITAL = ("xfer", "vol", "voh", "edges", "pullup", "pulldown")


def header(modeldir, switches):
    lines = ["* DR-0009 gpio_analog, common 3.3 V rails",
             f".include {modeldir}/design.ngspice", ".include gpio_analog.spice",
             ".control", "set num_threads=1", ".endc", f".options gmin={GMIN}"]
    if switches:
        g, m = switches
        lines.append(f".param sw_stat_global={g} sw_stat_mismatch={m}")
    return lines


def dut(k):
    pins = [p + k for p in (*gpio.PINS, "y", "pad", "ain", "dvdd", "dvdd")]
    return f"Xdut{k} {' '.join(pins)} 0 0 gpio_analog"


def digital(deck, supplies):
    build, _, analysis = gpio.DECKS[deck]
    measurements, lines = [], []
    for v in supplies:
        tag = f"_d{round(100 * v)}"
        pins, loads, rows = build(tag, v, v, gpio.MODES["3v3"])
        lines.append(f"Vdvdd{tag} dvdd{tag} 0 {v}")
        lines.extend(f"V{p}{tag} {p}{tag} 0 {pins.get(p, 0)}" for p in gpio.PINS)
        lines.extend([*loads, dut(tag)])
        for row in rows:
            if deck.startswith("pull"):
                row["limits"] = dict(min=R_PULL[0], max=R_PULL[1])
        measurements.extend(rows)
    return lines, analysis, measurements


def capacitance(supply):
    # Three independent unloaded pads at the same PVT corner. Bias the supply
    # at AC ground and excite each PAD by 1 V in the linearized AC analysis.
    lines, rows = [], []
    for tag, fraction in (("_low", 0), ("_mid", 0.5), ("_high", 1)):
        lines += [f"Vdvdd{tag} dvdd{tag} 0 {supply}",
                  f"Vpad{tag} pad{tag} 0 DC {supply * fraction} AC 1",
                  f"Xdut{tag} 0 0 0 0 0 y{tag} pad{tag} ain{tag} dvdd{tag} dvdd{tag} 0 0 gpio_analog"]
        rows.append(dict(name="cap" + tag, unit="F", expr=f"-imag(i(vpad{tag}))/(2*pi*1e6)"))
    return lines, {"kind": "ac", "args": "lin 1 1meg 1meg"}, rows


def sweep(supply, leakage_only=False, temp=None):
    # Integer sweep index, triangular PAD bias. Each descending leg starts
    # from the converged high endpoint. Nested DC steps the load on the same
    # device after the entire high-impedance sweep.
    n = round(supply / ANALOG_STEP_V)
    lines = [f"Vrail rail 0 {supply}", "Vscan scan 0 0",
             f"Bbias bias 0 V={ANALOG_STEP_V}*({n}-abs(v(scan)-{n}))",
             "Vsense bias pad 0", "Vsink ain sink 0", "Iload sink 0 0",
             "Xdut 0 0 0 0 0 y pad ain rail rail 0 0 gpio_analog"]
    args = f"Vscan 0 {2*n} 1"
    if leakage_only:
        limit = LEAK_25 if temp == 25 else LEAK_ALL
        rows = [dict(name="leakage", unit="A", expr="vecmax(abs(i(vsense)))",
                     limits={"max": limit})]
    else:
        args += f" Iload 0 {LOAD_A} {LOAD_A}"
        rows = [dict(name="points", unit="1", expr="length(v(pad))")]
    return lines, {"kind": "dc", "args": args}, rows


def generate(out, modeldir, probe=False):
    out.mkdir()
    shutil.copyfile(SIM.parent / "design/gpio_analog.spice", out / "gpio_analog.spice")
    typical = {"process": [process_axis()[0]], "temperature_c": [25]}
    corners = typical if probe else {"process": process_axis(), "temperature_c": TEMPS}

    def emit(name, spec, grid, switches=None, waves=False):
        lines, analysis, rows = spec
        if switches:
            rows = [row for row in rows if "limits" in row]
        req = request(name + ".sp", str(modeldir), analysis, rows, grid)
        if waves:
            req["options"].update(waveforms=True, keep_artifacts=True, save_vectors=[
                "v(scan)", "v(pad)", "v(ain)", "v(y)", "i(vsense)", "i(vrail)", "i(vsink)"])
        if switches:
            req["monte_carlo"] = dict(n=mc["MC_N"], seed=mc["MC_SEED"], vary="both")
            for row in rows:
                row["limits"]["target_yield"] = mc["TARGET_YIELD"]
        write(out, name, "\n".join(header(modeldir, switches) + lines) + "\n", req)

    supplies = [SUPPLIES[1]] if probe else SUPPLIES
    for v in supplies:
        emit(f"dc_{round(v*100)}", sweep(v), corners, waves=True)
        emit(f"ac_{round(v*100)}", capacitance(v), corners)
    for deck in DIGITAL:
        nominal = deck.startswith("pull")
        emit(deck, digital(deck, [SUPPLIES[1]] if nominal else supplies), typical if nominal else corners)
    if probe:
        return
    for control, switches in (("both", mc["BOTH"]), *mc["CONTROLS"].items()):
        for deck in ("xfer", "vol", "voh", "pullup", "pulldown", "leakage"):
            temps = TEMPS if control == "both" and not deck.startswith("pull") else [25]
            for t in temps:
                spec = (sweep(SUPPLIES[1], leakage_only=True, temp=t) if deck == "leakage"
                        else digital(deck, [SUPPLIES[1]]))
                if deck == "xfer":
                    spec = (spec[0], mc["decks"]("3v3")["xfer"]["analysis"], spec[2])
                emit(f"mc_{control}_{deck}_{t}C", spec,
                     {"process": [mc["PROCESS"]], "temperature_c": [t]}, switches)
