# M2 with gpt-4o

Same frozen protocol as mini: PAPER-LLM-DX-v1 prompt, stored evidence bundles,
temperature 0.0, 3 reps, modal aggregate. Only the model is `gpt-4o`.

- calls used **414** / cap **414**
- tokens prompt 1013835 completion 29470 (~$2.829 at $2.50/$10 per M)
- fingerprints: {'fp_936db6157f': 292, 'model:gpt-4o-2024-08-06': 414, 'fp_f89046aead': 68, 'fp_773fccf863': 37, 'fp_e85bcce457': 17}
- elapsed_s 65.4

## HO-120 strict buckets

- gpt-4o: {'WRONG': 106, 'CORRECT': 14}  CORRECT=14 / 120
- gpt-4o-mini (stored): {'WRONG': 106, 'CORRECT': 14}  CORRECT=14 / 120
- majority claim differs from mini: **5** / 120

## Correct per family (strict, 20 each)

| family | gpt-4o | gpt-4o-mini |
| --- | ---: | ---: |
| STRUCTURAL | 4 | 4 |
| DEPENDENCY | 6 | 6 |
| SEMANTIC | 0 | 0 |
| RUNTIME | 4 | 4 |
| INITIAL_STATE | 0 | 0 |
| DECORATOR_MEMORY | 0 | 0 |

## 18 controls

- gpt-4o named a cause: **18** / 18
- mini named a cause: **18** / 18

## Majority diffs vs mini (first 25)

- HO-ST10: mini `target: hold(clampgripper, lampbulb)` → gpt-4o `action: pick_up(left_hand, clampgripper, lampbulb)` (mini WRONG / 4o WRONG)
- HO-ST11: mini `target: is_screwed_to(chairnut1, chairseatbolt1)` → gpt-4o `action: screw(left_hand, inwardgripper, chairnut1, chairseatbolt1)` (mini WRONG / 4o WRONG)
- HO-ST12: mini `target: hold(defaultgripper, chairleg1)` → gpt-4o `action: pick_up(left_hand, defaultgripper, chairleg1)` (mini WRONG / 4o WRONG)
- HO-ST15: mini `action: put_down(left_hand, clampgripper, lampbulb)` → gpt-4o `action: put_down(left_hand, defaultgripper, cube)` (mini WRONG / 4o WRONG)
- HO-ST16: mini `action: put_down(left_hand, inwardgripper, chairnut1)` → gpt-4o `action: put_down(left_hand, defaultgripper, chairleg1)` (mini WRONG / 4o WRONG)
- HO-NC03: mini `action: pick_up(left_hand, outwardgripper, compoundgear)` → gpt-4o `precondition: is_empty(outwardgripper)` (mini WRONG / 4o WRONG)
