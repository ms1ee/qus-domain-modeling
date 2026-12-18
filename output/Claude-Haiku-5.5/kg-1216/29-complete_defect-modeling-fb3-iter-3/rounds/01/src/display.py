"""Text rendering: ASCII map, status snapshot, order table and rider logs.

The ASCII map uses one character per 50 map units, so every 100-unit street
line occupies an even index and every cell center an odd index. Symbols:
    R rider, S restaurant, C customer, . empty, # street, * route segment.
"""

from typing import Any, Iterable, List, Optional, Sequence

from path_planner import CELL_SIZE, GRID_SIZE, MAP_SIZE, Point
from rider import STATE_NAMES

SCALE = CELL_SIZE // 2                 # map units per character
CANVAS_SIZE = MAP_SIZE // SCALE + 1    # 17 characters per side

EMPTY = "."
STREET = "#"
ROUTE = "*"
RIDER = "R"
RESTAURANT = "S"
CUSTOMER = "C"


class DisplayManager:
    """Renders the simulation state as plain text."""

    def __init__(self, map_width: int = MAP_SIZE, map_height: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a display manager.

        Args:
            map_width: Map width in units.
            map_height: Map height in units.
            cell_size: Size of one grid cell in units.
        """
        self.map_width = map_width
        self.map_height = map_height
        self.cell_size = cell_size

    @staticmethod
    def _to_index(value: int) -> int:
        """Convert a map coordinate into a canvas index."""
        return max(0, min(value // SCALE, CANVAS_SIZE - 1))

    def _put(self, canvas: List[List[str]], x: int, y: int, symbol: str) -> None:
        """Place ``symbol`` on the canvas at map position ``(x, y)``."""
        canvas[self._to_index(y)][self._to_index(x)] = symbol

    def _draw_segment(self, canvas: List[List[str]], a: Point, b: Point) -> None:
        """Draw an axis-aligned route segment using ROUTE symbols."""
        ax, ay = self._to_index(a[0]), self._to_index(a[1])
        bx, by = self._to_index(b[0]), self._to_index(b[1])
        if ax == bx:
            for row in range(min(ay, by), max(ay, by) + 1):
                if canvas[row][ax] in (EMPTY, STREET):
                    canvas[row][ax] = ROUTE
        elif ay == by:
            for col in range(min(ax, bx), max(ax, bx) + 1):
                if canvas[ay][col] in (EMPTY, STREET):
                    canvas[ay][col] = ROUTE

    def render_map(
        self,
        riders: Iterable[Any] = (),
        orders: Iterable[Any] = (),
        route_points: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the 8x8 map as ASCII text.

        Args:
            riders: Riders to mark with ``R``.
            orders: Orders whose restaurant (``S``) and customer (``C``) are
                shown; completed orders are hidden.
            route_points: Optional polyline drawn with ``*``.

        Returns:
            The multi-line map string.
        """
        size = CANVAS_SIZE
        canvas = [[EMPTY] * size for _ in range(size)]

        for k in range(GRID_SIZE + 1):
            idx = self._to_index(k * CELL_SIZE)
            for i in range(size):
                canvas[idx][i] = STREET
                canvas[i][idx] = STREET

        if route_points:
            for a, b in zip(route_points, route_points[1:]):
                self._draw_segment(canvas, a, b)

        for order in orders:
            if getattr(order, "status", "") == "completed":
                continue
            self._put(canvas, order.restaurant_x, order.restaurant_y, RESTAURANT)
            self._put(canvas, order.customer_x, order.customer_y, CUSTOMER)

        for rider in riders:
            self._put(canvas, rider.x, rider.y, RIDER)

        lines = [" ".join(row) for row in canvas]
        legend = "Legend: R rider | S restaurant | C customer | . empty | # street | * route"
        return "\n".join(lines + [legend])

    def format_status(self, funds: int, tick: int, riders: Sequence[Any], orders: Sequence[Any]) -> str:
        """Return a snapshot of funds, riders and active orders."""
        lines = [
            f"Simulation tick : {tick}",
            f"System funds    : {funds}",
            f"Riders          : {len(riders)}",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x},{rider.y}) "
                f"state={STATE_NAMES.get(rider.state, rider.state)} speed={rider.speed} "
                f"orders={order_ids}"
            )
        active = [order for order in orders if order.status != "completed"]
        lines.append(f"Active orders   : {len(active)}")
        for order in active:
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"  Order #{order.id}: status={order.status} rider={rider_text} "
                f"restaurant=({order.restaurant_x},{order.restaurant_y}) "
                f"customer=({order.customer_x},{order.customer_y})"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Any]) -> str:
        """Return a table with the details of every order."""
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} {customer:>12} "
                f"{order.distance:>6} {taken:>6} {rider:>6} {order.status:<11}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence[Any]) -> str:
        """Return the status-change history of every rider."""
        if not riders:
            return "No riders."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({len(rider.log)} records)")
            if not rider.log:
                lines.append("  (no records)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:<5} pos=({entry['x']},{entry['y']}) "
                    f"event={entry['event']:<21} order={order_text}"
                )
        return "\n".join(lines)
