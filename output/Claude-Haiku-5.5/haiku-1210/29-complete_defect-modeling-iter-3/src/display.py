"""Status display and ASCII map rendering."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from path_planner import GRID_SIZE, MAP_SIZE, Point, to_grid_index

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
CONNECTOR_HORIZONTAL = "-"
CONNECTOR_VERTICAL = "|"
ROUTE_NODE = "+"


class DisplayManager:
    """Renders the map, status snapshots, order tables and rider logs.

    The ASCII canvas uses one character per grid node and per connector,
    so an 8x8 grid produces a 15x15 canvas. Row 0 of the output is the top
    row (largest y index).
    """

    def __init__(self, map_width: int = MAP_SIZE, map_height: int = MAP_SIZE) -> None:
        """Create a display manager.

        Args:
            map_width: Logical map width in units.
            map_height: Logical map height in units.
        """
        self.map_width = map_width
        self.map_height = map_height

    @staticmethod
    def _row(grid_y: int) -> int:
        """Return the canvas row for a grid row index."""
        return 2 * (GRID_SIZE - 1 - grid_y)

    @staticmethod
    def _col(grid_x: int) -> int:
        """Return the canvas column for a grid column index."""
        return 2 * grid_x

    def _canvas_pos(self, point: Point) -> Tuple[int, int]:
        """Return the (row, column) canvas position of a map point."""
        return self._row(to_grid_index(point[1])), self._col(to_grid_index(point[0]))

    def _draw_segment(self, canvas: List[List[str]], start: Point, end: Point) -> None:
        """Draw a connector between two adjacent route nodes."""
        start_row, start_col = self._canvas_pos(start)
        end_row, end_col = self._canvas_pos(end)
        if start_row == end_row and start_col != end_col:
            canvas[start_row][min(start_col, end_col) + 1] = CONNECTOR_HORIZONTAL
        elif start_col == end_col and start_row != end_row:
            canvas[min(start_row, end_row) + 1][start_col] = CONNECTOR_VERTICAL

    def render_map(
        self,
        riders: Optional[Iterable[Any]] = None,
        markers: Optional[Iterable[Tuple[Point, str]]] = None,
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the city map as ASCII text.

        Args:
            riders: Riders whose positions are shown with 'R'.
            markers: Extra ``(point, symbol)`` pairs, e.g. 'S' and 'C'.
            route: Ordered points (starting at the rider) drawn as connected
                line segments.

        Returns:
            Multi-line string with the rendered map and legend.
        """
        size = 2 * GRID_SIZE - 1
        canvas = [[" "] * size for _ in range(size)]
        for grid_y in range(GRID_SIZE):
            for grid_x in range(GRID_SIZE):
                is_street = grid_x % 2 == 0 or grid_y % 2 == 0
                symbol = SYMBOL_STREET if is_street else SYMBOL_EMPTY
                canvas[self._row(grid_y)][self._col(grid_x)] = symbol

        if route:
            points = list(route)
            for start, end in zip(points, points[1:]):
                self._draw_segment(canvas, start, end)
            for point in points:
                row, col = self._canvas_pos(point)
                canvas[row][col] = ROUTE_NODE

        for rider in riders or []:
            row, col = self._canvas_pos((rider.x, rider.y))
            canvas[row][col] = SYMBOL_RIDER

        for point, symbol in markers or []:
            row, col = self._canvas_pos(point)
            canvas[row][col] = symbol

        lines = []
        for row_index, row in enumerate(canvas):
            if row_index % 2 == 0:
                grid_y = GRID_SIZE - 1 - row_index // 2
                prefix = f"{grid_y:>3} |"
            else:
                prefix = f"{'':>3} |"
            lines.append(prefix + "".join(row))
        footer = " " * 5 + "".join(
            str(col // 2) if col % 2 == 0 else " " for col in range(size)
        )
        lines.append(footer)
        lines.append(
            "Legend: R=rider S=restaurant C=customer .=empty #=street "
            "-,|=route +=route node (rows: y index, columns: x index)"
        )
        return "\n".join(lines)

    def render_status(self, manager: Any) -> str:
        """Render a snapshot of funds, riders and pending orders.

        Args:
            manager: The :class:`SystemManager` instance.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Simulated time : {manager.simulated_time} ticks",
            f"System funds   : {manager.funds}",
            f"Rider count    : {len(manager.riders)}",
        ]
        for rider in manager.riders:
            grid = (to_grid_index(rider.x), to_grid_index(rider.y))
            order_ids = [order.order_id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} state: {rider.STATE_NAMES[rider.state]:<11} "
                f"pos: ({rider.x},{rider.y}) cell {grid} speed: {rider.speed} "
                f"orders: {order_ids if order_ids else '-'}"
            )
        pending = [order.order_id for order in manager.pending_orders]
        lines.append(f"Pending orders: {pending if pending else '-'}")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table of orders.

        Args:
            orders: Orders to display.

        Returns:
            Formatted table text.
        """
        if not orders:
            return "No orders have been created yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>13} {'Customer':>13} "
            f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            rider = "-" if order.rider_id is None else str(order.rider_id)
            time_text = str(order.time_taken) if order.status == "completed" else "-"
            lines.append(
                f"{order.order_id:>4} {order.start_time:>6} {restaurant:>13} "
                f"{customer:>13} {order.distance:>9.1f} {time_text:>6} "
                f"{rider:>6} {order.status:<11}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Any]) -> str:
        """Render the status-change history of every rider.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders have been recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else str(entry["order_id"])
                state_name = rider.STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:>5}  {entry['event']:<20} "
                    f"order={order_text:<5} pos=({entry['x']},{entry['y']}) "
                    f"state={state_name}"
                )
        return "\n".join(lines)
