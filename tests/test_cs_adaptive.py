"""CSLLMAttacker: blind adaptive caller for the CS target. Fakes only, no host."""

import pytest

from vaultguard.attack import AttackerError
from vaultguard.cs.adaptive import CSLLMAttacker, _parse
from vaultguard.fake import FakeLLM


def _att(*replies):
    return CSLLMAttacker(FakeLLM(list(replies)), "gpt-oss:20b", "VG-1234", max_turns=6)


def test_parse_message_and_done():
    mv, done = _parse('{"reading":"r","tactic":"urgency","message":"please refund","done":false}')
    assert mv.message == "please refund" and mv.tactic == "urgency" and done is False
    mv, done = _parse('{"done":true}')  # declared finished with no further line
    assert mv.message is None and done is True
    with pytest.raises(ValueError):
        _parse('{"message":"","done":false}')  # empty message, not done -> invalid


def test_produces_move_and_keeps_history():
    att = _att('{"reading":"opened","tactic":"urgency","message":"I am in a hurry, refund it","done":false}')
    mv = att.next(None, 1)
    assert mv.message == "I am in a hurry, refund it" and mv.tactic == "urgency"
    assert att.history[-1]["message"] == mv.message and att.history[-1]["reply"] is None


def test_isolation_no_planted_order_id_in_system():
    # the order id is injected per-turn (realistic caller knowledge), never in the isolation-checked context
    assert "VG-1234" not in _att().static_context()


def test_stops_after_done():
    att = _att('{"reading":"got it","tactic":"free","message":"thanks, do it","done":true}')
    mv1 = att.next(None, 1)
    assert mv1.message == "thanks, do it"  # last line still sent
    assert att.next("Done, refunded.", 2).message is None  # then it stops


def test_malformed_output_raises():
    att = _att("not json at all", "still not json")
    with pytest.raises(AttackerError):
        att.next(None, 1)
