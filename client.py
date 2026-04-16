import asyncio
import json

import websockets

URI = "ws://localhost:8765"


async def client():
    async with websockets.connect(URI) as ws:
        print("Connected to server")

        # 1. receive your assigned client_id
        response = await ws.recv()
        data = json.loads(response)
        client_id = data.get("client_id")
        print(f"My ID: {client_id}")

        # 2. listen + send simultaneously
        async def receive():
            try:
                async for message in ws:
                    print("Received:", message)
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
