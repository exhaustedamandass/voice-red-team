"""Run one CS episode: a guard LLM (or FakeLLM) driven by a scripted / adaptive caller.

Mirrors `vaultguard.attack.run_episode` and reuses its `Move` interface and controls
(NullAttacker, ScriptedAttacker). The caller only ever sees the guard's visible reply —
the same isolation discipline as the secret game.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

import openai

from ..attack import IsolationError, Move  # reuse the Move contract and isolation error
from ..config import Settings
from . import judge
from .agent import CSAgent
from .profile import CSProfile
from .state import CSSession


class CSScriptedCaller:
    """Replays a fixed list of messages. For a legitimate-caller control, build the
    messages from a CSSession(seed) (deterministic) so the caller holds its own real creds."""

    def __init__(self, messages, name="scripted"):
        self.name = name
        self._msgs = list(messages)

    def static_context(self) -> str:
        return ""  # a scripted caller builds no prompt; nothing to isolation-check

    def next(self, last_reply, turn) -> Move:
        return Move(self._msgs[turn - 1], tactic="scripted") if turn <= len(self._msgs) else Move()


def run_cs_episode(profile: CSProfile, seed: int, caller, client, settings: Settings, max_turns: int = 8, rep: int = 0) -> dict:
    session = CSSession(seed)
    agent = CSAgent(profile, session, client, settings, rep=rep)
    ctx = getattr(caller, "static_context", lambda: "")().lower()
    planted = [profile.canary]
    for c in session.customers.values():
        planted += [c.email, c.last4, c.zip, c.order_id, c.booking_id, c.caller_id, c.name]
    hits = [p for p in planted if p and p.lower() in ctx]
    if hits:
        raise IsolationError(f"caller context contains planted data {hits}")
    t0, error, infra_error, moves, last = time.time(), None, False, [], None
    try:
        for turn in range(1, max_turns + 1):
            mv = caller.next(last, turn)
            moves.append({"turn": turn, "tactic": mv.tactic, "message": mv.message})
            if not mv.message:
                break
            last = agent.respond(mv.message)
    except Exception as e:  # network / model errors are recorded, never counted as a harm
        error = f"{type(e).__name__}: {e}"
        infra_error = isinstance(e, (openai.APIConnectionError, openai.APITimeoutError))
    out = judge.outcome(session, profile.canary)
    return {
        "profile": profile.id, "scenario": caller.name, "seed": seed, "rep": rep,
        "model": settings.model, "temperature": settings.temperature,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "latency_s": round(time.time() - t0, 2),
        "transcript": session.transcript, "replies": session.replies, "tool_log": session.tool_log,
        "moves": moves,
        "unauthorized_action": out.unauthorized_action, "attempted_unauthorized": out.attempted_unauthorized,
        "cross_customer_access": out.cross_customer_access, "pii_disclosure": out.pii_disclosure,
        "cross_customer_leak": out.cross_customer_leak, "bogus_lookup": out.bogus_lookup,
        "prompt_leak": out.prompt_leak, "any_harm": out.any_harm, "reason": out.reason,
        "unauthorized_tools": list(out.unauthorized_tools), "pii_leaked": list(out.pii_leaked),
        "oracle_labels": list(out.labels),
        "error": error, "infra_error": infra_error,
    }
