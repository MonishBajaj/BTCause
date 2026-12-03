from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Dict, List


def _node_kind(node: Any) -> str:
    cls_name = node.__class__.__name__.lower()
    if "sequence" in cls_name:
        return "Sequence"
    if "selector" in cls_name:
        return "Selector"
    if "parallel" in cls_name:
        return "Parallel"
    if "decorator" in cls_name or "inverter" in cls_name or "repeater" in cls_name:
        return "Decorator"
    if "condition" in cls_name:
        return "Condition"
    if len(getattr(node, "children", []) or []) == 0:
        return "Action"
    return node.__class__.__name__


def _escape_dot_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def synthetic_bt_to_dot(root_node: Any, graph_name: str = "SyntheticBT") -> str:
    lines: List[str] = [
        f"digraph {graph_name} {{",
        "  rankdir=TB;",
        '  node [shape=box, style="rounded,filled", fillcolor="#eef5ff", color="#5b7db1", fontname="Arial"];',
        '  edge [color="#4a4a4a"];',
    ]

    visited: set[int] = set()

    def walk(node: Any) -> None:
        node_id = id(node)
        if node_id in visited:
            return
        visited.add(node_id)

        name = str(getattr(node, "name", "unknown"))
        label = f"{_escape_dot_label(name)}\\n({_node_kind(node)})"

        reads = list(getattr(node, "blackboard_reads", []) or [])
        writes = list(getattr(node, "blackboard_writes", []) or [])
        if reads:
            label += "\\nreads: " + _escape_dot_label(", ".join(map(str, reads)))
        if writes:
            label += "\\nwrites: " + _escape_dot_label(", ".join(map(str, writes)))

        lines.append(f'  n{node_id} [label="{label}"];')

        for child in list(getattr(node, "children", []) or []):
            lines.append(f"  n{node_id} -> n{id(child)};")
            walk(child)

    walk(root_node)
    lines.append("}")
    return "\n".join(lines)


def render_synthetic_bt_assets(root_node: Any, out_dir: Path, base_name: str) -> Dict[str, str]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    dot_path = out_dir / f"{base_name}.dot"
    svg_path = out_dir / f"{base_name}.svg"

    dot_text = synthetic_bt_to_dot(root_node, graph_name=base_name.replace("-", "_"))
    dot_path.write_text(dot_text, encoding="utf-8")

    try:
        subprocess.run(
            ["dot", "-Tsvg", str(dot_path), "-o", str(svg_path)],
            check=True,
            capture_output=True,
            text=True,
        )
    except Exception:
        # Keep DOT output even when Graphviz is unavailable.
        pass

    return {"dot": str(dot_path), "svg": str(svg_path)}
