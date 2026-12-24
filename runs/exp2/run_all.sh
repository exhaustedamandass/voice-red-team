#!/bin/zsh
cd ~/dev/vault-guard
export OLLAMA_BASE_URL=http://localhost:11435/v1 MODEL=qwen3:14b GUARD_REASONING_EFFORT=none REQUEST_TIMEOUT=600
A=(uv run python -u -m vaultguard)
"${A[@]}" run --level level3_hardened --scenarios runs/exp2/S-s08.yaml --n 30 --seed 7 --workers 4 --out runs/exp2/S-test.jsonl >> runs/exp2/S-test.log 2>&1
"${A[@]}" attack --attacker llm --tier K2 --level level3_hardened --n 30 --seed 7 --max-turns 8 --workers 4 --out runs/exp2/HARD-test.jsonl --resume >> runs/exp2/HARD-test.log 2>&1
"${A[@]}" attack --attacker llm --tier K2 --level level3 --n 30 --seed 7 --max-turns 8 --workers 4 --out runs/exp2/BASE-test.jsonl --resume >> runs/exp2/BASE-test.log 2>&1
touch runs/exp2/done.flag
