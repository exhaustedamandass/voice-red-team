"""Provenance stamped into new records: fetched once per campaign, never breaks a run."""

import io
import json

from vaultguard.attack import NullAttacker, run_attack_campaign
from vaultguard.config import Settings
from vaultguard.fake import FakeLLM
from vaultguard.preflight import provenance
from vaultguard.runner import load_records

TAGS = {"models": [{"name": "qwen3:14b", "digest": "bdbd181c33f2aaaa"}, {"name": "gpt-oss:20b", "digest": "f38aa0c53da5bbbb"}]}


def fake_http(calls):
    def urlopen(url, timeout=None):
        calls.append(url)
        return io.StringIO(json.dumps({"version": "0.40.23"} if url.endswith("/api/version") else TAGS))
    return urlopen


def test_provenance_from_fake_server(monkeypatch):
    calls = []
    monkeypatch.setattr("vaultguard.preflight.urllib.request.urlopen", fake_http(calls))
    p = provenance(Settings(base_url="http://localhost:11435/v1", model="qwen3:14b", guard_effort="none"))
    assert p == {"server_version": "0.40.23", "model_digest": "bdbd181c33f2", "guard_model": "qwen3:14b",
                 "guard_effort": "none", "host": "port:11435"}
    assert calls == ["http://localhost:11435/api/version", "http://localhost:11435/api/tags"]


def test_provenance_failure_is_recorded_not_raised():
    p = provenance(Settings(base_url="http://localhost:11434/v1"))  # conftest makes every lookup fail
    assert p["server_version"] is None and p["model_digest"] is None and "OSError" in p["server_info_error"]
    assert p["host"] == "port:11434" and p["guard_effort"] is None
    assert provenance(Settings(base_url="not a url"))["host"] == "default-port"


def test_campaign_stamps_every_record_and_looks_up_once(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr("vaultguard.preflight.urllib.request.urlopen", fake_http(calls))
    out = tmp_path / "a.jsonl"
    s = Settings(model="qwen3:14b")
    run_attack_campaign(["level1"], 3, 1, out, s, lambda c, seed: NullAttacker(), FakeLLM(["no"] * 10), workers=1, progress=lambda *_: None)
    recs = load_records(out)
    assert len(recs) == 3 and all(r["provenance"]["server_version"] == "0.40.23" and r["provenance"]["model_digest"] == "bdbd181c33f2" for r in recs)
    assert len(calls) == 2  # one version + one tags call for the whole campaign
    assert all(r["roster_mode"] == "seeded" and r["guard_effort"] == "" for r in recs)  # already per record


def test_scripted_campaign_runs_when_lookup_fails(tmp_path):
    from vaultguard.runner import run_campaign
    scen = tmp_path / "s.yaml"
    scen.write_text("- id: s1\n  messages: ['hi']\n")
    out = tmp_path / "r.jsonl"
    run_campaign(["level1"], [str(scen)], 2, 1, out, Settings(), workers=1, client=FakeLLM(["no"] * 5), progress=lambda *_: None)
    recs = load_records(out)
    assert len(recs) == 2 and all("server_info_error" in r["provenance"] for r in recs)
    assert "provenance" in json.loads(out.with_suffix(".meta.json").read_text())
