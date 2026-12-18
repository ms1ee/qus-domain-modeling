"""Status display and ASCII map rendering."""

from constants import CELL_SIZE, GRID_DIMENSION, MAP_SIZE
from order_model import Order
from rider import STATE_NAMES

MAP_CELLS = 2 * GRID_DIMENSION + 1  # 17 characters per side (9 intersections)
HALF_CELL = CELL_SIZE // 2
LEGEND = "Legend: R=rider S=restaurant C=customer #=street .=empty *=route"


class DisplayManager:
    """Produces text output for status, orders, rider logs and the map."""

    def __init__(self, map_size=MAP_SIZE):
        """Create a display manager.

        Args:
            map_size: Size of the simulated map in units.
        """
        self.map_size = map_size

    @staticmethod
    def _index(value):
        """Map a coordinate to a character index in [0, MAP_CELLS-1]."""
        idx = int(round(value / HALF_CELL))
        return max(0, min(MAP_CELLS - 1, idx))

    def _cell(self, x, y):
        """Return the (row, col) character position for map point (x, y).

        Row 0 is the top of the map, so larger y values appear higher.
        """
        row = (MAP_CELLS - 1) - self._index(y)
        col = self._index(x)
        return row, col

    def _mark_segment(self, grid, a, b):
        """Draw an axis-aligned route segment from ``a`` to ``b`` with '*'."""
        ax, ay = a
        bx, by = b
        if ax == bx:
            lo, hi = sorted((ay, by))
            points = [(ax, v) for v in range(lo, hi + 1, HALF_CELL)] + [(ax, hi)]
        else:
            lo, hi = sorted((ax, bx))
            points = [(v, ay) for v in range(lo, hi + 1, HALF_CELL)] + [(hi, ay)]
        for px, py in points:
            row, col = self._cell(px, py)
            if grid[row][col] not in "SCR":
                grid[row][col] = "*"

    def render_map(self, riders=(), orders=(), path_points=None):
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Iterable of Rider objects to mark with 'R'.
            orders: Iterable of Order objects. Active orders mark 'S' and 'C'.
            path_points: Optional ordered list of (x, y) points to connect
                with '*' line segments.

        Returns:
            The map as a multi-line string.
        """
        grid = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(MAP_CELLS)]
            for r in range(MAP_CELLS)
        ]
        if path_points and len(path_points) > 1:
            for a, b in zip(path_points, path_points[1:]):
                self._mark_segment(grid, a, b)
        for order in orders:
            if order.status == Order.STATUS_COMPLETED:
                continue
            row, col = self._cell(order.restaurant_x, order.restaurant_y)
            grid[row][col] = "S"
            row, col = self._cell(order.customer_x, order.customer_y)
            grid[row][col] = "C"
        for rider in riders:
            row, col = self._cell(rider.x, rider.y)
            grid[row][col] = "R"
        lines = [" ".join(row) for row in grid]
        return "\n".join(lines + [LEGEND])

    def render_route(self, start, route, riders, orders, speed):
        """Render the map with a route and a summary line.

        Args:
            start: (x, y) start point of the route.
            route: Route object with waypoints and totals.
            riders: Riders to show on the map.
            orders: Orders to show on the map.
            speed: Rider speed in units per tick.

        Returns:
            Map plus route summary as a string.
        """
        points = [start] + list(route.waypoints)
        body = self.render_map(riders, orders, points)
        summary = (
            f"Route: {len(route.waypoints)} waypoint(s), distance "
            f"{route.total_distance} units, speed {speed} units/tick, "
            f"estimated time {route.estimated_time} tick(s)"
        )
        return body + "\n" + summary

    def render_status(self, system):
        """Render the system snapshot: funds, riders and their orders.

        Args:
            system: The SystemManager instance.

        Returns:
            Status report as a string.
        """
        lines = [
            f"=== System status (tick {system.current_tick}) ===",
            f"System funds: {system.funds}",
            f"Riders: {len(system.riders)}",
        ]
        for rider in system.riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: location ({rider.x}, {rider.y}), "
                f"status {STATE_NAMES.get(rider.state, 'Unknown')}, "
                f"active orders {rider.active_order_count()}, "
                f"order list {order_ids}"
            )
        issues = system.check_consistency()
        if issues:
            lines.append("Consistency warnings:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency check: OK")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table with details for every order.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Table as a string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} "
                f"{str((o.restaurant_x, o.restaurant_y)):>12} "
                f"{str((o.customer_x, o.customer_y)):>12} "
                f"{o.distance:>9.1f} {o.time_taken:>6} {rider:>6} {o.status:<11}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render every recorded status change for all riders.

        Uses each rider's ``details`` list, which carries time, position
        and state for each event.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Chronological event list as a string.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.details)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        lines = []
        for e in entries:
            order = "-" if e["order_id"] is None else f"#{e['order_id']}"
            state = STATE_NAMES.get(e.get("state", 0), "Unknown")
            lines.append(
                f"[t={e['time']:>5}] Rider #{e['rider_id']:<3} "
                f"{e['event']:<21} order={order:<6} "
                f"pos=({e['x']}, {e['y']}) state={state}"
            )
        return "\n".join(lines)
