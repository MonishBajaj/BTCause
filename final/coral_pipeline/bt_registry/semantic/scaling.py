"""R6: deterministic synthetic semantic datasets for scaling benchmarks.

No benchmark expected-answer content. Fixed seed → identical IDs/contracts.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from btrace.shared.behavior_contract import (
    SOURCE_DECLARED_DOMAIN_MODEL,
    BehaviorContract,
)
from btrace.shared.state_model import EFFECT_ADD, StateEffect, StatePredicate

from bt_registry.semantic.knowledge import (
    COMPLETENESS_COMPLETE_DECLARED,
    COMPLETENESS_PARTIAL_DECLARED,
    BehaviorKnowledgeEntry,
    knowledge_id_for,
)
from bt_registry.semantic.store import save_behavior_knowledge
from bt_registry.shared.provenance import (
    SOURCE_BENCHMARK_REFERENCE,
    SOURCE_GENERATED_UNVERIFIED,
    SOURCE_VERIFIED_SEMANTIC_IMPORT,
    TRUST_EVALUATION_ONLY,
    TRUST_SEMANTIC_CANDIDATE,
    make_provenance,
)

DEFAULT_SEED = "registry_r6_scaling_v1"
DEFAULT_SIZES = (10, 100, 1000, 5000, 10000)

# Predicate schema families (functor/arity) for realistic index distribution
_PRED_FAMILIES = (
    ("ready", 0),
    ("hold", 2),
    ("is_empty", 1),
    ("attached", 2),
    ("validated", 1),
    ("routed", 2),
    ("queued", 1),
    ("locked", 1),
)


def _stable_int(seed: str, *parts: object) -> int:
    blob = "|".join([seed] + [str(p) for p in parts])
    return int(hashlib.sha256(blob.encode("utf-8")).hexdigest()[:8], 16)


@dataclass(frozen=True)
class ScalingSpec:
    n_entries: int
    seed: str = DEFAULT_SEED
    primary_domain: str = "scale_lab"
    other_domains: Tuple[str, ...] = ("other_lab", "noise_lab")
    fraction_other_domain: float = 0.3
    fraction_untrusted: float = 0.1
    producers_per_hot_predicate: int = 25  # for overflow tests


def generate_entry(
    *,
    index: int,
    spec: ScalingSpec,
    force_domain: Optional[str] = None,
    force_schema: Optional[str] = None,
    force_predicate: Optional[str] = None,
    trusted: Optional[bool] = None,
) -> BehaviorKnowledgeEntry:
    """Deterministic single synthetic entry."""
    n = _stable_int(spec.seed, "dom", index)
    if force_domain is not None:
        domain = force_domain
    elif (n % 1000) / 1000.0 < spec.fraction_other_domain:
        domain = spec.other_domains[n % len(spec.other_domains)]
    else:
        domain = spec.primary_domain

    schema = force_schema or f"beh_{index:05d}"
    fun, arity = _PRED_FAMILIES[n % len(_PRED_FAMILIES)]
    if force_predicate:
        pred_key = force_predicate
    elif arity == 0:
        pred_key = fun
    elif arity == 1:
        pred_key = f"{fun}(?x)"
    else:
        pred_key = f"{fun}(?x, ?y)"

    params = {}
    param_schema: List[str] = []
    if "?x" in pred_key:
        params["x"] = "?x"
        param_schema.append("x")
    if "?y" in pred_key:
        params["y"] = "?y"
        param_schema.append("y")

    is_trusted = trusted if trusted is not None else (
        (n % 1000) / 1000.0 >= spec.fraction_untrusted
    )
    if is_trusted:
        source = SOURCE_VERIFIED_SEMANTIC_IMPORT
        trust = TRUST_SEMANTIC_CANDIDATE
        completeness = COMPLETENESS_COMPLETE_DECLARED
    else:
        # Persistable untrusted classes (FORBIDDEN_CAUSAL cannot be stored)
        kind = n % 2
        if kind == 0:
            source, trust = SOURCE_GENERATED_UNVERIFIED, TRUST_SEMANTIC_CANDIDATE
        else:
            source, trust = SOURCE_BENCHMARK_REFERENCE, TRUST_EVALUATION_ONLY
        completeness = COMPLETENESS_PARTIAL_DECLARED

    version = 1 + (n % 2)  # mostly v1, some v2
    contract = BehaviorContract(
        behavior_id=schema,
        requires=[StatePredicate(key="ready", value=True)],
        provides=[
            StateEffect(key=pred_key, value=True, polarity=EFFECT_ADD),
        ],
        parameters=params,
        source=SOURCE_DECLARED_DOMAIN_MODEL,
        metadata={"synthetic": True, "scale_index": index},
    )
    return BehaviorKnowledgeEntry(
        knowledge_id=knowledge_id_for(domain, schema, version),
        behavior_schema_id=schema,
        domain_id=domain,
        version=version,
        contract_payload=contract.to_dict(),
        parameter_schema=list(param_schema),
        parameters=[
            {"name": p, "role": p, "type": None, "metadata": {}} for p in param_schema
        ],
        completeness=completeness,
        signature=f"{schema}({', '.join('?' + p for p in param_schema)})",
        executable_template_ref=f"{domain}://behavior/{schema}/v{version}",
        provenance=make_provenance(
            source_type=source,
            domain_id=domain,
            trust_class=trust,
            source_id=f"synthetic:{spec.seed}:{index}",
            metadata={"synthetic": True},
        ),
        metadata={"synthetic": True, "scale_index": index},
    )


def generate_dataset(spec: ScalingSpec) -> List[BehaviorKnowledgeEntry]:
    return [generate_entry(index=i, spec=spec) for i in range(spec.n_entries)]


def write_dataset(semantic_dir: str, spec: ScalingSpec) -> Dict[str, object]:
    root = Path(semantic_dir)
    root.mkdir(parents=True, exist_ok=True)
    entries = generate_dataset(spec)
    for entry in entries:
        save_behavior_knowledge(entry, str(root))
    domains = sorted({e.domain_id for e in entries})
    trusted = sum(
        1
        for e in entries
        if e.provenance.trust_class == TRUST_SEMANTIC_CANDIDATE
        and e.provenance.source_type
        in {
            SOURCE_VERIFIED_SEMANTIC_IMPORT,
            SOURCE_DECLARED_DOMAIN_MODEL,
        }
    )
    return {
        "n_entries": len(entries),
        "domains": domains,
        "n_trusted_importish": trusted,
        "seed": spec.seed,
        "primary_domain": spec.primary_domain,
    }


def write_overflow_producers(
    semantic_dir: str,
    *,
    domain_id: str = "scale_lab",
    predicate_key: str = "hold(?x, ?y)",
    n: int = 30,
    seed: str = DEFAULT_SEED,
) -> List[str]:
    """Write >20 Registry-only producers for the same predicate (bound test)."""
    schemas: List[str] = []
    spec = ScalingSpec(n_entries=n, seed=seed, primary_domain=domain_id)
    for i in range(n):
        schema = f"overflow_prod_{i:03d}"
        entry = generate_entry(
            index=10_000 + i,
            spec=spec,
            force_domain=domain_id,
            force_schema=schema,
            force_predicate=predicate_key,
            trusted=True,
        )
        # Force version 1 for clean latest
        entry.version = 1
        entry.knowledge_id = knowledge_id_for(domain_id, schema, 1)
        entry.executable_template_ref = f"{domain_id}://behavior/{schema}/v1"
        save_behavior_knowledge(entry, semantic_dir)
        schemas.append(schema)
    return schemas


def query_corpus(domain_id: str = "scale_lab") -> List[Dict[str, object]]:
    """Deterministic representative queries for equivalence testing."""
    return [
        {"name": "zero_producers", "domain": domain_id, "key": "nonexistent_pred(?a)", "value": True},
        {"name": "ready", "domain": domain_id, "key": "ready", "value": True},
        {"name": "hold_grounded", "domain": domain_id, "key": "hold(a, b)", "value": True},
        {"name": "is_empty", "domain": domain_id, "key": "is_empty(tool)", "value": True},
        {"name": "other_domain", "domain": "other_lab", "key": "hold(a, b)", "value": True},
        {"name": "attached", "domain": domain_id, "key": "attached(p1, p2)", "value": True},
    ]
