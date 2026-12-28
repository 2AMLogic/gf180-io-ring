#!/usr/bin/env python3
"""Negative tests for the citation join in build.py -- no test framework needed.

    python3 -I sim/characterization/selftest.py

Four citation-join assertions, the first three pointing build.py at a sandboxed copy
of the repository (every top-level entry symlinked through except manifests/, which is
a real directory holding a copy of the manifest that may be mutated):

  1. the committed manifest still builds (rc=0) -- guards against the refusal
     becoming over-eager on the benign unmatched population (the six
     yield/xfer_*_<T>.json files carry hyst_* measurements cited through their
     .hyst-control.json companions), and against it breaking any of the
     declared (exact or ALIAS) placements;
  2. a multi-base mis-citation (the pad-clamp envelope re-pointed at the rail
     row) is refused with a non-zero exit naming the orphan row, the unplaced
     measurements and both remedies;
  3. the single-base shape (the rail envelope, whose one limited measurement
     makes the pile-on look unambiguous, re-pointed at the pad row) is refused
     the same way;
  4. sim/gpio-corners/collect.py is loaded exactly once per invocation (issue
     #172): build.py's main() is run in-process under --check with load_collect
     counted. Before main() handed the module it had loaded to build(), build()
     loaded it a second time -- executing collect.py again, whose top-level
     sys.path.insert then prepended sim/ twice -- so this assertion fails on the
     unfixed builder.

Then the post-layout column and the item-8 envelope, run in-process against the real
repository with build.py's read_json passing each file through a mutation first, so
nothing on disk is touched (issue #21):

  5. an archived grid used only as a test fixture gives the 19 GPIO rows a post-layout
     value and leaves the two rail-clamp rows outside the extracted cell without one;
     removing its citations leaves the post-layout column empty. The current routed-metal
     record is named as a related record and no longer as an open finding;
  6. a delta row failing on the extracted leg fails that row and the envelope, which
     names the row; an errored delta row does the same;
  7. a row with neither corner nor post-layout evidence makes the envelope `fail`
     instead of skipping the row;
  8. a request that no longer re-hashes to the digest its `klt pex` report records is
     refused, so a limit can never be read from a file the report does not vouch for;
  9. an item-7 citation whose rows none of its delta rows reach is refused, naming
     the orphan row;
  10. --check exits 1 when the manifest does not pin the regenerated envelope.

Before the single-orphan-row pairing rung was removed, both mis-citations built
at exit 0 and rendered one clamp's number against the other clamp's limit, so
assertions 2 and 3 fail on the unfixed builder -- that is the point of the test.

After the citation cases it runs every test listed in `SUITES` with the current
interpreter and propagates the first failure, so `pnpm test` and the CI step
that runs this file also guard the other benches (each suite's own docstring
says what it pins).

Writes nothing into the repository: outputs go to a temp directory, and the
sandbox it reads from is a symlink farm under one.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
BUILD = os.path.join(HERE, "build.py")
MANIFEST = "manifests/gf180-io-ring.json"

#: (item, citation-file suffix) for the two ESD envelopes the mis-citations re-point
ESD_PAD = ("5", "klt/esd_pad.json")
ESD_RAIL = ("5", "klt/esd_rail.json")

#: The pad-clamp `klt pex` report and the request it pins, for the post-layout cases
PEX_FIXTURE = "sim/gpio-pex/records/20261223T142540Z"
PEX_PAD = f"{PEX_FIXTURE}/pex/esd_pad.json"
REQ_PAD = f"{PEX_FIXTURE}/requests/esd_pad.json"

#: Every other bench's test, run in its own interpreter after the cases below.
#: CI runs this file only.
SUITES = (
    "sim/gpio-corners/selftest.py",
    "sim/gpio-pex/selftest.py",
    "sim/gpio-bi_t/selftest.py",
    "sim/mc/selftest.py",
    "sim/pad-clamp-routed/selftest.py",
    "sim/rail-clamp-routed/selftest.py",
    "sim/esd_clamp/test_derive.py",
    "layout/selftest.py",
    "spec/check_klt_coverage.py",
)


def sandbox(tmp):
    """A repo-root lookalike: everything symlinked through except manifests/."""
    root = tempfile.mkdtemp(prefix="char-selftest-", dir=tmp)
    for entry in os.listdir(REPO):
        if entry == "manifests":
            continue
        os.symlink(os.path.join(REPO, entry), os.path.join(root, entry))
    os.mkdir(os.path.join(root, "manifests"))
    with open(os.path.join(REPO, MANIFEST), encoding="utf-8") as f:
        man = json.load(f)
    write_manifest(root, man)
    return root, man


def run_build(root, tmp):
    out = tempfile.mkdtemp(prefix="char-selftest-out-", dir=tmp)
    return subprocess.run(
        [sys.executable, "-I", BUILD, root, "--out", out,
         "--envelope", os.path.join(out, "item8.json")],
        capture_output=True, text=True, check=False)


def repoint(man, item, suffix, rows):
    for cit in man["evidence"][item]:
        if cit["file"].endswith(suffix):
            cit["rows"] = rows
            return
    raise AssertionError(f"no item-{item} citation ends with {suffix}")


def drop(man, item, suffix):
    cits = man["evidence"][item]
    man["evidence"][item] = [c for c in cits if not c["file"].endswith(suffix)]
    if len(man["evidence"][item]) == len(cits):
        raise AssertionError(f"no item-{item} citation ends with {suffix}")


def write_manifest(root, man):
    path = os.path.join(root, MANIFEST)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(man, f, indent=2)
        f.write("\n")


def load_build():
    spec = importlib.util.spec_from_file_location("characterization_build", BUILD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def count_load_collect():
    """Run build.py's main() in-process under --check with load_collect counted.

    --check builds into a temporary directory only, so nothing is written into
    the repository. Returns (number of load_collect calls, exit status).
    """
    mod = load_build()
    calls = []
    real = mod.load_collect

    def counting(repo):
        calls.append(repo)
        return real(repo)

    mod.load_collect = counting
    rc = run_check(mod)
    return len(calls), rc


def run_check(mod):
    """build.py's main() in-process under --check, against the real repository."""
    argv, sys.argv = sys.argv, ["build.py", REPO, "--check"]
    err, sys.stderr = sys.stderr, open(os.devnull, "w")
    try:
        try:
            rc = mod.main()
        except SystemExit as e:
            rc = e.code
    finally:
        sys.argv, sys.stderr = argv, err
    return rc


def expect_refuse(label, proc, orphan_row, unplaced):
    problems = []
    if proc.returncode == 0:
        problems.append("exit 0 -- the mis-citation was absorbed, not refused")
    for needle in [orphan_row] + unplaced + ["ALIAS", MANIFEST]:
        if needle not in (proc.stderr + proc.stdout):
            problems.append(f"message does not name {needle!r}")
    if problems:
        print(f"FAIL [{label}]: " + "; ".join(problems))
        print(f"---- output ----\n{proc.stdout}{proc.stderr}")
        return False
    print(f"ok [{label}]: refused with rc={proc.returncode}")
    return True


# --------------------------------------------------------------------------- item 8


def build_with(mod, edits):
    """(report, envelope) as build.py derives them when `edits` gets at each file first.

    `edits` maps a repo-relative path to a function given the parsed file and
    returning what the builder should see. The file on disk is never touched.
    """
    real = mod.read_json

    def patched(repo, relpath):
        obj = real(repo, relpath)
        return edits[relpath](obj) if relpath in edits else obj

    mod.read_json = patched
    try:
        report = mod.build(REPO, mod.load_collect(REPO))
        derive = getattr(mod, "derive_envelope", None)
        return report, derive(report) if derive else None
    finally:
        mod.read_json = real


def build_pex_fixture(mod, edits):
    """Exercise the archived grid in memory, including when the live grid is uncited.

    The fixture tests the characterization join, not freshness of the current layout;
    gpio-pex/selftest.py checks that the real citation rejects a stale stream.
    """
    grid_path = os.path.join(REPO, "sim/gpio-pex/grid.py")
    spec = importlib.util.spec_from_file_location("pex_fixture_grid", grid_path)
    grid = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(grid)
    edits = dict(edits)
    mutate_manifest = edits.get(MANIFEST, lambda man: man)

    def fixture(man):
        citations = []
        for stem, rows in grid.COVERS.items():
            path = f"{PEX_FIXTURE}/pex/{stem}.json"
            with open(os.path.join(REPO, path)) as f:
                digest = json.load(f)["provenance"]["input"]["content_hash"]
            citations.append({"file": path, "content_hash": digest, "rows": rows})
        man["evidence"]["7"] = citations
        return mutate_manifest(man)

    edits[MANIFEST] = fixture
    return build_with(mod, edits)


def expect_build_refusal(label, action, *needles):
    try:
        action()
    except SystemExit as e:
        text = str(e.code)
        missing = [n for n in needles if n not in text]
        if missing:
            print(f"FAIL [{label}]: refusal does not name {missing}: {text}")
            return False
        print(f"ok [{label}]: refused, naming {', '.join(repr(n) for n in needles)}")
        return True
    print(f"FAIL [{label}]: built at exit 0 -- the defect was absorbed, not refused")
    return False


def row_of(report, rid):
    for r in report["rows"]:
        if r["row"] == rid:
            return r
    raise AssertionError(f"{rid} is not a row of the report")


def leg_status(status):
    """Mark one delta row of the pad-clamp report `status` on the extracted leg."""
    return lambda env: dict(env, delta=[dict(env["delta"][0], status=status,
                                             extracted_status=status)] + env["delta"][1:])


def drop_citations(*suffixes):
    def edit(man):
        for item, suffix in zip(("7", "5"), suffixes):
            drop(man, item, suffix)
        return man
    return edit


def envelope_cases(mod):
    def without_grid(man):
        man["evidence"]["7"] = []
        return man

    report, env = build_pex_fixture(mod, {MANIFEST: without_grid})
    if any(row["post_layout"] is not None for row in report["rows"]) or env["status"] != "pass":
        print("FAIL [uncited grid]: the empty post-layout column must carry no values; "
              "the passing corner evidence still covers all rows")
        return False
    print("ok [uncited grid]: no post-layout values when item 7 is uncited")

    report, env = build_pex_fixture(mod, {})
    cited = [r for r in report["rows"] if r["post_layout"] is not None]
    without = [r["row"] for r in report["rows"] if r["post_layout"] is None]
    problems = []
    if len(cited) != 19 or without != ["esd_rail_clamp", "esd_core_rail_clamp"]:
        problems.append(f"{len(cited)} rows carry a post-layout cell and {without} do not; "
                        "expected 19 and the two clamps outside the extracted cell")
    for r in cited:
        cell = r["post_layout"]
        if not isinstance(cell, dict) or not isinstance(cell.get("worst_value"), float) \
                or cell["status"] != "pass":
            problems.append(f"{r['row']}: post-layout cell carries no passing value "
                            f"({cell if not isinstance(cell, dict) else cell.get('status')})")
            break
    if env is None:
        problems.append("the builder derives no item-8 envelope")
    if not problems:
        pad = row_of(report, "esd_pad_clamp")
        if pad["post_layout"]["sources"] != [PEX_PAD] or pad["post_layout"]["requests"] != [REQ_PAD]:
            problems.append("the pad-clamp post-layout cell does not name the cited report and "
                            f"the request it pins: {pad['post_layout']['sources']} "
                            f"{pad['post_layout']['requests']}")
        if env["kind"] != "generic" or env["t1_item"] != 8 or env["status"] != "pass":
            problems.append(f"the envelope is not a passing item-8 generic envelope: "
                            f"{env['kind']} {env['t1_item']} {env['status']}")
        findings = env["derivation"]["related_records"]
        if [f["row"] for f in findings] != ["esd_pad_clamp"] or findings[0]["issue"] != 275 \
                or findings[0]["points_over"] != 0 or findings[0]["status"] != "pass":
            problems.append(f"the envelope's related records are {findings}, expected the "
                            "pad-clamp routed-metal record tracked in #275, within budget")
    if problems:
        print("FAIL [post-layout column]: " + "; ".join(problems))
        return False
    print(f"ok [post-layout column]: 19 rows carry a value, {without} do not; envelope pass "
          f"({env['summary']})")

    md = mod.render_md(report, mod.load_collect(REPO).fmt)
    if "## Related records the cited evidence does not show" not in md \
            or "#275" in md or "open finding" in md:
        print("FAIL [related record within budget]: the report must still name the record but not "
              "call it an open finding")
        return False
    print("ok [related record within budget]: named as a related record, not an open finding")

    routed = report["related_records"][0]["source"]

    def over_budget(env):
        """The same record with every drop outside the budget, as a run on a smaller
        diode would write it."""
        return dict(env, status="fail", measurements=[
            dict(m, status="fail", worst_case=dict(m["worst_case"], value=3.4))
            for m in env["measurements"]], corners=[
            dict(c, measurements=[dict(m, value=3.4) for m in c["measurements"]])
            for c in env["corners"]])
    report, env = build_pex_fixture(mod, {routed: over_budget})
    md = mod.render_md(report, mod.load_collect(REPO).fmt)
    rec = env["derivation"]["related_records"][0]
    if rec["points_over"] != rec["points"] or not rec["points"] or env["status"] != "pass" \
            or "## Open findings the cited evidence does not show" not in md \
            or "#275" not in md or "open finding" not in md:
        print(f"FAIL [related record over budget]: {rec['points_over']} of {rec['points']} points "
              f"over, envelope {env['status']}; the report must name the record as an open finding")
        return False
    print("ok [related record over budget]: named as an open finding")

    for label, status in (("post-layout fail", "fail"), ("post-layout error", "error")):
        report, env = build_pex_fixture(mod, {PEX_PAD: leg_status(status)})
        cell = row_of(report, "esd_pad_clamp")
        if (cell["post_layout"]["status"], cell["status"]) != (status, status) \
                or env["status"] != "fail" \
                or env["derivation"]["failing_rows"] != ["esd_pad_clamp"]:
            print(f"FAIL [{label}]: a delta row `{status}` on the extracted leg gives row status "
                  f"{cell['status']}, envelope {env['status']}, failing rows "
                  f"{env['derivation']['failing_rows']}")
            return False
        print(f"ok [{label}]: the row and the envelope fail, and the envelope names the row")

    report, env = build_pex_fixture(mod, {MANIFEST: drop_citations("pex/esd_pad.json", "klt/esd_pad.json")})
    cell = row_of(report, "esd_pad_clamp")
    if cell["status"] != "no_evidence" or env["status"] != "fail" \
            or env["derivation"]["unevidenced_rows"] != ["esd_pad_clamp"]:
        print(f"FAIL [row without evidence]: row status {cell['status']}, envelope "
              f"{env['status']}, unevidenced {env['derivation']['unevidenced_rows']}")
        return False
    print("ok [row without evidence]: the envelope fails and names the unevidenced row")

    real_hash = mod.sha256_file
    mod.sha256_file = lambda path: "0" * 64 if path.endswith(REQ_PAD) else real_hash(path)
    ok = expect_build_refusal("request digest", lambda: build_pex_fixture(mod, {}),
                              REQ_PAD, "sha256:" + "0" * 64)
    mod.sha256_file = real_hash
    if not ok:
        return False

    def repoint_pad(man):
        repoint(man, "7", "pex/esd_pad.json", rows=["esd_rail_clamp"])
        return man
    return expect_build_refusal("post-layout orphan citation",
                                lambda: build_pex_fixture(mod, {MANIFEST: repoint_pad}),
                                "esd_rail_clamp", "esd_pad_up", "esd_pad_dn", "ALIAS", MANIFEST)


def pin_case(mod):
    """--check fails when the manifest does not pin the regenerated envelope."""
    real = mod.read_json

    def stale(man):
        man["evidence"]["8"] = {"file": mod.ENVELOPE, "content_hash": "sha256:" + "f" * 64}
        return man
    mod.read_json = lambda repo, relpath: stale(real(repo, relpath)) if relpath == MANIFEST \
        else real(repo, relpath)
    rc = run_check(mod)
    mod.read_json = real
    if rc != 1:
        print(f"FAIL [envelope pin]: --check exited {rc!r} against a manifest whose item-8 pin "
              "is not the regenerated envelope's content hash; expected 1")
        return False
    print("ok [envelope pin]: --check exits 1 on a stale item-8 pin")
    return True


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root, _ = sandbox(tmp)
        proc = run_build(root, tmp)
        if proc.returncode != 0:
            print(f"FAIL [unmutated]: rc={proc.returncode} -- the committed manifest "
                  f"must still build\n{proc.stdout}{proc.stderr}")
            return 1
        print("ok [unmutated]: committed manifest builds, rc=0")

        root, man = sandbox(tmp)
        drop(man, *ESD_RAIL)
        repoint(man, *ESD_PAD, rows=["esd_rail_clamp"])
        write_manifest(root, man)
        if not expect_refuse("multi-base", run_build(root, tmp), "esd_rail_clamp",
                             ["esd_pad_up", "esd_pad_dn"]):
            return 1

        root, man = sandbox(tmp)
        drop(man, *ESD_PAD)
        repoint(man, *ESD_RAIL, rows=["esd_pad_clamp"])
        write_manifest(root, man)
        if not expect_refuse("single-base", run_build(root, tmp), "esd_pad_clamp",
                             ["esd_rail"]):
            return 1

    calls, rc = count_load_collect()
    if calls != 1 or rc != 0:
        print(f"FAIL [single-load]: load_collect ran {calls} time(s), rc={rc} -- "
              f"main() must load sim/gpio-corners/collect.py exactly once")
        return 1
    print("ok [single-load]: one load_collect call per invocation, rc=0")

    mod = load_build()
    if not envelope_cases(mod):
        return 1
    if not pin_case(mod):
        return 1

    for suite in SUITES:
        print(f"== {suite}", flush=True)
        rc = subprocess.run([sys.executable, "-I", os.path.join(REPO, suite)],
                            check=False).returncode
        if rc != 0:
            print(f"FAIL [{suite}]: rc={rc}")
            return 1

    print(f"selftest: all citation-join, single-load, post-layout and envelope cases pass, "
          f"plus the {len(SUITES)} chained suites")
    return 0


if __name__ == "__main__":
    sys.exit(main())
