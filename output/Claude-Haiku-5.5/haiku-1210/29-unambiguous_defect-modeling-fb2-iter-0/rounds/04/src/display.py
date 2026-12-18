"""Status reports and ASCII map rendering."""

import logging
import math

from path_planner import MAP_SIZE, PathPlanner
from rider import STATE_NAMES

logger = logging.getLogger(__name__)

RESOLUTION = 50
MAP_DIM = MAP_SIZE // RESOLUTION + 1  # 17 characters per side

SYMBOL_EMPTY = " "
SYMBOL_STREET_H = "-"
SYMBOL_STREET_V = "|"
SYMBOL_INTERSECTION = "+"
SYMBOL_ROUTE = "*"
SYMBOL_RESTAURANT = "R"
SYMBOL_CUSTOMER = "C"
SYMBOL_RIDER = "@"

STREET_SYMBOLS = (SYMBOL_STREET_H, SYMBOL_STREET_V, SYMBOL_INTERSECTION)
LEGEND = (
    f"Legend: {SYMBOL_RIDER}=rider  {SYMBOL_RESTAURANT}=restaurant  "
    f"{SYMBOL_CUSTOMER}=customer  {SYMBOL_INTERSECTION}=intersection  "
    f"{SYMBOL_STREET_H}/{SYMBOL_STREET_V}=street  "
    f"{SYMBOL_ROUTE}=planned route  {SYMBOL_EMPTY}=empty"
)


def _to_cell(x, y):
    """Convert map coordinates to ``(row, col)`` in the rendered grid."""
    col = min(MAP_DIM - 1, max(0, (int(round(x)) + RESOLUTION // 2) // RESOLUTION))
    yi = min(MAP_DIM - 1, max(0, (int(round(y)) + RESOLUTION // 2) // RESOLUTION))
    return MAP_DIM - 1 - yi, col


class DisplayManager:
    """Produces text reports and the ASCII city map."""

    def __init__(self):
        """Create the display manager with its symbol legend."""
        self.map_symbols = LEGEND

    @staticmethod
    def _draw_segment(grid, start, end, symbol):
        """Draw an axis-aligned route segment over street characters."""
        (ax, ay), (bx, by) = start, end
        steps = max(abs(bx - ax), abs(by - ay))
        count = max(1, math.ceil(steps / RESOLUTION))
        for i in range(count + 1):
            x = ax + (bx - ax) * i / count
            y = ay + (by - ay) * i / count
            row, col = _to_cell(x, y)
            if grid[row][col] in STREET_SYMBOLS:
                grid[row][col] = symbol

    def render_map(self, riders=None, orders=None, routes=None):
        """Render the city as an ASCII map.

        Args:
            riders: Riders to draw with ``@``.
            orders: Orders whose restaurants (``R``) and customers (``C``) are drawn.
            routes: List of routes; each route is a list of ``(x, y)`` points
                joined as connected line segments with ``*``.

        Returns:
            Multi-line string containing the map and legend.
        """
        grid = []
        for row in range(MAP_DIM):
            y_index = MAP_DIM - 1 - row
            line = []
            for col in range(MAP_DIM):
                on_h = y_index % 2 == 0
                on_v = col % 2 == 0
                if on_h and on_v:
                    line.append(SYMBOL_INTERSECTION)
                elif on_h:
                    line.append(SYMBOL_STREET_H)
                elif on_v:
                    line.append(SYMBOL_STREET_V)
                else:
                    line.append(SYMBOL_EMPTY)
            grid.append(line)

        for route in routes or []:
            for start, end in zip(route, route[1:]):
                self._draw_segment(grid, start, end, SYMBOL_ROUTE)

        for order in orders or []:
            r, c = _to_cell(order.restaurant_x, order.restaurant_y)
            grid[r][c] = SYMBOL_RESTAURANT
            r, c = _to_cell(order.customer_x, order.customer_y)
            grid[r][c] = SYMBOL_CUSTOMER

        for rider in riders or []:
            r, c = _to_cell(rider.x, rider.y)
            grid[r][c] = SYMBOL_RIDER

        lines = ["Map (y=800 at top, x=0 at left; intersections every 100 units)"]
        for row in range(MAP_DIM):
            y_index = MAP_DIM - 1 - row
            label = f"{y_index * RESOLUTION:>4} " if y_index % 2 == 0 else "     "
            lines.append(label + "".join(grid[row]).rstrip())
        lines.append("     x: 0 ... 800")
        lines.append(LEGEND)
        return "\n".join(lines)

    @staticmethod
    def status_text(system):
        """Return the system snapshot: funds, rider count, and each rider's state."""
        lines = [
            "=== System Status ===",
            f"Simulated time : {system.simulated_time}",
            f"System funds   : {system.funds}",
            f"Riders         : {len(system.riders)} / {system.max_riders}",
        ]
        for rider in system.riders:
            order_ids = ", ".join(str(order.id) for order in rider.orders) or "-"
            lines.append(
                f"  Rider #{rider.rider_id:<3} at ({rider.x:>3}, {rider.y:>3})  "
                f"{rider.state_name():<11} speed {rider.speed:<3} "
                f"orders: {len(rider.orders)} [{order_ids}]"
            )
        return "\n".join(lines)

    @staticmethod
    def orders_text(orders):
        """Return a table of all orders with timing and distance data."""
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Time':>6} {'Rider':>6} {'Status':<12}"
        )
        lines = ["=== Orders ===", header]
        if not orders:
            lines.append("  (no orders)")
        for order in orders:
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} "
                f"{customer:>12} {order.distance:>6} {time_taken:>6} "
                f"{rider:>6} {order.status:<12}"
            )
        return "\n".join(lines)

    @staticmethod
    def riders_text(riders):
        """Return the full status-change log for every rider."""
        lines = ["=== Rider Event Log ==="]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            lines.append(
                f"Rider #{rider.rider_id} (speed {rider.speed}, "
                f"state {STATE_NAMES.get(rider.state, 'unknown')})"
            )
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:>4}  {entry['event']:<22} "
                    f"order={order:<5} pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)
