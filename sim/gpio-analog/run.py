#!/usr/bin/env python3
"""Run the analog GPIO campaign. See README.md for the cold start and record format."""
import argparse
import csv
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from collect import batch_job_ids, corners, read, reduce_mc, reduce_pvt, require
from decks import CURRENT_MAX, GMIN, SIM, SUPPLIES, generate

REPO = SIM.parent
KLT = ["uvx", "--from", "klayout-tools[yield]==0.10.9", "klt"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    temp = path.with_suffix(".part")
    temp.write_text(json.dumps(data, indent=2) + "\n")
    temp.replace(path)


def prepare(rec, model, config, mode):
    generate(rec / "requests", model, probe=mode == "probe")
    save(rec / "origin.json", {
        "mode": mode, "backend": "local" if mode == "probe" else "batch",
        "utc": datetime.now(timezone.utc).isoformat(),
        "git": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip(),
        "pdk": config["VARIANT"], "open_pdks": config["OPEN_PDKS"],
        "model_sha256": digest(model / "sm141064.ngspice"),
        "design_ngspice_sha256": digest(model / "design.ngspice"),
        "inputs": {p.name: digest(p) for p in sorted((rec / "requests").iterdir())},
    })


def run_tool(args, stderr, env, stdout=subprocess.DEVNULL):
    with stderr.open("w") as err:
        return subprocess.run(KLT + args, cwd=REPO, env=env, stdout=stdout, stderr=err).returncode


def submit(path, job, origin, env):
    backend = origin["backend"]
    args = ["sim", "--backend", backend, "--format", "json", "-o", str(job)]
    if backend == "batch":
        args += ["--wait-for-capacity", "600"]
    rc = run_tool([*args, str(path)], job / "sim.stderr", env)
    require(rc in (0, 3, 4) and (job / "report.json").is_file(),
            f"klt sim exit {rc}, see {job}/sim.stderr")
    if "monte_carlo" in read(path):
        # Generate the yield digest from the saved klt samples.
        with (job / "yield.json").open("w") as out:
            rc = run_tool(["yield", str(job / "report.json"), "--format", "json"],
                          job / "yield.stderr", env, out)
        require(rc in (0, 3, 4), f"klt yield exit {rc}, see {job}/yield.stderr")


def result(path, job, origin):
    req, report = read(path), read(job / "report.json")
    units = corners(req, report, origin, path.stem)
    if "monte_carlo" in req:
        return {}, [], reduce_mc(req, units, read(job / "yield.json"))
    rows, misses = reduce_pvt(path.stem, req, units, job)
    return rows, misses, []


def quantity(x):
    return "—" if x is None else f"{x:.7g}"


def summary(rec, origin, jobs, worst, misses, statistics, errors):
    probe = origin["mode"] == "probe"
    title = "Local nominal debug probe" if probe else "Batch verification"
    inputs = origin["inputs"]
    lines = [f"# {title} of gpio_analog", "",
             f"Started {origin['utc']} at `{origin['git']}`. The captured netlist has SHA-256 "
             f"`{inputs['gpio_analog.spice']}`. Model `{origin['pdk']}` at open_pdks "
             f"`{origin['open_pdks']}`, sm141064.ngspice SHA-256 `{origin['model_sha256']}`.",
             "", f"**{len(jobs)} requests validated.** The saved requests give each process section, "
             "temperature, bias and load. Each job report records the simulator version. "
             "The DC sweeps use 10 mV steps from zero to the tied supply and back. "
             "At every bias, the unloaded measurement and a second measurement with 1 µA drawn "
             "from AIN give the incremental resistance. Positive pad current enters the pad. "
             "Positive supply current is delivered by the common source, without subtraction.",
             "", f"Ngspice gmin = {GMIN:g} S. A reverse-biased junction at the highest rail "
             f"has a numerical shunt contribution up to {GMIN * (SUPPLIES[1] if probe else max(SUPPLIES))*1e12:g} pA. "
             "Currents of that order include the simulator floor. The pad current includes multiple junctions.",
             "", "## Worst PVT measurements", "",
             "| Quantity | Value | Unit | Minimum | Maximum | Condition |",
             "|---|---:|---|---:|---:|---|"]
    passed = True
    for name, (rank, value, unit, lo, hi, location) in sorted(worst.items()):
        lines.append(f"| {name} | {quantity(value)} | {unit} | {quantity(lo)} | {quantity(hi)} | {location} |")
        if lo is not None or hi is not None:
            passed &= rank >= 0
    if misses:
        with (rec / "pvt-misses.tsv").open("w") as handle:
            table = csv.writer(handle, delimiter="\t", lineterminator="\n")
            table.writerow(("request", "measurement", "value", "unit", "min", "max", "condition"))
            table.writerows(misses)
        lines += ["", f"[{len(misses)} out-of-limit PVT measurements](pvt-misses.tsv)."]
    if "tied supply current" in worst:
        lines += ["", f"The disabled supply-current margin to 1 µA is "
                  f"{(CURRENT_MAX - worst['tied supply current'][1])*1e6:.7g} µA."]
    lines += ["", "The 1 MHz measurement includes schematic device capacitance at zero, "
              "half-supply and full supply, with AIN unloaded. The resistance includes the schematic "
              "metal-link placeholder. Issue #250 measures the drawn landing, vias and core-side route."]
    if statistics:
        lines += ["", "## Statistical measurements", "",
                  "Nominal 3.30 V, statistical MOS section with typical diode, resistor and MOS-cap sections. "
                  "Each group has 300 draws, seed 20261027. The combined groups enable both global and "
                  "mismatch variation. The single-switch controls use the same seed at 25 °C. "
                  "The deterministic corner grid covers diode leakage skews. "
                  "The table compares the lower 95% Clopper–Pearson bound to the campaign target of 0.98.",
                  "", "| Request | Measurement | Unit | Min observed | Max observed | σ | Out of limits / n | "
                  "Lower yield | Limit min | Limit max | Result |",
                  "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
        for stem, rows in statistics.items():
            for name, unit, vmin, vmax, stddev, misses, n, ci, lo, hi, ok in rows:
                passed &= ok
                lines.append(f"| {stem} | {name} | {unit} | {vmin:.7g} | {vmax:.7g} | {stddev:.5g} "
                             f"| {misses}/{n} | {ci:.6f} | {quantity(lo)} | {quantity(hi)} | "
                             f"{'pass' if ok else 'miss'} |")
    lines += ["", "## Coverage", ""]
    lines.extend([f"- {e}" for e in errors] or ["All requested measurements are present."])
    lines += ["", "## Simulation reports", ""]
    for name, job in jobs.items():
        report = read(job / "report.json")
        ids = ", ".join(f"`{job_id}`" for job_id in batch_job_ids(report["environment"]))
        lines.append(f"- [{name}]({job.relative_to(rec)}/report.json), "
                     f"{len(report['corners'])} simulated, ngspice {report['environment']['engine_version']}"
                     + (f", batch job IDs {ids}." if ids else "."))
    verdict = "INCOMPLETE" if errors else "LIMIT_MISS" if not passed else "PROBE" if probe else "PASS"
    lines += ["", f"Pre-silicon result **{verdict}**."]
    temp = rec / "record.md.part"
    temp.write_text("\n".join(lines) + "\n")
    temp.replace(rec / "record.md")
    if not errors:
        save(rec / "complete.json", {"result": verdict})
    return 1 if errors else 3 if not passed else 0


def run(rec, origin, env):
    worst, misses, statistics, jobs, errors = {}, [], {}, {}, []
    requests = sorted((rec / "requests").glob("*.json"))
    for i, path in enumerate(requests):
        stem = path.stem
        parent = rec / "jobs" / stem
        parent.mkdir(parents=True, exist_ok=True)
        attempts = sorted(parent.iterdir())
        try:
            # A resume reuses only an attempt that satisfies the same checks
            # as a fresh run. A retry keeps its predecessor and its diagnostic.
            try:
                if not attempts:
                    raise ValueError("new request")
                job = attempts[-1]
                pvt, failed_points, stats = result(path, job, origin)
            except (ValueError, OSError, KeyError, TypeError):
                job = parent / f"{len(attempts)+1:04d}"
                job.mkdir()
                print(f"{stem}: attempt {job.name}", flush=True)
                submit(path, job, origin, env)
                pvt, failed_points, stats = result(path, job, origin)
            jobs[stem] = job
            misses.extend(failed_points)
            for name, row in pvt.items():
                if name not in worst or row[0] < worst[name][0]:
                    worst[name] = row
            if stats:
                statistics[stem] = stats
        except (ValueError, OSError, KeyError, TypeError) as exc:
            report = job / "report.json"
            message = f"{stem}: {exc}"
            if report.exists():
                message += f" ([report]({report.relative_to(rec)}))"
            print(message, file=sys.stderr)
            errors.append(message)
            # A failed measurement is local to its deck. Still collect the
            # independent requests. Stop a transport failure before submitting
            # the rest of the grid through a route that cannot run a unit.
            try:
                ran = any(c.get("engine_exit_code") is not None for c in read(report)["corners"])
            except (ValueError, OSError, KeyError, TypeError):
                ran = False
            if not ran:
                errors.extend(f"{p.stem}: pending" for p in requests[i + 1:])
                break
    return summary(rec, origin, jobs, worst, misses, statistics, errors)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--probe", type=Path, metavar="NEW_DIR", help="one local typical 25 °C debug corner")
    group.add_argument("--dry-run", type=Path, metavar="NEW_DIR", help="generate and validate all batch requests")
    group.add_argument("--resume", type=Path, metavar="RECORD", help="retry an incomplete record")
    args = ap.parse_args()
    mode = "probe" if args.probe else "dry" if args.dry_run else "batch"
    rec = (args.resume or args.probe or args.dry_run or
           HERE / "records" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")).resolve()
    if args.resume and (rec / "complete.json").exists():
        return 3 if read(rec / "complete.json")["result"] == "LIMIT_MISS" else 0
    config = dict(line.split("=", 1) for line in subprocess.check_output(
        [str(SIM / "check_env.sh")], text=True).splitlines())
    model = Path(config["PDK_MODELDIR"])
    env = os.environ.copy()
    env.pop("PDK_ROOT", None)  # stage the pin on the submit host, including design.ngspice
    if not args.resume:
        rec.mkdir(parents=True)
    print(rec, flush=True)
    with (rec / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not args.resume:
            prepare(rec, model, config, mode)
        origin = read(rec / "origin.json")
        require(origin["inputs"] == {p.name: digest(p) for p in (rec / "requests").iterdir()} and
                digest(model / "sm141064.ngspice") == origin["model_sha256"] and
                digest(model / "design.ngspice") == origin["design_ngspice_sha256"],
                "prepared inputs or model changed, start a new record")
        if origin["mode"] == "dry":
            paths = sorted((rec / "requests").glob("*.json"))
            for path in paths:
                print(f"Checking {path.stem}", flush=True)
                subprocess.run(KLT + ["sim", "--dry-run", "--backend", "batch", str(path)], env=env,
                               cwd=REPO, check=True, stdout=subprocess.DEVNULL)
            print(f"Validated {len(paths)} batch requests.")
            return 0
        return run(rec, origin, env)


if __name__ == "__main__":
    sys.exit(main())
