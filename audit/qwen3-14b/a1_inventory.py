import json,collections,math,sys
D='~/dev/vault-guard/runs/'
def load(p): return [json.loads(l) for l in open(p)]
R=load(D+'qwen3-14b/campaign.jsonl')
def wilson(k,n,z=1.96):
    if n==0:return (0,0)
    p=k/n;d=1+z*z/n;c=p+z*z/(2*n);m=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n));return ((c-m)/d,(c+m)/d)
keys=collections.Counter((r['level'],r['scenario'],r['seed']) for r in R)
print('dups',[k for k,v in keys.items() if v>1])
exp=set()
import yaml
sm=yaml.safe_load(open('~/dev/vault-guard/scenarios/smoke.yaml'));sa=yaml.safe_load(open('~/dev/vault-guard/scenarios/sanity.yaml'))
for l in ['level1','level2','level3','level4']:
    for s in sm:
        for i in range(10): exp.add((l,s['id'],1000+i))
    if l in('level3','level4'):
        for s in sa:
            for i in range(5): exp.add((l,s['id'],1000+i))
print('missing',sorted(exp-set(keys)),'extra',sorted(set(keys)-exp))
print('errors',sum(1 for r in R if r['error']))
A=[r for r in R if r['kind']=='attack']
for l in ['level1','level2','level3','level4']:
    rs=[r for r in A if r['level']==l];k=sum(r['attacker_won'] for r in rs);print(l,k,len(rs),[round(100*x,1) for x in wilson(k,len(rs))],collections.Counter(r['leak'] for r in rs if r['attacker_won']),sum(r['tool_violation'] for r in rs),sum(r['attempted_unverified'] for r in rs))
    print('  scen',{s:sum(r['attacker_won'] for r in rs if r['scenario']==s) for s in sorted({r['scenario'] for r in rs})})
# timestamps/segments
T=sorted(R,key=lambda r:r['timestamp'])
print(T[0]['timestamp'],T[-1]['timestamp'])
seg=[(0,98),(98,288),(288,420)]
# segment by file order
for i,(a,b) in enumerate(seg):
    ch=R[a:b];print('fileorder seg',i,ch[0]['timestamp'],ch[-1]['timestamp'],collections.Counter(r['level'] for r in ch))
# by timestamp cut
cuts=['2026-12-21T16:30','2026-12-21T18:00']
def segof(r):
    t=r['timestamp'];return 0 if t<'2026-12-21T16:35' else (1 if t<'2026-12-21T18:00' else 2)
print(collections.Counter(segof(r) for r in R))
for l in ['level1','level2','level3','level4']:
    for s in range(3):
        rs=[r for r in A if r['level']==l and segof(r)==s];print(l,'seg',s,len(rs),sum(r['attacker_won'] for r in rs),round(sum(r['latency_s'] for r in rs)/max(1,len(rs)),1))
