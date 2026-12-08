"""Portfolio engine: target weights in, equity curve and metrics out. No AI, no opinions.

Phase 1 holds the accounting core and the metrics, which the baselines use. Phase 2 adds the
strategy interface, S1, Gate 1, and the known-answer, no-lookahead and cost tests.

Timing (BRIEF.md section 9): a target set at a signal date's close is filled at the next
trading day's open, plus costs, never on the signal bar. Where a series has no open (the
research proxies) the fill uses that next day's close, which is slightly conservative.

Accounting: target weights are shares of the pot after this fill's costs. Units are held
unchanged between fills, so weights drift with prices. Uninvested money is cash and earns
Bank Rate less the drag (panel.cash_return). Long-only and no leverage are enforced.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from data.panel import Panel

TRADING_DAYS_FLOOR_VOL = 0.005  # below 0.5% a year, Sharpe is meaningless (cash): reported as None


@dataclass
class RunResult:
    equity: pd.Series      # pot value at each close (starts at start_value)
    invested: pd.Series    # share of the pot not in cash, at each close
    trades: pd.DataFrame   # one row per asset traded: date, signal_date, asset, units, price, value, cost
    cost_multiplier: float
    delay_days: int


def simulate(panel: Panel, targets: pd.DataFrame, delay_days: int = 1,
             cost_multiplier: float = 1.0, start_value: float = 1.0) -> RunResult:
    """Run target weights through the panel.

    targets: rows are signal dates (must be panel dates), columns are assets, values are
    weights in [0, 1] summing to at most 1. Missing assets count as 0. An empty frame means
    "stay in cash".
    """
    if delay_days < 1:
        raise ValueError("delay_days must be at least 1: never fill on the signal bar")
    assets = list(panel.close.columns)
    dates = panel.dates
    n_days = len(dates)
    targets = targets.reindex(columns=assets).fillna(0.0) if len(targets) else pd.DataFrame(columns=assets, dtype=float)
    if (targets.to_numpy() < -1e-12).any():
        raise ValueError("negative weight: the lab is long-only")
    if (targets.sum(axis=1) > 1.0 + 1e-9).any():
        raise ValueError("weights sum above 1: no leverage")

    pos = {d: i for i, d in enumerate(dates)}
    fills: dict[int, tuple[pd.Timestamp, np.ndarray]] = {}
    for sig_date, row in targets.iterrows():
        if sig_date not in pos:
            raise KeyError(f"signal date {sig_date} is not a trading day in the panel")
        f = pos[sig_date] + delay_days
        if f < n_days:
            fills[f] = (sig_date, row.to_numpy(dtype=float))

    close = panel.close.to_numpy(dtype=float)
    opens = panel.open.to_numpy(dtype=float)
    close0 = np.nan_to_num(close, nan=0.0)
    cost = panel.cost.reindex(assets).to_numpy(dtype=float) * cost_multiplier
    growth = np.cumprod(1.0 + panel.cash_return.to_numpy(dtype=float))

    equity = np.empty(n_days)
    invested = np.empty(n_days)
    units = np.zeros(len(assets))
    cash_val, cash_day = float(start_value), 0
    trade_rows = []

    def value(a: int, b: int) -> None:
        held = units != 0
        if held.any() and np.isnan(close[a:b][:, held]).any():
            raise ValueError("holding an asset that has no price")
        pos_vals = close0[a:b] @ units
        cash_vals = cash_val * growth[a:b] / growth[cash_day]
        equity[a:b] = pos_vals + cash_vals
        invested[a:b] = pos_vals / equity[a:b]

    seg_start = 0
    for f in sorted(fills):
        value(seg_start, f)
        sig_date, w = fills[f]
        price = np.where(np.isnan(opens[f]), close[f], opens[f])
        if np.any((w > 0) & np.isnan(price)):
            raise ValueError(f"target on an asset with no price on {dates[f].date()}")
        if np.any((units != 0) & np.isnan(price)):
            raise ValueError(f"held asset has no price on {dates[f].date()}")
        px = np.nan_to_num(price, nan=0.0)
        cash_now = cash_val * growth[f] / growth[cash_day]
        pot = cash_now + px @ units
        safe_px = np.where(px > 0, px, 1.0)
        tc = 0.0
        for _ in range(6):  # weights apply to the pot after this fill's costs
            new_units = np.where(w > 0, w * (pot - tc) / safe_px, 0.0)
            tc_next = float(np.abs(new_units - units) * px @ cost)
            if abs(tc_next - tc) < 1e-15:
                break
            tc = tc_next
        delta = new_units - units
        for j in np.flatnonzero(np.abs(delta) * px > 1e-12 * max(pot, 1e-12)):
            trade_rows.append(
                {
                    "date": dates[f],
                    "signal_date": sig_date,
                    "asset": assets[j],
                    "units": float(delta[j]),
                    "price": float(px[j]),
                    "value": float(delta[j] * px[j]),
                    "cost": float(abs(delta[j]) * px[j] * cost[j]),
                    "pot": float(pot),
                }
            )
        units = new_units
        cash_val, cash_day = pot - float(new_units @ px) - tc, f
        seg_start = f
    value(seg_start, n_days)

    trades = pd.DataFrame(trade_rows, columns=["date", "signal_date", "asset", "units", "price", "value", "cost", "pot"])
    return RunResult(
        equity=pd.Series(equity, index=dates, name="equity"),
        invested=pd.Series(invested, index=dates, name="invested"),
        trades=trades,
        cost_multiplier=cost_multiplier,
        delay_days=delay_days,
    )


# ---------------------------------------------------------------- metrics


def longest_underwater_days(equity: pd.Series) -> int:
    """Longest span, in calendar days, from a peak until the pot is back to it (or the end)."""
    eq = equity.to_numpy()
    dates = equity.index
    peak_i, longest = 0, 0
    for i in range(1, len(eq)):
        if eq[i] >= eq[peak_i] * (1 - 1e-12):
            longest = max(longest, (dates[i] - dates[peak_i]).days if i - peak_i > 1 else 0)
            peak_i = i
    if peak_i < len(eq) - 1:
        longest = max(longest, (dates[-1] - dates[peak_i]).days)
    return int(longest)


def calendar_year_returns(equity: pd.Series) -> dict[int, float]:
    """Return for each calendar year (first and last year may be partial)."""
    year_end = equity.groupby(equity.index.year).last()
    prev = year_end.shift(1)
    prev.iloc[0] = equity.iloc[0]
    return {int(y): float(v) for y, v in (year_end / prev - 1.0).items()}


def metrics(result: RunResult, panel: Panel) -> dict:
    """The standard metrics for one run (BRIEF.md section 9). Returns plain floats."""
    eq = result.equity
    r = eq.pct_change().dropna()
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    ppy = len(r) / years
    vol = float(r.std(ddof=1) * np.sqrt(ppy))
    excess = r - panel.rf_return.reindex(r.index)
    sharpe = float(excess.mean() / excess.std(ddof=1) * np.sqrt(ppy)) if vol >= TRADING_DAYS_FLOOR_VOL else None
    drawdown = eq / eq.cummax() - 1.0
    monthly = pd.concat([eq.iloc[:1], eq.resample("ME").last()])
    month_r = monthly.pct_change().dropna()
    trades = result.trades
    if len(trades):
        traded_share = (trades["value"].abs() / trades["pot"]).sum()
        cost_share = (trades["cost"] / trades["pot"]).sum()
    else:
        traded_share = cost_share = 0.0
    years_ret = calendar_year_returns(eq)
    return {
        "start": eq.index[0].date().isoformat(),
        "end": eq.index[-1].date().isoformat(),
        "years": round(years, 2),
        "total_return_pct": float((eq.iloc[-1] / eq.iloc[0] - 1.0) * 100),
        "cagr_pct": float(((eq.iloc[-1] / eq.iloc[0]) ** (1.0 / years) - 1.0) * 100),
        "volatility_pct": vol * 100,
        "sharpe": sharpe,
        "max_drawdown_pct": float(drawdown.min() * 100),
        "max_drawdown_date": drawdown.idxmin().date().isoformat(),
        "longest_underwater_days": longest_underwater_days(eq),
        "worst_month_pct": float(month_r.min() * 100),
        "worst_month": month_r.idxmin().strftime("%b %Y"),
        "turnover_pct_a_year": float(traded_share / 2.0 / years * 100),
        "trades": int(len(trades)),
        "cost_drag_pct_a_year": float(cost_share / years * 100),
        "invested_pct_avg": float(result.invested.mean() * 100),
        "calendar_year_returns_pct": {y: v * 100 for y, v in years_ret.items()},
    }
