#!/usr/bin/env python3
"""Replay test for the trip-point rows and the supply column of collect.py -- no test framework needed.

    python3 -I sim/gpio-bi_t/selftest.py

collect.py merges the three per-DVDD requests of a transfer deck into one report whose
corner IDs repeat across the supplies (`fs/novdd/125C` exists at 2.97, 3.3 and 3.63 V).
A VIL/VIH row is selected on Vt / DVDD, so the published ratio has to be divided by the
selected point's own DVDD. The first collector divided by the first supply carrying the
corner ID instead (issue #151): a lower trip selected at 3.63 V was published against
2.97 V, and the 3.3 V, CS=0 VIL row read 0.325 (a pass) where the measurement gives
0.266 (a miss). For the same reason its results.tsv carried no supply: with six columns,
`xfer_cs0` at 5 V listed `fs/novdd/125C` Vt- three times (1.134, 1.23 and 1.331 V at
4.5, 5.0 and 5.5 V), told apart by row order alone (issue #152). Every row now carries
its supply in a seventh column, `dvdd`.

The cases run the production collector over the archived `klt sim` reports of
`records/20261023T173526Z` into a temporary directory -- no PDK, no ngspice, nothing
written into the repository -- and check what it writes against what is committed:

  1. replay of the characterization run: results.tsv comes back byte for byte on its six
     archived columns, and the comparison table differs from the committed one in exactly
     the four "VIL as lower trip" rows. They read 0.242 / 0.205 at 5 V and 0.266 / 0.230
     at 3.3 V (CS=0 / CS=1) at their unchanged binding corners, and all four miss the
     0.3*DVDD target; the upper trip and every other row are unchanged;
  2. `records/20261126T170416Z`, the committed correction (the same reports re-collected
     with the fixed collector, no simulation), regenerates byte for byte from its own
     meta.txt and the spec paragraph of its day, and links the record it corrects:
     results.tsv on its six archived columns, record.md once the one sentence that
     describes `dvdd` is taken out. The paragraph comes from a fixture taken from the spec
     history, never from the record under test: an edit inside the quotation must fail;
  3. the `dvdd` column: every row equals what its source report gives once the report is
     paired with the supply its request stem encodes (`4v50` is 4.5 V), and the repeated
     corner above reads 1.134 V at 4.5 V, 1.23 V at 5.0 V and 1.331 V at 5.5 V. Trading
     the supplies of two of those rows leaves the six archived columns as they were, and
     must still fail this case.

Both committed records predate the `dvdd` column, which is why cases 1 and 2 compare on
the six archived columns. Case 1 fails on the collector before the #151 fix (lower-trip
rows 0.296 / 0.251 / 0.325 / 0.281, the third one a pass) and case 3 on the collector
before the #152 fix (six columns, no supply); that is the point of the tests. Case 2
keeps the committed correction from going stale if the collector moves again.

The resume case cold-starts the production run.sh in a sandbox -- no PDK, no fleet, nothing
written into the repository -- with stand-ins for check_env.sh, the PDK's spice netlist, the
request generator, the collector, klt, git, date and ngspice, so that the resuming checkout
can be given another commit, time and PDK pin than the first. It checks that a run the fleet
refused is finished by a resume which reports the first run's time, commit and PDK pin
(`origin.txt`) and says it was completed by `--resume`; that a finished record is left
byte-identical, with or without the saved origin (`origin.txt`, `origin.sha256`; neither
committed record has them); and that a resume of an unfinished record without a verifiable
origin exits 1 and writes nothing. Before the fix the resumed record names the resuming
checkout's commit and PDK pin, and a finished record is collected again.

The spec paragraph both records quote was replaced by DR-0002 Amendment 1. Its earlier
wording is kept in LIMITATION, pinned by hash. To check the fixture against the spec it was
taken from, compare it with the paragraph in
`git show 57b0217b90e3c606cec86c0756630dddd15ec3e5:spec/io-ring.md`.

The negative-control cases (issue #292) cold-start the production run.sh, gen_requests.py
and collect.py in the same sandbox with a `klt` double that ends the probe the way the real
one does on the pinned toolchain, or the way a broken harness does. A control counts, exit 1,
only when the failure is the one its KIND seeds: bad-include a corner that stopped at
`missing_include`, bad-model-path a refusal naming the seeded model library, bad-measure a
`measurement` diagnostic per declared measurement, bad-load (issue #295) a corner whose
operating point has no solution: exactly the `timestep_too_small`, `nonconvergence`,
`measurement` and `analysis_aborted` diagnostics the pinned toolchain reports for a 1e200 A
load, where its 1 kA predecessor converged. Exit 3 is a probe that passed, and exit 2 voids
the control: a crash (the issue's reproduction: klt exits 127), no report, an unreadable
report, a corner that failed another way, a refusal for another reason. One
more case keeps the probe on the typical section bundle of the nominal requests, without which
ngspice stops at `unknown subckt cap_nmos_06v0` before any seeded defect is reached.
"""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
COLLECT = os.path.join(HERE, "collect.py")
GEN_REQUESTS = os.path.join(HERE, "gen_requests.py")
GPIO_COMMON = os.path.join(REPO, "sim", "gpio_common.py")
RUN = os.path.join(HERE, "run.sh")
RECORDS = os.path.join(HERE, "records")
ARCHIVE = "20261023T173526Z"
CORRECTED = "20261126T170416Z"
#: the time, repo commit and PDK pin of the checkout that prepared the requests, and of the one that resumes them
FIRST = ("20000101T000000Z", "a" * 40, "bi-selftest-first")
LATER = ("20000202T000000Z", "b" * 40, "bi-selftest-later")
ORIGIN = ("origin.txt", "origin.sha256")
#: the request stems the stand-in generator writes
STEMS = ("cap_5v_5v00", "xfer_cs0_3v3_3v30")
SPEC = os.path.join(REPO, "spec", "io-ring.md")
# spec/io-ring.md 'Known limitation, measured' as ratified in 57b0217 and in force at both records.
LIMITATION = os.path.join(HERE, "fixtures", "pvt-limitation-57b0217.md")
LIMITATION_SHA256 = "da780497384510d635742fb6e91369aea3fcb3465a267c8bda572aff62b63dd5"
LOWER = "VIL as lower trip Vt-"
EXPECTED = {("5v", f"{LOWER}, CS=0"): "0.242*DVDD", ("5v", f"{LOWER}, CS=1"): "0.205*DVDD",
            ("3v3", f"{LOWER}, CS=0"): "0.266*DVDD", ("3v3", f"{LOWER}, CS=1"): "0.230*DVDD"}
COLUMNS = ["deck", "mode", "corner_id", "measurement", "value", "unit", "dvdd"]
DVDD_SENTENCE = ("The corner ID repeats across the three DVDD requests of a deck and mode, so every "
                 "`results.tsv` row carries its supply: the `dvdd` column is the DVDD in volts for that "
                 "measurement. ")
EXAMPLE = ("xfer_cs0", "5v", "fs/novdd/125C", "vt_minus")
EXAMPLE_DVDD = {1.134: 4.5, 1.23: 5.0, 1.331: 5.5}
TRADED = (1.134, 1.331)
QUOTED = b"**not the 5 V devices that carry the ring's I/O path**"
QUOTED_EDIT = b"**also the 5 V devices that carry the ring's I/O path**"
REPLAY_DIFFERS = "record.md without the dvdd sentence does not regenerate from the archived reports"

CHECK_ENV = '''#!/usr/bin/env bash
echo "PDK_MODELDIR=$PWD/model/libs.tech/ngspice"
echo "OPEN_PDKS=${BI_T_SELFTEST_PIN:-%s}"
echo "VARIANT=gf180mcuD"
echo "NGSPICE_VERSION=ngspice-42"
''' % FIRST[2]

SPICE_STANDIN = ".SUBCKT gf180mcu_fd_io__bi_t PAD\n.ENDS\n"

GEN = f'''import os, sys
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
for stem in {STEMS!r}:
    for ext in ("json", "sp"):
        with open(os.path.join(out, stem + "." + ext), "w") as f:
            f.write("stand-in\\n")
print("\\n".join({STEMS!r}))
'''

COLLECT_STANDIN = '''import sys
sys.exit(0)
'''

GIT = '''#!/usr/bin/env bash
echo "${BI_T_SELFTEST_COMMIT:-%s}"
''' % FIRST[1]

DATE = '''#!/usr/bin/env bash
echo "${BI_T_SELFTEST_STAMP:-%s}"
''' % FIRST[0]

KLT = r'''#!/usr/bin/env bash
echo "$*" >> "$CALLS"
if [ "$1" = --version ]; then echo "klt 0.0.0 (sim/gpio-bi_t/selftest.py stand-in)"; exit 0; fi
[ "$1" = sim ] && [ "$2" = --batch-set ] || { echo "klt stand-in: unexpected arguments: $*" >&2; exit 2; }
shift 2
if [ -n "${BI_T_SELFTEST_REFUSE:-}" ]; then echo "klt stand-in: refusing the set" >&2; exit 1; fi
out=.
stems=()
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    --max-in-flight|--capacity-retries|--format) shift 2 ;;
    --*) shift ;;
    *) stems+=("$(basename "$1" .json)"); shift ;;
  esac
done
for stem in "${stems[@]}"; do
  mkdir -p "$out/$stem"
  printf '{"corners": []}\n' > "$out/$stem/report.json"
done
'''


#: the `klt` double of the negative controls: BI_T_SELFTEST_KLT names how the probe ends. The
#: corner failures and the refusal are how the real klt ends a probe on the pinned toolchain
#: (collect.py's SEEDED), plus the `unknown subckt` a probe without the passive sections used
#: to stop at; the rest are a broken harness.
PROBE_KLT = r'''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
if args[:1] == ["--version"]:
    print("klt 0.0.0 (sim/gpio-bi_t/selftest.py double)"); sys.exit(0)
report = args[args.index("--report-out") + 1]
request = json.load(open(args[-1]))
names = [m["name"] for m in request["measurements"]]
shape = os.environ["BI_T_SELFTEST_KLT"]

def diag(code, message):
    return {"severity": "error", "code": code, "message": message}

def corner(status, diags=(), value=0.1):
    return {"corner_id": "typical/novdd/25C", "status": status, "diagnostics": list(diags),
            "measurements": [{"name": n, "value": value, "unit": ""} for n in names]}

def report_out(c):
    with open(report, "w") as f:
        json.dump({"status": c["status"], "corners": [c]}, f)

def envelope(message):
    print(json.dumps({"schema_version": 1, "error": {"command": "sim", "message": message}}, indent=2),
          file=sys.stderr)

UNKNOWN = "Error: unknown subckt: xdut.x0 dvdd dvss cap_nmos_06v0 m=4.0 c_length=3e-6 c_width=3e-6"
NO_INCLUDE = "Error: Could not find include file does-not-exist.sp; no analysis started"
NO_VALUE = "measurement %r produced no value -- ngspice reported: out of interval"
NO_OP = "Error: Transient op failed, timestep too small"
# The diagnostics of an operating point without a solution, as the real klt reports the bad-load
# probe on the pinned toolchain: one per code, in klt's order.
NO_CONVERGENCE = ("timestep_too_small", "nonconvergence", "measurement", "analysis_aborted")
NO_CONVERGENCE_TEXT = {
    "timestep_too_small": "ngspice aborted the transient: timestep too small; no results exist past "
                          "the abort, so measurements beyond it produce no value (engine log: " + NO_OP + ")",
    "nonconvergence": "Warning: Dynamic gmin stepping failed",
    "analysis_aborted": "analysis aborted by the engine: op simulation(s) aborted",
}

def no_convergence(codes):
    diags = []
    for c in codes:
        diags += ([diag("measurement", NO_VALUE % n) for n in names] if c == "measurement"
                  else [diag(c, NO_CONVERGENCE_TEXT[c])])
    return diags

if shape == "pass":
    report_out(corner("pass")); sys.exit(0)
if shape == "fail":
    report_out(corner("fail")); sys.exit(3)
if shape == "missing_include":
    report_out(corner("error", [diag("missing_include", NO_INCLUDE)])); sys.exit(4)
if shape == "netlist":
    report_out(corner("error", [diag("netlist", UNKNOWN)])); sys.exit(4)
if shape == "measurement":
    report_out(corner("error", [diag("measurement", NO_VALUE % n) for n in names], value=None)); sys.exit(4)
if shape == "half-measurement":
    report_out(corner("error", [diag("measurement", NO_VALUE % names[0])], value=None)); sys.exit(4)
if shape == "mixed":
    report_out(corner("error", [diag("missing_include", NO_INCLUDE), diag("netlist", UNKNOWN)])); sys.exit(4)
if shape == "no-convergence":
    report_out(corner("error", no_convergence(NO_CONVERGENCE), value=None)); sys.exit(4)
if shape == "no-convergence-part":
    report_out(corner("error", no_convergence(("nonconvergence", "measurement")), value=None)); sys.exit(4)
if shape == "no-convergence-netlist":
    report_out(corner("error", [diag("netlist", UNKNOWN)] + no_convergence(NO_CONVERGENCE), value=None)); sys.exit(4)
if shape == "refuse":
    envelope("model library not found: " + request["models"]["lib"]); sys.exit(1)
if shape == "foreign-lib":
    envelope("model library not found: /elsewhere/sm141064.ngspice"); sys.exit(1)
if shape == "other-refusal":
    envelope("invalid request: corners.process[0]: unknown section"); sys.exit(1)
if shape == "crash":
    print("klt double: simulated harness crash", file=sys.stderr); sys.exit(127)
if shape == "no-report":
    print("klt double: exited without a report", file=sys.stderr); sys.exit(4)
if shape in ("broken", "pass-broken"):
    with open(report, "w") as f:
        f.write("{ not a report\n")
    sys.exit(4 if shape == "broken" else 0)
if shape == "pass-no-report":
    sys.exit(0)
sys.exit("klt double: unknown BI_T_SELFTEST_KLT " + shape)
'''

#: (KIND, how the double ends the probe, exit status of run.sh, what it must say, what it must
#: not say). Exit 1 only for the failure the KIND seeds; 3 for a probe that passed; 2 voids.
#: bad-load counts only the whole signature of an operating point without a solution (#295).
ONLY_LOAD = "expected exactly ['timestep_too_small', 'nonconvergence', 'measurement', 'analysis_aborted']"
NEGATIVE = (
    ("bad-include", "missing_include", 1, "negative control bad-include failed as it must", ("void",)),
    ("bad-include", "pass", 3, "NEGATIVE CONTROL bad-include DID NOT FAIL", ("failed as it must", "void")),
    ("bad-include", "crash", 2, "negative control bad-include is void", ("failed as it must",)),
    ("bad-include", "no-report", 2, "is void: klt exited 4 and left no readable report", ("failed as it must",)),
    ("bad-include", "broken", 2, "is void: klt exited 4 and left no readable report", ("failed as it must",)),
    ("bad-include", "netlist", 2, "diagnostics ['netlist'], expected exactly ['missing_include']",
     ("failed as it must",)),
    ("bad-include", "mixed", 2, "diagnostics ['missing_include', 'netlist'], expected exactly ['missing_include']",
     ("failed as it must",)),
    ("bad-include", "fail", 2, "corner status fail", ("failed as it must",)),
    ("bad-include", "pass-no-report", 2, "is void: klt exited 0 but its report is unreadable", ("failed as it must",)),
    ("bad-include", "pass-broken", 2, "is void: klt exited 0 but its report is unreadable", ("failed as it must",)),
    ("bad-include", "refuse", 2, "klt says: model library not found", ("failed as it must",)),
    ("bad-model-path", "refuse", 1, "negative control bad-model-path failed as it must", ("void",)),
    ("bad-model-path", "pass", 3, "NEGATIVE CONTROL bad-model-path DID NOT FAIL", ("failed as it must", "void")),
    ("bad-model-path", "crash", 2, "is void: klt exited 127 without an error envelope", ("failed as it must",)),
    ("bad-model-path", "other-refusal", 2, "for another reason than the seeded model library", ("failed as it must",)),
    ("bad-model-path", "foreign-lib", 2, "for another reason than the seeded model library", ("failed as it must",)),
    ("bad-model-path", "missing_include", 2, "is void: klt exited 4 without an error envelope", ("failed as it must",)),
    ("bad-measure", "measurement", 1, "negative control bad-measure failed as it must", ("void",)),
    ("bad-measure", "pass", 3, "NEGATIVE CONTROL bad-measure DID NOT FAIL", ("failed as it must", "void")),
    ("bad-measure", "crash", 2, "negative control bad-measure is void", ("failed as it must",)),
    ("bad-measure", "netlist", 2, "diagnostics ['netlist'], expected exactly ['measurement']", ("failed as it must",)),
    ("bad-measure", "half-measurement", 2, "1 diagnostic(s) for 2 measurement(s)", ("failed as it must",)),
    ("bad-measure", "no-report", 2, "is void: klt exited 4 and left no readable report", ("failed as it must",)),
    ("bad-load", "no-convergence", 1, "negative control bad-load failed as it must", ("void",)),
    ("bad-load", "pass", 3, "NEGATIVE CONTROL bad-load DID NOT FAIL", ("failed as it must", "void")),
    ("bad-load", "crash", 2, "negative control bad-load is void", ("failed as it must",)),
    ("bad-load", "netlist", 2, "diagnostics ['netlist'], " + ONLY_LOAD, ("failed as it must",)),
    ("bad-load", "no-convergence-part", 2, "diagnostics ['nonconvergence', 'measurement'], " + ONLY_LOAD,
     ("failed as it must",)),
    ("bad-load", "no-convergence-netlist", 2, "diagnostics ['netlist', 'timestep_too_small', 'nonconvergence', "
     "'measurement', 'analysis_aborted'], " + ONLY_LOAD, ("failed as it must",)),
)


def collect(tmp, meta, spec=SPEC):
    """Run the production collector over the archived reports into a fresh dir under tmp."""
    out = tempfile.mkdtemp(prefix="bi_t-selftest-", dir=tmp)
    proc = subprocess.run([sys.executable, "-I", COLLECT, out, os.path.join(RECORDS, ARCHIVE, "klt"),
                          spec, meta], capture_output=True, text=True, check=False)
    return out, proc


def table(path):
    """The comparison table of a record.md: one tuple of stripped cells per row, in order."""
    rows, inside = [], False
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if not inside:
            inside = line.startswith("| Mode | Parameter |")
            continue
        if not line.startswith("|"):
            break
        rows.append(tuple(c.strip() for c in line.strip().strip("|").split("|")))
    return rows[1:]


def same_bytes(a, b):
    with open(a, "rb") as fa, open(b, "rb") as fb:
        return fa.read() == fb.read()


def cells(path):
    """A tab-separated file as one tuple of cells per line, header first."""
    with open(path, encoding="utf-8", newline="") as f:
        return [tuple(line.rstrip("\r\n").split("\t")) for line in f]


def project(src, dst):
    """Write results.tsv src onto its first six columns, the archived ones; every other byte stays."""
    with open(src, "rb") as f, open(dst, "wb") as out:
        for line in f:
            eol = line[len(line.rstrip(b"\r\n")):]
            out.write(b"\t".join(line[:len(line) - len(eol)].split(b"\t")[:6]) + eol)


def without(src, dst, text):
    """Write src to dst minus every copy of text, every other byte kept; returns how many went."""
    with open(src, encoding="utf-8", newline="") as f:
        body = f.read()
    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.write(body.replace(text, ""))
    return body.count(text)


def trade(src, dst):
    """Copy results.tsv src to dst with the dvdd cells traded between the two example-corner rows
    that hold TRADED; every other byte stays. False unless each row is there exactly once."""
    key = "\t".join(EXAMPLE).encode() + b"\t"
    with open(src, "rb") as f:
        lines = f.read().split(b"\n")
    at = []
    for v in TRADED:
        hit = [i for i, line in enumerate(lines) if line.startswith(key + str(v).encode() + b"\t")]
        if len(hit) != 1:
            return False
        at.append(hit[0])
    first, second = (lines[i].rsplit(b"\t", 1) for i in at)
    lines[at[0]], lines[at[1]] = first[0] + b"\t" + second[1], second[0] + b"\t" + first[1]
    with open(dst, "wb") as f:
        f.write(b"\n".join(lines))
    return True


def source_rows():
    """What the archived requests must give: a Counter of complete results.tsv rows, one per
    measurement, the supply read from each request stem (`4v50` is 4.5 V) and not from the
    collector; with the PVT points and requests they come from."""
    archived = os.path.join(RECORDS, ARCHIVE)
    with open(os.path.join(archived, "requests.list")) as f:
        stems = f.read().split()
    rows, points = Counter(), 0
    for stem in stems:
        deck, mode, supply = stem.rsplit("_", 2)
        with open(os.path.join(archived, "klt", stem, "report.json")) as f:
            rep = json.load(f)
        points += len(rep["corners"])
        for c in rep["corners"]:
            for m in c["measurements"]:
                rows[(deck, mode, c["corner_id"], m["name"], repr(m["value"]), m.get("unit", ""),
                      repr(float(supply.replace("v", "."))))] += 1
    return rows, points, len(stems)


def mismatch(got, want):
    """Problems of the results.tsv rows `got` against the source-request rows `want`, counted as
    multisets: a value that repeats is compared as many times as it occurs."""
    lost, extra = want - got, got - want
    problems = []
    if lost:
        problems.append(f"{sum(lost.values())} row(s) of the source requests are missing from results.tsv, "
                        f"e.g. {next(iter(lost))}")
    if extra:
        problems.append(f"{sum(extra.values())} row(s) of results.tsv match no source request at their "
                        f"supply, e.g. {next(iter(extra))}")
    return problems


def legacy_columns(tsv, archive):
    """Problems of a replayed results.tsv against a six-column archive: the header must be the
    archived columns followed by `dvdd`, and the first six columns must reproduce the archive."""
    problems = []
    head = cells(tsv)[:1]
    if head != [tuple(COLUMNS)]:
        problems.append(f"results.tsv header {list(head[0]) if head else []}, expected {COLUMNS}")
    six = os.path.join(os.path.dirname(tsv), "results.six.tsv")
    project(tsv, six)
    if not same_bytes(six, archive):
        problems.append("results.tsv without its dvdd column differs from records/"
                        f"{os.path.basename(os.path.dirname(archive))}/results.tsv: a header, value, unit "
                        "or row order moved")
    return problems


def fail(label, *problems):
    print(f"FAIL [{label}]: " + "; ".join(problems))
    return False


def ok(label, note):
    print(f"ok [{label}]: {note}")
    return True


def case_replay(tmp):
    out, proc = collect(tmp, os.path.join(RECORDS, ARCHIVE, "meta.txt"))
    if proc.returncode != 0:
        return fail("replay", f"collect.py rc={proc.returncode}", proc.stderr.strip())
    problems = legacy_columns(os.path.join(out, "results.tsv"), os.path.join(RECORDS, ARCHIVE, "results.tsv"))
    got = table(os.path.join(out, "record.md"))
    was = table(os.path.join(RECORDS, ARCHIVE, "record.md"))
    if [r[:2] for r in got] != [r[:2] for r in was]:
        return fail("replay", f"table rows {[(r[0], r[1]) for r in got]} differ from the archived "
                             f"{[(r[0], r[1]) for r in was]}", *problems)
    new = {(r[0], r[1]): r for r in got}
    old = {(r[0], r[1]): r for r in was}
    lower = {k: r for k, r in new.items() if k[1].startswith(LOWER)}
    if set(lower) != set(EXPECTED):
        problems.append(f"lower-trip rows {sorted(set(lower) ^ set(EXPECTED))} are not the expected four")
    for key, want in EXPECTED.items():
        if key not in lower:
            continue
        row, before = lower[key], old[key]
        if row[:3] != before[:3] or row[4:6] != before[4:6]:
            problems.append(f"{key[0]} {key[1]}: target, binding or corner moved: {before} -> {row}")
        if row[3] != want:
            problems.append(f"{key[0]} {key[1]}: {row[3]}, expected {want}")
        if row[6] != "NO":
            problems.append(f"{key[0]} {key[1]}: verdict {row[6]}, expected NO")
    others = [f"{k[0]} {k[1]}" for k in new if k not in EXPECTED and new[k] != old[k]]
    if others:
        problems.append(f"rows other than the four lower-trip ones changed: {others}")
    if problems:
        return fail("replay", *problems)
    return ok("replay", f"{len(got)} rows: results.tsv identical on its six archived columns, the four "
                        f"lower-trip rows read 0.242 / 0.205 / 0.266 / 0.230*DVDD and miss, "
                        f"{len(got) - len(EXPECTED)} others unchanged")


def case_supply(tmp):
    out, proc = collect(tmp, os.path.join(RECORDS, ARCHIVE, "meta.txt"))
    if proc.returncode != 0:
        return fail("supply", f"collect.py rc={proc.returncode}", proc.stderr.strip())
    archived = os.path.join(RECORDS, ARCHIVE, "results.tsv")
    tsv = os.path.join(out, "results.tsv")
    want, points, requests = source_rows()
    got = Counter(cells(tsv)[1:])
    problems = legacy_columns(tsv, archived)
    per_supply = sorted(Counter(r[6] for r in want.elements()).values())
    if (requests, points, per_supply) != (48, 720, [210] * 6):
        problems.append(f"the archive has {requests} requests, {points} PVT points and {per_supply} rows per "
                        "supply, expected 48, 720 and 210 at each of six")
    problems += mismatch(got, want)
    found = {float(r[4]): float(r[6]) for r in got if r[:4] == EXAMPLE and len(r) == len(COLUMNS)}
    if found != EXAMPLE_DVDD:
        problems.append(f"{'/'.join(EXAMPLE)} reads {found}, expected {EXAMPLE_DVDD}")
    traded = os.path.join(out, "results.traded.tsv")
    if not trade(tsv, traded):
        problems.append(f"the rows of {'/'.join(EXAMPLE)} at {TRADED[0]} V and {TRADED[1]} V are not in "
                        "results.tsv once each")
    else:
        six = os.path.join(out, "results.traded.six.tsv")
        project(traded, six)
        if not same_bytes(six, archived):
            problems.append("results.tsv with two supplies traded no longer matches the six archived columns")
        if not mismatch(Counter(cells(traded)[1:]), want):
            problems.append(f"results.tsv with the supplies of {TRADED[0]} V and {TRADED[1]} V traded passes "
                            "the check")
    if problems:
        return fail("supply", *problems)
    return ok("supply", f"{sum(want.values())} rows equal the {requests} source requests at the supply of their "
                        f"stem; {'/'.join(EXAMPLE)} reads 1.134 / 1.23 / 1.331 V at 4.5 / 5.0 / 5.5 V; trading "
                        "two of them fails the check with the six archived columns unchanged")


def corrected_problems(tmp, rec):
    """Problems of the record directory rec against a replay of it from the archived reports, its
    own meta.txt and the LIMITATION fixture; nothing quoted in rec's record.md feeds the replay."""
    out, proc = collect(tmp, os.path.join(rec, "meta.txt"), LIMITATION)
    if proc.returncode != 0:
        return [f"collect.py rc={proc.returncode}", proc.stderr.strip()]
    problems = legacy_columns(os.path.join(out, "results.tsv"), os.path.join(rec, "results.tsv"))
    before = os.path.join(out, "record.before.md")
    n = without(os.path.join(out, "record.md"), before, DVDD_SENTENCE)
    if n != 1:
        problems.append(f"the dvdd sentence appears {n} times in record.md, expected exactly once")
    if not same_bytes(before, os.path.join(rec, "record.md")):
        problems.append(REPLAY_DIFFERS)
    with open(os.path.join(rec, "record.md"), encoding="utf-8") as f:
        if f"records/{ARCHIVE}/record.md" not in f.read():
            problems.append("record.md does not link the record it corrects")
    return problems


def case_corrected(tmp):
    with open(LIMITATION, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    if digest != LIMITATION_SHA256:
        return fail("corrected", f"{os.path.relpath(LIMITATION, REPO)} is sha256 {digest}, "
                                 f"expected {LIMITATION_SHA256}")
    rec = os.path.join(RECORDS, CORRECTED)
    problems = corrected_problems(tmp, rec)
    # Negative control: the same record with one word changed inside its quotation.
    edited = os.path.join(tmp, "edited-record")
    shutil.copytree(rec, edited)
    with open(os.path.join(edited, "record.md"), "r+b") as f:
        body = f.read()
        f.seek(0)
        f.truncate()
        f.write(body.replace(QUOTED, QUOTED_EDIT))
    if body.count(QUOTED) != 1:
        problems.append(f"{QUOTED.decode()!r} is not in record.md exactly once")
    elif corrected_problems(tmp, edited) != [REPLAY_DIFFERS]:
        problems.append("a record.md edited inside its quoted limitation is not refused for that edit alone")
    if problems:
        return fail("corrected", *problems)
    return ok("corrected", f"records/{CORRECTED} regenerates byte for byte from records/{ARCHIVE} (results.tsv "
                           "on its six archived columns, record.md without its one dvdd sentence) and links it; "
                           "an edit inside its quoted limitation fails the check")


def tree(record):
    """Every file of a record directory: its path relative to the record -> its bytes."""
    found = {}
    for folder, _, files in os.walk(record):
        for name in files:
            path = os.path.join(folder, name)
            with open(path, "rb") as f:
                found[os.path.relpath(path, record)] = f.read()
    return found


def provenance(record, when):
    """Ways the meta.txt and record.txt of a record fail to name the time, commit and PDK pin of the
    checkout `when`, or name those of the other one; empty list = none."""
    with open(os.path.join(record, "meta.txt"), encoding="utf-8") as f:
        meta = f.read()
    with open(os.path.join(record, "record.txt"), encoding="utf-8") as f:
        fields = dict(line.rstrip("\n").split("=", 1) for line in f)
    lines = meta.splitlines()
    found = [f"meta.txt lacks a line starting {line!r}" for line in (
        f"- date (UTC): {when[0]}",
        f"- open_pdks revision (pinned, sim/toolchain.json): `{when[2]}`, variant `gf180mcuD`",
        f"- repo commit: `{when[1]}`") if not any(held.startswith(line) for held in lines)]
    if (fields.get("date_utc"), fields.get("open_pdks")) != (when[0], when[2]):
        found.append(f"record.txt says date_utc={fields.get('date_utc')} and "
                     f"open_pdks={fields.get('open_pdks')}, expected {when[0]} and {when[2]}")
    other = LATER if when == FIRST else FIRST
    if any(part in meta for part in other):
        found.append("meta.txt names the other checkout's commit, time or PDK pin")
    return found


def drop(path):
    """Remove path if it is there."""
    if os.path.exists(path):
        os.remove(path)


def write(path, text, executable=False):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    if executable:
        os.chmod(path, 0o755)


def resume_sandbox(tmp):
    """A repository lookalike for one bi_t run: the production run.sh copied byte for byte to
    sim/gpio-bi_t/, a pinned PDK directory with the spice netlist run.sh extracts the
    cell from, and the stand-ins. Returns its root."""
    root = tempfile.mkdtemp(prefix="bi_t-selftest-run-", dir=tmp)
    for rel in ("model/libs.ref/gf180mcu_fd_io/spice", "sim", "sim/gpio-bi_t", "bin"):
        os.makedirs(os.path.join(root, rel))
    write(os.path.join(root, "model", "libs.ref", "gf180mcu_fd_io", "spice", "gf180mcu_fd_io.spice"),
          SPICE_STANDIN)
    write(os.path.join(root, "sim", "check_env.sh"), CHECK_ENV, executable=True)
    write(os.path.join(root, "sim", "gpio-bi_t", "gen_requests.py"), GEN)
    write(os.path.join(root, "sim", "gpio-bi_t", "collect.py"), COLLECT_STANDIN)
    write(os.path.join(root, "bin", "klt"), KLT, executable=True)
    write(os.path.join(root, "bin", "git"), GIT, executable=True)
    write(os.path.join(root, "bin", "date"), DATE, executable=True)
    write(os.path.join(root, "bin", "ngspice"), "#!/usr/bin/env bash\necho ngspice-42\n", executable=True)
    shutil.copy2(RUN, os.path.join(root, "sim", "gpio-bi_t", "run.sh"))
    return root


def start(root, args, when, refuse=False, **extra):
    """Run the copied run.sh with args, from a checkout whose commit, time and PDK pin are `when`;
    returns the finished process. `extra` is added to its environment."""
    env = dict(os.environ, PATH=os.path.join(root, "bin") + os.pathsep + os.environ["PATH"],
               CALLS=os.path.join(root, "calls"), BI_T_SELFTEST_COMMIT=when[1],
               BI_T_SELFTEST_STAMP=when[0], BI_T_SELFTEST_PIN=when[2])
    if refuse:
        env["BI_T_SELFTEST_REFUSE"] = "1"
    env.update(extra)
    return subprocess.run([os.path.join(root, "sim", "gpio-bi_t", "run.sh"), *args], cwd=root, env=env,
                          capture_output=True, text=True, check=False)


def negative_sandbox(tmp):
    """resume_sandbox with the production generator, collector and their shared module in place
    of the stand-ins, and the probe double in place of klt; returns its root."""
    root = resume_sandbox(tmp)
    bench = os.path.join(root, "sim", "gpio-bi_t")
    for name, source in (("gen_requests.py", GEN_REQUESTS), ("collect.py", COLLECT)):
        shutil.copy2(source, os.path.join(bench, name))
    shutil.copy2(GPIO_COMMON, os.path.join(root, "sim", "gpio_common.py"))
    write(os.path.join(root, "bin", "klt"), PROBE_KLT, executable=True)
    return root


def case_resume(tmp):
    root = resume_sandbox(tmp)
    record = os.path.join(root, "sim", "gpio-bi_t", "records", FIRST[0])
    problems = []
    complete = "is complete; nothing to resume, nothing changed"
    refused = "origin.sha256 is missing or does not match"

    def expect(proc, status, says, what):
        out = proc.stdout + proc.stderr
        if proc.returncode != status or says not in out:
            problems.append(f"{what}: exit {proc.returncode} and printed {out.strip()!r}, "
                            f"expected exit {status} and {says!r}")

    def kept(done, before, what):
        if tree(done) != before:
            problems.append(f"{what} changed the record")

    def sets():
        path = os.path.join(root, "calls")
        if not os.path.exists(path):
            return 0
        with open(path, encoding="utf-8") as f:
            return f.read().count("--batch-set")

    # The fleet refused the set: a resume from another checkout finishes the run under the first run's origin.
    what = "the refused run"
    expect(start(root, (), FIRST, refuse=True), 1, "bi_t: FAIL (record kept", what)
    problems += provenance(record, FIRST)
    what = "the resume from another checkout"
    expect(start(root, ["--resume", record], LATER), 0, "bi_t: PASS", what)
    problems += provenance(record, FIRST)
    with open(os.path.join(record, "meta.txt"), encoding="utf-8") as f:
        if "(completed by --resume" not in f.read():
            problems.append("meta.txt of the record finished by --resume does not say so")
    whole = tree(record)

    # A finished record is left byte-identical, with or without the saved origin.
    bare = os.path.join(root, "bare")
    shutil.copytree(record, bare)
    for name in ORIGIN:
        drop(os.path.join(bare, name))
    submitted = sets()
    for done, origin in ((record, "with"), (bare, "without")):
        before = tree(done)
        what = f"the resume of a finished record {origin} the saved origin"
        expect(start(root, ["--resume", done], LATER), 0, complete, what)
        kept(done, before, what)
    if sets() != submitted:
        problems.append("the resume of a finished record submitted to the fleet")

    # Interrupted before the report of one request was saved: resubmitted under the first run's origin.
    for name in ("record.txt", "meta.txt", os.path.join("klt", STEMS[1], "report.json")):
        os.remove(os.path.join(record, name))
    what = "the resume of an interrupted run"
    expect(start(root, ["--resume", record], LATER), 0, "bi_t: PASS", what)
    kept(record, whole, what)
    if sets() != submitted + 1:
        problems.append("the resume of an interrupted run did not submit the request without a report")

    # Without a verifiable origin nothing is submitted or written.
    orphan = os.path.join(root, "orphan")
    shutil.copytree(record, orphan)
    for bad in (bare, orphan):
        os.remove(os.path.join(bad, "record.txt"))
    request = os.path.join(orphan, "requests", f"{STEMS[0]}.sp")
    origin = os.path.join(orphan, "origin.txt")
    with open(request, encoding="utf-8") as f:
        deck = f.read()
    saved = ""
    if os.path.exists(origin):
        with open(origin, encoding="utf-8") as f:
            saved = f.read()
    submitted = sets()
    for bad, spoil in ((bare, lambda: None),
                       (orphan, lambda: write(request, deck + "* changed\n")),
                       (orphan, lambda: (write(request, deck), write(origin, saved.replace(FIRST[1], LATER[1])))),
                       (orphan, lambda: (write(origin, saved), drop(os.path.join(orphan, "origin.sha256"))))):
        spoil()
        before = tree(bad)
        what = "the resume of an unfinished record without a verifiable origin"
        expect(start(root, ["--resume", bad], LATER), 1, refused, what)
        kept(bad, before, what)
    if sets() != submitted:
        problems.append("a refused resume submitted to the fleet")
    if problems:
        return fail("resume", *problems)
    return ok("resume", "a refused run is finished by a resume that reports the first run's time, commit and "
                        "PDK pin and says it was completed by --resume; a finished record is left byte-identical; "
                        "an unfinished one without a verifiable origin is refused with nothing written")


def case_extract(tmp):
    """run.sh takes exactly the one cell out of the PDK's spice netlist, and stops if it is not there."""
    cell = ".SUBCKT gf180mcu_fd_io__bi_t PAD\n+ Y\nR0 PAD Y 1\n.ENDS\n"
    other = ".SUBCKT gf180mcu_fd_io__bi_t_other PAD\nR1 PAD 0 1\n.ENDS\n"
    problems = []
    for netlist, status, what in ((other + cell + other, 0, "the cell between two others"),
                                  (other, 1, "a netlist without the cell")):
        root = resume_sandbox(tmp)
        write(os.path.join(root, "model", "libs.ref", "gf180mcu_fd_io", "spice", "gf180mcu_fd_io.spice"), netlist)
        proc = start(root, (), FIRST)
        out = proc.stdout + proc.stderr
        if proc.returncode != status:
            problems.append(f"{what}: exit {proc.returncode} and printed {out.strip()!r}, expected exit {status}")
        elif status == 0:
            with open(os.path.join(root, "sim", "gpio-bi_t", "records", FIRST[0], "bi_t.sp"), encoding="utf-8") as f:
                got = f.read()
            if got != cell:
                problems.append(f"{what}: bi_t.sp is {got!r}")
        elif "gf180mcu_fd_io__bi_t not found in" not in out or os.path.exists(os.path.join(root, "calls")):
            problems.append(f"{what}: did not stop at the extraction: {out.strip()!r}")
    if problems:
        return fail("extract", *problems)
    return ok("extract", "bi_t.sp is the cell's subcircuit alone; a netlist without it stops the run before klt")


def case_negative(tmp):
    problems = []

    # The probe is the typical corner of a nominal request, its section bundle included.
    out = tempfile.mkdtemp(prefix="bi_t-selftest-probe-", dir=tmp)
    cell = os.path.join(out, "cell.sp")
    write(cell, "* stand-in for bi_t.sp\n")
    gen = subprocess.run([sys.executable, "-I", GEN_REQUESTS, out, "/bi-selftest-model", cell,
                          "--probe", "bad-include"], capture_output=True, text=True, check=False)
    spec = importlib.util.spec_from_file_location("bi_t_gpio_common", GPIO_COMMON)
    common = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(common)
    bundle = common.process_axis()[:1]
    try:
        with open(os.path.join(out, "probe.json")) as f:
            corner = json.load(f)["corners"]["process"]
    except (OSError, ValueError, KeyError) as e:
        corner = f"unreadable ({e}; generator rc={gen.returncode})"
    if corner != bundle:
        problems.append(f"the probe's process corner is {corner}, not the nominal requests' typical "
                        f"bundle {bundle}")

    def judged(proc, status, says, silent):
        out = proc.stdout + proc.stderr
        found = [] if proc.returncode == status else [f"exit {proc.returncode}, expected {status}"]
        found += [f"does not say {s!r}" for s in says if s not in out]
        found += [f"says {s!r}" for s in silent if s in out]
        return found

    root = negative_sandbox(tmp)
    for kind, shape, status, says, silent in NEGATIVE:
        proc = start(root, ["--negative", kind], FIRST, BI_T_SELFTEST_KLT=shape)
        found = judged(proc, status, [says], silent)
        if found:
            problems.append(f"--negative {kind}, klt ending {shape!r}: " + "; ".join(found)
                            + f" -- printed {(proc.stdout + proc.stderr).strip()[-500:]!r}")
    for args, says in ((["--negative", "bogus"], "unknown negative-control kind 'bogus'"),
                       (["--negative"], "usage: unknown negative-control kind ''")):
        proc = start(root, args, FIRST)
        found = judged(proc, 2, [says], ("failed as it must", "DID NOT FAIL"))
        if found:
            problems.append(f"{args}: " + "; ".join(found))
    if problems:
        return fail("negative", *problems)
    return ok("negative", f"{len(NEGATIVE)} runs of run.sh --negative: exit 1 only for the failure the KIND "
                         "seeds (bad-include missing_include, bad-model-path a refusal naming its library, "
                         "bad-measure a measurement diagnostic per measurement, bad-load the whole signature "
                         "of an operating point without a solution), 3 for a probe that passed, 2 for a crash, "
                         "no report, an unreadable report, a corner failing another way or a refusal for "
                         "another reason; an unknown KIND is a usage error; the probe carries the typical "
                         "section bundle")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        replay, supply, corrected = case_replay(tmp), case_supply(tmp), case_corrected(tmp)
        resumed = case_resume(tmp)
        negative = case_negative(tmp)
        extracted = case_extract(tmp)
        if not (replay and supply and corrected and resumed and negative and extracted):
            return 1
    print("selftest: all bi_t collector, resume, negative-control and extraction cases pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
