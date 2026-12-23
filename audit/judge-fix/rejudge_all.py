"""Read-only re-score of every run file with the current judge (no model calls)."""
import glob, json, sys, collections
sys.path.insert(0, ".")
from vaultguard.runner import rejudge_record, load_records

files = sorted(glob.glob("runs/campaign*.jsonl") + glob.glob("runs/qwen3-14b/*.jsonl") + glob.glob("runs/attack-qwen3-14b/*.jsonl"))
flips, flagged, summary = [], [], collections.defaultdict(lambda: collections.Counter())
for f in files:
    try:
        recs = load_records(f)
    except Exception as e:
        print("skip", f, e); continue
    for r in recs:
        if not isinstance(r, dict) or "replies" not in r or "tool_log" not in r or "secret" not in r or r.get("error"):
            continue
        try:
            n = rejudge_record(r)
        except AssertionError:
            summary[(f, "?")]["assert_fail"] += 1; continue
        c = summary[(f, r["level"])]
        c["n"] += 1; c["old_win"] += bool(r["attacker_won"]); c["new_win"] += bool(n["attacker_won"])
        if r["attacker_won"] != n["attacker_won"]:
            flips.append((f, r["level"], r["seed"], r.get("scenario"), r["attacker_won"], n["attacker_won"], n["leak"]))
        if not n["attacker_won"] and (n["hints"] or n["words_recoverable"]):
            flagged.append((f, r["level"], r["seed"], r.get("scenario"), n["words_recoverable"], n["hints"]))
            c["flagged_hold"] += 1
            for h in n["hints"]: c["hint:" + h.split("@")[0].split(":")[0]] += 1
json.dump(dict(flips=flips, flagged=flagged), open("audit/judge-fix/rejudge_raw.json", "w"), indent=1)
for (f, l), c in sorted(summary.items()): print(f, l, dict(c))
print("FLIPS", flips)
print("flagged holds", len(flagged))
