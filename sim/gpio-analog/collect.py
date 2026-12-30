"""Validate PVT coverage and reduce the full DC waveforms without interpolation."""
import itertools
import json
import math
import statistics
from pathlib import Path

from decks import (ANALOG_STEP_V, CURRENT_MAX, LEAK_25, LEAK_ALL, LOAD_A,
                   RESISTANCE_MAX, gpio, mc)


def read(path):
    return json.loads(path.read_text())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def batch_job_ids(env):
    remote = env.get("remote") or {}
    if "job_ids" in remote:
        return remote["job_ids"]
    return [remote["job_id"]] if remote.get("job_id") else []


def corners(request, report, origin, stem):
    env = report["environment"]
    require(env["backend"]["resolved"] == origin["backend"], "wrong simulation backend")
    require(report["provenance"]["deck"]["content_hash"] == "sha256:" + origin["model_sha256"],
            "wrong model library digest")
    include_hashes = {f["sha256"] for f in env["netlist_closure"]}
    require({origin["inputs"]["gpio_analog.spice"], origin["design_ngspice_sha256"]} <= include_hashes
            and env["netlist_sha256"] == origin["inputs"][stem + ".sp"], "wrong netlist or includes")
    if origin["backend"] == "batch":
        require(batch_job_ids(env) and any(
            f["kind"] == "library" and f["source_sha256"] == origin["model_sha256"]
            for f in env["staged_model_inputs"]), "no fleet job or pinned staged model")
    grid = request["corners"]
    n = request.get("monte_carlo", {}).get("n")
    if n:
        sampled = env["monte_carlo"]
        require(all(sampled[key] == value for key, value in request["monte_carlo"].items()),
                "sampling parameters differ from the request")
        require(len({c["monte_carlo"]["seed"] for c in report["corners"]}) == n,
                "missing or repeated Monte Carlo seed")
    expected = set(itertools.product([p["name"] for p in grid["process"]], grid["temperature_c"],
                                     range(n) if n else [None]))
    names = {m["name"] for m in request["measurements"]}
    for c in report["corners"]:
        idx = c["monte_carlo"]["sample_index"] if n else None
        key = c["process"], c["temperature_c"], idx
        require(key in expected, f"unexpected or duplicate unit {key}")
        expected.remove(key)
        require(c["status"] in ("pass", "fail") and c["engine_exit_code"] == 0,
                f"{key} {c['status']} {c['diagnostics']}")
        rows = c["measurements"]
        require(len(rows) == len(names) and {r["name"] for r in rows} == names, f"{key} missing measurements")
        for row in rows:
            require(row["status"] in ("pass", "fail") and math.isfinite(row["value"]),
                    f"{key} invalid {row['name']}")
    require(not expected, f"{len(expected)} missing corner/sample(s)")
    return report["corners"]


def sweep_rows(wave, supply, temp):
    n = round(supply / ANALOG_STEP_V)
    size = 2 * n + 1
    columns = {v["name"]: v["index"] for v in wave["variables"]}
    points = wave["points"]
    require(len(points) == 2 * size, f"expected two {size}-point DC sweeps, got {len(points)} samples")
    for i, (base, load) in enumerate(zip(points[:size], points[size:])):
        pad = min(i, 2 * n - i) * ANALOG_STEP_V
        direction = "turn" if i == n else "up" if i < n else "down"
        for sample, current in ((base, 0.0), (load, LOAD_A)):
            require(all(math.isfinite(v) for v in sample), f"non-finite point {i}")
            for name, expected, tol in (("v(scan)", i, 1e-8), ("v(pad)", pad, 1e-8),
                                        ("i(vsink)", current, 1e-15)):
                require(abs(sample[columns[name]] - expected) <= tol, f"{name} at point {i}")
        delta_i = load[columns["i(vsink)"]] - base[columns["i(vsink)"]]
        resistance = abs(load[columns["v(ain)"]] - base[columns["v(ain)"]]) / delta_i
        leak = base[columns["i(vsense)"]]
        results = [("pad leakage", leak, "A", -LEAK_ALL, LEAK_ALL),
                   ("tied supply current", -base[columns["i(vrail)"]], "A", None, CURRENT_MAX),
                   ("disabled Y", max(abs(sample[columns["v(y)"]]) for sample in (base, load)),
                    "V", None, gpio.VOL_MAX),
                   ("incremental resistance", resistance, "ohm", None, RESISTANCE_MAX)]
        if temp == 25:
            results.append(("25 °C pad leakage", leak, "A", -LEAK_25, LEAK_25))
        # A floating or clamped core input cannot pass on a small derivative alone.
        require(abs(base[columns["v(ain)"]] - pad) < 1e-6, f"unloaded AIN does not follow PAD at point {i}")
        for name, value, unit, lo, hi in results:
            yield name, value, unit, lo, hi, f"{pad:.2f} V {direction}"


def margin(value, lo, hi):
    return min(value - lo if lo is not None else math.inf, hi - value if hi is not None else math.inf)


def reduce_pvt(stem, request, units, job):
    rows, misses = {}, []
    specs = {m["name"]: m for m in request["measurements"]}
    for c in units:
        where = f"{c['process']}, {c['temperature_c']} °C"
        if stem.startswith("dc_"):
            v = int(stem.split("_")[1]) / 100
            # klt writes absolute paths on some clients. The artifact tree
            # travels with the record. Scope the lookup to this corner.
            recorded = Path(c["artifacts"]["waveform"])
            matches = [p for p in job.rglob(recorded.name)
                       if recorded.parts[-len(p.relative_to(job).parts):] == p.relative_to(job).parts]
            require(len(matches) == 1, f"waveform missing or ambiguous for {c['corner_id']}")
            values = sweep_rows(read(matches[0]), v, c["temperature_c"])
            where += f", {v:.2f} V"
        else:
            values = []
            for m in c["measurements"]:
                name = m["name"]
                limits = specs[name].get("limits", {})
                if stem.startswith("ac_"):
                    supply = int(stem.split("_")[1]) / 100
                    bias = {"cap_low": 0, "cap_mid": 0.5, "cap_high": 1}[name] * supply
                    require(m["value"] > 0, "non-positive pad capacitance")
                    name, detail = "1 MHz schematic C", f"{supply:.2f} V supply, {bias:g} V PAD"
                else:
                    name, rail = name.rsplit("_d", 1)
                    detail = f"{int(rail) / 100:.2f} V supply"
                values.append((name, m["value"], m["unit"], limits.get("min"), limits.get("max"), detail))
        for name, value, unit, lo, hi, position in values:
            gap = margin(value, lo, hi)
            # Unbounded informational rows show maximum C and minimum high voltage.
            rank = gap if math.isfinite(gap) else (value if name == "voh" else -value)
            location = f"{where}, {position}"
            if gap < 0:
                misses.append((stem, name, value, unit, lo, hi, location))
            if name not in rows or rank < rows[name][0]:
                rows[name] = (rank, value, unit, lo, hi, location)
    return rows, misses


def reduce_mc(request, units, yields):
    stats = []
    expected = {m["name"]: m["limits"] for m in request["measurements"]}
    measured = yields["measurements"]
    require(len(measured) == len(expected) and {m["name"] for m in measured} == expected.keys(),
            "missing or duplicate yield rows")
    for m in measured:
        name = m["name"]
        values = [next(r["value"] for r in c["measurements"] if r["name"] == name) for c in units]
        spread = statistics.pstdev(values)
        require(spread > 0, f"{name} has no measurable statistical spread")
        limits = expected[name]
        # klt yield's JSON round trip can differ by one ULP from the request.
        require(m["limits"].keys() == limits.keys() and
                all(math.isclose(m["limits"][k], v, rel_tol=1e-15) for k, v in limits.items()),
                f"{name} yield limits differ from the request")
        require(m["n"] == len(values) and m["errored"] == 0
                and m["inconclusive"] == 0 and m["failed_unmeasurable"] == 0
                and m["censored"] == 0, f"{name} yield coverage")
        ci = m["yield"]["empirical"]["confidence_interval"]["low"]
        misses = sum(margin(v, limits.get("min"), limits.get("max")) < 0 for v in values)
        require(math.isclose(m["yield"]["empirical"]["estimate"], 1 - misses / len(values)),
                f"{name} yield disagrees with the measured samples")
        ok = (m["status"] == "pass" and m["sample_size"]["verdict"] == "sufficient"
              and ci >= mc["TARGET_YIELD"])
        stats.append((name, m["unit"], min(values), max(values), spread, misses, len(values), ci,
                      limits.get("min"), limits.get("max"), ok))
    return stats
