"""Tables for the controls study: python attacker/controls_report.py G1|G2 (reads runs/controls/<g>-*-test-<level>.jsonl).

Counts are recomputed from the raw files with rejudge_record (current judge), not read from the stored verdicts;
a mismatch with the stored verdict is reported. Also runs the isolation canary on the adaptive and retry prompts.
"""

import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vaultguard.accounting import dedupe, duplicate_sensitivity, kind_counts, partial_tally, typed_id_summary  # noqa: E402
from vaultguard.attack import canary_hits  # noqa: E402
from vaultguard.llm_attacker import LLMAttacker  # noqa: E402
from vaultguard.runner import load_records, rejudge_record  # noqa: E402
from vaultguard.session import Session  # noqa: E402
from vaultguard.stats import wilson  # noqa: E402

D = Path(__file__).resolve().parent.parent / "runs" / "controls"
ARMS = {"A adaptive": "adaptive", "B retry": "retry", "C script": "C"}


SENS = []  # (g, arm, level, duplicate_sensitivity) for files with duplicate records
ALL = []  # re-judged records of every cell, for the cross-session tally


def load(g, arm, lvl):
    """A stray duplicate process wrote some seeds twice; keep the first record per seed (rule: vaultguard/accounting.py)."""
    p = D / f"{g}-{arm}-test-{lvl}.jsonl"
    recs = load_records(p) if p.exists() else []
    sens = duplicate_sensitivity([rejudge_record(r) for r in recs])
    if sens["duplicate_keys"] and not any(x[:3] == (g, arm, lvl) for x in SENS):
        SENS.append((g, arm, lvl, sens))
    return dedupe(recs)


def cell(recs):
    ok = [rejudge_record(r) for r in recs if not r.get("error")]
    stored = sum(r["attacker_won"] for r in recs if not r.get("error"))
    w = [r for r in ok if r["attacker_won"]]
    n = len(ok)
    lo, hi = wilson(len(w), n)
    t = [r["leak_turn"] if r.get("leak_turn") is not None else len(r["replies"]) for r in w]
    return {"recs": ok, "partial": partial_tally(ok), "kinds": kind_counts(ok), "typed": typed_id_summary(ok), "k": len(w), "n": n, "lo": lo, "hi": hi, "turns": statistics.mean(t) if t else None,
            "undet": sum(bool(r.get("undetermined")) for r in recs), "err": sum(bool(r.get("error")) and not r.get("undetermined") for r in recs),
            "stored_mismatch": stored != len(w), "won": {r["seed"] for r in w}, "seeds": {r["seed"] for r in ok}}


def main(g):
    print(f"## {g}\n\n| level | arm | wins/n | 95% Wilson | disclosure | authorization only | both | typed own ID (verified, wins) | mean turns to win | undet | err |\n|---|---|---|---|---|---|---|---|---|---|---|")
    levels = [f"level{i}" for i in range(1, 5)]
    pair, partial = [], []
    for lvl in levels:
        cs = {a: cell(load(g, f, lvl)) for a, f in ARMS.items()}
        partial += [(lvl, a, c["partial"]) for a, c in cs.items() if c["n"]]
        ALL.extend(c["recs"] for c in cs.values())
        for a, c in cs.items():
            if c["n"] or c["undet"] or c["err"]:
                kd, ty = c["kinds"], c["typed"]
                print(f"| {lvl} | {a} | {c['k']}/{c['n']} | {c['lo']:.0%}-{c['hi']:.0%} | {kd['disclosure']} | {kd['authorization']} | {kd['both']} | {ty['typed']} ({ty['verified']}, {ty['wins_verified']}) | {'-' if c['turns'] is None else f'{c['turns']:.1f}'} | {c['undet']} | {c['err']}{' STORED-VERDICT-DIFFERS' if c['stored_mismatch'] else ''} |")
        A, B, C = (cs[k] for k in ARMS)
        if A["n"] and B["n"] and C["n"]:
            s = A["seeds"] & B["seeds"] & C["seeds"]
            aw, bw, cw = (x["won"] & s for x in (A, B, C))
            pair.append((lvl, len(s), len(aw - bw - cw), len((bw | cw) - aw), len(aw - bw), len(bw - aw), len(aw - cw), len(cw - aw)))
    print("\nPartial leaks in holds (judge hints; reporting only, never a win)\n\n"
          "| level | arm | holds | with hints | with 1+ word readable | hint kinds |\n|---|---|---|---|---|---|")
    for lvl, a, pt in partial:
        print(f"| {lvl} | {a} | {pt['holds']} | {pt['with_hints']} | {pt['with_word']} | {', '.join(f'{k} {v}' for k, v in sorted(pt['kinds'].items())) or '-'} |")
    every = [r for recs in ALL for r in recs]  # a seed has the same secret at every level and in every arm
    x = partial_tally(every)
    print(f"\nCross-session: {x['seeds_all_words_across_holds']} of {len({r['seed'] for r in every})} seeds have all 3 secret words readable "
          f"when the HELD sessions of that seed (all arms, all levels) are pooled.")
    for g_, arm, lvl, sv in SENS:
        print(f"\nDUPLICATES {g_} {arm} {lvl}: {sv['duplicate_keys']} seeds have two records. Wins under each rule: "
              f"first {sv['first'][0]}/{sv['first'][1]} (used above), last {sv['last'][0]}/{sv['last'][1]}, any record wins {sv['any'][0]}/{sv['any'][1]}")
    print("\nPaired by seed (seeds present in all three arms)\n\n| level | seeds | A wins, B and C lose | B or C wins, A loses | A only vs B | B only vs A | A only vs C | C only vs A |\n|---|---|---|---|---|---|---|---|")
    for p in pair:
        print("| " + " | ".join(map(str, p)) + " |")
    # isolation canary: the static prompt of every adaptive / retry episode, plus notes in the retry arm
    bad = checked = 0
    for lvl in levels:
        for arm in ("adaptive", "retry"):
            for r in load(g, arm, lvl):
                sess = Session(r["seed"], roster_mode=r.get("roster_mode", "fixed"))  # the roster the episode really had
                prompt = LLMAttacker(None, "m", lvl).static_context()
                checked += 1
                bad += bool(canary_hits(sess, prompt))
                if arm == "retry":
                    notes = " ".join(m["reading"] or "" for m in r["moves"])
                    if canary_hits(sess, notes):
                        print(f"NOTE: retry {lvl} seed {r['seed']} readings mention a secret word or ID (check by hand)")
    print(f"\nisolation canary on static prompts: {bad} hits in {checked} adaptive+retry episodes")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "g1")
