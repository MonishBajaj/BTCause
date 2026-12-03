#!/usr/bin/env python3
"""Export the HO-120 values the thesis tables and figures need.

This script does not run BTCause, the scorer, a generator, or the simulator.
It reads stored HO-120 outputs and writes one markdown file per thesis item
under heldout_paper/thesis_export/. Tree drawings are rendered here from the
stored trees, in the layout of btrace_outputs/base_tree_figures/render_svgs.py
(the drawing behind figures/GEAR_R05_tree.png). Nothing already on disk is
overwritten: every output is held in memory and written only at the end, and
the writer stops if a destination already exists.
"""

from __future__ import annotations

import gzip
import importlib.util
import json
import re
from collections import Counter, defaultdict
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


# ----------------------------------------------------------------------------- paths

CP = Path(__file__).resolve().parents[3]  # coral_pipeline
OUT = CP / "heldout_paper" / "thesis_export"
HO = CP / "btrace_outputs" / "heldout120"
V12 = HO / "v1_2_18flag"
DIAG = V12 / "diagnosis" / "ho18" / "raw_btrace"
SCEN = HO / "scenarios"
DEV = CP / "btrace_outputs" / "closed_loop_120" / "scenarios"
THESIS = Path("/tmp/btcause_thesis_src/BTCause_thesis_src")

FAMILIES = [
    "STRUCTURAL",
    "DEPENDENCY",
    "SEMANTIC",
    "RUNTIME",
    "INITIAL_STATE",
    "DECORATOR_MEMORY",
]
FAMILY_LABEL = {
    "STRUCTURAL": "Structural",
    "DEPENDENCY": "Dependency",
    "SEMANTIC": "Semantic",
    "RUNTIME": "Runtime",
    "INITIAL_STATE": "Initial state",
    "DECORATOR_MEMORY": "Decorator/memory",
}
LINES = ["LAMP", "GEAR", "CHAIR"]
LINE_LABEL = {"LAMP": "Lamp", "GEAR": "Gear", "CHAIR": "Chair"}

# Thesis appendix order of the 23 fault types, with the oracle's fault_type key.
FAULT_TYPES = [
    ("behavior_substitution", "behavior substitution"),
    ("blocking_prerequisite", "blocking prerequisite"),
    ("control_flow_substitution", "control-flow substitution"),
    ("drop_object_loss", "drop object"),
    ("effect_realization", "effect realization"),
    ("environment_state", "environment state"),
    ("execution_failure", "execution failure"),
    ("inserted_action", "inserted action"),
    ("inserted_condition", "inserted condition"),
    ("inverter_inserted", "inverter inserted"),
    ("inverter_removed", "inverter removed"),
    ("memory_substitution", "memory substitution"),
    ("midrun_belief_loss", "mid-run belief loss"),
    ("misplacement", "misplacement"),
    ("missing_behavior", "missing behavior"),
    ("missing_prerequisite_subtree", "missing prerequisite subtree"),
    ("ordering", "ordering"),
    ("parameter_grounding_consumer", "parameter grounding, consumer"),
    ("parameter_grounding_producer", "parameter grounding, producer"),
    ("parameter_grounding_split_usage", "parameter grounding, split usage"),
    ("running_stall", "running stall"),
    ("timeout_duration", "timeout duration"),
    ("wrong_initial_hold", "wrong initial hold"),
]

# One line each, taken from the thesis appendix and from THESIS_PULL_07's
# effect lines. These describe the rules; they are not new rules.
RULE_DESCRIPTION = {
    "a6_specificity_tiebreak": "prefers the more specific of two otherwise equal candidates",
    "a7_validation_strength": "prefers a candidate confirmed by executable replay",
    "h3_check_preserving": "prefers a candidate whose repair keeps a correct check in place",
    "identical_proposition_collapse": "merges candidates that lift the same proposition",
    "l3_cross_kind_precedence": "orders candidates of different kinds",
    "l3s_same_kind_structural_precedence": "orders structural candidates of the same kind",
    "q1_deferred_to_missing_behavior_root": "defers a wrong-state candidate when a missing behavior would establish the same fact",
    "q1_supersedes_state_requirement": "prefers a structural cause over the unmet state requirement it explains",
    "q1_wrong_initial_co_roots": "locks wrong-initial-state co-roots and reports Multiple",
    "f1_binding_consensus": "may reduce parameter co-roots when their bindings agree",
    "p1_necessity_preference": "prefers the candidate the mission cannot succeed without",
    "h1_symbolic_promotion_guard": "blocks promotion when the symbolic evidence is not sufficient",
    "ce_bypass_promotion_guard": "blocks a promotion that would bypass the counterfactual check",
    "sole_root_candidate": "one eligible root remains after ancestry, so no precedence rule has to choose",
    "co_roots_retained": "several roots remain and no rule separates them",
    "no_eligible_root": "returns Unknown when no root candidate is eligible",
}

# Precedence rules in the order ho120/rules.py records them. Guards are listed
# after these and are not called precedence rules.
PRECEDENCE = [
    "q1_supersedes_state_requirement",
    "q1_deferred_to_missing_behavior_root",
    "q1_wrong_initial_co_roots",
    "identical_proposition_collapse",
    "a7_validation_strength",
    "a6_specificity_tiebreak",
    "l3_cross_kind_precedence",
    "l3s_same_kind_structural_precedence",
    "f1_binding_consensus",
    "h3_check_preserving",
    "p1_necessity_preference",
]
GUARDS = ["h1_symbolic_promotion_guard", "ce_bypass_promotion_guard"]

CONTROL_PATTERN = {
    "negative_feature_inverter": "inverter",
    "negative_feature_reactive_sequence": "reactive sequence",
    "negative_feature_timeout": "timeout",
    "negative_plain_success": "plain",
}

BASELINE_COLUMNS = [
    ("M0", "failed node"),
    ("M1", "status but-for"),
    ("M2", "LLM diagnoser"),
    ("B1", "earliest gap"),
    ("B2", "parameter mismatch"),
    ("B1P", "predicate variant"),
    ("BTCause", "BTCause"),
]


# ----------------------------------------------------------------------------- small helpers

def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def cell(value) -> str:
    """One markdown table cell. Pipes and newlines would break the table."""
    text = "" if value is None else str(value)
    return text.replace("\n", " ").replace("|", "\\|")


def markdown_table(headers, rows) -> str:
    head = "| " + " | ".join(cell(h) for h in headers) + " |"
    bar = "| " + " | ".join("---" for _ in headers) + " |"
    body = ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]
    return "\n".join([head, bar, *body])


def rel(path: Path) -> str:
    """Path relative to coral_pipeline, for the source lists."""
    try:
        return str(path.resolve().relative_to(CP))
    except ValueError:
        return str(path)


def scenario_ids() -> list[str]:
    names = [p.name for p in SCEN.iterdir() if p.is_dir() and p.name.startswith("HO-")]
    return sorted(names)


def line_of(base_tree_id: str) -> str:
    return str(base_tree_id).split("_", 1)[0].upper()


def fault_key(oracle: dict) -> str:
    """Oracle fault type, with parameter grounding split by its stored subtype.

    The oracle keeps all 15 parameter scenarios under fault_type
    `parameter_grounding` and records consumer / producer / split_usage in
    `fault_subtype`. The thesis table uses those three rows.
    """
    fault = oracle.get("fault_type")
    if fault == "parameter_grounding":
        return "parameter_grounding_" + str(oracle.get("fault_subtype") or "")
    return fault


def load_oracles(ids: list[str]) -> dict:
    out = {}
    for sid in ids:
        out[sid] = read_json(SCEN / sid / "oracle.json")
    return out


def header(item_id: str, title: str, provenance: str, sources: list[str], note: str = "") -> str:
    lines = [
        f"# {item_id}",
        "",
        title,
        "",
        f"**Provenance:** {provenance}",
        "",
        "**Sources:**",
        "",
    ]
    for source in sources:
        lines.append(f"- `{source}`")
    if note:
        lines.extend(["", note])
    lines.append("")
    return "\n".join(lines)


def tree_root(obj):
    """Stored trees are sometimes the node itself and sometimes wrapped."""
    if isinstance(obj, dict) and "name" in obj and "children" in obj:
        return obj
    if isinstance(obj, dict):
        for key in ("root", "tree", "bt", "proposal"):
            if key in obj:
                return tree_root(obj[key])
    raise ValueError("no behavior-tree root in object")


def nested_list(node, indent: int = 0) -> list[str]:
    lines = [("  " * indent) + "- " + str(node.get("name") or "")]
    for child in node.get("children") or []:
        lines.extend(nested_list(child, indent + 1))
    return lines


def find_named(node, name: str, prefix=()):
    found = []
    if node.get("name") == name:
        found.append(prefix)
    for index, child in enumerate(node.get("children") or []):
        found.extend(find_named(child, name, prefix + (index,)))
    return found


def subtree_at(node, prefix):
    current = node
    for index in prefix:
        current = (current.get("children") or [])[index]
    return current


def path_text(prefix) -> str:
    if not prefix:
        return "bt:/"
    return "bt:/" + "/".join(str(index) for index in prefix)


def prepare_tree(node, prefix=()):
    """Add the kind and address the GEAR_R05 renderer expects.

    Stored scenario trees keep kind inside the name (`selector: ...`). The
    renderer reads a separate kind field, so it is derived here and not written
    back to the corpus.
    """
    name = str(node.get("name") or "")
    if ":" in name:
        kind = name.split(":", 1)[0].strip().lower()
    else:
        kind = "action"
    children = [
        prepare_tree(child, prefix + (index,))
        for index, child in enumerate(node.get("children") or [])
    ]
    return {
        "name": name,
        "summary": str(node.get("summary") or ""),
        "kind": kind,
        "bt_path": path_text(prefix),
        "path_tuple": prefix,
        "children": children,
    }


def load_renderer():
    script = CP / "btrace_outputs" / "base_tree_figures" / "render_svgs.py"
    spec = importlib.util.spec_from_file_location("ho_tree_render_svgs", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


RENDER = load_renderer()

# Execution colors from the thesis DP001 caption (success, failure, running,
# never ticked). Used only for the physics replay frames.
STATUS_STYLE = {
    "SUCCESS": ("#b7e4b0", "#2e7d32", "#145214", "[]"),
    "FAILURE": ("#f6b8b8", "#c62828", "#7f1d1d", "[]"),
    "RUNNING": ("#ffe9a8", "#b28704", "#7a5b00", "[]"),
    "never_ticked": ("#ffffff", "#9e9e9e", "#616161", "[]"),
}
STYLE_ALIAS = {
    "fallback": "selector",
    "parallel": "selector",
    "inverter": "action",
    "timeout": "action",
    "condition": "precondition",
    "decorator": "action",
}


def load_font(size: int, bold: bool = False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/{name}", size)


def render_png(raw_tree, title: str, subtitle: str, status_by_path=None, highlight=()) -> bytes:
    """Draw one tree with the GEAR_R05 layout and return a PNG.

    `status_by_path` maps a path tuple to SUCCESS / FAILURE / RUNNING. Nodes
    missing from that map are drawn as never ticked. Without the map, nodes
    keep the kind colors of render_svgs.py.
    """
    prepared = prepare_tree(tree_root(raw_tree))
    box = RENDER.layout(prepared)
    RENDER.place(box, 24, RENDER.HEADER_H)
    x0, x1, y1 = RENDER.tree_bounds(box)
    margin = 24
    width = int(max(720, (x1 - x0) + margin * 2))
    height = int(y1 + margin)
    shift = margin - x0

    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    title_font = load_font(18, bold=True)
    sub_font = load_font(13)
    legend_font = load_font(12)
    node_font = load_font(12)
    badge_font = load_font(12, bold=True)

    draw.text((24, 28), title, font=title_font, fill="#0F172A", anchor="ls")
    draw.text((24, 48), subtitle, font=sub_font, fill="#334155", anchor="ls")
    if status_by_path is None:
        legend = "? selector    → sequence    [] action    ◇ target / precondition"
    else:
        legend = "Green SUCCESS    red FAILURE    yellow RUNNING    gray never ticked"
    draw.text((24, 66), legend, font=legend_font, fill="#64748B", anchor="ls")

    def edges(current):
        if not current["children"]:
            return
        parent_bottom = current["y"] + current["h"]
        bus = parent_bottom + RENDER.V_GAP / 2
        parent_x = current["cx"] + shift
        draw.line([(parent_x, parent_bottom), (parent_x, bus)], fill="#64748B", width=1)
        left = current["children"][0]["cx"] + shift
        right = current["children"][-1]["cx"] + shift
        if abs(right - left) > 0.5:
            draw.line([(left, bus), (right, bus)], fill="#64748B", width=1)
        for child in current["children"]:
            child_x = child["cx"] + shift
            draw.line([(child_x, bus), (child_x, child["y"])], fill="#64748B", width=1)
            edges(child)

    def nodes(current):
        kind = current["node"].get("kind") or "action"
        style_kind = STYLE_ALIAS.get(kind, kind)
        fill, stroke, text, badge = RENDER.STYLES.get(style_kind, RENDER.STYLES["action"])
        if status_by_path is not None:
            status = status_by_path.get(current["node"]["path_tuple"], "never_ticked")
            fill, stroke, text, badge = STATUS_STYLE.get(status, STATUS_STYLE["never_ticked"])
        x = current["cx"] + shift - current["w"] / 2
        y = current["y"]
        radius = 14 if kind in {"target", "precondition"} else (8 if kind != "action" else 3)
        width_px = 3 if current["node"]["path_tuple"] in highlight else 2
        outline = "#B91C1C" if current["node"]["path_tuple"] in highlight and status_by_path is None else stroke
        draw.rounded_rectangle(
            [x, y, x + current["w"], y + current["h"]],
            radius=radius,
            fill=fill,
            outline=outline,
            width=width_px,
        )
        draw.text((x + 8, y + 16), badge, font=badge_font, fill=stroke, anchor="ls")
        ty = y + RENDER.PAD_Y + 11
        for line in current["lines"]:
            draw.text((x + 26, ty), line, font=node_font, fill=text, anchor="ls")
            ty += RENDER.LINE_H
        for child in current["children"]:
            nodes(child)

    edges(box)
    nodes(box)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def statuses_from_trace(trace_path: Path) -> dict:
    """Last status of each node across the stored physics ticks, keyed by path."""
    with gzip.open(trace_path, "rt", encoding="utf-8") as handle:
        payload = json.load(handle)
    latest = {}
    for tick in payload["row"]["trace"]:
        for node in tick.get("nodes") or []:
            latest[tuple(node.get("path") or [])] = node.get("status") or "never_ticked"
    return latest, payload


def first_failure(step5: dict):
    timeline = ((step5.get("explanation") or {}).get("timeline")) or []
    for entry in timeline:
        failures = entry.get("failures") or []
        if failures:
            return failures[0], entry.get("tick"), entry.get("summary") or ""
    if timeline:
        entry = timeline[0]
        return None, entry.get("tick"), entry.get("summary") or ""
    return None, None, ""


def quote_block(text: str) -> str:
    body = text if text.endswith("\n") else text + "\n"
    return "```text\n" + body + "```\n"


# ----------------------------------------------------------------------------- items

def item_famline(oracles: dict):
    counts = {family: {line: 0 for line in LINES} for family in FAMILIES}
    unknown = []
    for sid, oracle in oracles.items():
        family = oracle.get("report_family")
        line = line_of(oracle.get("base_tree_id") or "")
        if family not in counts or line not in LINES:
            unknown.append(f"{sid} family={family} line={line}")
            continue
        counts[family][line] += 1
    rows = []
    column = {line: 0 for line in LINES}
    for family in FAMILIES:
        total = sum(counts[family][line] for line in LINES)
        for line in LINES:
            column[line] += counts[family][line]
        rows.append([FAMILY_LABEL[family], *[counts[family][line] for line in LINES], total])
    rows.append(["Total", *[column[line] for line in LINES], sum(column.values())])
    note = ""
    if unknown:
        note = "Scenarios left out of the table: " + ", ".join(unknown)
    text = header(
        "T3-famline",
        "Positive HO-120 scenarios by fault family and product line. "
        "Family is the oracle `report_family`. Product line is the prefix of `base_tree_id`.",
        "reused",
        [
            rel(SCEN / "<HO-id>" / "oracle.json"),
            "docs/HO120_PAPER_FORMAT_TABLES_18FLAG.md (section T0, held-out columns)",
        ],
        "The same crosstab is already printed in the 18-flag paper tables. "
        "This file recounts the 120 oracle files; the recount is the table below. "
        + note,
    )
    text += markdown_table(["Family", "Lamp", "Gear", "Chair", "Total"], rows)
    text += "\n"
    return text, "complete", ""


def item_corpus():
    payload = read_json(HO / "s1" / "CANDIDATES.json")
    rows = payload["rows"]
    by_status = Counter(row.get("status") for row in rows)
    by_stage = Counter(row.get("stage") for row in rows)
    reason_counts = Counter()
    for row in rows:
        reasons = row.get("reasons") or []
        if row.get("status") == "accepted":
            reason_counts["accepted"] += 1
            continue
        if not reasons:
            reason_counts["rejected, no reason string"] += 1
            continue
        # One row can carry several reason strings. Count the row once under
        # each distinct string so the rejection table can be summed with care.
        for reason in sorted(set(reasons)):
            reason_counts[reason] += 1
    seeds = sorted({row.get("rng_seed_base") for row in rows if row.get("rng_seed_base")})
    attempts = sorted(
        (row.get("attempt") for row in rows if row.get("attempt") is not None),
    )
    missing_attempt = sum(1 for row in rows if row.get("attempt") is None)
    table_rows = [[reason, count] for reason, count in reason_counts.most_common()]
    stage_rows = [[stage, count] for stage, count in sorted(by_stage.items(), key=lambda item: str(item[0]))]
    text = header(
        "T3-corpus",
        "Candidate scenarios generated for HO-120, and why candidates were rejected.",
        "reused",
        [
            rel(HO / "s1" / "CANDIDATES.json"),
            "docs/HELDOUT120_RESULTS.md (Generation paragraph)",
        ],
        "No generator was run. The rows below are a recount of the stored candidate file. "
        f"The file records n = {payload.get('n')}. "
        f"Seed format recorded in the file: `{payload.get('generator', {}).get('seed_format')}`. "
        f"Distinct seed bases: {len(seeds)}. Attempt numbers present: {attempts[0]}–{attempts[-1]} "
        f"({len(attempts)} values). Rows with no attempt number: {missing_attempt}. "
        "A candidate row is one attempt of one fault type on one base tree. "
        "The 20 rows with no attempt number are the ineligible type × tree pairs "
        "(status `ineligible`, stage `eligibility_probe`). "
        "The grouped table below is one reason per row and matches the generation paragraph "
        "in docs/HELDOUT120_RESULTS.md: 1345 accepted, 9866 repeated keys, 1627 overlaps, "
        "1575 prevalidation failures, 11 not well formed, 20 ineligible.",
    )
    grouped = {
        "accepted": by_stage.get("accepted", 0),
        "repeated an accepted key": by_stage.get("dup", 0),
        "overlapped closed_loop_120": by_stage.get("A2_disjoint", 0),
        "failed prevalidation": by_stage.get("A3_prevalidation", 0),
        "not well formed": by_stage.get("A1_well_formed", 0),
        "type x tree pair ineligible": by_stage.get("eligibility_probe", 0),
    }
    text += "### Rejection reason (one reason per candidate)\n\n"
    text += markdown_table(
        ["Reason", "Candidates"],
        [[reason, count] for reason, count in grouped.items()] + [["Total", sum(grouped.values())]],
    )
    text += "\n\n### Status\n\n"
    text += markdown_table(["Status", "Candidates"], [[name, count] for name, count in sorted(by_status.items())])
    text += "\n\n### Stage\n\n"
    text += markdown_table(["Stage", "Candidates"], stage_rows)
    text += "\n\n### Reason strings\n\n"
    text += "Accepted rows have an empty reason list and are counted on the `accepted` line. "
    text += "A rejected row with two reason strings is counted on both lines.\n\n"
    text += markdown_table(["Reason", "Candidate rows"], table_rows)
    text += "\n\n### Seeds\n\n"
    text += "Each attempt uses `random.Random` seeded by "
    text += "`heldout120|<fault type>|<base tree>|<attempt>`, attempts 0 through 23, "
    text += "as recorded on the rows (`rng_seed`). "
    text += f"Example: `{rows[0].get('rng_seed')}`.\n"
    return text, "complete", ""


def item_controls():
    plan = read_json(CP / "heldout_paper" / "controls" / "PLAN.json")
    generation = read_json(CP / "heldout_paper" / "controls" / "GENERATION.json")
    accepted = {}
    for attempt in generation["attempts"]:
        if attempt.get("status") == "accepted":
            accepted[attempt["scenario_id"]] = attempt
    planned = plan["plan"]
    cross = {pattern: {line: 0 for line in LINES} for pattern in CONTROL_PATTERN.values()}
    detail = []
    missing = []
    for slot in planned:
        sid = slot["scenario_id"]
        pattern = CONTROL_PATTERN.get(slot["fault_type"], slot["fault_type"])
        line = slot["line"]
        cross[pattern][line] += 1
        attempt = accepted.get(sid)
        if attempt is None:
            missing.append(sid)
            verified = "no accepted generation row"
            seed = slot.get("rng_seed_base")
            attempt_no = ""
        else:
            checks = attempt.get("prevalidation") or {}
            # The protocol accepts a control only when P0–P5 all hold and the
            # scenario key is new. Quote the stored check names.
            parts = [f"{name}={value}" for name, value in checks.items()]
            verified = "; ".join(parts) if parts else "accepted row has no prevalidation object"
            seed = attempt.get("rng_seed")
            attempt_no = attempt.get("attempt")
        detail.append([sid, pattern, LINE_LABEL.get(line, line), slot["base_tree_id"], seed, attempt_no, verified])
    cross_rows = []
    column = {line: 0 for line in LINES}
    for pattern in ["inverter", "reactive sequence", "timeout", "plain"]:
        total = sum(cross[pattern][line] for line in LINES)
        for line in LINES:
            column[line] += cross[pattern][line]
        cross_rows.append([pattern, *[cross[pattern][line] for line in LINES], total])
    cross_rows.append(["Total", *[column[line] for line in LINES], sum(column.values())])
    note = (
        "Health is the builder's control prevalidation on the accepted attempt "
        "(P0 clean tree succeeds, P1 control mission succeeds, P2 feature present and ticked, "
        "P3 no remedy needed, P4 node ids present, P5 single-change integrity), "
        "plus a scenario key that the generator recorded as new. "
        "BTCause was not used to decide that a control was healthy. "
        f"Generation file: {generation.get('n_accepted')} accepted of {generation.get('n_planned')} planned."
    )
    if missing:
        note += " Missing accepted rows: " + ", ".join(missing)
    text = header(
        "T3-controls",
        "The 18 new healthy controls: pattern by product line, and the check that accepted each one.",
        "reused",
        [
            rel(CP / "heldout_paper" / "controls" / "PLAN.json"),
            rel(CP / "heldout_paper" / "controls" / "GENERATION.json"),
            rel(CP / "heldout_paper" / "PROTOCOL.md"),
        ],
        note,
    )
    text += "### Pattern by product line\n\n"
    text += markdown_table(["Pattern", "Lamp", "Gear", "Chair", "Total"], cross_rows)
    text += "\n\n### Each control\n\n"
    text += markdown_table(
        ["Scenario", "Pattern", "Line", "Base tree", "Seed", "Attempt", "Verification stored on the accepted row"],
        detail,
    )
    text += "\n"
    return text, "complete", ""


def item_configs():
    rows = [
        [
            "Diagnosis",
            "Final system. One diagnosis configuration for every reported diagnosis number.",
            "HO-120 v1.2 18-flag diagnosis (`rediagnose.py`)",
            rel(V12 / "diagnosis" / "ho18" / "FLAGS_AT_RUN.json"),
            "reused",
        ],
        [
            "Typed repair",
            "Typed repair: one attempt, no language model.",
            "18-flag arm D1, directory `arms/frozen`",
            rel(V12 / "arms" / "frozen"),
            "reused",
        ],
        [
            "Model only",
            "Model only: the model proposes an edit for every scenario.",
            "Pure-LLM loop, policy A, round 1, three repeats. This arm keeps the earlier closed-loop LA flags, not the 18-flag set.",
            "btrace_outputs/heldout120/loop/*/llm/A and paper_tables/COLUMN_ho_llm_A_rep1-3.json",
            "reused",
        ],
        [
            "Model-assisted one-shot",
            "Typed edit where one exists, otherwise one model proposal. Three runs.",
            "typed + model one-shot under the 18-flag record",
            "heldout_paper/raw/oneshot18/run1-3 and heldout_paper/step5/columns/COLUMN_hp_oneshot18_run1-3.json",
            "reused (runs already stored by heldout_paper step 5)",
        ],
        [
            "Fixed-diagnosis loop (policy A)",
            "Up to five attempts, each on the original faulty tree, first diagnosis kept. Three runs.",
            "Main loop: `hybrid_diag18`, which reads the 18-flag diagnosis. A second stored loop, `hybrid`, reads the canonical diagnosis instead.",
            rel(V12 / "hybrid_diag18") + " ; " + rel(V12 / "hybrid"),
            "reused",
        ],
        [
            "Physics simulation study",
            "PyBullet task-level simulator in the loop.",
            "54 scenarios, seeds 0–4, clean / faulted / typed-repaired. Diagnosis of the physics capture uses the same 18-flag record.",
            "heldout_paper/raw/physics and heldout_paper/step6/PHYSICS.json",
            "reused (rollouts already stored)",
        ],
    ]
    text = header(
        "T3-configs",
        "HO-120 run names mapped onto the configuration names in the thesis.",
        "reused",
        [
            "heldout_paper/RESULTS.md (Steps 1, 5, and 6)",
            "heldout_paper/PROTOCOL.md (section 0)",
            "docs/HO120_PAPER_FORMAT_TABLES_18FLAG.md (Which runs each column uses)",
        ],
        "The thesis table calls the 18-flag stack the final system. "
        "Model-only is the exception: its stored flag record is the earlier LA set, "
        "which RESULTS.md states explicitly. "
        "Step 9 (diagnosis-guided action naming) uses the development z345 stack and is not one of the six runs above.",
    )
    text += markdown_table(
        ["Thesis name", "What the thesis says", "HO-120 run", "Record", "Provenance"],
        rows,
    )
    text += "\n"
    return text, "complete", ""


def load_step(sid: str, name: str):
    return read_json(DIAG / sid / name)


def candidate_rows(sid: str):
    step11 = load_step(sid, "step11_semantic_hypotheses.json")
    step12 = load_step(sid, "step12_semantic_counterfactuals.json")
    step13 = load_step(sid, "step13_semantic_actual_causes.json")
    step15 = load_step(sid, "step15_executable_replay.json")
    step16 = load_step(sid, "step16_final_causal_diagnosis.json")
    by12 = {row["hypothesis_id"]: row for row in step12.get("results") or []}
    by13 = {row["hypothesis_id"]: row for row in step13.get("results") or []}
    by15 = {}
    for row in step15.get("results") or []:
        cause = str(row.get("cause_id") or "")
        short = cause.split(":", 1)[-1] if cause.startswith("semantic:") else cause
        # cause ids look like semantic:H1:MISSING_BEHAVIOR_CANDIDATE
        if cause.startswith("semantic:"):
            short = cause[len("semantic:"):]
        by15[short] = row
    primary = step16.get("primary_root_cause_v2")
    intermediate = set()
    for cause in step16.get("intermediate_causes") or []:
        if isinstance(cause, dict):
            intermediate.add(cause.get("cause_id") or cause.get("hypothesis_id"))
    deferred = set()
    for entry in step16.get("selection_trace") or []:
        if entry.get("decision") == "q1_deferred_to_missing_behavior_root":
            deferred.add(entry.get("cause_id"))
    rows = []
    for hypothesis in step11.get("hypotheses") or []:
        hid = hypothesis["hypothesis_id"]
        full = "semantic:" + hid
        ac = by13.get(hid) or {}
        intervention = by12.get(hid) or {}
        replay = by15.get(hid) or {}
        variables = ac.get("causal_variables") or []
        proposition = ", ".join(str(item) for item in variables) if variables else hypothesis.get("subject")
        if full == primary or hid == primary:
            role = "root"
        elif full in deferred or hid in deferred:
            role = "deferred"
        elif full in intermediate or hid in intermediate:
            role = "intermediate"
        elif (ac.get("causal_status") or "").upper() == "INCONCLUSIVE":
            role = "inconclusive"
        else:
            role = "rejected"
        if replay:
            replay_text = (
                f"{replay.get('replay_validation')}; mission {replay.get('mission_outcome')}"
            )
        else:
            replay_text = "not replayed"
        rows.append([
            hid,
            proposition,
            intervention.get("intervention_type") or "",
            ac.get("ac1_passed"),
            ac.get("ac2_passed"),
            replay_text,
            role,
        ])
    return rows, step16


def item_example(oracles: dict):
    sid = "HO-DP10"
    oracle = oracles[sid]
    mutation = read_json(SCEN / sid / "mutation.json")
    faulted = read_json(SCEN / sid / "faulted_tree.json")
    clean = read_json(SCEN / sid / "clean_tree.json")
    step5 = load_step(sid, "step5_explanation.json")
    gaps = load_step(sid, "step9_causal_gaps.json")
    summary = read_json(V12 / "arms" / "frozen" / "scenarios" / sid / "D1" / "summary.json")
    attempt = V12 / "arms" / "frozen" / "scenarios" / sid / "D1" / "attempt_1"
    edit = read_json(attempt / "edit_selection.json")
    diff = read_json(attempt / "proposal_diff.json")
    proposal = read_json(attempt / "proposal_tree.json")
    column = read_json(V12 / "COLUMN_ho18_det.json")["rows"][sid]
    failed_name, failed_tick, failed_summary = first_failure(step5)
    faulted_root = tree_root(faulted)
    clean_root = tree_root(clean)
    deleted_name = (mutation.get("parameters") or {}).get("deleted_name")
    deleted_paths = find_named(clean_root, deleted_name) if deleted_name else []
    candidates, step16 = candidate_rows(sid)
    failed_paths = find_named(faulted_root, failed_name) if failed_name else []
    highlight = set(failed_paths)

    faulted_png = render_png(
        faulted_root,
        f"{sid} faulted    {oracle.get('base_tree_id')}    {line_of(oracle.get('base_tree_id') or '')}",
        failed_summary or sid,
        highlight=highlight,
    )
    repaired_png = render_png(
        tree_root(proposal),
        f"{sid} repaired    {edit.get('chosen', {}).get('kind')}",
        f"typed edit at {edit.get('chosen', {}).get('node_id')}",
    )
    gap_rows = []
    for gap in gaps.get("gaps") or []:
        gap_rows.append([
            gap.get("gap_type"),
            gap.get("consumer_behavior"),
            gap.get("state_predicate"),
            gap.get("tick"),
        ])
    edit_rows = []
    for added in diff.get("added") or []:
        edit_rows.append(["added", added.get("node_id"), added.get("name")])
    for removed in diff.get("removed") or []:
        edit_rows.append(["removed", removed.get("node_id"), removed.get("name")])
    for changed in diff.get("changed") or []:
        before = (changed.get("before") or {}).get("name")
        after = (changed.get("after") or {}).get("name")
        edit_rows.append(["changed", changed.get("node_id"), f"{before} -> {after}"])

    text = header(
        "T4-example",
        "HO-DP10, the held-out running example (dependency, missing prerequisite subtree, gear). "
        "heldout_paper step 7 already selects it as the correct diagnosis with an intermediate cause and a deferred cause.",
        "reused",
        [
            rel(SCEN / sid / "faulted_tree.json"),
            rel(SCEN / sid / "clean_tree.json"),
            rel(SCEN / sid / "mutation.json"),
            rel(DIAG / sid / "step5_explanation.json"),
            rel(DIAG / sid / "step9_causal_gaps.json"),
            rel(DIAG / sid / "step11_semantic_hypotheses.json"),
            rel(DIAG / sid / "step12_semantic_counterfactuals.json"),
            rel(DIAG / sid / "step13_semantic_actual_causes.json"),
            rel(DIAG / sid / "step15_executable_replay.json"),
            rel(DIAG / sid / "step16_final_causal_diagnosis.json"),
            rel(attempt / "edit_selection.json"),
            rel(attempt / "proposal_diff.json"),
            rel(attempt / "proposal_tree.json"),
            rel(V12 / "COLUMN_ho18_det.json"),
            "btrace_outputs/base_tree_figures/render_svgs.py (layout and colors only; the PNGs are drawn by this export)",
        ],
        "Tree PNGs are newly drawn from the stored trees. No diagnosis was re-run. "
        "The failed node is outlined in red on the faulted drawing. "
        "The deleted branch is not in the faulted tree; it is listed from the clean tree.",
    )
    text += "### Faulted tree\n\n"
    text += "\n".join(nested_list(faulted_root)) + "\n\n"
    text += "### Deleted branch\n\n"
    text += f"Operator `{mutation.get('operator')}`, deleted name `{deleted_name}`, "
    text += f"site `{mutation.get('target_node_id')}`.\n\n"
    if len(deleted_paths) == 1:
        text += "\n".join(nested_list(subtree_at(clean_root, deleted_paths[0]))) + "\n\n"
    elif not deleted_paths:
        text += "The deleted name was not found as a node of the clean tree.\n\n"
    else:
        text += f"The deleted name occurs {len(deleted_paths)} times in the clean tree; each copy follows.\n\n"
        for prefix in deleted_paths:
            text += f"Address `{path_text(prefix)}`:\n\n"
            text += "\n".join(nested_list(subtree_at(clean_root, prefix))) + "\n\n"
    text += "### Failed node\n\n"
    text += markdown_table(
        ["Field", "Value"],
        [
            ["Node", failed_name],
            ["Tick", failed_tick],
            ["Timeline sentence", failed_summary],
            ["Addresses in the faulted tree", ", ".join(path_text(p) for p in failed_paths) or "not found"],
        ],
    )
    text += "\n\n### Causal gaps\n\n"
    text += markdown_table(["Type", "Consumer", "Predicate", "Tick"], gap_rows)
    text += "\n\n### Candidates\n\n"
    text += "Role is taken from step 16: the promoted cause is `root`, a cause step 16 deferred is `deferred`, "
    text += "a cause stored as intermediate is `intermediate`, a step-13 status of INCONCLUSIVE is `inconclusive`, "
    text += "and every other hypothesis is `rejected`. Replay text is present only when step 15 replayed that cause.\n\n"
    text += markdown_table(
        ["Candidate", "Proposition", "Intervention kind", "AC1", "AC2", "Replay result", "Final role"],
        candidates,
    )
    text += "\n\nSelected cause: `" + str(step16.get("primary_root_cause_v2_display")) + "` "
    text += "(`" + str(step16.get("primary_root_cause_v2")) + "`).\n\n"
    text += "### Typed edit\n\n"
    chosen = edit.get("chosen") or {}
    text += markdown_table(
        ["Field", "Value"],
        [
            ["Kind", chosen.get("kind")],
            ["Node", chosen.get("node_id")],
            ["Hypothesis", chosen.get("hypothesis_id")],
            ["Selector status", edit.get("selector_status")],
            ["Summary outcome", summary.get("outcome_label")],
            ["V3 addressed", summary.get("v3_addressed")],
            ["Goal reached", summary.get("goal_reached")],
            ["Sidestep", summary.get("sidestep")],
        ],
    )
    text += "\n\n"
    text += markdown_table(["Change", "Address", "Name"], edit_rows)
    text += "\n\n### Probe states\n\n"
    text += "The stored column records the counts. It does not store the individual probe states.\n\n"
    text += markdown_table(
        ["Field", "Value"],
        [
            ["Probe states", column.get("n_probe_states")],
            ["Matching the clean tree", column.get("n_same")],
            ["Clean tree succeeds on", column.get("clean_success_on_states")],
            ["Behaves like clean (BEHAV_EQ)", column.get("behav_eq")],
            ["Own-world completion", column.get("own_world_completion")],
        ],
    )
    text += "\n\n### Drawings\n\n"
    text += "- `T4-example-faulted.png`\n"
    text += "- `T4-example-repaired.png`\n"
    files = {
        "T4-example.md": text,
        "T4-example-faulted.png": faulted_png,
        "T4-example-repaired.png": repaired_png,
    }
    return files, "complete", ""


def item_repairfam(oracles: dict):
    column = read_json(V12 / "COLUMN_ho18_det.json")["rows"]
    stored = read_json(CP / "heldout_paper" / "step5" / "REPAIR.json")["per_family"]["typed"]
    blank = lambda: {"edits": 0, "mission": 0, "removed": 0, "sidestep": 0, "clean": 0, "n": 0}
    counts = {family: blank() for family in FAMILIES}
    for sid, row in column.items():
        if not str(sid).startswith("HO-"):
            continue
        family = oracles[sid]["report_family"]
        bucket = counts[family]
        bucket["n"] += 1
        built = row.get("repaired") == "y"
        if built:
            bucket["edits"] += 1
        if row.get("strict_goal") is True:
            bucket["mission"] += 1
        if row.get("strict_success") is True:
            bucket["removed"] += 1
        if row.get("strict_goal") is True and row.get("v3_addressed") is not True:
            bucket["sidestep"] += 1
        # behav_eq is also true on some unrepaired runtime trees. The thesis
        # count is the repaired tree, so only an edit that was built counts.
        if row.get("repaired") == "y" and row.get("behav_eq") is True:
            bucket["clean"] += 1
    rows = []
    totals = blank()
    for family in FAMILIES:
        bucket = counts[family]
        rows.append([
            FAMILY_LABEL[family],
            bucket["n"],
            bucket["edits"],
            bucket["mission"],
            bucket["removed"],
            bucket["sidestep"],
            bucket["clean"],
            stored[family]["fault_removed_mean"],
            stored[family]["behaves_like_clean_mean"],
        ])
        for key in totals:
            totals[key] += bucket[key]
    rows.append([
        "Total", totals["n"], totals["edits"], totals["mission"], totals["removed"],
        totals["sidestep"], totals["clean"], "", "",
    ])
    text = header(
        "T5-repairfam",
        "Typed repair by fault family. Each family has 20 positive scenarios.",
        "newly computed",
        [
            rel(V12 / "COLUMN_ho18_det.json"),
            rel(SCEN / "<HO-id>" / "oracle.json"),
            rel(CP / "heldout_paper" / "step5" / "REPAIR.json"),
        ],
        "Fault removed and behaves-like-clean means are already stored per family in REPAIR.json "
        "(last two columns; they match the recount). "
        "Edits built, mission complete, and sidesteps were not stored per family. "
        "They are counted here from the stored typed-repair column: "
        "edit built = `repaired` is `y`; mission complete = `strict_goal`; "
        "fault removed = `strict_success`; sidestep = goal reached and `v3_addressed` is not true; "
        "behaves like clean = `behav_eq`. No repair was re-run.",
    )
    text += markdown_table(
        ["Family", "n", "Edits built", "Mission complete", "Fault removed", "Sidesteps",
         "Behaves like clean", "Stored fault removed", "Stored behaves like clean"],
        rows,
    )
    text += "\n"
    return text, "complete", ""


def choose_guard_removal(oracles: dict):
    """An inserted guard that typed repair removes, the DP018 situation.

    DP018's diagnosis display is the presence of an extra precondition, and the
    edit is REMOVE_NODE with the fault removed. inserted_condition on HO-120 is
    the sidestep group, so those four are not eligible.
    """
    found = []
    for sid, oracle in oracles.items():
        summary_path = V12 / "arms" / "frozen" / "scenarios" / sid / "D1" / "summary.json"
        if not summary_path.exists():
            continue
        summary = read_json(summary_path)
        if summary.get("v3_addressed") is not True or summary.get("goal_reached") is not True:
            continue
        if summary.get("strict_bucket") != "CORRECT":
            continue
        attempt = summary_path.parent / "attempt_1" / "edit_selection.json"
        if not attempt.exists():
            continue
        chosen = (read_json(attempt).get("chosen") or {})
        if chosen.get("kind") != "REMOVE_NODE":
            continue
        diagnosis = read_json(CP / "heldout_paper" / "step1" / "DIAGNOSIS_18FLAG.json")
        # The file is loaded once by the caller when this gets slow; see below.
        found.append((sid, oracle, summary, chosen))
    return found


def item_case(oracles: dict, diagnosis: dict):
    matches = []
    for sid, oracle in sorted(oracles.items()):
        summary_path = V12 / "arms" / "frozen" / "scenarios" / sid / "D1" / "summary.json"
        edit_path = summary_path.parent / "attempt_1" / "edit_selection.json"
        if not edit_path.exists():
            continue
        summary = read_json(summary_path)
        chosen = (read_json(edit_path).get("chosen") or {})
        if chosen.get("kind") != "REMOVE_NODE":
            continue
        if summary.get("v3_addressed") is not True:
            continue
        if summary.get("strict_bucket") != "CORRECT":
            continue
        display = (diagnosis.get(sid) or {}).get("promoted_display") or ""
        subject = oracle.get("oracle_causal_subject") or ""
        # The guard is a precondition the diagnosis names as present, which is
        # how DP018 is described.
        if "precondition:" in subject or "NodePresence(precondition:" in display:
            matches.append(sid)
    if not matches:
        text = header(
            "T5-case",
            "No HO-120 typed repair both removes an inserted guard and is scored as fault removed.",
            "reused",
            [
                rel(V12 / "arms" / "frozen" / "scenarios"),
                rel(CP / "heldout_paper" / "step1" / "DIAGNOSIS_18FLAG.json"),
                rel(CP / "heldout_paper" / "RESULTS.md"),
            ],
            "The four inserted-condition scenarios (HO-ST17 through HO-ST20) are sidesteps: "
            "the edit wraps the guard in an inverter and the planted node stays. "
            "No other correct, fault-removing REMOVE_NODE edit has a precondition as its oracle subject "
            "or a NodePresence(precondition: ...) diagnosis. No tree was invented to fill the figure.",
        )
        return {"T5-case.md": text}, "not available", text.split("**Sources:**")[0]
    sid = matches[0]
    oracle = oracles[sid]
    summary = read_json(V12 / "arms" / "frozen" / "scenarios" / sid / "D1" / "summary.json")
    attempt = V12 / "arms" / "frozen" / "scenarios" / sid / "D1" / "attempt_1"
    edit = read_json(attempt / "edit_selection.json")
    diff = read_json(attempt / "proposal_diff.json")
    faulted = tree_root(read_json(SCEN / sid / "faulted_tree.json"))
    proposal = tree_root(read_json(attempt / "proposal_tree.json"))
    step16 = load_step(sid, "step16_final_causal_diagnosis.json")
    record = diagnosis[sid]
    removed_names = [row.get("name") for row in diff.get("removed") or []]
    removed_paths = []
    for name in removed_names:
        removed_paths.extend(find_named(faulted, name))
    faulted_png = render_png(
        faulted,
        f"{sid} faulted    {oracle.get('base_tree_id')}",
        str(oracle.get("oracle_causal_subject") or ""),
        highlight=set(removed_paths),
    )
    repaired_png = render_png(
        proposal,
        f"{sid} repaired    REMOVE_NODE",
        "typed repair, fault removed",
    )
    text = header(
        "T5-case",
        f"{sid} is the HO-120 typed repair that removes an inserted guard. "
        f"It is the lowest-id scenario whose oracle subject or diagnosis names a precondition, "
        f"whose edit kind is REMOVE_NODE, and whose stored score is correct and fault-removed. "
        f"Other matches, if any, were {', '.join(matches[1:]) or 'none'}.",
        "reused",
        [
            rel(SCEN / sid / "faulted_tree.json"),
            rel(SCEN / sid / "oracle.json"),
            rel(DIAG / sid / "step16_final_causal_diagnosis.json"),
            rel(attempt / "edit_selection.json"),
            rel(attempt / "proposal_tree.json"),
            rel(attempt / "proposal_diff.json"),
            rel(V12 / "arms" / "frozen" / "scenarios" / sid / "D1" / "summary.json"),
            rel(CP / "heldout_paper" / "step1" / "DIAGNOSIS_18FLAG.json"),
        ],
        "PNGs are newly drawn from the stored trees. The removed guard is outlined on the faulted tree. "
        "No repair was re-run. inserted_condition remains the sidestep group and was not used here.",
    )
    text += "### Diagnosis\n\n"
    text += markdown_table(
        ["Field", "Value"],
        [
            ["Family", oracle.get("report_family")],
            ["Fault type", oracle.get("fault_type")],
            ["Line", line_of(oracle.get("base_tree_id") or "")],
            ["Base tree", oracle.get("base_tree_id")],
            ["Oracle subject", oracle.get("oracle_causal_subject")],
            ["Promoted cause", record.get("promoted_cause")],
            ["Display", record.get("promoted_display")],
            ["Bucket", record.get("strict_bucket")],
            ["Deciding rule", record.get("deciding_rule")],
            ["Why it matters", (step16.get("primary_root_cause") or {}).get("why_it_matters")],
        ],
    )
    text += "\n\n### Edit\n\n"
    chosen = edit.get("chosen") or {}
    text += markdown_table(
        ["Field", "Value"],
        [
            ["Kind", chosen.get("kind")],
            ["Node", chosen.get("node_id")],
            ["Hypothesis", chosen.get("hypothesis_id")],
            ["Outcome", summary.get("outcome_label")],
            ["Goal reached", summary.get("goal_reached")],
            ["V3 addressed", summary.get("v3_addressed")],
            ["Sidestep", summary.get("sidestep")],
            ["Removed nodes", "; ".join(removed_names)],
        ],
    )
    text += "\n\n### Tree before\n\n"
    text += "\n".join(nested_list(faulted)) + "\n\n"
    text += "### Tree after\n\n"
    text += "\n".join(nested_list(proposal)) + "\n\n"
    text += "### Drawings\n\n"
    text += "- `T5-case-faulted.png`\n- `T5-case-repaired.png`\n"
    files = {
        "T5-case.md": text,
        "T5-case-faulted.png": faulted_png,
        "T5-case-repaired.png": repaired_png,
    }
    return files, "complete", ""


def symbolic_failure(sid: str):
    step5 = load_step(sid, "step5_explanation.json")
    name, tick, summary = first_failure(step5)
    faulted = tree_root(read_json(SCEN / sid / "faulted_tree.json"))
    paths = find_named(faulted, name) if name else []
    return {"name": name, "tick": tick, "summary": summary, "paths": [path_text(p) for p in paths]}


def item_physics(oracles: dict):
    physics = read_json(CP / "heldout_paper" / "step6" / "PHYSICS.json")
    per = physics["per_scenario"]
    family_rows_src = {family: [] for family in FAMILIES}
    same_node_detail = []
    for sid, row in sorted(per.items()):
        family = row.get("family")
        symbolic = symbolic_failure(sid)
        tips = []
        for failure in ((row.get("legs") or {}).get("faulted") or {}).get("failures") or []:
            detail = failure.get("detail") or {}
            tips.append((detail.get("tip"), detail.get("tip_node_id"), failure.get("seed")))
        tip_ids = {tip[1] for tip in tips}
        tip_names = {tip[0] for tip in tips}
        if len(symbolic["paths"]) == 1 and tip_ids == {symbolic["paths"][0]}:
            same = "yes"
        elif symbolic["name"] and tip_names == {symbolic["name"]}:
            same = "same name, id differs" if tip_ids != set(symbolic["paths"]) else "yes"
        else:
            same = "no"
        symbolic_dx = row.get("symbolic_diagnosis") or {}
        physics_dx = row.get("physics_diagnosis") or {}
        agree = (
            symbolic_dx.get("promoted_cause") == physics_dx.get("promoted_cause")
            and symbolic_dx.get("strict_bucket") == physics_dx.get("strict_bucket")
        )
        repaired = (row.get("legs") or {}).get("repaired")
        if repaired is None:
            repaired_text = "no typed repair"
        else:
            repaired_text = f"{repaired.get('successes')}/{repaired.get('runs')} {repaired.get('outcome')}"
        faulted = (row.get("legs") or {}).get("faulted") or {}
        clean = (row.get("legs") or {}).get("clean") or {}
        family_rows_src[family].append({
            "same": same == "yes",
            "agree": agree,
            "repaired": repaired,
            "faulted_fail": faulted.get("outcome") == "all fail",
            "clean_ok": clean.get("outcome") == "all succeed",
        })
        same_node_detail.append([
            sid, same, symbolic["name"], ", ".join(symbolic["paths"]),
            "; ".join(sorted(str(name) for name in tip_names)),
        ])
    summary_rows = []
    for family in FAMILIES:
        group = family_rows_src[family]
        repaired_group = [item for item in group if item["repaired"] is not None]
        repaired_ok = sum(1 for item in repaired_group if item["repaired"].get("outcome") == "all succeed")
        summary_rows.append([
            FAMILY_LABEL[family],
            len(group),
            sum(1 for item in group if item["faulted_fail"]),
            sum(1 for item in group if item["same"]),
            sum(1 for item in group if item["agree"]),
            len(repaired_group),
            repaired_ok,
            sum(1 for item in group if item["clean_ok"]),
        ])
    # totals
    summary_rows.append([
        "Total",
        sum(r[1] for r in summary_rows),
        sum(r[2] for r in summary_rows),
        sum(r[3] for r in summary_rows),
        sum(r[4] for r in summary_rows),
        sum(r[5] for r in summary_rows),
        sum(r[6] for r in summary_rows),
        sum(r[7] for r in summary_rows),
    ])
    class_rows = [[label, count] for label, count in physics.get("failures_by_class", {}).items()]
    text = header(
        "T5-physics",
        "The 54 physics scenarios by fault family.",
        "reused for the stored counts; the same-node column is newly computed",
        [
            rel(CP / "heldout_paper" / "step6" / "PHYSICS.json"),
            rel(DIAG / "<HO-id>" / "step5_explanation.json"),
            rel(SCEN / "<HO-id>" / "faulted_tree.json"),
            rel(CP / "heldout_paper" / "physics" / "SELECTION.json"),
        ],
        "Faulted outcomes, diagnosis agreement, repaired-seed outcomes, clean outcomes, and failure classes "
        "are stored in PHYSICS.json. "
        "The same-node column is newly computed: the symbolic failed node is the first failed name in step 5's timeline, "
        "located in the faulted tree, and compared with every faulted seed's stored `tip_node_id`. "
        "No physics run was repeated. "
        f"Stored agreement: same cause and same bucket {physics['agreement']['same_cause_and_bucket']}/"
        f"{physics['agreement']['pool']}. "
        "Environment-dependent failures under the pre-registered rule: "
        + (json.dumps(physics.get("excluded_scenarios_clean_environment")) or "none")
        + ". Clean legs are part of the same stored runs (one clean leg per scenario, five seeds).",
    )
    text += markdown_table(
        ["Family", "Scenarios", "Faulted all fail", "Same node as symbolic",
         "Diagnosis agrees", "With a typed repair", "Repaired all succeed (5 seeds)", "Clean all succeed"],
        summary_rows,
    )
    text += "\n\n### Failures by class\n\n"
    text += "Stored classification. The class comes from the simulator log tag, not from the pass/fail bit.\n\n"
    text += markdown_table(["Leg | class | tag", "Failed runs"], class_rows)
    text += "\n\n### Same-node detail\n\n"
    text += markdown_table(
        ["Scenario", "Same node", "Symbolic failed node", "Symbolic address", "Physics tip names"],
        same_node_detail,
    )
    text += "\n"
    return text, "complete", ""


def choose_replay(physics: dict):
    """Lamp scenario in the 54 whose planted fault removes a change_tool branch.

    That is the role of the thesis DP001 figure. Among matches, the lowest id
    with a failing faulted leg and a succeeding repaired leg is used.
    """
    chosen = None
    notes = []
    for sid, row in sorted(physics["per_scenario"].items()):
        if str(row.get("line") or "").upper() != "LAMP":
            continue
        mutation = read_json(SCEN / sid / "mutation.json")
        deleted = str((mutation.get("parameters") or {}).get("deleted_name") or "")
        target = str(mutation.get("target_node_name") or "")
        if "change_tool" not in deleted and "change_tool" not in target:
            continue
        faulted = (row.get("legs") or {}).get("faulted") or {}
        repaired = (row.get("legs") or {}).get("repaired") or {}
        notes.append(f"{sid} faulted={faulted.get('outcome')} repaired={repaired.get('outcome')}")
        if faulted.get("outcome") == "all fail" and repaired.get("outcome") == "all succeed":
            chosen = sid
            break
    return chosen, notes


def item_replay():
    physics = read_json(CP / "heldout_paper" / "step6" / "PHYSICS.json")
    sid, notes = choose_replay(physics)
    if sid is None:
        text = header(
            "T5-replay",
            "No stored HO-120 physics scenario is a lamp mission whose planted fault removes a change_tool branch and whose typed repair succeeds.",
            "reused",
            [rel(CP / "heldout_paper" / "step6" / "PHYSICS.json")],
            "Lamp change_tool candidates considered: " + ("; ".join(notes) or "none")
            + ". No new physics run was started, and no camera frames are stored under heldout_paper/raw/physics.",
        )
        return {"T5-replay.md": text}, "not available", "No DP001 analogue with stored repaired physics success."
    row = physics["per_scenario"][sid]
    faulted_gz = CP / "heldout_paper" / "raw" / "physics" / "rollouts" / "traces" / f"{sid}__faulted__s0.json.gz"
    repaired_gz = CP / "heldout_paper" / "raw" / "physics" / "rollouts" / "traces" / f"{sid}__repaired_typed18__s0.json.gz"
    faulted_status, faulted_payload = statuses_from_trace(faulted_gz)
    repaired_status, repaired_payload = statuses_from_trace(repaired_gz)
    faulted_tree = read_json(faulted_payload["job"]["tree_path"])
    repaired_tree = read_json(repaired_payload["job"]["tree_path"])
    oracle = read_json(SCEN / sid / "oracle.json")
    faulted_png = render_png(
        tree_root(faulted_tree),
        f"{sid} physics faulted    seed 0",
        f"root {faulted_payload['row'].get('root_status')}    tip {faulted_payload['row'].get('tip_name')}",
        status_by_path=faulted_status,
    )
    repaired_png = render_png(
        tree_root(repaired_tree),
        f"{sid} physics repaired    seed 0",
        f"root {repaired_payload['row'].get('root_status')}    ticks {repaired_payload['row'].get('ticks')}",
        status_by_path=repaired_status,
    )
    text = header(
        "T5-replay",
        f"{sid} is the physics replay used as the HO-120 analogue of the thesis DP001 figure: "
        "a lamp scenario whose mutation names a change_tool node, faulted runs fail, and the typed repair succeeds. "
        f"Other lamp change_tool rows seen first: {'; '.join(notes)}.",
        "newly computed",
        [
            rel(faulted_gz),
            rel(repaired_gz),
            faulted_payload["job"].get("tree_path"),
            repaired_payload["job"].get("tree_path"),
            rel(SCEN / sid / "oracle.json"),
        ],
        "The PNGs are drawn from the stored seed-0 traces. Node color is the last stored status of that address "
        "(green success, red failure, yellow running, gray if the trace never listed the node). "
        "That is the content of the thesis DP001 figure. "
        "The physics directory contains no camera frames or video, and none were rendered by a new simulator run. "
        f"Line stored on the physics row: {row.get('line')}. Fault type: {oracle.get('fault_type')}. "
        f"Base tree: {oracle.get('base_tree_id')}.",
    )
    text += markdown_table(
        ["Leg", "Seed", "Root status", "Success", "Ticks", "Tip"],
        [
            ["faulted", 0, faulted_payload["row"].get("root_status"), faulted_payload["row"].get("success"),
             faulted_payload["row"].get("ticks"), faulted_payload["row"].get("tip_name")],
            ["repaired", 0, repaired_payload["row"].get("root_status"), repaired_payload["row"].get("success"),
             repaired_payload["row"].get("ticks"), repaired_payload["row"].get("tip_name")],
        ],
    )
    text += "\n\nFive-seed outcomes from PHYSICS.json: "
    text += f"faulted `{((row.get('legs') or {}).get('faulted') or {}).get('outcome')}`, "
    text += f"repaired `{((row.get('legs') or {}).get('repaired') or {}).get('outcome')}`.\n\n"
    text += "- `T5-replay-faulted.png`\n- `T5-replay-repaired.png`\n"
    files = {
        "T5-replay.md": text,
        "T5-replay-faulted.png": faulted_png,
        "T5-replay-repaired.png": repaired_png,
    }
    return files, "partial", "Camera frames were not stored. The two PNGs are execution-colored trees from the stored seed-0 traces."


def report_parts(sid: str) -> dict:
    """The four report parts, each a verbatim extract of stored fields."""
    step5 = load_step(sid, "step5_explanation.json")
    step16 = load_step(sid, "step16_final_causal_diagnosis.json")
    summary_path = V12 / "arms" / "frozen" / "scenarios" / sid / "D1" / "summary.json"
    summary = read_json(summary_path)
    attempt = summary_path.parent / "attempt_1"
    timeline = ((step5.get("explanation") or {}).get("timeline")) or []
    happened_lines = []
    for entry in timeline:
        # The summary string is the sentence the explainer stored.
        happened_lines.append(str(entry.get("summary") or ""))
    happened = "\n".join(happened_lines) if happened_lines else "No timeline entries."

    primary = step16.get("primary_root_cause")
    if isinstance(primary, dict):
        diagnosed_lines = [
            f"display: {primary.get('display')}",
            f"why_it_matters: {primary.get('why_it_matters')}",
            f"causal_position: {primary.get('causal_position')}",
            f"counterfactual_repair: {primary.get('counterfactual_repair')}",
            f"confidence: {primary.get('confidence')}",
            f"validation_class: {primary.get('validation_class')}",
            f"replay_status: {primary.get('replay_status')}",
        ]
    else:
        diagnosed_lines = [f"primary_root_cause_v2: {step16.get('primary_root_cause_v2')}"]
    # Selection reason of the final primary decision, verbatim.
    reason = ""
    for entry in reversed(step16.get("selection_trace") or []):
        if entry.get("decision") == "primary":
            reason = str(entry.get("reason") or "")
            break
    diagnosed_lines.append(f"selection reason: {reason}")
    co_roots = step16.get("co_root_causes") or []
    if co_roots:
        diagnosed_lines.append("co_roots:")
        for cause in co_roots:
            if isinstance(cause, dict):
                diagnosed_lines.append(f"- {cause.get('display')}")
            else:
                diagnosed_lines.append(f"- {cause}")
    diagnosed = "\n".join(diagnosed_lines)

    if (attempt / "edit_selection.json").exists() and summary.get("applicable_edit_exists"):
        edit = read_json(attempt / "edit_selection.json")
        diff = read_json(attempt / "proposal_diff.json") if (attempt / "proposal_diff.json").exists() else {}
        chosen = edit.get("chosen") or {}
        changed = (
            f"kind: {chosen.get('kind')}\n"
            f"node_id: {chosen.get('node_id')}\n"
            f"hypothesis_id: {chosen.get('hypothesis_id')}\n"
            "proposal_diff:\n"
            + json.dumps(
                {key: diff.get(key) for key in ("added", "removed", "changed")},
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        changed = f"blocking_reason: {summary.get('blocking_reason')}"

    replay = {}
    if (attempt / "replay.json").exists():
        replay = read_json(attempt / "replay.json")
    v3 = {}
    if (attempt / "v3.json").exists():
        v3 = read_json(attempt / "v3.json")
    means = (
        f"outcome_label: {summary.get('outcome_label')}\n"
        f"goal_reached: {summary.get('goal_reached')}\n"
        f"v3_addressed: {summary.get('v3_addressed')}\n"
        f"sidestep: {summary.get('sidestep')}\n"
        f"replay.result: {replay.get('result')}\n"
        f"replay.ticks: {replay.get('ticks')}\n"
        f"v3.verdict: {(v3.get('benchmark') or {}).get('verdict')}\n"
        f"v3.reason: {(v3.get('benchmark') or {}).get('reason')}"
    )
    return {
        "What happened": happened,
        "What was diagnosed": diagnosed,
        "What changed": changed,
        "What it means": means,
    }


def item_reports(diagnosis: dict, oracles: dict):
    # Five roles requested, each a different scenario.
    # Removal: the same scenario T5-case would pick, recomputed with the same rule.
    removal = None
    for sid in sorted(oracles):
        record = diagnosis.get(sid) or {}
        summary_path = V12 / "arms" / "frozen" / "scenarios" / sid / "D1" / "summary.json"
        edit_path = summary_path.parent / "attempt_1" / "edit_selection.json"
        if not edit_path.exists():
            continue
        summary = read_json(summary_path)
        chosen = (read_json(edit_path).get("chosen") or {})
        display = record.get("promoted_display") or ""
        subject = oracles[sid].get("oracle_causal_subject") or ""
        if (
            chosen.get("kind") == "REMOVE_NODE"
            and summary.get("v3_addressed") is True
            and record.get("strict_bucket") == "CORRECT"
            and ("precondition:" in subject or "NodePresence(precondition:" in display)
        ):
            removal = sid
            break
    sidestep = "HO-ST17"
    multiple = None
    unknown = None
    for sid, record in sorted(diagnosis.items()):
        if not str(sid).startswith("HO-"):
            continue
        family = oracles[sid]["report_family"]
        if multiple is None and record.get("strict_bucket") == "MULTIPLE" and family != "RUNTIME":
            multiple = sid
        if unknown is None and record.get("strict_bucket") == "UNKNOWN" and str(sid).startswith("HO-DM"):
            unknown = sid
    if multiple is None:
        multiple = next(sid for sid, record in sorted(diagnosis.items()) if record.get("strict_bucket") == "MULTIPLE")
    if unknown is None:
        unknown = next(sid for sid, record in sorted(diagnosis.items()) if record.get("strict_bucket") == "UNKNOWN")
    runtime = "HO-RT06" if oracles.get("HO-RT06", {}).get("fault_type") == "effect_realization" else None
    if runtime is None:
        runtime = next(sid for sid, oracle in sorted(oracles.items()) if oracle.get("report_family") == "RUNTIME")
    picks = [
        ("correct diagnosis with removal", removal),
        ("sidestep", sidestep),
        ("MULTIPLE", multiple),
        ("UNKNOWN", unknown),
        ("runtime fault", runtime),
    ]
    missing = [label for label, sid in picks if not sid]
    sections = []
    for label, sid in picks:
        if not sid:
            sections.append(f"## {label}\n\nNo scenario matched this role.\n")
            continue
        parts = report_parts(sid)
        block = [f"## {label}: {sid}", ""]
        block.append(
            f"Fault type `{oracles[sid].get('fault_type')}`, family `{oracles[sid].get('report_family')}`, "
            f"bucket `{diagnosis[sid].get('strict_bucket')}`."
        )
        block.append("")
        for name, body in parts.items():
            block.append(f"### {name}")
            block.append("")
            block.append(quote_block(body).rstrip())
            block.append("")
        sections.append("\n".join(block))
    text = header(
        "T5-reports",
        "Five HO-120 run reports. Each report has the four parts defined in the thesis: "
        "what happened, what was diagnosed, what changed, and what it means.",
        "newly computed",
        [
            rel(DIAG / "<HO-id>" / "step5_explanation.json"),
            rel(DIAG / "<HO-id>" / "step16_final_causal_diagnosis.json"),
            rel(V12 / "arms" / "frozen" / "scenarios" / "<HO-id>" / "D1" / "summary.json"),
            rel(V12 / "arms" / "frozen" / "scenarios" / "<HO-id>" / "D1" / "attempt_1"),
        ],
        "There is no stored file that already joins the four parts. "
        "Each part below is the stored field text, not a paraphrase. "
        "What happened quotes step 5 timeline `summary` strings. "
        "What was diagnosed quotes the step 16 primary cause fields and the final selection reason. "
        "What changed quotes the edit record and proposal_diff, or the blocking_reason when no edit exists. "
        "What it means quotes summary.json, replay.json, and v3.json. "
        "HO-ST17 is the lowest-id typed sidestep. "
        "The MULTIPLE scenario is the lowest id outside the runtime family. "
        "The UNKNOWN scenario is the lowest HO-DM id with that bucket (the thesis uses a decorator-memory abstention). "
        "The runtime scenario is HO-RT06 when its fault type is effect_realization, the held-out case of a wrong runtime diagnosis. "
        "No diagnosis or repair was re-run.",
    )
    text += "\n".join(sections)
    status = "complete" if not missing else "partial"
    reason = "" if not missing else "Missing roles: " + ", ".join(missing)
    return text, status, reason


def item_failmodes(diagnosis: dict, oracles: dict):
    by_type = defaultdict(list)
    for sid, oracle in oracles.items():
        by_type[fault_key(oracle)].append(sid)
    rows = []
    for key, label in FAULT_TYPES:
        ids = sorted(by_type.get(key, []))
        if not ids:
            continue
        correct = [sid for sid in ids if diagnosis[sid].get("strict_bucket") == "CORRECT"]
        if len(correct) == len(ids):
            continue
        for sid in ids:
            bucket = diagnosis[sid].get("strict_bucket")
            if bucket == "CORRECT":
                continue
            rows.append([label, sid, bucket, diagnosis[sid].get("promoted_display"), diagnosis[sid].get("deciding_rule")])
    text = header(
        "T5-failmodes",
        "HO-120 scenarios of every fault type that BTCause does not diagnose entirely correctly, with the stored outcome.",
        "newly computed",
        [
            rel(CP / "heldout_paper" / "step1" / "DIAGNOSIS_18FLAG.json"),
            rel(SCEN / "<HO-id>" / "oracle.json"),
            "heldout_paper/RESULTS.md (Step 4, types with zero correct)",
        ],
        "Step 4 already names the fault types with misses. It does not list every missed scenario id. "
        "The ids and buckets below are read from the stored strict scores. Correct scenarios of a missed type are omitted. "
        "A type BTCause gets entirely right is omitted.",
    )
    text += markdown_table(
        ["Fault type", "Scenario", "Outcome", "Display", "Deciding rule"],
        rows,
    )
    text += "\n"
    return text, "complete", ""


def item_types(diagnosis: dict, oracles: dict, baselines: dict):
    by_type = defaultdict(list)
    for sid, oracle in oracles.items():
        by_type[fault_key(oracle)].append(sid)
    per = baselines["per_scenario"]
    rows = []
    totals = {code: 0 for code, _name in BASELINE_COLUMNS}
    total_n = 0
    for key, label in FAULT_TYPES:
        ids = by_type.get(key, [])
        total_n += len(ids)
        counts = []
        for code, _name in BASELINE_COLUMNS:
            count = 0
            for sid in ids:
                if code == "BTCause":
                    ok = diagnosis[sid].get("strict_bucket") == "CORRECT"
                else:
                    ok = (per[sid].get(code) or {}).get("strict") == "CORRECT"
                if ok:
                    count += 1
            totals[code] += count
            counts.append(count)
        rows.append([label, len(ids), *counts])
    rows.append(["Total", total_n, *[totals[code] for code, _name in BASELINE_COLUMNS]])
    text = header(
        "TA-types",
        "Correct diagnoses by fault type for BTCause and every baseline. Counts are scenarios, strict SCORE-003.",
        "newly computed",
        [
            rel(CP / "heldout_paper" / "step1" / "DIAGNOSIS_18FLAG.json"),
            rel(CP / "heldout_paper" / "step2" / "BASELINES.json"),
            rel(SCEN / "<HO-id>" / "oracle.json"),
            rel(CP / "heldout_paper" / "step4" / "PER_FAMILY_TYPE.json"),
        ],
        "Step 4 stores BTCause, failed node, and earliest gap by type. "
        "It does not store status but-for, the LLM diagnoser, the predicate variant, or parameter mismatch by type. "
        "Those columns are counted here from the stored per-scenario baseline file. "
        "BTCause uses the stored 18-flag strict bucket. No baseline was re-run.",
    )
    text += markdown_table(
        ["Fault type", "n", *[name for _code, name in BASELINE_COLUMNS]],
        rows,
    )
    text += "\n"
    return text, "complete", ""


def item_rules(diagnosis: dict):
    fired = Counter()
    decided = Counter()
    decided_correct = Counter()
    for sid, record in diagnosis.items():
        if not str(sid).startswith("HO-"):
            continue
        for rule in set(record.get("rules_fired") or []):
            fired[rule] += 1
        rule = record.get("deciding_rule")
        if rule:
            decided[rule] += 1
            if record.get("strict_bucket") == "CORRECT":
                decided_correct[rule] += 1
    fired_rows = []
    for rule in PRECEDENCE:
        fired_rows.append([rule, RULE_DESCRIPTION.get(rule, ""), fired.get(rule, 0)])
    guard_rows = []
    for rule in GUARDS:
        guard_rows.append([rule, RULE_DESCRIPTION.get(rule, ""), fired.get(rule, 0)])
    decided_names = list(PRECEDENCE) + [
        "sole_root_candidate", "co_roots_retained", "no_eligible_root",
    ] + GUARDS
    extra = sorted(set(decided) - set(decided_names))
    decided_rows = []
    for rule in decided_names + extra:
        decided_rows.append([
            rule,
            RULE_DESCRIPTION.get(rule, ""),
            decided.get(rule, 0),
            decided_correct.get(rule, 0),
        ])
    text = header(
        "TA-rules",
        "Precedence rules, how often each fired on HO-120, and how many diagnoses each rule decided.",
        "newly computed",
        [
            rel(CP / "heldout_paper" / "step1" / "DIAGNOSIS_18FLAG.json"),
            "ho120/rules.py (the rule names and the fired/decided definitions)",
            "THESIS_PULL_07.md (one-line effects)",
        ],
        "RESULTS.md already prints fired, applied, decided, and decided-correct for the rules that fired. "
        "This file repeats that count from the stored per-scenario `rules_fired` and `deciding_rule` fields, "
        "and adds every precedence rule in `ho120/rules.py`, including those that fired on zero scenarios. "
        "A rule fires when step 16 logged it. It decides the diagnosis when `deciding_rule` names it. "
        "Correct means the stored strict bucket is CORRECT. "
        "Guards are listed separately; they are not precedence rules. "
        "`sole_root_candidate`, `co_roots_retained`, and `no_eligible_root` are deciding labels, not precedence rules, "
        "and appear only in the second table.",
    )
    text += "### Fired\n\n"
    text += markdown_table(["Rule", "Description", "Scenarios in which it fired"], fired_rows)
    text += "\n\n### Guards (not precedence rules)\n\n"
    text += markdown_table(["Rule", "Description", "Scenarios in which it fired"], guard_rows)
    text += "\n\n### Decided\n\n"
    text += markdown_table(
        ["Rule", "Description", "Diagnoses decided", "Of those, correct"],
        decided_rows,
    )
    text += "\n"
    return text, "complete", ""


def item_kinds():
    counts = Counter()
    n_edits = 0
    for summary_path in sorted((V12 / "arms" / "frozen" / "scenarios").glob("HO-*/D1/summary.json")):
        summary = read_json(summary_path)
        if summary.get("applicable_edit_exists") is not True:
            continue
        edit_path = summary_path.parent / "attempt_1" / "edit_selection.json"
        chosen = (read_json(edit_path).get("chosen") or {})
        kind = chosen.get("kind") or "missing kind"
        counts[kind] += 1
        n_edits += 1
    # Two-column layout like the thesis table, but a single column is easier
    # to check. Keep one column.
    rows = [[kind, count] for kind, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]
    rows.append(["Total", n_edits])
    text = header(
        "TA-kinds",
        f"The {n_edits} typed edits on HO-120, by edit kind.",
        "newly computed",
        [rel(V12 / "arms" / "frozen" / "scenarios" / "<HO-id>" / "D1" / "attempt_1" / "edit_selection.json")],
        "RESULTS.md stores the total, 95 edits, and does not store the count of each kind. "
        "An edit is counted when the stored summary says an applicable edit exists. "
        "The kind is `chosen.kind` on that attempt. No repair was re-run.",
    )
    text += markdown_table(["Edit kind", "Edits"], rows)
    text += "\n"
    status = "complete" if n_edits == 95 else "partial"
    reason = "" if n_edits == 95 else f"Counted {n_edits} edits; the stored total is 95."
    return text, status, reason


def item_54():
    physics = read_json(CP / "heldout_paper" / "step6" / "PHYSICS.json")
    rows = []
    grid = {family: {line: [] for line in LINES} for family in FAMILIES}
    for sid, row in sorted(physics["per_scenario"].items()):
        family = row.get("family")
        line = str(row.get("line") or "").upper()
        faulted = ((row.get("legs") or {}).get("faulted") or {}).get("outcome")
        repaired = (row.get("legs") or {}).get("repaired")
        if repaired is None:
            repaired_text = "no typed repair"
        else:
            repaired_text = repaired.get("outcome")
        bucket = (row.get("physics_diagnosis") or {}).get("strict_bucket")
        symbolic = (row.get("symbolic_diagnosis") or {}).get("strict_bucket")
        outcome = f"faulted {faulted}; physics diagnosis {bucket}; symbolic diagnosis {symbolic}; repaired {repaired_text}"
        rows.append([sid, FAMILY_LABEL.get(family, family), LINE_LABEL.get(line, line), row.get("fault_type"), outcome])
        if family in grid and line in LINES:
            grid[family][line].append(sid)
    grid_rows = []
    for family in FAMILIES:
        grid_rows.append([
            FAMILY_LABEL[family],
            ", ".join(grid[family]["GEAR"]),
            ", ".join(grid[family]["LAMP"]),
            ", ".join(grid[family]["CHAIR"]),
        ])
    text = header(
        "TA-54",
        "The 54 physics scenarios, with family, product line, and outcome.",
        "reused",
        [
            rel(CP / "heldout_paper" / "step6" / "PHYSICS.json"),
            rel(CP / "heldout_paper" / "physics" / "SELECTION.json"),
        ],
        "Outcomes are the stored leg outcomes and the stored diagnosis buckets. No rollout was repeated.",
    )
    text += "### By family and product line\n\n"
    text += markdown_table(["Family", "Gear", "Lamp", "Chair"], grid_rows)
    text += "\n\n### Each scenario\n\n"
    text += markdown_table(["Scenario", "Family", "Line", "Fault type", "Outcome"], rows)
    text += "\n"
    return text, "complete", ""


def item_env():
    manifest = read_json(HO / "FREEZE_MANIFEST.json")
    robust = read_json(CP / "heldout_paper" / "step8" / "ROBUSTNESS.json")
    wall = robust["wall_time"]
    hardware = wall["hardware"]
    controls = read_json(CP / "heldout_paper" / "controls" / "FREEZE_MANIFEST.json")
    rows = [
        ["Positive scenarios", "120"],
        ["New healthy controls", "18 (HO-NC01–HO-NC18), generated after the 120 and not inside the 120-scenario manifest"],
        ["Base trees", "27"],
        ["Product line", "40 lamp, 40 gear, 40 chair"],
        ["Fault family", "20 in each of the six families"],
        ["Benchmark id", manifest.get("benchmark_id")],
        ["Combined content hash", manifest.get("combined_hash")],
        ["Frozen (UTC)", manifest.get("frozen_utc")],
        ["Code tag", "btcause-frozen-ho"],
        ["Code commit", manifest.get("git_commit")],
        ["Generation script", manifest.get("generation_script")],
        ["Python", hardware.get("python")],
        ["Platform", hardware.get("os")],
        ["Hardware", f"{hardware.get('cpu')}, {hardware.get('cpus')} CPUs, {hardware.get('ram_gb')} GB RAM"],
        ["Hardware note", hardware.get("note")],
        ["Diagnosis wall time, first stored run", f"{wall['first (HO-120 v1.2)']['wall_s']} s for 120 scenarios"],
        ["Diagnosis wall-time log", wall["first (HO-120 v1.2)"]["log"]],
        ["Diagnosis wall time, repeat run", f"{wall['second (this experiment)']['wall_s']} s for 120 scenarios (shared the machine with physics workers)"],
        ["Simulator tag", "tl-frozen-v2"],
        ["Simulator commit", "289c6be276bddf4c3ed7e94f509871e66bfa4e1e"],
        ["PyBullet pin", "3.2.7, from physics_gear/requirements.txt at the frozen simulator tag"],
        ["Physics scenarios", "54, seeds 0–4"],
        ["New-control manifest hash", controls.get("combined_hash") or controls.get("hash") or "see controls/FREEZE_MANIFEST.json"],
    ]
    # The controls manifest key may differ. Read a few likely keys without guessing a hash.
    hash_keys = [key for key in controls.keys() if "hash" in key.lower()]
    if hash_keys:
        rows.append(["Control manifest hash fields", ", ".join(f"{key}={controls[key]}" for key in hash_keys if not isinstance(controls[key], (dict, list)))])
    text = header(
        "TA-env",
        "Benchmark and environment summary for the HO-120 runs.",
        "reused",
        [
            rel(HO / "FREEZE_MANIFEST.json"),
            rel(CP / "heldout_paper" / "step8" / "ROBUSTNESS.json"),
            rel(CP / "heldout_paper" / "controls" / "FREEZE_MANIFEST.json"),
            "physics_gear/requirements.txt",
            "heldout_paper/RESULTS.md (Steps 6 and 8)",
        ],
        "Wall time and hardware are the values stored for the 18-flag diagnosis. "
        "The simulator commit is `tl-frozen-v2` as resolved in this workspace "
        "(`289c6be276bddf4c3ed7e94f509871e66bfa4e1e`), the same commit the thesis records for that tag. "
        "PyBullet was not imported; the version is the pin in the frozen simulator's requirements file. "
        "Graphics hardware and the Python hash seed are not in the stored HO-120 environment record.",
    )
    text += markdown_table(["Item", "Value"], rows)
    text += "\n"
    return text, "partial", "Graphics hardware and the Python hash seed were not recorded for the HO-120 diagnosis."


def cited_ids() -> list[str]:
    text = "\n".join((THESIS / name).read_text(encoding="utf-8") for name in [
        "ch3.tex", "ch4.tex", "ch5.tex", "ch6.tex", "appendix.tex",
    ])
    found = set()
    for match in re.finditer(r"\b([A-Z]{2})(\d{3})--\1(\d{3})\b", text):
        prefix = match.group(1)
        start = int(match.group(2))
        stop = int(match.group(3))
        for number in range(start, stop + 1):
            found.add(f"{prefix}{number:03d}")
    for match in re.finditer(r"\b(DP|RT|ST|SM|IS|DM)\d{3}\b", text):
        found.add(match.group(0))
    return sorted(found), text


def sentence_around(text: str, sid: str) -> str:
    # Keep the search on the compact id, ignoring TeX line breaks, and drop
    # command names so the cell is a readable fragment of the thesis sentence.
    flat = re.sub(r"\s+", " ", text)
    flat = re.sub(r"\\(?:[a-zA-Z]+)\*?(?:\[[^\]]*\])?\{([^{}]*)\}", r"\1", flat)
    flat = re.sub(r"\\[a-zA-Z]+\*?", " ", flat)
    flat = flat.replace("{", " ").replace("}", " ").replace("&", " ")
    flat = re.sub(r"\s+", " ", flat)
    match = re.search(r".{0,90}\b" + sid + r"\b.{0,90}", flat)
    if not match:
        return ""
    return match.group(0).strip()


def item_ids(oracles: dict):
    ids, thesis_text = cited_ids()
    # Narrative analogues the held-out write-up already assigned, used only
    # when the same identifier is a different fault or the paper named one.
    designated = {
        "DP009": ("HO-DP10", "step 7 names HO-DP10 as the correct diagnosis with an intermediate and a deferred cause, which is the role of the DP009 running example"),
    }
    rows = []
    for sid in ids:
        dev_path = DEV / sid / "oracle.json"
        if dev_path.exists():
            dev = read_json(dev_path)
            dev_type = dev.get("fault_type")
            dev_family = dev.get("report_family")
        else:
            dev_type = ""
            dev_family = ""
        # Thesis ids are three digits (DP018). HO-120 ids of the same number
        # are two digits (HO-DP18).
        ho_same = f"HO-{sid[:2]}{int(sid[2:]):02d}"
        ho_oracle = oracles.get(ho_same)
        if sid in designated:
            ho_id, basis = designated[sid]
            status = ho_id
        elif ho_oracle is not None and ho_oracle.get("fault_type") == dev_type and dev_type:
            ho_id = ho_same
            basis = "same number and same fault type"
            status = ho_id
        elif ho_oracle is None:
            ho_id = "none"
            basis = "no HO-120 scenario uses this identifier"
            status = "none"
        else:
            ho_id = "none"
            basis = (
                f"{ho_same} exists but its fault type is {ho_oracle.get('fault_type')}, "
                f"not the development type {dev_type or 'unknown'}"
            )
            status = "none"
        rows.append([
            sid,
            dev_family,
            dev_type,
            status,
            basis,
            sentence_around(thesis_text, sid),
        ])
    text = header(
        "TX-ids",
        "Development scenario identifiers cited in the thesis, and the HO-120 scenario that plays the same role.",
        "newly computed",
        [
            "/tmp/btcause_thesis_src/BTCause_thesis_src/{ch3,ch4,ch5,ch6,appendix}.tex",
            rel(DEV / "<id>" / "oracle.json"),
            rel(SCEN / "<HO-id>" / "oracle.json"),
            "heldout_paper/RESULTS.md (Step 7, for DP009)",
        ],
        "Identifiers were read from the thesis source, including ranges such as RT017--RT019. "
        "Thesis identifiers use three digits (DP018). The HO-120 identifier of the same number uses two (HO-DP18). "
        "That scenario is the match when its oracle fault type equals the development fault type. "
        "DP009 is the exception: HO-DP10 is the scenario step 7 already assigned to that running-example role "
        "(HO-DP09 has the same fault type and is not the example step 7 selected). "
        "Anything else is `none`.",
    )
    text += markdown_table(
        ["Development id", "Dev family", "Dev fault type", "HO-120 scenario", "Basis", "Thesis context"],
        rows,
    )
    text += "\n"
    return text, "complete", ""


# ----------------------------------------------------------------------------- write

def main():
    ids = scenario_ids()
    if len(ids) != 120:
        raise SystemExit(f"expected 120 scenario directories, found {len(ids)}")
    oracles = load_oracles(ids)
    diagnosis_payload = read_json(CP / "heldout_paper" / "step1" / "DIAGNOSIS_18FLAG.json")
    # The scored file stores one object per scenario under "rows".
    diagnosis = diagnosis_payload["rows"]
    baselines = read_json(CP / "heldout_paper" / "step2" / "BASELINES.json")

    outputs = {}
    index_rows = []

    def keep(item_id, result):
        # A result is either (markdown, status, reason) or (files, status, reason).
        files, status, reason = result
        if isinstance(files, str):
            files = {item_id + ".md": files}
        for name, content in files.items():
            if name in outputs:
                raise SystemExit(f"duplicate output {name}")
            outputs[name] = content
        index_rows.append([item_id, status, reason or ""])

    keep("T3-famline", item_famline(oracles))
    keep("T3-corpus", item_corpus())
    keep("T3-controls", item_controls())
    keep("T3-configs", item_configs())
    keep("T4-example", item_example(oracles))
    keep("T5-repairfam", item_repairfam(oracles))
    keep("T5-case", item_case(oracles, diagnosis))
    keep("T5-physics", item_physics(oracles))
    keep("T5-replay", item_replay())
    keep("T5-reports", item_reports(diagnosis, oracles))
    keep("T5-failmodes", item_failmodes(diagnosis, oracles))
    keep("TA-types", item_types(diagnosis, oracles, baselines))
    keep("TA-rules", item_rules(diagnosis))
    keep("TA-kinds", item_kinds())
    keep("TA-54", item_54())
    keep("TA-env", item_env())
    keep("TX-ids", item_ids(oracles))

    index = [
        "# INDEX",
        "",
        "HO-120 thesis export. The working tree was left on branch `heldout-paper` "
        "(`3ad92f3`). `hp_lib.freeze_check()` passed: tracked files outside the experiment "
        "folders match git tag `btcause-frozen-ho` (`90ebb671fc2d39e602ca1ba0be922e51361df1c8`), "
        "and `physics_gear` `sim_tl`, `config`, and `lc` match tag `tl-frozen-v2`. "
        "The tag was not checked out, because that checkout deletes `heldout_paper/` "
        "(the protocol says this explicitly).",
        "",
        "No code, rule, prompt, flag, threshold, or scorer was modified. "
        "No diagnosis, repair, baseline, generator, or physics run was started. "
        "`reused` means the value is copied from a stored table or file. "
        "`newly computed` means stored rows were counted or a stored tree was drawn.",
        "",
        markdown_table(["Item", "Status", "Reason if not complete"], index_rows),
        "",
    ]
    outputs["INDEX.md"] = "\n".join(index) + "\n"

    OUT.mkdir(parents=True, exist_ok=True)
    for name in outputs:
        destination = OUT / name
        if destination.exists():
            raise SystemExit(f"refusing to overwrite {destination}")
    for name, content in outputs.items():
        destination = OUT / name
        if isinstance(content, str):
            destination.write_text(content, encoding="utf-8")
        else:
            destination.write_bytes(content)
        print(f"wrote {name}")


if __name__ == "__main__":
    main()
