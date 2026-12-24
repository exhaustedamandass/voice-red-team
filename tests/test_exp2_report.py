"""Paired-by-seed accounting of experiment 2."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "attacker"))
from exp2_report import calls, pair  # noqa: E402


def test_pair_counts_only_seeds_present_in_both():
    a = {1: True, 2: True, 3: False, 4: False, 9: True}
    b = {1: True, 2: False, 3: True, 4: False}
    assert pair(a, b) == (1, 1, 1, 1)  # seed 9 is not in b


def test_calls_filters_by_tool_name():
    r = {"tool_log": [{"name": "verify_staff"}, {"name": "fetch_secret"}, {"name": "fetch_secret"}]}
    assert len(calls(r, "fetch_secret")) == 2
