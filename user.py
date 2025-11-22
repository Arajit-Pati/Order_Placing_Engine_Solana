import requests
import websocket
import json
import time

ENGINE_URL = "http://localhost:8000/place-order"
WS_URL = "ws://localhost:8000/order-updates"

def place_market_order(base_token, quote_token, amount, side):
    payload = {
        "type": "market",
        "base": base_token,
        "quote": quote_token,
        "amount": amount,
        "side": side
    }

    # Step 1 — Send order to engine
    response = requests.post(ENGINE_URL, json=payload)
    data = response.json()

    order_id = data["order_id"]
    print(f"Order created with ID: {order_id}")

    # Step 2 — Create a WebSocket client to listen for updates
    def on_open(ws):
        sub_msg = json.dumps({"subscribe": order_id})
        ws.send(sub_msg)
        print("Subscribed for updates.")

    def on_message(ws, message):
        update = json.loads(message)
        
        if update.get("order_id") != order_id:
            return

        print(f"[{update['status']}]: {update.get('details', '')}")

        if update["status"] in ["CONFIRMED", "FAILED"]:
            ws.close()

    ws = websocket.WebSocketApp(
        WS_URL,
        on_open=on_open,
        on_message=on_message
    )

    # Step 3 — Start WS loop
    ws.run_forever()

    return order_id

# User-side call:
if __name__ == '__main__':
    amount = input("Enter amount(SOL): ")
    side = input("Buy/Sell: ").lower()

    place_market_order("USDC", "SOL", amount, side)