import json

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from endpoints.v1.dashboard import edgeRouter, nodeRouter, workflowRouter
from endpoints.websockets import server

app = FastAPI()


app.include_router(server.router)
app.include_router(nodeRouter.router)
app.include_router(edgeRouter.router)
app.include_router(workflowRouter.router)
