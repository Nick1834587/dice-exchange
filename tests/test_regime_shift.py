import csv
import math
from pathlib import Path
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engine import draw_round
from regime_shift import AdaptiveMaker, PolicyMeans, _play_session, run_experiment


class RegimeShiftTests(unittest.TestCase):
    def test_control_and_shift_share_the_same_rolls_and_offsets(self):
        def play(post_share):
            seen = []

            def draw(rng, share):
                deal = draw_round(rng, share)
                seen.append(deal)
                return deal

            with patch("regime_shift.draw_round", side_effect=draw):
                outcomes = _play_session(79, 40, 18, 0, post_share, 10)
            return seen, outcomes

        changed, shift_scores = play(1)
        control, control_scores = play(0)
        self.assertEqual(shift_scores[:17], control_scores[:17])
        for number, (a, b) in enumerate(zip(changed, control), start=1):
            self.assertEqual((a.public, a.private, a.last, a.offset), (b.public, b.private, b.last, b.offset))
            self.assertEqual(a.informed, number >= 18)
            self.assertFalse(b.informed)

    def test_prior_restarts_on_calendar_and_before_drawing_the_next_round(self):
        draws = []
        initializations = []

        def draw(rng, share):
            draws.append(share)
            return draw_round(rng, share)

        def maker():
            initializations.append(len(draws))
            return AdaptiveMaker()

        with patch("regime_shift.draw_round", side_effect=draw), patch("regime_shift.AdaptiveMaker", side_effect=maker):
            _play_session(55, 10, 6, 0.2, 0.85, 3)
        self.assertEqual(initializations, [0, 0, 3, 6, 9])
        self.assertEqual(draws, [0.2] * 5 + [0.85] * 5)

    def test_each_session_has_one_vote_and_post_period_includes_checkpoint(self):
        checkpoints = []

        def play(seed, rounds, checkpoint, initial_share, post_share, reset_every):
            if post_share != initial_share:
                checkpoints.append(checkpoint)
            payoffs = [-1000] * (checkpoint - 1) + [checkpoint] + [0] * (rounds - checkpoint)
            return [PolicyMeans(0, payoff, 0, 1) for payoff in payoffs]

        with patch("regime_shift._play_session", side_effect=play):
            results, _ = run_experiment(seed=79, sessions=16, rounds=70, change_min=15, change_max=40)
        self.assertGreater(len(set(checkpoints)), 1)
        session_means = [checkpoint / (70 - checkpoint + 1) for checkpoint in checkpoints]
        delta = statistics.mean(session_means)
        margin = 1.96 * statistics.stdev(session_means) / math.sqrt(len(session_means))
        for result in results:
            self.assertEqual(result.paired_delta, delta)
            self.assertAlmostEqual(result.ci_low, delta - margin)
            self.assertAlmostEqual(result.ci_high, delta + margin)

    def test_no_resets_gives_exactly_matching_policies_and_zero_interval(self):
        results, trajectory = run_experiment(
            seed=7, sessions=4, rounds=80, change_min=31, change_max=41, reset_every=100,
        )
        for result in results:
            self.assertEqual((result.paired_delta, result.ci_low, result.ci_high), (0, 0, 0))
            self.assertEqual(result.all_history_wide_rate, result.reset_wide_rate)
        self.assertEqual({row.relative_start for row in trajectory}, {-20, 0, 20})
        for row in trajectory:
            self.assertEqual(row.relative_end, row.relative_start + 19)
            self.assertEqual(row.all_history_points, row.reset_points)
            self.assertEqual(row.all_history_wide_rate, row.reset_wide_rate)

    def test_cli_writes_reproducible_files_for_both_scenarios(self):
        script = Path(__file__).resolve().parents[1] / "regime_shift.py"
        with TemporaryDirectory() as directory:
            args = [sys.executable, "-B", str(script), "--sessions", "3", "--rounds", "60",
                    "--change-min", "21", "--change-max", "35", "--seed", "91", "--output-dir", directory]
            subprocess.run(args, check=True, capture_output=True)
            files = [Path(directory) / name for name in ("regime_shift.csv", "regime_trajectory.csv")]
            for file in files:
                with file.open(newline="", encoding="utf-8") as data:
                    self.assertEqual({r["scenario"] for r in csv.DictReader(data)}, {"shift", "stationary"})
            first = [file.read_bytes() for file in files]
            subprocess.run(args, check=True, capture_output=True)
            self.assertEqual(first, [file.read_bytes() for file in files])


if __name__ == "__main__":
    unittest.main()
