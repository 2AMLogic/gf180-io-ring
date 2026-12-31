"""The sandbox and the runner-lifecycle cases shared by the self-tests of the routed-metal benches.

Loaded by path from sim/<bench>/selftest.py, which adds its own --probe cases and calls main(); not run by
itself. The sandbox runs the bench's production run.sh, gen_requests.py and collect.py and ../routed_run.sh
with doubles for klt, git, date, ngspice and the extractor. klt replays the committed report of each request
named in the committed record's requests.list. Pinned here:

- a resume of a finished record changes no byte of it and submits nothing, with or without the
  saved origin;
- a resume of an interrupted run reports the time, commit and PDK pin the requests were prepared
  under and the client that submitted each report, never those of the resuming checkout;
- a resume without the saved origin, or with a changed input, fails and writes nothing.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

SIM = Path(__file__).resolve().parent
FIRST, LATER = ("20000101T000000Z", "a" * 40, "pin-first"), ("20000202T000000Z", "b" * 40, "pin-later")


def script(path, body):
    path.write_text("#!/usr/bin/env bash\nset -eu\n" + body)
    path.chmod(0o755)


def tree(top):
    return {p.relative_to(top): p.read_bytes() for p in top.rglob("*") if p.is_file()}


class Sandbox:
    """A repo-root lookalike under `root` that runs the bench in `here` against its committed `record`."""

    def __init__(self, root, here, record):
        self.root, self.record = root, here / "records" / record
        self.stems = (self.record / "requests.list").read_text().split()
        self.saved = {stem: json.loads((self.record / "klt" / f"{stem}.json").read_text()) for stem in self.stems}
        sim = root / "sim"
        self.bench = sim / here.name
        self.bench.mkdir(parents=True)
        for name in ("run.sh", "gen_requests.py", "collect.py"):
            (self.bench / name).symlink_to(here / name)
        for name in ("gpio-corners", "gpio_common.py", "routed_resistance.py", "routed_collect.py",
                     "check_env.sh", "routed_run.sh"):
            (sim / name).symlink_to(SIM / name)
        (root / "design").symlink_to(SIM.parent / "design")
        (sim / "pdk.json").write_text(json.dumps({"variant": "gf180mcuD"}))
        for pin in (FIRST[2], LATER[2]):
            lib = root / "pdk/volare/gf180mcu/versions" / pin / "gf180mcuD/libs.tech/ngspice/sm141064.ngspice"
            lib.parent.mkdir(parents=True)
            lib.touch()
        (root / "layout").mkdir()
        script(root / "layout/rail_resistance.sh", f'cp "{self.record}/networks.json" "$2"\necho table\n')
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

    def run(self, *args, ok, says="", when=FIRST, klt_rc=3, reply=None, refuse=()):
        """Run run.sh from a checkout at `when`; returns how many probes and batch submits klt saw."""
        root, calls, refused = self.root, self.root / "calls", self.root / "refused"
        (root / "sim/toolchain.json").write_text(json.dumps({
            "open_pdks": when[2], "ngspice_min_major": 42, "python_min": "3.9"}))
        refused.write_text("".join(f"{stem}\n" for stem in refuse))
        before = calls.read_text() if calls.exists() else ""
        proc = subprocess.run([self.bench / "run.sh", *args], cwd=root, check=False, text=True, capture_output=True,
                              env=dict(os.environ, PATH=f"{root}{os.pathsep}{os.environ['PATH']}",
                                       PDK_ROOT=str(root / "pdk"), TMPDIR=str(root), KLT_CLIENT="klt",
                                       KLT_RC=str(klt_rc), CALLS=str(calls),
                                       REPLY=str(reply or self.record / "klt"), REFUSED=str(refused),
                                       STAMP=when[0], COMMIT=when[1]))
        out = proc.stdout + proc.stderr
        assert (proc.returncode == 0) is ok and says in out, (args, proc.returncode, out)
        new = (calls.read_text() if calls.exists() else "")[len(before):]
        return new.count("sim --backend local"), new.count("sim --backend batch")

    def corner(self, stem, corner_id="ss/novdd/125C"):
        """A corner of the committed report of `stem`."""
        return next(c for c in self.saved[stem]["corners"] if c["corner_id"] == corner_id)

    def probe(self, corners, ok, says="", klt_rc=3, refuse=()):
        """Run --probe with `corners` ({stem: corner list, or None for no output}) as klt's replies."""
        replies = self.root / "probe-replies"
        shutil.rmtree(replies, ignore_errors=True)
        replies.mkdir()
        for stem, report in corners.items():
            if report is not None:
                (replies / f"{stem}.json").write_text(json.dumps({"corners": report}))
        calls = self.run("--probe", ok=ok, says=says, klt_rc=klt_rc, reply=replies, refuse=refuse)
        assert calls == (len(self.stems), 0), calls
        assert not (self.bench / "records").exists()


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


def lifecycle(box):
    """A run, its interruptions and its refusals, from the first submit to a resume that must not happen."""
    run, root, stems = box.run, box.root, box.stems
    every, first = len(stems), stems[0]
    rec = box.bench / "records" / FIRST[0]
    results = (box.record / "results.tsv").read_bytes()

    # A cold run that succeeds: one batch submit per request.
    assert run(ok=True) == (0, every)
    provenance(rec)
    assert (rec / "results.tsv").read_bytes() == results
    shutil.rmtree(rec)

    # A cold run the fleet refused for every request: the record keeps the origin of its requests.
    assert run(ok=False, says="run incomplete", refuse=stems) == (0, every)
    provenance(rec)
    assert "result=FAIL" in (rec / "record.txt").read_text() and not (rec / "record.md").exists()

    # Finished by a resume from another checkout, time and pin: the record is the first run's.
    assert run("--resume", rec, ok=True, says="PASS", when=LATER) == (0, every)
    provenance(rec)
    assert (rec / "results.tsv").read_bytes() == results
    assert "- klt client: `klt 0.10.0`; backend: batch\n" in (rec / "meta.txt").read_text()
    whole = tree(rec)

    # A finished record, from this runner or an earlier one, is left byte-identical.
    earlier = root / "earlier"
    shutil.copytree(box.record, earlier)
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
    for name in written + [f"klt/{first}.json"]:
        (rec / name).unlink()
    assert run("--resume", rec, ok=False, says="run incomplete", when=LATER, refuse=(first,)) == (0, 1)
    text = (rec / "record.txt").read_text()
    assert "result=FAIL" in text and f"date_utc={FIRST[0]}\n" in text, text
    provenance(rec)
    assert run("--resume", rec, ok=True, when=LATER) == (0, 1)
    provenance(rec)

    # Without a verifiable origin nothing is submitted or written.
    (earlier / "record.txt").unlink()
    (rec / "record.txt").unlink()
    request = rec / "requests" / f"{first}.sp"
    origin_txt, origin_sha = rec / "origin.txt", rec / "origin.sha256"
    deck, origin = request.read_text(), origin_txt.read_text()
    for bad, spoil in ((earlier, lambda: None),
                       (rec, lambda: request.write_text(deck + "* changed\n")),
                       (rec, lambda: (request.write_text(deck),
                                      origin_txt.write_text(origin.replace(FIRST[1], LATER[1])))),
                       (rec, lambda: origin_txt.unlink()),
                       (rec, lambda: (origin_txt.write_text(origin), origin_sha.unlink())),
                       (rec, lambda: origin_txt.unlink())):      # both missing
        spoil()
        before = tree(bad)
        assert run("--resume", bad, ok=False, says="origin.sha256", when=LATER) == (0, 0)
        assert tree(bad) == before


def main(here, record, probes):
    """Run a bench's `probes` cases and then the lifecycle, each in the same sandbox."""
    with tempfile.TemporaryDirectory() as tmp:
        box = Sandbox(Path(tmp).resolve(), here, record)
        probes(box)
        lifecycle(box)
    print(f"{here.name} selftest passed")
