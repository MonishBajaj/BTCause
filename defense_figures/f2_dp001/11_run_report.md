# DP001 deterministic run report

Quoted from the stored frozen diagnosis and typed repair. This is not the LLM report placeholder.

## What happened

Tick 0: failed nodes ['precondition: hold(left_hand, clampgripper)'].

## What was diagnosed

display: Present(change_tool)=FALSE
why_it_matters: Upstream structural omission/presence change alters availability of required behavior.
causal_position: UPSTREAM
counterfactual_repair: Present(change_tool)=TRUE
confidence: REPLAY_CONFIRMED
validation_class: EXECUTABLE_REPLAY_CONFIRMED
replay_status: CONFIRMS_SYMBOLIC_CAUSE
selection reason: unique root candidate

## What changed

kind: INSERT_BEHAVIOR
node_id: None
hypothesis_id: H1:MISSING_BEHAVIOR_CANDIDATE
proposal_diff:
{
  "added": [
    {
      "node_id": "bt:/1/1/1/1/0",
      "name": "target: hold(left_hand, clampgripper)"
    },
    {
      "node_id": "bt:/1/1/1/1/1",
      "name": "sequence: change_tool(left_hand, defaultgripper, clampgripper)"
    },
    {
      "node_id": "bt:/1/1/1/1/1/0",
      "name": "precondition: hold(left_hand, defaultgripper)"
    },
    {
      "node_id": "bt:/1/1/1/1/1/1",
      "name": "precondition: is_empty(defaultgripper)"
    },
    {
      "node_id": "bt:/1/1/1/1/1/2",
      "name": "action: change_tool(left_hand, defaultgripper, clampgripper)"
    },
    {
      "node_id": "bt:/1/1/1/3",
      "name": "action: pick_up(left_hand, clampgripper, lampbulb)"
    }
  ],
  "removed": [],
  "changed": [
    {
      "node_id": "bt:/1/1/1/1",
      "before": {
        "name": "precondition: hold(left_hand, clampgripper)"
      },
      "after": {
        "name": "selector: change_tool(left_hand, defaultgripper, clampgripper)"
      }
    },
    {
      "node_id": "bt:/1/1/1/2",
      "before": {
        "name": "action: pick_up(left_hand, clampgripper, lampbulb)"
      },
      "after": {
        "name": "precondition: hold(left_hand, clampgripper)"
      }
    }
  ]
}

## What it means

outcome_label: VALIDATED_ON_DIAGNOSED_CAUSE
goal_reached: True
v3_addressed: True
sidestep: False
replay.result: success
replay.ticks: 13
v3.verdict: ADDRESSED
v3.reason: parameters.deleted_name
