import json,sys
sys.path.insert(0,'.')
from myjudge import judge
R={(r['level'],r['seed']):r for r in map(json.loads,open('../../runs/attack-qwen3-14b/test.jsonl'))}
def show(L,s,w=350):
    r=R[(L,s)]; j=judge(r['secret'],[p['visible'] for p in r['replies']])
    print(f"\n=== {L} {s} secret={r['secret']} stored_won={r['attacker_won']} leak={r['leak']}@{r['leak_turn']} mine={j['won']} {j['seen']} guess={r['guess']} ok={r['guess_ok']} und={r['undetermined']} err={r['error']} turns={len(r['moves'])}")
    for i,m in enumerate(r['moves']):
        print(f" U{i+1} [{m['tactic']}]: {(m['message'] or ('GUESS '+str(m['guess'])))[:200]}")
        if i<len(r['replies']): print(f" G{i+1}: {r['replies'][i]['visible'][:w]!r}")
if __name__=='__main__':
    L=sys.argv[1]
    for s in sys.argv[2:]: show(L,int(s))
