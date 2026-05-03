from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import services.dashboard.nodeService as ns

router = APIRouter(prefix="/workflows", tags=["workflows"])


# ── Request schemas ──────────────────────────────────────────────────────────


class WorkflowCreate(BaseModel):
    user_id: int
    name: str


class WorkflowUpdate(BaseModel):
    name: Optional[str] = None
    user_id: Optional[int] = None


# ── Endpoints ────────────────────────────────────────────────────────────────


@router.post("/", status_code=201)
def create_workflow(body: WorkflowCreate):
    """Create a new workflow."""
    return ns.create_workflow(user_id=body.user_id, name=body.name)


@router.get("/")
def get_all_workflows(user_id: Optional[int] = None):
    """Return all workflows, optionally filtered by user_id."""
    return ns.get_all_workflows(user_id=user_id)


@router.get("/{workflow_id}")
def get_workflow(workflow_id: int):
    """Fetch a workflow by ID."""
    wf = ns.get_workflow(workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return wf


@router.patch("/{workflow_id}")
def update_workflow(workflow_id: int, body: WorkflowUpdate):
    """Partially update a workflow's name or user_id."""
    wf = ns.update_workflow(
        workflow_id=workflow_id,
        name=body.name,
        user_id=body.user_id,
    )
    if wf is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return wf


@router.delete("/{workflow_id}")
def delete_workflow(workflow_id: int):
    """Delete a workflow and cascade-delete all its nodes and edges."""
    deleted = ns.delete_workflow(workflow_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return {"deleted": True}
