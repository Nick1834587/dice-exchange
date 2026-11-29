# Dice Exchange

A Python market-making game with two reproducible experiments about adverse selection. You quote the sum of three dice. The trader who accepts your price may have seen one of the hidden dice.

**[Play eight rounds in your browser](https://nick1834587.github.io/dice-exchange/)** · **[Read the research note](reports/findings.md)** · **[Run the notebook in Colab](https://colab.research.google.com/github/Nick1834587/dice-exchange/blob/main/experiment.ipynb)**

Pick a quote, then see what each alternative would have earned on the same dice. You can also save the game to play offline. The Python desktop edition adds custom prices, a strategy lab and an exportable trade journal. [Download the offline game](https://github.com/Nick1834587/dice-exchange/raw/refs/heads/main/docs/index.html)

## The first trade

Suppose the public die is **6**. The two hidden dice average **7** together. You quote **11 bid / 15 ask** around a public estimate of **13**. A trader peeks at a second 6. Their estimate becomes **15.5**, so they buy from you for **15**. If the final die is 5, you sold a total of **17** and lose **2 play points**. Your quote was centered on a good estimate. The decision to accept it contained extra information.

![The Python trading desk showing a settled trade, the player's cumulative score and the same-roll benchmark](reports/trading-desk.png)

## What the experiment found

Among three symmetric quoting strategies, **±2 earns the most expected points until the informed share reaches 4/7**. Above that threshold, ±3 earns more. At 100% informed, the best of these three quotes earns exactly zero because every trader passes.

A Bayesian bot learns the share by watching which prices traders accept. When the simulated market jumped from 20% informed to 85%, a bot that restarted its estimate every 50 rounds earned **0.069 more points per offered round** after the change than a bot that remembered every trade. The same reset rule **cost 0.009 points** in the stationary control. Each estimate compares 64 paired sessions.

![The resetting bot widens its quotes after an unannounced shift. Both bots rarely choose wide quotes in the stationary control.](reports/regime-change.png)

## Run the experiments

From this directory, use Python 3.11 or later. The game uses Tkinter. The research and test suite use the Python standard library.

```sh
python dice_exchange.py
python research.py --output-dir results
python regime_shift.py --output-dir results
python -m unittest discover -s tests -v
```

The first study asks how far from the public estimate to quote as the chance of facing an informed trader increases. The second asks what happens to a learning strategy when the mix changes without warning. Both replay identical dice and counterparties across strategies and count every offered round, including passes.

The [worked notebook](experiment.ipynb) lets you change the trader mix, seed and reset interval. The [research note](reports/findings.md) includes the derivation, intervals, experimental controls and model limits. The [reference CSVs](results/) contain the values behind the figures.

To rebuild the offline browser game after editing the engine, run `python demo/build_preview.py`. To regenerate the two research figures, install Matplotlib and run `python reports/plot_studies.py`.

GitHub Pages serves the contents of `docs/` from the `gh-pages` branch. To publish an updated game, commit the rebuilt HTML on `main` and run `git subtree push --prefix docs origin gh-pages`.

## Project credits

Dice Exchange was developed with OpenAI Codex. All market data here comes from the dice model. The results measure points in that model.
