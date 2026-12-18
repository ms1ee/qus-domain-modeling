"""Status display and ASCII map rendering.

The ASCII map uses a 17x17 character canvas: intersections of the 8x8 cell
grid sit at even indices and each character step equals 50 units. Symbols:
'R' rider, 'S' restaurant, 'C' customer, '#' street, '.' empty space and
'*' route segments.
"""

import logging

from config import SETTINGS
from rider import STATE_NAMES

logger = logging.getLogger(__name__)

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_STREET = "#"
SYMBOL_EMPTY = "."
SYMBOL_ROUTE = "*"
_PROTECTED = {SYMBOL_RIDER, SYMBOL_RESTAURANT, SYMBOL_CUSTOMER}


class DisplayManager:
    """Render system status, rider logs, order tables and ASCII maps.

    Attributes:
        map_rows (int): Number of canvas rows.
        map_cols (int): Number of canvas columns.
        half (int): Units represented by one canvas step.
    """

    def __init__(self, map_rows=17, map_cols=17):
        """Create a display manager.

        Args:
            map_rows: Canvas height in characters.
            map_cols: Canvas width in characters.
        """
        self.map_rows = map_rows
        self.map_cols = map_cols
        self.half = SETTINGS["cell_size"] // 2

    def _to_cell(self, x, y):
        """Convert a map coordinate to a canvas (row, col) index."""
        col = min(max(0, x // self.half), self.map_cols - 1)
        row = min(max(0, y // self.half), self.map_rows - 1)
        return row, col

    def _blank(self):
        """Create an empty canvas with street lines drawn."""
        return [
            [
                SYMBOL_STREET if (r % 2 == 0 or c % 2 == 0) else SYMBOL_EMPTY
                for c in range(self.map_cols)
            ]
            for r in range(self.map_rows)
        ]

    def _draw_route(self, grid, points):
        """Draw a polyline of waypoints onto the canvas using '*'."""
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            length = abs(x2 - x1) + abs(y2 - y1)
            sx = (x2 > x1) - (x2 < x1)
            sy = (y2 > y1) - (y2 < y1)
            for step in range(0, length + 1, self.half):
                row, col = self._to_cell(x1 + sx * step, y1 + sy * step)
                if grid[row][col] not in _PROTECTED:
                    grid[row][col] = SYMBOL_ROUTE
            row, col = self._to_cell(x2, y2)
            if grid[row][col] not in _PROTECTED:
                grid[row][col] = SYMBOL_ROUTE

    def render_map(self, riders=(), restaurants=(), customers=(), route=None):
        """Render the ASCII map with optional markers and route.

        Args:
            riders: Iterable of ``Rider`` objects to mark with 'R'.
            restaurants: Iterable of (x, y) restaurant points marked 'S'.
            customers: Iterable of (x, y) customer points marked 'C'.
            route: Optional list of waypoints drawn with '*'.

        Returns:
            The map as a multi-line string including a legend.
        """
        grid = self._blank()
        if route:
            self._draw_route(grid, route)
        for x, y in restaurants:
            row, col = self._to_cell(x, y)
            grid[row][col] = SYMBOL_RESTAURANT
        for x, y in customers:
            row, col = self._to_cell(x, y)
            grid[row][col] = SYMBOL_CUSTOMER
        for rider in riders:
            row, col = self._to_cell(rider.x, rider.y)
            grid[row][col] = SYMBOL_RIDER
        lines = ["".join(row) for row in grid]
        lines.append("Legend: R rider, S restaurant, C customer, # street, "
                     ". empty, * route")
        return "\n".join(lines)

    def render_status(self, manager):
        """Render funds, rider count and each rider's details."""
        riders = manager.riders
        lines = [
            f"Simulation time: t={manager.current_time}",
            f"System funds: {manager.funds}",
            f"Pending orders: {len(manager.order_manager.pending_orders)}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            active = rider.active_orders()
            order_ids = [o.id for o in active]
            lines.append(
                f"  Rider #{rider.rider_id} | location ({rider.x}, {rider.y}) | "
                f"status: {STATE_NAMES[rider.state]} | "
                f"active orders: {len(active)} {order_ids}"
            )
        issues = manager.check_consistency()
        lines.append("Consistency: OK" if not issues
                     else "Consistency issues: " + "; ".join(issues))
        return "\n".join(lines)

    def render_rider_log(self, manager):
        """Render the status change history of every rider."""
        lines = []
        for rider in manager.riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            if not rider.log:
                lines.append("  (no records)")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] else "-"
                lines.append(
                    f"  t={entry['time']} | {entry['event']} | {order} | "
                    f"at ({entry['x']}, {entry['y']}) | "
                    f"state: {STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines) if lines else "No riders recorded yet."

    def render_orders(self, manager):
        """Render a table of all orders with timing and assignment data."""
        orders = manager.order_manager.all_orders()
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            rider = f"#{o.rider_id}" if o.rider_id is not None else "unassigned"
            lines.append(
                f"Order #{o.id} | start t={o.start_time} | restaurant "
                f"({o.restaurant_x}, {o.restaurant_y}) | customer "
                f"({o.customer_x}, {o.customer_y}) | distance {o.distance} | "
                f"time taken {taken} | rider {rider} | status {o.status}"
            )
        return "\n".join(lines)

    def render_order_result(self, result):
        """Render the response to a newly created order."""
        order = result["order"]
        rider = result["rider"]
        if rider is None:
            return (f"Order #{order.id} queued: no rider available "
                    f"(funds: {result['funds']}). It will be dispatched "
                    "when a rider can be assigned.")
        lines = [
            f"Order #{order.id} accepted at t={order.start_time}",
            f"Restaurant grid point: ({order.restaurant_x}, {order.restaurant_y})",
            f"Customer grid point: ({order.customer_x}, {order.customer_y})",
            f"New rider added: {'yes' if result['new_rider'] else 'no'}",
            f"Assigned rider: #{rider.rider_id} (speed {rider.speed} units/tick)",
            f"Route length: {result['route_length']} units, "
            f"estimated time: {result['estimated_ticks']} ticks",
            "Route map:",
            self.render_map(
                riders=[rider],
                restaurants=[order.restaurant_pos],
                customers=[order.customer_pos],
                route=result["route"],
            ),
        ]
        return "\n".join(lines)
