broker_orders = []
order_id = 1000000
curr_price = 0
curr_ob = []

oco_pairs = []

def update_tick(price, order_book):
    global curr_price, curr_ob, broker_orders
    curr_price = price
    curr_ob = order_book
    executions = {}
    cancellations = {}
    # Check if the current price executes any of the broker orders
    for order in broker_orders:
        if order.type == "lmt":
            # sell order, execute if price is at or higher than the order price
            if order.quantity < 0:
                if curr_price >= order.price:
                    print("[✓] Executing sell limit order:", order.order_id)
                    # execute the order
                    execution_ticket = {
                        "type": "order_execution",
                        "order_id": order.order_id,
                        "executed_price": curr_price,
                        "quantity": order.quantity
                    }

                    executions.setdefault(order.trader_id, [])
                    executions[order.trader_id].append(execution_ticket)
                    # remove the order if it is part of an OCO pair, if it is
                    for pair in oco_pairs:
                        if order.order_id == pair[0]:
                            cancellation = {
                                "type": "order_cancelled",
                                "order_id": pair[1]
                            }
                            if order.trader_id not in cancellations:
                                cancellations[order.trader_id] = []
                            cancellations.setdefault(order.trader_id, [])
                            cancellations[order.trader_id].append(cancellation)
            else:
                # buy order, execute if price is at or lower than the order price
                if curr_price <= order.price:
                    print("[✓] Executing buy limit order:", order.order_id)
                    execution_ticket = {
                        "type": "order_execution",
                        "order_id": order.order_id,
                        "executed_price": curr_price,
                        "quantity": order.quantity
                    }
                    executions.setdefault(order.trader_id, [])
                    executions[order.trader_id].append(execution_ticket)
                    # execute the order
                    # if it is part of an OCO pair, cancel the other order in the OCO pair
                    for pair in oco_pairs:
                        if order.order_id == pair[0]:
                            cancellation = {
                                "type": "order_cancelled",
                                "order_id": pair[1]
                            }
                            if order.trader_id not in cancellations:
                                cancellations[order.trader_id] = []
                            cancellations.setdefault(order.trader_id, [])
                            cancellations[order.trader_id].append(cancellation)

        # stop orders are just market orders!!
        elif order.type == "stp":
            # sell stop happens when price is at or below the order price
            if order.quantity < 0:
                if curr_price <= order.price:
                    print("[✓] Executing sell stop order:", order.order_id)
                    execution = execute_market_order(order)
                    executions.setdefault(order.trader_id, [])
                    executions[order.trader_id].append(execution)

                    for pair in oco_pairs:
                        if order.order_id == pair[1]:
                            cancellation = {
                                "type": "order_cancelled",
                                "order_id": pair[0]
                            }
                            if order.trader_id not in cancellations:
                                cancellations[order.trader_id] = []
                            cancellations.setdefault(order.trader_id, [])
                            cancellations[order.trader_id].append(cancellation)
            else:
                # buy stop happens when price is at or above the order price
                if curr_price >= order.price:
                    print("[✓] Executing buy stop order:", order.order_id)
                    execution = execute_market_order(order)
                    executions.setdefault(order.trader_id, [])
                    executions[order.trader_id].append(execution)

                    for pair in oco_pairs:
                        if order.order_id == pair[1]:
                            cancellation = {
                                "type": "order_cancelled",
                                "order_id": pair[0]
                            }
                            if order.trader_id not in cancellations:
                                cancellations[order.trader_id] = []
                            cancellations.setdefault(order.trader_id, [])
                            cancellations[order.trader_id].append(cancellation)

    # remove executed orders from the broker orders list
    executed_order_ids = [ticket["order_id"] for tickets in executions.values() for ticket in tickets]
    cancelled_order_ids = [ticket["order_id"] for tickets in cancellations.values() for ticket in tickets]

    broker_orders = [
        order for order in broker_orders
        if order.order_id not in executed_order_ids and order.order_id not in cancelled_order_ids
    ]
    return executions, cancellations


def execute_market_order(order):
    if order.quantity < 0:
        # Find price of highest buy order
        buy_orders = [o for o in curr_ob if o.quantity > 0]
        if not buy_orders:
            print("[X] No buy orders available.")
            return {
                "type": "order_rejection",
                "order_id": order.order_id,
                "error": "No sell orders available."
            }
        best_buy_order = max(buy_orders, key=lambda o: o.price)
        executed_price = best_buy_order.price

        print(f"[✓] Order executed: {order.order_id} at price {executed_price}")
        return {
            "type": "order_execution",
            "order_id": order.order_id,
            "executed_price": executed_price,
            "quantity": order.quantity
        }
    elif order.quantity > 0:
        # Find price of lowest buy order
        sell_orders = [o for o in curr_ob if o.quantity < 0]
        if not sell_orders:
            print("[X] No buy orders available.")
            return {
                "type": "order_rejection",
                "order_id": order.order_id,
                "error": "No buy orders available."
            }
        best_sell_order = min(sell_orders, key=lambda o: o.price)
        executed_price = best_sell_order.price
        print(f"[✓] Order executed: {order.order_id} at price {executed_price}")
        return {
            "type": "order_execution",
            "order_id": order.order_id,
            "executed_price": executed_price,
            "quantity": order.quantity
        }
    else:
        print("[X] Invalid order quantity.")
        return {
            "type": "order_rejection",
            "order_id": order.order_id,
            "error": "Invalid order quantity."
        }


def place_limit_order(order):
    global broker_orders
    broker_orders.append(order)
    print(f"[✓] Limit order placed: {order}")
    return {
        "type": "order_placed",
        "order_id": order.order_id,
        "price": order.price,
        "quantity": order.quantity,
        "order_type": "lmt"
    }


def place_stop_order(order):
    global broker_orders
    broker_orders.append(order)
    print(f"[✓] Stop order placed: {order}")
    return {
        "type": "order_placed",
        "order_id": order.order_id,
        "price": order.price,
        "quantity": order.quantity,
        "order_type": "stp"
    }


def cxl_order(oid):
    global broker_orders
    for order in broker_orders:
        if order.order_id == oid:
            broker_orders.remove(order)
            print(f"[✓] Order cancelled: {oid}")
            return {
                "type": "order_cancelled",
                "order_id": oid
            }
    print(f"[X] Order not found: {oid}")
    return {
        "type": "order_rejection",
        "order_id": oid,
        "error": "Order not found."
    }


def modify_order(oid, price, qty):
    global broker_orders
    for order in broker_orders:
        if order.order_id == oid:
            order.quantity = qty
            order.price = price
            print(f"[✓] Order modified: {oid}")
            return {
                "type": "order_modified",
                "order_id": oid,
                "new_price": order.price,
                "new_quantity": order.quantity
            }
    return {
        "type": "order_rejection",
        "order_id": oid,
        "error": "Order not found."
    }


def gen_order_id():
    global order_id
    order_id += 1
    return order_id


def oco_two_orders(order_id_1, order_id_2):
    """
    Creates an OCO (One Cancels Other) pair of orders.
    When one order is executed, the other is cancelled.
    """
    global oco_pairs
    oco_pairs.append((order_id_1, order_id_2))
    print(f"[✓] OCO pair created: {order_id_1}, {order_id_2}")

    return {
        "type": "oco_pair_created",
        "order_id_1": order_id_1,
        "order_id_2": order_id_2
    }


def get_orders_by_trader(trader_id):
    """
    Returns all orders placed by a specific trader.
    """
    return [{
        "quantity": order.quantity,
        "price": order.price,
        "type": order.type,
        "order_id": order.order_id
    } for order in broker_orders if order.trader_id == trader_id]
