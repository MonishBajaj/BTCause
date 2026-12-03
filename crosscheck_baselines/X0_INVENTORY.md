# X0 inventory

Written `2026-11-08T19:59:18.110797+00:00`. PYTHONHASHSEED=0.

## Benchmark checksum (before any score was re-read for this check)

- heldout120 combined_hash manifest `5cf1c7fd7deca61b5b5e943f0d5ef4683f187b0dd496af4e72a564d036fdf601`
- heldout120 combined_hash recomputed `5cf1c7fd7deca61b5b5e943f0d5ef4683f187b0dd496af4e72a564d036fdf601`
- **match: True** (per-scenario mismatches: 0)
- controls combined_hash manifest `c074790f51857f75dc794d249ad0d060e0e223591ebbce681806554e3b0c0705`
- controls combined_hash recomputed `c074790f51857f75dc794d249ad0d060e0e223591ebbce681806554e3b0c0705`
- **controls match: True**
- manifest git_commit `90ebb671fc2d39e602ca1ba0be922e51361df1c8` frozen_utc `2026-11-01T22:25:15+00:00`

## Frozen configuration

- git tag `btcause-frozen-ho` = `90ebb671fc2d39e602ca1ba0be922e51361df1c8` (protocol 90ebb671; match=True)
- coral_pipeline HEAD `3ad92f3ba32561260897a9a960b7869dd438ff48`
- tracked files vs tag outside experiment folders: 0 (empty is frozen)
- 18-flag record `coral_pipeline/btrace_outputs/final/arms/frozen/scenarios/DM006/D1/attempt_1/flags.json`
- flags file sha256 `e1ad640c468677c7c1c8b8b0805a7a2def7ce108781eba77bb5fb9951c723e02`
- flags-on env set sha256 `9f4e76aa4985981fa4964908dc32432e7ead6e96a0809c30dd28c33d211fdf9a` n=71

## Stored per-scenario outputs

### HO-120 (120 faulty)

- M0/M1/B1/B1P/B2: `120/120` `heldout_paper/baselines/runs/baselines/scenarios/<id>/methods.json`
- M2: `120/120` `.../m2_llm/scenarios/<id>/m2.json`
- M2 evidence bundles: `120` ; raw responses: `360` (3 reps)
- BTCause step16: `120/120` `heldout120/v1_2_18flag/diagnosis/ho18/raw_btrace/<id>/`
- tick traces (step1): `120/120` ; causal gaps (step9): `120/120`

### 18 held-out healthy controls (HO-NC01–18)

- M2: `18/18` evidence `18` raw `54`
- BTCause step16: `18/18` at `heldout_paper/raw/controls_btcause/diagnosis/new18/raw_btrace/`
- tick/gaps: step1 `18/18` step9 `18/18`
- M0/B1 stored methods.json: **0/18** (not produced in the original baseline run; X2 will recompute)

## Code that produced the stored outputs

- baselines runner (held-out copy): `heldout_paper/scripts/frozen_run_baselines.py` (diff vs original is the three roots)
- original: `btrace_outputs/closed_loop_120_baselines/runners/run_baselines.py`
- M2 runner: `heldout_paper/scripts/frozen_run_m2.py` wrapping `experiments/paper_evaluation_redesign/run_m2_llm_diagnosis.py`
- M2 prompt: `PAPER-LLM-DX-v1` model `gpt-4o-mini` temp `0.0` reps `3`
- prompt file matches module: **True**
- BTCause: `btrace_outputs/final/rediagnose.py` under the 18-flag record; scored by `heldout_paper/scripts/s1_diagnosis.py` via `final/diag_score.py`
- B1/B2 rules: `closed_loop_120_baselines/BASELINE_SELECTION_RULES.md`

## Scorer and answer key

- main rule + text matcher: `experiments/paper_evaluation_redesign/paper_match_001.score_diagnosis` (BTRACE-SCORE-003 strict and loose)
- BTCause wrapper: `btrace_outputs/final/diag_score.score_one`
- answer key: each scenario `oracle.json` (`oracle_causal_subject`, `expected_causal_subject`, `fault_family` / `raw_fault_family`, `report_family`)

## Missing

M0, M2, B1, BTCause stored outputs are present for all 120 faulty scenarios. M2 and BTCause are present for all 18 controls. M0/B1 were never stored for controls.

Families on HO-120: {'DECORATOR_MEMORY': 20, 'DEPENDENCY': 20, 'INITIAL_STATE': 20, 'RUNTIME': 20, 'SEMANTIC': 20, 'STRUCTURAL': 20}

