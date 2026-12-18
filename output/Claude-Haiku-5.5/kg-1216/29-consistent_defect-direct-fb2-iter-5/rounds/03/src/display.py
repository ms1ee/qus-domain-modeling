"""Status display and ASCII map rendering."""

from order_model import STATUS_COMPLETED
from rider import STATE_NAMES

MAP_CHARS = 16
CELL_UNIT = 50
MAP_LIMIT = 800


class DisplayManager:
    """Builds text output for the command-line interface.

    The ASCII map is 16x16 characters. Each character covers 50x50 map units,
    so street intersections (multiples of 100) fall on even rows and columns.

    Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
    '.' empty space, '*' highlighted route.
    """

    def __init__(self, planner=None):
        """Create the display manager.

        Args:
            planner: Optional :class:`path_planner.PathPlanner` (kept for
                future extension; the display does not require it).
        """
        self.planner = planner

    @staticmethod
    def _cell(x, y):
        """Map a point to its ``(row, col)`` character position."""
        col = min(max(int(x), 0) // CELL_UNIT, MAP_CHARS - 1)
        row = min(max(int(y), 0) // CELL_UNIT, MAP_CHARS - 1)
        return row, col

    @staticmethod
    def _base_char(row, col):
        """Return the background symbol for a character position."""
        last = MAP_CHARS - 1
        if row % 2 == 0 or col % 2 == 0 or row == last or col == last:
            return "#"
        return "."

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to display.
            orders: Orders whose restaurant and customer points are shown.
                Completed orders are skipped.
            route: Optional list of ``(x, y)`` points to highlight.

        Returns:
            Multi-line string containing the map and a legend.
        """
        grid = [[self._base_char(r, c) for c in range(MAP_CHARS)]
                for r in range(MAP_CHARS)]

        if route:
            for x, y in route:
                row, col = self._cell(x, y)
                if grid[row][col] in ("#", "."):
                    grid[row][col] = "*"

        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            row, col = self._cell(*order.res_pos)
            grid[row][col] = "S"
            row, col = self._cell(*order.cus_pos)
            grid[row][col] = "C"

        for rider in riders:
            row, col = self._cell(rider.x, rider.y)
            grid[row][col] = "R"

        lines = ["    " + "".join(str(c % 10) for c in range(MAP_CHARS))]
        for r in range(MAP_CHARS):
            lines.append("%3d %s" % (r, "".join(grid[r])))
        lines.append("Legend: R=Rider S=Restaurant C=Customer "
                     "#=Street .=Empty *=Route")
        return "\n".join(lines)

    def render_status(self, funds, riders):
        """Render the system snapshot: funds and every rider's status.

        Args:
            funds: Current system funds.
            riders: All riders.

        Returns:
            Multi-line string.
        """
        lines = ["System funds: %d" % funds,
                 "Riders: %d" % len(riders)]
        for rider in riders:
            active = rider.active_order_count()
            lines.append(
                "  Rider #%d | location (%d, %d) | status: %s | "
                "orders: %d (active %d)"
                % (rider.rider_id, rider.x, rider.y,
                   STATE_NAMES.get(rider.state, "unknown"),
                   len(rider.orders), active))
            if rider.orders:
                order_text = ", ".join(
                    "#%d(%s)" % (order.id, order.status) for order in rider.orders)
                lines.append("      order list: " + order_text)
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table with details for all orders.

        Args:
            orders: All orders.

        Returns:
            Multi-line string.
        """
        if not orders:
            return "No orders yet."
        header = ("ID  start  restaurant   customer     distance  taken  "
                  "eff(u/t)  status      rider")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken
            taken_text = str(taken) if taken is not None else "-"
            rider_text = str(order.rider_id) if order.rider_id is not None else "-"
            res_x, res_y = order.res_pos
            cus_x, cus_y = order.cus_pos
            lines.append(
                "%-3d %-6d %-12s %-12s %-9d %-6s %-9.2f %-11s %s"
                % (order.id, order.start_time,
                   "(%d,%d)" % (res_x, res_y),
                   "(%d,%d)" % (cus_x, cus_y),
                   order.distance, taken_text, order.efficiency,
                   order.status, rider_text))
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render the status-change history of every rider.

        Args:
            riders: All riders.

        Returns:
            Multi-line string.
        """
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append("Rider #%d history:" % rider.rider_id)
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = ("order #%d" % entry["order_id"]
                              if entry["order_id"] is not None else "-")
                lines.append("  t=%-5d %-20s %-10s at (%d, %d)"
                             % (entry["tick"], entry["event"], order_text,
                                entry["x"], entry["y"]))
        return "\n".join(lines)
