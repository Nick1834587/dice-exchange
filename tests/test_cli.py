import csv
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "research.py"


class CommandLineTests(unittest.TestCase):
    def test_csv_export_matches_report_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "study"
            command = [sys.executable, "-B", str(SCRIPT), "--shares", "0", "0.75",
                       "--sessions", "3", "--rounds", "5", "--seed", "17",
                       "--output-dir", str(out)]
            run = subprocess.run(command, cwd=folder, capture_output=True, text=True, check=True)
            self.assertIn("Seed 17", run.stdout)
            with (out / "exact.csv").open(encoding="utf-8", newline="") as stream:
                exact = list(csv.DictReader(stream))
            with (out / "simulation.csv").open(encoding="utf-8", newline="") as stream:
                simulation = list(csv.DictReader(stream))

        self.assertEqual(len(exact), 6)
        self.assertEqual(len(simulation), 8)
        self.assertEqual(set(exact[0]), {"informed_share", "width", "points_per_round", "fill_rate"})
        self.assertEqual(set(simulation[0]), {
            "informed_share", "seed", "sessions", "rounds_per_session", "strategy",
            "points_per_round", "fill_rate", "mean_max_drawdown", "delta_vs_fixed_2",
            "ci_low", "ci_high", "mean_final_share_estimate", "width_3_rate",
        })
        for share in (0, 0.75):
            theory = {int(r["width"]): r for r in exact if float(r["informed_share"]) == share}
            self.assertEqual(set(theory), {1, 2, 3})
            self.assertAlmostEqual(float(theory[2]["points_per_round"]), (16 - 19 * share) / 18)
            sample = {r["strategy"]: r for r in simulation if float(r["informed_share"]) == share}
            self.assertEqual(set(sample), {"fixed_1", "fixed_2", "fixed_3", "adaptive"})
            for strategy, row in sample.items():
                self.assertEqual((row["seed"], row["sessions"], row["rounds_per_session"]), ("17", "3", "5"))
                self.assertEqual(bool(row["mean_final_share_estimate"]), strategy == "adaptive")
                self.assertLessEqual(float(row["ci_low"]), float(row["delta_vs_fixed_2"]))
                self.assertLessEqual(float(row["delta_vs_fixed_2"]), float(row["ci_high"]))

    def test_invalid_share_rejected_before_writing(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "study"
            command = [sys.executable, "-B", str(SCRIPT), "--shares", "0.5", "nan", "--output-dir", str(out)]
            run = subprocess.run(command, cwd=folder, capture_output=True, text=True)
            self.assertEqual(run.returncode, 2)
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
