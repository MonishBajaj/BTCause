# THESIS_PULL_07 — root-selection rules beyond eligibility/ancestry

Generated 2026-10-19. Read-only. No model calls, no code changes, no reruns, no new flags.

Long listings: `THESIS_PULL_07.json`. Configuration: `closed_loop_120_run/diagnosis/`.
- Overlay: `v13+H4+B2_REMEDY+J1+K1+L1+L3+I2+M2+L3S+CE+P2+P2S+Q1+R1+Q1R+A9C+S1+S2+S3+T1+T1H+H2T+U1+L4+U2+W1+X1A+X1C+X2+X2A (H5 off, I1 off, L2 off)`
- Provenance: `coral_pipeline/btrace_outputs/closed_loop_120_run/RUN_PROVENANCE.json` · sha256 `e52c7c4e95d4e59a72227f952185f3cf30b1e9f51fac7bb13576b7e053596210` · unit: 1 provenance · **transcribed**

---

## 0. Gate

**Status: PASS.**

| check | result |
| --- | --- |
| manifest | `coral_pipeline/btrace_outputs/closed_loop_120/FREEZE_MANIFEST.json` |
| manifest sha256 | `c9bc2009e5d4cda8694f99681040f7e633838922ecb17f80993b0dbe453d4c0a` |
| recorded combined_hash | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| recomputed | `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` |
| match | **True** |

---

# 1. Post-eligibility / post-ancestry root-selection rules

Rules that run after root_candidates are formed by the no-eligible-ancestor check (FCD ~1940–1966, file sha256 174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871). Eligibility assignment and ancestry non_root marking are excluded. Equivalence merge (decision=merged) runs before ancestry and is excluded.

Module: `coral_pipeline/btrace/shared/final_causal_diagnosis.py` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · unit: 1 module · **transcribed**

### P2S (top real structural)

- Searches: grep -n p2s|P2S|top_real_structural in final_causal_diagnosis.py; feature_flags.py FLAG_P2S / p2s_enabled
- In step16 synthesizer selection_trace: **False**
- Flag P2S in run: `BTRACE_P2S_TOP_REAL_STRUCTURAL` = `1` (run_index flags.P2S=True)
- Verdict: not stated in step16 final_causal_diagnosis selection path (P2/P2S are repair abstention / T2 attachment flags; no selection_trace decision)

**n rules catalogued = 18** (label: transcribed).

## 1.1 `compensatory_repair_demotion`

- **selection_trace decision**: `compensatory_repair_demoted`
- **flag**: `n/a` / `None` · run_index=n/a (always assessed when hypotheses present and assess_entries returns demotions) · env=n/a
- **condition**: root_candidates non-empty, disambiguation assess marks some compensatory, demoted_ids non-empty
- **effect**: Removes demoted causes from root_candidates; sets selection_eligibility=COMPENSATORY_REPAIR_NOT_ROOT
- **fires over 120 positives**: 0 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:2018-2041` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
                    demoted_set = set(demoted_ids)
                    demoted_causes = [c for c in root_candidates if c.cause_id in demoted_set]
                    root_candidates = [c for c in root_candidates if c.cause_id in retained_ids]
                    root_ids = {c.cause_id for c in root_candidates}
                    for cause in demoted_causes:
                        cause.selection_eligibility = ELIG_COMPENSATORY_REPAIR
                        assess = disambiguation_by_cause.get(cause.cause_id)
                        trace.append(
                            SelectionTraceEntry(
                                cause.cause_id,
                                "compensatory_repair_demoted",
                                (
                                    "replay-confirmed compensatory intervention; "
                                    "retained as repair alternative not diagnostic root"
                                ),
                                {
                                    "intervention_class": (
                                        assess.intervention_class if assess else None
                                    ),
                                    "authority_reason": (
                                        assess.authority_reason if assess else None
                                    ),
                                },
                            )
```

- Additional quotes in JSON under: call_site_quote

## 1.2 `f1_protect_param_peers`

- **selection_trace decision**: `f1_protect_param_peers`
- **flag**: `F1` / `BTRACE_F1_BINDING_CONSENSUS` · run_index=True · env=1
- **condition**: f1_enabled() and protective PARAMETER producer/consumer peers would otherwise be demoted as compensatory
- **effect**: Removes those peers from demoted_ids so they remain co-roots
- **fires over 120 positives**: 0 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:1988-2016` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
                from btrace.shared.feature_flags import f1_enabled

                if f1_enabled():
                    from btrace.shared.binding_consensus import (
                        protected_from_compensatory_demotion,
                    )

                    protected = protected_from_compensatory_demotion(
                        [c.cause_id for c in root_candidates],
                        eligible_entries,
                        hypotheses,
                    )
                    if protected:
                        demoted_ids = [d for d in demoted_ids if d not in protected]
                        retained_ids = [
                            c.cause_id
                            for c in root_candidates
                            if c.cause_id not in demoted_ids
                        ]
                        trace.append(
                            SelectionTraceEntry(
                                PRIMARY_MULTIPLE
                                if len(retained_ids) != 1
                                else retained_ids[0],
                                "f1_protect_param_peers",
                                "F1: keep replay-confirmed producer/consumer PARAMETER peers as co-roots",
                                {"protected": sorted(protected)},
                            )
                        )
```

## 1.3 `latent_fault_filter`

- **selection_trace decision**: `latent_fault`
- **flag**: `H4` / `BTRACE_H4_LATENT_FAULTS` · run_index=True · env=1
- **condition**: hypothesis_id of a root_candidate is in latent_halt_ids ∪ contingency_blocker_ids
- **effect**: Drops that candidate from root_candidates; records as latent_fault
- **fires over 120 positives**: 0 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:2122-2144` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
        latent_ids = latent_halt_ids(hypotheses, entries) | contingency_blocker_ids(entries)
        latent_faults: List[Dict[str, Any]] = []
        if latent_ids:
            entry_by_hyp: Dict[str, Any] = {}
            for entry in entries:
                hid = str(getattr(entry, "hypothesis_id", "") or "")
                if hid and hid not in entry_by_hyp:
                    entry_by_hyp[hid] = entry
            kept_roots: List[DiagnosedCause] = []
            for cause in root_candidates:
                hid = str((cause.metadata or {}).get("hypothesis_id") or "")
                if hid in latent_ids:
                    trace.append(
                        SelectionTraceEntry(
                            cause.cause_id,
                            "latent_fault",
                            "sibling-failure halt whose counterfactual does not prevent this failure",
                            {"hypothesis_id": hid},
                        )
                    )
                    continue
                kept_roots.append(cause)
            root_candidates = kept_roots
```

## 1.4 `q1_supersedes_state_requirement`

- **selection_trace decision**: `q1_supersedes_state_requirement`
- **flag**: `Q1` / `BTRACE_Q1_WRONG_INITIAL_HOLD` · run_index=True · env=1
- **condition**: q1_enabled() and a WRONG_INITIAL_STATE root coexists with STATE_REQUIREMENT_FAILURE roots
- **effect**: Removes STATE_REQUIREMENT_FAILURE from root_candidates
- **fires over 120 positives**: 13 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:1566-1579` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
    # Q1 supersedes the required-hold STATE_REQUIREMENT_FAILURE symptom.
    demoted_state = [c for c in root_candidates if _is_state_req(c) and not _is_q1(c)]
    if demoted_state:
        root_candidates = [c for c in root_candidates if c not in demoted_state]
        for c in demoted_state:
            trace.append(
                SelectionTraceEntry(
                    c.cause_id,
                    "q1_supersedes_state_requirement",
                    "WRONG_INITIAL_STATE names the planted initial hold; "
                    "STATE_REQUIREMENT_FAILURE on the required hold is demoted",
                    {"q1_ids": [q.cause_id for q in q1_roots]},
                )
            )
```

## 1.5 `q1_deferred_to_missing_behavior_root`

- **selection_trace decision**: `q1_deferred_to_missing_behavior_root`
- **flag**: `Q1` / `BTRACE_Q1_WRONG_INITIAL_HOLD` · run_index=True · env=1
- **condition**: q1_enabled() and WRONG_INITIAL is a root and MISSING_BEHAVIOR(change_tool) is already a root
- **effect**: Drops WRONG_INITIAL from roots (kept in package only); leaves MB as root
- **fires over 120 positives**: 4 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:1582-1595` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
    mb_roots = [c for c in root_candidates if _hid(c) in mb_ids]
    if mb_roots:
        kept = [c for c in root_candidates if not _is_q1(c)]
        for c in q1_roots:
            trace.append(
                SelectionTraceEntry(
                    c.cause_id,
                    "q1_deferred_to_missing_behavior_root",
                    "MISSING_BEHAVIOR(change_tool) already a root; "
                    "WRONG_INITIAL_STATE kept in package only",
                    {"mb_root_ids": [m.cause_id for m in mb_roots]},
                )
            )
        return kept, False
```

- Additional quotes in JSON under: docstring_quote

## 1.6 `q1_wrong_initial_co_roots`

- **selection_trace decision**: `q1_wrong_initial_co_roots`
- **flag**: `Q1` / `BTRACE_Q1_WRONG_INITIAL_HOLD` · run_index=True · env=1
- **condition**: q1_enabled() and WRONG_INITIAL is a root and change_tool MB exists in package but not yet as root
- **effect**: Elevates MB alongside Q1 and force_multiple=True so A7/A6 cannot collapse the pair → MULTIPLE
- **fires over 120 positives**: 6 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:1648-1669` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
    # Locked co-root pair: Q1 + elevated MB only (force MULTIPLE past A7/A6).
    combined: List[DiagnosedCause] = list(q1_roots)
    seen = {c.cause_id for c in combined}
    for c in elevated:
        if c.cause_id not in seen:
            combined.append(c)
            seen.add(c.cause_id)

    trace.append(
        SelectionTraceEntry(
            PRIMARY_MULTIPLE,
            "q1_wrong_initial_co_roots",
            "WRONG_INITIAL_STATE and MISSING_BEHAVIOR(change_tool) both live; "
            "retained as co-roots rather than promoting either",
            {
                "q1_ids": [c.cause_id for c in q1_roots],
                "mb_ids": [c.cause_id for c in elevated],
                "force_multiple": True,
            },
        )
    )
    return combined, True
```

- Additional quotes in JSON under: force_multiple_use_quote

## 1.7 `identical_proposition_collapse`

- **selection_trace decision**: `identical_proposition_collapse`
- **flag**: `L4` / `BTRACE_L4_IDENTICAL_PROPOSITION` · run_index=True · env=1
- **condition**: l4_enabled() and ≥2 roots share identical proposition, subject, and intervention payload
- **effect**: Keeps one representative; collapses duplicates
- **fires over 120 positives**: 5 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:936-997` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
def _collapse_identical_root_propositions(
    root_candidates: List["DiagnosedCause"],
    trace: List["SelectionTraceEntry"],
) -> List["DiagnosedCause"]:
    """Keep one root when proposition, subject, and intervention payload match.

    Default off. The representative is the earliest candidate. Later copies are
    dropped from the selection set and recorded on the representative.
    """
    from btrace.shared.feature_flags import l4_enabled

    if not l4_enabled() or len(root_candidates) < 2:
        return root_candidates
    groups: Dict[Tuple[str, str, str], List["DiagnosedCause"]] = {}
    order: List[Tuple[str, Any]] = []
    for cause in root_candidates:
        key = _identical_root_key(cause)
        if key is None:
            order.append(("solo", cause))
            continue
        if key not in groups:
            groups[key] = []
            order.append(("group", key))
        groups[key].append(cause)
    kept: List["DiagnosedCause"] = []
    for kind, item in order:
        if kind == "solo":
            kept.append(item)
            continue
        members = groups[item]
        representative = members[0]
        if len(members) == 1:
            kept.append(representative)
            continue
        dropped = [member.cause_id for member in members[1:]]
        representative.metadata = dict(representative.metadata or {})
        representative.metadata["identical_proposition_collapsed"] = dropped
        trace.append(
            SelectionTraceEntry(
                representative.cause_id,
                "identical_proposition_collapse",
                "identical proposition, subject, and intervention payload; kept one representative",
                {
                    "before": len(root_candidates),
                    "kept": representative.cause_id,
                    "collapsed": dropped,
                    "proposition": item[0],
                    "subject": item[1],
                    "intervention": item[2],
                },
            )
        )
        kept.append(representative)
    if len(kept) != len(root_candidates):
        trace.append(
            SelectionTraceEntry(
                kept[0].cause_id if len(kept) == 1 else PRIMARY_MULTIPLE,
                "identical_proposition_collapse",
                "co-root count after collapsing identical propositions",
                {"before": len(root_candidates), "after": len(kept)},
            )
        )
```

## 1.8 `ce_bypass_promotion_guard`

- **selection_trace decision**: `ce_bypass_promotion_guard`
- **flag**: `CE` / `BTRACE_CE_BYPASS_PROMOTION_GUARD` · run_index=True · env=1
- **condition**: sole remaining root and bypass_sole_root_block(...)=='abstain'
- **effect**: Abstains: primary=UNKNOWN
- **fires over 120 positives**: 0 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:1239-1282` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
def bypass_sole_root_block(
    cause: "DiagnosedCause",
    *,
    faulted_world: Optional[Mapping[str, Any]] = None,
    clean_world: Optional[Mapping[str, Any]] = None,
) -> Optional[str]:
    """CE: sole-root whose only confirm is bypass-class / producer-less → abstain.

    Applies only to replay-confirmed sole roots (the confirmation itself is the
    bypass). Symbolic / unresolved sole roots are untouched.

    When a clean initial world is available, abstain only if it equals the
    faulted initial world (tree-fault bypass via state force). When worlds
    differ, the state force may be a true initial-state remedy — do not block.
    When clean_world is unavailable, do not abstain (safe default: avoid
    demoting true wrong-initial-hold diagnoses on suites without a clean world).
    """
    from btrace.shared.feature_flags import ce_bypass_promotion_guard_enabled

    if not ce_bypass_promotion_guard_enabled():
        return None
    if cause.validation_class != VALCLASS_REPLAY:
        return None
    if cause.replay_status != VAL_CONFIRMS:
        return None
    bypass = _is_bypass_class_cause(cause)
    producer_less = _is_producer_less_cause(cause)
    if not (bypass or producer_less):
        return None
    # Gate on clean↔faulted equality when both worlds are known.
    if clean_world is None:
        return None
    faulted = faulted_world if faulted_world is not None else {}
    try:
        import json

        same = json.dumps(dict(clean_world), sort_keys=True, default=str) == json.dumps(
            dict(faulted), sort_keys=True, default=str
        )
    except Exception:
        return None
    if not same:
        return None
    return "abstain"
```

- Additional quotes in JSON under: sole_root_quote, multi_path_quote

## 1.9 `h1_symbolic_promotion_guard`

- **selection_trace decision**: `h1_symbolic_promotion_guard`
- **flag**: `H1` / `BTRACE_H1_SYMBOLIC_PROMOTION_GUARD` · run_index=True · env=1
- **condition**: h1_enabled() and sole/narrowed root is replay-inconclusive symbolic (validation_class SYMBOLIC or MULTI)
- **effect**: abstain → UNKNOWN if sole; or restore all as co-roots if peers exist
- **fires over 120 positives**: 0 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:1110-1133` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
def symbolic_promotion_block(
    cause: "DiagnosedCause",
    peers: Sequence["DiagnosedCause"],
) -> Optional[str]:
    """H1: replay-inconclusive symbolic candidates cannot be the sole root.

    Returns ``"abstain"`` when this is the only candidate, ``"co_roots"`` when
    peers remain, and ``None`` when the candidate may be the sole root.
    """
    from btrace.shared.feature_flags import h1_enabled

    if not h1_enabled():
        return None
    outcome = str((cause.metadata or {}).get("replay_outcome") or "").upper()
    replay_inconclusive = (
        cause.replay_status == VAL_INCONCLUSIVE
        or cause.execution_validation == EXEC_INCONCLUSIVE
        or outcome == "TIMEOUT"
    )
    if not replay_inconclusive:
        return None
    if cause.validation_class not in {VALCLASS_SYMBOLIC, VALCLASS_MULTI}:
        return None
    return "co_roots" if peers else "abstain"
```

- Additional quotes in JSON under: sole_root_quote, multi_path_quote

## 1.10 `a7_validation_strength`

- **selection_trace decision**: `a7_validation_strength`
- **flag**: `A7` / `BTRACE_A7_VALIDATION_STRENGTH` · run_index=True · env=1
- **condition**: ≥2 root_candidates and a7_enabled() and validation_class tiers differ
- **effect**: Drops weaker validation_class tiers; may leave one or several
- **fires over 120 positives**: 12 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:463-505` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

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
    classes = {c.validation_class for c in root_candidates}
    if len(classes) <= 1:
        return root_candidates, None
    strength = {
        VALCLASS_REPLAY: 4,
        VALCLASS_STRUCTURAL: 3,
        VALCLASS_SYMBOLIC: 2,
        VALCLASS_MULTI: 1,
        VALCLASS_UNRESOLVED: 0,
    }
    best = max(strength.get(c.validation_class, 0) for c in root_candidates)
    winners = [c for c in root_candidates if strength.get(c.validation_class, 0) == best]
    if len(winners) == len(root_candidates):
        return root_candidates, None
    return winners, {
        "a7_applied": True,
        "reason": "prefer_stronger_validation_class",
        "best_strength": best,
        "best_classes": sorted({c.validation_class for c in winners}),
        "dropped": [
            {"cause_id": c.cause_id, "validation_class": c.validation_class}
            for c in root_candidates
            if c not in winners
        ],
        "retained": [c.cause_id for c in winners],
```

- Additional quotes in JSON under: call_site_quote

## 1.11 `a6_specificity_tiebreak`

- **selection_trace decision**: `a6_specificity_tiebreak`
- **flag**: `A6` / `BTRACE_A6_SPECIFICITY_TIEBREAK` · run_index=True · env=1
- **condition**: ≥2 remaining after A7; a6_enabled(); same evidence method/class; L3 off or same subject kind (else recorded with deferred_to_l3)
- **effect**: Prefers higher subject_specificity; may defer to L3 when cross-kind (trace still records a6)
- **fires over 120 positives**: 22 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:516-567` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
def _a6_specificity_tiebreak(
    root_candidates: List["DiagnosedCause"],
) -> Tuple[List["DiagnosedCause"], Optional[Dict[str, Any]]]:
    """If all co-roots share evidence method + validation_class, prefer more specific subject.

    "Tied" means identical ``validation_method`` and ``validation_class`` (symbolic /
    evidence channel available on DiagnosedCause). Replay status is *not* required to
    match. Returns (possibly singleton) candidates and optional trace details.

    Under L2 (``BTRACE_L2_A6_SAME_SUBJECT_KIND``), A6 also requires every co-root
    subject to share one kind — all ``tree_node`` or all ``world_predicate``. Mixed
    or unknown kinds leave the co-roots untouched.
    """
    from btrace.shared.feature_flags import a6_enabled, l2_enabled

    if not a6_enabled() or len(root_candidates) < 2:
        return root_candidates, None
    methods = {c.validation_method for c in root_candidates}
    classes = {c.validation_class for c in root_candidates}
    if len(methods) != 1 or len(classes) != 1:
        return root_candidates, None
    if l2_enabled():
        kinds = {subject_kind(c) for c in root_candidates}
        kind_map = {c.cause_id: subject_kind(c) for c in root_candidates}
        if kinds != {"tree_node"} and kinds != {"world_predicate"}:
            return root_candidates, {
                "a6_applied": False,
                "reason": "different_subject_kinds",
                "subject_kinds": kind_map,
                "definition": (
                    "L2: A6 fires only when every co-root subject is tree_node "
                    "or every co-root subject is world_predicate"
                ),
            }
    ranked = sorted(root_candidates, key=subject_specificity, reverse=True)
    top_arity = subject_specificity(ranked[0])[0]
    # Unique winner only when bound-argument arity is strictly greater; equal arity
    # (even with longer display strings) keeps MULTIPLE.
    winners = [c for c in ranked if subject_specificity(c)[0] == top_arity]
    if len(winners) != 1:
        return root_candidates, {
            "a6_applied": False,
            "reason": "specificity_still_tied",
            "scores": {c.cause_id: list(subject_specificity(c)) for c in root_candidates},
        }
    meta = {
        "a6_applied": True,
        "reason": "prefer_more_fully_qualified_subject",
        "evidence_method": next(iter(methods)),
        "validation_class": next(iter(classes)),
        "winner": winners[0].cause_id,
        "scores": {c.cause_id: list(subject_specificity(c)) for c in root_candidates},
```

- Additional quotes in JSON under: call_site_quote

## 1.12 `l3_cross_kind_precedence`

- **selection_trace decision**: `l3_cross_kind_precedence`
- **flag**: `L3` / `BTRACE_L3_CROSS_KIND_PRECEDENCE` · run_index=True · env=1
- **condition**: l3_enabled(), ≥2 after A7, mixed subject kinds (tree_node vs world_predicate)
- **effect**: Replaces A6 arity with explanatory cross-kind precedence
- **fires over 120 positives**: 15 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:847-861` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
def _l3_cross_kind_precedence(
    root_candidates: List["DiagnosedCause"],
    *,
    hypotheses: Any = None,
    contracts: Optional[Sequence[Any]] = None,
) -> Tuple[List["DiagnosedCause"], Optional[Dict[str, Any]]]:
    """Prefer X when X's blamed action contract-falsifies the predicate Y names.

    Same validation_method/class assumed (caller runs this instead of A6 arity on
    cross-kind ties). No explanatory edge in either direction → keep MULTIPLE.
    """
    from btrace.shared.feature_flags import l3_enabled

    if not l3_enabled() or len(root_candidates) < 2:
        return root_candidates, None
```

- Additional quotes in JSON under: call_site_quote

## 1.13 `l3s_same_kind_structural_precedence`

- **selection_trace decision**: `l3s_same_kind_structural_precedence`
- **flag**: `L3S` / `BTRACE_L3S_SAME_KIND_STRUCTURAL_EXPLANATION` · run_index=True · env=1
- **condition**: l3s_enabled() and ≥2 still tied after A6/L3
- **effect**: Prefers co-root whose recorded structure accounts for the other
- **fires over 120 positives**: 17 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:1001-1017` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
def _l3s_same_kind_structural_precedence(
    root_candidates: List["DiagnosedCause"],
    *,
    hypotheses: Any = None,
    contracts: Optional[Sequence[Any]] = None,
) -> Tuple[List["DiagnosedCause"], Optional[Dict[str, Any]]]:
    """Prefer the co-root whose recorded structure accounts for the other.

    Forward: ORDERING accounts for a MISPLACEMENT's position. Reverse, only
    when S3 is on: the MISPLACEMENT's reparent accounts for the ORDERING pair.
    Both edges are derived from recorded paths and requirement evidence, not
    from a type table.
    """
    from btrace.shared.feature_flags import l3s_enabled, s3_enabled

    if not l3s_enabled() or len(root_candidates) < 2:
        return root_candidates, None
```

- Additional quotes in JSON under: call_site_quote

## 1.14 `f1_binding_consensus`

- **selection_trace decision**: `f1_binding_consensus`
- **flag**: `F1` / `BTRACE_F1_BINDING_CONSENSUS` · run_index=True · env=1
- **condition**: f1_enabled() and len(narrowed)>1
- **effect**: apply_binding_consensus may reduce PARAMETER co-roots
- **fires over 120 positives**: 0 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:2342-2364` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
            from btrace.shared.feature_flags import f1_enabled as _f1_on

            f1_meta = None
            if _f1_on() and len(narrowed) > 1:
                from btrace.shared.binding_consensus import apply_binding_consensus

                narrowed, f1_meta = apply_binding_consensus(
                    narrowed,
                    hypotheses=hypotheses,
                    structure_map=structure_map,
                    entries=entries,
                    contracts=contracts,
                    initial_state=initial_state,
                )
                if f1_meta is not None:
                    trace.append(
                        SelectionTraceEntry(
                            narrowed[0].cause_id if len(narrowed) == 1 else PRIMARY_MULTIPLE,
                            "f1_binding_consensus",
                            "F1 binding consensus on producer/consumer PARAMETER co-roots",
                            f1_meta,
                        )
                    )
```

## 1.15 `h3_check_preserving`

- **selection_trace decision**: `h3_check_preserving`
- **flag**: `H3` / `BTRACE_H3_CHECK_PRESERVING` · run_index=True · env=1
- **related flag**: `T1H` / `BTRACE_T1H_REBIND_OVER_REMOVE` · run_index=True · env=1
- **condition**: h3_enabled() and len(narrowed)>1; with T1H uses type/node_id matching
- **effect**: Prefers check-preserving/corrective fix over REMOVE_NODE on same node
- **fires over 120 positives**: 5 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:1408-1425` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
def check_preserving_preference(
    causes: Sequence["DiagnosedCause"],
    hypotheses: Any = None,
) -> Tuple[List["DiagnosedCause"], Optional[Dict[str, Any]]]:
    """H3: prefer a check-preserving fix over REMOVE_NODE on the same node.

    Default: guard-polarity display over a ``NodePresence`` display that names
    the same guard. With ``BTRACE_T1H_REBIND_OVER_REMOVE``, matching uses
    hypothesis type and target ``node_id`` instead. A precondition-binding
    ``REBIND_PARAMETER`` is corrective, as is ``GUARD_POLARITY_CANDIDATE``.
    """
    from btrace.shared.feature_flags import h3_enabled, t1h_enabled

    if not h3_enabled() or len(causes) < 2:
        return list(causes), None
    if t1h_enabled() and hypotheses is not None:
        return _type_node_check_preserving(causes, hypotheses)
    return _display_check_preserving(causes)
```

- Additional quotes in JSON under: call_site_quote, t1h_helper_quote

## 1.16 `p1_necessity_preference`

- **selection_trace decision**: `p1_necessity_preference`
- **flag**: `P1` / `BTRACE_P1_NECESSITY_REPLAY` · run_index=False · env=absent
- **condition**: len(narrowed)>1 and p1_necessity_preference (P1 enabled)
- **effect**: May prefer necessary replay winners
- **fires over 120 positives**: 0 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:2377-2390` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
            p1_meta = None
            if len(narrowed) > 1:
                from btrace.shared.necessity_replay import p1_necessity_preference

                narrowed, p1_meta = p1_necessity_preference(narrowed)
                if p1_meta is not None:
                    trace.append(
                        SelectionTraceEntry(
                            narrowed[0].cause_id if len(narrowed) == 1 else PRIMARY_MULTIPLE,
                            "p1_necessity_preference",
                            p1_meta.get("reason") or "p1",
                            p1_meta,
                        )
                    )
```

## 1.17 `multiple_co_roots_retention`

- **selection_trace decision**: `primary`
- **primary reason match**: `multiple independent eligible root candidates; retained as co-roots`
- **flag**: `n/a` / `None` · run_index=n/a (default multi-root outcome when narrowing leaves ≠1) · env=n/a
- **condition**: After narrowing, len(narrowed)!=1 and h1_block!='abstain'
- **effect**: Sets primary=MULTIPLE with co_root_causes
- **fires over 120 positives**: 11 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:2480-2503` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
            elif h1_block != "abstain":
                co_roots = list(narrowed)
                primary_key = PRIMARY_MULTIPLE
                primary_display = PRIMARY_MULTIPLE
                out.cause_type = TYPE_MULTIPLE
                out.validation_class = VALCLASS_UNRESOLVED
                classes = [c.validation_class for c in co_roots]
                for preferred in (VALCLASS_REPLAY, VALCLASS_STRUCTURAL, VALCLASS_SYMBOLIC, VALCLASS_MULTI):
                    if preferred in classes:
                        out.validation_class = preferred
                        break
                for root in co_roots:
                    if root.causal_position in {POS_UPSTREAM, POS_ENV_ROOT} and all(
                        c.cause_id != root.cause_id for c in upstream
                    ):
                        upstream.append(root)
                trace.append(
                    SelectionTraceEntry(
                        PRIMARY_MULTIPLE,
                        "primary",
                        "multiple independent eligible root candidates; retained as co-roots",
                        {"co_root_ids": [c.cause_id for c in co_roots]},
                    )
                )
```

## 1.18 `no_eligible_root_unknown`

- **selection_trace decision**: `primary`
- **primary reason match**: `no eligible validated root candidate`
- **flag**: `n/a` / `None` · run_index=n/a · env=n/a
- **condition**: root_candidates empty after prior filters (and not contradicted-only path)
- **effect**: primary=UNKNOWN
- **fires over 120 positives**: 17 (see §2; **computed**)
- **quote** (`coral_pipeline/btrace/shared/final_causal_diagnosis.py:2161-2187` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True):

```
        if not root_candidates:
            if contradicted and not logical:
                primary_key = PRIMARY_NO_REPLAY_ROOT
                primary_display = PRIMARY_NO_REPLAY_ROOT
                out.validation_class = VALCLASS_UNRESOLVED
                out.cause_type = TYPE_UNKNOWN
                trace.append(
                    SelectionTraceEntry(
                        PRIMARY_NO_REPLAY_ROOT,
                        "primary",
                        "no remaining validated eligible root; contradicted symbolic causes retained separately",
                        {"replay_contradicted": [c["cause_id"] for c in contradicted]},
                    )
                )
            else:
                primary_key = PRIMARY_UNKNOWN
                primary_display = PRIMARY_UNKNOWN
                out.validation_class = VALCLASS_UNRESOLVED
                out.cause_type = TYPE_UNKNOWN
                trace.append(
                    SelectionTraceEntry(
                        PRIMARY_UNKNOWN,
                        "primary",
                        "no eligible validated root candidate",
                        {},
                    )
                )
```

---

# 2. Fire counts over 120 positives (selection_trace)

Source: `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/*/step16_final_causal_diagnosis.json` · **computed** · unit: scenarios · rows: rules · columns: n + scenario_ids.

| rule | decision | n | scenario_ids |
| --- | --- | ---: | --- |
| `compensatory_repair_demotion` | `compensatory_repair_demoted` | 0 | (none) |
| `f1_protect_param_peers` | `f1_protect_param_peers` | 0 | (none) |
| `latent_fault_filter` | `latent_fault` | 0 | (none) |
| `q1_supersedes_state_requirement` | `q1_supersedes_state_requirement` | 13 | DP008,DP011,DP014,IS001,IS002,IS003,IS004,IS005,IS006,IS007,IS008,IS009,IS010 |
| `q1_deferred_to_missing_behavior_root` | `q1_deferred_to_missing_behavior_root` | 4 | DP009,DP010,DP012,DP013 |
| `q1_wrong_initial_co_roots` | `q1_wrong_initial_co_roots` | 6 | DP008,DP011,DP014,IS001,IS007,IS008 |
| `identical_proposition_collapse` | `identical_proposition_collapse` | 5 | RT016,SM011,SM013,SM014,SM015 |
| `ce_bypass_promotion_guard` | `ce_bypass_promotion_guard` | 0 | (none) |
| `h1_symbolic_promotion_guard` | `h1_symbolic_promotion_guard` | 0 | (none) |
| `a7_validation_strength` | `a7_validation_strength` | 12 | DM006,DM007,DM008,DM009,DM010,ST005,ST006,ST007,ST017,ST018,ST019,ST020 |
| `a6_specificity_tiebreak` | `a6_specificity_tiebreak` | 22 | DP007,RT009,RT010,RT011,RT012,RT013,RT014,RT015,RT016,SM001,SM002,SM003,SM004,SM005,SM016,SM017,SM018,SM019,SM020,ST005,ST007,ST008 |
| `l3_cross_kind_precedence` | `l3_cross_kind_precedence` | 15 | DP007,RT009,RT010,RT011,RT012,RT013,RT014,RT015,SM016,SM017,SM018,SM019,SM020,ST005,ST007 |
| `l3s_same_kind_structural_precedence` | `l3s_same_kind_structural_precedence` | 17 | DP007,RT009,RT010,RT011,RT012,RT013,RT014,RT015,RT016,SM001,SM002,SM003,SM004,SM005,ST005,ST007,ST008 |
| `f1_binding_consensus` | `f1_binding_consensus` | 0 | (none) |
| `h3_check_preserving` | `h3_check_preserving` | 5 | SM001,SM002,SM003,SM004,SM005 |
| `p1_necessity_preference` | `p1_necessity_preference` | 0 | (none) |
| `multiple_co_roots_retention` | `primary` | 11 | DP007,RT009,RT010,RT011,RT012,RT013,RT014,RT015,RT016,ST005,ST007 |
| `no_eligible_root_unknown` | `primary` | 17 | DM011,DM012,DM013,DM014,DM015,RT003,RT005,RT007,RT008,RT017,RT018,RT019,SM007,SM008,SM009,SM010,ST009 |

---

# 3. How the final output was decided (a)–(e)

From each positive's step16 selection_trace: n_root_candidate = count of decision==root_candidate; item-1 fires = decisions in NARROWING_DECISIONS; final primary entry cause_id/reason. (a) n_root==1, no reducing item-1 decision, primary is a single cause. (b) ended SINGLE and (primary reason contains 'after A7|A6|L3|F1|H3|P1' OR n_root>=2 with a reducing item-1 decision). (c) primary MULTIPLE / co-roots / Q1 locked co-roots. (d) primary UNKNOWN with empty roots / 'no eligible validated root candidate'. (e) other (e.g. H1/CE abstain); none in this run.

| class | description | n | CORRECT | WRONG | UNKNOWN | MULTIPLE |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| (a) | (a) one root candidate after ancestry, no further item-1 rule needed | 50 | 48 | 2 | 0 | 0 |
| (b) | (b) several root candidates reduced to one by an item-1 rule | 36 | 36 | 0 | 0 | 0 |
| (c) | (c) several root candidates kept as MULTIPLE | 17 | 0 | 0 | 0 | 17 |
| (d) | (d) no root candidate (UNKNOWN) | 17 | 0 | 0 | 17 | 0 |
| (e) | (e) any other path | 0 | 0 | 0 | 0 | 0 |

Class (e) scenarios: (none) — **n=0**.

Scenario id lists for (a)–(d) → JSON `Q3.cross_tab[].scenario_ids` and `Q3.path_by_scenario`.

---

# 4. DP013 selection_trace vs DP009 Q1 deferral

Artifact: `coral_pipeline/btrace_outputs/closed_loop_120_run/diagnosis/raw_btrace/DP013/step16_final_causal_diagnosis.json` · sha256 `31e759583f35e8a6f4ceab0d04c4cdfd6820237e3f7ff5a62f073ad73094f25b` · unit: 1 diagnosis · **transcribed**

Primary: `semantic:H1:MISSING_BEHAVIOR_CANDIDATE`.

### Full `selection_trace`

- **decision**=`root_candidate` · cause_id=`semantic:H1:MISSING_BEHAVIOR_CANDIDATE` · reason=`eligible actual cause; admissible; no eligible ancestor` · details=`{"execution_validation": "CONFIRMED", "position": "UPSTREAM", "replay": "CONFIRMS_SYMBOLIC_CAUSE"}`
- **decision**=`non_root` · cause_id=`semantic:H7:STATE_REQUIREMENT_FAILURE` · reason=`eligible but has eligible ancestor(s)` · details=`{"ancestors": ["semantic:H1:MISSING_BEHAVIOR_CANDIDATE"], "position": "INTERMEDIATE"}`
- **decision**=`root_candidate` · cause_id=`semantic:H8:WRONG_INITIAL_STATE` · reason=`eligible actual cause; admissible; no eligible ancestor` · details=`{"execution_validation": "CONFIRMED", "position": "UPSTREAM", "replay": "CONFIRMS_SYMBOLIC_CAUSE"}`
- **decision**=`intermediate` · cause_id=`semantic:H7:STATE_REQUIREMENT_FAILURE` · reason=`eligible descendant of root candidate / intermediate position` · details=`{"ancestors": ["semantic:H1:MISSING_BEHAVIOR_CANDIDATE"]}`
- **decision**=`q1_deferred_to_missing_behavior_root` · cause_id=`semantic:H8:WRONG_INITIAL_STATE` · reason=`MISSING_BEHAVIOR(change_tool) already a root; WRONG_INITIAL_STATE kept in package only` · details=`{"mb_root_ids": ["semantic:H1:MISSING_BEHAVIOR_CANDIDATE"]}`
- **decision**=`primary` · cause_id=`semantic:H1:MISSING_BEHAVIOR_CANDIDATE` · reason=`unique root candidate` · details=`{"validation_class": "EXECUTABLE_REPLAY_CONFIRMED"}`
- **decision**=`alternative` · cause_id=`semantic:H8:WRONG_INITIAL_STATE` · reason=`eligible actual cause not on selected primary causal chain` · details=`{}`

**Same rule as DP009?** **True** — both use `q1_deferred_to_missing_behavior_root` on `semantic:H8:WRONG_INITIAL_STATE` (DP013 reason=`MISSING_BEHAVIOR(change_tool) already a root; WRONG_INITIAL_STATE kept in package only`; DP009 reason=`MISSING_BEHAVIOR(change_tool) already a root; WRONG_INITIAL_STATE kept in package only`). Label: **computed** · unit: boolean.

---

# 5. Rationale: prefer missing-behavior over wrong-initial-state?

Searches: final_causal_diagnosis.py: _apply_q1_wrong_initial_co_roots docstring and body; feature_flags.py: BTRACE_Q1_WRONG_INITIAL_HOLD module header + q1_enabled; wrong_initial_hold.py: module docstring and helpers; grep prefer|defer|missing_behavior|WRONG_INITIAL|change_tool in those three files

**Verdict: stated** (not "not stated").

### FCD Q1 docstring (keeps MPS CORRECT when MB already root)

`coral_pipeline/btrace/shared/final_causal_diagnosis.py:1526-1536` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True · **transcribed**

```
    """Q1 co-root policy for WRONG_INITIAL_STATE vs MISSING_BEHAVIOR(change_tool).

    Returns ``(roots, force_multiple)``.

    - Drop competing STATE_REQUIREMENT_FAILURE roots when WRONG_INITIAL is live
      (required-hold symptom; Q1 names the planted initial predicate).
    - If change_tool missing-behavior is already a root, drop WRONG_INITIAL from
      roots (keeps MPS CORRECT; package still carries the Q1 hyp).
    - If WRONG_INITIAL would be a root and change_tool MB is only in the package,
      elevate that MB alongside Q1 and set ``force_multiple`` so A7/A6 cannot
      collapse the pair.
```

### FCD deferred-branch reason string

`coral_pipeline/btrace/shared/final_causal_diagnosis.py:1586-1594` · sha256 `174f08e54f70e7bb2ea36d62aa6b3e1d7af00725a16c7b6b2118c4c889fac871` · verified_byte_exact_slice=True · **transcribed**

```
            trace.append(
                SelectionTraceEntry(
                    c.cause_id,
                    "q1_deferred_to_missing_behavior_root",
                    "MISSING_BEHAVIOR(change_tool) already a root; "
                    "WRONG_INITIAL_STATE kept in package only",
                    {"mb_root_ids": [m.cause_id for m in mb_roots]},
                )
            )
```

### feature_flags module header for BTRACE_Q1_WRONG_INITIAL_HOLD

`coral_pipeline/btrace/shared/feature_flags.py:41-46` · sha256 `94e6fb5c6abde25db76c6fd5c4ad6e95b890680ffd34c769c363407c557f5b32` · verified_byte_exact_slice=True · **transcribed**

```
  BTRACE_Q1_WRONG_INITIAL_HOLD — at tick 0, unsatisfied hold(hand,X) with BB
      hold(hand,Y) Y≠X and Y unexpected in faulted tree/contracts → emit
      WRONG_INITIAL_STATE (subject hold(hand,Y), SET_INITIAL_STATE Y→X).
      If package also has MISSING_BEHAVIOR_CANDIDATE subject change_tool and
      Q1 would be the sole root, keep both as co-roots (MULTIPLE); when the
      change_tool missing-behavior is already a root, leave it (default OFF)
```

In `wrong_initial_hold.py`: not stated (helpers only; no prefer/defer design note beyond type predicates).

---

Stop. Files written: `THESIS_PULL_07.json`, `THESIS_PULL_07.md`.
