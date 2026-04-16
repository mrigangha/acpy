import asyncio
import json
import uuid

import websockets

clients = {}  # client_id -> websocket


async def handler(ws):
    # 1. assign unique ID
    client_id = str(uuid.uuid4())
    clients[client_id] = ws
    print(f"Connected: {client_id}")

    # send the client its ID
    await ws.send(json.dumps({"type": "welcome", "client_id": client_id}))

    try:
        async for message in ws:
            try:
                data = json.loads(message)
            except json.JSONDecodeError:
                await ws.send(json.dumps({"error": "invalid JSON"}))
                continue

            if "type" not in data:
                await ws.send(json.dumps({"error": "missing 'type' field"}))
                continue

            if data["type"] == "send_to":
                target_id = data.get("target")
                msg = data.get("message")

                if not target_id or not msg:
                    await ws.send(
                        json.dumps({"error": "missing 'target' or 'message'"})
                    )
                    continue

                target_ws = clients.get(target_id)
                if target_ws:
                    await target_ws.send(
                        json.dumps({"from": client_id, "message": msg})
                    )
                else:
                    await ws.send(json.dumps({"error": "target not found"}))

    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        # 2. cleanup
        del clients[client_id]
        print(f"Disconnected: {client_id}")


async def main():
    async with websockets.serve(handler, "localhost", 8765):
        print("Server running on ws://localhost:8765")
        await asyncio.Future()


asyncio.run(main())
