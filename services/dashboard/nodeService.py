"""
nodeService.py
──────────────
CRUD layer for Workflow / Node / Edge.

Storage format matches the execution engine natively — no conversion needed
at deploy time:

  Node  →  {"id": str, "type": str, "config": dict,
             "position_x": int, "position_y": int, "workflow_id": str}

  Edge  →  {"workflow_id": str, "source": str, "target": str,
             "out_idx": int, "in_idx": int}

  Workflow  →  {"id": str, "user_id": int, "name": str, "config": dict}

Integer auto-increment IDs are replaced with UUID strings so node/edge IDs
are compatible with the engine's topo-sort and _run_node dispatch without
any str() casting.
"""

from __future__ import annotations

import uuid
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Optional

# ══════════════════════════════════════════════════════════════════════════════
# Data models  (runtime-native format)
# ══════════════════════════════════════════════════════════════════════════════


@dataclass
class Workflow:
    id: str  # UUID string
    user_id: int
    name: str
    config: dict = field(default_factory=dict)


@dataclass
class Node:
    id: str  # UUID string  ← engine uses this directly
    workflow_id: str
    type: str  # "http_req" | "transform" | "filter" | "callback"
    config: dict = field(default_factory=dict)  # engine config lives here
    position_x: int = 0  # canvas-only; engine ignores
    position_y: int = 0  # canvas-only; engine ignores


@dataclass
class Edge:
    workflow_id: str
    source: str  # node id  ← matches engine "source" key
    target: str  # node id  ← matches engine "target" key
    out_idx: int = 0
    in_idx: int = 0


# ══════════════════════════════════════════════════════════════════════════════
# MockDB
# ══════════════════════════════════════════════════════════════════════════════


class MockDB:
    def __init__(self):
        self._workflows: dict[str, Workflow] = {}
        self._nodes: dict[str, Node] = {}
        self._edges: list[Edge] = []
        # deploy state
        self._engine_uuids: dict[str, str] = {}  # workflow_id → engine UUID
        self._routes: dict[str, str] = {}  # route → engine UUID

    @staticmethod
    def new_id() -> str:
        return str(uuid.uuid4())


db = MockDB()


# ══════════════════════════════════════════════════════════════════════════════
# Workflow CRUD
# ══════════════════════════════════════════════════════════════════════════════


def create_workflow(user_id: int, name: str, config: Optional[dict] = None) -> Workflow:
    """Create and persist a new workflow. Returns a copy."""
    wf = Workflow(
        id=db.new_id(),
        user_id=user_id,
        name=name,
        config=config or {},
    )
    db._workflows[wf.id] = wf
    return deepcopy(wf)


def get_workflow(workflow_id: str) -> Optional[Workflow]:
    """Fetch a workflow by ID. Returns None if not found."""
    wf = db._workflows.get(workflow_id)
    return deepcopy(wf) if wf else None


def get_all_workflows(user_id: Optional[int] = None) -> list[Workflow]:
    """Return all workflows, optionally filtered by user_id."""
    workflows = list(db._workflows.values())
    if user_id is not None:
        workflows = [w for w in workflows if w.user_id == user_id]
    return [deepcopy(w) for w in workflows]


def update_workflow(
    workflow_id: str,
    name: Optional[str] = None,
    user_id: Optional[int] = None,
    config: Optional[dict] = None,
) -> Optional[Workflow]:
    """Update workflow fields. Returns updated workflow or None if not found."""
    wf = db._workflows.get(workflow_id)
    if wf is None:
        return None
    if name is not None:
        wf.name = name
    if user_id is not None:
        wf.user_id = user_id
    if config is not None:
        wf.config = config
    return deepcopy(wf)


def delete_workflow(workflow_id: str) -> bool:
    """
    Delete a workflow and cascade-delete all its nodes and edges.
    Returns True if deleted, False if not found.
    """
    if workflow_id not in db._workflows:
        return False
    del db._workflows[workflow_id]
    orphan_ids = [nid for nid, n in db._nodes.items() if n.workflow_id == workflow_id]
    for nid in orphan_ids:
        del db._nodes[nid]
    db._edges = [e for e in db._edges if e.workflow_id != workflow_id]
    db._engine_uuids.pop(workflow_id, None)
    return True


# ══════════════════════════════════════════════════════════════════════════════
# Node CRUD
# ══════════════════════════════════════════════════════════════════════════════


def create_node(
    workflow_id: str,
    node_type: str,
    config: Optional[dict] = None,
    position_x: int = 0,
    position_y: int = 0,
) -> Optional[Node]:
    """
    Create and persist a node.
    Returns None if the workflow doesn't exist.

    `config` is the engine config dict for this node type, e.g.:
        http_req  → {"url": "…", "method": "POST", "headers": {}}
        transform → {"mapping": {"old_key": "new_key"}}
        filter    → {"key": "status", "value": "ok"}
        callback  → {"url": "…", "method": "POST", "headers": {}}
    """
    if workflow_id not in db._workflows:
        return None
    node = Node(
        id=db.new_id(),
        workflow_id=workflow_id,
        type=node_type,
        config=config or {},
        position_x=position_x,
        position_y=position_y,
    )
    db._nodes[node.id] = node
    return deepcopy(node)


def get_node(node_id: str) -> Optional[Node]:
    """Fetch a node by ID. Returns None if not found."""
    node = db._nodes.get(node_id)
    return deepcopy(node) if node else None


def get_nodes_by_workflow(workflow_id: str) -> list[Node]:
    """Return all nodes belonging to a given workflow."""
    return [deepcopy(n) for n in db._nodes.values() if n.workflow_id == workflow_id]


def update_node(
    node_id: str,
    node_type: Optional[str] = None,
    config: Optional[dict] = None,
    position_x: Optional[int] = None,
    position_y: Optional[int] = None,
) -> Optional[Node]:
    """Update node fields. Returns updated node or None if not found."""
    node = db._nodes.get(node_id)
    if node is None:
        return None
    if node_type is not None:
        node.type = node_type
    if config is not None:
        node.config = config
    if position_x is not None:
        node.position_x = position_x
    if position_y is not None:
        node.position_y = position_y
    return deepcopy(node)


def delete_node(node_id: str) -> bool:
    """
    Delete a node and all edges connected to it.
    Returns True if deleted, False if not found.
    """
    if node_id not in db._nodes:
        return False
    del db._nodes[node_id]
    db._edges = [e for e in db._edges if e.source != node_id and e.target != node_id]
    return True


# ══════════════════════════════════════════════════════════════════════════════
# Edge CRUD
# ══════════════════════════════════════════════════════════════════════════════


def create_edge(
    workflow_id: str,
    source: str,
    target: str,
    out_idx: int = 0,
    in_idx: int = 0,
) -> Optional[Edge]:
    """
    Create and persist an edge between two nodes.

    Returns None if:
      - the workflow doesn't exist
      - either node doesn't exist
      - an identical edge already exists (duplicate guard)
    """
    if workflow_id not in db._workflows:
        return None
    if source not in db._nodes or target not in db._nodes:
        return None
    for e in db._edges:
        if (
            e.workflow_id == workflow_id
            and e.source == source
            and e.target == target
            and e.out_idx == out_idx
            and e.in_idx == in_idx
        ):
            return None
    edge = Edge(
        workflow_id=workflow_id,
        source=source,
        target=target,
        out_idx=out_idx,
        in_idx=in_idx,
    )
    db._edges.append(edge)
    return deepcopy(edge)


def get_edges_by_workflow(workflow_id: str) -> list[Edge]:
    """Return all edges for a given workflow."""
    return [deepcopy(e) for e in db._edges if e.workflow_id == workflow_id]


def get_edges_for_node(node_id: str, direction: str = "both") -> list[Edge]:
    """
    Fetch edges connected to a node.
    direction: 'in' (incoming), 'out' (outgoing), or 'both'.
    """
    result = []
    for e in db._edges:
        if direction in ("out", "both") and e.source == node_id:
            result.append(deepcopy(e))
        elif direction in ("in", "both") and e.target == node_id:
            result.append(deepcopy(e))
    return result


def update_edge(
    workflow_id: str,
    source: str,
    target: str,
    new_out_idx: Optional[int] = None,
    new_in_idx: Optional[int] = None,
) -> Optional[Edge]:
    """
    Update out_idx / in_idx on an edge identified by (workflow_id, source, target).
    Returns updated edge or None if not found.
    """
    for edge in db._edges:
        if (
            edge.workflow_id == workflow_id
            and edge.source == source
            and edge.target == target
        ):
            if new_out_idx is not None:
                edge.out_idx = new_out_idx
            if new_in_idx is not None:
                edge.in_idx = new_in_idx
            return deepcopy(edge)
    return None


def delete_edge(workflow_id: str, source: str, target: str) -> bool:
    """
    Delete an edge by composite key (workflow_id, source, target).
    Returns True if deleted, False if not found.
    """
    before = len(db._edges)
    db._edges = [
        e
        for e in db._edges
        if not (
            e.workflow_id == workflow_id and e.source == source and e.target == target
        )
    ]
    return len(db._edges) < before


# ══════════════════════════════════════════════════════════════════════════════
# Engine payload builder  (zero conversion — fields already match)
# ══════════════════════════════════════════════════════════════════════════════


def build_engine_payload(workflow_id: str, route: str) -> dict:
    """
    Assemble the workflow dict the execution engine expects.

    Because Node and Edge already use the engine's field names (id, type,
    config, source, target), this is a straight projection with no renaming.

    Raises ValueError if the workflow doesn't exist.
    """
    if workflow_id not in db._workflows:
        raise ValueError(f"Workflow '{workflow_id}' not found")

    nodes = get_nodes_by_workflow(workflow_id)
    edges = get_edges_by_workflow(workflow_id)

    return {
        "route": route,
        "nodes": [{"id": n.id, "type": n.type, "config": n.config} for n in nodes],
        "edges": [{"source": e.source, "target": e.target} for e in edges],
    }


# ══════════════════════════════════════════════════════════════════════════════
# Deploy / run  (delegate entirely to Celery tasks — no inlined engine)
# ══════════════════════════════════════════════════════════════════════════════


def deploy_workflow(workflow_id: str, route: str) -> str:
    """
    Deploy a workflow synchronously by calling the Celery task function directly
    (i.e. without going through a broker — same code path, no worker needed).

    Builds the engine payload, calls ``deploy()``, records the route mapping
    in MockDB, and returns the engine UUID.
    """
    from ex_core.runtime.tasks import deploy as _celery_deploy

    payload = build_engine_payload(workflow_id, route)  # already includes "route"

    engine_uuid = _celery_deploy(payload)  # direct call → runs synchronously

    db._engine_uuids[workflow_id] = engine_uuid
    db._routes[route] = engine_uuid
    return engine_uuid


def deploy_workflow_async(workflow_id: str, route: str):
    """Dispatch deployment to a Celery worker. Returns AsyncResult."""
    from ex_core.runtime.tasks import deploy as _celery_deploy

    payload = build_engine_payload(workflow_id, route)
    return _celery_deploy.delay(payload)


def run_workflow(route: str, body: dict) -> dict:
    """
    Execute a deployed workflow synchronously by calling the Celery task
    function directly (no broker/worker needed).

    The workflow must be deployed first via deploy_workflow().
    """
    from ex_core.runtime.tasks import http_req as _celery_http_req

    return _celery_http_req(route, body)  # direct call → runs synchronously


def run_workflow_async(route: str, body: dict):
    """Dispatch execution to a Celery worker. Returns AsyncResult."""
    from ex_core.runtime.tasks import http_req as _celery_http_req

    return _celery_http_req.delay(route, body)


def get_engine_uuid(workflow_id: str) -> Optional[str]:
    """Return the engine UUID for a deployed workflow, or None if not deployed."""
    return db._engine_uuids.get(workflow_id)


def get_deployed_routes() -> dict[str, str]:
    """Return a snapshot of route → engine_uuid for all deployed workflows."""
    return dict(db._routes)


# ══════════════════════════════════════════════════════════════════════════════
# Smoke test
# ══════════════════════════════════════════════════════════════════════════════


def main():
    # ── Build workflow ────────────────────────────────────────────────────────
    wf = create_workflow(user_id=1, name="Production Pipeline")
    print("Workflow:", wf)

    n1 = create_node(
        wf.id,
        "http_req",
        config={
            "url": "https://httpbin.org/post",
            "method": "POST",
            "headers": {"Content-Type": "application/json"},
        },
        position_x=0,
        position_y=0,
    )
    n2 = create_node(
        wf.id,
        "transform",
        config={"mapping": {"json": "payload"}},
        position_x=200,
        position_y=0,
    )
    n3 = create_node(
        wf.id,
        "callback",
        config={
            "url": "https://httpbin.org/post",
            "method": "POST",
            "headers": {"Content-Type": "application/json"},
        },
        position_x=400,
        position_y=0,
    )
    print("Nodes:", n1, n2, n3)

    e1 = create_edge(wf.id, n1.id, n2.id)
    e2 = create_edge(wf.id, n2.id, n3.id)
    print("Edges:", e1, e2)

    payload = build_engine_payload(wf.id, "/run/production")
    print("Engine payload:", payload)

    # ── Deploy ────────────────────────────────────────────────────────────────
    route = "/run/production"
    engine_uuid = deploy_workflow_async(wf.id, route)
    print(f"Deployed → engine_uuid={engine_uuid}, route={route}")

    # ── Run ───────────────────────────────────────────────────────────────────
    result = run_workflow_async(route, body={"hello": "world"})
    print("Run result:", result)

    # ── Teardown ──────────────────────────────────────────────────────────────
    delete_workflow(wf.id)
    print("Workflows after delete:", get_all_workflows())


if __name__ == "__main__":
    main()
