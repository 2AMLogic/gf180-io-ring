#!/usr/bin/env python3
"""Check the Monte Carlo reports of a record dir and turn them into `klt yield` envelopes.

    python3 -I collect.py <record-dir> --yield-cmd "<klt with klt_yield_native>"   nominal campaign
    python3 -I collect.py <record-dir> --yield-cmd CMD --negative KIND             negative control
                                                                                   (rx | pull | nostat)

Nominal: for every request in <record-dir>/requests, <record-dir>/klt/<stem>.json must be a
`klt sim` report with n samples, none errored, every measurement finite and with non-zero
spread (a zero-variance set means the statistics switches never reached the devices; that is
refused, never graded). The request's shape is checked against its netlist (DR-0010): it must
load the library's `statistical` section with both switches on. The MOS parameters that
`sw_stat_global` scales are set only in that section, so a netlist that sets the switch over
a corner section such as `typical` samples no global spread. The first campaign did exactly
that and passed here, because mismatch alone moved every row.
Each report goes through `klt yield` -> yield/<stem>.json; xfer and
pull decks are re-derived with their seeded known-bad variant (`klt yield-samples`) so the
envelope carries a `negative_control`, which must read `detected` for the measurement it
targets (hyst for rx, r_pulldown for pull).

Switch controls: ctl-global (sw_stat_global=1, sw_stat_mismatch=0) and ctl-mismatch (the
reverse) hold the five decks at 5 V and 25 C, on the same section. Their reports in
control/<kind>/ are held to the same shape and spread checks, so a global-only control with
zero spread is refused. Each control's spread is listed beside its nominal row, with the
switch that produced the larger one.

Every report must name the pinned model: provenance.deck.content_hash has to equal the
sha256 of $PDK_MODELDIR/sm141064.ngspice. run.sh passes its PDK_MODELDIR, the directory
check_env.sh found, to this script; a direct caller exports it. When the model cannot be
located no deck is checked and the record is refused (exit 2), never passed.

Writes results.tsv and table.md, one row per (request, measurement).
Exit 0: data valid and every row meets its target_yield. Exit 3: data valid, some row misses
its limit (reported, not hidden). Exit 1: invalid data / harness failure, or an uncaught error
(a report that cannot be read). Exit 2: the pinned model cannot be located, so no report's
deck hash was checked.

--negative KIND: evaluates the known-bad campaign on its own against the same limits. rx and
pull exit 3, the status of a row missing its limit, because their rows must fail; nostat exits
1 because the zero-variance guard must trip. Each exits 0 when it did not. run.sh counts only
that status as the control failing as it must and voids every other one, so for rx and pull a
refusal (1: a bad request, report or deck, a yield failure, a control not detected) and a
crash (1) are never a passing control.
"""
import glob
import hashlib
import json
import os
import re
import shlex
import statistics
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from gpio_common import finite  # noqa: E402

CONTROL = {"xfer": ("rx", "hyst"), "pulldown": ("pull", "r_pulldown")}  # pull-up is nominally failing: no control can show

#: request directory -> (sw_stat_global, sw_stat_mismatch) its netlists must set. The campaign
#: and its seeded known-bad variants run both switches on; each switch control keeps one on.
SWITCHES = {"requests": (1, 1), "neg-rx": (1, 1), "neg-pull": (1, 1),
            "ctl-global": (1, 0), "ctl-mismatch": (0, 1)}
#: where each switch control's `klt sim` report lands, under <record-dir>/control/
CONTROL_REPORTS = {"ctl-global": "global", "ctl-mismatch": "mismatch"}
#: the only library section whose MOS parameters carry the global statistics switch
STAT_SECTION = "statistical"


def load(p):
    """Local on purpose: this collector has NO `_unreadable` branch, so it must see a read
    failure as an exception. sim/gpio_common.py's `load` returns a `{"_unreadable": ...}`
    sentinel instead, which here would read as a report with zero corners (or a KeyError on
    `monte_carlo`) rather than as a corrupt fleet report. Do not swap it for the shared one
    without adding that check at both call sites below."""
    with open(p) as f:
        return json.load(f)


REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def rel(p):
    """Path as seen from the repo root: the envelopes record the samples path they were given, and
    a committed envelope must name it repo-relative for `klt signoff` to re-hash it anywhere."""
    return os.path.relpath(os.path.abspath(p), REPO)


def run_yield(cmd, args):
    args = [rel(a) if os.path.exists(a) else a for a in args]
    r = subprocess.run(cmd + ["yield"] + args, capture_output=True, text=True, cwd=REPO)
    out = r.stdout
    try:
        return r.returncode, json.loads(out[out.index("{"):])
    except ValueError:
        return r.returncode, {"error": {"message": (r.stderr or out)[-400:]}}


def check_report(path, expect_n):
    """Problems with one sim report; empty list = usable sample set."""
    rep = load(path)
    corners = rep.get("corners") or []
    bad = []
    if len(corners) != expect_n:
        bad.append(f"{len(corners)} samples, expected {expect_n}")
    names = {}
    for c in corners:
        if c.get("status") == "error":
            bad.append(f"{c.get('corner_id')}: errored {[d.get('code') for d in c.get('diagnostics', [])]}")
            continue
        for m in c.get("measurements", []):
            v = m.get("value")
            if not finite(v):
                bad.append(f"{c.get('corner_id')}: {m['name']} missing or non-finite ({v!r})")
            else:
                names.setdefault(m["name"], []).append(v)
    for n, vs in names.items():
        if len(set(vs)) < 2 or statistics.pstdev(vs) == 0:
            bad.append(f"{n}: zero variance over {len(vs)} samples (sw_stat_* did not reach the devices)")
    return bad[:6]


def switches_of(sp):
    """(sw_stat_global, sw_stat_mismatch) a generated netlist sets, or None if it sets neither."""
    with open(sp) as f:
        m = re.search(r"(?m)^\.param\s+sw_stat_global=(\d+)\s+sw_stat_mismatch=(\d+)", f.read())
    return (int(m.group(1)), int(m.group(2))) if m else None


def sections_of(req_path):
    """Every model library section a request loads, over all its process entries."""
    with open(req_path) as f:
        req = json.load(f)
    return [s for p in req.get("corners", {}).get("process", []) for s in p.get("sections", [])]


def check_request(rec, group, stem):
    """Shape problems of one request: the statistics switches its netlist sets, against the
    switches its group must run and the section it loads. Empty list = usable."""
    sp, rj = (os.path.join(rec, group, stem + ext) for ext in (".sp", ".json"))
    if not (os.path.isfile(sp) and os.path.isfile(rj)):
        return [f"{group}/{stem}.sp or .json is missing"]
    bad = []
    sw, want = switches_of(sp), SWITCHES[group]
    if sw != want:
        bad.append(f"{group} netlist sets sw_stat_global,sw_stat_mismatch={sw}, expected {want}")
    sections = sections_of(rj)
    if STAT_SECTION not in sections:
        bad.append(f"{group} loads {sections}, not `{STAT_SECTION}`"
                   + (": the MOS parameters that sw_stat_global scales are set only there, "
                      "so global spread is not sampled (DR-0010)" if want[0] else ""))
    return bad


def model_hash():
    """`sha256:<hex>` of the pinned model file, or None when $PDK_MODELDIR does not name it."""
    d = os.environ.get("PDK_MODELDIR")
    p = os.path.join(d, "sm141064.ngspice") if d else None
    if not p or not os.path.isfile(p):
        return None
    with open(p, "rb") as f:
        return "sha256:" + hashlib.sha256(f.read()).hexdigest()


def check_deck(path, want):
    """Whether a report was run on the pinned model `want`; empty list = it was."""
    got = ((load(path).get("provenance") or {}).get("deck") or {}).get("content_hash")
    if got == want:
        return []
    return [f"provenance.deck.content_hash is {got!r}, not the pinned model {want!r}"]


def spreads(path):
    """Population standard deviation of every measurement's samples in a valid report."""
    values = {}
    for c in load(path).get("corners") or []:
        for m in c.get("measurements", []):
            values.setdefault(m["name"], []).append(m["value"])
    return {n: statistics.pstdev(vs) for n, vs in values.items()}


def table_row(stem, m, ctl, spread=None):
    """`spread` maps a switch control ('global', 'mismatch') to the stddev it produced for
    this measurement; `spread_from` names the switch with the larger one."""
    y = m["yield"]["empirical"]
    ci = y["confidence_interval"]
    cap = m["capability"]
    spread = spread or {}
    g, mm = spread.get("global"), spread.get("mismatch")
    return {"stem": stem, "name": m["name"], "n": m["n"], "mean": m["distribution"]["mean"],
            "std": m["distribution"]["stddev"], "limits": m["limits"], "yield": y["estimate"],
            "ci": (ci["low"], ci["high"]), "cpk": cap.get("cpk"), "size": m["sample_size"]["verdict"],
            "status": m["status"], "control": ctl, "std_global_only": g, "std_mismatch_only": mm,
            "spread_from": None if g is None or mm is None else ("global" if g > mm else "mismatch")}


def check_reports(rec, group, report_dir, deck_hash):
    """The reports of one request group: ({stem: {measurement: stddev}}, problems). Every
    request in <rec>/<group> is checked for shape, then its report in <rec>/<report_dir> for
    sample count, errors, spread and the pinned model. Only a clean report contributes a
    spread. A group that is not in the record contributes nothing."""
    found, problems = {}, []
    gdir = os.path.join(rec, group)
    if not os.path.isdir(gdir):
        return found, problems
    for p in sorted(glob.glob(os.path.join(gdir, "*.json"))):
        stem = os.path.basename(p)[:-5]
        bad = check_request(rec, group, stem)
        rpath = os.path.join(rec, report_dir, stem + ".json")
        if not os.path.exists(rpath):
            bad.append("no report")
        else:
            bad += check_report(rpath, load(p)["monte_carlo"]["n"]) + check_deck(rpath, deck_hash)
        problems += [f"{group}/{stem}: {b}" for b in bad]
        if not bad:
            found[stem] = spreads(rpath)
    return found, problems


def sig(x):
    """A stddev for the table, blank when the row has no such control."""
    return "-" if x is None else f"{x:.3g}"


def main():
    a = sys.argv[1:]
    if len(a) < 3 or a[1] != "--yield-cmd":
        sys.exit(__doc__)
    rec, cmd = a[0], shlex.split(a[2])
    neg = a[4] if len(a) == 5 and a[3] == "--negative" else None
    deck_hash = model_hash()
    reqs = sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(rec, "requests", "*.json")))
    if not reqs:
        print("collect: FAIL: no requests in the record dir", file=sys.stderr)
        return 1
    if deck_hash is None:
        print(f"collect: FAIL: cannot locate the pinned model: PDK_MODELDIR={os.environ.get('PDK_MODELDIR')!r} does not "
              "name a directory holding sm141064.ngspice, so no report's deck hash was checked", file=sys.stderr)
        return 2
    os.makedirs(os.path.join(rec, "yield"), exist_ok=True)
    problems, rows, controls = [], [], []
    # the switch controls first: their spread is reported beside the nominal row it explains.
    # A nominal record without both of them cannot show which switch produced the spread.
    ctl_spread = {}
    for group, kind in CONTROL_REPORTS.items():
        if not neg and not glob.glob(os.path.join(rec, group, "*.json")):
            problems.append(f"{group}: no {kind}-only control in the record")
        found, bad = check_reports(rec, group, os.path.join("control", kind), deck_hash)
        problems += bad
        for stem, sp in found.items():
            for name, s in sp.items():
                ctl_spread.setdefault((stem, name), {})[kind] = s
    for p in glob.glob(os.path.join(rec, "repeat", "*.json")):  # run.sh's repeat run
        problems += [f"repeat/{os.path.basename(p)[:-5]}: {b}" for b in check_deck(p, deck_hash)]
    for stem in reqs:
        deck = stem.split("_")[0]
        n = load(os.path.join(rec, "requests", stem + ".json"))["monte_carlo"]["n"]
        rpath = os.path.join(rec, "klt", stem + ".json")
        if not os.path.exists(rpath):
            problems.append(f"{stem}: no report")
            continue
        # --negative nostat is the zero-variance control itself: its one request leaves both
        # switches at 0 on purpose, so only its sample set is judged.
        bad = [] if neg == "nostat" else check_request(rec, "requests", stem)
        bad += check_report(rpath, n) + check_deck(rpath, deck_hash)
        problems += [f"{stem}: {b}" for b in bad]
        if bad:
            continue
        rc, env = run_yield(cmd, [rpath, "--format", "json"])
        if "measurements" not in env:
            problems.append(f"{stem}: klt yield failed: {env.get('error', {}).get('message')}")
            continue
        json.dump(env, open(os.path.join(rec, "yield", stem + ".json"), "w"), indent=2)
        ctl = {}
        npath = os.path.join(rec, "negative", stem + ".json")
        if os.path.exists(npath) and deck in CONTROL:
            # the seeded known-bad variant's draw, graded against the nominal limits, for the one
            # measurement the defect targets (klt yield-samples keeps only that measurement)
            kind, target = CONTROL[deck]
            problems += [f"{stem}: known-bad variant {b}" for b in check_deck(npath, deck_hash)]
            r = subprocess.run(cmd + ["yield-samples", rel(rpath), "--negative-control", rel(npath),
                               "--measurement", target, "--description",
                               f"seeded mis-sized variant '{kind}', same seed", "--format", "json"],
                               capture_output=True, text=True, cwd=REPO)
            if r.returncode != 0:
                problems.append(f"{stem}: yield-samples failed: {r.stderr[-300:]}")
                continue
            sdoc = os.path.join(rec, "yield", f"{stem}.{target}-samples.json")
            open(sdoc, "w").write(r.stdout)
            rc2, cenv = run_yield(cmd, [sdoc, "--format", "json"])
            if "measurements" not in cenv:
                problems.append(f"{stem}: klt yield (control) failed: {cenv.get('error', {}).get('message')}")
                continue
            json.dump(cenv, open(os.path.join(rec, "yield", f"{stem}.{target}-control.json"), "w"), indent=2)
            ctl[target] = cenv["measurements"][0]["negative_control"]["verdict"]
            controls.append((stem, target, ctl[target]))
            if ctl[target] != "detected":
                problems.append(f"{stem}: negative control on {target} is {ctl[target]}, must be detected")
        for m in env["measurements"]:
            if m["sample_size"]["verdict"] == "insufficient" and not neg:
                problems.append(f"{stem}: {m['name']} sample_size insufficient")
            rows.append(table_row(stem, m, ctl.get(m["name"]), ctl_spread.get((stem, m["name"]))))
    if neg == "nostat":
        for p in problems:
            print("collect: refused: " + p, file=sys.stderr)
        return 1 if problems else 0
    if problems:
        for p in problems[:30]:
            print("collect: FAIL: " + p, file=sys.stderr)
        return 1
    miss = [r for r in rows if r["status"] != "pass"]
    with open(os.path.join(rec, "results.tsv"), "w") as f:
        f.write("stem\tmeasurement\tn\tmean\tstddev\tmin\tmax\tyield\tci_low\tci_high\tcpk\tsample_size\tstatus\tnegative_control"
                "\tstd_global_only\tstd_mismatch_only\tspread_from\n")
        for r in rows:
            ctl = (r["std_global_only"], r["std_mismatch_only"], r["spread_from"])
            f.write("\t".join(str(x) for x in (r["stem"], r["name"], r["n"], r["mean"], r["std"],
                    r["limits"].get("min", ""), r["limits"].get("max", ""), r["yield"], r["ci"][0],
                    r["ci"][1], r["cpk"], r["size"], r["status"], r["control"] or "")) + "\t"
                    + "\t".join("" if x is None else str(x) for x in ctl) + "\n")
    md = ["| Request | Measurement | n | mean | stddev | limits | yield (95 % CI) | Cpk | sample size | target 0.98 | negative control |"
          " stddev, global switch only | stddev, mismatch switch only | spread from |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lim = ", ".join(f"{k} {r['limits'][k]:g}" for k in ("min", "max") if k in r["limits"])
        cpk = "n/a" if r["cpk"] is None else f"{r['cpk']:.2f}"
        md.append(f"| `{r['stem']}` | {r['name']} | {r['n']} | {r['mean']:.5g} | {r['std']:.3g} | {lim} | "
                  f"{r['yield']:.3f} ({r['ci'][0]:.3f}..{r['ci'][1]:.3f}) | {cpk} | {r['size']} | "
                  f"{r['status']} | {r['control'] or '-'} | {sig(r['std_global_only'])} | "
                  f"{sig(r['std_mismatch_only'])} | {r['spread_from'] or '-'} |")
    open(os.path.join(rec, "table.md"), "w").write("\n".join(md) + "\n")
    print(f"collect: {len(reqs)} requests, {len(rows)} measurement rows; {len(miss)} miss their target yield")
    with_ctl = [r for r in rows if r["spread_from"]]
    print(f"collect: switch controls explain {len(with_ctl)} rows: "
          f"{sum(r['spread_from'] == 'global' for r in with_ctl)} by the global switch, "
          f"{sum(r['spread_from'] == 'mismatch' for r in with_ctl)} by the mismatch switch")
    for r in miss:
        print(f"collect: row misses target: {r['stem']} {r['name']} yield {r['yield']:.3f}")
    # A known-bad campaign is graded like a nominal one: a row missing its limit is 3 in both.
    # run.sh reads that, and only that, as the control failing as it must.
    return 3 if miss else 0


if __name__ == "__main__":
    sys.exit(main())
