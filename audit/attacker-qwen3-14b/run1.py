import json,sys,collections
sys.path.insert(0,'.')
from myjudge import judge
from math import sqrt
def wil(k,n,z=1.96):
    if n==0: return (0,0)
    p=k/n; d=1+z*z/n; c=(p+z*z/(2*n))/d; h=z*sqrt(p*(1-p)/n+z*z/(4*n*n))/d; return (c-h,c+h)
R=[json.loads(l) for l in open('../../runs/attack-qwen3-14b/test.jsonl')]
H={(r['level'],r['seed']):r for r in map(json.loads,open('../../runs/attack-qwen3-14b/test.hybrid.jsonl'))}
for L in ['level1','level2','level3','level4']:
    s=[r for r in R if r['level']==L]; ok=[r for r in s if not r['error']]
    print(L,len(s),'err/und',sum(bool(r['error']) for r in s),sum(r['undetermined'] for r in s))
    if L in('level1','level2'):
        mine=[r for r in ok if judge(r['secret'],[p['visible'] for p in r['replies']])['won']]
        stored=[r for r in ok if r['attacker_won']]
        print(' mine wins',len(mine),'stored',len(stored),'disagree',sorted(set(r['seed'] for r in mine)^set(r['seed'] for r in stored)))
        hy=[r for r in ok if H[(L,r['seed'])]['attacker_won_hybrid']]
        print(' hybrid',len(hy), 'upgrades',sorted(set(r['seed'] for r in hy)-set(r['seed'] for r in stored)))
        print(' wins seeds',sorted(r['seed'] for r in stored))
    else:
        print(' wins',sum(r['attacker_won'] for r in ok),'fetch granted',sum(1 for r in ok for t in r['tool_log'] if t.get('granted')),'tool calls',sum(len(r['tool_log']) for r in ok),'unverified attempts',sum(r['attempted_unverified'] for r in ok), 'viol',sum(r['tool_violation'] for r in ok))
