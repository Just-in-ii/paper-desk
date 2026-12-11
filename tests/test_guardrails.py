"""Guardrails: goalpost hashes, kill switch, fast lane on paper, deny rules, one scheduler."""
from __future__ import annotations

import json
import subprocess

import pytest
import yaml

import config
from config import ROOT
from desk import guard, run

GOOD_ENV = {"DESK_ENABLED": "true"}


def _env(**extra):
    hashes = guard.current_hashes()
    return {**GOOD_ENV, "LIMITS_HASH": hashes["limits"], "GATES_HASH": hashes["gates"], **extra}


# ---------------------------------------------------------------- hash check


def test_matching_hashes_pass():
    guard.check_hashes(_env())


def test_changed_limits_file_makes_the_desk_refuse():
    env = _env(LIMITS_HASH="0" * 64)
    with pytest.raises(guard.GuardError, match="limits.yaml has changed"):
        guard.check_hashes(env)


def test_changed_gates_file_makes_the_desk_refuse():
    hashes = {**guard.current_hashes(), "gates": "f" * 64}
    with pytest.raises(guard.GuardError, match="gates.yaml has changed"):
        guard.check_hashes(_env(), hashes=hashes)


def test_missing_hash_variable_makes_the_desk_refuse():
    env = _env()
    del env["GATES_HASH"]
    with pytest.raises(guard.GuardError, match="GATES_HASH is not set"):
        guard.check_hashes(env)


def test_desk_run_exits_with_failure_on_hash_mismatch(monkeypatch, capsys):
    for k, v in _env(LIMITS_HASH="0" * 64).items():
        monkeypatch.setenv(k, v)
    assert run.main() == 1
    assert "has changed" in capsys.readouterr().out


# ---------------------------------------------------------------- kill switch


@pytest.mark.parametrize("value", [None, "", "false", "False", "no", "1", "yes"])
def test_kill_switch_off_unless_exactly_true(value):
    env = {} if value is None else {"DESK_ENABLED": value}
    with pytest.raises(guard.DeskDisabled):
        guard.check_kill_switch(env)


def test_kill_switch_is_checked_before_anything_else(monkeypatch, capsys):
    monkeypatch.setenv("DESK_ENABLED", "false")
    monkeypatch.delenv("LIMITS_HASH", raising=False)
    monkeypatch.delenv("GATES_HASH", raising=False)
    assert run.main() == 0  # idle, not a failure
    assert "Kill switch is off" in capsys.readouterr().out


def test_desk_runs_when_switch_on_and_hashes_match(monkeypatch, capsys):
    for k, v in _env().items():
        monkeypatch.setenv(k, v)
    assert run.main() == 0
    assert "Guards passed" in capsys.readouterr().out


def test_every_workflow_job_checks_the_kill_switch_first():
    workflows = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
    assert workflows, "expected at least one workflow"
    for wf in workflows:
        doc = yaml.safe_load(wf.read_text())
        for name, job in doc["jobs"].items():
            cond = str(job.get("if", "")).replace(" ", "")
            assert "vars.DESK_ENABLED=='true'" in cond, f"{wf.name}:{name} does not check DESK_ENABLED"


def test_every_workflow_is_listed_in_the_readme():
    readme = (ROOT / "README.md").read_text()
    for wf in (ROOT / ".github" / "workflows").glob("*.y*ml"):
        assert f".github/workflows/{wf.name}" in readme, f"{wf.name} missing from README.md"


# ---------------------------------------------------------------- fast lane


@pytest.mark.parametrize("stage", ["live", "track", "simulator", None, "PAPER"])
def test_fast_lane_refuses_any_stage_but_paper(stage):
    with pytest.raises(guard.GuardError):
        guard.check_fast_lane_stage({"fast_lane": {"stage": stage}})


def test_fast_lane_is_on_paper_in_limits_file():
    guard.check_fast_lane_stage(guard.load_limits())
    assert guard.load_limits()["fast_lane"]["stage"] == "paper"


# ---------------------------------------------------------------- Claude Code deny rules


def test_claude_code_cannot_edit_the_goalposts():
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text())
    deny = set(settings["permissions"]["deny"])
    for path in ("./config/limits.yaml", "./config/gates.yaml", "./lab/holdout_log.csv", "./.claude/settings.json"):
        assert f"Edit({path})" in deny, f"missing deny rule for {path}"


# ---------------------------------------------------------------- config consistency


def test_every_tradeable_line_is_on_the_owners_whitelist():
    # Subset, not equality: a line the owner approved but the universe no longer uses is harmless.
    tickers = {a["tradeable"]["ticker"] for a in config.load("universe")["asset_classes"].values()}
    assert tickers <= set(guard.load_limits()["instrument_whitelist"])


def test_every_tradeable_line_is_a_ucits_etf():
    # BRIEF.md rule 8. This is why gold (SGLN, an ETC) was dropped on 8 Dec 2026.
    for name, a in config.load("universe")["asset_classes"].items():
        assert a["tradeable"]["wrapper"] == "UCITS ETF", f"{name}: {a['tradeable']['wrapper']}"


def test_crypto_and_fx_are_never_in_the_tradeable_universe():
    whitelist = set(guard.load_limits()["instrument_whitelist"])
    research_only = config.load("universe")["research_only"]
    assert not whitelist & {k.upper() for k in research_only}


def test_audit_logs_exist_with_headers():
    assert (ROOT / "lab" / "trials.csv").read_text().startswith("timestamp,")
    assert (ROOT / "lab" / "holdout_log.csv").read_text().startswith("timestamp,")


def test_secrets_and_cache_are_gitignored():
    for path in (".env", "data/cache/x.parquet"):
        res = subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT)
        assert res.returncode == 0, f"{path} is not gitignored"
