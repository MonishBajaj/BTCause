#!/usr/bin/env python3
"""X0: checksum the held-out benchmark, then inventory stored outputs and code."""
from __future__ import annotations

import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib as L  # noqa: E402


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
    )
    return (r.stdout or r.stderr or "").strip()


def count_glob(root: Path, pattern: str) -> int:
    return sum(1 for _ in root.glob(pattern)) if root.is_dir() else 0


def exists_count(root: Path, ids: list, rel: str) -> tuple[int, list]:
    missing = []
    n = 0
    for sid in ids:
        p = root / sid / rel if rel else root / sid
        if p.is_file() or (not rel and p.is_dir()):
            n += 1
        else:
            missing.append(sid)
    return n, missing


def verify_corpus(scen_root: Path, manifest_path: Path, label: str) -> dict:
    man = L.read_json(manifest_path)
    ids = L.scenario_ids(scen_root)
    hashes = {}
    file_missing = []
    for sid in ids:
        sdir = scen_root / sid
        miss = [n for n in L.CONTENT_FILES if not (sdir / n).is_file()]
        if miss:
            file_missing.append({"scenario": sid, "missing_files": miss})
            continue
        hashes[sid] = L.content_hash(sdir)
    rec = man.get("per_scenario_content_hash") or {}
    mismatch = sorted(k for k in set(hashes) | set(rec) if hashes.get(k) != rec.get(k))
    combined = L.sha256_obj(hashes) if hashes else None
    return {
        "label": label,
        "manifest_path": str(manifest_path),
        "n_scenarios_hashed": len(hashes),
        "manifest_n_scenarios": man.get("n_scenarios"),
        "manifest_combined_hash": man.get("combined_hash"),
        "recomputed_combined_hash": combined,
        "combined_match": combined == man.get("combined_hash") and not mismatch and not file_missing,
        "n_per_scenario_mismatches": len(mismatch),
        "mismatch_ids": mismatch[:20],
        "n_missing_files": len(file_missing),
        "missing_files_sample": file_missing[:5],
        "manifest_git_commit": man.get("git_commit"),
        "frozen_utc": man.get("frozen_utc"),
        "hashed_files": man.get("hashed_files"),
    }


def main() -> int:
    os.environ.setdefault("PYTHONHASHSEED", "0")
    ho_ids = L.ho_ids()
    ctl_ids = L.ctl_ids()

    ho_ck = verify_corpus(L.HO_SCEN, L.HO_MANIFEST, "heldout120")
    ctl_ck = verify_corpus(L.CTL_SCEN, L.CTL_MANIFEST, "heldout_paper_controls")
    L.write_json(L.HERE / "CHECKSUM.json", {"heldout120": ho_ck, "controls": ctl_ck, "utc": L.utc()})

    if not ho_ck["combined_match"]:
        L.write_text(
            L.HERE / "X0_INVENTORY.md",
            "# X0 inventory — STOP\n\n"
            "Held-out benchmark checksum does not match the frozen manifest.\n\n"
            f"- manifest combined_hash: `{ho_ck['manifest_combined_hash']}`\n"
            f"- recomputed combined_hash: `{ho_ck['recomputed_combined_hash']}`\n"
            f"- per-scenario mismatches: {ho_ck['n_per_scenario_mismatches']} {ho_ck['mismatch_ids']}\n",
        )
        print("STOP: held-out benchmark checksum mismatch")
        print(ho_ck)
        return 2

    # flags set hash (env dict, not the wrapping file)
    flags_blob = L.read_json(L.FLAGS18)
    flags_env = {k: str(v) for k, v in (flags_blob.get("env") or {}).items() if k.startswith("BTRACE_")}
    flags_on = {k: v for k, v in flags_env.items() if v not in ("", "0", "false", "False")}

    tag = git(L.CP, "rev-parse", "btcause-frozen-ho^{commit}")
    head = git(L.CP, "rev-parse", "HEAD")
    changed = git(
        L.CP,
        "diff",
        "--name-only",
        "btcause-frozen-ho",
        "--",
        ".",
        ":(exclude)ho120",
        ":(exclude)heldout_paper",
        ":(exclude)docs/HO120_*",
        ":(exclude)docs/HELDOUT120_RESULTS.md",
    )
    changed_list = [ln for ln in changed.splitlines() if ln]

    runners_orig = L.CP / "btrace_outputs" / "closed_loop_120_baselines" / "runners"
    prompt_mod = L.CP / "experiments" / "paper_evaluation_redesign" / "run_m2_llm_diagnosis.py"
    prompt_txt = L.HP / "baselines" / "M2_PROMPT_TEMPLATE.txt"
    scorer = L.CP / "experiments" / "paper_evaluation_redesign" / "paper_match_001.py"
    diag_score = L.CP / "btrace_outputs" / "final" / "diag_score.py"
    rediag = L.CP / "btrace_outputs" / "final" / "rediagnose.py"

    # M2 prompt identity
    sys.path.insert(0, str(L.CP))
    from experiments.paper_evaluation_redesign import run_m2_llm_diagnosis as m2mod

    prompt_file_text = prompt_txt.read_text(encoding="utf-8") if prompt_txt.is_file() else None
    prompt_match = prompt_file_text == m2mod.PROMPT_TEMPLATE if prompt_file_text is not None else False

    n_methods, miss_methods = exists_count(L.BL_RUN / "scenarios", ho_ids, "methods.json")
    n_m2, miss_m2 = exists_count(L.M2_RUN / "scenarios", ho_ids, "m2.json")
    n_ev = count_glob(L.M2_RUN / "evidence_bundles", "*.json")
    n_raw = count_glob(L.M2_RUN / "raw_responses", "*.json")
    n_btc, miss_btc = exists_count(L.DIAG18_RAW, ho_ids, "step16_final_causal_diagnosis.json")
    n_tick, miss_tick = exists_count(L.DIAG18_RAW, ho_ids, "step1_tick_capture.json")
    n_gaps, miss_gaps = exists_count(L.DIAG18_RAW, ho_ids, "step9_causal_gaps.json")

    n_ctl_m2, miss_ctl_m2 = exists_count(L.CTL_M2 / "scenarios", ctl_ids, "m2.json")
    n_ctl_ev = count_glob(L.CTL_M2 / "evidence_bundles", "*.json")
    n_ctl_raw = count_glob(L.CTL_M2 / "raw_responses", "*.json")
    n_ctl_btc, miss_ctl_btc = exists_count(L.CTL_BTC_RAW, ctl_ids, "step16_final_causal_diagnosis.json")
    n_ctl_tick, miss_ctl_tick = exists_count(L.CTL_BTC_RAW, ctl_ids, "step1_tick_capture.json")
    n_ctl_gaps, miss_ctl_gaps = exists_count(L.CTL_BTC_RAW, ctl_ids, "step9_causal_gaps.json")

    # M0/B1 stored on controls?
    ctl_methods_n, miss_ctl_methods = exists_count(
        L.HP / "controls" / "baselines" / "runs" / "baselines" / "scenarios",
        ctl_ids,
        "methods.json",
    )

    families = Counter()
    for sid in ho_ids:
        families[L.family_of(sid)] += 1

    missing_core = {
        "M0_B1_HO120_methods.json": miss_methods,
        "M2_HO120": miss_m2,
        "BTCause_HO120_step16": miss_btc,
        "M2_controls": miss_ctl_m2,
        "BTCause_controls_step16": miss_ctl_btc,
    }
    stop_missing = {k: v for k, v in missing_core.items() if v}

    inv = {
        "utc": L.utc(),
        "pythonhashseed": os.environ.get("PYTHONHASHSEED"),
        "checksum": {"heldout120": ho_ck, "controls": ctl_ck},
        "flags18": {
            "path": str(L.FLAGS18),
            "file_sha256": L.sha256_file(L.FLAGS18),
            "env_set_sha256": L.sha256_obj(flags_on),
            "n_flags_on": len(flags_on),
            "ho18_FLAGS_AT_RUN": str(L.DIAG18 / "FLAGS_AT_RUN.json"),
            "controls_FLAGS_AT_RUN": str(L.CTL_BTC / "FLAGS_AT_RUN.json"),
        },
        "git": {
            "coral_pipeline_head": head,
            "tag_btcause_frozen_ho": tag,
            "protocol_commit": "90ebb671fc2d39e602ca1ba0be922e51361df1c8",
            "tag_matches_protocol": tag == "90ebb671fc2d39e602ca1ba0be922e51361df1c8",
            "diff_vs_tag_outside_experiment": changed_list,
        },
        "corpus": {
            "ho120_n": len(ho_ids),
            "controls_n": len(ctl_ids),
            "families": dict(families),
        },
        "stored_outputs": {
            "HO-120": {
                "M0_M1_B1_B1P_B2_methods_json": {"n": n_methods, "missing": miss_methods},
                "M2_m2_json": {"n" : n_m2, "missing": miss_m2},
                "M2_evidence_bundles": n_ev,
                "M2_raw_responses": n_raw,
                "BTCause_step16": {"n": n_btc, "missing": miss_btc},
                "tick_capture_step1": {"n": n_tick, "missing": miss_tick},
                "causal_gaps_step9": {"n": n_gaps, "missing": miss_gaps},
            },
            "controls_HO-NC": {
                "M0_B1_methods_json": {
                    "n": ctl_methods_n,
                    "missing_note": "never produced; baselines ran only on the 120 faulty scenarios",
                    "missing_count": len(ctl_ids) - ctl_methods_n,
                },
                "M2_m2_json": {"n": n_ctl_m2, "missing": miss_ctl_m2},
                "M2_evidence_bundles": n_ctl_ev,
                "M2_raw_responses": n_ctl_raw,
                "BTCause_step16": {"n": n_ctl_btc, "missing": miss_ctl_btc},
                "tick_capture_step1": {"n": n_ctl_tick, "missing": miss_ctl_tick},
                "causal_gaps_step9": {"n": n_ctl_gaps, "missing": miss_ctl_gaps},
            },
        },
        "code": {
            "frozen_run_baselines": str(L.HP / "scripts" / "frozen_run_baselines.py"),
            "frozen_run_m2": str(L.HP / "scripts" / "frozen_run_m2.py"),
            "original_run_baselines": str(runners_orig / "run_baselines.py"),
            "original_run_m2": str(runners_orig / "run_m2.py"),
            "diff_baselines": str(L.HP / "scripts" / "frozen_run_baselines.py.diff"),
            "diff_m2": str(L.HP / "scripts" / "frozen_run_m2.py.diff"),
            "baseline_selection_rules": str(
                L.CP / "btrace_outputs" / "closed_loop_120_baselines" / "BASELINE_SELECTION_RULES.md"
            ),
            "m2_module": str(prompt_mod),
            "m2_prompt_template_txt": str(prompt_txt),
            "m2_prompt_file_matches_module": prompt_match,
            "m2_model": m2mod.MODEL,
            "m2_temperature": m2mod.TEMPERATURE,
            "m2_reps": m2mod.REPS,
            "m2_prompt_id": m2mod.PROMPT_ID,
            "scorer_paper_match_001": str(scorer),
            "scorer_diag_score": str(diag_score),
            "rediagnose": str(rediag),
            "s1_diagnosis": str(L.HP / "scripts" / "s1_diagnosis.py"),
            "s2_s4_tables": str(L.HP / "scripts" / "s2_s4_tables.py"),
            "s3_controls": str(L.HP / "scripts" / "s3_controls.py"),
            "p3_rediag": str(L.HP / "scripts" / "p3_rediag.py"),
            "answer_key": "per-scenario oracle.json (oracle_causal_subject / expected_causal_subject / fault_family)",
        },
        "stored_score_tables": {
            "DIAGNOSIS_18FLAG": str(L.HP / "step1" / "DIAGNOSIS_18FLAG.json"),
            "BASELINES": str(L.HP / "step2" / "BASELINES.json"),
            "CONTROLS": str(L.HP / "step3" / "CONTROLS.json"),
            "PER_FAMILY_TYPE": str(L.HP / "step4" / "PER_FAMILY_TYPE.json"),
        },
        "missing_core_for_stop": stop_missing,
        "notes": [
            "M0/B1 stored outputs exist for the 120 faulty scenarios only.",
            "The 18 held-out healthy controls have stored M2 and BTCause; M0/B1 will be recomputed in X2.",
            "Scoring entry point for baselines: paper_match_001.score_diagnosis (BTRACE-SCORE-003 strict + loose).",
            "Scoring entry point for BTCause: final/diag_score.score_one -> cl120_lib.score_diagnosis (same SCORE-003, oracle with mutation site).",
        ],
    }
    L.write_json(L.HERE / "X0_INVENTORY.json", inv)

    lines = [
        "# X0 inventory",
        "",
        f"Written `{L.utc()}`. PYTHONHASHSEED={os.environ.get('PYTHONHASHSEED')}.",
        "",
        "## Benchmark checksum (before any score was re-read for this check)",
        "",
        f"- heldout120 combined_hash manifest `{ho_ck['manifest_combined_hash']}`",
        f"- heldout120 combined_hash recomputed `{ho_ck['recomputed_combined_hash']}`",
        f"- **match: {ho_ck['combined_match']}** (per-scenario mismatches: {ho_ck['n_per_scenario_mismatches']})",
        f"- controls combined_hash manifest `{ctl_ck['manifest_combined_hash']}`",
        f"- controls combined_hash recomputed `{ctl_ck['recomputed_combined_hash']}`",
        f"- **controls match: {ctl_ck['combined_match']}**",
        f"- manifest git_commit `{ho_ck['manifest_git_commit']}` frozen_utc `{ho_ck['frozen_utc']}`",
        "",
        "## Frozen configuration",
        "",
        f"- git tag `btcause-frozen-ho` = `{tag}` (protocol 90ebb671; match={tag == '90ebb671fc2d39e602ca1ba0be922e51361df1c8'})",
        f"- coral_pipeline HEAD `{head}`",
        f"- tracked files vs tag outside experiment folders: {len(changed_list)} (empty is frozen)",
        f"- 18-flag record `{L.FLAGS18.relative_to(L.REPO)}`",
        f"- flags file sha256 `{inv['flags18']['file_sha256']}`",
        f"- flags-on env set sha256 `{inv['flags18']['env_set_sha256']}` n={inv['flags18']['n_flags_on']}",
        "",
        "## Stored per-scenario outputs",
        "",
        "### HO-120 (120 faulty)",
        "",
        f"- M0/M1/B1/B1P/B2: `{n_methods}/120` `heldout_paper/baselines/runs/baselines/scenarios/<id>/methods.json`",
        f"- M2: `{n_m2}/120` `.../m2_llm/scenarios/<id>/m2.json`",
        f"- M2 evidence bundles: `{n_ev}` ; raw responses: `{n_raw}` (3 reps)",
        f"- BTCause step16: `{n_btc}/120` `heldout120/v1_2_18flag/diagnosis/ho18/raw_btrace/<id>/`",
        f"- tick traces (step1): `{n_tick}/120` ; causal gaps (step9): `{n_gaps}/120`",
        "",
        "### 18 held-out healthy controls (HO-NC01–18)",
        "",
        f"- M2: `{n_ctl_m2}/18` evidence `{n_ctl_ev}` raw `{n_ctl_raw}`",
        f"- BTCause step16: `{n_ctl_btc}/18` at `heldout_paper/raw/controls_btcause/diagnosis/new18/raw_btrace/`",
        f"- tick/gaps: step1 `{n_ctl_tick}/18` step9 `{n_ctl_gaps}/18`",
        f"- M0/B1 stored methods.json: **{ctl_methods_n}/18** (not produced in the original baseline run; X2 will recompute)",
        "",
        "## Code that produced the stored outputs",
        "",
        f"- baselines runner (held-out copy): `heldout_paper/scripts/frozen_run_baselines.py` (diff vs original is the three roots)",
        f"- original: `btrace_outputs/closed_loop_120_baselines/runners/run_baselines.py`",
        f"- M2 runner: `heldout_paper/scripts/frozen_run_m2.py` wrapping `experiments/paper_evaluation_redesign/run_m2_llm_diagnosis.py`",
        f"- M2 prompt: `{m2mod.PROMPT_ID}` model `{m2mod.MODEL}` temp `{m2mod.TEMPERATURE}` reps `{m2mod.REPS}`",
        f"- prompt file matches module: **{prompt_match}**",
        f"- BTCause: `btrace_outputs/final/rediagnose.py` under the 18-flag record; scored by `heldout_paper/scripts/s1_diagnosis.py` via `final/diag_score.py`",
        f"- B1/B2 rules: `closed_loop_120_baselines/BASELINE_SELECTION_RULES.md`",
        "",
        "## Scorer and answer key",
        "",
        "- main rule + text matcher: `experiments/paper_evaluation_redesign/paper_match_001.score_diagnosis` (BTRACE-SCORE-003 strict and loose)",
        "- BTCause wrapper: `btrace_outputs/final/diag_score.score_one`",
        "- answer key: each scenario `oracle.json` (`oracle_causal_subject`, `expected_causal_subject`, `fault_family` / `raw_fault_family`, `report_family`)",
        "",
        "## Missing",
        "",
    ]
    if stop_missing:
        lines.append("Core stored outputs missing (STOP candidates):")
        for k, v in stop_missing.items():
            lines.append(f"- {k}: {v}")
    else:
        lines.append(
            "M0, M2, B1, BTCause stored outputs are present for all 120 faulty scenarios. "
            "M2 and BTCause are present for all 18 controls. M0/B1 were never stored for controls."
        )
    lines += [
        "",
        f"Families on HO-120: {dict(families)}",
        "",
    ]
    L.write_text(L.HERE / "X0_INVENTORY.md", "\n".join(lines) + "\n")
    print("checksum heldout120 match", ho_ck["combined_match"], ho_ck["recomputed_combined_hash"])
    print("checksum controls match", ctl_ck["combined_match"], ctl_ck["recomputed_combined_hash"])
    print("missing core", stop_missing or "none")
    print("wrote X0_INVENTORY.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
