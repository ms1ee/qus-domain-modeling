"""Status displays and ASCII map visualisation.

Map layout: the 8x8 cell grid is drawn as a 15x15 character canvas. Cell
centres (street intersections) sit at even row/column indices and are drawn
with '.'; streets between them are '#'. Routes are drawn with '*', and the
restaurant 'S', customer 'C' and rider 'R' symbols are placed on top.
"""

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from path_planner import CELL_SIZE, GRID_SIZE, Route
from rider import STATE_NAMES, Rider

CANVAS_SIZE = GRID_SIZE * 2 - 1

DEFAULT_SYMBOLS: Dict[str, str] = {
    "rider": "R",
    "restaurant": "S",
    "customer": "C",
    "empty": ".",
    "street": "#",
    "route": "*",
    "blank": " ",
}


class DisplayManager:
    """Renders status reports, order tables, rider logs and the ASCII map.

    Attributes:
        map_symbols: Symbol mapping used by the map renderer.
    """

    def __init__(self, map_symbols: Optional[Dict[str, str]] = None) -> None:
        """Create a display manager.

        Args:
            map_symbols: Optional overrides for the default symbol mapping.
        """
        self.map_symbols: Dict[str, str] = dict(DEFAULT_SYMBOLS)
        if map_symbols:
            self.map_symbols.update(map_symbols)

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    @staticmethod
    def to_canvas(point: Sequence[int]) -> Tuple[int, int]:
        """Convert a map coordinate into (row, col) canvas indices."""
        x, y = int(point[0]), int(point[1])
        half = CELL_SIZE // 2
        col = (2 * x - half) // CELL_SIZE
        row = (2 * y - half) // CELL_SIZE
        limit = CANVAS_SIZE - 1
        return (min(max(row, 0), limit), min(max(col, 0), limit))

    def _base_canvas(self) -> List[List[str]]:
        """Build the empty street grid."""
        canvas: List[List[str]] = []
        for row in range(CANVAS_SIZE):
            line = []
            for col in range(CANVAS_SIZE):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(self.map_symbols["empty"])
                elif row % 2 == 0 or col % 2 == 0:
                    line.append(self.map_symbols["street"])
                else:
                    line.append(self.map_symbols["blank"])
            canvas.append(line)
        return canvas

    def _place(self, canvas: List[List[str]], point: Sequence[int], symbol: str) -> None:
        """Place a symbol at the canvas position of a map point."""
        row, col = self.to_canvas(point)
        canvas[row][col] = symbol

    def _draw_segment(self, canvas: List[List[str]], start: Sequence[int], end: Sequence[int]) -> None:
        """Draw an axis-aligned route segment with the route symbol."""
        symbol = self.map_symbols["route"]
        r1, c1 = self.to_canvas(start)
        r2, c2 = self.to_canvas(end)
        if r1 == r2:
            for col in range(min(c1, c2), max(c1, c2) + 1):
                canvas[r1][col] = symbol
        elif c1 == c2:
            for row in range(min(r1, r2), max(r1, r2) + 1):
                canvas[row][c1] = symbol
        canvas[r1][c1] = symbol
        canvas[r2][c2] = symbol

    def _draw_route(self, canvas: List[List[str]], points: Sequence[Sequence[int]]) -> None:
        """Draw a connected polyline through the given points."""
        for index in range(1, len(points)):
            self._draw_segment(canvas, points[index - 1], points[index])

    def render_map(
        self,
        riders: Iterable[Rider],
        orders: Iterable = (),
        extra_routes: Iterable[Sequence[Sequence[int]]] = (),
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to display (their remaining routes are drawn too).
            orders: Active orders whose restaurant and customer are shown.
            extra_routes: Additional polylines to draw (e.g. a new route).

        Returns:
            The map as a multi-line string.
        """
        canvas = self._base_canvas()
        rider_list = list(riders)
        for rider in rider_list:
            if rider.route:
                self._draw_route(canvas, [rider.position()] + list(rider.route))
        for points in extra_routes:
            if len(points) > 1:
                self._draw_route(canvas, points)
        for order in orders:
            if getattr(order, "status", "") == "completed":
                continue
            self._place(canvas, order.res_pos, self.map_symbols["restaurant"])
            self._place(canvas, order.cus_pos, self.map_symbols["customer"])
        for rider in rider_list:
            self._place(canvas, rider.position(), self.map_symbols["rider"])

        border = "+" + "-" * CANVAS_SIZE + "+"
        lines = [border]
        for row in canvas:
            lines.append("|" + "".join(row) + "|")
        lines.append(border)
        lines.append(
            f"Legend: {self.map_symbols['rider']}=rider {self.map_symbols['restaurant']}=restaurant "
            f"{self.map_symbols['customer']}=customer {self.map_symbols['street']}=street "
            f"{self.map_symbols['route']}=route {self.map_symbols['empty']}=intersection"
        )
        lines.append("Map: 800x800 units, 8x8 cells of 100 units; cell centres at 50, 150, ... 750.")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def render_status(self, system) -> str:
        """Render the system snapshot: funds, riders and their orders."""
        riders = system.riders
        lines = [
            "=== System Status ===",
            f"Simulated time : {system.simulated_time}",
            f"System funds   : {system.funds}",
            f"Recruit at     : {system.config.recruit_threshold}",
            f"Rider count    : {len(riders)}",
            f"Pending orders : {len(system.pending_orders)}",
            "--- Riders ---",
        ]
        if not riders:
            lines.append("No riders yet.")
        for rider in riders:
            order_text = ", ".join(f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"Rider #{rider.rider_id} | pos=({rider.x}, {rider.y}) | "
                f"state={STATE_NAMES.get(rider.state, 'unknown')} | speed={rider.speed} | "
                f"special_case={rider.special_case} | orders: {order_text}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render a table of all orders."""
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<12}"
        )
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.res_pos[0]},{order.res_pos[1]})"
            customer = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            rider_text = f"#{order.rider_id}" if order.rider_id is not None else "-"
            time_text = str(order.time_taken) if order.status == "completed" else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} {customer:>12} "
                f"{order.distance:>9.1f} {time_text:>6} {rider_text:>6} {order.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Rider]) -> str:
        """Render the status-change log of every rider."""
        if not riders:
            return "No riders yet."
        lines = ["=== Rider Status Log ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({len(rider.log)} records)")
            for entry in rider.log:
                order_text = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:>5} | {entry['event']:<20} | order={order_text} | "
                    f"pos=({entry['x']},{entry['y']}) | state={STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)

    def render_assignment(self, rider: Rider, order, route: Route) -> str:
        """Render the summary shown when an order is accepted."""
        return "\n".join(
            [
                f"Assigned to rider #{rider.rider_id} (state: {rider.state_name()})",
                f"Rider speed      : {rider.speed} units/tick",
                f"Planned distance : {route.total_distance:.1f} units",
                f"Estimated time   : {route.estimated_ticks} ticks",
                f"Route waypoints  : {len(route.waypoints)} (pickup then delivery)",
            ]
        )
