"""Baselines B1-B3 (BRIEF.md section 8). Never optimised; same dates as whatever they're compared with.

  B1: 100% global equities, bought once and held ("did nothing").
  B2: 60% global equities, 40% GBP-hedged global bonds, rebalanced at each year end.
  B3: cash at Bank Rate (less the cash drag, like any day in cash).

`python -m lab.baselines` runs them over the research period on both data lines and writes
lab/results/baselines_{proxy,tradeable}.json and reports/baselines.md.
"""
from __future__ import annotations

import json
import sys

import pandas as pd

import config
from config import ROOT
from data import panel as data_panel
from data.panel import Panel
from lab import engine
from lab.provenance import stamp

RESULTS_DIR = ROOT / "lab" / "results"
REPORT_PATH = ROOT / "reports" / "baselines.md"

EQ, BONDS = "global_equity", "global_bonds_gbp_hedged"
NAMES = {"B1": "Global equities, buy and hold", "B2": "60/40 equities/bonds, yearly", "B3": "Cash at Bank Rate"}


def b1_targets(panel: Panel) -> pd.DataFrame:
    start = panel.first_common_date([EQ])
    return pd.DataFrame({EQ: [1.0]}, index=[start])


def b2_targets(panel: Panel) -> pd.DataFrame:
    start = panel.first_common_date([EQ, BONDS])
    dates = panel.dates[panel.dates >= start]
    # The last trading day of each calendar year, but not the panel's final partial year.
    year_ends = pd.Series(dates, index=dates).groupby(dates.year).last().iloc[:-1]
    signal_dates = sorted({start, *[d for d in year_ends if d > start]})
    return pd.DataFrame({EQ: 0.6, BONDS: 0.4}, index=pd.DatetimeIndex(signal_dates))


def b3_targets(panel: Panel) -> pd.DataFrame:
    return pd.DataFrame(columns=list(panel.close.columns), dtype=float)


TARGETS = {"B1": b1_targets, "B2": b2_targets, "B3": b3_targets}


def run_all(panel: Panel) -> dict:
    """Run B1-B3 over the whole panel. Returns {name: metrics dict}."""
    return {name: engine.metrics(engine.simulate(panel, fn(panel)), panel) for name, fn in TARGETS.items()}


def baseline_panel(line: str) -> Panel:
    """Research-period panel cut to the first day both baseline assets have prices."""
    p = data_panel.research_panel(line, assets=[EQ, BONDS])
    return p.between(start=p.first_common_date([EQ, BONDS]))


def run_line(line: str) -> dict:
    panel = baseline_panel(line)
    payload = stamp(
        panel,
        kind="baselines",
        description={k: NAMES[k] for k in NAMES},
        holdout_start=config.holdout_start().date().isoformat(),
        results=run_all(panel),
    )
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / f"baselines_{line}.json").write_text(json.dumps(payload, indent=2) + "\n")
    return payload


def _fmt(v, pct=True, digits=1):
    if v is None:
        return "n/a"
    return f"{v:.{digits}f}%" if pct else f"{v:.2f}"


def render_report(payloads: dict[str, dict]) -> str:
    """reports/baselines.md: phone-sized, every number read from the result JSONs."""
    hs = config.holdout_start()
    holdout = f"{hs.day} {hs.strftime('%b %Y')}"
    lines = [
        "# Baselines B1–B3",
        "",
        f"Research period only: the holdout from {holdout} stays sealed. Costs on. "
        "Numbers come from `lab/results/baselines_proxy.json` and `lab/results/baselines_tradeable.json`.",
    ]
    titles = {
        "proxy": "Long history (PROXY data)",
        "tradeable": "Real LSE lines (VWRP, VAGS)",
    }
    for line, payload in payloads.items():
        d = payload["data"]
        start = pd.Timestamp(d["start"]).strftime("%b %Y")
        end = pd.Timestamp(d["end"]).strftime("%b %Y")
        lines += [
            "",
            f"## {titles[line]}, {start} to {end}",
            "",
            "| | CAGR | Sharpe | Max drawdown |",
            "|---|---|---|---|",
        ]
        for name, m in payload["results"].items():
            lines.append(f"| {name} {NAMES[name]} | {_fmt(m['cagr_pct'])} | {_fmt(m['sharpe'], pct=False)} | {_fmt(m['max_drawdown_pct'])} |")
        b1 = payload["results"]["B1"]
        lines += [
            "",
            f"B1's worst fall bottomed on {b1['max_drawdown_date']}; its longest spell below a previous high was "
            f"{b1['longest_underwater_days'] / 30.44:.0f} months.",
        ]
    lines += [
        "",
        "## Notes",
        "",
        "- All returns in GBP, after trading costs (0.10% or 0.25% a side by line). Fund charges are inside the prices.",
        "- B1 buys once. B2 rebalances at each year end and fills the next day. B3 earns Bank Rate less 0.10% a year.",
        "- Sharpe is measured against Bank Rate. Cash has almost no volatility, so its Sharpe is n/a.",
        "- PROXY data stands in for the real lines before they existed: see `data/quality.md` for how closely each tracks.",
        f"- Code {payloads['proxy']['git']['commit'][:7]}"
        + (" (uncommitted changes)" if payloads["proxy"]["git"]["dirty"] else "")
        + f", proxy data hash {payloads['proxy']['data']['hash'][:12]}.",
    ]
    text = "\n".join(lines) + "\n"
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(text)
    return text


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    data_panel.configure(refresh="--refresh" in argv, offline="--offline" in argv)
    payloads = {line: run_line(line) for line in ("proxy", "tradeable")}
    print(render_report(payloads))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
