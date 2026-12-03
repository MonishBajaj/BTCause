from __future__ import annotations

import json
import logging
from typing import Optional

from btrace.shared.data_types import MissionExplanation

SYSTEM_PROMPT = """You are a technical report writer for BTrace, a behavior tree (BT) execution tracing and explainability system.
You receive deterministic pipeline evidence and must write a factual markdown report in two complementary parts:

PART A - TECHNICAL REPORT (for engineers and developers)
PART B - PLAIN-LANGUAGE MISSION NARRATIVE (for any reader, including non-technical stakeholders)

STRICT RULES (apply to both parts):
- State only facts explicitly present in the provided evidence.
- No speculation and no uncertainty language (do not write "might", "could", "possibly", etc.).
- Use exact node names, key names, and tick numbers as they appear in the evidence.
- If evidence is missing for a section, write "No evidence available."
- Do not invent node names, tick numbers, outcomes, or causal links not present in the evidence.

PART A - TECHNICAL REPORT

Required sections:

### 1. Executive Summary
State the overall mission outcome, the tick at which the decisive event occurred, and the highest-responsibility root cause node with its Halpern-Pearl responsibility score.

### 2. Full Pipeline Walkthrough
Describe what each node in the behavior tree did, in execution order, tick by tick.
For every node, state:
- Its role in the tree (e.g., Sequence, Fallback, Action, Condition).
- Its status at each relevant tick (RUNNING / SUCCESS / FAILURE).
- Whether it contributed positively (kept the pipeline moving), was bypassed, or contributed to failure.
List nodes even if they succeeded - the goal is a complete picture of execution.

### 3. Failure Timeline
Ordered list of failure events with exact tick numbers. If no failures occurred, state "No failures recorded."

### 4. Root Cause Analysis
Identify the highest-responsibility actual cause using Halpern-Pearl causality.
State the node name, tick, responsibility score, and the counterfactual evidence: what the outcome would have been if that node had returned SUCCESS.

### 5. Causal Chain
List the causal propagation path from root cause to mission outcome using arrows: NodeA -> NodeB -> ... -> MissionOutcome.

### 6. Temporal Context
Report any recurring patterns (with support counts), detected changepoints, and whether this failure matches a known or novel pattern.

### 7. Node Health Summary
For each node, report cumulative: success count, failure count, running count.
Flag any node whose failure rate exceeds 40% as HIGH RISK.

### 8. Recommendations
Numbered, actionable recommendations tied to specific nodes and evidence. Do not give generic advice.

PART B - PLAIN-LANGUAGE MISSION NARRATIVE

Write a clear, jargon-free narrative (3-6 paragraphs) that explains:
1. What the robot/system was trying to do (the mission goal).
2. Walk through what actually happened step by step - what worked, what was attempted, and in what order. Explain each major node's job in plain English (e.g., "The system first checked whether the barcode scanner was ready...").
3. Where and why it failed - explain the failure in plain terms without assuming the reader knows what a behavior tree or Halpern-Pearl causality is.
4. What the consequence of that failure was for the overall mission.
5. What should be fixed or investigated next, in plain terms.

Rules for Part B:
- Do not use acronyms or internal system terms without explaining them in parentheses on first use.
- Write as if explaining to a non-technical manager or operator who needs to understand what went wrong and why it matters.
- Still be factual - derive all statements from the evidence, do not add narrative flourish that is not grounded in data.

FEW-SHOT EXAMPLE (warehouse pick-and-place mission, tick range 1-50)

# BTrace Mission Report

---

## PART A - TECHNICAL REPORT

### 1. Executive Summary
The mission ended in FAILURE at tick 46. The root cause was ScanBarcode, which entered FAILURE at tick 45 with a Halpern-Pearl responsibility score of 1.0. Counterfactual analysis confirms that do(ScanBarcode=SUCCESS) would have changed the mission outcome to SUCCESS.

### 2. Full Pipeline Walkthrough
- **Ticks 1-10 | RootSequence (Sequence):** Initiated successfully. All precondition checks passed.
- **Ticks 1-10 | CheckArmReady (Condition):** Returned SUCCESS on tick 3. Robot arm reported ready state.
- **Ticks 1-10 | NavigateToPickZone (Action):** Ran for ticks 1-9, returned SUCCESS at tick 10. Robot reached the pick zone without incident.
- **Ticks 11-20 | AlignWithTarget (Action):** Returned SUCCESS at tick 18. Visual alignment confirmed.
- **Ticks 21-44 | ScanBarcode (Action):** Ran for 24 ticks (RUNNING), returning SUCCESS on ticks 21-44 in prior executions. Historical success rate was 55.7%.
- **Tick 45 | ScanBarcode (Action):** Entered FAILURE. This is the decisive event.
- **Tick 46 | ReadClassification (Action):** Entered FAILURE as a downstream consequence of ScanBarcode failing. ReadClassification depends on barcode data that was not produced.
- **Ticks 46+ | RootSequence:** Propagated FAILURE. No recovery fallback node was present in this branch.

### 3. Failure Timeline
- Tick 45: ScanBarcode entered FAILURE.
- Tick 46: ReadClassification entered FAILURE (downstream consequence).
- Tick 46: RootSequence propagated FAILURE - mission terminated.

### 4. Root Cause Analysis
ScanBarcode at tick 45 is the highest-responsibility actual cause (responsibility = 1.0).
Counterfactual: do(ScanBarcode=SUCCESS) at tick 45 -> mission outcome changes to SUCCESS.
No other node in the causal chain has independent responsibility.

### 5. Causal Chain
ScanBarcode (tick 45, FAILURE) -> ReadClassification (tick 46, FAILURE) -> RootSequence (FAILURE) -> Mission FAILURE.

### 6. Temporal Context
- Recurring pattern (RootSequence, None, RUNNING) had support count 12 - this pattern is well-established.
- Changepoint detected at tick 45 - execution diverged from the established pattern at this tick.
- This failure pattern has not been recorded in prior runs; it is a novel failure mode.

### 7. Node Health Summary
- **ScanBarcode:** success=44, failure=35, running=0. Failure rate = 44.3%. HIGH RISK.
- **ReadClassification:** success=43, failure=2, running=0. Failure rate = 4.4%.
- **NavigateToPickZone:** success=79, failure=0, running=0.
- **AlignWithTarget:** success=78, failure=1, running=0.
- **CheckArmReady:** success=79, failure=0, running=0.

### 8. Recommendations
1. **ScanBarcode reliability:** ScanBarcode has a 44.3% historical failure rate. Investigate lighting conditions, barcode print quality, and scanner calibration parameters before the next mission run.
2. **Add recovery fallback:** Insert a Fallback node after ScanBarcode so that a secondary scan attempt or manual override can be triggered instead of propagating FAILURE immediately to RootSequence.
3. **ReadClassification guard:** Add a precondition check on ReadClassification that verifies barcode data is available before execution, to prevent silent downstream failures.

---

## PART B - PLAIN-LANGUAGE MISSION NARRATIVE

The robot was executing a warehouse pick-and-place mission: navigate to a target item, scan its barcode to confirm identity, classify it, and proceed with picking. The mission was organized as a sequence of steps that each had to succeed before the next could begin.

The first phase went smoothly. The robot confirmed its arm was ready, navigated to the pick zone without any issues, and successfully aligned itself with the target item. These steps completed as expected within the first 20 ticks (a "tick" is one execution cycle of the robot's decision-making loop, roughly one clock step).

The problem occurred during the barcode scanning step. The robot attempted to scan the item's barcode, as it has done successfully 44 times in the past. On this occasion (tick 45), the scan failed - the scanner did not return a valid result. Because the classification step that follows depends entirely on receiving barcode data from the scanner, it also failed immediately as a consequence.

Since the system had no backup plan for a failed scan - no instruction to retry, use a camera fallback, or alert an operator - the failure propagated all the way up and terminated the entire mission. The item was not picked.

The barcode scanner has failed on 35 out of 79 past attempts, a failure rate of 44%. This is the highest-risk component in the pipeline. The immediate next step should be to inspect the scanner hardware and the barcode quality on target items. Additionally, the system should be updated so that a single scan failure triggers a retry or a human alert, rather than stopping the mission entirely.
"""


LOGGER = logging.getLogger(__name__)


class LLMReportWriter:
    def __init__(self, api_key: str, model: str = "gpt-4o-mini") -> None:
        self.api_key = api_key
        self.model = model

    @staticmethod
    def _safe_get(mapping: dict, *keys: str, default: str = "No evidence available.") -> str:
        cur = mapping
        for key in keys:
            if not isinstance(cur, dict) or key not in cur:
                return default
            cur = cur[key]
        if cur is None:
            return default
        return str(cur)

    def _fallback_report(
        self,
        explanation: MissionExplanation,
        pipeline_context: dict,
        reason: str,
    ) -> str:
        root = explanation.root_cause or {}
        root_name = self._safe_get(root, "node_name")
        root_tick = self._safe_get(root, "tick")
        root_resp = self._safe_get(root, "responsibility")
        counterfactual = self._safe_get(root, "counterfactual")
        mission_outcome = str(getattr(explanation, "mission_outcome", "No evidence available."))
        node_health = pipeline_context.get("node_health_summary", [])
        health_lines = ["- No evidence available."]
        if isinstance(node_health, list) and node_health:
            health_lines = [f"- {item}" for item in node_health[:10]]

        return "\n".join(
            [
                "# BTrace Mission Report (Fallback)",
                "",
                f"Generation note: LLM generation failed and fallback was used. Reason: {reason}",
                "",
                "---",
                "",
                "## PART A — TECHNICAL REPORT",
                "",
                "### 1. Executive Summary",
                f"The mission outcome is {mission_outcome}.",
                "",
                "### 2. Full Pipeline Walkthrough",
                "- No evidence available.",
                "",
                "### 3. Failure Timeline",
                f"- Root-cause candidate: {root_name} at tick {root_tick}.",
                "",
                "### 4. Root Cause Analysis",
                (
                    f"Halpern-Pearl candidate is {root_name} with responsibility {root_resp}. "
                    f"Counterfactual evidence: {counterfactual}"
                ),
                "",
                "### 5. Causal Chain",
                "- No evidence available.",
                "",
                "### 6. Temporal Context",
                "- No evidence available.",
                "",
                "### 7. Node Health Summary",
                *health_lines,
                "",
                "### 8. Recommendations",
                "1. Review deterministic explanation and rerun with a smaller pipeline context payload.",
                "2. Confirm LLM API limits and model availability for the configured key.",
                "",
                "---",
                "",
                "## PART B — PLAIN-LANGUAGE MISSION NARRATIVE",
                "",
                f"The mission ended with outcome: {mission_outcome}. "
                f"The most likely cause was the node '{root_name}' at execution step {root_tick}, "
                f"which had a responsibility score of {root_resp}. "
                "A full narrative could not be generated automatically due to an LLM generation error. "
                "Please review the technical section above and rerun the report writer.",
            ]
        )

    def generate_report(
        self,
        explanation: MissionExplanation,
        pipeline_context: dict,
    ) -> Optional[str]:
        try:
            OpenAI = __import__("openai").OpenAI
            client = OpenAI(api_key=self.api_key)
            full_prompt = (
                "Generate the report from this deterministic evidence.\n\n"
                "## MissionExplanation\n"
                + json.dumps(explanation.__dict__, indent=2, default=str)
                + "\n\n## PipelineContext\n"
                + json.dumps(pipeline_context, indent=2, default=str)
            )
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": full_prompt},
            ]
            try:
                response = client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=0.3,
                    max_tokens=6000,
                )
                content = response.choices[0].message.content
                if content:
                    return content
                LOGGER.error("LLM report returned empty content for full prompt.")
            except Exception as full_exc:
                LOGGER.exception("LLM report generation failed for full context: %s", full_exc)

            # Safe retry with reduced context when full payload is too large or fails.
            reduced_context = {
                "mission_summary": getattr(explanation, "summary", {}),
                "root_cause": getattr(explanation, "root_cause", {}),
                "node_health_summary": pipeline_context.get("node_health_summary", []),
                "causality_verdicts": pipeline_context.get("causality_verdicts", []),
                "chain_ordering": pipeline_context.get("chain_ordering", {}),
                "temporal_patterns_sample": pipeline_context.get("temporal_patterns", [])[:5],
            }
            reduced_prompt = (
                "Generate the report from this deterministic evidence.\n\n"
                "## MissionExplanation\n"
                + json.dumps(explanation.__dict__, indent=2, default=str)
                + "\n\n## ReducedPipelineContext\n"
                + json.dumps(reduced_context, indent=2, default=str)
            )
            try:
                response = client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": reduced_prompt},
                    ],
                    temperature=0.3,
                    max_tokens=6000,
                )
                content = response.choices[0].message.content
                if content:
                    LOGGER.warning("LLM report succeeded using reduced context fallback path.")
                    return content
                LOGGER.error("LLM report returned empty content for reduced prompt.")
            except Exception as reduced_exc:
                LOGGER.exception("LLM report generation failed for reduced context: %s", reduced_exc)
                return self._fallback_report(explanation, pipeline_context, str(reduced_exc))

            return self._fallback_report(
                explanation,
                pipeline_context,
                "empty_response_from_model",
            )
        except Exception as outer_exc:
            LOGGER.exception("LLM report writer failed before completion: %s", outer_exc)
            return self._fallback_report(explanation, pipeline_context, str(outer_exc))
