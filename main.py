import asyncio
import json
import random
import time
import urllib.parse
from dataclasses import asdict
from typing import TypedDict

import websockets

from broker import gen_order_id, execute_market_order, update_tick, place_limit_order, place_stop_order, cxl_order, \
    modify_order, get_orders_by_trader, oco_two_orders
from dfeed import gen_tick_stream, generate_candle, BrokerOrder


class Holdings(TypedDict):
    qty: int
    avg_fill: float


class User(TypedDict):
    holdings: Holdings
    cash: float
    available_margin: float


authenticated_clients = {}

# this dict is a remnant of my feeble attempt at implementing a PNL tracker
users: dict[str, User] = {
    "FFSSUIX4ESZ77": {
        "holdings": {
            "qty": 0,
            "avg_fill": 0.000
        },
        "cash": 100000,
        "available_margin": 100000
    }
}

candles = []
current_price = 2000


def gen_ob_histogram(order_book):
    """
    Generates a histogram of the order book.
    :param order_book: List of Order objects.
    :return: Dictionary with price levels as keys and total quantity at that level as values.
    """
    histogram = {}
    for order in order_book:
        price = order.price
        quantity = abs(order.quantity)
        if price in histogram:
            histogram[price] += quantity
        else:
            histogram[price] = quantity
    return histogram


async def tick_stream():
    global current_price, authenticated_clients
    while True:
        timestamp = time.time()
        current_candle = generate_candle(current_price, time.time())
        current_price = current_candle.close + round(random.uniform(-3, 3))
        candles.append(current_candle)

        ticks_list = gen_tick_stream(current_candle)
        wait_time = 60 / len(ticks_list)

        for (index, tick) in enumerate(ticks_list):

            tick_price = tick["price"]
            order_book = tick["order_book"]

            # only broadcast the tick data to authenticated clients
            if authenticated_clients:
                websockets.broadcast(authenticated_clients.values(), json.dumps({
                    "type": "tick",
                    "price": tick_price,
                    "timestamp": timestamp
                }))
                websockets.broadcast(authenticated_clients.values(), json.dumps({
                    "type": "orders",
                    "orders": [
                        {"price": order.price, "quantity": order.quantity}
                        for order in order_book
                    ]
                }))

            executions, cancellations = update_tick(tick_price, order_book)
            # if there are any executions, send them to the correct client
            if executions:
                for trader_id, trader_executions in executions.items():
                    if trader_id in authenticated_clients:
                        websocket = authenticated_clients[trader_id]
                        for execution in trader_executions:
                            await websocket.send(json.dumps(execution))

            if cancellations:
                for trader_id, trader_cancellations in cancellations.items():
                    if trader_id in authenticated_clients:
                        websocket = authenticated_clients[trader_id]
                        for cancellation in trader_cancellations:
                            await websocket.send(json.dumps(cancellation))

            await asyncio.sleep(wait_time)

async def main():
    global current_price
    print("[#] Initializing market data...")
    for i in range(1000):
        timestamp = time.time() - (1000 - i) * 60
        candle = generate_candle(current_price, timestamp)
        candles.append(candle)
        current_price = candle.close + round(random.uniform(-2, 2))

    print("✅ Market data initialized.")
    print("[#] Starting WebSocket server...")
    print("✅ axFeed WebSocket server started at ws://localhost:8765")

    market_server = websockets.serve(handle_client, "localhost", 8765)

    async with market_server:
        await tick_stream()  # runs forever


async def handle_client(websocket):
    parsed = urllib.parse.urlparse(websocket.request.path)
    params = urllib.parse.parse_qs(parsed.query)
    trader_id = params.get("trader_id", [None])[0]

    if not trader_id:
        print("[-] Trader ID is required to connect.")
        await websocket.send(json.dumps({"error": "Trader ID is required"}))
        await websocket.close()
        return

    authenticated_clients[trader_id] = websocket
    print(f"[+] Client connected: {websocket.remote_address} as {trader_id}")

    try:
        # get the orders that this trader has placed
        orders = [order for order in get_orders_by_trader(trader_id)]
        # Send historical candles
        historical_data = {
            "type": "init",
            "candles": [asdict(c) for c in candles],
            "orders": orders,
        }
        await websocket.send(json.dumps(historical_data))

        async for message in websocket:
            data = json.loads(message)
            if data["type"] == "mkt":
                order = BrokerOrder("mkt", -1, data["quantity"], gen_order_id(), trader_id)
                print(f"[#] Placing market order: {order.order_id}")
                response = execute_market_order(order)
                await websocket.send(json.dumps(response))
            elif data["type"] == "lmt":
                order = BrokerOrder("lmt", data["price"], data["quantity"], gen_order_id(), trader_id)
                print(f"[#] Placing limit order: {order.order_id}")
                response = place_limit_order(order)
                await websocket.send(json.dumps(response))
            elif data["type"] == "stp":
                order = BrokerOrder("stp", data["price"], data["quantity"], gen_order_id(), trader_id)
                print(f"[#] Placing stop order: {order.order_id}")
                response = place_stop_order(order)
                await websocket.send(json.dumps(response))
            elif data["type"] == "cxl":
                order_id = data["order_id"]
                print(f"[#] Cancelling order: {order_id}")
                resp = cxl_order(order_id)
                await websocket.send(json.dumps(resp))
            elif data["type"] == "modify":
                order_id = data["order_id"]
                new_price = data["new_price"]
                new_quantity = data["new_quantity"]
                print(f"[#] Modifying order: {order_id} to price: {new_price}, quantity: {new_quantity}")
                resp = modify_order(order_id, new_price, new_quantity)
                await websocket.send(json.dumps(resp))
            elif data["type"] == "oco":
                limit_price = data["limit_price"]
                stop_price = data["stop_price"]
                quantity = data["quantity"]
                order_1 = BrokerOrder("lmt", limit_price, quantity, gen_order_id(), trader_id)
                order_2 = BrokerOrder("stp", stop_price, quantity, gen_order_id(), trader_id)
                print(f"[#] Placing OCO orders: {order_1.order_id} and {order_2.order_id}")
                # place the oco orders and then oco them
                resp1 = place_limit_order(order_1)
                resp2 = place_stop_order(order_2)
                await websocket.send(json.dumps(resp1))
                await websocket.send(json.dumps(resp2))
                resp3 = oco_two_orders(order_1.order_id, order_2.order_id)
                await websocket.send(json.dumps(resp3))
    except websockets.exceptions.ConnectionClosedError | websockets.exceptions.ConnectionClosedOK:
        print(f"[-] Client disconnected: {websocket.remote_address}")
    finally:
        if trader_id in authenticated_clients:
            del authenticated_clients[trader_id]
        print(f"[-] Client disconnected: {websocket.remote_address}")

if __name__ == "__main__":
    asyncio.run(main())

