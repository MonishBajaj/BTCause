"""KIOS executable template resolver (R5).

Resolves ``kios_lab://behavior/<schema>/vN`` to the same structural subtree
as ``build_inferred_behavior_subtree`` — equivalent trusted domain templates,
not reference-plan extraction.

Lives in the KIOS integration layer; core Registry does not import KIOS.
"""

from __future__ import annotations

import copy
import re
from typing import Any, Dict, List, Mapping, Optional, Set

from bt_registry.semantic.template import (
    STATUS_INVALID,
    STATUS_OK,
    STATUS_UNAVAILABLE,
    TemplateFootprint,
    TemplateResolution,
    compute_footprint,
    parse_template_ref,
    validate_no_hidden_repair,
)


RESOLVER_ID = "kios_executable_template_resolver"
SCHEME = "kios_lab"


def _free_vars_in_subtree(subtree: Mapping[str, Any]) -> Set[str]:
    """Detect unbound ``?var`` placeholders remaining in node names."""
    found: Set[str] = set()
    stack = [subtree]
    while stack:
        node = stack.pop()
        for key in ("name", "summary"):
            text = str(node.get(key) or "")
            for m in re.findall(r"\?[A-Za-z_][A-Za-z0-9_]*", text):
                found.add(m[1:])
        for child in node.get("children") or []:
            if isinstance(child, Mapping):
                stack.append(child)
    return found


class KiosExecutableTemplateResolver:
    """Deterministic adapter: template_ref + binding → KIOS skeleton subtree."""

    resolver_id = RESOLVER_ID

    def __init__(self) -> None:
        # Immutable skeletons only; always deepcopy on resolve (R6).
        self._skeleton_cache: Dict[tuple, Dict[str, Any]] = {}

    def supports_scheme(self, scheme: str) -> bool:
        return scheme == SCHEME

    def clear_template_cache(self) -> None:
        self._skeleton_cache.clear()

    def resolve(
        self,
        *,
        template_ref: str,
        schema_id: str,
        binding: Mapping[str, Any],
        version: int,
    ) -> TemplateResolution:
        parsed = parse_template_ref(template_ref)
        if parsed is None:
            return TemplateResolution(
                status=STATUS_INVALID,
                template_ref=template_ref,
                reasons=["unparseable_or_disallowed_ref"],
            )
        if parsed.scheme != SCHEME:
            return TemplateResolution(
                status=STATUS_INVALID,
                template_ref=template_ref,
                parsed=parsed,
                reasons=[f"scheme_not_kios:{parsed.scheme}"],
            )
        if parsed.schema_id != schema_id:
            return TemplateResolution(
                status=STATUS_INVALID,
                template_ref=template_ref,
                parsed=parsed,
                reasons=[f"resolver_schema_mismatch:{parsed.schema_id}"],
            )
        if parsed.version != int(version):
            return TemplateResolution(
                status=STATUS_INVALID,
                template_ref=template_ref,
                parsed=parsed,
                reasons=[f"resolver_version_mismatch:{parsed.version}"],
            )

        # Equivalent to existing inferred materializer (domain definition).
        # Import locally to keep Registry core free of KIOS.
        from btrace.integrations.kios.counterfactual_executor import (
            build_inferred_behavior_subtree,
        )

        cache_key = (template_ref, schema_id, int(version), tuple(sorted((str(k), str(v)) for k, v in binding.items())))
        cached = self._skeleton_cache.get(cache_key)
        if cached is not None:
            subtree = copy.deepcopy(cached)
        else:
            built = build_inferred_behavior_subtree(schema_id, binding)
            if built is None:
                return TemplateResolution(
                    status=STATUS_UNAVAILABLE,
                    template_ref=template_ref,
                    parsed=parsed,
                    reasons=["could_not_construct_domain_template"],
                )
            # Cache immutable skeleton; callers always receive a deep copy.
            self._skeleton_cache[cache_key] = copy.deepcopy(built)
            subtree = copy.deepcopy(built)

        free = _free_vars_in_subtree(subtree)
        if free:
            return TemplateResolution(
                status=STATUS_INVALID,
                template_ref=template_ref,
                parsed=parsed,
                reasons=[f"extra_free_variable:{v}" for v in sorted(free)],
            )

        # Deepcopy so Registry/semantic path never mutates shared templates
        subtree = copy.deepcopy(subtree)
        meta = dict(subtree.get("metadata") or {})
        meta["constructed_from"] = "REGISTRY_TEMPLATE_KIOS_RESOLVER"
        meta["resolver"] = self.resolver_id
        meta["template_ref"] = template_ref
        meta["equivalent_to"] = "EXISTING_INFERRED"
        subtree["metadata"] = meta

        footprint = compute_footprint(subtree, schema_id)
        hidden = validate_no_hidden_repair(footprint, schema_id)
        if hidden:
            return TemplateResolution(
                status=STATUS_INVALID,
                template_ref=template_ref,
                parsed=parsed,
                subtree=subtree,
                footprint=footprint,
                reasons=hidden,
            )

        return TemplateResolution(
            status=STATUS_OK,
            template_ref=template_ref,
            parsed=parsed,
            subtree=subtree,
            footprint=footprint,
            materialization_source="REGISTRY_TEMPLATE",
            provenance={
                "resolver": self.resolver_id,
                "equivalent_to": "EXISTING_INFERRED",
                "construction": "domain_world_definition_preconditions_effects",
                "no_reference_tree": True,
                "no_eval": True,
                "no_filesystem_code_exec": True,
            },
        )


_DEFAULT: Optional[KiosExecutableTemplateResolver] = None


def default_kios_resolver() -> KiosExecutableTemplateResolver:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = KiosExecutableTemplateResolver()
    return _DEFAULT


class SyntheticGenericTemplateResolver:
    """Cross-domain fixture resolver (workflow/toy) for R5 architecture tests.

    Not used in KIOS production replay. Builds a minimal single-behavior unit.
    """

    resolver_id = "synthetic_generic_template_resolver"

    def __init__(self, schemes: Optional[List[str]] = None) -> None:
        self._schemes = set(schemes or ["workflow", "toy", "generic"])

    def supports_scheme(self, scheme: str) -> bool:
        return scheme in self._schemes

    def resolve(
        self,
        *,
        template_ref: str,
        schema_id: str,
        binding: Mapping[str, Any],
        version: int,
    ) -> TemplateResolution:
        parsed = parse_template_ref(template_ref)
        if parsed is None or parsed.schema_id != schema_id:
            return TemplateResolution(
                status=STATUS_INVALID,
                template_ref=template_ref,
                reasons=["synthetic_ref_invalid"],
            )
        # Optional malicious/extra actions via binding flag for negative tests
        extra_actions = list(binding.get("__extra_actions__") or [])
        free_vars = list(binding.get("__inject_free_vars__") or [])
        params = [
            f"{k}={v}"
            for k, v in binding.items()
            if not str(k).startswith("__") and v not in (None, "")
        ]
        sig = f"{schema_id}({', '.join(params)})" if params else schema_id
        seq_children: List[Dict[str, Any]] = [
            {
                "summary": f"synthetic action {sig}",
                "name": f"action: {sig}",
                "type_name": "action",
            }
        ]
        for extra in extra_actions:
            seq_children.append(
                {
                    "summary": f"hidden repair {extra}",
                    "name": f"action: {extra}()",
                    "type_name": "action",
                }
            )
        for fv in free_vars:
            seq_children.append(
                {
                    "summary": f"unbound ?{fv}",
                    "name": f"action: ghost(?{fv})",
                    "type_name": "action",
                }
            )
        subtree: Dict[str, Any] = {
            "summary": f"synthetic selector {sig}",
            "name": f"selector: {sig}",
            "type_name": "selector",
            "children": [
                {
                    "summary": f"synthetic sequence {sig}",
                    "name": f"sequence: {sig}",
                    "type_name": "sequence",
                    "children": seq_children,
                }
            ],
            "metadata": {
                "constructed_from": "SYNTHETIC_GENERIC_TEMPLATE",
                "binding": {k: v for k, v in binding.items() if not str(k).startswith("__")},
            },
        }
        if free_vars:
            return TemplateResolution(
                status=STATUS_INVALID,
                template_ref=template_ref,
                parsed=parsed,
                subtree=subtree,
                reasons=[f"extra_free_variable:{v}" for v in free_vars],
            )
        footprint = compute_footprint(subtree, schema_id)
        hidden = validate_no_hidden_repair(footprint, schema_id)
        if hidden:
            return TemplateResolution(
                status=STATUS_INVALID,
                template_ref=template_ref,
                parsed=parsed,
                subtree=subtree,
                footprint=footprint,
                reasons=hidden,
            )
        return TemplateResolution(
            status=STATUS_OK,
            template_ref=template_ref,
            parsed=parsed,
            subtree=subtree,
            footprint=footprint,
            provenance={"resolver": self.resolver_id},
        )
