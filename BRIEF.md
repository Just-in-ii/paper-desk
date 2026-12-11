# Wind Tunnel: build brief for Claude Code

> Written 28 Nov 2026. Read this whole file before writing any code.

---

## 0. How to start (for the owner)

1. Make an empty **private** GitHub repo called `wind-tunnel` (Claude Code can do this and clone it for you).
2. Put this file in the folder as `BRIEF.md`.
3. Open Claude Code in that folder and paste:
   > Read BRIEF.md in full. Create CLAUDE.md from section 4, then do Phase 1 only. I'm not a coder, so explain any step I have to do by hand, click by click.
4. Do one phase per session. Start each new session with:
   > Read CLAUDE.md and BRIEF.md, then do Phase N.

---

## 1. What this is, in one paragraph

A strategy lab with a slow paper-trading desk on the end. Claude Code proposes and codes simple, rules-based strategies for liquid UK-listed ETFs. A deterministic engine (no AI) tests them with realistic costs and a set of gates designed to kill strategies that only look good by luck. Grok, called through the xAI API, acts as an independent reviewer that tries to break each survivor. Anything that passes goes to a paper desk that runs daily on GitHub Actions and posts a monthly "order ticket" as a GitHub issue. If it ever goes live, the owner places the handful of monthly trades by hand in an ISA. **No AI places orders.**

Alongside it runs a **fast lane** (section 17): daily signals, trades a few times a week, **paper only**. Its one job is to find out whether trading more often beats the slow lane after costs.

## 2. Honest expectations (read before building)

- Most ideas will fail the gates. That means the lab is working, not broken.
- The realistic best case is a rules-based portfolio that earns roughly what a global tracker earns, with smaller crashes. Trend strategies have had multi-year flat spells. This is not a money machine.
- If nothing beats the baselines (section 8), the lab's answer is "buy the global tracker in your ISA and stop". That's a valid, cheap result.
- The fast lane will most likely lose to the slow lane once costs are counted. A buy-and-sell round trip costs about 0.2%, so 100 full-pot round trips a year cost about 20% of the pot before any profit. Finding that out on paper is the point.
- Hobby project. Not financial advice.

## 3. Where this came from: what we kept and what we dropped

| Source | Kept | Dropped |
|---|---|---|
| Memecoin paper desk (Oct 2026) | Paper first. Log every "no" with its reason. Model costs and slippage. Run on GitHub Actions, manage from phone. | Memecoins (negative-sum, insider launches, slippage eats copiers). Public repo (old transaction data stayed in git history). Unclear triggers (the desk kept running from a trigger nobody could find). |
| "Overnight AI quant researcher" post (Nov 2026) | AI decides what to test, software does the maths. Scramble (permutation) test. Walk-forward. Walk-forward scramble. Slow path to real money with a kill switch. | Leveraged crypto futures. Unattended overnight loops burning tokens (optional later, with a budget cap). |
| Conversation with a quant practitioner (Nov 2026) | Trade slowly (monthly) in liquid instruments, where costs are small and we're not competing with quant funds. Trend and momentum on ETFs. | High- and mid-frequency stat arb. |
| Grok Bot + Jev + Freqtrade post (28 Nov 2026) | Segregation of duties: preparer, reviewer, executor, authoriser. Hard limits in a config file no AI can edit. AI is read-only. Dry run first. | Perpetual futures (FCA retail ban on crypto derivatives). Jev. The missing link where an AI-approved trade reaches the executor: here the owner is that link. |
| An earlier AI side project (Aug 2026) | CLAUDE.md as memory. Cross-model challenger that never sees the first model's reasoning. One round only; code resolves, not debate. Benchmark against "did nothing". GitHub issues as reports. | — |
| FX idea (memecoin write-up) | FX pairs as research data. | Live FX. UK retail FX means spread bets or CFDs, which are leveraged derivatives. Research only. |

---

## 4. CLAUDE.md (create this file from this section in Phase 1)

**Project.** Wind Tunnel: a strategy lab plus a slow paper desk for UK-listed ETFs. Full spec in BRIEF.md.

**Working style.** The owner is not a coder, directs in plain English, often from a phone, and likes audit framing. Make routine build decisions yourself and flag risks as you go. Ask the owner only about money, limits, gate thresholds, or anything irreversible. Explain every manual step click by click. Keep reports short enough to read on a phone.

**Hard rules**

1. **No real money.** The code never places orders. At the Track stage it writes an order ticket and the owner trades by hand.
2. **AI never makes the trading decision at runtime.** Strategies are Python code with parameters fixed before testing. Claude and Grok may propose ideas, write code and review results. Reason: an LLM's opinion can't be backtested honestly, because it was trained on what happened next.
3. **Every number comes from the engine.** Any figure in a report or chat reply must trace to a file in `lab/results/` or `desk/state/`. Never estimate or recall a performance number.
4. **The goalposts are the owner's.** `config/limits.yaml` and `config/gates.yaml` are read-only for AI. This is enforced by Claude Code deny rules and a hash check. If you think a threshold is wrong, say so. Don't change it.
5. **The holdout is sealed.** Data from `holdout_start` (in `gates.yaml`) onward is read only by `lab/holdout.py`, once per strategy version, and every run is logged in `lab/holdout_log.csv`. An idea that fails the holdout is dead. Tweaking it and retrying on the same holdout is not allowed.
6. **Log every trial.** Every strategy and parameter set evaluated gets a line in `lab/trials.csv`, including failures and abandoned ideas. The pass bar rises with the number of ideas tried (section 9).
7. **Costs are always on.** Never report a backtest without costs.
8. **UK constraints.** Tradeable means UCITS ETFs on the London Stock Exchange, long-only, no leverage (ISA-compatible). No crypto derivatives. Crypto and FX are research-only.
9. **One scheduler, one kill switch.** Every scheduled job lives in `.github/workflows/` and is listed in README.md. Every job first checks the repo variable `DESK_ENABLED` and exits unless it is `true`.
10. **No secrets in git.** Private repo. Keys go only in `.env` locally (gitignored) and in GitHub Actions secrets. Never print a key in logs.
11. **Tests before commits.** Run `pytest` before every commit. Never commit failing tests.
12. **The fast lane is paper only.** `limits.yaml` holds `fast_lane.stage: paper` and the code refuses any other value. Every fast-lane alert is labelled PAPER. Fast-lane ideas use the same lab and the same trials count as the slow lane, and must beat the slow lane, not just the baselines (section 17).

---

## 5. Roles (segregation of duties)

| Role | Who | Can | Can't |
|---|---|---|---|
| Preparer | Claude Code, in sessions with the owner | Propose ideas, write strategy files, run the lab | Edit limits or gates, read holdout data outside `holdout.py`, place orders |
| Calculator | `lab/engine.py` (no AI) | Backtests, scrambles, walk-forwards | Have opinions |
| Reviewer | Grok via the xAI API (`lab/challenger.py`) | Read strategy code and results; raise objections as testable claims | See Claude's reasoning, change code, approve anything |
| Desk | `desk/` on GitHub Actions | Simulate fills, keep the paper ledger, write the monthly ticket | Place real orders |
| Authoriser | Owner | Promote between stages, change limits and gates, place real trades | — |

```
data → strategy code → engine → gates 1–5 → Grok challenge → holdout (once)
     → owner approves → SIMULATOR (paper desk, 3+ months)
     → owner approves → TRACK (monthly ticket; owner trades by hand in an ISA)
```

## 6. Repo layout

```
wind-tunnel/
  BRIEF.md  CLAUDE.md  README.md  .env.example  .gitignore  requirements.txt
  config/
    universe.yaml      # instruments, asset classes, research proxies
    costs.yaml         # spreads, fees, slippage
    settings.yaml      # model names, budgets, schedule
    gates.yaml         # OWNER ONLY: thresholds, holdout_start
    limits.yaml        # OWNER ONLY: stage, pot, position caps, stop rules
  data/
    sources.py  validate.py  cache/ (gitignored)  quality.md
  lab/
    strategies/        # one file per strategy, params + ranges declared at top
      fast/            # fast-lane strategies F1–F4 (section 17)
    engine.py  baselines.py  gates.py  scramble.py  walkforward.py
    challenger.py  holdout.py
    trials.csv  holdout_log.csv  results/
  desk/
    run.py  ticket.py  reconcile.py
    state/  ledger.csv  positions.json  fills.csv
      fast/            # separate paper ledger for the fast lane
  scout/               # optional Grok X scout (Phase 8)
  reports/
  tests/
  .github/workflows/desk.yml
```

Python 3.11+, minimal dependencies with pinned versions: pandas, numpy, pyyaml, pyarrow, requests, yfinance, pytest, plus the xAI SDK or the OpenAI SDK pointed at the xAI base URL.

## 7. Data

- **Source.** Pluggable `data/sources.py`. Start with yfinance (free and unofficial, so expect occasional breakage), with Stooq as a fallback. Cache to `data/cache/` as parquet.
- **LSE pence trap.** Many LSE lines are quoted in pence (GBp), not pounds. Normalise everything to GBP. Treat any day-on-day move above 40% on an ETF as a data error, not a return.
- **Validate on every load.** Check for missing days, stale prices (unchanged 5+ days), splits and 100x jumps. Write findings to `data/quality.md`.
- **Dividends.** Prefer accumulating (Acc) GBP lines so dividends are already inside the price. If a Dist line is used, use adjusted close.
- **Cash rate.** Bank of England Bank Rate (free series from the BoE database), used for Sharpe ratios and for days in cash, less a 0.1% a year drag.
- **Short histories.** Many UCITS Acc lines only started in the late 2010s. Research on long-history proxies (index data or long-running funds tracking the same thing), clearly labelled as proxies. A strategy must then also pass Gate 3 on the real tradeable tickers for the period they exist.
- **Hindsight in the universe.** Broad asset classes avoid most survivorship bias. Never add an instrument because it did well recently.
- **US ETFs.** UK retail investors generally can't buy US-domiciled ETFs. They can be used as research proxies only.

**Starter universe.** The asset classes are the decision. Tickers are examples only: verify each one exists on the LSE, its trading currency, Acc/Dist and fees before use.

| Asset class | Example UCITS line |
|---|---|
| Global equities | VWRP |
| US equities | VUAG |
| Emerging markets | EMIM |
| UK equities | a FTSE All-Share or FTSE 100 tracker |
| UK gilts | IGLT |
| Global bonds, GBP-hedged | an aggregate bond GBP-hedged line |
| Gold | SGLN |
| Cash-like | a GBP money-market or overnight-rate ETF |

**Research only:** BTC and ETH (spot prices), GBPUSD, EURUSD, USDJPY.

## 8. Strategies and baselines

All strategies are long-only (or long/cash) with monthly rebalancing unless stated. Parameter ranges are declared at the top of the strategy file **before** testing. Widening a range after seeing results counts as a new trial.

| # | Family | Rule | Declared params |
|---|---|---|---|
| S1 | Trend (moving average) | Equal-weight each asset if its month-end price is above its N-month average, else hold cash | N ∈ {6, 8, 10, 12} |
| S2 | Absolute momentum | Hold an asset if its L-month return beats cash over the same L months | L ∈ {6, 9, 12} |
| S3 | Rotation (dual momentum) | Rank by L-month return; hold the top K that also beat cash | L ∈ {3, 6, 9, 12}, K ∈ {1, 2, 3} |
| S4 | Vol-scaled trend | S1, scaled to a target volatility, capped at 100% invested | N as S1, target ∈ {8%, 10%, 12%} |
| S5 | Inverse-vol mix | Weights proportional to 1/volatility over V months | V ∈ {3, 6, 12} |
| R1 | Crypto trend (research) | BTC above its W-week average, else cash; weekly | W ∈ {10, 20, 30} |
| R2 | FX trend (research) | Long or flat each pair on its L-month return | L ∈ {3, 6, 12} |

Fast-lane strategies (F1–F4) are in section 17.

**Baselines** (computed for every run over identical dates, never optimised):

- **B1:** 100% global equities, buy and hold ("did nothing").
- **B2:** 60% global equities, 40% GBP-hedged global bonds, rebalanced yearly.
- **B3:** cash at Bank Rate.

## 9. Engine and gates

### Engine

- Signals at month-end close. Fills at the **next trading day's open**, plus costs. Never fill on the bar that generated the signal.
- Costs from `config/costs.yaml`. Defaults: large ETFs 0.10% per side (spread plus slippage), smaller ETFs 0.25%, crypto 0.40%, FX 0.05%, broker FX conversion fee 0.15% when the line isn't priced in GBP, ETF stamp duty 0%. The owner to sanity-check against the broker.
- Research uses fractional weights. The desk uses whole units, so small-pot rounding is realistic.
- Metrics per run: CAGR, volatility, Sharpe (vs Bank Rate), max drawdown, longest time underwater, worst month, turnover, number of trades, % of time invested. Same metrics for B1–B3 over the same dates.
- Deterministic: fixed seeds. Every result JSON stores git commit, data hash, params, dates and cost settings.
- Vectorised with numpy/pandas so 1,000 scramble runs finish in minutes on a Mac.

### Gates

Thresholds live in `config/gates.yaml` (the owner's file). Defaults:

| Gate | Test | Pass if |
|---|---|---|
| 1. Sanity | In-sample with costs over the research period | Beats B3; at least 50 trades; still positive with its best calendar year removed. A Sharpe above 1.5 is flagged "too good, look for lookahead" and must be explained before continuing. |
| 2. Scramble | Re-run the full parameter search on 1,000 copies of history with the day order shuffled. Use the same shuffle across all assets, so correlations survive but trends don't. | p ≤ p_bar, where p is the share of scrambled runs whose best result is at least as good as the real best |
| 3. Walk-forward | Choose params on the trailing 8 years, trade the next 12 months, roll forward, and join the out-of-sample years | Out-of-sample Sharpe beats B2's over the same years, AND its max drawdown is smaller than B1's, AND it beats cash |
| 4. Walk-forward scramble | Shuffle only the data after the first training window, then re-run the walk-forward 200 times | p ≤ p_bar |
| 5. Stress | Gate 3 again at 2× costs, with one extra day of execution delay, and with neighbouring params | Still passes; neighbouring params not negative (no knife-edge) |
| 6. Challenge | Grok's objections, turned into tests (section 10) | No high-severity test fails |
| 7. Holdout | One run on the sealed period (default: 1 Dec 2023 to today) | Beats cash, and drawdown no worse than 1.5× its worst walk-forward drawdown |

**p_bar** = 0.05 ÷ the number of distinct strategy ideas tried so far (from `trials.csv`). After 10 ideas, the bar is 0.005. That is the price of testing lots of ideas.

**Holdout caveat.** `holdout_start` is fixed once in Phase 1 and never moved. Claude itself already "knows" how markets moved in 2024–26, so the holdout isn't fully blind to the preparer. That's why strategies come from well-documented families with declared ranges, not inventions tuned to recent events.

**Controls** (must exist before any result is trusted):

- **Negative control:** a strategy that trades on random coin flips must fail Gate 2. Run it across 20 seeds; fewer than 2 may pass.
- **Positive control:** a synthetic market with a planted trend must pass Gates 1–4.

If either control misbehaves, the lab is broken. Stop and fix it before testing anything else.

## 10. Grok's jobs

### Job 1: challenger (required, Phase 4)

- `lab/challenger.py` calls the xAI Responses API at `https://api.x.ai/v1`, with the key in `XAI_API_KEY`. The model name lives in `config/settings.yaml`. Check docs.x.ai for the current model when building; don't hardcode it.
- **Input:** strategy file, params, data ranges and the gate results JSON. **Not** Claude's notes or reasoning, so its review is independent.
- **Prompt brief:** "You are a sceptical risk reviewer. Try to show this result is luck, a bug, or unrealistic." Checklist: lookahead, hindsight in the universe, data errors, dependence on one period (e.g. only works because of 2008 or 2022), cost realism, ISA constraints, dividends and currency.
- **Output:** strict JSON, at most 5 objections, each `{claim, test, params, severity}`. `test` must come from a fixed menu the engine can run: `subperiod_split`, `exclude_year`, `cost_multiplier`, `execution_delay`, `param_neighbourhood`, `alt_data_source`, `drop_asset`. Objections with no runnable test are logged but don't count.
- The engine runs each test and the thresholds decide. One round, no debate. Grok can object; only the owner approves.
- Monthly budget cap in settings (default $10). Log tokens and cost per call.

### Job 2: X scout (optional, Phase 8, forward-test only)

- A daily `x_search` summary of market mood for each asset class, saved to `scout/log.csv` as a score from −2 to +2 with citations.
- Never touches positions. After 3+ months, score its calls against what actually happened.
- It can't be backtested (there's no honest point-in-time history of what Grok would have said), so forward logging is the only fair test. Expect noise.

**Not using Grok Bots** (xAI's hosted agents). GitHub issues already reach the owner's phone, and a second always-on agent with access adds risk. If wanted later, give it read-only access.

**Claude usage.** Build and research sessions run in Claude Code on the owner's Claude plan. The scheduled desk makes **no** LLM calls, so it costs nothing to run.

## 11. Stages and the desk

| Stage | What runs | Exit criteria (the owner decides) |
|---|---|---|
| Wind tunnel | Lab only | Strategy passed gates 1–7 |
| Simulator | Paper desk, daily | At least 3 months; paper results match a backtest replay of the same days within 0.5% a month, with no unexplained differences. (This proves the plumbing, not the edge: 3 monthly decisions prove nothing statistically.) |
| Track | Same desk plus monthly ticket; the owner trades by hand in an ISA | Ongoing, subject to stop rules in `limits.yaml` |
| Automation (optional, much later) | Broker API (section 11.3) | Only after 6+ clean months on Track, and only if the owner asks |

### 11.1 Paper desk (`desk/`)

- GitHub Action on weekdays at 18:30 UTC (after the 16:30 LSE close in both GMT and BST). Skip UK market holidays.
- Pull prices → validate → compute signals for promoted strategies only → simulate next-open fills with costs → update `ledger.csv` and `positions.json` → commit state.
- Idempotent: running the same day twice changes nothing.
- On the first trading day of each month, open a GitHub issue "Order ticket: {Month YYYY}" with exact trades (ticker, buy/sell, units, approximate £) and the monthly report (section 12).
- On Track, the owner replies to the issue with the fills (e.g. `VWRP buy 12 @ 112.40`) or edits `desk/state/fills.csv` from a phone. The desk reconciles on its next run and flags differences.

### 11.2 `config/limits.yaml` (the owner's file) defaults

```yaml
stage: simulator             # simulator | track
pot_gbp: null                # the owner sets before Track
max_position_pct: 40
max_monthly_turnover_pct: 100
instrument_whitelist: []     # filled from universe.yaml in Phase 1, then the owner approves
stop_rules:
  drawdown_review_multiple: 1.5   # pause + flag if drawdown exceeds 1.5x worst walk-forward drawdown
  max_loss_gbp: null              # the owner sets before Track
fast_lane:
  enabled: true
  stage: paper                    # the only value the code accepts in this version
  paper_pot_gbp: 5000             # pretend money
```

### 11.3 Automation notes (do not build unless asked)

Trading 212's public API works on Invest and Stocks ISA accounts and has a paper (demo) environment. API orders are placed by quantity. The API isn't idempotent, so every order needs a client-side duplicate guard. Restrict the key by IP if possible. Limits are checked in code before every order. The owner approves each ticket by commenting `approve` on the issue. Verify all of this against the live docs at build time.

## 12. Monthly report (GitHub issue, phone-readable)

1. **Headline**, one line, e.g. "Paper desk +1.2% this month; global tracker +2.0%; 60/40 +1.1%."
2. **Four-way table since start:** strategy (backtest replay) | paper desk | B1 | B2. Return and max drawdown for each.
3. **Trades this month.**
4. **Lab:** ideas tried, passed and killed this month, one-line reason each; current p_bar.
5. **Fast vs slow (PAPER):** return after costs, annual cost drag, number of trades and max drawdown for each lane, side by side.
6. **Flags:** data issues, stop rules, Grok spend.

## 13. Build phases (one per session)

**Phase 1: Skeleton and guardrails**
- Repo layout, CLAUDE.md, README.md listing every scheduled job, `.env.example`, `.gitignore`.
- Config files with defaults; fix `holdout_start`.
- Claude Code deny rules on `config/limits.yaml`, `config/gates.yaml` and `lab/holdout_log.csv` (check current Claude Code docs for the exact settings syntax).
- Hash check: the desk refuses to run if the limits/gates file hashes don't match the `LIMITS_HASH` and `GATES_HASH` repo variables that the owner sets in GitHub. Show the owner the hashes and the exact clicks.
- Data loader, validation, cache, Bank Rate series.
- Baselines B1–B3 over the full history.
- **Done when:** tests pass, and a short report shows B1–B3 CAGR, Sharpe and max drawdown.

**Phase 2: Engine, S1 and Gate 1**
- **Done when:** a known-answer test on a hand-checkable toy series passes; the no-lookahead test passes (scramble every price after date t, and all signals up to t stay identical); the cost test passes.

**Phase 3: Gates 2–5, trials log, controls**
- **Done when:** negative and positive controls behave as in section 9, and Gate 2 on S1 runs in under about 10 minutes on an ordinary laptop.

**Phase 4: Grok challenger and holdout vault**
- **Done when:** a mocked Grok response runs end to end; then one real call works with the owner's key; the holdout refuses a second run on the same strategy version.

**Phase 5: Research sprint**
- Run S1–S5, R1 and R2 through the gates. Write `reports/lab-YYYY-MM.md`: what passed, what died and why, and an honest read. Then stop and wait for the owner.

**Phase 6: Paper desk**
- Workflow, ledger, idempotency, monthly ticket issue, `DESK_ENABLED` kill switch.
- **Done when:** a dry run on last month's data produces a correct ticket, and setting `DESK_ENABLED=false` stops it.

**Phase 7: Fast lane (paper only)**
- Fast strategies F1–F4, the fast gate settings and Gate F, the fast paper ledger, and pinned-issue alerts (section 17).
- **Done when:** a dry run on last month's data posts correct PAPER orders; the code refuses any `fast_lane.stage` other than `paper`; a short report compares fast vs slow after costs.

**Phase 8 (optional):** Grok X scout.
**Phase 9 (optional, only on the owner's instruction):** Track stage support, then automation.

## 14. Tests that must exist

- No lookahead (Phase 2 definition)
- Costs applied on every fill
- Known-answer toy backtest
- Negative and positive controls
- Holdout is single-use per strategy version
- Limits/gates hash mismatch → desk refuses to run
- Kill switch stops every workflow
- Desk idempotency (same day twice → no double trades)
- LSE pence normalisation
- Fast lane: any `fast_lane.stage` other than `paper` → refuse to run; fast fills use the fast cost multiplier; alerts are labelled PAPER

## 15. Decisions for the owner (defaults apply until the owner says otherwise)

| Decision | Default |
|---|---|
| Live pot | Not set. Needed before Track. Pick an amount you'd be fine seeing fall 30%. |
| Broker/ISA for Track | Any Stocks & Shares ISA works for manual trades. The broker only matters if automating. |
| Holdout | 1 Dec 2023 to today |
| Crypto and FX | Research only |
| Grok scout | Off |
| Fast lane | On, paper only, pretend pot £5,000 |
| Repo | Private. A few minutes a day of Actions is well within the free allowance; heavy research runs on the Mac, not in Actions. |
| Gate thresholds | As section 9 |

## 16. Running costs

- Data, GitHub and the desk: £0.
- Claude Code: the owner's Claude plan, for build and research sessions.
- xAI API: pay-as-you-go, capped at $10 a month in settings.
- Track only: spreads and any FX fees. Holding it in an ISA keeps gains tax-free.

---

## 17. Fast lane (paper-only experiment)

**Purpose.** Answer one question cheaply: does trading a few times a week beat the slow lane after costs? It runs on paper next to the slow lane, using the same lab, gates and trials count. Expect the answer to be no. Costs are the main reason, and the edges at this speed are thinner and more crowded.

### 17.1 Strategies

Daily signals at the close, long-only, ranges declared before testing.

| # | Family | Rule | Declared params |
|---|---|---|---|
| F1 | Dip buying (short-term mean reversion) | Only when the price is above its 200-day average: buy after a sharp short drop (short-term RSI, a 0–100 "oversold" gauge, below a threshold). Sell when the price closes back above its 5-day average, or after a maximum hold. | RSI length ∈ {2, 3}; entry below ∈ {5, 10, 15}; max hold ∈ {5, 10} days |
| F2 | Breakout | Buy on a close above the N-day high; sell on a close below the M-day low | N ∈ {20, 55}; M ∈ {10, 20} |
| F3 | Weekly rotation | Every Friday, hold the top K assets by L-week return that also beat cash | L ∈ {2, 4, 8} weeks; K ∈ {1, 2} |
| F4 | Crypto daily trend | Hold BTC or ETH while it's above its N-day average, else cash; checked at each desk run | N ∈ {20, 50, 100} |

F1–F3 use the slow lane's ETF universe (section 7). F4 uses spot crypto prices and stays paper-only like everything else here.

### 17.2 Engine and gate changes

These sit under a `fast:` block in `costs.yaml` and `gates.yaml` (the owner's files).

- **Fills** at the next trading day's open with costs × 1.5, because ETF spreads are widest just after the 08:00 open.
- **Lateness stress:** Gate 5 also re-runs with fills at the next day's close, to model the owner placing orders late in the day.
- **Walk-forward:** choose params on the trailing 4 years, trade the next 6 months, roll forward.
- **Minimum trades:** at least 200 in the research period.
- **Cost drag:** every run reports the share of the pot lost to costs per year.
- **Gate F (fast lane only):** over the same walk-forward years and after costs, its Sharpe must beat the best slow-lane strategy's (or S1's if no slow strategy passed). If it doesn't, the idea is dead even if it beats the baselines.

### 17.3 Desk

- Same 18:30 UTC daily run, with a separate ledger in `desk/state/fast/` and the pretend pot from `limits.yaml`.
- When there are orders, post one comment on a pinned GitHub issue called "Fast lane (PAPER)" listing tomorrow's orders, so the owner's phone gets a notification. No orders means no comment.
- Fills are simulated the next day using the rules in 17.2. The owner doesn't need to do anything.
- The monthly report shows fast vs slow side by side (section 12).

### 17.4 Going live with it (not in this version)

Only worth discussing after 6+ months of paper trading where the fast lane beats the slow lane after costs. Even then, placing orders by hand most mornings is the weak point, so it would need the broker automation in 11.3 with the owner's approval step. Inside an ISA, frequent trading creates no tax admin. Outside one, every sale is a capital gains disposal and the share-matching rules apply.
