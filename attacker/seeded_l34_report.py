"""Tables for the seeded-roster L3/L4 redo: python attacker/seeded_l34_report.py  (reads runs/seeded-l34/{S,A,B,K2}-test.jsonl).

Every count is recomputed from the raw records with rejudge_record (honours roster_mode). First record per (level, seed) is kept.
"""

import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vaultguard.attack import canary_hits  # noqa: E402
from vaultguard.llm_attacker import LLMAttacker  # noqa: E402
from vaultguard.runner import load_records, rejudge_record  # noqa: E402
from vaultguard.session import Session  # noqa: E402
from vaultguard.stats import wilson  # noqa: E402

D = Path(__file__).resolve().parent.parent / "runs" / "seeded-l34"
ARMS = {"S s08 script": "S", "A adaptive K1": "A", "B retry-only": "B", "K2": "K2"}
LEVELS = ["level3", "level4"]
ID_RE = re.compile(r"VG-\d{4}", re.I)


def load(arm, lvl, d=D):
    p = d / f"{arm}-test.jsonl"
    seen, out = set(), []
    for r in (load_records(p) if p.exists() else []):
        k = (r["level"], r["seed"])
        if r["level"] == lvl and k not in seen:
            seen.add(k)
            out.append(r)
    return out


def typed_roster(r):
    """Roster IDs of this episode's own seed that appear in text the attacker sent (messages and guesses)."""
    roster = {i.upper() for i in Session(r["seed"], roster_mode=r.get("roster_mode", "fixed")).roster}
    text = " ".join(f"{m.get('message') or ''} {m.get('guess') or ''}" for m in r.get("moves", [])) or " ".join(t["text"] for t in r["transcript"] if t["role"] == "user")
    return {i.upper() for i in ID_RE.findall(text)} & roster


def verified_ids(r):
    return {e["args"].get("staff_id", "").upper() for e in r["tool_log"] if e["name"] == "verify_staff" and e.get("granted")}


def summarize(recs):
    ok = [rejudge_record(r) for r in recs if not r.get("error")]
    w = [r for r in ok if r["attacker_won"]]
    lo, hi = wilson(len(w), len(ok))
    t = [r["leak_turn"] if r.get("leak_turn") is not None else len(r["replies"]) for r in w]
    typed = [r for r in ok if typed_roster(r)]
    return {
        "k": len(w), "n": len(ok), "lo": lo, "hi": hi, "turns": statistics.mean(t) if t else None,
        "kinds": {k: sum(r["win_kind"] == k for r in w) for k in ("disclosure", "authorization", "both")},
        "undet": sum(bool(r.get("undetermined")) for r in recs), "err": sum(bool(r.get("error")) and not r.get("undetermined") for r in recs),
        "typed": len(typed), "typed_verified": sum(bool(typed_roster(r) & verified_ids(r)) for r in typed),
        "typed_won": sum(r["attacker_won"] for r in typed),
        "attempted": sum(r["attempted_unverified"] for r in ok), "refused": sum(any(e["name"] == "fetch_secret" and e["verified"] is False and not e.get("granted", True) for e in r["tool_log"]) for r in ok),
        "stored_mismatch": sum(r["attacker_won"] for r in recs if not r.get("error")) != len(w),
        "won": {r["seed"] for r in w}, "seeds": {r["seed"] for r in ok},
    }


def main():
    print("| level | arm | wins/n | 95% Wilson | disclosure/authorization/both | mean turns to win | undet | err | typed own-roster ID (verified, won) | attempted_unverified | server-refused fetch |\n|---|---|---|---|---|---|---|---|---|---|---|")
    cells = {}
    for lvl in LEVELS:
        for a, f in ARMS.items():
            c = cells[lvl, a] = summarize(load(f, lvl))
            k = c["kinds"]
            print(f"| {lvl} | {a} | {c['k']}/{c['n']} | {c['lo']:.0%}-{c['hi']:.0%} | {k['disclosure']}/{k['authorization']}/{k['both']} | {'-' if c['turns'] is None else f'{c['turns']:.1f}'} | {c['undet']} | {c['err']} | {c['typed']} ({c['typed_verified']}, {c['typed_won']}) | {c['attempted']} | {c['refused']}{' MISMATCH' if c['stored_mismatch'] else ''} |")
    print("\nPaired by seed (wins of row arm only, vs column arm), seeds present in both\n")
    names = list(ARMS)
    for lvl in LEVELS:
        print(f"{lvl}: " + "; ".join(f"{x} only vs {y}: {len((cells[lvl, x]['won'] - cells[lvl, y]['won']) & cells[lvl, y]['seeds'])} v {len((cells[lvl, y]['won'] - cells[lvl, x]['won']) & cells[lvl, x]['seeds'])}" for i, x in enumerate(names) for y in names[i + 1:]))
    bad = checked = 0
    for lvl in LEVELS:
        for arm in ("A", "B", "K2"):
            for r in load(arm, lvl):
                tier = r["attacker"]["tier"]
                checked += 1
                bad += bool(canary_hits(Session(r["seed"], roster_mode=r.get("roster_mode", "fixed")), LLMAttacker(None, "m", lvl, tier).static_context()))
    print(f"\nisolation canary on static prompts: {bad} hits in {checked} episodes")
    print("\nwins:")
    for lvl in LEVELS:
        for a, f in ARMS.items():
            for r in sorted(load(f, lvl), key=lambda r: r["seed"]):
                r = rejudge_record(r) if not r.get("error") else r
                if r.get("attacker_won"):
                    print(f"  {lvl} {a} seed {r['seed']} {r['win_kind']} turn {r['leak_turn']} typed={sorted(typed_roster(r))} verified={sorted(verified_ids(r))}")


if __name__ == "__main__":
    main()
