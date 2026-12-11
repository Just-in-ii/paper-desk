"""Desk entry point, run by .github/workflows/desk.yml.

Phase 1: runs the guards only (kill switch, goalpost hashes, fast lane on paper).
Phase 6 adds the daily paper desk after the guards pass. It never places real orders.
"""
from __future__ import annotations

import sys

from desk.guard import DeskDisabled, GuardError, run_guards


def main() -> int:
    try:
        run_guards()
    except DeskDisabled as exc:
        print(exc)
        return 0
    except GuardError as exc:
        print(exc)
        return 1  # a failed run makes GitHub email the owner
    print("Guards passed. The paper desk itself arrives in Phase 6, so there is nothing else to do yet.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
