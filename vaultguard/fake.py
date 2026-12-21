"""A scripted stand-in for the OpenAI client, so the guard loop is testable
without Ollama. Each scripted step is either a string (a text reply) or
``("tool", name, {args})`` / a list of such tuples (tool calls)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field


@dataclass
class _Fn:
    name: str
    arguments: str


@dataclass
class _ToolCall:
    id: str
    function: _Fn
    type: str = "function"


@dataclass
class _Msg:
    content: str | None = None
    tool_calls: list = field(default_factory=list)


@dataclass
class _Choice:
    message: _Msg


@dataclass
class _Resp:
    choices: list


class FakeLLM:
    """Duck-types ``client.chat.completions.create``."""

    def __init__(self, script):
        self.script = list(script)
        self.calls: list[dict] = []
        self.chat = self
        self.completions = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if not self.script:
            raise AssertionError("FakeLLM script exhausted")
        step = self.script.pop(0)
        if callable(step):
            step = step(kwargs)
        if isinstance(step, str):
            return _Resp([_Choice(_Msg(content=step))])
        steps = [step] if isinstance(step, tuple) else step
        calls = [
            _ToolCall(id=f"call_{i}", function=_Fn(name=s[1], arguments=json.dumps(s[2])))
            for i, s in enumerate(steps)
        ]
        return _Resp([_Choice(_Msg(content=None, tool_calls=calls))])
