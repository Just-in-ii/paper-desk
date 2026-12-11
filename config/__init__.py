"""Read the YAML files in config/. Nothing here writes to them."""
from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"

# The owner's files: read-only for AI, hash-checked by the desk.
PROTECTED = {
    "limits": CONFIG_DIR / "limits.yaml",
    "gates": CONFIG_DIR / "gates.yaml",
}


@lru_cache(maxsize=None)
def load(name: str) -> dict:
    """Load config/<name>.yaml as a dict."""
    with open(CONFIG_DIR / f"{name}.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def file_sha256(path: Path) -> str:
    """SHA-256 of a file's raw bytes, as lowercase hex."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def holdout_start() -> pd.Timestamp:
    return pd.Timestamp(load("gates")["holdout_start"])


def research_start() -> pd.Timestamp:
    return pd.Timestamp(load("gates")["research_start"])


def research_end() -> pd.Timestamp:
    """Last day of the research period: the day before the holdout starts."""
    return holdout_start() - pd.Timedelta(days=1)


def cost_per_side(tier: str, fast: bool = False) -> float:
    """Per-side trading cost for a cost tier, as a fraction (0.001 = 0.10%)."""
    costs = load("costs")
    pct = float(costs["per_side_pct"][tier]) + float(costs.get("stamp_duty_pct", 0.0))
    if fast:
        pct *= float(costs["fast"]["multiplier"])
    return pct / 100.0
