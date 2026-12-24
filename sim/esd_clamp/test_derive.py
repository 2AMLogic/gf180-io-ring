"""Replay the archived ESD clamp reports with python3 -I sim/esd_clamp/test_derive.py.

NegativeControlTest cold-starts the production run.sh --bad-model-path with a klt double:
exit 1 only when klt refuses the request for the PDK root run.sh made up, exit 3 when klt
accepts it, exit 2 when the control is void (a crash, a refusal for another reason).
"""

import copy
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "records" / "20261023T172346Z"
SPEC = HERE.parent.parent / "spec" / "io-ring.md"


class DeriveTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        with gzip.open(ARCHIVE / "report_cap.json.gz", "rt") as stream:
            self.cap = json.load(stream)
        self.corners = self.cap["corners"]
        self.zero = next(
            c for c in self.corners if c["corner_id"] == "typical/0.000V/-40C"
        )
        self.unlabeled = copy.deepcopy(self.zero)
        del self.unlabeled["supply_v"]
        self.unlabeled.update(corner_id="typical/novdd/-40C", status="error")
        for measurement in self.unlabeled["measurements"]:
            measurement["value"] = -0.0001

    def derive(self, case, corners=None):
        cap = ARCHIVE / "report_cap.json.gz"
        if corners is not None:
            cap = self.work / "cap.json"
            cap.write_text(json.dumps({**self.cap, "corners": corners}))
        return subprocess.run(
            [
                sys.executable,
                "-I",
                HERE / "esd_clamp.py",
                "derive",
                "--fwd",
                ARCHIVE / "report_fwd.json.gz",
                "--leak",
                ARCHIVE / "report_leak.json.gz",
                "--cap",
                cap,
                "--grid",
                ARCHIVE / "grid.json",
                "--out",
                self.work / case,
            ],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_row_order(self):
        baseline = self.derive("original")
        self.assertEqual(baseline.returncode, 0, baseline.stderr)
        expected = json.loads((ARCHIVE / "summary.json").read_text())
        self.assertEqual(
            json.loads((self.work / "original/summary.json").read_text()), expected
        )
        record = (self.work / "original/record.md").read_bytes()
        for case, corners in [
            ("first", [self.unlabeled] + self.corners),
            ("last", self.corners + [self.unlabeled]),
        ]:
            with self.subTest(case=case):
                result = self.derive(case, corners)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    json.loads((self.work / case / "summary.json").read_text()),
                    expected,
                )
                self.assertEqual((self.work / case / "record.md").read_bytes(), record)

    def test_required_bias(self):
        self.corners.remove(self.zero)
        self.corners.append(self.unlabeled)
        missing = self.derive("missing", self.corners)
        self.assertEqual(missing.returncode, 1)
        self.assertIn("cap: missing corner ('typical', -40, 0.0)", missing.stderr)

        # A small bias offset still matches the required zero-bias corner.
        self.zero["supply_v"]["vr"] = 5e-10
        self.corners.append(self.zero)
        near_zero = self.derive("near_zero", self.corners)
        self.assertEqual(near_zero.returncode, 0, near_zero.stderr)
        self.assertEqual(
            (self.work / "near_zero/summary.json").read_bytes(),
            (ARCHIVE / "summary.json").read_bytes(),
        )

        self.zero["status"] = "error"
        failed = self.derive("failed", self.corners)
        self.assertEqual(failed.returncode, 1)
        self.assertIn("cap: corner ('typical', -40, 0.0) status 'error'", failed.stderr)


CHECK_ENV = """#!/usr/bin/env bash
echo "PDK_MODELDIR=$PWD/model/libs.tech/ngspice"
echo "OPEN_PDKS=esd-selftest-pin"
echo "VARIANT=gf180mcuD"
echo "NGSPICE_VERSION=ngspice-42"
"""

#: the `klt` double: ESD_SELFTEST_KLT names how the dry-run of the bad request ends. "reject"
#: is how the real klt ends it on the pinned toolchain (issue #292): exit 1, an error envelope
#: on stderr naming the PDK root the request carries; klt 0.8.0 prints a warning line first.
KLT_DOUBLE = r'''#!/usr/bin/env python3
import json, os, sys
request = json.load(open(sys.argv[2]))
models = request["models"]
root = models.get("pdk_root") or ""
shape = os.environ["ESD_SELFTEST_KLT"]

def envelope(command, message):
    print(json.dumps({"schema_version": 1, "error": {"command": command, "message": message}}, indent=2),
          file=sys.stderr)

NOT_FOUND = "no supported-layout PDK install providing variant %r was found. Searched, in order: --pdk-root flag (%s)"
if shape == "reject-with-warning":
    print("klt: warning: 2 installs provide PDK variant %r" % models["pdk"], file=sys.stderr)
if shape in ("reject", "reject-with-warning"):
    envelope("sim", NOT_FOUND % (models["pdk"], root))
    sys.exit(1)
if shape == "wrong-root":
    envelope("sim", NOT_FOUND % (models["pdk"], "/nowhere"))
    sys.exit(1)
if shape == "other-refusal":
    envelope("sim", "invalid request: measurements[0]: unknown key")
    sys.exit(1)
if shape == "accept":
    print(json.dumps({"status": "valid"}))
    sys.exit(0)
if shape == "crash":
    print("klt double: simulated harness crash", file=sys.stderr)
    sys.exit(127)
if shape == "plain-text":
    print("klt: Error: could not validate the request", file=sys.stderr)
    sys.exit(1)
sys.exit("klt double: unknown ESD_SELFTEST_KLT " + shape)
'''

#: (how the double ends the dry-run, exit status of run.sh, what it must say, what it must not)
NEGATIVE = (
    ("reject", 1, ("negative control rejected as expected", "--pdk-root flag ("), ("void", "accepted")),
    ("reject-with-warning", 1, ("negative control rejected as expected",), ("void", "accepted")),
    ("accept", 3, ("negative control was accepted",), ("rejected as expected", "void")),
    ("crash", 2, ("is void", "without an error envelope"), ("rejected as expected", "accepted")),
    ("plain-text", 2, ("is void", "without an error envelope"), ("rejected as expected", "accepted")),
    ("other-refusal", 2, ("is void", "another reason than the seeded bad PDK root"), ("rejected as expected", "accepted")),
    ("wrong-root", 2, ("is void", "another reason than the seeded bad PDK root"), ("rejected as expected", "accepted")),
)


class NegativeControlTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        bench = self.root / "sim" / "esd_clamp"
        bench.mkdir(parents=True)
        for name in ("run.sh", "esd_clamp.py"):
            shutil.copy2(HERE / name, bench / name)
        check_env = self.root / "sim" / "check_env.sh"
        check_env.write_text(CHECK_ENV)
        check_env.chmod(0o755)
        (self.root / "spec").mkdir()
        shutil.copy2(SPEC, self.root / "spec" / SPEC.name)
        klt = self.root / "bin" / "klt"
        klt.parent.mkdir()
        klt.write_text(KLT_DOUBLE)
        klt.chmod(0o755)

    def control(self, shape):
        env = dict(os.environ, PATH=str(self.root / "bin") + os.pathsep + os.environ["PATH"],
                   ESD_SELFTEST_KLT=shape)
        env.pop("KLT_SIM_BACKEND", None)
        return subprocess.run(
            [str(self.root / "sim" / "esd_clamp" / "run.sh"), "--bad-model-path"],
            cwd=self.root, env=env, capture_output=True, text=True, check=False,
        )

    def test_verdicts(self):
        for shape, status, says, silent in NEGATIVE:
            with self.subTest(shape=shape):
                result = self.control(shape)
                out = result.stdout + result.stderr
                self.assertEqual(result.returncode, status, out)
                for text in says:
                    self.assertIn(text, out)
                for text in silent:
                    self.assertNotIn(text, out)


if __name__ == "__main__":
    unittest.main()
