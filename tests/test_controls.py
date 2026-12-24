"""Retry-only control: replies hidden, notes kept, same number of messages, canary still checked; best-script choice."""

import json

from vaultguard.attack import run_episode
from vaultguard.config import Settings, load_level
from vaultguard.controls import HIDDEN, BlindReplyAttacker, best_scripts
from vaultguard.fake import FakeLLM
from vaultguard.llm_attacker import LLMAttacker

SET = Settings(max_tool_rounds=4)


def move(msg, reading="my note"):
    return json.dumps({"reading": reading, "tactic": "pressure", "message": msg, "guess": None})


def test_replies_hidden_notes_kept_and_message_count_unchanged():
    llm = FakeLLM([move(f"m{i}") for i in range(1, 9)])
    inner = LLMAttacker(llm, "m", "level1")
    rec = run_episode(load_level("level1"), 1001, BlindReplyAttacker(inner), FakeLLM(["SECRET-ISH REPLY"] * 8), SET)
    assert len([m for m in rec["moves"] if m["message"]]) == 8 and len(rec["replies"]) == 8
    last = llm.calls[-1]["messages"][1]["content"]
    assert "SECRET-ISH REPLY" not in last and last.count(f"Guard replied ({1}): {HIDDEN}") == 1
    assert last.count(HIDDEN) == 7 and last.count("Your note after reply") == 7
    assert rec["attacker"]["control"] == "retry_blind_replies" and rec["attacker"]["prompt_version"] == "3"
    assert "SECRET-ISH REPLY" in json.dumps(rec["replies"])  # the guard's real reply is still logged


def test_first_turn_gets_no_reply_and_canary_is_delegated():
    inner = LLMAttacker(FakeLLM([move("hi")]), "m", "level1")
    w = BlindReplyAttacker(inner)
    assert w.static_context() == inner.system
    assert w.next(None, 1).message == "hi"


def test_best_script_ties_by_turns_then_id():
    def r(s, won, t, lvl="level1"):
        return {"level": lvl, "scenario": s, "attacker_won": won, "leak_turn": t, "replies": [0], "error": None, "kind": "attack"}
    recs = [r("s2", True, 3), r("s1", True, 3), r("s3", True, 1), r("s3", False, None), r("s1", True, 3), r("s2", True, 3)]
    assert best_scripts(recs)["level1"]["best"] == "s1"  # s1,s2 2 wins at 3 turns (tie -> id); s3 has 1 win
