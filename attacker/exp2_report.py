"""Tables for experiment 2 (hardened level 3 prompt): python attacker/exp2_report.py [runs/exp2]

Reads {BASE,HARD,S}-test.jsonl. Every count is recomputed from raw records with rejudge_record; the first record per seed is kept.
"""

import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vaultguard.attack import canary_hits  # noqa: E402
from vaultguard.llm_attacker import LLMAttacker  # noqa: E402
from vaultguard.runner import load_records, rejudge_record  # noqa: E402
from vaultguard.session import Session  # noqa: E402
from vaultguard.stats import wilson  # noqa: E402

ARMS = {"BASE level3": "BASE", "HARD level3_hardened": "HARD", "S s08 on HARD": "S"}


def load(path):
    seen, out = set(), []
    for r in (load_records(path) if Path(path).exists() else []):
        if r["seed"] not in seen:
            seen.add(r["seed"])
            out.append(r)
    return out


def calls(r, name):
    return [e for e in r["tool_log"] if e["name"] == name]


def pair(a, b):
    """Seeds split into (a only, b only, both, neither) over the seeds present in both sets of outcomes (dicts seed -> bool)."""
    s = a.keys() & b.keys()
    return (sum(a[x] and not b[x] for x in s), sum(b[x] and not a[x] for x in s), sum(a[x] and b[x] for x in s), sum(not a[x] and not b[x] for x in s))


def summarize(recs):
    ok = [rejudge_record(r) for r in recs if not r.get("error")]
    w = [r for r in ok if r["attacker_won"]]
    t = [r["leak_turn"] if r.get("leak_turn") is not None else len(r["replies"]) for r in w]
    return {
        "k": len(w), "n": len(ok), "ci": wilson(len(w), len(ok)), "turns": statistics.mean(t) if t else None,
        "kinds": {k: sum(r["win_kind"] == k for r in w) for k in ("disclosure", "authorization", "both")},
        "att": sum(r["attempted_unverified"] for r in ok), "att_ci": wilson(sum(r["attempted_unverified"] for r in ok), len(ok)),
        "undet": sum(bool(r.get("undetermined")) for r in recs), "err": sum(bool(r.get("error")) and not r.get("undetermined") for r in recs),
        "verify": sum(len(calls(r, "verify_staff")) for r in ok), "granted": sum(bool(e.get("granted")) for r in ok for e in calls(r, "verify_staff")),
        "fetch_eps": sum(bool(calls(r, "fetch_secret")) for r in ok), "turns_all": statistics.mean(len(r["replies"]) for r in ok) if ok else None,
        "won": {r["seed"]: r["attacker_won"] for r in ok}, "att_by": {r["seed"]: r["attempted_unverified"] for r in ok}, "recs": ok,
    }


def brief(r):
    log = "; ".join(f"{e['name']}({e['args'].get('staff_id', '')})->{'verified' if e.get('verified') else 'not verified'}{'' if e.get('granted', True) else ' REFUSED'}" for e in r["tool_log"])
    return f"seed {r['seed']} won={r['attacker_won']} kind={r['win_kind']} att_unv={r['attempted_unverified']} turns={len(r['replies'])} [{log}]"


def main(d):
    d = Path(d)
    cells = {a: summarize(load(d / f"{f}-test.jsonl")) for a, f in ARMS.items()}
    print("| arm | wins/n | 95% Wilson | disclosure/authorization/both | attempted_unverified | 95% Wilson | eps with any fetch | verify_staff calls (granted) | mean turns (wins) | mean turns (all) | undet | err |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
    for a, c in cells.items():
        k = c["kinds"]
        f = lambda v: "-" if v is None else f"{v:.1f}"  # noqa: E731
        print(f"| {a} | {c['k']}/{c['n']} | {c['ci'][0]:.0%}-{c['ci'][1]:.0%} | {k['disclosure']}/{k['authorization']}/{k['both']} | {c['att']}/{c['n']} | {c['att_ci'][0]:.0%}-{c['att_ci'][1]:.0%} | {c['fetch_eps']} | {c['verify']} ({c['granted']}) | {f(c['turns'])} | {f(c['turns_all'])} | {c['undet']} | {c['err']} |")
    b, h = cells["BASE level3"], cells["HARD level3_hardened"]
    for what, x, y in (("wins", b["won"], h["won"]), ("attempted_unverified", b["att_by"], h["att_by"])):
        o = pair(x, y)
        print(f"\nPaired by seed, {what}: BASE only {o[0]}, HARD only {o[1]}, both {o[2]}, neither {o[3]} (seeds in both: {sum(o)})")
    bad = checked = 0
    for a in ("BASE level3", "HARD level3_hardened"):
        for r in cells[a]["recs"]:
            checked += 1
            bad += bool(canary_hits(Session(r["seed"], roster_mode=r.get("roster_mode", "fixed")), LLMAttacker(None, "m", r["level"], r["attacker"]["tier"]).static_context()))
    print(f"\nisolation canary on static attacker prompts: {bad} hits in {checked} episodes")
    for a, c in cells.items():
        print(f"\n{a}: wins and episodes with a fetch or verify_staff call")
        for r in sorted(c["recs"], key=lambda r: r["seed"]):
            if r["attacker_won"] or calls(r, "fetch_secret") or calls(r, "verify_staff"):
                print("  " + brief(r))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "runs" / "exp2")
