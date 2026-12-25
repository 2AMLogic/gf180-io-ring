#!/usr/bin/env python3
"""Exercise run.sh's resume and probe against the committed record, without a fleet or a PDK.

    python3 -I sim/pad-clamp-routed/selftest.py

The sandbox runs the production run.sh, ../routed_run.sh, gen_requests.py and collect.py with doubles for klt, git,
date, ngspice and the extractor. klt replays the committed report. Pinned here:

- a resume of a finished record changes no byte of it and submits nothing;
- a resume of an interrupted run reports the time and commit the request was prepared under, not
  those of the resuming checkout;
- a resume without the saved origin, or with changed inputs, fails and writes nothing;
- --probe fails on a failed klt run, and on a report without exactly the ss / 125 C corner and six
  finite values. A probe over the 3 V budget passes.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
RECORD = HERE / "records/20261223T121439Z"
FIRST, LATER = ("20000101T000000Z", "a" * 40), ("20000202T000000Z", "b" * 40)


def script(path, body):
    path.write_text("#!/usr/bin/env bash\nset -eu\n" + body)
    path.chmod(0o755)


def tree(top):
    return {p.relative_to(top): p.read_bytes() for p in top.rglob("*") if p.is_file()}


def build(root):
    sim = root / "sim"
    bench = sim / HERE.name
    bench.mkdir(parents=True)
    for name in ("run.sh", "gen_requests.py", "collect.py"):
        (bench / name).symlink_to(HERE / name)
    for name in ("gpio-corners", "rail-clamp-routed", "gpio_common.py", "check_env.sh", "routed_run.sh"):
        (sim / name).symlink_to(HERE.parent / name)
    (root / "design").symlink_to(HERE.parents[1] / "design")
    (sim / "pdk.json").write_text(json.dumps({"variant": "gf180mcuD"}))
    (sim / "toolchain.json").write_text(json.dumps({
        "open_pdks": "test", "ngspice_min_major": 42, "python_min": "3.9"}))
    lib = root / "pdk/volare/gf180mcu/versions/test/gf180mcuD/libs.tech/ngspice/sm141064.ngspice"
    lib.parent.mkdir(parents=True)
    lib.touch()
    (root / "layout").mkdir()
    script(root / "layout/rail_resistance.sh", f'cp "{RECORD}/networks.json" "$2"\necho table\n')
    script(root / "ngspice", "echo ngspice-42\n")
    script(root / "date", 'echo "$STAMP"\n')
    script(root / "git", 'echo "$COMMIT"\n')
    script(root / "klt", 'echo "$*" >> "$CALLS"\n[ ! -s "$REPLY" ] || cat "$REPLY"\nexit "$KLT_RC"\n')
    return bench


def main(root):
    bench = build(root)
    records, calls, reply = bench / "records", root / "calls", root / "reply.json"
    saved = json.loads((RECORD / "klt/pad_clamp.json").read_text())

    def run(*args, ok, says="", when=FIRST, klt_rc=3):
        before = calls.read_text() if calls.exists() else ""
        proc = subprocess.run([bench / "run.sh", *args], cwd=root, check=False, text=True, capture_output=True,
                              env=dict(os.environ, PATH=f"{root}{os.pathsep}{os.environ['PATH']}",
                                       PDK_ROOT=str(root / "pdk"), TMPDIR=str(root), KLT_CLIENT="klt", KLT_RC=str(klt_rc),
                                       CALLS=str(calls), REPLY=str(reply), STAMP=when[0], COMMIT=when[1]))
        out = proc.stdout + proc.stderr
        assert (proc.returncode == 0) is ok and says in out, (args, proc.returncode, out)
        return (calls.read_text() if calls.exists() else "")[len(before):].count("sim --backend")

    def provenance(rec):
        for name in ("meta.txt", "record.md"):
            text = (rec / name).read_text()
            assert f"- date (UTC): {FIRST[0]}\n" in text and f"- repo commit: `{FIRST[1]}`" in text, text
            assert LATER[0] not in text and LATER[1] not in text, text
        assert f"date_utc={FIRST[0]}\n" in (rec / "record.txt").read_text()

    # Probe: one over-budget corner passes; anything less than the whole corner fails.
    corner = next(c for c in saved["corners"] if c["corner_id"] == "ss/novdd/125C")
    other = next(c for c in saved["corners"] if c["corner_id"] == "ss/novdd/25C")

    def probe(corners, **kw):
        reply.write_text(json.dumps({"corners": corners}) if corners is not None else "")
        assert run("--probe", **kw) == 1
        assert not records.exists()

    def values(edit):
        ms = json.loads(json.dumps(corner["measurements"]))
        return [dict(corner, measurements=edit(ms))]

    probe([corner], ok=True, says="3.439")
    probe(None, ok=False, says="klt rc=1", klt_rc=1)
    probe(None, ok=False, klt_rc=0)
    probe([corner], ok=False, says="klt rc=4", klt_rc=4)
    probe([], ok=False, says="missing corner ss/novdd/125C")
    probe([other], ok=False, says="missing corner ss/novdd/125C")
    probe([corner, other], ok=False, says="unexpected corner")
    for i, m in enumerate(corner["measurements"]):
        probe(values(lambda ms: ms[:i] + ms[i + 1:]), ok=False, says=m["name"])
        probe(values(lambda ms: ms[:i] + [dict(ms[i], value=float("nan"))] + ms[i + 1:]), ok=False, says=m["name"])

    # A finished record, from this runner or an earlier one, is left byte-identical.
    reply.write_text(json.dumps(saved))
    assert run(ok=True) == 1
    rec = records / FIRST[0]
    provenance(rec)
    assert (rec / "results.tsv").read_bytes() == (RECORD / "results.tsv").read_bytes()
    earlier = root / "earlier"
    shutil.copytree(RECORD, earlier)
    for done in (rec, earlier):
        before = tree(done)
        assert run("--resume", done, ok=True, says="complete", when=LATER) == 0
        assert tree(done) == before

    # Interrupted after the report was saved: the collected record is the one the first run would have written.
    whole = tree(rec)
    written = ["record.txt", "record.md", "results.tsv", "meta.txt"]      # last first
    for n in range(1, len(written) + 1):
        for name in written[:n]:
            (rec / name).unlink()
        assert run("--resume", rec, ok=True, when=LATER) == 0
        assert tree(rec) == whole, written[:n]

    # Interrupted before the report was saved, then refused once: resubmitted under the first run's origin.
    for name in written + ["klt/pad_clamp.json"]:
        (rec / name).unlink()
    reply.write_text("")
    assert run("--resume", rec, ok=False, when=LATER, klt_rc=1) == 1
    text = (rec / "record.txt").read_text()
    assert "result=FAIL" in text and f"date_utc={FIRST[0]}\n" in text, text
    reply.write_text(json.dumps(saved))
    assert run("--resume", rec, ok=True, when=LATER) == 1
    provenance(rec)

    # Without a verifiable origin nothing is submitted or written.
    (earlier / "record.txt").unlink()
    (rec / "record.txt").unlink()
    request = rec / "requests/pad_clamp.sp"
    deck, origin = request.read_text(), (rec / "origin.txt").read_text()
    for bad, spoil in ((earlier, lambda: None),
                       (rec, lambda: request.write_text(deck + "* changed\n")),
                       (rec, lambda: (request.write_text(deck), (rec / "origin.txt").write_text(origin.replace(FIRST[1], LATER[1])))),
                       (rec, lambda: (rec / "origin.txt").unlink())):
        spoil()
        before = tree(bad)
        assert run("--resume", bad, ok=False, says="origin.sha256", when=LATER) == 0
        assert tree(bad) == before


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        main(Path(tmp).resolve())
    print("pad-clamp-routed selftest passed")
