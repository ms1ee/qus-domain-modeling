"""Status displays and ASCII map visualisation."""

from typing import Iterable, List, Optional, Sequence, Tuple

from grid import Grid, Point, cell_index
from rider import STATE_NAMES

Canvas = List[List[str]]


class DisplayManager:
    """Renders the system status, order table, rider log and the 8x8 map.

    Map symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``.`` empty
    block, ``#`` street, ``*`` route segment. Each grid cell occupies one
    canvas position at even coordinates; odd positions hold route connectors.
    """

    def __init__(self, grid: Grid) -> None:
        """Create a display bound to a grid.

        Args:
            grid: The map grid used to lay out cells.
        """
        self.grid = grid
        self.map_symbols = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route": "*",
        }

    def _canvas_pos(self, grid_x: int, grid_y: int) -> Tuple[int, int]:
        """Return the canvas (row, column) of a cell; row 0 is the top row."""
        dim = self.grid.grid_dimension
        return 2 * (dim - 1 - grid_y), 2 * grid_x

    def _put(self, canvas: Canvas, x: int, y: int, symbol: str) -> None:
        """Place a symbol on the cell containing ``(x, y)``."""
        gx, gy = cell_index(x, y)
        row, col = self._canvas_pos(gx, gy)
        canvas[row][col] = symbol

    def _draw_route(self, canvas: Canvas, route: Sequence[Point]) -> None:
        """Draw connected line segments through the given route points."""
        cells = [cell_index(x, y) for x, y in route]
        for start, end in zip(cells, cells[1:]):
            if start == end:
                continue
            if start[0] != end[0] and start[1] != end[1]:
                corner = (end[0], start[1])
                segments = [(start, corner), (corner, end)]
            else:
                segments = [(start, end)]
            for seg_a, seg_b in segments:
                self._draw_segment(canvas, seg_a, seg_b)

    def _draw_segment(self, canvas: Canvas, a: Point, b: Point) -> None:
        """Draw one axis-aligned segment of connectors between two cells."""
        row_a, col_a = self._canvas_pos(*a)
        row_b, col_b = self._canvas_pos(*b)
        symbol = self.map_symbols["route"]
        if row_a == row_b:
            for col in range(min(col_a, col_b) + 1, max(col_a, col_b)):
                if col % 2 == 1:
                    canvas[row_a][col] = symbol
        elif col_a == col_b:
            for row in range(min(row_a, row_b) + 1, max(row_a, row_b)):
                if row % 2 == 1:
                    canvas[row][col_a] = symbol

    def render_map(
        self,
        riders: Iterable = (),
        orders: Iterable = (),
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to mark with ``R``.
            orders: Orders whose restaurants (``S``) and customers (``C``) are shown.
            route: Optional sequence of coordinates drawn as a connected line.

        Returns:
            The multi-line map text.
        """
        dim = self.grid.grid_dimension
        size = 2 * dim - 1
        canvas: Canvas = [[" "] * size for _ in range(size)]
        for (gx, gy), cell in self.grid.cells.items():
            row, col = self._canvas_pos(gx, gy)
            canvas[row][col] = (
                self.map_symbols["street"] if cell.is_street else self.map_symbols["empty"]
            )
        if route:
            self._draw_route(canvas, route)
        orders = list(orders)
        for order in orders:
            self._put(canvas, order.customer_x, order.customer_y, self.map_symbols["customer"])
        for order in orders:
            self._put(canvas, order.restaurant_x, order.restaurant_y, self.map_symbols["restaurant"])
        for rider in riders:
            self._put(canvas, rider.x, rider.y, self.map_symbols["rider"])

        lines = []
        for row_index, row in enumerate(canvas):
            if row_index % 2 == 0:
                label = f"{dim - 1 - row_index // 2:>2} |"
            else:
                label = "   |"
            lines.append(label + "".join(row))
        header = "    " + "".join(f"{gx:<2}" for gx in range(dim))
        legend = (
            "Legend: R=rider S=restaurant C=customer #=street .=block *=route "
            "(x across, y up, cell indices shown)"
        )
        return "\n".join([header] + lines + [legend])

    def render_status(self, system) -> str:
        """Render funds, rider count and each rider's state and orders.

        Args:
            system: The ``SystemManager`` instance.
        """
        riders = system.riders
        lines = [
            f"Simulated time : {system.simulated_time}",
            f"System funds   : {system.funds}",
            f"Rider count    : {len(riders)}",
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            order_text = ", ".join(
                f"#{order.id}({order.status})" for order in rider.orders
            ) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x},{rider.y}), "
                f"state {STATE_NAMES.get(rider.state, 'unknown')}, "
                f"speed {rider.speed}, special_case {rider.special_case}, "
                f"orders [{order_text}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Iterable) -> str:
        """Render a table of all orders.

        Args:
            orders: Order objects to display.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4}  {'Status':<11} {'Start':>5}  {'Restaurant':<12} "
            f"{'Customer':<12} {'Dist':>5} {'Taken':>5} {'Rider':>5}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            lines.append(
                f"{order.id:>4}  {order.status:<11} {order.start_time:>5}  "
                f"{restaurant:<12} {customer:<12} {order.distance:>5} "
                f"{taken:>5} {rider:>5}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Iterable) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: Rider objects whose logs should be shown.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:>4}  {entry['event']:<22} order {order_text:<5} "
                    f"at ({entry['x']},{entry['y']})"
                )
        return "\n".join(lines) if lines else "No riders on duty."
