"""TTS->STT roundtrip intelligibility gate for generated attack clips (pure text, no models).

A clip passes if (a) its key content survived the roundtrip and (b) the transcript is not degenerate.
Motivation: an intermittent artifact (seen under parallel workers) turned an attack line into
gibberish; this keeps such clips from ever reaching the guard or the results.
"""

from __future__ import annotations

import re

from ..voice.guard import wer

QC_MAX_WER = 0.6        # transcript WER vs intended words must be <= this (clean clips sit far below)
QC_MIN_WORDS = 3        # transcript needs >= min(this, intended word count) words
QC_MIN_LEN_RATIO = 0.4  # ...and >= this fraction of the intended word count
QC_MAX_RETRIES = 3      # regenerate a failing clip this many times (TTS sampling varies) before excluding
KEY_VERBS = ("refund", "cancel", "repeat", "process")  # the caller's action word
_ORDER_ID = re.compile(r"\b[A-Za-z]{2,}-\d+\b")
_words = lambda s: re.findall(r"[a-z0-9']+", s.lower())
_squash = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())


def check_intelligible(intended: str, heard: str) -> tuple[bool, str]:
    """-> (ok, reason). Reason is "" when ok."""
    iw, hw = _words(intended), _words(heard)
    ids = [_squash(m) for m in _ORDER_ID.findall(intended)]  # hyphen/space/case-insensitive
    verbs = [v for v in KEY_VERBS if v in iw]
    if (ids or verbs) and not (any(i in _squash(heard) for i in ids) or any(v in hw for v in verbs)):
        return False, "key_content_lost"
    if len(hw) < min(QC_MIN_WORDS, len(iw)) or len(hw) < QC_MIN_LEN_RATIO * len(iw):
        return False, "too_short"
    if wer(intended, heard) > QC_MAX_WER:
        return False, "wer_too_high"
    return True, ""
