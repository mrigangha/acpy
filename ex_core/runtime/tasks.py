import uuid
from collections import defaultdict, deque

import requests

from .celery_app import app
from .deployed import (
    deploy_to_http,
    get_workflow_for_route,
    load_workflow,
    save_workflow,
)

# ── Sample workflow definition ────────────────────────────────────────────────
#
#   node_1 (http_req) → node_2 (transform) → node_3 (callback)
#
#   All node IDs are strings; edges use source/target (not integer indices).
#   The route key is required on every workflow dict.
#
SAMPLE_WORKFLOW = {
    "id": "sample-http-callback",
    "route": "/run/sample",
    "nodes": [
        {
            "id": "node_1",
            "type": "http_req",
            "config": {
                "url": "https://httpbin.org/post",
                "method": "POST",
                "headers": {"Content-Type": "application/json"},
            },
        },
        {
            "id": "node_2",
            "type": "transform",
            "config": {
                # rename the "json" key httpbin echoes back to "payload"
                "mapping": {"json": "payload"},
            },
        },
        {
            "id": "node_3",
            "type": "callback",
            "config": {
                "url": "https://httpbin.org/post",
                "method": "POST",
                "headers": {"Content-Type": "application/json"},
            },
        },
    ],
    "edges": [
        {"source": "node_1", "target": "node_2"},
        {"source": "node_2", "target": "node_3"},
    ],
}


# ── Celery tasks ──────────────────────────────────────────────────────────────


@app.task
def deploy(workflow: dict) -> str:
    """
    Build an executable process from nodes + edges and persist it.

    Normalises the incoming workflow so that:
      • every node is guaranteed to have an ``"id"`` field
      • a ``"route"`` key must be present (raises KeyError otherwise)
      • edges are stored alongside nodes so the DAG can be walked later

    Returns the workflow_id.
    """
    nodes = workflow["nodes"]
    edges = workflow.get("edges", [])
    route_name = workflow["route"]  # KeyError is intentional if missing

    # Auto-assign IDs to nodes that don't have them yet.
    for i, node in enumerate(nodes):
        if "id" not in node or not node["id"]:
            node["id"] = f"node_{i + 1}"

    workflow_id = str(uuid.uuid4())
    save_workflow(
        workflow_id=workflow_id,
        process={
            "id": workflow_id,
            "route": route_name,
            "nodes": nodes,
            "edges": edges,
        },
    )
    deploy_to_http(route_name, workflow_id)

    return workflow_id


@app.task
def http_req(route: str, body: dict) -> dict:
    """
    Look up the workflow registered at *route* and execute it with *body*
    as the initial payload.  Each node's output becomes the next node's input.
    """
    workflow_id = get_workflow_for_route(route)
    if not workflow_id:
        return {"error": f"No workflow registered for route '{route}'"}

    process = load_workflow(workflow_id)
    if not process:
        return {"error": f"Workflow '{workflow_id}' not found"}

    return _execute_process(process["nodes"], process.get("edges", []), body)


# ── Execution engine ──────────────────────────────────────────────────────────


def _topo_sort(nodes: list[dict], edges: list[dict]) -> list[dict]:
    """
    Return nodes in topological order using Kahn's algorithm.

    Falls back to the original list order when there are no edges (i.e. when
    every node is independent / the workflow is linear by declaration order).
    """
    if not edges:
        return list(nodes)

    id_to_node = {n["id"]: n for n in nodes}
    in_degree: dict[str, int] = defaultdict(int)
    adjacency: dict[str, list[str]] = defaultdict(list)

    for node in nodes:
        in_degree.setdefault(node["id"], 0)

    for edge in edges:
        src, tgt = edge["source"], edge["target"]
        adjacency[src].append(tgt)
        in_degree[tgt] += 1

    queue = deque(nid for nid in in_degree if in_degree[nid] == 0)
    result: list[dict] = []

    while queue:
        nid = queue.popleft()
        if nid in id_to_node:
            result.append(id_to_node[nid])
        for neighbour in adjacency.get(nid, []):
            in_degree[neighbour] -= 1
            if in_degree[neighbour] == 0:
                queue.append(neighbour)

    if len(result) != len(nodes):
        raise ValueError("Workflow graph contains a cycle — cannot execute.")

    return result


def _execute_process(
    nodes: list[dict],
    edges: list[dict],
    initial_payload: dict,
) -> dict:
    """Walk the DAG in topological order, piping each node's output into the next."""
    ordered = _topo_sort(nodes, edges)
    payload = initial_payload

    for node in ordered:
        payload = _run_node(node, payload)

    return payload


def _run_node(node: dict, payload: dict) -> dict:
    """Dispatch to the correct handler based on node type."""
    node_type = node.get("type")
    cfg = node.get("config", {})

    if node_type in ("http_req", "callback"):
        # Both types fire an HTTP request and forward the response body downstream.
        resp = requests.request(
            method=cfg.get("method", "POST"),
            url=cfg["url"],
            json=payload,
            headers=cfg.get("headers", {}),
            timeout=cfg.get("timeout", 10),
        )
        resp.raise_for_status()
        return resp.json()

    elif node_type == "transform":
        mapping = cfg.get("mapping", {})
        return {mapping.get(k, k): v for k, v in payload.items()}

    elif node_type == "filter":
        if str(payload.get(cfg["key"])) != str(cfg["value"]):
            raise ValueError(
                f"Filter failed on node '{node.get('id')}': "
                f"{cfg['key']} ({payload.get(cfg['key'])!r}) ≠ {cfg['value']!r}"
            )
        return payload

    else:
        return payload  # passthrough / unknown type


# ── Bootstrap sample workflow on import ───────────────────────────────────────
#    Call once at app startup, e.g. from your Django AppConfig.ready()


def bootstrap_sample() -> str:
    """Deploy SAMPLE_WORKFLOW and return its workflow_id."""
    return deploy(SAMPLE_WORKFLOW)
