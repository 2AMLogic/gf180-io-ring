#!/usr/bin/env python3
"""Exercise CLI selection, record reservation, retries and pad reporting without a fleet."""
import os
from pathlib import Path
import subprocess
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
    (root / "sm141064.ngspice").touch()
    script(sim / "check_env.sh", """echo "PDK_MODELDIR=$PWD"
echo OPEN_PDKS=test
echo VARIANT=test
echo NGSPICE_VERSION=test
""")
    script(root / "date", "echo 20000101T000000Z\n")
    script(root / "klt", """echo "$*" >> calls
if [[ $1 == --version ]]; then echo 'klt test'; exit 0; fi
if [[ $2 == --dry-run ]]; then exit 0; fi
if [[ -f refusal ]]; then cat refusal >&2; exit 1; fi
cat "$REPLAY/$(basename "${!#}")"
""")
    env = dict(os.environ, PATH=f"{root}{os.pathsep}{os.environ['PATH']}", KLT_CLIENT="klt",
               REPLAY=str(REPLAY), TMPDIR=str(root))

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


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
    print("gpio-corners selftest passed")
