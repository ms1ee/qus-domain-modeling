"""Status text, ASCII map and log rendering.

The ASCII map is a 16x16 character grid. Each character represents 50x50
units, so street lines (multiples of 100) fall on even character indices.
Symbols: R rider, S restaurant, C customer, # street, . empty, * route.
"""

from typing import Any, List, Sequence, Tuple

from rider import STATE_NAMES

STREET_SPACING = 100
LEGEND = "Legend: R rider  S restaurant  C customer  # street  . empty  * route"


class DisplayManager:
    """Builds textual status reports and map visualisations.

    Attributes:
        map_dimension: Number of characters per map row and column (16).
    """

    def __init__(self, map_dimension: int = 16, map_size: int = 800) -> None:
        """Create a display manager.

        Args:
            map_dimension: Character grid size (16).
            map_size: Coordinate system size in units (800).

        Raises:
            ValueError: If the map size is not divisible by the dimension.
        """
        if map_dimension <= 0 or map_size % map_dimension != 0:
            raise ValueError("map_size must be divisible by map_dimension")
        self.map_dimension = map_dimension
        self.map_size = map_size
        self.cell_units = map_size // map_dimension

    def _to_char(self, x: int, y: int) -> Tuple[int, int]:
        """Convert a coordinate to (column, row) character indices."""
        last = self.map_dimension - 1
        col = min(max(int(x) // self.cell_units, 0), last)
        row = min(max(int(y) // self.cell_units, 0), last)
        return col, row

    def _put(self, grid: List[List[str]], x: int, y: int, symbol: str) -> None:
        """Place a symbol on the character grid at coordinate (x, y)."""
        col, row = self._to_char(x, y)
        grid[row][col] = symbol

    def _base_grid(self) -> List[List[str]]:
        """Return an empty character grid with streets drawn as '#'."""
        grid: List[List[str]] = []
        for row in range(self.map_dimension):
            line = []
            for col in range(self.map_dimension):
                on_street = (col * self.cell_units) % STREET_SPACING == 0 \
                    or (row * self.cell_units) % STREET_SPACING == 0
                line.append("#" if on_street else ".")
            grid.append(line)
        return grid

    def _draw_route(self, grid: List[List[str]], points: Sequence[Tuple[int, int]]) -> None:
        """Draw a connected route as '*' characters onto the grid."""
        step = max(1, self.cell_units // 5)
        for start, end in zip(points, points[1:]):
            if start == end:
                continue
            (ax, ay), (bx, by) = start, end
            if ax == bx:
                lo, hi = sorted((ay, by))
                for value in range(lo, hi + 1, step):
                    self._put(grid, ax, value, "*")
            elif ay == by:
                lo, hi = sorted((ax, bx))
                for value in range(lo, hi + 1, step):
                    self._put(grid, value, ay, "*")
            self._put(grid, ax, ay, "*")
            self._put(grid, bx, by, "*")
        if points:
            self._put(grid, points[0][0], points[0][1], "*")
            self._put(grid, points[-1][0], points[-1][1], "*")

    def _frame(self, grid: List[List[str]]) -> str:
        """Render a character grid with y-coordinate labels."""
        lines = []
        for row_index, row in enumerate(grid):
            label = f"{row_index * self.cell_units:>4} "
            lines.append(label + " ".join(row))
        return "\n".join(lines)

    def render_map(self, riders: Sequence[Any], orders: Sequence[Any]) -> str:
        """Render the full city map with riders and unfinished orders.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') points are
                shown while they are unfinished.

        Returns:
            Multi-line map string including legend.
        """
        grid = self._base_grid()
        for order in orders:
            if order.status != "completed":
                self._put(grid, order.restaurant_x, order.restaurant_y, "S")
                self._put(grid, order.customer_x, order.customer_y, "C")
        for rider in riders:
            self._put(grid, rider.x, rider.y, "R")
        return self._frame(grid) + "\n" + LEGEND

    def render_route_preview(self, result: dict, speed: int) -> str:
        """Render the response for a newly accepted order.

        Args:
            result: Dictionary returned by SystemManager.start_order.
            speed: Rider speed in units per tick.

        Returns:
            Multi-line text with grid coordinates, rider info and route map.
        """
        order = result["order"]
        rider = result["rider"]
        grid = self._base_grid()
        self._draw_route(grid, result["route"])
        self._put(grid, order.restaurant_x, order.restaurant_y, "S")
        self._put(grid, order.customer_x, order.customer_y, "C")
        lines = [
            f"Order #{order.id} accepted.",
            f"Restaurant grid point: ({order.restaurant_x}, {order.restaurant_y})",
            f"Customer grid point: ({order.customer_x}, {order.customer_y})",
            f"New rider recruited: {'yes' if result['new_rider'] else 'no'}",
            f"Assigned rider: #{rider.rider_id} | speed: {speed} units/tick",
            f"Route distance: {order.distance:.0f} units | "
            f"estimated time: {result['estimated_ticks']} ticks",
            "Route map:",
            self._frame(grid),
            LEGEND,
        ]
        return "\n".join(lines)

    def render_status(self, funds: int, riders: Sequence[Any], current_time: int) -> str:
        """Render the system snapshot.

        Args:
            funds: Current system funds.
            riders: All riders.
            current_time: Current simulated tick.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Simulated time: tick {current_time}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            active = [o for o in rider.orders if o.status not in ("completed",)]
            order_text = ", ".join(f"#{o.id}({o.status})" for o in active) or "none"
            lines.append(
                f"  Rider #{rider.rider_id} | location: ({rider.x}, {rider.y}) | "
                f"status: {STATE_NAMES.get(rider.state, 'unknown')} | "
                f"assigned orders: {len(active)} | orders: {order_text}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} | {'Start':>6} | {'Restaurant':>12} | {'Customer':>12} | "
                  f"{'Distance':>8} | {'Time':>6} | {'Rider':>6} | Status")
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            time_text = str(order.time_taken) if order.time_taken is not None else "-"
            rider_text = (f"#{order.assigned_rider_id}"
                          if order.assigned_rider_id is not None else "-")
            lines.append(
                f"{order.id:>4} | {order.start_time:>6} | {restaurant:>12} | "
                f"{customer:>12} | {order.distance:>8.0f} | {time_text:>6} | "
                f"{rider_text:>6} | {order.status}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Any]) -> str:
        """Render the status-change history of all riders.

        Args:
            riders: Riders whose logs are displayed.

        Returns:
            Multi-line text with one entry per recorded event.
        """
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} history:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = (f"order #{entry['order_id']}"
                              if entry["order_id"] is not None else "-")
                lines.append(
                    f"  t={entry['time']:>5} | {entry['event']:<22} | {order_text:<10} | "
                    f"location ({entry['x']}, {entry['y']}) | "
                    f"state {STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)
