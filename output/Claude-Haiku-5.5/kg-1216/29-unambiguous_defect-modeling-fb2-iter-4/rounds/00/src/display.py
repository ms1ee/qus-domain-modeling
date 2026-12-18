"""Status display and ASCII map rendering.

Map legend:
    +  intersection          -  horizontal street     |  vertical street
    .  city block (empty)    R  restaurant (active order)
    C  customer (active order)   *  planned route
    0-9  rider (last digit of rider id)

Each map character represents 50 units, so the 800x800 area maps onto a
17x17 character canvas with the origin (0, 0) at the bottom-left corner.
"""

from typing import Any, Iterable, List, Optional

import config
import globalvar
from path_planner import Route
from rider import STATE_NAMES

_ROUTE_OVERWRITABLE = set("+-|.")
_ORDER_DONE = {"completed", "cancelled"}


class DisplayManager:
    """Renders system status, orders, rider logs and the ASCII map."""

    def __init__(self) -> None:
        """Create a display manager (stateless)."""
        self.canvas_size = config.GRID_DIMENSION * 2 + 1

    @staticmethod
    def _cell(x: int, y: int) -> tuple:
        """Convert map coordinates to (row, col) on the character canvas."""
        half = config.CELL_SIZE // 2
        col = (int(x) * 2 + half) // config.CELL_SIZE
        row = ((config.MAP_SIZE - int(y)) * 2 + half) // config.CELL_SIZE
        return row, col

    def _put(self, canvas: List[List[str]], x: int, y: int, symbol: str) -> None:
        """Place a symbol at map coordinates if within the canvas."""
        row, col = self._cell(x, y)
        if 0 <= row < self.canvas_size and 0 <= col < self.canvas_size:
            canvas[row][col] = symbol

    def _mark_route(self, canvas: List[List[str]], waypoints: Iterable[Any]) -> None:
        """Draw route segments with '*' over street characters."""
        points = list(waypoints)
        for a, b in zip(points, points[1:]):
            ra, ca = self._cell(a[0], a[1])
            rb, cb = self._cell(b[0], b[1])
            if ra == rb:
                for col in range(min(ca, cb), max(ca, cb) + 1):
                    if canvas[ra][col] in _ROUTE_OVERWRITABLE:
                        canvas[ra][col] = "*"
            elif ca == cb:
                for row in range(min(ra, rb), max(ra, rb) + 1):
                    if canvas[row][ca] in _ROUTE_OVERWRITABLE:
                        canvas[row][ca] = "*"

    def render_map(self, riders: Optional[List[Any]] = None,
                   orders: Optional[List[Any]] = None,
                   route: Optional[Route] = None) -> str:
    """Render the 8x8 grid with riders, active orders and an optional route.

        Args:
            riders: Riders to display (defaults to global riders).
            orders: Orders to display (defaults to global orders).
            route: Optional route to overlay as '*' characters.

        Returns:
            The multi-line map string.
        """
        if riders is None:
            riders = globalvar.get_value("riders") or []
        if orders is None:
            orders = globalvar.get_value("orders") or []

        size = self.canvas_size
        canvas: List[List[str]] = []
        for row in range(size):
            line = []
            for col in range(size):
                if row % 2 == 0 and col % 2 == 0:
                    line.append("+")
                elif row % 2 == 0:
                    line.append("-")
                elif col % 2 == 0:
                    line.append("|")
                else:
                    line.append(".")
            canvas.append(line)

        if route is not None:
            self._mark_route(canvas, route.waypoints)
        for order in orders:
            if order.status in _ORDER_DONE:
                continue
            self._put(canvas, order.restaurant_x, order.restaurant_y, "R")
            self._put(canvas, order.customer_x, order.customer_y, "C")
        for rider in riders:
            self._put(canvas, rider.x, rider.y, str(rider.rider_id % 10))

        lines = ["Map (y increases upward; each node = 100 units):"]
        for row_index, row in enumerate(canvas):
            if row_index % 2 == 0:
                label = f"{config.MAP_SIZE - (row_index // 2) * config.CELL_SIZE:>4} "
            else:
                label = "     "
            lines.append(label + "".join(row))
        lines.append("     x: 0 (left) ... 800 (right)")
        lines.append("Legend: + intersection  - | street  . block  R restaurant  "
                     "C customer  * route  0-9 rider")
        return "\n".join(lines)

    def render_status(self) -> str:
        """Render a snapshot of funds, clock and all riders."""
        funds = int(globalvar.get_value("funds") or 0)
        tick = int(globalvar.get_value("current_tick") or 0)
        riders = globalvar.get_value("riders") or []
        lines = [
            f"Current tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            state = STATE_NAMES.get(rider.state, "unknown")
            order_ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"  Rider {rider.rider_id:>2} | position ({rider.x}, {rider.y}) | "
                f"status {state:<10} | orders {len(rider.orders)} [{order_ids}]"
            )
        return "\n".join(lines)

    def render_orders(self) -> str:
        """Render a table of all orders."""
        orders = globalvar.get_value("orders") or []
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Status':<12} {'Start':>6} {'Restaurant':<12} "
                  f"{'Customer':<12} {'Distance':>9} {'Taken':>6} {'Rider':>6}")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            lines.append(
                f"{order.id:>4} {order.status:<12} {order.start_time:>6} "
                f"{restaurant:<12} {customer:<12} {order.distance:>9.1f} "
                f"{taken:>6} {rider:>6}"
            )
        return "\n".join(lines)

    def render_rider_logs(self) -> str:
        """Render every recorded status change for all riders."""
        riders = globalvar.get_value("riders") or []
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                state = STATE_NAMES.get(entry["state"], "unknown")
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"  [tick {entry['tick']:>4}] {entry['event']:<22} "
                    f"order={order:<4} pos=({entry['x']},{entry['y']}) status={state}"
                )
        return "\n".join(lines)
