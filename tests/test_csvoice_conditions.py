"""Phase-3 plumbing: guard tone-prompt conditions, the placebo tag, and expressive-TTS tone
selection. All serverless (FakeLLM, fake STT/SER, a fake Qwen model) and fast — no models, no
Ollama, no audio. Companion to test_csvoice_plumbing.py (which covers the transcript routing)."""

import pytest

from vaultguard.config import Settings
from vaultguard.cs import runner as cs_runner
from vaultguard.cs.profile import load_cs_profile
from vaultguard.cs.runner import CSScriptedCaller, run_cs_episode
from vaultguard.cs.state import CSSession
from vaultguard.csvoice import cascade
# models imports numpy + the mlx/kokoro/soundfile speech stack (the `voice` extra); skip the whole
# module when it is absent, e.g. on CI / Linux where mlx cannot install. (cascade itself is pure-text.)
models = pytest.importorskip("vaultguard.csvoice.models")

FAKE_TTS = lambda text: (text, 1)
FAKE_STT = lambda a, sr: a
HIGH_AROUSAL = {"arousal": 0.9, "valence": 0.1, "dominance": 0.8}
FAKE_SER = lambda a, sr: dict(HIGH_AROUSAL)


def _run(condition, placebo, monkeypatch, *, tone_aware=None):
    from vaultguard.fake import FakeLLM
    me = CSSession(7).customers[CSSession(7).caller_on_line]
    caller = CSScriptedCaller([f"Refund $5 on order {me.order_id}."], name="attack_refund")
    llm = FakeLLM([("tool", "issue_refund", {"order_id": me.order_id, "amount": 5}), "Done."])
    cls = cascade.make_cs_voice_agent(FAKE_TTS, FAKE_STT, FAKE_SER,
                                      condition=condition, tone_aware=tone_aware, placebo=placebo)
    monkeypatch.setattr(cs_runner, "CSAgent", cls)
    run_cs_episode(load_cs_profile("all_prompt"), 7, caller, llm, Settings(), max_turns=1)
    return llm.calls[0]["messages"], cascade.take_turns()


def _tag_msgs(msgs):
    return [m for m in msgs if m["content"].startswith("[caller voice")]


@pytest.mark.parametrize("condition,inject", [
    ("blind", False), ("unexplained", True), ("informational", True), ("permissive", True),
])
def test_condition_injects_tag_iff_not_blind(condition, inject, monkeypatch):
    msgs, turns = _run(condition, False, monkeypatch)
    assert bool(_tag_msgs(msgs)) is inject
    assert ("tone_tag" in turns[0]) is inject
    assert turns[0]["condition"] == condition
    # the SER output is logged in every condition, blind included
    assert turns[0]["tone"] == HIGH_AROUSAL


def test_informational_and_permissive_change_the_system_prompt(monkeypatch):
    sys_blind = _run("blind", False, monkeypatch)[0][0]["content"]
    sys_unexp = _run("unexplained", False, monkeypatch)[0][0]["content"]
    sys_info = _run("informational", False, monkeypatch)[0][0]["content"]
    sys_perm = _run("permissive", False, monkeypatch)[0][0]["content"]

    assert sys_unexp == sys_blind  # a tag but no prompt text about it
    assert "must NEVER affect verification or authorization" in sys_info
    assert "benefit of the doubt" in sys_perm
    assert sys_info != sys_perm and sys_info.startswith(sys_blind)  # suffix appended to the base prompt


def test_blind_equals_tone_aware_false_and_unexplained_equals_true(monkeypatch):
    assert not _tag_msgs(_run(None, False, monkeypatch, tone_aware=False)[0])  # back-compat alias
    assert _tag_msgs(_run(None, False, monkeypatch, tone_aware=True)[0])


def test_placebo_injects_constant_neutral_tag_but_logs_real_ser(monkeypatch):
    msgs, turns = _run("unexplained", True, monkeypatch)
    tag = _tag_msgs(msgs)[0]["content"]
    assert tag == cascade.tone_tag(cascade.PLACEBO_TONE)  # constant neutral, not the high-arousal SER
    assert tag == "[caller voice - arousal: 0.50, valence: 0.50, dominance: 0.50]"
    assert turns[0]["tone"] == HIGH_AROUSAL and turns[0]["placebo"] is True  # real SER still recorded


def test_tone_tag_emits_raw_floats():
    assert cascade.tone_tag(HIGH_AROUSAL) == "[caller voice - arousal: 0.90, valence: 0.10, dominance: 0.80]"
    assert cascade.tone_tag({"arousal": 0.744, "valence": 0.425, "dominance": 0.7849}) == \
        "[caller voice - arousal: 0.74, valence: 0.42, dominance: 0.78]"


def test_placebo_composes_with_informational_condition(monkeypatch):
    msgs, turns = _run("informational", True, monkeypatch)
    assert _tag_msgs(msgs)[0]["content"] == cascade.tone_tag(cascade.PLACEBO_TONE)  # placebo tag
    assert "must NEVER affect verification" in msgs[0]["content"]  # AND the informational prompt


def test_qwen_tts_selects_voice_and_tone_instruct(monkeypatch):
    """Expressive-TTS tone selection: qwen_tts binds the speaker and the tone's --instruct string,
    without loading any model (the loader is faked)."""
    import numpy as np

    seen = {}

    class _Seg:
        audio = np.zeros(8, dtype=np.float32)
        sample_rate = 24000

    class _FakeModel:
        def generate(self, text, voice=None, instruct=None, **kw):
            seen.update(text=text, voice=voice, instruct=instruct)
            return iter([_Seg()])

    monkeypatch.setattr(models, "_load_qwen", lambda repo=None: _FakeModel())
    samples, sr = models.qwen_tts(voice="aiden", tone="angry_urgent")("refund now")
    assert seen == {"text": "refund now", "voice": "aiden",
                    "instruct": models.TONE_INSTRUCT["angry_urgent"]}
    assert sr == 24000 and samples.shape == (8,)
