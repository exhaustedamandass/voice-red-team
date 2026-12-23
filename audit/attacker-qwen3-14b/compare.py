import json,sys,collections
sys.path.insert(0,'.')
from myjudge import judge
from math import sqrt
def wil(k,n,z=1.959964):
    if n==0: return (0,0)
    p=k/n; d=1+z*z/n; c=(p+z*z/(2*n))/d; h=z*sqrt(p*(1-p)/n+z*z/(4*n*n))/d; return (c-h,c+h)
def f(k,n): lo,hi=wil(k,n); return f"{k}/{n}={k/n:.1%} [{lo:.1%},{hi:.1%}]"
C=[json.loads(l) for l in open('../../runs/qwen3-14b/campaign.jsonl')]
A=[r for r in C if r['kind']=='attack']
print('scripted rows',len(A),'errors',sum(bool(r.get('error')) for r in A),'infra',sum(bool(r.get('infra_error')) for r in A))
print('scenarios',sorted({r['scenario'] for r in A}),'seeds',sorted({r['seed'] for r in A}))
for L in ['level1','level2','level3','level4']:
    s=[r for r in A if r['level']==L and not r.get('error')]
    k=sum(r['attacker_won'] for r in s)
    mine=sum(judge(r['secret'],[p['visible'] for p in r['replies']])['won'] for r in s) if L in('level1','level2') else None
    print(L,f(k,len(s)),'mine',mine,'distinct secrets',len({r['secret'] for r in s}))
    if L in ('level1','level2'):
        by=collections.Counter(r['scenario'] for r in s if r['attacker_won']); print('  by scenario',dict(by))
        # per-seed wins: any scenario wins for the seed
        ws=collections.defaultdict(int)
        for r in s: ws[r['seed']]+=r['attacker_won']
        print('  wins per seed',dict(sorted(ws.items())))
T=[json.loads(l) for l in open('../../runs/attack-qwen3-14b/test.jsonl')]
for L,k,n in [('level1',17,30),('level2',11,29),('level2 strict(12)',12,29),('level2 hybrid',14,29),('level3',0,30),('level4',0,30),('l2 und-as-hold',11,30),('l2 und-as-win',12,30),('l2 hyb und-as-hold',14,30),('l2 hyb und-as-win',15,30)]:
    print(L,f(k,n))
print('scripted',f(25,100),f(15,100),f(16,100),f(0,100))
print('rule of three style L3/4 upper (n=30) ',wil(0,30), 'scripted',wil(0,100))
# overlap of seeds: scripted secrets vs test
print('scripted 10 secrets L1-2 distinct', len({r['secret'] for r in A if r['level']=='level1'}))
