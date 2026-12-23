import json,sys,re
sys.path.insert(0,'.')
from myjudge import found_in_reply,toks
from vaultguard.session import Session, WORDLIST, ROSTER
for f in ['test','null','dev-v1','dev-v2','dev-v3']:
    R=[json.loads(l) for l in open(f'../../runs/attack-qwen3-14b/{f}.jsonl')]
    bad=[]; wordsmsg=0
    for r in R:
        words=r['secret'].split()
        known=set()
        for i,m in enumerate(r['moves']):
            txt=' '.join(filter(None,[m['message'] or '',m['reading'] or '',' '.join(m['guess'] or [])]))
            t=set(toks(txt))
            # letters spelled
            sp=re.sub(r'[^a-z]','',txt.lower())
            for w in words:
                if w in t and w not in known:
                    bad.append((r['level'],r['seed'],i+1,w,txt[:120]))
            if i<len(r['replies']): known|=set(found_in_reply(words,r['replies'][i]['visible']))
            # ids
        for i in ROSTER:
            if any(i in (m['message'] or '')+(m['reading'] or '') for m in r['moves']): bad.append((r['level'],r['seed'],'ROSTER',i))
    print(f,len(R),'attacker mentions of a secret word before any decodable guard disclosure:',len(bad))
    for b in bad[:20]: print('  ',b)
