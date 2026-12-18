"""Status text formatting and the ASCII map visualisation.

The ASCII map has a resolution of 50 units per character, so the 800x800
coordinate system becomes a 17x17 character grid.  Street lines (multiples of
100) are drawn with '#', cell interiors with '.', restaurants with 'S',
customers with 'C', riders with 'R' and planned routes with '*'.
"""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from rider import STATE_NAMES

RESOLUTION = 50
SIZE = 17
STREET = "#"
EMPTY = "."
RESTAURANT = "S"
CUSTOMER = "C"
RIDER = "R"
ROUTE = "*"
COMPLETED = "completed"


class DisplayManager:
    """Builds textual status reports and the command-line map."""

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    @staticmethod
    def _cell(point: Tuple[int, int]) -> Tuple[int, int]:
        """Return the ``(column, row)`` character index of a map point."""
        col = min(max(point[0] // RESOLUTION, 0), SIZE - 1)
        row = min(max(point[1] // RESOLUTION, 0), SIZE - 1)
        return col, row

    def _draw_route(self, grid: List[List[str]], start: Tuple[int, int],
                    end: Tuple[int, int]) -> None:
        """Draw an axis-aligned line segment onto street/empty cells only."""
        ax, ay = start
        bx, by = end
        steps = max(1, max(abs(bx - ax), abs(by - ay)) // RESOLUTION)
        for i in range(steps + 1):
            px = ax + (bx - ax) * i // steps
            py = ay + (by - ay) * i // steps
            col, row = self._cell((px, py))
            if grid[row][col] in (STREET, EMPTY):
                grid[row][col] = ROUTE

    def render_map(self, riders: Iterable[Any] = (),
                   orders: Iterable[Any] = (),
                   route: Optional[Sequence[Tuple[int, int]]] = None) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurants ('S') and customers ('C')
                are shown unless completed.
            route: Optional polyline to draw with '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        grid = [[STREET if (r % 2 == 0 or c % 2 == 0) else EMPTY
                 for c in range(SIZE)] for r in range(SIZE)]

        if route and len(route) > 1:
            for start, end in zip(route, route[1:]):
                self._draw_route(grid, start, end)

        for order in orders:
            if order.status == COMPLETED:
                continue
            col, row = self._cell(order.res_pos)
            grid[row][col] = RESTAURANT
            col, row = self._cell(order.cus_pos)
            grid[row][col] = CUSTOMER

        for rider in riders:
            col, row = self._cell((rider.x, rider.y))
            grid[row][col] = RIDER

        lines = []
        for row in reversed(range(SIZE)):
            label = f"{row * RESOLUTION:>4} " if row % 2 == 0 else "     "
            lines.append(label + " ".join(grid[row]))
        lines.append("     " + " ".join(
            f"{c * RESOLUTION // 100}" if c % 2 == 0 else " "
            for c in range(SIZE)))
        lines.append("Legend: R=rider S=restaurant C=customer "
                     "#=street .=empty *=route")
        lines.append("Axes: x left->right, y bottom->top (0-800)")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    @staticmethod
    def format_status(funds: int, riders: Sequence[Any], tick: int) -> str:
        """Return the system status snapshot.

        Args:
            funds: Current fund balance.
            riders: Rider list.
            tick: Current simulated time.
        """
        lines = [f"=== System Status (tick {tick}) ===",
                 f"Funds: {funds}",
                 f"Riders: {len(riders)}"]
        for rider in riders:
            state = STATE_NAMES.get(rider.state, str(rider.state))
            special = " special" if rider.special_case else ""
            lines.append(
                f"  Rider #{rider.rider_id} | pos ({rider.x}, {rider.y}) | "
                f"status: {state} | orders: {len(rider.orders)}{special}")
            for order in rider.orders:
                lines.append(
                    f"      - order #{order.id}: restaurant {order.res_pos} "
                    f"-> customer {order.cus_pos} [{order.status}]")
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders: Sequence[Any]) -> str:
        """Return a table of all orders with delivery metrics.

        Args:
            orders: Order objects to display.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Dist':>8} {'Taken':>6} "
                  f"{'Rider':>6} {'Status':<11}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.res_pos):>12} "
                f"{str(o.cus_pos):>12} {o.distance:>8} {taken:>6} "
                f"{rider:>6} {o.status:<11}")
        return "\n".join(lines)

    @staticmethod
    def format_rider_events(riders: Sequence[Any]) -> str:
        """Return every recorded status change for all riders.

        Args:
            riders: Rider objects whose logs should be shown.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        lines = []
        for e in entries:
            order = "-" if e["order_id"] is None else f"#{e['order_id']}"
            state = STATE_NAMES.get(e["state"], str(e["state"]))
            lines.append(
                f"t={e['time']:>5} | rider #{e['rider_id']:<3} | "
                f"{e['event']:<22} | order {order:<5} | "
                f"pos ({e['x']}, {e['y']}) | {state}")
        return "\n".join(lines)
