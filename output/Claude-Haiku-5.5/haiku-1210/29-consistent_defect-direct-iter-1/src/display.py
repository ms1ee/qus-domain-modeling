"""Status display and ASCII map rendering for the command line.

The ASCII map covers the 800x800 unit area with one character per 50 units,
giving 17x17 characters. Intersections of streets fall on even character
indices. Legend: R rider, S restaurant, C customer, # street, . block,
* planned route.
"""

from typing import Iterable, List, Optional, Sequence, Tuple

MAP_SIZE = 800
CHAR_STEP = 50
MAP_CELLS = MAP_SIZE // CHAR_STEP + 1
STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}

Point = Tuple[int, int]


def _cell_index(value: int) -> int:
    """Convert a coordinate to a character index, clamped to the map."""
    return min(MAP_CELLS - 1, max(0, round(value / CHAR_STEP)))


def _segment_points(start: Point, end: Point) -> List[Point]:
    """Return sampled points along a straight segment at character resolution."""
    (x1, y1), (x2, y2) = start, end
    steps = max(abs(x2 - x1), abs(y2 - y1)) // CHAR_STEP
    if steps == 0:
        return [start]
    return [
        (x1 + round((x2 - x1) * i / steps), y1 + round((y2 - y1) * i / steps))
        for i in range(steps + 1)
    ]


class DisplayManager:
    """Renders status reports, order tables, rider logs, and the ASCII map."""

    def render_status(self, funds: int, riders: Sequence, tick: int) -> str:
        """Render the system snapshot.

        Args:
            funds: Current system funds.
            riders: List of Rider objects.
            tick: Current simulated time.

        Returns:
            Multi-line status text.
        """
        lines = [f"Tick: {tick}", f"System funds: {funds}", f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders yet)")
        for rider in riders:
            order_ids = [str(order.id) for order in rider.active_orders()]
            lines.append(
                f"  Rider #{rider.rider_id}: location=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES.get(rider.state, 'unknown')} "
                f"active orders={len(order_ids)} [{', '.join(order_ids) or '-'}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render a table of all orders.

        Args:
            orders: List of Order objects.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Time':>6} {'Rider':>6} {'Status':<11} {'Eff':>6}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            efficiency = "-" if order.efficiency is None else f"{order.efficiency:.2f}"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} {str(order.res_pos):>12} "
                f"{str(order.cus_pos):>12} {order.distance:>6} {time_taken:>6} "
                f"{rider:>6} {order.status:<11} {efficiency:>6}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: List of Rider objects.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders."
        lines: List[str] = []
        for rider in riders:
            lines.append(
                f"Rider #{rider.rider_id} [{STATE_NAMES.get(rider.state, 'unknown')}] "
                f"at ({rider.x}, {rider.y})"
            )
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                location = entry.get("location", ("?", "?"))
                lines.append(
                    f"  t={entry['tick']:>4}  {entry['event']:<22} order {order:<5} "
                    f"at {location}"
                )
        return "\n".join(lines)

    def _base_grid(self) -> List[List[str]]:
        """Create the empty street/block grid."""
        return [
            ["#" if (row % 2 == 0 or col % 2 == 0) else "." for col in range(MAP_CELLS)]
            for row in range(MAP_CELLS)
        ]

    def render_map(
        self,
        riders: Iterable,
        orders: Iterable,
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the ASCII map with riders, active order locations, and route.

        Args:
            riders: Rider objects to plot.
            orders: Order objects; restaurants and customers of non-completed
                orders are plotted.
            route: Optional list of corner points drawn as ``*`` line segments.

        Returns:
            Multi-line map text including axis hints and a legend.
        """
        grid = self._base_grid()
        if route:
            for start, end in zip(route, route[1:]):
                for x, y in _segment_points(start, end):
                    grid[_cell_index(y)][_cell_index(x)] = "*"
        for order in orders:
            if order.status == "completed":
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            grid[_cell_index(ry)][_cell_index(rx)] = "S"
            grid[_cell_index(cy)][_cell_index(cx)] = "C"
        for rider in riders:
            grid[_cell_index(rider.y)][_cell_index(rider.x)] = "R"

        lines: List[str] = []
        for row in range(MAP_CELLS):
            label = f"{row * CHAR_STEP:>4}" if row % 2 == 0 else "    "
            lines.append(f"{label} " + " ".join(grid[row]))
        lines.append("x: 0 (left) to 800 (right); y: 0 (top) to 800 (bottom); 1 char = 50 units")
        lines.append("Legend: R rider  S restaurant  C customer  # street  . block  * route")
        return "\n".join(lines)

    def render_start_result(
        self,
        order,
        rider,
        recruited: bool,
        route: Sequence[Point],
        distance: int,
        eta: int,
        riders: Sequence,
        orders: Sequence,
    ) -> str:
        """Render the result of accepting a new order.

        Args:
            order: The accepted Order.
            rider: The rider assigned to the order.
            recruited: Whether a new rider was added for this order.
            route: Planned route points (rider -> restaurant -> customer).
            distance: Total route length in units.
            eta: Estimated ticks to complete the route.
            riders: All riders (for the map).
            orders: All orders (for the map).

        Returns:
            Multi-line text describing the assignment and route map.
        """
        rx, ry = order.res_pos
        cx, cy = order.cus_pos
        lines = [
            f"Order #{order.id} accepted.",
            f"Restaurant grid point: ({rx}, {ry})",
            f"Customer grid point: ({cx}, {cy})",
            f"New rider added: {'yes' if recruited else 'no'}",
            f"Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y}), "
            f"speed {rider.speed} units/tick",
            f"Route distance: {distance} units, estimated time: {eta} tick(s)",
            "Route map:",
            self.render_map(riders, orders, route),
        ]
        return "\n".join(lines)
