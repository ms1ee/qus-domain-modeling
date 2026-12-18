"""Status displays and ASCII map visualisation."""

from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import STATUS_COMPLETED
from path_planner import PathPlanner
from rider import STATE_NAMES

Point = Tuple[int, int]

UNITS_PER_CHAR = 50
STREET_CHAR = "#"
EMPTY_CHAR = "."
RIDER_CHAR = "R"
RESTAURANT_CHAR = "S"
CUSTOMER_CHAR = "C"
ROUTE_CHAR = "*"


class DisplayManager:
    """Renders system status, rider logs, order tables and the ASCII map.

    The map is a 16x16 character grid; each character covers 50x50 units of the
    800x800 coordinate system. Street lines (multiples of 100) are drawn with
    ``#``, other cells with ``.``.

    Attributes:
        map_display_size: Number of characters per map side (16).
        planner: Path planner used to build route polylines.
    """

    def __init__(self, map_display_size: int = 16) -> None:
        self.map_display_size = map_display_size
        self.planner = PathPlanner()

    def _to_cell(self, x: int, y: int) -> Tuple[int, int]:
        """Convert a coordinate into a (row, column) index on the character map."""
        col = min(max(x // UNITS_PER_CHAR, 0), self.map_display_size - 1)
        row = min(max(y // UNITS_PER_CHAR, 0), self.map_display_size - 1)
        return row, col

    def render_status(self, system) -> str:
        """Return a snapshot of funds, riders and their orders."""
        lines = [
            "=== System Status ===",
            f"Current tick : {system.current_tick}",
            f"System funds : {system.funds}",
            f"Rider count  : {len(system.riders)}",
        ]
        for rider in system.riders:
            active = rider.active_orders()
            ids = ", ".join(str(order.id) for order in active) or "-"
            state_name = STATE_NAMES.get(rider.state, "unknown")
            lines.append(
                f"  Rider #{rider.rider_id:<3} at ({rider.x}, {rider.y})  "
                f"status={state_name:<10} active_orders={len(active)} [{ids}]"
            )
        return "\n".join(lines)

    def render_orders(self, order_manager) -> str:
        """Return a table of all orders with timing and assignment details."""
        if not order_manager.orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} | {'Start':>5} | {'Restaurant':>12} | {'Customer':>12} | "
            f"{'Distance':>8} | {'Taken':>5} | {'Rider':>5} | Status"
        )
        lines = [header, "-" * len(header)]
        for order in order_manager.orders:
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} | {order.start_time:>5} | {restaurant:>12} | {customer:>12} | "
                f"{order.distance:>8.1f} | {taken:>5} | {rider:>5} | {order.status}"
            )
        return "\n".join(lines)

    def render_rider_log(self, system) -> str:
        """Return every recorded status change for every rider."""
        lines: List[str] = []
        for rider in system.riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<20} | order {order:>4} | "
                    f"pos ({entry['x']}, {entry['y']}) | state {STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines) if lines else "No riders yet."

    def render_map(self, system, route: Optional[Sequence[Point]] = None) -> str:
        """Render the 16x16 ASCII map with riders, orders and an optional route.

        Args:
            system: Object exposing ``riders`` and ``order_manager``.
            route: Optional polyline of points to draw with ``*``.

        Returns:
            The multi-line map string including a legend.
        """
        size = self.map_display_size
        grid: List[List[str]] = []
        for row in range(size):
            y = row * UNITS_PER_CHAR
            line = []
            for col in range(size):
                x = col * UNITS_PER_CHAR
                on_street = x % 100 == 0 or y % 100 == 0
                line.append(STREET_CHAR if on_street else EMPTY_CHAR)
            grid.append(line)

        def put(x: int, y: int, symbol: str) -> None:
            row, col = self._to_cell(x, y)
            grid[row][col] = symbol

        for x, y in route or []:
            put(x, y, ROUTE_CHAR)
        for order in system.order_manager.orders:
            if order.status != STATUS_COMPLETED:
                put(order.customer_x, order.customer_y, CUSTOMER_CHAR)
                put(order.restaurant_x, order.restaurant_y, RESTAURANT_CHAR)
        for rider in system.riders:
            put(rider.x, rider.y, RIDER_CHAR)

        lines = ["     " + " ".join(f"{c * UNITS_PER_CHAR // 100:>1}" if c * UNITS_PER_CHAR % 100 == 0 else " " for c in range(size))]
        for row in range(size):
            label = f"{row * UNITS_PER_CHAR:>4} "
            lines.append(label + " ".join(grid[row]))
        lines.append("Legend: R=Rider  S=Restaurant  C=Customer  #=Street  .=Empty  *=Route")
        return "\n".join(lines)

    def render_route(self, system, stops: Sequence[Point]) -> str:
        """Render the street route through ``stops`` as a map with ``*`` marks.

        Args:
            system: System object for riders and orders.
            stops: Ordered points, for example rider, restaurant, customer.

        Returns:
            The map string showing the route.
        """
        points = self.planner.route_through(stops)
        return self.render_map(system, route=points)
