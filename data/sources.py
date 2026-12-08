"""Raw data sources, with a parquet cache in data/cache/ (gitignored).

Every fetcher returns a DataFrame indexed by naive local dates (one row per trading day).
Prices come back exactly as the source quotes them; `normalise_currency` turns pence into
pounds. Cleaning and validation live in data/validate.py.

Sources:
  yahoo  - via yfinance (free, unofficial: expect occasional breakage). Prices are adjusted
           for splits and dividends, so Dist lines behave like Acc lines.
  stooq  - fallback for LSE lines (unreachable from the cloud sandbox in Dec 2026; untested live).
  boe    - Bank of England database CSV (Bank Rate, FX, gilt yields).
"""
from __future__ import annotations

import io
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

from config import ROOT, load

CACHE_DIR = ROOT / "data" / "cache"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; wind-tunnel research script)"}
BOE_URL = "https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp"
STOOQ_URL = "https://stooq.com/q/d/l/"
PENCE_CODES = {"GBp", "GBX", "GBx"}


class SourceError(RuntimeError):
    """A source failed or returned nothing usable."""


# ---------------------------------------------------------------- currency


def normalise_currency(df: pd.DataFrame, currency: str | None) -> tuple[pd.DataFrame, str | None]:
    """Convert pence (GBp) prices to pounds. Returns (frame, currency after conversion)."""
    if currency in PENCE_CODES:
        df = df.copy()
        for col in ("open", "high", "low", "close"):
            if col in df:
                df[col] = df[col] / 100.0
        return df, "GBP"
    return df, currency


# ---------------------------------------------------------------- fetchers


def _local_dates(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Drop the time zone but keep the exchange's local calendar date."""
    if index.tz is not None:
        index = index.tz_localize(None)
    return pd.DatetimeIndex(index).normalize()


def fetch_yahoo(symbol: str) -> tuple[pd.DataFrame, dict]:
    """Full daily history from Yahoo via yfinance, adjusted for splits and dividends."""
    import yfinance as yf

    ticker = yf.Ticker(symbol)
    try:
        hist = ticker.history(period="max", interval="1d", auto_adjust=True, actions=True)
    except Exception as exc:  # yfinance raises many types
        raise SourceError(f"yahoo {symbol}: {exc}") from exc
    if hist is None or hist.empty:
        raise SourceError(f"yahoo {symbol}: no data")
    meta = ticker.history_metadata or {}
    df = pd.DataFrame(
        {
            "open": hist["Open"].astype(float),
            "close": hist["Close"].astype(float),
            "volume": hist["Volume"].astype(float) if "Volume" in hist else float("nan"),
            "split": hist["Stock Splits"].astype(float) if "Stock Splits" in hist else 0.0,
        }
    )
    df.index = _local_dates(hist.index)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    info = {
        "source": "yahoo",
        "symbol": symbol,
        "currency": meta.get("currency"),
        "instrument_type": meta.get("instrumentType"),
        "exchange": meta.get("exchangeName"),
    }
    return df, info


def fetch_stooq(symbol: str, currency: str | None) -> tuple[pd.DataFrame, dict]:
    """Daily history from Stooq's CSV endpoint. Currency must come from universe.yaml."""
    resp = requests.get(STOOQ_URL, params={"s": symbol, "i": "d"}, headers=HEADERS, timeout=30)
    if resp.status_code != 200 or not resp.text.startswith("Date"):
        raise SourceError(f"stooq {symbol}: HTTP {resp.status_code}")
    raw = pd.read_csv(io.StringIO(resp.text), parse_dates=["Date"]).set_index("Date")
    df = pd.DataFrame({"open": raw["Open"], "close": raw["Close"], "volume": raw.get("Volume"), "split": 0.0})
    df.index = _local_dates(pd.DatetimeIndex(df.index))
    return df.sort_index(), {"source": "stooq", "symbol": symbol, "currency": currency}


def parse_boe_csv(text: str) -> pd.DataFrame:
    """Parse the BoE database CSV (first column DATE like '02 Jan 2020')."""
    if not text.startswith("DATE"):
        raise SourceError("boe: response is not a CSV (bad series code?)")
    df = pd.read_csv(io.StringIO(text))
    df["DATE"] = pd.to_datetime(df["DATE"], format="%d %b %Y")
    df = df.set_index("DATE").sort_index()
    df.index.name = None
    return df.apply(pd.to_numeric, errors="coerce")


def fetch_boe(codes: list[str], start: str = "01/Jan/1975") -> tuple[pd.DataFrame, dict]:
    params = {
        "csv.x": "yes",
        "Datefrom": start,
        "Dateto": "now",
        "SeriesCodes": ",".join(codes),
        "CSVF": "TN",
        "UsingCodes": "Y",
        "VPD": "Y",
        "VFD": "N",
    }
    resp = requests.get(BOE_URL, params=params, headers=HEADERS, timeout=60)
    if resp.status_code != 200:
        raise SourceError(f"boe {codes}: HTTP {resp.status_code}")
    return parse_boe_csv(resp.text), {"source": "boe", "codes": codes}


# ---------------------------------------------------------------- cache


def _cache_name(key: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", key)


def _cache_paths(key: str) -> tuple[Path, Path]:
    stem = CACHE_DIR / _cache_name(key)
    return stem.with_suffix(".parquet"), stem.with_suffix(".meta.json")


def cache_read(key: str, max_age_hours: float | None) -> tuple[pd.DataFrame, dict] | None:
    data_path, meta_path = _cache_paths(key)
    if not (data_path.exists() and meta_path.exists()):
        return None
    meta = json.loads(meta_path.read_text())
    if max_age_hours is not None:
        fetched = datetime.fromisoformat(meta["fetched_at"])
        age_h = (datetime.now(timezone.utc) - fetched).total_seconds() / 3600
        if age_h > max_age_hours:
            return None
    return pd.read_parquet(data_path), meta


def cache_write(key: str, df: pd.DataFrame, meta: dict) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    data_path, meta_path = _cache_paths(key)
    df.to_parquet(data_path)
    meta = dict(meta, fetched_at=datetime.now(timezone.utc).isoformat(), rows=len(df))
    meta_path.write_text(json.dumps(meta, indent=2, default=str))


def _with_retry(fn, attempts: int = 3, wait: float = 2.0):
    last = None
    for i in range(attempts):
        try:
            return fn()
        except SourceError as exc:
            last = exc
            time.sleep(wait * (i + 1))
    raise last  # type: ignore[misc]


def yahoo_series(symbol: str, stooq_symbol: str | None = None, stooq_currency: str | None = None,
                 refresh: bool = False, offline: bool = False) -> tuple[pd.DataFrame, dict]:
    """Cached Yahoo history, falling back to Stooq if Yahoo fails and a Stooq symbol is known.

    offline=True never touches the network (uses any cached copy, however old).
    """
    key = f"yahoo_{symbol}"
    max_age = None if offline else load("settings")["data"]["cache_max_age_hours"]
    if not refresh:
        hit = cache_read(key, max_age)
        if hit is not None:
            return hit
    if offline:
        raise SourceError(f"{symbol}: not in cache and offline=True")
    try:
        df, meta = _with_retry(lambda: fetch_yahoo(symbol))
    except SourceError:
        if not stooq_symbol:
            raise
        df, meta = _with_retry(lambda: fetch_stooq(stooq_symbol, stooq_currency))
    cache_write(key, df, meta)
    return df, meta


def boe_series(codes: list[str], refresh: bool = False, offline: bool = False) -> tuple[pd.DataFrame, dict]:
    key = "boe_" + "_".join(sorted(codes))
    max_age = None if offline else load("settings")["data"]["cache_max_age_hours"]
    if not refresh:
        hit = cache_read(key, max_age)
        if hit is not None:
            return hit
    if offline:
        raise SourceError(f"BoE {codes}: not in cache and offline=True")
    df, meta = _with_retry(lambda: fetch_boe(codes))
    cache_write(key, df, meta)
    return df, meta
