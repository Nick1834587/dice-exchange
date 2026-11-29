"""Rebuild the self-contained docs/index.html from the shared Python engine."""

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine import draw_round, settle


def build_challenge(seed):
    rng = random.Random(seed)
    rounds = []
    for _ in range(8):
        deal = draw_round(rng, 0.25)
        quotes = []
        for width in (1, 2, 3):
            bid, ask = deal.fair_value - width, deal.fair_value + width
            action, points = settle(deal, bid, ask)
            quotes.append(dict(width=width, bid=bid, ask=ask, action=action, points=points))
        rounds.append(dict(
            dice=[deal.public, deal.private, deal.last], fair=deal.fair_value,
            total=deal.total, estimate=deal.estimate, informed=deal.informed,
            offset=deal.offset, quotes=quotes,
        ))
    return dict(seed=seed, rounds=rounds)


def render():
    template = Path(__file__).with_name("preview.template.html").read_text(encoding="utf-8")
    challenges = [build_challenge(seed) for seed in range(417, 429)]
    data = json.dumps(challenges, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return template.replace("__PYTHON_CHALLENGES__", data)


if __name__ == "__main__":
    path = ROOT / "docs" / "index.html"
    path.parent.mkdir(exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(render())
    print(f"Wrote {path}")
