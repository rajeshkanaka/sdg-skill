from __future__ import annotations

import importlib

from sdg_skill.io import redact as redact_mod
from sdg_skill.io.redact import redact, redact_str


def test_redacts_openai_style_key():
    out = redact_str("OPENAI_API_KEY=sk-abcdef0123456789ABCDEF0123456789")
    assert "sk-" in out
    assert "***REDACTED***" in out
    assert "abcdef" not in out


def test_redacts_google_api_key():
    s = "key=AIzaSyD1234567890abcdefghijklmnopqrstuv"
    out = redact_str(s)
    assert "***REDACTED***" in out
    assert "1234567890" not in out


def test_redacts_github_token():
    s = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"
    out = redact_str(s)
    assert "***REDACTED***" in out


def test_redacts_aws_access_key():
    s = "AKIAIOSFODNN7EXAMPLE"
    out = redact_str(s)
    assert "AKIA***REDACTED***" in out


def test_redacts_private_key_block():
    pem = "-----BEGIN RSA PRIVATE KEY-----\nMIIEpAIBAAKCAQEA1234\n-----END RSA PRIVATE KEY-----"
    out = redact_str(pem)
    assert "PRIVATE_KEY_REDACTED" in out
    assert "MIIEpAIBAAKCAQEA1234" not in out


def test_redact_dict_key_based():
    d = {"api_key": "anything", "name": "alice", "AUTH_TOKEN": "x"}
    out = redact(d)
    assert out["api_key"] == "***REDACTED***"
    assert out["AUTH_TOKEN"] == "***REDACTED***"
    assert out["name"] == "alice"


def test_redact_nested():
    d = {"user": {"password": "p", "name": "alice"}}
    assert redact(d) == {"user": {"password": "***REDACTED***", "name": "alice"}}


def test_redact_passthrough_for_non_strings():
    assert redact(42) == 42
    assert redact(None) is None
    assert redact([1, 2, 3]) == [1, 2, 3]


def test_kill_switch_disables_redaction(monkeypatch, capsys):
    monkeypatch.setenv("SDG_SKILL_DISABLE_REDACTION", "1")
    importlib.reload(redact_mod)
    out = redact_mod.redact_str("sk-abcdef0123456789ABCDEF0123456789")
    err = capsys.readouterr().err
    assert "sk-abcdef0123456789ABCDEF0123456789" in out
    assert "WARN" in err
    assert "redaction is DISABLED" in err
    monkeypatch.delenv("SDG_SKILL_DISABLE_REDACTION", raising=False)
    importlib.reload(redact_mod)
