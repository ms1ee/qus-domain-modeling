"""Status displays and ASCII map rendering."""

from typing import Any, List, Optional, Sequence

from grid_map import GridMap
from order_model import STATUS_COMPLETED
from rider import STATE_NAMES, Rider

ROAD_SYMBOLS = ("+", "-", "|", ".")


class DisplayManager:
    """Renders the system status, order tables, rider logs and the ASCII map.

    Map legend:
        ``+`` street intersection, ``-`` horizontal street, ``|`` vertical street,
        ``.`` restaurant/customer cell center, ``M`` restaurant, ``C`` customer,
        ``*`` planned route, digits rider IDs (last digit).
    """

    def __init__(self, grid: Optional[GridMap] = None) -> None:
        """Create the display manager.

        Args:
            grid: Grid description; defaults to the 800x800 / 8x8 map.
        """
        self.grid = grid or GridMap()
        self.half = self.grid.cell_size // 2
        self.size = 2 * self.grid.grid_dimension + 1

    def _canvas_pos(self, x: int, y: int) -> tuple:
        """Map a coordinate to a canvas index (column, row)."""
        i = min(max(round(x / self.half), 0), self.size - 1)
        j = min(max(round(y / self.half), 0), self.size - 1)
        return i, j

    def _base_symbol(self, i: int, j: int) -> str:
        """Return the static map symbol at a canvas position."""
        if i % 2 == 0 and j % 2 == 0:
            return "+"
        if i % 2 == 1 and j % 2 == 0:
            return "-"
        if i % 2 == 0 and j % 2 == 1:
            return "|"
        return "."

    def render_map(self, riders: Sequence[Rider] = (), routes: Sequence[Sequence[tuple]] = (),
                   orders: Sequence[Any] = ()) -> str:
        """Render the 8x8 grid as ASCII art.

        Args:
            riders: Riders to draw at their current positions.
            routes: Planned routes, each a sequence of (x, y) points.
            orders: Orders whose restaurant/customer markers should be drawn
                (completed orders are skipped).

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = self.size
        rows = [[self._base_symbol(i, j) for i in range(size)] for j in range(size)]
        for route in routes:
            for x, y in route:
                i, j = self._canvas_pos(x, y)
                rows[j][i] = "*"
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            i, j = self._canvas_pos(order.restaurant_x, order.restaurant_y)
            rows[j][i] = "M"
            i, j = self._canvas_pos(order.customer_x, order.customer_y)
            rows[j][i] = "C"
        for rider in riders:
            i, j = self._canvas_pos(rider.x, rider.y)
            rows[j][i] = str(rider.rider_id % 10)

        lines: List[str] = []
        for j in reversed(range(size)):
            label = f"{j * self.half:>4} " if j % 2 == 0 else "     "
            lines.append(label + "".join(rows[j]))
        lines.append("     " + "x: 0 .. 800 (each character = 50 units, y increases upward)")
        lines.append("Legend: + intersection, - / | street, M restaurant, C customer, "
                     "* route, digits = rider IDs")
        return "\n".join(lines)

    def render_status(self, system: Any) -> str:
        """Render funds, rider count and per-rider details.

        Args:
            system: SystemManager instance.

        Returns:
            Multi-line status report.
        """
        riders = system.riders
        lines = [
            f"Simulated time : {system.simulated_time}",
            f"System funds   : {system.funds}",
            f"Riders         : {len(riders)} / max {system.max_riders}",
        ]
        for rider in riders:
            order_ids = ", ".join(str(order.id) for order in rider.orders) or "-"
            lines.append(
                f"  Rider {rider.rider_id:>2} | pos ({rider.x:>3},{rider.y:>3}) | "
                f"state {rider.state_name:<10} | speed {rider.speed:>2} | "
                f"orders {len(rider.orders)} [{order_ids}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table with all order details.

        Args:
            orders: Orders to display.

        Returns:
            Formatted table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            distance = order.distance if order.status == STATUS_COMPLETED else "-"
            lines.append(f"{order.id:>4} {order.start_time:>6} {restaurant:>12} {customer:>12} "
                         f"{str(distance):>9} {time_taken:>6} {rider:>6} {order.status:<12}")
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Rider]) -> str:
        """Render the status change history of every rider.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line log report.
        """
        if not riders:
            return "No riders in the system."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} (current: {rider.state_name})")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<20} order {order:<5} "
                    f"pos ({entry['x']},{entry['y']}) state {STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)

    def render_start_summary(self, order: Any, rider: Rider, new_rider: bool,
                             distance: int, ticks: int) -> str:
        """Render the result of accepting a new order.

        Args:
            order: The created order.
            rider: The rider assigned to the order.
            new_rider: Whether a rider was recruited for this order.
            distance: Planned route length in units.
            ticks: Estimated ticks to complete the route.

        Returns:
            Multi-line summary text.
        """
        lines = [
            f"Order #{order.id} accepted.",
            f"  Restaurant grid center : ({order.restaurant_x}, {order.restaurant_y})",
            f"  Customer grid center   : ({order.customer_x}, {order.customer_y})",
        ]
        if new_rider:
            lines.append(f"  New rider recruited    : rider {rider.rider_id}")
        lines.extend([
            f"  Assigned rider         : {rider.rider_id} (state: {rider.state_name})",
            f"  Rider speed            : {rider.speed} units/tick",
            f"  Route distance         : {distance} units",
            f"  Estimated time         : {ticks} tick(s)",
            "  (estimate starts from the rider's current position)",
        ])
        return "\n".join(lines)
