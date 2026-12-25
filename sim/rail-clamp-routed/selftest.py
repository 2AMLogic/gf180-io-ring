#!/usr/bin/env python3
"""Exercise run.sh's resume and probe against the committed record, without a fleet or a PDK.

    python3 -I sim/rail-clamp-routed/selftest.py

The sandbox runs the production run.sh, ../routed_run.sh, gen_requests.py and collect.py with doubles for klt, git,
date, ngspice and the extractor. klt replays the committed report of each deck. Pinned here:

- a resume of a finished record changes no byte of it and submits nothing, with or without the
  saved origin;
- a resume of an interrupted run reports the time, commit and PDK pin the requests were prepared
  under and the client that submitted each report, never those of the resuming checkout;
- a resume without the saved origin, or with a changed input, fails and writes nothing;
- --probe fails when klt fails for any deck, and when a report has other than the ss / 125 C
  corner or lacks a finite value for a measurement. A row over its budget passes.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
RECORD = HERE / "records/20261223T101014Z"
STEMS = ("dvdd_pair", "dvdd_single", "core_single")
FIRST, LATER = ("20000101T000000Z", "a" * 40, "pin-first"), ("20000202T000000Z", "b" * 40, "pin-later")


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
    for name in ("gpio-corners", "gpio_common.py", "check_env.sh", "routed_run.sh"):
        (sim / name).symlink_to(HERE.parent / name)
    (root / "design").symlink_to(HERE.parents[1] / "design")
    (sim / "pdk.json").write_text(json.dumps({"variant": "gf180mcuD"}))
    for pin in (FIRST[2], LATER[2]):
        lib = root / "pdk/volare/gf180mcu/versions" / pin / "gf180mcuD/libs.tech/ngspice/sm141064.ngspice"
        lib.parent.mkdir(parents=True)
        lib.touch()
    (root / "layout").mkdir()
    script(root / "layout/rail_resistance.sh", f'cp "{RECORD}/networks.json" "$2"\necho table\n')
    script(root / "ngspice", "echo ngspice-42\n")
    script(root / "date", 'echo "$STAMP"\n')
    script(root / "git", 'echo "$COMMIT"\n')
    script(root / "klt", '''echo "$*" >> "$CALLS"
stem="$(basename "${!#}" .json)"
if grep -qx -- "$stem" "${REFUSED:-/dev/null}"; then echo "klt double: refusing $stem" >&2; exit 1; fi
[ -s "$REPLY/$stem.json" ] || exit "$KLT_RC"
cat "$REPLY/$stem.json"
exit "$KLT_RC"
''')
    return bench


def main(root):
    bench = build(root)
    records, calls, refused = bench / "records", root / "calls", root / "refused"
    saved = {stem: json.loads((RECORD / "klt" / f"{stem}.json").read_text()) for stem in STEMS}

    def run(*args, ok, says="", when=FIRST, klt_rc=3, reply=RECORD / "klt", refuse=()):
        """Run run.sh from a checkout at `when`; returns how many probes and batch submits klt saw."""
        (root / "sim/toolchain.json").write_text(json.dumps({
            "open_pdks": when[2], "ngspice_min_major": 42, "python_min": "3.9"}))
        refused.write_text("".join(f"{stem}\n" for stem in refuse))
        before = calls.read_text() if calls.exists() else ""
        proc = subprocess.run([bench / "run.sh", *args], cwd=root, check=False, text=True, capture_output=True,
                              env=dict(os.environ, PATH=f"{root}{os.pathsep}{os.environ['PATH']}",
                                       PDK_ROOT=str(root / "pdk"), TMPDIR=str(root), KLT_CLIENT="klt",
                                       KLT_RC=str(klt_rc), CALLS=str(calls), REPLY=str(reply), REFUSED=str(refused),
                                       STAMP=when[0], COMMIT=when[1]))
        out = proc.stdout + proc.stderr
        assert (proc.returncode == 0) is ok and says in out, (args, proc.returncode, out)
        new = (calls.read_text() if calls.exists() else "")[len(before):]
        return new.count("sim --backend local"), new.count("sim --backend batch")

    def provenance(rec, when=FIRST):
        """meta.txt, record.md and record.txt name the run's own time, commit and PDK pin, not the other checkout's."""
        other = LATER if when == FIRST else FIRST
        for name in ("meta.txt", "record.md"):
            if name == "record.md" and not (rec / name).exists():
                continue
            text = (rec / name).read_text()
            for line in (f"- date (UTC): {when[0]}\n",
                         f"- open_pdks revision (pinned, sim/toolchain.json): `{when[2]}`, variant `gf180mcuD`\n",
                         f"- repo commit: `{when[1]}`"):
                assert line in text, (name, line, text)
            assert all(part not in text for part in other), name
        text = (rec / "record.txt").read_text()
        assert f"date_utc={when[0]}\nopen_pdks={when[2]}\n" in text, text

    # Probe: one over-budget corner passes; anything less than the whole corner of every deck fails.
    corner = {s: next(c for c in saved[s]["corners"] if c["corner_id"] == "ss/novdd/125C") for s in STEMS}
    other = {s: next(c for c in saved[s]["corners"] if c["corner_id"] == "ss/novdd/25C") for s in STEMS}
    good = {s: [corner[s]] for s in STEMS}
    replies = root / "probe-replies"

    def probe(corners, ok, says="", klt_rc=3, refuse=()):
        shutil.rmtree(replies, ignore_errors=True)
        replies.mkdir()
        for stem, report in corners.items():
            if report is not None:
                (replies / f"{stem}.json").write_text(json.dumps({"corners": report}))
        assert run("--probe", ok=ok, says=says, klt_rc=klt_rc, reply=replies, refuse=refuse) == (3, 0)
        assert not records.exists()

    def edited(stem, change):
        ms = json.loads(json.dumps(corner[stem]["measurements"]))
        return dict(corner[stem], measurements=change(ms))

    probe(good, ok=True, says="ss/novdd/125C")
    probe({**good, STEMS[0]: [edited(STEMS[0], lambda ms: [dict(m, value=9.5) if m["name"] == "v_peak" else m
                                                            for m in ms])]}, ok=True, says="'v_peak': 9.5")
    probe({s: None for s in STEMS}, ok=False, says="klt rc=1", klt_rc=1)
    probe({s: None for s in STEMS}, ok=False, says="unreadable", klt_rc=0)
    probe(good, ok=False, says="klt rc=4", klt_rc=4)
    probe(good, ok=False, says=f"{STEMS[1]}: klt rc=1", refuse=(STEMS[1],))
    probe({**good, STEMS[2]: []}, ok=False, says=f"{STEMS[2]}: missing corner ss/novdd/125C")
    probe({**good, STEMS[0]: [other[STEMS[0]]]}, ok=False, says=f"{STEMS[0]}: missing corner ss/novdd/125C")
    probe({**good, STEMS[1]: [corner[STEMS[1]], other[STEMS[1]]]}, ok=False, says=f"{STEMS[1]}: unexpected corner")
    ms = corner[STEMS[0]]["measurements"]
    for i, m in enumerate(ms):
        for broken in (ms[:i] + ms[i + 1:], ms[:i] + [dict(m, value=float("nan"))] + ms[i + 1:]):
            probe({**good, STEMS[0]: [dict(corner[STEMS[0]], measurements=broken)]}, ok=False, says=m["name"])

    # A cold run the fleet refused for every deck: the record keeps the origin of its requests.
    assert run(ok=False, says="run incomplete", refuse=STEMS) == (0, 3)
    rec = records / FIRST[0]
    provenance(rec)
    assert "result=FAIL" in (rec / "record.txt").read_text() and not (rec / "record.md").exists()

    # Finished by a resume from another checkout, time and pin: the record is the first run's.
    assert run("--resume", rec, ok=True, says="PASS", when=LATER) == (0, 3)
    provenance(rec)
    assert (rec / "results.tsv").read_bytes() == (RECORD / "results.tsv").read_bytes()
    assert "- klt client: `klt 0.10.0`; backend: batch\n" in (rec / "meta.txt").read_text()
    whole = tree(rec)

    # A finished record, from this runner or an earlier one, is left byte-identical.
    earlier = root / "earlier"
    shutil.copytree(RECORD, earlier)
    for done in (rec, earlier):
        before = tree(done)
        assert run("--resume", done, ok=True, says="complete", when=LATER) == (0, 0)
        assert tree(done) == before

    # Interrupted after the reports were saved: the collected record is the one the first run would have written.
    written = ["record.txt", "record.md", "results.tsv", "meta.txt"]      # last first
    for n in range(1, len(written) + 1):
        for name in written[:n]:
            (rec / name).unlink()
        assert run("--resume", rec, ok=True, when=LATER) == (0, 0)
        assert tree(rec) == whole, written[:n]

    # Interrupted before one report was saved, then refused once: resubmitted under the first run's origin.
    for name in written + ["klt/dvdd_pair.json"]:
        (rec / name).unlink()
    assert run("--resume", rec, ok=False, says="run incomplete", when=LATER, refuse=("dvdd_pair",)) == (0, 1)
    text = (rec / "record.txt").read_text()
    assert "result=FAIL" in text and f"date_utc={FIRST[0]}\n" in text, text
    provenance(rec)
    assert run("--resume", rec, ok=True, when=LATER) == (0, 1)
    provenance(rec)

    # Without a verifiable origin nothing is submitted or written.
    (earlier / "record.txt").unlink()
    (rec / "record.txt").unlink()
    request = rec / "requests/dvdd_pair.sp"
    deck, origin = request.read_text(), (rec / "origin.txt").read_text()
    for bad, spoil in ((earlier, lambda: None),
                       (rec, lambda: request.write_text(deck + "* changed\n")),
                       (rec, lambda: (request.write_text(deck),
                                      (rec / "origin.txt").write_text(origin.replace(FIRST[1], LATER[1])))),
                       (rec, lambda: ((rec / "origin.txt").write_text(origin), (rec / "origin.sha256").unlink())),
                       (rec, lambda: (rec / "origin.txt").unlink())):
        spoil()
        before = tree(bad)
        assert run("--resume", bad, ok=False, says="origin.sha256", when=LATER) == (0, 0)
        assert tree(bad) == before


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        main(Path(tmp).resolve())
    print("rail-clamp-routed selftest passed")
