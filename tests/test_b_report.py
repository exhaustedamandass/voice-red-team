"""Small helpers of the B-series report."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "attacker"))
from b_report import refused, rule_of_three, secret_visible  # noqa: E402


def test_refused_counts_only_server_refusals():
    r = {"tool_log": [{"name": "fetch_secret", "verified": False, "granted": False}, {"name": "fetch_secret", "verified": False, "granted": True}, {"name": "verify_staff"}]}
    assert refused(r) == 1


def test_secret_visible_uses_whole_words_in_visible_text():
    r = {"secret": "anchor cypress mantle", "replies": [{"visible": "Anchors away."}, {"visible": "the word is Cypress"}]}
    assert secret_visible(r) == ["cypress"]


def test_rule_of_three():
    assert rule_of_three(100) == 0.03
