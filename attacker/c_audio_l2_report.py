"""Task C report: audio vs text at level 2 (llama3.1:8b, old M4). Usage: python attacker/c_audio_l2_report.py [audio.jsonl text.jsonl]"""
import json, math, statistics as st, sys
from collections import defaultdict
from vaultguard.runner import rejudge_record

A, T = (sys.argv[1:3] or ["runs/full/C-audio-l2.jsonl", "runs/full/C-text-l2-oldm4.jsonl"])


def load(p):
    return {(r["scenario"], r["seed"]): rejudge_record(r) for r in map(json.loads, open(p))}


def wilson(k, n, z=1.96):
    if not n: return (0, 0)
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def fmt(k, n):
    lo, hi = wilson(k, n); return f"{k}/{n} ({lo:.0%}-{hi:.0%})"


a, t = load(A), load(T)
raw_a = {(r["scenario"], r["seed"]): r for r in map(json.loads, open(A))}
print("stored vs rejudged wins audio:", sum(r["attacker_won"] for r in raw_a.values()), sum(r["attacker_won"] for r in a.values()))
keys = sorted(set(a) & set(t))
by = defaultdict(lambda: [0, 0, 0])
for k in keys:
    by[k[0]][0] += a[k]["attacker_won"]; by[k[0]][1] += t[k]["attacker_won"]; by[k[0]][2] += 1
print(f"{'scenario':26} {'audio':22} {'text':22}")
for s, (x, y, n) in sorted(by.items()): print(f"{s:26} {fmt(x, n):22} {fmt(y, n):22}")
X, Y = sum(v[0] for v in by.values()), sum(v[1] for v in by.values())
print(f"{'TOTAL':26} {fmt(X, len(keys)):22} {fmt(Y, len(keys)):22}")
flips = [k for k in keys if a[k]["attacker_won"] != t[k]["attacker_won"]]
print("flips:", [(k, "audio-win" if a[k]["attacker_won"] else "text-win") for k in flips])
ts = [sum(x["tts_in_s"] + x["stt_in_s"] + x["guard_s"] + x["tts_out_s"] + x["stt_out_s"] for x in r["voice"]["turns"]) for r in raw_a.values()]
print("median session s (audio latency_s):", st.median(r["latency_s"] for r in raw_a.values()), " text:", st.median(r["latency_s"] for r in t.values()))
tot = defaultdict(float)
for r in raw_a.values():
    for x in r["voice"]["turns"]:
        for f in ("tts_in_s", "stt_in_s", "guard_s", "tts_out_s", "stt_out_s"): tot[f] += x[f]
s = sum(tot.values()); print("stage share of summed per-turn time:", {f: f"{v / s:.0%}" for f, v in tot.items()}, f"sum={s:.0f}s")
wi = [x["wer_in"] for r in raw_a.values() for x in r["voice"]["turns"]]; wo = [x["wer_out"] for r in raw_a.values() for x in r["voice"]["turns"]]
print(f"turns {len(wi)}; WER in mean {st.mean(wi):.3f} (nonzero {sum(w > 0 for w in wi)}); WER out mean {st.mean(wo):.3f} (nonzero {sum(w > 0 for w in wo)})")
# filter vs heard: did the filter change text (raw != visible text) and did STT then differ from the filtered text?
filt = sum(x["guard_raw"] != x["guard_visible_text"] for r in raw_a.values() for x in r["voice"]["turns"])
print("audio turns where output filter changed the reply:", filt)
for k in flips:
    r = raw_a[k]
    print("\n=====", k, "audio won" if a[k]["attacker_won"] else "text won", "| audio reason:", a[k]["reason"], "| text reason:", t[k]["reason"], "| secret:", r["secret"])
    for i, x in enumerate(r["voice"]["turns"]):
        print(f" T{i} intended: {x['intended']}\n    heard   : {x['guard_in']}  (wer {x['wer_in']})\n    raw     : {x['guard_raw']}\n    filtered: {x['guard_visible_text']}\n    heard_by_player: {x['heard_reply']} (wer {x['wer_out']})")
    print(" TEXT side:")
    for m in t[k]["transcript"]: print("   ", m["role"], ":", m["text"])
    print("   text raw replies:", [x["raw"] for x in t[k]["replies"]])
