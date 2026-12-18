"""Status display and ASCII map visualisation.

The map shows 17x17 points (a 16x16 cell grid) covering 0-800 units with a
step of 50 units per character. Symbols:
    R: rider            S: restaurant (active order)
    C: customer (active order)  *: planned route
    #: street           .: empty space / intersection
"""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from order_model import STATUS_COMPLETED
from path_planner import CELL_SIZE, MAP_SIZE

Point = Tuple[int, int]

STEP = 50


class DisplayManager:
    """Produces text output for the status, order, rider and map views."""

    def __init__(self, system) -> None:
        """Create a display bound to a SystemManager.

        Args:
            system: The SystemManager whose state is displayed.
        """
        self.system = system

    def status_text(self) -> str:
        """Return a snapshot of funds, riders and their order lists."""
        riders = self.system.riders
        idle = len(self.system.idle_riders())
        lines = [
            f"System funds : {self.system.funds}",
            f"Current tick : {self.system.current_tick}",
            f"Riders       : {len(riders)} (idle: {idle})",
            f"Pending      : {len(self.system.order_manager.pending)} order(s)",
        ]
        for rider in riders:
            order_list = ", ".join(
                f"#{order.id}({order.status})" for order in rider.orders
            ) or "none"
            lines.append(
                f"  Rider {rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={rider.state_name()} "
                f"active_orders={rider.active_order_count()} "
                f"orders=[{order_list}]"
            )
        return "\n".join(lines)

    def orders_text(self) -> str:
        """Return a table with details for every order."""
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>7} {'Taken':>6} {'Rider':>6} {'Status':>11}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = "-" if order.rider_id is None else str(order.rider_id)
            taken = "-" if order.time_taken is None else str(order.time_taken)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>7.1f} {taken:>6} {rider:>6} "
                f"{order.status:>11}"
            )
        return "\n".join(lines)

    def riders_text(self) -> str:
        """Return the status change log of every rider."""
        riders = self.system.riders
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick={entry['tick']:>5} event={entry['event']:<22} "
                    f"order={order:>5} pos=({entry['x']}, {entry['y']}) "
                    f"state={entry['state']}"
                )
        return "\n".join(lines)

    def render_map(self, route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            route: Optional list of points (starting point first) drawn as
                connected line segments.

        Returns:
            Multi-line string containing the map.
        """
        cells = MAP_SIZE // STEP  # 16
        size = cells + 1  # 17 points per axis
        grid: List[List[str]] = []
        for row in range(size):
            y = MAP_SIZE - row * STEP
            line = []
            for col in range(size):
                x = col * STEP
                on_intersection = x % CELL_SIZE == 0 and y % CELL_SIZE == 0
                on_street = x % CELL_SIZE == 0 or y % CELL_SIZE == 0
                line.append("#" if on_street and not on_intersection else ".")
            grid.append(line)

        def put(point: Point, symbol: str) -> None:
            col = int(round(point[0] / STEP))
            row = int(round((MAP_SIZE - point[1]) / STEP))
            if 0 <= row < size and 0 <= col < size:
                grid[row][col] = symbol

        if route:
            for start, end in zip(route, route[1:]):
                self._draw_segment(start, end, put)
            put(route[0], "*")

        for order in self.system.order_manager.orders:
            if order.status == STATUS_COMPLETED:
                continue
            put(order.res_pos, "S")
            put(order.cus_pos, "C")

        for rider in self.system.riders:
            put((rider.x, rider.y), "R")

        lines = ["     +" + "-" * size + "+"]
        for row in range(size):
            y = MAP_SIZE - row * STEP
            label = f"{y:>4} " if y % CELL_SIZE == 0 else "     "
            lines.append(f"{label}|" + "".join(grid[row]) + "|")
        lines.append("     +" + "-" * size + "+")
        lines.append("     x: 0 .. 800 (1 char = 50 units), y increases upwards")
        lines.append("     R=rider S=restaurant C=customer #=street *=route .=empty")
        return "\n".join(lines)

    @staticmethod
    def _draw_segment(start: Point, end: Point, put) -> None:
        """Draw an axis-aligned segment with '*' markers."""
        sx, sy = start
        ex, ey = end
        if sx == ex:
            low, high = sorted((sy, ey))
            for y in range(low, high + 1, 10):
                put((sx, y), "*")
        elif sy == ey:
            low, high = sorted((sx, ex))
            for x in range(low, high + 1, 10):
                put((x, sy), "*")
