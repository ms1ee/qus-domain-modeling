"""Display helpers: textual status reports and ASCII map rendering."""

import math
from typing import Any, Iterable, List, Optional, Sequence, Tuple

from rider import STATE_NAMES

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Place an order: restaurant then customer (0-800)
  status               (st) Funds, riders and their orders
  orders               (o)  All order details
  riders               (r)  Rider status-change log
  map                  (m)  ASCII map of riders and orders
  tick [n]             (t)  Advance the simulation by n ticks (default 1)
  save                      Save state to dispatch_state.json
  history              (hist) Show command history
  help                 (h, ?) Show this help
  quit                 (q, exit) Exit the program
Each command is followed by one simulation tick."""


class DisplayManager:
    """Builds human readable reports and the ASCII map."""

    def __init__(self, map_size: int = 800, cell_size: int = 100) -> None:
        """Create a display for a square map.

        Args:
            map_size: Side length of the map in coordinate units.
            cell_size: Size of one grid cell in coordinate units.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.half_cell = cell_size // 2
        self.nodes = map_size // self.half_cell + 1

    def _to_col_row(self, x: int, y: int) -> Tuple[int, int]:
        """Map a coordinate to a character column and row (y grows downward)."""
        col = int(round(x / self.half_cell))
        row = int(round(y / self.half_cell))
        col = min(max(col, 0), self.nodes - 1)
        row = min(max(row, 0), self.nodes - 1)
        return col, row

    def render_map(self, riders: Iterable[Any], orders: Iterable[Any],
                   route: Optional[Sequence[Tuple[int, int]]] = None) -> str:
        """Render the street grid with riders, restaurants, customers and route.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '.' empty block, '*' planned route.

        Args:
            riders: Riders to draw.
            orders: Orders whose pickup and drop-off points are drawn.
            route: Optional list of points to draw as a connected path.

        Returns:
            The multi-line map string.
        """
        n = self.nodes
        grid = [
            ["#" if (row % 2 == 0 or col % 2 == 0) else "." for col in range(n)]
            for row in range(n)
        ]
        for x, y in route or []:
            col, row = self._to_col_row(x, y)
            grid[row][col] = "*"
        for order in orders:
            if order.status == "completed":
                continue
            col, row = self._to_col_row(order.restaurant_x, order.restaurant_y)
            grid[row][col] = "S"
            col, row = self._to_col_row(order.customer_x, order.customer_y)
            grid[row][col] = "C"
        for rider in riders:
            col, row = self._to_col_row(rider.x, rider.y)
            grid[row][col] = "R"
        lines = ["".join(row) for row in grid]
        lines.append("Legend: R=rider S=restaurant C=customer #=street "
                     ".=block *=planned route")
        lines.append("Map 800x800 units, one character = 50 units, "
                     "y grows downward")
        return "\n".join(lines)

    def format_status(self, system: Any) -> str:
        """Return the system snapshot: funds, riders and their orders."""
        lines = [
            "=== System Status ===",
            f"Simulated time: {system.current_time}",
            f"Funds: {system.funds}",
            f"Riders: {len(system.riders)}",
            f"Orders awaiting pickup: {len(system.order_manager.awaiting_pickup())}",
        ]
        for rider in system.riders:
            active = rider.active_orders()
            ids = [str(order.id) for order in active] or ["-"]
            lines.append(
                f"  Rider #{rider.rider_id} | location=({rider.x}, {rider.y}) "
                f"| status={rider.state_name()} | active orders={len(active)} "
                f"| order ids={','.join(ids)}"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Any]) -> str:
        """Return a table with the details of every order."""
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':<10}")
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>9} {taken:>6} "
                f"{rider:>6} {order.status:<10}"
            )
        return "\n".join(lines)

    def format_rider_log(self, riders: Sequence[Any]) -> str:
        """Return every recorded status change for all riders."""
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else entry["order_id"]
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} "
                    f"order={order!s:<5} pos=({entry['x']}, {entry['y']}) "
                    f"state={state}"
                )
        return "\n".join(lines)

    def format_start_result(self, order: Any, new_rider: Optional[Any],
                            rider: Any, route: Sequence[Tuple[int, int]]) -> str:
        """Return the summary shown after an order is accepted."""
        steps = max(len(route) - 1, 0)
        speed = max(rider.speed, 1)
        eta = math.ceil(steps / speed) if steps else 0
        recruit = (f"New rider recruited: #{new_rider.rider_id}"
                   if new_rider is not None else "New rider recruited: no")
        lines = [
            f"Order #{order.id} accepted.",
            f"Restaurant grid point: ({order.restaurant_x}, {order.restaurant_y})",
            f"Customer grid point:   ({order.customer_x}, {order.customer_y})",
            recruit,
            f"Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y}), "
            f"status={rider.state_name()}, active orders={len(rider.active_orders())}",
            f"Route: {steps} units, speed {speed} units/tick, "
            f"estimated {eta} tick(s)",
        ]
        return "\n".join(lines)
