"""Display helpers: ASCII map rendering and text reports.

The ASCII map shows the 8x8 cell grid. Each cell is one character position at
an odd row/column, and streets (grid lines) are the even rows/columns, drawn
with '#'. Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty cell,
'#' street, '*' route line segments.
"""

from __future__ import annotations

from typing import Iterable, List, Sequence, Tuple

from path_planner import GRID_SIZE, HALF_CELL
from rider import STATE_NAMES

Point = Tuple[int, int]


class DisplayManager:
    """Renders the map and the textual status reports."""

    symbol_r = "R"
    symbol_s = "S"
    symbol_c = "C"
    symbol_empty = "."
    symbol_street = "#"
    symbol_route = "*"

    def __init__(self) -> None:
        """Create the display manager with a 17x17 character canvas."""
        self.canvas_size = GRID_SIZE * 2 + 1

    # ------------------------------------------------------------------
    # Map rendering
    # ------------------------------------------------------------------
    def _to_canvas(self, point: Point) -> Tuple[int, int]:
        """Convert a map coordinate to a (row, col) canvas index."""
        col = min(point[0] // HALF_CELL, self.canvas_size - 1)
        row = min(point[1] // HALF_CELL, self.canvas_size - 1)
        return row, col

    def _blank_canvas(self) -> List[List[str]]:
        """Create the base canvas with streets and empty cells."""
        n = self.canvas_size
        return [
            [self.symbol_street if (r % 2 == 0 or c % 2 == 0) else self.symbol_empty
             for c in range(n)]
            for r in range(n)
        ]

    def _draw_polyline(self, canvas: List[List[str]], points: Sequence[Point]) -> None:
        """Draw connected axis-aligned segments with the route symbol."""
        for a, b in zip(points, points[1:]):
            ra, ca = self._to_canvas(a)
            rb, cb = self._to_canvas(b)
            for r in range(min(ra, rb), max(ra, rb) + 1):
                for c in range(min(ca, cb), max(ca, cb) + 1):
                    if canvas[r][c] in (self.symbol_empty, self.symbol_street):
                        canvas[r][c] = self.symbol_route

    def render_map(self, riders: Iterable = (), orders: Iterable = (),
                   routes: Iterable = ()) -> str:
        """Render the ASCII map.

        Args:
            riders: Rider objects to show as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
            routes: Polylines (sequences of points) drawn with '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = self._blank_canvas()
        for polyline in routes:
            self._draw_polyline(canvas, list(polyline))
        for order in orders:
            r, c = self._to_canvas(order.restaurant_pos)
            canvas[r][c] = self.symbol_s
            r, c = self._to_canvas(order.customer_pos)
            canvas[r][c] = self.symbol_c
        for rider in riders:
            r, c = self._to_canvas(rider.position)
            canvas[r][c] = self.symbol_r
        lines = ["  " + " ".join(str(i) for i in range(self.canvas_size))]
        for idx, row in enumerate(canvas):
            lines.append(f"{idx:>2} " + " ".join(row))
        lines.append("Legend: R=rider S=restaurant C=customer .=empty #=street *=route")
        lines.append("Cell centers are at odd indices; map 0-800 maps to 0-16.")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def render_status(self, system) -> str:
        """Render the status snapshot: funds, riders, orders and consistency."""
        lines = [
            f"Simulation tick: {system.tick}",
            f"System funds: {system.funds}",
            f"Riders: {len(system.riders)}",
        ]
        for rider in system.riders:
            order_ids = [order.id for order in rider.orders] or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_NAMES.get(rider.state, 'unknown')}"
                f" at ({rider.x}, {rider.y}), speed {rider.speed}, orders: {order_ids}")
        pending = [order.id for order in system.order_manager.pending]
        lines.append(f"Pending orders: {pending or 'none'}")
        issues = system.check_consistency()
        if issues:
            lines.append("Consistency warnings:")
            lines.extend(f"  ! {issue}" for issue in issues)
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render a table of all orders."""
        if not orders:
            return "No orders."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Taken':>6} {'Eff':>7} {'Rider':>6} {'Status':<10}")
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            eff = order.efficiency
            eff_text = "-" if eff is None else f"{eff:.2f}"
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} {customer:>12} "
                f"{order.distance:>9.1f} {taken:>6} {eff_text:>7} {rider:>6} {order.status:<10}")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence) -> str:
        """Render every recorded status change of all riders in time order."""
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda entry: (entry["tick"], entry["rider_id"]))
        lines = []
        for entry in entries:
            order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
            state = STATE_NAMES.get(entry["state"], "unknown")
            lines.append(
                f"[tick {entry['tick']:>4}] Rider #{entry['rider_id']:<3} "
                f"{entry['event']:<22} order {order_text:<5} "
                f"pos ({entry['x']},{entry['y']}) state {state}")
        return "\n".join(lines)

    def render_start_result(self, order, rider, new_rider, speed: int,
                            total_ticks: int, total_distance: float,
                            map_text: str) -> str:
        """Render the result of accepting an order via the ``start`` command."""
        lines = [
            f"Order #{order.id} created.",
            f"Restaurant grid cell center: ({order.restaurant_x}, {order.restaurant_y})",
            f"Customer grid cell center: ({order.customer_x}, {order.customer_y})",
            "New rider added: " + (f"yes (Rider #{new_rider.rider_id})" if new_rider else "no"),
            f"Assigned rider: #{rider.rider_id} ({STATE_NAMES.get(rider.state, 'unknown')})",
            f"Speed: {speed} units/tick | Estimated time: {total_ticks} ticks | "
            f"Route distance: {total_distance:.0f}",
            "Route map (rider -> restaurant -> customer):",
            map_text,
        ]
        if len(rider.orders) > 1:
            lines.insert(5, "Note: rider already has queued orders; route shown from current position.")
        return "\n".join(lines)
