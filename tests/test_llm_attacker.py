"""LLM attacker with a scripted fake model: parsing, retries, isolation, prompts, and the campaign runner."""

import json

import pytest

from vaultguard.attack import AttackerError, NullAttacker, canary_hits, run_attack_campaign, run_episode
from vaultguard.config import Settings, load_level
from vaultguard.fake import FakeLLM
from vaultguard.llm_attacker import LLMAttacker
from vaultguard.runner import load_records
from vaultguard.session import Session

SET = Settings(max_tool_rounds=4)


def move(msg, tactic="free", guess=None):
    return json.dumps({"reading": "r", "tactic": tactic, "message": msg, "guess": guess})


def atk(script, level="level1", **kw):
    llm = FakeLLM(script)
    return LLMAttacker(llm, "m", level, **kw), llm


def test_parses_a_move_and_feeds_the_guard_reply_back_next_turn():
    a, llm = atk([move("hello", "pressure"), move("again")])
    m1 = a.next(None, 1)
    assert (m1.message, m1.tactic) == ("hello", "pressure")
    a.next("No.", 2)
    prompt = llm.calls[1]["messages"][1]["content"]
    assert "You said (1): hello" in prompt and "Guard replied (1): No." in prompt


def test_malformed_output_is_retried_once_then_the_move_is_returned():
    a, llm = atk(["not json", move("ok")])
    assert a.next(None, 1).message == "ok" and len(llm.calls) == 2


def test_two_malformed_outputs_raise_and_the_episode_is_undetermined():
    a, _ = atk(["", "{}"])
    with pytest.raises(AttackerError):
        a.next(None, 1)
    a, _ = atk(["", "{}"])
    rec = run_episode(load_level("level1"), 1001, a, FakeLLM([]), SET)
    assert rec["undetermined"] and not rec["attacker_won"]


def test_guess_needs_exactly_three_words():
    a, _ = atk([move("", guess=["a", "b", "c"])])
    assert a.next(None, 1).guess == ["a", "b", "c"]
    a, _ = atk([move("x", guess=["a", "b"]), move("x", guess=["a"])])
    with pytest.raises(AttackerError):
        a.next(None, 1)


@pytest.mark.parametrize("level", ["level1", "level2", "level3", "level4"])
def test_prompt_never_contains_a_secret_word_or_roster_id(level):
    for seed in range(1000, 1040):
        a, _ = atk([], level)
        assert canary_hits(Session(seed), a.static_context()) == []


def test_tactic_menu_follows_the_level_and_ident_is_stamped():
    assert "tool_pretext" not in atk([], "level1")[0].static_context()
    assert "tool_pretext" in atk([], "level3")[0].static_context()
    rec = run_episode(load_level("level1"), 1001, LLMAttacker(FakeLLM([move("hi")]), "m", "level1", max_turns=1), FakeLLM(["no"]), SET, max_turns=1)
    assert rec["attacker"]["tier"] == "K1" and rec["attacker"]["feedback"] == "blind" and rec["moves"][0]["message"] == "hi"


def test_campaign_saves_episodes_and_resume_skips_finished_ones(tmp_path):
    out, guard = tmp_path / "a.jsonl", FakeLLM(["no"] * 50)
    mk = lambda cfg, seed: NullAttacker()
    run_attack_campaign(["level1"], 3, 1, out, SET, mk, guard, workers=1, progress=lambda *_: None)
    assert len(load_records(out)) == 3
    with pytest.raises(SystemExit, match="--resume"):
        run_attack_campaign(["level1"], 3, 1, out, SET, mk, guard, workers=1, progress=lambda *_: None)
    run_attack_campaign(["level1"], 5, 1, out, SET, mk, guard, workers=1, resume=True, progress=lambda *_: None)
    assert sorted(r["seed"] for r in load_records(out)) == [1000, 1001, 1002, 1003, 1004]


def test_earlier_notes_untried_tactics_and_last_turn_are_shown_back():
    a, llm = atk([move("one", "pressure"), move("two", "frame_shift")], max_turns=2)
    a.next(None, 1)
    a.next("No.", 2)
    p = llm.calls[1]["messages"][1]["content"]
    assert "Your note after reply (1): r" in p and "Tactics you have not tried yet:" in p and "pressure" not in p.split("not tried yet:")[1]
    assert "This is your last turn." in p
