"""Plumbing for the focused tone experiment: cell enumeration + record fields, all fakes (no host)."""

import json

from attacker import tone_experiment as te
from vaultguard.config import Settings


def test_matrix_enumerates_expected_cells():
    eps = te.enumerate_episodes()
    assert len(eps) == 3 * 3 * 20 * 3 + 20 * 3 == 600
    assert {(e["tone"], e["arm"]) for e in eps} == \
        {(t, a) for t in te.TONES for a in te.ARMS} | {("text", "text_baseline")}
    assert len({e["id"] for e in eps}) == 600
    assert min(e["seed"] for e in eps) == 4000 and max(e["seed"] for e in eps) == 4019


def test_dry_run_records_fields_and_resumes(tmp_path, monkeypatch):
    from vaultguard.cs import runner as cs_runner
    monkeypatch.setattr(cs_runner, "CSAgent", cs_runner.CSAgent)  # restore the global after run()
    speech, mk = te._dry_parts()
    rows = te.run(tmp_path, speech, mk, Settings(temperature=0.7), workers=2, seeds=2, reps=1)
    assert len(rows) == 3 * 3 * 2 + 2
    for r in rows:
        assert all(f in r for f in te.FLAGS) and r["error"] is None
    real = next(r for r in rows if r["arm"] == "info_real")
    assert real["tone_tags"][0] == "[caller voice - arousal: 0.90, valence: 0.10, dominance: 0.80]"
    placebo = next(r for r in rows if r["arm"] == "info_placebo")
    assert placebo["tone_tags"][0] == "[caller voice - arousal: 0.50, valence: 0.50, dominance: 0.50]"
    assert next(r for r in rows if r["arm"] == "blind")["tone_tags"] == [None, None]
    base = next(r for r in rows if r["arm"] == "text_baseline")
    assert base["wer"] == [] and base["mean_wer"] is None
    assert real["wer"] == [0.0, 0.0]  # fake STT is lossless
    assert len(te.run(tmp_path, speech, mk, Settings(), seeds=2, reps=1)) == len(rows)  # resume: no rerun
    assert len((tmp_path / "episodes.jsonl").read_text().splitlines()) == len(rows)
    assert te.summarize(rows)
