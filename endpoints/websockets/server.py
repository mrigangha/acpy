import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()
clients: dict[str, WebSocket] = {}
offline_queue: dict[str, list[str]] = {}


@router.websocket("/ws")
async def websocket_handler(ws: WebSocket):
    await ws.accept()
    client_id = None

    await ws.send_text(
        json.dumps({"type": "welcome", "message": "Give us your credentials"})
    )

    credentials = await ws.receive_json()
    client_id = credentials.get("client_id")

    if not client_id:
        await ws.send_text(json.dumps({"error": "client_id is required"}))
        await ws.close()
        return

    if client_id in clients:
        await ws.send_text(json.dumps({"error": "client_id already taken"}))
        await ws.close()
        return

    clients[client_id] = ws
    await ws.send_text(json.dumps({"type": "registered", "client_id": client_id}))

    if client_id in offline_queue:
        for msg in offline_queue.pop(client_id):
            await ws.send_text(msg)

    try:
        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await ws.send_text(json.dumps({"error": "invalid JSON"}))
                continue

            if "type" not in data:
                await ws.send_text(json.dumps({"error": "missing 'type' field"}))
                continue

            if data["type"] == "send_to":
                target_id = data.get("target")
                msg = data.get("message")
                if not target_id or not msg:
                    await ws.send_text(
                        json.dumps({"error": "missing 'target' or 'message'"})
                    )
                    continue

                target_ws = clients.get(target_id)
                if target_ws:
                    # Fix 2: handle broken socket — evict and queue if send fails
                    try:
                        await target_ws.send_text(
                            json.dumps({"from": client_id, "message": msg})
                        )
                    except Exception:
                        clients.pop(target_id, None)
                        offline_queue.setdefault(target_id, []).append(
                            json.dumps({"from": client_id, "message": msg})
                        )
                        await ws.send_text(
                            json.dumps(
                                {
                                    "info": f"'{target_id}' disconnected unexpectedly, message queued"
                                }
                            )
                        )
                else:
                    # Target is not connected — queue for later
                    offline_queue.setdefault(target_id, []).append(
                        json.dumps({"from": client_id, "message": msg})
                    )
                    await ws.send_text(
                        json.dumps(
                            {"info": f"'{target_id}' is offline, message queued"}
                        )
                    )

    except WebSocketDisconnect:
        pass
    finally:
        if client_id:
            clients.pop(client_id, None)
            print(f"Disconnected: {client_id}")
