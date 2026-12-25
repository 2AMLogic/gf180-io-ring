#!/usr/bin/env python3
"""Exercise the corner runner and collector against recorded results without a fleet.

The resume cases pin what a record says about where it came from: a resume reports the time, commit
and PDK pin the requests were prepared under (`origin.txt`), never those of the resuming checkout;
a finished record is left byte-identical; a record whose saved origin is missing or does not match
its inputs is refused with nothing written.
"""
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
FIRST = ("20000101T000000Z", "a" * 40, "test")
LATER = ("20000202T000000Z", "b" * 40, "pin-later")


def script(path, body):
    path.write_text("#!/usr/bin/env bash\nset -eu\n" + body)
    path.chmod(0o755)


def tree(record):
    return {p.relative_to(record): p.read_bytes() for p in record.rglob("*") if p.is_file()}


def seal(record):
    """Write origin.sha256 over a record prepared by hand, as run.sh does over one it prepared."""
    subprocess.run(["bash", "-c", 'cd "$1" && sha256sum origin.txt requests.list requests/* > origin.sha256',
                    "seal", str(record)], check=True)


def models_block(record):
    lines = (record / "meta.txt").read_text().splitlines()
    return lines[next(i for i, l in enumerate(lines) if l.startswith("- models staged")):]


def check(root):
    sim = root / "sim"
    bench = sim / HERE.name
    bench.mkdir(parents=True)
    for name in ("run.sh", "gen_requests.py", "collect.py", "staged_models.py", "cross_domain.py"):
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
    script(root / "date", 'echo "${STAMP:-20000101T000000Z}"\n')
    script(root / "git", 'echo "$COMMIT"\n')
    script(root / "klt", """echo "$*" >> calls
if [[ $1 == --version ]]; then echo 'klt test'; exit 0; fi
if [[ $2 == --dry-run ]]; then exit 0; fi
if [[ -f refusal ]]; then cat refusal >&2; exit 1; fi
cat "$REPLAY/$(basename "${!#}")"
""")
    env = dict(os.environ, PATH=f"{root}{os.pathsep}{os.environ['PATH']}", KLT_CLIENT="klt",
               REPLAY=str(REPLAY), TMPDIR=str(root))
    calls = root / "calls"
    records = bench / "records"

    def pin(rev):
        (sim / "toolchain.json").write_text(json.dumps({
            "open_pdks": rev, "ngspice_min_major": 42, "python_min": "3.9"}))
        pinned = root / "pdk/volare/gf180mcu/versions" / rev / "gf180mcuD/libs.tech/ngspice/sm141064.ngspice"
        pinned.parent.mkdir(parents=True, exist_ok=True)
        pinned.touch(exist_ok=True)

    def run(*args, status=0, pdk_root="pdk", stamp="", commit=FIRST[1], rev=FIRST[2]):
        pin(rev)
        proc = subprocess.run([bench / "run.sh", *args], cwd=root, check=False, text=True,
                              capture_output=True, env=dict(env, PDK_ROOT=pdk_root, STAMP=stamp, COMMIT=commit))
        assert proc.returncode == status, (args, proc.returncode, proc.stdout, proc.stderr)
        return proc.stdout + proc.stderr

    def submits():
        return [c for c in calls.read_text().splitlines() if c.startswith("sim --backend batch")]

    def provenance(record, when=FIRST):
        """meta.txt, record.md and record.txt name the run's own time, commit and PDK pin."""
        for name in ("meta.txt", "record.md"):
            if name == "record.md" and not (record / name).exists():
                continue
            text = (record / name).read_text()
            for line in (f"- date (UTC): {when[0]}\n",
                         f"- open_pdks revision (pinned, sim/toolchain.json): `{when[2]}`, variant `gf180mcuD`\n",
                         f"- repo commit: `{when[1]}`"):
                assert line in text, (name, line, text)
            assert not any(part in text for part in LATER), name
        assert f"date_utc={when[0]}\nopen_pdks={when[2]}\nvariant=gf180mcuD\n" in (record / "record.txt").read_text()

    later = {"commit": LATER[1], "stamp": LATER[0], "rev": LATER[2]}

    for args in (("--only", "esd_rail_release", "--dry-run"), ("--probe", "extra"),
                 ("--dry-run", "--only", "esd_pad"), ("--resume", ".", "--dry-run"),
                 ("--only", "esd.rail"), ("--only", "unknown"), ("--only", ""), ("",)):
        run(*args, status=2)
    assert not records.exists() and not calls.exists()

    run("--dry-run")
    dry_calls = calls.read_text().splitlines()
    assert dry_calls and all(c.startswith("sim --dry-run ") for c in dry_calls)
    assert any(c.endswith("/esd_rail_release.json") for c in dry_calls)
    assert any(c.endswith("/esd_core_rail_release.json") for c in dry_calls)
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
    [line] = models_block(record)
    assert f"read from `{lib.resolve()}` (sha256 `unavailable`)" in line, line
    provenance(record)
    stderr = "klt-sim-esd_pad.stderr"
    before = tree(record)
    before_calls = calls.read_bytes()
    run("--only", "esd_rail", status=1)
    assert tree(record) == before
    assert calls.read_bytes() == before_calls

    # Refused again, then finished, each time from a checkout of another commit, time and PDK pin.
    partial = record / "klt/esd_pad.json"
    partial.write_text("{")
    refusal.write_text("second capacity refusal\n")
    run("--resume", record, status=1, **later)
    provenance(record)
    refusal.unlink()
    run("--resume", record, **later)
    provenance(record)
    archives = list((record / "superseded").iterdir())
    assert sorted((d / stderr).read_text() for d in archives) == [
        "first capacity refusal\n", "second capacity refusal\n"]
    assert sorted((d / "esd_pad.json").read_text() for d in archives) == ["", "{"]
    assert all("result=FAIL" in (d / "record.txt").read_text() for d in archives)
    assert partial.read_bytes() == (REPLAY / partial.name).read_bytes()

    staged = json.loads(partial.read_text())["environment"]["staged_model_inputs"]
    digest = next(e["source_sha256"] for e in staged if e["kind"] == "library")
    [line] = models_block(record)
    assert f"read from `{lib.resolve()}` (sha256 `{digest}`)" in line, line
    lib2 = root / "pdk2" / lib.relative_to(root / "pdk")
    lib2.parent.mkdir(parents=True)
    lib2.write_text("not the model the fleet was given\n")
    before_submits = submits()

    # A record whose saved request carries no `models.lib` and whose envelope no source digest, sealed as
    # run.sh seals one and interrupted before record.txt was written: the resumed record reports both as
    # `unavailable`, reads nothing from the resuming checkout's PDK store and submits nothing.
    stripped = root / "stripped"
    shutil.copytree(record, stripped)
    partial = stripped / "klt/esd_pad.json"
    envelope = json.loads(partial.read_text())
    for entry in envelope["environment"]["staged_model_inputs"]:
        entry.pop("source_sha256")
    partial.write_text(json.dumps(envelope))
    partial = stripped / "requests/esd_pad.json"
    request = json.loads(partial.read_text())
    del request["models"]["lib"]
    partial.write_text(json.dumps(request))
    (stripped / "record.txt").unlink()
    seal(stripped)
    run("--resume", stripped, **later)
    [line] = models_block(stripped)
    assert line.count("`unavailable`") == 2 and digest not in line, line
    assert submits() == before_submits and "`unavailable`" in (stripped / "record.md").read_text()
    assert "pdk2" not in (stripped / "record.md").read_text()
    provenance(stripped)

    # A finished record is left byte-identical and submits nothing, with or without the saved origin.
    earlier = root / "earlier"
    shutil.copytree(HERE / "records/20261223T101227Z", earlier)
    for done in (record, stripped, earlier):
        before = tree(done)
        out = run("--resume", done, pdk_root="pdk2", **later)
        assert "is complete" in out and tree(done) == before, done

    # Without a verifiable origin nothing is submitted or written.
    (earlier / "record.txt").unlink()
    orphan = root / "orphan"
    shutil.copytree(record, orphan)
    (orphan / "record.txt").unlink()
    deck = orphan / "requests/esd_pad.sp"
    text, origin = deck.read_text(), (orphan / "origin.txt").read_text()
    for bad, spoil in ((earlier, lambda: None),
                       (orphan, lambda: deck.write_text(text + "* changed\n")),
                       (orphan, lambda: (deck.write_text(text), (orphan / "origin.txt").write_text(
                           origin.replace(FIRST[1], LATER[1])))),
                       (orphan, lambda: (orphan / "origin.txt").unlink())):
        spoil()
        before = tree(bad)
        out = run("--resume", bad, status=1)
        assert "origin.sha256" in out and tree(bad) == before, bad
    assert submits() == before_submits

    run("--only", "esd_pad", pdk_root="pdk2", stamp="20000101T000001Z")
    [line] = models_block(records / "20000101T000001Z")
    assert f"read from `{lib2.resolve()}` (sha256 `{digest}`)" in line, line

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


def check_core_release(root):
    """esd_core_rail_release beside, and without, the DVDD release deck. The core envelope is built
    from the recorded DVDD one (same 15 corners) with released values set by hand: this pins the
    collector, not the circuit."""
    source = HERE / "records/20261221T042931Z"
    modeldir = root / "models"
    modeldir.mkdir()
    (modeldir / "sm141064.ngspice").touch()
    generated = root / "generated"
    subprocess.run([sys.executable, "-I", HERE / "gen_requests.py", generated, modeldir,
                    HERE.parents[1] / "design"], check=True, capture_output=True)
    released = {"v_gate_rel": 1e-7, "v_vdd_rel": 3.29999, "i_rail_rel": -2e-7,
                "v_peak_pwr": 7.9, "v_gate_pk_pwr": 1.3}

    record = root / "core-release"
    shutil.copytree(source, record)
    shutil.copy(generated / "esd_core_rail_release.json", record / "requests")
    report = json.loads((record / "klt/esd_rail_release.json").read_text())
    for corner in report["corners"]:
        corner["measurements"] = [{"name": n, "value": v} for n, v in released.items()]

    def collect(stems):
        (record / "requests.list").write_text("".join(f"{s}\n" for s in stems))
        (record / "klt/esd_core_rail_release.json").write_text(json.dumps(report))
        proc = subprocess.run([sys.executable, "-I", HERE / "collect.py", record,
                               HERE.parents[1] / "spec/io-ring.md", record / "meta.txt"],
                              text=True, capture_output=True)
        assert proc.returncode == 0, proc.stderr
        md = (record / "record.md").read_text()
        sections = {p.split("`", 2)[1]: p.split("\n## ", 1)[0]
                    for p in md.split("\n## Release assessment (")[1:]}
        return md, sections, json.loads((record / "rows.json").read_text())

    md, sections, rows = collect(["esd_rail_release", "esd_core_rail_release"])
    assert set(sections) == {"esd_rail_release", "esd_core_rail_release"}
    assert all("15 of 15 corners released" in t for t in sections.values()), sections
    assert "| DVDD (V) |" in sections["esd_rail_release"] and "| VDD (V) |" in sections["esd_core_rail_release"]
    assert len(rows) == 10 and {r["request"] for r in rows.values()} == set(sections)
    assert rows["esd_rail_release_peak"]["request"] == "esd_rail_release"
    assert rows["esd_core_rail_release_peak"]["worst"] == released["v_peak_pwr"]
    assert all(r["target"] == "report only" for r in rows.values())

    md, sections, rows = collect(["esd_core_rail_release"])
    assert set(sections) == {"esd_core_rail_release"} and len(rows) == 5
    assert "NOT MEASURED" not in md and "design/core_pad.spice" not in md.split("## Grid")[1].split("## ")[0]

    # Each rule alone must fail a corner: a held gate, a sagging rail, a standing current.
    for name, value in (("v_gate_rel", 3.3), ("v_vdd_rel", 2.26), ("i_rail_rel", 0.0208)):
        saved = deepcopy(report)
        next(m for m in report["corners"][0]["measurements"] if m["name"] == name)["value"] = value
        _, sections, _ = collect(["esd_core_rail_release"])
        assert "14 of 15 corners released" in sections["esd_core_rail_release"], name
        assert "**NO**" in sections["esd_core_rail_release"], name
        report = saved


def check_cross_domain(root):
    """The controls edit only the return-side clamp FET line, and the recorded record collects again."""
    sys.path.insert(0, str(HERE))
    import cross_domain

    for cell, fet in cross_domain.CLAMP.items():
        text = (HERE.parents[1] / "design" / f"{cell}.spice").read_text()
        lines = text.splitlines()
        start = next(i for i, l in enumerate(lines) if l.startswith(fet + " "))
        rest = lines[:start] + lines[start + 2:]  # the card and its one continuation line
        for variant in cross_domain.VARIANTS[1:]:
            name, scratch = cross_domain.scratch_cell(text, cell, variant)
            got = scratch.replace(f".subckt {name} ", f".subckt {cell} ").splitlines()
            if variant == "_noclamp":
                assert got == rest, cell
            else:
                assert got[:start] + got[start + 2:] == rest, cell
                card = " ".join(got[start:start + 2])
                for key, value in cross_domain.NO_JUNCTION.items():
                    assert f" {key}={value} " in card, (cell, key, card)

    # a share is given only where the accounting closes and the junction does not exceed the injection
    def shares(rch, rj):
        cur = {"i_inj": 1.0, "i_dch": 1.0, "i_dj": 0.0, "i_rch": rch, "i_rj": rj, "i_rpj": 0.0}
        values = {f"{b}_{tag}{pol}": v for tag in ("", "end_") for pol in cross_domain.POLS
                  for b, v in cur.items()}
        values.update({f"{b}_{pol}": 1.0 for pol in cross_domain.POLS
                       for b in ("v_x", "v_dg", "v_gr", "t_x")})
        points = [{"stem": cross_domain.STEM, "corner": "c", "name": n, "value": v}
                  for n, v in values.items()]
        md = cross_domain.section(points, [cross_domain.STEM])
        return {tuple(cell.strip() for cell in line.split("|")[-4:-1])
                for line in md if line.startswith("| `c` | 1000.00 |")}

    assert shares(0.1, 0.9) == {("0.0 %", "yes", "90.0 %")}
    assert shares(0.1, 0.8) == {("10.0 %", "**no**", "-")}
    assert shares(-0.01, 1.01) == {("0.0 %", "yes", "-")}

    record = root / "cross"
    shutil.copytree(HERE / "records/20261225T131144Z", record)
    before = (record / "record.md").read_text()
    proc = subprocess.run([sys.executable, "-I", HERE / "collect.py", record,
                           HERE.parents[1] / "spec/io-ring.md", record / "meta.txt"],
                          text=True, capture_output=True, check=False)
    assert proc.returncode == 0, proc.stderr
    assert (record / "record.md").read_text() == before


def check_staged_models(root):
    rec = root / "staged"
    lib = "/pdk/volare/gf180mcu/versions/rev/gf180mcuD/libs.tech/ngspice/sm141064.ngspice"

    def lines(requests, envelopes):
        shutil.rmtree(rec, ignore_errors=True)
        (rec / "requests").mkdir(parents=True)
        (rec / "klt").mkdir()
        (rec / "requests.list").write_text("".join(f"{s}\n" for s in requests))
        for folder, files in (("requests", requests), ("klt", envelopes)):
            for stem, text in files.items():
                if text is not None:
                    (rec / folder / f"{stem}.json").write_text(text)
        proc = subprocess.run([sys.executable, "-I", HERE / "staged_models.py", rec],
                              text=True, capture_output=True, check=False)
        assert proc.returncode == 0, proc.stderr
        return proc.stdout.splitlines()

    def staged(*shas):
        return json.dumps({"environment": {"staged_model_inputs": [
            {"name": "sm141064_mim.ngspice", "kind": "dependency", "source_sha256": "dep"},
            * [{"name": "sm141064.ngspice", "kind": "library", "rewritten": True, "sha256": "staged",
                "source_sha256": s} for s in shas]]}})

    req = json.dumps({"models": {"lib": lib}})
    both = f"read from `{lib}` (sha256 `src`)"
    [line] = lines({"a": req}, {"a": staged("src")})
    assert both in line and "the same in all 1 request" in line, line
    [line] = lines({"a": req, "b": req}, {"a": staged("src"), "b": staged("src", "src")})
    assert both in line and "the same in all 2 requests" in line, line

    relative = json.dumps({"models": {"lib": "relative/sm141064.ngspice"}})
    head, a, b = lines({"a": req, "b": relative}, {"a": staged("src"), "b": "{}"})
    assert "differ" in head and "`a`" not in head, head
    assert a.strip() == f"- `a`: {both}"
    assert b.strip() == "- `b`: read from `relative/sm141064.ngspice` (sha256 `unavailable`)"
    head, a, b = lines({"a": req, "b": req}, {"a": staged("src"), "b": staged("other")})
    assert "differ" in head, head
    assert a.strip() == f"- `a`: {both}"
    assert b.strip() == f"- `b`: read from `{lib}` (sha256 `other`)"

    no_digest = f"read from `{lib}` (sha256 `unavailable`)"
    library = {"kind": "library"}
    for inputs in (None, "garbage", [], [{"kind": "dependency", "source_sha256": "dep"}],
                   [dict(library, sha256="staged")],
                   [dict(library, source_sha256="x"), dict(library, source_sha256="y")],
                   [dict(library, source_sha256=""), dict(library, source_sha256={"not": "a string"})]):
        for rep in ({}, [], {"environment": {}}, {"environment": {"staged_model_inputs": inputs}},
                    "{", None):
            [line] = lines({"a": req}, {"a": json.dumps(rep) if isinstance(rep, (dict, list)) else rep})
            assert no_digest in line, (rep, line)
    [line] = lines({"a": req}, {"a": json.dumps({"environment": {"staged_model_inputs": [
        {"kind": "other", "source_sha256": "inc"}, dict(library, source_sha256="src")]}})})
    assert both in line, line
    for text in ("{", "[]", None, *map(json.dumps, ({"models": {}}, {"models": {"lib": None}},
                                                 {"models": {"lib": ""}}, {"models": {"lib": 5}}))):
        [line] = lines({"a": text}, {"a": staged("src")})
        assert "read from `unavailable` (sha256 `src`)" in line, (text, line)
    [line] = lines({}, {})
    assert "read from `unavailable` (sha256 `unavailable`)" in line, line


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
        check_release_grid(Path(tmp))
        check_core_release(Path(tmp))
        check_staged_models(Path(tmp))
        check_cross_domain(Path(tmp))
    print("gpio-corners selftest passed")
