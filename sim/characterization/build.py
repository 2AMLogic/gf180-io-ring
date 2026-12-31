#!/usr/bin/env python3
"""Aggregate the cited item-5, item-6 and item-7 evidence into one per-spec-row report,
and derive the T1 item-8 evidence envelope that wraps it.

    python3 -I build.py <repo-root> [--out DIR] [--envelope FILE] [--check]

Reads manifests/gf180-io-ring.json and, through it, *only* the files that manifest
cites as T1 item 5 (corner matrix), item 6 (Monte Carlo yield) and item 7 (post-layout)
evidence -- plus, for the post-layout column, the request file each cited `klt pex`
report pins by digest, which is where that column's limits live. The one exception is
RELATED: for each row named there, the latest record of a bench the manifest cites for no
item, read as a related record the cited evidence does not show. Writes report.json (the
machine twin: one object per spec row, every number with the file it came from), renders
report.md from that same object, so the two forms cannot disagree, and derives
manifests/evidence/item8.json: a `"kind": "generic"` envelope whose `status` follows the
rows (STATUS_RULE) rather than asserting a verdict of its own.

  --out DIR        write the two report files to DIR (default: this script's directory)
  --envelope FILE  write the item-8 envelope to FILE (default: <repo>/manifests/evidence/item8.json)
  --check          build into a temporary directory and byte-compare against the committed
                   report and envelope; exit 1 on drift, naming the files that differ, and
                   when the manifest does not pin the regenerated envelope

This script restates no ratified number. Every limit it prints is read from a cited
envelope's `measurements[].limits`, or in the post-layout column from the request a cited
`klt pex` report pins; the row spine is the manifest's `spec_rows["5"]`; the "no evidence"
set is the manifest's own `gap` strings. It runs no simulation and needs nothing but
`python3` and the committed JSON.

Pre-silicon simulation only. Nothing here rates or qualifies a cell for ESD.
"""
import argparse
import difflib
import hashlib
import importlib.util
import json
import math
import os
import posixpath
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pex_dut import RAIL_CLAMPS, pad_binding  # noqa: E402

SCHEMA_VERSION = 2
MANIFEST = "manifests/gf180-io-ring.json"
#: the report lives here, so links out of it are relative to this directory
REPORT_DIR = "sim/characterization"
#: the two files the report is
REPORT_JSON = f"{REPORT_DIR}/report.json"
REPORT_MD = f"{REPORT_DIR}/report.md"
#: The T1 item this report is the evidence for, and the envelope that wraps it. Item 8 is
#: the one item that accepts a bare generic envelope. This one is still bound to the two
#: report files by path and content hash, which `klt signoff` re-hashes: a wrong manifest
#: pin unmeets the item (`stale_evidence`), but a report edited without regenerating the
#: envelope only records `input_verified: false` on a `met` citation (measured on klt
#: 0.9.2). Refusing that report is therefore `--check`'s job, which CI runs on every PR.
ITEM_REPORT = "8"
ENVELOPE = "manifests/evidence/item8.json"
#: T1 item ids this report aggregates: the corner matrix, the Monte Carlo campaign and the
#: post-layout grid
ITEM_CORNER, ITEM_MC, ITEM_POST_LAYOUT = "5", "6", "7"
#: (item, report key) of every evidence cell a row can carry, in the order the envelope lists them
CELLS = ((ITEM_CORNER, "corner"), (ITEM_MC, "monte_carlo"), (ITEM_POST_LAYOUT, "post_layout"))
#: The envelope's `status` is derived by this rule, which the envelope states itself.
STATUS_RULE = ("pass only when every spec row of the spine carries at least one cited evidence "
               "cell and none fails: a declared gap, a row with no cited cell, or a failing or "
               "errored corner, Monte Carlo or post-layout cell makes it fail")
#: Parameter text for a spine row the manifest neither cites evidence for nor declares a
#: gap on. Such a row still renders as `no evidence` across the board -- never blank and
#: never a pass -- and says why the cell is empty, so the omission is visible in the diff
#: rather than aborting the build.
NO_REASON = ("no cited evidence and no declared `gap` in the manifest -- this row is "
             "neither covered nor explained")
#: Text for a row's post-layout cell when no item-7 citation covers it. Never a pass.
POST_LAYOUT_NONE = "no evidence (no item-7 citation covers this row)"

#: Rows whose measurement-derived id differs from the manifest's spec-row id.
#:
#: The report is keyed on `spec_rows["5"]` (the spine). Two different naming
#: conventions have to be joined onto it, and both are covered by this one map:
#:
#:   * item 5 names a measurement, not a row -- `r_pullup`/`r_pulldown` reduce to
#:     `pullup_5v`/`pulldown_5v`, while the manifest cites those envelopes for the
#:     single spec row `pull_5v`; likewise the two pad-clamp forward drops
#:     (`vf_up_hbm`, `vf_dn_hbm`) are both evidence for `esd_pad_clamp`.
#:   * item 6 splits the pull devices into their own spec rows (`pullup_5v`,
#:     `pulldown_5v`), which project back onto the spine's `pull_5v`.
#:
#: Printed in the report's methodology section so the join is auditable rather than
#: implicit. A row key that this map sends somewhere not cited for it is a hard error.
ALIAS = {
    "pullup_5v": "pull_5v",
    "pulldown_5v": "pull_5v",
    "pullup_3v3": "pull_3v3",
    "pulldown_3v3": "pull_3v3",
    "esd_pad_up": "esd_pad_clamp",
    "esd_pad_dn": "esd_pad_clamp",
    "esd_rail": "esd_rail_clamp",
    "esd_core_rail": "esd_core_rail_clamp",
}

#: spine row prefix -> (spec/io-ring.md section, GitHub-style anchor). Navigation only:
#: the parameter prose itself comes from `ROWS` in sim/gpio-corners/collect.py and the
#: numbers from the cited envelopes.
SPEC_SECTIONS = (
    ("esd_", ("ESD network", "esd-network")),
    ("", ("GPIO electrical targets", "gpio-electrical-targets")),
)

#: A record the manifest cites for no item that a reader of one row must know about:
#: (spine row, title, bench directory, request stem, what the bench adds, tracking issue).
#:
#: The one entry is the pad-clamp forward drop with the drawn metal in series. The item-5
#: `esd_pad` decks give the netlist's wires no resistance, so the cited figure is the clamp
#: path with ideal wiring; `sim/pad-clamp-routed` forces the whole stress current through
#: one clamp diode behind the extracted metal. That bench is not evidence for any item (its
#: `klt sim` status is whatever it measured), so it cannot be cited; leaving it out would
#: show a row within budget that a fuller model of the same measurement puts over it.
#:
#: The generator reads the bench's latest record itself (records are append-only and their
#: directory names are UTC stamps) and renders whatever it measured, so a new record on a
#: new layout or a new diode updates this line with no edit here. The issue number is the
#: one constant a new finding of the same kind would have to re-point.
RELATED = (
    ("esd_pad_clamp", "the drawn metal in series", "sim/pad-clamp-routed", "pad_clamp",
     "with the whole 1.33 A in one clamp diode and the resistance of the metal drawn in "
     "`layout/gf180_io_ring.gds` in series", 275),
)


def fail(msg):
    sys.exit("characterization: FAIL: " + msg)


def load_collect(repo):
    """Import sim/gpio-corners/collect.py by path for its measurement tables and `rel_margin`.

    By path, not by `sys.path` insertion: sim/mc/collect.py is also named `collect`,
    so a path insert would make which module wins depend on insert order.
    """
    path = os.path.join(repo, "sim", "gpio-corners", "collect.py")
    if not os.path.isfile(path):
        fail(f"{path} not found (the measurement base-name map lives there)")
    spec = importlib.util.spec_from_file_location("gpio_corners_collect", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for attr in ("ROWS", "CONTEXT", "KEY", "fmt", "measurement_row", "rel_margin"):
        if not hasattr(mod, attr):
            fail(f"sim/gpio-corners/collect.py no longer exports {attr}")
    return mod


def read_json(repo, relpath):
    """Read a cited file. A missing or unreadable citation fails the build loudly."""
    path = os.path.join(repo, relpath)
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:  # noqa: BLE001
        fail(f"cited file {relpath} is missing or unreadable: {e}")


def sha256_file(path):
    """Hex sha256 of a file's raw bytes, the convention `klt signoff` re-hashes with, or
    None when it cannot be read."""
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def link(relpath):
    """A link from report.md to a repo-relative cited path."""
    return posixpath.relpath(relpath, REPORT_DIR)


def spec_section(row_id):
    for prefix, section in SPEC_SECTIONS:
        if row_id.startswith(prefix):
            return {"section": section[0], "anchor": section[1]}
    raise AssertionError("SPEC_SECTIONS must end with a catch-all")


def outside(value, limits):
    """Whether a value misses a `hard_limits` pair."""
    return (limits.get("max") is not None and value > limits["max"]) or \
        (limits.get("min") is not None and value < limits["min"])


def hard_limits(limits):
    """The pass/fail bounds of a measurement, without the yield target."""
    return {k: v for k, v in (limits or {}).items() if k in ("min", "max") and v is not None}


def target_str(limits, unit, fmt):
    """Render a limit pair. Every value here comes from the cited envelope."""
    parts = []
    if limits.get("min") is not None:
        parts.append(f">= {fmt(limits['min'], unit)}")
    if limits.get("max") is not None:
        parts.append(f"<= {fmt(limits['max'], unit)}")
    return " and ".join(parts) if parts else "report only"


def temp_key(label):
    """Sort key for a corner-id temperature segment ('-40C', '25C', '125C').

    Numeric, so the cited temperatures read -40, 25, 125 rather than in string order.
    An unparseable label sorts last and keeps its text rather than failing the build.
    """
    try:
        return (0, float(label.rstrip("Cc")))
    except ValueError:
        return (1, 0.0)


def resolve_row(rid, cited_rows):
    """The cited row a measurement-derived row id lands on: itself, its ALIAS, or None."""
    for cand in (rid, ALIAS.get(rid)):
        if cand is not None and cand in cited_rows:
            return cand
    return None


def measurements_of(repo, relpath, cited_rows, collect):
    """Return (cited_row, label, unit, measurement) for every limited measurement we can place.

    A measurement whose base name is unknown to both `ROWS` and `CONTEXT` is a hard
    error: it is a new measurement nobody has mapped to a spec row, and dropping it
    silently would understate the evidence. A measurement that resolves to a row this
    file is *not* cited for is skipped -- the manifest decides which rows a file is
    evidence for (xfer_*_<T>.json measures `hyst`, but `hyst_*` is cited through the
    companion `*.hyst-control.json`).
    """
    env = read_json(repo, relpath)
    stem = os.path.basename(relpath)[: -len(".json")]
    placed, unbound = [], []
    for m in env.get("measurements") or []:
        name = m.get("name")
        if not name:
            fail(f"{relpath}: a measurement has no name")
        base = collect.KEY.match(name)["base"]
        if base in collect.CONTEXT:
            continue  # report-only context measurement, carries no limit
        if base not in collect.ROWS:
            fail(f"{relpath}: measurement {name!r} has base name {base!r}, which is in "
                  f"neither ROWS nor CONTEXT of sim/gpio-corners/collect.py -- map it to a "
                  f"spec row there before this report can carry it")
        if not hard_limits(m.get("limits")):
            fail(f"{relpath}: measurement {name!r} maps to a spec row but declares no "
                  f"min/max limit, so no verdict can be read from it")
        did, label, unit = collect.measurement_row(stem, base)
        row = resolve_row(did, cited_rows)
        if row is not None:
            placed.append((row, label, unit, m))
        else:
            unbound.append((did, m["name"]))
    return placed, unbound


def refuse_orphans(relpath, cited_rows, placed, unbound, what):
    """Fail when a citation names a row that nothing in the cited file reaches.

    Pairing homeless measurements onto such a row would render them against the orphan
    row's limits at exit 0 -- one clamp's forward drop reported as another clamp's -- so
    an unresolvable join is always refused, never guessed at. `placed` entries start with
    the cited row they reached; `unbound` entries are (derived row id, measurement name).
    """
    reached = {entry[0] for entry in placed}
    orphan_rows = [r for r in cited_rows if r not in reached]
    unplaced = list(dict.fromkeys(did for did, _ in unbound))
    if orphan_rows and unplaced:
        fail(f"{relpath}: cited for {orphan_rows} but no {what} resolves to any of them "
             f"(unplaced: {unplaced}); either extend ALIAS in "
             f"{REPORT_DIR}/build.py so the join is declared, not guessed, or correct "
             f"the citation's rows in {MANIFEST}")
    elif orphan_rows:
        fail(f"{relpath}: cited as evidence for {orphan_rows} in {MANIFEST}, but the file "
             f"carries no limited {what} for it")


def placed_measurements(repo, relpath, cited_rows, collect):
    """measurements_of() with the orphan-row refusal applied: the limited measurements of a
    cited `klt sim`/`klt yield` envelope that land on a row the citation names."""
    placed, unbound = measurements_of(repo, relpath, cited_rows, collect)
    refuse_orphans(relpath, cited_rows, placed, unbound, "measurement")
    return placed


def corner_cell(repo, citations, collect):
    """Per spine row: the least-margin worst case over every cited corner envelope."""
    contributions = {}
    for cit in citations:
        relpath = cit.get("file")
        if not relpath:
            fail(f"{MANIFEST}: an item-{ITEM_CORNER} citation has no 'file'")
        for cited_row, label, unit, m in placed_measurements(repo, relpath, cit.get("rows") or [],
                                                              collect):
            spine = ALIAS.get(cited_row, cited_row)
            worst = m.get("worst_case") or {}
            value = worst.get("value")
            if not isinstance(value, (int, float)):
                fail(f"{relpath}: measurement {m['name']!r} has no finite worst_case.value")
            limits = hard_limits(m.get("limits"))
            contributions.setdefault(spine, []).append({
                "measurement": m["name"],
                "unit": m.get("unit") or unit,
                "label": label,
                "limits": limits,
                "value": value,
                "binding_corner": worst.get("corner_id"),
                "status": m.get("status"),
                "margin": collect.rel_margin(value, limits),
                "source": relpath,
            })

    cells = {}
    for spine, items in contributions.items():
        units = {i["unit"] for i in items}
        if len(units) != 1:
            fail(f"row {spine}: cited measurements disagree on unit {sorted(units)}")
        # The binding contribution is the one closest to its own limit.
        binding = min(items, key=lambda i: (i["margin"], i["measurement"]))
        statuses = {i["status"] for i in items}
        cells[spine] = {
            "status": "fail" if "fail" in statuses else "pass",
            "unit": binding["unit"],
            "label": "; ".join(sorted({i["label"] for i in items})),
            "limits": binding["limits"],
            "worst_value": binding["value"],
            "binding_corner": binding["binding_corner"],
            "binding_measurement": binding["measurement"],
            "source": binding["source"],
            "contributions": sorted(
                ({"measurement": i["measurement"], "limits": i["limits"], "value": i["value"],
                  "binding_corner": i["binding_corner"], "status": i["status"],
                  "source": i["source"]} for i in items),
                key=lambda c: (c["source"], c["measurement"])),
        }
    return cells


def mc_cell(repo, citations, collect):
    """Per spine row: the weakest cited Monte Carlo yield (lowest CI low bound)."""
    contributions = {}
    for cit in citations:
        relpath = cit.get("file")
        if not relpath:
            fail(f"{MANIFEST}: an item-{ITEM_MC} citation has no 'file'")
        for cited_row, _, unit, m in placed_measurements(repo, relpath, cit.get("rows") or [],
                                                          collect):
            spine = ALIAS.get(cited_row, cited_row)
            emp = ((m.get("yield") or {}).get("empirical")) or {}
            low = (emp.get("confidence_interval") or {}).get("low")
            est = emp.get("estimate")
            if not isinstance(low, (int, float)) or not isinstance(est, (int, float)):
                fail(f"{relpath}: measurement {m['name']!r} carries no empirical yield "
                     f"estimate with a confidence interval")
            corners = m.get("source_corners") or []
            if not corners:
                fail(f"{relpath}: measurement {m['name']!r} declares no source_corners, so "
                     f"the conditions behind its yield are unknown")
            contributions.setdefault(spine, []).append({
                "measurement": m["name"],
                "unit": m.get("unit") or unit,
                "limits": hard_limits(m.get("limits")),
                "target_yield": (m.get("limits") or {}).get("target_yield"),
                "estimate": emp["estimate"],
                "ci_low": low,
                "ci_high": (emp.get("confidence_interval") or {}).get("high"),
                "method": emp.get("method"),
                "confidence": emp.get("confidence"),
                "n": emp.get("n"),
                "source_corners": list(corners),
                "negative_control": m.get("negative_control") is not None,
                "status": m.get("status"),
                "source": relpath,
            })

    cells = {}
    for spine, items in contributions.items():
        binding = min(items, key=lambda i: (i["ci_low"], i["measurement"], i["source"]))
        corners = sorted({c for i in items for c in i["source_corners"]})
        cells[spine] = {
            "status": "fail" if "fail" in {i["status"] for i in items} else "pass",
            "unit": binding["unit"],
            "limits": binding["limits"],
            "target_yield": binding["target_yield"],
            "estimate": binding["estimate"],
            "ci_low": binding["ci_low"],
            "ci_high": binding["ci_high"],
            "method": binding["method"],
            "confidence": binding["confidence"],
            "n": binding["n"],
            "binding_measurement": binding["measurement"],
            "source": binding["source"],
            "source_corners": corners,
            "processes": sorted({c.split("/")[0] for c in corners}),
            "temperatures": sorted({c.rsplit("/", 1)[-1] for c in corners}, key=temp_key),
            "has_negative_control": any(i["negative_control"] for i in items),
            "sources": sorted({i["source"] for i in items}),
        }
    return cells


# --------------------------------------------------------------------------- post-layout


def pinned_request(repo, relpath, tb):
    """The `klt sim` request a `klt pex` report's testbench pins: its repo path and body.

    The report names the request by path and digest, and the digest is what makes the
    request usable as a source of limits: the file is re-hashed here and refused unless
    it still matches, so a limit can never be read from a request the report does not
    vouch for.
    """
    where = tb.get("request") or {}
    digest = tb.get("request_sha256")
    req = where.get("path")
    if where.get("scope") != "repo" or not isinstance(req, str) or not req:
        fail(f"{relpath}: a testbench names no repo-scoped request")
    if posixpath.isabs(req) or ".." in posixpath.normpath(req).split("/"):
        fail(f"{relpath}: names request {req!r}, which is outside the repository")
    actual = sha256_file(os.path.join(repo, req))
    if actual is None:
        fail(f"{relpath}: pins request {req}, which is missing")
    if f"sha256:{actual}" != digest:
        fail(f"{relpath}: pins request {req} at {digest}, but the committed file hashes to "
             f"sha256:{actual} -- the request was edited after the report was written")
    return req, read_json(repo, req)


def pex_points(repo, relpath, citation, collect, env):
    """(cited_row, label, unit, limits, point, request) for every delta row we can place.

    A `klt pex` report carries no limits: it compares two `klt sim` legs, one schematic
    and one extracted. The limit and the unit of each delta row are those of the request
    the report pins (`pinned_request`). A measurement the request gives no limit is a
    report-only point -- the spec bounds the pull resistances at nominal only, and the
    per-supply pull sweeps are characterisation -- carried with `limits` empty, so it
    shapes the row's shift and range but never its verdict. Every measurement the request
    declares must have a delta row at every corner the report compared: a leg that
    produced nothing for a row is missing evidence, not a passing row.
    """
    delta = env.get("delta") or []
    placed, unbound, pad = [], [], None
    cited_rows = citation.get("rows") or []
    for tb in env.get("testbenches") or []:
        req_path, req = pinned_request(repo, relpath, tb)
        stem = posixpath.basename(req_path)[: -len(".json")]
        if stem in RAIL_CLAMPS:
            try:
                pad = pad_binding(Path(repo), stem, env, req_path, req, citation.get("content_hash"))
            except (OSError, TypeError, KeyError, ValueError) as e:
                fail(f"{relpath}: {e}")
        rows = [r for r in delta if r.get("testbench") == stem]
        if not rows:
            fail(f"{relpath}: no delta rows for testbench {stem!r}")
        at = {}
        for r in rows:
            if not r.get("measurement") or not r.get("corner_id"):
                fail(f"{relpath}: a delta row has no measurement or corner id")
            key = (r["corner_id"], r["measurement"])
            if key in at:
                fail(f"{relpath}: duplicate delta row for {key[1]!r} at {key[0]}")
            at[key] = r
        declared = {m["name"]: m for m in req.get("measurements") or [] if m.get("name")}
        stray = sorted({n for _, n in at} - set(declared))
        if stray:
            fail(f"{relpath}: delta rows name measurements the pinned request does not "
                 f"declare: {stray}")
        corners = sorted({c for c, _ in at})
        count = tb.get("corner_count")
        if isinstance(count, int) and count != len(corners):
            fail(f"{relpath}: compares {len(corners)} corner(s) in its delta rows but "
                 f"testbenches[] declares {count}")
        for name, m in declared.items():
            base = collect.KEY.match(name)["base"]
            if base in collect.CONTEXT:
                continue  # report-only context measurement, carries no limit
            if base not in collect.ROWS:
                fail(f"{relpath}: delta measurement {name!r} has base name {base!r}, which is "
                     f"in neither ROWS nor CONTEXT of sim/gpio-corners/collect.py -- map it "
                     f"to a spec row there before this report can carry it")
            limits = hard_limits(m.get("limits"))
            missing = [c for c in corners if (c, name) not in at]
            if missing:
                fail(f"{relpath}: no delta row for {name!r} at {missing}")
            did, label, unit = collect.measurement_row(stem, base)
            row = resolve_row(did, cited_rows)
            if row is None:
                unbound.append((did, name))
                continue
            for corner in corners:
                r = at[(corner, name)]
                value = r.get("extracted_value")
                if not finite(value):
                    fail(f"{relpath}: delta row {name!r} at {corner} has no finite "
                         f"extracted_value ({value!r})")
                status = r.get("status")
                if status not in ("pass", "fail", "error"):
                    fail(f"{relpath}: delta row {name!r} at {corner} has status {status!r}")
                placed.append((row, label, m.get("unit") or unit, limits, {
                    "measurement": name,
                    "corner_id": corner,
                    "value": value,
                    "schematic_value": r.get("schematic_value"),
                    "delta_pct": r.get("delta_pct"),
                    "status": status,
                    "source": relpath,
                }, req_path))
    refuse_orphans(relpath, cited_rows,
                   [(row, p["measurement"]) for row, _, _, _, p, _ in placed],
                   unbound, "delta row")
    return placed, pad


def corner_points(repo, relpath, cache):
    """({(corner id, measurement name): value}, {measurement name: limits}) of a cited corner
    envelope, read once."""
    if relpath not in cache:
        env = read_json(repo, relpath)
        values = {}
        for c in env.get("corners") or []:
            for m in c.get("measurements") or []:
                if finite(m.get("value")):
                    values[(c.get("corner_id"), m.get("name"))] = m["value"]
        limits = {m.get("name"): hard_limits(m.get("limits")) for m in env.get("measurements") or []}
        cache[relpath] = (values, limits)
    return cache[relpath]


def pex_cell(repo, citations, collect, corner_files):
    """Per spine row: the extracted-leg point closest to its limit over every cited `klt pex`
    report; and what the grid as a whole is (records, corners, `body_bias`, how far the
    schematic leg reproduces the corner record).

    `corner_files` are the item-5 citations. A `klt pex` delta is relative to the
    schematic leg of its own run; where the manifest also cites the corner envelope of
    the same request, each delta row's schematic value is compared with that record here,
    so the reader knows the two columns share a baseline.
    """
    companions = {posixpath.basename(f): f for f in corner_files}
    cache, contributions, grid = {}, {}, {
        "reports": 0, "points": 0, "delta_rows": 0, "corners": set(), "body_bias": set(),
        "with_corner_companion": 0, "without_corner_companion": [],
        "report_only_reports": [], "report_only_points": 0, "limit_disagreements": set(),
        "compared": 0, "unmatched": 0, "max_abs_diff_pct": 0.0,
    }
    pads = {}
    for cit in citations:
        relpath = cit.get("file")
        if not relpath:
            fail(f"{MANIFEST}: an item-{ITEM_POST_LAYOUT} citation has no 'file'")
        env = read_json(repo, relpath)
        grid["delta_rows"] += len(env.get("delta") or [])
        points, pad = pex_points(repo, relpath, cit, collect, env)
        if pad:
            pads[relpath] = pad
        grid["reports"] += 1
        grid["points"] += len(points)
        grid["corners"].update(p["corner_id"] for _, _, _, _, p, _ in points)
        grid["body_bias"].add((env.get("body_bias") or {}).get("status"))
        loose = [p for _, _, _, limits, p, _ in points if not limits]
        if loose:
            grid["report_only_reports"].append(posixpath.basename(relpath))
            grid["report_only_points"] += len(loose)
        companion = companions.get(posixpath.basename(relpath))
        index = declared = None
        if companion:
            grid["with_corner_companion"] += 1
            index, declared = corner_points(repo, companion, cache)
        else:
            grid["without_corner_companion"].append(posixpath.basename(relpath))
        for cited_row, label, unit, limits, p, req in points:
            spine = ALIAS.get(cited_row, cited_row)
            item = dict(p, unit=unit, label=label, limits=limits, request=req)
            if limits:
                item["margin"] = collect.rel_margin(p["value"], limits)
            if declared is not None and declared.get(p["measurement"]) != limits:
                grid["limit_disagreements"].add(f"{posixpath.basename(relpath)}:{p['measurement']}")
            if index is not None:
                ref = index.get((p["corner_id"], p["measurement"]))
                if finite(ref) and finite(p["schematic_value"]):
                    grid["compared"] += 1
                    if ref != 0:
                        grid["max_abs_diff_pct"] = max(
                            grid["max_abs_diff_pct"],
                            100.0 * abs(p["schematic_value"] - ref) / abs(ref))
                else:
                    grid["unmatched"] += 1
            contributions.setdefault(spine, []).append(item)

    cells = {}
    for spine, items in contributions.items():
        units = {i["unit"] for i in items}
        if len(units) != 1:
            fail(f"row {spine}: cited post-layout measurements disagree on unit {sorted(units)}")
        limited = [i for i in items if i["limits"]]
        loose = [i for i in items if not i["limits"]]
        statuses = {i["status"] for i in items}
        if "fail" in {i["status"] for i in limited}:
            status = "fail"
        elif "error" in statuses:
            status = "error"
        elif limited:
            status = "pass"
        else:
            status = "report_only"  # nothing in the row carries a limit: no verdict to report
        # Within one limited measurement the binding point is again the least-margin one.
        per = {}
        for i in limited:
            key = (i["source"], i["measurement"])
            if key not in per or (i["margin"], i["corner_id"]) < (per[key]["margin"], per[key]["corner_id"]):
                per[key] = i
        binding = min(per.values(), key=lambda i: (i["margin"], i["measurement"], i["corner_id"])) \
            if per else None
        shifted = [i for i in items if i["delta_pct"] is not None]
        largest = max(shifted, key=lambda i: (abs(i["delta_pct"]), i["measurement"],
                                              i["corner_id"])) if shifted else None
        corners = sorted({i["corner_id"] for i in items})
        low = min(loose, key=lambda i: (i["value"], i["measurement"], i["corner_id"])) if loose else None
        high = max(loose, key=lambda i: (i["value"], i["measurement"], i["corner_id"])) if loose else None
        cells[spine] = {
            "status": status,
            "unit": (binding or items[0])["unit"],
            "label": "; ".join(sorted({i["label"] for i in items})),
            "limits": binding["limits"] if binding else {},
            "worst_value": binding["value"] if binding else None,
            "binding_corner": binding["corner_id"] if binding else None,
            "binding_measurement": binding["measurement"] if binding else None,
            "schematic_value": binding["schematic_value"] if binding else None,
            "delta_pct": binding["delta_pct"] if binding else None,
            "largest_delta_pct": largest["delta_pct"] if largest else None,
            "largest_delta_measurement": largest["measurement"] if largest else None,
            "largest_delta_corner": largest["corner_id"] if largest else None,
            "point_count": len(items),
            "corners": corners,
            "processes": sorted({c.split("/")[0] for c in corners}),
            "temperatures": sorted({c.rsplit("/", 1)[-1] for c in corners}, key=temp_key),
            "source": (binding or items[0])["source"],
            "sources": sorted({i["source"] for i in items}),
            "requests": sorted({i["request"] for i in items}),
            "report_only": {
                "point_count": len(loose),
                "min_value": low["value"] if low else None,
                "min_corner": low["corner_id"] if low else None,
                "max_value": high["value"] if high else None,
                "max_corner": high["corner_id"] if high else None,
            } if loose else None,
            "contributions": sorted(
                ({"measurement": i["measurement"], "limits": i["limits"], "value": i["value"],
                  "schematic_value": i["schematic_value"], "delta_pct": i["delta_pct"],
                  "binding_corner": i["corner_id"], "status": i["status"],
                  "source": i["source"]} for i in per.values()),
                key=lambda c: (c["source"], c["measurement"])),
        }
        if cells[spine]["source"] in pads:
            cells[spine]["pad"] = pads[cells[spine]["source"]]
    records = sorted({posixpath.dirname(posixpath.dirname(s)) for i in contributions.values()
                      for s in {x["source"] for x in i}})
    for rec in records:
        if os.path.isfile(os.path.join(repo, rec, "record.md")):
            grid.setdefault("records", {})[rec] = f"{rec}/record.md"
        else:
            grid.setdefault("records", {})[rec] = None
    grid["record"] = records[0] if len(records) == 1 else None
    grid["corner_count"] = len(grid["corners"])
    grid["processes"] = sorted({c.split("/")[0] for c in grid["corners"]})
    grid["temperatures"] = sorted({c.rsplit("/", 1)[-1] for c in grid["corners"]}, key=temp_key)
    grid["body_bias"] = sorted(b for b in grid["body_bias"] if b)
    grid["schematic_leg"] = {k: grid[k] for k in ("compared", "unmatched", "max_abs_diff_pct")}
    del grid["compared"], grid["unmatched"], grid["max_abs_diff_pct"]
    grid["report_only_rows"] = sorted(s for s, c in cells.items() if c["report_only"])
    grid["limit_disagreements"] = sorted(grid["limit_disagreements"])
    grid["reports_without_corner_companion"] = sorted(grid["without_corner_companion"])
    grid["requests"] = sorted({i["request"] for items in contributions.values() for i in items})
    del grid["without_corner_companion"], grid["corners"]
    return cells, grid


# --------------------------------------------------------------------------- related records


def latest_record(repo, bench, stem):
    """The newest record of a bench that carries `klt/<stem>.json`.

    Record directories are named by UTC stamp, so lexical order is chronological, and
    records are append-only, so the newest is the one in force.
    """
    root = os.path.join(repo, bench, "records")
    try:
        names = sorted(os.listdir(root))
    except OSError as e:
        fail(f"{bench}/records cannot be read: {e}")
    found = [n for n in names
             if os.path.isfile(os.path.join(root, n, "klt", stem + ".json"))]
    if not found:
        fail(f"{bench}/records holds no record with klt/{stem}.json, but RELATED in "
             f"{REPORT_DIR}/build.py quotes that bench")
    return posixpath.join(bench, "records", found[-1], "klt", stem + ".json")


def related_findings(repo, manifest, collect):
    """What each RELATED bench's latest record measured, in the shape of a row's cell."""
    item2 = (manifest["evidence"].get("2") or {}).get("content_hash")
    out = []
    for row, title, bench, stem, what, issue in RELATED:
        source = latest_record(repo, bench, stem)
        env = read_json(repo, source)
        record = posixpath.dirname(posixpath.dirname(source))
        points, incomplete = {}, []
        for c in env.get("corners") or []:
            got = {m.get("name"): m.get("value") for m in c.get("measurements") or []}
            for m in env.get("measurements") or []:
                if hard_limits(m.get("limits")):
                    value = got.get(m["name"])
                    if not finite(value):
                        incomplete.append(f"{m['name']} at {c.get('corner_id')}")
                    points[(m["name"], c.get("corner_id"))] = value
        if incomplete:
            fail(f"{source}: the latest {bench} record is incomplete ({incomplete[:4]}); "
                 f"finish or re-run it before this report can quote it")
        measurements = []
        for m in env.get("measurements") or []:
            limits = hard_limits(m.get("limits"))
            if not limits:
                continue
            base = collect.KEY.match(m["name"])["base"]
            if base not in collect.ROWS:
                fail(f"{source}: measurement {m['name']!r} has base name {base!r}, which is "
                     f"in neither ROWS nor CONTEXT of sim/gpio-corners/collect.py")
            worst = m.get("worst_case") or {}
            if not finite(worst.get("value")):
                fail(f"{source}: measurement {m['name']!r} has no finite worst_case.value")
            mine = [(c, v) for (n, c), v in points.items() if n == m["name"]]
            measurements.append({
                "measurement": m["name"],
                "label": collect.ROWS[base][1],
                "unit": m.get("unit") or collect.ROWS[base][2],
                "limits": limits,
                "status": m.get("status"),
                "worst_value": worst["value"],
                "worst_corner": worst.get("corner_id"),
                "points": len(mine),
                "points_over": sum(1 for _, v in mine if outside(v, limits)),
            })
        nets = posixpath.join(record, "networks.json")
        stream = None
        if os.path.isfile(os.path.join(repo, nets)):
            stream = read_json(repo, nets).get("sha256")
        md = f"{record}/record.md"
        out.append({
            "row": row,
            "title": title,
            "what": what,
            "bench": bench,
            "issue": issue,
            "source": source,
            "record": md if os.path.isfile(os.path.join(repo, md)) else None,
            "status": env.get("status"),
            "measurements": measurements,
            "points": sum(m["points"] for m in measurements),
            "points_over": sum(m["points_over"] for m in measurements),
            "stream_sha256": stream,
            "stream_is_item2": (f"sha256:{stream}" == item2) if stream else None,
        })
    return out


# --------------------------------------------------------------------------- assemble


def build(repo, collect=None):
    """Assemble report.json: the single object both report forms are rendered from.

    `collect` is the module load_collect() returns. main() passes the one it already
    loaded, so collect.py executes once per invocation; a bare build(repo) loads it here.
    """
    if collect is None:
        collect = load_collect(repo)
    manifest = read_json(repo, MANIFEST)
    for key in ("spec_rows", "evidence"):
        if key not in manifest:
            fail(f"{MANIFEST} has no {key!r} -- it is not a block manifest")
    spine_rows = manifest["spec_rows"].get(ITEM_CORNER)
    mc_rows = manifest["spec_rows"].get(ITEM_MC) or []
    if not spine_rows:
        fail(f"{MANIFEST} cites no spec_rows for item {ITEM_CORNER}")
    evidence = manifest["evidence"]
    corner_citations = evidence.get(ITEM_CORNER) or []
    corners = corner_cell(repo, corner_citations, collect)
    mcs = mc_cell(repo, evidence.get(ITEM_MC) or [], collect)
    pexs, grid = pex_cell(repo, evidence.get(ITEM_POST_LAYOUT) or [], collect,
                          [c.get("file") for c in corner_citations if c.get("file")])
    findings = related_findings(repo, manifest, collect)

    # Every spec row of item 6 must land on the spine, or the report would silently
    # drop statistical evidence the manifest cites.
    spine_ids = [r["id"] for r in spine_rows]
    for r in mc_rows:
        projected = ALIAS.get(r["id"], r["id"])
        if projected not in spine_ids:
            fail(f"item-{ITEM_MC} spec row {r['id']!r} projects to {projected!r}, which is "
                 f"not an item-{ITEM_CORNER} spec row; extend ALIAS in {REPORT_DIR}/build.py")

    rows = []
    for entry in spine_rows:
        rid = entry["id"]
        gap = entry.get("gap")
        corner, mc, pex = corners.get(rid), mcs.get(rid), pexs.get(rid)
        cells = [c for c in (corner, mc, pex) if c is not None]
        verdicts = [c for c in cells if c["status"] != "report_only"]
        if gap or not verdicts:
            status = "no_evidence"
        elif any(c["status"] == "fail" for c in verdicts):
            status = "fail"
        elif any(c["status"] != "pass" for c in verdicts):
            status = "error"
        else:
            status = "pass"
        label = gap or (corner or mc or pex or {}).get("label") or NO_REASON
        rows.append({
            "row": rid,
            "parameter": label,
            "spec": spec_section(rid),
            "status": status,
            "declared_gap": gap,
            "corner": corner,
            "monte_carlo": mc,
            "mc_limits_differ": bool(
                corner and mc and corner["limits"] != mc["limits"]),
            "post_layout": None if gap else pex,
            "pex_limits_differ": bool(
                corner and pex and pex["limits"] and corner["limits"] != pex["limits"]),
            "related_records": [f for f in findings if f["row"] == rid],
        })

    return {
        "schema_version": SCHEMA_VERSION,
        "block": manifest.get("block"),
        "kind": manifest.get("kind"),
        "manifest": MANIFEST,
        "spine": f'{MANIFEST} spec_rows["{ITEM_CORNER}"]',
        "alias_map": dict(sorted(ALIAS.items())),
        "evidence_file_count": {
            ITEM_CORNER: len(corner_citations),
            ITEM_MC: len(evidence.get(ITEM_MC) or []),
            ITEM_POST_LAYOUT: len(evidence.get(ITEM_POST_LAYOUT) or []),
        },
        "post_layout": grid,
        "related_records": findings,
        "rows": rows,
    }


def set_digest(members):
    """The combined content hash of a `provenance.input.paths` set, by `klt signoff`'s rule
    (issue #3044): sha256 over the lines `<hex>  <path>\\n`, members sorted bytewise by
    path -- `sha256sum` of the members in `LC_ALL=C` order, piped into `sha256sum`."""
    body = "".join(f"{h.removeprefix('sha256:')}  {p}\n"
                   for p, h in sorted(members, key=lambda m: m[0].encode("utf-8")))
    return "sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest()


def derive_envelope(report):
    """The item-8 envelope minus its artifact binding: a generic wrapper whose `status`
    STATUS_RULE derives from the rows of `report`."""
    rows = report["rows"]
    failing, unevidenced, carried = [], [], []
    for r in rows:
        # A report-only cell (no limit declared anywhere in it) characterises a row; it is
        # not a verdict and so is neither evidence that the row meets a limit nor a failure.
        cells = [r[key] for _, key in CELLS
                 if r[key] is not None and r[key]["status"] != "report_only"]
        if r["declared_gap"] or not cells:
            unevidenced.append(r["row"])
        elif any(c["status"] != "pass" for c in cells):
            failing.append(r["row"])
        carried.append({"row": r["row"], "status": r["status"],
                        **{key: (r[key] or {}).get("status") for _, key in CELLS}})
    status = "pass" if not failing and not unevidenced else "fail"
    total = len(rows)
    return {
        "schema_version": 1,
        "kind": "generic",
        "status": status,
        "t1_item": int(ITEM_REPORT),
        "summary": (f"T1 item {ITEM_REPORT} (Characterization report): {total} spec rows, "
                    f"{total - len(unevidenced)} with evidence, {len(failing)} failing their "
                    f"limit, {len(unevidenced)} without evidence; {status}"),
        "source": REPORT_JSON,
        "derivation": {
            "derived_by": f"{REPORT_DIR}/build.py",
            "status_rule": STATUS_RULE,
            "rows_with_evidence": total - len(unevidenced),
            "failing_rows": failing,
            "unevidenced_rows": unevidenced,
            "related_records": [{k: f[k] for k in ("row", "bench", "source", "status", "issue",
                                                   "points", "points_over")}
                                for f in report["related_records"]],
            "rows": carried,
        },
    }


def envelope_of(report, hashes):
    """The T1 item-8 evidence envelope: derive_envelope() bound to the two report files.

    `hashes` maps each report file's repo-relative path to its `sha256:` digest; the
    envelope records them as a `provenance.input.paths` set, whose combined digest the
    manifest pins. `klt signoff` re-hashes both files and records `input_verified` on the
    citation, and unmeets the item when the manifest pin is not that combined digest. It
    does not unmeet item 8 on a stale file binding alone (item 8 accepts a bare envelope),
    so a hand-edited report is caught by `--check`, not by the grader. A hand-rolled
    envelope by klt's own definition: it carries no `attestation` block, so a met citation
    discloses `tool_produced: false`.
    """
    members = [(p, hashes[p]) for p in (REPORT_JSON, REPORT_MD)]
    return dict(derive_envelope(report), provenance={
        "input": {
            "paths": [{"path": {"path": p, "scope": "repo"}, "content_hash": h}
                      for p, h in members],
            "content_hash": set_digest(members),
        },
    })


# --------------------------------------------------------------------------- render


def pct(x):
    return f"{x * 100:.4g} %"


def signed_pct(x):
    return f"{x:+.3g} %"


def mc_processes(report):
    """Process sections the cited Monte Carlo envelopes sampled, over every row."""
    return sorted({p for r in report["rows"] for p in (r["monte_carlo"] or {}).get("processes", [])})


SKEWED = ("ff", "ss", "fs", "sf")


def mc_coverage(report):
    """The first sentences of "Monte Carlo is not corner coverage", read from the process
    sections the cited envelopes sampled. The first campaign's record and this prose
    disagreed once (issue #261): the text said what the campaign was meant to sample.
    `statistical` is the library's own Monte Carlo section; under any other name this report
    says only which section it was."""
    processes = mc_processes(report)
    if not processes:
        return f"No Monte Carlo campaign is cited, so every item-{ITEM_MC} cell is `no evidence`."
    if processes == ["statistical"]:
        what = ("samples the **`statistical` section** with both statistics switches on, so each "
                "sample draws global (die-to-die) spread as well as device mismatch, around the "
                "typical centre ([`DR-0010`]"
                f"({link('spec/decisions/0010-monte-carlo-global-spread.md')}))")
    else:
        what = ("samples process section(s) " + ", ".join(f"**`{p}`**" for p in processes)
                + ", which this report does not characterise "
                  "([`sim/mc/README.md`](../mc/README.md))")
    unsampled = [s for s in SKEWED if s not in processes]
    bound = (f": the skewed sections {', '.join(f'`{s}`' for s in unsampled)} are not sampled, and a"
             if unsampled else ", and a")
    return (f"Every cited yield campaign {what}. That is what `measurements[].source_corners` "
            f"names, so an item-{ITEM_MC} figure can never stand in for an item-{ITEM_CORNER} "
            f"corner verdict{bound} row with a Monte Carlo cell but no corner cell is not covered "
            f"across process.")


def budget_str(limits, unit, fmt):
    """The bound a finding is measured against: a one-sided limit reads as a budget."""
    low, high = limits.get("min"), limits.get("max")
    if low is not None and high is not None:
        return f"{target_str(limits, unit, fmt)} limits"
    return f"{fmt(high if high is not None else low, unit)} budget"


def finding_text(f, fmt):
    """One RELATED finding as a bullet: what the bench measured, from its own record."""
    ms = f["measurements"]
    values = " and ".join(f"**{fmt(m['worst_value'], m['unit'])}** "
                          f"({m['label'].split(',')[0]})" for m in ms)
    corners = list(dict.fromkeys(m["worst_corner"] for m in ms))
    where = "at worst (" + ", ".join(f"`{c}`" for c in corners) + ")"
    bounds = {json.dumps(m["limits"], sort_keys=True) for m in ms}
    if len(bounds) == 1:
        against = f"the {budget_str(ms[0]['limits'], ms[0]['unit'], fmt)}"
    else:
        against = "limits " + "; ".join(f"{m['measurement']} "
                                        f"{target_str(m['limits'], m['unit'], fmt)}" for m in ms)
    if f["points_over"]:
        split = " and ".join(f"{m['points_over']} of {m['points']}" for m in ms)
        verdict = (f"over {against} at **{f['points_over']} of {f['points']}** graded points "
                   f"({split})")
    else:
        verdict = f"within {against} at all {f['points']} graded points"
    refs = f"[envelope]({link(f['source'])})"
    if f["record"]:
        refs += f", [record]({link(f['record'])})"
    out = (f"- **`{f['row']}`, {f['title']}.** [`{f['bench']}`]"
           f"({link(f['bench'] + '/README.md')}) repeats this row's measurement {f['what']}: "
           f"{values}, {where}, {verdict}; the record's own `klt sim` status is "
           f"`{f['status']}` ({refs}). The evidence the manifest cites for this row does not "
           "include that. The manifest cites this record for no item, so it grades nothing here")
    if f["points_over"]:
        out += f"; the finding is tracked in #{f['issue']}"
    out += "."
    if f["stream_is_item2"] is False:
        out += (f" It was extracted from stream `{f['stream_sha256'][:8]}`, not the stream item 2 "
                "pins, so it describes an earlier layout than the one cited.")
    elif f["stream_sha256"] is None:
        out += " It records no stream digest."
    return out + " Simulated behaviour; no cell is ESD-rated or qualified."


def render_md(report, fmt):
    """Render report.md from report.json and nothing else."""
    counts = report["evidence_file_count"]
    n5, n6, n7 = counts[ITEM_CORNER], counts[ITEM_MC], counts[ITEM_POST_LAYOUT]
    pl = report["post_layout"]
    rows = report["rows"]
    out = [
        f"# {report['block']} - per-spec-row characterization report",
        "",
        "Aggregated **pre-silicon simulation** of the drawn GPIO cell, one line per "
        f"ratified spec row. Generated by `{REPORT_DIR}/build.py` from "
        f"[`{report['manifest']}`]({link(report['manifest'])}) and, through it, only the "
        f"{n5 + n6 + n7} files that manifest cites as T1 item-{ITEM_CORNER} "
        f"({n5}, corner matrix), item-{ITEM_MC} ({n6}, Monte Carlo yield) and "
        f"item-{ITEM_POST_LAYOUT} ({n7}, post-layout) evidence"
        + (f", plus the {len(pl['requests'])} request files those post-layout reports pin, "
           f"where that column's limits live" if n7 else "") + ". "
        "Do not edit by hand: regenerate with `sim/characterization/run.sh`.",
        "",
        "These are measurements, not ratings. No cell here is ESD-rated or qualified; "
        "the ESD rows are simulated clamp behaviour only.",
        "",
    ]
    # A related record that misses its own limit is an open finding; one that does not is
    # still a record the cited evidence does not show.
    related = report["related_records"]
    misses = [f for f in related if f["points_over"]]
    finding_anchor = ("open-findings" if misses else "related-records") \
        + "-the-cited-evidence-does-not-show"
    if related:
        noun = "open finding" if misses else "related record"
        out += [f"**{len(misses or related)} {noun}{'s' if len(misses or related) > 1 else ''} "
                f"the cited evidence does not show; see [below](#{finding_anchor}).**", ""]
    out += [
        "## Per-row results",
        "",
        "Every limit and every number below is read from a cited envelope. The binding "
        "corner is the point closest to its own limit; the Monte Carlo cell reports the "
        "weakest cited campaign for that row; the post-layout cell reports the extracted "
        "leg the same way, with its shift against the schematic leg of the same run.",
        "",
        "| Row | Parameter | Spec section | Limit | Worst | Binding corner | Meets limit |"
        " Monte Carlo (global spread and mismatch around typical) | Post-layout, extracted"
        " netlist |",
        "|---|---|---|---|---|---|---|---|---|",
    ]

    for r in rows:
        spec = r["spec"]
        speccell = f"[{spec['section']}]({link('spec/io-ring.md')}#{spec['anchor']})"
        if r["declared_gap"]:
            out.append(
                f"| `{r['row']}` | {r['parameter']} | {speccell} | no evidence | no evidence "
                f"| no evidence | **no evidence** | no evidence | no evidence |")
            continue

        c, mc, p = r["corner"], r["monte_carlo"], r["post_layout"]
        if c:
            unit = c["unit"]
            limit = target_str(c["limits"], unit, fmt)
            worst = fmt(c["worst_value"], unit)
            corner = f"`{c['binding_corner']}` ([envelope]({link(c['source'])}))"
            meets = "yes" if c["status"] == "pass" else "**NO**"
        else:
            limit = worst = corner = "no evidence"
            meets = "**no evidence**"

        if mc:
            mcunit = mc["unit"]
            temps = ", ".join(mc["temperatures"])
            parts = [f"yield {pct(mc['estimate'])}",
                     f"CI low {pct(mc['ci_low'])} ({mc['method']}, "
                     f"{mc['confidence']:g} confidence, n = {mc['n']})",
                     f"{temps}"]
            if r["mc_limits_differ"]:
                parts.append(f"against its own limit {target_str(mc['limits'], mcunit, fmt)}")
            if mc["target_yield"] is not None:
                parts.append(f"target {pct(mc['target_yield'])}")
            if mc["has_negative_control"]:
                parts.append("negative control cited for this row")
            mccell = (f"{'; '.join(parts)} ([envelope]({link(mc['source'])}))")
        else:
            mccell = "no evidence (row is not statistical / not cited for item "
            mccell += f"{ITEM_MC})"

        if p:
            unit = p["unit"]
            parts = []
            if pad := p.get("pad"):
                parts.append(f"`{pad['cell']}` (`{pad['rail']}` to `{pad['return']}`, "
                             f"body bias `{pad['body_bias']}`) in "
                             f"[`{pad['content_hash']}`]({link(pad['layout'])})")
            if p["worst_value"] is not None:
                parts.append(fmt(p["worst_value"], unit))
                if p["delta_pct"] is not None:
                    parts.append(f"{signed_pct(p['delta_pct'])} vs the schematic leg at that point")
                else:
                    parts.append("schematic leg value not comparable at that point")
                parts.append(f"`{p['binding_corner']}`")
            if p["report_only"]:
                ro = p["report_only"]
                parts.append(f"report-only, no limit: {fmt(ro['min_value'], unit)} to "
                             f"{fmt(ro['max_value'], unit)} over {ro['point_count']} points")
            if p["largest_delta_pct"] is not None and (
                    p["largest_delta_measurement"], p["largest_delta_corner"]) != (
                    p["binding_measurement"], p["binding_corner"]):
                parts.append(f"largest shift {signed_pct(p['largest_delta_pct'])} at "
                             f"`{p['largest_delta_corner']}`")
            if p["worst_value"] is None:
                parts.append("no verdict (no cited point of this row declares a limit)")
            else:
                if pad or c is None or r["pex_limits_differ"]:
                    parts.append(f"against its own limit {target_str(p['limits'], unit, fmt)}")
                parts.append("meets limit: yes" if p["status"] == "pass"
                             else f"meets limit: **{p['status'].upper()}**")
            if pad and pad["over_limit"]:
                misses = [f"{m['leg']} {fmt(m['value'], unit)} at `{m['corner']}`" for m in pad["over_limit"]]
                parts.append("over limit on " + ", ".join(misses))
            postcell = f"{'; '.join(parts)} ([envelope]({link(p['source'])}))"
        else:
            postcell = POST_LAYOUT_NONE

        param = r["parameter"]
        if r["related_records"]:
            noun = "open finding" if any(f["points_over"] for f in r["related_records"]) \
                else "related record"
            param += f" ([{noun}](#{finding_anchor}), {len(r['related_records'])})"
        out.append(f"| `{r['row']}` | {param} | {speccell} | {limit} | {worst} "
                   f"| {corner} | {meets} | {mccell} | {postcell} |")

    # ------------------------------------------------------------------ no evidence
    gaps = [r for r in rows if r["declared_gap"]]
    uncovered = [r["row"] for r in rows if r["post_layout"] is None and not r["declared_gap"]]
    mc_differing = [r for r in rows if r["mc_limits_differ"]]
    pex_differing = [r for r in rows if r["pex_limits_differ"]]
    out += [
        "",
        "## What has no evidence, and why",
        "",
    ]
    if n7:
        out.append(
            f"- **Post-layout (item {ITEM_POST_LAYOUT}).** {len(rows) - len(uncovered) - len(gaps)} of "
            f"the {len(rows)} spec rows have a post-layout cell. "
            + (f"The other {len(uncovered)} have no item-{ITEM_POST_LAYOUT} citation: "
               f"{', '.join(f'`{r}`' for r in uncovered)}. The grid extracts the `gpio` cell "
               "alone ([`sim/gpio-pex/README.md`](../gpio-pex/README.md)), so a clamp drawn in "
               "another cell has no post-layout row. Each such cell reads `no evidence` and is "
               "never a pass." if uncovered else
               "Every spec row without a declared gap has an item-7 citation."))
    else:
        out.append(
            f"- **Post-layout (item {ITEM_POST_LAYOUT}).** Every row's post-layout cell reads "
            "`no evidence`: the manifest cites no post-layout extraction, so there is nothing "
            "to aggregate.")
    out += [
        f"- **Declared gaps.** {len(gaps)} of the {len(rows)} spec rows carry a "
        f"`gap` string in the manifest and are reported as `no evidence`, quoting that "
        "string as their parameter. The gap set is read from "
        f"`spec_rows[\"{ITEM_CORNER}\"][*].gap` on every build, never hard-coded, so this "
        "report follows the manifest when a gap is closed or added:",
    ]
    for r in gaps:
        out.append(f"  - `{r['row']}`: {r['declared_gap']}")
    if not gaps:
        out.append("  - (none in the manifest as built)")

    if related:
        out += [
            "",
            f"## {'Open findings' if misses else 'Related records'} the cited evidence does "
            "not show",
            "",
            "Each line is a record the manifest cites for no item, read from that bench's "
            "latest record on every build. It is disclosed here and in the item-8 envelope; "
            "it is not folded into the envelope's `status`, which follows the cited cells.",
            "",
        ]
        for f in related:
            out.append(finding_text(f, fmt))

    out += [
        "",
        "## Methodology",
        "",
        "### Where each number comes from",
        "",
        "- **The row spine** is the manifest's "
        f"`spec_rows[\"{ITEM_CORNER}\"]`, in manifest order. `spec/io-ring.md` names its "
        "parameters in prose and carries no row ids, so the spec section is linked for the "
        "human-readable parameter and the ids come from the manifest.",
        "- **Limits** are read from each cited envelope's `measurements[].limits`. This "
        "report holds no copy of a ratified number; a limit that changes in the spec "
        "reaches this table only by way of a re-run bench and a re-cited envelope.",
        "- **The binding corner** is the cited measurement instance closest to its own "
        "limit, normalized by that limit. The normalization matters: one envelope carries "
        "nine supply instances whose trip-point limits scale with `DVDD`, so the smallest "
        "absolute margin is not always the binding one. This is the same reduction "
        f"[`sim/gpio-corners/collect.py`]({link('sim/gpio-corners/collect.py')}) applies, "
        "and its `ROWS` measurement table is imported from there rather than retyped.",
        "- **Content hashes are not verified here.** The manifest's item-"
        f"{ITEM_CORNER} `content_hash` is the envelope's own `environment.netlist_sha256`, "
        f"not the sha256 of the cited file, and item-{ITEM_MC} citations carry none. "
        "Artifact freshness is `klt signoff`'s job, enforced on every PR by "
        f"[`.github/workflows/signoff.yml`]({link('.github/workflows/signoff.yml')}).",
        "- **The row-to-file mapping is asserted, not derived.** The manifest states which "
        "spec rows each envelope is evidence for (`klt signoff` records every item-"
        f"{ITEM_CORNER} row source as `asserted`), and this report inherits that assertion. "
        "It checks the mapping for consistency -- a cited row no measurement can supply, or "
        "a measurement whose base name is unknown, fails the build -- but it does not "
        "independently prove that a given envelope measures the row it is cited for.",
    ]
    if n7:
        leg = pl["schematic_leg"]
        suite = ("GPIO and unpowered supply-pad decks re-run on their extracted cells"
                 if any((r["post_layout"] or {}).get("pad") for r in rows)
                 else "GPIO suite re-run on the netlist extracted from the layout")
        rec = pl["record"]
        source = (f"all of one grid record ([`{posixpath.basename(rec)}`]({link(pl['records'][rec])}))"
                  if rec and pl["records"].get(rec) else
                  f"from {len(pl['records'])} grid records")
        lone = pl["reports_without_corner_companion"]
        if pl["limit_disagreements"]:
            agree = (f"on those the pinned request's limits differ from the corner envelope's "
                     f"for {', '.join(pl['limit_disagreements'])}")
        else:
            agree = "on those the pinned request's limits equal the corner envelope's"
        companions = (
            f"{pl['with_corner_companion']} of the {n7} reports share a request with a "
            f"corner-matrix envelope ({agree}) and {len(lone)} do not, so for those the pinned "
            f"request is the only limit this column has: item 5 cites just their nominal "
            f"companions ({', '.join(f'`{s}`' for s in lone)})."
            if lone else
            f"Each of the {n7} reports shares a request with a corner-matrix envelope, and "
            f"{agree.replace('on those ', '')}.")
        loose = (
            f"- **Report-only points.** {pl['report_only_points']} of the {pl['points']} delta "
            f"rows, in {', '.join(f'`{s}`' for s in pl['report_only_reports'])}, belong to a "
            "request that declares no limit: the spec bounds the pull resistances at nominal "
            "only, so the per-supply sweeps are characterisation. They are carried as the "
            "row's range and shift and never as a verdict; `meets limit` for "
            f"{', '.join(f'`{r}`' for r in pl['report_only_rows'])} rests on the limited "
            "points alone."
            if pl["report_only_points"] else None)
        out += [line for line in [
            "",
            "### The post-layout column",
            "",
            f"- **Source.** The {n7} `klt pex` reports the manifest cites for item "
            f"{ITEM_POST_LAYOUT}, {source}: the item-{ITEM_CORNER} {suite}, "
            "as one delta row per corner and measurement "
            f"({pl['points']} of the {pl['delta_rows']} delta rows of the cited reports, over "
            f"{pl['corner_count']} corners, "
            f"{', '.join(pl['processes'])} and "
            f"{', '.join(t.rstrip('C') + ' C' for t in pl['temperatures'])}; the other "
            f"{pl['delta_rows'] - pl['points']} are context measurements the requests declare "
            "for information only, with no limit and no spec row); `body_bias` is "
            f"{', '.join(f'`{b}`' for b in pl['body_bias'])} in every cited report.",
            "- **Limits come from the request each report pins.** A `klt pex` report "
            "compares two legs and carries no limit of its own. Each names its `klt sim` "
            "request by path and digest (`testbenches[].request`, `request_sha256`); the "
            "request is re-hashed here before it is read, and its `measurements[].limits` is "
            f"what the extracted leg was graded against. {companions}",
            loose,
            "- **The binding point** is the extracted-leg point closest to its limit, by the "
            "same normalized margin as the corner column. The percentage printed with it is "
            "that point's `delta_pct`, the extracted value against the schematic leg of the "
            "same run; the largest shift names the point that moved furthest in relative "
            "terms, over every point of the row whether or not it carries a limit. `meets "
            "limit` is the extracted leg's own status at every limited point of the row; an "
            "errored delta row is never a pass.",
            "- **The schematic leg is the corner record.** "
            + ((f"On all {leg['compared']} delta rows whose request and corner a cited "
                f"corner-matrix envelope also carries, the post-layout schematic leg reproduces "
                f"that record exactly, so the shift is against the same baseline as the corner "
                "column"
                if leg["max_abs_diff_pct"] == 0 else
                f"On the {leg['compared']} delta rows whose request and corner a cited "
                f"corner-matrix envelope also carries, the post-layout schematic leg "
                f"reproduces that record to within {leg['max_abs_diff_pct']:.3g} %, so the "
                "shift is against the same baseline as the corner column")
               + (f"; {leg['unmatched']} row(s) had no counterpart and were not compared"
                  if leg["unmatched"] else "") + "."
               if leg["compared"] else
               "No cited corner-matrix envelope shares a request and corner with the "
               "post-layout grid, so this report cannot say the two columns share a "
               "baseline."),
            "- **What the extraction is.** A lumped-RC model, stated verbatim in each cited "
            "report's `extraction.model` and in the grid record, with what it leaves out. "
            "Pre-silicon simulation of an extraction: no cell is ESD-rated or qualified.",
        ] if line is not None]
    out += [
        "",
        "### The alias map",
        "",
        "Item 5 names measurements and item 6 splits the pull devices into their own spec "
        "rows, so both have to be joined onto the spine. That join is this map, and it is "
        "the one design decision in this report:",
        "",
        "| Measurement-derived or item-6 row id | Spine row |",
        "|---|---|",
    ]
    for k, v in report["alias_map"].items():
        out.append(f"| `{k}` | `{v}` |")
    out += [
        "",
        "A row key that this map sends to a row the manifest does not cite it for is a hard "
        "error, not a silent drop; so is a measurement base name absent from `ROWS`.",
        "",
        "### Monte Carlo is not corner coverage",
        "",
        mc_coverage(report) + " The temperatures actually cited differ per row and are "
        "printed in each cell: the output-level and transfer rows are cited at three "
        "temperatures, the pull-device rows at 25 C alone. Where a row's cited campaigns "
        "disagree, the cell reports the weakest of them (lowest confidence-interval low bound).",
        "",
        "### The columns do not always share a limit",
        "",
    ]
    if mc_differing or pex_differing:
        out.append(
            f"{len(mc_differing)} row(s) carry a different limit in the corner and Monte Carlo "
            f"columns, and {len(pex_differing)} in the corner and post-layout columns. A cell "
            "whose limit differs from the row's corner-matrix limit renders it inline:")
        out.append("")
        out.append("| Row | Corner-matrix limit | Monte Carlo limit | Post-layout limit |")
        out.append("|---|---|---|---|")
        for r in rows:
            if not (r["mc_limits_differ"] or r["pex_limits_differ"]):
                continue
            cells = [r["corner"], r["monte_carlo"], r["post_layout"]]
            out.append(f"| `{r['row']}` | "
                       + " | ".join(target_str(x["limits"], x["unit"], fmt) if x else "no evidence"
                                    for x in cells) + " |")
        out += [
            "",
            "For the Monte Carlo column both are correct readings of the one ratified rule "
            "(VIL <= 0.3 * `DVDD`, VIH >= 0.7 * `DVDD`): the corner matrix evaluates it at "
            "the binding `DVDD` extreme, the Monte Carlo campaign at nominal `DVDD`. Neither "
            "is relaxed and neither is reconciled here -- reconciling them would be a spec "
            "change, which belongs in a decision record. A post-layout limit that differs "
            "from its corner-matrix limit means the two records were not generated from the "
            "same request: re-cite before reading the shift as a like-for-like comparison.",
        ]
    else:
        out.append("As built, every row's columns agree on its limit.")

    # --------------------------------------------------------------- evidence index
    out += [
        "",
        "## Evidence index",
        "",
        "Every file read for each row, which is exactly the set the manifest cites.",
        "",
        "| Row | Corner-matrix evidence | Monte Carlo evidence | Post-layout evidence |",
        "|---|---|---|---|",
    ]
    for r in rows:
        c, mc, p = r["corner"], r["monte_carlo"], r["post_layout"]

        def names(files):
            return ", ".join(f"[`{posixpath.basename(f)}`]({link(f)})" for f in files) \
                or "no evidence"
        out.append(f"| `{r['row']}` | {names(sorted({x['source'] for x in c['contributions']}) if c else [])} "
                   f"| {names(mc['sources'] if mc else [])} | {names(p['sources'] if p else [])} |")

    out += [
        "",
        "## Regenerating this report",
        "",
        "    sim/characterization/run.sh           # rewrite report.md, report.json and the item-8 envelope",
        "    sim/characterization/run.sh --check   # fail if the committed report, envelope or item-8 pin is stale",
        "",
        f"`run.sh` also derives [`{ENVELOPE}`]({link(ENVELOPE)}), the `\"kind\": \"generic\"` "
        f"evidence envelope for T1 item {ITEM_REPORT}: its `status` follows "
        f"`{STATUS_RULE}`. The envelope binds both report files by path and content hash "
        "and the manifest pins their combined digest. `klt signoff` unmeets the item on a "
        "failing envelope, a wrong pin or a missing file; because item "
        f"{ITEM_REPORT} accepts a bare envelope, a report edited without regenerating the "
        "envelope still grades `met` with `input_verified: false`, so `--check` is what "
        "refuses a hand-edited report, and it runs on every pull request.",
        "",
        f"`--check` runs on every pull request. Any change to [`{report['manifest']}`]"
        f"({link(report['manifest'])}) -- a new citation, a closed or added `gap`, a "
        "re-pointed record -- must be accompanied by a regenerated report and envelope in "
        "the same pull request, the same obligation the committed `klt signoff` record "
        "already carries.",
        "",
    ]
    return "\n".join(out)


def report_hashes(outdir):
    """{repo-relative path: `sha256:` digest} of the two report files as written to `outdir`."""
    out = {}
    for rel in (REPORT_JSON, REPORT_MD):
        digest = sha256_file(os.path.join(outdir, posixpath.basename(rel)))
        if digest is None:
            fail(f"{os.path.join(outdir, posixpath.basename(rel))} was not written")
        out[rel] = f"sha256:{digest}"
    return out


def write(outdir, report, fmt):
    os.makedirs(outdir, exist_ok=True)
    jpath = os.path.join(outdir, posixpath.basename(REPORT_JSON))
    with open(jpath, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, sort_keys=True)
        f.write("\n")
    mpath = os.path.join(outdir, posixpath.basename(REPORT_MD))
    with open(mpath, "w", encoding="utf-8") as f:
        f.write(render_md(report, fmt))
    return [jpath, mpath]


def write_envelope(path, envelope):
    """Write the item-8 envelope; returns the path written."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(envelope, f, indent=2, sort_keys=True)
        f.write("\n")
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("repo", help="repository root")
    ap.add_argument("--out", help="output directory (default: this script's directory)")
    ap.add_argument("--envelope", help=f"item-8 envelope path (default: <repo>/{ENVELOPE})")
    ap.add_argument("--check", action="store_true",
                    help="build to a temporary directory and byte-compare against the "
                         "committed report and envelope; exit 1 on drift")
    args = ap.parse_args()

    repo = os.path.abspath(args.repo)
    here = os.path.dirname(os.path.abspath(__file__))
    committed = os.path.abspath(args.out) if args.out else here
    envelope_path = args.envelope or os.path.join(repo, ENVELOPE)
    collect = load_collect(repo)
    report = build(repo, collect)
    rows = report["rows"]
    gaps = sum(1 for r in rows if r["declared_gap"])

    if not args.check:
        written = write(committed, report, collect.fmt)
        envelope = envelope_of(report, report_hashes(committed))
        written.append(write_envelope(envelope_path, envelope))
        for p in written:
            print(f"characterization: wrote {os.path.relpath(p, repo)}")
        print(f"characterization: {len(rows)} spec rows, "
              f"{sum(1 for r in rows if r['status'] == 'pass')} meeting their limit, "
              f"{gaps} declared gap(s) with no evidence")
        print(f"characterization: item-{ITEM_REPORT} envelope is {envelope['status']} "
              f"({envelope['summary']})")
        pin = citation_of(envelope)
        print(f"characterization: cite it in {MANIFEST} as evidence[\"{ITEM_REPORT}\"] = "
              f"{json.dumps(pin, sort_keys=True)}, then regenerate "
              "manifests/gf180-io-ring.signoff.json")
        cited = (read_json(repo, MANIFEST).get("evidence") or {}).get(ITEM_REPORT)
        if cited != pin:
            print(f"characterization: NOTE: {MANIFEST} does not pin this envelope yet "
                  f"(evidence[\"{ITEM_REPORT}\"] is {json.dumps(cited, sort_keys=True)})")
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        drift = []
        fresh = write(tmp, report, collect.fmt)
        envelope = envelope_of(report, report_hashes(tmp))
        fresh.append(write_envelope(os.path.join(tmp, "item8.json"), envelope))
        for path in fresh:
            name = os.path.basename(path)
            old = envelope_path if name == "item8.json" else os.path.join(committed, name)
            where = os.path.relpath(old, repo)
            with open(path, "rb") as f:
                new_bytes = f.read()
            try:
                with open(old, "rb") as f:
                    old_bytes = f.read()
            except OSError as e:
                print(f"characterization: {where} is missing: {e}", file=sys.stderr)
                drift.append(name)
                continue
            if old_bytes != new_bytes:
                drift.append(name)
                print(f"---- {where}: committed (-) vs fresh (+) ----", file=sys.stderr)
                diff = difflib.unified_diff(
                    old_bytes.decode("utf-8", "replace").splitlines(),
                    new_bytes.decode("utf-8", "replace").splitlines(),
                    fromfile=f"committed/{name}", tofile=f"fresh/{name}", lineterm="")
                for i, line in enumerate(diff):
                    if i >= 80:
                        print("... (diff truncated)", file=sys.stderr)
                        break
                    print(line, file=sys.stderr)
        pin = citation_of(envelope)
        cited = (read_json(repo, MANIFEST).get("evidence") or {}).get(ITEM_REPORT)
        if cited != pin:
            drift.append(f"{MANIFEST} evidence[{ITEM_REPORT!r}]")
            print(f"characterization: {MANIFEST} does not pin the regenerated envelope: "
                  f"evidence[{ITEM_REPORT!r}] is {json.dumps(cited, sort_keys=True)}, expected "
                  f"{json.dumps(pin, sort_keys=True)}; cite it and regenerate "
                  "manifests/gf180-io-ring.signoff.json", file=sys.stderr)
        if drift:
            print("characterization: FAIL: stale: " + ", ".join(drift) + ". Regenerate and "
                  f"commit in this same change:\n  {REPORT_DIR}/run.sh", file=sys.stderr)
            return 1
        print("characterization: committed report is fresh (report.md, report.json and the "
              "item-8 envelope match a fresh build, and the manifest pins that envelope)")
        return 0


def citation_of(envelope):
    """The manifest entry that cites `envelope`: its path and its own content hash."""
    return {"file": ENVELOPE, "content_hash": envelope["provenance"]["input"]["content_hash"]}


if __name__ == "__main__":
    sys.exit(main())
