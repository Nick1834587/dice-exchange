import json
from pathlib import Path
import random
import re
import unittest

from demo.build_preview import render
from engine import draw_round, settle


class OfflinePreviewTests(unittest.TestCase):
    def test_published_preview_matches_builder(self):
        path = Path(__file__).resolve().parents[1] / "docs" / "index.html"
        self.assertEqual(path.read_text(encoding="utf-8"), render())

    def test_all_embedded_choices_match_seeded_python_game(self):
        data = re.search(r'<script type="application/json" id="deals">(.*?)</script>', render(), re.S)
        challenges = json.loads(data.group(1))
        self.assertEqual([challenge["seed"] for challenge in challenges], list(range(417, 429)))
        for challenge in challenges:
            rng = random.Random(challenge["seed"])
            self.assertEqual(len(challenge["rounds"]), 8)
            for entry in challenge["rounds"]:
                deal = draw_round(rng, 0.25)
                self.assertEqual(entry["dice"], [deal.public, deal.private, deal.last])
                self.assertEqual((entry["total"], entry["estimate"]), (deal.total, deal.estimate))
                self.assertEqual((entry["offset"], entry["informed"]), (deal.offset, deal.informed))
                self.assertEqual([quote["width"] for quote in entry["quotes"]], [1, 2, 3])
                for quote in entry["quotes"]:
                    width = quote["width"]
                    bid, ask = deal.fair_value - width, deal.fair_value + width
                    self.assertEqual((quote["bid"], quote["ask"]), (bid, ask))
                    self.assertEqual((quote["action"], quote["points"]), settle(deal, bid, ask))


if __name__ == "__main__":
    unittest.main()
