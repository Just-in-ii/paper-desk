"""Baselines B1-B3 behave as defined in BRIEF.md section 8."""
from __future__ import annotations

import pandas as pd
import pytest

from lab import baselines, engine

EQ, BONDS = baselines.EQ, baselines.BONDS


def _panel(toy_panel, n=520):
    eq = [100 * 1.0005 ** i for i in range(n)]
    bonds = [100 * 1.0001 ** i for i in range(n)]
    return toy_panel({EQ: eq, BONDS: bonds}, start="2020-06-01", cash_rate_pct=1.0)


def test_b1_buys_once(toy_panel):
    p = _panel(toy_panel)
    res = engine.simulate(p, baselines.b1_targets(p))
    assert len(res.trades) == 1
    assert res.trades.iloc[0]["asset"] == EQ


def test_b2_is_60_40_and_rebalances_only_at_year_ends(toy_panel):
    p = _panel(toy_panel)
    t = baselines.b2_targets(p)
    assert t.index[0] == p.dates[0]
    assert all(d.month == 12 for d in t.index[1:])
    assert (t[EQ] == 0.6).all() and (t[BONDS] == 0.4).all()
    res = engine.simulate(p, t)
    first_fill = res.trades[res.trades["date"] == res.trades["date"].min()]
    weights = (first_fill.set_index("asset")["value"] / first_fill["pot"].iloc[0])
    assert weights[EQ] == pytest.approx(0.6)
    assert weights[BONDS] == pytest.approx(0.4)


def test_b3_is_all_cash(toy_panel):
    p = _panel(toy_panel)
    res = engine.simulate(p, baselines.b3_targets(p))
    assert res.trades.empty
    assert res.invested.max() == 0.0
    assert res.equity.iloc[-1] > 1.0


def test_all_three_baselines_share_identical_dates(toy_panel):
    p = _panel(toy_panel)
    out = baselines.run_all(p)
    assert {m["start"] for m in out.values()} == {p.dates[0].date().isoformat()}
    assert {m["end"] for m in out.values()} == {p.dates[-1].date().isoformat()}
