"""Status display and ASCII map visualization."""

from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import STATUS_COMPLETED, Order
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
MAP_ROWS = 16
MAP_COLUMNS = 16
SCALE = 50  # map units represented by one character

LEGEND = ("Legend: R=Rider  S=Restaurant  C=Customer  "
          "#=Street  .=Empty  *=Route")


def _segment_points(start: Point, end: Point) -> List[Point]:
    """Sample points along an axis-aligned segment every SCALE units."""
    (ax, ay), (bx, by) = start, end
    steps = max(abs(bx - ax), abs(by - ay)) // SCALE
    if steps == 0:
        return [start]
    return [(ax + (bx - ax) * i // steps, ay + (by - ay) * i // steps)
            for i in range(steps + 1)]


class DisplayManager:
    """Renders the status snapshot, order and rider tables, and the map.

    Attributes:
        map_rows: Number of rows in the ASCII map (16).
        map_columns: Number of columns in the ASCII map (16).
    """

    def __init__(self) -> None:
        """Create a display manager with the default 16x16 map."""
        self.map_rows = MAP_ROWS
        self.map_columns = MAP_COLUMNS

    @staticmethod
    def to_map_index(x: int, y: int) -> Tuple[int, int]:
        """Convert a map coordinate to a (row, column) character index."""
        col = min(max(x // SCALE, 0), MAP_COLUMNS - 1)
        row = min(max(y // SCALE, 0), MAP_ROWS - 1)
        return row, col

    def render_map(self, riders: Iterable[Rider], orders: Iterable[Order],
                   routes: Optional[Iterable[Sequence[Point]]] = None) -> str:
        """Render the 16x16 ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurants ('S') and customers ('C') are marked.
            routes: Optional polylines (waypoint lists) drawn with '*'.

        Returns:
            Multi-line string containing the map.
        """
        grid = [[("#" if (c * SCALE) % CELL_SIZE == 0
                  or (r * SCALE) % CELL_SIZE == 0 else ".")
                 for c in range(self.map_columns)]
                for r in range(self.map_rows)]

        for route in routes or []:
            for a, b in zip(route, route[1:]):
                for x, y in _segment_points(a, b):
                    row, col = self.to_map_index(x, y)
                    if grid[row][col] in "#.":
                        grid[row][col] = "*"

        for order in orders:
            row, col = self.to_map_index(*order.restaurant_pos)
            grid[row][col] = "S"
            row, col = self.to_map_index(*order.customer_pos)
            grid[row][col] = "C"

        for rider in riders:
            row, col = self.to_map_index(rider.x, rider.y)
            grid[row][col] = "R"

        return "\n".join("".join(row) for row in grid)

    @staticmethod
    def format_status(funds: int, current_time: int, riders: Sequence[Rider],
                      pending: int) -> str:
        """Build the status snapshot text."""
        lines = [
            "=== System Status ===",
            f"Time: {current_time}",
            f"Funds: {funds}",
            f"Pending orders: {pending}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status: {STATE_NAMES[rider.state]}, "
                f"active orders: {rider.active_order_count}, "
                f"order list: {order_ids}")
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders: Sequence[Order]) -> str:
        """Build the order table text."""
        if not orders:
            return "No orders yet."
        lines = ["=== Orders ==="]
        for o in orders:
            rider = f"rider {o.rider_id}" if o.rider_id is not None else "unassigned"
            taken = o.time_taken if o.status == STATUS_COMPLETED else "-"
            lines.append(
                f"  #{o.id}: start t={o.start_time}, restaurant "
                f"({o.restaurant_x}, {o.restaurant_y}), customer "
                f"({o.customer_x}, {o.customer_y}), distance {o.distance}, "
                f"time taken {taken}, {rider}, status {o.status}")
        return "\n".join(lines)

    @staticmethod
    def format_rider_logs(riders: Sequence[Rider]) -> str:
        """Build the rider status change history text."""
        if not riders:
            return "No riders recruited yet."
        lines = ["=== Rider Status History ==="]
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            for entry in rider.log:
                order = (f"order {entry['order_id']}"
                         if entry["order_id"] is not None else "-")
                lines.append(
                    f"  t={entry['time']:<4} {entry['event']:<22} {order:<10} "
                    f"at ({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES[entry['state']]}")
        return "\n".join(lines)
