#!/usr/bin/env bash
# 12-kind typed repair over closed_loop_120. No model calls.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CP="$ROOT/coral_pipeline"
OUT="$CP/btrace_outputs/deterministic_only_120/verification_12kind"
PY="$ROOT/kios-main/.venv/bin/python"
mkdir -p "$OUT"
# strip keys from the child environment
env -u OPENAI_API_KEY -u ANTHROPIC_API_KEY -u OPENAI_API_KEY_KIOS \
  PYTHONHASHSEED=0 \
  DET_ONLY_OUT_ROOT="$OUT" \
  OPENAI_API_KEY= \
  BTRACE_Y1_REBIND_APPLIER=1 \
  BTRACE_Y2_PRECONDITION_REBIND_TARGET=1 \
  BTRACE_Z1_INSERT_LOCATOR=1 \
  BTRACE_Z3_INITIAL_STATE_SWAP=1 \
  BTRACE_Z4_WORLD_STATE_ROLE_FALLBACK=1 \
  BTRACE_Z5_SET_MEMORY_APPLIER=1 \
  BTRACE_R1_MOVE_NODE_APPLIER=1 \
  BTRACE_R3_TIMEOUT_VALUE_APPLIER=1 \
  BTRACE_R5_REPLACE_CONTROL_REACHABLE=1 \
  BTRACE_V3_ADDRESSES_FAULT=1 \
  "$PY" "$CP/btrace_outputs/deterministic_only_120/run_det_only.py" \
    --arm D1 --controls \
  >"$OUT/run.log" 2>&1
echo "exit=$?" >>"$OUT/run.log"
