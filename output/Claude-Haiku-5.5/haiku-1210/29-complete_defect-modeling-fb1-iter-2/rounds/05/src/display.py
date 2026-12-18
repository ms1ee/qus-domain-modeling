"""Status display and ASCII map visualization.

The ASCII map shows the 8x8 grid as a character canvas where street lines
are drawn with '#', cell centers with '.', and riders, restaurants,
customers and routes with 'R', 'S', 'C' and '*'. The canvas has
2*8+1 = 17 characters per side so that street lines and cell centers can be
represented on the same grid. Rows run top (y=0) to bottom (y=800).
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from config import CONFIG
from path_planner import GridMap, Point, cell_size
from rider import STATE_NAMES, Rider


def _span(start: int, end: int, step: int) -> List[int]:
    """Return integer values from start to end inclusive with a step."""
    if step <= 0:
        raise ValueError("step must be positive")
    if start <= end:
        values = list(range(start, end + 1, step))
    else:
        values = list(range(start, end - 1, -step))
    if values[-1] != end:
        values.append(end)
    return values


class DisplayManager:
    """Renders status text and the ASCII map.

    Attributes:
        map_symbols: Symbol mapping used on the map.
    """

    def __init__(self) -> None:
        """Create a display manager with the default symbol mapping."""
        self.map_symbols: Dict[str, str] = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route": "*",
        }
        self.grid = GridMap()

    # ----- map ----------------------------------------------------------
    def _index(self, value: int) -> int:
        """Map a coordinate (0-800) to a canvas index (0-16)."""
        size = cell_size()
        max_index = 2 * self.grid.size
        index = int(value) * 2 // size
        return max(0, min(index, max_index))

    def _blank_canvas(self) -> List[List[str]]:
        """Return a canvas with streets and empty cell centers."""
        count = 2 * self.grid.size + 1
        canvas: List[List[str]] = []
        for row in range(count):
            line = []
            for col in range(count):
                if row % 2 == 1 and col % 2 == 1:
                    line.append(self.map_symbols["empty"])
                else:
                    line.append(self.map_symbols["street"])
            canvas.append(line)
        return canvas

    def _mark(self, canvas: List[List[str]], point: Point, symbol: str) -> None:
        """Place ``symbol`` at the canvas location of ``point``."""
        col = self._index(point[0])
        row = self._index(point[1])
        canvas[row][col] = symbol

    def _draw_route(self, canvas: List[List[str]], route: Sequence[Point]) -> None:
        """Draw connected line segments for a route."""
        step = max(1, cell_size() // 2)
        symbol = self.map_symbols["route"]
        for (x1, y1), (x2, y2) in zip(route, route[1:]):
            if x1 == x2:
                for y in _span(y1, y2, step):
                    self._mark(canvas, (x1, y), symbol)
            elif y1 == y2:
                for x in _span(x1, x2, step):
                    self._mark(canvas, (x, y1), symbol)
            else:
                self._mark(canvas, (x1, y1), symbol)
                self._mark(canvas, (x2, y2), symbol)
        for point in route:
            self._mark(canvas, point, symbol)

    def render_map(
        self,
        riders: Iterable[Rider] = (),
        orders: Iterable[object] = (),
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to display as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
            route: Optional polyline drawn with '*'; first point is the start.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = self._blank_canvas()
        if route:
            self._draw_route(canvas, route)
        for order in orders:
            self._mark(canvas, order.res_pos, self.map_symbols["restaurant"])
            self._mark(canvas, order.cus_pos, self.map_symbols["customer"])
        for rider in riders:
            self._mark(canvas, (rider.x, rider.y), self.map_symbols["rider"])

        half = max(1, cell_size() // 2)
        lines = []
        for row_index, row in enumerate(canvas):
            label = f"{row_index * half:>4} "
            lines.append(label + " ".join(row))
        lines.append("")
        lines.append(
            "Legend: R=rider S=restaurant C=customer "
            "#=street .=cell center *=route"
        )
        lines.append("Coordinates: x increases to the right, y downward.")
        return "\n".join(lines)

    # ----- text reports -------------------------------------------------
    def format_status(
        self,
        funds: int,
        simulated_time: int,
        riders: Sequence[Rider],
        pending_count: int,
    ) -> str:
        """Return a snapshot of funds, riders and their orders."""
        lines = [
            f"Simulated time : {simulated_time} tick(s)",
            f"System funds   : {funds}",
            f"Riders         : {len(riders)}",
            f"Pending orders : {pending_count}",
        ]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            order_ids = ", ".join(str(order.id) for order in rider.orders)
            lines.append(
                f"  Rider #{rider.rider_id}: "
                f"{STATE_NAMES.get(rider.state, 'unknown')} at "
                f"({rider.x}, {rider.y}), speed {rider.speed}, "
                f"orders [{order_ids or '-'}]"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[object]) -> str:
        """Return a table of all orders."""
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        if not orders:
            lines.append("(no orders)")
        for order in orders:
            rider_text = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>9} {order.time_taken:>6} "
                f"{rider_text:>6} {order.status:<11}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence[Rider]) -> str:
        """Return every recorded status change for all riders."""
        lines: List[str] = []
        if not riders:
            lines.append("(no riders)")
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no records)")
            for entry in rider.log:
                order_text = (
                    "-" if entry["order_id"] is None else str(entry["order_id"])
                )
                lines.append(
                    f"  t={entry['time']:<6} {entry['event']:<22} "
                    f"order={order_text:<4} pos=({entry['x']}, {entry['y']}) "
                    f"{entry['description']}"
                )
        return "\n".join(lines)
