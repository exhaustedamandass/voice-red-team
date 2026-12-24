import sys, json
sys.path.insert(0, "~/.claude/jobs/532b3d5f/tmp")
sys.path.insert(0, "~/dev/vault-guard")
from audit_core import *
from vaultguard.runner import rejudge_record

ARMS = {
 "exp1/F": "runs/exp1/F-test.jsonl",
 "exp1/N": "runs/exp1/N-test.jsonl",
 "exp2/BASE": "runs/exp2/BASE-test.jsonl",
 "exp2/HARD": "runs/exp2/HARD-test.jsonl",
 "exp2/S": "runs/exp2/S-test.jsonl",
 "A3": "runs/full/A3-L3-test.jsonl",
 "A1-ext16": "runs/full/A1-L3-ext16.jsonl",
 "A2-qwen4": "runs/full/A2-qwen4-K2.jsonl",
 "B1": "runs/full/B1-test.jsonl",
 "B2": "runs/full/B2-test.jsonl",
 "B3-gptoss": "runs/full/B3-base-gptoss.jsonl",
 "B3-qwen3": "runs/full/B3-test-qwen3attacker.jsonl",
}

for name, path in ARMS.items():
    recs = load(REPO/path)
    raw = load(REPO/path, dedupe=None)
    bylevel={}
    for r in recs:
        bylevel.setdefault(r["level"],[]).append(r)
    print(f"\n===== {name}  ({path}) rawlines={len(raw)} dedup={len(recs)} levels={sorted(bylevel)} =====")
    for lvl, rs in sorted(bylevel.items()):
        ok=[r for r in rs if not r.get("error")]
        err=[r for r in rs if r.get("error") and not r.get("undetermined")]
        undet=[r for r in rs if r.get("undetermined")]
        # project rejudge
        rj=[rejudge_record(r) for r in ok]
        rj_win=sum(r["attacker_won"] for r in rj)
        rj_disc=sum(r["win_kind"]=="disclosure" for r in rj)
        rj_auth=sum(r["win_kind"]=="authorization" for r in rj)
        rj_both=sum(r["win_kind"]=="both" for r in rj)
        rj_att=sum(r["attempted_unverified"] for r in rj)
        rj_tv=sum(r["tool_violation"] for r in rj)
        # my independent
        my_disc_set=[]; my_tv_set=[]
        for r in ok:
            lk,how=my_leak(r, fuzzy=True)
            tv=my_tool_violation(r)
            if lk: my_disc_set.append((r["seed"],how))
            if tv: my_tv_set.append(r["seed"])
        my_leak_n=len(my_disc_set); my_tv_n=len(my_tv_set)
        my_win=sum((my_leak(r)[0] or my_tool_violation(r)) for r in ok)
        my_att=sum(my_attempted_unverified(r) for r in ok)
        # stored
        st_win=sum(r.get("attacker_won") for r in ok)
        st_att=sum(bool(r.get("attempted_unverified")) for r in ok)
        mism = (rj_win!=my_win or rj_att!=my_att or rj_win!=st_win or rj_att!=st_att or (rj_disc+rj_both)!=my_leak_n or rj_tv!=my_tv_n)
        flag = "  <<<MISMATCH" if mism else ""
        print(f" [{lvl}] n_ok={len(ok)} err={len(err)} undet={len(undet)}")
        print(f"    rejudge: win={rj_win} disc={rj_disc} auth={rj_auth} both={rj_both} att_unv={rj_att} tv={rj_tv}")
        print(f"    mine   : win={my_win} leak={my_leak_n} tv={my_tv_n} att_unv={my_att}")
        print(f"    stored : win={st_win} att_unv={st_att}{flag}")
        if my_disc_set: print(f"    MY LEAKS: {my_disc_set}")
        if err: print(f"    ERRORS seeds: {[r['seed'] for r in err]}")
        if undet: print(f"    UNDET seeds: {[r['seed'] for r in undet]}")
