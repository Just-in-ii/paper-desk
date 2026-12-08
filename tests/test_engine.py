"""Engine accounting and metrics on hand-checkable toy series (Phase 2 adds the strategy tests)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from lab import engine


def test_buy_and_hold_without_costs_tracks_the_price(toy_panel):
    p = toy_panel({"A": [100, 100, 110, 121, 133.1]})
    t = pd.DataFrame({"A": [1.0]}, index=[p.dates[0]])
    res = engine.simulate(p, t)
    assert res.equity.iloc[0] == 1.0
    assert res.equity.iloc[-1] == pytest.approx(1.331)


def test_fill_is_next_days_open_never_the_signal_bar(toy_panel):
    p = toy_panel({"A": [100, 102, 104, 106]}, opens={"A": [99, 101, 103, 105]})
    t = pd.DataFrame({"A": [1.0]}, index=[p.dates[1]])
    res = engine.simulate(p, t)
    trade = res.trades.iloc[0]
    assert trade["date"] == p.dates[2]
    assert trade["signal_date"] == p.dates[1]
    assert trade["price"] == 103.0
    assert res.equity.iloc[2] == pytest.approx(104 / 103)


def test_fill_uses_the_close_when_there_is_no_open(toy_panel):
    p = toy_panel({"A": [100, 102, 104, 106]})
    res = engine.simulate(p, pd.DataFrame({"A": [1.0]}, index=[p.dates[0]]))
    assert res.trades.iloc[0]["price"] == 102.0


def test_costs_are_charged_on_every_fill(toy_panel):
    c = 0.001
    p = toy_panel({"A": [100.0] * 6, "B": [50.0] * 6}, cost=c)
    t = pd.DataFrame({"A": [1.0, 0.0], "B": [0.0, 1.0]}, index=[p.dates[0], p.dates[2]])
    res = engine.simulate(p, t)
    assert len(res.trades) == 3  # buy A, then sell A and buy B
    assert (res.trades["cost"] > 0).all()
    after_buy = 1.0 / (1.0 + c)          # pot P, cost = c*(P - cost)  =>  P/(1+c) invested
    assert res.equity.iloc[1] == pytest.approx(after_buy)
    assert res.equity.iloc[-1] < after_buy
    assert res.equity.iloc[-1] == pytest.approx(1.0 - res.trades["cost"].sum())


def test_cost_multiplier_scales_costs(toy_panel):
    p = toy_panel({"A": [100.0] * 4}, cost=0.001)
    t = pd.DataFrame({"A": [1.0]}, index=[p.dates[0]])
    one = engine.simulate(p, t).trades["cost"].sum()
    two = engine.simulate(p, t, cost_multiplier=2.0).trades["cost"].sum()
    assert two == pytest.approx(2 * one, rel=1e-3)


def test_uninvested_money_earns_the_cash_rate(toy_panel):
    p = toy_panel({"A": [100.0] * 3}, cash_rate_pct=3.65, start="2021-01-04")  # Mon, Tue, Wed
    res = engine.simulate(p, pd.DataFrame(columns=["A"], dtype=float))
    assert res.equity.iloc[-1] == pytest.approx((1 + 0.0001) ** 2)
    assert res.trades.empty


def test_long_only_and_no_leverage_are_enforced(toy_panel):
    p = toy_panel({"A": [100.0] * 3, "B": [100.0] * 3})
    with pytest.raises(ValueError):
        engine.simulate(p, pd.DataFrame({"A": [-0.5]}, index=[p.dates[0]]))
    with pytest.raises(ValueError):
        engine.simulate(p, pd.DataFrame({"A": [0.7], "B": [0.6]}, index=[p.dates[0]]))
    with pytest.raises(ValueError):
        engine.simulate(p, pd.DataFrame({"A": [1.0]}, index=[p.dates[0]]), delay_days=0)


def test_cannot_target_an_asset_before_it_has_a_price(toy_panel):
    p = toy_panel({"A": [np.nan, np.nan, 100.0, 101.0]})
    with pytest.raises(ValueError):
        engine.simulate(p, pd.DataFrame({"A": [1.0]}, index=[p.dates[0]]))


# ---------------------------------------------------------------- metrics


def test_max_drawdown_and_underwater_known_answer(toy_panel):
    p = toy_panel({"A": [100, 100, 120, 90, 60, 90, 120, 130]})
    res = engine.simulate(p, pd.DataFrame({"A": [1.0]}, index=[p.dates[0]]))
    m = engine.metrics(res, p)
    assert m["max_drawdown_pct"] == pytest.approx(-50.0)
    # peak on Fri 3 Jan 2020, back to that level on Thu 9 Jan: 6 calendar days underwater
    assert m["longest_underwater_days"] == (p.dates[6] - p.dates[2]).days


def test_cagr_known_answer():
    idx = pd.DatetimeIndex(["2020-01-01", "2022-01-01"])
    eq = pd.Series([1.0, 2.0], index=idx)
    years = (idx[1] - idx[0]).days / 365.25
    assert ((eq.iloc[-1] / eq.iloc[0]) ** (1 / years) - 1) == pytest.approx(2 ** (1 / years) - 1)


def test_calendar_year_returns():
    idx = pd.DatetimeIndex(["2020-06-30", "2020-12-31", "2021-12-31"])
    eq = pd.Series([1.0, 1.1, 1.21], index=idx)
    years = engine.calendar_year_returns(eq)
    assert years[2020] == pytest.approx(0.10)
    assert years[2021] == pytest.approx(0.10)


def test_cash_sharpe_is_reported_as_none(toy_panel):
    p = toy_panel({"A": [100.0] * 30}, cash_rate_pct=2.0)
    res = engine.simulate(p, pd.DataFrame(columns=["A"], dtype=float))
    assert engine.metrics(res, p)["sharpe"] is None
