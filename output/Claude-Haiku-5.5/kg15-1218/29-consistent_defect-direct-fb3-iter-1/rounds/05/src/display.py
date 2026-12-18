"""Display module: status text, order/rider reports and the ASCII map.

The ASCII map covers the 0-800 coordinate range sampled every 50 units,
giving a 17x17 character grid. Streets are drawn on every grid line
(multiples of 100); the midpoints between streets are empty space.
"""

from rider import STATE_NAMES

MAP_MAX = 800
CELL_STEP = 50
GRID_N = MAP_MAX // CELL_STEP + 1


def _to_cell(value):
    """Convert a coordinate to a clamped character-grid index."""
    return min(GRID_N - 1, max(0, round(value / CELL_STEP)))


class DisplayManager:
    """Formats the system state for the command-line interface."""

    def render_status(self, funds, riders):
        """Return a snapshot of funds and every rider's state and order list.

        Args:
            funds: Current system funds.
            riders: List of Rider objects.

        Returns:
            Multi-line string.
        """
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        for rider in riders:
            order_ids = [o.id for o in rider.active_orders()]
            lines.append(
                f"  Rider #{rider.rider_id}: status={STATE_NAMES[rider.state]}, "
                f"location=({rider.x}, {rider.y}), "
                f"active orders={order_ids if order_ids else 'none'}"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Return a table with details for every order.

        Args:
            orders: List of Order objects.

        Returns:
            Multi-line string.
        """
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            rider = o.rider_id if o.rider_id is not None else "-"
            taken = o.time_taken if o.time_taken is not None else "-"
            lines.append(
                f"Order #{o.id}: start=t{o.start_time}, "
                f"restaurant={o.restaurant}, customer={o.customer}, "
                f"distance={o.distance}, time={taken}, rider={rider}, "
                f"status={o.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Return every recorded status change for all riders.

        Args:
            riders: List of Rider objects.

        Returns:
            Multi-line string.
        """
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} history:")
            for entry in rider.details:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:>4} {entry['event']:<22} "
                    f"order={order} at ({entry['x']}, {entry['y']})"
                )
        return "\n".join(lines)

    def render_map(self, riders, orders, route=None):
        """Render the ASCII map with riders, restaurants, customers and a route.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '.' empty space, '*' planned route.

        Args:
            riders: List of Rider objects.
            orders: List of Order objects (only active ones are marked).
            route: Optional list of ``(x, y)`` waypoints to draw.

        Returns:
            Multi-line string.
        """
        grid = [["#" if (r % 2 == 0 or c % 2 == 0) else "."
                 for c in range(GRID_N)] for r in range(GRID_N)]

        if route:
            for (x1, y1), (x2, y2) in zip(route, route[1:]):
                row_a, row_b = sorted((_to_cell(y1), _to_cell(y2)))
                col_a, col_b = sorted((_to_cell(x1), _to_cell(x2)))
                for r in range(row_a, row_b + 1):
                    for c in range(col_a, col_b + 1):
                        grid[r][c] = "*"

        for order in orders:
            if order.status == "completed":
                continue
            rx, ry = order.restaurant
            cx, cy = order.customer
            grid[_to_cell(ry)][_to_cell(rx)] = "S"
            grid[_to_cell(cy)][_to_cell(cx)] = "C"

        for rider in riders:
            grid[_to_cell(rider.y)][_to_cell(rider.x)] = "R"

        rows = [" ".join(row) for row in grid]
        legend = "Legend: R=Rider S=Restaurant C=Customer #=Street *=Route .=Empty"
        return "\n".join(rows + [legend])
