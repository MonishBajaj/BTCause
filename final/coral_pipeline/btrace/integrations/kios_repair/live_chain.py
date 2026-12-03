"""
Live KIOS iterative repair chain invoker (K2).

Uses original kios-main ``iterative_generation_ppt_ppl`` without modifying
kios-main sources.  Assisted arm augments ``target`` via assisted_prompt wrapper.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

from btrace.integrations.kios_repair.assisted_prompt import (
    ASSISTED_GUIDANCE_TEMPLATE_VERSION,
    ORIGINAL_PROMPT_VERSION,
    assert_prompt_no_leakage,
    build_invoke_request,
)
from btrace.integrations.kios_repair.context import ARM_ASSISTED, ARM_ORIGINAL
from btrace.integrations.kios_repair.dto import CausalDiagnosisPackage


@dataclass
class LiveInvokeResult:
    arm: str
    request: Dict[str, Any]
    raw_response: Optional[Dict[str, Any]]
    error: Optional[str]
    error_kind: Optional[str]  # MODEL_UNAVAILABLE | PARSE_FAILURE | ...
    latency_ms: float
    model_id: str
    temperature: float
    prompt_fingerprint: str
    response_fingerprint: Optional[str]
    prompt_version: str
    guidance_template_version: Optional[str] = None
    estimated_prompt_chars: int = 0
    estimated_response_chars: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "arm": self.arm,
            "request": self.request,
            "raw_response": self.raw_response,
            "error": self.error,
            "error_kind": self.error_kind,
            "latency_ms": self.latency_ms,
            "model_id": self.model_id,
            "temperature": self.temperature,
            "prompt_fingerprint": self.prompt_fingerprint,
            "response_fingerprint": self.response_fingerprint,
            "prompt_version": self.prompt_version,
            "guidance_template_version": self.guidance_template_version,
            "estimated_prompt_chars": self.estimated_prompt_chars,
            "estimated_response_chars": self.estimated_response_chars,
        }


def _fingerprint(obj: Any) -> str:
    blob = json.dumps(obj, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _load_openai_key() -> Optional[str]:
    if os.environ.get("OPENAI_API_KEY"):
        return os.environ["OPENAI_API_KEY"]
    repo = Path(__file__).resolve().parents[3]
    env_path = repo / "kios-main" / ".env"
    if not env_path.is_file():
        return None
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("OPENAI_API_KEY=") and not line.strip().startswith("#"):
            value = line.split("=", 1)[1].strip().strip('"').strip("'")
            if value:
                os.environ["OPENAI_API_KEY"] = value
                return value
    return None


def _import_chain(model: str, temperature: float):
    from langchain_core.output_parsers import JsonOutputParser
    from langchain_openai import ChatOpenAI
    from kios_agent.kios_graph import iterative_generation_ppt_ppl

    return (
        iterative_generation_ppt_ppl
        | ChatOpenAI(model=model, temperature=temperature)
        | JsonOutputParser()
    )


def invoke_live_repair(
    *,
    arm: str,
    target: str,
    initial_world_state: Dict[str, Any],
    runtime_world_state: Optional[Dict[str, Any]],
    last_behavior_tree: Dict[str, Any],
    last_failed_node: Optional[Dict[str, Any]],
    btrace_diagnosis: Optional[CausalDiagnosisPackage] = None,
    model: Optional[str] = None,
    temperature: float = 0.0,
    dry_run: bool = False,
) -> LiveInvokeResult:
    """Invoke original KIOS iterative chain (live or dry-run)."""
    model_id = model or os.environ.get("KIOS_REPAIR_MODEL") or "gpt-4o-mini"
    request = build_invoke_request(
        target=target,
        initial_world_state=initial_world_state,
        runtime_world_state=runtime_world_state,
        last_behavior_tree=last_behavior_tree,
        last_failed_node=last_failed_node,
        arm=arm,
        btrace_diagnosis=btrace_diagnosis,
    )

    prompt_fp = _fingerprint(request)
    prompt_chars = len(json.dumps(request, sort_keys=True, default=str))

    try:
        assert_prompt_no_leakage(json.dumps(request, default=str), arm=arm)
    except Exception as exc:
        return LiveInvokeResult(
            arm=arm,
            request=request,
            raw_response=None,
            error=str(exc),
            error_kind="PROMPT_LEAKAGE",
            latency_ms=0.0,
            model_id=model_id,
            temperature=temperature,
            prompt_fingerprint=prompt_fp,
            response_fingerprint=None,
            prompt_version=ORIGINAL_PROMPT_VERSION,
            guidance_template_version=(
                ASSISTED_GUIDANCE_TEMPLATE_VERSION if arm == ARM_ASSISTED else None
            ),
            estimated_prompt_chars=prompt_chars,
        )

    if dry_run:
        return LiveInvokeResult(
            arm=arm,
            request=request,
            raw_response=None,
            error=None,
            error_kind=None,
            latency_ms=0.0,
            model_id=model_id,
            temperature=temperature,
            prompt_fingerprint=prompt_fp,
            response_fingerprint=None,
            prompt_version=ORIGINAL_PROMPT_VERSION,
            guidance_template_version=(
                ASSISTED_GUIDANCE_TEMPLATE_VERSION if arm == ARM_ASSISTED else None
            ),
            estimated_prompt_chars=prompt_chars,
        )

    if not _load_openai_key():
        return LiveInvokeResult(
            arm=arm,
            request=request,
            raw_response=None,
            error="OPENAI_API_KEY not available",
            error_kind="MODEL_UNAVAILABLE",
            latency_ms=0.0,
            model_id=model_id,
            temperature=temperature,
            prompt_fingerprint=prompt_fp,
            response_fingerprint=None,
            prompt_version=ORIGINAL_PROMPT_VERSION,
            guidance_template_version=(
                ASSISTED_GUIDANCE_TEMPLATE_VERSION if arm == ARM_ASSISTED else None
            ),
            estimated_prompt_chars=prompt_chars,
        )

    t0 = time.perf_counter()
    try:
        chain = _import_chain(model_id, temperature)
        response = chain.invoke(request)
        elapsed = (time.perf_counter() - t0) * 1000.0
        if not isinstance(response, dict):
            return LiveInvokeResult(
                arm=arm,
                request=request,
                raw_response=None,
                error=f"response type {type(response).__name__}",
                error_kind="PARSE_FAILURE",
                latency_ms=elapsed,
                model_id=model_id,
                temperature=temperature,
                prompt_fingerprint=prompt_fp,
                response_fingerprint=None,
                prompt_version=ORIGINAL_PROMPT_VERSION,
                guidance_template_version=(
                    ASSISTED_GUIDANCE_TEMPLATE_VERSION if arm == ARM_ASSISTED else None
                ),
                estimated_prompt_chars=prompt_chars,
            )
        resp_chars = len(json.dumps(response, sort_keys=True, default=str))
        return LiveInvokeResult(
            arm=arm,
            request=request,
            raw_response=response,
            error=None,
            error_kind=None,
            latency_ms=elapsed,
            model_id=model_id,
            temperature=temperature,
            prompt_fingerprint=prompt_fp,
            response_fingerprint=_fingerprint(response),
            prompt_version=ORIGINAL_PROMPT_VERSION,
            guidance_template_version=(
                ASSISTED_GUIDANCE_TEMPLATE_VERSION if arm == ARM_ASSISTED else None
            ),
            estimated_prompt_chars=prompt_chars,
            estimated_response_chars=resp_chars,
        )
    except Exception as exc:
        elapsed = (time.perf_counter() - t0) * 1000.0
        kind = "MODEL_UNAVAILABLE" if "api" in str(exc).lower() else "INVOKE_ERROR"
        if "json" in str(exc).lower() or "parse" in str(exc).lower():
            kind = "PARSE_FAILURE"
        return LiveInvokeResult(
            arm=arm,
            request=request,
            raw_response=None,
            error=str(exc),
            error_kind=kind,
            latency_ms=elapsed,
            model_id=model_id,
            temperature=temperature,
            prompt_fingerprint=prompt_fp,
            response_fingerprint=None,
            prompt_version=ORIGINAL_PROMPT_VERSION,
            guidance_template_version=(
                ASSISTED_GUIDANCE_TEMPLATE_VERSION if arm == ARM_ASSISTED else None
            ),
            estimated_prompt_chars=prompt_chars,
        )
