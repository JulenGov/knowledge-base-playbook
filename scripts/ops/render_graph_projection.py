#!/usr/bin/env python3
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

"""Render the document projection in the Nuthatch-style canvas layout."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import networkx as nx

from graph_kb_demo.graph.io import load_graph


THERMALL = {
    "bg": "#1a1816",
    "surface": "#383431",
    "panel": "#4a4540",
    "boost": "#5c564f",
    "sage": "#79c39e",
    "rust": "#e77843",
    "apricot": "#ee9b69",
    "cream": "#ead1b5",
    "ochre": "#c98a4a",
    "brick": "#9a3a25",
    "dim_sage": "#5a957a",
}

RELATION_COLORS = {
    "semantic_similar": "rgba(238,155,105,0.38)",
    "lexically_related": "rgba(234,209,181,0.28)",
    "document_projection": "rgba(121,195,158,0.34)",
}
ROUTE_COLORS = [THERMALL["sage"], THERMALL["rust"], THERMALL["apricot"], THERMALL["cream"], THERMALL["ochre"], THERMALL["dim_sage"]]
COMMUNITY_COLORS = [THERMALL["sage"], THERMALL["rust"], THERMALL["apricot"], THERMALL["cream"], THERMALL["ochre"], THERMALL["brick"], THERMALL["dim_sage"]]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projection", default="outputs/public_dfe/graph/document_projection.json")
    parser.add_argument("--communities", default="outputs/public_dfe/cluster/communities.json")
    parser.add_argument("--output", default="outputs/public_dfe/graph/document_projection.html")
    parser.add_argument("--iterations", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def _label(node: str, data: dict[str, object]) -> str:
    return str(data.get("file_name") or node.removeprefix("doc::"))


def _payload(graph: nx.Graph, communities: dict[str, object], *, iterations: int, seed: int) -> dict[str, object]:
    positions = nx.spring_layout(graph, weight="weight", seed=seed, iterations=iterations)
    routes = sorted({str(data.get("route") or "unclassified") for _, data in graph.nodes(data=True)})
    route_colors = {route: ROUTE_COLORS[index % len(ROUTE_COLORS)] for index, route in enumerate(routes)}
    assignments = {str(key): str(value) for key, value in communities.get("assignments", {}).items()}
    community_ids = sorted(set(assignments.values()))
    community_colors = {
        community_id: COMMUNITY_COLORS[index % len(COMMUNITY_COLORS)]
        for index, community_id in enumerate(community_ids)
    }
    weighted_degree = dict(graph.degree(weight="weight"))
    max_degree = max(weighted_degree.values(), default=1.0) or 1.0

    nodes: list[dict[str, object]] = []
    for node, data in sorted(graph.nodes(data=True)):
        x, y = positions[node]
        route = str(data.get("route") or "unclassified")
        community = assignments.get(str(node), "unassigned")
        nodes.append(
            {
                "id": str(node),
                "x": float(x),
                "y": float(y),
                "label": _label(str(node), data),
                "route": route,
                "color": community_colors.get(community, route_colors[route]),
                "community": community,
                "degree": round(float(weighted_degree.get(node, 0.0)), 4),
                "radius": round(4.0 + 9.0 * (float(weighted_degree.get(node, 0.0)) / max_degree) ** 0.5, 2),
            }
        )

    edges = [
        {
            "source": str(source),
            "target": str(target),
            "weight": round(float(data.get("weight", 0.0)), 6),
            "relation": str(data.get("relation", "document_projection")),
            "color": RELATION_COLORS.get(str(data.get("relation")), RELATION_COLORS["document_projection"]),
        }
        for source, target, data in graph.edges(data=True)
    ]
    return {
        "nodes": nodes,
        "edges": edges,
        "routes": routes,
        "route_colors": route_colors,
        "communities": community_ids,
        "community_colors": community_colors,
        "relation_colors": RELATION_COLORS,
        "backend": communities.get("backend", "networkx_louvain"),
    }


def _html(payload: dict[str, object]) -> str:
    payload_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    colors = THERMALL
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>DfE Graph KB — document projection</title>
<style>
html,body {{ margin:0; padding:0; background:{colors['bg']}; color:{colors['cream']};
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; overflow:hidden; }}
#topbar {{ position:fixed; top:0; left:0; right:0; height:52px; z-index:20; display:flex;
  align-items:center; gap:12px; padding:0 14px; background:{colors['surface']}; border-bottom:1px solid {colors['boost']}; }}
#search-wrap {{ position:relative; flex:0 0 260px; }}
#search {{ width:100%; box-sizing:border-box; background:{colors['bg']}; border:1px solid {colors['boost']};
  color:{colors['cream']}; padding:7px 10px; border-radius:4px; outline:none; }}
#search:focus {{ border-color:{colors['rust']}; }}
#stats {{ margin-left:auto; font-size:11px; color:#b09080; white-space:nowrap; }}
#canvas-wrap {{ position:fixed; top:52px; left:0; right:0; bottom:0; }}
canvas {{ display:block; cursor:grab; }} canvas:active {{ cursor:grabbing; }}
.floating-box {{ position:fixed; z-index:16; left:14px; bottom:14px; min-width:240px; max-width:330px;
  background:rgba(56,52,49,.95); border:1px solid {colors['boost']}; border-radius:6px;
  color:{colors['cream']}; font-size:12px; box-shadow:0 4px 12px rgba(0,0,0,.4); backdrop-filter:blur(6px); }}
.floating-box-header {{ padding:7px 10px; background:{colors['panel']}; border-bottom:1px solid {colors['boost']};
  color:{colors['sage']}; text-transform:uppercase; letter-spacing:.06em; font-size:11px; }}
.floating-box-body {{ padding:9px 10px; }}
.subhead {{ color:{colors['sage']}; text-transform:uppercase; letter-spacing:.06em; font-size:10px; margin:3px 0 5px; }}
.chips {{ display:flex; flex-wrap:wrap; gap:4px; }}
.chip {{ display:inline-flex; align-items:center; gap:5px; background:{colors['panel']}; color:{colors['cream']};
  border:1px solid {colors['boost']}; border-radius:12px; padding:3px 8px; font-size:11px; cursor:pointer; }}
.chip.dimmed {{ opacity:.35; }} .dot {{ width:9px; height:9px; border-radius:50%; display:inline-block; }}
#info {{ position:fixed; z-index:15; right:14px; bottom:14px; max-width:360px; max-height:320px; overflow:auto;
  display:none; background:rgba(26,24,22,.95); border:1px solid {colors['sage']}; border-radius:6px;
  padding:12px 14px; color:{colors['cream']}; font-size:12px; }}
#info h4 {{ margin:0 0 7px; color:{colors['apricot']}; font-size:14px; }}
#info .field {{ color:#b09080; margin:3px 0; }} #info b {{ color:{colors['cream']}; }}
#attribution {{ position:fixed; bottom:8px; right:12px; z-index:14; font-size:10px; color:#b09080;
  background:rgba(26,24,22,.55); padding:4px 8px; border-radius:4px; }}
#attribution a {{ color:{colors['sage']}; text-decoration:none; }}
</style>
</head>
<body>
<div id="topbar"><div id="search-wrap"><input id="search" type="text" placeholder="Search documents..." autocomplete="off"></div>
<div id="stats"></div></div>
<div id="canvas-wrap"><canvas id="c"></canvas></div>
<div id="box-filters" class="floating-box"><div class="floating-box-header">Filters</div><div class="floating-box-body">
<div class="subhead">Relations</div><div id="relation-chips" class="chips"></div>
<div class="subhead">Communities</div><div id="community-chips" class="chips"></div>
<div class="subhead">Routes</div><div id="route-chips" class="chips"></div>
<div class="subhead">Minimum edge weight: <output id="thresholdValue">0.75</output></div>
<input id="threshold" type="range" min="0" max="5" step="0.05" value="0.75" style="width:100%">
<div class="subhead">Repel: <output id="repelValue">0.90</output></div>
<input id="repel" type="range" min="0" max="2.5" step="0.05" value="0.90" style="width:100%">
<div class="subhead">Attract: <output id="attractValue">0.020</output></div>
<input id="attract" type="range" min="0" max="0.08" step="0.002" value="0.020" style="width:100%">
<div style="margin-top:7px;color:#b09080;font-size:10px">Drag nodes to reposition them · drag empty canvas to pan · scroll to zoom</div>
</div></div>
<div id="info"></div>
<div id="attribution">Nuthatch-shaped graph visualisation · <a href="https://github.com/evoclock/nuthatch" target="_blank" rel="noopener">prior art</a></div>
<script>
"use strict";
const PAYLOAD={payload_json};
const canvas=document.getElementById("c"), ctx=canvas.getContext("2d");
const nodes=PAYLOAD.nodes, edges=PAYLOAD.edges, nodeById=new Map(nodes.map(n=>[n.id,n]));
const relations=[...new Set(edges.map(e=>e.relation))].sort(), routes=PAYLOAD.routes, communities=PAYLOAD.communities;
const activeRelations=new Set(relations), activeRoutes=new Set(routes), activeCommunities=new Set(communities);
let threshold=.75, repel=.90, attract=.020, searchTerm="", selected=null, transform={{x:0,y:0,scale:1}}, pan=null, dragNode=null;
const relationChips=document.getElementById("relation-chips"), communityChips=document.getElementById("community-chips"), routeChips=document.getElementById("route-chips");
function chip(container,label,color,active,callback) {{ const b=document.createElement("button"); b.className="chip"; b.type="button";
  const dot=document.createElement("i"); dot.className="dot"; dot.style.background=color; b.append(dot,document.createTextNode(label));
  b.onclick=()=>{{callback();b.classList.toggle("dimmed",!active());draw();}}; container.append(b); }}
for(const r of relations) chip(relationChips,r,PAYLOAD.relation_colors[r]||"{colors['sage']}",()=>activeRelations.has(r),()=>activeRelations.has(r)?activeRelations.delete(r):activeRelations.add(r));
for(const c of communities) chip(communityChips,c,PAYLOAD.community_colors[c]||"{colors['sage']}",()=>activeCommunities.has(c),()=>activeCommunities.has(c)?activeCommunities.delete(c):activeCommunities.add(c));
for(const r of routes) chip(routeChips,r,PAYLOAD.route_colors[r]||"{colors['sage']}",()=>activeRoutes.has(r),()=>activeRoutes.has(r)?activeRoutes.delete(r):activeRoutes.add(r));
const stats=document.getElementById("stats"); stats.textContent=`${{nodes.length}} documents · ${{edges.length}} projected edges · ${{communities.length}} communities · ${{PAYLOAD.backend}}`;
document.getElementById("threshold").oninput=e=>{{threshold=Number(e.target.value);document.getElementById("thresholdValue").value=threshold.toFixed(2);draw();}};
document.getElementById("repel").oninput=e=>{{repel=Number(e.target.value);document.getElementById("repelValue").value=repel.toFixed(2);}};
document.getElementById("attract").oninput=e=>{{attract=Number(e.target.value);document.getElementById("attractValue").value=attract.toFixed(3);}};
document.getElementById("search").oninput=e=>{{searchTerm=e.target.value.toLowerCase().trim();draw();}};
function resize() {{ const dpr=window.devicePixelRatio||1,w=window.innerWidth,h=Math.max(0,window.innerHeight-52); canvas.width=w*dpr;canvas.height=h*dpr;canvas.style.width=w+"px";canvas.style.height=h+"px";ctx.setTransform(dpr,0,0,dpr,0,0);draw(); }}
window.addEventListener("resize",resize);
function screen(n) {{ const w=canvas.clientWidth,h=canvas.clientHeight,s=Math.min(w,h)*.43; return [w/2+transform.x+(n.x*s*transform.scale),h/2+transform.y+(n.y*s*transform.scale)]; }}
function modelPoint(x,y) {{ const w=canvas.clientWidth,h=canvas.clientHeight,s=Math.min(w,h)*.43; return [(x-w/2-transform.x)/(s*transform.scale),(y-h/2-transform.y)/(s*transform.scale)]; }}
function visibleNode(n) {{ return activeRoutes.has(n.route) && activeCommunities.has(n.community) && (!searchTerm || n.label.toLowerCase().includes(searchTerm)||n.id.toLowerCase().includes(searchTerm)); }}
function simulationStep() {{
  const active=nodes.filter(visibleNode);
  for(const n of active) {{ n.fx=0; n.fy=0; }}
  for(let i=0;i<active.length;i++) for(let j=i+1;j<active.length;j++) {{
    const a=active[i],b=active[j],dx=a.x-b.x,dy=a.y-b.y,d2=Math.max(dx*dx+dy*dy,.002),d=Math.sqrt(d2),f=repel/d2;
    a.fx+=dx/d*f; a.fy+=dy/d*f; b.fx-=dx/d*f; b.fy-=dy/d*f;
  }}
  for(const e of edges) {{
    if(!activeRelations.has(e.relation)||e.weight<threshold)continue;
    const a=nodeById.get(e.source),b=nodeById.get(e.target);if(!a||!b||!visibleNode(a)||!visibleNode(b))continue;
    const dx=b.x-a.x,dy=b.y-a.y,d=Math.max(Math.hypot(dx,dy),.001),f=(d-.28)*attract*Math.min(4,Math.sqrt(e.weight));
    a.fx+=dx/d*f; a.fy+=dy/d*f; b.fx-=dx/d*f; b.fy-=dy/d*f;
  }}
  for(const n of active) {{ n.fx-=n.x*.004; n.fy-=n.y*.004; n.vx=(n.vx+n.fx*.018)*.86; n.vy=(n.vy+n.fy*.018)*.86; if(n!==dragNode){{n.x=Math.max(-1.65,Math.min(1.65,n.x+n.vx));n.y=Math.max(-1.65,Math.min(1.65,n.y+n.vy));}} }}
}}
function draw() {{ const w=canvas.clientWidth,h=canvas.clientHeight;ctx.clearRect(0,0,w,h);ctx.fillStyle="{colors['bg']}";ctx.fillRect(0,0,w,h);
  ctx.save(); for(const e of edges) {{ if(!activeRelations.has(e.relation)||e.weight<threshold)continue;const a=nodeById.get(e.source),b=nodeById.get(e.target);if(!a||!b||!visibleNode(a)||!visibleNode(b))continue;const p=screen(a),q=screen(b);ctx.strokeStyle=e.color;ctx.lineWidth=Math.min(3,.35+Math.sqrt(e.weight)*.48);ctx.beginPath();ctx.moveTo(p[0],p[1]);ctx.lineTo(q[0],q[1]);ctx.stroke(); }}
  for(const n of nodes) {{ const p=screen(n),match=visibleNode(n),selectedNode=selected===n.id;ctx.globalAlpha=match?1:.09;ctx.fillStyle=n.color;ctx.strokeStyle=selectedNode?"{colors['cream']}":"{colors['panel']}";ctx.lineWidth=selectedNode?3:1.2;ctx.beginPath();ctx.arc(p[0],p[1],n.radius*transform.scale,0,Math.PI*2);ctx.fill();ctx.stroke(); }}ctx.restore(); }}
function nearest(x,y) {{ let best=null,dist=Infinity;for(const n of nodes){{if(!visibleNode(n))continue;const p=screen(n),d=Math.hypot(p[0]-x,p[1]-y);if(d<dist&&d<Math.max(10,n.radius*transform.scale+5)){{best=n;dist=d;}}}}return best; }}
function showInfo(n) {{ const box=document.getElementById("info");if(!n){{box.style.display="none";return;}}box.replaceChildren();const h=document.createElement("h4");h.textContent=n.label;box.append(h);for(const [key,value] of [["id",n.id],["community",n.community],["route",n.route],["weighted degree",n.degree]]){{const d=document.createElement("div");d.className="field";const b=document.createElement("b");b.textContent=key+": ";d.append(b,document.createTextNode(String(value)));box.append(d);}}box.style.display="block"; }}
canvas.addEventListener("mousemove",e=>{{if(!dragNode&&!pan){{const n=nearest(e.offsetX,e.offsetY);canvas.style.cursor=n?"pointer":"grab";}}}});
canvas.addEventListener("click",e=>{{selected=(nearest(e.offsetX,e.offsetY)||{{}}).id||null;showInfo(selected?nodeById.get(selected):null);draw();}});
canvas.addEventListener("wheel",e=>{{e.preventDefault();transform.scale=Math.max(.25,Math.min(8,transform.scale*(e.deltaY<0?1.12:.89)));draw();}},{{passive:false}});
canvas.addEventListener("pointerdown",e=>{{const n=nearest(e.offsetX,e.offsetY);if(n){{dragNode=n;n.vx=0;n.vy=0;}}else{{pan={{x:e.clientX,y:e.clientY,tx:transform.x,ty:transform.y}};}}canvas.setPointerCapture(e.pointerId);}});
canvas.addEventListener("pointermove",e=>{{if(dragNode){{const p=modelPoint(e.offsetX,e.offsetY);dragNode.x=p[0];dragNode.y=p[1];draw();return;}}if(!pan)return;transform.x=pan.tx+e.clientX-pan.x;transform.y=pan.ty+e.clientY-pan.y;draw();}});
canvas.addEventListener("pointerup",()=>{{dragNode=null;pan=null;}});
function animate() {{ simulationStep(); draw(); requestAnimationFrame(animate); }}
resize(); animate();
</script>
</body></html>"""


def main() -> int:
    args = parse_args()
    graph = load_graph(Path(args.projection))
    communities_path = Path(args.communities)
    communities = json.loads(communities_path.read_text(encoding="utf-8")) if communities_path.is_file() else {}
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(_html(_payload(graph, communities, iterations=args.iterations, seed=args.seed)), encoding="utf-8")
    print(f"Graph visualisation written: {output} ({graph.number_of_nodes()} nodes, {graph.number_of_edges()} edges)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
