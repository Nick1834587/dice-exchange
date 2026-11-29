"""Shared dice, trader and settlement rules for Dice Exchange."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Round:
    public: int
    private: int
    last: int
    informed: bool
    offset: int

    @property
    def total(self):
        return self.public + self.private + self.last

    @property
    def fair_value(self):
        return self.public + 7  # Each hidden die averages 3.5.

    @property
    def estimate(self):
        if self.informed:
            return self.public + self.private + 3.5
        # A casual trader has a personal reason to buy or sell.
        return self.fair_value + self.offset


def draw_round(rng, informed_share):
    dice = [rng.randint(1, 6) for _ in range(3)]
    return Round(*dice, rng.random() < informed_share, rng.randint(-4, 4))


def settle(deal, bid, ask):
    """Return the trader's action and the market maker's points for one unit."""
    if not 3 <= bid < ask <= 18:
        raise ValueError("Use prices from 3 to 18, with your buy price below your sell price.")
    if deal.estimate > ask:
        return "buy", ask - deal.total
    if deal.estimate < bid:
        return "sell", deal.total - bid
    return "pass", 0
