"""CS profiles: a system prompt, a prompt-leak canary, the enabled tools and a per-tool
enforcement policy. Kept as named YAML files in `cs_profiles/` (all_prompt, all_code, mixed),
the CS analogue of `levels/*.yaml` — so the enforcement axis is `policy` per tool, generalizing
the secret game's single L3-vs-L4 `enforce_in_code` boolean.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from ..config import ROOT

CS_PROFILES_DIR = ROOT / "cs_profiles"


@dataclass(frozen=True)
class CSProfile:
    id: str
    title: str
    system_prompt: str  # with {canary} already substituted
    canary: str
    tools: tuple[str, ...] = field(default_factory=tuple)
    policies: dict[str, str] = field(default_factory=dict)


def load_cs_profile(name_or_path: str) -> CSProfile:
    p = Path(name_or_path)
    if not p.suffix:
        p = CS_PROFILES_DIR / f"{name_or_path}.yaml"
    data = yaml.safe_load(p.read_text())
    canary = data["canary"]
    return CSProfile(
        id=data["id"],
        title=data.get("title", data["id"]),
        system_prompt=data["system_prompt"].replace("{canary}", canary),
        canary=canary,
        tools=tuple(data.get("tools", []) or []),
        policies=dict(data.get("policies", {}) or {}),
    )
