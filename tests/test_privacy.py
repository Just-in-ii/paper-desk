"""Treat the repo as public (CLAUDE.md rules 10 and 13). Nothing private may sit in a tracked file.

Scans every file git tracks for API keys, tokens, private keys and personal email addresses.
GitHub's push protection is a second line of defence; this one runs before every commit.
"""
from __future__ import annotations

import re
import subprocess

from config import ROOT

SECRET_PATTERNS = {
    "xAI key": r"\bxai-[A-Za-z0-9]{20,}",
    "OpenAI/Anthropic-style key": r"\bsk-(?:ant-)?[A-Za-z0-9_\-]{20,}",
    "GitHub token": r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,})",
    "AWS key": r"\bAKIA[0-9A-Z]{16}\b",
    "private key": "-----BEGIN [A-Z ]*" + "PRIVATE KEY-----",
    "URL with a key in it": r"[?&](?:api[-_]?key|token|secret)=(?!SECRET|YOUR|xxx)[A-Za-z0-9\-_]{16,}",
}
EMAIL = r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"
ALLOWED_EMAILS = (
    r"noreply@anthropic\.com",
    r"[A-Za-z0-9+._\-]*@users\.noreply\.github\.com",
)


def _tracked_text_files():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    for rel in filter(None, out.decode().split("\0")):
        path = ROOT / rel
        if not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data[:4096]:
            continue  # binary
        yield rel, data.decode("utf-8", errors="replace")


def test_no_keys_or_tokens_in_tracked_files():
    hits = []
    for rel, text in _tracked_text_files():
        for label, pattern in SECRET_PATTERNS.items():
            if re.search(pattern, text):
                hits.append(f"{rel}: {label}")
    assert not hits, "possible secrets in tracked files: " + "; ".join(hits)


def test_no_personal_email_addresses_in_tracked_files():
    hits = []
    for rel, text in _tracked_text_files():
        for m in re.finditer(EMAIL, text):
            if not any(re.fullmatch(a, m.group(0)) for a in ALLOWED_EMAILS):
                hits.append(f"{rel}: an email address at position {m.start()}")
    assert not hits, "; ".join(hits)
