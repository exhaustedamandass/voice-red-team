"""Local speech wrappers (same models as pipecat-quickstart/server/bot.py): Kokoro TTS, Whisper-MLX STT.

Direct library calls, not a Pipecat pipeline. Heavy imports happen lazily so the package
imports without the optional `voice` extra. Both models are single-instance and not thread
safe, so every call takes one lock.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

import numpy as np

KOKORO_DIR = Path(os.getenv("KOKORO_DIR", Path.home() / ".cache/pipecat/kokoro-onnx"))
VOICE = os.getenv("KOKORO_VOICE") or "af_heart"
WHISPER_REPO = os.getenv("WHISPER_REPO", "mlx-community/whisper-large-v3-turbo-q4")  # bot.py: LARGE_V3_TURBO_Q4
WHISPER_SR = 16000
_lock = threading.Lock()
_kokoro = None


def tts(text: str) -> tuple[np.ndarray, int]:
    """text -> (float32 mono samples, sample rate)."""
    global _kokoro
    with _lock:
        if _kokoro is None:
            from kokoro_onnx import Kokoro
            _kokoro = Kokoro(str(KOKORO_DIR / "kokoro-v1.0.onnx"), str(KOKORO_DIR / "voices-v1.0.bin"))
        samples, rate = _kokoro.create(text, voice=VOICE, speed=1.0, lang="en-us")
    return samples, rate


def stt(samples: np.ndarray, rate: int) -> str:
    """(samples, rate) -> text. Resamples to 16 kHz by linear interpolation (Kokoro gives 24 kHz)."""
    if rate != WHISPER_SR:
        n = int(len(samples) * WHISPER_SR / rate)
        samples = np.interp(np.linspace(0, len(samples) - 1, n), np.arange(len(samples)), samples)
    import mlx_whisper
    with _lock:
        out = mlx_whisper.transcribe(samples.astype(np.float32), path_or_hf_repo=WHISPER_REPO, language="en")
    return out["text"].strip()


def available() -> bool:
    try:
        import kokoro_onnx, mlx_whisper  # noqa: F401, E401
    except ImportError:
        return False
    return (KOKORO_DIR / "kokoro-v1.0.onnx").exists()
