from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import services.dashboard.nodeService as ns

router = APIRouter(prefix="/workflows", tags=["workflows"])


# ── Request schemas ───────────────────────────────────────────────────────────


class WorkflowCreate(BaseModel):
    user_id: int
    name: str
    config: dict = {}


class WorkflowUpdate(BaseModel):
    name: Optional[str] = None
    user_id: Optional[int] = None
    config: Optional[dict] = None


class WorkflowDeploy(BaseModel):
    route: str  # e.g. "/run/my-pipeline"
    async_deploy: bool = False  # True → dispatch to Celery worker


class WorkflowRun(BaseModel):
    body: dict = {}
    async_run: bool = False  # True → fire-and-forget via Celery


# ── CRUD endpoints ────────────────────────────────────────────────────────────


@router.post("/", status_code=201)
def create_workflow(body: WorkflowCreate):
    """Create a new workflow."""
    return ns.create_workflow(user_id=body.user_id, name=body.name, config=body.config)


@router.get("/")
def get_all_workflows(user_id: Optional[int] = None):
    """Return all workflows, optionally filtered by user_id."""
    return ns.get_all_workflows(user_id=user_id)


@router.get("/{workflow_id}")
def get_workflow(workflow_id: str):
    """Fetch a workflow by ID."""
    wf = ns.get_workflow(workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return wf


@router.patch("/{workflow_id}")
def update_workflow(workflow_id: str, body: WorkflowUpdate):
    """Partially update a workflow's fields."""
    wf = ns.update_workflow(
        workflow_id=workflow_id,
        name=body.name,
        user_id=body.user_id,
        config=body.config,
    )
    if wf is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return wf


@router.delete("/{workflow_id}")
def delete_workflow(workflow_id: str):
    """Delete a workflow and cascade-delete all its nodes and edges."""
    if not ns.delete_workflow(workflow_id):
        raise HTTPException(status_code=404, detail="Workflow not found")
    return {"deleted": True}


# ── Deploy / run endpoints ────────────────────────────────────────────────────


@router.post("/{workflow_id}/deploy")
def deploy_workflow(workflow_id: str, body: WorkflowDeploy):
    """
    Convert the workflow's nodes + edges into engine format and register it
    at the given route.

    Returns the engine UUID (sync) or a Celery task_id (async_deploy=true).
    """
    if ns.get_workflow(workflow_id) is None:
        raise HTTPException(status_code=404, detail="Workflow not found")

    if body.async_deploy:
        task = ns.deploy_workflow_async(workflow_id, body.route)
        return {"task_id": task.id, "route": body.route, "mode": "async"}

    try:
        engine_uuid = ns.deploy_workflow(workflow_id, body.route)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {"engine_uuid": engine_uuid, "route": body.route, "mode": "sync"}


@router.get("/{workflow_id}/deploy")
def get_deploy_info(workflow_id: str):
    """Return the engine UUID for a deployed workflow, or null if not yet deployed."""
    if ns.get_workflow(workflow_id) is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return {"engine_uuid": ns.get_engine_uuid(workflow_id)}


@router.post("/{workflow_id}/run")
def run_workflow(workflow_id: str, body: WorkflowRun):
    """
    Execute a deployed workflow with the given body payload.
    The workflow must already be deployed (POST /{workflow_id}/deploy first).

    Returns the final payload (sync) or a Celery task_id (async_run=true).
    """
    engine_uuid = ns.get_engine_uuid(workflow_id)
    if engine_uuid is None:
        raise HTTPException(
            status_code=409,
            detail="Workflow is not deployed. Call POST /{workflow_id}/deploy first.",
        )

    # Reverse-lookup the route for this engine UUID
    route = next(
        (r for r, uid in ns.get_deployed_routes().items() if uid == engine_uuid),
        None,
    )
    if route is None:
        raise HTTPException(
            status_code=500, detail="Route not found for deployed workflow"
        )

    if body.async_run:
        task = ns.run_workflow_async(route, body.body)
        return {"task_id": task.id, "mode": "async"}

    try:
        result = ns.run_workflow(route, body.body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Execution error: {exc}")

    return {"result": result}
