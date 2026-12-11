"""Checks that run before the desk does anything (BRIEF.md rules 4, 9 and 12).

1. Kill switch: the repo variable DESK_ENABLED must be exactly "true".
2. Goalposts: the SHA-256 of config/limits.yaml and config/gates.yaml must match the
   LIMITS_HASH and GATES_HASH repo variables that the owner sets. A mismatch means someone
   changed a goalpost without the owner re-approving it, so the desk refuses to run.
3. Fast lane: limits.yaml must say fast_lane.stage: paper.

`python -m desk.guard --show-hashes` prints the current hashes (they are not secret).
"""
from __future__ import annotations

import os
import sys
from collections.abc import Mapping

import yaml

from config import PROTECTED, ROOT, file_sha256

HASH_VARS = {"limits": "LIMITS_HASH", "gates": "GATES_HASH"}


class GuardError(RuntimeError):
    """The desk must not run."""


class DeskDisabled(GuardError):
    """The kill switch is off. Not a failure: the desk simply stays idle."""


def check_kill_switch(env: Mapping[str, str]) -> None:
    if env.get("DESK_ENABLED", "").strip().lower() != "true":
        raise DeskDisabled("Kill switch is off: repo variable DESK_ENABLED is not 'true'. The desk does nothing.")


def current_hashes() -> dict[str, str]:
    return {name: file_sha256(path) for name, path in PROTECTED.items()}


def check_hashes(env: Mapping[str, str], hashes: Mapping[str, str] | None = None) -> None:
    hashes = dict(hashes) if hashes is not None else current_hashes()
    problems = []
    for name, var in HASH_VARS.items():
        expected = env.get(var, "").strip().lower()
        actual = hashes[name]
        if not expected:
            problems.append(f"{var} is not set. {PROTECTED[name].relative_to(ROOT)} now hashes to {actual}")
        elif expected != actual:
            problems.append(
                f"{PROTECTED[name].relative_to(ROOT)} has changed since the owner approved it. "
                f"Expected {var}={expected}, file now hashes to {actual}. "
                f"If the owner made this change, set {var} to the new value."
            )
    if problems:
        raise GuardError("Goalpost check failed:\n  " + "\n  ".join(problems))


def check_fast_lane_stage(limits: Mapping) -> None:
    stage = (limits.get("fast_lane") or {}).get("stage")
    if stage != "paper":
        raise GuardError(f"fast_lane.stage is {stage!r}. This version accepts only 'paper'.")


def load_limits() -> dict:
    with open(PROTECTED["limits"], encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def run_guards(env: Mapping[str, str] | None = None) -> None:
    """Raise DeskDisabled or GuardError unless the desk may run. Kill switch first."""
    env = os.environ if env is None else env
    check_kill_switch(env)
    check_hashes(env)
    check_fast_lane_stage(load_limits())


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--show-hashes" in argv:
        for name, digest in current_hashes().items():
            print(f"{HASH_VARS[name]}={digest}")
        return 0
    try:
        run_guards()
    except DeskDisabled as exc:
        print(exc)
        return 0
    except GuardError as exc:
        print(exc)
        return 1
    print("Guards passed: kill switch on, goalposts unchanged, fast lane on paper.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
