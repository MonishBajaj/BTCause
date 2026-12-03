from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from .bt_structure_renderer import BTStructureRenderer


def _html(payload: Dict[str, Any], title: str) -> str:
    payload_json = json.dumps(payload, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>{title}</title>
  <style>
    body {{
      margin: 0;
      font-family: Arial, Helvetica, sans-serif;
      background: #0f172a;
      color: #e2e8f0;
    }}
    .wrap {{
      display: grid;
      grid-template-columns: 2.2fr 1fr;
      gap: 12px;
      padding: 12px;
    }}
    .panel {{
      background: #111827;
      border: 1px solid #243244;
      border-radius: 8px;
      padding: 12px;
    }}
    .controls {{
      display: flex;
      gap: 8px;
      align-items: center;
      margin-bottom: 10px;
      flex-wrap: wrap;
    }}
    .tree {{
      min-height: 540px;
      overflow: auto;
      border: 1px solid #263444;
      border-radius: 6px;
      padding: 0;
      background: #0b1220;
    }}
    .tree-svg {{
      display: block;
      width: 100%;
      min-height: 540px;
      background: #0b1220;
    }}
    .node-box {{
      rx: 6;
      ry: 6;
      fill: rgba(148,163,184,0.20);
      stroke: #64748b;
      stroke-width: 1.2;
    }}
    .node-text {{
      font-size: 12px;
      fill: #e2e8f0;
      dominant-baseline: middle;
    }}
    .node-meta {{
      opacity: 0.78;
      font-size: 11px;
      fill: #cbd5e1;
      dominant-baseline: middle;
    }}
    .s-SUCCESS .node-box {{ fill: rgba(34,197,94,0.25); stroke: #22c55e; }}
    .s-FAILURE .node-box {{ fill: rgba(239,68,68,0.25); stroke: #ef4444; }}
    .s-RUNNING .node-box {{ fill: rgba(59,130,246,0.25); stroke: #3b82f6; }}
    .s-UNKNOWN .node-box,
    .s-INVALID .node-box {{ fill: rgba(148,163,184,0.20); stroke: #64748b; }}
    .root-cause .node-box {{
      stroke: #f43f5e;
      stroke-width: 2.2;
      filter: drop-shadow(0 0 6px rgba(244,63,94,0.55));
    }}
    .causal-edge {{
      fill: none;
      stroke: #FF9800;
      stroke-width: 2;
      opacity: 0.95;
      marker-end: url(#edgeArrow);
    }}
    .toggle {{
      margin-bottom: 8px;
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 13px;
    }}
    .badge {{
      display: inline-block;
      padding: 2px 6px;
      border: 1px solid #334155;
      border-radius: 999px;
      font-size: 11px;
      margin-right: 6px;
    }}
    .log {{
      max-height: 260px;
      overflow: auto;
      border: 1px solid #263444;
      border-radius: 6px;
      padding: 8px;
      background: #0b1220;
      font-size: 12px;
      line-height: 1.35;
    }}
    button {{
      background: #1f2937;
      color: #e5e7eb;
      border: 1px solid #374151;
      border-radius: 6px;
      padding: 6px 10px;
      cursor: pointer;
    }}
    button:hover {{ background: #2a3647; }}
    input[type="range"] {{ width: 280px; }}
    .small {{ font-size: 12px; opacity: 0.8; }}
    .title {{
      margin: 0 0 8px;
      font-size: 18px;
      font-weight: 600;
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="panel">
      <h1 class="title">BTrace Tick Replay</h1>
      <div class="controls">
        <button id="btnPrev">Prev</button>
        <button id="btnPlay">Play</button>
        <button id="btnNext">Next</button>
        <label>Tick: <span id="tickLbl">0</span></label>
        <input id="tickSlider" type="range" min="0" value="0" step="1"/>
        <span class="small" id="totalLbl"></span>
      </div>
      <label class="toggle">
        <input id="visitedOnlyToggle" type="checkbox" />
        Show visited nodes only
      </label>
      <div class="tree" id="tree">
        <svg id="treeSvg" class="tree-svg" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <marker id="edgeArrow" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto" markerUnits="strokeWidth">
              <path d="M0,0 L10,4 L0,8 z" fill="#FF9800"></path>
            </marker>
          </defs>
          <g id="edgeLayer"></g>
          <g id="nodeLayer"></g>
        </svg>
      </div>
    </div>
    <div class="panel">
      <h2 class="title" style="font-size:16px;">Causal Overlay</h2>
      <div id="overlay"></div>
      <h2 class="title" style="font-size:16px;margin-top:14px;">Blackboard Updates</h2>
      <div class="log" id="bbLog"></div>
      <h2 class="title" style="font-size:16px;margin-top:14px;">Causal Chain</h2>
      <div class="log" id="chainLog"></div>
    </div>
  </div>
  <script>
    const payload = {payload_json};
    const frames = payload.frames || [];
    const treeStructure = payload.tree_structure || [];
    let idx = 0;
    let timer = null;

    const tickSlider = document.getElementById("tickSlider");
    const tickLbl = document.getElementById("tickLbl");
    const totalLbl = document.getElementById("totalLbl");
    const treeEl = document.getElementById("tree");
    const treeSvg = document.getElementById("treeSvg");
    const nodeLayer = document.getElementById("nodeLayer");
    const edgeLayer = document.getElementById("edgeLayer");
    const bbLog = document.getElementById("bbLog");
    const chainLog = document.getElementById("chainLog");
    const overlay = document.getElementById("overlay");
    const btnPlay = document.getElementById("btnPlay");
    const visitedOnlyToggle = document.getElementById("visitedOnlyToggle");
    const showVisitedStorageKey = "btrace_show_visited_only";

    const statusByName = (frame) => (frame && frame.nodes) ? frame.nodes : {{}};
    const maxIdx = Math.max(0, frames.length - 1);
    tickSlider.max = String(maxIdx);
    totalLbl.textContent = `Frames: ${{frames.length}}`;

    const responsibility = payload.responsibility || {{}};
    const causalAnnotations = payload.causal_annotations || {{}};
    const causalChain = causalAnnotations.causal_chain || payload.causal_chain || [];
    const rootCause = payload.root_cause || null;
    let rootCauseTick = Number.isFinite(Number(causalAnnotations.root_cause_tick))
      ? Number(causalAnnotations.root_cause_tick)
      : (
          Number.isFinite(Number(payload.root_cause_tick))
            ? Number(payload.root_cause_tick)
            : null
        );
    if (rootCauseTick === null && rootCause) {{
      const first = frames.find(f => ((f.nodes || {{}})[rootCause] || "").toUpperCase() === "FAILURE");
      if (first) rootCauseTick = Number(first.tick);
    }}
    if (rootCauseTick === null) rootCauseTick = Number.MAX_SAFE_INTEGER;

    let showVisitedOnly = localStorage.getItem(showVisitedStorageKey) === "1";
    visitedOnlyToggle.checked = showVisitedOnly;

    function renderOverlay() {{
      let html = "";
      html += `<div class="badge">Root Cause: ${{rootCause || "none"}}</div>`;
      html += `<div class="badge">Root Cause Tick: ${{rootCauseTick === Number.MAX_SAFE_INTEGER ? "n/a" : rootCauseTick}}</div>`;
      html += `<div class="badge">MERIT: ${{payload.merit_composite ?? "n/a"}}</div>`;
      overlay.innerHTML = html;
      chainLog.innerHTML = causalChain.length
        ? causalChain.map(e => `${{e[0]}} → ${{e[1]}}`).join("<br>")
        : "No causal edges";
    }}

    function renderFrame(i) {{
      idx = Math.max(0, Math.min(maxIdx, i));
      tickSlider.value = String(idx);
      const frame = frames[idx] || {{ tick: 0, nodes: {{}}, blackboard_updates: [] }};
      const nodeStatuses = statusByName(frame);

      tickLbl.textContent = String(frame.tick);
      nodeLayer.innerHTML = "";
      edgeLayer.innerHTML = "";
      const sortedNodes = [...treeStructure].sort((a,b) => {{
        if ((a.depth||0) !== (b.depth||0)) return (a.depth||0) - (b.depth||0);
        if ((a.parent||"") !== (b.parent||"")) return (a.parent||"").localeCompare(b.parent||"");
        if ((a.child_index||0) !== (b.child_index||0)) return (a.child_index||0) - (b.child_index||0);
        return (a.name||"").localeCompare(b.name||"");
      }});

      const rowHeight = 52;
      const boxHeight = 40;
      const leftPadding = 14;
      const xStep = 26;
      const approxCharPx = 7;
      const nodeBoxes = {{}};
      let maxX = 900;

      for (const n of sortedNodes) {{
        const rawStatus = nodeStatuses[n.name];
        const status = (rawStatus || "UNKNOWN").toUpperCase();
        const hidden = showVisitedOnly && (!Object.prototype.hasOwnProperty.call(nodeStatuses, n.name) || status === "INVALID");
        const resp = responsibility[n.name];
        const respText = (resp !== undefined) ? ` responsibility=${{Number(resp).toFixed(3)}}` : "";
        const failChild = (frame.failed_children && frame.failed_children[n.name]) ? ` failed_child=${{frame.failed_children[n.name]}}` : "";
        const labelMain = `${{n.name}}`;
        const labelMeta = `[${{n.type}}] status=${{status}}${{respText}}${{failChild}}`;
        const boxWidth = Math.max(170, (Math.max(labelMain.length, labelMeta.length) * approxCharPx) + 24);
        const x = leftPadding + Math.max(0, (n.depth || 0) * xStep);
        const y = 8 + nodeLayer.childElementCount * rowHeight;
        maxX = Math.max(maxX, x + boxWidth + 24);

        const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
        g.setAttribute("class", `node s-${{status}}`);
        g.setAttribute("data-name", n.name);
        if (hidden) {{
          g.style.display = "none";
        }}
        if (rootCause && n.name === rootCause) {{
          g.classList.add("root-cause");
        }}

        const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
        rect.setAttribute("class", "node-box");
        rect.setAttribute("x", String(x));
        rect.setAttribute("y", String(y));
        rect.setAttribute("width", String(boxWidth));
        rect.setAttribute("height", String(boxHeight));
        g.appendChild(rect);

        const t1 = document.createElementNS("http://www.w3.org/2000/svg", "text");
        t1.setAttribute("class", "node-text");
        t1.setAttribute("x", String(x + 10));
        t1.setAttribute("y", String(y + 14));
        t1.textContent = labelMain;
        g.appendChild(t1);

        const t2 = document.createElementNS("http://www.w3.org/2000/svg", "text");
        t2.setAttribute("class", "node-meta");
        t2.setAttribute("x", String(x + 10));
        t2.setAttribute("y", String(y + 29));
        t2.textContent = labelMeta;
        g.appendChild(t2);

        nodeLayer.appendChild(g);
        nodeBoxes[n.name] = {{
          x, y, width: boxWidth, height: boxHeight,
          visible: !hidden
        }};
      }}

      const contentHeight = Math.max(560, 24 + sortedNodes.length * rowHeight);
      treeSvg.setAttribute("viewBox", `0 0 ${{maxX}} ${{contentHeight}}`);
      treeSvg.setAttribute("height", String(contentHeight));

      if ((frame.tick || 0) >= rootCauseTick) {{
        for (const edge of causalChain) {{
          const from = edge[0];
          const to = edge[1];
          if (!from || !to) continue;
          const src = nodeBoxes[from];
          const dst = nodeBoxes[to];
          if (!src || !dst || !src.visible || !dst.visible) continue;
          const x1 = src.x + (src.width / 2);
          const y1 = src.y + src.height;
          const x2 = dst.x + (dst.width / 2);
          const y2 = dst.y;
          const cy = (y1 + y2) / 2;
          const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
          p.setAttribute("class", "causal-edge");
          p.setAttribute("d", `M ${{x1}} ${{y1}} C ${{x1}} ${{cy}}, ${{x2}} ${{cy}}, ${{x2}} ${{y2}}`);
          edgeLayer.appendChild(p);
        }}
      }}

      const updates = frame.blackboard_updates || [];
      bbLog.innerHTML = updates.length
        ? updates.map(u => `t${{u.tick}}: ${{u.key}}  ${{JSON.stringify(u.old_value)}} → ${{JSON.stringify(u.new_value)}}  (writer=${{u.writer_node || "unknown"}})`).join("<br>")
        : "No blackboard updates";
    }}

    function playPause() {{
      if (timer) {{
        clearInterval(timer);
        timer = null;
        btnPlay.textContent = "Play";
        return;
      }}
      btnPlay.textContent = "Pause";
      timer = setInterval(() => {{
        if (idx >= maxIdx) {{
          clearInterval(timer);
          timer = null;
          btnPlay.textContent = "Play";
          return;
        }}
        renderFrame(idx + 1);
      }}, 450);
    }}

    document.getElementById("btnPrev").addEventListener("click", () => renderFrame(idx - 1));
    document.getElementById("btnNext").addEventListener("click", () => renderFrame(idx + 1));
    document.getElementById("btnPlay").addEventListener("click", playPause);
    tickSlider.addEventListener("input", (e) => renderFrame(parseInt(e.target.value, 10) || 0));
    visitedOnlyToggle.addEventListener("change", (e) => {{
      showVisitedOnly = !!e.target.checked;
      localStorage.setItem(showVisitedStorageKey, showVisitedOnly ? "1" : "0");
      renderFrame(idx);
    }});

    renderOverlay();
    renderFrame(0);
  </script>
</body>
</html>
"""


def write_replay_html(payload: Dict[str, Any], output_path: Path, title: str = "BTrace Tick Replay") -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(_html(payload, title=title), encoding="utf-8")
    structure_path = str(output_path).replace(".html", "_structure.html")
    BTStructureRenderer().render(payload, structure_path)
    return output_path
