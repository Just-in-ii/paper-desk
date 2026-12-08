"""Shared helpers. Every test runs offline on small hand-made data."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from data.panel import Panel, accrual_returns


def make_panel(close: dict, opens: dict | None = None, start: str = "2020-01-01",
               cash_rate_pct: float = 0.0, cost: float | dict = 0.0) -> Panel:
    """A toy Panel on business days. cash_rate_pct is a flat Bank Rate (no drag)."""
    n = len(next(iter(close.values())))
    dates = pd.bdate_range(start, periods=n)
    close_df = pd.DataFrame(close, index=dates, dtype=float)
    if opens is None:
        open_df = pd.DataFrame(np.nan, index=dates, columns=close_df.columns)
    else:
        open_df = pd.DataFrame(opens, index=dates, dtype=float).reindex(columns=close_df.columns)
    bank = pd.Series(cash_rate_pct, index=dates, dtype=float)
    cost_s = pd.Series(cost if isinstance(cost, dict) else {c: cost for c in close_df.columns}, dtype=float)
    return Panel(
        line="toy",
        close=close_df,
        open=open_df,
        bank_rate=bank,
        cash_return=accrual_returns(bank, dates),
        rf_return=accrual_returns(bank, dates),
        cost=cost_s,
        labels={c: c for c in close_df.columns},
    )


@pytest.fixture
def toy_panel():
    return make_panel
