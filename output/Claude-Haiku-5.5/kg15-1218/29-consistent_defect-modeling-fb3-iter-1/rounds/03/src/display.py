"""Status display and ASCII map rendering.

The ASCII map shows the 800x800 map as a 16x16 character grid, where each
character covers 50x50 units. Street lines (multiples of 100) appear as '#'
rows and columns. Grid-point locations (points at integer hundreds) are
shown as 'S' for restaurants, 'C' for customers and 'R' for riders. Routes
are drawn with '*'.
"""

from typing import Iterable, List, Optional, Sequence, Tuple

from config import CONFIG

Point = Tuple[int, int]


class DisplayManager:
    """Formats status tables, logs and the ASCII map.

    Attributes:
        map_size: Side length of the map in units.
        symbol_map: Mapping from element names to display characters.
    """

    def __init__(self) -> None:
        """Create the display manager with the configured map size."""
        self.map_size = CONFIG["map_size"]
        self.symbol_map = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route": "*",
        }

    def format_status(self, system) -> str:
        """Describe funds, time, and every rider with its orders.

        Args:
            system: SystemManager instance.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"System funds: {system.funds}",
            f"Simulated time: {system.current_time} ticks",
            f"Rider count: {len(system.riders)}",
        ]
        if not system.riders:
            lines.append("  (no riders)")
        for rider in system.riders:
            order_ids = [str(o.id) for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x},{rider.y}) "
                f"status={rider.status_name()} "
                f"active_orders={rider.active_order_count()} "
                f"orders=[{', '.join(order_ids) or '-'}]")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Render a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Distance':>9} {'Taken':>6} "
                  f"{'Rider':>6} {'Status':>10}")
        lines = [header, "-" * len(header)]
        for order in orders:
            res = f"({order.res_pos[0]},{order.res_pos[1]})"
            cus = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            taken = order.time_taken if order.time_taken is not None else "-"
            rider = order.rider_id if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {res:>12} {cus:>12} "
                f"{order.distance:>9.0f} {str(taken):>6} {str(rider):>6} "
                f"{order.status:>10}")
        return "\n".join(lines)

    def format_rider_log(self, riders: Iterable) -> str:
        """Render every detailed status-change record of every rider.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line log text.
        """
        lines: List[str] = []
        for rider in riders:
            for entry in rider.details:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"[t={entry['time']}] Rider #{entry['rider_id']} "
                    f"{entry['event']} order={order} "
                    f"at ({entry['x']},{entry['y']}) state={entry['state']}")
        return "\n".join(lines) if lines else "No rider activity recorded."

    def _cell(self, x: int, y: int, size: int) -> Tuple[int, int]:
        """Map a map coordinate to a (row, col) index of the character grid."""
        col = min(max(int(x), 0) // (CONFIG["cell_size"] // 2), size - 1)
        row = min(max(int(y), 0) // (CONFIG["cell_size"] // 2), size - 1)
        return row, col

    def render_map(self, riders: Iterable = (), orders: Iterable = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') points
                should be shown.
            route: Optional list of points drawn as '*'.

        Returns:
            Multi-line map text.
        """
        size = self.map_size // (CONFIG["cell_size"] // 2)
        grid = [[self.symbol_map["empty"]] * size for _ in range(size)]
        for row in range(size):
            for col in range(size):
                if row % 2 == 0 or col % 2 == 0:
                    grid[row][col] = self.symbol_map["street"]

        for point in route or []:
            row, col = self._cell(point[0], point[1], size)
            grid[row][col] = self.symbol_map["route"]

        for order in orders:
            row, col = self._cell(order.res_pos[0], order.res_pos[1], size)
            grid[row][col] = self.symbol_map["restaurant"]
            row, col = self._cell(order.cus_pos[0], order.cus_pos[1], size)
            grid[row][col] = self.symbol_map["customer"]

        for rider in riders:
            row, col = self._cell(rider.x, rider.y, size)
            grid[row][col] = self.symbol_map["rider"]

        lines = ["".join(row) for row in grid]
        legend = ("Legend: R=rider S=restaurant C=customer "
                  "#=street .=empty *=route")
        return "\n".join(lines) + "\n" + legend
