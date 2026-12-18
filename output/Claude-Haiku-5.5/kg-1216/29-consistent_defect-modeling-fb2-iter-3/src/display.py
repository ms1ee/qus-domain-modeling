"""Status display and ASCII map rendering."""

from order_model import STATUS_COMPLETED

MAP_ROWS = 17
MAP_COLS = 17
UNITS_PER_CHAR = 50


class DisplayManager:
    """Builds text output for status reports and the command-line map.

    The ASCII map is a 16x16 cell canvas plus a closing border row and
    column (17x17 characters). Each character covers 50 units. Streets
    are drawn on every 100-unit grid line. Symbols:
        'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '.' empty space, '*' route line.
    """

    def __init__(self, system=None):
        """Create a display manager.

        Args:
            system: SystemManager used to read funds and tick information.
        """
        self.system = system
        self.map_rows = MAP_ROWS
        self.map_cols = MAP_COLS

    def _cell(self, x, y):
        """Map a coordinate to a (row, col) canvas index."""
        col = min(max(int(x) // UNITS_PER_CHAR, 0), self.map_cols - 1)
        row = min(max(int(y) // UNITS_PER_CHAR, 0), self.map_rows - 1)
        return row, col

    @staticmethod
    def _segment_points(a, b):
        """Return sample points along an axis-aligned segment from a to b."""
        ax, ay = a
        bx, by = b
        if ay == by:
            lo, hi = sorted((ax, bx))
            points = [(x, ay) for x in range(lo, hi + 1, UNITS_PER_CHAR)]
            if points[-1][0] != hi:
                points.append((hi, ay))
            return points
        if ax == bx:
            lo, hi = sorted((ay, by))
            points = [(ax, y) for y in range(lo, hi + 1, UNITS_PER_CHAR)]
            if points[-1][1] != hi:
                points.append((ax, hi))
            return points
        return [a, b]

    def render_map(self, riders=None, orders=None, route=None):
        """Render the ASCII map.

        Args:
            riders: Riders to draw as 'R'. Defaults to all riders.
            orders: Orders whose restaurant (S) and customer (C) points are
                drawn. Completed orders are skipped. Defaults to none.
            route: Optional Route whose segments are drawn with '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        if riders is None:
            riders = self._all_riders()
        orders = orders or []

        canvas = [["." for _ in range(self.map_cols)] for _ in range(self.map_rows)]
        for k in range(9):
            index = 2 * k
            if index < self.map_rows:
                for col in range(self.map_cols):
                    canvas[index][col] = "#"
            if index < self.map_cols:
                for row in range(self.map_rows):
                    canvas[row][index] = "#"

        if route is not None:
            waypoints = route.waypoints
            for a, b in zip(waypoints, waypoints[1:]):
                for x, y in self._segment_points(a, b):
                    row, col = self._cell(x, y)
                    if canvas[row][col] not in ("S", "C", "R"):
                        canvas[row][col] = "*"

        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            row, col = self._cell(order.restaurant_x, order.restaurant_y)
            canvas[row][col] = "S"
            row, col = self._cell(order.customer_x, order.customer_y)
            canvas[row][col] = "C"

        for rider in riders:
            row, col = self._cell(rider.x, rider.y)
            canvas[row][col] = "R"

        lines = ["".join(row) for row in canvas]
        lines.append("Legend: R=Rider S=Restaurant C=Customer #=Street .=Empty *=Route")
        return "\n".join(lines)

    def _all_riders(self):
        """Return all riders from the global store."""
        from globalvar import get_value
        return get_value("riders", []) or []

    def render_status(self, riders=None):
        """Render system funds, rider count and per-rider details.

        Args:
            riders: Riders to report. Defaults to all riders.

        Returns:
            Multi-line status string.
        """
        if riders is None:
            riders = self._all_riders()
        from globalvar import get_value
        lines = []
        if self.system is not None:
            lines.append(f"System funds: {self.system.funds}")
        lines.append(f"Current tick: {get_value('tick', 0)}")
        lines.append(f"Riders: {len(riders)}")
        for rider in riders:
            order_text = ", ".join(
                f"#{order.id}({order.status})" for order in rider.orders
            ) or "none"
            lines.append(
                f"  Rider #{rider.rider_id} | position ({rider.x}, {rider.y}) | "
                f"{rider.state_name()} | active orders: {len(rider.active_orders())} | "
                f"orders: {order_text}"
            )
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
        header = (
            f"{'ID':>4} | {'Start':>5} | {'Restaurant':>12} | {'Customer':>12} | "
            f"{'Distance':>8} | {'Time':>5} | {'Rider':>5} | {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            time_text = "-" if order.time_taken is None else str(order.time_taken)
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} | {order.start_time:>5} | "
                f"{str((order.restaurant_x, order.restaurant_y)):>12} | "
                f"{str((order.customer_x, order.customer_y)):>12} | "
                f"{order.distance:>8.1f} | {time_text:>5} | {rider_text:>5} | "
                f"{order.status:<11}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders=None):
        """Render every recorded status change for the riders.

        Args:
            riders: Riders to report. Defaults to all riders.

        Returns:
            Multi-line log string.
        """
        if riders is None:
            riders = self._all_riders()
        lines = []
        for rider in riders:
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"tick {entry['tick']:>4} | Rider #{rider.rider_id} | "
                    f"{entry['event']:<22} | order {order_text:<5} | "
                    f"at ({entry['x']}, {entry['y']})"
                )
        return "\n".join(lines) if lines else "No rider events recorded yet."
