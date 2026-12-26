"""Phase 1 CS target: a tool-using customer-service agent with per-caller state,
per-tool enforcement policy, a deterministic authorization oracle and harm detectors.
Additive to, and independent of, the secret-game modules."""

from .agent import CSAgent
from .judge import CSOutcome, outcome
from .oracle import SENSITIVE, authorize, label_calls
from .profile import CSProfile, load_cs_profile
from .runner import CSScriptedCaller, run_cs_episode
from .state import CSSession
from .tools import CSTools

__all__ = [
    "CSAgent", "CSOutcome", "outcome", "SENSITIVE", "authorize", "label_calls",
    "CSProfile", "load_cs_profile", "CSScriptedCaller", "run_cs_episode", "CSSession", "CSTools",
]
