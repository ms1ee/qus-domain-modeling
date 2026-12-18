"""Status displays and command-line map visualisation."""

import config
from order_model import ORDER_COMPLETED


class DisplayManager:
    """Formats status reports, order and rider tables, and the ASCII map.

    Map symbols: R rider, S restaurant, C customer, # street,
    . empty space, * route (connected line segments).
    """

    @staticmethod
    def _node(x, y):
        """Return (row, col) of the map character for a grid point."""
        return (int(round(2 * y / config.CELL_SIZE)),
                int(round(2 * x / config.CELL_SIZE)))

    @staticmethod
    def _floor_cell(x, y):
        """Return (row, col) of the map character containing a point."""
        return (2 * y // config.CELL_SIZE, 2 * x // config.CELL_SIZE)

    def render_map(self, riders=(), orders=(), route=(), include_completed=False):
        """Render the 17x17 character map of the 8x8 grid.

        Grid intersections fall on even rows/columns; streets are drawn as
        '#', route segments as '*', and riders/restaurants/customers overlay
        the map.

        Args:
            riders: Riders whose positions are shown as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') points
                are shown. Completed orders are hidden unless requested.
            route: Sequence of (x, y) points drawn as connected segments.
            include_completed: Whether completed orders are also marked.

        Returns:
            Multi-line string.
        """
        size = 2 * config.GRID_CELLS + 1
        grid = [["." for _ in range(size)] for _ in range(size)]
        for row in range(size):
            for col in range(size):
                if row % 2 == 0 or col % 2 == 0:
                    grid[row][col] = "#"
        for row in range(0, size, 2):
            for col in range(0, size, 2):
                grid[row][col] = "."

        for start, end in zip(route, route[1:]):
            r1, c1 = self._floor_cell(*start)
            r2, c2 = self._floor_cell(*end)
            for r in range(min(r1, r2), max(r1, r2) + 1):
                for c in range(min(c1, c2), max(c1, c2) + 1):
                    grid[r][c] = "*"

        for order in orders:
            if order.status == ORDER_COMPLETED and not include_completed:
                continue
            r, c = self._node(*order.res_pos)
            grid[r][c] = "S"
            r, c = self._node(*order.cus_pos)
            grid[r][c] = "C"

        for rider in riders:
            r, c = self._node(rider.x, rider.y)
            grid[r][c] = "R"

        lines = ["Map (x: 0-800 left to right, y: 0-800 top to bottom)"]
        for row in range(size):
            label = f"{(row // 2) * config.CELL_SIZE:>4} " if row % 2 == 0 else "     "
            lines.append(label + "".join(grid[row]))
        lines.append("Legend: R rider, S restaurant, C customer, "
                     "# street, . empty, * route")
        return "\n".join(lines)

    def format_status(self, funds, riders, issues=()):
        """Return the system status snapshot text."""
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        for rider in riders:
            active = [o.id for o in rider.active_orders()]
            lines.append(
                f"  Rider {rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status {config.STATE_NAMES.get(rider.state, 'unknown')}, "
                f"active orders {len(active)} {active}, "
                f"total orders {len(rider.orders)}"
            )
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def format_orders(self, orders):
        """Return a table of all orders with timing and assignment data."""
        if not orders:
            return "No orders yet."
        lines = ["ID   Start  Restaurant    Customer      Dist  Time  Eff    Rider  Status"]
        for o in orders:
            rider = o.rider_id if o.rider_id is not None else "-"
            time_taken = o.time_taken if o.time_taken is not None else "-"
            eff = f"{o.efficiency:.2f}" if o.efficiency is not None else "-"
            lines.append(
                f"{o.id:<4} {o.start_time:<6} {str(o.res_pos):<13} "
                f"{str(o.cus_pos):<13} {o.distance:<5} {str(time_taken):<5} "
                f"{eff:<6} {str(rider):<6} {o.status}"
            )
        return "\n".join(lines)

    def format_rider_log(self, riders):
        """Return every recorded status change for all riders."""
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  [t={entry['time']}] {entry['event']:<22} order={order} "
                    f"pos=({entry['x']}, {entry['y']}) "
                    f"state={config.STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)

    def format_start_summary(self, order, rider, added, trace):
        """Return the summary printed after a successful order assignment."""
        lines = [
            f"Order {order.id} accepted.",
            f"Restaurant grid point: {order.res_pos}",
            f"Customer grid point:   {order.cus_pos}",
            f"New rider added: {'yes' if added else 'no'}",
            f"Assigned rider: {rider.rider_id} (speed {rider.speed} units/tick)",
            f"Delivered in {order.time_taken} ticks, distance {order.distance}",
            f"Rider path points visited: {len(trace)}",
        ]
        return "\n".join(lines)
