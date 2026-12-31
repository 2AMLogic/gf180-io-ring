"""DUT selection and pin binding for the GPIO and single-supply-pad PEX benches."""
import re
from pathlib import Path

from gpio_common import TEMPS, finite, process_axis, sha256_file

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


def header_pins(text, cell="gpio"):
    """The pins of the named subcircuit in their own spelling and order; empty if there is no such card."""
    for f in positional_fields(text):
        if [w.lower() for w in f[:2]] == [".subckt", cell]:
            return f[2:]
    return []


# (DUT, pulse entry, grounded return) in the single-pad unpowered item-5 decks.
RAIL_CLAMPS = {"esd_rail": ("dvdd_pad", "DVDD", "DVSS"),
               "esd_core_rail": ("core_pad", "VDD", "VSS")}


def extraction_target(deck):
    """Return the DUT and ordered pins to pass to klt on either a cold start or a resume."""
    stem = deck.stem
    cell = RAIL_CLAMPS[stem][0] if stem in RAIL_CLAMPS else "gpio"
    pins = header_pins(deck.with_name(cell + ".spice").read_text(), cell)
    cards = positional_fields(deck.read_text())
    includes = [c for c in cards if c[0].lower() in (".include", ".inc")]
    if not pins or includes != [[".include", cell + ".spice"]]:
        raise ValueError(f"{stem}: missing {cell} subcircuit or DUT include")
    if stem in RAIL_CLAMPS:
        _, rail, ground = RAIL_CLAMPS[stem]
        # Pulse enters the rail pin. Both ground pins and the inactive supply are at 0.
        nodes = [rail.lower() if pin.upper() == rail else "0" for pin in pins]
        instances = [c[1:-1] for c in cards if c[0].lower().startswith("x") and c[-1].lower() == cell]
        if sorted(p.upper() for p in pins) != ["DVDD", "DVSS", "VDD", "VSS"] or instances != [nodes]:
            raise ValueError(f"{stem}: {cell} pin map does not drive {rail} with {ground} grounded")
    return cell, ",".join(pins)


def pad_binding(repo, stem, env, request_path, request, layout_hash):
    """Identify the single pad from its saved DUTs, and require its full unpowered peak grid."""
    cell, rail, ground = RAIL_CLAMPS[stem]
    req = Path(request_path)
    directory = req.parent
    body = directory / (stem + ".sp")
    schematic = directory / (cell + ".spice")
    extracted = directory.parent / "pex" / (stem + ".spice")
    tb, = env["testbenches"]
    for owner, key, path, digest in (
        (tb, "netlist", body, tb["netlist_sha256"]),
        (tb, "schematic_netlist", schematic, tb["schematic_netlist_sha256"]),
        (env, "netlist", extracted, "sha256:" + env["extraction"]["netlist_sha256"]),
    ):
        if owner[key] != {"path": str(path), "scope": "repo"} or sha256_file(repo / path) != digest:
            raise ValueError(f"{stem}: {key} does not bind to {path}")
    _, pins = extraction_target(repo / body)
    if ",".join(header_pins((repo / extracted).read_text(), cell)) != pins:
        raise ValueError(f"{stem}: extracted {cell} pin order differs from schematic {pins}")
    layout = "layout/gf180_io_ring.gds"
    if env["layout"] != {"path": layout, "scope": "repo"} or not (
            env["provenance"]["input"]["content_hash"] == layout_hash == sha256_file(repo / layout)):
        raise ValueError(f"{stem}: layout binding differs from {layout}")
    peak, = [m for m in request["measurements"] if m["name"] == "v_peak"]
    if (request["netlist"] != body.name or
            peak["spice"].lower().split() != [".meas", "tran", "v_peak", "max", f"v({rail.lower()})"]):
        raise ValueError(f"{stem}: request does not measure the peak on {rail}")
    corners = {"process": process_axis(), "temperature_c": TEMPS}
    if request["corners"] != corners:
        raise ValueError(f"{stem}: request differs from the DR-0002 unpowered corner grid")
    peaks = [r for r in env["delta"] if r["testbench"] == stem and r["measurement"] == "v_peak"]
    expected = {f"{p['name']}/novdd/{t}C" for p in corners["process"] for t in TEMPS}
    reported = {r["corner_id"] for r in peaks}
    if expected != reported or len(peaks) != len(expected):
        raise ValueError(f"{stem}: expected one peak per unpowered corner, missing "
                         f"{sorted(expected - reported)}, extra {sorted(reported - expected)}, {len(peaks)} rows")
    over_limit = []
    for r in peaks:
        for leg in ("schematic", "extracted"):
            value = r.get(leg + "_value")
            if (isinstance(value, bool) or not finite(value)
                    or r[leg + "_status"] != ("fail" if value > peak["limits"]["max"] else "pass")):
                raise ValueError(f"{stem}: {leg} peak {value!r} at {r['corner_id']} lacks a valid result")
            if r[leg + "_status"] == "fail":
                over_limit.append({"leg": leg, "corner": r["corner_id"], "value": value})
        if r["status"] != r["extracted_status"]:
            raise ValueError(f"{stem}: peak verdict differs from extracted leg at {r['corner_id']}")
    return {"cell": cell, "rail": rail, "return": ground, "layout": layout,
            "content_hash": layout_hash, "body_bias": env["body_bias"]["status"], "over_limit": over_limit}
