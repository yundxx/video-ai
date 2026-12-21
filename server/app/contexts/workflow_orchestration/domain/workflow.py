from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, List
from urllib.parse import urlparse

STAGE_NAMES = {
    "N01": "用户输入", "N02": "链接解析", "N03": "视频拆解", "N04": "文案生成", "N05": "脚本审核",
    "N06": "音频生成", "N07": "素材准备", "N08": "场景路由", "N09": "毛片生成", "N10": "毛片质检",
    "N11": "智能精剪", "N12": "视频渲染", "N13": "成片质检", "N14": "OSS归档", "N15": "人工审片",
    "N16": "发布排期", "N17": "发布确认", "N18": "数据回流", "N19": "策略优化",
}
STAGES = tuple(STAGE_NAMES)
DEFAULT_GATES = frozenset({"N05", "N10", "N13", "N15"})
MAX_NODES = 200
MAX_EDGES = 1000
NODE_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def canonical_definition(definition: Dict[str, Any]) -> str:
    return json.dumps(definition, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def definition_checksum(definition: Dict[str, Any]) -> str:
    return hashlib.sha256(canonical_definition(definition).encode("utf-8")).hexdigest()


def default_definition(name: str = "default-n01-n19") -> Dict[str, Any]:
    nodes = []
    for index, code in enumerate(STAGES):
        nodes.append({
            "id": code, "stage_code": code, "stage_name": STAGE_NAMES[code], "kind": "stage",
            "gate": code in DEFAULT_GATES, "max_attempts": 3, "timeout_seconds": 180,
            "position": {"x": 80 + (index % 5) * 240, "y": 80 + (index // 5) * 150},
            "config": {}, "loop": None, "map": None, "subflow": None,
        })
    edges = [{"source": STAGES[i], "target": STAGES[i + 1], "condition": "always"} for i in range(len(STAGES) - 1)]
    return {
        "schema_version": 1, "name": name, "nodes": nodes, "edges": edges,
        "limits": {"max_nodes": MAX_NODES, "max_edges": MAX_EDGES, "max_loop_count": 100,
                   "max_map_items": 100, "max_subflow_depth": 4, "max_steps": 500},
    }


def validate_definition(definition: Dict[str, Any], *, require_published: bool = False) -> Dict[str, Any]:
    if not isinstance(definition, dict):
        raise ValueError("definition_must_be_object")
    nodes, edges = definition.get("nodes"), definition.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list) or not nodes:
        raise ValueError("definition_requires_nodes_and_edges")
    if len(nodes) > MAX_NODES or len(edges) > MAX_EDGES:
        raise ValueError("definition_graph_limit_exceeded")
    ids: set[str] = set()
    stage_codes: list[str] = []
    for node in nodes:
        if not isinstance(node, dict) or not NODE_ID_RE.match(str(node.get("id", ""))):
            raise ValueError("invalid_node_id")
        node_id = node["id"]
        if node_id in ids:
            raise ValueError("duplicate_node_id")
        ids.add(node_id)
        kind = node.get("kind", "stage")
        if kind not in {"stage", "python", "http", "webhook", "gate", "join"}:
            raise ValueError("unsupported_node_kind")
        if kind == "stage":
            code = node.get("stage_code")
            if code not in STAGE_NAMES:
                raise ValueError("invalid_stage_code")
            stage_codes.append(code)
        if node.get("max_attempts", 1) not in range(1, 21):
            raise ValueError("invalid_max_attempts")
        if kind == "python" and not isinstance(node.get("code", ""), str):
            raise ValueError("python_node_requires_code")
        if kind in {"http", "webhook"}:
            parsed = urlparse(str(node.get("url", "")))
            if parsed.scheme not in {"http", "https"} or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
                raise ValueError("m2_http_nodes_loopback_only")
        loop = node.get("loop")
        if loop is not None and (not isinstance(loop, dict) or not (1 <= int(loop.get("count", 0)) <= 100)):
            raise ValueError("invalid_static_loop")
        map_cfg = node.get("map")
        if map_cfg is not None and (not isinstance(map_cfg, dict) or int(map_cfg.get("concurrency", 1)) not in range(1, 9)):
            raise ValueError("invalid_map_limits")
    adjacency: Dict[str, List[str]] = {node_id: [] for node_id in ids}
    indegree = {node_id: 0 for node_id in ids}
    for edge in edges:
        if not isinstance(edge, dict) or edge.get("source") not in ids or edge.get("target") not in ids:
            raise ValueError("edge_references_unknown_node")
        adjacency[edge["source"]].append(edge["target"])
        indegree[edge["target"]] += 1
        if edge.get("source") == edge.get("target"):
            raise ValueError("self_loop_back_edge_not_allowed")
    queue = [node_id for node_id, degree in indegree.items() if degree == 0]
    visited = 0
    while queue:
        current = queue.pop()
        visited += 1
        for target in adjacency[current]:
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
    if visited != len(ids):
        raise ValueError("cycle_detected_back_edges_forbidden")
    if require_published:
        if any(code not in stage_codes for code in STAGES):
            raise ValueError("published_definition_requires_all_n01_n19")
        if "N19" not in ids:
            raise ValueError("published_definition_requires_final_n19")
    return {"nodes": len(nodes), "edges": len(edges), "stage_codes": sorted(set(stage_codes))}
