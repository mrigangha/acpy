"""
demo_runner.py  —  standalone script that deploys a workflow and fires it.

Run after the Celery worker is up:
    celery -A ex_core.runtime.celery_app worker --loglevel=info
    python -m ex_core.runtime.demo_runner
"""

from ex_core.runtime.tasks import deploy, http_req

# ── Demo workflow ─────────────────────────────────────────────────────────────
#
#   node_1 (http_req)  →  node_2 (transform)  →  node_3 (callback)
#
#   * "route" is required — the http_req task looks up workflows by route.
#   * node IDs are strings; edges use "source"/"target" (not integer indices).
#   * A missing "id" on a node is auto-filled by deploy(), but be explicit here.
#
demo_workflow = {
    "route": "/run/demo",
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
                # rename "json" (httpbin echo key) → "payload"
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

if __name__ == "__main__":
    # 1. Deploy — persists the workflow and binds it to the route.
    deploy_task = deploy.delay(demo_workflow)
    print(f"Deploy task ID : {deploy_task.id}")
    workflow_id = deploy_task.get(timeout=10)
    print(f"Workflow ID    : {workflow_id}")

    # 2. Execute — look up the route, run the DAG, return the final payload.
    run_task = http_req.delay("/run/demo", {"hello": "world"})
    print(f"Run task ID    : {run_task.id}")
    result = run_task.get(timeout=30)
    print(f"Result         : {result}")
