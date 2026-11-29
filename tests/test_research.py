import unittest
from unittest.mock import patch

from engine import Round
from research import AdaptiveMaker, exact_metrics, run_study


class ResearchTests(unittest.TestCase):
    def test_mixture_curves_and_crossover(self):
        for share in (0, 0.1, 4 / 7, 0.8, 1):
            expected = (
                ((2 - 4 * share) / 3, 2 / 3),
                ((16 - 19 * share) / 18, (4 - share) / 9),
                (2 * (1 - share) / 3, 2 * (1 - share) / 9),
            )
            for width, (points, fill) in enumerate(expected, 1):
                with self.subTest(share=share, width=width):
                    result = exact_metrics(share, width)
                    self.assertAlmostEqual(result.points_per_round, points)
                    self.assertAlmostEqual(result.fill_rate, fill)

        def difference(share):
            return (exact_metrics(share, 2).points_per_round
                    - exact_metrics(share, 3).points_per_round)

        self.assertAlmostEqual(difference(4 / 7), 0)
        self.assertGreater(difference(4 / 7 - 0.01), 0)
        self.assertLess(difference(4 / 7 + 0.01), 0)

    def test_learner_updates_from_revealed_die_and_order(self):
        maker = AdaptiveMaker()
        self.assertAlmostEqual(maker.share_estimate, 0.5)
        self.assertEqual(maker.choose_width(), 2)
        # At width 2 with hidden die 6, all informed traders buy and 2/9
        # of casual traders buy. Update the uniform prior on the share grid.
        grid = [i / 50 for i in range(51)]
        likelihoods = [q + (1 - q) * 2 / 9 for q in grid]
        posterior_mean = sum(q * w for q, w in zip(grid, likelihoods)) / sum(likelihoods)
        maker.observe(2, 6, "buy")
        self.assertAlmostEqual(maker.share_estimate, posterior_mean)
        self.assertEqual(maker.choose_width(), 3)
        # A buy at width 3 can only come from a casual trader.
        maker.observe(3, 6, "buy")
        self.assertLess(maker.share_estimate, posterior_mean)

    def test_deterministic_paired_sessions(self):
        settings = dict(seed=523, sessions=4, rounds=16)
        rows = run_study(0.6, **settings)
        self.assertEqual(rows, run_study(0.6, **settings))
        # Force the learner to quote the control width. Any independent deals
        # or unpaired uncertainty calculation would generally give a difference.
        with patch.object(AdaptiveMaker, "choose_width", return_value=2):
            paired = {row.strategy: row for row in run_study(0.6, **settings)}
        a, b = paired["adaptive"], paired["fixed_2"]
        self.assertEqual(a.points_per_round, b.points_per_round)
        self.assertEqual(a.fill_rate, b.fill_rate)
        self.assertEqual(a.mean_max_drawdown, b.mean_max_drawdown)
        self.assertEqual((a.delta_vs_fixed_2, a.ci_low, a.ci_high), (0, 0, 0))

    def test_quotes_precede_reveal_and_ignore_hidden_trader_type(self):
        def trace(deal, share):
            events = []

            class ObservedMaker(AdaptiveMaker):
                def choose_width(self):
                    width = super().choose_width()
                    events.append(("quote", width))
                    return width

                def observe(self, width, private_die, action):
                    events.append(("reveal", width, private_die, action))
                    return super().observe(width, private_die, action)

            def draw(rng, true_share):
                events.append(("draw",))
                return deal

            with patch("research.AdaptiveMaker", ObservedMaker), patch("research.draw_round", draw):
                run_study(share, seed=7, sessions=2, rounds=3)
            return events

        # Both traders buy at half-width 1 or 2 and pass at 3. The market
        # maker observes the same evidence even though payoffs and types differ.
        informed = trace(Round(4, 6, 1, True, 0), 1)
        casual = trace(Round(4, 6, 6, False, 3), 0)
        self.assertEqual(informed, casual)
        self.assertEqual([event[0] for event in informed], ["quote", "draw", "reveal"] * 6)
        self.assertEqual(informed[0], ("quote", 2))

    def test_fixed_simulations_track_theoretical_expectations(self):
        # Reproducible sample, with tolerances wider than ordinary sampling
        # error. The exhaustive enumeration separately establishes exact values.
        rows = {row.strategy: row for row in run_study(0.37, seed=83, sessions=25, rounds=200)}
        for width in (1, 2, 3):
            expected = exact_metrics(0.37, width)
            row = rows[f"fixed_{width}"]
            with self.subTest(width=width):
                self.assertAlmostEqual(row.fill_rate, expected.fill_rate, delta=0.04)
                self.assertAlmostEqual(row.points_per_round, expected.points_per_round, delta=0.13)

    def test_per_session_risk_and_total_points(self):
        deal = Round(4, 6, 6, True, 0)
        with patch("research.draw_round", return_value=deal):
            rows = {row.strategy: row for row in run_study(1, seed=1, sessions=2, rounds=3)}
        # With a terminal value of 16, the informed trader buys at asks of
        # 12 and 13, and passes at 14. Risk resets at the start of each session.
        for name, expected in [("fixed_1", (-4, 1, 12)), ("fixed_2", (-3, 1, 9)),
                               ("fixed_3", (0, 0, 0))]:
            row = rows[name]
            self.assertEqual((row.points_per_round, row.fill_rate, row.mean_max_drawdown), expected)

    def test_interval_uses_paired_session_differences(self):
        deals = [Round(4, 6, 6, True, 0), Round(4, 1, 1, False, 4)]
        with patch("research.draw_round", side_effect=deals):
            rows = {row.strategy: row for row in run_study(0.5, sessions=2, rounds=1)}
        # Width 3 gains 3 and 1 points over width 2 in the two sessions.
        # Their mean is 2 and the sample standard error of the mean is 1.
        row = rows["fixed_3"]
        self.assertEqual(row.delta_vs_fixed_2, 2)
        self.assertAlmostEqual(row.ci_low, 2 - 1.96)
        self.assertAlmostEqual(row.ci_high, 2 + 1.96)

    def test_invalid_study_settings(self):
        for share in (-0.01, 1.01, float("inf"), float("nan")):
            with self.subTest(share=share):
                with self.assertRaises(ValueError):
                    exact_metrics(share, 1)
                with self.assertRaises(ValueError):
                    run_study(share, sessions=2, rounds=1)
        for sessions, rounds in ((1, 2), (2, 0)):
            with self.assertRaises(ValueError):
                run_study(0.5, sessions=sessions, rounds=rounds)


if __name__ == "__main__":
    unittest.main()
