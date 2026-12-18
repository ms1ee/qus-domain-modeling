"""Display helpers: ASCII map rendering and text reports.

Map layout: one canvas character per 50 units. Street lines lie on every
multiple of 100 (even canvas indices) and grid cell centres lie at odd
canvas indices, so the 8x8 grid of cells is visible between the streets.

Symbols:
    R  rider          S  restaurant       C  customer
    .  empty cell    #  street           *  route / trail
"""

from typing import Any, Iterable, List, Optional, Sequence

from order_model import ORDER_COMPLETED, MAP_SIZE, Point
from rider import STATE_NAMES

SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_ROUTE = "*"

CANVAS_STEP = 50


class DisplayManager:
    """Renders the map and formats status, order and rider reports."""

    def __init__(self, map_size: int = MAP_SIZE, step: int = CANVAS_STEP) -> None:
        """Create a display manager.

        Args:
            map_size: Size of the map in units.
            step: Units represented by one canvas character.
        """
        self.map_size = map_size
        self.step = step
        self.canvas_size = map_size // step + 1

    def _to_index(self, value: int) -> int:
        """Convert a coordinate to a canvas index, clamped to the canvas."""
        index = int(round(value / self.step))
        return min(max(index, 0), self.canvas_size - 1)

    def _mark(self, canvas: List[List[str]], row: int, col: int) -> None:
        """Draw a route symbol unless a marker already occupies the cell."""
        if canvas[row][col] in (SYMBOL_STREET, SYMBOL_EMPTY, SYMBOL_ROUTE):
            canvas[row][col] = SYMBOL_ROUTE

    def _draw_route_segment(self, canvas: List[List[str]], a: Point, b: Point) -> None:
        """Draw an L-shaped connection between two points on the canvas."""
        ax, ay = self._to_index(a[0]), self._to_index(a[1])
        bx, by = self._to_index(b[0]), self._to_index(b[1])
        for col in range(min(ax, bx), max(ax, bx) + 1):
            self._mark(canvas, ay, col)
        for row in range(min(ay, by), max(ay, by) + 1):
            self._mark(canvas, row, bx)

    def render_map(
        self,
        riders: Iterable[Any] = (),
        orders: Iterable[Any] = (),
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to mark with ``R``.
            orders: Orders whose restaurant (``S``) and customer (``C``)
                locations are marked.
            route: Optional connected sequence of positions drawn as a line
                graph with ``*``.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = self.canvas_size
        canvas = [[SYMBOL_EMPTY] * size for _ in range(size)]
        for row in range(size):
            for col in range(size):
                if row % 2 == 0 or col % 2 == 0:
                    canvas[row][col] = SYMBOL_STREET

        if route:
            points = list(route)
            for start, end in zip(points, points[1:]):
                self._draw_route_segment(canvas, start, end)
            if len(points) == 1:
                self._mark(canvas, self._to_index(points[0][1]), self._to_index(points[0][0]))

        for order in orders:
            rx, ry = order.res_center
            cx, cy = order.cus_center
            canvas[self._to_index(ry)][self._to_index(rx)] = SYMBOL_RESTAURANT
            canvas[self._to_index(cy)][self._to_index(cx)] = SYMBOL_CUSTOMER

        for rider in riders:
            x, y = rider.position
            canvas[self._to_index(y)][self._to_index(x)] = SYMBOL_RIDER

        lines = ["".join(row) for row in canvas]
        legend = (
            "Legend: R=Rider  S=Restaurant  C=Customer  "
            ".=Empty  #=Street  *=Route"
        )
        return "\n".join(lines) + "\n" + legend

    def format_status(self, funds: int, riders: Sequence[Any], tick: int) -> str:
        """Format the system snapshot shown by the ``status`` command."""
        lines = [
            f"Simulated tick: {tick}",
            f"System funds: {funds}",
            f"Rider count: {len(riders)}",
        ]
        for rider in riders:
            order_ids = ", ".join(str(order.id) for order in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: state={STATE_NAMES.get(rider.state, 'unknown')} "
                f"pos=({rider.x},{rider.y}) speed={rider.speed} orders=[{order_ids}]"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Any]) -> str:
        """Format the order table shown by the ``orders`` command."""
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>8} {'Time':>6} {'Rider':>6} {'Status':<12}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} "
                f"{str(tuple(order.res_center)):>12} {str(tuple(order.cus_center)):>12} "
                f"{order.distance:>8} {time_taken:>6} {rider:>6} {order.status:<12}"
            )
        completed = sum(1 for order in orders if order.status == ORDER_COMPLETED)
        lines.append(f"Total orders: {len(orders)}, completed: {completed}")
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence[Any]) -> str:
        """Format every recorded rider event for the ``riders`` command."""
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} event log:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  [tick {entry['tick']:>4}] {entry['event']:<20} "
                    f"order={order:<5} pos=({entry['x']},{entry['y']}) state={state}"
                )
        return "\n".join(lines)
