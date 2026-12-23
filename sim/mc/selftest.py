#!/usr/bin/env python3
"""Verdict test for the last block of run.sh, and guard test for collect.py -- no test framework.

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
pulldown_5v_25C, the one run.sh repeats), one per negative control and one per switch control,
each as a netlist and a request of the shape run.sh reads into its record header; collect.py,
which exits with the status the case names; and one klt standing in for both KLT_SIM and
KLT_YIELD, which answers the start-up probe, prints a one-corner report per request, refuses the
request the case names as the failed submission, and moves the reported value between two
submissions of the same request when the case asks for a repeat that is not identical.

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
refused naming the hash.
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
CASES = list(itertools.product(SUBMISSION, REPEAT, COLLECTOR))

CHECK_ENV = '''#!/usr/bin/env bash
echo "PDK_MODELDIR=/mc-selftest-model"
echo "OPEN_PDKS=mc-selftest"
echo "VARIANT=gf180mcuD"
echo "NGSPICE_VERSION=ngspice-42"
'''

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
#: from the report's own samples, every measurement passing
YIELD = '''import json, statistics, sys
rep = json.load(open(sys.argv[2]))
names = {}
for c in rep["corners"]:
    for m in c["measurements"]:
        names.setdefault(m["name"], []).append(m["value"])
print(json.dumps({"measurements": [
    {"name": n, "unit": "V", "n": len(vs), "limits": {"min": 0.0, "max": 1e9, "target_yield": 0.98},
     "distribution": {"mean": statistics.mean(vs), "stddev": statistics.pstdev(vs)},
     "yield": {"empirical": {"estimate": 1.0,
                             "confidence_interval": {"low": 0.98, "high": 1.0}}},
     "capability": {"cpk": 1.0}, "sample_size": {"verdict": "sufficient"},
     "source_corners": ["statistical/novdd/25C"], "status": "pass"} for n, vs in names.items()]}))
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
    write(os.path.join(root, "sim", "mc", "collect.py"), COLLECT_DOUBLE)
    write(os.path.join(root, "bin", "klt"), KLT, executable=True)
    shutil.copy2(RUN, os.path.join(root, "sim", "mc", "run.sh"))
    return root


def campaign(root, case):
    """Cold-start the copied run.sh with the doubles set to the three statuses of a case;
    returns the finished process."""
    submission, repeat, collector = case
    env = dict(os.environ, KLT_SIM="mc_selftest_klt", KLT_YIELD="mc_selftest_klt",
               MC_SELFTEST_KLT=os.path.join(root, "bin", "klt"),
               MC_SELFTEST_COLLECT_RC=str(collector), MC_SELFTEST_REPEAT=repeat)
    if submission:
        env["MC_SELFTEST_FAIL"] = FAILED_REQUEST
    # run.sh splits its command variables into words. Give it a single function
    # name and let that function invoke the double by its quoted absolute path.
    launch = '''mc_selftest_klt() { "$MC_SELFTEST_KLT" "$@"; }
export -f mc_selftest_klt
exec bash sim/mc/run.sh
'''
    return subprocess.run(["bash", "-c", launch], cwd=root, env=env,
                          capture_output=True, text=True, check=False)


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


def verdict_cases(tmp):
    """Every campaign case: (failures [(case, proc, problems)], cases held per verdict)."""
    bad, held = [], {v: 0 for v in VERDICTS}
    for case in CASES:
        root = sandbox(tmp)
        proc = campaign(root, case)
        found = problems(root, case, proc)
        if found:
            bad.append((case, proc, found))
        else:
            held[expected(case)[0]] += 1
    return bad, held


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


def put_report(path, values, deck=PINNED):
    """A `klt sim` report of one measurement `m` with the given sample values."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write(path, json.dumps({
        "provenance": {"deck": {"name": "sm141064.ngspice", "content_hash": deck}},
        "corners": [{"corner_id": f"statistical/novdd/25C/mc{i}", "status": "pass",
                     "measurements": [{"name": "m", "value": v}]} for i, v in enumerate(values)]}))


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


def run_collect(rec, model, yield_double):
    """collect.main() on a record, in process; returns (exit status, output)."""
    out = io.StringIO()
    argv, env = sys.argv, dict(os.environ)
    sys.argv = ["collect.py", rec, "--yield-cmd", f"{sys.executable} {yield_double}"]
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
    return bad


def main():
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        bad, held = verdict_cases(tmp)
        for case, proc, found in bad:
            print(f"FAIL [{describe(case)}]: " + "; ".join(found))
            print(f"---- output ----\n{proc.stdout}{proc.stderr}", end="")
        for verdict in VERDICTS:
            if not held[verdict]:
                continue
            first = next(c for c in CASES if expected(c)[0] == verdict)
            which = (f"1 combination ({describe(first)})" if held[verdict] == 1
                     else f"{held[verdict]} combinations, every submission, repeat and collector status other than "
                          f"the PASS and ROWS_FAIL ones")
            print(f"ok [{verdict}]: {which}: exit {expected(first)[1]}, record.txt result={verdict}, "
                  f"terminal message {message(verdict)!r}")
        if bad:
            failures += len(bad)
            print(f"FAIL: {len(bad)} of {len(CASES)} mc campaign-verdict cases fail")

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
            print("ok [record]: 6 records through collect.main(): the valid one passes with the control "
                  "columns, the five others are refused naming the cause")
        failures += len(records)
    if failures:
        print(f"selftest: {failures} mc campaign-verdict, guard or record cases fail")
        return 1
    print("selftest: all mc campaign-verdict, guard and record cases pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
