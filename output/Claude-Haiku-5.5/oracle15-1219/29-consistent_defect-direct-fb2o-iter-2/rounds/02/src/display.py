"""Text rendering: ASCII map, status, order table and rider logs."""

import math

from order_model import STATUS_COMPLETED
from path_planner import clamp
from settings import CELL_SIZE, MAP_SIZE


class DisplayManager:
    """Builds the textual output shown in the command-line interface.

    The ASCII map has one character per half cell (50 units), so streets sit
    on even rows/columns and cell interiors on odd ones. For the default
    800x800 map this gives a 17x17 character canvas.

    Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
    '.' block interior, '*' planned route.
    """

    SYM_STREET = "#"
    SYM_BLOCK = "."
    SYM_RIDER = "R"
    SYM_RESTAURANT = "S"
    SYM_CUSTOMER = "C"
    SYM_ROUTE = "*"

    def __init__(self, map_size=MAP_SIZE, cell_size=CELL_SIZE):
        """Configure canvas dimensions from the map and cell sizes."""
        self.map_size = map_size
        self.half = cell_size // 2
        self.dim = map_size // self.half + 1

    def _to_index(self, point):
        """Map a map point to canvas ``(row, col)``."""
        col = clamp(int(point[0]) // self.half, 0, self.dim - 1)
        row = clamp(int(point[1]) // self.half, 0, self.dim - 1)
        return row, col

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') points are shown.
            route: Optional ``(start, waypoints)`` drawn as connected '*' segments.

        Returns:
            str: Multi-line map text including a legend.
        """
        canvas = [[self.SYM_BLOCK if (r % 2 and c % 2) else self.SYM_STREET
                   for c in range(self.dim)] for r in range(self.dim)]
        if route is not None:
            self._draw_route(canvas, route[0], route[1])
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            self._place(canvas, order.res_pos, self.SYM_RESTAURANT)
            self._place(canvas, order.cus_pos, self.SYM_CUSTOMER)
        for rider in riders:
            self._place(canvas, rider.position, self.SYM_RIDER)
        lines = ["".join(row) for row in canvas]
        lines.append("Legend: R rider  S restaurant  C customer  # street  "
                     ". block  * route")
        return "\n".join(lines)

    def _place(self, canvas, point, symbol):
        row, col = self._to_index(point)
        canvas[row][col] = symbol

    def _draw_route(self, canvas, start, waypoints):
        """Draw axis-aligned route segments between consecutive points."""
        points = [start] + list(waypoints)
        for a, b in zip(points, points[1:]):
            ra, ca = self._to_index(a)
            rb, cb = self._to_index(b)
            if ra == rb:
                for c in range(min(ca, cb), max(ca, cb) + 1):
                    canvas[ra][c] = self.SYM_ROUTE
            elif ca == cb:
                for r in range(min(ra, rb), max(ra, rb) + 1):
                    canvas[r][ca] = self.SYM_ROUTE

    def render_status(self, funds, time_now, riders, issues):
        """Render the system snapshot shown by the 'status' command."""
        lines = [
            "System funds: %d" % funds,
            "Simulated time: tick %d" % time_now,
            "Riders: %d" % len(riders),
        ]
        for rider in riders:
            lines.append("  Rider #%d at (%d, %d) | state: %s | active orders: %d"
                         % (rider.rider_id, rider.x, rider.y, rider.state_name,
                            rider.active_order_count()))
            for order in rider.active_orders():
                lines.append("      order #%d: %s" % (order.id, order.status))
        if issues:
            lines.append("Consistency issues:")
            lines.extend("  - " + issue for issue in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render the order table with timing and assignment data."""
        if not orders:
            return "No orders yet."
        header = ("%4s %6s %12s %12s %6s %6s %6s %-12s"
                  % ("ID", "Start", "Restaurant", "Customer", "Dist", "Taken", "Rider", "Status"))
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else "#%d" % o.rider_id
            lines.append("%4d %6d %12s %12s %6d %6s %6s %-12s" % (
                o.id, o.start_time, "(%d,%d)" % o.res_pos, "(%d,%d)" % o.cus_pos,
                o.distance, taken, rider, o.status))
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render every status-change event for all riders."""
        if not riders:
            return "No riders."
        lines = []
        for rider in riders:
            lines.append("Rider #%d (%s)" % (rider.rider_id, rider.state_name))
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else "#%d" % entry["order_id"]
                lines.append("  t=%5d  %-20s order=%-5s at (%d, %d)" % (
                    entry["time"], entry["event"], order, entry["x"], entry["y"]))
        return "\n".join(lines)

    @staticmethod
    def render_eta(distance, speed):
        """Return the estimated number of ticks for a route of ``distance`` units."""
        if speed <= 0:
            return math.inf
        return int(math.ceil(distance / speed))
