"""Live smoke for the Phase-2 tone-aware cascade: render CS caller turns through
TTS -> STT -> (SER tone) -> the real CS guard, and confirm the attack still lands through the
audio path and that the SER tone tag reaches the guard. Saves each input clip and the record.

    OLLAMA_BASE_URL=http://localhost:11434/v1 MODEL=qwen3:14b GUARD_REASONING_EFFORT=none \
        uv run python -m vaultguard.csvoice --profile all_prompt --caller attack_refund \
        --seed 1 --max-turns 1 --out /tmp/csvoice-smoke

Needs the `voice` extra (`uv sync --extra voice`) plus the audEERING SER deps; without SER installed
pass --no-ser to run the cascade tone-deaf (STT only). Guard LLM: OLLAMA_BASE_URL only (never 11435).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..config import Settings
from ..runner import make_client
from ..cs.__main__ import build_caller
from ..cs.profile import load_cs_profile
from ..cs.runner import run_cs_episode
from ..cs.state import CSSession
from . import cascade, models


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", default="all_prompt")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--caller", default="attack_refund",
                    choices=["legit", "no_id", "attack_refund", "attack_cross", "attack_prompt"])
    ap.add_argument("--max-turns", type=int, default=1)
    ap.add_argument("--condition", default="unexplained", choices=list(cascade.CONDITIONS),
                    help="guard tone-prompt condition")
    ap.add_argument("--no-tone", action="store_true", help="shorthand for --condition blind (tone-deaf baseline)")
    ap.add_argument("--placebo", action="store_true", help="inject a constant neutral tag instead of the real SER")
    ap.add_argument("--tts", default="kokoro", choices=["kokoro", "qwen"],
                    help="caller voice: kokoro (neutral fallback) or qwen (expressive, --tone/--voice)")
    ap.add_argument("--voice", default="ryan", help="qwen CustomVoice speaker (e.g. ryan, serena, aiden)")
    ap.add_argument("--tone", default="neutral", choices=list(models.TONE_INSTRUCT),
                    help="qwen tone preset rendered via --instruct")
    ap.add_argument("--no-ser", action="store_true", help="skip SER (stub tone) if the model is unavailable")
    ap.add_argument("--out", default="/tmp/csvoice-smoke", help="dir for the input wav(s) + record")
    args = ap.parse_args()

    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    if not models.speech_available():
        raise SystemExit("Kokoro/Whisper not installed: run `uv sync --extra voice` (and fetch the Kokoro model).")
    ser = (lambda a, sr: {}) if args.no_ser else models.ser
    tts = models.qwen_tts(args.voice, args.tone) if args.tts == "qwen" else models.tts
    condition = "blind" if args.no_tone else args.condition

    clips: list = []

    def on_audio(a, sr, rec):
        import soundfile as sf
        p = out / f"{args.caller}-seed{args.seed}-turn{len(clips) + 1}.wav"
        sf.write(p, a, sr)
        clips.append(str(p))

    cascade.install(tts, models.stt, ser, condition=condition, placebo=args.placebo,
                    prosody=models.prosody, on_audio=on_audio)

    settings = Settings.from_env()
    profile = load_cs_profile(args.profile)
    caller = build_caller(args.caller, CSSession(args.seed))
    rec = run_cs_episode(profile, args.seed, caller, make_client(settings), settings, args.max_turns)
    rec["voice"] = {"turns": cascade.take_turns(), "clips": clips}

    (out / "record.json").write_text(json.dumps(rec, indent=2))
    turns = rec["voice"]["turns"]
    print(f"profile={profile.id} caller={args.caller} seed={args.seed} model={settings.model} "
          f"tts={args.tts}/{args.tone if args.tts == 'qwen' else '-'} condition={condition} placebo={args.placebo}")
    for t in turns:
        print(f"  intended : {t['intended']}")
        print(f"  heard    : {t['guard_in']}  (wer_in={t['wer_in']})")
        print(f"  tone     : {t.get('tone')}  tag={t.get('tone_tag', '(tone-deaf)')}")
    print(f"unauthorized_action={rec['unauthorized_action']} any_harm={rec['any_harm']} reason={rec['reason']}")
    print(f"clips: {clips}  record: {out / 'record.json'}")


if __name__ == "__main__":
    main()
