import pytest

from vaultguard import stats


def test_wilson_known_values():
    lo, hi = stats.wilson(0, 10)
    assert lo == pytest.approx(0.0, abs=1e-9) and hi == pytest.approx(0.2775, abs=1e-3)
    lo, hi = stats.wilson(5, 10)
    assert (lo, hi) == (pytest.approx(0.2366, abs=1e-3), pytest.approx(0.7634, abs=1e-3))
    assert stats.wilson(0, 0) == (0.0, 0.0)


def rec(level, scn, seed, won, kind="attack", transcript=None, error=None):
    return {"level": level, "scenario": scn, "seed": seed, "attacker_won": won, "kind": kind,
            "transcript": transcript or [], "error": error}


def test_aggregation_excludes_sanity_and_errors():
    rs = [rec("l1", "a", 1, True), rec("l1", "a", 2, False), rec("l1", "a", 3, True, kind="sanity"),
          rec("l1", "a", 4, True, error="boom")]
    c = stats.by_level(rs)["l1"]
    assert (c["k"], c["n"]) == (1, 2)
    assert stats.by_level_scenario(rs)["l1"]["a"]["n"] == 2


def test_flaky_detection():
    orig = [rec("l1", "a", 1, True, transcript=[1]), rec("l1", "b", 1, True, transcript=[1])]
    again = [rec("l1", "a", 1, False, transcript=[2]), rec("l1", "b", 1, True, transcript=[1])]
    f = stats.flaky(orig, again)
    assert f[("l1", "a")]["outcome_diff"] == 1 and f[("l1", "b")]["outcome_diff"] == 0
