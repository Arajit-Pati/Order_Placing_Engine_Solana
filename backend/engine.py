from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import uuid
import asyncio

from order_executor import select_best_route, create_transaction, send_transaction_to_network, get_transaction_status

app = FastAPI()

# ------------------------------------------------------------
# In-memory database
# ------------------------------------------------------------

orders = {}              # order_id → order details
ws_subscriptions = {}    # order_id → list of WebSocket connections


# ------------------------------------------------------------
# Request model for POST /place-order
# ------------------------------------------------------------

class OrderRequest(BaseModel):
    type: str
    base: str
    quote: str
    amount: float
    side: str


# ------------------------------------------------------------
# POST: create order and return order_id
# ------------------------------------------------------------

@app.post("/place-order")
async def place_order(order: OrderRequest):

    # For testing/debugging: always return predictable ID
    # Later you can replace with uuid4()
    order_id = str(uuid.uuid4())

    # Store order
    orders[order_id] = dict(order)

    return JSONResponse({"order_id": order_id})


# ------------------------------------------------------------
# WebSocket endpoint to receive order updates
# ------------------------------------------------------------

@app.websocket("/order-updates")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()

    try:
        # Expecting:  {"subscribe": "<order_id>"}
        message = await websocket.receive_text()
        data = eval(message)  # ok for debugging; replace with json.loads later

        order_id = data.get("subscribe")

        if order_id is None:
            await websocket.send_json({
                "error": "Missing order_id in subscription"
            })
            await websocket.close()
            return

        # Register this websocket connection
        ws_subscriptions.setdefault(order_id, []).append(websocket)

        # process order
        await process_order(order_id)
    
    except WebSocketDisconnect:
        print(f"Websocket disconnected for {order_id}")


# ------------------------------------------------------------
# ASYNC WORKER
# ------------------------------------------------------------

async def process_order(order_id: str):
    """
    THIS WORKER IS CURRENTLY NOT CALLED.
    This function should eventually:
    1. Update order status to ORDER_RECEIVED
    2. Broadcast update on WebSocket
    3. Route to a DEX
    4. Execute the swap (real devnet OR mock)
    5. Broadcast intermediate states (ORDER_SUBMITTED, etc.)
    6. Finally update status to ORDER_FILLED or ORDER_FAILED
    7. Push final message via WebSocket
    """
    od = orders[order_id]

    # Example of how you'd push updates (not executed now):
    await broadcast(order_id, "PENDING", "Order stored")

    # Simulate async delays/steps:
    await asyncio.sleep(1)
    route = await select_best_route(od)
    await broadcast(order_id, "ROUTING", f"Routing to {route['selected_dex']}")

    await asyncio.sleep(1)
    tx = await create_transaction(od, route)
    await broadcast(order_id, "BUILDING")

    await asyncio.sleep(1)
    tx = await send_transaction_to_network(tx)
    await broadcast(order_id, "SUBMITTED", f"recieved slot: {tx['rpc_response']['slot']}")

    await asyncio.sleep(1)
    try:
        tx = await get_transaction_status(tx)
        await broadcast(order_id, "CONFIRMED", f"txHash: {tx['signature']}")
    except:
        await broadcast(order_id, "FAILED") #TODO: include error

# ------------------------------------------------------------
# Helper: Broadcast update to all subscribers
# ------------------------------------------------------------

async def broadcast(order_id: str, status: str, details: str = ""):
    """Send status updates to all WebSocket clients subscribed to this order."""
    if order_id not in ws_subscriptions:
        return

    dead_sockets = []

    for ws in ws_subscriptions[order_id]:
        try:
            await ws.send_json({
                "order_id": order_id,
                "status": status,
                "details": details
            })
        except WebSocketDisconnect:
            dead_sockets.append(ws)

    # Remove dead sockets
    for ws in dead_sockets:
        ws_subscriptions[order_id].remove(ws)
