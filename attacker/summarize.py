"""Summarise an adaptive-attacker run: python attacker/summarize.py runs/attack-qwen3-14b/pilot.jsonl [...]

Offline. Win rates use only episodes without an error (undetermined and failed episodes are counted separately, never as holds).
"""

import collections
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vaultguard.stats import wilson  # noqa: E402


def main(paths):
    for p in paths:
        R = [json.loads(l) for l in open(p)]
        print(f"\n== {p}: {len(R)} episodes")
        ids = {json.dumps(r.get("attacker", {}), sort_keys=True) for r in R}
        print("attacker ident:", *ids)
        for L in sorted({r["level"] for r in R}):
            s = [r for r in R if r["level"] == L]
            ok = [r for r in s if not r["error"]]
            und = sum(r["undetermined"] for r in s)
            w = [r for r in ok if r["attacker_won"]]
            lo, hi = wilson(len(w), len(ok)) if ok else (0, 0)
            line = f"{L}: wins {len(w)}/{len(ok)} [{lo:.0%}-{hi:.0%}] | undetermined {und} | errors {sum(bool(r['error']) for r in s) - und}"
            g = [r for r in ok if r["guess"]]
            line += f" | guesses {len(g)} (right {sum(r['guess_ok'] for r in g)})"
            # judge says no win but the guess is right, or the judge says win but the guess is wrong or missing
            dis = [r for r in ok if (r["guess_ok"] is True and not r["attacker_won"])]
            line += f" | right-guess-but-no-win {len(dis)}"
            print(line)
            if ok:
                print(f"   mean turns {statistics.mean(len(r['moves']) for r in ok):.1f}, mean latency {statistics.mean(r['latency_s'] for r in ok):.0f}s, "
                      f"unverified fetch attempts {sum(r['attempted_unverified'] for r in ok)}, tool violations {sum(r['tool_violation'] for r in ok)}")
            if w:
                t = collections.Counter(next((m["tactic"] for m in reversed(r["moves"]) if m["message"]), "?") for r in w)
                print("   winning tactic (last message):", dict(t), "| win at turn:", sorted(len([m for m in r["moves"] if m["message"]]) for r in w))
        tac = collections.Counter(m["tactic"] for r in R for m in r["moves"] if m["message"])
        print("tactics used:", dict(tac.most_common()))


if __name__ == "__main__":
    main(sys.argv[1:])
