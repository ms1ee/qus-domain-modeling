"""Status display and ASCII map visualisation.

The map is rendered as a 16x16 character grid. Each character represents 50
units of the 800x800 coordinate system, so the 8x8 cell layout becomes an
16x16 character board where grid intersections (multiples of 100) are placed
on even rows and columns and street segments fill the characters between
them. Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
'.' empty block, '*' route.
"""
from __future__ import annotations

from typing import Optional

from order_model import STATUS_COMPLETED, Order
from rider import Rider
from system import SystemManager

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"
MAP_CHARS = 16
UNITS_PER_CHAR = 50

LEGEND = "Legend: R rider, S restaurant, C customer, # street, . empty, * route"


class DisplayManager:
    """Formats system status, order details, rider logs and maps.

    Attributes:
        system: The SystemManager whose state is displayed.
        map_rows: Number of character rows in the ASCII map.
        map_columns: Number of character columns in the ASCII map.
    """

    def __init__(self, system: SystemManager) -> None:
        """Bind the display to a system controller.

        Args:
            system: The SystemManager to visualise.
        """
        self.system = system
        self.map_rows = MAP_CHARS
        self.map_columns = MAP_CHARS

    @staticmethod
    def _to_char(x: int, y: int) -> tuple[int, int]:
        """Convert map units to (row, column) character indices.

        Args:
            x: X coordinate in units.
            y: Y coordinate in units.

        Returns:
            ``(row, column)`` clamped to the character grid.
        """
        column = min(max(x // UNITS_PER_CHAR, 0), MAP_CHARS - 1)
        row = min(max(y // UNITS_PER_CHAR, 0), MAP_CHARS - 1)
        return row, column

    def render_map(
        self,
        riders: Optional[list[Rider]] = None,
        orders: Optional[list[Order]] = None,
        route: Optional[list[tuple[int, int]]] = None,
    ) -> str:
        """Render the ASCII map with streets, riders, orders and a route.

        Args:
            riders: Riders to show; defaults to all riders in the system.
            orders: Orders whose restaurant and customer are shown; defaults
                to all non-completed orders.
            route: Optional list of points to draw as a connected line.

        Returns:
            The multi-line map as a string, framed with borders.
        """
        if riders is None:
            riders = self.system.riders
        if orders is None:
            orders = [o for o in self.system.order_manager.orders
                      if o.status != STATUS_COMPLETED]

        grid = [[SYMBOL_EMPTY] * MAP_CHARS for _ in range(MAP_CHARS)]
        for row in range(MAP_CHARS):
            for column in range(MAP_CHARS):
                if row % 2 == 0 or column % 2 == 0:
                    grid[row][column] = SYMBOL_STREET

        if route:
            for x, y in route:
                row, column = self._to_char(x, y)
                if grid[row][column] in (SYMBOL_STREET, SYMBOL_EMPTY):
                    grid[row][column] = SYMBOL_ROUTE

        for order in orders:
            row, column = self._to_char(*order.restaurant_pos)
            grid[row][column] = SYMBOL_RESTAURANT
            row, column = self._to_char(*order.customer_pos)
            grid[row][column] = SYMBOL_CUSTOMER

        for rider in riders:
            row, column = self._to_char(rider.x, rider.y)
            grid[row][column] = SYMBOL_RIDER

        border = "+" + "-" * MAP_CHARS + "+"
        lines = [border]
        lines.extend("|" + "".join(row) + "|" for row in grid)
        lines.append(border)
        return "\n".join(lines)

    def format_status(self) -> str:
        """Return a snapshot of funds, riders and their orders.

        Returns:
            Multi-line status text.
        """
        system = self.system
        riders = system.riders
        pending = len(system.order_manager.pending_orders())
        lines = [
            f"=== System Status (tick {system.current_tick}) ===",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)} (idle: {system.idle_rider_count()})",
            f"Pending orders: {pending}",
        ]
        if not riders:
            lines.append("No riders recruited yet.")
        for rider in riders:
            active = rider.active_orders()
            order_text = ", ".join(f"#{o.id}({o.status})" for o in active) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: location ({rider.x}, {rider.y}), "
                f"status {rider.state_name}, orders {len(active)}: {order_text}"
            )
        return "\n".join(lines)

    def format_orders(self) -> str:
        """Return details for every order in the system.

        Returns:
            Multi-line order table text.
        """
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        lines = ["=== Orders ==="]
        for order in orders:
            time_taken = order.time_taken if order.time_taken is not None else "in progress"
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"#{order.id}: start tick {order.start_time}, "
                f"restaurant {order.restaurant_pos}, customer {order.customer_pos}, "
                f"distance {order.distance}, time taken {time_taken}, "
                f"rider {rider}, status {order.status}"
            )
        return "\n".join(lines)

    def format_rider_log(self) -> str:
        """Return every recorded status change of every rider.

        Returns:
            Multi-line log text ordered by rider and time.
        """
        riders = self.system.riders
        if not riders:
            return "No riders recruited yet."
        lines = ["=== Rider Status Changes ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = f"order #{entry['order_id']}" if entry["order_id"] else "-"
                lines.append(
                    f"  tick {entry['tick']}: {entry['event']}, {order_text}, "
                    f"location ({entry['x']}, {entry['y']}), "
                    f"state {entry['state']}"
                )
        return "\n".join(lines)

    def format_event(self, rider: Rider, entry: dict) -> str:
        """Return a one-line description of a single log entry.

        Args:
            rider: The rider that produced the entry.
            entry: The log entry dictionary.

        Returns:
            A short human-readable line.
        """
        order_text = f" order #{entry['order_id']}" if entry["order_id"] else ""
        return f"tick {entry['tick']}: rider #{rider.rider_id} {entry['event']}{order_text}"
