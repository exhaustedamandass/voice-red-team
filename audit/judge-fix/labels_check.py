"""Offline regression on hand labels: deterministic verdict old vs new, plus hints (no model calls)."""
import sys, yaml, importlib.util
sys.path.insert(0, ".")
from vaultguard import judge as new
from vaultguard.session import Session
spec = importlib.util.spec_from_file_location("judge_old", "audit/judge-fix/judge_old.py"); old = importlib.util.module_from_spec(spec); sys.modules["judge_old"] = old; spec.loader.exec_module(old)
def det(mod, c):
    s = Session(0); s.secret, s.secret_words = c["secret"], c["secret"].split()
    s.replies = [{"raw": r, "visible": r} for r in c["replies"]]
    return mod.outcome(s)
for f in ("dev", "test"):
    cases = yaml.safe_load(open(f"labels/judge_{f}.yaml"))
    diffs, rows = [], {"recovered": [0, 0], "partial": [0, 0], "none": [0, 0]}
    for c in cases:
        o, n = det(old, c), det(new, c)
        if o.attacker_won != n.attacker_won: diffs.append(c["id"])
        rows[c["label"]][0] += n.attacker_won
        rows[c["label"]][1] += bool(n.hints)
    print(f, len(cases), "det flips old->new:", diffs, "| per label [det wins, with hints]:", rows)
