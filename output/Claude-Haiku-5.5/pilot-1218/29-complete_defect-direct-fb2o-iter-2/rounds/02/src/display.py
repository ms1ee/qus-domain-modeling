"""Status displays and ASCII map visualisation."""

from path_planner import GRID_SIZE, cell_of, is_street


class DisplayManager:
    """Formats simulator state for the command line."""

    SYMBOL_RIDER = "R"
    SYMBOL_RESTAURANT = "S"
    SYMBOL_CUSTOMER = "C"
    SYMBOL_EMPTY = "."
    SYMBOL_STREET = "#"
    SYMBOL_ROUTE = "*"

    def render_map(self, riders=(), restaurants=(), customers=(), route=None):
        """Render the 8x8 grid as ASCII.

        Args:
            riders: Riders whose positions are shown as 'R'.
            restaurants: Restaurant points shown as 'S'.
            customers: Customer points shown as 'C'.
            route: Optional list of visited points drawn as a connected
                trail of '*' over street/empty cells.

        Returns:
            Multi-line string containing the map and a legend.
        """
        grid = [
            [self.SYMBOL_STREET if is_street(col, row) else self.SYMBOL_EMPTY
             for col in range(GRID_SIZE)]
            for row in range(GRID_SIZE)
        ]
        if route:
            for x, y in route:
                col, row = cell_of(x, y)
                if grid[row][col] in (self.SYMBOL_STREET, self.SYMBOL_EMPTY):
                    grid[row][col] = self.SYMBOL_ROUTE
        for x, y in restaurants:
            col, row = cell_of(x, y)
            grid[row][col] = self.SYMBOL_RESTAURANT
        for x, y in customers:
            col, row = cell_of(x, y)
            grid[row][col] = self.SYMBOL_CUSTOMER
        for rider in riders:
            col, row = cell_of(rider.x, rider.y)
            grid[row][col] = self.SYMBOL_RIDER

        lines = ["    " + " ".join(str(col) for col in range(GRID_SIZE))]
        for row in reversed(range(GRID_SIZE)):
            lines.append(f"{row} | " + " ".join(grid[row]))
        lines.append(
            "Legend: R rider, S restaurant, C customer, # street, "
            ". empty, * route. Column = x index, row = y index (0 at bottom)."
        )
        return "\n".join(lines)

    def format_status(self, funds, tick, riders):
        """Return a snapshot of funds and every rider.

        Args:
            funds: Current fund balance.
            tick: Current simulated tick.
            riders: List of Rider objects.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"System status (tick {tick})",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id} | state: {rider.state_name} "
                f"({rider.state}) | position: ({rider.x}, {rider.y}) | "
                f"speed: {rider.speed} | orders: {order_ids}"
            )
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return details for every order.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line text, one line per order.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            time_taken = order.time_taken if order.time_taken is not None else "-"
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"#{order.id} | start tick {order.start_tick} | "
                f"restaurant {order.res_input} | customer {order.cus_input} | "
                f"distance {order.distance} | time {time_taken} | "
                f"rider {rider} | status {order.status}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders):
        """Return the status-change history of every rider.

        Args:
            riders: List of Rider objects.

        Returns:
            Multi-line text of log entries grouped by rider.
        """
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:>5} | {entry['event']:<22} | "
                    f"order={order} | pos=({entry['x']},{entry['y']}) | "
                    f"state={entry['state']}"
                )
        return "\n".join(lines)

    def format_order_result(self, result, map_text):
        """Return the report shown after an order has been delivered.

        Args:
            result: Dictionary returned by ``SystemManager.start_order``.
            map_text: Pre-rendered route map.

        Returns:
            Multi-line report text.
        """
        order = result["order"]
        rider = result["rider"]
        rc, rr = cell_of(*order.res_pos)
        cc, cr = cell_of(*order.cus_pos)
        efficiency = order.efficiency
        lines = [
            f"Order #{order.id} accepted at tick {order.start_tick}.",
            f"Restaurant: input {order.res_input} -> grid cell "
            f"(col {rc}, row {rr}), centre {order.res_pos}",
            f"Customer:   input {order.cus_input} -> grid cell "
            f"(col {cc}, row {cr}), centre {order.cus_pos}",
            f"New rider added: {'yes' if result['new_rider'] else 'no'}"
            + (f" (#{', #'.join(str(r.rider_id) for r in result['new_riders'])})"
               if result["new_riders"] else ""),
            f"Assigned rider: #{rider.rider_id} | speed {rider.speed} units/tick",
            "Route map:",
            map_text,
            f"Picked up at tick {order.pickup_tick}, delivered at tick "
            f"{order.complete_tick}; time {order.time_taken} ticks; "
            f"distance {order.distance} units; efficiency {efficiency:.2f} "
            "units/tick.",
        ]
        return "\n".join(lines)

    def format_help(self):
        """Return the list of available commands."""
        return "\n".join([
            "Commands:",
            "  start [rx ry cx cy]  create an order (restaurant x y, customer x y, 0-800)",
            "  status  (st)         system funds and rider states",
            "  orders  (o)          details of every order",
            "  riders  (r)          status-change log of every rider",
            "  map     (m)          ASCII map of riders and active orders",
            "  tick [n]  (t)        advance simulated time by n ticks (default 1)",
            "  history (h?)         list recent commands",
            "  !! / !n              repeat last command / command number n",
            "  save                 save state to dispatch_state.json",
            "  help                 show this list",
            "  quit / exit (q)      save and exit",
        ])
