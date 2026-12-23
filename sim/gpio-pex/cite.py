#!/usr/bin/env python3
"""Cite a gpio-pex grid record as T1 item 7 evidence in the block manifest.

    python3 -I cite.py <recorddir> <manifest.json>

Sets evidence["7"] to one citation per `klt pex` report of the record (file path relative to
the repo root, the report's own provenance.input.content_hash, the spec rows it covers) and
leaves everything else in the manifest as it is. Regenerate
manifests/gf180-io-ring.signoff.json afterwards (manifests/README.md). `klt signoff` grades
item 7 `met` only when every cited report is `pass`, of kind `pex` and fresh.

A record is REFUSED, and the manifest left untouched, unless it is a complete grid run that
passes every check item 7 rests on:

  * all 19 GPIO requests of the suite are present (`requests.list` and one report each), so a
    `--probe-batch` record -- one corner of one deck -- can never be cited;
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
import hashlib
import json
import os
import sys

MODES = ("5v", "3v3")
#: request stem -> the item-5 spec rows (sim/gpio-corners/cite.py ids) its delta rows measure
COVERS = {}
for m in MODES:
    COVERS[f"vol_{m}"] = [f"vol_{m}"]
    COVERS[f"voh_{m}"] = [f"voh_{m}"]
    COVERS[f"edges_{m}"] = [f"rise_{m}", f"fall_{m}"]
    COVERS[f"xfer_{m}"] = [f"vil_{m}", f"vih_{m}", f"hyst_{m}"]
    COVERS[f"cap_{m}"] = [f"cap_{m}"]
    COVERS[f"pullup_{m}"] = [f"pull_{m}"]
    COVERS[f"pullup_{m}_nominal"] = [f"pull_{m}"]
    COVERS[f"pulldown_{m}"] = [f"pull_{m}"]
    COVERS[f"pulldown_{m}_nominal"] = [f"pull_{m}"]
COVERS["esd_pad"] = ["esd_pad_clamp"]

LAYOUT = "layout/gf180_io_ring.gds"
VARIANT_FILE = "sim/pdk.json"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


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

    if env.get("status") != "pass":
        bad(f"{stem}: status {env.get('status')!r}, not 'pass' (passed {env.get('passed')}, "
            f"failed {env.get('failed')}, errored {env.get('errored')})")
    for key in ("failed", "errored"):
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
        if r.get("status") != "pass":
            bad(f"{stem}: delta row {r.get('measurement')} at {r.get('corner_id')} is "
                f"{r.get('status')!r}")
        for side in ("schematic_value", "extracted_value"):
            v = r.get(side)
            if not isinstance(v, (int, float)) or isinstance(v, bool) or v != v:
                bad(f"{stem}: delta row {r.get('measurement')} at {r.get('corner_id')} has "
                    f"{side} {v!r}")
        if r.get("schematic_status") not in ("pass", "absent"):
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
        if remote.get("state") != "done" or str(remote.get("exit_code")) != "0":
            bad(f"{stem}: the {side} leg job {job} ended {remote.get('state')!r} with exit code "
                f"{remote.get('exit_code')!r}")
        if remote.get("runner_klt_version") != remote.get("client_klt_version"):
            bad(f"{stem}: the {side} leg ran runner klt {remote.get('runner_klt_version')!r} "
                f"under client klt {remote.get('client_klt_version')!r}")
        if (remote.get("runner_request_features") or {}).get("status") != "supported":
            bad(f"{stem}: the {side} leg's runner does not support the request features")
    if tbs[0].get("nothing_simulated_corners"):
        bad(f"{stem}: corners where neither leg produced a value: {tbs[0]['nothing_simulated_corners']}")

    for role, key, fname in (("request", "request", f"{stem}.json"),
                             ("netlist", "netlist", f"{stem}.sp"),
                             ("schematic_netlist", "schematic_netlist", "gpio.spice"),
                             ("reference_netlist", "reference_netlist", "gpio.spice")):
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
    if listed is not None and sorted(listed) != sorted(COVERS):
        missing = sorted(set(COVERS) - set(listed))
        extra = sorted(set(listed) - set(COVERS))
        problems.append(f"requests.list names {len(listed)} request(s), not the {len(COVERS)} of the grid"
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
    for stem in COVERS:
        env = check_report(rec, stem, layout_hash, variant, root, problems) if listed is not None else None
        if env is not None:
            cites.append({"file": os.path.relpath(os.path.join(rec, "pex", stem + ".json"), root),
                          "content_hash": env["provenance"]["input"]["content_hash"],
                          "rows": COVERS[stem]})
            netlists.add((env.get("extraction") or {}).get("netlist_sha256"))
    if cites and len(netlists) != 1:
        problems.append(f"the reports name {len(netlists)} different extracted netlists, expected 1")
    if problems:
        refuse(rec, problems)
    m.setdefault("evidence", {})["7"] = cites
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
