#!/usr/bin/env python3
"""Recompute the HO-120 paper numbers from the corpus and the saved artefacts.

Replay is the default: OPENAI_API_KEY is removed from the environment, and no
script here calls a model. ``--live`` keeps the key so an opt-in generator can
use it. The generators themselves are not part of this command.

Writes the step JSON the scripts already write under coral_pipeline/heldout_paper/,
then copies those files to <release>/out/.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CP = ROOT / "coral_pipeline"
HP = CP / "heldout_paper"
PY = sys.executable
SCRIPTS = HP / "scripts"

# Paper values from heldout_paper/RESULTS.md (HO-120, 18-flag stack).
EXPECTED = {
    "diagnosis_correct": 91,
    "diagnosis_wrong": 1,
    "diagnosis_unknown": 17,
    "diagnosis_multiple": 11,
    "diagnosis_precision": 0.9891,
    "diagnosis_accuracy": 0.7583,
    "controls_new_btcause_named": 0,
    "controls_new_llm_named": 18,
    "typed_fault_removed": 91,
    "typed_behaves_like_clean": 82,
    "physics_agreement_same_cause_and_bucket": 53,
    "physics_repaired_all_succeed": 44,
}


def env_for(live: bool) -> dict:
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("BTRACE_", "KIOS_", "PG_", "CL120_"))}
    env.pop("OPENAI_API_KEY", None)
    if live:
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            raise SystemExit("--live was set and OPENAI_API_KEY is not in the environment")
        env["OPENAI_API_KEY"] = key
    env["PYTHONHASHSEED"] = "0"
    env["PYTHONPATH"] = str(CP)
    env["BTCAUSE_PYTHON"] = PY
    env["BTCAUSE_PHYSICS_PYTHON"] = PY
    return env


def run(script: str, args: list[str], live: bool) -> None:
    cmd = [PY, str(SCRIPTS / script), *args]
    print("+", " ".join(cmd), flush=True)
    result = subprocess.run(cmd, cwd=str(CP), env=env_for(live))
    if result.returncode != 0:
        raise SystemExit(f"{script} exited {result.returncode}")


def copy_out(name: str, src: Path) -> None:
    dest = ROOT / "out" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)


def check(report: dict) -> None:
    diag = json.loads((HP / "step1" / "DIAGNOSIS_18FLAG.json").read_text())["summary"]
    controls = json.loads((HP / "step3" / "CONTROLS.json").read_text())
    repair = json.loads((HP / "step5" / "REPAIR.json").read_text())
    physics = json.loads((HP / "step6" / "PHYSICS.json").read_text())
    typed = repair["typed"]
    got = {
        "diagnosis_correct": diag["buckets"]["CORRECT"],
        "diagnosis_wrong": diag["buckets"]["WRONG"],
        "diagnosis_unknown": diag["buckets"]["UNKNOWN"],
        "diagnosis_multiple": diag["buckets"]["MULTIPLE"],
        "diagnosis_precision": diag["precision"],
        "diagnosis_accuracy": diag["accuracy"],
        "controls_new_btcause_named": controls["new"]["btcause_named"],
        "controls_new_llm_named": controls["new"]["llm_named"],
        "typed_fault_removed": typed["fault_removed"],
        "typed_behaves_like_clean": typed["behaves_like_clean"],
        "physics_agreement_same_cause_and_bucket": physics["agreement"]["same_cause_and_bucket"],
        "physics_repaired_all_succeed": physics["repaired"]["outcomes_all_runs"]["all succeed"],
    }
    bad = {k: {"expected": EXPECTED[k], "got": got[k]} for k in EXPECTED if got[k] != EXPECTED[k]}
    report["numbers"] = got
    report["mismatches"] = bad
    if bad:
        raise SystemExit("paper numbers did not match:\n" + json.dumps(bad, indent=2))


def reproduce_all(live: bool = False) -> None:
    raw = CP / "btrace_outputs/heldout120/v1_2_18flag/diagnosis/ho18/raw_btrace"
    run("s1_diagnosis.py", [str(raw), "DIAGNOSIS_18FLAG"], live)
    run("s2_s4_tables.py", [], live)
    run("s3_controls.py", [], live)
    run("s5_tables.py", [], live)
    run("s7_examples.py", [], live)
    run("s8_robustness.py", [], live)
    run("p6_analyze.py", [], live)
    run("make_results.py", [], live)
    report = {"live": live}
    check(report)
    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    for src, name in [
        (HP / "step1/DIAGNOSIS_18FLAG.json", "DIAGNOSIS_18FLAG.json"),
        (HP / "step2/BASELINES.json", "BASELINES.json"),
        (HP / "step3/CONTROLS.json", "CONTROLS.json"),
        (HP / "step4/PER_FAMILY_TYPE.json", "PER_FAMILY_TYPE.json"),
        (HP / "step5/REPAIR.json", "REPAIR.json"),
        (HP / "step6/PHYSICS.json", "PHYSICS.json"),
        (HP / "step7/EXAMPLES.json", "EXAMPLES.json"),
        (HP / "step8/ROBUSTNESS.json", "ROBUSTNESS.json"),
        (HP / "RESULTS.md", "RESULTS.md"),
        (HP / "step9/STEP9.json", "STEP9.json"),
        (HP / "step9/REPORT_ho138.json", "REPORT_ho138.json"),
    ]:
        if src.is_file():
            copy_out(name, src)
    (out / "REPRODUCE_REPORT.json").write_text(json.dumps(report, indent=2) + "\n")
    print("paper numbers match; wrote", out)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    live = "--live" in args
    which = [a for a in args if a != "--live"]
    target = which[0] if which else "all"
    if target == "all":
        reproduce_all(live)
        return 0
    dispatch = {
        "table2": lambda: run("s5_tables.py", [], live),          # repair
        "table3": lambda: run("p6_analyze.py", [], live),         # physics agreement
        "baselines": lambda: run("s2_s4_tables.py", [], live),
        "controls": lambda: run("s3_controls.py", [], live),
        "physics": lambda: run("p6_analyze.py", [], live),
        "examples": lambda: run("s7_examples.py", [], live),
        "robustness": lambda: run("s8_robustness.py", [], live),
        "results": lambda: run("make_results.py", [], live),
        "diagnosis": lambda: run(
            "s1_diagnosis.py",
            [str(CP / "btrace_outputs/heldout120/v1_2_18flag/diagnosis/ho18/raw_btrace"),
             "DIAGNOSIS_18FLAG"],
            live),
    }
    if target not in dispatch:
        raise SystemExit("unknown target %s; choices: all %s" % (target, " ".join(sorted(dispatch))))
    dispatch[target]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
