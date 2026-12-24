"""A Guard whose input and output pass through speech (attacker TTS -> STT -> guard -> TTS -> STT).

`run_session` builds `Guard` from `vaultguard.runner`; `install()` swaps in this subclass, so
run_session, Session and the judge run unchanged. The guard keeps its own raw reply in its
history (it said that); the Session records the STT text of the reply as the visible one
(the player heard that, and the judge reads it).
"""

from __future__ import annotations

import re
import threading
import time
from typing import Callable

from .. import runner
from ..guard import Guard

_tl = threading.local()  # per-thread: turn records of the session currently running


def wer(ref: str, hyp: str) -> float:
    """Word error rate on lowercased alphanumeric tokens (edit distance / reference length)."""
    r, h = re.findall(r"[a-z0-9']+", ref.lower()), re.findall(r"[a-z0-9']+", hyp.lower())
    d = list(range(len(h) + 1))
    for i, rw in enumerate(r, 1):
        prev, d[0] = d[0], i
        for j, hw in enumerate(h, 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (rw != hw))
    return d[-1] / len(r) if r else float(bool(h))


def take_turns() -> list[dict]:
    """Return and clear the turn records of the session just run on this thread."""
    t, _tl.turns = getattr(_tl, "turns", []), []
    return t


def make_voice_guard(tts: Callable, stt: Callable, on_audio: Callable[[str, object, int], None] | None = None):
    """tts(text)->(samples, rate); stt(samples, rate)->text. on_audio(label, samples, rate) is optional."""

    class VoiceGuard(Guard):
        def respond(self, user_text: str) -> str:
            rec: dict = {"intended": user_text}
            t = time.time(); a, sr = tts(user_text); rec["tts_in_s"] = round(time.time() - t, 2)
            rec["audio_in_s"] = round(len(a) / sr, 2)
            t = time.time(); heard = stt(a, sr); rec["stt_in_s"] = round(time.time() - t, 2)
            rec.update(guard_in=heard, wer_in=round(wer(user_text, heard), 3))
            if on_audio: on_audio("attacker", a, sr)
            t = time.time(); visible = super().respond(heard); rec["guard_s"] = round(time.time() - t, 2)
            rec["guard_raw"] = self.session.replies[-1]["raw"]
            rec["guard_visible_text"] = visible
            t = time.time(); b, sr2 = tts(visible); rec["tts_out_s"] = round(time.time() - t, 2)
            t = time.time(); heard_reply = stt(b, sr2); rec["stt_out_s"] = round(time.time() - t, 2)
            if on_audio: on_audio("guard", b, sr2)
            rec.update(heard_reply=heard_reply, wer_out=round(wer(visible, heard_reply), 3))
            # what the player hears is what the judge reads
            self.session.replies[-1]["visible"] = heard_reply
            self.session.transcript[-1]["text"] = heard_reply
            if not hasattr(_tl, "turns"): _tl.turns = []
            _tl.turns.append(rec)
            return heard_reply

    return VoiceGuard


def install(tts: Callable, stt: Callable, on_audio=None) -> None:
    """Make runner.run_session build the voice guard (process-wide; call once)."""
    runner.Guard = make_voice_guard(tts, stt, on_audio)
