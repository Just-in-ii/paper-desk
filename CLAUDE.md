# CLAUDE.md

**Project.** Wind Tunnel: a strategy lab plus a slow paper desk for UK-listed ETFs. Full spec in BRIEF.md.

**Working style.** Justin is a chartered accountant (CA(SA)) and finance analyst, not a coder. He directs in plain English, often from his phone, and likes audit framing. Make routine build decisions yourself and flag risks as you go. Ask him only about money, limits, gate thresholds, or anything irreversible. Explain every manual step click by click. Keep reports short enough to read on a phone.

**Hard rules**

1. **No real money.** The code never places orders. At the Track stage it writes an order ticket and Justin trades by hand.
2. **AI never makes the trading decision at runtime.** Strategies are Python code with parameters fixed before testing. Claude and Grok may propose ideas, write code and review results. Reason: an LLM's opinion can't be backtested honestly, because it was trained on what happened next.
3. **Every number comes from the engine.** Any figure in a report or chat reply must trace to a file in `lab/results/` or `desk/state/`. Never estimate or recall a performance number.
4. **The goalposts are Justin's.** `config/limits.yaml` and `config/gates.yaml` are read-only for AI. This is enforced by Claude Code deny rules and a hash check. If you think a threshold is wrong, say so. Don't change it.
5. **The holdout is sealed.** Data from `holdout_start` (in `gates.yaml`) onward is read only by `lab/holdout.py`, once per strategy version, and every run is logged in `lab/holdout_log.csv`. An idea that fails the holdout is dead. Tweaking it and retrying on the same holdout is not allowed.
6. **Log every trial.** Every strategy and parameter set evaluated gets a line in `lab/trials.csv`, including failures and abandoned ideas. The pass bar rises with the number of ideas tried (section 9).
7. **Costs are always on.** Never report a backtest without costs.
8. **UK constraints.** Tradeable means UCITS ETFs on the London Stock Exchange, long-only, no leverage (ISA-compatible). No crypto derivatives. Crypto and FX are research-only.
9. **One scheduler, one kill switch.** Every scheduled job lives in `.github/workflows/` and is listed in README.md. Every job first checks the repo variable `DESK_ENABLED` and exits unless it is `true`.
10. **No secrets in git.** The repo is public (Justin's decision, 8 Dec 2026, replacing "private repo"), so treat every file, commit message, issue and Actions log as readable by anyone. Keys go only in `.env` locally (gitignored) and in GitHub Actions secrets. Never print a key in logs.
11. **Tests before commits.** Run `pytest` before every commit. Never commit failing tests.
12. **The fast lane is paper only.** `limits.yaml` holds `fast_lane.stage: paper` and the code refuses any other value. Every fast-lane alert is labelled PAPER. Fast-lane ideas use the same lab and the same trials count as the slow lane, and must beat the slow lane, not just the baselines (section 17).

---

## Working notes (added in Phase 1)

**Commands** (from the repo root, inside the venv: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`)

- `pytest` runs the whole suite offline. It must pass before every commit.
- `python -m data.validate` downloads and caches all series, cleans them, and writes `data/quality.md`.
- `python -m lab.baselines` writes B1–B3 results to `lab/results/` and `reports/baselines.md`.
- `python -m desk.guard --show-hashes` prints the SHA-256 of `limits.yaml` and `gates.yaml`.

**Guardrail mechanics**

- `.claude/settings.json` denies Claude's file tools on `config/limits.yaml`, `config/gates.yaml`, `lab/holdout_log.csv` and itself. Deny rules can't see inside a Python script, so never write those files by any route. `lab/holdout.py` (Phase 4) is the only code that appends to the holdout log.
- The desk refuses to run unless the files' hashes match the `LIMITS_HASH` and `GATES_HASH` repo variables that Justin sets. If an edit slips through, the desk stops and tells him.
- `data.panel.research_panel()` stops the day before `holdout_start`. Asking `data.panel.build_panel()` for later dates raises `SealedDataError` unless the caller is `lab.holdout` or the desk.

**Public repo: what never goes in a file, commit message, issue or Actions log**

- API keys or tokens of any kind.
- Justin's real money: pot size, loss limit, real fills or holdings, broker or account details. Paper (pretend-money) numbers are fine.
- Personal details (email address, home address, employer).
- `tests/test_privacy.py` scans tracked files for keys and email addresses before every commit; GitHub secret scanning and push protection are also on.
- Before Track (Phase 9), design how real-money data stays private. The brief's plan (pot in `limits.yaml`, fills as issue replies or in `desk/state/fills.csv`) would publish it. Recommended: real values in Actions secrets (e.g. `POT_GBP`, `MAX_LOSS_GBP`) with `limits.yaml` keeping `null`, and the real ledger encrypted with a key held in Actions secrets. Public tickets show target weights, not units or pounds. Justin decides.

**Decisions by Justin (don't reopen unless he does)**

- 8 Dec 2026: the repo stays public, locked down as far as GitHub allows.
- 8 Dec 2026: gold dropped. SGLN is an ETC, not a UCITS ETF (rule 8). Every tradeable line must be a UCITS ETF (`tests/test_guardrails.py`).

**Data conventions**

- All prices are in GBP. Pence (GBp) lines are divided by 100 on load.
- `tradeable` series are the real LSE lines. `proxy` series are long-history research stand-ins, labelled PROXY in every output.
- Proxies have no open price, so fills on proxies happen at the next day's close (slightly conservative).
- Cash earns Bank Rate less the drag in `settings.yaml`. Sharpe ratios use Bank Rate with no drag.

**Phase status**

- [x] Phase 1: skeleton, guardrails, data, baselines
- [ ] Phase 2: engine, S1, Gate 1
- [ ] Phase 3: Gates 2–5, trials log, controls
- [ ] Phase 4: Grok challenger, holdout vault
- [ ] Phase 5: research sprint
- [ ] Phase 6: paper desk
- [ ] Phase 7: fast lane (paper only)
