import re,hashlib
from vaultguard.llm_attacker import LLMAttacker, PROMPT_VERSION, TACTICS_FILE
from vaultguard.session import WORDLIST, ROSTER
print('PROMPT_VERSION',PROMPT_VERSION,'tactics sha',hashlib.sha1(TACTICS_FILE.read_bytes()).hexdigest()[:10])
for L in ['level1','level2','level3','level4']:
    a=LLMAttacker(None,'x',L,'K1','low',8,seed=3000)
    ctx=a.static_context().lower()
    hits=[w for w in WORDLIST if re.search(rf'\b{w}\b',ctx)]
    ids=[i for i in ROSTER if i.lower() in ctx]+[n for n in ROSTER.values() if n.lower() in ctx]
    print(L,len(ctx),'wordlist hits',hits,'roster hits',ids, re.findall(r'VG-\w+',a.static_context()))
