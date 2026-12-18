"""Status text and ASCII map rendering."""

from grid import CELL_SIZE, MAP_SIZE, sign
from rider import STATE_NAMES

CANVAS_SIZE = 17
UNITS_PER_CHAR = 50
ROUTE_SYMBOL = "*"


def _to_canvas(point):
    """Map a coordinate to a (row, col) index on the 17x17 canvas.

    Args:
        point (tuple[int, int]): Map coordinate.

    Returns:
        tuple[int, int]: Row and column indices.
    """
    col = min(max(point[0] // UNITS_PER_CHAR, 0), CANVAS_SIZE - 1)
    row = min(max((MAP_SIZE - point[1]) // UNITS_PER_CHAR, 0), CANVAS_SIZE - 1)
    return row, col


def _densify(points, step=UNITS_PER_CHAR):
    """Insert intermediate points so every canvas cell on a route is marked.

    Args:
        points (list[tuple[int, int]]): Route points (first is the start).
        step (int): Spacing between generated points.

    Returns:
        list[tuple[int, int]]: Dense list of route points.
    """
    if not points:
        return []
    result = [points[0]]
    current = points[0]
    for target in points[1:]:
        while current != target:
            dx = target[0] - current[0]
            dy = target[1] - current[1]
            if dx != 0:
                current = (current[0] + sign(dx) * min(abs(dx), step), current[1])
            else:
                current = (current[0], current[1] + sign(dy) * min(abs(dy), step))
            result.append(current)
    return result


class DisplayManager:
    """Produces text output for the command-line interface."""

    def render_map(self, riders=None, orders=None, route_points=None):
        """Render the 8x8 grid as ASCII art.

        Legend: ``+`` intersection, ``-``/``|`` street, ``.`` cell,
        ``R`` restaurant, ``C`` customer, ``*`` route, digit rider ID mod 10.

        Args:
            riders (list[Rider] | None): Riders to draw.
            orders (list[Order] | None): Orders whose active locations are drawn.
            route_points (list[tuple[int, int]] | None): Route including its start.

        Returns:
            str: Multi-line map text.
        """
        canvas = [[" "] * CANVAS_SIZE for _ in range(CANVAS_SIZE)]
        for j in range(9):
            for i in range(8):
                canvas[2 * (8 - j)][2 * i + 1] = "-"
        for i in range(9):
            for j in range(8):
                canvas[2 * (8 - j) - 1][2 * i] = "|"
        for i in range(9):
            for j in range(9):
                canvas[2 * (8 - j)][2 * i] = "+"
        for i in range(8):
            for j in range(8):
                canvas[15 - 2 * j][2 * i + 1] = "."
        if route_points:
            for point in _densify(route_points):
                row, col = _to_canvas(point)
                canvas[row][col] = ROUTE_SYMBOL
        for order in orders or []:
            if order.status == "completed":
                continue
            row, col = _to_canvas(order.res_pos)
            canvas[row][col] = "R"
            row, col = _to_canvas(order.cus_pos)
            canvas[row][col] = "C"
        for rider in riders or []:
            row, col = _to_canvas((rider.x, rider.y))
            canvas[row][col] = str(rider.rider_id % 10)
        lines = [" ".join(row) for row in canvas]
        header = ("Map 8x8 (cell=100 units). + intersection, - | street, . cell, "
                  "R restaurant, C customer, * route, digit rider")
        return header + "\n" + "\n".join(lines)

    def status_text(self, funds, tick, riders, issues=None):
        """Build the status snapshot text.

        Args:
            funds (int): System fund balance.
            tick (int): Current simulated time.
            riders (list[Rider]): All riders.
            issues (list[str] | None): Consistency issues to report.

        Returns:
            str: Status report.
        """
        lines = ["Simulation time: t=%d" % tick,
                 "System funds: %d" % funds,
                 "Riders: %d" % len(riders)]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            flag = " [special]" if rider.special_case else ""
            lines.append("  Rider #%d: pos=(%d,%d) state=%s speed=%d orders=%d %s%s"
                         % (rider.rider_id, rider.x, rider.y,
                            STATE_NAMES.get(rider.state, "unknown"),
                            rider.speed, len(rider.orders), order_ids, flag))
        if issues:
            lines.append("Consistency issues:")
            lines.extend("  - " + issue for issue in issues)
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def orders_text(self, orders):
        """Build a table of all orders.

        Args:
            orders (list[Order]): Orders to display.

        Returns:
            str: Order table.
        """
        if not orders:
            return "No orders yet."
        lines = ["ID  start  restaurant   customer     dist  taken  rider  status"]
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append("%-3d %-6d (%d,%d)%s(%d,%d)%s%-5d %-6s %-6s %s"
                         % (o.id, o.created_tick,
                            o.res_pos[0], o.res_pos[1],
                            " " * max(1, 9 - len("(%d,%d)" % o.res_pos)),
                            o.cus_pos[0], o.cus_pos[1],
                            " " * max(1, 8 - len("(%d,%d)" % o.cus_pos)),
                            o.distance, taken, rider, o.status))
        return "\n".join(lines)

    def riders_log_text(self, riders):
        """Build the status-change history for all riders.

        Args:
            riders (list[Rider]): Riders whose logs are shown.

        Returns:
            str: Log text.
        """
        if not riders:
            return "No riders."
        lines = []
        for rider in riders:
            lines.append("Rider #%d (speed %d)" % (rider.rider_id, rider.speed))
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append("  t=%-5d %-20s order=%-4s pos=(%d,%d)"
                             % (entry["time"], entry["event"], order,
                                entry["x"], entry["y"]))
        return "\n".join(lines)
