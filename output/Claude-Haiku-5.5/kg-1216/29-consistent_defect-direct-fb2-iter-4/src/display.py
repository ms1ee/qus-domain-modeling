"""Status displays and the ASCII map visualisation."""

from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import Order
from rider import Rider

Point = Tuple[int, int]


class DisplayManager:
    """Renders status reports, order/rider tables and the ASCII map.

    The ASCII map is 16x16 characters.  Each character covers 50 units, so
    grid lines (multiples of 100) fall on even indices and form the streets.

    Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
    '.' empty space, '*' planned route.
    """

    MAP_CELLS = 16
    UNITS_PER_CELL = 50
    STREET = "#"
    EMPTY = "."
    RIDER = "R"
    RESTAURANT = "S"
    CUSTOMER = "C"
    ROUTE = "*"

    def _index(self, value: int) -> int:
        """Map a coordinate (0-800) to a map index (0-15)."""
        return min(max(int(value) // self.UNITS_PER_CELL, 0), self.MAP_CELLS - 1)

    def render_status(self, funds: int, riders: Sequence[Rider], tick: int) -> str:
        """Return the system status snapshot.

        Args:
            funds: Current system funds.
            riders: All riders.
            tick: Current simulated time.

        Returns:
            Multi-line status text.
        """
        active_total = sum(len(rider.active_orders()) for rider in riders)
        lines = [
            "=== System Status ===",
            f"Simulated tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)} | active orders: {active_total}",
        ]
        for rider in riders:
            active = rider.active_orders()
            lines.append(
                f"  Rider {rider.rider_id:>3} | position ({rider.x}, {rider.y}) | "
                f"state: {rider.state_name} | assigned orders: {len(rider.orders)} | "
                f"active: {len(active)}"
            )
            for order in rider.orders:
                lines.append(
                    f"      order #{order.id} [{order.status}] "
                    f"restaurant {order.res_pos} -> customer {order.cus_pos}"
                )
        if not riders:
            lines.append("  (no riders on duty)")
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Order]) -> str:
        """Return a table of all orders with timing and efficiency data.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>8} {'Taken':>6} {'Eff':>6} {'Rider':>6} {'Status':>11}"
        )
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            eff = f"{order.efficiency:.2f}" if order.completed_tick is not None else "-"
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.created_tick:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>8} {taken:>6} {eff:>6} {rider:>6} {order.status:>11}"
            )
        if len(lines) == 3:
            lines.append("(no orders yet)")
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Rider]) -> str:
        """Return the chronological status-change log of every rider.

        Args:
            riders: Riders whose logs are displayed.

        Returns:
            Multi-line log text.
        """
        lines = ["=== Rider Event Log ==="]
        entries: List[Tuple[int, int, str]] = []
        for rider in riders:
            for index, entry in enumerate(rider.log):
                entries.append((entry["tick"], rider.rider_id * 1_000_000 + index, _format_entry(rider.rider_id, entry)))
        entries.sort(key=lambda item: (item[0], item[1]))
        lines.extend(text for _, _, text in entries)
        if len(lines) == 1:
            lines.append("(no events yet)")
        return "\n".join(lines)

    def render_map(
        self,
        riders: Sequence[Rider],
        orders: Sequence[Order],
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Return the 16x16 ASCII map with streets, riders and orders.

        Args:
            riders: Riders to plot as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are plotted.
            route: Optional polyline (starting at a rider position) drawn as '*'.

        Returns:
            Multi-line map text including a legend.
        """
        size = self.MAP_CELLS
        grid = [[self.EMPTY] * size for _ in range(size)]

        for row in range(size):
            for col in range(size):
                if row % 2 == 0 or col % 2 == 0:
                    grid[row][col] = self.STREET

        if route:
            for start, end in zip(route, route[1:]):
                self._draw_segment(grid, start, end, self.ROUTE)

        for order in orders:
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            grid[self._index(ry)][self._index(rx)] = self.RESTAURANT
            grid[self._index(cy)][self._index(cx)] = self.CUSTOMER

        for rider in riders:
            grid[self._index(rider.y)][self._index(rider.x)] = self.RIDER

        lines = [
            "=== Map (1 char = 50 units; y rows top->bottom, x columns left->right) ==="
        ]
        for row_index, row in enumerate(grid):
            lines.append(f"{row_index * self.UNITS_PER_CELL:>4} " + " ".join(row))
        lines.append(
            "Legend: R rider | S restaurant | C customer | # street | "
            "* planned route | . empty"
        )
        return "\n".join(lines)

    def _draw_segment(self, grid: List[List[str]], start: Point, end: Point, symbol: str) -> None:
        """Draw an axis-aligned segment onto the grid using ``symbol``."""
        if start[0] == end[0]:
            col = self._index(start[0])
            low = min(self._index(start[1]), self._index(end[1]))
            high = max(self._index(start[1]), self._index(end[1]))
            for row in range(low, high + 1):
                grid[row][col] = symbol
        elif start[1] == end[1]:
            row = self._index(start[1])
            low = min(self._index(start[0]), self._index(end[0]))
            high = max(self._index(start[0]), self._index(end[0]))
            for col in range(low, high + 1):
                grid[row][col] = symbol


def _format_entry(rider_id: int, entry: dict) -> str:
    """Format a single rider log entry as a line of text."""
    order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
    state_names = {0: "idle", 1: "picking up", 2: "delivering"}
    return (
        f"  [tick {entry['tick']:>5}] Rider {rider_id:>3} | {entry['event']:<22} | "
        f"order {order:>5} | position ({entry['x']}, {entry['y']}) | "
        f"state {state_names.get(entry['state'], 'unknown')}"
    )
