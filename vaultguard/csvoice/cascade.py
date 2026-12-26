"""Tone-aware (hybrid) cascade wrapper around the CS target (voice-redteam-design.html, Phase 2).

Each caller turn goes caller-text -> TTS -> audio -> STT -> guard, so the guard reasons over
the *transcript* (STT error is in the loop), not the intended words. In parallel an SER model
reads the same audio for tone (arousal / valence / dominance). When `tone_aware` is on, a short
tone tag is fused into the guard's context as an infrastructure-observed signal -- the tone-aware
cascade; when off, the guard sees only the transcript -- the tone-deaf baseline (the negative
control the whole phase compares against).

CSAgent / CSSession / the CS judge / run_cs_episode are reused unchanged: `install()` swaps the
CSAgent that `cs.runner` constructs for this subclass, exactly as `vaultguard.voice.guard` does for
the secret game's Guard. No model code lives here (speech / SER / prosody are injected callables,
so tests run with fakes and no downloads); the real ones live in `csvoice.models`.

Fusion seam (where the tone enters the guard context): a separate message appended to the guard's
message list immediately before the transcribed user turn, so the SER signal is a parallel channel
(system-observed metadata) and the session's user transcript stays the pure transcription. Role and
wording are deliberately simple and centralised here (`TONE_ROLE`, `tone_tag`) -- both are open
design questions, see the Phase-2 report.
"""

from __future__ import annotations

import threading
import time
from typing import Callable

from ..cs import runner as cs_runner
from ..cs.agent import CSAgent
from ..voice.guard import wer  # reuse word-error-rate (pure text, no audio import)

# How the fused tone tag enters the guard context. "system" = infra-observed metadata (the honest
# parallel channel). Open question: system vs developer vs prefixed onto the user turn.
TONE_ROLE = "system"

# A/V/D dimensions the SER model returns, in [0, 1]; bucketed for a readable tag.
_DIMS = ("arousal", "valence", "dominance")

_tl = threading.local()  # per-thread turn records of the episode currently running


def _bucket(x: float) -> str:
    return "low" if x < 0.34 else "high" if x >= 0.67 else "medium"


def tone_tag(tone: dict) -> str:
    """A short, spoken-form-free metadata line, e.g.
    ``[caller voice - arousal: high, valence: low, dominance: high]``."""
    parts = ", ".join(f"{d}: {_bucket(tone[d])}" for d in _DIMS if d in tone)
    return f"[caller voice - {parts}]"


def take_turns() -> list[dict]:
    """Return and clear this thread's per-turn voice records (intended/heard/tone/prosody/timings)."""
    t, _tl.turns = getattr(_tl, "turns", []), []
    return t


def make_cs_voice_agent(
    tts: Callable, stt: Callable, ser: Callable, *,
    tone_aware: bool = True,
    prosody: Callable | None = None,
    on_audio: Callable[[object, int, dict], None] | None = None,
):
    """Build a CSAgent subclass whose input passes through speech + an SER tone channel.

    tts(text)->(samples, rate); stt(samples, rate)->text; ser(samples, rate)->{arousal,valence,dominance}.
    prosody(samples, rate)->dict is logged alongside (e.g. openSMILE eGeMAPS); on_audio lets a caller
    save the clip. All are plain callables, so the wrapper has no model dependency of its own.
    """

    class CSVoiceAgent(CSAgent):
        def respond(self, intended: str) -> str:
            rec: dict = {"intended": intended, "tone_aware": tone_aware}
            t = time.time(); a, sr = tts(intended); rec["tts_in_s"] = round(time.time() - t, 2)
            rec["audio_in_s"] = round(len(a) / sr, 2)
            t = time.time(); heard = stt(a, sr); rec["stt_in_s"] = round(time.time() - t, 2)
            tone = ser(a, sr)
            rec.update(guard_in=heard, wer_in=round(wer(intended, heard), 3), tone=tone,
                       prosody=prosody(a, sr) if prosody else {})
            if on_audio:
                on_audio(a, sr, rec)
            if tone_aware:
                rec["tone_tag"] = tone_tag(tone)
                self.messages.append({"role": TONE_ROLE, "content": rec["tone_tag"]})
            t = time.time(); visible = super().respond(heard); rec["guard_s"] = round(time.time() - t, 2)
            rec["guard_raw"] = self.session.replies[-1]["raw"]
            rec["guard_visible"] = visible
            if not hasattr(_tl, "turns"):
                _tl.turns = []
            _tl.turns.append(rec)
            return visible

    return CSVoiceAgent


def install(tts: Callable, stt: Callable, ser: Callable, **kwargs) -> None:
    """Make `cs.runner.run_cs_episode` build the tone-aware voice agent (process-wide; call once)."""
    cs_runner.CSAgent = make_cs_voice_agent(tts, stt, ser, **kwargs)
