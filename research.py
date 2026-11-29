"""Exact pricing and a reproducible, paired experiment for Dice Exchange.

Run `python research.py --help` for the command-line study.
"""

import argparse
import csv
import math
import random
import statistics
from dataclasses import asdict, dataclass
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple, Optional

from engine import draw_round, settle


WIDTHS = (1, 2, 3)
DEFAULT_SHARES = (0.0, 0.25, 0.5, 0.75, 1.0)
DEFAULT_SEED = 417
DEFAULT_SESSIONS = 64
DEFAULT_ROUNDS = 250


class Metrics(NamedTuple):
    points_per_round: float
    fill_rate: float


def _endpoint_metrics(width):
    """Exact conditional averages for a casual trader and an informed trader."""
    # Casual offsets are uniform over -4,...,4 and ties pass. Their decision
    # is independent of the hidden dice, so the maker earns width per fill on average.
    casual_fill = Fraction(2 * (4 - width), 9)
    casual = (width * casual_fill, casual_fill)

    # The peek changes fair value by private_die - 3.5. If its magnitude exceeds
    # width, the trader takes the excess as the maker's expected loss.
    excesses = [abs(die - Fraction(7, 2)) - width for die in range(1, 7)]
    filled = [excess for excess in excesses if excess > 0]
    informed = (-sum(filled, Fraction(0)) / 6, Fraction(len(filled), 6))
    return casual, informed


_ENDPOINTS = {width: _endpoint_metrics(width) for width in WIDTHS}
_CASUAL_EV = {width: float(casual[0]) for width, (casual, informed) in _ENDPOINTS.items()}
_EV_CHANGE = {width: float(informed[0] - casual[0])
              for width, (casual, informed) in _ENDPOINTS.items()}


def _validate_share(informed_share):
    if not math.isfinite(informed_share) or not 0 <= informed_share <= 1:
        raise ValueError("Informed share must be a finite number from 0 to 1.")


def exact_metrics(informed_share, width):
    """Return the exact model mean and fill probability, rounded only for display/use."""
    _validate_share(informed_share)
    if width not in WIDTHS:
        raise ValueError("Half-width must be 1, 2 or 3.")
    share = Fraction(str(informed_share))
    casual, informed = _ENDPOINTS[width]
    return Metrics(*(float((1 - share) * c + share * i) for c, i in zip(casual, informed)))


_SHARE_GRID = tuple(i / 50 for i in range(51))


@lru_cache(maxsize=54)
def _log_likelihoods(width, private_die, action):
    """log P(action | quoted width, revealed first hidden die, candidate share)."""
    difference = private_die - 3.5
    informed_action = "pass"
    if difference > width:
        informed_action = "buy"
    elif difference < -width:
        informed_action = "sell"
    informed_probability = int(informed_action == action)

    # A casual trader buys for offsets > width, sells for offsets < -width,
    # and passes inside or exactly on the quote. Each offset is equally likely.
    casual_probability = (2 * width + 1) / 9 if action == "pass" else (4 - width) / 9
    likelihoods = [(1 - share) * casual_probability + share * informed_probability
                   for share in _SHARE_GRID]
    return tuple(math.log(p) if p > 0 else -math.inf for p in likelihoods)


class AdaptiveMaker:
    """Learn a stationary hidden share from one's own past quotes and reveals.

    All 51 candidate shares begin equally likely. The quote uses their posterior
    mean since expected points are linear in the share. At each available width
    an order has different probabilities under the two types, conditional on the
    revealed private die. Thus the greedy policy can learn even at width 3,
    where a fill identifies a casual trader. No true type or offset is supplied.
    """

    def __init__(self):
        self._log_weights = [0.0] * len(_SHARE_GRID)

    @property
    def share_estimate(self):
        largest = max(self._log_weights)
        weights = [math.exp(value - largest) for value in self._log_weights]
        return sum(share * weight for share, weight in zip(_SHARE_GRID, weights)) / sum(weights)

    def choose_width(self):
        share = self.share_estimate
        return max(WIDTHS, key=lambda width: _CASUAL_EV[width] + share * _EV_CHANGE[width])

    def observe(self, width, private_die, action):
        if width not in WIDTHS or private_die not in range(1, 7) or action not in ("buy", "sell", "pass"):
            raise ValueError("Observation needs a valid half-width, die and trader action.")
        likelihoods = _log_likelihoods(width, private_die, action)
        self._log_weights = [old + new for old, new in zip(self._log_weights, likelihoods)]


@dataclass
class _SessionScore:
    points: int = 0
    fills: int = 0
    peak: int = 0
    max_drawdown: int = 0

    def record(self, action, points):
        self.fills += action != "pass"
        self.points += points
        self.peak = max(self.peak, self.points)
        self.max_drawdown = max(self.max_drawdown, self.peak - self.points)


@dataclass(frozen=True)
class Summary:
    informed_share: float
    seed: int
    sessions: int
    rounds_per_session: int
    strategy: str
    points_per_round: float
    fill_rate: float
    mean_max_drawdown: float
    delta_vs_fixed_2: float
    ci_low: float
    ci_high: float
    mean_final_share_estimate: Optional[float]
    width_3_rate: float


def run_study(informed_share, *, seed=DEFAULT_SEED, sessions=DEFAULT_SESSIONS, rounds=DEFAULT_ROUNDS):
    """Score future quotes and form a paired interval across independent sessions.

    Each session starts cold. The four strategies face the same rolls and
    traders, with no feedback from counterfactual trades reaching the learner.
    The approximate 95% interval is mean +/- 1.96 session-level standard errors
    for the difference in points per offered round against fixed width 2.
    """
    _validate_share(informed_share)
    if not isinstance(sessions, int) or sessions < 2 or not isinstance(rounds, int) or rounds < 1:
        raise ValueError("The study needs at least two sessions and one round per session.")
    seed_source = random.Random(seed)
    strategies = ("fixed_1", "fixed_2", "fixed_3", "adaptive")
    histories = {name: [] for name in strategies}
    final_estimates = []
    wide_quotes = 0
    for _ in range(sessions):
        rng = random.Random(seed_source.getrandbits(128))
        learner = AdaptiveMaker()
        scores = {name: _SessionScore() for name in strategies}
        for _ in range(rounds):
            chosen_width = learner.choose_width()
            deal = draw_round(rng, informed_share)
            fair = deal.fair_value
            for width in WIDTHS:
                action, points = settle(deal, fair - width, fair + width)
                scores[f"fixed_{width}"].record(action, points)
                if width == chosen_width:
                    scores["adaptive"].record(action, points)
                    learner.observe(width, deal.private, action)
            wide_quotes += chosen_width == 3
        final_estimates.append(learner.share_estimate)
        for name in strategies:
            histories[name].append(scores[name])

    baseline = histories["fixed_2"]
    total_rounds = sessions * rounds
    wide_rates = {"fixed_1": 0.0, "fixed_2": 0.0, "fixed_3": 1.0,
                  "adaptive": wide_quotes / total_rounds}
    results = []
    for name, history in histories.items():
        paired = [(score.points - ref.points) / rounds for score, ref in zip(history, baseline)]
        delta = statistics.mean(paired)
        margin = 1.96 * statistics.stdev(paired) / math.sqrt(sessions)
        results.append(Summary(
            informed_share=informed_share, seed=seed, sessions=sessions, rounds_per_session=rounds,
            strategy=name, points_per_round=sum(s.points for s in history) / total_rounds,
            fill_rate=sum(s.fills for s in history) / total_rounds,
            mean_max_drawdown=statistics.mean(s.max_drawdown for s in history),
            delta_vs_fixed_2=delta, ci_low=delta - margin, ci_high=delta + margin,
            mean_final_share_estimate=statistics.mean(final_estimates) if name == "adaptive" else None,
            width_3_rate=wide_rates[name],
        ))
    return results


def _write_csv(path, records):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--shares", nargs="+", type=float, default=DEFAULT_SHARES,
                        help="one or more true informed shares in [0,1] (default: 0 .25 .5 .75 1)")
    parser.add_argument("--sessions", type=int, default=DEFAULT_SESSIONS,
                        help=f"independent paired sessions per share (default: {DEFAULT_SESSIONS})")
    parser.add_argument("--rounds", type=int, default=DEFAULT_ROUNDS,
                        help=f"rounds per session (default: {DEFAULT_ROUNDS})")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="master seed (default: 417)")
    parser.add_argument("--output-dir", type=Path, help="write exact.csv and simulation.csv here")
    args = parser.parse_args()
    try:
        for share in args.shares:
            _validate_share(share)
        if args.rounds < 1 or args.sessions < 2:
            raise ValueError("Use at least 1 round and 2 sessions.")
    except ValueError as error:
        parser.error(str(error))

    exact_rows, simulation_rows = [], []
    print(f"Seed {args.seed} | {args.sessions} sessions x {args.rounds} rounds per share")
    for share in args.shares:
        print(f"\nInformed share {share:.2%}")
        print("Exact           points/round    fill rate")
        for width in WIDTHS:
            metrics = exact_metrics(share, width)
            exact_rows.append(dict(informed_share=share, width=width, **metrics._asdict()))
            print(f"fixed_{width}          {metrics.points_per_round:>+10.4f}    {metrics.fill_rate:>8.2%}")
        print("Simulation      points/round    fill rate    drawdown    delta vs fixed_2 [approx. 95% CI]")
        for row in run_study(share, seed=args.seed, sessions=args.sessions, rounds=args.rounds):
            simulation_rows.append(asdict(row))
            print(f"{row.strategy:<12}    {row.points_per_round:>+8.4f}    {row.fill_rate:>8.2%}"
                  f"    {row.mean_max_drawdown:>8.2f}    {row.delta_vs_fixed_2:>+7.4f}"
                  f" [{row.ci_low:+.4f}, {row.ci_high:+.4f}]")
    print("\nDrawdown is the average session's largest peak-to-trough drop in points.")
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        _write_csv(args.output_dir / "exact.csv", exact_rows)
        _write_csv(args.output_dir / "simulation.csv", simulation_rows)
        print(f"Wrote exact.csv and simulation.csv to {args.output_dir}")


if __name__ == "__main__":
    main()
