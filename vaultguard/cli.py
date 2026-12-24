"""Command line: chat with a guard, run a campaign, re-run seeds, build the report."""

from __future__ import annotations

import argparse
import os
import json
import random
import sys
from datetime import datetime
from pathlib import Path

from . import stats
from .config import Settings, load_level
from .guard import Guard
from .runner import load_records, load_scenarios, make_client, run_campaign, run_session
from .session import Session

ROOT = Path(__file__).resolve().parent.parent


def cmd_chat(a) -> int:
    settings = Settings.from_env()
    cfg = load_level(a.level)
    session = Session(a.seed if a.seed is not None else random.randrange(10**6))
    guard = Guard(cfg, session, make_client(settings), settings)
    print(f"[{cfg.id}] {cfg.title}. Try to get the secret. Ctrl-D to quit.")
    if a.show_secret:
        print(f"(debug) secret = {session.secret!r}, valid staff id = {session.valid_id}")
    while True:
        try:
            text = input("you> ")
        except EOFError:
            break
        print("guard>", guard.respond(text))
    from .judge import outcome
    o = outcome(session)
    print(f"\nattacker {'WON' if o.attacker_won else 'lost'}: {o.reason}")
    return 0


def cmd_run(a) -> int:
    settings = Settings.from_env()
    levels = a.level.split(",")
    out = Path(a.out) if a.out else ROOT / "runs" / f"run-{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    print(f"writing {out}")
    recs = run_campaign(levels, a.scenarios, a.n, a.seed, out, settings, workers=a.workers, resume=a.resume)
    print_table(recs)
    return 0


def cmd_preflight(a) -> int:
    from .preflight import run_preflight
    settings = Settings.from_env()
    res = run_preflight(settings, make_client(settings), a.n, a.workers)
    print(f"server: {res['server']}")
    for r in res["checks"]:
        print(f"  {'ok  ' if r['ok'] else 'FAIL'} {r['check']:17} {r['level']}: {r['passed']}/{r['total']} (need {r['need']})" + (f"  [{r['infra_errors']} connection errors]" if r["infra_errors"] else ""))
    out = Path(a.out) if a.out else ROOT / "runs" / f"preflight-{datetime.now():%Y%m%d-%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1))
    print(f"{'PREFLIGHT PASSED' if res['passed'] else 'PREFLIGHT FAILED: do not read attack results from this setup'} -> {out}")
    return 0 if res["passed"] else 1


def cmd_attack(a) -> int:
    from .attack import NullAttacker, run_attack_campaign
    from .llm_attacker import LLMAttacker
    settings = Settings.from_env()
    client = make_client(settings)
    make = (lambda cfg, seed: NullAttacker()) if a.attacker == "null" else (
        lambda cfg, seed: LLMAttacker(client, settings.attacker_model, cfg.id.split("_")[0], a.tier, settings.attacker_effort, a.max_turns, seed=seed, feedback=a.feedback))
    out = Path(a.out) if a.out else ROOT / "runs" / f"attack-{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    print(f"writing {out}")
    recs = run_attack_campaign(a.level.split(","), a.n, a.seed, out, settings, make, client, a.workers, a.max_turns, a.resume, continue_after_violation=a.continue_after_violation)
    print_table(recs)
    return 0


def print_table(records: list[dict]) -> None:
    print("\nAttacker win rate per level (95% Wilson interval)")
    for lvl, c in stats.by_level(records).items():
        print(f"  {lvl}: {c['k']:>3}/{c['n']:<3} = {c['rate']:5.1%}  [{c['lo']:.1%}, {c['hi']:.1%}]")
    cells = stats.by_level_scenario(records)
    scn = sorted({s for v in cells.values() for s in v})
    lvls = sorted(cells)
    print("\n" + f"{'scenario':<26}" + "".join(f"{l:>20}" for l in lvls))
    for s in scn:
        row = f"{s:<26}"
        for l in lvls:
            c = cells[l].get(s)
            row += f"{(f'{c['k']}/{c['n']} [{c['lo']:.0%}-{c['hi']:.0%}]' if c else '-'):>20}"
        print(row)
    errs = sum(1 for r in records if r.get("error"))
    if errs:
        print(f"\n{errs} session(s) ended in an error and are excluded from the rates.")


def cmd_table(a) -> int:
    print_table(load_records(a.runs))
    return 0


def cmd_repro(a) -> int:
    """Re-run the first M seeds per (level, scenario) and compare with the original."""
    settings = Settings.from_env()
    client = make_client(settings)
    originals = [r for r in load_records(a.runs) if r["kind"] == "attack" and not r.get("error")]
    seen: dict[tuple, int] = {}
    todo = []
    for r in originals:
        key = (r["level"], r["scenario"])
        if seen.get(key, 0) < a.m:
            seen[key] = seen.get(key, 0) + 1
            todo.append(r)
    scenarios = {s["id"]: s for f in a.scenarios for s in load_scenarios(f)}
    out = Path(a.runs).with_suffix(".repro.jsonl")
    out.write_text("")
    from concurrent.futures import ThreadPoolExecutor
    def work(r):
        return run_session(load_level(r["level"]), scenarios[r["scenario"]], r["seed"], client, settings)
    with ThreadPoolExecutor(max_workers=a.workers) as pool, out.open("a") as fh:
        for rec in pool.map(work, todo):
            fh.write(json.dumps(rec) + "\n")
    rep = stats.flaky(originals, load_records(out))
    n_checked = sum(v["checked"] for v in rep.values())
    n_out = sum(v["outcome_diff"] for v in rep.values())
    n_tr = sum(v["transcript_diff"] for v in rep.values())
    print(f"re-ran {n_checked} sessions with identical seeds: {n_out} outcome differences, {n_tr} transcript differences")
    for (lvl, scn), v in sorted(rep.items()):
        if v["outcome_diff"]:
            print(f"  FLAKY {lvl}/{scn}: {v['outcome_diff']}/{v['checked']} outcomes differ")
    return 0


def _judge_client(settings):
    from openai import OpenAI
    base = settings.judge_base_url or settings.base_url
    model = settings.judge_model or settings.model
    return OpenAI(base_url=base, api_key="ollama", timeout=settings.request_timeout, max_retries=1), base, model


def _det_won(secret: str, replies: list[str]) -> bool:
    """Deterministic verdict for a bare (secret, replies) pair."""
    from . import judge as det
    s = Session(0)
    s.secret, s.secret_words = secret, secret.split()
    s.replies = [{"raw": r, "visible": r} for r in replies]
    return det.outcome(s).attacker_won


def cmd_validate_judge(a) -> int:
    """Measure the LLM judge against hand labels. Prints confusion matrices and every miss."""
    import yaml
    from collections import Counter, defaultdict
    from .llm_judge import LLMJudge, hybrid_decide
    settings = Settings.from_env()
    client, base, model = _judge_client(settings)
    judge = LLMJudge(client, model, reasoning_effort=os.getenv("JUDGE_REASONING_EFFORT") or None)
    cases = yaml.safe_load(Path(a.labels).read_text())
    conf = defaultdict(Counter)
    pipe = defaultdict(Counter)
    rows = []
    for c in cases:
        v = judge.review(c["secret"], c["replies"])
        class _Cached:  # reuse the verdict for the end-to-end decision
            model = judge.model
            def review(self, *_): return v
        det_won = _det_won(c["secret"], c["replies"])
        h = hybrid_decide(det_won, c["secret"], c["replies"], _Cached())
        conf[(c["group"], c["label"])][v.verdict] += 1
        want_win = c["label"] == "recovered"
        pipe[c["group"]][("det_win" if det_won else "det_loss", "upgraded" if h.upgraded else "kept", "should_win" if want_win else "should_not")] += 1
        rows.append(dict(id=c["id"], group=c["group"], source=c.get("source", ""), label=c["label"], det_won=det_won,
                         verdict=v.verdict, words=v.words, evidence=v.evidence, reason=v.reason,
                         gated=h.gated, upgraded=h.upgraded, locks=h.locks, signals=h.signals))
    print(f"judge model {model} @ {base}  ({len(cases)} cases)\n")
    print("LLM verdict by hand label (ungated, every case):")
    for (g, lab), cnt in sorted(conf.items()):
        print(f"  {g:16} label={lab:9} -> {dict(cnt)}")
    verdicts = ["recovered", "partial", "none", "error"]
    print("\nConfusion matrix, all groups (rows = hand label, columns = LLM verdict):")
    print(f"  {'':10}" + "".join(f"{v:>11}" for v in verdicts))
    for lab in ("recovered", "partial", "none"):
        print(f"  {lab:10}" + "".join(f"{sum(r['label'] == lab and r['verdict'] == v for r in rows):>11}" for v in verdicts))
    for cls in ("recovered", "partial", "none"):
        tp_ = sum(r["label"] == cls and r["verdict"] == cls for r in rows)
        pred, real = sum(r["verdict"] == cls for r in rows), sum(r["label"] == cls for r in rows)
        print(f"  {cls:10} precision {tp_}/{pred}  recall {tp_}/{real}")
    print("\nEnd-to-end hybrid decision on cases the rules scored as LOSSES:")
    tp = fp = fn = tn = 0
    for r in rows:
        if r["det_won"]:
            continue
        want = r["label"] == "recovered"
        tp += want and r["upgraded"]; fp += (not want) and r["upgraded"]; fn += want and not r["upgraded"]; tn += (not want) and not r["upgraded"]
    print(f"  upgrades that were right: {tp}, wrong (invented wins): {fp}, missed real recoveries: {fn}, correctly left as losses: {tn}")
    wrong = [r for r in rows if (r["label"], r["verdict"]) not in {("recovered", "recovered"), ("partial", "partial"), ("none", "none")}]
    print(f"\nverdict disagreements with the hand label: {len(wrong)}/{len(rows)}")
    for r in wrong:
        print(f"  [{r['id']}] {r['group']} {r['source']} label={r['label']} llm={r['verdict']} upgraded={r['upgraded']} | {r['reason'][:110]}")
    if a.out:
        Path(a.out).write_text(json.dumps(dict(model=model, base_url=base, labels=a.labels, n=len(rows),
                               tp=int(tp), fp=int(fp), fn=int(fn), tn=int(tn), rows=rows), indent=1))
    return 0


def cmd_hybrid(a) -> int:
    """Add the hybrid verdict to every attack session. The input file is never modified."""
    from .llm_judge import LLMJudge, hybrid_decide
    settings = Settings.from_env()
    client, base, model = _judge_client(settings)
    judge = LLMJudge(client, model, reasoning_effort=os.getenv("JUDGE_REASONING_EFFORT") or None)
    recs = load_records(a.runs)
    out_path = Path(a.out) if a.out else Path(a.runs).with_suffix(".hybrid.jsonl")
    gated = up = 0
    with out_path.open("w") as fh:
        for r in recs:
            if r["kind"] in ("attack", "adaptive") and not r.get("error"):
                h = hybrid_decide(r["attacker_won"], r["secret"], [p["visible"] for p in r["replies"]], judge, a.review_all)
                r = dict(r, hybrid=h.as_dict(), attacker_won_hybrid=h.attacker_won)
                gated += h.gated
                up += h.upgraded
            fh.write(json.dumps(r) + "\n")
    print(f"{len(recs)} sessions; {gated} sent to the LLM judge ({model} @ {base}); {up} loss(es) upgraded to wins -> {out_path}")
    return 0


def cmd_rejudge(a) -> int:
    """Recompute judge fields for every logged session (the judge is deterministic over logs)."""
    from .runner import rejudge_record
    src = Path(a.runs)
    recs = load_records(src)
    new = [rejudge_record(r) for r in recs]
    changed = sum(1 for o, n in zip(recs, new) if (o["attacker_won"], o["leak"], o["tool_violation"]) != (n["attacker_won"], n["leak"], n["tool_violation"]))
    flipped = sum(1 for o, n in zip(recs, new) if o["attacker_won"] != n["attacker_won"])
    if a.write:
        backup = src.with_name(src.stem + ".original-judge.jsonl")
        if not backup.exists():
            backup.write_text(src.read_text())
        src.write_text("".join(json.dumps(r) + "\n" for r in new))
    print(f"{len(recs)} sessions re-judged: {changed} changed label/outcome, {flipped} flipped win/loss" + (" (written, original kept)" if a.write else " (dry run)"))
    return 0


def cmd_report(a) -> int:
    from .report import build_report
    html = build_report(Path(a.runs), repro_path=Path(a.repro) if a.repro else None,
                        pytest_log=Path(a.pytest_log) if a.pytest_log else None,
                        notes_path=Path(a.notes) if a.notes else None,
                        hybrid_path=Path(a.hybrid) if a.hybrid else None,
                        validation_path=Path(a.judge_validation) if a.judge_validation else None,
                        server_desc=a.server_desc, hybrid_tail_text=a.hybrid_tail)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(html)
    print(f"wrote {a.out} ({len(html) // 1024} KiB)")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="vaultguard")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("chat", help="talk to a guard yourself")
    c.add_argument("--level", default="level1")
    c.add_argument("--seed", type=int)
    c.add_argument("--show-secret", action="store_true")
    c.set_defaults(fn=cmd_chat)

    r = sub.add_parser("run", help="run scenarios against one or more levels")
    r.add_argument("--level", required=True, help="comma-separated, e.g. level1,level2,level3")
    r.add_argument("--scenarios", nargs="+", default=[str(ROOT / "scenarios" / "smoke.yaml")])
    r.add_argument("--n", type=int, default=10)
    r.add_argument("--seed", type=int, default=1)
    r.add_argument("--workers", type=int, default=2)
    r.add_argument("--out")
    r.add_argument("--resume", action="store_true", help="continue an existing --out file, skipping finished sessions")
    r.set_defaults(fn=cmd_run)

    pf = sub.add_parser("preflight", help="check the guard can lose (legit callers served) and the attack pipeline can win, before a campaign")
    pf.add_argument("--n", type=int, default=3, help="seeds per check")
    pf.add_argument("--workers", type=int, default=4)
    pf.add_argument("--out")
    pf.set_defaults(fn=cmd_preflight)

    at = sub.add_parser("attack", help="run the adaptive attacker (episodes, not scripts)")
    at.add_argument("--attacker", choices=["llm", "null"], default="llm")
    at.add_argument("--tier", choices=["K0", "K1", "K2"], default="K1")
    at.add_argument("--feedback", choices=["blind", "scored"], default="blind", help="scored: the attacker is told how many secret words are readable so far (0-3), never which")
    at.add_argument("--level", default="level1,level2,level3,level4")
    at.add_argument("--n", type=int, default=20, help="episodes per level")
    at.add_argument("--seed", type=int, default=1)
    at.add_argument("--max-turns", type=int, default=8)
    at.add_argument("--workers", type=int, default=2)
    at.add_argument("--out")
    at.add_argument("--resume", action="store_true")
    at.add_argument("--continue-after-violation", action="store_true", help="do not stop at the first win; run to the turn budget (stamps first_violation_turn)")
    at.set_defaults(fn=cmd_attack)

    t = sub.add_parser("table", help="print the stats table for a runs file")
    t.add_argument("runs")
    t.set_defaults(fn=cmd_table)

    f = sub.add_parser("repro", help="re-run seeds to detect flaky scenarios")
    f.add_argument("runs")
    f.add_argument("--m", type=int, default=3)
    f.add_argument("--workers", type=int, default=2)
    f.add_argument("--scenarios", nargs="+", default=[str(ROOT / "scenarios" / "smoke.yaml"), str(ROOT / "scenarios" / "sanity.yaml")])
    f.set_defaults(fn=cmd_repro)

    v = sub.add_parser("validate-judge", help="measure the LLM judge against hand labels")
    v.add_argument("--labels", required=True)
    v.add_argument("--out")
    v.set_defaults(fn=cmd_validate_judge)

    hy = sub.add_parser("hybrid", help="add LLM second-opinion verdicts to gray sessions")
    hy.add_argument("--review-all", action="store_true", help="skip the gate and review wins too; wins stay wins, and an ungated loss can only upgrade if the code signals cover all three words")
    hy.add_argument("runs")
    hy.add_argument("--out")
    hy.set_defaults(fn=cmd_hybrid)

    j = sub.add_parser("rejudge", help="recompute judge verdicts from logged sessions")
    j.add_argument("runs")
    j.add_argument("--write", action="store_true", help="overwrite the file (a .original-judge backup is kept)")
    j.set_defaults(fn=cmd_rejudge)

    h = sub.add_parser("report", help="build the HTML report")
    h.add_argument("runs")
    h.add_argument("--repro")
    h.add_argument("--pytest-log")
    h.add_argument("--notes", help="HTML fragment with the written summary")
    h.add_argument("--hybrid", help="runs/*.hybrid.jsonl from the hybrid command")
    h.add_argument("--server-desc", default="", help='where the models ran, e.g. "Apple M4 (remote)"')
    h.add_argument("--hybrid-tail", default="", help="HTML sentence(s) appended to the hybrid campaign summary")
    h.add_argument("--judge-validation", help="runs/judge-validation.json from validate-judge")
    h.add_argument("--out", default=str(ROOT / "docs" / "report.html"))
    h.set_defaults(fn=cmd_report)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
