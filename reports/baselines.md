# Baselines B1–B3

Research period only: the holdout from 1 Dec 2023 stays sealed. Costs on. Numbers come from `lab/results/baselines_proxy.json` and `lab/results/baselines_tradeable.json`.

## Long history (PROXY data), May 1996 to Nov 2023

| | CAGR | Sharpe | Max drawdown |
|---|---|---|---|
| B1 Global equities, buy and hold | 7.7% | 0.34 | -50.1% |
| B2 60/40 equities/bonds, yearly | 6.9% | 0.41 | -24.7% |
| B3 Cash at Bank Rate | 2.7% | n/a | 0.0% |

B1's worst fall bottomed on 2003-03-12; its longest spell below a previous high was 77 months.

## Real LSE lines (VWRP, VAGS), Jul 2019 to Nov 2023

| | CAGR | Sharpe | Max drawdown |
|---|---|---|---|
| B1 Global equities, buy and hold | 7.6% | 0.44 | -25.1% |
| B2 60/40 equities/bonds, yearly | 3.8% | 0.28 | -16.4% |
| B3 Cash at Bank Rate | 1.4% | n/a | 0.0% |

B1's worst fall bottomed on 2020-03-23; its longest spell below a previous high was 20 months.

## Notes

- All returns in GBP, after trading costs (0.10% or 0.25% a side by line). Fund charges are inside the prices.
- B1 buys once. B2 rebalances at each year end and fills the next day. B3 earns Bank Rate less 0.10% a year.
- Sharpe is measured against Bank Rate. Cash has almost no volatility, so its Sharpe is n/a.
- PROXY data stands in for the real lines before they existed: see `data/quality.md` for how closely each tracks.
- Code c68d6d6, proxy data hash 7155259bebf3.
