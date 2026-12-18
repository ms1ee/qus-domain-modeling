"""Status text and ASCII map rendering.

The map is drawn on a 17x17 character canvas. Each character represents
50 units, so street intersections (multiples of 100) fall on even columns
and rows.
"""

from grid_map import CELL_SIZE, GRID_DIMENSION, MAP_SIZE
from order_model import ACTIVE_STATUSES
from rider import STATE_NAMES

SCALE = 50
CANVAS_SIZE = MAP_SIZE // SCALE + 1


class DisplayManager:
    """Formats system status and renders the command-line map."""

    def __init__(self, system):
        """Create a display manager for a system.

        Args:
            system: The ``SystemManager`` to display.
        """
        self.system = system
        self.map_symbol_rider = "@"
        self.map_symbol_restaurant = "R"
        self.map_symbol_customer = "C"
        self.map_symbol_empty = " "
        self.map_symbol_street = "+"
        self.map_symbol_street_h = "-"
        self.map_symbol_street_v = "|"
        self.map_symbol_route = "*"

    @staticmethod
    def _to_col(x):
        """Convert an X coordinate to a canvas column index."""
        return min(max(int(round(x / SCALE)), 0), CANVAS_SIZE - 1)

    @staticmethod
    def _to_row(y):
        """Convert a Y coordinate to a canvas row index (north is up)."""
        return min(max(int(round((MAP_SIZE - y) / SCALE)), 0),
                   CANVAS_SIZE - 1)

    def _draw_route(self, canvas, points):
        """Draw a connected polyline of route points on the canvas.

        Args:
            canvas: 2D list of characters.
            points: Ordered list of ``(x, y)`` tuples.
        """
        for a, b in zip(points, points[1:]):
            length = abs(b[0] - a[0]) + abs(b[1] - a[1])
            sx = (b[0] > a[0]) - (b[0] < a[0])
            sy = (b[1] > a[1]) - (b[1] < a[1])
            for step in range(0, length + 1, 10):
                px = a[0] + sx * step
                py = a[1] + sy * step
                canvas[self._to_row(py)][self._to_col(px)] = \
                    self.map_symbol_route
        if points:
            x, y = points[-1]
            canvas[self._to_row(y)][self._to_col(x)] = self.map_symbol_route

    def render_map(self, route=None):
        """Render the 8x8 grid map as ASCII text.

        Shows streets, active restaurants and customers, and rider positions.
        An optional route is drawn as a connected line.

        Args:
            route: Optional ordered list of ``(x, y)`` points to highlight.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = [[self.map_symbol_empty] * CANVAS_SIZE
                  for _ in range(CANVAS_SIZE)]
        for gx in range(GRID_DIMENSION + 1):
            for gy in range(GRID_DIMENSION + 1):
                x = gx * CELL_SIZE
                y = gy * CELL_SIZE
                row = self._to_row(y)
                col = self._to_col(x)
                canvas[row][col] = self.map_symbol_street
                if gx < GRID_DIMENSION:
                    canvas[row][col + 1] = self.map_symbol_street_h
                if gy < GRID_DIMENSION:
                    canvas[row - 1][col] = self.map_symbol_street_v

        if route:
            self._draw_route(canvas, list(route))

        for order in self.system.order_manager.orders:
            if order.status not in ACTIVE_STATUSES:
                continue
            x, y = order.res_pos
            canvas[self._to_row(y)][self._to_col(x)] = \
                self.map_symbol_restaurant
            x, y = order.cus_pos
            canvas[self._to_row(y)][self._to_col(x)] = \
                self.map_symbol_customer

        for rider in self.system.riders:
            canvas[self._to_row(rider.y)][self._to_col(rider.x)] = \
                self.map_symbol_rider

        lines = ["".join(row).rstrip() for row in canvas]
        lines.append("")
        lines.append(
            f"Legend: {self.map_symbol_rider} rider  "
            f"{self.map_symbol_restaurant} restaurant  "
            f"{self.map_symbol_customer} customer  "
            f"{self.map_symbol_street} intersection  "
            f"{self.map_symbol_street_h}/{self.map_symbol_street_v} street  "
            f"{self.map_symbol_route} route")
        return "\n".join(lines)

    def format_status(self):
        """Return a snapshot of funds, riders and their orders.

        Returns:
            Multi-line status string.
        """
        system = self.system
        lines = [
            f"Tick: {system.current_tick}",
            f"Funds: {system.funds}",
            f"Riders: {len(system.riders)} / {system.max_riders}",
        ]
        for rider in system.riders:
            order_ids = [str(o.id) for o in rider.orders] or ["-"]
            lines.append(
                f"  Rider {rider.rider_id}: position ({rider.x}, {rider.y}) "
                f"state={STATE_NAMES.get(rider.state, rider.state)} "
                f"orders={len(rider.orders)} [{', '.join(order_ids)}]")
        issues = system.check_consistency()
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def format_orders(self):
        """Return details for every order.

        Returns:
            Multi-line string listing order details.
        """
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            taken = order.time_taken()
            taken_text = str(taken) if taken is not None else "in progress"
            rider_text = str(order.rider_id) if order.rider_id else "-"
            lines.append(
                f"Order {order.id}: start={order.start_time} "
                f"restaurant={order.res_pos} customer={order.cus_pos} "
                f"distance={order.distance} time={taken_text} "
                f"rider={rider_text} status={order.status}")
        return "\n".join(lines)

    def format_riders(self):
        """Return the full status-change log for every rider.

        Returns:
            Multi-line string with one entry per logged event.
        """
        riders = self.system.riders
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order_text = entry["order_id"] \
                    if entry["order_id"] is not None else "-"
                state_text = STATE_NAMES.get(entry["state"], entry["state"])
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<20} | "
                    f"order {order_text} | ({entry['x']}, {entry['y']}) | "
                    f"{state_text}")
        return "\n".join(lines)
