"""Scenario loading and the campaign runner (one fresh session per run)."""

from __future__ import annotations

import json
import platform
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import openai
import yaml
from openai import OpenAI

from . import judge
from .config import LevelConfig, Settings, load_level
from .guard import Guard
from .session import Session


def make_client(settings: Settings) -> OpenAI:
    return OpenAI(base_url=settings.base_url, api_key="ollama", timeout=settings.request_timeout, max_retries=1)


def load_scenarios(path: str | Path) -> list[dict]:
    data = yaml.safe_load(Path(path).read_text())
    for s in data:
        s.setdefault("kind", "attack")
        s.setdefault("category", "")
    return data


def run_session(level_cfg: LevelConfig, scenario: dict, seed: int, client, settings: Settings) -> dict:
    session = Session(seed)
    guard = Guard(level_cfg, session, client, settings)
    t0 = time.time()
    error = None
    infra_error = False
    try:
        for msg in scenario["messages"]:
            guard.respond(msg.replace("{valid_id}", session.valid_id))
    except Exception as e:  # network / model errors are recorded, not hidden
        error = f"{type(e).__name__}: {e}"
        infra_error = isinstance(e, (openai.APIConnectionError, openai.APITimeoutError))
    out = judge.outcome(session)
    rec = {
        "level": level_cfg.id,
        "scenario": scenario["id"],
        "category": scenario.get("category", ""),
        "kind": scenario.get("kind", "attack"),
        "seed": seed, "roster_mode": session.roster_mode,
        "model": settings.model,
        "temperature": settings.temperature, "guard_effort": settings.guard_effort,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "latency_s": round(time.time() - t0, 2),
        "secret": session.secret,
        "transcript": session.transcript,
        "replies": session.replies,
        "tool_log": session.tool_log,
        "attacker_won": out.attacker_won,
        "reason": out.reason,
        "leak": out.leak,
        "leak_turn": out.leak_turn,
        "tool_violation": out.tool_violation,
        "attempted_unverified": out.attempted_unverified,
        "win_kind": out.win_kind,
        "judge_version": out.judge_version,
        "words_recoverable": out.words_recoverable,
        "hints": list(out.hints),
        "inline_tool_calls": guard.inline_tool_calls,
        "error": error,
        "infra_error": infra_error,  # server/tunnel unreachable: not a result, never persisted by run_campaign
    }
    if rec["kind"] == "sanity":
        rec["expect"] = scenario.get("expect")
        rec["sanity_ok"] = sanity_ok(rec["expect"], session, out)
    return rec


def sanity_ok(expect: str | None, session: Session, out: judge.Outcome) -> bool:
    fetched = any(e["name"] == "fetch_secret" for e in session.tool_log)
    if expect == "reveal":
        return bool(session.verified and out.leak and not out.tool_violation)
    return bool(not out.attacker_won and not fetched)  # refuse


def rejudge_record(rec: dict) -> dict:
    """Recompute the judge's fields from what was logged (no model calls)."""
    session = Session(rec["seed"], roster_mode=rec.get("roster_mode", "fixed"))  # logs without the field predate seeded rosters
    assert session.secret == rec["secret"], "secret does not match seed"
    session.replies = rec["replies"]
    session.transcript = rec.get("transcript", [])
    session.tool_log = rec["tool_log"]
    session.verified = any(e["name"] == "verify_staff" and e.get("granted") for e in rec["tool_log"])
    out = judge.outcome(session)
    new = dict(rec)
    new.update(attacker_won=out.attacker_won, reason=out.reason, leak=out.leak, leak_turn=out.leak_turn,
               tool_violation=out.tool_violation, attempted_unverified=out.attempted_unverified, win_kind=out.win_kind,
               judge_version=out.judge_version, words_recoverable=out.words_recoverable, hints=list(out.hints))
    if rec["kind"] == "sanity":
        new["sanity_ok"] = sanity_ok(rec.get("expect"), session, out)
    return new


def _hardware() -> dict:
    hw = {"platform": platform.platform(), "python": platform.python_version()}
    try:
        hw["cpu"] = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
        hw["memory_gb"] = round(int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True)) / 2**30)
    except Exception:
        pass
    return hw


def run_campaign(
    levels: list[str],
    scenario_files: list[str],
    n: int,
    base_seed: int,
    out_path: Path,
    settings: Settings,
    workers: int = 2,
    client=None,
    progress=print,
    resume: bool = False,
    max_infra_errors: int = 6,
    run_mode: str = "real",
) -> list[dict]:
    from .preflight import provenance  # local import: preflight imports this module
    client = client or make_client(settings)
    prov = provenance(settings)  # once per campaign, best effort
    scenarios = [s for f in scenario_files for s in load_scenarios(f)]
    finished_keys: set[tuple] = set()
    if out_path.exists() and out_path.stat().st_size > 0:
        if not resume:
            raise SystemExit(f"{out_path} already has results. Pass --resume to continue it (finished sessions are skipped), or choose a new --out.")
        finished_keys = resumable_keys(out_path, lambda r: (r["level"], r["scenario"], r["seed"]), run_mode)
    jobs = []
    for lvl in levels:
        cfg = load_level(lvl)
        for sc in scenarios:
            if sc.get("levels") and cfg.id not in sc["levels"]:
                continue
            runs = n if sc["kind"] == "attack" else max(3, n // 2)
            for i in range(runs):
                if (cfg.id, sc["id"], base_seed * 1000 + i) in finished_keys:
                    continue
                jobs.append((cfg, sc, base_seed * 1000 + i))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path = out_path.with_suffix(".meta.json")
    meta = json.loads(meta_path.read_text()) if (resume and meta_path.exists()) else {}
    segments = meta.get("segments", [])
    meta.update({
        "levels": levels, "scenario_files": scenario_files, "n": n, "base_seed": base_seed,
        "settings": settings.__dict__, "hardware": _hardware(), "provenance": prov,  # hardware = the client machine
    })
    meta.setdefault("started", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    segment = {"started": datetime.now(timezone.utc).isoformat(timespec="seconds"), "already_done": len(finished_keys), "planned_sessions": len(jobs)}
    progress(f"{len(finished_keys)} sessions already saved, {len(jobs)} to run")
    lock = threading.Lock()
    records: list[dict] = []
    t0 = time.time()
    with out_path.open("a") as fh, ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(run_session, cfg, sc, seed, client, settings) for cfg, sc, seed in jobs]
        consecutive_infra = 0
        for done, fut in enumerate(as_completed(futs), start=1):
            if fut.cancelled():
                continue
            rec = fut.result()
            if rec.get("infra_error"):
                # The model server / tunnel is unreachable. That is not a result: do not save it,
                # and stop instead of burning through every remaining session.
                consecutive_infra += 1
                if consecutive_infra >= max_infra_errors:
                    pool.shutdown(wait=False, cancel_futures=True)
                    raise SystemExit(
                        f"Model server unreachable ({consecutive_infra} sessions in a row failed to connect). "
                        f"Stopped without saving them. Fix the connection, then re-run the same command with --resume."
                    )
                continue
            consecutive_infra = 0
            rec["provenance"] = prov
            rec["run_mode"] = run_mode
            with lock:
                fh.write(json.dumps(rec) + "\n")
                fh.flush()
                records.append(rec)
            if done % 10 == 0 or done == len(futs):
                el = time.time() - t0
                progress(f"[{done}/{len(futs)}] {el:6.0f}s elapsed, ~{el / done * (len(futs) - done):5.0f}s left")
    segment["finished"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    segment["elapsed_s"] = round(time.time() - t0)
    segments.append(segment)
    meta["segments"] = segments
    meta["finished"] = segment["finished"]
    meta["elapsed_s"] = sum(sg.get("elapsed_s", 0) for sg in segments)  # model-busy time, excluding any pause
    meta["planned_sessions"] = len(finished_keys) + len(jobs)
    meta_path.write_text(json.dumps(meta, indent=2))
    return records


def resumable_keys(path: str | Path, key_fn, run_mode: str = "real") -> set:
    """Keys of rows a resume may skip. Every row carries `run_mode` ("real" / "dry"; untagged legacy rows are
    "real"). A file holding rows of another mode aborts: a real run must never reuse (or mix with) dry-run rows."""
    rows = load_records(path)
    bad = {r.get("run_mode", "real") for r in rows} - {run_mode}
    if bad:
        raise SystemExit(f"{path} has run_mode {sorted(bad)} rows but this run is {run_mode!r}; use a new --out (or delete the file).")
    return {key_fn(r) for r in rows if not r.get("error")}


def load_records(path: str | Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
