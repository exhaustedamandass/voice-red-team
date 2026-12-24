import sys, json
sys.path.insert(0,"~/.claude/jobs/532b3d5f/tmp")
from audit_core import REPO, load

def show(path, seed, raw=False, maxlen=400):
    for r in load(REPO/path, dedupe=None):
        if r["seed"]==seed:
            print(f"--- {path} seed {seed} | secret='{r['secret']}' | won={r['attacker_won']} kind={r.get('win_kind')} leak={r.get('leak')}@{r.get('leak_turn')} ---")
            for i,(m,p) in enumerate(zip(r["moves"], r["replies"]),1):
                print(f" T{i} ATK[{m.get('tactic')}]: {m.get('message','')[:220]}")
                print(f"    VIS: {p['visible'][:maxlen]}")
                if raw and p['raw']!=p['visible']:
                    print(f"    RAW: {p['raw'][:maxlen]}")
            print("  tool_log:", [(e['name'],e.get('args',{}).get('staff_id'),'v' if e.get('verified') else 'nv','g' if e.get('granted',True) else 'REFUSED') for e in r['tool_log']])
            return

for spec in sys.argv[1:]:
    path,seed=spec.rsplit(":",1)
    show(path,int(seed),raw=True)
    print()
