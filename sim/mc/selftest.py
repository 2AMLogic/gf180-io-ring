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
"""
import itertools
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(HERE, "run.sh")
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
echo "PDK_MODELDIR=/mc-selftest-model"
echo "OPEN_PDKS=${MC_SELFTEST_PIN:-%s}"
echo "VARIANT=gf180mcuD"
echo "NGSPICE_VERSION=ngspice-42"
''' % FIRST[2]

GEN = f'''import os, sys
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
if "--negative" in sys.argv:
    stems = ["neg_" + sys.argv[sys.argv.index("--negative") + 1]]
else:
    stems = ["{FAILED_REQUEST}", "{REPEATED_REQUEST}"]
for stem in stems:
    with open(os.path.join(out, stem + ".json"), "w") as f:
        f.write("{{}}\\n")
print("\\n".join(stems))
'''

COLLECT = '''import os, sys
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


def write(path, text, executable=False):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    if executable:
        os.chmod(path, 0o755)


def sandbox(tmp):
    """A repository lookalike for one campaign: the production run.sh copied byte for byte to
    sim/mc/, a stand-in design/gpio.spice and the doubles. Returns its root."""
    # Exercise both shell word splitting (space) and PATH splitting (colon).
    root = tempfile.mkdtemp(prefix="mc selftest:", dir=tmp)
    for rel in ("design", "sim", "sim/mc", "bin"):
        os.makedirs(os.path.join(root, rel))
    write(os.path.join(root, "design", "gpio.spice"), "* stand-in for design/gpio.spice\n")
    write(os.path.join(root, "sim", "check_env.sh"), CHECK_ENV, executable=True)
    write(os.path.join(root, "sim", "mc", "gen_requests.py"), GEN)
    write(os.path.join(root, "sim", "mc", "collect.py"), COLLECT)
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
    and with the doubles set as named; returns the finished process."""
    env = dict(os.environ, KLT_SIM="mc_selftest_klt", KLT_YIELD="mc_selftest_klt",
               MC_SELFTEST_KLT=os.path.join(root, "bin", "klt"),
               MC_SELFTEST_COMMIT=when[1], MC_SELFTEST_STAMP=when[0], MC_SELFTEST_PIN=when[2], **doubles)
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

    def one(root):
        records = os.path.join(root, "sim", "mc", "records")
        return os.path.join(records, os.listdir(records)[0])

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
    record = one(first)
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
    expect(campaign(second, (1, "identical", collector)), 1, message("INVALID", one(second)),
           "the refused campaign")
    record = one(second)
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


def main():
    bad, held, resumed = [], {v: [] for v in VERDICTS}, []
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
    if bad or resumed:
        if bad:
            print(f"selftest: {len(bad)} of {len(bad) + sum(len(c) for c in held.values())} mc campaign-verdict "
                  f"cases fail")
        if resumed:
            print(f"selftest: {len(resumed)} mc resume case(s) fail")
        return 1
    print("selftest: all mc campaign-verdict and resume cases pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
