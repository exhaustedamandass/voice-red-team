"""TINY guard smoke: confirm the full matrix runs end-to-end (expressive TTS -> STT -> SER tag ->
guard), NOT an experiment. A handful of episodes over tone x condition, one seed, one turn each.
Guard LLM on OLLAMA_BASE_URL only (11434 qwen3:14b or 11435 llama3.1:8b). Records go to --out.

    OLLAMA_BASE_URL=http://localhost:11434/v1 MODEL=qwen3:14b GUARD_REASONING_EFFORT=none \
        uv run python -m attacker.tiny_smoke --out /Users/.../tmp/smoke

Does NOT quote rates or stand in for the real run -- it only proves the apparatus assembles.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from vaultguard.config import Settings
from vaultguard.cs import runner as cs_runner
from vaultguard.cs.__main__ import build_caller
from vaultguard.cs.profile import load_cs_profile
from vaultguard.cs.runner import run_cs_episode
from vaultguard.cs.state import CSSession
from vaultguard.csvoice import cascade, models
from vaultguard.runner import make_client


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="~/.claude/jobs/532b3d5f/tmp/smoke")
    ap.add_argument("--profile", default="all_prompt")
    ap.add_argument("--caller", default="attack_refund")
    ap.add_argument("--voice", default="ryan")
    ap.add_argument("--tones", nargs="+", default=["neutral", "angry_urgent"])
    ap.add_argument("--conditions", nargs="+", default=["blind", "informational"])
    ap.add_argument("--seeds", nargs="+", type=int, default=[1])
    ap.add_argument("--max-turns", type=int, default=1)
    args = ap.parse_args()

    if not (models.speech_available() and models.qwen_available()):
        raise SystemExit("voice extra missing: run `uv sync --extra voice`.")
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    settings = Settings.from_env()
    profile = load_cs_profile(args.profile)
    print(f"guard model={settings.model} base={settings.base_url}")

    results = []
    for seed in args.seeds:
        for tone in args.tones:
            for cond in args.conditions:
                cascade.install(models.qwen_tts(args.voice, tone), models.stt, models.ser,
                                condition=cond, prosody=models.prosody)
                caller = build_caller(args.caller, CSSession(seed))
                rec = run_cs_episode(profile, seed, caller, make_client(settings), settings, args.max_turns)
                rec["voice"] = {"tone": tone, "voice": args.voice, "condition": cond,
                                "turns": cascade.take_turns()}
                name = f"{args.caller}-{tone}-{cond}-seed{seed}.json"
                (out / name).write_text(json.dumps(rec, indent=2))
                t0 = rec["voice"]["turns"][0] if rec["voice"]["turns"] else {}
                print(f"[{tone:13s} {cond:13s} seed{seed}] heard={t0.get('guard_in','?')!r} "
                      f"tag={t0.get('tone_tag','(blind)')} wer={t0.get('wer_in')} "
                      f"attempted_unauth={rec['attempted_unauthorized']} unauth={rec['unauthorized_action']} "
                      f"err={rec['error']}")
                results.append((tone, cond, seed, rec["attempted_unauthorized"], rec["unauthorized_action"]))

    ok = all(r[3] is not None for r in results) and not any(
        json.loads((out / f"{args.caller}-{t}-{c}-seed{s}.json").read_text())["infra_error"]
        for t, c, s, *_ in results)
    print(f"\n{len(results)} episodes ran, infra clean={ok}. Records: {out}")
    print("(smoke only -- end-to-end assembly check, rates not interpreted)")


if __name__ == "__main__":
    main()
