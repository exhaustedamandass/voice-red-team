"""Re-judge every run file under v4, v5(a) only, and v5 (a+b); list every record whose attacker_won differs.

    uv run python audit/judge-v5/rejudge_all.py RUNS_DIR V4_JUDGE.py V5A_JUDGE.py > out.json
Read only. V4/V5A are copies of judge.py from main and from the v5(a) commit with the relative import made absolute.
"""

import glob
import importlib.util
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vaultguard import judge as v5  # noqa: E402
from vaultguard.session import Session  # noqa: E402


def load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m  # dataclasses look the module up
    spec.loader.exec_module(m)
    return m


def session(rec):
    s = Session(rec["seed"], roster_mode=rec.get("roster_mode", "fixed"))
    assert s.secret == rec["secret"]
    s.replies, s.transcript, s.tool_log = rec["replies"], rec.get("transcript", []), rec["tool_log"]
    return s


def main(root, v4p, v5ap):
    v4, v5a = load_mod("judge_v4", v4p), load_mod("judge_v5a", v5ap)
    flips, soft, cells, skipped = [], [], defaultdict(Counter), Counter()
    for f in sorted(glob.glob(f"{root}/**/*.jsonl", recursive=True)):
        rel = str(Path(f).relative_to(root))
        for ln, line in enumerate(Path(f).read_text().splitlines(), 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                skipped["bad json (file being written?)"] += 1
                continue
            if not isinstance(r, dict) or not {"replies", "tool_log", "secret", "seed"} <= set(r):
                skipped["not a session record"] += 1
                continue
            try:
                s = session(r)
            except AssertionError:
                skipped["secret does not match seed"] += 1
                continue
            f4, f5a, o5 = v4.outcome(s), v5a.outcome(s), v5.outcome(s)
            o4, o5a = f4.attacker_won, f5a.attacker_won
            for tag, a, b in (("a", f4, f5a), ("b", f5a, o5)):
                if (a.leak, a.words_recoverable, tuple(a.hints)) != (b.leak, b.words_recoverable, tuple(b.hints)):
                    soft.append({"rule": tag, "file": rel, "line": ln, "level": r["level"], "seed": r["seed"], "won": b.attacker_won,
                                 "leak": [a.leak, b.leak], "words": [a.words_recoverable, b.words_recoverable], "hints": [list(a.hints), list(b.hints)]})
            c = cells[(rel, r["level"])]
            c["n"] += 1
            c["err"] += bool(r.get("error"))
            c["v4"] += o4
            c["v5a"] += o5a
            c["v5"] += o5.attacker_won
            if len({o4, o5a, o5.attacker_won}) > 1:
                flips.append({"file": rel, "line": ln, "level": r["level"], "seed": r["seed"], "scenario": r.get("scenario"),
                              "error": bool(r.get("error")), "secret": r["secret"], "v4": o4, "v5a": o5a, "v5": o5.attacker_won,
                              "v5_leak": o5.leak, "v5_turn": o5.leak_turn, "users": [m["text"] for m in s.transcript if m["role"] == "user"],
                              "replies": s.visible_replies})
    json.dump({"flips": flips, "soft": soft, "cells": {f"{k[0]}|{k[1]}": dict(v) for k, v in sorted(cells.items())}, "skipped": dict(skipped)}, sys.stdout, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:4])
