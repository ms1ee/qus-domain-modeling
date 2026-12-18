"""Status display and ASCII map visualisation.

The map is drawn on a 17x17 character canvas. Odd canvas indices are cell
centres (50, 150, ...), even indices are street lines (0, 100, ..., 800).
Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty, '#' street,
'*' route.
"""

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from grid_map import GRID_DIMENSION, MAP_SIZE
from rider import STATE_NAMES

Point = Tuple[int, int]

SCALE = MAP_SIZE // (2 * GRID_DIMENSION)  # 50 units per canvas character
CANVAS_SIZE = 2 * GRID_DIMENSION + 1      # 17 characters per side


class DisplayManager:
    """Renders the map and textual status reports.

    Attributes:
        map_symbols: Mapping of element names to their ASCII symbols.
    """

    def __init__(self) -> None:
        self.map_symbols: Dict[str, str] = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route": "*",
        }

    def _to_canvas(self, point: Point) -> Tuple[int, int]:
        """Convert a map point to canvas ``(row, column)``.

        Args:
            point: Map coordinates.

        Returns:
            Row (top is the largest y) and column indices.
        """
        col = min(point[0] // SCALE, CANVAS_SIZE - 1)
        row = CANVAS_SIZE - 1 - min(point[1] // SCALE, CANVAS_SIZE - 1)
        return row, col

    def _draw_route(self, canvas: List[List[str]], points: Sequence[Point]) -> None:
        """Draw connected axis-aligned route segments on the canvas.

        Args:
            canvas: Character canvas to modify in place.
            points: Ordered route points.
        """
        symbol = self.map_symbols["route"]
        for a, b in zip(points, points[1:]):
            ra, ca = self._to_canvas(a)
            rb, cb = self._to_canvas(b)
            for r in range(min(ra, rb), max(ra, rb) + 1):
                for c in range(min(ca, cb), max(ca, cb) + 1):
                    canvas[r][c] = symbol

    def render_map(
        self,
        riders: Iterable = (),
        orders: Iterable = (),
        route_points: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the city map as ASCII text.

        Args:
            riders: Riders to plot.
            orders: Active orders whose restaurant and customer are plotted.
            route_points: Optional route to draw as connected segments.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = CANVAS_SIZE
        canvas = [
            [
                self.map_symbols["street"] if (r % 2 == 0 or c % 2 == 0) else self.map_symbols["empty"]
                for c in range(size)
            ]
            for r in range(size)
        ]
        if route_points:
            self._draw_route(canvas, route_points)
        for order in orders:
            if order.status == "completed":
                continue
            r, c = self._to_canvas(order.res_pos)
            canvas[r][c] = self.map_symbols["restaurant"]
            r, c = self._to_canvas(order.cus_pos)
            canvas[r][c] = self.map_symbols["customer"]
        for rider in riders:
            r, c = self._to_canvas(rider.position)
            canvas[r][c] = self.map_symbols["rider"]
        lines = ["".join(row) for row in canvas]
        legend = "Legend: R=rider S=restaurant C=customer #=street .=empty *=route"
        return "\n".join(lines + [legend])

    def format_status(self, system, riders: Sequence, orders: Sequence) -> str:
        """Build the status snapshot shown by the ``status`` command.

        Args:
            system: The :class:`system.SystemManager` instance.
            riders: All riders.
            orders: All orders.

        Returns:
            Multi-line status text.
        """
        from globalvar import current_tick

        active = [o for o in orders if o.status != "completed"]
        lines = [
            f"Simulation tick : {current_tick()}",
            f"System funds    : {system.funds}",
            f"Riders          : {len(riders)}",
            f"Active orders   : {len(active)}",
        ]
        if not riders:
            lines.append("No riders recruited yet.")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id}: status={STATE_NAMES.get(rider.state, 'unknown')}"
                f" pos=({rider.x}, {rider.y}) speed={rider.speed}"
                f" orders={order_ids if order_ids else '[]'}"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Build the table shown by the ``orders`` command.

        Args:
            orders: All orders.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} | {'Start':>6} | {'Restaurant':>12} | {'Customer':>12} | "
            f"{'Distance':>8} | {'Taken':>5} | {'Rider':>5} | Status"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            rider = o.rider_id if o.rider_id is not None else "-"
            taken = o.time_taken if o.time_taken is not None else "-"
            lines.append(
                f"{o.id:>4} | {o.start_time:>6} | "
                f"{str((o.restaurant_x, o.restaurant_y)):>12} | "
                f"{str((o.customer_x, o.customer_y)):>12} | "
                f"{o.distance:>8} | {str(taken):>5} | {str(rider):>5} | {o.status}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence) -> str:
        """Build the status-change history shown by the ``riders`` command.

        Args:
            riders: All riders.

        Returns:
            Multi-line text with one line per recorded status change.
        """
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  [t={entry['time']}] {entry['event']:<20} order={order} "
                    f"pos=({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)
