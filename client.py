import asyncio
import json

import websockets

URI = "ws://localhost:8000/ws"


async def client():
    async with websockets.connect(URI) as ws:
        print("Connected to server")

        # 1. Receive welcome message
        response = await ws.recv()
        data = json.loads(response)
        print(f"Server: {data.get('message')}")

        # 2. Client chooses its own ID and sends credentials
        client_id = input("Choose your client ID: ").strip()
        await ws.send(json.dumps({"client_id": client_id}))

        # 3. Wait for registration confirmation (or error)
        response = await ws.recv()
        data = json.loads(response)
        if "error" in data:
            print(f"Registration failed: {data['error']}")
            return
        print(f"Registered as: {data.get('client_id')}")

        # 4. Flush any queued messages that arrive right after registration
        # (server sends these immediately, before we enter the receive loop)

        async def receive():
            try:
                async for raw in ws:
                    data = json.loads(raw)

                    if "from" in data:
                        # A message from another client
                        print(f"\n[{data['from']}]: {data['message']}")

                    elif "info" in data:
                        # e.g. "target is offline, message queued"
                        print(f"\n[info]: {data['info']}")

                    elif "error" in data:
                        # e.g. "target not found"
                        print(f"\n[error]: {data['error']}")

                    else:
                        # Fallback for unknown message shapes
                        print(f"\n[server]: {data}")

            except websockets.exceptions.ConnectionClosed:
                print("Connection closed")

        async def send():
            while True:
                target = await asyncio.to_thread(input, "Send to (client_id): ")
                msg = await asyncio.to_thread(input, "Message: ")
                payload = {"type": "send_to", "target": target, "message": msg}
                await ws.send(json.dumps(payload))

        await asyncio.gather(receive(), send())


asyncio.run(client())
