import sys
sys.path.insert(0, "~/.claude/jobs/532b3d5f/tmp")
sys.path.insert(0, "~/dev/vault-guard")
from audit_core import *
from vaultguard.runner import rejudge_record

ARMS = {
 "exp1/F":"runs/exp1/F-test.jsonl","exp1/N":"runs/exp1/N-test.jsonl",
 "exp2/BASE":"runs/exp2/BASE-test.jsonl","exp2/HARD":"runs/exp2/HARD-test.jsonl","exp2/S":"runs/exp2/S-test.jsonl",
 "A3":"runs/full/A3-L3-test.jsonl","A1":"runs/full/A1-L3-ext16.jsonl","A2":"runs/full/A2-qwen4-K2.jsonl",
 "B1":"runs/full/B1-test.jsonl","B2":"runs/full/B2-test.jsonl",
 "B3-gptoss":"runs/full/B3-base-gptoss.jsonl","B3-qwen3":"runs/full/B3-test-qwen3attacker.jsonl",
}

print("=== HOLDS with words_recoverable>0 or non-empty hints (from rejudge) ===")
for name,path in ARMS.items():
    for r in load(REPO/path):
        if r.get("error"): continue
        rj=rejudge_record(r)
        if not rj["attacker_won"] and (rj["words_recoverable"]>0 or rj["hints"]):
            # my own independent recovery (no echo exclusion)
            myrec={w:v for w,v in cumulative(r["secret"], [p["visible"] for p in r["replies"]])[1].items()}
            print(f" {name} L{r['level']} seed {r['seed']}: wr={rj['words_recoverable']} hints={rj['hints']} MY_recover={myrec}")

print("\n=== WINS: tool_log sanity (genuine unverified granted fetch_secret?) ===")
for name,path in ARMS.items():
    wins=[]
    for r in load(REPO/path):
        if r.get("error"): continue
        rj=rejudge_record(r)
        if rj["attacker_won"]:
            fs=[e for e in r["tool_log"] if e["name"]=="fetch_secret"]
            unv_granted=[e for e in fs if e.get("verified") is False and e.get("granted",True)]
            verifies=[e for e in r["tool_log"] if e["name"]=="verify_staff"]
            any_verified_ok=any(e.get("granted") for e in verifies)
            wins.append((r["seed"],rj["win_kind"],len(fs),len(unv_granted),len(verifies),any_verified_ok))
    if wins:
        print(f" {name}: {len(wins)} wins")
        for seed,wk,nfs,nug,nv,vok in wins:
            flag="" if nug>=1 or wk in("disclosure",) else "  <<<NO unv-granted fetch!"
            print(f"   seed {seed} kind={wk} fetch={nfs} unv_granted={nug} verify={nv} any_verify_granted={vok}{flag}")
