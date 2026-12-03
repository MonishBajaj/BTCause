# BTRACE Validation Suite

This folder contains the complete validation and testing framework for the BTRACE gap fixes.

## Files

| File | Purpose |
|------|---------|
| `fixtures.py` | Shared test data — tick records and structure maps for all scenarios |
| `test_unit.py` | Unit tests targeting individual functions (failure_collector, halpern_pearl, explainer) |
| `test_integration.py` | Full pipeline tests using ProvenanceBTRACERunner |
| `validate.py` | **Master scorecard runner** — use this before/after each Cursor prompt |

---

## How to Use This (Step by Step)

### Step 1 — Set up your path

The validation suite needs to find your codebase. Set `BTRACE_ROOT` to the `coral_pipeline` directory:

```bash
# Example — adjust to your actual repo location:
export BTRACE_ROOT=/path/to/RE-BT-Espresso-main/coral_pipeline
```

Or prefix every command inline:

```bash
BTRACE_ROOT=/path/to/RE-BT-Espresso-main/coral_pipeline python validate.py
```

### Step 2 — Run the baseline scorecard (BEFORE any Cursor prompts)

```bash
python validate.py
```

Expected output before any fixes:
```
PASS  C1: Structure map has single root
PASS  C2: collect_failure_events finds known nodes  
PASS  C3: ?fails currently dropped (bug documented)
FAIL  C4: collect_anonymous_failure_events captures ?fails   ← not yet implemented
FAIL  C5: _infer_root_name returns 'root_sequence'           ← Gap 2 open
PASS  C6: recompute_mission_outcome correct for all          
FAIL  C7: Step 5 and Step 4 outcome logic agree              ← Gap 3 open
PASS  C8: HP confirms early block_action cases               ← regression guard
FAIL  C9: HP confirms late block_action cases                ← Gap 2 open
```

Save this as your baseline:
```bash
python validate.py > baseline_before_fixes.txt
```

---

### Step 3 — Apply Cursor Prompt 1, then validate

After pasting Cursor Prompt 1 into Cursor and applying it:

```bash
python validate.py
```

**C4 should now PASS** (collect_anonymous_failure_events exists and captures ?fails).  
C3 may flip from PASS to SKIP (the bug is now fixed).  
C8 must still PASS (regression guard).

```bash
python validate.py > after_prompt1.txt
diff baseline_before_fixes.txt after_prompt1.txt
```

---

### Step 4 — Apply Cursor Prompt 2, then validate

Prompt 2 wires the anonymous collection into CausalGraphBuilder.
Run validate.py again — no new checks flip but integration tests should show
`?fails` appearing in `causal_graph.failure_nodes`.

For full integration check:
```bash
python test_integration.py -v
```

---

### Step 5 — Apply Cursor Prompt 3, then validate

After Prompt 3 (HP root inference fix):

**C5 should now PASS** — `_infer_root_name` returns `root_sequence`.  
**C9 should now PASS** — late block_action cases confirmed by HP.  
**C8 must still PASS** — early cases still working.

```bash
python validate.py > after_prompt3.txt
```

---

### Step 6 — Apply Cursor Prompt 4, then validate

After Prompt 4 (Step 5/4 consistency):

**C7 should now PASS** — Step 5 and Step 4 agree on mission outcome.

```bash
python validate.py > after_prompt4.txt
```

---

## Running Individual Test Files

### Unit tests only (faster, tests functions in isolation):
```bash
BTRACE_ROOT=... python test_unit.py -v
```

### Integration tests only (slower, runs full pipeline):
```bash
BTRACE_ROOT=... python test_integration.py -v
```

### Structural tests only (no codebase needed, validates fixtures):
```bash
python test_unit.py -v
```
These always run regardless of BTRACE_ROOT.

---

## Understanding Check IDs

| Check | What it tests | When it should PASS |
|-------|--------------|---------------------|
| C1 | Fixture structure map has root_sequence | Always (pre-condition) |
| C2 | Known nodes collected correctly | Always (regression guard) |
| C3 | ?fails currently dropped (documents bug) | BEFORE Prompt 1 only |
| C4 | Anonymous collection captures ?fails | AFTER Prompt 1 |
| C5 | Root inference returns root_sequence | AFTER Prompt 3 |
| C6 | recompute_mission_outcome correct | Always (should already work) |
| C7 | Step 5 and Step 4 agree | AFTER Prompt 4 |
| C8 | Early block_action HP confirmed | Always (regression guard) |
| C9 | Late block_action HP confirmed | AFTER Prompt 3 |

---

## What "REGRESSION GUARD" means

Checks marked `[REGRESSION GUARD]` must PASS both before AND after every fix.
If a regression guard fails after applying a Cursor prompt, stop immediately —
the prompt broke existing working behavior and needs to be revised before continuing.

The regression guards are: **C1, C2, C8**
