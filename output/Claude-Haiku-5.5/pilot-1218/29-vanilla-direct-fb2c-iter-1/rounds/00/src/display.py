"""Status display and ASCII map rendering."""

from typing import Iterable, List, Optional, Sequence, Tuple

from path_planner import MAP_SIZE

Point = Tuple[int, int]

CANVAS_STEP = 50
CANVAS_SIZE = MAP_SIZE // CANVAS_STEP + 1  # 17 characters per axis
STREET_MARK = "#"
EMPTY_MARK = "."
ROUTE_MARK = "*"
RIDER_MARK = "R"
RESTAURANT_MARK = "S"
CUSTOMER_MARK = "C"


def _to_index(value: int) -> int:
    """Map a coordinate (0-800) to a canvas index (0-16), rounding."""
    index = (int(value) + CANVAS_STEP // 2) // CANVAS_STEP
    return max(0, min(CANVAS_SIZE - 1, index))


class DisplayManager:
    """Renders the ASCII map and textual status reports."""

    @staticmethod
    def build_base_grid() -> List[List[str]]:
        """Return the empty map: streets '#' on grid lines, '.' elsewhere.

        Canvas index ``i`` corresponds to coordinate ``i * 50``; even
        indices are grid lines (multiples of 100).
        """
        grid: List[List[str]] = []
        for row in range(CANVAS_SIZE):
            line = []
            for col in range(CANVAS_SIZE):
                is_street = row % 2 == 0 or col % 2 == 0
                line.append(STREET_MARK if is_street else EMPTY_MARK)
            grid.append(line)
        return grid

    @staticmethod
    def _place(grid: List[List[str]], point: Point, mark: str) -> None:
        """Write ``mark`` at the canvas cell closest to ``point``."""
        row = _to_index(point[1])
        col = _to_index(point[0])
        grid[row][col] = mark

    @staticmethod
    def _draw_segment(grid: List[List[str]], start: Point,
                      end: Point) -> None:
        """Draw an axis-aligned route segment with ROUTE_MARK."""
        row_a, col_a = _to_index(start[1]), _to_index(start[0])
        row_b, col_b = _to_index(end[1]), _to_index(end[0])
        if row_a == row_b:
            for col in range(min(col_a, col_b), max(col_a, col_b) + 1):
                grid[row_a][col] = ROUTE_MARK
        elif col_a == col_b:
            for row in range(min(row_a, row_b), max(row_a, row_b) + 1):
                grid[row][col_a] = ROUTE_MARK
        else:
            grid[row_a][col_a] = ROUTE_MARK
            grid[row_b][col_b] = ROUTE_MARK

    def render_map(self, riders: Iterable = (),
                   orders: Iterable = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the 8x8 cell map with riders, orders and an optional route.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '.' empty, '*' planned route.

        Args:
            riders: Riders to show.
            orders: Orders whose restaurant/customer points are shown.
            route: Optional polyline of corner points to draw.

        Returns:
            Multi-line string containing the map and legend.
        """
        grid = self.build_base_grid()
        if route:
            for start, end in zip(route, route[1:]):
                self._draw_segment(grid, start, end)
        for order in orders:
            self._place(grid, order.res_pos, RESTAURANT_MARK)
            self._place(grid, order.cus_pos, CUSTOMER_MARK)
        for rider in riders:
            self._place(grid, rider.position, RIDER_MARK)

        lines = ["Map (y increases downward, 1 char = 50 units):"]
        for row_index, row in enumerate(grid):
            label = f"{row_index * CANVAS_STEP:>4} "
            lines.append(label + " ".join(row))
        lines.append("Legend: R rider, S restaurant, C customer, "
                     "# street, . empty, * route")
        return "\n".join(lines)

    def render_status(self, funds: int, riders: Sequence) -> str:
        """Render funds, rider count and each rider's details.

        Args:
            funds: Current system funds.
            riders: Rider list.

        Returns:
            Multi-line status report.
        """
        lines = [f"System funds: {funds}", f"Riders: {len(riders)}"]
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y})"
                f" status={rider.state_name} orders={len(rider.orders)}"
                f" order_ids={order_ids} speed={rider.speed}")
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render a table of all orders.

        Args:
            orders: Order history.

        Returns:
            Multi-line order report.
        """
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            time_taken = (order.time_taken
                          if order.time_taken is not None else "-")
            rider_text = (f"#{order.rider_id}"
                          if order.rider_id is not None else "-")
            lines.append(
                f"Order #{order.id}: start_tick={order.start_tick} "
                f"restaurant={order.raw_res_pos} "
                f"customer={order.raw_cus_pos} "
                f"distance={order.distance} time_taken={time_taken} "
                f"rider={rider_text} status={order.status}")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: Rider list.

        Returns:
            Multi-line event report.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = (entry["order_id"]
                              if entry["order_id"] is not None else "-")
                lines.append(
                    f"  t={entry['time']:>5} {entry['event']:<22} "
                    f"order={order_text} at ({entry['x']}, {entry['y']}) "
                    f"state={entry['state']}")
        if not lines:
            return "No riders on duty."
        return "\n".join(lines)
