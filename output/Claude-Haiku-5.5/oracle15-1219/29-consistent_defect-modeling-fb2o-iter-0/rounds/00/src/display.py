"""Status display and ASCII map rendering."""

from __future__ import annotations

from typing import Iterable, List, Optional

from order_model import STATUS_COMPLETED
from path_planner import CELL_SIZE, Route
from rider import STATE_NAMES


class DisplayManager:
    """Produces text output for the status, orders, rider logs and map.

    The ASCII map samples the 800x800 area every 50 units, giving a
    17x17 character grid (a 16x16 cell grid). Symbols:
        R rider, S restaurant, C customer, # street, * route, . empty.
    """

    def __init__(self, map_size: int = 800, step: int = 50) -> None:
        """Create a display manager.

        Args:
            map_size: Side length of the map in units.
            step: Sampling distance in units between map characters.

        Raises:
            ValueError: If map_size is not a multiple of step.
        """
        if step <= 0 or map_size % step != 0:
            raise ValueError("map_size must be a positive multiple of step")
        self.map_size = map_size
        self.step = step
        self.points_per_axis = map_size // step + 1

    def _to_index(self, value: int) -> int:
        """Map a coordinate to the nearest character index."""
        index = (int(value) + self.step // 2) // self.step
        return max(0, min(index, self.points_per_axis - 1))

    def _put(self, grid: List[List[str]], x: int, y: int, symbol: str) -> None:
        """Place ``symbol`` at the character nearest to (x, y)."""
        grid[self._to_index(y)][self._to_index(x)] = symbol

    def _draw_route(self, grid: List[List[str]], points: Iterable) -> None:
        """Draw axis-aligned route segments with '*' on empty or street cells."""
        points = list(points)

        def mark(row: int, col: int) -> None:
            if grid[row][col] in (".", "#"):
                grid[row][col] = "*"

        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            c1, c2 = self._to_index(x1), self._to_index(x2)
            r1, r2 = self._to_index(y1), self._to_index(y2)
            if c1 == c2:
                for row in range(min(r1, r2), max(r1, r2) + 1):
                    mark(row, c1)
            elif r1 == r2:
                for col in range(min(c1, c2), max(c1, c2) + 1):
                    mark(r1, col)
        if points:
            mark(self._to_index(points[0][1]), self._to_index(points[0][0]))

    def render_map(self, riders: Iterable, orders: Iterable,
                   route: Optional[Route] = None) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to display.
            orders: Orders whose restaurant/customer markers are shown
                (completed orders are hidden).
            route: Optional route drawn with '*'.

        Returns:
            A multi-line string.
        """
        n = self.points_per_axis
        grid = [["." for _ in range(n)] for _ in range(n)]
        for row in range(n):
            for col in range(n):
                if (col * self.step) % CELL_SIZE == 0 or \
                        (row * self.step) % CELL_SIZE == 0:
                    grid[row][col] = "#"
        if route is not None:
            self._draw_route(grid, route.points)
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            self._put(grid, order.restaurant_x, order.restaurant_y, "S")
            self._put(grid, order.customer_x, order.customer_y, "C")
        for rider in riders:
            self._put(grid, rider.x, rider.y, "R")

        header_cells = []
        for col in range(n):
            x = col * self.step
            header_cells.append(str(x // CELL_SIZE) if x % CELL_SIZE == 0
                                else " ")
        lines = ["      x/100: " + "".join(header_cells)]
        for row in range(n):
            label = f"{row * self.step:>4} "
            lines.append(label + " " + "".join(grid[row]))
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "#=street *=route .=empty")
        lines.append("(y grows downward, one character = "
                     f"{self.step} units)")
        return "\n".join(lines)

    def render_status(self, system) -> str:
        """Render funds, rider count and each rider's state and orders.

        Args:
            system: SystemManager instance.

        Returns:
            A multi-line string.
        """
        lines = [
            f"System funds: {system.funds}",
            f"Current tick: {system.current_tick}",
            f"Pending orders: {system.pending_order_count()}",
            f"Riders: {len(system.riders)}",
        ]
        for rider in system.riders:
            lines.append(
                f"  Rider #{rider.rider_id}: location ({rider.x}, {rider.y}), "
                f"status {STATE_NAMES.get(rider.state, 'unknown')}, "
                f"active orders {rider.active_order_count()}, "
                f"total orders {len(rider.orders)}"
            )
            for order in rider.orders:
                lines.append(
                    f"      order #{order.id}: {order.status}, "
                    f"restaurant {order.restaurant_pos}, "
                    f"customer {order.customer_pos}"
                )
        return "\n".join(lines)

    def render_orders(self, orders: Iterable) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            A multi-line string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = [
            "ID  | Start | Restaurant | Customer   | Distance | Time | "
            "Rider | Status"
        ]
        for order in orders:
            time_taken = "-" if order.time_taken is None else order.time_taken
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:<3} | {order.start_time:>5} | "
                f"{str(order.restaurant_pos):<10} | "
                f"{str(order.customer_pos):<10} | "
                f"{order.distance:>8.1f} | {str(time_taken):>4} | "
                f"{rider:<5} | {order.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Iterable) -> str:
        """Render the status change history of every rider.

        Args:
            riders: Riders whose logs should be displayed.

        Returns:
            A multi-line string.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = ("-" if entry.get("order_id") is None
                              else f"#{entry['order_id']}")
                lines.append(
                    f"  tick {entry.get('tick', 0):>4} | "
                    f"{entry['event']:<22} | order {order_text:<5} | "
                    f"location ({entry.get('x')}, {entry.get('y')}) | "
                    f"state {STATE_NAMES.get(entry.get('state'), '?')}"
                )
        if not lines:
            return "No riders yet."
        return "\n".join(lines)
