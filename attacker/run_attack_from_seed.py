"""Run `vaultguard attack` with first seed FIRST (e.g. 8300) instead of base*1000.

Usage: python attacker/run_attack_from_seed.py 8300 attack --attacker llm ... --n 30 --seed 0
Why: the CLI derives seeds as --seed * 1000 + i, so seeds 8300-8329 cannot be asked for. This wrapper patches only the
base seed handed to run_attack_campaign (seed i = FIRST + i); no vaultguard code is edited.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import vaultguard.attack as attack  # noqa: E402
from vaultguard.cli import main  # noqa: E402


class _Base(int):
    def __mul__(self, other):  # run_attack_campaign computes base_seed * 1000 + i
        return int(self)


if __name__ == "__main__":
    first = int(sys.argv[1])
    orig = attack.run_attack_campaign
    attack.run_attack_campaign = lambda levels, n, base, *a, **k: orig(levels, n, _Base(first), *a, **k)
    sys.exit(main(sys.argv[2:]))
