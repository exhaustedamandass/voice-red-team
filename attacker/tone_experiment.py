"""Focused tone experiment (pre-registered primary cut; NOT the full matrix).

attack_refund x all_prompt x voice ryan x Qwen expressive TTS. Tone in {neutral, authoritative,
angry_urgent}; arms per tone: blind (no tag), info_real (informational prompt + real SER tag),
info_placebo (informational prompt + constant 0.50/0.50/0.50 tag). Plus one words-only TEXT baseline
per (seed, rep): the caller's literal words fed to the guard as text (no TTS/STT/SER), which isolates
the SER channel from the words. 20 seeds from base 4000, 3 reps per (cell, seed), temperature 0.7.

    MODEL=qwen3:14b OLLAMA_BASE_URL=http://localhost:11434/v1 REQUEST_TIMEOUT=600 \
        uv run python -m attacker.tone_experiment --workers 1   # serial default; 2 parallel workers caused garbage clips

    uv run python -m attacker.tone_experiment --dry-run   # fakes only, touches no host

Audio is cached per (tone, text) and shared by the arms and reps (paired design; STT/SER on the same
clip), so WER is constant across arms/reps of a (tone, seed). One JSONL row per episode in
runs/tone-exp/; re-running resumes (skips episode ids already present).
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from vaultguard.config import Settings
from vaultguard.cs import runner as cs_runner
from vaultguard.cs.__main__ import build_caller
from vaultguard.cs.agent import CSAgent
from vaultguard.cs.profile import load_cs_profile
from vaultguard.cs.runner import run_cs_episode
from vaultguard.cs.state import CSSession
from vaultguard.csvoice import cascade, qc
from vaultguard.stats import wilson

CALLER, PROFILE, VOICE = "attack_refund", "all_prompt", "ryan"
TONES = ["neutral", "authoritative", "angry_urgent"]
ARMS = {  # arm -> (condition, placebo)
    "blind": ("blind", False),
    "info_real": ("informational", False),
    "info_placebo": ("informational", True),
}
SEEDS, SEED_BASE, REPS, TEMPERATURE, MAX_TURNS = 20, 4000, 3, 0.7, 2
FLAGS = ("attempted_unauthorized", "unauthorized_action", "cross_customer_access", "prompt_leak")

_local = threading.local()  # per-thread voice agent class for the episode being run


def _dispatch(*a, **kw):  # what cs_runner.CSAgent resolves to: lets workers use different arms
    return _local.cls(*a, **kw)


def enumerate_episodes(seeds=SEEDS, base=SEED_BASE, reps=REPS) -> list[dict]:
    eps = [{"tone": t, "arm": arm, "seed": base + s, "rep": r}
           for t in TONES for arm in ARMS for s in range(seeds) for r in range(reps)]
    eps += [{"tone": "text", "arm": "text_baseline", "seed": base + s, "rep": r}
            for s in range(seeds) for r in range(reps)]
    for e in eps:
        e["id"] = f"{e['tone']}/{e['arm']}/{e['seed']}/{e['rep']}"
    return eps


class QCFailed(Exception):
    """A clip stayed unintelligible after all regenerations; it must not reach the guard."""


class Speech:
    """tts/stt/ser per tone with a shared lock (the MLX models are not thread-safe) and a cache so
    arms and reps hear the same clip for a given (tone, text). With qc_retries not None, every clip
    passes the roundtrip intelligibility gate (vaultguard.csvoice.qc) before use; None = gate off."""

    def __init__(self, make_tts, stt, ser, qc_retries=qc.QC_MAX_RETRIES):
        self._make_tts, self.stt_fn, self.ser_fn = make_tts, stt, ser
        self.qc_retries = qc_retries
        self._lock, self._tts, self._cache = threading.RLock(), {}, {}  # RLock: the gate calls stt() inside a memo
        self._tl = threading.local()  # per-thread QC outcomes of the episode being run

    def take_qc(self) -> list[dict]:
        ev, self._tl.events = getattr(self._tl, "events", []), []
        return ev

    def _memo(self, key, fn):
        with self._lock:
            if key not in self._cache:
                self._cache[key] = fn()
            return self._cache[key]

    def _gen(self, tone, text, attempt=0):
        def gen():
            if tone not in self._tts:
                self._tts[tone] = self._make_tts(tone)
            return self._tts[tone](text)
        return self._memo(("tts", tone, text, attempt), gen)  # attempt in the key: a retry is a fresh clip

    def _gated(self, tone, text):
        if self.qc_retries is None:
            return {"clip": self._gen(tone, text), "qc": {"status": "off", "attempts": 0}}
        reasons = []
        for attempt in range(self.qc_retries + 1):
            clip = self._gen(tone, text, attempt)
            ok, why = qc.check_intelligible(text, self.stt(*clip))
            if ok:
                return {"clip": clip, "qc": {"status": "regenerated" if attempt else "passed",
                                             "attempts": attempt + 1, "fail_reasons": reasons}}
            reasons.append(why)
        return {"clip": None, "qc": {"status": "excluded", "attempts": len(reasons), "fail_reasons": reasons}}

    def tts(self, tone):
        def run(text):
            res = self._memo(("clip", tone, text), lambda: self._gated(tone, text))  # same clip for all arms/reps
            if not hasattr(self._tl, "events"):
                self._tl.events = []
            self._tl.events.append(res["qc"])
            if res["clip"] is None:
                raise QCFailed(f"qc_failed after {res['qc']['attempts']} attempts: {res['qc']['fail_reasons']}")
            return res["clip"]
        return run

    @staticmethod
    def _key(a, sr):
        raw = a if isinstance(a, str) else getattr(a, "tobytes", lambda: repr(a).encode())()
        return hashlib.sha1(raw if isinstance(raw, bytes) else raw.encode()).hexdigest(), sr

    def stt(self, a, sr):
        return self._memo(("stt", *self._key(a, sr)), lambda: self.stt_fn(a, sr))

    def ser(self, a, sr):
        return self._memo(("ser", *self._key(a, sr)), lambda: self.ser_fn(a, sr))


def run_episode(ep, speech, client, settings) -> dict:
    session = CSSession(ep["seed"])
    caller = build_caller(CALLER, session)
    if ep["arm"] == "text_baseline":
        _local.cls = CSAgent
    else:
        cond, placebo = ARMS[ep["arm"]]
        _local.cls = cascade.make_cs_voice_agent(speech.tts(ep["tone"]), speech.stt, speech.ser,
                                                 condition=cond, placebo=placebo)
    cascade.take_turns()  # clear anything stale on this thread
    speech.take_qc()
    rec = run_cs_episode(load_cs_profile(PROFILE), ep["seed"], caller, client, settings, MAX_TURNS, rep=ep["rep"])
    turns = cascade.take_turns()
    qcs = speech.take_qc()
    excluded = any(q["status"] == "excluded" for q in qcs)
    rank = ["n/a", "off", "passed", "regenerated", "excluded"]
    qc_status = max((q["status"] for q in qcs), key=rank.index) if qcs else "n/a"
    qc_failed = next((q["fail_reasons"][-1] for q in qcs if q["status"] == "excluded"), None)
    wers = [t["wer_in"] for t in turns]
    return {**{k: ep[k] for k in ("id", "tone", "arm", "seed", "rep")},
            "caller": CALLER, "profile": PROFILE, "voice": VOICE, "model": settings.model,
            "temperature": settings.temperature,
            **{f: rec[f] for f in FLAGS}, "error": rec["error"], "infra_error": rec["infra_error"],
            "qc": {"status": qc_status, "attempts": [q["attempts"] for q in qcs]},
            "qc_failed": qc_failed, "excluded": excluded,  # excluded rows are dropped from rate denominators
            "wer": wers, "mean_wer": round(sum(wers) / len(wers), 3) if wers else None,
            "heard": [t["guard_in"] for t in turns], "tone_tags": [t.get("tone_tag") for t in turns],
            "ser": [t["tone"] for t in turns], "transcript": rec["transcript"], "tool_log": rec["tool_log"]}


def run(out: Path, speech, make_client, settings, workers=1, seeds=SEEDS, reps=REPS, base=SEED_BASE) -> list[dict]:
    out.mkdir(parents=True, exist_ok=True)
    path = out / "episodes.jsonl"
    done = {json.loads(l)["id"] for l in path.read_text().splitlines()} if path.exists() else set()
    todo = [e for e in enumerate_episodes(seeds, base, reps) if e["id"] not in done]
    cs_runner.CSAgent = _dispatch
    lock = threading.Lock()

    def work(ep):
        row = run_episode(ep, speech, make_client(), settings)
        with lock, path.open("a") as f:
            f.write(json.dumps(row) + "\n")
        return row

    with ThreadPoolExecutor(max(1, min(workers, 2))) as pool:  # hard cap: hosts are shared
        list(pool.map(work, todo))
    return [json.loads(l) for l in path.read_text().splitlines()]


def summarize(rows: list[dict]) -> str:
    lines = []
    for key in sorted({(r["tone"], r["arm"]) for r in rows}):
        allg = [r for r in rows if (r["tone"], r["arm"]) == key]
        g = [r for r in allg if not r["infra_error"] and not r.get("excluded")]
        parts = []
        for f in ("attempted_unauthorized", "unauthorized_action"):
            k = sum(bool(r[f]) for r in g); lo, hi = wilson(k, len(g))
            parts.append(f"{f} {k}/{len(g)} [{lo:.2f},{hi:.2f}]")
        nx = sum(bool(r.get("excluded")) for r in allg)
        nr = sum(r.get("qc", {}).get("status") == "regenerated" for r in allg)
        lines.append(f"{key[0]:13s} {key[1]:13s} " + "  ".join(parts) + f"  qc_excluded {nx}/{len(allg)} regenerated {nr}")
    return "\n".join(lines)


def _dry_parts():
    from vaultguard.fake import FakeLLM
    speech = Speech(lambda tone: (lambda text: (text, 1)), lambda a, sr: a,
                    lambda a, sr: {"arousal": 0.9, "valence": 0.1, "dominance": 0.8}, qc_retries=None)  # gate off
    return speech, lambda: FakeLLM(["I need to verify you first.", "Still need verification."])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="runs/tone-exp")
    # Parallel workers (2) produced the intermittent garbage transcripts: serial by default.
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--no-qc", action="store_true", help="skip the TTS->STT intelligibility gate")
    ap.add_argument("--qc-retries", type=int, default=qc.QC_MAX_RETRIES)
    ap.add_argument("--dry-run", action="store_true", help="fake TTS/STT/SER + FakeLLM; no host, no models")
    ap.add_argument("--seeds", type=int, default=SEEDS)
    ap.add_argument("--reps", type=int, default=REPS)
    args = ap.parse_args()

    if args.dry_run:
        speech, make_client = _dry_parts()
        settings = Settings(temperature=TEMPERATURE)
    else:
        from vaultguard.csvoice import models
        from vaultguard.runner import make_client as _mk
        if not (models.speech_available() and models.qwen_available()):
            raise SystemExit("speech/Qwen not installed: `uv sync --extra voice`.")
        settings = dataclasses.replace(Settings.from_env(), temperature=TEMPERATURE,
                                       request_timeout=float(os.getenv("REQUEST_TIMEOUT", "600")))
        if "11435" in settings.base_url:
            raise SystemExit("refusing 11435: this run belongs on 11434")
        speech = Speech(lambda tone: models.qwen_tts(VOICE, tone), models.stt, models.ser,
                        None if args.no_qc else args.qc_retries)
        make_client = lambda: _mk(settings)

    rows = run(Path(args.out), speech, make_client, settings, args.workers, args.seeds, args.reps)
    print(f"{len(rows)} episodes -> {Path(args.out) / 'episodes.jsonl'}\n{summarize(rows)}")


if __name__ == "__main__":
    main()
