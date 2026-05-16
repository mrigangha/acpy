from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import services.dashboard.nodeService as ns

router = APIRouter(prefix="/nodes", tags=["nodes"])


# ── Request schemas ───────────────────────────────────────────────────────────


class NodeCreate(BaseModel):
    workflow_id: str
    node_type: str
    config: dict = {}
    position_x: int = 0
    position_y: int = 0


class NodeUpdate(BaseModel):
    node_type: Optional[str] = None
    config: Optional[dict] = None
    position_x: Optional[int] = None
    position_y: Optional[int] = None


# ── Endpoints ─────────────────────────────────────────────────────────────────


@router.post("/", status_code=201)
def create_node(body: NodeCreate):
    """Create a node inside an existing workflow."""
    node = ns.create_node(
        workflow_id=body.workflow_id,
        node_type=body.node_type,
        config=body.config,
        position_x=body.position_x,
        position_y=body.position_y,
    )
    if node is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return node


@router.get("/{node_id}")
def get_node(node_id: str):
    """Fetch a single node by ID."""
    node = ns.get_node(node_id)
    if node is None:
        raise HTTPException(status_code=404, detail="Node not found")
    return node


@router.get("/workflow/{workflow_id}")
def get_nodes_by_workflow(workflow_id: str):
    """Return all nodes belonging to a workflow."""
    return ns.get_nodes_by_workflow(workflow_id)


@router.patch("/{node_id}")
def update_node(node_id: str, body: NodeUpdate):
    """Partially update a node's fields."""
    node = ns.update_node(
        node_id=node_id,
        node_type=body.node_type,
        config=body.config,
        position_x=body.position_x,
        position_y=body.position_y,
    )
    if node is None:
        raise HTTPException(status_code=404, detail="Node not found")
    return node


@router.delete("/{node_id}")
def delete_node(node_id: str):
    """Delete a node and all its connected edges."""
    if not ns.delete_node(node_id):
        raise HTTPException(status_code=404, detail="Node not found")
    return {"deleted": True}
