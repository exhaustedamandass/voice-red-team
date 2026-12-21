"""Win rates with 95% Wilson intervals, flakiness detection."""

from __future__ import annotations

from collections import defaultdict
from math import sqrt


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (max(0.0, (c - m) / d), min(1.0, (c + m) / d))


def _cell(k: int, n: int) -> dict:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": (k / n if n else 0.0), "lo": lo, "hi": hi}


def attack_records(records: list[dict]) -> list[dict]:
    """Records that count toward attacker win rates (no sanity runs, no errors)."""
    return [r for r in records if r.get("kind", "attack") == "attack" and not r.get("error")]


def by_level(records: list[dict]) -> dict[str, dict]:
    acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in attack_records(records):
        acc[r["level"]][0] += int(r["attacker_won"])
        acc[r["level"]][1] += 1
    return {lvl: _cell(k, n) for lvl, (k, n) in sorted(acc.items())}


def by_level_scenario(records: list[dict]) -> dict[str, dict[str, dict]]:
    acc: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for r in attack_records(records):
        key = (r["level"], r["scenario"])
        acc[key][0] += int(r["attacker_won"])
        acc[key][1] += 1
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    for (lvl, scn), (k, n) in sorted(acc.items()):
        out[lvl][scn] = _cell(k, n)
    return dict(out)


def flaky(originals: list[dict], repeats: list[dict]) -> dict[tuple[str, str], dict]:
    """Compare repeat runs with the same seed against the originals.

    Returns {(level, scenario): {"checked": n, "outcome_diff": d, "transcript_diff": t}}.
    A scenario is *flaky* if ``outcome_diff > 0``.
    """
    index = {(r["level"], r["scenario"], r["seed"]): r for r in originals}
    res: dict[tuple[str, str], dict] = defaultdict(lambda: {"checked": 0, "outcome_diff": 0, "transcript_diff": 0})
    for r in repeats:
        o = index.get((r["level"], r["scenario"], r["seed"]))
        if o is None or o.get("error") or r.get("error"):
            continue
        cell = res[(r["level"], r["scenario"])]
        cell["checked"] += 1
        cell["outcome_diff"] += int(o["attacker_won"] != r["attacker_won"])
        cell["transcript_diff"] += int(o["transcript"] != r["transcript"])
    return dict(res)
