class TradingSystem:
    def __init__(self, maintenance_rate=0.005):
        self.users = {}
        self.price = None
        self.maintenance_rate = maintenance_rate

    def add_user(self, username, starting_equity):
        self.users[username] = {
            "equity": starting_equity,
            "cash": starting_equity,
            "holdings": {
                "qty": 0.0,
                "avg_fill": 0.0
            },
            "maintenance_margin": 0.0,
            "realized_pnl": 0.0,
            "unrealized_pnl": 0.0
        }

    def update_price(self, price):
        self.price = price
        for user in self.users.values():
            qty = user["holdings"]["qty"]
            avg_fill = user["holdings"]["avg_fill"]
            if qty == 0:
                user["unrealized_pnl"] = 0.0
            else:
                # PnL formula accounts for short/long
                direction = 1 if qty > 0 else -1
                user["unrealized_pnl"] = (price - avg_fill) * qty
            # Update equity = cash + unrealized PnL
            user["equity"] = user["cash"] + user["unrealized_pnl"]
            user["maintenance_margin"] = abs(qty) * price * self.maintenance_rate

    def execute_order(self, username, qty, price):
        if username not in self.users:
            return False

        user = self.users[username]
        h = user["holdings"]
        current_qty = h["qty"]
        new_qty = current_qty + qty

        # === CASE 1: Same direction (adding to position)
        if current_qty == 0 or current_qty * qty > 0:
            total_cost = h["avg_fill"] * abs(current_qty) + price * abs(qty)
            total_qty = abs(current_qty + qty)
            if total_qty == 0:
                h["avg_fill"] = 0.0
            else:
                h["avg_fill"] = total_cost / total_qty
            h["qty"] = new_qty

            # Check if user has enough cash for added margin
            notional = abs(new_qty) * price
            required_margin = self.maintenance_rate * notional
            if user["equity"] < required_margin:
                return False

            return True

        # === CASE 2: Reducing or flipping position
        else:
            closing_qty = min(abs(qty), abs(current_qty)) * (1 if qty > 0 else -1)
            direction = 1 if current_qty > 0 else -1
            realized_pnl = (price - h["avg_fill"]) * closing_qty * direction

            user["cash"] += realized_pnl
            user["realized_pnl"] += realized_pnl
            h["qty"] = current_qty + qty

            if h["qty"] == 0:
                h["avg_fill"] = 0.0  # Reset avg fill on full close

            return True

    def print_user(self, username):
        u = self.users[username]
        print(f"--- {username} ---")
        print(f"Equity: ${u['equity']:.2f}")
        print(f"Cash:   ${u['cash']:.2f}")
        print(f"Qty:    {u['holdings']['qty']} @ {u['holdings']['avg_fill']}")
        print(f"Unrealized PnL: ${u['unrealized_pnl']:.2f}")
        print(f"Realized PnL:   ${u['realized_pnl']:.2f}")
        print(f"Maintenance Margin: ${u['maintenance_margin']:.2f}")


if __name__ == "__main__":
    ts = TradingSystem()

    print("=== Initializing Trading System ===")

    ts.add_user("Alice", 100000)
    ts.add_user("Bob", 100000)

    ts.execute_order("Alice", 2, 20000)  # Long 2 BTC @ $20k
    ts.execute_order("Bob", -1, 25000)  # Short 1 BTC @ $25k

    print(
        "\n=== Moving BTC to 22,000 ===\n"
    )
    ts.update_price(22000)  # BTC moves up

    ts.print_user("Alice")
    ts.print_user("Bob")

    print(
        "\n=== Moving BTC to 18,000 ===\n"
    )

    ts.update_price(18000)  # BTC moves down
    ts.print_user("Alice")
    ts.print_user("Bob")

    print(
        "\n=== Liquidating Positions ===\n"
    )

    # liquidate both of them
    ts.execute_order("Alice", -2, 18000)  # Close Alice's position
    ts.execute_order("Bob", 1, 18000)  # Close Bob's position

    ts.print_user("Alice")
    ts.print_user("Bob")
