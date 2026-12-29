#!/usr/bin/env python3
"""No-simulation self-test for gen_requests.py -- no test framework needed.

    python3 -I sim/gpio-pex/selftest.py

Generator cases against a temporary fixture model directory (a design.ngspice with
one .param card) and the real design/ cells -- no PDK, no ngspice, nothing
written into the repository:

  1. grid generation exits 0 and emits 19 requests, probe generation 15 (7
     decks x 2 supply modes + esd_pad, plus 2 pull decks x 2 modes nominal in
     grid only); the printed names match the .sp and .json stems exactly,
     include esd_pad, and the two dvdd_pad rail decks leave neither file;
  2. a copy of a rail deck under an unfamiliar request stem -- header comment
     mentioning design/gpio.spice kept, active .include dvdd_pad.spice kept --
     is selected against: omitted from stdout, both files removed. Selection
     reads the deck's include card, not its name;
  3. a GPIO deck with every Xdut line removed still fails generation, exiting
     non-zero with the pin-rewrite diagnostic;
  4. a GPIO deck with one Xdut line a node short fails the same way;
  5. the generated gpio.spice declares `.subckt gpio` in the extracted order, has no wrapper
     (one subcircuit, no Xcore), and matches design/gpio.spice line for line after the header;
  6. the header rewrite leaves every byte outside the header untouched -- a blank line after it
     survives and CRLF line endings are kept;
  7. a `+` continuation line after the `.subckt gpio` card is refused, not silently half-rewritten;
  8. the one request-to-row definition (grid.py, read by collect.py and cite.py) is the grid the
     generator wrote: its requests are the printed names, every measurement it tabulates under a
     request is one that request declares, every limited measurement a request declares is
     tabulated, every row it cites is an item-5 spec row, and its citations, in order and row
     for row, are those the manifest commits for item 7;
  9. a limited supply point requires a tabulated row even when another point of the same
     measurement base is report-only, in either order.

Standalone citation from an unrelated working directory reproduces the committed manifest
when item 7 is cited. When it is uncited after a layout change, the historical grid must be
refused on the new stream. An isolated synthetic fixture then exercises the successful citation.
Appending a newline to a saved netlist must make citation refuse the file and preserve the manifest.

Then run.sh --resume against a fake klt client in a scratch tree (a fake PDK store and fake
ngspice, date and klt on PATH; still no simulation): a cold start whose every launch is refused
exits 1 and keeps each refusal; a resume re-submits only the requests without a complete report
and archives each one's earlier attempt under superseded/; a report that ran to the end on both
legs is complete whether it reads pass or fail, while an errored row, a leg without a fleet job,
another PDK variant or no row is re-run; a complete record is left byte-identical with no call.

Cases 2-4 drive the production generator unmodified out of a symlink farm
whose gpio-corners/gen_requests.py is a test double: it runs the real corner
generator, then adds or breaks one deck. The production selection and rewrite
path is what executes.
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.dirname(HERE)
REPO = os.path.dirname(SIM)
PEX = os.path.join(HERE, "gen_requests.py")
DESIGN = os.path.join(REPO, "design")

# The test double the farm installs as gpio-corners/gen_requests.py. It finds
# the real generator through the farm's gpio-pex symlink, runs it with the
# arguments given, then applies the fixture named in PEX_SELFTEST_FIXTURE.
DOUBLE = '''#!/usr/bin/env python3
import os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REAL = os.path.join(os.path.dirname(os.path.realpath(os.path.join(HERE, "..", "gpio-pex"))),
                    "gpio-corners", "gen_requests.py")
r = subprocess.run([sys.executable, "-I", REAL] + sys.argv[1:], capture_output=True, text=True)
sys.stderr.write(r.stderr)
if r.returncode:
    sys.exit(r.returncode)
out = sys.argv[1]
fixture = os.environ.get("PEX_SELFTEST_FIXTURE", "")
if fixture == "clone":
    for ext in (".sp", ".json"):
        shutil.copy(os.path.join(out, "esd_rail_release" + ext),
                    os.path.join(out, "esd_rail_clone" + ext))
    print(r.stdout + "esd_rail_clone")
elif fixture in ("no-xdut", "short-xdut"):
    path = os.path.join(out, "vol_5v.sp")
    lines = open(path).read().splitlines(True)
    if fixture == "no-xdut":
        lines = [l for l in lines if not l.startswith("Xdut")]
    else:
        for i, l in enumerate(lines):
            if l.startswith("Xdut"):
                t = l.split()
                lines[i] = " ".join([t[0]] + t[1:-2] + [t[-1]]) + "\\n"
                break
    open(path, "w").write("".join(lines))
    print(r.stdout)
else:
    sys.stderr.write("pex selftest double: PEX_SELFTEST_FIXTURE not set\\n")
    sys.exit(2)
'''


def farm(tmp):
    """A lookalike sim/ tree: production gpio-pex symlinked through, a
    gpio-corners whose generator is the double above wrapping the real one."""
    root = tempfile.mkdtemp(prefix="pex-selftest-farm-", dir=tmp)
    os.makedirs(os.path.join(root, "sim", "gpio-corners"))
    os.symlink(os.path.join(SIM, "gpio-pex"), os.path.join(root, "sim", "gpio-pex"))
    with open(os.path.join(root, "sim", "gpio-corners", "gen_requests.py"), "w") as f:
        f.write(DOUBLE)
    return os.path.join(root, "sim", "gpio-pex", "gen_requests.py")


def run_gen(script, model, args=(), fixture=None):
    out = tempfile.mkdtemp(prefix="pex-selftest-out-", dir=TMP)
    env = dict(os.environ)
    if fixture:
        env["PEX_SELFTEST_FIXTURE"] = fixture
    return out, subprocess.run([sys.executable, "-I", script, out, model, DESIGN] + list(args),
                               capture_output=True, text=True, env=env)


def fail(label, *problems):
    print(f"FAIL [{label}]: " + "; ".join(problems))
    return False


def ok(label, note):
    print(f"ok [{label}]: {note}")
    return True


def case_generation(label, proc, out, want):
    names = proc.stdout.split()
    sp = {f[:-3] for f in os.listdir(out) if f.endswith(".sp")}
    js = {f[:-5] for f in os.listdir(out) if f.endswith(".json")}
    problems = []
    if proc.returncode != 0:
        problems.append(f"rc={proc.returncode}, stderr: {proc.stderr.strip()}")
    if len(names) != want:
        problems.append(f"{len(names)} requests, expected {want}")
    if proc.returncode == 0:
        if set(names) != sp:
            problems.append(f".sp stems != printed names: {sorted(sp ^ set(names))}")
        if set(names) != js:
            problems.append(f".json stems != printed names: {sorted(js ^ set(names))}")
        for stem in ("esd_rail", "esd_rail_release"):
            if stem in names or os.path.exists(os.path.join(out, stem + ".sp")) \
                    or os.path.exists(os.path.join(out, stem + ".json")):
                problems.append(f"{stem} survived")
        if "esd_pad" not in names:
            problems.append("esd_pad missing")
    if problems:
        return fail(label, *problems)
    if proc.returncode != 0:
        return fail(label, f"rc={proc.returncode}, stderr: {proc.stderr.strip()}")
    return ok(label, f"rc=0, {want} requests, names match files, rail decks absent")


def case_refused(label, proc, needle):
    if proc.returncode == 0:
        return fail(label, "exit 0 -- the malformed GPIO deck was absorbed, not refused")
    if needle not in proc.stderr:
        return fail(label, f"stderr does not name the diagnostic {needle!r}: {proc.stderr.strip()}")
    return ok(label, f"refused with rc={proc.returncode}")


def case_header(out):
    gen = open(os.path.join(out, "gpio.spice")).read().splitlines()
    src = open(os.path.join(DESIGN, "gpio.spice")).read().splitlines()
    want = ".subckt gpio A DVDD DVSS IE OE PAD PD PU VDD Y VSS"
    hdr = [i for i, l in enumerate(gen) if l.lower().startswith(".subckt")]
    problems = []
    if [gen[i] for i in hdr] != [want]:
        problems.append(f"subckt declarations {[gen[i] for i in hdr]}, expected [{want!r}]")
    if any(l.startswith("Xcore") for l in gen):
        problems.append("wrapper instance Xcore present")
    if len(gen) != len(src) or any(a != b for j, (a, b) in enumerate(zip(gen, src)) if j not in hdr):
        problems.append("body differs from design/gpio.spice")
    if problems:
        return fail("header", *problems)
    return ok("header", "extracted-order declaration, no wrapper, body identical to the design")


def load(name, path):
    """A gpio-pex script imported by path, as `python3 -I` runs it: no package around it."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def measurement_gaps(measurements, tabulated, name_pattern):
    """Return tabulated bases missing from the request and limited bases missing from the table."""
    declared = set()
    limited = set()
    for measurement in measurements:
        base = name_pattern.match(measurement["name"])["base"]
        declared.add(base)
        if measurement.get("limits"):
            limited.add(base)
    return tabulated - declared, limited - tabulated


def case_mapping(out, names, name_pattern, manifest=os.path.join(REPO, "manifests", "gf180-io-ring.json")):
    """grid.py -- the one request-to-row definition collect.py tabulates and cite.py cites -- is the
    grid the generator wrote, request for request and measurement for measurement."""
    grid = load("pex_grid", os.path.join(HERE, "grid.py"))
    item5 = load("gpio_corners_cite", os.path.join(SIM, "gpio-corners", "cite.py"))
    problems = []
    if sorted(grid.REQUESTS) != sorted(names):
        drift = sorted(set(grid.REQUESTS) ^ set(names))
        problems.append(f"its requests and the generator's differ by {drift}")
    for stem, (_, rows) in grid.REQUESTS.items():
        try:
            with open(os.path.join(out, stem + ".json")) as f:
                measurements = json.load(f)["measurements"]
            undeclared, untabulated = measurement_gaps(measurements, {base for _, base in rows}, name_pattern)
        except (OSError, ValueError, KeyError, TypeError) as e:
            problems.append(f"{stem}: request unreadable: {e}")
            continue
        if undeclared:
            problems.append(f"{stem}: tabulates {sorted(undeclared)}, which the request does not declare")
        if untabulated:
            problems.append(f"{stem}: declares {sorted(untabulated)} with a limit, which no row "
                            "of the record would explain")
    cited = {r for rows in grid.COVERS.values() for r in rows}
    item5_rows = {r for rows in item5.COVERS.values() for r in rows}
    if cited - item5_rows:
        problems.append(f"it cites {sorted(cited - item5_rows)}, which are not item-5 spec rows")
    with open(manifest) as f:
        committed = [(os.path.basename(c["file"])[:-5], c["rows"])
                     for c in json.load(f).get("evidence", {}).get("7") or []]
    if committed != list(grid.COVERS.items()):
        problems.append("its citations, in order and row for row, are not the item-7 citations committed in "
                        "manifests/gf180-io-ring.json (re-cite the grid record)")
    if problems:
        return fail("mapping", *problems)
    return ok("mapping", f"{len(grid.REQUESTS)} requests, {len(grid.MEMBERS)} tabulated measurements and "
              f"{len(cited)} mapped item-5 spec rows match the generated grid; committed item-7 citations match")


def case_uncited(tmp, out, names, name_pattern):
    """A manifest that lost every item-7 citation is a failure, not a skipped comparison."""
    with open(os.path.join(REPO, "manifests", "gf180-io-ring.json")) as f:
        data = json.load(f)
    data["evidence"]["7"] = []
    manifest = os.path.join(tmp, "uncited.json")
    with open(manifest, "w") as f:
        json.dump(data, f)
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        passed = case_mapping(out, names, name_pattern, manifest)
    if passed or "item-7 citations committed" not in captured.getvalue():
        return fail("uncited", "the mapping check accepted a manifest with no item-7 citation")
    return ok("uncited", "a manifest with no item-7 citation fails the mapping check")


def case_mixed_limits(name_pattern):
    limited = {"name": "extra_d0v0", "limits": {"max": 1}}
    report_only = {"name": "extra_d0v1"}
    for points in ([limited, report_only], [report_only, limited]):
        _, untabulated = measurement_gaps(points, set(), name_pattern)
        if untabulated != {"extra"}:
            return fail("mixed-limits", f"expected an untabulated 'extra' base for {points}, got {untabulated}")
    return ok("mixed-limits", "the untabulated limited base is detected in both supply-point orders")


def case_citation(tmp):
    repo = Path(REPO)
    root = Path(tmp) / "citation"
    manifest = root / "manifests/gf180-io-ring.json"
    manifest.parent.mkdir(parents=True)
    original = (repo / "manifests/gf180-io-ring.json").read_bytes()
    data = json.loads(original)
    live = data["evidence"].get("7") or []
    grid = load("pex_citation_grid", os.path.join(HERE, "grid.py"))
    record_path = (Path(live[0]["file"]).parent.parent if live
                   else Path("sim/gpio-pex/records/20261223T142540Z"))
    data["evidence"]["7"] = []
    uncited = (json.dumps(data, indent=2) + "\n").encode()
    manifest.write_bytes(uncited)
    record = root / record_path
    source = repo / record_path
    record.mkdir(parents=True)
    (root / "layout").symlink_to(repo / "layout")
    (root / "sim/pdk.json").symlink_to(repo / "sim/pdk.json")
    (record / "requests.list").symlink_to(source / "requests.list")
    shutil.copytree(source / "requests", record / "requests")
    shutil.copytree(source / "pex", record / "pex")

    command = [sys.executable, "-I", Path(HERE) / "cite.py", record, manifest]
    if not live:
        # A historical report must be refused when the current stream has a different hash.
        # Keep actual evidence immutable: only the temporary report copies below are changed.
        first = record / "pex" / (next(iter(grid.COVERS)) + ".json")
        historical = json.loads(first.read_text())["provenance"]["input"]["content_hash"]
        layout_hash = data["evidence"]["2"]["content_hash"]
        if historical != layout_hash:
            proc = subprocess.run(command, cwd=tmp, capture_output=True, text=True)
            if proc.returncode != 1 or "is not the sha256 of layout/gf180_io_ring.gds" not in proc.stderr:
                return fail("citation", f"expected historical layout refusal, rc={proc.returncode}: {proc.stderr}")
            if manifest.read_bytes() != uncited:
                return fail("citation", "stale grid changed the manifest")
            ok("stale citation", "the historical grid is refused on the resized stream")

        # Synthetic positive fixture: exercise the citation logic on the archived reports
        # with matching stream pins in temporary files. These are never citable evidence.
        expected = []
        for stem, rows in grid.COVERS.items():
            report = record / "pex" / (stem + ".json")
            envelope = json.loads(report.read_text())
            envelope["provenance"]["input"]["content_hash"] = layout_hash
            report.write_text(json.dumps(envelope))
            expected.append({"file": str(report.relative_to(root)),
                             "content_hash": layout_hash, "rows": rows})
        data["evidence"]["7"] = expected
        original = (json.dumps(data, indent=2) + "\n").encode()

    proc = subprocess.run(command, cwd=tmp, capture_output=True, text=True)
    if proc.returncode:
        return fail("citation", f"grid refused: {proc.stderr}")
    if manifest.read_bytes() != original:
        return fail("citation", "grid did not reproduce the expected manifest")

    netlist = record / "requests" / (next(iter(grid.COVERS)) + ".sp")
    with netlist.open("ab") as f:
        f.write(b"\n")
    manifest.write_bytes(uncited)
    proc = subprocess.run(command, cwd=tmp, capture_output=True, text=True)
    diagnostic = f"{netlist.relative_to(root)} re-hashes to a digest"
    if proc.returncode != 1 or diagnostic not in proc.stderr:
        return fail("citation", f"expected a digest refusal for {netlist.name}, rc={proc.returncode}: {proc.stderr}")
    if manifest.read_bytes() != uncited:
        return fail("citation", "refused grid changed the manifest")
    return ok("citation", "the fixture reproduces the expected manifest and a changed netlist is refused")


def case_bytes(tmp):
    """write_header_copy preserves bytes outside the header; refuses a continued header."""
    mod = load("pex_gen", PEX)
    with open(os.path.join(DESIGN, "gpio.spice"), "rb") as f:
        raw = f.read().replace(b"\r\n", b"\n")
    match = re.search(rb"^\.subckt[ \t]+gpio[ \t]+[^\r\n]+", raw, re.I | re.M)
    if not match:
        return fail("bytes", "missing .subckt gpio header in design/gpio.spice")
    head = match.group()
    before, after = raw[:match.start()], raw[match.end():]
    want_head = b".subckt gpio " + " ".join(mod.EXTRACTED_PINS).encode()
    problems = []
    variants = [
        ("blank-line", before, b"\n" + after),
        ("blank-and-comment", before, b"\n\n* pin note\n" + after),
        ("crlf", before.replace(b"\n", b"\r\n"), after.replace(b"\n", b"\r\n")),
    ]
    for name, prefix, suffix in variants:
        d = tempfile.mkdtemp(prefix="pex-selftest-bytes-", dir=tmp)
        o = tempfile.mkdtemp(prefix="pex-selftest-bytes-out-", dir=tmp)
        open(os.path.join(d, "gpio.spice"), "wb").write(prefix + head + suffix)
        mod.write_header_copy(o, d)
        got = open(os.path.join(o, "gpio.spice"), "rb").read()
        want = prefix + want_head + suffix
        if got != want:
            problems.append(f"{name}: bytes outside the header changed")
    if problems:
        return fail("bytes", *problems)
    ok("bytes", "blank line after the header and CRLF endings preserved")
    d = tempfile.mkdtemp(prefix="pex-selftest-cont-", dir=tmp)
    o = tempfile.mkdtemp(prefix="pex-selftest-cont-out-", dir=tmp)
    for name, gap in [("adjacent", b""), ("blank-line", b"\n"), ("comment", b"\n* pin continuation"),
                      ("blank-and-comment", b"\n\n* note\n  \n")]:
        open(os.path.join(d, "gpio.spice"), "wb").write(before + head + gap + b"\n+ EXTRA" + after)
        try:
            mod.write_header_copy(o, d)
        except SystemExit as e:
            if "continuation" not in str(e):
                return fail("continuation", f"{name}: wrong diagnostic: {e}")
            continue
        return fail("continuation", f"{name}: continued header accepted")
    return ok("continuation", "continued .subckt card refused (adjacent, across blank and comment lines)")


TMP = None


#: a fake `klt`: `pex ... <request>` answers with a canned report keyed by the request's stem and logs
#: the call. A `refuse` file beside it fails every launch with a `batch_no_capacity` envelope; a
#: `wrong-pdk` file writes the reports under another PDK variant. Every `*3v3` report reads `fail`.
#: With `--device-only-leg` every row also carries its third-leg values, unless a `third-refuse` file
#: makes that leg fail the way klt reports it: `device_only_status` `error`, no value, exit 0.
FAKE_KLT = r'''echo "pex $*" >> calls
if [ -f refuse ]; then
  echo '{"schema_version":1,"error":{"command":"pex","message":"batch_no_capacity"},"code":"batch_no_capacity"}'
  echo "the capacity refusal of $(basename "${!#}")" >&2
  exit 1
fi
STEM="$(basename "${!#}" .json)"
STATUS=pass; case "$STEM" in *3v3) STATUS=fail ;; esac
PDK=gf180mcuD; [ ! -f wrong-pdk ] || PDK=gf180mcuA
THIRD=""
case "$*" in *--device-only-leg*)
  if [ -f third-refuse ]; then
    THIRD=', "device_only_value": null, "device_only_status": "error"'
    echo "the third leg of $STEM never ran" >&2
  else
    THIRD=', "device_only_value": 1.05, "representation_delta_pct": 5.0, "parasitic_delta_pct": 4.7619,
            "device_only_status": "pass"'
  fi ;;
esac
cat <<REPORT
{"schema_version": 2, "status": "$STATUS",
 "delta": [{"spec_row": "x", "testbench": "$STEM", "measurement": "x", "corner_id": "typical/novdd/25C",
            "schematic_value": 1.0, "extracted_value": 1.1, "delta_pct": 10.0, "status": "$STATUS",
            "schematic_status": "pass", "extracted_status": "$STATUS"$THIRD}],
 "passed": 1, "failed": 0, "errored": 0, "unfinished": [], "backend_failure": null,
 "pin_count_mismatch": null, "pin_order_mismatch": null, "flat_dut_mismatch": null,
 "body_bias": {"status": "biased", "unbiased_device_count": 0, "unbiased_nets": []},
 "provenance": {"pdk": {"name": "$PDK"}},
 "testbenches": [{"sides": {"schematic": {"environment": {"remote": {"job_id": "job-s"}}},
                            "extracted": {"environment": {"remote": {"job_id": "job-e"}}}}}]}
REPORT
'''


def tree(record):
    """Every file of a record with its bytes, keyed by path relative to the record."""
    out = {}
    for d, _, files in os.walk(record):
        for f in files:
            out[os.path.relpath(os.path.join(d, f), record)] = open(os.path.join(d, f), "rb").read()
    return out


def check_resume(tmp):
    """run.sh --resume against the fake client: no fleet, no simulation.

    A cold start whose every launch is refused exits 1 and keeps its record, each refusal in its
    own stderr. A resume re-submits only the requests without a complete report and moves each
    one's earlier report and stderr under superseded/. A report that ran to the end on both legs
    is complete whether it reads pass or fail (a fail against the limits is a result); a report
    with an errored row, without a fleet job on either leg, under another PDK variant, or with no
    row at all is not. A record whose reports are all complete is left byte-identical, with no
    call to the client.
    """
    root = tempfile.mkdtemp(prefix="pex-selftest-resume-", dir=tmp)
    sim, bench = os.path.join(root, "sim"), os.path.join(root, "sim", "gpio-pex")
    os.makedirs(bench)
    for name in ("run.sh", "gen_requests.py"):
        os.symlink(os.path.join(HERE, name), os.path.join(bench, name))
    os.makedirs(os.path.join(sim, "gpio-corners"))
    os.symlink(os.path.join(SIM, "gpio-corners", "gen_requests.py"),
               os.path.join(sim, "gpio-corners", "gen_requests.py"))
    for name in ("check_env.sh", "pdk.json", "gpio_common.py"):
        os.symlink(os.path.join(SIM, name), os.path.join(sim, name))
    with open(os.path.join(sim, "toolchain.json"), "w") as f:
        json.dump({"open_pdks": "test", "ngspice_min_major": 42, "python_min": "3.9"}, f)
    for name in ("design", "spec"):
        os.symlink(os.path.join(REPO, name), os.path.join(root, name))
    os.makedirs(os.path.join(root, "layout"))
    with open(os.path.join(root, "layout", "gf180_io_ring.gds"), "w") as f:
        f.write("not a stream; the fake client never opens it\n")
    lib = os.path.join(root, "pdk", "volare", "gf180mcu", "versions", "test", "gf180mcuD", "libs.tech", "ngspice")
    os.makedirs(lib)
    for name in ("sm141064.ngspice", "design.ngspice"):
        with open(os.path.join(lib, name), "w") as f:
            f.write(".param fixture=0\n")
    scripts = (("ngspice", "echo ngspice-42\n"), ("date", 'echo "${STAMP:-20000101T000000Z}"\n'),
               ("klt", FAKE_KLT))
    for name, body in scripts:
        path = os.path.join(root, name)
        with open(path, "w") as f:
            f.write("#!/usr/bin/env bash\n" + body)
        os.chmod(path, 0o755)
    # check_env.sh reads the fake store through PDK_ROOT, relative to the scratch root it runs in
    env = dict(os.environ, PATH=f"{root}{os.pathsep}{os.environ['PATH']}", KLT_CLIENT="klt",
               TMPDIR=str(root), PDK_ROOT="pdk")
    records, calls = os.path.join(bench, "records"), os.path.join(root, "calls")

    def run(*args, status=0, stamp="20000101T000000Z"):
        proc = subprocess.run([os.path.join(bench, "run.sh"), *args], cwd=root, check=False, text=True,
                              capture_output=True, env=dict(env, STAMP=stamp))
        if proc.returncode != status:
            fail("resume", f"run.sh {' '.join(args)}: rc={proc.returncode}, expected {status}\n"
                 f"{proc.stdout}{proc.stderr}")
            return None
        return proc.stdout + proc.stderr

    def called():
        """The request file of every client call since the log was last cleared."""
        return [os.path.basename(line.split()[-1]) for line in open(calls).read().splitlines()] \
            if os.path.exists(calls) else []

    def clear_calls():
        if os.path.exists(calls):
            os.remove(calls)

    def refuse(name, text):
        with open(os.path.join(root, name), "w") as f:
            f.write(text)

    def unrefuse(name):
        os.remove(os.path.join(root, name))

    for args in (("--resume", "no-such-record"), ("--resume", "."), ("--bogus",), ("--probe", "extra")):
        if run(*args, status=2) is None:
            return False
    if os.path.exists(records) or called():
        return fail("resume", "a usage error wrote a record or called the client")

    refuse("refuse", "on\n")
    if run(status=1) is None:
        return False
    record = os.path.join(records, "20000101T000000Z")
    stems = open(os.path.join(record, "requests.list")).read().split()
    if len(stems) != 19 or sorted(called()) != sorted(s + ".json" for s in stems):
        return fail("resume", f"a refused cold start called the client for {len(called())} of {len(stems)} requests")
    for s in stems:
        if b"batch_no_capacity" not in open(os.path.join(record, "pex", s + ".json"), "rb").read():
            return fail("resume", f"{s}: a refused launch left no error envelope")
    print("ok [resume-refused]: 19 refused launches exit 1; the record keeps every refusal")

    unrefuse("refuse")
    n = len(called())
    if run("--resume", record) is None:
        return False
    archived = sorted(d.split(".")[0] for d in os.listdir(os.path.join(record, "superseded")))
    if len(called()) - n != 19 or archived != sorted(stems):
        return fail("resume", f"the resume made {len(called()) - n} call(s) and archived {len(archived)} request(s)")
    for d in os.listdir(os.path.join(record, "superseded")):
        stderr = open(os.path.join(record, "superseded", d, d.split(".")[0] + ".stderr")).read()
        if "capacity refusal" not in stderr or "batch_no_capacity" not in open(
                os.path.join(record, "superseded", d, d.split(".")[0] + ".json")).read():
            return fail("resume", f"superseded/{d} does not hold the earlier refusal")
    snapshot = tree(record)
    clear_calls()
    out = run("--resume", record, stamp="20000202T000000Z")
    if out is None or called():
        return fail("resume", "a complete record was re-submitted")
    if out.count("report complete; kept") != 19 or tree(record) != snapshot:
        return fail("resume", "a complete record was not left as it is")
    print("ok [resume-complete]: 19 re-submitted with their refusals archived, then all 19 kept, no call")

    first = stems[0]
    path = os.path.join(record, "pex", first + ".json")
    good = open(path).read()
    broken = {"errored row": ("errored-row", {"errored": 1}),
              "leg without a fleet job": ("no-job", {"testbenches": [{"sides": {
                  "schematic": {"environment": {"remote": {}}}, "extracted": {"environment": {"remote": {"job_id": "j"}}}}}]}),
              "another PDK variant": ("pdk", {"provenance": {"pdk": {"name": "gf180mcuA"}}}),
              "no delta row": ("no-rows", {"delta": []})}
    for label, (tag, patch) in broken.items():
        rep = json.loads(good)
        rep.update(patch)
        if tag == "errored-row":
            rep["delta"][0]["status"] = "error"
        with open(path, "w") as f:
            json.dump(rep, f)
        clear_calls()
        out = run("--resume", record)
        if out is None or called() != [first + ".json"]:
            return fail("resume", f"{label}: the client was called for {called()}, expected only {first}")
        if json.load(open(path)) != json.loads(good):
            return fail("resume", f"{label}: the re-run did not replace the report")
    print("ok [resume-incomplete]: an errored row, a leg without a fleet job, another PDK variant or no row is re-run")

    unrefuse("wrong-pdk") if os.path.exists(os.path.join(root, "wrong-pdk")) else None
    refuse("wrong-pdk", "on\n")
    if run(status=1, stamp="20000303T000000Z") is None:
        return False
    unrefuse("wrong-pdk")
    other = os.path.join(records, "20000303T000000Z")
    clear_calls()
    if run("--resume", other) is None or sorted(called()) != sorted(s + ".json" for s in stems):
        return fail("resume", "a record written under another PDK variant was kept by a resume")
    print("ok [resume-pdk]: a cold start under another PDK variant exits 1 and is re-submitted by a resume")

    # the device-only control: the selected requests, with klt's third leg; the modes do not mix
    for args in (("--resume", record, "--only", stems[0]), ("--probe", "--device-only-leg"),
                 ("--device-only-leg", "--only", "not.a.stem"), ("--only", "no_such_request"),
                 ("--only", stems[0], "--only", stems[0]), ("--resume", record, "extra")):
        if run(*args, status=2) is None:
            return False
    clear_calls()
    control = os.path.join(records, "20000404T000000Z")
    picks = [stems[0], stems[5]]
    if run("--device-only-leg", "--only", picks[0], "--only", picks[1], stamp="20000404T000000Z") is None:
        return False
    lines = open(calls).read().splitlines()
    if sorted(called()) != sorted(p + ".json" for p in picks) or not all("--device-only-leg" in l for l in lines):
        return fail("resume", f"the control called the client for {called()} without the third leg")
    kept = sorted(f for f in os.listdir(os.path.join(control, "requests")) if f.endswith(".json"))
    listed = sorted(open(os.path.join(control, "requests.list")).read().split())
    if kept != sorted(p + ".json" for p in picks) or listed != sorted(picks) \
            or not os.path.exists(os.path.join(control, "requests", "gpio.spice")):
        return fail("resume", f"--only kept {kept}, listed {listed}, expected {picks} and the design includes")
    # a resume finishes the record as it was started: the third leg is read back from pex.flags
    if open(os.path.join(control, "pex.flags")).read().split() != ["--device-only-leg"] \
            or open(os.path.join(record, "pex.flags")).read().split() != []:
        return fail("resume", "pex.flags does not record the flags of the cold start")
    # origin.txt names the commit of the cold start (none in this scratch tree), and a resume keeps it
    origin = os.path.join(control, "origin.txt")
    if open(origin).read() != "date_utc=20000404T000000Z\nrepo_commit=unknown\n":
        return fail("resume", f"origin.txt of a cold start reads {open(origin).read()!r}")
    # klt reports a third leg that never ran as `device_only_status` error with no value, and nothing
    # else: the run exits 1, that report is not complete, and a resume re-submits it with the third leg
    refuse("third-refuse", "on\n")
    out = run("--device-only-leg", "--only", picks[1], stamp="20000505T000000Z", status=1)
    unrefuse("third-refuse")
    if out is None or "device-only leg produced no value" not in out:
        return fail("resume", f"a cold start whose third leg did not run did not say so: {out}")
    third = os.path.join(records, "20000505T000000Z")
    clear_calls()
    if run("--resume", third) is None or called() != [picks[1] + ".json"] \
            or not all("--device-only-leg" in l for l in open(calls).read().splitlines()):
        return fail("resume", f"a control whose third leg did not run was not re-submitted with it: {called()}")
    if json.load(open(os.path.join(third, "pex", picks[1] + ".json")))["delta"][0]["device_only_value"] != 1.05:
        return fail("resume", "the re-submitted control report still lacks its third-leg value")
    # a resume reports the cold start's own time and commit, never those of the resuming invocation
    if open(os.path.join(third, "origin.txt")).read() != "date_utc=20000505T000000Z\nrepo_commit=unknown\n":
        return fail("resume", "a resume rewrote origin.txt")
    clear_calls()
    out = run("--resume", record)
    if out is None or called() or any("--device-only-leg" in l for l in out.splitlines()):
        return fail("resume", "a resumed grid record grew a third leg")
    print("ok [control]: --device-only-leg --only STEM --only STEM runs the selected requests with the third leg; "
          "a resume keeps it; modes do not mix")
    return True


def main():
    global TMP
    with tempfile.TemporaryDirectory() as tmp:
        TMP = tmp
        model = os.path.join(tmp, "model")
        os.makedirs(model)
        with open(os.path.join(model, "design.ngspice"), "w") as f:
            f.write(".param fixture=0\n")

        out, proc = run_gen(PEX, model)
        if not case_generation("grid", proc, out, 19):
            return 1
        collect = load("pex_collect", os.path.join(HERE, "collect.py"))
        if not case_mapping(out, proc.stdout.split(), collect.KEY):
            return 1
        if not case_uncited(tmp, out, proc.stdout.split(), collect.KEY):
            return 1
        if not case_mixed_limits(collect.KEY):
            return 1
        if not case_citation(tmp):
            return 1
        out, proc = run_gen(PEX, model, ["--probe"])
        if not case_generation("probe", proc, out, 15):
            return 1

        out, proc = run_gen(PEX, model)
        if not case_header(out):
            return 1

        if not case_bytes(tmp):
            return 1

        double = farm(tmp)
        out, proc = run_gen(double, model, fixture="clone")
        names = proc.stdout.split()
        problems = []
        if proc.returncode != 0:
            problems.append(f"rc={proc.returncode}, stderr: {proc.stderr.strip()}")
        if "esd_rail_clone" in names:
            problems.append("the unfamiliar rail stem was printed")
        if os.path.exists(os.path.join(out, "esd_rail_clone.sp")) \
                or os.path.exists(os.path.join(out, "esd_rail_clone.json")):
            problems.append("the unfamiliar rail deck left files behind")
        if proc.returncode == 0 and len(names) != 19:
            problems.append(f"{len(names)} requests, expected 19")
        if problems:
            fail("unfamiliar-stem", *problems)
            return 1
        print("ok [unfamiliar-stem]: rail deck under a new name selected against, files removed")

        _, proc = run_gen(double, model, fixture="no-xdut")
        if not case_refused("no-xdut", proc, "no Xdut line to reorder"):
            return 1
        _, proc = run_gen(double, model, fixture="short-xdut")
        if not case_refused("short-xdut", proc, "nodes, expected 11"):
            return 1

        if not check_resume(Path(tmp)):
            return 1

    print("selftest: all pex generator, citation and resume cases pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
