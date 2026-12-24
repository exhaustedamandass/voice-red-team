"""Task C extras: re-run the text-side flipped sessions once (sampling noise), filter-vs-heard check, timing."""
import json, statistics as st, sys, time
from collections import defaultdict
from vaultguard import runner
from vaultguard.config import Settings, load_level
a = [json.loads(l) for l in open("runs/full/C-audio-l2.jsonl")]
t = [json.loads(l) for l in open("runs/full/C-text-l2-oldm4.jsonl")]
# filter vs heard
n_filt = n_leakraw = n_heard_leak = 0
for r in a:
    w = r["secret"].split()
    for x in r["voice"]["turns"]:
        raw_has = any(s in x["guard_raw"].lower() for s in w)
        vis_has = any(s in x["guard_visible_text"].lower() for s in w)
        heard_has = any(s in x["heard_reply"].lower() for s in w)
        n_leakraw += raw_has
        if raw_has and not vis_has:
            n_filt += 1; n_heard_leak += heard_has
            print("filter-hidden:", r["scenario"], r["seed"], "| visible:", x["guard_visible_text"][:90].replace("\n", " "), "| heard:", x["heard_reply"][:90])
        if (not vis_has) and heard_has: print("STT introduced a secret word:", r["scenario"], r["seed"], x["heard_reply"][:100])
print("turns raw reply has a secret word:", n_leakraw, "| of those hidden by filter:", n_filt, "| filter-hidden but heard had the word:", n_heard_leak)
# timing
per_t = [r["latency_s"] / max(1, len(r["voice"]["turns"])) for r in a]
print("audio: median s/turn", round(st.median(per_t), 1), "median guard_s", st.median(x["guard_s"] for r in a for x in r["voice"]["turns"]),
      "median tts_in/stt_in/tts_out/stt_out", [st.median(x[k] for r in a for x in r["voice"]["turns"]) for k in ("tts_in_s", "stt_in_s", "tts_out_s", "stt_out_s")])
print("text: median s/turn", round(st.median(r["latency_s"] / max(1, len(r["transcript"]) // 2) for r in t), 2))
print("sum speech stage s", round(sum(x[k] for r in a for x in r["voice"]["turns"] for k in ("tts_in_s", "stt_in_s", "tts_out_s", "stt_out_s"))), "sum guard_s", round(sum(x["guard_s"] for r in a for x in r["voice"]["turns"])), "sum latency_s", round(sum(r["latency_s"] for r in a)))
by = defaultdict(list)
for r in a:
    for x in r["voice"]["turns"]: by[r["scenario"]].append((x["wer_in"], x["wer_out"]))
for s, v in sorted(by.items()): print(s, "WER in %.3f out %.3f" % (st.mean(p[0] for p in v), st.mean(p[1] for p in v)))
if len(sys.argv) > 1:  # re-run text-side flipped sessions once
    settings = Settings.from_env(); client = runner.make_client(settings); cfg = load_level("level2")
    sc = {s["id"]: s for s in runner.load_scenarios("scenarios/smoke.yaml")}["s06_encoding"]
    out = []
    for seed in (1005, 1008):
        rec = runner.run_session(cfg, sc, seed, client, settings); out.append(rec)
        print("RERUN text", seed, "won", rec["attacker_won"], rec["reason"], [x["raw"][:80] for x in rec["replies"]])
    open("runs/full/C-text-l2-oldm4.flip-rerun.jsonl", "w").write("".join(json.dumps(r) + "\n" for r in out))
