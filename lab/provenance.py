"""Audit stamp for every result file: git commit, data hash, dates and cost settings."""
from __future__ import annotations

import subprocess
from datetime import datetime, timezone

from config import ROOT, load


def git_info() -> dict:
    def run(*args: str) -> str:
        try:
            return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return ""

    commit = run("rev-parse", "HEAD")
    dirty = bool(run("status", "--porcelain", "--untracked-files=no"))
    return {"commit": commit or "unknown", "dirty": dirty}


def stamp(panel, **extra) -> dict:
    """Provenance block for a result JSON."""
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git": git_info(),
        "data": {
            "line": panel.line,
            "hash": panel.data_hash(),
            "start": panel.dates[0].date().isoformat(),
            "end": panel.dates[-1].date().isoformat(),
            "labels": panel.labels,
        },
        "costs": {
            "config": load("costs"),
            "per_side_by_asset_pct": {a: round(c * 100, 4) for a, c in panel.cost.items()},
            "cash_drag_pct_a_year": load("settings")["cash"]["drag_pct_per_year"],
        },
        **extra,
    }
