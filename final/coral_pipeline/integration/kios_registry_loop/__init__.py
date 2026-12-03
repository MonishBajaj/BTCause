"""KIOS ↔ Registry integration adapters (P9.2–P9.7)."""

from integration.kios_registry_loop.models import (
    KIOS_DOMAIN_ID,
    KIOSGenerationResult,
    KIOSRegistryLookupResult,
    KIOSRegistryProvisionResult,
    KIOSRegistryQuery,
    KIOSRepairGenerationResult,
    KIOSRepairOutcome,
    KIOSRepairPersistenceResult,
    KIOSClosedLoopResult,
    InMemoryRepairProvenance,
    KIOSTaskExecutionResult,
    KIOSTaskRepairExecutionResult,
    KIOSTreeValidationResult,
    MAX_REPAIR_ATTEMPTS,
    KiosExecutionPayload,
    KiosPlanLoadMetadata,
    LookupStatus,
)
from integration.kios_registry_loop.goal_adapter import (
    build_kios_registry_query,
    extract_kios_key_objects,
    normalize_kios_goal,
)
from integration.kios_registry_loop.generation_adapter import (
    KIOS_GENERATION_ENTRYPOINT,
    build_initial_generation_request,
    generate_kios_tree_for_registry,
    invoke_kios_initial_generation,
    is_live_generation_available,
)
from integration.kios_registry_loop.validation_adapter import (
    validate_kios_tree_for_registration,
    validate_kios_repair_candidate,
)
from integration.kios_registry_loop.registration_adapter import (
    KiosRegistrationError,
    register_kios_generated_plan,
)
from integration.kios_registry_loop.provision import (
    get_or_generate_kios_tree,
    handle_kios_registry_miss,
)
from integration.kios_registry_loop.registry_adapter import (
    build_kios_execution_payload,
    find_kios_registry_match,
)
from integration.kios_registry_loop.tree_adapter import (
    build_kios_plan_metadata,
    extract_kios_node_signature,
    load_kios_tree_from_plan,
    prepare_kios_registration,
    validate_kios_tree_minimal,
)
from integration.kios_registry_loop.execution_adapter import (
    KIOSExecutionResult,
    execute_kios_plan,
)
from integration.kios_registry_loop.lifecycle_adapter import transition_plan_lifecycle
from integration.kios_registry_loop.btrace_adapter import (
    KIOSBtraceDiagnosisResult,
    run_failure_btrace_diagnosis,
)
from integration.kios_registry_loop.writeback_adapter import (
    handle_kios_execution_failure,
    handle_kios_execution_success,
)
from integration.kios_registry_loop.task_execution import provision_and_execute_kios_task
from integration.kios_registry_loop.repair_adapter import (
    collect_repair_provenance_metadata,
    is_repair_eligible,
    repair_kios_plan_from_btrace,
)
from integration.kios_registry_loop.repair_flow import (
    handle_bounded_kios_repair,
    provision_execute_and_repair_kios_task,
)

from integration.kios_registry_loop.lifecycle_trace import (
    CallCounter,
    LifecycleTrace,
    derive_lifecycle_trace,
)
from integration.kios_registry_loop.repair_persist_flow import (
    provision_execute_repair_and_persist_kios_task,
)
from integration.kios_registry_loop.repair_registration_adapter import (
    register_successful_kios_repair,
)

__all__ = [
    "KIOS_DOMAIN_ID",
    "KIOS_GENERATION_ENTRYPOINT",
    "KIOSBtraceDiagnosisResult",
    "KIOSExecutionResult",
    "KIOSRepairGenerationResult",
    "KIOSRepairOutcome",
    "KIOSClosedLoopResult",
    "KIOSRepairPersistenceResult",
    "InMemoryRepairProvenance",
    "MAX_REPAIR_ATTEMPTS",
    "KIOSGenerationResult",
    "KIOSRegistryLookupResult",
    "KIOSRegistryProvisionResult",
    "KIOSRegistryQuery",
    "KIOSTaskExecutionResult",
    "KIOSTaskRepairExecutionResult",
    "KIOSTreeValidationResult",
    "KiosExecutionPayload",
    "KiosPlanLoadMetadata",
    "KiosRegistrationError",
    "LookupStatus",
    "CallCounter",
    "LifecycleTrace",
    "derive_lifecycle_trace",
    "collect_repair_provenance_metadata",
    "handle_bounded_kios_repair",
    "is_repair_eligible",
    "build_initial_generation_request",
    "build_kios_execution_payload",
    "build_kios_plan_metadata",
    "build_kios_registry_query",
    "execute_kios_plan",
    "extract_kios_key_objects",
    "extract_kios_node_signature",
    "find_kios_registry_match",
    "generate_kios_tree_for_registry",
    "get_or_generate_kios_tree",
    "handle_kios_execution_failure",
    "handle_kios_execution_success",
    "handle_kios_registry_miss",
    "invoke_kios_initial_generation",
    "is_live_generation_available",
    "load_kios_tree_from_plan",
    "normalize_kios_goal",
    "prepare_kios_registration",
    "provision_and_execute_kios_task",
    "provision_execute_and_repair_kios_task",
    "provision_execute_repair_and_persist_kios_task",
    "register_successful_kios_repair",
    "repair_kios_plan_from_btrace",
    "register_kios_generated_plan",
    "run_failure_btrace_diagnosis",
    "transition_plan_lifecycle",
    "validate_kios_repair_candidate",
    "validate_kios_tree_for_registration",
    "validate_kios_tree_minimal",
]
