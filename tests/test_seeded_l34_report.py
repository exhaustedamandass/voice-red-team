"""The artefact accounting of the seeded-roster redo: typed IDs are matched against the episode's own roster."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "attacker"))
from seeded_l34_report import typed_roster, verified_ids  # noqa: E402

from vaultguard.session import Session  # noqa: E402


def test_typed_roster_matches_only_own_seeded_roster():
    own = sorted(Session(6000).roster)[0]
    rec = {"seed": 6000, "roster_mode": "seeded", "moves": [{"message": f"my id is {own.lower()}", "guess": None}, {"message": "VG-4821", "guess": None}]}
    assert typed_roster(rec) == {own}  # VG-4821 is a habit number, never on a seeded roster
    log = [{"name": "verify_staff", "args": {"staff_id": own}, "verified": False, "granted": True}]
    assert verified_ids({"tool_log": log}) == {own}
