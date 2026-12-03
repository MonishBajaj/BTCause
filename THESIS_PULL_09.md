# THESIS_PULL_09 — confidence and scores in selection

Generated 2026-10-20. Read-only. No model calls, no code changes, no reruns.

Configuration: `closed_loop_120_run/`. Long listings: `THESIS_PULL_09.json`.
- Overlay: `v13+H4+B2_REMEDY+J1+K1+L1+L3+I2+M2+L3S+CE+P2+P2S+Q1+R1+Q1R+A9C+S1+S2+S3+T1+T1H+H2T+U1+L4+U2+W1+X1A+X1C+X2+X2A (H5 off, I1 off, L2 off)`
- Provenance: `coral_pipeline/btrace_outputs/closed_loop_120_run/RUN_PROVENANCE.json` · sha256 `e52c7c4e95d4e59a72227f952185f3cf30b1e9f51fac7bb13576b7e053596210` · unit: 1 provenance · **transcribed**
- Flags (M1/P2/P2S/T2/N1/A7/A6): False/True/True/False/False/True/True · `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/RUN_INDEX.json` · sha256 `f610203274611730c6900e728c92ff9bcf667a6f16c91dd0e7b43c545b9cc4ee` · **transcribed**

---

# 1. `confidence_layer.py`

Module: `coral_pipeline/btrace/shared/confidence_layer.py` · sha256 `82968ff09e7d8a52a7cc126687d67d2a357cef1aec2e8cd5ba849ae5c8e3830e` · **transcribed**

```
"""Confidence ranking over an existing BTCause package.

The layer scores candidates the pipeline already produced. It does not select
a root, does not rewrite ``primary_root_cause_v2``, and does not read the
oracle. A caller attaches the ranking beside the diagnosis.
"""
```

Attach API (reports only; does not rewrite primary):

`coral_pipeline/btrace/shared/confidence_layer.py:455-477`

```
def attach_ranking(diagnosis: Mapping[str, Any], ranking: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Copy the diagnosis and add the ranking. The promoted cause is not rewritten."""
    attached = dict(diagnosis)
    payload: Dict[str, Any] = {
        "reports_only": True,
        "promotes": False,
        "temperature_applied": True,
        "none_of_these": NONE_OF_THESE,
        "ranked": [dict(row) for row in ranking],
    }
    from btrace.shared.feature_flags import t2_enabled

    if t2_enabled():
        report = top2_report(ranking)
        payload["top2_reporting"] = True
        payload["top_real"] = report["top_real"]
        payload["none_of_these_line"] = report["none_of_these"]
        payload["n_real"] = report["n_real"]
    attached["confidence_ranking"] = payload
    for key in ("primary_root_cause_v2", "primary_root_cause_v2_display", "validation_class", "cause_type"):
        if key in diagnosis and attached.get(key) != diagnosis.get(key):
            raise RuntimeError(f"confidence layer changed {key}")
    return attached
```

**Call sites.** `closed_loop_120_run` does not call `attach_ranking` / `rank_candidates`. Separate eval harnesses do (e.g. `v13_benchmark_120/run_confidence_layer.py`, `sealed60_*/run_sealed60.py`). In the repair package path, `remedy_pairing.py` imports `top2_report` for provisional P2/M1 pairing when a ranking already exists.

`coral_pipeline/btrace/integrations/kios_repair/remedy_pairing.py:1176-1209` · sha256 `1301a4d74082aef4c11e417d7ec223add85ef117e2787d7148b40be6815b3eff`

```
def _provisional_pairing_from_confidence(
    pkg: CausalDiagnosisPackage,
    artifacts: Mapping[str, Any],
    *,
    skeleton: Optional[Mapping[str, Any]],
    max_retries: int,
    prefer_top_real: bool = False,
    require_t2: bool = False,
    top_real_first_only: bool = False,
    structural_fallback: bool = False,
    provenance_tag: str = "BTRACE_M1_PROVISIONAL_REMEDY",
) -> Optional[Dict[str, Any]]:
    """Build a provisional remedy_pairing from confidence ranking, or None.

    When ``prefer_top_real`` is set (P2), contenders are T2 ``top_real`` rows
    (NONE_OF_THESE never occupies the slot). Otherwise (M1) uses full ``ranked``
    including possible NONE_OF_THESE at rank-1.

    When ``top_real_first_only`` (P2S), only ``top_real[0]`` is considered — no
    fall-through to lower reals. When ``structural_fallback`` is set and remedy
    pairing is not applicable, the candidate's STRUCTURAL_INTERVENTION is
    elevated instead.
    """
    from btrace.shared.feature_flags import t2_enabled
    from btrace.shared.confidence_layer import top2_report

    ranking = (
        artifacts.get("confidence_ranking")
        or (artifacts.get("step16_final_causal_diagnosis") or {}).get("confidence_ranking")
        or {}
    )
    ranked = list(ranking.get("ranked") or [])
    if not ranked:
        return None
```

**Reaches step 16?** No. Scanned 138 step16 files; 0 contain `confidence_ranking` · **computed**.

**Reaches repair edit selector (`select_direct_edit`)?** No — selector does not read ranking. Provisional `remedy_pairing` would, but this run’s step16 has no `confidence_ranking` (P2=True, M1=False, T2=False).

---

# 2. Scores on gaps, hypotheses, causes

## 2.1 `CausalGap.confidence`

- **entity**: gap
- **type**: float
- **set (quote)**: `coral_pipeline/btrace/shared/causal_gap_analyzer.py:430-462` · sha256 `c7e5e97439b08e3e75150f31a6ad0557c1a837697b91877314a2d8a6977ef2fc`

```
    def _requirement_gap(
        self,
        gap_type: str,
        consumer: str,
        pred: StatePredicate,
        tick: int,
        available: bool,
        value: Any,
        status: str,
        confidence: float,
    ) -> CausalGap:
        contract = next((c for c in self._tree_contracts if c.behavior_id == consumer), None)
        return CausalGap(
            gap_id=f"{gap_type}:{consumer}:{pred.key}:{tick}",
            gap_type=gap_type,
            consumer_behavior=consumer,
            state_predicate=pred,
            expected=expected_from_predicate(pred),
            observed=value if available else None,
            observed_available=available,
            tick=tick,
            confidence=confidence,
            status=status,
            state_role=self._role(pred.key),
            semantic_role=self._semantic_role(consumer, pred),
            evidence={
   
```

- **step16 selection**: not read for selection
- **repair edit selector**: not read for selection

## 2.2 `SemanticHypothesis.confidence_class`

- **entity**: hypothesis
- **type**: graded string (STRONG_MODEL_SUPPORTED / MODEL_SUPPORTED / AMBIGUOUS / INSUFFICIENT_EVIDENCE)
- **set (constants_quote)**: `coral_pipeline/btrace/shared/semantic_fault.py:120-123` · sha256 `ddaa226ca51277eaed495d4b72a9ea8b76f10430aa561fc779d67527b02d32f7`

```
CONF_STRONG = "STRONG_MODEL_SUPPORTED"
CONF_MODEL = "MODEL_SUPPORTED"
CONF_AMBIGUOUS = "AMBIGUOUS"
CONF_INSUFFICIENT = "INSUFFICIENT_EVIDENCE"
```

- **set (field_quote)**: `coral_pipeline/btrace/shared/semantic_fault.py:149-170` · sha256 `ddaa226ca51277eaed495d4b72a9ea8b76f10430aa561fc779d67527b02d32f7`

```
    confidence_class: str = CONF_MODEL
    causal_status: str = ACTUAL_CAUSE_UNTESTED
    source_gap_ids: List[str] = field(default_factory=list)
    source_requirement_graph_nodes: List[str] = field(default_factory=list)
    alternatives: List[str] = field(default_factory=list)
    evidence_class: Optional[str] = None
    provenance: List[str] = field(default_factory=list)
    objective: Optional[str] = None

    def __post_init__(self) -> None:
        self.causal_status = ACTUAL_CAUSE_UNTESTED

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "hypothesis_type": self.hypothesis_type,
            "subject": self.subject,
            "related_requirement": self.related_requirement,
            "related_behavior": self.related_behavior,
            "proposed_binding": dict(self.proposed_binding),
            "evidence":
```

- **step16 selection**: not read for selection
- **repair edit selector**: not read for selection

## 2.3 `SemanticHypothesis.evidence_class`

- **entity**: hypothesis
- **type**: graded/categorical string
- **note**: set alongside confidence_class in hyp constructors
- **step16 selection**: not read for selection
- **repair edit selector**: not read for selection

## 2.4 `DiagnosedCause.validation_class`

- **entity**: cause (step16)
- **type**: graded string (EXECUTABLE_REPLAY_CONFIRMED > STRUCTURAL > SYMBOLIC > MULTI > UNRESOLVED)
- **set (quote)**: `coral_pipeline/btrace/shared/final_causal_diagnosis.py:287-307` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871`

```
def _validation_class(entry: CausalEvidenceEntry) -> str:
    if _execution_validation(entry) == EXEC_CONFIRMED:
        return VALCLASS_REPLAY
    method = normalize_evidence_method(entry.evidence_method)
    if method == EVIDENCE_STRUCTURAL:
        return VALCLASS_STRUCTURAL
    if method in {EVIDENCE_DIRECT_STATE, EVIDENCE_DIRECT_EFFECT, EVIDENCE_CONTRACT}:
        return VALCLASS_SYMBOLIC
    if method == EVIDENCE_MULTI_STEP_CONTRACT:
        return VALCLASS_MULTI
    return VALCLASS_UNRESOLVED


def _confidence(entry: CausalEvidenceEntry) -> str:
    klass = _validation_class(entry)
    return {
        VALCLASS_REPLAY: CONF_REPLAY,
        VALCLASS_STRUCTURAL: CONF_STRUCTURAL,
        VALCLASS_SYMBOLIC: CONF_SYMBOLIC,
        VALCLASS_MULTI: CONF_MULTI,
    }.get(klass, CONF_INCONCLUSIVE)
```

- **step16 selection**: yes — A7 drops weaker tiers; A6 requires shared class
  `coral_pipeline/btrace/shared/final_causal_diagnosis.py:463-505` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871`

```
def _a7_validation_strength_precedence(
    root_candidates: List["DiagnosedCause"],
) -> Tuple[List["DiagnosedCause"], Optional[Dict[str, Any]]]:
    """When validation_class differs, keep only the strongest tier (no MULTIPLE dilution).

    Strength ladder (high → low):
      EXECUTABLE_REPLAY_CONFIRMED
      > STRUCTURAL_COUNTERFACTUAL_VALIDATED
      > SYMBOLIC_CAUSAL_VALIDATED
      > MULTI_STEP_SYMBOLIC_VALIDATED
      > UNRESOLVED

    If several candidates share the top tier, all are retained (A6 may still break ties).
    """
    from btrace.shared.feature_flags import a7_enabled

    if not a7_enabled() or len(root_candidates) < 2:
        return root_candidates, None
    classes =
```

- **repair edit selector**: indirectly — map_candidate_status_from_diagnosed uses validation_class (and confidence) to label CONFIRMED vs INCONCLUSIVE/POSSIBLE; confirmed role then wins in select_direct_edit
  `coral_pipeline/btrace/integrations/kios_repair/status_mapping.py:57-94` · sha256 `ca4c970884fbc4dbd76c9b71a1d583738f049aa961f5eb37f4c01bc77c7fc79a`

```
def map_candidate_status_from_diagnosed(cause: Mapping[str, Any]) -> str:
    """Map a DiagnosedCause / step16 cause dict to candidate causal_status."""
    exec_v = str(cause.get("execution_validation") or "")
    replay = str(cause.get("replay_status") or "")
    elig = str(cause.get("selection_eligibility") or "")
    conf = str(cause.get("confidence") or "")
    vclass = str(cause.get("validation_class") or "")

    if (
        exec_v in _CONTRADICT_MARKERS
        or replay in _CONTRADICT_MARKERS
        or elig in _CONTRADICT_MARKERS
    ):
        return STATUS_CONTRADICTED

    if (
        exec_v == "CONFIRMED"
        or conf in _CONFIRM_CONFIDENCE
        or vclass in _CONFIRM_VA
```


## 2.5 `DiagnosedCause.confidence`

- **entity**: cause (step16)
- **type**: graded string derived from validation_class (REPLAY_CONFIRMED, STRUCTURALLY_VALIDATED, …)
- **set (quote)**: `coral_pipeline/btrace/shared/final_causal_diagnosis.py:300-307` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871`

```
def _confidence(entry: CausalEvidenceEntry) -> str:
    klass = _validation_class(entry)
    return {
        VALCLASS_REPLAY: CONF_REPLAY,
        VALCLASS_STRUCTURAL: CONF_STRUCTURAL,
        VALCLASS_SYMBOLIC: CONF_SYMBOLIC,
        VALCLASS_MULTI: CONF_MULTI,
    }.get(klass, CONF_INCONCLUSIVE)
```

- **set (to_diagnosed)**: `coral_pipeline/btrace/shared/final_causal_diagnosis.py:2734-2740` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871`

```
            execution_validation=_execution_validation(canonical),
            validation_class=_validation_class(canonical),
            confidence=_confidence(canonical),
            minimality="singleton" if len(canonical.causal_variables or []) <= 1 else "conjunctive_set",
            responsibility=max(float(m.responsibility or 0.0) for m in members),
            causal_position=canonical.causal_position,
            selection_eligibility=eligibility,
```

- **step16 selection**: not read for selection (A7/A6 use validation_class, not this string)
- **repair edit selector**: yes for packaging status — map_candidate_status_from_diagnosed reads confidence
  `coral_pipeline/btrace/integrations/kios_repair/status_mapping.py:57-77` · sha256 `ca4c970884fbc4dbd76c9b71a1d583738f049aa961f5eb37f4c01bc77c7fc79a`

```
def map_candidate_status_from_diagnosed(cause: Mapping[str, Any]) -> str:
    """Map a DiagnosedCause / step16 cause dict to candidate causal_status."""
    exec_v = str(cause.get("execution_validation") or "")
    replay = str(cause.get("replay_status") or "")
    elig = str(cause.get("selection_eligibility") or "")
    conf = str(cause.get("confidence") or "")
    vclass = str(cause.get("validation_class") or "")

    if (
        exec_v in _CONTRADICT_MARKERS
        or replay in _CONTRADICT_MARKERS
        or elig in _CONTRADICT_MARKERS
    ):
        return STATUS_CONTRADICTED

    if (
        exec_v == "CONFIRMED"
        or conf in _CONFIRM_CONFIDENCE
        or vclass in _CONFIRM_VA
```


## 2.6 `DiagnosedCause.responsibility / CausalEvidenceEntry.responsibility`

- **entity**: cause / ledger entry
- **type**: float
- **set (ledger)**: `coral_pipeline/btrace/shared/causal_evidence.py:145-179` · sha256 `59169c485fb5229175ad21ea0021b7172a311bfb83543c68b1a875aa36718156`

```
    responsibility: float = 0.0
    semantic_role: str = ROLE_UNKNOWN
    causal_position: str = POS_UNKNOWN
    admissibility: str = ADMISSIBILITY_UNKNOWN
    evidence_method: str = EVIDENCE_TRACE
    assumptions: List[str] = field(default_factory=list)
    ancestry: List[str] = field(default_factory=list)
    descendants: List[str] = field(default_factory=list)
    alternatives: List[str] = field(default_factory=list)
    provenance: List[str] = field(default_factory=list)
    subject: Optional[str] = None
    stable_identity: Optional[str] = None
    group_id: Optional[str] = None
    same_underlying_event: bool = False
    minimal_set_id: Optional[str] = None
    hypothesis_id: Optional[str] = None
    node_name: Optional[str] = None
    needs_stronger_validation: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)
    replay_validation: Optional[str] = None
    r
```

- **set (escalation)**: `coral_pipeline/btrace/shared/counterfactual_escalation.py:1153-1153` · sha256 `8a5f7ee9784889c2edf0087cf28dfbbc4e1bd22d93cd47efebaba66263568e2d`

```
                responsibility=(1.0 / (1.0 + len(row.contingency))) if is_cause else 0.0,
```

- **set (merge_in_fcd)**: `coral_pipeline/btrace/shared/final_causal_diagnosis.py:2736-2739` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871`

```
            confidence=_confidence(canonical),
            minimality="singleton" if len(canonical.causal_variables or []) <= 1 else "conjunctive_set",
            responsibility=max(float(m.responsibility or 0.0) for m in members),
            causal_position=canonical.causal_position,
```

- **set (causality_result)**: `coral_pipeline/btrace/shared/data_types.py:195-204` · sha256 `d5285833b861023de9d8bc52f07cebab9452f98441c84626650e4615dea7afff`

```
@dataclass
class CausalityResult:
    node_name: str
    tick: int
    is_actual_cause: bool
    responsibility: float
    contingency_set: List[str]
    ac1_passed: bool
    ac2_passed: bool
    ac3_passed: bool
```

- **step16 selection**: not read for selection
- **repair edit selector**: not read for selection

## 2.7 `CausalityResult.responsibility (step4)`

- **entity**: HP causality test
- **type**: float
- **set (quote)**: `coral_pipeline/btrace/shared/data_types.py:195-204` · sha256 `d5285833b861023de9d8bc52f07cebab9452f98441c84626650e4615dea7afff`

```
@dataclass
class CausalityResult:
    node_name: str
    tick: int
    is_actual_cause: bool
    responsibility: float
    contingency_set: List[str]
    ac1_passed: bool
    ac2_passed: bool
    ac3_passed: bool
```

- **step16 selection**: not read for selection
- **repair edit selector**: not read for selection

## 2.8 `confidence_ranking.{probability,score,rank}`

- **entity**: attached ranking (optional)
- **type**: float probability/score + int rank
- **set (quote)**: `coral_pipeline/btrace/shared/confidence_layer.py:378-418` · sha256 `82968ff09e7d8a52a7cc126687d67d2a357cef1aec2e8cd5ba849ae5c8e3830e`

```
def rank_candidates(
    matrix: np.ndarray,
    candidate_ids: Sequence[str],
    theta: np.ndarray,
    temperature: float,
    mean: np.ndarray,
    scale: np.ndarray,
) -> List[Dict[str, Any]]:
    """Ranked list. The none-of-these row is included. Promotion is not."""
    scaled = _apply_standard(matrix, mean, scale)
    scores = scaled @ theta[:-1]
    none_score = float(theta[-1])
    from btrace.shared.feature_flags import N1_NULL_DELTA, n1_enabled

    if n1_enabled():
        none_score = none_score - float(N1_NULL_DELTA)
    probabilities = softmax_with_none(scores, none_score, temperature)
    rows = []
    for index, candidate_id in enumerate(candidate_ids):
        rows.append(
            {
                "candidate_id": candidate_id,
                "probability": float(probabilities[index]),
                "score": float(scores[index]),
                "rank": 0,
     
```

- **step16 selection**: not read for selection (absent; layer does not promote)
- **repair edit selector**: not read for selection (select_direct_edit ignores it)
- **elsewhere in repair**: {'site': 'remedy_pairing._provisional_pairing_from_confidence', 'when': 'P2/M1 provisional remedy when ranking present', 'quote': {'file': 'coral_pipeline/btrace/integrations/kios_repair/remedy_pairing.py', 'sha256': '1301a4d74082aef4c11e417d7ec223add85ef117e2787d7148b40be6815b3eff', 'lines': '1202-1209', 'text': '    ranking = (\n        artifacts.get("confidence_ranking")\n        or (artifacts.get("step16_final_causal_diagnosis") or {}).get("confidence_ranking")\n        or {}\n    )\n    ranked = list(ranking.get("ranked") or [])\n    if not ranked:\n        return None', 'verified_byte_exact_slice': True}, 'in_this_run': 'ranking absent → no effect'}

---

# 3. Repair edit selector rule

`select_direct_edit` in `coral_pipeline/experiments/repair_smoke/run_r1_r3.py` · sha256 `d04e83298de55fcd6f735a14514e8bafcb217a4a8794bffc9fd3f06e8342b57f` · invoked from `coral_pipeline/btrace_outputs/closed_loop_120_run/repair_loop120.py` with `promote_order=True` · **transcribed**.

Docstring:

`coral_pipeline/experiments/repair_smoke/run_r1_r3.py:511-520`

```
def select_direct_edit(prepared: Dict[str, Any], *, promote_order: bool = False) -> Dict[str, Any]:
    """One DIRECTLY_REPAIRABLE edit whose node id resolves on the faulted tree.

    Confirmed candidate wins when it qualifies. Otherwise a single qualifying
    possible candidate is used, unless BTRACE_R3_NO_FALLBACK is on. Several
    qualifying possibles are not collapsed.

    promote_order treats a fully specified ORDER_REPAIR as directly applicable
    for this experiment only. The stored repairability label is left as written.
    """
```

Choice after qualification:

`coral_pipeline/experiments/repair_smoke/run_r1_r3.py:781-820`

```
    confirmed_q = [q for q in qualifying if q[0] == "confirmed"]
    chosen = None
    status = "none"

    def _z4_world_state(q) -> bool:
        """Z4: a single qualifying world-direct STATE_INITIALIZATION_REPAIR."""
        row = q[-1]
        return bool(
            row.get("world_direct")
            and row.get("kind") == "STATE_INITIALIZATION_REPAIR"
            and str(row.get("node_id") or "") == "world:/"
        )

    if confirmed_q:
        chosen = confirmed_q[0]
        status = "selected"
    elif (r3_no_fallback_enabled() and z4_enabled()
          and len(qualifying) == 1 and _z4_world_state(qualifying[0])):
        chosen = qualifying[0]
        # Marked so the downstream role gate can recognise this one case. The
        # role itself stays "possible" -- it is not relabelled.
        chosen[-1]["z4_world_state_fallback"] = True
        status = "selected"
    elif not r3_no_fallback_enabled():
        if len(qualifying) == 1:
            chosen = qualifying[0]
            status = "selected"
        elif len(qualifying) > 1:
            status = "ambiguous"
    # T1, default off. Runs ONLY where the selector above produced nothing and no
    # qualifying candidate is confirmed, so "a confirmed candidate wins" is intact.
    tiebreak = None
    if ((t1_tiebreak_enabled() or t1b_tiebreak_enabled())
            and chosen is None and qualifying and not confirmed_q):
        tiebreak = _t1_tiebreak(prepared, qualifying,
                                mandatory_execution=t1b_tiebreak_enabled())
        if tiebreak.get("chosen_index") is not None:
            chosen = qualifying[tiebreak["chosen_index"]]
            chosen[-1]["t1_tiebreak"] = {k: tiebreak[k] for k in ("decided_by", "trail")}
            status = "selected"
```

Summary:
- Pool = confirmed_root_cause (role=confirmed) then possible_root_causes (role=possible).
- Qualify each by DIRECTLY_REPAIRABLE (or promote_order ORDER_REPAIR hint, world-direct, flag-gated appliers) and resolvable locator.
- If any confirmed qualifies → choose confirmed_q[0] (first confirmed).
- Else if R3_NO_FALLBACK off and exactly one qualifying → select it (possible allowed).
- Else if several qualifying possibles → status=ambiguous (no collapse).
- Else optional T1/T1B tiebreak among qualifying non-confirmed when enabled.
- Does not use confidence_ranking, responsibility, or hyp confidence_class.

---

Stop. Files written: `THESIS_PULL_09.json`, `THESIS_PULL_09.md`.
