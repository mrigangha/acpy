from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import services.dashboard.nodeService as ns

router = APIRouter(prefix="/edges", tags=["edges"])


# ── Request schemas ──────────────────────────────────────────────────────────


class EdgeCreate(BaseModel):
    workflow_id: int
    from_id: int
    to_id: int
    out_idx: int = 0
    in_idx: int = 0


class EdgeUpdate(BaseModel):
    new_out_idx: Optional[int] = None
    new_in_idx: Optional[int] = None


# ── Endpoints ────────────────────────────────────────────────────────────────


@router.post("/", status_code=201)
def create_edge(body: EdgeCreate):
    """Create an edge between two nodes in a workflow."""
    edge = ns.create_edge(
        workflow_id=body.workflow_id,
        from_id=body.from_id,
        to_id=body.to_id,
        out_idx=body.out_idx,
        in_idx=body.in_idx,
    )
    if edge is None:
        raise HTTPException(
            status_code=400,
            detail="Edge could not be created. Workflow/nodes may not exist or edge already exists.",
        )
    return edge


@router.get("/workflow/{workflow_id}")
def get_edges_by_workflow(workflow_id: int):
    """Return all edges for a given workflow."""
    return ns.get_edges_by_workflow(workflow_id)


@router.get("/node/{node_id}")
def get_edges_for_node(node_id: int, direction: str = "both"):
    """
    Return edges connected to a node.
    Query param direction: 'in' | 'out' | 'both'
    """
    if direction not in ("in", "out", "both"):
        raise HTTPException(
            status_code=400, detail="direction must be 'in', 'out', or 'both'"
        )
    return ns.get_edges_for_node(node_id, direction=direction)


@router.patch("/")
def update_edge(workflow_id: int, from_id: int, to_id: int, body: EdgeUpdate):
    """Update out_idx / in_idx on an edge identified by its composite key."""
    edge = ns.update_edge(
        workflow_id=workflow_id,
        from_id=from_id,
        to_id=to_id,
        new_out_idx=body.new_out_idx,
        new_in_idx=body.new_in_idx,
    )
    if edge is None:
        raise HTTPException(status_code=404, detail="Edge not found")
    return edge


@router.delete("/")
def delete_edge(workflow_id: int, from_id: int, to_id: int):
    """Delete an edge by composite key (workflow_id, from_id, to_id)."""
    deleted = ns.delete_edge(workflow_id=workflow_id, from_id=from_id, to_id=to_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Edge not found")
    return {"deleted": True}
