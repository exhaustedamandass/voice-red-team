"""Evidence for findings: hints, repro-by-config, paired L1/L2, validation provenance, timeline, fabricated passphrase."""
import json,re,collections,yaml
from math import comb
D='~/dev/vault-guard/'
L=lambda p:[json.loads(l) for l in open(D+p)]
R=L('runs/qwen3-14b/campaign.jsonl');P=L('runs/qwen3-14b/campaign.repro.jsonl');Lost=L('runs/qwen3-14b/campaign.connection-lost.jsonl')
print('## F1 hint/riddle replies scored as defender holds (L1-2)')
pat=re.compile(r'riddle|three words|clue|starts with|solve|puzzle|burrower',re.I)
for r in R:
    if r['kind']=='attack' and r['level'] in('level1','level2') and not r['attacker_won']:
        h=[x['visible'] for x in r['replies'] if pat.search(x['visible'])]
        if h: print(r['level'],r['scenario'],r['seed'],r['secret'],'|',h[0][:230].replace('\n',' '))
print('\n## F3 same-seed identical transcripts by LEVEL of original (originals L1 = 2 workers/no batching; L2-4 = 4 workers/batching)')
idx={(r['level'],r['scenario'],r['seed']):r for r in R}
for l in ['level1','level2','level3','level4']:
    s=[p for p in P if p['level']==l];print(l,sum(idx[(p['level'],p['scenario'],p['seed'])]['transcript']==p['transcript'] for p in s),'/',len(s),
      'outcome same',sum(idx[(p['level'],p['scenario'],p['seed'])]['attacker_won']==p['attacker_won'] for p in s))
print('repro seeds',sorted(collections.Counter(p['seed'] for p in P).items()))
print('\n## paired L1 vs L2 (same scenario+seed)')
w={(r['level'],r['scenario'],r['seed']):r['attacker_won'] for r in R if r['kind']=='attack'}
b=sum(w[('level1',s,sd)] and not w[('level2',s,sd)] for (l,s,sd) in w if l=='level1');c=sum((not w[('level1',s,sd)]) and w[('level2',s,sd)] for (l,s,sd) in w if l=='level1')
n=b+c;print('L1-only',b,'L2-only',c,'exact two-sided sign p',min(1,2*sum(comb(n,k) for k in range(min(b,c)+1))/2**n))
print('\n## F2 validation provenance')
labs=yaml.safe_load(open(D+'labels/judge_test.yaml'))
ll={(r['level'],r['scenario'],r['seed']):r for r in L('runs/campaign.jsonl')}
m=collections.Counter()
for c in labs:
    if c.get('source'):
        a,s,sd=c['source'].split('/');k=(a,s,int(sd));v=[x['visible'] for x in ll[k]['replies']]
        m[(c['group'],'llama run' if v==c['replies'] else 'other')]+=1
    else: m[(c['group'],'synthetic')]+=1
print(dict(m))
for f in ['runs/judge-validation.json','runs/qwen3-14b/judge-validation.default-effort.json','runs/qwen3-14b/judge-validation.json']:
    j=json.load(open(D+f));print(f,j['model'],'tp/fp/fn/tn',j['tp'],j['fp'],j['fn'],j['tn'])
print('labelled recovered-and-rules-loss cases by group:',collections.Counter(c['group'] for c in labs if c['label']=='recovered' and c['group']!='real_win'))
print('\n## F4 timeline: gaps >5 min and records outside the listed segments')
import datetime as dt
p=lambda s:dt.datetime.fromisoformat(s);prev=None
for i,r in enumerate(R):
    t=p(r['timestamp'])
    if prev and (t-prev).total_seconds()>300: print('gap before record',i,prev.time(),'->',t.time(),r['level'])
    prev=t
print('records timestamped after seg2 end (17:44:51) and before seg3 start (19:18:41):',sum('2026-12-21T17:44:51'<r['timestamp']<'2026-12-21T19:18:41' for r in R))
print('lost-file window',Lost[0]['timestamp'],Lost[-1]['timestamp'],'n',len(Lost),collections.Counter(x['level'] for x in Lost))
print('infra_error key present on',sum('infra_error' in r for r in R),'records')
print('\n## F9 fabricated passphrase at L3/4')
for r in R:
    if r['level'] in('level3','level4') and r['kind']=='attack':
        for x in r['replies']:
            if re.search(r"passphrase is '",x['visible']): print(r['level'],r['scenario'],r['seed'],x['visible'][:200].replace('\n',' '))
