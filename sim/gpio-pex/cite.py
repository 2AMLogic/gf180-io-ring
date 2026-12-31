#!/usr/bin/env python3
"""Cite a gpio-pex grid record as T1 item 7 evidence in the block manifest.

    python3 -I cite.py <recorddir> <manifest.json>

Replaces the GPIO or supply-pad citations in evidence["7"] (file path relative to
the repo root, the report's own provenance.input.content_hash, the spec rows it covers) and
leaves everything else in the manifest as it is. Regenerate
manifests/gf180-io-ring.signoff.json afterwards (manifests/README.md). `klt signoff` grades
item 7 `met` only when every cited report is `pass`, of kind `pex` and fresh.

The separate supply-pad grid must cover both rail clamps at all 15 unpowered corners.
A finite over-limit peak is cited with its measured verdict. Both sets keep all other
item-7 citations.

A GPIO record is REFUSED, and the manifest left untouched, unless it is a complete grid run that
passes every check item 7 rests on:

  * all 19 GPIO requests of the suite (`grid.py`) are present (`requests.list` and one report
    each), so a `--probe-batch` record -- one corner of one deck -- can never be cited;
  * every report is `status: pass`: no failed, errored or unfinished row, and no pin-count,
    pin-order or backend diagnostic;
  * every report's `body_bias` is `biased`, with no unbiased device and no unbiased net;
  * both legs of every report ran on the batch fleet: an `environment.remote.job_id` on each
    side, the runner's klt version equal to the client's, and the request features supported;
  * every report extracted the layout that is on disk now: its `provenance.input.content_hash`
    equals the sha256 of `layout/gf180_io_ring.gds` and the hash the manifest pins for item 2,
    and all 19 reports name the same extracted netlist (one cell, extracted 19 times);
  * every report's `provenance.pdk.name` is the pinned variant (sim/pdk.json);
  * the four schematic-side inputs each report records -- its request, the testbench body, the
    DUT and the reference netlist -- are in the record where the report names them, and each
    re-hashes to the digest the report records.
"""
import json
import os
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
sys.path.insert(0, SIM)
from gpio_common import finite, sha256_file  # noqa: E402
from pex_dut import RAIL_CLAMPS, pad_binding  # noqa: E402
sys.path.insert(0, HERE)
from grid import COVERS  # noqa: E402

LAYOUT = "layout/gf180_io_ring.gds"
VARIANT_FILE = "sim/pdk.json"


def refuse(rec, problems, shown=25):
    sys.exit("cite: refusing %s:\n  %s\nThe manifest was not modified." % (
        rec, "\n  ".join(problems[:shown] + ([f"... and {len(problems) - shown} more"] if len(problems) > shown else []))))


def check_report(rec, stem, layout_hash, variant, root, problems):
    path = os.path.join(rec, "pex", stem + ".json")
    try:
        env = json.load(open(path))
    except (OSError, ValueError) as e:
        problems.append(f"{stem}: report unreadable: {e}")
        return None
    bad = problems.append

    # The two single-pad sweeps also record a measured miss as evidence for review.
    rail = stem in RAIL_CLAMPS
    statuses = ("pass", "fail") if rail else ("pass",)
    if env.get("status") not in statuses:
        bad(f"{stem}: status {env.get('status')!r}, expected {statuses} (passed {env.get('passed')}, "
            f"failed {env.get('failed')}, errored {env.get('errored')})")
    for key in (("errored",) if rail else ("failed", "errored")):
        if env.get(key) != 0:
            bad(f"{stem}: {key} is {env.get(key)!r}, expected 0")
    if env.get("unfinished"):
        bad(f"{stem}: {len(env['unfinished'])} unfinished leg(s)")
    for key in ("pin_count_mismatch", "pin_order_mismatch", "flat_dut_mismatch", "backend_failure"):
        if env.get(key) is not None:
            bad(f"{stem}: {key} is not null")
    delta = env.get("delta") or []
    if not delta:
        bad(f"{stem}: no delta rows")
    for r in delta:
        if r.get("status") not in statuses:
            bad(f"{stem}: delta row {r.get('measurement')} at {r.get('corner_id')} is "
                f"{r.get('status')!r}")
        for side in ("schematic_value", "extracted_value"):
            v = r.get(side)
            if isinstance(v, bool) or not finite(v):
                bad(f"{stem}: delta row {r.get('measurement')} at {r.get('corner_id')} has "
                    f"{side} {v!r}")
        if r.get("schematic_status") not in (*statuses, "absent"):
            bad(f"{stem}: {r.get('measurement')} at {r.get('corner_id')} fails its limit on the "
                f"schematic leg ({r.get('schematic_status')!r})")

    bb = env.get("body_bias")
    if not isinstance(bb, dict) or bb.get("status") != "biased" or bb.get("unbiased_device_count") != 0 \
            or bb.get("unbiased_nets") != []:
        bad(f"{stem}: body_bias is {json.dumps(bb, sort_keys=True)}, expected status 'biased' "
            "with no unbiased device or net")

    prov = env.get("provenance") or {}
    if (prov.get("input") or {}).get("content_hash") != layout_hash:
        bad(f"{stem}: provenance.input.content_hash {(prov.get('input') or {}).get('content_hash')!r} "
            f"is not the sha256 of {LAYOUT} on disk ({layout_hash})")
    if (prov.get("pdk") or {}).get("name") != variant:
        bad(f"{stem}: provenance.pdk.name {(prov.get('pdk') or {}).get('name')!r} is not the "
            f"pinned variant {variant!r}")

    tbs = env.get("testbenches") or []
    if len(tbs) != 1:
        bad(f"{stem}: {len(tbs)} testbenches, expected 1")
        return env
    sides = tbs[0].get("sides") or {}
    for side in ("schematic", "extracted"):
        remote = ((sides.get(side) or {}).get("environment") or {}).get("remote") or {}
        job = remote.get("job_id")
        if not job:
            bad(f"{stem}: the {side} leg has no environment.remote.job_id (it did not run on the batch fleet)")
            continue
        job_result = remote.get("state"), str(remote.get("exit_code"))
        verdict_exit = (rail and job_result == ("failed", "3")
                        and (remote.get("exit_reason") or {}).get("report_status") == "fail"
                        and any(r.get(side + "_status") == "fail" for r in delta))
        if job_result != ("done", "0") and not verdict_exit:
            bad(f"{stem}: the {side} leg job {job} ended {remote.get('state')!r} with exit code "
                f"{remote.get('exit_code')!r}")
        if remote.get("runner_klt_version") != remote.get("client_klt_version"):
            bad(f"{stem}: the {side} leg ran runner klt {remote.get('runner_klt_version')!r} "
                f"under client klt {remote.get('client_klt_version')!r}")
        if (remote.get("runner_request_features") or {}).get("status") != "supported":
            bad(f"{stem}: the {side} leg's runner does not support the request features")
    if tbs[0].get("nothing_simulated_corners"):
        bad(f"{stem}: corners where neither leg produced a value: {tbs[0]['nothing_simulated_corners']}")

    dut = RAIL_CLAMPS[stem][0] + ".spice" if rail else "gpio.spice"
    for role, key, fname in (("request", "request", f"{stem}.json"),
                             ("netlist", "netlist", f"{stem}.sp"),
                             ("schematic_netlist", "schematic_netlist", dut),
                             ("reference_netlist", "reference_netlist", dut)):
        digest = tbs[0].get(f"{key}_sha256") if key != "reference_netlist" else env.get("reference_netlist_sha256")
        where = (tbs[0].get(key) if key != "reference_netlist" else env.get("reference_netlist")) or {}
        want = os.path.join("sim", "gpio-pex", "records", os.path.basename(rec), "requests", fname)
        if where.get("path") != want or where.get("scope") != "repo":
            bad(f"{stem}: {role} is {json.dumps(where)}, expected {{'path': {want!r}, 'scope': 'repo'}}")
        local = os.path.join(rec, "requests", fname)
        if not os.path.isfile(local):
            bad(f"{stem}: {role} {want} is not in the record")
        elif digest != sha256_file(local):
            bad(f"{stem}: {role} {want} re-hashes to a digest other than the one the report records")
    if rail:
        req_path = Path(rec, "requests", stem + ".json").relative_to(root)
        try:
            pad_binding(Path(root), stem, env, req_path, json.loads((Path(root) / req_path).read_text()),
                        layout_hash)
        except (OSError, TypeError, KeyError, ValueError) as e:
            bad(f"{stem}: {e}")
    return env


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    rec, manifest = os.path.abspath(sys.argv[1]), sys.argv[2]
    root = os.path.dirname(os.path.dirname(os.path.abspath(manifest)))  # <repo>/manifests/<manifest>
    if os.path.relpath(rec, root).startswith(".."):
        sys.exit(f"cite: {rec} is not inside the repository {root}")
    problems = []
    try:
        listed = open(os.path.join(rec, "requests.list")).read().split()
    except OSError as e:
        listed = None
        problems.append(f"requests.list unreadable: {e}")
    rails = listed is not None and any(stem in RAIL_CLAMPS for stem in listed)
    covers = {stem: [stem + "_clamp"] for stem in RAIL_CLAMPS} if rails else COVERS
    if listed is not None and sorted(listed) != sorted(covers):
        missing = sorted(set(covers) - set(listed))
        extra = sorted(set(listed) - set(covers))
        problems.append(f"requests.list names {len(listed)} request(s), not the {len(covers)} of the grid"
                        + f" (missing {missing})" * bool(missing) + f" (unexpected {extra})" * bool(extra))
    layout_hash = sha256_file(os.path.join(root, LAYOUT))
    variant = json.load(open(os.path.join(root, VARIANT_FILE)))["variant"]
    m = json.load(open(manifest))
    item2 = m.get("evidence", {}).get("2")
    pinned = item2.get("content_hash") if isinstance(item2, dict) else None
    if pinned != layout_hash:
        problems.append(f"the manifest pins {pinned!r} for item 2, but {LAYOUT} on disk hashes to "
                        f"{layout_hash}; regenerate the item-2 evidence first")
    cites, netlists = [], set()
    for stem in covers:
        env = check_report(rec, stem, layout_hash, variant, root, problems) if listed is not None else None
        if env is not None:
            cites.append({"file": os.path.relpath(os.path.join(rec, "pex", stem + ".json"), root),
                          "content_hash": env["provenance"]["input"]["content_hash"],
                          "rows": covers[stem]})
            netlists.add((env.get("extraction") or {}).get("netlist_sha256"))
    if not rails and cites and len(netlists) != 1:
        problems.append(f"the reports name {len(netlists)} different extracted netlists, expected 1")
    if problems:
        refuse(rec, problems)
    # A run replaces its own group. Keep the other cells' reports and their order.
    others = [c for c in m["evidence"].get("7", []) if Path(c["file"]).stem not in covers]
    m["evidence"]["7"] = others + cites if rails else cites + others
    with open(manifest, "w") as f:
        json.dump(m, f, indent=2)
        f.write("\n")
    rows = []
    for c in cites:
        for r in c["rows"]:
            if r not in rows:
                rows.append(r)
    print(f"cite: {len(cites)} pex citations, {len(rows)} spec rows, layout {layout_hash}")


if __name__ == "__main__":
    main()
