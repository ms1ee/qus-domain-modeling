"""Status, order, log and ASCII map rendering."""

import math
from typing import Any, Iterable, List, Optional, Sequence

from config import CELL_SIZE, GRID_SIZE, MAP_SIZE
from geometry import Point
from path_planner import PathPlanner
from rider import Rider

CANVAS_MAX = GRID_SIZE * 2  # index of the last canvas cell (16)
EMPTY = "."
INTERSECTION = "+"
H_STREET = "-"
V_STREET = "|"
ROUTE = "*"
RESTAURANT = "R"
CUSTOMER = "C"


def rider_symbol(rider_id: int) -> str:
    """Return the map letter for a rider (a..z, cycling)."""
    return chr(ord("a") + (rider_id - 1) % 26)


class DisplayManager:
    """Formats system state as text for the command-line interface."""

    @staticmethod
    def render_status(funds: int, tick: int, riders: Sequence[Rider]) -> str:
        """Return the system snapshot: funds, tick, and every rider."""
        lines = [
            f"Funds: {funds}    Tick: {tick}    Riders: {len(riders)}",
            "-" * 60,
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            lines.append(
                f"Rider #{rider.rider_id}: pos=({rider.x},{rider.y}) "
                f"state={rider.state_name} speed={rider.speed} "
                f"orders={len(rider.orders)} special={rider.special_case}"
            )
            for order in rider.orders:
                lines.append(
                    f"    - order #{order.id}: {order.status} "
                    f"restaurant={order.res_pos} customer={order.cus_pos}"
                )
        return "\n".join(lines)

    @staticmethod
    def render_orders(orders: Sequence[Any]) -> str:
        """Return a table of all orders with timing and distance details."""
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Taken':>6} {'Rider':>6}  Status"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {str(order.res_pos):>12} "
                f"{str(order.cus_pos):>12} {order.distance:>6} {taken:>6} "
                f"{rider:>6}  {order.status}"
            )
        return "\n".join(lines)

    @staticmethod
    def render_rider_logs(riders: Sequence[Rider]) -> str:
        """Return every recorded status change for all riders."""
        if not riders:
            return "No riders on duty."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} history:")
            if not rider.log:
                lines.append("    (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"    t={entry['time']:<5} {entry['event']:<22} order={order:<6} "
                    f"pos=({entry['x']},{entry['y']}) state={entry['state']}"
                )
        return "\n".join(lines)

    @staticmethod
    def _canvas_pos(point: Point) -> tuple:
        """Map a coordinate to (row, col) on the ASCII canvas (1 char = 50 units)."""
        col = round(point[0] * CANVAS_MAX / MAP_SIZE)
        row = CANVAS_MAX - round(point[1] * CANVAS_MAX / MAP_SIZE)
        col = max(0, min(CANVAS_MAX, col))
        row = max(0, min(CANVAS_MAX, row))
        return row, col

    def render_map(
        self,
        riders: Sequence[Rider],
        orders: Iterable[Any],
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Draw the 8x8 grid map with streets, riders, active orders and a route.

        Legend: + intersection, - | streets, . empty space, R restaurant,
        C customer, a-z riders, * planned route.

        Args:
            riders: Riders to plot.
            orders: Orders whose non-completed endpoints are plotted.
            route: Optional polyline to highlight.

        Returns:
            Multi-line string containing the map and legend.
        """
        size = CANVAS_MAX + 1
        canvas = [[EMPTY] * size for _ in range(size)]
        for j in range(GRID_SIZE + 1):
            for i in range(GRID_SIZE + 1):
                canvas[CANVAS_MAX - 2 * j][2 * i] = INTERSECTION
        for j in range(GRID_SIZE + 1):
            for i in range(GRID_SIZE):
                canvas[CANVAS_MAX - 2 * j][2 * i + 1] = H_STREET
        for i in range(GRID_SIZE + 1):
            for j in range(GRID_SIZE):
                canvas[CANVAS_MAX - 2 * j - 1][2 * i] = V_STREET

        if route:
            for a, b in zip(route, route[1:]):
                ra, ca = self._canvas_pos(a)
                rb, cb = self._canvas_pos(b)
                if ra == rb:
                    for c in range(min(ca, cb), max(ca, cb) + 1):
                        canvas[ra][c] = ROUTE
                elif ca == cb:
                    for r in range(min(ra, rb), max(ra, rb) + 1):
                        canvas[r][ca] = ROUTE
            if len(route) == 1:
                r, c = self._canvas_pos(route[0])
                canvas[r][c] = ROUTE

        for order in orders:
            if order.status == "completed":
                continue
            r, c = self._canvas_pos(order.res_pos)
            canvas[r][c] = RESTAURANT
            r, c = self._canvas_pos(order.cus_pos)
            canvas[r][c] = CUSTOMER

        for rider in riders:
            r, c = self._canvas_pos(rider.position)
            canvas[r][c] = rider_symbol(rider.rider_id)

        lines = []
        for row_index, row in enumerate(canvas):
            y_value = (CANVAS_MAX - row_index) * (CELL_SIZE // 2)
            label = f"{y_value:>4} " if row_index % 2 == 0 else "     "
            lines.append(label + " ".join(row))
        legend = (
            "Legend: + intersection  - | street  . empty  R restaurant  "
            "C customer  a-z rider  * route"
        )
        note = "x: 0 (left) to 800 (right), y: 800 (top) to 0 (bottom), 1 char = 50 units"
        return "\n".join(lines + ["", legend, note])

    @staticmethod
    def render_route_summary(rider: Rider, route: Sequence[Point], queued: int) -> str:
        """Return speed, distance and estimated time for a rider's route."""
        length = PathPlanner.path_length(route)
        speed = max(1, rider.speed)
        eta = math.ceil(length / speed) if length else 0
        note = f" (queued behind {queued} order(s))" if queued else ""
        return (
            f"Route for rider #{rider.rider_id}{note}: speed={rider.speed} units/tick, "
            f"distance={length} units, estimated time={eta} tick(s)"
        )
