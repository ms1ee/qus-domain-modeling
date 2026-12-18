"""Status display and ASCII map rendering.

The map is drawn on a 17x17 character canvas: every 50 units is one
character position. Street lines (coordinates that are multiples of 100)
are drawn as '#', cell interiors as '.', riders as 'R', restaurants as 'S',
customers as 'C' and planned routes as '*'. The y axis grows downwards.
"""

from grid import MAP_SIZE, cell_of

CANVAS_STEP = 50
CANVAS_SIZE = MAP_SIZE // CANVAS_STEP + 1  # 17


class DisplayManager:
    """Renders status information and the command-line map."""

    map_symbols = "RSC.#"
    route_symbol = "*"

    @staticmethod
    def _index(coord):
        """Map a coordinate to a canvas index, clamped to the canvas."""
        return min(max((int(coord) + CANVAS_STEP // 2) // CANVAS_STEP, 0),
                   CANVAS_SIZE - 1)

    @staticmethod
    def describe_cell(x, y):
        """Return a human readable grid cell description for ``(x, y)``."""
        gx, gy = cell_of(x, y)
        return f"grid cell ({gx}, {gy})"

    @staticmethod
    def _blank_canvas():
        """Return a canvas with streets and empty block cells."""
        size = CANVAS_SIZE
        return [
            ["#" if (row % 2 == 0 or col % 2 == 0) else "." for col in range(size)]
            for row in range(size)
        ]

    def _put(self, canvas, x, y, symbol):
        """Place ``symbol`` at the canvas position of map point ``(x, y)``."""
        canvas[self._index(y)][self._index(x)] = symbol

    def _mark(self, canvas, xi, yi):
        """Mark a route cell without overwriting markers."""
        if canvas[yi][xi] in "#.":
            canvas[yi][xi] = self.route_symbol

    def _draw_polyline(self, canvas, points):
        """Draw connected line segments through ``points`` on the canvas."""
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            xi0, yi0 = self._index(x0), self._index(y0)
            xi1, yi1 = self._index(x1), self._index(y1)
            for xi in range(min(xi0, xi1), max(xi0, xi1) + 1):
                self._mark(canvas, xi, yi0)
            for yi in range(min(yi0, yi1), max(yi0, yi1) + 1):
                self._mark(canvas, xi1, yi)

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Args:
            riders: Riders to display as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') positions
                are shown (completed orders are skipped).
            route: Optional list of ``(x, y)`` points drawn as a connected
                line graph.

        Returns:
            The map as a multi-line string.
        """
        canvas = self._blank_canvas()
        if route:
            self._draw_polyline(canvas, route)
        for order in orders:
            if order.status == order.COMPLETED:
                continue
            self._put(canvas, order.restaurant_x, order.restaurant_y, "S")
            self._put(canvas, order.customer_x, order.customer_y, "C")
        for rider in riders:
            self._put(canvas, rider.x, rider.y, "R")

        header = "   " + "".join(
            str(i // 2) if i % 2 == 1 else " " for i in range(CANVAS_SIZE)
        )
        lines = [header]
        for row_index, row in enumerate(canvas):
            label = str(row_index // 2) if row_index % 2 == 1 else " "
            lines.append(f"{label}  " + "".join(row))
        lines.append(
            "Legend: R=Rider S=Restaurant C=Customer .=block #=street "
            "*=route (cell labels 0-7; 1 char = 50 units)"
        )
        return "\n".join(lines)

    def render_status(self, manager):
        """Render a snapshot of funds, riders and pending orders."""
        lines = [
            "=== System Status ===",
            f"Simulated time : {manager.current_time}",
            f"System funds   : {manager.funds}",
            f"Riders         : {len(manager.riders)}",
            f"Pending orders : {len(manager.order_manager.pending)}",
        ]
        for rider in manager.riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} state={rider.state_name:<10} "
                f"pos=({rider.x},{rider.y}) speed={rider.speed} "
                f"orders={order_ids}"
            )
        issues = manager.check_consistency()
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table with details for all orders."""
        if not orders:
            return "No orders recorded."
        header = (
            f"{'ID':<5}{'Start':<8}{'Restaurant':<14}{'Customer':<14}"
            f"{'Distance':<10}{'Time':<8}{'Rider':<8}{'Status':<12}"
        )
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            lines.append(
                f"{order.id:<5}{order.start_time:<8}"
                f"{str((order.restaurant_x, order.restaurant_y)):<14}"
                f"{str((order.customer_x, order.customer_y)):<14}"
                f"{order.distance:<10}{time_taken:<8}{rider:<8}{order.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_records(self, riders):
        """Render the status-change history of every rider."""
        if not riders:
            return "No riders recruited yet."
        lines = ["=== Rider Records ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} "
                    f"order={order:<6} at ({entry['x']},{entry['y']})"
                )
        return "\n".join(lines)
