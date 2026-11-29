"""Does periodically forgetting old trades improve quotes after the market changes?

Each paired session has an unannounced checkpoint. In the shift scenario the
informed share increases at that round; the stationary control keeps its initial
share. Both scenarios use the same checkpoint, rolls, trader-type uniforms and
casual offsets. Both makers within a scenario face identical traders. One maker
keeps all observations. The other returns to the same flat prior at a fixed
cadence measured from round 1, independently of the checkpoint.

The primary outcome is each session's average points per offered round from the
checkpoint through the last round, including passes. The approximate 95% interval
uses the standard error of the paired session differences. Trajectory bins use
relative round zero for the checkpoint and include only complete windows common
to every possible checkpoint. Run `python regime_shift.py --help` for options.
"""

import argparse
import csv
import math
import random
import statistics
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import NamedTuple

from engine import draw_round, settle
from research import AdaptiveMaker


BIN_SIZE = 20


class PolicyMeans(NamedTuple):
    all_history_points: float
    reset_points: float
    all_history_wide_rate: float
    reset_wide_rate: float


def _average(pairs):
    return PolicyMeans(*(sum(values) / len(pairs) for values in zip(*pairs)))


def _play_session(seed, rounds, checkpoint, initial_share, post_share, reset_every):
    """Simulation knows the schedule. Makers see their own past quotes and reveals."""
    rng = random.Random(seed)
    history = AdaptiveMaker()
    periodic = AdaptiveMaker()
    outcomes = []
    for number in range(1, rounds + 1):
        if number > 1 and (number - 1) % reset_every == 0:
            periodic = AdaptiveMaker()
        history_width = history.choose_width()
        periodic_width = periodic.choose_width()
        share = post_share if number >= checkpoint else initial_share
        deal = draw_round(rng, share)
        fair = deal.fair_value
        action, history_points = settle(deal, fair - history_width, fair + history_width)
        history.observe(history_width, deal.private, action)
        action, reset_points = settle(deal, fair - periodic_width, fair + periodic_width)
        periodic.observe(periodic_width, deal.private, action)
        outcomes.append(PolicyMeans(history_points, reset_points, history_width == 3, periodic_width == 3))
    return outcomes


@dataclass(frozen=True)
class Comparison:
    scenario: str
    seed: int
    sessions: int
    rounds: int
    initial_share: float
    post_share: float
    change_min: int
    change_max: int
    reset_every: int
    all_history_points: float
    reset_points: float
    all_history_wide_rate: float
    reset_wide_rate: float
    paired_delta: float
    ci_low: float
    ci_high: float


@dataclass(frozen=True)
class Trajectory:
    scenario: str
    relative_start: int
    relative_end: int
    sessions: int
    all_history_points: float
    reset_points: float
    all_history_wide_rate: float
    reset_wide_rate: float


def run_experiment(*, seed=417, sessions=64, rounds=400, change_min=151, change_max=249,
                   reset_every=50, initial_share=0.20, changed_share=0.85):
    """Return post-checkpoint comparisons and checkpoint-aligned 20-round means."""
    if sessions < 2 or reset_every < 1 or not 1 <= change_min <= change_max <= rounds:
        raise ValueError("Use at least 2 sessions, a positive reset cadence and a checkpoint range within the session.")
    if not all(math.isfinite(s) and 0 <= s <= 1 for s in (initial_share, changed_share)):
        raise ValueError("Informed shares must be finite numbers from 0 to 1.")

    # Use separate random streams so checkpoint timing cannot change the deals.
    master = random.Random(seed)
    schedule = random.Random(master.getrandbits(128))
    deals = random.Random(master.getrandbits(128))
    scenarios = {"shift": changed_share, "stationary": initial_share}
    post_means = {name: [] for name in scenarios}
    pre_bins = (change_min - 1) // BIN_SIZE
    post_bins = (rounds - change_max + 1) // BIN_SIZE
    bin_starts = range(-pre_bins * BIN_SIZE, post_bins * BIN_SIZE, BIN_SIZE)
    windows = {name: {offset: [] for offset in bin_starts} for name in scenarios}
    for _ in range(sessions):
        checkpoint = schedule.randint(change_min, change_max)
        deal_seed = deals.getrandbits(128)
        checkpoint_index = checkpoint - 1
        for name, post_share in scenarios.items():
            outcomes = _play_session(deal_seed, rounds, checkpoint, initial_share, post_share, reset_every)
            post_means[name].append(_average(outcomes[checkpoint_index:]))
            for offset in bin_starts:
                start = checkpoint_index + offset
                windows[name][offset].append(_average(outcomes[start:start + BIN_SIZE]))

    comparisons, trajectory = [], []
    for name, post_share in scenarios.items():
        differences = [v.reset_points - v.all_history_points for v in post_means[name]]
        delta = statistics.mean(differences)
        margin = 1.96 * statistics.stdev(differences) / math.sqrt(sessions)
        comparisons.append(Comparison(
            scenario=name, seed=seed, sessions=sessions, rounds=rounds, initial_share=initial_share,
            post_share=post_share, change_min=change_min, change_max=change_max, reset_every=reset_every,
            **_average(post_means[name])._asdict(), paired_delta=delta, ci_low=delta-margin, ci_high=delta+margin,
        ))
        for offset, session_means in windows[name].items():
            trajectory.append(Trajectory(
                scenario=name, relative_start=offset, relative_end=offset + BIN_SIZE - 1,
                sessions=sessions, **_average(session_means)._asdict(),
            ))
    return comparisons, trajectory


def _export(path, records, record_type):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=record_type.__dataclass_fields__)
        writer.writeheader()
        writer.writerows(asdict(record) for record in records)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=417)
    parser.add_argument("--sessions", type=int, default=64)
    parser.add_argument("--rounds", type=int, default=400)
    parser.add_argument("--change-min", type=int, default=151, help="earliest checkpoint, one-based")
    parser.add_argument("--change-max", type=int, default=249, help="latest checkpoint, inclusive")
    parser.add_argument("--reset-every", type=int, default=50, help="number of rounds between fresh priors")
    parser.add_argument("--initial-share", type=float, default=0.2)
    parser.add_argument("--changed-share", type=float, default=0.85)
    parser.add_argument("--output-dir", type=Path, help="write regime_shift.csv and regime_trajectory.csv here")
    args = vars(parser.parse_args())
    output_dir = args.pop("output_dir")
    try:
        summary, trajectory = run_experiment(**args)
    except ValueError as error:
        parser.error(str(error))

    print(f"Seed {args['seed']} | {args['sessions']} sessions x {args['rounds']} rounds"
          f" | reset every {args['reset_every']} rounds")
    print("After checkpoint: average points/round, paired difference and width-3 quote rates.")
    print("Scenario       All history    Reset     Reset - history [approx. 95% CI]    Wide: history / reset")
    for row in summary:
        print(f"{row.scenario:<12}   {row.all_history_points:>+9.4f}   {row.reset_points:>+7.4f}"
              f"   {row.paired_delta:>+8.4f} [{row.ci_low:+.4f}, {row.ci_high:+.4f}]"
              f"          {row.all_history_wide_rate:>6.2%} / {row.reset_wide_rate:.2%}")
    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)
        _export(output_dir / "regime_shift.csv", summary, Comparison)
        _export(output_dir / "regime_trajectory.csv", trajectory, Trajectory)
        print(f"Wrote regime_shift.csv and regime_trajectory.csv to {output_dir}")


if __name__ == "__main__":
    main()
