"""Status display and ASCII map rendering."""

import logging

from path_planner import GridMap

logger = logging.getLogger(__name__)


class DisplayManager:
    """Renders the system status, order tables, rider logs and the map.

    The ASCII map is a 16x16 character grid; each character covers 50x50
    units. Symbols:
        'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '.' empty space, '*' route of the assigned rider.
    Row 0 is the top of the map (y = 0).
    """

    DISPLAY_GRID_SIZE = 16
    SYMBOL_EMPTY = "."
    SYMBOL_STREET = "#"
    SYMBOL_RIDER = "R"
    SYMBOL_RESTAURANT = "S"
    SYMBOL_CUSTOMER = "C"
    SYMBOL_ROUTE = "*"

    def __init__(self, grid_map=None):
        """Create a display manager.

        Args:
            grid_map: GridMap describing the coordinate system.
        """
        self.grid_map = grid_map or GridMap()
        self.display_grid_size = self.DISPLAY_GRID_SIZE
        self.unit = self.grid_map.map_size // self.display_grid_size

    def to_cell(self, x, y):
        """Convert map coordinates to (row, col) indices on the ASCII map."""
        n = self.display_grid_size
        col = min(max(int(x) // self.unit, 0), n - 1)
        row = min(max(int(y) // self.unit, 0), n - 1)
        return row, col

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Args:
            riders: Iterable of Rider objects to mark with 'R'.
            orders: Iterable of Order objects; active orders are marked
                with 'S' (restaurant) and 'C' (customer).
            route: Optional list of (x, y) points drawn as '*' segments.

        Returns:
            Multi-line string containing the map and a legend.
        """
        n = self.display_grid_size
        canvas = [[self.SYMBOL_EMPTY] * n for _ in range(n)]
        for row in range(n):
            for col in range(n):
                if row % 2 == 0 or col % 2 == 0:
                    canvas[row][col] = self.SYMBOL_STREET

        if route:
            for (x1, y1), (x2, y2) in zip(route, route[1:]):
                r1, c1 = self.to_cell(x1, y1)
                r2, c2 = self.to_cell(x2, y2)
                for col in range(min(c1, c2), max(c1, c2) + 1):
                    canvas[r1][col] = self.SYMBOL_ROUTE
                for row in range(min(r1, r2), max(r1, r2) + 1):
                    canvas[row][c2] = self.SYMBOL_ROUTE

        for order in orders:
            if not order.is_active():
                continue
            r, c = self.to_cell(order.restaurant_x, order.restaurant_y)
            canvas[r][c] = self.SYMBOL_RESTAURANT
            r, c = self.to_cell(order.customer_x, order.customer_y)
            canvas[r][c] = self.SYMBOL_CUSTOMER

        for rider in riders:
            r, c = self.to_cell(rider.x, rider.y)
            canvas[r][c] = self.SYMBOL_RIDER

        border = "+" + "-" * (2 * n - 1) + "+"
        lines = [border]
        for row in canvas:
            lines.append("|" + " ".join(row) + "|")
        lines.append(border)
        lines.append(
            "Legend: R=rider S=restaurant C=customer #=street .=empty *=route"
        )
        return "\n".join(lines)

    def render_status(self, system):
        """Render the system snapshot.

        Args:
            system: SystemManager instance.

        Returns:
            Multi-line status string.
        """
        lines = [
            "=== System Status ===",
            "Time: %s" % system.current_time,
            "Funds: %s" % system.funds,
            "Riders: %d" % len(system.riders),
            "Pending orders: %d" % len(system.order_manager.pending),
        ]
        for rider in system.riders:
            order_ids = [order.id for order in rider.orders]
            active_ids = [order.id for order in rider.active_orders()]
            lines.append(
                "  Rider #%d  position=(%d, %d)  status=%s  orders=%d  "
                "active=%s  history=%s"
                % (
                    rider.rider_id,
                    rider.x,
                    rider.y,
                    rider.state_name,
                    len(rider.orders),
                    active_ids,
                    order_ids,
                )
            )
        problems = system.check_consistency()
        if problems:
            lines.append("Consistency issues:")
            lines.extend("  - %s" % problem for problem in problems)
        else:
            lines.append("Consistency: OK")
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
            "%-5s %-7s %-14s %-14s %-9s %-7s %-7s %-10s"
            % ("ID", "Start", "Restaurant", "Customer", "Distance", "Taken", "Rider", "Status")
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else "#%d" % order.rider_id
            lines.append(
                "%-5s %-7s %-14s %-14s %-9.1f %-7s %-7s %-10s"
                % (
                    order.id,
                    order.start_time,
                    "(%d,%d)" % order.restaurant_pos,
                    "(%d,%d)" % order.customer_pos,
                    order.distance,
                    taken,
                    rider,
                    order.status,
                )
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render every recorded status change for all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string of log entries.
        """
        lines = []
        for rider in riders:
            lines.append("Rider #%d:" % rider.rider_id)
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else "order #%s" % entry["order_id"]
                lines.append(
                    "  t=%-5s %-20s %-10s at (%d, %d)"
                    % (entry["time"], entry["event"], order, entry["x"], entry["y"])
                )
        return "\n".join(lines) if lines else "No riders yet."
