"""
demo_test.py
────────────
End-to-end smoke test for the unified workflow engine.

Spins up the FastAPI app in-process using httpx.AsyncClient + ASGITransport
(no real server needed), then walks the full call flow:

    1. Create workflow
    2. Create nodes  (http_req → transform → callback)
    3. Create edges
    4. Deploy workflow to a route
    5. Run workflow with a payload
    6. Verify result shape
    7. Cleanup (delete workflow → cascades nodes + edges)

Run with:
    pytest demo_test.py -v
    # or directly:
    python demo_test.py
"""

import asyncio
import sys
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

# ── App import ────────────────────────────────────────────────────────────────
# Adjust the import path to match your project layout.
from main import app

# ── Helpers ───────────────────────────────────────────────────────────────────

BASE = "http://test"


def ok(resp: httpx.Response, expected_status: int = 200) -> dict:
    """Assert status and return parsed JSON."""
    assert resp.status_code == expected_status, (
        f"Expected {expected_status}, got {resp.status_code}\n{resp.text}"
    )
    return resp.json()


# ══════════════════════════════════════════════════════════════════════════════
# Fixtures
# ══════════════════════════════════════════════════════════════════════════════


@pytest.fixture(scope="module")
def client():
    """
    Synchronous TestClient wrapping the FastAPI app.
    Resets nodeService's MockDB before the test module runs so each test
    run starts from a clean state.
    """
    import services.dashboard.nodeService as ns
    from ex_core.runtime import deployed

    # Reset in-memory stores
    ns.db.__init__()
    deployed._workflows.clear()
    deployed._routes.clear()

    with TestClient(app) as c:
        yield c


# ══════════════════════════════════════════════════════════════════════════════
# Tests
# ══════════════════════════════════════════════════════════════════════════════


class TestWorkflowCRUD:
    def test_create_workflow(self, client):
        resp = client.post("/workflows/", json={"user_id": 1, "name": "Test Pipeline"})
        data = ok(resp, 201)
        assert data["name"] == "Test Pipeline"
        assert data["user_id"] == 1
        assert isinstance(data["id"], str)  # UUID string

    def test_get_workflow(self, client):
        # Create then fetch
        created = ok(
            client.post("/workflows/", json={"user_id": 1, "name": "Fetch Me"}), 201
        )
        fetched = ok(client.get(f"/workflows/{created['id']}"))
        assert fetched["id"] == created["id"]
        assert fetched["name"] == "Fetch Me"

    def test_get_all_workflows(self, client):
        resp = ok(client.get("/workflows/"))
        assert isinstance(resp, list)
        assert len(resp) >= 1

    def test_get_all_workflows_filtered_by_user(self, client):
        client.post("/workflows/", json={"user_id": 99, "name": "Other user"})
        resp = ok(client.get("/workflows/", params={"user_id": 99}))
        assert all(w["user_id"] == 99 for w in resp)

    def test_update_workflow(self, client):
        created = ok(
            client.post("/workflows/", json={"user_id": 1, "name": "Old Name"}), 201
        )
        updated = ok(
            client.patch(f"/workflows/{created['id']}", json={"name": "New Name"})
        )
        assert updated["name"] == "New Name"

    def test_get_workflow_not_found(self, client):
        resp = client.get("/workflows/does-not-exist")
        assert resp.status_code == 404

    def test_delete_workflow(self, client):
        created = ok(
            client.post("/workflows/", json={"user_id": 1, "name": "Delete Me"}), 201
        )
        ok(client.delete(f"/workflows/{created['id']}"))
        assert client.get(f"/workflows/{created['id']}").status_code == 404


class TestNodeCRUD:
    @pytest.fixture(autouse=True)
    def workflow(self, client):
        """Fresh workflow for every node test."""
        wf = ok(
            client.post("/workflows/", json={"user_id": 1, "name": "Node Test WF"}), 201
        )
        self.wf_id = wf["id"]

    def test_create_node(self, client):
        resp = client.post(
            "/nodes/",
            json={
                "workflow_id": self.wf_id,
                "node_type": "http_req",
                "config": {"url": "https://httpbin.org/post", "method": "POST"},
                "position_x": 0,
                "position_y": 0,
            },
        )
        data = ok(resp, 201)
        assert data["type"] == "http_req"
        assert data["config"]["url"] == "https://httpbin.org/post"
        assert isinstance(data["id"], str)

    def test_create_node_unknown_workflow(self, client):
        resp = client.post(
            "/nodes/",
            json={
                "workflow_id": "non-existent-uuid",
                "node_type": "transform",
            },
        )
        assert resp.status_code == 404

    def test_get_node(self, client):
        created = ok(
            client.post(
                "/nodes/",
                json={
                    "workflow_id": self.wf_id,
                    "node_type": "transform",
                    "config": {"mapping": {"a": "b"}},
                },
            ),
            201,
        )
        fetched = ok(client.get(f"/nodes/{created['id']}"))
        assert fetched["id"] == created["id"]
        assert fetched["config"] == {"mapping": {"a": "b"}}

    def test_get_nodes_by_workflow(self, client):
        for i in range(3):
            client.post(
                "/nodes/",
                json={
                    "workflow_id": self.wf_id,
                    "node_type": "transform",
                    "config": {},
                },
            )
        nodes = ok(client.get(f"/nodes/workflow/{self.wf_id}"))
        assert len(nodes) >= 3

    def test_update_node(self, client):
        created = ok(
            client.post(
                "/nodes/",
                json={
                    "workflow_id": self.wf_id,
                    "node_type": "transform",
                    "config": {},
                },
            ),
            201,
        )
        updated = ok(
            client.patch(
                f"/nodes/{created['id']}",
                json={
                    "node_type": "filter",
                    "config": {"key": "status", "value": "ok"},
                },
            )
        )
        assert updated["type"] == "filter"
        assert updated["config"]["key"] == "status"

    def test_delete_node(self, client):
        created = ok(
            client.post(
                "/nodes/",
                json={
                    "workflow_id": self.wf_id,
                    "node_type": "callback",
                    "config": {},
                },
            ),
            201,
        )
        ok(client.delete(f"/nodes/{created['id']}"))
        assert client.get(f"/nodes/{created['id']}").status_code == 404


class TestEdgeCRUD:
    @pytest.fixture(autouse=True)
    def workflow_with_nodes(self, client):
        """Fresh workflow + two nodes for every edge test."""
        wf = ok(
            client.post("/workflows/", json={"user_id": 1, "name": "Edge Test WF"}), 201
        )
        self.wf_id = wf["id"]
        n1 = ok(
            client.post(
                "/nodes/",
                json={
                    "workflow_id": self.wf_id,
                    "node_type": "http_req",
                    "config": {},
                },
            ),
            201,
        )
        n2 = ok(
            client.post(
                "/nodes/",
                json={
                    "workflow_id": self.wf_id,
                    "node_type": "transform",
                    "config": {},
                },
            ),
            201,
        )
        self.n1_id = n1["id"]
        self.n2_id = n2["id"]

    def test_create_edge(self, client):
        resp = client.post(
            "/edges/",
            json={
                "workflow_id": self.wf_id,
                "source": self.n1_id,
                "target": self.n2_id,
            },
        )
        data = ok(resp, 201)
        assert data["source"] == self.n1_id
        assert data["target"] == self.n2_id

    def test_duplicate_edge_rejected(self, client):
        payload = {
            "workflow_id": self.wf_id,
            "source": self.n1_id,
            "target": self.n2_id,
        }
        ok(client.post("/edges/", json=payload), 201)
        resp = client.post("/edges/", json=payload)
        assert resp.status_code == 400

    def test_get_edges_by_workflow(self, client):
        client.post(
            "/edges/",
            json={
                "workflow_id": self.wf_id,
                "source": self.n1_id,
                "target": self.n2_id,
            },
        )
        edges = ok(client.get(f"/edges/workflow/{self.wf_id}"))
        assert len(edges) >= 1

    def test_get_edges_for_node_out(self, client):
        client.post(
            "/edges/",
            json={
                "workflow_id": self.wf_id,
                "source": self.n1_id,
                "target": self.n2_id,
            },
        )
        edges = ok(client.get(f"/edges/node/{self.n1_id}", params={"direction": "out"}))
        assert all(e["source"] == self.n1_id for e in edges)

    def test_get_edges_for_node_in(self, client):
        client.post(
            "/edges/",
            json={
                "workflow_id": self.wf_id,
                "source": self.n1_id,
                "target": self.n2_id,
            },
        )
        edges = ok(client.get(f"/edges/node/{self.n2_id}", params={"direction": "in"}))
        assert all(e["target"] == self.n2_id for e in edges)

    def test_update_edge(self, client):
        client.post(
            "/edges/",
            json={
                "workflow_id": self.wf_id,
                "source": self.n1_id,
                "target": self.n2_id,
            },
        )
        updated = ok(
            client.patch(
                "/edges/",
                params={
                    "workflow_id": self.wf_id,
                    "source": self.n1_id,
                    "target": self.n2_id,
                },
                json={"new_out_idx": 2},
            )
        )
        assert updated["out_idx"] == 2

    def test_delete_edge(self, client):
        client.post(
            "/edges/",
            json={
                "workflow_id": self.wf_id,
                "source": self.n1_id,
                "target": self.n2_id,
            },
        )
        ok(
            client.delete(
                "/edges/",
                params={
                    "workflow_id": self.wf_id,
                    "source": self.n1_id,
                    "target": self.n2_id,
                },
            )
        )
        edges = ok(client.get(f"/edges/workflow/{self.wf_id}"))
        assert len(edges) == 0

    def test_direction_validation(self, client):
        resp = client.get(f"/edges/node/{self.n1_id}", params={"direction": "sideways"})
        assert resp.status_code == 400


# ══════════════════════════════════════════════════════════════════════════════
# Full end-to-end: build → deploy → run
# ══════════════════════════════════════════════════════════════════════════════


class TestDeployAndRun:
    """
    Mocks out the actual HTTP calls made by _run_node so the test doesn't
    need a live internet connection.  The mock returns a realistic httpbin-
    shaped response so the transform node has something to rename.
    """

    HTTPBIN_RESPONSE = {
        "json": {"hello": "world"},
        "url": "https://httpbin.org/post",
        "headers": {},
    }

    @pytest.fixture(autouse=True)
    def full_workflow(self, client):
        """
        Build the 3-node workflow used by all deploy/run tests:
            http_req → transform → callback
        """
        # Workflow
        wf = ok(
            client.post("/workflows/", json={"user_id": 1, "name": "E2E Pipeline"}), 201
        )
        self.wf_id = wf["id"]

        # Nodes
        n1 = ok(
            client.post(
                "/nodes/",
                json={
                    "workflow_id": self.wf_id,
                    "node_type": "http_req",
                    "config": {
                        "url": "https://httpbin.org/post",
                        "method": "POST",
                        "headers": {"Content-Type": "application/json"},
                    },
                    "position_x": 0,
                    "position_y": 0,
                },
            ),
            201,
        )

        n2 = ok(
            client.post(
                "/nodes/",
                json={
                    "workflow_id": self.wf_id,
                    "node_type": "transform",
                    "config": {"mapping": {"json": "payload"}},
                    "position_x": 200,
                    "position_y": 0,
                },
            ),
            201,
        )

        n3 = ok(
            client.post(
                "/nodes/",
                json={
                    "workflow_id": self.wf_id,
                    "node_type": "callback",
                    "config": {
                        "url": "https://httpbin.org/post",
                        "method": "POST",
                        "headers": {"Content-Type": "application/json"},
                    },
                    "position_x": 400,
                    "position_y": 0,
                },
            ),
            201,
        )

        # Edges
        ok(
            client.post(
                "/edges/",
                json={
                    "workflow_id": self.wf_id,
                    "source": n1["id"],
                    "target": n2["id"],
                },
            ),
            201,
        )
        ok(
            client.post(
                "/edges/",
                json={
                    "workflow_id": self.wf_id,
                    "source": n2["id"],
                    "target": n3["id"],
                },
            ),
            201,
        )

        self.route = "/run/e2e-test"

    def test_deploy_not_found(self, client):
        resp = client.post("/workflows/no-such-id/deploy", json={"route": "/run/x"})
        assert resp.status_code == 404

    def test_deploy_sync(self, client):
        data = ok(
            client.post(
                f"/workflows/{self.wf_id}/deploy",
                json={
                    "route": self.route,
                    "async_deploy": False,
                },
            )
        )
        assert data["mode"] == "sync"
        assert "engine_uuid" in data
        assert data["route"] == self.route

    def test_get_deploy_info(self, client):
        client.post(f"/workflows/{self.wf_id}/deploy", json={"route": self.route})
        data = ok(client.get(f"/workflows/{self.wf_id}/deploy"))
        assert data["engine_uuid"] is not None

    def test_run_before_deploy_returns_409(self, client):
        # Create a fresh workflow that has never been deployed
        wf = ok(
            client.post("/workflows/", json={"user_id": 1, "name": "Undeployed"}), 201
        )
        resp = client.post(f"/workflows/{wf['id']}/run", json={"body": {}})
        assert resp.status_code == 409

    def test_run_sync(self, client):
        # Deploy first
        client.post(f"/workflows/{self.wf_id}/deploy", json={"route": self.route})

        # Call sequence:
        #   1. http_req  → mock returns HTTPBIN_RESPONSE (has "json" key)
        #   2. transform → renames "json" → "payload" (no HTTP call)
        #   3. callback  → mock receives {"payload": ...} and echoes it back
        #                   as a realistic httpbin response
        def fake_request(*args, **kwargs):
            resp = MagicMock()
            resp.raise_for_status = MagicMock()
            sent_body = kwargs.get("json", {})
            if "payload" in sent_body:
                # callback leg: echo the already-transformed body
                resp.json.return_value = {"json": sent_body}
            else:
                # http_req leg: return the standard httpbin shape
                resp.json.return_value = self.HTTPBIN_RESPONSE
            return resp

        with patch(
            "services.dashboard.nodeService._requests.request", side_effect=fake_request
        ):
            data = ok(
                client.post(
                    f"/workflows/{self.wf_id}/run",
                    json={
                        "body": {"hello": "world"},
                        "async_run": False,
                    },
                )
            )

        # After the callback echoes back, "json" key holds the transformed payload
        result = data["result"]
        assert "json" in result, f"Expected 'json' key in callback echo, got: {result}"
        assert "payload" in result["json"], (
            f"Expected transform's 'payload' key inside callback echo, got: {result['json']}"
        )

    def test_cascade_delete_cleans_up(self, client):
        import services.dashboard.nodeService as ns

        wf_id = self.wf_id
        ok(client.delete(f"/workflows/{wf_id}"))
        # Nodes and edges should be gone
        assert ns.get_nodes_by_workflow(wf_id) == []
        assert ns.get_edges_by_workflow(wf_id) == []
        assert ns.get_workflow(wf_id) is None


# ══════════════════════════════════════════════════════════════════════════════
# Standalone runner (python demo_test.py)
# ══════════════════════════════════════════════════════════════════════════════


def run_standalone():
    """
    Run a quick narrative smoke test without pytest.
    Prints pass/fail for each step so you can run it without any test tooling.
    """
    import services.dashboard.nodeService as ns
    from ex_core.runtime import deployed

    ns.db.__init__()
    deployed._workflows.clear()
    deployed._routes.clear()

    client = TestClient(app)
    passed = 0
    failed = 0

    def check(label: str, condition: bool):
        nonlocal passed, failed
        symbol = "✓" if condition else "✗"
        print(f"  {symbol}  {label}")
        if condition:
            passed += 1
        else:
            failed += 1

    print("\n── Workflow CRUD ─────────────────────────────────────────")
    wf = ok(client.post("/workflows/", json={"user_id": 1, "name": "Smoke Test"}), 201)
    check(
        "create workflow returns UUID id",
        isinstance(wf["id"], str) and len(wf["id"]) == 36,
    )

    updated = ok(client.patch(f"/workflows/{wf['id']}", json={"name": "Updated"}))
    check("update workflow name", updated["name"] == "Updated")

    print("\n── Node CRUD ─────────────────────────────────────────────")
    n1 = ok(
        client.post(
            "/nodes/",
            json={
                "workflow_id": wf["id"],
                "node_type": "http_req",
                "config": {
                    "url": "https://httpbin.org/post",
                    "method": "POST",
                    "headers": {"Content-Type": "application/json"},
                },
            },
        ),
        201,
    )
    check("create http_req node", n1["type"] == "http_req")

    n2 = ok(
        client.post(
            "/nodes/",
            json={
                "workflow_id": wf["id"],
                "node_type": "transform",
                "config": {"mapping": {"json": "payload"}},
            },
        ),
        201,
    )
    check("create transform node", n2["type"] == "transform")

    n3 = ok(
        client.post(
            "/nodes/",
            json={
                "workflow_id": wf["id"],
                "node_type": "callback",
                "config": {
                    "url": "https://httpbin.org/post",
                    "method": "POST",
                    "headers": {"Content-Type": "application/json"},
                },
            },
        ),
        201,
    )
    check("create callback node", n3["type"] == "callback")

    nodes = ok(client.get(f"/nodes/workflow/{wf['id']}"))
    check("get nodes by workflow returns 3", len(nodes) == 3)

    print("\n── Edge CRUD ─────────────────────────────────────────────")
    e1 = ok(
        client.post(
            "/edges/",
            json={
                "workflow_id": wf["id"],
                "source": n1["id"],
                "target": n2["id"],
            },
        ),
        201,
    )
    check("create edge n1→n2", e1["source"] == n1["id"] and e1["target"] == n2["id"])

    e2 = ok(
        client.post(
            "/edges/",
            json={
                "workflow_id": wf["id"],
                "source": n2["id"],
                "target": n3["id"],
            },
        ),
        201,
    )
    check("create edge n2→n3", e2["source"] == n2["id"])

    dup = client.post(
        "/edges/",
        json={
            "workflow_id": wf["id"],
            "source": n1["id"],
            "target": n2["id"],
        },
    )
    check("duplicate edge rejected (400)", dup.status_code == 400)

    print("\n── Deploy ────────────────────────────────────────────────")
    deploy_data = ok(
        client.post(
            f"/workflows/{wf['id']}/deploy",
            json={
                "route": "/run/smoke",
                "async_deploy": False,
            },
        )
    )
    check("deploy returns engine_uuid", "engine_uuid" in deploy_data)
    check("deploy returns route", deploy_data["route"] == "/run/smoke")

    deploy_info = ok(client.get(f"/workflows/{wf['id']}/deploy"))
    check("get deploy info not null", deploy_info["engine_uuid"] is not None)

    print("\n── Run ───────────────────────────────────────────────────")
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "json": {"hello": "world"},
        "url": "https://httpbin.org/post",
        "headers": {},
    }
    mock_resp.raise_for_status = MagicMock()

    with patch(
        "services.dashboard.nodeService._requests.request", return_value=mock_resp
    ):
        run_data = ok(
            client.post(
                f"/workflows/{wf['id']}/run",
                json={
                    "body": {"hello": "world"},
                    "async_run": False,
                },
            )
        )
    check("run returns result dict", "result" in run_data)
    check("transform renamed json→payload", "payload" in run_data["result"])

    print("\n── Cleanup ───────────────────────────────────────────────")
    ok(client.delete(f"/workflows/{wf['id']}"))
    check(
        "workflow deleted (404)",
        client.get(f"/workflows/{wf['id']}").status_code == 404,
    )
    check("nodes cascade-deleted", ns.get_nodes_by_workflow(wf["id"]) == [])
    check("edges cascade-deleted", ns.get_edges_by_workflow(wf["id"]) == [])

    print(f"\n{'─' * 50}")
    print(f"  {passed} passed  |  {failed} failed")
    print(f"{'─' * 50}\n")
    return failed == 0


if __name__ == "__main__":
    success = run_standalone()
    sys.exit(0 if success else 1)
