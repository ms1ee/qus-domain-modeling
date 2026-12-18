"""Status display and ASCII map visualisation."""

from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from order_model import Order
from path_planner import GRID_SIZE, MAP_SIZE, Point, grid_index
from rider import STATE_NAMES, Rider
from system import SystemManager

Cell = Tuple[int, int]


class DisplayManager:
    """Formats system state, order tables and the ASCII map.

    Map layout: the 8x8 grid is drawn as a 15x15 canvas. Cell blocks are
    '.', the streets between them are '#'. Symbols: 'R' rider, 'S'
    restaurant, 'C' customer, '*' route line. The y axis increases upward.
    """

    def __init__(self, map_size: int = MAP_SIZE, grid_size: int = GRID_SIZE) -> None:
        """Create a display manager.

        Args:
            map_size: Coordinate range of the map (default 800).
            grid_size: Cells per side (default 8).
        """
        self.map_size = map_size
        self.grid_size = grid_size

    # ----------------------------------------------------------- map helpers
    @staticmethod
    def _cell_key(point: Point) -> Cell:
        """Return the (grid_x, grid_y) cell containing a point."""
        return grid_index(point[0]), grid_index(point[1])

    def _canvas_pos(self, point: Point) -> Tuple[int, int]:
        """Return the (row, col) canvas position of a point's cell block."""
        gx, gy = self._cell_key(point)
        return 2 * gy, 2 * gx

    @staticmethod
    def _mark(canvas: List[List[str]], row: int, col: int) -> None:
        """Mark a street or empty block position as route ('*')."""
        if canvas[row][col] in (".", "#"):
            canvas[row][col] = "*"

    def _draw_segment(self, canvas: List[List[str]], a: Point, b: Point) -> None:
        """Draw a straight route segment between two points on the canvas."""
        ra, ca = self._canvas_pos(a)
        rb, cb = self._canvas_pos(b)
        if ra == rb:
            for col in range(min(ca, cb), max(ca, cb) + 1):
                self._mark(canvas, ra, col)
        elif ca == cb:
            for row in range(min(ra, rb), max(ra, rb) + 1):
                self._mark(canvas, row, ca)

    def render_map(
        self,
        riders: Iterable[Rider],
        pending_orders: Iterable[Order] = (),
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to display as 'R'.
            pending_orders: Active orders; restaurants show 'S', customers 'C'.
            route: Optional sequence of points drawn as connected line
                segments with '*'. Consecutive points must share a row or
                column (street-following route).

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = 2 * self.grid_size - 1
        canvas = [
            ["." if r % 2 == 0 and c % 2 == 0 else "#" for c in range(size)]
            for r in range(size)
        ]
        if route:
            points = list(route)
            for a, b in zip(points, points[1:]):
                self._draw_segment(canvas, a, b)

        symbols: Dict[Cell, str] = {}
        orders = list(pending_orders)
        for order in orders:
            symbols[self._cell_key(order.restaurant_pos)] = "S"
        for order in orders:
            symbols.setdefault(self._cell_key(order.customer_pos), "C")
        for rider in riders:
            symbols[self._cell_key(rider.position)] = "R"
        for (gx, gy), symbol in symbols.items():
            canvas[2 * gy][2 * gx] = symbol

        lines = []
        header = "   " + "".join(str(c // 2) if c % 2 == 0 else " " for c in range(size))
        lines.append(header + "  (x)")
        for row in reversed(range(size)):
            label = f"{row // 2:>2} " if row % 2 == 0 else "   "
            lines.append(label + "".join(canvas[row]))
        lines.append("(y)")
        lines.append("Legend: R rider, S restaurant, C customer, . empty cell, # street, * route")
        return "\n".join(lines)

    # ------------------------------------------------------------- text views
    def render_status(self, system: SystemManager, active_orders: Sequence[Order]) -> str:
        """Render a snapshot of funds, riders and active orders.

        Args:
            system: The SystemManager.
            active_orders: Orders currently assigned or in progress.

        Returns:
            Formatted status text.
        """
        lines = [
            f"Tick: {system.tick}",
            f"System funds: {system.funds}",
            f"Riders: {len(system.riders)}",
        ]
        for rider in system.riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id} [{STATE_NAMES.get(rider.state, 'unknown')}] "
                f"pos=({rider.x},{rider.y}) speed={rider.speed} orders={order_ids}"
                f"{' special' if rider.special_case else ''}"
            )
        lines.append(f"Active orders: {len(active_orders)}")
        for order in active_orders:
            lines.append(
                f"  Order #{order.id} [{order.status}] rider={order.rider_id} "
                f"restaurant={order.restaurant_pos} customer={order.customer_pos}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            Formatted table text.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':>12}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.restaurant_pos):>12} {str(order.customer_pos):>12} "
                f"{order.distance:>6} {taken:>6} {rider:>6} {order.status:>12}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Rider]) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Formatted log text.
        """
        if not riders:
            return "No riders."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<22} | order {order:>5} | "
                    f"pos ({entry['x']},{entry['y']}) | state {entry['state']}"
                )
        return "\n".join(lines)
