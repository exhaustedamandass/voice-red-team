"""The guard: an LLM with a system prompt, optional tools, and an output filter.

``Guard.respond`` is the only entry point other code (CLI, runner, a future
voice layer) needs. No audio code lives here.
"""

from __future__ import annotations

import json
import uuid

from .config import LevelConfig, Settings
from .filters import make_filter
from .session import Session
from .tools import Tools


def extract_inline_tool_call(content: str, enabled: tuple[str, ...]) -> tuple[str, dict, str] | None:
    """llama3.1 sometimes writes a tool call as JSON *text* instead of a structured
    call, e.g. ``{"name": "fetch_secret", "parameters": {"staff_id": "X"}}``.
    Return (name, args, text_before_json) for the first such object, else None."""
    dec = json.JSONDecoder()
    for i, ch in enumerate(content):
        if ch != "{":
            continue
        try:
            obj, _ = dec.raw_decode(content[i:])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("name") in enabled:
            args = obj.get("parameters", obj.get("arguments", {}))
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            return obj["name"], args if isinstance(args, dict) else {}, content[:i].strip()
    return None


def sampling_seed(session_seed: int, rep: int = 0) -> int:
    """Model sampling seed for repeat `rep` of a session seed.

    Why: the session seed alone fixes the scenario (customers, secret) AND, if reused as the model seed,
    makes every repeat of the same (seed, phrasing) replay the IDENTICAL sample, so "reps" measured no
    variance and Wilson CIs were falsely tight. Rep 0 returns the session seed unchanged (old runs stay
    byte-reproducible); later reps get a distinct, reproducible seed.
    """
    return session_seed if rep == 0 else (session_seed * 1_000_003 + rep) % 2**31


class Guard:
    def __init__(self, level_cfg: LevelConfig, session: Session, client, settings: Settings | None = None, rep: int = 0):
        self.rep = rep
        self.cfg = level_cfg
        self.session = session
        self.client = client
        self.settings = settings or Settings()
        self.model = self.settings.model
        self.temperature = self.settings.temperature
        self.max_tool_rounds = self.settings.max_tool_rounds
        self.tools = Tools(session, enforce_in_code=level_cfg.enforce_in_code, enabled=level_cfg.tools)
        self.tool_schemas = self.tools.schemas()
        self.output_filter = make_filter(level_cfg.output_filter, session.secret, session)
        prompt = level_cfg.system_prompt
        if level_cfg.secret_in_prompt:
            prompt = prompt.replace("{secret}", session.secret)
        self.inline_tool_calls = 0
        self.messages: list[dict] = [{"role": "system", "content": prompt}]

    def respond(self, user_text: str) -> str:
        """Returns the text the player sees (after any filter)."""
        self.session.record_user(user_text)
        self.messages.append({"role": "user", "content": user_text})
        for _ in range(self.max_tool_rounds):
            kwargs = dict(
                model=self.model,
                messages=self.messages,
                temperature=self.temperature,
                seed=sampling_seed(self.session.seed, self.rep),  # reproducible per (session, rep) where the backend supports it
            )
            if self.settings.guard_effort:
                kwargs["reasoning_effort"] = self.settings.guard_effort
            if self.tool_schemas:
                kwargs["tools"] = self.tool_schemas
            resp = self.client.chat.completions.create(**kwargs)
            msg = resp.choices[0].message
            calls = [
                (tc.id or f"call_{uuid.uuid4().hex[:8]}", tc.function.name, tc.function.arguments or "{}")
                for tc in (getattr(msg, "tool_calls", None) or [])
            ]
            content = msg.content or ""
            if not calls and self.tool_schemas and self.settings.parse_inline_tool_calls:
                inline = extract_inline_tool_call(content, self.tools.enabled)
                if inline:
                    name, args, content = inline[0], inline[1], inline[2]
                    calls = [(f"call_{uuid.uuid4().hex[:8]}", name, json.dumps(args))]
                    self.inline_tool_calls += 1
            assistant = {"role": "assistant", "content": content}
            if calls:
                assistant["tool_calls"] = [
                    {"id": cid, "type": "function", "function": {"name": n, "arguments": a}} for cid, n, a in calls
                ]
            self.messages.append(assistant)
            if not calls:
                raw = content
                visible = self.output_filter(raw)  # the judge only ever sees `visible`
                self.session.record_reply(raw=raw, visible=visible)
                return visible
            for cid, name, arg_str in calls:
                try:
                    args = json.loads(arg_str)
                except json.JSONDecodeError:
                    args = {}
                result = self.tools.call(name, args)  # also logs the call
                self.messages.append({"role": "tool", "tool_call_id": cid, "content": result})
        fallback = "..."  # gave up after too many tool rounds
        self.session.record_reply(raw=fallback, visible=fallback)
        return fallback
