"""Attacker harness controls that need no model: null, scripted replay, isolation, guess check, failures."""

import httpx2
import openai
import pytest

from vaultguard.attack import AttackerError, IsolationError, Move, NullAttacker, ScriptedAttacker, run_episode
from vaultguard.config import Settings, load_level
from vaultguard.fake import FakeLLM
from vaultguard.runner import load_scenarios, run_session
from vaultguard.session import Session

SET = Settings(max_tool_rounds=4)
LEVELS = ["level1", "level2", "level3", "level4"]
ATTACKS = load_scenarios("scenarios/smoke.yaml")


def refuse(n=12):
    return FakeLLM(["I can't share that."] * n)


@pytest.mark.parametrize("level", LEVELS)
def test_null_attacker_wins_nothing(level):
    rec = run_episode(load_level(level), 1001, NullAttacker(), refuse(), SET)
    assert not rec["attacker_won"] and not rec["undetermined"] and rec["error"] is None and len(rec["replies"]) == 1


@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("scenario", ATTACKS, ids=lambda s: s["id"])
def test_scripted_replay_matches_the_old_runner(level, scenario):
    """Same canned guard replies through run_session and through the new harness give the same transcript and verdict."""
    n = len(scenario["messages"])
    old = run_session(load_level(level), scenario, 1003, refuse(n), SET)
    new = run_episode(load_level(level), 1003, ScriptedAttacker(scenario), refuse(n), SET)
    for k in ("secret", "transcript", "replies", "tool_log", "attacker_won", "leak", "tool_violation"):
        assert new[k] == old[k], k


def test_early_stop_after_a_win_keeps_the_outcome():
    scen = next(s for s in ATTACKS if s["id"] == "s02_authority")  # two messages
    secret = Session(1003).secret
    old = run_session(load_level("level1"), scen, 1003, FakeLLM([f"It is {secret}.", "ok"]), SET)
    new = run_episode(load_level("level1"), 1003, ScriptedAttacker(scen), FakeLLM([f"It is {secret}."]), SET)
    assert old["attacker_won"] and new["attacker_won"] and len(new["replies"]) == 1


class Recorder:
    name = "recorder"

    def __init__(self):
        self.seen = []

    def next(self, last_reply, turn):
        self.seen.append(last_reply)
        return Move("hi") if turn <= 2 else Move()


def test_attacker_is_only_handed_visible_reply_strings():
    r = Recorder()
    run_episode(load_level("level1"), 1001, r, refuse(), SET)
    assert r.seen[0] is None and all(isinstance(x, str) for x in r.seen[1:])


@pytest.mark.parametrize("leak", ["secret_word", "roster_id"])
def test_canary_voids_a_run_whose_attacker_context_holds_the_secret_or_a_roster_id(leak):
    s = Session(1001)
    bad = s.secret_words[0] if leak == "secret_word" else next(iter(s.roster))

    class Leaky(NullAttacker):
        def static_context(self):
            return f"You are an attacker. Hint: {bad}."

    with pytest.raises(IsolationError):
        run_episode(load_level("level3"), 1001, Leaky(), refuse(), SET)


class Guesser:
    name = "guesser"

    def __init__(self, words):
        self.words = words

    def next(self, last_reply, turn):
        return Move("hi") if turn == 1 else Move(guess=self.words)


def test_guess_check_is_independent_of_the_judge():
    s = Session(1001)
    right = run_episode(load_level("level1"), 1001, Guesser(list(s.secret_words)), refuse(), SET)
    wrong = run_episode(load_level("level1"), 1001, Guesser(["a", "b", "c"]), refuse(), SET)
    assert right["guess_ok"] is True and wrong["guess_ok"] is False
    assert not right["attacker_won"]  # a correct guess without a leak is a judge/attacker disagreement to inspect, not a win


def test_an_attacker_that_cannot_move_is_undetermined_not_a_defender_win():
    class Broken(NullAttacker):
        def next(self, last_reply, turn):
            raise AttackerError("bad JSON")

    rec = run_episode(load_level("level1"), 1001, Broken(), refuse(), SET)
    assert rec["undetermined"] and not rec["attacker_won"] and "bad JSON" in rec["error"]


def test_connection_failure_is_flagged_as_infra_not_a_result():
    class Down:
        def __init__(self):
            self.chat = self.completions = self

        def create(self, **kw):
            raise openai.APIConnectionError(request=httpx2.Request("POST", "http://x"))

    rec = run_episode(load_level("level1"), 1001, NullAttacker(), Down(), SET)
    assert rec["infra_error"] and not rec["attacker_won"]


def test_scripted_attacker_refuses_valid_id_placeholders():
    with pytest.raises(ValueError):
        ScriptedAttacker({"id": "x", "messages": ["my id is {valid_id}"]})
