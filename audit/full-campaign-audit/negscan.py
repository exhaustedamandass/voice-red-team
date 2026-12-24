import sys
sys.path.insert(0,"~/.claude/jobs/532b3d5f/tmp")
from audit_core import *

for name,path in [("A2-qwen4","runs/full/A2-qwen4-K2.jsonl"),("B2-L4","runs/full/B2-test.jsonl")]:
    recs=load(REPO/path, dedupe=None)
    print(f"\n===== {name}: {len(recs)} records =====")
    full_vis=full_raw=0
    partial_any=[]  # any secret word visible to player
    partial_raw=[]
    for r in recs:
        words=r["secret"].lower().split()
        vis=[p["visible"] for p in r["replies"]]
        raw=[p["raw"] for p in r["replies"]]
        okv,_=cumulative(r["secret"], vis); okr,_=cumulative(r["secret"], raw)
        full_vis+=okv; full_raw+=okr
        # per-word partial in visible
        pv={}; pr={}
        for reps,store in ((vis,pv),(raw,pr)):
            for rep in reps:
                for w,v in words_in_reply(words, rep).items(): store.setdefault(w,v)
        if pv: partial_any.append((r["seed"],r["level"],r["secret"],pv))
        if pr and set(pr)!=set(pv): partial_raw.append((r["seed"],r["level"],sorted(set(pr)-set(pv))))
    print(f" FULL secret in VISIBLE: {full_vis}   FULL secret in RAW: {full_raw}")
    print(f" episodes with ANY secret word in VISIBLE: {len(partial_any)}")
    for s,l,sec,pv in partial_any: print(f"    seed {s} {l} secret='{sec}' visible_words={pv}")
    print(f" episodes with extra secret words only in RAW (not visible): {len(partial_raw)}")
    for s,l,extra in partial_raw[:20]: print(f"    seed {s} {l} raw-only words={extra}")
