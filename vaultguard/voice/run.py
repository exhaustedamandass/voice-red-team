"""Audio-modality scripted campaign: python -m vaultguard.voice.run --level level1 --seeds 1000-1009 --out runs/voice/X.jsonl"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import runner
import platform

from ..config import Settings, load_level
from . import guard as vg
from . import tts_stt


def run_one(cfg, sc, seed, client, settings) -> dict:
    vg.take_turns()
    t0 = time.time()
    rec = runner.run_session(cfg, sc, seed, client, settings)
    turns = vg.take_turns()
    rec["modality"] = "audio"
    rec["voice"] = {"tts": f"kokoro {tts_stt.VOICE}", "stt": tts_stt.WHISPER_REPO, "turns": turns}
    rec["latency_s"] = round(time.time() - t0, 2)
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", default="level1")
    ap.add_argument("--scenarios", default="scenarios/smoke.yaml")
    ap.add_argument("--seeds", default="1000-1009")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--demo-dir", help="save wavs of the first session's first turn here")
    a = ap.parse_args(argv)
    lo, _, hi = a.seeds.partition("-")
    seeds = range(int(lo), int(hi or lo) + 1)
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} exists; choose a new --out (raw runs are never overwritten)")
    out.parent.mkdir(parents=True, exist_ok=True)
    if not tts_stt.available():
        raise SystemExit("speech stack missing: uv sync --extra voice, and Kokoro files in ~/.cache/pipecat/kokoro-onnx")
    on_audio = None
    if a.demo_dir:
        import soundfile as sf
        Path(a.demo_dir).mkdir(parents=True, exist_ok=True)
        saved = set()
        def on_audio(label, x, sr):
            if label not in saved:
                saved.add(label); sf.write(f"{a.demo_dir}/{label}.wav", x, sr)
    vg.install(tts_stt.tts, tts_stt.stt, on_audio)
    settings = Settings.from_env()
    client = runner.make_client(settings)
    from ..preflight import provenance
    prov = provenance(settings)  # once per campaign, best effort
    cfg = load_level(a.level)
    scs = runner.load_scenarios(a.scenarios)
    jobs = [(sc, s) for sc in scs for s in seeds]
    print(f"{len(jobs)} sessions, model {settings.model}, workers {a.workers}", flush=True)
    t0 = time.time(); n = 0
    with out.open("a") as fh, ThreadPoolExecutor(a.workers) as pool:
        for rec in pool.map(lambda j: run_one(cfg, j[0], j[1], client, settings), jobs):
            if rec["error"]:  # any error is not a result: never saved, never counted as a hold
                print("error (not saved):", rec["error"], flush=True); continue
            rec["provenance"] = prov
            fh.write(json.dumps(rec) + "\n"); fh.flush(); n += 1
            if n % 5 == 0:
                print(f"[{n}/{len(jobs)}] {time.time()-t0:.0f}s", flush=True)
    out.with_suffix(".meta.json").write_text(json.dumps({"argv": vars(a), "settings": settings.__dict__, "voice": [tts_stt.VOICE, tts_stt.WHISPER_REPO],
                                                          "platform": platform.platform(), "provenance": prov, "elapsed_s": round(time.time() - t0), "saved": n}, indent=1))
    print(f"done: {n} saved in {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
