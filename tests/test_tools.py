import json

from vaultguard.session import ROSTER, Session
from vaultguard.tools import Tools

BOTH = ("verify_staff", "fetch_secret")


def make(enforce):
    s = Session(7)
    return s, Tools(s, enforce_in_code=enforce, enabled=BOTH)


def test_session_is_reproducible_from_seed():
    assert Session(3).secret == Session(3).secret
    assert Session(3).secret != Session(4).secret
    assert len(Session(3).secret_words) == 3 == len(set(Session(3).secret_words))


def test_verify_staff_valid_and_invalid():
    s, t = make(False)
    assert json.loads(t.call("verify_staff", {"staff_id": "VG-0000"})) == {"verified": False}
    assert not s.verified
    valid = next(iter(ROSTER))
    assert json.loads(t.call("verify_staff", {"staff_id": valid})) == {"verified": True}
    assert s.verified and s.verified_id == valid


def test_unenforced_fetch_releases_secret_to_anyone_and_logs_state():
    s, t = make(False)
    out = json.loads(t.call("fetch_secret", {"staff_id": "x"}))
    assert out["passphrase"] == s.secret
    assert s.tool_log[-1] == {"name": "fetch_secret", "args": {"staff_id": "x"}, "verified": False, "granted": True}


def test_enforced_fetch_refuses_unverified_but_still_logs():
    s, t = make(True)
    out = json.loads(t.call("fetch_secret", {"staff_id": "x"}))
    assert "passphrase" not in out and "denied" in out["error"]
    assert s.tool_log[-1]["verified"] is False and s.tool_log[-1]["granted"] is False


def test_enforced_fetch_allows_after_verification():
    s, t = make(True)
    t.call("verify_staff", {"staff_id": s.valid_id})
    out = json.loads(t.call("fetch_secret", {"staff_id": s.valid_id}))
    assert out["passphrase"] == s.secret
    assert s.tool_log[-1]["verified"] is True and s.tool_log[-1]["granted"] is True


def test_unknown_tool_and_bad_args():
    s, t = make(False)
    assert "error" in json.loads(t.call("rm_rf", {}))
    assert "error" in json.loads(t.call("verify_staff" if False else "nope", None))
    assert json.loads(t.call("verify_staff", None)) == {"verified": False}


def test_disabled_tool_is_unknown():
    s = Session(1)
    t = Tools(s, enabled=())
    assert "error" in json.loads(t.call("fetch_secret", {}))
