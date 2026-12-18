"""Status displays and ASCII map visualization."""

from path_planner import CELL_SIZE, MAP_SIZE

CANVAS_STEP = 50
CANVAS_SIZE = MAP_SIZE // CANVAS_STEP + 1  # 17 characters per side
SYMBOL_INTERSECTION = "+"
SYMBOL_STREET_H = "-"
SYMBOL_STREET_V = "|"
SYMBOL_RESTAURANT = "M"
SYMBOL_CUSTOMER = "C"
SYMBOL_ROUTE = "*"
SYMBOL_EMPTY = " "


class DisplayManager:
    """Renders the system status, order table and ASCII map as text."""

    def render_map(self, riders, orders=(), route=None):
        """Render the 8x8 street map with riders, orders and an optional route.

        Symbols: '+' intersection, '-' and '|' streets, 'M' restaurant,
        'C' customer, '*' planned route, digits riders (last digit of id).

        Args:
            riders: Iterable of Rider objects to plot.
            orders: Iterable of Order objects; active ones are plotted.
            route: Optional list of (x, y) points to draw as a route.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = CANVAS_SIZE
        canvas = [[SYMBOL_EMPTY] * size for _ in range(size)]
        for row in range(size):
            y = MAP_SIZE - row * CANVAS_STEP
            for col in range(size):
                x = col * CANVAS_STEP
                on_h = y % CELL_SIZE == 0
                on_v = x % CELL_SIZE == 0
                if on_h and on_v:
                    canvas[row][col] = SYMBOL_INTERSECTION
                elif on_h:
                    canvas[row][col] = SYMBOL_STREET_H
                elif on_v:
                    canvas[row][col] = SYMBOL_STREET_V

        def put(point, symbol):
            x, y = point
            col = min(max(x // CANVAS_STEP, 0), size - 1)
            row = min(max((MAP_SIZE - y) // CANVAS_STEP, 0), size - 1)
            canvas[row][col] = symbol

        if route:
            for point in route:
                put(point, SYMBOL_ROUTE)
        for order in orders:
            if order.status == "completed":
                continue
            put(order.res_pos, SYMBOL_RESTAURANT)
            put(order.cus_pos, SYMBOL_CUSTOMER)
        for rider in riders:
            put(rider.position, str(rider.rider_id % 10))

        lines = ["Map (x: 0->800 left to right, y: 0->800 bottom to top)"]
        for row in range(size):
            y = MAP_SIZE - row * CANVAS_STEP
            label = f"{y:>4} " if y % CELL_SIZE == 0 else "     "
            lines.append(label + "".join(canvas[row]))
        lines.append("Legend: + intersection, -/| street, M restaurant, "
                     "C customer, * route, 0-9 rider id")
        return "\n".join(lines)

    def render_status(self, funds, riders):
        """Render the fund balance and a summary of every rider.

        Args:
            funds: Current system fund balance.
            riders: Iterable of Rider objects.

        Returns:
            Multi-line status string.
        """
        riders = list(riders)
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={rider.state_name} speed={rider.speed} "
                f"orders={len(rider.orders)} {order_ids}")
        if not riders:
            lines.append("  No riders recruited yet.")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of order details.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>5} {'Status':>11} {'Rider':>5} {'Taken':>6} {'Eff':>6}")
        lines = [header]
        for o in orders:
            rider = "-" if o.rider_id is None else str(o.rider_id)
            taken = "-" if o.time_taken is None else str(o.time_taken)
            eff = "-" if o.efficiency is None else f"{o.efficiency:.2f}"
            lines.append(
                f"{o.id:>4} {o.start_tick:>6} {str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance:>5} {o.status:>11} {rider:>5} {taken:>6} {eff:>6}")
        return "\n".join(lines)

    def render_rider_history(self, riders):
        """Render every recorded status change for all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string with one line per log entry.
        """
        lines = []
        for rider in riders:
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"[t={entry['time']}] rider {entry['rider_id']} "
                    f"{entry['event']} order={order} "
                    f"pos=({entry['x']}, {entry['y']}) state={entry['state']}")
        return "\n".join(lines) if lines else "No rider events recorded."
