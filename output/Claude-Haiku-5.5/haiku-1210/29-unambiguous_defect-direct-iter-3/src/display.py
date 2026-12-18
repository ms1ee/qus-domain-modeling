"""Status display and ASCII map visualisation."""

import config
import globalvar


class DisplayManager:
    """Formats the system status, orders, rider logs and the ASCII map.

    Map legend:
        ``+`` intersection, ``-`` / ``|`` street segment, space: block interior,
        ``R`` restaurant, ``C`` customer, digit: rider ID (mod 10),
        ``*`` planned route node, ``=`` / ``#`` planned route segment.
    """

    SYMBOL_NODE = "+"
    SYMBOL_ROAD_H = "-"
    SYMBOL_ROAD_V = "|"
    SYMBOL_EMPTY = " "
    SYMBOL_RESTAURANT = "R"
    SYMBOL_CUSTOMER = "C"
    SYMBOL_ROUTE_NODE = "*"
    SYMBOL_ROUTE_H = "="
    SYMBOL_ROUTE_V = "#"

    def __init__(self):
        """Create a display configured from the global map settings."""
        self.size = config.MAP_SIZE
        self.grid = config.GRID_SIZE
        self.half = config.CELL_SIZE // 2
        self.canvas_dim = 2 * self.grid + 1

    def _rc(self, point):
        """Convert a map point to (row, column) on the character canvas."""
        x, y = point
        return (self.size - y) // self.half, x // self.half

    def render_map(self, path=None, show_riders=True, show_orders=True):
        """Render the 8x8 grid as an ASCII map.

        Args:
            path: Optional list of intersections to draw as a route. The
                first element is normally the rider's current position.
            show_riders: Draw rider IDs on the map.
            show_orders: Draw restaurants and customers of open orders.

        Returns:
            str: Multi-line map text including legend.
        """
        dim = self.canvas_dim
        canvas = [[self.SYMBOL_EMPTY] * dim for _ in range(dim)]
        nodes = [(j * config.CELL_SIZE, i * config.CELL_SIZE)
                 for i in range(self.grid + 1)
                 for j in range(self.grid + 1)]
        for x, y in nodes:
            row, col = self._rc((x, y))
            canvas[row][col] = self.SYMBOL_NODE
            if x < self.size:
                canvas[row][col + 1] = self.SYMBOL_ROAD_H
            if y > 0:
                canvas[row + 1][col] = self.SYMBOL_ROAD_V

        if path and len(path) > 1:
            for a, b in zip(path, path[1:]):
                ra, ca = self._rc(a)
                rb, cb = self._rc(b)
                symbol = (self.SYMBOL_ROUTE_H if ra == rb
                          else self.SYMBOL_ROUTE_V)
                canvas[(ra + rb) // 2][(ca + cb) // 2] = symbol
        if path:
            for point in path:
                row, col = self._rc(point)
                canvas[row][col] = self.SYMBOL_ROUTE_NODE

        if show_orders:
            for order in globalvar.get_value("orders") or []:
                if order.status == "completed":
                    continue
                row, col = self._rc(order.res_pos)
                canvas[row][col] = self.SYMBOL_RESTAURANT
                row, col = self._rc(order.cus_pos)
                canvas[row][col] = self.SYMBOL_CUSTOMER

        if show_riders:
            for rider in globalvar.get_value("riders") or []:
                row, col = self._rc(rider.position)
                canvas[row][col] = str(rider.rider_id % 10)

        lines = []
        for index, row_chars in enumerate(canvas):
            label = ""
            if index % 2 == 0:
                label = f"{self.size - index * self.half:>4} "
            else:
                label = "     "
            lines.append((label + "".join(row_chars)).rstrip())
        header = f"     x: 0 .. {self.size} (left to right), " \
                 f"y: {self.size} (top) .. 0 (bottom)"
        legend = ("Legend: + intersection  -,| street  R restaurant  "
                  "C customer  1-9 rider  * route")
        return "\n".join([header] + lines + [legend])

    def format_status(self, funds, tick, riders):
        """Return a snapshot of funds, riders and their state.

        Args:
            funds: Current fund balance.
            tick: Current simulated time.
            riders: Iterable of Rider objects.

        Returns:
            str: Formatted status text.
        """
        riders = list(riders)
        lines = [f"=== System Status (tick {tick}) ===",
                 f"System funds: {funds}",
                 f"Riders: {len(riders)}"]
        for rider in sorted(riders, key=lambda r: r.rider_id):
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id} | position ({rider.x}, {rider.y})"
                f" | status: {rider.state_name} | speed: {rider.speed}"
                f" | orders: {len(rider.orders)} {order_ids}"
                + (" | waiting/detouring" if rider.special_case else ""))
        return "\n".join(lines)

    def format_orders(self, orders, tick):
        """Return a table-like listing of all orders.

        Args:
            orders: Iterable of Order objects.
            tick: Current simulated time, used for in-progress durations.

        Returns:
            str: Formatted order details.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = ["=== Orders ==="]
        for order in orders:
            if order.efficiency:
                taken = f"{order.efficiency['time_taken']} ticks"
            else:
                taken = f"in progress ({tick - order.created_tick} ticks)"
            rider = (f"#{order.rider_id}" if order.rider_id is not None
                     else "unassigned")
            lines.append(
                f"Order #{order.id} | start tick {order.created_tick} | "
                f"restaurant {order.res_pos} | customer {order.cus_pos} | "
                f"distance {order.distance} | time taken {taken} | "
                f"rider {rider} | status {order.status}")
        return "\n".join(lines)

    def format_riders(self, riders):
        """Return the recorded status-change log for all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            str: One line per recorded event.
        """
        riders = sorted(riders, key=lambda r: r.rider_id)
        lines = ["=== Rider Event Log ==="]
        count = 0
        for rider in riders:
            for entry in rider.log:
                count += 1
                order = (entry["order_id"] if entry["order_id"] is not None
                         else "-")
                lines.append(
                    f"tick {entry['tick']:>4} | rider #{rider.rider_id} | "
                    f"{entry['event']:<20} | order {order} | "
                    f"pos ({entry['x']}, {entry['y']}) | "
                    f"state {entry['state']}")
        if count == 0:
            lines.append("No rider events recorded yet.")
        return "\n".join(lines)
