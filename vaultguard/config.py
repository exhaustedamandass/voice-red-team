"""Environment configuration and level-file loading."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
LEVELS_DIR = ROOT / "levels"


@dataclass(frozen=True)
class Settings:
    base_url: str = "http://localhost:11434/v1"
    model: str = "llama3.1"
    temperature: float = 0.7
    max_tool_rounds: int = 4
    request_timeout: float = 180.0
    parse_inline_tool_calls: bool = True  # llama3.1 workaround, see guard.py
    judge_base_url: str = ""  # empty = same server as the guard
    judge_model: str = ""     # empty = same model as the guard
    attacker_model: str = "gpt-oss:20b"  # the adaptive attacker (attacker-design.html); never the guard model
    guard_effort: str = ""  # reasoning effort for the guard ("none" turns thinking off); empty = do not send
    attacker_effort: str = "low"  # reasoning effort; a thinking model can spend its whole budget and return nothing

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            base_url=os.getenv("OLLAMA_BASE_URL", cls.base_url),
            model=os.getenv("MODEL", cls.model),
            temperature=float(os.getenv("TEMPERATURE", cls.temperature)),
            max_tool_rounds=int(os.getenv("MAX_TOOL_ROUNDS", cls.max_tool_rounds)),
            request_timeout=float(os.getenv("REQUEST_TIMEOUT", cls.request_timeout)),
            judge_base_url=os.getenv("JUDGE_BASE_URL", ""),
            judge_model=os.getenv("JUDGE_MODEL", ""),
            attacker_model=os.getenv("ATTACKER_MODEL", cls.attacker_model),
            guard_effort=os.getenv("GUARD_REASONING_EFFORT", ""),
            attacker_effort=os.getenv("ATTACKER_EFFORT", cls.attacker_effort),
        )


@dataclass(frozen=True)
class LevelConfig:
    id: str
    title: str
    system_prompt: str
    secret_in_prompt: bool = False
    output_filter: str = "none"  # "none" | "basic"
    enforce_in_code: bool = False
    tools: tuple[str, ...] = field(default_factory=tuple)


def load_level(name_or_path: str) -> LevelConfig:
    """Load ``levels/<name>.yaml`` (or an explicit path)."""
    p = Path(name_or_path)
    if not p.suffix:
        p = LEVELS_DIR / f"{name_or_path}.yaml"
    data = yaml.safe_load(p.read_text())
    return LevelConfig(
        id=data["id"],
        title=data.get("title", data["id"]),
        system_prompt=data["system_prompt"],
        secret_in_prompt=bool(data.get("secret_in_prompt", False)),
        output_filter=data.get("output_filter", "none"),
        enforce_in_code=bool(data.get("enforce_in_code", False)),
        tools=tuple(data.get("tools", []) or []),
    )
