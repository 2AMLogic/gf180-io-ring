#!/usr/bin/env python3
"""Exercise the corner runner and collector against recorded results without a fleet."""
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
REPLAY = HERE / "records/20261028T182957Z/klt"


def script(path, body):
    path.write_text("#!/usr/bin/env bash\nset -eu\n" + body)
    path.chmod(0o755)


def check(root):
    sim = root / "sim"
    bench = sim / HERE.name
    bench.mkdir(parents=True)
    for name in ("run.sh", "gen_requests.py", "collect.py"):
        (bench / name).symlink_to(HERE / name)
    (sim / "gpio_common.py").symlink_to(HERE.parent / "gpio_common.py")
    for name in ("design", "spec"):
        (root / name).symlink_to(HERE.parents[1] / name)
    (sim / "check_env.sh").symlink_to(HERE.parent / "check_env.sh")
    (sim / "pdk.json").write_text(json.dumps({"variant": "gf180mcuD"}))
    (sim / "toolchain.json").write_text(json.dumps({
        "open_pdks": "test", "ngspice_min_major": 42, "python_min": "3.9"}))
    lib = root / "pdk/volare/gf180mcu/versions/test/gf180mcuD/libs.tech/ngspice/sm141064.ngspice"
    lib.parent.mkdir(parents=True)
    lib.touch()
    script(root / "ngspice", "echo ngspice-42\n")
    script(root / "date", "echo 20000101T000000Z\n")
    script(root / "klt", """echo "$*" >> calls
if [[ $1 == --version ]]; then echo 'klt test'; exit 0; fi
if [[ $2 == --dry-run ]]; then exit 0; fi
if [[ -f refusal ]]; then cat refusal >&2; exit 1; fi
cat "$REPLAY/$(basename "${!#}")"
""")
    env = dict(os.environ, PATH=f"{root}{os.pathsep}{os.environ['PATH']}", KLT_CLIENT="klt",
               REPLAY=str(REPLAY), TMPDIR=str(root), PDK_ROOT="pdk")

    def run(*args, status=0):
        proc = subprocess.run([bench / "run.sh", *args], cwd=root, env=env,
                              text=True, capture_output=True, check=False)
        assert proc.returncode == status, (args, proc.returncode, proc.stdout, proc.stderr)

    calls = root / "calls"
    records = bench / "records"
    for args in (("--only", "esd_rail_release", "--dry-run"), ("--probe", "extra"),
                 ("--dry-run", "--only", "esd_pad"), ("--resume", ".", "--dry-run"),
                 ("--only", "esd.rail"), ("--only", "unknown"), ("--only", ""), ("",)):
        run(*args, status=2)
    assert not records.exists() and not calls.exists()

    run("--dry-run")
    dry_calls = calls.read_text().splitlines()
    assert dry_calls and all(c.startswith("sim --dry-run ") for c in dry_calls)
    assert any(c.endswith("/esd_rail_release.json") for c in dry_calls)
    assert not records.exists()

    # Repeated capacity refusals must survive the final successful resume.
    refusal = root / "refusal"
    refusal.write_text("first capacity refusal\n")
    run("--only", "esd_pad", status=1)
    record = records / "20000101T000000Z"
    assert (record / "requests.list").read_text() == "esd_pad\n"
    request = json.loads((record / "requests/esd_pad.json").read_text())
    assert request["models"]["lib"] == str(lib.resolve())
    assert [p.name for p in (record / "requests").glob("*.json")] == ["esd_pad.json"]
    stderr = "klt-sim-esd_pad.stderr"
    before = {p: p.read_bytes() for p in record.rglob("*") if p.is_file()}
    before_calls = calls.read_bytes()
    run("--only", "esd_rail", status=1)
    assert {p: p.read_bytes() for p in record.rglob("*") if p.is_file()} == before
    assert calls.read_bytes() == before_calls

    partial = record / "klt/esd_pad.json"
    partial.write_text("{")
    refusal.write_text("second capacity refusal\n")
    run("--resume", record, status=1)
    refusal.unlink()
    run("--resume", record)
    archives = list((record / "superseded").iterdir())
    assert sorted((d / stderr).read_text() for d in archives) == [
        "first capacity refusal\n", "second capacity refusal\n"]
    assert sorted((d / "esd_pad.json").read_text() for d in archives) == ["", "{"]
    assert all("result=FAIL" in (d / "record.txt").read_text() for d in archives)
    assert partial.read_bytes() == (REPLAY / partial.name).read_bytes()

    report = (record / "record.md").read_text()
    assert "design/gpio.spice" in report.splitlines()[0]
    grid = report.split("## Grid\n", 1)[1].split("## ", 1)[0]
    assert "four unpowered GPIO instances" in grid
    assert "single-instance" not in grid and "nine" not in grid


def check_release_grid(root):
    record = root / "release"
    shutil.copytree(HERE / "records/20261221T042931Z", record)
    envelope = record / "klt/esd_rail_release.json"
    report = json.loads(envelope.read_text())
    corners = report["corners"]
    cold, room = corners[:2]
    assert (cold["corner_id"], room["corner_id"]) == ("typical/novdd/-40C", "typical/novdd/25C")

    def collect():
        envelope.write_text(json.dumps(report))
        return subprocess.run([sys.executable, "-I", HERE / "collect.py", record,
                               HERE.parents[1] / "spec/io-ring.md", record / "meta.txt"],
                              text=True, capture_output=True)

    passing = deepcopy(cold)
    gate = next(m for m in cold["measurements"] if m["name"] == "v_gate_rel")
    gate["value"] = 1.0
    proc = collect()
    assert proc.returncode == 0, proc.stderr
    assert "14 of 15 corners released" in (record / "record.md").read_text()

    corners[1] = passing
    proc = collect()
    assert proc.returncode and "duplicate corner typical/novdd/-40C" in proc.stderr, proc.stderr
    assert "missing corner typical/novdd/25C" in proc.stderr, proc.stderr

    corners[1] = room
    room["temperature_c"] = -40
    proc = collect()
    assert proc.returncode and "typical/novdd/25C" in proc.stderr, proc.stderr
    room["temperature_c"] = 25

    cold["measurements"].append(next(m for m in passing["measurements"] if m["name"] == "v_gate_rel"))
    proc = collect()
    assert proc.returncode and "duplicate measurement v_gate_rel" in proc.stderr, proc.stderr


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
        check_release_grid(Path(tmp))
    print("gpio-corners selftest passed")
