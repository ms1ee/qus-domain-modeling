"""Status, order and map rendering for the command-line interface."""

from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import Order
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]


def rider_status_label(rider: Rider) -> str:
    """Return a human-readable status label for a rider.

    Args:
        rider: The rider to describe.
    """
    if rider.state == 0 and rider.active_orders():
        return "assigned"
    return STATE_NAMES.get(rider.state, "unknown")


class DisplayManager:
    """Renders status snapshots, order tables and the ASCII map.

    The ASCII map is 16x16 characters, each character covering 50x50 units.
    Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
    '.' empty, '*' planned route.
    """

    MAP_CELLS = 16
    UNITS_PER_CELL = 50
    RIDER = "R"
    RESTAURANT = "S"
    CUSTOMER = "C"
    STREET = "#"
    EMPTY = "."
    ROUTE = "*"

    def _cell(self, x: int, y: int) -> Tuple[int, int]:
        """Return the (row, col) map cell for a coordinate.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        limit = self.MAP_CELLS - 1
        col = min(max(x, 0) // self.UNITS_PER_CELL, limit)
        row = min(max(y, 0) // self.UNITS_PER_CELL, limit)
        return row, col

    @staticmethod
    def _sample_segment(a: Point, b: Point) -> List[Point]:
        """Sample points along an axis-aligned segment.

        Args:
            a: Start point.
            b: End point.
        """
        (ax, ay), (bx, by) = a, b
        if ax == bx and ay != by:
            step = 1 if by > ay else -1
            points = [(ax, ay + step * i) for i in range(0, abs(by - ay) + 1, 10)]
        elif ay == by and ax != bx:
            step = 1 if bx > ax else -1
            points = [(ax + step * i, ay) for i in range(0, abs(bx - ax) + 1, 10)]
        else:
            return [a, b]
        points.append(b)
        return points

    def render_map(
        self,
        riders: Iterable[Rider],
        orders: Iterable[Order],
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant and customer points are drawn
                (completed orders are skipped).
            route: Optional list of route points drawn as a connected line.

        Returns:
            The multi-line map string.
        """
        size = self.MAP_CELLS
        grid = [[self.EMPTY] * size for _ in range(size)]
        for row in range(size):
            for col in range(size):
                if row % 2 == 0 or col % 2 == 0:
                    grid[row][col] = self.STREET

        if route:
            for a, b in zip(route, route[1:]):
                for x, y in self._sample_segment(a, b):
                    row, col = self._cell(x, y)
                    if grid[row][col] in (self.STREET, self.EMPTY):
                        grid[row][col] = self.ROUTE
            if route:
                row, col = self._cell(*route[0])
                grid[row][col] = self.ROUTE

        for order in orders:
            if order.status == "completed":
                continue
            row, col = self._cell(*order.res_pos)
            grid[row][col] = self.RESTAURANT
            row, col = self._cell(*order.cus_pos)
            grid[row][col] = self.CUSTOMER

        for rider in riders:
            row, col = self._cell(rider.x, rider.y)
            grid[row][col] = self.RIDER

        lines = [f"y={row * self.UNITS_PER_CELL:>3} |" + "".join(line) for row, line in enumerate(grid)]
        lines.append("Legend: R rider, S restaurant, C customer, # street, * route, . empty")
        lines.append("Each character covers 50x50 units (x=0 at left, y=0 at top).")
        return "\n".join(lines)

    def render_status(self, funds: int, riders: Sequence[Rider]) -> str:
        """Render a system status snapshot.

        Args:
            funds: Current system funds.
            riders: All riders.

        Returns:
            Multi-line status text.
        """
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        if not riders:
            lines.append("No riders recruited yet.")
        for rider in riders:
            order_ids = [order.id for order in rider.active_orders()]
            lines.append(
                f"  Rider #{rider.rider_id}: location ({rider.x}, {rider.y}), "
                f"status {rider_status_label(rider)}, speed {rider.speed}, "
                f"active orders {len(order_ids)} {order_ids}, "
                f"history {len(rider.orders)}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        lines = [
            "ID   Start  Restaurant  Customer    Distance  Time   Rider  Status",
        ]
        for order in orders:
            taken = order.time_taken()
            taken_text = str(taken) if taken is not None else "in progress"
            rider_text = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:<4} {order.created_tick:<6} "
                f"({order.res_pos[0]},{order.res_pos[1]})".ljust(30)
                + f"({order.cus_pos[0]},{order.cus_pos[1]})".ljust(12)
                + f"{order.distance:<9} {taken_text:<6} {rider_text:<6} {order.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Rider]) -> str:
        """Render the status change history of all riders.

        Args:
            riders: Riders whose logs are displayed.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} {order_text:<12} "
                    f"at ({entry['x']}, {entry['y']}) state={STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)
