#!/usr/bin/env python3
"""Regression checks for the two-pass DC measurement and campaign coverage."""
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from collect import batch_job_ids, margin, read, sweep_rows
from decks import LOAD_A, SUPPLIES, generate


def waveform():
    names = ["v(scan)", "v(pad)", "v(ain)", "v(y)", "i(vsense)", "i(vrail)", "i(vsink)"]
    points = []
    # The true path is 123 ohm. The only out-of-spec leakage, supply
    # current and Y occur at the interior point of the descending leg.
    for load in (0, LOAD_A):
        for i, v in enumerate([0, .01, .02, .01, 0]):
            points.append([i, v, v - 123 * load, .8 if i == 3 else 0,
                           load + (-170e-9 if i == 3 else 5e-9),
                           -1.1e-6 if i == 3 else -1e-9, load])
    return {"variables": [{"index": i, "name": name} for i, name in enumerate(names)], "points": points}


class BenchTest(unittest.TestCase):
    def test_batch_job_identity(self):
        self.assertEqual(batch_job_ids({}), [])
        self.assertEqual(batch_job_ids({"remote": {"job_id": "job-a"}}), ["job-a"])
        shards = {"remote": {"job_ids": ["job-a", "job-b"]}}
        self.assertEqual(batch_job_ids(shards), ["job-a", "job-b"])

    def test_direction_sign_load_and_temperature_limit(self):
        rows = list(sweep_rows(waveform(), .02, 25))
        failing = {(name, direction) for name, v, unit, lo, hi, direction in rows if margin(v, lo, hi) < 0}
        self.assertEqual(failing, {(name, "0.01 V down") for name in
                                   ("disabled Y", "tied supply current", "25 °C pad leakage")})
        for name, v, _, _, _, _ in rows:
            if name == "incremental resistance":
                self.assertAlmostEqual(v, 123)

    def test_corrupt_grid_and_missing_load_step(self):
        for col in (0, 1, 6):
            wave = waveform()
            wave["points"][8][col] += .01
            with self.assertRaises(ValueError):
                list(sweep_rows(wave, .02, 25))
        wave = waveform()
        wave["points"].pop()
        with self.assertRaises(ValueError):
            list(sweep_rows(wave, .02, 25))

    def test_campaign(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "requests"
            generate(out, Path(tmp))
            for v in SUPPLIES:
                req = read(out / f"dc_{round(100 * v)}.json")
                self.assertEqual(req["corners"]["temperature_c"], [-40, 25, 125])
                processes = req["corners"]["process"]
                self.assertEqual([p["name"] for p in processes], ["typical", "ff", "ss", "fs", "sf"])
                for p in processes:
                    passive = "typical" if p["name"] in ("fs", "sf") else p["name"]
                    self.assertEqual(p["sections"], [p["name"], f"diode_{passive}",
                                                     f"res_{passive}", f"moscap_{passive}"])
            requests = sorted(out.glob("mc_*.json"))
            self.assertEqual(len(requests), 26)
            for path in requests:
                req = read(path)
                self.assertEqual(req["monte_carlo"], {"n": 300, "seed": 20261027, "vary": "both"})
                self.assertEqual(req["corners"]["process"][0]["sections"],
                                 ["statistical", "diode_typical", "res_typical", "moscap_typical"])
                control = path.stem.split("_")[1]
                global_on = int(control in ("global", "both"))
                mismatch_on = int(control in ("mismatch", "both"))
                switches = f".param sw_stat_global={global_on} sw_stat_mismatch={mismatch_on}"
                self.assertIn(switches, path.with_suffix(".sp").read_text())


if __name__ == "__main__":
    unittest.main()
