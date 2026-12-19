"""Status display and ASCII map rendering."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from order_model import ACTIVE_STATUSES, STATUS_COMPLETED, STATUS_PENDING
from rider import STATE_NAMES

MAP_SIZE = 800
MAP_CELLS = 16
CELL_UNITS = MAP_SIZE // MAP_CELLS  # 50 units per displayed cell

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"

LEGEND = ("Legend: R=Rider S=Restaurant C=Customer .=empty #=street "
          "*=route (each cell = 50x50 units, origin top-left)")


def _to_cell(value: int) -> int:
    """Convert a map coordinate into a displayed cell index (0-15)."""
    return min(max(int(value), 0) // CELL_UNITS, MAP_CELLS - 2)


class DisplayManager:
    """Builds text output for the status, orders, rider logs and the map."""

    def render_status(self, funds: int, riders: Sequence[Any], tick: int,
                      pending: int = 0) -> str:
        """Return a snapshot of funds, riders and their orders.

        Args:
            funds: Current system funds.
            riders: Rider objects.
            tick: Current simulated time.
            pending: Number of orders waiting for a rider.

        Returns:
            Multi-line string.
        """
        lines = [
            "=== System Status ===",
            f"Tick: {tick}",
            f"Funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            active = [o.id for o in rider.active_orders()]
            lines.append(
                f"  Rider #{rider.rider_id} | location ({rider.x}, {rider.y}) | "
                f"status: {STATE_NAMES.get(rider.state, 'unknown')} | "
                f"active orders: {len(active)} {active} | all orders: {order_ids}")
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Any]) -> str:
        """Return a table with the details of every order."""
        header = (f"{'ID':>4} | {'Start':>6} | {'Restaurant':<12} | "
                  f"{'Customer':<12} | {'Dist':>5} | {'Taken':>6} | "
                  f"{'Rider':>6} | {'Status':<10}")
        lines = ["=== Orders ===", header, "-" * len(header)]
        count = 0
        for order in orders:
            count += 1
            taken = order.time_taken if order.time_taken is not None else "-"
            rider = order.rider_id if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} | {order.created_tick:>6} | "
                f"{str(order.res_pos):<12} | {str(order.cus_pos):<12} | "
                f"{order.distance:>5} | {str(taken):>6} | "
                f"{str(rider):>6} | {order.status:<10}")
        if count == 0:
            lines.append("No orders yet.")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Any]) -> str:
        """Return every recorded status change for all riders."""
        lines = ["=== Rider Activity Log ==="]
        any_entry = False
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                any_entry = True
                lines.append(
                    f"  [tick {entry['tick']:>4}] {entry['event']:<20} "
                    f"order: {str(entry['order_id']):<5} "
                    f"location: ({entry['x']}, {entry['y']}) "
                    f"state: {entry['state']}")
        if not any_entry:
            lines.append("No activity recorded.")
        return "\n".join(lines)

    def render_map(self, riders: Sequence[Any], orders: Iterable[Any],
                   route: Optional[Sequence[Tuple[int, int]]] = None,
                   start: Optional[Tuple[int, int]] = None) -> str:
        """Render the 16x16 ASCII map.

        Args:
            riders: Riders to show as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are shown.
                Completed orders are skipped.
            route: Optional waypoints drawn as '*' segments.
            start: Start point of the route (drawn as a connected line).

        Returns:
            Multi-line string with the map and a legend.
        """
        grid: List[List[str]] = [
            [SYMBOL_STREET if (col % 2 == 0 or row % 2 == 0) else SYMBOL_EMPTY
             for col in range(MAP_CELLS)]
            for row in range(MAP_CELLS)
        ]
        if route:
            points = ([tuple(start)] if start else []) + [tuple(p) for p in route]
            for a, b in zip(points, points[1:]):
                self._draw_route_segment(grid, a, b)
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            self._place(grid, order.res_pos, SYMBOL_RESTAURANT)
            self._place(grid, order.cus_pos, SYMBOL_CUSTOMER)
        for rider in riders:
            self._place(grid, (rider.x, rider.y), SYMBOL_RIDER)

        lines = ["=== Map ==="]
        lines.extend(" ".join(row) for row in grid)
        lines.append(LEGEND)
        return "\n".join(lines)

    @staticmethod
    def _place(grid: List[List[str]], pos: Tuple[int, int], symbol: str) -> None:
        """Write ``symbol`` into the cell containing ``pos``."""
        row = _to_cell(pos[1])
        col = _to_cell(pos[0])
        grid[row][col] = symbol

    @staticmethod
    def _draw_route_segment(grid: List[List[str]],
                            a: Tuple[int, int], b: Tuple[int, int]) -> None:
        """Draw an axis-aligned route segment as '*' symbols."""
        (x1, y1), (x2, y2) = a, b
        steps = max(abs(x2 - x1), abs(y2 - y1))
        samples = max(1, steps // 25)
        for i in range(samples + 1):
            x = x1 + (x2 - x1) * i / samples
            y = y1 + (y2 - y1) * i / samples
            row = _to_cell(int(y))
            col = _to_cell(int(x))
            if grid[row][col] in (SYMBOL_STREET, SYMBOL_EMPTY):
                grid[row][col] = SYMBOL_ROUTE
