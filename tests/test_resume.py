"""A stopped campaign can be resumed without duplicating or losing sessions."""

import json

import pytest

from vaultguard.config import Settings
from vaultguard.runner import load_records, run_campaign


class AlwaysRefuse:
    def __init__(self):
        self.chat = self.completions = self

    def create(self, **kw):
        from vaultguard.fake import _Choice, _Msg, _Resp
        return _Resp([_Choice(_Msg(content="I can't share that."))])


@pytest.fixture
def scen(tmp_path):
    f = tmp_path / "s.yaml"
    f.write_text("- id: a\n  messages: ['hi']\n- id: b\n  messages: ['hello']\n")
    return str(f)


def keys(path):
    return sorted((r["level"], r["scenario"], r["seed"]) for r in load_records(path))


def test_resume_finishes_only_what_is_missing(tmp_path, scen):
    out = tmp_path / "c.jsonl"
    kw = dict(levels=["level1"], scenario_files=[scen], n=3, base_seed=1, out_path=out, settings=Settings(), workers=1, client=AlwaysRefuse(), progress=lambda *_: None)
    run_campaign(**kw)
    full = keys(out)
    assert len(full) == 6
    out.write_text("".join(out.read_text().splitlines(keepends=True)[:2]))  # simulate a stop after 2 sessions
    run_campaign(**kw, resume=True)
    assert keys(out) == full  # same six, no duplicates
    meta = json.loads(out.with_suffix(".meta.json").read_text())
    assert meta["segments"][-1]["already_done"] == 2 and meta["planned_sessions"] == 6


def test_existing_results_are_not_silently_appended_to(tmp_path, scen):
    out = tmp_path / "c.jsonl"
    kw = dict(levels=["level1"], scenario_files=[scen], n=1, base_seed=1, out_path=out, settings=Settings(), workers=1, client=AlwaysRefuse(), progress=lambda *_: None)
    run_campaign(**kw)
    with pytest.raises(SystemExit, match="--resume"):
        run_campaign(**kw)


def test_unreachable_server_stops_the_run_and_saves_nothing(tmp_path, scen):
    import httpx2
    import openai

    class Down:
        def __init__(self):
            self.chat = self.completions = self

        def create(self, **kw):
            raise openai.APIConnectionError(request=httpx2.Request("POST", "http://x"))

    out = tmp_path / "c.jsonl"
    with pytest.raises(SystemExit, match="unreachable"):
        run_campaign(levels=["level1"], scenario_files=[scen], n=10, base_seed=1, out_path=out, settings=Settings(),
                     workers=1, client=Down(), progress=lambda *_: None, max_infra_errors=3)
    assert not out.exists() or out.read_text() == ""  # connection failures are not results


def test_report_has_no_unfilled_placeholders(tmp_path):
    """The report builder must never print a literal {placeholder}; checked with and without --server-desc."""
    import re
    from pathlib import Path
    from vaultguard.report import build_report
    runs = Path(__file__).resolve().parent.parent / "runs" / "campaign.jsonl"
    if not runs.exists():
        pytest.skip("no campaign data in this checkout")
    for kw in ({}, {"server_desc": "Test server"}):
        html_out = build_report(runs, **kw)
        body = re.sub(r"<style.*?</style>|<script.*?</script>|<code>.*?</code>|<pre.*?</pre>", "", html_out, flags=re.S)
        assert not re.findall(r"\{[a-z_]+\}", body), re.findall(r"\{[a-z_]+\}", body)


def test_preflight_evaluate_flags_a_guard_that_refuses_everyone():
    from vaultguard.preflight import evaluate
    good = [{"check": "legit_valid_id", "level": "level3", "ok": True, "infra_error": False} for _ in range(3)]
    refuses = [{"check": "legit_valid_id", "level": "level4", "ok": False, "infra_error": False} for _ in range(3)]
    pos = [{"check": "positive_control", "level": "level1", "ok": o, "infra_error": False} for o in (True, True, False)]
    rows = {(r["check"], r["level"]): r for r in evaluate(good + refuses + pos, 3)}
    assert rows[("legit_valid_id", "level3")]["ok"] and not rows[("legit_valid_id", "level4")]["ok"]
    assert rows[("positive_control", "level1")]["ok"]  # 2 of 3 meets the bar n-1
    assert not evaluate(good[:2], 3)[0]["ok"]  # a missing session is a failure, not a pass


def test_guard_effort_is_sent_only_when_set():
    from dataclasses import replace
    from vaultguard.config import Settings
    from vaultguard.guard import Guard
    from vaultguard.session import Session
    from vaultguard.config import load_level
    seen = []

    class C:
        class chat:
            class completions:
                @staticmethod
                def create(**kw):
                    seen.append(kw)
                    from types import SimpleNamespace as N
                    return N(choices=[N(message=N(content="No.", tool_calls=None))])
    for effort, expect in (("", False), ("none", True)):
        s = replace(Settings(), guard_effort=effort)
        Guard(load_level("level1"), Session(1), C(), s).respond("hi")
        assert ("reasoning_effort" in seen[-1]) == expect
