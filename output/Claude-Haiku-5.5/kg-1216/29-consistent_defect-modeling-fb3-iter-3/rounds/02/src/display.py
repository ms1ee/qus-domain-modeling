"""Display manager: status reports, order tables, rider logs and ASCII maps.

The ASCII map uses a 17x17 character canvas. Each character represents 50
map units, so grid intersections (multiples of 100) fall on even positions and
street segments sit between them. Symbols:
    '#' street, '.' empty cell interior, 'S' restaurant, 'C' customer,
    'R' rider, '*' planned route.
"""

from path_planner import PathPlanner
from rider import Rider

MAP_ROWS = 17
MAP_COLS = 17
UNITS_PER_CHAR = 50


class DisplayManager:
    """Formats simulation state for the command line.

    Attributes:
        system (SystemManager): The simulated system.
        map_rows (int): Number of rows in the ASCII map.
        map_cols (int): Number of columns in the ASCII map.
    """

    def __init__(self, system, map_rows=MAP_ROWS, map_cols=MAP_COLS):
        """Create a display manager.

        Args:
            system (SystemManager): The simulated system.
            map_rows (int): Map rows.
            map_cols (int): Map columns.
        """
        self.system = system
        self.map_rows = map_rows
        self.map_cols = map_cols

    def _to_canvas(self, x, y):
        """Convert a map coordinate to canvas (row, col) indices.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            tuple[int, int]: (row, col) clamped to the canvas.
        """
        col = min(max(int(x) // UNITS_PER_CHAR, 0), self.map_cols - 1)
        row = min(max(int(y) // UNITS_PER_CHAR, 0), self.map_rows - 1)
        return row, col

    def render_map(self, path=None):
        """Render the street map with riders and active orders.

        Args:
            path (list[tuple[int, int]] or None): Optional route to highlight.

        Returns:
            str: Multi-line ASCII map with legend.
        """
        canvas = [
            ['#' if (r % 2 == 0 or c % 2 == 0) else '.' for c in range(self.map_cols)]
            for r in range(self.map_rows)
        ]
        if path:
            for x, y in path:
                row, col = self._to_canvas(x, y)
                canvas[row][col] = '*'
        for order in self.system.order_manager.active_orders():
            row, col = self._to_canvas(*order.res_pos)
            canvas[row][col] = 'S'
            row, col = self._to_canvas(*order.cus_pos)
            canvas[row][col] = 'C'
        for rider in self.system.riders:
            row, col = self._to_canvas(rider.x, rider.y)
            canvas[row][col] = 'R'
        lines = [' '.join(row) for row in canvas]
        lines.append("Legend: R=rider S=restaurant C=customer #=street .=empty *=route")
        lines.append("Each character = 50 units; top-left is (0, 0).")
        return "\n".join(lines)

    def format_status(self):
        """Return a snapshot of funds, riders and their order lists.

        Returns:
            str: Status report text.
        """
        riders = self.system.riders
        lines = [
            "System funds: %s" % self.system.funds,
            "Simulated time: %s" % self.system.simulated_time,
            "Riders: %d" % len(riders),
        ]
        for rider in riders:
            order_ids = [str(order.id) for order in rider.orders]
            lines.append(
                "  Rider %d | position (%d, %d) | status: %s | active orders: %d"
                " | order list: [%s]%s"
                % (rider.rider_id, rider.x, rider.y,
                   Rider.STATE_NAMES.get(rider.state, "unknown"),
                   len(rider.active_orders()), ", ".join(order_ids),
                   " | special case" if rider.special_case else ""))
        if not riders:
            lines.append("  No riders on duty.")
        pending = self.system.order_manager.pending_count()
        lines.append("Pending orders: %d" % pending)
        return "\n".join(lines)

    def format_orders(self):
        """Return a table of all orders.

        Returns:
            str: Order details including timing and distance.
        """
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        lines = ["ID  Start  Restaurant   Customer     Dist  Taken  Rider  Status"]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            start = "-" if order.start_time is None else str(order.start_time)
            lines.append("%-3d %-6s (%d, %d)    (%d, %d)    %-5d %-6s %-6s %s"
                         % (order.id, start, order.restaurant_x, order.restaurant_y,
                            order.customer_x, order.customer_y, order.distance,
                            taken, rider, order.status))
        return "\n".join(lines)

    def format_rider_log(self):
        """Return the status change log of every rider.

        Returns:
            str: Chronological event records per rider.
        """
        riders = self.system.riders
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append("Rider %d:" % rider.rider_id)
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append("  t=%-5s %-20s order=%-4s pos=(%d, %d) state=%s"
                             % (entry["time"], entry["event"], order,
                                entry["x"], entry["y"],
                                Rider.STATE_NAMES.get(entry["state"], "unknown")))
        return "\n".join(lines)

    def format_route(self, order, rider, path):
        """Describe a planned route including speed and time.

        Args:
            order (Order): The assigned order.
            rider (Rider): The assigned rider.
            path (list[tuple[int, int]]): Planned unit positions.

        Returns:
            str: Route summary followed by the highlighted map.
        """
        planner = PathPlanner()
        distance = planner.route_distance(path)
        ticks = planner.estimate_ticks(distance, rider.speed)
        summary = [
            "Route for order #%d (rider %d):" % (order.id, rider.rider_id),
            "  Speed: %d units/tick" % rider.speed,
            "  Distance: %d units" % distance,
            "  Estimated time: %d tick(s)" % ticks,
        ]
        return "\n".join(summary + [self.render_map(path)])
