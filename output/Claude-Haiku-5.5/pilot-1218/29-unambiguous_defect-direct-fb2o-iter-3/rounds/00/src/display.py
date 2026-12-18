"""Status displays and ASCII map visualisation."""

from rider import STATE_NAMES

CANVAS_SIZE = 17  # 16 character steps across 800 units (50 units per character)
UNITS_PER_CHAR = 50


def _to_cell(point):
    """Convert a map point to a canvas ``(row, col)`` index."""
    x, y = point
    col = min(CANVAS_SIZE - 1, max(0, x // UNITS_PER_CHAR))
    row = min(CANVAS_SIZE - 1, max(0, y // UNITS_PER_CHAR))
    return row, col


def _sign(value):
    """Return -1, 0 or 1 for the sign of ``value``."""
    return (value > 0) - (value < 0)


def _interpolate(start, end):
    """Yield every integer point along an axis-aligned segment, inclusive."""
    x0, y0 = start
    x1, y1 = end
    dx = x1 - x0
    dy = y1 - y0
    steps = abs(dx) + abs(dy)
    for k in range(steps + 1):
        x = x0 + _sign(dx) * min(k, abs(dx))
        y = y0 + _sign(dy) * max(0, min(k - abs(dx), abs(dy)))
        yield x, y


class DisplayManager:
    """Renders the system state as text for the command-line interface."""

    LEGEND = (
        "Legend: + intersection/location  - | street  M restaurant  "
        "C customer  R rider  * route"
    )

    def render_map(self, riders=None, orders=None, route=None):
        """Render the 800x800 map as an ASCII grid.

        Args:
            riders: Riders to mark with ``R``.
            orders: Active orders; restaurants are marked ``M`` and customers ``C``.
            route: Optional list of map points drawn as ``*`` connected segments.

        Returns:
            Multi-line string containing the map and legend.
        """
        size = CANVAS_SIZE
        canvas = [[" "] * size for _ in range(size)]
        for a in range(9):
            for b in range(9):
                canvas[2 * b][2 * a] = "+"
                if a < 8:
                    canvas[2 * b][2 * a + 1] = "-"
                if b < 8:
                    canvas[2 * b + 1][2 * a] = "|"

        if route:
            for start, end in zip(route, route[1:]):
                for point in _interpolate(start, end):
                    row, col = _to_cell(point)
                    canvas[row][col] = "*"

        for order in orders or []:
            if order.status in ("completed", "rejected"):
                continue
            row, col = _to_cell(order.res_pos)
            canvas[row][col] = "M"
            row, col = _to_cell(order.cus_pos)
            canvas[row][col] = "C"

        for rider in riders or []:
            row, col = _to_cell((rider.x, rider.y))
            canvas[row][col] = "R"

        lines = ["    x: 0 .......... 800 (each character = 50 units)"]
        for index, row in enumerate(canvas):
            lines.append(f"{index * UNITS_PER_CHAR:>4} " + "".join(row))
        lines.append(self.LEGEND)
        return "\n".join(lines)

    def render_status(self, funds, tick, riders):
        """Render the system snapshot: funds, tick and every rider.

        Args:
            funds: Current fund balance.
            tick: Current simulated tick.
            riders: List of ``Rider`` objects.

        Returns:
            Multi-line status string.
        """
        lines = [
            f"Simulation tick : {tick}",
            f"System funds    : {funds}",
            f"Rider count     : {len(riders)}",
            "-" * 72,
        ]
        if not riders:
            lines.append("No riders recruited yet.")
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "-"
            flag = " special" if rider.special_case else ""
            lines.append(
                f"Rider #{rider.rider_id:<3} {STATE_NAMES[rider.state]:<11} "
                f"pos=({rider.x:>3},{rider.y:>3}) speed={rider.speed:<3} "
                f"orders={len(rider.orders)} [{order_ids}]{flag}"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders: List of ``Order`` objects.

        Returns:
            Multi-line table string.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':<5}{'Start':>7}{'Restaurant':>14}{'Customer':>14}"
                  f"{'Dist':>7}{'Time':>7}{'Rider':>7}  Status")
        lines = [header, "-" * len(header)]
        for order in orders:
            duration = order.duration
            time_text = "-" if duration is None else str(duration)
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:<5}{order.created_tick:>7}"
                f"{str(order.res_pos):>14}{str(order.cus_pos):>14}"
                f"{order.distance:>7}{time_text:>7}{rider_text:>7}  {order.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render the status-change log of every rider.

        Args:
            riders: List of ``Rider`` objects.

        Returns:
            Multi-line log string.
        """
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"order #{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5}  {entry['event']:<20} {order_text:<12} "
                    f"pos=({entry['x']},{entry['y']}) state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)
