"""Status display and ASCII map visualization."""

from globalvar import CELL_SIZE, GRID_DIMENSION
from order_model import STATUS_COMPLETED
from rider import STATE_NAMES


class DisplayManager:
    """Renders the map, status tables, order tables and rider logs as text.

    Map symbols:
        ``.`` intersection (cell center, road node)
        ``-`` / ``|`` street segment
        ``R`` rider, ``M`` restaurant, ``C`` customer
        ``*`` route node, ``#`` route segment
    """

    NODE_COLUMN_STEP = 4    # Characters between horizontal node columns.

    @staticmethod
    def _index(point):
        """Return the grid index ``(i, j)`` of a coordinate point."""
        return point[0] // CELL_SIZE, point[1] // CELL_SIZE

    def _canvas_pos(self, i, j):
        """Return the canvas ``(row, col)`` of grid node ``(i, j)``.

        Row 0 is the top of the map (largest y).
        """
        n = GRID_DIMENSION
        return 2 * (n - 1 - j), self.NODE_COLUMN_STEP * i

    def render_map(self, riders=(), orders=(), route=None):
        """Render the 8x8 grid as an ASCII map.

        Args:
            riders: Riders to mark with ``R``.
            orders: Orders whose active restaurant/customer points are marked.
            route: Optional list of road nodes to draw as a connected route.

        Returns:
            Multi-line string containing the map and legend.
        """
        n = GRID_DIMENSION
        step = self.NODE_COLUMN_STEP
        rows = 2 * n - 1
        cols = step * (n - 1) + 1
        canvas = [[" "] * cols for _ in range(rows)]

        for j in range(n):
            for i in range(n):
                r, c = self._canvas_pos(i, j)
                canvas[r][c] = "."
                if i + 1 < n:
                    for k in range(1, step):
                        canvas[r][c + k] = "-"
                if j + 1 < n:
                    canvas[r - 1][c] = "|"

        if route:
            points = [self._index(p) for p in route]
            for (i1, j1), (i2, j2) in zip(points, points[1:]):
                r1, c1 = self._canvas_pos(i1, j1)
                r2, c2 = self._canvas_pos(i2, j2)
                if r1 == r2:
                    for col in range(min(c1, c2) + 1, max(c1, c2)):
                        canvas[r1][col] = "#"
                else:
                    canvas[(r1 + r2) // 2][c1] = "#"
            for i, j in points:
                r, c = self._canvas_pos(i, j)
                canvas[r][c] = "*"

        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            r, c = self._canvas_pos(*self._index(order.restaurant))
            canvas[r][c] = "M"
            r, c = self._canvas_pos(*self._index(order.customer))
            canvas[r][c] = "C"

        for rider in riders:
            r, c = self._canvas_pos(*self._index(rider.position))
            canvas[r][c] = "R"

        lines = ["Map (x to the right, y upwards; each node is a cell center):"]
        for row_index, row in enumerate(canvas):
            if row_index % 2 == 0:
                j = n - 1 - row_index // 2
                label = f"{j * CELL_SIZE + CELL_SIZE // 2:>4} "
            else:
                label = "     "
            lines.append(label + "".join(row).rstrip())
        footer = "".join(f"{i * CELL_SIZE + CELL_SIZE // 2:<{step}}" for i in range(n))
        lines.append("     " + footer)
        lines.append("Legend: R rider  M restaurant  C customer  . intersection  "
                     "-|  street  *# route")
        return "\n".join(lines)

    def render_status(self, riders, funds, sim_time, active_orders):
        """Render the system status snapshot.

        Args:
            riders: List of riders.
            funds: Current system funds.
            sim_time: Current simulated tick.
            active_orders: Number of not-yet-completed orders.

        Returns:
            Multi-line status string.
        """
        lines = [
            f"=== System status (tick {sim_time}) ===",
            f"System funds : {funds}",
            f"Riders       : {len(riders)}",
            f"Active orders: {active_orders}",
        ]
        for rider in riders:
            ids = ", ".join(f"#{o.id}" for o in rider.orders) or "-"
            lines.append(
                f"  Rider {rider.rider_id:<3} pos=({rider.x:>3},{rider.y:>3}) "
                f"speed={rider.speed:<3} state={STATE_NAMES[rider.state]:<11} "
                f"orders={len(rider.orders)} [{ids}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of :class:`order_model.Order`.

        Returns:
            Multi-line table string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':<10}")
        lines = [header, "-" * len(header)]
        for o in orders:
            rider = str(o.rider_id) if o.rider_id is not None else "-"
            taken = str(o.time_taken) if o.status == STATUS_COMPLETED else "-"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.restaurant):>12} "
                f"{str(o.customer):>12} {o.distance:>6.0f} {taken:>6} "
                f"{rider:>6} {o.status:<10}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render the status-change history of every rider.

        Args:
            riders: Iterable of riders.

        Returns:
            Multi-line log string.
        """
        riders = list(riders)
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:<6} {entry['event']:<22} {order:<12} "
                    f"pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)
