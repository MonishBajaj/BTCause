# Typed-repair verification report

12-kind flags: Y1, Y2, Z1, Z3, Z4, Z5, R1 MOVE_NODE, R3 SET_DECORATOR_PARAMETER, R5 REPLACE_CONTROL_NODE
plus the six always-on APPLY_KINDS.
Diagnosis: sealed v13 (D1 `canonical=True`). Model path hard-blocked. PYTHONHASHSEED=0.

## 1. Paper vs reproduced

| claim | paper | reproduced | match |
| --- | --- | --- | --- |
| planted-fault scenarios | 120 | 120 | yes |
| gear planted | 67 | 67 | yes |
| lamp planted | 29 | 29 | yes |
| chair planted | 24 | 24 | yes |
| healthy controls | 18 | 18 | yes |
| total scenarios | 138 | 138 | yes |
| edit built | 91 | 84 | NO |
| mission complete (of edits / of planted) | 90 | 83 | NO |
| fault removed | 85 | 78 | NO |
| sidesteps | 5 | 5 | yes |
| no edit | 29 | 36 | NO |
| behaves like clean | 79 | 69 | NO |
| mean completion faulty % | 26.6 | 23.3 | NO |
| mean completion typed repair % | 84.0 | 53.1 | NO |
| model calls | 0 | 0 | yes |

## 2. ID lists

### Fault-removing (project V3 ADDRESSED / VALIDATED)
DM001, DM002, DM003, DM004, DM005, DM006, DM007, DM008, DM009, DM010, DM016, DM017, DM018, DM019, DM020, DP001, DP002, DP003, DP004, DP005, DP006, DP010, DP012, DP013, DP015, DP016, DP017, DP018, DP019, DP020, IS001, IS002, IS003, IS004, IS005, IS006, IS007, IS008, IS009, IS010, IS011, IS012, IS013, IS014, IS015, IS016, IS017, IS018, IS019, IS020, SM001, SM002, SM003, SM004, SM005, SM011, SM012, SM013, SM014, SM015, SM016, SM017, SM018, SM019, SM020, ST001, ST002, ST003, ST004, ST006, ST008, ST010, ST011, ST012, ST013, ST014, ST015, ST016

### Sidesteps (project)
DP009, ST017, ST018, ST019, ST020
(paper listed DP009, ST017, ST018, ST019, ST020)

### No-edit, by reason
- `kind_has_no_applier` (15): DP008, DP011, DP014, RT001, RT002, RT003, RT004, RT005, RT006, RT007, RT008, RT017, RT018, RT019, RT020
- `multiple_applicable_none_selected` (14): DP007, RT009, RT010, RT011, RT012, RT013, RT014, RT015, SM007, SM008, SM009, SM010, ST005, ST007
- `no_candidate_carries_intervention` (1): ST009
- `payload_incomplete` (1): RT016
- `selection_declined_possible_role` (5): DM011, DM012, DM013, DM014, DM015

## 3. Independent audit vs project removal check
Disagreements: 0

Operators that do not fit the brief's rules (project handling):
- `remove_inverter`: some inverter has left_behind as a direct child

## 4. Model calls
Total model calls attempted: **0** (must be 0).
Blocked entry points recorded in ARM_D1.json.

## 5. Commands, commit, Python, runtime

```
PYTHONHASHSEED=0 DET_ONLY_OUT_ROOT=.../verification_12kind \
  BTRACE_Y1_REBIND_APPLIER=1 BTRACE_Y2_PRECONDITION_REBIND_TARGET=1 \
  BTRACE_Z1_INSERT_LOCATOR=1 BTRACE_Z3_INITIAL_STATE_SWAP=1 \
  BTRACE_Z4_WORLD_STATE_ROLE_FALLBACK=1 BTRACE_Z5_SET_MEMORY_APPLIER=1 \
  BTRACE_R1_MOVE_NODE_APPLIER=1 BTRACE_R3_TIMEOUT_VALUE_APPLIER=1 \
  BTRACE_R5_REPLACE_CONTROL_REACHABLE=1 \
  env -u OPENAI_API_KEY kios-main/.venv/bin/python \
  coral_pipeline/btrace_outputs/deterministic_only_120/run_det_only.py --arm D1 --controls
```

- git (physics_gear): `071bdbb85840fe3f0723f3aff487d139ab131ab9`
- Python: 3.12.3 (main, Aug 31 2026, 10:18:26) [GCC 13.3.0]
- runtime_s: 11.0
- corpus hash: `0e9b16ed92b5e67cd473623c2c2ba58c3545ea046a427af52e862ab35d70dc21` (matched)

**Stopped without changing code or data.** Headline typed-repair counts are 7 below the paper (84/83/78 vs 91/90/85). The extra 7 no-edit IDs vs the paper's 29 are among: DM011–DM015, DP007–DP008, DP011, DP014, RT001–RT020 (except none of RT016 which is payload_incomplete as the paper said), SM007–SM010, ST005, ST007, ST009. The paper's 91-ID list is not in this repo, so the exact 7 IDs that the paper counts as edits cannot be named from a stored gold list.

Completion % uses an independent goal-predicate fraction on the tree that ran (faulted if no edit). That is probably not the paper's completion definition; do not treat 23.3 / 53.1 as a repair-code mismatch.

## 4b. Oracle is not used to select repairs

`select_direct_edit` reads only the diagnosis package (confirmed/possible roles, repairability, locators). It never opens `oracle.json` or `mutation.json`:

```511:520:coral_pipeline/experiments/repair_smoke/run_r1_r3.py
def select_direct_edit(prepared: Dict[str, Any], *, promote_order: bool = False) -> Dict[str, Any]:
    """One DIRECTLY_REPAIRABLE edit whose node id resolves on the faulted tree.

    Confirmed candidate wins when it qualifies. Otherwise a single qualifying
    possible candidate is used, unless BTRACE_R3_NO_FALLBACK is on. Several
    qualifying possibles are not collapsed.
```

`direct_edit` only calls that selector, then `apply_chosen`:

```155:169:coral_pipeline/btrace_outputs/closed_loop_120_run/repair_loop120.py
def direct_edit(prepared: Dict[str, Any], input_tree: Dict[str, Any],
                world: Dict[str, Any]) -> Dict[str, Any]:
    """The typed edit the sealed one-shot path would apply, with its world.
    ...
    from experiments.repair_smoke.run_r1_r3 import apply_chosen, select_direct_edit
    ...
        selection = select_direct_edit(prepared, promote_order=True)
```

V3 / `addresses_fault` / `label_repair` run **after** the edit, inside `validate`, to label VALIDATED vs SIDESTEP. They do not choose among candidates or start another D1 attempt:

```282:318:coral_pipeline/btrace_outputs/closed_loop_120_run/repair_loop120.py
def validate(sid: str, proposal: Optional[Dict[str, Any]], world: Dict[str, Any],
             faulted_world: Dict[str, Any], hyp, candidates, kind, node_id) -> Dict[str, Any]:
    """Gates A-E, then the faulted replay, then V3. Order is not negotiable."""
    from btrace.shared.v3_addresses_fault import addresses_fault
    ...
    v3 = addresses_fault(
        L.mutation(sid), hyp, L.faulted_tree(sid), proposal, world, ...
        mode="benchmark", faulted_world=faulted_world)
    if v3 is not None and v3.get("sidestep"):
        return {"verdict": "SIDESTEP", ...}
    return {"verdict": "VALIDATED", ...}
```

`diagnose(..., expected_root_cause=None)` documents that the oracle is never shown to the algorithm (`repair_loop120.py` line 131). D1 uses the sealed diagnosis (`canonical=True`) and does not re-enter that path.

If a paper number differs, this report does not change code or data.
