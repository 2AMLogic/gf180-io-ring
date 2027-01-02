"""Read the two GPIO pad-clamp sizes from xschem's SPICE netlist."""

import re
from pathlib import Path

MICRONS = r"(\d+(?:\.\d*)?|\.\d+)u"
AREA = re.compile(rf"area\s*=\s*'\s*{MICRONS}\s*\*\s*{MICRONS}\s*'(?=\s|$)", re.I)


def pad_diode_sizes(path):
    """Return (width, length) in µm by case-insensitive SPICE instance name."""
    sizes = {}
    text = Path(path).read_text(encoding="utf-8")
    for line in re.sub(r"\n[ \t]*\+", " ", text).splitlines():
        fields = line.split(maxsplit=4)
        if not fields or not fields[0].lower().startswith("d"):
            continue
        name = fields[0].lower()
        if name in sizes:
            raise ValueError(f"{path}: duplicate diode {fields[0]}")
        match = AREA.match(fields[4]) if len(fields) == 5 else None
        if not match:
            raise ValueError(f"{path}: expected area='width * length' in µm on {fields[0]}")
        sizes[name] = (float(match[1]), float(match[2]))
    if sizes.keys() != {"d_up", "d_dn"}:
        raise ValueError(f"{path}: expected D_up and D_dn, found {', '.join(sizes) or 'no diodes'}")
    return sizes
