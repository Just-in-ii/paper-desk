"""Clean and validate price series, and write data/quality.md.

Run `python -m data.validate` to download (or reuse the cache), clean every series the lab
uses, compare each research proxy with its tradeable line, and write data/quality.md.

Rules (BRIEF.md section 7):
  * Pence/pound mix-ups (a price ~100x or ~0.01x its neighbours) are rescaled.
  * On an ETF or fund, a day-on-day move above 40% is a data error, not a return:
      - a one-day spike that reverts is removed (the day takes the previous price);
      - a jump that sticks is neutralised by rescaling the earlier history, and flagged.
  * Stale prices (unchanged for 5+ trading days), gaps of 3+ missing weekdays and
    splits are reported but not changed.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from config import ROOT, load

QUALITY_PATH = ROOT / "data" / "quality.md"

# Yahoo instrumentType -> our kind
KIND_BY_TYPE = {
    "ETF": "etf",
    "EQUITY": "etf",          # e.g. SGLN, an ETC that Yahoo files as equity
    "MUTUALFUND": "fund",
    "CRYPTOCURRENCY": "crypto",
    "INDEX": "rate",          # ^IRX is a yield, not a price
    "CURRENCY": "fx",
}


@dataclass
class Finding:
    series: str
    check: str
    date: str
    detail: str
    severity: str  # fixed | warn | info | error


def _weekday_gaps(index: pd.DatetimeIndex, min_missing: int = 3) -> list[tuple[pd.Timestamp, pd.Timestamp, int]]:
    """Gaps between consecutive dates with at least `min_missing` weekdays missing."""
    if len(index) < 2:
        return []
    d = index.values.astype("datetime64[D]")
    missing = np.busday_count(d[:-1] + 1, d[1:])
    out = []
    for i in np.flatnonzero(missing >= min_missing):
        out.append((index[i], index[i + 1], int(missing[i])))
    return out


def _stale_runs(close: pd.Series, min_len: int) -> list[tuple[pd.Timestamp, pd.Timestamp, int]]:
    """Runs of at least `min_len` consecutive identical closes."""
    same = close.eq(close.shift(1))
    run_id = (~same).cumsum()
    out = []
    for _, grp in close.groupby(run_id):
        if len(grp) >= min_len:
            out.append((grp.index[0], grp.index[-1], len(grp)))
    return out


def fix_hundredfold(df: pd.DataFrame, name: str) -> tuple[pd.DataFrame, list[Finding]]:
    """Rescale prices that sit ~100x above or below their neighbours (pence/pound mix-ups)."""
    df = df.copy()
    findings: list[Finding] = []
    med = df["close"].rolling(11, center=True, min_periods=1).median()
    ratio = df["close"] / med
    hi = ratio.between(50, 200)
    lo = ratio.between(0.005, 0.02)
    for mask, factor, word in ((hi, 0.01, "divided by 100"), (lo, 100.0, "multiplied by 100")):
        if mask.any():
            df.loc[mask, "close"] *= factor
            if "open" in df:
                df.loc[mask, "open"] *= factor
            for ts in df.index[mask][:20]:
                findings.append(Finding(name, "pence_pound_jump", ts.date().isoformat(), f"close {word}", "fixed"))
            if mask.sum() > 20:
                findings.append(Finding(name, "pence_pound_jump", "", f"{int(mask.sum()) - 20} more days {word}", "fixed"))
    if "open" in df:
        oratio = df["open"] / df["close"]
        ohi, olo = oratio.between(50, 200), oratio.between(0.005, 0.02)
        df.loc[ohi, "open"] *= 0.01
        df.loc[olo, "open"] *= 100.0
        n = int(ohi.sum() + olo.sum())
        if n:
            findings.append(Finding(name, "pence_pound_open", "", f"{n} open prices rescaled by 100", "fixed"))
    return df, findings


def fix_big_moves(df: pd.DataFrame, name: str, max_move: float) -> tuple[pd.DataFrame, list[Finding]]:
    """Treat day-on-day moves above max_move as data errors (spikes removed, jumps neutralised)."""
    df = df.copy()
    findings: list[Finding] = []
    close = df["close"].to_numpy(dtype=float).copy()
    opens = df["open"].to_numpy(dtype=float).copy() if "open" in df else None
    for _ in range(len(close)):
        prev = close[:-1]
        ret = close[1:] / prev - 1.0
        bad = np.flatnonzero(np.abs(ret) > max_move)
        if bad.size == 0:
            break
        t = bad[0] + 1  # index of the offending day
        when = df.index[t].date().isoformat()
        move = ret[bad[0]]
        reverts = t + 1 < len(close) and abs(close[t + 1] / close[t - 1] - 1.0) <= max_move
        if reverts:
            close[t] = close[t - 1]
            if opens is not None:
                opens[t] = np.nan
            findings.append(Finding(name, "spike_removed", when, f"one-day move of {move:+.0%} reverted next day; price replaced by previous close", "fixed"))
        else:
            factor = close[t] / close[t - 1]
            close[:t] *= factor
            if opens is not None:
                opens[:t] *= factor
            findings.append(Finding(name, "jump_neutralised", when, f"move of {move:+.0%} did not revert; earlier history rescaled so it counts as 0%. Check by hand", "error"))
    df["close"] = close
    if opens is not None:
        df["open"] = opens
    return df, findings


def clean_prices(df: pd.DataFrame, name: str, kind: str) -> tuple[pd.DataFrame, list[Finding]]:
    """Clean one price series (columns open/close, optional split). Returns (clean df, findings)."""
    settings = load("settings")["data"]
    max_move = settings["etf_max_daily_move_pct"] / 100.0
    stale_days = int(settings["stale_run_days"])
    gap_days = int(settings["gap_weekdays"])
    findings: list[Finding] = []
    df = df.sort_index()
    df = df[~df.index.duplicated(keep="last")]

    if kind == "rate":
        bad = df["close"].isna()
        if bad.any():
            findings.append(Finding(name, "missing_values", "", f"{int(bad.sum())} empty days dropped", "info"))
        df = df[~bad]
        for a, b, n in _weekday_gaps(df.index, 6):
            findings.append(Finding(name, "gap", a.date().isoformat(), f"{n} weekdays missing before {b.date()}", "warn"))
        return df, findings

    bad = df["close"].isna() | (df["close"] <= 0)
    if bad.any():
        findings.append(Finding(name, "bad_price", "", f"{int(bad.sum())} days with no/zero price dropped", "info"))
    df = df[~bad].copy()
    if "open" in df:
        df.loc[~(df["open"] > 0), "open"] = np.nan

    if kind in ("etf", "fund"):
        df, f = fix_hundredfold(df, name)
        findings += f
        df, f = fix_big_moves(df, name, max_move)
        findings += f
        if "open" in df:
            off = (df["open"] / df["close"] - 1.0).abs() > max_move
            if off.any():
                df.loc[off, "open"] = np.nan
                findings.append(Finding(name, "open_outlier", "", f"{int(off.sum())} open prices >{max_move:.0%} from the close set to blank (fills use the close)", "fixed"))

    if kind != "crypto":
        runs = _stale_runs(df["close"], stale_days)
        for a, b, n in runs[:10]:
            findings.append(Finding(name, "stale", a.date().isoformat(), f"price unchanged for {n} trading days to {b.date()}", "warn"))
        if len(runs) > 10:
            findings.append(Finding(name, "stale", "", f"{len(runs) - 10} more stale runs", "warn"))
        gaps = _weekday_gaps(df.index, gap_days)
        for a, b, n in gaps[:10]:
            findings.append(Finding(name, "gap", a.date().isoformat(), f"{n} weekdays missing before {b.date()}", "warn"))
        if len(gaps) > 10:
            findings.append(Finding(name, "gap", "", f"{len(gaps) - 10} more gaps", "warn"))

    if "split" in df:
        for ts, val in df["split"][(df["split"] != 0) & (df["split"] != 1)].items():
            findings.append(Finding(name, "split", ts.date().isoformat(), f"split factor {val:g} (prices already adjusted by source)", "info"))
    return df, findings


# ---------------------------------------------------------------- report


def _check_rows(check: dict) -> list[str]:
    rows = []
    for name, r in check.items():
        if r.get("months", 0) < 12:
            rows.append(f"| {name} | {r.get('note', 'too short')} | {r.get('months', 0)} | | | |")
            continue
        rows.append(
            f"| {name} | {r['start']} to {r['end']} | {r['months']} | {r['correlation']:.3f} | {r['annual_return_gap_pct']:+.2f}% | {r['tracking_error_pct']:.2f}% |"
        )
    return rows


def write_quality_report(series_info: dict, findings: list[Finding], proxy_check: dict, segment_check: dict | None = None) -> str:
    """Render data/quality.md (phone-sized: a summary table, then the detail)."""
    now = datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")
    lines = [
        "# Data quality",
        "",
        f"Generated {now} by `python -m data.validate`. Do not edit by hand.",
        "",
        "## Summary",
        "",
        "| Series | Kind | Quoted in | From | To | Fixed | Warnings | Errors |",
        "|---|---|---|---|---|---|---|---|",
    ]
    by_series: dict[str, list[Finding]] = {}
    for f in findings:
        by_series.setdefault(f.series, []).append(f)
    for name, info in series_info.items():
        fs = by_series.get(name, [])
        n_fix = sum(f.severity == "fixed" for f in fs)
        n_warn = sum(f.severity == "warn" for f in fs)
        n_err = sum(f.severity == "error" for f in fs)
        lines.append(
            f"| {name} | {info.get('kind', '')} | {info.get('currency', '')} | {info.get('first', '')} | {info.get('last', '')} | {n_fix} | {n_warn} | {n_err} |"
        )

    lines += ["", "## Proxy vs tradeable line (research period overlap, monthly returns in GBP)", ""]
    header = [
        "| Compared | Overlap | Months | Correlation | Return gap a year | Tracking error |",
        "|---|---|---|---|---|---|",
    ]
    if proxy_check:
        lines += header + _check_rows(proxy_check)
        lines += [
            "",
            "Return gap = proxy minus tradeable line, a year. Correlation near 1 and a small tracking error mean the proxy is a fair stand-in.",
        ]
    if segment_check:
        lines += ["", "## Proxy segments vs each other (research period overlap)", ""]
        lines += header + _check_rows(segment_check)
        lines += ["", "Checks the older part of each spliced proxy against the newer part where both exist."]

    lines += ["", "## Detail", ""]
    any_detail = False
    for name in series_info:
        fs = [f for f in by_series.get(name, []) if f.severity in ("fixed", "warn", "error")]
        if not fs:
            continue
        any_detail = True
        lines.append(f"**{name}**")
        for f in fs[:12]:
            when = f"{f.date}: " if f.date else ""
            lines.append(f"- {f.severity.upper()} {f.check}: {when}{f.detail}")
        if len(fs) > 12:
            lines.append(f"- ... {len(fs) - 12} more")
        lines.append("")
    if not any_detail:
        lines.append("No issues found.")
    text = "\n".join(lines).rstrip() + "\n"
    QUALITY_PATH.write_text(text)
    return text


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from data import panel

    refresh = "--refresh" in argv
    offline = "--offline" in argv
    panel.configure(refresh=refresh, offline=offline)
    panel.load_everything()
    check = panel.proxy_check()
    seg = panel.segment_check()
    panel.save_proxy_check(check, seg)
    write_quality_report(panel.SERIES_INFO, panel.FINDINGS, check, seg)
    n_err = sum(f.severity == "error" for f in panel.FINDINGS)
    n_warn = sum(f.severity == "warn" for f in panel.FINDINGS)
    print(f"Validated {len(panel.SERIES_INFO)} series: {n_err} errors, {n_warn} warnings. See data/quality.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
