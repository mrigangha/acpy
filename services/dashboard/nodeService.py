from copy import deepcopy
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Workflow:
    id: int
    user_id: int
    name: str
    config: dict = {}


@dataclass
class Node:
    id: int
    type: str
    position_x: int
    position_y: int
    inp: list = field(default_factory=list)
    out: list = field(default_factory=list)
    workflow_id: int = 0


@dataclass
class Edge:
    workflow_id: int
    from_id: int
    to_id: int
    out_idx: int
    in_idx: int


class MockDB:
    def __init__(self):
        self._workflows: dict[int, Workflow] = {}
        self._nodes: dict[int, Node] = {}
        self._edges: list[Edge] = []
        self._workflow_id_counter = 1
        self._node_id_counter = 1

    def _next_workflow_id(self) -> int:
        _id = self._workflow_id_counter
        self._workflow_id_counter += 1
        return _id

    def _next_node_id(self) -> int:
        _id = self._node_id_counter
        self._node_id_counter += 1
        return _id


db = MockDB()


def create_workflow(user_id: int, name: str) -> Workflow:
    """Create and persist a new workflow."""
    wf = Workflow(
        id=db._next_workflow_id(),
        user_id=user_id,
        name=name,
    )
    db._workflows[wf.id] = wf
    return deepcopy(wf)


def get_workflow(workflow_id: int) -> Optional[Workflow]:
    """Fetch a workflow by ID. Returns None if not found."""
    wf = db._workflows.get(workflow_id)
    return deepcopy(wf) if wf else None


def get_all_workflows(user_id: Optional[int] = None) -> list[Workflow]:
    """Return all workflows, optionally filtered by user_id."""
    workflows = db._workflows.values()
    if user_id is not None:
        workflows = [w for w in workflows if w.user_id == user_id]
    return [deepcopy(w) for w in workflows]


def update_workflow(
    workflow_id: int, name: Optional[str] = None, user_id: Optional[int] = None
) -> Optional[Workflow]:
    """Update a workflow's fields. Returns updated workflow or None if not found."""
    wf = db._workflows.get(workflow_id)
    if wf is None:
        return None
    if name is not None:
        wf.name = name
    if user_id is not None:
        wf.user_id = user_id
    return deepcopy(wf)


def delete_workflow(workflow_id: int) -> bool:
    """
    Delete a workflow and cascade-delete all its nodes and edges.
    Returns True if deleted, False if not found.
    """
    if workflow_id not in db._workflows:
        return False
    del db._workflows[workflow_id]
    # Cascade: remove nodes belonging to this workflow
    orphan_node_ids = [
        nid for nid, n in db._nodes.items() if n.workflow_id == workflow_id
    ]
    for nid in orphan_node_ids:
        del db._nodes[nid]
    # Cascade: remove edges belonging to this workflow
    db._edges = [e for e in db._edges if e.workflow_id != workflow_id]
    return True


def create_node(
    workflow_id: int,
    node_type: str,
    position_x: int = 0,
    position_y: int = 0,
    inp: Optional[list] = None,
    out: Optional[list] = None,
) -> Optional[Node]:
    """Create and persist a node. Returns None if workflow doesn't exist."""
    if workflow_id not in db._workflows:
        return None
    node = Node(
        id=db._next_node_id(),
        type=node_type,
        position_x=position_x,
        position_y=position_y,
        inp=inp or [],
        out=out or [],
        workflow_id=workflow_id,
    )
    db._nodes[node.id] = node
    return deepcopy(node)


def get_node(node_id: int) -> Optional[Node]:
    """Fetch a node by ID. Returns None if not found."""
    node = db._nodes.get(node_id)
    return deepcopy(node) if node else None


def get_nodes_by_workflow(workflow_id: int) -> list[Node]:
    """Return all nodes belonging to a given workflow."""
    return [deepcopy(n) for n in db._nodes.values() if n.workflow_id == workflow_id]


def update_node(
    node_id: int,
    node_type: Optional[str] = None,
    position_x: Optional[int] = None,
    position_y: Optional[int] = None,
    inp: Optional[list] = None,
    out: Optional[list] = None,
) -> Optional[Node]:
    """Update node fields. Returns updated node or None if not found."""
    node = db._nodes.get(node_id)
    if node is None:
        return None
    if node_type is not None:
        node.type = node_type
    if position_x is not None:
        node.position_x = position_x
    if position_y is not None:
        node.position_y = position_y
    if inp is not None:
        node.inp = inp
    if out is not None:
        node.out = out
    return deepcopy(node)


def delete_node(node_id: int) -> bool:
    """
    Delete a node and all edges connected to it.
    Returns True if deleted, False if not found.
    """
    if node_id not in db._nodes:
        return False
    del db._nodes[node_id]
    # Remove any edges that reference this node
    db._edges = [e for e in db._edges if e.from_id != node_id and e.to_id != node_id]
    return True


def create_edge(
    workflow_id: int, from_id: int, to_id: int, out_idx: int = 0, in_idx: int = 0
) -> Optional[Edge]:
    """
    Create and persist an edge.
    Returns None if the workflow or either node doesn't exist,
    or if the edge already exists (duplicate guard).
    """
    if workflow_id not in db._workflows:
        return None
    if from_id not in db._nodes or to_id not in db._nodes:
        return None
    # Duplicate guard
    for e in db._edges:
        if (
            e.workflow_id == workflow_id
            and e.from_id == from_id
            and e.to_id == to_id
            and e.out_idx == out_idx
            and e.in_idx == in_idx
        ):
            return None
    edge = Edge(
        workflow_id=workflow_id,
        from_id=from_id,
        to_id=to_id,
        out_idx=out_idx,
        in_idx=in_idx,
    )
    db._edges.append(edge)
    return deepcopy(edge)


def get_edges_by_workflow(workflow_id: int) -> list[Edge]:
    """Return all edges for a given workflow."""
    return [deepcopy(e) for e in db._edges if e.workflow_id == workflow_id]


def get_edges_for_node(node_id: int, direction: str = "both") -> list[Edge]:
    """
    Fetch edges connected to a node.
    direction: 'in' (incoming), 'out' (outgoing), or 'both'.
    """
    result = []
    for e in db._edges:
        if direction in ("out", "both") and e.from_id == node_id:
            result.append(deepcopy(e))
        elif direction in ("in", "both") and e.to_id == node_id:
            result.append(deepcopy(e))
    return result


def update_edge(
    workflow_id: int,
    from_id: int,
    to_id: int,
    new_out_idx: Optional[int] = None,
    new_in_idx: Optional[int] = None,
) -> Optional[Edge]:
    """
    Update out_idx / in_idx on an edge identified by its composite key.
    Returns the updated edge or None if not found.
    """
    for edge in db._edges:
        if (
            edge.workflow_id == workflow_id
            and edge.from_id == from_id
            and edge.to_id == to_id
        ):
            if new_out_idx is not None:
                edge.out_idx = new_out_idx
            if new_in_idx is not None:
                edge.in_idx = new_in_idx
            return deepcopy(edge)
    return None


def delete_edge(workflow_id: int, from_id: int, to_id: int) -> bool:
    """
    Delete an edge by its composite key (workflow_id, from_id, to_id).
    Returns True if deleted, False if not found.
    """
    before = len(db._edges)
    db._edges = [
        e
        for e in db._edges
        if not (
            e.workflow_id == workflow_id and e.from_id == from_id and e.to_id == to_id
        )
    ]
    return len(db._edges) < before


def main():
    # Workflows
    wf1 = create_workflow(user_id=1, name="My Pipeline")
    wf2 = create_workflow(user_id=1, name="Draft Flow")
    print("Created workflows:", wf1, wf2)

    updated = update_workflow(wf1.id, name="Production Pipeline")
    print("Updated workflow:", updated)

    # Nodes
    n1 = create_node(wf1.id, "start", 0, 30)
    n2 = create_node(wf1.id, "transform", 100, 0)
    n3 = create_node(wf1.id, "end", 200, 0)
    print("Created nodes:", n1, n2, n3)

    update_node(n2.id, position_x=150, node_type="filter")
    print("Updated node:", get_node(n2.id))

    # Edges
    e1 = create_edge(wf1.id, n1.id, n2.id, out_idx=0, in_idx=0)
    e2 = create_edge(wf1.id, n2.id, n3.id, out_idx=0, in_idx=0)
    print("Created edges:", e1, e2)

    print("Edges in workflow:", get_edges_by_workflow(wf1.id))
    print("Edges for n2 (both):", get_edges_for_node(n2.id))

    update_edge(wf1.id, n1.id, n2.id, new_out_idx=1)
    print("Updated edge:", get_edges_by_workflow(wf1.id)[0])

    # Deletes
    delete_edge(wf1.id, n1.id, n2.id)
    print("After deleting edge:", get_edges_by_workflow(wf1.id))

    delete_node(n2.id)
    print("Nodes after deleting n2:", get_nodes_by_workflow(wf1.id))

    delete_workflow(wf1.id)
    print("Workflows after delete:", get_all_workflows())
