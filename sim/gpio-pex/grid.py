"""The gpio-pex grid and the spec rows its delta rows measure: one definition for collect.py and cite.py.

collect.py tabulates every measurement listed in REQUESTS and explains each row's delta from the
extracted R/C; cite.py cites the report of every request under the spec rows its measurements
carry. Both read this module, so a request added here reaches the collector's table and the
item-7 citation together.

REQUESTS is in citation order. The spec row of a family at a supply mode is `<family>_<mode>`,
except the pad clamp's: its four measurements (two limited, two report-only) are cited as the
one row `esd_pad_clamp`.
"""

MODES = ("5v", "3v3")

#: request stem -> (supply mode, ((spec-row family, measurement base name), ...)) of every delta row
#: the record tabulates; the pull rows take both the limited `*_nominal` request and its full-grid
#: report-only twin
REQUESTS = {}
for m in MODES:
    REQUESTS.update({
        f"vol_{m}": (m, [("vol", "vol")]),
        f"voh_{m}": (m, [("voh", "voh_drop")]),
        f"edges_{m}": (m, [("rise", "t_rise"), ("fall", "t_fall")]),
        f"xfer_{m}": (m, [("vil", "vt_minus"), ("vih", "vt_plus"), ("hyst", "hyst")]),
        f"cap_{m}": (m, [("cap", "c_pad")]),
        f"pullup_{m}": (m, [("pull", "r_pullup")]),
        f"pullup_{m}_nominal": (m, [("pull", "r_pullup")]),
        f"pulldown_{m}": (m, [("pull", "r_pulldown")]),
        f"pulldown_{m}_nominal": (m, [("pull", "r_pulldown")]),
    })
REQUESTS["esd_pad"] = ("", [("esd_pad", b) for b in ("vf_up_hbm", "vf_dn_hbm", "vf_up_1ma", "vf_dn_1ma")])


def spec_row(family, mode):
    """The item-5 spec row (a sim/gpio-corners/cite.py id) a spec-row family's delta rows measure."""
    return "esd_pad_clamp" if family == "esd_pad" else f"{family}_{mode}"


#: (spec-row family, supply mode, request stem, measurement base name) of every delta row the record
#: tabulates
MEMBERS = [(family, mode, stem, base) for stem, (mode, rows) in REQUESTS.items() for family, base in rows]

#: request stem -> the item-5 spec rows its delta rows measure, one per family (so the pad clamp's
#: four measurements are cited as the single row `esd_pad_clamp`)
COVERS = {stem: list(dict.fromkeys(spec_row(family, mode) for family, _ in rows))
          for stem, (mode, rows) in REQUESTS.items()}
