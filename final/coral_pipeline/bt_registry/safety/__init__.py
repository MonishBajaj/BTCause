"""Registry Phase R0 safety baseline — boundaries only, no causal integration."""

from bt_registry.safety.forbidden_flows import (
    FORBIDDEN_CAUSAL_FIELDS,
    ForbiddenRegistryFlowError,
    assert_no_forbidden_causal_payload,
    strip_forbidden_for_causal_view,
)
from bt_registry.safety.registry_mode import (
    MODE_OFF,
    MODE_PASSIVE,
    RegistryMode,
    get_registry_mode,
    require_passive_or_off,
    set_registry_mode,
)

__all__ = [
    "FORBIDDEN_CAUSAL_FIELDS",
    "ForbiddenRegistryFlowError",
    "MODE_OFF",
    "MODE_PASSIVE",
    "RegistryMode",
    "assert_no_forbidden_causal_payload",
    "get_registry_mode",
    "require_passive_or_off",
    "set_registry_mode",
    "strip_forbidden_for_causal_view",
]
