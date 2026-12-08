"""Data loading and cleaning: pence trap, bad prints, stale prices, gaps, FX and splicing."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

import config
from data import panel, sources
from data.validate import clean_prices


def _frame(closes, start="2021-01-04", opens=None):
    idx = pd.bdate_range(start, periods=len(closes))
    df = pd.DataFrame({"close": closes}, index=idx, dtype=float)
    df["open"] = opens if opens is not None else closes
    return df


# ---------------------------------------------------------------- LSE pence trap


def test_pence_lines_are_converted_to_pounds():
    df = _frame([11240.0, 11300.0])
    out, cur = sources.normalise_currency(df, "GBp")
    assert cur == "GBP"
    assert out["close"].tolist() == [112.40, 113.00]
    assert out["open"].tolist() == [112.40, 113.00]


def test_pound_lines_are_left_alone():
    df = _frame([112.40, 113.00])
    out, cur = sources.normalise_currency(df, "GBP")
    assert cur == "GBP"
    assert out["close"].tolist() == [112.40, 113.00]


def test_a_day_quoted_in_pence_on_a_pound_line_is_rescaled():
    closes = [100.0, 101.0, 102.0, 10300.0, 104.0, 105.0, 106.0]
    out, findings = clean_prices(_frame(closes), "X", "etf")
    assert out["close"].iloc[3] == pytest.approx(103.0)
    assert any(f.check == "pence_pound_jump" for f in findings)


# ---------------------------------------------------------------- the 40% rule


def test_one_day_spike_is_removed_not_counted_as_a_return():
    closes = [100.0, 101.0, 160.0, 102.0, 103.0]
    out, findings = clean_prices(_frame(closes), "X", "etf")
    assert out["close"].iloc[2] == pytest.approx(101.0)
    assert out["close"].pct_change().abs().max() < 0.40
    assert any(f.check == "spike_removed" for f in findings)


def test_jump_that_sticks_is_neutralised_and_flagged_as_an_error():
    closes = [100.0, 100.0, 100.0, 170.0, 171.0, 172.0]
    out, findings = clean_prices(_frame(closes), "X", "etf")
    r = out["close"].pct_change()
    assert r.iloc[3] == pytest.approx(0.0)
    assert out["close"].iloc[-1] == pytest.approx(172.0)  # recent prices are kept as they are
    assert any(f.check == "jump_neutralised" and f.severity == "error" for f in findings)


def test_crypto_is_exempt_from_the_etf_move_rule():
    closes = [100.0, 150.0, 160.0]
    out, _ = clean_prices(_frame(closes), "BTC", "crypto")
    assert out["close"].tolist() == closes


def test_wild_open_price_is_blanked_so_fills_use_the_close():
    df = _frame([100.0, 101.0, 102.0], opens=[100.0, 250.0, 102.0])
    out, findings = clean_prices(df, "X", "etf")
    assert np.isnan(out["open"].iloc[1])
    assert any(f.check == "open_outlier" for f in findings)


# ---------------------------------------------------------------- stale prices and gaps


def test_stale_run_of_five_days_is_flagged():
    closes = [100.0, 101.0, 101.0, 101.0, 101.0, 101.0, 102.0]
    _, findings = clean_prices(_frame(closes), "X", "etf")
    stale = [f for f in findings if f.check == "stale"]
    assert len(stale) == 1 and "5 trading days" in stale[0].detail


def test_missing_week_is_flagged():
    idx = pd.DatetimeIndex(["2021-01-04", "2021-01-05", "2021-01-12", "2021-01-13"])
    df = pd.DataFrame({"close": [100.0, 101.0, 102.0, 103.0], "open": np.nan}, index=idx)
    _, findings = clean_prices(df, "X", "etf")
    assert any(f.check == "gap" for f in findings)


# ---------------------------------------------------------------- BoE, rates, FX


def test_parse_boe_csv():
    text = "DATE,IUDBEDR\n02 Jan 2020,0.75\n03 Jan 2020,0.75\n"
    df = sources.parse_boe_csv(text)
    assert df.index[0] == pd.Timestamp("2020-01-02")
    assert df["IUDBEDR"].tolist() == [0.75, 0.75]


def test_bad_boe_response_raises():
    with pytest.raises(sources.SourceError):
        sources.parse_boe_csv("<html>Object moved</html>")


def test_cash_accrues_actual_over_365_on_yesterdays_rate():
    dates = pd.DatetimeIndex(["2021-01-01", "2021-01-04", "2021-01-05"])  # Fri, Mon, Tue
    rate = pd.Series([3.65, 3.65, 7.30], index=dates)
    r = panel.accrual_returns(rate, dates)
    assert r.iloc[0] == 0.0
    assert r.iloc[1] == pytest.approx(0.0365 * 3 / 365)  # weekend counts
    assert r.iloc[2] == pytest.approx(0.0365 * 1 / 365)  # today's new rate applies from tomorrow


def test_usd_returns_convert_to_gbp_unhedged(monkeypatch):
    dates = pd.bdate_range("2021-01-04", periods=3)
    fx = pd.Series([1.25, 1.25, 1.00], index=dates)  # USD per GBP: the pound falls 20%
    monkeypatch.setattr(panel, "usd_per_gbp", lambda: fx)
    r_usd = pd.Series([0.0, 0.0, 0.0], index=dates)
    r_gbp = panel._to_gbp(r_usd, "unhedged")
    assert r_gbp.iloc[2] == pytest.approx(0.25)  # a flat USD asset gains 25% in GBP


def test_gbp_hedged_returns_add_the_rate_gap_not_fx(monkeypatch):
    dates = pd.bdate_range("2021-01-04", periods=3)
    monkeypatch.setattr(panel, "bank_rate", lambda: pd.Series(5.0, index=dates))
    monkeypatch.setattr(panel, "usd_tbill", lambda: pd.Series(3.0, index=dates))
    r = panel._to_gbp(pd.Series(0.001, index=dates), "gbp_hedged")
    assert r.iloc[1] == pytest.approx(0.001 + 0.02 / 365)


def test_splice_chains_returns_and_falls_back_before_a_segment_has_history():
    dates = pd.bdate_range("2021-01-04", periods=6)
    old = pd.Series([100, 110, 121, 133.1, 146.41, 161.051], index=dates)  # +10% a day
    new = pd.Series([50, 50, 50, 50], index=dates[2:])                     # flat, starts day 3
    out = splice([old, new], [dates[0], dates[2]])
    assert out.iloc[0] == 100.0
    assert out.iloc[2] == pytest.approx(121.0)   # day 3: new has no prior price -> old's +10%
    assert out.iloc[-1] == pytest.approx(121.0)  # after that, the flat new segment


splice = panel.splice


# ---------------------------------------------------------------- holdout seal


def test_research_period_ends_before_the_holdout():
    assert config.research_end() < config.holdout_start()
    assert config.holdout_start() == pd.Timestamp("2023-12-01")  # fixed in Phase 1, never moved


def test_asking_for_holdout_data_from_the_lab_is_refused():
    with pytest.raises(panel.SealedDataError):
        panel.build_panel("proxy", end=config.holdout_start())


def test_research_panel_stops_the_day_before_the_holdout(monkeypatch):
    dates = pd.bdate_range("2022-01-03", "2024-06-28")
    fake = pd.DataFrame({"open": np.nan, "close": np.linspace(100, 200, len(dates))}, index=dates)
    monkeypatch.setattr(panel, "proxy_series", lambda a: fake)
    monkeypatch.setattr(panel, "bank_rate", lambda: pd.Series(1.0, index=dates))
    monkeypatch.setattr(panel, "asset_cost", lambda a: 0.001)
    p = panel.research_panel("proxy", assets=["global_equity"], start="2022-01-03")
    assert p.dates.max() < config.holdout_start()
    assert p.dates.max() == pd.Timestamp("2023-11-30")


def test_holdout_module_and_desk_may_open_the_seal():
    import types

    for name in ("lab.holdout", "desk.run"):
        mod = types.ModuleType(name)
        exec("from data.panel import _sealed_access_allowed\ndef probe():\n    return _sealed_access_allowed()", mod.__dict__)
        assert mod.probe() is True
    assert panel._sealed_access_allowed() is False
