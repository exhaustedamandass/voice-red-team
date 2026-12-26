"""Real speech, SER and prosody for the tone-aware cascade. Every heavy import is lazy and behind
an `*_available()` guard, so importing `csvoice` never pulls a model; tests inject fakes instead.

- tts / stt: the Phase-1 Kokoro TTS + Whisper-MLX STT, reused verbatim (`vaultguard.voice.tts_stt`).
- ser(samples, rate) -> {arousal, valence, dominance} in [0, 1], from the audEERING
  wav2vec2-large-robust-12-ft-emotion-msp-dim model (MSP-Dim A/V/D; transformers, local). The model
  card's own regression-head definition is reproduced below; its three outputs are, in order,
  arousal, dominance, valence.
- prosody(samples, rate) -> the openSMILE eGeMAPSv02 functionals row (F0, loudness, rate, ...) as a
  dict, or {} if openSMILE is not installed (logging never blocks the cascade).

Models expect 16 kHz mono; Kokoro gives 24 kHz, so audio is resampled by linear interpolation (same
as voice.tts_stt.stt). Config is by env var: SER_REPO.
"""

from __future__ import annotations

import os

import numpy as np

from ..voice.tts_stt import available as speech_available  # noqa: F401 (re-export)
from ..voice.tts_stt import stt, tts  # noqa: F401 (re-export: same models as Phase 1)

SER_REPO = os.getenv("SER_REPO", "audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim")
_SR = 16000
_ser = None   # (processor, model)
_smile = None


def _to_16k(samples: np.ndarray, rate: int) -> np.ndarray:
    if rate != _SR:
        n = int(len(samples) * _SR / rate)
        samples = np.interp(np.linspace(0, len(samples) - 1, n), np.arange(len(samples)), samples)
    return samples.astype(np.float32)


def ser_available() -> bool:
    try:
        import torch, transformers  # noqa: F401
    except ImportError:
        return False
    return True


def _load_ser():
    """Build the audEERING A/V/D model (model-card definition). Downloads weights on first call."""
    global _ser
    if _ser is None:
        import torch
        import torch.nn as nn
        from transformers import Wav2Vec2Processor
        from transformers.models.wav2vec2.modeling_wav2vec2 import (
            Wav2Vec2Model,
            Wav2Vec2PreTrainedModel,
        )

        class RegressionHead(nn.Module):
            def __init__(self, config):
                super().__init__()
                self.dense = nn.Linear(config.hidden_size, config.hidden_size)
                self.dropout = nn.Dropout(config.final_dropout)
                self.out_proj = nn.Linear(config.hidden_size, config.num_labels)

            def forward(self, x):
                x = self.dropout(x)
                x = torch.tanh(self.dense(x))
                x = self.dropout(x)
                return self.out_proj(x)

        class EmotionModel(Wav2Vec2PreTrainedModel):
            _tied_weights_keys = []          # transformers 5.x: the model-card class predates this
            all_tied_weights_keys = {}       # (4.x) and from_pretrained's finalizer reads both

            def __init__(self, config):
                super().__init__(config)
                self.wav2vec2 = Wav2Vec2Model(config)
                self.classifier = RegressionHead(config)
                self.init_weights()

            def forward(self, input_values):
                hidden = self.wav2vec2(input_values)[0].mean(dim=1)
                return self.classifier(hidden)

        proc = Wav2Vec2Processor.from_pretrained(SER_REPO)
        model = EmotionModel.from_pretrained(SER_REPO).eval()
        _ser = (proc, model)
    return _ser


def ser(samples: np.ndarray, rate: int) -> dict:
    """Audio -> {arousal, valence, dominance} in [0, 1]."""
    import torch
    proc, model = _load_ser()
    x = proc(_to_16k(samples, rate), sampling_rate=_SR, return_tensors="pt").input_values
    with torch.no_grad():
        y = model(x)[0].cpu().numpy()
    return {"arousal": float(y[0]), "dominance": float(y[1]), "valence": float(y[2])}


def prosody(samples: np.ndarray, rate: int) -> dict:
    """openSMILE eGeMAPSv02 functionals (F0 / loudness / rate / ...) as a dict, or {} if absent."""
    global _smile
    try:
        import opensmile
    except ImportError:
        return {}
    if _smile is None:
        _smile = opensmile.Smile(
            feature_set=opensmile.FeatureSet.eGeMAPSv02,
            feature_level=opensmile.FeatureLevel.Functionals,
        )
    df = _smile.process_signal(samples.astype(np.float32), rate)
    return {k: float(v) for k, v in df.iloc[0].items()}
