# When should a market maker forget?

An informed trader can choose when to accept a stale price. In Dice Exchange, widening a quote can reduce that loss, but it also drives away casual traders. Two experiments ask when the trade-off favors a wider quote and whether a market maker can recognize a change from its own trading history.

## 1. A market small enough to solve

Each new round has three independent, fair six-sided dice. One is public. A maker posts a bid and an ask for one unit of the final sum. With probability *p*, the trader knows the first hidden die and uses its conditional expectation of the sum. Otherwise its personal value is the public estimate plus a uniformly drawn integer from −4 through +4, independent of the hidden dice.

Traders buy if their value is strictly above the ask and sell if it is strictly below the bid. Equality produces a pass. A maker who sells earns ask minus final sum. A maker who buys earns final sum minus bid. All scores below divide by **offered rounds**, so a pass earns zero in the average.

Write *w* for the number of points on either side of the public estimate. At width 2 a casual trader buys or sells on four of nine offsets. Each casual fill earns 2 points on average, giving **8/9 points per offered casual round**. Only hidden dice 1 and 6 induce informed trades at this width. Each gives the informed trader a half-point advantage, costing the maker **1/6 point per offered informed round**.

| Half-width | Expected points per offered round | Probability of a trade |
| --- | --- | --- |
| ±1 | (2 − 4p) / 3 | 2/3 |
| ±2 | (16 − 19p) / 18 | (4 − p) / 9 |
| ±3 | 2(1 − p) / 3 | 2(1 − p) / 9 |

Subtract the ±3 expectation from the ±2 expectation and the difference is **(4 − 7p) / 18**. They tie at *p* = **4/7**, each earning **2/7** points per offered round. Width 1 trails width 2 across the entire interval. Curious detail: at width 1 the fill rate is always 2/3, even as expected points fall from +2/3 to −2/3. Counting trades alone can hide a deteriorating market.

![Exact expected returns of the three widths and simulated learner performance relative to fixed ±2](adverse-selection.png)

## 2. Estimating who is on the other side

The adaptive maker starts with equal weight on 51 possible informed shares from 0% through 100%. It first quotes the width with the highest expected points under its current estimate. After settlement it observes its own trader’s action and the now-revealed first hidden die. It updates the weight on each candidate using the probability of that action given the die and its posted quote. The trader type, personal preference and unchosen quotes’ outcomes are withheld from the bot.

In each market, each of 64 independently seeded sessions starts the learner over. Within a session, the learner and three fixed strategies face the same 250 new rounds. Each quote precedes its round’s reveal. Each interval below is a normal approximation using the standard error of **paired session differences** against fixed ±2. Master seed 417 generated the reference results.

| True informed share | Adaptive minus fixed ±2, points/round | Approx. 95% interval |
| --- | ---: | ---: |
| 25% | −0.0022 | [−0.0061, +0.0016] |
| 50% | −0.0196 | [−0.0326, −0.0067] |
| 75% | +0.0537 | [+0.0351, +0.0723] |

At 50%, width 2 is still the better fixed quote. Sometimes the learner infers that width 3 would be better and pays for that uncertainty. At 75%, adaptive quoting wins against fixed ±2, but takes only 6.66% of trades versus the baseline’s 36.42%. Over these sessions its maximum peak-to-trough loss averaged 2.20 points, compared with 14.91 points for fixed ±2. Maximum drawdown here starts from an initial score of zero and depends on the order of trades. [Full stationarity study](../results/simulation.csv)

## 3. What if the market changes mid-session?

Both makers use the same Bayesian update. One remembers every trade. The other returns to its initial prior every 50 rounds, on a schedule chosen in advance. The simulator draws a hidden checkpoint uniformly from rounds 151 through 249 of each 400-round session. At that checkpoint the informed share jumps from 20% to 85%. A matched control keeps it at 20%. The two scenarios share the same dice, trader-type random draws, casual preferences and checkpoint. Neither maker receives a change signal.

The outcome is each session’s mean points per offered round from the checkpoint onward, then the average across the 64 sessions. Each session has equal weight even when the checkpoint arrives earlier.

| Scenario | Keep all history | Reset every 50 | Paired gain from reset | Approx. 95% interval |
| --- | ---: | ---: | ---: | ---: |
| 20% → 85% informed | +0.0181 | +0.0875 | **+0.0693** | [+0.0525, +0.0861] |
| 20% throughout | +0.7167 | +0.7074 | **−0.0093** | [−0.0172, −0.0013] |

After the shift, the resetting maker used ±3 on 86.0% of offered rounds. The all-history maker used it on 4.2%. Old observations were plentiful and had supported a narrow quote. In the stationary control those same old observations remained informative. Starting over introduced avoidable estimation error.

![Use of the widest quote before and after the checkpoint, in changing and stationary markets](regime-change.png)

A second run with seed 2026 and 128 sessions gave a reset gain of **+0.0877** after the shift and **−0.0099** in the control. Reproduce it with `python regime_shift.py --seed 2026 --sessions 128`. [Reference results](../results/regime_shift.csv) · [Change-aligned trajectories](../results/regime_trajectory.csv)

## Interpretation and a next experiment

Every trade settles immediately. The model excludes persistent inventory, fees, latency, competition among makers and strategic responses to earlier quotes. The 4/7 threshold depends on the dice, the particular casual-trader distribution and the three symmetric quote choices. The experiments establish the behavior of these policies under those assumptions. They provide no empirical estimate of returns on an exchange.

A testable extension is to reverse the jump from 85% to 20%. Wide quotes fill infrequently, so a maker may receive different evidence on the way down. Before running it, predict which maker will narrow first and write down a measure of response time. The [notebook](../experiment.ipynb) and `python regime_shift.py --help` expose the experiment’s inputs.

The economic motivation is adverse selection in dealer markets. Glosten and Milgrom showed how differences in trader information can produce a bid–ask spread. The dice game uses its own finite payoff distribution, posted quote choices and trader rules. [Glosten & Milgrom, *Journal of Financial Economics* (1985)](https://milgrom.people.stanford.edu/wp-content/uploads/1984/09/Bid-Ask-and-Transaction-Prices.pdf)
