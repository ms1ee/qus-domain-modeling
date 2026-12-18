"""Status text formatting and ASCII map rendering.

The map is drawn on a character grid of 17x17 characters. Even row/column
indices are street intersections, odd indices along a row/column are street
segments, and odd/odd positions are city blocks.
"""

from typing import Dict, Iterable, List, Sequence, Tuple

from config import CELL_SIZE, GRID_DIMENSION, MAP_SIZE
from order_model import Order
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]

_MAP_DIM = 2 * GRID_DIMENSION + 1
_STEP = CELL_SIZE // 2

DEFAULT_SYMBOLS: Dict[str, str] = {
    "intersection": "+",
    "street_h": "-",
    "street_v": "|",
    "empty": " ",
    "restaurant": "R",
    "customer": "C",
    "rider": "@",
    "route": "*",
}


class DisplayManager:
    """Renders the command-line map and textual status reports."""

    def __init__(self) -> None:
        """Create a display manager with the default symbol mapping."""
        self.map_symbols: Dict[str, str] = dict(DEFAULT_SYMBOLS)

    @staticmethod
    def to_cell(x: int, y: int) -> Tuple[int, int]:
        """Convert a map coordinate to a (row, column) character position.

        Args:
            x: x coordinate in units (0-800).
            y: y coordinate in units (0-800); y grows upward on screen.

        Returns:
            (row, column) index into the character grid.
        """
        col = min(_MAP_DIM - 1, max(0, (int(x) * 2) // CELL_SIZE))
        row = min(_MAP_DIM - 1, max(0, ((MAP_SIZE - int(y)) * 2) // CELL_SIZE))
        return row, col

    @staticmethod
    def _sample(a: Point, b: Point) -> List[Point]:
        """Sample points along an axis-aligned segment every 50 units.

        Args:
            a: Segment start.
            b: Segment end.

        Returns:
            Points from a to b inclusive. Non-axis-aligned segments are
            reduced to their endpoints.
        """
        (ax, ay), (bx, by) = a, b
        if ax != bx and ay != by:
            return [a, b]
        distance = max(abs(bx - ax), abs(by - ay))
        steps = max(1, distance // _STEP)
        return [
            (round(ax + (bx - ax) * i / steps), round(ay + (by - ay) * i / steps))
            for i in range(steps + 1)
        ]

    def render_map(
        self,
        riders: Iterable[Rider] = (),
        orders: Iterable[Order] = (),
        routes: Iterable[Sequence[Point]] = (),
    ) -> str:
        """Render the 8x8-cell street map with riders, orders and routes.

        Legend: ``+`` intersection, ``-``/``|`` street, ``R`` restaurant,
        ``C`` customer, ``@`` rider, ``*`` planned route.

        Args:
            riders: Riders to display.
            orders: Active orders whose restaurant/customer should be shown.
            routes: Waypoint lists to draw as connected line segments.

        Returns:
            The multi-line map string.
        """
        grid = [[self.map_symbols["empty"]] * _MAP_DIM for _ in range(_MAP_DIM)]
        nodes = GRID_DIMENSION + 1

        for j in range(nodes):
            y = j * CELL_SIZE
            for px, py in self._sample((0, y), (MAP_SIZE, y)):
                row, col = self.to_cell(px, py)
                grid[row][col] = self.map_symbols["street_h"]
        for i in range(nodes):
            x = i * CELL_SIZE
            for px, py in self._sample((x, 0), (x, MAP_SIZE)):
                row, col = self.to_cell(px, py)
                grid[row][col] = self.map_symbols["street_v"]
        for i in range(nodes):
            for j in range(nodes):
                row, col = self.to_cell(i * CELL_SIZE, j * CELL_SIZE)
                grid[row][col] = self.map_symbols["intersection"]

        for waypoints in routes:
            points = list(waypoints)
            for start, end in zip(points, points[1:]):
                for px, py in self._sample(start, end):
                    row, col = self.to_cell(px, py)
                    grid[row][col] = self.map_symbols["route"]

        for order in orders:
            if not order.is_active():
                continue
            row, col = self.to_cell(order.restaurant_x, order.restaurant_y)
            grid[row][col] = self.map_symbols["restaurant"]
            row, col = self.to_cell(order.customer_x, order.customer_y)
            grid[row][col] = self.map_symbols["customer"]

        for rider in riders:
            row, col = self.to_cell(rider.x, rider.y)
            grid[row][col] = self.map_symbols["rider"]

        lines = ["     " + "".join(f"{i:<2}" for i in range(nodes))[:_MAP_DIM]]
        for row_index, row_cells in enumerate(grid):
            label = ""
            if row_index % 2 == 0:
                label = f"{(MAP_SIZE - (row_index // 2) * CELL_SIZE) // CELL_SIZE:>3} |"
            else:
                label = "    |"
            lines.append(label + "".join(row_cells))
        lines.append(
            "Legend: + intersection  -,| street  R restaurant  "
            "C customer  @ rider  * route  (x/100 across, y/100 up)"
        )
        return "\n".join(lines)

    def format_status(self, funds: int, tick: int, riders: Sequence[Rider]) -> str:
        """Build the status snapshot text.

        Args:
            funds: Current system funds.
            tick: Current simulated tick.
            riders: All riders in the roster.

        Returns:
            Multi-line status report.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders employed)")
        for rider in riders:
            order_ids = ", ".join(f"#{order.id}" for order in rider.orders) or "-"
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={STATE_NAMES.get(rider.state, 'unknown')} "
                f"speed={rider.speed} orders={len(rider.orders)} [{order_ids}]"
                f"{' special-case' if rider.special_case else ''}"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Order]) -> str:
        """Build a table of all orders with their statistics.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders recorded."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>5} {'Taken':>6} {'Rider':>6} {'Status':<12}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            taken = "-" if order.time_taken is None else str(order.time_taken)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.restaurant_pos):>12} {str(order.customer_pos):>12} "
                f"{order.distance:>5} {taken:>6} {rider:>6} {order.status:<12}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence[Rider]) -> str:
        """Build the chronological status-change log for every rider.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line log text grouped by rider.
        """
        if not riders:
            return "No riders employed."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({len(rider.log)} events):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in sorted(rider.log, key=lambda e: e["tick"]):
                order = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | {order:<12} | "
                    f"pos ({entry['x']}, {entry['y']}) | "
                    f"state {STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)
