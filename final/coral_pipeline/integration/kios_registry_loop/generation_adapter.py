"""KIOS initial-generation adapter for Registry miss path (P9.3).

Invokes existing kios-main ``iterative_generation_ppt_ppl`` with null repair fields.
Does NOT import BTRACE modules.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

from integration.kios_registry_loop.models import KIOSGenerationResult

GeneratorCallable = Callable[[str, Mapping[str, Any]], Dict[str, Any]]

KIOS_GENERATION_ENTRYPOINT = (
    "kios_agent.kios_graph:iterative_generation_ppt_ppl "
    "(via LangChain invoke with null repair fields)"
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _load_openai_key() -> Optional[str]:
    if os.environ.get("OPENAI_API_KEY"):
        return os.environ["OPENAI_API_KEY"]
    env_path = _repo_root() / "kios-main" / ".env"
    if not env_path.is_file():
        return None
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("OPENAI_API_KEY=") and not line.strip().startswith("#"):
            value = line.split("=", 1)[1].strip().strip('"').strip("'")
            if value:
                os.environ["OPENAI_API_KEY"] = value
                return value
    return None


def _kios_data_dir() -> Optional[Path]:
    raw = os.environ.get("KIOS_DATA_DIR")
    if raw:
        return Path(raw.format(username=os.getlogin()))
    default = _repo_root() / "kios-main" / "data"
    return default if default.is_dir() else None


def is_live_generation_available() -> bool:
    """Return whether live KIOS generation dependencies appear configured."""
    return _load_openai_key() is not None and _kios_data_dir() is not None


def build_initial_generation_request(
    *,
    target: str,
    initial_world_state: Mapping[str, Any],
) -> Dict[str, Any]:
    """Canonical initial-generation payload (no repair context)."""
    return {
        "target": str(target),
        "initial_world_state": dict(initial_world_state),
        "runtime_world_state": None,
        "last_behavior_tree": None,
        "last_failed_node": None,
    }


def _import_generation_chain(model: str, temperature: float):
    from langchain_core.output_parsers import JsonOutputParser
    from langchain_openai import ChatOpenAI
    from kios_agent.kios_graph import iterative_generation_ppt_ppl

    return (
        iterative_generation_ppt_ppl
        | ChatOpenAI(model=model, temperature=temperature)
        | JsonOutputParser()
    )


def invoke_kios_initial_generation(
    *,
    target: str,
    initial_world_state: Mapping[str, Any],
    model: Optional[str] = None,
    temperature: float = 0.0,
) -> Dict[str, Any]:
    """Thin wrapper around existing KIOS iterative generation (initial mode only)."""
    if not is_live_generation_available():
        raise RuntimeError(
            "KIOS live generation unavailable: set OPENAI_API_KEY and KIOS_DATA_DIR"
        )
    request = build_initial_generation_request(
        target=target,
        initial_world_state=initial_world_state,
    )
    model_id = model or os.environ.get("KIOS_REPAIR_MODEL") or "gpt-4o-mini"
    chain = _import_generation_chain(model_id, temperature)
    response = chain.invoke(request)
    if not isinstance(response, dict):
        raise TypeError(f"expected dict from KIOS generator, got {type(response)!r}")
    return response


def _extract_tree(raw: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    tree = raw.get("behavior_tree")
    if isinstance(tree, dict) and tree.get("name"):
        return dict(tree)
    return None


def generate_kios_tree_for_registry(
    *,
    target: str,
    initial_world_state: Mapping[str, Any],
    generate_fn: Optional[GeneratorCallable] = None,
    model: Optional[str] = None,
    temperature: float = 0.0,
) -> KIOSGenerationResult:
    """Invoke KIOS initial generation and normalize the result."""
    run_id = uuid.uuid4().hex
    if generate_fn is not None:
        try:
            raw = generate_fn(str(target), initial_world_state)
        except Exception as exc:
            return KIOSGenerationResult(
                status="GENERATION_FAILED",
                generation_run_id=run_id,
                error=str(exc),
            )
        tree = _extract_tree(raw) if isinstance(raw, Mapping) else None
        if tree is None and isinstance(raw, Mapping) and raw.get("name"):
            tree = dict(raw)
        if tree is None:
            return KIOSGenerationResult(
                status="INVALID_GENERATION",
                generation_run_id=run_id,
                raw_generator_output=dict(raw) if isinstance(raw, Mapping) else None,
                error="generator did not return a behavior_tree dict",
            )
        return KIOSGenerationResult(
            status="GENERATED",
            tree=tree,
            generation_run_id=run_id,
            generator_metadata={"mode": "injected"},
            raw_generator_output=dict(raw) if isinstance(raw, Mapping) else None,
        )

    if not is_live_generation_available():
        return KIOSGenerationResult(
            status="UNAVAILABLE",
            generation_run_id=run_id,
            error="OPENAI_API_KEY and/or KIOS_DATA_DIR not configured",
        )
    try:
        raw = invoke_kios_initial_generation(
            target=target,
            initial_world_state=initial_world_state,
            model=model,
            temperature=temperature,
        )
    except Exception as exc:
        return KIOSGenerationResult(
            status="GENERATION_FAILED",
            generation_run_id=run_id,
            error=str(exc),
        )
    tree = _extract_tree(raw)
    if tree is None:
        return KIOSGenerationResult(
            status="INVALID_GENERATION",
            generation_run_id=run_id,
            raw_generator_output=dict(raw),
            error="missing or invalid behavior_tree in generator response",
        )
    return KIOSGenerationResult(
        status="GENERATED",
        tree=tree,
        generation_run_id=run_id,
        generator_metadata={
            "entrypoint": KIOS_GENERATION_ENTRYPOINT,
            "model": model or os.environ.get("KIOS_REPAIR_MODEL") or "gpt-4o-mini",
        },
        raw_generator_output=dict(raw),
    )
