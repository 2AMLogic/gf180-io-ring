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
written into the repository -- with stand-ins for check_env.sh, the CDL translation, the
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
"""
import hashlib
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

TRANSLATE = '''import sys
print("* stand-in for bi_t.sp")
'''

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
    sim/gpio-bi_t/, a pinned PDK directory with the two files run.sh insists on, and the
    stand-ins. Returns its root."""
    root = tempfile.mkdtemp(prefix="bi_t-selftest-run-", dir=tmp)
    for rel in ("model/libs.ref/gf180mcu_fd_io/cdl", "model/libs.ref/gf180mcu_fd_io/spice",
                "sim", "sim/gpio-bi_t", "bin"):
        os.makedirs(os.path.join(root, rel))
    for rel in ("cdl/gf180mcu_fd_io.cdl", "spice/gf180mcu_fd_io.spice"):
        write(os.path.join(root, "model", "libs.ref", "gf180mcu_fd_io", rel), "* stand-in for the foundry files\n")
    write(os.path.join(root, "sim", "check_env.sh"), CHECK_ENV, executable=True)
    write(os.path.join(root, "sim", "gpio-bi_t", "cdl2ngspice.py"), TRANSLATE)
    write(os.path.join(root, "sim", "gpio-bi_t", "gen_requests.py"), GEN)
    write(os.path.join(root, "sim", "gpio-bi_t", "collect.py"), COLLECT_STANDIN)
    write(os.path.join(root, "bin", "klt"), KLT, executable=True)
    write(os.path.join(root, "bin", "git"), GIT, executable=True)
    write(os.path.join(root, "bin", "date"), DATE, executable=True)
    write(os.path.join(root, "bin", "ngspice"), "#!/usr/bin/env bash\necho ngspice-42\n", executable=True)
    shutil.copy2(RUN, os.path.join(root, "sim", "gpio-bi_t", "run.sh"))
    return root


def start(root, args, when, refuse=False):
    """Run the copied run.sh with args, from a checkout whose commit, time and PDK pin are `when`;
    returns the finished process."""
    env = dict(os.environ, PATH=os.path.join(root, "bin") + os.pathsep + os.environ["PATH"],
               CALLS=os.path.join(root, "calls"), BI_T_SELFTEST_COMMIT=when[1],
               BI_T_SELFTEST_STAMP=when[0], BI_T_SELFTEST_PIN=when[2])
    if refuse:
        env["BI_T_SELFTEST_REFUSE"] = "1"
    return subprocess.run([os.path.join(root, "sim", "gpio-bi_t", "run.sh"), *args], cwd=root, env=env,
                          capture_output=True, text=True, check=False)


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


def main():
    with tempfile.TemporaryDirectory() as tmp:
        replay, supply, corrected = case_replay(tmp), case_supply(tmp), case_corrected(tmp)
        resumed = case_resume(tmp)
        if not (replay and supply and corrected and resumed):
            return 1
    print("selftest: all bi_t collector and resume cases pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
