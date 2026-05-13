import json
from typing import Any

# ── In-memory store (replace with Redis calls later) ──────────────────────────
_workflows: dict[str, dict] = {}  # workflow_id → process dict
_routes: dict[str, str] = {}  # route string → workflow_id


# ── Public API (same interface a Redis version will expose) ────────────────────


def save_workflow(workflow_id: str, process: dict) -> None:
    _workflows[workflow_id] = process


def load_workflow(workflow_id: str) -> dict | None:
    return _workflows.get(workflow_id)


def deploy_to_http(route: str, workflow_id: str) -> None:
    _routes[route] = workflow_id


def get_workflow_for_route(route: str) -> str | None:
    return _routes.get(route)


def list_routes() -> dict[str, str]:
    """Debug helper — remove or guard behind a feature flag in prod."""
    return dict(_routes)
