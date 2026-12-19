"""Status display and ASCII map visualisation."""

from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import Order, STATUS_COMPLETED
from path_planner import GridMap
from rider import Rider, STATE_NAMES

Point = Tuple[int, int]

SYM_EMPTY = "."
SYM_STREET = "#"
SYM_RIDER = "R"
SYM_RESTAURANT = "S"
SYM_CUSTOMER = "C"
SYM_BLANK = " "


class DisplayManager:
    """Formats system state and renders the command-line map.

    The map shows each intersection (multiple of 100 on both axes) as '.',
    with one character per 50 units, so an 8x8 cell map becomes a 17x17
    character canvas (nodes at even indices). Route and street points are
    drawn as '#', restaurants as 'S', customers as 'C' and riders as 'R'.

    Attributes:
        grid_map: Grid description used for coordinate scaling.
    """

    def __init__(self, grid_map: Optional[GridMap] = None) -> None:
        """Create the display manager.

        Args:
            grid_map: Optional grid description; defaults to 800x800 map.
        """
        self.grid_map = grid_map or GridMap()

    def _col_row(self, x: int, y: int) -> Tuple[int, int]:
        """Convert map units to (row, column) canvas indices."""
        scale = 2.0 / self.grid_map.cell_size
        return int(y * scale + 0.5), int(x * scale + 0.5)

    def render_map(self, riders: Sequence[Rider] = (), orders: Iterable[Order] = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') markers should be shown
                    (completed orders are skipped).
            route: Optional list of points drawn as '#'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = self.grid_map.grid_size * 2 + 1
        canvas = [[SYM_BLANK] * size for _ in range(size)]
        for row in range(0, size, 2):
            for col in range(0, size, 2):
                canvas[row][col] = SYM_EMPTY

        if route:
            for x, y in route:
                row, col = self._col_row(x, y)
                if 0 <= row < size and 0 <= col < size:
                    canvas[row][col] = SYM_STREET

        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            row, col = self._col_row(order.restaurant_x, order.restaurant_y)
            canvas[row][col] = SYM_RESTAURANT
            row, col = self._col_row(order.customer_x, order.customer_y)
            canvas[row][col] = SYM_CUSTOMER

        for rider in riders:
            row, col = self._col_row(rider.x, rider.y)
            if 0 <= row < size and 0 <= col < size:
                canvas[row][col] = SYM_RIDER

        lines = ["".join(row).rstrip() for row in canvas]
        lines.append("")
        lines.append("Legend: R=Rider  S=Restaurant  C=Customer  .=Intersection  #=Route/Street")
        return "\n".join(lines)

    def format_status(self, system) -> str:
        """Format the system status snapshot.

        Args:
            system: SystemManager instance.

        Returns:
            Multi-line status text with funds, rider details and their orders.
        """
        riders = system.riders
        lines = [
            f"Simulated time : {system.tick_count} ticks",
            f"System funds   : {system.funds}",
            f"Riders         : {len(riders)}",
            f"Pending orders : {system.pending_order_count()}",
        ]
        for rider in riders:
            active = rider.active_orders()
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status {rider.state_name}, active orders {len(active)}, "
                f"total orders {len(rider.orders)}"
            )
            for order in active:
                lines.append(
                    f"      Order #{order.id} [{order.status}] "
                    f"restaurant {order.restaurant} -> customer {order.customer}"
                )
        return "\n".join(lines)

    def format_orders(self, orders: Iterable[Order]) -> str:
        """Format the order table.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line text table.
        """
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':>12} {'Eff.':>6}")
        lines: List[str] = [header, "-" * len(header)]
        count = 0
        for order in orders:
            count += 1
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str((order.restaurant_x, order.restaurant_y)):>12} "
                f"{str((order.customer_x, order.customer_y)):>12} "
                f"{order.distance:>9.1f} {taken:>6} {rider:>6} "
                f"{order.status:>12} {order.efficiency:>6.2f}"
            )
        if count == 0:
            lines.append("No orders yet.")
        return "\n".join(lines)

    def format_rider_logs(self, riders: Iterable[Rider]) -> str:
        """Format every recorded status change for all riders.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line text describing each event.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("    (no events)")
            for entry in rider.log:
                order_text = "" if entry["order_id"] is None else f" order #{entry['order_id']}"
                lines.append(
                    f"    t={entry['time']:<5} {entry['event']:<22}{order_text}"
                    f" at ({entry['x']}, {entry['y']}) state={STATE_NAMES.get(entry['state'], '?')}"
                )
        if not lines:
            lines.append("No riders yet.")
        return "\n".join(lines)
