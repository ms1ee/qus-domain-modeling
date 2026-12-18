"""Display manager: status text, order/rider tables and ASCII map."""

import logging

from order_model import STATUS_COMPLETED
from path_planner import CELL_SIZE, MAP_SIZE
from rider import STATE_NAMES

LOGGER = logging.getLogger(__name__)

HALF_CELL = CELL_SIZE // 2
MAP_CHARS = MAP_SIZE // HALF_CELL + 1  # 17 characters per side
LEGEND = ("Legend: R=Rider S=Restaurant C=Customer "
          "#=street .=empty *=planned route")


class DisplayManager:
    """Renders system status, orders, rider history and the ASCII map.

    The ASCII map uses one character per 50 units, so intersections
    (multiples of 100) fall on even row/column indices and streets are
    drawn as '#'.  Interior cell centres are drawn as '.'.
    """

    def __init__(self, map_display_size=MAP_CHARS):
        """Create the display manager.

        Args:
            map_display_size: Width and height of the character map.
        """
        self.map_display_size = map_display_size

    @staticmethod
    def to_map_cell(x, y):
        """Convert map coordinates to a ``(row, col)`` character position."""
        return int(y) // HALF_CELL, int(x) // HALF_CELL

    def _blank(self):
        """Return a blank character grid with streets and empty space."""
        n = self.map_display_size
        return [[("." if r % 2 == 1 and c % 2 == 1 else "#")
                 for c in range(n)] for r in range(n)]

    def _mark(self, grid, point, symbol):
        """Place a symbol at a map coordinate if it is inside the grid."""
        row, col = self.to_map_cell(point[0], point[1])
        if 0 <= row < len(grid) and 0 <= col < len(grid):
            grid[row][col] = symbol

    def _draw_route(self, grid, points):
        """Draw axis-aligned route segments with '*' over street cells."""
        def paint(row, col):
            if grid[row][col] in ("#", "."):
                grid[row][col] = "*"

        for start, end in zip(points, points[1:]):
            r0, c0 = self.to_map_cell(*start)
            r1, c1 = self.to_map_cell(*end)
            if r0 == r1:
                for col in range(min(c0, c1), max(c0, c1) + 1):
                    paint(r0, col)
            elif c0 == c1:
                for row in range(min(r0, r1), max(r0, r1) + 1):
                    paint(row, c0)
            else:
                paint(r0, c0)
                paint(r1, c1)

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Iterable of Rider objects to display as 'R'.
            orders: Iterable of Order objects; active ones show 'S' and 'C'.
            route: Optional list of points ``[start, wp1, ...]`` to draw.

        Returns:
            Multi-line string of the map.
        """
        grid = self._blank()
        if route:
            self._draw_route(grid, route)
        for order in orders:
            if order.status != STATUS_COMPLETED:
                self._mark(grid, order.restaurant_pos, "S")
                self._mark(grid, order.customer_pos, "C")
        for rider in riders:
            self._mark(grid, rider.position, "R")
        rows = ["".join(row) for row in grid]
        return "\n".join(rows + [LEGEND])

    def render_route_info(self, start, route, speed, ticks, order):
        """Return a text summary of a planned route.

        Args:
            start: Starting point ``(x, y)``.
            route: Waypoint list.
            speed: Rider speed (units/tick).
            ticks: Estimated ticks to complete the route.
            order: Order the route serves.
        """
        waypoints = " -> ".join(f"({x},{y})" for x, y in [start] + list(route))
        return (f"Route for order #{order.id}: {waypoints}\n"
                f"Speed: {speed} units/tick, estimated time: {ticks} ticks, "
                f"distance: {order.distance} units")

    def render_status(self, system):
        """Return a snapshot of funds and every rider's state.

        Args:
            system: SystemManager instance.
        """
        lines = [
            "=== System Status ===",
            f"Tick: {system.current_tick}",
            f"System funds: {system.funds}",
            f"Rider count: {len(system.riders)}",
        ]
        for rider in system.riders:
            order_ids = ", ".join(
                f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"  Rider {rider.rider_id}: location ({rider.x}, {rider.y}), "
                f"state {STATE_NAMES.get(rider.state, rider.state)}, "
                f"active orders {rider.active_order_count()}, "
                f"orders [{order_ids}]")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Return a table of all orders with timing and distance data.

        Args:
            orders: Iterable of Order objects.
        """
        header = (f"{'ID':>4} | {'Start':>5} | {'Restaurant':>12} | "
                  f"{'Customer':>12} | {'Dist':>5} | {'Taken':>5} | "
                  f"{'Rider':>5} | Status")
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken()
            rider = order.rider_id if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} | {order.start_time:>5} | "
                f"{str(order.restaurant_pos):>12} | "
                f"{str(order.customer_pos):>12} | {order.distance:>5} | "
                f"{(taken if taken is not None else '-'):>5} | "
                f"{rider:>5} | {order.status}")
        if len(lines) == 3:
            lines.append("No orders yet.")
        return "\n".join(lines)

    def render_history(self, riders):
        """Return every recorded status change for all riders.

        Args:
            riders: Iterable of Rider objects.
        """
        lines = ["=== Rider Status History ==="]
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            for entry in rider.log:
                order = (f"order #{entry['order_id']}"
                         if entry["order_id"] is not None else "no order")
                lines.append(
                    f"  [tick {entry['tick']}] {entry['event']} | {order} | "
                    f"location ({entry['x']}, {entry['y']}) | "
                    f"state {STATE_NAMES.get(entry['state'], entry['state'])}")
        if len(lines) == 1:
            lines.append("No riders yet.")
        return "\n".join(lines)
