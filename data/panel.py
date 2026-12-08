"""Assemble clean GBP series into a research panel, and keep the holdout sealed.

Two lines of data for every asset class in config/universe.yaml:
  tradeable - the real LSE line (short history, mostly from 2019)
  proxy     - a long-history research stand-in, labelled PROXY wherever it is shown

`research_panel()` always stops the day before `holdout_start`. Asking `build_panel()` for
later dates raises SealedDataError unless the caller is lab.holdout or the desk.
"""
from __future__ import annotations

import hashlib
import inspect
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
import pandas as pd

import config
from config import ROOT, load
from data import sources
from data.validate import KIND_BY_TYPE, Finding, clean_prices

RESULTS_DIR = ROOT / "lab" / "results"
BOE_CODES = ["IUDBEDR", "XUDLUSS", "XUDLERS", "XUDLJYS", "IUDMNZC"]
SEALED_CALLERS = ("lab.holdout", "desk.")


class SealedDataError(PermissionError):
    """Something other than lab/holdout.py or the desk asked for holdout-period data."""


# In-process state for one run: options, loaded series, findings for data/quality.md.
_OPTS = {"refresh": False, "offline": False}
_YAHOO: dict[str, tuple[pd.DataFrame, str | None]] = {}
_BOE: dict[str, pd.DataFrame] = {}
FINDINGS: list[Finding] = []
SERIES_INFO: dict[str, dict] = {}


def configure(refresh: bool = False, offline: bool = False) -> None:
    """Set download behaviour and forget anything loaded earlier in this process."""
    _OPTS.update(refresh=refresh, offline=offline)
    _YAHOO.clear()
    _BOE.clear()
    FINDINGS.clear()
    SERIES_INFO.clear()


def _record(name: str, df: pd.DataFrame, kind: str, quoted: str | None, source: str, findings: list[Finding]) -> None:
    SERIES_INFO[name] = {
        "kind": kind,
        "currency": quoted or "",
        "source": source,
        "first": df.index[0].date().isoformat() if len(df) else "",
        "last": df.index[-1].date().isoformat() if len(df) else "",
        "rows": len(df),
    }
    FINDINGS.extend(findings)


# ---------------------------------------------------------------- raw clean series


def yahoo_clean(symbol: str, stooq: str | None = None, stooq_currency: str | None = None,
                use_from=None) -> tuple[pd.DataFrame, str | None]:
    """Clean daily open/close for a Yahoo symbol, pence converted to pounds.

    use_from drops earlier rows (launch-period data known to be broken; see universe.yaml).
    """
    if symbol not in _YAHOO:
        raw, meta = sources.yahoo_series(symbol, stooq, stooq_currency, refresh=_OPTS["refresh"], offline=_OPTS["offline"])
        quoted = meta.get("currency")
        kind = KIND_BY_TYPE.get(meta.get("instrument_type") or "", "etf")
        df, currency = sources.normalise_currency(raw, quoted)
        findings = []
        if use_from is not None:
            cut = pd.Timestamp(use_from)
            dropped = int((df.index < cut).sum())
            df = df[df.index >= cut]
            if dropped:
                findings.append(Finding(symbol, "use_from", cut.date().isoformat(), f"{dropped} earlier days ignored (see universe.yaml)", "info"))
        df, more = clean_prices(df, symbol, kind)
        findings += more
        _record(symbol, df, kind, quoted, meta.get("source", "yahoo"), findings)
        _YAHOO[symbol] = (df, currency)
    return _YAHOO[symbol]


def boe() -> pd.DataFrame:
    """BoE series (Bank Rate, FX, 10y zero gilt yield), percent or units per GBP."""
    if "all" not in _BOE:
        df, _ = sources.boe_series(BOE_CODES, refresh=_OPTS["refresh"], offline=_OPTS["offline"])
        for code in BOE_CODES:
            col = df[[code]].rename(columns={code: "close"}).dropna()
            _, findings = clean_prices(col, f"BoE {code}", "rate")
            _record(f"BoE {code}", col, "rate", "", "boe", findings)
        _BOE["all"] = df
    return _BOE["all"]


def bank_rate() -> pd.Series:
    return boe()["IUDBEDR"].dropna()


def usd_per_gbp() -> pd.Series:
    return boe()["XUDLUSS"].dropna()


def gilt_zero_10y() -> pd.Series:
    return boe()["IUDMNZC"].dropna()


def usd_tbill() -> pd.Series:
    return yahoo_clean("^IRX")[0]["close"]


# ---------------------------------------------------------------- helpers


def asof(series: pd.Series, dates: pd.DatetimeIndex) -> pd.Series:
    """Latest known value of `series` on each date (no peeking forward)."""
    full = series.reindex(series.index.union(dates)).ffill()
    return full.reindex(dates)


def accrual_returns(rate_pct: pd.Series, dates: pd.DatetimeIndex, minus_pct: float = 0.0) -> pd.Series:
    """Daily return from earning a percent-a-year rate (known at the previous date), actual/365."""
    rate = asof(rate_pct, dates)
    days = pd.Series(dates, index=dates).diff().dt.days
    r = (rate.shift(1) - minus_pct) / 100.0 * days / 365.0
    return r.fillna(0.0)


def cash_drag_pct() -> float:
    return float(load("settings")["cash"]["drag_pct_per_year"])


# ---------------------------------------------------------------- proxies


def _component_returns(components: dict, expect_currency: str) -> pd.Series:
    """Daily returns of a (daily-rebalanced) blend of Yahoo symbols, in their own currency."""
    closes = {}
    for sym in components:
        df, currency = yahoo_clean(sym)
        if currency != expect_currency:
            raise ValueError(f"{sym} is in {currency}, proxy recipe expects {expect_currency}")
        closes[sym] = df["close"]
    px = pd.DataFrame(closes).sort_index().ffill().dropna()
    rets = px.pct_change()
    weights = pd.Series(components, dtype=float)
    return (rets[weights.index] * weights).sum(axis=1, min_count=len(weights)).iloc[1:]


def _to_gbp(r: pd.Series, fx_mode: str) -> pd.Series:
    """Turn USD returns into GBP returns, unhedged or hedged."""
    dates = r.index
    if fx_mode == "unhedged":
        fx = asof(usd_per_gbp(), dates)  # USD per GBP
        prev = fx.shift(1)
        prev.iloc[0] = asof(usd_per_gbp(), dates[:1] - pd.Timedelta(days=1)).iloc[0]
        return (1.0 + r) * prev / fx - 1.0
    if fx_mode == "gbp_hedged":
        gbp = accrual_returns(bank_rate(), dates)
        usd = accrual_returns(usd_tbill(), dates)
        return r + gbp - usd
    if fx_mode == "none":
        return r
    raise ValueError(f"unknown fx mode {fx_mode}")


def _synthetic_prices(kind: str) -> pd.Series:
    if kind == "cash":
        br = bank_rate()
        r = accrual_returns(br, br.index, cash_drag_pct())
    elif kind == "gilt_10y_zero":
        y = gilt_zero_10y() / 100.0
        tau = pd.Series(y.index, index=y.index).diff().dt.days / 365.25
        r = (1.0 + y) ** -(10.0 - tau) / (1.0 + y.shift(1)) ** -10.0 - 1.0
        r = r.fillna(0.0)
    else:
        raise ValueError(f"unknown synthetic series {kind}")
    return (1.0 + r).cumprod()


def _segment_prices(seg: dict, fx_mode: str) -> pd.Series:
    """GBP price index for one proxy segment, on its own calendar."""
    if "synthetic" in seg:
        return _synthetic_prices(seg["synthetic"])
    expect = "GBP" if fx_mode == "none" else "USD"
    r = _component_returns(seg["components"], expect)
    r_gbp = _to_gbp(r, fx_mode).dropna()
    return (1.0 + r_gbp).cumprod()


def splice(prices: list[pd.Series], froms: list[pd.Timestamp]) -> pd.Series:
    """Chain segment returns: segment i's daily return is used from froms[i] until froms[i+1].

    If a later segment has no previous price yet on a day, the earlier segment's return is used.
    Returns a price index starting at 100 on the first day of the first segment.
    """
    dates = pd.DatetimeIndex(sorted(set().union(*[p.index for p in prices])))
    first = max(froms[0], prices[0].index[0])
    dates = dates[dates >= first]
    rets = []
    for p in prices:
        aligned = p.reindex(p.index.union(dates)).ffill().reindex(dates)
        rets.append(aligned.pct_change())
    combined = pd.Series(np.nan, index=dates)
    for i in range(len(prices)):
        upto = froms[i + 1] if i + 1 < len(froms) else pd.Timestamp.max
        mask = (dates >= froms[i]) & (dates < upto)
        combined[mask] = rets[i][mask]
        for j in range(i - 1, -1, -1):  # fallback to earlier segments where this one has no return yet
            need = mask & combined.isna().to_numpy()
            combined[need] = rets[j][need]
    combined.iloc[0] = 0.0
    return 100.0 * (1.0 + combined.fillna(0.0)).cumprod()


def _proxy_segments(asset: str) -> tuple[list[pd.Series], list[pd.Timestamp]]:
    spec = load("universe")["asset_classes"][asset]["proxy"]
    segs = spec["segments"]
    return [_segment_prices(s, spec["fx"]) for s in segs], [pd.Timestamp(s["from"]) for s in segs]


def proxy_series(asset: str) -> pd.DataFrame:
    """Long-history research proxy for an asset class, in GBP. Close only (open is blank)."""
    prices, froms = _proxy_segments(asset)
    close = splice(prices, froms)
    return pd.DataFrame({"open": np.nan, "close": close})


def tradeable_series(asset: str) -> pd.DataFrame:
    """The real LSE line for an asset class, in GBP."""
    t = load("universe")["asset_classes"][asset]["tradeable"]
    df, currency = yahoo_clean(t["yahoo"], t.get("stooq"), t.get("quote_currency"), t.get("use_from"))
    name = t["yahoo"]
    quoted = SERIES_INFO.get(name, {}).get("currency")
    if quoted and quoted != t["quote_currency"]:
        FINDINGS.append(Finding(name, "currency_mismatch", "", f"source quotes {quoted}, universe.yaml says {t['quote_currency']}", "error"))
    if currency != "GBP":
        raise ValueError(f"{name}: expected GBP after normalising, got {currency}")
    return df[["open", "close"]]


def asset_cost(asset: str) -> float:
    """Per-side cost fraction for trading an asset class's tradeable line."""
    t = load("universe")["asset_classes"][asset]["tradeable"]
    cost = config.cost_per_side(t["cost_tier"])
    if t.get("quote_currency") not in ("GBP", "GBp"):
        cost += float(load("costs")["fx_conversion_pct"]) / 100.0
    return cost


# ---------------------------------------------------------------- panel


@dataclass
class Panel:
    line: str
    close: pd.DataFrame          # GBP, forward-filled after each asset's first price
    open: pd.DataFrame           # GBP, blank where there is no real open (fills then use the close)
    bank_rate: pd.Series         # percent a year, as known on each date
    cash_return: pd.Series       # daily return on cash: Bank Rate less the drag
    rf_return: pd.Series         # daily Bank Rate return, for Sharpe ratios
    cost: pd.Series              # per-side cost fraction by asset
    labels: dict = field(default_factory=dict)

    @property
    def dates(self) -> pd.DatetimeIndex:
        return self.close.index

    def between(self, start=None, end=None) -> "Panel":
        """The same panel cut to [start, end]."""
        idx = self.dates
        mask = np.ones(len(idx), dtype=bool)
        if start is not None:
            mask &= idx >= pd.Timestamp(start)
        if end is not None:
            mask &= idx <= pd.Timestamp(end)
        return Panel(
            line=self.line,
            close=self.close[mask],
            open=self.open[mask],
            bank_rate=self.bank_rate[mask],
            cash_return=self.cash_return[mask].where(np.arange(mask.sum()) > 0, 0.0),
            rf_return=self.rf_return[mask].where(np.arange(mask.sum()) > 0, 0.0),
            cost=self.cost,
            labels=self.labels,
        )

    def first_common_date(self, assets: list[str]) -> pd.Timestamp:
        """First date on which all the given assets have a price."""
        return self.close[assets].dropna().index[0]

    def data_hash(self) -> str:
        h = hashlib.sha256()
        for frame in (self.close, self.open):
            h.update(pd.util.hash_pandas_object(frame, index=True).to_numpy().tobytes())
        h.update(pd.util.hash_pandas_object(self.cash_return, index=True).to_numpy().tobytes())
        return h.hexdigest()


def _sealed_access_allowed() -> bool:
    frame = inspect.currentframe()
    while frame is not None:
        g = frame.f_globals
        spec = g.get("__spec__")
        name = spec.name if spec is not None else g.get("__name__", "")
        if name == "lab.holdout" or name.startswith("desk."):
            return True
        frame = frame.f_back
    return False


def build_panel(line: str = "proxy", assets: list[str] | None = None, start=None, end=None) -> Panel:
    """Panel of daily GBP prices for the chosen asset classes.

    Defaults to the research period. Dates on or after holdout_start are sealed.
    """
    end = pd.Timestamp(end) if end is not None else config.research_end()
    if end >= config.holdout_start() and not _sealed_access_allowed():
        raise SealedDataError(
            f"Data from {config.holdout_start().date()} onward is sealed. Only lab/holdout.py and the desk may read it."
        )
    start = pd.Timestamp(start) if start is not None else config.research_start()
    universe = load("universe")["asset_classes"]
    assets = list(assets) if assets else list(universe)
    if line not in ("proxy", "tradeable"):
        raise ValueError("line must be 'proxy' or 'tradeable'")

    series = {a: proxy_series(a) if line == "proxy" else tradeable_series(a) for a in assets}
    dates = pd.DatetimeIndex(sorted(set().union(*[s.index for s in series.values()])))
    dates = dates[(dates >= start) & (dates <= end)]
    close = pd.DataFrame({a: asof(s["close"], dates) for a, s in series.items()}, index=dates)
    opens = pd.DataFrame({a: s["open"].reindex(dates) for a, s in series.items()}, index=dates)
    br = bank_rate()
    labels = {
        a: (universe[a]["proxy"]["label"] if line == "proxy" else f"{universe[a]['tradeable']['ticker']} ({universe[a]['tradeable']['fund']})")
        for a in assets
    }
    return Panel(
        line=line,
        close=close,
        open=opens,
        bank_rate=asof(br, dates),
        cash_return=accrual_returns(br, dates, cash_drag_pct()),
        rf_return=accrual_returns(br, dates),
        cost=pd.Series({a: asset_cost(a) for a in assets}),
        labels=labels,
    )


def research_panel(line: str = "proxy", assets: list[str] | None = None, start=None) -> Panel:
    """The research period only: research_start to the day before holdout_start."""
    return build_panel(line, assets, start=start, end=config.research_end())


# ---------------------------------------------------------------- checks


def compare_monthly(a: pd.Series, b: pd.Series) -> dict:
    """Monthly-return comparison of two price series over their research-period overlap (a minus b)."""
    end = config.research_end()
    start = max(a.index[0], b.index[0])
    stop = min(a.index[-1], b.index[-1], end)
    am = a[(a.index >= start) & (a.index <= stop)].resample("ME").last()
    bm = b[(b.index >= start) & (b.index <= stop)].resample("ME").last()
    both = pd.DataFrame({"a": am.pct_change(), "b": bm.pct_change()}).dropna()
    n = len(both)
    if n < 12:
        return {"months": n, "note": "overlap under 12 months"}
    ann = (1.0 + both).prod() ** (12.0 / n) - 1.0
    return {
        "start": both.index[0].strftime("%b %Y"),
        "end": both.index[-1].strftime("%b %Y"),
        "months": n,
        "correlation": float(both["a"].corr(both["b"])),
        "annual_return_gap_pct": float((ann["a"] - ann["b"]) * 100.0),
        "tracking_error_pct": float((both["a"] - both["b"]).std() * np.sqrt(12.0) * 100.0),
    }


def proxy_check() -> dict:
    """Compare each proxy with its tradeable line over their research-period overlap."""
    return {
        asset: compare_monthly(proxy_series(asset)["close"], tradeable_series(asset)["close"])
        for asset in load("universe")["asset_classes"]
    }


def segment_check() -> dict:
    """Compare consecutive segments of each spliced proxy where both exist."""
    out = {}
    universe = load("universe")["asset_classes"]
    for asset in universe:
        segs = universe[asset]["proxy"]["segments"]
        if len(segs) < 2:
            continue
        prices, _ = _proxy_segments(asset)
        for i in range(len(segs) - 1):
            def name(s):
                return s.get("synthetic") or "+".join(s["components"])
            out[f"{asset}: {name(segs[i])} vs {name(segs[i + 1])}"] = compare_monthly(prices[i], prices[i + 1])
    return out


def save_proxy_check(check: dict, segments: dict | None = None) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "research_end": config.research_end().date().isoformat(),
        "proxy_vs_tradeable": check,
        "proxy_segments": segments or {},
    }
    (RESULTS_DIR / "proxy_check.json").write_text(json.dumps(payload, indent=2) + "\n")


def load_everything() -> None:
    """Load and clean every series the lab uses (fills FINDINGS and SERIES_INFO)."""
    boe()
    usd_tbill()
    universe = load("universe")
    for asset in universe["asset_classes"]:
        tradeable_series(asset)
        proxy_series(asset)
    for key, spec in universe["research_only"].items():
        if "yahoo" in spec:
            yahoo_clean(spec["yahoo"])
