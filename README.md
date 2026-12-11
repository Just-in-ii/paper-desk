# Wind Tunnel

A strategy lab with a slow paper-trading desk on the end, for liquid UK-listed ETFs.
Claude proposes and codes simple rules-based strategies; a deterministic engine tests them
with costs and luck-killing gates; Grok reviews the survivors; anything that passes goes to
a paper desk. **No AI places orders.** Full spec: [BRIEF.md](BRIEF.md). Rules for Claude:
[CLAUDE.md](CLAUDE.md). Hobby project, not financial advice.

**Status:** Phase 1 done (skeleton, guardrails, data, baselines). Latest outputs:
[reports/baselines.md](reports/baselines.md) and [data/quality.md](data/quality.md).

## Scheduled jobs

Every job that GitHub runs is listed here (BRIEF.md rule 9). Each checks `DESK_ENABLED` first.

| Workflow | When it runs | What it does |
|---|---|---|
| `.github/workflows/desk.yml` | **Manual only** (no schedule until Phase 6) | Checks the kill switch, the goalpost hashes and that the fast lane is on paper, then runs the tests. Trades nothing, commits nothing. |

Run it from your phone: **Actions** tab → **desk** → **Run workflow**.

## Repo variables (Settings → Secrets and variables → Actions → Variables)

| Variable | Set by | Purpose |
|---|---|---|
| `DESK_ENABLED` | Owner | Kill switch. Every job does nothing unless this is exactly `true`. |
| `LIMITS_HASH` | Owner | SHA-256 of `config/limits.yaml` as the owner approved it. On a mismatch the desk refuses to run. |
| `GATES_HASH` | Owner | Same for `config/gates.yaml`. |

Secrets (Phase 4 onward): `XAI_API_KEY` for the Grok challenger. Never commit keys; locally they go in `.env` (see `.env.example`).

## Who can change what

| File | Who | Protection |
|---|---|---|
| `config/limits.yaml`, `config/gates.yaml` | Owner only | Claude Code deny rules (`.claude/settings.json`) and the hash check above |
| `lab/holdout_log.csv` | Only `lab/holdout.py` (Phase 4) | Claude Code deny rule |
| `config/universe.yaml`, `costs.yaml`, `settings.yaml` | Claude, with the owner's review | Git history |

## Treat this repo as public

Whether or not it is public right now, nothing private goes in the code, results, issues or
Actions logs: no keys, no real pot size or trades, nothing about the owner. Paper
(pretend-money) results are fine. `tests/test_privacy.py` checks every tracked file for keys
and email addresses. Before the Track stage, real-money data gets a private home (see CLAUDE.md).

## Running it locally

```bash
cd wind-tunnel
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest                       # all tests, offline
python -m data.validate      # download data, write data/quality.md
python -m lab.baselines      # B1-B3 into lab/results/ and reports/baselines.md
python -m desk.guard --show-hashes
```

Needs Python 3.11 or newer.

## Layout

```
config/    universe, costs, settings, gates (owner), limits (owner)
data/      sources.py (Yahoo, Stooq, BoE), validate.py, panel.py, quality.md, cache/ (gitignored)
lab/       engine.py, baselines.py, provenance.py, strategies/, results/, trials.csv, holdout_log.csv
desk/      run.py, guard.py, state/
reports/   phone-sized markdown reports
tests/     pytest suite (offline)
```
