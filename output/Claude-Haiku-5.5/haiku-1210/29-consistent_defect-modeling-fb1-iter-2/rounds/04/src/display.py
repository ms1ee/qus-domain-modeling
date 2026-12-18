"""Display helpers: status text, detail tables and the ASCII map.

The ASCII map is a 16x16 character grid. Each character covers a 50x50 unit
area, so the map shows the 0-750 region of the 800x800 world. Symbols:
    R = rider, S = restaurant, C = customer,
    # = street, . = empty space, * = planned route.
"""

from __future__ import annotations

from typing import Iterable

from order_model import Order
from rider import Rider

MAP_CELLS = 16
CELL_UNITS = 50

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"

Point = tuple[int, int]


class DisplayManager:
    """Renders simulation state as text.

    Attributes:
        ascii_map_size: Width and height of the ASCII map in characters.
    """

    def __init__(self, ascii_map_size: int = MAP_CELLS) -> None:
        """Create the display manager.

        Args:
            ascii_map_size: Number of characters per map side.
        """
        self.ascii_map_size = ascii_map_size

    def _cell(self, value: int) -> int:
        """Convert a map unit coordinate to a character index."""
        return max(0, min(int(value) // CELL_UNITS, self.ascii_map_size - 1))

    def render_status(self, funds: int, riders: Iterable[Rider]) -> str:
        """Return a snapshot of funds and every rider's status."""
        rider_list = list(riders)
        lines = [
            f"System funds: {funds}",
            f"Riders: {len(rider_list)}",
        ]
        for rider in rider_list:
            lines.append(
                f"  Rider #{rider.rider_id}: location=({rider.x}, {rider.y}) "
                f"status={rider.state_name} "
                f"active_orders={rider.active_order_count()} "
                f"speed={rider.speed}"
            )
            order_ids = [str(o.id) for o in rider.orders]
            lines.append(
                "    Orders: " + (", ".join(order_ids) if order_ids else "none")
            )
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Order]) -> str:
        """Return a table of all orders with their key metrics."""
        order_list = list(orders)
        if not order_list:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Status':>11} {'Rider':>6} {'Dist':>8} {'Taken':>6} "
            f"{'Eff':>7}"
        )
        lines = [header, "-" * len(header)]
        for o in order_list:
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4} {o.start_time:>6} "
                f"{str((o.restaurant_x, o.restaurant_y)):>12} "
                f"{str((o.customer_x, o.customer_y)):>12} "
                f"{o.status:>11} {rider:>6} {o.distance:>8.2f} "
                f"{o.time_taken:>6} {o.delivery_efficiency:>7.3f}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Iterable[Rider]) -> str:
        """Return every recorded status change for all riders."""
        lines: list[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no records)")
            for entry in rider.log:
                order = (
                    "-" if entry.get("order_id") is None
                    else f"order {entry['order_id']}"
                )
                lines.append(
                    f"  t={entry['tick']:<5} {entry['event']:<20} {order:<10} "
                    f"at ({entry['x']}, {entry['y']}) state={entry['state']}"
                )
        return "\n".join(lines) if lines else "No riders yet."

    def render_map(
        self,
        riders: Iterable[Rider],
        orders: Iterable[Order],
        route: list[Point] | None = None,
    ) -> str:
        """Render the ASCII map with streets, riders, orders and a route.

        Args:
            riders: Riders to plot as ``R``.
            orders: Active orders whose restaurants (``S``) and customers
                (``C``) are plotted.
            route: Optional polyline of map points (starting at a rider's
                position) drawn with ``*``.

        Returns:
            Multi-line string containing the map and a legend.
        """
        n = self.ascii_map_size
        grid = [[SYMBOL_EMPTY] * n for _ in range(n)]
        for row in range(n):
            for col in range(n):
                x = col * CELL_UNITS
                y = row * CELL_UNITS
                if x % 100 == 0 or y % 100 == 0:
                    grid[row][col] = SYMBOL_STREET

        if route:
            self._draw_route(grid, route)

        for order in orders:
            if not order.is_active:
                continue
            grid[self._cell(order.restaurant_y)][self._cell(order.restaurant_x)] = (
                SYMBOL_RESTAURANT
            )
            grid[self._cell(order.customer_y)][self._cell(order.customer_x)] = (
                SYMBOL_CUSTOMER
            )

        for rider in riders:
            grid[self._cell(rider.y)][self._cell(rider.x)] = SYMBOL_RIDER

        lines = [" ".join(row) for row in grid]
        lines.append(
            "Legend: R=rider S=restaurant C=customer "
            "#=street .=empty *=route (1 char = 50 units)"
        )
        return "\n".join(lines)

    def _draw_route(self, grid: list[list[str]], points: list[Point]) -> None:
        """Draw connected axis-aligned segments between route points."""
        cells = [(self._cell(x), self._cell(y)) for x, y in points]
        if len(cells) == 1:
            cx, cy = cells[0]
            grid[cy][cx] = SYMBOL_ROUTE
            return
        for (c0, r0), (c1, r1) in zip(cells, cells[1:]):
            if c0 == c1:
                for r in range(min(r0, r1), max(r0, r1) + 1):
                    grid[r][c0] = SYMBOL_ROUTE
            elif r0 == r1:
                for c in range(min(c0, c1), max(c0, c1) + 1):
                    grid[r0][c] = SYMBOL_ROUTE
            else:
                # Non axis-aligned segment: step along x then y.
                for c in range(min(c0, c1), max(c0, c1) + 1):
                    grid[r0][c] = SYMBOL_ROUTE
                for r in range(min(r0, r1), max(r0, r1) + 1):
                    grid[r][c1] = SYMBOL_ROUTE
