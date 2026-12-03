from __future__ import annotations

import argparse
import json
import os
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

try:
    import py_trees
except ImportError:
    print("py_trees is not installed. Install it with: pip install py_trees")
    sys.exit(1)


PROJECT_ROOT = Path(__file__).resolve().parent
CORAL_PIPELINE_DIR = PROJECT_ROOT / "coral_pipeline"
if str(CORAL_PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(CORAL_PIPELINE_DIR))

from btrace.shared.data_types import BlackboardReadRef  # noqa: E402
from btrace.step1_tick_capture.execution_logger import EnhancedExecutionLogger  # noqa: E402
from btrace.step1_tick_capture.structure_extractor import (  # noqa: E402
    build_structure_map,
    enrich_structure_map_from_runtime,
)
from btrace.step2_temporal_analysis import TemporalAnalyzer  # noqa: E402
from btrace.step3_causal_graph import CausalGraphBuilder  # noqa: E402
from btrace.step4_causality_testing import HalpernPearlTester, build_chain_ordering  # noqa: E402
from btrace.step5_explanation.explainer import Explainer, PipelineContextBuilder  # noqa: E402
from btrace.step5_explanation.llm_report_writer import LLMReportWriter  # noqa: E402
from btrace.step6_merit import MERITScorer  # noqa: E402
from btrace.step7_visualizer import build_replay_payload, write_replay_html, write_replay_json  # noqa: E402


BTCPP_DIR = CORAL_PIPELINE_DIR / "btrace" / "btcpp_final"
OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "real_bt"
CONTROL_TAGS = {
    "BehaviorTree",
    "root",
    "TreeNodesModel",
    "Action",
    "Condition",
    "Control",
    "Decorator",
    "SubTree",
}
COMPOSITE_TAGS = {"Sequence", "Selector", "Fallback", "Parallel"}
DECORATOR_TAGS = {
    "ForceSuccess",
    "ForceFailure",
    "Inverter",
    "Repeat",
    "RetryUntilSuccessful",
    "Timeout",
    "OnlyOnce",
    "WhileSuccess",
    "Loop",
    "CooldownSeconds",
    "CooldownMilliseconds",
}


@dataclass
class VisitorTickRecord:
    tick_id: int
    node_id: str
    node_name: str
    node_type: str
    status: str
    timestamp: float
    bb_snapshot: dict
    parent_id: Optional[str]


class RunContext:
    def __init__(self, fail_from_tick: Dict[str, int]) -> None:
        self.current_tick = 0
        self.blackboard: Dict[str, Any] = {}
        self.fail_from_tick = fail_from_tick
        self.writer_by_key: Dict[str, str] = {}
        self.read_refs: List[BlackboardReadRef] = []

    def write(self, node_name: str, key: str, value: Any) -> None:
        self.blackboard[key] = value
        self.writer_by_key[key] = node_name

    def read(self, node_name: str, key: str) -> Any:
        self.read_refs.append(BlackboardReadRef(node_name=node_name, key=key))
        return self.blackboard.get(key)

    def should_fail(self, node_name: str) -> bool:
        return node_name in self.fail_from_tick and self.current_tick >= self.fail_from_tick[node_name]


class SimulatedAction(py_trees.behaviour.Behaviour):
    def __init__(
        self,
        name: str,
        context: RunContext,
        input_ports: List[str],
        output_ports: List[str],
        xml_attrs: Dict[str, str],
    ) -> None:
        super().__init__(name=name)
        self.context = context
        self.input_ports = list(input_ports)
        self.output_ports = list(output_ports)
        self.xml_attrs = dict(xml_attrs)
        self.blackboard_reads = [self._key_for_port(port) for port in self.input_ports]
        self.blackboard_writes = [self._key_for_port(port) for port in self.output_ports]

    def _key_for_port(self, port_name: str) -> str:
        if port_name == "state" and self.xml_attrs.get("state"):
            return self.xml_attrs["state"]
        attr_value = self.xml_attrs.get(port_name)
        if attr_value and not (attr_value.startswith("{") and attr_value.endswith("}")):
            return attr_value
        if attr_value and attr_value.startswith("{") and attr_value.endswith("}"):
            return attr_value[1:-1]
        return f"{self.name}_{port_name}"

    def update(self) -> py_trees.common.Status:
        for key in self.blackboard_reads:
            self.context.read(self.name, key)

        failed = self.context.should_fail(self.name)
        for port_name in self.output_ports:
            key = self._key_for_port(port_name)
            if failed:
                value = "ABORTED" if port_name == "state" else "FAILURE_SIMULATED"
            else:
                value = "SUCCEEDED" if port_name == "state" else "OK"
            write_key = f"{key}_status" if port_name == "state" else key
            self.context.write(self.name, write_key, value)

        return py_trees.common.Status.FAILURE if failed else py_trees.common.Status.SUCCESS


class SimulatedCondition(py_trees.behaviour.Behaviour):
    def __init__(
        self,
        name: str,
        context: RunContext,
        input_ports: List[str],
        xml_attrs: Dict[str, str],
    ) -> None:
        super().__init__(name=name)
        self.context = context
        self.input_ports = list(input_ports)
        self.xml_attrs = dict(xml_attrs)
        self.blackboard_reads = [self._key_for_port(port) for port in self.input_ports]
        self.blackboard_writes: List[str] = []

    def _key_for_port(self, port_name: str) -> str:
        attr_value = self.xml_attrs.get(port_name)
        if attr_value and attr_value.startswith("{") and attr_value.endswith("}"):
            return attr_value[1:-1]
        if attr_value:
            return attr_value
        return f"{self.name}_{port_name}"

    def update(self) -> py_trees.common.Status:
        for key in self.blackboard_reads:
            self.context.read(self.name, key)
        return py_trees.common.Status.FAILURE if self.context.should_fail(self.name) else py_trees.common.Status.SUCCESS


class _DecoratorBase(py_trees.decorators.Decorator):
    def __init__(self, name: str, child: py_trees.behaviour.Behaviour) -> None:
        super().__init__(name=name, child=child)


class ForceSuccessDecorator(_DecoratorBase):
    def update(self) -> py_trees.common.Status:
        return py_trees.common.Status.SUCCESS


class ForceFailureDecorator(_DecoratorBase):
    def update(self) -> py_trees.common.Status:
        return py_trees.common.Status.FAILURE


class PassthroughDecorator(_DecoratorBase):
    def update(self) -> py_trees.common.Status:
        return self.decorated.status


class RepeatDecorator(_DecoratorBase):
    def __init__(self, name: str, child: py_trees.behaviour.Behaviour, num_cycles: int) -> None:
        super().__init__(name=name, child=child)
        self.num_cycles = max(1, num_cycles)

    def update(self) -> py_trees.common.Status:
        if self.decorated.status == py_trees.common.Status.FAILURE:
            return py_trees.common.Status.FAILURE
        return py_trees.common.Status.SUCCESS


class RetryDecorator(_DecoratorBase):
    def __init__(self, name: str, child: py_trees.behaviour.Behaviour, num_attempts: int) -> None:
        super().__init__(name=name, child=child)
        self.num_attempts = max(1, num_attempts)

    def update(self) -> py_trees.common.Status:
        if self.decorated.status == py_trees.common.Status.SUCCESS:
            return py_trees.common.Status.SUCCESS
        return py_trees.common.Status.FAILURE


class WaitSuccess(py_trees.behaviour.Behaviour):
    def update(self) -> py_trees.common.Status:
        return py_trees.common.Status.SUCCESS


class BTraceVisitorAdapter:
    """Small visitor-style adapter for collecting generic py_trees node visits."""

    def __init__(self, context: RunContext) -> None:
        self.context = context
        self.records: List[VisitorTickRecord] = []

    def visit(self, node: Any, parent: Optional[Any]) -> None:
        self.records.append(
            VisitorTickRecord(
                tick_id=self.context.current_tick,
                node_id=getattr(node, "name", "unknown"),
                node_name=getattr(node, "name", "unknown"),
                node_type=_node_type_for_visit(node),
                status=_status_as_str(getattr(node, "status", "INVALID")),
                timestamp=time.time(),
                bb_snapshot=dict(self.context.blackboard),
                parent_id=getattr(parent, "name", None) if parent is not None else None,
            )
        )


def _to_jsonable(value: Any) -> Any:
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, dict):
        return {str(k): _to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_to_jsonable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _strip_namespace(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _node_type_for_visit(node: Any) -> str:
    cls_name = node.__class__.__name__.lower()
    if any(token in cls_name for token in ("sequence", "selector", "parallel")):
        return "composite"
    if "decorator" in cls_name or "inverter" in cls_name or "timeout" in cls_name:
        return "decorator"
    if "condition" in cls_name:
        return "condition"
    return "action"


def _status_as_str(status: Any) -> str:
    if hasattr(status, "name"):
        return str(status.name)
    return str(status)


def _iter_nodes(root: Any) -> Iterable[Any]:
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        children = list(getattr(node, "children", []) or [])
        stack.extend(reversed(children))


def _visit_nodes(root: Any, visitor: BTraceVisitorAdapter) -> None:
    def walk(node: Any, parent: Optional[Any]) -> None:
        visitor.visit(node, parent)
        for child in getattr(node, "children", []) or []:
            walk(child, node)

    walk(root, None)


def _parse_failures(values: Optional[List[str]]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for raw in values or []:
        if ":" not in raw:
            print(f"Warning: ignoring invalid --fail value '{raw}'. Expected NodeName:tick_number.")
            continue
        node, tick_text = raw.rsplit(":", 1)
        try:
            out[node] = int(tick_text)
        except ValueError:
            print(f"Warning: ignoring invalid --fail tick in '{raw}'. Expected integer tick.")
    return out


def _parse_tree_nodes_model(root: ET.Element) -> Dict[str, Dict[str, List[str]]]:
    model: Dict[str, Dict[str, List[str]]] = {}
    for model_root in root.iter():
        if _strip_namespace(model_root.tag) != "TreeNodesModel":
            continue
        for node in list(model_root):
            tag = _strip_namespace(node.tag)
            node_id = node.attrib.get("ID") or node.attrib.get("id") or tag
            inputs: List[str] = []
            outputs: List[str] = []
            for port in list(node):
                port_tag = _strip_namespace(port.tag)
                port_name = port.attrib.get("name")
                if not port_name:
                    continue
                if port_tag == "input_port":
                    inputs.append(port_name)
                elif port_tag == "output_port":
                    outputs.append(port_name)
            model[node_id] = {"inputs": inputs, "outputs": outputs, "kind": tag}
    return model


def _find_behavior_tree_root(xml_root: ET.Element) -> ET.Element:
    if _strip_namespace(xml_root.tag) == "BehaviorTree":
        return xml_root
    main_tree = xml_root.attrib.get("main_tree_to_execute")
    first_bt: Optional[ET.Element] = None
    for child in xml_root.iter():
        if _strip_namespace(child.tag) != "BehaviorTree":
            continue
        if first_bt is None:
            first_bt = child
        if main_tree and child.attrib.get("ID") == main_tree:
            return child
    if first_bt is not None:
        return first_bt
    return xml_root


def _meaningful_children(element: ET.Element) -> List[ET.Element]:
    return [
        child
        for child in list(element)
        if _strip_namespace(child.tag) != "TreeNodesModel"
    ]


def _unique_name(base_name: str, used_names: Dict[str, int]) -> str:
    count = used_names.get(base_name, 0) + 1
    used_names[base_name] = count
    if count == 1:
        return base_name
    return f"{base_name}_{count}"


def _xml_node_name(element: ET.Element, used_names: Dict[str, int]) -> str:
    tag = _strip_namespace(element.tag)
    base_name = element.attrib.get("name") or element.attrib.get("ID") or tag
    return _unique_name(base_name, used_names)


def _first_int_attr(attrs: Dict[str, str], names: Iterable[str], default: int) -> int:
    for name in names:
        if name not in attrs:
            continue
        try:
            return int(attrs[name])
        except ValueError:
            continue
    return default


def _add_children(parent: Any, children: List[Any]) -> None:
    if hasattr(parent, "add_children"):
        parent.add_children(children)
    else:
        for child in children:
            parent.add_child(child)


def _make_sequence(name: str) -> Any:
    return py_trees.composites.Sequence(name=name, memory=False)


def _make_selector(name: str) -> Any:
    return py_trees.composites.Selector(name=name, memory=False)


def _make_parallel(name: str) -> Any:
    policy = py_trees.common.ParallelPolicy.SuccessOnAll()
    return py_trees.composites.Parallel(name=name, policy=policy)


def _make_timeout(name: str, child: Any, attrs: Dict[str, str]) -> Any:
    duration = float(attrs.get("msec", attrs.get("milliseconds", attrs.get("seconds", 0))) or 0)
    if "msec" in attrs or "milliseconds" in attrs:
        duration = duration / 1000.0
    try:
        return py_trees.decorators.Timeout(name=name, child=child, duration=duration)
    except TypeError:
        return PassthroughDecorator(name=name, child=child)


def _build_py_tree(
    element: ET.Element,
    model: Dict[str, Dict[str, List[str]]],
    context: RunContext,
    used_names: Dict[str, int],
) -> Any:
    tag = _strip_namespace(element.tag)
    attrs = dict(element.attrib)
    name = _xml_node_name(element, used_names)
    children_xml = _meaningful_children(element)

    if tag == "BehaviorTree":
        built_children = [_build_py_tree(child, model, context, used_names) for child in children_xml]
        if len(built_children) == 1:
            return built_children[0]
        root = _make_sequence(_unique_name("BehaviorTreeRoot", used_names))
        _add_children(root, built_children)
        return root

    if tag == "Sequence":
        node = _make_sequence(name)
        _add_children(node, [_build_py_tree(child, model, context, used_names) for child in children_xml])
        return node

    if tag in {"Selector", "Fallback"}:
        node = _make_selector(name)
        _add_children(node, [_build_py_tree(child, model, context, used_names) for child in children_xml])
        return node

    if tag == "Parallel":
        node = _make_parallel(name)
        _add_children(node, [_build_py_tree(child, model, context, used_names) for child in children_xml])
        return node

    if tag in DECORATOR_TAGS:
        child = _build_py_tree(children_xml[0], model, context, used_names) if children_xml else WaitSuccess(f"{name}_child")
        if tag == "ForceSuccess":
            return ForceSuccessDecorator(name=name, child=child)
        if tag == "ForceFailure":
            return ForceFailureDecorator(name=name, child=child)
        if tag == "Inverter":
            try:
                return py_trees.decorators.Inverter(name=name, child=child)
            except TypeError:
                return PassthroughDecorator(name=name, child=child)
        if tag == "Repeat":
            return RepeatDecorator(name=name, child=child, num_cycles=_first_int_attr(attrs, ["num_cycles", "num_cycles_", "N"], 1))
        if tag == "RetryUntilSuccessful":
            return RetryDecorator(name=name, child=child, num_attempts=_first_int_attr(attrs, ["num_attempts", "num_attempts_", "N"], 1))
        if tag == "Timeout":
            return _make_timeout(name, child, attrs)
        return PassthroughDecorator(name=name, child=child)

    if tag in {"WaitSeconds", "WaitMilliseconds"}:
        return WaitSuccess(name=name)

    model_key = attrs.get("ID") or tag
    ports = model.get(model_key, model.get(tag, {"inputs": [], "outputs": [], "kind": tag}))
    kind = str(ports.get("kind", tag))
    if kind == "Condition" or tag.endswith("Condition") or tag.startswith("Is") or tag.startswith("Check"):
        return SimulatedCondition(
            name=name,
            context=context,
            input_ports=list(ports.get("inputs", [])),
            xml_attrs=attrs,
        )

    return SimulatedAction(
        name=name,
        context=context,
        input_ports=list(ports.get("inputs", [])),
        output_ports=list(ports.get("outputs", [])),
        xml_attrs=attrs,
    )


def _load_bt(xml_path: Path, context: RunContext) -> Tuple[Any, Dict[str, Dict[str, List[str]]]]:
    xml_root = ET.parse(xml_path).getroot()
    model = _parse_tree_nodes_model(xml_root)
    behavior_tree_root = _find_behavior_tree_root(xml_root)
    used_names: Dict[str, int] = {}
    return _build_py_tree(behavior_tree_root, model, context, used_names), model


def _augment_tick_records(records: List[Any], context: RunContext) -> None:
    for rec in records:
        for delta in rec.blackboard_updates:
            writer = context.writer_by_key.get(delta.key)
            if writer:
                delta.writer_node = writer
        rec.blackboard_reads = list(context.read_refs)


def _run_ticks(root: Any, ticks: int, context: RunContext) -> Tuple[List[Any], List[VisitorTickRecord]]:
    logger = EnhancedExecutionLogger(shared_blackboard=context.blackboard)
    visitor = BTraceVisitorAdapter(context)
    tree = py_trees.trees.BehaviourTree(root)
    try:
        tree.setup(timeout=15)
    except TypeError:
        tree.setup()

    for tick in range(ticks):
        context.current_tick = tick
        context.writer_by_key = {}
        context.read_refs = []
        logger.start_tick(tick)
        tree.tick()
        _visit_nodes(root, visitor)
        for node in _iter_nodes(root):
            logger.visit_node(node)
        logger.end_tick()
        records = logger.get_tick_records()
        if records:
            _augment_tick_records([records[-1]], context)
    return logger.get_tick_records(), visitor.records


def _top_discovered_cause(causality_results: List[Any]) -> Tuple[Optional[str], float]:
    actual = [r for r in causality_results if getattr(r, "is_actual_cause", False)]
    candidates = actual or list(causality_results)
    if not candidates:
        return None, 0.0
    top = sorted(candidates, key=lambda r: (-float(getattr(r, "responsibility", 0.0)), int(getattr(r, "tick", 10**9))))[0]
    return getattr(top, "node_name", None), float(getattr(top, "responsibility", 0.0))


def _run_pipeline(bt_file: Path, ticks: int, fail_from_tick: Dict[str, int]) -> None:
    context = RunContext(fail_from_tick)
    root, _model = _load_bt(bt_file, context)
    node_names = [getattr(node, "name", "unknown") for node in _iter_nodes(root)]
    node_count = len(node_names)

    missing_failures = sorted(set(fail_from_tick) - set(node_names))
    if missing_failures:
        print(f"Warning: --fail node(s) not found: {', '.join(missing_failures)}")
        print("Valid parsed node names:")
        for name in sorted(node_names):
            print(f"  - {name}")

    tick_records, visitor_records = _run_ticks(root, ticks, context)
    structure_map = build_structure_map(root)
    structure_map = enrich_structure_map_from_runtime(structure_map, tick_records)

    temporal = TemporalAnalyzer()
    for rec in tick_records:
        temporal.add_tick_data(rec)
    patterns = temporal.analyze_patterns()
    changepoints = temporal.detect_changepoints()

    causal_graph = CausalGraphBuilder().build(tick_records, structure_map)
    tester = HalpernPearlTester(
        tick_records,
        structure_map,
        root_node_name=getattr(root, "name", "Root"),
        dag=causal_graph.graph,
    )
    causality_results = tester.test_all_candidates(list(causal_graph.failure_nodes))
    confirmed = [
        fn
        for fn in causal_graph.failure_nodes
        if any(r.is_actual_cause and r.node_name == fn.node_name for r in causality_results)
    ]
    chain_ordering = build_chain_ordering(causal_graph.graph, confirmed)

    explanation = Explainer(
        tick_records=tick_records,
        structure_map=structure_map,
        causality_results=causality_results,
        causal_graph=causal_graph,
        chain_ordering=chain_ordering,
        patterns=patterns,
        changepoints=changepoints,
    ).explain_mission()

    pipeline_context = PipelineContextBuilder().build_context(
        mission_explanation=explanation,
        tick_records=tick_records,
        patterns=patterns,
        changepoints=changepoints,
        dataflow_result=None,
        causal_graph_result=causal_graph,
        causality_results=causality_results,
        chain_ordering=chain_ordering,
    )
    openai_api_key = os.getenv("OPENAI_API_KEY")
    llm_report = None
    if openai_api_key:
        llm_report = LLMReportWriter(openai_api_key).generate_report(explanation, pipeline_context)

    merit = MERITScorer(
        explanation=explanation,
        tick_records=tick_records,
        structure_map=structure_map,
        causal_graph=causal_graph,
        causality_results=causality_results,
        chain_ordering=chain_ordering,
        patterns=patterns,
        changepoints=changepoints,
    ).score()

    bt_stem = bt_file.stem
    output_dir = OUTPUT_ROOT / bt_stem
    os.makedirs(output_dir, exist_ok=True)
    try:
        py_trees.display.render_dot_tree(root, name=bt_file.stem, target_directory=str(output_dir))
    except Exception:
        pass

    step1 = {
        "bt_file": str(bt_file),
        "tick_records_count": len(tick_records),
        "tick_records": _to_jsonable(tick_records),
        "visitor_records": _to_jsonable(visitor_records),
        "structure_map": _to_jsonable(structure_map),
    }
    step2 = {"patterns": _to_jsonable(patterns), "changepoints": _to_jsonable(changepoints)}
    step3 = {
        "failure_nodes": _to_jsonable(causal_graph.failure_nodes),
        "graph_nodes": list(causal_graph.graph.nodes()) if causal_graph.graph is not None else [],
        "graph_edges": list(causal_graph.graph.edges()) if causal_graph.graph is not None else [],
        "edge_evidence": _to_jsonable(causal_graph.edge_evidence),
    }
    step4 = {
        "causality_results": _to_jsonable(causality_results),
        "chain_ordering": _to_jsonable(chain_ordering),
    }
    step5 = {
        "explanation": _to_jsonable(explanation),
        "pipeline_context": _to_jsonable(pipeline_context),
        "llm_report": llm_report,
    }
    step6 = {"merit": _to_jsonable(merit)}
    step7 = build_replay_payload(
        tick_records=tick_records,
        structure_map=structure_map,
        explanation=explanation,
        causality_results=causality_results,
        chain_ordering=chain_ordering,
        merit=merit,
        metadata={
            "bt_file": str(bt_file),
            "ticks": ticks,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        },
    )

    discovered, responsibility = _top_discovered_cause(causality_results)
    true_root_causes = list(fail_from_tick.keys())
    if true_root_causes:
        match: Any = discovered in true_root_causes
        match_note = None
    else:
        match = False
        match_note = "no_injection_baseline"

    injected_failures = [{"node": node, "from_tick": tick} for node, tick in fail_from_tick.items()]
    validation = {
        "bt_file": str(bt_file),
        "bt_stem": bt_stem,
        "ticks_simulated": ticks,
        "injected_failures": injected_failures,
        "true_root_causes": true_root_causes,
        "discovered_root_cause": discovered,
        "discovered_responsibility": responsibility,
        "match": match,
        "match_note": match_note,
        "merit_composite": getattr(merit, "composite", None),
    }
    index = {
        "bt_file": str(bt_file),
        "bt_stem": bt_stem,
        "run_timestamp": datetime.now(timezone.utc).isoformat(),
        "ticks": ticks,
        "node_count": node_count,
        "injected_failures": injected_failures,
        "outputs": {
            "step1": "step1_tick_capture.json",
            "step2": "step2_temporal.json",
            "step3": "step3_causal_graph.json",
            "step4": "step4_causality.json",
            "step5": "step5_explanation.json",
            "llm_report": "llm_report.md",
            "step6": "step6_merit.json",
            "step7_replay_json": "step7_replay.json",
            "step7_replay_html": "step7_replay.html",
            "validation": "ground_truth_validation.json",
        },
    }

    files = {
        "step1_tick_capture.json": step1,
        "step2_temporal.json": step2,
        "step3_causal_graph.json": step3,
        "step4_causality.json": step4,
        "step5_explanation.json": step5,
        "step6_merit.json": step6,
        "ground_truth_validation.json": validation,
        "pipeline_index.json": index,
    }
    for filename, payload in files.items():
        (output_dir / filename).write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    write_replay_json(step7, output_dir / "step7_replay.json")
    write_replay_html(step7, output_dir / "step7_replay.html", title=f"BTrace Replay: {bt_stem}")
    if llm_report:
        (output_dir / "llm_report.md").write_text(llm_report, encoding="utf-8")

    _print_summary(
        bt_file=bt_file,
        node_count=node_count,
        ticks=ticks,
        injected_failures=injected_failures,
        output_dir=output_dir,
        discovered=discovered,
        responsibility=responsibility,
        true_root_causes=true_root_causes,
        match=match,
        match_note=match_note,
        merit_composite=float(getattr(merit, "composite", 0.0)),
        llm_report_generated=bool(llm_report),
    )


def _print_summary(
    bt_file: Path,
    node_count: int,
    ticks: int,
    injected_failures: List[Dict[str, Any]],
    output_dir: Path,
    discovered: Optional[str],
    responsibility: float,
    true_root_causes: List[str],
    match: bool,
    match_note: Optional[str],
    merit_composite: float,
    llm_report_generated: bool,
) -> None:
    injected_text = ", ".join(f"{item['node']} @ tick {item['from_tick']}" for item in injected_failures) or "none"
    true_text = ", ".join(true_root_causes) or "none"
    match_text = "BASELINE" if match_note == "no_injection_baseline" else ("YES" if match else "NO")
    discovered_text = discovered or "none"
    print("+======================================================+")
    print("|  BTrace Real BT Runner                               |")
    print("+======================================================+")
    print(f"|  BT file      : {str(bt_file):<35.35} |")
    print(f"|  Nodes parsed : {str(node_count):<35.35} |")
    print(f"|  Ticks run    : {str(ticks):<35.35} |")
    print(f"|  Injected     : {injected_text:<35.35} |")
    print(f"|  Output dir   : {str(output_dir.relative_to(PROJECT_ROOT)) + os.sep:<35.35} |")
    print("+======================================================+")
    cause_line = f"{discovered_text}  (responsibility: {responsibility:.4f})"
    print(f"|  Discovered cause  : {cause_line:<29.29} |")
    print(f"|  True cause        : {true_text:<29.29} |")
    print(f"|  Match             : {match_text:<29.29} |")
    print(f"|  MERIT score       : {merit_composite:<29.4f} |")
    print(f"|  LLM report        : {'generated' if llm_report_generated else 'skipped':<29.29} |")
    print("+======================================================+")


def _list_xml_files() -> None:
    if not BTCPP_DIR.exists():
        print(f"btcpp_final directory not found: {BTCPP_DIR}")
        return
    xml_files = sorted(BTCPP_DIR.glob("*.xml"))
    if not xml_files:
        print(f"No XML files found in {BTCPP_DIR}")
        return
    for xml_file in xml_files:
        print(Path("btcpp_final") / xml_file.name)


def _resolve_bt_path(raw_path: str) -> Path:
    raw_candidate = Path(raw_path)
    if raw_candidate.is_absolute():
        candidate = raw_candidate
    elif raw_candidate.parts and raw_candidate.parts[0] == "btcpp_final":
        candidate = BTCPP_DIR / Path(*raw_candidate.parts[1:])
    else:
        candidate = PROJECT_ROOT / raw_candidate
        try:
            candidate.relative_to(BTCPP_DIR)
        except ValueError:
            candidate = BTCPP_DIR / raw_candidate
    try:
        candidate.relative_to(BTCPP_DIR)
    except ValueError:
        print(f"Error: --bt must point to an XML file inside {BTCPP_DIR}")
        sys.exit(1)
    if not candidate.exists():
        print(f"Error: XML file not found: {candidate}")
        sys.exit(1)
    if candidate.suffix.lower() != ".xml":
        print(f"Error: --bt must point to an XML file: {candidate}")
        sys.exit(1)
    return candidate


def main() -> None:
    parser = argparse.ArgumentParser(description="Run BTrace on any BehaviorTree.CPP XML file in btcpp_final/.")
    parser.add_argument("--bt", help="Path to XML file inside btcpp_final/. Required unless --list.")
    parser.add_argument("--ticks", type=int, default=60, help="Number of ticks to simulate. Default: 60.")
    parser.add_argument("--fail", action="append", help='Inject failure as "NodeName:tick_number". Can be repeated.')
    parser.add_argument("--list", action="store_true", help="List XML files in btcpp_final/ and exit.")
    args = parser.parse_args()

    if args.list:
        _list_xml_files()
        return

    if not args.bt:
        parser.error("--bt is required unless --list is used")

    bt_path = _resolve_bt_path(args.bt)
    _run_pipeline(bt_path, args.ticks, _parse_failures(args.fail))


if __name__ == "__main__":
    main()
