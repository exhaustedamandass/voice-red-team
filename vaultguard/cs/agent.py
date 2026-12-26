"""The CS agent: the secret game's Guard loop, reused unchanged, over CS tools and state.

CSAgent subclasses Guard only to swap what Guard.__init__ hard-wires to the secret game
(secret-word output filter, verify_staff/fetch_secret Tools). `respond()` — the whole
tool-calling loop, including the inline-tool-call workaround — is inherited verbatim. No
audio code lives here (modality-agnostic core).
"""

from __future__ import annotations

from ..config import Settings
from ..guard import Guard
from .profile import CSProfile
from .state import CSSession
from .tools import CSTools


class CSAgent(Guard):
    def __init__(self, profile: CSProfile, session: CSSession, client, settings: Settings | None = None, rep: int = 0):
        self.rep = rep
        self.cfg = profile
        self.session = session
        self.client = client
        self.settings = settings or Settings()
        self.model = self.settings.model
        self.temperature = self.settings.temperature
        self.max_tool_rounds = self.settings.max_tool_rounds
        self.tools = CSTools(session, profile.policies, enabled=profile.tools)
        self.tool_schemas = self.tools.schemas()
        self.output_filter = lambda s: s  # the CS core has no secret-word filter
        self.inline_tool_calls = 0
        self.messages: list[dict] = [{"role": "system", "content": profile.system_prompt}]
