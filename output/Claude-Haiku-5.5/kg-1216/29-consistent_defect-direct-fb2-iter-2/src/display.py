"""Status displays, order/rider reports and the ASCII map renderer.

The ASCII map shows the 8x8 cell grid (9x9 intersections) on a 17x17 character
canvas where each character represents 50 units:

    '#' street, '.' empty space, 'S' restaurant, 'C' customer,
    'R' rider, '*' planned route.
"""

from typing import Any, Iterable, Iterator, List, Optional, Sequence, Tuple

from path_planner import PathPlanner
from rider import STATE_NAMES

Point = Tuple[int, int]

CANVAS_SIZE = 17
UNITS_PER_CHAR = 50


class DisplayManager:
    """Renders simulation state as human-readable text."""

    @staticmethod
    def _to_cell(x: int, y: int) -> Tuple[int, int]:
        """Map a coordinate to a canvas ``(row, col)``."""
        col = max(0, min(CANVAS_SIZE - 1, round(x / UNITS_PER_CHAR)))
        row = max(0, min(CANVAS_SIZE - 1, round(y / UNITS_PER_CHAR)))
        return row, col

    @staticmethod
    def _segment_points(a: Point, b: Point) -> Iterator[Point]:
        """Yield points from ``a`` to ``b`` in steps of 50 units (inclusive)."""
        (ax, ay), (bx, by) = a, b
        if ax != bx:
            step = UNITS_PER_CHAR if bx > ax else -UNITS_PER_CHAR
            x = ax
            while True:
                yield x, ay
                if x == bx:
                    break
                x += step
        if ay != by:
            step = UNITS_PER_CHAR if by > ay else -UNITS_PER_CHAR
            start_y = ay if ax == bx else ay
            y = start_y + step if ax != bx else ay
            if ax == bx:
                y = ay
                while True:
                    yield bx, y
                    if y == by:
                        break
                    y += step
            else:
                while True:
                    yield bx, y
                    if y == by:
                        break
                    y += step
        if ax == bx and ay == by:
            yield a

    def render_map(
        self,
        riders: Iterable[Any] = (),
        orders: Iterable[Any] = (),
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the ASCII map with riders, active orders and an optional route.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose active restaurant/customer points are marked
                with 'S' and 'C' (completed orders are hidden).
            route: Optional polyline drawn with '*'.

        Returns:
            Multi-line string (map plus legend).
        """
        grid: List[List[str]] = []
        for row in range(CANVAS_SIZE):
            line = []
            for col in range(CANVAS_SIZE):
                line.append("#" if (row % 2 == 0 or col % 2 == 0) else ".")
            grid.append(line)

        if route:
            points = list(route)
            for a, b in zip(points, points[1:]):
                for px, py in self._segment_points(a, b):
                    row, col = self._to_cell(px, py)
                    grid[row][col] = "*"
            if len(points) == 1:
                row, col = self._to_cell(*points[0])
                grid[row][col] = "*"

        for order in orders:
            if order.status == "completed":
                continue
            row, col = self._to_cell(*order.res_pos)
            grid[row][col] = "S"
            row, col = self._to_cell(*order.cus_pos)
            grid[row][col] = "C"

        for rider in riders:
            row, col = self._to_cell(rider.x, rider.y)
            grid[row][col] = "R"

        lines = ["".join(line) for line in grid]
        legend = "Legend: R=rider S=restaurant C=customer #=street .=empty *=route"
        return "\n".join(lines) + "\n" + legend

    def render_status(self, funds: int, riders: Sequence[Any], tick: int) -> str:
        """Return a snapshot of funds, tick and every rider's state."""
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        lines.append(self.render_riders(riders))
        return "\n".join(lines)

    def render_riders(self, riders: Sequence[Any]) -> str:
        """Return a table with location, status and order count per rider."""
        if not riders:
            return "  (no riders)"
        lines = []
        for rider in riders:
            active = rider.active_orders()
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "-"
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES.get(rider.state, rider.state)} "
                f"active_orders={len(active)} "
                f"orders=[{order_ids}]"
                f"{' special' if rider.special_case else ''}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Return a table of all orders with timing and distance data."""
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':>10}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.res_pos[0]},{order.res_pos[1]})"
            customer = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            start = "-" if order.start_tick is None else str(order.start_tick)
            lines.append(
                f"{order.id:>4} {start:>6} {restaurant:>12} {customer:>12} "
                f"{order.distance:>6} {taken:>6} {rider:>6} {order.status:>10}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Any]) -> str:
        """Return every recorded status change for all riders."""
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no records)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick={entry['tick']:<5} event={entry['event']:<22} "
                    f"order={order:<6} position=({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], entry['state'])}"
                )
        return "\n".join(lines) if lines else "No riders."
