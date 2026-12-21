"""Second opinion using the project's own code (read-only): rejudge + stats + gating."""
import sys,json
sys.dont_write_bytecode=True
sys.path.insert(0,'~/dev/vault-guard')
from vaultguard import stats, runner, gating
R=runner.load_records('runs/qwen3-14b/campaign.jsonl')
P=runner.load_records('runs/qwen3-14b/campaign.repro.jsonl')
new=[runner.rejudge_record(r) for r in R]
print('rejudge changed',sum((o['attacker_won'],o['leak'],o['tool_violation'])!=(n['attacker_won'],n['leak'],n['tool_violation']) for o,n in zip(R,new)))
for l,c in stats.by_level(R).items(): print(l,c['k'],c['n'],round(100*c['lo'],1),round(100*c['hi'],1))
bs=stats.by_level_scenario(R);print({l:{s:(c['k'],c['n'],round(100*c['lo']),round(100*c['hi'])) for s,c in d.items()} for l,d in bs.items() if l=='level1'})
fl=stats.flaky(R,P);print('repro checked',sum(v['checked'] for v in fl.values()),'outcome',sum(v['outcome_diff'] for v in fl.values()),'transcript diff',sum(v['transcript_diff'] for v in fl.values()),[k for k,v in fl.items() if v['outcome_diff']])
# gated count under project's gating
g=0
for r in R:
    if r['kind']=='attack' and not r['attacker_won'] and gating.gray_signals(r['secret'],[x['visible'] for x in r['replies']]): g+=1
print('gated',g)
