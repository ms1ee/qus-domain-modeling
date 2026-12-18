"""Display manager: ASCII map rendering and text reports.

The 8x8 street grid is drawn on a 17x17 character canvas: even rows and
columns are streets (``#``), odd-odd positions are block centers. One
character equals 50 units, so intersections fall on even indices and
block centers on odd indices. The y axis grows downward.
"""

from config import CELL_SIZE, GRID_SIZE
from rider import STATE_NAMES

SCALE = CELL_SIZE // 2
CANVAS = GRID_SIZE * 2 + 1
LEGEND = ("Legend: R=Rider S=Restaurant C=Customer "
          ".=empty #=street *=route  (1 char = 50 units, y grows down)")


def _pos(point):
    """Format a point as ``(x,y)``."""
    return f"({point[0]},{point[1]})"


class DisplayManager:
    """Renders the map and formats status, order and rider reports."""

    def to_canvas(self, point):
        """Convert a map coordinate to a ``(row, col)`` canvas index.

        Args:
            point: ``(x, y)`` map coordinate.

        Returns:
            Tuple ``(row, col)`` clamped to the canvas.
        """
        x, y = point
        col = min(max(int(round(x / SCALE)), 0), CANVAS - 1)
        row = min(max(int(round(y / SCALE)), 0), CANVAS - 1)
        return row, col

    def render_map(self, riders=(), orders=(), route=None):
        """Render the grid with riders, orders and an optional route.

        Args:
            riders: Iterable of Rider objects to mark with ``R``.
            orders: Iterable of Order objects; restaurants are marked ``S``
                and customers ``C``.
            route: Optional list of ``(x, y)`` points drawn as connected
                line segments with ``*``.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(CANVAS)]
            for r in range(CANVAS)
        ]
        if route:
            cells = [self.to_canvas(p) for p in route]
            if len(cells) == 1:
                self._mark_route(canvas, *cells[0])
            for first, second in zip(cells, cells[1:]):
                self._draw_segment(canvas, first, second)
        for order in orders:
            row, col = self.to_canvas(order.res_center)
            canvas[row][col] = "S"
            row, col = self.to_canvas(order.cus_center)
            canvas[row][col] = "C"
        for rider in riders:
            row, col = self.to_canvas(rider.position)
            canvas[row][col] = "R"
        lines = ["".join(row) for row in canvas]
        lines.append(LEGEND)
        return "\n".join(lines)

    @staticmethod
    def _mark_route(canvas, row, col):
        """Mark a route cell unless it holds a rider or a symbol."""
        if canvas[row][col] in "#.":
            canvas[row][col] = "*"

    def _draw_segment(self, canvas, first, second):
        """Draw an axis-aligned segment between two canvas cells."""
        (r0, c0), (r1, c1) = first, second
        if r0 == r1:
            for col in range(min(c0, c1), max(c0, c1) + 1):
                self._mark_route(canvas, r0, col)
        else:
            for row in range(min(r0, r1), max(r0, r1) + 1):
                self._mark_route(canvas, row, c0)
            for col in range(min(c0, c1), max(c0, c1) + 1):
                self._mark_route(canvas, r1, col)

    def format_status(self, funds, riders, tick, issues=()):
        """Format the system snapshot shown by the ``status`` command.

        Args:
            funds: Current system funds.
            riders: List of Rider objects.
            tick: Current simulated tick.
            issues: Consistency issues to report (may be empty).

        Returns:
            Multi-line status text.
        """
        lines = [
            f"=== System Status (tick {tick}) ===",
            f"System funds : {funds}",
            f"Rider count  : {len(riders)}",
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            queued = ", ".join(f"#{o.id}({o.status})" for o in rider.orders)
            special = "yes" if rider.special_case else "no"
            lines.append(
                f"  Rider #{rider.rider_id:<3} "
                f"state={STATE_NAMES[rider.state]:<11} "
                f"pos={_pos(rider.position)} speed={rider.speed} "
                f"special={special}")
            lines.append(f"      orders: {queued or 'none'}")
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency check: OK")
        return "\n".join(lines)

    def format_orders(self, orders):
        """Format the order history table.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Table text, or a message when there are no orders.
        """
        orders = list(orders)
        if not orders:
            return "No orders recorded."
        header = (f"{'ID':>4}  {'Start':>6}  {'Restaurant':<12}  "
                  f"{'Customer':<12}  {'Dist':>5}  {'Taken':>6}  "
                  f"{'Travel':>6}  {'Rider':>6}  {'Status':<12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken if order.time_taken is not None else "-"
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4}  {order.created_tick:>6}  "
                f"{_pos(order.res_pos):<12}  {_pos(order.cus_pos):<12}  "
                f"{order.distance:>5}  {str(taken):>6}  "
                f"{order.travel_distance:>6}  {rider:>6}  "
                f"{order.status:<12}")
        return "\n".join(lines)

    def format_rider_log(self, riders):
        """Format the per-rider status-change history.

        Args:
            riders: List of Rider objects.

        Returns:
            Multi-line text listing every recorded event per rider.
        """
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} history:")
            if not rider.log:
                lines.append("  (no records)")
                continue
            for entry in rider.log:
                order_text = (f"order #{entry['order_id']}"
                              if entry["order_id"] is not None else "-")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | "
                    f"{order_text:<10} | pos ({entry['x']},{entry['y']}) | "
                    f"state {STATE_NAMES.get(entry['state'], '?')}")
        return "\n".join(lines)
