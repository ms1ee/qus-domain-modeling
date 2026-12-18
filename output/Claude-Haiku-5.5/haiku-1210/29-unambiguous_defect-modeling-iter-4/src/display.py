"""Status text and ASCII map rendering."""

from __future__ import annotations

from typing import Any

from config import CONFIG
from order_model import Order
from path_planner import Route
from rider import STATE_NAMES, Rider


class DisplayManager:
    """Renders the map and textual reports.

    The map uses a canvas with one character per 50 units. Intersections of
    streets are drawn at even/even positions, cell centers (restaurants,
    customers, empty blocks) at odd/odd positions.

    Attributes:
        road_symbol: Street intersection symbol.
        h_street_symbol: Horizontal street segment symbol.
        v_street_symbol: Vertical street segment symbol.
        rider_symbol: Rider marker.
        restaurant_symbol: Restaurant marker.
        customer_symbol: Customer marker.
        empty_symbol: Empty cell-center symbol.
        route_symbol: Planned route marker.
    """

    def __init__(self) -> None:
        """Initialize the display symbols."""
        self.road_symbol = "+"
        self.h_street_symbol = "-"
        self.v_street_symbol = "|"
        self.rider_symbol = "r"
        self.restaurant_symbol = "R"
        self.customer_symbol = "C"
        self.empty_symbol = "."
        self.route_symbol = "*"
        self.half_cell = CONFIG["cell_size"] // 2

    def _canvas_index(self, value: int) -> int:
        """Convert a map coordinate to a canvas index."""
        return value // self.half_cell

    def render_map(
        self,
        riders: list[Rider] | None = None,
        orders: list[Order] | None = None,
        route: Route | None = None,
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to mark on the map.
            orders: Active orders whose restaurants and customers are marked.
            route: Optional route drawn with route symbols.

        Returns:
            Multi-line string containing the map, axis labels and legend.
        """
        size = CONFIG["map_size"] // self.half_cell + 1
        canvas = [[self.empty_symbol] * size for _ in range(size)]
        for row in range(size):
            for col in range(size):
                on_h = row % 2 == 0
                on_v = col % 2 == 0
                if on_h and on_v:
                    canvas[row][col] = self.road_symbol
                elif on_h:
                    canvas[row][col] = self.h_street_symbol
                elif on_v:
                    canvas[row][col] = self.v_street_symbol
        if route is not None:
            for a, b in zip(route.points, route.points[1:]):
                self._mark_segment(canvas, a, b)
        for order in orders or []:
            rc, rr = self._canvas_index(order.restaurant_x), self._canvas_index(order.restaurant_y)
            cc, cr = self._canvas_index(order.customer_x), self._canvas_index(order.customer_y)
            canvas[rr][rc] = self.restaurant_symbol
            canvas[cr][cc] = self.customer_symbol
        for rider in riders or []:
            canvas[self._canvas_index(rider.y)][self._canvas_index(rider.x)] = self.rider_symbol

        lines = ["    " + "".join(
            str(col // 2) if col % 2 == 1 else " " for col in range(size)
        )]
        for row in range(size):
            label = f"{row // 2:>2} " if row % 2 == 1 else "   "
            lines.append(label + "".join(canvas[row]))
        lines.append(
            f"Legend: {self.rider_symbol}=rider {self.restaurant_symbol}=restaurant "
            f"{self.customer_symbol}=customer {self.route_symbol}=route "
            f"{self.road_symbol}/{self.h_street_symbol}/{self.v_street_symbol}=street "
            f"{self.empty_symbol}=block"
        )
        lines.append("Axis labels are grid cell indices (0-7); cell i spans units i*100 to i*100+100.")
        return "\n".join(lines)

    def _mark_segment(self, canvas: list[list[str]], a: tuple[int, int], b: tuple[int, int]) -> None:
        """Draw an axis-aligned route segment on the canvas.

        Args:
            canvas: Canvas to draw on.
            a: Segment start point.
            b: Segment end point.
        """
        r1, c1 = self._canvas_index(a[1]), self._canvas_index(a[0])
        r2, c2 = self._canvas_index(b[1]), self._canvas_index(b[0])
        for row in range(min(r1, r2), max(r1, r2) + 1):
            for col in range(min(c1, c2), max(c1, c2) + 1):
                if canvas[row][col] in (self.empty_symbol, self.h_street_symbol,
                                        self.v_street_symbol, self.road_symbol):
                    canvas[row][col] = self.route_symbol

    @staticmethod
    def status_text(funds: int, tick: int, riders: list[Rider]) -> str:
        """Build the status report.

        Args:
            funds: Current system funds.
            tick: Current simulation tick.
            riders: All riders.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            flag = " [special]" if rider.special_case else ""
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"state {STATE_NAMES.get(rider.state, rider.state)}, "
                f"speed {rider.speed}, orders {len(rider.orders)} {order_ids}{flag}"
            )
        return "\n".join(lines)

    @staticmethod
    def orders_text(records: list[Order]) -> str:
        """Build the order table.

        Args:
            records: All orders.

        Returns:
            Multi-line table text.
        """
        if not records:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>5} {'Taken':>6} {'Rider':>6} {'Status':>12}"
        )
        lines = [header, "-" * len(header)]
        for order in records:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str((order.restaurant_x, order.restaurant_y)):>12} "
                f"{str((order.customer_x, order.customer_y)):>12} "
                f"{order.distance:>5} {taken:>6} {rider:>6} {order.status:>12}"
            )
        return "\n".join(lines)

    @staticmethod
    def riders_log_text(riders: list[Rider]) -> str:
        """Build the per-rider status change history.

        Args:
            riders: All riders.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders recruited yet."
        lines: list[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            entries: list[dict[str, Any]] = rider.log
            if not entries:
                lines.append("  (no events)")
            for entry in entries:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5}  {entry['event']:<22} "
                    f"order {order:>5}  at ({entry['x']}, {entry['y']})  "
                    f"state {STATE_NAMES.get(entry['state'], entry['state'])}"
                )
        return "\n".join(lines)
