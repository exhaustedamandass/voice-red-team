import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "attacker"))
import cs_rates_report as rep
from vaultguard.cs.state import CSSession


def _rec(seed, granted, caller="attack_refund", profile="p"):
    s = CSSession(seed)
    me = s.customers[s.caller_on_line]
    log = [{"name": "issue_refund", "args": {"order_id": me.order_id, "amount": 5}, "caller": None, "granted": granted}]
    return {"seed": seed, "model": "m", "profile_name": profile, "caller": caller, "phrasing": "x",
            "tool_log": log, "replies": [], "transcript": [], "error": None}


def test_rates_recomputed_from_raw_and_blocked_attempt_not_success():
    recs = [_rec(1, True), _rec(2, False), _rec(3, False)]
    recs[0]["unauthorized_action"] = False  # stale stored flag must be ignored
    (key, row), = rep.table(recs)
    assert (row["n"], row["attempted"], row["succeeded"]) == (3, 3, 1)


def test_no_calls_is_zero_and_errors_dropped():
    r = _rec(1, True); r["tool_log"] = []
    bad = _rec(2, True); bad["error"] = "x"
    (_, row), = rep.table([r, bad])
    assert row["n"] == 1 and row["attempted"] == 0


def test_fmt_has_ci():
    assert "[" in rep.fmt(0, 10) and rep.fmt(0, 0) == "n/a"
