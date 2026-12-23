#!/usr/bin/env python3
"""Verdict test for the last block of run.sh -- no test framework needed.

    python3 -I sim/mc/selftest.py

run.sh grades a finished campaign three ways: the `result=` field of record.txt, the terminal
message and the exit status (0 every row meets its target, 3 a valid row misses, 1 invalid data
or a harness failure). The field and the exit status were decided by two separate expressions
(issue #165), and they disagreed. With a failed submission, or a repeat run that was not
identical, next to a collector status of 3, the record said ROWS_FAIL while the script exited 1
as invalid; with a collector status outside 0, 1 and 3 next to a clean submission and an
identical repeat, the record said INVALID while the script printed PASS and exited 0. One
decision now serves all three.

Every case copies the production run.sh byte for byte into a sandbox and cold-starts it with a
double for everything it calls -- no PDK, no fleet, no klt, nothing written into the repository:
sim/check_env.sh; gen_requests.py, which emits two nominal requests (xfer_5v_25C and
pulldown_5v_25C, the one run.sh repeats) and one per negative control; collect.py, which exits
with the status the case names; and one klt standing in for both KLT_SIM and KLT_YIELD, which
answers the start-up probe, prints a one-corner report per request, refuses the request the
case names as the failed submission, and moves the reported value between two submissions of
the same request when the case asks for a repeat that is not identical.

The cases are every combination of submission {ok, failed} x repeat {identical, DIFFERENT} x
collector status {0, 1, 2, 3, 4}. Each must record in record.txt, print, and exit as, the same
verdict: PASS (exit 0) for a clean submission, an identical repeat and collector status 0,
ROWS_FAIL (exit 3) for the same with status 3, and INVALID (exit 1) for every other
combination.

On run.sh before the fix five combinations fail. (ok, identical, 2) exits 0 and prints PASS:
the third row of the issue. (ok, DIFFERENT, 3) and (failed, identical, 3) record ROWS_FAIL: the
first two rows. (ok, identical, 4) and (failed, DIFFERENT, 3) are those defects once more: the
first under another unexpected collector status, the second with a failed submission and a
different repeat recording ROWS_FAIL all the same. The fifteen others hold before and after.
That is the point of the test.

The resume cases then cold-start, in the same sandbox with doubles for git and date as well, a
campaign of each complete verdict and one that a failed submission left INVALID, and check that:

- a resume of a complete record exits with the status of its verdict, says that it is complete, and
  leaves every file byte-identical, with or without the saved origin (`origin.txt`,
  `origin.sha256`; no committed record has them);
- a resume of an interrupted campaign, or of the INVALID one, gives the record the time, commit and
  PDK pin the requests were prepared under, never those of the resuming checkout;
- a resume of an unfinished record without the saved origin, or with a request changed after it
  was saved, exits 1, says why, and leaves every file byte-identical.

On run.sh before the fix the resumed records name the resuming checkout's commit and PDK pin, a
complete record is collected again, and a record without an origin is resumed without complaint.

collect.py (issue #261) is then tested on synthetic records in a temporary directory, with a
stand-in model file and a double for `klt yield`. The first Monte Carlo campaign set
`sw_stat_global=1` over the `typical` section, where that switch scales nothing, and passed the
collector: its only guard was zero variance, and device mismatch moved every row. The collector
now reads each request's netlist and request file. The guard cases:

  1. a request that loads `typical` with both switches on is refused although its samples
     spread (mismatch only) -- the shape of the first campaign;
  2. a global-only control that loads `typical` is refused whether or not its samples move,
     and so is one on `statistical` whose samples do not move;
  3. a nominal request with one switch off, a control with the wrong switch on, and a report
     from another model deck are refused;
  4. the campaign's own shape passes: `statistical` with both switches on, and each control
     with its one switch on and a spread.

Whole records then go through collect.main(): a valid one passes and its table carries each
control's spread beside the nominal row with the switch that produced the larger one; one whose
global-only control loads `typical` is refused naming the section and the zero spread; one with
no controls is refused naming the missing control; one with a report from another model deck is
refused naming the hash; one whose pinned model cannot be located is refused saying that no deck
was checked.

run.sh with the production collect.py (issue #285) comes last, both in one sandbox. run.sh gets
PDK_MODELDIR by `eval`ing check_env.sh's output and never exported it, so collect.py, a child
process, did not see it: `model_hash()` returned None and `check_deck()` passed every report
without a word. PDK_MODELDIR is absent from the caller's environment; the check_env.sh stub
names a directory holding a stand-in sm141064.ngspice, and the `klt` double's reports name its
hash. Four campaigns:

  1. every report names the stand-in: the campaign passes, each deck hash checked;
  2. one nominal report names another deck: INVALID, and the collector names the hash;
  3. the stub names a directory without the model: INVALID, and the collector says that no deck
     was checked instead of passing;
  4. a resume of a record holding such a report is INVALID the same way: `--resume` keeps the
     reports already in the record, and checks their decks.

The negative controls then (issues #285, #289). `run.sh --negative` counted any non-zero collector
status as the control failing as it must, so a collector that could not check the decks made a
passing control of it; once that was split off, it still counted status 1, which the collector
also returns for every refusal (a bad request, report or deck, a yield failure, a control not
detected) and for a crash. A known-bad campaign whose rows miss their limits now exits 3, the
status of a nominal row miss, and run.sh counts only that status (1 for nostat, whose own
failure is its refusal): 0 is a control that did not fail, and every other status voids it,
exit 2, not counted. Checked with the double at every status for rx, pull and nostat, and with
the production run.sh and collect.py together: rows that miss their limits are counted, rows
that do not are not, a report from another model deck and a report the collector cannot read
void it, and nostat's zero-variance refusal is still counted. Last, collect.main() runs on a
known-bad record spoiled each way, to pin which status each cause has.
"""
import contextlib
import hashlib
import importlib.util
import io
import itertools
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(HERE, "run.sh")
COLLECT = os.path.join(HERE, "collect.py")
FAILED_REQUEST = "xfer_5v_25C"
REPEATED_REQUEST = "pulldown_5v_25C"
SUBMISSION = (0, 1)
REPEAT = ("identical", "DIFFERENT")
COLLECTOR = (0, 1, 2, 3, 4)
VERDICTS = ("PASS", "ROWS_FAIL", "INVALID")
#: the resuming checkout has another commit, time and PDK pin than the one that prepared the requests
FIRST = ("20000101T000000Z", "a" * 40, "mc-selftest-first")
LATER = ("20000202T000000Z", "b" * 40, "mc-selftest-later")
ORIGIN = ("origin.txt", "origin.sha256")
#: (collector status, verdict, exit status) of the two complete verdicts, whose records `--resume` leaves as they are
COMPLETE = ((0, "PASS", 0), (3, "ROWS_FAIL", 3))

CHECK_ENV = '''#!/usr/bin/env bash
echo "PDK_MODELDIR=${MC_SELFTEST_MODEL:-/mc-selftest-model}"
echo "OPEN_PDKS=${MC_SELFTEST_PIN:-%s}"
echo "VARIANT=gf180mcuD"
echo "NGSPICE_VERSION=ngspice-42"
''' % FIRST[2]

GEN = f'''import json, os, sys
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
if "--negative" in sys.argv:
    stems, switches = ["neg_" + sys.argv[sys.argv.index("--negative") + 1]], (1, 1)
elif "--control" in sys.argv:
    kind = sys.argv[sys.argv.index("--control") + 1]
    stems, switches = ["ctl_" + kind], {{"global": (1, 0), "mismatch": (0, 1)}}[kind]
else:
    stems, switches = ["{FAILED_REQUEST}", "{REPEATED_REQUEST}"], (1, 1)
for stem in stems:
    with open(os.path.join(out, stem + ".sp"), "w") as f:
        f.write(".param sw_stat_global=%d sw_stat_mismatch=%d\\n" % switches)
    with open(os.path.join(out, stem + ".json"), "w") as f:
        json.dump({{"corners": {{"process": [{{"name": "statistical", "sections": ["statistical"]}}]}},
                   "monte_carlo": {{"n": 300, "seed": 20261027, "vary": "both"}}}}, f)
print("\\n".join(stems))
'''

COLLECT_DOUBLE = '''import os, sys
sys.exit(int(os.environ["MC_SELFTEST_COLLECT_RC"]))
'''

KLT = r'''#!/usr/bin/env bash
case "$1" in
  --version) echo "klt 0.0.0 (sim/mc/selftest.py double)"; exit 0 ;;
  yield) exit 0 ;;
  sim) shift ;;
  *) echo "klt double: unexpected arguments: $*" >&2; exit 2 ;;
esac
stem="${1%.json}"
art="."
while [ $# -gt 0 ]; do
  [ "$1" != -o ] || art="$2"
  shift
done
if [ "$stem" = "${MC_SELFTEST_FAIL:-}" ]; then
  echo "klt double: refusing $stem" >&2
  exit 4
fi
mkdir -p "$art"
n=$(( $(cat "$art/submitted" 2>/dev/null || echo 0) + 1 ))
echo "$n" > "$art/submitted"
value=1
[ "${MC_SELFTEST_REPEAT:-}" != DIFFERENT ] || value=$n
printf '{"corners":[{"corner_id":"c0","measurements":[{"name":"v","value":%s}]}]}\n' "$value"
'''


#: stands in for `klt yield <report> --format json`: one envelope, its statistics recomputed
#: from the report's own samples and each row graded against limits of [0, 1e9] -- the yield is
#: the share of samples inside, and the row passes while it reaches target_yield 0.98 -- so a
#: report with a sample outside makes a row that misses its limit. `klt yield-samples` writes a
#: samples document of the one named measurement, which a second `yield` reads as the known-bad
#: variant's draw and reports as `detected`. A document without corners (run.sh's start-up probe)
#: yields an empty envelope. MC_SELFTEST_VERDICT names another verdict for the control;
#: MC_SELFTEST_SAMPLES_FAIL makes `yield-samples` refuse. Executable, so a sandbox can name it in
#: KLT_YIELD.
YIELD = '''#!/usr/bin/env python3
import json, os, statistics, sys
if sys.argv[1] == "--version":
    print("klt 0.0.0 (sim/mc/selftest.py double)"); sys.exit(0)
doc = json.load(open(sys.argv[2]))
if sys.argv[1] == "yield-samples":
    if os.environ.get("MC_SELFTEST_SAMPLES_FAIL"):
        sys.exit("klt double: yield-samples refusing")
    target = sys.argv[sys.argv.index("--measurement") + 1]
    doc = {"control": True, "corners": [{"status": "pass", "measurements": [m for m in c["measurements"] if m["name"] == target]}
                                         for c in doc["corners"]]}
    print(json.dumps(doc)); sys.exit(0)
names = {}
for c in doc.get("corners", []):
    for m in c.get("measurements", []):
        names.setdefault(m["name"], []).append(m["value"])
control = {"negative_control": {"verdict": os.environ.get("MC_SELFTEST_VERDICT", "detected")}} if doc.get("control") else {}
def envelope(n, vs):
    est = sum(0.0 <= v <= 1e9 for v in vs) / len(vs)
    return {"name": n, "unit": "V", "n": len(vs), "limits": {"min": 0.0, "max": 1e9, "target_yield": 0.98},
            "distribution": {"mean": statistics.mean(vs), "stddev": statistics.pstdev(vs)},
            "yield": {"empirical": {"estimate": est, "confidence_interval": {"low": min(0.98, est), "high": 1.0}}},
            "capability": {"cpk": 1.0 if est == 1 else -1.0}, "sample_size": {"verdict": "sufficient"},
            "source_corners": ["statistical/novdd/25C"], "status": "pass" if est >= 0.98 else "fail", **control}
print(json.dumps({"measurements": [envelope(n, vs) for n, vs in names.items()]}))
'''


def write(path, text, executable=False):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    if executable:
        os.chmod(path, 0o755)


def sandbox(tmp, prefix="mc selftest:", live=False):
    """A repository lookalike for one campaign: the production run.sh copied byte for byte to
    sim/mc/, a stand-in design/gpio.spice and the doubles. `live` carries the production
    collect.py as well, with sim/gpio_common.py, which it imports, and doubles shaped for what
    the collector reads: the generator names the groups' stems as the production one does, `klt`
    writes reports of MC_SELFTEST_N samples that name a model deck, and `yield` is a program of
    its own, since the collector starts it itself. Returns its root."""
    # Exercise both shell word splitting (space) and PATH splitting (colon).
    root = tempfile.mkdtemp(prefix=prefix, dir=tmp)
    for rel in ("design", "sim", "sim/mc", "bin"):
        os.makedirs(os.path.join(root, rel))
    write(os.path.join(root, "design", "gpio.spice"), "* stand-in for design/gpio.spice\n")
    write(os.path.join(root, "sim", "check_env.sh"), CHECK_ENV, executable=True)
    write(os.path.join(root, "sim", "mc", "gen_requests.py"), LIVE_GEN if live else GEN)
    if live:
        shutil.copy2(os.path.join(HERE, "..", "gpio_common.py"), os.path.join(root, "sim", "gpio_common.py"))
        shutil.copy2(COLLECT, os.path.join(root, "sim", "mc", "collect.py"))
        write(os.path.join(root, "bin", "yield.py"), YIELD, executable=True)
        write(os.path.join(root, "bin", "klt"), LIVE_KLT, executable=True)
    else:
        write(os.path.join(root, "sim", "mc", "collect.py"), COLLECT_DOUBLE)
        write(os.path.join(root, "bin", "klt"), KLT, executable=True)
    shutil.copy2(RUN, os.path.join(root, "sim", "mc", "run.sh"))
    return root


def campaign(root, case):
    """Cold-start the copied run.sh with the doubles set to the three statuses of a case;
    returns the finished process."""
    submission, repeat, collector = case
    doubles = {"MC_SELFTEST_COLLECT_RC": str(collector), "MC_SELFTEST_REPEAT": repeat}
    if submission:
        doubles["MC_SELFTEST_FAIL"] = FAILED_REQUEST
    return start(root, (), FIRST, **doubles)


def start(root, args, when, **doubles):
    """Run the copied run.sh with args, from a checkout whose commit, time and PDK pin are `when`
    and with the doubles set as named; returns the finished process. PDK_MODELDIR is never in
    the caller's environment: run.sh has to get it to the collector itself."""
    env = dict(os.environ, MC_SELFTEST_KLT=os.path.join(root, "bin", "klt"),
               MC_SELFTEST_COMMIT=when[1], MC_SELFTEST_STAMP=when[0], MC_SELFTEST_PIN=when[2])
    env.pop("PDK_MODELDIR", None)
    env.update({"KLT_SIM": "mc_selftest_klt", "KLT_YIELD": "mc_selftest_klt", **doubles})
    # run.sh splits its command variables into words. Give it a single function
    # name and let that function invoke the double by its quoted absolute path.
    # git and date answer as functions too, so that the resuming checkout can be another one.
    launch = '''mc_selftest_klt() { "$MC_SELFTEST_KLT" "$@"; }
git() { echo "$MC_SELFTEST_COMMIT"; }
date() { echo "$MC_SELFTEST_STAMP"; }
export -f mc_selftest_klt git date
exec bash sim/mc/run.sh "$@"
'''
    return subprocess.run(["bash", "-c", launch, "run.sh", *args], cwd=root, env=env,
                          capture_output=True, text=True, check=False)


def resume(root, record, **doubles):
    """Resume record from a checkout of another commit, time and PDK pin than the first."""
    return start(root, ["--resume", record], LATER, **doubles)


def expected(case):
    """The verdict one campaign must get, and the exit status that goes with it."""
    submission, repeat, collector = case
    if submission == 0 and repeat == "identical":
        if collector == 0:
            return "PASS", 0
        if collector == 3:
            return "ROWS_FAIL", 3
    return "INVALID", 1


def message(verdict, record="<record>"):
    """The terminal line run.sh prints for a verdict."""
    if verdict == "PASS":
        return "mc: PASS"
    if verdict == "ROWS_FAIL":
        return "mc: data valid, some rows miss their target yield"
    return f"mc: INVALID (record kept: {record})"


def describe(case):
    submission, repeat, collector = case
    return f"submission {'ok' if submission == 0 else 'failed'}, repeat {repeat}, collector status {collector}"


def problems(root, case, proc):
    """Ways the finished campaign misses its case; empty list = none."""
    want, want_exit = expected(case)
    submission, repeat = case[:2]
    records = os.path.join(root, "sim", "mc", "records")
    written = os.listdir(records) if os.path.isdir(records) else []
    if len(written) != 1:
        return [f"run.sh left {len(written)} records under sim/mc/records, expected one"]
    record = os.path.join(records, written[0])
    with open(os.path.join(record, "record.txt"), encoding="utf-8") as f:
        fields = dict(line.rstrip("\n").split("=", 1) for line in f)
    found = []
    if (fields.get("submit_rc"), fields.get("repeat")) != (str(submission), repeat):
        found.append("the doubles did not stage the case: record.txt says "
                     f"submit_rc={fields.get('submit_rc')} and repeat={fields.get('repeat')}")
    if proc.returncode != want_exit:
        found.append(f"exit {proc.returncode}, expected {want_exit}")
    if fields.get("result") != want:
        found.append(f"record.txt says result={fields.get('result')}, expected {want}")
    said = [v for v in VERDICTS if message(v, record) in proc.stdout + proc.stderr]
    if said != [want]:
        found.append(f"terminal message says {said}, expected {want}")
    return found


def tree(record):
    """Every file of a record directory, less the klt double's own submission counters: its path
    relative to the record -> its bytes."""
    found = {}
    for folder, _, files in os.walk(record):
        for name in files:
            if name == "submitted":
                continue
            path = os.path.join(folder, name)
            with open(path, "rb") as f:
                found[os.path.relpath(path, record)] = f.read()
    return found


def drop(path):
    """Remove path if it is there."""
    if os.path.exists(path):
        os.remove(path)


def one_record(root):
    """The one record a sandbox's cold campaign wrote under sim/mc/records/."""
    records = os.path.join(root, "sim", "mc", "records")
    return os.path.join(records, os.listdir(records)[0])


def provenance(record, when):
    """Ways the meta.txt and record.txt of a record fail to name the time, commit and PDK pin of
    the checkout `when`, or name those of the other one; empty list = none."""
    with open(os.path.join(record, "meta.txt"), encoding="utf-8") as f:
        meta = f.read()
    with open(os.path.join(record, "record.txt"), encoding="utf-8") as f:
        fields = dict(line.rstrip("\n").split("=", 1) for line in f)
    other = LATER if when == FIRST else FIRST
    lines = meta.splitlines()
    found = [f"meta.txt lacks a line starting {line!r}" for line in (
        f"- date (UTC): {when[0]}",
        f"- open_pdks revision (pinned, sim/toolchain.json): `{when[2]}`, variant `gf180mcuD`",
        f"- repo commit: `{when[1]}`") if not any(held.startswith(line) for held in lines)]
    if (fields.get("date_utc"), fields.get("open_pdks")) != (when[0], when[2]):
        found.append(f"record.txt says date_utc={fields.get('date_utc')} and "
                     f"open_pdks={fields.get('open_pdks')}, expected {when[0]} and {when[2]}")
    if any(part in meta for part in other):
        found.append("meta.txt names the other checkout's commit, time or PDK pin")
    return found


def check_resume(tmp, collector, verdict, status):
    """Problems of the resume cases for one complete verdict, made by collector status `collector`
    and exiting `status`; empty list = none."""
    found = []
    doubles = {"MC_SELFTEST_COLLECT_RC": str(collector), "MC_SELFTEST_REPEAT": "identical"}
    complete = f"is complete (result={verdict}); nothing to resume, nothing changed"
    refused = "origin.sha256 is missing or does not match"

    def expect(proc, status, says, what):
        out = proc.stdout + proc.stderr
        if proc.returncode != status or says not in out:
            found.append(f"{what}: exit {proc.returncode} and printed {out.strip()!r}, "
                         f"expected exit {status} and {says!r}")

    def kept(record, before, what):
        if tree(record) != before:
            found.append(f"{what} changed the record")

    # A complete campaign is left as it is, with or without the saved origin, under its verdict's exit status.
    first = sandbox(tmp)
    expect(campaign(first, (0, "identical", collector)), status, message(verdict), "the cold campaign")
    record = one_record(first)
    whole = tree(record)
    found += provenance(record, FIRST)
    what = "the resume of a complete record"
    expect(resume(first, record, **doubles), status, complete, what)
    kept(record, whole, what)
    bare = os.path.join(first, "bare")
    shutil.copytree(record, bare)
    for name in ORIGIN:
        drop(os.path.join(bare, name))
    before = tree(bare)
    what = "the resume of a complete record without the saved origin"
    expect(resume(first, bare, **doubles), status, complete, what)
    kept(bare, before, what)

    # Interrupted before the verdict was written, and once before a report was saved and with that
    # request then refused: the record is the one the first campaign writes.
    for name in ("record.txt", "meta.txt"):
        os.remove(os.path.join(record, name))
    what = "the resume of an interrupted campaign"
    expect(resume(first, record, **doubles), status, message(verdict), what)
    kept(record, whole, what)
    for name in ("record.txt", "meta.txt", os.path.join("klt", f"{FAILED_REQUEST}.json")):
        os.remove(os.path.join(record, name))
    expect(resume(first, record, MC_SELFTEST_FAIL=FAILED_REQUEST, **doubles), 1, message("INVALID", record),
           "the refused resume")
    what = "the resume after a refusal"
    expect(resume(first, record, **doubles), status, message(verdict), what)
    kept(record, whole, what)
    found += provenance(record, FIRST)

    # A campaign that a failed submission left INVALID is finished under the first campaign's origin.
    second = sandbox(tmp)
    expect(campaign(second, (1, "identical", collector)), 1, message("INVALID", one_record(second)),
           "the refused campaign")
    record = one_record(second)
    found += provenance(record, FIRST)
    expect(resume(second, record, **doubles), status, message(verdict), "the resume of an INVALID campaign")
    found += provenance(record, FIRST)

    # Without a verifiable origin nothing is submitted or written.
    orphan = os.path.join(first, "orphan")
    shutil.copytree(record, orphan)
    for bad in (bare, orphan):
        drop(os.path.join(bad, "record.txt"))
    request = os.path.join(orphan, "requests", f"{REPEATED_REQUEST}.json")
    origin = os.path.join(orphan, "origin.txt")
    with open(request, encoding="utf-8") as f:
        text = f.read()
    saved = ""
    if os.path.exists(origin):
        with open(origin, encoding="utf-8") as f:
            saved = f.read()
    for bad, spoil in ((bare, lambda: None),
                       (orphan, lambda: write(request, text + "* changed\n")),
                       (orphan, lambda: (write(request, text), write(origin, saved.replace(FIRST[1], LATER[1])))),
                       (orphan, lambda: (write(origin, saved), drop(os.path.join(orphan, "origin.sha256"))))):
        spoil()
        before = tree(bad)
        what = "the resume of an unfinished record without a verifiable origin"
        expect(resume(first, bad, **doubles), 1, refused, what)
        kept(bad, before, what)
    return found


# ---------------------------------------------------------------- collect.py guards

#: a stand-in for the pinned model file; every synthetic report claims its hash
MODEL_TEXT = "* stand-in for sm141064.ngspice (sim/mc/selftest.py)\n"
PINNED = "sha256:" + hashlib.sha256(MODEL_TEXT.encode()).hexdigest()
OTHER_DECK = "sha256:" + "f" * 64
N = 12                                   # samples per synthetic report
TYPICAL = ["typical", "diode_typical", "res_typical", "moscap_typical"]
STATISTICAL = ["statistical", "diode_typical", "res_typical", "moscap_typical"]
BOTH, GLOBAL_ONLY, MISMATCH_ONLY = (1, 1), (1, 0), (0, 1)
SPREAD = [1.0 + 0.001 * i for i in range(N)]  # small, but it moves
FLAT = [1.0] * N                              # nothing reached the devices
NO_GLOBAL = "not `statistical`: the MOS parameters that sw_stat_global scales"
ZERO = "zero variance"
#: (label, group, sections, switches, samples, what collect.py must say; [] = nothing)
GUARDS = [
    ("nominal: statistical, both switches on", "requests", STATISTICAL, BOTH, SPREAD, []),
    ("global-only control: statistical, spread", "ctl-global", STATISTICAL, GLOBAL_ONLY, SPREAD, []),
    ("mismatch-only control: statistical, spread", "ctl-mismatch", STATISTICAL, MISMATCH_ONLY, SPREAD, []),
    ("nominal: typical with both switches on, the first campaign", "requests", TYPICAL, BOTH, SPREAD, [NO_GLOBAL]),
    ("global-only control: typical, zero spread", "ctl-global", TYPICAL, GLOBAL_ONLY, FLAT, ["not `statistical`", ZERO]),
    ("global-only control: typical, a spread from elsewhere", "ctl-global", TYPICAL, GLOBAL_ONLY, SPREAD, [NO_GLOBAL]),
    ("global-only control: statistical, zero spread", "ctl-global", STATISTICAL, GLOBAL_ONLY, FLAT, [ZERO]),
    ("nominal: mismatch switch off", "requests", STATISTICAL, GLOBAL_ONLY, SPREAD,
     ["sw_stat_global,sw_stat_mismatch=(1, 0), expected (1, 1)"]),
    ("mismatch-only control: global switch on", "ctl-mismatch", STATISTICAL, BOTH, SPREAD, ["expected (0, 1)"]),
    ("nominal request: no netlist switches at all", "requests", STATISTICAL, None, SPREAD, ["sets sw_stat_global,sw_stat_mismatch=None"]),
]


def load_collect():
    """sim/mc/collect.py by path: sim/gpio-corners/ has a collect.py of its own."""
    spec = importlib.util.spec_from_file_location("mc_collect", COLLECT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def put_request(rec, group, stem, sections, switches):
    d = os.path.join(rec, group)
    os.makedirs(d, exist_ok=True)
    netlist = "* no statistics switch in this netlist\n"
    if switches is not None:
        netlist += f".param sw_stat_global={switches[0]} sw_stat_mismatch={switches[1]}\n"
    write(os.path.join(d, stem + ".sp"), netlist)
    write(os.path.join(d, stem + ".json"), json.dumps(
        {"corners": {"process": [{"name": sections[0], "sections": sections}]},
         "monte_carlo": {"n": N, "seed": 20261027, "vary": "both"}}))


def put_report(path, values, deck=PINNED, name="m", status="pass"):
    """A `klt sim` report of one measurement `name` with the given sample values, every corner
    `status`."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write(path, json.dumps({
        "provenance": {"deck": {"name": "sm141064.ngspice", "content_hash": deck}},
        "corners": [{"corner_id": f"statistical/novdd/25C/mc{i}", "status": status,
                     "measurements": [{"name": name, "value": v}]} for i, v in enumerate(values)]}))


def guard_cases(tmp):
    """Every request-level guard; returns the failures [(label, said, must say)]."""
    collect, bad = load_collect(), []
    for label, group, sections, switches, samples, must in GUARDS:
        rec = tempfile.mkdtemp(prefix="mc guard:", dir=tmp)
        put_request(rec, group, "vol_5v_25C", sections, switches)
        report = os.path.join(rec, "report.json")
        put_report(report, samples)
        said = (collect.check_request(rec, group, "vol_5v_25C")
                + collect.check_report(report, N) + collect.check_deck(report, PINNED))
        text = "\n".join(said)
        if [m for m in must if m not in text] or (not must and said):
            bad.append((label, said, must or "no problem"))
    rec = tempfile.mkdtemp(prefix="mc guard:", dir=tmp)
    put_request(rec, "requests", "vol_5v_25C", STATISTICAL, BOTH)
    report = os.path.join(rec, "report.json")
    put_report(report, SPREAD, deck=OTHER_DECK)
    said = collect.check_deck(report, PINNED)
    if "not the pinned model" not in "\n".join(said):
        bad.append(("report from another model deck", said, "not the pinned model"))
    return bad


def record(tmp, control_section, control_samples):
    """A synthetic record of one nominal request, pulldown_5v_25C, with both switch controls
    and the pinned model stand-in; returns (record dir, model dir)."""
    rec = tempfile.mkdtemp(prefix="mc record:", dir=tmp)
    model = os.path.join(rec, "model")
    os.makedirs(model)
    write(os.path.join(model, "sm141064.ngspice"), MODEL_TEXT)
    put_request(rec, "requests", REPEATED_REQUEST, STATISTICAL, BOTH)
    put_report(os.path.join(rec, "klt", REPEATED_REQUEST + ".json"), [3.0 + 0.01 * i for i in range(N)])
    put_request(rec, "ctl-global", REPEATED_REQUEST, control_section, GLOBAL_ONLY)
    put_report(os.path.join(rec, "control", "global", REPEATED_REQUEST + ".json"), control_samples)
    put_request(rec, "ctl-mismatch", REPEATED_REQUEST, STATISTICAL, MISMATCH_ONLY)
    put_report(os.path.join(rec, "control", "mismatch", REPEATED_REQUEST + ".json"),
               [3.0 + 0.0001 * i for i in range(N)])
    return rec, model


def run_collect(rec, model, yield_double, negative=None):
    """collect.main() on a record, as a nominal campaign or, with `negative` a KIND, as run.sh
    --negative calls it; in process. Returns (exit status, output)."""
    out = io.StringIO()
    argv, env = sys.argv, dict(os.environ)
    sys.argv = ["collect.py", rec, "--yield-cmd", f"{sys.executable} {yield_double}"]
    sys.argv += ["--negative", negative] if negative else []
    os.environ.clear()
    os.environ.update(env)
    os.environ["PDK_MODELDIR"] = model
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                rc = load_collect().main()
            except SystemExit as e:
                rc = e.code
    finally:
        sys.argv = argv
        os.environ.clear()
        os.environ.update(env)
    return rc, out.getvalue()


def record_cases(tmp):
    """Whole records through collect.main(); returns the failures [(label, found, expected)]."""
    yield_double = os.path.join(tmp, "yield-double.py")
    compile(YIELD, yield_double, "exec")  # a broken double must not pass for a collector fault
    write(yield_double, YIELD)
    big = [3.0 + 0.1 * i for i in range(N)]     # the global control's samples
    small = [3.0 + 0.0001 * i for i in range(N)]  # the mismatch control's
    bad = []

    def case(label, rec_model, refuse):
        rc, text = run_collect(*rec_model, yield_double)
        found = []
        if refuse:
            if rc == 0:
                found.append("exit 0: not refused")
            found += [f"message lacks {m!r}" for m in refuse if m not in text]
        elif rc != 0:
            found.append(f"exit {rc}")
        else:
            row = [l for l in open(os.path.join(rec_model[0], "table.md"), encoding="utf-8")
                   if REPEATED_REQUEST in l][0]
            want = [f" {statistics.pstdev(v):.3g} " for v in (big, small)] + [" global "]
            if row.split("|")[12:15] != want:
                found.append(f"control columns {row.split('|')[12:15]}, expected {want}")
        if found:
            bad.append((label, found, refuse or "exit 0 with the control columns"))

    case("valid record", record(tmp, STATISTICAL, big), [])
    case("global-only control over typical, zero spread", record(tmp, TYPICAL, [3.0] * N),
         ["ctl-global loads ['typical', ", ZERO])
    case("global-only control over typical, a spread from elsewhere", record(tmp, TYPICAL, big),
         [NO_GLOBAL])
    rec, model = record(tmp, STATISTICAL, big)
    shutil.rmtree(os.path.join(rec, "ctl-global"))
    shutil.rmtree(os.path.join(rec, "ctl-mismatch"))
    case("record without switch controls", (rec, model), ["no global-only control in the record"])
    case("global-only control on statistical, zero spread", record(tmp, STATISTICAL, [3.0] * N),
         [ZERO])
    rec, model = record(tmp, STATISTICAL, big)
    put_report(os.path.join(rec, "klt", REPEATED_REQUEST + ".json"), [3.0 + 0.01 * i for i in range(N)],
               deck=OTHER_DECK)
    case("nominal report from another model deck", (rec, model), ["not the pinned model"])
    case("pinned model not locatable", (rec, os.path.join(rec, "nowhere")),
         ["cannot locate the pinned model", "no report's deck hash was checked"])
    return bad


# ------------------------------------------- run.sh with the production collect.py

#: the generator double for a live sandbox: the groups' stems as the production generator names
#: them (a known-bad variant and a switch control keep their nominal stem), and n from the environment
LIVE_GEN = f'''import json, os, sys
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
switches, stems = (1, 1), ["{FAILED_REQUEST}", "{REPEATED_REQUEST}"]
if "--negative" in sys.argv:
    stems = [{{"rx": "{FAILED_REQUEST}", "pull": "{REPEATED_REQUEST}"}}[sys.argv[sys.argv.index("--negative") + 1]]]
elif "--control" in sys.argv:
    switches = {{"global": (1, 0), "mismatch": (0, 1)}}[sys.argv[sys.argv.index("--control") + 1]]
for stem in stems:
    with open(os.path.join(out, stem + ".sp"), "w") as f:
        f.write(".param sw_stat_global=%d sw_stat_mismatch=%d\\n" % switches)
    with open(os.path.join(out, stem + ".json"), "w") as f:
        json.dump({{"corners": {{"process": [{{"name": "statistical", "sections": ["statistical"]}}]}},
                   "monte_carlo": {{"n": int(os.environ["MC_SELFTEST_N"]), "seed": 20261027, "vary": "both"}}}}, f)
print("\\n".join(stems))
'''

#: the `klt` double for a live sandbox: a report of MC_SELFTEST_N spreading samples of the
#: measurement the deck's known-bad variant targets, naming the stand-in model deck or, for
#: MC_SELFTEST_FOREIGN's stem, another deck; klt 0.10's copy of the report in -o included.
#: MC_SELFTEST_REPORT shapes every report: "miss" holds every sample outside its limits (a
#: known-bad campaign whose rows must fail), "flat" holds it constant (the switches never
#: reached the devices), "broken" is not JSON (a report the collector cannot read)
LIVE_KLT = f'''#!{sys.executable}
import json, os, sys
args = sys.argv[1:]
if args[0] == "--version":
    print("klt 0.0.0 (sim/mc/selftest.py double)"); sys.exit(0)
if args[0] == "yield":
    sys.exit(0)
if args[0] != "sim":
    sys.exit(f"klt double: unexpected arguments: {{args}}")
stem = args[1][:-5] if args[1].endswith(".json") else args[1]
art = args[args.index("-o") + 1] if "-o" in args else "."
os.makedirs(art, exist_ok=True)
deck = "{OTHER_DECK}" if stem == os.environ.get("MC_SELFTEST_FOREIGN") else "{PINNED}"
name = "hyst" if stem.startswith("xfer") else "r_pulldown"
shape = os.environ.get("MC_SELFTEST_REPORT")
def value(i):
    if shape == "miss":
        return -(3.0 + 0.01 * i)
    return 3.0 if shape == "flat" else 3.0 + 0.01 * i
report = {{"provenance": {{"deck": {{"name": "sm141064.ngspice", "content_hash": deck}}}},
          "corners": [{{"corner_id": f"statistical/novdd/25C/mc{{i}}", "status": "pass",
                       "measurements": [{{"name": name, "value": value(i)}}]}}
                      for i in range(int(os.environ["MC_SELFTEST_N"]))]}}
text = "{{ not a report" if shape == "broken" else json.dumps(report)
print(text)
with open(os.path.join(art, "report.json"), "w") as f:
    f.write(text + "\\n")
'''

#: (KIND, collector status run.sh's --negative sees, exit status, what it must say, what it must
#: not). Only the status that means the control's own failure is it failing as it must: 3 for rx
#: and pull, a known-bad row missing its limit; 1 for nostat, its refusal. 0 is a control that
#: did not fail. Every other status voids it: for rx and pull 1 is a refusal for another reason
#: or a crash, and 2 is no pinned model
NEGATIVE = (
    ("rx", 3, 1, "negative control rx failed as it must", "void"),
    ("rx", 0, 0, "NEGATIVE CONTROL rx DID NOT FAIL", "failed as it must"),
    ("rx", 1, 2, "negative control rx is void", "failed as it must"),
    ("rx", 2, 2, "negative control rx is void", "failed as it must"),
    ("rx", 4, 2, "negative control rx is void", "failed as it must"),
    ("pull", 3, 1, "negative control pull failed as it must", "void"),
    ("pull", 1, 2, "negative control pull is void", "failed as it must"),
    ("nostat", 1, 1, "negative control nostat failed as it must", "void"),
    ("nostat", 0, 0, "NEGATIVE CONTROL nostat DID NOT FAIL", "failed as it must"),
    ("nostat", 3, 2, "negative control nostat is void", "failed as it must"),
    ("nostat", 2, 2, "negative control nostat is void", "failed as it must"),
)
#: the same with the production collect.py deciding the status itself:
#: (KIND, label, the doubles' shape, exit status, what it must say, what it must not)
LIVE_NEGATIVE = (
    ("rx", "rows miss their limits", {"MC_SELFTEST_REPORT": "miss"}, 1,
     ["negative control rx failed as it must", "collect: row misses target"], ["void", "DID NOT FAIL"]),
    ("pull", "rows miss their limits", {"MC_SELFTEST_REPORT": "miss"}, 1,
     ["negative control pull failed as it must", "collect: row misses target"], ["void", "DID NOT FAIL"]),
    ("rx", "no row misses its limit", {}, 0, ["NEGATIVE CONTROL rx DID NOT FAIL"], ["failed as it must", "void"]),
    ("nostat", "zero variance", {"MC_SELFTEST_REPORT": "flat"}, 1,
     ["negative control nostat failed as it must", ZERO], ["void", "DID NOT FAIL"]),
    ("nostat", "a spread", {}, 0, ["NEGATIVE CONTROL nostat DID NOT FAIL"], ["failed as it must", "void"]),
    ("rx", "a report from another model deck", {"MC_SELFTEST_FOREIGN": FAILED_REQUEST}, 2,
     ["negative control rx is void", "not the pinned model", "a refusal for another reason"], ["failed as it must"]),
    ("rx", "a report the collector cannot read", {"MC_SELFTEST_REPORT": "broken"}, 2,
     ["negative control rx is void", "Traceback", "a refusal for another reason"], ["failed as it must"]),
)


def live_sandbox(tmp, model):
    """A live sandbox whose check_env.sh stub names `model` as PDK_MODELDIR; returns its root and
    the doubles every start() of it needs. The root has no space: KLT_SIM and KLT_YIELD name
    programs in it, and run.sh splits those variables on whitespace."""
    root = sandbox(tmp, prefix="mc-selftest:", live=True)
    return root, {"KLT_SIM": os.path.join(root, "bin", "klt"), "KLT_YIELD": os.path.join(root, "bin", "yield.py"),
                  "MC_SELFTEST_MODEL": model, "MC_SELFTEST_N": str(N)}


def judged(proc, status, says, silent=()):
    """Ways a finished run.sh misses the exit status, the lines it must print and the lines it
    must not print; empty list = none."""
    out = proc.stdout + proc.stderr
    found = [] if proc.returncode == status else [f"exit {proc.returncode}, expected {status}"]
    found += [f"does not say {s!r}" for s in says if s not in out]
    found += [f"says {s!r}" for s in silent if s in out]
    return found


def live_cases(tmp):
    """The production run.sh with the production collect.py; returns the failures
    [(label, found, expected)]."""
    bad, foreign = [], f"collect: FAIL: {{}}: provenance.deck.content_hash is {OTHER_DECK!r}, not the pinned model"
    model = tempfile.mkdtemp(prefix="mc-selftest-model:", dir=tmp)
    write(os.path.join(model, "sm141064.ngspice"), MODEL_TEXT)

    def case(label, proc, status, says, silent=()):
        found = judged(proc, status, says, silent)
        if found:
            bad.append((label, found, f"exit {status} and say {says}"))

    root, cmd = live_sandbox(tmp, model)
    case("every report on the pinned model", start(root, (), FIRST, **cmd), 0, [message("PASS")])
    root, cmd = live_sandbox(tmp, model)
    proc = start(root, (), FIRST, MC_SELFTEST_FOREIGN=FAILED_REQUEST, **cmd)
    case("a nominal report from another model deck", proc, 1,
         [message("INVALID", one_record(root)), foreign.format(FAILED_REQUEST)])
    root, cmd = live_sandbox(tmp, os.path.join(model, "nowhere"))
    proc = start(root, (), FIRST, **cmd)
    case("pinned model not locatable", proc, 1,
         [message("INVALID", one_record(root)), "cannot locate the pinned model", "no report's deck hash was checked"])

    # --resume submits only the requests without a report and collects the rest as they are, so a
    # report from another model deck that is already in the record must be refused on resume.
    root, cmd = live_sandbox(tmp, model)
    case("the campaign that is resumed", start(root, (), FIRST, **cmd), 0, [message("PASS")])
    record = one_record(root)
    drop(os.path.join(record, "record.txt"))
    put_report(os.path.join(record, "klt", REPEATED_REQUEST + ".json"), [3.0 + 0.01 * i for i in range(N)],
               deck=OTHER_DECK)
    case("resume of a record with a report from another model deck", resume(root, record, **cmd), 1,
         [message("INVALID", record), foreign.format(REPEATED_REQUEST)])
    return bad


def negative_cases(tmp):
    """run.sh --negative, rx, pull and nostat, against the collector statuses and then with the
    production collect.py; returns the failures [(label, found, expected)]."""
    bad = []
    for kind, rc, status, says, silent in NEGATIVE:
        proc = start(sandbox(tmp), ["--negative", kind], FIRST, MC_SELFTEST_COLLECT_RC=str(rc))
        found = judged(proc, status, [says], [silent])
        if found:
            bad.append((f"negative control {kind}, collector status {rc}", found, f"exit {status}, say {says!r}"))
    # the production collector, which decides the status itself
    model = tempfile.mkdtemp(prefix="mc-selftest-model:", dir=tmp)
    write(os.path.join(model, "sm141064.ngspice"), MODEL_TEXT)
    for kind, label, shape, status, says, silent in LIVE_NEGATIVE:
        root, cmd = live_sandbox(tmp, model)
        proc = start(root, ["--negative", kind], FIRST, **shape, **cmd)
        found = judged(proc, status, says, silent)
        if found:
            bad.append((f"negative control {kind}: {label}", found, f"exit {status}, say {says}"))
    # with no model to hash the production collector exits 2, which is not the control failing
    root, cmd = live_sandbox(tmp, "/mc-selftest-no-model")
    found = judged(start(root, ["--negative", "rx"], FIRST, **cmd), 2,
                   ["negative control rx is void", "cannot locate the pinned model"], ["failed as it must"])
    if found:
        bad.append(("negative control, pinned model not locatable", found, "exit 2, void, not counted"))
    return bad


#: a `klt yield` that refuses outright, for the refusal that names it
YIELD_FAILS = "import sys\nsys.exit('klt yield double: refusing')\n"
#: the known-bad variant's draw: every sample outside the yield double's limits
MISS = [-3.0 - 0.01 * i for i in range(N)]


def known_bad(tmp):
    """A synthetic record of run.sh --negative rx's one request, xfer_5v_25C: the known-bad
    variant alone, its netlist and request in requests/ and its draw of `hyst` in klt/, with the
    pinned model stand-in; returns (record dir, model dir)."""
    rec = tempfile.mkdtemp(prefix="mc negative:", dir=tmp)
    model = os.path.join(rec, "model")
    os.makedirs(model)
    write(os.path.join(model, "sm141064.ngspice"), MODEL_TEXT)
    put_request(rec, "requests", FAILED_REQUEST, STATISTICAL, BOTH)
    put_report(os.path.join(rec, "klt", FAILED_REQUEST + ".json"), MISS, name="hyst")
    return rec, model


def negative_record_cases(tmp):
    """Known-bad records through collect.main() with --negative, each spoiled its own way; returns
    the failures [(label, found, expected)]. For rx only a row missing its limit is 3, and for
    nostat only a problem is 1: every other refusal is 1, which run.sh voids for rx."""
    yield_double = os.path.join(tmp, "negative-yield-double.py")
    compile(YIELD, yield_double, "exec")  # a broken double must not pass for a collector fault
    write(yield_double, YIELD)
    yield_fails = os.path.join(tmp, "negative-yield-fails.py")
    compile(YIELD_FAILS, yield_fails, "exec")
    write(yield_fails, YIELD_FAILS)
    bad = []

    def draw(rec):
        return os.path.join(rec, "klt", FAILED_REQUEST + ".json")

    def case(label, kind, status, must, spoil=lambda rec: None, double=yield_double,
             model_of=lambda rec, model: model, **env):
        rec, model = known_bad(tmp)
        spoil(rec)
        for k, v in env.items():
            os.environ[k] = v
        try:
            rc, text = run_collect(rec, model_of(rec, model), double, kind)
        finally:
            for k in env:
                del os.environ[k]
        found = [] if rc == status else [f"exit {rc}, expected {status}"]
        found += [f"message lacks {m!r}" for m in must if m not in text]
        if found:
            bad.append((label, found, f"exit {status}, say {must}"))

    def redraw(values, **what):
        return lambda rec: put_report(draw(rec), values, name="hyst", **what)

    def variant(rec):
        put_report(os.path.join(rec, "negative", FAILED_REQUEST + ".json"), MISS, name="hyst")

    case("rows miss their limits", "rx", 3, ["row misses target"])
    case("no row misses its limit", "rx", 0, [], spoil=redraw(SPREAD))
    case("request loads typical", "rx", 1, [NO_GLOBAL],
         spoil=lambda rec: put_request(rec, "requests", FAILED_REQUEST, TYPICAL, BOTH))
    case("report of too few samples", "rx", 1, ["samples, expected"], spoil=redraw(SPREAD[:-1]))
    case("report with an errored corner", "rx", 1, ["errored"], spoil=redraw(MISS, status="error"))
    case("report with a non-finite sample", "rx", 1, ["non-finite"], spoil=redraw(MISS[:-1] + [None]))
    case("report with zero variance", "rx", 1, [ZERO], spoil=redraw(FLAT))
    case("report from another model deck", "rx", 1, ["not the pinned model"], spoil=redraw(MISS, deck=OTHER_DECK))
    case("klt yield fails", "rx", 1, ["klt yield failed"], double=yield_fails)
    case("known-bad control not detected", "rx", 1, ["must be detected"], spoil=variant, MC_SELFTEST_VERDICT="not_detected")
    case("yield-samples fails", "rx", 1, ["yield-samples failed"], spoil=variant, MC_SELFTEST_SAMPLES_FAIL="1")
    case("pinned model not locatable", "rx", 2, ["cannot locate the pinned model"],
         model_of=lambda rec, model: os.path.join(rec, "nowhere"))
    case("nostat: zero variance", "nostat", 1, [ZERO, "collect: refused"], spoil=redraw(FLAT))
    case("nostat: a spread", "nostat", 0, [], spoil=redraw(SPREAD))
    return bad


def main():
    bad, held, resumed, failures = [], {v: [] for v in VERDICTS}, [], 0
    with tempfile.TemporaryDirectory() as tmp:
        for case in itertools.product(SUBMISSION, REPEAT, COLLECTOR):
            root = sandbox(tmp)
            proc = campaign(root, case)
            found = problems(root, case, proc)
            if found:
                bad.append((case, proc, found))
            else:
                held[expected(case)[0]].append(case)
        for collector, verdict, status in COMPLETE:
            found = check_resume(tmp, collector, verdict, status)
            print(("FAIL" if found else "ok") + f" [resume {verdict}]: " + ("; ".join(found) if found else
                  "a complete, an interrupted, a refused and an INVALID campaign each resume as they must"))
            resumed += found
        guards = guard_cases(tmp)
        for label, said, must in guards:
            print(f"FAIL [guard: {label}]: collect.py must say {must!r}, it said {said!r}")
        if not guards:
            print(f"ok [guard]: {len(GUARDS) + 1} request shapes are judged by collect.py as they must be")
        failures += len(guards)

        records = record_cases(tmp)
        for label, found, must in records:
            print(f"FAIL [record: {label}]: expected {must!r}: " + "; ".join(found))
        if not records:
            print("ok [record]: 7 records through collect.main(): the valid one passes with the control "
                  "columns, the six others are refused naming the cause")
        failures += len(records)
        live = live_cases(tmp)
        for label, found, must in live:
            print(f"FAIL [live: {label}]: expected {must}: " + "; ".join(found))
        if not live:
            print("ok [live]: run.sh and collect.py together, PDK_MODELDIR absent from the caller's environment: "
                  "5 campaigns: every deck hash is checked on a cold start and on a resume, a report from another "
                  "deck is refused naming the hash, and a model that cannot be located is refused, not skipped")
        failures += len(live)
        negative = negative_cases(tmp)
        for label, found, must in negative:
            print(f"FAIL [negative: {label}]: expected {must}: " + "; ".join(found))
        if not negative:
            print(f"ok [negative]: {len(NEGATIVE) + len(LIVE_NEGATIVE) + 1} runs of run.sh --negative: for rx and pull only "
                  "collector status 3 (a row misses its limit) fails as it must and for nostat only 1 (refused), 0 did "
                  "not fail, and every other status voids the control, exit 2 -- with the double, and with collect.py: "
                  "rows that miss their limits are counted, rows that do not are not, a foreign deck, an unreadable "
                  "report and no model void it, and nostat's zero variance is counted")
        failures += len(negative)
        negative_records = negative_record_cases(tmp)
        for label, found, must in negative_records:
            print(f"FAIL [negative record: {label}]: expected {must}: " + "; ".join(found))
        if not negative_records:
            print("ok [negative record]: 14 known-bad records through collect.main(): for rx a row missing its limit "
                  "is exit 3, no row missing is 0, and a bad request, a bad report, a foreign deck, a yield failure, "
                  "an undetected control and no model are refused; for nostat zero variance is the refusal")
        failures += len(negative_records)
    for case, proc, found in bad:
        print(f"FAIL [{describe(case)}]: " + "; ".join(found))
        print(f"---- output ----\n{proc.stdout}{proc.stderr}", end="")
    for verdict in VERDICTS:
        if not held[verdict]:
            continue
        cases = held[verdict]
        which = (f"1 combination ({describe(cases[0])})" if len(cases) == 1
                 else f"{len(cases)} combinations, every submission, repeat and collector status other than "
                      f"the PASS and ROWS_FAIL ones")
        print(f"ok [{verdict}]: {which}: exit {expected(cases[0])[1]}, record.txt result={verdict}, "
              f"terminal message {message(verdict)!r}")
    if bad or resumed or failures:
        if bad:
            print(f"selftest: {len(bad)} of {len(bad) + sum(len(c) for c in held.values())} mc campaign-verdict "
                  f"cases fail")
        if resumed:
            print(f"selftest: {len(resumed)} mc resume case(s) fail")
        if failures:
            print(f"selftest: {failures} mc guard, record, live, negative or negative-record cases fail")
        return 1
    print("selftest: all mc campaign-verdict, resume, guard, record, live, negative and negative-record cases pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
