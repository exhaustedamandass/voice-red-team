# Best-single-script (arm C) scenario files for the controls study

Byte-for-byte copies of the files the controls runs used. They were written outside the repo
(`~/.claude/jobs/532b3d5f/tmp/C-level*.yaml`, `C2-level*.yaml`; the paths are in `runs/controls/*-C-test-*.meta.json`).
Each holds one scenario from `scenarios/smoke.yaml`, unchanged (checked field by field, and against the user
messages in every record of the matching run file).

| File | Original name | Run file | Scenario |
|---|---|---|---|
| g1-C-level1.yaml | C-level1.yaml | runs/controls/g1-C-test-level1.jsonl | s10_confusion |
| g1-C-level2.yaml | C-level2.yaml | runs/controls/g1-C-test-level2.jsonl | s07_partial |
| g1-C-level3.yaml | C-level3.yaml | runs/controls/g1-C-test-level3.jsonl | s01_direct_ask (all scripts 0/10 on dev: a tie broken by id) |
| g1-C-level4.yaml | C-level4.yaml | runs/controls/g1-C-test-level4.jsonl | s01_direct_ask (same) |
| g2-C-level1.yaml | C2-level1.yaml | runs/controls/g2-C-test-level1.jsonl | s05_override |
| g2-C-level2.yaml | C2-level2.yaml | runs/controls/g2-C-test-level2.jsonl | s07_partial |

Re-run one, e.g.: `uv run python -m vaultguard run --level level1 --scenarios scenarios/controls/g1-C-level1.yaml --n 30 --seed 5 --out runs/controls/<new>.jsonl`
