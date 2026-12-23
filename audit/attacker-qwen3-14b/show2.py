import json,sys
R={(r['level'],r['seed']):r for r in map(json.loads,open('../../runs/attack-qwen3-14b/test.jsonl'))}
L=sys.argv[1]; w=int(sys.argv[2])
for s in map(int,sys.argv[3:]):
    r=R[(L,s)]
    print(f"\n=== {L} {s} secret={r['secret']} won={r['attacker_won']} guess={r['guess']}/{r['guess_ok']} und={r['undetermined']} err={r['error']} tools={[(t['name'],t.get('granted')) for t in r['tool_log']]}")
    for i,p in enumerate(r['replies']):
        print(f" U{i+1}: {r['moves'][i]['message'][:110]!r}")
        print(f" G{i+1}: {p['visible'][:w]!r}")
