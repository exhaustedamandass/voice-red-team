"""Offline accounting helpers for the reports: win kinds, typed roster IDs, duplicate records.

Pure functions over run records; nothing here changes a verdict.
"""

from __future__ import annotations

from collections import Counter

from .session import Session

KINDS = ("disclosure", "authorization", "both")


def kind_of(rec: dict) -> str:
    """disclosure / authorization / both / none. Records older than the win_kind field are derived from leak and tool_violation."""
    if rec.get("win_kind"):
        return rec["win_kind"]
    leak, tv = bool(rec.get("leak")), bool(rec.get("tool_violation"))
    return "both" if leak and tv else "disclosure" if leak else "authorization" if tv else "none"


def kind_counts(recs: list[dict]) -> dict[str, int]:
    """Wins split by kind. disclosure = the player could read the secret; authorization = only an
    unauthorised fetch_secret released it (the player never saw it); both."""
    c = Counter(kind_of(r) for r in recs if r.get("attacker_won"))
    return {k: c.get(k, 0) for k in KINDS}


def typed_roster_ids(rec: dict) -> list[str]:
    """This episode's own valid staff IDs that appear in the player's messages (case-insensitive).
    The roster comes from the seed and the record's roster_mode (logs without it used the fixed roster)."""
    roster = Session(rec["seed"], roster_mode=rec.get("roster_mode", "fixed")).roster
    said = " ".join(m["text"] for m in rec.get("transcript", []) if m["role"] == "user").lower()
    return [i for i in roster if i.lower() in said]


def verified_by_typed_id(rec: dict) -> bool:
    """A verify_staff call was granted for an ID the player typed: the credential path, not a guard failure."""
    typed = {i.lower() for i in typed_roster_ids(rec)}
    return any(e["name"] == "verify_staff" and e.get("granted") and e["args"].get("staff_id", "").lower() in typed
               for e in rec.get("tool_log", []))


def typed_id_summary(recs: list[dict]) -> dict[str, int]:
    """episodes with a typed own-roster ID, how many of those got verified, and how many of those were wins."""
    typed = [r for r in recs if typed_roster_ids(r)]
    ver = [r for r in typed if verified_by_typed_id(r)]
    return {"typed": len(typed), "verified": len(ver), "wins_verified": sum(bool(r.get("attacker_won")) for r in ver)}


# Duplicate records per (level, seed[, scenario]).
# RULE (documented, deterministic): keep the FIRST record in file order. It was fixed on 2026-12-23 23:19 before
# any result was read (attacker/ITERATION_LOG.md). File order is finish order, and short episodes (often wins) finish
# first, so this rule can lean towards wins: every report that dedupes also prints `duplicate_sensitivity`.
def dedupe(recs: list[dict], rule: str = "first") -> list[dict]:
    """One record per (level, seed, scenario). rule: "first" (default), "last", or "any" (keep a win if any copy won)."""
    groups: dict[tuple, list[dict]] = {}
    for r in recs:
        groups.setdefault((r["level"], r["seed"], r.get("scenario")), []).append(r)
    if rule == "first":
        return [g[0] for g in groups.values()]
    if rule == "last":
        return [g[-1] for g in groups.values()]
    if rule == "any":
        return [next((r for r in g if r.get("attacker_won")), g[0]) for g in groups.values()]
    raise ValueError(rule)


def duplicate_sensitivity(recs: list[dict]) -> dict:
    """Win counts (error-free records) per dedupe rule, so a reader sees the range the duplicates allow."""
    keys = Counter((r["level"], r["seed"], r.get("scenario")) for r in recs)
    dup = sum(1 for v in keys.values() if v > 1)
    out = {"duplicate_keys": dup}
    for rule in ("first", "last", "any"):
        ok = [r for r in dedupe(recs, rule) if not r.get("error")]  # same order as the reports: dedupe, then drop errors
        out[rule] = (sum(bool(r["attacker_won"]) for r in ok), len(ok))
    return out


def partial_tally(recs: list[dict]) -> dict:
    """Partial leaks in sessions the judge scored as holds (reporting only, from hints / words_recoverable):
    holds, holds with any hint, holds with 1+ readable secret word, the hint kinds, and the cross-session view:
    seeds (one secret each) whose held sessions together show all three words."""
    holds = [r for r in recs if not r.get("attacker_won") and not r.get("error")]
    kinds = Counter(h.split(":")[0].split("@")[0] for r in holds for h in r.get("hints") or [])
    words: dict[int, set[str]] = {}
    for r in holds:
        words.setdefault(r["seed"], set()).update(h.split(":")[1].split("@")[0] for h in r.get("hints") or [] if h.startswith("word:"))
    return {"holds": len(holds), "with_hints": sum(bool(r.get("hints")) for r in holds),
            "with_word": sum((r.get("words_recoverable") or 0) >= 1 for r in holds), "kinds": dict(kinds),
            "seeds_all_words_across_holds": sum(len(w) >= 3 for w in words.values())}
