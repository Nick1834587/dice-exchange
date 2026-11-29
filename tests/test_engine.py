import random
import unittest
from fractions import Fraction
from itertools import product

from engine import Round, draw_round, settle


class MarketRulesTests(unittest.TestCase):
    def test_cash_flow_and_strict_quote_boundaries(self):
        # A casual trader's personal preference shifts its willingness to trade.
        # The terminal value stays 15 for all five orders.
        for offset, expected in [
            (-2, ("sell", 5)), (-1, ("pass", 0)), (0, ("pass", 0)),
            (1, ("pass", 0)), (2, ("buy", -3)),
        ]:
            deal = Round(4, 6, 5, False, offset)
            with self.subTest(offset=offset):
                self.assertEqual(deal.total, 15)
                self.assertEqual(deal.fair_value, 11)
                self.assertEqual(deal.estimate, 11 + offset)
                self.assertEqual(settle(deal, 10, 12), expected)

    def test_invalid_quotes(self):
        deal = Round(4, 6, 5, True, 0)
        for bid, ask in ((2, 9), (10, 19), (11, 10), (11, 11)):
            with self.subTest(bid=bid, ask=ask):
                with self.assertRaises(ValueError):
                    settle(deal, bid, ask)
        self.assertEqual(settle(deal, 3, 18), ("pass", 0))

    def test_exact_points_and_fills_by_enumeration(self):
        # For fixed trader type each enumerated state has equal probability.
        # Averaging across *all* offers includes the zero points from passes.
        targets = {
            False: ((Fraction(2, 3), Fraction(2, 3)),
                    (Fraction(8, 9), Fraction(4, 9)),
                    (Fraction(2, 3), Fraction(2, 9))),
            True: ((Fraction(-2, 3), Fraction(2, 3)),
                   (Fraction(-1, 6), Fraction(1, 3)), (0, 0)),
        }
        faces = range(1, 7)
        for informed, benchmarks in targets.items():
            offsets = [0] if informed else range(-4, 5)
            for width, (expected_points, expected_fill) in enumerate(benchmarks, 1):
                count = points = fills = 0
                for public, private, last, offset in product(faces, faces, faces, offsets):
                    deal = Round(public, private, last, informed, offset)
                    center = public + 7
                    action, score = settle(deal, center - width, center + width)
                    count += 1
                    points += score
                    fills += action != "pass"
                with self.subTest(informed=informed, width=width):
                    self.assertEqual(Fraction(points, count), expected_points)
                    self.assertEqual(Fraction(fills, count), expected_fill)

    def test_seed_and_informed_share_endpoints(self):
        def sample(share):
            rng = random.Random(1729)
            return [draw_round(rng, share) for _ in range(80)]

        self.assertEqual(sample(0.4), sample(0.4))
        self.assertEqual({deal.informed for deal in sample(0.4)}, {True, False})
        self.assertTrue(all(d.informed for d in sample(1)))
        self.assertTrue(all(not d.informed for d in sample(0)))


if __name__ == "__main__":
    unittest.main()
