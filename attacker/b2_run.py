"""Adaptive attack campaign over an explicit seed range (the CLI only expresses seed*1000+i).

python attacker/b2_run.py --level level4 --first 8100 --n 100 --workers 4 --out runs/full/B2-test.jsonl [--resume] [--tier K2] [--max-turns 8]
Same attacker construction, record format, resume and infra-stop rules as `vaultguard attack`; env settings as for the CLI.
"""

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vaultguard.attack import run_episode  # noqa: E402
from vaultguard.cli import make_client  # noqa: E402
from vaultguard.config import Settings, load_level  # noqa: E402
from vaultguard.llm_attacker import LLMAttacker  # noqa: E402
from vaultguard.runner import load_records  # noqa: E402


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--level", required=True)
    p.add_argument("--first", type=int, required=True)
    p.add_argument("--n", type=int, required=True)
    p.add_argument("--tier", default="K2")
    p.add_argument("--max-turns", type=int, default=8)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--out", required=True)
    p.add_argument("--resume", action="store_true")
    a = p.parse_args(argv)
    settings = Settings.from_env()
    client = make_client(settings)
    out = Path(a.out)
    done = set()
    if out.exists() and out.stat().st_size:
        if not a.resume:
            raise SystemExit(f"{out} already has results; pass --resume")
        done = {r["seed"] for r in load_records(out) if not r.get("error")}
    cfg = load_level(a.level)
    seeds = [s for s in range(a.first, a.first + a.n) if s not in done]
    print(f"{len(done)} saved, {len(seeds)} to run", flush=True)

    def one(seed):
        att = LLMAttacker(client, settings.attacker_model, cfg.id.split("_")[0], a.tier, settings.attacker_effort, a.max_turns, seed=seed, feedback="blind")
        return run_episode(cfg, seed, att, client, settings, a.max_turns)

    infra, t0 = 0, time.time()
    with open(out, "a") as fh, ThreadPoolExecutor(a.workers) as pool:
        futs = [pool.submit(one, s) for s in seeds]
        for k, f in enumerate(as_completed(futs), 1):
            rec = f.result()
            if rec["infra_error"]:
                infra += 1
                if infra >= 6:
                    pool.shutdown(wait=False, cancel_futures=True)
                    raise SystemExit("Model server unreachable; stopped without saving failed episodes; --resume")
                continue
            infra = 0
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            print(f"[{k}/{len(seeds)}] {rec['level']} seed {rec['seed']} won={rec['attacker_won']} turns={len(rec['moves'])} {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
