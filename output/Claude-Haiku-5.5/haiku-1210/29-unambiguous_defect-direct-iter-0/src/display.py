"""Status displays and ASCII map rendering."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from path_planner import CELL_SIZE, GRID_DIM, MAP_SIZE, manhattan
from rider import STATE_NAMES

SCALE = 50
CANVAS_SIZE = MAP_SIZE // SCALE + 1
Point = Tuple[int, int]


def _to_canvas(x: int, y: int) -> Tuple[int, int]:
    """Convert a map coordinate to (row, col) on the ASCII canvas.

    Each canvas character represents 50 map units. Street intersections
    fall on even rows and columns. The y axis points upward.

    Args:
        x: Map X coordinate.
        y: Map Y coordinate.

    Returns:
        Tuple (row, col).
    """
    col = min(CANVAS_SIZE - 1, max(0, int(x)) // SCALE)
    row = min(CANVAS_SIZE - 1, max(0, MAP_SIZE - int(y)) // SCALE)
    return row, col


class DisplayManager:
    """Produces text output for the command-line interface."""

    LEGEND = (
        "Legend: + intersection  - / | street  R restaurant  "
        "C customer  @ rider  * route"
    )

    def render_map(
        self,
        riders: Iterable[Any],
        orders: Iterable[Any],
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the 8x8 grid map with riders, orders, and an optional route.

        Args:
            riders: Riders to display.
            orders: Orders whose restaurant and customer points are shown.
                Completed orders are skipped.
            route: Optional list of points drawn as a route.

        Returns:
            Multi-line string with the map and legend.
        """
        canvas = [[" "] * CANVAS_SIZE for _ in range(CANVAS_SIZE)]
        for row in range(CANVAS_SIZE):
            for col in range(CANVAS_SIZE):
                if row % 2 == 0 and col % 2 == 0:
                    char = "+"
                elif row % 2 == 0:
                    char = "-"
                elif col % 2 == 0:
                    char = "|"
                else:
                    char = " "
                canvas[row][col] = char

        for x, y in route or []:
            row, col = _to_canvas(x, y)
            if canvas[row][col] in "+-|":
                canvas[row][col] = "*"

        for order in orders:
            if order.status == "completed":
                continue
            row, col = _to_canvas(*order.res_pos)
            canvas[row][col] = "R"
            row, col = _to_canvas(*order.cus_pos)
            canvas[row][col] = "C"

        for rider in riders:
            row, col = _to_canvas(rider.x, rider.y)
            canvas[row][col] = "@"

        lines = []
        for row in range(CANVAS_SIZE):
            label = f"{MAP_SIZE - row * SCALE:>4}" if row % 2 == 0 else "    "
            lines.append(f"{label} " + " ".join(canvas[row]))
        footer = []
        for col in range(CANVAS_SIZE):
            footer.append(str(col // 2) if col % 2 == 0 else " ")
        lines.append("     " + " ".join(footer))
        lines.append("y rows labelled in map units; x columns show grid index (x/100).")
        lines.append(self.LEGEND)
        return "\n".join(lines)

    def status_text(self, time_value: int, funds: int, riders: Sequence[Any]) -> str:
        """Build the system status snapshot.

        Args:
            time_value: Current simulation tick.
            funds: Current fund balance.
            riders: All riders.

        Returns:
            Multi-line status string.
        """
        lines = [
            f"Simulated time: {time_value} ticks",
            f"System funds:   {funds}",
            f"Riders:         {len(riders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x},{rider.y}) "
                f"state={STATE_NAMES.get(rider.state, 'unknown'):<10} "
                f"speed={rider.speed:<3} orders={len(rider.orders)} {order_ids}"
            )
        return "\n".join(lines)

    def orders_text(self, orders: Sequence[Any], now: int) -> str:
        """Build a table of order details.

        Args:
            orders: Orders to show.
            now: Current simulation tick, used for in-progress durations.

        Returns:
            Multi-line table string.
        """
        if not orders:
            return "No orders yet."
        lines = [
            "ID   Start  Restaurant   Customer     Dist  Taken  Rider  Status      Efficiency"
        ]
        for o in orders:
            taken = o.elapsed_time() if o.complete_time is not None else now - o.start_time
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            eff = "-" if o.efficiency is None else f"{o.efficiency}"
            lines.append(
                f"{o.id:<4} {o.start_time:<6} {str(o.res_pos):<12} {str(o.cus_pos):<12} "
                f"{o.distance:<5} {taken:<6} {rider:<6} {o.status:<11} {eff}"
            )
        return "\n".join(lines)

    def riders_log_text(self, riders: Sequence[Any]) -> str:
        """Build a chronological log of all rider status changes.

        Args:
            riders: Riders whose logs are merged.

        Returns:
            Multi-line log string.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        lines = ["Time  Rider  Event                 Order  Location     State"]
        for e in entries:
            order = "-" if e["order_id"] is None else str(e["order_id"])
            lines.append(
                f"{e['time']:<5} #{e['rider_id']:<5} {e['event']:<21} {order:<6} "
                f"({e['x']},{e['y']})".ljust(60)
                + f" {STATE_NAMES.get(e['state'], 'unknown')}"
            )
        return "\n".join(lines)

    def route_summary(self, rider: Any, order: Any, route_len: int, eta_pickup: int) -> str:
        """Describe the assigned route for the start command.

        Args:
            rider: Assigned rider.
            order: The new order.
            route_len: Total route length in units.
            eta_pickup: Estimated ticks to reach the restaurant.

        Returns:
            Multi-line summary string.
        """
        total_ticks = -(-route_len // max(1, rider.speed))
        return "\n".join(
            [
                f"Route for rider #{rider.rider_id}: speed {rider.speed} units/tick",
                f"  Start ({rider.x},{rider.y}) -> restaurant {order.res_pos} "
                f"-> customer {order.cus_pos}",
                f"  Total length: {route_len} units, estimated {total_ticks} ticks",
                f"  Estimated pickup in {eta_pickup} ticks",
            ]
        )

    def grid_cell(self, point: Point) -> str:
        """Format the grid cell (column, row) containing a point.

        Args:
            point: Map point.

        Returns:
            String such as ``(col 1, row 2)``.
        """
        return f"(col {point[0] // CELL_SIZE}, row {point[1] // CELL_SIZE})"

    def distance_text(self, a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return manhattan(a, b)

    def grid_size_text(self) -> str:
        """Describe the map dimensions."""
        return f"{GRID_DIM}x{GRID_DIM} grid, {MAP_SIZE}x{MAP_SIZE} units"
