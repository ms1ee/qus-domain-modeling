"""Status text and ASCII map rendering for the command-line interface.

Map legend:
    +  street intersection     -  horizontal street    |  vertical street
    .  empty cell center      M  restaurant           C  customer
    R  rider                  *  planned route
"""

from grid import CELL_SIZE, MAP_SIZE, POINT_STEP
from rider import STATE_NAMES

MAP_SYMBOLS = {
    "intersection": "+",
    "street_h": "-",
    "street_v": "|",
    "empty": ".",
    "restaurant": "M",
    "customer": "C",
    "rider": "R",
    "route": "*",
}


class DisplayManager:
    """Builds textual reports and the ASCII map.

    Attributes:
        system: The :class:`system.SystemManager` being displayed.
        map_symbols: Mapping from element names to display characters.
    """

    def __init__(self, system):
        """Create a display manager.

        Args:
            system: The system manager providing riders and orders.
        """
        self.system = system
        self.map_symbols = dict(MAP_SYMBOLS)

    def _grid_size(self):
        """Return the number of canvas points per axis."""
        return MAP_SIZE // POINT_STEP + 1

    def _base_canvas(self):
        """Build the blank map with streets, intersections and empty cells."""
        size = self._grid_size()
        canvas = []
        for row in range(size):
            y = MAP_SIZE - row * POINT_STEP
            line = []
            for col in range(size):
                x = col * POINT_STEP
                if x % CELL_SIZE == 0 and y % CELL_SIZE == 0:
                    sym = self.map_symbols["intersection"]
                elif x % CELL_SIZE == 0:
                    sym = self.map_symbols["street_v"]
                elif y % CELL_SIZE == 0:
                    sym = self.map_symbols["street_h"]
                else:
                    sym = self.map_symbols["empty"]
                line.append(sym)
            canvas.append(line)
        return canvas

    def _to_index(self, x, y):
        """Convert a map coordinate to a canvas ``(row, col)`` index."""
        size = self._grid_size()
        col = min(max(int(round(x / POINT_STEP)), 0), size - 1)
        row = min(max(size - 1 - int(round(y / POINT_STEP)), 0), size - 1)
        return row, col

    def _mark(self, canvas, x, y, symbol):
        """Place a symbol at the canvas position nearest to ``(x, y)``."""
        row, col = self._to_index(x, y)
        canvas[row][col] = symbol

    def _draw_segment(self, canvas, start, end):
        """Draw an axis-aligned route segment with route symbols."""
        (x1, y1), (x2, y2) = start, end
        distance = abs(x2 - x1) + abs(y2 - y1)
        dx = (x2 > x1) - (x2 < x1)
        dy = (y2 > y1) - (y2 < y1)
        t = 0
        while True:
            step = min(t, distance)
            self._mark(canvas, x1 + dx * step, y1 + dy * step, self.map_symbols["route"])
            if step >= distance:
                break
            t += POINT_STEP

    def render_map(self, route_points=None):
        """Render the ASCII map with riders, active orders and an optional route.

        Args:
            route_points: Optional list of points ``(x, y)`` to draw as a connected route.

        Returns:
            Multi-line string containing the map and legend.
        """
        canvas = self._base_canvas()
        if route_points and len(route_points) > 1:
            for start, end in zip(route_points, route_points[1:]):
                self._draw_segment(canvas, start, end)
        for order in self.system.order_manager.active_orders():
            self._mark(canvas, order.restaurant_x, order.restaurant_y,
                       self.map_symbols["restaurant"])
            self._mark(canvas, order.customer_x, order.customer_y,
                       self.map_symbols["customer"])
        for rider in self.system.riders:
            self._mark(canvas, rider.x, rider.y, self.map_symbols["rider"])

        size = self._grid_size()
        lines = ["Map (y axis up, x/y in 0-800 units)"]
        header = "     " + "".join(str(c * POINT_STEP // CELL_SIZE) if c % 2 == 0 else " "
                                   for c in range(size))
        lines.append(header + "  <- x/100")
        for row in range(size):
            y = MAP_SIZE - row * POINT_STEP
            label = f"{y:>4} " if y % CELL_SIZE == 0 else "     "
            lines.append(label + "".join(canvas[row]))
        lines.append("Legend: + intersection  - | street  . cell  M restaurant  "
                     "C customer  R rider  * route")
        return "\n".join(lines)

    def render_status(self):
        """Render the system snapshot: funds, tick and each rider's state.

        Returns:
            Multi-line status string.
        """
        system = self.system
        lines = [
            f"Tick: {system.current_tick} | System funds: {system.funds} | "
            f"Riders: {len(system.riders)}/{int(system.config['max_riders'])}",
        ]
        if not system.riders:
            lines.append("  No riders recruited yet.")
        for rider in system.riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id} | location ({rider.x}, {rider.y}) | "
                f"{STATE_NAMES.get(rider.state, 'unknown')} | "
                f"orders: {len(rider.orders)} [{order_ids}]"
            )
        return "\n".join(lines)

    def render_orders(self):
        """Render a table of all orders with metrics.

        Returns:
            Multi-line string with one row per order and aggregate statistics.
        """
        orders = self.system.order_manager.orders
        stats = self.system.order_manager.statistics()
        if not orders:
            return "No orders yet."
        lines = [
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':<11}",
        ]
        for order in orders:
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            taken = str(order.time_taken) if order.time_taken is not None else "-"
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} {customer:>12} "
                f"{order.distance:>6} {taken:>6} {rider:>6} {order.status:<11}"
            )
        lines.append(
            f"Total: {stats['total']} | Completed: {stats['completed']} | "
            f"Active: {stats['active']} | Avg time: {stats['average_time']} | "
            f"Avg efficiency: {stats['average_efficiency']}"
        )
        return "\n".join(lines)

    def render_rider_log(self):
        """Render every recorded status change for all riders.

        Returns:
            Multi-line string grouped by rider.
        """
        riders = self.system.riders
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (current: {rider.state_name})")
            if not rider.log:
                lines.append("  no events")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | {order:<10} | "
                    f"({entry['x']}, {entry['y']}) | {STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)
