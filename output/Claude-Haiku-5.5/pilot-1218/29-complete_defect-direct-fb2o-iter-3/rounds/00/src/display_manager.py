"""Status displays and ASCII map rendering for the command line.

The map is drawn on a 17x17 character canvas for the 8x8 cell grid. Street
lines appear as '#' at even canvas indices and cell interiors as '.'.
Canvas index = coordinate // 50, so cell centres (50, 150, ...) fall on odd
indices and street lines (0, 100, ...) fall on even indices.
"""

from grid import CELL_SIZE, GRID_SIZE
from rider import STATE_NAMES

RIDER_SYMBOL = "R"
RESTAURANT_SYMBOL = "S"
CUSTOMER_SYMBOL = "C"
EMPTY_SYMBOL = "."
STREET_SYMBOL = "#"
ROUTE_SYMBOL = "*"

LEGEND = "Legend: R rider  S restaurant  C customer  . empty cell  # street  * route"


class DisplayManager:
    """Produces text output for the status, order, rider and map views."""

    def __init__(self):
        """Create the display manager with the canvas geometry."""
        self.step = CELL_SIZE // 2
        self.size = GRID_SIZE * 2 + 1

    def _index(self, value):
        """Convert a coordinate to a clamped canvas index."""
        return min(max(value // self.step, 0), self.size - 1)

    def _blank_canvas(self):
        """Return a canvas of empty cells and street lines."""
        return [
            [
                EMPTY_SYMBOL if (row % 2 == 1 and col % 2 == 1) else STREET_SYMBOL
                for col in range(self.size)
            ]
            for row in range(self.size)
        ]

    def _place(self, canvas, point, symbol):
        """Place ``symbol`` on the canvas at the position of ``point``."""
        row = self._index(point[1])
        col = self._index(point[0])
        canvas[row][col] = symbol

    def render_map(self, riders, orders, route=None):
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Iterable of Rider objects.
            orders: Iterable of Order objects.
            route: Optional list of waypoints drawn as a connected line.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = self._blank_canvas()

        if route and len(route) > 1:
            for start, end in zip(route, route[1:]):
                r1, c1 = self._index(start[1]), self._index(start[0])
                r2, c2 = self._index(end[1]), self._index(end[0])
                for row in range(min(r1, r2), max(r1, r2) + 1):
                    for col in range(min(c1, c2), max(c1, c2) + 1):
                        if canvas[row][col] in (EMPTY_SYMBOL, STREET_SYMBOL):
                            canvas[row][col] = ROUTE_SYMBOL

        for order in orders:
            if order.status in ("pending", "assigned", "picking_up"):
                self._place(canvas, order.res_pos, RESTAURANT_SYMBOL)
            if order.status != "completed":
                self._place(canvas, order.cus_pos, CUSTOMER_SYMBOL)

        for rider in riders:
            self._place(canvas, rider.position, RIDER_SYMBOL)

        lines = [" ".join(row) for row in canvas]
        lines.append(LEGEND)
        return "\n".join(lines)

    def render_status(self, system):
        """Render the system snapshot: funds, riders and pending orders.

        Args:
            system: SystemManager instance.
        """
        riders = system.riders
        pending = system.order_manager.pending_orders()
        lines = [
            f"System status at tick {system.tick_count}",
            f"System funds: {system.funds}",
            f"Rider count: {len(riders)}",
            f"Pending orders: {len(pending)}",
        ]
        for rider in riders:
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_NAMES[rider.state]} "
                f"(state {rider.state}) position=({rider.x}, {rider.y}) "
                f"speed={rider.speed} orders={[o.id for o in rider.orders]} "
                f"special_case={rider.special_case}"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render details for all orders.

        Args:
            orders: Iterable of Order objects.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = ["Orders:"]
        for order in orders:
            rider = f"#{order.rider_id}" if order.rider_id is not None else "none"
            taken = order.time_taken()
            taken_text = str(taken) if taken is not None else "in progress"
            lines.append(
                f"  Order #{order.id}: status={order.status} "
                f"start_tick={order.created_tick} "
                f"restaurant={order.res_raw} customer={order.cus_raw} "
                f"distance={order.distance} time_taken={taken_text} "
                f"rider={rider}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render the status-change log of every rider.

        Args:
            riders: Iterable of Rider objects.
        """
        riders = list(riders)
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = (
                    f"order #{entry['order_id']}"
                    if entry["order_id"] is not None else "-"
                )
                lines.append(
                    f"  tick {entry['tick']}: {entry['event']} | {order_text} | "
                    f"position ({entry['x']}, {entry['y']}) | "
                    f"state {STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)

    def render_start_result(self, result):
        """Render the outcome of a ``start`` command.

        Args:
            result: Dictionary returned by ``SystemManager.submit_order``.
        """
        order = result["order"]
        new_rider = result["new_rider"]
        rider = result["rider"]
        lines = [
            f"Order #{order.id} created.",
            f"  Restaurant: input {order.res_raw} -> grid {order.res_pos}",
            f"  Customer:   input {order.cus_raw} -> grid {order.cus_pos}",
            f"  New rider added: "
            f"{'#' + str(new_rider.rider_id) if new_rider else 'no'}",
        ]
        if rider is not None:
            lines.append(f"  Assigned rider: #{rider.rider_id}")
            lines.append(f"  Route distance: {order.distance} units")
            lines.append(
                f"  Speed: {rider.speed} units/tick, "
                f"estimated time: {result['eta']} tick(s)"
            )
        else:
            lines.append("  Assigned rider: none (order pending until a rider is free)")
        lines.append("  Route map:")
        return "\n".join(lines)
